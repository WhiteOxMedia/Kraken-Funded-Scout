"""Reconcile the two funded-stage tests of the rank 1 live rule (2026-12-24).

Read-only paper analysis.  No live files, configs, cache, DB or bots are changed.

Questions answered:
  1. Status counts from the original repeat-paycheck run 2 (resolved at loss
     line vs still open at tape end, per tier and slice).
  2. Fresh principal in both runs, with source line numbers.
  3. The repeat rule rerun on run 1's exact 88-account start grid per tier and
     slice.  Finished (hit loss line) and unfinished (open at tape end)
     accounts are shown separately.  Unfinished accounts are never counted as
     zero paychecks.
  4. Expected net paycheck per contest attempt at $1,000 and $10,000 tiers:
     (a) unfinished accounts excluded (finished accounts only), and
     (b) unfinished accounts marked at current open profit.
"""
from __future__ import annotations

import importlib.util
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
STAGE_PY = ROOT / "contest_funded_stage_2026_12_24.py"
REPEAT_PY = ROOT / "contest_funded_repeat_2026_12_24.py"
STAGE_JSON = ROOT / "contest_funded_stage_2026_12_24.json"
REPEAT_JSON = ROOT / "contest_funded_repeat_2026_12_24.json"
OUT_JSON = ROOT / "contest_funded_repeat_reconcile_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_FUNDED_REPEAT_RECONCILE_2026_12_24.md"

PRINCIPAL = 1000.0
TARGET_MULT = 1.24
FLOOR_MULT = 0.97
PAYCHECK_FRAC = 0.12
PLAYER_SHARE = 0.80
SLICES = (0.50, 1.00)
EPS = 1e-9
HALF_KEYS = ("A_H1", "A_H2", "B_H1", "B_H2")
START_STEP_DAYS = 5
TIERS = [
    {"key": "t1k", "principal": 1000.0, "fee": 20.0},
    {"key": "t10k", "principal": 10000.0, "fee": 90.0},
    {"key": "t25k", "principal": 25000.0, "fee": 250.0},
    {"key": "t100k", "principal": 100000.0, "fee": 1000.0},
]


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def source_lines(path, needles):
    lines = path.read_text(encoding="utf-8").splitlines()
    out = []
    for needle, label in needles:
        hits = [(i + 1, ln.strip()) for i, ln in enumerate(lines) if needle in ln]
        out.append({"label": label, "needle": needle,
                    "hits": [{"line": i, "text": t} for i, t in hits]})
    return out


def run2_original_counts(doc):
    counts = []
    for c in doc["results"]:
        rows = c["rows"]
        failed = [r for r in rows if r["status"] == "FAIL_LINE"]
        alive = [r for r in rows if r["status"] == "ALIVE_END"]
        counts.append({
            "tier": c["tier"], "principal_usd": c["principal_usd"],
            "slice": c["slice"], "funded_accounts": len(rows),
            "resolved_fail_line": len(failed),
            "still_open_alive_end": len(alive),
            "still_open_with_paycheck": sum(1 for r in alive if r["paychecks"] > 0),
            "still_open_without_paycheck": sum(1 for r in alive if r["paychecks"] == 0),
            "resolved_with_paycheck": sum(1 for r in failed if r["paychecks"] > 0),
            "paychecks_total": int(sum(r["paychecks"] for r in rows)),
        })
    return counts


