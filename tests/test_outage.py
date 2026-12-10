"""Broker outages: one shared phone message, no blip alerts, one 'back' message."""
import logging
from types import SimpleNamespace

import pytest

from fxbot import notify, outage


@pytest.fixture(autouse=True)
def _state(tmp_path, monkeypatch):
    monkeypatch.setattr(outage, "STATE", tmp_path / "broker_outage.json")


def test_one_message_for_all_bots_after_two_minutes_then_reminders_then_back():
    t0 = 1_000_000.0
    assert outage.report_down("login refused", t0) is None            # first sighting: wait
    assert outage.report_down("login refused", t0 + 60) is None       # still a blip
    msgs = [outage.report_down("login refused", t0 + 121 + i) for i in range(5)]   # 5 bots
    assert sum(m is not None for m in msgs) == 1 and "BROKER OUTAGE" in msgs[0]
    assert outage.report_down("login refused", t0 + 3600) is None     # no spam in between
    rem = outage.report_down("login refused", t0 + 121 + outage.REMIND_EVERY_S)
    assert rem and "still going" in rem
    backs = [outage.report_up(t0 + 9000 + i) for i in range(5)]
    assert sum(b is not None for b in backs) == 1 and "is back after" in backs[0]
    assert not outage.STATE.exists()


def test_a_short_blip_sends_nothing():
    assert outage.report_down("x", 0.0) is None
    assert outage.report_up(30.0) is None
    assert outage.report_up(31.0) is None


class FakeMT5:
    def __init__(self, init=True, ti=True, conn=True, acct=True):
        self._init, self._ti, self._conn, self._acct = init, ti, conn, acct

    def initialize(self): return self._init
    def last_error(self): return (-6, "Terminal: Authorization failed")
    def terminal_info(self): return SimpleNamespace(connected=self._conn) if self._ti else None
    def account_info(self): return SimpleNamespace(equity=1.0) if self._acct else None


def test_diagnose_tells_outages_from_bugs():
    assert outage.diagnose(FakeMT5()) is None
    assert "Authorization failed" in outage.diagnose(FakeMT5(init=False))
    assert outage.diagnose(FakeMT5(conn=False))
    assert outage.diagnose(FakeMT5(acct=False))
    assert outage.connected(FakeMT5()) and not outage.connected(FakeMT5(conn=False))


def test_alert_goes_out_alone_with_an_all_markets_header():
    sent = []
    h = notify.TelegramHandler("T", "1", "GBPUSD", batch_seconds=0.2, post=lambda u, p: sent.append(p))
    h.emit(logging.LogRecord("fxbot.narrate", logging.INFO, "", 0, "Order sent: BUY", None, None))
    h.alert("BROKER OUTAGE: x")
    h.flush_now(2)
    texts = [p["text"] for p in sent]
    assert "[All markets]\nBROKER OUTAGE: x" in texts
    assert any(t.startswith("[GBPUSD]") and "Order sent" in t for t in texts)
