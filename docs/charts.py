"""Trading charts for the PDFs, drawn from the bot's own data.

Price charts show one real backtest trade per strategy (histdata candles in data/cache/,
trades in results/portfolio_trades_hist.csv). Result charts replay the live portfolio the
way run_portfolio.py does. Every chart returns None if its data is missing, and the PDF
simply leaves it out.
"""
import math
import os
import sys

import numpy as np
import pandas as pd
from reportlab.graphics.shapes import Line, Polygon, PolyLine, Rect
from reportlab.lib import colors

from docstyle import (ACCENT, FAINT, GOLD, GREEN, INK, MUTED, PURPLE, RANGE, RED, RULE, W,
                      panel, s)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LDN = "Europe/London"


# ----------------------------------------------------------------------------- data
def bars(sym, tf):
    p = os.path.join(ROOT, "data", "cache", f"{sym}_M1_histdata.csv.{tf}.pkl")
    return pd.read_pickle(p) if os.path.exists(p) else None


def daily(sym):
    """London-day candles from the hourly cache (Sunday evening folds into Monday)."""
    h = bars(sym, "1h")
    if h is None:
        return None
    loc = h.tz_convert(LDN)
    key = loc.index.normalize().tz_localize(None)
    key = key + pd.to_timedelta((key.dayofweek == 6).astype(int), unit="D")
    g = loc.groupby(key)
    return pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last()})


def trades():
    p = os.path.join(ROOT, "results", "portfolio_trades_hist.csv")
    if not os.path.exists(p):
        return None
    t = pd.read_csv(p)
    for c in ("entry_time", "exit_time"):
        t[c] = pd.to_datetime(t[c], utc=True)
    return t


def one_day(sym, tf, day, start="00:00", end="21:30"):
    b = bars(sym, tf)
    if b is None:
        return None
    loc = b.tz_convert(LDN)
    return loc[(loc.index >= pd.Timestamp(f"{day} {start}", tz=LDN)) &
               (loc.index < pd.Timestamp(f"{day} {end}", tz=LDN))]


