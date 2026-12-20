#!/usr/bin/env python3
"""Read shared sim result JSON files and print one ranked scorecard.

Usage:
    python sims/scorecard.py <folder>

A JSON file may contain one record object, an array of record objects, or an
object with a "results" array. See sims/scorecard_schema.md for the format.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

ALLOWED_COINS = {
    "contest13",
    "cheap13",
    "liquid10",
    "new23",
    "all26",
    # Import-only labels for today's 35-coin and 25-coin sandbox tapes.
    "all35",
    "all25",
}
ALLOWED_SEGMENTS = {
    "fresh",
    "half1",
    "half2",
    "q1",
    "q2",
    "q3",
    "q4",
    "full",
}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DEFAULT_MIN_TRADES_PER_HALF = 10


class ScorecardError(Exception):
    """Bad input file or record."""


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _require_str(rec: dict[str, Any], key: str, where: str) -> str:
    value = rec.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ScorecardError(f"{where}: {key} must be a non-empty string")
    return value


def _require_number(
    rec: dict[str, Any], key: str, where: str, *, nullable: bool = False
) -> float | None:
    if key not in rec:
        raise ScorecardError(f"{where}: missing required field {key}")
    value = rec[key]
    if value is None and nullable:
        return None
    if not _is_number(value):
        raise ScorecardError(f"{where}: {key} must be a finite number")
    return float(value)


def _validate_gate_detail(
    rec: dict[str, Any], where: str, declared: bool
) -> None:
    detail = rec.get("gate_detail")
    if detail is None:
        if declared:
            raise ScorecardError(
                f"{where}: gate_pass is true but gate_detail is missing"
            )
        return
    if not isinstance(detail, dict):
        raise ScorecardError(f"{where}: gate_detail must be an object")

    min_trades = detail.get("min_trades_per_half", DEFAULT_MIN_TRADES_PER_HALF)
    if isinstance(min_trades, bool) or not isinstance(min_trades, int) or min_trades < 1:
        raise ScorecardError(
            f"{where}: gate_detail.min_trades_per_half must be a positive integer"
        )

    for key in ("half1_trades", "half2_trades"):
        if key not in detail:
            raise ScorecardError(f"{where}: gate_detail missing {key}")
        value = detail[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ScorecardError(
                f"{where}: gate_detail.{key} must be a non-negative integer"
            )

    for key in ("half1_mean_net_pct", "half2_mean_net_pct"):
        if key not in detail:
            raise ScorecardError(f"{where}: gate_detail missing {key}")
        if not _is_number(detail[key]):
            raise ScorecardError(
                f"{where}: gate_detail.{key} must be a finite number"
            )

    quarters = detail.get("quarter_means_pct")
    if quarters is not None:
        if not isinstance(quarters, list) or len(quarters) != 4:
            raise ScorecardError(
                f"{where}: gate_detail.quarter_means_pct must be null or a list of 4 numbers"
            )
        if not all(_is_number(q) for q in quarters):
            raise ScorecardError(
                f"{where}: gate_detail.quarter_means_pct must contain finite numbers"
            )

    h1_ok = (
        detail["half1_trades"] >= min_trades
        and float(detail["half1_mean_net_pct"]) > 0.0
    )
    h2_ok = (
        detail["half2_trades"] >= min_trades
        and float(detail["half2_mean_net_pct"]) > 0.0
    )
    q_ok = (
        quarters is not None
        and len(quarters) == 4
        and sum(1 for q in quarters if float(q) > 0.0) >= 3
    )
    computed = bool(h1_ok and h2_ok and q_ok)
    if declared != computed:
        raise ScorecardError(
            f"{where}: gate_pass={declared} but gate_detail computes {computed}"
        )


def validate_record(rec: Any, where: str) -> dict[str, Any]:
    if not isinstance(rec, dict):
        raise ScorecardError(f"{where}: record must be a JSON object")

    for key in (
        "rule_name",
        "family",
        "coins",
        "tape",
        "fees",
        "segment",
        "trades",
        "fills",
        "win_rate",
        "mean_net_pct",
        "final_usd",
        "max_dd_pct",
        "gate_pass",
        "source_file",
        "date",
    ):
        if key not in rec:
            raise ScorecardError(f"{where}: missing required field {key}")

    _require_str(rec, "rule_name", where)
    _require_str(rec, "family", where)
    _require_str(rec, "source_file", where)
    _require_str(rec, "date", where)
    if not DATE_RE.match(rec["date"]):
        raise ScorecardError(f"{where}: date must be YYYY-MM-DD")
    if rec["coins"] not in ALLOWED_COINS:
        raise ScorecardError(
            f"{where}: coins={rec['coins']!r} not in {sorted(ALLOWED_COINS)}"
        )
    if rec["segment"] not in ALLOWED_SEGMENTS:
        raise ScorecardError(
            f"{where}: segment={rec['segment']!r} not in {sorted(ALLOWED_SEGMENTS)}"
        )

    tape = rec["tape"]
    if not isinstance(tape, dict):
        raise ScorecardError(f"{where}: tape must be an object")
    for key in ("start", "end", "source"):
        if not isinstance(tape.get(key), str) or not tape[key].strip():
            raise ScorecardError(f"{where}: tape.{key} must be a non-empty string")
    for key in ("start", "end"):
        if not DATE_RE.match(tape[key]):
            raise ScorecardError(f"{where}: tape.{key} must be YYYY-MM-DD")
    for key in ("days", "coin_count"):
        if key in tape:
            value = tape[key]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ScorecardError(f"{where}: tape.{key} must be a non-negative integer")

    fees = rec["fees"]
    if not isinstance(fees, dict):
        raise ScorecardError(f"{where}: fees must be an object")
    for key in ("maker_pct_per_side", "market_pct_per_side"):
        if not _is_number(fees.get(key)) or float(fees[key]) < 0.0:
            raise ScorecardError(f"{where}: fees.{key} must be a non-negative number")
    if not isinstance(fees.get("spread_rule"), str) or not fees["spread_rule"].strip():
        raise ScorecardError(f"{where}: fees.spread_rule must be a non-empty string")

    trades = rec["trades"]
    if isinstance(trades, bool) or not isinstance(trades, int) or trades < 0:
        raise ScorecardError(f"{where}: trades must be an integer >= 0")

    fills = _require_number(rec, "fills", where)
    win_rate = _require_number(rec, "win_rate", where)
    _require_number(rec, "mean_net_pct", where)
    _require_number(rec, "final_usd", where, nullable=True)
    _require_number(rec, "max_dd_pct", where, nullable=True)
    if not (0.0 <= float(fills) <= 100.0):
        raise ScorecardError(f"{where}: fills must be between 0 and 100 (percent)")
    if not (0.0 <= float(win_rate) <= 100.0):
        raise ScorecardError(f"{where}: win_rate must be between 0 and 100 (percent)")

    if not isinstance(rec["gate_pass"], bool):
        raise ScorecardError(f"{where}: gate_pass must be true or false")
    _validate_gate_detail(rec, where, rec["gate_pass"])

    return rec


def load_records(folder: Path) -> list[dict[str, Any]]:
    if not folder.exists():
        raise ScorecardError(f"folder not found: {folder}")
    if not folder.is_dir():
        raise ScorecardError(f"not a folder: {folder}")

    files = sorted(
        p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".json"
    )
    if not files:
        raise ScorecardError(f"no JSON files in {folder}")

    records: list[dict[str, Any]] = []
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ScorecardError(f"{path.name}: cannot read JSON: {exc}") from exc

        if isinstance(data, list):
            items = data
        elif isinstance(data, dict) and "results" in data and "rule_name" not in data:
            items = data["results"]
            if not isinstance(items, list):
                raise ScorecardError(f"{path.name}: results must be a list")
        elif isinstance(data, dict):
            items = [data]
        else:
            raise ScorecardError(
                f"{path.name}: top level must be an object, array, or results list"
            )

        if not items:
            raise ScorecardError(f"{path.name}: contains no records")
        for index, item in enumerate(items):
            where = f"{path.name}[{index}]"
            records.append(validate_record(item, where))

    if not records:
        raise ScorecardError(f"no records found in {folder}")
    return records


def _rank_key(rec: dict[str, Any]) -> tuple[Any, ...]:
    final_usd = rec["final_usd"]
    return (
        1 if rec["gate_pass"] else 0,
        float(rec["mean_net_pct"]),
        float("-inf") if final_usd is None else float(final_usd),
        int(rec["trades"]),
        float(rec["win_rate"]),
    )


def best_per_family(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for rec in records:
        family = rec["family"]
        if family not in best or _rank_key(rec) > _rank_key(best[family]):
            best[family] = rec

    ranked = sorted(
        best.values(),
        key=lambda rec: (
            0 if rec["gate_pass"] else 1,
            -float(rec["mean_net_pct"]),
            float("inf") if rec["final_usd"] is None else -float(rec["final_usd"]),
            -int(rec["trades"]),
            rec["family"].lower(),
        ),
    )
    return ranked


def _fmt_num(value: float | None, decimals: int = 2, suffix: str = "") -> str:
    if value is None:
        return "unknown"
    return f"{float(value):.{decimals}f}{suffix}"


def _fmt_int(value: int) -> str:
    return f"{int(value):,}"


def _gate_label(rec: dict[str, Any]) -> str:
    if rec["gate_pass"]:
        return "PASS"
    detail = rec.get("gate_detail")
    if not isinstance(detail, dict):
        return "FAIL"
    quarters = detail.get("quarter_means_pct")
    if isinstance(quarters, list) and len(quarters) == 4:
        qpos = sum(1 for q in quarters if float(q) > 0.0)
        return f"FAIL(Q+{qpos}/4)"
    return "FAIL(Q?)"


def _gate_reason(rec: dict[str, Any]) -> str:
    detail = rec.get("gate_detail")
    if not isinstance(detail, dict):
        return "gate evidence not recorded"
    min_trades = detail.get("min_trades_per_half", DEFAULT_MIN_TRADES_PER_HALF)
    h1_t = detail.get("half1_trades")
    h2_t = detail.get("half2_trades")
    h1_m = detail.get("half1_mean_net_pct")
    h2_m = detail.get("half2_mean_net_pct")
    quarters = detail.get("quarter_means_pct")
    parts = [
        f"H1 {_fmt_num(h1_m, 2, '%')} ({h1_t} trades, min {min_trades})",
        f"H2 {_fmt_num(h2_m, 2, '%')} ({h2_t} trades, min {min_trades})",
    ]
    if isinstance(quarters, list) and len(quarters) == 4:
        qpos = sum(1 for q in quarters if float(q) > 0.0)
        parts.append(f"quarters positive {qpos}/4")
    else:
        parts.append("quarters not recorded (cannot pass 3-of-4 test)")
    return "; ".join(parts)


def _shorten(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"


def print_scorecard(records: list[dict[str, Any]]) -> None:
    families = best_per_family(records)
    passers = [r for r in families if r["gate_pass"]]
    failed = [r for r in families if not r["gate_pass"]]

    print(
        f"SIM SCORECARD — {len(records)} records, {len(families)} families, "
        f"{len(passers)} gate passers, {len(failed)} failed families"
    )
    print("Ranked table: best rule per family, gate passers first")
    print()

    headers = [
        "#",
        "family",
        "best rule",
        "coins",
        "seg",
        "gate",
        "trades",
        "fill%",
        "win%",
        "mean net%",
        "final $",
        "max DD%",
        "source",
    ]
    rows: list[list[str]] = []
    for index, rec in enumerate(families, start=1):
        rows.append(
            [
                str(index),
                rec["family"],
                _shorten(rec["rule_name"], 52),
                rec["coins"],
                rec["segment"],
                _gate_label(rec),
                _fmt_int(rec["trades"]),
                _fmt_num(rec["fills"], 1),
                _fmt_num(rec["win_rate"], 2),
                _fmt_num(rec["mean_net_pct"], 2),
                _fmt_num(rec["final_usd"], 2),
                _fmt_num(rec["max_dd_pct"], 2),
                Path(rec["source_file"]).name,
            ]
        )

    widths = [
        max(len(headers[i]), *(len(row[i]) for row in rows)) for i in range(len(headers))
    ]

    def line(cells: list[str]) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

    print(line(headers))
    print(line(["-" * width for width in widths]))
    for row in rows:
        print(line(row))

    print()
    print(f"FAILED FAMILIES (no gate passer): {len(failed)}")
    if not failed:
        print("  none")
    for rec in failed:
        print(
            f"  - {rec['family']}: {_shorten(rec['rule_name'], 70)} "
            f"[{rec['coins']}] — {_gate_reason(rec)}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read sim result JSON files and print one ranked scorecard."
    )
    parser.add_argument("folder", type=Path, help="Folder containing result JSON files.")
    args = parser.parse_args(argv)

    try:
        records = load_records(args.folder)
    except ScorecardError as exc:
        print(f"SCORECARD ERROR: {exc}", file=sys.stderr)
        return 2

    print_scorecard(records)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
