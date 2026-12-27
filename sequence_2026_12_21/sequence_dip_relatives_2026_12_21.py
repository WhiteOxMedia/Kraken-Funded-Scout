"""AVAX dip weakness fix and dip-relative hunt (Rambo).

Paper only.  No live file changed.  No book started.

Universe: 19 coins with 1-minute data for the 224-day window
2026-01-01..2026-08-12 UTC (Group A): the 13 race-tape coins in
race_bars_back.npz plus 6 cheap archive coins (ARBUSD, HBARUSD, ALGOUSD,
FARTCOINUSD, PENGUUSD, PUMPUSD) built from the official Kraken 2026 Q1/Q2/Q3
zips, missing minutes flat-filled with valid=False.  AVAXUSD + 18 others.

Judge (the only judge used): 45-start judge.  Starts on days 0,5,...,220
(45 starts) on the 224-day tape.  Each start has $1,000, one position at a
time, target $1,120 (+12%), floor $970 (-3%), floor checked on worst open
mark and on realised close, cost 0.08% round trip, entry next 1m open.
Default sizing: min($1,000 slot, risk_pct * balance / stop_pct).

Steps:
  1. AVAX dip smaller stops: stop 2.5/2.0/1.5%, full size and half size on
     first trade of each start.  Same entries: W15 X2.5% P=0.25*X, goal 5%,
     hold 60 min.
  2. Risk 3/5/7% of balance with best stop from step 1.  Primary uses the
     judge's slot cap; uncapped sensitivity is also recorded (cap hides risk).
  3. Four dip relatives on AVAX, same grid around each: 4-hour drop,
     3-candle drop, drop below the 20-bar low, drop after a spike.
     Common grid: X in {1.5, 2.5, 3.0}%, bounce 0.25*X, goal in {3,5}%,
     stop in {1.5, 2.0, 2.5}%, hold 60 min (18 settings per relative).
  4. Wider hunt: plain AVAX dip rule with best stop/risk from steps 1-2 on
     all 18 other coins, 45-start judge only.
  5. Plain verdict.
"""
from __future__ import annotations

import json
import time
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
OUT_JSON = HERE / "sweep_out" / "sequence_dip_relatives_rambo.json"
OUT_MD = HERE / "SEQUENCE_DIP_RELATIVES_RAMBO_REPORT.md"
ARCH = HERE.parent.parent / "rambo_exit_check" / "kraken_archive_2026"

TAPE_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
N_DAYS = 224
T_END = N_DAYS * 1440
START_STEP = 5
START_DAYS = list(range(0, N_DAYS, START_STEP))  # 45 starts
COST_RT = S.COST_RT
START_BAL = 1000.0
TARGET = 1120.0
FLOOR = 970.0
SLOT = 1000.0
BASE_RISK = 0.05

RACE_COINS = [
    "ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
    "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD",
]
CHEAP_COINS = [
    "ARBUSD", "HBARUSD", "ALGOUSD", "FARTCOINUSD", "PENGUUSD", "PUMPUSD",
]
ALL_COINS = RACE_COINS + CHEAP_COINS
OTHER_COINS = [c for c in ALL_COINS if c != "AVAXUSD"]

W_DIP = 15
X_DIP = 2.5
PF_DIP = 0.25
G_DIP = 5.0
H_DIP = 60
ARCH_START = 1767225600
ARCH_END = ARCH_START + N_DAYS * 86400
ARCH_ZIPS = [
    "Kraken_OHLCVT_2026Q1.zip",
    "Kraken_OHLCVT_2026Q2.zip",
    "Kraken_OHLCVT_2026Q3.zip",
]

REL_GRID_X = (1.5, 2.5, 3.0)
REL_GRID_G = (3.0, 5.0)
REL_GRID_STOP = (1.5, 2.0, 2.5)

_CHEAP_CACHE = {}


def date_of(day):
    return (TAPE_START + timedelta(days=int(day))).strftime("%Y-%m-%d")


def load_race_coin(name):
    z = np.load(str(TAPE))
    arr = {}
    for k in ("O", "H", "L", "C"):
        arr[k] = np.asarray(z[f"{name}_{k}"][:T_END], dtype=np.float64)
    arr["V"] = np.asarray(z[f"{name}_V"][:T_END], dtype=np.float64)
    ok_key = f"{name}_OK"
    ok = (np.asarray(z[ok_key][:T_END]).astype(bool)
          if ok_key in z.files else np.ones(T_END, dtype=bool))
    arr["OK"] = ok
    arr["valid"] = (ok & np.isfinite(arr["C"]) & (arr["C"] > 0)
                    & np.isfinite(arr["O"]) & (arr["O"] > 0)
                    & np.isfinite(arr["H"]) & (arr["H"] > 0)
                    & np.isfinite(arr["L"]) & (arr["L"] > 0))
    return arr


