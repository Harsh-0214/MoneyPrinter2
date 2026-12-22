"""Plain-English explanations of the bots' terse log lines, for the Bot Portal.

Pure text functions (no MetaTrader, no files). They turn the lines the bots log, e.g.

    "IBS: IBS 0.01 < 0.2: buy at 6984.2, stop 6498.36"
    "2.10 lots, loses ~1,480 CAD if the stop is hit. Stop 6405.45, no fixed target."

into sentences a non-trader can follow, with the jargon (IBS, RSI, sweep, SMT, R, lots, ...)
explained in a short clause. Every function returns a string and never raises: a format it
doesn't know falls back to a lightly cleaned copy of the input.

The rule numbers quoted below (0.9 x yesterday's range, 200-day trend, ...) are the live
settings in config.yaml as of Dec 2026.
"""
import re

MAX_LEN = 350

MARKET = {
    "EURUSD": "the euro (EUR/USD)",
    "GBPUSD": "the pound (GBP/USD)",
    "XAUUSD": "gold",
    "USDJPY": "the dollar against the yen (USD/JPY)",
    "SPX500": "the S&P 500",
}
SHORT = {"EURUSD": "EUR/USD", "GBPUSD": "GBP/USD", "XAUUSD": "Gold", "USDJPY": "USD/JPY", "SPX500": "The S&P 500"}
DIGITS = {"EURUSD": 5, "GBPUSD": 5, "XAUUSD": 2, "USDJPY": 3, "SPX500": 1}
OTHER_FX = {"EURUSD": "GBP/USD", "GBPUSD": "EUR/USD"}