# ----------------------------------------------------------------------------- candle chart
class Candles:
    """A candlestick panel with helpers for levels, boxes, markers and notes."""

    def __init__(self, df, h, caption, extra=(), right=46, top=24, bottom=20):
        self.df, self.h = df, h
        self.d = panel(h, caption)
        self.x0, self.x1 = 10, W - right
        self.y0, self.y1 = bottom, h - top
        lo = min([df.low.min(), *extra])
        hi = max([df.high.max(), *extra])
        pad = (hi - lo) * 0.07
        self.lo, self.hi = lo - pad, hi + pad
        self.step = (self.x1 - self.x0) / len(df)

    def X(self, i):
        return self.x0 + (i + 0.5) * self.step

    def Y(self, p):
        return self.y0 + (p - self.lo) / (self.hi - self.lo) * (self.y1 - self.y0)

    def at(self, ts):
        return int(self.df.index.get_indexer([pd.Timestamp(ts).tz_convert(self.df.index.tz)], method="nearest")[0])

    def grid(self, fmt="{:.4f}", n=4):
        span = self.hi - self.lo
        raw = span / n
        mag = 10 ** math.floor(math.log10(raw))
        step = min((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), default=raw)
        v = math.ceil(self.lo / step) * step
        while v < self.hi:
            y = self.Y(v)
            self.d.add(Line(self.x0, y, self.x1, y, strokeColor=FAINT, strokeWidth=0.5))
            s(self.d, self.x1 + 4, y - 2.5, fmt.format(v), MUTED, 6.6)
            v += step

    def candles(self):
        bw = max(self.step * 0.62, 0.8)
        for i, r in enumerate(self.df.itertuples()):
            col = GREEN if r.close >= r.open else RED
            x = self.X(i)
            self.d.add(Line(x, self.Y(r.low), x, self.Y(r.high), strokeColor=col, strokeWidth=0.6))
            y0, y1 = self.Y(min(r.open, r.close)), self.Y(max(r.open, r.close))
            self.d.add(Rect(x - bw / 2, y0, bw, max(y1 - y0, 0.6), fillColor=col, strokeColor=col, strokeWidth=0.3))

    def xlabels(self, every, fmt):
        for i, ts in enumerate(self.df.index):
            if every(i, ts):
                s(self.d, self.X(i), 7, ts.strftime(fmt), MUTED, 6.6, anchor="middle")

    def hline(self, p, i0=0, i1=None, color=MUTED, dash=(3, 2), width=0.8, label=None, lx=None,
              above=True, anchor="start", bold=False):
        i1 = len(self.df) - 1 if i1 is None else i1
        y = self.Y(p)
        self.d.add(Line(self.X(i0) - self.step / 2, y, self.X(i1) + self.step / 2, y, strokeColor=color,
                        strokeWidth=width, strokeDashArray=list(dash) if dash else None))
        if label:
            x = self.X(i0) + 2 if lx is None else lx
            s(self.d, x, y + 3 if above else y - 9, label, color, 7.2, bold, anchor)

    def box(self, i0, i1, p0, p1, color=ACCENT, fill=RANGE):
        x0, x1 = self.X(i0) - self.step / 2, self.X(i1) + self.step / 2
        self.d.add(Rect(x0, self.Y(p0), x1 - x0, self.Y(p1) - self.Y(p0), fillColor=fill,
                        strokeColor=color, strokeWidth=0.5))

    def mark(self, i, p, up, color, label=None, anchor="middle", dx=0, gap=4):
        x, y = self.X(i), self.Y(p)
        if up:                                      # arrow under the price, pointing up
            y -= gap
            self.d.add(Polygon([x, y, x - 4.5, y - 8, x + 4.5, y - 8], fillColor=color, strokeColor=color))
            ty = y - 18
        else:
            y += gap
            self.d.add(Polygon([x, y, x - 4.5, y + 8, x + 4.5, y + 8], fillColor=color, strokeColor=color))
            ty = y + 11
        if label:
            s(self.d, x + dx, ty, label, color, 7.4, True, anchor)

    def line(self, vals, color, width=1, dash=None):
        pts = [c for i, v in enumerate(vals) if not np.isnan(v) for c in (self.X(i), self.Y(v))]
        if len(pts) >= 4:
            self.d.add(PolyLine(pts, strokeColor=color, strokeWidth=width,
                                strokeDashArray=list(dash) if dash else None))

    def note(self, x, y, text, color=MUTED, anchor="start", bold=False, size=7.2):
        s(self.d, x, y, text, color, size, bold, anchor)


def _pick(t, unit, day):
    x = t[(t.unit == unit) & (t.entry_time.dt.tz_convert(LDN).dt.strftime("%Y-%m-%d") == day)]
    return None if x.empty else x.iloc[0]


# ----------------------------------------------------------------------------- strategy charts
def breakout_chart():
    t = trades()
    df = one_day("GBPUSD", "15min", "2022-11-23", end="17:00")
    if t is None or df is None or df.empty:
        return None
    tr = _pick(t, "GBPUSD", "2022-11-23")
    m5 = one_day("GBPUSD", "5min", "2022-11-23", end="17:00")
    rng = df[df.index.hour < 8]
    hi, lo = rng.high.max(), rng.low.min()
    entry = m5.loc[m5.index >= tr.entry_time.tz_convert(LDN)].iloc[0].open
    target = entry + 2 * (entry - lo)
    c = Candles(df, 205, "London Breakout: GBPUSD, 23 Nov 2022 (a real backtest trade, 15-min candles, London time)",
                extra=(target,))
    c.grid("{:.4f}")
    i8 = c.at(pd.Timestamp("2022-11-23 08:00", tz=LDN))
    c.box(0, i8 - 1, lo, hi)
    c.note(c.X(1), c.Y(hi) + 4, f"overnight range {(hi - lo) * 1e4:.0f} pips", ACCENT, bold=True)
    ie = c.at(tr.entry_time)
    ix = c.at(tr.exit_time)
    c.hline(hi, i8 - 1, ie, ACCENT, (2, 2), 0.6)
    c.hline(entry, ie, ix, GREEN, None, 0.9)
    c.hline(lo, ie, ix, RED, (3, 2), 0.9, f"stop = range low  (-1R)", above=False)
    c.hline(target, ie, ix, GREEN, (3, 2), 0.9, "target 2R  (+2R)", above=True)
    c.mark(ie, df.low.iloc[ie], True, GREEN, "10:40 still above the range: BUY", anchor="start", dx=-4)
    c.mark(ix, target, False, GREEN, "target hit 14:45", anchor="end", dx=-8)
    c.candles()
    c.xlabels(lambda i, ts: ts.minute == 0 and ts.hour % 2 == 0, "%H:%M")
    return c.d


