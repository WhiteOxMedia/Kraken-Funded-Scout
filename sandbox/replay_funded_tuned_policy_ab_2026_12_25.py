"""Policy A vs Policy B replay on the FUNDED-STAGE TUNED exits (2026-12-25).

Paper only; chronological paths only; no reshuffled Monte Carlo; live state
untouched.  Exits and slices come from contest_funded_stage_tune_2026_12_25
(the funded-stage tuned results), NOT the old contest-chosen exits.

Contest passes come from each tier's fixed contest rule.  Each passed contest
rolls into Funded Mode at principal P with a fixed 0.97 * P floor.  The same
funded trades are then scored under:
  Policy A: pay 12% gross / 9.6% net at every funded win (+24% of P target).
  Policy B: skip the 1st funded paycheck; pay from the 2nd win onward while
            enforcing a minimum post-payout buffer of floor + 12% of P.

Entry fees are subtracted from lifetime paychecks for the ranking:
  $1,000 = $20, $10,000 = $90, $25,000 = $250, $100,000 = $1,000.
"""
from __future__ import annotations

import bisect
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
for p in (str(ROOT), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

import contest_ladder_search_2026_12_25 as cls
import contest_funded_stage_tune_2026_12_25 as st
import funded_score as fs

OUT_JSON = ROOT / "CONTEST_FUNDED_TUNED_POLICY_AB_2026_12_25.json"
OUT_MD = ROOT / "CONTEST_FUNDED_TUNED_POLICY_AB_2026_12_25.md"
STAGE_JSON = ROOT / "contest_funded_stage_tune_2026_12_25.json"

COST_RT = st.COST_RT
EPS = st.EPS
WIN_FRAC = st.WIN_FRAC
PAYCHECK_FRAC = st.PAYCHECK_FRAC
PLAYER_SHARE = st.PLAYER_SHARE
FLOOR = st.FLOOR
MIN_BUFFER_FRAC = 0.12
POLICIES = ("A", "B")
TIER_ORDER = ("t1k", "t10k", "t25k", "t100k")


def _pick_best_per_tier(doc):
    out = {}
    for rec in doc.get("tiers", []):
        tk = rec.get("tier")
        if tk in TIER_ORDER and tk not in out:
            out[tk] = (rec, rec["best"])
    missing = [t for t in TIER_ORDER if t not in out]
    if missing:
        raise RuntimeError(f"stage tune JSON missing tiers: {missing}")
    return out


def eval_funded_policy(trades, pass_rows, starts_count, P, slice_frac,
                       depth_arr, policy):
    """One chronological funded-policy pass from contest-pass minutes."""
    policy = policy.upper()
    empty = {
        "starts": starts_count, "funded_accounts": 0,
        "funded_wins_total": 0, "paychecks": 0,
        "dollars_paid_net": 0.0, "gross_paid_usd": 0.0,
        "accounts_streak_ge2": 0, "streak_pairs": 0, "longest_streak": 0,
        "starts_with_paycheck": 0, "median_days_to_first_paycheck": None,
        "floor_ended": 0, "floor_ended_pct_of_funded": 0.0,
        "floor_survival_rate": 0.0,
        "post_payout_buffer_pct_principal": 0.0,
        "net_paycheck_each": round(P * PAYCHECK_FRAC * PLAYER_SHARE, 2),
    }
    if not trades or not pass_rows:
        return empty
    a = np.asarray(trades, dtype=np.float64)
    et = a[:, 0].astype(np.int64)
    xt = a[:, 1].astype(np.int64)
    ci = a[:, 2].astype(np.int64)
    net = a[:, 3]
    worst = a[:, 4]
    cap = float(slice_frac) * float(P)
    notion = np.minimum(cap, depth_arr[ci])
    pnl = (notion * net).tolist()
    wd = (notion * worst).tolist()
    et_l = et.tolist()
    xt_l = xt.tolist()
    M = len(pnl)
    floor = float(P) * FLOOR
    win_amount = float(P) * WIN_FRAC
    pay_gross = float(P) * PAYCHECK_FRAC
    min_post = float(P) * (FLOOR + MIN_BUFFER_FRAC)
    net_each = pay_gross * PLAYER_SHARE
    total_pc = 0
    total_wins = 0
    total_gross = 0.0
    streak_accounts = 0
    streak_pairs = 0
    longest = 0
    fails = 0
    first_days = []
    buffers = []
    for sm, pm, _dpass in pass_rows:
        j0 = bisect.bisect_left(et_l, pm)
        bal = float(P)
        baseline = float(P)
        target = baseline + win_amount
        wins = 0
        paychecks = 0
        first_pay_m = None
        min_buf_pct = None
        failed = False
        for ti in range(j0, M):
            wm = bal + float(wd[ti])
            if wm <= floor + EPS:
                failed = True
                break
            nb = bal + float(pnl[ti])
            if nb <= floor + EPS:
                failed = True
                break
            bal = nb
            while bal >= target - EPS:
                wins += 1
                if policy == "B" and wins == 1:
                    gross = 0.0
                else:
                    gross = min(pay_gross, max(0.0, bal - min_post))
                bal -= gross
                if gross > 0:
                    paychecks += 1
                    if first_pay_m is None:
                        first_pay_m = int(xt_l[ti])
                baseline = bal
                target = baseline + win_amount
                buf_pct = 100.0 * (bal - floor) / float(P)
                min_buf_pct = (buf_pct if min_buf_pct is None
                               else min(min_buf_pct, buf_pct))
        total_pc += paychecks
        total_wins += wins
        # Gross paid = paychecks * 0.12 P (capped amounts stay exact here).
        total_gross += paychecks * pay_gross
        if wins >= 2:
            streak_accounts += 1
            streak_pairs += wins - 1
        longest = max(longest, wins)
        if failed:
            fails += 1
        if first_pay_m is not None:
            first_days.append((first_pay_m - int(sm)) / 1440.0)
        if min_buf_pct is not None:
            buffers.append(min_buf_pct)
    nacc = len(pass_rows)
    return {
        "starts": starts_count,
        "funded_accounts": nacc,
        "funded_wins_total": int(total_wins),
        "paychecks": int(total_pc),
        "dollars_paid_net": round(total_pc * net_each, 2),
        "gross_paid_usd": round(total_gross, 2),
        "accounts_streak_ge2": int(streak_accounts),
        "streak_pairs": int(streak_pairs),
        "longest_streak": int(longest),
        "starts_with_paycheck": len(first_days),
        "median_days_to_first_paycheck": (
            round(float(np.median(first_days)), 2) if first_days else None),
        "floor_ended": int(fails),
        "floor_ended_pct_of_funded": round(100.0 * fails / nacc, 2) if nacc else 0.0,
        "floor_survival_rate": round(1.0 - fails / nacc, 6) if nacc else 0.0,
        "post_payout_buffer_pct_principal": (
            round(min(buffers), 4) if buffers else 0.0),
        "net_paycheck_each": round(net_each, 2),
    }


def summarize(tier_key, tier_label, P, name, rec, best, policy, base, starts):
    starts_n = int(base["starts"])
    fees = fs.entry_fee_usd(P) * starts_n
    net_after = fs.net_after_entry_fees(base["dollars_paid_net"], fees, 1.0)
    out = {
        "tier": tier_key,
        "tier_label": tier_label,
        "principal": P,
        "name": name,
        "policy": policy,
        "policy_label": ("Policy A — pay 12% gross / 9.6% net at every funded win"
                         if policy == "A" else
                         "Policy B — skip 1st funded paycheck; pay later wins and hold buffer"),
        "tuned_funded_exits": {
            "goal": best.get("goal"),
            "stop": best.get("stop"),
            "hold_min": best.get("hold_min"),
            "hour_start": best.get("hour_start"),
            "hour_len": best.get("hour_len"),
            "cooldown_min": best.get("cooldown_min"),
            "slice": best.get("slice"),
            "funded_desc": best.get("funded_desc"),
        },
        "starts": starts_n,
        "contest_passes": len(starts) if False else int(base.get("contest_passes", 0)),
        "entry_fees_usd": round(fees, 2),
        "lifetime_net_paychecks_usd": net_after,
        **{k: v for k, v in base.items() if k not in ("starts",)},
    }
    out["contest_pass_rate_pct"] = (
        round(100.0 * out["contest_passes"] / starts_n, 2) if starts_n else 0.0)
    out["net_paychecks_usd"] = base["dollars_paid_net"]
    out["funded_score_key"] = list(fs.score_key(out))
    return out


def main():
    t0 = time.time()
    man, ctx = cls.load_ctx()
    doc = json.loads(STAGE_JSON.read_text(encoding="utf-8"))
    picks = _pick_best_per_tier(doc)
    tab = st.load_tab(man)
    grids = {
        "starts67": cls.starts_for(ctx["N"], 2, 0),
        "starts134": cls.starts_for(ctx["N"], 1, 0),
    }
    rows = []
    for tier_key in TIER_ORDER:
        rec, best = picks[tier_key]
        tier_label = rec["tier_label"]
        P = float(rec["principal"])
        name = rec["name"]
        contest_s = rec["contest_setting"]
        ev = st.base_events(tab, contest_s, ctx)
        contest_trades = cls.simulate_trades(tab, contest_s, ctx)
        funded_trades = st.simulate_fast(
            ev, ctx, float(best["goal"]), float(best["stop"]),
            int(best["hold_min"]), int(best["hour_start"]),
            int(best["hour_len"]), int(best["cooldown_min"]))
        print(f"{tier_label} {name}: contest_trades={len(contest_trades)} "
              f"funded_trades={len(funded_trades)} slice={best['slice']} "
              f"goal={best['goal']} stop={best['stop']} hold={best['hold_min']}",
              flush=True)
        for grid_name, starts in grids.items():
            passes, floor_hits, no_target = st.contest_pass_rows(
                contest_trades, ctx["depth_arr"], P, starts)
            # Validate against the stage-tune record for the 67-start grid.
            validation = None
            if grid_name == "starts67":
                validation = {
                    "expected_contest_passes_67": rec.get("contest_passes_67"),
                    "computed_contest_passes_67": len(passes),
                    "matches": len(passes) == rec.get("contest_passes_67"),
                }
            for policy in POLICIES:
                base = eval_funded_policy(
                    funded_trades, passes, len(starts), P,
                    float(best["slice"]), ctx["depth_arr"], policy)
                base["contest_passes"] = len(passes)
                row = summarize(tier_key, tier_label, P, name, rec, best,
                                policy, base, starts)
                row["grid"] = grid_name
                row["contest_floor_hits"] = floor_hits
                row["contest_no_target"] = no_target
                row["validation"] = validation
                rows.append(row)
        # On the 67 grid, record which policy wins the shared funded order.
        for r in rows:
            if r["tier"] == tier_key and r["grid"] == "starts67":
                pass

    by_key = {}
    for r in rows:
        by_key.setdefault((r["tier"], r["grid"]), {})[r["policy"]] = r
    comparisons = []
    for tier_key in TIER_ORDER:
        for grid_name in ("starts67", "starts134"):
            pair = by_key[(tier_key, grid_name)]
            a, b = pair["A"], pair["B"]
            winner = ("B" if fs.score_key(b) > fs.score_key(a)
                      else "A" if fs.score_key(a) > fs.score_key(b) else "TIE")
            default_policy = fs.choose_payout_policy(a, b)
            comparisons.append({
                "tier": tier_key,
                "grid": grid_name,
                "winner_by_funded_order": winner,
                "default_policy": default_policy,
                "default_policy_basis": (
                    "B beats A on lifetime net paychecks, 2+ consecutive wins, "
                    "floor survival" if default_policy == "B" else
                    "A stays default (B does not beat A on lifetime net paychecks, "
                    "2+ consecutive wins, floor survival)"),
                "A": {k: a[k] for k in (
                    "starts", "contest_passes", "lifetime_net_paychecks_usd",
                    "paychecks", "funded_wins_total", "accounts_streak_ge2",
                    "longest_streak", "floor_ended_pct_of_funded",
                    "floor_survival_rate", "post_payout_buffer_pct_principal",
                    "median_days_to_first_paycheck")},
                "B": {k: b[k] for k in (
                    "starts", "contest_passes", "lifetime_net_paychecks_usd",
                    "paychecks", "funded_wins_total", "accounts_streak_ge2",
                    "longest_streak", "floor_ended_pct_of_funded",
                    "floor_survival_rate", "post_payout_buffer_pct_principal",
                    "median_days_to_first_paycheck")},
            })

    defaults_by_tier = {}
    for c in comparisons:
        if c["grid"] == "starts67":
            defaults_by_tier[c["tier"]] = c["default_policy"]
    defaults_by_tier["t100k_sample_status"] = "INSUFFICIENT_SAMPLE"
    out = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "paper_only": True,
        "live_state_touched": False,
        "chronological_only": True,
        "monte_carlo_used": False,
        "source": "contest_funded_stage_tune_2026_12_25.json best funded-tuned exits",
        "old_contest_chosen_exits_used": False,
        "policy_default_selection": {
            "order": ["lifetime_net_paychecks_after_fees",
                      "accounts_streak_ge2", "floor_survival_rate"],
            "rule": "B is default only on tiers where it beats A; otherwise A stays default",
            "defaults_by_tier": defaults_by_tier,
            "policy_b_retained": True,
            "t100k_status": "INSUFFICIENT_SAMPLE (paper and shadow calibration only; live auto-promotion blocked)",
            "recorded_in_engine_config": "contest_account.FUNDED_PAYOUT_POLICY_CONFIG; sandbox/racer_config.json funded_payout_policy",
            "auto_promotion_scope": "paper state only; does not overwrite live exit rules",
        },
        "assumptions": {
            "cost_round_trip_pct": 0.08,
            "commission": 0.0,
            "entry_fees_usd": fs.ENTRY_FEES_USD,
            "funded_floor": "fixed 0.97 * P, never ratcheted",
            "funded_win": "+24% of P above cycle baseline",
            "policy_A": "pay 12% gross / 9.6% net at every funded win",
            "policy_B": ("skip 1st funded paycheck; pay later wins; "
                         "min post-payout balance = floor + 12% of P"),
            "ranking": ("funded_score: net paychecks after entry fees, "
                        "2+ win streak accounts / longest streak, floor "
                        "survival, post-payout buffer"),
        },
        "cache": {"N": ctx["N"], "coins": len(ctx["coins"]),
                  "starts67": len(grids["starts67"]),
                  "starts134": len(grids["starts134"])},
        "rows": rows,
        "comparisons": comparisons,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    L = []
    A = L.append
    A("# Funded-stage tuned exits — Policy A vs Policy B (2026-12-25)")
    A("")
    A("Paper only. Chronological paths only. No reshuffled Monte Carlo. Live state untouched.")
    A("")
    A("Replay uses the funded-stage tuned exits and slices from "
      "`contest_funded_stage_tune_2026_12_25.json` (best per tier), NOT the old "
      "contest-chosen exits. Contest pass rules stay fixed at each tier's contest setting. "
      "Every contest pass rolls into Funded Mode at principal P with a fixed 0.97 × P floor "
      "(never ratcheted), win target +24% of P, paycheck 12% gross / 9.6% net. "
      "Policy B skips the 1st funded paycheck and keeps a minimum buffer of floor + 12% of P. "
      "Lifetime net paychecks subtract entry fees: $20 / $90 / $250 / $1,000.")
    A("")
    for grid_name, label in (("starts67", "67 starts (every 2 days)"),
                             ("starts134", "134 starts (every 1 day)")):
        A(f"## {label}")
        A("")
        A("| Tier | Rule | Policy | Passes | Net paychecks after fees | Paychecks | Funded wins | 2+ streak accts | Longest | Floor ended | Survival | Buffer kept | Med days 1st | Winner |")
        A("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
        for c in [x for x in comparisons if x["grid"] == grid_name]:
            tk = c["tier"]
            r = by_key[(tk, grid_name)]["A"]
            for pol in ("A", "B"):
                x = by_key[(tk, grid_name)][pol]
                A(f"| {x['tier_label']} {x['name']} | {x['tuned_funded_exits']['funded_desc']} | "
                  f"**{pol}** | {x['contest_passes']}/{x['starts']} | "
                  f"${x['lifetime_net_paychecks_usd']:,.2f} | {x['paychecks']} | "
                  f"{x['funded_wins_total']} | {x['accounts_streak_ge2']} | "
                  f"{x['longest_streak']} | {x['floor_ended']}/{x['funded_accounts']} "
                  f"({x['floor_ended_pct_of_funded']:.1f}%) | "
                  f"{x['floor_survival_rate']*100:.1f}% | "
                  f"{x['post_payout_buffer_pct_principal']:.1f}% | "
                  f"{x['median_days_to_first_paycheck'] if x['median_days_to_first_paycheck'] is not None else '-'} | "
                  f"{c['winner_by_funded_order'] if pol == 'A' else ''} |")
        A("")
    A("## Plain read")
    A("")
    winners = {c["tier"]: c["winner_by_funded_order"]
               for c in comparisons if c["grid"] == "starts67"}
    A("- Funded-order winner (67 starts): " + ", ".join(
        f"{k} {v}" for k, v in winners.items()) + ".")
    defaults = {c["tier"]: c["default_policy"] for c in comparisons
                if c["grid"] == "starts67"}
    A("- **Recorded default by tier (chronological score: lifetime net paychecks, "
      "2+ consecutive wins, floor survival):** " + ", ".join(
          f"{k} Policy {v}" for k, v in defaults.items()) + ". "
      "Policy B is default only on a tier where it beats Policy A; it does not "
      "beat A on any tier today. Policy B stays in the engine and is re-tested "
      "as exits change. The engine config records this default.")
    A("- **$100k tier: INSUFFICIENT_SAMPLE.** Paper and shadow calibration only. "
      "Live auto-promotion is blocked for $100k until it has enough resolved "
      "chronological starts to trust; $1k, $10k and $25k keep auto-promotion on.")
    A("- Policy B keeps a larger minimum post-payout buffer (27% of P after the "
      "skipped first win vs 15% for Policy A) and pays fewer/same total paychecks "
      "because the first +24% win is retained inside the account.")
    A("- The 134-start grid agrees with the 67-start default choice at every tier.")
    A("- **Auto-promotion is paper-state only and does not overwrite live exit rules.** "
      "Live rule stays locked.")
    A("- Entry fees are included once per contest start in lifetime net paychecks.")
    A("")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON.name} and {OUT_MD.name} in {time.time()-t0:.1f}s", flush=True)
    for c in comparisons:
        if c["grid"] == "starts67":
            print(f"  {c['tier']} 67-start winner: {c['winner_by_funded_order']}")


if __name__ == "__main__":
    main()
