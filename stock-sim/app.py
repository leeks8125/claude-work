"""주식 모의투자 (미장·국장) — 가상의 돈으로 실제 주가를 사고팔아 보는 연습용 프로그램.

실행: run.bat 더블클릭 (또는 python -m streamlit run app.py)
"""
import json
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st
import yfinance as yf

import backtest
import bot_tab
from markets import MARKETS, axis, col, data_file, money, name_of, resolve, short, tip

PERIODS = {"1개월": "1mo", "3개월": "3mo", "6개월": "6mo", "1년": "1y", "5년": "5y"}
LINE_COLOR = "#3b82f6"

st.set_page_config(page_title="주식 모의투자", page_icon="📈", layout="wide")


# ---------- 저장 / 불러오기 (시장별 계좌) ----------
def new_portfolio(m):
    return {"cash": m["start_cash"], "holdings": {}, "history": [],
            "created": datetime.now().strftime("%Y-%m-%d %H:%M")}


def load(m):
    f = data_file(m, "portfolio")
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return new_portfolio(m)


def save(m, pf):
    f = data_file(m, "portfolio")
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(pf, ensure_ascii=False, indent=2), encoding="utf-8")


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


def price_chart(m, df):
    hover = alt.selection_point(nearest=True, on="pointerover", fields=["날짜"], empty=False)
    base = alt.Chart(df).encode(
        x=alt.X("날짜:T", title=None, axis=alt.Axis(grid=False, format="%y.%m.%d")),
        y=alt.Y("종가:Q", title=None, scale=alt.Scale(zero=False), axis=axis(m)),
    )
    line = base.mark_line(color=LINE_COLOR, strokeWidth=2)
    hit = base.mark_rule(opacity=0).encode(
        tooltip=[alt.Tooltip("날짜:T", format="%Y-%m-%d"), tip(m, "종가:Q", "종가")]
    ).add_params(hover)
    rule = base.mark_rule(color="gray", strokeWidth=1).transform_filter(hover)
    dot = base.mark_point(color=LINE_COLOR, filled=True, size=70).transform_filter(hover)
    return (line + hit + rule + dot).properties(height=320)


# ---------- 화면 ----------
labels = {v["label"]: k for k, v in MARKETS.items()}
picked = st.segmented_control("시장", list(labels), default=MARKETS["US"]["label"], key="market",
                              label_visibility="collapsed")
m = MARKETS[labels[picked or MARKETS["US"]["label"]]]
mk = m["key"]
pf = load(m)
rate = usd_krw()

st.title(f"📈 {m['title']} 모의투자")
st.caption(f"가상의 {money(m, m['start_cash'], 0)}으로 실제 {m['title'][:2]} 주가를 사고팔아 보는 연습장 · {m['fee_text']} · "
           f"주가는 Yahoo Finance 기준({m['delay']}) · 장 시간 {m['hours']}")

tab_trade, tab_bot, tab_bt = st.tabs(["💸 모의투자", "🤖 자동매매", "🧪 백테스트"])
sym_key = f"sym_{mk}"

# 백테스트·자동매매 탭을 먼저 그림 (모의투자 탭에서 st.stop()이 나와도 보이도록)
with tab_bt:
    backtest.render(m, st.session_state.get(sym_key, m["default"]))

with tab_bot:
    bot_tab.render(m, quote)