def sweep_chart(day="2022-12-13"):
    t = trades()
    df = one_day("GBPUSD", "15min", day, end="13:00")
    if t is None or df is None or df.empty:
        return None
    tr = _pick(t, "GBPUSD", day)
    m5 = one_day("GBPUSD", "5min", day, end="13:00")
    rng = df[df.index.hour < 8]
    hi, lo = rng.high.max(), rng.low.min()
    long_ = tr.side == 1
    win = m5[(m5.index.hour >= 8) & (m5.index < tr.entry_time.tz_convert(LDN))]
    spike = win.low.min() if long_ else win.high.max()
    tsp = win.low.idxmin() if long_ else win.high.idxmax()
    edge, far = (lo, hi) if long_ else (hi, lo)
    stop = spike - 0.0001 if long_ else spike + 0.0001
    c = Candles(df, 205, f"London Sweep: GBPUSD, {pd.Timestamp(day):%d %b %Y} "
                "(a real backtest trade, 15-min candles, London time)")
    c.grid("{:.4f}")
    i8 = c.at(pd.Timestamp(f"{day} 08:00", tz=LDN))
    c.box(0, i8 - 1, lo, hi)
    c.note(c.X(1), c.Y(hi) + 4, f"overnight range {(hi - lo) * 1e4:.0f} pips", ACCENT, bold=True)
    isp, ie, ix = c.at(tsp), c.at(tr.entry_time), c.at(tr.exit_time)
    c.hline(edge, i8 - 1, ix, ACCENT, (2, 2), 0.6)
    c.hline(stop, isp - 1, ix, RED, (3, 2), 0.9, "stop just past the spike", above=long_,
            lx=c.X(ix), anchor="end")
    c.hline(far, ie, ix, GREEN, (3, 2), 0.9, "target: the other side of the range", above=long_,
            lx=c.X(ie) - 4, anchor="end")
    c.mark(isp, spike, long_, RED, "", gap=5)
    c.note(c.X(isp) - 9, c.Y(spike) - 12 if long_ else c.Y(spike) + 7, "1. spikes past the range, hitting stops",
           RED, anchor="end", bold=True)
    c.mark(ie, df.low.iloc[ie] if long_ else df.high.iloc[ie], long_, GREEN,
           "2. snaps back: " + ("BUY" if long_ else "SELL"), anchor="start", dx=-4)
    if tr.exit_reason == "target":
        c.mark(ix, far, not long_, GREEN, f"3. target hit, +{tr.r_multiple:.1f}R", anchor="end", dx=4)
    c.candles()
    c.xlabels(lambda i, ts: ts.minute == 0 and ts.hour % 2 == 0, "%H:%M")
    return c.d


def pullback_chart():
    t = trades()
    d = daily("GBPUSD")
    if t is None or d is None:
        return None
    tr = _pick(t, "GBPUSD:pullback", "2025-06-18")
    if tr is None:
        tr = _pick(t, "GBPUSD:pullback", "2025-06-17")
    sma200 = d.close.rolling(200).mean()
    sma5 = d.close.rolling(5).mean()
    idx = d.index[(d.index >= "2025-04-28") & (d.index <= "2025-07-10")]
    df = d.loc[idx].copy()
    df.index = df.index.tz_localize(LDN)
    c = Candles(df, 200, "GBPUSD dip-buy: June 2025 (a real backtest trade, daily candles)")
    c.grid("{:.3f}")
    c.line(sma5.loc[idx].to_numpy(), PURPLE, 0.9)
    ie = c.at(tr.entry_time)
    ix = c.at(tr.exit_time)
    c.note(c.X(1), c.y1 - 6, "purple line = 5-day average", PURPLE, bold=True)
    c.note(c.X(1), c.y1 - 17, f"uptrend: price is above its 200-day average ({sma200.loc[idx].iloc[-1]:.3f}, below this chart), so only dips are bought", MUTED)
    c.mark(ie - 1, df.low.iloc[ie - 1], True, GREEN, "sharp 2-day drop: BUY", dx=0)
    c.mark(ix, df.high.iloc[ix], False, ACCENT, f"back above the 5-day line: SELL (+{tr.r_multiple:.1f}R)", anchor="end", dx=6)
    c.candles()
    c.xlabels(lambda i, ts: ts.dayofweek == 0 and ts.day <= 7, "%b")
    return c.d


