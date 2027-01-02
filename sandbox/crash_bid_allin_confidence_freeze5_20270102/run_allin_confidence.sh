#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_allin_confidence_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
mkdir -p rows/ai_conf_25000/metrics
echo "CONF_START $(date -u +%FT%TZ)"
K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 \
K10_SLOTS_BY_TIDE="" K10_ALL_COINS=1 TWIN_ARM_B=0 TWIN_ARM_T=1 TWIN_SLOTS_OVERRIDE=1 \
K10_LOSS_GUARD=1 K10_RISING_ONLY=0 K10_COIN_LOSS_SKIP=0 K10_STOP_BID_PCT=0 \
K10_RECORD_CONF=1 SCOUT_TIER_SETTINGS_FILE="$BASE\configs\fb_25k_1x25000.json" \
  "$PY" runner_slots_depth.py --tier 25k --slots 1 --ticket 25000 \
    --depth 1 --depth-fill 1 --x 3.0 --target 2.0 --hold 240 \
    --out-json rows/ai_conf_25000/crash_bid.json \
    --metrics-dir rows/ai_conf_25000/metrics \
    > rows/ai_conf_25000/run.log 2>&1
echo "CONF_DONE rc=$? $(date -u +%FT%TZ)"
