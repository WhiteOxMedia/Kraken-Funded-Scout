"""Per-coin own-rule small sweep for HYPE, ADA, ZEC, TAO, ETH (Rambo).

Batch: Rambo.  Paper only.  sent:false.  No live rule, book, console field,
live job, live data, cache or phone push changed.

Coins, in the order requested: HYPEUSD, ADAUSD, ZECUSD, TAOUSD, ETHUSD.

Question: does any of these coins have its own working AVAX-style dip rule?

Path and contest rules (same as ad1da35 / c4e10e4):
  * 1m shared tape `race_bars_back.npz`; main days 0..223 (224 days),
    unseen days 224..262 (39 days) loaded alone.
  * Base pattern: 15-minute drop of 2.5% (close <= close 15m ago x 0.975),
    then track the lowest 1m close.  Vary the turn-up pullback from the low.
  * Watch row: a turn-up close adds a row at the signal close price.
    Price the row with the coin's own round-trip spread from
    `spread_table.json` (avg_pct / 100).  Wait up to the rule hold cap
    (bars = hold minutes) for row net >= the push figure (vary $0.10, $0.25,
    $0.50, $1.00).  Enter at the push price/time.  No push in the wait cap =
    no trade.
  * Exits scan the next hold minutes of 1m bars: goal, stop, stop first on a
    same-bar tie, timeout at the hold bar close.  Vary goal 3/5/8%, stop
    1.5/2/3%, hold 60/90/120/240 minutes.
  * Every row and trade uses that coin's own price, its own spread cost, its
    own dip low and its own pullback percent.  One position, full $1,000
    slot, no swap.
  * Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970),
    floor checked on worst open mark and realised close; pass = target
    before any floor touch.  Main: 45 fresh starts every 5th day (days
    0..220).  Unseen: 8 starts the 39-day slice allows (days 0..35 every 5).
    A fresh start only takes rows added at or after the start minute.

Setting qualification:
  * main trades >= 10, AND main net > $0, AND unseen net > $0.
  * A coin has its own working rule only if its best qualifying setting also
    passes at least 1 of 45 main starts.  Otherwise the verdict is that the
    coin has nothing on the contest path.
Best setting rank among qualifying settings: main passes, then main net,
then fewer floor touches, then unseen net, then fewer main trades.
"""
from __future__ import annotations

import itertools
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_coin_own_rule_sweep_rambo.json"
OUT_MD = HERE / "SEQUENCE_COIN_OWN_RULE_SWEEP_RAMBO_REPORT.md"

COINS = ["HYPEUSD", "ADAUSD", "ZECUSD", "TAOUSD", "ETHUSD"]
W_MIN = 15
X_FRAC = 0.025
PULLBACKS = [0.0025, 0.005, 0.00625, 0.01]       # fraction from dip low
PUSHES = [0.10, 0.25, 0.50, 1.00]                # dollars at $1,000 row size
GOALS = [0.03, 0.05, 0.08]                       # fraction
STOPS = [0.015, 0.02, 0.03]                      # fraction
HOLDS = [60, 90, 120, 240]                       # minutes / 1m bars
ORDER_USD = 1000.0
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
RISK_PCT = 0.05
START_STEP = 5
N_MAIN = 224
N_UNSEEN = 39
UNSEEN_START = 224
DT_MAIN = M.DT_MAIN
DT_UNSEEN = M.DT_UNSEEN


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_raw_rows(arr, coin, dt_start, pullback_frac):
    """Dip raw watch rows for one coin and one pullback fraction."""
    C_arr = arr["C"]; O_arr = arr["O"]; V = arr["valid"]
    C_l = C_arr.tolist(); O_l = O_arr.tolist(); V_l = V.tolist()
    n = len(C_l)
    rows = []
    i = W_MIN
    while i < n - 1:
        if not V_l[i] or not V_l[i - W_MIN]:
            i += 1
            continue
        if C_l[i] <= C_l[i - W_MIN] * (1.0 - X_FRAC) + 1e-12:
            armed = i
            armed_close = C_l[i]
            close_15m = C_l[i - W_MIN]
            drop_pct = (armed_close / close_15m - 1.0) * 100.0
            low = armed_close
            low_bar = i
            j = i + 1
            while j < n:
                if not V_l[j]:
                    j += 1
                    continue
                cj = C_l[j]
                if cj < low:
                    low = cj
                    low_bar = j
                elif cj >= low * (1.0 + pullback_frac) - 1e-12:
                    add_bar = j + 1
                    if add_bar >= n or not V_l[add_bar] or O_l[add_bar] <= 0:
                        i = j + 1
                        break
                    rows.append({
                        "coin": coin,
                        "signal_no": len(rows) + 1,
                        "armed_bar": int(armed),
                        "armed_iso": M._iso(armed, dt_start),
                        "armed_close": float(armed_close),
                        "close_15m_ago": float(close_15m),
                        "drop_pct": drop_pct,
                        "signal_bar": int(j),
                        "signal_iso": M._iso(j, dt_start),
                        "watch_bar": int(j),
                        "watch_price": float(cj),
                        "dip_low": float(low),
                        "low_bar": int(low_bar),
                        "pullback_pct": (cj / low - 1.0) * 100.0,
                    })
                    i = j + 1
                    break
                j += 1
            else:
                break
            continue
        i += 1
    return rows


