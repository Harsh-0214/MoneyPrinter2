from datetime import date

import numpy as np
import pandas as pd

from fxbot import overlay_history as oh
from fxbot.data import utc_to_server_epoch


def test_trade_rows_closed_trade_has_boxes_line_and_result():
    p = dict(t_in=1000, p_in=1.29251, side=-1, sl=1.29690, tp=1.28373, tag="short_break", magic=7,
             t_out=5000, p_out=1.29692, pnl=-1962.76, why="[sl 1.29690]")
    rows = oh.trade_rows([p], {7: "London"}, digits=5)
    kinds = [r.split("|")[0] for r in rows]
    assert kinds.count("BOX") == 2 and "TEXT" in kinds
    stop_box = next(r for r in rows if "stop" in r)
    assert stop_box.startswith("BOX|1000|1.29251|5000|1.29690|")
    text = next(r for r in rows if r.startswith("TEXT"))
    assert "SELL London short_break @ 1.29251" in text and "-1.00R" in text and "-1,963" in text


def test_trade_rows_open_trade_runs_to_now():
    p = dict(t_in=1000, p_in=160.0, side=1, sl=159.5, tp=0.0, tag="vbo_long", magic=1, exits=[])
    rows = oh.trade_rows([p], {}, now_server=9000, digits=3)
    assert any(r.startswith("BOX|1000|160.000|9000|159.500|") for r in rows)
    assert not any("target" in r for r in rows)            # no target set -> no green box
    assert rows[-1].endswith("(open)")


def test_day_rows_draws_day_start_and_levels_for_past_days_only():
    snaps = {date(2026, 12, 3): {"lines": {("50-day average", 1.3): ("silver", "dot")}, "boxes": []},
             date(2026, 12, 4): {"lines": {("50-day average", 1.31): ("silver", "dot")}, "boxes": []}}
    rows = oh.day_rows(snaps, today=date(2026, 12, 4))
    assert sum(r.startswith("VLINE") for r in rows) == 2      # both days get a start line
    segs = [r for r in rows if r.startswith("SEG")]
    assert len(segs) == 1 and "|1.30000|" in segs[0]          # today's levels are the live overlay's job
    t0 = utc_to_server_epoch(oh.london_day_start(date(2026, 12, 3)))
    assert segs[0].startswith(f"SEG|{t0}|")


class _Stub:
    """Remembers the latest bar's close and shows it as a level."""

    def __init__(self):
        self.last = None

    def describe(self, local_min=None):
        return {"lines": [{"price": self.last, "label": "last close", "color": "white"}], "boxes": []}


def test_day_snapshots_one_entry_per_weekday():
    idx = pd.date_range("2026-11-30", "2026-12-05 23:00", freq="1h", tz="UTC")   # Mon..Sat
    bars = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": np.arange(len(idx), dtype=float)},
                        index=idx)
    stub = _Stub()

    def route(strats, bar, day, lmin, broker, risk, fired, limit):
        stub.last = bar.close
        return fired

    class _Risk:
        def new_day(self, eq):
            pass

    snaps = oh.day_snapshots([stub], bars, route, _Risk(), days=3)
    assert list(snaps) == [date(2026, 12, 2), date(2026, 12, 3), date(2026, 12, 4)]
    assert all(s["lines"] for s in snaps.values())


def test_file_symbol_never_has_double_dots():
    from fxbot.overlay import file_symbol
    # MT5 refuses "fxbot_GBPUSD..txt" (contains ".."), so the broker's trailing dot is dropped
    assert file_symbol("GBPUSD.") == "GBPUSD"
    assert file_symbol("XAUUSD") == "XAUUSD"
    assert file_symbol("EUR.USD.x") == "EUR_USD_x"
    assert ".." not in f"fxbot_{file_symbol('USDJPY.')}.txt"
