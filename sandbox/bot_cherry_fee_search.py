"""Fee-clearing setting search for the bot cherry-picker at 1.60% cost.

Screens goal, stop, hold, entry move threshold and coin subsets on the
strict unseen back tape (224 days, two 112-day halves).  Signal-level
screen first; top candidates are then portfolio-checked in
bot_cherry_fee_candidates.json.

Reads race_bars_back.npz read-only.  Writes one result file.  Never
changes a live setting or bot file.
"""
from __future__ import annotations

import heapq
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import bot_cherry_live_eval as e

ROOT = Path(__file__).resolve().parent
COINS = e.COINS
FEE = 1.60
MIN_MOVE = 1.0
MAXH = 720
GOALS = [1.0, 1.5, 2.0, 2.6, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0]
STOPS = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0]
HOLDS = [30, 60, 120, 180, 240, 360, 720]
ENTRY_MOVES = [1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0]
MIN_TRADES_PER_HALF = 20


def build_events(bars, gate, mv):
    T = len(gate)
    coin_arr = []
    t_arr = []
    move_arr = []
    for i, c in enumerate(COINS):
        ts = np.flatnonzero((mv[i] >= MIN_MOVE) & gate & (np.arange(T) < T - 1))
        ts = ts[ts >= 24]
        coin_arr.append(np.full(len(ts), i, dtype=np.int8))
        t_arr.append(ts.astype(np.int32))
        move_arr.append(mv[i, ts].astype(np.float32))
    coin = np.concatenate(coin_arr)
    t = np.concatenate(t_arr)
    move = np.concatenate(move_arr)
    order = np.argsort(t, kind="stable")
    return coin[order], t[order], move[order]


def forward_returns(bars, t, coin):
    T = len(bars["BTCUSD"]["C"])
    N = len(t)
    # Build a close-price matrix (coins x T) once; gather rows by event coin.
    C = np.stack([bars[c]["C"] for c in COINS]).astype(np.float64)
    entry = C[coin, t]
    offs = np.arange(1, MAXH + 1, dtype=np.int32)[None, :]
    idx = t[:, None] + offs
    valid = idx < (T - 1)
    # A time stop at the tape end uses the last available minute.
    idx_c = np.minimum(idx, T - 1)
    R = (C[coin[:, None], idx_c] / entry[:, None] - 1.0).astype(np.float32)
    R[~valid] = np.nan
    valid_len = valid.sum(axis=1).astype(np.int32)
    return R, valid_len


def first_hit(R, valid_len, level, above):
    N = len(valid_len)
    if above:
        hit = R >= level
    else:
        hit = R <= level
    hit &= ~np.isnan(R)
    has = hit.any(axis=1)
    idx = hit.argmax(axis=1).astype(np.int32)
    rows = np.arange(N)
    gross = np.where(has, R[rows, idx], np.nan).astype(np.float64)
    idx = np.where(has, idx, 10**6).astype(np.int32)
    return has, idx, gross


def subset_matrix():
    n = len(COINS)
    masks = np.arange(1, 1 << n, dtype=np.int32)
    bits = ((masks[:, None] >> np.arange(n)[None, :]) & 1).astype(np.float64)
    labels = []
    for m in masks:
        labels.append("+".join(COINS[i].replace("USD", "")
                               for i in range(n) if (int(m) >> i) & 1))
    return masks, bits, labels


