# Research log

What was tested, how, and what was kept. Raw result files are in `results/` (not in git).
Method for every test: real spreads + slippage, histdata M1 2021-2025, and 2026 MT5 data
that no setting was ever tuned on. Strategy ideas are judged on 2021-23, then once on
2024-25 / 2026; a fix that only works on the data it was found on is rejected.

## Live portfolio (Dec 2026)

| Bot | Strategy | Candles | Notes |
|---|---|---|---|
| EURUSD | London Sweep + Breakout | 15 min | Breakout exits 20:00 London |
| GBPUSD | London Sweep + Breakout, daily RSI-2 pullback | 5 min / 1 h | Pullback stop 1.5x ATR |
| XAUUSD | Donchian trend 55d + 20d, each with a +0.5R add-on | 1 h | Trailing stops, no target, buy-only |
| USDJPY | Volatility breakout (Larry Williams), k 0.9, both directions | 15 min | Entries 05:00-12:00 London, breakeven at +1R, a second try after a same-day stop-out |

SPX500 (IBS) ran in dry-run Nov 18 - Dec 3 2026 and was removed to keep 4 markets.
Risk: 4% per trade on real equity (compounding), risk brake to 2% / 1% / 0.5% at -8% / -15% /
-20% from the peak, no new trades at -28%, open risk capped at 12%, margin use at 70%.
Whole-account sim (margin + brake), avg month / max DD: 2021-23 5.05% / -17.7%,
2024-25 7.03% / -20.6%, 2026 11.65% / -12.7%.

**Dec 3 2026 cleanup:** the research scripts named in this log (`run_*.py` other than the live and
backtest tools, `fetch_mt5_more/extra/stocks.py`, `fetch_cot.py`, `stochlab/`, ...) and their
`results/` files were removed from the folder. The code is in git history:
`git checkout 7fcaa54 -- <file>`.

## Kept (improved results on both periods)

- London Breakout exit 16:00 -> 20:00 (2021-25 +30% -> +45%, PF 1.30 -> 1.39).
- EURUSD London stack on 15-min candles (PF 1.30 -> 1.48; 2026 +2.8% -> +4.1%).
- USDJPY added (volatility breakout; all 96 grid settings profitable; -0.08 monthly
  correlation with the rest); entry window 05:00-12:00 (PF 1.58 -> 2.35).
- Gold add-on positions at +0.5R (avg month 3.9% -> 4.9%, same drawdown).
- Risk brake (no reshuffled 2021-25 path past -30%; flat 3% had 40% chance).
- Compounding on real equity.
- USDJPY breakout: a second try after a same-day stop-out (2021-25 PF 2.35 -> 2.52, +7.5R;
  2026 unchanged). 13 Nov 2026.

## Tested and rejected

| Idea | Result |
|---|---|
| Bigger targets (3R, 4R), trailing stops, no time exit (London) | All lower than 2R + 20:00 exit |
| "Let it run" target extension near the target | 2021-25 lower in all 10 variants (only 1 trade in 5 yrs ran past 2.2R) |
| Fixed targets on USDJPY breakout | Halved profit |
| 1-min / 30-min candles | Worse on every pair |
| Second trade per day (London) | Never fires before the cutoff; later cutoffs worse |
| Risk weighting per bot | Within noise; worse drawdowns |
| Min stop distance vs spread | Tight-stop trades ~0R, but portfolio unchanged: built, off |
| Proven strategies on the other 3 markets | None passed; 3 near-misses cut 2021-25 returns |
| Raschke (Turtle Soup, 80-20, Holy Grail), Crabel ID/NR4 | 80-20 lost everywhere; others too rare or negative in 2026 |
| DeMark TD9, Bollinger squeeze, Connors Double 7s, PTJ 200-day | None passed (2-3 of 5 years at best) |
| Original idea: USDJPY Tokyo-session continuation | PF 1.56 on 2021-23, PF 0.81 on 2024-25 -> noise |
| Protect open trades before major news (close / breakeven) | All 4 variants lower (+155-162% vs +172%), no drawdown gain |
| Regime filters / breakeven applied to ~190 failed strategy-market combos | Made the median worse; only variants of the live USDJPY breakout passed |
| Weekend gap fade (new idea, 5 markets x 8 settings) | 27 of 40 lose; the one winner is 1 setting on GBPUSD |
| Adding to USDJPY breakout winners (+0.5R / +1R add-on unit) | Strong 2021-25, lost every 2026 trade |
| Gold: 10-day trend sleeve, 1R / 1.5R add-ons, intraday entries | Alone fine; in the portfolio gold's margin crowds other trades out (10/5 sleeve: an option) |
| 28 more markets (metals, energy, softs, 7 indices, 17 FX crosses) x live strategies | 2 thin passes (China A50, UK oil trend); CHFJPY pullback failed on 2011-18 |
| London stack on AUD, CAD, CHF, NZD, EURGBP (broker 15-min, 4 years) | PF 0.24-1.28, none |

## Fresh review (12 Nov 2026)

- **Margin was modelled too kindly.** Measured with `mt5.order_calc_margin`: FX 5% of
  notional (20:1), **gold 22% (~4.5:1)**, US indices 10%. Older portfolio sims assumed 20:1
  for gold too. With real margin (`run_portfolio.py`), 3% risk: 2021-25 avg 4.65%/month
  (was 4.9), max DD -18.7%; 2026 6.5%/month (was 8.2), DD -10.5%. The live bot already uses
  real margin (MarginGuard), so it was the projections that were high, not the bot.
- **Risk level:** with the brake, more than 3% adds almost nothing (Monte Carlo median
  5.1 -> 5.3%/month at 3 -> 6%) because the brake and margin cap cut trades back. Without the
  brake, 6% risk: 2021-25 7.2%/month, DD -37%, 1-in-100 reshuffle -51%; median still ~6.4%
  because margin binds. **8%/month is not reachable with this portfolio at survivable risk.**
- **12 new markets** (`run_new_markets.py`, broker's own H1 feed 2019-2026, live settings
  unchanged): SPX500, NAS100, US30, GER40, UK100, JPN225, XAGUSD, US Oil, EUR/GBP/CAD/AUD-JPY.
  None passed (PF >= 1.15 on 2019-25, >= 5/7 years up, 2026 PF >= 1). Closest: US Oil trend
  20/10 PF 1.18 (too thin), NAS100 vol breakout PF 2.05 but 2026 negative, SPX500 pullback
  PF 1.20 at 4/7 years. Reference rows confirm the live edges on this independent feed
  (incl. 2019-20, never used before): gold trend 55/20 PF 3.26, 20/10 PF 2.58, USDJPY vol
  breakout PF 2.13.
- **Leave-one-out** (3% risk, real margin): every live unit adds return in at least 2 of
  2021-23 / 2024-25 / 2026. Nothing to cut.
- **Risk weighting retested with real margin:** gold + USDJPY at 4%, the rest 3%: avg month
  3.73 -> 4.22 (2021-23), 6.05 -> 6.11 (2024-25), 6.50 -> 7.03 (2026), DD -16.0/-18.7/-10.5
  -> -16.6/-20.5/-8.6. Higher return in all 3 periods but small and with deeper drawdowns
  in 2 of them (best of 4 variants tried): not applied, an option.
- Live bug fixed: MT5 sometimes returns no tick for a moment; `current_spread_pips`,
  `submit` and `close_position` now handle it instead of raising (3 crashes on 11 Nov).

## Calendar / flow effects (12 Nov 2026, `run_calendar_effects.py`) - none passed

| Idea | Result |
|---|---|
| Turn-of-month on 6 indices (last day to 3rd day), 2001-2026 | No better than any other 4-day hold, on every index |
| Overnight index drift (US close -> 09:00 NY), 2018-26 | Negative after costs on all 6 indices and gold |
| Pre-FOMC drift (24 h before the decision), 2019-26 | NAS100 +33 bp/event but from 2020 + 2022; 2025-26 ~0; best 5 removed: +13 bp. Decayed |
| Gold "Asian session" rise | Positive every year, but it's the 22-23 UTC reopen bars: BID recovers as the reopen spread narrows, a buyer pays the wide ASK. From 00 UTC: +0.3 bp/h < spread. Artifact |
| Month-end USD rebalancing into the London 4pm fix (US vs foreign equities), 2010-26 | Coin flip on EUR/GBP/JPY/AUD (51-54% hit, sign flips by period) |

## 13 Nov 2026

- **US index opening-range breakout** (`run_index_orb.py`, NAS100 / SPX500 / US30, 15 and 30 min
  range after the 09:30 NY open, 2R or no target, with / without trend filter, 15-min bars
  Apr 2024-Nov 2026 and 5-min bars Jun 2025-Nov 2026, real spreads): PF 0.70-1.08 in all 24
  runs. ~12 trades a month at break-even or worse. Rejected.
- **Breakout minimum Asian range 21 vs 22 pips** (full portfolio, real margin): avg month
  2021-23 3.91 vs 3.92, 2024-25 6.11 vs 6.34, 2026 5.93 vs 7.04. 20-24 pips all similar
  (plateau), 22 stays.
- **CFTC positioning (COT)** (`fetch_cot.py`, `run_cot.py`, weekly reports 2000-2026, EUR/GBP/
  JPY/AUD/CAD/CHF/gold, daily MT5 prices, entries the Monday after release, rules fixed first):
  fade speculator extremes 2007-20 -0.17R/trade (5/14 years up); follow commercials -0.21R
  (3/14); follow 4-week spec flow -0.03R (3/14). Filter on the bot's own trades: trades with
  the crowd already on their side averaged the same R in 2021-23 (0.23 vs 0.23), lower in
  2024-26 (0.20 vs 0.62) but still profitable, so skipping them removes profit. Rejected.
- News calendar: one bot downloads at a time (lock file), per-process temp files, retried
  replace on Windows. Fixes the "file in use" / HTTP 429 warnings when 4 bots refresh at once.

## Live risk (12 Nov 2026)

Gold (all 4 units) and USDJPY: 4% risk per trade; EURUSD, GBPUSD, GBP pullback: 3%.
`run_portfolio.py` (real margin, brake as in run_live): avg month 3.92 / 6.34 / 7.03% for
2021-23 / 2024-25 / 2026, max DD -17.2 / -19.7 / -8.6%.
Nov 13 2026, with the USDJPY second try: 4.05 / 6.54 / 7.03%, max DD unchanged.

## Why strategies fail here (diagnosis of every strategy tried, 2021-23)

- 57% have no edge even before costs (coin flips): no filter or exit can fix them.
- 12% have a small gross edge (+0.07-0.2R) eaten by 0.1-0.3R of spread per trade
  (mostly opening-range breakouts trading 100-200 times a year).
- 11% work - the live bots are drawn from this group.
- Ways left to add profit: lower trading costs (raw-spread account), time (compounding),
  and genuinely new strategy ideas. Tried and failed on 12 Nov 2026: more markets for the
  proven strategies (JPY crosses, indices, silver, oil) and calendar / flow effects.

## Nov 13 2026 - Big US company stocks (CFDs on the same account): rejected for the bot

