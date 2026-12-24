"""Control the bots from your phone through the same Telegram bot that sends notifications.

    python telegram_control.py        (start_bots.bat starts it; one copy at a time)

Commands (only your own chat, TELEGRAM_CHAT_ID in .env, is answered; everyone else is ignored):
    /status       which market bots are running, when each last did something, open trades, equity
                  (per account when demo and live run side by side: config.yaml accounts)
    /startbots    start MetaTrader (if needed) and every market bot that isn't running
    /stopbots     stop all market bots (asks you to confirm with /stopbots yes); open trades keep
                  their stop losses at the broker
    /restart      stop and start all market bots
    /restartmt5   close and reopen MetaTrader so it logs in to the broker again (use when the bots
                  say "Authorization failed"); the bots reconnect by themselves within ~2 minutes
    /profile      show the risk profile in use and the others; /profile <name> switches
                  (classic, sweet80, aggressive, aggressive_max), then /restart applies it
    /help         this list

This program keeps running when the bots are stopped, so /startbots works afterwards. It cannot
answer while the laptop is off, asleep or restarting: no reply within a minute means exactly that.
"""
import logging
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
import yaml
from dotenv import load_dotenv

from fxbot import account

ROOT = Path(__file__).resolve().parent
MARKETS = account.MARKETS
log = logging.getLogger("telegram_control")


# ---------------------------------------------------------------- bot state
def bot_running(pair, name=None):
    return account.bot_running(pair, name, ROOT)


def last_activity(pair, name=None):
    """Time of the bot's last log line (its newest log file, whichever day that is from), or None."""
    files = sorted((ROOT / account.log_dir(name)).glob(f"live_{pair}_[0-9]*.log"))
    if not files:
        return None
    p = files[-1]
    try:
        with open(p, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 4000))
            lines = f.read().decode("utf-8", "replace").strip().splitlines()
        return lines[-1][:19] if lines else None
    except OSError:
        return None


def _when(stamp):
    """'14:05' for today, 'Dec 23 14:05' for an older log line (a bot that has gone quiet)."""
    today = stamp[:10] == f"{datetime.now():%Y-%m-%d}"
    try:
        return stamp[11:16] if today else f"{datetime.fromisoformat(stamp):%b %d %H:%M}"
    except ValueError:
        return stamp


def mt5_running():
    out = subprocess.run(["tasklist", "/fi", "imagename eq terminal64.exe"], capture_output=True, text=True)
    return "terminal64.exe" in out.stdout.lower()


def account_and_positions(name=None):
    """(equity line, [open bot trades]) read from this account's MT5, or (message, [])."""
    try:
        import MetaTrader5 as mt5
        from fxbot.backtest import expand_units
        if not account.initialize(mt5, name):
            return "MT5: could not connect", []
        from fxbot.profiles import load_config
        cfg = load_config(ROOT / "config.yaml")
        labels = {u["magic"]: u["key"] for u in expand_units(cfg)}
        a = mt5.account_info()
        eq = (f"Equity {a.equity:,.2f} {a.currency} (balance {a.balance:,.2f}, free margin {a.margin_free:,.2f})"
              if a else "MT5: no account info")
        pos = []
        for p in mt5.positions_get() or []:
            if p.magic in labels:
                pos.append(f"{labels[p.magic]} {'BUY' if p.type == 0 else 'SELL'} {p.volume:g} @ {p.price_open:g}, "
                           f"stop {p.sl:g}, P/L {p.profit:+,.2f}")
        mt5.shutdown()
        return eq, pos
    except Exception as e:
        return f"MT5: {str(e)[:80]}", []