def main():
    t0 = time.time()
    bars, T = e.load_tape("race_bars_back.npz", e.DAYS_BACK)
    gate = e.btc_gate(bars, T)
    mv = e.move_matrix(bars, T)
    half = (e.DAYS_BACK // 2) * 1440
    coin, t, move = build_events(bars, gate, mv)
    N = len(t)
    print(f"events at >= {MIN_MOVE}%: {N} ({time.time()-t0:.1f}s)", flush=True)
    R, valid_len = forward_returns(bars, t, coin)
    ev_half = (t >= half).astype(np.int8)
    print(f"returns ready {R.shape} {time.time()-t0:.1f}s", flush=True)

    stop_cache = {}
    for stop in STOPS:
        stop_cache[stop] = first_hit(R, valid_len, -stop / 100.0, above=False)
    goal_cache = {}
    for goal in GOALS:
        goal_cache[goal] = first_hit(R, valid_len, goal / 100.0, above=True)
    print(f"first-hit caches ready {time.time()-t0:.1f}s", flush=True)

    masks, SUB, labels = subset_matrix()
    rows = np.arange(N)
    top = []
    total_pass = 0
    configs_done = 0
    for stop in STOPS:
        hs, si, gs = stop_cache[stop]
        for goal in GOALS:
            hg, gi, gg = goal_cache[goal]
            for hold in HOLDS:
                use_s = hs & (si < hold) & (si <= gi)
                use_g = hg & (gi < hold) & (gi < si) & ~use_s
                time_idx = np.minimum(hold - 1, np.maximum(valid_len - 1, 0))
                time_g = R[rows, time_idx].astype(np.float64)
                reason = np.where(use_s, 0, np.where(use_g, 1, 2))
                gross = np.where(use_s, gs, np.where(use_g, gg, time_g))
                net = gross * 100.0 - FEE
                bad = np.isnan(net)
                for th in ENTRY_MOVES:
                    mask = (move >= th) & ~bad
                    if not mask.any():
                        continue
                    cm = coin[mask]
                    hm = ev_half[mask]
                    nm = net[mask]
                    s1 = np.bincount(cm[hm == 0], weights=nm[hm == 0],
                                     minlength=len(COINS))
                    n1 = np.bincount(cm[hm == 0], minlength=len(COINS))
                    s2 = np.bincount(cm[hm == 1], weights=nm[hm == 1],
                                     minlength=len(COINS))
                    n2 = np.bincount(cm[hm == 1], minlength=len(COINS))
                    sum1 = SUB @ s1
                    cnt1 = SUB @ n1
                    sum2 = SUB @ s2
                    cnt2 = SUB @ n2
                    ok = (cnt1 >= MIN_TRADES_PER_HALF) & (cnt2 >= MIN_TRADES_PER_HALF)
                    if not ok.any():
                        continue
                    m1 = np.divide(sum1, cnt1, out=np.full_like(sum1, -1e9),
                                   where=cnt1 > 0)
                    m2 = np.divide(sum2, cnt2, out=np.full_like(sum2, -1e9),
                                   where=cnt2 > 0)
                    good = ok & (m1 > 0) & (m2 > 0)
                    ng = int(good.sum())
                    if ng:
                        total_pass += ng
                    idxs = np.flatnonzero(ok)
                    if len(idxs):
                        # Keep the best few per config by min-half mean,
                        # positive or not, so the best attempt is reported.
                        score = np.minimum(m1[idxs], m2[idxs])
                        keep_n = min(3, len(idxs))
                        pick = idxs[np.argpartition(-score, keep_n - 1)[:keep_n]]
                        for j in pick:
                            sc = float(min(m1[j], m2[j]))
                            item = (sc, float(m1[j]), float(m2[j]),
                                    int(cnt1[j]), int(cnt2[j]),
                                    stop, goal, hold, th, labels[j],
                                    float(sum1[j] + sum2[j]),
                                    int(cnt1[j] + cnt2[j]))
                            if len(top) < 100:
                                heapq.heappush(top, item)
                            elif item > top[0]:
                                heapq.heapreplace(top, item)
                configs_done += 1
        print(f"stop {stop} done, passes={total_pass} "
              f"{time.time()-t0:.1f}s", flush=True)

    top_sorted = sorted(top, reverse=True)
    out = dict(
        format="scout_bot_cherry_fee_search_v1",
        created_at=datetime.now(timezone.utc).isoformat(),
        tape="race_bars_back.npz strict unseen 2026-01-01..2026-08-12",
        days=e.DAYS_BACK, fee_rt_pct=FEE,
        screen="signal-level close exits; one-trade portfolio check follows",
        min_trades_per_half=MIN_TRADES_PER_HALF,
        axis=dict(goals_pct=GOALS, stops_pct=STOPS, holds_min=HOLDS,
                  entry_moves_pct=ENTRY_MOVES,
                  coins=COINS, coin_subsets=len(labels)),
        configs_checked=configs_done,
        subsets_positive_both_halves=total_pass,
        top=[],
        elapsed_s=None,
    )
    for x in top_sorted:
        (sc, m1, m2, c1, c2, stop, goal, hold, th, coins,
         total_sum, total_n) = x
        out["top"].append(dict(
            min_half_mean_net_pct=round(sc, 4),
            half1_mean_net_pct=round(m1, 4),
            half2_mean_net_pct=round(m2, 4),
            half1_trades=c1, half2_trades=c2,
            stop_pct=stop, goal_pct=goal, hold_min=hold,
            entry_move_pct=th, coins=coins,
            full_mean_net_pct=round(total_sum / total_n, 4),
            full_trades=total_n,
            clears_fee_both_halves=bool(sc > 0),
        ))
    out["elapsed_s"] = round(time.time() - t0, 2)
    path = ROOT / "bot_cherry_fee_search_result.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path} passes={total_pass} top={len(out['top'])} "
          f"elapsed={out['elapsed_s']}s")
    for r in out["top"][:20]:
        print(r)


if __name__ == "__main__":
    main()
