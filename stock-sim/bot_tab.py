"""🤖 자동매매 탭 — 봇 계좌 현황, 매매 기록, 규칙의 과거 성적 (시장별).

봇은 GitHub Actions에서 돌고 기록을 GitHub(stock-sim/bot-data/)에 저장한다.
이 탭은 GitHub의 최신 기록을 읽어서 보여준다 (못 읽으면 내 PC의 파일).
"""
import json
import urllib.request

import altair as alt
import pandas as pd
import streamlit as st

import bot
from markets import axis, col, money, short

RAW = "https://raw.githubusercontent.com/leeks8125/claude-work/main/stock-sim/bot-data/"
WEB_PAGE = "https://leeks8125.github.io/claude-work/stock-bot/"
ACTIONS = "https://github.com/leeks8125/claude-work/actions/workflows/stock-bot.yml"


@st.cache_data(ttl=60, show_spinner=False)
def fetch(name):
    """GitHub에 저장된 봇 기록 (1분 캐시). 실패하면 None."""
    try:
        with urllib.request.urlopen(RAW + name, timeout=5) as r:
            return r.read().decode("utf-8")
    except Exception:
        return None


def load_remote_state(mk):
    text = fetch(bot.state_file(mk).name)
    return (json.loads(text), True) if text else (bot.load_state(mk), False)


@st.cache_data(ttl=86400, show_spinner=False)
def cached_backtest(mk):
    text = fetch(bot.universe_file(mk).name)          # 봇이 오늘 쓰는 종목 목록 (GitHub)
    uni = json.loads(text)["list"] if text else bot.fetch_universe(mk)
    return bot.backtest(mk, 5, tickers=[u["sym"] for u in uni])


def perf_chart(m, eq, bh, start):
    names = ["자동매매 규칙", "같은 종목 나눠 사서 들고 있기"]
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

    s, remote = load_remote_state(mk)
    with st.container(border=True):
        st.markdown("**📏 규칙**")
        for line in bot.rules_text(mk):
            st.markdown(f"- {line}")

    st.caption(f"마지막 확인: {s.get('last_check') or '아직 없음'} · {s.get('last_note') or ''}"
               + ("" if remote else " (GitHub 기록을 못 읽어서 이 PC의 파일을 보여줘요)"))
    st.caption(f"⏰ 봇은 **GitHub 서버**에서 정규장 시작부터 끝까지 1분마다 돌아요 "
               f"({m['bot_window_text'].split(': ')[-1]}). **PC를 꺼도 돼요.** 기록은 약 10분마다(매매하면 바로) 저장돼요. "
               f"GitHub 예약이라 시작이 몇 분 늦을 수 있고, 시세가 {m['delay']}이에요. "
               f"[📱 휴대폰으로 보기]({WEB_PAGE}) · [⚙️ 실행 기록]({ACTIONS})")

    rows, stock_value = [], 0.0
    for sym, h in s["holdings"].items():
        q = quote(sym)
        cur = q["price"] if q else s.get("last_prices", {}).get(sym, h["entry"])
        value = cur * h["qty"]
        stock_value += value
        rows.append({"종목": s.get("names", {}).get(sym, short(m, sym)), "수량": h["qty"], "산 가격": h["entry"], "현재가": cur,
                     **({"절반 익절가": h["entry"] * (1 + r["half_profit"]) if not h.get("half_done") else None}
                        if r.get("half_profit") else {}),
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
            c: col(m, c) for c in ["산 가격", "현재가", "절반 익절가", "익절 가격", "손절 가격", "평가손익"]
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
        k2.metric("같은 종목 나눠 사서 들고 있기", money(m, b["최종 금액"], 0), f"{b['총 수익률(%)']:+.1f}%")
        k3.metric("가장 크게 떨어졌을 때", f"{a['최대 낙폭(%)']:.1f}%", f"들고 있기는 {b['최대 낙폭(%)']:.1f}%",
                  delta_color="off")
        st.altair_chart(perf_chart(m, eq, bh, start), width="stretch")
        if len(tr):
            st.caption(f"매매 {len(tr)}번 · 승률 {(tr['수익률(%)'] > 0).mean() * 100:.0f}% · "
                       + " · ".join(f"{k} {v}번" for k, v in tr["이유"].value_counts().items()))
        st.info("이 규칙은 떨어질 때만 사서 자주 손절하기 때문에, 그냥 들고 있기보다 수익이 훨씬 작았어요. "
                "또 종목을 '오늘' 거래대금 상위로 골랐기 때문에 과거에 이미 잘된 종목이 많이 들어 있어서, "
                "이 백테스트는 실제보다 좋게 나왔을 수 있어요. 과거 결과가 앞으로를 보장하지 않아요.")

    with st.expander("🛠️ 봇 로그 / 규칙 바꾸기·멈추기"):
        text = fetch(bot.log_file(mk).name) if remote else None
        if text is None and bot.log_file(mk).exists():
            text = bot.log_file(mk).read_text(encoding="utf-8")
        st.code("\n".join((text or "").splitlines()[-30:]) or "(아직 기록 없음)", language=None)
        st.markdown("규칙을 바꾸거나 봇을 멈추거나 계좌를 초기화하려면 Claude에게 말하면 돼요. "
                    "예: **\"자동매매 기준 바꿔줘\"**, **\"자동매매 멈춰줘\"**, **\"봇 계좌 초기화해줘\"**")
