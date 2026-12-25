"""자동매매 봇 — 정해진 규칙대로 가상 계좌에서 알아서 사고판다 (미장·국장 각각 전용 계좌).

GitHub Actions(.github/workflows/stock-bot.yml)가 장 시작 무렵 한 번 실행하면,
정규장 시작부터 끝까지 1분마다 확인하고 기록(stock-sim/bot-data/)을 GitHub에 저장한다.
GitHub 실행 한 번은 최대 6시간이라, 장 중간에 예약된 두 번째 실행이 이어받는다.

실행:
  python bot.py --loop --market KR --push   정규장 동안 1분마다 확인 + GitHub 저장 (서버용)
  python bot.py --once --market KR          지금 한 번만 확인 (운영 시간 밖이면 확인만)
  python bot.py --backtest --market KR      규칙을 과거 5년 데이터로 시험
"""
import json
import os
import subprocess
import urllib.request
import sys
import time
from pathlib import Path

import pandas as pd
import yfinance as yf

from markets import MARKETS, data_file, money, short

# ---------- 규칙 (여기만 바꾸면 실전·백테스트 모두 바뀜) ----------
_COMMON = {
    "ma": 50,                 # 추세 판단용 이동평균 (일)
    "rsi_n": 5,
    "rsi_buy": 30,            # 최근 5일 RSI가 이 값보다 낮으면 '잠깐 떨어짐'
    "half_profit": None,      # 절반 익절 (예: 0.04 = +4%에 절반) — None이면 안 함 (2026-12-09 다시 끔)
    "take_profit": 0.12,      # +12% 전부 익절 (2026-12-09: 8% → 12%)
    "max_weight": 0.20,       # 한 번 살 때 최대 금액 = 총 계좌금액(현금+주식)의 20%
    "stop_loss": 0.04,        # -4% 손절
    "trend_exit": 0.03,       # 50일 평균보다 3% 넘게 아래면 정리
}
RULES = {
    # tickers: 거래 상위 목록을 못 받을 때만 쓰는 예비 종목
    "US": {**_COMMON, "tickers": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL"],
           "start_cash": 10_000.0,
           "top_n": 200, "region": "us", "min_cap": 2e9, "min_cap_text": "$20억",   # 2026-12-16: 100 → 200 ($1억으로 낮췄다가 같은 날 되돌림)
           # 1배 주식형 ETF (레버리지·인버스 없음) — 주식과 함께 거래대금으로 줄 세워 상위 100에 들면 매매
           "etfs": ["SPY", "QQQ", "IWM", "DIA", "VOO", "IVV", "VTI", "RSP", "XLK", "XLF", "XLE", "XLV", "XLI",
                    "XLY", "XLP", "XLU", "XLB", "XLC", "XLRE", "SMH", "SOXX", "XBI", "KRE", "ARKK", "EEM", "EFA",
                    "FXI", "KWEB", "EWJ", "EWZ"]},
    "KR": {**_COMMON, "tickers": ["005930.KS", "000660.KS", "005380.KS", "035420.KS", "105560.KS"],
           "start_cash": 10_000_000.0,
           "top_n": 200, "region": "kr", "min_cap": 1e10, "min_cap_text": "₩100억"},   # 2026-12-16: 100 → 200
}
MAX_RUN_MIN = 330         # 실행 한 번이 도는 최대 시간 (GitHub 한도 6시간보다 여유 있게) — 넘으면 다음 실행이 이어받음
UNIVERSE_REFRESH_MIN = 10  # 장중에 이 간격(분)마다 금일 거래대금으로 종목 순위를 다시 매김
PRE_WAIT_MIN = 40         # 장 시작 전 이 시간 안에 실행되면 장 시작까지 기다림
BOT_DATA = Path(__file__).parent / "bot-data"   # GitHub에 저장되는 봇 기록 (웹페이지도 이걸 읽음)
KST = "Asia/Seoul"
# 같은 시세·같은 규칙으로 동시에 굴리는 가상 계좌들: 접미사 → 시작 금액 (None = RULES 기본)
# 2026-12-14 주인 요청: 국장을 100만원으로 했을 때와 비교 (한 번에 20만원까지라 비싼 종목은 못 삼)
ACCOUNTS = {"KR": {"": None, "_1m": 1_000_000.0, "_100m": 100_000_000.0},          # 1억: 2026-12-14 추가
            "US": {"": None, "_1k": 1_000.0, "_100k": 100_000.0}}                    # 미장도 같은 10배 차이 (12-14)
ACCOUNT_LABEL = {"": "", "_1m": "100만원 계좌", "_100m": "1억 계좌", "_1k": "$1,000 계좌", "_100k": "$100,000 계좌",
                 "_scalp": "단타 4% 계좌", "_scalp6": "단타 6% 계좌"}
# 단타 계좌 (2026-12-16): 같은 시세로 돌지만 규칙은 SCALP_ACCTS(1분봉, 당일 정리).
# 단타 4%(+4/-2%)·단타 6%(+6/-3%) 각각 기본 계좌와 같은 시작 금액들로 — 예: _scalp_1m = 단타 4% 100만원 계좌
for _mk, _a in ACCOUNTS.items():
    for _base, _cash in list(_a.items()):
        for _rule, _name in (("_scalp", "단타 4%"), ("_scalp6", "단타 6%")):
            _a[_rule + _base] = _cash
            ACCOUNT_LABEL[_rule + _base] = f"{_name} " + (ACCOUNT_LABEL[_base] or "계좌")


def is_scalp(acct):
    return acct.startswith("_scalp")


def start_cash(mk, acct=""):
    return ACCOUNTS[mk].get(acct) or RULES[mk]["start_cash"]


def state_file(mk, acct=""):
    return BOT_DATA / f"bot_portfolio{MARKETS[mk]['suffix']}{acct}.json"


def log_file(mk):
    return BOT_DATA / f"bot_log{MARKETS[mk]['suffix']}.txt"


def kst_now():
    return pd.Timestamp.now(tz=KST)


def kst_str():
    return kst_now().strftime("%Y-%m-%d %H:%M")


def market_day(mk):
    """거래소 기준 오늘 날짜 (미장은 한국 시간 자정을 넘겨도 같은 거래일)."""
    return pd.Timestamp.now(tz=MARKETS[mk]["tz"]).strftime("%Y-%m-%d")


def universe_file(mk):
    return BOT_DATA / f"universe{MARKETS[mk]['suffix']}.json"


def fetch_universe(mk, known_names=None):
    """Yahoo 스크리너로 거래대금(가격×거래량) 상위 top_n 종목 (시가총액 하한, 주식만 — ETF 제외)."""
    from yfinance import EquityQuery as Q
    r = RULES[mk]
    q = Q("and", [Q("eq", ["region", r["region"]]), Q("gt", ["intradaymarketcap", r["min_cap"]])])
    pool = {}
    for field in ("dayvolume", "intradaymarketcap"):      # 거래량 많은 종목 + 큰 회사를 모아서
        for offset in (0, 250):
            res = yf.screen(q, sortField=field, sortAsc=False, size=250, offset=offset)
            for x in res.get("quotes", []):
                if x.get("quoteType") == "EQUITY" and x.get("regularMarketPrice") and x.get("regularMarketVolume")                         and not is_preferred(mk, x["symbol"]):
                    pool[x["symbol"]] = x
    if r.get("etfs"):        # ETF는 스크리너로 못 받아서 일봉의 오늘(장 전에는 전날) 가격×거래량으로 계산
        d = yf.download(r["etfs"], period="5d", interval="1d", progress=False, auto_adjust=True)
        for sym in r["etfs"]:
            c, v = d["Close"][sym].dropna(), d["Volume"][sym].dropna()
            if len(c) and len(v):
                pool[sym] = {"symbol": sym, "regularMarketPrice": float(c.iloc[-1]), "regularMarketVolume": float(v.iloc[-1])}
    rows = sorted(pool.values(), key=lambda x: -x["regularMarketPrice"] * x["regularMarketVolume"])[:r["top_n"]]
    return [{"sym": x["symbol"], "value": x["regularMarketPrice"] * x["regularMarketVolume"],
             "name": (known_names or {}).get(x["symbol"]) or stock_name(mk, x)} for x in rows]


