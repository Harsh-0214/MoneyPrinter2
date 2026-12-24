# MoneyPrinter2: an automatic trading bot

MoneyPrinter2 trades by itself on a **FOREX.com demo account** (practice money, 50,000 CAD)
through **MetaTrader 5**. It watches five markets around the clock, opens a trade when one of its
rules says "now", sends an automatic stop loss with every order, and closes the trade later.

> **Status (Dec 2026):** running on the demo account since Nov 2026, no real money. Live trades so
> far match the backtest within 0.02R on every trade both took. The plan is 2–3 months of demo
> before any decision about real money.

Easier reading, as PDFs in `docs/pdf/` (rebuild with `python docs/build_docs.py`):

| PDF | For |
|---|---|
| **MoneyPrinter2_Guide.pdf** (5 pages) | Anyone. Each strategy shown on a real backtest trade, results charts, safety rules. |
| **MoneyPrinter2_Manual.pdf** (2 pages) | Running it day to day: start/stop, Telegram, checks, key settings. |
| **MoneyPrinter2_Research.pdf** (2 pages) | What was tested, what made it in, why most ideas failed. |

Sources: `docs/GUIDE.md`, `docs/MANUAL.md`, `docs/RESEARCH_SUMMARY.md`. The charts are drawn from
`data/cache/` and `results/` by `docs/charts.py`.

---

## The basics

| Market | What it is | Strategies |
|---|---|---|
| **EURUSD** | euro in US dollars | London Sweep + London Breakout |
| **GBPUSD** | pound in US dollars | London Sweep + London Breakout, daily dip-buy |
| **XAUUSD** | gold in US dollars | two trend followers (55-day and 20-day), each with an add-on, buy-only |
| **USDJPY** | US dollar in Japanese yen | volatility breakout |

- **London Sweep / Breakout:** overnight, EURUSD and GBPUSD sit in a quiet range. When London
  opens, price often breaks out and keeps going (Breakout), or fakes past the range and snaps back
  (Sweep). Exits by 16:00 / 20:00 London.
- **GBPUSD dip-buy:** in a long uptrend, buy a sharp 1–3 day drop and sell the bounce (up to 10 days).
  Mirrored (sell a sharp rally) in a downtrend.
- **Gold trend:** buy when gold makes a new 55-day (or 20-day) high and hold for weeks with a
  trailing stop. Once a trade is +0.5R up, a second position is added. Gold shorts lost in every test.
- **USDJPY breakout:** if the price moves 0.9× yesterday's range away from today's open between
  05:00 and 12:00 London, follow it until 21:00.

About **10 trades a month** in total. Quiet stretches are normal: two weeks with no trade
happened about 1% of the time in the tests (longest 25 days).

---

## What to expect

Whole-account backtest with today's settings (Dec 4 2026 "Aggressive max": 6% risk, compounding,
risk brake, real margin, all costs, 5 markets):

| Period | Average month | Worst drop from a peak |
|---|---|---|
| 2021–2023 | +8.2% | −25.0% |
| 2024–2025 | +9.5% | −27.4% |
| 2026 (Jan–Nov) | +15.0% | −15.9% |

Reshuffling the 2021–25 trades 1,000 ways: typical +7.2% a month, unlucky (1 in 10) +5.8%,
a 1-in-100 worst drop of −31% and the deepest −32%. From $5,000 (minimum lot sizes modelled):
2021–23 → $83.5k, 2024–25 → $47.8k, 2026 → $23.1k (`research/run_small_account.py`).

- **These drops count closed trades only.** With open trades counted, one continuous 2021-26 run with the
  live brake gives +8.9% a month and a worst drop of −29.7% (`research/run_brake_basis.py`).
- **Plan on about half the test numbers.** Real fills, delays and market changes are messier than the past.
- **Drops of 20–30% from the peak will happen.** That is normal for this system, not a sign it is broken.
- **About half of all trades lose.** It makes money because winners are bigger than losers.
- **Gold and USDJPY make most of the profit**, and which one leads changes: USDJPY in 2021–23,
  gold in 2024–25 (about 2/3 of the R won), both in 2026.

---

## How it protects the money

