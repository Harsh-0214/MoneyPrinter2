"""S6 - %K/%D crossover in the extreme zone, with the trend, ATR risk management.
Long: %K crosses above %D with both < 20, and the trend filter is up ("ema100": close > EMA(100);
"mid90": close > the 90-day range midpoint). Short mirrored (> 80, trend down). No entries filled
21:00-06:00 UTC (low liquidity; ASSUMPTION, fixed, not tuned). Initial stop `atr_k` x ATR(14);
the stop then trails the best price since entry by `atr_k` x ATR(14); that is the only exit.
Sized by fixed % risk: see the "1%-risk" columns (the unlevered columns use fixed size)."""
import numpy as np

from .indicators import prev

NAME = "S6 cross + trend + ATR trail"
PARAM_COUNT = 10         # stoch n/smooth/d/zone, trend type + length, hours window (2), ATR n, ATR k
DEFAULT = {"n": 14, "trend": "ema100", "atr_k": 3.0}
GRID = [{"n": n, "trend": t, "atr_k": a} for n in (9, 14, 21) for t in ("ema100", "mid90") for a in (2.0, 3.0, 4.0)]


def signals(ctx, n=14, trend="ema100", atr_k=3.0, **_):
    k, d = ctx.stoch(n)
    kp, dp = prev(k), prev(d)
    ref = ctx.ema(100) if trend == "ema100" else ctx.midpoint(90)
    hours_ok = (ctx.entry_hour >= 6) & (ctx.entry_hour < 21)
    le = (kp <= dp) & (k > d) & (k < 20) & (d < 20) & (ctx.c > ref) & hours_ok
    se = (kp >= dp) & (k < d) & (k > 80) & (d > 80) & (ctx.c < ref) & hours_ok
    a = atr_k * ctx.atr(14)
    return {"le": le, "se": se, "xl": None, "xs": None, "stop": a, "trail": True}
