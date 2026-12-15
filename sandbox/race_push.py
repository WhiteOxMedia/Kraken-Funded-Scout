"""Anthony's push-breakout family (Round 12 restart).

Rule:
1. Watch first. No trade before the push. Push fires when the move from the
   watch price would be +push_usd net (tier threshold). Entry and clock start
   at the push. No push = no trade, no fee, no effect on the running total.
2. Once pushed, never close negative if the stop can hold: hard stop is tested
   slightly below/at/above the push price in units of the coin's real spread.
3. Trail the stop up behind the highest net profit reached. Test dollar
   givebacks (.25/.50/1.00 per $1,000 slot) and peak shares (20/33/50%).
   The stop only moves up.
4. A stop with peak net below the cut is a failed signal. Record failed
   signals and small-loss stops separately.
5. Score as a contest: balance path, +12% before -3%, days to pass, all tiers,
   all 123 start days.
"""
import argparse
import json
import math
import multiprocessing as mp
import time
import traceback
from pathlib import Path

import numpy as np

import race_grid as rg
from race_grid import Data, COINS, TIERS, T

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "race_push_results.jsonl"

THRUST_M = [2, 5, 10, 15, 30, 60]
THRUST_MV = [0.006, 0.010, 0.015, 0.025]
BREAK_LB = [10, 20, 40, 60]
WINDOWS = [30, 60, 120]
PUSHES = [0.10, 0.50, 1.25, 5.00]
STOP_OFFSETS = [-0.5, 0.0, 0.5, 1.0, 1.5, 2.0]  # in real round-trip spreads
TRAILS = [("dollar", 0.25), ("dollar", 0.50), ("dollar", 1.00),
          ("share", 0.20), ("share", 0.33), ("share", 0.50)]
CUTS = [0.5, 1.0, 2.0]  # dollars per $1,000 slot
MEMORY_MODES = ["off", "on"]


def watches():
    out = []
    for n in THRUST_M:
        for mv in THRUST_MV:
            out.append(("thrust", dict(mins=n, mv=mv)))
    for lb in BREAK_LB:
        out.append(("breakout", dict(lb=lb)))
    return out


WATCH_VARIANTS = watches()
N_STRATEGY = (len(WATCH_VARIANTS) * len(WINDOWS) * len(PUSHES) *
              len(STOP_OFFSETS) * len(TRAILS) * len(CUTS) * len(MEMORY_MODES))
N_TIER_ROWS = N_STRATEGY * len(TIERS)
N_ATTEMPTS = N_TIER_ROWS * 123


def _ret(x, n):
    r = np.full(len(x), np.nan)
    if len(x) > n:
        r[n:] = x[n:] / x[:-n] - 1.0
    return r


def watch_signals(D, fam, p):
    key = (fam, tuple(sorted(p.items())))
    cache = D.__dict__.setdefault("_push_sig", {})
    if key in cache:
        return cache[key]
    out = {}
    for c in COINS:
        b = D.bars[c]
        if fam == "thrust":
            r = _ret(b["C"], int(p["mins"]))
            cond = (r >= float(p["mv"])) & (b["C"] > b["O"])
        else:
            lb = int(p["lb"])
            hi = np.zeros(len(b["C"]))
            hi[lb:] = 0.0
            # rolling max high shifted 1
            import pandas as pd
            hi = pd.Series(b["H"]).rolling(lb).max().shift(1).to_numpy()
            cond = np.isfinite(hi) & (b["C"] > hi) & (b["C"] > b["O"])
        idx = np.where(cond)[0]
        ts = idx + 1
        ok = ts < T - 10
        out[c] = [(int(t), float(b["C"][i])) for t, i in zip(ts[ok], idx[ok])]
    cache[key] = out
    return out


