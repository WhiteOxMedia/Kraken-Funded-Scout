"""Repeat-paycheck funded-stage test of the rank 1 live contest rule (2026-12-24).

Paper only, read-only on live state.  Uses the same tape, exact live rule and
honest exit engine as the rank 1 search and the funded-stage test.

Full lifecycle:
  * Contest stage for each tier ($1k, $10k, $25k, $100k): same 5-day start
    grid in both tapes and both halves (88 starts/tier), pass at +12% of tier
    start before -3% loss line, same depth cap as the tier test.  Pass rows
    give the actual funded-account start minute on the tape.
  * Funded stage starts fresh at principal at each actual contest pass minute.
  * Loss line is fixed at 3% under principal ($0.97 * P) for the whole life.
  * Each time the balance reaches principal + 24% ($1.24 * P), take a gross
    paycheck of 12% of principal ($0.12 * P), deduct it from the account,
    keep the rest, and aim at $1.24 * P again.  Player keeps 80% of each
    paycheck.  Stop counting when the balance hits the loss line.
  * Position size = slice of current balance per trade (100% or 50%).
    No depth cap is applied in the funded slice stage.
  * Fees: tier challenge fees $20 / $90 / $250 / $1,000.  The first contest
    is treated as already running; fee is paid for each lost contest before
    a pass, so fee paid per pass = ((1 - pass_rate) / pass_rate) * fee.
  * Paycheck counts are accumulated over the whole funded account life until
    the loss line or the end of the tape.

Usage: python contest_funded_repeat_2026_12_24.py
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
NEIGHBOR_JSON = ROOT / "contest_winner_neighborhood_search_2026_12_24.json"
OUT_JSON = ROOT / "contest_funded_repeat_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_FUNDED_REPEAT_2026_12_24.md"

PRINCIPAL = 1000.0
TARGET_MULT = 1.24
FLOOR_MULT = 0.97
PAYCHECK_FRAC = 0.12
PLAYER_SHARE = 0.80
CONTEST_TARGET_MULT = 1.12
CONTEST_FLOOR_MULT = 0.97
SLICES = (0.50, 1.00)

TIERS = [
    {"key": "t1k", "principal": 1000.0, "fee": 20.0},
    {"key": "t10k", "principal": 10000.0, "fee": 90.0},
    {"key": "t25k", "principal": 25000.0, "fee": 250.0},
    {"key": "t100k", "principal": 100000.0, "fee": 1000.0},
]
HALF_KEYS = ("A_H1", "A_H2", "B_H1", "B_H2")
EPS = 1e-9
START_STEP_DAYS = 5


def load_stage_module():
    spec = importlib.util.spec_from_file_location(
        "funded_stage_repeat_readonly", str(STAGE_PY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def find_contest_passes(stage, trades_by_half, tier, depth_by_coin):
    """Reproduce the rank 1 tier contest pass rows with actual pass minutes."""
    P = float(tier["principal"])
    target = P * CONTEST_TARGET_MULT
    floor = P * CONTEST_FLOOR_MULT
    passes = []
    run = 0
    floor_hits = 0
    no_target = 0
    for hk in HALF_KEYS:
        h = trades_by_half[hk]
        lo, hi = int(h["lo"]), int(h["hi"])
        trs = h["trades"]
        entries = np.array([int(tr["entry_minute"]) for tr in trs], dtype=np.int64)
        pnl = np.array([
            min(P, float(depth_by_coin[tr["coin"]]["depth_usd"])) * float(tr["net_frac"])
            for tr in trs], dtype=np.float64)
        worst = np.array([
            min(P, float(depth_by_coin[tr["coin"]]["depth_usd"])) * float(tr["worst_frac"])
            for tr in trs], dtype=np.float64)
        days_total = int((hi - lo) // 1440)
        for s in range(0, days_total, START_STEP_DAYS):
            run += 1
            sm = lo + int(s) * 1440
            i0 = int(np.searchsorted(entries, sm, side="left")) if len(entries) else 0
            if i0 >= len(entries):
                no_target += 1
                continue
            cum = 0.0
            hit = None
            for k in range(i0, len(entries)):
                worst_mark = P + cum + worst[k]
                cum_after = cum + pnl[k]
                bal_after = P + cum_after
                if worst_mark <= floor + EPS or bal_after <= floor + EPS:
                    hit = ("floor", k, sm)
                    break
                if bal_after >= target - EPS:
                    hit = ("pass", k, sm)
                    break
                cum = cum_after
            if hit is None:
                no_target += 1
                continue
            kind, k, start_m = hit
            if kind == "floor":
                floor_hits += 1
                continue
            tr = trs[k]
            passes.append({
                "tier": tier["key"], "half": hk,
                "start_day": int(s), "start_minute": int(start_m),
                "pass_minute": int(tr["exit_minute"]),
                "days_to_pass": round(
                    (int(tr["exit_minute"]) - int(start_m)) / 1440.0, 4),
            })
    return passes, {
        "contests_started": run,
        "passes": len(passes),
        "floor_hits": floor_hits,
        "no_target": no_target,
        "pass_rate_pct": round(100.0 * len(passes) / run, 2) if run else 0.0,
        "median_days_to_pass": round(float(np.median(
            [p["days_to_pass"] for p in passes])), 4) if passes else None,
    }


def simulate_repeat_account(trades, pass_row, principal, slice_frac):
    """One funded account from contest pass minute until loss line or tape end."""
    P = float(principal)
    target = P * TARGET_MULT
    floor = P * FLOOR_MULT
    gross_paycheck = P * PAYCHECK_FRAC
    net_paycheck = gross_paycheck * PLAYER_SHARE
    start_m = int(pass_row["pass_minute"])
    contest_start_m = int(pass_row["start_minute"])
    bal = P
    paychecks = []
    status = "ALIVE_END"
    resolved_minute = None
    peak = P
    n_trades = 0
    for tr in trades:
        entry_m = int(tr["entry_minute"])
        if entry_m < start_m:
            continue
        notional = float(slice_frac) * bal
        if notional <= 0:
            break
        worst_mark = bal + notional * float(tr["worst_frac"])
        peak = max(peak, bal)
        if worst_mark <= floor + EPS:
            status = "FAIL_LINE"
            resolved_minute = int(tr.get("worst_minute") or entry_m)
            bal = float(worst_mark)
            n_trades += 1
            break
        bal_after = bal + notional * float(tr["net_frac"])
        n_trades += 1
        if bal_after <= floor + EPS:
            status = "FAIL_LINE"
            resolved_minute = int(tr["exit_minute"])
            bal = float(bal_after)
            break
        bal = float(bal_after)
        peak = max(peak, bal)
        while bal >= target - EPS:
            paychecks.append(int(tr["exit_minute"]))
            bal -= gross_paycheck
    if resolved_minute is None:
        resolved_minute = int(trades[-1]["exit_minute"]) if trades else start_m
    first_m = paychecks[0] if paychecks else None
    last_m = paychecks[-1] if paychecks else None
    return {
        "tier": pass_row["tier"], "half": pass_row["half"],
        "start_day": int(pass_row["start_day"]),
        "contest_start_minute": contest_start_m,
        "pass_minute": start_m,
        "status": status,
        "paychecks": len(paychecks),
        "paycheck_minutes": paychecks,
        "gross_paycheck_usd": round(gross_paycheck, 2),
        "net_paycheck_usd": round(net_paycheck, 2),
        "net_total_usd": round(len(paychecks) * net_paycheck, 2),
        "final_balance_usd": round(float(bal), 2),
        "peak_balance_usd": round(float(peak), 2),
        "resolved_minute": int(resolved_minute),
        "trades": int(n_trades),
        "days_to_first_paycheck": (
            round((first_m - contest_start_m) / 1440.0, 4)
            if first_m is not None else None),
        "days_to_last_paycheck": (
            round((last_m - contest_start_m) / 1440.0, 4)
            if last_m is not None else None),
    }


def tier_slice_summary(stage, tier, slice_frac, passes, trades_by_half):
    P = float(tier["principal"])
    fee = float(tier["fee"])
    rows = []
    for pr in passes:
        trs = trades_by_half[pr["half"]]["trades"]
        rows.append(simulate_repeat_account(trs, pr, P, slice_frac))
    n_accounts = len(rows)
    counts = [r["paychecks"] for r in rows]
    total_paychecks = int(sum(counts))
    mean_pc = total_paychecks / n_accounts if n_accounts else 0.0
    median_pc = float(np.median(counts)) if counts else 0.0
    best_pc = int(max(counts)) if counts else 0
    ge1 = sum(1 for c in counts if c >= 1)
    ge2 = sum(1 for c in counts if c >= 2)
    ge3 = sum(1 for c in counts if c >= 3)
    gross_each = P * PAYCHECK_FRAC
    net_each = gross_each * PLAYER_SHARE
    expected_net_pc_per_funded = mean_pc * net_each
    contests_started = 88
    n_passes = len(passes)
    p = n_passes / contests_started if contests_started else 0.0
    fee_per_attempt = fee
    expected_fee_per_attempt = (1.0 - p) * fee
    contests_per_pass = (1.0 / p) if p > 0 else None
    fee_paid_per_pass = ((1.0 - p) / p) * fee if p > 0 else None
    fee_paid_per_pass_incl_first = fee / p if p > 0 else None
    expected_net_per_funded_after_fees = (
        expected_net_pc_per_funded - fee_paid_per_pass
        if fee_paid_per_pass is not None else None)
    expected_net_per_attempt = (
        p * expected_net_pc_per_funded - expected_fee_per_attempt)
    expected_net_per_attempt_incl_first = (
        p * expected_net_pc_per_funded - fee)
    first_days = [r["days_to_first_paycheck"] for r in rows
                  if r["days_to_first_paycheck"] is not None]
    last_days = [r["days_to_last_paycheck"] for r in rows
                 if r["days_to_last_paycheck"] is not None]
    stat = {
        "tier": tier["key"],
        "principal_usd": P,
        "fee_usd": fee,
        "slice": slice_frac,
        "contests_started": contests_started,
        "passes": n_passes,
        "pass_rate_pct": round(100.0 * p, 2),
        "contests_per_pass": round(contests_per_pass, 3) if contests_per_pass is not None else None,
        "fee_per_attempt_usd": round(fee_per_attempt, 2),
        "expected_fee_per_attempt_usd": round(expected_fee_per_attempt, 2),
        "fee_paid_per_pass_usd": round(fee_paid_per_pass, 2) if fee_paid_per_pass is not None else None,
        "fee_paid_per_pass_incl_first_usd": round(fee_paid_per_pass_incl_first, 2) if fee_paid_per_pass_incl_first is not None else None,
        "funded_accounts": n_accounts,
        "paychecks_total": total_paychecks,
        "paychecks_mean": round(mean_pc, 3),
        "paychecks_median": round(median_pc, 3),
        "paychecks_best": best_pc,
        "accounts_paid_ge1": ge1,
        "accounts_paid_ge2": ge2,
        "accounts_paid_ge3": ge3,
        "gross_paycheck_each_usd": round(gross_each, 2),
        "net_paycheck_each_usd": round(net_each, 2),
        "expected_net_paycheck_per_funded_account_usd": round(expected_net_pc_per_funded, 2),
        "expected_net_per_funded_account_after_fees_usd": round(expected_net_per_funded_after_fees, 2) if expected_net_per_funded_after_fees is not None else None,
        "expected_net_per_contest_attempt_usd": round(expected_net_per_attempt, 2),
        "expected_net_per_contest_attempt_if_fee_upfront_usd": round(expected_net_per_attempt_incl_first, 2),
        "above_water_fee_on_loss": bool(expected_net_per_attempt > 0),
        "above_water_fee_upfront": bool(expected_net_per_attempt_incl_first > 0),
        "median_days_to_first_paycheck": round(float(np.median(first_days)), 3) if first_days else None,
        "median_days_to_last_paycheck": round(float(np.median(last_days)), 3) if last_days else None,
        "accounts_with_paycheck": len(first_days),
        "rows": rows,
    }
    return stat


def money(x):
    return "-" if x is None else f"${float(x):,.2f}"


def pct(x, nd=1):
    return "-" if x is None else f"{float(x):.{nd}f}%"


def write_report(doc):
    L = []
    A = L.append
    A("# Repeat-paycheck funded test of the rank 1 live rule — 2026-12-24")
    A("")
    A("Paper test only. Read-only on all live bot, Scout, contest, book, cache and DB files. "
      "No live rule, config, fee, scanner, cache, DB, racer or push was changed.")
    A("")
    A("## Rule and repeat-paycheck shape")
    A("")
    A(f"- Rule: exact live rule — momentum >= 2.601% over 24m; price above 1h average; "
      f"5m trend down; spread <= 2.50%; all hours UTC; cooldown 14m; stop -2.671%; "
      f"hold 1127m; goal +3.022%; 0.08% round-trip cost; one position; entry at signal close.")
    A(f"- Funded account: starts fresh at tier principal ($1k, $10k, $25k, $100k); "
      f"loss line fixed at 3% under principal ($0.97 * principal) for the whole life; "
      f"each time balance reaches principal + 24% ($1.24 * principal), take a gross paycheck "
      f"of 12% of principal, deduct it from the account, and aim at $1.24 * principal again. "
      f"Player keeps 80% of each paycheck. Counting stops at the loss line.")
    A(f"- Funded position size = slice of current balance per trade: 50% or 100%. "
      f"No depth cap is applied in this funded slice stage.")
    A(f"- Contest stage: same tier test — 88 starts per tier (every 5th day inside each tape half), "
      f"pass at +12% of tier start before -3% loss line, contest size = min(tier start, measured 5-minute depth). "
      f"Each pass starts a fresh funded account at its actual pass minute on the same tape.")
    A(f"- Fees: $20 / $1,000, $90 / $10,000, $250 / $25,000, $1,000 / $100,000. "
      f"Fee is paid only on a lost contest before a pass; fee paid per pass = ((1 - pass rate) / pass rate) * fee. "
      f"The first contest is treated as already running.")
    A(f"- Data: newest settled minute {doc['data']['t_end_utc']} UTC. "
      f"Tape A = 13-coin whole-year tape; Tape B = newest 15-coin tape; both split into H1/H2 halves.")
    A("")
    A("## Validation")
    A("")
    A(f"- Exact live rule trade counts match the rank 1 search: A H1 {doc['validation']['A_H1']['trades']}, "
      f"A H2 {doc['validation']['A_H2']['trades']}, B H1 {doc['validation']['B_H1']['trades']}, "
      f"B H2 {doc['validation']['B_H2']['trades']} trades.")
    A("- Contest pass counts match the rank 1 tier test: " + ", ".join(
        f"{doc['tier_validation'][k]['label']} {doc['tier_validation'][k]['passes']}/"
        f"{doc['tier_validation'][k]['contests_started']} ({pct(doc['tier_validation'][k]['pass_rate_pct'])})"
        for k in ("t1k", "t10k", "t25k", "t100k")) + ".")
    A("")
    A("## How to read the dollar lines")
    A("")
    A("- `Net paycheck per funded account` = mean paychecks per funded account x net paycheck after the 80% share. "
      "Contest fees are not subtracted from this line.")
    A("- `Fee per attempt` = tier challenge fee. `Expected fee per attempt` = lost-attempt share (1 - pass rate) x fee. "
      "`Fee paid per pass (losses only)` = ((1 - pass rate) / pass rate) x fee (old money-model convention: first contest already running). "
      "`Fee paid per pass (every attempt)` = fee / pass rate.")
    A("- `Expected net per contest attempt` = pass rate x net paycheck per funded account - (1 - pass rate) x fee."
      " The stricter all-attempt case is also shown.")
    A("- `Above water` means expected net per contest attempt is positive. "
      "The report also shows the stricter case where the fee is paid on every attempt including a pass.")
    A("")
    for slice_frac in SLICES:
        label = "50% slice" if slice_frac == 0.50 else "100% slice"
        A(f"## {label}")
        A("")
        cases = {c["tier"]: c for c in doc["results"] if abs(c["slice"] - slice_frac) < 1e-9}
        A("### 1. Contest stage and fees")
        A("")
        A("| Tier | Contests started | Passes | Pass rate | Contests per pass | Fee per attempt | Expected fee per attempt | Fee paid per pass (losses only) | Fee paid per pass (every attempt) |")
        A("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for t in TIERS:
            c = cases[t["key"]]
            A(f"| {money(c['principal_usd'])} | {c['contests_started']} | {c['passes']} | "
              f"{pct(c['pass_rate_pct'])} | "
              f"{'-' if c['contests_per_pass'] is None else f'{c['contests_per_pass']:.2f}'} | "
              f"{money(c['fee_per_attempt_usd'])} | {money(c['expected_fee_per_attempt_usd'])} | "
              f"{money(c['fee_paid_per_pass_usd'])} | {money(c['fee_paid_per_pass_incl_first_usd'])} |")
        A("")
        A("### 2. Paychecks per funded account")
        A("")
        A("| Tier | Funded accounts | Mean | Median | Best | Paid >=1 | Paid >=2 | Paid >=3 |")
        A("|---|---:|---:|---:|---:|---:|---:|---:|")
        for t in TIERS:
            c = cases[t["key"]]
            A(f"| {money(c['principal_usd'])} | {c['funded_accounts']} | "
              f"{c['paychecks_mean']:.3f} | {c['paychecks_median']:.3f} | {c['paychecks_best']} | "
              f"{c['accounts_paid_ge1']} | {c['accounts_paid_ge2']} | {c['accounts_paid_ge3']} |")
        A("")
        A("### 3. Dollars per tier")
        A("")
        A("| Tier | Net paycheck each | Net paycheck per funded account | Fee paid per pass | Net per funded account after fees | Expected net per contest attempt | Net per attempt if fee upfront | Above water (fee on loss) | Above water (fee upfront) |")
        A("|---|---:|---:|---:|---:|---:|---:|---|---|")
        for t in TIERS:
            c = cases[t["key"]]
            A(f"| {money(c['principal_usd'])} | {money(c['net_paycheck_each_usd'])} | "
              f"{money(c['expected_net_paycheck_per_funded_account_usd'])} | "
              f"{money(c['fee_paid_per_pass_usd'])} | "
              f"{money(c['expected_net_per_funded_account_after_fees_usd'])} | "
              f"{money(c['expected_net_per_contest_attempt_usd'])} | "
              f"{money(c['expected_net_per_contest_attempt_if_fee_upfront_usd'])} | "
              f"{'YES' if c['above_water_fee_on_loss'] else 'NO'} | "
              f"{'YES' if c['above_water_fee_upfront'] else 'NO'} |")
        A("")
        A("### 4. Days from first contest attempt")
        A("")
        A("| Tier | Accounts with a paycheck | Median days to first paycheck | Median days to last counted paycheck |")
        A("|---|---:|---:|---:|")
        for t in TIERS:
            c = cases[t["key"]]
            A(f"| {money(c['principal_usd'])} | {c['accounts_with_paycheck']} | "
              f"{'-' if c['median_days_to_first_paycheck'] is None else f'{c['median_days_to_first_paycheck']:.2f}'} | "
              f"{'-' if c['median_days_to_last_paycheck'] is None else f'{c['median_days_to_last_paycheck']:.2f}'} |")
        A("")
    A("## Plain verdict")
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
    for slice_frac in SLICES:
        label = "50% slice" if slice_frac == 0.50 else "100% slice"
        cases = {c["tier"]: c for c in doc["results"]
                 if abs(c["slice"] - slice_frac) < 1e-9}
        above = [f"{money(cases[k]['principal_usd'])}" for k in ("t1k", "t10k", "t25k", "t100k")
                 if cases[k]["above_water_fee_on_loss"]]
        below = [f"{money(cases[k]['principal_usd'])}" for k in ("t1k", "t10k", "t25k", "t100k")
                 if not cases[k]["above_water_fee_on_loss"]]
        above_up = [f"{money(cases[k]['principal_usd'])}" for k in ("t1k", "t10k", "t25k", "t100k")
                    if cases[k]["above_water_fee_upfront"]]
        best_slice = max((cases[k] for k in ("t1k", "t10k", "t25k", "t100k")),
                         key=lambda c: c["expected_net_per_contest_attempt_usd"])
        lines.append(
            f"{label}: above water by expected net per contest attempt: "
            f"{', '.join(above) if above else 'none'}; not above water: "
            f"{', '.join(below) if below else 'none'}. "
            f"With the fee charged on every attempt: {', '.join(above_up) if above_up else 'none'}. "
            f"Closest case: {money(best_slice['principal_usd'])} tier, "
            f"net paycheck {money(best_slice['expected_net_paycheck_per_funded_account_usd'])} "
            f"per funded account vs {money(best_slice['fee_paid_per_pass_usd'])} fee paid per pass, "
            f"expected net {money(best_slice['expected_net_per_contest_attempt_usd'])} per contest attempt.")
    best = max(doc["results"], key=lambda c: (
        c["expected_net_per_contest_attempt_usd"],
        c["expected_net_paycheck_per_funded_account_usd"]))
    if best["expected_net_per_contest_attempt_usd"] > 0:
        lines.append(
            f"Plain verdict: repeat paychecks beat the fees at the {money(best['principal_usd'])} tier "
            f"at the {50 if abs(best['slice'] - 0.5) < 1e-9 else 100}% slice "
            f"(expected net {money(best['expected_net_per_contest_attempt_usd'])} per contest attempt).")
    else:
        lines.append(
            "Plain verdict: at no tier and at neither slice do repeat paychecks beat the fees. "
            f"Closest is {money(best['principal_usd'])} at the "
            f"{50 if abs(best['slice'] - 0.5) < 1e-9 else 100}% slice, still negative by "
            f"{money(abs(best['expected_net_per_contest_attempt_usd']))} per contest attempt.")
    return lines


def main():
    t0 = time.time()
    stage = load_stage_module()
    nw = stage.load_neighbor_module()
    doc_search = json.loads(NEIGHBOR_JSON.read_text(encoding="utf-8"))
    nw_meta = doc_search["best_with_zec"]
    manifest = stage.manifest_from_json(doc_search)
    nw._init_worker(manifest)
    print("building exact live rule trades ...", flush=True)
    trades_by_half = stage.build_trades(nw, nw_meta, stage.LIVE_GOAL)
    validation = {}
    for hk in HALF_KEYS:
        hs = nw_meta["halves"][hk]
        got = trades_by_half[hk]["trades"]
        got_mean = round(100.0 * float(np.mean(
            [tr["net_frac"] for tr in got])), 5) if got else 0.0
        if len(got) != int(hs["trades"]):
            raise AssertionError(f"{hk} trade count {len(got)} != {hs['trades']}")
        if abs(got_mean - float(hs["mean_net_pct"])) > 0.001:
            raise AssertionError(f"{hk} mean {got_mean} != {hs['mean_net_pct']}")
        validation[hk] = {"trades": len(got), "mean_net_pct": got_mean}

    tier_validation = {}
    all_passes = {}
    for t in TIERS:
        passes, st = find_contest_passes(
            stage, trades_by_half, t, manifest["depth"])
        src = nw_meta["tiers"][t["key"]]
        if st["passes"] != int(src["contests_passed"]) or st["contests_started"] != int(src["contests_run"]):
            raise AssertionError(
                f"{t['key']} pass mismatch {st} vs search {src['contests_passed']}/{src['contests_run']}")
        if st["median_days_to_pass"] is not None and src["median_days_to_pass"] is not None:
            if abs(st["median_days_to_pass"] - float(src["median_days_to_pass"])) > 0.01:
                raise AssertionError(
                    f"{t['key']} median days mismatch {st['median_days_to_pass']} vs {src['median_days_to_pass']}")
        all_passes[t["key"]] = passes
        tier_validation[t["key"]] = {
            "label": src["label"], "contests_started": st["contests_started"],
            "passes": st["passes"], "pass_rate_pct": st["pass_rate_pct"],
            "median_days_to_pass": st["median_days_to_pass"],
        }
        print(f"tier {t['key']}: {st['passes']}/{st['contests_started']} passes "
              f"({st['pass_rate_pct']}%), median {st['median_days_to_pass']}d", flush=True)

    results = []
    for slice_frac in SLICES:
        for t in TIERS:
            print(f"repeat {t['key']} slice={slice_frac} ...", flush=True)
            stat = tier_slice_summary(
                stage, t, slice_frac, all_passes[t["key"]], trades_by_half)
            results.append(stat)

    data = {}
    for tk in ("A", "B"):
        tm = doc_search["data"]["tapes"][tk]
        data[tk] = {
            "from_utc": tm["t_start_utc"], "to_utc": tm["t_end_utc"],
            "days": tm["days"], "coins": tm["coins"], "halves": tm["halves"],
        }
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    doc = {
        "created_at": now,
        "paper_only": True,
        "read_only_live": True,
        "live_rule_changed": False,
        "rule": {
            "threshold": stage.LIVE_THRESHOLD, "window_min": stage.WINDOW_MIN,
            "avg_1h": "above", "trend_5m": "down", "hours": "all",
            "spread_cap_pct": 2.5, "cooldown_min": stage.LIVE_COOLDOWN,
            "goal": stage.LIVE_GOAL, "stop": stage.LIVE_STOP,
            "hold_min": stage.LIVE_HOLD, "cost_round_trip_pct": 0.08,
        },
        "funded_model": {
            "principal_by_tier": {t["key"]: t["principal"] for t in TIERS},
            "fee_by_tier": {t["key"]: t["fee"] for t in TIERS},
            "loss_line_mult": FLOOR_MULT,
            "target_mult": TARGET_MULT,
            "paycheck_frac_principal": PAYCHECK_FRAC,
            "player_share": PLAYER_SHARE,
            "repeat_rule": "At each balance >= principal + 24%, withdraw 12% of principal; aim again at principal + 24%; stop at loss line.",
            "slices": list(SLICES),
            "start_step_days": START_STEP_DAYS,
            "depth_cap_in_funded_stage": False,
            "fee_model": "Fee paid only on lost contest before pass; first contest treated as already running.",
        },
        "data": {
            "t_end_utc": doc_search["data"]["t_end_utc"],
            "t_end": doc_search["data"]["t_end"], "tapes": data,
        },
        "validation": validation,
        "tier_validation": tier_validation,
        "results": results,
    }
    doc["verdict_lines"] = make_verdict(doc)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    OUT_MD.write_text(write_report(doc) + "\n", encoding="utf-8")
    print(f"WROTE {OUT_JSON.name} {OUT_MD.name} ({time.time() - t0:.1f}s)", flush=True)
    for line in doc["verdict_lines"]:
        print("VERDICT:", line, flush=True)


if __name__ == "__main__":
    main()
