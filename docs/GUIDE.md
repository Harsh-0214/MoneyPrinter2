# MoneyPrinter2: How the Trading Bot Works

A plain-English guide for anyone. No trading background needed.

> **In one paragraph.** MoneyPrinter2 is a program that trades four markets by itself on a
> MetaTrader 5 demo account (50,000 CAD of practice money). Each market has a small "bot" that
> watches prices, waits for one of a few tested setups, opens a trade with an automatic safety exit,
> and closes it later. It trades about 10 times a month. In tests on 2021–2026 prices, with all
> costs included, it averaged roughly +5% to +12% a month, with drops of up to about 20% along the
> way. That is a test on the past, not a promise.

## 1. The big picture

The bot trades four prices that move every day:

| Market | What it is | Style |
|---|---|---|
| **EURUSD** | the euro measured in US dollars | short trades around the London morning |
| **GBPUSD** | the British pound in US dollars | London morning trades, plus a few-day "buy the dip" |
| **Gold (XAUUSD)** | gold, in US dollars per ounce | long trend trades held for weeks |
| **USDJPY** | the US dollar in Japanese yen | one-day breakout trades |

It can **buy** (profit if the price rises) or **sell first** (profit if it falls). It never owns
real euros or gold; it holds a contract that pays the price difference.

Every rule was found by testing on years of past prices, with the broker's real costs, and then
checked on years the rules were never tuned on. Hundreds of other ideas failed those checks and
were thrown out (section 7).

## 2. The strategies at a glance

| Strategy | Markets | Trades / year | Holds for | Idea in one line |
|---|---|---|---|---|
| London Breakout | EURUSD, GBPUSD | ~55 | hours | Quiet night, then London breaks the range and keeps going |
| London Sweep | EURUSD, GBPUSD | ~3 | hours | A fake break of the range that snaps back |
| Dip-buy (pullback) | GBPUSD | ~13 | 1–10 days | Buy a sharp drop inside an uptrend, sell the bounce |
| Gold trend + add-ons | Gold | ~19 | weeks | Buy new highs, ride the trend, add to winners |
| Volatility breakout | USDJPY | ~30 | hours | A big early move usually keeps going until evening |

"R" below means the amount a trade risks: +2R made twice the risk, −1R means the stop was hit.

## 3. Each strategy, drawn

### London Breakout

From midnight to 8 am London time, EURUSD and GBPUSD usually drift in a narrow band (the
"overnight range"). When London opens, big orders arrive and price often breaks out of that band
and keeps going for the rest of the day.

<!-- diagram:breakout -->

