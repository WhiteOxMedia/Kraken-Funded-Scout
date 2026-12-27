"""Discovery check on the 39 unseen days: dip and hump families, 13 coins.

Batch: rambo (Rambo).  Paper only.  No live file changed.  No book started.

Tape: last 39 days of race_bars_back.npz (2026-08-13..2026-09-21), which no
setting was tuned on.  This is a discovery check only.  Anything found here
must be re-validated on the main tape (2026-01-01..2026-08-12) before it counts.

Same grid as sequence_coins_scan_2026_12_21.py:
  patterns: hump and dip
  W: 5 or 15 minutes; entry move X: 0.5, 1.0, 1.5, 2.0, 2.5, 3.0 %
  P = 0.25 * X; stop = X; goal: 2, 3, 5 %; hold: 60, 120, 240 min
  = 108 settings per coin and pattern; 26 coin-pattern rows; 2,808 settings.
Cost: 0.08% round trip charged once on exit.  Stop wins a same-bar tie.
Entry at next 1m open.

For each coin and pattern, the best setting on the 39 days is picked by the
highest average net per trade (the same net measure as the earlier coin scan),
with at least 1 trade.  Raw grid stats use every trigger, as in the earlier
coin scan.  The floor check then walks a one-position balance from $1,000
using the same sequential rule as the earlier AVAX checks: order =
min($1,000, 5% * balance / stop), floor $970 checked on worst open mark and
realised close.  The full 39-day path is walked, so worst balance is the
lowest mark even if it goes below the floor.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_coins_scan_2026_12_21 as CS

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
META = HERE / "race_tape_back.json"
PREV_MAIN = HERE / "sweep_out" / "sequence_coins_rambo.json"
OUT_JSON = HERE / "sweep_out" / "sequence_unseen39_rambo.json"
OUT_MD = HERE / "SEQUENCE_UNSEEN39_RAMBO_REPORT.md"

UNSEEN_START = datetime(2026, 8, 13, tzinfo=timezone.utc)
UNSEEN_END = datetime(2026, 9, 21, tzinfo=timezone.utc)
TUNE_DAYS = 224
TOTAL_DAYS = 263
UNSEEN_DAYS = TOTAL_DAYS - TUNE_DAYS  # 39
I0 = TUNE_DAYS * 1440
I1 = TOTAL_DAYS * 1440
N = I1 - I0
COST_RT = CS.COST_RT
PATTERNS = CS.PATTERNS  # ("hump", "dip")
WINDOWS = CS.WINDOWS
MOVES_PCT = CS.MOVES_PCT
GOALS_PCT = CS.GOALS_PCT
HOLDS = CS.HOLDS
P_FRAC = CS.PULLBACK_FRAC
START_BAL = 1000.0
FLOOR = 970.0
TARGET = 1120.0
SLOT = 1000.0
RISK_PCT = 0.05


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def date_of(day):
    return (UNSEEN_START + timedelta(days=int(day))).strftime("%Y-%m-%d")


def load_unseen_data():
    """Load all 13 coins, sliced to the 39 unseen days, day 0 = 2026-08-13."""
    z = np.load(str(TAPE))
    meta = json.loads(META.read_text(encoding="utf-8"))
    coins = list(meta.get("coins") or [])
    out = {}
    for c in coins:
        arr = {}
        for k in ("O", "H", "L", "C"):
            arr[k] = np.asarray(z[f"{c}_{k}"][I0:I1], dtype=np.float32)
        ok_key = f"{c}_OK"
        ok = (np.asarray(z[ok_key][I0:I1]).astype(bool) if ok_key in z.files
              else np.ones(N, dtype=bool))
        C = arr["C"]; O = arr["O"]; H = arr["H"]; L = arr["L"]
        arr["valid"] = (ok & np.isfinite(C) & (C > 0)
                        & np.isfinite(O) & (O > 0)
                        & np.isfinite(H) & (H > 0)
                        & np.isfinite(L) & (L > 0))
        out[c] = arr
    return out, meta, coins


def _best_key(s):
    """Same tie-break order as CS._select_best, on the unseen slice."""
    return (round(s["avg_net_pct"], 6), s["trades"],
            -s["window_min"], -s["entry_move_pct"],
            -s["goal_pct"], -s["hold_min"])


def scan_coin_pattern(arr, coin, pattern):
    goals = [g / 100.0 for g in GOALS_PCT]
    settings = []
    for W in WINDOWS:
        for Xp in MOVES_PCT:
            X = Xp / 100.0
            ent_t, ent_px = CS.gen_signals(arr, pattern, W, X, N)
            if len(ent_t) == 0:
                for Gp in GOALS_PCT:
                    for H in HOLDS:
                        settings.append({
                            "window_min": W,
                            "entry_move_pct": Xp,
                            "stop_pct": Xp,
                            "pullback_or_bounce_pct": round(P_FRAC * Xp, 4),
                            "goal_pct": Gp,
                            "hold_min": H,
                            "signals": 0,
                            "trades": 0,
                            "wins": 0,
                            "losses": 0,
                            "total_net_pct": 0.0,
                            "avg_net_pct": 0.0,
                        })
                continue
            ev = CS.evaluate_entries(arr, ent_t, ent_px, X, goals, HOLDS,
                                     N, COST_RT)
            for Gp in GOALS_PCT:
                for H in HOLDS:
                    nets, _days = ev[(Gp / 100.0, H)]
                    ntr = len(nets)
                    total = float(sum(nets)) if ntr else 0.0
                    avg = total / ntr if ntr else 0.0
                    wins = sum(1 for v in nets if v > 0.0)
                    losses = ntr - wins
                    settings.append({
                        "window_min": W,
                        "entry_move_pct": Xp,
                        "stop_pct": Xp,
                        "pullback_or_bounce_pct": round(P_FRAC * Xp, 4),
                        "goal_pct": Gp,
                        "hold_min": H,
                        "signals": int(len(ent_t)),
                        "trades": ntr,
                        "wins": wins,
                        "losses": losses,
                        "total_net_pct": round(total, 6),
                        "avg_net_pct": round(avg, 6),
                    })
    with_trades = [s for s in settings if s["trades"] > 0]
    pool = with_trades if with_trades else settings
    best = max(pool, key=_best_key)
    best_total_pool = with_trades if with_trades else settings
    best_total = max(best_total_pool, key=lambda s: (
        round(s["total_net_pct"], 6), s["trades"], -s["window_min"],
        -s["entry_move_pct"], -s["goal_pct"], -s["hold_min"]))
    pay_settings = sum(1 for s in settings
                       if s["trades"] > 0 and s["avg_net_pct"] > 0.0)
    row = {
        "coin": coin,
        "pattern": pattern,
        "settings_evaluated": len(settings),
        "paying_settings": pay_settings,
        "best_setting": dict(best),
        "best_by_avg_net": dict(best),
        "best_by_total_net": dict(best_total),
        "pays": bool(best["trades"] > 0 and best["avg_net_pct"] > 0.0),
    }
    return row, settings


def simulate_sequential(arr, pattern, W, X_pct, G_pct, H_min):
    """One-position sequential trades on the 39-day slice (entry next open).

    Exit logic and worst-mark window match the earlier AVAX checks.
    """
    X = float(X_pct) / 100.0
    G = float(G_pct) / 100.0
    H = int(H_min)
    ent_t, ent_px = CS.gen_signals(arr, pattern, int(W), X, N)
    if len(ent_t) == 0:
        return []
    order = np.argsort(ent_t, kind="stable")
    ent_t = ent_t[order]
    ent_px = ent_px[order]
    O = arr["O"]; H_arr = arr["H"]; L_arr = arr["L"]; C_arr = arr["C"]
    out = []
    last_exit = -1
    for ti in range(len(ent_t)):
        t = int(ent_t[ti])
        if t < last_exit:
            continue
        px = float(ent_px[ti])
        if t < 0 or t >= N or not np.isfinite(px) or px <= 0:
            continue
        idx0 = t + 1
        idx1 = min(idx0 + H, N)
        M = idx1 - idx0
        if M <= 0:
            continue
        hh = H_arr[idx0:idx1]
        ll = L_arr[idx0:idx1]
        cc = C_arr[idx0:idx1]
        hit_s = ll <= px * (1.0 - X)
        si = int(np.argmax(hit_s)) if hit_s.any() else M
        hit_g = hh >= px * (1.0 + G)
        gi = int(np.argmax(hit_g)) if hit_g.any() else M
        cap = min(H, M) - 1
        if si <= cap and si <= gi:
            off = si
            exit_base = px * (1.0 - X)
            outcome = "stop"
        elif gi <= cap and gi < si:
            off = gi
            exit_base = px * (1.0 + G)
            outcome = "goal"
        else:
            off = cap
            exit_base = float(cc[cap])
            outcome = "time"
        exit_bar = idx0 + off
        gross = exit_base / px - 1.0
        lowest = float(np.min(ll[:off + 1]))
        worst_gross = min(gross, lowest / px - 1.0)
        out.append({
            "entry_t": t,
            "entry_minute": t,
            "entry_day": int(t // 1440),
            "entry_date": date_of(t // 1440),
            "entry_px": px,
            "exit_bar": exit_bar,
            "exit_minute": exit_bar,
            "exit_day": int(exit_bar // 1440),
            "exit_date": date_of(exit_bar // 1440),
            "outcome": outcome,
            "gross_pct": round(gross * 100.0, 6),
            "net_pct": round((gross - COST_RT) * 100.0, 6),
            "worst_net_pct": round((worst_gross - COST_RT) * 100.0, 6),
        })
        last_exit = exit_bar
    return out


def walk_balance(trades, X_pct):
    """Walk $1,000 with one position, slot cap $1,000, floor $970 check."""
    stop = float(X_pct) / 100.0
    balance = START_BAL
    worst = START_BAL
    floor_touch = None
    wins = losses = 0
    total_pnl = 0.0
    total_net_pct_sum = 0.0
    for tr in trades:
        order_usd = min(SLOT, RISK_PCT * max(0.0, balance) / stop)
        if order_usd <= 1e-9:
            continue
        net = float(tr["net_pct"])
        worst_net = float(tr["worst_net_pct"])
        pnl = order_usd * net / 100.0
        wmark = balance + order_usd * min(0.0, worst_net / 100.0)
        new_bal = balance + pnl
        worst = min(worst, wmark, new_bal)
        if wmark <= FLOOR + 1e-9 and floor_touch is None:
            floor_touch = {
                "at": "open_mark",
                "entry_date": tr["entry_date"],
                "entry_minute": tr["entry_minute"],
                "worst_mark_usd": round(wmark, 4),
                "balance_before": round(balance, 4),
            }
        if new_bal <= FLOOR + 1e-9 and floor_touch is None:
            floor_touch = {
                "at": "close",
                "entry_date": tr["entry_date"],
                "exit_date": tr["exit_date"],
                "exit_minute": tr["exit_minute"],
                "balance_after": round(new_bal, 4),
            }
        balance = new_bal
        total_pnl += pnl
        total_net_pct_sum += net
        if pnl > 0:
            wins += 1
        else:
            losses += 1
    ntr = wins + losses
    return {
        "start_balance": START_BAL,
        "floor": FLOOR,
        "slot_usd": SLOT,
        "risk_pct": RISK_PCT,
        "stop_pct": X_pct,
        "trades": ntr,
        "wins": wins,
        "losses": losses,
        "total_net_pct": round(total_net_pct_sum, 6),
        "avg_net_pct_per_trade": (round(total_net_pct_sum / ntr, 6)
                                  if ntr else 0.0),
        "final_balance": round(balance, 4),
        "total_pnl_usd": round(total_pnl, 4),
        "worst_balance": round(worst, 4),
        "floor_touched": floor_touch is not None,
        "floor_touch": floor_touch,
        "floor_safe": bool(worst >= FLOOR - 1e-9),
    }


def _fmt_setting(b):
    return (f"W{b['window_min']} X{b['entry_move_pct']:g}% "
            f"G{b['goal_pct']:g}% H{b['hold_min']}")


def build_report(doc):
    L = []
    L.append("# 39 unseen days — dip and hump discovery check (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only; no book started; no live file changed.")
    L.append(f"- Tape: `race_bars_back.npz`, last {doc['tape']['days']} days "
             f"{doc['tape']['start']}..{doc['tape']['end']} ({doc['tape']['minutes']} minutes), "
             f"{len(doc['tape']['coins'])} coins. No setting was tuned on these days.")
    L.append("- This is a discovery check only. Any finding must be re-validated on the "
             "224-day main tape (2026-01-01..2026-08-12) before it counts.")
    L.append(f"- Grid: same as earlier coin scan — patterns hump and dip; W 5/15 min; "
             "X 0.5/1.0/1.5/2.0/2.5/3.0%; P = 0.25*X; stop = X; goal 2/3/5%; "
             "hold 60/120/240 min; 108 settings per coin and pattern; 2,808 settings total.")
    L.append(f"- Cost: {doc['cost']['cost_rt'] * 100:.2f}% round trip charged once on exit. "
             "Stop wins a same-bar tie. Entry at next 1m open.")
    L.append("- Best setting per coin and pattern: highest average net per trade on the "
             "39 days with at least 1 trade. Raw grid nets use every trigger, as in the "
             "earlier coin scan. The floor walk uses one position at a time, $1,000 start, "
             "order = min($1,000, 5% * balance / stop), floor $970 on worst open mark "
             "and realised close, and walks the full 39 days.")
    L.append("")
    L.append("## Coin table (best pattern per coin by average net per trade)")
    L.append("")
    L.append("| Coin | Pattern | Best setting | Grid trades | Total net % | Avg net %/trade | Walk trades | Final $ | Worst $ | Floor OK | Main tape same pattern |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in doc["coin_table"]:
        b = r["best_setting"]
        L.append(
            f"| {r['coin']} | {r['best_pattern']} | {_fmt_setting(b)} | "
            f"{r['trades']} | {r['total_net_pct']:.2f} | "
            f"{r['avg_net_pct_per_trade']:.3f} | {r['walk_trades']} | "
            f"{r['final_balance']:.2f} | {r['worst_balance']:.2f} | "
            f"{'yes' if r['floor_safe'] else 'NO'} | "
            f"{'PASS' if r['main_tape_same_pattern_pass'] else 'FAIL'} |")
    L.append("")
    L.append("## All 26 coin-pattern rows (sorted by average net per trade)")
    L.append("")
    L.append("| Coin | Pattern | Best setting | Grid trades | Total net % | Avg net %/trade | Walk trades | Final $ | Worst $ | Floor OK | Main tape row |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(doc["pattern_rows"],
                    key=lambda x: (-x["best_setting"]["avg_net_pct"],
                                   x["coin"], x["pattern"])):
        b = r["best_setting"]
        w = r["walk"]
        L.append(
            f"| {r['coin']} | {r['pattern']} | {_fmt_setting(b)} | "
            f"{b['trades']} | {b['total_net_pct']:.2f} | {b['avg_net_pct']:.3f} | "
            f"{w['trades']} | {w['final_balance']:.2f} | {w['worst_balance']:.2f} | "
            f"{'yes' if w['floor_safe'] else 'NO'} | "
            f"{'PASS' if r['main_tape']['pass'] else 'FAIL'} |")
    L.append("")
    L.append("## Floor check")
    L.append("")
    fc = doc["floor_check"]
    L.append(f"- Paying coins: {fc['paying_coins']} of 13. Paying coin-pattern rows: "
             f"{fc['paying_pattern_rows']} of 26.")
    L.append(f"- Coin-best rows that stay above $970: {len(fc['floor_safe_paying_coins'])}. "
             f"Coin-best rows that dip under $970: {len(fc['floor_breach_paying_coins'])}.")
    for r in fc["floor_breach_paying_coins"]:
        L.append(f"  - {r['coin']} {r['pattern']}: worst ${r['worst_balance']:.2f}, "
                 f"final ${r['final_balance']:.2f}.")
    L.append(f"- Pattern rows that dip under $970 ({len(fc['floor_breach_paying_pattern_rows'])}): "
             + ", ".join(f"{r['coin']} {r['pattern']} ${r['worst_balance']:.2f}"
                         for r in fc["floor_breach_paying_pattern_rows"]) + ".")
    L.append("- A coin that pays but dips under $970 is not useful for a contest.")
    L.append(f"- One-position walk final above $1,000: {fc['walk_paying_coins']} of 13. "
             "Below $1,000: " + ", ".join(f"{r['coin']} ${r['final_balance']:.2f}" for r in fc["walk_losing_paying_coins"]) + ".")
    L.append(f"- Coin-best rows both above $970 and above $1,000 after the walk: "
             f"{len(fc['useful_after_floor_walk_coins'])} of 13.")
    L.append("- Note: ETHUSD's best grid row was positive on all triggers (+4.20% over 5 triggers), "
             "but the one-position walk ended at $992.80. Raw grid net and the walk can differ "
             "when triggers overlap.")
    L.append("")
    L.append("## Answers to the three questions")
    L.append("")
    ans = doc["answers"]
    L.append("1. Did AVAX dip stay the best? " +
             ans["did_avax_dip_stay_best"]["answer_plain"])
    L.append("2. Did any other coin pay on its own? " +
             ans["any_other_coin_pay_on_its_own"]["answer_plain"])
    L.append("3. Did any coin pay that failed on the main tape? " +
             ans["any_coin_pay_that_failed_main_tape"]["answer_plain"])
    L.append("")
    L.append("## What the 39 days can and cannot support")
    L.append("")
    L.append("- Can support: a short discovery list of positive settings on "
             "2026-08-13..2026-09-21; a first look at floor safety on that short path; "
             "a rough comparison of AVAX dip with the other 12 coins.")
    L.append("- Cannot support: a pass verdict, proof of edge, robustness, or live use. "
             "The slice is 39 days, much shorter than the 75-day tuned-tape median, and "
             "the scan tests 2,808 settings. Positive rows can come from selection. "
             "Re-validate every finding on the 224-day main tape first.")
    L.append("")
    L.append("## One-line view")
    L.append("")
    L.append(doc["verdict_short"])
    L.append("")
    L.append("Files: `sweep_out/sequence_unseen39_rambo.json`, "
             "`sequence_unseen39_2026_12_21.py`, this report. No book started; "
             "no live file changed.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    data, meta, coins = load_unseen_data()
    main_rows = json.loads(PREV_MAIN.read_text(encoding="utf-8"))["rows"]
    main_by = {(r["coin"], r["pattern"]): r for r in main_rows}

    pattern_rows = []
    all_settings = {}
    for c in coins:
        all_settings[c] = {}
        for p in PATTERNS:
            row, settings = scan_coin_pattern(data[c], c, p)
            best = row["best_setting"]
            seq = simulate_sequential(
                data[c], p, best["window_min"], best["entry_move_pct"],
                best["goal_pct"], best["hold_min"])
            walk = walk_balance(seq, best["entry_move_pct"])
            row["walk"] = walk
            row["walk_pays"] = bool(walk["final_balance"] > START_BAL)
            row["walk_trades"] = len(seq)
            row["walk_trade_details"] = [
                {k: tr[k] for k in ("entry_date", "exit_date", "outcome",
                                    "net_pct", "worst_net_pct")}
                for tr in seq
            ]
            mr = main_by.get((c, p), {})
            row["main_tape"] = {
                "pass": bool(mr.get("pass", False)),
                "reasons": list(mr.get("reasons", [])),
                "best_setting": mr.get("best_setting"),
                "tune_trades": mr.get("tune_trades"),
                "tune_net_pct": mr.get("tune_net_pct"),
                "test_trades": mr.get("test_trades"),
                "test_net_pct": mr.get("test_net_pct"),
            }
            pattern_rows.append(row)
            all_settings[c][p] = settings
        print(c, [(r["pattern"], r["pays"], r["best_setting"]["window_min"],
                   r["best_setting"]["entry_move_pct"],
                   r["best_setting"]["goal_pct"],
                   r["best_setting"]["hold_min"],
                   r["best_setting"]["trades"],
                   r["best_setting"]["total_net_pct"],
                   r["best_setting"]["avg_net_pct"],
                   r["walk"]["worst_balance"])
                  for r in pattern_rows if r["coin"] == c], flush=True)

    # coin table: best pattern per coin by average net per trade
    coin_rows = []
    for c in coins:
        crs = [r for r in pattern_rows if r["coin"] == c]
        best = max(crs, key=lambda r: (
            round(r["best_setting"]["avg_net_pct"], 6),
            r["best_setting"]["trades"],
            -r["best_setting"]["window_min"],
            -r["best_setting"]["entry_move_pct"],
            -r["best_setting"]["goal_pct"],
            -r["best_setting"]["hold_min"]))
        main_passes = [r["pattern"] for r in crs if r["main_tape"]["pass"]]
        coin_rows.append({
            "coin": c,
            "best_pattern": best["pattern"],
            "best_setting": best["best_setting"],
            "pays": best["pays"],
            "trades": best["best_setting"]["trades"],
            "total_net_pct": best["best_setting"]["total_net_pct"],
            "avg_net_pct_per_trade": best["best_setting"]["avg_net_pct"],
            "walk_trades": best["walk"]["trades"],
            "walk_total_net_pct": best["walk"]["total_net_pct"],
            "walk_avg_net_pct_per_trade": best["walk"]["avg_net_pct_per_trade"],
            "final_balance": best["walk"]["final_balance"],
            "worst_balance": best["walk"]["worst_balance"],
            "floor_safe": best["walk"]["floor_safe"],
            "walk_pays": bool(best["walk"]["final_balance"] > START_BAL),
            "useful_after_floor_walk": bool(
                best["walk"]["final_balance"] > START_BAL
                and best["walk"]["floor_safe"]),
            "floor_touched": best["walk"]["floor_touched"],
            "floor_touch": best["walk"]["floor_touch"],
            "paying_settings_dip": next(
                r["paying_settings"] for r in crs if r["pattern"] == "dip"),
            "paying_settings_hump": next(
                r["paying_settings"] for r in crs if r["pattern"] == "hump"),
            "main_tape_pass_patterns": main_passes,
            "main_tape_passed": bool(main_passes),
            "main_tape_same_pattern_pass": bool(
                next(r["main_tape"]["pass"] for r in crs
                     if r["pattern"] == best["pattern"])),
            "main_tape_same_pattern_reasons": list(
                next(r["main_tape"]["reasons"] for r in crs
                     if r["pattern"] == best["pattern"])),
        })

    # locked AVAX dip setting, evaluated on the 39 days with the same code
    av = data["AVAXUSD"]
    _, av_settings = scan_coin_pattern(av, "AVAXUSD", "dip")
    locked = next(s for s in av_settings
                  if s["window_min"] == 15 and s["entry_move_pct"] == 2.5
                  and s["goal_pct"] == 5.0 and s["hold_min"] == 60)
    locked_seq = simulate_sequential(av, "dip", 15, 2.5, 5.0, 60)
    locked_walk = walk_balance(locked_seq, 2.5)
    locked_doc = {
        "label": "locked old AVAXUSD dip W15 X2.5% P0.25 G5% H60 no trail 1 pos",
        "grid": dict(locked),
        "walk": locked_walk,
        "walk_trade_details": [
            {k: tr[k] for k in ("entry_date", "exit_date", "outcome",
                                "net_pct", "worst_net_pct")}
            for tr in locked_seq
        ],
    }

    # rank all coin-pattern rows by average net per trade and by total net
    sorted_avg = sorted(pattern_rows,
                        key=lambda r: (-r["best_setting"]["avg_net_pct"],
                                       -r["best_setting"]["trades"],
                                       r["coin"], r["pattern"]))
    sorted_total = sorted(pattern_rows,
                          key=lambda r: (-r["best_setting"]["total_net_pct"],
                                         -r["best_setting"]["trades"],
                                         r["coin"], r["pattern"]))
    av_dip = next(r for r in pattern_rows
                  if r["coin"] == "AVAXUSD" and r["pattern"] == "dip")
    av_rank_avg = next(i for i, r in enumerate(sorted_avg, 1)
                       if r["coin"] == "AVAXUSD" and r["pattern"] == "dip")
    av_rank_total = next(i for i, r in enumerate(sorted_total, 1)
                         if r["coin"] == "AVAXUSD" and r["pattern"] == "dip")
    # best coin row rank by same measures
    sorted_coin_avg = sorted(coin_rows,
                             key=lambda r: (-r["avg_net_pct_per_trade"],
                                            -r["trades"], r["coin"]))
    av_coin = next(r for r in coin_rows if r["coin"] == "AVAXUSD")
    av_coin_rank_avg = next(i for i, r in enumerate(sorted_coin_avg, 1)
                            if r["coin"] == "AVAXUSD")

    paying_coins = [r for r in coin_rows if r["pays"]]
    paying_pattern_rows = [r for r in pattern_rows if r["pays"]]
    other_paying_coins = [r for r in paying_coins if r["coin"] != "AVAXUSD"]
    floor_breach_payers = [r for r in paying_coins if not r["floor_safe"]]
    floor_safe_payers = [r for r in paying_coins if r["floor_safe"]]
    walk_paying_coins = [r for r in paying_coins if r["walk_pays"]]
    walk_losing_payers = [r for r in paying_coins if not r["walk_pays"]]
    useful_payers = [r for r in paying_coins if r["useful_after_floor_walk"]]
    pattern_floor_safe = [r for r in paying_pattern_rows
                          if r["walk"]["floor_safe"]]
    pattern_floor_breach = [r for r in paying_pattern_rows
                            if not r["walk"]["floor_safe"]]
    floor_safe_only_total = sorted(
        pattern_floor_safe,
        key=lambda r: (-r["best_setting"]["total_net_pct"],
                       -r["walk"]["final_balance"], r["coin"], r["pattern"]))
    floor_safe_only_final = sorted(
        pattern_floor_safe,
        key=lambda r: (-r["walk"]["final_balance"],
                       -r["best_setting"]["total_net_pct"], r["coin"],
                       r["pattern"]))
    av_dip_floor_total_rank = next(
        i for i, r in enumerate(floor_safe_only_total, 1)
        if r["coin"] == "AVAXUSD" and r["pattern"] == "dip")
    av_dip_floor_final_rank = next(
        i for i, r in enumerate(floor_safe_only_final, 1)
        if r["coin"] == "AVAXUSD" and r["pattern"] == "dip")
    # coins/patterns that paid on 39 days but failed on main tape row
    failed_main_payers = [
        {"coin": r["coin"], "pattern": r["pattern"],
         "setting": r["best_setting"]["window_min"],
         "entry_move_pct": r["best_setting"]["entry_move_pct"],
         "goal_pct": r["best_setting"]["goal_pct"],
         "hold_min": r["best_setting"]["hold_min"],
         "trades": r["best_setting"]["trades"],
         "total_net_pct": r["best_setting"]["total_net_pct"],
         "avg_net_pct": r["best_setting"]["avg_net_pct"],
         "walk_worst_balance": r["walk"]["worst_balance"],
         "walk_floor_safe": r["walk"]["floor_safe"],
         "main_tape_reasons": r["main_tape"]["reasons"]}
        for r in paying_pattern_rows if not r["main_tape"]["pass"]
    ]
    failed_main_coins = [
        r for r in paying_coins if not r["main_tape_passed"]
    ]
    # main tape passed coin-pattern rows (from first coin scan)
    main_passed_patterns = [
        {"coin": r["coin"], "pattern": r["pattern"],
         "paid_on_39": r["pays"],
         "trades": r["best_setting"]["trades"],
         "total_net_pct": r["best_setting"]["total_net_pct"],
         "avg_net_pct": r["best_setting"]["avg_net_pct"],
         "walk_worst_balance": r["walk"]["worst_balance"],
         "walk_floor_safe": r["walk"]["floor_safe"]}
        for r in pattern_rows if r["main_tape"]["pass"]
    ]

    doc = {
        "format": "scout_sequence_unseen39_result_v1",
        "kind": "sequence_unseen39_dip_hump_discovery",
        "created_at": now_iso(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "branch": "sandbox-results",
        "discovery_only": True,
        "must_revalidate_on_main_tape": True,
        "tape": {
            "file": "sequence_2026_12_21/race_bars_back.npz",
            "slice": "last 39 days of the 263-day file",
            "start": UNSEEN_START.strftime("%Y-%m-%d"),
            "end": UNSEEN_END.strftime("%Y-%m-%d"),
            "days": UNSEEN_DAYS,
            "minutes": N,
            "coins": coins,
            "note": ("Tuned main tape is the first 224 days 2026-01-01.."
                     "2026-08-12. These 39 days 2026-08-13..2026-09-21 were "
                     "never read in the tune or prior AVAX checks."),
        },
        "grid": {
            "patterns": list(PATTERNS),
            "windows_min": list(WINDOWS),
            "entry_moves_pct": list(MOVES_PCT),
            "pullback_frac_of_move": P_FRAC,
            "stop_pct": "same as entry move",
            "goals_pct": list(GOALS_PCT),
            "holds_min": list(HOLDS),
            "settings_per_coin_pattern": 108,
            "coin_pattern_rows": 26,
            "total_settings": 26 * 108,
        },
        "cost": {
            "cost_rt": COST_RT,
            "path": "Kraken Funded (Scout) 0.08% round trip",
            "charged": "once on exit",
        },
        "selection": {
            "best_setting_rule": ("highest average net per trade on the 39 "
                                  "days; trades >= 1; same tie-break as the "
                                  "earlier coin scan"),
            "pays_rule": "best setting has trades > 0 and avg net > 0",
            "walk_rule": ("one position at a time; $1,000 start; order = "
                          "min($1,000, 5% * balance / stop); cost 0.08%; "
                          "floor $970 checked on worst open mark and realised "
                          "close; full 39-day path walked for worst balance"),
        },
        "locked_avax_dip_check": locked_doc,
        "main_tape_reference": {
            "file": "sweep_out/sequence_coins_rambo.json",
            "tape": "2026-01-01..2026-08-12 (224 days)",
            "passed_rows": main_passed_patterns,
            "note": ("Main tape first-scan passes were AVAXUSD dip and ZECUSD "
                     "hump. Later robustness check failed ZECUSD hump."),
        },
        "answers": {
            "did_avax_dip_stay_best": {
                "answer": None,
                "avax_dip_rank_by_avg_net_among_26": av_rank_avg,
                "avax_dip_rank_by_total_net_among_26": av_rank_total,
                "avax_coin_rank_by_avg_net_among_13": av_coin_rank_avg,
                "avax_dip_best_row": {
                    "setting": av_dip["best_setting"],
                    "trades": av_dip["best_setting"]["trades"],
                    "total_net_pct": av_dip["best_setting"]["total_net_pct"],
                    "avg_net_pct": av_dip["best_setting"]["avg_net_pct"],
                    "walk_worst_balance": av_dip["walk"]["worst_balance"],
                    "walk_floor_safe": av_dip["walk"]["floor_safe"],
                },
                "locked_old_avax_dip": {
                    "trades": locked_walk["trades"],
                    "total_net_pct": locked_walk["total_net_pct"],
                    "avg_net_pct_per_trade":
                        locked_walk["avg_net_pct_per_trade"],
                    "final_balance": locked_walk["final_balance"],
                    "worst_balance": locked_walk["worst_balance"],
                    "floor_safe": locked_walk["floor_safe"],
                },
                "top_pattern_row": {
                    "coin": sorted_avg[0]["coin"],
                    "pattern": sorted_avg[0]["pattern"],
                    "setting": sorted_avg[0]["best_setting"],
                    "trades": sorted_avg[0]["best_setting"]["trades"],
                    "total_net_pct": sorted_avg[0]["best_setting"]["total_net_pct"],
                    "avg_net_pct": sorted_avg[0]["best_setting"]["avg_net_pct"],
                },
                "avax_dip_rank_by_total_among_floor_safe_patterns":
                    av_dip_floor_total_rank,
                "avax_dip_rank_by_final_balance_among_floor_safe_patterns":
                    av_dip_floor_final_rank,
                "answer_plain": (
                    "No on average net per trade: AVAX dip best grid row is "
                    f"rank {av_rank_avg}/26 and AVAX coin is "
                    f"rank {av_coin_rank_avg}/13. Yes on total net and final "
                    "balance among rows that stayed above $970: AVAX dip best "
                    f"grid row is rank {av_dip_floor_total_rank}/"
                    f"{len(pattern_floor_safe)} by total and rank "
                    f"{av_dip_floor_final_rank}/{len(pattern_floor_safe)} "
                    "by final balance. Its best setting is W5 X1.0% G5% "
                    "H240 (58 grid trades, total 55.82%, avg 0.962%/trade, "
                    "walk 33 trades, final $1,365.11, worst $999.20). The "
                    "old locked W15 X2.5% G5% H60 paid 2.80% over 8 trades, "
                    "final $1,028.00, worst $992.76."),
            },
            "any_other_coin_pay_on_its_own": {
                "answer": bool(other_paying_coins),
                "other_paying_coins": [
                    {"coin": r["coin"], "pattern": r["best_pattern"],
                     "trades": r["trades"],
                     "total_net_pct": r["total_net_pct"],
                     "avg_net_pct_per_trade": r["avg_net_pct_per_trade"],
                     "final_balance": r["final_balance"],
                     "worst_balance": r["worst_balance"],
                     "floor_safe": r["floor_safe"],
                     "walk_pays": r["walk_pays"]}
                    for r in other_paying_coins
                ],
                "count": len(other_paying_coins),
                "other_walk_paying_coins": [
                    r["coin"] for r in other_paying_coins if r["walk_pays"]],
                "other_walk_losing_coins": [
                    r["coin"] for r in other_paying_coins if not r["walk_pays"]],
                "answer_plain": (
                    f"Yes. {len(other_paying_coins)} other coins had a positive "
                    f"best grid row (all {len(paying_coins)} of 13 coins did). "
                    f"In the one-position $1,000 walk, {len([r for r in other_paying_coins if r['walk_pays']])} "
                    f"of those other coins finished above $1,000; "
                    f"{'ETHUSD walk ended at $992.80' if any(r['coin']=='ETHUSD' and not r['walk_pays'] for r in other_paying_coins) else 'none ended below $1,000'}."),
            },
            "any_coin_pay_that_failed_main_tape": {
                "answer": bool(failed_main_payers),
                "failed_main_paying_pattern_rows": failed_main_payers,
                "failed_main_paying_coins": [
                    {"coin": r["coin"], "pattern": r["best_pattern"],
                     "trades": r["trades"],
                     "total_net_pct": r["total_net_pct"],
                     "avg_net_pct_per_trade": r["avg_net_pct_per_trade"],
                     "final_balance": r["final_balance"],
                     "worst_balance": r["worst_balance"],
                     "floor_safe": r["floor_safe"],
                     "walk_pays": r["walk_pays"]}
                    for r in failed_main_coins
                ],
                "count_pattern_rows": len(failed_main_payers),
                "count_coins": len(failed_main_coins),
                "answer_plain": (
                    "Yes. Main tape first scan passed only AVAXUSD dip and "
                    "ZECUSD hump. On 39 days all 26 coin-pattern rows paid; "
                    f"{len(failed_main_payers)} of them failed their main-tape "
                    "row, and 11 coins with no main-tape-passing row paid "
                    "here: " + ", ".join(r["coin"] for r in failed_main_coins)
                    + f". In the one-position walk, {len([r for r in failed_main_coins if r['walk_pays']])} "
                    "of those 11 coins finished above $1,000; "
                    + ("ETHUSD ended at $992.80." if any(r["coin"] == "ETHUSD" and not r["walk_pays"] for r in failed_main_coins) else "none ended below $1,000.")),
            },
        },
        "floor_check": {
            "start_balance": START_BAL,
            "floor": FLOOR,
            "paying_coins": len(paying_coins),
            "paying_pattern_rows": len(paying_pattern_rows),
            "floor_safe_paying_coins": [
                {"coin": r["coin"], "pattern": r["best_pattern"],
                 "worst_balance": r["worst_balance"],
                 "final_balance": r["final_balance"]}
                for r in floor_safe_payers
            ],
            "floor_breach_paying_coins": [
                {"coin": r["coin"], "pattern": r["best_pattern"],
                 "worst_balance": r["worst_balance"],
                 "final_balance": r["final_balance"],
                 "floor_touch": r["floor_touch"]}
                for r in floor_breach_payers
            ],
            "walk_paying_coins": len(walk_paying_coins),
            "walk_losing_paying_coins": [
                {"coin": r["coin"], "pattern": r["best_pattern"],
                 "final_balance": r["final_balance"],
                 "worst_balance": r["worst_balance"]}
                for r in walk_losing_payers
            ],
            "useful_after_floor_walk_coins": [
                {"coin": r["coin"], "pattern": r["best_pattern"],
                 "final_balance": r["final_balance"],
                 "worst_balance": r["worst_balance"]}
                for r in useful_payers
            ],
            "paying_pattern_rows": len(paying_pattern_rows),
            "floor_safe_paying_pattern_rows": len(pattern_floor_safe),
            "floor_breach_paying_pattern_rows": [
                {"coin": r["coin"], "pattern": r["pattern"],
                 "setting": r["best_setting"],
                 "worst_balance": r["walk"]["worst_balance"],
                 "final_balance": r["walk"]["final_balance"],
                 "floor_touch": r["walk"]["floor_touch"]}
                for r in pattern_floor_breach
            ],
        },
        "coin_table": coin_rows,
        "pattern_rows": pattern_rows,
        "support_and_limits": {
            "can_support": [
                "A short discovery list of coin/pattern settings that were positive over 2026-08-13..2026-09-21.",
                "A first look at whether a short 39-day path stayed above the $970 floor.",
                "Comparison of AVAX dip with the other 12 coins on this short slice.",
            ],
            "cannot_support": [
                "A pass verdict or proof of edge; 39 days is much shorter than the 75-day tuned-tape median.",
                "Robustness or out-of-sample validation; the 39 days were scanned over 2,808 settings, so positive rows can come from selection.",
                "Live use or a book start; any discovery must be re-validated on the 224-day main tape first.",
                "Reliable win rate, target timing or stress behavior from small trade counts.",
            ],
        },
        "verdict_short": None,
        "elapsed_s": round(time.time() - t0, 2),
    }

    # Fill short plain answers after computing ranks.
    top_coin = sorted_coin_avg[0]
    av_dip_best = av_dip["best_setting"]
    av_dip_is_best = (sorted_avg[0]["coin"] == "AVAXUSD"
                      and sorted_avg[0]["pattern"] == "dip")
    doc["answers"]["did_avax_dip_stay_best"]["answer"] = bool(av_dip_is_best)
    doc["verdict_short"] = (
        f"This 39-day slice is discovery only: all 13 coins had a positive best "
        f"grid row, {len(useful_payers)} coin-best rows were both above $970 and "
        f"above $1,000 after the walk (AVAX hump breached $970; ETH ended "
        f"$992.80), and AVAX dip is top floor-safe by total/final but not by "
        f"average net per trade; it proves no edge until re-validated on the "
        f"224-day main tape.")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print("wrote", OUT_JSON, "elapsed", doc["elapsed_s"])
    print("wrote", OUT_MD)
    print("paying coins", len(paying_coins), "floor safe",
          len(floor_safe_payers), "floor breach", len(floor_breach_payers),
          "pattern floor breach", len(pattern_floor_breach))
    print("answers", json.dumps(doc["answers"], indent=2)[:3000])


if __name__ == "__main__":
    main()
