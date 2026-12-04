"""Chart history for the MT5 FxbotOverlay indicator: past days and past trades stay visible.

File: <MT5 common data>/Files/fxbot_hist_<SYMBOL>.txt  (same '|' format as fxbot/overlay.py, plus)
  SEG|<t1>|<p1>|<t2>|<p2>|<r,g,b>|<solid|dash|dot>|<width>|<tooltip>   (a line from t1 to t2)
  TEXT|<t>|<price>|<r,g,b>|<text>                                       (a label on the chart)
Times are server epochs.

What it draws, for the last `days` London days:
  - a line at the start of every trading day (00:00 London) with the date
  - what each strategy saw that day: the strategies are replayed over the past candles with
    their own code (no orders), and their chart levels (Asian range box, breakout / sweep
    levels, 50-day average, Donchian channel, USDJPY trigger levels, ...) are drawn for that
    day only, so the averages and channels show up as step lines across the days
  - every trade the bots took (from MetaTrader's own history): entry, original stop and
    target as red / green boxes from entry to exit, a line from entry to exit, and the result

Display only: nothing here can place, change or block an order. Every caller wraps it in
try/except.
"""
from datetime import timedelta

import numpy as np
import pandas as pd

from .data import utc_to_server_epoch
from .overlay import _rgb, file_symbol  # noqa: F401  (file_symbol re-exported)

LONDON = "Europe/London"
SNAP_MINUTES = (8 * 60, 10 * 60 + 30, 11 * 60, 12 * 60)   # also the day's last candle
RISK_BOX, REWARD_BOX = "90,25,25", "20,80,40"


class _HistBroker:
    """Replay broker: never in a trade, never sends orders."""

    def __init__(self, equity=50_000.0, spread=1.0):
        self._eq, self._sp = equity, spread
        self.trades = []

    def equity(self): return self._eq
    def position(self): return None
    def current_spread_pips(self): return self._sp
    def submit(self, order): return False
    def close_position(self, reason=""): pass
    def update_stop(self, new_stop_price, take_profit=None): pass


def london_day_start(day):
    """00:00 London on `day` (a date) as a UTC Timestamp."""
    return pd.Timestamp(day).tz_localize(LONDON).tz_convert("UTC")


def _describe(s, lmin):
    try:
        return s.describe(lmin)
    except TypeError:
        return s.describe()


def day_snapshots(strategies, bars, route, risk, days, slot_limit=1):
    """Replay `bars` through `strategies` (route = backtest.route_morning) and collect what each
    strategy shows on the chart during each of the last `days` London days.

    Returns {date: {"lines": {(label, price): (color, style)}, "boxes": [box dicts]}}."""
    broker = _HistBroker()
    local = bars.index.tz_convert(LONDON)
    ldays = local.tz_localize(None).values.astype("datetime64[D]")
    lmins = (local.hour * 60 + local.minute).to_numpy()
    keep = sorted(d for d in set(pd.to_datetime(ldays).date) if d.weekday() < 5)[-days:]   # no Sundays
    keep_set = set(keep)
    out = {d: {"lines": {}, "boxes": []} for d in keep}
    fired = None
    n = len(bars)
    for i, bar in enumerate(bars.itertuples()):
        day, lmin = ldays[i], int(lmins[i])
        if i == 0 or ldays[i - 1] != day:
            risk.new_day(broker.equity())
        fired = route(strategies, bar, day, lmin, broker, risk, fired, slot_limit)
        d = pd.Timestamp(day).date()
        if d not in keep_set:
            continue
        last_of_day = i == n - 1 or ldays[i + 1] != day
        due = [m for m in SNAP_MINUTES if lmin >= m and (i == 0 or ldays[i - 1] != day or lmins[i - 1] < m)]
        if not (due or last_of_day):
            continue
        snap = out[d]
        for s in strategies:
            if not hasattr(s, "describe"):
                continue
            try:
                desc = _describe(s, lmin)
            except Exception:
                continue
            for ln in desc.get("lines", []):
                p = ln.get("price")
                if p is None or not np.isfinite(p):
                    continue
                key = (ln.get("label", "").replace("|", "/"), round(float(p), 5))
                snap["lines"].setdefault(key, (ln.get("color"), ln.get("style", "solid")))
            for b in desc.get("boxes", []):
                if b not in snap["boxes"]:
                    snap["boxes"].append(b)
    return out


