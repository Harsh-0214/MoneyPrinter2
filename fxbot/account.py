"""Several MT5 accounts side by side (demo + live), each with its own full set of market bots.

config.yaml:
    accounts:
      demo: {terminal: 'C:\\Program Files\\MetaTrader 5\\terminal64.exe', login: 22122201, dir: ""}
      live: {terminal: 'C:\\Program Files\\MetaTrader 5 Live\\terminal64.exe', login: null, dir: live,
             real_money: true, enabled: false}

Each bot process works for ONE account, named by the FXBOT_ACCOUNT environment variable
(`python -m fxbot.account start`, which start_bots.bat and Telegram /startbots use, sets it).
That account decides:
  - which MetaTrader terminal the bot connects to: one terminal holds one login, so demo and
    live each need their own MT5 installation;
  - which login it must find there (any other -> the bot refuses to trade, so one account can
    never be traded twice by two sets of bots);
  - its own folders data/state/<dir> and logs/<dir> (peak, outage, hand-managed tickets, logs,
    single-instance locks); dir "" = the original data/state and logs;
  - whether it may trade real money (real_money: true, AND live.allow_live: true in config.yaml).
No FXBOT_ACCOUNT, or no accounts section = the original single-account behaviour.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import yaml

ENV = "FXBOT_ACCOUNT"
ROOT = Path(__file__).resolve().parent.parent
MARKETS = ["EURUSD", "GBPUSD", "XAUUSD", "USDJPY", "SPX500"]
MT5_LOGIN_WAIT_S = 45                 # a freshly opened terminal needs this to log in


def _cfg(cfg=None):
    if cfg is not None:
        return cfg
    try:
        with open(ROOT / "config.yaml", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def all_accounts(cfg=None):
    return {n: dict(a or {}) for n, a in (_cfg(cfg).get("accounts") or {}).items()}


def enabled(cfg=None):
    """Names of the accounts whose bots should run (enabled: true, the default)."""
    return [n for n, a in all_accounts(cfg).items() if a.get("enabled", True)]


def current():
    return os.environ.get(ENV) or None


def settings(name=None, cfg=None):
    name = name if name is not None else current()
    if not name:
        return {}
    accts = all_accounts(cfg)
    if name not in accts:
        raise SystemExit(f"{ENV}={name} is not one of the accounts in config.yaml: {', '.join(accts) or 'none'}")
    return accts[name]


def subdir(name=None, cfg=None):
    name = name if name is not None else current()
    if not name:
        return ""
    return settings(name, cfg).get("dir", name) or ""


def state_dir(name=None, cfg=None):
    return Path("data/state") / subdir(name, cfg)


def log_dir(name=None, cfg=None):
    return Path("logs") / subdir(name, cfg)


def label(name=None):
    """'LIVE' / 'DEMO' in front of Telegram messages and window titles; '' for a single account."""
    name = name if name is not None else current()
    return name.upper() if name else ""


def terminal(name=None, cfg=None):
    """The terminal64.exe this account's bots connect to (None = whichever MT5 is running)."""
    return settings(name, cfg).get("terminal") or os.environ.get("MT5_TERMINAL_PATH") or None


def initialize(mt5, name=None):
    """mt5.initialize() on this account's terminal. Every live-code connection goes through here:
    with two terminals open, a bare initialize() could attach to the other account's."""
    path = terminal(name)
    return mt5.initialize(path=path) if path else mt5.initialize()


def check_login(acct, name=None, cfg=None):
    """None if the logged-in MT5 account is the one this bot set is for, else the reason it isn't."""
    s = settings(name, cfg)
    if not s or acct is None:
        return None
    want, login = s.get("login"), getattr(acct, "login", None)
    if want and login is not None and int(want) != int(login):
        return (f"MetaTrader is logged into account {login}, but the {label(name)} bots are for account {want}. "
                f"Log {terminal(name, cfg) or 'MT5'} into {want}, or fix accounts.{name or current()}.login.")
    demo = getattr(acct, "trade_mode", 0) == 0
    if s.get("real_money") and demo:
        return (f"The {label(name)} bots are set for real money but MetaTrader shows demo account {login}. "
                "Log that terminal into the live account.")
    return None


def may_trade_real_money(cfg, name=None):
    """Both switches: accounts.<name>.real_money and live.allow_live."""
    return bool(settings(name, cfg).get("real_money")) and bool((cfg.get("live") or {}).get("allow_live"))


# ---------------------------------------------------------------- processes
def bot_running(pair, name=None, root=ROOT):
    """A running bot holds an exclusive lock on <log dir>/.run_live_<PAIR>.lock."""
    path = Path(root) / log_dir(name) / f".run_live_{pair}.lock"
    if not path.exists():
        return False
    try:
        f = open(path, "a+")
    except OSError:
        return True
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(f, fcntl.LOCK_UN)
        return False
    except OSError:
        return True
    finally:
        f.close()


def running_terminals():
    """Lower-cased paths of every running terminal64.exe."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "Get-Process terminal64 -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }"],
                             capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return set()
    return {line.strip().lower() for line in out.splitlines() if line.strip()}


def default_terminal():
    return os.environ.get("MT5_TERMINAL_PATH") or r"C:\Program Files\MetaTrader 5\terminal64.exe"


def accounts_to_run(cfg=None):
    """[None] for the single-account setup, else the enabled account names."""
    return enabled(cfg) if all_accounts(cfg) else [None]


def launch_terminals(cfg=None):
    """Open each needed MetaTrader that isn't running. Returns the paths opened."""
    running = running_terminals()
    opened = []
    for name in accounts_to_run(cfg):
        exe = terminal(name, cfg) or default_terminal()
        if exe.lower() in running or exe in opened:
            continue
        if not Path(exe).exists():
            print(f"MetaTrader not found: {exe} (accounts.{name}.terminal in config.yaml)")
            continue
        subprocess.Popen([exe], cwd=str(Path(exe).parent))
        opened.append(exe)
    return opened


def start_bots(cfg=None, wait=True):
    """Open MetaTrader where needed, then a run_forever window for every bot that isn't running.
    Returns ['EURUSD', ...] or ['LIVE EURUSD', ...]."""
    if launch_terminals(cfg) and wait:
        time.sleep(MT5_LOGIN_WAIT_S)
    started = []
    for name in accounts_to_run(cfg):
        env = dict(os.environ)
        env.pop(ENV, None)
        if name:
            env[ENV] = name
        tag = f"{label(name)} " if name else ""
        for m in MARKETS:
            if bot_running(m, name):
                continue
            subprocess.Popen(f'start "fxbot {tag}{m}" cmd /k ""{ROOT / "run_forever.bat"}" {m}"',
                             shell=True, cwd=str(ROOT), env=env)
            started.append(f"{tag}{m}")
            time.sleep(3)
    return started


def main(argv):
    if argv[:1] == ["start"]:
        s = start_bots()
        print("Started: " + (", ".join(s) if s else "nothing (all bots were already running)"))
    elif argv[:1] == ["list"]:
        for n in accounts_to_run():
            print(f"{n or '(single)'}: terminal {terminal(n) or default_terminal()}, "
                  f"state {state_dir(n)}, logs {log_dir(n)}")
    else:
        print("python -m fxbot.account start | list")


if __name__ == "__main__":
    main(sys.argv[1:])
