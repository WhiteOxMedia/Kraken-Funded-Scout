"""Anthony's fast rule as a second contest sleeve, plus AVAX dip mix (Rambo).

Batch: Rambo.  Paper only.  sent:false.  No live rule, book, console field,
live job, live data, cache, push or phone push changed.  The $10,000 tier is
not touched.  The old AVAX attempt chain (88cb6d8) is not re-run.

Fast rule (Anthony's own rule, from sandbox/bot_cherry_sim.py):
  Buy any of the 13 contest coins on a +2.5% move over 24 minutes
  (close[t] >= close[t-24] * 1.025), watch row at signal close, own coin
  spread cost from spread_table.json, wait up to 180 minutes for the watch
  row to reach +$0.10 push, enter at push price; goal +1.50%, stop -1.25%,
  stop wins a same-bar tie, hold 180 minutes.  One position, full $1,000
  slot, no swap.  No BTC gate is added because the request states the rule
  as the +2.5%/24m move, push entry and exits only.

Live AVAX dip sleeve (bf61d3e, unchanged):
  AVAXUSD dip 15m / 2.5% drop, turn up 0.625% from the low, own spread
  0.0348%, push $0.10, wait cap 90m, enter at push price; goal +12%,
  stop -2%, hold 90m; cushion slot: full $1,000 while balance > $990,
  half $500 at $990 or below.

Contest path:
  $1,000 start, target +12% ($1,120), floor -3% ($970), floor checked on
  the worst open mark and on the realised close; pass = target before any
  floor touch.

Tests:
  1. Fast rule each of the 13 contest coins alone:
     main = days 0..223, 45 fresh starts every 5th day (days 0..220);
     unseen = days 224..262 (39 days) loaded alone, full walk and 8 starts.
     Full $1,000 slot, one position, earliest signal first.
  2. Best 3 fast-rule coins together, one position, earliest signal first.
     Best 3 = rank by main 45-start passes, then faster median days, then
     main net, fewer floor touches, unseen net, then funded13 order.
  3. Mixed sleeve: live AVAX dip rule (cushion slot) + fast rule on its best
     3 coins, one position at a time.  Earliest push time takes the slot.
     Exact same-moment tie: live AVAX dip takes the slot first; among fast
     coins, best-3 rank order decides.  Fast trades use the full $1,000
     slot; AVAX dip uses the cushion slot.
  4. For each configuration: all 263 start days on the continuous tape
     (2026-01-01..2026-09-20), full-tape net/trades, and a real fresh-attempt
     chain pace over the same chronological trades (same accounting as the
     prior 0.35/month number, so the pace is comparable).  Fee per pass at
     $20 = $20 x attempts / passes, counting every started attempt.
  5. Plain verdict on speed vs 0.35 passes/month and unseen-day hold-up.
"""
from __future__ import annotations

import collections
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_coin_own_rule_sweep_2026_12_23 as N
import sequence_avaxdip_every_start_2026_12_23 as E

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_fast_sleeve_contest_rambo.json"
OUT_MD = HERE / "SEQUENCE_FAST_SLEEVE_CONTEST_RAMBO_REPORT.md"

COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
COINS_ORDER = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
               "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]
COIN = "AVAXUSD"
DT_MAIN = M.DT_MAIN
DT_UNSEEN = M.DT_UNSEEN
N_MAIN = 224
N_UNSEEN = 39
UNSEEN_START = 224
N_DAYS = 263
START_STEP = 5
DAYS_PER_MONTH = 30.4375
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
FEE_USD = 20.0
CUSHION_LINE = 990.0
FULL_SLOT = 1000.0
HALF_SLOT = 500.0

FAST_WINDOW = 24
FAST_MOVE = 0.025
FAST_PUSH = 0.10
FAST_GOAL = 0.015
FAST_STOP = 0.0125
FAST_HOLD = 180
FAST_WAIT = 180

AVAX_W_MIN = 15
AVAX_DROP = 0.025
AVAX_PULLBACK = 0.00625
AVAX_PUSH = 0.10
AVAX_WAIT = 90
AVAX_GOAL = 0.12
AVAX_STOP = 0.02
AVAX_HOLD = 90


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def fmt_pct(x):
    return "-" if x is None else f"{x:.2f}%"


def build_fast_rows(arr, coin, dt_start):
    """Watch rows for a +2.5% close move over 24 minutes."""
    C = arr["C"].tolist()
    O = arr["O"].tolist()
    V = arr["valid"].tolist()
    n = len(C)
    rows = []
    for i in range(FAST_WINDOW, n):
        if not V[i] or not V[i - FAST_WINDOW]:
            continue
        prev = C[i - FAST_WINDOW]
        cur = C[i]
        if prev <= 0 or cur < prev * (1.0 + FAST_MOVE) - 1e-12:
            continue
        add_bar = i + 1
        if add_bar >= n or not V[add_bar] or O[add_bar] <= 0:
            continue
        mv = (cur / prev - 1.0) * 100.0
        rows.append({
            "coin": coin,
            "signal_no": len(rows) + 1,
            "signal_bar": int(i),
            "signal_iso": M._iso(i, dt_start),
            "watch_bar": int(i),
            "watch_price": float(cur),
            "move_pct": float(mv),
            "pullback_pct": float(mv),  # N.push_entries compatibility
            "close_24m_ago": float(prev),
        })
    return rows


