"""Risk per strategy group on the whole account (Dec 4 2026).

    python research/run_risk_mix.py

Groups: London (EURUSD + GBPUSD Sweep/Breakout), GBP dip-buy, gold (all 4 units), USDJPY.
Each group gets 2..6% risk (the live brake, open-risk cap, margin and leverage limits stay as
they are). Every mix is replayed on 2021-23, 2024-25 (histdata) and 2026 (broker data).

Pass rule (as always): higher average month than live (all 4%) in all three periods, and the
worst drop no more than 2 points deeper in any. Walk-forward: choose on 2021-23 alone, then
look at 2024-25 and 2026 untouched.
"""
import itertools
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from run_portfolio import load_trades, monte_carlo, replay, stats  # noqa: E402

LIVE = {"EURUSD", "GBPUSD", "XAUUSD", "USDJPY"}
GROUP = {"EURUSD": "london", "GBPUSD": "london", "GBPUSD:pullback": "dip", "XAUUSD": "gold",
         "XAUUSD:fast": "gold", "XAUUSD:add20": "gold", "XAUUSD:add55": "gold", "USDJPY": "jpy"}
PERIODS = [("hist", "2021", "2024"), ("hist", "2024", "2026"), ("mt5", "2026", "2027")]
LEVELS = [2, 3, 4, 5, 6]


def periods(cfg):
    out = []
    for src, a, b in PERIODS:
        t = load_trades(cfg, src)
        t = t[t.market.isin(LIVE) & (t.entry_time >= a) & (t.entry_time < b)].reset_index(drop=True)
        out.append(t)
    return out


def run(tr, mix, live, ml, base=4.0):
    w = {u: mix[g] / base for u, g in GROUP.items()}
    eq, _ = replay(tr, base, live, ml, weights=w)
    return stats(eq)


def main():
    cfg = yaml.safe_load(open("config.yaml"))
    live, ml = dict(cfg["live"]), float(cfg["risk"]["max_leverage"])
    P = periods(cfg)
    rows = []
    for lo, dp, go, jp in itertools.product(LEVELS, repeat=4):
        mix = {"london": lo, "dip": dp, "gold": go, "jpy": jp}
        r = dict(london=lo, dip=dp, gold=go, jpy=jp)
        for k, tr in enumerate(P):
            s_ = run(tr, mix, live, ml)
            r[f"m{k}"], r[f"dd{k}"] = s_["geo_month"], s_["maxdd"]
        rows.append(r)
    df = pd.DataFrame(rows)
    base = df[(df.london == 4) & (df.dip == 4) & (df.gold == 4) & (df.jpy == 4)].iloc[0]
    up = (df.m0 > base.m0) & (df.m1 > base.m1) & (df.m2 > base.m2)
    dd_ok = (df.dd0 >= base.dd0 - 2) & (df.dd1 >= base.dd1 - 2) & (df.dd2 >= base.dd2 - 2)
    dd_same = (df.dd0 >= base.dd0) & (df.dd1 >= base.dd1) & (df.dd2 >= base.dd2)
    df["pass"], df["dd_no_worse"] = up & dd_ok, up & dd_same
    df["worst_dd"] = df[["dd0", "dd1", "dd2"]].min(axis=1)
    df["min_gain"] = pd.concat([df.m0 - base.m0, df.m1 - base.m1, df.m2 - base.m2], axis=1).min(axis=1)
    pd.set_option("display.width", 200)
    cols = ["london", "dip", "gold", "jpy", "m0", "m1", "m2", "dd0", "dd1", "dd2", "min_gain"]
    print("LIVE (all 4%):", base[cols[4:10]].to_dict())
    print(f"\n{len(df)} mixes; pass: {int(df['pass'].sum())}; pass with no deeper drop anywhere: "
          f"{int(df.dd_no_worse.sum())}")
    print("\nPassing, by smallest gain across the 3 periods (robustness first):")
    print(df[df["pass"]].sort_values("min_gain", ascending=False)[cols].head(15).to_string(index=False))
    print("\nPassing with no deeper drop in any period:")
    print(df[df.dd_no_worse].sort_values("min_gain", ascending=False)[cols].head(10).to_string(index=False))
    # walk-forward: best 2021-23 month with 2021-23 drop no deeper than live's + 2
    wf = df[df.dd0 >= base.dd0 - 2].sort_values("m0", ascending=False).head(5)
    print("\nWalk-forward (best on 2021-23 only, then the untouched periods):")
    print(wf[cols].to_string(index=False))
    # per-group sensitivity: change one group, keep the rest at 4%
    print("\nOne group at a time (others 4%):")
    for g in ("london", "dip", "gold", "jpy"):
        others = [x for x in ("london", "dip", "gold", "jpy") if x != g]
        sub = df[(df[others] == 4).all(axis=1)].sort_values(g)
        print(f"-- {g}")
        print(sub[[g, "m0", "m1", "m2", "dd0", "dd1", "dd2"]].to_string(index=False))
    df.to_csv("results/risk_mix.csv", index=False)
    best = df[df["pass"]].sort_values("min_gain", ascending=False).head(3)
    for _, r in best.iterrows():
        mix = {k: r[k] for k in ("london", "dip", "gold", "jpy")}
        w = {u: mix[g] / 4.0 for u, g in GROUP.items()}
        tr = pd.concat([P[0], P[1]]).reset_index(drop=True)
        mc = monte_carlo_w(tr, live, ml, w)
        print("MC 2021-25", mix, mc)
    mc0 = monte_carlo_w(pd.concat([P[0], P[1]]).reset_index(drop=True), live, ml, None)
    print("MC 2021-25 LIVE", mc0)


def monte_carlo_w(trades, live, ml, w, n=300, seed=1):
    import numpy as np
    rng = np.random.default_rng(seed)
    dds, geos = [], []
    for _ in range(n):
        t = trades.copy()
        for u, g in t.groupby("unit").groups.items():
            idx = np.asarray(g)
            t.loc[idx, "r_multiple"] = rng.permutation(t.loc[idx, "r_multiple"].to_numpy())
        eq, _ = replay(t, 4.0, live, ml, weights=w)
        s_ = stats(eq)
        dds.append(s_["maxdd"])
        geos.append(s_["geo_month"])
    dds, geos = np.array(dds), np.array(geos)
    return dict(typical=round(float(np.median(geos)), 2), unlucky_p10=round(float(np.percentile(geos, 10)), 2),
                dd_median=round(float(np.median(dds)), 1), dd_1in100=round(float(np.percentile(dds, 1)), 1))


if __name__ == "__main__":
    main()
