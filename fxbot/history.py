"""One bot's trades out of MT5's deal history, looked up the right way.

Two traps, both hit live in Nov-Dec 2026 (all 14 closes on the demo were missed):
  * MT5 stamps deals in SERVER time (UTC+2/+3) and filters on that, so asking for deals "up to
    now" in UTC leaves out the last 2-3 hours: exactly the trade that just closed. Ask two days
    past now instead, and convert the times.
  * A trade closed by hand has magic 0 on its closing deal. The trade belongs to whoever OPENED
    it, so match closes by position id, not by magic.
"""
from datetime import datetime, timedelta, timezone


def own_positions(mt5, magics, symbol=None, days=400):
    """[[entry deal, exit deal, ...], ...] for every position these magic numbers opened.
    400 days: a gold trend trade can be open for months, and its entry must be in the window too."""
    now = datetime.now(timezone.utc)
    deals = mt5.history_deals_get(now - timedelta(days=days), now + timedelta(days=2)) or []
    deals = [d for d in deals if symbol is None or d.symbol == symbol]
    mine = {}
    for d in deals:
        if d.magic in magics and d.entry == mt5.DEAL_ENTRY_IN:
            mine.setdefault(d.position_id, [])
    for d in deals:
        if d.position_id in mine:
            mine[d.position_id].append(d)
    return list(mine.values())


def deals_pnl(deals):
    return sum(d.profit + d.commission + getattr(d, "swap", 0.0) for d in deals)
