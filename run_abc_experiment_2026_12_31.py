"""Run the A/B/C/ABC twin experiment arms on the repaired twin (3864b14).

Prerequisite: precompute_abc_market_coin_liquidity_2026_12_31.py has written
coin_models_fit.json and liquidity_calibration.json next to this script.
The experimental twin is a copy of paper_twin_2026_12_29.py with TWIN_ARM,
TWIN_COIN_MODELS_FILE, TWIN_LIQ_MODE and TWIN_LIQ_FILE switches added.
Run from the repo root with SCOUT_SANDBOX_DIR / SCOUT_LIVE_DIR pointing at the
shared sandbox and PYTHONPATH including stop_fill_models.py and
entry_exit_guards.py (or run from this folder).
"""
from __future__ import annotations
import concurrent.futures, os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TWIN = HERE / "paper_twin_abc_market_coin_liquidity_2026_12_31.py"
COIN_JSON = HERE / "coin_models_fit.json"
LIQ_JSON = HERE / "liquidity_calibration.json"
OUT_DIR = Path(os.environ.get("ABC_OUT_DIR", str(HERE / "abc_results")))
ARMS = ("A", "B", "C", "ABC")

def run_arm(arm: str) -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({
        "TWIN_ARM": arm,
        "TWIN_MAX_MULT": "8",
        "TWIN_WORKERS": os.environ.get("TWIN_WORKERS", "8"),
        "TWIN_COIN_MODELS_FILE": str(COIN_JSON),
        "TWIN_LIQ_MODE": "flat2000",
        "TWIN_LIQ_FILE": str(LIQ_JSON),
    })
    out = OUT_DIR / f"full_{arm}.json"
    log = OUT_DIR / f"full_{arm}.log"
    cmd = [sys.executable, "-X", "utf8", str(TWIN), "--run", "--one-tier", "1k",
           "--paths", "7,8,9,10,11,12,13", "--proven-picks-only",
           "--no-racer-entries", "--exit-mode", "A", "--max-mult", "8",
           "--out-json", str(out)]
    with open(log, "w", encoding="utf-8") as fh:
        return subprocess.call(cmd, env=env, stdout=fh, stderr=subprocess.STDOUT)

def main() -> None:
    workers = int(os.environ.get("ABC_ARMS_PARALLEL", "1"))
    if workers <= 1:
        for arm in ARMS:
            print("running", arm, flush=True)
            print("exit", arm, run_arm(arm), flush=True)
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(run_arm, a): a for a in ARMS}
        for fut in concurrent.futures.as_completed(futs):
            print("exit", futs[fut], fut.result(), flush=True)

if __name__ == "__main__":
    main()
