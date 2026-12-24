"""live.brake_basis: closed = the risk brake looks at closed trades only; the emergency stop never does."""
import json
from types import SimpleNamespace as NS

import pytest

import run_live
from fxbot.profiles import load_config


class MT5:
    def __init__(self, balance, equity=None):
        self.bal, self.eq, self.deals = balance, equity or balance, []

    def account_info(self):
        return NS(balance=self.bal, equity=self.eq, login=1)

    def history_deals_get(self, a, b):
        return tuple(self.deals)

    def move(self, amount):
        self.deals.append(NS(ticket=len(self.deals) + 1, type=2, profit=amount))
        self.bal += amount
        self.eq += amount


def dd(m, basis="closed"):
    return run_live.brake_drawdown_pct(m, 1, compounding=True, basis=basis)


def test_open_profit_given_back_only_counts_on_equity():
    m = MT5(100_000)
    dd(m)
    m.eq = 125_000
    dd(m)
    m.eq = 100_000
    assert dd(m) == 0.0 and dd(m, "equity") == pytest.approx(20.0)


def test_closed_losses_count():
    m = MT5(100_000)
    dd(m)
    m.bal = 85_000
    m.eq = 99_000                                   # an open winner doesn't hide them
    assert dd(m) == pytest.approx(15.0)


def test_emergency_stop_still_counts_open_trades():
    m = MT5(100_000)
    dd(m)
    m.eq = 59_000
    br = run_live.DrawdownBreaker(NS(submit=lambda o: True), m, 1, 40.0, "X", compounding=True)
    assert dd(m) == 0.0 and br.submit(object()) is False


@pytest.mark.parametrize("amount", [90_000, -45_000])
def test_moving_money_keeps_the_closed_drop(amount):
    m = MT5(100_000)
    dd(m)
    m.bal = m.eq = 90_000
    assert dd(m) == pytest.approx(10.0)
    m.move(amount)
    assert dd(m) == pytest.approx(10.0)


def test_old_state_file_starts_at_the_equity_peak():
    run_live.DrawdownBreaker.STATE.write_text(json.dumps({"peak": 53_021.86, "login": 1, "cash_seen": []}))
    m = MT5(52_383.12, 52_999.01)
    assert dd(m) == pytest.approx((53_021.86 - 52_383.12) / 53_021.86 * 100)
    st = json.loads(run_live.DrawdownBreaker.STATE.read_text())
    assert st["peak"] == st["balance_peak"] == 53_021.86


def test_runner_uses_the_configured_basis(monkeypatch):
    monkeypatch.setattr("fxbot.narrate.say", lambda *a: None)
    m = MT5(100_000)
    m.eq = 125_000
    dd(m)
    m.eq = 100_000
    got = {}
    for basis in ("closed", "equity"):
        r = run_live.StrategyRunner.__new__(run_live.StrategyRunner)
        r.label, r.log, r._mt5, r._base = "X", run_live.log, m, 1
        r._base_risk = r._braked_at = 6.0
        r._brake, r.risk = [[12, 3.0], [20, 1.5]], NS(risk_pct=6.0)
        r._streak_mult_now = lambda: 1.0
        r.cfg = {"live": {"equity_cap": None, "brake_basis": basis}}
        r._apply_risk_brake()
        got[basis] = r.risk.risk_pct
    assert got == {"closed": 6.0, "equity": 1.5}


def test_live_config_uses_closed_trades():
    assert load_config("config.yaml")["live"]["brake_basis"] == "closed"
