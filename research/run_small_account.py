"""Whole-account backtest from a small start (default $5,000), with minimum trade sizes. (Dec 4 2026)

    python research/run_small_account.py            # $5,000
    python research/run_small_account.py 2000

run_portfolio.replay works in percent, so the start size doesn't matter there. A small account
also hits the broker's minimum sizes: FX 1,000 units, gold 1 oz, SPX500 0.1 contract. Here every
trade is rounded DOWN to those steps (size 0 = trade skipped), exactly like fxbot/risk.py, using
the market's daily close for the price. Settings compared: live and "Aggressive max".
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))
os.chdir(ROOT)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from run_portfolio import MARGIN_RATE, load_trades, stats  # noqa: E402
import run_risk_limits as RL  # noqa: E402

STEP = {"EURUSD": 1000, "GBPUSD": 1000, "USDJPY": 1000, "XAUUSD": 0.1, "SPX500": 0.1}   # gold 0.1 oz (broker min, Dec 4 2026)
SYM = {"EURUSD": "EURUSD.", "GBPUSD": "GBPUSD.", "USDJPY": "USDJPY.", "XAUUSD": "XAUUSD", "SPX500": "SPX500"}


def daily_closes():
    import MetaTrader5 as mt5
    mt5.initialize()
    out = {}
    for m, s in SYM.items():
        r = mt5.copy_rates_from_pos(s, mt5.TIMEFRAME_D1, 0, 3000)
        df = pd.DataFrame(r)
        out[m] = pd.Series(df.close.values, index=pd.to_datetime(df.time, unit="s", utc=True))
    mt5.shutdown()
    return out


def replay_lots(trades, risk_pct, live, max_lev, weights, start_eq, price, stress_floor=None, out=None):
    """run_portfolio.replay plus rounding to minimum sizes.
    stress_floor (e.g. 1.2 = 120%): before an entry, if every open trade AND this one hit their
    stops, equity / margin used must stay >= the floor; the trade is shrunk to fit or skipped
    (live: live.margin_stress_floor_pct, MarginGuard). out (dict) receives min_ml (lowest
    all-stops margin level at any entry, %) and n_below_100."""
    brake = sorted(live.get("risk_brake") or [], key=lambda x: x[0])
    stop_dd = float(live.get("max_drawdown_pct") or 1e9)
    cap = float(live.get("max_open_risk_pct") or 1e9)
    margin_cap = float(live.get("max_margin_used_pct", 100)) / 100
    mrate = trades["market"].map(MARGIN_RATE).fillna(0.05).to_numpy()
    R, lev1 = trades["r_multiple"].to_numpy(), trades["lev_per_1pct"].to_numpy()
    w = trades["unit"].map(weights).fillna(1.0).to_numpy()
    px, step = price.to_numpy(), trades["market"].map(STEP).to_numpy()
    inverse = (trades["market"] == "USDJPY").to_numpy()
    ev = sorted([(r.entry_time.value, 1, i) for i, r in enumerate(trades.itertuples())] +
                [(r.exit_time.value, 0, i) for i, r in enumerate(trades.itertuples())])
    bal = peak = start_eq
    open_, times, eqs, skipped, shrunk = {}, [], [], 0, 0
    for t, kind, i in ev:
        if kind == 0:
            if i in open_:
                risk_m, _ = open_.pop(i)
                bal += R[i] * risk_m
                peak = max(peak, bal)
                times.append(t)
                eqs.append(bal)
            continue
        dd = (1 - bal / peak) * 100
        if dd >= stop_dd:
            continue
        rp = risk_pct * w[i]
        for lvl, r_ in brake:
            if dd >= lvl:
                rp = min(rp, r_)
        if sum(v[0] for v in open_.values()) / bal * 100 + rp > cap + 1e-9:
            continue
        lev = lev1[i] * rp
        if lev > max_lev:
            rp *= max_lev / lev
            lev = max_lev
        room = margin_cap - sum(v[1] for v in open_.values()) / bal
        if room <= 1e-6:
            continue
        if lev * mrate[i] > room:
            rp *= room / (lev * mrate[i])
            lev = room / mrate[i]
        if stress_floor:
            open_r = sum(v[0] for v in open_.values())
            M = sum(v[1] for v in open_.values())
            new_r, new_m = rp / 100 * bal, lev * mrate[i] * bal
            k = (bal - open_r - stress_floor * M) / (new_r + stress_floor * new_m)
            if k <= 0:
                continue
            if k < 1:
                rp *= k
                lev *= k
        # minimum size: units of the instrument this trade would be, rounded down
        units = lev * bal / (1.0 if inverse[i] else px[i])
        lots = np.floor(units / step[i] + 1e-9) * step[i]
        if lots <= 0:
            skipped += 1
            continue
        if lots < units:
            shrunk += 1
            rp *= lots / units
            lev *= lots / units
        open_[i] = (rp / 100 * bal, lev * mrate[i] * bal)
        if out is not None:
            M = sum(v[1] for v in open_.values())
            ml = (bal - sum(v[0] for v in open_.values())) / M * 100 if M else float("inf")
            out["min_ml"] = min(out.get("min_ml", float("inf")), ml)
            out["n_below_100"] = out.get("n_below_100", 0) + (ml < 100)
    eq = pd.Series(eqs, index=pd.to_datetime(times, utc=True))
    return eq, skipped, shrunk


def main():
    start = float(sys.argv[1]) if len(sys.argv) > 1 else 5000.0
    cfg = yaml.safe_load(open("config.yaml"))
    live0 = dict(cfg["live"])
    closes = daily_closes()
    h, m5 = load_trades(cfg, "hist"), load_trades(cfg, "mt5")
    t = pd.concat([h[h.entry_time < "2026"], m5[m5.entry_time >= "2026"]])
    t = t[t.market.isin(RL.LIVE)].sort_values("entry_time").reset_index(drop=True)
    opts = [("Now", 4, 12, "live", 70, 14, 28), ("Aggressive max", 6, 25, "loose", 85, 20, 40)]
    for name, r, cap, bk, mg, lev, stop in opts:
        lv = RL.setting(live0, r, cap, bk, mg)
        lv["max_drawdown_pct"] = stop
        print(f"\n=== {name}: ${start:,.0f} start, {r}% risk, open cap {cap}%, brake {bk}, margin {mg}%, "
              f"leverage {lev}, stop -{stop}%")
        for a, b in (("2021", "2024"), ("2024", "2026"), ("2026", "2027"), ("2021", "2027")):
            s_ = t[(t.entry_time >= a) & (t.entry_time < b)].reset_index(drop=True)
            p_ = pd.Series([closes[m].asof(e) for m, e in zip(s_.market, s_.entry_time)])
            eq, sk, sh = replay_lots(s_, r, lv, lev, RL.weights(s_), start, p_)
            st = stats(eq, start)
            yearly = eq.resample("YE").last()
            print(f"  {a}-{int(b) - 1}: ${start:,.0f} -> ${eq.iloc[-1]:,.0f}  avg month {st['geo_month']:+.2f}%  "
                  f"worst drop {st['maxdd']}%  worst month {st['worst_month']}%  losing months "
                  f"{st['losing_months']}/{st['months']}  trades {len(s_)}, skipped (too small) {sk}, "
                  f"rounded down {sh}")
            if a == "2021" and b == "2027":
                print("  year-end balances:", ", ".join(f"{d.year}: ${v:,.0f}" for d, v in yearly.items()))


if __name__ == "__main__":
    main()
