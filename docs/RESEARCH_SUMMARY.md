# MoneyPrinter2 Research in brief

What was tested, what made it in, and why most ideas failed. Every test in full: docs/RESEARCH_LOG.md.

> **How every idea is tested.** Real spreads and slippage, rules fixed before testing. Judged on
> 2021–23, then checked once on 2024–25 and on 2026 broker data no setting was ever tuned on.
> For the whole account it must raise the average month in **all three periods** without making
> the worst drop more than 2 points deeper. Anything that only works on the data it was found on is rejected.

## What made it in

| Change | Why it was kept |
|---|---|
| USDJPY volatility breakout | all 96 tested settings profitable; moves independently of the rest |
| Gold add-on positions at +0.5R | average month 3.9% → 4.9%, same worst drop |
| London Breakout exit 16:00 → 20:00 | profit factor 1.30 → 1.39 |
| EURUSD on 15-min candles | profit factor 1.30 → 1.48 |
| USDJPY second try after a stop-out | +7.5R over 2021–25, 2026 unchanged |
| Risk brake | no reshuffled 2021–25 path past −30% (flat 3% risk: 40% chance) |
| SPX500 dip-buy | passed, ran on the demo for 2 weeks, removed to keep four markets |

## What didn't

<!-- chart:research -->

| Idea | Verdict |
|---|---|
| Live strategies on 45 other markets (indices, metals, oil, 17 FX pairs) | 2 thin passes, too weak to trade |
| Smart-money / ICT patterns (FVG, CRT, order blocks) | 0 of 440 variants |
| Stochastic oscillator, box / Darvas methods, documented FX edges | 0 of 297 |
| Smart exits (lock in profit, stall, take half at 1R) | 1 of 54: what chance alone gives |
| Bigger targets, trailing stops on London trades | all below the 2R target + 20:00 exit |
| Calendar effects, news trading, carry trade, COT positioning, weekend gaps | none passed |
| Gold sized by volatility | 2 of 6 passed, but cut profit on 2018–20 data |
| Stopping after losses, closing trades early when they start badly | lower returns, no smaller drops |
| Different risk per strategy (625 mixes of 2–6%) | same as 4% everywhere once trade order is reshuffled |
| Indicator filters to skip losers (ADX, dollar, trend, volatility, stretch) | 0 of 19: each skips as much winning R as losing |
| Entering the London Breakout earlier, or stops a fixed distance from the entry | 0 of 15: early breaks mostly fail; tighter stops get hit by noise |

## Why most ideas fail

- **57%** of strategies tried had no edge even before costs: coin flips no filter can fix.
- **12%** had a small edge eaten by the spread (mostly fast strategies trading 100–200 times a year).
- **11%** worked. The live bots are drawn from this group.
- The cost of a trade is about a quarter of a typical 1-hour EURUSD move, but more than a whole
  5-minute move. That is why the bot trades slowly.

## Still open

- A raw-spread account would add about +0.2% a month.
- Give the demo 2–3 months before deciding anything about real money.
