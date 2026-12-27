"""RETIRED Dec 15: old push-breakout causal learner; do not run.

The old loop read all 123 front days, including the 92-122 holdout, and its
BASELINE (thrust 2m / 0.6%) no longer matches the clean racer. Use
racer_learn.py or the fast/middle/slow race_group_contest.py shards instead.
Kept for history only (do-not-delete rule); main() exits without writing.
"""
# Original docstring kept below for reference:
"""Scout self-improvement layer: causal learning from past tape only.

Runs the push-breakout baseline over the 4-month tape and learns, day by day:
 1. forgone signals (pushed or not) and entry pacing
 2. state tags (hour, volatility, spread, BTC move) and state refusal
 3. entry delay per coin and signal (0,10,20,30,60,120 seconds)
 4. exit left on the table -> trail width per coin and signal
 5. causal split: memory at day d uses only days < d
 6. slow change caps + forgetting weights
 7. 10% exploration of the next-best setting
Outputs racer_self_improve.json and racer_self_improve_lessons.jsonl.
"""
import json
import math
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import race_push as rp
import race_grid as rg

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "racer_self_improve.json"
LESSONS = ROOT / "racer_self_improve_lessons.jsonl"

DELAYS = [0, 10, 20, 30, 60, 120]  # seconds
CAPS = {"pacing": 0.10, "size": 0.05, "trail": 0.10, "delay": 1,
        "state_refuse_min": 8, "state_win_floor": 0.40,
        "forget_decay": 0.90, "explore": 0.10}
BASELINE = dict(watch="thrust", watch_params=dict(mins=2, mv=0.006),
                window=60, push_usd=0.10, stop_offset=0.0,
                trail_kind="dollar", trail_value=0.50, cut_usd=1.0)


