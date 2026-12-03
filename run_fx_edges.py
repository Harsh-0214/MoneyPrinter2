"""Documented FX edges not tested before + the "box method" (Dec 3 2026).

    python run_fx_edges.py          # needs MetaTrader 5 open (daily history)

L1  Time of day (Breedon & Ranaldo 2013, J. Money Credit Banking 45(5): currencies depreciate in
    their own trading hours, net buying of foreign currency by locals). Fixed from the paper, local
    clock times, weekdays, 1-hour bars 2010-26 (broker, gaps filled from histdata):
      EURUSD / GBPUSD: short 08:00-13:00 London ("EU"), long 09:00-16:00 New York ("US"), both ("EU+US")
      USDJPY: long 09:00-15:00 Tokyo, short 09:00-16:00 New York, both
      AUDUSD: short 10:00-16:00 Sydney, long 09:00-16:00 New York, both
L2  Time-series momentum (Moskowitz, Ooi & Pedersen 2012), 9 currencies vs USD (EUR GBP JPY AUD NZD
    CAD CHF NOK SEK), month-end: sign of the last L-month return (L = 1, 3, 12, and the average of
    the three signs), each currency scaled to 10%/yr volatility (60-day), equal share of the book.
L3  Value (Asness, Moskowitz & Pedersen 2013; 5-year reversal as the PPP proxy): long the 3
    currencies that fell most vs USD over 60 months, short the 3 that rose most, monthly; and
    L2 ensemble + L3 50/50 ("value + momentum").
    L2 / L3: broker daily closes 1993-2026, price only; "+carry" adds the 3-month rate gap
    (OECD, 2005+) - a real broker keeps a markup on swaps, so +carry is optimistic.
    Cost: 2x the broker spread on every unit of turnover.
B1  Box method, fade (TradingView "Box Theory" style): the box = the previous FX day's high / low
    (day from 22:00 UTC). Long when a 1-hour candle closes in the bottom `z` of the box (z = 0.2 /
    0.3) or sweeps below the box low and closes back inside ("reclaim"); short mirrored at the top.
    Target the midpoint or the opposite edge; stop `s` x box height beyond the edge (0.1 / 0.25).
    Signals 07:00-16:00 UTC, one trade a day, out at 21:00 UTC. Stop first if both hit in a bar.
B2  Box method, breakout: a 1-hour close outside the box -> trade the break, stop at the box
    midpoint, target `k` x box height beyond the edge (0.5 / 1), out at 21:00 UTC.
B3  Darvas box (daily, 1993-2026): top = an N-day high not exceeded for 3 days, bottom = the
    lowest low since that high; buy a close above the top (sell mirrored), stop at the box bottom,
    trailing up to the lowest low of the last m days. N = 20 / 55, m = 10 / 20.
Intraday costs per round trip (1x): EURUSD 1.8, GBPUSD 2.4, USDJPY 2.0, AUDUSD 1.8 pips.

PASS (fixed before the run, run_round3.verdict at 1x): PF >= 1.15 over 2021-25 with >= 4 of 5
years up, 2026 not negative, profitable before 2021 - AND still net positive over 2021-26 at 2x.
Writes results/fx_edges.csv.
"""
import numpy as np
import pandas as pd

from run_round3 import verdict

PIP = {"EURUSD": 0.0001, "GBPUSD": 0.0001, "USDJPY": 0.01, "AUDUSD": 0.0001}
COST = {"EURUSD": 1.8, "GBPUSD": 2.4, "USDJPY": 2.0, "AUDUSD": 1.8}
LEGS = {"EUR": ("EURUSD.", 1), "GBP": ("GBPUSD.", 1), "AUD": ("AUDUSD.", 1), "NZD": ("NZDUSD.", 1),
        "JPY": ("USDJPY.", -1), "CAD": ("USDCAD.", -1), "CHF": ("USDCHF.", -1), "NOK": ("USDNOK.", -1),
        "SEK": ("USDSEK.", -1)}