def is_preferred(mk, sym):
    """국장 우선주인지 — 보통주 코드는 항상 0으로 끝나고 우선주는 5·7·9·K 등으로 끝남 (예: 005930 / 005935)."""
    return mk == "KR" and not sym.split(".")[0].endswith("0")


def stock_name(mk, quote):
    """국장은 한글 이름 (목록에 없으면 네이버 증권에서), 미장은 티커 그대로."""
    sym = quote["symbol"]
    if mk != "KR":
        return sym
    known = short(MARKETS[mk], sym)
    if known != sym.split(".")[0]:
        return known
    try:
        req = urllib.request.Request(f"https://m.stock.naver.com/api/stock/{sym.split('.')[0]}/basic",
                                     headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as res:
            return json.loads(res.read())["stockName"]
    except Exception:
        return (quote.get("shortName") or sym).strip()


def load_universe(mk):
    """쓸 종목 목록 — 금일 거래대금 순위. UNIVERSE_REFRESH_MIN분마다 다시 받아 bot-data에 저장.
    장 시작 직후에는 오늘 거래가 거의 없어서 Yahoo가 주는 순위가 사실상 전날 기준이고, 장이 진행될수록 금일 기준이 됨.
    실패하면 이전 목록 → 예비 종목."""
    f, today = universe_file(mk), market_day(mk)
    saved = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    if saved and saved.get("date") == today and time.time() - saved.get("ts", 0) < UNIVERSE_REFRESH_MIN * 60:
        return saved["list"]
    try:
        old = saved["list"] if saved else []
        lst = fetch_universe(mk, {u["sym"]: u["name"] for u in old})   # 아는 종목은 이름을 다시 찾지 않음
        if len(lst) < 10 and not old:
            raise ValueError(f"종목이 {len(lst)}개뿐")
        top_n = RULES[mk]["top_n"]
        if len(lst) < top_n and old:   # 장 초반엔 오늘 거래가 있는 종목이 적게 잡힘 → 전날 순위로 채움 (2026-12-10: 12개만 잡힘)
            have = {u["sym"] for u in lst}
            lst = lst + [u for u in old if u["sym"] not in have][:top_n - len(lst)]
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps({"date": today, "made": kst_str(), "ts": time.time(), "list": lst},
                                ensure_ascii=False, indent=1), encoding="utf-8")
        new = [u["name"] for u in lst if u["sym"] not in {o["sym"] for o in old}]
        if not saved or saved.get("date") != today:
            log(mk, f"오늘의 종목 {len(lst)}개 (1위 {lst[0]['name']})")
        elif new:
            log(mk, f"종목 순위 갱신: {len(new)}개 새로 들어옴 ({', '.join(new[:5])}{' 등' if len(new) > 5 else ''})")
        return lst
    except Exception as e:
        log(mk, f"종목 목록 갱신 실패: {e!r}")
        if saved:
            return saved["list"]
        return [{"sym": t, "value": 0, "name": short(MARKETS[mk], t)} for t in RULES[mk]["tickers"]]


def rules_text(mk, acct=""):
    m, r = MARKETS[mk], RULES[mk]
    if is_scalp(acct):
        p = SCALP_ACCTS[acct]
        return [
            f"단타 (1분봉, 그날 사서 그날 다 팖) — 종목은 기본 봇과 같은 금일 거래대금 상위 {r['top_n']}개",
            f"자금: 전용 가상 계좌 {money(m, start_cash(mk, acct), 0)}, 한 번 살 때 최대 총 계좌금액의 {p['max_weight']*100:.0f}%",
            f"살 때: 1분봉 RSI({p['rsi_n']})가 {p['rsi_buy']} 아래로 눌렸다가 다시 위로 올라옴 + 가격이 오늘 평균 체결가(VWAP) 이상 "
            f"· 장 시작 {p['skip_open_min']}분 뒤부터 마감 {p['no_entry_min']}분 전까지만 · 같은 종목은 하루 {p['max_buys']}번까지",
            f"팔 때: +{p['take_profit']*100:g}% 익절 / -{p['stop_loss']*100:g}% 손절 / 마감 {p['flat_min']}분 전에 남은 것 전부 정리",
            f"확인: {m['bot_window_text']}, 1분마다 · {m['fee_text']}"
            + (" · 야후 국장 1분봉은 약 20분 늦게 들어옴" if mk == "KR" else ""),
        ]
    return [
        f"종목: 금일 거래대금 상위 {r['top_n']}개 (시가총액 {r['min_cap_text']} 이상, {'ETF·우선주 제외' if mk == 'KR' else '1배 주식형 ETF 30개 포함 · 레버리지·인버스 제외'}, 장중 {UNIVERSE_REFRESH_MIN}분마다 갱신 · 장 시작 직후는 전날 순위) "
        f"+ 이미 들고 있는 종목",
        f"자금: 전용 가상 계좌 {money(m, start_cash(mk, acct), 0)}, 한 번 살 때 최대 총 계좌금액의 {r['max_weight']*100:.0f}%",
        f"살 때: 가격이 {r['ma']}일 평균보다 위(오르는 흐름) + 최근 {r['rsi_n']}일 RSI {r['rsi_buy']} 미만(잠깐 떨어짐)",
        f"팔 때: " + (f"+{r['half_profit']*100:.0f}%에 절반 익절, " if r.get("half_profit") else "")
        + f"+{r['take_profit']*100:.0f}% 익절 / -{r['stop_loss']*100:.0f}% 손절 / "
        f"{r['ma']}일 평균보다 {r['trend_exit']*100:.0f}% 넘게 아래로 내려가면 정리",
        f"확인: {m['bot_window_text']}, 1분마다 (이 시간 밖에서는 사지도 팔지도 않음) · "
        f"판 종목은 그날 다시 사지 않음 · {m['fee_text']}",
    ]


def window(mk, now=None):
    """오늘(거래소 현지) 정규장 시작·끝 시각."""
    m = MARKETS[mk]
    now = (now or pd.Timestamp.now(tz=m["tz"])).tz_convert(m["tz"])
    day = now.normalize()
    return (day + pd.Timedelta(hours=m["open"][0], minutes=m["open"][1]),
            day + pd.Timedelta(hours=m["close"][0], minutes=m["close"][1]))


def in_window(mk, now=None):
    """거래소 현지 시각 기준, 평일 정규장 시간 안인지."""
    m = MARKETS[mk]
    now = (now or pd.Timestamp.now(tz=m["tz"])).tz_convert(m["tz"])
    if now.weekday() >= 5:
        return False
    start, end = window(mk, now)
    return start <= now < end


