#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_whale_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
echo "WHALE2_START $(date -u +%FT%TZ)"
run_row() {
  nm="$1"; rule="$2"; push_x="$3"; push_n="$4"; fixed="$5"; cx="$6"; ct="$7"; ch="$8"; ekey="$9"; scap="${10}"; bguard="${11}"
  mkdir -p "rows_v2/$nm/metrics"
  echo "START $nm rule=$rule key=$ekey fixed=$fixed scap=$scap bguard=$bguard $(date -u +%FT%TZ)"
  K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 K10_SLOTS_BY_TIDE="" TWIN_ARM_B=0 TWIN_ARM_T=0 TWIN_SLOTS_OVERRIDE=1 \
  K10_WHALE_EVENTS_DIR="C:\\scout_twin\\scout_sandbox\\fast_1k_ideas\\crash_bid_whale_freeze5_20270102" \
  SCOUT_TIER_SETTINGS_FILE="C:\\scout_twin\\scout_sandbox\\fast_1k_ideas\\crash_bid_whale_freeze5_20270102\\configs\\whale_10k.json" \
    "$PY" runner_whale.py --tier 10k --slots 1 --ticket 3000 \
      --depth 1 --depth-fill 1 --x "$cx" --target "$ct" --hold "$ch" \
      --entry-rule "$rule" --whale-push-x "$push_x" --whale-push-n "$push_n" \
      --whale-fixed-goal "$fixed" --whale-events-key "$ekey" \
      --whale-stop-cap "$scap" --whale-block-guard-pct "$bguard" \
      --out-json "rows_v2/$nm/crash_bid.json" --metrics-dir "rows_v2/$nm/metrics" \
      > "rows_v2/$nm/run.log" 2>&1
  rc=$?
  echo "END $nm rc=$rc $(date -u +%FT%TZ)"
}
run_row whale_10k_5_60_guard_cap2 whale-guard 5 60 0 5 2 480 guard5_60 2.0 2.0
run_row whale_10k_5_60_guard_cap15 whale-guard 5 60 0 5 2 480 guard5_60 1.5 2.0
run_row whale_10k_5_60_support whale-support 5 60 0 5 2 480 support5_60 1.5 0.0
run_row whale_10k_gap_2r gap 5 60 0 5 2 480 gap 0.0 0.0
run_row whale_10k_gap_fixed2 gap 5 60 2 5 2 480 gap 0.0 0.0
echo "WHALE2_DONE $(date -u +%FT%TZ)"