def gold_chart():
    t = trades()
    d = daily("XAUUSD")
    if t is None or d is None:
        return None
    main = _pick(t, "XAUUSD:fast", "2025-08-29")
    add = t[(t.unit == "XAUUSD:add20") & (t.entry_time >= main.entry_time) & (t.entry_time <= main.exit_time)].iloc[0]
    hh = d.high.rolling(20).max().shift(1)
    tr_ = np.maximum(d.high - d.low, np.maximum(abs(d.high - d.close.shift()), abs(d.low - d.close.shift())))
    atr = tr_.rolling(20).mean().shift(1)
    idx = d.index[(d.index >= "2025-06-23") & (d.index <= "2025-10-24")]
    df = d.loc[idx].copy()
    df.index = df.index.tz_localize(LDN)
    ent = main.entry_time.tz_convert(LDN).normalize().tz_localize(None)
    ex = main.exit_time.tz_convert(LDN).normalize().tz_localize(None)
    trail, best = [], -1e9
    for k in idx:
        if ent <= k <= ex:
            best = max(best, d.close[k] - 2 * atr[k])
            trail.append(best)
        else:
            trail.append(np.nan)
    c = Candles(df, 215, "Gold trend: XAUUSD, Jul to Oct 2025 (a real backtest trade, daily candles)")
    c.grid("{:,.0f}")
    hl = hh.loc[idx].to_numpy()
    c.line(np.where(np.arange(len(idx)) <= c.at(main.entry_time), hl, np.nan), GOLD, 1.1, (4, 2))
    c.line(np.array(trail), RED, 1, (2, 2))
    ie, ia, ix = c.at(main.entry_time) - 1, c.at(add.entry_time), c.at(main.exit_time)
    c.note(c.X(1), c.Y(np.nanmax(hl[:ie + 1])) + 6, "gold line: highest price of the last 20 days", GOLD, bold=True)
    c.mark(ie, df.low.iloc[ie], True, GREEN, "closes above it: BUY", anchor="start", dx=-4)
    c.mark(ia, df.low.iloc[ia], True, PURPLE, "", gap=14)
    c.note(c.X(ia) + 8, c.Y(df.low.iloc[ia]) - 40, "+0.5R up: add a 2nd position", PURPLE, bold=True)
    j = ie + (ix - ie) // 2
    c.note(c.X(j) + 6, c.Y(trail[j]) - 12, "red dots: trailing stop, only moves up", RED)
    c.mark(ix, df.high.iloc[ix], False, INK, f"stopped out 9 Oct: +{main.r_multiple:.1f}R and +{add.r_multiple:.1f}R",
           anchor="end", dx=4)
    c.candles()
    c.xlabels(lambda i, ts: i > 0 and ts.month != df.index[i - 1].month, "%b")
    return c.d


