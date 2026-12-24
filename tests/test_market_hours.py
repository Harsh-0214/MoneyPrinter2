from datetime import datetime, timedelta, timezone

from fxbot import notify
from fxbot.market_hours import NY, MarketWatch, StallGuard, next_change, scheduled_open


def ny(day, h, m=0, month=12):
    return datetime(2026, month, day, h, m, tzinfo=NY).astimezone(timezone.utc)


def test_normal_week():
    for pair, sunday in (("EURUSD", 17), ("SPX500", 18)):
        assert not scheduled_open(pair, ny(20, sunday - 1, 59)) and scheduled_open(pair, ny(20, sunday))
        assert scheduled_open(pair, ny(18, 16, 59)) and not scheduled_open(pair, ny(18, 17))
        assert not scheduled_open(pair, ny(19, 12))
        assert next_change(pair, ny(19, 12)) == ny(20, sunday)
    assert scheduled_open("USDJPY", ny(22, 17, 30)) and not scheduled_open("XAUUSD", ny(22, 17, 30))
    assert next_change("XAUUSD", ny(22, 17, 30)) == ny(22, 18)
    assert next_change("EURUSD", ny(22, 9)) == ny(25, 17)
    assert scheduled_open("EURUSD", ny(15, 17, month=7)) and not scheduled_open("EURUSD", ny(17, 17, month=7))


def test_lines_over_a_holiday_close_and_reopen():
    w, close = MarketWatch("SPX500"), ny(24, 13, 15)
    assert w.line(ny(24, 13), ny(24, 13), force=True).startswith("MARKET OPEN: SPX500")
    assert w.line(ny(24, 13, 5), ny(24, 13, 5)) is None
    assert w.line(close, ny(24, 13, 25)) is None                    # quiet for 10 minutes: not closed yet
    said = w.line(close, ny(24, 13, 30))
    assert said.startswith("MARKET CLOSED: SPX500") and "holiday" in said
    assert w.line(close, ny(24, 13, 35)) is None
    assert w.line(close, ny(24, 14, 30)).startswith("Still on, waiting")
    assert "Normally reopens" in w.line(close, ny(24, 17, 30))
    w2 = MarketWatch("XAUUSD")
    w2.line(ny(21, 16, 59), ny(21, 17), force=True)
    assert not w2.open
    assert w2.line(ny(21, 18, 5), ny(21, 18, 5)).startswith("MARKET OPEN")


def test_no_price_time_falls_back_to_the_normal_week():
    assert MarketWatch("EURUSD").line(None, ny(22, 9)).startswith("MARKET OPEN")
    assert MarketWatch("EURUSD").line(None, ny(19, 9)).startswith("MARKET CLOSED")


def test_lines_stay_off_the_phone():
    w = MarketWatch("EURUSD")
    for quote, now in ((ny(18, 9), ny(18, 9)), (ny(18, 17), ny(18, 18)), (ny(18, 17), ny(18, 19)),
                       (ny(18, 17), ny(19, 12))):
        assert not notify.wanted(w.line(quote, now))


def test_stall_reconnects_once_per_frozen_price():
    g, q, t = StallGuard(), ny(24, 17), ny(24, 18, 30)
    assert g.should_reconnect(q, t)
    assert not g.should_reconnect(q, t + timedelta(minutes=5))      # reconnected, same last price: holiday
    assert g.should_reconnect(q, t + timedelta(hours=6))
    assert g.should_reconnect(q + timedelta(hours=1), t + timedelta(hours=6, minutes=5))   # new freeze
    assert StallGuard().should_reconnect(None, t)
    g.should_reconnect(None, t)
    assert g.should_reconnect(None, t + timedelta(minutes=5))       # price time unknown: as before
