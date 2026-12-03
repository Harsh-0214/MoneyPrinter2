"""S2 - S1 plus a higher-timeframe trend filter (H4 on 1-hour bars, H1 on 15-min bars; last
CLOSED candle only). ASSUMPTION, both options: "candle" = that candle is bullish (longs) /
bearish (shorts); "ema" = its close is above / below the EMA(20) of that timeframe's closes.
One position at a time, fixed size."""
from .s1_midpoint import entries

NAME = "S2 S1 + HTF trend"
PARAM_COUNT = 8          # S1's 6 + HTF rule + EMA length
DEFAULT = {"n": 14, "htf": "candle", "exit": "opposite"}
GRID = [{"n": n, "htf": m, "exit": ex} for n in (9, 14, 21) for m in ("candle", "ema") for ex in ("opposite", "extreme")]


def signals(ctx, n=14, htf="candle", exit="opposite", days=90, **_):
    s = entries(ctx, n=n, days=days, exit=exit)
    t = ctx.htf(htf)
    s["le"] = s["le"] & (t > 0)
    s["se"] = s["se"] & (t < 0)
    return s
