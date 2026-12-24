"""How deep do the drops really go once OPEN trades count? (Dec 24 2026)

    python research/run_open_drawdown.py      (from the project folder, ~10 s)

run_portfolio.replay books a trade's P/L at its exit, so its peak, risk brake and "worst drop" only
see closed trades. The live bot measures all three on equity, open trades included, and gold trades
can give back weeks of open profit. This replays the same cached trades with the active profile twice:
brake/peak on the closed balance (as the backtests do) and on hourly equity (as the bot does).

Approximations: a trade's open R comes from the hourly close and its leverage per 1% risk; SPX500 open
P/L is not marked; no daily loss limit and no all-stops margin floor (neither is in run_portfolio).
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run_portfolio as rp  # noqa: E402
from fxbot.profiles import load_config  # noqa: E402

MARKED = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD"]


def load():
    d = ["entry_time", "exit_time"]
    h = pd.read_csv(rp.CACHE.format("hist"), parse_dates=d)
    m = pd.read_csv(rp.CACHE.format("mt5"), parse_dates=d)
    t = pd.concat([h[(h.entry_time >= "2021") & (h.entry_time < "2026")], m[m.entry_time >= "2026"]])
    prices = {}
    for s in MARKED:
        a = pd.read_pickle(f"data/cache/{s}_M1_histdata.csv.1h.pkl")["close"]
        b = pd.read_csv(f"data/mt5/{s}_H1.csv", parse_dates=["time"], index_col="time")["close"]
        prices[s] = pd.concat([a[a.index < "2026"], b[b.index >= "2026"]]).sort_index()
    return t.sort_values("entry_time").reset_index(drop=True), prices


def replay(t, prices, cfg, on_equity, start=50_000.0):
    live, max_lev = cfg["live"], cfg["risk"]["max_leverage"]
    base = {p["symbol"]: (p.get("risk") or {}).get("risk_per_trade_pct", cfg["risk"]["risk_per_trade_pct"])
            for p in cfg["pairs"]}
    grid = prices["EURUSD"].index[prices["EURUSD"].index >= "2021"]
    marks = grid.as_unit("ns").asi8
    px = {s: c.reindex(grid, method="ffill").to_numpy() for s, c in prices.items()}
    rows = list(t.itertuples())
    e0 = [prices[r.market].asof(r.entry_time) if r.market in prices else np.nan for r in rows]
    ev = sorted([(r.exit_time.value, 0, i) for i, r in enumerate(rows)]
                + [(r.entry_time.value, 1, i) for i, r in enumerate(rows)])
    bal = peak = start
    open_, k, eqs = {}, 0, []

    def open_pl(j):
        return sum(max(-1.1, rows[i].side * (px[rows[i].market][j] / e0[i] - 1) * rows[i].lev_per_1pct * 100) * rk
                   for i, (rk, _) in open_.items() if rows[i].market in px)

    for ts, kind, i in ev:
        while k < len(marks) and marks[k] <= ts:
            eqs.append(bal + open_pl(k))
            if on_equity:
                peak = max(peak, eqs[-1])
            k += 1
        r = rows[i]
        if kind == 0:
            if i in open_:
                bal += r.r_multiple * open_.pop(i)[0]
                if not on_equity:
                    peak = max(peak, bal)
            continue
        eq = bal + open_pl(min(max(k - 1, 0), len(marks) - 1)) if on_equity else bal
        dd = (1 - eq / peak) * 100
        if dd >= live["max_drawdown_pct"]:
            continue
        risk = min([base[r.market]] + [b for a, b in live["risk_brake"] if dd >= a])
        if sum(v[0] for v in open_.values()) / eq * 100 + risk > live["max_open_risk_pct"]:
            continue
        rate, lev = rp.MARGIN_RATE[r.market], r.lev_per_1pct * risk
        room = live["max_margin_used_pct"] / 100 - sum(v[1] for v in open_.values()) / eq
        if room <= 1e-6:
            continue
        f = min(1.0, max_lev / lev, room / (lev * rate))
        open_[i] = (risk * f / 100 * eq, lev * f * rate * eq)
    q = pd.Series(eqs, index=grid[:len(eqs)])
    dd = (q / q.cummax() - 1) * 100
    months = (q.index[-1] - q.index[0]).days / 30.44
    return dict(avg_month=round(((bal / start) ** (1 / months) - 1) * 100, 2), end=round(bal),
                worst_drop=round(dd.min(), 1), worst_on=dd.idxmin().date(),
                time_past_12=f"{(dd < -12).mean():.0%}", time_past_20=f"{(dd < -20).mean():.0%}")


if __name__ == "__main__":
    trades, prices = load()
    rows = {}
    for name in load_config("config.yaml")["risk_profiles"]:
        cfg = load_config("config.yaml", name)
        for on_eq in (False, True):
            rows[(name, "equity (live)" if on_eq else "closed trades")] = replay(trades, prices, cfg, on_eq)
    pd.set_option("display.width", 200)
    print(f"{len(trades)} trades, 2021 to {trades.exit_time.max().date()}, one continuous run from 50,000")
    print(pd.DataFrame(rows).T.to_string())