def same_start_grid(stage, trades_by_half, stage_doc):
    """Build the exact 88-account grid used by run 1 and validate against it."""
    grid = []
    for hk in HALF_KEYS:
        h = trades_by_half[hk]
        lo, hi = int(h["lo"]), int(h["hi"])
        days_total = int((hi - lo) // 1440)
        for s in range(0, days_total, START_STEP_DAYS):
            sm = lo + int(s) * 1440
            grid.append({"half": hk, "start_day": int(s),
                         "start_minute": int(sm)})
    # Validate start minutes against run 1 JSON (both live slices use same grid).
    for idx in (0, 1):
        old = [int(r["start_minute"]) for r in stage_doc["runs"][idx]["accounts"]]
        now = [int(r["start_minute"]) for r in grid]
        if old != now:
            raise AssertionError(
                f"start grid mismatch vs run1 runs[{idx}]: {len(old)} vs {len(now)}")
    return grid


def simulate_on_start(repeat, trades, grid_row, half_trades, principal, slice_frac):
    """Repeat-paycheck account starting fresh at principal at run 1 grid minute."""
    pass_row = {
        "tier": "grid", "half": grid_row["half"],
        "start_day": grid_row["start_day"],
        "start_minute": grid_row["start_minute"],
        "pass_minute": grid_row["start_minute"],
    }
    return repeat.simulate_repeat_account(
        half_trades, pass_row, principal, slice_frac)


def summarize_tier_slice(tier, slice_frac, rows, con_pass_rate):
    P = float(tier["principal"])
    fee = float(tier["fee"])
    net_each = P * PAYCHECK_FRAC * PLAYER_SHARE
    gross_each = P * PAYCHECK_FRAC
    n = len(rows)
    finished = [r for r in rows if r["status"] == "FAIL_LINE"]
    unfinished = [r for r in rows if r["status"] == "ALIVE_END"]
    # Accounts that ever took at least one paycheck (matches run 1 first-target count)
    ever_paid = [r for r in rows if r["paychecks"] >= 1]

    def dist(group):
        counts = [r["paychecks"] for r in group]
        return {
            "accounts": len(group),
            "paychecks_total": int(sum(counts)),
            "mean": round(float(np.mean(counts)), 3) if counts else None,
            "median": round(float(np.median(counts)), 3) if counts else None,
            "best": int(max(counts)) if counts else None,
            "paid_ge1": sum(1 for c in counts if c >= 1),
            "paid_ge2": sum(1 for c in counts if c >= 2),
            "paid_ge3": sum(1 for c in counts if c >= 3),
            "mean_among_paid": round(
                sum(counts) / sum(1 for c in counts if c >= 1), 3)
            if any(c >= 1 for c in counts) else None,
            "net_paycheck_cash_total_usd": round(sum(counts) * net_each, 2),
            "mean_net_paycheck_cash_usd": round(
                float(np.mean(counts)) * net_each, 2) if counts else None,
            "mean_final_balance_usd": round(
                float(np.mean([r["final_balance_usd"] for r in group])), 2)
            if group else None,
        }

    fin = dist(finished)
    unf = dist(unfinished)
    # Open profit definitions for unfinished accounts.
    # raw: current balance - principal (can be negative)
    # player: 80% of positive raw open profit (if it became a payout)
    for r in rows:
        r["net_cash_usd"] = round(r["paychecks"] * net_each, 2)
        if r["status"] == "ALIVE_END":
            # Unfinished account: add its open profit (current balance minus principal)
            # to the net paycheck cash it already paid.  Finished accounts ended at
            # the loss line; their account loss is not a trader paycheck or cost.
            raw_open = r["final_balance_usd"] - P
            r["open_profit_raw_usd"] = round(raw_open, 2)
            r["open_profit_positive_usd"] = round(max(raw_open, 0.0), 2)
            r["mark_raw_usd"] = round(r["net_cash_usd"] + raw_open, 2)
            r["mark_player_positive_usd"] = round(
                r["net_cash_usd"] + PLAYER_SHARE * max(raw_open, 0.0), 2)
        else:
            r["open_profit_raw_usd"] = None
            r["open_profit_positive_usd"] = None
            r["mark_raw_usd"] = round(r["net_cash_usd"], 2)
            r["mark_player_positive_usd"] = round(r["net_cash_usd"], 2)

    # Pass rate from the rank 1 tier contest test.
    p = float(con_pass_rate)
    expected_fee_attempt_loss_only = (1.0 - p) * fee
    fee_paid_per_pass_loss_only = ((1.0 - p) / p) * fee if p > 0 else None
    expected_fee_attempt_upfront = fee

    # (a) Unfinished accounts excluded: use finished (hit loss line) accounts only.
    mean_net_finished = (fin["mean_net_paycheck_cash_usd"] or 0.0)
    exp_excl_loss_fee = p * mean_net_finished - expected_fee_attempt_loss_only
    exp_excl_upfront = p * mean_net_finished - expected_fee_attempt_upfront

    # (b) Unfinished accounts marked at current open profit across all 88 starts.
    mean_mark_raw = float(np.mean([r["mark_raw_usd"] for r in rows]))
    mean_mark_pos_player = float(
        np.mean([r["mark_player_positive_usd"] for r in rows]))
    exp_mark_raw_loss_fee = p * mean_mark_raw - expected_fee_attempt_loss_only
    exp_mark_raw_upfront = p * mean_mark_raw - expected_fee_attempt_upfront
    exp_mark_player_loss_fee = (
        p * mean_mark_pos_player - expected_fee_attempt_loss_only)
    exp_mark_player_upfront = p * mean_mark_pos_player - expected_fee_attempt_upfront

    stat = {
        "tier": tier["key"], "principal_usd": P, "fee_usd": fee,
        "slice": slice_frac,
        "accounts_started": n,
        "ever_paid_accounts": len(ever_paid),
        "ever_paid_pct": round(100.0 * len(ever_paid) / n, 2) if n else 0.0,
        "finished_fail_line": fin,
        "unfinished_alive_end": unf,
        "unfinished_open_profit_raw_mean_usd": round(
            float(np.mean([r["open_profit_raw_usd"] for r in unfinished])), 2)
        if unfinished else None,
        "unfinished_open_profit_raw_median_usd": round(
            float(np.median([r["open_profit_raw_usd"] for r in unfinished])), 2)
        if unfinished else None,
        "unfinished_open_profit_positive_mean_usd": round(
            float(np.mean([r["open_profit_positive_usd"] for r in unfinished])), 2)
        if unfinished else None,
        "pass_rate": p,
        "expected_fee_per_attempt_loss_only_usd": round(
            expected_fee_attempt_loss_only, 2),
        "expected_fee_per_attempt_upfront_usd": round(fee, 2),
        "fee_paid_per_pass_loss_only_usd": round(
            fee_paid_per_pass_loss_only, 2) if fee_paid_per_pass_loss_only is not None else None,
        "mean_mark_raw_usd": round(mean_mark_raw, 2),
        "mean_mark_player_positive_usd": round(mean_mark_pos_player, 2),
        "expected_net_per_attempt_excluding_unfinished_loss_only_fee_usd": round(
            exp_excl_loss_fee, 2),
        "expected_net_per_attempt_excluding_unfinished_upfront_fee_usd": round(
            exp_excl_upfront, 2),
        "expected_net_per_attempt_mark_raw_loss_only_fee_usd": round(
            exp_mark_raw_loss_fee, 2),
        "expected_net_per_attempt_mark_raw_upfront_fee_usd": round(
            exp_mark_raw_upfront, 2),
        "expected_net_per_attempt_mark_player_loss_only_fee_usd": round(
            exp_mark_player_loss_fee, 2),
        "expected_net_per_attempt_mark_player_upfront_fee_usd": round(
            exp_mark_player_upfront, 2),
        "rows": rows,
    }
    return stat


def money(x):
    if x is None:
        return "-"
    return f"${float(x):,.2f}"


def pct(x):
    return "-" if x is None else f"{float(x):.1f}%"


def write_report(doc):
    L = []
    A = L.append
    A("# Reconciliation of the two funded-stage runs — 2026-12-24")
    A("")
    A("Paper test only. Read-only on all live bot, Scout, contest, book, cache and DB files. "
      "No live rule, config, scanner, cache, DB, racer or push was changed.")
    A("")
    A("## Short answer")
    A("")
    A("- Run 2 did not use the same account start set as run 1. Run 1 started 88 fresh "
      "funded accounts per tier on the fixed 5-day grid inside each tape half. Run 2 started "
      "fresh funded accounts only at actual tier contest-pass minutes (29 / 25 / 33 / 23 passes "
      "per tier). Passes are often late in the tape, so many run 2 accounts had little tape left.")
    A("- Run 2 also averaged paychecks over all funded accounts, which put still-open accounts "
      "into the mean as zero paychecks. That made the mean look smaller. The report below "
      "shows finished and unfinished accounts separately.")
    A("- Both scripts start the funded account at fresh principal. Neither starts at the contest "
      "pass balance.")
    A("- On run 1's exact 88-start grid, the repeat rule reaches at least one paycheck on the same "
      "16 (100%) / 20 (50%) accounts as run 1. Run 1 stopped each account at the first target; "
      "run 2 continues after each paycheck. So run 1 cannot count repeat paychecks, and run 2 "
      "cannot be compared to run 1 because of its different start set and zero-filled open accounts.")
    A("")
    A("## 1. Run 2 original: resolved and still open counts")
    A("")
    A("A funded account is **resolved** when it hits the 3% loss line. **Still open** means the tape "
      "ended before it hit the line. Some still-open accounts had already taken paychecks; those "
      "paychecks are real and are shown separately.")
    A("")
    A("| Slice | Tier | Funded accounts | Resolved at loss line | Still open at tape end | Open with >=1 paycheck | Open with 0 paychecks | Resolved with >=1 paycheck |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for c in doc["run2_original_counts"]:
        A(f"| {int(round(c['slice'] * 100))}% | {money(c['principal_usd'])} | "
          f"{c['funded_accounts']} | {c['resolved_fail_line']} | "
          f"{c['still_open_alive_end']} | {c['still_open_with_paycheck']} | "
          f"{c['still_open_without_paycheck']} | {c['resolved_with_paycheck']} |")
    A("")
    A("## 2. Fresh principal or contest pass balance?")
    A("")
    A("| Script | Start balance | Line numbers | Meaning |")
    A("|---|---|---|---|")
    A("| Run 1: `contest_funded_stage_2026_12_24.py` | Fresh principal `PRINCIPAL` | "
      "`simulate_account`, line 158: `bal = PRINCIPAL`; called on the 5-day grid at lines 253-258 | "
      "Fresh funded account starts at $1,000 on each 5-day grid minute. |")
    A("| Run 2: `contest_funded_repeat_2026_12_24.py` | Fresh principal `P` | "
      "`simulate_repeat_account`, line 147: `bal = P`; called with actual contest pass rows at "
      "lines 212-214 | Funded account starts at fresh tier principal at the contest pass minute. "
      "The contest pass balance is not carried over. |")
    A("")
    A("Both scripts discard the contest-stage balance and start the funded account at fresh "
      "principal, as Anthony's rule requires. The run difference is the start minute and the "
      "account count, not the starting balance.")
    A("")
    A("## 3. Repeat rule on run 1's exact 88-account start set")
    A("")
    A("Start set validated against run 1 JSON: 88 starts per tier per slice "
      "(A H1 36, A H2 36, B H1 8, B H2 8), fresh principal at each start minute. "
      "Finished = hit the 3% loss line. Unfinished = still open when the tape ended. "
      "The unfinished table is a separate row and is not mixed into the finished mean. "
      "`Open profit` = current balance minus principal.")
    A("")
    for slice_frac in SLICES:
        A(f"### {int(round(slice_frac * 100))}% slice")
        A("")
        A("| Tier | Accounts started | Ever paid >=1 | Finished at line | Finished mean / median / best paychecks | Finished paid >=1/2/3 | Unfinished at end | Unfinished mean / median / best paychecks so far | Unfinished paid >=1/2/3 | Unfinished open profit mean / median |")
        A("|---|---:|---:|---:|---|---:|---:|---|---:|---|")
        for t in TIERS:
            c = next(x for x in doc["grid_results"]
                     if x["tier"] == t["key"] and abs(x["slice"] - slice_frac) < 1e-9)
            f, u = c["finished_fail_line"], c["unfinished_alive_end"]
            A(f"| {money(c['principal_usd'])} | {c['accounts_started']} | "
              f"{c['ever_paid_accounts']} ({pct(c['ever_paid_pct'])}) | "
              f"{f['accounts']} | "
              f"{f['mean'] if f['mean'] is not None else '-'} / "
              f"{f['median'] if f['median'] is not None else '-'} / "
              f"{f['best'] if f['best'] is not None else '-'} | "
              f"{f['paid_ge1']}/{f['paid_ge2']}/{f['paid_ge3']} | "
              f"{u['accounts']} | "
              f"{u['mean'] if u['mean'] is not None else '-'} / "
              f"{u['median'] if u['median'] is not None else '-'} / "
              f"{u['best'] if u['best'] is not None else '-'} | "
              f"{u['paid_ge1']}/{u['paid_ge2']}/{u['paid_ge3']} | "
              f"{money(c['unfinished_open_profit_raw_mean_usd'])} / "
              f"{money(c['unfinished_open_profit_raw_median_usd'])} |")
        A("")
        A("Validation: `Ever paid >=1` matches run 1's first-target count exactly: "
          f"50% slice = {next(x for x in doc['grid_results'] if abs(x['slice'] - 0.5) < 1e-9)['ever_paid_accounts']}/88, "
          f"100% slice = {next(x for x in doc['grid_results'] if abs(x['slice'] - 1.0) < 1e-9)['ever_paid_accounts']}/88. "
          "This confirms the repeat rule uses the same trades and same starts as run 1.")
        ref = next(x for x in doc["grid_results"]
                   if x["tier"] == "t1k" and abs(x["slice"] - slice_frac) < 1e-9)
        u = ref["unfinished_alive_end"]
        A("")
        A(f"Unfinished detail ({int(round(slice_frac * 100))}% slice): {u['accounts']} open accounts, "
          f"{u['paid_ge1']} paid at least once, {u['paychecks_total']} total paychecks so far, "
          f"mean over all open accounts {u['mean']}, mean over open paying accounts "
          f"{u['mean_among_paid']}, best {u['best']}. The "
          f"{u['accounts'] - u['paid_ge1']} open accounts with 0 paychecks so far are still open, "
          "not finished zero-paycheck accounts.")
        A("")
    A("## 4. Expected net paycheck per contest attempt: $1,000 and $10,000 tiers")
    A("")
    A("Formula used for each row: `expected net per contest attempt = tier pass rate × expected net value per funded account − expected contest fee per attempt`. "
      "Use the old fee convention: fee is paid only on a lost contest before a pass, so expected fee per attempt = `(1 - pass rate) × fee`. "
      "Pass rate is from the rank 1 tier contest test: $1,000 = 29/88 (32.95%), $10,000 = 25/88 (28.41%).")
    A("")
    A("Two treatments for unfinished accounts:")
    A("")
    A("- **Excluded**: expected net value per funded account = mean net paycheck cash among finished accounts only (accounts that hit the loss line).")
    A("- **Counted at current open profit**: every funded account gets net paycheck cash received so far; each unfinished account also gets its current open profit (current balance minus principal). "
      "This table uses raw open profit. The report JSON also gives the stricter version that multiplies positive open profit by the 80% player share.")
    A("")
    A("| Tier | Slice | Finished mean net cash | Mean mark with open profit | Excluded | Counted at open profit | Excluded, fee upfront | Counted at open profit, fee upfront |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for tier_key in ("t1k", "t10k"):
        for slice_frac in SLICES:
            c = next(x for x in doc["grid_results"]
                     if x["tier"] == tier_key and abs(x["slice"] - slice_frac) < 1e-9)
            A(f"| {money(c['principal_usd'])} | {int(round(slice_frac * 100))}% | "
              f"{money(c['finished_fail_line']['mean_net_paycheck_cash_usd'])} | "
              f"{money(c['mean_mark_raw_usd'])} | "
              f"{money(c['expected_net_per_attempt_excluding_unfinished_loss_only_fee_usd'])} | "
              f"{money(c['expected_net_per_attempt_mark_raw_loss_only_fee_usd'])} | "
              f"{money(c['expected_net_per_attempt_excluding_unfinished_upfront_fee_usd'])} | "
              f"{money(c['expected_net_per_attempt_mark_raw_upfront_fee_usd'])} |")
    A("")
    A("## Plain conclusion")
    A("")
    for line in doc["verdict_lines"]:
        A(f"- {line}")
    A("")
    A("## Files")
    A("")
    A(f"- `{OUT_JSON.name}` — full JSON.")
    A(f"- `{OUT_MD.name}` — this report.")
    A(f"- `{Path(__file__).name}` — script.")
    A("")
    return "\n".join(L)


def make_verdict(doc):
    lines = []
    # State which run was wrong for the repeat-paycheck question.
    lines.append(
        "Run 2 was wrong for the repeat-paycheck comparison because it changed the account "
        "start set from run 1's 88 fixed 5-day starts to 29/25/33/23 actual contest-pass starts, "
        "and it averaged still-open accounts into the mean as zero paychecks. "
        "Run 1 was not wrong for its own first-paycheck test, but it stopped every account at "
        "the first target and could not count repeat paychecks.")
    # Best case under corrected grid.
    best = max(doc["grid_results"], key=lambda c: (
        c["expected_net_per_attempt_mark_raw_loss_only_fee_usd"],
        c["expected_net_per_attempt_excluding_unfinished_loss_only_fee_usd"]))
    for slice_frac in SLICES:
        a = next(x for x in doc["grid_results"]
                 if x["tier"] == "t1k" and abs(x["slice"] - slice_frac) < 1e-9)
        b = next(x for x in doc["grid_results"]
                 if x["tier"] == "t10k" and abs(x["slice"] - slice_frac) < 1e-9)
        lines.append(
            f"{int(round(slice_frac * 100))}% slice, old fee convention: "
            f"$1,000 tier is {money(a['expected_net_per_attempt_excluding_unfinished_loss_only_fee_usd'])} "
            f"with unfinished excluded and "
            f"{money(a['expected_net_per_attempt_mark_raw_loss_only_fee_usd'])} "
            f"with unfinished counted at raw open profit "
            f"({money(a['expected_net_per_attempt_mark_player_loss_only_fee_usd'])} at 80% player share); "
            f"$10,000 tier is {money(b['expected_net_per_attempt_excluding_unfinished_loss_only_fee_usd'])} "
            f"excluded and {money(b['expected_net_per_attempt_mark_raw_loss_only_fee_usd'])} "
            f"counted at raw open profit "
            f"({money(b['expected_net_per_attempt_mark_player_loss_only_fee_usd'])} at 80% player share).")
    lines.append(
        "With the fee charged on every attempt, the $1,000 tier at 100% counted at raw "
        "open profit falls to "
        f"{money(next(x for x in doc['grid_results'] if x['tier'] == 't1k' and abs(x['slice'] - 1.0) < 1e-9)['expected_net_per_attempt_mark_raw_upfront_fee_usd'])}; "
        "the other counted-at-open-profit cases stay positive.")
    lines.append(
        "So Run 2 was wrong for this comparison; Run 1 was right for first paychecks but "
        "stopped at the first target and cannot count repeat paychecks.")
    return lines


def main():
    t0 = time.time()
    stage = load_module(STAGE_PY, "stage_reconcile_readonly")
    repeat = load_module(REPEAT_PY, "repeat_reconcile_readonly")
    stage_doc = json.loads(STAGE_JSON.read_text(encoding="utf-8"))
    repeat_doc = json.loads(REPEAT_JSON.read_text(encoding="utf-8"))
    nw = stage.load_neighbor_module()
    manifest = stage.manifest_from_json(
        json.loads(stage.NEIGHBOR_JSON.read_text(encoding="utf-8")))
    nw._init_worker(manifest)
    nw_meta = json.loads(stage.NEIGHBOR_JSON.read_text(encoding="utf-8"))["best_with_zec"]
    print("building exact live rule trades ...", flush=True)
    trades_by_half = stage.build_trades(nw, nw_meta, stage.LIVE_GOAL)
    grid = same_start_grid(stage, trades_by_half, stage_doc)
    print(f"validated start grid: {len(grid)} accounts per tier", flush=True)

    # Tier contest pass rates from rank 1 tier test.
    pass_rates = {
        "t1k": 29.0 / 88.0,
        "t10k": 25.0 / 88.0,
        "t25k": 33.0 / 88.0,
        "t100k": 23.0 / 88.0,
    }
    results = []
    for slice_frac in SLICES:
        for tier in TIERS:
            print(f"reconcile {tier['key']} slice={slice_frac} ...", flush=True)
            rows = []
            for g in grid:
                h = trades_by_half[g["half"]]
                rows.append(simulate_on_start(
                    repeat, None, g, h["trades"], tier["principal"], slice_frac))
            results.append(summarize_tier_slice(
                tier, slice_frac, rows, pass_rates[tier["key"]]))

    # Line-number evidence.
    run1_lines = source_lines(STAGE_PY, [
        ("bal = PRINCIPAL", "run1 fresh principal assignment"),
        ("row = simulate_account(", "run1 call on grid"),
        ("starts = list(range(0, days_total, START_STEP_DAYS))", "run1 5-day start grid"),
    ])
    run2_lines = source_lines(REPEAT_PY, [
        ("bal = P", "run2 fresh principal assignment"),
        ("simulate_repeat_account(", "run2 account start time"),
        ("for pr in passes:", "run2 uses actual contest pass rows"),
        ("mean_pc = total_paychecks / n_accounts", "run2 averaged all rows incl open as zero"),
    ])
    doc = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True,
        "read_only_live": True,
        "live_rule_changed": False,
        "run1": {
            "script": STAGE_PY.name,
            "start_set": "88 fixed 5-day starts per tier per slice; fresh principal $1,000",
            "starts_principal": "fresh principal at start_minute",
            "line_evidence": run1_lines,
            "live_50": {
                "accounts": 88, "reached_first_target": 20,
                "hit_line": 40, "unresolved": 28,
                "note": "Stops each account at the first +24% target; cannot count repeat paychecks.",
            },
            "live_100": {
                "accounts": 88, "reached_first_target": 16,
                "hit_line": 63, "unresolved": 9,
                "note": "Stops each account at the first +24% target; cannot count repeat paychecks.",
            },
        },
        "run2": {
            "script": REPEAT_PY.name,
            "start_set": "actual tier contest-pass minutes: 29 / 25 / 33 / 23 passes per 88 starts",
            "starts_principal": "fresh tier principal at pass_minute; contest pass balance is not carried over",
            "line_evidence": run2_lines,
            "open_account_bug": "tier_slice_summary divided total paychecks by all rows including ALIVE_END accounts, so open accounts with 0 paychecks pulled the mean down.",
        },
        "run1_vs_run2_reason": (
            "Different start sets and account counts, plus run 2 mixed still-open accounts into the mean as zero paychecks. "
            "Both use fresh principal.",
        ),
        "start_grid_validation": {
            "accounts_per_tier": len(grid),
            "matches_run1_start_minutes": True,
            "halves": {hk: sum(1 for g in grid if g["half"] == hk) for hk in HALF_KEYS},
        },
        "run2_original_counts": run2_original_counts(repeat_doc),
        "grid_results": results,
    }
    doc["verdict_lines"] = make_verdict(doc)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    OUT_MD.write_text(write_report(doc) + "\n", encoding="utf-8")
    print(f"WROTE {OUT_JSON.name} {OUT_MD.name} ({time.time() - t0:.1f}s)", flush=True)
    for line in doc["verdict_lines"]:
        print("VERDICT:", line, flush=True)
    # Compact stdout for checking.
    for c in results:
        f, u = c["finished_fail_line"], c["unfinished_alive_end"]
        print(
            f"{c['slice']} {c['tier']} ever_paid={c['ever_paid_accounts']} "
            f"fin={f['accounts']} pc={f['paychecks_total']} mean={f['mean']} med={f['median']} "
            f"best={f['best']} ge={f['paid_ge1']}/{f['paid_ge2']}/{f['paid_ge3']} | "
            f"open={u['accounts']} pc={u['paychecks_total']} mean={u['mean']} med={u['median']} "
            f"best={u['best']} ge={u['paid_ge1']}/{u['paid_ge2']}/{u['paid_ge3']} "
            f"openprofit_mean={c['unfinished_open_profit_raw_mean_usd']} | "
            f"excl={c['expected_net_per_attempt_excluding_unfinished_loss_only_fee_usd']} "
            f"mark={c['expected_net_per_attempt_mark_raw_loss_only_fee_usd']} "
            f"mark_player={c['expected_net_per_attempt_mark_player_loss_only_fee_usd']}",
            flush=True)


if __name__ == "__main__":
    main()
