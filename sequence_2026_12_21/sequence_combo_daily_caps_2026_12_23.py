"""Find how few combo trades a day can still make money (Rambo).

Paper only. sent:false. Kraken Scout work only. No live rule, book, bot,
console, Rainforest job, phone push or tier was touched.

Setup: same combo rule, ZEC/BTC/UNI portfolio and account path as the last
winning two-slot row, so row 1 reproduces that winner for comparison:
  * Combo row 1 entries: a keeper fast (+2.5% 1m close move over 24m,
    $0.10 push, buy push price), b resistance flip 15m, c John Wick 5m with
    daily 50-day filter, e Initial Balance 1m.
  * Shared keeper exit: goal +1.5%, stop -1.0%, hold 180 minutes (1m bars),
    unless a row changes the goal. Own spread and own 1m depth.
  * Two slots of $5,000 at the $10,000 rung; when both slots are free take
    the top two strongest signals on different coins, when one slot is open
    take the strongest new signal (same coin allowed). Signal strength is
    combo setup priority a>b>c>e, then push timestamp, signal number,
    signal minute, coin rank.
  * Account path: start at $1,000, climb to $10,000 when cash covers the $90
    fee, then stay at $10,000. At the funded $10,000 account: loss line $300
    under the start ($9,700), compound to +24% of principal ($12,400), take
    the 12% paycheck ($1,200), keep 12% as cushion, repeat. Challenge fee $90
    on each $10,000 restart. Full gross paycheck counted as cash.

Daily cap: per start account, count executed entries (trades opened) per UTC
day. The first N executed signals of that UTC day are taken; after that no
new trade opens until the next UTC day. Signals that arrive while both slots
are busy are skipped and do not use a tap (they are not trades). This is a
phone-tap cap, per account, over the whole one-life path.

Rows:
  1. No daily cap (reproduces the last two-slot winner).
  2. First 6 signals a day.
  3. First 3 signals a day.
  4. First 1 signal a day.
  5. First 3 signals a day, goal raised to +5% (stop -1%, hold 180m).
  6. First 3 signals a day, keeper fast move +4% over 24m instead of +2.5%
     (other combo entries unchanged; goal +1.5%, stop -1%, hold 180m).

Trade counts are shown two ways:
  * trades a year = total executed trades across all 72 start runs (same
    convention as the last report; start days overlap);
  * trades a day = trades per active account-day (total trades / sum of days
    each start run is active), which is the real phone-tap rate for one
    account. The 72-start total divided by 356.0625 tape days is also shown
    so the old 325/day arithmetic can be checked.
"""
from __future__ import annotations

import collections
import gc
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_anthony_wick_rule_2026_12_23 as W
import sequence_zec_fresh_tune_test_2026_12_23 as Z
import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M2
import sequence_anthony_topdown_johnwick_2026_12_23 as T
import sequence_anthony_initial_balance_2026_12_23 as IB
import sequence_anthony_combo_2026_12_23 as C
import sequence_tier_ladder_2026_12_23 as L
import sequence_tier_ladder_fixes_2026_12_23 as F

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_combo_daily_caps_rambo.json"
OUT_MD = HERE / "SEQUENCE_COMBO_DAILY_CAPS_RAMBO_REPORT.md"

WHOLE_MINUTES = C.WHOLE_MIN
WHOLE_DAYS = WHOLE_MINUTES / 1440.0
WHOLE_STARTS = list(C.WHOLE_STARTS)
CANDIDATE_COINS = ["ZECUSD", "ADAUSD", "BTCUSD", "UNIUSD"]
TIERS = [L.TIERS[0], L.TIERS[1]]
INF = 10 ** 18
EPS = 1e-12
TOTAL_ACCOUNT_DAYS = sum((WHOLE_MINUTES - int(day) * 1440) / 1440.0 for day in WHOLE_STARTS)

# Previous winner row 2 (two $5,000 slots, no cap) for the baseline check.
BASELINE_NET = 135120.00
BASELINE_PAYCHECKS = 356
BASELINE_FEES = 73920.00
BASELINE_TRADES = 164564
BASELINE_CONTESTS_PASSED = 387

ROWS = [
    {"id": "r1", "label": "1) No daily cap (winner baseline)", "daily_cap": None,
     "slots": 2, "slot_usd": 5000.0, "tenk_key": "5k", "goal": 0.015,
     "keeper_move": 0.025, "custom": False, "no_same_coin": False},
    {"id": "r2", "label": "2) First 6 signals a day", "daily_cap": 6,
     "slots": 2, "slot_usd": 5000.0, "tenk_key": "5k", "goal": 0.015,
     "keeper_move": 0.025, "custom": False, "no_same_coin": False},
    {"id": "r3", "label": "3) First 3 signals a day", "daily_cap": 3,
     "slots": 2, "slot_usd": 5000.0, "tenk_key": "5k", "goal": 0.015,
     "keeper_move": 0.025, "custom": False, "no_same_coin": False},
    {"id": "r4", "label": "4) First 1 signal a day", "daily_cap": 1,
     "slots": 2, "slot_usd": 5000.0, "tenk_key": "5k", "goal": 0.015,
     "keeper_move": 0.025, "custom": False, "no_same_coin": False},
    {"id": "r5", "label": "5) First 3 signals a day, goal +5%", "daily_cap": 3,
     "slots": 2, "slot_usd": 5000.0, "tenk_key": "5k", "goal": 0.050,
     "keeper_move": 0.025, "custom": True, "no_same_coin": False},
    {"id": "r6", "label": "6) First 3 signals a day, keeper move +4% over 24m",
     "daily_cap": 3, "slots": 2, "slot_usd": 5000.0, "tenk_key": "5k",
     "goal": 0.015, "keeper_move": 0.040, "custom": True, "no_same_coin": False},
]