def usdjpy_chart():
    t = trades()
    day = "2022-09-06"
    df = one_day("USDJPY", "15min", day, end="21:30")
    if t is None or df is None or df.empty:
        return None
    tr = _pick(t, "USDJPY", day)
    d = daily("USDJPY")
    prev = d.loc[:pd.Timestamp(day) - pd.Timedelta(days=1)].iloc[-1]
    rng = prev.high - prev.low
    op = df.open.iloc[0]
    up, dn = op + 0.9 * rng, op - 0.9 * rng
    stop = up - 0.5 * rng
    c = Candles(df, 210, "USDJPY breakout: 6 Sep 2022 (a real backtest trade, 15-min candles, London time)",
                extra=(dn,))
    c.grid("{:.2f}")
    i5 = c.at(pd.Timestamp(f"{day} 05:00", tz=LDN))
    i12 = c.at(pd.Timestamp(f"{day} 12:00", tz=LDN))
    c.box(i5, i12, c.lo + (c.hi - c.lo) * 0.02, c.hi - (c.hi - c.lo) * 0.02, GREEN,
          fill=colors.HexColor("#eaf6ee"))
    c.note((c.X(i5) + c.X(i12)) / 2, c.y1 - 8, "entry window 05:00-12:00", GREEN, "middle", True)
    c.hline(op, 0, len(df) - 1, MUTED, (2, 2), 0.7, "today's open", lx=c.X(0) + 2)
    c.hline(up, 0, len(df) - 1, GREEN, (4, 2), 0.9, "buy level: open + 0.9 x yesterday's range",
            lx=c.X(0) + 2)
    c.hline(dn, 0, len(df) - 1, RED, (4, 2), 0.9, "sell level: open - 0.9 x yesterday's range", lx=c.X(0) + 2, above=False)
    ie, ix = c.at(tr.entry_time), c.at(tr.exit_time)
    c.hline(stop, ie, ix, RED, (3, 2), 0.8, "stop: half a range below", above=False, lx=c.X(ix) - 2, anchor="end")
    c.mark(ie, df.low.iloc[ie], True, GREEN, "crosses: BUY", anchor="start", dx=-4)
    c.mark(ix, df.high.iloc[ix], False, INK, f"21:00 close, +{tr.r_multiple:.1f}R", anchor="end", dx=4)
    c.candles()
    c.xlabels(lambda i, ts: ts.minute == 0 and ts.hour % 3 == 0, "%H:%M")
    return c.d


# ----------------------------------------------------------------------------- result charts
def _portfolio():
    sys.path.insert(0, ROOT)
    try:
        import yaml
        from run_portfolio import load_trades, replay
        cwd = os.getcwd()
        os.chdir(ROOT)
        from fxbot.profiles import load_config
        cfg = load_config("config.yaml")
        live, ml = dict(cfg["live"]), float(cfg["risk"]["max_leverage"])
        live_mk = {"EURUSD", "GBPUSD", "XAUUSD", "USDJPY", "SPX500"}
        out = []
        for src, a, b in [("hist", "2021", "2024"), ("hist", "2024", "2026"), ("mt5", "2026", "2027")]:
            tr = load_trades(cfg, src)
            tr = tr[tr.market.isin(live_mk) & (tr.entry_time >= a) & (tr.entry_time < b)].reset_index(drop=True)
            base = float(cfg["risk"]["risk_per_trade_pct"])
            spx = next((p.get("risk", {}).get("risk_per_trade_pct") for p in cfg["pairs"] if p["symbol"] == "SPX500"), None)
            w = {"SPX500": float(spx) / base} if spx else None              # SPX500 at its own (half) risk
            eq, taken, money = replay(tr, base, live, ml, weights=w, detail=True)
            out.append((a, b, tr, eq, money))
        os.chdir(cwd)
        return out
    except Exception as e:                           # missing data: leave the chart out
        print("portfolio charts skipped:", e)
        return None


_PF = None


def _pf():
    global _PF
    if _PF is None:
        _PF = _portfolio() or []
    return _PF


