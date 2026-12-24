"""MT5Broker — live/demo MetaTrader 5 implementation of the Broker interface.

cfg["live"] fields required:
    symbol      : str  — broker symbol name, e.g. "EURUSD" or "EURUSD.a"
    server_tz   : str  — broker server timezone, e.g. "Europe/Helsinki"
    magic       : int  — unique magic number so the bot only manages its own orders
"""
import logging
import os
import time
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
DONE_PARTIAL = 10010      # TRADE_RETCODE_DONE_PARTIAL: part of the volume was filled
MARKET_CLOSED = 10018     # TRADE_RETCODE_MARKET_CLOSED
CLOSE_TRIES, CLOSE_WAIT_S = 3, 1.0



from .. import account as _account

MANUAL_FILE = str(_account.state_dir() / "manual_tickets.json")   # per account (demo / live)


_hands_off = {}         # last list read, by file


def manual_tickets(path=None):
    """Tickets the user manages by hand: the bots ignore them completely (no stop moves, no exits,
    no catch-up close). A JSON list of ticket numbers; missing file = none.
    A file that is there but can't be read is NOT "none" (the bot would take over the user's trade):
    the last list read is kept, and with none read yet this raises, so the bot waits and tries again.
    Dec 14 2026: the user took over SPX500 ticket 14657974."""
    import json
    path = str(path or MANUAL_FILE)
    for i in range(5):
        try:
            with open(path) as f:
                _hands_off[path] = {int(t) for t in json.load(f)}
            return set(_hands_off[path])
        except FileNotFoundError:
            return set()
        except Exception as e:
            err = e
            time.sleep(0.05)
    if path in _hands_off:
        return set(_hands_off[path])
    raise RuntimeError(f"can't read the list of hand-managed trades ({path}): {err}")


