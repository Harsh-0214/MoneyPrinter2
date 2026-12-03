"""Stochastic strategy brief S0-S6 (Dec 3 2026): backtest protocol in stochlab/.

    python run_stochlab.py

Data: broker 1-hour candles, EURUSD 2010-2026 (main), GBPUSD / USDJPY (robustness, EURUSD-chosen
settings, no re-tuning); EURUSD 15-min (histdata 2021-25 + broker 2026) as a second timeframe
with its own selection. Costs per round trip at 1x (config.yaml spread + 2x 0.2 slippage):
EURUSD 1.8, GBPUSD 2.4, USDJPY 2.0 pips; every result also at 2x.
Split by time 60 / 20 / 20: train (grid search; best Sharpe at 1x, >= 30 trades) / validation /
untouched test. Walk-forward: each calendar year traded with the config that had the best Sharpe
over the previous 3 years (2 on 15-min). Multiple testing: deflated Sharpe over every config
tried, and a 1,000-run random-entry benchmark (same trade count and holding times).
S7 (Ornstein-Uhlenbeck pairs) skipped: the bots trade directionally, and z-score spread reversion
(EURGBP, AUDNZD, EURCHF, gold/silver) already failed in run_round3.py.

DECISION RULE (fixed before the run): a strategy passes only if, on the untouched test at 2x
costs, (1) net P/L > 0, (2) it beats the S0 control (default settings), (3) it beats the
random-entry 95th percentile, AND (4) walk-forward out-of-sample net at 2x > 0 with >= 60% of
the years positive.
Writes results/stochlab_grid.csv and results/stochlab_summary.csv.
"""
import importlib

import numpy as np
import pandas as pd

from stochlab import harness as H
from stochlab.indicators import Ctx, resample

MODULES = ["s0_baseline", "s1_midpoint", "s2_htf_trend", "s3_macd", "s4_keltner", "s5_two_stoch", "s6_atr_trend"]
PAIRS = {"EURUSD": (0.0001, 1.8), "GBPUSD": (0.0001, 2.4), "USDJPY": (0.01, 2.0)}


def label(p):
    return " ".join(f"{k}={v}" for k, v in p.items() if k != "sanity")


def load_h1(sym):
    """Broker H1, with any gap > 4 days (EURUSD has no 2021, USDJPY no Jan-Sep 2025) filled
    from the histdata M1 file (2021-25) resampled to 1 hour."""
    d = pd.read_csv(f"data/mt5/{sym}_H1.csv")
    d.index = pd.to_datetime(d.time, utc=True)
    d = d[["open", "high", "low", "close"]].sort_index()
    t = d.index.to_series()
    gaps = [(t.iloc[i - 1], t.iloc[i]) for i in np.where(t.diff() > pd.Timedelta("4D"))[0]]
    if gaps:
        from fxbot.data import load_csv
        hist = resample(load_csv(f"data/{sym}_M1_histdata.csv"), "1h")
        fills = [hist[(hist.index > a) & (hist.index < b)] for a, b in gaps]
        for (a, b), f in zip(gaps, fills):
            print(f"{sym}: filled {a:%Y-%m-%d} .. {b:%Y-%m-%d} with {len(f)} histdata hours")
        d = pd.concat([d] + fills).sort_index()
    return d


def load_m15_eurusd():
    from fxbot.data import load_csv
    a = resample(load_csv("data/EURUSD_M1_histdata.csv"), "15min")
    b = pd.read_csv("data/mt5/EURUSD_M15.csv")
    b.index = pd.to_datetime(b.time, utc=True)
    b = b[b.index >= "2026-01-01"][["open", "high", "low", "close"]]
    a = a[a.index < "2026-01-01"]
    return pd.concat([a, b]).sort_index()


def make_ctx(bars, sym, td, htf):
    pip, cost = PAIRS[sym]
    ctx = Ctx(bars, td, htf, pip)
    ctx.cost_pips = cost
    return ctx


def splits(ctx):
    t0, t1 = ctx.index[0], ctx.index[-1] + ctx.bar_td
    a = (t0 + 0.6 * (t1 - t0)).normalize()
    b = (t0 + 0.8 * (t1 - t0)).normalize()
    return {"train": (t0, a), "val": (a, b), "test": (b, t1)}


def run_all(ctx, mods):
    runs = {}
    for m in mods:
        for p in m.GRID:
            runs[(m.NAME, label(p))] = (p, H.simulate(ctx, m.signals(ctx, **dict(p))))
    return runs