- **Every order carries its stop loss** at the broker, so a crash or power cut still leaves it protected.
- **Risk profile** (`risk_profile:` in config.yaml, `python set_profile.py`, Telegram `/profile`): classic,
  sweet80, aggressive or aggressive_max (in use). The numbers below are aggressive_max.
- **6% of the account at risk per trade** (S&P 500: 3%) if the stop is hit.
- **Risk brake:** 12% below the peak, trades shrink to 3% risk; 20% below, to 1.5%; 25% below, to 0.75%.
  It counts closed trades only (`live.brake_basis`).
- **Emergency stop:** 40% below the peak, open trades included, no new trades at all (never reached in 1,000 reshuffles).
- **Total open risk** across all bots is capped at 25%, and margin use at 85% of equity. Margin is
  checked when a trade opens; if every open trade hit its stop at once the margin level could fall to
  ~88%, below FOREX.com's 100% stop-out.
- **No new trades** 30 minutes either side of big news, or when the spread is over 2.5× normal.
- **Daily loss limit:** no new trades for the rest of the day after a 9% loss.
- **Deposit or withdraw any time.** Trades are sized on the real equity, so they grow and shrink with
  it. The peak and the day's start are rescaled with each deposit/withdrawal, so moving money never
  counts as a gain or a loss for the limits above; overnight financing and dividends still do
  (`fxbot/cashflow.py`). The peak belongs to one MT5 account: logging into another starts a new one.
- **Real money is blocked** unless turned on twice (`--allow-live` and `live.allow_live: true`).

---

## Using it day to day

| I want to... | Do this |
|---|---|
| **Start the bots** | Double-click `start_bots.bat`. It opens MetaTrader, one window per market (5) and the Telegram listener. |
| **Stop the bots** | Double-click `stop_bots.bat`. Open trades stay open; their stops still protect them. |
| **See what a bot is thinking** | Its window explains itself in plain sentences ("waiting for...", "wants to BUY because..."). |
| **See why it didn't trade** | Lines like `GBPUSD London did not trade: price broke above the overnight range, but the 50-day trend is DOWN, so it only sells today.` |
| **Use my phone** | Telegram: `/status`, `/startbots`, `/stopbots` (asks to confirm), `/restart`. Trades, skips and daily summaries arrive as messages. One-time setup: `python setup_telegram.py` (token from @BotFather in `.env`). |
| **See it on the charts** | Attach the **FxbotOverlay** indicator in MetaTrader: ranges, levels, stops, targets, upcoming news. |
| **Today's events, all markets** | `logs/journal_<date>.log` |
| **Check results vs the tests** | `python run_report.py` |
| **Weekly check (automatic)** | Saturday 08:00 (Task Scheduler "MoneyPrinter2 fidelity"), `run_fidelity.py` re-runs the backtest over the past week and sends a trade-by-trade MATCH / MISSED list to Telegram. |

MetaTrader must stay open and logged in (save the password), with **Algo Trading** on.

**Golden rule:** don't change settings after a few losing trades or a quiet week. Changing rules
over a short bad stretch is the most common way people break a working system.

### Before using real money

1. Let the demo run **2–3 months**, and check `run_report.py` / the weekly check every few weeks.
2. If live matches the tests, start with **an amount you could lose 30% of without it hurting**.
3. Keep long-term savings in ordinary index funds. Treat the bot as a side bet.

---

## What was tried and didn't work

Hundreds of ideas were tested the same strict way (all costs, rules fixed before testing, checked
on years not used to design them). Only the strategies above passed. Rejected, among others:

- The live strategies on other markets: stock indexes, silver, oil, 17 more currency pairs, commodities.
- Calendar patterns, opening-range breakouts, news trading, weekend gaps, carry trade, COT positioning.
- **Stochastic oscillator** (190+ settings and 6 published variants): every one lost after costs.
- **Box methods** (previous-day box, Darvas boxes), time-of-day, currency trend and value: 0 of 82 passed.
  Darvas on USDJPY for the whole account: 0 of 18.
- **Smart exits** for the intraday strategies (lock in profit, stall, reversal, RSI, take half at 1R):
  1 of 54 passed, which is what chance gives.