# ---------- 지표와 판단 (실전과 백테스트가 같은 함수를 씀) ----------
def rsi(close, n):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


def indicators(close, r):
    """close: 일봉 종가 (마지막 값 = 오늘 현재가)."""
    return close.rolling(r["ma"]).mean(), rsi(close, r["rsi_n"])


def exit_decision(price, h, ma, r):
    """팔지 판단 → (이유, 팔 수량) 또는 None. h: {"qty", "entry", "half_done"}."""
    entry, qty = h["entry"], h["qty"]
    if price >= entry * (1 + r["take_profit"]):
        return "익절", qty
    if price <= entry * (1 - r["stop_loss"]):
        return "손절", qty
    if price < ma * (1 - r["trend_exit"]):
        return "추세 이탈", qty
    if r.get("half_profit") and not h.get("half_done") and qty >= 2 and price >= entry * (1 + r["half_profit"]):
        return "절반 익절", qty // 2
    return None


def buy_qty(price, cash, total, fee_buy, r):
    """총 계좌금액의 max_weight 안에서, 가진 현금으로 살 수 있는 만큼 (1주 단위)."""
    return int(min(total * r["max_weight"], cash) // (price * (1 + fee_buy)))


# ---------- 단타 (1분봉, 2026-12-16) — 당일에 사고팔고 끝냄 ----------
SCALP = {"rsi_n": 14, "rsi_buy": 30, "take_profit": 0.04, "stop_loss": 0.02,   # 2026-12-16: 2%/1% → 4%/2%
         "max_weight": 0.20,
         "max_buys": 2, "skip_open_min": 5, "no_entry_min": 30, "flat_min": 10}


SCALP_RULES = {"_scalp": SCALP, "_scalp6": {**SCALP, "take_profit": 0.06, "stop_loss": 0.03}}
SCALP_ACCTS = {a: SCALP_RULES["_" + a.split("_")[1]]                                   # 계좌별 단타 규칙
               for accts in ACCOUNTS.values() for a in accts if is_scalp(a)}


def scalp_signal(close, vol, p=SCALP):
    """오늘 1분봉 종가·거래량 → (살까?, 지금 RSI, 오늘 VWAP).
    1분봉 RSI가 30 아래에 있다가 다시 위로 올라오고(눌렸다 반등), 가격이 오늘 평균 체결가(VWAP) 이상일 때."""
    close, vol = close.dropna(), vol.reindex(close.dropna().index).fillna(0)
    if len(close) < p["rsi_n"] + 1 or vol.sum() <= 0:
        return False, float("nan"), float("nan")
    vwap = float((close * vol).sum() / vol.sum())
    r = rsi(close, p["rsi_n"])
    prev, now = r.iloc[-2], r.iloc[-1]
    ok = bool(pd.notna(prev) and pd.notna(now) and prev < p["rsi_buy"] <= now and close.iloc[-1] >= vwap)
    return ok, float(now), vwap


def scalp_signal_table(cd, vd, p=SCALP):
    """하루치 1분봉 전체에 대해 scalp_signal을 한 번에 계산 (백테스트 속도용). {종목: {시각: (살까?, RSI, VWAP)}}"""
    out = {}
    for sym in cd.columns:
        c = cd[sym].dropna()
        v = vd[sym].reindex(c.index).fillna(0) if sym in vd else c * 0
        r = rsi(c, p["rsi_n"]) if len(c) > 1 else c * float("nan")
        vs = v.cumsum()
        vwap = (c * v).cumsum() / vs.where(vs > 0)
        prev = r.shift()
        enough = pd.Series(range(1, len(c) + 1), index=c.index) >= p["rsi_n"] + 1
        valid = enough & (vs > 0)
        ok = valid & prev.notna() & r.notna() & (prev < p["rsi_buy"]) & (r >= p["rsi_buy"]) & (c >= vwap)
        nan = float("nan")
        out[sym] = {ts: (bool(o), float(rv) if va else nan, float(w) if va else nan)
                    for ts, o, rv, w, va in zip(c.index, ok, r, vwap, valid)}
    return out


def scalp_exit(price, entry, p=SCALP):
    if price >= entry * (1 + p["take_profit"]):
        return f"익절 +{p['take_profit'] * 100:g}%"
    if price <= entry * (1 - p["stop_loss"]):
        return f"손절 -{p['stop_loss'] * 100:g}%"
    return None


def scalp_decide(mk, s, bars, prices, names, now_wall, p=SCALP, acct="_scalp"):
    """단타 계좌 한 번 판단. now_wall: 지금 시각(거래소 시간). 매수 가능 시간은 마지막 1분봉 시각으로 봄(국장은 ~20분 늦음)."""
    m = MARKETS[mk]
    today = now_wall.strftime("%Y-%m-%d")     # 거래소 기준 날짜 (= market_day, 백테스트에선 그날)
    start, end = window(mk, now_wall)
    closes, vols = bars.get("Close"), bars.get("Volume")
    flat = now_wall >= end - pd.Timedelta(minutes=p["flat_min"])
    for sym, h in list(s["holdings"].items()):
        price = prices.get(sym)
        if flat or h.get("day") != today:     # 마감 직전이거나, 전날 못 판 것 → 무조건 정리 (가격 없으면 산 가격으로)
            why = "장 마감 전 정리" if h.get("day") == today else "전날 못 판 것 정리"
            px = price if price is not None else h["entry"]
            trade(mk, s, "매도", sym, h["qty"], px, f"{why} (산 가격 {money(m, h['entry'])} → {px / h['entry'] * 100 - 100:+.1f}%)", acct=acct)
        elif price is not None:
            ex = scalp_exit(price, h["entry"], p)
            if ex:
                trade(mk, s, "매도", sym, h["qty"], price,
                      f"{ex} (산 가격 {money(m, h['entry'])} → {price / h['entry'] * 100 - 100:+.1f}%)", acct=acct)
    near = []
    if not flat and closes is not None and len(closes):
        last_bar = closes.index[-1]
        if start + pd.Timedelta(minutes=p["skip_open_min"]) <= last_bar <= end - pd.Timedelta(minutes=p["no_entry_min"]):
            buys = {}
            for x in s["history"]:
                if x["구분"] == "매수" and x.get("거래일", x["시간"][:10]) == today:
                    buys[x["코드"]] = buys.get(x["코드"], 0) + 1
            for sym in closes.columns:
                c = closes[sym].dropna()
                if sym in s["holdings"] or not len(c) or last_bar - c.index[-1] > pd.Timedelta(minutes=2):
                    continue   # 들고 있거나, 최근 2분 안에 거래가 없는 종목
                ok, r_now, vwap = scalp_signal(c, vols[sym] if sym in vols else c * 0, p)
                if pd.notna(r_now):
                    near.append((r_now, names.get(sym, short(m, sym))))
                if not ok or buys.get(sym, 0) >= p["max_buys"]:
                    continue
                price = float(c.iloc[-1])
                total = s["cash"] + sum(x["qty"] * prices.get(k, x["entry"]) for k, x in s["holdings"].items())
                qty = buy_qty(price, s["cash"], total, m["fee_buy"], p)
                if qty >= 1:
                    trade(mk, s, "매수", sym, qty, price, f"1분봉 RSI {r_now:.0f} 반등 + 오늘 평균 체결가 {money(m, vwap)} 위",
                          names.get(sym), acct=acct)
                    s["holdings"][sym]["day"] = today
                else:   # 살 때가 왔는데 1주가 한 번에 쓸 수 있는 돈보다 비쌈 — 하루 한 번만 기록 (비교 페이지용)
                    sk = s.setdefault("skipped", [])
                    if not any(x["코드"] == sym and x["시간"][:10] == kst_str()[:10] for x in sk):
                        sk.append({"시간": kst_str(), "종목": names.get(sym, short(m, sym)), "코드": sym,
                                   "가격": price, "쓸 수 있는 돈": min(s["cash"], total * p["max_weight"])})
                        del sk[:-50]
    s["last_prices"] = {k: prices[k] for k in s["holdings"] if k in prices}   # 페이지·요약이 지금 가격으로 계산
    total = s["cash"] + sum(x["qty"] * prices.get(k, x["entry"]) for k, x in s["holdings"].items())
    s.setdefault("equity", {})[today] = round(total, 2)
    n_today = sum(1 for x in s["history"] if x.get("거래일", x["시간"][:10]) == today)
    near.sort()
    s["last_note"] = (f"단타 · 보유 {len(s['holdings'])}개 · 오늘 매매 {n_today}건"
                      + (" · 마감 전 정리 시간" if flat else "")
                      + (" · 1분봉 RSI 낮은 종목: " + ", ".join(f"{n} RSI {v:.0f}" for v, n in near[:3]) if near else ""))
    return s["last_note"]


def should_buy(price, ma, rsi_v, r):
    return pd.notna(ma) and pd.notna(rsi_v) and price > ma and rsi_v < r["rsi_buy"]


# ---------- 저장 ----------
def new_state(mk, acct=""):
    return {"cash": start_cash(mk, acct), "holdings": {}, "history": [], "enabled": True,
            "created": kst_str(), "last_check": None, "last_note": None, "last_prices": {},
            "start_cash": start_cash(mk, acct), "rules": rules_text(mk, acct)}


def load_state(mk, acct=""):
    f = state_file(mk, acct)
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return new_state(mk, acct)


def save_state(mk, s, acct=""):
    s["rules"] = rules_text(mk, acct)    # 웹페이지가 규칙·익절가·손절가를 보여줄 수 있도록 함께 저장
    s["start_cash"] = start_cash(mk, acct)
    s["account"] = acct
    s["take_profit"], s["stop_loss"] = RULES[mk]["take_profit"], RULES[mk]["stop_loss"]
    s["half_profit"] = RULES[mk]["half_profit"]
    if is_scalp(acct):
        s["take_profit"], s["stop_loss"], s["half_profit"] = SCALP_ACCTS[acct]["take_profit"], SCALP_ACCTS[acct]["stop_loss"], None
        s["strategy"] = "scalp"
    s["market"] = mk
    f = state_file(mk, acct)
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")


def log(mk, msg):
    f = log_file(mk)
    f.parent.mkdir(exist_ok=True)
    with f.open("a", encoding="utf-8") as fh:
        fh.write(f"{kst_now():%Y-%m-%d %H:%M:%S} {msg}\n")


def notify(title, message, tags):
    """휴대폰 알림 (ntfy). 채널 이름은 GitHub 비밀값 NTFY_TOPIC에만 있음 — 없으면 아무것도 안 함."""
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        return
    body = json.dumps({"topic": topic, "title": title, "message": message, "tags": tags,
                       "click": "https://leeks8125.github.io/claude-work/stock-bot/"}).encode("utf-8")
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=body), timeout=10)
    except Exception as e:  # 알림 실패해도 매매는 계속
        print("알림 실패:", e)