def status_text():
    lines = ["MoneyPrinter2 status " + datetime.now().strftime("%a %d %b %H:%M"),
             f"MetaTrader: {'running' if mt5_running() else 'NOT running'}"]
    try:
        from fxbot.profiles import load_config
        lines.append(f"Risk profile: {load_config(ROOT / 'config.yaml').get('risk_profile')}")
    except Exception:
        pass
    for name in account.accounts_to_run():
        if name:
            lines += ["", f"== {account.label(name)} =="]
        for m in MARKETS:
            on = bot_running(m, name)
            la = last_activity(m, name)
            lines.append(f"{'ON ' if on else 'OFF'} {m}" + (f" - last activity {_when(la)}" if on and la else ""))
        eq, pos = account_and_positions(name)
        lines.append(eq)
        lines.append("Open trades: " + ("none" if not pos else ""))
        lines += [f"  {p}" for p in pos]
    return "\n".join(lines)


def profile_command(args):
    """/profile: the active risk profile and the others; /profile <name>: switch (needs /restart)."""
    from fxbot import profiles
    cfg = profiles.load_config(ROOT / "config.yaml")
    names = list(cfg.get("risk_profiles") or {})
    if not args:
        lines = [f"Risk profile in use: {cfg.get('risk_profile')}", ""]
        lines += [("> " if n == cfg.get("risk_profile") else "  ") + profiles.describe(cfg, n) for n in names]
        lines += ["", "Switch: /profile <name>, then /restart"]
        return "\n".join(lines)
    name = args[0]
    if name not in names:
        return f"Unknown profile '{name}'. Choose one of: {', '.join(names)}"
    if name == cfg.get("risk_profile"):
        return f"{name} is already the profile in use."
    old = profiles.set_active(name, ROOT / "config.yaml")
    log.info("risk profile switched %s -> %s from Telegram", old, name)
    return (f"Risk profile changed: {old} -> {name}.\n{profiles.describe(cfg, name)}\n\n"
            "The bots still run the old one until you send /restart.")


# ---------------------------------------------------------------- actions
def start_missing():
    """Every account's MetaTrader and bots (fxbot/account.py, same as start_bots.bat)."""
    return account.start_bots()


def mt5_logged_in(name=None):
    """(True, account line) if a fresh connection to the terminal gets an authorized account."""
    try:
        import MetaTrader5 as mt5
        if not account.initialize(mt5, name):
            return False, str(mt5.last_error())
        a = mt5.account_info()
        mt5.shutdown()
        return (True, f"account {a.login} on {a.server}, equity {a.equity:,.2f}") if a else (False, "no account")
    except Exception as e:
        return False, str(e)[:80]


