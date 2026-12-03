"""S5 - two stochastics: fast (nf,3,3) with 30/70 levels for the entry, slow (ns,9,9) with 20/80
for confirmation. Long: fast %K crosses up through 30 while the slow %K is rising and was <= 20
within the last `m` bars ("rising from the oversold zone"; ASSUMPTION). Short mirrored.
Exit: the opposite fast signal (fast %K crosses down through 70 for longs, up through 30 for shorts)."""
import pandas as pd

from .indicators import cross_down, cross_up, prev

NAME = "S5 two stochastics"
PARAM_COUNT = 9          # fast n/smooth/d/level, slow n/smooth/d/level, m
DEFAULT = {"nf": 5, "ns": 21, "m": 3}
GRID = [{"nf": f, "ns": s, "m": m} for f in (5, 9) for s in (21, 34) for m in (3, 10)]


def signals(ctx, nf=5, ns=21, m=3, **_):
    fk, _ = ctx.stoch(nf, 3, 3)
    sk, _ = ctx.stoch(ns, 9, 9)
    rising, falling = sk > prev(sk), sk < prev(sk)
    was_os = pd.Series(sk).rolling(m).min().to_numpy() <= 20
    was_ob = pd.Series(sk).rolling(m).max().to_numpy() >= 80
    le = cross_up(fk, 30) & rising & was_os
    se = cross_down(fk, 70) & falling & was_ob
    return {"le": le, "se": se, "xl": cross_down(fk, 70), "xs": cross_up(fk, 30)}
