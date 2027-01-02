#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_ticket_ladder_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
echo "TK_START $(date -u +%FT%TZ)"
run_row() {
  nm="$1"; ticket="$2"; cfg="fb_25k_1x${ticket}"
  mkdir -p "rows/$nm/metrics"
  echo "START $nm ticket=$ticket $(date -u +%FT%TZ)"
  K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 \
  K10_SLOTS_BY_TIDE="" K10_ALL_COINS=1 TWIN_ARM_B=0 TWIN_ARM_T=1 TWIN_SLOTS_OVERRIDE=1 \
  K10_LOSS_GUARD=1 K10_RISING_ONLY=0 \
  SCOUT_TIER_SETTINGS_FILE="$BASE\configs\${cfg}.json" \
    "$PY" runner_slots_depth.py --tier 25k --slots 1 --ticket "$ticket" \
      --depth 1 --depth-fill 1 --x 3.0 --target 2.0 --hold 240 \
      --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
      > "rows/$nm/run.log" 2>&1
  echo "END $nm rc=$? $(date -u +%FT%TZ)"
}
run_row tk_6000 6000
run_row tk_9000 9000
run_row tk_12500 12500
run_row tk_25000 25000
echo "TK_DONE $(date -u +%FT%TZ)"
