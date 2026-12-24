"""The day's starting equity, kept on disk so a restart can't reset the daily loss limit.

It used to live only in memory and was set again at every (re)connect: an account 8% down that
reconnected got a fresh 9% to lose the same day (there were up to 29 reconnects a day in Nov 2026).
Now the first bot of the London day writes it and every bot, restarted or not, reads the same
number. Another login starts its own; deposits/withdrawals rescale it (fxbot/cashflow.py).
"""
from . import account as _account
from . import cashflow, safefile

STATE = _account.state_dir() / "day_start.json"      # per account (demo / live)


def _read():
    return safefile.read_json(STATE, lambda st: {**st, "equity": float(st["equity"])})


def _write(st):
    safefile.write_json(STATE, st)


def reference(mt5, day):
    """Equity at the start of London day `day` (its first look today if none is stored yet).
    None if MT5 has no account data."""
    acct = mt5.account_info()                        # equity first, then the deals
    if acct is None:
        return None
    equity, login = float(acct.equity), getattr(acct, "login", None)
    deals = cashflow.cash_deals(mt5)
    st = _read()
    if st is None or st.get("day") != str(day) or st.get("login") != login:
        st = {"day": str(day), "login": login, "equity": equity,
              "cash_seen": sorted(deals) if deals is not None else None}
        _write(st)
        return equity
    if deals is not None:
        if st.get("cash_seen") is None:              # MT5 gave no deal list when it was written
            st["cash_seen"] = sorted(deals)
            _write(st)
        else:
            fresh = {t: a for t, a in deals.items() if t not in set(st["cash_seen"])}
            if fresh:
                st["equity"] = cashflow.rescale(st["equity"], equity, sum(fresh.values()))
                st["cash_seen"] = sorted(set(st["cash_seen"]) | set(fresh))
                _write(st)
    return st["equity"]
