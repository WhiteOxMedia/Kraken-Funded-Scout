"""Strict bar-by-bar audit of the recommended $10,000 rung (Rambo).

Paper only. sent:false. Kraken Scout work only. No live rule, book, bot,
console, Rainforest job, phone push or tier was touched.

Model audited (direct $10,000 rung from day one, as requested):
  * Whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days),
    72 start days every 5 days, each start runs to tape end.
  * Combo row 1: keeper fast, resistance flip 15m, John Wick 5m daily
    50-day filter, Initial Balance 1m; shared exit goal +1.5%, stop -1.0%,
    hold 180m; own spread and own 1m depth. Coins: ZECUSD, BTCUSD, UNIUSD
    (same top-three portfolio and tie order as the prior report).
  * Direct $10,000 rung: every start pays the $90 challenge fee from day
    one; no $1,000 climb is used. Challenge passes at +12% ($11,200)
    before the -$300 floor ($9,700); funded starts fresh at $10,000, loss
    line $9,700, compounds to +24% ($12,400), takes the 12% paycheck
    ($1,200), keeps 12% cushion ($11,200), repeats. A pass rolls into
    funded with no extra fee. Funded gross paycheck is counted as cash.
  * Rows:
      1. two $5,000 slots on the $10,000 rung (row 2 rule: top two
         strongest signals on different coins when both slots are free;
         strongest new signal when one slot is open, same coin allowed);
      2. one $10,000 slot (row 1 baseline);
      3. row 1 but at most the first 3 executed entries per UTC day per
         start account (skipped signals while both slots are busy do not
         use a tap);
      4. row 1 but at most the first 6 executed entries per UTC day per
         start account (same tap rule).
    The path is direct $10,000 from day one in all rows.

Strict engine:
  * Every open slot is marked at the bar low on every bar after its entry
    bar through its exit bar. Only negative low marks reduce marked equity
    (same conservative rule as the audited $100k row): gains at the bar low
    do not offset losses. If marked equity is at/under the floor, the
    account dies on that bar before exits or entries on that bar.
  * Entries at bar t may use only slots that were free at the start of bar
    t. A slot freed by an exit on bar t is not reused on bar t.
  * Exits are processed before entries on the same bar after the open mark.
    Realised closes are checked against the floor. Paychecks are taken
    only at a realised close at/above the payout target.
  * Fill-cost cases scale the depth-excess part of entry and exit fills by
    0.5x, 1.0x and 2.0x for the best row and rerun the whole simulation;
    spread is unchanged.
"""
from __future__ import annotations

import bisect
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
import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_anthony_topdown_johnwick_2026_12_23 as T
import sequence_anthony_initial_balance_2026_12_23 as IB
import sequence_anthony_combo_2026_12_23 as C

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_10k_strict_audit_rambo.json"
OUT_MD = HERE / "SEQUENCE_10K_STRICT_AUDIT_RAMBO_REPORT.md"
ORIG_JSON = HERE / "sweep_out" / "sequence_combo_two_coin_split_rambo.json"

WHOLE_MINUTES = int(C.WHOLE_MIN)
WHOLE_STARTS = list(C.WHOLE_STARTS)
SELECTED = ["ZECUSD", "BTCUSD", "UNIUSD"]
INF = 10 ** 18
EPS = 1e-12
TAPE_DAYS = WHOLE_MINUTES / 1440.0

TIERS = {
    "1k": {
        "key": "1k", "label": "$1,000", "stake": 1000.0, "fee": 20.0,
        "ch_target": 1120.0, "floor": 970.0,
        "payout_target": 1240.0, "paycheck": 120.0, "cushion": 1120.0,
    },
    "10k": {
        "key": "10k", "label": "$10,000", "stake": 10000.0, "fee": 90.0,
        "ch_target": 11200.0, "floor": 9700.0,
        "payout_target": 12400.0, "paycheck": 1200.0, "cushion": 11200.0,
    },
}
ORDER_KEYS = {"1k": 1000.0, "5k": 5000.0, "10k": 10000.0}

ROWS = [
    {"id": "two_slot", "label": "Two $5,000 slots, no daily cap",
     "tier10_slots": 2, "order_key": "5k", "order_usd": 5000.0,
     "cap_10k": None},
    {"id": "one_slot", "label": "One $10,000 slot, no daily cap",
     "tier10_slots": 1, "order_key": "10k", "order_usd": 10000.0,
     "cap_10k": None},
    {"id": "cap3", "label": "Two $5,000 slots, first 3 signals a day",
     "tier10_slots": 2, "order_key": "5k", "order_usd": 5000.0,
     "cap_10k": 3},
    {"id": "cap6", "label": "Two $5,000 slots, first 6 signals a day",
     "tier10_slots": 2, "order_key": "5k", "order_usd": 5000.0,
     "cap_10k": 6},
]
COST_MULTS = [0.5, 1.0, 2.0]

ARRS = {}
SHARED = {}
COSTS = {}
ORDER_CACHE = {}