# ---------- 시세 ----------
def daily_closes(mk, tickers):
    """지난 6개월 일봉 종가 — 하루 한 번만 받아서 파일에 저장해 두고 재사용 (1분마다 받지 않도록)."""
    cache = data_file(MARKETS[mk], "daily_cache", "pkl")
    today = market_day(mk)
    close = None
    if cache.exists():
        saved = pd.read_pickle(cache)
        if saved.get("date") == today:
            close = saved["close"]
    missing = [t for t in tickers if close is None or t not in close.columns]
    if missing:                                   # 처음이거나 새 종목이 생겼을 때만 그 종목만 받음
        new = yf.download(missing, period="6mo", interval="1d", progress=False, auto_adjust=True)["Close"]
        if isinstance(new, pd.Series):
            new = new.to_frame(missing[0])
        new.index = new.index.tz_localize(None) if new.index.tz is not None else new.index
        close = new if close is None else close.join(new, how="outer")
        cache.parent.mkdir(exist_ok=True)
        pd.to_pickle({"date": today, "close": close}, cache)
    return close


def live_prices(mk, tickers):
    """1분봉으로 지금 가격과 '장이 실제로 열려 있는지(데이터가 최근인지)'를 한 번에 확인."""
    m = MARKETS[mk]
    d = yf.download(tickers, period="1d", interval="1m", progress=False, auto_adjust=True)
    i = d["Close"]
    if isinstance(i, pd.Series):
        i = i.to_frame(tickers[0])
    if i.empty:
        return {}, False, {}
    vol = d["Volume"]
    vol = vol.to_frame(tickers[0]) if isinstance(vol, pd.Series) else vol
    bars = {"Close": i, "Volume": vol}       # 오늘 1분봉 — 단타 계좌가 씀
    last = i.index[-1]
    fresh = (pd.Timestamp.now(tz=last.tz) - last) < pd.Timedelta(minutes=m["probe_lag_min"])
    prices = {t: float(v) for t, v in i.ffill().iloc[-1].items() if pd.notna(v)}
    return prices, fresh, bars


# ---------- 실전 (가상 계좌) ----------
def trade(mk, s, kind, sym, qty, price, reason, name=None, acct=""):
    m = MARKETS[mk]
    tag = f"[{ACCOUNT_LABEL[acct]}] " if acct else ""
    name = name or s.get("names", {}).get(sym) or short(m, sym)
    s.setdefault("names", {})[sym] = name
    gross = qty * price
    now = kst_str()
    if kind == "매수":
        fee = gross * m["fee_buy"]
        s["cash"] -= gross + fee
        s["holdings"][sym] = {"qty": qty, "cost": gross + fee, "entry": price, "bought": now}
        amount, profit = gross + fee, None
    else:
        fee = gross * m["fee_sell"]
        h = s["holdings"][sym]
        part_cost = h["cost"] * qty / h["qty"]          # 일부만 팔면 원가도 그 비율만큼
        s["cash"] += gross - fee
        amount, profit = gross - fee, gross - fee - part_cost
        if qty >= h["qty"]:
            s["holdings"].pop(sym)
        else:
            h["qty"] -= qty
            h["cost"] -= part_cost
            h["half_done"] = True
    s["history"].append({"시간": now, "거래일": market_day(mk), "구분": kind, "종목": name, "코드": sym,
                         "수량": qty, "단가": price, "금액": amount, "실현손익": profit, "이유": reason})
    log(mk, f"{tag}{kind} {name} {qty}주 @ {money(m, price)} — {reason}"
        + (f" (손익 {money(m, profit)})" if profit is not None else ""))
    if is_scalp(acct):   # 단타는 하루에도 여러 번 사고팔아서 건마다 알리지 않음 — 장 마감 요약에 같이 나옴
        return
    notify(f"{'🔴 매수' if kind == '매수' else '🔵 매도'} {name} ({m['label']}{' · ' + ACCOUNT_LABEL[acct] if acct else ''})",
           f"{qty}주 @ {money(m, price)} · 금액 {money(m, amount)}"
           + (f"\n실현손익 {money(m, profit)}" if profit is not None else "") + f"\n{reason}",
           ["chart_with_upwards_trend"] if kind == "매수" else ["moneybag"])


