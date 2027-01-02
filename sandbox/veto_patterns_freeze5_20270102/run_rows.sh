#!/usr/bin/env bash
set -u
BASE=/c/scout_twin/scout_sandbox/fast_1k_ideas/crash_bid_veto_patterns_freeze5_20270102
PY=/c/Python314/python.exe
export SCOUT_SANDBOX_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export SCOUT_LIVE_DIR='C:\scout_twin\tmp_pack\freeze_1_sb'
export TWIN_WORKERS=4
unset TWIN_NO_BOOT
cd "$BASE"
echo "ROWS_START $(date -u +%FT%TZ)"
common_env() {
  K10_ROOT='C:\scout_twin\tmp_pack\wt_twin_freeze_5' K10_ROTATE=0 K10_GOAL_USD=0 \
  K10_SLOTS_BY_TIDE="" TWIN_ARM_B=0 TWIN_ARM_T=0 TWIN_SLOTS_OVERRIDE=1 \
  SCOUT_TIER_SETTINGS_FILE="$BASE\\configs\\whale_10k.json" \
  K10_WHALE_EVENTS_DIR="$BASE" "$PY" runner_veto_pattern.py --tier 10k --slots 1 --ticket 3000 \
    --depth 1 --depth-fill 1 --x 5 --target 4 --hold 480 "$@"
}
run_veto() {
  nm="$1"; cx="$2"; veto="$3"
  mkdir -p "rows/$nm/metrics"
  echo "START $nm veto=$veto x=$cx $(date -u +%FT%TZ)"
  common_env --x "$cx" --veto-on "$veto" --target-mode asset \
    --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
    > "rows/$nm/run.log" 2>&1
  echo "END $nm rc=$? $(date -u +%FT%TZ)"
}
run_pattern() {
  nm="$1"; key="$2"; tmode="$3"
  mkdir -p "rows/$nm/metrics"
  echo "START $nm key=$key tmode=$tmode $(date -u +%FT%TZ)"
  common_env --entry-rule whale --whale-events-key "$key" --whale-fixed-goal 0 \
    --whale-stop-cap 2.0 --whale-block-guard-pct 0 --target-mode "$tmode" --veto-on 0 \
    --out-json "rows/$nm/crash_bid.json" --metrics-dir "rows/$nm/metrics" \
    > "rows/$nm/run.log" 2>&1
  echo "END $nm rc=$? $(date -u +%FT%TZ)"
}
run_veto veto_cb_5pct_bid_g4_h480 5 1
run_veto veto_cb_4pct_bid_g4_h480 4 1
run_pattern pat_10k_sweep sweep asset
run_pattern pat_10k_morning_star morning_star 2r
run_pattern pat_10k_engulfing engulfing swing_min15r
run_pattern pat_10k_volume_reversal volume 2r
echo "ROWS_DONE $(date -u +%FT%TZ)"
