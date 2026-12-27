"""Learning cherry picker test on the strict unseen back tape.

One shard = one strategy version + one exit set, scored on all four tiers at
once.  The all-coin baseline is the same exit set with every coin push kept.

Hot-pick rules use only data known at the push bar:
  - move15: coin's return over the 15 minutes ending at bar t-1.
  - breakout30 / breakout60: push fill price px over the highest high of the
    prior 30 or 60 minutes (bars t-30..t-1 or t-60..t-1).
  - The learner updates only at UTC day starts from its own picked trades
    whose exit bar is strictly before that day start.  No future data is read.

Exit sets:
  normal: active Scout contest exits (frozen active setting + coin timing).
  small: bot small-balance exits: stop -3%, goal +4%, trail arm +1.5%,
         trail drop -1.2%, time stop 120 min.
  higher_high_hold: hold while each bar makes a higher high above the push
         price (hard stop -3%, active hold 180 min).

This script never writes any live setting.
"""
from __future__ import annotations

import argparse
import copy
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl

TIERS = ("1k", "10k", "25k", "100k")
EXIT_SETS = ("normal", "small", "higher_high_hold")

STRATEGIES = {
    "baseline_all": dict(feature=None, step=0.0),
    "cherry_learn_move": dict(feature="move15", step=0.005),
    "cherry_breakout_30": dict(feature="breakout30", step=0.001),
    "cherry_breakout_60": dict(feature="breakout60", step=0.001),
    "breakout_hold": dict(feature="breakout60", step=0.001),
}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _summary(states):
    wins = sum(int(s.get("wins") or 0) for s in states)
    losses = sum(int(s.get("losses") or 0) for s in states)
    early = sum(int(s.get("early_stops") or 0) for s in states)
    trades = sum(int(s.get("trades") or 0) for s in states)
    tw = sum(int(s.get("wins_trades") or 0) for s in states)
    days = [float(d) for s in states for d in (s.get("win_days") or [])]
    worst = [s.get("worst_bal") for s in states if s.get("worst_bal") is not None]
    worst_win = [s.get("worst_winning_path") for s in states
                 if s.get("worst_winning_path") is not None]
    paths = wins + losses
    return {
        "starts": len(states),
        "attempts": paths,
        "paths": paths,
        "wins": wins,
        "losses": losses,
        "failed_paths": losses,
        "floor_hits": max(0, losses - early),
        "early_stops": early,
        "unfinished": sum(1 for s in states if s.get("unfinished")),
        "pass_n": wins,
        "win_rate": round(tw / trades, 4) if trades else 0.0,
        "trade_win_rate": round(tw / trades, 4) if trades else 0.0,
        "path_win_rate": round(wins / paths, 4) if paths else 0.0,
        "days_to_12pct_best": round(min(days), 4) if days else None,
        "days_to_12pct_median": round(statistics.median(days), 4) if days else None,
        "days_to_12pct_mean": round(statistics.mean(days), 4) if days else None,
        "worst_bal": round(float(min(worst)), 2) if worst else None,
        "worst_winning_bal": round(float(min(worst_win)), 2) if worst_win else None,
        "trades": trades,
        "trade_wins": tw,
    }


def _per_start(states):
    out = []
    for i, s in enumerate(states):
        wins = int(s.get("wins") or 0)
        losses = int(s.get("losses") or 0)
        out.append({
            "start_day": i,
            "wins": wins,
            "losses": losses,
            "paths": wins + losses,
            "trades": int(s.get("trades") or 0),
            "trade_wins": int(s.get("wins_trades") or 0),
            "worst_bal": round(float(s["worst_bal"]), 2)
            if s.get("worst_bal") is not None else None,
        })
    return out


