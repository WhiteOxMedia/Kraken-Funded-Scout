"""Item 12: console DB env visibility and launcher URL (source checks, no app run)."""
from __future__ import annotations

import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
FAILS = []


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name
          + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main():
    src = (BASE / "app.py").read_text(encoding="utf-8")
    check("12.1 console reads DB_URL in the same order as the bot",
          "def bot_db_url()" in src
          and 'for key in ("DB_URL", "DB195374BC_DATABASE_URL",' in src
          and "bot_db_url()" in src.split("def bot_positions_core")[1])
    check("12.2 console shows a clear warning banner when DB is unset",
          "def bot_db_warning()" in src
          and "BOT DB NOT CONFIGURED: DB_URL is unset" in src
          and "st.warning(_db_warn)" in src)
    check("12.3 bot_positions_core no longer silently ignores DB_URL",
          'os.environ.get("DB195374BC_DATABASE_URL") or os.environ.get("DB1005AA9E_DATABASE_URL")'
          not in src)
    check("12.4 _close_bot_positions uses the same bot_db_url helper",
          "url = bot_db_url()" in src)
    check("12.5 console Kill Switch Bus reads the bot breaker file",
          "kill_switch_bus.json" in src and "bot_breaker" in src
          and "BOT BREAKER" in src)
    bat = BASE.parent / "kraken_xrp_trading_bot" / "Launch Bot.bat"
    if not bat.exists():
        print("SKIP  12.6 Launch Bot.bat is in the sibling bot checkout, not this repo")
    else:
        btxt = bat.read_text(encoding="utf-8", errors="ignore")
        check("12.6 Launch Bot.bat points to http://localhost:8501",
              "http://localhost:8501" in btxt and "localhost:3000" not in btxt,
              "missing or old URL")
    print(f"\nRESULT: {'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + str(FAILS)}")
    raise SystemExit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