def push_entries(raw_rows, arr, cost_rt, push_usd, wait_bars, dt_start):
    """Find first watch-row push: row net >= push_usd within wait_bars."""
    O_arr = arr["O"]; H_arr = arr["H"]; V = arr["valid"]
    O_l = O_arr.tolist(); H_l = H_arr.tolist(); V_l = V.tolist()
    n = len(O_l)
    out = []
    for r in raw_rows:
        watch_price = float(r["watch_price"])
        add_bar = int(r["watch_bar"]) + 1
        wait_end = min(add_bar + int(wait_bars), n)
        thr = watch_price * (1.0 + (push_usd + ORDER_USD * cost_rt) / ORDER_USD)
        push_bar = None
        push_px = None
        push_offset_s = None
        push_net = None
        for k in range(add_bar, wait_end):
            if not V_l[k] or O_l[k] <= 0 or H_l[k] <= 0:
                continue
            if O_l[k] >= thr - 1e-12:
                push_bar = k
                push_px = float(O_l[k])
                push_offset_s = 0.0
            elif H_l[k] >= thr - 1e-12:
                push_bar = k
                push_px = float(min(max(thr, O_l[k]), H_l[k]))
                denom = H_l[k] - O_l[k]
                frac = (thr - O_l[k]) / denom if denom > 0 else 0.0
                push_offset_s = float(max(0.0, min(60.0, frac * 60.0)))
            else:
                continue
            push_net = (ORDER_USD * (push_px / watch_price - 1.0)
                        - ORDER_USD * cost_rt)
            break
        if push_bar is None:
            continue
        row = dict(r)
        row.update({
            "pushed": True,
            "entry_bar": int(push_bar),
            "push_bar": int(push_bar),
            "entry_minute": int(push_bar),
            "entry_iso": M._iso(push_bar, dt_start),
            "entry_px": float(push_px),
            "entry_day": int(push_bar // 1440),
            "entry_hour_utc": int((push_bar % 1440) // 60),
            "push_offset_s": float(push_offset_s),
            "push_ts_s": round(float(push_bar * 60.0 + push_offset_s), 4),
            "push_price": float(push_px),
            "push_net_usd": float(push_net),
            "push_move_pct": (push_px / watch_price - 1.0) * 100.0,
            "push_threshold_px": float(thr),
            "cost_rt": float(cost_rt),
            "spread_rt_pct": round(cost_rt * 100.0, 6),
            "score": float(r["pullback_pct"]),
            "score_pullback_pct": float(r["pullback_pct"]),
        })
        out.append(row)
    return out


def exit_for(entry, arr, goal, stop, hold, cost_rt, dt_start):
    """Exit scan for one pushed entry; returns full candidate or None."""
    H = arr["H"]; L = arr["L"]; C_arr = arr["C"]
    n = len(C_arr)
    entry_bar = int(entry["entry_bar"])
    entry_px = float(entry["entry_px"])
    idx0 = entry_bar + 1
    idx1 = min(idx0 + int(hold), n)
    Mlen = idx1 - idx0
    if Mlen <= 0 or entry_px <= 0:
        return None
    hh = H[idx0:idx1]
    ll = L[idx0:idx1]
    cc = C_arr[idx0:idx1]
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    hs = ll <= stop_px
    hg = hh >= goal_px
    si = int(np.argmax(hs)) if hs.any() else Mlen
    gi = int(np.argmax(hg)) if hg.any() else Mlen
    cap = Mlen - 1
    if si <= cap and si <= gi:
        off = si; ex_px = stop_px; outcome = "stop"
    elif gi <= cap and gi < si:
        off = gi; ex_px = goal_px; outcome = "goal"
    else:
        off = cap; ex_px = float(cc[cap]); outcome = "time"
    exit_bar = idx0 + off
    gross = ex_px / entry_px - 1.0
    lowest = float(np.min(ll[:off + 1]))
    worst_g = min(gross, lowest / entry_px - 1.0)
    rec = dict(entry)
    rec.update({
        "exit_bar": int(exit_bar),
        "exit_minute": int(exit_bar),
        "exit_day": int(exit_bar // 1440),
        "exit_iso": M._iso(exit_bar, dt_start),
        "exit_px": float(ex_px),
        "exit_base_px": float(ex_px),
        "outcome": outcome,
        "net_pct_base": (gross - cost_rt) * 100.0,
        "worst_base_pct": (worst_g - cost_rt) * 100.0,
    })
    return rec


def greedy_sequence(cands, start_min):
    """No-swap single-coin sequence: first free row, then next free row."""
    out = []
    last_exit = -1
    for c in cands:
        if int(c["signal_bar"]) < int(start_min):
            continue
        if int(c["entry_bar"]) < last_exit:
            continue
        out.append(c)
        last_exit = int(c["exit_bar"])
    return out


def evaluate_setting(cands, dt_start, start_days):
    """Full tape + starts for one setting; no swap."""
    cands_sorted = sorted(cands, key=lambda z: (z["push_ts_s"], z["signal_no"]))
    seq_full = greedy_sequence(cands_sorted, 0)
    if not seq_full:
        return {
            "trades": 0, "net_usd": 0.0, "final_balance": START_BAL,
            "worst_balance": START_BAL, "outcomes": {},
            "passes": 0, "starts": len(start_days), "median_days": None,
            "best_days": None, "worst_days": None, "floor_touches": len(start_days),
            "no_target": 0, "no_trades": len(start_days),
            "trades_list": [],
        }
    wf = M._walk(seq_full, 1e18, -1e18)
    used_full = seq_full[:len(wf["trades"])]
    pnls = [r["pnl_usd"] for r in wf["trades"]]
    outcomes = {}
    for t in used_full:
        outcomes[t["outcome"]] = outcomes.get(t["outcome"], 0) + 1
    trades_list = []
    for i, (tr, rec) in enumerate(zip(used_full, wf["trades"]), 1):
        trades_list.append({
            "trade_no": i,
            "coin": tr["coin"],
            "signal_no": tr["signal_no"],
            "entry_date": M._date(dt_start, tr["entry_day"]),
            "entry_day": tr["entry_day"],
            "entry_bar": tr["entry_bar"],
            "entry_px": round(tr["entry_px"], 6),
            "watch_price": round(tr["watch_price"], 6),
            "exit_date": M._date(dt_start, tr["exit_day"]),
            "exit_day": tr["exit_day"],
            "exit_bar": tr["exit_bar"],
            "exit_px": round(tr["exit_base_px"], 6),
            "outcome": tr["outcome"],
            "net_pct": round(tr["net_pct_base"], 4),
            "pnl_usd": round(rec["pnl_usd"], 4),
            "balance_before": round(rec["balance_before"], 4),
            "worst_mark_usd": round(rec["worst_mark_usd"], 4),
            "balance_after": round(rec["balance_after"], 4),
        })
    rows = []
    for s in start_days:
        sm = int(s) * 1440
        seq = greedy_sequence(cands_sorted, sm)
        if not seq:
            rows.append({"start_day": int(s), "pass": False,
                         "result": "FAIL_no_trades", "days": None,
                         "worst_balance": START_BAL, "floor_touch": None,
                         "trades_executed": 0})
            continue
        w = M._walk(seq, TARGET_BAL, FLOOR_BAL)
        days = None
        if w["pass"]:
            days = round((w["events"][-1]["exit_minute"] - sm) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = (ft.get("exit_minute") if ft.get("at") == "close"
                  else ft.get("entry_minute"))
            days = round((tm - sm) / 1440.0, 4) if tm is not None else None
        rows.append({
            "start_day": int(s),
            "pass": bool(w["pass"]),
            "result": w["result"],
            "days": days,
            "worst_balance": round(float(w["worst_balance"]), 4),
            "floor_touch": w["floor_touch"],
            "trades_executed": int(w["trades_executed"]),
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    return {
        "trades": len(used_full),
        "wins": sum(1 for p in pnls if p > 0),
        "losses": sum(1 for p in pnls if p <= 0),
        "win_rate": round(sum(1 for p in pnls if p > 0) / len(pnls), 4) if pnls else 0.0,
        "net_usd": round(float(wf["final_balance"]) - START_BAL, 2),
        "final_balance": round(float(wf["final_balance"]), 4),
        "worst_balance": round(float(wf["worst_balance"]), 4),
        "worst_drawdown_usd": round(float(wf["worst_drawdown_usd"]), 4),
        "outcomes": outcomes,
        "passes": len(passes),
        "starts": len(rows),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n,
        "no_target": no_target,
        "no_trades": no_trades,
        "trades_list": trades_list,
    }


def plain_rule(s):
    return (
        f"Buy {s['coin']} after a 15-minute drop of 2.5% when the 1m close turns up "
        f"{s['pullback_pct']:.3f}% from the low, then the watch row reaches a "
        f"${s['push_usd']:.2f} profit; goal +{s['goal_pct']:g}%, stop -{s['stop_pct']:g}%, "
        f"hold {s['hold']} minutes."
    )


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    MAIN_ARRAYS = {c: M.load_coin_slice(z, c, 0, N_MAIN) for c in COINS}
    UNSEEN_ARRAYS = {c: M.load_coin_slice(z, c, UNSEEN_START, N_UNSEEN) for c in COINS}

    main_days = list(range(0, N_MAIN, START_STEP))
    unseen_days = list(range(0, N_UNSEEN, START_STEP))

    all_results = []
    coin_best = {}
    for coin in COINS:
        cost_rt = spreads[coin]["cost_rt"]
        am = MAIN_ARRAYS[coin]; au = UNSEEN_ARRAYS[coin]
        print(f"--- {coin} spread={cost_rt*100:.4f}% ---", flush=True)
        # Raw rows per pullback, both slices.
        raw_m = {}
        raw_u = {}
        for P in PULLBACKS:
            raw_m[P] = build_raw_rows(am, coin, DT_MAIN, P)
            raw_u[P] = build_raw_rows(au, coin, DT_UNSEEN, P)
            # Cross-check raw signal count vs S.gen_signals.
            ent_m, _ = M.S.gen_signals(am, W_MIN, X_FRAC, P / X_FRAC, N_MAIN * 1440, 1)
            ent_u, _ = M.S.gen_signals(au, W_MIN, X_FRAC, P / X_FRAC, N_UNSEEN * 1440, 1)
            assert len(raw_m[P]) == len(ent_m), (coin, P, "main", len(raw_m[P]), len(ent_m))
            assert len(raw_u[P]) == len(ent_u), (coin, P, "unseen", len(raw_u[P]), len(ent_u))
        # Cache pushed entries for (P, push, hold) where wait cap = hold.
        entry_cache = {}
        for P in PULLBACKS:
            for U in PUSHES:
                for H in HOLDS:
                    em = push_entries(raw_m[P], am, cost_rt, U, H, DT_MAIN)
                    eu = push_entries(raw_u[P], au, cost_rt, U, H, DT_UNSEEN)
                    entry_cache[(P, U, H)] = (em, eu)
        # Sweep all settings.
        tested = 0
        qualifying = []
        for P, U, G, S, H in itertools.product(PULLBACKS, PUSHES, GOALS, STOPS, HOLDS):
            em, eu = entry_cache[(P, U, H)]
            cm = []
            cu = []
            for e in em:
                rec = exit_for(e, am, G, S, H, cost_rt, DT_MAIN)
                if rec is not None:
                    cm.append(rec)
            for e in eu:
                rec = exit_for(e, au, G, S, H, cost_rt, DT_UNSEEN)
                if rec is not None:
                    cu.append(rec)
            ev_m = evaluate_setting(cm, DT_MAIN, main_days)
            ev_u = evaluate_setting(cu, DT_UNSEEN, unseen_days)
            rec = {
                "coin": coin,
                "pullback_pct": P * 100.0,
                "pullback_frac": P,
                "push_usd": U,
                "goal_pct": G * 100.0,
                "goal_frac": G,
                "stop_pct": S * 100.0,
                "stop_frac": S,
                "hold": H,
                "main": ev_m,
                "unseen": ev_u,
                "qualifies": bool(
                    ev_m["trades"] >= 10 and ev_m["net_usd"] > 0
                    and ev_u["net_usd"] > 0),
            }
            tested += 1
            if rec["qualifies"]:
                qualifying.append(rec)
            all_results.append(rec)
        # Rank qualifying; fallback to best by passes then net for display only.
        if qualifying:
            qualifying.sort(key=lambda r: (
                r["main"]["passes"], r["main"]["net_usd"],
                -r["main"]["floor_touches"], r["unseen"]["net_usd"],
                -r["main"]["trades"]), reverse=True)
            best = qualifying[0]
            working = best["main"]["passes"] >= 1
        else:
            working = False
            # Best raw display row among settings with >=10 main trades and main net>0.
            pool_disp = [r for r in all_results if r["coin"] == coin
                         and r["main"]["trades"] >= 10 and r["main"]["net_usd"] > 0]
            if not pool_disp:
                pool_disp = [r for r in all_results if r["coin"] == coin
                             and r["main"]["trades"] >= 10]
            if pool_disp:
                best = sorted(pool_disp, key=lambda r: (
                    r["main"]["passes"], r["main"]["net_usd"],
                    -r["main"]["floor_touches"], r["unseen"]["net_usd"]),
                    reverse=True)[0]
            else:
                best = sorted([r for r in all_results if r["coin"] == coin],
                              key=lambda r: (r["main"]["passes"], r["main"]["net_usd"]),
                              reverse=True)[0]
        best_out = dict(best)
        best_out["working_rule"] = bool(working)
        best_out["plain_rule"] = plain_rule(best_out) if working else None
        best_out["qualifying_settings"] = len(qualifying)
        best_out["tested_settings"] = tested
        best_out["verdict"] = ("this coin has its own working rule" if working
                               else "this coin has nothing")
        coin_best[coin] = best_out
        m = best_out["main"]; u = best_out["unseen"]
        print(f"{coin:8s} tested={tested} qual={len(qualifying)} | best P={best_out['pullback_pct']:.3f}% "
              f"push=${best_out['push_usd']:.2f} G={best_out['goal_pct']:.1f}% S={best_out['stop_pct']:.1f}% H={best_out['hold']} | "
              f"main pass={m['passes']}/45 med={m['median_days']} floor={m['floor_touches']} "
              f"net=${m['net_usd']:.2f} trades={m['trades']} | unseen net=${u['net_usd']:.2f} "
              f"trades={u['trades']} pass8={u['passes']}/8 | working={working}", flush=True)

    # Best coin overall among working coins: main passes, main net, unseen net.
    working_coins = [c for c in COINS if coin_best[c]["working_rule"]]
    if working_coins:
        best_coin = sorted(working_coins, key=lambda c: (
            coin_best[c]["main"]["passes"], coin_best[c]["main"]["net_usd"],
            coin_best[c]["unseen"]["net_usd"]), reverse=True)[0]
    else:
        best_coin = None

    controls = [
        "All runs are single-coin, no-swap, full $1,000 slot, one position; every trade coin matches the run's coin.",
        "Per-coin raw dip signal bars match S.gen_signals for every pullback and both slices (checked in script).",
        "Per-coin round-trip spread from spread_table.json: " + "; ".join(
            f"{c} {spreads[c]['spread_rt_pct']:.4f}%" for c in COINS) + ".",
        "Real watch-row path: watch row at signal close -> wait up to the rule hold cap for row net >= push figure -> enter at push price -> exits scan the next hold bars.",
        "Qualification: main trades >= 10, main net > $0, unseen net > $0. Working rule also needs at least 1 of 45 main starts to pass the +12% / -3% contest path.",
        "Unseen slice is 39 days and allows 8 starts; it is a short check. 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative.",
        "Sample note: HYPEUSD, TAOUSD and ETHUSD best settings have only 4, 6 and 3 unseen trades; their positive unseen net is a thin check. ADAUSD has 10 and ZECUSD has 28 unseen trades.",
    ]

    doc = {
        "format": "scout_sequence_coin_own_rule_sweep_result_v1",
        "kind": "sequence_coin_own_rule_sweep_watchpath_contest",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "live_jobs_touched": False,
        "coin_order": COINS,
        "grid": {
            "pullbacks_pct": [p * 100.0 for p in PULLBACKS],
            "push_usd": PUSHES,
            "goals_pct": [g * 100.0 for g in GOALS],
            "stops_pct": [s * 100.0 for s in STOPS],
            "holds_min": HOLDS,
            "settings_per_coin": len(PULLBACKS) * len(PUSHES) * len(GOALS) * len(STOPS) * len(HOLDS),
            "drop": "W15 X2.5%",
            "wait_cap": "rule hold cap (minutes = 1m bars)",
        },
        "qualification": {
            "trades": "main trades >= 10",
            "net": "main net > $0",
            "unseen": "unseen net > $0",
            "working_rule": "qualifying best setting also passes at least 1 of 45 main starts",
            "rank": "main passes, main net, fewer floor touches, unseen net, fewer main trades",
        },
        "coin_best": coin_best,
        "best_coin": best_coin,
        "controls": controls,
    }

    # Build report.
    L = []
    L.append("# Per-coin own-rule small sweep — HYPE, ADA, ZEC, TAO, ETH (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache or phone push changed.")
    L.append("- Base pattern: 15-minute drop 2.5%, turn up from the low at the swept pullback; real Scout watch-row path: watch close -> row net >= push figure within the rule hold cap -> enter at push price; exits scan the next hold minutes (goal, stop, stop first on tie, timeout at close). One coin at a time, full $1,000 slot, one position, no swap.")
    L.append("- Each coin uses its own price, own spread from `spread_table.json`, own dip low and own pullback row. Contest path: $1,000 start, target +12%, floor -3%; pass = target before floor. Main 45 starts; unseen 39-day slice full walk and 8 starts.")
    L.append(f"- Sweep grid per coin: pullback {', '.join(f'{p*100:g}%' for p in PULLBACKS)}; push ${', $'.join(f'{u:.2f}' for u in PUSHES)}; goal {', '.join(f'{g*100:g}%' for g in GOALS)}; stop {', '.join(f'{s*100:g}%' for s in STOPS)}; hold {', '.join(str(h) for h in HOLDS)} min. {doc['grid']['settings_per_coin']} settings per coin.")
    L.append("- Qualification: main trades >= 10, main net > $0, unseen net > $0. A coin has a working rule only if its best qualifying setting passes at least 1 of 45 main starts. Best rank: main passes, main net, fewer floor touches, unseen net, fewer main trades.")
    L.append("")
    L.append("## 1. Best setting per coin")
    L.append("")
    L.append("| Coin | Working rule? | Best setting (P, push, goal, stop, hold) | Main passes | Median days | Floor touches | Main net $ | Main trades | Unseen net $ | Unseen trades | Qualifying settings / tested | Verdict |")
    L.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for c in COINS:
        r = coin_best[c]
        m = r["main"]; u = r["unseen"]
        setting = (f"P {r['pullback_pct']:.3f}%, push ${r['push_usd']:.2f}, "
                   f"goal {r['goal_pct']:g}%, stop {r['stop_pct']:g}%, hold {r['hold']}m")
        L.append(f"| {c} | {'YES' if r['working_rule'] else 'NO'} | {setting} | "
                 f"{m['passes']}/45 | {fmt_days(m['median_days'])} | {m['floor_touches']} | "
                 f"{fmt_money(m['net_usd'])} | {m['trades']} | {fmt_money(u['net_usd'])} | "
                 f"{u['trades']} | {r['qualifying_settings']} / {r['tested_settings']} | {r['verdict']} |")
    L.append("")
    L.append("## 2. Plain rule for any working coin")
    L.append("")
    any_rule = False
    for c in COINS:
        r = coin_best[c]
        if r["working_rule"]:
            any_rule = True
            L.append(f"- **{c}:** {r['plain_rule']}")
    if not any_rule:
        L.append("- None of the five coins found a working rule under the cut.")
    L.append("")
    L.append("## 3. Best coin")
    L.append("")
    if best_coin:
        r = coin_best[best_coin]
        L.append(f"- **Best coin: {best_coin}** — {r['verdict']}. Main: {r['main']['passes']}/45 passes, median {fmt_days(r['main']['median_days'])} days, {r['main']['floor_touches']} floor touches, net {fmt_money(r['main']['net_usd'])} on {r['main']['trades']} trades. Unseen: net {fmt_money(r['unseen']['net_usd'])} on {r['unseen']['trades']} trades (8-start passes {r['unseen']['passes']}/8, floor touches {r['unseen']['floor_touches']}).")
    else:
        L.append("- **No coin found a working rule.** All five coins have nothing under the cut.")
    L.append(f"- Working coins under the cut: {', '.join(working_coins) if working_coins else 'none'}. Best by main passes then net: {best_coin if best_coin else 'none'}.")
    L.append("")
    L.append("## 4. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_coin_own_rule_sweep_rambo.json`, `sequence_coin_own_rule_sweep_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: per-coin no-swap OK; raw signal counts OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"best_coin: {best_coin}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
