"""Record the fast ZECUSD/SUIUSD/NEARUSD paper book in coin_prediction_models.json.

Paper-only record.  The model entries carry the rule numbers in `params` and
`paper_book_goal_pct`; they intentionally omit the scanner-read top-level
`goal_pct`/`goal`/`exit` keys so the live scanner goal watch is not changed.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = HERE / "coin_prediction_models.json"
BOOK_KEY = "watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180"
RUNNER = "watch_list_fast_zec_sui_near_forward.py --loop"
COINS = ("ZECUSD", "SUIUSD", "NEARUSD")
PAIRS = {"ZECUSD": "ZEC/USD", "SUIUSD": "SUI/USD", "NEARUSD": "NEAR/USD"}


def iso_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def model_entry(coin, now):
    model_id = f"fast_{coin[:-3].lower()}_w24_x2p5_g1p5_s1_h180_paper"
    return {
        "model_id": model_id,
        "coin": coin,
        "pair": PAIRS[coin],
        "status": "paper_forward",
        "family": "fast_sleeve",
        "pattern": "momentum",
        "shape": "fast 24m move + $0.10 push",
        "candle": "1m",
        "book_key": BOOK_KEY,
        "paper_runner": RUNNER,
        "paper_tally": str(HERE / f"paper_forward_{BOOK_KEY}_tally.json"),
        "params": {
            "window_min": 24,
            "entry_move_pct": 2.5,
            "push_usd": 0.10,
            "wait_cap_min": 180,
            "goal_pct": 1.5,
            "stop_pct": 1.0,
            "hold_min": 180,
            "slot_usd": 1000.0,
        },
        "paper_book_goal_pct": 1.5,
        "paper_book_stop_pct": 1.0,
        "paper_book_hold_min": 180,
        "rule_label": (
            f"{coin} fast rule: +2.5% move over 24 minutes, $0.10 push entry, "
            "goal 1.5%, stop 1%, hold 180 minutes, full $1,000 slot"
        ),
        "entry_rule": (
            "1m close >= close 24 minutes ago x 1.025; watch row at signal "
            "close; wait up to 180m for watch net >= $0.10; enter at push price."
        ),
        "exit_rule": (
            "Goal +1.50%; stop -1.00%; hold cap 180 minutes; stop first on a "
            "same-minute tie; own coin round-trip spread cost."
        ),
        "slot_rule": (
            "full $1,000 slot; one position; earliest push takes the slot; "
            "ZECUSD first on an exact tie"
        ),
        "tie_order": list(COINS),
        "source": "Tests by Rambo on 356 days (2026-01-01..2026-12-23)",
        "source_test": {
            "tape_days": 356,
            "tape_start": "2026-01-01",
            "tape_end": "2026-12-23",
            "paychecks": 10,
            "net_after_fees_usd": 740.95,
            "quarters_held": "3 of 4",
            "quarter_failed": "Q1 2026",
        },
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "recorded_at": now,
    }


def main():
    now = iso_now()
    doc = json.loads(MODELS.read_text(encoding="utf-8"))
    models = doc.setdefault("models", {})
    for coin in COINS:
        ent = model_entry(coin, now)
        existing = models.get(coin) or []
        if isinstance(existing, dict):
            existing = [existing]
        existing = [m for m in existing if m.get("model_id") != ent["model_id"]]
        existing.append(ent)
        models[coin] = existing
    doc["fast_zec_sui_near_paper_book"] = {
        "updated_at": now,
        "book_key": BOOK_KEY,
        "coins": list(COINS),
        "tie_order": list(COINS),
        "rule": "fast rule: +2.5% move over 24 minutes, $0.10 push entry, goal 1.5%, stop 1%, hold 180 minutes, full $1,000 slot",
        "slot_rule": "full $1,000 slot; one position; earliest push takes the slot; ZECUSD first on an exact tie",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "runner": RUNNER,
        "tally": str(HERE / f"paper_forward_{BOOK_KEY}_tally.json"),
        "state": str(HERE / f"paper_forward_{BOOK_KEY}_state.json"),
        "events": str(HERE / f"paper_forward_{BOOK_KEY}_events.jsonl"),
        "expected": {
            "tape_days": 356,
            "paychecks": 10,
            "net_after_fees_usd": 740.95,
            "quarters_held": "3 of 4",
            "quarter_failed": "Q1 2026",
        },
    }
    doc["updated_at"] = now
    tmp = MODELS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(MODELS)

    out = {
        "recorded_at": now,
        "book_key": BOOK_KEY,
        "coins": list(COINS),
        "rule": {
            "window_min": 24,
            "entry_move_pct": 2.5,
            "push_usd": 0.10,
            "wait_cap_min": 180,
            "goal_pct": 1.5,
            "stop_pct": 1.0,
            "hold_min": 180,
            "slot_usd": 1000.0,
        },
        "slot_rule": "full $1,000 slot; one position; earliest push takes the slot; ZECUSD first on an exact tie",
        "expected": {
            "tape_days": 356,
            "paychecks": 10,
            "net_after_fees_usd": 740.95,
            "quarters_held": "3 of 4",
            "quarter_failed": "Q1 2026",
        },
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "coin_models": {c: len(models[c]) for c in COINS},
    }
    (HERE / "fast_zec_sui_near_paper_book_2026_12_23.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "fast_zec_sui_near_paper_book_2026_12_23.md").write_text(
        "# Fast ZEC/SUI/NEAR paper book (2026-12-23)\n\n"
        f"- Book key: `{BOOK_KEY}`\n"
        "- Coins: ZECUSD, SUIUSD, NEARUSD (tie order ZEC first)\n"
        "- Rule: +2.5% move over 24 minutes; watch row at signal close; "
        "$0.10 push entry; goal +1.5%, stop -1.0%, hold 180 minutes; "
        "full $1,000 slot; own coin round-trip spread cost\n"
        "- Slot rule: one position; earliest push takes the slot; exact tie: "
        "ZECUSD, then SUIUSD, then NEARUSD\n"
        "- Rambo 356-day test (2026-01-01..2026-12-23): 10 paychecks, "
        "net $740.95 after fees, held 3 of 4 quarters (Q1 2026 failed)\n"
        "- Flags: paper_only true, sent false, phone_push false, "
        "live_config_changed false\n\n"
        "Per-coin model entries carry the rule in `params`; they omit the "
        "scanner-read top-level goal keys so the live scanner goal watch stays "
        "unchanged.\n",
        encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