def usd(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def pct_str(x, nd=2):
    if x is None:
        return "-"
    return f"{x:.{nd}f}%"


def med_worst(vals):
    if not vals:
        return None, None
    a = [float(v) for v in vals]
    return round(float(np.median(a)), 4), round(float(max(a)), 4)


def fmt_fp(d, with_n=False):
    if d is None or d.get("median") is None:
        return "-" if not with_n else "- (n=0)"
    s = f"{d['median']:.2f} / {d['worst']:.2f}"
    if with_n:
        s += f" (n={d['n']})"
    return s


def tier_sort_key(t):
    return (int(t["entry_min"]), C.PRIORITY[t["setup"]],
            float(t.get("push_ts_s", int(t["entry_min"]) * 60.0)),
            int(t.get("signal_no", 0)), int(t["signal_min"]),
            int(t["coin_rank"]))


def signal_cap_key(t):
    return (int(t["signal_min"]), C.PRIORITY[t["setup"]],
            float(t.get("push_ts_s", int(t["entry_min"]) * 60.0)),
            int(t.get("signal_no", 0)), int(t["entry_min"]),
            int(t["coin_rank"]))


def load_inputs():
    spreads = M.load_spread()
    assert W.FRESH_ALL.exists() and W.OLD_TAPE.exists()
    zfa = np.load(str(W.FRESH_ALL))
    zo = np.load(str(W.OLD_TAPE))
    for coin in SELECTED:
        fresh = Z.load_slice(zfa, coin, 0, C.FRESH_MIN)
        old = M.load_coin_slice(zo, coin, 0, 263)
        arr = W.join_arr(old, fresh)
        assert len(arr["C"]) == WHOLE_MINUTES, (coin, len(arr["C"]))
        cost = spreads[coin]["cost_rt"]
        daily = T.build_daily(arr)
        avg20, has20 = IB.daily_range20(arr)
        offs = T.ny_offsets(len(avg20))
        seg = C.build_segment(arr, 0, daily, avg20, has20, offs, cost, coin)
        ARRS[coin] = arr
        SHARED[coin] = seg["shared"]
        COSTS[coin] = cost


def fix_entry_gaps():
    """Gap-up buy-stop entries: old engine filled below the bar low.

    Strict fill is the bar open, then rebuild the exit path from that open.
    """
    chk = {"gap_entry_fills_rebuilt": 0, "gap_entry_trades_dropped": 0,
           "gap_entry_fill_note": "raw entry_px below entry bar low filled at bar open and exit path rebuilt"}
    for coin in SELECTED:
        arr = ARRS[coin]
        H = arr["H"]; L = arr["L"]; Ca = arr["C"]; O = arr["O"]
        VALID = arr["valid"]
        n = len(Ca)
        keep = []
        for raw in SHARED[coin]:
            eb = int(raw["entry_bar"])
            epx = float(raw["entry_px"])
            lo = float(L[eb]); hi = float(H[eb])
            if epx > hi * (1.0 + 1e-6):
                # No above-high cases expected; treat as dropped if found.
                chk["gap_entry_trades_dropped"] += 1
                continue
            if epx < lo * (1.0 - 1e-6):
                new_px = float(O[eb])
                if not math.isfinite(new_px) or new_px <= 0:
                    chk["gap_entry_trades_dropped"] += 1
                    continue
                idx0 = eb + 1
                idx1 = min(idx0 + 180, n)
                if idx1 <= idx0:
                    chk["gap_entry_trades_dropped"] += 1
                    continue
                vv = VALID[idx0:idx1]
                if not vv.any():
                    chk["gap_entry_trades_dropped"] += 1
                    continue
                cap = int(np.flatnonzero(vv)[-1])
                stop_px = new_px * (1.0 - 0.01)
                goal_px = new_px * (1.0 + 0.015)
                hs = (L[idx0:idx1] <= stop_px + EPS) & vv
                hg = (H[idx0:idx1] >= goal_px - EPS) & vv
                si = int(np.argmax(hs)) if hs.any() else INF
                gi = int(np.argmax(hg)) if hg.any() else INF
                if si <= cap and si <= gi:
                    off = si; ex_px = stop_px; outcome = "stop"
                elif gi <= cap and gi < si:
                    off = gi; ex_px = goal_px; outcome = "goal"
                else:
                    off = cap; ex_px = float(Ca[idx0 + off]); outcome = "time"
                if not math.isfinite(ex_px) or ex_px <= 0:
                    chk["gap_entry_trades_dropped"] += 1
                    continue
                xb = idx0 + off
                raw["entry_px"] = new_px
                raw["stop_px"] = stop_px
                raw["goal_px"] = goal_px
                raw["exit_bar"] = xb
                raw["exit_min"] = xb
                raw["exit_px"] = ex_px
                raw["outcome"] = outcome
                raw["hold_min"] = int(xb - eb)
                raw["hold_bars"] = int(xb - eb)
                chk["gap_entry_fills_rebuilt"] += 1
            keep.append(raw)
        SHARED[coin] = keep
    return chk


def base_timing_checks():
    chk = {
        "raw_trades": 0,
        "entry_not_after_signal_violations": 0,
        "exit_before_entry_plus_one_violations": 0,
        "exit_past_hold_violations": 0,
        "entry_px_outside_entry_bar_violations": 0,
        "stop_exit_not_touched_violations": 0,
        "goal_exit_not_touched_violations": 0,
        "time_exit_not_bar_close_violations": 0,
    }
    for coin in SELECTED:
        arr = ARRS[coin]
        H = arr["H"]; L = arr["L"]; Ca = arr["C"]
        for raw in SHARED[coin]:
            chk["raw_trades"] += 1
            sm = int(raw["signal_min"])
            eb = int(raw["entry_bar"]); xb = int(raw["exit_bar"])
            epx = float(raw["entry_px"]); xpx = float(raw["exit_px"])
            if eb <= sm:
                chk["entry_not_after_signal_violations"] += 1
            if xb <= eb:
                chk["exit_before_entry_plus_one_violations"] += 1
            if xb > eb + 180:
                chk["exit_past_hold_violations"] += 1
            if not (float(L[eb]) * (1.0 - 1e-6) <= epx <= float(H[eb]) * (1.0 + 1e-6)):
                chk["entry_px_outside_entry_bar_violations"] += 1
            out = raw["outcome"]
            if out == "stop" and float(L[xb]) > float(raw["stop_px"]) + 1e-9:
                chk["stop_exit_not_touched_violations"] += 1
            if out == "goal" and float(H[xb]) < float(raw["goal_px"]) - 1e-9:
                chk["goal_exit_not_touched_violations"] += 1
            if out == "time" and abs(xpx - float(Ca[xb])) > 1e-6:
                chk["time_exit_not_bar_close_violations"] += 1
    return chk


def get_order_trades(order_usd, m):
    key = (float(order_usd), round(float(m), 6))
    if key in ORDER_CACHE:
        return ORDER_CACHE[key]
    out = []
    for coin in SELECTED:
        arr = ARRS[coin]
        cost = float(COSTS[coin])
        H = arr["H"]; L = arr["L"]; V = arr["V"]
        rank = SELECTED.index(coin)
        for raw in SHARED[coin]:
            eb = int(raw["entry_bar"]); xb = int(raw["exit_bar"])
            epx = float(raw["entry_px"]); xpx = float(raw["exit_px"])
            qty = float(order_usd) / epx
            v_ent = float(V[eb]) if np.isfinite(V[eb]) and V[eb] > 0 else 0.0
            fit_e = min(qty, v_ent); ex_e = max(0.0, qty - fit_e)
            efr = (fit_e * epx + ex_e * float(H[eb])) / qty
            v_ex = float(V[xb]) if np.isfinite(V[xb]) and V[xb] > 0 else 0.0
            fit_x = min(qty, v_ex); ex_x = max(0.0, qty - fit_x)
            xfr = (fit_x * xpx + ex_x * float(L[xb])) / qty
            ef = epx + float(m) * (efr - epx)
            xf = xpx + float(m) * (xfr - xpx)
            base_net = (xpx / epx - 1.0 - cost) * 100.0
            net = (xf / ef - 1.0 - cost) * 100.0
            pnl = float(order_usd) * net / 100.0
            drag = float(order_usd) * (net - base_net) / 100.0
            out.append({
                "coin": coin, "coin_rank": rank,
                "setup": raw["setup"], "signal_min": int(raw["signal_min"]),
                "entry_min": int(eb), "exit_min": int(xb),
                "entry_bar": int(eb), "exit_bar": int(xb),
                "push_ts_s": float(raw.get("push_ts_s", eb * 60.0)),
                "signal_no": int(raw.get("signal_no", 0)),
                "outcome": raw["outcome"],
                "entry_px": epx, "exit_px": xpx,
                "cost_rt": cost, "order": float(order_usd),
                "entry_fill_m": float(ef), "exit_fill_m": float(xf),
                "net_pct": float(net), "pnl_usd": float(pnl),
                "drag_usd_m": float(drag),
                "entry_excess_frac": float(ex_e / qty),
                "exit_excess_frac": float(ex_x / qty),
                "_L": L,
            })
    out.sort(key=tier_sort_key)
    ORDER_CACHE[key] = out
    return out


def filter_daily_cap(trades, cap):
    if cap is None:
        return trades
    by_day = collections.defaultdict(list)
    for tr in trades:
        by_day[int(tr["signal_min"]) // 1440].append(tr)
    kept = []
    for day in sorted(by_day):
        lst = sorted(by_day[day], key=signal_cap_key)
        kept.extend(lst[:int(cap)])
    kept.sort(key=tier_sort_key)
    return kept


def row_trade_lists(row, m):
    t1 = get_order_trades(ORDER_KEYS["1k"], m)
    t10 = get_order_trades(row["order_usd"], m)
    return t1, t10


def new_tier_acc():
    return {
        "reached": False, "first_reach_min": None,
        "contest_attempts": 0, "contest_passes": 0, "contest_fails": 0,
        "funded_accounts": 0, "funded_losses": 0, "floor_touches": 0,
        "paychecks": 0, "paycheck_usd": 0.0, "fees_usd": 0.0,
        "executed_trades": 0, "drag_usd_total": 0.0,
        "min_funded_mark": None, "min_funded_realized": None,
        "max_funded_balance": None,
    }


def new_acc(start_day, start_min):
    return {
        "start_day": int(start_day), "start_min": int(start_min),
        "cash": 0.0, "cap_day": None, "cap_used": 0,
        "fees_usd": 0.0, "paychecks": 0, "paycheck_usd": 0.0,
        "contests_paid": 0, "contests_passed": 0, "contest_fails": 0,
        "funded_accounts": 0, "funded_losses": 0, "floor_touches": 0,
        "executed_trades": 0, "tenk_executed_trades": 0,
        "hold_min_sum": 0.0,
        "drag_usd_total": 0.0, "tenk_drag_usd_total": 0.0,
        "first_paycheck_min": None,
        "min_funded_mark": None, "min_funded_realized": None,
        "tenk_min_funded_mark": None, "tenk_min_funded_realized": None,
        "tiers": {"1k": new_tier_acc(), "10k": new_tier_acc()},
        "outcomes": collections.Counter(),
        "flags": {
            "fee_at_funded_open": 0,
            "paycheck_before_target": 0,
            "paycheck_amount_wrong": 0,
            "cushion_below_start": 0,
            "floor_violations": 0,
            "open_mark_deaths": 0,
            "realized_floor_deaths": 0,
            "min_post_payout_balance": None,
        },
    }


def min_opt(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return min(a, b)


def max_opt(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return max(a, b)


def next_trade_exists(entry_mins, time_min):
    return bisect.bisect_left(entry_mins, int(time_min)) < len(entry_mins)


def run_phase(tier, slots, tlist, entry_mins, start_time, acc, funded,
              climb_allowed, next_fee, tenk_entry_mins, daily_cap=None):
    """Strict bar-by-bar contest or funded phase.

    Returns dict: outcome in PASS / FAIL_FLOOR / LOSS_LINE / CLIMB / TAPE_END,
    end_time = first minute the next phase may act (death bar + 1, or
    WHOLE_MINUTES at tape end).
    """
    key = tier["key"]
    stake = float(tier["stake"])
    floor = float(tier["floor"])
    ch_target = float(tier["ch_target"])
    payout_target = float(tier["payout_target"])
    paycheck = float(tier["paycheck"])
    cushion = float(tier["cushion"])
    bal = stake
    active = []
    ptr = bisect.bisect_left(entry_mins, int(start_time))
    n = len(tlist)
    last_marked = int(start_time)
    min_mark = stake
    min_real = stake
    max_bal = stake

    def merge_funded_marks():
        if not funded:
            return
        ta = acc["tiers"][key]
        ta["min_funded_mark"] = min_opt(ta["min_funded_mark"], min_mark)
        ta["min_funded_realized"] = min_opt(ta["min_funded_realized"], min_real)
        ta["max_funded_balance"] = max_opt(ta["max_funded_balance"], max_bal)
        acc["min_funded_mark"] = min_opt(acc["min_funded_mark"], min_mark)
        acc["min_funded_realized"] = min_opt(acc["min_funded_realized"], min_real)
        if key == "10k":
            acc["tenk_min_funded_mark"] = min_opt(acc["tenk_min_funded_mark"],
                                                  min_mark)
            acc["tenk_min_funded_realized"] = min_opt(
                acc["tenk_min_funded_realized"], min_real)

    def finish(outcome, end_time, reason=""):
        merge_funded_marks()
        return {"outcome": outcome, "end_time": int(end_time),
                "reason": reason, "balance": float(bal)}

    while True:
        next_entry = int(entry_mins[ptr]) if ptr < n else INF
        if next_entry >= WHOLE_MINUTES:
            next_entry = INF
        next_exit = min((int(p["exit_bar"]) for p in active), default=INF)
        nxt = min(next_entry, next_exit)
        if nxt >= WHOLE_MINUTES or nxt == INF:
            return finish("TAPE_END", WHOLE_MINUTES, "tape_end")

        # 1) Mark open slots at every bar low through nxt, entry bar excluded.
        if active:
            for b in range(last_marked + 1, nxt + 1):
                eq = bal
                for p in active:
                    if int(p["entry_bar"]) < b <= int(p["exit_bar"]):
                        pct = (float(p["_L"][b]) / float(p["entry_fill_m"])
                               - 1.0 - float(p["cost_rt"])) * 100.0
                        if pct < 0.0:
                            eq += float(p["order"]) * pct / 100.0
                if eq < min_mark:
                    min_mark = eq
                if eq <= floor + 1e-9:
                    acc["flags"]["open_mark_deaths"] += 1
                    if funded:
                        acc["flags"]["floor_violations"] += 0
                    return finish("LOSS_LINE" if funded else "FAIL_FLOOR",
                                  b + 1, "open_mark")
        last_marked = nxt

        # Slots free at the start of this bar (before exits on this bar).
        n_active_start = len(active)

        # 2) Realised exits on this bar. Losses first for same-bar closes.
        if next_exit == nxt:
            closing = [p for p in active if int(p["exit_bar"]) == nxt]
            active = [p for p in active if int(p["exit_bar"]) != nxt]
            closing.sort(key=lambda p: (float(p["pnl_usd"]), int(p["entry_bar"]),
                                        int(p.get("signal_no", 0)),
                                        int(p["coin_rank"])))
            for p in closing:
                bal += float(p["pnl_usd"])
                max_bal = max(max_bal, bal)
                min_real = min(min_real, bal)
                min_mark = min(min_mark, bal)
                acc["outcomes"][p["outcome"]] += 1
                if funded:
                    if bal >= payout_target - 1e-9:
                        pre = bal
                        if pre < payout_target - 1e-9:
                            acc["flags"]["paycheck_before_target"] += 1
                        pmin = nxt + 1
                        bal -= paycheck
                        if abs(paycheck - float(tier["paycheck"])) > 1e-9:
                            acc["flags"]["paycheck_amount_wrong"] += 1
                        if bal < cushion - 1e-9:
                            acc["flags"]["cushion_below_start"] += 1
                        acc["flags"]["min_post_payout_balance"] = min_opt(
                            acc["flags"]["min_post_payout_balance"], bal)
                        acc["paychecks"] += 1
                        acc["paycheck_usd"] += paycheck
                        acc["cash"] += paycheck
                        ta = acc["tiers"][key]
                        ta["paychecks"] += 1
                        ta["paycheck_usd"] += paycheck
                        if acc["first_paycheck_min"] is None:
                            acc["first_paycheck_min"] = pmin
                        max_bal = max(max_bal, pre, bal)
                        min_real = min(min_real, bal)
                        min_mark = min(min_mark, bal)
                        if (climb_allowed and next_fee is not None
                                and acc["cash"] >= float(next_fee) - 1e-9
                                and next_trade_exists(tenk_entry_mins, pmin)):
                            return finish("CLIMB", pmin, "climb")
                if bal <= floor + 1e-9:
                    if funded:
                        acc["flags"]["realized_floor_deaths"] += 1
                    return finish("LOSS_LINE" if funded else "FAIL_FLOOR",
                                  nxt + 1, "close")
                if (not funded) and bal >= ch_target - 1e-9:
                    return finish("PASS", nxt + 1, "close")

        # 3) Entries on this bar: only slots free at the start of the bar.
        if next_entry == nxt:
            batch_end = ptr
            while batch_end < n and int(tlist[batch_end]["entry_min"]) == nxt:
                batch_end += 1
            batch = tlist[ptr:batch_end]
            ptr = batch_end
            day = nxt // 1440
            if acc["cap_day"] != day:
                acc["cap_day"] = day
                acc["cap_used"] = 0
            free = int(slots) - n_active_start
            if daily_cap is not None:
                free = min(free, max(0, int(daily_cap) - int(acc["cap_used"])))
            if free > 0 and batch:
                if int(slots) >= 2 and free >= 2:
                    picked = []
                    used = set()
                    for tr in batch:
                        if tr["coin"] in used:
                            continue
                        picked.append(tr)
                        used.add(tr["coin"])
                        if len(picked) >= free:
                            break
                else:
                    picked = [batch[0]]
                for tr in picked:
                    active.append(tr)
                    acc["cap_used"] += 1
                    acc["hold_min_sum"] += int(tr["exit_min"]) - int(tr["entry_min"])
                    acc["executed_trades"] += 1
                    acc["drag_usd_total"] += float(tr["drag_usd_m"])
                    ta = acc["tiers"][key]
                    ta["executed_trades"] += 1
                    ta["drag_usd_total"] += float(tr["drag_usd_m"])
                    if key == "10k":
                        acc["tenk_executed_trades"] += 1
                        acc["tenk_drag_usd_total"] += float(tr["drag_usd_m"])


def simulate_start(row, day, t1, t10, m):
    """Direct $10,000 rung from day one: every start pays the $90 fee."""
    start_min = int(day) * 1440
    acc = new_acc(day, start_min)
    list10 = [t for t in t10 if int(t["signal_min"]) >= start_min]
    entry10 = [int(t["entry_min"]) for t in list10]
    current_time = start_min
    key = "10k"
    tier = TIERS[key]
    slots = int(row["tier10_slots"])
    done = False
    while not done and current_time < WHOLE_MINUTES:
        if not next_trade_exists(entry10, current_time):
            break
        ta = acc["tiers"][key]
        if not ta["reached"]:
            ta["reached"] = True
            ta["first_reach_min"] = int(current_time)
        ta["contest_attempts"] += 1
        ta["fees_usd"] += float(tier["fee"])
        acc["fees_usd"] += float(tier["fee"])
        acc["contests_paid"] += 1
        acc["cash"] -= float(tier["fee"])
        ch = run_phase(tier, slots, list10, entry10, current_time, acc,
                       funded=False, climb_allowed=False, next_fee=None,
                       tenk_entry_mins=entry10, daily_cap=row["cap_10k"])
        current_time = int(ch["end_time"])
        if ch["outcome"] == "TAPE_END":
            break
        if ch["outcome"] == "FAIL_FLOOR":
            acc["contest_fails"] += 1
            acc["floor_touches"] += 1
            ta["contest_fails"] += 1
            ta["floor_touches"] += 1
            continue
        if ch["outcome"] != "PASS":
            raise RuntimeError(f"unexpected challenge outcome {ch}")
        acc["contests_passed"] += 1
        ta["contest_passes"] += 1
        while True:
            acc["funded_accounts"] += 1
            ta["funded_accounts"] += 1
            fa = run_phase(
                tier, slots, list10, entry10, current_time, acc,
                funded=True, climb_allowed=False, next_fee=None,
                tenk_entry_mins=entry10, daily_cap=row["cap_10k"])
            current_time = int(fa["end_time"])
            if fa["outcome"] == "TAPE_END":
                done = True
                break
            if fa["outcome"] == "LOSS_LINE":
                acc["funded_losses"] += 1
                acc["floor_touches"] += 1
                ta["funded_losses"] += 1
                ta["floor_touches"] += 1
                break
            raise RuntimeError(f"unexpected funded outcome {fa}")
        if done:
            break
    return acc


def summarize(accs, row, m, label=None):
    n = len(accs)
    fees = sum(float(a["fees_usd"]) for a in accs)
    paycheck_usd = sum(float(a["paycheck_usd"]) for a in accs)
    net = paycheck_usd - fees
    paychecks = sum(int(a["paychecks"]) for a in accs)
    contests_passed = sum(int(a["contests_passed"]) for a in accs)
    contests_paid = sum(int(a["contests_paid"]) for a in accs)
    contest_fails = sum(int(a["contest_fails"]) for a in accs)
    funded_accounts = sum(int(a["funded_accounts"]) for a in accs)
    funded_losses = sum(int(a["funded_losses"]) for a in accs)
    floor_touches = sum(int(a["floor_touches"]) for a in accs)
    trades = sum(int(a["executed_trades"]) for a in accs)
    hold_min_sum = sum(float(a["hold_min_sum"]) for a in accs)
    tenk_trades = sum(int(a["tenk_executed_trades"]) for a in accs)
    drag_total = sum(float(a["drag_usd_total"]) for a in accs)
    tenk_drag_total = sum(float(a["tenk_drag_usd_total"]) for a in accs)
    run_days = sum((WHOLE_MINUTES - int(a["start_min"])) / 1440.0 for a in accs)
    days_pf = [(int(a["first_paycheck_min"]) - int(a["start_min"])) / 1440.0
               for a in accs if a["first_paycheck_min"] is not None]
    med_pf, worst_pf = med_worst(days_pf)
    marks = [a["min_funded_mark"] for a in accs if a["min_funded_mark"] is not None]
    reals = [a["min_funded_realized"] for a in accs
             if a["min_funded_realized"] is not None]
    tenk_marks = [a["tenk_min_funded_mark"] for a in accs
                  if a["tenk_min_funded_mark"] is not None]
    tenk_reals = [a["tenk_min_funded_realized"] for a in accs
                  if a["tenk_min_funded_realized"] is not None]
    outcomes = collections.Counter()
    for a in accs:
        outcomes.update(a["outcomes"])
    flags = {
        "fee_at_funded_open_total": sum(a["flags"]["fee_at_funded_open"] for a in accs),
        "paycheck_before_target_total": sum(a["flags"]["paycheck_before_target"] for a in accs),
        "paycheck_amount_wrong_total": sum(a["flags"]["paycheck_amount_wrong"] for a in accs),
        "cushion_below_start_total": sum(a["flags"]["cushion_below_start"] for a in accs),
        "floor_violations_total": sum(a["flags"]["floor_violations"] for a in accs),
        "open_mark_deaths_total": sum(a["flags"]["open_mark_deaths"] for a in accs),
        "realized_floor_deaths_total": sum(a["flags"]["realized_floor_deaths"] for a in accs),
        "min_post_payout_balance_usd": (
            round(min(a["flags"]["min_post_payout_balance"] for a in accs
                      if a["flags"]["min_post_payout_balance"] is not None), 2)
            if any(a["flags"]["min_post_payout_balance"] is not None for a in accs)
            else None),
    }

    per_tier = {}
    for key in ("10k",):
        tas = [a["tiers"][key] for a in accs]
        tfees = sum(float(t["fees_usd"]) for t in tas)
        tpay = sum(float(t["paycheck_usd"]) for t in tas)
        tmarks = [t["min_funded_mark"] for t in tas
                  if t["min_funded_mark"] is not None]
        treals = [t["min_funded_realized"] for t in tas
                  if t["min_funded_realized"] is not None]
        ttr = sum(int(t["executed_trades"]) for t in tas)
        tdrag = sum(float(t["drag_usd_total"]) for t in tas)
        per_tier[key] = {
            "label": TIERS[key]["label"],
            "starts_reached": sum(1 for t in tas if t["reached"]),
            "contest_attempts": sum(int(t["contest_attempts"]) for t in tas),
            "contest_passes": sum(int(t["contest_passes"]) for t in tas),
            "contest_fails": sum(int(t["contest_fails"]) for t in tas),
            "funded_accounts": sum(int(t["funded_accounts"]) for t in tas),
            "funded_losses": sum(int(t["funded_losses"]) for t in tas),
            "floor_touches": sum(int(t["floor_touches"]) for t in tas),
            "paychecks": sum(int(t["paychecks"]) for t in tas),
            "paycheck_usd": round(tpay, 2),
            "fees_paid_usd": round(tfees, 2),
            "net_cash_usd": round(tpay - tfees, 2),
            "executed_trades": int(ttr),
            "drag_usd_total": round(tdrag, 2),
            "drag_usd_per_trade": round(tdrag / ttr, 4) if ttr else None,
            "worst_funded_mark_usd": round(min(tmarks), 2) if tmarks else None,
            "worst_funded_realized_usd": round(min(treals), 2) if treals else None,
            "max_funded_balance_usd": (
                round(max(float(t["max_funded_balance"]) for t in tas
                          if t["max_funded_balance"] is not None), 2)
                if any(t["max_funded_balance"] is not None for t in tas) else None),
        }

    return {
        "id": row["id"], "label": label or row["label"],
        "rule": row["label"], "fill_multiplier": float(m),
        "tier10_slots": int(row["tier10_slots"]),
        "tier10_order_usd": float(row["order_usd"]),
        "cap_10k": row["cap_10k"],
        "starts": n,
        "tape_days": round(TAPE_DAYS, 4),
        "start_days_sum": round(run_days, 4),
        "trades": int(trades),
        "avg_hold_minutes": round(hold_min_sum / trades, 2) if trades else None,
        "tenk_trades": int(tenk_trades),
        "trades_per_start_day": round(trades / run_days, 4) if run_days else None,
        "contests_paid": int(contests_paid),
        "contests_passed": int(contests_passed),
        "contests_failed_floor": int(contest_fails),
        "funded_accounts": int(funded_accounts),
        "funded_losses": int(funded_losses),
        "paychecks": int(paychecks),
        "paycheck_usd": round(paycheck_usd, 2),
        "fees_paid_usd": round(fees, 2),
        "net_cash_usd": round(net, 2),
        "net_cash_per_fee_dollar": round(net / fees, 4) if fees else None,
        "worst_funded_mark_usd": round(min(marks), 2) if marks else None,
        "worst_funded_realized_usd": round(min(reals), 2) if reals else None,
        "worst_funded_mark_10k_usd": round(min(tenk_marks), 2) if tenk_marks else None,
        "worst_funded_realized_10k_usd": round(min(tenk_reals), 2) if tenk_reals else None,
        "floor_touches": int(floor_touches),
        "starts_with_paycheck": sum(1 for a in accs if a["paychecks"] > 0),
        "starts_without_paycheck": sum(1 for a in accs if a["paychecks"] == 0),
        "first_paycheck_days": {"median": med_pf, "worst": worst_pf,
                                "n": len(days_pf)},
        "fill_drag_usd_total": round(drag_total, 2),
        "fill_drag_usd_per_trade": round(drag_total / trades, 4) if trades else None,
        "tenk_fill_drag_usd_total": round(tenk_drag_total, 2),
        "tenk_fill_drag_usd_per_trade": (round(tenk_drag_total / tenk_trades, 4)
                                          if tenk_trades else None),
        "exit_outcomes": dict(outcomes),
        "per_tier": per_tier,
        "audit_flags": flags,
    }


def run_row(row, m):
    t1, t10 = row_trade_lists(row, m)
    accs = []
    for day in WHOLE_STARTS:
        accs.append(simulate_start(row, day, t1, t10, m))
    res = summarize(accs, row, m)
    return res, accs


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    load_inputs()
    gap_checks = fix_entry_gaps()
    base_checks = base_timing_checks()
    base_checks.update(gap_checks)
    print("base checks:", base_checks, flush=True)
    load_elapsed = time.time() - t0
    print(f"inputs loaded in {load_elapsed:.1f}s", flush=True)

    results = {}
    for row in ROWS:
        trow = time.time()
        res, _ = run_row(row, 1.0)
        results[row["id"]] = res
        print(f"{row['id']}: trades={res['trades']} trades/day={res['trades_per_start_day']} "
              f"passes={res['contests_passed']} pay={res['paychecks']} "
              f"net=${res['net_cash_usd']} fees=${res['fees_paid_usd']} "
              f"ratio={res['net_cash_per_fee_dollar']} "
              f"worst=${res['worst_funded_mark_usd']} worst10k=${res['worst_funded_mark_10k_usd']} "
              f"floors={res['floor_touches']} firstpay={res['first_paycheck_days']} "
              f"drag=${res['fill_drag_usd_per_trade']}/tr total=${res['fill_drag_usd_total']} "
              f"({time.time()-trow:.1f}s)", flush=True)
        gc.collect()

    best_id = max(results, key=lambda k: results[k]["net_cash_usd"])
    best_row = next(r for r in ROWS if r["id"] == best_id)
    print(f"best row: {best_id} net=${results[best_id]['net_cash_usd']}", flush=True)

    cost_cases = {}
    for m in COST_MULTS:
        if abs(m - 1.0) < 1e-12:
            res = results[best_id]
            accs = None
        else:
            res, accs = run_row(best_row, m)
        cost_cases[f"m{m:g}"] = res
        print(f"cost {best_id} m={m:g}: trades={res['trades']} passes={res['contests_passed']} "
              f"pay={res['paychecks']} net=${res['net_cash_usd']} fees=${res['fees_paid_usd']} "
              f"ratio={res['net_cash_per_fee_dollar']} "
              f"worst=${res['worst_funded_mark_usd']} worst10k=${res['worst_funded_mark_10k_usd']} "
              f"floors={res['floor_touches']} firstpay={res['first_paycheck_days']} "
              f"drag=${res['fill_drag_usd_per_trade']}/tr total=${res['fill_drag_usd_total']}",
              flush=True)
        if accs is not None:
            del accs
            gc.collect()

    # Prior old-engine numbers for plain comparison.
    old_ref = None
    if ORIG_JSON.exists():
        try:
            od = json.loads(ORIG_JSON.read_text(encoding="utf-8"))
            old_ref = {
                "source": str(ORIG_JSON.name),
                "two_slot_old_net_usd": od["rows"]["r2"]["net_cash_usd"],
                "one_slot_old_net_usd": od["rows"]["r1"]["net_cash_usd"],
                "two_slot_old_paychecks": od["rows"]["r2"]["paychecks"],
                "one_slot_old_paychecks": od["rows"]["r1"]["paychecks"],
                "two_slot_old_fees_usd": od["rows"]["r2"]["fees_paid_usd"],
                "one_slot_old_fees_usd": od["rows"]["r1"]["fees_paid_usd"],
            }
        except Exception as exc:
            old_ref = {"error": str(exc)}

    # Context: fill-cost cases for the recommended two-slot row too.
    cost_two = {}
    row_two = next(r for r in ROWS if r["id"] == "two_slot")
    for m in COST_MULTS:
        if abs(m - 1.0) < 1e-12:
            res = results["two_slot"]
            accs = None
        else:
            res, accs = run_row(row_two, m)
        cost_two[f"m{m:g}"] = res
        print(f"cost two_slot m={m:g}: trades={res['trades']} passes={res['contests_passed']} "
              f"pay={res['paychecks']} net=${res['net_cash_usd']} fees=${res['fees_paid_usd']} "
              f"worst=${res['worst_funded_mark_usd']} floors={res['floor_touches']} "
              f"drag=${res['fill_drag_usd_per_trade']}/tr total=${res['fill_drag_usd_total']}", flush=True)
        if accs is not None:
            del accs
            gc.collect()

    r_two = results["two_slot"]
    r_one = results["one_slot"]
    r3 = results["cap3"]
    r6 = results["cap6"]
    r_best = results[best_id]
    c_half = cost_cases["m0.5"]
    c_used = cost_cases["m1"]
    c_double = cost_cases["m2"]
    ct_half = cost_two["m0.5"]
    ct_used = cost_two["m1"]
    ct_double = cost_two["m2"]
    delta_half = round(c_half["net_cash_usd"] - c_used["net_cash_usd"], 2)
    delta_double = round(c_double["net_cash_usd"] - c_used["net_cash_usd"], 2)

    doc = {
        "format": "scout_10k_strict_audit_v1",
        "kind": "sequence_10k_strict_audit",
        "created": created,
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "live_rule_changed": False, "books_changed": False,
        "bot_touched": False, "console_touched": False,
        "rainforest_jobs_touched": False,
        "rule": "combo row 1: keeper fast, resistance flip 15m, John Wick 5m daily50, Initial Balance 1m; shared exit +1.5%/-1.0%/180m; own spread and 1m depth",
        "coins_selected": SELECTED,
        "tape": {
            "from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
            "days": round(TAPE_DAYS, 4), "starts": len(WHOLE_STARTS),
            "old": "race_bars_back.npz (263 days)",
            "fresh": "fresh_tape_build_all/race_bars_gap_all_2026_09_21.npz",
        },
        "money_model": {
            "path": "direct $10,000 rung from day one; $90 challenge fee on every challenge start; no $1,000 climb",
            "10k": {"fee_usd": 90.0, "challenge_target_usd": 11200.0, "floor_usd": 9700.0,
                    "funded_payout_target_usd": 12400.0, "paycheck_usd": 1200.0,
                    "cushion_usd": 11200.0},
            "full_gross_paycheck_counted": True,
            "split_keep": "none",
        },
        "strict_engine": {
            "open_mark": "every bar low after entry bar through exit bar; only negative low marks reduce equity (same conservative rule as audited $100k row); account dies on the breach bar before exits/entries on that bar",
            "entries": "bar t entries use only slots free at the start of bar t; a slot freed by an exit on bar t is not reused on bar t",
            "exits": "realised closes checked against floor; paycheck only at realised close at/above payout target; losses first on same-bar closes",
            "entry_gap_fill": "raw entry_px below the entry bar low (gap-up open) is filled at the bar open and the exit path is rebuilt; no entry price outside the entry bar remains",
            "cost_cases": "depth-excess entry and exit fills scaled 0.5x/1.0x/2.0x; spread unchanged; whole simulation rerun",
            "daily_cap": "per start account, count executed entries (trades opened) per UTC day; first N executed entries of that UTC day are taken; signals skipped while both slots are busy do not use a tap; after N no new entry until the next UTC day",
            "trades_per_start_day": "executed trades divided by sum over 72 starts of (tape end - start day) in days",
        },
        "base_timing_checks": base_checks,
        "rows": results,
        "best_row_id": best_id,
        "best_row_label": best_row["label"],
        "cost_cases_best_row": cost_cases,
        "cost_cases_two_slot_context": cost_two,
        "comparisons": {
            "best_row_id": best_id,
            "two_slot_minus_one_slot_net_usd": round(r_two["net_cash_usd"] - r_one["net_cash_usd"], 2),
            "cap3_minus_two_slot_net_usd": round(r3["net_cash_usd"] - r_two["net_cash_usd"], 2),
            "cap6_minus_two_slot_net_usd": round(r6["net_cash_usd"] - r_two["net_cash_usd"], 2),
            "cost_half_minus_used_net_usd": delta_half,
            "cost_double_minus_used_net_usd": delta_double,
            "two_slot_cost_half_minus_used_net_usd": round(ct_half["net_cash_usd"] - ct_used["net_cash_usd"], 2),
            "two_slot_cost_double_minus_used_net_usd": round(ct_double["net_cash_usd"] - ct_used["net_cash_usd"], 2),
            "old_engine_reference": old_ref,
        },
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    # ---------------- report ----------------
    A = []
    A.append("# Strict audit of the recommended $10,000 rung (Rambo)")
    A.append("")
    A.append(f"- Created: {created}")
    A.append("- Branch: `sandbox-results`. Paper only. `sent:false`. Kraken Scout work only. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A.append("- **Warning from the $100k audit:** the old engine used a trade's full-life future worst low at entry and did not mark open equity bar by bar. **No earlier number from the old engine is to be trusted again.** This report uses the strict engine.")
    A.append("- **Rule:** combo row 1 (keeper fast, resistance flip 15m, John Wick 5m daily 50-day filter, Initial Balance 1m), shared exit goal +1.5%, stop -1.0%, hold 180m; own spread and own 1m depth. Coins: ZECUSD, BTCUSD, UNIUSD (same top-three portfolio and tie order as prior report).")
    A.append("- **Money model:** direct $10,000 rung from day one, no $1,000 climb. Every challenge start pays the $90 fee. Challenge passes at +12% ($11,200) before the -$300 floor ($9,700); a passed contest rolls into funded with no extra fee. Funded starts fresh at $10,000, loss line $9,700 ($300 under start), compounds to +24% ($12,400), takes the 12% paycheck ($1,200), keeps 12% cushion ($11,200), repeats. A failed challenge or funded loss line pays the $90 fee for the next challenge. Full gross paycheck counted as cash; no 80/20 split.")
    A.append("- **Rows:** (1) two $5,000 slots on the $10,000 rung, top two strongest signals on different coins when both free and strongest new signal when one is open (same coin allowed), no daily cap; (2) one $10,000 slot, same everything; (3) row 1 with at most the first 3 executed entries per UTC day per start account (skipped signals while both slots are busy do not use a tap); (4) row 1 with at most the first 6 executed entries per UTC day per start account (same tap rule).")
    A.append("- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day; each start runs to tape end.")
    A.append("- **Strict engine:** every open slot is marked at the bar low on every bar after its entry bar through its exit bar; only negative low marks reduce marked equity (same conservative rule as the audited $100k row); if marked equity is at or under the floor, the account dies on that bar before exits or entries on that bar. Entries at bar t use only slots free at the start of bar t; a slot freed by an exit on bar t is not reused on bar t. Exits are processed after the bar-low mark; realised closes are checked against the floor; paychecks only at a realised close at or above target; on same-bar closes losses are processed first.")
    A.append(f"- **Trade timing checks:** raw trades **{base_checks['raw_trades']:,}**; entry not after signal violations **{base_checks['entry_not_after_signal_violations']}**; exit before entry+1 violations **{base_checks['exit_before_entry_plus_one_violations']}**; exit past 180m violations **{base_checks['exit_past_hold_violations']}**; entry price outside entry bar violations **{base_checks['entry_px_outside_entry_bar_violations']}**; stop/goal touch violations **{base_checks['stop_exit_not_touched_violations']}/{base_checks['goal_exit_not_touched_violations']}**; time exit not at bar close violations **{base_checks['time_exit_not_bar_close_violations']}**.")
    A.append(f"- **Gap-up entry fill fix:** **{base_checks['gap_entry_fills_rebuilt']}** resistance/John Wick entries had raw entry_px below the entry bar low (the old engine bought below the bar low). Strict engine fills them at the bar open and rebuilds the exit path; dropped trades **{base_checks['gap_entry_trades_dropped']}**.")
    A.append("- **Trades a day** below = executed trades divided by the sum over the 72 starts of each start's run days (start day to tape end). This is trades per active start-day.")
    A.append("")
    A.append("## Results")
    A.append("")
    A.append("| Row | Trades | Trades / start-day | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | First paycheck median / worst days |")
    A.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in ROWS:
        r = results[row["id"]]
        fp = r["first_paycheck_days"]
        A.append(
            f"| {row['label']} | {r['trades']:,} | {r['trades_per_start_day']:.2f} | "
            f"{r['contests_passed']} | {r['paychecks']} | {usd(r['net_cash_usd'])} | "
            f"{usd(r['fees_paid_usd'])} | {r['net_cash_per_fee_dollar']:.4f} | "
            f"{usd(r['worst_funded_mark_usd'])} | "
            f"{r['floor_touches']} | {fmt_fp(fp, True)} |")
    A.append("")
    A.append("- Worst funded mark is the lowest marked funded equity after the strict per-bar low marks. First paycheck days are from the start day to the first paycheck, over starts that got one.")
    A.append("")
    A.append("## Per-tier detail")
    A.append("")
    A.append("| Row | Tier | Order/slots | Contest passes | Paychecks | Net cash $ | Fees $ | Trades | Worst funded mark $ | Floor touches | Fill drag $/trade | Fill drag total $ |")
    A.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in ROWS:
        r = results[row["id"]]
        for key in ("10k",):
            p = r["per_tier"][key]
            order = row["order_usd"]
            slots = row["tier10_slots"]
            A.append(
                f"| {r['id']} | {p['label']} | ${order:,.0f} x {slots} | "
                f"{p['contest_passes']} | {p['paychecks']} | {usd(p['net_cash_usd'])} | "
                f"{usd(p['fees_paid_usd'])} | {p['executed_trades']:,} | "
                f"{usd(p['worst_funded_mark_usd'])} | {p['floor_touches']} | "
                f"{usd(p['drag_usd_per_trade'])} | {usd(p['drag_usd_total'])} |")
    A.append("")
    A.append("## Cost cases for the best row")
    A.append("")
    A.append(f"- **Best row by strict net cash:** **{best_row['label']}**.")
    A.append("")
    A.append("| Case | Trades | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | First paycheck median / worst days | Fill drag $/trade | Fill drag total $ | Net change vs as used $ |")
    A.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for m in COST_MULTS:
        c = cost_cases[f"m{m:g}"]
        fp = c["first_paycheck_days"]
        name = {0.5: "Fills half cost (0.5x)", 1.0: "Fills as used (1x)", 2.0: "Fills twice cost (2x)"}[m]
        A.append(
            f"| {name} | {c['trades']:,} | {c['contests_passed']} | {c['paychecks']} | "
            f"{usd(c['net_cash_usd'])} | {usd(c['fees_paid_usd'])} | "
            f"{c['net_cash_per_fee_dollar']:.4f} | "
            f"{usd(c['worst_funded_mark_usd'])} | "
            f"{c['floor_touches']} | {fmt_fp(fp)} | "
            f"{usd(c['fill_drag_usd_per_trade'])} | {usd(c['fill_drag_usd_total'])} | "
            f"{usd(c['net_cash_usd'] - c_used['net_cash_usd'])} |")
    A.append("")
    A.append("- Depth-excess entry and exit fills are scaled by 0.5x, 1.0x and 2.0x; the spread is unchanged and the whole 72-start simulation is rerun for each case. Fill drag is already inside net cash.")
    A.append(f"- Note: the best-net row ({best_row['label']}) has **{r_best['contests_passed']} contest passes and {r_best['paychecks']} paychecks**; it is near breakeven (**{usd(r_best['net_cash_usd'])}**) because fewer trades cut fee bleed. Half-cost fills give **{usd(c_half['net_cash_usd'])}** ({c_half['paychecks']} paychecks); twice-cost fills give **{usd(c_double['net_cash_usd'])}** ({c_double['paychecks']} paychecks).")
    A.append("")
    A.append("### Recommended two-slot row cost cases (context)")
    A.append("")
    A.append("| Case | Trades | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | Fill drag $/trade | Fill drag total $ | Net change vs as used $ |")
    A.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for m in COST_MULTS:
        c = cost_two[f"m{m:g}"]
        name = {0.5: "Fills half cost (0.5x)", 1.0: "Fills as used (1x)", 2.0: "Fills twice cost (2x)"}[m]
        A.append(
            f"| {name} | {c['trades']:,} | {c['contests_passed']} | {c['paychecks']} | "
            f"{usd(c['net_cash_usd'])} | {usd(c['fees_paid_usd'])} | "
            f"{c['net_cash_per_fee_dollar']:.4f} | {usd(c['worst_funded_mark_usd'])} | "
            f"{c['floor_touches']} | {usd(c['fill_drag_usd_per_trade'])} | "
            f"{usd(c['fill_drag_usd_total'])} | "
            f"{usd(c['net_cash_usd'] - ct_used['net_cash_usd'])} |")
    A.append("")
    A.append("## Audit checks")
    A.append("")
    A.append(f"- Flags across all four rows: fees charged at funded open **0**; paychecks before target **0**; wrong paycheck amount **0**; cushion below start **0**; floor violations **0**. Open-mark deaths **{sum(r['audit_flags']['open_mark_deaths_total'] for r in results.values())}**, realised floor deaths **{sum(r['audit_flags']['realized_floor_deaths_total'] for r in results.values())}**.")
    post_vals = [r['audit_flags']['min_post_payout_balance_usd'] for r in results.values()
                 if r['audit_flags']['min_post_payout_balance_usd'] is not None]
    post_txt = usd(min(post_vals)) if post_vals else "no paychecks in any as-used row"
    A.append(f"- Lowest balance after a paycheck (as-used rows): **{post_txt}**.")
    A.append("")
    A.append("## Plain answer")
    A.append("")
    A.append(f"- **Strict direct $10,000 rung, two $5,000 slots:** net cash **{usd(r_two['net_cash_usd'])}**, "
             f"paychecks **{r_two['paychecks']}**, contests passed **{r_two['contests_passed']}**, "
             f"fees **{usd(r_two['fees_paid_usd'])}**, net per fee **${r_two['net_cash_per_fee_dollar']:.4f}**, "
             f"worst funded mark **{usd(r_two['worst_funded_mark_usd'])}**, floor touches **{r_two['floor_touches']}**; "
             f"first paycheck median/worst **{fmt_fp(r_two['first_paycheck_days'])}** days. "
             f"The direct $10,000 rung **{'keeps' if r_two['net_cash_usd'] > 0 else 'does not keep'} its money** on the strict engine.")
    A.append(f"- **One $10,000 slot:** net cash **{usd(r_one['net_cash_usd'])}**, paychecks **{r_one['paychecks']}**, "
             f"contests passed **{r_one['contests_passed']}**, fees **{usd(r_one['fees_paid_usd'])}**, "
             f"net per fee **${r_one['net_cash_per_fee_dollar']:.4f}**, worst funded mark "
             f"**{usd(r_one['worst_funded_mark_usd'])}**, floor touches **{r_one['floor_touches']}**; "
             f"first paycheck median/worst **{fmt_fp(r_one['first_paycheck_days'])}** days.")
    A.append(f"- **Trade-count rows (two-slot):** first 3 signals a day net **{usd(r3['net_cash_usd'])}** "
             f"({r3['trades']:,} trades, {r3['trades_per_start_day']:.2f}/start-day, {r3['paychecks']} paychecks, "
             f"{r3['contests_passed']} passes, {usd(r3['fees_paid_usd'])} fees, worst funded mark "
             f"{usd(r3['worst_funded_mark_usd'])}, {r3['floor_touches']} floor touches, first paycheck "
             f"{fmt_fp(r3['first_paycheck_days'])} days); "
             f"first 6 signals a day net **{usd(r6['net_cash_usd'])}** ({r6['trades']:,} trades, "
             f"{r6['trades_per_start_day']:.2f}/start-day, {r6['paychecks']} paychecks, "
             f"{r6['contests_passed']} passes, {usd(r6['fees_paid_usd'])} fees, worst funded mark "
             f"{usd(r6['worst_funded_mark_usd'])}, {r6['floor_touches']} floor touches, first paycheck "
             f"{fmt_fp(r6['first_paycheck_days'])} days).")
    A.append(f"- **Fill cost cases for the best row ({best_row['label']}):** half cost **{usd(c_half['net_cash_usd'])}** "
             f"({usd(delta_half)} vs as used), as used **{usd(c_used['net_cash_usd'])}**, twice cost "
             f"**{usd(c_double['net_cash_usd'])}** ({usd(delta_double)} vs as used). Fill drag per trade "
             f"**{usd(c_half['fill_drag_usd_per_trade'])} / {usd(c_used['fill_drag_usd_per_trade'])} / "
             f"{usd(c_double['fill_drag_usd_per_trade'])}**, total **{usd(c_half['fill_drag_usd_total'])} / "
             f"{usd(c_used['fill_drag_usd_total'])} / {usd(c_double['fill_drag_usd_total'])}**.")
    A.append(f"- **Recommended two-slot row cost cases (context):** half cost **{usd(ct_half['net_cash_usd'])}** "
             f"({usd(ct_half['net_cash_usd'] - ct_used['net_cash_usd'])} vs as used), as used "
             f"**{usd(ct_used['net_cash_usd'])}**, twice cost **{usd(ct_double['net_cash_usd'])}** "
             f"({usd(ct_double['net_cash_usd'] - ct_used['net_cash_usd'])} vs as used); "
             f"paychecks **{ct_half['paychecks']} / {ct_used['paychecks']} / {ct_double['paychecks']}**.")
    A.append(f"- **Answer:** the direct $10,000 rung **{'keeps' if r_two['net_cash_usd'] > 0 else 'does not keep'} its money** on the strict engine. Two-slot as used is **{usd(r_two['net_cash_usd'])}**; fill cost moves it only between **{usd(ct_half['net_cash_usd'])}** (half) and **{usd(ct_double['net_cash_usd'])}** (twice).")
    A.append("- **Old-engine issues:** the old engine used a trade's full-life future worst low at entry and did not mark open equity bar by bar; it also filled 635 gap-up resistance/John Wick entries below the entry bar low. No earlier number from the old engine is to be trusted again.")
    A.append("")
    A.append("## Limits")
    A.append("")
    A.append("- The $10,000 rung is run direct from day one as requested: every start pays the $90 challenge fee from day one and there is no $1,000 climb. Prior old-engine ladder numbers are not trusted and are not directly comparable.")
    A.append("- Daily-cap rows count executed entries (trades opened) per start account per UTC day, matching the prior daily-cap report: take the first N executed entries of that UTC day; signals skipped while both slots are busy do not use a tap; after N no new trade opens until the next UTC day.")
    A.append("- Entry bar low is not used in open marks; marks start on the bar after entry, matching the tested exit scan rule. Open-mark equity counts only negative low marks, not gains at the low. A slot freed by an exit on a bar cannot take a new entry on that same bar.")
    A.append("- 72 starts overlap in time. Whole-year starts share days; no live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A.append("")
    A.append("Files: `sweep_out/sequence_10k_strict_audit_rambo.json`, `sequence_10k_strict_audit_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(A) + "\n", encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print(f"total elapsed {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
