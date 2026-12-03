"""Shared backtest harness: simulation, metrics, random-entry benchmark, deflated Sharpe ratio,
walk-forward selection, regime breakdown.

Execution: signals on a bar's CLOSE, fills at the NEXT bar's open; stops are checked inside every
bar from the fill bar on (a gap through the stop fills at the open); one position at a time; a
trade still open at the end of the data is closed at the last close. Fixed, unlevered size: a
trade's return is side x price change / entry price, minus k x the round-trip cost (spread + 2x
slippage in pips, from config.yaml), so 1x and 2x costs come from the same run.
"""
import math
from statistics import NormalDist

import numpy as np
import pandas as pd

_N = NormalDist()


def skew(x):
    z = (x - x.mean()) / x.std()
    return float((z ** 3).mean())


def kurtosis(x, fisher=False):
    z = (x - x.mean()) / x.std()
    return float((z ** 4).mean()) - (3.0 if fisher else 0.0)


class norm:
    ppf = staticmethod(_N.inv_cdf)
    cdf = staticmethod(_N.cdf)

TRADE_COLS = ["ei", "xi", "side", "entry", "exit", "stop_dist", "reason"]


def simulate(ctx, sig):
    """sig: dict with bool arrays le / se (enter long / short at the close), xl / xs (exit long /
    short at the close; None = never), optional stop (price distance, array) and trail (bool:
    the stop trails the highest high / lowest low since entry by the same distance array)."""
    o, h, l, c = ctx.o.tolist(), ctx.h.tolist(), ctx.l.tolist(), ctx.c.tolist()
    n = len(c)
    f = lambda a: np.zeros(n, bool).tolist() if a is None else np.nan_to_num(np.asarray(a, float)).astype(bool).tolist()
    le, se, xl, xs = f(sig["le"]), f(sig["se"]), f(sig.get("xl")), f(sig.get("xs"))
    stop = sig.get("stop")
    stop = None if stop is None else np.asarray(stop, float).tolist()
    trail = bool(sig.get("trail"))
    out, pos, ei, ep, sp, dist, ext = [], 0, 0, 0.0, None, np.nan, 0.0
    for i in range(n - 1):
        if pos and sp is not None and i >= ei:
            if pos == 1 and l[i] <= sp:
                out.append((ei, i, 1, ep, min(o[i], sp) if i > ei else sp, dist, "stop"))
                pos = 0
            elif pos == -1 and h[i] >= sp:
                out.append((ei, i, -1, ep, max(o[i], sp) if i > ei else sp, dist, "stop"))
                pos = 0
            elif trail:
                if pos == 1:
                    ext = max(ext, h[i])
                    sp = max(sp, ext - stop[i])
                else:
                    ext = min(ext, l[i])
                    sp = min(sp, ext + stop[i])
        if pos == 1 and xl[i] or pos == -1 and xs[i]:
            out.append((ei, i + 1, pos, ep, o[i + 1], dist, "signal"))
            pos = 0
        if not pos and (le[i] or se[i]):
            s = 1 if le[i] else -1
            pos, ei, ep, ext = s, i + 1, o[i + 1], o[i + 1]
            sp, dist = None, np.nan
            if stop is not None and stop[i] == stop[i] and stop[i] > 0:
                dist = stop[i]
                sp = ep - s * dist
    if pos:
        out.append((ei, n - 1, pos, ep, c[-1], dist, "end"))
    t = pd.DataFrame(out, columns=TRADE_COLS)
    t["entry_time"] = ctx.index[t.ei.to_numpy()]
    t["exit_time"] = ctx.index[t.xi.to_numpy()]
    t["gross"] = t.side * (t.exit - t.entry) / t.entry
    t["cost1"] = ctx.cost_pips * ctx.pip / t.entry
    t["pips"] = t.side * (t.exit - t.entry) / ctx.pip
    t["hold_h"] = (t.exit_time - t.entry_time).dt.total_seconds() / 3600
    return t


