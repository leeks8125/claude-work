"""백테스트 탭 — 과거 가격으로 '이 규칙대로 사고팔았다면?'을 계산."""
import altair as alt
import pandas as pd
import streamlit as st
import yfinance as yf

START = 10_000.0
INTERVALS = {"1일 (장기 투자)": "1d", "1시간 (단타)": "1h"}
UNIT_WORD = {"1d": "일", "1h": "시간"}
# 야후 무료 데이터: 1시간 단위는 최근 730일까지만 제공
PERIODS = {
    "1d": {"1년": 365, "3년": 365 * 3, "5년": 365 * 5, "10년": 365 * 10},
    "1h": {"1개월": 30, "3개월": 90, "6개월": 180, "1년": 365, "2년": 729},
}
DEFAULT_PERIOD = {"1d": "5년", "1h": "6개월"}
MA, RSI = "이동평균선 교차", "RSI (많이 떨어지면 사고, 많이 오르면 팔기)"
STRATEGY_COLOR = "#2563eb"   # 내 전략 (파랑)
HOLD_COLOR = "#ea580c"       # 그냥 들고 있기 (주황)
BUY_COLOR, SELL_COLOR = "#dc2626", "#2563eb"  # 한국식: 매수 빨강, 매도 파랑


# ---------- 계산 (화면과 분리해 테스트 가능) ----------
@st.cache_data(ttl=3600, show_spinner=False)
def load_prices(sym, interval, days):
    start = (pd.Timestamp.now() - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    h = yf.Ticker(sym).history(start=start, interval=interval)
    if h.empty:
        return None
    idx = h.index
    if idx.tz is not None:
        idx = idx.tz_convert("America/New_York").tz_localize(None)
    return pd.Series(h["Close"].values, index=idx, name="close").dropna()


def positions(close, strategy, p):
    """각 봉 종가 시점에 '보유(1) / 현금(0)' 중 무엇을 원하는지."""
    if strategy == MA:
        short = close.rolling(p["short"]).mean()
        long = close.rolling(p["long"]).mean()
        return (short > long).astype(int)
    delta = close.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / p["n"], adjust=False).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1 / p["n"], adjust=False).mean()
    rsi = 100 - 100 / (1 + up / down)
    pos, out = 0, []
    for r in rsi.values:
        if pos == 0 and r < p["low"]:
            pos = 1
        elif pos == 1 and r > p["high"]:
            pos = 0
        out.append(pos)
    return pd.Series(out, index=close.index)


def simulate(close, pos, fee):
    """종가에 사고팔고, 소수점 주식까지 살 수 있다고 가정. 거래할 때마다 금액의 fee만큼 수수료."""
    c = close.values
    e, prev, fees, eq, trades, entry = START, 0, 0.0, [], [], None
    for i, want in enumerate(pos.values):
        if i > 0 and prev:
            e *= c[i] / c[i - 1]
        if want != prev:
            f = e * fee
            e -= f
            fees += f
            if want:
                entry = (close.index[i], c[i], e + f)
            else:
                trades.append({"산 시점": entry[0], "산 가격": entry[1], "판 시점": close.index[i],
                               "판 가격": c[i], "수익률(%)": (e / entry[2] - 1) * 100})
                entry = None
        prev = want
        eq.append(e)
    if entry:
        trades.append({"산 시점": entry[0], "산 가격": entry[1], "판 시점": None,
                       "판 가격": None, "수익률(%)": (e / entry[2] - 1) * 100})
    return pd.Series(eq, index=close.index), fees, trades


def stats(eq, n_trades, fees):
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    total = eq.iloc[-1] / START - 1
    cagr = (eq.iloc[-1] / START) ** (1 / years) - 1 if years >= 0.5 else None
    mdd = (eq / eq.cummax() - 1).min()
    return {"최종 금액": eq.iloc[-1], "총 수익률(%)": total * 100,
            "연평균 수익률(%)": cagr * 100 if cagr is not None else None,
            "최대 낙폭(%)": mdd * 100, "매매 횟수": n_trades, "낸 수수료": fees}


def run(close, strategy, p, fee):
    pos = positions(close, strategy, p)
    eq_fee, fees, trades = simulate(close, pos, fee)
    eq_free, _, _ = simulate(close, pos, 0.0)
    n = int(pos.diff().abs().fillna(pos.iloc[0]).sum())
    hold = START * (1 - fee) * close / close.iloc[0]
    table = pd.DataFrame({
        "내 전략 (수수료 포함)": stats(eq_fee, n, fees),
        "내 전략 (수수료 없음)": stats(eq_free, n, 0.0),
        "그냥 들고 있기": stats(hold, 1, START * fee),
    }).T
    curves = pd.DataFrame({"내 전략 (수수료 포함)": eq_fee, "내 전략 (수수료 없음)": eq_free,
                           "그냥 들고 있기": hold})
    return table, curves, trades, pos


