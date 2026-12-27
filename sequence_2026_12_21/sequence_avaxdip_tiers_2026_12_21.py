"""AVAXUSD dip tier, entry-bar, depth-fill and quarter checks.

Batch: rambo (Rambo).  Paper only.  No live file changed.  No book started.

Setup: AVAXUSD dip, W=15 min, X=2.5%, pullback/bounce P=0.25*X=0.625%,
goal 5%, stop 2.5%, hold cap 60 min.  Tune half = first 112 days, test half =
second 112 days, cost = 0.08% round trip charged once on exit, 20 day-block
shuffles with the same seed base as the first coin scan.

Tiers: 10k, 25k and 100k from race_grid.TIERS / racer_config.json:
  10k: 2 slots of $5,000, push_usd $0.50, depth_usd $25,000
  25k: 5 slots of $5,000, push_usd $1.25, depth_usd $25,000
  100k: 20 slots of $5,000, push_usd $5.00, depth_usd $25,000
Fee is the Funded path 0.08% round trip for every tier (sandbox/fees.py).
Order notional is one slot = $5,000 at each of the three tiers.
10k uses the plain fill: entry at the next 1-minute bar open, exit at the
goal/stop level (or hold-close).
25k and 100k use a real depth fill on the entry bar and the exit bar:
  qty = order_usd / entry_open
  entry: the part up to the bar's volume (AVAX base units) fills at the bar
         open; the excess fills at the bar high (adverse buy price)
  exit:  the part up to the bar's volume fills at the exit price; the excess
         fills at the bar low (adverse sell price)
Volume used: AVAXUSD_V from race_bars_back.npz (Kraken prints, base AVAX
units), dollar volume = AVAXUSD_V * price.  AVAXUSD_BV/SV/N also exist.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
META = HERE / "race_tape_back.json"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_tiers_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_TIERS_RAMBO_REPORT.md"

N_DAYS = 224
TUNE_DAYS = N_DAYS // 2
T_END = N_DAYS * 1440
TUNE_END = TUNE_DAYS * 1440
COST_RT = 0.0008
MIN_TRADES = 10
N_SHUFFLES = 20
SHUFFLE_BASE_SEED = 20261221

COIN = "AVAXUSD"
COIN_IDX = 1          # AVAXUSD is index 1 in race_tape_back.json coin list
PATTERN = "dip"
PAT_IDX = 1           # ("hump", "dip")
W_MIN = 15
W_BARS_5M = W_MIN // 5
X_PCT = 2.5
P_FRAC = 0.25
G_PCT = 5.0
H_MIN = 60
H_BARS_5M = H_MIN // 5

TIERS = {
    "10k": {"start": 10000.0, "slots": 2, "slot_usd": 5000.0,
            "push_usd": 0.50, "depth_usd": 25000.0},
    "25k": {"start": 25000.0, "slots": 5, "slot_usd": 5000.0,
            "push_usd": 1.25, "depth_usd": 25000.0},
    "100k": {"start": 100000.0, "slots": 20, "slot_usd": 5000.0,
             "push_usd": 5.00, "depth_usd": 25000.0},
}


def _now():
    return datetime.now(timezone.utc).isoformat()


def load_avax():
    z = np.load(str(TAPE))
    n = T_END
    arr = {}
    for k in ("O", "H", "L", "C"):
        arr[k] = np.asarray(z[f"{COIN}_{k}"][:n], dtype=np.float64)
    arr["V"] = np.asarray(z[f"{COIN}_V"][:n], dtype=np.float64)
    arr["BV"] = np.asarray(z[f"{COIN}_BV"][:n], dtype=np.float64)
    arr["SV"] = np.asarray(z[f"{COIN}_SV"][:n], dtype=np.float64)
    arr["N"] = np.asarray(z[f"{COIN}_N"][:n], dtype=np.float64)
    ok = np.asarray(z[f"{COIN}_OK"][:n]).astype(bool)
    arr["OK"] = ok
    arr["valid"] = (ok & np.isfinite(arr["C"]) & (arr["C"] > 0)
                    & np.isfinite(arr["O"]) & (arr["O"] > 0)
                    & np.isfinite(arr["H"]) & (arr["H"] > 0)
                    & np.isfinite(arr["L"]) & (arr["L"] > 0))
    meta = json.loads(META.read_text(encoding="utf-8"))
    return arr, meta


def gen_signals(arr, W, X, pf, T_end, bar_minutes=1):
    """Dip state machine: fast fall X over W bars, bounce pf*X from low."""
    C = arr["C"]
    O = arr["O"]
    V = arr["valid"]
    n = min(int(T_end), len(C))
    P = float(X) * float(pf)
    c_now = C[W:n]
    c_old = C[:n - W]
    v_now = V[W:n]
    v_old = V[:n - W]
    cond = v_now & v_old & (c_now <= c_old * (1.0 - float(X)))
    cand = np.flatnonzero(cond) + W
    if len(cand) == 0:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.float64)
    C_l = C.tolist()
    O_l = O.tolist()
    V_l = V.tolist()
    ts = []
    pxs = []
    ci = 0
    ncand = len(cand)
    t = W
    while True:
        while ci < ncand and cand[ci] < t:
            ci += 1
        if ci >= ncand:
            break
        ts0 = int(cand[ci])
        ci += 1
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
                t = t + 1
                break
            t += 1
    return (np.asarray(ts, dtype=np.int64),
            np.asarray(pxs, dtype=np.float64))


def simulate_detailed(arr, W, X_pct, pf, G_pct, H_bars, T_end,
                      bar_minutes=1, cost_rt=COST_RT):
    """Simulate trades; keep entry/exit bar details for depth fills."""
    C = arr["C"]
    H_arr = arr["H"]
    L_arr = arr["L"]
    O = arr["O"]
    V = arr["valid"]
    X = X_pct / 100.0
    G = G_pct / 100.0
    H_bars = int(H_bars)
    n = min(int(T_end), len(C))
    ent_t, ent_px = gen_signals(arr, W, X, pf, T_end, bar_minutes)
    trades = []
    for idx in range(len(ent_t)):
        t = int(ent_t[idx])
        px = float(ent_px[idx])
        idx0 = t + 1
        idx1 = min(idx0 + H_bars, n)
        M = idx1 - idx0
        if M <= 0 or px <= 0:
            continue
        hh = H_arr[idx0:idx1]
        ll = L_arr[idx0:idx1]
        cc = C[idx0:idx1]
        hit_s = ll <= px * (1.0 - X)
        si = int(np.argmax(hit_s)) if hit_s.any() else M
        hit_g = hh >= px * (1.0 + G)
        gi = int(np.argmax(hit_g)) if hit_g.any() else M
        cap = min(H_bars, M) - 1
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
        minute = t * bar_minutes
        day = minute // 1440
        gross = exit_base / px - 1.0
        trades.append({
            "entry_t": t,
            "entry_minute": minute,
            "entry_px": px,
            "entry_bar_high": float(H_arr[t]),
            "entry_bar_low": float(L_arr[t]),
            "entry_bar_vol": float(arr["V"][t]),
            "exit_bar": exit_bar,
            "exit_minute": exit_bar * bar_minutes,
            "exit_base_px": exit_base,
            "exit_bar_high": float(H_arr[exit_bar]),
            "exit_bar_low": float(L_arr[exit_bar]),
            "exit_bar_vol": float(arr["V"][exit_bar]),
            "outcome": oc,
            "day": int(day),
            "gross_base": gross,
            "net_pct_base": (gross - cost_rt) * 100.0,
        })
    return trades


def _fill_net(trade, order_usd, depth):
    """Net % for one trade with plain fill or depth fill."""
    if not depth:
        return trade["net_pct_base"]
    entry_base = trade["entry_px"]
    qty = order_usd / entry_base
    v_ent = trade["entry_bar_vol"]
    fit_ent = min(qty, v_ent)
    ex_ent = qty - fit_ent
    entry_fill = ((fit_ent * entry_base + ex_ent * trade["entry_bar_high"])
                  / qty)
    v_ex = trade["exit_bar_vol"]
    fit_ex = min(qty, v_ex)
    ex_ex = qty - fit_ex
    exit_fill = ((fit_ex * trade["exit_base_px"]
                  + ex_ex * trade["exit_bar_low"]) / qty)
    gross = exit_fill / entry_fill - 1.0
    return (gross - COST_RT) * 100.0


def _stats(trades, order_usd, depth):
    tune = []
    test = []
    all_nets = []
    for tr in trades:
        net = _fill_net(tr, order_usd, depth)
        all_nets.append(net)
        if tr["day"] < TUNE_DAYS:
            tune.append(net)
        else:
            test.append(net)
    tn, sn = len(tune), len(test)
    tnet = sum(tune) / tn if tn else 0.0
    snet = sum(test) / sn if sn else 0.0
    return {
        "tune_trades": tn, "tune_net_pct": round(tnet, 6),
        "test_trades": sn, "test_net_pct": round(snet, 6),
        "all_trades": len(all_nets),
        "all_mean_net_pct": round(sum(all_nets) / len(all_nets), 6)
        if all_nets else 0.0,
    }


def _quarter_stats(trades, order_usd=1000.0, depth=False):
    rows = []
    for q in range(4):
        d0 = q * 56
        d1 = d0 + 56
        nets = [_fill_net(tr, order_usd, depth) for tr in trades
                if d0 <= tr["day"] < d1]
        cnt = len(nets)
        mean = sum(nets) / cnt if cnt else 0.0
        rows.append({
            "quarter": f"Q{q + 1}",
            "start_day": d0, "end_day": d1 - 1,
            "trades": cnt,
            "mean_net_pct": round(mean, 6) if cnt else 0.0,
            "sum_net_pct": round(sum(nets), 6) if cnt else 0.0,
            "pays": bool(cnt > 0 and mean > 0.0),
        })
    return rows


def resample_5m(arr):
    n = T_END // 5
    out = {}
    for k in ("O", "H", "L", "C", "V"):
        a = np.asarray(arr[k][:T_END], dtype=np.float64).reshape(n, 5)
        if k == "O":
            out[k] = a[:, 0].copy()
        elif k == "H":
            out[k] = a.max(axis=1)
        elif k == "L":
            out[k] = a.min(axis=1)
        elif k == "C":
            out[k] = a[:, -1].copy()
        else:
            out[k] = a.sum(axis=1)
    out["valid"] = (out["V"] > 0) & np.isfinite(out["C"]) & (out["C"] > 0) \
        & np.isfinite(out["O"]) & (out["O"] > 0) \
        & np.isfinite(out["H"]) & (out["H"] > 0) \
        & np.isfinite(out["L"]) & (out["L"] > 0)
    return out


def delayed_5m_entries(trades_1m, arr_1m, H_bars=H_MIN):
    """Keep 1m signals/exits but enter at the next 5-minute bar open."""
    C = arr_1m["C"]; H_arr = arr_1m["H"]; L_arr = arr_1m["L"]
    O = arr_1m["O"]; V = arr_1m["valid"]
    X = X_PCT / 100.0; G = G_PCT / 100.0
    out = []
    for tr in trades_1m:
        trig_entry_t = int(tr["entry_t"])       # normal next-1m-before-delay
        delayed_t = ((trig_entry_t + 4) // 5) * 5
        if delayed_t >= T_END or not V[delayed_t] or O[delayed_t] <= 0:
            continue
        px = float(O[delayed_t])
        idx0 = delayed_t + 1
        idx1 = min(idx0 + int(H_bars), T_END)
        M = idx1 - idx0
        if M <= 0 or px <= 0:
            continue
        hh = H_arr[idx0:idx1]; ll = L_arr[idx0:idx1]; cc = C[idx0:idx1]
        hit_s = ll <= px * (1.0 - X)
        si = int(np.argmax(hit_s)) if hit_s.any() else M
        hit_g = hh >= px * (1.0 + G)
        gi = int(np.argmax(hit_g)) if hit_g.any() else M
        cap = min(int(H_bars), M) - 1
        if si <= cap and si <= gi:
            off = si; ex = px * (1.0 - X); oc = "stop"
        elif gi <= cap and gi < si:
            off = gi; ex = px * (1.0 + G); oc = "goal"
        else:
            off = cap; ex = float(cc[cap]); oc = "time"
        exit_bar = idx0 + off
        out.append({
            "entry_t": delayed_t,
            "entry_minute": delayed_t,
            "entry_px": px,
            "entry_bar_high": float(H_arr[delayed_t]),
            "entry_bar_low": float(L_arr[delayed_t]),
            "entry_bar_vol": float(arr_1m["V"][delayed_t]),
            "exit_bar": exit_bar,
            "exit_minute": exit_bar,
            "exit_base_px": ex,
            "exit_bar_high": float(H_arr[exit_bar]),
            "exit_bar_low": float(L_arr[exit_bar]),
            "exit_bar_vol": float(arr_1m["V"][exit_bar]),
            "outcome": oc,
            "day": int(delayed_t // 1440),
            "gross_base": ex / px - 1.0,
            "net_pct_base": (ex / px - 1.0 - COST_RT) * 100.0,
        })
    return out


def _shuffle_with_volume(arr, rng, days=N_DAYS):
    T_use = days * 1440
    half = days // 2
    perm = np.r_[rng.permutation(half), half + rng.permutation(days - half)]
    O0 = np.asarray(arr["O"][:T_use], dtype=np.float64).reshape(days, 1440)
    C0 = np.asarray(arr["C"][:T_use], dtype=np.float64).reshape(days, 1440)
    prev = float(C0[0, -1])
    if not np.isfinite(prev) or prev <= 0:
        prev = 1.0
    scales = np.ones(days, dtype=np.float64)
    for di, src in enumerate(perm):
        src = int(src)
        op = float(O0[src, 0])
        if not np.isfinite(op) or op <= 0:
            op = prev
        scale = prev / op if op > 0 else 1.0
        scales[di] = scale
        cl = float(C0[src, -1]) * scale
        if np.isfinite(cl) and cl > 0:
            prev = cl
    out = {}
    for k in ("O", "H", "L", "C", "V"):
        src = np.asarray(arr[k][:T_use], dtype=np.float64).reshape(days, 1440)
        a = src[perm].copy()
        if k != "V":
            a *= scales[:, None]
        out[k] = a.reshape(-1)
    out["valid"] = (np.isfinite(out["C"]) & (out["C"] > 0)
                    & np.isfinite(out["O"]) & (out["O"] > 0)
                    & np.isfinite(out["H"]) & (out["H"] > 0)
                    & np.isfinite(out["L"]) & (out["L"] > 0))
    return out


def _rng(rep):
    return np.random.default_rng(
        SHUFFLE_BASE_SEED + 100003 * COIN_IDX + 1009 * PAT_IDX + 97 * rep)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT_JSON))
    ap.add_argument("--report", default=str(OUT_MD))
    args = ap.parse_args()
    t0 = time.time()
    arr, meta = load_avax()
    # 1m original setting, plain fill base
    trades_1m = simulate_detailed(arr, W_MIN, X_PCT, P_FRAC, G_PCT, H_MIN,
                                  T_END, bar_minutes=1)
    base_stats = _stats(trades_1m, 1000.0, False)
    quarters_1m = _quarter_stats(trades_1m, 1000.0, False)
    # volume summary for AVAX on tape
    ok = arr["valid"]
    vol_ok = arr["V"][ok]
    usd_ok = arr["V"][ok] * arr["C"][ok]
    vol_summary = {
        "bars_ok": int(ok.sum()),
        "volume_nonzero_bars": int(np.count_nonzero(arr["V"] > 0)),
        "base_vol_median": round(float(np.median(vol_ok)), 6),
        "dollar_vol_median": round(float(np.median(usd_ok)), 2),
        "dollar_vol_p90": round(float(np.percentile(usd_ok, 90)), 2),
        "dollar_vol_p99": round(float(np.percentile(usd_ok, 99)), 2),
        "frac_bars_usd_ge_5k": round(float((usd_ok >= 5000.0).mean()), 4),
        "frac_bars_usd_ge_25k": round(float((usd_ok >= 25000.0).mean()), 4),
        "frac_bars_usd_ge_100k": round(float((usd_ok >= 100000.0).mean()), 4),
        "source": ("race_bars_back.npz AVAXUSD_V/BV/SV/N/OK, built from "
                   "Kraken public prints_back.db by sandbox/race_build_back.py"),
    }
    try:
        rd = json.loads((HERE.parent / "sandbox" / "race_depth.json").read_text(
            encoding="utf-8"))
        dav = (rd.get("depth") or {}).get(COIN) or {}
        vol_summary["sandbox_race_depth_crosscheck"] = {
            "file": "sandbox/race_depth.json",
            "window": "2026-08-13..2026-12-31 (outside this tape window)",
            "med_usd": dav.get("med_usd"),
            "p10_usd": dav.get("p10_usd"),
            "frac_min_usd_5k": dav.get("frac_min_usd_5k"),
            "frac_min_usd_25k": dav.get("frac_min_usd_25k"),
        }
    except Exception:
        pass
    # 5-minute bars
    arr5 = resample_5m(arr)
    trades_5m = simulate_detailed(arr5, W_BARS_5M, X_PCT, P_FRAC, G_PCT,
                                  H_BARS_5M, T_END // 5, bar_minutes=5)
    stats_5m = _stats(trades_5m, 1000.0, False)
    quarters_5m = _quarter_stats(trades_5m, 1000.0, False)
    # 5-minute delayed entry from 1m signal (sensitivity only)
    trades_delay = delayed_5m_entries(trades_1m, arr, H_bars=H_MIN)
    stats_delay = _stats(trades_delay, 1000.0, False)
    # tiers real stats
    tier_rows = {}
    for name, cfg in TIERS.items():
        depth = name in ("25k", "100k")
        order = float(cfg["slot_usd"])
        st = _stats(trades_1m, order, depth)
        qs = _quarter_stats(trades_1m, order, depth)
        tier_rows[name] = {
            "quarters_pay": sum(1 for q in qs if q["pays"]),
            "quarters_total": len(qs),
            "tier": name,
            "start_usd": cfg["start"],
            "slots": cfg["slots"],
            "slot_usd": cfg["slot_usd"],
            "order_usd": order,
            "push_usd_config": cfg["push_usd"],
            "depth_usd_config": cfg["depth_usd"],
            "fee_rt": COST_RT,
            "fill": "depth_fill" if depth else "plain_open_fill",
            "fill_detail": (
                "order qty = order_usd/entry_open; part up to bar volume at "
                "open/exit price, excess at entry bar high / exit bar low"
                if depth else
                "entry at next 1m bar open; exit at goal/stop level or "
                "hold-close; no depth cap"),
            **st,
            "quarters": qs,
        }
    # shuffles: same 20 seeds/permutations
    sh_plain = []       # 1m plain fill baseline
    sh_depth = []       # 1m depth fill ($5k order)
    sh_5m = []
    sh_delay = []
    for rep in range(N_SHUFFLES):
        rng = _rng(rep)
        sh = _shuffle_with_volume(arr, rng)
        tr_sh = simulate_detailed(sh, W_MIN, X_PCT, P_FRAC, G_PCT, H_MIN,
                                  T_END, bar_minutes=1)
        st_plain = _stats(tr_sh, 1000.0, False)
        st_depth = _stats(tr_sh, 5000.0, True)
        sh_plain.append(st_plain["test_net_pct"])
        sh_depth.append(st_depth["test_net_pct"])
        arr5_sh = resample_5m(sh)
        tr5_sh = simulate_detailed(arr5_sh, W_BARS_5M, X_PCT, P_FRAC, G_PCT,
                                   H_BARS_5M, T_END // 5, bar_minutes=5)
        st5 = _stats(tr5_sh, 1000.0, False)
        sh_5m.append(st5["test_net_pct"])
        tr_d_sh = delayed_5m_entries(tr_sh, sh, H_bars=H_MIN)
        std = _stats(tr_d_sh, 1000.0, False)
        sh_delay.append(std["test_net_pct"])
    sh_plain_max = max(sh_plain)
    sh_depth_max = max(sh_depth)
    sh_5m_max = max(sh_5m)
    sh_delay_max = max(sh_delay)
    # finalize tiers with shuffle max and pass flags
    tier_out = []
    for name in ("10k", "25k", "100k"):
        row = tier_rows[name]
        smax = sh_depth_max if row["fill"] == "depth_fill" else sh_plain_max
        row["shuffle_runs"] = N_SHUFFLES
        row["shuffle_max_pct"] = round(smax, 6)
        row["shuffle_median_pct"] = round(float(np.median(
            sh_depth if row["fill"] == "depth_fill" else sh_plain)), 6)
        row["beats_shuffle"] = bool(row["test_net_pct"] > smax)
        reasons = []
        if row["tune_trades"] < MIN_TRADES:
            reasons.append("tune_trades<10")
        if row["tune_net_pct"] <= 0:
            reasons.append("tune_net<=0")
        if row["test_trades"] < MIN_TRADES:
            reasons.append("test_trades<10")
        if row["test_net_pct"] <= 0:
            reasons.append("test_net<=0")
        if not row["beats_shuffle"]:
            reasons.append("test_net<=shuffle_max")
        row["reasons"] = reasons
        row["pass"] = len(reasons) == 0
        tier_out.append(row)
    entry_rows = {
        "1m_entry": {
            "label": "1-minute entry bar (current setup)",
            "definition": ("1-minute bars: W=15 bars, signal on 1m close, "
                           "entry next 1m open, exits on 1m bars"),
            **base_stats,
            "shuffle_max_pct": round(sh_plain_max, 6),
            "beats_shuffle": bool(base_stats["test_net_pct"] > sh_plain_max),
            "quarters": quarters_1m,
        },
        "5m_entry": {
            "label": "5-minute entry bar (5m bars for signal, entry, exits)",
            "definition": ("5-minute bars resampled from the same tape: "
                           "W=3 bars (15m), signal on 5m close, entry next "
                           "5m open, exits on 5m bars, hold 12 bars (60m)"),
            **stats_5m,
            "shuffle_max_pct": round(sh_5m_max, 6),
            "beats_shuffle": bool(stats_5m["test_net_pct"] > sh_5m_max),
            "quarters": quarters_5m,
        },
        "5m_delayed_entry": {
            "label": ("5-minute delayed entry (1m signal and 1m exits, "
                      "entry at next 5-minute bar open)"),
            "definition": ("same 1m signals/exits; entry moves from next "
                           "1m open to open of next 5m bar boundary"),
            **stats_delay,
            "shuffle_max_pct": round(sh_delay_max, 6),
            "beats_shuffle": bool(stats_delay["test_net_pct"] > sh_delay_max),
        },
    }
    q_pay = sum(1 for q in quarters_1m if q["pays"])
    doc = {
        "format": "scout_sequence_avaxdip_tiers_result_v1",
        "kind": "sequence_avaxdip_tiers_depth_entry_quarters",
        "created_at": _now(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "tape": {
            "file": TAPE.name,
            "start": "2026-01-01",
            "end": "2026-08-12",
            "unseen_days": N_DAYS,
            "tune_days": TUNE_DAYS,
            "test_days": N_DAYS - TUNE_DAYS,
            "read_days_92_122": False,
        },
        "setup": {
            "coin": COIN, "pattern": PATTERN,
            "window_min": W_MIN, "entry_move_pct": X_PCT,
            "pullback_frac": P_FRAC,
            "pullback_pct": round(X_PCT * P_FRAC, 6),
            "stop_pct": X_PCT, "goal_pct": G_PCT, "hold_min": H_MIN,
            "cost_rt": COST_RT,
            "min_trades_per_half": MIN_TRADES,
            "shuffle_runs": N_SHUFFLES,
            "shuffle_seed_base": SHUFFLE_BASE_SEED,
        },
        "volume_data": vol_summary,
        "depth_data_statement": (
            "The saved tape does contain AVAX volume: AVAXUSD_V (base AVAX "
            "units per minute), AVAXUSD_BV, AVAXUSD_SV, AVAXUSD_N and OK. "
            "Used AVAXUSD_V and AVAXUSD_C from race_bars_back.npz. The "
            "sandbox depth files (race_depth.json, depth_summary.json, "
            "depth_monthly.csv) cover Sep-Dec 2026 and are outside this "
            "Jan-Aug tape window, so they were not used for fills."),
        "tiers": tier_out,
        "entry_time": entry_rows,
        "quarterly_original_setting": {
            "tier": "1k (percent trade, plain fill)",
            "quarters": quarters_1m,
            "quarters_pay": q_pay,
            "quarters_total": 4,
            "fee_first_3of4_rule": bool(q_pay >= 3),
        },
        "elapsed_s": round(time.time() - t0, 2),
    }
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = HERE / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out_path)
    print(f"wrote {out_path} elapsed={doc['elapsed_s']}s")
    report_path = Path(args.report)
    if not report_path.is_absolute():
        report_path = HERE / report_path
    report_path.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {report_path}")
    return 0


def build_report(doc):
    L = []
    L.append("# AVAXUSD dip — tier, entry-time, depth and quarter checks")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Batch: `rambo` (Rambo); paper only. No book started, no live "
             "file changed.")
    L.append("- Tape: `race_bars_back.npz`, 224 unseen days "
             "(2026-01-01..2026-08-12). Cost 0.08% round trip, charged once "
             "on exit. Tune half = first 112 days, test half = second 112 "
             "days. 20 day-block shuffles, same rule and seed base.")
    s = doc["setup"]
    L.append(f"- Setup: {s['coin']} {s['pattern']}, W{s['window_min']} "
             f"X{s['entry_move_pct']:g}% P{s['pullback_frac']:g} "
             f"G{s['goal_pct']:g}% H{s['hold_min']} "
             f"(stop {s['stop_pct']:g}%).")
    L.append("")
    L.append("## Tier test")
    L.append("")
    L.append("Order notional is one contest slot from `racer_config.json` / "
             "`race_grid.TIERS`: $5,000 at 10k, 25k and 100k. Fee is the "
             "Funded 0.08% round trip at every tier. 10k uses the plain fill "
             "(next 1m open). 25k and 100k use the depth fill: the part of "
             "the order up to the bar's volume fills at the normal price; "
             "the excess fills at the entry bar high / exit bar low.")
    L.append("")
    L.append("| Tier | Order $ | Fill | Tune net % (n) | Test net % (n) | "
             "Shuffle max % | Result | Reasons |")
    L.append("|---|---:|---|---|---|---|---|---|")
    for r in doc["tiers"]:
        L.append(
            f"| {r['tier']} | {r['order_usd']:,.0f} | {r['fill']} | "
            f"{r['tune_net_pct']:.4f} ({r['tune_trades']}) | "
            f"{r['test_net_pct']:.4f} ({r['test_trades']}) | "
            f"{r['shuffle_max_pct']:.4f} | "
            f"{'PASS' if r['pass'] else 'FAIL'} | "
            f"{', '.join(r['reasons']) if r['reasons'] else '-'} |")
    L.append("")
    L.append("Note: 25k and 100k share the same $5,000 slot order size in "
             "the contest config, so their depth result is the same.")
    L.append("")
    L.append("## Volume and depth data used")
    L.append("")
    v = doc["volume_data"]
    L.append(f"- {doc['depth_data_statement']}")
    L.append(f"- AVAX traded bars in the 224-day tape: {v['bars_ok']:,}; "
             f"bars with nonzero volume: {v['volume_nonzero_bars']:,}.")
    L.append(f"- Base volume per traded bar: median {v['base_vol_median']}, "
             f"dollar volume (V x close): median ${v['dollar_vol_median']}, "
             f"p90 ${v['dollar_vol_p90']}, p99 ${v['dollar_vol_p99']}.")
    L.append(f"- Share of traded bars with dollar volume >= $5,000: "
             f"{v['frac_bars_usd_ge_5k'] * 100:.1f}%; >= $25,000: "
             f"{v['frac_bars_usd_ge_25k'] * 100:.1f}%; >= $100,000: "
             f"{v['frac_bars_usd_ge_100k'] * 100:.1f}%.")
    cc = v.get("sandbox_race_depth_crosscheck")
    if cc:
        L.append(f"- Sandbox cross-check (`{cc['file']}`, {cc['window']}): "
                 f"AVAX median minute ${cc['med_usd']:.2f}, p10 "
                 f"${cc['p10_usd']:.2f}, share of minutes >= $5,000 "
                 f"{cc['frac_min_usd_5k'] * 100:.1f}%, >= $25,000 "
                 f"{cc['frac_min_usd_25k'] * 100:.1f}%.")
    L.append("")
    L.append("## Entry time: 5-minute bar vs 1-minute bar")
    L.append("")
    L.append("| Variant | Tune net % (n) | Test net % (n) | Shuffle max % | "
             "Test > shuffle |")
    L.append("|---|---|---|---|---|")
    for key in ("1m_entry", "5m_entry", "5m_delayed_entry"):
        r = doc["entry_time"][key]
        L.append(
            f"| {r['label']} | {r['tune_net_pct']:.4f} "
            f"({r['tune_trades']}) | {r['test_net_pct']:.4f} "
            f"({r['test_trades']}) | {r['shuffle_max_pct']:.4f} | "
            f"{'yes' if r['beats_shuffle'] else 'no'} |")
    L.append("")
    e1 = doc["entry_time"]["1m_entry"]
    e5 = doc["entry_time"]["5m_entry"]
    ed = doc["entry_time"]["5m_delayed_entry"]
    best_net = max((e1["test_net_pct"], "1m"), (e5["test_net_pct"], "5m"),
                   (ed["test_net_pct"], "5m delayed"))
    L.append(f"- Best test net: {best_net[1]} ({best_net[0]:.4f}%).")
    L.append(f"- 1-minute entry test net {e1['test_net_pct']:.4f}% vs its "
             f"shuffle max {e1['shuffle_max_pct']:.4f}%: "
             f"{'above' if e1['beats_shuffle'] else 'not above'} its shuffle.")
    L.append("")
    L.append("## Quarterly split — original setting (1k percent trade)")
    L.append("")
    L.append("| Quarter | Days | Trades | Mean net % | Sum net % | Pays |")
    L.append("|---|---|---|---|---|---|")
    for q in doc["quarterly_original_setting"]["quarters"]:
        L.append(
            f"| {q['quarter']} | {q['start_day']}-{q['end_day']} | "
            f"{q['trades']} | {q['mean_net_pct']:.4f} | "
            f"{q['sum_net_pct']:.4f} | {'yes' if q['pays'] else 'no'} |")
    qs = doc["quarterly_original_setting"]
    L.append("")
    L.append(f"- Quarters that pay: {qs['quarters_pay']} of "
             f"{qs['quarters_total']}. Fee-first 3-of-4 quarter rule: "
             f"{'pass' if qs['fee_first_3of4_rule'] else 'fail'}.")
    L.append("")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
