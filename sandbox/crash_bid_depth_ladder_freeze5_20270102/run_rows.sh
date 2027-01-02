#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_depth_ladder_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
echo "DL_START $(date -u +%FT%TZ)"
run_row() {
  nm="$1"; x="$2"; goal="$3"
  tier=25k; slots=2; ticket=3000; hold=480; allcoins=1; armt=1; cfg=fb_25k_2x3000
  mkdir -p "rows/$nm/metrics"
  echo "START $nm bid=$x goal=$goal $(date -u +%FT%TZ)"
  K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 K10_SLOTS_BY_TIDE="" K10_ALL_COINS="$allcoins" TWIN_ARM_B=0 TWIN_ARM_T="$armt" TWIN_SLOTS_OVERRIDE="$slots" \
  SCOUT_TIER_SETTINGS_FILE="$BASE\\configs\\${cfg}.json" \
    "$PY" runner_slots_depth.py --tier "$tier" --slots "$slots" --ticket "$ticket" \
      --depth 1 --depth-fill 1 --x "$x" --target "$goal" --hold "$hold" \
      --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
      > "rows/$nm/run.log" 2>&1
  echo "END $nm rc=$? $(date -u +%FT%TZ)"
}
run_row dl_54_x35_g4 3.5 4.0
run_row dl_54_x30_g4 3.0 4.0
run_row dl_54_x25_g4 2.5 4.0
run_row dl_54_x20_g4 2.0 4.0
run_row dl_54_x30_g2 3.0 2.0
echo "DL_DONE $(date -u +%FT%TZ)"
