"""Restarts, slow feeds, refused orders and two bots at once (Dec 23 2026 review).

Runs the real StrategyRunner and MT5Broker against a small fake MetaTrader that behaves like the
real one where it matters: bars and deals are stamped in server time (UTC+2/+3)."""
import logging
import os
import threading
import time
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd
import pytest

import run_live
from fxbot.brokers import mt5_broker as mb
from fxbot.brokers.base import Order
from fxbot.data import utc_to_server_epoch
from fxbot.profiles import load_config

DONE, REJECT = 10009, 10006
UTC = "UTC"


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0
    ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1
    DEAL_TYPE_BUY, DEAL_TYPE_SELL, DEAL_ENTRY_IN, DEAL_ENTRY_OUT = 0, 1, 0, 1
    TRADE_ACTION_DEAL, TRADE_ACTION_SLTP, ORDER_TIME_GTC = 1, 6, 0
    ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN = 0, 1, 2
    TRADE_RETCODE_DONE, TRADE_RETCODE_DONE_PARTIAL = DONE, 10010
    TIMEFRAME_M1, TIMEFRAME_M15, TIMEFRAME_H1 = 1, 15, 16385

    def __init__(self, now):
        self.now, self.eq = now, 50000.0
        self.positions, self.deals, self.sent, self.answers = [], [], [], []
        self.bars = {}                              # timeframe -> DataFrame (UTC index)
        self.ticket = 100

    def initialize(self, **k): self.init_kwargs = k; return True
    def shutdown(self): pass
    def last_error(self): return (1, "x")
    def symbol_select(self, *a): return True
    def account_info(self):
        return NS(login=1, trade_mode=0, server="s", currency="USD", equity=self.eq, margin=0.0)
    def symbol_info(self, s):
        return NS(trade_contract_size=100000, volume_min=0.01, volume_max=100, volume_step=0.01, digits=3,
                  point=0.001, filling_mode=2, trade_tick_size=0.001, trade_tick_value=1)
    def symbol_info_tick(self, s): return NS(ask=self.px + 0.01, bid=self.px)
    px = 150.0
    def positions_get(self, symbol=None, ticket=None): return list(self.positions)
    def order_calc_margin(self, t, s, lots, px): return lots * 5000
    def order_calc_profit(self, t, s, lots, a, b): return (b - a) * (1 if t == 0 else -1) * lots * 100000 / 150

    def history_deals_get(self, a, b):
        lo, hi = (pd.Timestamp(x) for x in (a, b))
        ep = [int((x if x.tz else x.tz_localize(UTC)).timestamp()) for x in (lo, hi)]
        return tuple(d for d in self.deals if ep[0] <= d.time <= ep[1])

    def _rates(self, tf):
        df = self.bars[tf]
        out = np.zeros(len(df), dtype=[("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"),
                                       ("close", "f8"), ("spread", "i4")])
        out["time"] = [utc_to_server_epoch(t) for t in df.index]
        for c in ("open", "high", "low", "close"):
            out[c] = df[c]
        return out
    def copy_rates_range(self, s, tf, a, b): return self._rates(tf)
    def copy_rates_from_pos(self, s, tf, a, n): return self._rates(tf)

    def deal(self, pid, when, entry, typ, price, magic=12348, profit=0.0, swap=0.0, comment=""):
        self.deals.append(NS(ticket=len(self.deals) + 1, position_id=pid, time=utc_to_server_epoch(when),
                             entry=entry, type=typ, price=price, magic=magic, volume=1.0, profit=profit,
                             commission=0.0, swap=swap, comment=comment, symbol="USDJPY."))

    def order_send(self, r):
        self.sent.append(r)
        code = self.answers.pop(0) if self.answers else DONE
        if code is None:
            return None
        if code == DONE and r["action"] == 1:
            if "position" in r:
                self.positions = [p for p in self.positions if p.ticket != r["position"]]
            else:
                self.ticket += 1
                self.positions.append(NS(ticket=self.ticket, magic=r["magic"], type=r["type"], volume=r["volume"],
                                         price_open=r["price"], sl=r["sl"], tp=r["tp"], comment=r["comment"],
                                         time=utc_to_server_epoch(self.now), time_msc=0, symbol=r["symbol"],
                                         profit=0.0))
        return NS(retcode=code, comment="", order=self.ticket, price=r.get("price", 0))