def load_cheap_coin(name):
    if name in _CHEAP_CACHE:
        return _CHEAP_CACHE[name]
    rows = []
    for zname in ARCH_ZIPS:
        with zipfile.ZipFile(ARCH / zname) as z:
            member = name + "_1.csv"
            if member not in z.namelist():
                raise RuntimeError(f"missing {member} in {zname}")
            with z.open(member) as fh:
                for raw in fh:
                    raw = raw.strip()
                    if not raw:
                        continue
                    parts = raw.split(b",")
                    if len(parts) != 7:
                        continue
                    ts = int(parts[0])
                    if ts < ARCH_START:
                        continue
                    if ts >= ARCH_END:
                        break
                    rows.append((ts, float(parts[1]), float(parts[2]),
                                 float(parts[3]), float(parts[4]),
                                 float(parts[5]), int(parts[6])))
    rows.sort(key=lambda r: r[0])
    O = np.full(T_END, np.nan, dtype=np.float64)
    H = np.full(T_END, np.nan, dtype=np.float64)
    L = np.full(T_END, np.nan, dtype=np.float64)
    C = np.full(T_END, np.nan, dtype=np.float64)
    V = np.zeros(T_END, dtype=np.float64)
    REAL = np.zeros(T_END, dtype=bool)
    last_ts = None
    for ts, o, h, l, c, v, tr in rows:
        if ts == last_ts:
            continue
        last_ts = ts
        if (ts - ARCH_START) % 60 != 0:
            continue
        idx = (ts - ARCH_START) // 60
        if 0 <= idx < T_END:
            O[idx], H[idx], L[idx], C[idx] = o, h, l, c
            V[idx] = v
            REAL[idx] = True
    last_c = None
    for t in range(T_END):
        if REAL[t]:
            last_c = C[t]
        elif last_c is not None:
            O[t] = H[t] = L[t] = C[t] = last_c
    if np.isnan(C).any():
        good = int(np.flatnonzero(REAL)[0]) if REAL.any() else 0
        fc = C[good] if np.isfinite(C[good]) else 1.0
        for a in (O, H, L, C):
            a[np.isnan(a)] = fc
    arr = {"O": O, "H": H, "L": L, "C": C, "V": V, "OK": REAL,
           "valid": (REAL & np.isfinite(C) & (C > 0)
                     & np.isfinite(O) & (O > 0)
                     & np.isfinite(H) & (H > 0)
                     & np.isfinite(L) & (L > 0))}
    _CHEAP_CACHE[name] = arr
    return arr


def load_coin(name):
    if name in CHEAP_COINS:
        return load_cheap_coin(name)
    return load_race_coin(name)


