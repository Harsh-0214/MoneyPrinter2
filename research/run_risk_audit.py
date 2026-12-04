"""Audit of the Dec 4 2026 "Aggressive max" settings: is it really the best way to go?

    python research/run_risk_audit.py

1. Walk-forward: choose among the 400 settings of run_risk_limits.py on 2021-23 only, then look
   at 2024-25 and 2026, which the choice never saw.
2. Edge decay: every trade's R lowered by 0.1 / 0.2 / 0.3 (live trading usually earns less than a
   backtest). Higher risk is only better while the edge is big enough (Kelly): where does it flip?
3. Margin worst case in the actual history: at every moment trades are open, the margin level the
   account would have if all of them hit their stops together (below 100% = broker stop-out).
4. Daily loss limit: how often the realised loss in a London day reaches 9% (6%).
5. Concentration: the most risk ever open at once, and what it was made of.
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

import run_risk_limits as RL  # noqa: E402
from run_portfolio import MARGIN_RATE, load_trades, replay, stats  # noqa: E402

OPTS = [("Old live", 4, 12, "live", 70, 14, 28), ("Sweet 80", 5, 16, "live", 80, 14, 28),
        ("Aggressive", 6, 25, "loose", 80, 20, 35), ("Aggressive max (now)", 6, 25, "loose", 85, 20, 40)]


def periods(cfg):
    out = []
    for src, a, b in RL.PERIODS:
        t = load_trades(cfg, src)
        out.append(t[t.market.isin(RL.LIVE) & (t.entry_time >= a) & (t.entry_time < b)]
                   .sort_values("entry_time").reset_index(drop=True))
    return out


def lv_for(live0, r, cap, bk, mg, stop):
    lv = RL.setting(live0, r, cap, bk, mg)
    lv["max_drawdown_pct"] = stop
    return lv


def tracked(trades, risk_pct, live, max_lev, weights):
    """replay() that also records, at every entry, open risk, margin and the all-stops margin level."""
    brake = sorted(live.get("risk_brake") or [], key=lambda x: x[0])
    stop_dd = float(live.get("max_drawdown_pct") or 1e9)
    cap = float(live.get("max_open_risk_pct") or 1e9)
    margin_cap = float(live.get("max_margin_used_pct", 100)) / 100
    mrate = trades["market"].map(MARGIN_RATE).fillna(0.05).to_numpy()
    R, lev1 = trades["r_multiple"].to_numpy(), trades["lev_per_1pct"].to_numpy()
    w = trades["unit"].map(weights).fillna(1.0).to_numpy()
    mk = trades["market"].to_numpy()
    ev = sorted([(r.entry_time.value, 1, i) for i, r in enumerate(trades.itertuples())] +
                [(r.exit_time.value, 0, i) for i, r in enumerate(trades.itertuples())])
    bal = peak = 50_000.0
    open_, snaps, closes = {}, [], []
    for t, kind, i in ev:
        if kind == 0:
            if i in open_:
                risk_m, _ = open_.pop(i)
                bal += R[i] * risk_m
                peak = max(peak, bal)
                closes.append((t, R[i] * risk_m, bal))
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
        open_[i] = (rp / 100 * bal, lev * mrate[i] * bal)
        risk_all = sum(v[0] for v in open_.values())
        marg = sum(v[1] for v in open_.values())
        snaps.append(dict(t=t, open_risk=risk_all / bal * 100, margin=marg / bal * 100,
                          ml_all_stops=(bal - risk_all) / marg * 100 if marg else np.inf,
                          mix="+".join(sorted(mk[j] for j in open_))))
    return pd.DataFrame(snaps), pd.DataFrame(closes, columns=["t", "pnl", "bal"])


def mc(full, r, lv, lev, k, n=300, seed=7):
    rng = np.random.default_rng(seed)
    groups = {u: np.asarray(g) for u, g in full.groupby("unit").groups.items()}
    base = full.r_multiple.to_numpy() - k
    g, d = [], []
    for _ in range(n):
        rr = base.copy()
        for idx in groups.values():
            rr[idx] = rng.permutation(base[idx])
        t = full.copy()
        t["r_multiple"] = rr
        s = stats(replay(t, r, lv, lev, weights=RL.weights(t))[0])
        g.append(s["geo_month"])
        d.append(s["maxdd"])
    g, d = np.array(g), np.array(d)
    return np.median(g), np.percentile(g, 10), np.percentile(d, 1), (d <= -40).mean() * 100


def main():
    cfg = yaml.safe_load(open("config.yaml"))
    live0 = dict(cfg["live"])
    P = periods(cfg)
    full = pd.concat([P[0], P[1]]).reset_index(drop=True)

    print("=== 1. Walk-forward: choose on 2021-23 only (results/risk_limits.csv) ===")
    df = pd.read_csv("results/risk_limits.csv")
    old = df[(df.risk == 4) & (df.cap == 12) & (df.brake == "live") & (df.margin == 70) & (df.lev == 14)].iloc[0]
    for lim in (old.dd0 - 2, -25.0, -30.0):
        pick = df[df.dd0 >= lim].sort_values("m0", ascending=False).iloc[0]
        print(f"  best 2021-23 month with 2021-23 drop >= {lim:.1f}: {pick.risk}% cap {pick.cap} {pick.brake} "
              f"margin {pick.margin} lev {pick.lev} -> 2021-23 {pick.m0} | unseen 2024-25 {pick.m1} ({pick.dd1}) "
              f"2026 {pick.m2} ({pick.dd2})")
    df["rank0"] = df.m0.rank(ascending=False)
    am = df[(df.risk == 6) & (df.cap == 25) & (df.brake == "loose") & (df.margin == 85) & (df.lev == 20)].iloc[0]
    print(f"  Aggressive max rank on 2021-23 alone: {int(am.rank0)} of {len(df)}; old live "
          f"{int(df.loc[old.name, 'rank0'])}")

    print("\n=== 2. Edge decay: every trade's R lowered by k (300 reshuffles of 2021-25) ===")
    print(f"  avg R per trade now: {full.r_multiple.mean():.3f}")
    for k in (0.0, 0.1, 0.2, 0.3):
        for name, r, cap, bk, mg, lev, stop in OPTS:
            typ, unl, dd100, past40 = mc(full, r, lv_for(live0, r, cap, bk, mg, stop), lev, k)
            print(f"  k={k:.1f} {name:<22} typical {typ:+.2f}  unlucky {unl:+.2f}  1-in-100 drop {dd100:.1f}  "
                  f"stop hit {past40:.1f}%", flush=True)

    print("\n=== 3-5. Margin worst case, daily losses, concentration (actual trade order) ===")
    for name, r, cap, bk, mg, lev, stop in OPTS:
        lv = lv_for(live0, r, cap, bk, mg, stop)
        for (src, a, b), t in zip(RL.PERIODS, P):
            snaps, closes = tracked(t, r, lv, lev, RL.weights(t))
            closes["day"] = pd.to_datetime(closes.t, utc=True).dt.tz_convert("Europe/London").dt.date
            day = closes.groupby("day").agg(pnl=("pnl", "sum"), bal=("bal", "last"))
            day["start"] = day.bal - day.pnl
            day["pct"] = day.pnl / day.start * 100
            below = snaps[snaps.ml_all_stops < 100]
            print(f"  {name:<22} {a}-{int(b) - 1}: max open risk {snaps.open_risk.max():.1f}%  max margin "
                  f"{snaps.margin.max():.0f}%  lowest all-stops margin level {snaps.ml_all_stops.min():.0f}% "
                  f"(<100%: {len(below)} of {len(snaps)} entries, <120%: {(snaps.ml_all_stops < 120).sum()})  "
                  f"days <= -6%: {(day.pct <= -6).sum()}, <= -9%: {(day.pct <= -9).sum()}, worst day {day.pct.min():.1f}%")
            if name.startswith("Aggressive max") and len(below):
                print("     e.g.", below.sort_values("ml_all_stops").head(3)[["t", "open_risk", "margin", "ml_all_stops", "mix"]]
                      .assign(t=lambda x: pd.to_datetime(x.t, utc=True).dt.strftime("%Y-%m-%d %H:%M")).to_string(index=False))


if __name__ == "__main__":
    main()
