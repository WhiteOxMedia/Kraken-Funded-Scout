"""Write OK-corrected copies of the two tapes whose OK flag is wrong.

race_bars.npz and race_bars_holdout_2026_12_21.npz were built from a dense
cache whose flat-fill rows have volume 0, and both marked every row OK=True
(valid = ~isnan(close)). That contradicts the tape convention (OK True only
for a bar built from real prints). This writes NEW *_ok_fixed.npz files with
OK = (V > 0), leaving every original untouched. Paper only; no live state.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

SB = Path(r"C:\Users\birds\Workspace\scout_sandbox")
TARGETS = [
    (SB / "race_bars.npz", SB / "race_bars_ok_fixed.npz",
     SB / "race_tape_race_bars_ok_fixed.json"),
    (SB / "race_bars_holdout_2026_12_21.npz",
     SB / "race_bars_holdout_2026_12_21_ok_fixed.npz",
     SB / "race_tape_holdout_2026_12_21_ok_fixed.json"),
]


def fix_one(src: Path, dst: Path, meta_path: Path):
    z = np.load(src)
    out = {}
    fixed = 0
    total = 0
    for k in z.keys():
        arr = z[k]
        if k.endswith("_OK"):
            coin = k[:-3]
            ok = z[coin + "_V"].astype(float) > 0
            fixed += int((arr.astype(bool) != ok).sum())
            total += len(ok)
            out[k] = ok
        else:
            out[k] = arr
    tmp = dst.with_name(dst.stem + ".tmp.npz")
    np.savez(tmp, **out)
    tmp.replace(dst)
    meta = {"file": dst.name, "source_file": src.name,
            "method": "same grid/values; OK corrected to volume>0 (real prints only), flat-fill rows OK=False",
            "ok_fixed_rows": fixed, "ok_rows": total}
    mp = src.with_name("race_tape_" + src.stem.replace("race_bars", "") + ".json")
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {dst.name}: fixed {fixed}/{total} OK flags")


def main():
    for src, dst, meta in TARGETS:
        if src.is_file():
            fix_one(src, dst, meta)


if __name__ == "__main__":
    main()