def make_trades(D, fam, wp, window, push_usd, stop_off, trail_kind, trail_val,
                tier_name, hold=1440, use_memory=False, cut_usd=1.0):
    tier = TIERS[tier_name]
    slot = tier["slot"]
    unit = tier["unit"]
    sigs = watch_signals(D, fam, wp)
    trades = {c: [] for c in COINS}
    cut_d = cut_usd * (slot / 1000.0)
    kind_key = fam + ":" + json.dumps(wp, sort_keys=True)
    for c in COINS:
        b = D.bars[c]
        cost = D.cost[c]
        push_level_frac = push_usd / slot + cost
        mem = []  # past outcomes for (coin, signal kind), oldest first
        resets = 0
        for (ts, ref) in sigs[c]:
            endwatch = min(ts + window, T - 1)
            if endwatch <= ts:
                continue
            lvl = ref * (1.0 + push_level_frac)
            hi = b["H"][ts:endwatch + 1]
            hit = hi >= lvl
            if not hit.any():
                continue
            k = ts + int(np.argmax(hit))
            entry = max(float(b["O"][k]), lvl)
            # Signal memory: read this coin's recent record of this signal kind.
            plan = "neutral"; reason = "no prior result for this coin and signal"
            eff_trail_kind = trail_kind; eff_trail_val = trail_val
            eff_hold = hold; goal_net = None
            if use_memory and mem:
                recent = mem[-6:]
                # reset if behaviour changed (last 3 all opposite to prior 3)
                if len(mem) >= 6:
                    l3 = mem[-3:]; p3 = mem[-6:-3]
                    l_small = all(x["small"] for x in l3); p_big = sum(x["big"] for x in p3) >= 2
                    l_big = all(x["big"] for x in l3); p_small = sum(x["small"] for x in p3) >= 2
                    if (l_small and p_big) or (l_big and p_small):
                        mem = list(l3); resets += 1
                        recent = mem[-3:]
                        plan = "neutral"; reason = "memory reset: coin behaviour changed"
                if plan == "neutral" and recent:
                    ws = [0.65 ** (len(recent) - 1 - i) for i in range(len(recent))]
                    sw = sum(ws)
                    fail_rate = sum(w * (1.0 if x["small"] else 0.0) for w, x in zip(ws, recent)) / sw
                    wpeak = sum(w * x["peak"] for w, x in zip(ws, recent)) / sw
                    if fail_rate >= 0.5 or wpeak < 1.2 * cut_d:
                        plan = "cautious"
                        reason = f"cautious: recent fail rate {fail_rate:.2f}, weighted peak ${wpeak:.2f} (n={len(recent)})"
                    elif fail_rate <= 0.25 and wpeak >= 1.5 * cut_d:
                        plan = "confident"
                        reason = f"confident: recent fail rate {fail_rate:.2f}, weighted peak ${wpeak:.2f} (n={len(recent)})"
                    else:
                        reason = f"neutral: recent fail rate {fail_rate:.2f}, weighted peak ${wpeak:.2f} (n={len(recent)})"
            if plan == "cautious":
                eff_trail_val = trail_val * 0.5
                eff_hold = min(hold, 240)
                goal_net = cut_d
            elif plan == "confident":
                eff_trail_val = trail_val * 1.6
                eff_hold = min(hold * 2, 2880)
                goal_net = None
            trail_dollars = (eff_trail_val * (slot / 1000.0)
                             if eff_trail_kind == "dollar" else None)
            idx1 = min(k + eff_hold + 1, T)
            if idx1 <= k + 1:
                continue
            h = b["H"][k + 1:idx1]; l = b["L"][k + 1:idx1]
            o = b["O"][k + 1:idx1]; cc = b["C"][k + 1:idx1]
            initial_stop_net = slot * cost * (stop_off - 1.0)
            stop_net = initial_stop_net
            peak_net = 0.0
            exit_t = idx1 - 1
            exit_net = slot * (float(cc[-1]) / entry - 1.0 - cost)
            exit_kind = "time"
            for j in range(len(h)):
                # peak from high
                pk = slot * (float(h[j]) / entry - 1.0 - cost)
                if pk > peak_net:
                    peak_net = pk
                if goal_net is not None and pk >= goal_net:
                    goal_px = entry * (1.0 + cost + goal_net / slot)
                    fill = max(float(o[j]), goal_px)
                    exit_net = slot * (fill / entry - 1.0 - cost)
                    exit_t = k + 1 + j
                    exit_kind = "goal"
                    break
                if eff_trail_kind == "dollar":
                    cand = peak_net - trail_dollars
                else:
                    cand = peak_net * (1.0 - eff_trail_val)
                if cand > stop_net:
                    stop_net = cand
                stop_px = entry * (1.0 + cost + stop_net / slot)
                if float(l[j]) <= stop_px:
                    fill = min(float(o[j]), stop_px)
                    exit_net = slot * (fill / entry - 1.0 - cost)
                    exit_t = k + 1 + j
                    exit_kind = "trail" if stop_net > initial_stop_net + 1e-12 else "stop"
                    break
            else:
                j = len(h) - 1
                exit_t = k + 1 + j
                exit_net = slot * (float(cc[-1]) / entry - 1.0 - cost)
                exit_kind = "time"
            # worst net touched before exit
            worst_net = exit_net
            if exit_t > k + 1:
                m = min(exit_t - (k + 1), len(l))
                if m > 0:
                    worst_net = min(worst_net, slot * (float(np.min(l[:m])) / entry - 1.0 - cost))
            rec_t = dict(signal_t=ts, push_t=k, entry=entry, exit_t=exit_t,
                         net=exit_net, peak_net=peak_net, worst_net=worst_net,
                         kind=exit_kind, memory_plan=plan, memory_reason=reason,
                         memory_read=len(mem), coin=c, signal_kind=kind_key)
            trades[c].append(rec_t)
            if use_memory:
                mem.append(dict(peak=peak_net, net=exit_net, small=(peak_net < cut_d),
                                big=(peak_net >= 1.5 * cut_d), kind=exit_kind))
                if len(mem) > 12:
                    mem = mem[-12:]
    return trades


