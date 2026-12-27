"""Hot-coin filter test on the strict unseen back tape.

One shard = one filter version, scored on all four tiers at once.
Every version uses the frozen active setting (exits, stops, costs, tiers)
and only changes which coin pushes are taken.  The all-coin baseline is the
same flow with every coin push kept.

Hot-coin definitions use only data known at the push time:
  - move / spike / top-k: close prices up to bar t-1 (the bar before the
    push fill bar t), so no same-bar or future bar is read.
  - winrec: only past trades of that coin whose exit bar is <= t-1, using
    the same push entries, exits, costs and tiers.

Unseen window: back tape 2026-01-01..2026-08-12 (224 start days).
Front days 92-122 are not read.  This script never edits any setting.
"""
from __future__ import annotations

import argparse
import copy
import heapq
import json
import statistics
import sys
import time
from bisect import bisect_left
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl

TIERS = ("1k", "10k", "25k", "100k")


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


def _move_mask(D, coin, times, flt):
    """Own return over the last N minutes, ending at bar t-1."""
    n_min = int(flt["minutes"])
    strict = bool(flt.get("strict", False))
    thr = float(flt.get("min_move", 0.0))
    t = np.asarray(times, dtype=np.int64)
    c = D.bars[coin]["C"]
    T = len(c)
    j = t - 1
    i = j - n_min
    ok = (j >= 0) & (i >= 0) & (j < T) & (i < T)
    r = np.full(len(t), np.nan, dtype=np.float64)
    if ok.any():
        r[ok] = c[j[ok]] / c[i[ok]] - 1.0
    good = np.isfinite(r) & ok
    if strict:
        return good & (r > thr)
    return good & (r >= thr)


def _topk_mask(D, coin, times, flt):
    """Coin is in the top K of all coins by its own N-minute move at t-1."""
    n_min = int(flt["minutes"])
    k = int(flt["top_k"])
    t = np.asarray(times, dtype=np.int64)
    n = len(t)
    j = t - 1
    i = j - n_min
    valid = (j >= 0) & (i >= 0)
    vals = np.full((n, len(rg.COINS)), np.nan, dtype=np.float64)
    for ci, other in enumerate(rg.COINS):
        oc = D.bars[other]["C"]
        T = len(oc)
        v = valid & (j < T) & (i < T)
        arr = np.full(n, np.nan, dtype=np.float64)
        if v.any():
            arr[v] = oc[j[v]] / oc[i[v]] - 1.0
        vals[:, ci] = arr
    own = vals[:, rg.COINS.index(coin)]
    greater = np.nansum(vals > own[:, None], axis=1)
    return np.isfinite(own) & (greater < k)


def _winrec_mask(times, exit_idx, gross, cost, flt):
    """Recent win record from closed trades known before the push bar."""
    n = len(times)
    out = np.zeros(n, dtype=bool)
    use_closed_n = flt.get("closed_n") is not None
    k_closed = int(flt.get("closed_n") or 0)
    days = float(flt.get("days") or 0.0)
    min_closed = int(flt.get("min_closed", 3))
    min_wr = float(flt.get("min_win_rate", 0.5))
    pending = []
    closed_ex = []
    closed_win = []
    for idx_i in range(n):
        t = int(times[idx_i])
        if idx_i > 0:
            j = idx_i - 1
            ex = exit_idx[j]
            if np.isfinite(ex):
                win = 1 if (float(gross[j]) - float(cost)) > 0 else 0
                heapq.heappush(pending, (int(ex), j, win))
        limit = t - 1
        while pending and pending[0][0] <= limit:
            ex, _j, win = heapq.heappop(pending)
            closed_ex.append(int(ex))
            closed_win.append(int(win))
        if use_closed_n:
            start = max(0, len(closed_win) - k_closed)
            nc = len(closed_win) - start
            w = sum(closed_win[start:])
        else:
            cutoff = limit - int(days * 1440)
            start = bisect_left(closed_ex, cutoff)
            nc = len(closed_win) - start
            w = sum(closed_win[start:])
        if nc >= min_closed and (w / nc) >= min_wr:
            out[idx_i] = True
    return out


def _masks(D, entries, flt, proxy=None, setting_stop_idx=None, cost=None):
    mode = flt.get("mode", "all")
    masks = {}
    for c in rg.COINS:
        times = entries[c]["t"]
        if mode == "all":
            m = np.ones(len(times), dtype=bool)
        elif mode in ("move", "spike"):
            m = _move_mask(D, c, times, flt)
        elif mode == "topk":
            m = _topk_mask(D, c, times, flt)
        elif mode == "winrec":
            if proxy is None:
                raise RuntimeError("winrec filter needs proxy outcomes")
            o = proxy[c]
            si = int(setting_stop_idx) if setting_stop_idx is not None else 0
            ex = o["exit_idx"][:, si].astype(np.float64)
            gr = o["exit_gross"][:, si].astype(np.float64)
            m = _winrec_mask(times, ex, gr, float(cost[c]), flt)
        else:
            raise ValueError(f"unknown filter mode: {mode}")
        masks[c] = m
    return masks


def _subset(entries, masks):
    out = {}
    for c in rg.COINS:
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


def run_spec(spec):
    base_setting = copy.deepcopy(spec["base_setting"])
    base_setting["coin_rule"] = None
    ec = rl._cfg_for_eval(base_setting)
    timing = spec.get("timing")
    flt = spec.get("filter") or {"mode": "all"}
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
        proxy = None
        if flt.get("mode") == "winrec":
            proxy = core.build_outcomes(
                D, base_ent, ec["goal"], ec["trail"], ec["hold"], plan,
                only_si=ec["stop_idx"], timing=timing, coins=coins)
        masks = _masks(D, base_ent, flt, proxy=proxy,
                       setting_stop_idx=ec["stop_idx"], cost=D.cost)
        ent_f = _subset(base_ent, masks)
        outs_f = core.build_outcomes(
            D, ent_f, ec["goal"], ec["trail"], ec["hold"], plan,
            only_si=only_si, timing=timing, coins=coins)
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
        tiers_out[tier] = agg
        print(f"{spec.get('version')} tier={tier} wins={agg['wins']} "
              f"paths={agg['paths']} path_wr={agg['path_win_rate']:.4f} "
              f"trade_wr={agg['trade_win_rate']:.4f} snip={kept}/{total} "
              f"best_days={agg['days_to_12pct_best']} "
              f"med_days={agg['days_to_12pct_median']} "
              f"elapsed={agg['elapsed_s']}s", flush=True)
    return {
        "format": "scout_hot_coin_result_v1",
        "created_at": _now(),
        "job_id": spec.get("job_id"),
        "shard": spec.get("shard"),
        "version": spec.get("version"),
        "filter": flt,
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
