"""Add WIFUSD relative 5 (hump 2.3%) as the seventh paper-only family book."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = HERE / "coin_prediction_models.json"
REPORT = HERE / "new_coins_gate_fix_2026_12_21.json"
BOOK_KEY = "family_rel5_wifusd"
MODEL_ID = "family_rel5_wifusd_funded"


def iso_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main():
    now = iso_now()
    doc = json.loads(MODELS.read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    x = report["coins"]["WIFUSD"]
    f = x["chosen"]
    setting = f["setting"]
    entry_rule = (
        "On each closed 1h bar: rise-dip-rise hump at 2.3%: close 2 bars "
        "ago >= 2.3% above min low of bars -4..-2; previous bar low <= that "
        "bar's high x 0.977; previous low > base low; current close >= "
        "previous low x 1.023 and > close 2 bars ago; 80% valid bars in "
        "last 5. Buy next 1h open."
    )
    exit_rule = (
        "Stop = previous (dip) bar low x 0.999; goal +3%; trail 2.0% "
        "under high after +2.0%; max hold 12 bars (12h)."
    )
    stop_rule = "previous (dip) bar low x 0.999"

    uni = next(
        m for m in doc["models"]["UNIUSD"]
        if m.get("model_id") == "family_rel5_uniusd_funded"
    )
    book = copy.deepcopy(uni)
    book.update({
        "model_id": MODEL_ID,
        "status": "paper_forward",
        "candle": "1h",
        "family": "dead_family_relative_5",
        "relative": 5,
        "params": {"threshold": 0.023, "bar": "1h"},
        "exit_rule": exit_rule,
        "rule_label": setting,
        "fee_model": "funded",
        "source": "new_coins_gate_fix_2026_12_21.json",
        "source_tune": f["tune"],
        "source_test": f["test"],
        "positive_months": f["positive_months"],
        "shuffle_max": f["shuffle_max"],
        "repeat": True,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "recorded_at": now,
        "previous_status": "none",
        "promoted_at": now,
        "promotion": (
            "Anthony 2026-12-21: add WIFUSD relative 5 as the seventh "
            "funded-only paper forward book after its fifth-gate repeat."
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
        "horizon_bars": 12,
        "goal_pct": 3.0,
        "trail_pct": 2.0,
        "stop_rule": stop_rule,
        "setting": {
            "params": {"threshold": 0.023, "bar": "1h"},
            "goal_pct": 3.0,
            "trail_pct": 2.0,
            "hold_bars": 12,
            "timeframe": "1h",
            "stop_rule": stop_rule,
            "fee_model": "funded",
        },
        "promoted_from": "new_coins_gate_fix_2026_12_21.json",
    })
    book.pop("loosened_entry_test", None)

    existing = doc["models"].get("WIFUSD") or []
    existing = [m for m in existing if m.get("model_id") != MODEL_ID]
    existing.append(book)
    doc["models"]["WIFUSD"] = existing

    meta = doc.get("family_relatives_paper_books") or {}
    meta_books = [m for m in meta.get("books", []) if m.get("book_key") != BOOK_KEY]
    meta_books.append({
        "coin": "WIFUSD",
        "relative": 5,
        "model_id": MODEL_ID,
        "book_key": BOOK_KEY,
        "old_status": "none",
        "new_status": "paper_forward",
        "start_balance_usd": 1000.0,
        "rule": setting,
        "setting": {
            "params": {"threshold": 0.023, "bar": "1h"},
            "goal_pct": 3.0,
            "trail_pct": 2.0,
            "hold_bars": 12,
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
        "coin": "WIFUSD",
        "relative": 5,
        "setting": setting,
        "setting_params": {"threshold": 0.023, "bar": "1h"},
        "goal_pct": 3.0,
        "trail_pct": 2.0,
        "horizon_bars": 12,
        "fee_model": "funded",
        "fee_per_side_pct": 0.04,
        "start_balance_usd": 1000.0,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "source": "new_coins_gate_fix_2026_12_21.json",
        "source_tune": f["tune"],
        "source_test": f["test"],
        "positive_months": f["positive_months"],
        "shuffle_max": f["shuffle_max"],
        "repeat": True,
        "model_count": len(doc["models"]["WIFUSD"]),
        "book_count": len(meta_books),
    }
    (HERE / "wif_paper_book_2026_12_21.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "wif_paper_book_2026_12_21.md").write_text(
        "# WIFUSD seventh paper book\n\n"
        f"- Book: `{BOOK_KEY}` (`{MODEL_ID}`)\n"
        "- Coin: WIFUSD, relative 5\n"
        f"- Setting: {setting}\n"
        "- Size: $1,000, funded-only 0.04% per side\n"
        "- Flags: paper_only true, sent false, phone_push false, "
        "live_config_changed false\n"
        f"- Source: new_coins_gate_fix_2026_12_21.json; funded tune "
        f"{f['tune']['net']:+.2f} ({f['tune']['n']} trades), test "
        f"{f['test']['net']:+.2f} ({f['test']['n']} trades), shuffle max "
        f"{f['shuffle_max']:.2f}, repeat true\n\n"
        "The runner reads this book from `BOOKS` in `family_rel_paper_books.py` "
        "and writes the WIFUSD state, events, tally, and heartbeat in the same "
        "loop as the other six.\n",
        encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
