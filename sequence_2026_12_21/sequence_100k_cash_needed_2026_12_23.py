"""Strict $100,000 rung: cash needed before the first paycheck (Rambo).

Paper only. sent:false. Kraken Scout work only. No live rule, book, bot,
console, Rainforest job, phone push or tier was touched.

Run the direct $100,000 rung on the strict engine:
  * ZECUSD keeper entry, goal +5%, stop -1.0%, hold 180m, re-arm after a
    close while the keeper signal is still on, funded $100,000 from day
    one, challenge +12% ($112,000) before the $97,000 floor, $1,000 fee
    on each challenge start; funded starts fresh at $100,000, loss line
    $97,000 ($3,000 under start), compound to +24% ($124,000), take the
    12% paycheck ($12,000), keep 12% cushion ($112,000), repeat.
  * Whole year 2026-01-01 00:00..2026-12-23 01:30 UTC, 72 start days every
    5 days; each start runs to tape end.
  * Slot rows: ten $10,000 slots, five $10,000 slots, two $10,000 slots.
  * Every row is run with fills half as costly (0.5x), as used (1.0x) and
    twice as costly (2.0x), scaling depth-excess entry/exit fills only.

Strict engine: same as the audited $100k row. Every open slot is marked
at the bar low on every bar after its entry bar through its exit bar;
only negative marks reduce equity; the account dies on the breach bar
before exits/entries on that bar. Re-arm checks the keeper signal at the
exit bar close and enters at the next bar open. No future worst low.

Cash reporting:
  * Fee events are the $1,000 charged at each challenge start. Paycheck
    events are $12,000 paid at the funded close that reaches $124,000.
  * Fees before first paycheck per start: fees paid before that start's
    first paycheck; starts with no paycheck count all fees paid.
  * Worst run of fees with no paycheck: consecutive fee run between two
    paychecks (or start to first paycheck, or last paycheck to tape end),
    measured in fees paid and in days from the first fee in that run to
    the next paycheck (or tape end if no next paycheck).
  * Wallet to first paycheck per start: smallest outside wallet that pays
    all fees until the first paycheck arrives (equals fees paid before the
    first paycheck). Starts that never get a paycheck are marked failed.
  * Full-run wallet per start: smallest outside wallet that never goes
    negative over the whole run when fees are paid from that wallet and
    paychecks refill it (max cumulative fees minus paychecks).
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

import sequence_100k_ten_slots_audit_2026_12_23 as A

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_100k_cash_needed_rambo.json"
OUT_MD = HERE / "SEQUENCE_100K_CASH_NEEDED_RAMBO_REPORT.md"

WHOLE_MINUTES = int(A.WHOLE_MINUTES)
WHOLE_STARTS = list(A.WHOLE_STARTS)
FEE = float(A.FEE)
PAYCHECK = float(A.PAYCHECK)
COST_MULTS = [0.5, 1.0, 2.0]
ROWS = [
    {"id": "slots10", "label": "Ten $10,000 slots", "slots": 10},
    {"id": "slots5", "label": "Five $10,000 slots", "slots": 5},
    {"id": "slots2", "label": "Two $10,000 slots", "slots": 2},
]


def usd(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def fmt_num(x, nd=2):
    if x is None or not math.isfinite(float(x)):
        return "-"
    return f"{float(x):,.{nd}f}"


def med(vals):
    if not vals:
        return None
    return round(float(np.median([float(v) for v in vals])), 4)


def analyze_cash(accs):
    per_start = []
    for a in accs:
        start_min = int(a["start_min"])
        fees = sorted(int(t) for t in a["fee_times"])
        pays = sorted(int(t) for t in a["paycheck_times"])
        first = a["first_paycheck_min"]
        paid = first is not None
        total_fees = len(fees) * FEE
        fees_before = sum(FEE for t in fees if (paid and t < int(first))) \
            if paid else total_fees
        wallet_first = fees_before if paid else None

        # Full-run wallet: fees negative, paychecks positive, fees first on tie.
        events = [(t, 0, -FEE) for t in fees] + [(t, 1, PAYCHECK) for t in pays]
        events.sort(key=lambda x: (x[0], x[1]))
        cum = 0.0
        max_def = 0.0
        for _, _, delta in events:
            cum += delta
            if -cum > max_def:
                max_def = -cum
        wallet_full = max_def

        # Runs of fees with no paycheck.
        runs = []
        prev = start_min
        bounds = []
        for p in pays:
            bounds.append((prev, int(p), True, prev == start_min))
            prev = int(p)
        bounds.append((prev, WHOLE_MINUTES, False, prev == start_min))
        for lo, hi, paid_after, is_first in bounds:
            if is_first:
                fts = [t for t in fees if lo <= t <= hi]
            else:
                fts = [t for t in fees if lo < t <= hi]
            if not fts:
                continue
            first_fee = min(fts)
            runs.append({
                "fees_usd": round(len(fts) * FEE, 2),
                "n_fees": len(fts),
                "days": round((hi - first_fee) / 1440.0, 4),
                "from_min": int(first_fee),
                "to_min": int(hi),
                "paid_at_end": bool(paid_after),
                "kind": ("first_paycheck" if paid_after and (not pays or hi == pays[0])
                         else ("between_paychecks" if paid_after else "tail_no_paycheck")),
            })
        worst_fee_run = max(runs, key=lambda r: (r["fees_usd"], r["days"])) if runs else None
        worst_day_run = max(runs, key=lambda r: (r["days"], r["fees_usd"])) if runs else None

        per_start.append({
            "start_day": int(a["start_day"]),
            "start_min": start_min,
            "has_first_paycheck": bool(paid),
            "first_paycheck_day": (round((int(first) - start_min) / 1440.0, 4)
                                   if paid else None),
            "paychecks": int(a["paychecks"]),
            "total_fees_usd": round(total_fees, 2),
            "fees_before_first_paycheck_usd": round(fees_before, 2),
            "wallet_to_first_paycheck_usd": (round(wallet_first, 2) if paid else None),
            "wallet_full_run_usd": round(wallet_full, 2),
            "worst_fee_run": worst_fee_run,
            "worst_day_run": worst_day_run,
            "all_runs": runs,
        })

    paid_starts = [s for s in per_start if s["has_first_paycheck"]]
    no_pay = [s for s in per_start if not s["has_first_paycheck"]]
    f_before_all = [s["fees_before_first_paycheck_usd"] for s in per_start]
    f_before_paid = [s["fees_before_first_paycheck_usd"] for s in paid_starts]
    w_first_paid = [s["wallet_to_first_paycheck_usd"] for s in paid_starts]
    w_full_all = [s["wallet_full_run_usd"] for s in per_start]
    w_full_paid = [s["wallet_full_run_usd"] for s in paid_starts]

    fee_runs = []
    day_runs = []
    for s in per_start:
        for r in s["all_runs"]:
            rr = dict(r)
            rr["start_day"] = s["start_day"]
            fee_runs.append(rr)
            day_runs.append(rr)
    worst_fee_run = max(fee_runs, key=lambda r: (r["fees_usd"], r["days"])) if fee_runs else None
    worst_day_run = max(day_runs, key=lambda r: (r["days"], r["fees_usd"])) if day_runs else None
    # Worst run that starts with a fee and has no paycheck at all (tail run).
    tail_runs = [r for r in fee_runs if not r["paid_at_end"]]
    worst_unpaid_tail = max(tail_runs, key=lambda r: (r["fees_usd"], r["days"])) if tail_runs else None
    # Worst first-paycheck run.
    first_runs = [r for r in fee_runs if r["kind"] == "first_paycheck"]
    worst_first_run = max(first_runs, key=lambda r: (r["fees_usd"], r["days"])) if first_runs else None
    if no_pay:
        worst_no_pay = max(no_pay, key=lambda s: (s["fees_before_first_paycheck_usd"],
                                                  s["wallet_full_run_usd"]))
        no_pay_txt = {
            "count": len(no_pay),
            "max_total_fees_usd": round(max(s["total_fees_usd"] for s in no_pay), 2),
            "median_total_fees_usd": med([s["total_fees_usd"] for s in no_pay]),
            "worst_start_day": int(worst_no_pay["start_day"]),
            "worst_wallet_full_run_usd": round(max(s["wallet_full_run_usd"] for s in no_pay), 2),
        }
    else:
        no_pay_txt = {"count": 0}

    return {
        "starts": len(per_start),
        "starts_with_first_paycheck": len(paid_starts),
        "starts_without_paycheck": len(no_pay),
        "fees_before_first_paycheck": {
            "max_all_starts_usd": round(max(f_before_all), 2) if f_before_all else None,
            "max_paid_starts_usd": round(max(f_before_paid), 2) if f_before_paid else None,
            "median_all_starts_usd": med(f_before_all),
            "median_paid_starts_usd": med(f_before_paid),
            "min_paid_starts_usd": round(min(f_before_paid), 2) if f_before_paid else None,
            "paid_starts_n": len(paid_starts),
        },
        "worst_no_paycheck_run_by_fees": worst_fee_run,
        "worst_no_paycheck_run_by_days": worst_day_run,
        "worst_unpaid_tail_run_by_fees": worst_unpaid_tail,
        "worst_first_paycheck_run_by_fees": worst_first_run,
        "wallet_to_first_paycheck": {
            "max_paid_starts_usd": round(max(w_first_paid), 2) if w_first_paid else None,
            "median_paid_starts_usd": med(w_first_paid),
            "min_paid_starts_usd": round(min(w_first_paid), 2) if w_first_paid else None,
        },
        "wallet_full_run": {
            "max_all_starts_usd": round(max(w_full_all), 2) if w_full_all else None,
            "median_all_starts_usd": med(w_full_all),
            "max_paid_starts_usd": round(max(w_full_paid), 2) if w_full_paid else None,
            "median_paid_starts_usd": med(w_full_paid),
        },
        "no_paycheck_starts": no_pay_txt,
        "per_start_cash_needed": per_start,
    }


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    spreads = A.M.load_spread()
    assert A.W.FRESH_ALL.exists() and A.W.OLD_TAPE.exists()
    zfa = np.load(str(A.W.FRESH_ALL))
    zo = np.load(str(A.W.OLD_TAPE))
    fresh = A.Z.load_slice(zfa, "ZECUSD", 0, A.C.FRESH_MIN)
    old = A.M.load_coin_slice(zo, "ZECUSD", 0, 263)
    arr = A.W.join_arr(old, fresh)
    assert len(arr["C"]) == WHOLE_MINUTES
    cost = spreads["ZECUSD"]["cost_rt"]
    kc, kf = A.C.keeper_candidates(arr, cost, "ZECUSD")
    keeper_entries = []
    for e in kc:
        keeper_entries.append({
            "signal_min": int(e["signal_min"]), "entry_min": int(e["entry_min"]),
            "entry_px": float(e["entry_px"]),
            "push_ts_s": float(e.get("push_ts_s", int(e["entry_min"]) * 60.0)),
            "signal_no": int(e.get("signal_no", 0)),
        })
    base_checks = {"keeper_entries": len(keeper_entries),
                   "entry_not_after_signal_violations": 0,
                   "push_ts_outside_entry_bar": 0,
                   "entry_px_outside_bar_range": 0}
    for e in keeper_entries:
        if int(e["entry_min"]) <= int(e["signal_min"]):
            base_checks["entry_not_after_signal_violations"] += 1
        if not (int(e["entry_min"]) * 60.0 - 1e-6 <= e["push_ts_s"]
                <= (int(e["entry_min"]) + 1) * 60.0 + 1e-6):
            base_checks["push_ts_outside_entry_bar"] += 1
        eb = int(e["entry_min"])
        lo = min(float(arr["O"][eb]), float(arr["H"][eb])) - 1e-9
        hi = max(float(arr["O"][eb]), float(arr["H"][eb])) + 1e-9
        if not (lo <= e["entry_px"] <= hi):
            base_checks["entry_px_outside_bar_range"] += 1
    raw_base = []
    for e in keeper_entries:
        r = A.build_trade_raw(arr, cost, e["entry_min"], e["entry_px"], A.GOAL,
                              A.STOP, A.HOLD, "keeper", e["signal_min"],
                              e["push_ts_s"], e["signal_no"])
        if r is not None:
            raw_base.append(r)
    raw_base.sort(key=lambda t: (t["entry_min"], t["push_ts_s"], t["signal_no"],
                                 t["signal_min"]))
    base_checks["base_trades"] = len(raw_base)
    base_checks["exit_before_entry_plus_one"] = 0
    base_checks["exit_past_hold"] = 0
    for t in raw_base:
        if int(t["exit_bar"]) < int(t["entry_bar"]) + 1:
            base_checks["exit_before_entry_plus_one"] += 1
        if int(t["exit_bar"]) > int(t["entry_bar"]) + A.HOLD:
            base_checks["exit_past_hold"] += 1
    print("base checks:", base_checks, flush=True)

    results = {}
    for row in ROWS:
        results[row["id"]] = {}
        for m in COST_MULTS:
            trow = time.time()
            A.SLOTS = int(row["slots"])
            scaled = [A.scale_trade(t, m) for t in raw_base]
            entry_mins = [int(t["entry_min"]) for t in scaled]
            rearm_cache = {}
            accs = []
            for day in WHOLE_STARTS:
                accs.append(A.simulate_start_strict(scaled, entry_mins, day, m,
                                                     arr, rearm_cache))
            label = {0.5: "fills half as costly", 1.0: "fills as used",
                     2.0: "fills twice as costly"}[m]
            res = A.summarize(accs, label, m)
            res["slots"] = int(row["slots"])
            res["rearm_cache_entries"] = len(rearm_cache)
            res["cash"] = analyze_cash(accs)
            results[row["id"]][f"m{m:g}"] = res
            c = res["cash"]
            fb = c["fees_before_first_paycheck"]
            wf = c["wallet_to_first_paycheck"]
            wfull = c["wallet_full_run"]
            wr = c["worst_no_paycheck_run_by_fees"]
            wd = c["worst_no_paycheck_run_by_days"]
            print(f"{row['id']} m={m:g}: pays={res['paychecks']} starts_pf={c['starts_with_first_paycheck']}/72 "
                  f"net=${res['net_cash_usd']} fees=${res['fees_paid_usd']} "
                  f"fee_before max_all=${fb['max_all_starts_usd']} max_paid=${fb['max_paid_starts_usd']} "
                  f"med_all=${fb['median_all_starts_usd']} med_paid=${fb['median_paid_starts_usd']} "
                  f"worst_fee_run=${wr['fees_usd'] if wr else None}/{wr['days'] if wr else None}d "
                  f"worst_day_run={wd['days'] if wd else None}d/${wd['fees_usd'] if wd else None} "
                  f"wallet_first max=${wf['max_paid_starts_usd']} med=${wf['median_paid_starts_usd']} "
                  f"wallet_full max=${wfull['max_all_starts_usd']} med=${wfull['median_all_starts_usd']} "
                  f"no_pay={c['starts_without_paycheck']} ({time.time()-trow:.1f}s)", flush=True)
            del accs
            gc.collect()

    # Plain answer: least outside cash to reach a first paycheck at actual
    # (as-used) fills; cost cases are stress cases, not the base plan.
    candidates = []
    for row in ROWS:
        r = results[row["id"]]["m1"]
        c = r["cash"]
        maxw = c["wallet_to_first_paycheck"]["max_paid_starts_usd"]
        if maxw is not None:
            candidates.append((maxw, row, r))
    if candidates:
        candidates.sort(key=lambda x: (x[0], -x[2]["net_cash_usd"]))
        best_cash, best_row, best_res = candidates[0]
        best_c = best_res["cash"]
        best_full = best_c["wallet_full_run"]["max_all_starts_usd"]
        best_starts = best_c["starts_with_first_paycheck"]
        answer_line = (
            f"Least outside cash to reach the first paycheck on the strict engine: "
            f"${best_cash:,.2f} with {best_row['label']} at as-used fills "
            f"(only {best_starts}/72 starts reach a paycheck; ${best_full:,.2f} covers the full year); "
            f"that plan {'pays after that money is spent' if best_res['net_cash_usd'] > 0 else 'still loses money overall'} "
            f"(net {usd(best_res['net_cash_usd'])})."
        )
    else:
        best_cash = None
        best_full = None
        best_starts = 0
        answer_line = "No row reaches a first paycheck, so no outside cash amount can carry it."

    doc = {
        "created": created,
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "live_rule_changed": False, "books_changed": False,
        "bot_touched": False, "console_touched": False,
        "rainforest_jobs_touched": False,
        "format": "scout_100k_cash_needed_v1",
        "rule": "ZECUSD keeper; direct $100k rung; ten/five/two slots of $10,000; goal +5%, stop -1.0%, hold 180m, re-arm after close; challenge +12%/$112k before $97k floor, $1,000 fee; funded $100k, loss line $97k, payout $124k, $12k paycheck, $112k cushion",
        "strict_engine_note": "Same strict engine as audited $100k row: bar-by-bar open marks at bar low after entry bar; no future worst; account dies on breach bar before exits/entries; re-arm only at next bar open after exit bar close signal; depth cost cases scale 0.5x/1.0x/2.0x",
        "tape": {"from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
                 "days": round(WHOLE_MINUTES / 1440.0, 4),
                 "starts": len(WHOLE_STARTS),
                 "start_days": WHOLE_STARTS},
        "base_checks": base_checks,
        "rows": results,
        "cash_definition": {
            "fees_before_first_paycheck": "sum of $1,000 challenge fees paid before the start's first paycheck; starts with no paycheck count all fees paid",
            "worst_run": "fees paid between start/previous paycheck and next paycheck (or tape end); days measured from first fee in the run to next paycheck or tape end",
            "wallet_to_first_paycheck": "smallest outside wallet that pays all fees until the first paycheck arrives = fees paid before first paycheck; starts with no paycheck cannot carry a first paycheck",
            "wallet_full_run": "smallest outside wallet that never goes negative over the whole start when fees are paid from the wallet and paychecks refill it = max cumulative (fees - paychecks)",
        },
        "cost_mults": COST_MULTS,
        "least_cash_answer": answer_line,
        "least_cash_usd": best_cash,
        "least_cash_full_year_wallet_usd": best_full,
        "least_cash_starts_with_paycheck": best_starts,
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    L_ = []
    A_ = L_.append
    A_("# Cash needed before the first paycheck — strict $100,000 rung (Rambo)")
    A_("")
    A_(f"- Created: {created}")
    A_("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.")
    A_("- **Plain record from the small tiers:** On the strict engine the $10,000 rung loses money, and the old $130,380 was a bug number. This report tests whether the paying $100,000 rung can reach a paycheck and how much outside cash it needs to do that.")
    A_("- **Rule:** ZECUSD keeper entry (+2.5% 1m close move over 24m, watch row at signal close, $0.10 push on a $1,000 row, buy at push price, goal +5%, stop -1.0%, hold 180m, re-arm after a close while the keeper signal is still on). Direct $100,000 rung from day one: challenge +12% ($112,000) before the $97,000 floor, $1,000 fee per challenge start; funded starts fresh at $100,000, loss line $97,000 ($3,000 under start), compound to +24% ($124,000), take the 12% paycheck ($12,000), keep 12% cushion ($112,000), repeat. Passed contest rolls into funded with no fee; failed contest or funded loss pays $1,000 for the next challenge.")
    A_("- **Rows:** ten $10,000 slots, five $10,000 slots, two $10,000 slots. Each row is run with fills half as costly (0.5x), as used (1.0x), and twice as costly (2.0x).")
    A_("- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day; each start runs to tape end.")
    A_(f"- **Strict engine:** same bar-by-bar engine as the audited $100k row. Every open slot is marked at the bar low on every bar after its entry bar through its exit bar; only negative marks reduce equity; account dies on the breach bar before exits or entries on that bar. Re-arm checks the keeper signal at the exit bar close and enters at the next bar open. Timing checks: keeper entries **{base_checks['keeper_entries']}**; entry not after signal violations **{base_checks['entry_not_after_signal_violations']}**; push timestamp outside entry bar **{base_checks['push_ts_outside_entry_bar']}**; entry price outside bar **{base_checks['entry_px_outside_bar_range']}**; base trades **{base_checks['base_trades']}**; exit before entry+1 **{base_checks['exit_before_entry_plus_one']}**; exit past 180m **{base_checks['exit_past_hold']}**.")
    A_("")
    A_("## 1. Cash needed before the first paycheck (as-used fills)")
    A_("")
    A_("| Row | Starts with paycheck | Most fees before first paycheck $ (all / paid starts) | Median fees before first paycheck $ (all / paid starts) | Worst no-paycheck fee run $ and days | Worst no-paycheck run by days | Wallet to first paycheck max / median $ (paid starts) | Full-run wallet max / median $ (all starts) | Net cash $ | Paychecks |")
    A_("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in ROWS:
        r = results[row["id"]]["m1"]
        c = r["cash"]
        fb = c["fees_before_first_paycheck"]
        wf = c["wallet_to_first_paycheck"]
        wfull = c["wallet_full_run"]
        wr = c["worst_no_paycheck_run_by_fees"]
        wd = c["worst_no_paycheck_run_by_days"]
        A_(f"| {row['label']} | {c['starts_with_first_paycheck']}/72 | "
           f"{usd(fb['max_all_starts_usd'])} / {usd(fb['max_paid_starts_usd'])} | "
           f"{usd(fb['median_all_starts_usd'])} / {usd(fb['median_paid_starts_usd'])} | "
           f"{usd(wr['fees_usd']) if wr else '-'} / {fmt_num(wr['days']) if wr else '-'} d | "
           f"{fmt_num(wd['days']) if wd else '-'} d / {usd(wd['fees_usd']) if wd else '-'} | "
           f"{usd(wf['max_paid_starts_usd'])} / {usd(wf['median_paid_starts_usd'])} | "
           f"{usd(wfull['max_all_starts_usd'])} / {usd(wfull['median_all_starts_usd'])} | "
           f"{usd(r['net_cash_usd'])} | {r['paychecks']} |")
    A_("")
    A_("- Starts with no paycheck count all fees paid in the 'all' fee-before-first figures. 'Paid starts' medians use only starts that got a first paycheck. Wallet to first paycheck is fees paid before that first paycheck. Full-run wallet is the smallest outside wallet that never goes negative over the whole start when fees come out of it and paychecks refill it.")
    for row in ROWS:
        r = results[row["id"]]["m1"]
        c = r["cash"]
        A_(f"- {row['label']}: starts with first paycheck **{c['starts_with_first_paycheck']}/72**, no paycheck **{c['starts_without_paycheck']}/72**"
           + (f", no-paycheck starts max fees **{usd(c['no_paycheck_starts']['max_total_fees_usd'])}**, max full-run wallet **{usd(c['no_paycheck_starts']['worst_wallet_full_run_usd'])}**."
              if c['starts_without_paycheck'] else "."))
    A_("")
    A_("## 2. Cash-needed line, per start (as-used fills)")
    A_("")
    A_("- Smallest outside wallet that pays all fees until the first paycheck arrives, in start-day order (starts every 5 days from day 0 to day 355). Starts that never got a paycheck are shown as `none`.")
    for row in ROWS:
        r = results[row["id"]]["m1"]
        vals = []
        for s in r["cash"]["per_start_cash_needed"]:
            vals.append("none" if s["wallet_to_first_paycheck_usd"] is None
                        else f"${s['wallet_to_first_paycheck_usd']:,.0f}")
        A_(f"- {row['label']}: " + ", ".join(vals))
    A_("")
    A_("## 3. Cost cases — every row, three fill costs")
    A_("")
    for row in ROWS:
        A_(f"### {row['label']}")
        A_("")
        A_("| Case | Trades | Net cash $ | Paychecks | Fees $ | Net per fee $ | Worst funded mark $ | Starts with paycheck | Most fees before first $ (all / paid) | Median fees before first $ (all / paid) | Worst no-paycheck fee run $ / days | Worst no-paycheck day run days / $ | Wallet to first paycheck max / median $ | Full-run wallet max / median $ | Fill drag $/trade | Full fill drag $ |")
        A_("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for m in COST_MULTS:
            r = results[row["id"]][f"m{m:g}"]
            c = r["cash"]
            fb = c["fees_before_first_paycheck"]
            wf = c["wallet_to_first_paycheck"]
            wfull = c["wallet_full_run"]
            wr = c["worst_no_paycheck_run_by_fees"]
            wd = c["worst_no_paycheck_run_by_days"]
            name = {0.5: "Fills half cost (0.5x)", 1.0: "Fills as used (1x)",
                    2.0: "Fills twice cost (2x)"}[m]
            A_(f"| {name} | {r['executed_trades']:,} | {usd(r['net_cash_usd'])} | {r['paychecks']} | "
               f"{usd(r['fees_paid_usd'])} | {r['net_cash_per_fee_dollar']} | "
               f"{usd(r['worst_funded_mark_usd'])} | {c['starts_with_first_paycheck']}/72 | "
               f"{usd(fb['max_all_starts_usd'])} / {usd(fb['max_paid_starts_usd'])} | "
               f"{usd(fb['median_all_starts_usd'])} / {usd(fb['median_paid_starts_usd'])} | "
               f"{usd(wr['fees_usd']) if wr else '-'} / {fmt_num(wr['days']) if wr else '-'} | "
               f"{fmt_num(wd['days']) if wd else '-'} / {usd(wd['fees_usd']) if wd else '-'} | "
               f"{usd(wf['max_paid_starts_usd'])} / {usd(wf['median_paid_starts_usd'])} | "
               f"{usd(wfull['max_all_starts_usd'])} / {usd(wfull['median_all_starts_usd'])} | "
               f"{usd(r['drag_usd_per_trade'])} | {usd(r['drag_usd_total'])} |")
        A_("")
    A_("- Cost cases scale only the depth-excess fill component (entry bar high excess and exit bar low excess); spread and bar-price part of fills are unchanged. The whole 72-start simulation is rerun for each case.")
    A_("")
    A_("## 4. Answer")
    A_("")
    A_(f"- **{answer_line}**")
    for row in ROWS:
        r = results[row["id"]]["m1"]
        c = r["cash"]
        A_(f"- {row['label']} as used: first-paycheck wallet max **{usd(c['wallet_to_first_paycheck']['max_paid_starts_usd'])}**, "
           f"full-year wallet max **{usd(c['wallet_full_run']['max_all_starts_usd'])}**, "
           f"starts with paycheck **{c['starts_with_first_paycheck']}/72**, net **{usd(r['net_cash_usd'])}**, paychecks **{r['paychecks']}**.")
    A_("")
    A_("## Limits")
    A_("")
    A_("- Wallet to first paycheck is fees paid before that first paycheck; it assumes no other outside cash is needed because challenge fees are the only outside outflow before a paycheck. Full-run wallet adds the requirement that the wallet never goes negative over the whole start while paychecks refill it.")
    A_("- A start that never gets a paycheck cannot be carried to a first paycheck by any wallet; those starts are flagged separately.")
    A_("- Entry bar low is not used in the loss-line mark; marks start on the bar after the entry bar. Re-arm enters at the next bar open. Open trades when a phase ends are dropped with the account at that bar; their fill drag is counted because they executed.")
    A_("- 72 starts overlap in time. Whole-year starts share days; no live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A_("")
    A_("Files: `sweep_out/sequence_100k_cash_needed_rambo.json`, `sequence_100k_cash_needed_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(L_) + "\n", encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print("ANSWER:", answer_line)
    print(f"total elapsed {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
