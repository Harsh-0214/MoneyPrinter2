"""Which of the 5 live markets to drop, to run at most 4? (Dec 3 2026)

    python run_drop_market.py [--refresh] [--mc 500]

Whole-account replay (run_portfolio.replay: live risk per unit from config.yaml, risk brake,
12% open-risk cap, leverage and 70% margin caps) of today's 5 markets, then with each market
removed (all its units: XAUUSD = trend + fast + both add-ons; GBPUSD = London + pullback).
2021-23 and 2024-25 from the history caches, 2026 from the broker feed. --mc reshuffles each
unit's wins and losses over 2021-25 for the drawdown range. Also: each market's share of the
5-market P/L. Writes results/drop_market.csv.
"""
import argparse

import numpy as np
import pandas as pd
import yaml

import run_portfolio as rp
from fxbot.backtest import expand_units, pair_config
from run_ibs_portfolio import P, fixed_stats

MARKETS = ["EURUSD", "GBPUSD", "XAUUSD", "USDJPY", "SPX500"]


def mc(trades, base, live, ml, weights, n, seed=1):
    rng = np.random.default_rng(seed)
    dds, geos = [], []
    for _ in range(n):
        t = trades.copy()
        for u, g in t.groupby("unit").groups.items():
            idx = np.asarray(g)
            t.loc[idx, "r_multiple"] = rng.permutation(t.loc[idx, "r_multiple"].to_numpy())
        eq, _ = rp.replay(t, base, live, ml, weights=weights)
        s = rp.stats(eq)
        dds.append(s["maxdd"])
        geos.append(s["geo_month"])
    dds, geos = np.array(dds), np.array(geos)
    return {"MC DD median": round(np.median(dds), 1), "MC DD 1-in-20": round(np.percentile(dds, 5), 1),
            "MC DD 1-in-100": round(np.percentile(dds, 1), 1), "MC % past -30": round((dds <= -30).mean() * 100, 1),
            "MC month% p10": round(np.percentile(geos, 10), 2), "MC month% median": round(np.median(geos), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-run the unit backtests (hist and mt5)")
    ap.add_argument("--mc", type=int, default=0)
    a = ap.parse_args()
    cfg = yaml.safe_load(open("config.yaml"))
    live, ml, base = dict(cfg["live"]), float(cfg["risk"]["max_leverage"]), float(cfg["risk"]["risk_per_trade_pct"])
    weights = {u["key"]: float(pair_config(cfg, u)["risk"]["risk_per_trade_pct"]) / base for u in expand_units(cfg)}
    data = {"hist": rp.load_trades(cfg, "hist", a.refresh), "mt5": rp.load_trades(cfg, "mt5", True)}
    for s, t in data.items():
        t["mkt"] = t.unit.str.split(":").str[0]
        print(f"{s}: {len(t)} trades {t.entry_time.min():%Y-%m-%d} .. {t.entry_time.max():%Y-%m-%d}")

    rows = []
    for drop in [None] + MARKETS:
        row = {"markets": "all 5 (today)" if drop is None else f"without {drop}"}
        for p, (src, x, y) in P.items():
            t = data[src]
            t = t[(t.entry_time >= x) & (t.entry_time < y) & (t.mkt != drop)].reset_index(drop=True)
            eq, taken, money = rp.replay(t, base, live, ml, weights=weights, detail=True)
            s = fixed_stats(eq, x, y)
            row[f"{p} month%"] = s["geo_month"]
            row[f"{p} DD%"] = s["maxdd"]
            row[f"{p} worst mo"] = s["worst_month"]
            if drop is None:
                share = pd.Series(money).groupby(t.mkt).sum()
                for m in MARKETS:
                    row[f"{p} P/L {m}"] = round(share.get(m, 0.0))
        if a.mc:
            t = data["hist"]
            t = t[(t.entry_time >= "2021-01-01") & (t.entry_time < "2026-01-01") & (t.mkt != drop)]
            row.update(mc(t.reset_index(drop=True), base, live, ml, weights, a.mc))
        rows.append(row)
        print("done:", row["markets"])
    df = pd.DataFrame(rows).set_index("markets")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 200)
    print(df.T.to_string())
    df.to_csv("results/drop_market.csv")


if __name__ == "__main__":
    main()
