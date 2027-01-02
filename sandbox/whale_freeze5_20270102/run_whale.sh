#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_whale_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
echo "WHALE_START $(date -u +%FT%TZ)"
run_row() {
  nm="$1"; rule="$2"; push_x="$3"; push_n="$4"; fixed="$5"; cx="$6"; ct="$7"; ch="$8"
  mkdir -p "rows/$nm/metrics"
  echo "START $nm rule=$rule push_x=$push_x push_n=$push_n fixed=$fixed x=$cx target=$ct hold=$ch $(date -u +%FT%TZ)"
  K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 K10_SLOTS_BY_TIDE="" TWIN_ARM_B=0 TWIN_ARM_T=0 TWIN_SLOTS_OVERRIDE=1 \
  K10_WHALE_EVENTS_DIR="C:\\scout_twin\\scout_sandbox\\fast_1k_ideas\\crash_bid_whale_freeze5_20270102" \
  SCOUT_TIER_SETTINGS_FILE="C:\\scout_twin\\scout_sandbox\\fast_1k_ideas\\crash_bid_whale_freeze5_20270102\\configs\\whale_10k.json" \
    "$PY" runner_whale.py --tier 10k --slots 1 --ticket 3000 \
      --depth 1 --depth-fill 1 --x "$cx" --target "$ct" --hold "$ch" \
      --entry-rule "$rule" --whale-push-x "$push_x" --whale-push-n "$push_n" \
      --whale-fixed-goal "$fixed" \
      --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
      > "rows/$nm/run.log" 2>&1
  rc=$?
  echo "END $nm rc=$rc $(date -u +%FT%TZ)"
}
run_row whale_10k_3_30_struct whale 3 30 0 3 2 480
run_row whale_10k_5_60_struct whale 5 60 0 5 2 480
run_row whale_10k_3_30_fixed2 whale 3 30 2 3 2 480
run_row cmp_10k_crashbid_x5_g4_h480 crash-bid 3 30 0 5 4 480
echo "WHALE_DONE $(date -u +%FT%TZ)"
