"""Stochastic oscillator strategies (Dec 3 2026). Never tested here before.

    python run_stochastic.py            # needs MetaTrader 5 open (broker daily + hourly history)

Fast %K(n) = 100 x (close - lowest low of n days) / (highest high of n days - lowest low).
With n = 1 it is IBS x 100 (the live SPX500 rule). Slow %K = 3-day average of fast %K, %D = 3-day
average of slow %K.

A. Indices (SPX500, NAS100, US30), long only, decided on the 16:00 New York price exactly like
   run_ibs_realistic.py: buy when fast %K(n) < 20, n = 1 (IBS baseline) / 3 / 5 / 9 / 14.
   Exit "high" (16:00 price above the previous day's high, max 5 days; the live IBS exit) or
   "k80" (%K(n) > 80, max 10 days). With / without the 200-day trend filter.
B. GBPUSD daily pullback with a stochastic trigger in place of the 2-day RSI (live rule):
   above the 200-day average buy when the trigger is oversold, below it sell when overbought;
   exit at the close above / below the 5-day average or after 10 days; stop 1.5 x 20-day ATR.
   Triggers: RSI-2 10/90 (live baseline), fast %K(3/5/9/14) at 10/90 and 20/80, slow %K(14) 20/80.
   EURUSD run too, for information only.
C. Classic crossover on the 5 live markets: slow stochastic (n, 3, 3), n = 5 / 14. Buy when %K
   crosses above %D with both under 20, sell when %K crosses below %D with both over 80; exit
   when %K reaches the other zone (> 80 / < 20) or after 10 days. Both directions, and with the
   200-day trend filter (buys only above it, sells only below).

Costs as round 3: 2x the broker's current spread per round trip; index and gold CFDs pay 6%/yr
financing per night. Unlevered % per trade, entry/exit at the close (16:00 NY for indices).
Pass (fixed before the run, as round 3): PF >= 1.15 over 2021-25 with >= 4 of 5 years up, 2026 not
negative, AND profitable before 2021. A pass must also beat the live rule on the same market to
be worth a full engine + whole-account test. ~100 rules: expect a few chance passes.
Writes results/stochastic.csv.
"""
import numpy as np
import pandas as pd

from run_round3 import FINANCE, load_daily, verdict
from run_ibs_realistic import SPREAD as IDX_SPREAD, daily_from_intraday

INDICES = ["SPX500", "NAS100", "US30"]
FX = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD"]


def fast_k(h, lo, c, n):
    hh = pd.Series(h).rolling(n).max().to_numpy()
    ll = pd.Series(lo).rolling(n).min().to_numpy()
    rng = hh - ll
    return np.where(rng > 0, 100 * (c - ll) / np.where(rng > 0, rng, 1), 50.0)


def sma(x, n):
    return pd.Series(x).rolling(n).mean().to_numpy()


def rsi(c, n):
    ch = np.diff(c, prepend=c[0])
    g, l = np.maximum(ch, 0), np.maximum(-ch, 0)
    ag = pd.Series(g).ewm(alpha=1 / n, adjust=False).mean().to_numpy()
    al = pd.Series(l).ewm(alpha=1 / n, adjust=False).mean().to_numpy()
    return np.where(al == 0, 100.0, 100 - 100 / (1 + ag / np.where(al == 0, 1, al)))


def atr(h, lo, c, n):
    pc = np.roll(c, 1)
    pc[0] = c[0]
    tr = np.maximum.reduce([h - lo, np.abs(h - pc), np.abs(lo - pc)])
    return sma(tr, n)