def check_once(mk, force=False):
    """모든 계좌(ACCOUNTS)를 같은 시세로 한 번 확인. 기본 계좌의 요약을 돌려줌."""
    m, r = MARKETS[mk], RULES[mk]
    states = {a: load_state(mk, a) for a in ACCOUNTS[mk]}
    for s in states.values():
        s["last_check"] = kst_str()

    def finish(note):
        for a, s in states.items():
            s["last_note"] = note
            save_state(mk, s, a)
        return note

    if not states[""].get("enabled", True):
        return finish("자동매매 꺼짐")
    if not force and not in_window(mk):
        return finish(f"운영 시간 아님 — {m['bot_window_text']}에만 매매")

    uni = load_universe(mk)
    names = {u["sym"]: u["name"] for u in uni}
    held = [k for s in states.values() for k in s["holdings"]]
    tickers = list(dict.fromkeys([u["sym"] for u in uni] + held))   # 거래대금 순 + 보유 종목
    prices, fresh, bars = live_prices(mk, tickers)
    if not force and not fresh:
        return finish("휴장 또는 시세 없음 — 매매 안 함")
    daily = daily_closes(mk, tickers)

    ind, no_data = {}, 0          # 종목별 (지금 가격, 50일 평균, RSI) — 계좌끼리 같이 씀
    today_d = pd.Timestamp.now(tz=m["tz"]).normalize().tz_localize(None)
    for sym in tickers:
        hist = daily[sym].dropna() if sym in daily else pd.Series(dtype=float)
        if len(hist) < r["ma"] or sym not in prices:
            no_data += 1
            continue
        price, close = prices[sym], hist.copy()
        if close.index[-1] >= today_d:
            close.iloc[-1] = price      # 오늘 봉이 있으면 지금 가격으로 바꾸고
        else:
            close.loc[today_d] = price  # 아직 없으면 오늘 봉을 새로 붙임
        ma, rv = indicators(close, r)
        ind[sym] = (price, ma.iloc[-1], rv.iloc[-1])

    notes = {}
    for a, s in states.items():
        if is_scalp(a):
            notes[a] = scalp_decide(mk, s, bars, prices, names, pd.Timestamp.now(tz=m["tz"]), SCALP_ACCTS[a], a)
        else:
            notes[a] = decide(mk, a, s, ind, prices, names, no_data)
        save_state(mk, s, a)
    return notes[""]


def decide(mk, acct, s, ind, prices, names, no_data):
    """한 계좌의 사고팔기 판단."""
    m, r = MARKETS[mk], RULES[mk]
    today = market_day(mk)
    sold_today = {x.get("코드", x["종목"]) for x in s["history"]
                  if x["구분"] == "매도" and x.get("거래일", x["시간"][:10]) == today}
    near = []
    s["last_prices"] = {}
    for sym, (price, ma_v, rsi_v) in ind.items():
        s["last_prices"][sym] = price
        if sym in s["holdings"]:
            h = s["holdings"][sym]
            ex = exit_decision(price, h, ma_v, r)
            if ex:
                why, n = ex
                trade(mk, s, "매도", sym, n, price,
                      f"{why} (산 가격 {money(m, h['entry'])} → {price / h['entry'] * 100 - 100:+.1f}%)", acct=acct)
        elif sym not in sold_today and should_buy(price, ma_v, rsi_v, r):
            total = s["cash"] + sum(x["qty"] * prices.get(k, x["entry"]) for k, x in s["holdings"].items())
            qty = buy_qty(price, s["cash"], total, m["fee_buy"], r)
            if qty >= 1:
                trade(mk, s, "매수", sym, qty, price, f"{r['ma']}일 평균 {money(m, ma_v)} 위 + RSI {rsi_v:.0f}",
                      names.get(sym), acct=acct)
            else:   # 살 때가 왔는데 1주 값이 한 번에 쓸 수 있는 돈(또는 현금)보다 비쌈 — 하루 한 번만 기록
                sk = s.setdefault("skipped", [])
                if not any(x["코드"] == sym and x["시간"][:10] == kst_str()[:10] for x in sk):
                    limit = min(s["cash"], total * r["max_weight"])
                    sk.append({"시간": kst_str(), "종목": names.get(sym, short(m, sym)), "코드": sym,
                               "가격": price, "쓸 수 있는 돈": limit})
                    del sk[:-50]
        if sym not in s["holdings"] and pd.notna(ma_v) and price > ma_v and pd.notna(rsi_v):
            near.append((rsi_v, names.get(sym, short(m, sym))))      # 오르는 흐름인 종목 (RSI 낮을수록 살 때에 가까움)
    total = s["cash"] + sum(x["qty"] * prices.get(k, x["entry"]) for k, x in s["holdings"].items())
    s.setdefault("equity", {})[today] = round(total, 2)             # 날짜별 총자산 (비교 그래프용)
    near.sort()
    s["last_note"] = (f"{len(ind)}종목 확인 · 오르는 흐름 {len(near)}개 · 보유 {len(s['holdings'])}개"
                      + (f" · 데이터 없음 {no_data}개" if no_data else "")
                      + (" · 살 때에 가까운 종목: " + ", ".join(f"{n} RSI {v:.0f}" for v, n in near[:3]) if near else ""))
    return s["last_note"]


# ---------- 서버용: 정규장 동안 1분마다 + GitHub 저장 ----------
def git_push(msg):
    """봇 기록만 커밋하고 push (다른 사람이 그사이 push했으면 받아서 다시 시도)."""
    subprocess.run(["git", "add", str(BOT_DATA)], check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        return
    subprocess.run(["git", "commit", "-q", "-m", msg], check=True)
    for _ in range(3):
        subprocess.run(["git", "pull", "-q", "--rebase"], check=False)
        if subprocess.run(["git", "push", "-q"]).returncode == 0:
            return
        time.sleep(5)
    print("push 실패")


def open_seen(mk):
    """오늘 이 시장에서 시세가 한 번이라도 들어왔는지. 한 번도 없으면 공휴일(휴장)로 봄."""
    return load_state(mk, "").get("open_seen_day") == market_day(mk)


def mark_open_seen(mk):
    s = load_state(mk, "")
    s["open_seen_day"] = market_day(mk)
    save_state(mk, s, "")


def holiday_flagged(mk):
    """오늘이 휴장(공휴일)으로 확인돼 이미 정리됐는지."""
    return load_state(mk, "").get("holiday_day") == market_day(mk)


def next_session(mk, now):
    """지금이 장중이면 오늘 장, 아니면 다음 평일 장의 (시작, 끝). 오늘이 휴장으로 확인됐으면 오늘은 건너뜀."""
    for k in range(8):
        start, end = window(mk, now + pd.Timedelta(days=k))
        if k == 0 and holiday_flagged(mk):
            continue
        if start.weekday() < 5 and now < end:
            return start, end
    raise RuntimeError("다음 장을 못 찾음")


# ---------- 멈춤 감시: 장 밖에서 기다리는 봇이 다른 시장 봇을 지켜봄 (2026-12-14) ----------
STALL_MIN = 25            # 장중인데 이 시간(분) 넘게 확인 기록이 없으면 멈춘 것으로 봄
WATCH_EVERY = 300         # 기다리는 동안 몇 초마다 확인할지


def remote_state(mk, acct=""):
    """GitHub(origin/main)에 올라간 다른 봇의 기록 — 그 봇은 10분마다 저장함."""
    path = "stock-sim/bot-data/" + state_file(mk, acct).name
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "main"], capture_output=True, timeout=60)
        out = subprocess.run(["git", "show", f"origin/main:{path}"], capture_output=True, timeout=30)
        return json.loads(out.stdout.decode("utf-8")) if out.returncode == 0 else None
    except Exception as e:
        print("감시: 기록 읽기 실패", e)
        return None


