#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_goal2_build_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
nm=g2_combined
mkdir -p "rows/$nm/metrics"
echo "START $nm one_slot + loss_guard + hold240 $(date -u +%FT%TZ)"
K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 \
K10_SLOTS_BY_TIDE="" K10_ALL_COINS=1 TWIN_ARM_B=0 TWIN_ARM_T=1 TWIN_SLOTS_OVERRIDE=1 \
K10_LOSS_GUARD=1 K10_RISING_ONLY=0 \
SCOUT_TIER_SETTINGS_FILE="$BASE\configs\fb_25k_1x3000.json" \
  "$PY" runner_slots_depth.py --tier 25k --slots 1 --ticket 3000 \
    --depth 1 --depth-fill 1 --x 3.0 --target 2.0 --hold 240 \
    --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
    > "rows/$nm/run.log" 2>&1
echo "END $nm rc=$? $(date -u +%FT%TZ)"
