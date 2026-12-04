"""Why the live strategies lose, and whether an indicator can skip the losers (Dec 4 2026).

    python research/run_loss_study.py

Part 1, anatomy: per strategy group, how losses happen (full stops vs small session exits,
how fast, streaks, same-day doubled London trades).

Part 2, indicators at entry (all known before the trade, nothing from the future):
  adx      daily ADX(14) of the previous day: trend strength
  dollar   did the other two dollar pairs move the same dollar way, from the London day's
           open to the last finished 15-min candle before entry? (daily trades: previous day)
  t200     trade in the direction of the 200-day average?
  t50w     trade in the direction of the 10-week average (50 days)?
  vol      ATR(14)/price, percentile over the past year (tercile)
  stretch  distance of price from its 20-day average, in ATRs, in the trade's direction
Buckets are compared on 2021-23 first. Filters are fixed in advance (below) and then
replayed on the whole account for 2021-23, 2024-25 and 2026 with the usual pass rule.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from run_portfolio import load_trades, replay, stats  # noqa: E402

LDN = "Europe/London"
MK = ["EURUSD", "GBPUSD", "XAUUSD", "USDJPY"]
GROUP = {"EURUSD": "london", "GBPUSD": "london", "GBPUSD:pullback": "dip", "XAUUSD": "gold",
         "XAUUSD:fast": "gold", "XAUUSD:add20": "gold", "XAUUSD:add55": "gold", "USDJPY": "jpy"}
USD_SIGN = {"EURUSD": -1, "GBPUSD": -1, "XAUUSD": -1, "USDJPY": 1}   # +1 = price up means USD up
PERIODS = [("hist", "2021", "2024"), ("hist", "2024", "2026"), ("mt5", "2026", "2027")]


# ----------------------------------------------------------------------------- data
def intraday(sym, src):
    if src == "hist":
        b = pd.read_pickle(f"data/cache/{sym}_M1_histdata.csv.15min.pkl")
    else:
        b = pd.read_csv(f"data/mt5/{sym}_M15.csv", parse_dates=["time"]).set_index("time")
        b.index = pd.to_datetime(b.index, utc=True)
    return b[["open", "high", "low", "close"]]


def hourly(sym, src):
    if src == "hist":
        return pd.read_pickle(f"data/cache/{sym}_M1_histdata.csv.1h.pkl")[["open", "high", "low", "close"]]
    b = pd.read_csv(f"data/mt5/{sym}_H1.csv", parse_dates=["time"]).set_index("time")
    b.index = pd.to_datetime(b.index, utc=True)
    return b[["open", "high", "low", "close"]]


def daily(h):
    loc = h.tz_convert(LDN)
    key = loc.index.normalize().tz_localize(None)
    key = key + pd.to_timedelta((key.day_of_week == 6).astype(int), unit="D")
    g = loc.groupby(key)
    return pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last()})


def adx(d, n=14):
    up, dn = d.high.diff(), -d.low.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = np.maximum(d.high - d.low, np.maximum(abs(d.high - d.close.shift()), abs(d.low - d.close.shift())))
    atr = tr.ewm(alpha=1 / n, adjust=False).mean()
    pdi = 100 * pd.Series(pdm, d.index).ewm(alpha=1 / n, adjust=False).mean() / atr
    mdi = 100 * pd.Series(mdm, d.index).ewm(alpha=1 / n, adjust=False).mean() / atr
    dx = 100 * abs(pdi - mdi) / (pdi + mdi)
    return dx.ewm(alpha=1 / n, adjust=False).mean(), atr


def features(src):
    """Daily indicator table per market (values known at the END of each day)."""
    D, I = {}, {}
    for m in MK:
        d = daily(hourly(m, src))
        a, atr = adx(d)
        f = pd.DataFrame(index=d.index)
        f["close"] = d.close
        f["adx"] = a
        f["sma200"] = d.close.rolling(200).mean()
        f["sma50"] = d.close.rolling(50).mean()
        f["sma20"] = d.close.rolling(20).mean()
        f["atr"] = atr
        f["volp"] = (atr / d.close).rolling(252, min_periods=120).rank(pct=True)
        f["dayret"] = d.close / d.open - 1
        D[m] = f
        I[m] = intraday(m, src).tz_convert(LDN)
    return D, I


def tag_trades(t, D, I):
    rows = []
    for r in t.itertuples():
        m = r.market
        et = r.entry_time.tz_convert(LDN)
        day = et.normalize().tz_localize(None)
        if day.day_of_week == 6:
            day += pd.Timedelta(days=1)
        f = D[m]
        prev = f.loc[:day - pd.Timedelta(days=1)]
        if len(prev) < 60:
            rows.append({})
            continue
        p = prev.iloc[-1]
        s = r.side
        out = dict(adx=p.adx, t200=np.sign(p.close - p.sma200) == s if not np.isnan(p.sma200) else np.nan,
                   t50w=np.sign(p.close - p.sma50) == s, volp=p.volp,
                   stretch=s * (p.close - p.sma20) / p.atr)
        # dollar confirmation from the other two FX pairs
        usd_trade = s * USD_SIGN[m]
        others = [x for x in ("EURUSD", "GBPUSD", "USDJPY") if x != m][:2]
        mv = []
        for o in others:
            b = I[o]
            today = b[(b.index >= et.normalize()) & (b.index + pd.Timedelta(minutes=15) <= et)]
            if len(today) >= 4:
                ret = today.close.iloc[-1] / today.open.iloc[0] - 1
            else:
                pr = D[o].loc[:day - pd.Timedelta(days=1)]
                ret = pr.dayret.iloc[-1] if len(pr) else np.nan
            mv.append(USD_SIGN[o] * ret)
        out["dollar"] = (np.sign(np.nanmean(mv)) == usd_trade) if mv and not np.all(np.isnan(mv)) else np.nan
        rows.append(out)
    return pd.concat([t.reset_index(drop=True), pd.DataFrame(rows)], axis=1)


# ----------------------------------------------------------------------------- part 1
def anatomy(t):
    t = t.copy()
    t["group"] = t.unit.map(GROUP)
    t["hours"] = (t.exit_time - t.entry_time).dt.total_seconds() / 3600
    out = []
    for g, x in t.groupby("group"):
        los = x[x.r_multiple < 0]
        full = los[los.r_multiple <= -0.9]
        streak = mx = 0
        for r_ in x.sort_values("entry_time").r_multiple:
            streak = streak + 1 if r_ < 0 else 0
            mx = max(mx, streak)
        out.append(dict(group=g, trades=len(x), win_rate=round((x.r_multiple > 0).mean() * 100),
                        avg_win=round(x[x.r_multiple > 0].r_multiple.mean(), 2), avg_loss=round(los.r_multiple.mean(), 2),
                        full_stops_pct_of_losses=round(len(full) / max(len(los), 1) * 100),
                        stops_within_2h_pct=round((full.hours <= 2).mean() * 100) if len(full) else 0,
                        R_lost=round(los.r_multiple.sum(), 1), R_won=round(x[x.r_multiple > 0].r_multiple.sum(), 1),
                        longest_losing_streak=mx,
                        exits=x[x.r_multiple < 0].exit_reason.value_counts().to_dict()))
    return pd.DataFrame(out)


def same_day_london(t):
    x = t[t.unit.isin(["EURUSD", "GBPUSD"])].copy()
    x["day"] = x.entry_time.dt.tz_convert(LDN).dt.date
    g = x.groupby(["day"]).agg(n=("unit", "nunique"), sides=("side", lambda s: s.nunique()),
                               r=("r_multiple", "sum"), each=("r_multiple", "mean"))
    both = g[(g.n == 2) & (g.sides == 1)]
    return dict(days_both_same_way=len(both), share_of_london_days=round(len(both) / len(g) * 100),
                avg_R_per_trade_on_those_days=round(both.each.mean(), 2),
                both_lost_days=int((both.r < -1.5).sum()),
                avg_R_other_days=round(x[~x.day.isin(both.index)].r_multiple.mean(), 2))


# ----------------------------------------------------------------------------- part 2
def buckets(t):
    t = t.copy()
    t["group"] = t.unit.map(GROUP)
    t["adx_b"] = pd.cut(t.adx, [0, 20, 30, 100], labels=["<20", "20-30", ">30"])
    t["vol_b"] = pd.cut(t.volp, [0, 1 / 3, 2 / 3, 1.01], labels=["low", "mid", "high"])
    t["str_b"] = pd.cut(t.stretch, [-99, 0, 1.5, 99], labels=["against", "0-1.5", ">1.5"])
    res = []
    for g, x in t.groupby("group"):
        for col in ("adx_b", "dollar", "t200", "t50w", "vol_b", "str_b"):
            for v, y in x.groupby(col, observed=True):
                res.append(dict(group=g, feature=col, bucket=str(v), n=len(y), avg_R=round(y.r_multiple.mean(), 2),
                                win=round((y.r_multiple > 0).mean() * 100)))
    return pd.DataFrame(res)


# Filters fixed before looking at 2024-26: skip = drop the trade, half = half size.
FILTERS = {
    "jpy: skip ADX<20": ("jpy", lambda x: x.adx < 20, 0),
    "jpy: skip dollar disagrees": ("jpy", lambda x: x.dollar == False, 0),   # noqa: E712
    "jpy: skip against 200d": ("jpy", lambda x: x.t200 == False, 0),          # noqa: E712
    "jpy: half against 200d": ("jpy", lambda x: x.t200 == False, 0.5),        # noqa: E712
    "london: skip ADX<20": ("london", lambda x: x.adx < 20, 0),
    "london: skip dollar disagrees": ("london", lambda x: x.dollar == False, 0),  # noqa: E712
    "london: skip against 200d": ("london", lambda x: x.t200 == False, 0),       # noqa: E712
    "london: half when EUR+GBP same day same way": ("london", "pair", 0.5),
    "gold: skip ADX<20": ("gold", lambda x: x.adx < 20, 0),
    "gold: skip dollar disagrees": ("gold", lambda x: x.dollar == False, 0),     # noqa: E712
    "gold: skip stretched >3 ATR": ("gold", lambda x: x.stretch > 3, 0),
    "dip: skip ADX>30": ("dip", lambda x: x.adx > 30, 0),
    "dip: skip high vol": ("dip", lambda x: x.volp > 2 / 3, 0),
    "all: half when dollar disagrees": ("all", lambda x: x.dollar == False, 0.5),  # noqa: E712
    "all: skip ADX<15": ("all", lambda x: x.adx < 15, 0),
}


def pair_mask(t):
    x = t.unit.isin(["EURUSD", "GBPUSD"])
    day = t.entry_time.dt.tz_convert(LDN).dt.date
    k = pd.Series(list(zip(day, t.side)), index=t.index)
    cnt = k[x].map(k[x].value_counts())
    m = pd.Series(False, index=t.index)
    m[x] = cnt >= 2
    return m


def apply_filter(t, spec):
    g, cond, w = spec
    t = t.copy()
    grp = t.unit.map(GROUP)
    sel = (grp == g) if g != "all" else pd.Series(True, index=t.index)
    m = pair_mask(t) if cond == "pair" else cond(t).fillna(False).astype(bool)
    hit = sel & m
    gold_main = t.unit.isin(["XAUUSD", "XAUUSD:fast"])
    if g == "gold":                       # an add-on follows its main trade's fate
        for addu, mainu in (("XAUUSD:add55", "XAUUSD"), ("XAUUSD:add20", "XAUUSD:fast")):
            for i in t.index[(t.unit == addu)]:
                par = t[(t.unit == mainu) & (t.entry_time <= t.entry_time[i]) & (t.exit_time >= t.entry_time[i])]
                if len(par):
                    hit[i] = hit[par.index[-1]]
    _ = gold_main
    if w == 0:
        return t[~hit].reset_index(drop=True), int(hit.sum())
    t.loc[hit, "unit"] = t.loc[hit, "unit"] + "#half"
    return t.reset_index(drop=True), int(hit.sum())


def run(t, live, ml):
    w = {u: 1.0 for u in t.unit.unique()}
    w.update({u: 0.5 for u in t.unit.unique() if u.endswith("#half")})
    eq, _ = replay(t, 4.0, live, ml, weights=w)
    return stats(eq)


def main():
    cfg = yaml.safe_load(open("config.yaml"))
    live, ml = dict(cfg["live"]), float(cfg["risk"]["max_leverage"])
    pd.set_option("display.width", 220)
    pd.set_option("display.max_rows", 500)
    feats = {}
    P = []
    for src, a, b in PERIODS:
        if src not in feats:
            feats[src] = features(src)
        t = load_trades(cfg, src)
        t = t[t.market.isin(MK) & (t.entry_time >= a) & (t.entry_time < b)].reset_index(drop=True)
        P.append(tag_trades(t, *feats[src]))
    allt = pd.concat(P[:2]).reset_index(drop=True)
    print("=== PART 1: how the losses happen (2021-25) ===")
    print(anatomy(allt).to_string(index=False))
    print("\nEURUSD + GBPUSD London trades on the same day, same direction:", same_day_london(allt))
    print("\n=== PART 2: average R by indicator bucket, 2021-23 (design) vs 2024-26 (check) ===")
    b0 = buckets(P[0])
    b1 = buckets(pd.concat(P[1:]).reset_index(drop=True))
    bb = b0.merge(b1, on=["group", "feature", "bucket"], how="outer", suffixes=("_21_23", "_24_26"))
    print(bb.to_string(index=False))
    pd.concat(P).to_csv("results/loss_study_trades.csv", index=False)
    print("\n=== PART 3: filters on the whole account (pass = higher avg month in all 3, drop <= 2 pts deeper) ===")
    base = [run(t, live, ml) for t in P]
    print("LIVE", [(s_["geo_month"], s_["maxdd"]) for s_ in base])
    rows = []
    for name, spec in FILTERS.items():
        res, hits = [], []
        for t in P:
            ft, n = apply_filter(t, spec)
            res.append(run(ft, live, ml))
            hits.append(n)
        up = all(r["geo_month"] > b_["geo_month"] for r, b_ in zip(res, base))
        ddok = all(r["maxdd"] >= b_["maxdd"] - 2 for r, b_ in zip(res, base))
        ddbetter = sum(r["maxdd"] > b_["maxdd"] for r, b_ in zip(res, base))
        rows.append(dict(filter=name, trades_hit=hits,
                         month=[r["geo_month"] for r in res], dd=[r["maxdd"] for r in res],
                         PASS=up and ddok, dd_better_in=ddbetter))
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
