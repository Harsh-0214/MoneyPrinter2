"""MT5Broker — live/demo MetaTrader 5 implementation of the Broker interface.

cfg["live"] fields required:
    symbol      : str  — broker symbol name, e.g. "EURUSD" or "EURUSD.a"
    server_tz   : str  — broker server timezone, e.g. "Europe/Helsinki"
    magic       : int  — unique magic number so the bot only manages its own orders
"""
import math
import os
from datetime import datetime, timedelta
from typing import List, Optional

import pandas as pd
from dotenv import load_dotenv

try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None

from .base import LOT, Broker, Order, Position, Trade
from ..data import server_ts_to_utc

PIP = 0.0001  # EUR/USD



from .. import account as _account

HISTORY_DAYS = 400          # how far back `trades` looks: far enough for the entry of any multi-day trade

MANUAL_FILE = str(_account.state_dir() / "manual_tickets.json")   # per account (demo / live)


def manual_tickets(path=None):
    """Tickets the user manages by hand: the bots ignore them completely (no stop moves, no exits,
    no catch-up close). A JSON list of ticket numbers; missing/unreadable file = none.
    Dec 14 2026: the user took over SPX500 ticket 14657974."""
    import json
    try:
        with open(path or MANUAL_FILE) as f:
            return {int(t) for t in json.load(f)}
    except Exception:
        return set()


def _units(x):
    """Lots x contract size -> units: whole for FX / gold (13000.000000002 -> 13000), fractional for
    0.1 lots of a $1-a-point index (2.9 stays 2.9)."""
    r = round(x)
    return int(r) if abs(x - r) < 1e-6 else round(x, 6)


def _why(result):
    """order_send's answer in words (it returns None when the terminal didn't take the request)."""
    return "no answer from MetaTrader" if result is None else f"retcode={result.retcode} '{result.comment}'"


