"""Is this market open right now? For the terminal lines (MARKET OPEN / MARKET CLOSED).

The normal week comes from FOREX.com's own candles (Dec 2026, New York time):
    currencies      Sunday 17:00 to Friday 17:00
    gold, S&P 500   Sunday 18:00 to Friday 17:00, with a break every day 17:00-18:00
Holidays and early closes are not in that week, so the age of the last real price decides too:
no new price for 15 minutes = closed. Information only: nothing here blocks or places a trade.
"""
from datetime import datetime, timedelta, timezone
import zoneinfo

NY = zoneinfo.ZoneInfo("America/New_York")
CURRENCIES = ("EURUSD", "GBPUSD", "USDJPY")
STALE = timedelta(minutes=15)
REMIND = timedelta(minutes=59)


def scheduled_open(pair, now):
    """Open at this moment in a normal week (no holidays)."""
    t = now.astimezone(NY)
    wd, h = t.weekday(), t.hour                     # Monday = 0
    start = 17 if pair in CURRENCIES else 18
    if wd == 5 or (wd == 4 and h >= 17) or (wd == 6 and h < start):
        return False
    return pair in CURRENCIES or h != 17


def next_change(pair, now):
    """The next normal opening (if closed) or closing (if open) time."""
    state = scheduled_open(pair, now)
    t = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    for _ in range(24 * 8):                         # every change falls on a full hour
        t += timedelta(hours=1)
        if scheduled_open(pair, t) != state:
            return t
    return None


def last_quote(mt5, symbol):
    """UTC time of the newest price MT5 has, or None if it can't say."""
    try:
        tick = mt5.symbol_info_tick(symbol)
        if tick is None or not tick.time:
            return None
        from .data import server_ts_to_utc
        return server_ts_to_utc([tick.time])[0].to_pydatetime()
    except Exception:
        return None


def clock(t, now):
    """'17:00' today, 'Sun 17:00' this week, on this computer's clock (like the terminal's times)."""
    a, b = t.astimezone(), now.astimezone()
    return a.strftime("%H:%M" if a.date() == b.date() else "%a %H:%M")


class MarketWatch:
    """line() gives the text to print when the market opens or closes, and about once an hour
    while it stays closed; None when there is nothing new to say."""

    def __init__(self, pair):
        self.pair, self.open, self.said_at = pair, None, None

    def line(self, quote, now, force=False):
        sched = scheduled_open(self.pair, now)
        is_open = sched and (quote is None or now - quote < STALE)
        changed = is_open != self.open
        if not (force or changed or (not is_open and now - self.said_at >= REMIND)):
            return None
        first, self.open, self.said_at = changed or force, is_open, now
        change = next_change(self.pair, now)
        if is_open:
            return (f"MARKET OPEN: {self.pair} is trading. The bot is live and checks it every 5 minutes. "
                    f"Normal close: {clock(change, now)}.")
        since = f" Last price at {clock(quote, now)}." if quote else ""
        if sched:
            when = "It should be open now, so this looks like a holiday or a broker break; the bot starts " \
                   "again by itself when prices return."
        else:
            when = f"Normally reopens {clock(change, now)} (later on holidays)."
        head = (f"MARKET CLOSED: {self.pair}.{since} The bot is on and waiting, no new trades." if first
                else f"Still on, waiting: {self.pair} is closed.{since}")
        return f"{head} {when}"


class StallGuard:
    """No new candles while the market should be open: reconnect once. If the last price is still the
    same after that, it is a holiday and not a frozen MetaTrader, so try again only every 6 hours."""
    AGAIN = timedelta(hours=6)

    def __init__(self):
        self.quote, self.at = None, None

    def should_reconnect(self, quote, now):
        if self.at is not None and quote is not None and quote == self.quote and now - self.at < self.AGAIN:
            return False
        self.quote, self.at = quote, now
        return True
