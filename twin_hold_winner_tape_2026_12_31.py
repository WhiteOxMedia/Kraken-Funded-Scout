"""Tape measurement for Anthony's "never sell at a loss, close on an increase" idea.

Paper only, read-only. Uses the rebuilt true-twin 1m tape cache (54 coins).
Follows every qualifying push in the 1k tape window:
enter at the push minute close, cost 0.40% round trip, green when a later bar
close is strictly above entry * (1 + 0.004), dead when a later bar low first
drops 3% below entry (entry * 0.97, the $970 line on a full $1,000 stake).

Usage:
  python twin_hold_winner_tape_2026_12_31.py --out-json hold_winner_tape_20261231.json \
      --out-md HOLD_WINNER_TAPE_REPORT_2026_12_31.md
"""
from __future__ import annotations

import argparse
import heapq
import json
import shutil
import statistics
import tempfile
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import scout_paths

SB = Path(scout_paths.sandbox_dir())
START_TS = 1786579200
N0 = 199811
CUTOFF_TS = 1798567800
COST_RT = 0.004
DROP_PCT = 0.03
COINS = [
    "BTCUSD", "ETHUSD", "LINKUSD", "BCHUSD", "XDGUSD", "ARBUSD", "AAVEUSD",
    "AVAXUSD", "BNBUSD", "CRVUSD", "DOTUSD", "FILUSD", "GRASSUSD", "ADAUSD",
    "HBARUSD", "INJUSD", "KAITOUSD", "LDOUSD", "LTCUSD", "MOODENGUSD",
    "NEARUSD", "PNUTUSD", "SOLUSD", "SUSD", "TRUMPUSD", "UNIUSD", "WLDUSD",
    "XRPUSD", "ALGOUSD", "APTUSD", "ATOMUSD", "ETCUSD", "JTOUSD", "JUPUSD",
    "ONDOUSD", "OPUSD", "POLUSD", "POPCATUSD", "RENDERUSD", "STXUSD",
    "SUIUSD", "TAOUSD", "TIAUSD", "TRXUSD", "WIFUSD", "AIXBTUSD",
    "ASTERUSD", "FARTCOINUSD", "HYPEUSD", "PENGUUSD", "PUMPUSD",
    "VIRTUALUSD", "XPLUSD", "ZECUSD",
]
CI = {c: i for i, c in enumerate(COINS)}
SEGMENTS = (("2026-09-21T21:08:40+00:00", "2026-11-25T02:49:36+00:00"),
            ("2026-12-17T16:31:00+00:00", "2026-12-29T15:44:31+00:00"))


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def _raw_segments():
    out = []
    for a, b in SEGMENTS:
        ta = int(datetime.fromisoformat(a).timestamp())
        tb = int(datetime.fromisoformat(b).timestamp())
        out.append((ta - ta % 60, tb - tb % 60))
    return out


def load_pushes(meta_path):
    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    segs = _raw_segments()

    def in_seg(ts):
        return any(lo <= int(ts) <= hi for lo, hi in segs)

    pushes = {}
    for r in meta.get("push_records") or []:
        if r.get("outcome") != "pushed":
            continue
        if not in_seg(r.get("pick_ts") or 0) or not in_seg(r.get("push_ts") or 0):
            continue
        db = str(r.get("db") or "")
        if db not in CI:
            continue
        key = (db, int(r["push_ts"]))
        pushes[key] = r
    return sorted(pushes.values(), key=lambda r: (r["db"], int(r["push_ts"])))


