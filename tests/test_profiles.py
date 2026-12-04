import shutil

import pytest
import yaml

from fxbot import profiles
from fxbot.backtest import expand_units, pair_config


def _cfg():
    return yaml.safe_load(open("config.yaml", encoding="utf-8"))


@pytest.mark.parametrize("name", ["classic", "sweet80", "aggressive", "aggressive_max"])
def test_every_profile_sets_all_risk_numbers(name):
    cfg = profiles.apply_profile(_cfg(), name)
    p = cfg["risk_profiles"][name]
    assert cfg["risk_profile"] == name
    assert cfg["risk"]["risk_per_trade_pct"] == p["risk_pct"]
    assert cfg["risk"]["max_leverage"] == p["max_leverage"]
    assert cfg["risk"]["max_daily_loss_pct"] == p["max_daily_loss_pct"]
    assert cfg["live"]["max_open_risk_pct"] == p["max_open_risk_pct"]
    assert cfg["live"]["max_margin_used_pct"] == p["max_margin_used_pct"]
    assert cfg["live"]["max_drawdown_pct"] == p["max_drawdown_pct"]
    assert cfg["live"]["risk_brake"] == [[float(a), float(b)] for a, b in p["risk_brake"]]
    risk = {u["key"]: pair_config(cfg, u)["risk"]["risk_per_trade_pct"] for u in expand_units(cfg)}
    assert risk["SPX500"] == p["pair_risk_pct"]["SPX500"] == p["risk_pct"] / 2      # S&P at half
    assert {v for k, v in risk.items() if k != "SPX500"} == {p["risk_pct"]}       # gold/JPY follow


def test_daily_limit_is_one_and_a_half_trades_in_every_profile():
    for name, p in _cfg()["risk_profiles"].items():
        assert p["max_daily_loss_pct"] == pytest.approx(1.5 * p["risk_pct"]), name


def test_unknown_profile_is_refused():
    with pytest.raises(ValueError):
        profiles.apply_profile(_cfg(), "yolo")


def test_set_active_rewrites_only_that_line(tmp_path):
    p = tmp_path / "config.yaml"
    shutil.copy("config.yaml", p)
    before = p.read_text(encoding="utf-8")
    old = profiles.set_active("sweet80", p)
    after = p.read_text(encoding="utf-8")
    assert old == _cfg()["risk_profile"]
    assert profiles.load_config(p)["risk_profile"] == "sweet80"
    assert profiles.load_config(p)["risk"]["risk_per_trade_pct"] == 5.0
    diff = [(a, b) for a, b in zip(before.splitlines(), after.splitlines()) if a != b]
    assert len(diff) == (0 if old == "sweet80" else 1)                          # comments untouched
    with pytest.raises(ValueError):
        profiles.set_active("nope", p)


def test_config_without_profiles_is_unchanged():
    cfg = {"risk": {"risk_per_trade_pct": 1.0}, "live": {}}
    assert profiles.apply_profile(dict(cfg)) == cfg


def test_telegram_profile_command_lists_and_rejects(monkeypatch):
    import telegram_control as tc
    out = tc.handle("/profile")
    assert "Risk profile in use" in out and "aggressive_max" in out and "sweet80" in out
    assert "Unknown profile" in tc.handle("/profile yolo")
    assert "/profile" in tc.handle("/help")
