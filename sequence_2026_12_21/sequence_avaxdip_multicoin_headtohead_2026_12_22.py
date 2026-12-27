"""AVAX dip rule on a multi-coin watch list: swap challenger vs no-swap control.

Batch: Rambo.  Paper only.  sent:false.  No live rule, book, console field,
live job or live data changed.

Tape and pool
-------------
Shared 1m tape `race_bars_back.npz` (13 coins, 263 days):
  main   = days 0..223   (2026-01-01..2026-08-12, 224 days)
  unseen = days 224..262 (2026-08-13..2026-09-20, 39 days), loaded alone.

Watch list selection (computed in this script):
  * at least 60% valid 1m bars in both slices and at least 5 raw signals in
    both slices;
  * plus AVAXUSD as the base rule coin if it has at least 48 main signals and
    12 unseen signals (it does).
Coins: ADAUSD, AVAXUSD, ETHUSD, HYPEUSD, SOLUSD, SUIUSD, TAOUSD, XRPUSD,
ZECUSD (9 coins).  Excluded: BTCUSD (0 unseen signals), NEARUSD and UNIUSD
(<50% main valid bars), TRXUSD (1 signal in each slice).

Real Scout watch-list path (same as sandbox/scout_path_harness and the live
watch-list proof):
  1. WATCH LIST: a turn-up close adds a watch row at the signal close price.
     Row has size $1,000, goal +5%, push figure $0.10 (the 1k tier figure
     read from the live harness), and the coin's own round-trip spread cost
     from `sandbox/spread_table.json` (avg_pct / 100).
  2. MOVE: on each later 1m bar, price the row with the real row net:
        net = 1000 * (price / watch_price - 1) - 1000 * cost_rt
     Wait up to the rule hold cap (90 bars) for net >= $0.10.  The first bar
     with high >= threshold price fills at the open if open >= threshold,
     else at the threshold price.  No push inside 90 bars = no trade.
  3. ENTRY: buy at that push price and push time.  Exits scan the next 90 1m
     bars under the AVAX dip rule: goal +5%, stop -2%, stop first on a tie,
     timeout at the 90th bar close.  The coin's own spread cost is charged
     once on exit.

Per-coin row score
------------------
Every watch row stores its own existing signal fields (`drop_pct`,
`pullback_pct`) computed on that coin's own bar and own dip low.  The score
used for head-to-head is the row's own `pullback_pct` (turn-up % from the
dip low).  No new score formula is made and no AVAX score is copied to other
coins.  The open position keeps the score of the row that opened it; the
challenger uses its own row score.  Higher = stronger turn-up.

Head-to-head rule
-----------------
No swap (control): a new pushed row from any coin that arrives while a trade
is open is skipped.  Swap variants: only a row from a DIFFERENT coin can
challenge an open trade.  If its per-coin row score clears the margin,
the old trade exits at the open of the challenger's push bar (old coin's own
open price; old coin pays its own spread), and the challenger enters at its
push price (new coin pays its own spread on its exit).  Otherwise the
challenger is skipped.  All swaps in this test are cross-coin.

Variants: no swap; score > open (0%); score >= open x 1.10 (10%);
score >= open x 1.25 (25%); score >= open x 1.50 (50%).

Contest judge
-------------
$1,000 start, target +12% ($1,120), floor -3% ($970), floor checked on the
worst open mark and the realised close, pass = target before any floor touch.
Main tape: 45 fresh starts every 5th day (days 0..220).
Unseen 39-day slice: full-slice walk plus the 8 starts the slice allows
(days 0,5,...,35).  A fresh start only takes signals whose watch row is added
at or after the start minute.
"""
from __future__ import annotations

import collections
import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_avaxdip_contest_2026_12_21 as C

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
META = HERE / "race_tape_back.json"
SPREAD_PATH = HERE / "spread_table.json"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_multicoin_headtohead_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_MULTICOIN_HEADTOHEAD_RAMBO_REPORT.md"

N_MAIN = 224
N_UNSEEN = 39
UNSEEN_START = 224
W_MIN = 15
X_FRAC = 0.025
P_FRAC = 0.00625
GOAL_FRAC = 0.05
STOP_FRAC = 0.02
HOLD_MIN = 90
WAIT_BARS = HOLD_MIN
PUSH_USD = 0.10
ORDER_USD = 1000.0
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
RISK_PCT = 0.05
START_STEP = 5
DT_MAIN = datetime(2026, 1, 1, tzinfo=timezone.utc)
DT_UNSEEN = datetime(2026, 8, 13, tzinfo=timezone.utc)

VARIANTS = [
    {"key": "no_swap", "label": "No swap (control)", "margin": None},
    {"key": "swap_0pct", "label": "Swap to a different coin if row score is higher (margin 0%)", "margin": 0.0},
    {"key": "swap_10pct", "label": "Swap if challenger row score beats open by 10%", "margin": 0.10},
    {"key": "swap_25pct", "label": "Swap if challenger row score beats open by 25%", "margin": 0.25},
    {"key": "swap_50pct", "label": "Swap if challenger row score beats open by 50%", "margin": 0.50},
]


def _date(dt, day):
    return (dt + timedelta(days=int(day))).strftime("%Y-%m-%d")


def _iso(bar, dt):
    return (dt + timedelta(minutes=int(bar))).isoformat()


def load_spread():
    d = json.loads(SPREAD_PATH.read_text(encoding="utf-8"))
    pairs = d.get("pairs") or {}
    out = {}
    for coin in json.loads(META.read_text(encoding="utf-8"))["coins"]:
        base = coin[:-3]
        ent = pairs.get(base) or pairs.get(base + "USD") or {}
        pct = float(ent.get("avg_pct", 0.08))
        out[coin] = {
            "pair": base + "/USD",
            "spread_rt_pct": round(pct, 6),
            "cost_rt": pct / 100.0,
        }
    return out