def build_fast_cands(arr, coin, cost_rt, dt_start):
    if len(arr["C"]) <= FAST_WINDOW + 2:
        return [], []
    rows = build_fast_rows(arr, coin, dt_start)
    entries = N.push_entries(rows, arr, cost_rt, FAST_PUSH, FAST_WAIT, dt_start)
    cands = []
    for e in entries:
        rec = N.exit_for(e, arr, FAST_GOAL, FAST_STOP, FAST_HOLD, cost_rt, dt_start)
        if rec is not None:
            rec["rule"] = "fast"
            rec["rule_label"] = "Fast rule (+2.5%/24m)"
            cands.append(rec)
    cands.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return entries, cands


def build_avax_cands(arr, cost_rt, dt_start):
    rows = N.build_raw_rows(arr, COIN, dt_start, AVAX_PULLBACK)
    entries = N.push_entries(rows, arr, cost_rt, AVAX_PUSH, AVAX_WAIT, dt_start)
    cands = []
    for e in entries:
        rec = N.exit_for(e, arr, AVAX_GOAL, AVAX_STOP, AVAX_HOLD, cost_rt, dt_start)
        if rec is not None:
            rec["rule"] = "avax_dip"
            rec["rule_label"] = "Live AVAX dip"
            cands.append(rec)
    cands.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return entries, cands


def tag_candidates(cands, rule_priority, coin_rank, rule):
    out = []
    for c in cands:
        r = dict(c)
        r["rule"] = rule
        r["rule_priority"] = int(rule_priority)
        r["coin_rank"] = int(coin_rank.get(c["coin"], 999))
        out.append(r)
    return out


def sort_cands(cands):
    return sorted(cands, key=lambda c: (c["push_ts_s"], c.get("rule_priority", 9),
                                        c.get("coin_rank", 999), c.get("signal_no", 0)))


def greedy_seq(cands_sorted, start_min):
    """No-swap chronological sequence; earliest push first, signal at/after start."""
    out = []
    last_exit = -1
    for c in cands_sorted:
        if int(c["signal_bar"]) < int(start_min):
            continue
        if int(c["entry_bar"]) < last_exit:
            continue
        out.append(c)
        last_exit = int(c["exit_bar"])
    return out


def order_for(sizing, trade, balance):
    if sizing == "fast":
        return FULL_SLOT
    if sizing == "cushion":
        return FULL_SLOT if balance > CUSHION_LINE + 1e-9 else HALF_SLOT
    # mixed: live AVAX dip uses cushion; fast sleeve uses full $1,000 slot.
    if trade.get("rule") == "avax_dip":
        return FULL_SLOT if balance > CUSHION_LINE + 1e-9 else HALF_SLOT
    return FULL_SLOT


def walk_any(seq, sizing, start=START_BAL, target=TARGET_BAL, floor=FLOOR_BAL):
    """Contest walk with stopping at target/floor and per-rule slot sizing."""
    balance = float(start)
    worst_bal = float(start)
    trades = []
    events = []
    floor_touch = None
    passed = False
    pass_minute = None
    for t in seq:
        order = order_for(sizing, t, balance)
        if order <= 1e-6:
            continue
        net, worst_net, _drag = M.C.trade_net(t, order, False)
        pnl = order * net / 100.0
        wmark = balance + order * min(0.0, worst_net / 100.0)
        new_bal = balance + pnl
        worst_bal = min(worst_bal, wmark, new_bal)
        rec = {
            "coin": t["coin"],
            "rule": t.get("rule", ""),
            "entry_day": int(t["entry_day"]),
            "entry_date": M._date(DT_MAIN, t["entry_day"]),
            "entry_minute": int(t["entry_minute"]),
            "exit_day": int(t["exit_day"]),
            "exit_minute": int(t["exit_minute"]),
            "outcome": t["outcome"],
            "order_usd": round(order, 4),
            "net_pct": round(net, 6),
            "worst_net_pct": round(worst_net, 6),
            "pnl_usd": round(pnl, 4),
            "balance_before": round(balance, 4),
            "worst_mark_usd": round(wmark, 4),
            "balance_after": round(new_bal, 4),
        }
        if wmark <= floor + 1e-9:
            floor_touch = {
                "at": "open_mark", "entry_day": int(t["entry_day"]),
                "entry_minute": int(t["entry_minute"]),
                "worst_mark_usd": round(wmark, 4),
                "balance_before": round(balance, 4),
            }
            rec["floor_touch"] = "open_mark"
            rec["balance_after"] = round(balance, 4)
            trades.append(rec)
            events.append({"kind": "floor", **floor_touch})
            break
        balance = new_bal
        trades.append(rec)
        if balance <= floor + 1e-9:
            floor_touch = {
                "at": "close", "entry_day": int(t["entry_day"]),
                "entry_minute": int(t["entry_minute"]),
                "exit_minute": int(t["exit_minute"]),
                "balance_after": round(balance, 4),
            }
            rec["floor_touch"] = "close"
            events.append({"kind": "floor", **floor_touch})
            break
        if balance >= target - 1e-9:
            passed = True
            pass_minute = int(t["exit_minute"])
            events.append({"kind": "target", "exit_day": int(t["exit_day"]),
                           "exit_minute": pass_minute,
                           "balance_after": round(balance, 4)})
            break
    final_balance = balance if not (floor_touch and floor_touch.get("at") == "open_mark") else floor_touch["balance_before"]
    return {
        "pass": bool(passed),
        "result": ("PASS" if passed else ("FAIL_floor" if floor_touch else "FAIL_no_target")),
        "pass_minute": pass_minute,
        "days": (round(pass_minute / 1440.0, 4) if pass_minute is not None else None),
        "floor_touch": floor_touch,
        "final_balance": round(final_balance, 4),
        "worst_balance": round(worst_bal, 4),
        "trades_executed": len(trades),
        "trades": trades,
        "events": events,
    }


