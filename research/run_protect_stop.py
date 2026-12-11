"""Profit lock on the two strategies that don't protect profits yet (Dec 11 2026).

    python research/run_protect_stop.py

Rule (fxbot/strategies/proposal.py lock_profit): once an hourly candle closes +T R in profit,
move the stop to entry + L R (L = 0: breakeven; L = 0.1: covers the spread, so a reversal
can't turn it into a loss). One move per trade. Tested on GBPUSD Pullback (the live sleeve)
and SPX500 IBS, the real live engine, broker H1 candles (MT5), 1% risk, R per trade.
Pass = more total R than no lock in EVERY period (2019-20 / 2021-23 / 2024-25 / 2026),
the same bar as the Dec 3 smart-exit test.
"""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import pandas as pd  # noqa: E402

from fxbot.backtest import expand_units, pair_config, run_backtest  # noqa: E402
from fxbot.profiles import load_config  # noqa: E402

UNITS = {"GBPUSD:pullback": "GBPUSD.", "SPX500": "SPX500"}
PERIODS = [("2019", "2021"), ("2021", "2024"), ("2024", "2026"), ("2026", "2027")]
VARIANTS = [(0, 0)] + [(t, l) for t in (0.5, 1.0, 1.5, 2.0) for l in (0.0, 0.1)] + \
           [(1.0, 0.5), (1.5, 0.5), (2.0, 0.5), (2.0, 1.0)]


def h1(symbol):
    import MetaTrader5 as mt5
    from fxbot.data import server_ts_to_utc
    if not mt5.initialize():
        raise SystemExit(f"MT5 initialize failed: {mt5.last_error()}")
    r = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H1, 0, 70000)
    mt5.shutdown()
    df = pd.DataFrame(r)
    df.index = server_ts_to_utc(df["time"].values)
    df = df[df.index.notna()][["open", "high", "low", "close"]]
    return df[~df.index.duplicated()].sort_index()


def main():
    cfg = load_config("config.yaml")
    units = {u["key"]: u for u in expand_units(cfg)}
    rows = []
    for key, sym in UNITS.items():
        bars = h1(sym)
        print(f"\n{key}: broker H1 {bars.index[0]:%Y-%m-%d} .. {bars.index[-1]:%Y-%m-%d}", flush=True)
        for trig, lock in VARIANTS:
            c = pair_config(cfg, units[key])
            c["smt"] = {}
            c["risk"]["risk_per_trade_pct"] = 1.0
            c["risk"]["max_leverage"] = 1000
            c = copy.deepcopy(c)
            for s in c["strategies"]["morning"]:
                s["protect_at_r"], s["protect_lock_r"] = trig, lock
            t, _ = run_backtest(bars, c)
            t = t.copy()
            t["entry_time"] = pd.to_datetime(t["entry_time"], utc=True)
            row = {"unit": key, "trigger": trig, "lock": lock}
            for a, b in PERIODS:
                p = t[(t.entry_time >= a) & (t.entry_time < b)]
                row[f"{a}-{int(b) - 1}"] = round(p.r_multiple.sum(), 1)
                row[f"n{a}"] = len(p)
            row["win%"] = round((t.r_multiple > 0).mean() * 100) if len(t) else 0
            row["avgR"] = round(t.r_multiple.mean(), 3) if len(t) else 0
            row["losses"] = int((t.r_multiple < -0.05).sum())
            cum = t.r_multiple.cumsum()
            row["maxDD_R"] = round((cum - cum.cummax()).min(), 1) if len(t) else 0
            rows.append(row)
            print("  " + ("off      " if not trig else f"+{trig:g}R->{lock:+g}R") + "  " +
                  "  ".join(f"{a}-{int(b) - 1} {row[f'{a}-{int(b) - 1}']:+6.1f}R ({row[f'n{a}']})"
                            for a, b in PERIODS) +
                  f"  win {row['win%']}%  avg {row['avgR']:+.3f}  losses {row['losses']}  "
                  f"worst run {row['maxDD_R']}R", flush=True)
    df = pd.DataFrame(rows)
    os.makedirs("results", exist_ok=True)
    df.to_csv("results/protect_stop.csv", index=False)
    cols = [f"{a}-{int(b) - 1}" for a, b in PERIODS]
    print("\nPass = more R than 'off' in every period:")
    for key in UNITS:
        d = df[df.unit == key]
        base = d[d.trigger == 0].iloc[0]
        ok = d[(d.trigger > 0) & d.apply(lambda r: all(r[c] > base[c] for c in cols), axis=1)]
        print(f"  {key}: " + (", ".join(f"+{r.trigger:g}R->{r.lock:+g}R" for r in ok.itertuples())
                              if len(ok) else "none"))


if __name__ == "__main__":
    main()