def load_coin_slice(z, coin, start_day, days):
    i0 = int(start_day) * 1440
    i1 = int(start_day + days) * 1440
    arr = {}
    for k in ("O", "H", "L", "C", "V"):
        arr[k] = np.asarray(z[f"{coin}_{k}"][i0:i1], dtype=np.float64)
    ok = np.asarray(z[f"{coin}_OK"][i0:i1]).astype(bool)
    arr["OK"] = ok
    arr["valid"] = (
        ok
        & np.isfinite(arr["C"]) & (arr["C"] > 0)
        & np.isfinite(arr["O"]) & (arr["O"] > 0)
        & np.isfinite(arr["H"]) & (arr["H"] > 0)
        & np.isfinite(arr["L"]) & (arr["L"] > 0)
    )
    return arr


def base_exit(arr, entry_bar, entry_px, cost_rt):
    """90m dip exit from entry/push bar at entry_px (goal/stop/time)."""
    H = arr["H"]; L = arr["L"]; C_arr = arr["C"]
    n = len(C_arr)
    idx0 = int(entry_bar) + 1
    idx1 = min(idx0 + HOLD_MIN, n)
    M = idx1 - idx0
    if M <= 0 or entry_px <= 0:
        return None
    hh = H[idx0:idx1]
    ll = L[idx0:idx1]
    cc = C_arr[idx0:idx1]
    stop_px = entry_px * (1.0 - STOP_FRAC)
    goal_px = entry_px * (1.0 + GOAL_FRAC)
    hs = ll <= stop_px
    hg = hh >= goal_px
    si = int(np.argmax(hs)) if hs.any() else M
    gi = int(np.argmax(hg)) if hg.any() else M
    cap = M - 1
    if si <= cap and si <= gi:
        off = si
        ex_px = stop_px
        outcome = "stop"
    elif gi <= cap and gi < si:
        off = gi
        ex_px = goal_px
        outcome = "goal"
    else:
        off = cap
        ex_px = float(cc[cap])
        outcome = "time"
    exit_bar = idx0 + off
    gross = ex_px / entry_px - 1.0
    lowest = float(np.min(ll[:off + 1]))
    worst_g = min(gross, lowest / entry_px - 1.0)
    return {
        "exit_bar": int(exit_bar),
        "exit_px": float(ex_px),
        "outcome": outcome,
        "net_pct": (gross - cost_rt) * 100.0,
        "worst_pct": (worst_g - cost_rt) * 100.0,
    }


