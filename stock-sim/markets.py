"""시장별 설정 (미장 / 국장). 화면·백테스트·자동매매가 모두 여기를 씀."""
import re
from functools import lru_cache
from pathlib import Path

import yfinance as yf

DATA = Path(__file__).parent / "data"

# 자주 찾는 국내 종목 (이름으로 검색 가능)
KR_NAMES = {
    "005930.KS": "삼성전자", "000660.KS": "SK하이닉스", "373220.KS": "LG에너지솔루션",
    "207940.KS": "삼성바이오로직스", "005380.KS": "현대차", "000270.KS": "기아",
    "068270.KS": "셀트리온", "105560.KS": "KB금융", "055550.KS": "신한지주",
    "086790.KS": "하나금융지주", "035420.KS": "NAVER", "035720.KS": "카카오",
    "005490.KS": "POSCO홀딩스", "051910.KS": "LG화학", "006400.KS": "삼성SDI",
    "012330.KS": "현대모비스", "028260.KS": "삼성물산", "012450.KS": "한화에어로스페이스",
    "329180.KS": "HD현대중공업", "032830.KS": "삼성생명", "066570.KS": "LG전자",
    "017670.KS": "SK텔레콤", "030200.KS": "KT", "034020.KS": "두산에너빌리티",
    "247540.KQ": "에코프로비엠", "086520.KQ": "에코프로", "196170.KQ": "알테오젠",
    "069500.KS": "KODEX 200", "122630.KS": "KODEX 레버리지", "360750.KS": "TIGER 미국S&P500",
}
KR_BY_NAME = {v.replace(" ", "").upper(): k for k, v in KR_NAMES.items()}

MARKETS = {
    "US": {
        "key": "US", "label": "🗽 미장", "title": "미국주식", "cur": "$", "dec": 2,
        "start_cash": 10_000.0, "fee_buy": 0.0025, "fee_sell": 0.0025,
        "fee_text": "수수료 0.25%(살 때·팔 때 각각)",
        "popular": ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "SPY", "QQQ", "AVGO"],
        "default": "AAPL", "suffix": "", "probe": "SPY", "probe_lag_min": 20,
        "tz": "America/New_York", "open": (9, 30), "close": (16, 0), "bot_window_text": "정규장: 한국 시간 밤 11:30부터 새벽 6:00까지(서머타임 때는 한 시간 빠름)",
        "hours": "한국 시간 밤 11:30부터 새벽 6:00까지, 서머타임 때는 한 시간 빠름", "delay": "약 15분 지연",
        "input_help": "종목 코드 (티커) 입력 — 예: AAPL, NVDA, SPY",
    },
    "KR": {
        "key": "KR", "label": "🏯 국장", "title": "한국주식", "cur": "₩", "dec": 0,
        "start_cash": 10_000_000.0, "fee_buy": 0.00015, "fee_sell": 0.00015 + 0.0020,
        "fee_text": "수수료 0.015% + 팔 때 증권거래세 0.20%(2026년 기준, ETF도 같게 계산)",
        "popular": ["005930.KS", "000660.KS", "005380.KS", "373220.KS", "035420.KS",
                    "035720.KS", "105560.KS", "012450.KS", "247540.KQ", "069500.KS"],
        "default": "005930.KS", "suffix": "_kr", "probe": "069500.KS", "probe_lag_min": 40,
        "tz": "Asia/Seoul", "open": (9, 0), "close": (15, 30), "bot_window_text": "정규장: 평일 09:00부터 15:30까지",
        "hours": "평일 09:00부터 15:30까지", "delay": "약 20분 지연",
        "input_help": "종목 이름 또는 6자리 코드 — 예: 삼성전자, 000660",
    },
}


def money(m, v, dec=None):
    d = m["dec"] if dec is None else dec
    return f"{m['cur']}{v:,.{d}f}"


@lru_cache(maxsize=256)
def _has_data(sym):
    """야후는 잘못된 시장 접미사(예: 코스닥 종목에 .KS)에도 엉뚱한 펀드 데이터를 주므로,
    종류가 주식/ETF이고 거래소가 접미사와 맞는지(KS=KSC 코스피, KQ=KOE 코스닥) 확인."""
    try:
        info = yf.Ticker(sym).info
        want = {"KS": "KSC", "KQ": "KOE"}[sym.rsplit(".", 1)[1]]
        return info.get("quoteType") in ("EQUITY", "ETF") and info.get("exchange") == want
    except Exception:
        return False


def resolve(m, text):
    """입력값 → 야후 티커. 국장은 이름·6자리 코드를 .KS/.KQ로 바꿈. 못 찾으면 None."""
    t = (text or "").strip()
    if not t:
        return None
    if m["key"] == "US":
        return t.upper()
    key = t.replace(" ", "").upper()
    if key in KR_BY_NAME:
        return KR_BY_NAME[key]
    if re.fullmatch(r"\d{6}\.(KS|KQ)", key):
        return key
    if re.fullmatch(r"\d{6}", key):
        for suf in (".KS", ".KQ"):
            if _has_data(key + suf):
                return key + suf
        return None
    # 부분 이름 일치 (예: '하이닉스')
    for name, code in KR_BY_NAME.items():
        if key in name:
            return code
    return None


def name_of(m, sym, fallback=None):
    if m["key"] == "KR":
        return KR_NAMES.get(sym) or fallback or sym.split(".")[0]
    return fallback or sym


def short(m, sym):
    """버튼·표에 쓸 짧은 이름."""
    return KR_NAMES.get(sym, sym.split(".")[0]) if m["key"] == "KR" else sym


def axis(m, **kw):
    """가격 축 — 통화 기호를 앞에 붙임."""
    import altair as alt  # 화면에서만 필요 (GitHub 서버의 봇은 안 씀)
    return alt.Axis(labelExpr=f"'{m['cur']}' + format(datum.value, ',.0f')", gridOpacity=0.25,
                    domain=False, ticks=False, **kw)


def tip(m, field, title=None):
    import altair as alt
    return alt.Tooltip(field, format=",.2f" if m["dec"] else ",.0f", title=title or field)


def col(m, label=None):
    """표의 금액 칸 형식."""
    import streamlit as st
    if m["key"] == "US":
        return st.column_config.NumberColumn(label, format="$%.2f")
    return st.column_config.NumberColumn((label + "(원)") if label else None, format="localized")


def data_file(m, base, ext="json"):
    return DATA / f"{base}{m['suffix']}.{ext}"
