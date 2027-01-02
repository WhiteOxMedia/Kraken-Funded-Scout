#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_floor_control_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
echo "FC_START $(date -u +%FT%TZ)"
run_row() {
  nm="$1"; cfg="$2"; slots="$3"; ticket="$4"; guard="$5"; rising="$6"
  tier=25k; hold=480; allcoins=1; armt=1
  mkdir -p "rows/$nm/metrics"
  echo "START $nm cfg=$cfg slots=$slots ticket=$ticket guard=$guard rising=$rising $(date -u +%FT%TZ)"
  K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 \
  K10_SLOTS_BY_TIDE="" K10_ALL_COINS="$allcoins" TWIN_ARM_B=0 TWIN_ARM_T="$armt" \
  TWIN_SLOTS_OVERRIDE="$slots" K10_LOSS_GUARD="$guard" K10_RISING_ONLY="$rising" \
  SCOUT_TIER_SETTINGS_FILE="$BASE\\configs\\${cfg}.json" \
    "$PY" runner_slots_depth.py --tier "$tier" --slots "$slots" --ticket "$ticket" \
      --depth 1 --depth-fill 1 --x 3.5 --target 4.0 --hold "$hold" \
      --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
      > "rows/$nm/run.log" 2>&1
  echo "END $nm rc=$? $(date -u +%FT%TZ)"
}
run_row fc_ticket_2x1500 fb_25k_2x1500 2 1500 0 0
run_row fc_one_slot_3000 fb_25k_1x3000 1 3000 0 0
run_row fc_loss_guard fb_25k_2x3000 2 3000 1 0
run_row fc_rising_only fb_25k_2x3000 2 3000 0 1
echo "FC_DONE $(date -u +%FT%TZ)"
