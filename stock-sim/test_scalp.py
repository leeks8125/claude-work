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


def test_scalp_not_in_swing():
    assert "_scalp" in bot.ACCOUNTS["KR"] and "_scalp" in bot.ACCOUNTS["US"]
    assert bot.is_scalp("_scalp") and not bot.is_scalp("") and not bot.is_scalp("_1m")
    called = []
    bot.decide = lambda mk, a, *x: called.append(("swing", a)) or ""
    bot.scalp_decide = lambda mk, s, *x: called.append(("scalp", s.get("account"))) or ""
    bot.in_window = lambda mk, now=None: True
    bot.load_universe = lambda mk: [{"sym": "A.KS", "name": "에이"}]
    c, v = dip_then_up()
    bot.live_prices = lambda mk, t: ({"A.KS": 100.0}, True, bars_for({"A.KS": (c, v)}))
    bot.daily_closes = lambda mk, t: {}
    bot.save_state("KR", fresh_state(), "_scalp")
    bot.check_once("KR")
    assert ("scalp", "_scalp") in called and ("swing", "_scalp") not in called
    assert sum(1 for k, a in called if k == "swing") == len(bot.ACCOUNTS["KR"]) - 1



def test_signal_table_matches_live():
    """백테스트용 미리 계산한 신호가 실제 매매의 scalp_signal과 분마다 똑같아야 함."""
    c, v = dip_then_up()
    c2 = c.copy(); c2.iloc[::7] = float("nan")       # 거래 없는 분이 섞인 종목
    cd = pd.DataFrame({"A": c, "B": c2}); vd = pd.DataFrame({"A": v, "B": v})
    tab = bot.scalp_signal_table(cd, vd, bot.SCALP)
    for sym in "AB":
        for k in range(3, len(c)):
            cc = cd[sym].iloc[:k + 1].dropna()
            if cc.index[-1] != cd.index[k]:
                continue
            ok, r, w = bot.scalp_signal(cc, vd[sym].iloc[:k + 1], bot.SCALP)
            ok2, r2, w2 = tab[sym][cd.index[k]]
            assert ok == ok2 and (pd.isna(r) and pd.isna(r2) or abs(r - r2) < 1e-9), (sym, k, ok, ok2, r, r2)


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
