"""Tests for the three twin report fields fixed on 2027-01-01.

Paper only. No live file, no live order, no live setting.
Run: python -X utf8 test_twin_report_fields_20270101.py

Covers:
  1. net_dollars_realized and net_dollars_per_trade add every source that
     exists, including crash_bid and a made-up source, and name the sources;
  2. worst_trade_usd takes the smallest single trade across two starts with
     different worst trades, not their sum;
  3. fast-mode path copies are labelled copies, not extra starts.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import paper_twin_2026_12_29 as tw

PASS = 0
FAIL = 0
FAILED = []


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS  " + name)
    else:
        FAIL += 1
        FAILED.append(name)
        print("FAIL  " + name + "  " + str(detail))


def main():
    # ── 1. net dollars includes every source that exists ─────────────────
    counters = {
        "realized_cents_push": 100,
        "realized_cents_racer": -50,
        "realized_cents_champion": 25,
        "realized_cents_crash_bid": 500,
        "realized_cents_made_up": -75,
        "realized_cents_tide_FLAT": 100,
        "realized_cents_tide_OUT": -50,
        "realized_cents_tide_RISING": 500,
        "trades_push": 1,
        "trades_racer": 1,
        "trades_champion": 1,
        "trades_crash_bid": 2,
        "trades_made_up": 1,
        "trades_tide_FLAT": 1,
        "trades_tide_OUT": 1,
        "trades_tide_RISING": 1,
        "entries_push": 1,
        "entries_racer": 1,
        "entries_champion": 1,
        "entries_crash_bid": 2,
        "entries_made_up": 1,
        "entries_tide_FLAT": 1,
        "entries_tide_OUT": 1,
        "entries_tide_RISING": 1,
        "trades": 6,
    }
    s = tw._summarize_sources(counters)
    check("net: sums push, racer, champion, crash_bid and made-up source",
          s["net_dollars_realized"] == 5.0, s)
    check("net: Arm T tide aliases are not counted twice",
          s["net_dollars_realized"] != 10.5 and s["net_dollars_realized"] != 15.5,
          s)
    check("net: per trade uses all closed trades",
          s["net_dollars_per_trade"] == round(5.0 / 6, 6), s)
    check("net: names every source it adds",
          s["net_dollars_sources"] ==
          ["push", "racer", "champion", "crash_bid", "made_up"], s)
    check("net: source_stats keeps every source row",
          list(s["source_stats"]) ==
          ["push", "racer", "champion", "crash_bid", "made_up"], s)
    s_alias = tw._summarize_sources({
        "realized_cents_push": 100,
        "realized_cents_tide_FLAT": 100,
        "realized_cents_tide_OUT": 100,
        "realized_cents_tide_RISING": 100,
        "trades_push": 1,
        "trades": 1,
    })
    check("net: one push close plus three tide aliases counts once",
          s_alias["net_dollars_realized"] == 1.0
          and s_alias["net_dollars_per_trade"] == 1.0
          and s_alias["net_dollars_sources"] ==
          ["push", "racer", "champion"], s_alias)
    check("net: crash_bid row holds its real money",
          s["source_stats"]["crash_bid"]["realized_dollars"] == 5.0, s)
    # crash_bid in mode with no closes still gets a row and is named.
    s0 = tw._summarize_sources({"trades": 0}, entry_mode="crash-bid")
    check("net: crash-bid mode names crash_bid even with no closes",
          "crash_bid" in s0["net_dollars_sources"]
          and s0["source_stats"]["crash_bid"]["realized_dollars"] == 0.0,
          s0)

    # ── 2. worst trade is the smallest single trade, not a sum ───────────
    start_a = {"counters": {
        "worst_trade_cents": -36239,
        "realized_cents_made_up": 120,
        "trades_made_up": 1,
        "trades": 1,
    }}
    start_b = {"counters": {
        "worst_trade_cents": -1250,
        "realized_cents_made_up": -20,
        "trades_made_up": 1,
        "trades": 1,
    }}
    merged = tw._merge_tier_counters([start_a], [start_b])
    check("worst: two starts take the minimum, not the sum",
          merged.get("worst_trade_cents") == -36239, merged)
    check("worst: sum would have been -37489",
          merged.get("worst_trade_cents") != -37489, merged)
    check("worst: other counters still sum across starts",
          merged.get("realized_cents_made_up") == 100
          and merged.get("trades") == 2, merged)

    # ── 3. fast-mode path copies are copies, not extra starts ────────────
    lab0 = tw._path_copy_label(0, [0, 1, 2], True)
    lab1 = tw._path_copy_label(1, [0, 1, 2], True)
    check("starts: real path is not a copy",
          lab0["is_copy"] is False
          and lab0["counts_as_new_start"] is True, lab0)
    check("starts: fast-mode path 1 is labelled a copy of path 0",
          lab1["is_copy"] is True
          and lab1["copy_of_path"] == 0
          and lab1["counts_as_new_start"] is False, lab1)
    lab_nb = tw._path_copy_label(1, [0, 1, 2], False)
    check("starts: bootstrap mode path 1 is a real path",
          lab_nb["is_copy"] is False, lab_nb)
    rows = [
        {"path": 0, "starts": 2, **lab0},
        {"path": 1, "starts": 2, **lab1},
        {"path": 2, "starts": 2, **tw._path_copy_label(2, [0, 1, 2], True)},
    ]
    sc = tw._tier_start_counts(rows)
    check("starts: real runs only in starts_total",
          sc["starts_total"] == 2, sc)
    check("starts: copied path starts are separate",
          sc["starts_copies_total"] == 4
          and sc["starts_total_with_copies"] == 6, sc)
    check("starts: one real path and two copied paths",
          sc["paths_counted"] == 1 and sc["paths_copied"] == 2, sc)

    print(f"\n{PASS} pass, {FAIL} fail")
    if FAILED:
        print("FAILED:", FAILED)
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
