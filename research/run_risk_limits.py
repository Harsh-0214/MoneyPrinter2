"""More risk with looser safety limits: where is the sweet spot? (Dec 4 2026)

    python research/run_risk_limits.py

At 4% the brake, the 12% open-risk cap and the margin cap already bind, so raising risk alone
did nothing (4/5/6/8%: reshuffled typical month 5.24 / 5.22 / 5.19 / 4.78). Here the limits move
with the risk. Five live markets (SPX500 back, at half the FX risk as live: 2% when FX is 4%).

Grid: risk 4-8% x open-risk cap 12-30% x brake (live / scaled with risk / loose / off) x
margin cap 70 / 85% x max leverage 14 / 20; emergency stop at -28% stays (the brake 'off'
variant still has it). Every setting replayed on 2021-23, 2024-25 and 2026; the best ones also
on 300 reshuffled 2021-25 orders (paired seeds), which is what decides: typical month, unlucky
month (1 in 10) and the 1-in-100 worst drop.
"""
import itertools
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from run_portfolio import load_trades, replay, stats  # noqa: E402

LIVE = {"EURUSD", "GBPUSD", "XAUUSD", "USDJPY", "SPX500"}
PERIODS = [("hist", "2021", "2024"), ("hist", "2024", "2026"), ("mt5", "2026", "2027")]
RISKS = [4, 5, 6, 7, 8]
CAPS = [12, 16, 20, 25, 30]
BRAKES = ["live", "scaled", "loose", "off"]
MARGINS = [70, 85]
LEVS = [14, 20]


def brake(kind, r):
    if kind == "live":
        return [[8, 2.0], [15, 1.0], [20, 0.5]]
    if kind == "scaled":                       # same drop levels, caps grow with the risk
        return [[8, r / 2], [15, r / 4], [20, r / 8]]
    if kind == "loose":                        # brakes later
        return [[12, r / 2], [20, r / 4], [25, r / 8]]
    return []


def setting(live0, r, cap, bk, mg):
    lv = dict(live0)
    lv["risk_brake"], lv["max_open_risk_pct"], lv["max_margin_used_pct"] = brake(bk, r), cap, mg
    return lv


def weights(trades):
    return {u: 0.5 for u in trades.unit.unique() if u.startswith("SPX500")}


def mc(trades, r, lv, lev, n=300, seed=7):
    rng = np.random.default_rng(seed)
    w = weights(trades)
    groups = {u: np.asarray(g) for u, g in trades.groupby("unit").groups.items()}
    base_r = trades["r_multiple"].to_numpy()
    geos, dds = [], []
    for _ in range(n):
        t = trades.copy()
        rr = base_r.copy()
        for idx in groups.values():
            rr[idx] = rng.permutation(base_r[idx])
        t["r_multiple"] = rr
        s = stats(replay(t, r, lv, lev, weights=w)[0])
        geos.append(s["geo_month"])
        dds.append(s["maxdd"])
    geos, dds = np.array(geos), np.array(dds)
    return dict(typical=round(float(np.median(geos)), 2), unlucky=round(float(np.percentile(geos, 10)), 2),
                dd_typ=round(float(np.median(dds)), 1), dd_1in100=round(float(np.percentile(dds, 1)), 1),
                past30=round(float((dds <= -30).mean() * 100), 1), past40=round(float((dds <= -40).mean() * 100), 1))


def main():
    cfg = yaml.safe_load(open("config.yaml"))
    live0 = dict(cfg["live"])
    P = []
    for src, a, b in PERIODS:
        t = load_trades(cfg, src)
        P.append(t[t.market.isin(LIVE) & (t.entry_time >= a) & (t.entry_time < b)].sort_values("entry_time")
                 .reset_index(drop=True))
    full = pd.concat([P[0], P[1]]).reset_index(drop=True)
    rows = []
    for r, cap, bk, mg, lev in itertools.product(RISKS, CAPS, BRAKES, MARGINS, LEVS):
        lv = setting(live0, r, cap, bk, mg)
        row = dict(risk=r, cap=cap, brake=bk, margin=mg, lev=lev)
        for k, t in enumerate(P):
            s = stats(replay(t, r, lv, lev, weights=weights(t))[0])
            row[f"m{k}"], row[f"dd{k}"] = s["geo_month"], s["maxdd"]
        rows.append(row)
    df = pd.DataFrame(rows)
    live = df[(df.risk == 4) & (df.cap == 12) & (df.brake == "live") & (df.margin == 70) & (df.lev == 14)].iloc[0]
    df["min_gain"] = pd.concat([df[f"m{k}"] - live[f"m{k}"] for k in range(3)], axis=1).min(axis=1)
    df["worst_dd"] = df[["dd0", "dd1", "dd2"]].min(axis=1)
    live = df.loc[live.name]
    df["pass"] = (df.min_gain > 0) & (df.worst_dd >= live.worst_dd - 2)
    df["up_all"] = df.min_gain > 0
    pd.set_option("display.width", 220)
    cols = ["risk", "cap", "brake", "margin", "lev", "m0", "m1", "m2", "dd0", "dd1", "dd2", "min_gain"]
    print("LIVE:", live[cols].to_dict())
    print(f"{len(df)} settings; higher avg month in all 3 periods: {int(df.up_all.sum())}; "
          f"and worst drop within 2 points: {int(df['pass'].sum())}")
    df.to_csv("results/risk_limits.csv", index=False)

    # reshuffle test: live, every pass, and the best few per worst-drop band among the rest
    cand = [live.name] + list(df[df["pass"]].sort_values("min_gain", ascending=False).index[:15])
    up = df[df.up_all & ~df["pass"]].copy()
    for lo, hi in ((-25, -20), (-30, -25), (-35, -30), (-45, -35)):
        band = up[(up.worst_dd < hi) & (up.worst_dd >= lo)]
        cand += list(band.sort_values("min_gain", ascending=False).index[:6])
    for r in RISKS:                     # each risk level with everything loosened as far as tested
        cand += list(df[(df.risk == r) & (df.cap == 30) & (df.margin == 85) & (df.lev == 20)].index)
    seen, out = set(), []
    for i in cand:
        if i in seen:
            continue
        seen.add(i)
        x = df.loc[i]
        lv = setting(live0, int(x.risk), float(x.cap), x.brake, float(x.margin))
        m = mc(full, float(x.risk), lv, float(x.lev))
        rec = dict(x[cols].to_dict(), **m)
        out.append(rec)
        print(rec, flush=True)
    res = pd.DataFrame(out)
    res.to_csv("results/risk_limits_mc.csv", index=False)
    print("\nReshuffled 2021-25 (300 orders), sorted by typical month:")
    print(res.sort_values("typical", ascending=False).to_string(index=False))
    print("\nBest typical month for each 1-in-100 drop limit:")
    for lim in (-25, -30, -35, -40, -50):
        ok = res[res.dd_1in100 >= lim]
        if len(ok):
            b = ok.sort_values("typical", ascending=False).iloc[0]
            print(f"  1-in-100 drop no worse than {lim}%: {b[['risk', 'cap', 'brake', 'margin', 'lev']].to_dict()} "
                  f"typical {b.typical} unlucky {b.unlucky} dd_typ {b.dd_typ} dd_1in100 {b.dd_1in100} "
                  f"periods {b.m0}/{b.m1}/{b.m2}")


if __name__ == "__main__":
    main()