def day_rows(snaps, today=None):
    """Chart rows for past days: day-start lines, that day's levels as segments, boxes.
    Today's levels are left to the live overlay (fxbot_<SYMBOL>.txt)."""
    rows = []
    for d, snap in sorted(snaps.items()):
        t0 = london_day_start(d)
        t1 = london_day_start(d + timedelta(days=1))
        e0, e1 = utc_to_server_epoch(t0), utc_to_server_epoch(t1)
        rows.append(f"VLINE|{e0}|{_rgb('silver')}|dash|{pd.Timestamp(d).strftime('%a %d %b')}: new day (00:00 London)")
        if today is not None and d >= today:
            continue
        for (label, price), (color, style) in snap["lines"].items():
            rows.append(f"SEG|{e0}|{price:.5f}|{e1}|{price:.5f}|{_rgb(color)}|{style}|1|{label} {price:.5f}")
        for b in snap["boxes"]:
            rows.append(f"BOX|{utc_to_server_epoch(b['t1'])}|{b['p1']:.5f}|{utc_to_server_epoch(b['t2'])}|"
                        f"{b['p2']:.5f}|{_rgb(b.get('color'))}|{b.get('label', '').replace('|', '/')}")
    return rows


def closed_trades(mt5, symbol, magics, since_utc):
    """Bot trades on `symbol` from MT5 history: one dict per position (open or closed)."""
    to = pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=2)
    frm = since_utc - pd.Timedelta(days=2)
    deals = mt5.history_deals_get(frm.to_pydatetime().replace(tzinfo=None), to.to_pydatetime().replace(tzinfo=None))
    if not deals:
        return []
    pos = {}
    for d in deals:
        if d.symbol != symbol:
            continue
        if d.entry == 0 and d.magic not in magics:
            continue
        p = pos.setdefault(d.position_id, {"exits": []})
        if d.entry == 0:
            p.update(t_in=d.time, p_in=d.price, side=1 if d.type == 0 else -1, vol=d.volume,
                     tag=d.comment, magic=d.magic)
        elif d.entry in (1, 3):
            p["exits"].append((d.time, d.price, d.profit + d.commission + d.swap, d.comment))
    out = []
    for pid, p in pos.items():
        if "t_in" not in p:
            continue
        sl = tp = 0.0
        orders = mt5.history_orders_get(position=pid) or []
        for o in sorted(orders, key=lambda o: o.time_setup):
            if o.sl or o.tp:
                sl, tp = o.sl, o.tp
                break
        if not sl:                                         # still open: ask the position
            for q in mt5.positions_get(ticket=pid) or []:
                sl, tp = q.sl, q.tp
        p.update(id=pid, sl=sl, tp=tp)
        if p["exits"]:
            p["t_out"] = max(x[0] for x in p["exits"])
            vol = sum(1 for _ in p["exits"])
            p["p_out"] = sum(x[1] for x in p["exits"]) / vol
            p["pnl"] = sum(x[2] for x in p["exits"])
            p["why"] = p["exits"][-1][3]
        out.append(p)
    return sorted(out, key=lambda p: p["t_in"])


def trade_rows(trades, labels=None, now_server=None, digits=5):
    """Entry / stop / target boxes from entry to exit, an entry->exit line and the result."""
    rows = []
    labels = labels or {}
    for p in trades:
        t1 = int(p["t_in"])
        t2 = int(p.get("t_out") or now_server or t1 + 3600)
        side, e = p["side"], p["p_in"]
        name = labels.get(p.get("magic"), "")
        word = "BUY" if side == 1 else "SELL"
        if p["sl"]:
            rows.append(f"BOX|{t1}|{e:.{digits}f}|{t2}|{p['sl']:.{digits}f}|{RISK_BOX}|"
                        f"{word} stop {p['sl']:.{digits}f} ({name} {p['tag']})")
        if p["tp"]:
            rows.append(f"BOX|{t1}|{e:.{digits}f}|{t2}|{p['tp']:.{digits}f}|{REWARD_BOX}|"
                        f"{word} target {p['tp']:.{digits}f} ({name} {p['tag']})")
        rows.append(f"SEG|{t1}|{e:.{digits}f}|{t2}|{e:.{digits}f}|{_rgb('white')}|solid|1|"
                    f"{word} entry {e:.{digits}f}")
        txt = " ".join(x for x in (word, name, p.get("tag") or "", f"@ {e:.{digits}f}") if x)
        if "t_out" in p:
            r = ""
            if p["sl"] and abs(e - p["sl"]) > 0:
                r = f" {((p['p_out'] - e) * side) / abs(e - p['sl']):+.2f}R"
            col = _rgb("seagreen") if p["pnl"] >= 0 else _rgb("red")
            rows.append(f"SEG|{t1}|{e:.{digits}f}|{int(p['t_out'])}|{p['p_out']:.{digits}f}|{col}|dash|2|"
                        f"{word} {e:.{digits}f} -> {p['p_out']:.{digits}f}")
            rows.append(f"TEXT|{int(p['t_out'])}|{p['p_out']:.{digits}f}|{col}|"
                        f"{txt}{r}  {p['pnl']:+,.0f}  {p.get('why') or ''}".rstrip())
        else:
            rows.append(f"TEXT|{t1}|{e:.{digits}f}|{_rgb('white')}|{txt} (open)")
    return rows