# ---------- 차트 ----------
def equity_chart(curves):
    names = list(curves.columns)
    wide = curves.rename_axis("시점").reset_index()
    long = wide.melt("시점", var_name="방식", value_name="금액")
    color = alt.Color("방식:N", scale=alt.Scale(domain=names, range=[STRATEGY_COLOR, STRATEGY_COLOR, HOLD_COLOR]),
                      legend=alt.Legend(orient="top", title=None))
    dash = alt.StrokeDash("방식:N", scale=alt.Scale(domain=names, range=[[1, 0], [5, 4], [1, 0]]), legend=None)
    x = alt.X("시점:T", title=None, axis=alt.Axis(grid=False, format="%y.%m.%d"))
    y = alt.Y("금액:Q", title=None, scale=alt.Scale(zero=False),
              axis=alt.Axis(format="$,.0f", gridOpacity=0.25, domain=False, ticks=False))
    lines = alt.Chart(long).mark_line(strokeWidth=2).encode(x=x, y=y, color=color, strokeDash=dash)
    start_rule = alt.Chart(pd.DataFrame({"y": [START]})).mark_rule(color="gray", strokeDash=[2, 2]).encode(y="y:Q")
    hover = alt.selection_point(nearest=True, on="pointerover", fields=["시점"], empty=False)
    tips = [alt.Tooltip("시점:T", format="%Y-%m-%d %H:%M")] + [alt.Tooltip(f"{n}:Q", format="$,.0f") for n in names]
    hit = alt.Chart(wide).mark_rule(opacity=0).encode(x="시점:T", tooltip=tips).add_params(hover)
    rule = alt.Chart(wide).mark_rule(color="gray").encode(x="시점:T").transform_filter(hover)
    return (lines + start_rule + hit + rule).properties(height=340)


def trades_chart(close, pos):
    df = close.rename("가격").rename_axis("시점").reset_index()
    change = pos.diff().fillna(pos.iloc[0]).values
    df["매매"] = ["매수" if v > 0 else "매도" if v < 0 else None for v in change]
    x = alt.X("시점:T", title=None, axis=alt.Axis(grid=False, format="%y.%m.%d"))
    y = alt.Y("가격:Q", title=None, scale=alt.Scale(zero=False),
              axis=alt.Axis(format="$,.0f", gridOpacity=0.25, domain=False, ticks=False))
    line = alt.Chart(df).mark_line(color="#94a3b8", strokeWidth=1.5).encode(x=x, y=y)
    marks = alt.Chart(df.dropna(subset=["매매"])).mark_point(filled=True, size=70, opacity=1).encode(
        x=x, y=y,
        shape=alt.Shape("매매:N", scale=alt.Scale(domain=["매수", "매도"], range=["triangle-up", "triangle-down"]),
                        legend=alt.Legend(orient="top", title=None)),
        color=alt.Color("매매:N", scale=alt.Scale(domain=["매수", "매도"], range=[BUY_COLOR, SELL_COLOR]), legend=None),
        tooltip=[alt.Tooltip("시점:T", format="%Y-%m-%d %H:%M"), "매매:N", alt.Tooltip("가격:Q", format="$,.2f")])
    return (line + marks).properties(height=300)