OECD = {"AUS": "AUD", "EA19": "EUR", "EA20": "EUR", "EA": "EUR", "GBR": "GBP", "JPN": "JPY", "NZL": "NZD",
        "CAN": "CAD", "CHE": "CHF", "NOR": "NOK", "SWE": "SEK", "USA": "USD"}


def judge(t, label, extra=None):
    """t: DataFrame with columns ret1 (1x net), ret2 (2x net), indexed by exit date."""
    t = t.sort_index()
    t.index = pd.DatetimeIndex(t.index).tz_localize(None) if getattr(t.index, "tz", None) else pd.DatetimeIndex(t.index)
    row = verdict(t.ret1, label)
    late = t[t.index >= "2021-01-01"]
    row["2021-26 net% 2x"] = round(late.ret2.sum() * 100, 2)
    row["gross bp/trade"] = round(t.gross.mean() * 1e4, 2) if "gross" in t else np.nan
    row["PASS"] = bool(row.get("PASS")) and row["2021-26 net% 2x"] > 0
    row.update(extra or {})
    return row


# ------------------------------------------------------------------ L1 time of day
SESSIONS = {"EURUSD": [("EU", "Europe/London", 8, 13, -1), ("US", "America/New_York", 9, 16, 1)],
            "GBPUSD": [("EU", "Europe/London", 8, 13, -1), ("US", "America/New_York", 9, 16, 1)],
            "USDJPY": [("Tokyo", "Asia/Tokyo", 9, 15, 1), ("US", "America/New_York", 9, 16, -1)],
            "AUDUSD": [("Sydney", "Australia/Sydney", 10, 16, -1), ("US", "America/New_York", 9, 16, 1)]}


def session_trades(bars, tz, h0, h1, side, cost):
    loc = bars.index.tz_convert(tz)
    df = pd.DataFrame({"o": bars.open.to_numpy(), "hour": loc.hour, "date": loc.date, "dow": loc.dayofweek},
                      index=bars.index)
    df = df[df.dow < 5]
    a = df[df.hour == h0].drop_duplicates("date").set_index("date")
    b = df[df.hour == h1].drop_duplicates("date").set_index("date")
    j = a.join(b, lsuffix="_a", rsuffix="_b", how="inner")
    gross = side * (j.o_b / j.o_a - 1)
    c = cost / j.o_a
    idx = pd.to_datetime(j.index)
    return pd.DataFrame({"gross": gross.to_numpy(), "ret1": (gross - c).to_numpy(), "ret2": (gross - 2 * c).to_numpy()}, index=idx)


def test_time_of_day(h1):
    rows = []
    for sym, sess in SESSIONS.items():
        cost = COST[sym] * PIP[sym]
        legs = {name: session_trades(h1[sym], tz, a, b, s, cost) for name, tz, a, b, s in sess}
        for name, t in legs.items():
            rows.append(judge(t, f"L1 {sym} {name} {'long' if dict((n, s) for n, _, _, _, s in sess)[name] > 0 else 'short'}"))
        both = pd.concat(legs.values())
        rows.append(judge(both, f"L1 {sym} both sessions"))
    return rows


# ------------------------------------------------------------------ L2 / L3 monthly
def load_monthly():
    import MetaTrader5 as mt5
    mt5.initialize()
    px, cost = {}, {}
    for ccy, (sym, sign) in LEGS.items():
        mt5.symbol_select(sym, True)
        r = pd.DataFrame(mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_D1, 0, 9000))
        i = mt5.symbol_info(sym)
        s = pd.Series(r.close.values, index=pd.to_datetime(r.time, unit="s"))
        px[ccy] = s if sign == 1 else 1 / s
        cost[ccy] = 2 * i.spread * i.point / float(s.iloc[-1])
    mt5.shutdown()
    d = pd.DataFrame(px).sort_index()
    d = d[d.index.dayofweek < 5]
    return d, pd.Series(cost)


def load_rates():
    d = pd.read_csv("data/rates/oecd.csv")
    d = d[d.REF_AREA.isin(OECD)]
    d["ccy"] = d.REF_AREA.map(OECD)
    p = d.pivot_table(index="TIME_PERIOD", columns="ccy", values="OBS_VALUE")
    p.index = pd.PeriodIndex(p.index, freq="M")
    return p.ffill() / 100


