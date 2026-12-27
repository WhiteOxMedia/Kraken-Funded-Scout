"""Monte Carlo funded-stage test of the rank 1 live rule (2026-12-24).

Read-only paper analysis.  Draws no live state; reads only the existing
neighborhood-search tapes and result JSON.  No live file, config, cache, DB,
racer or push is changed.

Method:
  1. Collect every exact-live-rule trade from both tapes and both halves
     (528 trades).  Each trade has a net percentage move after cost and a
     worst open-mark percentage move after cost.  Convert both to account
     moves for the 50% and 100% balance slices.
  2. For each slice, build 10,000 funded accounts by drawing those 528 trade
     outcomes one at a time, in order, with replacement.  Each account starts
     at fresh principal.  A trade can hit the 3% loss line on its worst open
     mark or at its close.  At +24% of principal the account takes a paycheck
     of 12% of principal and keeps the rest; repeat until the loss line or the
     20,000-trade cap.  The same 10,000 draws are used for each tier because
     with no depth cap the percentage path is independent of principal.
  3. Report per tier and slice the line/alive shares, paycheck distribution,
     trades to the line, and expected net paycheck per funded account.
  4. Money line per tier: tier pass rate from the same tape times expected net
     per funded account, minus fee per attempt, both ways: fee on every
     attempt, and fee only on a lost attempt.
  5. For the best case only, add the depth cap: each funded trade notional is
     capped at 20% of that coin's 1-minute dollar volume.  The existing depth
     table gives median hourly USD turnover; 1-minute volume = hourly / 60,
     so the cap is median_hourly_usd * 0.20 / 60.

Usage:
  python contest_funded_montecarlo_2026_12_24.py
  python contest_funded_montecarlo_2026_12_24.py --accounts 1000
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
STAGE_PY = ROOT / "contest_funded_stage_2026_12_24.py"
NEIGHBOR_JSON = ROOT / "contest_winner_neighborhood_search_2026_12_24.json"
OUT_JSON = ROOT / "contest_funded_montecarlo_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_FUNDED_MONTECARLO_2026_12_24.md"

PRINCIPAL = 1000.0
TARGET_MULT = 1.24
FLOOR_MULT = 0.97
PAYCHECK_FRAC = 0.12
PLAYER_SHARE = 0.80
SLICES = (0.50, 1.00)
HALF_KEYS = ("A_H1", "A_H2", "B_H1", "B_H2")
CAP_TRADES = 20000
DEFAULT_ACCOUNTS = 10000
DEFAULT_SEED = 20261224
EPS = 1e-9
DEPTH_VOL_FRAC = 0.20
TIERS = [
    {"key": "t1k", "principal": 1000.0, "fee": 20.0},
    {"key": "t10k", "principal": 10000.0, "fee": 90.0},
    {"key": "t25k", "principal": 25000.0, "fee": 250.0},
    {"key": "t100k", "principal": 100000.0, "fee": 1000.0},
]


def load_stage():
    spec = importlib.util.spec_from_file_location(
        "funded_stage_mc_readonly", str(STAGE_PY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_pool(stage, nw_meta):
    nw = stage.load_neighbor_module()
    doc_search = json.loads(NEIGHBOR_JSON.read_text(encoding="utf-8"))
    manifest = stage.manifest_from_json(doc_search)
    nw._init_worker(manifest)
    trades_by_half = stage.build_trades(nw, nw_meta, stage.LIVE_GOAL)
    coins, net, worst, halves = [], [], [], []
    for hk in HALF_KEYS:
        trs = trades_by_half[hk]["trades"]
        for tr in trs:
            coins.append(tr["coin"])
            net.append(float(tr["net_frac"]))
            worst.append(float(tr["worst_frac"]))
            halves.append(hk)
    return trades_by_half, {
        "coins": coins, "net_frac": np.asarray(net, dtype=np.float64),
        "worst_frac": np.asarray(worst, dtype=np.float64),
        "halves": halves,
    }


def pool_summary(pool, slice_frac):
    net = pool["net_frac"] * float(slice_frac)
    worst = pool["worst_frac"] * float(slice_frac)
    outcomes = []
    for i in range(len(net)):
        outcomes.append({
            "coin": pool["coins"][i], "half": pool["halves"][i],
            "net_move_pct_after_cost": round(100.0 * float(net[i]), 5),
            "worst_open_pct_after_cost": round(100.0 * float(worst[i]), 5),
        })
    return {
        "slice": slice_frac,
        "trade_count": int(len(net)),
        "net_move_mean_pct": round(100.0 * float(net.mean()), 5),
        "net_move_median_pct": round(100.0 * float(np.median(net)), 5),
        "net_move_win_rate_pct": round(100.0 * float((net > 0).mean()), 2),
        "net_move_worst_pct": round(100.0 * float(net.min()), 5),
        "net_move_best_pct": round(100.0 * float(net.max()), 5),
        "worst_open_mean_pct": round(100.0 * float(worst.mean()), 5),
        "worst_open_min_pct": round(100.0 * float(worst.min()), 5),
        "trades_by_half": {hk: int(sum(1 for h in pool["halves"] if h == hk))
                           for hk in HALF_KEYS},
        "outcomes": outcomes,
    }


def draw_uncapped(rng, pool_net, pool_worst, slice_frac, n_accounts, cap):
    """Vectorized bootstrap accounts.  Returns normalized principal=1 results."""
    n_pool = len(pool_net)
    net_s = pool_net * float(slice_frac)
    worst_s = pool_worst * float(slice_frac)
    bal = np.ones(n_accounts, dtype=np.float64)
    paychecks = np.zeros(n_accounts, dtype=np.int32)
    status = np.full(n_accounts, -1, dtype=np.int8)  # 1=line, 0=alive cap
    line_trades = np.zeros(n_accounts, dtype=np.int32)
    active = np.arange(n_accounts, dtype=np.int64)
    t_done = 0
    for t in range(1, int(cap) + 1):
        t_done = t
        if active.size == 0:
            break
        m = active.size
        draws = rng.integers(0, n_pool, size=m)
        b = bal[active]
        w = worst_s[draws]
        r = net_s[draws]
        # Worst open mark inside the trade.
        wm = b * (1.0 + w)
        hit_open = wm <= FLOOR_MULT + EPS
        if hit_open.any():
            ids = active[hit_open]
            bal[ids] = wm[hit_open]
            status[ids] = 1
            line_trades[ids] = t
            keep = ~hit_open
            active = active[keep]
            b = b[keep]
            r = r[keep]
            if active.size == 0:
                break
        # Close balance.
        nb = b * (1.0 + r)
        hit_close = nb <= FLOOR_MULT + EPS
        if hit_close.any():
            ids = active[hit_close]
            bal[ids] = nb[hit_close]
            status[ids] = 1
            line_trades[ids] = t
            keep = ~hit_close
            active = active[keep]
            nb = nb[keep]
            if active.size == 0:
                break
        # Paychecks at or above +24% of principal (can repeat if overshoot).
        paid = nb >= TARGET_MULT - EPS
        if paid.any():
            ids = active[paid]
            bb = nb[paid]
            k = np.floor((bb - TARGET_MULT) / PAYCHECK_FRAC + 1e-12
                         ).astype(np.int32) + 1
            paychecks[ids] += k
            nb[paid] = bb - k * PAYCHECK_FRAC
        bal[active] = nb
    alive = status == -1
    status[alive] = 0
    line_trades[alive] = t_done if active.size else 0
    return {
        "status": status, "line_trades": line_trades,
        "paychecks": paychecks, "final_balance_norm": bal,
        "cap": int(cap), "steps_run": int(t_done),
    }


def draw_depth_capped(rng, pool_net, pool_worst, pool_coin_idx, cap_by_coin_norm,
                      slice_frac, n_accounts, cap):
    """Bootstrap with notional capped at coin 1-minute 20% dollar volume."""
    n_pool = len(pool_net)
    bal = np.ones(n_accounts, dtype=np.float64)
    paychecks = np.zeros(n_accounts, dtype=np.int32)
    status = np.full(n_accounts, -1, dtype=np.int8)
    line_trades = np.zeros(n_accounts, dtype=np.int32)
    active = np.arange(n_accounts, dtype=np.int64)
    capped_trades = 0
    total_trades = 0
    t_done = 0
    for t in range(1, int(cap) + 1):
        t_done = t
        if active.size == 0:
            break
        m = active.size
        draws = rng.integers(0, n_pool, size=m)
        b = bal[active]
        ci = pool_coin_idx[draws]
        cap_n = cap_by_coin_norm[ci]
        want = float(slice_frac) * b
        notional = np.minimum(want, cap_n)
        capped_trades += int(np.count_nonzero(cap_n < want - EPS))
        total_trades += int(m)
        r_full = pool_net[draws]
        w_full = pool_worst[draws]
        worst_mark = b + notional * w_full
        hit_open = worst_mark <= FLOOR_MULT + EPS
        if hit_open.any():
            ids = active[hit_open]
            bal[ids] = worst_mark[hit_open]
            status[ids] = 1
            line_trades[ids] = t
            keep = ~hit_open
            active = active[keep]
            b = b[keep]
            notional = notional[keep]
            r_full = r_full[keep]
            if active.size == 0:
                break
        nb = b + notional * r_full
        hit_close = nb <= FLOOR_MULT + EPS
        if hit_close.any():
            ids = active[hit_close]
            bal[ids] = nb[hit_close]
            status[ids] = 1
            line_trades[ids] = t
            keep = ~hit_close
            active = active[keep]
            nb = nb[keep]
            if active.size == 0:
                break
        paid = nb >= TARGET_MULT - EPS
        if paid.any():
            ids = active[paid]
            bb = nb[paid]
            k = np.floor((bb - TARGET_MULT) / PAYCHECK_FRAC + 1e-12
                         ).astype(np.int32) + 1
            paychecks[ids] += k
            nb[paid] = bb - k * PAYCHECK_FRAC
        bal[active] = nb
    alive = status == -1
    status[alive] = 0
    line_trades[alive] = t_done if active.size else 0
    return {
        "status": status, "line_trades": line_trades,
        "paychecks": paychecks, "final_balance_norm": bal,
        "cap": int(cap), "steps_run": int(t_done),
        "capped_trades": int(capped_trades), "total_trades": int(total_trades),
        "share_trades_depth_capped_pct": round(
            100.0 * capped_trades / total_trades, 2) if total_trades else 0.0,
    }


def distribution(counts):
    buckets = [
        ("0", 0, 0), ("1", 1, 1), ("2", 2, 2), ("3", 3, 3),
        ("4", 4, 4), ("5", 5, 5), ("6-10", 6, 10), ("11-20", 11, 20),
        ("21-50", 21, 50), ("51+", 51, None),
    ]
    n = len(counts)
    out = []
    for label, lo, hi in buckets:
        if hi is None:
            mask = counts >= lo
        elif lo == hi:
            mask = counts == lo
        else:
            mask = (counts >= lo) & (counts <= hi)
        c = int(mask.sum())
        out.append({"bucket": label, "accounts": c,
                    "share_pct": round(100.0 * c / n, 3) if n else 0.0})
    return out


def summarize_mc(acct, n_accounts, principal):
    pc = acct["paychecks"]
    line_mask = acct["status"] == 1
    alive_mask = acct["status"] == 0
    line_trades = acct["line_trades"][line_mask]
    gross_each = principal * PAYCHECK_FRAC
    net_each = gross_each * PLAYER_SHARE
    dist = distribution(pc)
    hist = {}
    for c in range(0, int(pc.max()) + 1):
        k = int((pc == c).sum())
        if k:
            hist[str(c)] = k
    return {
        "accounts": int(n_accounts),
        "line_accounts": int(line_mask.sum()),
        "alive_accounts": int(alive_mask.sum()),
        "share_line_pct": round(100.0 * float(line_mask.mean()), 3),
        "share_alive_pct": round(100.0 * float(alive_mask.mean()), 3),
        "mean_paychecks": round(float(pc.mean()), 4),
        "median_paychecks": round(float(np.median(pc)), 4),
        "best_paychecks": int(pc.max()),
        "paid_ge1": int((pc >= 1).sum()),
        "paid_ge2": int((pc >= 2).sum()),
        "paid_ge3": int((pc >= 3).sum()),
        "paid_ge5": int((pc >= 5).sum()),
        "paychecks_total": int(pc.sum()),
        "distribution": dist,
        "distribution_exact": hist,
        "median_trades_to_line": round(float(np.median(line_trades)), 2)
        if len(line_trades) else None,
        "worst_trades_to_line": int(line_trades.max()) if len(line_trades) else None,
        "mean_trades_to_line": round(float(line_trades.mean()), 2)
        if len(line_trades) else None,
        "gross_paycheck_each_usd": round(gross_each, 2),
        "net_paycheck_each_usd": round(net_each, 2),
        "expected_net_paycheck_per_funded_account_usd": round(
            float(pc.mean()) * net_each, 2),
        "trades_to_line_note": "Only accounts that hit the loss line; alive accounts are at the trade cap.",
    }


def money_line(acct_summary, tier, pass_rate):
    P = float(tier["principal"])
    fee = float(tier["fee"])
    payout = acct_summary["expected_net_paycheck_per_funded_account_usd"]
    p = float(pass_rate)
    return {
        "tier": tier["key"], "principal_usd": P, "fee_usd": fee,
        "pass_rate": p, "pass_rate_pct": round(100.0 * p, 2),
        "expected_net_per_funded_account_usd": payout,
        "fee_per_attempt_usd": fee,
        "expected_fee_per_attempt_lost_only_usd": round((1.0 - p) * fee, 2),
        "expected_net_per_attempt_fee_every_attempt_usd": round(
            p * payout - fee, 2),
        "expected_net_per_attempt_fee_lost_only_usd": round(
            p * payout - (1.0 - p) * fee, 2),
        "above_water_fee_every_attempt": bool(p * payout - fee > 0),
        "above_water_fee_lost_only": bool(p * payout - (1.0 - p) * fee > 0),
    }


def money(x, nd=2):
    if x is None:
        return "-"
    return f"${float(x):,.{nd}f}" if x >= 0 else f"-${abs(float(x)):,.{nd}f}"


def pct(x, nd=2):
    return "-" if x is None else f"{float(x):.{nd}f}%"


def write_report(doc):
    L = []
    A = L.append
    A("# Monte Carlo funded-stage test of the rank 1 live rule — 2026-12-24")
    A("")
    A("Paper test only. Read-only on all live bot, Scout, contest, book, cache, DB, "
      "racer and push files. No live state was changed.")
    A("")
    A("## Method")
    A("")
    A(f"- Rule: exact live rule — momentum >= 2.601% over 24m; price above 1h average; "
      f"5m trend down; spread <= 2.50%; all hours UTC; cooldown 14m; "
      f"goal +3.022%; stop -2.671%; hold 1127m; 0.08% round-trip cost; one position; "
      f"entry at signal close.")
    A(f"- Trade pool: every exact-rule trade from both tapes and both halves: "
      f"{doc['pool']['100%']['trade_count']} trades "
      f"(A_H1 {doc['pool']['100%']['trades_by_half']['A_H1']}, "
      f"A_H2 {doc['pool']['100%']['trades_by_half']['A_H2']}, "
      f"B_H1 {doc['pool']['100%']['trades_by_half']['B_H1']}, "
      f"B_H2 {doc['pool']['100%']['trades_by_half']['B_H2']}).")
    A(f"- Each trade includes its net percentage move after cost and its worst open-mark "
      f"percentage move after cost. Both are scaled by the balance slice: 50% or 100%.")
    A(f"- Monte Carlo: {doc['config']['accounts']:,} funded accounts per tier and slice; "
      f"each account draws trade outcomes one at a time, in order, with replacement. "
      f"Fresh principal at account start; loss line at 3% under principal ($0.97 x principal); "
      f"gross paycheck of 12% of principal at +24% of principal; 80% player share; repeat "
      f"until the loss line. Each account is capped at {doc['config']['cap_trades']:,} trades.")
    A(f"- The same {doc['config']['accounts']:,} draws are used for each tier within a slice "
      f"(common random numbers). Without a depth cap, the percentage path does not depend on "
      f"principal. Principal and dollars scale by tier.")
    A(f"- A trade checks its worst open mark first, then its close balance. Stop wins a tie. "
      f"An account that reaches the trade cap without hitting the line is reported as still alive.")
    A(f"- Seed: {doc['config']['seed']}. Cap: {doc['config']['cap_trades']:,} trades.")
    A("")
    A("## 1. Trade outcome pool")
    A("")
    A("| Slice | Trades | Mean net move after cost | Median net move | Win rate | Worst net move | Best net move | Mean worst open move |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for sl in ("50%", "100%"):
        p = doc["pool"][sl]
        A(f"| {sl} | {p['trade_count']} | {pct(p['net_move_mean_pct'], 3)} | "
          f"{pct(p['net_move_median_pct'], 3)} | {pct(p['net_move_win_rate_pct'])} | "
          f"{pct(p['net_move_worst_pct'], 3)} | {pct(p['net_move_best_pct'], 3)} | "
          f"{pct(p['worst_open_mean_pct'], 3)} |")
    A("")
    A("The pool is the full 528-trade record from both tapes and both halves. "
      "The 50% slice halves every percentage move; the 100% slice uses the full move.")
    A("")
    A("## 2. Monte Carlo results per tier and slice")
    A("")
    A("| Slice | Tier | Share hitting line | Share still alive at cap | Mean paychecks | Median paychecks | Best paychecks | Paid >=1 / >=2 / >=3 | Median trades to line | Worst trades to line | Net paycheck each | Expected net paycheck per funded account |")
    A("|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|")
    for c in doc["mc_results"]:
        A(f"| {int(round(c['slice'] * 100))}% | {money(c['principal_usd'])} | "
          f"{pct(c['share_line_pct'])} | {pct(c['share_alive_pct'])} | "
          f"{c['mean_paychecks']:.4f} | {c['median_paychecks']:.2f} | {c['best_paychecks']} | "
          f"{c['paid_ge1']}/{c['paid_ge2']}/{c['paid_ge3']} | "
          f"{c['median_trades_to_line'] if c['median_trades_to_line'] is not None else '-'} | "
          f"{c['worst_trades_to_line'] if c['worst_trades_to_line'] is not None else '-'} | "
          f"{money(c['net_paycheck_each_usd'])} | "
          f"{money(c['expected_net_paycheck_per_funded_account_usd'])} |")
    A("")
    A("Paycheck distribution is identical in percent across tiers within a slice (no depth cap). "
      "Counts and shares below are for each tier.")
    A("")
    for slice_frac in SLICES:
        ref = next(c for c in doc["mc_results"]
                   if abs(c["slice"] - slice_frac) < 1e-9)
        A(f"### Paycheck distribution — {int(round(slice_frac * 100))}% slice (all tiers)")
        A("")
        A("| Paychecks | Accounts (per tier) | Share |")
        A("|---|---:|---:|")
        for b in ref["distribution"]:
            A(f"| {b['bucket']} | {b['accounts']} | {pct(b['share_pct'], 3)} |")
        A("")
    A("## 3. Money line per tier and slice")
    A("")
    A("Formula: tier pass rate from the same tape x expected net paycheck per funded account, "
      "minus fee per attempt. Pass rates: "
      + ", ".join(f"{money(t['principal_usd'])} = {t['pass_rate_pct']:.2f}%" for t in doc["money_rows_by_key"])
      + ". Fee on every attempt = tier fee. Fee only on a lost attempt = (1 - pass rate) x tier fee.")
    A("")
    A("| Slice | Tier | Pass rate | Expected net per funded account | Fee per attempt | Net per attempt: fee every attempt | Net per attempt: fee lost only | Above water: fee every attempt | Above water: fee lost only |")
    A("|---|---:|---:|---:|---:|---:|---:|---|---|")
    for m in doc["money_results"]:
        A(f"| {int(round(m['slice'] * 100))}% | {money(m['principal_usd'])} | "
          f"{pct(m['pass_rate_pct'])} | {money(m['expected_net_per_funded_account_usd'])} | "
          f"{money(m['fee_per_attempt_usd'])} | "
          f"{money(m['expected_net_per_attempt_fee_every_attempt_usd'])} | "
          f"{money(m['expected_net_per_attempt_fee_lost_only_usd'])} | "
          f"{'YES' if m['above_water_fee_every_attempt'] else 'NO'} | "
          f"{'YES' if m['above_water_fee_lost_only'] else 'NO'} |")
    A("")
    A("## 4. Best case with depth cap")
    A("")
    b = doc["best_case"]
    A(f"- Best case without depth cap: {money(b['principal_usd'])} tier at "
      f"{int(round(b['slice'] * 100))}% slice "
      f"(highest expected net per attempt with fee only on a lost attempt).")
    A(f"- Depth cap: each funded trade notional is capped at 20% of that coin's 1-minute "
      f"dollar volume. The existing depth table gives median hourly USD turnover, so "
      f"cap = median_hourly_usd x 0.20 / 60 = median_hourly_usd / 300. "
      f"The existing `depth_usd` value is median_hourly_usd / 12 (5-minute volume), "
      f"so this cap equals `depth_usd` / 25.")
    A(f"- The capped run uses {doc['config']['accounts']:,} accounts, the same trade pool, "
      f"the same slice and the {doc['config']['cap_trades']:,}-trade cap.")
    A("")
    A("| Case | Share hitting line | Share still alive | Mean paychecks | Median paychecks | Best paychecks | Paid >=1 / >=2 / >=3 | Median trades to line | Worst trades to line | Expected net per funded account | Net per attempt: fee every attempt | Net per attempt: fee lost only |")
    A("|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|")
    for label, c in (("No depth cap", b["uncapped"]), ("Depth cap 20% of 1m volume", b["capped"])):
        A(f"| {label} | {pct(c['share_line_pct'])} | {pct(c['share_alive_pct'])} | "
          f"{c['mean_paychecks']:.4f} | {c['median_paychecks']:.2f} | {c['best_paychecks']} | "
          f"{c['paid_ge1']}/{c['paid_ge2']}/{c['paid_ge3']} | "
          f"{c['median_trades_to_line'] if c['median_trades_to_line'] is not None else '-'} | "
          f"{c['worst_trades_to_line'] if c['worst_trades_to_line'] is not None else '-'} | "
          f"{money(c['expected_net_per_funded_account_usd'])} | "
          f"{money(c['expected_net_per_attempt_fee_every_attempt_usd'])} | "
          f"{money(c['expected_net_per_attempt_fee_lost_only_usd'])} |")
    A("")
    A(f"- Capped trades share: {b['capped']['share_trades_depth_capped_pct']:.2f}% of active trades "
      f"were reduced by the depth cap.")
    A(f"- Cap changes the money-line sign: {'YES' if b['cap_changes_answer'] else 'NO'}.")
    if b.get("cap_note"):
        A(f"- {b['cap_note']}")
    if b['capped']['share_alive_pct'] > 0:
        A(f"- Because {b['capped']['share_alive_pct']:.2f}% of capped accounts are still alive at the "
          f"{doc['config']['cap_trades']:,}-trade cap, the capped expected net per funded account "
          f"counts paychecks received up to the cap; it is not a line-resolved lifetime outcome.")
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
    # State best uncapped and whether cap changes answer.
    best = doc["best_case"]
    lines.append(
        f"Without depth cap, best expected net per contest attempt is "
        f"{money(best['uncapped']['expected_net_per_attempt_fee_lost_only_usd'])} "
        f"at {money(best['principal_usd'])} / {int(round(best['slice'] * 100))}% slice "
        f"(fee lost only), and "
        f"{money(best['uncapped']['expected_net_per_attempt_fee_every_attempt_usd'])} "
        f"with fee on every attempt.")
    if best["cap_changes_answer"]:
        lines.append(
            f"With the depth cap, the same best case gives "
            f"{money(best['capped']['expected_net_per_attempt_fee_lost_only_usd'])} "
            f"(fee lost only) and "
            f"{money(best['capped']['expected_net_per_attempt_fee_every_attempt_usd'])} "
            f"(fee every attempt), with "
            f"{pct(best['capped']['share_alive_pct'])} still alive at the cap and "
            f"{pct(best['capped']['share_trades_depth_capped_pct'])} of active trades capped. "
            f"The cap changes the answer.")
    else:
        lines.append(
            f"With the depth cap, the same best case still gives "
            f"{money(best['capped']['expected_net_per_attempt_fee_lost_only_usd'])} "
            f"(fee lost only) and "
            f"{money(best['capped']['expected_net_per_attempt_fee_every_attempt_usd'])} "
            f"(fee every attempt). The cap does not flip the verdict, but it changes the result: "
            f"{pct(best['capped']['share_alive_pct'])} of capped accounts are still alive at the "
            f"{doc['config']['cap_trades']:,}-trade cap and "
            f"{pct(best['capped']['share_trades_depth_capped_pct'])} of active trades were capped.")
    # All above-water cases uncapped and capped.
    uncapped_above_loss = [
        f"{money(m['principal_usd'])} {int(round(m['slice'] * 100))}% "
        f"({money(m['expected_net_per_attempt_fee_lost_only_usd'])})"
        for m in doc["money_results"] if m["above_water_fee_lost_only"]]
    uncapped_above_every = [
        f"{money(m['principal_usd'])} {int(round(m['slice'] * 100))}% "
        f"({money(m['expected_net_per_attempt_fee_every_attempt_usd'])})"
        for m in doc["money_results"] if m["above_water_fee_every_attempt"]]
    lines.append(
        "Uncapped above water, fee lost only: "
        + (", ".join(uncapped_above_loss) if uncapped_above_loss else "none")
        + ". Uncapped above water, fee every attempt: "
        + (", ".join(uncapped_above_every) if uncapped_above_every else "none") + ".")
    cap = best["capped"]
    cap_above_every = cap["expected_net_per_attempt_fee_every_attempt_usd"] > 0
    cap_above_loss = cap["expected_net_per_attempt_fee_lost_only_usd"] > 0
    lines.append(
        "After the depth cap on the best case: "
        + ("above water with fee every attempt" if cap_above_every else "below water with fee every attempt")
        + " and "
        + ("above water with fee lost only" if cap_above_loss else "below water with fee lost only")
        + ".")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--accounts", type=int, default=DEFAULT_ACCOUNTS)
    ap.add_argument("--cap", type=int, default=CAP_TRADES)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = ap.parse_args()
    t0 = time.time()
    stage = load_stage()
    doc_search = json.loads(NEIGHBOR_JSON.read_text(encoding="utf-8"))
    nw_meta = doc_search["best_with_zec"]
    trades_by_half, pool = build_pool(stage, nw_meta)
    coin_names = sorted(set(pool["coins"]))
    coin_to_idx = {c: i for i, c in enumerate(coin_names)}
    pool_coin_idx = np.array([coin_to_idx[c] for c in pool["coins"]], dtype=np.int32)
    pool_coin_names = coin_names

    # Tier pass rates from the same tape's rank 1 tier test.
    pass_rates = {}
    tier_source = {}
    for tier in TIERS:
        src = nw_meta["tiers"][tier["key"]]
        p = float(src["contests_passed"]) / float(src["contests_run"])
        pass_rates[tier["key"]] = p
        tier_source[tier["key"]] = {
            "label": src["label"], "contests_run": int(src["contests_run"]),
            "contests_passed": int(src["contests_passed"]),
            "pass_rate_pct": round(100.0 * p, 2),
            "median_days_to_pass": src.get("median_days_to_pass"),
        }
        print(f"tier {tier['key']}: pass rate {src['contests_passed']}/{src['contests_run']} "
              f"= {100.0 * p:.2f}%", flush=True)

    # Validate exact live rule trade count against rank 1 search.
    validation = {}
    for hk in HALF_KEYS:
        hs = nw_meta["halves"][hk]
        got = trades_by_half[hk]["trades"]
        got_mean = round(100.0 * float(np.mean(
            [tr["net_frac"] for tr in got])), 5) if got else 0.0
        if len(got) != int(hs["trades"]):
            raise AssertionError(f"{hk} count {len(got)} != {hs['trades']}")
        if abs(got_mean - float(hs["mean_net_pct"])) > 0.001:
            raise AssertionError(f"{hk} mean {got_mean} != {hs['mean_net_pct']}")
        validation[hk] = {"trades": len(got), "mean_net_pct": got_mean}

    # Uncapped bootstrap: one 10,000-account path set per slice, reused by tier.
    slice_mc = {}
    for si, slice_frac in enumerate(SLICES):
        seed = args.seed + si * 1000
        print(f"Monte Carlo uncapped slice={slice_frac} accounts={args.accounts} "
              f"cap={args.cap} seed={seed} ...", flush=True)
        acct = draw_uncapped(
            np.random.default_rng(seed), pool["net_frac"], pool["worst_frac"],
            slice_frac, args.accounts, args.cap)
        slice_mc[slice_frac] = acct
        s = summarize_mc(acct, args.accounts, 1000.0)
        print(f"  done steps={acct['steps_run']} line={s['share_line_pct']}% "
              f"alive={s['share_alive_pct']}% mean_pc={s['mean_paychecks']} "
              f"med_pc={s['median_paychecks']} best={s['best_paychecks']} "
              f"med_trades={s['median_trades_to_line']} worst_trades={s['worst_trades_to_line']} "
              f"({time.time() - t0:.1f}s)", flush=True)

    mc_results = []
    money_results = []
    for tier in TIERS:
        for slice_frac in SLICES:
            a = slice_mc[slice_frac]
            s = summarize_mc(a, args.accounts, tier["principal"])
            m = money_line(s, tier, pass_rates[tier["key"]])
            row = {
                "tier": tier["key"], "principal_usd": float(tier["principal"]),
                "fee_usd": float(tier["fee"]), "slice": float(slice_frac),
                **{k: v for k, v in s.items() if k != "distribution_exact"},
                "distribution_exact": s["distribution_exact"],
            }
            mc_results.append(row)
            mrow = {"tier": tier["key"], "slice": float(slice_frac), **m}
            money_results.append(mrow)

    # Best case without depth cap: highest expected net per attempt, fee lost only.
    best_money = max(money_results, key=lambda m: (
        m["expected_net_per_attempt_fee_lost_only_usd"],
        m["expected_net_per_attempt_fee_every_attempt_usd"]))
    best_key = best_money["tier"]
    best_tier = next(t for t in TIERS if t["key"] == best_key)
    best_slice = best_money["slice"]
    best_mc = next(c for c in mc_results
                   if c["tier"] == best_key and abs(c["slice"] - best_slice) < 1e-9)
    best_mc_for_attempt = {
        "principal_usd": float(best_tier["principal"]),
        "fee_usd": float(best_tier["fee"]),
        "slice": float(best_slice),
        **{k: v for k, v in best_mc.items()
           if k not in ("tier", "principal_usd", "fee_usd", "slice", "distribution_exact")},
        "distribution_exact": best_mc["distribution_exact"],
        "expected_net_per_funded_account_usd":
            best_mc["expected_net_paycheck_per_funded_account_usd"],
        "expected_net_per_attempt_fee_every_attempt_usd":
            best_money["expected_net_per_attempt_fee_every_attempt_usd"],
        "expected_net_per_attempt_fee_lost_only_usd":
            best_money["expected_net_per_attempt_fee_lost_only_usd"],
    }

    # Step 5: depth cap on best case only.
    depth_cap_data = doc_search["data"]["depth_cap"]
    cap_coin_usd = {}
    for c in pool_coin_names:
        if c not in depth_cap_data:
            raise AssertionError(f"missing depth for {c}")
        hourly = float(depth_cap_data[c]["median_hourly_usd"])
        cap_coin_usd[c] = DEPTH_VOL_FRAC * hourly / 60.0
    P_best = float(best_tier["principal"])
    cap_by_coin_norm = np.array([cap_coin_usd[c] / P_best for c in pool_coin_names],
                                dtype=np.float64)
    # Use the same seed as the uncapped run for the best slice for a clean comparison.
    best_slice_idx = 0 if abs(best_slice - 0.50) < 1e-9 else 1
    capped_seed = args.seed + best_slice_idx * 1000
    print(f"Monte Carlo depth-capped best={best_key} slice={best_slice} "
          f"accounts={args.accounts} cap={args.cap} seed={capped_seed} ...", flush=True)
    capped_acct = draw_depth_capped(
        np.random.default_rng(capped_seed), pool["net_frac"], pool["worst_frac"],
        pool_coin_idx, cap_by_coin_norm, best_slice, args.accounts, args.cap)
    capped_summary = summarize_mc(capped_acct, args.accounts, P_best)
    capped_summary["capped_trades"] = capped_acct["capped_trades"]
    capped_summary["total_trades"] = capped_acct["total_trades"]
    capped_summary["share_trades_depth_capped_pct"] = capped_acct["share_trades_depth_capped_pct"]
    capped_money = money_line(capped_summary, best_tier, pass_rates[best_key])
    capped_view = {
        **{k: v for k, v in capped_summary.items() if k != "distribution_exact"},
        "distribution_exact": capped_summary["distribution_exact"],
        "expected_net_per_funded_account_usd":
            capped_summary["expected_net_paycheck_per_funded_account_usd"],
        "expected_net_per_attempt_fee_every_attempt_usd":
            capped_money["expected_net_per_attempt_fee_every_attempt_usd"],
        "expected_net_per_attempt_fee_lost_only_usd":
            capped_money["expected_net_per_attempt_fee_lost_only_usd"],
    }
    print(f"  capped done steps={capped_acct['steps_run']} line={capped_summary['share_line_pct']}% "
          f"alive={capped_summary['share_alive_pct']}% mean_pc={capped_summary['mean_paychecks']} "
          f"med_pc={capped_summary['median_paychecks']} best={capped_summary['best_paychecks']} "
          f"capped_share={capped_acct['share_trades_depth_capped_pct']}% "
          f"net_attempt_lost={capped_money['expected_net_per_attempt_fee_lost_only_usd']} "
          f"net_attempt_every={capped_money['expected_net_per_attempt_fee_every_attempt_usd']} "
          f"({time.time() - t0:.1f}s)", flush=True)
    cap_changes = bool(
        (best_money["expected_net_per_attempt_fee_lost_only_usd"] > 0)
        != (capped_money["expected_net_per_attempt_fee_lost_only_usd"] > 0)
        or (best_money["expected_net_per_attempt_fee_every_attempt_usd"] > 0)
        != (capped_money["expected_net_per_attempt_fee_every_attempt_usd"] > 0))
    if cap_changes:
        cap_note = (
            "The cap flips the money-line sign for the best case: "
            f"expected net per funded account {money(best_mc_for_attempt['expected_net_per_funded_account_usd'])} "
            f"becomes {money(capped_summary['expected_net_paycheck_per_funded_account_usd'])}; "
            f"net per attempt (fee lost only) goes from "
            f"{money(best_money['expected_net_per_attempt_fee_lost_only_usd'])} to "
            f"{money(capped_money['expected_net_per_attempt_fee_lost_only_usd'])}.")
    else:
        cap_note = (
            "The depth cap does not flip the money-line sign for the best case, but it lowers the edge: "
            f"expected net per funded account {money(best_mc_for_attempt['expected_net_per_funded_account_usd'])} "
            f"becomes {money(capped_summary['expected_net_paycheck_per_funded_account_usd'])}; "
            f"net per attempt (fee lost only) goes from "
            f"{money(best_money['expected_net_per_attempt_fee_lost_only_usd'])} to "
            f"{money(capped_money['expected_net_per_attempt_fee_lost_only_usd'])}; "
            f"{capped_summary['share_alive_pct']:.2f}% of capped accounts remain alive at the cap.")

    pool_out = {
        "50%": pool_summary(pool, 0.50),
        "100%": pool_summary(pool, 1.00),
    }
    doc = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True,
        "read_only_live": True,
        "live_rule_changed": False,
        "config": {
            "accounts": int(args.accounts), "cap_trades": int(args.cap),
            "seed": int(args.seed), "slices": list(SLICES),
            "principal_base_usd": PRINCIPAL,
            "target_mult": TARGET_MULT, "floor_mult": FLOOR_MULT,
            "paycheck_frac_principal": PAYCHECK_FRAC,
            "player_share": PLAYER_SHARE,
            "depth_vol_frac": DEPTH_VOL_FRAC,
            "common_random_numbers_across_tiers": True,
        },
        "rule": {
            "threshold": stage.LIVE_THRESHOLD, "window_min": stage.WINDOW_MIN,
            "avg_1h": "above", "trend_5m": "down", "hours": "all",
            "spread_cap_pct": 2.5, "cooldown_min": stage.LIVE_COOLDOWN,
            "goal": stage.LIVE_GOAL, "stop": stage.LIVE_STOP,
            "hold_min": stage.LIVE_HOLD, "cost_round_trip_pct": 0.08,
        },
        "data": {
            "t_end_utc": doc_search["data"]["t_end_utc"],
            "t_end": doc_search["data"]["t_end"],
        },
        "validation": validation,
        "tier_source": tier_source,
        "pool": pool_out,
        "mc_results": mc_results,
        "money_rows_by_key": [
            {"principal_usd": float(t["principal"]),
             "pass_rate_pct": round(100.0 * pass_rates[t["key"]], 2)}
            for t in TIERS
        ],
        "money_results": money_results,
        "best_case": {
            "tier": best_key, "principal_usd": float(best_tier["principal"]),
            "fee_usd": float(best_tier["fee"]), "slice": float(best_slice),
            "pass_rate": float(pass_rates[best_key]),
            "pass_rate_pct": round(100.0 * pass_rates[best_key], 2),
            "uncapped": best_mc_for_attempt,
            "capped": capped_view,
            "cap_by_coin_usd": {
                c: round(cap_coin_usd[c], 2) for c in pool_coin_names
            },
            "cap_coin_formula": "median_hourly_usd * 0.20 / 60",
            "capped_money_line": capped_money,
            "cap_changes_answer": cap_changes,
            "cap_note": cap_note,
        },
        "verdict_lines": [],
    }
    doc["verdict_lines"] = make_verdict(doc)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    OUT_MD.write_text(write_report(doc) + "\n", encoding="utf-8")
    print(f"WROTE {OUT_JSON.name} {OUT_MD.name} ({time.time() - t0:.1f}s)", flush=True)
    for line in doc["verdict_lines"]:
        print("VERDICT:", line, flush=True)


if __name__ == "__main__":
    main()
