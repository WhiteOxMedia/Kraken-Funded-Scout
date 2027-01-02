#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_black_diamond_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
echo "BD_START $(date -u +%FT%TZ)"
run_row() {
  nm="$1"; tier="$2"; slots="$3"; ticket="$4"; x="$5"; goal="$6"; hold="$7"; armt="$8"; cfg="$9"
  mkdir -p "rows/$nm/metrics"
  echo "START $nm tier=$tier slots=$slots ticket=$ticket x=$x goal=$goal hold=$hold armt=$armt $(date -u +%FT%TZ)"
  K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 K10_SLOTS_BY_TIDE="" TWIN_ARM_B=0 TWIN_ARM_T="$armt" TWIN_SLOTS_OVERRIDE="$slots" \
  SCOUT_TIER_SETTINGS_FILE="$BASE\\configs\\${cfg}.json" \
    "$PY" runner_slots_depth.py --tier "$tier" --slots "$slots" --ticket "$ticket" \
      --depth 1 --depth-fill 1 --x "$x" --target "$goal" --hold "$hold" \
      --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
      > "rows/$nm/run.log" 2>&1
  echo "END $nm rc=$? $(date -u +%FT%TZ)"
}
run_row bd_10k_g8 10k 1 3000 5.0 8.0 480 0 fb_10k_1x3000
run_row bd_10k_g12 10k 1 3000 5.0 12.0 480 0 fb_10k_1x3000
run_row bd_10k_g20 10k 1 3000 5.0 20.0 480 0 fb_10k_1x3000
run_row bd_25k_tide_g8 25k 2 3000 5.0 8.0 480 1 fb_25k_2x3000
run_row bd_25k_tide_g12 25k 2 3000 5.0 12.0 480 1 fb_25k_2x3000
run_row bd_25k_tide_g20 25k 2 3000 5.0 20.0 480 1 fb_25k_2x3000
run_row bd_25k_tide_g12_x4 25k 2 3000 4.0 12.0 480 1 fb_25k_2x3000
echo "BD_DONE $(date -u +%FT%TZ)"
