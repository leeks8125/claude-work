"""🤖 자동매매 탭 — 봇 계좌 현황, 매매 기록, 규칙의 과거 성적 (시장별)."""
import altair as alt
import pandas as pd
import streamlit as st

import bot
from markets import axis, col, money, short

TASK_NAME = "StockSimBot"


@st.cache_data(ttl=86400, show_spinner=False)
def cached_backtest(mk):
    return bot.backtest(mk, 5)


def perf_chart(m, eq, bh, start):
    names = ["자동매매 규칙", "5종목 사서 들고 있기"]
    df = pd.DataFrame({names[0]: eq, names[1]: bh}).rename_axis("날짜").reset_index()
    long = df.melt("날짜", var_name="방식", value_name="금액")
    hover = alt.selection_point(nearest=True, on="pointerover", fields=["날짜"], empty=False)
    x = alt.X("날짜:T", title=None, axis=alt.Axis(grid=False, format="%y.%m"))
    lines = alt.Chart(long).mark_line(strokeWidth=2).encode(
        x=x, y=alt.Y("금액:Q", title=None, axis=axis(m)),
        color=alt.Color("방식:N", scale=alt.Scale(domain=names, range=["#2563eb", "#ea580c"]),
                        legend=alt.Legend(orient="top", title=None)))
    base = alt.Chart(pd.DataFrame({"y": [start]})).mark_rule(color="gray", strokeDash=[2, 2]).encode(y="y:Q")
    hit = alt.Chart(df).mark_rule(opacity=0).encode(
        x="날짜:T", tooltip=[alt.Tooltip("날짜:T", format="%Y-%m-%d")] +
        [alt.Tooltip(f"{n}:Q", format=",.0f", title=f"{n} ({m['cur']})") for n in names]).add_params(hover)
    rule = alt.Chart(df).mark_rule(color="gray").encode(x="날짜:T").transform_filter(hover)
    return (lines + base + hit + rule).properties(height=300)


def render(m, quote):
    mk = m["key"]
    r = bot.RULES[mk]
    start = r["start_cash"]
    st.subheader(f"🤖 자동매매 ({m['label']})")
    st.caption("정해진 규칙대로 봇이 **자동매매 전용 가상 계좌**에서 알아서 사고팔아요. 직접 거래하는 계좌와는 따로예요.")

    s = bot.load_state(mk)
    with st.container(border=True):
        st.markdown("**📏 규칙**")
        for line in bot.rules_text(mk):
            st.markdown(f"- {line}")

    c1, c2 = st.columns([1, 2])
    on = c1.toggle("자동매매 켜기", value=s.get("enabled", True), key=f"bot_enabled_{mk}")
    if on != s.get("enabled", True):
        s["enabled"] = on
        bot.save_state(mk, s)
        st.rerun()
    c2.caption(f"마지막 확인: {s.get('last_check') or '아직 없음'} · {s.get('last_note') or ''}")
    st.caption(f"⏰ 윈도우 작업 스케줄러가 **장 시작 후 2시간 동안 1분마다** 봇을 실행해요(작업 이름 `{TASK_NAME}`, "
               f"미장·국장 함께). 이 시간({m['bot_window_text'].split(': ')[-1]})에 **PC가 켜져 있어야** 해요. "
               f"시세가 {m['delay']}이라 1분마다 봐도 실제보다 조금 늦은 가격이에요.")

    rows, stock_value = [], 0.0
    for sym, h in s["holdings"].items():
        q = quote(sym)
        cur = q["price"] if q else h["entry"]
        value = cur * h["qty"]
        stock_value += value
        rows.append({"종목": short(m, sym), "수량": h["qty"], "산 가격": h["entry"], "현재가": cur,
                     "익절 가격": h["entry"] * (1 + r["take_profit"]),
                     "손절 가격": h["entry"] * (1 - r["stop_loss"]),
                     "평가손익": value - h["cost"], "수익률(%)": (value / h["cost"] - 1) * 100, "산 시각": h["bought"]})
    total = s["cash"] + stock_value
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("봇 총 자산", money(m, total), f"{(total / start - 1) * 100:+.2f}% (시작 대비)")
    m2.metric("현금", money(m, s["cash"]))
    m3.metric("보유 종목", f"{len(rows)}개", money(m, stock_value) + " 평가금액", delta_color="off")
    sells = [x for x in s["history"] if x["구분"] == "매도"]
    win = sum(1 for x in sells if (x["실현손익"] or 0) > 0)
    m4.metric("매도 횟수 / 승률", f"{len(sells)}번", f"승률 {win / len(sells) * 100:.0f}%" if sells else None,
              delta_color="off")

    st.markdown("**💼 봇이 들고 있는 종목**")
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
            c: col(m, c) for c in ["산 가격", "현재가", "익절 가격", "손절 가격", "평가손익"]
        } | {"수익률(%)": st.column_config.NumberColumn(format="%+.2f%%")})
    else:
        st.caption("지금은 들고 있는 종목이 없어요. 규칙에 맞는 순간이 오면 봇이 사요.")

    st.markdown("**🧾 봇의 매매 기록**")
    if s["history"]:
        hdf = pd.DataFrame(s["history"][::-1]).drop(columns=["코드"], errors="ignore")
        st.dataframe(hdf, hide_index=True, width="stretch",
                     column_config={c: col(m, c) for c in ["단가", "금액", "실현손익"]})
    else:
        st.caption("아직 매매 기록이 없어요.")

    with st.expander("📈 이 규칙의 과거 성적 (최근 5년 백테스트)"):
        with st.spinner("계산 중..."):
            eq, bh, tr = cached_backtest(mk)
        a, b = bot.summary(eq, start), bot.summary(bh, start)
        k1, k2, k3 = st.columns(3)
        k1.metric("자동매매 규칙", money(m, a["최종 금액"], 0), f"{a['총 수익률(%)']:+.1f}%")
        k2.metric("5종목 사서 들고 있기", money(m, b["최종 금액"], 0), f"{b['총 수익률(%)']:+.1f}%")
        k3.metric("가장 크게 떨어졌을 때", f"{a['최대 낙폭(%)']:.1f}%", f"들고 있기는 {b['최대 낙폭(%)']:.1f}%",
                  delta_color="off")
        st.altair_chart(perf_chart(m, eq, bh, start), width="stretch")
        if len(tr):
            st.caption(f"매매 {len(tr)}번 · 승률 {(tr['수익률(%)'] > 0).mean() * 100:.0f}% · "
                       + " · ".join(f"{k} {v}번" for k, v in tr["이유"].value_counts().items()))
        st.info("이 규칙은 떨어질 때만 사서 대부분 현금으로 쉬기 때문에, 크게 떨어지는 일은 적지만 "
                "꾸준히 오르는 시장에서는 그냥 들고 있기보다 수익이 훨씬 작았어요. 과거 결과가 앞으로를 보장하지 않아요.")

    with st.expander("🛠️ 기록 보기 / 초기화"):
        lf = bot.log_file(mk)
        if lf.exists():
            lines = lf.read_text(encoding="utf-8").splitlines()[-30:]
            st.code("\n".join(lines) or "(비어 있음)", language=None)
        if st.checkbox("봇 계좌를 처음부터 다시 시작할게요", key=f"bot_reset_ck_{mk}") and \
                st.button("봇 계좌 초기화", key=f"bot_reset_{mk}"):
            fresh = bot.new_state(mk)
            fresh["enabled"] = s.get("enabled", True)
            bot.save_state(mk, fresh)
            bot.log(mk, "봇 계좌 초기화")
            st.rerun()