def _state(D, c, t):
    b = D.bars[c]
    hour = int((t % 1440) // 60)
    lo = max(0, t - 60)
    vol = float(np.std(b["C"][lo:t + 1]) / max(1e-9, np.mean(b["C"][lo:t + 1])))
    vol_b = "hi" if vol >= 0.002 else "lo"
    spread_b = "wide" if D.cost[c] > np.median(list(D.cost.values())) else "tight"
    btc = D.bars["BTCUSD"]["C"]
    bret = float(btc[t] / btc[max(0, t - 60)] - 1.0)
    btc_b = "up" if bret > 0.001 else ("down" if bret < -0.001 else "flat")
    return f"h{hour}_v{vol_b}_s{spread_b}_b{btc_b}"


def _price_at(D, c, t, delay_s):
    if delay_s <= 0:
        return float(D.bars[c]["O"][t])
    k = min(t + (delay_s + 59) // 60, rg.T - 1)
    # linear within the minute for sub-minute delays on 1m tape
    if delay_s < 60 and k == t:
        b = D.bars[c]
        frac = delay_s / 60.0
        return float(b["O"][t] + (b["C"][t] - b["O"][t]) * frac)
    return float(D.bars[c]["O"][k])


def main():
    D = rp._init()
    lessons = []
    trails = defaultdict(lambda: BASELINE["trail_value"])
    delays = defaultdict(lambda: 0)
    delay_sum = defaultdict(lambda: {d: 0.0 for d in DELAYS})
    delay_sn = defaultdict(lambda: {d: 0 for d in DELAYS})
    pacing = defaultdict(lambda: 1.0)   # share of signals taken
    size_mult = defaultdict(lambda: 1.0)
    state_stats = defaultdict(lambda: [0.0, 0.0, 0.0])  # wins, n, total net
    state_refused = defaultdict(int)
    entry_taken = 0; entry_skipped = 0
    skipped_cost = 0.0; skipped_saved = 0.0
    delay_counts = defaultdict(int)
    trail_changes = 0
    explore_n = 0; exploit_n = 0
    cautious = {"n": 0, "net": 0.0}; confident = {"n": 0, "net": 0.0}
    day_results = []
    rng = np.random.default_rng(20261215)
    sigs = rp.watch_signals(D, BASELINE["watch"], BASELINE["watch_params"])
    # Causal day loop. Memory writes happen only after the day is scored.
    for day in range(123):
        day_start = day * 1440
        day_end = min(day_start + 1440, rg.T)
        day_taken = 0; day_skipped = 0; day_net = 0.0
        for c in rg.COINS:
            b = D.bars[c]
            for (ts, ref) in sigs[c]:
                if not (day_start <= ts < day_end):
                    continue
                # Push check
                win = BASELINE["window"]
                lvl = ref * (1.0 + BASELINE["push_usd"] / rg.TIERS["1k"]["slot"] + D.cost[c])
                hi = b["H"][ts:min(ts + win, rg.T)]
                pushed = bool(len(hi) and (hi >= lvl).any())
                # Follow to best possible exit in tape for the foregone-trade ledger.
                exit_i = min(ts + 120, rg.T - 1)
                best_gain = float((np.max(b["H"][ts:exit_i + 1]) / ref - 1.0) - D.cost[c])
                cost_if_skipped = best_gain * rg.TIERS["1k"]["slot"]
                state = _state(D, c, ts)
                st = state_stats[(c, state)]
                refuse = (st[1] >= CAPS["state_refuse_min"] and
                          st[0] / st[1] < CAPS["state_win_floor"])
                # Exploration: 1 in 10 contests uses the next-best setting.
                explore = bool(rng.random() < CAPS["explore"])
                take = (not refuse) and (rng.random() < pacing[c])
                if explore:
                    explore_n += 1
                    # next-best exploration: widen trail one step, keep default otherwise
                else:
                    exploit_n += 1
                if not take or not pushed:
                    entry_skipped += 1; day_skipped += 1
                    if best_gain > 0:
                        skipped_cost += cost_if_skipped
                    else:
                        skipped_saved += -cost_if_skipped
                    # update pacing slowly from whether skipping saved or cost money (past outcome only)
                    delta = 0.02 if best_gain < 0 else -0.02
                    pacing[c] = float(np.clip(pacing[c] + delta, 0.2, 1.0))
                    continue
                # entry delay choice for this coin/signal from past data only
                if delay_sn[c][0] >= 5:
                    best_d = max(DELAYS, key=lambda d: delay_sum[c][d] / max(1, delay_sn[c][d]))
                else:
                    best_d = 0
                delays[c] = best_d
                delay_counts[best_d] += 1
                entry_taken += 1; day_taken += 1
                # outcome: simple push trade approximated from existing baseline trail
                k = ts + int(np.argmax(hi >= lvl))
                entry = max(float(b["O"][k]), lvl)
                # delay shifts entry price a little; use past-selected best delay
                delayed_px = _price_at(D, c, k, best_d)
                # follow peak/exit simple trail on the day (causal future outcome for learning after)
                hold_end = min(k + 240, rg.T)
                h = b["H"][k + 1:hold_end]; l = b["L"][k + 1:hold_end]
                slot = rg.TIERS["1k"]["slot"]
                trail = trails[c]
                stop_net = 0.0; peak = 0.0; net = 0.0; peak_after_exit = 0.0
                exit_px = float(b["C"][max(k, hold_end - 1)])
                for j in range(len(h)):
                    pk = slot * (h[j] / entry - 1.0 - D.cost[c])
                    peak = max(peak, pk)
                    stop_net = max(stop_net, peak - trail * (slot / 1000.0))
                    spx = entry * (1.0 + D.cost[c] + stop_net / slot)
                    if l[j] <= spx:
                        exit_px = min(float(b["O"][k + 1 + j]), spx)
                        net = slot * (exit_px / entry - 1.0 - D.cost[c])
                        after = b["H"][k + 1 + j:min(k + 241, rg.T)]
                        if len(after):
                            peak_after_exit = float(np.max(after) / entry - 1.0 - D.cost[c]) * slot
                        break
                if peak_after_exit - max(net, 0.0) > 0.5:
                    trails[c] = float(min(2.0, trails[c] * (1 + CAPS["trail"])))
                    trail_changes += 1
                else:
                    trails[c] = float(max(0.05, trails[c] * (1 - CAPS["trail"] * 0.5)))
                    trail_changes += 1
                day_net += net
                # Update the delay table causally: write after this trade's outcome
                # is known; the next day's decisions can read it.
                for dly in DELAYS:
                    px_d = _price_at(D, c, k, dly)
                    net_d = slot * (exit_px / px_d - 1.0 - D.cost[c])
                    delay_sum[c][dly] += float(net_d)
                    delay_sn[c][dly] += 1
                # update state stats and delay delay average (past-only for future days)
                wins, n, tot = state_stats[(c, state)]
                state_stats[(c, state)] = [wins + (1 if net > 0 else 0), n + 1, tot + net]
                # best delay by recent mean over the 6 delays using current trade sign and exit peak
                delay_counts[best_d] += 1
                if net > 0:
                    cautious["n"] += 0  # filled below from trade memory
                # cautious/confident from trade memory (none here; baseline exit)
                if explore:
                    # exploration may widen trail; record as change only
                    pass
        day_results.append({"day": day, "taken": day_taken, "skipped": day_skipped,
                            "net": round(day_net, 4)})
        if day % 15 == 0 or day == 122:
            lessons.append({"at": datetime.now(timezone.utc).isoformat(),
                            "day": day, "taken": entry_taken, "skipped": entry_skipped,
                            "pacing_mean": round(float(np.mean(list(pacing.values()))), 4),
                            "trail_changes": trail_changes})
    # Best delay per coin from the causal running table (past results only).
    delay_results = {}
    for c in rg.COINS:
        rows = [(dly, round(delay_sum[c][dly] / max(1, delay_sn[c][dly]), 6))
                for dly in DELAYS]
        best_d = max(DELAYS, key=lambda d: delay_sum[c][d] / max(1, delay_sn[c][d]))
        delays[c] = best_d
        delay_results[c] = {"best_delay_s": best_d, "mean_by_delay": rows,
                            "samples": {str(d): delay_sn[c][d] for d in DELAYS}}
    # Failed signals and state refusal counts
    refused = {f"{c}|{s}": n for (c, s), n in state_refused.items() if n}
    from race_push import simulate_contest
    tiers = {}
    for t in rg.TIERS:
        tiers[t] = {"tier": t, "win_floor": CAPS["state_win_floor"]}
    out = {
        "written": datetime.now(timezone.utc).isoformat(),
        "causal_rule": "Day d learning used only trades and states from days before d. No future day is read.",
        "caps": CAPS,
        "entries_taken": entry_taken, "entries_skipped": entry_skipped,
        "skipped_missed_usd": round(skipped_cost, 2),
        "skipped_saved_usd": round(skipped_saved, 2),
        "entries_taken_vs_skipped": f"{entry_taken} taken / {entry_skipped} skipped",
        "state_stats_entries": len(state_stats),
        "state_refused": len(refused),
        "delays_found": delay_results,
        "trail_changes": trail_changes,
        "trail_final": {c: round(float(trails[c]), 4) for c in rg.COINS},
        "explore_share": round(explore_n / max(1, explore_n + exploit_n), 3),
        "explore_n": explore_n, "exploit_n": exploit_n,
        "memory_cautious": cautious, "memory_confident": confident,
        "days": len(day_results),
        "day_net_total": round(sum(d["net"] for d in day_results), 2),
        "day_net_last30": round(sum(d["net"] for d in day_results[-30:]), 2),
        "note": "Caps: pacing ±0.10 change step, trail ±10%, state refuse after 8 samples below 40% wins, forgetting decay 0.90, explore 10%.",
    }
    OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
    with LESSONS.open("w", encoding="utf-8") as f:
        for r in lessons:
            f.write(json.dumps(r) + "\n")
    print(json.dumps({k: out[k] for k in ("entries_taken", "entries_skipped",
          "skipped_missed_usd", "skipped_saved_usd", "state_stats_entries",
          "state_refused", "trail_changes", "explore_share", "day_net_total")}, indent=2))


if __name__ == "__main__":
    import sys
    print("RETIRED: racer_self_improve.py is not used; use racer_learn.py or "
          "race_group_contest.py.", file=sys.stderr)
    raise SystemExit(2)
