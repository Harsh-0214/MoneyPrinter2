"""Dec 24 2026 review: closes that were never reported, the daily loss limit reset by restarts,
rejected closes, stale open-risk numbers, two bots entering at once, the log file per day."""
import logging
import subprocess
import sys
import time
from datetime import datetime, timezone
from types import SimpleNamespace as NS

import pandas as pd
import pytest

import run_live
from fxbot import daystart, streaks
from fxbot.brokers import mt5_broker as mb
from fxbot.brokers.base import Order
from fxbot.data import server_ts_to_utc, utc_to_server_epoch
from fxbot.history import own_positions


class DealsMT5:
    """MT5 history as the real terminal serves it: server-time stamps, filtered on those stamps."""
    DEAL_ENTRY_IN, DEAL_ENTRY_OUT, DEAL_TYPE_BUY = 0, 1, 0

    def __init__(self, deals): self.deals = deals

    def history_deals_get(self, a, b):
        return [d for d in self.deals if a.timestamp() <= d.time <= b.timestamp()]

    def symbol_info(self, s): return NS(trade_contract_size=100000)


def deal(pos, magic, entry, when, profit=0.0, comment="", price=1.3):
    return NS(position_id=pos, magic=magic, entry=entry, time=utc_to_server_epoch(when), profit=profit,
              commission=0.0, swap=0.0, symbol="GBPUSD.", type=1 - entry, price=price, volume=1.0, comment=comment)


NOW = pd.Timestamp.now(tz="UTC").floor("s")
OPENED = NOW - pd.Timedelta(days=60)                       # a gold trend can be open this long


def _broker(m, monkeypatch):
    monkeypatch.setattr(mb, "mt5", m)
    b = mb.MT5Broker.__new__(mb.MT5Broker)
    b._magic, b._symbol, b._logger, b.close_pending = 12346, "GBPUSD.", logging.getLogger("t"), None
    b._commission_per_lot = 0.0
    return b


@pytest.mark.parametrize("closing_magic", [12346, 0])      # 0 = closed by hand in MetaTrader
def test_a_trade_that_just_closed_is_found(monkeypatch, closing_magic):
    m = DealsMT5([deal(1, 12346, 0, OPENED, comment="short_break"),
                  deal(1, closing_magic, 1, NOW - pd.Timedelta(seconds=5), -1962.76, "[sl 1.29690]"),
                  deal(2, 999, 0, OPENED), deal(2, 999, 1, NOW, 50.0)])       # someone else's
    trades = _broker(m, monkeypatch).trades
    assert len(trades) == 1
    assert trades[0].entry_time == OPENED and trades[0].pnl == pytest.approx(-1962.76)
    assert streaks.closed_pnls(m, 12346, "GBPUSD.") == [pytest.approx(-1962.76)]
    assert len(own_positions(m, {12346, 999})) == 2


def _runner(monkeypatch, position, trades):
    r = run_live.StrategyRunner.__new__(run_live.StrategyRunner)
    r.label, r.log, r.loss_streak = "London", logging.getLogger("t"), 0
    r._streak_alert, r._streak_size_after, r._streak_mult, r._streak_hist = 3, None, 0.5, None
    r.broker = NS(position=lambda: position[0], trades=trades)
    said = []
    monkeypatch.setattr("fxbot.narrate.say", lambda *a: said.append(a[0] % a[1:] if len(a) > 1 else a[0]))
    monkeypatch.setattr(run_live.time, "sleep", lambda s: None)
    return r, said


def test_stop_hit_between_polls_is_reported_and_counted_once(monkeypatch):
    pos, trades = [NS(entry_time=OPENED)], []
    r, said = _runner(monkeypatch, pos, trades)
    r._report_if_closed()
    assert said == []
    pos[0] = None                                          # stop hit while the bot slept
    trades.append(NS(entry_time=OPENED, exit_time=NOW, pnl=-1962.76, tag="short_break", side=-1, units=1,
                     entry_price=1.3, exit_price=1.31, exit_reason="[sl 1.31]"))
    r._report_if_closed()
    r._report_if_closed()
    assert len(said) == 1 and "it hit its stop" in said[0] and "1,962.76" in said[0]
    assert r.loss_streak == 1


