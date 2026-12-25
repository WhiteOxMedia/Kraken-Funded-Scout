"""AVAX+ADA and a ZEC-guarded three-coin book (Rambo).

Batch: Rambo. Paper only. sent:false. No live rule, book, console field,
live job, live data, cache, push or phone push changed.

Variants:
  1. AVAX+ADA only, each coin its own rule, one position at a time, full
     $1,000 slot, no swap.
  2. Same three coins as d400b0b (AVAX+ADA+ZEC), with ONE change only:
     ZEC may take at most ONE trade per calendar day (its own entry day).
     Once ZEC has taken a trade that day, later ZEC signals that day are
     skipped. AVAX and ADA are never blocked.
     Why this guard: it caps ZEC's footprint for the whole day. A short
     30-minute signal window only protects a small part of the day, so
     ZEC can still crowd the rest of the day.
  Control: AVAX alone, its own rule, same path (same verified numbers).

Rules:
  * AVAXUSD: pullback 0.625%, push $0.10, goal +5%, stop -2%, hold 90m
  * ADAUSD:  pullback 0.625%, push $1.00, goal +3%, stop -1.5%, hold 90m
  * ZECUSD:  pullback 0.250%, push $1.00, goal +8%, stop -2%, hold 90m

Priority: earliest push time first; exact same push time -> AVAXUSD,
then ADAUSD, then ZECUSD (AVAX proven 31/45; ADA 14/45 beats ZEC
13/45).  A trade arriving while a position is open is skipped.

Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970),
floor checked on worst open mark and realised close; pass = target
before any floor touch.  Main 45 starts every 5th day; unseen 39-day
slice full tape and 8 starts the slice allows.  A version counts only
if it holds up unseen too: unseen net > $0 and zero unseen 8-start
floor touches.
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
import sequence_ownrules_combined_2026_12_23 as CB

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_ownrules_guard_rambo.json"
OUT_MD = HERE / "SEQUENCE_OWNRULES_GUARD_RAMBO_REPORT.md"

START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
START_STEP = 5
N_MAIN = 224
N_UNSEEN = 39
UNSEEN_START = 224
DT_MAIN = M.DT_MAIN
DT_UNSEEN = M.DT_UNSEEN
RULES = CB.RULES
PRIORITY = CB.PRIORITY
VERSIONS = [
    ("avax_alone", "Control: AVAX alone (own rule)", ["AVAXUSD"]),
    ("avax_ada", "Variant 1: AVAX + ADA only (own rules)", ["AVAXUSD", "ADAUSD"]),
    ("guarded_three", "Variant 2: AVAX + ADA + ZEC, ZEC max one trade per day",
     ["AVAXUSD", "ADAUSD", "ZECUSD"]),
]


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def portfolio_sequence(cands, start_min, use_guard):
    """One position at a time, no swap; optional ZEC one-trade-per-day guard."""
    usable = [c for c in cands if int(c["signal_bar"]) >= int(start_min)]
    usable.sort(key=lambda c: (c["push_ts_s"], PRIORITY[c["coin"]],
                              c["coin"], c["signal_no"]))
    out = []
    last_exit = -1
    blocked = 0
    zec_days_used = set()
    for c in usable:
        if int(c["entry_bar"]) < last_exit:
            continue
        if use_guard and c["coin"] == "ZECUSD":
            day = int(c["entry_day"])
            if day in zec_days_used:
                blocked += 1
                continue
            zec_days_used.add(day)
        out.append(c)
        last_exit = int(c["exit_bar"])
    return out, blocked


def eval_starts_guard(cands, start_days, use_guard):
    rows = []
    for s in start_days:
        sm = int(s) * 1440
        seq, blocked = portfolio_sequence(cands, sm, use_guard)
        if not seq:
            rows.append({"start_day": int(s), "pass": False,
                         "result": "FAIL_no_trades", "days": None,
                         "worst_balance": START_BAL, "floor_touch": None,
                         "trades_executed": 0, "zec_blocked": int(blocked)})
            continue
        w = M._walk(seq, TARGET_BAL, FLOOR_BAL)
        days = None
        if w["pass"]:
            days = round((w["events"][-1]["exit_minute"] - sm) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = (ft.get("exit_minute") if ft.get("at") == "close"
                  else ft.get("entry_minute"))
            days = round((tm - sm) / 1440.0, 4) if tm is not None else None
        rows.append({
            "start_day": int(s),
            "pass": bool(w["pass"]),
            "result": w["result"],
            "days": days,
            "worst_balance": round(float(w["worst_balance"]), 4),
            "final_balance": round(float(w["final_balance"]), 4),
            "floor_touch": w["floor_touch"],
            "trades_executed": int(w["trades_executed"]),
            "zec_blocked": int(blocked),
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    return {
        "starts": len(rows),
        "passes": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4) if rows else 0.0,
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n,
        "no_target": sum(1 for r in rows if r["result"] == "FAIL_no_target"),
        "no_trades": sum(1 for r in rows if r["result"] == "FAIL_no_trades"),
        "min_worst_balance": round(float(min(r["worst_balance"] for r in rows)), 4),
        "mean_worst_balance": round(float(np.mean([r["worst_balance"] for r in rows])), 4),
        "total_zec_blocked": int(sum(r["zec_blocked"] for r in rows)),
        "per_start": rows,
    }


def evaluate_version(key, label, coins, all_m, all_u, use_guard):
    cm = [c for coin in coins for c in all_m[coin]]
    cu = [c for coin in coins for c in all_u[coin]]
    seq_m, blk_m = portfolio_sequence(cm, 0, use_guard)
    wf_m = CB.walk_stats(seq_m, DT_MAIN, 1e18, -1e18)
    jm = eval_starts_guard(cm, list(range(0, N_MAIN, START_STEP)), use_guard)
    seq_u, blk_u = portfolio_sequence(cu, 0, use_guard)
    wf_u = CB.walk_stats(seq_u, DT_UNSEEN, 1e18, -1e18)
    ju = eval_starts_guard(cu, list(range(0, N_UNSEEN, START_STEP)), use_guard)
    holds_unseen = bool(wf_u["net_usd"] > 0 and ju["floor_touches"] == 0)
    return {
        "key": key,
        "label": label,
        "coins": coins,
        "rules": {c: RULES[c] for c in coins},
        "guard": ("none" if not use_guard else
                  "ZECUSD may take at most one trade per calendar day"),
        "main": {"full_tape": wf_m, "starts": jm,
                 "zec_blocked_full": int(blk_m)},
        "unseen": {"full_tape": wf_u, "starts": ju,
                   "zec_blocked_full": int(blk_u)},
        "holds_up_unseen": holds_unseen,
    }


def verdict_rank(v):
    """Keeper rank: holds unseen, then main passes, then main net, fewer floors."""
    return (1 if v["holds_up_unseen"] else 0,
            v["main"]["starts"]["passes"],
            v["main"]["full_tape"]["net_usd"],
            -v["main"]["starts"]["floor_touches"],
            v["unseen"]["full_tape"]["net_usd"])


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    am = {c: M.load_coin_slice(z, c, 0, N_MAIN) for c in RULES}
    au = {c: M.load_coin_slice(z, c, UNSEEN_START, N_UNSEEN) for c in RULES}
    all_m = {}
    all_u = {}
    for c, rule in RULES.items():
        cm, cu = CB.build_coin_cands(c, rule, am[c], au[c], spreads)
        all_m[c] = cm
        all_u[c] = cu
        print(f"{c} pushed main={len(cm)} unseen={len(cu)} "
              f"spread={spreads[c]['cost_rt']*100:.4f}%", flush=True)

    versions = {}
    for key, label, coins in VERSIONS:
        use_guard = (key == "guarded_three")
        v = evaluate_version(key, label, coins, all_m, all_u, use_guard)
        versions[key] = v
        mf = v["main"]["full_tape"]; ms = v["main"]["starts"]
        uf = v["unseen"]["full_tape"]; us = v["unseen"]["starts"]
        print(f"{key:14s} main pass {ms['passes']}/45 med {ms['median_days']} "
              f"floor {ms['floor_touches']} net {mf['net_usd']} trades {mf['trades']} "
              f"worst {mf['worst_balance']} | unseen net {uf['net_usd']} "
              f"trades {uf['trades']} worst {uf['worst_balance']} "
              f"pass8 {us['passes']}/{us['starts']} floor8 {us['floor_touches']} "
              f"holds {v['holds_up_unseen']} zec_blocked {v['main']['zec_blocked_full']}",
              flush=True)

    # Verify the prior numbers used for the control and Variant 1 read.
    assert versions["avax_alone"]["main"]["starts"]["passes"] == 31
    assert abs(versions["avax_alone"]["main"]["full_tape"]["net_usd"] - 328.91) < 0.01
    assert versions["avax_ada"]["main"]["starts"]["passes"] == 29
    assert abs(versions["avax_ada"]["main"]["full_tape"]["net_usd"] - 336.73) < 0.01
    assert versions["avax_ada"]["main"]["full_tape"]["trades"] == 39
    assert versions["avax_ada"]["main"]["starts"]["floor_touches"] == 5
    assert abs(versions["avax_ada"]["unseen"]["full_tape"]["net_usd"] - 138.44) < 0.01
    assert versions["avax_ada"]["unseen"]["full_tape"]["trades"] == 12
    assert versions["avax_ada"]["unseen"]["starts"]["passes"] == 2

    keeper_key = max(versions, key=lambda k: verdict_rank(versions[k]))
    keeper = versions[keeper_key]

    # Previous unguarded three-coin context from d400b0b; not rerun here.
    prior_three = {
        "commit": "d400b0b",
        "main_passes": "16/45", "median_days": 26.72,
        "main_net_usd": 568.16, "main_trades": 202,
        "main_worst_balance": 766.89, "floor_touches": 17,
        "unseen_net_usd": 313.13, "unseen_trades": 31,
        "unseen_worst_balance": 927.68, "unseen_passes": "4/8",
        "unseen_floors": 2, "holds_unseen": False,
    }

    controls = [
        "All runs use the real watch-row path, own per-coin spread, own dip row and own pullback; one position at a time, full $1,000 slot, no swap.",
        "AVAX alone control matches c4e10e4/d400b0b: 31/45, +$328.91 on 33 main trades, +$100.04 on 6 unseen trades. AVAX+ADA matches the d400b0b leave-one-out read: 29/45, +$336.73 on 39 main trades, +$138.44 on 12 unseen trades, 2/8 unseen passes.",
        "Variant 2 changes one thing only: ZEC may take at most one trade per calendar day (its own entry day). AVAX and ADA are never blocked.",
        "Tie rule: earliest push time first; exact same push time -> AVAXUSD, then ADAUSD, then ZECUSD. A trade arriving while a position is open is skipped.",
        "Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts; unseen 39-day slice full tape and 8 starts.",
        "A version counts only if it holds up unseen: unseen net > $0 and zero unseen 8-start floor touches. Unseen slice is 39 days and allows 8 starts; it is a short check. 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative.",
    ]

    doc = {
        "format": "scout_sequence_ownrules_guard_result_v1",
        "kind": "sequence_ownrules_guard_watchpath_contest",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "live_jobs_touched": False,
        "rules": RULES,
        "priority_order": ["AVAXUSD", "ADAUSD", "ZECUSD"],
        "guard": {
            "mode": "zec_max_one_trade_per_calendar_day",
            "signal_definition": "ZEC entry_day; after one ZEC trade on a day, later ZEC entries that day are skipped",
            "why": "It caps ZEC for the whole day. A short 30-minute window around AVAX/ADA signals only protects a small part of the day, so ZEC can still crowd the rest of the day.",
            "fresh_start_filter": "each fresh start resets the ZEC day set; only entries at or after the start minute are considered",
        },
        "versions": versions,
        "keeper_key": keeper_key,
        "keeper_label": keeper["label"],
        "prior_unguarded_three_coin_context": prior_three,
        "controls": controls,
    }

    L = []
    L.append("# AVAX+ADA and ZEC-guarded three-coin book (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.")
    L.append("- Each coin keeps its own rule, own spread from `spread_table.json`, own dip low and own pullback row. Real Scout watch-row path: watch close -> row net >= push figure within the rule hold cap -> enter at push price; exits scan the next hold minutes (goal, stop, stop first on tie, timeout at close). One position at a time, full $1,000 slot, no swap.")
    L.append("- Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts every 5th day; unseen 39-day slice full tape and 8 starts.")
    L.append("- A version counts only if it holds up unseen too: unseen net > $0 and zero unseen 8-start floor touches.")
    L.append("")
    L.append("## 1. Rules and guard")
    L.append("")
    L.append("| Coin | Pullback | Push | Goal | Stop | Hold | Spread RT |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for c in ("AVAXUSD", "ADAUSD", "ZECUSD"):
        r = RULES[c]
        L.append(f"| {c} | {r['pullback']*100:.3f}% | ${r['push_usd']:.2f} | "
                 f"+{r['goal']*100:g}% | -{r['stop']*100:g}% | {r['hold']}m | "
                 f"{spreads[c]['spread_rt_pct']:.4f}% |")
    L.append("")
    L.append("- **Variant 2 guard (one change only):** ZEC may take at most one trade per calendar day. Once ZEC takes a trade that day, later ZEC entries that day are skipped. AVAX and ADA are never blocked.")
    L.append("- **Why this guard:** it caps ZEC for the whole day. A short 30-minute window around AVAX/ADA signals only protects a small part of the day, so ZEC can still crowd the rest of the day.")
    L.append("- **Tie rule:** earliest push time first; exact same push time -> AVAXUSD, then ADAUSD, then ZECUSD. A trade arriving while a position is open is skipped.")
    L.append("")
    L.append("## 2. Results — contest path")
    L.append("")
    L.append("| Version | Coins | Main passes | Median days | Main floor touches | Main net $ | Main trades | Main worst balance $ | Main start min worst $ | Unseen net $ | Unseen trades | Unseen worst balance $ | Unseen 8-start passes/floors | Holds unseen? |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
    for key, label, coins in VERSIONS:
        v = versions[key]
        mf = v["main"]["full_tape"]; ms = v["main"]["starts"]
        uf = v["unseen"]["full_tape"]; us = v["unseen"]["starts"]
        L.append(f"| {label} | {', '.join(coins)} | {ms['passes']}/45 | "
                 f"{fmt_days(ms['median_days'])} | {ms['floor_touches']} | "
                 f"{fmt_money(mf['net_usd'])} | {mf['trades']} | "
                 f"{fmt_money(mf['worst_balance'])} | "
                 f"{fmt_money(ms['min_worst_balance'])} | "
                 f"{fmt_money(uf['net_usd'])} | {uf['trades']} | "
                 f"{fmt_money(uf['worst_balance'])} | "
                 f"{us['passes']}/{us['starts']} / {us['floor_touches']} | "
                 f"{'YES' if v['holds_up_unseen'] else 'NO'} |")
    L.append("")
    L.append("- Prior unguarded three-coin book (`d400b0b`, not rerun): 16/45, 26.72d, 17 floors, +$568.16 on 202 trades, unseen +$313.13 on 31 trades, 4/8 passes, 2 floors; failed unseen guard.")
    L.append("")
    for key, label, coins in VERSIONS:
        v = versions[key]
        mf = v["main"]["full_tape"]; uf = v["unseen"]["full_tape"]
        L.append(f"- **{label}** main full tape: {mf['trades']} trades, coins {mf['trade_coins']}, worst balance {fmt_money(mf['worst_balance'])}; unseen full tape: {uf['trades']} trades, coins {uf['trade_coins']}, worst balance {fmt_money(uf['worst_balance'])}; ZEC blocked attempts main/unseen: {v['main']['zec_blocked_full']}/{v['unseen']['zec_blocked_full']}.")
    L.append("")
    L.append("## 3. Keeper")
    L.append("")
    L.append(f"**Keep: {keeper['label']}.**")
    L.append("")
    kmf = keeper["main"]["full_tape"]; kms = keeper["main"]["starts"]
    kuf = keeper["unseen"]["full_tape"]; kus = keeper["unseen"]["starts"]
    L.append(f"- It needs {kms['passes']}/45 main starts, median {fmt_days(kms['median_days'])} days, {kms['floor_touches']} floor touches, {fmt_money(kmf['net_usd'])} net on {kmf['trades']} main trades; worst balance {fmt_money(kmf['worst_balance'])}. Unseen: {fmt_money(kuf['net_usd'])} on {kuf['trades']} trades, worst balance {fmt_money(kuf['worst_balance'])}, {kus['passes']}/{kus['starts']} starts passed, {kus['floor_touches']} floor touches.")
    L.append("- **Plain rules (one line per coin):**")
    for c in keeper["coins"]:
        L.append(f"  - {c}: {CB.plain_rule(c)}")
    L.append("")
    L.append("## 4. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_ownrules_guard_rambo.json`, `sequence_ownrules_guard_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: control/Variant 1 numbers OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"keeper: {keeper_key} / {keeper['label']}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
