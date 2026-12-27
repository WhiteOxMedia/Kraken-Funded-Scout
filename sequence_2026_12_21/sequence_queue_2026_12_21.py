"""Shared queue for the six remaining Phase 1 sequence tests.

Paper only. No live change.
Reads the real open list from PHASE_1_SCOUT_PERSONALITY.md and assigns the
build/run work to Rocky and Rambo. Rainforest only reviews and merges.
Writes sequence_queue_2026_12_21.json and .md next to this file.

The queue lives on branch sandbox-results of
WhiteOxMedia/Kraken-Funded-Scout in folder sequence_2026_12_21/.

A worker on any computer claims all open tests assigned to it with:
    python -X utf8 sequence_queue_2026_12_21.py --claim Rocky --where Rocky
    python -X utf8 sequence_queue_2026_12_21.py --claim Rambo --where Rambo
The script resolves its own folder, so the claim command works from any
working folder.  --where records the machine name in the claim file; if it is
omitted, the host name is used.  Claim files land in sequence_claims/<TEST>.json.
Results land in sweep_out/.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sequence_queue_2026_12_21.json"
OUT_MD = HERE / "sequence_queue_2026_12_21.md"
CLAIM_DIR = HERE / "sequence_claims"
RESULT_DIR = "sweep_out"
REPO_BRANCH = "sandbox-results"
REPO_URL = "https://github.com/WhiteOxMedia/Kraken-Funded-Scout.git"
WORK_FOLDER = "sequence_2026_12_21"
COMMANDS = {
    "Rocky": ("python -X utf8 sequence_queue_2026_12_21.py --claim Rocky "
              "--where Rocky"),
    "Rambo": ("python -X utf8 sequence_queue_2026_12_21.py --claim Rambo "
              "--where Rambo"),
}
RUN_COMMAND = "python -X utf8 sequence_queue_2026_12_21.py --run <TEST>"
TAPE_NAME = "race_bars_back.npz"
TAPE_META = "race_tape_back.json"
TAPE_WINDOW = ("2026-01-01..2026-08-12", 224)
TAPE_COINS = "ADAUSD, AVAXUSD, BTCUSD, ETHUSD, HYPEUSD, NEARUSD, SOLUSD, " \
             "SUIUSD, TAOUSD, TRXUSD, UNIUSD, XRPUSD, ZECUSD"

TESTS = [
    {
        "id": "S1",
        "variation": "Gate before pick vs pick before gate",
        "question": "Same entries? Less work?",
        "assigned_to": "Rocky",
        "depends_on": [],
    },
    {
        "id": "S2",
        "variation": "Coin memory before pick vs after pick",
        "question": "Avoid bad coins or cut winners?",
        "assigned_to": "Rocky",
        "depends_on": [],
    },
    {
        "id": "S5",
        "variation": "Floor and fee reserve check before pick vs after pick",
        "question": "Fewer broken floors, fewer fee-negative trades?",
        "assigned_to": "Rambo",
        "depends_on": [],
    },
    {
        "id": "S6",
        "variation": "Overwatch tune cadence: each trade, daily, weekly",
        "question": "Better forward numbers without overfit?",
        "assigned_to": "Rambo",
        "depends_on": [],
    },
    {
        "id": "S7",
        "variation": "Push chain order: generate, validate, deliver, ledger write, console",
        "question": "No orphan push, no ledger gap?",
        "assigned_to": "Rambo",
        "depends_on": [],
    },
    {
        "id": "S8",
        "variation": "Shuffled control for the best sequence",
        "question": "Is the gain real or luck?",
        "assigned_to": "Rocky",
        "depends_on": ["best of S1,S2,S5,S6,S7"],
    },
]


def _read_claim(test_id: str) -> dict | None:
    p = CLAIM_DIR / f"{test_id}.json"
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else None
    except Exception:
        return None


def claim_worker(worker: str, where: str | None = None) -> int:
    """Atomically write one claim file per open test assigned to worker."""
    wanted = [t for t in TESTS if t["assigned_to"] == worker]
    if not wanted:
        print(f"no queue tests assigned to {worker}")
        return 1
    CLAIM_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    host = socket.gethostname()
    claimed_where = (str(where).strip() if where else host)
    made = []
    for t in wanted:
        p = CLAIM_DIR / f"{t['id']}.json"
        claim = {
            "queue": "phase1_sequence_work_queue_2026_12_21",
            "test": t["id"],
            "variation": t["variation"],
            "question": t["question"],
            "assigned_to": worker,
            "worker_id": worker,
            "claimed_where": claimed_where,
            "claimed_host": host,
            "status": "claimed",
            "claimed_at": now,
            "paper_only": True,
            "live_change": False,
            "sent": False,
            "phone_push": False,
            "command": COMMANDS[worker],
            "result_path": f"{RESULT_DIR}/sequence_{t['id']}_back_result.json",
            "report_path": f"{t['id']}_REPORT.md",
        }
        try:
            fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            print(f"{worker} {t['id']}: already claimed ({p.name})")
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(claim, indent=1, ensure_ascii=False) + "\n")
        made.append(t["id"])
        print(f"{worker} {t['id']}: claimed -> {p} "
              f"(where={claimed_where})")
    print(f"{worker} claimed {len(made)} of {len(wanted)} assigned tests; "
          f"claim dir {CLAIM_DIR}")
    return 0 if made else 1


def build_queue() -> dict:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    entries = []
    for i, t in enumerate(TESTS, 1):
        claim = _read_claim(t["id"])
        claim_status = (str(claim.get("status") or "claimed")
                        if claim else "open")
        released = bool(claim and (claim.get("released")
                                   or claim_status == "done"))
        entries.append({
            "queue_rank": i,
            "test": t["id"],
            "variation": t["variation"],
            "question": t["question"],
            "assigned_to": t["assigned_to"],
            "depends_on": t["depends_on"],
            "status": claim_status,
            "released": released,
            "claimed_by": (None if released or not claim else
                           (claim.get("worker_id")
                            or claim.get("assigned_to"))),
            "claimed_where": (None if released or not claim else
                              claim.get("claimed_where")),
            "claimed_host": (None if released or not claim else
                             claim.get("claimed_host")),
            "claimed_at": (None if released or not claim else
                           claim.get("claimed_at")),
            "paper_only": True,
            "live_change": False,
            "sent": False,
            "phone_push": False,
            "tape": (f"{TAPE_NAME} strict unseen "
                     f"{TAPE_WINDOW[0]} ({TAPE_WINDOW[1]} days), "
                     "13 coins; never read holdout days 92-122"),
            "tape_file": TAPE_NAME,
            "tape_meta": TAPE_META,
            "tape_days": TAPE_WINDOW[1],
            "rule_basis": "one fixed rule per test; only the order or timing changes; fee-first 0.08% round trip (0.12% stress); rule 71 stays locked",
            "deliverable": (
                f"sequence runner support for {t['id']}, result JSON in sweep_out/, "
                f"short report in {t['id']}_REPORT.md, and a row in the shared "
                "sequence table. No live edits."
            ),
            "claim_file": f"sequence_claims/{t['id']}.json",
            "result_path": f"{RESULT_DIR}/sequence_{t['id']}_back_result.json",
            "report_path": f"{t['id']}_REPORT.md",
            "worker_command": COMMANDS[t["assigned_to"]],
            "run_command": RUN_COMMAND.replace("<TEST>", t["id"]),
        })

    status_counts = {}
    for e in entries:
        status_counts[e["status"]] = status_counts.get(e["status"], 0) + 1
    doc = {
        "kind": "phase1_sequence_work_queue_2026_12_21",
        "as_of": now,
        "paper_only": True,
        "live_config_changed": False,
        "sent": False,
        "phone_push": False,
        "source": "PHASE_1_SCOUT_PERSONALITY.md open sequence tests; scout_dreams blockers",
        "policy": "Rainforest coordinates and reviews; Rocky and Rambo own all six test builds and runs.",
        "count": len(entries),
        "status_counts": status_counts,
        "owners": {
            "Rocky": [e["test"] for e in entries if e["assigned_to"] == "Rocky"],
            "Rambo": [e["test"] for e in entries if e["assigned_to"] == "Rambo"],
            "Rainforest": [],
        },
        "worker_commands": {w: COMMANDS[w] for w in ("Rocky", "Rambo")},
        "run_command": RUN_COMMAND,
        "repo": {
            "remote": REPO_URL,
            "branch": REPO_BRANCH,
            "work_folder": WORK_FOLDER,
        },
        "result_dir": RESULT_DIR,
        "claim_dir": "sequence_claims",
        "rainforest_role": "review and merge only",
        "entries": entries,
    }
    return doc


def write_queue() -> dict:
    doc = build_queue()
    now = doc["as_of"]
    entries = doc["entries"]
    OUT_JSON.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")

    done_n = sum(1 for e in entries if e["status"] == "done")
    open_n = sum(1 for e in entries if e["status"] == "open")
    head_n = done_n if done_n else open_n
    head_word = "done" if done_n else "open"
    lines = [
        f"# Phase 1 sequence work queue — {head_n} {head_word} tests",
        "",
        f"As of {now}. Paper only. No live change. "
        "sent:false, phone_push:false, paper_only:true.",
        "",
        "Rainforest coordinates and reviews. Rocky and Rambo own all six test "
        "builds and runs. Rainforest takes no new simulation share.",
        "",
        "## Run on a fresh computer",
        "",
        f"Everything a worker needs is on branch `{REPO_BRANCH}` of "
        f"`WhiteOxMedia/Kraken-Funded-Scout` in folder `{WORK_FOLDER}/`.",
        "",
        "1. Pull the branch to a work folder on your computer:",
        "",
        "   ```",
        f"   git clone --branch {REPO_BRANCH} {REPO_URL} scout_queue",
        f"   cd scout_queue/{WORK_FOLDER}",
        "   ```",
        "",
        "   If you already have the clone, pull the branch from the work folder:",
        "",
        "   ```",
        f"   git pull origin {REPO_BRANCH}",
        "   ```",
        "",
        "2. Install the two packages once if they are missing:",
        "",
        "   ```",
        "   python -m pip install numpy pandas",
        "   ```",
        "",
        "3. Claim your tests (run from the work folder above, or from any folder "
        "with the full path to this script). The script finds its own folder, "
        "so the claim file lands in `sequence_claims/<TEST>.json` next to it. "
        "`--where` records the machine name in the claim file; if omitted, the "
        "host name is recorded.",
        "",
        f"   - **Rocky:** `{COMMANDS['Rocky']}`",
        f"   - **Rambo:** `{COMMANDS['Rambo']}`",
        "",
        "4. Run each claimed test. The runner support is already included. "
        "The command writes `sweep_out/sequence_<TEST>_back_result.json` and "
        "`<TEST>_REPORT.md`:",
        "",
        "   ```",
        f"   {RUN_COMMAND}",
        "   ```",
        "",
        "   Replace `<TEST>` with your test id (S1, S2, S8 for Rocky; S5, S6, "
        "S7 for Rambo). Do not edit the runner.",
        "",
        "5. Read `sweep_out/sequence_<TEST>_back_result.json` and "
        "`<TEST>_REPORT.md`. Check the fee-first bar, the tune half, the test "
        "half, and whether the variant beat its 20-run shuffle.",
        "",
        "6. Commit and push your claim, result, and report:",
        "",
        "   ```",
        "   git add sequence_claims sweep_out *_REPORT.md",
        '   git commit -m "Sequence <TEST>: claim, result, report"',
        f"   git push origin {REPO_BRANCH}",
        "   ```",
        "",
        "## Worker commands and result files",
        "",
        "| Worker | Exact claim command | Tests | Result files |",
        "|---|---|---|---|",
    ]
    for w in ("Rocky", "Rambo"):
        mine = [e for e in entries if e["assigned_to"] == w]
        lines.append(
            f"| **{w}** | `{COMMANDS[w]}` | "
            + ", ".join(e["test"] for e in mine) + " | "
            + ", ".join(f"`{e['result_path']}`" for e in mine)
            + " |")
    lines += [
        "",
        "Reports: " + ", ".join(f"`{e['report_path']}`" for e in entries) + ".",
        "",
        "## Tape input each task reads",
        "",
        f"All six tasks read the same strict unseen back tape: `{TAPE_NAME}` "
        f"(224 days, {TAPE_WINDOW[0]}, 13 coins: {TAPE_COINS}), with meta "
        f"`{TAPE_META}` and fixed rule `racer_config.json` active_setting. "
        "The tape file is a compressed npz in this folder (76.55 MB, same "
        "data as the 162.5 MB uncompressed tape). Never read holdout days "
        "92-122.",
        "",
        "| Test | Worker | Tape file | Meta | Window | Days |",
        "|---|---|---|---|---|---:|",
    ]
    for e in entries:
        lines.append(
            f"| {e['test']} | {e['assigned_to']} | `{TAPE_NAME}` | "
            f"`{TAPE_META}` | {TAPE_WINDOW[0]} | {TAPE_WINDOW[1]} |")
    lines += [
        "",
        "## Shared queue",
        "",
        "| # | Test | Variation | Question | Owner | Status | Claimed by | Claimed where | Depends on | Result file |",
        "|---:|---|---|---|---|---|---|---|---|---|",
    ]
    for e in entries:
        dep = ", ".join(e["depends_on"]) if e["depends_on"] else "-"
        lines.append(
            f"| {e['queue_rank']} | {e['test']} | {e['variation']} | "
            f"{e['question']} | {e['assigned_to']} | {e['status']} | "
            f"{e.get('claimed_by') or '-'} | {e.get('claimed_where') or '-'} | "
            f"{dep} | `{e['result_path']}` |")
    lines += [
        "",
        "## Shared test bar",
        "",
        f"- Tape: `{TAPE_NAME}` strict unseen {TAPE_WINDOW[0]} "
        f"({TAPE_WINDOW[1]} days). Never read holdout days 92-122.",
        "- One fixed rule per test; only the order or timing changes.",
        "- Fee-first law: 0.08% round trip on the Scout Funded path, 0.12% "
        "stress. All four tiers checked; 100k must trade and be positive.",
        "- A change is promoted only after the fee-first bar, shuffled control "
        "(S8), and live forward proof. Rule 71 stays locked.",
        "- Paper only. No live config, live books, phone, Scout Pro, Kraken bot "
        "or live console change.",
        "",
        "## Ownership",
        "",
        "- **Rocky:** S1, S2, S8",
        "- **Rambo:** S5, S6, S7",
        "- **Rainforest:** review and merge only",
        "",
        "## Files in this folder",
        "",
        "- `sequence_queue_2026_12_21.py` (queue and claim tool)",
        "- `sequence_queue_2026_12_21.json`",
        "- `sequence_queue_2026_12_21.md` (this file)",
        "- `race_sequence_tests.py` (sequence runner)",
        "- `race_grid.py`, `race_grid_core.py`, `racer_learn.py` (runner helpers)",
        "- `racer_config.json` (fixed rule active_setting)",
        "- `race_bars_back.npz` (back tape), `race_tape_back.json` (tape meta)",
        "- `spread_table.json`, `racer_coin_timing.json` (runner inputs)",
        "- `sweep_specs/sequence_<TEST>_back.json` (one spec per test)",
        "- `test_sequence_runner.py` (runner checks)",
        "- `sequence_claims/<TEST>.json` (claim file per test)",
        "- `sweep_out/sequence_<TEST>_back_result.json` (result per test)",
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    return doc


def run_test(test: str, workers: int = 8, slice_days: int | None = None) -> int:
    """Run one sequence test with the bundled runner and write result/report."""
    ids = [t["id"] for t in TESTS]
    if test not in ids:
        print(f"unknown test: {test}")
        return 1
    cmd = [
        sys.executable, "-X", "utf8", str(HERE / "race_sequence_tests.py"),
        "--spec", f"sweep_specs/sequence_{test}_back.json",
        "--result", f"sweep_out/sequence_{test}_back_result.json",
        "--report", f"{test}_REPORT.md",
        "--workers", str(max(1, int(workers))),
    ]
    if slice_days is not None:
        cmd += ["--slice-days", str(int(slice_days))]
    print("run:", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=str(HERE), check=False).returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--claim", choices=("Rocky", "Rambo"), default=None)
    ap.add_argument("--where", default=None,
                    help="machine name recorded in the claim file "
                         "(default: host name)")
    ap.add_argument("--run", choices=tuple(t["id"] for t in TESTS),
                    default=None,
                    help="run one test and write its result and report")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--slice-days", type=int, default=None,
                    help="short tape slice proof only; not a result")
    args = ap.parse_args()
    if args.claim:
        rc = claim_worker(args.claim, args.where)
        write_queue()
        return rc
    if args.run:
        return run_test(args.run, args.workers, args.slice_days)
    doc = write_queue()
    print(f"wrote sequence queue {len(doc['entries'])} tests -> "
          f"{OUT_JSON.name}, {OUT_MD.name} in {HERE}")
    print("status_counts", doc["status_counts"])
    print("owners", doc["owners"])
    print("rainforest_role", doc["rainforest_role"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
