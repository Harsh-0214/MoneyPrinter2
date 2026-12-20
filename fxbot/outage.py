"""Broker outages: one calm phone message for all market bots instead of a flood of errors.

When MetaTrader can't reach the broker (server down, login refused, MT5 closed), every
market bot used to log an ERROR plus "Something went wrong" once a minute, exit after 5
tries and be restarted by run_forever.bat, each restart sending more lines. Now:

  * diagnose(mt5) tells a connection problem apart from a real bug.
  * During an outage each bot waits and retries every minute, quietly (log file only),
    and never gives up, so there are no restarts.
  * All bots share data/state/broker_outage.json. Once the outage has lasted
    NOTICE_AFTER_S, exactly one bot sends "broker outage" to Telegram; a reminder follows
    every REMIND_EVERY_S while it lasts; exactly one bot sends "back" when it ends.
    A blip shorter than NOTICE_AFTER_S sends nothing at all.
"""
import json
import os
import time
from pathlib import Path

from . import account as _account

STATE = _account.state_dir() / "broker_outage.json"   # per account (demo / live)
NOTICE_AFTER_S = 120          # ignore blips: only tell the phone once it's been down 2 minutes
REMIND_EVERY_S = 2 * 3600     # while it lasts, a reminder every 2 hours


def connected(mt5):
    """False when MetaTrader says it has lost the broker connection."""
    try:
        ti = mt5.terminal_info()
    except Exception:
        return False
    return ti is not None and bool(getattr(ti, "connected", True))


def diagnose(mt5):
    """A plain reason if the broker connection is down, else None (= some other problem)."""
    try:
        if not _account.initialize(mt5):
            err = mt5.last_error()
            msg = err[1] if isinstance(err, tuple) and len(err) > 1 else str(err)
            return f"MetaTrader can't log in to the broker ({msg})"
        ti = mt5.terminal_info()
        if ti is None:
            return "MetaTrader is not responding"
        if not getattr(ti, "connected", True):
            return "MetaTrader has no connection to the broker"
        if mt5.account_info() is None:
            return "the broker isn't sending account data"
    except Exception as e:
        return f"MetaTrader error ({str(e)[:100]})"
    return None


def _locked(fn):
    """Run fn() while holding a lock shared by all bot processes."""
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE.with_suffix(".lock"), "a+") as f:
        locked = False
        for _ in range(50):
            try:
                if os.name == "nt":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError:
                time.sleep(0.1)
        try:
            return fn()
        finally:
            if locked:
                try:
                    if os.name == "nt":
                        import msvcrt
                        f.seek(0)
                        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(f, fcntl.LOCK_UN)
                except OSError:
                    pass


def _read():
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return None


def _write(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    os.replace(tmp, STATE)


def _dur(seconds):
    m = int(seconds // 60)
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"


def report_down(reason, now=None):
    """A bot found the broker down. Returns the Telegram text this bot should send, or None."""
    now = time.time() if now is None else now

    def go():
        st = _read()
        if st is None:
            _write({"since": now, "reason": reason, "notified": None})
            return None
        since = float(st.get("since", now))
        if st.get("notified") is None:
            if now - since < NOTICE_AFTER_S:
                return None
            st["notified"] = now
            _write(st)
            return ("BROKER OUTAGE: " + st.get("reason", reason) + ".\n"
                    "All market bots are paused and retry every minute, by themselves. "
                    "Open trades stay at the broker with their stops, but the bots can't move "
                    "stops or close trades until the connection is back.\n"
                    "You'll get one message when it's back (and a reminder every "
                    f"{REMIND_EVERY_S // 3600} h while it lasts). If the broker's fine but "
                    "MetaTrader is stuck: /restartmt5")
        if now - float(st["notified"]) >= REMIND_EVERY_S:
            st["notified"] = now
            _write(st)
            return f"Broker outage still going: {_dur(now - since)} so far ({reason})."
        return None

    return _locked(go)


def report_up(now=None):
    """A bot is connected again. Returns the Telegram text to send (once for all bots), or None."""
    now = time.time() if now is None else now

    def go():
        st = _read()
        if st is None:
            return None
        try:
            STATE.unlink()
        except FileNotFoundError:
            pass
        if st.get("notified") is None:       # a blip nobody was told about
            return None
        return (f"Broker connection is back after {_dur(now - float(st.get('since', now)))}. "
                "The bots are trading again.")

    return _locked(go)