def simulate(idx, c, h, lo, entry, exit_fn, cost, finance, stop=None, start=200):
    """entry[i] in {-1,0,1}: trade at close i. exit_fn(i, j, side) -> True to exit at close j.
    stop[i]: stop distance (price) or None. Returns Series of returns indexed by exit date."""
    out, i, n = [], start, len(c)
    while i < n - 1:
        s = entry[i]
        if not s or np.isnan(c[i]):
            i += 1
            continue
        e = c[i]
        sp = None if stop is None or np.isnan(stop[i]) else e - s * stop[i]
        j, px = i + 1, None
        while j < n:
            if sp is not None and ((s == 1 and lo[j] <= sp) or (s == -1 and h[j] >= sp)):
                px = sp
                break
            if exit_fn(i, j, s) or j == n - 1:
                px = c[j]
                break
            j += 1
        days = (idx[j] - idx[i]).days
        out.append((idx[j], s * (px / e - 1) - cost - finance * days))
        i = j
    t = pd.Series(dict(out)).sort_index() if out else pd.Series(dtype=float)
    t.index = pd.DatetimeIndex(t.index).tz_localize(None) if len(t) and t.index.tz is not None else t.index
    return t


# ------------------------------------------------------------------ A. indices
def test_indices(feeds):
    rows = []
    for s, d in feeds.items():
        c, h, lo, idx = d.c16.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.index
        cost = 2 * IDX_SPREAD[s] / np.nanmedian(c)
        trend = sma(c, 200)
        ibs = fast_k(h, lo, c, 1)
        for n in (1, 3, 5, 9, 14):
            k = fast_k(h, lo, c, n)
            for tf in (False, True):
                ok = (k < 20) & ((not tf) | (c > trend))
                entry = ok.astype(int)
                for ex in ("high", "k80"):
                    if ex == "high":
                        fn = lambda i, j, s: c[j] > h[j - 1] or j - i >= 5
                    else:
                        fn = lambda i, j, s, k=k: k[j] > 80 or j - i >= 10
                    t = simulate(idx, c, h, lo, entry, fn, cost, FINANCE)
                    name = f"{s} {'IBS' if n == 1 else f'%K({n})'}<20{' >200d' if tf else ''} exit {ex}"
                    row = dict(test="A index", market=s, **verdict(t, name))
                    sig = ok[200:]
                    row["also IBS<20 %"] = round(100 * (sig & (ibs[200:] < 20)).sum() / max(sig.sum(), 1))
                    rows.append(row)
        # does a stochastic ADD to IBS? buy on either signal, live IBS exit, no trend filter
        hi_fn = lambda i, j, s: c[j] > h[j - 1] or j - i >= 5
        for n in (3, 5):
            entry = ((ibs < 20) | (fast_k(h, lo, c, n) < 20)).astype(int)
            t = simulate(idx, c, h, lo, entry, hi_fn, cost, FINANCE)
            rows.append(dict(test="A index", market=s, **verdict(t, f"{s} IBS<20 OR %K({n})<20 exit high")))
    return rows


# ------------------------------------------------------------------ B. pullback trigger
def test_pullback(daily, cost):
    rows = []
    for s in ("GBPUSD", "EURUSD"):
        d = daily[s]
        c, h, lo, idx = d.close.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.index
        tr, ex5, a = sma(c, 200), sma(c, 5), atr(h, lo, c, 20)
        up, dn = c > tr, c < tr
        trig = {"RSI-2 10/90 (live)": (rsi(c, 2), 10, 90)}
        for n in (3, 5, 9, 14):
            k = fast_k(h, lo, c, n)
            trig[f"%K({n}) 10/90"] = (k, 10, 90)
            trig[f"%K({n}) 20/80"] = (k, 20, 80)
        trig["slow %K(14) 20/80"] = (sma(fast_k(h, lo, c, 14), 3), 20, 80)
        fn = lambda i, j, s: (s == 1 and c[j] > ex5[j]) or (s == -1 and c[j] < ex5[j]) or j - i >= 10
        for name, (x, lo_t, hi_t) in trig.items():
            entry = np.where(up & (x < lo_t), 1, np.where(dn & (x > hi_t), -1, 0))
            t = simulate(idx, c, h, lo, entry, fn, cost[s], 0.0, stop=1.5 * a)
            rows.append(dict(test="B pullback", market=s, **verdict(t, f"{s} pullback {name}")))
    return rows


