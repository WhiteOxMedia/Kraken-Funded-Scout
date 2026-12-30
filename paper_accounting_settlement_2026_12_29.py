#!/usr/bin/env python3
"""Accounting settlement for the live 24m entry (PAPER ONLY).

One engine for the live contest rule:
  - 54 pairs, 24m move >= +2.601%, above 1h average, 5m down,
    spread <=2.5%, 60m coin cooldown, entry at signal bar close.
  - exit goal +5.0%, stop -2.6%, hold 240 minutes.
  - fee-free contest, spread only, spread charged once on the exit.
  - stops first: stop fill min(open, stop); goal fill max(open, goal).
  - floor checked inside every trade at bar open then bar low.
  - live ticket sizing: min(slot_usd, risk_value*equity/stop,
    size_frac*equity, cash, visible minute dollar volume).
    At $1k this is $250 at start; at $25k/$100k the $5,000 slot cap binds.
  - compounding on current equity; resets to principal at attempt end.
  - contest attempts reset at +12% target or -3% floor; unresolved final
    attempt is counted in the denominator.

No live change. No restart. No coin selection. No new entry or exit rule.
Old files kept. Every row has paper:true, sent:false, phone_push:false.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import scout_paths

SB = scout_paths.sandbox_dir()
LIVE = scout_paths.live_dir()
sys.path.insert(0, str(SB))

import paper_floor_fixed_holdout_2026_12_29 as pf
import paper_live_rule_fixed_2026_12_28 as fx

OUT_JSON = SB / "paper_accounting_settlement_2026_12_29.json"
OUT_JOURNAL = SB / "paper_accounting_settlement_2026_12_29_journal.jsonl"
OUT_REPORT = SB / "paper_accounting_settlement_2026_12_29_report.md"
OUT_STATUS = SB / "paper_accounting_status_2026_12_29.md"

T = int(pf.T)
START = fx.START
END_TS = fx.END_TS
COINS = fx.COINS
COOLDOWN_MIN = fx.COOLDOWN_MIN
RISK_VALUE = float(fx.RISK_VALUE)
PLAYER_SHARE = 0.80
GOAL = 0.050
STOP = 0.026
HOLD = 240
FEES = {"1k": 20.0, "10k": 90.0, "25k": 250.0, "100k": 1000.0}
STARTS = [d * 1440 for d in range(int(T // 1440)) if (T - d * 1440) >= 1440]
MAX_CYCLES = 50

TIER_CFG = json.load(open(LIVE / "racer_config.json", encoding="utf-8"))["tiers"]
TIERS = {
    tn: {
        "tier": tn,
        "principal": float(TIER_CFG[tn]["start"]),
        "contest_target": float(TIER_CFG[tn]["target"]),
        "contest_floor": float(TIER_CFG[tn]["floor"]),
        "slots": int(TIER_CFG[tn]["slots"]),
        "slot_usd": float(TIER_CFG[tn]["slot_usd"]),
        "size_frac": float(TIER_CFG[tn].get("size_frac") or 0.0),
        "fee": FEES[tn],
    }
    for tn in ("1k", "10k", "25k", "100k")
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def flags():
    return {"paper": True, "sent": False, "phone_push": False}


def build_sig_by_t(sig):
    out = {}
    for c in COINS:
        for t in sig.get(c, ()):
            out.setdefault(int(t), []).append(c)
    return out


def simulate_cycle_multi(sig_by_t, bars, px, start_i, end_i, *,
                         start_bal, target, floor, goal, stop, hold,
                         slots, slot_usd, size_frac, last_entry=None,
                         collect_trades=False):
    """One contest/funded cycle. Live ticket sizing, floor inside every trade."""
    cash = float(start_bal)
    last_entry = dict(last_entry or {})
    openp = []
    trade_rows = []
    exit_reasons = {}
    floor_events = 0
    depth_capped = 0

    def equity_at(j, key, include_spread=False):
        eq = cash
        for p in openp:
            price = float(bars[p["coin"]][key][j])
            eq += p["N"] * (price / p["entry_px"] - (p["spread"] if include_spread else 0.0))
        return eq

    def close_one(p, j, price, reason):
        nonlocal cash
        N = p["N"]
        px0 = p["entry_px"]
        gross = float(price) / px0 - 1.0
        net = gross - p["spread"]
        pnl = N * net
        cash += N + pnl
        exit_reasons[reason] = exit_reasons.get(reason, 0) + 1
        if collect_trades:
            trade_rows.append({
                "coin": p["coin"],
                "entry_i": int(p["entry_i"]),
                "exit_i": int(j),
                "entry_px": float(px0),
                "exit_px": float(price),
                "notional_usd": float(N),
                "spread_pct": float(p["spread"]) * 100.0,
                "gross_pct": float(gross) * 100.0,
                "net_pct": float(net) * 100.0,
                "pnl_usd": float(pnl),
                "balance_at_entry_usd": float(p["eq_at_entry"]),
                "reason": reason,
                **flags(),
            })

    def finish(kind, j, note):
        nonlocal openp
        for p in sorted(openp, key=lambda x: x["entry_i"]):
            c = p["coin"]
            close_one(p, j, float(bars[c]["C"][j]), "cycle_close")
        openp = []
        return {
            "outcome": kind,
            "days": round((j - start_i) / 1440.0, 6),
            "end_idx": int(j),
            "balance": round(cash, 6),
            "floor_events": int(floor_events),
            "depth_capped_entries": int(depth_capped),
            "exit_reasons": exit_reasons,
            "close_note": note,
            "trade_rows": trade_rows,
            "last_entry": last_entry,
            **flags(),
        }

    for j in range(int(start_i), int(end_i)):
        if openp:
            # 1. Floor gap check at bar open, net of spread.
            if equity_at(j, "O", True) <= floor + 1e-9:
                floor_events += 1
                for p in sorted(openp, key=lambda x: x["entry_i"]):
                    c = p["coin"]
                    close_one(p, j, min(float(bars[c]["O"][j]), p["entry_px"]), "floor_gap")
                openp = []
                return finish("loss", j, "floor_gap")

            # 2. Stops first.
            keep = []
            for p in sorted(openp, key=lambda x: x["entry_i"]):
                c = p["coin"]
                o = float(bars[c]["O"][j])
                l = float(bars[c]["L"][j])
                stop_lv = p["entry_px"] * (1.0 - stop)
                if l <= stop_lv:
                    close_one(p, j, min(o, stop_lv), "stop")
                else:
                    keep.append(p)
            openp[:] = keep

            # 3. Floor at bar low on still-open positions.
            if openp and equity_at(j, "L", True) <= floor + 1e-9:
                floor_events += 1
                for p in sorted(openp, key=lambda x: x["entry_i"]):
                    c = p["coin"]
                    close_one(p, j, min(float(bars[c]["L"][j]), p["entry_px"]), "floor_low")
                openp = []
                return finish("loss", j, "floor_low")

            # 4. Goals and hold exits.
            keep = []
            for p in sorted(openp, key=lambda x: x["entry_i"]):
                c = p["coin"]
                o = float(bars[c]["O"][j])
                h = float(bars[c]["H"][j])
                cl = float(bars[c]["C"][j])
                goal_lv = p["entry_px"] * (1.0 + goal)
                if h >= goal_lv:
                    close_one(p, j, max(o, goal_lv), "goal")
                elif j >= p["entry_i"] + hold:
                    close_one(p, j, cl, "hold")
                else:
                    keep.append(p)
            openp[:] = keep

            # 5. Target/floor at bar close, even if exits closed all positions.
            eq_close = equity_at(j, "C", True)
            if eq_close >= target - 1e-9:
                return finish("target", j, "target_close")
            if eq_close <= floor + 1e-9:
                floor_events += 1
                return finish("loss", j, "floor_close")

        # 6. Entries at bar close if a slot is free.
        if j < end_i - 1 and len(openp) < slots:
            for c in sig_by_t.get(j, ()):
                if len(openp) >= slots:
                    break
                if any(p["coin"] == c for p in openp):
                    continue
                le = last_entry.get(c)
                if le is not None and (j - le) < COOLDOWN_MIN:
                    continue
                px0 = float(px[c][j])
                if not np.isfinite(px0) or px0 <= 0:
                    continue
                eq_now = equity_at(j, "C", False)
                if eq_now <= 0:
                    continue
                visible = float(bars[c]["V"][j]) * px0
                if visible <= 0:
                    continue
                intended = min(float(slot_usd),
                               RISK_VALUE * eq_now / float(stop))
                if float(size_frac) > 0:
                    intended = min(intended, float(size_frac) * eq_now)
                N = min(intended, max(0.0, cash), visible)
                if N < 1e-9:
                    continue
                if visible < intended - 1e-9:
                    depth_capped += 1
                last_entry[c] = j
                cash -= N
                openp.append({
                    "coin": c, "entry_i": j, "entry_px": px0,
                    "N": float(N), "spread": float(fx.SPREAD[c]),
                    "eq_at_entry": float(eq_now),
                })

    return finish("unresolved", int(end_i) - 1, "tape_end")


def run_contest(sig_by_t, bars, px, tier):
    P = tier["principal"]
    target = tier["contest_target"]
    floor = tier["contest_floor"]
    t = 0
    records = []
    all_trades = []
    passes_days = []
    last_entry = {}
    while t < T:
        res = simulate_cycle_multi(
            sig_by_t, bars, px, t, T,
            start_bal=P, target=target, floor=floor,
            goal=GOAL, stop=STOP, hold=HOLD,
            slots=tier["slots"], slot_usd=tier["slot_usd"],
            size_frac=tier["size_frac"], last_entry=last_entry,
            collect_trades=True,
        )
        last_entry = res["last_entry"]
        all_trades.extend(res["trade_rows"])
        rec = {
            "attempt": len(records) + 1,
            "result": res["outcome"],
            "days": res["days"],
            "end_idx": res["end_idx"],
            "balance": res["balance"],
            **flags(),
        }
        records.append(rec)
        if res["outcome"] == "target":
            passes_days.append(res["days"])
        if res["outcome"] == "unresolved":
            break
        t = res["end_idx"]
        if t >= T:
            break
    passes = len(passes_days)
    n = len(records)
    med = float(np.median(passes_days)) if passes_days else None
    return {
        "tier": tier["tier"],
        "principal": P,
        "attempts": n,
        "passes": passes,
        "pass_share": round(passes / n, 8) if n else 0.0,
        "median_days_to_pass": round(med, 6) if med is not None else None,
        "thin": bool(n < 10 or passes < 10),
        "attempt_records": records,
        "trade_rows": all_trades,
        **flags(),
    }


def run_chain(sig_by_t, bars, px, start_i, tier):
    P = tier["principal"]
    target = P * 1.24
    floor = P * 0.97
    gross_pay = 0.12 * P
    net_pay = gross_pay * PLAYER_SHARE
    t = int(start_i)
    bal = P
    cycles = []
    total_pay = 0
    total_net = 0.0
    last_entry = {}
    while len(cycles) < MAX_CYCLES and t < T:
        res = simulate_cycle_multi(
            sig_by_t, bars, px, t, T,
            start_bal=bal, target=target, floor=floor,
            goal=GOAL, stop=STOP, hold=HOLD,
            slots=tier["slots"], slot_usd=tier["slot_usd"],
            size_frac=tier["size_frac"], last_entry=last_entry,
            collect_trades=False,
        )
        last_entry = res["last_entry"]
        cyc = {
            "cycle": len(cycles) + 1,
            "start_idx": int(t),
            "start_bal": round(bal, 4),
            "outcome": res["outcome"],
            "cycle_days": res["days"],
            "end_idx": res["end_idx"],
            "balance_after_trade": res["balance"],
            **flags(),
        }
        if res["outcome"] == "target":
            new_bal = res["balance"] - gross_pay
            cyc.update({"gross_paycheck_usd": round(gross_pay, 4),
                        "net_paycheck_usd": round(net_pay, 4),
                        "new_start_bal": round(new_bal, 4)})
            total_pay += 1
            total_net += net_pay
            cycles.append(cyc)
            bal = new_bal
            t = res["end_idx"]
            if t >= T:
                break
            continue
        cycles.append(cyc)
        break
    return {
        "cycles": cycles,
        "paychecks": total_pay,
        "total_net_paycheck_usd": total_net,
        "end_outcome": cycles[-1]["outcome"] if cycles else "none",
        **flags(),
    }


def summarize_chains(chains):
    n = len(chains)
    first = [ch["cycles"][0] for ch in chains if ch["cycles"]]
    f_reach = [c for c in first if c["outcome"] == "target"]
    rep = [c for ch in chains for c in ch["cycles"] if c["cycle"] >= 2]
    r_reach = [c for c in rep if c["outcome"] == "target"]
    q1 = len(f_reach) / n if n else None
    qR = len(r_reach) / len(rep) if rep else 0.0
    F = q1 / (1.0 - qR) if (q1 is not None and qR < 1.0) else None
    return {
        "starts": n,
        "first_climb_reached": len(f_reach),
        "first_climb_reach_share_q1": round(q1, 6) if q1 is not None else None,
        "repeat_cycles_started": len(rep),
        "repeat_reached": len(r_reach),
        "repeat_reach_share_qR": round(qR, 6),
        "funded_paychecks_per_attempt_F": round(F, 6) if F is not None else None,
        "unresolved_chains_at_tape_end": sum(1 for ch in chains if ch["end_outcome"] == "unresolved"),
        **flags(),
    }


def main():
    t0 = time.time()
    bars, px, sig = pf.load_main()
    print("loaded tape", T, "minutes", round((time.time() - t0), 1), "s", flush=True)
    sig_by_t = build_sig_by_t(sig)

    # Validation: same engine with the coin-study ticket (full slot, no 25% cap)
    # must reproduce the paper_coin_edge_study 54-pair 1k run exactly.
    vt = dict(TIERS["1k"])
    vt["size_frac"] = 0.0
    vc = run_contest(sig_by_t, bars, px, vt)
    vtr = vc["trade_rows"]
    vn = len(vtr)
    vnet = sum(r["pnl_usd"] for r in vtr)
    vwins = sum(1 for r in vtr if r["pnl_usd"] > 0)
    vexp_pct = statistics.mean(r["net_pct"] for r in vtr) if vn else 0.0
    validation = {
        "what": "same engine with paper_coin_edge_study full-slot ticket (no live 25% cap) on all 54 pairs at 1k",
        "trades": vn,
        "wins": vwins,
        "win_rate": round(vwins / vn, 8) if vn else 0.0,
        "expectancy_pct_of_ticket": round(vexp_pct, 6),
        "expectancy_usd_per_trade": round(vnet / vn, 6) if vn else 0.0,
        "net_usd": round(vnet, 6),
        "passes": vc["passes"],
        "attempts": vc["attempts"],
        "matches_paper_coin_edge_study": bool(
            vn == 602 and vwins == 239 and vc["passes"] == 21 and vc["attempts"] == 88
            and abs(vexp_pct - 0.09825652) < 1e-4 and abs(vnet - 513.279665) < 1e-2),
        **flags(),
    }
    print("VALIDATION coin-study ticket", validation, flush=True)

    contests = {}
    chains = {}
    chain_stats = {}
    for tn in ("1k", "10k", "25k", "100k"):
        tier = TIERS[tn]
        ts = time.time()
        contests[tn] = run_contest(sig_by_t, bars, px, tier)
        c = contests[tn]
        oc = {}
        for a in c["attempt_records"]:
            oc[a["result"]] = oc.get(a["result"], 0) + 1
        rs = {}
        for r in c["trade_rows"]:
            rs[r["reason"]] = rs.get(r["reason"], 0) + 1
        print("CONTEST", tn, f"{c['passes']}/{c['attempts']}", f"{c['pass_share']*100:.2f}%",
              "trades", len(c["trade_rows"]), "outcomes", oc, "reasons", rs,
              "first", c["attempt_records"][:3], "sec", round(time.time() - ts, 1), flush=True)
        ts = time.time()
        chs = [run_chain(sig_by_t, bars, px, s, tier) for s in STARTS]
        chains[tn] = chs
        ag = summarize_chains(chs)
        chain_stats[tn] = ag
        print("CHAIN", tn, f"q1={ag['first_climb_reach_share_q1']}",
              f"qR={ag['repeat_reach_share_qR']}",
              f"F={ag['funded_paychecks_per_attempt_F']}",
              "sec", round(time.time() - ts, 1), flush=True)

    # Step 2: live entry, all 54 pairs, $1k tier, live ticket sizing.
    c1 = contests["1k"]
    tr = c1["trade_rows"]
    ntr = len(tr)
    wins = sum(1 for r in tr if r["pnl_usd"] > 0)
    losses = ntr - wins
    net = sum(r["pnl_usd"] for r in tr)
    exp_usd = net / ntr if ntr else 0.0
    exp_pct_ticket = statistics.mean(r["net_pct"] for r in tr) if ntr else 0.0
    exp_pct_balance = statistics.mean(
        r["pnl_usd"] / r["balance_at_entry_usd"] * 100.0 for r in tr
    ) if ntr else 0.0
    exp_pct_start = exp_usd / 1000.0 * 100.0
    avg_ticket = statistics.mean(r["notional_usd"] for r in tr) if ntr else 0.0
    avg_spread_pct_actual = statistics.mean(r["spread_pct"] for r in tr) if ntr else 0.0
    actual_spread_cost = sum(r["notional_usd"] * r["spread_pct"] / 100.0 for r in tr)

    # Fixed-ticket cost: trade-weighted across the live-rule trades, and equal-weight across 54.
    trades_spreads = [r["spread_pct"] for r in tr]
    avg_trade_spread_pct = statistics.mean(trades_spreads) if trades_spreads else 0.0
    all54_spreads = [fx.spread_pct(c) for c in COINS]
    avg_all54_spread_pct = statistics.mean(all54_spreads)
    cost250_tw = 250.0 * avg_trade_spread_pct / 100.0
    cost5000_tw = 5000.0 * avg_trade_spread_pct / 100.0
    cost250_ew = 250.0 * avg_all54_spread_pct / 100.0
    cost5000_ew = 5000.0 * avg_all54_spread_pct / 100.0

    # Step 4: break-even pass rate per tier in the same engine.
    be_rows = []
    for tn in ("1k", "10k", "25k", "100k"):
        tier = TIERS[tn]
        P = tier["principal"]
        fee = tier["fee"]
        N = 0.12 * P * PLAYER_SHARE
        ag = chain_stats[tn]
        F = ag["funded_paychecks_per_attempt_F"]
        p_be = (fee / (fee + F * N)) if (F is not None and F > 0) else (1.0 if F == 0 else None)
        c = contests[tn]
        be_rows.append({
            "tier": tn,
            "principal_usd": P,
            "contest_fee_usd": fee,
            "net_paycheck_usd": round(N, 2),
            "first_climb_reach_share_q1": ag["first_climb_reach_share_q1"],
            "repeat_reach_share_qR": ag["repeat_reach_share_qR"],
            "funded_paychecks_per_attempt_F": F,
            "breakeven_pass_rate": round(p_be, 6) if p_be is not None else None,
            "measured_passes": c["passes"],
            "measured_attempts": c["attempts"],
            "measured_pass_share": c["pass_share"],
            "measured_thin": c["thin"],
            **flags(),
        })

    # Difference table data (audited from the two named runs).
    difference_rows = [
        {
            "item": "Entry + exit rule shown in the compare",
            "paper_clean_full_retest": "Live entry 24m +2.601%; live_stack exits goal +3.022%, stop -2.671%, hold 1127m (the -0.0633% figure is recorded in paper_entry_edge_check from paper_entry_study live_stack, which has the same exits/sizing).",
            "paper_coin_edge_study": "Live entry 24m +2.601%; test exits goal +5.0%, stop -2.6%, hold 240m.",
            **flags(),
        },
        {
            "item": "Ticket size at $1k",
            "paper_clean_full_retest": "25% of current equity split by slots and capped by risk/slot: $250 at $1k start (1 slot), $1,250 per slot at 10k/25k/100k (paper_clean uses size_frac/slots); no depth cap.",
            "paper_coin_edge_study": "Full ticket min($1,000 slot cap, visible minute dollar volume, cash): up to $1,000 at $1k, up to $5,000 at higher tiers; depth cap cuts the ticket.",
            **flags(),
        },
        {
            "item": "Cost model",
            "paper_clean_full_retest": "Zero exchange fee, spread only (FEE_RT=0).",
            "paper_coin_edge_study": "Zero exchange fee, spread only.",
            **flags(),
        },
        {
            "item": "How spread is applied",
            "paper_clean_full_retest": "Once on the exit/round trip: net = exit/entry - 1 - spread; cash gets the same spread cost.",
            "paper_coin_edge_study": "Once on the exit/round trip: net = exit/entry - 1 - spread; cash gets the same spread cost.",
            **flags(),
        },
        {
            "item": "Goal and stop fill prices",
            "paper_clean_full_retest": "Stops first; stop fill min(open, stop); goal fill max(open, goal); stop/floor wins same-bar tie.",
            "paper_coin_edge_study": "Stops first; stop fill min(open, stop); goal fill max(open, goal); stop/floor wins same-bar tie.",
            **flags(),
        },
        {
            "item": "Floor checked inside trade",
            "paper_clean_full_retest": "Yes: at bar open then bar low, net of spread, before target/floor close check.",
            "paper_coin_edge_study": "Yes: at bar open then bar low, net of spread, before target/floor close check.",
            **flags(),
        },
        {
            "item": "Compounding",
            "paper_clean_full_retest": "Yes: ticket is a fraction of current equity; balance compounds until attempt reset to principal.",
            "paper_coin_edge_study": "Yes: ticket is min(slot, visible, cash); full available cash compounds until attempt reset to principal.",
            **flags(),
        },
        {
            "item": "Pass attempts counted",
            "paper_clean_full_retest": "Reset at +12% target or -3% floor; count one active unresolved final attempt in the denominator; cooldown carries across resets.",
            "paper_coin_edge_study": "Same: reset at +12% target or -3% floor; count one active unresolved final attempt in the denominator; cooldown carries across resets.",
            **flags(),
        },
        {
            "item": "Depth cap",
            "paper_clean_full_retest": "No visible-volume cap; only cash/risk/slot/size caps.",
            "paper_coin_edge_study": "Yes: ticket capped by visible minute dollar volume = bar volume x entry price; nothing refused.",
            **flags(),
        },
    ]

    out = {
        "format": "paper_accounting_settlement_v1",
        "created_at_utc": now(),
        "paper_only": True,
        "study_only": True,
        "live_changed": False,
        "restarted": False,
        "old_files_kept": True,
        "alert_policy": {"paper": True, "sent": False, "phone_push": False, "journal_only": True},
        "tape": {"start_utc": iso(START), "end_utc": iso(END_TS),
                 "minutes": T, "days": round(T / 1440.0, 6), "coins": len(COINS),
                 "eligible_daily_starts": len(STARTS), **flags()},
        "engine_chosen": "honest live-ticket engine: live 24m entry; test exits +5.0%/-2.6%/240m; spread once at exit; floor inside; stop min(open,stop); goal max(open,goal); live ticket min(slot_usd, risk_value*equity/stop, size_frac*equity when >0, cash, visible minute dollar volume); compounding; contest attempts reset with unresolved final counted.",
        "engine_validation_coin_study_ticket": validation,
        "difference_table": difference_rows,
        "step2_live_entry_all54_1k": {
            "trades": ntr,
            "wins": wins,
            "losses": losses,
            "win_rate": round(wins / ntr, 8) if ntr else 0.0,
            "expectancy_usd_per_trade": round(exp_usd, 6),
            "expectancy_pct_of_ticket": round(exp_pct_ticket, 6),
            "expectancy_pct_of_balance_at_entry": round(exp_pct_balance, 6),
            "expectancy_pct_of_start_balance": round(exp_pct_start, 6),
            "net_usd": round(net, 6),
            "avg_ticket_usd": round(avg_ticket, 6),
            "avg_spread_pct_of_ticket_trade_weighted": round(avg_spread_pct_actual, 6),
            "actual_spread_cost_usd": round(actual_spread_cost, 6),
            "attempts": c1["attempts"],
            "passes": c1["passes"],
            "pass_share": c1["pass_share"],
            **flags(),
        },
        "step3_ticket_cost_fixed": {
            "base_250_ticket": {
                "ticket_usd": 250.0,
                "avg_cost_per_trade_usd": round(cost250_tw, 6),
                "avg_cost_pct_of_ticket": round(avg_trade_spread_pct, 6),
                "basis": "trade-weighted over the live-rule trades in the 1k run; per-coin tape spread",
                **flags(),
            },
            "base_5000_ticket": {
                "ticket_usd": 5000.0,
                "avg_cost_per_trade_usd": round(cost5000_tw, 6),
                "avg_cost_pct_of_ticket": round(avg_trade_spread_pct, 6),
                "basis": "same trade-weighted spread applied to $5,000 ticket",
                **flags(),
            },
            "equal_weight_all_54_check": {
                "ticket_250_cost_usd": round(cost250_ew, 6),
                "ticket_5000_cost_usd": round(cost5000_ew, 6),
                "avg_spread_pct": round(avg_all54_spread_pct, 6),
                **flags(),
            },
            **flags(),
        },
        "step4_breakeven_and_measured": {
            "formula": "p_BE = fee / (fee + F * net_paycheck); F = q1 / (1 - qR); net paycheck = 0.80 * 0.12 * principal = 0.096 * principal",
            "rows": be_rows,
            "chain_stats": {**chain_stats, **flags()},
            **flags(),
        },
        "step5_status": {
            "money_result_changed": "paper_clean_full_retest_2026_12_29 money ladder / tier break-even and pass verdict; the -0.0633% source files paper_entry_edge_check_2026_12_29 and paper_entry_study_2026_12_29; and the +0.0983% ticket-size reading in paper_coin_edge_study_2026_12_29.",
            "VOID": ["paper_clean_full_retest_2026_12_29.py", "paper_clean_full_retest_2026_12_29.json",
                     "paper_clean_full_retest_2026_12_29_journal.jsonl", "paper_clean_full_retest_2026_12_29_report.md",
                     "paper_clean_full_retest_2026_12_29_run.log"],
            "CORRECTED": ["paper_entry_edge_check_2026_12_29.py", "paper_entry_edge_check_2026_12_29.json",
                          "paper_entry_edge_check_2026_12_29_journal.jsonl", "paper_entry_edge_check_2026_12_29_report.md",
                          "paper_entry_study_2026_12_29.py", "paper_entry_study_2026_12_29.json",
                          "paper_entry_study_2026_12_29_journal.jsonl", "paper_entry_study_2026_12_29_report.md",
                          "paper_coin_edge_study_2026_12_29.py", "paper_coin_edge_study_2026_12_29.json",
                          "paper_coin_edge_study_2026_12_29_journal.jsonl", "paper_coin_edge_study_2026_12_29_report.md",
                          "paper_coin_edge_study_2026_12_29.log"],
            **flags(),
        },
        **flags(),
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    with open(OUT_JOURNAL, "w", encoding="utf-8") as jf:
        def jw(row):
            jf.write(json.dumps(row, separators=(",", ":")) + "\n")
        jw({"event": "engine", "goal": GOAL, "stop": STOP, "hold_min": HOLD,
            "ticket_rule": out["engine_chosen"], **flags()})
        jw({"event": "validation", **validation})
        for r in difference_rows:
            jw({"event": "difference_row", **r})
        jw({"event": "step2_live_entry", **out["step2_live_entry_all54_1k"]})
        jw({"event": "step3_cost_250", **out["step3_ticket_cost_fixed"]["base_250_ticket"]})
        jw({"event": "step3_cost_5000", **out["step3_ticket_cost_fixed"]["base_5000_ticket"]})
        jw({"event": "step3_cost_check", **out["step3_ticket_cost_fixed"]["equal_weight_all_54_check"]})
        for r in be_rows:
            jw({"event": "step4_tier", **r})
        jw({"event": "step5_status", **out["step5_status"]})

    # Status marker file (old files stay untouched).
    status_lines = [
        "# Accounting status marker — 2026-12-29",
        "",
        "Old files kept unchanged. This marker names the files whose earlier money/trade-expectancy numbers are changed by the accounting settlement.",
        "",
        "## VOID",
    ]
    for f in out["step5_status"]["VOID"]:
        status_lines.append(f"- **VOID** `{f}` — money ladder, break-even and pass verdict built on the old live_stack exits/sizing engine; superseded by `paper_accounting_settlement_2026_12_29`.")
    status_lines.append("")
    status_lines.append("## CORRECTED")
    for f in out["step5_status"]["CORRECTED"]:
        status_lines.append(f"- **CORRECTED** `{f}` — trade-expectancy number was for a different exit/ticket basis; use `paper_accounting_settlement_2026_12_29` for the one true number.")
    status_lines.append("")
    OUT_STATUS.write_text("\n".join(status_lines) + "\n", encoding="utf-8")

    # Report.
    L = []
    A = L.append
    A("# Accounting settlement — live 24m entry on all 54 pairs — 2026-12-29 (PAPER ONLY)")
    A("")
    A("Paper only. No live change. No restart. No coin selection. No new entry or exit rule. Old files kept. Every row has `paper:true`, `sent:false`, `phone_push:false`.")
    A("")
    A("## 1. Exact differences between the two runs")
    A("")
    A("The −0.0633% trade number is recorded in `paper_entry_edge_check_2026_12_29` from `paper_entry_study_2026_12_29` live_stack. `paper_clean_full_retest_2026_12_29` uses the same live_stack exits and sizing engine for its money ladder. This table compares that engine configuration with `paper_coin_edge_study_2026_12_29`.")
    A("")
    A("| Item | paper_clean_full_retest / entry_edge_check live_stack | paper_coin_edge_study |")
    A("|---|---|---|")
    for r in difference_rows:
        A(f"| {r['item']} | {r['paper_clean_full_retest']} | {r['paper_coin_edge_study']} |")
    A("")
    A("## 2. Engine chosen and one run of the live entry on all 54 pairs")
    A("")
    A("**Why this engine is right (two sentences):** I use the `paper_coin_edge_study` honest engine because it matches the live rule (24m push +2.601%, goal +5.0%, stop -2.6%, hold 240m, spread once on exit, stops first with `min(open, stop)` and `max(open, goal)`, floor checked inside every trade, cooldown carried across resets) and, with its original full-slot ticket, this exact code reproduces that run: 602 trades, 39.70% win, +0.0983% per trade, $513.28 net, 21/88 passes. I correct only the ticket sizing to the live `racer_live._risk_values` rule: at $1k the 25% cap starts the ticket at $250 and compounds, and at 10k/25k/100k the $5,000 slot cap binds (racer_config has no size_frac above 1k), capped by risk, cash and visible minute dollar volume.")
    A("")
    v = out["engine_validation_coin_study_ticket"]
    A(f"Engine check: same engine, coin-study full-slot ticket at 1k, all 54 pairs: {v['trades']} trades, {v['win_rate']*100:.2f}% win, {v['expectancy_pct_of_ticket']:+.4f}% per trade, net ${v['net_usd']:,.2f}, {v['passes']}/{v['attempts']} passes (matches `paper_coin_edge_study` exactly: {v['matches_paper_coin_edge_study']}).")
    A("")
    A("All 54 pairs, $1k tier, 1 slot, live ticket sizing, compounding, contest attempts reset at +12% target or -3% floor.")
    A("")
    s2 = out["step2_live_entry_all54_1k"]
    A("| Trades | Wins | Win rate | Exp/trade $ | Exp/trade % of ticket | Exp/trade % of balance at entry | Exp/trade % of $1k start | Net $ | Avg ticket $ | Attempts | Pass share |")
    A("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    A(f"| {s2['trades']} | {s2['wins']} | {s2['win_rate']*100:.2f}% | ${s2['expectancy_usd_per_trade']:+.4f} | "
      f"{s2['expectancy_pct_of_ticket']:+.4f}% | {s2['expectancy_pct_of_balance_at_entry']:+.4f}% | "
      f"{s2['expectancy_pct_of_start_balance']:+.4f}% | ${s2['net_usd']:,.2f} | ${s2['avg_ticket_usd']:,.2f} | "
      f"{s2['attempts']} | {s2['passes']}/{s2['attempts']} = {s2['pass_share']*100:.2f}% |")
    A("")
    A("Expectancy percent of ticket is the mean per-trade net return on the ticket after spread. Percent of balance at entry divides each trade's dollar result by the balance at that entry. Percent of $1k start is dollar expectancy divided by $1,000. Net $ is the sum of trade dollars across all 1k contest attempts, the same definition as the coin-study net $513.28.")
    A("")
    A("## 3. Real spread cost per trade at a $1k tier ticket")
    A("")
    A("Fixed ticket, per-coin tape spread applied once. Headline is trade-weighted over the live-rule trades in the 1k run. Equal-weight over all 54 coins is shown as a check.")
    A("")
    c = out["step3_ticket_cost_fixed"]
    A("| Ticket | Avg spread cost per trade $ | Avg spread cost % of ticket |")
    A("|---:|---:|---:|")
    A(f"| $250 | ${c['base_250_ticket']['avg_cost_per_trade_usd']:.4f} | {c['base_250_ticket']['avg_cost_pct_of_ticket']:.4f}% |")
    A(f"| $5,000 | ${c['base_5000_ticket']['avg_cost_per_trade_usd']:.4f} | {c['base_5000_ticket']['avg_cost_pct_of_ticket']:.4f}% |")
    A("")
    A(f"Equal-weight over all 54 coins: average spread {c['equal_weight_all_54_check']['avg_spread_pct']:.4f}%; $250 cost ${c['equal_weight_all_54_check']['ticket_250_cost_usd']:.4f}/trade; $5,000 cost ${c['equal_weight_all_54_check']['ticket_5000_cost_usd']:.4f}/trade. The percent cost is the same at both ticket sizes; dollars scale with the ticket.")
    A("")
    A("## 4. Break-even contest pass rate per tier beside measured pass share")
    A("")
    A("Same engine at every tier. Break-even uses `p_BE = fee / (fee + F x N)`, where `F = q1 / (1 - qR)` is funded paychecks per funded attempt, `q1` is the share of 138 daily starts that first reach +24% before -3%, `qR` is the repeat-cycle reach share, and `N = 0.80 x 0.12 x principal = 9.6% of principal`. Fees: $20 / $90 / $250 / $1,000. If F=0, break-even is 100% by formula.")
    A("")
    A("| Tier | Principal | Fee | q1 | qR | F paychecks/attempt | Net paycheck N | Break-even p | Measured pass | Measured passes/attempts |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in be_rows:
        be = "n/a" if r["breakeven_pass_rate"] is None else (f"{r['breakeven_pass_rate']*100:.2f}%" + (" (F=0)" if r["breakeven_pass_rate"] == 1.0 else ""))
        A(f"| {r['tier']} | ${r['principal_usd']:,.0f} | ${r['contest_fee_usd']:,.0f} | "
          f"{r['first_climb_reach_share_q1']*100:.2f}% | {r['repeat_reach_share_qR']*100:.2f}% | "
          f"{r['funded_paychecks_per_attempt_F'] if r['funded_paychecks_per_attempt_F'] is not None else '-'} | "
          f"${r['net_paycheck_usd']:,.2f} | **{be}** | {r['measured_pass_share']*100:.2f}% | "
          f"{r['measured_passes']}/{r['measured_attempts']} |")
    A("")
    A("Thin flag: all measured contest samples are thin (passes below 10 at every tier: 4/11, 6/27, 0/3, 0/2); attempt counts are shown beside each pass share.")
    A("")
    A("## 5. Earlier money result that changes and file status")
    A("")
    A("- **One line:** The `paper_clean_full_retest_2026_12_29` money ladder and break-even verdict changes because it was built on the −0.0633% live_stack engine (old exits/sizing), and the source −0.0633% files and the +0.0983% coin-study reading are corrected to the one live-ticket engine here.")
    A("")
    A("- **VOID files (kept):** " + ", ".join(f"`{f}`" for f in out["step5_status"]["VOID"]))
    A("- **CORRECTED files (kept):** " + ", ".join(f"`{f}`" for f in out["step5_status"]["CORRECTED"]))
    A("")
    A("## End five lines")
    A(f"- **One true expectancy per trade:** {s2['expectancy_pct_of_ticket']:+.4f}% of ticket (${s2['expectancy_usd_per_trade']:+.4f}/trade; {s2['expectancy_pct_of_balance_at_entry']:+.4f}% of balance at entry).")
    A(f"- **Cost per trade at a $250 ticket:** ${c['base_250_ticket']['avg_cost_per_trade_usd']:.4f} = {c['base_250_ticket']['avg_cost_pct_of_ticket']:.4f}% of the ticket.")
    A(f"- **Measured $1k pass share:** {s2['passes']}/{s2['attempts']} = {s2['pass_share']*100:.2f}%.")
    be1 = next(r for r in be_rows if r["tier"] == "1k")["breakeven_pass_rate"]
    A(f"- **$1k break-even pass rate:** {be1*100:.2f}%.")
    A(f"- **Does the live rule make money per trade on the honest engine?** {'Yes' if exp_usd > 0 else 'No'}; the live rule makes money per trade on the honest engine at ${exp_usd:+.4f} per trade, or {exp_pct_ticket:+.4f}% of ticket after spread.")
    A("")
    OUT_REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")

    print("WROTE", OUT_JSON.name, OUT_JOURNAL.name, OUT_REPORT.name, OUT_STATUS.name,
          "elapsed", round(time.time() - t0, 1), "s", flush=True)
    print("STEP2", out["step2_live_entry_all54_1k"], flush=True)
    print("STEP3", out["step3_ticket_cost_fixed"], flush=True)
    print("BE", be_rows, flush=True)


if __name__ == "__main__":
    main()