def window(t, start, end):
    return t[(t.entry_time >= start) & (t.entry_time < end)]


def daily_series(t, start, end, k):
    days = pd.bdate_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize() - pd.Timedelta("1D"), tz="UTC")
    if not len(days):
        return pd.Series(dtype=float)
    net = t.gross - k * t.cost1
    d = t.exit_time.dt.normalize().clip(upper=days[-1])
    s = net.groupby(d).sum()
    s.index = pd.DatetimeIndex(s.index)
    return s.reindex(days.union(s.index)).fillna(0.0)


def sharpe(x):
    sd = x.std()
    return float(x.mean() / sd * math.sqrt(252)) if sd > 0 else 0.0


def metrics(t, start, end, k, ctx):
    w = window(t, start, end)
    d = daily_series(w, start, end, k)
    net = w.gross - k * w.cost1
    years = max((pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25, 1e-9)
    dn = np.sqrt((np.minimum(d, 0) ** 2).mean()) if len(d) else 0
    cum = d.cumsum()
    wins, losses = net[net > 0].sum(), -net[net <= 0].sum()
    return {"trades": len(w), "net %": round(net.sum() * 100, 2), "%/yr": round(net.sum() * 100 / years, 2),
            "sharpe": round(sharpe(d), 2), "sortino": round(float(d.mean() / dn * math.sqrt(252)) if dn > 0 else 0, 2),
            "maxDD %": round(float((cum - cum.cummax()).min() * 100) if len(cum) else 0, 2),
            "PF": round(wins / losses, 2) if losses > 0 else np.inf,
            "exp pips": round(float((net * w.entry / ctx.pip).mean()) if len(w) else 0, 2),
            "win %": round(float((net > 0).mean() * 100) if len(w) else 0, 1),
            "hold h": round(float(w.hold_h.mean()) if len(w) else 0, 1)}


def buy_hold(ctx, start, end):
    m = (ctx.index >= start) & (ctx.index < end)
    c = pd.Series(ctx.c[m], index=ctx.index[m])
    d = c.resample("1D").last().dropna().pct_change().dropna()
    return {"net %": round((c.iloc[-1] / c.iloc[0] - 1) * 100, 2), "sharpe": round(sharpe(d), 2)}


def random_entry(ctx, t, start, end, k, n_sims=1000, seed=7):
    """Same trade count and holding times (in bars) as the strategy, random entry bars and
    directions inside the window, open-to-open, same costs. Returns the share of random runs
    whose net P/L is below the strategy's, and the random 95th percentile."""
    w = window(t, start, end)
    if not len(w):
        return {"rand pct": np.nan, "rand p95 %": np.nan}
    rng = np.random.default_rng(seed)
    idx = np.where((ctx.index >= start) & (ctx.index < end))[0]
    holds = np.maximum((w.xi - w.ei).to_numpy(), 1)
    lo, hi = idx[0], idx[-1] - holds.max() - 1
    if hi <= lo:
        return {"rand pct": np.nan, "rand p95 %": np.nan}
    s = rng.integers(lo, hi, size=(n_sims, len(w)))
    hh = np.array([rng.permutation(holds) for _ in range(n_sims)])
    side = rng.choice([-1, 1], size=s.shape)
    o = ctx.o
    ret = side * (o[s + hh] - o[s]) / o[s] - k * ctx.cost_pips * ctx.pip / o[s]
    tot = ret.sum(axis=1)
    mine = (w.gross - k * w.cost1).sum()
    return {"rand pct": round(float((tot < mine).mean() * 100), 1), "rand p95 %": round(float(np.percentile(tot, 95) * 100), 2)}


def deflated_sharpe(daily, trial_srs, n_trials):
    """Bailey & Lopez de Prado (2014). daily: the selected config's daily returns; trial_srs: the
    per-day Sharpe of every config tried (same period). Returns the probability that the true
    Sharpe is > 0 after allowing for picking the best of n_trials."""
    x = np.asarray(daily, float)
    if len(x) < 30 or x.std() == 0:
        return np.nan
    sr = x.mean() / x.std()
    g = 0.5772156649
    v = np.var(trial_srs)
    n = max(n_trials, 2)
    sr0 = math.sqrt(v) * ((1 - g) * norm.ppf(1 - 1 / n) + g * norm.ppf(1 - 1 / (n * math.e)))
    g3, g4 = skew(x), kurtosis(x, fisher=False)
    den = math.sqrt(max(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2, 1e-12))
    return round(float(norm.cdf((sr - sr0) * math.sqrt(len(x) - 1) / den)), 3)


def walk_forward(runs, ctx, first_year, last_year, is_years=3, min_trades=10, k_select=1.0):
    """Rolling re-fit: for each year Y, pick the config with the best Sharpe over the previous
    is_years (k_select x costs, >= min_trades), trade it in year Y. runs: {label: trades}.
    Returns (concatenated out-of-sample trades, list of (year, chosen label))."""
    oos, picks = [], []
    for y in range(first_year + is_years, last_year + 1):
        a, b = pd.Timestamp(f"{y - is_years}-01-01", tz="UTC"), pd.Timestamp(f"{y}-01-01", tz="UTC")
        e = pd.Timestamp(f"{y + 1}-01-01", tz="UTC")
        best, best_sr = None, -np.inf
        for lab, t in runs.items():
            w = window(t, a, b)
            if len(w) < min_trades:
                continue
            sr = sharpe(daily_series(w, a, b, k_select))
            if sr > best_sr:
                best, best_sr = lab, sr
        if best is None:
            continue
        picks.append((y, best))
        oos.append(window(runs[best], b, e))
    return (pd.concat(oos) if oos else pd.DataFrame(columns=runs[next(iter(runs))].columns)), picks


def regimes(ctx, t, k):
    a, vr = ctx.regimes()
    w = t.copy()
    w["net_pips"] = (w.gross - k * w.cost1) * w.entry / ctx.pip
    sig = (w.ei - 1).clip(lower=0).to_numpy()          # regime known at the signal bar
    w["trend"] = np.select([a[sig] > 25, a[sig] < 20], ["trend ADX>25", "range ADX<20"], "ADX 20-25")
    w["vol"] = np.select([vr[sig] < 1 / 3, vr[sig] > 2 / 3], ["low vol", "high vol"], "mid vol")
    w.loc[np.isnan(vr[sig]), "vol"] = "n/a"
    rows = []
    for col in ("trend", "vol"):
        for g, x in w.groupby(col):
            wins, losses = x.net_pips[x.net_pips > 0].sum(), -x.net_pips[x.net_pips <= 0].sum()
            rows.append({"regime": g, "trades": len(x), "exp pips": round(x.net_pips.mean(), 2),
                         "PF": round(wins / losses, 2) if losses > 0 else np.inf})
    return pd.DataFrame(rows)


def r_equity(t, start, end, k, risk=0.01):
    """For stop-based strategies: fixed % of equity risked per trade (size = risk / stop distance).
    Returns compounded % return and max drawdown % over the window."""
    w = window(t, start, end).dropna(subset=["stop_dist"])
    if not len(w):
        return {"1%-risk ret %": np.nan, "1%-risk DD %": np.nan, "avg R": np.nan}
    R = (w.gross * w.entry - k * w.cost1 * w.entry) / w.stop_dist
    eq = (1 + risk * R.to_numpy()).cumprod()
    peak = np.maximum.accumulate(np.r_[1.0, eq])[1:]
    return {"avg R": round(float(R.mean()), 3), "1%-risk ret %": round((eq[-1] - 1) * 100, 1),
            "1%-risk DD %": round(float((eq / peak - 1).min() * 100), 1)}
