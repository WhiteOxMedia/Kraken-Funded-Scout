#!/usr/bin/env bash
# Run the live $25k speed ladder from exact tag twin-freeze-6 (53a5cd4).
# Paper only. Uses the frozen tape/live folder freeze_1_sb.
set -u
BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PY:-/c/Python314/python.exe}"
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS="${TWIN_WORKERS:-4}"
unset TWIN_NO_BOOT
cd "$BASE"
echo "LADDER_START $(date -u +%FT%TZ)"

run_row() {
  local ticket="$1" goal="$2" hold="$3"
  local nm="t${ticket}_g${goal}_h${hold}"
  mkdir -p "rows/$nm/metrics"
  echo "START $nm $(date -u +%FT%TZ)"
  "$PY" run_speed_row.py \
    --settings-file "configs/${nm}.json" \
    --out-json "rows/$nm/crash_bid.json" \
    --metrics-dir "rows/$nm/metrics" \
    > "rows/$nm/run.log" 2>&1
  local rc=$?
  echo "END $nm rc=$rc $(date -u +%FT%TZ)"
  return $rc
}

if [ "${1:-}" = "base" ]; then
  for ticket in 6000 7500 10000 12500; do
    for goal in 2 3 4; do
      run_row "$ticket" "$goal" 240
    done
  done
elif [ "${1:-}" = "hold480" ]; then
  shift
  for spec in "$@"; do
    IFS=: read -r ticket goal <<< "$spec"
    ticket="${ticket#t}"; ticket="${ticket#T}"
    goal="${goal#g}"; goal="${goal#G}"
    run_row "$ticket" "$goal" 480
  done
elif [ "${1:-}" = "one" ]; then
  run_row "$2" "$3" "$4"
else
  echo "usage: run_rows.sh base | hold480 t6000:g2 ... | one TICKET GOAL HOLD"
  exit 2
fi
echo "LADDER_DONE $(date -u +%FT%TZ)"
