"""S1 - S0 entries filtered by the midpoint of the last `days` daily candles' high-low range
(last CLOSED daily candles only). Longs only above the midpoint, shorts only below it
(ASSUMPTION: direction; the inverted filter runs as a sanity check and is never selected).
Exit "opposite": the next opposite %K cross (even if the filter blocks the new trade);
exit "extreme": %K reaches the opposite level."""
from .indicators import cross_down, cross_up

NAME = "S1 + range-midpoint filter"
PARAM_COUNT = 6          # S0's 4 + midpoint lookback + exit mode
DEFAULT = {"n": 14, "days": 90, "exit": "opposite"}
GRID = ([{"n": n, "days": dd, "exit": ex} for n in (9, 14, 21) for dd in (60, 90, 120) for ex in ("opposite", "extreme")]
        + [{"n": 14, "days": 90, "exit": ex, "invert": True, "sanity": True} for ex in ("opposite", "extreme")])


def entries(ctx, n=14, days=90, exit="opposite", invert=False, lower=20):
    k, _d = ctx.stoch(n)
    mid = ctx.midpoint(days)
    up, dn = ctx.c > mid, ctx.c < mid
    if invert:
        up, dn = dn, up
    raw_l, raw_s = cross_up(k, lower), cross_down(k, 100 - lower)
    if exit == "opposite":
        xl, xs = raw_s, raw_l
    else:
        xl, xs = k >= 100 - lower, k <= lower
    return {"le": raw_l & up, "se": raw_s & dn, "xl": xl, "xs": xs}


def signals(ctx, **p):
    p.pop("sanity", None)
    return entries(ctx, **p)
