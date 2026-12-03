"""S0 - classic overbought / oversold, stop-and-reverse (the control).
Long when %K crosses up through `lower`, short when it crosses down through `upper`; the opposite
signal closes the trade and reverses it."""
from .indicators import cross_down, cross_up

NAME = "S0 baseline OB/OS reverse"
PARAM_COUNT = 4          # stoch n, smooth, d, level (symmetric)
DEFAULT = {"n": 14, "lower": 20}
GRID = [{"n": n, "lower": lv} for n in (9, 14, 21) for lv in (20, 30)]


def signals(ctx, n=14, lower=20, **_):
    k, _d = ctx.stoch(n)
    le, se = cross_up(k, lower), cross_down(k, 100 - lower)
    return {"le": le, "se": se, "xl": se, "xs": le}