def restart_bot(mk):
    """멈춘 봇 다시 켜기 — 돌고는 있는데 멈췄으면 취소(그러면 마지막 단계가 다음 실행을 예약), 아예 없으면 새로 실행."""
    try:
        out = subprocess.run(["gh", "run", "list", "--workflow", "stock-bot.yml", "--status", "in_progress",
                              "--json", "databaseId,displayTitle"], capture_output=True, timeout=60)
        runs = [r for r in json.loads(out.stdout or b"[]") if r["displayTitle"].endswith(f"({mk})")]
        if runs:
            for r in runs:
                subprocess.run(["gh", "run", "cancel", str(r["databaseId"])], capture_output=True, timeout=60)
            return True
        out = subprocess.run(["gh", "workflow", "run", "stock-bot.yml", "--ref", "main", "-f", f"market={mk}"],
                             capture_output=True, timeout=60)
        return out.returncode == 0
    except Exception as e:
        print("감시: 다시 켜기 실패", e)
        return False


def watch_others(me, alerted):
    """다른 시장이 장중인데 STALL_MIN분 넘게 기록이 없으면 휴대폰 알림 + 다시 켜기 (시장마다 1시간에 한 번까지)."""
    for mk in MARKETS:
        if mk == me or mk not in ACCOUNTS:
            continue
        m = MARKETS[mk]
        now = pd.Timestamp.now(tz=m["tz"])
        start, end = window(mk, now)
        if now.weekday() >= 5 or not (start + pd.Timedelta(minutes=20) <= now < end):
            continue
        if time.time() - alerted.get(mk, 0) < 3600:
            continue
        s = remote_state(mk)
        if s is None:
            continue
        last = s.get("last_check")
        if last and last[:10] == kst_str()[:10] and (s.get("last_note") or "").startswith(("휴장", "오늘 운영 끝")):
            continue   # 오늘 휴장이라 일찍 끝남 — 정상
        age = (kst_now() - pd.Timestamp(last, tz="Asia/Seoul")).total_seconds() / 60 if last else 9999
        print(me, f"감시: {mk} 마지막 확인 {last} ({age:.0f}분 전)")
        if age < STALL_MIN:
            continue
        alerted[mk] = time.time()
        ok = restart_bot(mk)
        name = "국장" if mk == "KR" else "미장"
        when = f"{age:.0f}분째" if last else "오늘"
        notify(f"⚠️ {name} 봇 멈춤", f"장중인데 {when} 확인 기록이 없어요 (마지막 {last or '없음'}). "
               + ("자동으로 다시 켜는 중 — 10분쯤 뒤 페이지를 확인하세요." if ok
                  else "자동으로 다시 켜지 못했어요. Claude에게 '봇 다시 켜줘'라고 해주세요."), ["warning"])
        log(me, f"감시: {mk} 봇 멈춤 ({when}) — 다시 켜기 {'성공' if ok else '실패'}")


def idle_until(mk, target):
    """target 시각까지 기다리면서 WATCH_EVERY초마다 다른 시장 봇을 지켜봄."""
    alerted = {}
    while True:
        left = (target - pd.Timestamp.now(tz=target.tz)).total_seconds()
        if left <= 0:
            return
        try:
            watch_others(mk, alerted)
        except Exception as e:   # 감시가 실패해도 매매에는 영향 없게
            print("감시 오류:", e)
        left = (target - pd.Timestamp.now(tz=target.tz)).total_seconds()
        time.sleep(max(0, min(WATCH_EVERY, left)))


def close_summary(mk, test=False):
    """장 마감 요약 알림 — 계좌마다 총자산, 시작 대비 수익률, 오늘 변화, 오늘 매매 건수."""
    m = MARKETS[mk]
    today = market_day(mk)
    name = "국장" if mk == "KR" else "미장"
    rows = []
    if not test and load_state(mk, "").get("summary_day") == today:
        print(mk, "오늘 장 마감 요약은 이미 보냄 — 다시 보내지 않음")   # 조기 마감일 등으로 같은 날 여러 번 끝나도 한 번만
        return
    for a in sorted(ACCOUNTS[mk], key=lambda a: (a.startswith("_scalp6"), is_scalp(a), -start_cash(mk, a))):
        s = load_state(mk, a)
        if (s.get("last_note") or "").startswith("휴장"):
            print(mk, "오늘 휴장 — 알림 없음")   # 공휴일에는 알림을 보내지 않음 (2026-12-25 주인 요청)
            return
        total = s["cash"] + sum(x["qty"] * s.get("last_prices", {}).get(k, x["entry"]) for k, x in s["holdings"].items())
        start = start_cash(mk, a)
        days = sorted(d for d in s.get("equity", {}) if d < today)
        prev = s["equity"][days[-1]] if days else start
        n = sum(1 for x in s["history"] if x.get("거래일", x["시간"][:10]) == today)
        label = money(m, start, 0).replace("₩10,000,000", "1000만원").replace("₩1,000,000", "100만원") \
                                  .replace("₩100,000,000", "1억")
        if is_scalp(a):
            q = SCALP_ACCTS[a]
            label = f"단타 +{q['take_profit'] * 100:g}/-{q['stop_loss'] * 100:g}% " + label
        rows.append(f"{label}: {money(m, total)} ({total / start * 100 - 100:+.2f}%) · "
                    f"오늘 {total / prev * 100 - 100:+.2f}% · 매매 {n}건 · 보유 {len(s['holdings'])}")
    notify(("[시험] " if test else "") + f"📒 {name} 장 마감 ({today})", "\n".join(rows), ["memo"])
    print("\n".join(rows))
    if not test:
        s0 = load_state(mk, "")
        s0["summary_day"] = today
        save_state(mk, s0, "")