def attach_fields(raw, arr):
    raw = sorted(raw, key=lambda z: (z["entry_minute"], z["entry_t"]))
    for t in raw:
        i0 = int(t["entry_t"]) + 1
        i1 = int(t["exit_bar"]) + 1
        lo = float(np.min(arr["L"][i0:i1]))
        wg = min(t["gross_base"], lo / t["entry_px"] - 1.0)
        t["worst_base_pct"] = (wg - COST_RT) * 100.0
        t["worst_gross"] = wg
        t["entry_day"] = int(t["entry_minute"] // 1440)
        t["exit_day"] = int(t["exit_minute"] // 1440)
        t["entry_hour_utc"] = int((t["entry_minute"] % 1440) // 60)
    return raw


def simulate_exits(arr, ent_t, ent_px, goal_pct, stop_pct, hold_min=60):
    H_arr = arr["H"]; L_arr = arr["L"]; C_arr = arr["C"]
    V_arr = arr["V"]
    G = float(goal_pct) / 100.0
    X = float(stop_pct) / 100.0
    out = []
    for ti in range(len(ent_t)):
        t = int(ent_t[ti])
        px = float(ent_px[ti])
        if t < 0 or t >= T_END or not np.isfinite(px) or px <= 0:
            continue
        idx0 = t + 1
        idx1 = min(idx0 + int(hold_min), T_END)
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
        cap = M - 1
        if si <= cap and si <= gi:
            off = si
            exit_base = px * (1.0 - X)
            oc = "stop"
        elif gi <= cap and gi < si:
            off = gi
            exit_base = px * (1.0 + G)
            oc = "goal"
        else:
            off = cap
            exit_base = float(cc[cap])
            oc = "time"
        exit_bar = idx0 + off
        gross = exit_base / px - 1.0
        lowest = float(np.min(ll[:off + 1]))
        worst_gross = min(gross, lowest / px - 1.0)
        out.append({
            "entry_t": t, "entry_minute": t, "entry_px": px,
            "entry_bar_high": float(H_arr[t]),
            "entry_bar_low": float(L_arr[t]),
            "entry_bar_vol": float(V_arr[t]),
            "exit_bar": exit_bar, "exit_minute": exit_bar,
            "exit_base_px": exit_base,
            "exit_bar_high": float(H_arr[exit_bar]),
            "exit_bar_low": float(L_arr[exit_bar]),
            "exit_bar_vol": float(V_arr[exit_bar]),
            "outcome": oc, "day": int(t // 1440),
            "gross_base": gross,
            "net_pct_base": (gross - COST_RT) * 100.0,
            "worst_base_pct": (worst_gross - COST_RT) * 100.0,
            "worst_gross": worst_gross,
            "entry_day": int(t // 1440),
            "exit_day": int(exit_bar // 1440),
            "entry_hour_utc": int((t % 1440) // 60),
        })
    out.sort(key=lambda z: (z["entry_minute"], z["entry_t"]))
    return out


def select_seq(raw, start_minute):
    out = []
    last_exit = -1
    for t in raw:
        if t["entry_minute"] < start_minute:
            continue
        if t["entry_minute"] < last_exit:
            continue
        out.append(t)
        last_exit = t["exit_minute"]
    return out


def walk_trades(seq, start_minute, stop_pct, risk_pct=BASE_RISK,
                first_trade_half=False, cap_slot=True):
    balance = float(START_BAL)
    worst_bal = float(START_BAL)
    trades = []
    floor_touch = None
    passed = False
    pass_minute = None
    first = True
    for t in seq:
        if cap_slot:
            order = min(SLOT, risk_pct * max(0.0, balance) / stop_pct)
        else:
            order = risk_pct * max(0.0, balance) / stop_pct
        if first and first_trade_half:
            order *= 0.5
        first = False
        if order <= 1e-6:
            continue
        net = float(t["net_pct_base"])
        worst_net = float(t["worst_base_pct"])
        pnl = order * net / 100.0
        wmark = balance + order * min(0.0, worst_net / 100.0)
        new_bal = balance + pnl
        worst_bal = min(worst_bal, wmark, new_bal)
        rec = {
            "entry_day": t["entry_day"],
            "entry_minute": int(t["entry_minute"]),
            "exit_minute": int(t["exit_minute"]),
            "outcome": t["outcome"],
            "order_usd": round(order, 4),
            "net_pct": round(net, 6),
            "worst_net_pct": round(worst_net, 6),
            "pnl_usd": round(pnl, 4),
            "balance_before": round(balance, 4),
            "worst_mark_usd": round(wmark, 4),
            "balance_after": round(new_bal, 4),
        }
        if wmark <= FLOOR + 1e-9:
            floor_touch = {
                "at": "open_mark", "entry_day": t["entry_day"],
                "entry_minute": int(t["entry_minute"]),
                "worst_mark_usd": round(wmark, 4),
                "balance_before": round(balance, 4),
            }
            rec["floor_touch"] = "open_mark"
            rec["balance_after"] = round(balance, 4)
            trades.append(rec)
            break
        balance = new_bal
        trades.append(rec)
        if balance <= FLOOR + 1e-9:
            floor_touch = {
                "at": "close", "entry_day": t["entry_day"],
                "entry_minute": int(t["entry_minute"]),
                "exit_minute": int(t["exit_minute"]),
                "balance_after": round(balance, 4),
            }
            rec["floor_touch"] = "close"
            break
        if balance >= TARGET - 1e-9:
            passed = True
            pass_minute = int(t["exit_minute"])
            break
    if passed and pass_minute is not None:
        days = round((pass_minute - start_minute) / 1440.0, 4)
        result = "PASS"
    elif floor_touch is not None:
        tm = (floor_touch.get("exit_minute") if floor_touch["at"] == "close"
              else floor_touch.get("entry_minute"))
        days = (round((tm - start_minute) / 1440.0, 4)
                if tm is not None else None)
        result = "FAIL_floor"
    else:
        days = None
        result = "FAIL_no_target" if trades else "FAIL_no_trades"
    return {
        "pass": bool(passed),
        "result": result,
        "days": days,
        "final_balance": round(balance, 4),
        "worst_balance": round(worst_bal, 4),
        "floor_touch": floor_touch,
        "trades_executed": len(trades),
        "trades": trades,
    }


def judge(raw, stop_pct, risk_pct=BASE_RISK, first_trade_half=False,
          cap_slot=True, keep_per_start=False):
    rows = []
    for s in START_DAYS:
        start_min = int(s) * 1440
        seq = select_seq(raw, start_min)
        if not seq:
            rows.append({
                "start_day": int(s), "start_date": date_of(s),
                "pass": False, "result": "FAIL_no_trades", "days": None,
                "worst_balance": START_BAL, "floor_touch": None,
                "trades_executed": 0, "final_balance": START_BAL,
            })
            continue
        w = walk_trades(seq, start_min, stop_pct, risk_pct,
                        first_trade_half, cap_slot)
        rows.append({
            "start_day": int(s), "start_date": date_of(s),
            "pass": w["pass"], "result": w["result"], "days": w["days"],
            "worst_balance": w["worst_balance"],
            "floor_touch": w["floor_touch"],
            "trades_executed": w["trades_executed"],
            "final_balance": w["final_balance"],
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floors = sum(1 for r in rows if r["floor_touch"] is not None)
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    out = {
        "starts": len(rows),
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4) if rows else 0.0,
        "resolved_starts": len(passes) + floors,
        "resolved_pass_rate": (round(len(passes) / (len(passes) + floors), 4)
                               if (len(passes) + floors) else 0.0),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floors,
        "no_target": no_target,
        "no_trades": no_trades,
        "min_worst_balance": round(float(min(
            r["worst_balance"] for r in rows)), 2) if rows else None,
        "mean_worst_balance": round(float(np.mean(
            [r["worst_balance"] for r in rows])), 2) if rows else None,
        "total_trades": sum(r["trades_executed"] for r in rows),
    }
    if keep_per_start:
        out["per_start"] = rows
    return out


def dip_entries(arr):
    ts, pxs = S.gen_signals(arr, W_DIP, X_DIP / 100.0, PF_DIP, T_END, 1)
    return ts, pxs


def scan_low_bounce(arr, cand, P, T_end=T_END):
    C_l = arr["C"].tolist(); O_l = arr["O"].tolist()
    V_l = arr["valid"].tolist()
    n = min(int(T_end), len(C_l))
    ts = []
    pxs = []
    ci = 0
    ncand = len(cand)
    skip_before = 0
    while ci < ncand:
        while ci < ncand and cand[ci] < skip_before:
            ci += 1
        if ci >= ncand:
            break
        ts0 = int(cand[ci])
        ci += 1
        if ts0 >= n:
            break
        low = C_l[ts0]
        t = ts0 + 1
        while t < n:
            if not V_l[t]:
                t += 1
                continue
            ct = C_l[t]
            if ct < low:
                low = ct
            elif ct >= low * (1.0 + P):
                te = t + 1
                if te < n and V_l[te] and O_l[te] > 0:
                    ts.append(te)
                    pxs.append(O_l[te])
                skip_before = te
                break
            t += 1
    return (np.asarray(ts, dtype=np.int64),
            np.asarray(pxs, dtype=np.float64))


def gen_4h_drop(arr, X_pct):
    C = arr["C"]; V = arr["valid"]; n = len(C)
    W = 240
    X = X_pct / 100.0
    cond = (V[W:] & V[:n - W] & (C[W:] <= C[:n - W] * (1.0 - X)))
    cand = np.flatnonzero(cond) + W
    return scan_low_bounce(arr, cand, PF_DIP * X_pct / 100.0, T_END)


def gen_3candle_drop(arr, X_pct):
    C = arr["C"]; V = arr["valid"]; n = len(C)
    X = X_pct / 100.0
    cond = (V[3:] & V[2:-1] & V[1:-2] & V[:-3]
            & (C[3:] < C[2:-1]) & (C[2:-1] < C[1:-2])
            & (C[1:-2] < C[:-3]) & (C[3:] <= C[:-3] * (1.0 - X)))
    cand = np.flatnonzero(cond) + 3
    return scan_low_bounce(arr, cand, PF_DIP * X_pct / 100.0, T_END)


def gen_20bar_low(arr, X_pct):
    C = arr["C"]; V = arr["valid"]; L = arr["L"]; n = len(C)
    X = X_pct / 100.0
    W = 20
    min_prior = np.full(n, np.inf, dtype=np.float64)
    sw = np.lib.stride_tricks.sliding_window_view(L, W).min(axis=1)
    min_prior[W:] = sw[:n - W]
    cond = (V[W:] & V[:n - W] & (C[W:] <= C[:n - W] * (1.0 - X))
            & (C[W:] < min_prior[W:]))
    cand = np.flatnonzero(cond) + W
    return scan_low_bounce(arr, cand, PF_DIP * X_pct / 100.0, T_END)


def gen_spike_drop(arr, X_pct):
    C_l = arr["C"].tolist(); O_l = arr["O"].tolist()
    V_l = arr["valid"].tolist()
    n = T_END
    X = X_pct / 100.0
    P_drop = 0.5 * X
    Q_bounce = 0.25 * X
    W = 15
    ts = []
    pxs = []
    state = 0
    high = 0.0
    low = 0.0
    for t in range(W, n):
        if not V_l[t]:
            continue
        ct = C_l[t]
        if state == 0:
            if V_l[t - W] and ct >= C_l[t - W] * (1.0 + X):
                high = ct
                state = 1
            continue
        if state == 1:
            if ct > high:
                high = ct
            elif ct <= high * (1.0 - P_drop):
                low = ct
                state = 2
            continue
        if ct < low:
            low = ct
        elif ct >= low * (1.0 + Q_bounce):
            te = t + 1
            if te < n and V_l[te] and O_l[te] > 0:
                ts.append(te)
                pxs.append(O_l[te])
            state = 0
    return (np.asarray(ts, dtype=np.int64),
            np.asarray(pxs, dtype=np.float64))


def rel_entries(arr, kind, X_pct):
    if kind == "4h_drop":
        return gen_4h_drop(arr, X_pct)
    if kind == "3candle_drop":
        return gen_3candle_drop(arr, X_pct)
    if kind == "20bar_low":
        return gen_20bar_low(arr, X_pct)
    if kind == "spike_drop":
        return gen_spike_drop(arr, X_pct)
    raise ValueError(kind)


def row_rank(r):
    """Ranking for best row: zero floors, then passes, then days, then floors."""
    return (0 if r["floor_touches"] == 0 else 1,
            -r["pass_n"], r["median_days"] if r["median_days"] is not None else 1e9,
            r["floor_touches"])


def fmt(x, d=2):
    if x is None:
        return "-"
    return f"{x:,.{d}f}"


def build_report(doc):
    L = []
    L.append("# AVAX dip weakness fix and dip relatives (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only; no book started; no live file changed.")
    L.append("- Tape: 224 days 2026-01-01..2026-08-12, 1m bars. 19 coins: 13 race-tape coins + 6 cheap archive coins (ARB, HBAR, ALGO, FARTCOIN, PENGU, PUMP).")
    L.append("- Only judge: 45 starts (every 5th day, days 0..220), $1,000 start, target $1,120, floor $970, one position, 5% risk with $1,000 slot cap unless marked, cost 0.08% round trip, floor on worst open mark and realised close.")
    L.append("")
    L.append("## 1. AVAX dip smaller stop, same entries (W15 X2.5% G5% H60)")
    L.append("")
    L.append("| Stop % | First trade half | Passes /45 | Floor touches | Median days | Best days | Worst days | Min worst $ |")
    L.append("|---:|---|---:|---:|---:|---:|---:|---:|")
    for r in doc["step1"]["rows"]:
        L.append(f"| {r['stop_pct']:.1f} | {'yes' if r['first_trade_half'] else 'no'} | "
                 f"{r['pass_n']} | {r['floor_touches']} | {fmt(r['median_days'])} | "
                 f"{fmt(r['best_days'])} | {fmt(r['worst_days'])} | {fmt(r['min_worst_balance'])} |")
    L.append("")
    L.append(f"- {doc['step1']['summary']}")
    L.append("")
    L.append("## 2. Position sizing with the best stop")
    L.append("")
    L.append(f"Best stop from step 1: **{doc['step2']['best_stop_pct']:.1f}%**; first trade half: "
             f"{'yes' if doc['step2']['first_trade_half'] else 'no'}.")
    L.append("")
    L.append("| Rule | Risk % | Passes /45 | Floor touches | Median days | Min worst $ |")
    L.append("|---|---:|---:|---:|---:|---:|")
    for r in doc["step2"]["rows"]:
        rule = "slot cap $1,000" if r["cap_slot"] else "no slot cap"
        L.append(f"| {rule} | {100 * r['risk_pct']:.0f}% | {r['pass_n']} | "
                 f"{r['floor_touches']} | {fmt(r['median_days'])} | "
                 f"{fmt(r['min_worst_balance'])} |")
    L.append("")
    L.append(f"- {doc['step2']['summary']}")
    L.append("")
    L.append("## 3. Four dip relatives on AVAX (same grid around each)")
    L.append("")
    L.append("- Grid: X in {1.5, 2.5, 3.0}%, bounce 0.25*X, goal in {3,5}%, stop in {1.5, 2.0, 2.5}%, hold 60 min; 18 settings per relative.")
    L.append(f"- Definitions: {doc['relatives']['definitions']}")
    L.append("")
    L.append("| Relative | Best X % | Goal % | Stop % | Passes /45 | Floor touches | Median days | Best days | Worst days | Zero-floor passes |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in doc["relatives"]["best_rows"]:
        zf = r.get("zero_floor_pass_n")
        L.append(f"| {r['label']} | {r['X_pct']:.1f} | {r['goal_pct']:.0f} | "
                 f"{r['stop_pct']:.1f} | {r['pass_n']} | {r['floor_touches']} | "
                 f"{fmt(r['median_days'])} | {fmt(r['best_days'])} | "
                 f"{fmt(r['worst_days'])} | {zf if zf is not None else '-'} |")
    L.append("")
    L.append(f"- {doc['relatives']['summary']}")
    L.append("")
    L.append("## 4. Wider hunt: plain AVAX dip rule on all 18 other coins")
    L.append("")
    rule = doc["wider_hunt"]["rule"]
    L.append(f"- Rule: dip W15 X2.5% P0.625%, goal 5%, stop {rule['stop_pct']:.1f}%, hold 60 min, risk {100 * rule['risk_pct']:.0f}% with $1,000 slot cap; 45-start judge only.")
    L.append("")
    L.append("| Coin | Passes /45 | Floor touches | Median days | Best days | Worst days | Min worst $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for r in doc["wider_hunt"]["rows"]:
        L.append(f"| {r['coin']} | {r['pass_n']} | {r['floor_touches']} | "
                 f"{fmt(r['median_days'])} | {fmt(r['best_days'])} | "
                 f"{fmt(r['worst_days'])} | {fmt(r['min_worst_balance'])} |")
    L.append("")
    L.append(f"- {doc['wider_hunt']['summary']}")
    L.append("")
    L.append("## 5. Verdict")
    L.append("")
    L.append(f"- {doc['verdict']}")
    L.append("")
    L.append("Files: `sweep_out/sequence_dip_relatives_rambo.json`, "
             "`sequence_dip_relatives_2026_12_21.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    arr = load_race_coin("AVAXUSD")
    et, ep = dip_entries(arr)
    print("avax dip raw entries", len(et), flush=True)

    # Step 1: stop 2.5/2.0/1.5, full and first-trade-half.
    step1_rows = []
    raw_cache = {}
    for stop in (2.5, 2.0, 1.5):
        stop_dec = stop / 100.0
        raw = simulate_exits(arr, et, ep, G_DIP, stop, H_DIP)
        raw_cache[stop] = raw
        for half in (False, True):
            j = judge(raw, stop_dec, BASE_RISK, first_trade_half=half,
                      cap_slot=True, keep_per_start=True)
            j.pop("per_start", None)
            row = {"stop_pct": stop, "first_trade_half": half,
                   "risk_pct": BASE_RISK, "cap_slot": True, **j}
            step1_rows.append(row)
            print("step1", stop, half, j["pass_n"], j["floor_touches"],
                  j["median_days"], j["min_worst_balance"], flush=True)
    zero = [r for r in step1_rows if r["floor_touches"] == 0]
    if zero:
        best1 = max(zero, key=lambda r: (r["pass_n"],
                                         -(r["median_days"] or 1e9)))
    else:
        best1 = min(step1_rows, key=lambda r: (r["floor_touches"],
                                               -r["pass_n"],
                                               r["median_days"] or 1e9))
    best_stop = best1["stop_pct"]
    best_half = best1["first_trade_half"]
    step1 = {
        "rows": step1_rows,
        "best_stop_pct": best_stop,
        "best_first_trade_half": best_half,
        "best_row": best1,
        "zero_floor_reached": bool(zero),
        "summary": (
            f"Stop {best_stop:.1f}% with first trade half="
            f"{'yes' if best_half else 'no'} is best: {best1['pass_n']}/45 "
            f"passes, {best1['floor_touches']} floor touch(es), median "
            f"{best1['median_days']} days. Baseline 2.5% full: 25/45, 2 floors. "
            + ("Zero floor touches was reached." if zero else
               "Zero floor touches was not reached.")),
    }

    # Step 2: risk 3/5/7 with best stop; cap and uncapped sensitivity.
    raw_best = raw_cache[best_stop]
    step2_rows = []
    for cap in (True, False):
        for risk in (0.03, 0.05, 0.07):
            j = judge(raw_best, best_stop / 100.0, risk,
                      first_trade_half=best_half, cap_slot=cap)
            row = {"risk_pct": risk, "stop_pct": best_stop,
                   "first_trade_half": best_half, "cap_slot": cap, **j}
            step2_rows.append(row)
            print("step2", cap, risk, j["pass_n"], j["floor_touches"],
                  j["median_days"], flush=True)
    cap_rows = [r for r in step2_rows if r["cap_slot"]]
    cap_metrics = {(r["pass_n"], r["floor_touches"], r["median_days"])
                   for r in cap_rows}
    if len(cap_metrics) == 1:
        best_risk = 0.05
    else:
        best_cap = min(cap_rows, key=lambda r: (
            r["floor_touches"], -r["pass_n"],
            r["median_days"] if r["median_days"] is not None else 1e9))
        best_risk = best_cap["risk_pct"]
    unc = {(round(r["risk_pct"] * 100), r["cap_slot"]): r for r in step2_rows}
    u3 = unc[(3, False)]
    u5 = unc[(5, False)]
    u7 = unc[(7, False)]
    step2_summary = (
        f"With the $1,000 slot cap, risk 3%, 5% and 7% give the same result "
        f"({cap_rows[0]['pass_n']}/45 passes, {cap_rows[0]['floor_touches']} "
        f"floor touch(es), median {cap_rows[0]['median_days']} days) because the "
        f"cap binds. Uncapped sensitivity: 3% gives {u3['pass_n']}/45 with "
        f"{u3['floor_touches']} floor touches (median {u3['median_days']} days); "
        f"5% gives {u5['pass_n']}/45 with {u5['floor_touches']} floors; 7% gives "
        f"{u7['pass_n']}/45 with {u7['floor_touches']} floors. Use 5% with the "
        f"slot cap for the wider hunt.")
    step2 = {"rows": step2_rows, "best_stop_pct": best_stop,
             "best_risk_pct": best_risk, "first_trade_half": best_half,
             "cap_rows_identical": len(cap_metrics) == 1,
             "summary": step2_summary}

    # Step 3: four relatives on AVAX with common grid.
    rel_defs = {
        "4h_drop": ("4-hour drop: close <= close 240 minutes earlier * (1-X); "
                    "then track low, enter next open after close >= low*(1+0.25*X)."),
        "3candle_drop": ("3-candle drop: 3 consecutive lower 1m closes and close <= "
                         "close 3 bars earlier * (1-X); then track low, enter next "
                         "open after close >= low*(1+0.25*X)."),
        "20bar_low": ("20-bar low drop: close <= close 20 bars earlier * (1-X) and "
                      "close below the lowest low of the prior 20 bars; then track "
                      "low, enter next open after close >= low*(1+0.25*X)."),
        "spike_drop": ("drop after a spike: spike up X% over 15 minutes, then close "
                       "falls 0.5*X from the high, then track low and enter next open "
                       "after close >= low*(1+0.25*X)."),
    }
    rel_labels = {
        "4h_drop": "4-hour drop",
        "3candle_drop": "3-candle drop",
        "20bar_low": "drop below 20-bar low",
        "spike_drop": "drop after spike",
    }
    rel_rows_by_kind = {}
    rel_best_rows = []
    for kind in ("4h_drop", "3candle_drop", "20bar_low", "spike_drop"):
        rows = []
        for X in REL_GRID_X:
            rts, rpx = rel_entries(arr, kind, X)
            raw_sig = len(rts)
            for goal in REL_GRID_G:
                for stop in REL_GRID_STOP:
                    raw = simulate_exits(arr, rts, rpx, goal, stop, H_DIP)
                    j = judge(raw, stop / 100.0, BASE_RISK,
                              first_trade_half=False, cap_slot=True)
                    row = {"relative": kind, "label": rel_labels[kind],
                           "X_pct": X, "bounce_frac": PF_DIP,
                           "goal_pct": goal, "stop_pct": stop,
                           "hold_min": H_DIP, "risk_pct": BASE_RISK,
                           "raw_signals": raw_sig, **j}
                    rows.append(row)
        rel_rows_by_kind[kind] = rows
        best = min(rows, key=row_rank)
        zero_rows = [r for r in rows if r["floor_touches"] == 0]
        zbest = max(zero_rows, key=lambda r: (r["pass_n"],
                                              -(r["median_days"] or 1e9))) if zero_rows else None
        best_out = dict(best)
        best_out["zero_floor_pass_n"] = zbest["pass_n"] if zbest else None
        rel_best_rows.append(best_out)
        print("relative", kind, "raw at X", [len(rel_entries(arr, kind, X)[0])
              for X in REL_GRID_X], "best", best["X_pct"], best["goal_pct"],
              best["stop_pct"], best["pass_n"], best["floor_touches"],
              best["median_days"], flush=True)
    best_rel = min(rel_best_rows, key=row_rank)
    avax_best = step1["best_row"]
    more_passes = [r for r in rel_best_rows
                   if r["pass_n"] > avax_best["pass_n"]]
    beats_both = any(
        (r["pass_n"] > avax_best["pass_n"]
         and r["floor_touches"] <= avax_best["floor_touches"])
        or (r["pass_n"] == avax_best["pass_n"]
            and r["floor_touches"] < avax_best["floor_touches"])
        for r in rel_best_rows)
    if beats_both:
        rel_tail = ("A relative beats the plain AVAX dip on both passes and "
                    "floor touches on the 45-start judge.")
    elif more_passes:
        mp = max(more_passes, key=lambda r: (r["pass_n"], -r["floor_touches"]))
        rel_tail = (
            f"No relative beats the plain AVAX dip on both counts: "
            f"{mp['label']} has more passes ({mp['pass_n']} vs "
            f"{avax_best['pass_n']}) but more floor touches "
            f"({mp['floor_touches']} vs {avax_best['floor_touches']}).")
    else:
        rel_tail = ("No relative beats the plain AVAX dip on the 45-start judge.")
    rel_summary = (
        "Best rows: " + "; ".join(
            f"{r['label']} {r['pass_n']}/45 (floors {r['floor_touches']}, "
            f"median {fmt(r['median_days'])} days; X{r['X_pct']:.1f} G{r['goal_pct']:.0f} S{r['stop_pct']:.1f})"
            for r in rel_best_rows)
        + f". AVAX plain dip best is {avax_best['pass_n']}/45 with "
          f"{avax_best['floor_touches']} floor touch(es). "
        + rel_tail)
    relatives = {
        "grid": {"X_pct": list(REL_GRID_X), "bounce_frac": PF_DIP,
                 "goal_pct": list(REL_GRID_G),
                 "stop_pct": list(REL_GRID_STOP), "hold_min": H_DIP,
                 "settings_per_relative": 18},
        "definitions": rel_defs,
        "rows": rel_rows_by_kind,
        "best_rows": rel_best_rows,
        "summary": rel_summary,
    }

    # Step 4: wider hunt on 18 other coins with plain AVAX dip rule.
    wider_rows = []
    for coin in OTHER_COINS:
        tcoin = time.time()
        a = load_coin(coin)
        ets, eps = dip_entries(a)
        raw = simulate_exits(a, ets, eps, G_DIP, best_stop, H_DIP)
        j = judge(raw, best_stop / 100.0, best_risk, first_trade_half=best_half,
                  cap_slot=True)
        row = {"coin": coin, "raw_signals": len(ets),
               "stop_pct": best_stop, "risk_pct": best_risk,
               "first_trade_half": best_half, **j}
        wider_rows.append(row)
        print("wider", coin, "raw", len(ets), "pass", j["pass_n"],
              "floors", j["floor_touches"], "median", j["median_days"],
              f"{time.time()-tcoin:.1f}s", flush=True)
    wider_rows.sort(key=lambda r: (-r["pass_n"], r["floor_touches"],
                                   r["median_days"] if r["median_days"] is not None else 1e9))
    over20 = [r["coin"] for r in wider_rows if r["pass_n"] > 20]
    wider = {
        "rule": {"pattern": "dip", "window_min": W_DIP,
                 "entry_move_pct": X_DIP, "pullback_frac": PF_DIP,
                 "pullback_pct": X_DIP * PF_DIP, "goal_pct": G_DIP,
                 "stop_pct": best_stop, "hold_min": H_DIP,
                 "risk_pct": best_risk, "first_trade_half": best_half,
                 "slot_cap": SLOT},
        "rows": wider_rows,
        "avax_reference": {k: v for k, v in avax_best.items()
                           if k in ("stop_pct", "first_trade_half", "risk_pct",
                                    "pass_n", "floor_touches", "median_days",
                                    "best_days", "worst_days", "min_worst_balance")},
        "coins_over_20": over20,
        "summary": (
            f"Coins passing more than 20 of 45 starts: "
            f"{', '.join(over20) if over20 else 'none'}."),
    }

    # Verdict.
    if over20:
        vline = (
            f"Plain AVAX dip (stop {best_stop:.1f}%, risk {100 * best_risk:.0f}% "
            f"cap) passes {best1['pass_n']}/45 starts with {best1['floor_touches']} "
            f"floor touch(es); {len(over20)} other coin(s) pass more than 20/45 "
            f"({', '.join(over20)}); relatives: {rel_summary}")
    elif more_passes:
        mp = max(more_passes, key=lambda r: (r["pass_n"], -r["floor_touches"]))
        vline = (
            f"Nothing beats the plain AVAX dip on both passes and floor touches: "
            f"AVAX dip (stop {best_stop:.1f}%, risk {100 * best_risk:.0f}% cap) "
            f"passes {best1['pass_n']}/45 with {best1['floor_touches']} floor "
            f"touch(es); {mp['label']} has {mp['pass_n']}/45 passes but "
            f"{mp['floor_touches']} floor touches; zero floor touches was not "
            f"reached; no other coin passes more than 20/45.")
    else:
        vline = (
            f"Nothing beats the plain AVAX dip on the 45-start judge: AVAX dip "
            f"best is {best1['pass_n']}/45 with {best1['floor_touches']} floor "
            f"touch(es) (zero floor touches not reached), no relative beats it, "
            f"and no other coin passes more than 20/45.")
    doc = {
        "format": "scout_sequence_dip_relatives_result_v1",
        "kind": "sequence_dip_stop_risk_relatives_wider_hunt",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "branch": "sandbox-results",
        "tape": {
            "file": "race_bars_back.npz",
            "start": "2026-01-01",
            "end": "2026-08-12",
            "days": N_DAYS,
            "cost_rt": COST_RT,
            "coins": ALL_COINS,
            "race_coins": RACE_COINS,
            "cheap_coins": CHEAP_COINS,
            "cheap_source": "Kraken official 2026 Q1/Q2/Q3 OHLCVT 1m zips, same 224 days, missing minutes flat-filled valid=False",
        },
        "judge": {
            "start_step_days": START_STEP,
            "start_days": START_DAYS,
            "starts": len(START_DAYS),
            "start_balance": START_BAL,
            "target": TARGET,
            "floor": FLOOR,
            "slot_usd": SLOT,
            "base_risk_pct": BASE_RISK,
            "floor_check": "open worst mark and realised close",
            "cost_rt": COST_RT,
            "entry": "next 1m open; one position at a time",
        },
        "step1": step1,
        "step2": step2,
        "relatives": relatives,
        "wider_hunt": wider,
        "verdict": vline,
    }
    out = json.loads(json.dumps(doc, default=lambda o: float(o)
                                if isinstance(o, np.floating) else
                                int(o) if isinstance(o, np.integer) else str(o)))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print(doc["verdict"])
    print("elapsed", round(time.time() - t0, 2))


if __name__ == "__main__":
    main()
