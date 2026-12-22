---
name: whatsup
description: Daily catch-up for MoneyPrinter2 - what happened today (code, bots, trades, errors), where things stand, and what's next. Use when the user says "whats up", "what happened today", "catch me up", "status", or "where are we".
---

# What's up — daily catch-up

The user wants a plain-English briefing on the project. This is **read-only**: don't
restart bots, edit files, or touch trades/MT5/settings while gathering it.

Use today's date (YYYYMMDD for log names). If the user gives a period ("this week",
"since Friday"), cover that instead of just today.

## 1. Gather (run these in parallel where you can)

- **Code changes:** `git log --since=midnight --stat --format="%h %ad %s" --date=format:%H:%M`
  plus `git status --short` for anything uncommitted or unpushed (`git log origin/main..main --oneline`).
- **Bots running?** Check for running `run_live.py` processes
  (PowerShell: `Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Select ProcessId, CommandLine`).
- **Today's journal:** `logs/journal_<today>.log` — bot starts/stops, trades, STATUS lines, NEWS, errors.
- **Live bot logs:** `logs/live_*_<today>.log` — grep for `ERROR|Traceback|Exception|WARN|filled|closed|opened|SL|TP`.
- **Telegram control:** tail of `logs/telegram_control.log` for commands/alerts today.
- **Account:** latest `equity=` value today vs. the first one today (and vs. yesterday's last, if available).
- **Research:** recent entries at the bottom of `docs/RESEARCH_LOG.md`, and any files in
  `results/` modified today.
- **Memory:** skim the project memory index for ongoing goals or open threads.

## 2. Report

Keep it short, scannable, and in plain English (the user isn't reading code). Use this shape:

**TL;DR** — one or two sentences: is everything healthy, and the single most important thing.

**Bots & account** — which bots are running (demo/live), trades opened/closed today with
P&L, equity change today, anything a bot is waiting for (e.g. "Gold: buy above 3853").

**What changed today** — commits in plain words (what it does for the user, not file names).
Flag anything uncommitted or not pushed.

**Problems** — errors, crashes, restarts, disconnects. Say "none" if none. For each: what
happened, whether it's still happening, whether it matters.

**Progress** — where the bigger project stands (research results, backtests, features
finished vs. still in flight).

**Next steps** — 3-5 concrete suggestions, most important first. Mark which ones need the
user's decision vs. ones you could just do.

If something couldn't be checked (log missing, MT5 not reachable), say so instead of guessing.
