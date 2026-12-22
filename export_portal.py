"""Export what the bots are doing for the Bot Portal dashboard (read-only).

Writes results/portal/:
  account.csv  one row: balance, equity, open P/L, bots running
  bots.csv     one row per market: running?, latest status line, open trade
  trades.csv   every bot trade from MT5 history: entry, stop, target, exit, P/L, R, and why
  bars.csv     price candles around each trade (for the trade charts)
  equity.csv   daily account equity (from the DAILY SUMMARY lines) plus the live value
  events.csv   the latest journal events (orders, closes, skips, errors)

Read-only: it attaches to the demo terminal like run_report.py does and never sends an order.
Usage: venv\\Scripts\\python.exe export_portal.py [--days 60]
"""
import argparse
import csv
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from fxbot import account
from fxbot import portal_english as english
from fxbot.data import server_ts_to_utc
from fxbot.narrate import REASON_WHY, TAG_WHY

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results" / "portal"
PAIRS = ["EURUSD", "GBPUSD", "XAUUSD", "USDJPY", "SPX500"]
LOCAL_TZ = "America/New_York"          # the bots' log clocks
DIGITS = {"EURUSD": 5, "GBPUSD": 5, "XAUUSD": 2, "USDJPY": 3, "SPX500": 1}

JLINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (\S+)\s+(\S+(?: ERROR)?)\s+(.*)$")
FILLED = re.compile(r"\[([^\]]+)\] Order filled: ticket=(\d+)")
ORDER = re.compile(r"\[([^\]]+)\] ORDER (BUY|SELL) .*spread=([\d.]+)")
WANTS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ INFO (\S+) wants to (BUY|SELL) (\S+?): (.*)$")
SIZE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ INFO Trade size: (.*)$")
DAILY = re.compile(r"DAILY SUMMARY \S+ (\d{4}-\d\d-\d\d): .*account equity ([\d.]+)")
EXTRA_WHY = {
    "vbo_short": "price broke down out of its recent volatility band (volatility breakout)",
    "vbo_long": "price broke up out of its recent volatility band (volatility breakout)",
}
STRATEGY_OF_TAG = {"short_break": "London", "long_break": "London", "sweep_": "London",
                   "dpb_": "Pullback", "vbo_": "Breakout", "ibs_": "IBS", "trend_": "Trend"}
EXIT_WORDS = {"sl": "the stop was hit", "tp": "the target was hit", "so": "stop-out (margin)"}


def local_to_utc(s):
    return pd.Timestamp(s).tz_localize(LOCAL_TZ).tz_convert("UTC")


def iso(ts):
    return None if ts is None or pd.isna(ts) else pd.Timestamp(ts).strftime("%Y-%m-%dT%H:%M:%SZ")


def journal_lines(days):
    out = []
    since = datetime.now() - timedelta(days=days)
    for f in sorted((ROOT / "logs").glob("journal_*.log")):
        try:
            if datetime.strptime(f.stem.split("_")[1], "%Y%m%d") < since - timedelta(days=1):
                continue
        except ValueError:
            continue
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = JLINE.match(line)
            if m:
                out.append(m.groups())
    return out


def narration(days):
    """'X wants to BUY/SELL PAIR: why' and 'Trade size: ...' lines from the bots' own logs."""
    wants, sizes = [], []
    since = datetime.now() - timedelta(days=days + 20)   # a log file is named by its start date
    for f in (ROOT / "logs").glob("live_*.log"):
        try:
            if datetime.strptime(f.stem.rsplit("_", 1)[1], "%Y%m%d") < since:
                continue
        except ValueError:
            continue
        pair = f.stem.split("_")[1]
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = WANTS.match(line)
            if m:
                wants.append((pd.Timestamp(m[1]), m[4].rstrip(".").upper(), m[2], m[3], m[5].strip()))
                continue
            m = SIZE.match(line)
            if m:
                sizes.append((pd.Timestamp(m[1]), pair, m[2].strip()))
    return wants, sizes


