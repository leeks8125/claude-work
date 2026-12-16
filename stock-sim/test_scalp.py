"""단타(1분봉) 봇 테스트 — 인터넷 없이 돌아감.  실행: python test_scalp.py"""
import pandas as pd

import bot

T0 = pd.Timestamp("2026-12-16 09:00", tz="Asia/Seoul")


def series(vals, start=T0):
    return pd.Series(vals, index=pd.date_range(start, periods=len(vals), freq="1min"), dtype=float)


def dip_then_up(last=None):
    """싸게 많이 거래된 뒤(VWAP 낮음) 올랐다가, 20분 연속 떨어지고 한 번 반등 → RSI가 30을 위로 뚫음."""
    vals = [100.0] * 20 + [100 + i for i in range(1, 11)] + [110 - (i + 1) * 0.4 for i in range(20)]
    vals.append(last if last is not None else vals[-1] + 0.2)
    vol = [10000] * 20 + [500] * (len(vals) - 20)
    return series(vals), series(vol)


def test_signal_cross_up():
    c, v = dip_then_up()
    ok, r, vwap = bot.scalp_signal(c, v)
    assert ok, (r, vwap, c.iloc[-1])


def test_signal_below_vwap():
    c, v = dip_then_up()
    v[:] = 1000                                      # 거래량이 고르면 VWAP ≈ 104
    c.iloc[-1] = 102.2                               # 반등했지만 VWAP 아래
    ok, r, vwap = bot.scalp_signal(c, v)
    assert c.iloc[-1] < vwap and not ok, (r, vwap)


def test_signal_short_series():
    c = series([100, 99, 98, 99])
    ok, _, _ = bot.scalp_signal(c, series([1000] * 4))
    assert not ok


def test_signal_zero_volume():
    c, _ = dip_then_up()
    ok, _, _ = bot.scalp_signal(c, series([0] * len(c)))
    assert not ok


def test_exit_values():
    assert bot.scalp_exit(104.0, 100.0).startswith("익절")
    assert bot.scalp_exit(97.9, 100.0).startswith("손절")
    assert bot.scalp_exit(103.5, 100.0) is None and bot.scalp_exit(98.5, 100.0) is None


# ---------- Task 2: 실제 계좌 판단 ----------
import tempfile
from pathlib import Path

bot.BOT_DATA = Path(tempfile.mkdtemp())     # 진짜 기록은 건드리지 않음
bot.notify = lambda *a, **k: None
TODAY = "2026-12-16"
bot.market_day = lambda mk: TODAY


def bars_for(sym_vals):
    """{sym: (closes, vols)} → live_prices가 주는 모양 {"Close": DataFrame, "Volume": DataFrame}."""
    c = pd.DataFrame({k: v[0] for k, v in sym_vals.items()})
    v = pd.DataFrame({k: v[1] for k, v in sym_vals.items()})
    return {"Close": c, "Volume": v}


def fresh_state():
    return bot.new_state("KR", "_scalp")


def at(hhmm):
    return pd.Timestamp(f"{TODAY} {hhmm}", tz="Asia/Seoul")


def test_decide_buys_on_signal():
    c, v = dip_then_up()                         # 마지막 봉 09:40 → 매수 가능 시간
    s = fresh_state()
    bot.scalp_decide("KR", s, bars_for({"A.KS": (c, v)}), {"A.KS": c.iloc[-1]}, {"A.KS": "에이"}, at("09:41"))
    assert "A.KS" in s["holdings"], s["last_note"]
    h = s["holdings"]["A.KS"]
    assert h["qty"] * h["entry"] <= 10_000_000 * 0.2 and h["day"] == TODAY
    assert s["equity"][TODAY] > 0


def test_decide_take_profit():
    s = fresh_state()
    bot.trade("KR", s, "매수", "A.KS", 10, 100.0, "시험", acct="_scalp"); s["holdings"]["A.KS"]["day"] = TODAY
    c = series([100.0] * 30 + [104.5])
    bot.scalp_decide("KR", s, bars_for({"A.KS": (c, series([1000] * 31))}), {"A.KS": 104.5}, {}, at("10:00"))
    assert "A.KS" not in s["holdings"] and s["history"][-1]["이유"].startswith("익절")


