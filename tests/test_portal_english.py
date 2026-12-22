"""fxbot/portal_english.py: the bots' log lines in plain English (real Nov-Dec 2026 trade rows)."""
import pytest

from fxbot.portal_english import MAX_LEN, explain_entry, explain_exit, explain_setup, explain_sizing

# (strategy, pair, side, why_entry, setup, sizing, why_exit, pnl, r) - real rows from results/portal/trades.csv
REAL = [
    ("London", "GBPUSD", "SELL", "Price broke below the overnight range and stayed there.", "", "",
     "The target was hit", "125.99", "2.05"),
    ("London", "GBPUSD", "SELL", "Price broke below the overnight range and stayed there.",
     "[London] Breakout: daily trend DOWN (sells only); broke DOWN; at 10:30 will sell if price is still outside "
     "(Sweep has priority)", "risking ~500 CAD -> 1.05 lots. Stop 1.33569, target 1.3263.", "Closed by the bot",
     "683.36", "1.47"),
    ("Breakout", "USDJPY", "SELL", "Price broke down out of its recent volatility band (volatility breakout).",
     "[Breakout] Vol breakout: trend FLAT -> both ways; watching until 12:00 London; stop 27p, stop to breakeven "
     "at +1R, closes 21:00; up to 2 tries a day", "risking ~2,032 CAD -> 4.97 lots. Stop 159.215, no fixed target.",
     "The stop was hit", "-1289.79", "-1.0"),
    ("Breakout", "USDJPY", "BUY", "Price broke up out of its recent volatility band (volatility breakout).",
     "[Breakout] Vol breakout: trend filter off -> both ways; watching until 12:00 London; stop 26p, stop to "
     "breakeven at +1R, closes 21:00; up to 2 tries a day",
     "4.84 lots, loses ~1,204 CAD if the stop is hit (planned 1,981; cut down by the leverage/margin caps). "
     "Stop 159.62, no fixed target.", "The stop was hit", "-1216.95", "-1.0"),
    ("IBS", "SPX500", "BUY", "The index closed near the bottom of its day (IBS), which tends to bounce.",
     "[IBS] IBS: IBS 0.27 (buy below 0.2)", "", "The index bounced above the previous day's high, or 5 days passed",
     "148.57", "0.16"),
    ("Breakout", "USDJPY", "SELL", "Price broke down out of its recent volatility band (volatility breakout).",
     "[Breakout] Vol breakout: trend filter off -> both ways; window opens 05:00 London; stop 35p, stop to "
     "breakeven at +1R, closes 21:00; up to 2 tries a day",
     "4.50 lots, loses ~940 CAD if the stop is hit (planned 1,981; cut down by the leverage/margin caps). "
     "Stop 159.411, no fixed target.", "The session ended (16:00 London close-out)", "2429.74", "2.57"),
    ("London", "GBPUSD", "SELL", "Price broke below the overnight range and stayed there.",
     "[London] Breakout: daily trend DOWN (sells only); broke DOWN; at 10:30 will sell if price is still outside "
     "(Sweep has priority)", "3.10 lots, loses ~1,944 CAD if the stop is hit. Stop 1.2969, target 1.28373.",
     "The stop was hit", "-1962.76", "-1.0"),
    ("IBS", "SPX500", "BUY", "The index closed near the bottom of its day (IBS), which tends to bounce.",
     "[IBS] IBS: IBS 0.18 < 0.2: buy at 7295.3, stop 6778.72",
     "2.10 lots, loses ~1,439 CAD if the stop is hit. Stop 6742.16, no fixed target.", "", "330.67", "0.23"),
    ("Pullback", "GBPUSD", "SELL", "A sharp rally inside a downtrend (sell the rally).",
     "[Pullback] Pullback: trend DOWN; 2-day RSI 77; sell if the 2-day RSI closes above 90",
     "1.93 lots, loses ~2,913 CAD if the stop is hit. Stop 1.31456, no fixed target.", "Closed by the bot",
     "2035.2", "0.7"),
    ("IBS", "SPX500", "BUY", "The index closed near the bottom of its day (IBS), which tends to bounce.",
     "[IBS] IBS: IBS 0.01 < 0.2: buy at 6984.2, stop 6498.36",
     "2.10 lots, loses ~1,480 CAD if the stop is hit. Stop 6405.45, no fixed target.",
     "The index bounced above the previous day's high, or 5 days passed", "838.38", "0.57"),
    ("London", "GBPUSD", "SELL", "Price broke below the overnight range and stayed there.",
     "[London] Breakout: daily trend DOWN (sells only); broke DOWN; at 10:30 will sell if price is still outside "
     "(Sweep has priority)", "2.72 lots, loses ~2,919 CAD if the stop is hit. Stop 1.28436, target 1.26213.",
     "The session ended (16:00 London close-out)", "676.29", "0.23"),
]