def broker(m, monkeypatch, symbol="USDJPY.", magic=12348):
    monkeypatch.setattr(mb, "mt5", m)
    monkeypatch.setattr(mb, "load_dotenv", lambda: None)
    monkeypatch.delenv("MT5_LOGIN", raising=False)
    return mb.MT5Broker({"live": {"symbol": symbol, "magic": magic}, "costs": {}}, logging.getLogger("t"))


# ------------------------------------------------------------------ closed trades
def test_trade_closed_a_moment_ago_is_found(monkeypatch):
    """Deals are stamped 2-3 h ahead of UTC: a search ending 'now' missed every fresh close."""
    now = pd.Timestamp.now(tz=UTC).floor("s")
    m = FakeMT5(now)
    m.deal(1, now - pd.Timedelta(minutes=10), 0, 0, 150.0, comment="vbo_long")
    m.deal(1, now - pd.Timedelta(seconds=5), 1, 1, 149.0, profit=-600.0, comment="[sl 149.0]")
    t = broker(m, monkeypatch).trades
    assert len(t) == 1 and t[0].pnl == -600 and t[0].exit_time == now - pd.Timedelta(seconds=5)


def test_multi_day_trade_closed_by_hand_is_found_with_its_swap(monkeypatch):
    now = pd.Timestamp.now(tz=UTC).floor("s")
    m = FakeMT5(now)
    m.deal(1, now - pd.Timedelta(days=30), 0, 0, 150.0, comment="trend_long")
    m.deal(1, now - pd.Timedelta(hours=1), 1, 1, 151.0, magic=0, profit=600.0, swap=-50.0)
    m.deal(2, now - pd.Timedelta(hours=1), 0, 0, 151.0, magic=999)              # another bot's
    t = broker(m, monkeypatch).trades
    assert [x.pnl for x in t] == [550.0] and t[0].tag == "trend_long"


# ------------------------------------------------------------------ refused / unanswered orders
def _open(m):
    m.positions = [NS(ticket=7, magic=12348, type=0, volume=1.0, price_open=150.0, sl=149.0, tp=0.0,
                      comment="trend_long", time=utc_to_server_epoch(m.now), time_msc=0, symbol="USDJPY.",
                      profit=0.0)]


@pytest.mark.parametrize("answer", [REJECT, None])
def test_refused_close_is_retried_until_done(monkeypatch, answer):
    m = FakeMT5(pd.Timestamp.now(tz=UTC))
    _open(m)
    b = broker(m, monkeypatch)
    m.answers = [answer, answer]
    b.close_position("trend_exit")
    b.retry_close()
    assert len(m.positions) == 1
    b.retry_close()
    assert m.positions == [] and m.sent[-1]["comment"] == "trend_exit"
    b.retry_close()
    assert len(m.sent) == 3                              # done: nothing more is sent


def test_retry_never_closes_a_different_trade(monkeypatch):
    m = FakeMT5(pd.Timestamp.now(tz=UTC))
    _open(m)
    b = broker(m, monkeypatch)
    m.answers = [REJECT]
    b.close_position("trend_exit")
    m.positions[0].ticket = 8                            # old one hit its stop, a new one is open
    b.retry_close()
    assert len(m.positions) == 1 and len(m.sent) == 1


def test_no_answer_from_mt5_does_not_crash(monkeypatch):
    m = FakeMT5(pd.Timestamp.now(tz=UTC))
    b = broker(m, monkeypatch)
    m.answers = [None]
    assert b.submit(Order(1, 100000, 149.0)) is False
    _open(m)
    m.answers = [None]
    b.update_stop(149.5)


def test_size_is_never_rounded_up(monkeypatch):
    m = FakeMT5(pd.Timestamp.now(tz=UTC))
    b = broker(m, monkeypatch)
    assert b.submit(Order(1, 300, 149.0)) is False and m.sent == []      # under 0.01 lots
    assert b.submit(Order(1, 13900, 149.0)) and m.sent[-1]["volume"] == 0.13
    assert b.submit(Order(1, 29000, 149.0)) and m.sent[-1]["volume"] == 0.29   # float noise


# ------------------------------------------------------------------ wrong account
def test_env_login_is_not_used_for_another_account(monkeypatch):
    """MT5_LOGIN (demo) in .env used to log the LIVE terminal into the demo account."""
    from fxbot import account
    m = FakeMT5(pd.Timestamp.now(tz=UTC))
    monkeypatch.setattr(mb, "mt5", m)
    monkeypatch.setattr(mb, "load_dotenv", lambda: None)
    for k, v in dict(MT5_LOGIN="22", MT5_PASSWORD="p", MT5_SERVER="s", FXBOT_ACCOUNT="live").items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(account, "_cfg", lambda cfg=None: {"accounts": {"live": {"login": 1}}})
    cfg = {"live": {"symbol": "USDJPY.", "magic": 1}, "costs": {}}
    mb.MT5Broker(cfg, logging.getLogger("t"))
    assert "login" not in m.init_kwargs
    monkeypatch.setattr(account, "_cfg", lambda cfg=None: {"accounts": {"live": {"login": 99}}})
    with pytest.raises(RuntimeError, match="WRONG ACCOUNT"):
        mb.MT5Broker(cfg, logging.getLogger("t"))


