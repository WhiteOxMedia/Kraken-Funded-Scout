"""Build one combined 1m test tape for the 13 contest coins.

Inputs (kept unchanged):
  * race_bars_back.npz          2026-01-01 00:00 -> 2026-09-20 23:59 UTC (day 262)
  * race_bars_gap_2026_09_20.npz 2026-09-20 00:00 -> 2026-12-23 01:29 UTC
The overlap day 2026-09-20 is in both tapes.  The combined tape uses the old
tape for all 263 days, then the gap tape from 2026-09-21 00:00 UTC onward.

Output (new file):
  * race_bars_combined_2026_01_01_now.npz
  * race_tape_combined_2026_01_01_now.json
  * COMBINED_TAPE_2026_12_23.md

Usage:
    python make_combined_tape_2026_12_23.py
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
OLD = ROOT / "race_bars_back.npz"
GAP = ROOT / "race_bars_gap_2026_09_20.npz"
GAP_META = ROOT / "race_tape_gap_2026_09_20.json"
OUT = ROOT / "race_bars_combined_2026_01_01_now.npz"
OUT_META = ROOT / "race_tape_combined_2026_01_01_now.json"
OUT_MD = ROOT / "COMBINED_TAPE_2026_12_23.md"

OLD_T0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
FIELDS = ("O", "H", "L", "C", "V", "N", "BV", "SV", "OK")


def iso(ts) -> str:
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def sha256_short(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def main() -> int:
    if not OLD.exists() or not GAP.exists() or not GAP_META.exists():
        raise SystemExit("input tape or gap meta missing")
    if OUT.name in (OLD.name, GAP.name) or OUT_META.name == GAP_META.name:
        raise SystemExit("refusing to overwrite an old tape or meta")
    old_stat = OLD.stat()
    gap_stat = GAP.stat()
    old_sha, gap_sha = sha256_short(OLD), sha256_short(GAP)

    gap_meta = json.loads(GAP_META.read_text(encoding="utf-8"))
    gap_t0 = int(gap_meta["t0"])
    gap_end = int(gap_meta["end"])  # exclusive

    old = np.load(OLD)
    gap = np.load(GAP)
    old_keys = list(old.keys())
    gap_keys = list(gap.keys())
    if set(old_keys) != set(gap_keys):
        raise SystemExit("old tape and gap tape keys differ")

    old_n = len(old["AVAXUSD_O"])
    old_end = OLD_T0 + old_n * 60  # 2026-09-21 00:00 UTC, exclusive
    if gap_t0 > old_end:
        raise SystemExit("gap tape starts after old tape ends")
    skip = (old_end - gap_t0) // 60
    if skip * 60 != old_end - gap_t0:
        raise SystemExit("join is not on a whole minute")
    gap_n = len(gap["AVAXUSD_O"])
    total_n = old_n + (gap_n - skip)
    end_exclusive = OLD_T0 + total_n * 60
    if end_exclusive != gap_end:
        raise SystemExit(f"combined end {iso(end_exclusive)} != gap end {iso(gap_end)}")

    # Verify the overlap day matches before joining.
    overlap = {}
    for coin in COINS:
        a = old[coin + "_C"][old_n - skip:].astype(np.float64)
        b = gap[coin + "_C"][:skip].astype(np.float64)
        ok_a = old[coin + "_OK"][old_n - skip:].astype(bool)
        ok_b = gap[coin + "_OK"][:skip].astype(bool)
        diff = np.abs(a - b)
        overlap[coin] = {
            "minutes": int(skip),
            "old_real_bars": int(ok_a.sum()),
            "gap_real_bars": int(ok_b.sum()),
            "same_ok_minutes": int((ok_a == ok_b).sum()),
            "max_abs_close_diff": float(diff.max()) if np.isfinite(diff).any() else None,
        }

    arrays = {}
    for key in gap_keys:
        dtype = old[key].dtype
        arrays[key] = np.concatenate(
            [old[key], gap[key][skip:]], axis=0).astype(dtype, copy=False)

    tmp = OUT.with_name(OUT.name + ".tmp.npz")
    try:
        np.savez(tmp, **arrays)
        os.replace(tmp, OUT)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass

    first_ts = OLD_T0
    last_ts = first_ts + (total_n - 1) * 60
    first_avax = {k.lower(): float(arrays["AVAXUSD_" + k][0]) for k in ("O", "H", "L", "C", "V", "N")}
    first_avax_ok = bool(arrays["AVAXUSD_OK"][0])
    last_avax = {k.lower(): float(arrays["AVAXUSD_" + k][-1]) for k in ("O", "H", "L", "C", "V", "N")}
    last_avax_ok = bool(arrays["AVAXUSD_OK"][-1])
    ok = arrays["AVAXUSD_OK"].astype(bool)
    real_idx = np.where(ok)[0]
    last_real_ts = first_ts + int(real_idx[-1]) * 60
    last_real_avax = {k.lower(): float(arrays["AVAXUSD_" + k][real_idx[-1]])
                      for k in ("O", "H", "L", "C", "V", "N")}

    all_finite = True
    for coin in COINS:
        for k in ("O", "H", "L", "C", "V", "N", "BV", "SV"):
            if not np.isfinite(arrays[coin + "_" + k]).all():
                all_finite = False
    meta = {
        "file": OUT.name,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "old test tape + new gap tape joined (overlap day 2026-09-20 skipped from gap)",
        "old_tape": {"file": OLD.name, "bytes": old_stat.st_size,
                     "mtime_ns": old_stat.st_mtime_ns, "sha256_16": old_sha},
        "gap_tape": {"file": GAP.name, "bytes": gap_stat.st_size,
                     "mtime_ns": gap_stat.st_mtime_ns, "sha256_16": gap_sha,
                     "skip_minutes": int(skip), "t0": gap_t0, "end": gap_end},
        "method": "1m bars; old tape for 2026-01-01..2026-09-20 23:59 UTC, then gap tape from 2026-09-21 00:00 UTC; old and gap files unchanged",
        "t0": OLD_T0,
        "t0_iso": iso(OLD_T0),
        "end": int(end_exclusive),
        "end_iso": iso(end_exclusive),
        "last_bar_utc": iso(last_ts),
        "minutes": int(total_n),
        "coins": COINS,
        "coin_count": len(COINS),
        "keys": int(len(arrays)),
        "dtypes": {k: str(arrays[k].dtype) for k in ("AVAXUSD_O", "AVAXUSD_V", "AVAXUSD_OK")},
        "checks": {
            "old_tape_minutes": int(old_n),
            "gap_tape_minutes": int(gap_n),
            "gap_overlap_minutes_skipped": int(skip),
            "join_old_last_utc": iso(old_end - 60),
            "join_first_gap_used_utc": iso(old_end),
            "step_seconds": 60,
            "all_values_finite": bool(all_finite),
            "old_tape_unchanged": bool(
                OLD.stat().st_size == old_stat.st_size
                and OLD.stat().st_mtime_ns == old_stat.st_mtime_ns
                and sha256_short(OLD) == old_sha),
            "gap_tape_unchanged": bool(
                GAP.stat().st_size == gap_stat.st_size
                and GAP.stat().st_mtime_ns == gap_stat.st_mtime_ns
                and sha256_short(GAP) == gap_sha),
        },
        "overlap_day_2026_09_20": overlap,
        "avax_first_bar": {"ts": int(first_ts), "ts_utc": iso(first_ts), **first_avax,
                           "real_bar": first_avax_ok},
        "avax_last_bar": {"ts": int(last_ts), "ts_utc": iso(last_ts), **last_avax,
                          "real_bar": last_avax_ok},
        "avax_last_real_bar": {"ts": int(last_real_ts), "ts_utc": iso(last_real_ts),
                               **last_real_avax, "real_bar": True},
    }
    meta["combined_bytes"] = OUT.stat().st_size
    meta["combined_sha256_16"] = sha256_short(OUT)
    OUT_META.write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")

    md = [
        "# Combined test tape (13 contest coins, 1m bars)",
        "",
        f"Built: {meta['created_at']}. New files only; old test tape and gap tape are not changed.",
        "",
        f"- File: `{OUT.name}` ({meta['combined_bytes']:,} bytes)",
        f"- Meta: `{OUT_META.name}`",
        f"- Time range: {meta['t0_iso']} -> {meta['last_bar_utc']} UTC "
        f"({meta['minutes']:,} minutes, end exclusive {meta['end_iso']})",
        f"- Coins: {len(COINS)} ({', '.join(COINS)})",
        f"- Join: old tape through {iso(old_end - 60)} UTC; gap tape from {iso(old_end)} UTC "
        f"({skip:,} overlap minutes on 2026-09-20 skipped from gap tape).",
        f"- Inputs kept unchanged: `{OLD.name}` sha256_16 `{old_sha}`, "
        f"`{GAP.name}` sha256_16 `{gap_sha}`.",
        "",
        "## AVAXUSD first and last bar",
        "",
        f"- First bar: {iso(first_ts)} UTC O/H/L/C {first_avax['o']:.6g}/{first_avax['h']:.6g}/"
        f"{first_avax['l']:.6g}/{first_avax['c']:.6g} V {first_avax['v']:.6g} N {first_avax['n']:.0f} "
        f"real_bar={first_avax_ok}",
        f"- Last bar: {iso(last_ts)} UTC O/H/L/C {last_avax['o']:.6g}/{last_avax['h']:.6g}/"
        f"{last_avax['l']:.6g}/{last_avax['c']:.6g} V {last_avax['v']:.6g} N {last_avax['n']:.0f} "
        f"real_bar={last_avax_ok}",
        f"- Last real bar: {iso(last_real_ts)} UTC O/H/L/C {last_real_avax['o']:.6g}/"
        f"{last_real_avax['h']:.6g}/{last_real_avax['l']:.6g}/{last_real_avax['c']:.6g} "
        f"V {last_real_avax['v']:.6g} N {last_real_avax['n']:.0f}",
        "",
    ]
    OUT_MD.write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({
        "out": OUT.name, "bytes": meta["combined_bytes"],
        "minutes": meta["minutes"], "end_iso": meta["end_iso"],
        "old_unchanged": meta["checks"]["old_tape_unchanged"],
        "gap_unchanged": meta["checks"]["gap_tape_unchanged"],
        "avax_first": meta["avax_first_bar"], "avax_last": meta["avax_last_bar"],
    }, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
