"""AVAXUSD dip unseen-day check on the newest price data on sandbox-results.

Batch: rambo (Rambo).  Paper only.  No live file changed.  No book started.

Old locked setting (not the faster G8 setting):
  AVAXUSD dip, W=15 min, X=2.5%, P=0.25*X=0.625%, goal 5%, stop 2.5%,
  hold cap 60 min, no trail, one position at a time.  Cost 0.08% round trip
  charged once on exit.  Entry at next 1m open.  Plain fill.

Tuned tape: race_bars_back.npz, first 224 days (2026-01-01..2026-08-12).
Newest raw 1m price data on branch: the last 39 days of the same npz file
(2026-08-13..2026-09-21), which were never read in the tuning or prior AVAX
checks.  The front four-month 1m cache (sandbox/race_bars.npz) is not tracked
on this branch, so it cannot be used here.  This script uses a fresh slice
starting 2026-08-13 00:00 UTC (day 0 of the new slice).

Checks:
  1. Contest walk from $1,000 start: target $1,120, floor $970, 5% risk with
     $1,000 slot cap (order $1,000), floor checked on worst open mark and on
     realised close.  Does it reach $1,120 before $970, and in how many days?
  2. Same start-day test as before: start every 5th day of the new slice
     (days 0,5,...,35 -> 8 starts).  Report pass count, median/best/worst days,
     floor touches, unresolved starts.
  3. Inventory of other price/depth/cache files on the branch and exact fetch
     command for the missing front four-month 1m cache.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_avaxdip_contest_2026_12_21 as C
import sequence_avaxdip_starts_2026_12_21 as ST

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
META = HERE / "race_tape_back.json"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_unseen_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_UNSEEN_RAMBO_REPORT.md"

TAPE_START_BACK = datetime(2026, 1, 1, tzinfo=timezone.utc)
UNSEEN_START = datetime(2026, 8, 13, tzinfo=timezone.utc)
UNSEEN_END = datetime(2026, 9, 21, tzinfo=timezone.utc)
TUNE_DAYS = 224
TOTAL_DAYS = 263
UNSEEN_DAYS = TOTAL_DAYS - TUNE_DAYS  # 39
I0 = TUNE_DAYS * 1440
I1 = TOTAL_DAYS * 1440
N = I1 - I0
STEP = 5
START_DAYS = list(range(0, UNSEEN_DAYS, STEP))  # 0,5,...,35 -> 8 starts

COINS_13 = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
            "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
            "ZECUSD"]


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def date_of(day):
    return (UNSEEN_START + timedelta(days=int(day))).strftime("%Y-%m-%d")


def load_unseen_avax():
    """Last 39 days of race_bars_back.npz, sliced to day 0 = 2026-08-13."""
    z = np.load(str(TAPE))
    arr = {}
    for k in ("O", "H", "L", "C"):
        arr[k] = np.asarray(z[f"AVAXUSD_{k}"][I0:I1], dtype=np.float64)
    for k in ("V", "BV", "SV", "N"):
        arr[k] = np.asarray(z[f"AVAXUSD_{k}"][I0:I1], dtype=np.float64)
    ok = np.asarray(z["AVAXUSD_OK"][I0:I1]).astype(bool)
    arr["OK"] = ok
    arr["valid"] = (ok & np.isfinite(arr["C"]) & (arr["C"] > 0)
                    & np.isfinite(arr["O"]) & (arr["O"] > 0)
                    & np.isfinite(arr["H"]) & (arr["H"] > 0)
                    & np.isfinite(arr["L"]) & (arr["L"] > 0))
    return arr


def attach_fields(raw, arr):
    """Same fields as C.build_seq / ST._attach_trade_fields."""
    raw = sorted(raw, key=lambda z: (z["entry_minute"], z["entry_t"]))
    for t in raw:
        i0 = int(t["entry_t"]) + 1
        i1 = int(t["exit_bar"]) + 1
        lo = float(np.min(arr["L"][i0:i1]))
        wg = min(t["gross_base"], lo / t["entry_px"] - 1.0)
        t["worst_base_pct"] = (wg - S.COST_RT) * 100.0
        t["worst_gross"] = wg
        t["entry_day"] = int(t["entry_minute"] // 1440)
        t["exit_day"] = int(t["exit_minute"] // 1440)
        t["entry_hour_utc"] = int((t["entry_minute"] % 1440) // 60)
    return raw


def build_unseen_seq(arr):
    raw = S.simulate_detailed(arr, S.W_MIN, S.X_PCT, S.P_FRAC, S.G_PCT,
                              S.H_MIN, N, 1)
    raw = attach_fields(raw, arr)
    seq = []
    last_exit = -1
    for t in raw:
        if t["entry_minute"] < last_exit:
            continue
        seq.append(t)
        last_exit = t["exit_minute"]
    return raw, seq


def clean_trades(trades):
    """Return trades with actual unseen-slice dates (not Jan calendar dates)."""
    out = []
    for r in trades:
        q = dict(r)
        q["entry_date"] = date_of(r.get("entry_day", 0))
        q["exit_date"] = date_of(r.get("exit_day", 0))
        q.pop("floor_touch", None)
        out.append(q)
    return out


def run_contest(seq, start_min=0, end_day=UNSEEN_DAYS):
    w = C.walk(seq, start=1000.0, target=1120.0, floor=970.0,
               slot=1000.0, risk_pct=0.05, stop_pct=S.X_PCT / 100.0,
               depth=False, cap_slot=True, end_day=end_day)
    days = None
    if w["pass"] and w["events"]:
        ex = w["events"][-1].get("exit_minute")
        days = round((ex - start_min) / 1440.0, 4) if ex is not None else None
    elif w["floor_touch"]:
        ft = w["floor_touch"]
        tm = ft.get("exit_minute") if ft.get("at") == "close" else ft.get("entry_minute")
        days = round((tm - start_min) / 1440.0, 4) if tm is not None else None
    out = {
        "start_date": date_of(start_min // 1440),
        "start_minute": int(start_min),
        "start_balance": 1000.0,
        "target": 1120.0,
        "floor": 970.0,
        "slot_usd": 1000.0,
        "risk_pct": 0.05,
        "pass": bool(w["pass"]),
        "result": w["result"],
        "days": days,
        "final_balance": w["final_balance"],
        "worst_balance": w["worst_balance"],
        "worst_drawdown_usd": w["worst_drawdown_usd"],
        "trades_executed": w["trades_executed"],
        "most_trades_one_day": w["most_trades_one_day"],
        "floor_touch": w["floor_touch"],
        "events": w["events"],
        "trades": clean_trades(w["trades"]),
    }
    return out


def run_start_day_test(raw):
    rows = []
    for s in START_DAYS:
        start_min = s * 1440
        seq = ST.select_seq(raw, start_min)
        days_available = UNSEEN_DAYS - s
        if not seq:
            rows.append({
                "start_day": int(s), "start_date": date_of(s),
                "tape_days_available": days_available,
                "pass": False, "result": "FAIL_no_trades",
                "days": None, "worst_balance": 1000.0,
                "floor_touch": None, "trades_executed": 0,
                "final_balance": 1000.0, "most_trades_one_day": 0,
            })
            continue
        w = C.walk(seq, start=1000.0, target=1120.0, floor=970.0,
                   slot=1000.0, risk_pct=0.05, stop_pct=S.X_PCT / 100.0,
                   depth=False, cap_slot=True, end_day=UNSEEN_DAYS)
        days = None
        if w["pass"] and w["events"]:
            ex = w["events"][-1].get("exit_minute")
            if ex is not None:
                days = round((ex - start_min) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = (ft.get("exit_minute") if ft.get("at") == "close"
                  else ft.get("entry_minute"))
            if tm is not None:
                days = round((tm - start_min) / 1440.0, 4)
        ft = w["floor_touch"]
        ft_clean = None
        if ft:
            ft_clean = dict(ft)
            if ft_clean.get("entry_day") is not None:
                ft_clean["entry_date"] = date_of(ft_clean["entry_day"])
            if ft_clean.get("exit_day") is not None:
                ft_clean["exit_date"] = date_of(ft_clean["exit_day"])
        rows.append({
            "start_day": int(s),
            "start_date": date_of(s),
            "tape_days_available": days_available,
            "pass": bool(w["pass"]),
            "result": w["result"],
            "days": days,
            "worst_balance": w["worst_balance"],
            "floor_touch": ft_clean,
            "trades_executed": w["trades_executed"],
            "final_balance": w["final_balance"],
            "most_trades_one_day": w["most_trades_one_day"],
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    return {
        "label": "AVAXUSD unseen 2026-08-13..2026-09-21",
        "starts": len(rows),
        "step_days": STEP,
        "start_days": START_DAYS,
        "tape_days": UNSEEN_DAYS,
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4) if rows else 0.0,
        "resolved_starts": len(passes) + floor_n,
        "resolved_pass_rate": (round(len(passes) / (len(passes) + floor_n), 4)
                               if (len(passes) + floor_n) else 0.0),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n,
        "no_target": no_target,
        "no_trades": no_trades,
        "mean_worst_balance": round(float(np.mean(
            [r["worst_balance"] for r in rows])), 2) if rows else None,
        "min_worst_balance": round(float(min(
            r["worst_balance"] for r in rows)), 2) if rows else None,
        "per_start": rows,
    }


def main():
    t0 = time.time()
    arr = load_unseen_avax()
    raw, seq = build_unseen_seq(arr)
    contest = run_contest(seq, start_min=0, end_day=UNSEEN_DAYS)
    starts = run_start_day_test(raw)

    # prior tuned-tape reference, read from earlier committed checks
    prior_starts = json.loads((HERE / "sweep_out" /
                               "sequence_avaxdip_starts_rambo.json").read_text(
                                   encoding="utf-8"))
    prior_contest = json.loads((HERE / "sweep_out" /
                                "sequence_avaxdip_contest_rambo.json").read_text(
                                    encoding="utf-8"))
    ps = prior_starts.get("start_day_test", {})
    pc = prior_contest.get("contest", {}).get("1k", {})

    valid_bars = int(arr["valid"].sum())
    v_bars = int((arr["V"] > 0).sum())
    doc = {
        "format": "scout_sequence_avaxdip_unseen_result_v1",
        "kind": "sequence_avaxdip_unseen_day_gate",
        "created_at": now_iso(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "branch": "sandbox-results",
        "tape": {
            "file": "sequence_2026_12_21/race_bars_back.npz",
            "source": "prints_back.db",
            "full_window": ["2026-01-01", "2026-09-21"],
            "full_days": TOTAL_DAYS,
            "tuned_window": ["2026-01-01", "2026-08-12"],
            "tuned_days": TUNE_DAYS,
            "unseen_window": ["2026-08-13", "2026-09-21"],
            "unseen_days": UNSEEN_DAYS,
            "coins": COINS_13,
            "avax_valid_bars": valid_bars,
            "avax_volume_bars": v_bars,
            "avax_slice_minutes": N,
            "separation": ("Time-disjoint slice of the same npz file: the first "
                           "224 days (2026-01-01..2026-08-12) were the tuning "
                           "tape; the last 39 days (2026-08-13..2026-09-21) were "
                           "never read in the tune or prior AVAX checks. No "
                           "separate raw front tape file is tracked on this "
                           "branch."),
            "cost_rt": S.COST_RT,
        },
        "setup": {
            "coin": "AVAXUSD",
            "pattern": "dip",
            "window_min": S.W_MIN,
            "entry_move_pct": S.X_PCT,
            "pullback_frac": S.P_FRAC,
            "pullback_pct": S.X_PCT * S.P_FRAC,
            "stop_pct": S.X_PCT,
            "goal_pct": S.G_PCT,
            "hold_min": S.H_MIN,
            "trail": None,
            "positions": 1,
            "entry": "next 1m open; one position at a time",
            "raw_signals": len(raw),
            "non_overlapping_day0": len(seq),
        },
        "contest_rule": {
            "start_balance": 1000.0,
            "target": 1120.0,
            "floor": 970.0,
            "risk_pct": 0.05,
            "slot_usd": 1000.0,
            "stop_pct": 0.025,
            "sizing": "notional = min(1000, 0.05*balance/0.025) = $1,000 (slot cap)",
            "floor_check": "open worst mark and realised close",
            "fill": "plain next 1m open (1k slot)",
            "start_step_days": STEP,
        },
        "contest_walk": contest,
        "start_day_test": starts,
        "comparison_tuned_tape_224d": {
            "tape": "2026-01-01..2026-08-12, 224 days, 45 starts every 5th day",
            "contest_walk_day0": {
                "pass": pc.get("pass"),
                "result": pc.get("result"),
                "days": pc.get("days"),
                "final_balance": pc.get("final_balance"),
                "worst_balance": pc.get("worst_balance"),
                "trades_executed": pc.get("trades_executed"),
            },
            "start_day_test": {
                "starts": ps.get("starts"),
                "pass_n": ps.get("pass_n"),
                "pass_rate": ps.get("pass_rate"),
                "median_days": ps.get("median_days"),
                "best_days": ps.get("best_days"),
                "worst_days": ps.get("worst_days"),
                "floor_touches": ps.get("floor_touches"),
                "no_target": ps.get("no_target"),
                "min_worst_balance": ps.get("min_worst_balance"),
            },
        },
        "data_inventory": [
            {
                "file": "sequence_2026_12_21/race_bars_back.npz",
                "on_branch": True,
                "kind": "1-minute OHLCV price tape",
                "date_range": ["2026-01-01", "2026-09-21"],
                "days": 263,
                "coins": COINS_13,
                "coin_count": 13,
                "usable_for_price_contest": True,
                "notes": ("Tuned window used first 224 days (2026-01-01.."
                          "2026-08-12). Extra 39 days (2026-08-13..2026-09-21) "
                          "are the newest raw 1m prices on the branch and are "
                          "used for this unseen check."),
            },
            {
                "file": "sandbox/race_bars.npz",
                "on_branch": False,
                "kind": "four-month 1-minute OHLCV cache (front tape)",
                "date_range": ["2026-08-13", "2026-12-14"],
                "days": 123,
                "coins": COINS_13,
                "coin_count": 13,
                "usable_for_price_contest": False,
                "notes": ("Not tracked on branch: .gitignore excludes "
                          "sandbox/race_bars.npz. sandbox/race_build.py builds "
                          "it from sandbox/sandbox.db (untracked, also "
                          "ignored). This is the missing full four-month set."),
            },
            {
                "file": "sandbox/history_cache_front.npz",
                "on_branch": True,
                "kind": "derived 15-minute feature cache (front tape)",
                "date_range": ["2026-08-13", "2026-11-12"],
                "days": 92,
                "coins": COINS_13,
                "coin_count": 13,
                "usable_for_price_contest": False,
                "notes": ("Source race_bars.npz; read_minutes 132480 = 92 days; "
                          "full_minutes 177120 = 123 days. Holds returns/usual/"
                          "bias/spread/capacity features, no OHLC bars."),
            },
            {
                "file": "sandbox/pattern_front.npz",
                "on_branch": True,
                "kind": "derived pattern masks (front tape)",
                "date_range": ["2026-08-13", "2026-12-14"],
                "days": 123,
                "coins": COINS_13,
                "coin_count": 13,
                "usable_for_price_contest": False,
                "notes": "Source race_bars.npz; boolean pattern masks only, no prices.",
            },
            {
                "file": "sandbox/race_depth.json",
                "on_branch": True,
                "kind": "four-month depth/turnover summary",
                "date_range": ["2026-08-13", "2026-12-14"],
                "days": 123,
                "coins": COINS_13,
                "coin_count": 13,
                "usable_for_price_contest": False,
                "notes": ("Per-coin summary only (bar count, median/p10 USD, "
                          "fractions clearing 5k/25k/50k, range/roll); no OHLC "
                          "time series."),
            },
            {
                "file": "sandbox/depth_monthly.csv + sandbox/depth_summary.json",
                "on_branch": True,
                "kind": "monthly depth/turnover summary",
                "date_range": ["2026-09", "2026-12"],
                "months": ["2026-09", "2026-10", "2026-11", "2026-12"],
                "coins": 207,
                "coin_count": 207,
                "usable_for_price_contest": False,
                "notes": ("207 pairs, 607 pair-month rows; AVAX included. "
                          "Monthly turnover stats only, no 1m prices."),
            },
            {
                "file": "sandbox/rotation.csv",
                "on_branch": True,
                "kind": "daily per-pair liquidity flags",
                "date_range": ["2026-09-21", "2026-12-13"],
                "days": 84,
                "coins": 207,
                "coin_count": 207,
                "usable_for_price_contest": False,
                "notes": "Thin-hour USD and slot clearance flags only; no prices.",
            },
            {
                "file": "sandbox/rambo_scout_records/signals.db.gz",
                "on_branch": True,
                "kind": "signal event database (gzipped SQLite)",
                "date_range": ["2026-08-18", "2026-12-15"],
                "rows": 19183,
                "coins": 223,
                "coin_count": 223,
                "usable_for_price_contest": False,
                "notes": ("Event rows with price_at_signal/entry/stop/target, "
                          "not continuous 1m OHLCV; no volume tape."),
            },
        ],
        "external_references_from_repo_reports": [
            {
                "path": "OneDrive\\Documents\\WindowsPowerShell\\sandbox\\sandbox.db",
                "source": "scout_queue/reports/overwatch_search.md",
                "range": "1m bars for 13 coins from 2026-08-13; depth-hours Sep 20 - Dec 14",
                "notes": "Outside this branch and not read here; used by sandbox/race_build.py if copied to sandbox/sandbox.db.",
            },
            {
                "path": "Workspace\\kraken_scout\\ohlcv_cache.db (ohlcv)",
                "source": "scout_queue/reports/overwatch_search.md",
                "range": "1h bars, 207 pairs, 2026-09-20..2026-12-13",
                "notes": "Outside branch; hourly, not 1m.",
            },
            {
                "path": "Workspace\\kraken_scout\\scratch\\kraken_5m_long_183d.json",
                "source": "scout_queue/reports/overwatch_search.md",
                "range": "5m bars, 30 coins, 2026-05-14..2026-11-13",
                "notes": "Outside branch; 5m source, not 1m.",
            },
        ],
        "fetch_to_store_missing_front_tape": {
            "missing_file": "sandbox/race_bars.npz",
            "builder": "sandbox/race_build.py",
            "input_db": "sandbox/sandbox.db",
            "fetcher": "sandbox/backfill_1m.py",
            "commands": [
                "python sandbox/backfill_1m.py --status",
                "python sandbox/backfill_1m.py",
                "python sandbox/race_build.py",
                "git add -f sandbox/race_bars.npz",
            ],
            "notes": ("backfill_1m.py reads Kraken public Trades from 2026-08-13 "
                      "for the 13 coins and resumes from its cursor; race_build.py "
                      "writes sandbox/race_bars.npz (123 days, 2026-08-13.."
                      "2026-12-14, 13 coins). .gitignore ignores that file, so "
                      "use git add -f, or copy it to sequence_2026_12_21/."),
        },
        "verdict": {
            "unseen_data_found": True,
            "unseen_data_kind": ("39 extra days (2026-08-13..2026-09-21) in "
                                 "race_bars_back.npz, 13 coins; no separate "
                                 "tracked raw front price file"),
            "contest_pass": bool(contest["pass"]),
            "contest_result": contest["result"],
            "contest_days": contest["days"],
            "start_pass_n": starts["pass_n"],
            "start_total": starts["starts"],
            "elapsed_s": round(time.time() - t0, 3),
        },
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    print(json.dumps(doc["verdict"], indent=2))
    print("contest_walk", {k: contest[k] for k in (
        "pass", "result", "days", "final_balance", "worst_balance",
        "trades_executed", "floor_touch")})
    print("start_day_test", {k: starts[k] for k in (
        "starts", "pass_n", "pass_rate", "resolved_starts",
        "resolved_pass_rate", "median_days", "best_days", "worst_days",
        "floor_touches", "no_target", "no_trades", "mean_worst_balance",
        "min_worst_balance")})
    for r in starts["per_start"]:
        print(" start", r["start_day"], r["start_date"], r["result"],
              "days", r["days"], "worst", r["worst_balance"],
              "trades", r["trades_executed"], "final", r["final_balance"],
              "avail", r["tape_days_available"])
    print("raw signals", len(raw), "seq day0", len(seq),
          "valid bars", valid_bars, "volume bars", v_bars)
    print("wrote", OUT_JSON)


if __name__ == "__main__":
    main()