def _small_outcomes(D, entries, coins, hold=120, stop=0.03, goal=0.04,
                    arm=0.015, drop=0.012):
    """Bot small-balance exits, copied into every stop column."""
    res = {}
    S = len(rg.STOP_GRID)
    for c in coins:
        e = entries[c]
        n = len(e["t"])
        ex_idx = np.zeros((n, S), dtype=np.int32)
        ex_g = np.zeros((n, S), dtype=np.float64)
        w_g = np.zeros((n, S), dtype=np.float64)
        b = D.bars[c]
        H, L, O, C = b["H"], b["L"], b["O"], b["C"]
        T = len(C)
        for i in range(n):
            t = int(e["t"][i]); px = float(e["px"][i])
            t0 = t + 1
            t1 = min(t0 + int(hold), T)
            if t1 <= t0:
                ex_idx[i, :] = min(t, T - 1)
                ex_g[i, :] = 0.0
                w_g[i, :] = 0.0
                continue
            h = H[t0:t1]; l = L[t0:t1]; o = O[t0:t1]; cc = C[t0:t1]
            nbar = len(h)
            stop_px = px * (1.0 - stop)
            goal_px = px * (1.0 + goal)
            peak = px
            ei = nbar - 1
            eg = float(cc[-1]) / px - 1.0
            for j in range(nbar):
                if float(l[j]) <= stop_px:
                    fill = min(float(o[j]), stop_px)
                    ei = j; eg = fill / px - 1.0
                    break
                if float(h[j]) > peak:
                    peak = float(h[j])
                if float(h[j]) >= goal_px:
                    fill = max(float(o[j]), goal_px)
                    ei = j; eg = fill / px - 1.0
                    break
                if peak >= px * (1.0 + arm):
                    trail_px = peak * (1.0 - drop)
                    if float(l[j]) <= trail_px:
                        fill = min(float(o[j]), trail_px)
                        ei = j; eg = fill / px - 1.0
                        break
            lowmin = float(np.min(l[:ei + 1])) if nbar else px
            wg = min(eg, lowmin / px - 1.0)
            ex_idx[i, :] = t0 + ei
            ex_g[i, :] = eg
            w_g[i, :] = wg
        res[c] = dict(exit_idx=ex_idx, exit_gross=ex_g, worst_gross=w_g)
    return res


def _hh_outcomes(D, entries, coins, hold=180, stop=0.03):
    """Hold while each bar makes a higher high above the push price."""
    res = {}
    S = len(rg.STOP_GRID)
    for c in coins:
        e = entries[c]
        n = len(e["t"])
        ex_idx = np.zeros((n, S), dtype=np.int32)
        ex_g = np.zeros((n, S), dtype=np.float64)
        w_g = np.zeros((n, S), dtype=np.float64)
        b = D.bars[c]
        H, L, O, C = b["H"], b["L"], b["O"], b["C"]
        T = len(C)
        for i in range(n):
            t = int(e["t"][i]); px = float(e["px"][i])
            t0 = t + 1
            t1 = min(t0 + int(hold), T)
            if t1 <= t0:
                ex_idx[i, :] = min(t, T - 1)
                ex_g[i, :] = 0.0
                w_g[i, :] = 0.0
                continue
            h = H[t0:t1]; l = L[t0:t1]; o = O[t0:t1]; cc = C[t0:t1]
            nbar = len(h)
            stop_px = px * (1.0 - stop)
            peak = px
            ei = nbar - 1
            eg = float(cc[-1]) / px - 1.0
            for j in range(nbar):
                if float(l[j]) <= stop_px:
                    fill = min(float(o[j]), stop_px)
                    ei = j; eg = fill / px - 1.0
                    break
                if float(h[j]) > peak:
                    peak = float(h[j])
                    continue
                # first bar that fails to make a higher high: exit at close
                ei = j; eg = float(cc[j]) / px - 1.0
                break
            lowmin = float(np.min(l[:ei + 1])) if nbar else px
            wg = min(eg, lowmin / px - 1.0)
            ex_idx[i, :] = t0 + ei
            ex_g[i, :] = eg
            w_g[i, :] = wg
        res[c] = dict(exit_idx=ex_idx, exit_gross=ex_g, worst_gross=w_g)
    return res