`fetch_mt5_stocks.py`, `run_stocks.py`. Broker H1 history 2013-2026, split-adjusted (one data hole
in GE Jan-Sep 2025). Two lists: today's 12 biggest companies, and 2013's 14 biggest (the honest
list - today's leaders are leaders because they went up). Costs: recorded spread + 0.08%/side
(1.8c/share commission, $10 min) + CFD financing 7%/yr buys, 1.5%/yr shorts. Live settings, untuned.

| strategy (pooled R, 1% risk)  | today's top 12: PF, years up, 2026 | 2013's top 14: PF, years up, 2026 |
|-------------------------------|------------------------------------|-----------------------------------|
| Trend 55/20 buy-only (gold)   | 1.22, 10/13, -15.9R                | 0.89, 5/13, -3.4R                 |
| Trend 20/10 buy-only          | 1.20, 8/13, -11.1R                 | 0.89, 4/13, -3.6R                 |
| Trend 55/20 buy+short         | 0.93, 4/13                         | 0.75, 2/13                        |
| Trend 20/10 buy+short         | 0.87, 3/13                         | 0.75, 2/13                        |
| Breakout US session (USDJPY)  | 0.75, 0/13                         | 0.52, 0/13                        |

Trend buy-only only "works" on today's winners (hindsight) and loses on the 2013 list. Shorting
stocks loses on both lists. Intraday breakout loses heavily.

Momentum rotation (monthly, hold the 3 best 12-1 month performers of the 2013 list):
as CFDs +13.5%/yr vs holding all 14 +4.7%/yr (7%/yr financing eats most of it); as real shares
(no financing) +21.6%/yr, DD -18%, vs S&P 500 +13.4%/yr (2014-2025). But the edge is almost all
2020-2025 (first half: +10.3% vs +7.6% hold-all; second half +34% vs +17%) and top 4-7 holdings
give 16-17%/yr. Modest, period-dependent, a long-term investing idea (real shares, e.g. a TFSA),
not a fit for the CFD bot. Not added.

## Nov 13 2026 - Stock-specific strategies (dip buying, weak close, gap drift, pairs): rejected

`run_stock_edges.py`. Rules written before the run (see the script header). Decisions at 15:00 NY,
fills at the 16:00 close; 0.08%/side per stock + CFD financing. Account % = 25% of the account per
trade, at most 4 at once (no leverage), average per year 2013-2025.

| strategy                    | today's top 12: PF, yrs up, acct %/yr, 2026 | 2013's top 14: PF, yrs up, acct %/yr, 2026 |
|-----------------------------|----------------------------------------------|--------------------------------------------|
| S1 dip (RSI-2 < 10 above 200d) | 1.28, 12/13, +3.4, +13.4  PASS            | 1.19, 9/13, +1.3, +4.2 (fails 70% years)   |
| S2 weak close (IBS < 0.2)   | 1.31, 8/13, +9.9, -13.3                      | 1.12, 7/13, +6.6, -12.7                    |
| S3 gap >4% follow, buy      | 1.52, 10/13, +4.5, -1.0                      | 1.20, 7/12, +0.4, +2.5                     |
| S3 gap >4% follow, short    | 0.49, 2/12                                   | 0.95, 6/11                                 |
| S4 pairs (7 pairs, z > 2)   | 0.59, 1/13, -6.1 (every pair loses after costs)                          |

Holding the lists for comparison: today's top 12 +45%/yr as shares (hindsight), 2013's top 14
+15.6%/yr as shares, ~+8.6% as CFDs. The dip-buy edge is real but small (+0.15% per trade on the
2013 list) and is worth ~1-3%/yr to the account - far less than just holding the stocks. Large-cap
pairs keep drifting apart instead of snapping back. Nothing added.

## Nov 13 2026 - Carry trade and news-reaction trading: both rejected

**Carry** (`run_carry.py`; OECD 3-month interbank rates into `data/rates/oecd.csv` from
sdmx.oecd.org, FRED timed out; broker daily prices). Monthly: buy the 3 highest-rate of USD EUR
GBP JPY AUD NZD CAD CHF, short the 3 lowest. The broker's MT5 swap fields read 0 on the demo, so
its interest cut is unknown: judged at 1.5%/yr per position, shown at 0 and 3%.

| version (no leverage)       | cut 0%: per yr, Sharpe, worst drop | cut 1.5%   | cut 3%   |
|-----------------------------|------------------------------------|------------|----------|
| V1 plain carry              | -0.2%, 0.02, -34%                  | -2.6%/yr   | -5.0%/yr |
| V2 + 3-month crash filter   | -0.1%, 0.00, -29%                  | -1.4%/yr   | -2.4%/yr |

Mostly long NZD/AUD, short CHF/JPY/EUR. 2008 -25%, then flat to down most years since. Even with
the broker taking nothing it earned nothing over 2007-2025. (Data holes in the broker's daily
files - EUR 2021, NZD 2020, CAD 2015, JPY/AUD/CHF most of 2025 - are handled by leaving that
currency out of the ranking that month.)

**News reaction** (`run_news_reaction.py`). First event of the day per market, 2021-2025
calendar + 2026 US releases (BLS archive dates, FOMC). 15-minute reaction >= 0.2 x daily range:
follow it (stop at the pre-release price) or fade it (stop at the 15-minute extreme); breakeven at
1R, out after 4 h; double spread + slippage. Timing checked: EURUSD moves 14.1 pips in the 15
minutes after NFP vs 6.0 the week before and 4.1 later that day.

| threshold | follow: PF, yrs up, 2026 | fade: PF, yrs up, 2026 |
|-----------|--------------------------|------------------------|
| 0.1       | 0.50, 1/5, -21R          | 0.18, 0/5, -156R       |
| 0.2       | 0.57, 1/5, -2.6R         | 0.25, 0/5, -100R       |
| 0.3       | 0.77, 1/5, +0.2R         | 0.27, 1/5, -77R        |

Following the move loses on every market; fading it loses badly (the 15-minute extreme is a
tight stop that wide post-news spreads keep hitting). The first 15 minutes already price the news.

## Nov 13 2026 (evening) - More trades from the edges that work; new ideas

Goal: more trades and more profit without loosening the rules. Scripts: `run_more_trades.py`
(variants of the live units, histdata 2021-25 + the broker's own feed for 2019-20 and 2026),
`run_portfolio_add.py` (what a candidate adds to the live portfolio: real margin, risk brake,
gold/USDJPY at 4%), `run_new_markets.py --round2` (28 more markets, `fetch_mt5_more.py`),
`run_london_more.py`, `run_london_crosses.py`, `run_chfjpy_pullback.py`. Rules fixed before each
run: PF >= 1.15 and >= 4/5 years up on 2021-25, 2026 PF >= 1; a portfolio change must raise
the average month in all of 2021-23 / 2024-25 / 2026 without a deeper drawdown (> 2 points).
Baseline (live units, live risk): avg month 3.92 / 6.34 / 7.04%, max DD -17.2 / -19.7 / -8.5%.

### USDJPY volatility breakout: a second try and adding to winners

| variant (1% risk)                 | trades/yr | PF 21-25 | yrs up | R 2021-23 | R 2024-25 | 2026 (broker M15) |
|-----------------------------------|-----------|----------|--------|-----------|-----------|-------------------|
| live (one trade a day)            | 14.6      | 2.35     | 3/5    | +29.5     | +6.8      | +6.2R, PF 2.97    |
| **re-entry: up to 2 tries a day** | 15.8      | 2.52     | 4/5    | +31.0     | +12.8     | +6.2R, PF 2.97 (no second try happened) |
| **add-on unit at +0.5R, stop at the level** | 8.0 | 2.86  | 4/5    | +17.3     | +10.7     | **-4.5R** (6 trades) |
| add-on unit at +1.0R              | 5.4       | 6.03     | 4/5    | +15.3     | +6.6      | **-3.5R** (4 trades) |
| Mondays too                       | 18.8      | 1.84     | 4/5    | +29.3     | +3.5      | +3.3R, PF 1.42    |
| no trend filter                   | 26.8      | 1.69     | 4/5    | +36.9     | +5.2      | **+24.8R**, PF 4.04 |
| no trend + re-entry               | 30.0      | 1.68     | 4/5    | +37.4     | +9.7      | +22.8R, PF 3.27   |

Re-entry: after a stop-out, a second close beyond the level the same day is taken (the
second attempt won 2021-25 in both periods: +1.5R and +6.0R more). Add-on: a separate unit
that buys a second position once price is 0.5R beyond the breakout level, stop at the level
(mirrors the gold add-ons). Mondays and no-trend add trades but lower the profit per trade
and 2024-25. On the broker's H1 feed 2019-26 (coarse bars, a cross-check only): live PF 2.42,
re-entry 2.48; the add-on PF 2.92 on 2021-25 but -4.1R in 2026 on hourly bars.

In the live portfolio (USDJPY at 4% unless noted):

| candidate                              | avg month 21-23 | 24-25        | 2026         | max DD 21-23 / 24-25 / 2026 | verdict |
|----------------------------------------|-----------------|--------------|--------------|-----------------------------|---------|
| **re-entry replaces live**             | 3.92 -> 4.05    | 6.34 -> 6.54 | 7.04 -> 7.04 | unchanged                   | **applied** |
| + add-on @0.5R sleeve                  | 4.52            | 6.37         | 7.02         | -16.9 / -19.7 / -8.5        | rejected: loses alone in 2026 |
| no trend replaces live                 | 4.48            | 5.94         | 12.63        | -18.4 / -21.1 / -10.9       | option |
| no trend + re-entry replaces live      | 4.61            | 6.16         | 12.45        | -18.4 / -21.1 / -11.0       | option |
| no trend + re-entry, at 3% risk        | 4.48            | 6.00         | 11.61        | -18.1 / -20.2 / -10.5       | option |

Applied: the second try (`slot_max_trades: 2`, `max_trades_per_day: 2`). It only changes
days where the first breakout was stopped and price broke out again; 2021-25 that was 6
extra trades worth +7.5R, none in 2026 so far.
Not applied: dropping the 50-day trend filter. It nearly doubles USDJPY's trades and its
2021-25 total (+42R vs +36R), and 2026 alone is +25R vs +6R, but the profit per trade
halves (0.31R vs 0.50R), 2024-25 is lower and the drawdowns deepen 1-2.4 points. One
period down and 2026 carrying the case is not enough under the rules; it is written up in
`config.yaml` (`trend_sma: null`) to revisit when 2026 is a full year. By year the no-trend
version beat the live one in 2021 (+7.8R vs 0), 2022, 2024 and 2026 and lost a little in 2023
and 2025.

### Gold trend: more pyramiding, a faster system, intraday entries

| variant (1% risk)             | trades/yr | PF 21-25 | yrs up | R 2021-23 | R 2024-25 | 2026 H1 | 2019-20 H1 |
|-------------------------------|-----------|----------|--------|-----------|-----------|---------|------------|
| 55/20 (live)                  | 4.8       | 3.51     | 4/5    | +0.3      | +14.7     | +4.5    | +7.1       |
| 20/10 (live)                  | 6.4       | 2.93     | 4/5    | +1.2      | +17.0     | +4.7    | +7.2       |
| add55 @0.5R (live)            | 4.0       | 3.21     | 2/5    | -2.4      | +16.6     | +6.9    | +7.2       |
| add20 @0.5R (live)            | 4.2       | 8.28     | 4/5    | +5.9      | +22.1     | +9.0    | +9.2       |
| 10/5 long (faster)            | 8.8       | 3.03     | 4/5    | +3.4      | +18.6     | +5.2    | +4.7       |
| 55/20 intraday entry          | 5.4       | 3.25     | 4/5    | +0.5      | +16.3     | +4.5    | +3.8       |
| 20/10 intraday entry          | 7.6       | 2.47     | 2/5    | -0.5      | +18.5     | +5.1    | +5.9       |
| 55/20 trailing stop only      | identical to live: the 20-day exit never fires before the stop |
| add55 @1.0R / @1.5R           | 3.0 / 2.8 | 3.50 / 1.36 | 4 / 2 | +0.6 / -0.4 | +6.9 / +1.6 | +3.5 / +2.0 | +0.1 / +0.2 |
| add20 @1.0R / @1.5R           | 4.0 / 3.4 | 2.68 / 1.11 | 4 / 2 | -0.7 / -1.5 | +8.1 / +2.2 | +3.6 / +1.8 | +2.6 / +3.2 |

In the live portfolio (gold already at 4% risk and 22% margin, so more gold crowds out
other trades):

| candidate                      | avg month 21-23 | 24-25       | 2026        | max DD 21-23 / 24-25 / 2026 |
|--------------------------------|-----------------|-------------|-------------|-----------------------------|
| + 10/5 sleeve                  | 3.92 -> 4.36    | 6.34 -> 6.87 | 7.04 -> 6.89 | -15.9 / -20.6 / -8.6        |
| 10/5 replaces 20/10            | 3.83            | 6.38        | 7.08        | -16.4 / -19.4 / -8.5        |
| + add55 @1.0R                  | 4.24            | 6.43        | 7.03        | -16.6 / -19.7 / -8.6        |
| + add20 @1.0R                  | 3.97            | 6.34        | 7.04        | unchanged                   |
| + both @1.0R                   | 4.26            | 6.44        | 7.03        | -16.8 / -19.7 / -8.6        |
| 55/20 intraday replaces 55/20  | 3.95            | 6.08        | 6.94        | -17.3 / -19.7 / -8.5        |

The 10/5 sleeve is the best near-miss: +0.4-0.5 points a month on 2021-25 but 2026 slightly
lower and a 0.9-point deeper 2024-25 drawdown. Not applied (rule: all three periods up); it
sits in `config.yaml` as a commented-out sleeve. The 1.0R add-ons add little; 1.5R nothing.

### Weekend gap fade (new idea): rejected

`fxbot/strategies/weekend_gap.py`. Sunday open vs Friday close; fade the gap towards Friday's
close if it is still >= 0.15 / 0.3 x daily ATR 15 or 60 min after the reopen; target the full
gap or half of it; stop 1:1; out Monday 20:00. 40 settings x 5 markets (EUR, GBP, JPY, AUD,
gold), 2021-25, 5-min bars: 27 lose, median PF 0.49-0.98 on four markets. GBPUSD median PF 1.6
with one setting at PF 6.75 (5 trades a year, neighbours PF 1.06-1.33): selection, not an edge.
Gaps do fill, but the Sunday spread and the big news gaps that don't fill eat it.

### 28 more markets, every live strategy untouched (round 2): nothing to add

Copper, US natural gas, heating oil (no history), UK oil, sugar, coffee (spread 5%: unusable),
US2000, HK50 (history from Sept 2025 only), AUS200, China A50, FRA40, ESP35, SWISS20, and
USD/CAD, USD/CHF, NZD/USD, AUD/USD, EUR/GBP, EUR/AUD, GBP/AUD, EUR/CAD, GBP/CAD, AUD/NZD,
EUR/CHF, GBP/CHF, AUD/CAD, NZD/JPY, CHF/JPY (EUR/NZD, GBP/NZD not downloaded in time).
8 strategies x 28 markets on the broker's H1 feed 2019-26, same pass rule as round 1.
Passed: China A50 trend 55/20 (PF 1.50, 6/7 years, but 3.7 trades a year and 1 trade in 2026)
and UK oil trend 55/20 (PF 1.23, 0.07R a trade): both too thin, like US oil in round 1.
USD/CAD vol breakout: PF 2.13, 6/7 years, then -3.0R on 6 trades in 2026. ESP35 breakout
PF 6.4 at a 3% win rate is a data artefact (gaps in the index history).
CHF/JPY daily pullback passed on 2019-26 (PF 2.27, 5/7, 2026 PF 1.15) and has complete history
from 2011: over 2011-26 it is PF 1.04, 9/16 years (`run_chfjpy_pullback.py`). A lucky window.
Pullback on USD/JPY and AUD/USD (histdata, GBP settings): PF 0.83 and 1.14, both negative 2024-26.

### London stack

- Breakout "ran > 15 pips past the range by 10:30" cap, current config: 15 (live) +27.5% /
  +14.2% (2021-23 / 2024-25), 20: +27.8 / +12.0, 25: +24.2 / +10.7, 35: +22.3 / +11.8,
  off: +24.7 / +12.3. The cap stays (the old robustness table said otherwise, on the old config).
- The London stack on pairs it never traded (`run_london_crosses.py`, broker 15-min feed
  Nov 2022 - Nov 2026, live settings, no SMT partner; EURUSD / GBPUSD on the same feed PF 1.47 /
  1.41): AUDUSD PF 1.28 but 0.07R a trade and 2 losing years of 5, USDCHF 1.14, NZDUSD 1.09,
  USDCAD 0.97, EURGBP 0.24. None.
- Breakout on AUDUSD with the USDJPY rules (histdata 2021-25 + 2026): PF 0.52. No.

## Nov 13 2026 (night) - Leeway on the London thresholds: rejected

`run_leeway.py`. Every London threshold loosened by the same share at once (Sweep min
reward/risk and max stop, Breakout min/max range and the 15-pip "already ran" cap). EUR + GBP,
1% risk, histdata. Extra trades = trades the live rules would not take.

| leeway | trades | extra trades | extra R | 2021-23 ret / PF | 2024-25 ret / PF |
|--------|--------|--------------|---------|------------------|------------------|
| 0 (live) | 291  | -            | -       | +27.5% / 1.43    | +14.2% / 1.40    |
| 0.5%   | 298    | 8            | +0.3    | +25.5% / 1.38    | +15.6% / 1.44    |
| 2%     | 312    | 25           | -3.5    | +24.4% / 1.35    | +13.0% / 1.34    |
| 5%     | 334    | 52           | -1.5    | +26.9% / 1.35    | +13.2% / 1.32    |
| 10%    | 368    | 91           | -2.4    | +34.7% / 1.42    | +5.7% / 1.11     |
| 20%    | 421    | 153          | +2.2    | +41.2% / 1.41    | +3.1% / 1.05     |

The near-misses are break-even trades as a group: more trades, no more profit, and 2024-25
falls apart from 10% on. 0.5% is noise (one period up, one down). The live thresholds stay.

## Nov 14 2026 - Optimising the London limits, walk-forward: live limits kept

`run_london_optimize.py`. 155 settings: Breakout min range 16-28 pips x max range 60/80/100/none
x "already ran" cap 10-25/none, and Sweep min reward/risk 1.0-2.0 x max stop 20-40 pips.
Score = total R at 1% risk, EURUSD + GBPUSD. Each test year uses the limits that scored best
(as a plateau: the setting plus its grid neighbours) on the years BEFORE it only; 2026 uses the
broker's own M5/M15 feed.

| test year | limits picked on | picked Breakout (min / max range, cap) | picked R | live R |
|-----------|------------------|----------------------------------------|----------|--------|
| 2023      | 2021-22          | 16 / 100 / none (124 trades vs 53)     | +3.2     | +3.4   |
| 2024      | 2021-23          | 16 / 100 / 20                          | -3.4     | +0.6   |
| 2025      | 2021-24          | 16 / none / 15                         | +11.8    | +16.3  |
| 2026      | 2021-25          | 16 / 100 / 15 (53 trades vs 37)        | +8.9     | +10.3  |

The optimiser always wants a lower minimum range (16 pips) to get more trades. It wins on the
years it was picked on (best 2021-25: +53.2R vs live +44.6R) and loses to the live limits in
every one of the four unseen years. All of the top 10 settings on 2021-25 made less than the live
limits in 2026 (+4.9 to +9.7R vs +10.3R). Sweep: min reward/risk 1.25 or 1.5 with any max stop
gives the same within 1.3R over 5 years (2 trades); 1.0 loses 6-9R. Nothing changed.

## Nov 14 2026 - "Stop after 3 losses in a row": rejected

`run_loss_streak.py`, every live trade 2021-2026, full portfolio replay (real margin, brake).
Next trade after a streak: after a win +0.16 / +0.53R (2021-23 / 2024-26), after 2 losses +0.39 /
+0.47R, after 3+ losses +0.17 / +0.38R. Trades after a streak are still winners on average.

| rule | trades skipped | R of the skipped trades | avg month 21-23 / 24-25 / 2026 (live 4.06 / 6.54 / 7.04) |
|------|----------------|-------------------------|-----------------------------------------------------------|
| per strategy, 3 losses, wait until a skipped trade would have won | 66 | +16.9 | 3.20 / 6.82 / 6.21 |
| per strategy, 3 losses, skip next 2 | 58 | +15.3 | 3.97 / 6.40 / 6.13 |
| per strategy, 4 losses, skip next 2 | 29 | +0.8 | 3.98 / 6.82 / 6.62 |
| account, 3 losses, pause 1 day | 20 | +13.3 | 2.98 / 6.22 / 6.53 (2026 DD -11.1 vs -8.5) |
| account, 3 losses, pause 7 days | 79 | +31.0 | 1.77 / 6.57 / 6.51 |

Every version throws away profitable trades and none is better in all three periods. The risk
brake (smaller trades while the account is below its peak) already handles bad stretches.

## Nov 14 2026 - Smaller trades during a strategy's own losing streak: an option, off

`run_streak_sizing.py`, on top of the account brake, full portfolio replay.

| rule | trades resized | avg month 21-23 / 24-25 / 2026 | max DD 21-23 / 24-25 / 2026 |
|------|----------------|--------------------------------|-----------------------------|
| live (account brake only) | - | 4.06 / 6.54 / 7.04 | -17.2 / -19.7 / -8.5 |
| half size after 3 losses until a win | 66 | 4.02 / 6.56 / 6.76 | -16.0 / -19.6 / -7.3 |
| quarter size after 3 losses | 66 | 4.18 / 6.73 / 6.59 | -16.0 / -19.2 / -7.8 |
| half size after 2 losses | 124 | 3.83 / 6.38 / 6.75 | -15.8 / -18.5 / -7.3 |
| half size while 5R below its own best | 50 | 3.98 / 6.60 / 7.04 | -17.2 / -19.3 / -8.5 |

Drawdowns about 1 point shallower, returns about the same to 0.3 points a month lower in 2026.
Built (`live.losing_streak.size_after`, fxbot/streaks.py), off. The streak alert is on.

## Nov 14 2026 - Early exit when an open trade starts badly: rejected

`run_early_exit.py`. At a fixed time after entry (London/USDJPY 30 min-4 h, gold 1-5 days,
pullback 1-2 days), close the trade if it is below -0.5 / -0.25 / 0 / +0.25R. 104 rules on all 8
strategies, 2021-23 + 2024-25 histdata and 2026 broker feed. None is better in all three periods;
"close if not in profit after 1 h" costs 3-11R per period on GBPUSD and USDJPY.

Why: at the check, winners and losers look alike. Share under water / median R:

| strategy | check | eventual losers | eventual winners |
|----------|-------|-----------------|------------------|
| EURUSD London | 1 h | 80%, -0.12R | 44%, +0.01R |
| GBPUSD London | 1 h | 65%, -0.12R | 42%, +0.04R |
| USDJPY breakout | 1 h | 50%, -0.05R | 38%, +0.14R |
| gold 55-day trend | 1 day | 60%, -0.03R | 14%, +0.28R |
| GBP pullback | 1 day | 61%, -0.17R | 33%, +0.16R |

Four in ten intraday winners are under water an hour in, and the early gap between the groups
(about 0.1-0.2R) is smaller than normal price noise. On gold the losers are often in profit early
and fail later, so an early check doesn't see them at all.

## Nov 14 2026 - Entering on the dip after a breakout signal: rejected

`run_dip_entry.py`. The signal becomes a limit order f x (stop distance) back towards the stop
(f = 0.1 / 0.2 / 0.33 / 0.5), valid 1-4 h (gold 1-3 days); unfilled = skipped. Same stop, target
and exits; 1% risk on the smaller stop. 48 settings on EURUSD / GBPUSD London, USDJPY, gold 55 and 20.

- 3 of 48 settings beat the live entry in all three periods (2021-23, 2024-25, 2026): GBPUSD f 0.1
  4 h (+4.3 / +1.0 / +1.3R) and gold 20-day f 0.1, 1 or 3 days (+0.4 / +2.1 / +0.9R). About 2 would
  pass by luck in 48 tries, the gains are small and their neighbours don't agree. Not applied.
- The signals that never dipped are the best trades: at the breakout price they made +16 to +72R
  (by setting), so waiting for a dip mostly removes winners. EURUSD lost in 46 of 48 period-cells.
- Half at the breakout and half on the dip lands between the two results, so it can't beat both.

## Nov 14 2026 - Stop distance ("does the room let losers get worse?"): live stops kept

`run_stop_size.py`. Every trade risks the same % whatever the stop distance (size = risk / distance),
so a wider stop means a smaller position, not a bigger loss. R at 1% risk, 2021-23 / 2024-25 / 2026:

| strategy | stop | R | total |
|----------|------|---|-------|
| London Breakout | far side of the range (live) | +27.6 / +16.9 / +10.2 | +54.7 |
| | range middle | +8.6 / -2.9 / +12.5 | +18.2 |
| | 3 x ATR (15-min) | +12.7 / -4.9 / +6.2 | +14.0 |
| | 1.5 x ATR | -21.4 / -24.6 / -2.2 | -48.2 |
| gold 55-day | 1.5 / 2 (live) / 2.5 / 3 x daily ATR | totals 14.0 / 19.5 / 17.4 / 13.4 | |
| gold 20-day | 1.5 / 2 (live) / 2.5 / 3 x daily ATR | totals 17.6 / 22.9 / 18.8 / 14.6 | |
| USDJPY | 0.3 / 0.4 / 0.5 (live) / 0.6 / 0.7 x yesterday's range | totals 54.8 / 56.6 / 50.0 / 42.0 / 39.3 | |

USDJPY at 0.4 beats 0.5 alone in all three periods (+35.2 / +13.8 / +7.6 vs +31.0 / +12.8 / +6.2),
but in the portfolio it doesn't: avg month 4.06 -> 4.01, 6.54 -> 6.15, 7.03 -> 7.02. A tighter stop
means a bigger position for the same risk, which hits the 14x leverage cap and the margin limit and
crowds out other trades. (0.3 hits those limits so hard the replay skips most trades: not usable.)
Live stops stay.

## Nov 14 2026 - Risk levels on a $3,000 account; total-risk cap and margin limit off

`run_risk_levels.py --start 3000` (all live trades Jan 2021 - Nov 2026, brake on, 1,000 reshuffles).
Typical / unlucky (1 in 10) end balance:

| risk | live limits | 12% total-risk cap off | cap off + margin to 95% (not safe) |
|------|-------------|-------------------------|-------------------------------------|
| 3% | 132k / 79k | 135k / 82k | 236k / 144k |
| 6% | 121k / 53k | 149k / 68k | 266k / 120k |
| 8% | 121k / 47k | 142k / 58k | 237k / 86k |
| 10% | 42k / 22k | 133k / 52k | 208k / 77k |
| 15% | no trades (every trade over the cap) | 109k / 39k | 156k / 50k |

At 3% the 12% cap almost never binds (510 vs 509 trades). With it off, 6% raises the typical end
but lowers the unlucky one and doubles+ the biggest single loss. The margin limit (70% of equity) is
what binds at every level, mostly gold (22% margin). It can't safely go higher: at 95% used the margin
level is ~105%, under the broker's 120% margin call, so a small move against the open trades gets
positions closed by the broker; the replay books P/L only at exit and doesn't model that. Nothing
changed. A broker / account with lower gold margin would be the only safe way to loosen it.

Non-gold risk only (`run_risk_nongold.py`, gold units fixed at 4%; EUR/GBP London, GBP pullback and
USDJPY all set to the level). Typical / unlucky end from $3,000, 12% cap on: 3% 124k / 77k, 4% 143k /
79k, 5% 147k / 74k, 6% 145k / 71k, 8% 135k / 61k (live mix, London 3% + USDJPY 4%: 132k / 79k). The
actual 2021-26 order ended lower at 4% than live (53k vs 86k). Cap off adds 2-12k typical. 4% on the
London units is a modest, uncertain gain: not applied, an option.

## Nov 14 2026 - Is the risk brake smart? Brake shapes compared

`run_brake_variants.py` ($3,000, live risk mix, 28% stop kept, 1,000 reshuffles). Typical / unlucky
(1 in 10) end, worst drop 1 in 100, share of reshuffles hitting the 28% stop:

| brake | typical | unlucky | DD 1 in 100 | hit 28% stop |
|-------|---------|---------|-------------|--------------|
| none | 163k | 66k | -30.1% | 11.5% |
| earlier 5 / 10 / 15% | 104k | 63k | -18.0% | 0% |
| **live 8 / 15 / 20%** | **132k** | **79k** | **-22.1%** | **0%** |
| 10 / 18 / 22% | 144k | 87k | -23.9% | 0% |
| 12 / 20 / 24% | 152k | 91k | -25.3% | 0% |
| 15 / 23 / 27% | 159k | 95k | -27.7% | 0.7% |
| gentler cuts (2.5 / 1.5 / 1) | 154-163k | 91-94k | -26 to -29% | 0.3-3.4% |

No brake has the best typical end but the worst unlucky one and 1 run in 9 hits the emergency stop.
A later brake raises both typical and unlucky ends in the reshuffles, at 2-5 points deeper drops. But
on the actual order it isn't better (12/20/24: avg month 3.98 / 6.51 / 7.09 vs live 4.06 / 6.54 / 7.04,
max DD -20.8 / -22.1 vs -17.2 / -19.7). A later brake is an option (more expected profit, deeper dips);
the live brake stays.

## Nov 14 2026 - ICT "1-2-3" fair value gap strategy (YouTube): rejected

`fxbot/strategies/fvg123.py` (research only), `run_fvg123.py`. Rules made strict: daily FVG (3-day
gap, valid until a daily close through its far edge, traded once); touch; inversion of an opposite FVG
on the 1-, 2- and 3-minute bars, all within 30 min; entry when the last completes; stop beyond the far
edge of the daily gap; target the nearest unmitigated 15-min FVG (as in the video), or 15-min FVG only
if >= 1R, 2R, 3R, or none; out 21:00 London. x all day / active hours x 1-2-3 / 1-2-3-5.
Data: histdata M1 2021-25 (EUR, GBP, gold, JPY) and Dukascopy NASDAQ 100 M1 2021 - Nov 2026
(`download_dukascopy.py --instrument USATECHIDXUSD --point 1000`; the downloader's bar parser was
fixed: Dukascopy candles are seconds + open/close/low/high).

- The coded rules reproduce the video's example: NASDAQ 4 Nov 2026, short 10:02 New York at 28,731,
  15-min gap target hit 10:44 at 28,560 (+171 points, +0.91R).
- 100 runs, 0 pass. FX + gold: all 80 lose (PF 0.43-1.00). NASDAQ with the video's 15-min target:
  PF 0.62-0.74, -15 to -23R over 2021-25. Best NASDAQ version (2R target, all day): PF 1.04, +3R
  in 5 years, 3/5 years up. 2026 is positive on NASDAQ in every version (+2 to +49R), after four of
  five losing or flat years.
- Why: the win rate really is high (56-64%), but the 15-min target is usually close (average win
  ~0.47R) while the stop at the daily gap's far edge is far (average loss ~0.8R). With zero costs it
  is break-even (EURUSD +0.01R, gold +0.01R a trade): no edge before costs, a loss after them.

## Nov 14 2026 - CRT (Candle Range Theory): rejected

`fxbot/strategies/crt.py` (research only), `run_crt.py`. Range = previous daily (London day) or
4-hour candle; sweep of one side read on the candle's close ("close") or intrabar; entry on a lower-
timeframe market structure shift (close through the last swing point after the sweep) or a fair value
gap; stop beyond the sweep extreme; target the opposite end of the range; min reward/risk 0 or 1.5;
out at the end of the next higher-timeframe candle. Daily on 1 h, daily on 15 min, 4 h on 15 min.
EURUSD, GBPUSD, gold, USDJPY (histdata 2021-25), NASDAQ 100 (Dukascopy 2021-26). Real costs, 1% risk.

- 120 runs: 13 profitable over 2021-25, 2 pass (PF >= 1.15, 4/5 years): GBPUSD daily/1 h close/MSS/
  RR 1.5 (PF 1.61, 8 trades a year) and EURUSD daily/1 h intrabar/MSS/RR 1.5 (PF 1.34). Median PF
  0.73-0.82 per market; 4 h on 15 min worst (median PF 0.64).
- Check on the broker's own hourly feed, 2010-2026 (2010-20 and 2026 never used): the same family
  loses in 2010-20 on every market except gold "close" (2 trades a year): EURUSD intrabar -78R,
  USDJPY intrabar -81R. The GBPUSD pass is PF 1.02 on the broker's 2021-25 feed (1.61 on histdata):
  it depends on which data feed is used, so it isn't real. 2026: 5 of 8 negative.
- The bot already trades the one CRT form that works: the London Sweep (Asian range swept, close
  back inside, break of structure, target the other side).

## Nov 15 2026 - Decision system choosing from the whole arsenal: rejected; CRT + 1-2-3 combined: rejected

**CRT + 1-2-3 together** (`run_crt_fvg.py`: yesterday's range swept and closed back inside, entry on
1/2/3-minute inversions, stop beyond the sweep, target the range's far end / 15-min gap): 30 runs on
5 markets, all lose (PF 0.60-0.92, -42 to -219R over 2021-25, ~200 trades a year).

**Decision system** (`make_arsenal_trades.py`, `run_selector.py`, `run_selector_replay.py`). 147,637
trades: 48 arsenal strategies x 5 markets + the 8 live units. Conditions before each trade: volatility
(calm / normal / wild) and trend (with / flat / against the trade). Each year 2022-25 decided only from
earlier years: a strategy-market is used only in conditions where it had >= 20 trades, >= +0.05R and
t >= 1.0 before.

| R per unseen year (1% risk, summed) | 2022 | 2023 | 2024 | 2025 | total | trades/yr |
|---|---|---|---|---|---|---|
| live bot as it is | +23.7 | +23.5 | +34.0 | +67.7 | +148.9 | 127 |
| live bot + decision-system picks | +19.5 | +53.2 | +19.6 | +95.8 | +188.1 | 392 |
| decision system alone (whole arsenal) | -4.2 | +29.6 | -12.1 | +29.3 | +42.6 | 268 |
| 12-month-form selector | +90.5 | -69.0 | -131.1 | -59.2 | -168.8 | 2,468 |
| everything, no selection | -3,442 | -4,058 | -5,098 | -2,836 | -15,432 | 29,163 |

Summed R flatters it. On one account with the live limits (4% risk, 12% cap, 70% margin, brake):
live bot 4.63% / 7.03% avg month (2022-23 / 2024-25), max DD -17.7 / -20.6%, $3,000 from 2022 ->
$45,400; with the picks 6.21% / -2.73%, DD -19.3 / -25.5%, $3,000 -> $10,600. In 2024-25 the extra
trades filled the risk cap and margin: only 49 of 261 live trades could be taken. The picks change from
year to year (mostly opening-range breakouts) and add ~+0.04R a trade, too little to pay for crowding
out the live strategies. Live units by condition: with the trend +0.26 to +0.62R a trade, against or
flat about 0 to +0.17R (no condition is negative enough to switch a live strategy off).

## Nov 15 2026 - ICT / "smart money" setups (the "every strategy" chart): 0 of 440 pass

`fxbot/strategies/smc.py` (research only), `run_smc.py`. Eleven setups with strict definitions (file
header): FVG retest, IFVG retest, order block, breaker block, OTE (62-79% retracement), Silver Bullet
(first FVG in 03-04 / 10-11 / 14-15 New York), supply/demand base, swing S/R bounce, liquidity sweep +
CHoCH, BOS continuation, Power of 3 around the New York midnight open. x EURUSD, GBPUSD, gold, USDJPY
(histdata 2021-25) and NASDAQ 100 (Dukascopy 2021-26) x 5 / 15-min bars x trend filter on/off x target
2R / 3R. Real costs, 1% risk. Already covered elsewhere: liquidity sweep + BOS on the Asian range (live
London Sweep), CRT, 1-2-3 IFVG, breakouts, key-level S/R. "KRM" is not a standard term: not tested.

| setup | median PF | best PF | profitable runs of 40 | trades/yr (median) | win % |
|-------|-----------|---------|------------------------|--------------------|-------|
| sweep + CHoCH | 0.83 | 0.96 | 0 | 405 | 36 |
| Power of 3 (day open) | 0.80 | 0.95 | 0 | 75 | 44 |
| BOS continuation | 0.77 | 1.02 | 2 | 362 | 36 |
| Silver Bullet | 0.70 | 0.97 | 0 | 271 | 33 |
| FVG retest | 0.70 | 0.88 | 0 | 498 | 31 |
| order block | 0.65 | 0.77 | 0 | 493 | 30 |
| breaker block | 0.64 | 0.78 | 0 | 250 | 31 |
| OTE | 0.63 | 0.79 | 0 | 399 | 42 |
| supply / demand | 0.61 | 0.79 | 0 | 66 | 31 |
| S/R bounce | 0.56 | 1.04 | 1 | 126 | 30 |
| IFVG retest | 0.54 | 0.73 | 0 | 509 | 29 |

440 runs: 3 profitable over 2021-25 (best PF 1.04), none with PF >= 1.15, 0 pass. With zero costs the
average trade is -0.10 to +0.10R on EURUSD and NASDAQ (15 min): no edge before costs, and these trade
100-500 times a year, so costs turn it into a steady loss. 15-min bars lose less than 5-min (median PF
0.72 vs 0.63); the trend filter makes no difference (0.67 vs 0.68).

## Nov 17 2026 - USDJPY false breakouts, fading / reversing, where losses come from

Trigger: Nov 17 USDJPY breakout sell stopped out (-1.01R, -1,290 CAD; the backtest has the same trade).

**False-breakout filters** (`run_fakeout_sim.py`, whole-account replay, all bots at live settings).
Two candle features separate false breakouts in both 2021-23 and 2024-26: a weak close (<= 77% toward
the candle's extreme) and closing far past the level (> 0.114x yesterday's range). Time of entry and
yesterday's range: noise. Avg month 2021-23 / 2024-25 / 2026:

| USDJPY rule | 2021-23 | 2024-25 | 2026 | max DD 2026 |
|-------------|---------|---------|------|-------------|
| live (no filter) | 4.90 | 7.03 | 12.08 | -12.7 |
| skip weak OR far | 3.57 | 7.40 | 10.21 | -7.0 |
| trend filter back on | 2.83 | 6.30 | 7.30 | -8.9 |
| H: counter-trend only if strong | 3.82 | 7.79 | 11.98 | -7.0 |

H picked from 8 variants on the same trades, so not adopted: running WATCH-ONLY (`shadow_rule_h`),
judged on fresh trades via run_report.py. Trend filter back on: clearly worse.

**Fade / reverse** (`run_reverse.py`, USDJPY, R per period 2021-23 / 2024-25 / 2026):
- live breakout: +37.4 / +9.7 / +21.8R
- fade every breakout (trade the opposite way): -12.2 / -16.9 / -9.8R. Rejected: the breakout has
  the edge, so doing the opposite loses in every period.
- reverse after a full stop-out (extra trade, same stop, BE at +1R, out 21:00; simple bar walk, not
  the backtester): +10.9 / -3.1 / +4.1R over 68 trades (avg ~+0.18R). One period negative, crude
  model: not adopted. Nov 17 would have made ~+0.4R.

**Tighter stops**: see Nov 2026 stop-distance test (results/stop_size.csv). At fixed % risk a closer
stop does not shrink the loss per losing trade (the position grows to keep the risk), it makes stops
hit more often. USDJPY 0.4x range is slightly better in R alone but not in the portfolio (the 14x
leverage cap already shrinks most USDJPY trades); London tight stops lose heavily. Nov 17: any stop
under ~53 pips would have been hit; at 0.4x (22 pips) it is hit at 10:00 London for the same -1R.

**Where losses come from** (whole-account replay 2021 - Nov 2026): 24 losing months of 70; USDJPY or
GBPUSD was the biggest loser in 17 of them. Share of all money lost: USDJPY 40%, GBPUSD 25%, GBPUSD
pullback 17%, gold units 12%, EURUSD 6%. Most losing trades are full stop-outs (USDJPY 54 of 64,
GBPUSD 52 of 80). Every unit is positive in every period; thinnest: GBPUSD pullback +0.09 / +0.15 /
+0.03R per trade (watch it: small cost changes could erase it). Longest losing run, whole account: 5.

## Nov 18 2026 - New strategy families + the FVG angles not yet tried: 0 pass

Pass rules fixed before each run (as always): PF >= 1.15 over 2021-25, >= 4 of 5 years up, 2026 not
negative; a lone pass is re-checked on data it never saw.

| Idea (why it could work) | Script | Result |
|---|---|---|
| **FVG on 1 h / 4 h** candles (fvg + ifvg, trend on/off, 2R/3R, intraday or held to stop/target; 5 markets) | `run_htf_fvg.py` | 1 of 160 pass (gold 4 h, trend, 3R, held: PF 1.18). On the broker's gold feed: 2006-20 PF 0.84 / -22R, 2021-25 PF 1.13 and 2/4 years up -> feed-dependent, rejected. Median PF 0.73-0.94 |
| **FVG as confluence** on live breakouts (signal candle leaves a gap) | `run_fvg_confluence.py` | Not better: USDJPY gap breakouts +0.17 / -0.14R vs +0.72 / +0.22R without (2021-23 / 2024-25); London gap trades rare and mixed |
| **Gotobi** (Japanese importers buy USD into the 09:55 Tokyo fix on the 5th/10th/...) | `run_gotobi.py` | Buying into the fix: gotobi days no better than ordinary days (00:00 entry: -1.3 pips gross). "Buy 22:00 UTC" is the rollover-spread artifact (same on ordinary days; ~0 on the broker's 2026 feed). Sell after the fix: PF 1.26 but 3/5 years, 2026 -4.2 pips a trade |
| **Currency momentum** (buy the 2-3 strongest of 9 currencies vs USD, sell the weakest; 1-12 month lookback; monthly; broker daily data 1993-2026) | `run_fx_momentum.py` | All 8 versions lose over 30 years even with no financing cost (Sharpe -0.38 to -0.01). Consistent with the literature: G10 FX momentum faded after ~2000 |
| **Intraday momentum** NAS100 (first half hour predicts the last; Gao et al. 2018) | `run_intraday_momentum.py` | No gross edge (-0.85 to +1.2 points a trade on ~20,000); PF 0.67-0.91 after costs, 2026 negative |

Research-only change: `fxbot/strategies/smc.py` gains `hold_overnight` (default off).

## Nov 18 2026 - Round 3: relative value, index IBS, seasonality, NAS100 gap fade -> one real lead (IBS)

`run_round3.py` (broker daily data: FX crosses from 1993, indices from 2000, metals from 2006; 2x
spread + 6%/yr financing on index / gold CFDs). Pass: PF >= 1.15 2021-25, >= 4/5 years, 2026 >= 0,
AND profitable before 2021. 9 of 68 pass:

- **IBS on US indices** (buy at the close when IBS = (close - low) / (high - low) < 0.2; sell at the
  next close or the first close above the previous day's high, max 5 days): 7 passes on SPX500 /
  NAS100 / US30; profitable before 2021 (PF 1.15-1.42 over 2001-20) and in 2026. European / Asian
  indices fail (GER40, UK100, FRA40, JPN225, AUS200), as in the published research (mostly a US
  effect). **The lead of this whole search.**
- EURGBP z-score (N20, H20): 1 of 4 versions, weak before 2021 (PF 1.08) - noise.
- UK100 seasonal months: lone pass of 18 seasonality runs - noise. Seasonality overall: PF 0.91 2021-25.
- AUDNZD / EURCHF / gold-silver mean reversion: fail (gold/silver loses heavily). NAS100 gap fade:
  PF 1.08-1.13, near miss.

**IBS with a realistic decision time** (`run_ibs_realistic.py`): the broker's daily candle closes at
17:00 NY (rollover, CFD halted), so the day is rebuilt from hourly bars as 18:00 -> 16:00 NY and
decided on the 16:00 price. Broker H1 is complete only from mid-2018. "Exit above the previous
high" passes on all three: SPX500 PF 1.88 (2018-20) / 1.75, 5/5 years (2021-25) / 1.68 (2026);
NAS100 1.71 / 1.48, 4/5 / 1.32; US30 1.19 / 1.29, 4/5 / 3.12. Dukascopy NAS100 (independent feed):
PF 1.50 2021-25, 3/5 years. "Next day" exits are weaker at 16:00 (PF ~1.1, 3/5 years).

Size and risk (daily version, 1x notional, no stop): SPX500 ~6%/yr, max DD -21 to -23%, worst
trade -11% (2008); NAS100 ~10-17%/yr, DD -17 to -31%. Monthly correlation with the live bots
+0.22 (SPX500) / +0.11 (NAS100). Live bots + IBS at 1x (monthly sum, ignores margin crowding):
avg month 4.19 -> 4.92 / 5.02 (2021-23), 7.89 -> 8.89 / 8.98 (2024-25), 7.00 -> 7.41 / 7.32 (2026);
max DD -13.7 -> -17.1 / -13.1, -15.4 -> -12.9 / -14.0, -8.3 -> -7.9 / -10.0 (SPX / NAS).
Not live: next step is a proper unit (16:00 NY decision on the broker feed, catastrophic stop,
margin in run_portfolio.py) and a dry-run on the demo.

### Nov 18 2026 - S&P 500 IBS built as a unit (magic 12349), whole-account tested, dry run started

`fxbot/strategies/ibs.py`, config `SPX500`, `run_ibs_portfolio.py`, `tests/test_ibs.py`.
- Matches the research version on the same broker H1 data (no stop: 231 vs 238 trades, sum of
  moves +111.0% vs +110.4%; the difference is same-day exit + re-entry, now "keep holding").
- Catastrophic stop, x 20-day average day range: 1.5x PF 1.22 (2021-25) / 2x 1.29 / 2.5x 1.39 /
  **3x 1.64, 5/5 years, 2026 1.74** / 4x 1.58. Any stop costs a little vs none; 3x kept.
- Whole account (fixed calendar months; real 10% margin, 12% risk cap, brake), avg month / max DD:

| SPX500 risk | 2021-23 | 2024-25 | 2026 | reshuffled 2021-25 median / p10 / 1-in-100 DD |
|---|---|---|---|---|
| 0 (today) | 5.05 / -17.7 | 7.03 / -20.6 | 11.79 / -12.7 | 5.31 / 4.35 / -23.4 |
| **2%** | **5.95 / -19.5** | **7.10 / -20.6** | **11.88 / -14.2** | **5.47 / 4.49 / -23.0** |
| 3% | 6.08 / -19.9 | 7.20 / -20.6 | 11.50 / -14.6 | 5.60 / 4.57 / -22.8 |

  2% passes the portfolio rule (all three periods up, DD within 2 points), narrowly; 3% lowers
  2026. The unit makes money alone in every period (+7.5R / +4.8R / +2.5R); with the 12% open-
  risk cap it blocks ~10 other trades in 2021-23. A modest diversifier, not a big boost.
- Dry run on the demo from Nov 18 (`run_spx_dryrun.bat`): live 16:00 NY values match the research
  calculation (Nov 17 IBS 0.37). Decide after ~15 signals whether to trade it on the demo.

## Nov 18 2026 - Trading costs: a raw-spread account is worth ~+0.2% a month; slippage costs ~-0.4%

`run_cost_test.py`: every unit re-run with each market's effective spread, whole-account replay at
live settings (SPX500 left out). Effective spread (pips) EUR / GBP / JPY / gold ($0.10) / SPX (0.1 pt):
A today 1.4 / 2.0 / 1.6 / 8 / 10; B typical raw-spread account (0.2 + $7/lot commission) 0.9 / 0.9 /
0.9 / 2.5 / 5; C half of today; D today + 0.5 pip slippage.

| scenario | avg R/trade 21-25 | reshuffled 2021-25: typical / unlucky month | 1-in-100 DD |
|---|---|---|---|
| A today | +0.290 | 5.35 / 4.36 | -23.1 |
| B raw-spread account | +0.305 | 5.55 / 4.55 | -23.3 |
| C half of today | +0.306 | 5.58 / 4.61 | -23.5 |
| D +0.5 pip slippage | +0.274 | 4.92 / 3.94 | -23.7 |

Every unit gains a little per trade with lower costs (USDJPY +0.31 -> +0.34R, EURUSD +0.14 -> +0.16R).
In the actual 2021-26 order the account path is sensitive (B: 5.88 / 6.70 / 12.61% vs A 5.05 / 7.03 /
11.80%: one period lower from which trades fit the margin / risk caps), so the reshuffles are the fair
comparison: +0.2% a month for a raw account, -0.4% a month if fills are 0.5 pip worse than the demo.
Smaller than lower gold margin (10% instead of 22%: +0.4 / +1.0 / +1.2% a month, same drawdowns).

## Nov 18 2026 (later) - SPX500 IBS to the demo; fractional index lots; more IBS indices, shelved ideas, round 4

**SPX500 IBS live on the demo at 2%** (`start_bots.bat` now starts it). Found while testing more
indices: index CFDs are $1 a point per contract and the bot sized in whole contracts, so a 1.5-
contract trade became 1 (and NAS100 / US30 trades with ~1,000-point stops became 0: skipped). The
broker allows 0.1 lots: `instrument.min_units: 0.1` now keeps fractional sizes (risk.units_floor,
mt5_broker._units, MarginGuard); FX and gold (whole minimums) are unchanged. Re-run with exact
sizing (`run_ibs_portfolio.py`): SPX500 at 2% avg month 5.05 / 7.03 / 11.80 -> 5.94 / 7.15 / 11.79,
max DD -17.7 / -20.6 / -12.7 -> -19.3 / -20.6 / -14.2; reshuffled typical 5.28 -> 5.42, unlucky
4.32 -> 4.40, 1-in-100 DD -23.4 -> -23.4. 2026 is now flat: a marginal addition; the demo decides.

**More IBS indices** (`run_ibs_indices.py`, same rules on NAS100 / US30, 0.1-lot sizing): alone
weaker (+0.059 / +0.045R a trade vs SPX500 +0.073R) and correlated with SPX500 (0.43-0.53 monthly).
Every combination is worse than SPX500 alone in the reshuffles (typical month 4.87-5.34 vs 5.45).
Rejected.

**Shelved near-misses vs today's account** (`run_candidates.py`, baseline live + SPX500 2%: 5.94 /
7.15 / 11.79, reshuffled 5.43): gold 10/5 sleeve 4.68 / 7.80 / 11.89 (reshuffled 5.74) - 2021-23
down (gold margin crowding); China A50 trend 5.96 / 6.86 / 11.54; UK oil trend 5.66 / 7.33 / 13.90
(reshuffled 5.59; 22 trades in 6 years, 2026 carries it); all three 4.82 / 7.31 / 13.47. None pass.

**Round 4** (`run_round4.py`; 1 of 18 "passes", not real):
- S&P 500 -> FX lead-lag (big SPX day -> AUDJPY / USDJPY / AUDUSD next day): loses 2000-20 in
  every version (PF 0.72-0.91).
- London 4 pm fix reversal (EUR / GBP / JPY, fade 15:30-16:00 into 16:30 / 17:00): PF 0.61-0.80.
- Turnaround Tuesday (buy a down Monday's close, sell Tuesday): strong 2000-20 on all three US
  indices (PF 1.48-2.01) but decayed since (2021-25 SPX500 1.00-1.34, US30 0.65-1.24); the lone
  pass (NAS100, Monday down > 0.5%) is 1 of 6 and is the same weak-close idea IBS already trades.
- Not testable on this account: VIX ETFs and every ETF CFD are trade mode "disabled"; no crypto,
  no bond CFDs.

## Nov 20 2026 - USDJPY breakout: enter earlier? Rejected (run_jpy_entry.py, run_jpy_entry_portfolio.py)

Prompted by Nov 19 (bought 159.898, ~52 pips above the open; it went 6 pips further and stopped out).
On the live rules, a closer level (k) or 5-min candles:
* Alone, every k 0.5-1.0 passes; k 0.6 has the most total R (2021-25 +57.5R vs +47.1R live, 2026
  +25.8R vs +22.8R) but from 2.2x the trades at about half the edge each (avgR 0.17 vs 0.31).
* Whole account (4% risk, caps, SPX500 2%), avg month 2021-23 / 2024-25 / 2026:
  k 0.9 (live) 5.94 / 7.15 / 11.79, DD -19.3 / -20.6 / -14.2, MC typical 5.44%
  k 0.8 4.11 / 5.99 / 10.10;  k 0.7 2.95 / 6.16 / 9.46;  k 0.6 5.83 / 6.07 / 11.79;
  k 0.5 4.48 / 8.71 / 9.25 (DD -21.7 / -22.2 / -16.5), MC typical 4.24-4.99% for all.
* 5-min candles: lower PF than 15-min at every k (e.g. k 0.9: 1.55 vs 1.68).
Verdict: k 0.9 on 15-min stays. Earlier entries catch more noise; the weaker trades take risk and
margin room from the better ones. Nov 19 was an ordinary loss of the rules, not a late entry.

## Dec 3 2026 - Stochastic oscillator: nothing beats the live rules (run_stochastic.py)

Never tested here before. Fast %K(n) = (close - n-day low) / (n-day high - n-day low); with n = 1
it is IBS. Round-3 method: broker daily bars (FX from 1993, gold 2006; indices on the 16:00 NY
price from broker H1, mid-2018), 2x spread, 6%/yr financing on index / gold, unlevered.
Pass rule fixed before the run: PF >= 1.15 2021-25 with 4/5 years up, 2026 not negative,
profitable before 2021, AND better than the live rule on that market. 106 rules.
* **A. Index dip-buying (SPX500 / NAS100 / US30), %K(1=IBS / 3 / 5 / 9 / 14) < 20:** 33 pass,
  but they are IBS again (64-71% of %K(3)/%K(5) signals are IBS signals too) and weaker: SPX500
  live IBS 11.95 %/yr 2021-25 (PF 1.75), 2026 +6.8; best stochastic %K(3) 10.38 (PF 1.87), 2026
  +3.2. Longer lookbacks (9, 14) lose before 2021. "IBS or %K(3/5)" adds ~1 %/yr on 2021-25 but
  is worse before 2021 and in 2026 on all three indices.
* **B. GBPUSD pullback trigger:** live RSI-2 10/90 2021-25 2.54 %/yr (PF 2.02); %K(9) / %K(14)
  10/90 pass but weaker (1.40 / 1.26 %/yr). 20/80 thresholds fail. EURUSD: nothing passes.
* **C. Classic slow-stochastic crossover (5/14,3,3), 5 live markets, with / without the 200-day
  trend:** 0 of 20 pass. Gold and SPX500 crossovers lose heavily (2026 gold -32 %/yr).
Verdict: rejected. The stochastic's only edge here is the weak-close bounce IBS already trades.

## Dec 3 2026 - Max 4 markets: SPX500 removed (run_drop_market.py)

Whole account (live risk per unit, brake, caps, real margin), avg month 2021-23 / 2024-25 / 2026,
max DD, and 500 reshuffles of 2021-25 (median month, 1-in-100 DD):

| Markets | Avg month | Max DD | Reshuffled median / 1-in-100 DD |
|---|---|---|---|
| All 5 | 5.94 / 7.15 / 11.84 | -19.3 / -20.6 / -14.2 | 5.53 / -23.3 |
| without SPX500 | 5.05 / 7.03 / 11.65 | -17.7 / -20.6 / -12.7 | 5.28 / -23.4 |
| without EURUSD | 4.02 / 7.24 / 11.42 | -16.9 / -18.8 / -13.7 | 5.11 / -22.7 |
| without GBPUSD | 4.01 / 5.27 / 10.99 | -18.9 / -17.8 / -9.4 | 4.47 / -22.0 |
| without USDJPY | 2.66 / 6.46 / 4.86 | -20.1 / -18.6 / -8.6 | 4.36 / -22.5 |
| without XAUUSD | 4.41 / 3.52 / 1.47 | -16.6 / -20.1 / -4.1 | 3.84 / -23.7 |

SPX500 costs the least to drop (smallest P/L of the 5 in every period: 15.9k / 15.0k / 3.0k CAD on
a 50k start) and it was the newest, least-proven unit. EURUSD is the runner-up (better 2024-25 and
lower drawdowns without it, but 2021-23 falls 5.94 -> 4.02). Live from Dec 3 2026: EURUSD, GBPUSD,
XAUUSD, USDJPY. SPX500's config block is commented out in config.yaml.

## Dec 3 2026 - Stochastic brief S0-S6 (run_stochlab.py, stochlab/): all 7 rejected

Strategies from an outside research brief (classic OB/OS reverse; + 90-day midpoint filter; + H4/H1
candle or EMA trend; + MACD; contrarian Keltner; two stochastics; %K/%D cross + trend + ATR trail).
Each is a module in `stochlab/` with a shared harness (signal on close, fill next open, stops inside
the bar, no higher-timeframe lookahead - unit tests in tests/test_stochlab.py). S7 (OU pairs) skipped:
directional bots, and z-score spread reversion already failed in round 3.
Protocol: EURUSD broker 1h 2010-2026 (2021 filled from histdata; USDJPY's Jan-Sep 2025 gap too),
60/20/20 train / validation / untouched test; 86 configs (small grids, whole surface reported);
costs 1x = 1.8 pips EURUSD (2.4 GBP, 2.0 JPY), and 2x; walk-forward (best 3-year Sharpe, trade the
next year, 2013-26); deflated Sharpe; 1,000-run random-entry benchmark; ADX / volatility regimes;
GBPUSD / USDJPY with EURUSD-chosen settings; EURUSD 15-min 2021-26 with its own selection.
Decision rule fixed before the run: test net > 0 at 2x, beats S0, beats random p95, walk-forward
net > 0 with >= 60% of years up.

| Strategy (params) | Train Sharpe 1x | Test 2x net / PF | vs random | Walk-forward 2x | DSR |
|---|---|---|---|---|---|
| S0 OB/OS reverse (4) | -0.18 | -19.5% / 0.80 | 48% | -116%, 1/15 yrs | 0.00 |
| S1 + midpoint (6) | -0.02 | -6.9% / 0.85 | 58% | -31%, 5/15 | 0.01 |
| S2 + HTF trend (8) | -0.07 | -11.0% / 0.60 | 15% | -38%, 1/15 | 0.00 |
| S3 + MACD (7) | -0.49 | -2.7% / 0.89 | 81% | -44%, 3/15 | 0.00 |
| S4 Keltner contrarian (7) | -0.04 | -11.9% / 0.65 | 51% | -38%, 3/15 | 0.01 |
| S5 two stochastics (9) | -0.28 | -2.1% / 0.95 | 97% | -39%, 5/15 | 0.00 |
| S6 cross + trend + ATR (10) | -0.57 | -6.2% / 0.85 | 61% | -43%, 4/15 | 0.00 |

(unlevered % of position; EURUSD buy & hold: train -24%, test +1.6%)
* None of the 86 EURUSD 1h configs has a positive train Sharpe even at 1x costs. 15-min: 2 of 86,
  0 positive on the test at 2x; every strategy loses every walk-forward year (0/4).
* GBPUSD / USDJPY: every strategy loses over 2010-26 at 2x (PF 0.65-0.99).
* The published claims did not reproduce: S1's midpoint filter only cuts S0's losses (fewer trades),
  the inverted filter does no worse; S2's HTF filter makes it worse; S6 (gold 2h, PF 1.65 in its
  source) has PF 0.76 on EURUSD train. Regimes: losses are worst in ranging markets (ADX < 20) for
  S0-S2 and S5 - the opposite of the textbook claim that stochastics suit ranges.
Verdict: no stochastic rule, filtered or not, has an edge on these FX pairs after costs.

## Dec 3 2026 - Documented FX edges + "the box method" (run_fx_edges.py): 0 of 82 pass

Pass (fixed before the run, round-3 verdict at 1x costs + net positive 2021-26 at 2x).
* **L1 time of day** (Breedon & Ranaldo 2013: currencies weaken in their own trading hours),
  sessions fixed from the paper, 1h 2010-26: the EURUSD European-hours short still has the sign
  (+1.6 bp gross a trade) but it is smaller than the 1.8-pip cost (PF 0.92 2021-25). USDJPY / AUDUSD:
  wrong sign. 12 of 12 lose.
* **L2 time-series momentum** (9 currencies vs USD, 10% vol each, 1/3/12-month and ensemble,
  1993-2026): PF 1.14-1.33 before 2021 (price only), PF 0.67-0.82 2021-25, worse with carry. The
  literature's fading of FX trend, again.
* **L3 value** (5-year reversal, long 3 cheapest / short 3 dearest): PF 1.25 before 2021, 0.86
  2021-25 (2/5 years up), 2026 +5%. Value + momentum 50/50: PF 1.35 before 2021, 0.66 2021-25.
* **B1 box fade** (previous FX day's high / low box; buy the bottom 20-30% or a sweep back inside,
  target midpoint or far edge, 36 versions on EUR / GBP / JPY): PF 0.58-0.91 2021-25, losing before
  2021 too; ~0 gross edge a trade.
* **B2 box breakout**: PF 0.72-0.98 (same as the old previous-day breakout).
* **B3 Darvas box** (daily, 1993-2026): best USDJPY N=55 trail 10 days (PF 1.78 before 2021, 1.43
  2021-25 with 4/5 years up) but 2026 -3% (PF 0) -> fails; EURUSD N=55/20 PF 1.46 but 2/5 years.
  Close cousins of daily Donchian trend, already rejected on FX majors.
Verdict: nothing new. The forex edges that work here are the ones already live: London
breakout / sweep (session-open order flow) and the USDJPY volatility breakout.

## Dec 3 2026 - USDJPY Darvas box on the whole account (run_darvas_portfolio.py): rejected

The run_fx_edges.py near-miss (USDJPY Darvas N=55, trail 10 days) was measured on the broker's D1
file, which has only 72 days of 2025. Rebuilt from the gap-filled H1 (2010-2026, days from 22:00 UTC)
it is +0.08R a trade since 2010 but R by year 2021-26 = +1.4 / 0.0 / -1.9 / -1.0 / -1.0 / -0.6.
Whole account (4 markets + Darvas at 2/3/4% risk, price only and with the USD-JPY rate gap minus a 1%
markup; 55/10, 55/20, 20/10): baseline avg month 5.05 / 7.03 / 11.65, reshuffled typical 5.24. Every
one of 18 variants is lower in 2024-25 and 2026, nearly all lower in 2021-23 and deeper there (e.g.
55/10 at 4%: 5.10 / 6.36 / 11.13, DD -19.7 vs -17.7; reshuffled 5.06). 0 of 18 pass.

## Dec 3 2026 - Smart exits on the intraday strategies (run_smart_exit.py): rejected

Close a trade when the market says the move is done (only while in profit; never later than
the live exits). Live engine, real strategies, R at 1% risk, 2021-23 / 2024-25 histdata, 2026 broker.
Rules: give-back (best open profit >= 1 / 1.5R, then back to 50% / 33% of it), stall (>= 0.5 / 1R
and no new best for 1 / 2 / 4 h), strong reversal candle (body >= 1 / 1.5 x candle ATR), RSI(14)
falling back from 70 / 80, take profit at +1R, half at +1R. 18 rules x EURUSD / GBPUSD / USDJPY.
Pass = more total R than the live exits in ALL three periods.
* 1 of 54 passes: GBPUSD give-back 1.5R / 50% (+1.7 / +0.6 / +1.2R from 14 exits in 5 years).
  Its neighbours fail (1.5R / 33%: -0.3R 2024-25; 1.0R / 50%: -2.9R), the same rule loses on EURUSD
  and costs USDJPY -1.9 / -7.2 / -1.4R. One pass in 54 is what chance gives: not adopted.
* USDJPY is hurt by every rule (e.g. take profit at +1R: -21.0 / -5.5 / -13.5R; RSI 70: -10.0R
  2021-23): its profit comes from the few days that run all the way to 21:00.
* Stall / RSI / reversal exits fire often (30-160 times) and mostly cut winners that were pausing.
Verdict: the live exits stay (London: 2R target + 16:00 / 20:00; USDJPY: breakeven at +1R, 21:00).

## Dec 3 2026 - Gold trend sized by volatility (`run_gold_vol.py`): not adopted

Found by slicing the 2021-25 trades (~150 slices, so expect ~7 false positives): gold entries
when daily ATR/close ranked in the bottom third of the past year averaged +1.45R (44 trades),
top third +0.08R (31). Simple 2006-20 daily Donchian showed the same order (+0.51 / +0.03R).
Whole account (4 markets, replay + risk brake, MC 500), avg month 2021-23 / 2024-25 / 2026:

| variant              | month %            | max DD %             | MC typical | pass |
|----------------------|--------------------|----------------------|------------|------|
| baseline             | 5.05 / 7.03 / 11.65 | -17.7 / -20.6 / -12.7 | 5.28      |      |
| skip top third       | 5.06 / 7.11 / 12.06 | -17.9 / -20.6 / -12.7 | 5.24      | yes  |
| half top third       | 4.80 / 7.01 / 11.86 | -18.2 / -20.6 / -12.7 | 5.42      | no   |
| skip top fifth       | 4.90 / 6.71 / 12.06 | -17.7 / -20.6 / -12.7 | 5.14      | no   |
| half top fifth       | 4.82 / 6.81 / 11.86 | -17.7 / -20.6 / -12.7 | 5.31      | no   |
| x1.5 bottom third    | 5.37 / 7.34 / 11.65 | -18.2 / -20.6 / -12.7 | 5.62      | no (2026 tie) |
| x1.5 low, half high  | 5.14 / 7.31 / 11.86 | -18.0 / -20.6 / -12.7 | 5.76      | yes  |

Independent check, real engine on broker gold H1 2018-20 (never used): low +0.51R (17), mid
+0.76R (25), high +0.13R (17); baseline 30.1R, skip top third 27.8R, x1.5 low/half high 33.3R.
Verdict: skipping volatile entries throws away profitable trades out of sample (both "skip" and
"half" lose R in 2018-20); the 2026 gains of the passing rows come from shrinking one -1R March
trade. Upsizing quiet entries helps in and out of sample (+4R in 2018-20) but is small
(+0.1-0.3%/month), the low/mid order flipped in 2018-20, and it pushes gold risk to 6% per trade
on the market that already makes ~3/4 of the profit. Live rules unchanged.

## Dec 4 2026 - Risk per strategy (`research/run_risk_mix.py`): live 4% everywhere kept

Each group (London, GBP dip-buy, gold, USDJPY) at 2/3/4/5/6% risk, all 625 mixes, whole account
with the live brake, open-risk cap, margin and leverage limits. Live (all 4%): 5.05 / 7.03 / 11.65%
avg month, max DD -17.7 / -20.6 / -12.7.
- 49 mixes pass the usual rule on the real trade order (best: London 6, dip 3, gold 3, USDJPY 6:
  5.79 / 7.80 / 12.21%), 4 with no deeper drop anywhere. Walk-forward pick from 2021-23 alone
  (London 6, dip 2, gold 4, USDJPY 4) also held up on 2024-25 / 2026 (7.37 / 12.25%).
- But the paired reshuffle (600 orderings of the 2021-25 trades, same orderings for every mix):
  every mix tested lands at a typical 5.19-5.28% a month (live 5.26%), unlucky 1-in-10 4.05-4.32%
  (live 4.26%), 1-in-100 drop -23.1 to -23.3% (live -23.2%). The gains above are the luck of the
  actual order of trades. The brake (absolute 2/1/0.5% caps), 12% open-risk cap and margin cap
  flatten any mix. Rejected; nothing to gain from per-strategy risk.

## Dec 4 2026 - Why the strategies lose; indicator filters (`research/run_loss_study.py`): 0 of 19 pass

How the losses happen (2021-25): London 50% win, avg win +0.97R / loss -0.67R, 54% of losses
full stops, 21% of those inside 2 h, longest losing run 10. USDJPY 42% win, +1.72 / -0.70R,
67% full stops, 38% inside 2 h (fast fakeouts). Gold 61% win, +1.73 / -0.70R (trailing stops
make most losses partial). Dip-buy 72% win, +0.43 / -0.68R. EUR + GBP London trades the same day
the same way (14% of London days) average +0.29R vs +0.11R otherwise: not a hidden double risk.

Indicators at entry (no lookahead): daily ADX(14), dollar confirmation from the other two dollar
pairs, 200-day and 50-day trend, volatility tercile, stretch from the 20-day average. Buckets flip
between 2021-23 and 2024-26 (gold with ADX < 20: -0.10R -> +2.61R; USDJPY with ADX 20-30: +1.32R ->
+0.16R). 15 filters fixed in advance (skip / half size on ADX, dollar, 200-day trend, same-day EUR+GBP,
stretch, volatility): none pass; each helps one period and costs another. Three patterns that did
hold in both halves (London when yesterday closed on the wrong side of the 50-day average: -0.10 /
-0.01R; dip-buys not below the 20-day average: -0.28 / -0.07R; USDJPY in its top volatility third:
+0.20 / +0.01R), tested on the whole account even though found on all the data: none pass
(e.g. USDJPY skip: 4.52 / 6.44 / 13.58% vs 5.05 / 7.03 / 11.65%); all three together 5.21 / 6.43 / 13.02%.
Losses are the cost of the winners: any rule that skips losers skips about as much winning R.

## Dec 4 2026: London Breakout entry time (research/run_breakout_timing.py)

Prompted by the Dec 4 GBPUSD sell: broke down at 08:45, entered 10:35 after a bounce, stopped by
NFP. Breakout only (Sweep and the rest live), whole account at 4%, avg month / worst drop:

| Entry | 2021-23 | 2024-25 | 2026 | Breakout trades / R (2021-23) |
|---|---|---|---|---|
| **10:30 (live)** | **4.90 / -17.7** | **7.03 / -20.6** | 10.44 / -12.7 | 181 / +27.5R |
| first close outside | 1.34 / -24.5 | 6.26 / -24.9 | 5.10 / -19.9 | 426 / +4.2R |
| 09:00 | 1.57 / -20.4 | 5.57 / -20.8 | 11.36 / -10.0 | 195 / -3.3R |
| 09:30 | 2.19 / -20.1 | 5.21 / -21.3 | 12.26 / -8.4 | 220 / +7.1R |
| 10:00 | 2.97 / -21.4 | 5.46 / -22.8 | 11.47 / -8.4 | 202 / +11.6R |

0 of 4 pass. Entering on the first break more than doubles the trades and keeps only a sixth of the
R: most early breaks fall back into the range, and the 10:30 "still outside?" check is what filters
them. Earlier decision times only win in 2026. On Dec 4 itself an 08:45 entry would have been at
1.29254 vs 1.29251: same trade. Live 10:30 kept.

### Round 2: stops measured from the entry price, with and without the 10:30 wait

Asked for after the Dec 4 trade: stop a fixed distance from the entry instead of at the range
wall, and entering on the first break. Target always 2 x the stop distance. Whole account at 4%,
avg month / worst drop; Breakout win rate and R in 2021-23:

| Entry / stop | 2021-23 | 2024-25 | 2026 | Win %, R (2021-23) |
|---|---|---|---|---|
| **10:30, range wall (live)** | **4.90 / -17.7** | **7.03 / -20.6** | 10.44 / -12.7 | 50%, +27.5R |
| 10:30, range middle | 2.38 / -18.6 | 4.16 / -23.0 | 10.88 / -10.7 | 35%, +8.5R |
| 10:30, 3 x ATR | 4.15 / -13.9 | 4.55 / -20.5 | 10.16 / -9.8 | 36%, +12.6R |
| 10:30, 6 x ATR | 4.22 / -21.4 | 5.55 / -20.6 | 10.40 / -14.6 | 50%, +17.2R |
| 10:30, 20 pips | 2.65 / -20.9 | 3.31 / -21.8 | 10.09 / -13.5 | 30%, +0.7R |
| 10:30, 30 pips | 4.84 / -18.5 | 5.22 / -20.1 | 10.22 / -11.1 | 43%, +20.7R |
| first break, range wall | 1.34 / -24.5 | 6.26 / -24.9 | 5.10 / -19.9 | 42%, +4.2R |
| first break, range middle | -0.99 / -28.1 | 5.12 / -22.1 | 5.60 / -16.5 | 27%, -54.0R |
| first break, 3 x ATR | -1.70 / -18.3 | 4.70 / -22.3 | 5.63 / -16.7 | 26%, -59.5R |
| first break, 6 x ATR | -0.33 / -28.1 | 6.79 / -25.3 | 5.05 / -18.3 | 40%, -21.1R |
| first break, 20 pips | -0.94 / -28.0 | 2.97 / -22.8 | 5.04 / -17.9 | 24%, -64.4R |
| first break, 30 pips | 0.63 / -28.1 | 4.52 / -25.4 | 5.02 / -17.9 | 35%, -21.5R |

0 of 11 pass. Tighter stops from the entry get hit by normal noise (win rate 24-36%); the range
wall is where the breakout is actually proven wrong. Without the wait every stop type loses money
in 2021-23. Live (10:30, range wall) kept.

## Dec 4 2026: more risk with looser limits (research/run_risk_limits.py)

Five markets (SPX500 back, at half the FX risk). Grid: risk 4-8% x open-risk cap 12-30% x brake
(live / scaled with risk / loose: brakes at 12/20/25% / off) x margin cap 70/85% x max leverage
14/20 = 400 settings on 2021-23 / 2024-25 / 2026, then 300 reshuffled 2021-25 orders (paired).
169 raise the avg month in all 3 periods, 23 of them without a drop more than 2 points deeper.

Finding: the MARGIN cap is what holds returns back (gold uses 22% margin), not the risk %.

| Setting (risk / open cap / brake / margin / leverage) | 2021-23 | 2024-25 | 2026 | Reshuffled typical / unlucky | 1-in-100 drop |
|---|---|---|---|---|---|
| live 4 / 12 / live / 70 / 14 | 5.94 / -19.3 | 6.88 / -20.6 | 11.84 / -14.2 | 5.55 / 4.51 | -23.7 |
| 4 / 12 / live / 80 / 14 | 6.20 / -19.5 | 7.38 / -20.6 | 12.06 / -14.7 | 5.82 / 4.81 | -23.2 |
| 5 / 16 / live / 75 / 14 | 6.12 / -19.1 | 8.19 / -20.2 | 11.97 / -14.7 | 5.84 / 4.75 | -23.8 |
| **5 / 16 / live / 80 / 14** | **6.74 / -19.5** | **8.35 / -20.2** | **12.32 / -15.2** | **6.04 / 4.81** | **-23.4** |
| 5 / 16 / live / 85 / 14 | 6.84 / -19.9 | 8.83 / -20.2 | 12.70 / -15.4 | 6.12 / 4.93 | -23.3 |
| 6 / 20 / scaled / 80 / 14 | 6.50 / -23.5 | 8.95 / -23.6 | 13.12 / -13.7 | 6.52 / 5.07 | -26.7 |
| 6 / 25 / loose / 80 / 20 | 7.67 / -25.0 | 9.22 / -27.1 | 14.29 / -15.0 | 7.01 / 5.13 | -28.8 |
| 6 / 25 / loose / 85 / 20 (top) | 8.20 / -25.0 | 9.51 / -27.4 | 15.01 / -15.9 | 7.25 / 5.46 | -28.7 |
| brake off (any) | | 2024-25 -12 to -15 | | unlucky -1.8 to 1.6 | -32 to -37, 14-52% past -30 |

Brake off is ruled out (2024-25 loses money, up to half of reshuffles pass -30%). The loose brake
gives the most but its typical drop (-26%) sits next to the -28% emergency stop. The sweet spot is
5% risk, 16% open cap, live brake, 80% margin: better in every period and on reshuffles with the
same drops. Caveat the simulator does not model: margin is checked only at entry. At 80% used, if
every open trade hit its stop together (16% open risk), the margin level would fall to ~105%
(FOREX.com margin call 120%, stop-out 100%); at 70% it is ~120%, at 75% ~112%. Gaps past the stop
(weekend gold, news) could push that below 100%. Decision left to the user.

## Dec 4 2026: "Aggressive max" applied (user's choice) + $5k start (research/run_small_account.py)

Emergency stop per setting (1,000 reshuffles, no stop): deepest drop live -24.1 (28 is enough),
Sweet -24, Middle -27.8 (-> 35), Aggressive -31.8 (-> 35), Aggressive max -32.2 (-> 40), brake off
-56.1 (2024-25 actual -40.4). Applied: 6% risk (SPX500 3%), open cap 25%, brake 12/20/25% ->
3/1.5/0.75%, margin cap 85%, max leverage 20, emergency stop 40%, daily loss limit 9% (the sim has
none; 9 keeps 1.5 full losses as before). Gold min size 1 oz -> 0.1 oz (broker step).

$5,000 start, rounded to minimum sizes (FX 1,000 units, gold 0.1 oz, SPX 0.1), each period from $5k:

| | 2021-23 | 2024-25 | 2026 |
|---|---|---|---|
| old live, gold 1 oz | 4.55%/mo, -18.7% | 6.86%, -20.7% | 11.55%, -14.2% |
| old live, gold 0.1 oz | 5.91%, -19.3% | 6.92%, -20.4% | 11.70%, -14.2% |
| Aggressive max, gold 0.1 oz | 8.14%, -25.0% ($83.5k) | 9.45%, -27.3% ($47.8k) | 14.94%, -15.8% ($23.1k) |

Worst month -13.8%. Small accounts skip some FX trades in drawdowns (0.75% of a small balance is
below one micro lot). Margin caveat in config.yaml (worst case ~88% margin level).

## Dec 4 2026: audit of "Aggressive max" (research/run_risk_audit.py)

1. Walk-forward: choosing among the 400 settings on 2021-23 alone picks "brake off, 7%", which
   LOSES -12%/month in 2024-25 (drop -29%). Aggressive max ranked 15th on 2021-23. Loosening the
   brake only looks safe because 2024-25 was seen when choosing.
2. Edge decay (avg R per trade is +0.249; every trade lowered by k, 300 reshuffles):
   k=0.1: old live 2.36%/mo (1-in-100 -26.6%), Sweet 80 2.41 (-27.0), Aggressive 2.77 (-35.2),
   Aggressive max 2.90 (-35.4). k=0.2: all ~0%/mo; old live / Sweet -28.8%, Aggressive -36.6,
   Aggressive max -40.7 with the -40% stop hit in 12%. k=0.3: all lose; old live -29.3%,
   Aggressive max hits the stop in 100%. Extra risk pays +1.7%/mo if the edge holds, +0.5 if it is
   40% smaller, and costs 8-12 extra points of drop if it is mostly gone.
3. All-stops margin level in the actual history: old live never below 127%; Sweet 80 / Aggressive
   (80% cap) lowest 105-110%, never below 100%; Aggressive max (85%) below 100% at 6 entries (worst
   98.6%: gold main + add-ons + SPX500), below the 120% margin call at 318 entries.
4. Days with a realised loss <= -9%: 2 in 2021-23 at Aggressive max (<= -6%: 28 in 2021-26).
5. Most risk ever open at once: 16.2% (margin binds first); a 25% vs 18% open cap gives identical
   results, so 18% costs nothing and caps unseen clustering.

## Dec 11 2026 - Profit lock on GBPUSD Pullback and SPX500 IBS (`research/run_protect_stop.py`): not adopted

The only two live strategies without a breakeven / trailing stop (London and USDJPY already move
to breakeven at +1R; gold trails). Rule: once an H1 candle closes +T R in profit, stop -> entry
+ L R, once per trade (fxbot/strategies/proposal.py `lock_profit`, config `protect_at_r` /
`protect_lock_r`, off by default). Live engine, broker H1, 1% risk. Total R per period:

| | 2019-20 | 2021-23 | 2024-25 | 2026 |
|---|---|---|---|---|
| Pullback, no lock | -0.6 | +5.2 | +3.2 | +1.5 |
| Pullback, +0.5R -> +0.1R | -0.1 | +6.0 | +1.4 | +1.5 |
| Pullback, +1R -> +0.1R | -0.6 | +5.2 | +3.1 | +1.5 |
| Pullback, +1R -> +0.5R | -0.6 | +5.2 | +3.5 | +1.5 |
| IBS, no lock | +4.2 | +7.5 | +5.2 | +1.8 |
| IBS, +0.5R -> +0.1R | +4.5 | +6.8 | +4.6 | +1.8 |
| IBS, +1R and above (any lock) | identical to no lock | | | |

No variant beats no-lock in every period. At +1R or more it changes almost nothing (Pullback
+/-0.3R in 8 years, IBS 0.0R): trades that reach +1R hit their own exit (5-day average /
previous high) before they could come back to entry. At +0.5R it cuts 2024-25 winners.
Kept in the code, off; +1R -> +0.1R costs ~0.1R over 8 years if wanted as insurance.

Full grid (60 rules each: trigger +0.25..+3R, every lock below it, results/protect_stop.csv).
Pullback, no lock +9.3R total: best +1R -> lock +0.75R = +10.2R (-0.3 / +5.2 / +3.8 / +1.5),
better in 2 periods, worse in none (~1-2 trades of difference in 8 years); +0.5R -> +0.25R
also +10.2R but worse in 2024-25. SPX500: every rule from +1R up is identical to no lock
(+18.7R); nothing beats it. Still off pending the user's choice.

Dec 22 2026: turned ON for GBPUSD Pullback only (+1R -> lock +0.75R), the user's choice, knowing
the edge is small (~1-2 trades in 8 years, best of 60 rules so partly luck). SPX500 stays off.

## Dec 18 2026 - All-stops margin floor (`live.margin_stress_floor_pct`, research/run_small_account.py)

Before each entry: if every open trade and the new one hit their stops, equity / margin must stay
>= the floor, else the new trade is shrunk or skipped (MarginGuard). FOREX.com demo: margin call
120%, stop-out 100%. Full 2021-2026 continuous, minimum lot sizes, aggressive_max:

| floor | $500 end | avg month | $50k avg month | entries < 100% all-stops |
|---|---|---|---|---|
| off | $189,772 | +8.72% | +9.08% | 2 ($500) / 6 ($50k) |
| 100% | $189,691 | +8.72% | +9.08% | 0 |
| 105% | $188,580 | +8.71% | +8.82% | 0 |
| 110% | $146,694 | +8.33% | +8.65% | 0 |
| 120% | $121,153 | +8.04% | +8.40% | 0 |
| aggressive (no floor) | $161,959 | +8.48% | +8.66% | 0 (lowest 107%) |

Adopted 105% (small cushion over the 100% stop-out for slippage / spreads): almost no cost; the
end balances are path-dependent (one shrunk or skipped trade changes the compounding after it).

## Dec 24 2026 - Drops with open trades counted (`research/run_open_drawdown.py`)

`run_portfolio.replay` books P/L at the exit, so its peak and brake only see closed trades; the live
bot measures both on equity, open trades included. Same cached trades, one continuous run 2021 to
Nov 2026 from 50,000 (SPX500 open P/L not marked; no daily loss limit or all-stops margin floor):

| Profile | Avg month, brake on closed trades | Avg month, brake on equity (live) | Worst drop (live) | Time > 12% / 20% down |
|---|---|---|---|---|
| classic | 6.73% | 6.07% | -21.2% | 22% / 2% |
| sweet80 | 7.86% | 5.83% | -20.9% | 26% / 2% |
| aggressive | 8.76% | 7.86% | -28.4% | 35% / 11% |
| aggressive_max (in use) | 9.19% | 8.40% | -28.7% | 36% / 13% |

The live brake comes on earlier than the tests assumed (gold gives back open profit), which costs
0.7-2.0% a month. sweet80 no longer beats classic. No setting changed.

## Dec 24 2026 - Second look at the rejected strategies, plus new ideas: nothing added

595 new variants, rules fixed before testing, 2024-26 hidden until a final exam, real costs. Index and
commodity data are public prices with estimated spreads.

| Search | Variants | Result |
|---|---|---|
| Rejected families retested (30 families) | 199 | 1 near miss, 1 failed exam |
| New ideas (16 families) | 127 | 1 failed exam (gold before US holidays) |
| Combining rejects (votes, baskets, pairs, walk-forward, ridge, filters) | 269 | none passed the screen |

Nothing survived the correction for the number of tries.
- **Near miss: RSI-2 below 5 above the 100-day average, buy only, 10 indices.** +0.05 to +0.10R in every
  period, but ~1.6R a year, and t falls to 0.8 at double cost. On the full 2021-26 account at 3% risk:
  8.17% -> 7.87% a month, worst drop -27.7% -> -28.1%. US indices only gives 8.59%, picked in hindsight.
- **Skip a live trade against the daily FVG state (20 days):** better 2021-23, but 5, 10, 30 and 40 days show
  nothing. Not used.
- Not testable here: 1-minute, intraday index, COT, carry, news and single-stock ideas.
- Test-kit flaws found: trades open at the end were dropped, same-bar reversals were skipped, and monthly
  systems could trade every second month. Affected runs were redone, except same-bar reversals in the
  new-ideas trend basket. No verdict changed.

## Dec 24 2026 - Risk brake on closed trades instead of equity: ADOPTED (`research/run_brake_basis.py`)

One continuous run 2021 to Nov 2026 from 50,000, 870 cached trades, aggressive_max; sizing and the 40%
emergency stop stay on equity except in "old backtest". Same gaps as run_open_drawdown.py.

| Brake counts | Avg month | Worst drop | Time > 20% down | Trades at reduced risk |
|---|---|---|---|---|
| open trades too (before) | 8.40% | -28.7% | 13% | 36% |
| **closed trades only (now)** | 8.92% | -29.7% | 10% | 24% |
| old backtest (sizing on balance too) | 9.19% | -29.6% | 8% | 24% |
| no brake | 6.86% | -40.2% | 30% | 0% |

- 100 reruns without a random 10% of trades: more per month in 94% (typically +0.53%), a deeper drop in 85%
  (typically 1.7 points); bad-case (1 in 20) worst drop -32.9% vs -29.7%. Part of the gain is simply more risk.
- Starting the equity brake 2 / 4 / 6 points later: 8.10 / 8.85 / 9.16%, drops -29.1 / -30.9 / -32.5%. Noisy.
- Setting: `live.brake_basis: closed`; `equity` goes back.