# ------------------------------------------------------------------ the whole runner
def _jpy_bars(end):
    """USDJPY: yesterday's range 1.0, flat today, then a breakout candle closing 08:45 UTC."""
    idx = pd.date_range(end=end.floor("15min"), periods=96 * 6, freq="15min")
    df = pd.DataFrame({"open": 150.0, "high": 150.5, "low": 149.5, "close": 150.0}, index=idx)
    today = df.index >= end.normalize()
    df.loc[today, ["high", "low"]] = [150.1, 149.9]
    after = df.index >= end.normalize() + pd.Timedelta(hours=8, minutes=30)
    df.loc[after, ["high", "close"]] = [151.1, 151.0]
    return df


@pytest.fixture
def jpy(monkeypatch):
    """The real USDJPY runner on a frozen Wednesday morning."""
    clock = NS(now=pd.Timestamp("2026-12-16 08:30:05", tz=UTC))

    class DT(run_live.datetime):
        @classmethod
        def now(cls, tz=None):
            t = clock.now.to_pydatetime()
            return t.astimezone(tz) if tz else t.replace(tzinfo=None)
    monkeypatch.setattr(run_live, "datetime", DT)
    monkeypatch.setattr(mb, "datetime", DT)
    monkeypatch.setattr(run_live, "_utcnow", lambda: clock.now)
    m = FakeMT5(clock.now)
    monkeypatch.setattr(mb, "mt5", m)
    monkeypatch.setattr(mb, "load_dotenv", lambda: None)
    monkeypatch.delenv("MT5_LOGIN", raising=False)
    cfg = load_config("config.yaml")
    cfg["risk"]["news_filter"] = False
    from fxbot.backtest import expand_units
    unit = next(u for u in expand_units(cfg) if u["key"] == "USDJPY")

    def at(t):
        clock.now = m.now = pd.Timestamp(t, tz=UTC)
        m.bars = {m.TIMEFRAME_M15: _jpy_bars(clock.now), m.TIMEFRAME_H1: _jpy_bars(clock.now)}
        m.px = float(m.bars[m.TIMEFRAME_M15].close.iloc[-1])

    def start():
        r = run_live.StrategyRunner(cfg, unit, "USDJPY.", None, {12348}, False, False)
        r.connect(m)
        return r
    return NS(m=m, at=at, start=start)


def entries(m):
    return [r for r in m.sent if r["action"] == 1 and "position" not in r]


def test_signal_is_traded_when_the_candle_is_fresh(jpy):
    jpy.at("2026-12-16 08:30:05")
    r = jpy.start()
    jpy.at("2026-12-16 08:45:05")
    r.step(jpy.m)
    assert len(entries(jpy.m)) == 1


def test_hours_old_signal_is_not_traded(jpy):
    """PC asleep 08:30 -> 12:30: the 08:45 breakout was bought at 12:30 at whatever the price was."""
    jpy.at("2026-12-16 08:30:05")
    r = jpy.start()
    jpy.at("2026-12-16 12:30:05")
    r.step(jpy.m)
    assert entries(jpy.m) == []


def test_restart_does_not_hand_out_the_days_trades_again(jpy):
    """Two USDJPY tries a day: both used and stopped out, then the bot restarts."""
    m = jpy.m
    jpy.at("2026-12-16 09:30:05")
    for pid, (i, o) in enumerate([("08:45:05", "08:50"), ("09:00:05", "09:20")], 1):
        m.deal(pid, pd.Timestamp(f"2026-12-16 {i}", tz=UTC), 0, 0, 151.0, comment="vbo_long")
        m.deal(pid, pd.Timestamp(f"2026-12-16 {o}", tz=UTC), 1, 1, 150.5, profit=-300.0)
    r = jpy.start()
    jpy.at("2026-12-16 09:45:05")
    r.step(m)
    assert entries(m) == []