def months_chart():
    pf = _pf()
    if not pf:
        return None
    rets, dds, seps = [], [], []
    for a, b, tr, eq, money in pf:
        full = pd.concat([pd.Series([50_000.0], index=[eq.index[0] - pd.Timedelta(seconds=1)]), eq])
        m = full.resample("ME").last().ffill()
        r = (m / m.shift(1).fillna(50_000.0) - 1) * 100
        dd = (m / full.cummax().resample("ME").max() - 1) * 100
        seps.append((len(rets), f"{a}-{int(b) - 1}" if int(b) - int(a) > 1 else f"{a}"))
        rets += list(r.fillna(0).to_numpy())
        dds += list(dd.fillna(0).to_numpy())
    h = 250
    d = panel(h, "Every month in the backtest, 4% risk, all costs (each period starts again from 50,000)")
    x0, x1 = 30, W - 10
    n = len(rets)
    st = (x1 - x0) / n
    top_y0, top_y1 = 112, h - 34                     # monthly returns panel
    lo, hi = min(rets) - 2, max(rets) + 2
    Y = lambda v: top_y0 + (v - lo) / (hi - lo) * (top_y1 - top_y0)
    for v in range(-10, int(hi) + 1, 10):
        if lo <= v <= hi:
            d.add(Line(x0, Y(v), x1, Y(v), strokeColor=FAINT if v else RULE, strokeWidth=0.5))
            s(d, x0 - 4, Y(v) - 2.5, f"{v:+d}%" if v else "0", MUTED, 6.5, anchor="end")
    for i, v in enumerate(rets):
        col = GREEN if v >= 0 else RED
        d.add(Rect(x0 + i * st + st * 0.15, min(Y(0), Y(v)), st * 0.7, abs(Y(v) - Y(0)), fillColor=col, strokeColor=None))
    s(d, x0, top_y1 + 6, "monthly return", INK, 7.4, True)
    b_y0, b_y1 = 20, 92                              # drawdown panel
    dlo = min(dds) - 2
    YD = lambda v: b_y1 - (v / dlo) * (b_y1 - b_y0)
    for v in (-10, -20):
        if v > dlo:
            d.add(Line(x0, YD(v), x1, YD(v), strokeColor=FAINT, strokeWidth=0.5))
            s(d, x0 - 4, YD(v) - 2.5, f"{v}%", MUTED, 6.5, anchor="end")
    d.add(Line(x0, b_y1, x1, b_y1, strokeColor=RULE, strokeWidth=0.5))
    s(d, x0 - 4, b_y1 - 2.5, "0", MUTED, 6.5, anchor="end")
    pts = [x0, b_y1] + [c for i, v in enumerate(dds) for c in (x0 + (i + 0.5) * st, YD(v))] + [x0 + n * st, b_y1]
    d.add(Polygon(pts, fillColor=colors.HexColor("#f6d5d5"),
                  strokeColor=RED, strokeWidth=0.6))
    s(d, x0, b_y1 + 5, "how far below its best point the account was (drawdown)", INK, 7.4, True)
    for k, (i, lab) in enumerate(seps):
        if i:
            d.add(Line(x0 + i * st, 14, x0 + i * st, h - 30, strokeColor=MUTED, strokeWidth=0.6, strokeDashArray=[2, 2]))
        end = seps[k + 1][0] if k + 1 < len(seps) else n
        s(d, x0 + (i + end) / 2 * st, 6, lab, MUTED, 7, True, "middle")
    return d


def share_chart():
    pf = _pf()
    if not pf:
        return None
    mk = [("XAUUSD", "Gold", GOLD), ("USDJPY", "USDJPY", ACCENT), ("GBPUSD", "GBPUSD", PURPLE),
          ("EURUSD", "EURUSD", GREEN), ("SPX500", "S&P 500", MUTED)]
    h = 150
    d = panel(h, "Where the profit came from (share of the R won, per test period)")
    x0, x1 = 78, W - 14
    for k, (a, b, tr, eq, money) in enumerate(pf):
        taken = money != 0
        R = tr[taken].groupby("market").r_multiple.sum().clip(lower=0)
        tot = R.sum()
        y = h - 46 - k * 30
        s(d, x0 - 8, y + 5, f"{a}-{int(b) - 1}" if int(b) - int(a) > 1 else a, INK, 8, True, "end")
        x = x0
        for code, name, col in mk:
            w_ = (x1 - x0) * R.get(code, 0) / tot
            if w_ <= 0:
                continue
            d.add(Rect(x, y, w_, 17, fillColor=col, strokeColor=colors.white, strokeWidth=0.8))
            lab = f"{name} {R.get(code, 0) / tot * 100:.0f}%"
            if w_ > 62:
                s(d, x + 5, y + 5, lab, colors.white, 7.6, True)
            elif w_ > 22:
                s(d, x + w_ / 2, y + 5, f"{R.get(code, 0) / tot * 100:.0f}%", colors.white, 7.2, True, "middle")
            x += w_
    for j, (code, name, col) in enumerate(mk):
        lx = x0 + j * 90
        d.add(Rect(lx, 12, 9, 9, fillColor=col, strokeColor=None))
        s(d, lx + 13, 13.5, name, INK, 7.6)
    return d


