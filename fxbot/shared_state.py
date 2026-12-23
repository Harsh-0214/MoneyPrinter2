"""Small state files shared by all market bots of one account.

file_lock(path)  one bot at a time. An OS lock, so it is released by itself if the bot crashes.
DayStart         the account's equity at the start of the London day, for the daily loss limit.
"""
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime

from . import account as _account, cashflow
from .news import _replace_retry


@contextmanager
def file_lock(path, wait_s=5.0):
    """Hold an exclusive lock on `path`. Yields True, or False if it stayed busy for wait_s
    (the caller decides what is safe then)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    f, held = open(path, "a+"), False
    deadline = time.monotonic() + wait_s
    try:
        while True:
            try:
                _os_lock(f)
                held = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.05)
        yield held
    finally:
        if held:
            try:
                _os_unlock(f)
            except OSError:
                pass
        f.close()


def _os_lock(f):
    if os.name == "nt":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _os_unlock(f):
    if os.name == "nt":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_UN)


class DayStart:
    """Equity at the start of the London day, on disk. Kept only in memory, every restart or
    reconnect took the equity of that moment as the day's start, so the daily loss limit began
    again from zero after each one."""

    STATE = _account.state_dir() / "day_start.json"

    @classmethod
    def _load(cls):
        try:
            st = json.loads(cls.STATE.read_text())
            st["equity"] = float(st["equity"])
            return st
        except FileNotFoundError:
            return None
        except (ValueError, KeyError, TypeError):          # garbage: start again
            return None

    @classmethod
    def get(cls, mt5, day):
        """Account equity at the start of `day` (YYYY-MM-DD, London), adjusted for deposits and
        withdrawals since. The first bot to ask on a new day records it. None if MT5 gave no account."""
        acct = mt5.account_info()                          # equity first, then the deals (cashflow.py)
        if acct is None:
            return None
        deals = cashflow.cash_deals(mt5)
        login, equity, day = getattr(acct, "login", None), float(acct.equity), str(day)
        with file_lock(cls.STATE.with_name(cls.STATE.name + ".lock")):
            st = cls._load()
            if st is not None and st.get("login") == login:
                if day < st["day"]:                        # catching up on yesterday's candles
                    return equity
                if day == st["day"]:
                    seen = st.get("cash_seen")
                    if deals is not None:
                        fresh = {t: a for t, a in deals.items() if seen is not None and t not in seen}
                        if fresh or seen is None:
                            st["equity"] = cashflow.rescale(st["equity"], equity, sum(fresh.values()))
                            st["cash_seen"] = sorted(set(seen or []) | set(deals))
                            cls._save(st)
                    return st["equity"]
            cls._save({"day": day, "login": login, "equity": equity, "at": datetime.now().isoformat(),
                       "cash_seen": None if deals is None else sorted(deals)})
            return equity

    @classmethod
    def _save(cls, st):
        tmp = cls.STATE.with_name(f"{cls.STATE.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(st))
        _replace_retry(tmp, cls.STATE)
