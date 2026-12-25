"""Read test for the combined 13-coin 1m test tape.

Loads race_bars_combined_2026_01_01_now.npz, checks continuity, the join at
2026-09-21 00:00 UTC, the overlap day against the gap tape, and prints the
first and last AVAXUSD bar.

Usage:
    python test_combined_tape_2026_12_23.py
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
COMBINED = ROOT / "race_bars_combined_2026_01_01_now.npz"
META = ROOT / "race_tape_combined_2026_01_01_now.json"
OLD = ROOT / "race_bars_back.npz"
GAP = ROOT / "race_bars_gap_2026_09_20.npz"
GAP_META = ROOT / "race_tape_gap_2026_09_20.json"
OUT = ROOT / "combined_tape_read_test_2026_12_23.json"

OLD_T0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
PAIR = "AVAXUSD"
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
FIELDS = ("O", "H", "L", "C", "V", "N", "BV", "SV", "OK")


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def bar_at(ts, o, h, l, c, v, n, ok):
    return dict(ts_utc=iso(ts), ts=int(ts), open=float(o), high=float(h),
                low=float(l), close=float(c), volume=float(v),
                trades=float(n), real_bar=bool(ok))


def main() -> int:
    res = dict(pair=PAIR, combined_file=COMBINED.name)
    if not COMBINED.exists() or not META.exists():
        res.update(continuous="NO", error="combined tape or meta missing")
        OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        print("NO: combined tape or meta missing")
        return 1
    z = np.load(COMBINED)
    meta = json.loads(META.read_text(encoding="utf-8"))
    gap_meta = json.loads(GAP_META.read_text(encoding="utf-8"))
    gap = np.load(GAP)
    t0 = int(meta["t0"])
    end = int(meta["end"])
    n_avax = len(z[PAIR + "_O"])
    expected = (end - t0) // 60
    old_n = len(np.load(OLD)[PAIR + "_O"])
    gap_t0 = int(gap_meta["t0"])
    skip = (t0 + old_n * 60 - gap_t0) // 60
    first_ts = t0
    last_ts = first_ts + (n_avax - 1) * 60
    last_closed = int(time.time() // 60) * 60 - 60

    missing_keys = [c + "_" + f for c in COINS for f in FIELDS if c + "_" + f not in z.files]
    finite = all(np.isfinite(z[c + "_" + f]).all()
                 for c in COINS for f in ("O", "H", "L", "C", "V", "N", "BV", "SV"))
    lengths_ok = all(len(z[c + "_O"]) == n_avax for c in COINS)
    join_step_ok = bool(t0 + old_n * 60 == gap_t0 + skip * 60)
    # Join point: combined last old bar equals old tape last bar; combined first
    # gap bar equals gap tape bar at skip.
    old = np.load(OLD)
    join_ok = (
        bool(np.array_equal(z[PAIR + "_C"][old_n - 1:old_n], old[PAIR + "_C"][-1:]))
        and bool(np.array_equal(z[PAIR + "_C"][old_n:old_n + 1], gap[PAIR + "_C"][skip:skip + 1]))
    )
    # Overlap day in combined equals old tape day 262 and gap head.
    ov_ok = (
        bool(np.array_equal(z[PAIR + "_C"][old_n - skip:old_n],
                            old[PAIR + "_C"][old_n - skip:]))
        and bool(np.array_equal(z[PAIR + "_C"][old_n - skip:old_n],
                                gap[PAIR + "_C"][:skip]))
    )
    checks = dict(
        minutes_equal_expected=bool(n_avax == expected),
        last_bar_is_meta_last=bool(last_ts == int(datetime(
            *map(int, meta["last_bar_utc"][:10].split("-")), tzinfo=timezone.utc).timestamp())
            + (int(meta["last_bar_utc"][11:13]) * 3600
               + int(meta["last_bar_utc"][14:16]) * 60)),
        all_13_coins_present=bool(not missing_keys and lengths_ok and len(COINS) == 13),
        all_values_finite=bool(finite),
        join_step_60s=join_step_ok,
        join_matches_old_and_gap=join_ok,
        overlap_day_matches_old_and_gap=ov_ok,
        last_bar_not_in_future=bool(last_ts <= last_closed),
    )
    continuous = all(checks.values())
    first = bar_at(first_ts, z[PAIR + "_O"][0], z[PAIR + "_H"][0],
                   z[PAIR + "_L"][0], z[PAIR + "_C"][0], z[PAIR + "_V"][0],
                   z[PAIR + "_N"][0], z[PAIR + "_OK"][0])
    last = bar_at(last_ts, z[PAIR + "_O"][-1], z[PAIR + "_H"][-1],
                  z[PAIR + "_L"][-1], z[PAIR + "_C"][-1], z[PAIR + "_V"][-1],
                  z[PAIR + "_N"][-1], z[PAIR + "_OK"][-1])
    ok = z[PAIR + "_OK"].astype(bool)
    idx = np.where(ok)[0]
    first_real = bar_at(first_ts + int(idx[0]) * 60, z[PAIR + "_O"][idx[0]],
                        z[PAIR + "_H"][idx[0]], z[PAIR + "_L"][idx[0]],
                        z[PAIR + "_C"][idx[0]], z[PAIR + "_V"][idx[0]],
                        z[PAIR + "_N"][idx[0]], True)
    last_real = bar_at(first_ts + int(idx[-1]) * 60, z[PAIR + "_O"][idx[-1]],
                       z[PAIR + "_H"][idx[-1]], z[PAIR + "_L"][idx[-1]],
                       z[PAIR + "_C"][idx[-1]], z[PAIR + "_V"][idx[-1]],
                       z[PAIR + "_N"][idx[-1]], True)
    res.update(
        continuous="YES" if continuous else "NO",
        checks=checks,
        minutes=int(n_avax),
        expected_minutes=int(expected),
        coins=int(len(COINS)),
        keys=int(len(z.files)),
        join=dict(old_minutes=int(old_n), gap_skip_minutes=int(skip),
                  old_last_utc=iso(t0 + (old_n - 1) * 60),
                  first_gap_bar_utc=iso(t0 + old_n * 60),
                  step_seconds=60),
        first_bar=first,
        last_bar=last,
        first_real_bar=first_real,
        last_real_bar=last_real,
        real_bars=int(ok.sum()),
        filler_bars=int((~ok).sum()),
    )
    OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(f"CONTINUOUS AVAX SERIES: {res['continuous']}")
    print("checks: " + json.dumps(checks))
    print(f"minutes: {n_avax} (expected {expected}); keys: {len(z.files)}; coins: {len(COINS)}")
    print(f"join: old last {iso(t0 + (old_n - 1) * 60)} -> first gap bar {iso(t0 + old_n * 60)}")
    print("FIRST AVAX BAR: " + json.dumps(first))
    print("LAST AVAX BAR: " + json.dumps(last))
    print("LAST REAL AVAX BAR: " + json.dumps(last_real))
    return 0 if continuous else 1


if __name__ == "__main__":
    raise SystemExit(main())