def brake_chart():
    h = 150
    d = panel(h, "Risk brake: trades shrink as the account falls below its best point")
    x0, x1, y0, y1 = 44, W - 20, 24, h - 36
    X = lambda dd: x0 + dd / 45 * (x1 - x0)
    Y = lambda r: y0 + r / 6.8 * (y1 - y0)
    for r in (1.5, 3, 4.5, 6):
        d.add(Line(x0, Y(r), x1, Y(r), strokeColor=FAINT, strokeWidth=0.5))
        s(d, x0 - 5, Y(r) - 2.5, f"{r:g}%", MUTED, 6.8, anchor="end")
    steps = [(0, 6), (12, 3), (20, 1.5), (25, 0.75), (40, 0), (45, 0)]
    pts = []
    for k in range(len(steps) - 1):
        (a, r), (b, _) = steps[k], steps[k + 1]
        pts += [X(a), Y(r), X(b), Y(r)]
    d.add(PolyLine(pts, strokeColor=ACCENT, strokeWidth=2))
    for dd in (0, 12, 20, 25, 40):
        s(d, X(dd), y0 - 12, f"-{dd}%" if dd else "at the peak", MUTED, 6.8, anchor="middle")
        d.add(Line(X(dd), y0 - 3, X(dd), y0, strokeColor=MUTED, strokeWidth=0.5))
    s(d, X(1), Y(6) + 5, "full size: 6% risk per trade", ACCENT, 7.4, True)
    s(d, X(12.5), Y(3) + 5, "3%", ACCENT, 7.4, True)
    s(d, X(20.5), Y(1.5) + 5, "1.5%", ACCENT, 7.4, True)
    s(d, X(25.5), Y(0.75) + 5, "0.75%", ACCENT, 7.4, True)
    d.add(Rect(X(40), y0, X(45) - X(40), y1 - y0, fillColor=colors.HexColor("#f6d5d5"),
               strokeColor=None))
    s(d, (X(40) + X(45)) / 2, Y(3.2), "STOP:", RED, 7.4, True, "middle")
    s(d, (X(40) + X(45)) / 2, Y(3.2) - 10, "no new", RED, 7, anchor="middle")
    s(d, (X(40) + X(45)) / 2, Y(3.2) - 19, "trades", RED, 7, anchor="middle")
    s(d, x0, h - 26, "risk per trade", MUTED, 7)
    return d


def research_chart():
    rows = [("Smart-money / ICT setups", 440, 0), ("Stochastic oscillator", 197, 0),
            ("Box methods + FX edges", 82, 0), ("Smart exits", 54, 1), ("Weekend gap fade", 40, 1),
            ("Live rules on 45 other markets", 45, 2), ("Index opening-range breakout", 24, 0),
            ("USDJPY Darvas box", 18, 0), ("Indicator filters on live trades", 19, 0),
            ("Gold sized by volatility", 6, 2)]
    h = 38 + len(rows) * 19
    d = panel(h, "Ideas tested (grey) and how many passed (green). None of these went live.")
    x0, x1 = 150, W - 50
    mx = max(r[1] for r in rows)
    sc = lambda v: math.sqrt(v / mx) * (x1 - x0)    # square-root scale so small counts stay visible
    for k, (name, n, p) in enumerate(rows):
        y = h - 36 - k * 19
        s(d, x0 - 8, y + 3, name, INK, 7.8, anchor="end")
        d.add(Rect(x0, y, sc(n), 12, fillColor=RULE, strokeColor=None))
        if p:
            d.add(Rect(x0, y, max(sc(p), 2.5), 12, fillColor=GREEN, strokeColor=None))
        s(d, x0 + sc(n) + 5, y + 3, f"{p} of {n}", INK if p else MUTED, 7.6, bool(p))
    return d


CHARTS = {"breakout": breakout_chart, "sweep": sweep_chart, "pullback": pullback_chart, "gold": gold_chart,
          "usdjpy": usdjpy_chart, "months": months_chart, "share": share_chart, "brake": brake_chart,
          "research": research_chart}
