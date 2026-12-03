"""Gold trend entries filtered (or downsized) when gold is already volatile (Dec 3 2026).

    python run_gold_vol.py [--mc 500]

Pattern found by slicing the 2021-25 backtest (run after the fact, so it needs the checks
below): gold breakouts from QUIET markets averaged +1.43R, from WILD markets +0.03R. A simple
daily 55-day Donchian on 2006-2020 broker data (never used for tuning) showed the same order
(+0.51R low / +0.03R high).

Volatility rank = daily ATR(14)/close, percentile vs the previous 252 days, from the last daily
candle CLOSED before the entry (22:00 UTC days, broker XAUUSD H1). Add-on sleeves use the rank at
the entry of the main trade they add to (add55 -> XAUUSD, add20 -> XAUUSD:fast).
Variants scale each gold trade's size (0 = skip) by its rank; the real engine's trades are
reused, so only sizing changes. Whole account = today's 4 markets through run_portfolio.replay.
Pass (fixed before the run): higher avg month in 2021-23, 2024-25 AND 2026, max DD no more
than 2 points deeper in any. Writes results/gold_vol.csv.
"""
import argparse

import numpy as np
import pandas as pd
import yaml

import run_portfolio as rp
from run_ibs_portfolio import P, fixed_stats
from stochlab.indicators import atr, resample

PARENT = {"XAUUSD:add55": "XAUUSD", "XAUUSD:add20": "XAUUSD:fast"}
VARIANTS = {
    "skip top third": lambda r: np.where(r > 2 / 3, 0.0, 1.0),
    "half top third": lambda r: np.where(r > 2 / 3, 0.5, 1.0),
    "skip top fifth": lambda r: np.where(r > 0.8, 0.0, 1.0),
    "half top fifth": lambda r: np.where(r > 0.8, 0.5, 1.0),
    "x1.5 bottom third": lambda r: np.where(r < 1 / 3, 1.5, 1.0),
    "x1.5 low, half high": lambda r: np.where(r < 1 / 3, 1.5, np.where(r > 2 / 3, 0.5, 1.0)),
}


def vol_rank():
    h = pd.read_csv("data/mt5/XAUUSD_H1.csv")
    h.index = pd.to_datetime(h.time, utc=True)
    d = resample(h[["open", "high", "low", "close"]].sort_index(), "24h", offset="22h")
    a = atr(d.high.values, d.low.values, d.close.values, 14) / d.close.values
    rank = pd.Series(a, d.index).rolling(252).rank(pct=True)
    rank.index = rank.index + pd.Timedelta("1D")                 # known once the day has closed
    return rank


def tag(t, rank):
    t = t.copy()
    t["vr"] = np.nan
    g = t.market == "XAUUSD"
    i = rank.index.searchsorted(t.loc[g, "entry_time"], side="right") - 1
    t.loc[g, "vr"] = rank.to_numpy()[i]
    for add, parent in PARENT.items():
        par = t[t.unit == parent].sort_values("entry_time")
        for k in t.index[t.unit == add]:
            p = par[par.entry_time <= t.at[k, "entry_time"]]
            if len(p):
                t.at[k, "vr"] = p.vr.iloc[-1]
    return t


def scaled(t, fn):
    t = t.copy()
    g = (t.market == "XAUUSD").to_numpy()
    f = np.ones(len(t))
    f[g] = fn(t.vr.to_numpy()[g])
    t["r_multiple"] *= f                        # replay is linear in R and leverage
    t["lev_per_1pct"] *= f
    return t[f > 0].reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mc", type=int, default=0)
    a = ap.parse_args()
    cfg = yaml.safe_load(open("config.yaml"))
    live, ml, base = dict(cfg["live"]), float(cfg["risk"]["max_leverage"]), float(cfg["risk"]["risk_per_trade_pct"])
    units = {u["key"] for u in __import__("fxbot.backtest", fromlist=["x"]).expand_units(cfg)}
    rank = vol_rank()
    data = {}
    for s in ("hist", "mt5"):
        t = rp.load_trades(cfg, s)
        data[s] = tag(t[t.unit.isin(units)].reset_index(drop=True), rank)
    g = data["hist"][data["hist"].market == "XAUUSD"]
    g = g[(g.entry_time >= "2021-01-01") & (g.entry_time < "2026-01-01")]
    q = pd.cut(g.vr, [0, 1 / 3, 2 / 3, 1], labels=["low", "mid", "high"])
    print("gold 2021-25 by vol third:", g.groupby(q, observed=False).r_multiple.agg(["count", "mean"]).round(2).to_dict("index"))
    g26 = data["mt5"][(data["mt5"].market == "XAUUSD") & (data["mt5"].entry_time >= "2026-01-01")]
    print("gold 2026 trades:", g26[["unit", "entry_time", "r_multiple", "vr"]].round(2).to_string(index=False))
    rows = []
    for name, fn in [("baseline", None)] + list(VARIANTS.items()):
        row = {"variant": name}
        for p, (src, x, y) in P.items():
            t = data[src] if fn is None else scaled(data[src], fn)
            t = t[(t.entry_time >= x) & (t.entry_time < y)].sort_values("entry_time").reset_index(drop=True)
            eq, _ = rp.replay(t, base, live, ml)
            s = fixed_stats(eq, x, y)
            row[f"{p} month%"], row[f"{p} DD%"] = s["geo_month"], s["maxdd"]
        if a.mc:
            t = data["hist"] if fn is None else scaled(data["hist"], fn)
            t = t[(t.entry_time >= "2021-01-01") & (t.entry_time < "2026-01-01")].sort_values("entry_time").reset_index(drop=True)
            mc = rp.monte_carlo(t, base, live, ml, a.mc)
            row.update({"MC typical": mc["geo_med"], "MC unlucky (p10)": mc["geo_p10"], "MC 1-in-100 DD": mc["dd_p99"]})
        rows.append(row)
        print("done:", name, flush=True)
    df = pd.DataFrame(rows).set_index("variant")
    b = df.iloc[0]
    df["PASS"] = [None] + [all(r[f"{p} month%"] > b[f"{p} month%"] and r[f"{p} DD%"] >= b[f"{p} DD%"] - 2 for p in P)
                           for _, r in df.iloc[1:].iterrows()]
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    print(df.to_string())
    df.to_csv("results/gold_vol.csv")


if __name__ == "__main__":
    main()
