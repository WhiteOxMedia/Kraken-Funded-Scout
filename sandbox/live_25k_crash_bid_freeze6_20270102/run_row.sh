#!/usr/bin/env bash
# Rerun the live $25k crash-bid row from exact tag twin-freeze-6 (53a5cd4).
# Paper only. Uses the frozen tape/live folder freeze_1_sb.
set -u
BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$BASE/../.." && pwd)"
PY="${PY:-/c/Python314/python.exe}"
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS="${TWIN_WORKERS:-4}"
unset TWIN_NO_BOOT
cd "$BASE"
echo "LIVE25K_START $(date -u +%FT%TZ) repo=$REPO"
mkdir -p rows/live_25k/metrics
"$PY" run_live_25k_row.py \
  --out-json rows/live_25k/crash_bid.json \
  --metrics-dir rows/live_25k/metrics \
  > rows/live_25k/run.log 2>&1
rc=$?
echo "LIVE25K_END rc=$rc $(date -u +%FT%TZ)"
exit $rc