def test_restart_after_one_trade_leaves_exactly_one(jpy):
    m = jpy.m
    jpy.at("2026-12-16 09:30:05")
    m.deal(1, pd.Timestamp("2026-12-16 08:45:05", tz=UTC), 0, 0, 151.0, comment="vbo_long")
    m.deal(1, pd.Timestamp("2026-12-16 09:20", tz=UTC), 1, 1, 150.5, profit=-300.0)
    r = jpy.start()
    for t in ("09:45:05", "10:00:05", "10:15:05"):
        jpy.at(f"2026-12-16 {t}")
        r.step(m)
        m.positions = []                                  # stopped out at once
    assert len(entries(m)) == 1


def test_daily_loss_limit_survives_a_restart(jpy):
    jpy.at("2026-12-16 08:30:05")
    jpy.start()
    jpy.m.eq = 45000.0                                    # -10% today, limit 9%
    r = jpy.start()                                       # restart / reconnect
    assert r.risk.daily_loss_hit(r.broker.equity())
    jpy.at("2026-12-16 08:45:05")
    r.step(jpy.m)
    assert entries(jpy.m) == []
    jpy.at("2026-12-17 08:30:05")                         # next day: a new start
    assert not jpy.start().risk.daily_loss_hit(45000.0)


def test_day_start_ignores_deposits_across_restarts():
    m = FakeMT5(None)
    assert run_live.DayStart.get(m, "2026-12-16") == 50000
    m.eq = 48000.0
    m.deals.append(NS(ticket=9, type=2, profit=48000.0, comment="", time=int(time.time())))
    m.eq += 48000.0
    for _ in range(3):
        assert run_live.DayStart.get(m, "2026-12-16") == pytest.approx(100000)     # still -4%


# ------------------------------------------------------------------ two bots at once
def test_two_bots_cannot_both_take_the_last_room():
    """Both see an empty account at 10:30:05; only one 6% trade fits under a 10% cap."""
    class Account(FakeMT5):
        def order_calc_profit(self, *a): return -3000.0
    m = Account(None)

    class B:
        def __init__(self, magic): self.magic = magic
        def equity(self): return 50000.0
        def position(self): return next((p for p in m.positions if p.magic == self.magic), None)
        def submit(self, o):
            time.sleep(0.2)                               # order_send takes a moment
            m.positions.append(NS(magic=self.magic, sl=1.0, type=0, price_open=1.1, symbol="X", volume=1))
            return True
    got = []

    def bot(magic):
        g = run_live.PortfolioRiskGuard(B(magic), m, {1, 2}, 5000, 3000, cap_pct=10.0, symbol="X")
        got.append(run_live.OneAtATime(g, "bot").submit(Order(1, 1000, 1.0)))
    ts = [threading.Thread(target=bot, args=(i,)) for i in (1, 2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(got) == [False, True] and len(m.positions) == 1


def test_busy_order_lock_means_no_trade():
    sent = []
    b = run_live.OneAtATime(NS(submit=lambda o: sent.append(o) or True), "bot", wait_s=0.1)
    with run_live.file_lock(run_live.OneAtATime.LOCK):
        assert b.submit(object()) is False
    assert sent == []


def test_open_risk_cap_follows_equity_and_the_real_order_size():
    m = FakeMT5(None)
    m.px = 150.0
    inner = NS(eq=50000.0, submit=lambda o: True)
    inner.equity = lambda: inner.eq
    g = run_live.PortfolioRiskGuard(inner, m, {1}, 12500, 3000, cap_pct=5.0, symbol="USDJPY.")
    small = Order(1, 300000, 149.01)                      # loses about 2,000 at its stop
    assert g.submit(small) is True                        # under 2,500
    inner.eq = 30000.0
    assert g.submit(small) is False                       # over 1,500


# ------------------------------------------------------------------ log file per day
def test_log_file_changes_at_midnight(tmp_path, monkeypatch):
    now = [pd.Timestamp("2026-12-16 23:59")]
    monkeypatch.setattr(run_live, "datetime", NS(now=lambda: now[0].to_pydatetime()))
    h = run_live.DailyFileHandler(tmp_path, "EURUSD")
    rec = lambda s: logging.LogRecord("x", 20, "", 0, s, (), None)
    h.emit(rec("one"))
    now[0] = pd.Timestamp("2026-12-17 00:01")
    h.emit(rec("two"))
    h.close()
    assert sorted(os.listdir(tmp_path)) == ["live_EURUSD_20261216.log", "live_EURUSD_20261217.log"]
    assert (tmp_path / "live_EURUSD_20261217.log").read_text() == "two\n"
