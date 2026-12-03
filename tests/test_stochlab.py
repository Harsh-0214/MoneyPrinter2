"""stochlab harness: next-bar fills, stops, no lookahead from higher timeframes."""
import numpy as np
import pandas as pd

from stochlab import harness as H
from stochlab.indicators import Ctx, cross_up


def _ctx(closes, opens=None, highs=None, lows=None, start="2024-01-01 00:00"):
    idx = pd.date_range(start, periods=len(closes), freq="1h", tz="UTC")
    c = np.asarray(closes, float)
    o = np.asarray(opens if opens is not None else c, float)
    df = pd.DataFrame({"open": o, "high": np.asarray(highs if highs is not None else np.maximum(o, c), float),
                       "low": np.asarray(lows if lows is not None else np.minimum(o, c), float), "close": c}, index=idx)
    ctx = Ctx(df, "1h", "4h", 0.0001)
    ctx.cost_pips = 1.0
    return ctx


def test_signal_on_close_fills_next_open():
    ctx = _ctx([1.0, 1.0, 1.0, 1.0], opens=[1.0, 1.1, 1.2, 1.3])
    le = np.array([True, False, False, False])
    xl = np.array([False, False, True, False])
    t = H.simulate(ctx, {"le": le, "se": None, "xl": xl, "xs": None})
    assert len(t) == 1 and t.ei[0] == 1 and t.entry[0] == 1.1 and t.xi[0] == 3 and t.exit[0] == 1.3


def test_stop_fills_at_stop_or_gap_open():
    # long at 1.10 (bar 1 open), stop 0.05 -> 1.05; bar 2 gaps open at 1.00 -> filled at 1.00
    ctx = _ctx([1.1, 1.1, 1.0, 1.0], opens=[1.1, 1.10, 1.00, 1.0], lows=[1.1, 1.09, 0.99, 1.0])
    t = H.simulate(ctx, {"le": np.array([True, False, False, False]), "se": None,
                         "stop": np.full(4, 0.05)})
    assert t.reason[0] == "stop" and t.xi[0] == 2 and abs(t.exit[0] - 1.00) < 1e-12


def test_reverse_and_costs():
    ctx = _ctx([1.0] * 5, opens=[1.0, 1.0, 1.01, 1.02, 1.02])
    le = np.array([True, False, False, False, False])
    se = np.array([False, True, False, False, False])
    t = H.simulate(ctx, {"le": le, "se": se, "xl": se, "xs": le})
    assert list(t.side) == [1, -1]                         # stop-and-reverse at the same open
    assert abs(t.cost1[0] - 0.0001 / 1.0) < 1e-12


def test_htf_uses_only_closed_candles():
    # H4 candle 00:00-04:00 is bullish; a base bar at 02:00 (closes 03:00) must not see it
    ctx = _ctx([1.0, 1.1, 1.2, 1.3, 1.3, 1.3, 1.3, 1.3])
    v = ctx.htf("candle")
    assert np.isnan(v[2]) and v[3] == 1                    # bar 03:00 closes at 04:00 -> candle closed


def test_cross_up():
    x = np.array([10, 19, 21, 25, 18, 22], float)
    assert list(np.where(cross_up(x, 20))[0]) == [2, 5]
