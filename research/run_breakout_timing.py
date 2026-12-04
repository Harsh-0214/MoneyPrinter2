"""When should the London Breakout enter? (Dec 4 2026)

    python research/run_breakout_timing.py

Live rule: a candle closes outside the Asian range between 08:00 and 10:30, and the trade is
taken at 10:30 if price is still outside (the Sweep gets 08:00-10:30 first). On Dec 4 2026
GBPUSD broke down at 08:45, was entered at 10:35 after a bounce, and was stopped out.

Variants (Breakout only; the Sweep and everything else stay live):
  first   enter on the first close outside the range, any time 08:00-11:00
  09:00 / 09:30 / 10:00   decide at that time instead of 10:30 (breakout seen before then)
  10:30   live
EURUSD + GBPUSD units are re-run; the other units come from the cached trades. Judged on the
whole account in the three periods with the usual pass rule.
Round 2 (default run): stop from the entry price - range wall (live), range middle, 3 or 6 x ATR
of the strategy's candles, or a fixed 20 / 30 pips - each with the 10:30 and first-break entry.
Target stays 2 x the stop distance from the entry. `--timing` re-runs round 1.
"""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

import run_portfolio as rp  # noqa: E402
from fxbot.strategies import london_breakout as lb  # noqa: E402

LIVE = {"EURUSD", "GBPUSD", "XAUUSD", "USDJPY"}
PERIODS = [("hist", "2021", "2024"), ("hist", "2024", "2026"), ("mt5", "2026", "2027")]
TIMINGS = ["10:30", "first", "09:00", "09:30", "10:00"]
# Dec 4 2026 round 2: stops measured from the entry price instead of the range wall
STOPS = [("range", None), ("mid", None), ("atr", 3), ("atr", 6), ("pips", 20), ("pips", 30)]
VARIANTS = [(e, m, x) for e in ("10:30", "first") for m, x in STOPS]
if "--timing" in sys.argv:
    VARIANTS = [(e, "range", None) for e in TIMINGS]

_orig_update = lb.LondonBreakout._update_state


def _patched_update(self, bar, local_day, local_min):
    """'first' mode: keep watching for the breakout until entry_cutoff, not just until defer."""
    if getattr(self, "_first_mode", False):
        real = self.defer_until
        self.defer_until = self.entry_cutoff
        try:
            _orig_update(self, bar, local_day, local_min)
        finally:
            self.defer_until = real
    else:
        _orig_update(self, bar, local_day, local_min)


lb.LondonBreakout._update_state = _patched_update
_orig_init = lb.LondonBreakout.__init__


def _patched_init(self, cfg, *a, **k):
    _orig_init(self, cfg, *a, **k)
    self._first_mode = bool(cfg.get("_first_mode"))


lb.LondonBreakout.__init__ = _patched_init
_orig_stop = lb.LondonBreakout._stop_price


def _patched_stop(self, side, entry_est, bar, spread_px):
    """'pips' mode: a fixed distance from the entry price."""
    if self.stop_mode == "pips":
        return entry_est - side * self.atr_mult * self.pip
    return _orig_stop(self, side, entry_est, bar, spread_px)


lb.LondonBreakout._stop_price = _patched_stop


def london_trades(cfg, source, bars, variant):
    from fxbot.backtest import expand_units, pair_config, run_backtest
    base = copy.deepcopy(cfg)
    base["risk"]["risk_per_trade_pct"] = 1.0
    base["risk"]["max_leverage"] = 1000
    se = base["account"]["starting_equity"]
    out = []
    for u in expand_units(base):
        if u["key"] not in ("EURUSD", "GBPUSD") or u["key"] not in bars:
            continue
        c = pair_config(base, u)
        c["smt"] = {}
        c["risk"]["risk_per_trade_pct"] = 1.0
        c["risk"]["max_leverage"] = 1000
        found = 0
        for s in c["strategies"]["morning"]:
            if s["name"] == "london_breakout":
                found += 1
                entry, mode, mult = variant
                if entry == "first":
                    s["defer_until"], s["_first_mode"] = "08:00", True
                else:
                    s["defer_until"] = entry
                s["stop_mode"] = mode
                if mult is not None:
                    s["atr_stop_mult"] = mult
        assert found == 1, (u["key"], found)
        t, eq = run_backtest(bars[u["key"]], c)
        t = t.copy()
        t["unit"], t["market"] = u["key"], u["market"]
        t["entry_time"] = pd.to_datetime(t["entry_time"], utc=True)
        t["exit_time"] = pd.to_datetime(t["exit_time"], utc=True)
        notional = t["units"] * t["entry_price"]
        eq_at = eq.reindex(t["entry_time"], method="ffill").to_numpy()
        risk_money = 0.01 * np.where(np.isfinite(eq_at), eq_at, se)
        t["lev_per_1pct"] = notional.to_numpy() / (risk_money / 0.01)
        out.append(t[["unit", "market", "entry_time", "exit_time", "side", "r_multiple",
                      "lev_per_1pct", "exit_reason", "tag"]])
    return pd.concat(out, ignore_index=True)


def main():
    cfg = yaml.safe_load(open("config.yaml"))
    live, ml = dict(cfg["live"]), float(cfg["risk"]["max_leverage"])
    risk = float(cfg["risk"]["risk_per_trade_pct"])
    from run_validate import load_pairs
    bars = {"hist": load_pairs(copy.deepcopy(cfg)), "mt5": rp._mt5_bars(copy.deepcopy(cfg))}
    cached = {s: rp.load_trades(cfg, s) for s in ("hist", "mt5")}
    rows, brk = [], []
    for v in VARIANTS:
        lon = {s: london_trades(cfg, s, bars[s], v) for s in ("hist", "mt5")}
        r = {"variant": f"{v[0]} {v[1]}{v[2] or ''}"}
        for k, (src, a, b) in enumerate(PERIODS):
            other = cached[src][~cached[src].unit.isin(["EURUSD", "GBPUSD"])]
            t = pd.concat([other, lon[src]], ignore_index=True)
            t = t[t.market.isin(LIVE) & (t.entry_time >= a) & (t.entry_time < b)]
            t = t.sort_values("entry_time").reset_index(drop=True)
            eq, _ = rp.replay(t, risk, live, ml)
            s_ = rp.stats(eq)
            r[f"m{k}"], r[f"dd{k}"] = s_["geo_month"], s_["maxdd"]
            lt = lon[src][(lon[src].entry_time >= a) & (lon[src].entry_time < b)]
            br = lt[lt.tag.str.contains("break")]
            r[f"brk_win{k}"] = round((br.r_multiple > 0).mean() * 100) if len(br) else 0
            r[f"brk_n{k}"], r[f"brk_R{k}"] = len(br), round(br.r_multiple.sum(), 1)
            r[f"lon_R{k}"] = round(lt.r_multiple.sum(), 1)
        rows.append(r)
        print(r, flush=True)
    df = pd.DataFrame(rows)
    base = df[df.variant == "10:30 range"].iloc[0]
    df["pass"] = [all(r[f"m{k}"] > base[f"m{k}"] and r[f"dd{k}"] >= base[f"dd{k}"] - 2 for k in range(3))
                  for _, r in df.iterrows()]
    pd.set_option("display.width", 220)
    print(df.to_string(index=False))
    df.to_csv("results/breakout_timing.csv", index=False)


if __name__ == "__main__":
    main()
