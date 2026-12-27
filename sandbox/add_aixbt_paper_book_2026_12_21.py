"""Add AIXBTUSD relative 2 (hold 48h, trail 3%) as the eighth paper-only book."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = HERE / "coin_prediction_models.json"
REPORT = HERE / "near_miss_push_2026_12_21.json"
BOOK_KEY = "family_rel2_aixbtusd"
MODEL_ID = "family_rel2_aixbtusd_funded"


def iso_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main():
    now = iso_now()
    doc = json.loads(MODELS.read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    ch = report["coins"]["AIXBTUSD"]["chosen"]
    setting = ch["setting"]
    entry_rule = (
        "On each closed 1h bar: 4h trend up (close above 4h-ago close, 80% "
        "valid bars); prior hour high rolled 2% below by a low in the last "
        "2 bars; current low above prior low (higher low). Buy next 1h open."
    )
    exit_rule = (
        "Stop = lowest low of last 3 closed 1h bars x 0.999; goal +3%; "
        "trail 3% under high after +3%; max hold 48 bars (48h)."
    )
    stop_rule = "lowest low of last 3 closed 1h bars x 0.999"

    sol = next(
        m for m in doc["models"]["SOLUSD"]
        if m.get("model_id") == "family_rel2_solusd_funded"
    )
    book = copy.deepcopy(sol)
    book.update({
        "model_id": MODEL_ID,
        "status": "paper_forward",
        "candle": "1h",
        "family": "dead_family_relative_2",
        "relative": 2,
        "params": {"trend": "4h up", "dip": 0.02, "trigger": "hl",
                   "bar": "1h"},
        "exit_rule": exit_rule,
        "rule_label": setting,
        "fee_model": "funded",
        "source": "near_miss_push_2026_12_21.json",
        "source_tune": ch["tune"],
        "source_test": ch["test"],
        "positive_months": ch.get("positive_months", []),
        "shuffle_max": ch["shuffle_max"],
        "repeat": True,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "recorded_at": now,
        "previous_status": "none",
        "promoted_at": now,
        "promotion": (
            "Anthony 2026-12-21: add AIXBTUSD relative 2 as the eighth "
            "funded-only paper forward book after hold 48h passed all five "
            "funded gates."
        ),
        "paper_book": True,
        "one_book_per_coin": True,
        "book_key": BOOK_KEY,
        "paper_runner": "family_rel_paper_books.py --loop",
        "paper_book_command": "C:/Python314/python.exe family_rel_paper_books.py --loop",
        "paper_state": str(HERE / f"paper_forward_{BOOK_KEY}_state.json"),
        "paper_events": str(HERE / f"paper_forward_{BOOK_KEY}_events.jsonl"),
        "paper_tally": str(HERE / f"paper_forward_{BOOK_KEY}_tally.json"),
        "paper_heartbeat": str(HERE / "logs" / f"paper_forward_{BOOK_KEY}.hb"),
        "paper_combined_tally": str(HERE / "paper_family_relatives_tally.json"),
        "start_balance_usd": 1000.0,
        "stake_usd": 1000.0,
        "fee_per_side_pct": 0.04,
        "fee_round_trip_pct": 0.08,
        "fee_label": "Kraken Funded (0.04% spread a side, no commission)",
        "exact_rule": setting,
        "entry_rule": entry_rule,
        "signal_timeframe": "1h",
        "horizon_bars": 48,
        "goal_pct": 3.0,
        "trail_pct": 3.0,
        "stop_rule": stop_rule,
        "setting": {
            "params": {"trend": "4h up", "dip": 0.02, "trigger": "hl",
                       "bar": "1h"},
            "goal_pct": 3.0,
            "trail_pct": 3.0,
            "hold_bars": 48,
            "timeframe": "1h",
            "stop_rule": stop_rule,
            "fee_model": "funded",
        },
        "promoted_from": "near_miss_push_2026_12_21.json",
    })
    book.pop("loosened_entry_test", None)

    existing = doc["models"].get("AIXBTUSD") or []
    existing = [m for m in existing if m.get("model_id") != MODEL_ID]
    existing.append(book)
    doc["models"]["AIXBTUSD"] = existing

    meta = doc.get("family_relatives_paper_books") or {}
    meta_books = [m for m in meta.get("books", []) if m.get("book_key") != BOOK_KEY]
    meta_books.append({
        "coin": "AIXBTUSD",
        "relative": 2,
        "model_id": MODEL_ID,
        "book_key": BOOK_KEY,
        "old_status": "none",
        "new_status": "paper_forward",
        "start_balance_usd": 1000.0,
        "rule": setting,
        "setting": {
            "params": {"trend": "4h up", "dip": 0.02, "trigger": "hl",
                       "bar": "1h"},
            "goal_pct": 3.0,
            "trail_pct": 3.0,
            "hold_bars": 48,
            "timeframe": "1h",
            "stop_rule": stop_rule,
            "fee_model": "funded",
        },
        "state": str(HERE / f"paper_forward_{BOOK_KEY}_state.json"),
        "events": str(HERE / f"paper_forward_{BOOK_KEY}_events.jsonl"),
        "tally": str(HERE / f"paper_forward_{BOOK_KEY}_tally.json"),
    })
    meta.update({
        "updated_at": now,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "books": meta_books,
    })
    doc["family_relatives_paper_books"] = meta
    doc["updated_at"] = now

    tmp = MODELS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    tmp.replace(MODELS)

    out = {
        "recorded_at": now,
        "book_key": BOOK_KEY,
        "model_id": MODEL_ID,
        "coin": "AIXBTUSD",
        "relative": 2,
        "setting": setting,
        "setting_params": {"trend": "4h up", "dip": 0.02, "trigger": "hl",
                           "bar": "1h"},
        "goal_pct": 3.0,
        "trail_pct": 3.0,
        "horizon_bars": 48,
        "fee_model": "funded",
        "fee_per_side_pct": 0.04,
        "start_balance_usd": 1000.0,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "source": "near_miss_push_2026_12_21.json",
        "source_tune": ch["tune"],
        "source_test": ch["test"],
        "positive_months": ch.get("positive_months", []),
        "shuffle_max": ch["shuffle_max"],
        "repeat": True,
        "model_count": len(doc["models"]["AIXBTUSD"]),
        "book_count": len(meta_books),
    }
    (HERE / "aixbt_paper_book_2026_12_21.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "aixbt_paper_book_2026_12_21.md").write_text(
        "# AIXBTUSD eighth paper book\n\n"
        f"- Book: `{BOOK_KEY}` (`{MODEL_ID}`)\n"
        "- Coin: AIXBTUSD, relative 2, hold 48h, trail 3%\n"
        f"- Setting: {setting}\n"
        "- Size: $1,000, funded-only 0.04% per side\n"
        "- Flags: paper_only true, sent false, phone_push false, "
        "live_config_changed false\n"
        f"- Source: near_miss_push_2026_12_21.json; funded tune "
        f"{ch['tune']['net']:+.2f} ({ch['tune']['n']} trades), test "
        f"{ch['test']['net']:+.2f} ({ch['test']['n']} trades), shuffle max "
        f"{ch['shuffle_max']:.2f}, repeat true\n\n"
        "The runner reads this book from `BOOKS` in `family_rel_paper_books.py` "
        "and writes the AIXBTUSD state, events, tally, and heartbeat in the "
        "same loop as the other seven.\n",
        encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
