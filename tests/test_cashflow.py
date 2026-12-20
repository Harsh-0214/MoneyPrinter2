"""Deposits/withdrawals must not count as gains or losses for the safety limits (fxbot/cashflow.py)."""
import json
from types import SimpleNamespace

import pytest

import run_live
from fxbot import cashflow


class FakeMT5:
    def __init__(self, equity, login=1, deals=()):
        self.eq, self.login, self.deals, self.fail = equity, login, list(deals), False

    def account_info(self):
        return SimpleNamespace(equity=self.eq, login=self.login)

    def history_deals_get(self, a, b):
        return None if self.fail else tuple(self.deals)

    def move(self, ticket, amount):           # deposit (+) or withdrawal (-)
        self.deals.append(SimpleNamespace(ticket=ticket, type=2, profit=amount))
        self.eq += amount


def trade(ticket, pnl):                       # a closed trade: not a cash movement
    return SimpleNamespace(ticket=ticket, type=1, profit=pnl)


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(run_live.DrawdownBreaker, "STATE", tmp_path / "peak.json")
    return tmp_path / "peak.json"


def dd(mt5):
    return run_live.account_drawdown_pct(mt5, 50000, compounding=True)


def test_rescale_keeps_drawdown_pct():
    assert cashflow.rescale(100000, 45000, -45000) == pytest.approx(50000)    # 90k -> 45k
    assert cashflow.rescale(100000, 160000, 80000) == pytest.approx(200000)   # 80k -> 160k
    assert cashflow.rescale(100000, 0, -90000) == 100000                       # emptied: unchanged
    assert cashflow.rescale(None, 1000, 500) is None


def test_cash_deals_only_money_movements():
    m = FakeMT5(1000, deals=[SimpleNamespace(ticket=1, type=2, profit=1000.0), trade(2, -50.0),
                             SimpleNamespace(ticket=3, type=3, profit=200.0)])
    assert cashflow.cash_deals(m) == {1: 1000.0, 3: 200.0}
    m.deals += [SimpleNamespace(ticket=4, type=2, profit=-3.87, comment=">Swap #14657974"),     # real
                SimpleNamespace(ticket=5, type=2, profit=0.41, comment=">Dividend #14657974"),  # FOREX.com
                SimpleNamespace(ticket=6, type=2, profit=-500.0, comment="Withdrawal")]
    assert cashflow.cash_deals(m) == {1: 1000.0, 3: 200.0, 6: -500.0}   # financing still counts
    m.fail = True
    assert cashflow.cash_deals(m) is None
    assert cashflow.cash_deals(SimpleNamespace()) == {}


def test_withdrawal_is_not_a_loss():
    m = FakeMT5(100000, deals=[SimpleNamespace(ticket=1, type=2, profit=100000.0)])
    run_live.DrawdownBreaker.refresh(m)                 # peak 100k; the opening deposit is "seen"
    m.eq = 90000                                        # trading loss: 10% down
    assert dd(m) == pytest.approx(10.0)
    m.move(2, -45000)                                   # take out half
    assert dd(m) == pytest.approx(10.0)                 # still 10%, not 55%
    assert run_live.DrawdownBreaker.peak() == pytest.approx(50000)


def test_big_withdrawal_does_not_trip_the_emergency_stop():
    m = FakeMT5(100000)
    run_live.DrawdownBreaker.refresh(m)
    m.move(5, -60000)
    br = run_live.DrawdownBreaker(SimpleNamespace(submit=lambda o: True), m, 50000, 40.0, "X",
                                  compounding=True)
    assert br.submit(object()) is True
    assert dd(m) == pytest.approx(0.0)


def test_deposit_does_not_hide_a_drawdown():
    m = FakeMT5(100000)
    run_live.DrawdownBreaker.refresh(m)
    m.eq = 80000                                        # 20% down from trading
    m.move(7, 80000)                                    # deposit while down
    assert dd(m) == pytest.approx(20.0)                 # brake stays where trading put it
    m.eq += 160000 * 0.25                               # trading gains 25% of the account
    assert dd(m) == pytest.approx(0.0)
    assert run_live.DrawdownBreaker.peak() == pytest.approx(200000)