def monthly_book(daily, cost, weights_fn, rates=None):
    """weights_fn(month_end, history) -> Series of weights per currency (USD value of position
    per unit of capital). Returns DataFrame of monthly gross / net, indexed by the month's end."""
    m = daily.resample("ME").last()
    have = daily.notna().resample("ME").sum() >= 15
    r = m.pct_change(fill_method=None)
    out, w_old = [], pd.Series(0.0, index=daily.columns)
    for k in range(len(m) - 1):
        t0, t1 = m.index[k], m.index[k + 1]
        w = weights_fn(k, m, r, daily[daily.index <= t0]).reindex(daily.columns).fillna(0.0)
        ok = have.iloc[k] & have.iloc[k + 1] & r.iloc[k + 1].notna()
        w = w.where(ok, 0.0)
        if (w != 0).sum() == 0:
            w_old = w
            continue
        g = float((w * r.iloc[k + 1].fillna(0)).sum())
        tc = float((w - w_old).abs().mul(cost).sum())
        carry = np.nan
        if rates is not None:
            per = t1.to_period("M")
            if per in rates.index and "USD" in rates:
                rr = rates.loc[per]
                carry = float(sum(w[c] * (rr.get(c, np.nan) - rr["USD"]) / 12 for c in w.index if w[c] != 0
                                  and not np.isnan(rr.get(c, np.nan))))
        out.append((t1, g, tc, carry))
        w_old = w
    o = pd.DataFrame(out, columns=["t", "gross", "tc", "carry"]).set_index("t")
    return o


def vol(daily, n=60):
    return daily.pct_change(fill_method=None).tail(n).std() * np.sqrt(261)


def tsmom(L):
    def f(k, m, r, hist):
        if k < 12:
            return pd.Series(dtype=float)
        Ls = [1, 3, 12] if L == "ens" else [L]
        sig = sum(np.sign(m.iloc[k] / m.iloc[k - l] - 1) for l in Ls) / len(Ls)
        v = vol(hist).replace(0, np.nan)
        n = sig.notna().sum()
        return (sig * 0.10 / v / max(n, 1)).dropna()
    return f


def value(k, m, r, hist):
    if k < 60:
        return pd.Series(dtype=float)
    past = (m.iloc[k] / m.iloc[k - 60] - 1).dropna()
    if len(past) < 6:
        return pd.Series(dtype=float)
    s = past.sort_values()
    w = pd.Series(0.0, index=past.index)
    w[s.index[:3]] = 1 / 3
    w[s.index[-3:]] = -1 / 3
    return w


def test_monthly():
    daily, cost = load_monthly()
    print("daily FX:", daily.index.min().date(), "..", daily.index.max().date(), "| months with data per ccy:",
          (daily.notna().resample("ME").sum() >= 15).sum().to_dict())
    rates = load_rates()
    books = {f"L2 TSMOM {L}m" if L != "ens" else "L2 TSMOM 1+3+12m": monthly_book(daily, cost, tsmom(L), rates)
             for L in (1, 3, 12, "ens")}
    books["L3 value 5y reversal"] = monthly_book(daily, cost, value, rates)
    a, b = books["L2 TSMOM 1+3+12m"], books["L3 value 5y reversal"]
    j = a.join(b, lsuffix="_a", rsuffix="_b", how="inner")
    books["L2+L3 value + momentum"] = pd.DataFrame({"gross": (j.gross_a + j.gross_b) / 2, "tc": (j.tc_a + j.tc_b) / 2,
                                                    "carry": (j.carry_a + j.carry_b) / 2}, index=j.index)
    rows = []
    for name, o in books.items():
        t = pd.DataFrame({"gross": o.gross, "ret1": o.gross - o.tc / 2, "ret2": o.gross - o.tc}, index=o.index)
        sr = lambda x: round(float(x.mean() / x.std() * np.sqrt(12)), 2) if x.std() > 0 else np.nan
        rows.append(judge(t, f"{name} (price only)", {"sharpe/yr": sr(t.ret1)}))
        c = o.dropna(subset=["carry"])
        if len(c):
            tc = pd.DataFrame({"gross": c.gross + c.carry, "ret1": c.gross + c.carry - c.tc / 2, "ret2": c.gross + c.carry - c.tc},
                              index=c.index)
            rows.append(judge(tc, f"{name} +carry (2005+)", {"sharpe/yr": sr(tc.ret1)}))
    return rows