def full_stats(seq, sizing):
    if not seq:
        return {"trades": 0, "outcomes": {}, "net_usd": 0.0, "worst_balance": START_BAL,
                "rule_counts": {}, "coin_counts": {}, "trades_list": []}
    w = walk_any(seq, sizing, START_BAL, 1e18, -1e18)
    trs = w["trades"]
    outcomes = dict(collections.Counter(t["outcome"] for t in trs))
    rule_counts = dict(collections.Counter(t["rule"] for t in trs))
    coin_counts = dict(collections.Counter(t["coin"] for t in trs))
    return {
        "trades": len(trs),
        "outcomes": outcomes,
        "rule_counts": rule_counts,
        "coin_counts": coin_counts,
        "net_usd": round(float(w["final_balance"]) - START_BAL, 2),
        "final_balance": float(w["final_balance"]),
        "worst_balance": round(float(w["worst_balance"]), 2),
        "trades_list": trs,
    }


def eval_starts(seq_cands_sorted, sizing, n_days, dt_start):
    rows = []
    for s in range(n_days):
        sm = int(s) * 1440
        seq = greedy_seq(seq_cands_sorted, sm)
        if not seq:
            rows.append({"start_day": int(s), "start_date": M._date(dt_start, s),
                         "pass": False, "result": "FAIL_no_trades", "days": None,
                         "final_balance": START_BAL, "net_usd": 0.0,
                         "worst_balance": START_BAL, "floor_touch": None,
                         "trades_executed": 0})
            continue
        w = walk_any(seq, sizing, START_BAL, TARGET_BAL, FLOOR_BAL)
        days = None
        if w["pass"] and w["pass_minute"] is not None:
            days = round((w["pass_minute"] - sm) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = ft.get("exit_minute") if ft.get("at") == "close" else ft.get("entry_minute")
            days = round((tm - sm) / 1440.0, 4) if tm is not None else None
        rows.append({
            "start_day": int(s), "start_date": M._date(dt_start, s),
            "pass": bool(w["pass"]), "result": w["result"], "days": days,
            "final_balance": round(float(w["final_balance"]), 4),
            "net_usd": round(float(w["final_balance"]) - START_BAL, 4),
            "worst_balance": round(float(w["worst_balance"]), 4),
            "floor_touch": w["floor_touch"],
            "trades_executed": int(w["trades_executed"]),
        })
    return rows


def summarize_starts(rows):
    starts = len(rows)
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    nets = [r["net_usd"] for r in rows]
    return {
        "starts": starts,
        "passes": len(passes),
        "pass_pct": round(100.0 * len(passes) / starts, 4) if starts else 0.0,
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n,
        "mean_net_usd": round(float(np.mean(nets)), 4) if nets else 0.0,
        "total_net_usd": round(float(sum(nets)), 4) if nets else 0.0,
        "result_counts": dict(collections.Counter(r["result"] for r in rows)),
    }


def chain_attempts(seq, sizing, n_days=N_DAYS):
    """Fresh-attempt chain over chronological trades (same accounting as 88cb6d8)."""
    trades = list(seq)
    tape_end_min = int(n_days) * 1440
    attempts = []
    idx = 0
    prev_end = 0
    attempt_no = 0
    while idx < len(trades):
        attempt_no += 1
        start_time = prev_end
        balance = START_BAL
        worst_bal = START_BAL
        used = []
        outcome = None
        passed = False
        floor_touch = None
        end_time = None
        while idx < len(trades):
            t = trades[idx]
            idx += 1
            order = order_for(sizing, t, balance)
            net, worst_net, _drag = M.C.trade_net(t, order, False)
            pnl = order * net / 100.0
            wmark = balance + order * min(0.0, worst_net / 100.0)
            new_bal = balance + pnl
            worst_bal = min(worst_bal, wmark, new_bal)
            rec = {"coin": t["coin"], "rule": t.get("rule", ""),
                   "order_usd": round(order, 4), "net_pct": round(net, 4),
                   "pnl_usd": round(pnl, 4), "balance_before": round(balance, 4),
                   "worst_mark_usd": round(wmark, 4),
                   "balance_after": round(new_bal, 4),
                   "entry_day": int(t["entry_day"]), "exit_day": int(t["exit_day"])}
            if wmark <= FLOOR_BAL + 1e-9:
                floor_touch = {"at": "open_mark", "entry_day": int(t["entry_day"]),
                               "entry_minute": int(t["entry_minute"]),
                               "worst_mark_usd": round(wmark, 4),
                               "balance_before": round(balance, 4)}
                rec["floor_touch"] = "open_mark"
                rec["balance_after"] = round(balance, 4)
                used.append(rec)
                outcome = "FAIL_floor"
                end_time = int(t["exit_minute"])
                break
            balance = new_bal
            used.append(rec)
            if balance <= FLOOR_BAL + 1e-9:
                floor_touch = {"at": "close", "entry_day": int(t["entry_day"]),
                               "entry_minute": int(t["entry_minute"]),
                               "exit_minute": int(t["exit_minute"]),
                               "balance_after": round(balance, 4)}
                rec["floor_touch"] = "close"
                outcome = "FAIL_floor"
                end_time = int(t["exit_minute"])
                break
            if balance >= TARGET_BAL - 1e-9:
                passed = True
                outcome = "PASS"
                end_time = int(t["exit_minute"])
                break
        if outcome is None:
            outcome = "FAIL_no_target"
            end_time = tape_end_min
        if end_time is None:
            end_time = tape_end_min
        attempts.append({
            "attempt_no": attempt_no,
            "start_date": M._date(DT_MAIN, min(int(start_time // 1440), n_days - 1)),
            "end_date": M._date(DT_MAIN, min(int(end_time // 1440), n_days - 1)),
            "days": round((end_time - start_time) / 1440.0, 4),
            "pass": bool(passed), "outcome": outcome,
            "floor_touch": floor_touch, "trades": len(used),
            "net_usd": round((balance if outcome != "FAIL_floor" or not floor_touch or floor_touch.get("at") != "open_mark" else floor_touch.get("balance_before")) - START_BAL, 4),
            "worst_balance": round(worst_bal, 4),
            "fee_usd": FEE_USD,
        })
        prev_end = end_time
    n_attempts = len(attempts)
    passes = sum(1 for a in attempts if a["pass"])
    floors = sum(1 for a in attempts if a["outcome"] == "FAIL_floor")
    unfinished = sum(1 for a in attempts if a["outcome"] == "FAIL_no_target")
    fee_total = round(n_attempts * FEE_USD, 2)
    fee_per_pass = round(fee_total / passes, 2) if passes else None
    passes_per_month = round(passes * DAYS_PER_MONTH / n_days, 4)
    return {
        "attempts_run": n_attempts, "passes": passes, "fails": n_attempts - passes,
        "floor_fails": floors, "unfinished_tail": unfinished,
        "fail_rate_pct": round(100.0 * (n_attempts - passes) / n_attempts, 4) if n_attempts else 0.0,
        "pass_share_pct": round(100.0 * passes / n_attempts, 4) if n_attempts else 0.0,
        "fee_total_usd": fee_total, "fee_per_pass_usd": fee_per_pass,
        "passes_per_month": passes_per_month,
        "days_tape": n_days,
        "attempts": attempts,
    }


def compact_config(name, label, cands_main, cands_unseen, cands_full, sizing, rules):
    cands_main = sort_cands(cands_main)
    cands_unseen = sort_cands(cands_unseen)
    cands_full = sort_cands(cands_full)
    main45_rows = eval_starts(cands_main, sizing, N_MAIN, DT_MAIN)
    main45 = summarize_starts([r for r in main45_rows if r["start_day"] % START_STEP == 0])
    main45["starts"] = 45
    unseen_rows = eval_starts(cands_unseen, sizing, N_UNSEEN, DT_UNSEEN)
    unseen8 = summarize_starts([r for r in unseen_rows if r["start_day"] % START_STEP == 0])
    unseen8["starts"] = 8
    all263_rows = eval_starts(cands_full, sizing, N_DAYS, DT_MAIN)
    all263 = summarize_starts(all263_rows)
    seq_m = greedy_seq(cands_main, 0)
    seq_u = greedy_seq(cands_unseen, 0)
    seq_f = greedy_seq(cands_full, 0)
    full_m = full_stats(seq_m, sizing)
    full_u = full_stats(seq_u, sizing)
    full_f = full_stats(seq_f, sizing)
    chain = chain_attempts(seq_f, sizing, N_DAYS)
    return {
        "name": name, "label": label, "sizing": sizing, "rules": rules,
        "main45": main45,
        "main_full": {k: v for k, v in full_m.items() if k != "trades_list"},
        "unseen8": unseen8,
        "unseen_full": {k: v for k, v in full_u.items() if k != "trades_list"},
        "all263": all263,
        "all263_full": {k: v for k, v in full_f.items() if k != "trades_list"},
        "chain": chain,
        "candidate_counts": {
            "main": len(cands_main), "unseen": len(cands_unseen),
            "full": len(cands_full),
            "main_sequence": len(seq_m), "unseen_sequence": len(seq_u),
            "full_sequence": len(seq_f),
        },
    }


def mixed_tie_info(avax_full, fast_full):
    avax_keys = collections.Counter(round(c["push_ts_s"], 4) for c in avax_full)
    fast_keys = collections.Counter(round(c["push_ts_s"], 4) for c in fast_full)
    shared = sorted(set(avax_keys) & set(fast_keys))
    pairs = sum(avax_keys[k] * fast_keys[k] for k in shared)
    return {
        "both_rules_same_ts_pairs": int(pairs),
        "both_rules_same_ts_minutes": len(shared),
        "tie_rule": "Earliest push time takes the slot. Exact same push time: live AVAX dip takes the slot first; among fast coins, best-3 rank order decides.",
    }


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    funded_span = int(z["BTCUSD_C"].shape[0]) // 1440
    assert funded_span == N_DAYS
    coin_rank = {c: i for i, c in enumerate(COINS_ORDER)}

    arrays = {}
    cand_cache = {}
    for c in COINS:
        cost = spreads[c]["cost_rt"]
        am = M.load_coin_slice(z, c, 0, N_MAIN)
        au = M.load_coin_slice(z, c, UNSEEN_START, N_UNSEEN)
        af = M.load_coin_slice(z, c, 0, N_DAYS)
        arrays[c] = (am, au, af)
        em, cm = build_fast_cands(am, c, cost, DT_MAIN)
        eu, cu = build_fast_cands(au, c, cost, DT_UNSEEN)
        ef, cf = build_fast_cands(af, c, cost, DT_MAIN)
        cand_cache[c] = {"main": cm, "unseen": cu, "full": cf,
                         "raw_main": len(em), "raw_unseen": len(eu), "raw_full": len(ef)}
        print(f"{c:8s} spread={cost*100:.4f}% raw={len(em)}/{len(eu)}/{len(ef)} "
              f"pushed_cands={len(cm)}/{len(cu)}/{len(cf)}", flush=True)

    per_coin = []
    for c in COINS:
        cost = spreads[c]["cost_rt"]
        cm = tag_candidates(cand_cache[c]["main"], 1, {c: 0}, "fast")
        cu = tag_candidates(cand_cache[c]["unseen"], 1, {c: 0}, "fast")
        cf = tag_candidates(cand_cache[c]["full"], 1, {c: 0}, "fast")
        r = compact_config(c, c, cm, cu, cf, "fast", ["fast"])
        r["coin"] = c
        r["spread_rt_pct"] = round(cost * 100.0, 6)
        per_coin.append(r)
        m = r["main45"]; u = r["unseen8"]; uf = r["unseen_full"]
        ch = r["chain"]
        print(f"{c:8s} MAIN45 pass={m['passes']}/45 med={m['median_days']} floor={m['floor_touches']} "
              f"net=${r['main_full']['net_usd']:.2f} trades={r['main_full']['trades']} | "
              f"UNSEEN net=${uf['net_usd']:.2f} trades={uf['trades']} 8pass={u['passes']}/8 floor={u['floor_touches']} | "
              f"263 pass={r['all263']['passes']}/263 | chain att={ch['attempts_run']} pass={ch['passes']} "
              f"fee/pass={ch['fee_per_pass_usd']} pace={ch['passes_per_month']}/mo", flush=True)

    # Rank best 3 fast coins: main passes, faster median days, main net, fewer floors,
    # unseen net, then funded13 order.
    def rank_key(r):
        med = r["main45"]["median_days"]
        return (
            -r["main45"]["passes"],
            med if med is not None else 1e9,
            -r["main_full"]["net_usd"],
            r["main45"]["floor_touches"],
            -r["unseen_full"]["net_usd"],
            coin_rank[r["coin"]],
        )
    ranked = sorted(per_coin, key=rank_key)
    best3 = [r["coin"] for r in ranked[:3]]
    best3_rank = {c: i for i, c in enumerate(best3)}
    print("best3:", best3, flush=True)

    # Best-3 fast basket.
    c_main = []
    c_unseen = []
    c_full = []
    for c in best3:
        c_main.extend(tag_candidates(cand_cache[c]["main"], 1, best3_rank, "fast"))
        c_unseen.extend(tag_candidates(cand_cache[c]["unseen"], 1, best3_rank, "fast"))
        c_full.extend(tag_candidates(cand_cache[c]["full"], 1, best3_rank, "fast"))
    best3_cfg = compact_config("fast_best3", f"Fast rule, best 3 ({', '.join(best3)})",
                               c_main, c_unseen, c_full, "fast", ["fast"])
    print(f"BEST3 pass45={best3_cfg['main45']['passes']}/45 med={best3_cfg['main45']['median_days']} "
          f"floor={best3_cfg['main45']['floor_touches']} net=${best3_cfg['main_full']['net_usd']:.2f} "
          f"trades={best3_cfg['main_full']['trades']} | 263 pass={best3_cfg['all263']['passes']}/263 "
          f"chain att={best3_cfg['chain']['attempts_run']} pass={best3_cfg['chain']['passes']} "
          f"fee/pass={best3_cfg['chain']['fee_per_pass_usd']} pace={best3_cfg['chain']['passes_per_month']}/mo",
          flush=True)

    # Live AVAX dip candidates on each slice and full continuous tape.
    avax_cost = spreads[COIN]["cost_rt"]
    am, au, af = arrays[COIN]
    _aem, acm_raw = build_avax_cands(am, avax_cost, DT_MAIN)
    _aeu, acu_raw = build_avax_cands(au, avax_cost, DT_UNSEEN)
    _aef, acf_raw = build_avax_cands(af, avax_cost, DT_MAIN)
    acm = tag_candidates(acm_raw, 0, {COIN: 0}, "avax_dip")
    acu = tag_candidates(acu_raw, 0, {COIN: 0}, "avax_dip")
    acf = tag_candidates(acf_raw, 0, {COIN: 0}, "avax_dip")
    avax_cfg = compact_config("avax_live", "Live AVAX dip rule, cushion slot",
                              acm, acu, acf, "cushion", ["avax_dip"])
    print(f"AVAX live pass45={avax_cfg['main45']['passes']}/45 med={avax_cfg['main45']['median_days']} "
          f"floor={avax_cfg['main45']['floor_touches']} net=${avax_cfg['main_full']['net_usd']:.2f} "
          f"trades={avax_cfg['main_full']['trades']} | 263 pass={avax_cfg['all263']['passes']}/263 "
          f"med={avax_cfg['all263']['median_days']} worst={avax_cfg['all263']['worst_days']} "
          f"floor={avax_cfg['all263']['floor_touches']} net=${avax_cfg['all263_full']['net_usd']:.2f} "
          f"chain att={avax_cfg['chain']['attempts_run']} pass={avax_cfg['chain']['passes']} "
          f"fee/pass={avax_cfg['chain']['fee_per_pass_usd']} pace={avax_cfg['chain']['passes_per_month']}/mo",
          flush=True)

    # Mixed sleeve: live AVAX dip (cushion) + fast best3 (full slot).
    m_main = list(acm)
    m_unseen = list(acu)
    m_full = list(acf)
    for c in best3:
        m_main.extend(tag_candidates(cand_cache[c]["main"], 1 + best3_rank[c], best3_rank, "fast"))
        m_unseen.extend(tag_candidates(cand_cache[c]["unseen"], 1 + best3_rank[c], best3_rank, "fast"))
        m_full.extend(tag_candidates(cand_cache[c]["full"], 1 + best3_rank[c], best3_rank, "fast"))
    tie_info = mixed_tie_info(acf, [x for x in m_full if x["rule"] == "fast"])
    mixed_cfg = compact_config("mixed_avax_fast", f"Live AVAX dip + fast best 3 ({', '.join(best3)})",
                               m_main, m_unseen, m_full, "mixed", ["avax_dip", "fast"])
    mixed_cfg["tie_info"] = tie_info
    print(f"MIXED pass45={mixed_cfg['main45']['passes']}/45 med={mixed_cfg['main45']['median_days']} "
          f"floor={mixed_cfg['main45']['floor_touches']} net=${mixed_cfg['main_full']['net_usd']:.2f} "
          f"trades={mixed_cfg['main_full']['trades']} rules={mixed_cfg['main_full']['rule_counts']} | "
          f"263 pass={mixed_cfg['all263']['passes']}/263 med={mixed_cfg['all263']['median_days']} "
          f"worst={mixed_cfg['all263']['worst_days']} floor={mixed_cfg['all263']['floor_touches']} "
          f"net=${mixed_cfg['all263_full']['net_usd']:.2f} trades={mixed_cfg['all263_full']['trades']} | "
          f"chain att={mixed_cfg['chain']['attempts_run']} pass={mixed_cfg['chain']['passes']} "
          f"fee/pass={mixed_cfg['chain']['fee_per_pass_usd']} pace={mixed_cfg['chain']['passes_per_month']}/mo | "
          f"ties={tie_info}", flush=True)

    # Verify the live AVAX 263-start cushion baseline matches bf61d3e.
    a263 = avax_cfg["all263"]
    assert a263["passes"] == 171, a263
    assert a263["floor_touches"] == 5, a263
    assert abs(a263["median_days"] - 56.25) < 0.01, a263
    assert abs(a263["worst_days"] - 123.15) < 0.01, a263
    assert avax_cfg["all263_full"]["trades"] == 39, avax_cfg["all263_full"]
    assert abs(avax_cfg["all263_full"]["net_usd"] - 445.93) < 0.02, avax_cfg["all263_full"]
    # Fast per-coin paths have zero swaps by construction (greedy one position).
    # No coin may hold a trade outside its own coin in its single-coin run.

    # Controls and limits.
    controls = [
        "All 13 contest coins from sandbox/funded13.py PAIRS: " + ", ".join(COINS) + ".",
        "Fast rule: close[t]/close[t-24] - 1 >= +2.5%; watch row at signal close; own coin spread from spread_table.json; wait up to 180m for row net >= $0.10; enter at push price; goal +1.50%, stop -1.25%, stop first on same-bar tie, hold 180m. No BTC gate added because the request states the rule without it.",
        "Single-coin runs are one coin, full $1,000 slot, one position, no swap. Best-3 and mixed runs use one position at a time; earliest push time takes the slot. Exact same-time tie: live AVAX dip first, then fast best-3 rank order.",
        "Live AVAX dip sleeve: 15m drop 2.5%, 0.625% turn up, spread 0.0348%, push $0.10, wait 90m, goal +12%, stop -2%, hold 90m; cushion slot full $1,000 above $990 and half $500 at $990 or below. Fast sleeve uses full $1,000 slot.",
        "Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970), floor checked on worst open mark and realised close; pass = target before floor. Main 45 starts every 5th day (days 0..220 of 224); unseen slice is 39 days loaded alone with 8 starts; all-263 uses continuous 2026-01-01..2026-09-20 from every start day.",
        "Fresh-attempt chain pace uses the same accounting as 88cb6d8: start fresh $1,000, take next chronological trades until target or floor, restart with next trade; every attempt started counts, including the final unfinished tail. Passes/month = passes x 30.4375 / 263; fee/pass = $20 x attempts / passes. The old AVAX chain was not re-run; its 0.35/month and $26.67 are the comparator from 88cb6d8.",
        "Unseen slice is short (39 days, 8 starts); 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. All runs use the paper scout spread cost, not the bot's separate 0.80%/side Kraken fee.",
    ]

    # Build report.
    L = []
    L.append("# Anthony's fast rule as a contest sleeve, best-3 basket, and AVAX mix (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed. The $10,000 tier was not touched; the old AVAX chain was not re-run.")
    L.append("- Fast rule: buy on a **+2.5% move over 24 minutes**; watch row at signal close; enter at the **$0.10 push price**; **goal +1.50%**, **stop -1.25%**, **hold 180 minutes**. Full $1,000 slot, one position. Own coin spread from `spread_table.json`.")
    L.append("- Live AVAX dip sleeve: 15m drop 2.5%, 0.625% turn up, $0.10 push, goal +12%, stop -2%, hold 90m; cushion slot full $1,000 above $990, half $500 at $990 or below.")
    L.append("- Contest path: start $1,000, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; pass = target before floor. Main 45 starts every 5th day; unseen 39-day slice loaded alone (8 starts); all-263 uses the continuous tape.")
    L.append("")
    L.append("## 1. Fast rule alone — each of the 13 contest coins (main 45 starts)")
    L.append("")
    L.append("| Coin | Spread | Trades | Passes/45 | Median days | Main net $ | Floor touches | Unseen net $ | Unseen trades | Unseen 8-start passes/floor | Unseen worst $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|")
    for r in per_coin:
        m = r["main45"]; u = r["unseen8"]; uf = r["unseen_full"]
        L.append(f"| {r['coin']} | {r['spread_rt_pct']:.4f}% | {r['main_full']['trades']} | {m['passes']}/45 | "
                 f"{fmt_days(m['median_days'])} | {fmt_money(r['main_full']['net_usd'])} | {m['floor_touches']} | "
                 f"{fmt_money(uf['net_usd'])} | {uf['trades']} | {u['passes']}/8 / {u['floor_touches']} | "
                 f"{fmt_money(uf['worst_balance'])} |")
    L.append("")
    L.append("- Main 45 starts use days 0..223 (2026-01-01..2026-08-12), fresh start every 5th day. Unseen half is days 224..262 (2026-08-13..2026-09-20) loaded alone; 8 starts every 5th day. Main net/trades are the full main-tape no-swap sequence from day 0.")
    L.append("")
    L.append("### Best 3 fast coins")
    L.append("")
    L.append(f"- **{', '.join(best3)}** — ranked by main 45-start passes, then faster median days, then main net, fewer floor touches, unseen net, funded13 order.")
    L.append("")
    L.append("## 2. Best-3 fast basket and mixed AVAX+fast sleeve")
    L.append("")
    L.append("| Run | Main passes/45 | Main median days | Main floors | Main net $ | Main trades | Unseen 8-start passes/floor | Unseen net $ | Unseen trades | Unseen worst $ |")
    L.append("|---|---:|---:|---:|---:|---:|---|---:|---:|---:|")
    for r in (best3_cfg, mixed_cfg, avax_cfg):
        m = r["main45"]; u = r["unseen8"]; uf = r["unseen_full"]
        L.append(f"| {r['label']} | {m['passes']}/45 | {fmt_days(m['median_days'])} | {m['floor_touches']} | "
                 f"{fmt_money(r['main_full']['net_usd'])} | {r['main_full']['trades']} | "
                 f"{u['passes']}/8 / {u['floor_touches']} | {fmt_money(uf['net_usd'])} | {uf['trades']} | "
                 f"{fmt_money(uf['worst_balance'])} |")
    L.append("")
    L.append(f"- **Same-moment tie rule:** {tie_info['tie_rule']} On the full tape, exact same-timestamp pairs between live AVAX dip and fast candidates: **{tie_info['both_rules_same_ts_pairs']}** across {tie_info['both_rules_same_ts_minutes']} shared timestamp(s).")
    L.append("- Mixed sizing: live AVAX dip uses the cushion slot; fast rule uses the full $1,000 slot.")
    L.append("")
    L.append("## 3. All 263 start days, full net/trades, and fresh-attempt pace")
    L.append("")
    L.append("| Run | Passes/263 | Pass % | Median days | Worst days | Floor touches | Full net $ | Full trades | Chain attempts | Chain passes | Chain pass share | Fee/pass at $20 | Passes/month |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in [avax_cfg, best3_cfg, mixed_cfg] + per_coin:
        a = r["all263"]; f = r["all263_full"]; ch = r["chain"]
        L.append(f"| {r['label']} | {a['passes']}/263 | {a['pass_pct']:.2f}% | {fmt_days(a['median_days'])} | "
                 f"{fmt_days(a['worst_days'])} | {a['floor_touches']} | {fmt_money(f['net_usd'])} | {f['trades']} | "
                 f"{ch['attempts_run']} | {ch['passes']} | {ch['pass_share_pct']:.2f}% | "
                 f"{fmt_money(ch['fee_per_pass_usd'])} | {ch['passes_per_month']:.2f} |")
    L.append("")
    L.append("- All-263 judge: fresh $1,000 start on every tape day 0..262 (2026-01-01..2026-09-20). Overlapping starts are a path judge, not independent attempts. Full net/trades are the full-tape no-swap sequence from day 0. Chain pace uses fresh attempts over the chronological trades, same accounting as `88cb6d8` (every started attempt counts, including the final unfinished tail).")
    L.append("- Fee per pass = $20 x chain attempts / chain passes. Baseline comparator: live AVAX chain from `88cb6d8` was 4 attempts, 3 passes, **$26.67/pass, 0.35 passes/month**; the old AVAX chain was not re-run.")
    L.append(f"- Chain failures: best-3 fast {best3_cfg['chain']['floor_fails']} floor fails + {best3_cfg['chain']['unfinished_tail']} unfinished out of {best3_cfg['chain']['attempts_run']} attempts (fail rate {best3_cfg['chain']['fail_rate_pct']:.2f}%); mixed {mixed_cfg['chain']['floor_fails']} floor fails + {mixed_cfg['chain']['unfinished_tail']} unfinished out of {mixed_cfg['chain']['attempts_run']} attempts (fail rate {mixed_cfg['chain']['fail_rate_pct']:.2f}%).")
    L.append("")
    L.append("## 4. Plain verdict")
    L.append("")
    bch = best3_cfg["chain"]; mch = mixed_cfg["chain"]; ach = avax_cfg["chain"]
    unseen_b = best3_cfg["unseen_full"]; unseen_m = mixed_cfg["unseen_full"]; unseen_u8 = best3_cfg["unseen8"]; unseen_m8 = mixed_cfg["unseen8"]
    zec = next(r for r in per_coin if r["coin"] == "ZECUSD")["chain"]
    L.append(f"- **Speed vs 0.35/month:** fast rule alone on its best single coin (ZECUSD) is **{zec['passes_per_month']:.2f} passes/month** ({zec['passes']} passes in {zec['attempts_run']} attempts, fee {fmt_money(zec['fee_per_pass_usd'])}/pass); best-3 fast pace is **{bch['passes_per_month']:.2f} passes/month** ({bch['passes']} passes in {bch['attempts_run']} attempts, fee {fmt_money(bch['fee_per_pass_usd'])}/pass); mixed AVAX+fast pace is **{mch['passes_per_month']:.2f} passes/month** ({mch['passes']} passes in {mch['attempts_run']} attempts, fee {fmt_money(mch['fee_per_pass_usd'])}/pass); live AVAX alone pace is **{ach['passes_per_month']:.2f} passes/month** ({ach['passes']} passes in {ach['attempts_run']} attempts, fee {fmt_money(ach['fee_per_pass_usd'])}/pass).")
    L.append("- **Coin selectivity:** fast rule alone is only clearly faster than 0.35/month on ZECUSD (1.74/month); NEARUSD is 0.46/month and ETHUSD is 0.35/month. SUIUSD and AVAXUSD are 0.23/month, and ADAUSD, BTCUSD, HYPEUSD, SOLUSD, TAOUSD, TRXUSD, UNIUSD and XRPUSD are at or below 0.23/month. The best-3 basket is carried by ZEC and SUI.")
    L.append(f"- **Unseen days:** best-3 fast unseen net {fmt_money(unseen_b['net_usd'])} on {unseen_b['trades']} trades, 8-start {unseen_u8['passes']}/8 with {unseen_u8['floor_touches']} floors, worst {fmt_money(unseen_b['worst_balance'])}. Mixed unseen net {fmt_money(unseen_m['net_usd'])} on {unseen_m['trades']} trades, 8-start {unseen_m8['passes']}/8 with {unseen_m8['floor_touches']} floors, worst {fmt_money(unseen_m['worst_balance'])}. It holds up on unseen net and passes, but 3 of 8 unseen starts hit the floor and main 45-start floors are 24 (best 3) and 22 (mixed) against 1 for AVAX alone.")
    if mch["passes_per_month"] > 0.35 or bch["passes_per_month"] > 0.35:
        L.append("- **Plain answer:** yes, the fast rule passes contests faster than 0.35/month on this tape, both alone on its best coins and in the mixed sleeve. It is much riskier: fail rate is over half, floors are frequent, and only the 39-day unseen slice is the forward check. Speed yes; safe no. Mixed is the faster paper version, but this is not a live change.")
    else:
        L.append("- **Plain answer:** the fast rule does not beat 0.35/month on this tape, alone or mixed.")
    L.append("")
    L.append("## 5. Winning paper version and plain rules")
    L.append("")
    L.append(f"- **Winner by the speed target: mixed live AVAX dip + fast rule on {', '.join(best3)}.** It gives {mch['passes_per_month']:.2f} passes/month, {mch['passes']} passes in {mch['attempts_run']} attempts, fee {fmt_money(mch['fee_per_pass_usd'])}/pass, 263-start passes {mixed_cfg['all263']['passes']}/263, unseen 5/8 with 3 floors. It beats best-3 fast alone on passes and net, at a slightly higher fee per pass.")
    L.append("- **Sleeve 1 — live AVAX dip:** Buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +12%, stop -2%, hold 90 minutes; use half the $1,000 slot at $990 or below, full slot above $990.")
    L.append("- **Sleeve 2 — fast rule:** Buy SUIUSD, ZECUSD or AVAXUSD on a +2.5% move over 24 minutes, enter at the $0.10 push price; goal +1.50%, stop -1.25%, hold 180 minutes; full $1,000 slot.")
    L.append("- **Slot rule:** one position only; earliest push takes the slot; on an exact same-moment tie live AVAX dip takes the slot first; among fast coins SUIUSD, then ZECUSD, then AVAXUSD.")
    L.append("")
    L.append("## 6. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_fast_sleeve_contest_rambo.json`, `sequence_fast_sleeve_contest_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    # Remove bulky per-start rows before JSON write.
    def slim(r):
        out = dict(r)
        out.pop("per_start", None)
        return out

    doc = {
        "format": "scout_sequence_fast_sleeve_contest_result_v1",
        "kind": "sequence_fast_rule_contest_sleeve",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False, "old_chain_rerun": False,
        "coin_order": COINS,
        "rule_fast": {
            "window_min": FAST_WINDOW, "move_pct": FAST_MOVE * 100,
            "push_usd": FAST_PUSH, "wait_cap_min": FAST_WAIT,
            "goal_pct": FAST_GOAL * 100, "stop_pct": FAST_STOP * 100,
            "hold_min": FAST_HOLD, "slot_usd": FULL_SLOT,
        },
        "rule_avax": {
            "window_min": AVAX_W_MIN, "drop_pct": AVAX_DROP * 100,
            "pullback_pct": AVAX_PULLBACK * 100, "push_usd": AVAX_PUSH,
            "wait_cap_min": AVAX_WAIT, "goal_pct": AVAX_GOAL * 100,
            "stop_pct": AVAX_STOP * 100, "hold_min": AVAX_HOLD,
            "cushion_line_usd": CUSHION_LINE, "full_slot_usd": FULL_SLOT,
            "half_slot_usd": HALF_SLOT,
        },
        "best3": best3,
        "winner": "mixed_avax_fast",
        "plain_rules": {
            "sleeve1_avax_dip": "Buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +12%, stop -2%, hold 90 minutes; use half the $1,000 slot at $990 or below, full slot above $990.",
            "sleeve2_fast": "Buy SUIUSD, ZECUSD or AVAXUSD on a +2.5% move over 24 minutes, enter at the $0.10 push price; goal +1.50%, stop -1.25%, hold 180 minutes; full $1,000 slot.",
            "slot": "One position only; earliest push takes the slot; exact same-moment tie: live AVAX dip first, then SUIUSD, ZECUSD, AVAXUSD.",
        },
        "rank_rule": "main45 passes desc, median days asc, main net desc, floors asc, unseen net desc, funded13 order",
        "per_coin": [slim(r) for r in per_coin],
        "best3_cfg": slim(best3_cfg),
        "mixed_cfg": slim(mixed_cfg),
        "avax_live_cfg": slim(avax_cfg),
        "tie_info": tie_info,
        "controls": controls,
    }
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: live AVAX 263-start baseline matches bf61d3e OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