def test_stop_out_then_new_trade_in_the_same_poll_still_counts(monkeypatch):
    pos = [NS(entry_time=OPENED)]
    old = NS(entry_time=OPENED, exit_time=NOW, pnl=-10.0, tag="vbo_long", side=1, units=1, entry_price=1.0,
             exit_price=0.9, exit_reason="[sl]")
    r, said = _runner(monkeypatch, pos, [old])
    r._report_if_closed()
    pos[0] = NS(entry_time=NOW)
    r._report_if_closed()
    assert r.loss_streak == 1 and len(said) == 1


def test_trade_taken_over_by_hand_is_not_called_closed(monkeypatch):
    pos = [NS(entry_time=OPENED)]
    r, said = _runner(monkeypatch, pos, [])
    r._report_if_closed()
    pos[0] = None                                          # now in manual_tickets.json, still open in MT5
    r._report_if_closed()
    assert said == [] and r.loss_streak == 0


class AcctMT5:
    def __init__(self, equity, login=1): self.eq, self.login, self.deals = equity, login, []
    def account_info(self): return NS(equity=self.eq, login=self.login)
    def history_deals_get(self, a, b): return self.deals


def test_restart_keeps_the_days_starting_equity():
    m = AcctMT5(50000.0)
    assert daystart.reference(m, "2026-12-24") == 50000
    m.eq = 46000.0                                         # -8%, then the bot restarts
    assert daystart.reference(m, "2026-12-24") == 50000
    m.deals = [NS(ticket=9, type=2, profit=46000.0, comment="Deposit")]
    m.eq = 92000.0                                         # deposit: still -8% on the day
    assert daystart.reference(m, "2026-12-24") == pytest.approx(100000)
    assert daystart.reference(m, "2026-12-24") == pytest.approx(100000)     # applied once
    assert daystart.reference(m, "2026-12-25") == 92000
    assert daystart.reference(AcctMT5(5000.0, login=2), "2026-12-25") == 5000


@pytest.mark.parametrize("cap,expected", [(None, 50000.0), (10000.0, 14000.0)])
def test_runner_uses_the_stored_day_start(cap, expected):
    from fxbot.risk import RiskManager
    m = AcctMT5(50000.0)
    daystart.reference(m, datetime.now(timezone.utc).astimezone(run_live.LONDON).date())
    m.eq = 46000.0
    r = run_live.StrategyRunner.__new__(run_live.StrategyRunner)
    r._mt5, r.cfg, r.log = m, {"live": {"equity_cap": cap}}, logging.getLogger("t")
    r.broker = NS(equity=lambda: cap or m.eq)              # a capped bot restarts at its cap
    r.risk = RiskManager(dict(risk_per_trade_pct=6, max_daily_loss_pct=7, max_leverage=20, min_units=1), 1e-4)
    r._new_day()
    assert r.risk.day_start_equity == pytest.approx(expected)
    assert r.risk.daily_loss_hit(r.broker.equity())        # -8% (or more) is past 7%: still stopped


class CloseMT5:
    """Rejects the first `rejects` orders (retcode 10004 requote, or no answer at all)."""
    ORDER_TYPE_BUY, ORDER_TYPE_SELL, TRADE_ACTION_DEAL, TRADE_RETCODE_DONE = 0, 1, 1, 10009
    ORDER_TIME_GTC, ORDER_FILLING_IOC, ORDER_FILLING_FOK, ORDER_FILLING_RETURN = 0, 1, 0, 2

    def __init__(self, rejects, answer=NS(retcode=10004, comment="Requote")):
        self.rejects, self.answer, self.sent = rejects, answer, 0
        self.pos = [NS(ticket=7, magic=12346, time_msc=1, time=utc_to_server_epoch(OPENED), type=0, volume=1.0,
                       price_open=1.3, sl=1.29, tp=0.0, comment="trend_long")]

    def positions_get(self, **k): return self.pos
    def last_error(self): return (1, "ok")
    def symbol_info_tick(self, s): return NS(ask=1.31, bid=1.31)
    def symbol_info(self, s):
        return NS(trade_contract_size=100000, volume_step=0.01, volume_min=0.01, volume_max=100, filling_mode=2)

    def order_send(self, req):
        assert req["position"] == 7                        # never an order that could open a trade
        self.sent += 1
        if self.sent <= self.rejects:
            return self.answer
        self.pos = []
        return NS(retcode=10009, comment="done", order=1, price=1.31)


