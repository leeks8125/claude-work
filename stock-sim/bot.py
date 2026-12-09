"""자동매매 봇 — 정해진 규칙대로 가상 계좌에서 알아서 사고판다.

실행:
  python bot.py --once      장이 열려 있으면 한 번 확인하고 끝 (작업 스케줄러가 30분마다 실행)
  python bot.py --backtest  규칙을 과거 5년 데이터로 시험
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import yfinance as yf

# ---------- 규칙 (여기만 바꾸면 실전·백테스트 모두 바뀜) ----------
RULES = {
    "tickers": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL"],
    "start_cash": 10_000.0,
    "per_trade": 1_800.0,     # 한 종목에 최대 이만큼 매수
    "ma": 50,                 # 추세 판단용 이동평균 (일)
    "rsi_n": 5,
    "rsi_buy": 30,            # 최근 5일 RSI가 이 값보다 낮으면 '잠깐 떨어짐'
    "take_profit": 0.08,      # +8% 익절
    "stop_loss": 0.04,        # -4% 손절
    "trend_exit": 0.03,       # 50일 평균보다 3% 넘게 아래면 정리
    "fee": 0.0025,            # 수수료 0.25%
}
DATA = Path(__file__).parent / "data"
STATE_FILE = DATA / "bot_portfolio.json"
LOG_FILE = DATA / "bot_log.txt"


def rules_text(r=RULES):
    return [
        f"종목: {', '.join(r['tickers'])}",
        f"자금: 전용 가상 계좌 ${r['start_cash']:,.0f}, 한 종목에 최대 ${r['per_trade']:,.0f}",
        f"살 때: 가격이 {r['ma']}일 평균보다 위(오르는 흐름) + 최근 {r['rsi_n']}일 RSI {r['rsi_buy']} 미만(잠깐 떨어짐)",
        f"팔 때: +{r['take_profit']*100:.0f}% 익절 / -{r['stop_loss']*100:.0f}% 손절 / "
        f"{r['ma']}일 평균보다 {r['trend_exit']*100:.0f}% 넘게 아래로 내려가면 정리",
        f"확인: 장이 열려 있는 동안 30분마다 · 판 종목은 그날 다시 사지 않음 · 수수료 {r['fee']*100:.2f}%",
    ]


# ---------- 지표와 판단 (실전과 백테스트가 같은 함수를 씀) ----------
def rsi(close, n):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


def indicators(close, r=RULES):
    """close: 일봉 종가 (마지막 값 = 오늘 현재가)."""
    return close.rolling(r["ma"]).mean(), rsi(close, r["rsi_n"])


def exit_reason(price, entry, ma, r=RULES):
    if price >= entry * (1 + r["take_profit"]):
        return "익절"
    if price <= entry * (1 - r["stop_loss"]):
        return "손절"
    if price < ma * (1 - r["trend_exit"]):
        return "추세 이탈"
    return None


def should_buy(price, ma, rsi_v, r=RULES):
    return pd.notna(ma) and pd.notna(rsi_v) and price > ma and rsi_v < r["rsi_buy"]


# ---------- 저장 ----------
def new_state():
    return {"cash": RULES["start_cash"], "holdings": {}, "history": [], "enabled": True,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "last_check": None, "last_note": None}


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return new_state()


def save_state(s):
    DATA.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")


def log(msg):
    DATA.mkdir(exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


# ---------- 실전 (가상 계좌) ----------
def market_open():
    """SPY 5분봉의 마지막 시각이 20분 이내면 장이 열려 있다고 봄 (주말·휴일 자동 처리)."""
    h = yf.Ticker("SPY").history(period="1d", interval="5m")
    if h.empty:
        return False
    last = h.index[-1].tz_convert("America/New_York")
    now = pd.Timestamp.now(tz="America/New_York")
    return (now - last) < pd.Timedelta(minutes=20)


def trade(s, kind, sym, qty, price, reason, entry=None):
    gross = qty * price
    fee = gross * RULES["fee"]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    if kind == "매수":
        s["cash"] -= gross + fee
        s["holdings"][sym] = {"qty": qty, "cost": gross + fee, "entry": price, "bought": now}
        profit = None
    else:
        h = s["holdings"].pop(sym)
        s["cash"] += gross - fee
        profit = gross - fee - h["cost"]
    s["history"].append({"시간": now, "구분": kind, "종목": sym, "수량": qty, "단가": price,
                         "금액": gross + fee if kind == "매수" else gross - fee,
                         "실현손익": profit, "이유": reason})
    log(f"{kind} {sym} {qty}주 @ ${price:,.2f} — {reason}" + (f" (손익 ${profit:,.2f})" if profit is not None else ""))


def check_once(force=False):
    s = load_state()
    s["last_check"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    if not s.get("enabled", True):
        s["last_note"] = "자동매매 꺼짐"
        save_state(s)
        return s["last_note"]
    if not force and not market_open():
        s["last_note"] = "장 닫힘 — 확인만 하고 매매 안 함"
        save_state(s)
        return s["last_note"]

    today = datetime.now().strftime("%Y-%m-%d")
    sold_today = {x["종목"] for x in s["history"] if x["구분"] == "매도" and x["시간"].startswith(today)}
    notes = []
    for sym in RULES["tickers"]:
        t = yf.Ticker(sym)
        hist = t.history(period="6mo")["Close"]
        if hist.empty:
            notes.append(f"{sym} 데이터 없음")
            continue
        price = float(t.fast_info["last_price"])
        close = hist.copy()
        close.iloc[-1] = price          # 오늘 봉 = 지금 가격
        ma, rv = indicators(close)
        ma_v, rsi_v = ma.iloc[-1], rv.iloc[-1]
        if sym in s["holdings"]:
            h = s["holdings"][sym]
            why = exit_reason(price, h["entry"], ma_v)
            if why:
                trade(s, "매도", sym, h["qty"], price,
                      f"{why} (산 가격 ${h['entry']:,.2f} → {price / h['entry'] * 100 - 100:+.1f}%)")
        elif sym not in sold_today and should_buy(price, ma_v, rsi_v):
            qty = int(min(RULES["per_trade"], s["cash"]) // (price * (1 + RULES["fee"])))
            if qty >= 1:
                trade(s, "매수", sym, qty, price, f"{RULES['ma']}일 평균 ${ma_v:,.2f} 위 + RSI {rsi_v:.0f}")
        notes.append(f"{sym} ${price:,.2f} RSI {rsi_v:.0f}")
    s["last_note"] = " · ".join(notes)
    save_state(s)
    return s["last_note"]


# ---------- 백테스트 (일봉 종가 기준) ----------
def backtest(years=5, r=RULES):
    start = (pd.Timestamp.now() - pd.Timedelta(days=int(365.25 * years) + 120)).strftime("%Y-%m-%d")
    closes = pd.DataFrame({t: yf.Ticker(t).history(start=start)["Close"] for t in r["tickers"]}).dropna()
    closes.index = closes.index.tz_localize(None)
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
                    got = h["qty"] * p * (1 - r["fee"])
                    cash += got
                    trades.append({"종목": t, "산 날": h["date"], "판 날": d, "이유": why,
                                   "수익률(%)": (got / h["cost"] - 1) * 100})
            elif should_buy(p, ma_v, rsi_v, r):
                qty = int(min(r["per_trade"], cash) // (p * (1 + r["fee"])))
                if qty >= 1:
                    cost = qty * p * (1 + r["fee"])
                    cash -= cost
                    hold[t] = {"qty": qty, "entry": p, "cost": cost, "date": d}
        eq.append(cash + sum(h["qty"] * closes.at[d, t] for t, h in hold.items()))
    equity = pd.Series(eq, index=days)
    per = r["start_cash"] / len(r["tickers"])
    bh = sum(per * (1 - r["fee"]) * closes.loc[days, t] / closes.at[days[0], t] for t in r["tickers"])
    return equity, bh, pd.DataFrame(trades)


def summary(eq, start):
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    return {"최종 금액": eq.iloc[-1], "총 수익률(%)": (eq.iloc[-1] / start - 1) * 100,
            "연평균 수익률(%)": ((eq.iloc[-1] / start) ** (1 / yrs) - 1) * 100,
            "최대 낙폭(%)": (eq / eq.cummax() - 1).min() * 100}


if __name__ == "__main__":
    if "--backtest" in sys.argv:
        eq, bh, tr = backtest()
        print("규칙:", *rules_text(), sep="\n  ")
        print("자동매매:", {k: round(v, 1) for k, v in summary(eq, RULES["start_cash"]).items()})
        print("5종목 똑같이 사서 들고 있기:", {k: round(v, 1) for k, v in summary(bh, RULES["start_cash"]).items()})
        if len(tr):
            print(f"매매 {len(tr)}번, 승률 {(tr['수익률(%)'] > 0).mean() * 100:.0f}%")
            print(tr["이유"].value_counts().to_dict())
    else:
        try:
            print(check_once(force="--force" in sys.argv))
        except Exception as e:  # 스케줄러에서 조용히 죽지 않도록 기록
            log(f"오류: {e!r}")
            raise