# ------------------------------------------------------------------ B1 / B2 box method
def box_arrays(bars):
    key = (bars.index + pd.Timedelta("2h")).normalize()           # FX day starts 22:00 UTC
    g = bars.groupby(key)
    dhi, dlo = g.high.max(), g.low.min()
    days = dhi.index
    prev_hi = pd.Series(dhi.shift(1).to_numpy(), index=days)
    prev_lo = pd.Series(dlo.shift(1).to_numpy(), index=days)
    return (np.asarray(pd.factorize(key)[0]), prev_hi.reindex(key).to_numpy(), prev_lo.reindex(key).to_numpy(),
            bars.index.hour.to_numpy())


def box_sim(bars, arrs, mode, cost, z=0.2, target="mid", s=0.1, k=1.0):
    day, bh, bl, hr = arrs
    o, h, l, c = (bars[x].to_numpy() for x in ("open", "high", "low", "close"))
    n, out, pos, done_day = len(c), [], 0, -1
    for i in range(n - 1):
        if pos:
            px = None
            if pos == 1:
                if l[i] <= sp:
                    px = min(o[i], sp) if i > ei else sp
                elif h[i] >= tp:
                    px = max(o[i], tp) if i > ei else tp
            else:
                if h[i] >= sp:
                    px = max(o[i], sp) if i > ei else sp
                elif l[i] <= tp:
                    px = min(o[i], tp) if i > ei else tp
            if px is None and (hr[i + 1] >= 21 or day[i + 1] != day[i]):
                px, i_x = o[i + 1], i + 1
            else:
                i_x = i
            if px is not None:
                out.append((bars.index[i_x], pos * (px / ep - 1)))
                pos = 0
            continue
        if day[i] == done_day or not (7 <= hr[i] <= 16) or not (bh[i] > bl[i]) or day[i + 1] != day[i]:
            continue
        R, mid = bh[i] - bl[i], (bh[i] + bl[i]) / 2
        side = 0
        if mode == "fade":
            if target == "mid":
                tl, ts = mid, mid
            else:
                tl, ts = bh[i], bl[i]
            if z == "reclaim":
                if l[i] < bl[i] < c[i] < mid:
                    side = 1
                elif h[i] > bh[i] > c[i] > mid:
                    side = -1
            else:
                if bl[i] <= c[i] <= bl[i] + z * R:
                    side = 1
                elif bh[i] - z * R <= c[i] <= bh[i]:
                    side = -1
            if side:
                tp_, sp_ = (tl, bl[i] - s * R) if side == 1 else (ts, bh[i] + s * R)
        else:
            if c[i] > bh[i]:
                side, tp_, sp_ = 1, bh[i] + k * R, mid
            elif c[i] < bl[i]:
                side, tp_, sp_ = -1, bl[i] - k * R, mid
        if not side:
            continue
        e = o[i + 1]
        if (side == 1 and not (sp_ < e < tp_)) or (side == -1 and not (tp_ < e < sp_)):
            continue
        pos, ei, ep, tp, sp, done_day = side, i + 1, e, tp_, sp_, day[i]
    t = pd.DataFrame(out, columns=["t", "gross"]).set_index("t")
    cf = cost / bars.close.median()
    t["ret1"], t["ret2"] = t.gross - cf, t.gross - 2 * cf
    return t


