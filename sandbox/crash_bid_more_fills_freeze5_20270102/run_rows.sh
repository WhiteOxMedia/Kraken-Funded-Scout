#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_more_fills_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
echo "MF_START $(date -u +%FT%TZ)"
run_row() {
  nm="$1"; allcoins="$2"; hold="$3"
  tier=25k; slots=2; ticket=3000; x=5.0; goal=4.0; armt=1; cfg=fb_25k_2x3000
  mkdir -p "rows/$nm/metrics"
  echo "START $nm allcoins=$allcoins hold=$hold $(date -u +%FT%TZ)"
  K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 K10_SLOTS_BY_TIDE="" K10_ALL_COINS="$allcoins" TWIN_ARM_B=0 TWIN_ARM_T="$armt" TWIN_SLOTS_OVERRIDE="$slots" \
  SCOUT_TIER_SETTINGS_FILE="$BASE\\configs\\${cfg}.json" \
    "$PY" runner_slots_depth.py --tier "$tier" --slots "$slots" --ticket "$ticket" \
      --depth 1 --depth-fill 1 --x "$x" --target "$goal" --hold "$hold" \
      --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
      > "rows/$nm/run.log" 2>&1
  echo "END $nm rc=$? $(date -u +%FT%TZ)"
}
run_row mf_13_h480 0 480
run_row mf_54_h480 1 480
run_row mf_13_h120 0 120
run_row mf_13_h60 0 60
echo "MF_PHASE1_DONE $(date -u +%FT%TZ)"
run_row mf_54_h60 1 60
echo "MF_DONE $(date -u +%FT%TZ)"