def test_decide_liquidates_before_close():
    s = fresh_state()
    bot.trade("KR", s, "매수", "A.KS", 10, 100.0, "시험", acct="_scalp"); s["holdings"]["A.KS"]["day"] = TODAY
    c = series([100.2] * 31)
    bot.scalp_decide("KR", s, bars_for({"A.KS": (c, series([1000] * 31))}), {"A.KS": 100.2}, {}, at("15:21"))
    assert not s["holdings"] and "장 마감" in s["history"][-1]["이유"]


def test_decide_liquidates_missing_price():
    s = fresh_state()
    bot.trade("KR", s, "매수", "B.KS", 10, 100.0, "시험", acct="_scalp"); s["holdings"]["B.KS"]["day"] = TODAY
    c = series([100.0] * 31)
    bot.scalp_decide("KR", s, bars_for({"A.KS": (c, series([1000] * 31))}), {"A.KS": 100.0}, {}, at("15:25"))
    assert not s["holdings"] and s["history"][-1]["단가"] == 100.0


def test_decide_sells_yesterdays_leftover():
    s = fresh_state()
    bot.trade("KR", s, "매수", "A.KS", 10, 100.0, "시험", acct="_scalp"); s["holdings"]["A.KS"]["day"] = "2026-12-15"
    c = series([100.3] * 31)
    bot.scalp_decide("KR", s, bars_for({"A.KS": (c, series([1000] * 31))}), {"A.KS": 100.3}, {}, at("10:00"))
    assert not s["holdings"]


def test_decide_max_two_buys():
    c, v = dip_then_up()
    s = fresh_state()
    for _ in range(2):   # 오늘 이미 2번 사고판 종목
        bot.trade("KR", s, "매수", "A.KS", 1, 100.0, "시험", acct="_scalp")
        bot.trade("KR", s, "매도", "A.KS", 1, 100.0, "시험", acct="_scalp")
    bot.scalp_decide("KR", s, bars_for({"A.KS": (c, v)}), {"A.KS": c.iloc[-1]}, {}, at("09:41"))
    assert "A.KS" not in s["holdings"]


def test_no_entry_late():
    c, v = dip_then_up()
    c.index = c.index + pd.Timedelta(hours=6)    # 마지막 봉 15:10 → 마감 30분 전 이후라 안 삼
    v.index = c.index
    s = fresh_state()
    bot.scalp_decide("KR", s, bars_for({"A.KS": (c, v)}), {"A.KS": c.iloc[-1]}, {}, at("15:11"))
    assert not s["holdings"]



def test_decide_records_last_prices():
    """페이지·장 마감 요약이 보유 종목을 지금 가격으로 계산할 수 있게 last_prices를 저장해야 함."""
    s = fresh_state()
    bot.trade("KR", s, "매수", "A.KS", 10, 100.0, "시험", acct="_scalp"); s["holdings"]["A.KS"]["day"] = TODAY
    c = series([101.0] * 31)
    bot.scalp_decide("KR", s, bars_for({"A.KS": (c, series([1000] * 31))}), {"A.KS": 101.0}, {}, at("10:00"))
    assert s["last_prices"].get("A.KS") == 101.0


def test_scalp6_rules():
    """+6%/-3% 계좌는 자기 규칙으로 판단해야 함 (+4.5%에선 안 팔고, +6%에서 팖)."""
    assert bot.SCALP_ACCTS["_scalp"]["take_profit"] == 0.04 and bot.SCALP_ACCTS["_scalp"]["stop_loss"] == 0.02
    p6 = bot.SCALP_ACCTS["_scalp6"]
    assert p6["take_profit"] == 0.06 and p6["stop_loss"] == 0.03
    s = bot.new_state("KR", "_scalp6")
    bot.trade("KR", s, "매수", "A.KS", 10, 100.0, "시험", acct="_scalp6"); s["holdings"]["A.KS"]["day"] = TODAY
    c = series([100.0] * 30 + [104.5])
    bot.scalp_decide("KR", s, bars_for({"A.KS": (c, series([1000] * 31))}), {"A.KS": 104.5}, {}, at("10:00"), p6, "_scalp6")
    assert "A.KS" in s["holdings"]
    bot.scalp_decide("KR", s, bars_for({"A.KS": (c, series([1000] * 31))}), {"A.KS": 106.1}, {}, at("10:01"), p6, "_scalp6")
    assert "A.KS" not in s["holdings"] and s["history"][-1]["이유"].startswith("익절 +6%")
    bot.save_state("KR", s, "_scalp6")
    saved = bot.load_state("KR", "_scalp6")
    assert saved["take_profit"] == 0.06 and saved["stop_loss"] == 0.03 and saved["strategy"] == "scalp"
    assert bot.state_file("KR", "_scalp6").name == "bot_portfolio_kr_scalp6.json"
    assert "+6% 익절" in " ".join(bot.rules_text("KR", "_scalp6"))


