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
    assert bot.scalp_exit(102.0, 100.0).startswith("익절")
    assert bot.scalp_exit(98.9, 100.0).startswith("손절")
    assert bot.scalp_exit(100.5, 100.0) is None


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
