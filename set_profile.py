"""Show or switch the risk profile (fxbot/profiles.py, config.yaml `risk_profiles`).

    python set_profile.py                  # list the profiles, mark the one in use
    python set_profile.py sweet80          # switch (rewrites the risk_profile: line in config.yaml)

The bots pick up a switch when they restart (stop_bots.bat + start_bots.bat, or Telegram /restart).
Telegram can do the same: /profile and /profile <name>.
"""
import os
import sys

from fxbot import profiles


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    cfg = profiles.load_config("config.yaml")
    names = list(cfg.get("risk_profiles") or {})
    if len(sys.argv) < 2:
        print(f"Risk profile in use: {cfg.get('risk_profile')}\n")
        for n in names:
            print(("> " if n == cfg.get("risk_profile") else "  ") + profiles.describe(cfg, n))
        print("\nSwitch: python set_profile.py <name>, then restart the bots.")
        return
    name = sys.argv[1]
    if name not in names:
        sys.exit(f"Unknown profile '{name}'. Choose one of: {', '.join(names)}")
    old = profiles.set_active(name)
    print(f"Risk profile: {old} -> {name}\n{profiles.describe(cfg, name)}\n"
          "Restart the bots to apply it (stop_bots.bat + start_bots.bat, or Telegram /restart).")


if __name__ == "__main__":
    main()
