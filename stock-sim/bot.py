"""자동매매 봇 — 정해진 규칙대로 가상 계좌에서 알아서 사고판다 (미장·국장 각각 전용 계좌).

실행:
  python bot.py --once                 두 시장 모두, 장 시작 후 2시간 안이면 한 번 확인 (작업 스케줄러가 그 시간에 1분마다 실행)
  python bot.py --once --market KR     한 시장만
  python bot.py --backtest --market KR 규칙을 과거 5년 데이터로 시험
"""
import json
import sys
from datetime import datetime

import pandas as pd
import yfinance as yf

from markets import MARKETS, data_file, money, short

# ---------- 규칙 (여기만 바꾸면 실전·백테스트 모두 바뀜) ----------
_COMMON = {
    "ma": 50,                 # 추세 판단용 이동평균 (일)
    "rsi_n": 5,
    "rsi_buy": 30,            # 최근 5일 RSI가 이 값보다 낮으면 '잠깐 떨어짐'
    "take_profit": 0.08,      # +8% 익절
    "stop_loss": 0.04,        # -4% 손절
    "trend_exit": 0.03,       # 50일 평균보다 3% 넘게 아래면 정리
}
RULES = {
    "US": {**_COMMON, "tickers": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL"],
           "start_cash": 10_000.0, "per_trade": 1_800.0},
    "KR": {**_COMMON, "tickers": ["005930.KS", "000660.KS", "005380.KS", "035420.KS", "105560.KS"],
           "start_cash": 10_000_000.0, "per_trade": 1_800_000.0},
}


def state_file(mk):
    return data_file(MARKETS[mk], "bot_portfolio")


def log_file(mk):
    return data_file(MARKETS[mk], "bot_log", "txt")


def rules_text(mk):
    m, r = MARKETS[mk], RULES[mk]
    return [
        f"종목: {', '.join(short(m, t) for t in r['tickers'])}",
        f"자금: 전용 가상 계좌 {money(m, r['start_cash'], 0)}, 한 종목에 최대 {money(m, r['per_trade'], 0)}",
        f"살 때: 가격이 {r['ma']}일 평균보다 위(오르는 흐름) + 최근 {r['rsi_n']}일 RSI {r['rsi_buy']} 미만(잠깐 떨어짐)",
        f"팔 때: +{r['take_profit']*100:.0f}% 익절 / -{r['stop_loss']*100:.0f}% 손절 / "
        f"{r['ma']}일 평균보다 {r['trend_exit']*100:.0f}% 넘게 아래로 내려가면 정리",
        f"확인: {m['bot_window_text']} 동안 **1분마다** (이 시간 밖에서는 사지도 팔지도 않음) · "
        f"판 종목은 그날 다시 사지 않음 · {m['fee_text']}",
    ]


WINDOW_HOURS = 2   # 장 시작 후 몇 시간 동안만 매매할지


def in_window(mk, now=None):
    """거래소 현지 시각 기준, 평일 장 시작 후 WINDOW_HOURS 시간 안인지."""
    m = MARKETS[mk]
    now = now or pd.Timestamp.now(tz=m["tz"])
    now = now.tz_convert(m["tz"])
    if now.weekday() >= 5:
        return False
    start = now.normalize() + pd.Timedelta(hours=m["open"][0], minutes=m["open"][1])
    return start <= now < start + pd.Timedelta(hours=WINDOW_HOURS)


# ---------- 지표와 판단 (실전과 백테스트가 같은 함수를 씀) ----------
def rsi(close, n):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


def indicators(close, r):
    """close: 일봉 종가 (마지막 값 = 오늘 현재가)."""
    return close.rolling(r["ma"]).mean(), rsi(close, r["rsi_n"])


def exit_reason(price, entry, ma, r):
    if price >= entry * (1 + r["take_profit"]):
        return "익절"
    if price <= entry * (1 - r["stop_loss"]):
        return "손절"
    if price < ma * (1 - r["trend_exit"]):
        return "추세 이탈"
    return None


def should_buy(price, ma, rsi_v, r):
    return pd.notna(ma) and pd.notna(rsi_v) and price > ma and rsi_v < r["rsi_buy"]


# ---------- 저장 ----------
def new_state(mk):
    return {"cash": RULES[mk]["start_cash"], "holdings": {}, "history": [], "enabled": True,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "last_check": None, "last_note": None}


def load_state(mk):
    f = state_file(mk)
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return new_state(mk)


def save_state(mk, s):
    f = state_file(mk)
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")


def log(mk, msg):
    f = log_file(mk)
    f.parent.mkdir(exist_ok=True)
    with f.open("a", encoding="utf-8") as fh:
        fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


