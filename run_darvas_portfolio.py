"""Does a USDJPY Darvas-box unit improve the whole account? (Dec 3 2026)

    python run_darvas_portfolio.py [--mc 500]

The near-miss from run_fx_edges.py: daily Darvas box on USDJPY (daily candles built from broker H1 2010-2026, gaps filled from histdata). Box top = a
55-day high not exceeded for 3 days, bottom = the lowest low since; buy a daily close above the top
(sell mirrored below a 55-day low held 3 days), stop at the other side of the box, trailing to the
lowest low (highest high) of the last 10 days. Neighbours N=55 trail 20 and N=20 trail 10 shown too
(the 55/10 setting was the best of 16 on USDJPY, so it carries selection luck).
Cost 2.0 pips a round trip. Holds days to weeks, so two financing versions:
  price only (the demo charges no swap) and "+swap" = the USD-JPY 3-month rate gap (OECD) earned
  long / paid short, minus a 1%/yr broker markup either way.
Whole account = today's 4 markets (SPX500 removed) + the Darvas unit at 2 / 3 / 4% risk, through
run_portfolio.replay (risk brake, 12% open-risk cap, leverage and 70% margin caps, USDJPY 5% margin).
Pass (the portfolio rule): higher avg month in 2021-23, 2024-25 AND 2026, max DD no more than
2 points deeper in any. Writes results/darvas_portfolio.csv.
"""
import argparse

import numpy as np
import pandas as pd
import yaml

import run_portfolio as rp
from run_ibs_portfolio import P, fixed_stats

PIP, COST_PIPS = 0.01, 2.0


def darvas_trades(d, N, m, rates=None):
    h, lo, c, o = (d[x].to_numpy() for x in ("high", "low", "close", "open"))
    idx = d.index
    n = len(c)
    hh = pd.Series(h).rolling(N).max().to_numpy()
    ll = pd.Series(lo).rolling(N).min().to_numpy()
    age_hi = pd.Series(h).rolling(N).apply(lambda w: len(w) - 1 - np.argmax(w), raw=True).to_numpy()
    age_lo = pd.Series(lo).rolling(N).apply(lambda w: len(w) - 1 - np.argmin(w), raw=True).to_numpy()
    out, i = [], N
    while i < n - 1:
        side = 0
        a = int(age_hi[i - 1]) if not np.isnan(age_hi[i - 1]) else -1
        b = int(age_lo[i - 1]) if not np.isnan(age_lo[i - 1]) else -1
        if a >= 3 and c[i] > hh[i - 1]:
            side, stop = 1, lo[i - 1 - a:i].min()
        elif b >= 3 and c[i] < ll[i - 1]:
            side, stop = -1, h[i - 1 - b:i].max()
        if not side:
            i += 1
            continue
        e, dist, j = c[i], abs(c[i] - stop), i + 1
        while j < n:
            if side == 1 and lo[j] <= stop:
                px = min(stop, o[j])
                break
            if side == -1 and h[j] >= stop:
                px = max(stop, o[j])
                break
            if j == n - 1:
                px = c[j]
                break
            w0 = max(i + 1, j - m + 1)
            stop = max(stop, lo[w0:j + 1].min()) if side == 1 else min(stop, h[w0:j + 1].max())
            j += 1
        t0, t1 = idx[i] + pd.Timedelta("1D"), idx[j] + pd.Timedelta("1D")       # decided at the day's close (UTC)
        fin = 0.0
        if rates is not None:
            days = (t1 - t0).days
            per = t0.tz_localize(None).to_period("M")
            gap = (rates.loc[per, "USD"] - rates.loc[per, "JPY"]) if per in rates.index else 0.0
            fin = (side * gap - 0.01) * days / 365 * e                     # price units, per unit held
        R = (side * (px - e) - COST_PIPS * PIP + fin) / dist
        out.append({"entry_time": t0, "exit_time": t1, "side": side, "r_multiple": R,
                    "lev_per_1pct": 0.01 * e / dist, "hold_days": (t1 - t0).days})
        i = j + 1
    t = pd.DataFrame(out)
    t["unit"], t["market"] = "USDJPY:darvas", "USDJPY"
    return t