# ------------------------------------------------------------------ helpers
def _num(s):
    try:
        return float(str(s).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _px(pair, v):
    """A price, readable: thousands separators, the market's decimals (trailing zeros kept short)."""
    x = _num(v)
    if x is None:
        return str(v)
    d = DIGITS.get(pair, 5)
    if abs(x) >= 1000:
        d = min(d, 1) if pair != "XAUUSD" else 2
        return f"{x:,.{d}f}".rstrip("0").rstrip(".") if d else f"{x:,.0f}"
    return f"{x:.{d}f}"


def _money(v):
    x = _num(v)
    return f"{abs(x):,.0f}" if x is not None else str(v)


def _clean(text):
    s = str(text or "").strip()
    s = re.sub(r"^\[[^\]]+\]\s*", "", s)
    s = s.replace("->", "then").replace("→", "then")
    s = re.sub(r"\s+", " ", s)
    return _cap(s[:1].upper() + s[1:]) if s else ""


def _cap(s, n=MAX_LEN):
    s = re.sub(r"\s+", " ", str(s)).strip()
    if len(s) <= n:
        return s
    cut = s[:n]
    end = max(cut.rfind(". "), cut.rfind("; "))
    if end > n // 2:
        return cut[:end + 1].rstrip() if cut[end] == "." else cut[:end].rstrip() + "."
    return cut[: n - 1].rstrip() + "…"


def _safe(text_arg):
    """Wrap an explainer: never raise, never return empty for real input (fall back to the cleaned text)."""
    def deco(fn):
        def wrap(*a, **k):
            try:
                out = fn(*a, **k)
            except Exception:
                out = None
            if not out:
                raw = a[text_arg] if len(a) > text_arg else ""
                out = _clean(raw if isinstance(raw, str) else "")
            return _cap(out)
        wrap.__name__ = fn.__name__
        wrap.__doc__ = fn.__doc__
        return wrap
    return deco


def _mkt(pair):
    return MARKET.get(str(pair).upper().rstrip("."), str(pair or "the market"))


def _short(pair):
    return SHORT.get(str(pair).upper().rstrip("."), str(pair or "The market"))


# ------------------------------------------------------------------ setup (STATUS lines)
@_safe(3)
def explain_setup(strategy, pair, side, setup_text):
    """What the bot saw just before (or while) the trade: its STATUS line in plain words."""
    raw = str(setup_text or "").strip()
    if not raw:
        return ""
    tag = re.match(r"^\[([^\]]+)\]\s*", raw)
    body = raw[tag.end():] if tag else raw
    pair = str(pair or "").upper()
    for fn in (_setup_ibs, _setup_pullback, _setup_vol, _setup_breakout, _setup_sweep, _setup_trend):
        out = fn(pair, side, body)
        if out:
            return out
    return None


def _setup_ibs(pair, side, s):
    if not s.startswith("IBS"):
        return None
    what = ("IBS measures where the index closed inside its day's range: 0 = at the day's low, "
            "1 = at the high.")
    m = re.search(r"IBS ([\d.]+) < ([\d.]+): buy at ([\d.,]+), stop ([\d.,]+)", s)
    if m:
        return (f"{_short(pair)} closed right near the bottom of its day (IBS {m[1]}; 0 means the day's low, 1 the high). "
                f"The rule buys below {m[2]}, because indexes that close weak tend to bounce. So it bought near "
                f"{_px(pair, m[3])} with a safety stop at {_px(pair, m[4])} in case it kept falling.")
    m = re.search(r"IBS ([\d.]+) \(buy below ([\d.]+)\)", s)
    if m:
        return f"{_short(pair)} closed with IBS {m[1]}, above the {m[2]} needed to buy, so no trade. {what}"
    m = re.search(r"IBS ([\d.]+); below the (\d+)-day average", s)
    if m:
        return (f"IBS was {m[1]}, but the index is below its {m[2]}-day average (a downtrend), "
                f"so the rule doesn't buy. {what}")
    m = re.search(r"holding \((\d+) of (\d+) days\)(?:, sell above ([\d.,]+))?", s)
    if m:
        tail = f" or as soon as it closes above {_px(pair, m[3])} (the previous day's high)" if m[3] else ""
        return f"In a trade: day {m[1]} of at most {m[2]}. It sells at the 4 pm New York close after {m[2]} days{tail}."
    m = re.search(r"waiting for history \((\d+) of (\d+) days\)", s)
    if m:
        return f"Still collecting price history ({m[1]} of {m[2]} days) before it can trade."
    return None


def _setup_pullback(pair, side, s):
    if not s.startswith("Pullback"):
        return None
    m = re.search(r"warming up \((\d+)/(\d+)", s)
    if m:
        return f"Still collecting price history ({m[1]} of {m[2]} days) for its long-term trend."
    m = re.search(r"trend (UP|DOWN); 2-day RSI (\d+); (.*)", s)
    if not m:
        return None
    up = m[1] == "UP"
    rsi = m[2]
    rsi_word = "RSI (0-100) shows how stretched the last 2 days' move is"
    trend = (f"{_short(pair)} is in a long-term {'uptrend' if up else 'downtrend'} (price "
             f"{'above' if up else 'below'} its 200-day average).")
    want = m[3]
    w = re.search(r"(buy|sell) if the 2-day RSI closes (below|above) ([\d.]+)", want)
    sig = "; ENTRY SIGNAL" in want or "ENTRY SIGNAL" in want
    if w:
        act = (f"It {w[1]}s when the 2-day RSI closes {w[2]} {w[3]} ({rsi_word}): a sharp "
               f"{'dip' if w[1] == 'buy' else 'bounce'} against the trend. RSI is {rsi} now")
        act += ", so the signal fired." if sig else ", so it waits."
    elif "no shorts" in want:
        act = f"It only buys dips in uptrends, so it waits. 2-day RSI is {rsi}."
    else:
        act = f"2-day RSI is {rsi} ({rsi_word})."
    return f"{trend} {act}"


def _setup_vol(pair, side, s):
    if not s.startswith("Vol breakout") and not s.startswith("Breakout add-on"):
        return None
    if s.startswith("Breakout add-on"):
        m = re.search(r"adds at \+([\d.]+)R", s)
        r = m[1] if m else "0.5"
        return (f"Add-on: once the main breakout trade is {r}× its risk in profit, it adds a second position "
                f"with its stop at the breakout level. {_clean(s.split(':', 1)[1]) if ':' in s else ''}").strip()
    if "skip day" in s:
        return "Mondays are skipped by this strategy, so it only watches today."
    if "waiting for history" in s:
        return "Still collecting price history before it can trade."
    m = re.search(r"trend ([A-Za-z ]+?) -> ([^;]+); (.*?); stop (\d+)p, stop to breakeven at \+([\d.]+)R, closes (\d\d:\d\d)"
                  r"(?:; up to (\d+) tries a day)?", s)
    if not m:
        return None
    trend, sides, msg, stop, be, close, tries = m.groups()
    dirn = {"both ways": "can buy or sell", "buys only": "only buys", "sells only": "only sells"}.get(sides.strip(),
                                                                                                    sides.strip())
    filt = "with the trend filter off" if "off" in trend else f"with the trend {trend.strip().lower()}"
    msg = msg.replace("watching until", "watching for a breakout until").replace("window opens", "its window opens at")
    out = (f"It {dirn} ({filt}) when price moves more than 0.9× yesterday's whole range away from today's open, "
           f"a burst that often keeps going. Now: {msg.replace(' London', '')} London time. Stop {stop} pips away (a pip is the smallest "
           f"usual price step); at +{be}R (profit equal to the risk) the stop moves to the entry price, so it "
           f"can't lose. It closes by {close}")
    out += f", with up to {tries} tries a day." if tries else "."
    return out


def _setup_breakout(pair, side, s):
    if not s.startswith("Breakout"):
        return None
    body = s.split(":", 1)[1].strip() if ":" in s else s
    trend = ""
    m = re.match(r"daily trend (UP|DOWN) \((buys|sells) only\);\s*", body)
    if m:
        trend = (f"The daily trend is {m[1].lower()} ({_short(pair)} {'above' if m[1] == 'UP' else 'below'} its "
                 f"50-day average), so it only {m[2]}. ")
        body = body[m.end():]
    rng = "the overnight range (its high and low from midnight to 8 am London)"
    msgs = []
    m = re.match(r"range so far (\d+)p(?: \(needs (\d+)-(\d+)p by 08:00\))?", body)
    if m:
        need = f"; it needs {m[2]}-{m[3]} pips by 8 am to qualify" if m[2] else ", inside the allowed size"
        msgs.append(f"It is still measuring {rng}: {m[1]} pips so far{need}.")
    m = re.match(r"range (\d+)p outside (\d+)-(\d+)p", body)
    if m:
        msgs.append(f"{rng[0].upper() + rng[1:]} was {m[1]} pips, outside the {m[2]}-{m[3]} pips it trades, "
                    f"so no breakout today.")
    m = re.match(r"range (\d+)p ok, no close outside it yet", body)
    if m:
        msgs.append(f"{rng[0].upper() + rng[1:]} is {m[1]} pips (OK); price hasn't closed outside it yet.")
    m = re.match(r"broke (UP|DOWN); at 10:30 will (buy|sell) if price is still outside", body)
    if m:
        msgs.append(f"Price closed {'above' if m[1] == 'UP' else 'below'} {rng}. If it is still outside at "
                    f"10:30 London, the bot will {m[2]} (the Sweep rule gets first say until then).")
    m = re.match(r"broke (UP|DOWN) but that's against the daily trend", body)
    if m:
        msgs.append(f"Price broke {m[1].lower()} out of {rng}, but that's against the daily trend, so no trade.")
    if "entry window closed" in body:
        msgs.append("The entry window (until 11:00 London) has closed for today.")
    if "traded today" in body:
        msgs.append("It already traded today (one trade a day).")
    if "skip day" in body:
        msgs.append("Mondays are skipped by this strategy, so it only watches today.")
    if "waiting for Asian range" in body:
        msgs.append(f"Waiting for {rng} to form.")
    if not msgs:
        return None
    return trend + " ".join(msgs)


def _setup_sweep(pair, side, s):
    if not s.startswith("Sweep"):
        return None
    body = s.split(":", 1)[1].strip() if ":" in s else s
    parts = [p.strip() for p in body.split(";") if p.strip()]
    rng = "the overnight high/low (midnight to 8 am London)"
    out = []
    for p in parts:
        m = re.match(r"trend (UP|DOWN) -> (buys|sells) only", p)
        if m:
            out.append(f"Daily trend {m[1].lower()} (vs. its 50-day average), so it only {m[2]}.")
            continue
        m = re.match(r"(high|low) swept -> waiting for close (below|above) ([\d.,]+) \((\d+) bars left\)", p)
        if m:
            out.append(f"Price poked just past {rng.replace('high/low', m[1])} and came back (a 'sweep': a fake-out "
                       f"that traps traders). It now waits for a close {m[2]} {_px(pair, m[3])} to confirm the "
                       f"reversal ({m[4]} candles left).")
            continue
        m = re.match(r"(high|low) swept but (\w+) also swept \(SMT\)", p)
        if m:
            other = OTHER_FX.get(pair, m[2])
            out.append(f"The overnight {m[1]} was swept, but {other} swept its {m[1]} too. When both move together "
                       f"(no 'SMT' divergence) it's more likely a real move than a fake-out, so no trade.")
            continue
        m = re.match(r"(high|low) ran > (\d+)p", p)
        if m:
            out.append(f"Price ran more than {m[2]} pips past the overnight {m[1]}: a real move, not a fake-out, "
                       f"so no sweep trade.")
            continue
        m = re.match(r"(high|low) swept, (no swing point to break yet|BOS window expired)", p)
        if m:
            out.append(f"The overnight {m[1]} was swept, but " + ("no turning point to confirm it yet."
                                                                  if "no swing" in m[2]
                                                                  else "the reversal didn't confirm in time."))
            continue
        if "building Asian range" in p:
            out.append(f"Still building {rng}.")
        elif "watching for a sweep" in p:
            out.append(f"Watching for a fake-out past {rng} (8:00-10:30 London).")
        elif "entry window closed" in p:
            out.append("The entry window (until 11:00 London) has closed.")
        elif "traded today" in p:
            out.append("It already traded today (one trade a day).")
        elif "skip day" in p:
            out.append("Mondays are skipped, so it only watches today.")
        elif p == "idle":
            out.append("Nothing to do right now.")
        else:
            out.append(_clean(p).rstrip(".") + ".")
    return " ".join(out) or None


def _setup_trend(pair, side, s):
    if not s.startswith("Trend"):
        return None
    m = re.search(r"waiting - last daily close ([\d.,]+); buy above ([\d.,]+)(?:, sell below ([\d.,]+))?", s)
    if m:
        out = (f"{_short(pair)} last closed at {_px(pair, m[1])}. It buys only when a daily close beats its highest "
               f"price of recent weeks ({_px(pair, m[2])}), the start of a new uptrend.")
        if m[3]:
            out += f" It sells below {_px(pair, m[3])}."
        return out
    m = re.search(r"IN TRADE - best price ([\d.,]+), stop trails ([\d.]+)x daily range \(([\d.,]+)\)", s)
    if m:
        return (f"In a trade. Best price so far {_px(pair, m[1])}; the stop follows {m[2]}× the average daily range "
                f"({m[3]}) behind it, locking in profit as the trend grows.")
    m = re.search(r"(BUY|SELL) signal today", s)
    if m:
        return f"A daily close broke out to a new multi-week {'high' if m[1] == 'BUY' else 'low'}: entering a trend trade."
    m = re.search(r"warming up \((\d+)/(\d+)", s)
    if m:
        return f"Still collecting price history ({m[1]} of {m[2]} days)."
    return None


# ------------------------------------------------------------------ sizing
@_safe(1)
def explain_sizing(pair, sizing_text, currency="CAD"):
    """'2.10 lots, loses ~1,480 CAD if the stop is hit. Stop 6405.45, no fixed target.' in plain words."""
    s = str(sizing_text or "").strip()
    if not s:
        return ""
    pair = str(pair or "").upper()
    lots = _num((re.search(r"([\d.]+) lots", s) or [None, None])[1])
    risk = (re.search(r"loses ~([\d,.]+)", s) or re.search(r"risking ~([\d,.]+)", s))
    cur = (re.search(r"~[\d,.]+ ([A-Z]{3})", s) or [None, currency])[1]
    planned = re.search(r"planned ([\d,.]+)", s)
    stop = re.search(r"Stop ([\d.,]+?)(?:,|\.(?:\s|$))", s)
    target = re.search(r"target ([\d.,]+?)\.?$", s.strip())
    if lots is None or not risk:
        return None
    unit = {
        "EURUSD": f"about ${lots * 10:,.0f} per pip, the 0.0001 step",
        "GBPUSD": f"about ${lots * 10:,.0f} per pip, the 0.0001 step",
        "USDJPY": f"about ¥{lots * 1000:,.0f} per pip, the 0.01 step",
        "XAUUSD": f"{lots:g} oz, so ${lots:,.2f} per $1 move",
        "SPX500": f"about ${lots:,.2f} per index point",
    }.get(pair, "")
    out = f"Traded {lots:.2f} lots" + (f" ({unit})." if unit else ".")
    stop_txt = f" at {_px(pair, stop[1])}" if stop else ""
    out += f" If price had hit the stop{stop_txt}, it would have lost about {risk[1]} {cur}."
    if planned:
        out += (f" It planned to risk {planned[1]}, but the account's leverage/margin safety caps made the trade "
                f"smaller.")
    else:
        out += " The bot sizes every trade so a loss stays near its planned risk."
    if target:
        out += f" Profit target {_px(pair, target[1])}."
    elif "no fixed target" in s:
        out += " No fixed target: it exits by its own rule."
    return out


# ------------------------------------------------------------------ exit
@_safe(1)
def explain_exit(strategy, why_exit_text, pnl, r):
    """Why the trade closed, plus its result in words ('...for a gain of 838 CAD, about 0.6x what it risked')."""
    s = str(why_exit_text or "").strip()
    low = s.lower()
    strat = str(strategy or "").lower()
    p, rr = _num(pnl), _num(r)
    hand = "hand-managed" in low or "by hand" in low
    if not s:
        return "Still open."
    if hand:
        inner = re.search(r"\(([^)]*)\)", s)
        how = inner[1] if inner else "closed"
        why = f"You were managing this one by hand; it closed ({how.lower()})."
    elif "stop" in low and ("hit" in low or low.startswith("sl")):
        if p is not None and p > 0:
            why = "Price came back to the stop, which had been moved up to protect profit, so it closed in profit."
        elif rr is not None and abs(rr) < 0.15:
            why = "The stop had been moved to the entry price (breakeven) and was hit, so the trade closed about flat."
        else:
            why = "Price reached the safety stop, so the trade closed at its planned loss."
    elif "target" in low or low.startswith("tp"):
        why = "Price reached the profit target set at entry."
    elif "session ended" in low or "session_exit" in low:
        why = ("The trading session ended. This strategy is a same-day trade and never holds overnight, so it "
               "closed the position.")
    elif "previous day's high" in low or "ibs_exit" in low or "5 days" in low:
        why = ("It sold at the 4 pm New York close because the index either closed above the previous day's "
               "high (the bounce it was waiting for) or had been held the maximum 5 days.")
    elif "pullback" in low or "snapped back" in low:
        why = ("Price snapped back past its 5-day average, so the sharp move it bet against had played out.")
    elif "trend exit" in low or "trend_exit" in low:
        why = "The trend ended: a daily close fell below its recent low, so it sold."
    elif "maximum holding" in low or "time_exit" in low:
        why = "It reached the maximum number of days this strategy holds a trade."
    elif "stop-out" in low or "margin" in low:
        why = "The broker closed it because the account ran low on margin (a stop-out)."
    elif "closed by the bot" in low or low == "closed":
        if "pullback" in strat:
            why = ("The bot closed it by its own rule: price snapped back past its 5-day average (or 10 days "
                   "passed).")
        elif "london" in strat:
            why = "The bot closed it at the end of its trading session (it doesn't hold London trades overnight)."
        else:
            why = "The bot closed it by its own rules."
    else:
        why = _clean(s).rstrip(".") + "."
    return why + _result(p, rr)


def _result(p, rr):
    if p is None:
        return ""
    word = "gain" if p > 0 else "loss" if p < 0 else "result"
    out = f" Result: a {word} of {_money(p)} CAD" if p != 0 else " Result: about break-even"
    if rr is not None:
        a = abs(rr)
        if rr < 0 and abs(a - 1) < 0.06:
            out += ", exactly the risk it planned to take (−1R)"
        elif a >= 0.05:
            out += f", about {a:.1f}× what it risked ({'+' if rr > 0 else '−'}{a:.2f}R)"
        else:
            out += " (≈0R)"
    return out + "."


# ------------------------------------------------------------------ entry
@_safe(3)
def explain_entry(strategy, pair, side, why_entry_text):
    """The bot's one-line reason for entering, expanded into one or two friendly sentences."""
    s = str(why_entry_text or "").strip()
    low = s.lower()
    pair = str(pair or "").upper()
    side = str(side or "").upper()
    act = "sold" if side == "SELL" else "bought"
    mk = _mkt(pair)
    if "overnight range" in low and ("broke" in low):
        dirn = "fell below" if "below" in low else "rose above"
        return (f"{mk[0].upper() + mk[1:]} {dirn} the range it traded in overnight (midnight to 8 am London) and "
                f"stayed there, a sign that {'sellers' if act == 'sold' else 'buyers'} were taking control for the "
                f"day, so the bot {act}.")
    if "faked a move" in low:
        hi = "above the overnight high" if "above" in low else "below the overnight low"
        return (f"Price briefly pushed {hi}, then reversed (a 'sweep' that traps breakout traders). The bot "
                f"{act} in the direction of the reversal.")
    if "volatility band" in low or "vbo_" in low:
        dirn = "dropped" if ("down" in low or act == "sold") else "rose"
        return (f"{_short(pair)} {dirn} more than 0.9× yesterday's whole range away from today's opening price, a "
                f"sudden burst that often keeps going, so the bot {act}.")
    if "dip inside an uptrend" in low or "buy the dip" in low:
        return (f"{_short(pair)} is in a long-term uptrend (above its 200-day average) but just fell sharply "
                f"(2-day RSI, a 0-100 gauge of short moves, dropped below 10). The bot bought the dip, expecting "
                f"the uptrend to resume.")
    if "rally inside a downtrend" in low or "sell the rally" in low:
        return (f"{_short(pair)} is in a long-term downtrend (below its 200-day average) but just bounced hard "
                f"(2-day RSI, a 0-100 gauge of short moves, rose above 90). The bot sold the bounce, expecting "
                f"the downtrend to resume.")
    if "ibs" in low or "bottom of its day" in low:
        return (f"{_short(pair)} closed near the very bottom of its daily range (IBS below 0.2). Indexes that "
                f"close weak tend to bounce within a few days, so the bot bought at the 4 pm New York close.")
    if "breakout level" in low or "daily close above" in low or "daily close below" in low:
        if "add" in str(strategy or "").lower():
            return ("The main trend trade was already in profit, so the bot added a second position to the "
                    "winner, with its stop at the first trade's entry price.")
        return (f"{_short(pair)} closed above its highest price of recent weeks, which often starts a new "
                f"uptrend, so the bot {act} and will ride the trend with a trailing stop.")
    return None
