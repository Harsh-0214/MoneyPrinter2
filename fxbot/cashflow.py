"""Deposits and withdrawals: keep them out of the drawdown and daily-loss limits.

The safety limits compare equity with a reference level: the stored peak (risk brake, emergency
stop) or the day's starting equity (daily loss limit). Money moved in or out changes equity
without any trading, so on its own a withdrawal would look like a loss and a deposit like a gain.

Each deposit or withdrawal (an MT5 balance deal) rescales those reference levels by the same
factor as the account, so the drawdown % stays exactly what trading made it:
    peak 100k, equity 90k (10% down), withdraw 45k -> equity 45k, peak 50k: still 10% down
    peak 100k, equity 80k (20% down), deposit 80k  -> equity 160k, peak 200k: still 20% down
Sizing is untouched: trades already risk a % of the real equity, so they grow with deposits and
shrink with withdrawals.

Read the equity BEFORE the deals: any flow already in the equity is then also in the deal list.
(The other way round, a deposit landing in between would raise the peak twice.)
"""
import re
from datetime import datetime, timedelta

# MT5 deal types that move money without trading:
# DEAL_TYPE_BALANCE (deposit / withdrawal), DEAL_TYPE_CREDIT, DEAL_TYPE_BONUS
CASH_TYPES = (2, 3, 6)
# ...but FOREX.com also books each open trade's overnight financing and index dividend adjustment as
# a balance deal ('>Swap #14657974', '>Dividend #14657974', seen on the demo Dec 2026). Those are
# trading results and must keep counting: anything tied to a position or named like a trading charge.
TRADING_COMMENT = re.compile(r"#\d|swap|dividend|financ|rollover|interest|commission", re.I)


def is_cash_movement(deal):
    return int(deal.type) in CASH_TYPES and not TRADING_COMMENT.search(str(getattr(deal, "comment", "") or ""))


def cash_deals(mt5):
    """{ticket: amount} for every deposit/withdrawal on the account (+ in, - out).
    None if MT5 could not be asked (so callers never mistake an error for "no deposits")."""
    get = getattr(mt5, "history_deals_get", None)
    if get is None:
        return {}                               # test fakes / brokers without deal history
    try:
        deals = get(datetime(2000, 1, 1), datetime.now() + timedelta(days=2))
    except Exception:
        return None
    if deals is None:
        return None
    return {int(d.ticket): float(d.profit) for d in deals if is_cash_movement(d)}


def rescale(level, equity_now, flow):
    """`level` after `flow` (+ deposit / - withdrawal) moved, given the equity now (after it)."""
    before = equity_now - flow
    if not level or before <= 0 or equity_now <= 0:
        return level
    return level * equity_now / before


class CashWatcher:
    """Remembers the deposits/withdrawals it has seen. The first successful look only records
    what is already there (those are in the levels already); later looks return the new ones."""

    def __init__(self):
        self.seen = None

    def new(self, mt5):
        deals = cash_deals(mt5)
        if deals is None:
            return {}
        if self.seen is None:
            self.seen = set(deals)
            return {}
        fresh = {t: a for t, a in deals.items() if t not in self.seen}
        self.seen |= set(fresh)
        return fresh
