"""LIVE TELEMETRY GUARD DRIVE — the git/test guard for auto_adjust telemetry.

Pins:
  1. the live telemetry path is ignored by git and not tracked;
  2. the guard backup is created and restores a truncated or missing live file;
  3. normal appends sync into the backup;
  4. a test-context emit to the live path is refused and leaves the file
     byte-identical;
  5. runtime_tripwire and RUNTIME_INVARIANTS know about the live path.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import runtime_tripwire as rt
import telemetry_adjust as ta
import telemetry_guard as tg

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}"
          + (f"  [{detail}]" if detail and not ok else ""))


def _write(path, rows):
    path.write_bytes(b"".join(
        (json.dumps({"row": i}) + "\n").encode("utf-8") for i in rows))


_sbx = Path(tempfile.mkdtemp(prefix="telemetry_guard_"))
try:
    live = _sbx / "telemetry.jsonl"
    backup = _sbx / "guard_backup.jsonl"
    _write(live, range(5))

    r = tg.ensure_live_telemetry(live, backup)
    check("1.1 guard initializes the backup from the live stream",
          r["action"] == "initialized" and r["rows"] == 5
          and backup.exists() and backup.read_bytes() == live.read_bytes(), r)

    with live.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"row": 5}) + "\n")
        fh.write(json.dumps({"row": 6}) + "\n")
    r = tg.ensure_live_telemetry(live, backup)
    check("1.2 an append syncs new complete lines into the backup",
          r["action"] == "synced" and r["rows"] == 7
          and backup.read_bytes() == live.read_bytes(), r)

    _write(live, range(2))          # simulate git restoring the old copy
    r = tg.ensure_live_telemetry(live, backup)
    check("1.3 a shorter replacement (git reset/rebase shape) is restored "
          "from the backup",
          r["action"] == "restored" and r["rows"] == 7
          and live.read_bytes() == backup.read_bytes(), r)

    live.unlink()
    r = tg.ensure_live_telemetry(live, backup)
    check("1.4 a deleted live stream is restored from the backup",
          r["action"] == "restored" and live.exists()
          and live.read_bytes() == backup.read_bytes(), r)

    _write(live, range(3))          # same length, different content
    r = tg.ensure_live_telemetry(live, backup)
    check("1.5 even a same-length replacement is detected and restored",
          r["action"] == "restored"
          and live.read_bytes() == backup.read_bytes(), r)
finally:
    shutil.rmtree(_sbx, ignore_errors=True)

# ── 2. test-context emit cannot write the live stream ───────────────
_live_path = tg.LIVE_TELEMETRY
_before = _live_path.read_bytes() if _live_path.exists() else None
_ev = ta.make_event("GUARD-TEST", 2.0, 1.92, -0.08, 14, 6,
                    [{"gate": "deep-veto", "B_g": 8, "P_g": 4, "r_g": 0.5}],
                    "sha256:" + "a" * 64)
_refused = False
try:
    ta.emit(_ev)
except RuntimeError as exc:
    _refused = "refusing to write the live telemetry" in str(exc)
_after = _live_path.read_bytes() if _live_path.exists() else None
check("2.1 a test-context emit to the live path raises and changes nothing",
      _refused and _before == _after, (_refused, _before == _after))

# ── 3. live guard backup exists and is prefix-compatible ────────────
if not _live_path.exists():
    print("SKIP 3.1: no live telemetry stream in this clean checkout (runtime state)")
else:
    _g = tg.ensure_live_telemetry()
    check("3.1 the live guard backup exists and the live stream starts with it",
          tg.GUARD_COPY.exists()
          and _live_path.read_bytes().startswith(tg.GUARD_COPY.read_bytes()), _g)

# ── 4. git-side pins: ignored and untracked ─────────────────────────
rel = "artifacts/auto_adjust/telemetry.jsonl"
_ignore = subprocess.run(
    ["git", "check-ignore", "-q", "--", str(_live_path)],
    cwd=str(BASE), capture_output=True, text=True)
_probe = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"],
                        cwd=str(BASE), capture_output=True, text=True)
if _probe.returncode == 0 and _probe.stdout.strip() == "true":
    _ls = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", rel],
        cwd=str(BASE), capture_output=True, text=True)
    check("4.1 the live telemetry path is ignored by git",
          _ignore.returncode == 0, _ignore.stderr or _ignore.stdout)
    check("4.2 the live telemetry path is not tracked in the git index",
          _ls.returncode != 0, _ls.stdout or _ls.stderr)
else:
    check("4.1 git worktree checks skipped (not a git checkout)", True)
    check("4.2 git worktree checks skipped (not a git checkout)", True)

check("4.3 .gitignore names the live telemetry path and guard backup dir",
      "artifacts/auto_adjust/telemetry.jsonl" in (BASE / ".gitignore").read_text(
          encoding="utf-8")
      and "backups/live_telemetry_guard/" in (BASE / ".gitignore").read_text(
          encoding="utf-8"))
check("4.4 runtime_tripwire watches the live telemetry path",
      rel in rt.RUNTIME_FILES)
check("4.5 RUNTIME_INVARIANTS documents the live telemetry path",
      rel in (BASE / "RUNTIME_INVARIANTS.md").read_text(encoding="utf-8"))

fails = [r for r in results if not r[1]]
rep = BASE / "artifacts" / "observability" / "_live_telemetry_guard_drive.txt"
rep.parent.mkdir(parents=True, exist_ok=True)
rep.write_text("\n".join(
    f"{'PASS' if ok else 'FAIL'}  {n}" + (f"  [{d}]" if d and not ok else "")
    for n, ok, d in results)
    + f"\n\nRESULT: {len(results) - len(fails)} passed, {len(fails)} failed\n",
    encoding="utf-8")
print(f"RESULT: {len(results) - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
