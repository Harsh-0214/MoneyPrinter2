# MoneyPrinter2 Manual

Running the bot day to day. The full technical reference is in README.md.

## Day to day

| I want to... | Do this |
|---|---|
| **Start** | Double-click `start_bots.bat`: opens MetaTrader, one window per market and the Telegram listener. |
| **Stop** | Double-click `stop_bots.bat`. Open trades stay open, protected by their stops. |
| **Know why it didn't trade** | Each bot window explains itself in plain sentences ("waiting for...", "did not trade because..."). |
| **See it on the chart** | Attach the **FxbotOverlay** indicator in MetaTrader: today's ranges, levels and news, plus the last 15 days (day starts, each day's levels and averages) and every trade with its stop and target boxes and result. |
| **Read today's events** | `logs/journal_<date>.log` (all markets). |

MetaTrader must stay open and logged in, with **Algo Trading** switched on.

## From your phone (Telegram)

| Command | Does |
|---|---|
| `/status` | Which bots are running, open trades, equity |
| `/startbots` / `/stopbots` | Start or stop all bots (stop asks you to confirm) |
| `/restart` | Stop and start all bots |
| `/restartmt5` | Reopen MetaTrader when the bots say "Authorization failed" |
| `/profile` | Show the risk profile; `/profile sweet80` switches it (then `/restart`) |

Trades, skipped setups and a daily summary arrive as messages. One-time setup: `python setup_telegram.py`.

## Checking it works

- **Every Saturday 08:00** the weekly check re-runs the backtest on the past week and sends a
  trade-by-trade MATCH / MISSED list to Telegram (`run_fidelity.py`).
- **Any time:** `python run_report.py` compares demo results with the backtest.
- So far, live trades match the backtest within 0.02R on every trade both took.

## Risk profiles

One line in `config.yaml` (`risk_profile:`) picks all the risk numbers at once. Switch with
`python set_profile.py <name>` or Telegram `/profile <name>`, then restart the bots.

| Profile | Risk / trade | Open cap | Margin cap | Brake starts | Emergency stop | Backtest avg month | 1-in-100 drop |
|---|---|---|---|---|---|---|---|
| `classic` | 4% | 12% | 70% | −8% | −28% | +5.9 / 6.9 / 11.8% | −23.7% |
| `sweet80` | 5% | 16% | 80% | −8% | −28% | +6.7 / 8.4 / 12.3% | −23.4% |
| `aggressive` | 6% | 18% | 80% | −12% | −35% | +7.7 / 9.2 / 14.3% | −30.7% |
| **`aggressive_max`** (in use) | 6% | 25% | 85% | −12% | −40% | +8.2 / 9.5 / 15.0% | −31.0% |

S&P 500 trades at half the risk. The more aggressive profiles lose the most if live results are
weaker than the backtest, and `aggressive_max` can get close to the broker's forced close on a very
bad day (docs/RESEARCH_LOG.md, Dec 4 2026).

## The key settings (config.yaml)

| Setting | Value | Key |
|---|---|---|
| Risk per trade | 6% of equity (S&P 500: 3%) | `risk_profile` (see above) |
| Risk brake | 3% / 1.5% / 0.75% at −12 / −20 / −25%, closed trades only | `live.risk_brake`, `live.brake_basis` |
| Emergency stop | no new trades at −40% | `live.max_drawdown_pct` |
| Open risk / margin caps | 25% / 85% | `live.max_open_risk_pct`, `live.max_margin_used_pct` |
| Daily loss limit | 9% | `risk.max_daily_loss_pct` |
| Max leverage | 20:1 | `risk.max_leverage` |
| News pause / spread limit | ±30 min / 2.5× normal | `live.max_spread_mult` |
| Real money | blocked unless turned on twice | `--allow-live` + `live.allow_live` |

If the emergency stop fires, investigate, then delete `data/state/peak_equity.json` to resume.

## Before using real money

1. Run the demo **2–3 months** and check the weekly reports.
2. If live matches the tests, start with **an amount you could lose 30% of** without it hurting.
3. Treat it as a side bet, not savings.

## Useful commands

```
start_bots.bat / stop_bots.bat           all bots on / off
run_forever.bat GBPUSD                   one market, restarts after a crash
python run_live.py --pair XAUUSD --dry-run    one bot, log only, no orders
python run_portfolio.py                  whole-account backtest
python run_report.py                     demo vs backtest
python set_profile.py [name]             show / switch the risk profile
python -m pytest -q                      153 tests
python docs/build_docs.py                rebuild these PDFs
```

## Where things are

| Path | What |
|---|---|
| `config.yaml` | every setting |
| `run_live.py`, `fxbot/` | the bot and its strategies |
| `logs/` | one log per market per day, the journal, the weekly check |
| `results/` | live trades, weekly check results |
| `docs/` | these documents (Markdown sources + `pdf/`) and the full research log |
