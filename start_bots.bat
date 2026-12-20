@echo off
rem Start MetaTrader (if needed) and one bot per market, each in its own window, for every
rem account in config.yaml "accounts" with enabled: true (demo and live side by side: each has
rem its own MetaTrader installation, logs and state; window titles say "fxbot DEMO EURUSD").
rem Each market bot runs ALL of that market's strategies and trades whichever one has a setup:
rem   EURUSD / GBPUSD : London Sweep + Breakout (5 min) and daily swing pullback (1 h)
rem   XAUUSD          : gold trend 55-day and 20-day (1 h)
rem   USDJPY          : volatility breakout (15 min)
rem   SPX500          : S&P 500 IBS dip-buy (1 h)
rem Can run automatically at Windows login (Task Scheduler task "MoneyPrinter2 bots").
cd /d "%~dp0"

rem Phone control (Telegram /status /startbots /stopbots /restart); exits at once if already
rem running or if Telegram isn't set up. It keeps running when the bots are stopped.
start "fxbot phone control" /min "%~dp0venv\Scripts\python.exe" "%~dp0telegram_control.py"

rem Opens each account's MetaTrader if it isn't running (then waits 45 s for it to log in) and
rem starts every bot that isn't running already (fxbot/account.py; Telegram /startbots does the same).
"%~dp0venv\Scripts\python.exe" -m fxbot.account start
