"""화면 꾸미기 — 봇 현황 웹페이지와 같은 디자인 (통장식 거래 내역, 한국식 색)."""
import html

import streamlit as st

CSS = """
<style>
:root { --book:#eef5ec; --book-line:#cfdfcd; --book-ink:#2a3d33; --up:#cf2e2e; --down:#1f5fc0; }
@media (prefers-color-scheme: dark) {
  :root { --book:#17211c; --book-line:#26362c; --book-ink:#cfe3d4; --up:#f2716b; --down:#6fa2f0; }
}
h1 { font-weight:600 !important; letter-spacing:-0.02em; }
h2, h3 { font-weight:600 !important; letter-spacing:-0.01em; }
[data-testid="stMetricValue"] { font-weight:600; font-variant-numeric:tabular-nums; }
[data-testid="stMetricDelta"]:has([data-testid="stMetricDeltaIcon-Up"]) { color:var(--up) !important; background:color-mix(in srgb, var(--up) 14%, transparent) !important; }
[data-testid="stMetricDelta"]:has([data-testid="stMetricDeltaIcon-Down"]) { color:var(--down) !important; background:color-mix(in srgb, var(--down) 14%, transparent) !important; }
[data-testid="stMetric"] { border-top:2px solid currentColor; padding-top:8px; }
.book { background:var(--book); color:var(--book-ink); border-radius:6px 6px 3px 3px; padding:16px 16px 8px;
        box-shadow:0 1px 0 var(--book-line), 0 3px 0 -1px var(--book), 0 4px 0 -1px var(--book-line); margin-bottom:12px; }
.book-title { display:flex; flex-wrap:wrap; justify-content:space-between; gap:2px 12px; font-size:13px;
              padding-bottom:8px; margin-bottom:6px; border-bottom:2px solid var(--book-ink); }
.book-title b { font-size:15px; }
.book-scroll { overflow-x:auto; max-height:420px; overflow-y:auto; }
.book table { width:100%; border-collapse:collapse; font:400 13px/1.5 "IBM Plex Mono", monospace; color:var(--book-ink); }
.book th { font:500 12px/1.4 "IBM Plex Sans KR", sans-serif; text-align:right; padding:4px 8px 6px; opacity:.75;
           white-space:nowrap; position:sticky; top:0; background:var(--book); border:0; }
.book td { text-align:right; padding:7px 8px; border:0; border-top:1px dashed var(--book-line); white-space:nowrap; vertical-align:top; }
.book th:nth-child(-n+2), .book td:nth-child(-n+2) { text-align:left; }
.book td.memo { font-family:"IBM Plex Sans KR", sans-serif; white-space:normal; }
.book td.memo small { display:block; opacity:.7; font-size:12px; }
.book .t { opacity:.6; }
.book .out { color:var(--down); } .book .in, .book .up { color:var(--up); } .book .down { color:var(--down); }
[class*="st-key-sell_"] button { background:var(--down) !important; border-color:var(--down) !important; color:#fff !important; }
.book .empty { padding:10px 0 12px; font-family:"IBM Plex Sans KR", sans-serif; font-size:14px; opacity:.8; }
</style>
"""


def style():
    st.html(CSS)


def _num(m, v):
    return f"{abs(v):,.{m['dec']}f}"


def passbook(m, history, start, created, title, empty_text):
    """거래 내역을 통장처럼: 날짜 · 적요 · 거래금액(매수 −, 매도 +) · 잔액. 최근 거래가 위."""
    e = html.escape
    bal, rows = start, []
    for x in history:
        amt = x.get("금액") or x["수량"] * x["단가"]
        buy = x["구분"] == "매수"
        bal += -amt if buy else amt
        pl = x.get("실현손익")
        pl_html = "" if pl is None else f' <span class="{"up" if pl > 0 else "down" if pl < 0 else ""}">{"+" if pl >= 0 else "-"}{_num(m, pl)}</span>'
        why = f"<small>{e(str(x['이유']))}</small>" if x.get("이유") else f"<small>{m['cur']}{x['단가']:,.{m['dec']}f}에</small>"
        t = str(x.get("시간", ""))
        rows.append(f'<tr><td>{e(t[5:10])}<br><span class="t">{e(t[11:16])}</span></td>'
                    f'<td class="memo">{x["구분"]} {e(str(x["종목"]))} {x["수량"]}주{pl_html}{why}</td>'
                    f'<td class="{"out" if buy else "in"}">{"-" if buy else "+"}{_num(m, amt)}</td>'
                    f'<td>{_num(m, bal)}</td></tr>')
    rows.reverse()
    opened = str(created or "")
    rows.append(f'<tr><td>{e(opened[5:10])}</td><td class="memo">계좌 개설</td>'
                f'<td class="in">+{_num(m, start)}</td><td>{_num(m, start)}</td></tr>')
    body = (f'<div class="book-scroll"><table><tr><th>날짜</th><th>적요</th><th>거래금액</th><th>잔액</th></tr>'
            f'{"".join(rows)}</table></div>') if history else f'<div class="empty">{e(empty_text)}</div>'
    st.html(f'<div class="book"><div class="book-title"><b>{e(title)}</b>'
            f'<span>{e(opened[:10])} 개설 · 시작 {m["cur"]}{start:,.0f}</span></div>{body}</div>')