def load_rates():
    d = pd.read_csv("data/rates/oecd.csv")
    d = d[d.REF_AREA.isin(["USA", "JPN"])]
    p = d.pivot_table(index="TIME_PERIOD", columns="REF_AREA", values="OBS_VALUE").rename(columns={"USA": "USD", "JPN": "JPY"})
    p.index = pd.PeriodIndex(p.index, freq="M")
    return p.ffill() / 100


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mc", type=int, default=0)
    a = ap.parse_args()
    cfg = yaml.safe_load(open("config.yaml"))
    live, ml, base = dict(cfg["live"]), float(cfg["risk"]["max_leverage"]), float(cfg["risk"]["risk_per_trade_pct"])
    units = {u["key"] for u in __import__("fxbot.backtest", fromlist=["x"]).expand_units(cfg)}
    data = {}
    for s in ("hist", "mt5"):
        t = rp.load_trades(cfg, s)
        data[s] = t[t.unit.isin(units)].reset_index(drop=True)          # today's 4 markets (no SPX500)
        print(f"{s}: units {sorted(data[s].unit.unique())}")
    # the broker's D1 file has only 72 days of 2025: build days (22:00 UTC) from the gap-filled H1
    from run_stochlab import load_h1
    from stochlab.indicators import resample
    d = resample(load_h1("USDJPY"), "24h", offset="22h")
    print("USDJPY daily days per year:", d.groupby(d.index.year).size().to_dict())
    rates = load_rates()
    cands = {}
    for N, m in ((55, 10), (55, 20), (20, 10)):
        for fin in (False, True):
            t = darvas_trades(d, N, m, rates if fin else None)
            cands[f"Darvas {N}/{m}{' +swap' if fin else ''}"] = t
            x = t[t.entry_time >= "2021-01-01"]
            print(f"Darvas {N}/{m}{' +swap' if fin else ' price only'}: {len(t)} trades since {t.entry_time.min():%Y}, "
                  f"avg R {t.r_multiple.mean():+.3f}; 2021+: {len(x)} trades, R by year "
                  f"{x.groupby(x.entry_time.dt.year).r_multiple.sum().round(1).to_dict()}, avg hold {t.hold_days.mean():.0f} days")
    rows = []
    variants = [("baseline (4 markets)", None, 0)] + [(f"+ {k} at {r}%", k, r) for k in cands for r in (2, 3, 4)]
    for name, key, r in variants:
        row = {"variant": name}
        w = {"USDJPY:darvas": r / base} if key else None
        for p, (src, x, y) in P.items():
            t = data[src]
            if key:
                t = pd.concat([t, cands[key]])
            t = t[(t.entry_time >= x) & (t.entry_time < y)].sort_values("entry_time").reset_index(drop=True)
            eq, taken = rp.replay(t, base, live, ml, weights=w)
            s = fixed_stats(eq, x, y)
            row[f"{p} month%"], row[f"{p} DD%"] = s["geo_month"], s["maxdd"]
            if key:
                u = (t.unit == "USDJPY:darvas").to_numpy()
                row[f"{p} darvas taken"] = f"{int((taken & u).sum())}/{int(u.sum())}"
        if a.mc:
            t = data["hist"]
            if key:
                c = cands[key].copy()
                c["r_multiple"] *= r / base                     # replay is linear in R and leverage
                c["lev_per_1pct"] *= r / base
                t = pd.concat([t, c])
            t = t[(t.entry_time >= "2021-01-01") & (t.entry_time < "2026-01-01")].sort_values("entry_time").reset_index(drop=True)
            mc = rp.monte_carlo(t, base, live, ml, a.mc)
            row.update({"MC typical": mc["geo_med"], "MC unlucky (p10)": mc["geo_p10"], "MC 1-in-100 DD": mc["dd_p99"]})
        rows.append(row)
        print("done:", name)
    df = pd.DataFrame(rows).set_index("variant")
    b = df.iloc[0]
    passes = []
    for v, row in df.iloc[1:].iterrows():
        ok = all(row[f"{p} month%"] > b[f"{p} month%"] and row[f"{p} DD%"] >= b[f"{p} DD%"] - 2 for p in P)
        passes.append(ok)
    df["PASS"] = [None] + passes
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    print(df.to_string())
    df.to_csv("results/darvas_portfolio.csv")


if __name__ == "__main__":
    main()