def test_deposit_at_the_peak_moves_the_peak():
    m = FakeMT5(50000)
    run_live.DrawdownBreaker.refresh(m)
    m.move(9, 10000)
    assert dd(m) == 0.0
    assert run_live.DrawdownBreaker.peak() == pytest.approx(60000)
    m.eq = 57000
    assert dd(m) == pytest.approx(5.0)


def test_each_movement_counted_once_by_all_bots():
    m = FakeMT5(100000)
    run_live.DrawdownBreaker.refresh(m)
    m.move(2, -50000)
    for _ in range(5):                                  # 5 bots / many polls
        run_live.DrawdownBreaker.refresh(m)
    assert run_live.DrawdownBreaker.peak() == pytest.approx(50000)


def test_mt5_error_changes_nothing():
    m = FakeMT5(100000)
    run_live.DrawdownBreaker.refresh(m)
    m.fail = True
    m.move(2, -50000)                                   # deal list unavailable this poll
    run_live.DrawdownBreaker.refresh(m)
    m.fail = False
    assert dd(m) == pytest.approx(0.0)                  # applied once the list comes back


def test_other_account_starts_a_new_peak(state):
    demo = FakeMT5(52662.51, login=22122201)
    run_live.DrawdownBreaker.refresh(demo)
    live = FakeMT5(5000, login=99, deals=[SimpleNamespace(ticket=1, type=2, profit=5000.0)])
    assert dd(live) == 0.0                              # not 90% below the demo's peak
    st = json.loads(state.read_text())
    assert st["login"] == 99 and st["peak"] == 5000 and st["cash_seen"] == [1]


def test_old_peak_file_is_adopted(state):
    state.write_text(json.dumps({"peak": 52662.51, "at": "2026-12-18T16:10:05"}))
    m = FakeMT5(52000, login=22122201, deals=[SimpleNamespace(ticket=1, type=2, profit=50000.0)])
    run_live.DrawdownBreaker.refresh(m)                 # past deposit is already in that peak
    st = json.loads(state.read_text())
    assert st["peak"] == 52662.51 and st["login"] == 22122201 and st["cash_seen"] == [1]


def test_daily_loss_limit_ignores_withdrawals():
    from fxbot.cashflow import CashWatcher
    m = FakeMT5(100000)
    risk = SimpleNamespace(day_start_equity=100000.0)
    r = SimpleNamespace(broker=SimpleNamespace(equity=lambda: m.eq), risk=risk, _cash=CashWatcher(),
                        log=SimpleNamespace(info=lambda *a: None))
    r._cash.new(m)
    m.eq = 97000                                        # -3% trading
    m.move(4, -48500)                                   # withdraw half
    run_live.StrategyRunner._apply_cash(r, m)
    assert risk.day_start_equity == pytest.approx(50000)   # 48.5k vs 50k: still just -3% today
    m.move(5, 20000)                                    # deposit later the same day
    run_live.StrategyRunner._apply_cash(r, m)
    assert (m.eq - risk.day_start_equity) / risk.day_start_equity == pytest.approx(-0.03)


def test_peak_lock_survives_windows_permission_error(tmp_path, monkeypatch):
    """Dec 20 2026: on Windows, creating the lock while another bot deletes it raises
    PermissionError; the bot crashed. Now it waits and retries like a held lock."""
    monkeypatch.setattr(run_live.DrawdownBreaker, "STATE", tmp_path / "peak.json")
    real_open, calls = run_live.os.open, []

    def flaky_open(path, flags, *a):
        calls.append(path)
        if len(calls) < 3:
            raise PermissionError(13, "Permission denied", str(path))
        return real_open(path, flags, *a)

    monkeypatch.setattr(run_live.os, "open", flaky_open)
    assert run_live.DrawdownBreaker.update_peak(123.0) == 123.0
    assert len(calls) == 3
    assert not (tmp_path / "peak.json.lock").exists()
