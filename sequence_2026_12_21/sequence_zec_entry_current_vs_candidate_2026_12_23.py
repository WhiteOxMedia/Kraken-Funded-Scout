"""ZEC alone: current entry vs Rocky candidate on the whole year, corrected money basis.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or $10,000 tier was touched.

Corrected funded basis from Anthony:
  Challenge unchanged: fresh $1,000, +12% target $1,120, -3% floor $970,
  $20 fee per challenge start. Funded starts fresh at $1,000. Principal
  $1,000, funded loss line $970. Payout trigger +24% of principal = $1,240.
  Paycheck A keeper: take $120 fixed (12% of principal) at balance >= $1,240,
  leave the rest as cushion, repeat while the account lives.

ZECUSD alone, whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC,
356.0625 days (old tape joined to fresh from 2026-09-21 00:00 UTC).

Entry 1 (current): +2.5% close move over 24m; watch row at signal close;
  $0.10 push; wait cap 180m; goal +1.50%; stop -1.00%; hold 180m.
Entry 2 (Rocky candidate 12e39e5): +3.5% close move over 48m; watch row at
  signal close; $0.10 push; wait cap 120m; goal +1.50%; stop -1.00%;
  hold 120m. Same ZEC own spread, same $1,000 slot, one position, no swap.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_coin_own_rule_sweep_2026_12_23 as N
import sequence_one_life_funded_2026_12_23 as OL
import sequence_zec_corrected_principal_paycheck_2026_12_23 as CP
import sequence_zec_winner_old_whole_2026_12_23 as ZW

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_zec_entry_current_vs_candidate_rambo.json"
OUT_MD = HERE / "SEQUENCE_ZEC_ENTRY_CURRENT_VS_CANDIDATE_RAMBO_REPORT.md"

COIN = "ZECUSD"
CURRENT = {
    "key": "current", "label": "Current entry: +2.5% over 24m, hold 180m",
    "window": 24, "move_pct": 2.5, "push_usd": 0.10, "wait_cap_min": 180,
    "goal_pct": 1.5, "stop_pct": 1.0, "hold_min": 180,
}
CANDIDATE = {
    "key": "candidate", "label": "Rocky candidate: +3.5% over 48m, hold 120m",
    "window": 48, "move_pct": 3.5, "push_usd": 0.10, "wait_cap_min": 120,
    "goal_pct": 1.5, "stop_pct": 1.0, "hold_min": 120,
}


def build_fast_rows(arr, coin, window, move_frac, dt_start):
    C = arr["C"].tolist()
    O = arr["O"].tolist()
    V = arr["valid"].tolist()
    n = len(C)
    rows = []
    for i in range(window, n):
        if not V[i] or not V[i - window]:
            continue
        prev = C[i - window]
        cur = C[i]
        if prev <= 0 or cur < prev * (1.0 + move_frac) - 1e-12:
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
            "pullback_pct": float(mv),
        })
    return rows


def build_entry_cands(arr, coin, cost_rt, spec, dt_start):
    rows = build_fast_rows(arr, coin, spec["window"], spec["move_pct"] / 100.0, dt_start)
    entries = N.push_entries(rows, arr, cost_rt, spec["push_usd"],
                             spec["wait_cap_min"], dt_start)
    cands = []
    for e in entries:
        rec = N.exit_for(e, arr, spec["goal_pct"] / 100.0, spec["stop_pct"] / 100.0,
                         spec["hold_min"], cost_rt, dt_start)
        if rec is not None:
            rec["rule"] = spec["key"]
            rec["rule_label"] = spec["label"]
            cands.append(rec)
    cands.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return rows, entries, cands


def table_header():
    return [
        "| Entry | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Total funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |",
        "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]


def table_row(label, r):
    days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
    return (f"| {label} | {r['challenges_paid']} | {r['challenges_passed']} | "
            f"{r['funded_accounts_opened']} | {days_each} | {CP.fmt_days(r['funded_days_mean'])} | "
            f"{CP.fmt_days(r['funded_days_longest'])} | {CP.fmt_days(r['funded_days_total'])} | "
            f"{r['paychecks_taken']} | {CP.fmt_money(r['dollars_withdrawn'])} | "
            f"{CP.fmt_money(r['dollars_kept_80pct'])} | {CP.fmt_money(r['fees_paid_usd'])} | "
            f"{CP.fmt_money(r['net_after_fees_usd'])} | {r['paychecks_per_month']:.3f} |")


def q_table(rows, title):
    L = [f"**{title}**", "",
         "| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for q in rows:
        L.append(f"| {q['quarter']} | {q['challenges_paid_started']} | {q['challenges_passed_started']} | "
                 f"{q['paychecks']} | {q['paychecks_per_month']:.3f} | "
                 f"{CP.fmt_money(q['dollars_withdrawn'])} | {CP.fmt_money(q['dollars_kept_80pct'])} | "
                 f"{CP.fmt_money(q['fees_paid_usd'])} | {CP.fmt_money(q['net_after_fees_usd'])} |")
    total_checks = sum(q["paychecks"] for q in rows)
    total_wd = round(sum(q["dollars_withdrawn"] for q in rows), 2)
    total_kept = round(sum(q["dollars_kept_80pct"] for q in rows), 2)
    total_fees = round(sum(q["fees_paid_usd"] for q in rows), 2)
    total_net = round(sum(q["net_after_fees_usd"] for q in rows), 2)
    L.append(f"| **Four-quarter total** | **{sum(q['challenges_paid_started'] for q in rows)}** | "
             f"**{sum(q['challenges_passed_started'] for q in rows)}** | **{total_checks}** | "
             f"**{total_checks * CP.DAYS_PER_MONTH / sum(q['days'] for q in rows):.3f}** | "
             f"**{CP.fmt_money(total_wd)}** | **{CP.fmt_money(total_kept)}** | "
             f"**{CP.fmt_money(total_fees)}** | **{CP.fmt_money(total_net)}** |")
    L.append("")
    return L


def main():
    t0 = time.time()
    zo = np.load(str(CP.OLD_PATH))
    fresh_path = next((p for p in OL.FRESH_CANDIDATES if p.exists()), None)
    if fresh_path is None:
        raise FileNotFoundError("fresh tape not found")
    zf = np.load(str(fresh_path))
    spreads = M.load_spread()
    whole = CP.load_whole(zo, zf)
    arr = whole[COIN]
    cost_rt = spreads[COIN]["cost_rt"]

    cur_rows, cur_entries, cur_cands = build_entry_cands(arr, COIN, cost_rt, CURRENT, CP.DT_OLD)
    can_rows, can_entries, can_cands = build_entry_cands(arr, COIN, cost_rt, CANDIDATE, CP.DT_OLD)
    print(f"rows current={len(cur_rows)} entries={len(cur_entries)} cands={len(cur_cands)}", flush=True)
    print(f"rows candidate={len(can_rows)} entries={len(can_entries)} cands={len(can_cands)}", flush=True)

    runs = {
        "current": CP.chain_corrected(cur_cands, CP.FULL_SLOT, CURRENT["label"], "A", CP.WHOLE_MINUTES, CP.DT_OLD),
        "candidate": CP.chain_corrected(can_cands, CP.FULL_SLOT, CANDIDATE["label"], "A", CP.WHOLE_MINUTES, CP.DT_OLD),
    }
    for k, r in runs.items():
        print(f"{k}: ch={r['challenges_paid']} pass={r['challenges_passed']} fund={r['funded_accounts_opened']} "
              f"fdays={r['funded_days_each']} checks={r['paychecks_taken']} wd=${r['dollars_withdrawn']:.2f} "
              f"kept=${r['dollars_kept_80pct']:.2f} fees=${r['fees_paid_usd']:.2f} net=${r['net_after_fees_usd']:.2f} "
              f"pace={r['paychecks_per_month']:.3f}", flush=True)
    quarters = {k: CP.quarter_breakdown(r, CP.DT_OLD) for k, r in runs.items()}
    for k in runs:
        print(k + " quarters: " + " | ".join(
            f"{q['quarter']} {q['paychecks']} / ${q['net_after_fees_usd']:.2f}" for q in quarters[k]), flush=True)

    cur = runs["current"]; can = runs["candidate"]
    cq1, kq1 = quarters["current"][0], quarters["candidate"][0]
    # Judge order: paychecks/month first, then Q1 (paychecks, then net), then net.
    def rank_key(r, q1):
        return (round(r["paychecks_per_month"], 6), q1["paychecks"], q1["net_after_fees_usd"],
                r["net_after_fees_usd"])
    candidate_wins = rank_key(can, kq1) > rank_key(cur, cq1)
    winner = CANDIDATE if candidate_wins else CURRENT
    loser = CURRENT if candidate_wins else CANDIDATE
    wr = can if candidate_wins else cur
    lr = cur if candidate_wins else can
    wq1 = kq1 if candidate_wins else cq1
    lq1 = cq1 if candidate_wins else kq1

    if candidate_wins:
        if can["paychecks_per_month"] > cur["paychecks_per_month"] + 1e-9:
            why = (f"it gives {can['paychecks_per_month']:.3f} paychecks/month vs "
                   f"{cur['paychecks_per_month']:.3f} for the current entry")
        elif (kq1["paychecks"], kq1["net_after_fees_usd"]) > (cq1["paychecks"], cq1["net_after_fees_usd"]):
            why = (f"paychecks/month ties at {can['paychecks_per_month']:.3f}, and it has better Q1 "
                   f"({kq1['paychecks']} checks, {CP.fmt_money(kq1['net_after_fees_usd'])} vs "
                   f"{cq1['paychecks']}, {CP.fmt_money(cq1['net_after_fees_usd'])})")
        else:
            why = (f"paychecks/month and Q1 tie, and net is higher "
                   f"({CP.fmt_money(can['net_after_fees_usd'])} vs {CP.fmt_money(cur['net_after_fees_usd'])})")
    else:
        why = (f"it gives {cur['paychecks_per_month']:.3f} paychecks/month vs "
               f"{can['paychecks_per_month']:.3f} for the candidate; Q1 is "
               f"{cq1['paychecks']} checks / {CP.fmt_money(cq1['net_after_fees_usd'])} current vs "
               f"{kq1['paychecks']} / {CP.fmt_money(kq1['net_after_fees_usd'])} candidate, and net is "
               f"{CP.fmt_money(cur['net_after_fees_usd'])} vs {CP.fmt_money(can['net_after_fees_usd'])}")

    live_plan = [
        "Get Anthony's OK for one ZEC-only change: entry move +2.5% over 24 minutes becomes +3.5% over 48 minutes, and hold 180 minutes becomes 120 minutes; keep the $0.10 push, goal +1.50%, stop -1.00%, $1,000 start and $970 floor.",
        "A person updates the live ZEC rule on the bot to those numbers, restarts the bot, and checks the first few paper signals match the tape rule.",
        "Run a paper shadow on Scout for one week and compare its entries with the bot's entries; if they match, turn on phone pushes for ZEC only. No live change was made by this report.",
    ]

    L = []
    L.append("# ZEC alone: current entry vs Rocky candidate on the whole year, corrected $1,000 basis (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.")
    L.append("- **Corrected money basis:** challenge unchanged ($20 fee, fresh $1,000, pass +12% to $1,120 before $970 floor). Funded starts fresh at **$1,000**; principal **$1,000**; loss line **$970**; payout trigger **$1,240**; paycheck **A = $120 fixed** at balance >= $1,240, rest stays as cushion, repeat while alive. Gross leaves balance; keeps 80%; 24h settlement tracked; pending at tape end counted as taken.")
    L.append("- **Entry 1 (current):** ZECUSD, +2.5% close move over 24 minutes; watch row at signal close; $0.10 push; wait cap 180 minutes; goal +1.50%; stop -1.00%; hold 180 minutes.")
    L.append("- **Entry 2 (Rocky candidate 12e39e5):** ZECUSD, +3.5% close move over 48 minutes; watch row at signal close; $0.10 push; wait cap 120 minutes; goal +1.50%; stop -1.00%; hold 120 minutes.")
    L.append("- Whole stretch: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**; old tape joined to fresh from 2026-09-21 00:00 (Sep20 overlap excluded). Same ZEC own spread, $1,000 slot, one position, no swap.")
    L.append("")
    L.append("## 1. Whole-stretch money report")
    L.append("")
    L.extend(table_header())
    L.append(table_row("Current: +2.5%/24m, hold 180m", cur))
    L.append(table_row("Candidate: +3.5%/48m, hold 120m", can))
    L.append("")
    L.append("## 2. Four-quarter totals")
    L.append("")
    L.append("- Quarter net = kept 80% from paychecks requested in that quarter minus $20 fees for challenges started in that quarter.")
    L.append("")
    L.extend(q_table(quarters["current"], "Current: +2.5%/24m, hold 180m"))
    L.extend(q_table(quarters["candidate"], "Candidate: +3.5%/48m, hold 120m"))
    L.append("## 3. Judge: paychecks per month, then Q1, then net")
    L.append("")
    L.append(f"- **Paychecks per month:** current {cur['paychecks_per_month']:.3f} ({cur['paychecks_taken']} paychecks) vs candidate {can['paychecks_per_month']:.3f} ({can['paychecks_taken']} paychecks).")
    L.append(f"- **Q1:** current {cq1['paychecks']} paycheck(s), net {CP.fmt_money(cq1['net_after_fees_usd'])}; candidate {kq1['paychecks']} paycheck(s), net {CP.fmt_money(kq1['net_after_fees_usd'])}; both Q1 have {cq1['challenges_paid_started']} vs {kq1['challenges_paid_started']} challenges started.")
    L.append(f"- **Net whole stretch:** current {CP.fmt_money(cur['net_after_fees_usd'])} (kept {CP.fmt_money(cur['dollars_kept_80pct'])}, fees {CP.fmt_money(cur['fees_paid_usd'])}) vs candidate {CP.fmt_money(can['net_after_fees_usd'])} (kept {CP.fmt_money(can['dollars_kept_80pct'])}, fees {CP.fmt_money(can['fees_paid_usd'])}).")
    L.append(f"- **Winner: {'Rocky candidate (+3.5%/48m, hold 120m)' if candidate_wins else 'current entry (+2.5%/24m, hold 180m)'}.** Why: {why}.")
    L.append("")
    L.append("## 4. Plain choice, two lines")
    L.append("")
    L.append(f"- I would run the **{winner['label']}** on ZEC alone.")
    L.append(f"- Reason: {why}.")
    L.append("")
    L.append("## 5. If the candidate wins: paper to live on Anthony's phone")
    L.append("")
    if candidate_wins:
        for x in live_plan:
            L.append("- " + x)
    else:
        L.append("- The candidate does not win on this tape, so no live change is proposed. Keep the current ZEC entry; no paper-to-live step is needed.")
    L.append("")
    L.append("## 6. Result and Anthony")
    L.append("")
    L.append(f"- **Result:** on the corrected $1,000 basis with paycheck A, {'Rocky candidate' if candidate_wins else 'current entry'} wins ZEC alone: current {CP.fmt_money(cur['net_after_fees_usd'])} net and {cur['paychecks_per_month']:.3f}/month, candidate {CP.fmt_money(can['net_after_fees_usd'])} net and {can['paychecks_per_month']:.3f}/month; Q1 is {cq1['paychecks']} vs {kq1['paychecks']} paychecks. This is paper only; no live rule changed.")
    L.append("- **Need from Anthony:** " + ("approval to change the live ZEC entry to +3.5% over 48 minutes and hold 120 minutes, then a phone-push check after a one-week shadow test." if candidate_wins else "no live change is requested; only note which entry to keep if he wants it recorded."))
    L.append("")
    L.append("## 7. Funded account details")
    L.append("")
    for k, title in (("current", "Current entry"), ("candidate", "Candidate entry")):
        r = runs[k]
        L.append(f"**{title}**")
        if not r["funded_accounts"]:
            L.append("- No funded accounts opened.")
        for a in r["funded_accounts"]:
            L.append(f"- #{a['account_id']} {a['start_date']}..{a['end_date']} {a['days']:.2f}d {a['outcome']} trades={a['trades']} paychecks={a['paychecks']} withdrawn={CP.fmt_money(a['withdrawn_usd'])} kept={CP.fmt_money(a['kept_usd'])} final={CP.fmt_money(a['final_balance'])}")
        L.append("")
    L.append("## 8. Controls and limits")
    L.append("")
    controls = [
        "Paper only; no live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.",
        "Corrected funded basis: funded starts at $1,000, principal $1,000, loss line $970, payout trigger $1,240, paycheck A = $120 fixed; challenge unchanged ($20 fee, fresh $1,000, +12% to $1,120, floor $970, worst open mark and realised close).",
        "Current entry: +2.5% close move over 24m, watch row at signal close, $0.10 push, wait 180m, goal +1.5%, stop -1.0%, hold 180m. Candidate: +3.5% over 48m, watch row at signal close, $0.10 push, wait 120m, goal +1.5%, stop -1.0%, hold 120m. Same engine, own ZEC spread, full $1,000 slot, one position, no swap.",
        "Whole stretch 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.",
        "Quarter net uses cash-flow dates: kept 80% from withdrawals requested in the quarter minus $20 fees for challenges started in that quarter. Pending 24h at tape end counted as taken.",
        "Judge order stated before the result: paychecks per month first, then Q1 paychecks and Q1 net, then whole-stretch net.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_zec_entry_current_vs_candidate_rambo.json`, `sequence_zec_entry_current_vs_candidate_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_zec_entry_current_vs_candidate_result_v1",
        "kind": "sequence_zec_entry_current_vs_candidate",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "whole_tape_days": CP.WHOLE_MINUTES / 1440.0,
        "coin": COIN,
        "money_basis": {
            "funded_start_usd": 1000.0, "funded_principal_usd": 1000.0,
            "funded_loss_line_usd": 970.0, "payout_trigger_usd": 1240.0,
            "paycheck_A_fixed_usd": 120.0, "challenge_unchanged": True,
        },
        "entries": {"current": CURRENT, "candidate": CANDIDATE},
        "candidate_counts": {
            "current": {"raw_rows": len(cur_rows), "pushed_entries": len(cur_entries), "cands": len(cur_cands)},
            "candidate": {"raw_rows": len(can_rows), "pushed_entries": len(can_entries), "cands": len(can_cands)},
        },
        "runs": runs,
        "quarters": quarters,
        "judge_order": "paychecks_per_month, then Q1 paychecks, then Q1 net, then whole-stretch net",
        "candidate_wins": candidate_wins,
        "winner": winner["key"],
        "why": why,
        "live_plan_if_candidate_wins": live_plan if candidate_wins else [],
        "result": {
            "current": {k: cur[k] for k in ("challenges_paid", "challenges_passed", "funded_accounts_opened", "funded_days_total", "funded_days_longest", "paychecks_taken", "dollars_withdrawn", "dollars_kept_80pct", "fees_paid_usd", "net_after_fees_usd", "paychecks_per_month")},
            "candidate": {k: can[k] for k in ("challenges_paid", "challenges_passed", "funded_accounts_opened", "funded_days_total", "funded_days_longest", "paychecks_taken", "dollars_withdrawn", "dollars_kept_80pct", "fees_paid_usd", "net_after_fees_usd", "paychecks_per_month")},
            "Q1": {"current_paychecks": cq1["paychecks"], "current_net": cq1["net_after_fees_usd"], "candidate_paychecks": kq1["paychecks"], "candidate_net": kq1["net_after_fees_usd"]},
        },
        "need_from_anthony": ("Approve live ZEC entry change to +3.5% over 48 minutes and hold 120 minutes, then phone-push check after a one-week shadow test." if candidate_wins else "No live change requested."),
        "controls": controls,
    }
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print(f"winner={winner['key']} why={why}")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