def restart_mt5(wait_s=120):
    """Close MetaTrader (politely, then by force), reopen it and wait for it to log in."""
    subprocess.run(["taskkill", "/im", "terminal64.exe"], capture_output=True)
    for _ in range(15):
        if not mt5_running():
            break
        time.sleep(1)
    else:
        subprocess.run(["taskkill", "/f", "/im", "terminal64.exe"], capture_output=True)
        time.sleep(3)
    account.launch_terminals()                              # every account's MetaTrader
    names = account.accounts_to_run()
    why = {n: "did not start" for n in names}
    for _ in range(wait_s // 10):
        time.sleep(10)
        for n in names:
            ok, w = mt5_logged_in(n)
            why[n] = None if ok else w
        if all(v is None for v in why.values()):
            return True, "all logged in"
    return False, "; ".join(f"{account.label(n) or 'MT5'}: {w}" for n, w in why.items() if w)


def stop_all():
    subprocess.run(["cmd", "/c", str(ROOT / "stop_bots.bat")], cwd=str(ROOT), capture_output=True)
    time.sleep(3)
    return [f"{account.label(n)} {m}".strip() for n in account.accounts_to_run() for m in MARKETS
            if bot_running(m, n)]


# ---------------------------------------------------------------- telegram
class Telegram:
    def __init__(self, token, chat_id):
        self.base, self.chat = f"https://api.telegram.org/bot{token}", str(chat_id)
        self.offset = None

    def send(self, text):
        try:
            requests.post(self.base + "/sendMessage", json={"chat_id": self.chat, "text": text[:3900]}, timeout=15)
        except Exception as e:
            log.warning("send failed: %s", e)

    def updates(self):
        params = {"timeout": 50}
        if self.offset is not None:
            params["offset"] = self.offset
        r = requests.get(self.base + "/getUpdates", params=params, timeout=60).json()
        out = r.get("result", [])
        if out:
            self.offset = out[-1]["update_id"] + 1
        return out

    def set_menu(self):
        cmds = [("status", "Are the bots on? Open trades, equity"), ("startbots", "Start any bot that is off"),
                ("stopbots", "Stop all bots (asks to confirm)"), ("restart", "Restart all bots"),
                ("restartmt5", "Reopen MetaTrader so it logs in again"),
                ("profile", "Show or switch the risk profile"),
                ("help", "List the commands")]
        try:
            requests.post(self.base + "/setMyCommands", timeout=15,
                          json={"commands": [{"command": c, "description": d} for c, d in cmds]})
        except Exception:
            pass


def handle(text):
    """Reply text for one command (pure dispatch, easy to test)."""
    cmd = text.strip().split()[0].lower().split("@")[0] if text.strip() else ""
    args = text.strip().lower().split()[1:]
    if cmd in ("/status", "/start"):
        return status_text()
    if cmd == "/startbots":
        s = start_missing()
        return ("Started: " + ", ".join(s) + ". Send /status in a minute to check." if s
                else "All bots were already running.")
    if cmd == "/stopbots":
        if args[:1] != ["yes"]:
            return "This stops all the bots. Open trades stay open with their stop losses at the broker. Send /stopbots yes to confirm."
        left = stop_all()
        return "All bots stopped." if not left else "Still running: " + ", ".join(left)
    if cmd == "/restartmt5":
        ok, why = restart_mt5()
        return (f"MetaTrader restarted and logged in ({why}). The bots reconnect by themselves within ~2 "
                "minutes; send /status to check." if ok else
                f"MetaTrader restarted but is NOT logged in ({why}). It may not have the password saved, "
                "or the broker's server is down (common at weekends). It has to be logged in on the PC.")
    if cmd == "/profile":
        return profile_command(args)
    if cmd == "/restart":
        stop_all()
        s = start_missing()
        return "Restarted: " + ", ".join(s) + ". Send /status in a minute to check."
    return __doc__.split("Commands")[1].split("This program")[0].strip().replace("    ", "")


def _single_instance():
    (ROOT / "logs").mkdir(exist_ok=True)
    f = open(ROOT / "logs" / ".telegram_control.lock", "a+")
    try:
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        return None
    return f


def main():
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    load_dotenv(ROOT / ".env")
    from fxbot.redact import RedactFilter
    handlers = [logging.StreamHandler(),
                logging.FileHandler(ROOT / "logs" / "telegram_control.log", encoding="utf-8")]
    for h in handlers:
        h.addFilter(RedactFilter())                           # never write the bot token to the log
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=handlers)
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        sys.exit("Telegram is not set up (python setup_telegram.py).")
    lock = _single_instance()
    if lock is None:
        sys.exit("telegram_control.py is already running.")
    tg = Telegram(token, chat)
    tg.set_menu()
    try:
        tg.updates()                                          # skip commands sent while it was off
    except Exception:
        pass
    log.info("Phone control running. Commands: /status /startbots /stopbots /restart /help")
    while True:
        try:
            for u in tg.updates():
                msg = u.get("message") or {}
                if str(msg.get("chat", {}).get("id")) != tg.chat:
                    continue                                  # not you: ignored
                text = msg.get("text", "")
                log.info("command: %s", text)
                tg.send(handle(text))
        except Exception as e:
            log.warning("poll failed: %s", e)
            time.sleep(10)


if __name__ == "__main__":
    main()