def simulate_contest(D, trades, tier_name, cut_dollars, trades_total=True):
    tier = TIERS[tier_name]
    start = tier["start"]; target = tier["target"]; floor = tier["floor"]
    slot = tier["slot"]; nslots = tier["n_slots"]
    cut = cut_dollars * (slot / 1000.0)
    # full-tape stats for standalone report
    flat = []
    for c in COINS:
        for tr in trades[c]:
            flat.append((c, tr))
    flat.sort(key=lambda z: z[1]["push_t"])
    small_loss = sum(1 for c, tr in flat if tr["net"] < 0)
    failed_list = [(c, tr) for c, tr in flat
                   if tr["peak_net"] < cut and tr["kind"] in ("stop", "trail")]
    failed = len(failed_list)
    failed_by_coin = {}
    failed_timing = {}
    for c in COINS:
        evs = [tr for cc, tr in failed_list if cc == c]
        failed_by_coin[c] = len(evs)
        if evs:
            hrs = {}
            for tr in evs:
                h = int((tr["signal_t"] % 1440) // 60)
                hrs[str(h)] = hrs.get(str(h), 0) + 1
            mins = sorted(tr["exit_t"] - tr["signal_t"] for tr in evs)
            mins_push = sorted(tr["exit_t"] - tr["push_t"] for tr in evs)
            failed_timing[c] = {
                "hours": hrs,
                "median_minutes_after_signal": float(np.median(mins)),
                "median_minutes_after_push": float(np.median(mins_push)),
                "min_minutes_after_signal": int(min(mins)),
            }
    total_net = sum(tr["net"] for c, tr in flat)
    mean_net = total_net / len(flat) if flat else 0.0
    mid = (len(flat) // 2)
    h1 = sum(tr["net"] for c, tr in flat[:mid])
    h2 = sum(tr["net"] for c, tr in flat[mid:])
    # contest attempts over 123 starts
    attempts = []
    for day in range(123):
        s = day * 1440
        bal = start
        worst = start
        passed = False
        pass_day = None
        touched = False
        grown = 0
        pos = []
        ev = []
        for c, tr in flat:
            if tr["push_t"] >= s:
                ev.append((tr["push_t"], 0, c, tr))
                ev.append((tr["exit_t"], 1, c, tr))
        # group exits with entry info by coin; use object identity
        ev.sort(key=lambda x: (x[0], x[1]))
        open_pos = []
        for t, kind, c, tr in ev:
            if t >= T:
                continue
            if kind == 1:
                # find matching open position
                for q in open_pos:
                    if q["tr"] is tr:
                        bal += q["net"]
                        open_pos.remove(q)
                        worst = min(worst, bal)
                        grown = 0
                        break
                if bal <= floor:
                    touched = True; break
                if bal >= target:
                    passed = True; pass_day = max(0.0, (t - s) / 1440.0); break
            else:
                if len(open_pos) >= nslots:
                    # rotate oldest at current push price
                    old = open_pos.pop(0)
                    b_old = D.bars[old["coin"]]
                    px = float(b_old["O"][min(t, T - 1)])
                    g = px / old["entry"] - 1.0
                    pnl = slot * (g - D.cost[old["coin"]])
                    bal += pnl
                    worst = min(worst, bal)
                    if bal <= floor:
                        touched = True; break
                    if bal >= target:
                        passed = True; pass_day = max(0.0, (t - s) / 1440.0); break
                cost = D.cost[c]
                open_pos.append(dict(coin=c, tr=tr, entry=tr["entry"],
                                     net=tr["net"]))
                worst = min(worst, bal + min(0.0, tr["worst_net"]))
                if worst <= floor:
                    touched = True; break
        if not passed and not touched:
            worst = min(worst, bal)
            if bal >= target:
                passed = True; pass_day = max(0.0, (T - 1 - s) / 1440.0)
        attempts.append((passed and not touched, pass_day, worst, bal))
    pds = [a[1] for a in attempts if a[0]]
    mem_plans = {}
    for plan in ("cautious", "confident", "neutral"):
        vals = [tr["net"] for c, tr in flat if tr.get("memory_plan", "neutral") == plan]
        if vals:
            mem_plans[plan] = {"trades": len(vals),
                               "mean_net": float(np.mean(vals)),
                               "total_net": float(np.sum(vals)),
                               "small_peaks": sum(1 for c, tr in flat
                                                  if tr.get("memory_plan", "neutral") == plan
                                                  and tr["peak_net"] < cut)}
    trade_wins = sum(1 for c, tr in flat if tr["net"] > 0)
    trade_losses = len(flat) - trade_wins
    first_win_attempt = next((i for i, a in enumerate(attempts) if a[0]), None)
    first_win_days = (attempts[first_win_attempt][1]
                      if first_win_attempt is not None else None)
    floor_hits = sum(1 for a in attempts if not a[0] and a[2] <= floor)
    worst_winning_path = (min(a[2] for a in attempts if a[0])
                          if any(a[0] for a in attempts) else None)
    wins_n = len(pds)
    losses_n = len(attempts) - wins_n
    return dict(
        memory_plans=mem_plans,
        memory_changed=sum(1 for c, tr in flat if tr.get("memory_plan", "neutral") != "neutral"),
        attempts=len(attempts), pass_n=wins_n, wins=wins_n, losses=losses_n,
        paths=len(attempts),
        pass_rate=len(pds) / 123.0,
        win_rate=float(trade_wins / len(flat)) if flat else 0.0,
        trade_win_rate=float(trade_wins / len(flat)) if flat else 0.0,
        path_win_rate=(float(wins_n / len(attempts)) if attempts else 0.0),
        trades=len(flat), wins_trades=trade_wins, losses_trades=trade_losses,
        floor_hits=floor_hits,
        first_win_attempt=first_win_attempt,
        first_win_days=first_win_days,
        worst_winning_path=worst_winning_path,
        median_days=float(np.median(pds)) if pds else None,
        best_days=float(min(pds)) if pds else None,
        worst_bal=float(min(a[2] for a in attempts)),
        trades_full=len(flat), small_loss_stops=small_loss,
        failed_signals=failed, failed_by_coin=failed_by_coin,
        failed_timing=failed_timing, mean_net=float(mean_net),
        total_net_tape=float(total_net), first_half_net=float(h1),
        second_half_net=float(h2), trends_up=bool(h2 > h1 and total_net > 0),
    )


def decode(idx):
    axes = [WATCH_VARIANTS, WINDOWS, PUSHES, STOP_OFFSETS, TRAILS, CUTS, MEMORY_MODES]
    x = int(idx); digs = []
    for ax in reversed(axes):
        digs.append(x % len(ax)); x //= len(ax)
    digs.reverse()
    wi, wini, pi, si, ti, ci, mi = digs
    fam, wp = WATCH_VARIANTS[wi]
    return dict(row_index=int(idx), family="push_breakout", watch=fam,
                watch_params=dict(wp), window=WINDOWS[wini],
                push_usd=PUSHES[pi], stop_offset=STOP_OFFSETS[si],
                trail_kind=TRAILS[ti][0], trail_value=TRAILS[ti][1],
                cut_usd=CUTS[ci], memory_mode=MEMORY_MODES[mi])


def eval_row(D, cfg):
    out = dict(cfg)
    for tier_name in TIERS:
        trades = make_trades(D, cfg["watch"], cfg["watch_params"], cfg["window"],
                             cfg["push_usd"], cfg["stop_offset"],
                             cfg["trail_kind"], cfg["trail_value"], tier_name,
                             use_memory=(cfg.get("memory_mode", "on") == "on"),
                             cut_usd=cfg.get("cut_usd", 1.0))
        st = simulate_contest(D, trades, tier_name, cfg["cut_usd"])
        # add full-tape spread cost of a stop at push price
        st["spread_cost_stop_at_push"] = float(
            TIERS[tier_name]["slot"] * np.mean([D.cost[c] for c in COINS]))
        out[f"tier_{tier_name}"] = st
    return out


_WD = None


def _init():
    global _WD
    if _WD is None:
        _WD = Data()
        _WD.__dict__["_push_sig"] = {}
    return _WD


def _task(idx):
    D = _init()
    try:
        return eval_row(D, decode(idx))
    except Exception as e:
        return dict(row_index=int(idx), error=f"{type(e).__name__}: {e}",
                    traceback=traceback.format_exc())


def sample(k, seed=0, offset=0):
    N = N_STRATEGY
    stride = max(1, int(N * 0.6180339887498949))
    while math.gcd(stride, N) != 1:
        stride += 1
    res = []
    for j in range(offset, offset + k):
        res.append((j * stride + seed) % N)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=112)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--print-size", action="store_true")
    args = ap.parse_args()
    if args.print_size:
        print(json.dumps(dict(watch_variants=len(WATCH_VARIANTS),
                              windows=len(WINDOWS), pushes=len(PUSHES),
                              stop_offsets=len(STOP_OFFSETS),
                              trails=len(TRAILS), cuts=len(CUTS),
                              memory_modes=len(MEMORY_MODES),
                              tiers=len(TIERS), days=123,
                              strategy_rows=N_STRATEGY,
                              tier_rows=N_TIER_ROWS,
                              attempts=N_ATTEMPTS), indent=2))
        return
    rows = sample(args.rows, offset=args.offset)
    print(f"push grid: {N_TIER_ROWS:,} tier rows, {N_ATTEMPTS:,} attempts; "
          f"running {len(rows)} strategy rows x 4 tiers on {args.workers} workers",
          flush=True)
    t0 = time.time(); n = 0; anypass = 0
    out_path = Path(args.out)
    mode = "a" if args.offset > 0 else "w"
    with out_path.open(mode, encoding="utf-8") as f:
        if args.offset == 0:
            f.write(json.dumps({"type": "meta", "grid": dict(
                watch_variants=len(WATCH_VARIANTS), windows=len(WINDOWS),
                pushes=len(PUSHES), stop_offsets=len(STOP_OFFSETS),
                trails=len(TRAILS), cuts=len(CUTS), memory_modes=len(MEMORY_MODES),
                tiers=len(TIERS),
                days=123, strategy_rows=N_STRATEGY, tier_rows=N_TIER_ROWS,
                attempts=N_ATTEMPTS), "selected_rows": len(rows),
                "workers": args.workers, "started": time.time()}) + "\n")
        if args.workers <= 1 or len(rows) == 1:
            it = map(_task, rows)
            for r in it:
                f.write(json.dumps(r) + "\n"); f.flush(); n += 1
                if "tier_1k" in r:
                    pr = any(r[f"tier_{t}"]["pass_n"] > 0 for t in TIERS)
                    anypass += int(pr)
                    if n % 10 == 0 or pr:
                        print(f"[{n}/{len(rows)}] {time.time()-t0:.1f}s "
                              f"{r.get('watch')} w={r.get('window')} push={r.get('push_usd')} "
                              f"stop={r.get('stop_offset')} trail={r.get('trail_kind')}:{r.get('trail_value')} "
                              f"passes={[(t, r[f'tier_{t}']['pass_n']) for t in TIERS]}",
                              flush=True)
                else:
                    print("ERROR", r.get("error"), flush=True)
        else:
            with mp.Pool(args.workers) as pool:
                for r in pool.imap_unordered(_task, rows, chunksize=1):
                    f.write(json.dumps(r) + "\n"); f.flush(); n += 1
                    if "tier_1k" in r:
                        pr = any(r[f"tier_{t}"]["pass_n"] > 0 for t in TIERS)
                        anypass += int(pr)
                        if n % 10 == 0 or pr:
                            print(f"[{n}/{len(rows)}] {time.time()-t0:.1f}s "
                                  f"{r.get('watch')} w={r.get('window')} push={r.get('push_usd')} "
                                  f"stop={r.get('stop_offset')} trail={r.get('trail_kind')}:{r.get('trail_value')} "
                                  f"passes={[(t, r[f'tier_{t}']['pass_n']) for t in TIERS]}",
                                  flush=True)
                    else:
                        print("ERROR", r.get("error"), flush=True)
    print(f"push done {n} rows in {time.time()-t0:.1f}s; rows with any pass={anypass}",
          flush=True)


if __name__ == "__main__":
    main()
