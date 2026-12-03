"""S4 - contrarian stochastic + Keltner channel (for ranging markets).
Keltner = EMA(20) +/- `band` x ATR(10) (ASSUMPTION: parameters not given). Long when the close
crosses back above the lower band and %K(n) was below 10 on the bar before (the bar that closed
outside; ASSUMPTION); short mirrored with %K > 90 and the upper band. Exit at the close reaching
the EMA midline, or an ATR stop `stop` x ATR(10) from the entry."""
from .indicators import prev

NAME = "S4 stoch + Keltner (contrarian)"
PARAM_COUNT = 7          # stoch n, smooth, level 10/90, EMA, ATR n, band, stop
DEFAULT = {"n": 34, "band": 2.0, "stop": 2.0}
GRID = [{"n": n, "band": b, "stop": s} for n in (21, 34, 55) for b in (1.5, 2.0, 2.5) for s in (1.5, 3.0)]


def signals(ctx, n=34, band=2.0, stop=2.0, **_):
    k, _d = ctx.stoch(n)
    mid, a = ctx.ema(20), ctx.atr(10)
    lo_b, up_b = mid - band * a, mid + band * a
    c, cp, kp = ctx.c, prev(ctx.c), prev(k)
    le = (kp < 10) & (cp < prev(lo_b)) & (c >= lo_b)
    se = (kp > 90) & (cp > prev(up_b)) & (c <= up_b)
    return {"le": le, "se": se, "xl": c >= mid, "xs": c <= mid, "stop": stop * a}