@pytest.mark.parametrize("answer", [NS(retcode=10004, comment="Requote"), None])
def test_rejected_close_is_tried_again(monkeypatch, answer):
    monkeypatch.setattr(mb, "CLOSE_WAIT_S", 0)
    m = CloseMT5(2, answer)
    b = _broker(m, monkeypatch)
    b.close_position("trend_exit")
    assert m.sent == 3 and m.pos == [] and b.close_pending is None
    b.retry_close()
    assert m.sent == 3


def test_close_still_rejected_is_finished_at_a_later_poll(monkeypatch):
    monkeypatch.setattr(mb, "CLOSE_WAIT_S", 0)
    m = CloseMT5(4)
    b = _broker(m, monkeypatch)
    b.close_position("trend_exit")
    assert m.sent == 3 and b.close_pending[0] == "trend_exit"
    b.retry_close()
    assert m.pos == [] and b.close_pending is None
    # a different trade opened meanwhile must not be closed by the old request
    m2 = CloseMT5(0)
    b2 = _broker(m2, monkeypatch)
    b2.close_pending = ("trend_exit", OPENED - pd.Timedelta(days=1))
    b2.retry_close()
    assert m2.sent == 0 and b2.close_pending is None


def test_open_risk_guard_follows_equity_and_the_real_order():
    class M:
        ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1
        def positions_get(self): return [NS(magic=1, sl=1.09, type=0, price_open=1.1, symbol="X", volume=1.0)]
        def symbol_info(self, s): return NS(trade_contract_size=100000)
        def symbol_info_tick(self, s): return NS(ask=1.1, bid=1.1)
        def order_calc_profit(self, t, s, lots, a, b): return (b - a) * lots * 100000 * (1 if t == 0 else -1)
    eq, sent = [20000.0], []
    b = NS(submit=lambda o: sent.append(o) or True, equity=lambda: eq[0])
    # connected at 20,000: cap 25% = 5,000, planned risk 6% = 1,200; 1,000 is open
    g = run_live.PortfolioRiskGuard(b, M(), {1}, 5000, 1200, cap_pct=25.0, symbol="EURUSD.")
    o = Order(1, 50000, 1.09)                              # half size: loses 500 at its stop
    assert g.order_risk(o) == pytest.approx(500)
    eq[0] = 6400.0                                         # cap now 1,600: 1,000 + 500 fits, 1,200 would not
    assert g.submit(o) is True
    eq[0] = 5000.0                                         # cap 1,250: the stale 5,000 would let it in
    assert g.submit(o) is False and len(sent) == 1


HOLDER = """
import sys, time
from types import SimpleNamespace as NS
import run_live
def submit(o):
    print("in", flush=True); time.sleep(1.0); return False
run_live.EntryGate(NS(submit=submit), "A", sys.argv[1]).submit(None)
"""


def test_only_one_bot_process_at_a_time_through_the_entry_checks(tmp_path):
    path = tmp_path / "entry.lock"
    p = subprocess.Popen([sys.executable, "-c", HOLDER, str(path)], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "in"             # the other process holds the gate
    calls = []
    gate = run_live.EntryGate(NS(submit=lambda o: calls.append(1) or True, position=lambda: 1), "B", path)
    gate.WAIT_S = 0.2
    t0 = time.time()
    assert gate.submit(None) is True and calls == [1]      # never blocks a valid trade for good
    assert time.time() - t0 >= 0.2
    gate.WAIT_S = 15
    assert gate.submit(None) is True and p.poll() is not None or p.wait(1) == 0   # waited for the other bot
    assert p.wait(10) == 0


def test_log_moves_to_a_new_file_each_day(tmp_path, monkeypatch):
    day = ["20261223"]
    monkeypatch.setattr(run_live.DailyLog, "_today", staticmethod(lambda: day[0]))
    h = run_live.DailyLog(tmp_path, "EURUSD")
    lg = logging.getLogger("dailylog")
    lg.addHandler(h)
    lg.warning("one")
    day[0] = "20261224"
    lg.warning("two")
    lg.removeHandler(h)
    h.close()
    assert (tmp_path / "live_EURUSD_20261223.log").read_text() == "one\n"
    assert (tmp_path / "live_EURUSD_20261224.log").read_text() == "two\n"


def test_phone_status_reads_the_newest_log(tmp_path, monkeypatch):
    import telegram_control as tc
    monkeypatch.setattr(tc, "ROOT", tmp_path)
    monkeypatch.setattr(tc.account, "log_dir", lambda name=None: "logs")
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "live_XAUUSD_20261220.log").write_text("2026-12-23 04:25:00,1 INFO x\n")
    (tmp_path / "logs" / "live_XAUUSD_fast_20261221.log").write_text("2026-12-24 00:00:00,1 INFO y\n")
    assert tc.last_activity("XAUUSD") == "2026-12-23 04:25:00"
    assert tc._when("2020-12-23 04:25:00") == "Dec 23 04:25"
    assert tc.last_activity("EURUSD") is None


