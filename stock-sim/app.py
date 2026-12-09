"""미국주식 모의투자 — 가상의 달러로 실제 주가를 사고팔아 보는 연습용 프로그램.

실행: run.bat 더블클릭 (또는 python -m streamlit run app.py)
"""
import json
from datetime import datetime
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
import yfinance as yf

import backtest
import bot_tab

START_CASH = 10_000.0          # 시작 자금 (달러)
FEE_RATE = 0.0025              # 매매 수수료 0.25% (국내 증권사 미국주식 수수료 수준)
DATA_FILE = Path(__file__).parent / "data" / "portfolio.json"
POPULAR = ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "SPY", "QQQ"]
PERIODS = {"1개월": "1mo", "3개월": "3mo", "6개월": "6mo", "1년": "1y", "5년": "5y"}
LINE_COLOR = "#3b82f6"

st.set_page_config(page_title="미국주식 모의투자", page_icon="📈", layout="wide")


# ---------- 저장 / 불러오기 ----------
def new_portfolio():
    return {"cash": START_CASH, "holdings": {}, "history": [],
            "created": datetime.now().strftime("%Y-%m-%d %H:%M")}


def load():
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return new_portfolio()


def save(pf):
    DATA_FILE.parent.mkdir(exist_ok=True)
    DATA_FILE.write_text(json.dumps(pf, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- 주가 데이터 ----------
@st.cache_data(ttl=15, show_spinner=False)
def quote(sym):
    t = yf.Ticker(sym)
    hist = t.history(period="5d")
    if hist.empty:
        return None
    price = float(t.fast_info["last_price"])
    prev = float(hist["Close"].iloc[-2]) if len(hist) > 1 else price
    try:
        name = t.info.get("shortName") or sym
    except Exception:
        name = sym
    return {"price": price, "prev": prev, "name": name}


@st.cache_data(ttl=300, show_spinner=False)
def history(sym, period):
    h = yf.Ticker(sym).history(period=period)[["Close"]].reset_index()
    h.columns = ["날짜", "종가"]
    h["날짜"] = h["날짜"].dt.tz_localize(None)
    return h


@st.cache_data(ttl=600, show_spinner=False)
def usd_krw():
    try:
        return float(yf.Ticker("USDKRW=X").fast_info["last_price"])
    except Exception:
        return None


def money(v):
    return f"${v:,.2f}"


def price_chart(df):
    hover = alt.selection_point(nearest=True, on="pointerover", fields=["날짜"], empty=False)
    base = alt.Chart(df).encode(
        x=alt.X("날짜:T", title=None, axis=alt.Axis(grid=False, format="%y.%m.%d")),
        y=alt.Y("종가:Q", title=None, scale=alt.Scale(zero=False),
                axis=alt.Axis(format="$,.0f", gridOpacity=0.25, domain=False, ticks=False)),
    )
    line = base.mark_line(color=LINE_COLOR, strokeWidth=2)
    hit = base.mark_rule(opacity=0).encode(
        tooltip=[alt.Tooltip("날짜:T", format="%Y-%m-%d"), alt.Tooltip("종가:Q", format="$,.2f")]
    ).add_params(hover)
    rule = base.mark_rule(color="gray", strokeWidth=1).transform_filter(hover)
    dot = base.mark_point(color=LINE_COLOR, filled=True, size=70).transform_filter(hover)
    return (line + hit + rule + dot).properties(height=320)


# ---------- 화면 ----------
pf = load()
rate = usd_krw()

st.title("📈 미국주식 모의투자")
st.caption(f"가상의 {money(START_CASH)}로 실제 미국 주가를 사고팔아 보는 연습장 · 수수료 {FEE_RATE*100:.2f}% · "
           "주가는 Yahoo Finance 기준(약 15분 지연)")

tab_trade, tab_bot, tab_bt = st.tabs(["💸 모의투자", "🤖 자동매매", "🧪 백테스트"])

# 백테스트 탭을 먼저 그림 (모의투자 탭에서 st.stop()이 나와도 백테스트는 보이도록)
with tab_bt:
    backtest.render(st.session_state.get("sym", "AAPL"))

with tab_bot:
    bot_tab.render(quote, usd_krw)

with tab_trade:
    # 자동 새로고침 설정
    REFRESH = {"30초": "30s", "1분": "60s", "끄기": None}
    auto = st.segmented_control("🔄 가격 자동 새로고침", list(REFRESH), default="30초", key="refresh")
    run_every = REFRESH.get(auto or "끄기")


    def evaluate():
        """보유 종목을 현재가로 평가 (파일에서 최신 상태를 다시 읽음)."""
        cur_pf = load()
        rows, stock_value, cost_total = [], 0.0, 0.0
        for s, h in cur_pf["holdings"].items():
            qq = quote(s)
            cur = qq["price"] if qq else h["cost"] / h["qty"]
            value = cur * h["qty"]
            stock_value += value
            cost_total += h["cost"]
            rows.append({"종목": s, "수량": h["qty"], "평균단가": h["cost"] / h["qty"], "현재가": cur,
                         "평가금액": value, "평가손익": value - h["cost"],
                         "수익률(%)": (value / h["cost"] - 1) * 100})
        return cur_pf, rows, stock_value, cost_total


    @st.fragment(run_every=run_every)
    def summary():
        cur_pf, rows, stock_value, cost_total = evaluate()
        total = cur_pf["cash"] + stock_value
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("총 자산", money(total), f"{(total / START_CASH - 1) * 100:+.2f}% (시작 대비)")
        c2.metric("현금", money(cur_pf["cash"]))
        c3.metric("주식 평가금액", money(stock_value),
                  f"{money(stock_value - cost_total)} 평가손익" if rows else None)
        c4.metric(f"원화 환산 총자산 (환율 ₩{rate:,.1f})" if rate else "원화 환산 총자산",
                  f"₩{total * rate:,.0f}" if rate else "-")
        st.caption(f"마지막 업데이트 {datetime.now().strftime('%H:%M:%S')}"
                   + (f" · {auto}마다 자동 새로고침" if run_every else " · 자동 새로고침 꺼짐"))


    summary()

    st.divider()
    left, right = st.columns([3, 2], gap="large")

    with left:
        st.subheader("🔍 종목 보기")
        if "sym" not in st.session_state:
            st.session_state.sym = "AAPL"
        btns = st.columns(5) + st.columns(5)
        for b, s in zip(btns, POPULAR):
            if b.button(s, width="stretch"):
                st.session_state.sym = s
        typed = st.text_input("종목 코드 (티커) 입력 — 예: AAPL, NVDA, SPY", value=st.session_state.sym)
        sym = typed.strip().upper()
        st.session_state.sym = sym

        q = quote(sym) if sym else None
        if not q:
            st.error(f"'{sym}' 종목을 찾지 못했어요. 티커를 다시 확인해 주세요.")
            st.stop()

        @st.fragment(run_every=run_every)
        def live_price(s):
            lq = quote(s) or q
            chg = (lq["price"] / lq["prev"] - 1) * 100
            st.metric(f"{lq['name']} ({s})", money(lq["price"]), f"{chg:+.2f}% (전일 대비)")

        live_price(sym)
        period = st.radio("기간", list(PERIODS), index=2, horizontal=True, label_visibility="collapsed")
        st.altair_chart(price_chart(history(sym, PERIODS[period])), width="stretch")

    with right:
        st.subheader("💸 사고팔기")
        held = pf["holdings"].get(sym, {"qty": 0})["qty"]
        st.write(f"**{sym}** 현재가 {money(q['price'])} · 보유 {held}주 · 현금 {money(pf['cash'])}")
        max_buy = int(pf["cash"] // (q["price"] * (1 + FEE_RATE)))
        qty = st.number_input("수량 (주)", min_value=1, value=1, step=1)
        gross = q["price"] * qty
        fee = gross * FEE_RATE
        st.caption(f"주문금액 {money(gross)} + 수수료 {money(fee)} · 최대 매수 가능 {max_buy}주")

        b1, b2 = st.columns(2)
        if b1.button("🟥 매수", width="stretch", type="primary"):
            if gross + fee > pf["cash"]:
                st.error("현금이 부족해요.")
            else:
                h = pf["holdings"].setdefault(sym, {"qty": 0, "cost": 0.0})
                h["qty"] += qty
                h["cost"] += gross + fee
                pf["cash"] -= gross + fee
                pf["history"].append({"시간": datetime.now().strftime("%Y-%m-%d %H:%M"), "구분": "매수",
                                      "종목": sym, "수량": qty, "단가": q["price"], "금액": gross + fee,
                                      "실현손익": None})
                save(pf)
                st.success(f"{sym} {qty}주 매수 완료!")
                st.rerun()
        if b2.button("🟦 매도", width="stretch"):
            if qty > held:
                st.error(f"보유 수량({held}주)보다 많이 팔 수 없어요.")
            else:
                h = pf["holdings"][sym]
                avg = h["cost"] / h["qty"]
                got = gross - fee
                profit = got - avg * qty
                h["qty"] -= qty
                h["cost"] -= avg * qty
                if h["qty"] == 0:
                    del pf["holdings"][sym]
                pf["cash"] += got
                pf["history"].append({"시간": datetime.now().strftime("%Y-%m-%d %H:%M"), "구분": "매도",
                                      "종목": sym, "수량": qty, "단가": q["price"], "금액": got,
                                      "실현손익": profit})
                save(pf)
                st.success(f"{sym} {qty}주 매도 완료! 실현손익 {money(profit)}")
                st.rerun()
        st.caption("🟥 매수 / 🟦 매도 — 한국식 색 표시예요.")

    st.divider()
    st.subheader("💼 내 보유 종목")


    @st.fragment(run_every=run_every)
    def holdings_table():
        _, rows, _, _ = evaluate()
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
                "평균단가": st.column_config.NumberColumn(format="$%.2f"),
                "현재가": st.column_config.NumberColumn(format="$%.2f"),
                "평가금액": st.column_config.NumberColumn(format="$%.2f"),
                "평가손익": st.column_config.NumberColumn(format="$%.2f"),
                "수익률(%)": st.column_config.NumberColumn(format="%+.2f%%"),
            })
        else:
            st.info("아직 보유한 종목이 없어요. 위에서 종목을 골라 매수해 보세요.")


    holdings_table()

    st.subheader("🧾 거래 내역")
    if pf["history"]:
        hist_df = pd.DataFrame(pf["history"][::-1])
        realized = sum(x["실현손익"] or 0 for x in pf["history"])
        st.caption(f"총 {len(pf['history'])}건 · 누적 실현손익 {money(realized)}")
        st.dataframe(hist_df, hide_index=True, width="stretch", column_config={
            "단가": st.column_config.NumberColumn(format="$%.2f"),
            "금액": st.column_config.NumberColumn(format="$%.2f"),
            "실현손익": st.column_config.NumberColumn(format="$%.2f"),
        })
    else:
        st.caption("거래 내역이 없어요.")

    with st.expander("⚙️ 처음부터 다시 시작"):
        st.write(f"모든 보유 종목과 거래 내역을 지우고 현금 {money(START_CASH)}로 되돌립니다. (시작일 {pf['created']})")
        if st.checkbox("정말 초기화할게요") and st.button("초기화"):
            save(new_portfolio())
            st.rerun()
