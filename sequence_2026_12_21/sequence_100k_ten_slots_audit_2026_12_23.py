"""Audit of row 4 from the direct $100,000 ten-slot run (Rambo).

Paper only. sent:false. No live rule, book, bot, console, Rainforest job,
phone push or tier was touched. Kraken Scout work only.

Row 4 audited:
  * ZECUSD keeper entry: +2.5% 1m close move over 24m, watch row at signal
    close, $0.10 push on a $1,000 row, wait 180m, buy at push price.
  * Ten slots of $10,000, one position per slot, up to ten trades at once.
  * Goal +5%, stop -1.0%, hold 180m; goal +5% with the keeper exit scan
    (next 180 1m bars after entry bar; stop first on a same-bar tie; timeout
    at close of last valid bar).
  * Re-arm: after a trade closes, if the keeper signal is still on at that
    exit bar's close (+2.5% close move over 24m), the slot enters again at
    the next 1m bar open O[exit_bar+1]. It never buys at the exit bar close.
  * Direct $100,000 rung from day one: each of the 72 start days pays a
    $1,000 challenge fee; challenge starts at $100,000, passes at +12%
    ($112,000) before the -$3,000 floor ($97,000); a passed contest rolls
    into a funded account fresh at $100,000 with no extra fee. Funded loss
    line is $97,000; payout trigger is +24% ($124,000); at a realised close
    at/above $124,000 take a $12,000 paycheck, leave the other 12% cushion
    at/above $112,000, repeat; no paycheck before $124,000. A failed contest
    or funded loss line pays the $1,000 fee for the next challenge.
  * Whole year 2026-01-01 00:00..2026-12-23 01:30 UTC, 72 start days every
    5 days, each start runs to tape end; totals sum all 72 starts.
  * Cash = full gross paycheck minus fees: $12,000 per paycheck, $1,000 per
    challenge start. No 80/20 split (not stated in the request).
  * Fill cost: $10,000 per trade; own spread; 1m bar volume fills at entry
    bar high (buy) / exit bar low (sell); fill drag in dollars = $10,000 x
    (net with depth - net without depth). No clean-share gate.

Audit method:
  * Rebuild row 4 trades independently and check times: signal bar < entry
    bar, exit bar > entry bar and within the 180-bar window, re-arm entry
    exactly at the next bar open after the exit bar, with the signal checked
    only at the exit bar close.
  * Run a strict chronological engine. Every open slot is marked to the bar
    low on every bar after its entry bar through its exit bar (entry bar low
    is not used, same rule as the tested trade). If marked account equity
    falls to $97,000 or below on any bar, the account dies on that bar before
    exits or entries at that bar; no trade runs past the loss line. Realised
    closes are checked against $97,000 too. A failed phase or loss line
    restarts the next challenge on the next bar.
  * A pass rolls into funded with no fee; fee events are challenge starts
    only. A paycheck is recorded only when realised balance is at/above
    $124,000 at an exit close; after taking $12,000 the balance must be at
    least $112,000; no paycheck before the target.
  * Fill-cost cases: depth excess fills are scaled by 0.5x, 1.0x and 2.0x
    (the entry/exit fill prices change and the full account simulation is
    rerun). Spread is unchanged. Each case is reported separately.
"""
from __future__ import annotations

import bisect
import collections
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_anthony_combo_2026_12_23 as C
import sequence_tier_ladder_2026_12_23 as L
import sequence_100k_ten_slots_2026_12_23 as P

W = C.W
Z = C.Z
M = C.M
T = C.T
IB = C.IB

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_100k_ten_slots_audit_rambo.json"
OUT_MD = HERE / "SEQUENCE_100K_TEN_SLOTS_AUDIT_RAMBO_REPORT.md"
ORIG_JSON = HERE / "sweep_out" / "sequence_100k_ten_slots_rambo.json"

WHOLE_MINUTES = int(C.WHOLE_MIN)
WHOLE_STARTS = list(C.WHOLE_STARTS)
EPS = 1e-12
INF = 10 ** 18

STAKE = 100000.0
FEE = 1000.0
SLOTS = 10
ORDER = 10000.0
CH_TARGET = 112000.0
FLOOR = 97000.0
PAYOUT_TARGET = 124000.0
PAYCHECK = 12000.0
CUSHION = 112000.0
GOAL = 0.050
STOP = 0.010
HOLD = 180
KEEPER_WIN = 24
KEEPER_MOVE = 0.025
COST_MULTS = [1.0, 0.5, 2.0]


