"""Depth-capped Monte Carlo slice search for the rank 1 live rule (2026-12-24).

Read-only paper analysis.  Draws no live state; live sizing files are read
only.  No live file, config, cache, DB, racer or push is changed.

Steps:
  1. Confirm the live contest path sizing from racer_live_state.json,
     contest_account.json, racer_config.json and racer_live.py.
  2. Reuse the exact-rule 528-trade outcome pool (both tapes, both halves).
  3. Build 10,000 funded accounts per tier and slice with the depth cap on:
     each funded trade notional is capped at 20% of that coin's 1-minute
     dollar volume = median_hourly_usd * 0.20 / 60.
     Slices tested: 25%, 30%, 35%, 40%, 50%, 60% of balance per trade.
     Each account: fresh tier principal, loss line 3% under principal,
     paycheck 12% of principal at +24% of principal, repeat, 20,000-trade cap.
  4. Report per tier and slice: expected net per funded account, mean and
     median paychecks, share paying nothing, share hitting the line, and the
     money line per contest attempt with the fee on every attempt.
  5. Pick the best slice per tier by expected net per attempt and compare it
     with the live path.

Usage: python contest_funded_slice_search_2026_12_24.py
"""
from __future__ import annotations

import importlib.util
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
MC_PY = ROOT / "contest_funded_montecarlo_2026_12_24.py"
LIVE_ROOT = Path(r"C:\Users\birds\Workspace\kraken_scout")
LIVE_STATE = LIVE_ROOT / "racer_live_state.json"
LIVE_ACCOUNT = LIVE_ROOT / "contest_account.json"
LIVE_CONFIG = LIVE_ROOT / "racer_config.json"
LIVE_RACER = LIVE_ROOT / "racer_live.py"
LIVE_OW = LIVE_ROOT / "overwatch_optimizer.py"
OUT_JSON = ROOT / "contest_funded_slice_search_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_FUNDED_SLICE_SEARCH_2026_12_24.md"

PRINCIPAL = 1000.0
PAYCHECK_FRAC = 0.12
PLAYER_SHARE = 0.80
CAP_TRADES = 20000
ACCOUNTS = 10000
SLICES = (0.25, 0.30, 0.35, 0.40, 0.50, 0.60)
OBSERVED_LIVE_SLICE = 295.25 / 1000.0
SEED_BASE = 20261224
TIERS = [
    {"key": "t1k", "principal": 1000.0, "fee": 20.0},
    {"key": "t10k", "principal": 10000.0, "fee": 90.0},
    {"key": "t25k", "principal": 25000.0, "fee": 250.0},
    {"key": "t100k", "principal": 100000.0, "fee": 1000.0},
]


