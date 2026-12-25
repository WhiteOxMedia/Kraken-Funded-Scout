"""Funded-stage test of the rank 1 live contest rule (2026-12-24).

Read-only paper analysis.  Draws no live state; reads only the existing
neighborhood-search tapes and the rank 1 search result.

Funded account shape:
  * principal $1,000; fresh account starts at $1,000
  * loss line $970 (3% under principal)
  * target $1,240 (+24% of principal, compounded balance)
  * 0.08% round-trip cost charged on every trade
  * one position at a time, same-coin cooldown 14m, long only
  * entry at signal-minute close; exits use 1m high/low taps with stop at
    min(open, stop line), goal at max(open, goal line), stop wins a tie,
    hold exit at the close of the hold-limit minute
  * position size = slice fraction (100%, 50%, 25%) of current balance
  * floor checked on closed balance and on the worst open mark inside each
    trade; target checked on closed balance
  * both tapes and both halves: A H1, A H2, B H1, B H2; accounts start
    every 5th day inside each half, with fresh balance and one position.

Runs:
  1. exact live rule: goal +3.022%, stop -2.671%, hold 1127m, 100% slice
  2. exact rule at 100%, 50%, 25% slices
  3. same rule at 50% slice with goal +2.00% and +1.50%

Usage: python contest_funded_stage_2026_12_24.py
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
NEIGHBOR_PY = ROOT / "contest_winner_neighborhood_search_2026_12_24.py"
NEIGHBOR_JSON = ROOT / "contest_winner_neighborhood_search_2026_12_24.json"
OUT_JSON = ROOT / "contest_funded_stage_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_FUNDED_STAGE_2026_12_24.md"
WORK = Path(tempfile.gettempdir()) / "scout_neighborhood_search_2026_12_24"

PRINCIPAL = 1000.0
FLOOR_MULT = 0.97
TARGET_MULT = 1.24
PAYCHECK_FRAC = 0.12       # 12% of principal
PLAYER_SHARE = 0.80        # player keeps 80% of the paycheck
START_STEP_DAYS = 5
EPS = 1e-9
WINDOW_MIN = 24
LIVE_THRESHOLD = 0.02601
LIVE_STOP = 0.02671
LIVE_HOLD = 1127
LIVE_GOAL = 0.03022
LIVE_COOLDOWN = 14

RUNS = [
    {"key": "live_100", "label": "Exact live rule · 100% slice",
     "goal": LIVE_GOAL, "stop": LIVE_STOP, "hold": LIVE_HOLD, "slice": 1.00},
    {"key": "live_50", "label": "Exact live rule · 50% slice",
     "goal": LIVE_GOAL, "stop": LIVE_STOP, "hold": LIVE_HOLD, "slice": 0.50},
    {"key": "live_25", "label": "Exact live rule · 25% slice",
     "goal": LIVE_GOAL, "stop": LIVE_STOP, "hold": LIVE_HOLD, "slice": 0.25},
    {"key": "goal_200_50", "label": "Goal +2.00% · 50% slice",
     "goal": 0.0200, "stop": LIVE_STOP, "hold": LIVE_HOLD, "slice": 0.50},
    {"key": "goal_150_50", "label": "Goal +1.50% · 50% slice",
     "goal": 0.0150, "stop": LIVE_STOP, "hold": LIVE_HOLD, "slice": 0.50},
]
HALF_KEYS = ("A_H1", "A_H2", "B_H1", "B_H2")


def load_neighbor_module():
    spec = importlib.util.spec_from_file_location(
        "neighborhood_funded_readonly", str(NEIGHBOR_PY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def manifest_from_json(doc):
    """Rebuild the worker manifest for the existing tape cache."""
    data = doc["data"]
    manifest = {"work_dir": str(WORK), "t_end": int(data["t_end"]),
                "t_end_utc": data["t_end_utc"], "tapes": {},
                "depth": data["depth_cap"]}
    for tk in ("A", "B"):
        tm = data["tapes"][tk]
        n = int(tm["minutes"])
        size = 1
        while size < n:
            size <<= 1
        t_start = int(datetime.strptime(tm["t_start_utc"], "%Y-%m-%d %H:%M")
                      .replace(tzinfo=timezone.utc).timestamp())
        ev_path = WORK / f"tape_{tk}" / "events_w24.npz"
        if not ev_path.exists():
            raise RuntimeError(
                f"missing tape cache {ev_path}; run "
                "contest_winner_neighborhood_search_2026_12_24.py first")
        manifest["tapes"][tk] = {
            "dir": str(WORK / f"tape_{tk}"), "n": n,
            "ncoins": len(tm["coins"]), "coins": list(tm["coins"]),
            "size": size, "t_start": t_start, "minutes": n,
            "mid": int(tm["mid_minute"]),
            "events": {"24": {"path": str(ev_path)}},
        }
    return manifest


def trade_worst_minute(ctx, tr):
    """Minute of the lowest low inside the trade (entry+1 .. exit)."""
    ci = int(tr["coin_idx"])
    t0 = int(tr["entry_minute"])
    t1 = int(tr["exit_minute"])
    seg = ctx["L"][ci, t0 + 1:t1 + 1]
    if len(seg):
        j = int(np.argmin(seg))
        return t0 + 1 + j
    return t1


def build_trades(nw, nw_meta, goal):
    """Scheduled trades for one goal setting on all four tape halves."""
    settings = nw_meta["settings"]
    manifest = nw._W["manifest"]
    halves = {}
    for tk in ("A", "B"):
        meta = manifest["tapes"][tk]
        ctx = nw.get_tape(tk)
        ev = nw.get_events(tk, WINDOW_MIN)
        mask = ev["score"] >= np.float32(LIVE_THRESHOLD)
        mask &= ev["f5"] < 0                 # 5m trend down
        # all hours: hour_start=0, hour_len=24 -> no hour mask
        idx = np.flatnonzero(mask)
        times = ev["t"][idx]
        coins = ev["coin"][idx]
        px = ev["px"][idx]
        scores = ev["score"][idx]
        n = int(meta["n"])
        mid = int(meta["mid"])
        for hname, lo, hi in (("H1", 0, mid), ("H2", mid, n)):
            trs = nw.simulate_arrays(
                ctx, meta["size"], times, coins, px, scores, meta["coins"],
                float(goal), LIVE_STOP, LIVE_HOLD, LIVE_COOLDOWN, lo, hi)
            for tr in trs:
                tr["worst_minute"] = trade_worst_minute(ctx, tr)
            halves[f"{tk}_{hname}"] = {
                "lo": int(lo), "hi": int(hi), "trades": trs,
            }
    return halves


def simulate_account(trades, sm, lo, hi, slice_frac, target, floor, start_days):
    """One fresh funded account starting at minute sm."""
    bal = PRINCIPAL
    n_trades = 0
    status = "NO_TARGET"
    resolved_minute = None
    peak = PRINCIPAL
    last_exit = None
    for tr in trades:
        entry_m = int(tr["entry_minute"])
        if entry_m < sm:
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
            last_exit = resolved_minute
            break
        bal_after = bal + notional * float(tr["net_frac"])
        n_trades += 1
        last_exit = int(tr["exit_minute"])
        peak = max(peak, bal_after)
        if bal_after <= floor + EPS:
            status = "FAIL_LINE"
            resolved_minute = last_exit
            bal = float(bal_after)
            break
        if bal_after >= target - EPS:
            status = "TARGET"
            resolved_minute = last_exit
            bal = float(bal_after)
            break
        bal = float(bal_after)
    if resolved_minute is None:
        end_m = hi - 1
        resolved_minute = last_exit if last_exit is not None else end_m
    return {
        "start_day": int(start_days),
        "start_minute": int(sm),
        "status": status,
        "resolved_minute": int(resolved_minute),
        "days": round((int(resolved_minute) - int(sm)) / 1440.0, 4),
        "trades": int(n_trades),
        "final_balance_usd": round(float(bal), 2),
        "peak_balance_usd": round(float(peak), 2),
    }


def summarize_accounts(rows):
    started = len(rows)
    reached = [r for r in rows if r["status"] == "TARGET"]
    failed = [r for r in rows if r["status"] == "FAIL_LINE"]
    open_n = [r for r in rows if r["status"] == "NO_TARGET"]
    res_days = [r["days"] for r in rows if r["status"] in ("TARGET", "FAIL_LINE")]
    target_days = [r["days"] for r in reached]
    fail_days = [r["days"] for r in failed]
    best = max(rows, key=lambda r: r["final_balance_usd"]) if rows else None
    worst = min(rows, key=lambda r: r["final_balance_usd"]) if rows else None
    gross_each = PAYCHECK_FRAC * PRINCIPAL
    net_each = PLAYER_SHARE * gross_each
    return {
        "accounts_started": started,
        "reached_target": len(reached),
        "reached_target_pct": round(100.0 * len(reached) / started, 2) if started else 0.0,
        "hit_line": len(failed),
        "hit_line_pct": round(100.0 * len(failed) / started, 2) if started else 0.0,
        "unresolved": len(open_n),
        "median_days_to_resolution": round(float(np.median(res_days)), 3) if res_days else None,
        "median_days_to_target": round(float(np.median(target_days)), 3) if target_days else None,
        "median_days_to_line": round(float(np.median(fail_days)), 3) if fail_days else None,
        "best_account": best,
        "worst_account": worst,
        "paycheck_gross_each_usd": round(gross_each, 2),
        "paycheck_net_each_usd": round(net_each, 2),
        "paychecks_total_gross_usd": round(len(reached) * gross_each, 2),
        "paychecks_total_net_usd": round(len(reached) * net_each, 2),
    }


def run_case(run, trades_by_half):
    slice_frac = float(run["slice"])
    target = PRINCIPAL * TARGET_MULT
    floor = PRINCIPAL * FLOOR_MULT
    per_half = {}
    all_rows = []
    by_tape = {"A": [], "B": []}
    for hk in HALF_KEYS:
        h = trades_by_half[hk]
        lo, hi = int(h["lo"]), int(h["hi"])
        trs = h["trades"]
        days_total = int((hi - lo) // 1440)
        starts = list(range(0, days_total, START_STEP_DAYS))
        rows = []
        for s in starts:
            sm = lo + int(s) * 1440
            row = simulate_account(trs, sm, lo, hi, slice_frac,
                                   target, floor, s)
            rows.append(row)
        per_half[hk] = summarize_accounts(rows)
        per_half[hk]["rows"] = rows
        all_rows.extend(rows)
        by_tape[hk[0]].extend(rows)
    per_group = dict(per_half)
    for tk in ("A", "B"):
        per_group[tk] = summarize_accounts(by_tape[tk])
    per_group["ALL"] = summarize_accounts(all_rows)
    return {"run": run, "groups": per_group, "accounts": all_rows}


def pct(x, nd=1):
    return "-" if x is None else f"{float(x):.{nd}f}%"


def money(x):
    return "-" if x is None else f"${float(x):,.2f}"


def fmt_account(acc):
    if not acc:
        return "-"
    return f"{money(acc['final_balance_usd'])} · {acc['days']:.2f}d · {acc['status']}"


def write_report(doc):
    L = []
    A = L.append
    A("# Funded-stage test of the rank 1 live rule — 2026-12-24")
    A("")
    A("Paper test only. Read-only on all live bot, Scout, contest, book, cache and DB files. "
      "No live rule, config, fee, scanner, cache, DB, racer or push was changed.")
    A("")
    A("## Rule and funded shape")
    A("")
    A(f"- Rule: momentum >= 2.601% over 24m; price above 1h average; 5m trend down; "
      f"spread <= 2.50%; all hours UTC; same-coin cooldown 14m; stop -2.671%; hold 1127m; "
      f"0.08% round-trip cost; one position at a time; entry at signal-minute close.")
    A(f"- Funded account: $1,000 principal start, loss line $970 (-3% under start), "
      f"target $1,240 (+24% of principal), profits compound in the account until target or line. "
      f"At target the paycheck is 12% of principal = $120 gross, $96 net after the 80% player share.")
    A(f"- Position size = slice of current balance per trade: 100%, 50% or 25%. "
      f"A normal stop costs 2.671%, 1.34% or 0.67% of the account. No depth cap is applied in this slice model.")
    A(f"- Funded accounts start every 5th day inside each tape half: Tape A is the 13-coin whole-year tape "
      f"({doc['data']['tapes']['A']['from_utc']} -> {doc['data']['tapes']['A']['to_utc']} UTC); "
      f"Tape B is the newest 15-coin tape ({doc['data']['tapes']['B']['from_utc']} -> "
      f"{doc['data']['tapes']['B']['to_utc']} UTC). Each half starts fresh with cooldown reset.")
    A(f"- Data: newest settled minute {doc['data']['t_end_utc']} UTC. "
      f"Floor is checked on closed balance and on the worst open mark inside each trade; "
      f"target is checked on closed balance.")
    A("")
    A("## Validation against the rank 1 search")
    A("")
    A(f"- Exact live rule (goal +3.022%) matches the neighborhood-search tape trades: "
      f"A H1 {doc['validation']['A_H1']['trades']} trades (mean {doc['validation']['A_H1']['mean_net_pct']:+.3f}%), "
      f"A H2 {doc['validation']['A_H2']['trades']} ({doc['validation']['A_H2']['mean_net_pct']:+.3f}%), "
      f"B H1 {doc['validation']['B_H1']['trades']} ({doc['validation']['B_H1']['mean_net_pct']:+.3f}%), "
      f"B H2 {doc['validation']['B_H2']['trades']} ({doc['validation']['B_H2']['mean_net_pct']:+.3f}%).")
    A("")
    A("## Results per run")
    A("")
    A("Median days = median days to target or line for resolved accounts. "
      "Best/worst account = final account dollars, days, and status. "
      "Paycheck = total gross ($120 each) / net ($96 each) if every account that reached +24% took a paycheck.")
    A("")
    for case in doc["runs"]:
        run = case["run"]
        A(f"### {run['label']}")
        A("")
        A("| Group | Started | Reached +24% | Hit 3% line | Unresolved | Median days | Best account | Worst account | Paycheck gross / net |")
        A("|---|---:|---:|---:|---:|---:|---|---|---|")
        for gk, label in (("A_H1", "A H1"), ("A_H2", "A H2"), ("A", "A total"),
                          ("B_H1", "B H1"), ("B_H2", "B H2"), ("B", "B total"),
                          ("ALL", "Both tapes")):
            g = case["groups"][gk]
            A(f"| {label} | {g['accounts_started']} | {g['reached_target']} "
              f"({pct(g['reached_target_pct'])}) | {g['hit_line']} ({pct(g['hit_line_pct'])}) | "
              f"{g['unresolved']} | "
              f"{'-' if g['median_days_to_resolution'] is None else f'{g['median_days_to_resolution']:.2f}'} | "
              f"{fmt_account(g['best_account'])} | {fmt_account(g['worst_account'])} | "
              f"{money(g['paychecks_total_gross_usd'])} / {money(g['paychecks_total_net_usd'])} |")
        A("")
    A("## Plain verdict")
    A("")
    for line in doc["verdict_lines"]:
        A(f"- {line}")
    A("")
    A("## Files")
    A("")
    A(f"- `{OUT_JSON.name}` — full JSON (all account rows and run summaries).")
    A(f"- `{OUT_MD.name}` — this report.")
    A(f"- `{Path(__file__).name}` — script.")
    A("")
    return "\n".join(L)


def make_verdict(doc):
    by_key = {c["run"]["key"]: c for c in doc["runs"]}
    live100 = by_key["live_100"]["groups"]["ALL"]
    live50 = by_key["live_50"]["groups"]["ALL"]
    live25 = by_key["live_25"]["groups"]["ALL"]
    g200 = by_key["goal_200_50"]["groups"]["ALL"]
    g150 = by_key["goal_150_50"]["groups"]["ALL"]
    runs = [("100% slice", live100), ("50% slice", live50),
            ("25% slice", live25), ("+2.00% goal / 50%", g200),
            ("+1.50% goal / 50%", g150)]
    best = max(runs, key=lambda kv: (kv[1]["reached_target"],
                                     -(kv[1]["hit_line"]), kv[1]["median_days_to_resolution"] or 1e9))
    lines = []
    lines.append(
        f"Exact live rule at 100% slice: {live100['reached_target']} of "
        f"{live100['accounts_started']} funded accounts reached +24%, "
        f"{live100['hit_line']} hit the 3% line, "
        f"median time to resolution "
        f"{live100['median_days_to_resolution'] if live100['median_days_to_resolution'] is not None else '-'} days.")
    lines.append(
        f"At 50% slice: {live50['reached_target']}/{live50['accounts_started']} reached +24% and "
        f"{live50['hit_line']}/{live50['accounts_started']} hit the line; "
        f"at 25% slice: {live25['reached_target']}/{live25['accounts_started']} reached +24% and "
        f"{live25['hit_line']}/{live25['accounts_started']} hit the line.")
    lines.append(
        f"Goal +2.00% at 50% slice: {g200['reached_target']}/{g200['accounts_started']} reached +24% and "
        f"{g200['hit_line']}/{g200['accounts_started']} hit the line; "
        f"goal +1.50%: {g150['reached_target']}/{g150['accounts_started']} reached +24% and "
        f"{g150['hit_line']}/{g150['accounts_started']} hit the line.")
    survive = live100["reached_target"] > 0
    lines.append(
        "Plain verdict: " +
        ("YES, the new live rule survives the funded stage at that slice — it reached +24% before the 3% line on "
         f"{live100['reached_target']} funded account(s)." if survive else
         "NO, the exact live rule at 100% slice does not survive the funded stage — "
         "0 funded accounts reached +24% before the 3% line."))
    lines.append(
        f"Best slice by reached +24% count: {best[0]} — "
        f"{best[1]['reached_target']}/{best[1]['accounts_started']} reached +24%, "
        f"{best[1]['hit_line']}/{best[1]['accounts_started']} hit the 3% line, "
        f"median days {best[1]['median_days_to_resolution'] if best[1]['median_days_to_resolution'] is not None else '-'}.")
    return lines


def main():
    t0 = time.time()
    nw = load_neighbor_module()
    doc_search = json.loads(NEIGHBOR_JSON.read_text(encoding="utf-8"))
    nw_meta = doc_search["best_with_zec"]
    manifest = manifest_from_json(doc_search)
    nw._init_worker(manifest)

    # Generate trades for each goal; at the live goal verify exact match.
    goals = sorted({round(float(r["goal"]), 6) for r in RUNS})
    trades_by_goal = {}
    validation = {}
    for goal in goals:
        print(f"building trades for goal {goal:.5f} ...", flush=True)
        trades_by_goal[goal] = build_trades(nw, nw_meta, goal)
        if abs(goal - LIVE_GOAL) < 1e-9:
            for hk in HALF_KEYS:
                hs = nw_meta["halves"][hk]
                got = trades_by_goal[goal][hk]["trades"]
                got_mean = round(100.0 * float(np.mean(
                    [tr["net_frac"] for tr in got])), 5) if got else 0.0
                if len(got) != int(hs["trades"]):
                    raise AssertionError(
                        f"{hk} trade count {len(got)} != search {hs['trades']}")
                if abs(got_mean - float(hs["mean_net_pct"])) > 0.001:
                    raise AssertionError(
                        f"{hk} mean {got_mean} != search {hs['mean_net_pct']}")
                validation[hk] = {
                    "trades": len(got),
                    "mean_net_pct": got_mean,
                    "search_trades": int(hs["trades"]),
                    "search_mean_net_pct": float(hs["mean_net_pct"]),
                }

    runs_out = []
    for run in RUNS:
        goal = round(float(run["goal"]), 6)
        print(f"running {run['key']} slice={run['slice']} goal={run['goal']} ...", flush=True)
        case = run_case(run, trades_by_goal[goal])
        runs_out.append(case)

    data = {}
    for tk in ("A", "B"):
        tm = doc_search["data"]["tapes"][tk]
        data[tk] = {
            "from_utc": tm["t_start_utc"], "to_utc": tm["t_end_utc"],
            "days": tm["days"], "coins": tm["coins"],
            "halves": tm["halves"],
        }
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    doc = {
        "created_at": now,
        "paper_only": True,
        "read_only_live": True,
        "live_rule_changed": False,
        "principal_usd": PRINCIPAL,
        "floor_usd": PRINCIPAL * FLOOR_MULT,
        "target_usd": PRINCIPAL * TARGET_MULT,
        "paycheck_gross_usd": PAYCHECK_FRAC * PRINCIPAL,
        "paycheck_net_usd": PLAYER_SHARE * PAYCHECK_FRAC * PRINCIPAL,
        "cost_round_trip_pct": 0.08,
        "start_step_days": START_STEP_DAYS,
        "rule": {
            "threshold": LIVE_THRESHOLD, "window_min": WINDOW_MIN,
            "avg_1h": "above", "trend_5m": "down", "hours": "all",
            "spread_cap_pct": 2.5, "cooldown_min": LIVE_COOLDOWN,
            "stop": LIVE_STOP, "hold_min": LIVE_HOLD,
        },
        "data": {
            "t_end_utc": doc_search["data"]["t_end_utc"],
            "t_end": doc_search["data"]["t_end"],
            "tapes": data,
        },
        "validation": validation,
        "runs": runs_out,
    }
    doc["verdict_lines"] = make_verdict(doc)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    OUT_MD.write_text(write_report(doc) + "\n", encoding="utf-8")
    print(f"WROTE {OUT_JSON.name} {OUT_MD.name} ({time.time() - t0:.1f}s)", flush=True)
    for line in doc["verdict_lines"]:
        print("VERDICT:", line, flush=True)


if __name__ == "__main__":
    main()
