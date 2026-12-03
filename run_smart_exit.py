"""Smart exits: close an intraday trade when the market says the move is done (Dec 3 2026).

    python run_smart_exit.py

The live London (EURUSD 15-min, GBPUSD 5-min) and USDJPY breakout (15-min) strategies run
unchanged through the real engine; a broker subclass adds ONE extra exit rule (closed at the next
bar's open, with slippage, like any market close). Rules only fire while the trade is in profit,
and only ever close a trade sooner. R is measured on the trade's original risk.
  E1 giveback a/g : best open profit reached >= a R (1.0 / 1.5), then fell to <= g x that best
                    (g = 0.5 / 0.33)                                     -> lock in profit
  E2 stall m/N    : open profit >= m R (0.5 / 1.0) and no new best price for N minutes
                    (60 / 120 / 240)                                      -> the move has stopped
  E3 reversal m/k : open profit >= m R (0.5 / 1.0) and a candle closes against the trade with a
                    body >= k x ATR(14 candles) (1.0 / 1.5)               -> a strong turn
  E4 rsi th       : open profit >= 0.5R and RSI(14) drops back below th (70 / 80; shorts: rises
                    back above 100 - th)                                  -> overbought fading
  E5 tp1 / half   : take profit at +1R (whole trade), and "half": 50% at +1R, 50% on the normal
                    exits (= the average of the two runs, trade by trade)
Scored like run_early_exit.py: R at 1% risk, 2021-23 and 2024-25 histdata, 2026 broker feed.
PASS (fixed before the run): more total R than the live exits in ALL three periods.
Writes results/smart_exit.csv.
"""
import itertools
from multiprocessing import Pool

import numpy as np
import pandas as pd

import fxbot.backtest as BT
from fxbot.brokers.sim_broker import SimBroker
from run_early_exit import BASE, _BARS, _init

UNITS = ["EURUSD", "GBPUSD", "USDJPY"]
RULES = ([None, ("tp1",)]
         + [("giveback", a, g) for a, g in itertools.product((1.0, 1.5), (0.5, 0.33))]
         + [("stall", m, n) for m, n in itertools.product((0.5, 1.0), (60, 120, 240))]
         + [("reversal", m, k) for m, k in itertools.product((0.5, 1.0), (1.0, 1.5))]
         + [("rsi", th) for th in (70, 80)])


class SmartExitBroker(SimBroker):
    rule = None

    def on_bar(self, bar):
        super().on_bar(bar)
        o, h, l, c = bar.open, bar.high, bar.low, bar.close
        # rolling candle ATR(14) and Wilder RSI(14), over every bar
        st = self.__dict__.setdefault("_st", {"pc": None, "trs": [], "ag": None, "al": None, "rsi": None, "prsi": None})
        pc = st["pc"]
        tr = h - l if pc is None else max(h - l, abs(h - pc), abs(l - pc))
        st["trs"] = (st["trs"] + [tr])[-14:]
        if pc is not None:
            ch = c - pc
            g, d = max(ch, 0.0), max(-ch, 0.0)
            if st["ag"] is None:
                st["ag"], st["al"] = g, d
            else:
                st["ag"] += (g - st["ag"]) / 14
                st["al"] += (d - st["al"]) / 14
            st["prsi"] = st["rsi"]
            st["rsi"] = 100.0 if st["al"] == 0 else 100 - 100 / (1 + st["ag"] / st["al"])
        st["pc"] = c
        p = self._pos
        if p is None or self._pending_close is not None or self.rule is None or p.risk_per_unit <= 0:
            return
        r = self.rule
        if r[0] == "tp1":
            tp = p.entry_price + p.side * p.risk_per_unit
            if p.take_profit is None or p.side * (p.take_profit - tp) > 0:
                p.take_profit = tp
            return
        ps = self.__dict__.setdefault("_ps", {})
        if ps.get("key") != p.entry_time:
            ps.clear()
            ps.update(key=p.entry_time, best=p.entry_price, best_t=bar.Index)
        best_px = h if p.side == 1 else l + bar.spread_pips * self.pip
        if p.side * (best_px - ps["best"]) > 0:
            ps["best"], ps["best_t"] = best_px, bar.Index
        px = c if p.side == 1 else c + bar.spread_pips * self.pip
        r_now = p.side * (px - p.entry_price) / p.risk_per_unit
        mfe = p.side * (ps["best"] - p.entry_price) / p.risk_per_unit
        fire = False
        if r[0] == "giveback":
            fire = mfe >= r[1] and r_now <= r[2] * mfe
        elif r[0] == "stall":
            fire = r_now >= r[1] and (bar.Index - ps["best_t"]) >= pd.Timedelta(minutes=r[2])
        elif r[0] == "reversal":
            atr = sum(st["trs"]) / len(st["trs"])
            fire = r_now >= r[1] and p.side * (c - o) < 0 and abs(c - o) >= r[2] * atr
        elif r[0] == "rsi" and st["prsi"] is not None:
            th = r[1] if p.side == 1 else 100 - r[1]
            crossed = (st["prsi"] >= th > st["rsi"]) if p.side == 1 else (st["prsi"] <= th < st["rsi"])
            fire = r_now >= 0.5 and crossed
        if fire:
            self._pending_close = "smart_exit"


