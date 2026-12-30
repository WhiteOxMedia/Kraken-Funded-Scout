import hashlib
import zipfile
from pathlib import Path

ship = Path(r"C:\Users\birds\Workspace\scout_sandbox\twin_tape_ship")
base_zip = ship / "twin_tape_v6.zip"
out_zip = ship / "twin_tape_v7.zip"

VOID = {
    "paper_twin_2026_12_29.json",
    "paper_twin_2026_12_29.md",
}
UPDATED = {
    "paper_twin_2026_12_29.py",
    "paper_twin_2026_12_29_cache_meta.json",
    "paper_twin_2026_12_29_check.json",
    "paper_twin_2026_12_29_exit_compare.json",
    "paper_twin_2026_12_29_exit_compare.md",
    "build_ohlcv_cache_from_twin.py",
    "paper_twin_2026_12_29_proof_1k_p7.json",
    "paper_twin_2026_12_29_proof_1k_p7.md",
}
ADDED = [
    "build_ohlcv_cache_from_twin.py",
    "paper_twin_2026_12_29_proof_1k_p7.json",
    "paper_twin_2026_12_29_proof_1k_p7.md",
    "paper_twin_2026_12_29_proof_1k_A_p7.json",
    "paper_twin_2026_12_29_proof_1k_B_p7.json",
    "paper_twin_2026_12_29_proof_1k_C_p7.json",
    "paper_twin_2026_12_29_proof_1k_D_p7.json",
    "paper_twin_2026_12_29_proof_1k_E_p7.json",
    "paper_twin_2026_12_29_seedfix_p7.json",
]

with zipfile.ZipFile(base_zip) as zin:
    base_names = zin.namelist()
    base_set = set(base_names)
    for n in sorted(UPDATED):
        if not (ship / n).exists():
            raise SystemExit(f"missing updated file: {n}")
    for n in ADDED:
        if not (ship / n).exists():
            raise SystemExit(f"missing added file: {n}")
    added_new = [n for n in ADDED if n not in base_set]
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for n in base_names:
            if n in VOID:
                continue
            data = (ship / n).read_bytes() if n in UPDATED else zin.read(n)
            zout.writestr(n, data)
        for n in added_new:
            zout.writestr(n, (ship / n).read_bytes())

with zipfile.ZipFile(out_zip) as z:
    names = z.namelist()
    bad = sorted(set(names) & VOID)
    if bad:
        raise SystemExit(f"void files in v7: {bad}")
    dup = len(names) - len(set(names))
    if dup:
        raise SystemExit(f"duplicate names in v7: {dup}")

data = out_zip.read_bytes()
print("v6 base entries:", len(base_names))
print("v7 entries:", len(names))
print("added:", added_new)
print("updated:", sorted(UPDATED))
print("void present:", sorted(set(names) & VOID))
print("v7 size bytes:", len(data))
print("v7 sha256:", hashlib.sha256(data).hexdigest())