def test_box(h1):
    rows = []
    for sym in ("EURUSD", "GBPUSD", "USDJPY"):
        bars = h1[sym]
        arrs = box_arrays(bars)
        cost = COST[sym] * PIP[sym]
        for z in (0.2, 0.3, "reclaim"):
            for tgt in ("mid", "edge"):
                for s in (0.1, 0.25):
                    t = box_sim(bars, arrs, "fade", cost, z=z, target=tgt, s=s)
                    rows.append(judge(t, f"B1 {sym} box fade {('zone ' + str(z)) if z != 'reclaim' else 'sweep+reclaim'} -> {tgt}, stop {s}"))
        for k in (0.5, 1.0):
            t = box_sim(bars, arrs, "break", cost, k=k)
            rows.append(judge(t, f"B2 {sym} box breakout target {k}x"))
    return rows


# ------------------------------------------------------------------ B3 Darvas
def darvas(d, N, m, cost):
    h, lo, c, idx = d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy(), d.index
    n = len(c)
    hh = pd.Series(h).rolling(N).max().to_numpy()
    ll = pd.Series(lo).rolling(N).min().to_numpy()
    # index of the N-day high / low (age in days)
    age_hi = pd.Series(h).rolling(N).apply(lambda w: len(w) - 1 - np.argmax(w), raw=True).to_numpy()
    age_lo = pd.Series(lo).rolling(N).apply(lambda w: len(w) - 1 - np.argmin(w), raw=True).to_numpy()
    out, i = [], N
    while i < n - 1:
        side = 0
        a = int(age_hi[i - 1]) if not np.isnan(age_hi[i - 1]) else -1
        b = int(age_lo[i - 1]) if not np.isnan(age_lo[i - 1]) else -1
        if a >= 3:
            top, bot = hh[i - 1], lo[i - 1 - a:i].min()
            if c[i] > top:
                side, stop = 1, bot
        if not side and b >= 3:
            bot2, top2 = ll[i - 1], h[i - 1 - b:i].max()
            if c[i] < bot2:
                side, stop = -1, top2
        if not side:
            i += 1
            continue
        e, j = c[i], i + 1
        while j < n:
            if side == 1 and lo[j] <= stop:
                px = min(stop, d.open.iloc[j])
                break
            if side == -1 and h[j] >= stop:
                px = max(stop, d.open.iloc[j])
                break
            if j == n - 1:
                px = c[j]
                break
            w0 = max(i + 1, j - m + 1)
            stop = max(stop, lo[w0:j + 1].min()) if side == 1 else min(stop, h[w0:j + 1].max())
            j += 1
        out.append((idx[j], side * (px / e - 1)))
        i = j + 1
    t = pd.DataFrame(out, columns=["t", "gross"]).set_index("t")
    t["ret1"], t["ret2"] = t.gross - cost, t.gross - 2 * cost
    return t


def test_darvas():
    from run_round3 import load_daily
    syms = {"EURUSD": "EURUSD.", "GBPUSD": "GBPUSD.", "USDJPY": "USDJPY.", "AUDUSD": "AUDUSD."}
    d0, _ = load_daily(list(syms.values()))
    rows = []
    for s, b in syms.items():
        d = d0[b]
        cost = COST[s] * PIP[s] / float(d.close.median())
        for N in (20, 55):
            for m in (10, 20):
                rows.append(judge(darvas(d, N, m, cost), f"B3 {s} Darvas box N={N} trail {m}d"))
    return rows


def main():
    from run_stochlab import load_h1
    h1 = {s: load_h1(s) for s in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD")}
    rows = test_time_of_day(h1) + test_monthly() + test_box(h1) + test_darvas()
    df = pd.DataFrame(rows)
    pd.set_option("display.width", 300)
    pd.set_option("display.max_rows", 500)
    cols = ["rule", "trades", "gross bp/trade", "avg %/trade", "pre-2021 %/yr", "pre-2021 PF", "2021-25 %/yr", "2021-25 PF",
            "yrs up 21-25", "2026 %/yr", "2026 PF", "2021-26 net% 2x", "sharpe/yr", "PASS"]
    print(df[[c for c in cols if c in df]].to_string(index=False))
    print(f"\n{len(df)} rules, {int(df.PASS.sum())} pass: {list(df[df.PASS].rule)}")
    df.to_csv("results/fx_edges.csv", index=False)


if __name__ == "__main__":
    main()