def test_scalp_amount_accounts():
    """단타 4%·6% 모두 시작 금액별 계좌 (국장 100만·1000만·1억, 미장 $1,000·$10,000·$100,000)."""
    kr = {"_scalp": 1e7, "_scalp_1m": 1e6, "_scalp_100m": 1e8, "_scalp6": 1e7, "_scalp6_1m": 1e6, "_scalp6_100m": 1e8}
    us = {"_scalp": 1e4, "_scalp_1k": 1e3, "_scalp_100k": 1e5, "_scalp6": 1e4, "_scalp6_1k": 1e3, "_scalp6_100k": 1e5}
    for mk, want in (("KR", kr), ("US", us)):
        got = {a: bot.start_cash(mk, a) for a in bot.ACCOUNTS[mk] if bot.is_scalp(a)}
        assert got == want, (mk, got)
        for a in want:
            assert a in bot.ACCOUNT_LABEL and bot.SCALP_ACCTS[a]["take_profit"] == (0.06 if a.startswith("_scalp6") else 0.04)
    assert bot.state_file("KR", "_scalp_1m").name == "bot_portfolio_kr_scalp_1m.json"
    assert bot.state_file("US", "_scalp6_100k").name == "bot_portfolio_scalp6_100k.json"


def test_scalp_records_skipped():
    """100만원 계좌는 한 번에 20만원까지 — 1주가 더 비싸면 '못 산 종목'에 하루 한 번 기록."""
    c, v = dip_then_up()
    c = c * 3000; s = bot.new_state("KR", "_scalp_1m")      # 1주 ≈ 30만원
    for _ in range(2):
        bot.scalp_decide("KR", s, bars_for({"A.KS": (c, v)}), {"A.KS": c.iloc[-1]}, {"A.KS": "에이"}, at("09:41"),
                         bot.SCALP_ACCTS["_scalp_1m"], "_scalp_1m")
    assert not s["holdings"] and len(s.get("skipped", [])) == 1 and s["skipped"][0]["종목"] == "에이"


def test_scalp_not_in_swing():
    for mk in ("KR", "US"):
        assert "_scalp" in bot.ACCOUNTS[mk] and "_scalp6" in bot.ACCOUNTS[mk]
    assert bot.is_scalp("_scalp") and bot.is_scalp("_scalp6") and not bot.is_scalp("") and not bot.is_scalp("_1m")
    called = []
    bot.decide = lambda mk, a, *x: called.append(("swing", a)) or ""
    bot.scalp_decide = lambda mk, s, bars, prices, names, now, p, acct: called.append(("scalp", acct, p["take_profit"])) or ""
    bot.in_window = lambda mk, now=None: True
    bot.load_universe = lambda mk: [{"sym": "A.KS", "name": "에이"}]
    c, v = dip_then_up()
    bot.live_prices = lambda mk, t: ({"A.KS": 100.0}, True, bars_for({"A.KS": (c, v)}))
    bot.daily_closes = lambda mk, t: {}
    bot.check_once("KR")
    assert ("scalp", "_scalp", 0.04) in called and ("scalp", "_scalp6", 0.06) in called
    assert ("scalp", "_scalp_1m", 0.04) in called and ("scalp", "_scalp6_100m", 0.06) in called
    assert not any(k == "swing" and bot.is_scalp(a) for k, a, *_ in called)
    assert sum(1 for k, *_ in called if k == "swing") == 3 and sum(1 for k, *_ in called if k == "scalp") == 6

if __name__ == "__main__":
    tests = [(k, v) for k, v in dict(globals()).items() if k.startswith("test_") and callable(v)]
    bad = 0
    for k, f in tests:
        try:
            f(); print("PASS", k)
        except Exception as e:
            bad += 1; print("FAIL", k, repr(e))
    print(f"{len(tests) - bad}/{len(tests)} passed")
    raise SystemExit(1 if bad else 0)
