"""Combined book of per-coin own rules vs AVAX alone (Rambo).

Batch: Rambo. Paper only. sent:false. No live rule, book, console field,
live job, live data, cache, push or phone push changed.

Versions (same real watch-row contest path, one position at a time, full
$1,000 slot, no swap):
  1. Combined: AVAXUSD + ADAUSD + ZECUSD, each with its own best rule.
  2. Control: AVAXUSD alone with its own rule (numbers from the prior
     watch-row run, verified here).
  3. New only: ADAUSD + ZECUSD, without AVAXUSD.

Own rules:
  * AVAXUSD: pullback 0.625%, push $0.10, goal +5%, stop -2%, hold 90m
    (the AVAX watch-row rule from c4e10e4; AVAX was not in the 5-coin
    per-coin sweep because it is the existing baseline).
  * ADAUSD: pullback 0.625%, push $1.00, goal +3%, stop -1.5%, hold 90m
    (best qualifying setting from the 3055ca5 sweep).
  * ZECUSD: pullback 0.250%, push $1.00, goal +8%, stop -2%, hold 90m
    (best qualifying setting from the 3055ca5 sweep).

Tie rule when two coins signal at the exact same entry/push time:
  * AVAXUSD first, then ADAUSD, then ZECUSD.
  * Reason: AVAX is the proven control with 31/45 main passes; ADA
    (14/45) has more main passes than ZEC (13/45), and all three use
    their own spread and own row. If push times differ, the earliest
    push time takes the free slot; a trade that arrives while a
    position is open is skipped (one position at a time, no swap).

Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970),
floor checked on worst open mark and realised close; pass = target
before any floor touch. Main 45 starts every 5th day; unseen 39-day
slice full tape and 8 starts the slice allows. A version counts only
if it holds up on unseen too: unseen net > $0 and unseen full-tape
worst balance does not touch $970.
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

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_ownrules_combined_rambo.json"
OUT_MD = HERE / "SEQUENCE_OWNRULES_COMBINED_RAMBO_REPORT.md"

START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
START_STEP = 5
N_MAIN = 224
N_UNSEEN = 39
UNSEEN_START = 224
DT_MAIN = M.DT_MAIN
DT_UNSEEN = M.DT_UNSEEN
ORDER_USD = 1000.0

RULES = {
    "AVAXUSD": {"pullback": 0.00625, "push_usd": 0.10,
                "goal": 0.05, "stop": 0.02, "hold": 90},
    "ADAUSD": {"pullback": 0.00625, "push_usd": 1.00,
               "goal": 0.03, "stop": 0.015, "hold": 90},
    "ZECUSD": {"pullback": 0.0025, "push_usd": 1.00,
               "goal": 0.08, "stop": 0.02, "hold": 90},
}
PRIORITY = {"AVAXUSD": 0, "ADAUSD": 1, "ZECUSD": 2}
VERSIONS = [
    ("combined", "Combined AVAX + ADA + ZEC (each own rule)",
     ["AVAXUSD", "ADAUSD", "ZECUSD"]),
    ("avax_control", "Control: AVAX alone (own rule)",
     ["AVAXUSD"]),
    ("new_only", "ADA + ZEC only (no AVAX)", ["ADAUSD", "ZECUSD"]),
]


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def plain_rule(coin):
    r = RULES[coin]
    return (
        f"Buy {coin} after a 15-minute drop of 2.5% when the 1m close turns up "
        f"{r['pullback']*100:.3f}% from the low, then the watch row reaches a "
        f"${r['push_usd']:.2f} profit; goal +{r['goal']*100:g}%, "
        f"stop -{r['stop']*100:g}%, hold {r['hold']} minutes."
    )


def build_coin_cands(coin, rule, am, au, spreads):
    cost_rt = spreads[coin]["cost_rt"]
    rm = N.build_raw_rows(am, coin, DT_MAIN, rule["pullback"])
    ru = N.build_raw_rows(au, coin, DT_UNSEEN, rule["pullback"])
    em = N.push_entries(rm, am, cost_rt, rule["push_usd"], rule["hold"], DT_MAIN)
    eu = N.push_entries(ru, au, cost_rt, rule["push_usd"], rule["hold"], DT_UNSEEN)
    cm = []
    cu = []
    for e in em:
        rec = N.exit_for(e, am, rule["goal"], rule["stop"], rule["hold"],
                         cost_rt, DT_MAIN)
        if rec is not None:
            cm.append(rec)
    for e in eu:
        rec = N.exit_for(e, au, rule["goal"], rule["stop"], rule["hold"],
                         cost_rt, DT_UNSEEN)
        if rec is not None:
            cu.append(rec)
    return cm, cu


def order_cands(cands, start_min):
    usable = [c for c in cands if int(c["signal_bar"]) >= int(start_min)]
    usable.sort(key=lambda c: (c["push_ts_s"], PRIORITY[c["coin"]],
                              c["coin"], c["signal_no"]))
    return usable


def greedy_sequence(cands, start_min, collect_ties=False):
    """One position at a time, no swap; exact-time ties by PRIORITY."""
    usable = order_cands(cands, start_min)
    out = []
    last_exit = -1
    ties = []
    for i, c in enumerate(usable):
        if int(c["entry_bar"]) < last_exit:
            continue
        if collect_ties:
            for d in usable[i + 1:]:
                if abs(float(d["push_ts_s"]) - float(c["push_ts_s"])) > 1e-9:
                    break
                if d["coin"] != c["coin"]:
                    ties.append({
                        "push_ts_s": float(c["push_ts_s"]),
                        "entry_bar": int(c["entry_bar"]),
                        "winner": c["coin"],
                        "other": d["coin"],
                    })
        out.append(c)
        last_exit = int(c["exit_bar"])
    return out, ties


def walk_stats(seq, dt_start, target, floor):
    """Walk a sequence and return full trade stats, or empty stats."""
    if not seq:
        return {
            "trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
            "net_usd": 0.0, "final_balance": START_BAL,
            "worst_balance": START_BAL, "worst_drawdown_usd": 0.0,
            "outcomes": {}, "trade_coins": {}, "trades_list": [],
        }
    w = M._walk(seq, target, floor)
    used = seq[:len(w["trades"])]
    pnls = [r["pnl_usd"] for r in w["trades"]]
    outcomes = dict(collections.Counter(t["outcome"] for t in used))
    coins_used = dict(collections.Counter(t["coin"] for t in used))
    tl = []
    for i, (tr, rec) in enumerate(zip(used, w["trades"]), 1):
        tl.append({
            "trade_no": i,
            "coin": tr["coin"],
            "signal_no": tr["signal_no"],
            "entry_date": M._date(dt_start, tr["entry_day"]),
            "entry_day": tr["entry_day"],
            "entry_bar": tr["entry_bar"],
            "entry_px": round(tr["entry_px"], 6),
            "watch_price": round(tr["watch_price"], 6),
            "exit_date": M._date(dt_start, tr["exit_day"]),
            "exit_day": tr["exit_day"],
            "exit_bar": tr["exit_bar"],
            "exit_px": round(tr["exit_base_px"], 6),
            "outcome": tr["outcome"],
            "net_pct": round(tr["net_pct_base"], 4),
            "pnl_usd": round(rec["pnl_usd"], 4),
            "order_usd": round(rec["order_usd"], 4),
            "balance_before": round(rec["balance_before"], 4),
            "worst_mark_usd": round(rec["worst_mark_usd"], 4),
            "balance_after": round(rec["balance_after"], 4),
        })
    return {
        "trades": len(used),
        "wins": sum(1 for p in pnls if p > 0),
        "losses": sum(1 for p in pnls if p <= 0),
        "win_rate": round(sum(1 for p in pnls if p > 0) / len(pnls), 4) if pnls else 0.0,
        "net_usd": round(float(w["final_balance"]) - START_BAL, 2),
        "final_balance": round(float(w["final_balance"]), 4),
        "worst_balance": round(float(w["worst_balance"]), 4),
        "worst_drawdown_usd": round(float(w["worst_drawdown_usd"]), 4),
        "outcomes": outcomes,
        "trade_coins": coins_used,
        "trades_list": tl,
    }


def eval_starts(cands, dt_start, start_days):
    rows = []
    for s in start_days:
        sm = int(s) * 1440
        seq, _ = greedy_sequence(cands, sm)
        if not seq:
            rows.append({"start_day": int(s), "pass": False,
                         "result": "FAIL_no_trades", "days": None,
                         "worst_balance": START_BAL, "floor_touch": None,
                         "trades_executed": 0})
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
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    return {
        "starts": len(rows),
        "passes": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4) if rows else 0.0,
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n,
        "no_target": no_target,
        "no_trades": no_trades,
        "min_worst_balance": round(float(min(r["worst_balance"] for r in rows)), 4),
        "mean_worst_balance": round(float(np.mean([r["worst_balance"] for r in rows])), 4),
        "per_start": rows,
    }


def evaluate_version(key, label, coins, all_m, all_u, spreads):
    cm = []
    cu = []
    for c in coins:
        cm.extend(all_m[c])
        cu.extend(all_u[c])
    seq_m, _ = greedy_sequence(cm, 0)
    wf_m = walk_stats(seq_m, DT_MAIN, 1e18, -1e18)
    seq_m_ties, ties = greedy_sequence(cm, 0, collect_ties=True)
    jm = eval_starts(cm, DT_MAIN, list(range(0, N_MAIN, START_STEP)))
    wf_u = walk_stats(greedy_sequence(cu, 0)[0], DT_UNSEEN, 1e18, -1e18)
    ju = eval_starts(cu, DT_UNSEEN, list(range(0, N_UNSEEN, START_STEP)))
    holds_unseen = bool(wf_u["net_usd"] > 0
                        and ju["floor_touches"] == 0)
    return {
        "key": key,
        "label": label,
        "coins": coins,
        "rules": {c: RULES[c] for c in coins},
        "main": {
            "full_tape": wf_m,
            "starts": jm,
        },
        "unseen": {
            "full_tape": wf_u,
            "starts": ju,
        },
        "tie_rule": "earliest push time first; exact same push time: AVAXUSD, then ADAUSD, then ZECUSD",
        "tie_events_full_main": ties,
        "tie_events_full_main_count": len(ties),
        "holds_up_unseen": holds_unseen,
    }


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    am = {c: M.load_coin_slice(z, c, 0, N_MAIN) for c in RULES}
    au = {c: M.load_coin_slice(z, c, UNSEEN_START, N_UNSEEN) for c in RULES}
    all_m = {}
    all_u = {}
    for c, rule in RULES.items():
        cm, cu = build_coin_cands(c, rule, am[c], au[c], spreads)
        all_m[c] = cm
        all_u[c] = cu
        print(f"{c} cands main={len(cm)} unseen={len(cu)} "
              f"spread={spreads[c]['cost_rt']*100:.4f}%", flush=True)

    versions = {}
    for key, label, coins in VERSIONS:
        v = evaluate_version(key, label, coins, all_m, all_u, spreads)
        versions[key] = v
        mf = v["main"]["full_tape"]; ms = v["main"]["starts"]
        uf = v["unseen"]["full_tape"]; us = v["unseen"]["starts"]
        print(f"{key:12s} main pass {ms['passes']}/45 med {ms['median_days']} "
              f"floor {ms['floor_touches']} net {mf['net_usd']} trades {mf['trades']} "
              f"worst {mf['worst_balance']} | unseen net {uf['net_usd']} "
              f"trades {uf['trades']} worst {uf['worst_balance']} "
              f"pass8 {us['passes']}/{us['starts']} floor8 {us['floor_touches']} "
              f"holds {v['holds_up_unseen']}", flush=True)

    # Verify the prior sweep/baseline numbers used for controls.
    avax_m = versions["avax_control"]["main"]
    avax_u = versions["avax_control"]["unseen"]
    ada_m = walk_stats(greedy_sequence(all_m["ADAUSD"], 0)[0], DT_MAIN, 1e18, -1e18)
    ada_ms = eval_starts(all_m["ADAUSD"], DT_MAIN, list(range(0, N_MAIN, START_STEP)))
    ada_u = walk_stats(greedy_sequence(all_u["ADAUSD"], 0)[0], DT_UNSEEN, 1e18, -1e18)
    zec_m = walk_stats(greedy_sequence(all_m["ZECUSD"], 0)[0], DT_MAIN, 1e18, -1e18)
    zec_ms = eval_starts(all_m["ZECUSD"], DT_MAIN, list(range(0, N_MAIN, START_STEP)))
    zec_u = walk_stats(greedy_sequence(all_u["ZECUSD"], 0)[0], DT_UNSEEN, 1e18, -1e18)
    assert avax_m["starts"]["passes"] == 31 and avax_m["full_tape"]["trades"] == 33
    assert abs(avax_m["full_tape"]["net_usd"] - 328.91) < 0.01
    assert abs(avax_u["full_tape"]["net_usd"] - 100.04) < 0.01
    assert avax_u["full_tape"]["trades"] == 6
    assert ada_ms["passes"] == 14 and ada_m["trades"] == 27
    assert abs(ada_m["net_usd"] - 175.91) < 0.01
    assert abs(ada_u["net_usd"] - 70.25) < 0.01 and ada_u["trades"] == 10
    assert zec_ms["passes"] == 13 and zec_m["trades"] == 188
    assert abs(zec_m["net_usd"] - 393.57) < 0.01
    assert abs(zec_u["net_usd"] - 154.02) < 0.01 and zec_u["trades"] == 28

    comb = versions["combined"]
    ctrl = versions["avax_control"]
    newv = versions["new_only"]
    cmf = comb["main"]["full_tape"]; cms = comb["main"]["starts"]
    cuf = comb["unseen"]["full_tape"]; cus = comb["unseen"]["starts"]
    amf = ctrl["main"]["full_tape"]; ams = ctrl["main"]["starts"]
    auf = ctrl["unseen"]["full_tape"]; aus = ctrl["unseen"]["starts"]
    nmf = newv["main"]["full_tape"]; nms = newv["main"]["starts"]
    nuf = newv["unseen"]["full_tape"]; nus = newv["unseen"]["starts"]

    # Verdict: beat control on main passes (then net on tie), and hold unseen.
    if comb["holds_up_unseen"] and (
            cms["passes"] > ams["passes"] or
            (cms["passes"] == ams["passes"] and cmf["net_usd"] > amf["net_usd"])):
        verdict = "combined book beats AVAX alone"
        beats = True
    else:
        beats = False
        verdict = "combined book does not beat AVAX alone"
    # Identify drag if not beating: test leave-one-out on main passes.
    leave_one_out = {}
    if not beats:
        for drop in ("AVAXUSD", "ADAUSD", "ZECUSD"):
            rest = [c for c in ("AVAXUSD", "ADAUSD", "ZECUSD") if c != drop]
            sub = evaluate_version("loo_" + drop, "leave out " + drop, rest,
                                   all_m, all_u, spreads)
            leave_one_out[drop] = {
                "coins": rest,
                "main_passes": sub["main"]["starts"]["passes"],
                "main_net": sub["main"]["full_tape"]["net_usd"],
                "main_trades": sub["main"]["full_tape"]["trades"],
                "main_floor": sub["main"]["starts"]["floor_touches"],
                "unseen_net": sub["unseen"]["full_tape"]["net_usd"],
                "unseen_trades": sub["unseen"]["full_tape"]["trades"],
                "unseen_pass8": sub["unseen"]["starts"]["passes"],
                "unseen_floor8": sub["unseen"]["starts"]["floor_touches"],
                "holds_up_unseen": sub["holds_up_unseen"],
            }
        drag = max(leave_one_out, key=lambda c: leave_one_out[c]["main_passes"])
        next_change = ("Drop " + drag + " from the shared book; next test AVAXUSD + ADAUSD only, "
                       "or give " + drag + " its own separate book so it cannot crowd out the other rules.")
    else:
        drag = None
        next_change = None

    controls = [
        "All runs use the real watch-row path, own per-coin spread, own dip row and own pullback; one position at a time, full $1,000 slot, no swap.",
        "AVAX control matches c4e10e4 exactly: 31/45, +$328.91 on 33 main trades, +$100.04 on 6 unseen trades. ADA and ZEC best settings match 3055ca5 exactly.",
        "Tie rule: sort by push time; exact same push time -> AVAX, ADA, ZEC. A trade arriving while a position is open is skipped.",
        "Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts; unseen 39-day slice full tape and 8 starts.",
        "A version counts only if it holds up unseen: unseen net > $0 and zero unseen 8-start floor touches (contest path).",
        "Unseen slice is 39 days and allows 8 starts; it is a short check. 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. All unseen trade counts are shown in the table.",
    ]

    doc = {
        "format": "scout_sequence_ownrules_combined_result_v1",
        "kind": "sequence_ownrules_combined_watchpath_contest",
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
        "tie_rule_reason": "AVAX is the proven control (31/45 main passes); ADA has more main passes (14/45) than ZEC (13/45). Earliest push time first; exact tie uses this order.",
        "versions": versions,
        "verdict": verdict,
        "beats_avax_alone": bool(beats),
        "drag_coin": drag,
        "next_change": next_change,
        "leave_one_out": leave_one_out,
        "per_coin_check": {
            "AVAXUSD": {"main_passes": ams["passes"], "main_net": amf["net_usd"],
                        "main_trades": amf["trades"], "unseen_net": auf["net_usd"],
                        "unseen_trades": auf["trades"]},
            "ADAUSD": {"main_passes": ada_ms["passes"], "main_net": ada_m["net_usd"],
                       "main_trades": ada_m["trades"], "unseen_net": ada_u["net_usd"],
                       "unseen_trades": ada_u["trades"]},
            "ZECUSD": {"main_passes": zec_ms["passes"], "main_net": zec_m["net_usd"],
                       "main_trades": zec_m["trades"], "unseen_net": zec_u["net_usd"],
                       "unseen_trades": zec_u["trades"]},
        },
        "controls": controls,
    }

    # Report.
    L = []
    L.append("# Own-rule combined book — AVAX + ADA + ZEC vs AVAX alone (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.")
    L.append("- Each coin keeps its own rule, own spread from `spread_table.json`, own dip low and own pullback row. Real Scout watch-row path: watch close -> row net >= push figure within the rule hold cap -> enter at push price; exits scan the next hold minutes (goal, stop, stop first on tie, timeout at close). One position at a time, full $1,000 slot, no swap.")
    L.append("- Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts every 5th day; unseen 39-day slice full tape and 8 starts.")
    L.append("- A version counts only if it holds up unseen too: unseen net > $0 and zero unseen 8-start floor touches (contest path).")
    L.append("")
    L.append("## 1. Rules in the book")
    L.append("")
    L.append("| Coin | Pullback | Push | Goal | Stop | Hold | Spread RT | Source |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---|")
    for c in ("AVAXUSD", "ADAUSD", "ZECUSD"):
        r = RULES[c]
        src = ("existing AVAX watch-row rule (c4e10e4)" if c == "AVAXUSD"
               else "best qualifying setting, 3055ca5 sweep")
        L.append(f"| {c} | {r['pullback']*100:.3f}% | ${r['push_usd']:.2f} | "
                 f"+{r['goal']*100:g}% | -{r['stop']*100:g}% | {r['hold']}m | "
                 f"{spreads[c]['spread_rt_pct']:.4f}% | {src} |")
    L.append("")
    L.append("- **Tie rule:** earliest push time takes the free slot. If two coins push at the exact same time, **AVAXUSD first, then ADAUSD, then ZECUSD**. Reason: AVAX is the proven control (31/45 main passes), and ADA (14/45) has more main passes than ZEC (13/45).")
    L.append(f"- Exact same-time tie events on the main full tape (combined): {comb['tie_events_full_main_count']}.")
    if comb["tie_events_full_main"]:
        for t in comb["tie_events_full_main"][:10]:
            L.append(f"  - bar {t['entry_bar']}: {t['winner']} took it over {t['other']}.")
    L.append("- A trade that arrives while a position is open is skipped. No swap.")
    L.append("")
    L.append("## 2. Results — contest path")
    L.append("")
    L.append("| Version | Coins | Main passes | Median days | Main floor touches | Main net $ | Main trades | Main worst balance $ | Main start min worst $ | Unseen net $ | Unseen trades | Unseen worst balance $ | Unseen 8-start passes/floor | Holds unseen? |")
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
    L.append("### Full-tape detail by coin")
    L.append("")
    for key, label, coins in VERSIONS:
        v = versions[key]
        mf = v["main"]["full_tape"]; uf = v["unseen"]["full_tape"]
        L.append(f"- **{label}** main full tape: {mf['trades']} trades, coins {mf['trade_coins']}, outcomes {mf['outcomes']}, worst balance {fmt_money(mf['worst_balance'])}; unseen full tape: {uf['trades']} trades, coins {uf['trade_coins']}, worst balance {fmt_money(uf['worst_balance'])}.")
    L.append("")
    L.append("## 3. Verdict")
    L.append("")
    L.append(f"**{verdict}.**")
    L.append("")
    L.append(f"- Combined AVAX+ADA+ZEC: main {cms['passes']}/45 passes, median {fmt_days(cms['median_days'])} days, {cms['floor_touches']} floor touches, net {fmt_money(cmf['net_usd'])} on {cmf['trades']} trades, worst balance {fmt_money(cmf['worst_balance'])}. Unseen: net {fmt_money(cuf['net_usd'])} on {cuf['trades']} trades, worst balance {fmt_money(cuf['worst_balance'])}, 8-start passes/floors {cus['passes']}/{cus['starts']} / {cus['floor_touches']}.")
    L.append(f"- AVAX alone control: main {ams['passes']}/45, median {fmt_days(ams['median_days'])} days, {ams['floor_touches']} floor touches, net {fmt_money(amf['net_usd'])} on {amf['trades']} trades, worst balance {fmt_money(amf['worst_balance'])}. Unseen: net {fmt_money(auf['net_usd'])} on {auf['trades']} trades, worst balance {fmt_money(auf['worst_balance'])}, 8-start passes/floors {aus['passes']}/{aus['starts']} / {aus['floor_touches']}.")
    L.append(f"- ADA+ZEC only: main {nms['passes']}/45, median {fmt_days(nms['median_days'])} days, {nms['floor_touches']} floor touches, net {fmt_money(nmf['net_usd'])} on {nmf['trades']} trades, worst balance {fmt_money(nmf['worst_balance'])}. Unseen: net {fmt_money(nuf['net_usd'])} on {nuf['trades']} trades, worst balance {fmt_money(nuf['worst_balance'])}, 8-start passes/floors {nus['passes']}/{nus['starts']} / {nus['floor_touches']}.")
    if beats:
        L.append("- **Plain rules:**")
        for c in ("AVAXUSD", "ADAUSD", "ZECUSD"):
            L.append(f"  - {c}: {plain_rule(c)}")
    else:
        L.append(f"- **Drag coin: {drag}.** It takes most of the combined book trades and crowds out AVAX signals; combined main passes fall from {ams['passes']}/45 to {cms['passes']}/45 and floor touches rise from {ams['floor_touches']} to {cms['floor_touches']}.")
        L.append(f"- **Next change:** {next_change}")
        if leave_one_out:
            L.append("- Leave-one-out check (main passes / net / trades / floor; unseen net / trades / 8-start passes / 8-start floors):")
            for drop, r in leave_one_out.items():
                L.append(f"  - Drop {drop}: {', '.join(r['coins'])} -> main {r['main_passes']}/45, {fmt_money(r['main_net'])}, {r['main_trades']} trades, {r['main_floor']} floor; unseen {fmt_money(r['unseen_net'])}, {r['unseen_trades']} trades, 8-start {r['unseen_pass8']}/8 pass, {r['unseen_floor8']} floor; holds unseen {r['holds_up_unseen']}.")
        L.append("- Plain rule for each coin:")
        for c in ("AVAXUSD", "ADAUSD", "ZECUSD"):
            L.append(f"  - {c}: {plain_rule(c)}")
    L.append("")
    L.append("## 4. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_ownrules_combined_rambo.json`, `sequence_ownrules_combined_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: control/sweep numbers OK; tie rule recorded", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"verdict: {verdict}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