# other STATUS formats the strategies log (fxbot/strategies/*.py)
STATUS = [
    ("London", "GBPUSD", "[London] Breakout: daily trend DOWN (sells only); range so far 36p", "measuring"),
    ("London", "GBPUSD", "[London] Breakout: daily trend DOWN (sells only); range so far 17p (needs 22-80p by 08:00)",
     "22-80 pips"),
    ("London", "EURUSD", "[London] Breakout: range 95p outside 22-80p -> no breakout today", "no breakout today"),
    ("London", "EURUSD", "[London] Breakout: daily trend UP (buys only); range 30p ok, no close outside it yet",
     "hasn't closed outside"),
    ("London", "EURUSD", "[London] Breakout: daily trend UP (buys only); broke DOWN but that's against the daily "
     "trend -> no trade", "against the daily trend"),
    ("London", "GBPUSD", "[London] Sweep: trend DOWN -> sells only; low swept -> waiting for close above 1.29303 "
     "(8 bars left)", "1.29303"),
    ("London", "GBPUSD", "[London] Sweep: trend DOWN -> sells only; low swept but GBP also swept (SMT) -> no trade",
     "EUR/USD swept its low too"),
    ("London", "EURUSD", "[London] Sweep: high ran > 15p (real move, no trade)", "more than 15 pips"),
    ("London", "EURUSD", "[London] Sweep: watching for a sweep of the Asian high/low", "8:00-10:30"),
    ("Trend", "XAUUSD", "[Trend 20d add-on] Trend: waiting - last daily close 3623.85; buy above 3853.68",
     "3,853.68"),
    ("Trend", "XAUUSD", "[Trend 55d] Trend: IN TRADE - best price 3900.50, stop trails 2x daily range (85.20) "
     "behind it", "locking in profit"),
    ("Trend", "XAUUSD", "[Trend] Trend: BUY signal today - entering", "new multi-week high"),
    ("IBS", "SPX500", "[IBS] IBS: holding (2 of 5 days), sell above 7010.5", "day 2 of at most 5"),
    ("IBS", "SPX500", "[IBS] IBS: IBS 0.15; below the 200-day average, no buys", "200-day average"),
    ("Pullback", "GBPUSD", "[Pullback] Pullback: trend UP; 2-day RSI 8; buy if the 2-day RSI closes below 10; "
     "ENTRY SIGNAL today", "signal fired"),
    ("Breakout", "USDJPY", "[Breakout] Vol breakout: skip day (Mondays are skipped) - watching only", "Mondays"),
]


def _ok(s):
    assert isinstance(s, str) and s
    assert len(s) <= MAX_LEN, (len(s), s)
    assert "->" not in s


@pytest.mark.parametrize("row", REAL)
def test_every_real_row_reads_as_english(row):
    strat, pair, side, why, setup, sizing, why_exit, pnl, r = row
    e = explain_entry(strat, pair, side, why)
    _ok(e)
    assert "bot" in e.lower()
    if setup:
        st = explain_setup(strat, pair, side, setup)
        _ok(st)
        assert "[" not in st
    if sizing:
        sz = explain_sizing(pair, sizing)
        _ok(sz)
        assert sz.startswith("Traded ")
    x = explain_exit(strat, why_exit, pnl, r)
    _ok(x)