def run_loop(mk, push=False, chain=False):
    """chain=True: 이어달리기 모드. 장 밖이면 다음 장 시작까지(최대 MAX_RUN_MIN분) 기다렸다가 매매하고,
    끝나면 워크플로가 다음 실행을 예약한다. (2026-12: GitHub 예약 실행이 몇 시간씩 늦거나 빠져서 도입)"""
    m = MARKETS[mk]
    now = pd.Timestamp.now(tz=m["tz"])
    stop_at = now + pd.Timedelta(minutes=MAX_RUN_MIN)   # 이 실행이 멈출 시각 (그 뒤는 다음 실행이 이어받음)
    if chain:
        start, end = next_session(mk, now)
        if now < start:
            wait = (start - now).total_seconds() - 120          # 장 시작 2분 전에 깨어남
            if now + pd.Timedelta(seconds=wait) >= stop_at:
                print(mk, f"다음 장({start:%m-%d %H:%M})까지 {wait / 3600:.1f}시간 — {MAX_RUN_MIN}분 기다리고 다음 실행에 넘김")
                idle_until(mk, stop_at)
                return
            print(mk, f"다음 장({start:%m-%d %H:%M})까지 {wait / 60:.0f}분 기다림")
            idle_until(mk, now + pd.Timedelta(seconds=wait))
            load_universe(mk)
            time.sleep(max(0, (start - pd.Timestamp.now(tz=m["tz"])).total_seconds()))
    start, end = window(mk, pd.Timestamp.now(tz=m["tz"]))
    now = pd.Timestamp.now(tz=m["tz"])
    if now.weekday() >= 5:
        print(mk, "주말 — 종료"); return
    if now < start:
        wait = (start - now).total_seconds()
        if wait > PRE_WAIT_MIN * 60:
            print(mk, f"장 시작까지 {wait / 60:.0f}분 — 이번 실행은 건너뜀"); return
        load_universe(mk)   # 장 시작 전에는 전날 순위로 시작 (장중에는 10분마다 금일 순위로 바뀜)
        print(mk, f"장 시작까지 {wait / 60:.0f}분 기다림"); time.sleep(wait)
    if pd.Timestamp.now(tz=m["tz"]) >= end:
        print(mk, "오늘 운영 시간이 이미 끝남 — 종료"); return

    n_trades = lambda: sum(len(load_state(mk, a)["history"]) for a in ACCOUNTS[mk])
    n_hist, last_push = n_trades(), 0.0
    handoff = False
    holiday = False
    seen = open_seen(mk)
    while pd.Timestamp.now(tz=m["tz"]) < end:
        if pd.Timestamp.now(tz=m["tz"]) >= stop_at:
            handoff = True
            break
        try:
            note = check_once(mk)
        except Exception as e:  # 한 번 실패해도 다음 분에 다시 시도
            note = f"오류: {e!r}"
            log(mk, note)
        print(kst_str(), mk, note[:150])
        if not seen and not note.startswith("휴장"):
            mark_open_seen(mk)    # 오늘은 시세가 들어옴 = 휴장 아님
            seen = True
        now_n = n_trades()
        traded = now_n != n_hist
        if push and (traded or time.time() - last_push > 600):   # 매매가 있거나 10분마다 저장
            git_push(f"자동매매 {mk}: " + ("매매" if traded else "확인 기록"))
            n_hist, last_push = now_n, time.time()
        if note.startswith("휴장") and pd.Timestamp.now(tz=m["tz"]) > start + pd.Timedelta(minutes=45):
            holiday = not seen    # 오늘 시세가 한 번도 없었으면 공휴일 (장중에 잠깐 끊긴 거면 아님)
            print(mk, "공휴일로 판단 — 종료" if holiday else "휴장으로 판단 — 종료"); break
        time.sleep(60 - time.time() % 60 + 1)    # 다음 1분 정각까지
    if handoff:   # 장이 아직 안 끝났으면 기록만 저장하고, 대기 중인 다음 실행이 이어받음
        print(mk, "실행 시간 한도 — 다음 실행이 이어받음")
        if push:
            git_push(f"자동매매 {mk}: 확인 기록 (다음 실행으로 이어짐)")
        return
    for a in ACCOUNTS[mk]:
        s = load_state(mk, a)
        if holiday:
            s["holiday_day"] = market_day(mk)   # 오늘은 끝 — 다음 실행은 다음 거래일까지 기다림 (같은 날 반복 방지)
        else:
            s["last_note"] = f"오늘 운영 끝 ({kst_str()}) · " + (s.get("last_note") or "")
        save_state(mk, s, a)
    if push:
        git_push(f"자동매매 {mk}: 오늘 운영 끝")
    close_summary(mk)


# ---------- 백테스트 (일봉 종가 기준) ----------
def backtest(mk, years=5, r=None, tickers=None):
    """주의: 종목은 '오늘' 기준 거래대금 상위라서, 과거에 이 종목들이 잘될 줄 미리 안 셈 (실제보다 좋게 나올 수 있음)."""
    m, r = MARKETS[mk], r or RULES[mk]
    tickers = tickers or [u["sym"] for u in load_universe(mk)]
    start = (pd.Timestamp.now() - pd.Timedelta(days=int(365.25 * years) + 120)).strftime("%Y-%m-%d")
    closes = yf.download(tickers, start=start, interval="1d", progress=False, auto_adjust=True)["Close"]
    if isinstance(closes, pd.Series):
        closes = closes.to_frame(tickers[0])
    closes.index = closes.index.tz_localize(None) if closes.index.tz is not None else closes.index
    closes = closes.dropna(how="all").ffill()        # 상장 전 기간은 NaN으로 남아서 건너뜀
    tickers = [t for t in tickers if t in closes.columns and closes[t].notna().sum() > r["ma"]]
    r = {**r, "tickers": tickers}
    ind = {t: indicators(closes[t], r) for t in r["tickers"]}
    begin = closes.index[closes.index >= pd.Timestamp.now() - pd.Timedelta(days=int(365.25 * years))][0]
    days = closes.loc[begin:].index

    cash, hold, trades, eq = r["start_cash"], {}, [], []
    for d in days:
        for t in r["tickers"]:
            p = closes.at[d, t]
            if pd.isna(p):
                continue
            ma_v, rsi_v = ind[t][0].at[d], ind[t][1].at[d]
            if t in hold:
                ex = exit_decision(p, hold[t], ma_v, r)
                if ex:
                    why, n = ex
                    h = hold[t]
                    got, part_cost = n * p * (1 - m["fee_sell"]), h["cost"] * n / h["qty"]
                    cash += got
                    trades.append({"종목": short(m, t), "산 날": h["date"], "판 날": d, "이유": why,
                                   "수익률(%)": (got / part_cost - 1) * 100})
                    if n >= h["qty"]:
                        hold.pop(t)
                    else:
                        h["qty"] -= n
                        h["cost"] -= part_cost
                        h["half_done"] = True
            elif should_buy(p, ma_v, rsi_v, r):
                total = cash + sum(h["qty"] * closes.at[d, k] for k, h in hold.items())
                qty = buy_qty(p, cash, total, m["fee_buy"], r)
                if qty >= 1:
                    cost = qty * p * (1 + m["fee_buy"])
                    cash -= cost
                    hold[t] = {"qty": qty, "entry": p, "cost": cost, "date": d}
        eq.append(cash + sum(h["qty"] * closes.at[d, t] for t, h in hold.items()))
    equity = pd.Series(eq, index=days)
    full = [t for t in r["tickers"] if pd.notna(closes.at[days[0], t])]   # 비교용: 처음부터 있던 종목을 똑같이 사서 들고 있기
    per = r["start_cash"] / len(full)
    bh = sum(per * (1 - m["fee_buy"]) * closes.loc[days, t] / closes.at[days[0], t] for t in full)
    return equity, bh, pd.DataFrame(trades)