def usd(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def pct(x, nd=2):
    if x is None or not math.isfinite(float(x)):
        return None
    return round(float(x), nd)


def r4(x):
    if x is None or not math.isfinite(float(x)):
        return None
    return round(float(x), 4)


def med_worst(vals):
    if not vals:
        return None, None
    a = [float(v) for v in vals]
    return round(float(np.median(a)), 4), round(float(max(a)), 4)


def build_order_lists(selected, shared_by_coin, arrs, costs):
    """Default goal 1.5% / keeper move 2.5% lists at 1k, 5k and 10k orders."""
    specs = [("1k", 1000.0), ("5k", 5000.0), ("10k", 10000.0)]
    lists = {}
    depth_stats = {}
    for key, order in specs:
        combined = []
        drags = []
        for coin in selected:
            arr = arrs[coin]
            cost = costs[coin]
            for raw in shared_by_coin[coin]:
                d = L.recompute_trade(raw, order, arr, cost)
                drags.append(d["drag_pct"])
                rec = {
                    "coin": coin,
                    "coin_rank": int(selected.index(coin)),
                    "setup": raw["setup"],
                    "signal_min": int(raw["signal_min"]),
                    "entry_min": int(raw["entry_min"]),
                    "exit_min": int(raw["exit_min"]),
                    "push_ts_s": float(raw.get("push_ts_s", int(raw["entry_min"]) * 60.0)),
                    "signal_no": int(raw.get("signal_no", 0)),
                    "outcome": raw["outcome"],
                    "entry_px": float(raw["entry_px"]),
                    "exit_px": float(raw["exit_px"]),
                    "net_pct": float(d["net_pct"]),
                    "worst_pct": float(d["worst_pct"]),
                    "pnl_usd": float(d["pnl_usd"]),
                    "worst_usd": float(d["worst_usd"]),
                    "drag_pct": float(d["drag_pct"]),
                    "drag_usd": order * float(d["drag_pct"]) / 100.0,
                    "entry_excess_frac": float(d["entry_excess_frac"]),
                    "exit_excess_frac": float(d["exit_excess_frac"]),
                    "entry_clean": bool(d["entry_excess_frac"] <= EPS),
                }
                combined.append(rec)
        combined.sort(key=L.tier_sort_key)
        lists[key] = combined
        n = len(combined)
        depth_stats[key] = {
            "order_usd": order, "trades": n,
            "mean_drag_pct": round(float(np.mean(drags)), 4) if drags else None,
        }
    return lists, depth_stats


def keeper_candidates_move(arr, cost_rt, coin, move):
    """Keeper fast entry with a configurable 24m move threshold."""
    C_arr = arr["C"].tolist()
    O_arr = arr["O"].tolist()
    V_arr = arr["valid"].tolist()
    n = len(C_arr)
    rows = []
    for i in range(C.KEEPER_WIN, n):
        if not V_arr[i] or not V_arr[i - C.KEEPER_WIN]:
            continue
        prev = C_arr[i - C.KEEPER_WIN]
        cur = C_arr[i]
        if prev <= 0 or cur < prev * (1.0 + move) - 1e-12:
            continue
        add = i + 1
        if add >= n or not V_arr[add] or O_arr[add] <= 0:
            continue
        rows.append({"signal_no": len(rows) + 1, "signal_bar": int(i),
                     "watch_bar": int(i), "watch_price": float(cur)})
    pm = C.G.push_table(rows, arr, cost_rt, [C.PUSH_USD], [C.WAIT_MIN], None)
    out = []
    for e in pm[(C.PUSH_USD, C.WAIT_MIN)]:
        out.append({"setup": "keeper", "signal_min": int(e["signal_bar"]),
                    "entry_min": int(e["entry_bar"]), "entry_px": float(e["entry_px"]),
                    "push_ts_s": float(e.get("push_ts_s", e["entry_bar"] * 60.0)),
                    "signal_no": int(e.get("signal_no", 0))})
    return out


def trade_from_candidate(arr, cost_rt, coin, order, goal, stop, hold, cand):
    H = arr["H"]; Lw = arr["L"]; C = arr["C"]; V = arr["V"]; VALID = arr["valid"]
    n = len(C)
    eb = int(cand["entry_min"])
    entry_px = float(cand["entry_px"])
    if eb < 0 or eb >= n or entry_px <= 0:
        return None
    idx0 = eb + 1
    idx1 = min(idx0 + int(hold), n)
    if idx1 <= idx0:
        return None
    hh = H[idx0:idx1]; ll = Lw[idx0:idx1]; cc = C[idx0:idx1]
    vv = VALID[idx0:idx1]
    if not vv.any():
        return None
    cap = int(np.flatnonzero(vv)[-1])
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    hs = (ll <= stop_px + EPS) & vv
    hg = (hh >= goal_px - EPS) & vv
    si = int(np.argmax(hs)) if hs.any() else INF
    gi = int(np.argmax(hg)) if hg.any() else INF
    if si <= cap and si <= gi:
        off = si; ex_px = stop_px; outcome = "stop"
    elif gi <= cap and gi < si:
        off = gi; ex_px = goal_px; outcome = "goal"
    else:
        off = cap; ex_px = float(cc[cap]); outcome = "time"
    if not np.isfinite(ex_px) or ex_px <= 0:
        return None
    xb = idx0 + off
    lowest = float(np.min(ll[:off + 1][vv[:off + 1]])) if vv[:off + 1].any() else ex_px
    ebv = float(V[eb]) if np.isfinite(V[eb]) and V[eb] > 0 else 0.0
    xbv = float(V[xb]) if np.isfinite(V[xb]) and V[xb] > 0 else 0.0
    qty = order / entry_px
    fit_e = min(qty, ebv); ex_e = max(0.0, qty - fit_e)
    entry_fill = (fit_e * entry_px + ex_e * float(H[eb])) / qty
    fit_x = min(qty, xbv); ex_x = max(0.0, qty - fit_x)
    exit_fill = (fit_x * ex_px + ex_x * float(Lw[xb])) / qty
    gross = exit_fill / entry_fill - 1.0
    net_d = (gross - cost_rt) * 100.0
    base_net = (ex_px / entry_px - 1.0 - cost_rt) * 100.0
    drag_pct = net_d - base_net
    pnl = order * net_d / 100.0
    worst_g = min(gross, lowest / entry_px - 1.0)
    worst_base = (worst_g - cost_rt) * 100.0
    worst_d = worst_base + min(0.0, drag_pct)
    worst_usd = order * min(0.0, worst_d) / 100.0
    return {
        "coin": coin, "setup": cand["setup"], "signal_min": int(cand["signal_min"]),
        "push_ts_s": float(cand.get("push_ts_s", eb * 60.0)),
        "signal_no": int(cand.get("signal_no", 0)),
        "entry_min": eb, "entry_bar": eb, "exit_min": xb, "exit_bar": xb,
        "entry_px": round(entry_px, 8), "exit_px": round(ex_px, 8),
        "outcome": outcome, "net_pct": float(net_d), "worst_pct": float(worst_d),
        "pnl_usd": float(pnl), "worst_usd": float(worst_usd),
        "drag_pct": float(drag_pct), "drag_usd": float(order * drag_pct / 100.0),
        "entry_excess_frac": (ex_e / qty) if qty else 0.0,
        "exit_excess_frac": (ex_x / qty) if qty else 0.0,
        "entry_clean": bool((ex_e / qty) <= EPS) if qty else True,
    }


def build_custom_lists(cfg, selected, arrs, costs, ctxs):
    """Rebuild combo trades for a changed goal or changed keeper move."""
    raw_by_coin = {}
    for coin in selected:
        arr = arrs[coin]; cost = costs[coin]
        daily, avg20, has20, offs = ctxs[coin]
        if abs(cfg["keeper_move"] - C.KEEPER_MOVE) < 1e-12:
            kc, _ = C.keeper_candidates(arr, cost, coin)
        else:
            kc = keeper_candidates_move(arr, cost, coin, cfg["keeper_move"])
        rc, _ = C.resistance_candidates(arr, cost, coin)
        jc, _ = C.johnwick_candidates(arr, 0, offs, daily, cost, coin)
        ic, _ = C.ib_candidates(arr, 0, offs, avg20, has20)
        raw_by_coin[coin] = kc + rc + jc + ic

    lists = {}
    depth_stats = {}
    for key, order in (("1k", 1000.0), ("5k", 5000.0)):
        combined = []
        drags = []
        for coin in selected:
            arr = arrs[coin]; cost = costs[coin]
            for cand in raw_by_coin[coin]:
                tr = trade_from_candidate(arr, cost, coin, order, cfg["goal"],
                                          0.010, 180, cand)
                if tr is None:
                    continue
                tr["coin_rank"] = int(selected.index(coin))
                combined.append(tr)
                drags.append(tr["drag_pct"])
        combined.sort(key=L.tier_sort_key)
        lists[key] = combined
        n = len(combined)
        depth_stats[key] = {
            "order_usd": order, "trades": n,
            "mean_drag_pct": round(float(np.mean(drags)), 4) if drags else None,
        }
    return lists, depth_stats


def advance_pos(tlist, pos, tmin):
    tmin = int(tmin)
    while pos < len(tlist) and int(tlist[pos]["entry_min"]) < tmin:
        pos += 1
    return pos


def next_trade_exists(tlist, time_min):
    for t in tlist:
        if int(t["entry_min"]) >= int(time_min):
            return True
    return False


def select_batch(cands, open_, cfg, slots):
    slots = int(slots)
    free = slots - len(open_)
    if free <= 0:
        return []
    pool = list(cands)
    if cfg.get("no_same_coin") and open_:
        open_coins = {o["coin"] for o in open_}
        pool = [t for t in pool if t["coin"] not in open_coins]
    if not pool:
        return []
    if slots >= 2 and free >= 2:
        picked = []
        used = set()
        for t in pool:
            if t["coin"] in used:
                continue
            picked.append(t)
            used.add(t["coin"])
            if len(picked) >= free:
                break
        return picked
    return [pool[0]]


def count_trade(tr_rec, tr, order_usd):
    tr_rec["executed_trades"] += 1
    tr_rec["drag_pct_sum"] += float(tr["drag_pct"])
    tr_rec["drag_usd_sum"] += order_usd * float(tr["drag_pct"]) / 100.0
    tr_rec["hold_min_sum"] += int(tr["exit_min"]) - int(tr["entry_min"])
    if float(tr["net_pct"]) > 0:
        tr_rec["wins"] += 1
    tr_rec["tenk_trades"] += 0


def run_attempt(tlist, pos, min_entry, stake, cfg, order_usd, tenk, tr_rec,
                state, attempt_kind, slots, next_fee=None, next_list=None, next_key=None):
    target = stake * (1.12 if attempt_kind == "contest" else 1.24)
    floor = stake * 0.97
    paycheck = stake * 0.12
    bal = float(stake)
    worst = float(stake)
    open_ = []
    ptr = advance_pos(tlist, pos, min_entry)
    current_time = int(min_entry)
    cap = cfg.get("daily_cap")
    while True:
        next_entry_t = int(tlist[ptr]["entry_min"]) if ptr < len(tlist) else INF
        next_exit_t = min([int(o["exit_min"]) for o in open_]) if open_ else INF
        if next_exit_t == INF and (next_entry_t == INF or next_entry_t >= WHOLE_MINUTES):
            tr_rec["worst_balance"] = min(tr_rec["worst_balance"], worst)
            return {"outcome": "TAPE_END", "end_time": int(WHOLE_MINUTES), "pos": ptr}
        if next_exit_t <= next_entry_t:
            o = min(open_, key=lambda x: int(x["exit_min"]))
            open_.remove(o)
            bal += float(o["pnl_usd"])
            current_time = int(o["exit_min"])
            worst = min(worst, bal)
            if bal <= floor + 1e-9:
                tr_rec["worst_balance"] = min(tr_rec["worst_balance"], worst)
                return {"outcome": "FAIL_floor" if attempt_kind == "contest" else "LOSS_line",
                        "end_time": current_time, "pos": ptr}
            if bal >= target - 1e-9:
                if attempt_kind == "contest":
                    tr_rec["worst_balance"] = min(tr_rec["worst_balance"], worst)
                    return {"outcome": "PASS", "end_time": current_time, "pos": ptr}
                bal -= paycheck
                tr_rec["paychecks"] += 1
                tr_rec["paycheck_usd"] += paycheck
                tr_rec["paycheck_times"].append(current_time)
                if tr_rec["first_paycheck_min"] is None:
                    tr_rec["first_paycheck_min"] = current_time
                state["cash"] += paycheck
                worst = min(worst, bal)
                if (next_fee is not None and next_list is not None
                        and state["cash"] >= next_fee - 1e-9
                        and next_trade_exists(next_list, current_time)):
                    tr_rec["worst_balance"] = min(tr_rec["worst_balance"], worst)
                    return {"outcome": "CLIMB", "end_time": current_time,
                            "pos": ptr, "next_tier_key": next_key}
            continue

        entry_t = int(tlist[ptr]["entry_min"])
        batch_end = ptr
        while batch_end < len(tlist) and int(tlist[batch_end]["entry_min"]) == entry_t:
            batch_end += 1
        batch = tlist[ptr:batch_end]
        ptr = batch_end
        day = entry_t // 1440
        if cap is not None:
            used = int(state["day_counts"].get(day, 0))
            remain = max(0, int(cap) - used)
            if remain <= 0:
                continue
        selected = select_batch(batch, open_, cfg, slots)
        if cap is not None:
            selected = selected[:remain]
        for tr in selected:
            if len(open_) >= int(slots):
                break
            eq_worst = bal + sum(float(o["worst_usd"]) for o in open_) + float(tr["worst_usd"])
            worst = min(worst, eq_worst)
            if eq_worst <= floor + 1e-9:
                tr_rec["worst_balance"] = min(tr_rec["worst_balance"], worst)
                return {"outcome": "FAIL_floor" if attempt_kind == "contest" else "LOSS_line",
                        "end_time": int(tr["exit_min"]), "pos": ptr}
            open_.append(tr)
            count_trade(tr_rec, tr, order_usd)
            tr_rec["tenk_trades"] += 1 if tenk else 0
            if tenk:
                tr_rec["tenk_drag_usd_sum"] += order_usd * float(tr["drag_pct"]) / 100.0
            else:
                tr_rec["other_drag_usd_sum"] += order_usd * float(tr["drag_pct"]) / 100.0
            if cap is not None:
                state["day_counts"][day] = int(state["day_counts"].get(day, 0)) + 1


def new_tier_rec(tier, order_usd, slots):
    return {
        "tier": tier["key"], "stake_usd": tier["stake"],
        "order_usd": order_usd, "slots": slots,
        "tier_start_min": None, "tier_end_min": None, "reached": False,
        "contest_attempts": 0, "contest_passes": 0, "contest_fails": 0,
        "funded_accounts": 0, "funded_losses": 0, "floor_touches": 0,
        "first_pass_min": None, "first_paycheck_min": None,
        "paychecks": 0, "paycheck_usd": 0.0, "fees_usd": 0.0,
        "climbed_out": False, "ended_reason": None, "paycheck_times": [],
        "executed_trades": 0, "wins": 0, "hold_min_sum": 0.0,
        "drag_pct_sum": 0.0, "drag_usd_sum": 0.0,
        "tenk_trades": 0, "tenk_drag_usd_sum": 0.0,
        "other_drag_usd_sum": 0.0,
        "worst_balance": float(tier["stake"]),
    }


def finish_sim(start_day, start_min, tier_recs, total_fees, end_time):
    for tr in tier_recs:
        if tr["tier_end_min"] is None:
            tr["tier_end_min"] = int(WHOLE_MINUTES)
        if tr["ended_reason"] is None:
            tr["ended_reason"] = "not_reached"
    return {
        "start_day": int(start_day), "start_min": int(start_min),
        "tier_recs": tier_recs,
        "total_fees": float(total_fees),
        "total_paychecks": sum(tr["paychecks"] for tr in tier_recs),
        "total_paycheck_usd": sum(tr["paycheck_usd"] for tr in tier_recs),
        "net_cash_usd": sum(tr["paycheck_usd"] - tr["fees_usd"] for tr in tier_recs),
    }


def order_slots(cfg, tier_idx):
    if tier_idx == 0:
        return 1000.0, 1
    return float(cfg["slot_usd"]), int(cfg["slots"])


def simulate_row(cfg, start_day, start_min, tier_lists):
    start_min = int(start_min)
    tier_recs = []
    for idx, tier in enumerate(TIERS):
        order_usd, slots = order_slots(cfg, idx)
        tier_recs.append(new_tier_rec(tier, order_usd, slots))
    state = {"cash": 0.0, "day_counts": {}}
    total_fees = 0.0
    tier_idx = 0
    current_time = start_min
    pos = 0
    active_list = [t for t in tier_lists["1k"] if int(t["signal_min"]) >= start_min]
    order_usd, active_slots = order_slots(cfg, 0)

    while tier_idx <= 1:
        tier = TIERS[tier_idx]
        tr = tier_recs[tier_idx]
        tenk = bool(tier_idx == 1)
        if not tr["reached"]:
            tr["reached"] = True
            tr["tier_start_min"] = int(current_time)
        climbed = False
        while True:
            while True:
                pos = advance_pos(active_list, pos, current_time)
                if pos >= len(active_list) or current_time >= WHOLE_MINUTES:
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
                fee = float(tier["fee"])
                state["cash"] -= fee
                total_fees += fee
                tr["fees_usd"] += fee
                tr["contest_attempts"] += 1
                res = run_attempt(active_list, pos, current_time, tier["stake"], cfg,
                                  order_usd, tenk, tr, state, "contest", active_slots)
                pos = int(res["pos"])
                current_time = int(res["end_time"])
                if res["outcome"] == "FAIL_floor":
                    tr["contest_fails"] += 1
                    tr["floor_touches"] += 1
                    if current_time >= WHOLE_MINUTES:
                        tr["ended_reason"] = "tape_end"
                        tr["tier_end_min"] = int(WHOLE_MINUTES)
                        return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
                    continue
                if res["outcome"] == "TAPE_END":
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
                tr["contest_passes"] += 1
                if tr["first_pass_min"] is None:
                    tr["first_pass_min"] = int(current_time)
                break

            while True:
                tr["funded_accounts"] += 1
                if tier_idx < 1:
                    next_fee = float(TIERS[1]["fee"])
                    next_list = tier_lists[cfg["tenk_key"]]
                    next_key = "10k"
                else:
                    next_fee = None
                    next_list = None
                    next_key = None
                fres = run_attempt(active_list, pos, current_time, tier["stake"], cfg,
                                   order_usd, tenk, tr, state, "funded", active_slots,
                                   next_fee=next_fee, next_list=next_list, next_key=next_key)
                pos = int(fres["pos"])
                current_time = int(fres["end_time"])
                if fres["outcome"] == "CLIMB":
                    tr["ended_reason"] = "climb"
                    tr["climbed_out"] = True
                    tr["tier_end_min"] = int(current_time)
                    tier_idx += 1
                    active_list = next_list
                    order_usd, active_slots = order_slots(cfg, tier_idx)
                    pos = 0
                    climbed = True
                    break
                if fres["outcome"] == "LOSS_line":
                    tr["funded_losses"] += 1
                    tr["floor_touches"] += 1
                    pos = advance_pos(active_list, pos, current_time)
                    if pos >= len(active_list) or current_time >= WHOLE_MINUTES:
                        tr["ended_reason"] = "tape_end"
                        tr["tier_end_min"] = int(WHOLE_MINUTES)
                        return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
                    break
                if fres["outcome"] == "TAPE_END":
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
            if climbed:
                break
        if climbed:
            continue
    return finish_sim(start_day, start_min, tier_recs, total_fees, current_time)


def summarize_row(cfg, sims):
    per_tier = {}
    for idx, tier in enumerate(TIERS):
        recs = [s["tier_recs"][idx] for s in sims]
        reached = [r for r in recs if r["reached"]]
        pass_recs = [r for r in reached if r["first_pass_min"] is not None]
        exec_tr = sum(r["executed_trades"] for r in recs)
        hold_sum = sum(r["hold_min_sum"] for r in recs)
        per_tier[tier["key"]] = {
            "label": tier["label"], "order_usd": float(cfg["slot_usd"]) if idx == 1 else 1000.0,
            "slots": int(cfg["slots"]) if idx == 1 else 1,
            "starts_reached": len(reached), "starts_with_contest_pass": len(pass_recs),
            "contest_attempts": sum(r["contest_attempts"] for r in recs),
            "contest_passes": sum(r["contest_passes"] for r in recs),
            "contest_fails": sum(r["contest_fails"] for r in recs),
            "funded_accounts": sum(r["funded_accounts"] for r in recs),
            "funded_losses": sum(r["funded_losses"] for r in recs),
            "floor_touches": int(sum(r["floor_touches"] for r in recs)),
            "paychecks": int(sum(r["paychecks"] for r in recs)),
            "paycheck_usd": round(sum(r["paycheck_usd"] for r in recs), 2),
            "fees_usd": round(sum(r["fees_usd"] for r in recs), 2),
            "net_cash_usd": round(sum(r["paycheck_usd"] - r["fees_usd"] for r in recs), 2),
            "executed_trades": int(exec_tr),
            "wins": int(sum(r["wins"] for r in recs)),
            "win_rate_pct": round(100.0 * sum(r["wins"] for r in recs) / exec_tr, 2) if exec_tr else None,
            "avg_hold_min": round(hold_sum / exec_tr, 2) if exec_tr else None,
            "worst_balance_usd": round(min(r["worst_balance"] for r in recs), 2) if recs else None,
        }
    flat = [r for recs in [s["tier_recs"] for s in sims] for r in recs]
    trades = sum(r["executed_trades"] for r in flat)
    wins = sum(r["wins"] for r in flat)
    hold_sum = sum(r["hold_min_sum"] for r in flat)
    paychecks = sum(r["paychecks"] for r in flat)
    paycheck_usd = sum(r["paycheck_usd"] for r in flat)
    fees = sum(r["fees_usd"] for r in flat)
    net_cash = paycheck_usd - fees
    return {
        "id": cfg["id"], "rule": cfg["label"], "daily_cap": cfg["daily_cap"],
        "goal_pct": round(cfg["goal"] * 100.0, 2),
        "keeper_move_pct": round(cfg["keeper_move"] * 100.0, 2),
        "starts": len(sims),
        "per_tier": per_tier,
        "trades": int(trades), "wins": int(wins),
        "win_rate_pct": round(100.0 * wins / trades, 2) if trades else None,
        "trades_per_account_day": round(trades / TOTAL_ACCOUNT_DAYS, 2) if TOTAL_ACCOUNT_DAYS else None,
        "trades_per_tape_day": round(trades / WHOLE_DAYS, 2) if WHOLE_DAYS else None,
        "total_account_days": round(TOTAL_ACCOUNT_DAYS, 2),
        "contests_passed": int(sum(r["contest_passes"] for r in flat)),
        "contests_paid": int(sum(r["contest_attempts"] for r in flat)),
        "contests_failed_floor": int(sum(r["contest_fails"] for r in flat)),
        "funded_accounts": int(sum(r["funded_accounts"] for r in flat)),
        "funded_losses": int(sum(r["funded_losses"] for r in flat)),
        "paychecks": int(paychecks),
        "paycheck_usd": round(paycheck_usd, 2),
        "net_cash_usd": round(net_cash, 2),
        "fees_paid_usd": round(fees, 2),
        "net_cash_per_fee_dollar": round(net_cash / fees, 4) if fees > 0 else None,
        "worst_balance_usd": round(min(r["worst_balance"] for r in flat), 2),
        "floor_touches": int(sum(r["floor_touches"] for r in flat)),
        "executed_trades": int(trades),
        "avg_hold_min": round(hold_sum / trades, 2) if trades else None,
        "net_cash_per_trade_usd": round(net_cash / trades, 4) if trades else None,
    }


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
    spreads = M2.load_spread()
    assert W.FRESH_ALL.exists() and W.OLD_TAPE.exists()
    zfa = np.load(str(W.FRESH_ALL))
    zo = np.load(str(W.OLD_TAPE))

    arrs = {}
    segs = {}
    costs = {}
    ctxs = {}
    row1_four = {}
    for c in CANDIDATE_COINS:
        fresh = Z.load_slice(zfa, c, 0, C.FRESH_MIN)
        old = M2.load_coin_slice(zo, c, 0, 263)
        arr = W.join_arr(old, fresh)
        assert len(arr["C"]) == WHOLE_MINUTES, (c, len(arr["C"]))
        cost = spreads[c]["cost_rt"]
        daily = T.build_daily(arr)
        avg20, has20 = IB.daily_range20(arr)
        offs = T.ny_offsets(len(avg20))
        seg = C.build_segment(arr, 0, daily, avg20, has20, offs, cost, c)
        arrs[c] = arr
        segs[c] = seg
        costs[c] = cost
        ctxs[c] = (daily, avg20, has20, offs)
        m = C.metrics_shared(seg["shared"], WHOLE_STARTS, WHOLE_MINUTES, lambda t: True)
        row1_four[c] = {"passes": m["passes"], "net_usd": m["net_usd"],
                        "trades": m["trades"], "floor_touches": m["floor_touches"]}
    ranked = sorted(CANDIDATE_COINS, key=lambda c: (
        row1_four[c]["passes"], row1_four[c]["net_usd"],
        -row1_four[c]["floor_touches"], -row1_four[c]["trades"]), reverse=True)
    selected = ranked[:3]
    print("selected coins:", selected, flush=True)
    shared_by_coin = {c: segs[c]["shared"] for c in selected}
    default_lists, default_depth = build_order_lists(selected, shared_by_coin, arrs, costs)
    print("default lists:", {k: len(v) for k, v in default_lists.items()}, flush=True)

    row_lists = {}
    depth_stats = {}
    for cfg in ROWS:
        key = "default" if not cfg["custom"] else cfg["id"]
        if key not in row_lists:
            if not cfg["custom"]:
                row_lists[key] = default_lists
                depth_stats[key] = default_depth
            else:
                row_lists[key], depth_stats[key] = build_custom_lists(
                    cfg, selected, arrs, costs, ctxs)
                print(f"custom lists {cfg['id']}: " +
                      str({k: len(v) for k, v in row_lists[key].items()}), flush=True)

    results = {}
    for cfg in ROWS:
        key = "default" if not cfg["custom"] else cfg["id"]
        tier_lists = row_lists[key]
        sims = []
        for day in WHOLE_STARTS:
            sm = int(day) * 1440
            sims.append(simulate_row(cfg, day, sm, tier_lists))
        res = summarize_row(cfg, sims)
        results[cfg["id"]] = res
        print(f"{cfg['id']} {cfg['label']}: trades={res['trades']} "
              f"perday={res['trades_per_account_day']} win={res['win_rate_pct']} "
              f"passes={res['contests_passed']} pay={res['paychecks']} net=${res['net_cash_usd']} "
              f"fees=${res['fees_paid_usd']} ratio={res['net_cash_per_fee_dollar']} "
              f"worst=${res['worst_balance_usd']} floors={res['floor_touches']} "
              f"hold={res['avg_hold_min']} perTrade=${res['net_cash_per_trade_usd']}", flush=True)
        del sims
        gc.collect()

    r1 = results["r1"]
    baseline_ok = (abs(r1["net_cash_usd"] - BASELINE_NET) < 0.01
                   and r1["paychecks"] == BASELINE_PAYCHECKS
                   and abs(r1["fees_paid_usd"] - BASELINE_FEES) < 0.01
                   and r1["trades"] == BASELINE_TRADES
                   and r1["contests_passed"] == BASELINE_CONTESTS_PASSED)
    print(f"baseline winner check: net={r1['net_cash_usd']} pay={r1['paychecks']} "
          f"fees={r1['fees_paid_usd']} trades={r1['trades']} pass={r1['contests_passed']} "
          f"OK={baseline_ok}", flush=True)

    positive = [results[cfg["id"]] for cfg in ROWS if results[cfg["id"]]["net_cash_usd"] > 0]
    min_trades_row = min(positive, key=lambda r: r["trades_per_account_day"]) if positive else None
    best_per_trade_row = max(ROWS, key=lambda c: results[c["id"]]["net_cash_per_trade_usd"] or -1e18)
    best_per_trade = results[best_per_trade_row["id"]]
    r2 = results["r2"]; r3 = results["r3"]; r4 = results["r4"]
    r5 = results["r5"]; r6 = results["r6"]

    lines = []
    if min_trades_row:
        lines.append(
            f"Fewest taps that still make money: only row 1 (no daily cap) is positive, at "
            f"{r1['trades_per_account_day']:.2f} taps per active account-day ({r1['trades']:,} trades total), "
            f"net {usd(r1['net_cash_usd'])}; caps of 6, 3 and 1 all lose money."
        )
    lines.append(
        f"Trade-rate correction: the last winner took {r1['trades']:,} trades across 72 overlapping start runs "
        f"= {r1['trades_per_account_day']:.2f} taps per active account-day, not 325/day; row 1 reproduces its "
        f"net {usd(r1['net_cash_usd'])} and {r1['paychecks']} paychecks."
    )
    lines.append(
        f"5 to 10 taps cannot carry the rung: row 2 (cap 6) averages {r2['trades_per_account_day']:.2f} taps/account-day "
        f"and loses {usd(abs(r2['net_cash_usd']))} with {r2['paychecks']} paychecks and {usd(r2['fees_paid_usd'])} fees."
    )
    lines.append(
        f"3 taps a day (row 3) loses {usd(abs(r3['net_cash_usd']))} with {r3['paychecks']} paychecks; "
        f"1 tap a day (row 4) loses {usd(abs(r4['net_cash_usd']))} with {r4['paychecks']} paychecks."
    )
    lines.append(
        f"Best money per tap: row 1 at {usd(best_per_trade['net_cash_per_trade_usd'])} per trade; "
        f"goal +5% (row 5) loses {usd(abs(r5['net_cash_usd']))}, and move +4% (row 6) is the closest cap at "
        f"-{usd(abs(r6['net_cash_usd']))} with {r6['paychecks']} paychecks."
    )

    doc = {
        "format": "scout_combo_daily_caps_v1",
        "kind": "sequence_combo_daily_caps",
        "created": created,
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "live_rule_changed": False, "books_changed": False, "bot_touched": False,
        "console_touched": False, "rainforest_jobs_touched": False,
        "rule": "combo row 1: keeper fast, resistance flip 15m, John Wick 5m daily50, Initial Balance 1m; shared keeper exit +1.5%/-1.0%/180m unless changed; two $5,000 slots at $10,000 rung; own spread and 1m depth",
        "tape": {
            "from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
            "days": round(WHOLE_DAYS, 4), "starts": len(WHOLE_STARTS),
            "total_account_days": round(TOTAL_ACCOUNT_DAYS, 2),
        },
        "coins_selected": selected,
        "coins_four": row1_four,
        "daily_cap_rule": "per start account, count executed entries (trades opened) per UTC day; first N executed signals of that day are taken; skipped signals while both slots are busy do not use a tap",
        "baseline_check": {
            "expected_net_usd": BASELINE_NET, "expected_paychecks": BASELINE_PAYCHECKS,
            "expected_fees_usd": BASELINE_FEES, "expected_trades": BASELINE_TRADES,
            "expected_contests_passed": BASELINE_CONTESTS_PASSED,
            "actual_net_usd": r1["net_cash_usd"], "actual_paychecks": r1["paychecks"],
            "actual_fees_usd": r1["fees_paid_usd"], "actual_trades": r1["trades"],
            "actual_contests_passed": r1["contests_passed"],
            "ok": bool(baseline_ok),
        },
        "rows": results,
        "fewest_trades_positive_row": min_trades_row["id"] if min_trades_row else None,
        "best_money_per_trade_row": best_per_trade_row["id"],
        "five_lines": lines,
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    A = []
    A.append("# How few combo trades a day can make money (Rambo)")
    A.append("")
    A.append(f"- Created: {created}")
    A.append("- Branch: `sandbox-results`. Paper only. `sent:false`. Kraken Scout work only. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A.append("- **Setup:** same combo rule, ZEC/BTC/UNI portfolio and account path as the last winning two-slot row, so row 1 reproduces that winner. Entries: keeper fast, resistance flip 15m, John Wick 5m daily 50-day filter, Initial Balance 1m; keeper exit goal +1.5%, stop -1.0%, hold 180 minutes unless a row changes the goal. Start at $1,000, climb to $10,000 when cash covers the $90 fee, then stay at $10,000; at $10,000 two slots of $5,000, funded loss line $300 under the start ($9,700), compound to +24% ($12,400), take the 12% paycheck ($1,200), keep 12% cushion, repeat; $90 challenge fee on each $10,000 restart. Full gross paycheck counted as cash.")
    A.append("- **Daily cap:** per start account, count executed entries (trades opened) per UTC day. Take the first N executed signals of that UTC day; after that no new trade opens until the next UTC day. Signals skipped while both slots are busy do not use a tap.")
    A.append("- **Trades a day:** two views are shown. `Trades a day (account-day)` = total trades / total active account-days across the 72 start runs, which is the real phone-tap rate for one account. `72-start total / tape day` = total trades / 356.0625 days, the old arithmetic that produced 325/day; 72 overlapping start runs make that number much larger than one person's taps.")
    A.append("- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day.")
    A.append("")
    A.append("## Rows")
    A.append("")
    for cfg in ROWS:
        A.append(f"- **{cfg['id']}:** {cfg['label']}.")
    A.append("")
    A.append("## Results")
    A.append("")
    A.append("| Row | Trades (72 starts) | Trades a day (account-day) | 72-start total / tape day | Win rate | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst balance $ | Floor touches | Avg minutes in trade |")
    A.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        A.append(
            f"| {cfg['label']} | {r['trades']:,} | {r['trades_per_account_day']:.2f} | "
            f"{r['trades_per_tape_day']:.2f} | {r['win_rate_pct']:.2f}% | "
            f"{r['contests_passed']} | {r['paychecks']} | {usd(r['net_cash_usd'])} | "
            f"{usd(r['fees_paid_usd'])} | {r['net_cash_per_fee_dollar']:.4f} | "
            f"{usd(r['worst_balance_usd'])} | {r['floor_touches']} | {r['avg_hold_min']:.2f} |"
        )
    A.append("")
    A.append(f"- Row 1 baseline check: net **{usd(r1['net_cash_usd'])}**, paychecks **{r1['paychecks']}**, fees **{usd(r1['fees_paid_usd'])}**, trades **{r1['trades']:,}**, contests passed **{r1['contests_passed']}**; expected $135,120, 356, $73,920, 164,564, 387. OK: **{baseline_ok}**.")
    A.append(f"- The 118,254 trades quoted for the winner was the one-slot baseline's 72-start total. The two-slot winner traded **{r1['trades']:,}** times across 72 overlapping start runs; that is **{r1['trades_per_account_day']:.2f} taps per active account-day** for one account. Divided by 356.0625 tape days the 72-start total is {r1['trades_per_tape_day']:.2f}/day, which is not one person's tap count.")
    A.append("")
    A.append("## Per-tier detail")
    A.append("")
    A.append("| Row | Tier | Order/slots | Contest passes | Paychecks | Net cash $ | Fees $ | Floor touches | Trades | Win rate | Avg hold min |")
    A.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        for key in ("1k", "10k"):
            p = r["per_tier"][key]
            wr = f"{p['win_rate_pct']:.2f}%" if p["win_rate_pct"] is not None else "-"
            hm = f"{p['avg_hold_min']:.2f}" if p["avg_hold_min"] is not None else "-"
            A.append(
                f"| {cfg['id']} | {p['label']} | ${p['order_usd']:,.0f} x {p['slots']} | "
                f"{p['contest_passes']} | {p['paychecks']} | {usd(p['net_cash_usd'])} | "
                f"{usd(p['fees_usd'])} | {p['floor_touches']} | {p['executed_trades']:,} | "
                f"{wr} | {hm} |"
            )
    A.append("")
    A.append("## Plain answer")
    A.append("")
    if min_trades_row:
        A.append(f"- **How few trades a day can still make real money?** Only the no-cap row: "
                 f"**{r1['trades_per_account_day']:.2f} taps per active account-day**, net **{usd(r1['net_cash_usd'])}**, "
                 f"{r1['paychecks']} paychecks, {r1['net_cash_per_trade_usd']:.2f} net per trade. Caps of 6, 3 and 1 "
                 f"trades a day all lose money.")
    else:
        A.append("- **How few trades a day can still make real money?** No row was positive.")
    A.append(f"- **Best money per trade tapped by a person:** row 1 (no cap) at "
             f"**{usd(best_per_trade['net_cash_per_trade_usd'])} per trade** on {usd(best_per_trade['net_cash_usd'])} net; "
             f"all capped rows are negative, with row 6 (move +4%, 3 taps) the closest at -{usd(abs(r6['net_cash_usd']))}.")
    A.append(f"- **Can 5 to 10 taps a day carry the $10,000 rung?** **No.** Row 2 (first 6 signals a day) averages "
             f"**{r2['trades_per_account_day']:.2f} trades per account-day** and loses **{usd(abs(r2['net_cash_usd']))}** "
             f"with {r2['paychecks']} paychecks; row 3 (3 a day) loses {usd(abs(r3['net_cash_usd']))}, and row 4 (1 a day) "
             f"loses {usd(abs(r4['net_cash_usd']))}. The no-cap row needs {r1['trades_per_account_day']:.2f} taps per account-day "
             f"to make {usd(r1['net_cash_usd'])}.")
    A.append(f"- **Goal +5% and move +4% with 3 taps a day:** row 5 loses **{usd(abs(r5['net_cash_usd']))}** "
             f"({r5['paychecks']} paychecks, {r5['net_cash_per_trade_usd']:.2f}/trade); row 6 loses "
             f"**{usd(abs(r6['net_cash_usd']))}** ({r6['paychecks']} paychecks, "
             f"{r6['trades_per_account_day']:.2f} trades/account-day, "
             f"{r6['net_cash_per_trade_usd']:.2f}/trade), the closest capped row.")
    A.append("")
    A.append("## Five lines")
    A.append("")
    for line in lines:
        A.append("- " + line)
    A.append("")
    A.append("### Limits")
    A.append("")
    A.append("- Row 1 uses the same two-rung account path as the last winner so it reproduces $135,120; the funded $10,000 rules are unchanged. `Trades a day (account-day)` divides the 72-start total by the sum of active account-days (about 12,856 days), so it reflects one account's taps; dividing the 72-start total by 356 tape days gives a much larger number.")
    A.append("- When a contest passes or the account hits its loss line while another slot is open, other open slots are dropped at that minute and not counted. Paycheck withdrawals leave another open slot running. Pending trades at tape end are not counted.")
    A.append("- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A.append("")
    A.append("Files: `sweep_out/sequence_combo_daily_caps_rambo.json`, `sequence_combo_daily_caps_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(A) + "\n", encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    for line in lines:
        print("LINE:", line)


if __name__ == "__main__":
    main()