- **Gold sized by volatility** (smaller or skipped entries when gold is wild): skipping lost profit
  on 2018–20 data; upsizing quiet entries helped a little but adds risk to the market that already
  carries the account.
- Big US stocks, smart-money-concept patterns (FVG, CRT, order blocks), indicator scalping.

Every test: `docs/RESEARCH_LOG.md` (older: `docs/RESEARCH_HISTORY.md`). The research scripts were
removed from the folder on Dec 3 2026; they are in git history (`git checkout 7fcaa54 -- <file>`).

---

## Words you'll see

| Word | Meaning |
|---|---|
| **Long / short** | A trade that profits if the price rises / falls. |
| **Stop loss** | The automatic exit that limits a trade's loss. |
| **Target** | An automatic exit that locks in a profit. |
| **Breakeven** | Moving the stop to the entry price once in profit, so the trade can't lose. |
| **R** | The amount a trade risks. +2R = made twice the risk; −1R = stop hit. |
| **Pip** | A small price step in currencies (0.0001 for EURUSD, 0.01 for USDJPY). |
| **Spread** | The gap between buy and sell price: the broker's fee on each trade. |
| **Margin / leverage** | Deposit the broker holds while a trade is open / trading a position bigger than your cash. |
| **CFD** | A contract that pays the price change without owning the real thing. |
| **Drawdown** | How far the account has fallen from its highest point. |
| **Backtest** | Running the rules on past prices to see how they would have done. |
| **Magic number** | The label on each trade saying which strategy opened it. |

---
---

# Technical reference

## Strategies and settings