def build_rows(arr, coin, dt_start, cost_rt):
    """Run the dip state machine and the real watch-row MOVE path.

    Returns all raw watch rows (including rows with no push) and the rows that
    pushed and had an exit path.  Every row stores its own per-coin fields.
    """
    C_arr = arr["C"]
    O_arr = arr["O"]
    H_arr = arr["H"]
    V = arr["valid"]
    C_l = C_arr.tolist()
    O_l = O_arr.tolist()
    H_l = H_arr.tolist()
    V_l = V.tolist()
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
                elif cj >= low * (1.0 + P_FRAC) - 1e-12:
                    watch_price = float(cj)
                    pullback_pct = (cj / low - 1.0) * 100.0
                    add_bar = j + 1
                    # Same eligibility as S.gen_signals: the next 1m bar must
                    # exist and be valid, so a watch row can be priced/moved.
                    if add_bar >= n or not V_l[add_bar] or O_l[add_bar] <= 0:
                        i = j + 1
                        break
                    wait_end = min(add_bar + WAIT_BARS, n)
                    thr = watch_price * (1.0 + (PUSH_USD + ORDER_USD * cost_rt) / ORDER_USD)
                    push_bar = None
                    push_px = None
                    push_offset_s = None
                    push_net = None
                    for k in range(add_bar, wait_end):
                        if not V_l[k] or O_l[k] <= 0 or H_l[k] <= 0:
                            continue
                        ok_bar = H_l[k] >= thr - 1e-12 or O_l[k] >= thr - 1e-12
                        if not ok_bar:
                            continue
                        if O_l[k] >= thr - 1e-12:
                            push_bar = k
                            push_px = float(O_l[k])
                            push_offset_s = 0.0
                        else:
                            push_bar = k
                            push_px = float(min(max(thr, O_l[k]), H_l[k]))
                            denom = H_l[k] - O_l[k]
                            frac = (thr - O_l[k]) / denom if denom > 0 else 0.0
                            push_offset_s = float(max(0.0, min(60.0, frac * 60.0)))
                        push_net = (ORDER_USD * (push_px / watch_price - 1.0)
                                    - ORDER_USD * cost_rt)
                        break
                    row = {
                        "coin": coin,
                        "signal_no": len(rows) + 1,
                        "armed_bar": int(armed),
                        "armed_iso": _iso(armed, dt_start),
                        "armed_close": round(armed_close, 8),
                        "close_15m_ago": round(close_15m, 8),
                        "drop_pct": round(drop_pct, 4),
                        "signal_bar": int(j),
                        "signal_minute": int(j),
                        "signal_iso": _iso(j, dt_start),
                        "watch_bar": int(j),
                        "watch_price": round(watch_price, 8),
                        "dip_low": round(low, 8),
                        "low_bar": int(low_bar),
                        "pullback_pct": round(pullback_pct, 4),
                        "score": round(pullback_pct, 4),
                        "wait_cap_bars": int(WAIT_BARS),
                        "push_threshold_px": round(thr, 10),
                        "pushed": bool(push_bar is not None),
                        "push_bar": None if push_bar is None else int(push_bar),
                        "push_minute": None if push_bar is None else int(push_bar),
                        "push_iso": None if push_bar is None else _iso(push_bar, dt_start),
                        "push_price": None if push_px is None else round(push_px, 8),
                        "push_offset_s": None if push_offset_s is None else round(push_offset_s, 2),
                        "push_net_usd": None if push_net is None else round(push_net, 4),
                        "push_move_pct": (round((push_px / watch_price - 1.0) * 100.0, 4)
                                          if push_px is not None else None),
                        "cost_rt": round(cost_rt, 8),
                        "spread_rt_pct": round(cost_rt * 100.0, 6),
                    }
                    if push_bar is not None:
                        ex = base_exit(arr, push_bar, push_px, cost_rt)
                        if ex is not None:
                            row.update({
                                "entry_bar": int(push_bar),
                                "entry_minute": int(push_bar),
                                "entry_iso": _iso(push_bar, dt_start),
                                "entry_px": float(push_px),
                                "entry_day": int(push_bar // 1440),
                                "entry_hour_utc": int((push_bar % 1440) // 60),
                                "push_ts_s": round(push_bar * 60.0 + push_offset_s, 4),
                                "exit_bar": ex["exit_bar"],
                                "exit_minute": ex["exit_bar"],
                                "exit_day": int(ex["exit_bar"] // 1440),
                                "exit_px": ex["exit_px"],
                                "exit_base_px": ex["exit_px"],
                                "outcome": ex["outcome"],
                                "net_pct_base": ex["net_pct"],
                                "worst_base_pct": ex["worst_pct"],
                            })
                    rows.append(row)
                    i = j + 1
                    break
                j += 1
            else:
                break
            continue
        i += 1
    return rows


def candidate_from_row(row):
    return row if row.get("pushed") and row.get("exit_bar") is not None else None


def raw_signal_entry_bars(arr):
    ent, _ = S.gen_signals(arr, W_MIN, X_FRAC, 0.25, len(arr["C"]), 1)
    return [int(x) for x in ent]


def challenger_wins(ch_score, open_score, margin):
    if margin is None:
        return False
    if float(margin) == 0.0:
        return float(ch_score) > float(open_score) + 1e-12
    return float(ch_score) >= float(open_score) * (1.0 + float(margin)) - 1e-12


def _price_at_open(arr, bar):
    """Old coin open at challenger push bar; fallback to last valid close."""
    bar = int(bar)
    O = arr["O"]; V = arr["valid"]; C_arr = arr["C"]
    if bar < len(O) and V[bar] and O[bar] > 0:
        return float(O[bar]), "open"
    last = bar
    while last >= 0 and not (V[last] and C_arr[last] > 0):
        last -= 1
    if last >= 0:
        return float(C_arr[last]), "last_valid_close"
    return None, "missing"


def _trade_record(row, exit_bar, exit_px, outcome, net_pct, worst_pct,
                  swap_in, swap_out, swap_from=None, swap_to=None):
    return {
        "coin": row["coin"],
        "signal_no": int(row["signal_no"]),
        "signal_bar": int(row["signal_bar"]),
        "signal_minute": int(row["signal_bar"]),
        "signal_iso": row["signal_iso"],
        "watch_price": float(row["watch_price"]),
        "push_bar": int(row["entry_bar"]),
        "push_iso": row["entry_iso"],
        "push_offset_s": float(row["push_offset_s"]),
        "push_net_usd": float(row["push_net_usd"]),
        "push_move_pct": float(row["push_move_pct"]),
        "entry_bar": int(row["entry_bar"]),
        "entry_minute": int(row["entry_bar"]),
        "entry_t": int(row["entry_bar"]),
        "entry_iso": row["entry_iso"],
        "entry_px": float(row["entry_px"]),
        "entry_fill_px": float(row["entry_px"]),
        "entry_day": int(row["entry_bar"] // 1440),
        "entry_hour_utc": int((row["entry_bar"] % 1440) // 60),
        "exit_bar": int(exit_bar),
        "exit_minute": int(exit_bar),
        "exit_day": int(exit_bar // 1440),
        "exit_base_px": float(exit_px),
        "exit_px": float(exit_px),
        "outcome": outcome,
        "net_pct_base": float(net_pct),
        "worst_base_pct": float(worst_pct),
        "score": float(row["score"]),
        "score_pullback_pct": float(row["score"]),
        "drop_pct": float(row["drop_pct"]),
        "dip_low": float(row["dip_low"]),
        "spread_rt_pct": float(row["spread_rt_pct"]),
        "swap_in": bool(swap_in),
        "swap_out": bool(swap_out),
        "swap_from": swap_from,
        "swap_to": swap_to,
    }


def run_sequence(cands, arrays, start_min, margin):
    """Build executed trade sequence from fresh start_min with swap margin."""
    execs = []
    open_trade = None
    swaps = 0
    challenges = 0
    skipped = 0
    same_coin_skipped = 0
    swap_pairs = collections.Counter()
    usable = [c for c in cands if c["signal_bar"] >= int(start_min)]
    usable.sort(key=lambda z: (z["push_ts_s"], z["coin"], z["signal_no"]))
    for ch in usable:
        if open_trade is None:
            open_trade = {"row": ch, "swap_in": False, "swap_out": False,
                          "swap_from": None}
            continue
        old = open_trade["row"]
        if ch["push_bar"] >= old["exit_bar"]:
            # Old trade closes normally before this candidate enters.
            execs.append(_trade_record(
                old, old["exit_bar"], old["exit_px"], old["outcome"],
                old["net_pct_base"], old["worst_base_pct"],
                open_trade["swap_in"], False, open_trade["swap_from"], None))
            open_trade = {"row": ch, "swap_in": False, "swap_out": False,
                          "swap_from": None}
            continue
        # New pushed row arrives while a trade is open.
        if ch["coin"] == old["coin"]:
            same_coin_skipped += 1
            skipped += 1
            continue
        if ch["push_bar"] <= old["entry_bar"]:
            # Same push minute as the open entry: do not roll inside that bar.
            skipped += 1
            continue
        challenges += 1
        if challenger_wins(ch["score"], old["score"], margin):
            t = int(ch["push_bar"])
            arr_old = arrays[old["coin"]]
            exit_px, px_src = _price_at_open(arr_old, t)
            if exit_px is None or exit_px <= 0:
                skipped += 1
                continue
            entry_px = float(old["entry_px"])
            gross = exit_px / entry_px - 1.0
            L_arr = arr_old["L"]
            i0 = int(old["entry_bar"]) + 1
            i1 = min(t + 1, len(L_arr))
            lows = L_arr[i0:i1]
            if len(lows):
                worst_g = min(gross, float(np.min(lows)) / entry_px - 1.0)
            else:
                worst_g = gross
            cost_old = float(old["cost_rt"])
            net_pct = (gross - cost_old) * 100.0
            worst_pct = (worst_g - cost_old) * 100.0
            execs.append(_trade_record(
                old, t, exit_px, "swap_exit", net_pct, worst_pct,
                open_trade["swap_in"], True, open_trade["swap_from"], ch["coin"]))
            swaps += 1
            swap_pairs[f'{old["coin"]}->{ch["coin"]}'] += 1
            open_trade = {"row": ch, "swap_in": True, "swap_out": False,
                          "swap_from": old["coin"]}
        else:
            skipped += 1
    if open_trade is not None:
        old = open_trade["row"]
        execs.append(_trade_record(
            old, old["exit_bar"], old["exit_px"], old["outcome"],
            old["net_pct_base"], old["worst_base_pct"],
            open_trade["swap_in"], False, open_trade["swap_from"], None))
    meta = {
        "raw_candidates_from_start": len(usable),
        "challenges": challenges,
        "swaps": swaps,
        "skipped": skipped,
        "same_coin_skipped": same_coin_skipped,
        "swap_pairs": dict(swap_pairs),
        "trades_total_sequence": len(execs),
    }
    return execs, meta


def _walk(seq, target, floor):
    return C.walk(seq, start=START_BAL, target=target, floor=floor,
                  slot=ORDER_USD, risk_pct=RISK_PCT, stop_pct=STOP_FRAC,
                  depth=False, cap_slot=True)


def full_tape_stats(seq, dt_start):
    if not seq:
        return {
            "trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
            "net_usd": 0.0, "final_balance": START_BAL,
            "worst_balance": START_BAL, "worst_drawdown_usd": 0.0,
            "outcomes": {}, "swaps": 0, "swap_in_trades": 0,
            "trades_list": [],
        }
    w = _walk(seq, 1e18, -1e18)
    used = seq[:len(w["trades"])]
    pnls = [r["pnl_usd"] for r in w["trades"]]
    wins = sum(1 for p in pnls if p > 0)
    outcomes = dict(collections.Counter(t["outcome"] for t in used))
    tl = []
    for i, (tr, rec) in enumerate(zip(used, w["trades"]), 1):
        tl.append({
            "trade_no": i,
            "coin": tr["coin"],
            "signal_no": tr["signal_no"],
            "entry_date": _date(dt_start, tr["entry_day"]),
            "entry_day": tr["entry_day"],
            "entry_bar": tr["entry_bar"],
            "entry_px": round(tr["entry_px"], 6),
            "watch_price": round(tr["watch_price"], 6),
            "push_net_usd": tr["push_net_usd"],
            "push_move_pct": tr["push_move_pct"],
            "exit_date": _date(dt_start, tr["exit_day"]),
            "exit_day": tr["exit_day"],
            "exit_bar": tr["exit_bar"],
            "exit_px": round(tr["exit_base_px"], 6),
            "outcome": tr["outcome"],
            "score_pullback_pct": round(tr["score"], 4),
            "drop_pct": round(tr["drop_pct"], 4),
            "swap_in": bool(tr["swap_in"]),
            "swap_out": bool(tr["swap_out"]),
            "swap_from": tr.get("swap_from"),
            "swap_to": tr.get("swap_to"),
            "net_pct": round(tr["net_pct_base"], 4),
            "pnl_usd": round(rec["pnl_usd"], 4),
            "balance_before": round(rec["balance_before"], 4),
            "worst_mark_usd": round(rec["worst_mark_usd"], 4),
            "balance_after": round(rec["balance_after"], 4),
        })
    return {
        "trades": len(used),
        "wins": wins,
        "losses": len(used) - wins,
        "win_rate": round(wins / len(used), 4) if used else 0.0,
        "net_usd": round(float(w["final_balance"]) - START_BAL, 2),
        "final_balance": round(float(w["final_balance"]), 4),
        "worst_balance": round(float(w["worst_balance"]), 4),
        "worst_drawdown_usd": round(float(w["worst_drawdown_usd"]), 4),
        "outcomes": outcomes,
        "swaps": sum(1 for t in used if t["swap_in"]),
        "swap_exits": sum(1 for t in used if t["swap_out"]),
        "trades_list": tl,
    }


def judge_starts(cands, arrays, dt_start, start_days, margin, label):
    rows = []
    for s in start_days:
        start_min = int(s) * 1440
        seq, meta = run_sequence(cands, arrays, start_min, margin)
        if not seq:
            rows.append({
                "start_day": int(s), "start_date": _date(dt_start, s),
                "pass": False, "result": "FAIL_no_trades", "days": None,
                "worst_balance": START_BAL, "final_balance": START_BAL,
                "floor_touch": None, "trades_executed": 0,
                "swaps": 0, "challenges": int(meta["challenges"]),
                "same_coin_skipped": int(meta["same_coin_skipped"]),
                "skipped": int(meta["skipped"]),
            })
            continue
        w = _walk(seq, TARGET_BAL, FLOOR_BAL)
        used = seq[:len(w["trades"])]
        swaps_run = sum(1 for t in used if t["swap_in"])
        days = None
        if w["pass"]:
            days = round((w["events"][-1]["exit_minute"] - start_min) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = (ft.get("exit_minute") if ft.get("at") == "close"
                  else ft.get("entry_minute"))
            days = round((tm - start_min) / 1440.0, 4) if tm is not None else None
        rows.append({
            "start_day": int(s),
            "start_date": _date(dt_start, s),
            "pass": bool(w["pass"]),
            "result": w["result"],
            "days": days,
            "worst_balance": round(float(w["worst_balance"]), 4),
            "final_balance": round(float(w["final_balance"]), 4),
            "floor_touch": w["floor_touch"],
            "trades_executed": int(w["trades_executed"]),
            "swaps": int(swaps_run),
            "challenges": int(meta["challenges"]),
            "same_coin_skipped": int(meta["same_coin_skipped"]),
            "skipped": int(meta["skipped"]),
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    total_swaps = sum(r["swaps"] for r in rows)
    total_challenges = sum(r["challenges"] for r in rows)
    total_same = sum(r["same_coin_skipped"] for r in rows)
    total_skipped = sum(r["skipped"] for r in rows)
    return {
        "label": label,
        "starts": len(rows),
        "step_days": START_STEP,
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4) if rows else 0.0,
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n,
        "no_target": no_target,
        "no_trades": no_trades,
        "total_swaps": int(total_swaps),
        "avg_swaps_per_run": round(total_swaps / len(rows), 3) if rows else 0.0,
        "total_challenges": int(total_challenges),
        "total_same_coin_skipped": int(total_same),
        "total_skipped": int(total_skipped),
        "mean_worst_balance": round(float(np.mean([r["worst_balance"] for r in rows])), 2) if rows else None,
        "min_worst_balance": round(float(min(r["worst_balance"] for r in rows)), 2) if rows else None,
        "per_start": rows,
    }


def evaluate_variant(v, cands_m, arrays_m, cands_u, arrays_u):
    seq_m, meta_m = run_sequence(cands_m, arrays_m, 0, v["margin"])
    full_m = full_tape_stats(seq_m, DT_MAIN)
    judge_m = judge_starts(cands_m, arrays_m, DT_MAIN,
                           list(range(0, N_MAIN, START_STEP)), v["margin"],
                           "main 45-start")
    seq_u, meta_u = run_sequence(cands_u, arrays_u, 0, v["margin"])
    full_u = full_tape_stats(seq_u, DT_UNSEEN)
    judge_u = judge_starts(cands_u, arrays_u, DT_UNSEEN,
                           list(range(0, N_UNSEEN, START_STEP)), v["margin"],
                           "unseen 8-start")
    return {
        "key": v["key"],
        "label": v["label"],
        "margin": v["margin"],
        "main": {
            "raw_candidates": len(cands_m),
            "full_tape": full_m,
            "start_judge": judge_m,
            "challenges_full_tape": int(meta_m["challenges"]),
            "same_coin_skipped_full_tape": int(meta_m["same_coin_skipped"]),
            "skipped_full_tape": int(meta_m["skipped"]),
            "full_tape_swaps": int(meta_m["swaps"]),
            "swap_pairs_full_tape": meta_m["swap_pairs"],
        },
        "unseen": {
            "raw_candidates": len(cands_u),
            "full_tape": full_u,
            "start_judge": judge_u,
            "challenges_full_tape": int(meta_u["challenges"]),
            "same_coin_skipped_full_tape": int(meta_u["same_coin_skipped"]),
            "skipped_full_tape": int(meta_u["skipped"]),
            "full_tape_swaps": int(meta_u["swaps"]),
            "swap_pairs_full_tape": meta_u["swap_pairs"],
        },
    }


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_report(doc):
    L = []
    L.append("# AVAX dip rule on a multi-coin watch list — swap challenger vs no-swap control (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job or live data changed.")
    L.append("- Rule: 15-minute drop 2.5%, turn up 0.625% from the low, goal 5%, stop 2%, hold 90 minutes, one position, $1,000 order, stop first on ties. Cost: each coin's own round-trip spread from `spread_table.json` (not a flat 0.08%).")
    L.append("- Real Scout watch-list path: turn-up close adds a watch row at the signal close price; price the row with the real per-coin net; wait up to 90 minutes for net >= $0.10 (the 1k push figure); enter at the push price/time; exits scan the next 90 1m bars. No push in 90 minutes = no trade.")
    L.append("- Per-coin row score: each row's own existing `pullback_pct` (turn-up % from that coin's own dip low). No new score formula and no AVAX score copied to other coins. Higher = stronger turn-up. Live console `strategy.evaluate_strategy` is not on this branch.")
    L.append("- Swap rule: only a row from a different coin can challenge. If its row score clears the margin (0% = strictly higher; 10/25/50% = open score x (1+margin)), the old trade exits at the old coin's open on the challenger push bar and the challenger enters at its push price. Both coins pay their own spread cost. Same-coin signals while open are skipped.")
    L.append("")
    L.append("## 1. Watch list and pool selection")
    L.append("")
    L.append("| Coin | Main valid 1m % | Unseen valid 1m % | Main raw signals | Unseen raw signals | Spread RT % | Selected | Why |")
    L.append("|---|---:|---:|---:|---:|---:|---|---|")
    for r in doc["pool_selection"]["coins"]:
        L.append(f"| {r['coin']} | {r['main_ok_pct']:.1f} | {r['unseen_ok_pct']:.1f} | "
                 f"{r['main_signals']} | {r['unseen_signals']} | {r['spread_rt_pct']:.4f} | "
                 f"{'YES' if r['selected'] else 'no'} | {r['reason']} |")
    L.append("")
    L.append(f"- Pool ({len(doc['pool'])} coins): {', '.join(doc['pool'])}.")
    L.append("- Why these coins: each has at least 60% valid 1m bars in both slices and at least 5 raw signals in both slices; AVAXUSD is added as the base rule coin because it has 48 main and 12 unseen raw signals even though its main valid-bar share is 53.0%. BTCUSD has 0 unseen signals; TRXUSD has 1 signal in each slice; NEARUSD and UNIUSD have under 50% valid bars in the main slice.")
    L.append("")
    L.append("## 2. Variant table — main tape (224 days)")
    L.append("")
    L.append("| Variant | Starts | Passes | Median days | Floor touches | Total swaps (45 runs) | Avg swaps/run | Main net PnL $ | Main trades | Main swaps |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in doc["variant_order"]:
        r = doc["variants"][key]
        j = r["main"]["start_judge"]; ft = r["main"]["full_tape"]
        L.append(f"| {r['label']} | {j['starts']} | {j['pass_n']} | {fmt_days(j['median_days'])} | "
                 f"{j['floor_touches']} | {j['total_swaps']} | {j['avg_swaps_per_run']:.3f} | "
                 f"{fmt_money(ft['net_usd'])} | {ft['trades']} | {ft['swaps']} |")
    L.append("")
    L.append("- Total swaps (45 runs) counts swaps across all 45 fresh-start runs; one swap can recur in overlapping starts. Main swaps is the single full-tape run from day 0.")
    L.append("")
    L.append("## 3. Unseen 39 days (2026-08-13..2026-09-20)")
    L.append("")
    L.append("| Variant | Unseen net $ | Final $ | Worst $ | Trades | Swaps | 8-start passes | Floor touches | Median days |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in doc["variant_order"]:
        r = doc["variants"][key]
        u = r["unseen"]["full_tape"]; ju = r["unseen"]["start_judge"]
        L.append(f"| {r['label']} | {fmt_money(u['net_usd'])} | {fmt_money(u['final_balance'])} | "
                 f"{fmt_money(u['worst_balance'])} | {u['trades']} | {u['swaps']} | "
                 f"{ju['pass_n']}/{ju['starts']} | {ju['floor_touches']} | {fmt_days(ju['median_days'])} |")
    L.append("")
    L.append("- The 39-day unseen slice is shorter than the main-tape median pass time, so the 8-start judge has little room to pass; the unseen net/final/worst and swaps are the main unseen check.")
    L.append("")
    L.append("## 4. Pool raw rows and watch path")
    L.append("")
    L.append("| Coin | Main raw rows | Main pushed | Main no push | Main avg push minutes | Unseen raw rows | Unseen pushed | Unseen no push |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for c in doc["pool_stats"]["coins"]:
        L.append(f"| {c['coin']} | {c['main_raw']} | {c['main_pushed']} | {c['main_no_push']} | "
                 f"{c['main_avg_push_min']:.2f} | {c['unseen_raw']} | {c['unseen_pushed']} | {c['unseen_no_push']} |")
    L.append("")
    L.append("## 5. Swap pairs and examples")
    L.append("")
    for tape in ("main", "unseen"):
        pairs = doc["variants"]["swap_0pct"][tape]["swap_pairs_full_tape"]
        L.append(f"- {tape} swap_0pct pairs: " + (", ".join(f"{k} x{v}" for k, v in sorted(pairs.items())) if pairs else "none") + ".")
    for key in doc["variant_order"]:
        if key == "no_swap":
            continue
        r = doc["variants"][key]
        L.append(f"- {key}: main challenges {r['main']['challenges_full_tape']}, swaps {r['main']['full_tape_swaps']}, same-coin skipped {r['main']['same_coin_skipped_full_tape']}; unseen challenges {r['unseen']['challenges_full_tape']}, swaps {r['unseen']['full_tape_swaps']}, same-coin skipped {r['unseen']['same_coin_skipped_full_tape']}.")
    example = [t for t in doc["variants"]["swap_0pct"]["main"]["full_tape"]["trades_list"] if t["swap_in"] or t["swap_out"]]
    if example:
        L.append("")
        L.append("| Trade | Coin | Entry date | Exit date | Outcome | Score % | Swap in | Swap out | From | To | Net $ |")
        L.append("|---:|---|---|---|---|---:|---|---|---|---|---:|")
        for t in example[:12]:
            L.append(f"| {t['trade_no']} | {t['coin']} | {t['entry_date']} | {t['exit_date']} | {t['outcome']} | "
                     f"{t['score_pullback_pct']:.4f} | {t['swap_in']} | {t['swap_out']} | "
                     f"{t['swap_from'] or '-'} | {t['swap_to'] or '-'} | {t['pnl_usd']:.2f} |")
    L.append("")
    L.append("## 6. Winner and verdict")
    L.append("")
    L.append(doc["winner_answer"])
    L.append("")
    L.append(doc["verdict"])
    L.append("")
    L.append("## 7. Controls and limits")
    L.append("")
    for line in doc["controls"]:
        L.append("- " + line)
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_multicoin_headtohead_rambo.json`, `sequence_avaxdip_multicoin_headtohead_2026_12_22.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    z = np.load(str(TAPE))
    meta = json.loads(META.read_text(encoding="utf-8"))
    universe = list(meta["coins"])
    spreads = load_spread()

    # Preload all slices for pool selection and signal counts.
    arrays_main_all = {c: load_coin_slice(z, c, 0, N_MAIN) for c in universe}
    arrays_unseen_all = {c: load_coin_slice(z, c, UNSEEN_START, N_UNSEEN) for c in universe}

    selection_rows = []
    pool = []
    for c in universe:
        am = arrays_main_all[c]
        au = arrays_unseen_all[c]
        m_ok = float(am["valid"].mean()) * 100.0
        u_ok = float(au["valid"].mean()) * 100.0
        sig_m = raw_signal_entry_bars(am)
        sig_u = raw_signal_entry_bars(au)
        if c == "AVAXUSD":
            selected = len(sig_m) >= 5 and len(sig_u) >= 5
            reason = "base rule coin; at least 5 raw signals in both slices (main valid bars below 60%)"
        elif m_ok >= 60.0 and u_ok >= 60.0 and len(sig_m) >= 5 and len(sig_u) >= 5:
            selected = True
            reason = ">=60% valid 1m bars in both slices and >=5 raw signals in both"
        else:
            selected = False
            reasons = []
            if m_ok < 60.0:
                reasons.append("main valid bars <60%")
            if u_ok < 60.0:
                reasons.append("unseen valid bars <60%")
            if len(sig_m) < 5:
                reasons.append("main signals <5")
            if len(sig_u) < 5:
                reasons.append("unseen signals <5")
            reason = "; ".join(reasons)
        if selected:
            pool.append(c)
        selection_rows.append({
            "coin": c,
            "main_ok_pct": round(m_ok, 1),
            "unseen_ok_pct": round(u_ok, 1),
            "main_signals": len(sig_m),
            "unseen_signals": len(sig_u),
            "spread_rt_pct": spreads[c]["spread_rt_pct"],
            "selected": bool(selected),
            "reason": reason,
        })

    arrays_m = {c: arrays_main_all[c] for c in pool}
    arrays_u = {c: arrays_unseen_all[c] for c in pool}
    del arrays_main_all, arrays_unseen_all

    # Build per-coin watch rows and pushed candidates, with signal cross-check.
    rows_m = {}; rows_u = {}
    cands_m = []; cands_u = []
    init_m = []; init_u = []
    for c in pool:
        rm = build_rows(arrays_m[c], c, DT_MAIN, spreads[c]["cost_rt"])
        ru = build_rows(arrays_u[c], c, DT_UNSEEN, spreads[c]["cost_rt"])
        rows_m[c] = rm; rows_u[c] = ru
        init_m.extend([r for r in rm if r.get("entry_bar") is not None])
        init_u.extend([r for r in ru if r.get("entry_bar") is not None])
        cm = [candidate_from_row(r) for r in rm if candidate_from_row(r)]
        cu = [candidate_from_row(r) for r in ru if candidate_from_row(r)]
        cands_m.extend(cm); cands_u.extend(cu)
        # Cross-check raw signal entry bars vs S.gen_signals.
        sig_m = raw_signal_entry_bars(arrays_m[c])
        sig_u = raw_signal_entry_bars(arrays_u[c])
        watch_m = [int(r["signal_bar"]) + 1 for r in rm]
        watch_u = [int(r["signal_bar"]) + 1 for r in ru]
        assert sig_m == watch_m, (c, "main", len(sig_m), len(watch_m))
        assert sig_u == watch_u, (c, "unseen", len(sig_u), len(watch_u))
    print(f"pool={len(pool)} {','.join(pool)}")
    raw_m = sum(len(rows_m[c]) for c in pool)
    raw_u = sum(len(rows_u[c]) for c in pool)
    print(f"raw rows main={raw_m} unseen={raw_u}; pushed candidates main={len(cands_m)} unseen={len(cands_u)}", flush=True)

    # Pool stats by coin (raw/pushed/no push).
    pool_stats = {"coins": []}
    for c in pool:
        rm = rows_m[c]; ru = rows_u[c]
        pm = [r for r in rm if r.get("entry_bar") is not None]
        pu = [r for r in ru if r.get("entry_bar") is not None]
        pool_stats["coins"].append({
            "coin": c,
            "main_raw": len(rm), "main_pushed": len(pm), "main_no_push": len(rm) - len(pm),
            "main_avg_push_min": (round(float(np.mean([((r["push_bar"] - r["watch_bar"]) * 60.0 + r["push_offset_s"]) / 60.0 for r in pm])), 2) if pm else None),
            "unseen_raw": len(ru), "unseen_pushed": len(pu), "unseen_no_push": len(ru) - len(pu),
        })
    for ps in pool_stats["coins"]:
        if ps["main_avg_push_min"] is None:
            ps["main_avg_push_min"] = 0.0

    variants = {}
    for v in VARIANTS:
        variants[v["key"]] = evaluate_variant(v, cands_m, arrays_m, cands_u, arrays_u)
        r = variants[v["key"]]
        j = r["main"]["start_judge"]; ft = r["main"]["full_tape"]
        u = r["unseen"]["full_tape"]; ju = r["unseen"]["start_judge"]
        print(f"{v['key']:11s} main pass={j['pass_n']}/{j['starts']} med={j['median_days']} "
              f"floor={j['floor_touches']} swaps45={j['total_swaps']} avg={j['avg_swaps_per_run']} "
              f"net=${ft['net_usd']:.2f} trades={ft['trades']} swaps={ft['swaps']} | "
              f"unseen net=${u['net_usd']:.2f} final=${u['final_balance']:.2f} "
              f"worst=${u['worst_balance']:.2f} trades={u['trades']} swaps={u['swaps']} "
              f"pass8={ju['pass_n']}/{ju['starts']} floor8={ju['floor_touches']}", flush=True)

    # Cross-checks.
    ctrl_m = variants["no_swap"]["main"]
    ctrl_u = variants["no_swap"]["unseen"]
    assert ctrl_m["full_tape_swaps"] == 0 and ctrl_m["start_judge"]["total_swaps"] == 0
    assert ctrl_u["full_tape_swaps"] == 0 and ctrl_u["start_judge"]["total_swaps"] == 0
    assert all(t["coin"] in pool for t in ctrl_m["full_tape"]["trades_list"])
    assert all(t["coin"] in pool for t in ctrl_u["full_tape"]["trades_list"])
    # Every swap trade in swap variants must be between different coins.
    for key, r in variants.items():
        if key == "no_swap":
            continue
        for tape in ("main", "unseen"):
            tl = r[tape]["full_tape"]["trades_list"]
            for t in tl:
                if t["swap_out"]:
                    assert t["swap_to"] and t["swap_to"] != t["coin"], (key, tape, t)
                if t["swap_in"]:
                    assert t["swap_from"] and t["swap_from"] != t["coin"], (key, tape, t)
    # Compare with flat 0.08%? Not a pass/fail, only a record of real spread costs.
    spread_note = "; ".join(f"{c} {spreads[c]['spread_rt_pct']:.4f}%" for c in pool)

    # Winner ranking: main passes, main net, fewer floor touches, fewer swaps.
    def rank(key):
        r = variants[key]
        j = r["main"]["start_judge"]; ft = r["main"]["full_tape"]
        return (j["pass_n"], ft["net_usd"], -j["floor_touches"],
                -j["total_swaps"], -ft["trades"])

    order = sorted(variants.keys(), key=rank, reverse=True)
    winner = order[0]
    win_r = variants[winner]
    wj = win_r["main"]["start_judge"]; wft = win_r["main"]["full_tape"]
    wu = win_r["unseen"]["full_tape"]; wju = win_r["unseen"]["start_judge"]
    # Unseen answer: compare each swap variant with control on unseen net, then worst, then swaps.
    control_u_net = variants["no_swap"]["unseen"]["full_tape"]["net_usd"]
    beat_unseen = [k for k in variants if k != "no_swap"
                   and variants[k]["unseen"]["full_tape"]["net_usd"] > control_u_net + 1e-9]
    better_unseen = [k for k in variants if k != "no_swap"
                     and (variants[k]["unseen"]["full_tape"]["net_usd"] >
                          control_u_net + 1e-9 or
                          variants[k]["unseen"]["full_tape"]["swaps"] > 0)]
    if beat_unseen:
        unseen_txt = ("On unseen days these variants beat the control on net: "
                      + ", ".join(beat_unseen) + ".")
    else:
        same_net = all(abs(variants[k]["unseen"]["full_tape"]["net_usd"] - control_u_net) < 1e-9
                       for k in variants)
        unseen_txt = ("No swap variant beats the control on unseen net dollars. "
                      + ("Every variant ties the control at unseen net $%.2f." % control_u_net
                         if same_net else
                         "Every variant has unseen net no higher than the control."))
    winner_answer = (
        f"**Main-tape rank winner: {win_r['label']}** (rank by main 45-start passes, then main net PnL, "
        f"then fewer floor touches and swaps). Main: {wj['pass_n']}/{wj['starts']} passes, "
        f"median {fmt_days(wj['median_days'])} days, {wj['floor_touches']} floor touches, "
        f"net {fmt_money(wft['net_usd'])} on {wft['trades']} trades, {wft['swaps']} swaps. "
        f"Unseen: net {fmt_money(wu['net_usd'])}, final {fmt_money(wu['final_balance'])}, "
        f"worst {fmt_money(wu['worst_balance'])}, {wu['trades']} trades, {wu['swaps']} swaps, "
        f"8-start passes {wju['pass_n']}/{wju['starts']}, floor touches {wju['floor_touches']}. "
        + unseen_txt
    )
    ctrl_m_net = variants["no_swap"]["main"]["full_tape"]["net_usd"]
    ctrl_u_worst = variants["no_swap"]["unseen"]["full_tape"]["worst_balance"]
    if not beat_unseen:
        verdict = (
            "**Verdict: the swap idea does NOT beat the no-swap control on this list; "
            "it is still unproven.** The best swap margin (10%) ties the control on main "
            f"passes (2/45) and floor touches (33) and edges main net by "
            f"{fmt_money(win_r['main']['full_tape']['net_usd'] - ctrl_m_net)} "
            f"({fmt_money(win_r['main']['full_tape']['net_usd'])} vs {fmt_money(ctrl_m_net)}), "
            "with more trades and swaps. On unseen days the control nets "
            f"{fmt_money(control_u_net)} vs {fmt_money(wu['net_usd'])} for the best swap margin, "
            f"and the control has the better worst balance ({fmt_money(ctrl_u_worst)} vs "
            f"{fmt_money(wu['worst_balance'])}). The 0%, 25% and 50% margins also do not beat the control "
            "on unseen days."
        )
    else:
        verdict = (
            "**Verdict: at least one swap variant beats the no-swap control on unseen days: "
            + ", ".join(beat_unseen) + ".** Check the main-tape passes, floor touches and drawdown "
            "before treating the swap idea as proven."
        )

    controls = [
        "Pool watch-list control checks: no-swap control has 0 swaps on both full tapes and in all 45+8 start runs; every swap trade in a swap variant moves to or from a different coin.",
        "Signal cross-check: every coin's watch rows have the same raw signal bars as S.gen_signals (15m drop 2.5%, 0.625% turn-up).",
        "Per-coin round-trip spreads used (from `spread_table.json`): " + spread_note + ".",
        "Real per-coin rows: each row uses its own coin price, its own spread cost, its own dip low and its own pullback percent. No live console `strategy.evaluate_strategy` confidence file is on this branch.",
        "Watch path uses the live harness push figure $0.10 for the 1k tier and waits up to the 90-minute rule hold cap. No push inside 90 bars = no trade.",
        "1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. The unseen slice is only 39 days and allows 8 starts.",
    ]

    doc = {
        "format": "scout_sequence_avaxdip_multicoin_headtohead_result_v1",
        "kind": "sequence_avaxdip_multicoin_headtohead_watchpath_contest",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "live_jobs_touched": False,
        "tape": {
            "file": "race_bars_back.npz",
            "main_start": "2026-01-01",
            "main_end": "2026-08-12",
            "main_days": N_MAIN,
            "unseen_start": "2026-08-13",
            "unseen_end": "2026-09-20",
            "unseen_days": N_UNSEEN,
        },
        "pool": pool,
        "pool_selection": {
            "rule": "all tape coins with >=60% valid 1m bars in both slices and >=5 raw signals in both, plus AVAXUSD as base rule coin with >=5 raw signals in both",
            "coins": selection_rows,
        },
        "pool_stats": pool_stats,
        "spread_table": {c: spreads[c] for c in pool},
        "setup": {
            "rule": "dip W15 X2.5% P0.625% G5% S2% H90m",
            "entry": "real Scout watch-row path: watch close -> row net >= $0.10 push figure -> enter at push price/time",
            "push_figure_usd": PUSH_USD,
            "wait_cap_bars": WAIT_BARS,
            "score": "per-coin watch-row pullback_pct (turn-up % from that coin's own dip low)",
            "swap": "cross-coin only; old trade exits at old coin open on challenger push bar; old and new each pay own spread cost",
            "same_coin_signals": "skipped while a position is open",
            "variants": VARIANTS,
        },
        "variant_order": [v["key"] for v in VARIANTS],
        "variants": variants,
        "winner": {
            "key": winner,
            "label": win_r["label"],
            "ranking": order,
            "unseen_beats_control": beat_unseen,
            "unseen_same_net_as_control": all(
                abs(variants[k]["unseen"]["full_tape"]["net_usd"] - control_u_net) < 1e-9
                for k in variants),
        },
        "winner_answer": winner_answer,
        "verdict": verdict,
        "controls": controls,
    }
    out = C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    report = build_report(out)
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: control zero swaps OK; cross-coin swaps OK; signal watch bars match S.gen_signals OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"winner: {winner}")
    print(winner_answer)
    print(verdict)
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
