#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_goal2_build_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
echo "G2B_START $(date -u +%FT%TZ)"
run_row() {
  nm="$1"; cfg="$2"; slots="$3"; ticket="$4"; hold="$5"; guard="$6"; rising="$7"
  tier=25k
  mkdir -p "rows/$nm/metrics"
  echo "START $nm cfg=$cfg slots=$slots ticket=$ticket hold=$hold guard=$guard rising=$rising $(date -u +%FT%TZ)"
  K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 \
  K10_SLOTS_BY_TIDE="" K10_ALL_COINS=1 TWIN_ARM_B=0 TWIN_ARM_T=1 \
  TWIN_SLOTS_OVERRIDE="$slots" K10_LOSS_GUARD="$guard" K10_RISING_ONLY="$rising" \
  SCOUT_TIER_SETTINGS_FILE="$BASE\configs\${cfg}.json" \
    "$PY" runner_slots_depth.py --tier "$tier" --slots "$slots" --ticket "$ticket" \
      --depth 1 --depth-fill 1 --x 3.0 --target 2.0 --hold "$hold" \
      --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
      > "rows/$nm/run.log" 2>&1
  echo "END $nm rc=$? $(date -u +%FT%TZ)"
}
run_row g2_one_slot fb_25k_1x3000 1 3000 480 0 0
run_row g2_rising_only fb_25k_2x3000 2 3000 480 0 1
run_row g2_loss_guard fb_25k_2x3000 2 3000 480 1 0
run_row g2_hold240 fb_25k_2x3000 2 3000 240 0 0
echo "G2B_DONE $(date -u +%FT%TZ)"