def nearest_before(rows, pair, t, key=1, window=timedelta(minutes=10)):
    best = None
    for r in rows:
        if r[key] == pair and t - window <= r[0] <= t + timedelta(seconds=30):
            if best is None or r[0] > best[0]:
                best = r
    return best


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    args = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)

    jl = journal_lines(args.days)
    wants, sizes = narration(args.days)

    # what the journal knows per ticket: strategy name, entry time (local), spread, setup status
    by_ticket, last_order = {}, {}
    last_status = {}
    status_at_entry = {}
    for stamp, mkt, label, text in jl:
        if label == "STATUS":
            last_status[mkt] = (stamp, text)
            sm = re.match(r"\[([^\]]+)\] (\w[\w ]*?):", text)
            if sm:
                last_status.setdefault((mkt, sm[1]), {})[sm[2]] = text
        m = ORDER.search(text)
        if m:
            last_order[mkt] = (m[1], m[3])
        m = FILLED.search(text)
        if m:
            strat, spread = last_order.get(mkt, (m[1], ""))
            by_ticket[int(m[2])] = dict(strategy=m[1], opened_local=stamp, spread=spread, market=mkt)
            status_at_entry[int(m[2])] = dict(last_status.get((mkt, m[1]), {}))

    import MetaTrader5 as mt5
    if not account.initialize(mt5, "demo"):
        print("MetaTrader not reachable:", mt5.last_error(), file=sys.stderr)
        return 2
    try:
        acct = mt5.account_info()
        try:
            manual = set(json.loads((account.state_dir("demo") / "manual_tickets.json").read_text()))
        except Exception:
            manual = set()

        now = datetime.now(timezone.utc)
        deals = mt5.history_deals_get(now - timedelta(days=args.days + 30), now + timedelta(days=2)) or []
        pos = {}
        for d in deals:
            if d.entry == 0 and (d.magic == 0 and d.position_id not in by_ticket):
                continue                                   # not a bot trade
            if not d.symbol:
                continue
            p = pos.setdefault(d.position_id, {"exits": []})
            if d.entry == 0:
                p.update(t_in=d.time, p_in=d.price, side=d.type, vol=d.volume, tag=d.comment,
                         symbol=d.symbol, magic=d.magic, cost=d.commission)
            elif d.entry in (1, 3):
                p["exits"].append((d.time, d.price, d.profit + d.commission + d.swap, d.comment, d.volume))
        open_now = {q.ticket: q for q in (mt5.positions_get() or [])}

        # account balance just before each closing deal (for % returns): replay every deal ever
        all_deals = sorted(mt5.history_deals_get(datetime(2015, 1, 1), now + timedelta(days=2)) or [],
                           key=lambda d: (d.time_msc, d.ticket))
        bal, bal_before_close, deposits = 0.0, {}, []
        for d in all_deals:
            delta = d.profit + d.commission + d.swap + getattr(d, "fee", 0.0)
            if d.type == 2:                                    # balance operation (deposit / withdrawal)
                deposits.append(dict(at=iso(server_ts_to_utc([d.time])[0]), amount=round(d.profit, 2)))
            elif d.entry in (1, 3) and d.position_id not in bal_before_close:
                bal_before_close[d.position_id] = bal
            bal += delta

        trades, bars = [], []
        for pid, p in sorted(pos.items(), key=lambda kv: kv[1].get("t_in", 0)):
            if "t_in" not in p or str(p.get("tag", "")).startswith("test_"):
                continue
            pair = p["symbol"].rstrip(".")
            dg = DIGITS.get(pair, 5)
            rnd = lambda x, dg=dg: round(x, dg) if x else None
            info = by_ticket.get(pid, {})
            sl = tp = 0.0
            for o in sorted(mt5.history_orders_get(position=pid) or [], key=lambda o: o.time_setup):
                if o.sl or o.tp:
                    sl, tp = o.sl, o.tp
                    break
            q = open_now.get(pid)
            cur_sl = q.sl if q else None
            if not sl and q:
                sl, tp = q.sl, q.tp
            t_in = server_ts_to_utc([p["t_in"]])[0]
            if info.get("opened_local"):
                t_in = local_to_utc(info["opened_local"])
            side = "BUY" if p["side"] == 0 else "SELL"
            sgn = 1 if side == "BUY" else -1
            row = dict(ticket=str(pid), pair=pair, strategy=info.get("strategy") or p["tag"] or "?",
                       side=side, lots=round(p["vol"], 2), opened=iso(t_in), entry=rnd(p["p_in"]),
                       stop=rnd(sl), target=rnd(tp), spread_pips=info.get("spread") or None,
                       hand_managed="yes" if pid in manual else "no")
            # why it entered
            w = nearest_before(wants, pair, t_in.tz_convert(LOCAL_TZ).tz_localize(None), key=2) \
                if info.get("opened_local") else None
            why = (w[4] if w else None) or ""
            why = (EXTRA_WHY.get(why) or EXTRA_WHY.get(p["tag"]) or (why if " " in why else None)
                   or TAG_WHY.get(p["tag"]) or p["tag"] or "")
            if why and not why.endswith("."):
                why += "."
            row["why_entry"] = why[0].upper() + why[1:] if why else ""
            subs = status_at_entry.get(pid, {})
            want = "Sweep" if "faked" in why else "Breakout" if "overnight range" in why else None
            row["setup"] = subs.get(want) or (next(iter(subs.values())) if len(subs) == 1 else "")
            for k, name in STRATEGY_OF_TAG.items():
                if row["strategy"].startswith(k):
                    row["strategy"] = name
            s = nearest_before(sizes, pair, t_in.tz_convert(LOCAL_TZ).tz_localize(None), window=timedelta(minutes=2)) \
                if info.get("opened_local") else None
            row["sizing"] = s[2] if s else ""
            risk = abs(p["p_in"] - sl) if sl else 0
            if p["exits"] and not q:
                t_out = server_ts_to_utc([max(x[0] for x in p["exits"])])[0]
                vol = sum(x[4] for x in p["exits"]) or 1
                p_out = sum(x[1] * x[4] for x in p["exits"]) / vol
                pnl = sum(x[2] for x in p["exits"]) + (p.get("cost") or 0)
                c = (p["exits"][-1][3] or "").strip()
                key = c.split()[0].lower().strip("[]") if c else ""
                why_exit = REASON_WHY.get(c) or EXIT_WORDS.get(key) or (c or "closed by the bot")
                if pid in manual:
                    why_exit = "closed while hand-managed (" + (EXIT_WORDS.get(key) or c or "by hand") + ")"
                row["balance_before"] = round(bal_before_close[pid], 2) if pid in bal_before_close else None
                row.update(status="closed", closed=iso(t_out), exit=rnd(p_out), pnl=round(pnl, 2),
                           r=round((p_out - p["p_in"]) * sgn / risk, 2) if risk else None,
                           why_exit=why_exit[0].upper() + why_exit[1:])
            else:
                t_out = pd.Timestamp(now)
                price = q.price_current if q else None
                row.update(status="open", closed=None, exit=rnd(price), pnl=round(q.profit + q.swap, 2) if q else None,
                           r=round((price - p["p_in"]) * sgn / risk, 2) if (risk and price) else None,
                           why_exit="", current_stop=rnd(cur_sl))
            row.setdefault("current_stop", cur_sl)
            # plain-English versions for the portal (never raise)
            row["entry_en"] = english.explain_entry(row["strategy"], pair, side, row["why_entry"])
            row["setup_en"] = english.explain_setup(row["strategy"], pair, side, row["setup"]) if row["setup"] else ""
            row["sizing_en"] = english.explain_sizing(pair, row["sizing"]) if row["sizing"] else ""
            row["exit_en"] = (english.explain_exit(row["strategy"], row["why_exit"], row.get("pnl"), row.get("r"))
                              if row["status"] == "closed" else "")
            trades.append(row)

            # candles around the trade in three timeframes (the portal switches and zooms between them)
            for tf_name, tf, before, after, cap in (("15m", mt5.TIMEFRAME_M15, timedelta(days=2), timedelta(days=1), 420),
                                                    ("1h", mt5.TIMEFRAME_H1, timedelta(days=8), timedelta(days=3), 420),
                                                    ("4h", mt5.TIMEFRAME_H4, timedelta(days=30), timedelta(days=8), 420)):
                lo_t = t_in - before
                hi_t = min(t_out + after, pd.Timestamp(now) + pd.Timedelta(hours=1))
                # MT5 range args are server-clock times; ask a little wider and trim in UTC
                rates = mt5.copy_rates_range(p["symbol"], tf, (lo_t - pd.Timedelta(hours=12)).to_pydatetime().replace(tzinfo=None),
                                             (hi_t + pd.Timedelta(hours=12)).to_pydatetime().replace(tzinfo=None))
                if rates is None or not len(rates):
                    continue
                ts = server_ts_to_utc(rates["time"])
                keep = [(t, r) for t, r in zip(ts, rates) if lo_t <= t <= hi_t]
                if len(keep) > cap:                         # keep the part around the trade
                    i_in = next((i for i, (t, _) in enumerate(keep) if t >= t_in), 0)
                    start = max(0, min(i_in - cap // 3, len(keep) - cap))
                    keep = keep[start:start + cap]
                for t, r in keep:
                    bars.append(dict(ticket=str(pid), tf=tf_name, t=iso(t), o=rnd(float(r["open"])), h=rnd(float(r["high"])),
                                     l=rnd(float(r["low"])), c=rnd(float(r["close"]))))

        # bots
        bots = []
        for pair in PAIRS:
            st = last_status.get(pair)
            last_evt = next((x for x in reversed(jl) if x[1] == pair), None)
            op = next((t for t in trades if t["pair"] == pair and t["status"] == "open"), None)
            sm = re.match(r"\[([^\]]+)\]", st[1]) if st else None
            status_en = english.explain_setup(sm[1] if sm else "", pair, "", st[1]) if st else ""
            bots.append(dict(pair=pair, running="yes" if account.bot_running(pair, "demo") else "no",
                             status=st[1] if st else "", status_en=status_en, status_at=iso(local_to_utc(st[0])) if st else None,
                             last_event=(last_evt[2] + ": " + last_evt[3]) if last_evt else "",
                             last_event_at=iso(local_to_utc(last_evt[0])) if last_evt else None,
                             open_trade=(f"{op['side']} {op['lots']} lots ({op['strategy']})" if op else "none"),
                             open_pnl=op["pnl"] if op else None))

        # equity
        eq = {}
        for stamp, mkt, label, text in jl:
            m = DAILY.search(text)
            if m:
                eq[m[1]] = float(m[2])
        eq_rows = [dict(date=d, equity=v, kind="daily close") for d, v in sorted(eq.items())]
        eq_rows.append(dict(date=now.strftime("%Y-%m-%d"), equity=round(acct.equity, 2), kind="now"))

        open_pl = sum(q.profit + q.swap for q in open_now.values())
        acct_row = dict(updated=iso(pd.Timestamp(now)), login=acct.login, currency=acct.currency,
                        balance=round(acct.balance, 2), equity=round(acct.equity, 2), open_pl=round(open_pl, 2),
                        open_positions=len(open_now),
                        margin_level=round(acct.margin_level, 0) if acct.margin else None,
                        bots_running=sum(b["running"] == "yes" for b in bots), bots_expected=len(PAIRS))
    finally:
        mt5.shutdown()

    events = [dict(at=iso(local_to_utc(s)), pair=m, kind=l, text=t) for s, m, l, t in jl if l != "STATUS"][-120:]

    def write(name, rows, cols=None):
        cols = cols or list(dict.fromkeys(k for r in rows for k in r))
        with open(OUT / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in rows:
                w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in cols})

    write("account.csv", [acct_row])
    write("bots.csv", bots)
    write("trades.csv", trades, ["ticket", "pair", "strategy", "side", "lots", "status", "opened", "entry", "stop",
                                 "target", "current_stop", "closed", "exit", "pnl", "r", "spread_pips",
                                 "why_entry", "setup", "sizing", "why_exit", "hand_managed", "balance_before",
                                 "entry_en", "setup_en", "sizing_en", "exit_en"])
    write("bars.csv", bars, ["ticket", "tf", "t", "o", "h", "l", "c"])
    write("equity.csv", eq_rows, ["date", "equity", "kind"])
    write("events.csv", events, ["at", "pair", "kind", "text"])
    print(f"portal export: {len(trades)} trades, {len(bars)} candles, {len(events)} events -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
