# MoneyPrinter2 in brief

How the trading bot works, in plain English, with real charts from its own backtest.

> **In short.** A program that trades four markets by itself on a MetaTrader 5 demo account
> (50,000 CAD of practice money). It waits for a few tested setups, opens a trade with an automatic
> stop loss, and closes it later. About 10 trades a month. In tests on 2021–2026 prices with all
> costs, it averaged +5% to +12% a month, with drops of up to about 20% along the way.

## 1. The four markets

| Market | Strategy | Holds for | Trades / year |
|---|---|---|---|
| **EURUSD** | London Breakout + London Sweep | hours | ~20 |
| **GBPUSD** | London Breakout + Sweep, plus a dip-buy | hours / days | ~50 |
| **Gold** | trend following with add-ons (buy-only) | weeks | ~19 |
| **USDJPY** | volatility breakout | one day | ~30 |

Every trade risks **4% of the account** and has its stop loss at the broker from the first second.
"R" means the amount risked: +2R made twice the risk, −1R means the stop was hit.

<!-- diagram:flow -->

## 2. The strategies

### London Breakout (EURUSD, GBPUSD)

The pound and euro drift in a narrow band overnight. When London opens, big orders push price out of
the band, and the move often runs all day.

<!-- chart:breakout -->

- **Buy** if price is still above the overnight range at 10:30 London (sell if below), only with the 50-day trend.
- **Stop** on the other side of the range. **Target** 2R. Closes by 20:00 London.

### London Sweep (EURUSD, GBPUSD)

Sometimes price pokes just past the overnight range to trigger other traders' stops, then reverses.
The bot trades the reversal. Rare (about 3 a year per pair) but strong.

<!-- chart:sweep -->

- **Enter** when price closes back inside after the spike, and only if the other pair didn't spike too.
- **Stop** just past the spike. **Target** the other side of the range.

### GBPUSD dip-buy

In an uptrend, a sharp 1–3 day drop is usually a pause. Buy the dip, sell the bounce
(the mirror image in a downtrend).

<!-- chart:pullback -->

- **Buy** when a 2-day RSI falls under 10 while price is above its 200-day average.
- **Sell** when price closes back above its 5-day average, or after 10 days. About 7 in 10 win.

### Gold trend

Gold moves in long trends driven by slow forces (rates, central banks, fear). The bot buys new
highs and rides them for weeks. Two copies run: a 55-day and a faster 20-day.

<!-- chart:gold -->

- **Buy** on a close above the highest price of the last 55 (or 20) days. Never sells gold short.
- **Trailing stop** 2× gold's normal daily move below the best price. Adds a 2nd position at +0.5R.

### USDJPY breakout

A big early move away from today's opening price usually keeps going until evening.

<!-- chart:usdjpy -->

- **Enter** when price crosses open ± 0.9× yesterday's range, 05:00–12:00 London.
- **Stop** half a range away, moved to breakeven at +1R. Everything closes at 21:00.

## 3. Results

<!-- chart:months -->

| Test period | Average month | Losing months | Worst drop |
|---|---|---|---|
| 2021–2023 | +5.1% | 12 of 36 | −17.7% |
| 2024–2025 | +7.0% | 9 of 24 | −20.6% |
| 2026 (Jan–Nov, broker data) | +11.7% | 4 of 11 | −12.7% |

<!-- chart:share -->

- **Plan on about half the test numbers.** Live trading is messier than the past.
- **Drops of 20–30% will happen.** About half of all trades lose; winners are just bigger.
- **Gold and USDJPY do most of the work**, and which one leads changes from year to year.
- **Quiet spells are normal**: two weeks with no trade happened about 1% of the time (longest 25 days).

## 4. How it protects the money

<!-- chart:brake -->

- **Stop loss on every order**, held at the broker, so a crash or power cut can't leave a trade unprotected.
- **Caps:** all open trades together risk at most 12%, and use at most 70% of the account as margin.
- **Pauses:** no new trades 30 minutes either side of big news, when costs spike, or after a 6% losing day.
- **Golden rule:** don't change the rules after a bad week.

*Backtests describe the past under assumptions. Live results will differ. Not financial advice.*
