import pytest


@pytest.fixture(autouse=True)
def _no_live_peak_file(tmp_path, monkeypatch):
    """Tests must never write the running bots' data/state/peak_equity.json (Dec 20 2026: a test
    overwrote it with a fake 90,000 peak, which would have halted live trading)."""
    monkeypatch.delenv("FXBOT_ACCOUNT", raising=False)       # tests run as the plain single setup
    try:
        import run_live
    except Exception:
        return
    monkeypatch.setattr(run_live.DrawdownBreaker, "STATE", tmp_path / "peak_equity.json")
    from fxbot import daystart
    monkeypatch.setattr(daystart, "STATE", tmp_path / "day_start.json")