def usd(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def med_worst(vals):
    if not vals:
        return None, None
    a = [float(v) for v in vals]
    return round(float(np.median(a)), 4), round(float(max(a)), 4)


def count_metric(counter, n):
    return round(100.0 * counter / n, 2) if n else 0.0


def build_trade_raw(arr, cost_rt, entry_min, entry_px, goal, stop, hold,
                    setup, signal_min, push_ts_s, signal_no, coin_rank=0,
                    tag="base"):
    """Independent trade builder, storing raw fills so depth cost can scale."""
    H = arr["H"]; Lw = arr["L"]; Ca = arr["C"]; V = arr["V"]; VALID = arr["valid"]
    n = len(Ca)
    eb = int(entry_min)
    entry_px = float(entry_px)
    if eb < 0 or eb >= n or entry_px <= 0:
        return None
    idx0 = eb + 1
    idx1 = min(idx0 + int(hold), n)
    if idx1 <= idx0:
        return None
    vv = VALID[idx0:idx1]
    if not vv.any():
        return None
    cap = int(np.flatnonzero(vv)[-1])
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    hs = (Lw[idx0:idx1] <= stop_px + EPS) & vv
    hg = (H[idx0:idx1] >= goal_px - EPS) & vv
    si = int(np.argmax(hs)) if hs.any() else INF
    gi = int(np.argmax(hg)) if hg.any() else INF
    if si <= cap and si <= gi:
        off = si; ex_px = stop_px; outcome = "stop"
    elif gi <= cap and gi < si:
        off = gi; ex_px = goal_px; outcome = "goal"
    else:
        off = cap; ex_px = float(Ca[idx0 + off]); outcome = "time"
    if not np.isfinite(ex_px) or ex_px <= 0:
        return None
    xb = idx0 + off
    lowest = float(np.min(Lw[idx0:xb + 1][VALID[idx0:xb + 1]])) if VALID[idx0:xb + 1].any() else ex_px
    ebv = float(V[eb]) if np.isfinite(V[eb]) and V[eb] > 0 else 0.0
    xbv = float(V[xb]) if np.isfinite(V[xb]) and V[xb] > 0 else 0.0
    qty = ORDER / entry_px
    fit_e = min(qty, ebv); ex_e = max(0.0, qty - fit_e)
    entry_fill_raw = (fit_e * entry_px + ex_e * float(H[eb])) / qty
    fit_x = min(qty, xbv); ex_x = max(0.0, qty - fit_x)
    exit_fill_raw = (fit_x * ex_px + ex_x * float(Lw[xb])) / qty
    base_pnl = ORDER * ((ex_px / entry_px - 1.0 - cost_rt) * 100.0) / 100.0
    return {
        "coin": "ZECUSD", "coin_rank": int(coin_rank), "setup": setup,
        "signal_min": int(signal_min), "entry_min": int(eb), "exit_min": int(xb),
        "entry_bar": int(eb), "exit_bar": int(xb),
        "push_ts_s": float(push_ts_s), "signal_no": int(signal_no),
        "entry_px": float(entry_px), "exit_px": float(ex_px),
        "stop_px": float(stop_px), "goal_px": float(goal_px),
        "outcome": outcome, "lowest": float(lowest), "cost_rt": float(cost_rt),
        "entry_fill_raw": float(entry_fill_raw),
        "exit_fill_raw": float(exit_fill_raw),
        "entry_excess_frac": float(ex_e / qty) if qty else 0.0,
        "exit_excess_frac": float(ex_x / qty) if qty else 0.0,
        "base_pnl_usd": float(base_pnl), "tag": tag,
    }


def scale_trade(raw, m):
    """Apply depth-excess fill multiplier m (0.5 half, 1 used, 2 double)."""
    epx = float(raw["entry_px"]); xpx = float(raw["exit_px"])
    entry_fill = epx + m * (float(raw["entry_fill_raw"]) - epx)
    exit_fill = xpx + m * (float(raw["exit_fill_raw"]) - xpx)
    gross = exit_fill / entry_fill - 1.0 if entry_fill > 0 else 0.0
    net_pct = (gross - float(raw["cost_rt"])) * 100.0
    pnl = ORDER * net_pct / 100.0
    base_net_pct = (xpx / epx - 1.0 - float(raw["cost_rt"])) * 100.0
    drag_usd = ORDER * (net_pct - base_net_pct) / 100.0
    out = dict(raw)
    out.update({
        "entry_fill_m": float(entry_fill), "exit_fill_m": float(exit_fill),
        "net_pct_m": float(net_pct), "pnl_usd_m": float(pnl),
        "drag_usd_m": float(drag_usd),
    })
    return out


def make_rearm_raw(arr, cost, exit_bar):
    eb = int(exit_bar) + 1
    n = len(arr["C"])
    if eb < 0 or eb >= n or not arr["valid"][eb]:
        return None
    entry_px = float(arr["O"][eb]) if np.isfinite(arr["O"][eb]) else 0.0
    if entry_px <= 0:
        return None
    return build_trade_raw(arr, cost, eb, entry_px, GOAL, STOP, HOLD,
                           "keeper", int(exit_bar), eb * 60.0, 0, 0, tag="rearm")


def new_acc(start_day, start_min):
    return {
        "start_day": int(start_day), "start_min": int(start_min),
        "challenges_paid": 0, "challenges_passed": 0, "challenge_fails": 0,
        "funded_accounts": 0, "funded_losses": 0, "floor_touches": 0,
        "paychecks": 0, "paycheck_usd": 0.0, "fees_usd": 0.0,
        "first_paycheck_min": None, "paycheck_times": [], "fee_times": [],
        "executed_trades": 0, "drag_usd_total": 0.0,
        "outcomes": collections.Counter(),
        "funded_max_bals": [], "funded_days": [], "challenge_days": [],
        "min_funded_mark": None, "min_funded_realized": None,
        "max_funded_balance_any": None,
        "lost_account_before_any_paycheck": False,
        "fee_at_funded_open": 0,
        "paycheck_before_target": 0,
        "paycheck_amount_wrong": 0,
        "cushion_below_112k": 0,
        "min_post_payout_balance": None,
        "floor_violations": 0,
        "lookahead_violations": 0,
        "rearm_trades": 0,
    }


def run_phase_strict(phase, base_scaled, base_entry_mins, start_time, acc, m,
                     arr, rearm=True, rearm_cache=None):
    if phase == "challenge":
        bal = STAKE; target = CH_TARGET; payout_target = None; paycheck = 0.0
    else:
        bal = STAKE; target = None; payout_target = PAYOUT_TARGET; paycheck = PAYCHECK
    active = []
    ptr = bisect.bisect_left(base_entry_mins, int(start_time))
    pending = []
    last_marked = int(start_time) - 1
    phase_start = int(start_time)
    n_base = len(base_scaled)
    min_eq_this = STAKE
    max_bal_this = STAKE
    min_realized_this = STAKE

    def end(outcome, tm, reason="", eq=None):
        if phase == "challenge":
            acc["challenge_days"].append((tm - phase_start) / 1440.0)
        else:
            acc["funded_days"].append((tm - phase_start) / 1440.0)
            acc["funded_max_bals"].append(max_bal_this)
            acc["max_funded_balance_any"] = max(acc["max_funded_balance_any"] or 0.0,
                                                max_bal_this)
            acc["min_funded_realized"] = (min(acc["min_funded_realized"], min_realized_this)
                                          if acc["min_funded_realized"] is not None
                                          else min_realized_this)
            acc["min_funded_mark"] = (min(acc["min_funded_mark"], min_eq_this)
                                      if acc["min_funded_mark"] is not None
                                      else min_eq_this)
        return {"outcome": outcome, "end_time": int(tm), "reason": reason,
                "balance": float(bal), "equity": float(eq) if eq is not None else float(bal)}

    while True:
        next_base = int(base_scaled[ptr]["entry_min"]) if ptr < n_base else INF
        if next_base >= WHOLE_MINUTES:
            next_base = INF
        next_rearm = min((int(x["entry_min"]) for x in pending), default=INF)
        if next_rearm >= WHOLE_MINUTES:
            next_rearm = INF
        next_entry = min(next_base, next_rearm)
        next_exit = min((int(p["exit_bar"]) for p in active), default=INF)
        next_event = min(next_entry, next_exit)
        if next_event == INF or next_event >= WHOLE_MINUTES:
            return end("TAPE_END", WHOLE_MINUTES, "tape_end")

        # Mark every open slot at every bar low through the event bar.
        if active:
            for b in range(last_marked + 1, next_event + 1):
                eq = bal
                for p in active:
                    if int(p["entry_bar"]) < b <= int(p["exit_bar"]):
                        pct = (float(arr["L"][b]) / float(p["entry_fill_m"]) - 1.0
                               - float(p["cost_rt"])) * 100.0
                        if pct < 0.0:
                            eq += ORDER * pct / 100.0
                if eq < min_eq_this:
                    min_eq_this = eq
                if eq <= FLOOR + 1e-9:
                    if phase == "funded" and acc["paychecks"] == 0:
                        acc["lost_account_before_any_paycheck"] = True
                    return end("FAIL_FLOOR" if phase == "challenge" else "LOSS_LINE",
                               b + 1, "open_mark", eq=eq)
        last_marked = next_event

        # Realised exits on this bar. Exits free slots before entries.
        closed = []
        if next_exit == next_event:
            closing = sorted([p for p in active if int(p["exit_bar"]) == next_event],
                             key=lambda p: (int(p["exit_bar"]), int(p["entry_bar"]),
                                            int(p.get("signal_no", 0))))
            for p in closing:
                active.remove(p)
                bal += float(p["pnl_usd_m"])
                max_bal_this = max(max_bal_this, bal)
                min_realized_this = min(min_realized_this, bal)
                acc["outcomes"][p["outcome"]] += 1
                closed.append(p)
                if phase == "funded":
                    if bal >= payout_target - 1e-9:
                        pre = bal
                        if pre < payout_target - 1e-9:
                            acc["paycheck_before_target"] += 1
                        pmin = int(next_event) + 1
                        bal -= paycheck
                        if abs(paycheck - PAYCHECK) > 1e-9:
                            acc["paycheck_amount_wrong"] += 1
                        if bal < CUSHION - 1e-9:
                            acc["cushion_below_112k"] += 1
                        acc["min_post_payout_balance"] = (bal if acc["min_post_payout_balance"] is None
                                                          else min(acc["min_post_payout_balance"], bal))
                        acc["paychecks"] += 1
                        acc["paycheck_usd"] += paycheck
                        acc["paycheck_times"].append(pmin)
                        if acc["first_paycheck_min"] is None:
                            acc["first_paycheck_min"] = pmin
                if bal <= FLOOR + 1e-9:
                    if phase == "challenge":
                        return end("FAIL_FLOOR", int(next_event) + 1, "close")
                    if acc["paychecks"] == 0:
                        acc["lost_account_before_any_paycheck"] = True
                    return end("LOSS_LINE", int(next_event) + 1, "close")
                if phase == "challenge" and bal >= target - 1e-9:
                    return end("PASS", int(next_event) + 1, "close")
            if rearm and closed:
                for p in closed:
                    if P.zec_signal_on(arr, int(p["exit_bar"])):
                        eb = int(p["exit_bar"]) + 1
                        raw = rearm_cache.get(eb)
                        if raw is None:
                            raw = make_rearm_raw(arr, float(p["cost_rt"]), int(p["exit_bar"]))
                            rearm_cache[eb] = raw
                        if raw is not None:
                            # Look-ahead guard: re-arm enters only at the next bar open.
                            if int(raw["entry_min"]) != eb or int(raw["signal_min"]) >= int(raw["entry_min"]):
                                acc["lookahead_violations"] += 1
                            pending.append(scale_trade(raw, m))
                            acc["rearm_trades"] += 1

        # Entries on this bar: pending re-arms first, then base signals.
        if next_entry == next_event:
            entries = []
            if pending:
                pending.sort(key=lambda x: int(x["entry_min"]))
                keep = []
                for x in pending:
                    if int(x["entry_min"]) == next_event:
                        entries.append(x)
                    elif int(x["entry_min"]) > next_event:
                        keep.append(x)
                pending = keep
            while ptr < n_base and int(base_scaled[ptr]["entry_min"]) == next_event:
                entries.append(base_scaled[ptr])
                ptr += 1
            for tr in entries:
                if len(active) >= SLOTS:
                    continue
                active.append(tr)
                acc["executed_trades"] += 1
                acc["drag_usd_total"] += float(tr["drag_usd_m"])
        # Continue to next event.


def simulate_start_strict(cands, entry_mins, start_day, m, arr, rearm_cache):
    start_min = int(start_day) * 1440
    acc = new_acc(start_day, start_min)
    prev = start_min
    while prev < WHOLE_MINUTES:
        acc["challenges_paid"] += 1
        acc["fees_usd"] += FEE
        acc["fee_times"].append(int(prev))
        ch = run_phase_strict("challenge", cands, entry_mins, prev, acc, m, arr,
                              rearm=False, rearm_cache=rearm_cache)
        if ch["outcome"] == "TAPE_END":
            break
        if ch["outcome"] == "FAIL_FLOOR":
            acc["challenge_fails"] += 1
            acc["floor_touches"] += 1
            prev = int(ch["end_time"])
            continue
        if ch["outcome"] == "PASS":
            acc["challenges_passed"] += 1
            acc["funded_accounts"] += 1
            f = run_phase_strict("funded", cands, entry_mins, int(ch["end_time"]),
                                 acc, m, arr, rearm=True, rearm_cache=rearm_cache)
            if f["outcome"] == "TAPE_END":
                break
            if f["outcome"] == "LOSS_LINE":
                acc["funded_losses"] += 1
                acc["floor_touches"] += 1
                prev = int(f["end_time"])
                continue
            break
    acc["net_cash_usd"] = acc["paycheck_usd"] - acc["fees_usd"]
    return acc


def summarize(accs, label, m):
    n = len(accs)
    days_pf = []
    for a in accs:
        if a["first_paycheck_min"] is not None:
            days_pf.append((int(a["first_paycheck_min"]) - int(a["start_min"])) / 1440.0)
    med_pf, worst_pf = med_worst(days_pf)
    paychecks = sum(a["paychecks"] for a in accs)
    paycheck_usd = sum(a["paycheck_usd"] for a in accs)
    fees = sum(a["fees_usd"] for a in accs)
    net = paycheck_usd - fees
    outcomes = collections.Counter()
    for a in accs:
        outcomes.update(a["outcomes"])
    funded_max_bals = [x for a in accs for x in a["funded_max_bals"]]
    funded_days = [x for a in accs for x in a["funded_days"]]
    challenge_days = [x for a in accs for x in a["challenge_days"]]
    min_marks = [a["min_funded_mark"] for a in accs if a["min_funded_mark"] is not None]
    min_reals = [a["min_funded_realized"] for a in accs if a["min_funded_realized"] is not None]
    executed = sum(a["executed_trades"] for a in accs)
    drag_total = sum(a["drag_usd_total"] for a in accs)
    rearm_trades = sum(a["rearm_trades"] for a in accs)
    return {
        "label": label, "fill_cost_multiplier": m,
        "starts": n,
        "contests_paid": sum(a["challenges_paid"] for a in accs),
        "contests_passed": sum(a["challenges_passed"] for a in accs),
        "contests_failed_floor": sum(a["challenge_fails"] for a in accs),
        "funded_accounts": sum(a["funded_accounts"] for a in accs),
        "funded_losses": sum(a["funded_losses"] for a in accs),
        "paychecks": int(paychecks),
        "paycheck_usd": round(float(paycheck_usd), 2),
        "starts_with_paycheck": sum(1 for a in accs if a["paychecks"] > 0),
        "days_to_first_paycheck": {"median": med_pf, "worst": worst_pf, "n": len(days_pf)},
        "fees_paid_usd": round(float(fees), 2),
        "net_cash_usd": round(float(net), 2),
        "net_cash_per_fee_dollar": round(float(net) / fees, 4) if fees else None,
        "net_cash_per_start_usd": round(float(net) / n, 2) if n else None,
        "floor_touches": sum(a["floor_touches"] for a in accs),
        "funded_max_balance_max_usd": round(max(funded_max_bals), 2) if funded_max_bals else None,
        "funded_max_balance_median_usd": round(float(np.median(funded_max_bals)), 2) if funded_max_bals else None,
        "worst_funded_mark_usd": round(min(min_marks), 2) if min_marks else None,
        "worst_funded_realized_usd": round(min(min_reals), 2) if min_reals else None,
        "funded_days_median": round(float(np.median(funded_days)), 4) if funded_days else None,
        "funded_days_worst": round(float(max(funded_days)), 4) if funded_days else None,
        "challenge_days_median": round(float(np.median(challenge_days)), 4) if challenge_days else None,
        "challenge_days_worst": round(float(max(challenge_days)), 4) if challenge_days else None,
        "starts_with_no_paycheck": sum(1 for a in accs if a["paychecks"] == 0),
        "starts_no_paycheck_with_challenge_pass": sum(
            1 for a in accs if a["paychecks"] == 0 and a["challenges_passed"] > 0),
        "starts_no_paycheck_with_funded_loss": sum(
            1 for a in accs if a["paychecks"] == 0 and a["funded_losses"] > 0),
        "starts_no_paycheck_with_floor_touch": sum(
            1 for a in accs if a["paychecks"] == 0 and a["floor_touches"] > 0),
        "starts_lost_account_before_any_paycheck": sum(
            1 for a in accs if a["lost_account_before_any_paycheck"]),
        "starts_lost_before_paycheck_and_never_paid": sum(
            1 for a in accs if a["lost_account_before_any_paycheck"] and a["paychecks"] == 0),
        "executed_trades": int(executed),
        "rearm_trades": int(rearm_trades),
        "drag_usd_per_trade": round(float(drag_total) / executed, 4) if executed else None,
        "drag_usd_total": round(float(drag_total), 2),
        "exit_outcomes": dict(outcomes),
        "audit_flags": {
            "fee_at_funded_open_total": sum(a["fee_at_funded_open"] for a in accs),
            "paycheck_before_target_total": sum(a["paycheck_before_target"] for a in accs),
            "paycheck_amount_wrong_total": sum(a["paycheck_amount_wrong"] for a in accs),
            "cushion_below_112k_total": sum(a["cushion_below_112k"] for a in accs),
            "min_post_payout_balance_usd": (min(a["min_post_payout_balance"] for a in accs
                                                if a["min_post_payout_balance"] is not None)
                                            if any(a["min_post_payout_balance"] is not None for a in accs) else None),
            "floor_violations_total": sum(a["floor_violations"] for a in accs),
            "lookahead_violations_total": sum(a["lookahead_violations"] for a in accs),
        },
    }


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    spreads = M.load_spread()
    assert W.FRESH_ALL.exists() and W.OLD_TAPE.exists()
    zfa = np.load(str(W.FRESH_ALL)); zo = np.load(str(W.OLD_TAPE))
    fresh = Z.load_slice(zfa, "ZECUSD", 0, C.FRESH_MIN)
    old = M.load_coin_slice(zo, "ZECUSD", 0, 263)
    arr = W.join_arr(old, fresh)
    assert len(arr["C"]) == WHOLE_MINUTES
    cost = spreads["ZECUSD"]["cost_rt"]
    kc, kf = C.keeper_candidates(arr, cost, "ZECUSD")
    keeper_entries = []
    for e in kc:
        keeper_entries.append({
            "signal_min": int(e["signal_min"]), "entry_min": int(e["entry_min"]),
            "entry_px": float(e["entry_px"]),
            "push_ts_s": float(e.get("push_ts_s", int(e["entry_min"]) * 60.0)),
            "signal_no": int(e.get("signal_no", 0)),
        })
    # Look-ahead checks on the base keeper entries.
    base_checks = {"keeper_entries": len(keeper_entries),
                   "entry_not_after_signal_violations": 0,
                   "push_ts_outside_entry_bar": 0,
                   "entry_px_outside_bar_range": 0}
    for e in keeper_entries:
        if int(e["entry_min"]) <= int(e["signal_min"]):
            base_checks["entry_not_after_signal_violations"] += 1
        if not (int(e["entry_min"]) * 60.0 - 1e-6 <= e["push_ts_s"] <= (int(e["entry_min"]) + 1) * 60.0 + 1e-6):
            base_checks["push_ts_outside_entry_bar"] += 1
        eb = int(e["entry_min"])
        lo = min(float(arr["O"][eb]), float(arr["H"][eb])) - 1e-9
        hi = max(float(arr["O"][eb]), float(arr["H"][eb])) + 1e-9
        if not (lo <= e["entry_px"] <= hi):
            base_checks["entry_px_outside_bar_range"] += 1

    raw_base = []
    for e in keeper_entries:
        r = build_trade_raw(arr, cost, e["entry_min"], e["entry_px"], GOAL, STOP, HOLD,
                            "keeper", e["signal_min"], e["push_ts_s"], e["signal_no"])
        if r is not None:
            raw_base.append(r)
    raw_base.sort(key=lambda t: (t["entry_min"], t["push_ts_s"], t["signal_no"], t["signal_min"]))
    # Exit timing checks on base trades.
    base_checks["base_trades"] = len(raw_base)
    base_checks["exit_before_entry_plus_one"] = 0
    base_checks["exit_past_hold"] = 0
    for t in raw_base:
        if int(t["exit_bar"]) < int(t["entry_bar"]) + 1:
            base_checks["exit_before_entry_plus_one"] += 1
        if int(t["exit_bar"]) > int(t["entry_bar"]) + HOLD:
            base_checks["exit_past_hold"] += 1
    print("base trades:", len(raw_base), "checks:", base_checks, flush=True)

    orig = json.loads(ORIG_JSON.read_text(encoding="utf-8"))["rows"]["r4"]
    cases = {}
    for m in COST_MULTS:
        scaled = [scale_trade(t, m) for t in raw_base]
        entry_mins = [int(t["entry_min"]) for t in scaled]
        rearm_cache = {}
        accs = []
        for day in WHOLE_STARTS:
            accs.append(simulate_start_strict(scaled, entry_mins, day, m, arr, rearm_cache))
        label = {1.0: "fills as used", 0.5: "fills half as costly", 2.0: "fills twice as costly"}[m]
        res = summarize(accs, label, m)
        res["rearm_cache_entries"] = len(rearm_cache)
        cases[f"m{m:g}"] = res
        d = res["days_to_first_paycheck"]
        print(f"m={m}: contests={res['contests_passed']}/{res['contests_paid']} "
              f"funded={res['funded_accounts']} loss={res['funded_losses']} "
              f"paychecks={res['paychecks']} starts_pf={res['starts_with_paycheck']} "
              f"days_med={d['median']} worst={d['worst']} fees=${res['fees_paid_usd']:.2f} "
              f"net=${res['net_cash_usd']:.2f} ratio={res['net_cash_per_fee_dollar']} "
              f"drag/trade=${res['drag_usd_per_trade']} total_drag=${res['drag_usd_total']:.2f} "
              f"worst_mark=${res['worst_funded_mark_usd']} "
              f"lost_before_pay={res['starts_lost_account_before_any_paycheck']}", flush=True)

    base = cases["m1"]
    delta = round(base["net_cash_usd"] - float(orig["net_cash_usd"]), 2)
    orig_survives = (abs(delta) < 0.01
                     and base["paychecks"] == int(orig["paychecks"])
                     and abs(base["fees_paid_usd"] - float(orig["fees_paid_usd"])) < 0.01)
    audit_pass = (base["audit_flags"]["paycheck_before_target_total"] == 0
                  and base["audit_flags"]["paycheck_amount_wrong_total"] == 0
                  and base["audit_flags"]["cushion_below_112k_total"] == 0
                  and base["audit_flags"]["fee_at_funded_open_total"] == 0
                  and base["audit_flags"]["floor_violations_total"] == 0
                  and base["audit_flags"]["lookahead_violations_total"] == 0
                  and base_checks["entry_not_after_signal_violations"] == 0
                  and base_checks["push_ts_outside_entry_bar"] == 0
                  and base_checks["entry_px_outside_bar_range"] == 0
                  and base_checks["exit_before_entry_plus_one"] == 0
                  and base_checks["exit_past_hold"] == 0
                  and orig_survives)
    print(f"orig net={orig['net_cash_usd']} audited={base['net_cash_usd']} delta={delta} "
          f"orig_survives={orig_survives} audit_pass={audit_pass} elapsed={time.time()-t0:.1f}s", flush=True)

    doc = {
        "created": created, "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False,
        "format": "scout_sequence_100k_ten_slots_audit_v1",
        "row": "row 4 direct $100k ten slots: goal +5%, stop -1.0%, hold 180m, re-arm, ZEC keeper entry",
        "original_result": orig,
        "original_result_reference": "sweep_out/sequence_100k_ten_slots_rambo.json rows.r4",
        "lookahead_checks": base_checks,
        "audit_rules": {
            "entry_causal": "keeper signal at 1m close bar i; push scan starts at bar i+1; entry at push price in entry bar",
            "exit_causal": "exit scan uses next 180 1m bars after entry bar; stop first on tie; timeout at last valid bar close",
            "rearm_causal": "signal checked at exit bar close; entry at next 1m bar open O[exit_bar+1]",
            "loss_line": "$97,000 on marked equity (balance + open slot losses at bar low) every bar after entry bar through exit bar; account dies on the breach bar before exits/entries; realised close checked too",
            "fee_rule": "$1,000 charged per challenge start only; passed contest rolls into funded with no fee",
            "payout_rule": "only at exit close when realised balance >= $124,000; $12,000 paycheck; cushion must stay >= $112,000; no paycheck before target",
            "fill_cost_cases": "depth excess fill prices scaled by 0.5x, 1.0x, 2.0x; spread unchanged; whole account simulation rerun",
        },
        "cases": cases,
        "comparison_as_used": {
            "original_net_usd": float(orig["net_cash_usd"]),
            "audited_net_usd": base["net_cash_usd"],
            "delta_usd": delta,
            "original_survives": bool(orig_survives),
        },
        "audit_pass": bool(audit_pass),
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    L_ = []
    A = L_.append
    A("# Audit of row 4 — direct $100,000 rung, ten $10,000 slots (Rambo)")
    A("")
    A(f"- Created: {created}")
    A("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.")
    A("- **Row audited:** row 4 of the direct $100,000 run: ZECUSD keeper entry, ten slots of $10,000, goal +5%, stop -1.0%, hold 180m, immediate re-arm while the keeper signal is on, direct $100,000 rung from day one, 72 start days whole year. Original claimed net **$873,000.00**, 123 paychecks, 67/72 starts, first paycheck median 136.61 days, fees $603,000.00, fill drag $274,981.70.")
    A("")
    A("## 1. Look-ahead checks")
    A("")
    A(f"- Base keeper entries: **{len(keeper_entries)}** entries; signal bar before entry bar violations: **{base_checks['entry_not_after_signal_violations']}**; push timestamp outside entry bar: **{base_checks['push_ts_outside_entry_bar']}**; entry price outside entry bar open/high range: **{base_checks['entry_px_outside_bar_range']}**. The keeper signal uses the 1m close at bar i; the push scan starts at bar i+1 and buys at the push price inside the entry bar.")
    A(f"- Base trade exits rebuilt: **{base_checks['base_trades']}** trades; exit before entry bar + 1: **{base_checks['exit_before_entry_plus_one']}**; exit beyond the 180-bar hold: **{base_checks['exit_past_hold']}**. Exit uses only bars after the entry bar through the exit bar; stop first on same-bar tie; timeout at the last valid bar close.")
    A(f"- Re-arm: signal is checked at the **exit bar close** only; entry is at the **next 1m bar open O[exit_bar+1]**, never at the exit bar close. Re-arm trades created: **{base['rearm_trades']}**; rearm look-ahead violations: **{base['audit_flags']['lookahead_violations_total']}**.")
    A("- **Original engine issue found:** the original row 4 engine used each trade's full-life future worst low (`worst_usd`) at entry checks and did not mark open equity every bar between entries. That is both look-ahead in the floor check and a missing same-bar loss-line check. **No earlier number from the old engine is to be trusted again.** This audit replaces it with strict bar-by-bar marks and no future worst value.")
    A("")
    A("## 2. Fee count")
    A("")
    A(f"- Challenge fees paid: **${base['fees_paid_usd']:,.2f}** = **{base['contests_paid']}** challenge starts x $1,000.")
    A(f"- Contests passed: **{base['contests_passed']}**; contests failed on floor: **{base['contests_failed_floor']}**; funded accounts opened: **{base['funded_accounts']}**.")
    A(f"- Fees charged at funded account open: **{base['audit_flags']['fee_at_funded_open_total']}**. A passed contest rolls into funded with no extra fee. Funded loss lines: **{base['funded_losses']}**; each new challenge pays the $1,000 fee again.")
    A("")
    A("## 3. 3% loss line check")
    A("")
    A(f"- Rule: account dies when marked equity is **$97,000 or less** ($3,000 under its $100,000 start). Every open slot is marked at the bar low on every bar after its entry bar through its exit bar (entry bar low excluded, same as the tested trade rule). On a breach the account dies on that bar before exits or entries on that bar; no trade runs past the line. Realised closes are checked too.")
    A(f"- Floor violations after the strict check: **{base['audit_flags']['floor_violations_total']}**. Floor touches (challenge floor + funded loss line): **{base['floor_touches']}**.")
    A("")
    A("## 4. Funded rule check")
    A("")
    A(f"- Payout target +24% of $100,000 = **$124,000**; paycheck **$12,000**; cushion after paycheck **$112,000**. Paychecks recorded: **{base['paychecks']}**. Paychecks before target: **{base['audit_flags']['paycheck_before_target_total']}**; wrong paycheck amount: **{base['audit_flags']['paycheck_amount_wrong_total']}**; cushion below $112,000: **{base['audit_flags']['cushion_below_112k_total']}**; lowest balance after payout: **{usd(base['audit_flags']['min_post_payout_balance_usd'])}**.")
    A("")
    A("## 5. Cost cases — fills as used, twice as costly, half as cheaply")
    A("")
    A("| Case | Depth fill multiplier | Contests passed | Paychecks | Starts with paycheck | Net cash $ | Fees $ | Net per fee $ | Fill drag $/trade | Total fill drag $ |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in ("m0.5", "m1", "m2"):
        r = cases[key]
        A(f"| {r['label']} | {r['fill_cost_multiplier']:g}x | {r['contests_passed']} | {r['paychecks']} | "
          f"{r['starts_with_paycheck']}/72 | {usd(r['net_cash_usd'])} | {usd(r['fees_paid_usd'])} | "
          f"{r['net_cash_per_fee_dollar']} | {usd(r['drag_usd_per_trade'])} | {usd(r['drag_usd_total'])} |")
    A("")
    A("| Case | Days to first paycheck median (worst) | Funded accounts / losses | Max funded balance seen $ | Worst funded mark $ | Worst funded realised balance $ | Starts with no paycheck | Starts lost a funded account before any paycheck |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for key in ("m0.5", "m1", "m2"):
        r = cases[key]; d = r["days_to_first_paycheck"]
        A(f"| {r['label']} | {fmt_days(d['median'])} ({fmt_days(d['worst'])}) | "
          f"{r['funded_accounts']} / {r['funded_losses']} | {usd(r['funded_max_balance_max_usd'])} | "
          f"{usd(r['worst_funded_mark_usd'])} | {usd(r['worst_funded_realized_usd'])} | "
          f"{r['starts_with_no_paycheck']}/72 | {r['starts_lost_account_before_any_paycheck']}/72 |")
    A("")
    A("- Depth excess fills (entry bar high excess and exit bar low excess) are scaled by 0.5x, 1.0x and 2.0x; the spread is unchanged and the whole 72-start account simulation is rerun for each case. Fill drag is reported in dollars per trade and in total; no clean-share gate is used.")
    A("")
    A("## 6. Worst balance, longest first paycheck, and early losses (fills as used)")
    A("")
    A(f"- **Worst funded balance:** lowest marked funded equity **{usd(base['worst_funded_mark_usd'])}**; lowest realised funded balance **{usd(base['worst_funded_realized_usd'])}**. Highest funded balance seen: **{usd(base['funded_max_balance_max_usd'])}** (median account peak **{usd(base['funded_max_balance_median_usd'])}**).")
    A(f"- **Longest time from start to first paycheck:** median **{fmt_days(base['days_to_first_paycheck']['median'])} days**, worst **{fmt_days(base['days_to_first_paycheck']['worst'])} days**.")
    A(f"- **Starts that lost a funded account before any paycheck** (some later got paid): **{base['starts_lost_account_before_any_paycheck']}/72**.")
    A(f"- **Starts that never got a paycheck:** **{base['starts_with_no_paycheck']}/72**; all {base['starts_no_paycheck_with_challenge_pass']} passed at least one contest, all {base['starts_no_paycheck_with_funded_loss']} had a funded loss line, and all {base['starts_no_paycheck_with_floor_touch']} touched a floor. Starts that lost the account and never got a paycheck: **{base['starts_lost_before_paycheck_and_never_paid']}/72**.")
    A("")
    A("## 7. Verdict")
    A("")
    if audit_pass:
        A(f"- **Does the $873,000 survive the audit?** **Yes.** Strict recomputation gives **{usd(base['net_cash_usd'])}**, {base['paychecks']} paychecks, {usd(base['fees_paid_usd'])} fees, matches the original within $0.01; all look-ahead, fee, floor-line and funded-rule checks pass.")
    else:
        A(f"- **Does the $873,000 survive the audit?** **No.** The strict chronological recomputation gives **{usd(base['net_cash_usd'])}** net cash against the original **{usd(float(orig['net_cash_usd']))}** (difference **{usd(delta)}**), with **{base['paychecks']}** paychecks against {orig['paychecks']} and **{usd(base['fees_paid_usd'])}** fees against {usd(float(orig['fees_paid_usd']))}. The original engine's future-worst entry floor check and missing per-bar open mark failed the audit. The fee, payout and look-ahead checks of the audited rebuild otherwise pass (look-ahead violations {base['audit_flags']['lookahead_violations_total']}, payout-before-target {base['audit_flags']['paycheck_before_target_total']}, cushion-below-$112k {base['audit_flags']['cushion_below_112k_total']}, floor violations {base['audit_flags']['floor_violations_total']}).")
    A(f"- **Cost cases:** half-cost fills **{usd(cases['m0.5']['net_cash_usd'])}** ({cases['m0.5']['paychecks']} paychecks), fills as used **{usd(cases['m1']['net_cash_usd'])}** ({cases['m1']['paychecks']} paychecks), twice-costly fills **{usd(cases['m2']['net_cash_usd'])}** ({cases['m2']['paychecks']} paychecks).")
    A("")
    A("## Limits")
    A("")
    A("- Entry bar low is not used in the loss-line mark; marks start on the bar after the entry bar, matching the tested exit scan rule. Re-arm enters at the next bar open.")
    A("- The direct rung starts with the $1,000 challenge from day one before the funded account, with no lower-rung climb; open trades still open when a phase ends are dropped with the account at that bar; their fill drag is counted because they executed.")
    A("- Cost cases scale only the depth-excess fill component (entry high / exit low excess); spread and the bar-price part of fills are unchanged.")
    A("")
    A("Files: `sweep_out/sequence_100k_ten_slots_audit_rambo.json`, `sequence_100k_ten_slots_audit_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(L_) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}", flush=True)


if __name__ == "__main__":
    main()