# ---------- 실전 (가상 계좌) ----------
def market_open(mk):
    """대표 종목 5분봉의 마지막 시각이 충분히 최근이면 장이 열려 있다고 봄 (주말·휴일 자동 처리)."""
    m = MARKETS[mk]
    h = yf.Ticker(m["probe"]).history(period="1d", interval="5m")
    if h.empty:
        return False
    last = h.index[-1]
    now = pd.Timestamp.now(tz=last.tz)
    return (now - last) < pd.Timedelta(minutes=m["probe_lag_min"])


def trade(mk, s, kind, sym, qty, price, reason):
    m = MARKETS[mk]
    gross = qty * price
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    if kind == "매수":
        fee = gross * m["fee_buy"]
        s["cash"] -= gross + fee
        s["holdings"][sym] = {"qty": qty, "cost": gross + fee, "entry": price, "bought": now}
        amount, profit = gross + fee, None
    else:
        fee = gross * m["fee_sell"]
        h = s["holdings"].pop(sym)
        s["cash"] += gross - fee
        amount, profit = gross - fee, gross - fee - h["cost"]
    s["history"].append({"시간": now, "구분": kind, "종목": short(m, sym), "코드": sym, "수량": qty, "단가": price,
                         "금액": amount, "실현손익": profit, "이유": reason})
    log(mk, f"{kind} {short(m, sym)} {qty}주 @ {money(m, price)} — {reason}"
        + (f" (손익 {money(m, profit)})" if profit is not None else ""))


def daily_closes(mk, tickers):
    """지난 6개월 일봉 종가 — 하루 한 번만 받아서 파일에 저장해 두고 재사용 (1분마다 받지 않도록)."""
    cache = data_file(MARKETS[mk], "daily_cache", "pkl")
    today = pd.Timestamp.now(tz=MARKETS[mk]["tz"]).strftime("%Y-%m-%d")
    if cache.exists():
        saved = pd.read_pickle(cache)
        if saved.get("date") == today and list(saved["close"].columns) == sorted(tickers):
            return saved["close"]
    close = yf.download(tickers, period="6mo", interval="1d", progress=False, auto_adjust=True)["Close"]
    close = close[sorted(tickers)]
    close.index = close.index.tz_localize(None) if close.index.tz is not None else close.index
    cache.parent.mkdir(exist_ok=True)
    pd.to_pickle({"date": today, "close": close}, cache)
    return close


def live_prices(mk, tickers):
    """1분봉으로 지금 가격과 '장이 실제로 열려 있는지(데이터가 최근인지)'를 한 번에 확인."""
    m = MARKETS[mk]
    i = yf.download(tickers, period="1d", interval="1m", progress=False, auto_adjust=True)["Close"]
    if i.empty:
        return {}, False
    last = i.index[-1]
    fresh = (pd.Timestamp.now(tz=last.tz) - last) < pd.Timedelta(minutes=m["probe_lag_min"])
    prices = {t: float(v) for t, v in i.ffill().iloc[-1].items() if pd.notna(v)}
    return prices, fresh