def scalp_backtest(mk, days=7, tickers=None, p=None, data=None):
    """단타 백테스트 — 최근 days일 1분봉(야후 한도 7일)에 실제와 같은 scalp_decide를 1분씩 다시 돌림.
    주의: 종목은 '오늘' 거래대금 상위 목록. 체결은 그 분의 종가로 바로 된다고 봄(실제보다 좋게 나올 수 있음)."""
    global log, market_day, kst_str, scalp_signal
    m, p = MARKETS[mk], p or SCALP
    tickers = tickers or [u["sym"] for u in load_universe(mk)]
    d = data if data is not None else yf.download(tickers, period=f"{days}d", interval="1m", progress=False, auto_adjust=True)
    closes, vols = d["Close"].tz_convert(m["tz"]), d["Volume"].tz_convert(m["tz"])
    real = (log, market_day, kst_str, scalp_signal)
    table = {}
    scalp_signal = lambda c, v, p_: table[c.name][c.index[-1]]   # 미리 계산한 값 (실제와 같음 — 테스트로 확인)
    clock = {"now": None}
    log = lambda *a, **k: None
    market_day = lambda _mk: clock["now"].strftime("%Y-%m-%d")
    kst_str = lambda: clock["now"].tz_convert(KST).strftime("%Y-%m-%d %H:%M")
    s = {"cash": start_cash(mk), "holdings": {}, "history": []}
    daily = []
    try:
        for day, cd in closes.groupby(closes.index.date):
            vd = vols.loc[cd.index]
            table.clear(); table.update(scalp_signal_table(cd, vd, p))
            start, end = window(mk, cd.index[0])
            ts = list(cd.index[cd.index < end])
            ts.append(end - pd.Timedelta(minutes=p["flat_min"] - 1))   # 마감 정리 시각을 꼭 한 번 지나가게
            before = s["cash"] + sum(h["qty"] * h["entry"] for h in s["holdings"].values())
            for now in ts:
                clock["now"] = now
                upto = cd.loc[:now]
                prices = {k: float(v) for k, v in upto.ffill().iloc[-1].items() if pd.notna(v)}
                scalp_decide(mk, s, {"Close": upto, "Volume": vd.loc[:now]}, prices, {}, now, p)
            after = s["cash"] + sum(h["qty"] * h["entry"] for h in s["holdings"].values())
            daily.append((str(day), round((after / before - 1) * 100, 2)))
    finally:
        log, market_day, kst_str, scalp_signal = real
    sells = [x for x in s["history"] if x["구분"] == "매도"]
    fees = sum(abs(x["금액"] - x["수량"] * x["단가"]) for x in s["history"])
    by_reason = {}
    for x in sells:
        k = x["이유"].split(" (")[0]
        by_reason[k] = by_reason.get(k, 0) + 1
    end_total = s["cash"] + sum(h["qty"] * h["entry"] for h in s["holdings"].values())
    return {"return_pct": round((end_total / start_cash(mk) - 1) * 100, 2), "trades": len(sells),
            "win_rate": round(sum(1 for x in sells if x["실현손익"] > 0) / len(sells) * 100) if sells else None,
            "fees": round(fees, 2), "by_reason": by_reason, "days": daily}


def summary(eq, start):
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    return {"최종 금액": eq.iloc[-1], "총 수익률(%)": (eq.iloc[-1] / start - 1) * 100,
            "연평균 수익률(%)": ((eq.iloc[-1] / start) ** (1 / yrs) - 1) * 100,
            "최대 낙폭(%)": (eq / eq.cummax() - 1).min() * 100}


# ---------- 한 달 결과 보고 ----------
REPORT_FROM = "2026-12-14"                       # 이 날부터의 매매를 보고 (12/14 계좌 초기화 후 다시 시작)
BENCH = {"KR": ("^KS11", "KOSPI"), "US": ("^GSPC", "S&P500")}


def report(since=REPORT_FROM):
    """기간 동안의 결과를 정리해서 휴대폰으로 보내고 bot-data/report.json에 저장."""
    out, lines = {"since": since, "made": kst_str()}, []
    for mk, acct in [(mk, a) for mk in ("KR", "US") for a in ACCOUNTS[mk]]:
        m, s = MARKETS[mk], load_state(mk, acct)
        start = s.get("start_cash", start_cash(mk, acct))
        lp = s.get("last_prices", {})
        stock = sum(lp.get(t, h["entry"]) * h["qty"] for t, h in s.get("holdings", {}).items())
        total = s["cash"] + stock
        hist = [x for x in s.get("history", []) if x.get("시간", "") >= since]
        sells = [x for x in hist if x.get("구분") == "매도"]
        wins = sum(1 for x in sells if (x.get("실현손익") or 0) > 0)
        realized = sum(x.get("실현손익") or 0 for x in sells)
        bench = None
        try:
            c = yf.download(BENCH[mk][0], start=(pd.Timestamp(since) - pd.Timedelta(days=10)).strftime("%Y-%m-%d"),
                            progress=False, auto_adjust=True)["Close"].squeeze().dropna()
            base = c[c.index < pd.Timestamp(since)].iloc[-1]
            bench = float(c.iloc[-1] / base - 1) * 100
        except Exception as e:
            print("지수 조회 실패:", e)
        ret = (total / start - 1) * 100
        out[mk + acct] = {"total": total, "return_pct": ret, "buys": len(hist) - len(sells), "sells": len(sells),
                   "wins": wins, "realized": realized, "holdings": len(s.get("holdings", {})),
                   "bench": BENCH[mk][1], "bench_pct": bench}
        b = f" · 같은 기간 {BENCH[mk][1]} {bench:+.1f}%" if bench is not None else ""
        lines.append(f"{m['label']}{' ' + ACCOUNT_LABEL[acct] if acct else ''}: {money(m, total, 0)} ({ret:+.1f}%){b}\n"
                     f"  산 {len(hist) - len(sells)}번 · 판 {len(sells)}번"
                     + (f" (이긴 비율 {wins / len(sells) * 100:.0f}%, 실현손익 {money(m, realized, 0)})" if sells else "")
                     + f" · 지금 {len(s.get('holdings', {}))}종목 보유")
    (BOT_DATA / "report.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    msg = "\n".join(lines) + "\n\nClaude에게 '봇 결과 알려줘'라고 하면 자세히 정리해 드려요."
    print(msg)
    notify(f"📊 자동매매 봇 한 달 결과 ({since[5:].replace('-', '/')}부터)", msg, ["bar_chart"])
    return out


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
    elif "--scalp-backtest" in args:
        for mk in markets:
            print(f"[{mk} 단타]", scalp_backtest(mk))
    elif "--report" in args:
        report()
    elif "--test-notify" in args:
        notify("🤖 자동매매 봇 알림 시험", "이 알림이 보이면 설정 완료! 봇이 사고팔 때 이렇게 알려드려요.", ["white_check_mark"])
        notify("[시험] ⚠️ 국장 봇 멈춤", "장중인데 30분째 확인 기록이 없어요 (마지막 예시). "
               "자동으로 다시 켜는 중 — 10분쯤 뒤 페이지를 확인하세요. (이건 시험 알림이에요)", ["warning"])
        for mk in ("KR", "US"):
            close_summary(mk, test=True)
    elif "--loop" in args:
        for mk in markets:
            run_loop(mk, push="--push" in args, chain="--chain" in args)
    else:
        for mk in markets:
            try:
                print(mk, check_once(mk, force="--force" in args))
            except Exception as e:
                log(mk, f"오류: {e!r}")
