"""Re-validate the 13 coin-best rows from the 39 unseen days on the main tape.

Batch: rambo (Rambo).  Paper only.  No live file changed.  No book started.

Input: sweep_out/sequence_unseen39_rambo.json (coin-best rows chosen on
2026-08-13..2026-09-21).  For each coin-best row, keep the exact pattern and
setting fixed.  Do not re-pick the setting on the main tape.

Main tape: race_bars_back.npz, first 224 days 2026-01-01..2026-08-12,
13 coins.  Tune half = days 0-111, test half = days 112-223.  Same grid
evaluation as the first coin scan:
  signals: causal hump/dip state machine, entry next 1m open
  stop = entry move X; goal = G; hold cap = H; cost = 0.08% round trip;
  stop wins a same-bar tie; net % = mean net per trade (matches first scan)
Fixed-setting shuffle: 20 whole-day block shuffles inside each half, stitched
at the previous close, same seeds as the first scan, and the SAME fixed
setting on every shuffled tape (not a re-pick).

Pass rule (same as first scan):
  tune_trades >= 10, tune_net > 0, test_trades >= 10, test_net > 0,
  test_net > max of the 20 fixed-setting shuffled test nets.

Also: locked AVAX dip W15 X2.5% P0.25 G5% H60 as the reference row.
Floor walk: same one-position $1,000 walk as the 39-day check, on the 224-day
main tape, for all 13 coin-best rows, the locked reference, and the four rows
that breached $970 on the 39 days (AVAX hump, SUI hump, UNI hump, ZEC hump).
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
PREV_JSON = HERE / "sweep_out" / "sequence_unseen39_rambo.json"
OUT_JSON = HERE / "sweep_out" / "sequence_unseen39_revalidate_rambo.json"
OUT_MD = HERE / "SEQUENCE_UNSEEN39_REVALIDATE_RAMBO_REPORT.md"

MAIN_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
N_DAYS = 224
TUNE_DAYS = 112
T_END = N_DAYS * 1440
TUNE_END = TUNE_DAYS * 1440
COST_RT = CS.COST_RT
MIN_TRADES = 10
N_SHUFFLES = 20
SHUFFLE_BASE_SEED = CS.SHUFFLE_BASE_SEED
P_FRAC = 0.25
START_BAL = 1000.0
FLOOR = 970.0
SLOT = 1000.0
RISK_PCT = 0.05

REFERENCE = {
    "label": "locked_avax_dip_reference",
    "coin": "AVAXUSD",
    "pattern": "dip",
    "setting": {
        "window_min": 15,
        "entry_move_pct": 2.5,
        "stop_pct": 2.5,
        "pullback_or_bounce_pct": 0.625,
        "goal_pct": 5.0,
        "hold_min": 60,
    },
}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def date_main(day):
    return (MAIN_START + timedelta(days=int(day))).strftime("%Y-%m-%d")


def load_main_data():
    z = np.load(str(TAPE))
    meta = json.loads(META.read_text(encoding="utf-8"))
    coins = list(meta.get("coins") or [])
    out = {}
    for c in coins:
        arr = {}
        for k in ("O", "H", "L", "C"):
            arr[k] = np.asarray(z[f"{c}_{k}"][:T_END], dtype=np.float32)
        ok_key = f"{c}_OK"
        ok = (np.asarray(z[ok_key][:T_END]).astype(bool)
              if ok_key in z.files else np.ones(T_END, dtype=bool))
        C = arr["C"]; O = arr["O"]; H = arr["H"]; L = arr["L"]
        arr["valid"] = (ok & np.isfinite(C) & (C > 0)
                        & np.isfinite(O) & (O > 0)
                        & np.isfinite(H) & (H > 0)
                        & np.isfinite(L) & (L > 0))
        out[c] = arr
    return out, meta, coins


def norm_setting(s):
    return {
        "window_min": int(s["window_min"]),
        "entry_move_pct": float(s["entry_move_pct"]),
        "stop_pct": float(s.get("stop_pct", s["entry_move_pct"])),
        "pullback_or_bounce_pct": round(
            P_FRAC * float(s["entry_move_pct"]), 4),
        "goal_pct": float(s["goal_pct"]),
        "hold_min": int(s["hold_min"]),
    }


def fixed_stats(arr, pattern, setting):
    """Fixed-setting raw grid stats on the 224-day tape (all triggers)."""
    W = int(setting["window_min"])
    Xp = float(setting["entry_move_pct"])
    X = Xp / 100.0
    Gp = float(setting["goal_pct"])
    G = Gp / 100.0
    H = int(setting["hold_min"])
    ent_t, ent_px = CS.gen_signals(arr, pattern, W, X, T_END)
    if len(ent_t) == 0:
        return {
            "tune_trades": 0, "tune_net_pct": 0.0,
            "test_trades": 0, "test_net_pct": 0.0,
            "total_trades": 0, "total_net_pct": 0.0,
            "test_wins": 0, "test_losses": 0,
        }
    ev = CS.evaluate_entries(arr, ent_t, ent_px, X, [G], [H],
                             T_END, COST_RT)
    nets, days = ev[(G, H)]
    tune = [n for n, d in zip(nets, days) if d < TUNE_DAYS]
    test = [n for n, d in zip(nets, days) if d >= TUNE_DAYS]
    tn = len(tune); sn = len(test)
    return {
        "tune_trades": tn,
        "tune_net_pct": float(sum(tune) / tn) if tn else 0.0,
        "test_trades": sn,
        "test_net_pct": float(sum(test) / sn) if sn else 0.0,
        "total_trades": len(nets),
        "total_net_pct": float(sum(nets) / len(nets)) if nets else 0.0,
        "test_wins": sum(1 for v in test if v > 0.0),
        "test_losses": sum(1 for v in test if v <= 0.0),
    }


def fixed_shuffle_max(arr, coin, pattern, setting, coins):
    coin_idx = coins.index(coin) if coin in coins else 0
    pat_idx = CS.PATTERNS.index(pattern) if pattern in CS.PATTERNS else 0
    vals = []
    for rep in range(N_SHUFFLES):
        rng = np.random.default_rng(
            SHUFFLE_BASE_SEED + 100003 * coin_idx + 1009 * pat_idx + 97 * rep)
        sh_arr = CS._shuffle_coin(arr, rng)
        st = fixed_stats(sh_arr, pattern, setting)
        vals.append(float(st["test_net_pct"]))
    return {
        "runs": N_SHUFFLES,
        "seed_base": SHUFFLE_BASE_SEED,
        "max_pct": max(vals) if vals else None,
        "median_pct": (float(np.median(vals)) if vals else None),
        "nets_pct": [round(v, 6) for v in vals],
    }


def simulate_sequential_main(arr, pattern, setting):
    """One-position sequential trades on the 224-day main tape."""
    W = int(setting["window_min"])
    X = float(setting["entry_move_pct"]) / 100.0
    G = float(setting["goal_pct"]) / 100.0
    H = int(setting["hold_min"])
    ent_t, ent_px = CS.gen_signals(arr, pattern, W, X, T_END)
    if len(ent_t) == 0:
        return []
    order = np.argsort(ent_t, kind="stable")
    ent_t = ent_t[order]
    ent_px = ent_px[order]
    H_arr = arr["H"]; L_arr = arr["L"]; C_arr = arr["C"]
    out = []
    last_exit = -1
    for ti in range(len(ent_t)):
        t = int(ent_t[ti])
        if t < last_exit:
            continue
        px = float(ent_px[ti])
        if t < 0 or t >= T_END or not np.isfinite(px) or px <= 0:
            continue
        idx0 = t + 1
        idx1 = min(idx0 + H, T_END)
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
            "entry_date": date_main(t // 1440),
            "entry_px": px,
            "exit_bar": exit_bar,
            "exit_minute": exit_bar,
            "exit_day": int(exit_bar // 1440),
            "exit_date": date_main(exit_bar // 1440),
            "outcome": outcome,
            "gross_pct": round(gross * 100.0, 6),
            "net_pct": round((gross - COST_RT) * 100.0, 6),
            "worst_net_pct": round((worst_gross - COST_RT) * 100.0, 6),
        })
        last_exit = exit_bar
    return out


def walk_balance_main(trades, X_pct):
    stop = float(X_pct) / 100.0
    balance = START_BAL
    worst = START_BAL
    floor_touch = None
    wins = losses = 0
    total_pnl = 0.0
    total_net_sum = 0.0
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
        total_net_sum += net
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
        "stop_pct": float(X_pct),
        "trades": ntr,
        "wins": wins,
        "losses": losses,
        "total_net_pct": round(total_net_sum, 6),
        "avg_net_pct_per_trade": (round(total_net_sum / ntr, 6)
                                  if ntr else 0.0),
        "final_balance": round(balance, 4),
        "total_pnl_usd": round(total_pnl, 4),
        "worst_balance": round(worst, 4),
        "floor_touched": floor_touch is not None,
        "floor_touch": floor_touch,
        "floor_safe": bool(worst >= FLOOR - 1e-9),
    }


def eval_row(data, coins, row, label, source, floor39):
    coin = row["coin"]
    pattern = row["pattern"]
    setting = norm_setting(row["setting"])
    real = fixed_stats(data[coin], pattern, setting)
    sh = fixed_shuffle_max(data[coin], coin, pattern, setting, coins)
    reasons = []
    if real["tune_trades"] < MIN_TRADES:
        reasons.append(f"tune_trades<{MIN_TRADES}")
    if real["test_trades"] < MIN_TRADES:
        reasons.append(f"test_trades<{MIN_TRADES}")
    if real["tune_net_pct"] <= 0.0:
        reasons.append("tune_net<=0")
    if real["test_net_pct"] <= 0.0:
        reasons.append("test_net<=0")
    beats = bool(sh["max_pct"] is not None
                 and real["test_net_pct"] > sh["max_pct"])
    if not beats:
        reasons.append("test_net<=shuffle_max")
    passed = len(reasons) == 0
    seq = simulate_sequential_main(data[coin], pattern, setting)
    walk = walk_balance_main(seq, setting["entry_move_pct"])
    return {
        "label": label,
        "source": source,
        "coin": coin,
        "pattern": pattern,
        "setting": setting,
        "tune_trades": real["tune_trades"],
        "tune_net_pct": round(real["tune_net_pct"], 6),
        "test_trades": real["test_trades"],
        "test_net_pct": round(real["test_net_pct"], 6),
        "total_trades_raw": real["total_trades"],
        "total_net_pct_raw": round(real["total_net_pct"], 6),
        "test_wins": real["test_wins"],
        "test_losses": real["test_losses"],
        "shuffle_max_pct": (round(sh["max_pct"], 6)
                            if sh["max_pct"] is not None else None),
        "shuffle_median_pct": (round(sh["median_pct"], 6)
                               if sh["median_pct"] is not None else None),
        "shuffle_runs": sh["runs"],
        "shuffle_test_nets_pct": sh["nets_pct"],
        "beats_shuffle": beats,
        "pass": passed,
        "reasons": reasons,
        "floor_39d": floor39,
        "main_walk": walk,
        "main_walk_trades": len(seq),
        "main_walk_trade_details": [
            {k: tr[k] for k in ("entry_date", "exit_date", "outcome",
                                "net_pct", "worst_net_pct")}
            for tr in seq
        ],
    }


def _fmt_setting(s):
    return (f"W{s['window_min']} X{s['entry_move_pct']:g}% "
            f"G{s['goal_pct']:g}% H{s['hold_min']}")


def build_report(doc):
    L = []
    L.append("# Re-validate 39-day coin-best rows on the main tape (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only; no book started; no live file changed.")
    L.append("- Source rows: 13 coin-best rows from the 39 unseen days "
             "(`sweep_out/sequence_unseen39_rambo.json`, 2026-08-13..2026-09-21).")
    L.append("- Main tape: `race_bars_back.npz` first 224 days "
             "2026-01-01..2026-08-12; tune half days 0-111, test half days 112-223.")
    L.append("- Setting is fixed from the 39-day slice; it is not re-picked.")
    L.append("- Fixed-setting shuffle: 20 whole-day block shuffles inside each half, "
             "stitched at the previous close, same seeds as the first scan, same "
             "fixed setting on every shuffled tape.")
    L.append("- Pass rule: tune trades >= 10, tune net > 0, test trades >= 10, "
             "test net > 0, and test net > fixed-setting shuffle max. Net % is mean "
             "net per trade, same as the first scan.")
    L.append("- Floor walk: one position from $1,000; order = min($1,000, 5% * balance / stop); "
             "floor $970 checked on worst open mark and realised close; full 224 days walked.")
    L.append("")
    L.append("## Re-validation table")
    L.append("")
    L.append("| Coin | Pattern | Setting | Tune net % (trades) | Test net % (trades) | Shuffle max % | Pass/Fail | Reasons |")
    L.append("|---|---|---|---|---|---|---|---|")
    table_rows = list(doc["rows"]) + [doc["reference"]]
    for r in table_rows:
        sh_txt = (f"{r['shuffle_max_pct']:.4f}"
                  if r["shuffle_max_pct"] is not None else "None")
        coin_txt = r["coin"] + (" (ref)" if r is doc["reference"] else "")
        L.append(
            f"| {coin_txt} | {r['pattern']} | {_fmt_setting(r['setting'])} | "
            f"{r['tune_net_pct']:.4f} ({r['tune_trades']}) | "
            f"{r['test_net_pct']:.4f} ({r['test_trades']}) | "
            f"{sh_txt} | "
            f"{'PASS' if r['pass'] else 'FAIL'} | "
            f"{', '.join(r['reasons']) if r['reasons'] else '-'} |")
    L.append("")
    s = doc["summary"]
    L.append(f"- 13-row survivors: **{s['survivors_13']} of 13**"
             + (": " + ", ".join(s["survivor_coins"]) if s["survivor_coins"] else "")
             + ".")
    L.append(f"- Survivors that stay above $970 on the main-tape walk: "
             + (", ".join(s["survivors_floor_safe_coins"])
                if s["survivors_floor_safe_coins"] else "none") + ".")
    L.append(f"- Survivors that breach $970 on the main-tape walk: "
             + (", ".join(f"{r['coin']} (worst ${r['main_worst_balance']:.2f})"
                         for r in s["survivors_floor_breach"])
                if s["survivors_floor_breach"] else "none") + ".")
    ref = doc["reference"]
    L.append(f"- Reference locked AVAX dip: **{'PASS' if ref['pass'] else 'FAIL'}** "
             f"(tune {ref['tune_net_pct']:.4f}%/{ref['tune_trades']} trades, "
             f"test {ref['test_net_pct']:.4f}%/{ref['test_trades']} trades, "
             f"shuffle max {ref['shuffle_max_pct']:.4f}%; main walk final "
             f"${ref['main_walk']['final_balance']:.2f}, worst "
             f"${ref['main_walk']['worst_balance']:.2f}, floor "
             f"{'safe' if ref['main_walk']['floor_safe'] else 'BREACH'}).")
    L.append("")
    L.append("## Floor flags on the 39 days and main tape")
    L.append("")
    L.append("| Coin | Pattern | Setting | 39d worst $ | 39d floor safe | Main walk worst $ | Main walk final $ | Main floor safe | Main floor touch |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for r in doc["floor_flag_rows"]:
        f39 = r["floor_39d"] or {}
        mw = r["main_walk"]
        ft = mw.get("floor_touch")
        ft_txt = "none" if not ft else f"{ft.get('at')} {ft.get('entry_date', ft.get('exit_date', ''))}"
        L.append(
            f"| {r['coin']} | {r['pattern']} | {_fmt_setting(r['setting'])} | "
            f"{f39.get('worst_balance', 'n/a')} | "
            f"{'yes' if f39.get('floor_safe') else 'NO'} | "
            f"{mw['worst_balance']:.2f} | {mw['final_balance']:.2f} | "
            f"{'yes' if mw['floor_safe'] else 'NO'} | {ft_txt} |")
    L.append("")
    L.append("- A coin that pays but dips under $970 is not useful for a contest.")
    L.append("")
    L.append("## Per-coin prediction matrix decision")
    L.append("")
    L.append("- Matrix entry = a coin with a fixed setting that PASSES re-validation on the "
             "main tape and stays above the $970 floor on the main-tape walk.")
    L.append("- Earned a matrix entry: " + (", ".join(s["matrix_coins"]) if s["matrix_coins"] else "none") + ".")
    L.append("- Passed re-validation but floor breach, so no matrix entry: "
             + (", ".join(f"{r['coin']} (worst ${r['main_worst_balance']:.2f})"
                         for r in s["survivors_floor_breach"])
                if s["survivors_floor_breach"] else "none") + ".")
    L.append("- Easy-days luck / no entry: " + (", ".join(s["easy_days_luck_coins"]) if s["easy_days_luck_coins"] else "none") + ".")
    L.append("- Note: AVAXUSD enters through the locked AVAX dip reference even if its "
             "39-day coin-best hump row fails." if "AVAXUSD" in s["matrix_coins"] else "- Note: locked AVAX dip reference status is reported separately.")
    L.append("")
    L.append("## Plain limits")
    L.append("")
    L.append("- These are fixed-setting tests on the main tape. No 39-day setting was re-picked.")
    L.append("- A row that fails here is not proven bad for all settings; this exact 39-day setting "
             "just did not survive re-validation.")
    L.append("- Simulation only; no live config, book or phone push changed.")
    L.append("")
    L.append("Files: `sweep_out/sequence_unseen39_revalidate_rambo.json`, "
             "`sequence_unseen39_revalidate_2026_12_21.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    prev = json.loads(PREV_JSON.read_text(encoding="utf-8"))
    data, meta, coins = load_main_data()

    # 13 coin-best rows from the 39-day slice
    rows = []
    coin_best_inputs = []
    for cr in prev["coin_table"]:
        coin_best_inputs.append({
            "coin": cr["coin"],
            "pattern": cr["best_pattern"],
            "setting": cr["best_setting"],
            "floor_39d": {
                "worst_balance": cr["worst_balance"],
                "final_balance": cr["final_balance"],
                "floor_safe": cr["floor_safe"],
                "floor_touch": cr["floor_touch"],
            },
        })
    for input_row in coin_best_inputs:
        rows.append(eval_row(data, coins, input_row, "coin_best_39d",
                             "39d_coin_best", input_row["floor_39d"]))
        print("row", rows[-1]["coin"], rows[-1]["pattern"],
              rows[-1]["tune_net_pct"], rows[-1]["test_net_pct"],
              rows[-1]["shuffle_max_pct"], rows[-1]["pass"],
              rows[-1]["reasons"], flush=True)

    # locked AVAX dip reference
    ref_input = {
        "coin": REFERENCE["coin"],
        "pattern": REFERENCE["pattern"],
        "setting": REFERENCE["setting"],
    }
    ref = eval_row(data, coins, ref_input, REFERENCE["label"],
                   "locked_reference",
                   {"worst_balance": 992.7597, "final_balance": 1028.0023,
                    "floor_safe": True, "floor_touch": None})
    print("reference", ref["tune_net_pct"], ref["tune_trades"],
          ref["test_net_pct"], ref["test_trades"], ref["shuffle_max_pct"],
          ref["pass"], flush=True)

    # four 39-day floor-breach rows (AVAX hump may duplicate coin-best row)
    floor_inputs = []
    for r in prev["floor_check"]["floor_breach_paying_pattern_rows"]:
        floor_inputs.append({
            "coin": r["coin"],
            "pattern": r["pattern"],
            "setting": r["setting"],
            "floor_39d": {
                "worst_balance": r["worst_balance"],
                "final_balance": r["final_balance"],
                "floor_safe": False,
                "floor_touch": r.get("floor_touch"),
            },
        })
    floor_rows = []
    floor_row_map = {}
    for fi in floor_inputs:
        key = (fi["coin"], fi["pattern"],
               norm_setting(fi["setting"])["window_min"],
               norm_setting(fi["setting"])["entry_move_pct"],
               norm_setting(fi["setting"])["goal_pct"],
               norm_setting(fi["setting"])["hold_min"])
        # find matching already evaluated row if it is one of the 13 coin-best rows
        match = None
        for r in rows:
            st = r["setting"]
            if (r["coin"] == fi["coin"] and r["pattern"] == fi["pattern"]
                    and st["window_min"] == key[2]
                    and st["entry_move_pct"] == key[3]
                    and st["goal_pct"] == key[4]
                    and st["hold_min"] == key[5]):
                match = r
                break
        if match is None:
            match = eval_row(data, coins, fi, "floor_flag_39d",
                             "floor_flag_extra", fi["floor_39d"])
        floor_rows.append(match)
        floor_row_map[(fi["coin"], fi["pattern"])] = match
        print("floor", fi["coin"], fi["pattern"],
              "39d worst", fi["floor_39d"]["worst_balance"],
              "main worst", match["main_walk"]["worst_balance"],
              "main safe", match["main_walk"]["floor_safe"], flush=True)

    # summary for the 13 coin-best rows only
    survive_rows = [r for r in rows if r["pass"]]
    fail_rows = [r for r in rows if not r["pass"]]
    reason_counts = {}
    for r in fail_rows:
        for rs in r["reasons"]:
            reason_counts[rs] = reason_counts.get(rs, 0) + 1

    # matrix entries: pass + main floor safe from coin-best rows, plus AVAX
    # through the locked reference if it passes and is floor safe.
    matrix = []
    matrix_details = []
    for r in survive_rows:
        if r["main_walk"]["floor_safe"]:
            matrix.append(r["coin"])
            matrix_details.append({
                "coin": r["coin"], "via": "39d_coin_best",
                "pattern": r["pattern"], "setting": r["setting"],
                "test_net_pct": r["test_net_pct"],
                "worst_balance": r["main_walk"]["worst_balance"],
            })
    if ref["pass"] and ref["main_walk"]["floor_safe"] and "AVAXUSD" not in matrix:
        matrix.append("AVAXUSD")
        matrix_details.append({
            "coin": "AVAXUSD", "via": "locked_avax_dip_reference",
            "pattern": ref["pattern"], "setting": ref["setting"],
            "test_net_pct": ref["test_net_pct"],
            "worst_balance": ref["main_walk"]["worst_balance"],
        })
    survivors_floor_safe = [r["coin"] for r in survive_rows
                            if r["main_walk"]["floor_safe"]]
    survivors_floor_breach = [
        {"coin": r["coin"], "pattern": r["pattern"],
         "setting": r["setting"],
         "main_worst_balance": r["main_walk"]["worst_balance"],
         "main_final_balance": r["main_walk"]["final_balance"]}
        for r in survive_rows if not r["main_walk"]["floor_safe"]]
    failed_row_coins = sorted(set(r["coin"] for r in fail_rows))
    easy_luck = [c for c in coins if c not in set(matrix)
                 and c not in set(survivors_floor_safe)
                 and c not in set(r["coin"] for r in survivors_floor_breach)]

    doc = {
        "format": "scout_sequence_unseen39_revalidate_result_v1",
        "kind": "sequence_unseen39_fixed_setting_revalidation",
        "created_at": now_iso(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "branch": "sandbox-results",
        "discovery_only": False,
        "tape": {
            "file": "sequence_2026_12_21/race_bars_back.npz",
            "window": ["2026-01-01", "2026-08-12"],
            "days": N_DAYS,
            "tune_days": TUNE_DAYS,
            "test_days": N_DAYS - TUNE_DAYS,
            "coins": coins,
            "source_rows": "sweep_out/sequence_unseen39_rambo.json (39 days 2026-08-13..2026-09-21)",
        },
        "rule": {
            "setting_policy": "fixed from 39-day coin-best row; not re-picked",
            "cost_rt": COST_RT,
            "min_trades_per_half": MIN_TRADES,
            "pass_rule": ("tune_trades>=10, tune_net>0, test_trades>=10, "
                          "test_net>0, test_net>fixed_setting_20_shuffle_max"),
            "net_measure": "mean net % per trade (same as first coin scan)",
            "shuffle": ("20 whole-day block shuffles inside each half, stitched "
                        "at previous close; same fixed setting on every "
                        "shuffled tape; same seed base 20261221"),
            "floor_walk": ("one position at a time; $1,000 start; order = "
                           "min($1,000, 5% * balance / stop); floor $970 on "
                           "worst open mark and realised close; full 224 days"),
        },
        "reference": ref,
        "rows": rows,
        "floor_flag_rows": floor_rows,
        "summary": {
            "coin_best_rows": len(rows),
            "survivors_13": len(survive_rows),
            "survivor_coins": [r["coin"] for r in survive_rows],
            "survivor_rows": [
                {"coin": r["coin"], "pattern": r["pattern"],
                 "setting": r["setting"],
                 "tune_net_pct": r["tune_net_pct"],
                 "tune_trades": r["tune_trades"],
                 "test_net_pct": r["test_net_pct"],
                 "test_trades": r["test_trades"],
                 "shuffle_max_pct": r["shuffle_max_pct"],
                 "main_worst_balance": r["main_walk"]["worst_balance"],
                 "main_floor_safe": r["main_walk"]["floor_safe"]}
                for r in survive_rows],
            "fail_count": len(fail_rows),
            "fail_reasons": reason_counts,
            "reference_pass": ref["pass"],
            "reference_main_floor_safe": ref["main_walk"]["floor_safe"],
            "floor_flag_results": [
                {"coin": r["coin"], "pattern": r["pattern"],
                 "setting": r["setting"],
                 "floor_39d_worst": (r["floor_39d"] or {}).get("worst_balance"),
                 "floor_39d_safe": (r["floor_39d"] or {}).get("floor_safe"),
                 "main_worst_balance": r["main_walk"]["worst_balance"],
                 "main_final_balance": r["main_walk"]["final_balance"],
                 "main_floor_safe": r["main_walk"]["floor_safe"],
                 "main_floor_touch": r["main_walk"]["floor_touch"]}
                for r in floor_rows],
            "survivors_floor_safe_coins": survivors_floor_safe,
            "survivors_floor_breach": survivors_floor_breach,
            "failed_revalidation_coins": failed_row_coins,
            "matrix_coins": matrix,
            "matrix_details": matrix_details,
            "easy_days_luck_coins": easy_luck,
            "verdict": (
                f"13-row survivors: {len(survive_rows)}/13; locked AVAX dip "
                f"reference {'PASS' if ref['pass'] else 'FAIL'}; floor flags "
                "tested on main tape; matrix entries: "
                + (", ".join(matrix) if matrix else "none") + "."),
        },
        "elapsed_s": round(time.time() - t0, 2),
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print(json.dumps(doc["summary"], indent=2)[:4000])


if __name__ == "__main__":
    main()