def _run(job):
    unit, rule = job
    units = {u["key"]: u for u in BT.expand_units(BASE)}
    c = BT.pair_config(BASE, units[unit])
    c["smt"] = {}
    c["risk"]["risk_per_trade_pct"] = 1.0
    c["risk"]["max_leverage"] = 1000
    out = []
    for src in ("hist", "2026"):
        b = _BARS[src][unit]
        SmartExitBroker.rule = rule
        orig = BT.SimBroker
        BT.SimBroker = SmartExitBroker
        try:
            t, _ = BT.run_backtest(b, c)
        finally:
            BT.SimBroker = orig
        if len(t):
            t = t[["entry_time", "exit_time", "r_multiple", "exit_reason"]].copy()
            t["entry_time"] = pd.to_datetime(t["entry_time"], utc=True)
            t["src"] = src
            out.append(t)
    t = pd.concat(out) if out else pd.DataFrame()
    t["unit"], t["rule"] = unit, "live exits" if rule is None else " ".join(str(x) for x in rule)
    return t


def period(t):
    y = t.entry_time.dt.year
    h = t.src == "hist"
    return {"R 2021-23": round(t.r_multiple[h & (y <= 2023)].sum(), 1),
            "R 2024-25": round(t.r_multiple[h & (y >= 2024) & (y <= 2025)].sum(), 1),
            "R 2026": round(t.r_multiple[(t.src == "2026") & (y == 2026)].sum(), 1)}


def main():
    jobs = [(u, r) for u in UNITS for r in RULES]
    print(f"{len(jobs)} runs ...", flush=True)
    with Pool(6, initializer=_init) as pool:
        res = pool.map(_run, jobs)
    allt = pd.concat(res)
    rows = []
    for unit in UNITS:
        base = allt[(allt.unit == unit) & (allt.rule == "live exits")]
        tp1 = allt[(allt.unit == unit) & (allt.rule == "tp1")]
        b0 = period(base)
        rows.append({"unit": unit, "rule": "live exits", "trades": len(base), "smart exits": 0,
                     "avg hold h": round(((base.exit_time - base.entry_time).dt.total_seconds() / 3600).mean(), 1)
                     if "exit_time" in base else np.nan, **b0})
        variants = {r: allt[(allt.unit == unit) & (allt.rule == r)] for r in allt.rule.unique() if r != "live exits"}
        # E5 "half": 50% at +1R, 50% on the live exits, matched trade by trade
        m = base.merge(tp1, on=["entry_time", "src"], suffixes=("", "_tp"))
        half = m.assign(r_multiple=(m.r_multiple + m.r_multiple_tp) / 2)
        variants["half at 1R"] = half
        for rname, t in variants.items():
            et = pd.to_datetime(t.exit_time, utc=True) if "exit_time" in t else None
            row = {"unit": unit, "rule": rname, "trades": len(t),
                   "smart exits": int((t.get("exit_reason", pd.Series(dtype=str)) == "smart_exit").sum()),
                   "avg hold h": round(((et - t.entry_time).dt.total_seconds() / 3600).mean(), 1) if et is not None else np.nan}
            p = period(t)
            row.update(p)
            for k in p:
                row[f"d {k}"] = round(p[k] - b0[k], 1)
            row["PASS"] = all(row[f"d {k}"] > 0 for k in p)
            rows.append(row)
    df = pd.DataFrame(rows)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 200)
    print(df.to_string(index=False))
    print(f"\n{int(df.PASS.fillna(False).sum())} of {int(df.PASS.notna().sum())} rules beat the live exits in all three periods")
    df.to_csv("results/smart_exit.csv", index=False)


if __name__ == "__main__":
    main()
