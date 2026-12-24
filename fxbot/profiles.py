"""Risk profiles: switch the whole account's risk settings with one word.

config.yaml:
    risk_profile: aggressive_max          # the active one
    risk_profiles:
      classic: {risk_pct: 4.0, ...}
      ...

A profile sets every risk number that moves together (research/run_risk_limits.py,
run_risk_audit.py): risk per trade, the per-market risk overrides (S&P 500 at half), max leverage,
daily loss limit, open-risk cap, margin cap, the risk brake and the emergency stop. Everything
else in config.yaml is shared.

Switch:   python set_profile.py aggressive        (or Telegram: /profile aggressive)
then restart the bots (/restart). Every program that reads config.yaml goes through
load_config(), so the bots, backtests, reports and docs all see the same profile.
"""
import re
from pathlib import Path

import yaml

KEYS = ("risk_pct", "max_leverage", "max_daily_loss_pct", "max_open_risk_pct", "max_margin_used_pct",
        "risk_brake", "max_drawdown_pct")


def apply_profile(cfg, name=None):
    """Write the profile's numbers into cfg (in place) and return cfg. No risk_profiles section =
    config unchanged (older configs, tests)."""
    profiles = cfg.get("risk_profiles") or {}
    name = name or cfg.get("risk_profile")
    if not profiles or not name:
        return cfg
    if name not in profiles:
        raise ValueError(f"risk_profile '{name}' is not one of: {', '.join(profiles)}")
    p = profiles[name]
    missing = [k for k in KEYS if k not in p]
    if missing:
        raise ValueError(f"risk profile '{name}' is missing {', '.join(missing)}")
    risk, live = cfg.setdefault("risk", {}), cfg.setdefault("live", {})
    risk["risk_per_trade_pct"] = float(p["risk_pct"])
    risk["max_leverage"] = float(p["max_leverage"])
    risk["max_daily_loss_pct"] = float(p["max_daily_loss_pct"])
    live["max_open_risk_pct"] = float(p["max_open_risk_pct"])
    live["max_margin_used_pct"] = float(p["max_margin_used_pct"])
    live["risk_brake"] = [[float(a), float(b)] for a, b in p["risk_brake"]]
    live["max_drawdown_pct"] = float(p["max_drawdown_pct"])
    # per-market risk: a market listed in pair_risk_pct gets that; any other market that sets its
    # own risk follows the profile's risk_pct (so gold and USDJPY move with the profile)
    pair_risk = p.get("pair_risk_pct") or {}
    for pair in cfg.get("pairs", []):
        sym = pair.get("symbol")
        if sym in pair_risk:
            pair.setdefault("risk", {})["risk_per_trade_pct"] = float(pair_risk[sym])
        elif "risk_per_trade_pct" in (pair.get("risk") or {}):
            pair["risk"]["risk_per_trade_pct"] = float(p["risk_pct"])
    cfg["risk_profile"] = name
    return cfg


def load_config(path="config.yaml", profile=None):
    """yaml.safe_load(config.yaml) with the active (or given) risk profile applied."""
    with open(path, encoding="utf-8") as f:
        return apply_profile(yaml.safe_load(f), profile)


def describe(cfg, name=None):
    """One line: 'aggressive_max: 6% risk (S&P 500 3%), open cap 25%, ...'."""
    name = name or cfg.get("risk_profile")
    p = (cfg.get("risk_profiles") or {}).get(name)
    if not p:
        return f"{name}: (no such profile)"
    pr = p.get("pair_risk_pct") or {}
    extra = "".join(f", {k} {v:g}%" for k, v in pr.items())
    brake = " / ".join(f"{b:g}% at -{a:g}%" for a, b in p["risk_brake"]) or "off"
    return (f"{name}: {p['risk_pct']:g}% risk per trade{extra}; open-risk cap {p['max_open_risk_pct']:g}%, "
            f"margin cap {p['max_margin_used_pct']:g}%, leverage {p['max_leverage']:g}, brake {brake}, "
            f"emergency stop -{p['max_drawdown_pct']:g}%, daily loss limit {p['max_daily_loss_pct']:g}%"
            + (f" - {p['note']}" if p.get("note") else ""))


def set_active(name, path="config.yaml"):
    """Rewrite the `risk_profile:` line in config.yaml (comments kept). Returns the old name."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    cfg = yaml.safe_load(text)
    if name not in (cfg.get("risk_profiles") or {}):
        raise ValueError(f"'{name}' is not one of: {', '.join(cfg.get('risk_profiles') or {})}")
    old = cfg.get("risk_profile")
    new, n = re.subn(r"(?m)^risk_profile:[ \t]*\S+", f"risk_profile: {name}", text, count=1)
    if n != 1:
        raise ValueError("config.yaml has no top-level 'risk_profile:' line")
    from .safefile import write_text
    write_text(path, new)               # a power cut must never leave half a config.yaml
    return old
