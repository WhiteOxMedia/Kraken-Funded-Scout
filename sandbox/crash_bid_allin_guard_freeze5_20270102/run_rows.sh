#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_allin_guard_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
echo "AI_START $(date -u +%FT%TZ)"
run_row() {
  nm="$1"; hold="$2"; target="$3"; coinloss="$4"; stopbid="$5"
  mkdir -p "rows/$nm/metrics"
  echo "START $nm hold=$hold target=$target coinloss=$coinloss stopbid=$stopbid $(date -u +%FT%TZ)"
  K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 \
  K10_SLOTS_BY_TIDE="" K10_ALL_COINS=1 TWIN_ARM_B=0 TWIN_ARM_T=1 TWIN_SLOTS_OVERRIDE=1 \
  K10_LOSS_GUARD=1 K10_RISING_ONLY=0 K10_COIN_LOSS_SKIP="$coinloss" K10_STOP_BID_PCT="$stopbid" \
  SCOUT_TIER_SETTINGS_FILE="$BASE\configs\fb_25k_1x25000.json" \
    "$PY" runner_slots_depth.py --tier 25k --slots 1 --ticket 25000 \
      --depth 1 --depth-fill 1 --x 3.0 --target "$target" --hold "$hold" \
      --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
      > "rows/$nm/run.log" 2>&1
  echo "END $nm rc=$? $(date -u +%FT%TZ)"
}
run_row ai_coin_loss_skip 240 2.0 1 0
run_row ai_stop_bid_1pct 240 2.0 0 1.0
run_row ai_hold120 120 2.0 0 0
run_row ai_goal3 240 3.0 0 0
echo "AI_DONE $(date -u +%FT%TZ)"
