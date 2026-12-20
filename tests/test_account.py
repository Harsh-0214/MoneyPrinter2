"""Demo + live side by side (fxbot/account.py)."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from fxbot import account
from fxbot.overlay import file_symbol

CFG = {"live": {"allow_live": False},
       "accounts": {"demo": {"terminal": r"C:\MT5\terminal64.exe", "login": 111, "dir": ""},
                    "live": {"terminal": r"C:\MT5 Live\terminal64.exe", "login": 222, "dir": "live",
                             "real_money": True},
                    "spare": {"terminal": r"C:\MT5 Spare\terminal64.exe", "enabled": False}}}


def acct(login, demo=True):
    return SimpleNamespace(login=login, trade_mode=0 if demo else 2)


def test_folders_per_account():
    assert account.state_dir("demo", CFG) == Path("data/state")          # demo keeps the old folders
    assert account.log_dir("demo", CFG) == Path("logs")
    assert account.state_dir("live", CFG) == Path("data/state/live")
    assert account.log_dir("live", CFG) == Path("logs/live")
    assert account.state_dir(None, CFG) == Path("data/state")            # single-account setup


def test_env_picks_the_account(monkeypatch):
    monkeypatch.setattr(account, "_cfg", lambda cfg=None: CFG)
    monkeypatch.setenv(account.ENV, "live")
    assert account.current() == "live" and account.label() == "LIVE"
    assert account.terminal() == r"C:\MT5 Live\terminal64.exe"
    assert account.log_dir() == Path("logs/live")
    monkeypatch.setenv(account.ENV, "nope")
    with pytest.raises(SystemExit):
        account.settings()


def test_no_env_is_the_old_single_setup(monkeypatch):
    monkeypatch.delenv(account.ENV, raising=False)
    monkeypatch.delenv("MT5_TERMINAL_PATH", raising=False)
    assert account.current() is None and account.label() == ""
    assert account.terminal() is None                                   # bare mt5.initialize()
    assert account.check_login(acct(999)) is None


def test_enabled_accounts():
    assert account.enabled(CFG) == ["demo", "live"]
    assert account.accounts_to_run(CFG) == ["demo", "live"]
    assert account.accounts_to_run({}) == [None]


def test_wrong_login_is_refused():
    assert account.check_login(acct(111), "demo", CFG) is None
    assert "222" in account.check_login(acct(111), "live", CFG)         # live bots on the demo login
    assert account.check_login(acct(222, demo=False), "live", CFG) is None


def test_real_money_bots_refuse_a_demo_account():
    cfg = {"accounts": {"live": {"real_money": True, "login": None}}}
    assert "demo" in account.check_login(acct(5, demo=True), "live", cfg)
    assert account.check_login(acct(5, demo=False), "live", cfg) is None


def test_real_money_needs_both_switches():
    assert not account.may_trade_real_money(CFG, "live")                 # live.allow_live false
    on = dict(CFG, live={"allow_live": True})
    assert account.may_trade_real_money(on, "live")
    assert not account.may_trade_real_money(on, "demo")                  # demo never


def test_initialize_uses_the_accounts_terminal(monkeypatch):
    monkeypatch.setattr(account, "_cfg", lambda cfg=None: CFG)
    calls = []
    mt5 = SimpleNamespace(initialize=lambda **kw: calls.append(kw) or True)
    account.initialize(mt5, "live")
    assert calls == [{"path": r"C:\MT5 Live\terminal64.exe"}]


def test_start_bots_starts_each_account_with_its_env(monkeypatch):
    monkeypatch.setattr(account, "_cfg", lambda cfg=None: CFG)
    monkeypatch.setattr(account, "launch_terminals", lambda cfg=None: [])
    monkeypatch.setattr(account, "bot_running", lambda pair, name=None, root=None: (name, pair) == ("demo", "EURUSD"))
    monkeypatch.setattr(account.time, "sleep", lambda s: None)
    opened = []
    monkeypatch.setattr(account.subprocess, "Popen", lambda cmd, **kw: opened.append((cmd, kw["env"].get(account.ENV))))
    started = account.start_bots()
    assert "DEMO EURUSD" not in started and "DEMO GBPUSD" in started and "LIVE EURUSD" in started
    assert len(started) == 2 * len(account.MARKETS) - 1
    assert all(env in ("demo", "live") for _, env in opened)
    assert any('fxbot LIVE SPX500' in cmd and env == "live" for cmd, env in opened)


def test_overlay_files_carry_the_login():
    assert file_symbol("GBPUSD.") == "GBPUSD"
    assert file_symbol("GBPUSD.", 22122201) == "22122201_GBPUSD"         # FxbotOverlay.mq5 v1.50


def test_telegram_labels_the_account():
    from fxbot.notify import TelegramHandler
    sent = []
    h = TelegramHandler("t", "1", "EURUSD", post=lambda url, payload: sent.append(payload), account="LIVE")
    h._send(["hello"])
    assert sent[0]["text"].startswith("[LIVE EURUSD]")
    plain = TelegramHandler("t", "1", "EURUSD", post=lambda url, payload: sent.append(payload))
    plain._send(["hi"])
    assert sent[1]["text"].startswith("[EURUSD]")