# ------------------------------------------------------------------ C. crossover
def test_cross(series, costs, fin):
    rows = []
    for s, (idx, c, h, lo) in series.items():
        tr = sma(c, 200)
        for n in (5, 14):
            k = sma(fast_k(h, lo, c, n), 3)
            dd = sma(k, 3)
            pk, pd_ = np.roll(k, 1), np.roll(dd, 1)
            buy = (pk <= pd_) & (k > dd) & (k < 20) & (dd < 20)
            sell = (pk >= pd_) & (k < dd) & (k > 80) & (dd > 80)
            fn = lambda i, j, side, k=k: (side == 1 and k[j] > 80) or (side == -1 and k[j] < 20) or j - i >= 10
            for tf in (False, True):
                b = buy & ((not tf) | (c > tr))
                se = sell & ((not tf) | (c < tr))
                entry = np.where(b, 1, np.where(se, -1, 0))
                t = simulate(idx, c, h, lo, entry, fn, costs[s], fin[s])
                rows.append(dict(test="C crossover", market=s,
                                 **verdict(t, f"{s} slow stoch({n},3,3) cross{' +200d trend' if tf else ''}")))
    return rows


def main():
    import MetaTrader5 as mt5
    from fxbot.data import server_ts_to_utc
    broker = {s: s if s == "XAUUSD" else s + "." for s in FX}     # FOREX.com Canada: EURUSD. etc.
    d0, c0 = load_daily(list(broker.values()))
    daily = {s: d0[b] for s, b in broker.items()}
    cost = {s: c0[b] for s, b in broker.items()}
    mt5.initialize()
    feeds = {}
    for s in INDICES:
        mt5.symbol_select(s, True)
        r = pd.DataFrame(mt5.copy_rates_from_pos(s, mt5.TIMEFRAME_H1, 0, 99999))
        b = r[["open", "high", "low", "close"]].copy()
        b.index = server_ts_to_utc(r.time.values)
        feeds[s] = daily_from_intraday(b[b.index.notna()].sort_index())
    mt5.shutdown()
    for s, d in feeds.items():
        print(f"{s}: {len(d)} days {d.index.min():%Y-%m-%d} .. {d.index.max():%Y-%m-%d}")
    for s, d in daily.items():
        print(f"{s}: {len(d)} days {d.index.min():%Y-%m-%d} .. {d.index.max():%Y-%m-%d}, cost {cost[s]*100:.3f}%")

    rows = test_indices(feeds) + test_pullback(daily, cost)
    series = {s: (d.index, d.close.to_numpy(), d.high.to_numpy(), d.low.to_numpy()) for s, d in daily.items()}
    d = feeds["SPX500"]
    series["SPX500"] = (d.index, d.c16.to_numpy(), d.high.to_numpy(), d.low.to_numpy())
    costs = dict(cost, SPX500=2 * IDX_SPREAD["SPX500"] / float(d.c16.median()))
    fin = {"EURUSD": 0.0, "GBPUSD": 0.0, "USDJPY": 0.0, "XAUUSD": FINANCE, "SPX500": FINANCE}
    rows += test_cross(series, costs, fin)

    df = pd.DataFrame(rows)
    pd.set_option("display.width", 300)
    pd.set_option("display.max_rows", 500)
    cols = ["rule", "trades", "pre-2021 %/yr", "pre-2021 PF", "2021-25 %/yr", "2021-25 PF", "yrs up 21-25",
            "2026 %/yr", "2026 PF", "avg %/trade", "PASS", "also IBS<20 %"]
    for t, g in df.groupby("test", sort=False):
        print(f"\n=== {t} ===")
        print(g[[c for c in cols if c in g and g[c].notna().any()]].to_string(index=False))
    print(f"\n{len(df)} rules, {int(df.PASS.sum())} pass: {list(df[df.PASS].rule)}")
    df.to_csv("results/stochastic.csv", index=False)


if __name__ == "__main__":
    main()
