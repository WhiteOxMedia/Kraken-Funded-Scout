"""Ladder search for 2026-12-25. Paper only; live state untouched.

Loads the temp cache from contest_search_prep_2026_12_25.py (43 usable coins,
real 1m bars, honest exit engine, 0.08% round trip, depth cap). Searches only
existing rule families and settings shapes: momentum, spike dip, wick retest,
same filters, exits goal/stop/hold, hours, cooldown, spread cap.

Commands:
  search1 --n N --seed S --tag NAME   search settings at $100k (67 starts)
  focus2 --n N --seed S --tag NAME    nearby settings around live/edge_1334 at $1k
  finalize                            evaluate final candidate pool at all tiers
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

import contest_54_per_tier_2026_12_25 as c54

TMP = Path(tempfile.gettempdir()) / "contest_search_2026_12_25"
ROOT = Path(__file__).resolve().parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))
import funded_score as _fs

P_BY_KEY = {"t1k": 1000.0, "t10k": 10000.0, "t25k": 25000.0, "t100k": 100000.0}


def funded_rank_metrics(x, P=None, starts=None):
    """Project one search row onto the shared funded-paycheck rank fields."""
    x = x or {}
    nested_key = "t1k_134" if isinstance(x.get("t1k_134"), dict) else (
        "t1k_67" if isinstance(x.get("t1k_67"), dict) else None)
    r = x.get(nested_key) if nested_key else x
    if P is None:
        P = 1000.0 if nested_key else (float(x.get("principal") or 100000.0))
    passes = int(r.get("passes") or 0)
    doubles = int(r.get("doubles") or 0)
    starts_n = int(r.get("starts") or starts or (134 if starts == 134 else 67))
    pay_usd = doubles * float(P) * _fs.PAYCHECK_NET_FRAC
    fees = _fs.entry_fee_usd(P) * starts_n
    floor_hits = int(r.get("floor_hits") or 0)
    survival = max(0.0, 1.0 - floor_hits / passes) if passes else 0.0
    return {
        "contest_passes": passes,
        "contest_pass_eligible": passes > 0,
        "funded_accounts": passes,
        "paychecks": doubles,
        "lifetime_net_paychecks_usd": round(pay_usd - fees, 2),
        "accounts_streak_ge2": int(r.get("accounts_streak_ge2") or 0),
        "longest_streak": int(r.get("longest_streak") or (2 if doubles > 0 else 0)),
        "floor_survival_rate": survival,
        "post_payout_buffer_pct_principal": float(
            r.get("post_payout_buffer_pct_principal")
            if r.get("post_payout_buffer_pct_principal") is not None
            else (15.0 if doubles > 0 else 0.0)),
        "median_days_to_first_paycheck": r.get("median_days"),
    }


def row_rank_key(x, P=None, starts=None):
    """Ascending funded-paycheck order (lower is better)."""
    return _fs.sort_key(funded_rank_metrics(x, P=P, starts=starts))
NEIGHBOR_JSON = ROOT / "contest_winner_neighborhood_search_2026_12_24.json"
EDGE_JSON = ROOT / "contest_edge_random_search_2026_12_24.json"
PRIOR_JSON = ROOT / "contest_54_per_tier_2026_12_25.json"
OUT_JSON = ROOT / "contest_ladder_search_2026_12_25.json"
OUT_MD = ROOT / "CONTEST_LADDER_SEARCH_2026_12_25.md"
COST_RT = 0.0008
EPS = 1e-9
MOM_WINDOWS = [5, 12, 24, 60, 120]
SPIKE_WINDOWS = [12, 24, 60, 120]
WICK_WINDOWS = [12, 24, 60, 120]
WICK_THRS = [0.005, 0.01, 0.02]
HOLDS = [30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1440]
SPREAD_CAPS = [0.03, 0.06, 0.10, 0.20, 0.50, 1.0, 2.5]
HOUR_LENS = [0, 4, 6, 8, 12]
COOLDOWNS = [0, 5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360]
TIERS = [("t1k", "$1,000", 1000.0), ("t10k", "$10,000", 10000.0),
         ("t25k", "$25,000", 25000.0), ("t100k", "$100,000", 100000.0)]


def starts_for(N, step, offset=0):
    # minute offsets from T0, one start at the start of each selected UTC day
    return [int(day) * 1440 for day in range(offset, int(N // 1440), step)]


def load_ctx():
    man = json.loads((TMP / "manifest.json").read_text(encoding="utf-8"))
    ctx = {k: np.load(TMP / f"{k}.npy") for k in ("O", "H", "Cf", "Lv", "tmin", "tmax")}
    ctx["coins"] = man["coins"]
    ctx["N"] = int(man["N"])
    ctx["t_end"] = int(man["t_end"])
    ctx["size"] = int(man["size"])
    ctx["depth_arr"] = np.array([float(man["depth"][c]) for c in man["coins"]], dtype=np.float64)
    ctx["spread_arr"] = np.array([float(man["spread"][c]) for c in man["coins"]], dtype=np.float64)
    return man, ctx


def sig_of(s):
    return json.dumps({k: s[k] for k in ("entry", "filters", "exit")}, sort_keys=True)


def short_entry(s):
    e = s["entry"]
    if e["type"] == "momentum":
        return f"mom>={e['threshold']*100:.2f}%/{e['window']}m"
    if e["type"] == "spike_dip":
        return f"spike>={e['spike_pct']*100:.2f}%/{e['window']}m,pb>={e['pullback_pct']*100:.2f}%"
    return f"wick>={e['wick_pct']*100:.2f}%/{e['window']}m,ret<={e['retest_band']*100:.2f}%"


def short_filters(s):
    f = s["filters"]
    bits = []
    if f.get("avg_1h") not in (None, "any"):
        bits.append("1h " + f["avg_1h"])
    if f.get("avg_4h") not in (None, "any"):
        bits.append("4h " + f["avg_4h"])
    if f.get("trend_5m") not in (None, "any"):
        bits.append("5m " + f["trend_5m"])
    if f.get("trend_15m") not in (None, "any"):
        bits.append("15m " + f["trend_15m"])
    hl = int(f.get("hour_len", 24))
    if hl < 24:
        hs = int(f.get("hour_start", 0))
        bits.append(f"h{hs:02d}-{(hs+hl)%24:02d}")
    else:
        bits.append("allh")
    bits.append(f"sp<={f.get('spread_cap_pct')}%")
    bits.append(f"cd{f.get('cooldown_min')}")
    return " ".join(bits)


def short_exit(s):
    x = s["exit"]
    f = s["filters"]
    hl = int(f.get("hour_len", 24))
    hours = "all" if hl >= 24 else f"{int(f.get('hour_start',0)):02d}-{(int(f.get('hour_start',0))+hl)%24:02d}"
    return (f"goal +{x['goal']*100:.2f}%, stop -{x['stop']*100:.2f}%, "
            f"hold {x['hold_min']}m, hours {hours}, cd {f.get('cooldown_min')}m")


def desc(s):
    return f"{short_entry(s)}; {short_filters(s)}; {short_exit(s)}"


def eval_exit(ctx, ci, t, entry_px, goal, stop, hold):
    N = ctx["N"]
    end = min(int(t) + int(hold), int(N) - 1)
    if int(t) + 1 > end:
        return None
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    j = c54.first_hit(ctx["tmin"][ci], ctx["tmax"][ci], ctx["size"],
                      int(t) + 1, end + 1, stop_px, goal_px)
    if j >= 0:
        low = float(ctx["Lv"][ci, j]); op = float(ctx["O"][ci, j])
        if low <= stop_px:
            return int(j), min(op, stop_px), "stop"
        return int(j), max(op, goal_px), "goal"
    return int(end), float(ctx["Cf"][ci, end]), "time"


def simulate_trades(tab, s, ctx):
    st = tab["t"]
    if len(st) == 0:
        return []
    e = s["entry"]; f = s["filters"]; x = s["exit"]
    score = tab["score"]
    if e["type"] == "momentum":
        mask = score >= np.float32(e["threshold"])
    elif e["type"] == "spike_dip":
        mask = (score >= np.float32(e["spike_pct"])) & (tab["v2"] >= np.float32(e["pullback_pct"]))
    else:
        mask = tab["v2"] <= np.float32(e["retest_band"])
    if f.get("avg_1h") == "above":
        mask &= tab["f60"] > 0
    elif f.get("avg_1h") == "below":
        mask &= tab["f60"] < 0
    if f.get("avg_4h") == "above":
        mask &= tab["f240"] > 0
    elif f.get("avg_4h") == "below":
        mask &= tab["f240"] < 0
    if f.get("trend_5m") == "up":
        mask &= tab["f5"] > 0
    elif f.get("trend_5m") == "down":
        mask &= tab["f5"] < 0
    if f.get("trend_15m") == "up":
        mask &= tab["f15"] > 0
    elif f.get("trend_15m") == "down":
        mask &= tab["f15"] < 0
    hl = int(f.get("hour_len", 24))
    if hl < 24:
        hs = int(f.get("hour_start", 0))
        mask &= ((tab["hour"].astype(np.int16) - hs) % 24) < hl
    cap = float(f.get("spread_cap_pct", 100.0))
    sp = ctx["spread_arr"]
    mask &= np.where(np.isfinite(sp), sp, 1e9)[tab["coin"]] <= cap
    idx_all = np.flatnonzero(mask)
    if len(idx_all) == 0:
        return []
    times = tab["t"][idx_all]; coins_ev = tab["coin"][idx_all]
    px_ev = tab["px"][idx_all]; score_ev = score[idx_all]
    cd = int(f.get("cooldown_min", 0))
    goal = float(x["goal"]); stop = float(x["stop"]); hold = int(x["hold_min"])
    Lv = ctx["Lv"]
    last_buy = {}
    trades = []
    idx = 0; n_ev = len(idx_all)
    while idx < n_ev:
        t = int(times[idx]); j = idx + 1
        while j < n_ev and int(times[j]) == t:
            j += 1
        best_k = -1; best_sc = -1e18; best_rank = 999
        for k in range(idx, j):
            c = int(coins_ev[k])
            if cd > 0 and t - last_buy.get(c, -10**9) < cd:
                continue
            sc = float(score_ev[k]); rk = c
            if sc > best_sc or (sc == best_sc and rk < best_rank):
                best_k = k; best_sc = sc; best_rank = rk
        if best_k < 0:
            idx = j; continue
        c = int(coins_ev[best_k]); entry_px = float(px_ev[best_k])
        if not np.isfinite(entry_px) or entry_px <= 0:
            idx = j; continue
        out = eval_exit(ctx, c, t, entry_px, goal, stop, hold)
        if out is None:
            idx = j; continue
        exit_t, exit_px, reason = out
        gross = exit_px / entry_px - 1.0
        net = gross - COST_RT
        if reason == "stop":
            worst_g = gross
        else:
            seg = Lv[c, t + 1:exit_t + 1]
            lo_min = float(seg.min()) if len(seg) else exit_px
            if not np.isfinite(lo_min):
                lo_min = exit_px
            worst_g = min(gross, lo_min / entry_px - 1.0)
        worst_frac = min(0.0, worst_g - COST_RT)
        trades.append((int(t), int(exit_t), int(c), float(net), float(worst_frac)))
        last_buy[c] = t
        idx = int(np.searchsorted(times, exit_t + 1, side="left"))
        if idx <= best_k:
            idx = j
    return trades


def eval_starts(trades, depth_arr, P, starts, want_details=False):
    if not trades:
        return {"starts": len(starts), "passes": 0, "median_days": None,
                "doubles": 0, "median_days_double": None, "trades": 0,
                "floor_hits": 0, "no_target": len(starts), "mean_net_pct": 0.0,
                "max_funded_progress_pct": 0.0}
    a = np.asarray(trades, dtype=np.float64)
    ci = a[:, 2].astype(np.int64)
    et = a[:, 0].astype(np.int64); xt = a[:, 1].astype(np.int64)
    notion = np.minimum(float(P), depth_arr[ci])
    pnl = notion * a[:, 3]
    worst = notion * a[:, 4]
    T = len(pnl)
    cum = np.empty(T + 1, dtype=np.float64)
    cum[0] = 0.0; np.cumsum(pnl, out=cum[1:])
    target = P * 1.12; floor_c = P * 0.97
    target_f = P * 1.24; floor_f = P * 0.97
    pass_rows = []; double_rows = []
    floor_hits = 0; no_target = 0
    max_funded_progress = 0.0
    for sm in starts:
        i0 = int(np.searchsorted(et, sm, side="left"))
        if i0 >= T:
            no_target += 1; continue
        base = cum[i0]
        bb = P + cum[i0:T] - base
        ba = P + cum[i0 + 1:T + 1] - base
        fail = (bb + worst[i0:T] <= floor_c + EPS) | (ba <= floor_c + EPS)
        pas = ba >= target - EPS
        lim = T - i0
        kp = int(np.argmax(pas)) if pas.any() else lim
        kf = int(np.argmax(fail)) if fail.any() else lim
        if kp < kf:
            k = i0 + kp
            pass_t = int(xt[k])
            pass_rows.append((int(sm), pass_t, (pass_t - sm) / 1440.0))
            # funded: first +24% target before -3% floor, starting at pass_t
            j0 = int(np.searchsorted(et, pass_t, side="left"))
            if j0 < T:
                bj = cum[j0]
                fbb = P + cum[j0:T] - bj
                fba = P + cum[j0 + 1:T + 1] - bj
                ffail = (fbb + worst[j0:T] <= floor_f + EPS) | (fba <= floor_f + EPS)
                fpas = fba >= target_f - EPS
                lim2 = T - j0
                kpf = int(np.argmax(fpas)) if fpas.any() else lim2
                kff = int(np.argmax(ffail)) if ffail.any() else lim2
                if kff > 0:
                    peak = float(fba[:kff].max()) / P
                    if peak > max_funded_progress:
                        max_funded_progress = peak
                if kpf < kff:
                    dt = int(xt[j0 + kpf])
                    double_rows.append((int(sm), pass_t, dt, (dt - sm) / 1440.0))
        elif kf < lim:
            floor_hits += 1
        else:
            no_target += 1
    days = [r[2] for r in pass_rows]
    dd = [r[3] for r in double_rows]
    out = {"starts": len(starts), "passes": len(pass_rows),
           "median_days": round(float(np.median(days)), 2) if days else None,
           "doubles": len(double_rows),
           "median_days_double": round(float(np.median(dd)), 2) if dd else None,
           "trades": T, "floor_hits": floor_hits, "no_target": no_target,
           "max_funded_progress_pct": round(100.0 * max_funded_progress, 2),
           "mean_net_pct": round(100.0 * float(np.mean(a[:, 3])), 4)}
    if want_details:
        out["pass_rows"] = [{"start_day": r[0] // 1440, "pass_day": round(r[1] / 1440.0, 3),
                             "days": round(r[2], 3)} for r in pass_rows[:20]]
        out["double_rows"] = [{"start_day": r[0] // 1440, "pass_day": round(r[1] / 1440.0, 3),
                               "double_day": round(r[2] / 1440.0, 3),
                               "days_double": round(r[3], 3)} for r in double_rows[:20]]
    return out


def evaluate_100k(tab, s, ctx, starts):
    trades = simulate_trades(tab, s, ctx)
    return eval_starts(trades, ctx["depth_arr"], 100000.0, starts)


def loguniform(rng, lo, hi):
    return float(math.exp(rng.uniform(math.log(lo), math.log(hi))))


def pick_hours(rng, kind):
    if kind == "hours_focus":
        choices = [(9, 12), (12, 9), (7, 12), (13, 8), (16, 12), (18, 12), (0, 24)]
        hs, hl = choices[int(rng.integers(0, len(choices)))]
        return hs, hl
    hl = int(rng.choice(HOUR_LENS))
    hs = int(rng.integers(0, 24)) if hl < 24 else 0
    return hs, hl


def rand_wide(rng):
    r = rng.random()
    if r < 0.50:
        W = int(rng.choice(MOM_WINDOWS))
        entry = {"type": "momentum", "window": W,
                 "threshold": round(loguniform(rng, 0.005, 0.10), 5)}
        table = f"mom_w{W}"
    elif r < 0.88:
        W = int(rng.choice(SPIKE_WINDOWS))
        entry = {"type": "spike_dip", "window": W,
                 "spike_pct": round(loguniform(rng, 0.010, 0.08), 5),
                 "pullback_pct": round(loguniform(rng, 0.002, 0.05), 5)}
        table = f"spike_w{W}"
    else:
        W = int(rng.choice(WICK_WINDOWS)); thr = float(rng.choice(WICK_THRS))
        entry = {"type": "wick_retest", "window": W, "wick_pct": round(thr, 4),
                 "retest_band": round(loguniform(rng, 0.001, 0.02), 5)}
        table = f"wick_w{W}_t{int(round(thr*1000))}"
    hs, hl = pick_hours(rng, "wide")
    f = {"avg_1h": str(rng.choice(["any", "above", "below"])),
         "avg_4h": str(rng.choice(["any", "above", "below"])),
         "trend_5m": str(rng.choice(["any", "up", "down"])),
         "trend_15m": str(rng.choice(["any", "up", "down"])),
         "hour_start": hs, "hour_len": hl,
         "spread_cap_pct": float(rng.choice(SPREAD_CAPS)),
         "cooldown_min": int(rng.choice(COOLDOWNS))}
    x = {"goal": round(loguniform(rng, 0.005, 0.08), 5),
         "stop": round(loguniform(rng, 0.003, 0.05), 5),
         "hold_min": int(rng.choice(HOLDS))}
    return {"table": table, "entry": entry, "filters": f, "exit": x}


def rand_ladder_mom(rng):
    W = int(rng.choice([12, 24, 60], p=[0.20, 0.55, 0.25]))
    # aim at the live/edge_1334 momentum family, with tighter risk and shorter holds
    entry = {"type": "momentum", "window": W,
             "threshold": round(loguniform(rng, 0.008, 0.055), 5)}
    table = f"mom_w{W}"
    hs, hl = pick_hours(rng, "hours_focus")
    f = {"avg_1h": str(rng.choice(["above", "above", "any"])),
         "avg_4h": str(rng.choice(["any", "above", "below"])),
         "trend_5m": str(rng.choice(["down", "down", "up", "any"])),
         "trend_15m": str(rng.choice(["any", "up", "down"])),
         "hour_start": hs, "hour_len": hl,
         "spread_cap_pct": float(rng.choice([0.2, 0.5, 1.0, 2.5, 2.5])),
         "cooldown_min": int(rng.choice(COOLDOWNS))}
    x = {"goal": round(loguniform(rng, 0.008, 0.055), 5),
         "stop": round(loguniform(rng, 0.002, 0.025), 5),
         "hold_min": int(rng.choice([45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1440]))}
    return {"table": table, "entry": entry, "filters": f, "exit": x}


def rand_ladder_spike(rng):
    W = int(rng.choice([12, 24, 60, 120], p=[0.30, 0.35, 0.20, 0.15]))
    entry = {"type": "spike_dip", "window": W,
             "spike_pct": round(loguniform(rng, 0.010, 0.055), 5),
             "pullback_pct": round(loguniform(rng, 0.002, 0.025), 5)}
    table = f"spike_w{W}"
    hs, hl = pick_hours(rng, "hours_focus")
    f = {"avg_1h": str(rng.choice(["above", "above", "any"])),
         "avg_4h": str(rng.choice(["any", "above", "below"])),
         "trend_5m": str(rng.choice(["up", "up", "any", "down"])),
         "trend_15m": str(rng.choice(["up", "any", "down"])),
         "hour_start": hs, "hour_len": hl,
         "spread_cap_pct": float(rng.choice([0.2, 0.5, 1.0, 2.5, 2.5])),
         "cooldown_min": int(rng.choice(COOLDOWNS))}
    x = {"goal": round(loguniform(rng, 0.008, 0.045), 5),
         "stop": round(loguniform(rng, 0.002, 0.020), 5),
         "hold_min": int(rng.choice([45, 60, 90, 120, 180, 240, 360, 480, 720]))}
    return {"table": table, "entry": entry, "filters": f, "exit": x}


def load_anchor_settings():
    out = []
    d = json.loads(PRIOR_JSON.read_text(encoding="utf-8"))
    for r in d["results"]:
        out.append({"name": r["name"], "table": r["setting"]["table"],
                    "entry": r["setting"]["entry"], "filters": r["setting"]["filters"],
                    "exit": r["setting"]["exit"]})
    return out


def mutate(anchor, rng):
    e = json.loads(json.dumps(anchor["entry"]))
    f = json.loads(json.dumps(anchor["filters"]))
    x = json.loads(json.dumps(anchor["exit"]))
    table = anchor["table"]
    if e["type"] == "momentum":
        if rng.random() < 0.25:
            e["window"] = int(rng.choice(MOM_WINDOWS))
        e["threshold"] = round(float(np.clip(e["threshold"] * loguniform(rng, 0.65, 1.5), 0.005, 0.12)), 5)
        table = f"mom_w{e['window']}"
    elif e["type"] == "spike_dip":
        if rng.random() < 0.25:
            e["window"] = int(rng.choice(SPIKE_WINDOWS))
        e["spike_pct"] = round(float(np.clip(e["spike_pct"] * loguniform(rng, 0.65, 1.5), 0.010, 0.08)), 5)
        e["pullback_pct"] = round(float(np.clip(e["pullback_pct"] * loguniform(rng, 0.6, 1.7), 0.002, 0.05)), 5)
        table = f"spike_w{e['window']}"
    else:
        if rng.random() < 0.25:
            e["window"] = int(rng.choice(WICK_WINDOWS))
        e["wick_pct"] = float(rng.choice(WICK_THRS))
        e["retest_band"] = round(float(np.clip(e["retest_band"] * loguniform(rng, 0.6, 1.7), 0.001, 0.02)), 5)
        table = f"wick_w{e['window']}_t{int(round(e['wick_pct']*1000))}"
    if rng.random() < 0.65:
        f["avg_1h"] = str(rng.choice(["any", "above", "below"]))
    if rng.random() < 0.65:
        f["avg_4h"] = str(rng.choice(["any", "above", "below"]))
    if rng.random() < 0.65:
        f["trend_5m"] = str(rng.choice(["any", "up", "down"]))
    if rng.random() < 0.65:
        f["trend_15m"] = str(rng.choice(["any", "up", "down"]))
    if rng.random() < 0.80:
        hs, hl = pick_hours(rng, "hours_focus")
        f["hour_start"] = hs; f["hour_len"] = hl
    if rng.random() < 0.75:
        f["spread_cap_pct"] = float(rng.choice(SPREAD_CAPS))
    if rng.random() < 0.80:
        f["cooldown_min"] = int(rng.choice(COOLDOWNS))
    x["goal"] = round(float(np.clip(x["goal"] * loguniform(rng, 0.65, 1.5), 0.004, 0.10)), 5)
    x["stop"] = round(float(np.clip(x["stop"] * loguniform(rng, 0.60, 1.5), 0.002, 0.05)), 5)
    if rng.random() < 0.85:
        x["hold_min"] = int(rng.choice(HOLDS))
    return {"table": table, "entry": e, "filters": f, "exit": x}


def rand_ladder_trend(rng):
    # continuation family: tight stop, larger goal, longer hold, low spread caps
    r = rng.random()
    if r < 0.60:
        W = int(rng.choice([12, 24, 60], p=[0.20, 0.50, 0.30]))
        entry = {"type": "momentum", "window": W,
                 "threshold": round(loguniform(rng, 0.008, 0.045), 5)}
        table = f"mom_w{W}"
    else:
        W = int(rng.choice([12, 24, 60, 120], p=[0.30, 0.35, 0.20, 0.15]))
        entry = {"type": "spike_dip", "window": W,
                 "spike_pct": round(loguniform(rng, 0.012, 0.050), 5),
                 "pullback_pct": round(loguniform(rng, 0.003, 0.025), 5)}
        table = f"spike_w{W}"
    hs, hl = pick_hours(rng, "hours_focus")
    f = {"avg_1h": str(rng.choice(["above", "above", "above", "any"])),
         "avg_4h": str(rng.choice(["above", "any", "below"])),
         "trend_5m": str(rng.choice(["up", "any", "down"])),
         "trend_15m": str(rng.choice(["up", "up", "any"])),
         "hour_start": hs, "hour_len": hl,
         "spread_cap_pct": float(rng.choice([0.03, 0.06, 0.10, 0.20, 0.50, 1.0])),
         "cooldown_min": int(rng.choice(COOLDOWNS))}
    x = {"goal": round(loguniform(rng, 0.025, 0.090), 5),
         "stop": round(loguniform(rng, 0.004, 0.022), 5),
         "hold_min": int(rng.choice([120, 180, 240, 360, 480, 720, 1080, 1440]))}
    return {"table": table, "entry": entry, "filters": f, "exit": x}


def load_search_anchors():
    out = []
    for p in sorted(TMP.glob("f1_*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for key in ("top_progress", "top_rank", "top_double"):
            for r in d.get(key, [])[:12]:
                s = r.get("setting", {})
                if "table" in s:
                    out.append(s)
    return out


def generate_search1(n, seed, focus=False):
    rng = np.random.default_rng(seed)
    anchors = load_anchor_settings()
    search_anchors = load_search_anchors()
    settings = []
    if focus:
        # hill-climb around previous $100k leaders: top progress, top passes, top doubles
        pool = search_anchors if search_anchors else anchors
        # keep a broad leader pool, then mutate each many times
        n_mut = int(n * 0.92); n_tr = n - n_mut
        for _ in range(n_mut):
            a = pool[int(rng.integers(0, len(pool)))]
            settings.append(mutate(a, rng))
        for _ in range(n_tr):
            settings.append(rand_ladder_trend(rng))
        out = []; seen = set()
        for s in settings:
            k = sig_of(s) + "|" + s["table"]
            if k not in seen:
                seen.add(k); out.append(s)
        return out
    for s in anchors:
        ss = {"table": s["table"], "entry": s["entry"], "filters": s["filters"], "exit": s["exit"]}
        ss["name"] = s["name"]; settings.append(ss)
    # mixture: 20% wide, 25% ladder momentum, 20% ladder spike, 10% continuation,
    # 25% mutations around live/winners and prior search leaders
    n_wide = int(n * 0.20); n_lm = int(n * 0.25); n_ls = int(n * 0.20); n_tr = int(n * 0.10)
    n_mut = n - n_wide - n_lm - n_ls - n_tr
    for _ in range(n_wide):
        settings.append(rand_wide(rng))
    for _ in range(n_lm):
        settings.append(rand_ladder_mom(rng))
    for _ in range(n_ls):
        settings.append(rand_ladder_spike(rng))
    for _ in range(n_tr):
        settings.append(rand_ladder_trend(rng))
    mut_pool = anchors + search_anchors * 3
    for _ in range(n_mut):
        a = mut_pool[int(rng.integers(0, len(mut_pool)))]
        settings.append(mutate(a, rng))
    # dedupe
    out = []; seen = set()
    for s in settings:
        k = sig_of(s)
        if k not in seen:
            seen.add(k); out.append(s)
    return out


def generate_focus2(n, seed):
    rng = np.random.default_rng(seed)
    anchors = load_anchor_settings()
    by_name = {a["name"]: a for a in anchors}
    live = by_name["live_rank1"]; edge = by_name["edge_1334"]
    settings = []
    for a in (live, edge):
        for s in anchors:
            if s["name"] == a["name"]:
                continue
        # exact anchor
        settings.append({"table": a["table"], "entry": a["entry"],
                         "filters": a["filters"], "exit": a["exit"], "name": a["name"]})
    # focused local random around both + a few other momentum kept settings
    bases = [live, edge] + [a for a in anchors if a["name"] in ("neigh_5697", "neigh_2357", "neigh_2638", "neigh_3810")]
    for _ in range(n):
        base = bases[int(rng.integers(0, len(bases)))]
        s = json.loads(json.dumps(base))
        s["entry"]["threshold"] = round(float(np.clip(
            base["entry"]["threshold"] * loguniform(rng, 0.75, 1.30), 0.008, 0.05)), 5)
        # keep 24m mostly, sometimes 12/60
        r = rng.random()
        if r < 0.12:
            s["entry"]["window"] = 12
        elif r < 0.22:
            s["entry"]["window"] = 60
        else:
            s["entry"]["window"] = 24 if base["entry"]["window"] not in (12, 60) else base["entry"]["window"]
        s["table"] = f"mom_w{s['entry']['window']}"
        s["filters"]["avg_1h"] = "above"
        s["filters"]["avg_4h"] = str(rng.choice(["any", "any", "above", "below"]))
        s["filters"]["trend_5m"] = str(rng.choice(["down", "down", "any", "up"]))
        s["filters"]["trend_15m"] = str(rng.choice(["any", "up", "down"]))
        blocks = [(9, 12), (12, 9), (7, 12), (13, 8), (16, 12), (18, 12), (0, 24)]
        hs, hl = blocks[int(rng.integers(0, len(blocks)))]
        s["filters"]["hour_start"] = hs; s["filters"]["hour_len"] = hl
        s["filters"]["spread_cap_pct"] = float(rng.choice([0.2, 0.5, 1.0, 2.5, 2.5]))
        s["filters"]["cooldown_min"] = int(rng.choice([0, 5, 10, 15, 20, 30, 45, 60, 90, 120]))
        s["exit"]["goal"] = round(float(np.clip(base["exit"]["goal"] * loguniform(rng, 0.75, 1.30), 0.015, 0.07)), 5)
        s["exit"]["stop"] = round(float(np.clip(base["exit"]["stop"] * loguniform(rng, 0.70, 1.25), 0.012, 0.045)), 5)
        s["exit"]["hold_min"] = int(rng.choice([360, 480, 720, 806, 1000, 1127, 1440, 1800]))
        settings.append(s)
    out = []; seen = set()
    for s in settings:
        k = sig_of(s) + "|" + s["table"]
        if k not in seen:
            seen.add(k); out.append(s)
    return out


def evaluate_grouped(settings, ctx, man, tier_P, starts, label="", progress=1000):
    """Evaluate settings grouped by table so one table array is loaded at a time."""
    groups = {}
    for i, s in enumerate(settings):
        groups.setdefault(s["table"], []).append((i, s))
    results = [None] * len(settings)
    done = 0; t0 = time.time()
    for tname, items in groups.items():
        meta = man["tables"].get(tname)
        if not meta or not meta.get("rows"):
            for i, s in items:
                results[i] = {"starts": len(starts), "passes": 0, "median_days": None,
                              "doubles": 0, "median_days_double": None, "trades": 0,
                              "floor_hits": 0, "no_target": len(starts), "mean_net_pct": 0.0,
                              "max_funded_progress_pct": 0.0}
            continue
        tab = np.load(meta["path"])
        for i, s in items:
            tr = simulate_trades(tab, s, ctx)
            results[i] = eval_starts(tr, ctx["depth_arr"], tier_P, starts)
        del tab
        done += len(items)
        print(f"  {label} table {tname}: {len(items)} settings; {done}/{len(settings)} ({time.time()-t0:.1f}s)", flush=True)
    return results


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8")


def cmd_search1(args):
    man, ctx = load_ctx()
    settings = generate_search1(args.n, args.seed, focus=getattr(args, "focus", False))
    starts = starts_for(ctx["N"], 2, 0)
    print(f"search1 n={len(settings)} starts={len(starts)} tier=$100k", flush=True)
    res = evaluate_grouped(settings, ctx, man, 100000.0, starts, label="search1")
    records = []
    for s, r in zip(settings, res):
        rr = {"setting": s, "desc": desc(s), **r}
        records.append(rr)
    by_rank = sorted(records, key=lambda x: row_rank_key(x, 100000.0, len(starts)))
    by_double = sorted(records, key=lambda x: row_rank_key(x, 100000.0, len(starts)))
    by_progress = sorted(records, key=lambda x: row_rank_key(x, 100000.0, len(starts)))
    n_double = sum(1 for x in records if x["doubles"] > 0)
    top_double = by_double[:60] if n_double else []
    out = {"tag": args.tag, "n": len(settings), "seed": args.seed, "starts": len(starts),
           "tier": "t100k", "n_with_double": n_double,
           "top_rank": by_rank[:80], "top_double": top_double,
           "top_progress": by_progress[:80],
           "double_max": by_double[0]["doubles"] if records else 0,
           "pass_max": by_rank[0]["passes"] if records else 0,
           "progress_max_pct": by_progress[0]["max_funded_progress_pct"] if records else 0.0}
    path = TMP / f"f1_{args.tag}.json"
    write_json(path, out)
    print(f"search1 done: doubles>0={n_double}; max double={out['double_max']}; "
          f"max pass={out['pass_max']}; max funded progress={out['progress_max_pct']}%; saved {path}", flush=True)
    for r in by_double[:8]:
        print(f"  DBL {r['doubles']} pass={r['passes']} med={r['median_days']} prog={r['max_funded_progress_pct']}% {desc(r['setting'])}", flush=True)
    for r in by_progress[:5]:
        print(f"  PROG {r['max_funded_progress_pct']}% pass={r['passes']} dbl={r['doubles']} {desc(r['setting'])}", flush=True)


def cmd_focus2(args):
    man, ctx = load_ctx()
    settings = generate_focus2(args.n, args.seed)
    starts67 = starts_for(ctx["N"], 2, 0)
    starts134 = starts_for(ctx["N"], 1, 0)
    print(f"focus2 n={len(settings)} starts67={len(starts67)} starts134={len(starts134)} tier=$1k", flush=True)
    res134 = evaluate_grouped(settings, ctx, man, 1000.0, starts134, label="f2-134")
    res67 = evaluate_grouped(settings, ctx, man, 1000.0, starts67, label="f2-67")
    records = []
    for s, r134, r67 in zip(settings, res134, res67):
        rr = {"setting": s, "desc": desc(s), "t1k_134": r134, "t1k_67": r67}
        records.append(rr)
    by134 = sorted(records, key=lambda x: row_rank_key(x, 1000.0, len(starts134)))
    by67 = sorted(records, key=lambda x: row_rank_key(x, 1000.0, len(starts67)))
    byd134 = sorted(records, key=lambda x: row_rank_key(x, 1000.0, len(starts134)))
    byd67 = sorted(records, key=lambda x: row_rank_key(x, 1000.0, len(starts67)))
    out = {"tag": args.tag, "n": len(settings), "seed": args.seed,
           "starts67": len(starts67), "starts134": len(starts134),
           "top_134": by134[:100], "top_67": by67[:60],
           "top_double_134": byd134[:60], "top_double_67": byd67[:40],
           "max_double_134": byd134[0]["t1k_134"]["doubles"] if records else 0,
           "max_double_67": byd67[0]["t1k_67"]["doubles"] if records else 0}
    path = TMP / f"f2_{args.tag}.json"
    write_json(path, out)
    print(f"focus2 done; saved {path}; max_double_134={out['max_double_134']} max_double_67={out['max_double_67']}", flush=True)
    for r in by134[:8]:
        x = r["t1k_134"]
        print(f"  134 {x['passes']}/{x['starts']} med={x['median_days']} dbl={x['doubles']} | "
              f"67 {r['t1k_67']['passes']}/{r['t1k_67']['starts']} dbl={r['t1k_67']['doubles']} {desc(r['setting'])}", flush=True)
    for r in byd134[:5]:
        x = r["t1k_134"]
        print(f"  DBL134 {x['doubles']} pass={x['passes']} med={x['median_days']} {desc(r['setting'])}", flush=True)


def cmd_finalize(_args):
    man, ctx = load_ctx()
    prior = json.loads(PRIOR_JSON.read_text(encoding="utf-8"))
    cand = {}
    def add(s, name=None, source="prior"):
        s2 = {"table": s["table"], "entry": s["entry"], "filters": s["filters"], "exit": s["exit"]}
        k = sig_of(s2) + "|" + s2["table"]
        if k not in cand:
            cand[k] = {**s2, "name": name or f"cand_{len(cand)}", "source": source}
        elif name and cand[k]["name"].startswith("cand_"):
            cand[k]["name"] = name
    for r in prior["results"]:
        add(r["setting"], name=r["name"], source="prior")
    f1_summaries = []
    for p in sorted(TMP.glob("f1_*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        f1_summaries.append({"tag": d.get("tag"), "n": d.get("n"), "seed": d.get("seed"),
                             "starts": d.get("starts"), "n_with_double": d.get("n_with_double"),
                             "double_max": d.get("double_max"), "pass_max": d.get("pass_max"),
                             "progress_max_pct": d.get("progress_max_pct")})
        for r in d.get("top_rank", [])[:50]:
            add(r["setting"], source=f"f1:{d['tag']}")
        for r in d.get("top_double", [])[:50]:
            add(r["setting"], source=f"f1:{d['tag']}")
        for r in d.get("top_progress", [])[:30]:
            add(r["setting"], source=f"f1:{d['tag']}")
    f2_summaries = []
    for p in sorted(TMP.glob("f2_*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        f2_summaries.append({"tag": d.get("tag"), "n": d.get("n"), "seed": d.get("seed"),
                             "starts134": d.get("starts134"), "starts67": d.get("starts67"),
                             "max_double_134": d.get("max_double_134"),
                             "max_double_67": d.get("max_double_67")})
        for key in ("top_134", "top_double_134"):
            for r in d.get(key, [])[:40]:
                add(r["setting"], source=f"f2:{d['tag']}")
        for r in d.get("top_67", [])[:25]:
            add(r["setting"], source=f"f2:{d['tag']}")
        for r in d.get("top_double_67", [])[:20]:
            add(r["setting"], source=f"f2:{d['tag']}")
    # ensure known baselines are present
    for a in load_anchor_settings():
        add(a, name=a["name"], source="prior")
    settings = list(cand.values())
    print(f"finalize candidates={len(settings)}", flush=True)
    starts67 = starts_for(ctx["N"], 2, 0)
    starts134 = starts_for(ctx["N"], 1, 0)
    # all tiers, official 67-start shape
    tier_results = {}
    for key, label, P in TIERS:
        res = evaluate_grouped(settings, ctx, man, P, starts67, label=f"fin-{key}")
        rows = []
        for s, r in zip(settings, res):
            rows.append({"name": s["name"], "source": s["source"],
                         "desc": desc(s), "setting": {k: s[k] for k in ("table", "entry", "filters", "exit")},
                         "goal": s["exit"]["goal"], "stop": s["exit"]["stop"],
                         "hold_min": s["exit"]["hold_min"],
                         "hour_start": s["filters"].get("hour_start", 0),
                         "hour_len": s["filters"].get("hour_len", 24),
                         "cooldown_min": s["filters"].get("cooldown_min", 0),
                         **r})
        rows.sort(key=lambda x: row_rank_key(x, P, len(starts67)))
        tier_results[key] = rows
        doubles = sorted([r for r in rows if r["doubles"] > 0],
                         key=lambda x: row_rank_key(x, P, len(starts67)))
        print(f"  {key}: top pass={rows[0]['passes']} dbl_settings={len(doubles)} max_dbl={max([r['doubles'] for r in rows] or [0])}", flush=True)
    # focus2 expanded 134 starts at $1k for all final candidates
    res134 = evaluate_grouped(settings, ctx, man, 1000.0, starts134, label="fin-t1k-134")
    rows135 = []
    for s, r in zip(settings, res134):
        rows135.append({"name": s["name"], "source": s["source"], "desc": desc(s),
                        "setting": {k: s[k] for k in ("table", "entry", "filters", "exit")},
                        "goal": s["exit"]["goal"], "stop": s["exit"]["stop"],
                        "hold_min": s["exit"]["hold_min"],
                        "hour_start": s["filters"].get("hour_start", 0),
                        "hour_len": s["filters"].get("hour_len", 24),
                        "cooldown_min": s["filters"].get("cooldown_min", 0),
                        **r})
    rows135.sort(key=lambda x: row_rank_key(x, 1000.0, len(starts134)))
    # find named baseline positions
    def find(rows, name):
        for i, r in enumerate(rows, 1):
            if r["name"] == name:
                return i, r
        return None, None
    doc = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "paper_only": True, "live_rule_changed": False,
        "window": {"start_utc": c54.iso(c54.T0), "end_utc": c54.iso(ctx["t_end"]),
                   "minutes": ctx["N"], "coins": len(ctx["coins"])},
        "cost": {"round_trip_pct": 0.08, "commission": 0.0},
        "shapes": {"starts67": len(starts67), "starts134": len(starts134),
                   "notional": "min(tier, median hourly turnover / 12)",
                   "contest": "+12% before -3% floor",
                   "funded_double": "+24% of principal before -3% floor, net paycheck 9.6% of principal"},
        "candidate_count": len(settings),
        "f1_summaries": f1_summaries,
        "f2_summaries": f2_summaries,
        "tier_rank_67": tier_results,
        "t1k_rank_134": rows135,
        "baselines": {},
    }
    for key in ("t1k", "t10k", "t25k", "t100k"):
        rows = tier_results[key]
        ds = sorted([r for r in rows if r["doubles"] > 0],
                    key=lambda x: row_rank_key(x, P_BY_KEY[key], len(starts67)))
        doc[f"best_double_{key}"] = ds[0] if ds else None
    # robustness of best $100k double settings on the wider 134-start grid
    double100 = sorted([r for r in tier_results["t100k"] if r["doubles"] > 0],
                       key=lambda x: row_rank_key(x, 100000.0, len(starts67)))[:8]
    t100k_double_134 = []
    if double100:
        dsettings = []
        for r in double100:
            st = r["setting"]
            dsettings.append({"table": st["table"], "entry": st["entry"],
                              "filters": st["filters"], "exit": st["exit"]})
        extra_res = evaluate_grouped(dsettings, ctx, man, 100000.0, starts134, label="fin-t100k-dbl-134")
        for r, er in zip(double100, extra_res):
            t100k_double_134.append({"name": r["name"], "desc": r["desc"],
                                     "passes_67": r["passes"], "doubles_67": r["doubles"],
                                     "median_days_67": r["median_days"],
                                     "passes_134": er["passes"], "doubles_134": er["doubles"],
                                     "median_days_134": er["median_days"]})
        doc["t100k_double_134"] = t100k_double_134
    for key in ("t1k", "t10k", "t25k", "t100k"):
        idx, row = find(tier_results[key], "live_rank1")
        idxe, rowe = find(tier_results[key], "edge_1334")
        doc["baselines"][key] = {"live_rank1": {"rank": idx, **row} if row else None,
                                 "edge_1334": {"rank": idxe, **rowe} if rowe else None}
    idx, row = find(rows135, "live_rank1"); doc["baselines"]["t1k_134_live_rank1"] = {"rank": idx, **row} if row else None
    idx, row = find(rows135, "edge_1334"); doc["baselines"]["t1k_134_edge_1334"] = {"rank": idx, **row} if row else None
    write_json(OUT_JSON, doc)

    L = []
    A = L.append
    A("# Contest ladder search — 2026-12-25")
    A("")
    A("Paper test only. No live setting, config, cache, bot or book was changed.")
    A("")
    A(f"Data: {len(ctx['coins'])} usable contest coins; {c54.iso(c54.T0)} -> {c54.iso(ctx['t_end'])} UTC "
      f"({ctx['N']:,} minutes). Cost 0.08% round trip, no commission. Honest 1-minute exits: "
      "stop fills min(open, stop line), goal fills max(open, goal line), stop wins a same-minute tie. "
      "One position at a time; notional min(tier size, median hourly turnover / 12).")
    A("")
    A("Contest pass: +12% before -3% floor. Double pass: contest pass, then funded account reaches "
      "+24% of principal before -3% funded floor; net paycheck is 12% x 80% = 9.6% of principal.")
    A("")
    A("## Search batches")
    A("")
    A("| Batch | Settings | Seed | Starts | With double pass | Max passes | Max funded progress |")
    A("|---|---:|---:|---:|---:|---:|---:|")
    for q in f1_summaries:
        A(f"| {q['tag']} | {q['n']} | {q['seed']} | {q['starts']} | {q['n_with_double']} | "
          f"{q['pass_max']} | {q['progress_max_pct']}% |")
    for q in f2_summaries:
        A(f"| focus2:{q['tag']} | {q['n']} | {q['seed']} | {q['starts134']} (1k) / {q['starts67']} | "
          f"max double {q['max_double_134']} (134) / {q['max_double_67']} (67) | - | - |")
    A("")
    A(f"Search batches total: {sum(q['n'] for q in f1_summaries)} $100k settings plus "
      f"{sum(q['n'] for q in f2_summaries)} $1k nearby settings; final evaluated pool: {len(settings)} unique settings.")
    A("")
    A("## Rankings by tier (67 starts every 2 days)")
    A("")
    for key, label, P in TIERS:
        rows = tier_results[key]
        doubles = sorted([r for r in rows if r["doubles"] > 0],
                         key=lambda x: row_rank_key(x, P, len(starts67)))
        A(f"### {label}")
        A("")
        if doubles:
            A(f"Settings with at least one double pass in the evaluated pool: **{len(doubles)}**; "
              f"best double-pass count: **{doubles[0]['doubles']}** ({doubles[0]['name']}: "
              f"{doubles[0]['passes']}/{doubles[0]['starts']} passes; {desc(doubles[0]['setting'])}).")
        else:
            A("**No setting in the evaluated pool had a double pass at this tier.**")
        A("")
        rank_of = {id(r): i for i, r in enumerate(rows, 1)}
        A("| Rank | Setting | Passes / starts | Median days | Double passes | Goal | Stop | Hold | Hours | Cooldown |")
        A("|---:|---|---:|---:|---:|---:|---:|---:|---|---:|")
        show = rows[:15]
        # also make sure baselines and best double rows are visible
        extras = []
        for nm in ("live_rank1", "edge_1334"):
            _, r = find(rows, nm)
            if r and r not in show:
                extras.append(r)
        for r in doubles[:5]:
            if r not in show and not any(x is r for x in extras):
                extras.append(r)
        def fmt_row(r):
            hl = int(r["hour_len"])
            hrs = "all" if hl >= 24 else f"{int(r['hour_start']):02d}-{(int(r['hour_start'])+hl)%24:02d}"
            return (f"| {rank_of[id(r)]} | {r['name']} — {short_entry(r['setting'])}; {short_filters(r['setting'])} | "
                    f"{r['passes']}/{r['starts']} | {r['median_days'] if r['median_days'] is not None else '-'} | "
                    f"{r['doubles']} | +{r['goal']*100:.2f}% | -{r['stop']*100:.2f}% | {r['hold_min']}m | {hrs} | {r['cooldown_min']}m |")
        for r in show:
            A(fmt_row(r))
        if extras:
            A("")
            A("Other rows of interest:")
            A("")
            A("| Rank | Setting | Passes / starts | Median days | Double passes | Goal | Stop | Hold | Hours | Cooldown |")
            A("|---:|---|---:|---:|---:|---:|---:|---:|---|---:|")
            for r in extras:
                A(fmt_row(r))
        A("")
    A("## Focus 2 — $1,000 re-check with more starts (134 starts, every 1 day)")
    A("")
    A("The window has 134 complete UTC days, so every-1-day starts give 134 starts (double the 67-start grid).")
    A("")
    rank135 = {id(r): i for i, r in enumerate(rows135, 1)}
    show135 = rows135[:20]
    for nm in ("live_rank1", "edge_1334"):
        _, r = find(rows135, nm)
        if r and r not in show135:
            show135.append(r)
    A("| Rank | Setting | Passes / 134 | Median days | Double passes | 67-start passes | 67-start doubles | Goal | Stop | Hold | Hours | Cooldown |")
    A("|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|")
    for r in show135:
        key = sig_of(r["setting"]) + "|" + r["setting"]["table"]
        r67 = next((x for x in tier_results["t1k"] if sig_of(x["setting"]) + "|" + x["setting"]["table"] == key), None)
        hl = int(r["hour_len"])
        hrs = "all" if hl >= 24 else f"{int(r['hour_start']):02d}-{(int(r['hour_start'])+hl)%24:02d}"
        A(f"| {rank135[id(r)]} | {r['name']} — {short_entry(r['setting'])}; {short_filters(r['setting'])} | "
          f"{r['passes']}/{r['starts']} | {r['median_days'] if r['median_days'] is not None else '-'} | "
          f"{r['doubles']} | {r67['passes'] if r67 else '-'}/67 | {r67['doubles'] if r67 else '-'} | "
          f"+{r['goal']*100:.2f}% | -{r['stop']*100:.2f}% | {r['hold_min']}m | {hrs} | {r['cooldown_min']}m |")
    A("")
    bestd = max(rows135, key=lambda r: (r["doubles"], r["passes"]))
    A(f"At 134 starts, the highest double-pass count in the evaluated pool is **{bestd['doubles']}** "
      f"({bestd['name']}: {bestd['passes']}/134 passes, median {bestd['median_days']}d, {bestd['doubles']} double passes; {desc(bestd['setting'])}). "
      f"The race leader by passes is {rows135[0]['name']} ({rows135[0]['passes']}/134, {rows135[0]['doubles']} double passes).")
    A("")
    for nm in ("live_rank1", "edge_1334"):
        idx, r = find(rows135, nm)
        if r:
            A(f"- 134-start rank for `{nm}`: **{idx}** — {r['passes']}/{r['starts']} passes, median "
              f"{r['median_days']}d, {r['doubles']} double passes.")
        r67 = next((x for x in tier_results["t1k"] if x["name"] == nm), None)
        if r67:
            A(f"- 67-start rank for `{nm}`: **{tier_results['t1k'].index(r67)+1}** — "
              f"{r67['passes']}/67 passes, median {r67['median_days']}d, {r67['doubles']} double passes.")
    A("")
    if t100k_double_134:
        A("## $100,000 double-pass robustness on the wider 134-start grid")
        A("")
        A("| Setting | 67 passes | 67 doubles | 67 median days | 134 passes | 134 doubles | 134 median days |")
        A("|---|---:|---:|---:|---:|---:|---:|")
        for q in t100k_double_134:
            A(f"| {q['name']} — {q['desc']} | {q['passes_67']}/67 | {q['doubles_67']} | "
              f"{q['median_days_67']} | {q['passes_134']}/134 | {q['doubles_134']} | {q['median_days_134']} |")
        A("")
    A(f"Final evaluated candidate pool: {len(settings)} unique settings. Full JSON: `{OUT_JSON.name}`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"finalize done; wrote {OUT_JSON.name} and {OUT_MD.name}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("search1"); p1.add_argument("--n", type=int, default=4000)
    p1.add_argument("--seed", type=int, default=2026122501); p1.add_argument("--tag", default="a")
    p1.add_argument("--focus", action="store_true")
    p2 = sub.add_parser("focus2"); p2.add_argument("--n", type=int, default=2500)
    p2.add_argument("--seed", type=int, default=2026122502); p2.add_argument("--tag", default="a")
    sub.add_parser("finalize")
    args = ap.parse_args()
    if args.cmd == "search1":
        cmd_search1(args)
    elif args.cmd == "focus2":
        cmd_focus2(args)
    else:
        cmd_finalize(args)


if __name__ == "__main__":
    main()