def _features(D, entries, feature, coins):
    out = {}
    for c in coins:
        t = entries[c]["t"]
        px = entries[c]["px"]
        b = D.bars[c]
        C = b["C"]; H = b["H"]
        if feature == "move15":
            j = t - 1
            i = j - 15
            f = np.full(len(t), np.nan, dtype=np.float64)
            ok = (j >= 0) & (i >= 0)
            if ok.any():
                f[ok] = C[j[ok]] / C[i[ok]] - 1.0
        elif feature in ("breakout30", "breakout60"):
            lb = 30 if feature == "breakout30" else 60
            hi = pd.Series(H).rolling(lb, min_periods=1).max().shift(1).to_numpy()
            hi_t = hi[np.clip(t, 0, len(hi) - 1)]
            f = np.full(len(t), np.nan, dtype=np.float64)
            ok = np.isfinite(hi_t) & (hi_t > 0)
            if ok.any():
                f[ok] = px[ok] / hi_t[ok] - 1.0
        else:
            raise ValueError(f"unknown feature: {feature}")
        out[c] = f
    return out


def _cherry_masks(D, entries, feature, ledger, costs, step, unseen_days,
                  coins, window=20, global_window=30, drop_days=3):
    """Causal daily learner.  Returns per-coin boolean masks and a summary."""
    feats = _features(D, entries, feature, coins)
    T_end = unseen_days * 1440
    masks = {c: np.zeros(len(entries[c]["t"]), dtype=bool) for c in coins}
    # ledger is dict coin -> (exit_idx_1d, gross_1d)
    led_ex = {c: ledger[c][0] for c in coins}
    led_gross = {c: ledger[c][1] for c in coins}
    events = []
    for c in coins:
        t = entries[c]["t"]
        for i in range(len(t)):
            ti = int(t[i])
            if ti < T_end:
                events.append((ti, c, i))
    events.sort(key=lambda x: (x[0], x[1], x[2]))
    coin_thr = {c: 0.0 for c in coins}
    coin_cooldown = {c: -1 for c in coins}
    coin_last_pick_day = {c: -999 for c in coins}
    global_thr = 0.0
    global_cooldown_until = -1
    global_last_pick_day = -999
    coin_closed = {c: [] for c in coins}
    global_closed = []
    global_last_n = 0
    pending = []
    ptr = 0
    updates = 0
    drops = 0
    global_drops = 0
    # bounded thresholds so a losing coin tightens but cannot lock out forever
    coin_cap = step * 5.0
    global_cap = step * 3.0
    for day in range(int(unseen_days)):
        day_start = day * 1440
        day_end = day_start + 1440
        new_closed = []
        keep = []
        for ex, c, net in pending:
            if ex < day_start:
                coin_closed[c].append(net)
                global_closed.append(net)
                new_closed.append(c)
            else:
                keep.append((ex, c, net))
        pending = keep
        # daily threshold updates from closed trades only
        closed_coins = set(new_closed)
        for c in coins:
            if c in closed_coins:
                hist = coin_closed[c][-window:]
                n = len(hist)
                wins = sum(1 for x in hist if x > 0)
                wr = wins / n if n else 0.0
                avg = sum(hist) / n if n else 0.0
                if wr < 0.5 or avg <= 0.0:
                    coin_thr[c] = min(coin_cap, coin_thr[c] + step)
                    if n >= 5 and wr < 0.4:
                        coin_cooldown[c] = max(coin_cooldown[c], day + drop_days)
                        drops += 1
                else:
                    coin_thr[c] = max(0.0, coin_thr[c] - step * 0.5)
                updates += 1
            elif (day - coin_last_pick_day[c] > 2 and coin_thr[c] > 0.0):
                # no new evidence while locked out: ease back for a retry
                coin_thr[c] = max(0.0, coin_thr[c] - step * 0.5)
        if len(global_closed) != global_last_n:
            global_last_n = len(global_closed)
            hist = global_closed[-global_window:]
            n = len(hist)
            if n:
                wins = sum(1 for x in hist if x > 0)
                wr = wins / n
                avg = sum(hist) / n
                if wr < 0.45 or avg <= 0.0:
                    global_thr = min(global_cap, global_thr + step)
                    if n >= 8 and wr < 0.35:
                        global_cooldown_until = max(global_cooldown_until, day + 1)
                        global_drops += 1
                else:
                    global_thr = max(0.0, global_thr - step * 0.5)
                updates += 1
        elif (day - global_last_pick_day > 2 and global_thr > 0.0):
            global_thr = max(0.0, global_thr - step * 0.5)
        day_blocked = day < global_cooldown_until
        while ptr < len(events) and events[ptr][0] < day_end:
            ti, c, i = events[ptr]
            ptr += 1
            f = feats[c][i]
            thr = max(coin_thr[c], global_thr)
            if (not day_blocked and day >= coin_cooldown[c] and
                    np.isfinite(f) and f >= thr):
                masks[c][i] = True
                coin_last_pick_day[c] = day
                global_last_pick_day = day
                ex = int(led_ex[c][i])
                net = float(led_gross[c][i]) - float(costs[c])
                pending.append((ex, c, net))
    summary = {
        "feature": feature,
        "step": step,
        "picks": int(sum(int(m.sum()) for m in masks.values())),
        "final_coin_thresholds": {c: round(float(coin_thr[c]), 6) for c in coins},
        "final_global_threshold": round(float(global_thr), 6),
        "closed_trades": int(len(global_closed)),
        "updates": int(updates),
        "coin_drops": int(drops),
        "global_drops": int(global_drops),
    }
    return masks, summary