def _extract_npz(npz_path):
    tmp = Path(tempfile.mkdtemp(prefix="twin_tape_"))
    zf = zipfile.ZipFile(npz_path)
    for name in ("O.npy", "H.npy", "L.npy", "C.npy"):
        with zf.open(name) as src, open(tmp / name, "wb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
    zf.close()
    return tmp


def measure(npz_path, pushes):
    # Per-push state, keyed by an integer id.
    rows = []
    by_ci = defaultdict(list)
    for r in pushes:
        pair = str(r.get("db") or "")
        ci = CI.get(pair)
        if ci is None:
            continue
        push_ts = int(r["push_ts"])
        g = int(r.get("push_g") if r.get("push_g") is not None else (push_ts - START_TS) // 60)
        if g < 0 or g >= N0:
            continue
        pid = len(rows)
        rows.append({
            "pid": pid, "pair": pair, "ci": ci, "push_ts": push_ts, "push_g": g,
            "entry": None, "entry_src": None,
            "target": None, "death": None,
            "status": "open",
            "close_green_g": None,
            "high_touch_g": None,
            "dead_g": None,
        })
        by_ci[ci].append(pid)

    tmp = _extract_npz(npz_path)
    try:
        O = np.load(tmp / "O.npy", mmap_mode="r")
        H = np.load(tmp / "H.npy", mmap_mode="r")
        L = np.load(tmp / "L.npy", mmap_mode="r")
        C = np.load(tmp / "C.npy", mmap_mode="r")
        for ci, pids in sorted(by_ci.items()):
            pids.sort(key=lambda i: rows[i]["push_ts"])
            c_arr = C[ci]
            h_arr = H[ci]
            l_arr = L[ci]
            o_arr = O[ci]
            for pid in pids:
                rec = rows[pid]
                g = rec["push_g"]
                entry = float(c_arr[g])
                if not (entry > 0.0) or (
                    float(o_arr[g]) <= 0.0 and float(h_arr[g]) <= 0.0
                    and float(l_arr[g]) <= 0.0
                ):
                    entry = float(rec.get("push_price") or 0.0) if False else 0.0
                if entry <= 0.0:
                    # fall back to last valid close at/before the push minute
                    for gg in range(g, max(-1, g - 120), -1):
                        cc = float(c_arr[gg])
                        if cc > 0.0:
                            entry = cc
                            break
                if entry <= 0.0:
                    rec["status"] = "no_entry"
                    continue
                rec["entry"] = entry
                rec["target"] = entry * (1.0 + COST_RT)
                rec["death"] = entry * (1.0 - DROP_PCT)

            close_heap = []
            death_heap = []
            high_heap = []
            active = set()
            pi = 0
            first_g = rows[pids[0]]["push_g"]
            for g in range(first_g + 1, N0):
                hi = float(h_arr[g])
                lo = float(l_arr[g])
                cl = float(c_arr[g])
                if hi <= 0.0 and lo <= 0.0 and cl <= 0.0:
                    continue
                while pi < len(pids) and rows[pids[pi]]["push_g"] < g:
                    pid = pids[pi]
                    rec = rows[pid]
                    pi += 1
                    if rec["entry"] is None:
                        continue
                    active.add(pid)
                    heapq.heappush(close_heap, (rec["target"], pid))
                    heapq.heappush(death_heap, (-rec["death"], pid))
                    heapq.heappush(high_heap, (rec["target"], pid))
                if not active:
                    continue
                # Intrabar high touch reference first (even on the closing bar).
                while high_heap:
                    tgt, pid = high_heap[0]
                    if hi < tgt:
                        break
                    heapq.heappop(high_heap)
                    if pid in active and rows[pid]["high_touch_g"] is None:
                        rows[pid]["high_touch_g"] = g
                # Death first (conservative when one minute touches both levels).
                while death_heap:
                    neg_d, pid = death_heap[0]
                    if -neg_d < lo:
                        break
                    heapq.heappop(death_heap)
                    if pid not in active or rows[pid]["status"] != "open":
                        continue
                    rows[pid]["status"] = "dead_before_green"
                    rows[pid]["dead_g"] = g
                    active.discard(pid)
                # Close strictly above entry plus round-trip cost.
                while close_heap:
                    tgt, pid = close_heap[0]
                    if not (cl > tgt):
                        break
                    heapq.heappop(close_heap)
                    if pid not in active or rows[pid]["status"] != "open":
                        continue
                    rows[pid]["status"] = "green"
                    rows[pid]["close_green_g"] = g
                    active.discard(pid)
            for pid in active:
                rows[pid]["status"] = "unresolved"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # Build aggregates.
    by_coin = []
    for pair in sorted({r["pair"] for r in rows}):
        rs = [r for r in rows if r["pair"] == pair]
        green = [r for r in rs if r["status"] == "green"]
        dead = [r for r in rs if r["status"] == "dead_before_green"]
        unresolved = [r for r in rs if r["status"] == "unresolved"]
        gt = sorted((r["close_green_g"] - r["push_g"]) for r in green)
        touch = [r for r in rs if r["high_touch_g"] is not None]
        by_coin.append({
            "pair": pair, "pushes": len(rs),
            "green": len(green),
            "green_pct": round(100.0 * len(green) / len(rs), 4) if rs else None,
            "dead_before_green": len(dead),
            "dead_pct": round(100.0 * len(dead) / len(rs), 4) if rs else None,
            "unresolved": len(unresolved),
            "high_touch": len(touch),
            "high_touch_pct": round(100.0 * len(touch) / len(rs), 4) if rs else None,
            "median_min": round(statistics.median(gt), 3) if gt else None,
            "worst_min": round(max(gt), 3) if gt else None,
        })

    def agg(rs):
        green = [r for r in rs if r["status"] == "green"]
        dead = [r for r in rs if r["status"] == "dead_before_green"]
        unresolved = [r for r in rs if r["status"] == "unresolved"]
        gt = sorted((r["close_green_g"] - r["push_g"]) for r in green)
        touch = [r for r in rs if r["high_touch_g"] is not None]
        return {
            "pushes": len(rs), "green": len(green),
            "green_pct": round(100.0 * len(green) / len(rs), 4) if rs else None,
            "dead_before_green": len(dead),
            "dead_pct": round(100.0 * len(dead) / len(rs), 4) if rs else None,
            "unresolved": len(unresolved), "no_entry": sum(1 for r in rs if r["status"] == "no_entry"),
            "high_touch": len(touch),
            "high_touch_pct": round(100.0 * len(touch) / len(rs), 4) if rs else None,
            "median_min": round(statistics.median(gt), 3) if gt else None,
            "worst_min": round(max(gt), 3) if gt else None,
        }

    return {
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper": True, "sent": False, "phone_push": False,
        "method": {
            "qualifying_push": "real pushed records in the two proven pick segments, unique by coin + push minute",
            "entry": "close of the 1m bar at the push minute (real fill; placeholder push price not used)",
            "green": "close of a later 1m bar strictly above entry * (1 + 0.004); 0.40% round-trip cost",
            "dead_before_green": "a later 1m bar low at or below entry * (1 - 0.03) before green; 0.03 = $970 line on a full $1,000 stake",
            "high_touch_reference": "a later 1m bar high at or above entry * (1 + 0.004), recorded even if the bar close is below it",
            "missing_bars": "zero-OHLC bars skipped",
            "time_unit": "minutes from push minute to the green bar close",
        },
        "window": {"start_utc": iso(START_TS), "cutoff_utc": iso(CUTOFF_TS)},
        "whole_tape": agg(rows),
        "by_coin": by_coin,
    }


def render_md(doc):
    w = doc["whole_tape"]
    lines = [
        "# Tape measurement: wait until price is above entry plus cost",
        "",
        "Paper only. Read-only tape measurement from the rebuilt true-twin 1m tape.",
        "No live order, no live trade, no live rule change.",
        "",
        "## Method",
        "",
        "- Qualifying pushes: every real pushed record in the two proven pick segments (same gate as the true twin).",
        "- Entry: close of the 1m bar at the push minute (real fill; placeholder push price not used).",
        "- Cost: 0.40% round trip.",
        "- Green: close of a later 1m bar strictly above entry x 1.004.",
        "- Dead before green: a later 1m bar low at or below entry x 0.97 (the $970 line on a full $1,000 stake).",
        "- Time is minutes from the push minute to the green bar close.",
        "- Zero-OHLC bars are skipped.",
        "",
        "## Whole tape",
        "",
        "| Pushes | Green (close > entry + cost) | Green % | Dead before green (-3%) | Dead % | Unresolved at tape end | High touch (intrabar) | High touch % | Median minutes | Worst minutes |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| {w['pushes']} | {w['green']} | {w['green_pct']} | {w['dead_before_green']} | {w['dead_pct']} | {w['unresolved']} | {w['high_touch']} | {w['high_touch_pct']} | {w['median_min']} | {w['worst_min']} |",
        "",
        "## By coin",
        "",
        "Sorted by green share, lowest first (the coins that never come back are at the top).",
        "",
        "| Coin | Pushes | Green | Green % | Dead before green | Dead % | Unresolved | High touch | High touch % | Median min | Worst min |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for c in sorted(doc["by_coin"], key=lambda x: (x["green_pct"], x["pair"])):
        lines.append(
            f"| {c['pair']} | {c['pushes']} | {c['green']} | {c['green_pct']} | "
            f"{c['dead_before_green']} | {c['dead_pct']} | {c['unresolved']} | "
            f"{c['high_touch']} | {c['high_touch_pct']} | {c['median_min']} | {c['worst_min']} |"
        )
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--meta", default="paper_twin_2026_12_29_cache_meta.json")
    ap.add_argument("--npz", default=str(SB / "paper_twin_2026_12_29_cache.npz"))
    ap.add_argument("--out-json", default="hold_winner_tape_20261231.json")
    ap.add_argument("--out-md", default="HOLD_WINNER_TAPE_REPORT_2026_12_31.md")
    args = ap.parse_args()
    pushes = load_pushes(args.meta)
    print("qualifying pushes", len(pushes), flush=True)
    doc = measure(args.npz, pushes)
    Path(args.out_json).write_text(json.dumps(doc, indent=2), encoding="utf-8")
    Path(args.out_md).write_text(render_md(doc), encoding="utf-8")
    print("whole", doc["whole_tape"])
    print("wrote", args.out_json, args.out_md)


if __name__ == "__main__":
    main()
