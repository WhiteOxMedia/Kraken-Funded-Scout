"""Read-only concise inventory of the live bot Postgres database."""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

BOT = Path(r"C:\Users\owner\Workspace\kraken_xrp_trading_bot")
sys.path.insert(0, str(BOT))
import db  # noqa: E402
from sqlalchemy import text  # noqa: E402

eng = db.get_engine()
with eng.connect() as conn:
    print("BOT_STATE:", dict(conn.execute(text("SELECT * FROM bot_state")).mappings().one()))

    print("\nPOSITIONS summary:")
    for row in conn.execute(text(
            "SELECT is_open,count(*) n,min(entry_timestamp),max(entry_timestamp) "
            "FROM positions GROUP BY is_open")).mappings():
        print(dict(row))
    print("Latest 12 positions:")
    for row in conn.execute(text(
            "SELECT id,pair,entry_price,entry_volume,entry_timestamp,is_open,gear_id,"
            "left(gear_json,120) gear FROM positions ORDER BY id DESC LIMIT 12")).mappings():
        print(dict(row))
    print("gear rows:", conn.execute(text(
        "SELECT count(*) FROM positions WHERE gear_json IS NOT NULL")).scalar(),
        "cherry gear rows:", conn.execute(text(
        "SELECT count(*) FROM positions WHERE gear_json ILIKE '%cherry_picker%'")).scalar())

    print("\nTRADES summary by side/status:")
    for row in conn.execute(text(
            "SELECT side,status,count(*) n,min(timestamp),max(timestamp),"
            "round(sum(coalesce(cost,0))::numeric,2) cost_sum "
            "FROM trades GROUP BY side,status ORDER BY side,status")).mappings():
        print(dict(row))
    print("Latest 12 trades:")
    for row in conn.execute(text(
            "SELECT id,timestamp,pair,side,volume,price,cost,fee,status,paper_mode,"
            "left(coalesce(reason,''),100) reason,confidence "
            "FROM trades ORDER BY id DESC LIMIT 12")).mappings():
        print(dict(row))
    print("cherry trades:", conn.execute(text(
        "SELECT count(*) FROM trades WHERE coalesce(reason,'') ILIKE '%cherry%' "
        "OR coalesce(idempotency_key,'') ILIKE '%cherry%'")).scalar())
    print("trades today:", conn.execute(text(
        "SELECT count(*) FROM trades WHERE timestamp >= '2026-12-16'")).scalar())

    print("\nSIGNALS:", dict(conn.execute(text(
        "SELECT count(*) n,min(timestamp),max(timestamp),"
        "sum(CASE WHEN traded THEN 1 ELSE 0 END) traded_n, "
        "count(*) FILTER (WHERE timestamp >= '2026-12-16') today_n "
        "FROM signals")).mappings().one()))
    print("Last 3 signals:")
    for row in conn.execute(text(
            "SELECT id,timestamp,pair,action,confidence,price,traded FROM signals "
            "ORDER BY id DESC LIMIT 3")).mappings():
        print(dict(row))

    print("\nSCOUT tables:")
    for t in ("scout_signals", "scout_challenge_trades", "scout_tournament_winners"):
        print(t, conn.execute(text(f"SELECT count(*) FROM {t}")).scalar())
    print("scout_challenge_state:", dict(conn.execute(text(
        "SELECT * FROM scout_challenge_state")).mappings().one()))
    print("withdrawals:", conn.execute(text("SELECT count(*) FROM withdrawals")).scalar())
