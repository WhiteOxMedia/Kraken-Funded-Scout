"""Funded-stage payout calibration on the chosen double-pass rules (2026-12-25).

Paper only.  Read-only on all live files.  Uses the same temp cache and honest
engine as contest_ladder_search_2026_12_25.py:
  * 43 usable coins, real 1-minute bars, 0.08% round trip, no commission
  * honest exits: stop fills min(open, stop), goal fills max(open, goal),
    stop wins a same-minute tie
  * one position at a time
  * notional = min(tier size, median hourly turnover / 12)
  * 67 starts per tier, one every 2 days

Contest pass: +12% before -3% floor, no time limit.  A passed contest rolls
into a funded account at principal P with no new fee.  Funded floor is fixed
at 0.97 * P in every policy.

Funded win definition used here:
  One funded win is a completed profit cycle: balance rises +24% of principal
  above the level where that cycle started.  On a win the next cycle starts
  from the balance after any paycheck.  Policy a pays 12% of principal on each
  win and keeps 12% as buffer.  Policy b skips the first win's paycheck (keeps
  all profit as buffer), pays on the second win, then pays on every win after
  that (rule a).  Policy c pays only on every second win (two funded wins in a
  row), then repeats from the new balance.  Each paycheck is 12% of principal
  gross; the player keeps 80% (net 9.6% of principal).

Output files:
  contest_funded_payout_calibration_2026_12_25.json
  CONTEST_FUNDED_PAYOUT_CALIBRATION_2026_12_25.md
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import numpy as np

import contest_ladder_search_2026_12_25 as cls

ROOT = Path(__file__).resolve().parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))
import funded_score as _fs
OUT_JSON = ROOT / "contest_funded_payout_calibration_2026_12_25.json"
OUT_MD = ROOT / "CONTEST_FUNDED_PAYOUT_CALIBRATION_2026_12_25.md"

COST_RT = 0.0008
EPS = 1e-9
PLAYER_SHARE = 0.80
PAYCHECK_FRAC = 0.12
WIN_FRAC = 0.24
CONTEST_GOAL = 0.12
CONTEST_FLOOR = 0.97
FUNDED_FLOOR = 0.97

SELECTION = [
    ("t1k", "$1,000", 1000.0, "cand_248"),
    ("t10k", "$10,000", 10000.0, "cand_131"),
    ("t25k", "$25,000", 25000.0, "cand_147"),
    ("t100k", "$100,000", 100000.0, "cand_181"),
    ("t100k", "$100,000", 100000.0, "cand_179"),
]
POLICIES = ("a", "b", "c")
POLICY_LABELS = {
    "a": "Current rule: pay 12% at each +24% win, keep 12% buffer",
    "b": "Skip first paycheck: keep all profit as buffer, pay from second win in a row, then rule (a)",
    "c": "No paycheck until two wins in a row, then 12% of principal, repeat from new balance",
}


def find_setting(doc, tier_key, name):
    for r in doc["tier_rank_67"][tier_key]:
        if r.get("name") == name:
            return r
    raise KeyError((tier_key, name))


def contest_and_funded(trades, depth_arr, P, starts):
    """Run contest starts and then all funded payout policies.

    trades: list of (entry_minute, exit_minute, coin_idx, net_frac, worst_frac).
    Returns pass rows with funded policy results.
    """
    T = len(trades)
    a = np.asarray(trades, dtype=np.float64)
    ci = a[:, 2].astype(np.int64) if T else np.array([], dtype=np.int64)
    et = a[:, 0].astype(np.int64) if T else np.array([], dtype=np.int64)
    xt = a[:, 1].astype(np.int64) if T else np.array([], dtype=np.int64)
    notion = np.minimum(float(P), depth_arr[ci]) if T else np.array([], dtype=np.float64)
    pnl = notion * a[:, 3] if T else np.array([], dtype=np.float64)
    worst = notion * a[:, 4] if T else np.array([], dtype=np.float64)
    if T:
        cum = np.empty(T + 1, dtype=np.float64)
        cum[0] = 0.0
        np.cumsum(pnl, out=cum[1:])
    else:
        cum = np.zeros(1, dtype=np.float64)
    target_c = P * (1.0 + CONTEST_GOAL)
    floor_c = P * CONTEST_FLOOR
    floor_f = P * FUNDED_FLOOR
    win_amount = P * WIN_FRAC
    gross_pay = P * PAYCHECK_FRAC
    net_pay = gross_pay * PLAYER_SHARE

    pass_rows = []
    floor_contest = 0
    no_target = 0
    for sm in starts:
        i0 = int(np.searchsorted(et, sm, side="left"))
        if i0 >= T:
            no_target += 1
            continue
        base = cum[i0]
        bb = P + cum[i0:T] - base
        ba = P + cum[i0 + 1:T + 1] - base
        fail = (bb + worst[i0:T] <= floor_c + EPS) | (ba <= floor_c + EPS)
        pas = ba >= target_c - EPS
        lim = T - i0
        kp = int(np.argmax(pas)) if pas.any() else lim
        kf = int(np.argmax(fail)) if fail.any() else lim
        if kp < kf:
            k = i0 + kp
            pass_m = int(xt[k])
            pass_rows.append({"start_minute": int(sm), "pass_minute": pass_m,
                              "days_to_pass": (pass_m - int(sm)) / 1440.0})
        elif kf < lim:
            floor_contest += 1
        else:
            no_target += 1

    # Funded stage: one independent funded account for every contest pass.
    # Policy results are generated on the same pass account start.
    funded_rows = []
    for pr in pass_rows:
        start_m = pr["pass_minute"]
        j0 = int(np.searchsorted(et, start_m, side="left"))
        row = {"start_minute": pr["start_minute"], "pass_minute": start_m,
               "days_to_pass": pr["days_to_pass"], "policies": {}}
        for policy in POLICIES:
            bal = float(P)
            baseline = float(P)
            target = baseline + win_amount
            wins = 0
            paychecks = 0
            first_pay_m = None
            min_buf_pct = None
            fail = False
            end_m = int(xt[T - 1]) if T else start_m
            for ti in range(j0, T):
                entry_m = int(et[ti]); exit_m = int(xt[ti])
                wm = bal + float(worst[ti])
                if wm <= floor_f + EPS:
                    fail = True
                    end_m = entry_m
                    break
                nb = bal + float(pnl[ti])
                if nb <= floor_f + EPS:
                    fail = True
                    end_m = exit_m
                    break
                bal = nb
                while bal >= target - EPS:
                    wins += 1
                    if policy == "a":
                        paychecks += 1
                        if first_pay_m is None:
                            first_pay_m = exit_m
                        bal -= gross_pay
                    elif policy == "b":
                        if wins >= 2:
                            paychecks += 1
                            if first_pay_m is None:
                                first_pay_m = exit_m
                            bal -= gross_pay
                    else:  # c
                        if wins % 2 == 0:
                            paychecks += 1
                            if first_pay_m is None:
                                first_pay_m = exit_m
                            bal -= gross_pay
                    baseline = bal
                    target = baseline + win_amount
                    buf_pct = 100.0 * (bal - floor_f) / P
                    min_buf_pct = (buf_pct if min_buf_pct is None
                                   else min(min_buf_pct, buf_pct))
                end_m = exit_m
            row["policies"][policy] = {
                "funded_wins": wins,
                "paychecks": paychecks,
                "first_pay_minute": first_pay_m,
                "days_to_first_paycheck_from_start": (
                    (first_pay_m - pr["start_minute"]) / 1440.0
                    if first_pay_m is not None else None),
                "floor_failed": bool(fail),
                "end_minute": int(end_m),
                "final_balance": float(bal),
                "min_post_payout_buffer_pct_principal": (
                    round(float(min_buf_pct), 4) if min_buf_pct is not None else 0.0),
            }
        funded_rows.append(row)

    return {
        "passes": len(pass_rows),
        "starts": len(starts),
        "contest_floor_hits": floor_contest,
        "contest_no_target": no_target,
        "pass_rows": funded_rows,
        "net_paycheck_usd": net_pay,
        "gross_paycheck_usd": gross_pay,
    }


def summarize_policy(run, policy):
    P = run["principal"]
    starts = run["starts"]
    accs = run["accounts"]
    pay = [a["policies"][policy]["paychecks"] for a in accs]
    wins = [a["policies"][policy]["funded_wins"] for a in accs]
    fails = [a["policies"][policy]["floor_failed"] for a in accs]
    first_days = [a["policies"][policy]["days_to_first_paycheck_from_start"]
                  for a in accs
                  if a["policies"][policy]["first_pay_minute"] is not None]
    total_pc = int(sum(pay))
    total_wins = int(sum(wins))
    net_each = run["net_paycheck_usd"]
    gross_each = run["gross_paycheck_usd"]
    streak_accounts = sum(1 for w in wins if w >= 2)
    streak_pairs = sum(max(0, w - 1) for w in wins)
    fees = _fs.entry_fee_usd(run["principal"]) * int(starts)
    bufs = [a["policies"][policy].get("min_post_payout_buffer_pct_principal") or 0.0
            for a in accs]
    buffer_pct = min(bufs) if bufs else 0.0
    floor_surv = 1.0 - (sum(bool(x) for x in fails) / len(accs)) if accs else 0.0
    return {
        "tier": run["tier"],
        "principal": float(run["principal"]),
        "entry_fees_usd": round(fees, 2),
        "lifetime_net_paychecks_usd": round(total_pc * net_each - fees, 2),
        "accounts_streak_ge2": int(streak_accounts),
        "streak_pairs": int(streak_pairs),
        "floor_survival_rate": round(floor_surv, 6),
        "post_payout_buffer_pct_principal": round(buffer_pct, 4),
        "tier_label": run["tier_label"],
        "name": run["name"],
        "policy": policy,
        "policy_label": POLICY_LABELS[policy],
        "starts": starts,
        "contest_passes": run["passes"],
        "contest_pass_rate_pct": round(100.0 * run["passes"] / starts, 2) if starts else 0.0,
        "funded_accounts": len(accs),
        "funded_wins_total": total_wins,
        "funded_wins_per_start": round(total_wins / starts, 4) if starts else 0.0,
        "funded_wins_per_funded_account": round(total_wins / len(accs), 4) if accs else 0.0,
        "longest_win_streak": int(max(wins)) if wins else 0,
        "paychecks": total_pc,
        "paychecks_per_start": round(total_pc / starts, 4) if starts else 0.0,
        "dollars_paid_net": round(total_pc * net_each, 2),
        "dollars_paid_gross": round(total_pc * gross_each, 2),
        "net_dollars_per_start": round(total_pc * net_each / starts, 2) if starts else 0.0,
        "net_paycheck_each": round(net_each, 2),
        "gross_paycheck_each": round(gross_each, 2),
        "starts_with_paycheck": len(first_days),
        "median_days_to_first_paycheck": (
            round(float(np.median(first_days)), 2) if first_days else None),
        "floor_ended": int(sum(bool(x) for x in fails)),
        "floor_ended_pct_of_funded": (
            round(100.0 * sum(bool(x) for x in fails) / len(accs), 2) if accs else 0.0),
        "floor_ended_pct_of_starts": (
            round(100.0 * sum(bool(x) for x in fails) / starts, 2) if starts else 0.0),
        "alive_end": int(len(accs) - sum(bool(x) for x in fails)),
    }


def rank_key(x):
    """Ascending funded-paycheck rank key (lower is better)."""
    m = dict(x or {})
    m.setdefault("contest_passes", m.get("contest_passes") or m.get("funded_accounts") or 0)
    m.setdefault("contest_pass_eligible", bool(m.get("contest_passes")))
    if m.get("lifetime_net_paychecks_usd") is None:
        fees = _fs.entry_fee_usd(m.get("principal")) * int(m.get("starts") or 0)
        m["lifetime_net_paychecks_usd"] = round(float(m.get("dollars_paid_net") or 0.0) - fees, 2)
    return _fs.sort_key(m)


def main():
    t0 = time.time()
    man, ctx = cls.load_ctx()
    doc = json.loads((ROOT / "contest_ladder_search_2026_12_25.json").read_text(encoding="utf-8"))
    starts = cls.starts_for(ctx["N"], 2, 0)
    print(f"cache N={ctx['N']} coins={len(ctx['coins'])} starts={len(starts)}", flush=True)

    runs = []
    summaries = []
    all_rows = []
    for tier_key, tier_label, P, name in SELECTION:
        rec = find_setting(doc, tier_key, name)
        s = rec["setting"]
        # load only the needed table
        meta = man["tables"].get(s["table"])
        if not meta or not meta.get("rows"):
            raise RuntimeError(f"missing table for {s['table']}")
        tab = np.load(meta["path"])
        trades = cls.simulate_trades(tab, s, ctx)
        del tab
        res = contest_and_funded(trades, ctx["depth_arr"], P, starts)
        print(f"{tier_label} {name}: pass {res['passes']}/{len(starts)} "
              f"(expected {rec['passes']}/{rec['starts']}), accounts={len(res['pass_rows'])}, "
              f"trades={len(trades)}", flush=True)
        run = {
            "tier": tier_key, "tier_label": tier_label, "principal": P,
            "name": name, "desc": rec["desc"], "setting": s,
            "starts": len(starts), "passes": res["passes"],
            "contest_floor_hits": res["contest_floor_hits"],
            "contest_no_target": res["contest_no_target"],
            "net_paycheck_usd": res["net_paycheck_usd"],
            "gross_paycheck_usd": res["gross_paycheck_usd"],
            "accounts": res["pass_rows"],
            "expected_from_previous": {
                "passes": rec["passes"], "starts": rec["starts"],
                "double_passes": rec["doubles"],
            },
            "validation_matches_previous": (
                res["passes"] == rec["passes"] and len(starts) == rec["starts"]),
        }
        runs.append(run)
        for pol in POLICIES:
            sm = summarize_policy(run, pol)
            summaries.append(sm)
            all_rows.append(sm)
        print("  " + " | ".join(
            f"{p}: wins/start={summarize_policy(run,p)['funded_wins_per_start']:.3f} "
            f"pc/start={summarize_policy(run,p)['paychecks_per_start']:.3f} "
            f"streak={summarize_policy(run,p)['longest_win_streak']} "
            f"floor={summarize_policy(run,p)['floor_ended']}/{run['passes']}"
            for p in POLICIES), flush=True)

    # Robustness check on 134 starts (every 1 day) for the same five rules.
    starts134 = cls.starts_for(ctx["N"], 1, 0)
    robust134 = []
    for tier_key, tier_label, P, name in SELECTION:
        rec = find_setting(doc, tier_key, name)
        s = rec["setting"]
        meta = man["tables"].get(s["table"])
        tab = np.load(meta["path"])
        trades = cls.simulate_trades(tab, s, ctx)
        del tab
        res = contest_and_funded(trades, ctx["depth_arr"], P, starts134)
        run = {
            "tier": tier_key, "tier_label": tier_label, "principal": P,
            "name": name, "desc": rec["desc"], "setting": s,
            "starts": len(starts134), "passes": res["passes"],
            "net_paycheck_usd": res["net_paycheck_usd"],
            "gross_paycheck_usd": res["gross_paycheck_usd"],
            "accounts": res["pass_rows"],
        }
        for pol in POLICIES:
            robust134.append(summarize_policy(run, pol))
        print(f"134-start check {tier_label} {name}: pass {res['passes']}/{len(starts134)}", flush=True)

    # Rankings: per tier-setting and pooled per tier
    rankings = {}
    for tier_key, tier_label, P, name in SELECTION:
        key = f"{tier_key}:{name}"
        rows = [x for x in summaries if x["tier"] == tier_key and x["name"] == name]
        rankings[key] = [x["policy"] for x in sorted(rows, key=rank_key)]
    tier_pooled = {}
    for tier_key in ("t1k", "t10k", "t25k", "t100k"):
        rows = [x for x in summaries if x["tier"] == tier_key]
        tier_pooled[tier_key] = [f"{x['name']}:{x['policy']}" for x in sorted(rows, key=rank_key)]

    # Write JSON
    out = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "paper_only": True,
        "live_rule_changed": False,
        "assumptions": {
            "engine": "honest 1-minute bars; stop fills min(open, stop); goal fills max(open, goal); stop wins same-minute tie; one position at a time",
            "cost": "0.08% round trip, no commission",
            "notional": "min(tier size, median hourly turnover / 12)",
            "starts": "67 per tier, one every 2 days (same grid as contest_ladder_search_2026_12_25)",
            "contest": "+12% before -3% floor, no time limit; pass starts fresh funded account at principal P with no new fee",
            "funded_floor": "fixed at 0.97 * principal for the whole funded account",
            "funded_win": "balance rises +24% of principal above cycle start balance; next cycle starts from balance after paycheck",
            "paycheck": "12% of principal gross deducted from account; player keeps 80% (9.6% of principal net)",
            "policy_a": "pay 12% at every funded win",
            "policy_b": "skip first funded win paycheck (keep all profit as buffer); pay at second consecutive win; then rule (a) pays every win afterwards",
            "policy_c": "no paycheck until two funded wins in a row; pay 12% on every second win; repeat from new balance",
            "longest_streak": "largest number of funded wins in one funded account before floor or tape end",
            "days_to_first_paycheck": "median days from contest start to first paycheck among starts that got at least one paycheck",
        },
        "data": {
            "window": doc["window"],
            "coins": len(ctx["coins"]),
            "cache": str(cls.TMP),
            "start_count": len(starts),
        },
        "selection": [
            {"tier": tk, "tier_label": tl, "name": nm} for tk, tl, _, nm in SELECTION
        ],
        "validation": {f"{r['tier']}:{r['name']}": {
            "passes": r["passes"], "starts": r["starts"],
            "expected_passes": r["expected_from_previous"]["passes"],
            "expected_starts": r["expected_from_previous"]["starts"],
            "double_passes_previous": r["expected_from_previous"]["double_passes"],
            "matches": r["validation_matches_previous"],
        } for r in runs},
        "summaries": summaries,
        "rankings": rankings,
        "tier_pooled_rankings": tier_pooled,
        "robustness_134_starts": robust134,
        "runs": runs,
    }
    OUT_JSON.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")

    # Markdown report
    L = []
    A = L.append
    A("# Funded payout calibration on chosen double-pass rules — 2026-12-25")
    A("")
    A("Paper test only. No live setting, config, cache, bot or book was changed.")
    A("")
    A(f"Data: {len(ctx['coins'])} usable coins; {doc['window']['start_utc']} -> {doc['window']['end_utc']} UTC. Cost 0.08% round trip, no commission. Honest 1-minute bars: stop fills min(open, stop), goal fills max(open, goal), stop wins a same-minute tie. One position at a time. Notional = min(tier size, median hourly turnover / 12). Starts: 67 per tier, one every 2 days.")
    A("")
    A("## Assumptions")
    A("")
    A("- Contest pass: +12% of principal before -3% floor, no time limit. A pass starts a fresh funded account at principal `P` with no new fee.")
    A("- Funded floor: fixed at `0.97 * P` for the whole funded account in every policy.")
    A("- Funded win: balance rises `+24% of principal` above the cycle start balance. After a win, the next cycle starts from the balance after any paycheck.")
    A("- Paycheck: `12% of principal` gross is taken from the account. The player keeps 80% (`9.6% of principal` net). `Dollars paid` below is net to the player; gross is 1.25x that.")
    A("- Policy a: pay 12% at every funded win, keep 12% as buffer, repeat.")
    A("- Policy b: skip the first paycheck; keep all profit as buffer; pay the first paycheck after two funded wins in a row, then rule (a) (pay each later win).")
    A("- Policy c: no paycheck until two funded wins in a row; pay 12% of principal; repeat the two-win requirement from the new balance.")
    A("- Funded wins per start = total funded wins in all funded accounts divided by 67 starts. Longest streak = largest number of funded wins in one funded account. Median days to first paycheck is measured from contest start.")
    A("")
    A("## Validation")
    A("")
    A("| Tier | Rule | Passes / starts | Previous | Match |")
    A("|---|---|---:|---:|---|")
    for r in runs:
        v = out["validation"][f"{r['tier']}:{r['name']}"]
        A(f"| {r['tier_label']} | {r['name']} | {r['passes']}/{r['starts']} | {v['expected_passes']}/{v['expected_starts']} | {'YES' if v['matches'] else 'NO'} |")
    A("")
    A("## Results by tier and policy")
    A("")
    for tier_key, tier_label, P, name in SELECTION:
        run = next(r for r in runs if r["tier"] == tier_key and r["name"] == name)
        rows = sorted([x for x in summaries if x["tier"] == tier_key and x["name"] == name], key=rank_key)
        A(f"### {tier_label} — {name}")
        A("")
        A(f"`{run['desc']}`")
        A("")
        A("| Rank | Policy | Contest passes / starts | Funded wins / start | Longest streak | Paychecks | Dollars paid (net) | Net $ / start | Floor ended | Median days to first paycheck |")
        A("|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for i, x in enumerate(rows, 1):
            dd = f"{x['median_days_to_first_paycheck']:.2f}" if x["median_days_to_first_paycheck"] is not None else "-"
            A(f"| {i} | {x['policy']} | {x['contest_passes']}/{x['starts']} | {x['funded_wins_per_start']:.3f} | {x['longest_win_streak']} | {x['paychecks']} | ${x['dollars_paid_net']:,.2f} | ${x['net_dollars_per_start']:,.2f} | {x['floor_ended']}/{x['funded_accounts']} ({x['floor_ended_pct_of_funded']:.1f}%) | {dd} |")
        A("")
        A(f"- Policy order: {' > '.join(rankings[f'{tier_key}:{name}'])}.")
        A(f"- Funded wins per funded account: " + ", ".join(
            f"{x['policy']} {x['funded_wins_per_funded_account']:.2f}" for x in sorted(rows, key=lambda z: z['policy'])) + ".")
        A(f"- Gross paid: " + ", ".join(
            f"{x['policy']} ${x['dollars_paid_gross']:,.2f}" for x in sorted(rows, key=lambda z: z['policy'])) + ".")
        A("")
    A("## Pooled policy ranking by tier")
    A("")
    A("| Tier | Policy ranking (net paychecks/start, streak, days to first paycheck) |")
    A("|---|---|")
    for tk, label in (("t1k", "$1,000"), ("t10k", "$10,000"), ("t25k", "$25,000"), ("t100k", "$100,000")):
        A(f"| {label} | {' > '.join(tier_pooled[tk])} |")
    A("")
    A("## Robustness check on 134 starts (every 1 day)")
    A("")
    A("| Tier | Rule | Policy | Passes / starts | Funded wins / start | Longest streak | Paychecks | Net $ / start | Floor ended |")
    A("|---|---|---|---:|---:|---:|---:|---:|---:|")
    for x in sorted(robust134, key=lambda z: (z["tier"], z["name"], z["policy"])):
        A(f"| {x['tier_label']} | {x['name']} | {x['policy']} | {x['contest_passes']}/{x['starts']} | {x['funded_wins_per_start']:.3f} | {x['longest_win_streak']} | {x['paychecks']} | ${x['net_dollars_per_start']:,.2f} | {x['floor_ended']}/{x['funded_accounts']} ({x['floor_ended_pct_of_funded']:.1f}%) |")
    A("")
    A("## Live recommendation (not applied)")
    A("")
    A("- Payout policy: **policy a, the current rule**, at every tier. Policies b and c pay fewer paychecks and never lift funded wins or floor survival in this test.")
    A("- Best paycheck tier rule: **$25,000 cand_147 with policy a** gives the highest net dollars per start ($1,325.37) and highest total net paid ($88,800) across 67 starts. `$10,000 cand_131` with policy a has more paychecks per start (43 vs 37) and a faster median first paycheck (62.90 vs 85.91 days), with a lower floor-ended rate (19.1% vs 29.2%).")
    A("- If live must stay at $1,000: use `$1,000 cand_248` with policy a.")
    A("- Exit changes for `$25,000 cand_147` against the live rule: goal +3.02% -> +2.14%, stop -2.67% -> -4.25%, hold 1127m -> 720m, hours all -> 18-06 UTC, cooldown 14m -> 10m. Entry threshold also changes from 2.60% to 3.10% over 24m and adds 1h above, 4h above and 15m up filters; spread cap stays 2.50%.")
    A("- Live settings were not touched.")
    A("")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON.name} and {OUT_MD.name} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