def load_mc():
    spec = importlib.util.spec_from_file_location(
        "funded_mc_prev_readonly", str(MC_PY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def live_sizing_check(nw_meta):
    """Read-only sizing audit of the live contest Scout path."""
    state = json.loads(LIVE_STATE.read_text(encoding="utf-8"))
    acct = json.loads(LIVE_ACCOUNT.read_text(encoding="utf-8"))
    cfg = json.loads(LIVE_CONFIG.read_text(encoding="utf-8"))
    chart = cfg["active_setting"]
    tiers_cfg = cfg["tiers"]
    pos = None
    for p in state.get("open") or []:
        if p.get("trade_id") == "BUY:NEAR-1798150620":
            pos = p
            break
    if pos is None:
        pos = (state.get("open") or [None])[0]
    acct_pos = (acct.get("racer_open_trades") or {}).get(
        "BUY:NEAR-1798150620") or {}
    notional = float(pos.get("notional") or acct_pos.get("size") or 0.0)
    slot_usd = float(pos.get("slot_usd") or 1000.0)
    balance_at_entry = float(pos.get("balance_at_entry") or 0.0)
    retained = pos.get("setting") or {}
    risk_value = float(chart.get("risk_value") or 0.05)
    risk_mode = str(chart.get("risk_mode") or "percent")
    stop_live = float(chart.get("stop") or 0.0)
    stop_retained = float(retained.get("stop") or stop_live)
    # Base risk sizing for each tier at its start book, current filtered rule.
    base_by_tier = {}
    for tier in TIERS:
        key_map = {"t1k": "1k", "t10k": "10k", "t25k": "25k", "t100k": "100k"}
        tcfg = tiers_cfg[key_map[tier["key"]]]
        start = float(tcfg["start"])
        sl = float(tcfg["slot_usd"])
        risk_d = risk_value * start
        raw = risk_d / stop_live if stop_live > 0 else 0.0
        base_notional = min(sl, raw) if risk_mode == "percent" else sl
        base_by_tier[tier["key"]] = {
            "start_usd": start,
            "slot_usd": sl,
            "risk_dollars_at_start_usd": round(risk_d, 2),
            "risk_sized_notional_usd": round(raw, 2),
            "filtered_base_notional_usd": round(base_notional, 2),
            "filtered_base_share_of_start_pct": round(100.0 * base_notional / start, 3),
            "filtered_base_share_of_start": round(base_notional / start, 4),
        }
    risk_d_entry = float(pos.get("risk_usd") or 0.0)
    tide_mult = float(pos.get("tide_size_mult") or 1.0)
    champ_mult = float(pos.get("champion_size_mult") or 1.0)
    base_slot_notional_old = float(pos.get("slot_usd") or 0.0)
    derived = base_slot_notional_old * tide_mult * champ_mult
    return {
        "open_trade": {
            "trade_id": pos.get("trade_id"),
            "pair": pos.get("pair"), "coin": pos.get("coin"),
            "entry_price": float(pos.get("entry_price") or 0.0),
            "notional_usd": round(notional, 2),
            "slot_usd": slot_usd,
            "balance_at_entry_usd": round(balance_at_entry, 2),
            "share_of_1000_book_pct": round(notional / 1000.0 * 100.0, 3),
            "share_of_1000_book": round(notional / 1000.0, 6),
            "share_of_balance_at_entry_pct": round(
                100.0 * notional / balance_at_entry, 3) if balance_at_entry else None,
            "tier_key": pos.get("tier_key"),
            "tide_size_mult": tide_mult,
            "champion_size_mult": champ_mult,
            "risk_usd": round(risk_d_entry, 4),
            "opened_at": pos.get("opened_at"),
            "setting_retained": {
                "params": retained.get("params"),
                "goal": retained.get("goal"), "stop": retained.get("stop"),
                "hold": retained.get("hold"),
                "risk_mode": retained.get("risk_mode"),
                "risk_value": retained.get("risk_value"),
                "has_filters": bool(retained.get("filters")),
            },
            "contest_account_recorded_size_usd": float(
                acct_pos.get("size") or 0.0),
            "derived_slot_times_tide_times_champion_usd": round(derived, 2),
            "derivation": (
                f"slot ${base_slot_notional_old:,.2f} x tide {tide_mult:.4f} "
                f"x champion {champ_mult:.4f} = ${derived:,.2f}"),
        },
        "active_setting": {
            "risk_mode": risk_mode, "risk_value": risk_value,
            "risk_pct_of_balance": round(100.0 * risk_value, 2),
            "stop_live": stop_live,
            "has_filters": bool(chart.get("filters")),
            "rule": "filtered rank 1 live rule",
        },
        "base_sizing_by_tier_filtered_rule": base_by_tier,
        "open_old_setting": {
            "has_filters": bool(retained.get("filters")),
            "stop": stop_retained,
            "stop_note": "Open NEAR retained the old unfiltered setting. New entries use the filtered rule.",
        },
        "line_evidence": {
            "config": {
                "risk_mode_line": _find_line(LIVE_CONFIG, '"risk_mode": "percent"'),
                "risk_value_line": _find_line(LIVE_CONFIG, '"risk_value": 0.05'),
                "slot_usd_lines": _find_lines(LIVE_CONFIG, '"slot_usd"'),
                "filters_line": _find_line(LIVE_CONFIG, '"filters"'),
            },
            "racer_live": {
                "tide_size_mult": _find_line(LIVE_RACER, "TIDE_SIZE_MULT = 0.50"),
                "risk_values_def": _find_line(LIVE_RACER, "def _risk_values"),
                "risk_values_formula": _find_line(
                    LIVE_RACER, "notional = min(base_slot, risk_d / stop)"),
                "tide_filtered_skip": _find_line(
                    LIVE_RACER, "if not _entry_filters(setting) and _tide_unfavorable():"),
                "champion_multiplier": _find_line(
                    LIVE_RACER, "champion_mult = max(0.5, min(1.5, float(_ow.size_multiplier()"),
                "filtered_champion_off": _find_line(
                    LIVE_RACER, "champ = None if filtered_rule else _load_champion(ts_now)"),
                "one_position": _find_line(
                    LIVE_RACER, "if _entry_filters(setting) and len(state.get(\"open\") or []) >= 1:"),
            },
            "overwatch_optimizer": {
                "size_multiplier_def": _find_line(LIVE_OW, "def size_multiplier()"),
            },
        },
    }


def _find_line(path: Path, needle: str):
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return None
    for i, ln in enumerate(lines, 1):
        if needle in ln:
            return {"line": i, "text": ln.strip()}
    return None


def _find_lines(path: Path, needle: str):
    out = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return out
    for i, ln in enumerate(lines, 1):
        if needle in ln:
            out.append({"line": i, "text": ln.strip()})
    return out


def money(x, nd=2):
    if x is None:
        return "-"
    return f"${float(x):,.{nd}f}" if x >= 0 else f"-${abs(float(x)):,.{nd}f}"


def pct(x, nd=2):
    return "-" if x is None else f"{float(x):.{nd}f}%"


def simulate_case(mc, pool, pool_coin_idx, cap_coin_usd, coin_names,
                  tier, slice_frac, seed):
    P = float(tier["principal"])
    cap_norm = np.array([cap_coin_usd[c] / P for c in coin_names],
                        dtype=np.float64)
    acct = mc.draw_depth_capped(
        np.random.default_rng(seed), pool["net_frac"], pool["worst_frac"],
        pool_coin_idx, cap_norm, slice_frac, ACCOUNTS, CAP_TRADES)
    s = mc.summarize_mc(acct, ACCOUNTS, P)
    pay_zero_pct = round(100.0 * float((acct["paychecks"] == 0).mean()), 2)
    s["share_pay_nothing_pct"] = pay_zero_pct
    s["share_hit_line_pct"] = s["share_line_pct"]
    s["share_alive_at_cap_pct"] = s["share_alive_pct"]
    s["capped_trades"] = int(acct["capped_trades"])
    s["total_trades"] = int(acct["total_trades"])
    s["share_trades_depth_capped_pct"] = acct["share_trades_depth_capped_pct"]
    s["steps_run"] = int(acct["steps_run"])
    return s


def money_row(tier, pass_rate, mc_summary, slice_frac):
    P = float(tier["principal"])
    fee = float(tier["fee"])
    payout = float(mc_summary["expected_net_paycheck_per_funded_account_usd"])
    p = float(pass_rate)
    return {
        "tier": tier["key"], "principal_usd": P, "fee_usd": fee,
        "slice": float(slice_frac),
        "pass_rate": p, "pass_rate_pct": round(100.0 * p, 2),
        "expected_net_per_funded_account_usd": round(payout, 2),
        "fee_every_attempt_usd": round(fee, 2),
        "expected_net_per_attempt_fee_every_attempt_usd": round(
            p * payout - fee, 2),
        "expected_net_per_attempt_fee_lost_only_usd": round(
            p * payout - (1.0 - p) * fee, 2),
    }


def write_report(doc):
    L = []
    A = L.append
    A("# Depth-capped Monte Carlo slice search — 2026-12-24")
    A("")
    A("Paper test only. Read-only on all live bot, Scout, contest, book, cache, DB, "
      "racer and push files. No live state was changed.")
    A("")
    A("## Live contest Scout sizing check")
    A("")
    o = doc["live_sizing"]["open_trade"]
    A(f"- Open trade in `racer_live_state.json` and `contest_account.json`: "
      f"`{o['trade_id']}`, {o['pair']}, entry {o['entry_price']}, "
      f"notional {money(o['notional_usd'])} on the {money(o['slot_usd'])} tier slot.")
    A(f"- Share of the $1,000 book: **{o['share_of_1000_book_pct']:.3f}%** "
      f"(about 29.5%). Share of the current balance at entry "
      f"{money(o['balance_at_entry_usd'])}: {o['share_of_balance_at_entry_pct']:.3f}%.")
    A(f"- That $295.25 is not a fixed 30% setting. It is "
      f"{o['derivation']}. "
      f"The open trade kept the old unfiltered setting (stop {o['setting_retained']['stop']}, "
      f"no filters). The old rule applied the tide OUT multiplier 0.50 "
      f"(`racer_live.py` line {doc['live_sizing']['line_evidence']['racer_live']['tide_size_mult']['line']}) "
      f"and the champion size multiplier {o['champion_size_mult']:.4f} "
      f"(`overwatch_optimizer.size_multiplier()`; `racer_live.py` lines "
      f"{doc['live_sizing']['line_evidence']['racer_live']['champion_multiplier']['line']} / "
      f"{doc['live_sizing']['line_evidence']['racer_live']['champion_multiplier']['line'] + 4}).")
    A(f"- Base sizing is set by `_risk_values()` in `racer_live.py` "
      f"(lines {doc['live_sizing']['line_evidence']['racer_live']['risk_values_def']['line']} "
      f"to {doc['live_sizing']['line_evidence']['racer_live']['risk_values_def']['line'] + 15}): "
      f"risk_mode `{doc['live_sizing']['active_setting']['risk_mode']}`, "
      f"risk_value **{doc['live_sizing']['active_setting']['risk_value']}** "
      f"({doc['live_sizing']['active_setting']['risk_pct_of_balance']:.2f}% of balance per trade), "
      f"stop {doc['live_sizing']['active_setting']['stop_live']}, "
      f"notional = min(tier `slot_usd`, risk_dollars / stop). "
      f"Those values are in `racer_config.json` lines "
      f"{doc['live_sizing']['line_evidence']['config']['risk_value_line']['line']} "
      f"(risk_value) and "
      f"{doc['live_sizing']['line_evidence']['config']['slot_usd_lines'][0]['line']} / "
      f"{doc['live_sizing']['line_evidence']['config']['slot_usd_lines'][1]['line']} / "
      f"{doc['live_sizing']['line_evidence']['config']['slot_usd_lines'][2]['line']} / "
      f"{doc['live_sizing']['line_evidence']['config']['slot_usd_lines'][3]['line']} "
      f"(slot_usd by tier).")
    A("- **Important:** the now-live filtered rank 1 rule turns OFF the tide size step "
      f"(`racer_live.py` line {doc['live_sizing']['line_evidence']['racer_live']['tide_filtered_skip']['line']}) "
      "and the champion shortcut "
      f"(line {doc['live_sizing']['line_evidence']['racer_live']['filtered_champion_off']['line']}). "
      "It also allows one position at a time "
      f"(line {doc['live_sizing']['line_evidence']['racer_live']['one_position']['line']}). "
      "So new entries use the base slot cap directly, not the old $295.25 mix:")
    A("")
    A("| Tier | Start book | Tier slot cap | Risk 5% / live stop 2.671% | Filtered live base notional | Share of tier book |")
    A("|---|---:|---:|---:|---:|---:|")
    for tier in TIERS:
        b = doc["live_sizing"]["base_sizing_by_tier_filtered_rule"][tier["key"]]
        A(f"| {money(b['start_usd'])} | {money(b['start_usd'])} | {money(b['slot_usd'])} | "
          f"{money(b['risk_sized_notional_usd'])} | {money(b['filtered_base_notional_usd'])} | "
          f"{b['filtered_base_share_of_start_pct']:.3f}% |")
    A("")
    A("The open NEAR is 29.525% of the $1,000 book because of the old tide and champion "
      "multipliers. New filtered-rule entries at the $1,000 tier use the full $1,000 slot "
      "(100% of the start book); the other tiers use $5,000 slots (50% / 20% / 5% of their "
      "start books).")
    A("")
    A("## Method")
    A("")
    A(f"- Trade pool: same 528 exact-live-rule trades from both tapes and both halves "
      f"(A_H1 218, A_H2 201, B_H1 43, B_H2 66); each trade has its net move after cost "
      f"and worst open mark after cost scaled by the slice.")
    A(f"- Depth cap is ON for every case: each funded trade notional is capped at 20% of that "
      f"coin's 1-minute dollar volume = median hourly USD volume x 0.20 / 60.")
    A(f"- {ACCOUNTS:,} funded accounts per tier and slice; fresh tier principal; loss line 3% "
      f"under principal; gross paycheck 12% of principal at +24% of principal; 80% player "
      f"share; repeat until the loss line; {CAP_TRADES:,}-trade cap per account.")
    A(f"- Slices tested: 25%, 30%, 35%, 40%, 50%, 60% of current balance per trade. "
      f"Pass rates from the same tape's rank 1 tier test: "
      + ", ".join(f"{money(t['principal_usd'])} = {t['pass_rate_pct']:.2f}%"
                  for t in doc["money_rows_by_key"]) + ".")
    A(f"- Money line uses the fee on every attempt: `pass rate x expected net per funded "
      f"account - tier fee`. Accounts still alive at the 20,000-trade cap count the paychecks "
      f"received up to the cap.")
    A("")
    A("## Requested slices: 25% to 60% with depth cap")
    A("")
    A("| Tier | Slice | Expected net per funded account | Mean paychecks | Median paychecks | Share pay nothing | Share hit line | Share alive at cap | Net per attempt (fee every attempt) |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in doc["requested_results"]:
        s = r["mc"]
        A(f"| {money(r['principal_usd'])} | {int(round(r['slice'] * 100))}% | "
          f"{money(s['expected_net_paycheck_per_funded_account_usd'])} | "
          f"{s['mean_paychecks']:.4f} | {s['median_paychecks']:.2f} | "
          f"{pct(s['share_pay_nothing_pct'])} | {pct(s['share_hit_line_pct'])} | "
          f"{pct(s['share_alive_at_cap_pct'])} | "
          f"{money(r['expected_net_per_attempt_fee_every_attempt_usd'])} |")
    A("")
    A("## Best slice per tier")
    A("")
    A("| Tier | Best slice | Expected net per funded account | Mean / median paychecks | Share pay nothing | Share hit line | Share of trades capped | Net per attempt (fee every attempt) |")
    A("|---|---:|---:|---|---:|---:|---:|---:|")
    for b in doc["best_by_tier"]:
        s = b["mc"]
        A(f"| {money(b['principal_usd'])} | {int(round(b['slice'] * 100))}% | "
          f"{money(s['expected_net_paycheck_per_funded_account_usd'])} | "
          f"{s['mean_paychecks']:.4f} / {s['median_paychecks']:.2f} | "
          f"{pct(s['share_pay_nothing_pct'])} | {pct(s['share_hit_line_pct'])} | "
          f"{pct(s['share_trades_depth_capped_pct'])} | "
          f"{money(b['expected_net_per_attempt_fee_every_attempt_usd'])} |")
    A("")
    A("The same random seed is used for every slice inside a tier (common random numbers). "
      "When the depth cap binds every active trade, slice changes are exact ties, not noise. "
      "The table shows the lowest slice of each exact tie.")
    A("")
    for b in doc["best_by_tier"]:
        tied = b.get("tied_best_slices") or [b["slice"]]
        if len(tied) > 1:
            names = ", ".join(f"{int(round(s * 100))}%" for s in tied)
            A(f"- Tie at {money(b['principal_usd'])}: {names} all give the same "
              f"net per attempt because the depth cap binds the trades.")
    A("")
    A("## Best slice versus the live path")
    A("")
    A("Two live references are shown:")
    A("- **Observed live open**: the NEAR trade at 29.525% of the $1,000 book (about 30%).")
    A("- **Filtered live base**: the configured slot share per tier under the now-live filtered "
      "rule (100% / 50% / 20% / 5% of tier start book).")
    A("")
    A("| Tier | Best slice | Best net per attempt | Net at observed live 29.525% | Best minus observed live | Net at filtered live slot share | Filtered live share | Best minus filtered live |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for x in doc["best_vs_live"]:
        A(f"| {money(x['principal_usd'])} | {int(round(x['best_slice'] * 100))}% | "
          f"{money(x['best_net_attempt_usd'])} | "
          f"{money(x['observed_live_net_attempt_usd'])} | "
          f"{money(x['best_minus_observed_live_usd'])} | "
          f"{money(x['filtered_live_net_attempt_usd'])} | "
          f"{x['filtered_live_slice_pct']:.3f}% | "
          f"{money(x['best_minus_filtered_live_usd'])} |")
    A("")
    A("## Plain answer")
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
    live_by_tier = {x["tier"]: x for x in doc["best_vs_live"]}
    for b in doc["best_by_tier"]:
        tied = b.get("tied_best_slices") or [b["slice"]]
        pick = int(round(b["slice"] * 100))
        live = live_by_tier.get(b["tier"])
        live_same = bool(
            live and abs(live["best_minus_filtered_live_usd"]) < 0.01
            and not live["needs_change_vs_filtered_live"])
        if len(tied) > 1:
            names = ", ".join(f"{int(round(s * 100))}%" for s in tied)
            if live_same:
                lines.append(
                    f"{money(b['principal_usd'])} -> {pick}% (tied best: {names}; "
                    f"keep live {live['filtered_live_slice_pct']:.3f}% -- same net per "
                    f"attempt because the depth cap binds).")
            else:
                lines.append(
                    f"{money(b['principal_usd'])} -> {pick}% (tied best: {names}; "
                    f"same net per attempt because the depth cap binds).")
        else:
            lines.append(
                f"{money(b['principal_usd'])} -> {pick}% (clear best).")
    changed = [x for x in doc["best_vs_live"] if x["needs_change_vs_filtered_live"]]
    unchanged = [x for x in doc["best_vs_live"] if not x["needs_change_vs_filtered_live"]]
    if changed:
        parts = []
        for x in changed:
            move = "raise" if x["best_slice"] > x["filtered_live_slice"] + 1e-9 else "cut"
            parts.append(
                f"{money(x['principal_usd'])} {move} from "
                f"{x['filtered_live_slice_pct']:.3f}% to {int(round(x['best_slice'] * 100))}% "
                f"and gain {money(x['best_minus_filtered_live_usd'])} per attempt")
        lines.append("Against the filtered live base slot, change size: " + "; ".join(parts) + ".")
    if unchanged:
        parts2 = []
        for x in unchanged:
            gain = x["best_minus_filtered_live_usd"]
            note = "same net, cap binds" if abs(gain) < 0.01 else f"best minus live {money(gain)}/attempt"
            parts2.append(
                f"{money(x['principal_usd'])} live filtered {x['filtered_live_slice_pct']:.3f}% ({note})")
        lines.append("No change needed against the filtered live base: "
                     + "; ".join(parts2) + ".")
    if any(len(b.get("tied_best_slices") or []) > 1 for b in doc["best_by_tier"]):
        lines.append("Higher-tier slices are ties because the depth cap is the real position limit; "
                     "changing the slice percentage there does not change the dollars traded.")
    return lines


def main():
    t0 = time.time()
    mc = load_mc()
    stage = mc.load_stage()
    doc_search = json.loads(mc.NEIGHBOR_JSON.read_text(encoding="utf-8"))
    nw_meta = doc_search["best_with_zec"]
    trades_by_half, pool = mc.build_pool(stage, nw_meta)
    coin_names = sorted(set(pool["coins"]))
    coin_to_idx = {c: i for i, c in enumerate(coin_names)}
    pool_coin_idx = np.array([coin_to_idx[c] for c in pool["coins"]],
                             dtype=np.int32)
    depth_cap = doc_search["data"]["depth_cap"]
    cap_coin_usd = {}
    for c in coin_names:
        hourly = float(depth_cap[c]["median_hourly_usd"])
        cap_coin_usd[c] = 0.20 * hourly / 60.0
    pass_rates = {}
    tier_source = {}
    for tier in TIERS:
        src = nw_meta["tiers"][tier["key"]]
        p = float(src["contests_passed"]) / float(src["contests_run"])
        pass_rates[tier["key"]] = p
        tier_source[tier["key"]] = {
            "contests_run": int(src["contests_run"]),
            "contests_passed": int(src["contests_passed"]),
            "pass_rate_pct": round(100.0 * p, 2),
        }

    live_sizing = live_sizing_check(nw_meta)
    filtered_live_slice = {
        k: float(v["filtered_base_share_of_start"])
        for k, v in live_sizing["base_sizing_by_tier_filtered_rule"].items()
    }

    cache = {}
    order = []
    for ti, tier in enumerate(TIERS):
        # Same seed within a tier across all slices: common random numbers.
        # When the depth cap binds every trade, slice changes are exact ties.
        seed_tier = SEED_BASE + ti * 1000
        for sl in SLICES:
            order.append((tier["key"], tier, sl, seed_tier))
    # Extra reference cases for the comparison table.
    for ti, tier in enumerate(TIERS):
        seed_tier = SEED_BASE + ti * 1000
        for label, sl in (
            ("observed_live", OBSERVED_LIVE_SLICE),
            ("filtered_live", filtered_live_slice[tier["key"]]),
        ):
            order.append((tier["key"], tier, sl, seed_tier))
    for idx, (tkey, tier, sl, seed) in enumerate(order):
        canon = (tkey, round(float(sl), 6))
        if canon in cache:
            continue
        print(f"[{idx + 1}/{len(order)}] {tkey} slice={sl:.6f} seed={seed} ...",
              flush=True)
        s = simulate_case(mc, pool, pool_coin_idx, cap_coin_usd, coin_names,
                          tier, sl, seed)
        m = money_row(tier, pass_rates[tkey], s, sl)
        cache[canon] = (s, m)
        print(f"  net_funded={s['expected_net_paycheck_per_funded_account_usd']} "
              f"mean={s['mean_paychecks']} med={s['median_paychecks']} "
              f"pay0={s['share_pay_nothing_pct']}% line={s['share_hit_line_pct']}% "
              f"alive={s['share_alive_at_cap_pct']}% "
              f"attempt={m['expected_net_per_attempt_fee_every_attempt_usd']} "
              f"({time.time() - t0:.1f}s)", flush=True)

    requested_results = []
    for tier in TIERS:
        for sl in SLICES:
            s, m = cache[(tier["key"], round(float(sl), 6))]
            requested_results.append({
                "tier": tier["key"], "principal_usd": float(tier["principal"]),
                "fee_usd": float(tier["fee"]), "slice": float(sl),
                "mc": s, "money": m,
                **m,
            })

    best_by_tier = []
    for tier in TIERS:
        rows = [r for r in requested_results if r["tier"] == tier["key"]]
        best = max(rows, key=lambda r: (
            r["expected_net_per_attempt_fee_every_attempt_usd"],
            r["mc"]["expected_net_paycheck_per_funded_account_usd"]))
        best_net = best["expected_net_per_attempt_fee_every_attempt_usd"]
        tied = [r["slice"] for r in rows
                if abs(r["expected_net_per_attempt_fee_every_attempt_usd"]
                       - best_net) < 0.01]
        best_by_tier.append({
            "tier": tier["key"], "principal_usd": float(tier["principal"]),
            "slice": float(best["slice"]), "mc": best["mc"],
            "money": best["money"], "tied_best_slices": tied,
            **best["money"],
        })

    best_vs_live = []
    for tier in TIERS:
        b = next(x for x in best_by_tier if x["tier"] == tier["key"])
        obs_s, obs_m = cache[(tier["key"], round(OBSERVED_LIVE_SLICE, 6))]
        live_sl = filtered_live_slice[tier["key"]]
        live_s, live_m = cache[(tier["key"], round(live_sl, 6))]
        best_net = b["expected_net_per_attempt_fee_every_attempt_usd"]
        obs_net = obs_m["expected_net_per_attempt_fee_every_attempt_usd"]
        live_net = live_m["expected_net_per_attempt_fee_every_attempt_usd"]
        best_sl = float(b["slice"])
        needs = bool(abs(best_net - live_net) > 0.01 and abs(best_sl - live_sl) > 0.005)
        best_vs_live.append({
            "tier": tier["key"], "principal_usd": float(tier["principal"]),
            "best_slice": best_sl,
            "best_net_attempt_usd": best_net,
            "observed_live_slice": OBSERVED_LIVE_SLICE,
            "observed_live_slice_pct": round(100.0 * OBSERVED_LIVE_SLICE, 3),
            "observed_live_net_attempt_usd": obs_net,
            "best_minus_observed_live_usd": round(best_net - obs_net, 2),
            "filtered_live_slice": live_sl,
            "filtered_live_slice_pct": round(100.0 * live_sl, 3),
            "filtered_live_net_attempt_usd": live_net,
            "best_minus_filtered_live_usd": round(best_net - live_net, 2),
            "needs_change_vs_filtered_live": needs,
        })

    doc = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True,
        "read_only_live": True,
        "live_rule_changed": False,
        "config": {
            "accounts_per_case": ACCOUNTS, "cap_trades": CAP_TRADES,
            "slices": list(SLICES),
            "principal_base_usd": PRINCIPAL,
            "paycheck_frac_principal": PAYCHECK_FRAC,
            "player_share": PLAYER_SHARE,
            "depth_cap": "20% of coin 1-minute dollar volume = median_hourly_usd * 0.20 / 60",
            "depth_cap_on": True,
            "fee_rule": "fee on every contest attempt",
            "seed_base": SEED_BASE,
            "observed_live_slice": OBSERVED_LIVE_SLICE,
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
            "depth_cap_coins": {c: round(cap_coin_usd[c], 2) for c in coin_names},
        },
        "tier_source": tier_source,
        "money_rows_by_key": [
            {"principal_usd": float(t["principal"]),
             "pass_rate_pct": round(100.0 * pass_rates[t["key"]], 2)}
            for t in TIERS
        ],
        "live_sizing": live_sizing,
        "requested_results": requested_results,
        "best_by_tier": best_by_tier,
        "best_vs_live": best_vs_live,
        "verdict_lines": [],
    }
    doc["verdict_lines"] = make_verdict(doc)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    OUT_MD.write_text(write_report(doc) + "\n", encoding="utf-8")
    print(f"WROTE {OUT_JSON.name} {OUT_MD.name} ({time.time() - t0:.1f}s)",
          flush=True)
    for line in doc["verdict_lines"]:
        print("VERDICT:", line, flush=True)


if __name__ == "__main__":
    main()
