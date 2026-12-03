"""S3 - stochastic + MACD(12,26,9) confirmation. Long: %K crosses up through `lower` AND the MACD
histogram > 0; short mirrored (ASSUMPTION: the source wording is ambiguous). Exit when either
condition stops holding: the histogram turns <= 0 or %K falls back below `lower` (shorts mirrored)."""
from .indicators import cross_down, cross_up

NAME = "S3 stoch + MACD"
PARAM_COUNT = 7          # stoch 4 + MACD 3
DEFAULT = {"n": 14, "lower": 20}
GRID = [{"n": n, "lower": lv} for n in (9, 14, 21) for lv in (20, 30)]


def signals(ctx, n=14, lower=20, **_):
    k, _d = ctx.stoch(n)
    hist = ctx.macd_hist()
    upper = 100 - lower
    return {"le": cross_up(k, lower) & (hist > 0), "se": cross_down(k, upper) & (hist < 0),
            "xl": (hist <= 0) | (k < lower), "xs": (hist >= 0) | (k > upper)}