def _subset(entries, masks, coins):
    out = {}
    for c in coins:
        e = entries[c]
        m = masks[c]
        n = len(e["t"])
        arr = {}
        for k, v in e.items():
            if isinstance(v, np.ndarray) and len(v) == n:
                arr[k] = v[m]
            else:
                arr[k] = v
        out[c] = arr
    return out


def _setting_kw(ec):
    return dict(
        streak_pause_count=ec.get("streak_pause_count"),
        streak_pause_hours=ec.get("streak_pause_hours"),
        attempt_loss_stop=ec.get("attempt_loss_stop"),
        loss_size_step=ec.get("loss_size_step"),
        loss_size_min=ec.get("loss_size_min", 0.25),
        leader_recover_after=ec.get("leader_recover_after"),
        leader_recover_pct=ec.get("leader_recover_pct", 0.01),
    )


def _ledger_arrays(out, col):
    return [out["exit_idx"][:, col].astype(np.int64),
            out["exit_gross"][:, col].astype(np.float64)]


def run_spec(spec):
    strategy_name = spec["strategy"]
    exit_set = spec["exit_set"]
    if strategy_name not in STRATEGIES:
        raise ValueError(f"unknown strategy: {strategy_name}")
    if exit_set not in EXIT_SETS:
        raise ValueError(f"unknown exit set: {exit_set}")
    strat = STRATEGIES[strategy_name]
    base_setting = copy.deepcopy(spec["base_setting"])
    base_setting["coin_rule"] = None
    ec = rl._cfg_for_eval(base_setting)
    timing = spec.get("timing")
    meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
    back_file = ROOT / meta["file"]
    if not back_file.exists():
        raise RuntimeError(f"back tape missing: {back_file}")
    core._WORKER_DATA = None
    rg.use_tape(back_file, meta["t0"], meta["days"])
    core.T = rg.T
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    unseen_days = int(meta["unseen_days"])
    coins = list(rg.COINS)
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    plan = list(ec.get("ladder_plan") or []) + list(ec.get("partial_plan") or [])
    kw = _setting_kw(ec)
    tiers_out = {}
    for tier in TIERS:
        t0 = time.time()
        base_ent = core.get_entries(
            D, ec["family"], ec["params"], tier, ec["push_usd"], timing=timing)
        learner_summary = None
        if strategy_name == "baseline_all":
            ent_f = base_ent
        else:
            # learning ledger under this exit set
            if exit_set == "normal":
                led_full = core.build_outcomes(
                    D, base_ent, ec["goal"], ec["trail"], ec["hold"], plan,
                    only_si=ec["stop_idx"], timing=timing, coins=coins)
                ledger = {c: tuple(_ledger_arrays(led_full[c], ec["stop_idx"]))
                          for c in coins}
            elif exit_set == "small":
                led_full = _small_outcomes(D, base_ent, coins)
                ledger = {c: tuple(_ledger_arrays(led_full[c], 0))
                          for c in coins}
            else:
                led_full = _hh_outcomes(D, base_ent, coins)
                ledger = {c: tuple(_ledger_arrays(led_full[c], 0))
                          for c in coins}
            masks, learner_summary = _cherry_masks(
                D, base_ent, strat["feature"], ledger, D.cost,
                float(strat["step"]), unseen_days, coins)
            ent_f = _subset(base_ent, masks, coins)
        if exit_set == "normal":
            outs_f = core.build_outcomes(
                D, ent_f, ec["goal"], ec["trail"], ec["hold"], plan,
                only_si=only_si, timing=timing, coins=coins)
        elif exit_set == "small":
            outs_f = _small_outcomes(D, ent_f, coins)
        else:
            outs_f = _hh_outcomes(D, ent_f, coins)
        states = []
        for day in range(unseen_days):
            states.append(core.simulate_contest_sequence(
                D, ent_f, outs_f, tier, ec["risk_mode"], ec["risk_value"],
                ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
                start_t=day * 1440, end_t=unseen_days * 1440, coins=coins,
                no_rotate=bool(ec.get("no_rotate", False)), **kw))
        agg = _summary(states)
        total = int(sum(len(base_ent[c]["t"]) for c in coins))
        kept = int(sum(len(ent_f[c]["t"]) for c in coins))
        agg["entries_total"] = total
        agg["entries_kept"] = kept
        agg["entry_keep_rate"] = round(kept / total, 4) if total else 0.0
        agg["active_coins"] = sorted(c for c in coins if len(ent_f[c]["t"]) > 0)
        agg["elapsed_s"] = round(time.time() - t0, 2)
        agg["per_start"] = _per_start(states)
        if learner_summary is not None:
            agg["learner"] = learner_summary
        tiers_out[tier] = agg
        print(f"{spec.get('version')} tier={tier} exit={exit_set} "
              f"wins={agg['wins']} paths={agg['paths']} "
              f"path_wr={agg['path_win_rate']:.4f} "
              f"trade_wr={agg['trade_win_rate']:.4f} "
              f"keep={kept}/{total} best={agg['days_to_12pct_best']} "
              f"med={agg['days_to_12pct_median']} elapsed={agg['elapsed_s']}s",
              flush=True)
    return {
        "format": "scout_cherry_picker_result_v1",
        "created_at": _now(),
        "job_id": spec.get("job_id"),
        "shard": spec.get("shard"),
        "version": spec.get("version"),
        "strategy": strategy_name,
        "exit_set": exit_set,
        "feature": strat.get("feature"),
        "step": strat.get("step"),
        "base_setting": base_setting,
        "setting_sha256": spec.get("setting_sha256"),
        "timing_sha256": spec.get("timing_sha256"),
        "tape": {
            "mode": "back",
            "file": meta["file"],
            "window": "2026-01-01..2026-08-12",
            "start_days": unseen_days,
            "unseen_days": unseen_days,
            "overlap_excluded": True,
        },
        "read_days_92_122": False,
        "rule": "reach +12% before balance touches -3%; all four tiers at once",
        "tiers": tiers_out,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    spec_path = Path(args.spec)
    if not spec_path.is_absolute():
        spec_path = ROOT / spec_path
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    t0 = time.time()
    doc = run_spec(spec)
    doc["elapsed_s"] = round(time.time() - t0, 2)
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(out)
    print(f"wrote {out} total_elapsed={doc['elapsed_s']}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