def evaluate(ds, ctx, mods, show=True):
    sp = splits(ctx)
    tr, va, te = sp["train"], sp["val"], sp["test"]
    print(f"\n######## {ds}: {ctx.index[0]:%Y-%m-%d} .. {ctx.index[-1]:%Y-%m-%d}  "
          f"train to {tr[1]:%Y-%m-%d}, validation to {va[1]:%Y-%m-%d}, test to the end")
    runs = run_all(ctx, mods)
    grid_rows = []
    for (name, lab), (p, t) in runs.items():
        r = {"dataset": ds, "strategy": name, "config": lab, "sanity": bool(p.get("sanity"))}
        for per, (a, b) in sp.items():
            for k in (1, 2):
                m = H.metrics(t, a, b, k, ctx)
                r[f"{per} {k}x sharpe"], r[f"{per} {k}x net %"], r[f"{per} trades"] = m["sharpe"], m["net %"], m["trades"]
        grid_rows.append(r)
    grid = pd.DataFrame(grid_rows)
    # deflated Sharpe inputs: every non-sanity config's per-day Sharpe on train (1x)
    trial_sr, trial_daily = [], {}
    for key, (p, t) in runs.items():
        if p.get("sanity"):
            continue
        d = H.daily_series(H.window(t, *tr), *tr, 1)
        trial_daily[key] = d
        trial_sr.append(d.mean() / d.std() if d.std() > 0 else 0.0)
    n_trials = len(trial_sr)
    s0_key = next(k for k in runs if k[0] == mods[0].NAME and runs[k][0] == mods[0].DEFAULT)
    s0_test2 = H.metrics(runs[s0_key][1], *te, 2, ctx)["net %"]
    years = (ctx.index[0].year, ctx.index[-1].year)
    is_years = 3 if years[1] - years[0] >= 8 else 2
    bh = {per: H.buy_hold(ctx, a, b) for per, (a, b) in sp.items()}
    print(f"buy & hold: " + ", ".join(f"{per} {v['net %']:+.1f}% (Sharpe {v['sharpe']})" for per, v in bh.items())
          + f" | S0 default test net at 2x: {s0_test2:+.2f}% | configs tried: {n_trials}")
    summary = []
    for m in mods:
        g = grid[(grid.strategy == m.NAME)]
        cand = g[(~g.sanity) & (g["train trades"] >= 30)]
        if cand.empty:
            print(f"\n=== {m.NAME}: no config with >= 30 train trades")
            continue
        best = cand.sort_values("train 1x sharpe", ascending=False).iloc[0]
        key = (m.NAME, best.config)
        p, t = runs[key]
        row = {"dataset": ds, "strategy": m.NAME, "params counted": m.PARAM_COUNT, "grid": len(m.GRID),
               "chosen on train": best.config}
        for per, (a, b) in sp.items():
            for k in (1, 2):
                mm = H.metrics(t, a, b, k, ctx)
                for c in (("trades", "net %", "sharpe") if k == 1 else ("net %", "sharpe", "sortino", "maxDD %", "PF", "exp pips", "win %", "hold h")):
                    row[f"{per} {k}x {c}"] = mm[c]
        rnd = H.random_entry(ctx, t, *te, 2)
        row["test 2x random pct"], row["test 2x random p95 %"] = rnd["rand pct"], rnd["rand p95 %"]
        row["DSR (train)"] = H.deflated_sharpe(trial_daily[key].to_numpy(), trial_sr, n_trials)
        wf_runs = {k_[1]: v[1] for k_, v in runs.items() if k_[0] == m.NAME and not v[0].get("sanity")}
        oos, picks = H.walk_forward(wf_runs, ctx, years[0], years[1], is_years)
        if len(oos):
            a0 = pd.Timestamp(f"{picks[0][0]}-01-01", tz="UTC")
            wm = H.metrics(oos, a0, ctx.index[-1] + ctx.bar_td, 2, ctx)
            yr = (oos.gross - 2 * oos.cost1).groupby(oos.entry_time.dt.year).sum() * 100
            yr = yr.reindex(range(picks[0][0], years[1] + 1), fill_value=0.0)
            row.update({"WF 2x net %": wm["net %"], "WF 2x sharpe": wm["sharpe"], "WF 2x maxDD %": wm["maxDD %"],
                        "WF years +": f"{int((yr > 0).sum())}/{len(yr)}", "WF frac +": (yr > 0).mean()})
            wf_years = " ".join(f"{y % 100:02d}:{v:+.1f}" for y, v in yr.items())
            wf_picks = sorted({lab for _, lab in picks})
        else:
            row.update({"WF 2x net %": np.nan, "WF frac +": 0})
            wf_years, wf_picks = "", []
        if any(c in m.NAME for c in ("S4", "S6")):
            row.update({f"test 2x {k_}": v for k_, v in H.r_equity(t, *te, 2).items()})
        ok = {"test net 2x > 0": row["test 2x net %"] > 0,
              "beats S0 on test": row["test 2x net %"] > s0_test2,
              "beats random p95": row["test 2x net %"] > (row["test 2x random p95 %"] if row["test 2x random p95 %"] == row["test 2x random p95 %"] else np.inf),
              "WF net 2x > 0, >=60% yrs +": (row["WF 2x net %"] or 0) > 0 and row["WF frac +"] >= 0.6}
        row["PASS"] = all(ok.values())
        row["failed"] = ", ".join(k_ for k_, v in ok.items() if not v)
        summary.append(row)
        if show:
            print(f"\n=== {m.NAME}  ({m.PARAM_COUNT} parameters counted, grid {len(m.GRID)})")
            surf = g[["config", "train trades", "train 1x sharpe", "train 1x net %", "val 1x sharpe", "test 2x sharpe", "sanity"]]
            print(surf.to_string(index=False))
            print(f"chosen on train: {best.config}")
            for per in sp:
                print(f"  {per:5s} trades {row[f'{per} 1x trades']:4d} | net 1x {row[f'{per} 1x net %']:+7.2f}%  2x {row[f'{per} 2x net %']:+7.2f}% | "
                      f"2x: Sharpe {row[f'{per} 2x sharpe']:+.2f} Sortino {row[f'{per} 2x sortino']:+.2f} maxDD {row[f'{per} 2x maxDD %']:.2f}% "
                      f"PF {row[f'{per} 2x PF']} exp {row[f'{per} 2x exp pips']:+.2f} pips win {row[f'{per} 2x win %']}% hold {row[f'{per} 2x hold h']}h")
            print(f"  test vs random entry (2x): beats {row['test 2x random pct']}% of 1,000 runs (p95 {row['test 2x random p95 %']:+.2f}%) | "
                  f"deflated Sharpe (train, {n_trials} configs): {row['DSR (train)']}")
            print(f"  walk-forward 2x: net {row['WF 2x net %']:+.2f}% Sharpe {row.get('WF 2x sharpe')} maxDD {row.get('WF 2x maxDD %')}%, "
                  f"years + {row.get('WF years +')} [{wf_years}] picks: {wf_picks}")
            if "test 2x avg R" in row:
                print(f"  1% risk per trade, test 2x: avg R {row['test 2x avg R']}, return {row['test 2x 1%-risk ret %']}%, "
                      f"max DD {row['test 2x 1%-risk DD %']}%")
            rg = H.regimes(ctx, t, 1)
            print("  regimes (full sample, 1x): " + " | ".join(f"{r.regime}: {r.trades} tr, {r['exp pips']:+.2f}p, PF {r.PF}" for _, r in rg.iterrows()))
            print(f"  -> {'PASS' if row['PASS'] else 'FAIL: ' + row['failed']}")
    return grid, pd.DataFrame(summary), runs