def _units(x):
    """Lots x contract size -> units: whole for FX / gold (13000.000000002 -> 13000), fractional for
    0.1 lots of a $1-a-point index (2.9 stays 2.9)."""
    r = round(x)
    return int(r) if abs(x - r) < 1e-6 else round(x, 6)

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
        self.close_pending = None        # (reason, entry time) of a close the broker rejected

        path = os.environ.get("MT5_TERMINAL_PATH")
        if os.environ.get("MT5_LOGIN"):
            init_kwargs: dict = dict(login=int(os.environ["MT5_LOGIN"]),
                                     password=os.environ["MT5_PASSWORD"],
                                     server=os.environ["MT5_SERVER"])
        else:
            # No credentials in .env: attach to the terminal's logged-in account
            logger.info("MT5_LOGIN not set - attaching to the running terminal's account")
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
        acct = mt5.account_info()
        if acct is None:
            raise RuntimeError(f"MT5 gave no account data: {mt5.last_error()}")
        return acct.equity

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
            self._logger.error("submit: computed lots=0 for units=%d", order.units)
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

        result = self._send(request, "order_send")
        if result is None:
            return False

        self._logger.info(
            "Order filled: ticket=%d fill_price=%.5f requested=%.5f",
            result.order,
            result.price,
            price,
        )
        return True

    def _send(self, request, what, quiet=False):
        """order_send: the result if the broker carried it out (fully or partly), else None, logged.
        MT5 can also return None itself (no connection), which used to crash the bot."""
        result = mt5.order_send(request)
        if result is not None and result.retcode in (mt5.TRADE_RETCODE_DONE, DONE_PARTIAL):
            if result.retcode == DONE_PARTIAL:
                self._logger.warning("%s: only partly filled (%s)", what, result.comment)
            return result
        self._last_retcode = getattr(result, "retcode", None)
        # retries of a close that was already reported go to the log file only, not the phone
        level = logging.WARNING if quiet else logging.ERROR
        self._logger.log(level, "%s failed: retcode=%s '%s' | last_error=%s", what,
                           getattr(result, "retcode", None), getattr(result, "comment", "no answer"),
                           mt5.last_error())
        return None

    def close_position(self, reason: str = "manual") -> None:
        """Close the open trade. Rejected (price moved, broker busy): up to CLOSE_TRIES tries at a
        fresh price, then `close_pending` stays set and retry_close() tries again at every poll.
        The daily strategies ask for their exit once a day, so one rejection used to mean holding
        the trade another day."""
        pos = self.position()
        if pos is None:
            self.close_pending = None
            return
        again = self.close_pending is not None
        self.close_pending = (reason, pos.entry_time)
        for i in range(CLOSE_TRIES):
            if i:
                time.sleep(CLOSE_WAIT_S)
            self._last_retcode = None
            self._try_close(reason, quiet=again or i > 0)
            if self.position() is None:
                self.close_pending = None
                return
            if self._last_retcode == MARKET_CLOSED:
                break
        self._logger.log(logging.WARNING if again else logging.ERROR, "close_position: trade still open after %d tries (%s); trying again at the "
                           "next poll. Its stop stays at the broker.", i + 1, reason)

    def retry_close(self) -> None:
        """Called every poll: finish a close the broker rejected earlier (same trade only)."""
        if not self.close_pending:
            return
        reason, opened = self.close_pending
        pos = self.position()
        if pos is None or pos.entry_time != opened:
            self.close_pending = None
            return
        self.close_position(reason)

    def _try_close(self, reason, quiet=False):
        pos = self.position()
        if pos is None:
            return

        info = mt5.symbol_info(self._symbol)
        if info is None:
            self._logger.error("close_position: symbol %s not found", self._symbol)
            return

        ticket = self._my_ticket()
        if ticket is None:
            return
        close_type = mt5.ORDER_TYPE_SELL if pos.side == 1 else mt5.ORDER_TYPE_BUY
        tick = mt5.symbol_info_tick(self._symbol)
        if tick is None:
            self._logger.error("close_position: no price from MT5 for %s, will retry", self._symbol)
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
        result = self._send(request, "close_position", quiet)
        if result is not None:
            self._logger.info(
                "Position closed: ticket=%d fill_price=%.5f", result.order, result.price
            )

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
        if self._send(request, "update_stop") is not None:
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
        """This bot's closed trades from MT5's deal history (oldest first).
        Includes trades closed by hand (fxbot/history.py)."""
        from ..history import deals_pnl, own_positions

        result = []
        for ds in own_positions(mt5, {self._magic}, self._symbol):
            entry = next((d for d in ds if d.entry == mt5.DEAL_ENTRY_IN), None)
            exits = [d for d in ds if d.entry == mt5.DEAL_ENTRY_OUT]
            if entry is None or not exits:
                continue

            exit_deal = exits[-1]
            side = 1 if entry.type == mt5.DEAL_TYPE_BUY else -1
            units = _units(entry.volume * self._contract())
            total_commission = sum(d.commission for d in ds)
            total_pnl = deals_pnl(ds)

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
                )
            )

        return sorted(result, key=lambda t: t.exit_time)

    def shutdown(self) -> None:
        mt5.shutdown()
        self._logger.info("MT5 connection closed.")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _my_positions(self):
        """This bot's open positions on this symbol, oldest first."""
        hands_off = manual_tickets()
        ps = mt5.positions_get(symbol=self._symbol)
        if ps is None:              # an error, not "no trades": acting on it could open a second trade
            raise RuntimeError(f"MT5 gave no position list for {self._symbol}: {mt5.last_error()}")
        ps = [p for p in ps
              if p.magic == self._magic and p.ticket not in hands_off]
        return sorted(ps, key=lambda p: p.time_msc)

    def _my_ticket(self):
        ps = self._my_positions()
        if len(ps) > 1:
            self._logger.error("%d positions open for magic %d - expected 1", len(ps), self._magic)
        return ps[0].ticket if ps else None

    def _to_lots(self, units: int, symbol_info) -> float:
        """Convert integer units to a valid lot size for this symbol."""
        step = symbol_info.volume_step
        lots = round(units / self._contract() / step) * step
        lots = max(symbol_info.volume_min, min(symbol_info.volume_max, lots))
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