def test_ibs_trade_example():
    st = explain_setup("IBS", "SPX500", "BUY", "[IBS] IBS: IBS 0.01 < 0.2: buy at 6984.2, stop 6498.36")
    assert "IBS 0.01" in st and "6,984.2" in st and "6,498.4" in st and "bounce" in st
    sz = explain_sizing("SPX500", "2.10 lots, loses ~1,480 CAD if the stop is hit. Stop 6405.45, no fixed target.")
    assert "2.10 lots" in sz and "$2.10 per index point" in sz and "1,480 CAD" in sz and "6,405." in sz
    x = explain_exit("IBS", "The index bounced above the previous day's high, or 5 days passed", "838.38", "0.57")
    assert "gain of 838 CAD" in x and "0.6×" in x


@pytest.mark.parametrize("strat,pair,text,expect", STATUS)
def test_status_formats(strat, pair, text, expect):
    out = explain_setup(strat, pair, "", text)
    _ok(out)
    assert expect in out, out


def test_exit_wording():
    assert "planned loss" in explain_exit("London", "The stop was hit", "-1962.76", "-1.0")
    assert "−1R" in explain_exit("London", "The stop was hit", "-1962.76", "-1.0")
    assert "profit target" in explain_exit("London", "The target was hit", "125.99", "2.05")
    assert "protect profit" in explain_exit("London", "The stop was hit", "300", "0.4")
    assert "breakeven" in explain_exit("Breakout", "The stop was hit", "-5", "-0.01")
    assert "never holds overnight" in explain_exit("Breakout", "The session ended (16:00 London close-out)", "1", "1")
    assert "5-day average" in explain_exit("Pullback", "Closed by the bot", "2035.2", "0.7")
    assert "by hand" in explain_exit("IBS", "Closed while hand-managed (the stop was hit)", "-100", "-0.1")
    assert explain_exit("IBS", "", "330.67", "0.23") == "Still open."


def test_sizing_caps_and_targets():
    sz = explain_sizing("USDJPY", "4.84 lots, loses ~1,204 CAD if the stop is hit (planned 1,981; cut down by the "
                                  "leverage/margin caps). Stop 159.62, no fixed target.")
    assert "planned to risk 1,981" in sz and "¥4,840 per pip" in sz
    sz = explain_sizing("GBPUSD", "risking ~500 CAD -> 1.05 lots. Stop 1.33569, target 1.3263.")
    assert "1.05 lots" in sz and "500 CAD" in sz and "1.32630" in sz and "1.33569" in sz
    sz = explain_sizing("XAUUSD", "3.40 lots, loses ~2,000 CAD if the stop is hit. Stop 3700.00, no fixed target.")
    assert "3.4 oz" in sz


@pytest.mark.parametrize("bad", [None, "", "   ", "garbage -> text [x]", "[Tag] something new -> happened", 42,
                                 "IBS: IBS nope", "Vol breakout: trend ??", "x" * 1000])
def test_never_raises_and_falls_back(bad):
    for out in (explain_setup("?", "?", "?", bad), explain_sizing("?", bad), explain_exit("?", bad, None, None),
                explain_entry("?", "?", "?", bad), explain_setup(None, None, None, bad)):
        assert isinstance(out, str)
        assert len(out) <= MAX_LEN
        assert "->" not in out
    assert explain_setup("?", "?", "?", "[Tag] something new -> happened") == "Something new then happened"
    assert explain_entry("?", "?", "?", "brand new reason") == "Brand new reason"


def test_bad_numbers_never_raise():
    assert explain_exit("London", "The stop was hit", "abc", "xyz")
    assert explain_exit("London", "The stop was hit", None, None)
    assert explain_sizing("SPX500", "nan lots, loses ~? CAD")