- **Range:** the overnight high and low must be 22–80 pips apart. Tighter ranges whipsaw; wider ones have already moved.
- **Patience:** a break between 8:00 and 10:30 is only noted. At 10:30, if price is *still* outside the range, the bot enters. If it fell back in, it was a false break: no trade.
- **Trend check:** only buys if the price is above its 50-day average, only sells if below.
- **Exits:** stop on the other side of the range; target at 2R; once +1R up the stop moves to the entry price (can't lose); anything still open closes at 8 pm London.

### London Sweep

Big players sometimes push price just past the overnight high or low to trigger other traders'
stop losses, then reverse. The Sweep catches that reversal.

<!-- diagram:sweep -->

- **Sweep:** price pokes 1–15 pips past the range edge between 8:00 and 10:30.
- **Confirmation:** a candle closes back through the last small swing point: trade against the spike.
- **Cross-check:** only if the other pair (EUR vs GBP) did *not* spike too. If both did, it's a real move, not a stop hunt.
- **Exits:** stop just past the spike; target the far side of the range (must be at least 1.5× the risk); breakeven at +1R; close at 4 pm London.
- Rare (about 3 a year per pair) but strong. When a Sweep is present it beats the Breakout for that day.

### GBPUSD dip-buy

In a long uptrend, a sudden 1–3 day drop is usually a pause, not the end. The bot buys the dip
and sells the bounce. In a downtrend it does the mirror image: sells a sharp rally.

<!-- diagram:pullback -->

- **Trend:** price above its 200-day average = uptrend (buys only); below = downtrend (sells only).
- **Entry:** a 2-day RSI under 10 (a sharp dip) in an uptrend, or over 90 (a sharp rally) in a downtrend.
- **Exit:** when price closes back over its 5-day average, or after 10 days. Safety stop 1.5× the normal daily move.
- About 7 in 10 trades win. Small profits, but it makes and loses money at different times from the London trades, which smooths the account.

### Gold trend

Gold tends to move in long, strong trends. The bot ignores the daily noise and rides them.

<!-- diagram:gold -->

- **Buy** when gold closes above its highest price of the last 55 days (a second, faster copy uses 20 days). Buy-only: selling gold lost money in every test.
- **Trailing stop:** 2× gold's normal daily move below the best price reached. It only ever moves up.
- **Exit:** the trailing stop, or a close below the 20-day low (10-day for the fast copy).
- **Add-ons:** once a trade is +0.5R in profit, a second position is added, with its stop at the first trade's entry.
- Few trades, big winners. Most of the account's profit comes from gold, and it does little in years when gold goes sideways.

### USDJPY breakout

If the dollar/yen moves unusually far from where the day started, early in the day, the move
usually keeps going until evening.

<!-- diagram:usdjpy -->

- **Levels:** today's opening price ± 0.9× yesterday's full range.
- **Entry:** price crosses a level between 5 am and noon London. Mondays skipped.
- **Exits:** stop at half of yesterday's range; breakeven at +1R; no target (the best days run 2–3R); everything closes at 9 pm London.
- **Second try:** if the first trade is stopped out and price breaks out again the same day, it tries once more.

## 4. Why these strategies work

| Strategy | Why the pattern exists |
|---|---|
| London Breakout | Trading volume jumps when London opens. New information from the overnight hours gets priced in one direction, and banks working large orders keep pushing it for hours. |
| London Sweep | Lots of stop-loss orders sit just past obvious levels. Large traders use that cash to fill their own orders, then price returns. If only one of two related pairs spikes, it was a stop hunt, not news. |
| Dip-buy | Short-term traders over-react to sharp moves. In an established trend the bigger players buy the dip, so price snaps back. |
| Gold trend | Gold is driven by slow forces (interest rates, central-bank buying, fear) that build for months. New highs tend to lead to more new highs. |
| USDJPY breakout | Big early moves usually come from real news or large flows, which don't finish in an hour. The yen is especially prone to one-way days. |

None of these work every time. About half of all trades lose. The system makes money because
winners are bigger than losers, and every trade has a stop so no single loss is large.

## 5. How the bot decides

<!-- diagram:flow -->

- Each market runs its strategies side by side on every new candle.
- On EURUSD and GBPUSD, the two London strategies **compete** for one trade per day. Each scores its setup: a Sweep scores 100–130, a Breakout 60–77. The highest score wins.
- The dip-buy, gold and USDJPY strategies have their own slots, so several trades can be open at once.
- Before any order, safety checks run (section 6). If one fails, the trade is skipped and the reason is logged.

## 6. How it protects the money

- **Every trade has a stop loss** sent with the order, so it sits at the broker even if the computer dies.
- **4% of the account** is at risk per trade if the stop is hit. Position size is worked out from the stop distance, so the risk is the same whatever the trade.
- **Risk brake:** when the account is 8% below its best point, trades shrink to 2% risk; at 15% down, 1%; at 20% down, 0.5%. Full size returns after recovering.
- **Emergency stop:** 28% below its best point, no new trades at all.
- **Caps:** all open trades together can risk at most 12%, and use at most 70% of the account as margin.
- **Skips bad moments:** no new trades 30 minutes either side of big news, or when costs (the spread) are unusually high.
- **Daily limit:** after losing 6% in a day, it stops for the day.

## 7. What to expect

| Period (backtest) | Average month | Worst drop from a peak |
|---|---|---|
| 2021–2023 | +5.1% | −17.7% |
| 2024–2025 | +7.0% | −20.6% |
| 2026 (Jan–Nov) | +11.7% | −12.7% |

- **Real results usually come in below the tests.** Planning on about half is sensible.
- **Drops of 20–30% will happen.** That is normal for this system.
- **Quiet spells happen.** Two weeks with no trade occurred about 1% of the time in the tests (longest 25 days). Late Nov 2026 had one: gold was falling (the bot only buys gold), the pound and euro were in downtrends with small or false breakouts, and USDJPY didn't move enough in its window.
- **Gold carries the account.** In 2025, gold made about 3/4 of the profit. Years without a gold trend are much weaker.
- **Don't change the rules after a bad week.** That is the most common way people break a working system.

## 8. Ideas that were tested and rejected

All with real costs, judged on years they weren't designed on:

- The same strategies on 28+ other markets (stock indexes, silver, oil, other currency pairs, commodities).
- S&P 500 dip-buying: ran on the demo for two weeks, removed to keep four markets (it added the least).
- The stochastic oscillator (190+ settings): every version lost after costs.
- Box methods (previous-day box, Darvas box), time-of-day effects, currency trend and value: 0 of 82 passed.
- "Smart exits" that get out early when the move looks done: 1 of 54 passed, which is chance.
- Sizing gold by volatility: cut profit on older data; not worth the extra gold risk.
- Trading big news, weekend gaps, carry trades, opening-range breakouts, big US stocks, smart-money-concept patterns, fast scalping.

Fast strategies that trade many times a day lose because every trade pays the spread. On EURUSD the
cost is about a quarter of a typical 1-hour move but more than the whole of a typical 5-minute move.

## 9. Words you'll see

| Word | Meaning |
|---|---|
| **Pip** | A small price step in currencies (0.0001 for EURUSD). |
| **Spread** | The gap between buy and sell price: the broker's fee. |
| **Stop loss** | The automatic exit that limits a loss. |
| **Breakeven** | Moving the stop to the entry price so the trade can't lose. |
| **R** | The amount a trade risks. +2R = made twice the risk. |
| **Trend / moving average** | The average price over the last N days; above it = uptrend. |
| **RSI** | A 0–100 gauge of how hard price moved recently. Under 10 = a sharp drop. |
| **Drawdown** | How far the account is below its best point. |
| **Backtest** | Running the rules on past prices to see how they would have done. |

*Nothing here is financial advice. Backtests describe the past under assumptions; live results will differ.*