| Market bot | Strategy | Candles | Trades/yr | Risk | Magic | When |
|---|---|---|---|---|---|---|
| **EURUSD** | London Sweep + Breakout, 50-day trend filter | 15 min | ~20 | 6% | 12345 | entries 08:00–11:00 London; exits 16:00 (Sweep) / 20:00 (Breakout) |
| **GBPUSD** | London Sweep + Breakout (SMT partner: EURUSD) | 5 min | ~38 | 6% | 12346 | same |
| | Daily pullback (RSI-2, 200-day trend) | 1 h | ~13 | 6% | 12446 | decides daily, holds 1–10 days |
| **XAUUSD** | Trend, 55-day breakout, buy-only | 1 h | ~5 | 6% | 12347 | decides daily, holds weeks |
| | Trend, 20-day breakout, buy-only | 1 h | ~6 | 6% | 12447 | same |
| | Add-on to the 55-day trend at +0.5R | 1 h | ~4 | 6% | 12547 | same |
| | Add-on to the 20-day trend at +0.5R | 1 h | ~4 | 6% | 12647 | same |
| **USDJPY** | Volatility breakout (open ± 0.9 × yesterday's range), both directions, second try after a stop-out | 15 min | ~30 | 6% | 12348 | entries 05:00–12:00 London, exit 21:00 |
| **SPX500** | S&P 500 IBS dip-buy: buy at 16:00 NY when the day closed in its bottom 20%, sell above the previous high or after 5 days | 1 h | ~45 | 3% | 12349 | decides daily; off Dec 3, back Dec 4 2026 |

In `config.yaml`, a market's main strategies are its `pairs:` entry and each extra strategy is a
`sleeves:` item under it (magic + 100 × sleeve number). A pair can override the global risk.
SPX500 (magic 12349) is back on since Dec 4 2026.

### How a bot picks between strategies

Every candle, each morning strategy scores its own setup. The highest score takes the one trade
slot per pair per day (`fxbot.backtest.route_morning`, used by both the backtest and the live bot):
Sweep 100–130, Breakout 60–77. The daily strategies (pullback, gold, USDJPY) have their own slots,
so several can hold trades at once.

### London Sweep (score 100–130)
- Asian range 00:00–08:00 London. Between 08:00 and 10:30, price spikes 1–15 pips past a range
  edge, then a candle closes back through the last swing point (break of structure): enter against the spike.
- **SMT filter:** only if the partner pair (EUR ↔ GBP) did *not* sweep too.
- Stop beyond the spike + 1 pip (max 25 pips); target the far side of the range, only if ≥ 1.5R.
- Breakeven at +1R, exit 16:00, no Mondays.

### London Breakout (score 60–77)
- Asian range 22–80 pips. A close beyond the range between 08:00 and 10:30 is noted; at 10:30 – 11:00,
  if price is still outside (and less than 15 pips past), enter.
- Only in the direction of the 50-day trend. Stop: the far side of the range. Target 2R,
  breakeven at +1R, exit 20:00, no Mondays.

### GBPUSD daily pullback
- Uptrend (close above its 200-day average): buy when the 2-day RSI drops below 10.
  Downtrend: sell when it rises above 90.
- Exit when the close crosses back over the 5-day average, or after 10 days. Stop 1.5 × daily ATR(20).

### Gold trend (55/20 and fast 20/10)
- Buy when the daily close beats the highest high of the last 55 (20) days. Buy-only.
- Stop 2 × daily ATR(20) below entry, trailing 2 × ATR behind the best price; exit on a close below
  the 20-day (10-day) low. Replays ~120 days at startup to rebuild the channel.
- **Add-ons:** once the main trade is +0.5R, a second position with its stop at the main entry.

### USDJPY volatility breakout
- Buy at today's open + 0.9 × yesterday's range, sell at the open − 0.9 × range, entries 05:00–12:00
  London, no trend filter, no Mondays.
- Stop 0.5 × yesterday's range, breakeven at +1R, no target, exit 21:00. One second try if the first
  is stopped out and price breaks out again the same day.

### Position sizing and limits
- `units = equity × risk% / (stop distance × USD→CAD)`, sized on the real equity (`live.equity_cap: null`),
  converted with MT5's own rate. Gold units are ounces.
- Risk brake `live.risk_brake` [12→3%, 20→1.5%, 25→0.75%] on closed trades (`live.brake_basis`), circuit breaker `live.max_drawdown_pct` 40
  (peak in `data/state/peak_equity.json`; delete to resume after investigating).
- `live.max_open_risk_pct` 25 (stops at or past entry count as zero), `live.max_margin_used_pct` 85
  (broker margin: FX 5%, gold 22%), `risk.max_daily_loss_pct` 9 (day start kept in
  `data/state/day_start.json`, so a restart does not reset it), `risk.max_leverage` 20,
  `live.max_spread_mult` 2.5, news blackout ±30 min.
- The numbers in this list are the `aggressive_max` profile's; other profiles are in `config.yaml`.
- USDJPY trades are often capped near 2.4% risk by the leverage and margin limits (the backtest models this).

## Setup from a fresh clone
```
git clone https://github.com/Harsh-0214/MoneyPrinter2.git
cd MoneyPrinter2
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          # MT5 login, password, server, terminal path, Telegram token
python -m pytest -q             # 139 tests
```

## Data
- **histdata.com M1** (backtests 2021–25): yearly CSVs in `data/histdata/<SYMBOL>/`, then
  `python combine_histdata.py --symbol EURUSD` (and GBPUSD, XAUUSD, USDJPY) → `data/<SYMBOL>_M1_histdata.csv`.
- **Broker history:** `python fetch_mt5_h1.py` → `data/mt5/`; `python fetch_mt5_data.py` for M1/M5.
  `python check_weekly_open.py` checks the weekly open times.
- **News calendar (backtests):** `python build_news_calendar.py` → `data/news/high_impact_2021_2025.csv`
  (NFP, US CPI, FOMC, ECB, BoE, UK CPI, Eurozone flash CPI). Live bots read the Forex Factory weekly
  calendar every 4 hours (cached in `data/news/`).

## Backtests
```
python run_backtest.py            # one market, writes results/trades.csv and equity.png
python run_validate.py            # walk-forward + per-year + robustness grid (caches bars in data/cache/)
python run_portfolio.py           # every live strategy on one account: compounding, brake, margin, Monte Carlo
python run_oos_mt5.py             # the live portfolio on 2026 broker data
python run_report.py              # demo trades vs backtest expectations
python run_fidelity.py --days 7   # each live trade vs the backtest on the same candles (--telegram)
```

## Run live (demo)
```
start_bots.bat                                       # MT5 + one bot per market + Telegram listener
stop_bots.bat                                        # stop the bots (positions are left alone)
run_forever.bat GBPUSD                               # one market, restarts 60 s after any crash
python run_live.py --pair XAUUSD --dry-run           # one bot, log only
python run_live.py --pair GBPUSD --sleeve pullback   # one strategy only (testing)
```
- Each market bot runs all its strategies in one loop, exactly like the backtest. Only closed
  candles are used; missed candles are caught up; after a restart or reconnect each strategy
  replays today (or `warmup_days` for daily strategies).
- A second copy for the same market refuses to start, so trades can't be doubled.
- Logs: `logs/live_<PAIR>_<date>.log` (tagged `[London]`, `[Pullback]`, `[Trend 55d]`, ...),
  `logs/journal_<date>.log` (important events, all markets), `logs/fidelity.log`, `logs/telegram_control.log`.
- Stall watchdog: no new candles for 20 min while the market is open (3 h for hourly) → reconnect.
- Closes positions by ticket (required on a hedging account).

### Demo and live side by side
`config.yaml` → `accounts` lists each account (`fxbot/account.py`). `start_bots.bat` and Telegram
`/startbots` start a full set of market bots for every account with `enabled: true`. Each set:
- uses **its own MetaTrader installation** (`terminal`), because one MT5 holds one login;
- trades only the account number in `login`. If its terminal shows another account, it logs
  `WRONG ACCOUNT` and stops (exit 3, no restart), so one account is never traded by two sets;
- keeps its own folders: `data/state/<dir>` and `logs/<dir>` (demo: `""`, the original ones);
- labels Telegram messages and windows `DEMO` / `LIVE`; `/status` shows each account separately.
- Real money needs `real_money: true` on that account **and** `live.allow_live: true`.
- Chart overlay files carry the account number (`fxbot_<LOGIN>_<SYMBOL>.txt`, FxbotOverlay v1.50),
  because every MT5 on the PC shares the Common folder.

To add the live account: install MT5 a second time into `C:\Program Files\MetaTrader 5 Live`
(installer → Settings → folder), log it into the live account with "save password", copy and
compile `mt5/FxbotOverlay.mq5` into its `MQL5\Indicators`, then set `accounts.live.login`,
`accounts.live.enabled: true` and `live.allow_live: true`, and run `start_bots.bat`.
Reports for one account: `set FXBOT_ACCOUNT=live` before `run_report.py` / `run_fidelity.py`.

## Simulator assumptions (deliberately pessimistic)
- Signals fill at the next candle's open; buys pay the ask; the spread widens to 3 pips at the NY rollover.
- Stops fill with slippage, or at the open if price gaps through. Stop and target in the same candle: the stop counts.
- Overnight swap at the 17:00 New York rollover (triple on Wednesday): gold longs −6.5%/yr.

## Project layout
```
config.yaml               every setting
run_live.py               the live/demo bot (one per market)
start_bots.bat / stop_bots.bat / run_forever.bat / run_fidelity_weekly.bat
telegram_control.py       phone commands (/status /startbots /stopbots /restart)
setup_telegram.py         one-time Telegram setup
run_report.py             demo results vs backtest expectations
run_fidelity.py           weekly live-vs-backtest check
run_backtest.py / run_validate.py / run_portfolio.py / run_oos_mt5.py   backtests
fetch_mt5_data.py / fetch_mt5_h1.py / combine_histdata.py / check_weekly_open.py / build_news_calendar.py   data
fxbot/
  backtest.py             engine, route_morning(), metrics
  data.py risk.py news.py notify.py narrate.py overlay.py streaks.py journal.py
  brokers/                sim_broker.py (backtest) mt5_broker.py (live)
  strategies/             london_sweep, london_breakout, trend_follow (gold), daily_patterns
                          (pullback, USDJPY breakout); the others were tested and are unused
mt5/FxbotOverlay.mq5      chart indicator
docs/                     GUIDE.md, MANUAL.md, RESEARCH_SUMMARY.md (PDF sources), build_docs.py, charts.py,
                          pdf/, and the full RESEARCH_LOG.md + RESEARCH_HISTORY.md
tests/                    139 unit tests
results/                  live_trades.csv, fidelity_*.csv, expected_stats.json, cached backtest trades
```