def robustness(sym, mods, chosen):
    ctx = make_ctx(load_h1(sym), sym, "1h", "4h")
    sp = splits(ctx)
    rows = []
    for m in mods:
        lab = chosen.get(m.NAME)
        if lab is None:
            continue
        p = next(p for p in m.GRID if label(p) == lab)
        t = H.simulate(ctx, m.signals(ctx, **dict(p)))
        full = H.metrics(t, ctx.index[0], ctx.index[-1] + ctx.bar_td, 2, ctx)
        test = H.metrics(t, *sp["test"], 2, ctx)
        rnd = H.random_entry(ctx, t, *sp["test"], 2)
        rows.append({"pair": sym, "strategy": m.NAME, "config (EURUSD-chosen)": lab, "full 2x trades": full["trades"],
                     "full 2x %/yr": full["%/yr"], "full 2x sharpe": full["sharpe"], "full 2x PF": full["PF"],
                     "test 2x net %": test["net %"], "test 2x sharpe": test["sharpe"], "test random pct": rnd["rand pct"]})
    return pd.DataFrame(rows)


def main():
    mods = [importlib.import_module(f"stochlab.{m}") for m in MODULES]
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 300)
    pd.set_option("display.max_columns", 60)

    ctx = make_ctx(load_h1("EURUSD"), "EURUSD", "1h", "4h")
    grid, summ, _ = evaluate("EURUSD 1h", ctx, mods)
    chosen = dict(zip(summ.strategy, summ["chosen on train"]))

    print("\n######## Robustness: EURUSD-chosen settings on GBPUSD / USDJPY 1h, 2x costs")
    rob = pd.concat([robustness(s, mods, chosen) for s in ("GBPUSD", "USDJPY")])
    print(rob.to_string(index=False))

    ctx15 = make_ctx(load_m15_eurusd(), "EURUSD", "15min", "1h")
    grid15, summ15, _ = evaluate("EURUSD 15min", ctx15, mods, show=False)
    cols = ["strategy", "chosen on train", "test 1x trades", "test 2x net %", "test 2x sharpe", "test 2x PF",
            "test 2x random pct", "WF 2x net %", "WF years +", "DSR (train)", "PASS", "failed"]
    print("\n######## EURUSD 15-min (2021-2026; HTF filter = H1 as in the brief), own selection")
    print(summ15[cols].to_string(index=False))

    print("\n######## SUMMARY EURUSD 1h (2010-2026)")
    cols1 = ["strategy", "params counted", "grid", "chosen on train", "train 1x sharpe", "val 1x sharpe", "test 1x trades",
             "test 1x net %", "test 2x net %", "test 2x sharpe", "test 2x maxDD %", "test 2x PF", "test 2x random pct",
             "WF 2x net %", "WF years +", "DSR (train)", "PASS"]
    print(summ[cols1].to_string(index=False))
    pd.concat([grid, grid15]).to_csv("results/stochlab_grid.csv", index=False)
    pd.concat([summ, summ15]).to_csv("results/stochlab_summary.csv", index=False)
    rob.to_csv("results/stochlab_robustness.csv", index=False)


if __name__ == "__main__":
    main()
