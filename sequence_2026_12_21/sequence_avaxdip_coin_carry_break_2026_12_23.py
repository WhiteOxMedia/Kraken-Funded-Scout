"""AVAX dip rule on each of the 9 watch-list coins alone, then carries-only mix.

Batch: Rambo.  Paper only.  sent:false.  No live rule, book, console field,
live job, live data or cache changed.

Question: which coins carry the AVAX dip rule, and which coins break it?

Same path as the prior multi-coin watch-list test (`ad1da35` / 2026-12-22):
  * 1m tape `race_bars_back.npz`, main days 0..223 (224 days), unseen days
    224..262 (39 days) loaded alone.
  * Real Scout watch-row path: a turn-up close adds a watch row at the signal
    close; price the row with the coin's own round-trip spread from
    `spread_table.json`; wait up to the 90-minute hold cap for row net >=
    $0.10 (the 1k push figure); enter at the push price/time; exits scan the
    next 90 1m bars (goal +5%, stop -2%, stop first on tie, timeout at close).
  * Per-coin row score is that row's own `pullback_pct` (turn-up % from that
    coin's own dip low).  No score is copied from another coin.
  * Contest path: $1,000 start, target +$120 (+12%), floor -$30 (-3%); pass =
    target before any floor touch.  Main judge: 45 fresh starts every 5th day
    (days 0..220).  Unseen judge: 8 starts (days 0..35 every 5).  A fresh
    start only takes rows added at or after the start minute.
  * One position, full $1,000 slot, no swap for every run here.

Groups (cut fixed before reading results):
  * Carries the rule: at least 5 of 45 main starts pass, AND main net > $0,
    AND unseen net > $0.
  * Does nothing: fewer than 5 main passes, AND main net > $0, AND unseen
    net > $0.
  * Breaks it: main net <= $0 OR unseen net <= $0.

Then one mixed no-swap test uses only the Carries coins and is compared with
the AVAX-only run on the same watch-row path.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_coin_carry_break_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_COIN_CARRY_BREAK_RAMBO_REPORT.md"

POOL = ["ADAUSD", "AVAXUSD", "ETHUSD", "HYPEUSD", "SOLUSD", "SUIUSD",
        "TAOUSD", "XRPUSD", "ZECUSD"]
CUT = {
    "carries": "at least 5 of 45 main starts pass, main net > $0, and unseen net > $0",
    "does_nothing": "fewer than 5 main passes, main net > $0, and unseen net > $0",
    "breaks": "main net <= $0 or unseen net <= $0",
}


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def run_pool(pool, z, spreads, arrays_m_all, arrays_u_all):
    arrays_m = {c: arrays_m_all[c] for c in pool}
    arrays_u = {c: arrays_u_all[c] for c in pool}
    cands_m = []
    cands_u = []
    coin_stats = {}
    for c in pool:
        rm = M.build_rows(arrays_m[c], c, M.DT_MAIN, spreads[c]["cost_rt"])
        ru = M.build_rows(arrays_u[c], c, M.DT_UNSEEN, spreads[c]["cost_rt"])
        cm = [M.candidate_from_row(r) for r in rm if M.candidate_from_row(r)]
        cu = [M.candidate_from_row(r) for r in ru if M.candidate_from_row(r)]
        cands_m.extend(cm)
        cands_u.extend(cu)
        coin_stats[c] = {
            "main_raw_rows": len(rm),
            "main_pushed": len(cm),
            "main_no_push": len(rm) - len(cm),
            "unseen_raw_rows": len(ru),
            "unseen_pushed": len(cu),
            "unseen_no_push": len(ru) - len(cu),
        }
    seq_m, meta_m = M.run_sequence(cands_m, arrays_m, 0, None)
    seq_u, meta_u = M.run_sequence(cands_u, arrays_u, 0, None)
    full_m = M.full_tape_stats(seq_m, M.DT_MAIN)
    full_u = M.full_tape_stats(seq_u, M.DT_UNSEEN)
    judge_m = M.judge_starts(cands_m, arrays_m, M.DT_MAIN,
                             list(range(0, M.N_MAIN, M.START_STEP)), None,
                             "main 45-start")
    judge_u = M.judge_starts(cands_u, arrays_u, M.DT_UNSEEN,
                             list(range(0, M.N_UNSEEN, M.START_STEP)), None,
                             "unseen 8-start")
    # No-swap hard checks for this test.
    assert meta_m["swaps"] == 0 and meta_u["swaps"] == 0
    assert judge_m["total_swaps"] == 0 and judge_u["total_swaps"] == 0
    assert all(t["coin"] in pool for t in full_m["trades_list"])
    assert all(t["coin"] in pool for t in full_u["trades_list"])
    return {
        "pool": pool,
        "coin_stats": coin_stats,
        "main": {
            "full_tape": full_m,
            "start_judge": judge_m,
            "challenges_full_tape": int(meta_m["challenges"]),
            "skipped_full_tape": int(meta_m["skipped"]),
            "same_coin_skipped_full_tape": int(meta_m["same_coin_skipped"]),
        },
        "unseen": {
            "full_tape": full_u,
            "start_judge": judge_u,
            "challenges_full_tape": int(meta_u["challenges"]),
            "skipped_full_tape": int(meta_u["skipped"]),
            "same_coin_skipped_full_tape": int(meta_u["same_coin_skipped"]),
        },
    }


def build_report(doc):
    L = []
    L.append("# AVAX dip rule — coin carries vs coin breaks, then carries-only mix (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job or live data changed.")
    L.append("- Rule and path: same as `ad1da35` multi-coin test. 1m tape shared; turn-up close adds watch row at watch close; wait up to 90 minutes for real per-coin row net >= $0.10; enter at push price/time; exits scan next 90 1m bars (goal +5%, stop -2%, stop first on tie, timeout at close). Each coin uses its own spread cost from `spread_table.json` and its own `pullback_pct` row score. No swap.")
    L.append("- Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970), floor checked on worst open mark and realised close, pass = target before any floor touch. Main: 45 fresh starts every 5th day; unseen 39-day slice: 8 starts the slice allows. Full $1,000 slot, one position.")
    L.append("")
    L.append("## 1. Group cut (fixed before results)")
    L.append("")
    L.append(f"- **Carries the rule:** {doc['cut']['carries']}.")
    L.append(f"- **Does nothing:** {doc['cut']['does_nothing']}.")
    L.append(f"- **Breaks it:** {doc['cut']['breaks']}.")
    L.append("")
    L.append("## 2. One coin at a time — all 9 coins")
    L.append("")
    L.append("| Coin | Group | Main passes | Median days | Floor touches | Main net $ | Main trades | Unseen net $ | Unseen final $ | Unseen worst $ | Unseen trades | Unseen 8-start passes/floor |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in doc["per_coin"]:
        L.append(f"| {r['coin']} | {r['group']} | {r['main_passes']}/45 | {fmt_days(r['median_days'])} | "
                 f"{r['floor_touches']} | {fmt_money(r['main_net_usd'])} | {r['main_trades']} | "
                 f"{fmt_money(r['unseen_net_usd'])} | {fmt_money(r['unseen_final_usd'])} | "
                 f"{fmt_money(r['unseen_worst_usd'])} | {r['unseen_trades']} | "
                 f"{r['unseen_passes']}/8 / {r['unseen_floor_touches']} |")
    L.append("")
    L.append("## 3. Groups")
    L.append("")
    for key, label in (("carries", "Carries the rule"), ("does_nothing", "Does nothing"), ("breaks", "Breaks it")):
        L.append(f"- **{label}:** {', '.join(doc['groups'][key]) if doc['groups'][key] else 'none'}.")
    L.append("")
    L.append("- Note: HYPEUSD has positive main and unseen net but 0/45 main passes and 34 main floor touches, so under the cut it is 'does nothing' on the contest path (it is not safe). TAOUSD passes 8/45 but has 26 main floor touches; it meets the fixed Carries cut because passes >=5 and both nets are positive.")
    L.append("")
    L.append("## 4. Carries-only mixed test (no swap) vs AVAX-only")
    L.append("")
    L.append("| Run | Coins | Main passes | Median days | Floor touches | Main net $ | Main trades | Unseen net $ | Unseen final $ | Unseen worst $ | Unseen trades | Unseen 8-start passes/floor |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in doc["comparison"]:
        L.append(f"| {r['label']} | {', '.join(r['coins'])} | {r['main_passes']}/45 | {fmt_days(r['median_days'])} | "
                 f"{r['floor_touches']} | {fmt_money(r['main_net_usd'])} | {r['main_trades']} | "
                 f"{fmt_money(r['unseen_net_usd'])} | {fmt_money(r['unseen_final_usd'])} | "
                 f"{fmt_money(r['unseen_worst_usd'])} | {r['unseen_trades']} | "
                 f"{r['unseen_passes']}/8 / {r['unseen_floor_touches']} |")
    L.append("")
    L.append("- AVAX-only here is the same watch-row path run on AVAX alone, so the mix comparison isolates the coin mix (same path, same cost rule). The earlier next-open AVAX-only run (75c3155) made +$309.57 on 33 trades and +$56.53 unseen; this watch-row AVAX run makes +$328.91 and +$100.04.")
    L.append("")
    L.append("## 5. Verdict")
    L.append("")
    L.append(doc["verdict"])
    L.append("")
    L.append("## 6. Controls and limits")
    L.append("")
    for x in doc["controls"]:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_coin_carry_break_rambo.json`, `sequence_avaxdip_coin_carry_break_2026_12_23.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    arrays_m_all = {c: M.load_coin_slice(z, c, 0, M.N_MAIN) for c in POOL}
    arrays_u_all = {c: M.load_coin_slice(z, c, M.UNSEEN_START, M.N_UNSEEN) for c in POOL}

    per_coin = []
    for c in POOL:
        r = run_pool([c], z, spreads, arrays_m_all, arrays_u_all)
        jm = r["main"]["start_judge"]; fm = r["main"]["full_tape"]
        ju = r["unseen"]["start_judge"]; fu = r["unseen"]["full_tape"]
        ps = r["coin_stats"][c]
        # Cross-check raw rows against S.gen_signals entry bars for this coin.
        sig_m = M.raw_signal_entry_bars(arrays_m_all[c])
        sig_u = M.raw_signal_entry_bars(arrays_u_all[c])
        assert ps["main_raw_rows"] == len(sig_m), (c, ps["main_raw_rows"], len(sig_m))
        assert ps["unseen_raw_rows"] == len(sig_u), (c, ps["unseen_raw_rows"], len(sig_u))
        if jm["pass_n"] >= 5 and fm["net_usd"] > 0 and fu["net_usd"] > 0:
            group = "carries"
        elif jm["pass_n"] < 5 and fm["net_usd"] > 0 and fu["net_usd"] > 0:
            group = "does_nothing"
        else:
            group = "breaks"
        rec = {
            "coin": c,
            "group": group,
            "main_passes": jm["pass_n"],
            "main_starts": jm["starts"],
            "median_days": jm["median_days"],
            "best_days": jm["best_days"],
            "worst_days": jm["worst_days"],
            "floor_touches": jm["floor_touches"],
            "main_net_usd": fm["net_usd"],
            "main_final_usd": fm["final_balance"],
            "main_worst_usd": fm["worst_balance"],
            "main_trades": fm["trades"],
            "main_wins": fm["wins"],
            "main_losses": fm["losses"],
            "unseen_net_usd": fu["net_usd"],
            "unseen_final_usd": fu["final_balance"],
            "unseen_worst_usd": fu["worst_balance"],
            "unseen_trades": fu["trades"],
            "unseen_passes": ju["pass_n"],
            "unseen_starts": ju["starts"],
            "unseen_floor_touches": ju["floor_touches"],
            "main_raw_rows": ps["main_raw_rows"],
            "main_pushed": ps["main_pushed"],
            "main_no_push": ps["main_no_push"],
            "unseen_raw_rows": ps["unseen_raw_rows"],
            "unseen_pushed": ps["unseen_pushed"],
            "unseen_no_push": ps["unseen_no_push"],
        }
        per_coin.append(rec)
        print(f"{c:8s} {group:12s} main pass={jm['pass_n']:2d}/45 med={jm['median_days']} "
              f"floor={jm['floor_touches']:2d} net=${fm['net_usd']:8.2f} trades={fm['trades']:3d} | "
              f"unseen net=${fu['net_usd']:8.2f} final=${fu['final_balance']:8.2f} "
              f"worst=${fu['worst_balance']:8.2f} trades={fu['trades']:3d} "
              f"pass8={ju['pass_n']}/8 floor8={ju['floor_touches']}", flush=True)

    groups = {
        "carries": [r["coin"] for r in per_coin if r["group"] == "carries"],
        "does_nothing": [r["coin"] for r in per_coin if r["group"] == "does_nothing"],
        "breaks": [r["coin"] for r in per_coin if r["group"] == "breaks"],
    }
    print("groups", groups, flush=True)

    # Mixed test: only carries coins, same no-swap path.
    mixed_pool = groups["carries"]
    mixed = run_pool(mixed_pool, z, spreads, arrays_m_all, arrays_u_all)
    mj = mixed["main"]["start_judge"]; mf = mixed["main"]["full_tape"]
    mu = mixed["unseen"]["start_judge"]; mfu = mixed["unseen"]["full_tape"]
    avax = next(r for r in per_coin if r["coin"] == "AVAXUSD")
    print(f"mixed {','.join(mixed_pool)} main pass={mj['pass_n']}/45 med={mj['median_days']} "
          f"floor={mj['floor_touches']} net=${mf['net_usd']:.2f} trades={mf['trades']} | "
          f"unseen net=${mfu['net_usd']:.2f} final=${mfu['final_balance']:.2f} "
          f"worst=${mfu['worst_balance']:.2f} trades={mfu['trades']} "
          f"pass8={mu['pass_n']}/8 floor8={mu['floor_touches']}", flush=True)

    comparison = [
        {
            "label": "AVAX only (same watch-row path)",
            "coins": ["AVAXUSD"],
            "main_passes": avax["main_passes"],
            "median_days": avax["median_days"],
            "floor_touches": avax["floor_touches"],
            "main_net_usd": avax["main_net_usd"],
            "main_trades": avax["main_trades"],
            "unseen_net_usd": avax["unseen_net_usd"],
            "unseen_final_usd": avax["unseen_final_usd"],
            "unseen_worst_usd": avax["unseen_worst_usd"],
            "unseen_trades": avax["unseen_trades"],
            "unseen_passes": avax["unseen_passes"],
            "unseen_floor_touches": avax["unseen_floor_touches"],
        },
        {
            "label": "Carries-only mixed (no swap)",
            "coins": mixed_pool,
            "main_passes": mj["pass_n"],
            "median_days": mj["median_days"],
            "floor_touches": mj["floor_touches"],
            "main_net_usd": mf["net_usd"],
            "main_trades": mf["trades"],
            "unseen_net_usd": mfu["net_usd"],
            "unseen_final_usd": mfu["final_balance"],
            "unseen_worst_usd": mfu["worst_balance"],
            "unseen_trades": mfu["trades"],
            "unseen_passes": mu["pass_n"],
            "unseen_floor_touches": mu["floor_touches"],
        },
    ]
    # Verdict: compare mixed with AVAX alone on passes, net, floors, unseen net.
    d_pass = mj["pass_n"] - avax["main_passes"]
    d_net = round(mf["net_usd"] - avax["main_net_usd"], 2)
    d_unseen = round(mfu["net_usd"] - avax["unseen_net_usd"], 2)
    if mj["pass_n"] > avax["main_passes"] and mf["net_usd"] > avax["main_net_usd"] and mfu["net_usd"] > avax["unseen_net_usd"]:
        mixed_verdict = "better than AVAX alone"
    elif mj["pass_n"] < avax["main_passes"] or mf["net_usd"] < avax["main_net_usd"]:
        mixed_verdict = "worse than AVAX alone"
    else:
        mixed_verdict = "still unproven"
    keep = ["AVAXUSD"] if mixed_verdict == "worse than AVAX alone" else (
        ["AVAXUSD"] + [c for c in mixed_pool if c != "AVAXUSD"])
    verdict = (
        f"**Mixed carries-only test is {mixed_verdict}.** "
        f"Mixed {', '.join(mixed_pool)}: {mj['pass_n']}/45 passes, median {fmt_days(mj['median_days'])} days, "
        f"{mj['floor_touches']} floor touches, main net {fmt_money(mf['net_usd'])} on {mf['trades']} trades, "
        f"unseen net {fmt_money(mfu['net_usd'])} on {mfu['trades']} trades (worst {fmt_money(mfu['worst_balance'])}). "
        f"AVAX alone on the same watch-row path: {avax['main_passes']}/45 passes, median {fmt_days(avax['median_days'])} days, "
        f"{avax['floor_touches']} floor touches, main net {fmt_money(avax['main_net_usd'])} on {avax['main_trades']} trades, "
        f"unseen net {fmt_money(avax['unseen_net_usd'])} on {avax['unseen_trades']} trades (worst {fmt_money(avax['unseen_worst_usd'])}). "
        f"Difference mixed minus AVAX: passes {d_pass:+d}, main net {fmt_money(d_net)}, unseen net {fmt_money(d_unseen)}, "
        f"floor touches {mj['floor_touches'] - avax['floor_touches']:+d}. "
        f"**Keep: {', '.join(keep)}.**"
    )

    controls = [
        "All runs are no-swap (0 swaps on full tapes and all start runs); every trade coin belongs to the run's pool.",
        "Per-coin watch rows match S.gen_signals raw signal counts for both slices on all 9 coins.",
        "Per-coin spread costs from `spread_table.json`: " + "; ".join(f"{c} {spreads[c]['spread_rt_pct']:.4f}%" for c in POOL) + ".",
        "Same real Scout watch-row path as ad1da35: watch close -> row net >= $0.10 -> entry at push price, with 90-minute hold cap and 1m bars.",
        "AVAX-only comparator is the same watch-row path so the comparison isolates the coin mix. The earlier next-open AVAX run (75c3155) is context only.",
        "Unseen slice is 39 days and allows 8 starts; it is a short check. 1m bars cannot show the order inside a minute; stop-first ties are conservative.",
    ]

    doc = {
        "format": "scout_sequence_avaxdip_coin_carry_break_result_v1",
        "kind": "sequence_avaxdip_coin_carry_break_watchpath_contest",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "live_jobs_touched": False,
        "source_test": "ad1da35",
        "pool": POOL,
        "cut": CUT,
        "per_coin": per_coin,
        "groups": groups,
        "mixed": mixed,
        "comparison": comparison,
        "verdict": verdict,
        "keep": keep,
        "controls": controls,
    }
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    report = build_report(out)
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: per-coin swap-free OK; mixed swap-free OK; raw signal counts match S.gen_signals OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(verdict)
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