# ---------- 화면 ----------
def render(default_sym="AAPL"):
    st.subheader("🧪 전략 백테스트")
    st.caption("과거 가격으로 '이 규칙대로 사고팔았다면 얼마가 됐을까?'를 계산해요. "
               "⚠️ 과거에 잘 됐다고 앞으로도 잘 된다는 보장은 없어요.")

    c1, c2, c3 = st.columns([1, 1.3, 1.7])
    sym = c1.text_input("종목 (티커)", value=default_sym, key="bt_sym").strip().upper()
    unit = c2.segmented_control("데이터 단위", list(INTERVALS), default=list(INTERVALS)[0], key="bt_unit")
    interval = INTERVALS[unit or list(INTERVALS)[0]]
    plist = PERIODS[interval]
    plabel = c3.segmented_control("기간", list(plist), default=DEFAULT_PERIOD[interval], key=f"bt_period_{interval}")
    days = plist[plabel or DEFAULT_PERIOD[interval]]
    w = UNIT_WORD[interval]

    c4, c5 = st.columns([1, 1.4], gap="large")
    strategy = c4.radio("전략", [MA, RSI], key="bt_strategy")
    fee_pct = c4.number_input("수수료 (살 때·팔 때 각각, %)", 0.0, 2.0, 0.25, 0.05, key="bt_fee")
    with c5:
        if strategy == MA:
            short = st.slider(f"단기 평균 ({w})", 2, 50, 5, key="bt_short")
            long = st.slider(f"장기 평균 ({w})", 5, 200, 20, key="bt_long")
            p = {"short": short, "long": long}
            st.caption(f"📘 최근 {short}{w} 평균 가격이 {long}{w} 평균보다 높아지면 **사고**, 낮아지면 **전부 팔아요**. "
                       "오르는 흐름을 따라가는 방법이에요.")
            if short >= long:
                st.warning("단기 평균은 장기 평균보다 짧아야 해요.")
                return
        else:
            n = st.slider(f"RSI 계산 기간 ({w})", 2, 30, 14, key="bt_n")
            low, high = st.slider("살 때 / 팔 때 기준", 5, 95, (30, 70), key="bt_band")
            p = {"n": n, "low": low, "high": high}
            st.caption(f"📘 RSI는 최근 {n}{w} 동안 오른 힘과 내린 힘을 0~100으로 나타낸 숫자예요. "
                       f"**{low} 아래**(많이 떨어짐)면 사고, **{high} 위**(많이 오름)면 팔아요.")

    if not sym:
        return
    with st.spinner("과거 가격 불러오는 중..."):
        close = load_prices(sym, interval, days)
    if close is None or len(close) < 30:
        st.error(f"'{sym}'의 가격 데이터를 가져오지 못했어요. 티커를 확인해 주세요.")
        return

    fee = fee_pct / 100
    table, curves, trades, pos = run(close, strategy, p, fee)
    st.caption(f"{close.index[0]:%Y-%m-%d} ~ {close.index[-1]:%Y-%m-%d} · 가격 {len(close):,}개 · 시작 자금 ${START:,.0f} · "
               "종가에 사고팔고 소수점 주식까지 살 수 있다고 가정")

    mine, free, hold = table.iloc[0], table.iloc[1], table.iloc[2]
    gap = mine["최종 금액"] - hold["최종 금액"]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("내 전략 (수수료 포함)", f"${mine['최종 금액']:,.0f}", f"{mine['총 수익률(%)']:+.1f}%")
    m2.metric("그냥 들고 있기", f"${hold['최종 금액']:,.0f}", f"{hold['총 수익률(%)']:+.1f}%")
    m3.metric("매매 횟수", f"{int(mine['매매 횟수'])}번")
    m4.metric("낸 수수료", f"${mine['낸 수수료']:,.0f}",
              f"수수료 없었다면 ${free['최종 금액'] - mine['최종 금액']:,.0f} 더", delta_color="off")

    if gap >= 0:
        st.success(f"이 기간에는 **내 전략**이 그냥 들고 있기보다 ${gap:,.0f} 더 많았어요. "
                   "다른 기간·종목에서도 그런지 꼭 바꿔 가며 확인해 보세요.")
    else:
        st.info(f"이 기간에는 **그냥 들고 있기**가 내 전략보다 ${-gap:,.0f} 더 많았어요.")
    if mine["낸 수수료"] > START * 0.1:
        st.warning(f"💸 수수료로만 ${mine['낸 수수료']:,.0f}(시작 자금의 {mine['낸 수수료'] / START * 100:.0f}%)를 냈어요. "
                   "자주 사고팔수록 수수료가 수익을 크게 깎아요.")

    st.markdown("**💰 자산 변화** (점선 = 수수료가 없었다면)")
    st.altair_chart(equity_chart(curves), width="stretch")

    st.markdown("**📍 언제 사고 팔았나**")
    st.altair_chart(trades_chart(close, pos), width="stretch")

    st.markdown("**📊 결과 비교**")
    st.dataframe(table, width="stretch", column_config={
        "최종 금액": st.column_config.NumberColumn(format="$%.0f"),
        "총 수익률(%)": st.column_config.NumberColumn(format="%+.1f%%"),
        "연평균 수익률(%)": st.column_config.NumberColumn(format="%+.1f%%"),
        "최대 낙폭(%)": st.column_config.NumberColumn(format="%.1f%%", help="가장 높았던 때보다 가장 많이 떨어졌던 정도"),
        "매매 횟수": st.column_config.NumberColumn(format="%d"),
        "낸 수수료": st.column_config.NumberColumn(format="$%.0f"),
    })

    with st.expander(f"🧾 매매 기록 ({len(trades)}건)"):
        if trades:
            tdf = pd.DataFrame(trades)
            win = (tdf["수익률(%)"] > 0).mean() * 100
            st.caption(f"이긴 매매 비율(승률) {win:.0f}% · 마지막 줄의 '판 시점'이 비어 있으면 아직 보유 중")
            st.dataframe(tdf[::-1], hide_index=True, width="stretch", column_config={
                "산 가격": st.column_config.NumberColumn(format="$%.2f"),
                "판 가격": st.column_config.NumberColumn(format="$%.2f"),
                "수익률(%)": st.column_config.NumberColumn(format="%+.2f%%"),
            })
        else:
            st.caption("이 기간에는 규칙에 맞는 매매가 한 번도 없었어요.")
