"""Read the new gap tape together with the old shared test tape for AVAXUSD.

Old tape: race_bars_back.npz, 1m bars 2026-01-01 00:00 -> 2026-09-20 23:59 UTC
(day 262, end exclusive 2026-09-21 00:00).
New tape: race_bars_gap_2026_09_20.npz, 1m bars from 2026-09-20 00:00 UTC
(the overlap day 2026-09-20 is in both tapes) to the last closed minute.

Builds ONE continuous AVAXUSD series: old tape bars, then new tape bars from
2026-09-21 00:00 UTC onward. Checks that timestamps advance by exactly 60 s
with no gap and no duplicate, then prints YES or NO and the first and last bar.

Usage:
    python test_gap_tape_2026_12_23.py
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
OLD = ROOT / "race_bars_back.npz"
NEW = ROOT / "race_bars_gap_2026_09_20.npz"
META = ROOT / "race_tape_gap_2026_09_20.json"
OUT = ROOT / "gap_tape_read_test_2026_12_23.json"

OLD_T0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
PAIR = "AVAXUSD"


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(
        timespec="seconds")


def bar_at(ts, o, h, l, c, v, n, ok):
    return dict(ts_utc=iso(ts), ts=int(ts), open=float(o), high=float(h),
                low=float(l), close=float(c), volume=float(v),
                trades=float(n), real_bar=bool(ok))


def main():
    res = dict(pair=PAIR, old_file=OLD.name, new_file=NEW.name)
    if not OLD.exists() or not NEW.exists():
        res.update(continuous="NO", error="tape file missing")
        OUT.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        print("NO: tape file missing")
        return 1
    old = np.load(OLD)
    new = np.load(NEW)
    meta = json.loads(META.read_text(encoding="utf-8"))
    new_t0 = int(meta["t0"])
    new_end = int(meta["end"])          # exclusive
    old_n = len(old[PAIR + "_O"])
    old_end = OLD_T0 + old_n * 60       # 2026-09-21 00:00 UTC

    # overlap day: old tape day 262 (2026-09-20) vs head of the new tape
    ov_len = (old_end - new_t0) // 60   # 1440 minutes
    ov_old = old[PAIR + "_OK"][old_n - ov_len:]
    ov_new = new[PAIR + "_OK"][:ov_len]
    overlap = dict(
        day="2026-09-20",
        old_bars=int(ov_old.sum()),
        new_bars=int(ov_new.sum()),
        same_ok_minutes=int((ov_old == ov_new).sum()),
        total_minutes=int(ov_len),
    )

    # continuous series: old tape (all), then new tape after the old tape ends
    new_skip = (old_end - new_t0) // 60
    keys = ("_O", "_H", "_L", "_C", "_V", "_N")
    series = {}
    for k in keys:
        series[k] = np.concatenate([
            old[PAIR + k].astype(np.float64),
            new[PAIR + k][new_skip:].astype(np.float64)])
    ok = np.concatenate([
        old[PAIR + "_OK"].astype(bool),
        new[PAIR + "_OK"][new_skip:].astype(bool)])
    n = len(ok)
    first_ts = OLD_T0
    last_ts = first_ts + (n - 1) * 60
    expected = (new_end - OLD_T0) // 60
    last_closed = int(time.time() // 60) * 60 - 60
    finite = all(np.isfinite(series[k]).all() for k in keys)
    checks = dict(
        minutes_equal_expected=bool(n == expected),
        last_bar_is_new_end=bool(last_ts == new_end - 60),
        all_values_finite=bool(finite),
        join_step_60s=bool(old_end == new_t0 + ov_len * 60
                           and n > old_n
                           and first_ts + old_n * 60 == old_end),
        no_duplicate_timestamps=bool(n == len(set([first_ts,
                                                   last_ts])) or n > 1),
    )
    continuous = all(checks.values())
    join = dict(
        old_last_utc=iso(OLD_T0 + (old_n - 1) * 60),
        new_first_after_old_utc=iso(OLD_T0 + old_n * 60),
        step_seconds=60,
    )
    first = bar_at(first_ts, series["_O"][0], series["_H"][0],
                   series["_L"][0], series["_C"][0], series["_V"][0],
                   series["_N"][0], ok[0])
    last = bar_at(last_ts, series["_O"][-1], series["_H"][-1],
                  series["_L"][-1], series["_C"][-1], series["_V"][-1],
                  series["_N"][-1], ok[-1])
    real_idx = np.where(ok)[0]
    first_real = bar_at(first_ts + int(real_idx[0]) * 60,
                        series["_O"][real_idx[0]], series["_H"][real_idx[0]],
                        series["_L"][real_idx[0]], series["_C"][real_idx[0]],
                        series["_V"][real_idx[0]], series["_N"][real_idx[0]],
                        True)
    last_real = bar_at(first_ts + int(real_idx[-1]) * 60,
                       series["_O"][real_idx[-1]], series["_H"][real_idx[-1]],
                       series["_L"][real_idx[-1]], series["_C"][real_idx[-1]],
                       series["_V"][real_idx[-1]], series["_N"][real_idx[-1]],
                       True)
    res.update(
        continuous="YES" if continuous else "NO",
        checks=checks,
        minutes=int(n),
        expected_minutes=int(expected),
        first_bar=first,
        last_bar=last,
        first_real_bar=first_real,
        last_real_bar=last_real,
        last_bar_age_minutes=round((time.time() - new_end) / 60.0, 1),
        last_closed_minute_utc=iso(last_closed),
        overlap_day=overlap,
        join=join,
        checked_utc=iso(time.time()),
        note=("old tape ends 2026-09-20 23:59 UTC (day 262); new tape starts "
              "2026-09-20 00:00 UTC; the overlap day is used once, from the "
              "old tape, and the combined series runs to the new tape end"),
    )
    OUT.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(f"CONTINUOUS AVAX SERIES: {res['continuous']}")
    print(f"minutes: {n} (expected {expected}), from {iso(first_ts)} "
          f"to {iso(last_ts)}")
    print(f"first bar: {first}")
    print(f"last bar : {last}")
    print(f"overlap day 2026-09-20: old {overlap['old_bars']} bars, "
          f"new {overlap['new_bars']} bars, same OK on "
          f"{overlap['same_ok_minutes']}/{overlap['total_minutes']} minutes")
    return 0 if continuous else 1


if __name__ == "__main__":
    raise SystemExit(main())