# ---------------------------------------------------------------- the computer switching off
@pytest.mark.parametrize("damage", ["", "\x00" * 98, '{"peak": 529'])
def test_damaged_peak_file_uses_the_second_copy(damage):
    B = run_live.DrawdownBreaker
    B.update_peak(60000.0)
    B.STATE.write_text(damage)                             # what a power cut can leave behind
    assert B.update_peak(40000.0) == 60000.0               # the drawdown limit is still there
    B.STATE.unlink()                                       # deleting it on purpose still resets
    assert B.update_peak(40000.0) == 40000.0


def test_state_file_is_whole_after_the_process_is_killed(tmp_path):
    from fxbot import safefile
    path = tmp_path / "s.json"
    code = ("import sys; from fxbot import safefile\ni = 0\n"
            "while True:\n    i += 1; safefile.write_json(sys.argv[1], dict(peak=i, pad='x' * 5000))\n")
    for _ in range(4):
        p = subprocess.Popen([sys.executable, "-c", code, str(path)])
        end = time.time() + 10
        while not path.exists() and time.time() < end:
            time.sleep(0.02)
        time.sleep(0.25)
        p.kill()
        p.wait()
        assert safefile.read_json(path)["peak"] > 0


def test_mt5_error_is_not_read_as_no_open_trades(monkeypatch):
    b = _broker(NS(positions_get=lambda **k: None, last_error=lambda: (-10004, "No IPC connection")), monkeypatch)
    with pytest.raises(RuntimeError):
        b.position()
    g = run_live.PortfolioRiskGuard(None, NS(positions_get=lambda: None, last_error=lambda: (-1, "x")), {1}, 1, 1)
    with pytest.raises(RuntimeError):
        g.open_risk()


def test_market_closed_does_not_hammer_the_broker_or_the_phone(monkeypatch, caplog):
    m = CloseMT5(10, NS(retcode=10018, comment="Market closed"))
    b = _broker(m, monkeypatch)
    b.close_position("trend_exit")
    first = len([r for r in caplog.records if r.levelno >= logging.ERROR])
    b.retry_close()
    b.retry_close()
    assert m.sent == 3                                     # one try a poll
    assert len([r for r in caplog.records if r.levelno >= logging.ERROR]) == first


@pytest.mark.parametrize("bid,moved", [(1.35, [1.31]), (1.305, [])])
def test_stop_move_missed_while_off_is_caught_up(monkeypatch, bid, moved):
    pos = NS(side=1, entry_time=OPENED, stop_loss=1.29, entry_price=1.30)
    rep = run_live._NoOrderBroker(NS(position=lambda: pos))
    rep.now = OPENED - pd.Timedelta(hours=1)
    rep.update_stop(1.33)
    assert rep.missed_stop is None                         # before the trade existed
    rep.now = NOW
    for s in (1.30, 1.31, 1.28):
        rep.update_stop(s)
    assert rep.missed_stop == 1.31                         # tightest, never looser
    r, _ = _runner(monkeypatch, [pos], [])
    done = []
    r.symbol, r.broker.update_stop = "GBPUSD.", done.append
    r._catch_up_stop(NS(symbol_info_tick=lambda s: NS(bid=bid, ask=bid)), rep.missed_stop)
    assert done == moved


def test_unreadable_hand_managed_list_never_means_none(tmp_path):
    from fxbot.brokers import mt5_broker as mb
    f = tmp_path / "manual_tickets.json"
    assert mb.manual_tickets(f) == set()                   # no file: nothing is hand-managed
    f.write_text("\x00" * 10)
    with pytest.raises(RuntimeError):                      # damaged at startup: hands off, retry
        mb.manual_tickets(f)
    f.write_text("[14657974]")
    assert mb.manual_tickets(f) == {14657974}
    f.write_text("")
    assert mb.manual_tickets(f) == {14657974}              # damaged later: keep the last list