with tab_trade:
    REFRESH = {"30초": "30s", "1분": "60s", "끄기": None}
    auto = st.segmented_control("🔄 가격 자동 새로고침", list(REFRESH), default="30초", key="refresh")
    run_every = REFRESH.get(auto or "끄기")

    def evaluate():
        """보유 종목을 현재가로 평가 (파일에서 최신 상태를 다시 읽음)."""
        cur_pf = load(m)
        rows, stock_value, cost_total = [], 0.0, 0.0
        for s, h in cur_pf["holdings"].items():
            qq = quote(s)
            cur = qq["price"] if qq else h["cost"] / h["qty"]
            value = cur * h["qty"]
            stock_value += value
            cost_total += h["cost"]
            rows.append({"종목": short(m, s), "수량": h["qty"], "평균단가": h["cost"] / h["qty"], "현재가": cur,
                         "평가금액": value, "평가손익": value - h["cost"],
                         "수익률(%)": (value / h["cost"] - 1) * 100})
        return cur_pf, rows, stock_value, cost_total

    @st.fragment(run_every=run_every)
    def summary():
        cur_pf, rows, stock_value, cost_total = evaluate()
        total = cur_pf["cash"] + stock_value
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("총 자산", money(m, total), f"{(total / m['start_cash'] - 1) * 100:+.2f}% (시작 대비)")
        c2.metric("현금", money(m, cur_pf["cash"]))
        c3.metric("주식 평가금액", money(m, stock_value),
                  f"{money(m, stock_value - cost_total)} 평가손익" if rows else None)
        if mk == "US":
            c4.metric(f"원화 환산 총자산 (환율 ₩{rate:,.1f})" if rate else "원화 환산 총자산",
                      f"₩{total * rate:,.0f}" if rate else "-")
        else:
            c4.metric(f"달러 환산 총자산 (환율 ₩{rate:,.1f})" if rate else "달러 환산 총자산",
                      f"${total / rate:,.0f}" if rate else "-")
        st.caption(f"마지막 업데이트 {datetime.now().strftime('%H:%M:%S')}"
                   + (f" · {auto}마다 자동 새로고침" if run_every else " · 자동 새로고침 꺼짐"))

    summary()

    st.divider()
    left, right = st.columns([3, 2], gap="large")

    with left:
        st.subheader("🔍 종목 보기")
        if sym_key not in st.session_state:
            st.session_state[sym_key] = m["default"]
        btns = st.columns(5) + st.columns(5)
        for b, s in zip(btns, m["popular"]):
            if b.button(short(m, s), width="stretch", key=f"pop_{s}"):
                st.session_state[sym_key] = s
                st.session_state[f"typed_{mk}"] = short(m, s) if mk == "KR" else s
        if f"typed_{mk}" not in st.session_state:
            st.session_state[f"typed_{mk}"] = short(m, st.session_state[sym_key]) if mk == "KR" else st.session_state[sym_key]
        typed = st.text_input(m["input_help"], key=f"typed_{mk}")
        sym = resolve(m, typed)
        q = quote(sym) if sym else None
        if not q:
            st.error(f"'{typed}' 종목을 찾지 못했어요. "
                     + ("6자리 종목 코드나 정확한 이름으로 다시 입력해 주세요." if mk == "KR" else "티커를 다시 확인해 주세요."))
            st.stop()
        st.session_state[sym_key] = sym
        disp = name_of(m, sym, q["name"])

        @st.fragment(run_every=run_every)
        def live_price(s):
            lq = quote(s) or q
            chg = (lq["price"] / lq["prev"] - 1) * 100
            st.metric(f"{disp} ({s.split('.')[0]})", money(m, lq["price"]), f"{chg:+.2f}% (전일 대비)")

        live_price(sym)
        period = st.radio("기간", list(PERIODS), index=2, horizontal=True, label_visibility="collapsed")
        st.altair_chart(price_chart(m, history(sym, PERIODS[period])), width="stretch")

    with right:
        st.subheader("💸 사고팔기")
        held = pf["holdings"].get(sym, {"qty": 0})["qty"]
        st.write(f"**{disp}** 현재가 {money(m, q['price'])} · 보유 {held}주 · 현금 {money(m, pf['cash'])}")
        max_buy = int(pf["cash"] // (q["price"] * (1 + m["fee_buy"])))
        qty = st.number_input("수량 (주)", min_value=1, value=1, step=1, key=f"qty_{mk}")
        gross = q["price"] * qty
        fee_b, fee_s = gross * m["fee_buy"], gross * m["fee_sell"]
        st.caption(f"주문금액 {money(m, gross)} · 살 때 비용 {money(m, fee_b)} / 팔 때 비용 {money(m, fee_s)} · "
                   f"최대 매수 가능 {max_buy}주")

        b1, b2 = st.columns(2)
        if b1.button("🟥 매수", width="stretch", type="primary", key=f"buy_{mk}"):
            if gross + fee_b > pf["cash"]:
                st.error("현금이 부족해요.")
            else:
                h = pf["holdings"].setdefault(sym, {"qty": 0, "cost": 0.0})
                h["qty"] += qty
                h["cost"] += gross + fee_b
                pf["cash"] -= gross + fee_b
                pf["history"].append({"시간": datetime.now().strftime("%Y-%m-%d %H:%M"), "구분": "매수",
                                      "종목": short(m, sym), "수량": qty, "단가": q["price"], "금액": gross + fee_b,
                                      "실현손익": None})
                save(m, pf)
                st.success(f"{disp} {qty}주 매수 완료!")
                st.rerun()
        if b2.button("🟦 매도", width="stretch", key=f"sell_{mk}"):
            if qty > held:
                st.error(f"보유 수량({held}주)보다 많이 팔 수 없어요.")
            else:
                h = pf["holdings"][sym]
                avg = h["cost"] / h["qty"]
                got = gross - fee_s
                profit = got - avg * qty
                h["qty"] -= qty
                h["cost"] -= avg * qty
                if h["qty"] == 0:
                    del pf["holdings"][sym]
                pf["cash"] += got
                pf["history"].append({"시간": datetime.now().strftime("%Y-%m-%d %H:%M"), "구분": "매도",
                                      "종목": short(m, sym), "수량": qty, "단가": q["price"], "금액": got,
                                      "실현손익": profit})
                save(m, pf)
                st.success(f"{disp} {qty}주 매도 완료! 실현손익 {money(m, profit)}")
                st.rerun()
        st.caption("🟥 매수 / 🟦 매도 — 한국식 색 표시예요.")

    st.divider()
    st.subheader("💼 내 보유 종목")

    @st.fragment(run_every=run_every)
    def holdings_table():
        _, rows, _, _ = evaluate()
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
                c: col(m, c) for c in ["평균단가", "현재가", "평가금액", "평가손익"]
            } | {"수익률(%)": st.column_config.NumberColumn(format="%+.2f%%")})
        else:
            st.info("아직 보유한 종목이 없어요. 위에서 종목을 골라 매수해 보세요.")

    holdings_table()

    st.subheader("🧾 거래 내역")
    if pf["history"]:
        hist_df = pd.DataFrame(pf["history"][::-1])
        realized = sum(x["실현손익"] or 0 for x in pf["history"])
        st.caption(f"총 {len(pf['history'])}건 · 누적 실현손익 {money(m, realized)}")
        st.dataframe(hist_df, hide_index=True, width="stretch",
                     column_config={c: col(m, c) for c in ["단가", "금액", "실현손익"]})
    else:
        st.caption("거래 내역이 없어요.")

    with st.expander("⚙️ 처음부터 다시 시작"):
        st.write(f"{m['label']} 계좌의 모든 보유 종목과 거래 내역을 지우고 현금 {money(m, m['start_cash'], 0)}으로 "
                 f"되돌립니다. (시작일 {pf['created']})")
        if st.checkbox("정말 초기화할게요", key=f"reset_ck_{mk}") and st.button("초기화", key=f"reset_{mk}"):
            save(m, new_portfolio(m))
            st.rerun()