class MT5Broker(Broker):
    def __init__(self, cfg: dict, logger, allow_live: bool = False):
        if mt5 is None:
            raise ImportError(
                "MetaTrader5 package is not installed or this is not Windows."
            )

        load_dotenv()

        live = cfg["live"]
        self._symbol = live["symbol"]
        self._magic = int(live["magic"])
        # Instrument: pip size (FX 0.0001, gold 0.1). Contract size comes from MT5
        # (EURUSD 100,000 units per lot, FOREX.com XAUUSD 1 oz per lot).
        self._pip = float(cfg.get("instrument", {}).get("pip", PIP))
        self._commission_per_lot = float(
            cfg["costs"].get("commission_per_lot_per_side", 0.0)
        )
        self._logger = logger

        self._close_due = None          # (ticket, reason) of a close the broker refused: see retry_close

        path = os.environ.get("MT5_TERMINAL_PATH")
        env_login, want = os.environ.get("MT5_LOGIN"), _account.settings().get("login")
        if env_login and _account.current() and str(want) != env_login.strip():
            # .env holds ONE login. Using it for another account's bots would log that account's
            # terminal into the wrong account (e.g. the live terminal into the demo).
            logger.info("MT5_LOGIN in .env is not the %s account's login - ignored", _account.label())
            env_login = None
        if env_login:
            init_kwargs: dict = dict(login=int(env_login),
                                     password=os.environ["MT5_PASSWORD"],
                                     server=os.environ["MT5_SERVER"])
        else:
            # No credentials in .env: attach to the terminal's logged-in account
            logger.info("No MT5 login to use from .env - attaching to the running terminal's account")
            init_kwargs = {}
        if path:
            init_kwargs["path"] = path

        if not mt5.initialize(**init_kwargs):
            raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")

        account = mt5.account_info()
        if account is None:
            mt5.shutdown()
            raise RuntimeError("Could not retrieve account info after connecting.")

        if account.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO and not allow_live:
            mt5.shutdown()
            raise RuntimeError(
                "Safety: not a demo account. Pass allow_live=True to override."
            )

        wrong = _account.check_login(account)      # again after connecting: the login may have changed
        if wrong:
            raise RuntimeError(f"WRONG ACCOUNT: {wrong}")

        mode = "DEMO" if account.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO else "LIVE"
        logger.info(
            "Connected to MT5 | account=%d | %s | server=%s | equity=%.2f",
            account.login,
            mode,
            account.server,
            account.equity,
        )

    # ------------------------------------------------------------------
    # Broker interface
    # ------------------------------------------------------------------

    def equity(self) -> float:
        return mt5.account_info().equity

    def position(self) -> Optional[Position]:
        for p in self._my_positions():
            side = 1 if p.type == mt5.ORDER_TYPE_BUY else -1
            return Position(
                side=side,
                units=_units(p.volume * self._contract()),
                entry_price=p.price_open,
                # MT5 position times are server time encoded as epoch -> real UTC
                entry_time=server_ts_to_utc([p.time])[0],
                stop_loss=p.sl,
                take_profit=p.tp if p.tp != 0.0 else None,
                risk_per_unit=abs(p.price_open - p.sl),
                entry_commission=self._commission_per_lot * p.volume,
                tag=p.comment,
            )
        return None

    def submit(self, order: Order) -> bool:
        info = mt5.symbol_info(self._symbol)
        if info is None:
            self._logger.error("submit: symbol %s not found", self._symbol)
            return False

        lots = self._to_lots(order.units, info)
        if lots <= 0:
            self._logger.error("submit: %s units is under the broker's minimum size, order not sent", order.units)
            return False

        tick = mt5.symbol_info_tick(self._symbol)
        if tick is None:
            self._logger.error("submit: no price from MT5 for %s, order not sent", self._symbol)
            return False
        price = tick.ask if order.side == 1 else tick.bid
        order_type = mt5.ORDER_TYPE_BUY if order.side == 1 else mt5.ORDER_TYPE_SELL

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self._symbol,
            "volume": lots,
            "type": order_type,
            "price": price,
            "sl": round(order.stop_loss, info.digits),
            "tp": round(order.take_profit, info.digits) if order.take_profit else 0.0,
            "deviation": 20,
            "magic": self._magic,
            "comment": order.tag,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_mode(info),
        }

        self._logger.info(
            "ORDER %s %.2f lots @ ~%.5f  SL=%.5f  TP=%.5f  spread=%.1f pips",
            "BUY" if order.side == 1 else "SELL",
            lots,
            price,
            order.stop_loss,
            order.take_profit or 0.0,
            self.current_spread_pips(),
        )

        result = mt5.order_send(request)
        # DONE_PARTIAL: filled in part, so there IS a position now
        if result is None or result.retcode not in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_DONE_PARTIAL):
            self._logger.error("order_send failed: %s | last_error=%s", _why(result), mt5.last_error())
            return False

        self._logger.info(
            "Order filled: ticket=%d fill_price=%.5f requested=%.5f",
            result.order,
            result.price,
            price,
        )
        return True

    def close_position(self, reason: str = "manual") -> None:
        """Close the open trade. Several strategies decide on an exit only once a day, so a close
        the broker refuses is remembered and tried again every poll (retry_close)."""
        pos = self.position()
        ticket = self._my_ticket() if pos is not None else None
        if ticket is None:
            self._close_due = None
            return
        retrying = self._close_due is not None and self._close_due[0] == ticket
        self._close_due = (ticket, reason)
        # one error (it goes to the phone), then warnings while it keeps trying
        complain = self._logger.warning if retrying else self._logger.error

        info = mt5.symbol_info(self._symbol)
        if info is None:
            complain("close_position: symbol %s not found, will retry", self._symbol)
            return
        close_type = mt5.ORDER_TYPE_SELL if pos.side == 1 else mt5.ORDER_TYPE_BUY
        tick = mt5.symbol_info_tick(self._symbol)
        if tick is None:
            complain("close_position: no price from MT5 for %s, will retry", self._symbol)
            return
        price = tick.bid if pos.side == 1 else tick.ask
        lots = self._to_lots(pos.units, info)

        # "position": ticket is REQUIRED on hedging accounts (FOREX.com demo is
        # one) - without it the opposite deal opens a new hedge position.
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self._symbol,
            "position": ticket,
            "volume": lots,
            "type": close_type,
            "price": price,
            "deviation": 20,
            "magic": self._magic,
            "comment": reason,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_mode(info),
        }

        self._logger.info("Closing position: reason=%s price=%.5f", reason, price)
        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            complain("close_position failed: %s | last_error=%s - will retry every poll",
                     _why(result), mt5.last_error())
        else:
            self._close_due = None
            self._logger.info(
                "Position closed: ticket=%d fill_price=%.5f", result.order, result.price
            )

    def retry_close(self) -> None:
        """Called every poll: finish a close the broker refused earlier, if that trade is still open."""
        if self._close_due is None:
            return
        ticket, reason = self._close_due
        if self._my_ticket() != ticket:            # closed meanwhile (stop, by hand) or now hands-off
            self._close_due = None
            return
        self.close_position(reason)

    def update_stop(self, new_stop_price: float, take_profit=None) -> None:
        pos = self.position()
        if pos is None:
            return
        ticket = self._my_ticket()
        if ticket is None:
            return
        info = mt5.symbol_info(self._symbol)
        new_tp = pos.take_profit if take_profit is None else take_profit
        if info is not None:
            new_stop_price = round(new_stop_price, info.digits)
            new_tp = round(new_tp, info.digits) if new_tp else new_tp
            if abs(new_stop_price - pos.stop_loss) < info.point / 2 and                abs((new_tp or 0.0) - (pos.take_profit or 0.0)) < info.point / 2:
                return                                   # unchanged after rounding
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": self._symbol,
            "sl": new_stop_price,
            "tp": new_tp or 0.0,
            "position": ticket,
        }
        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            self._logger.error("update_stop failed: %s", _why(result))
        else:
            self._logger.info("Stop moved to %.5f%s", new_stop_price,
                              f", target moved to {new_tp:.5f}" if take_profit is not None else "")

    def quote_to_account(self) -> float:
        """Account-currency value of a 1.0 price move per 1 unit traded.

        For a CAD account trading EURUSD or gold this is ~USDCAD (~1.42). Uses
        MT5's own profit calculator (tick_value is wrong for FOREX.com gold).
        """
        info = mt5.symbol_info(self._symbol)
        tick = mt5.symbol_info_tick(self._symbol)
        if info is None or tick is None or not info.trade_contract_size:
            return 1.0
        p = mt5.order_calc_profit(mt5.ORDER_TYPE_BUY, self._symbol, 1.0, tick.ask, tick.ask + 1.0)
        if p is None or p <= 0:
            if not info.trade_tick_size:
                return 1.0
            p = info.trade_tick_value / info.trade_tick_size
        return p / info.trade_contract_size

    def current_spread_pips(self) -> float:
        """Live spread; the last known one if MT5 has no tick right now (it can return None
        for a moment around reconnects)."""
        tick = mt5.symbol_info_tick(self._symbol)
        if tick is None or not tick.ask or not tick.bid:
            return getattr(self, "_last_spread", 0.0)
        self._last_spread = (tick.ask - tick.bid) / self._pip
        return self._last_spread

    def _contract(self) -> float:
        info = mt5.symbol_info(self._symbol)
        return float(info.trade_contract_size) if info and info.trade_contract_size else float(LOT)

    # ------------------------------------------------------------------
    # Additional methods
    # ------------------------------------------------------------------

    @property
    def trades(self) -> List[Trade]:
        """This bot's closed trades from MT5 deal history (last HISTORY_DAYS), oldest exit first.

        MT5 stamps deals in SERVER time (UTC+2/+3), so a search ending "now" in UTC misses every
        trade closed in the last 2-3 hours; and one starting today misses the entry of a trade
        opened on an earlier day. Hence the wide window."""
        now = datetime.now()
        deals = mt5.history_deals_get(now - timedelta(days=HISTORY_DAYS), now + timedelta(days=2))
        if not deals:
            return []

        # A trade is ours if we OPENED it; a close by hand in MT5 carries magic 0
        mine = {d.position_id for d in deals if d.magic == self._magic and d.entry == mt5.DEAL_ENTRY_IN
                and d.symbol == self._symbol}
        by_pos: dict = {}
        for d in deals:
            if d.position_id in mine:
                by_pos.setdefault(d.position_id, []).append(d)

        result = []
        for _, ds in by_pos.items():
            entry = next((d for d in ds if d.entry == mt5.DEAL_ENTRY_IN), None)
            exits = [d for d in ds if d.entry == mt5.DEAL_ENTRY_OUT]
            if entry is None or not exits:
                continue

            exit_deal = exits[-1]
            side = 1 if entry.type == mt5.DEAL_TYPE_BUY else -1
            units = _units(entry.volume * self._contract())
            total_commission = sum(d.commission for d in ds)
            swap = sum(d.swap for d in ds)
            total_pnl = sum(d.profit for d in ds) + total_commission + swap

            # r_multiple: MT5 deals don't store the original SL price, so we
            # approximate using the actual risk taken (entry -> exit distance).
            # This won't match the sim's r_multiple exactly, but is good enough
            # for logging. The kill switch uses live equity, not this value.
            dist = abs(exit_deal.price - entry.price) * units
            r_mult = (total_pnl / dist) if dist > 0 else 0.0

            result.append(
                Trade(
                    side=side,
                    units=units,
                    entry_time=server_ts_to_utc([entry.time])[0],
                    entry_price=entry.price,
                    exit_time=server_ts_to_utc([exit_deal.time])[0],
                    exit_price=exit_deal.price,
                    pnl=total_pnl,
                    commission=total_commission,
                    r_multiple=r_mult,
                    exit_reason=exit_deal.comment or "unknown",
                    tag=entry.comment or "",
                    swap=swap,
                )
            )

        return sorted(result, key=lambda t: t.exit_time)

    def entry_times(self, since_utc) -> list:
        """When this bot opened its trades since `since_utc` (UTC, oldest first), open or closed."""
        now = datetime.now()
        frm = since_utc.replace(tzinfo=None) - timedelta(days=2)
        deals = mt5.history_deals_get(frm, now + timedelta(days=2)) or []
        first = {}
        for d in deals:
            if d.magic == self._magic and d.symbol == self._symbol and d.entry == mt5.DEAL_ENTRY_IN:
                first[d.position_id] = min(d.time, first.get(d.position_id, d.time))
        times = [server_ts_to_utc([t])[0] for t in sorted(first.values())]
        return [t for t in times if t >= pd.Timestamp(since_utc)]

    def shutdown(self) -> None:
        mt5.shutdown()
        self._logger.info("MT5 connection closed.")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _my_positions(self):
        """This bot's open positions on this symbol, oldest first."""
        hands_off = manual_tickets()
        ps = [p for p in (mt5.positions_get(symbol=self._symbol) or [])
              if p.magic == self._magic and p.ticket not in hands_off]
        return sorted(ps, key=lambda p: p.time_msc)

    def _my_ticket(self):
        ps = self._my_positions()
        if len(ps) > 1:
            self._logger.error("%d positions open for magic %d - expected 1", len(ps), self._magic)
        return ps[0].ticket if ps else None

    def _to_lots(self, units: int, symbol_info) -> float:
        """Units -> a valid lot size, rounded DOWN; 0 if that is under the broker's minimum.
        Never up: the size already carries the full risk, and the margin guard may have shrunk it."""
        step = symbol_info.volume_step
        lots = min(symbol_info.volume_max, math.floor(units / self._contract() / step + 1e-6) * step)
        if lots < symbol_info.volume_min - 1e-9:
            return 0.0
        return round(lots, 8)

    def _filling_mode(self, symbol_info):
        """Pick the best filling mode supported by this symbol.

        filling_mode bitmask: bit 0 = FOK, bit 1 = IOC.
        IOC is preferred; fall back to RETURN for brokers that support neither.
        """
        if symbol_info.filling_mode & 2:
            return mt5.ORDER_FILLING_IOC
        if symbol_info.filling_mode & 1:
            return mt5.ORDER_FILLING_FOK
        return mt5.ORDER_FILLING_RETURN