def check_once(mk, force=False):
    m, r = MARKETS[mk], RULES[mk]
    s = load_state(mk)
    s["last_check"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    if not s.get("enabled", True):
        s["last_note"] = "자동매매 꺼짐"
        save_state(mk, s)
        return s["last_note"]
    if not force and not in_window(mk):
        s["last_note"] = f"운영 시간 아님 — {m['bot_window_text']}에만 매매"
        save_state(mk, s)
        return s["last_note"]

    prices, fresh = live_prices(mk, r["tickers"])
    if not force and not fresh:
        s["last_note"] = "휴장 또는 시세 없음 — 매매 안 함"
        save_state(mk, s)
        return s["last_note"]
    daily = daily_closes(mk, r["tickers"])

    today = datetime.now().strftime("%Y-%m-%d")
    sold_today = {x.get("코드", x["종목"]) for x in s["history"] if x["구분"] == "매도" and x["시간"].startswith(today)}
    notes = []
    for sym in r["tickers"]:
        hist = daily[sym].dropna() if sym in daily else pd.Series(dtype=float)
        if hist.empty or sym not in prices:
            notes.append(f"{short(m, sym)} 데이터 없음")
            continue
        price = prices[sym]
        close = hist.copy()
        today_d = pd.Timestamp.now(tz=m["tz"]).normalize().tz_localize(None)
        if close.index[-1] >= today_d:
            close.iloc[-1] = price      # 오늘 봉이 있으면 지금 가격으로 바꾸고
        else:
            close.loc[today_d] = price  # 아직 없으면 오늘 봉을 새로 붙임
        ma, rv = indicators(close, r)
        ma_v, rsi_v = ma.iloc[-1], rv.iloc[-1]
        if sym in s["holdings"]:
            h = s["holdings"][sym]
            why = exit_reason(price, h["entry"], ma_v, r)
            if why:
                trade(mk, s, "매도", sym, h["qty"], price,
                      f"{why} (산 가격 {money(m, h['entry'])} → {price / h['entry'] * 100 - 100:+.1f}%)")
        elif sym not in sold_today and should_buy(price, ma_v, rsi_v, r):
            qty = int(min(r["per_trade"], s["cash"]) // (price * (1 + m["fee_buy"])))
            if qty >= 1:
                trade(mk, s, "매수", sym, qty, price, f"{r['ma']}일 평균 {money(m, ma_v)} 위 + RSI {rsi_v:.0f}")
        notes.append(f"{short(m, sym)} {money(m, price)} RSI {rsi_v:.0f}")
    s["last_note"] = " · ".join(notes)
    save_state(mk, s)
    return s["last_note"]


# ---------- 백테스트 (일봉 종가 기준) ----------
def backtest(mk, years=5, r=None):
    m, r = MARKETS[mk], r or RULES[mk]
    start = (pd.Timestamp.now() - pd.Timedelta(days=int(365.25 * years) + 120)).strftime("%Y-%m-%d")
    closes = pd.DataFrame({t: yf.Ticker(t).history(start=start)["Close"] for t in r["tickers"]})
    closes.index = closes.index.tz_localize(None)
    closes = closes.dropna()
    ind = {t: indicators(closes[t], r) for t in r["tickers"]}
    begin = closes.index[closes.index >= pd.Timestamp.now() - pd.Timedelta(days=int(365.25 * years))][0]
    days = closes.loc[begin:].index

    cash, hold, trades, eq = r["start_cash"], {}, [], []
    for d in days:
        for t in r["tickers"]:
            p = closes.at[d, t]
            ma_v, rsi_v = ind[t][0].at[d], ind[t][1].at[d]
            if t in hold:
                why = exit_reason(p, hold[t]["entry"], ma_v, r)
                if why:
                    h = hold.pop(t)
                    got = h["qty"] * p * (1 - m["fee_sell"])
                    cash += got
                    trades.append({"종목": short(m, t), "산 날": h["date"], "판 날": d, "이유": why,
                                   "수익률(%)": (got / h["cost"] - 1) * 100})
            elif should_buy(p, ma_v, rsi_v, r):
                qty = int(min(r["per_trade"], cash) // (p * (1 + m["fee_buy"])))
                if qty >= 1:
                    cost = qty * p * (1 + m["fee_buy"])
                    cash -= cost
                    hold[t] = {"qty": qty, "entry": p, "cost": cost, "date": d}
        eq.append(cash + sum(h["qty"] * closes.at[d, t] for t, h in hold.items()))
    equity = pd.Series(eq, index=days)
    per = r["start_cash"] / len(r["tickers"])
    bh = sum(per * (1 - m["fee_buy"]) * closes.loc[days, t] / closes.at[days[0], t] for t in r["tickers"])
    return equity, bh, pd.DataFrame(trades)


def summary(eq, start):
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    return {"최종 금액": eq.iloc[-1], "총 수익률(%)": (eq.iloc[-1] / start - 1) * 100,
            "연평균 수익률(%)": ((eq.iloc[-1] / start) ** (1 / yrs) - 1) * 100,
            "최대 낙폭(%)": (eq / eq.cummax() - 1).min() * 100}


if __name__ == "__main__":
    args = sys.argv[1:]
    markets = [args[args.index("--market") + 1].upper()] if "--market" in args else list(MARKETS)
    if "--backtest" in args:
        for mk in markets:
            eq, bh, tr = backtest(mk)
            start = RULES[mk]["start_cash"]
            print(f"[{mk}] 규칙:", *rules_text(mk), sep="\n  ")
            print("  자동매매:", {k: round(float(v), 1) for k, v in summary(eq, start).items()})
            print("  똑같이 사서 들고 있기:", {k: round(float(v), 1) for k, v in summary(bh, start).items()})
            if len(tr):
                print(f"  매매 {len(tr)}번, 승률 {(tr['수익률(%)'] > 0).mean() * 100:.0f}%", tr["이유"].value_counts().to_dict())
    else:
        for mk in markets:
            try:
                print(mk, check_once(mk, force="--force" in args))
            except Exception as e:  # 한 시장이 실패해도 다른 시장은 계속, 기록은 남김
                log(mk, f"오류: {e!r}")
