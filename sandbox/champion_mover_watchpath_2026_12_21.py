"""Champion mover vs racer thrust through Scout's watch-list path. Paper only.

New rule (Anthony's side):
  up champion mover: coin up >= t6 over the last 6 hours, then up >= t5 in
  one 5-minute bar -> add watch row at signal close -> wait for watch net
  to reach the push figure inside the console rotation window -> enter at
  the push price and push time.
  dip champion mover: mirror (down >= t6 over 6 hours, then down >= t5 in
  one 5-minute bar).
  racer side: +2.5% over 24 minutes with a green 5m bar (5m tape version of
  the live 1-minute racer thrust entry).

Grid:
  6-hour move: 1.0, 2.0, 3.0% (up and dip)
  5-minute move: 0.05, 0.25, 0.5% (up and dip)
  exits: racer active exits (goal 0.8%, stop 5%, hold 720m) vs fixed
         goal 2/3%, stop 1.5%, hold 60/120m.

Windows: tune 2026-01-01..2026-06-30 UTC; test 2026-07-01..2026-12-16 UTC.
Cost: contest 0.08% round trip. Size: same $1,000 for both sides.
Shuffle: 20 day-block shuffles (whole UTC days permuted inside tune and
inside test, stitched at previous close), fixed selected setting.
Selection: per coin and family (up, dip, racer), pick best tune setting
among the threshold x exit grid (tune trades >=10, fallback >=1), then
report test against its 20-shuffle test maximum. Survivor gates:
tune net > 0, test net > 0, test net > shuffle max.

Coins tested: all 54 contest coins from config.py that have enough 5m
history in both halves (>=60% of tune 5m bars and >=40% of test 5m bars).
The 12 pinned-5m-only coins lack Jan-Apr and half of May in the tune half
and are dropped and named in the report.

Paper only. No live config change. sent:false, phone_push:false.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
LIVE = Path(r"C:/Users/birds/Workspace/kraken_scout")
for p in (str(HERE), str(LIVE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import family_relatives_2026_12_21 as fr  # noqa: E402
import anthony_manual_rule_variant2_2026_12_21 as v2  # noqa: E402
import push_rule as pr  # noqa: E402

OUT_JSON = HERE / "champion_mover_watchpath_2026_12_21.json"
OUT_MD = HERE / "champion_mover_watchpath_2026_12_21.md"
PROOF_LOG = HERE / "champion_mover_watchpath_proof_2026_12_21.log"
LOG_PATH = HERE / "logs" / "champion_mover_watchpath_2026_12_21.log"

STAKE = 1000.0
RT_FRAC = 0.0008                 # contest 0.08% round trip
N_SHUFFLES = 20
MIN_TUNE_TRADES = 10
T0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
TUNE_DAYS = 181
TEST_DAYS = 169
BPD = 288
N_TOTAL = (TUNE_DAYS + TEST_DAYS) * BPD
TB = TUNE_DAYS * BPD
T_END = T0 + (TUNE_DAYS + TEST_DAYS) * 86400

H6_LEVELS = [0.01, 0.02, 0.03]
M5_LEVELS = [0.0005, 0.0025, 0.005]
EXITS = {
    "racer_exits_g0.8_s5_h720": {"goal": 0.008, "stop": 0.05,
                                    "hold_min": 720, "label": "racer exits (goal 0.8%, stop 5%, hold 720m)"},
    "fixed_g2_s1.5_h60": {"goal": 0.02, "stop": 0.015, "hold_min": 60,
                          "label": "goal 2%, stop 1.5%, hold 60m"},
    "fixed_g2_s1.5_h120": {"goal": 0.02, "stop": 0.015, "hold_min": 120,
                           "label": "goal 2%, stop 1.5%, hold 120m"},
    "fixed_g3_s1.5_h60": {"goal": 0.03, "stop": 0.015, "hold_min": 60,
                          "label": "goal 3%, stop 1.5%, hold 60m"},
    "fixed_g3_s1.5_h120": {"goal": 0.03, "stop": 0.015, "hold_min": 120,
                           "label": "goal 3%, stop 1.5%, hold 120m"},
}
EXIT_KEYS = list(EXITS.keys())


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%SZ} {msg}"
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def contest_pairs():
    src = Path(r"C:/Users/birds/Workspace/kraken_scout/config.py").read_text(encoding="utf-8")
    m = re.search(r"trading_pairs:.*?=\s*field\(default_factory=lambda:\s*\[(.*?)\]\)", src, re.S)
    if not m:
        raise RuntimeError("could not read trading_pairs from config.py")
    return [p + "USD" for p in re.findall(r'"([A-Z0-9]+)/USD"', m.group(1))]


def entry_defs():
    out = {}
    for t6 in H6_LEVELS:
        for t5 in M5_LEVELS:
            out[f"up_t6_{t6*100:g}_t5_{t5*100:g}"] = {
                "key": f"up_t6_{t6*100:g}_t5_{t5*100:g}", "family": "up",
                "t6": t6, "t5": t5,
                "label": f"up {t6*100:g}% over 6h, then up {t5*100:g}% in 5m",
            }
    for t6 in H6_LEVELS:
        for t5 in M5_LEVELS:
            out[f"dip_t6_{t6*100:g}_t5_{t5*100:g}"] = {
                "key": f"dip_t6_{t6*100:g}_t5_{t5*100:g}", "family": "dip",
                "t6": t6, "t5": t5,
                "label": f"down {t6*100:g}% over 6h, then down {t5*100:g}% in 5m",
            }
    out["racer_thrust_2.5%_24m"] = {
        "key": "racer_thrust_2.5%_24m", "family": "racer",
        "mv": 0.025, "mins": 24,
        "label": "+2.5% over 24m with a green 5m bar (racer thrust entry)",
    }
    return out


ENTRY = entry_defs()
ENTRY_KEYS = list(ENTRY.keys())


def read_live_state():
    console = json.loads((LIVE / "console_state.json").read_text(encoding="utf-8"))
    account = json.loads((LIVE / "contest_account.json").read_text(encoding="utf-8"))
    tier = float(account.get("tier") or 0.0)
    return {
        "console": console,
        "account": account,
        "tier": tier,
        "push_usd": float(pr.push_usd(tier)),
        "contest_size": float(account.get("contest_size") or STAKE),
        "console_tier_label": console.get("tier"),
    }


def _std_ts():
    return T0 + np.arange(N_TOTAL, dtype=np.int64) * 300


def _empty_bars():
    ts = _std_ts()
    return {"TS": ts, "O": np.full(N_TOTAL, np.nan), "H": np.full(N_TOTAL, np.nan),
            "L": np.full(N_TOTAL, np.nan), "C": np.full(N_TOTAL, np.nan),
            "OK": np.zeros(N_TOTAL, dtype=bool)}


def _fill_bars(O, H, L, C, OK):
    """Forward/back fill missing bar prices so arrays stay finite."""
    idx = np.flatnonzero(OK)
    if len(idx) == 0:
        C[:] = 1.0
        O[:] = H[:] = L[:] = 1.0
        return
    # pandas ffill/bfill
    ser = pd.Series(C)
    C2 = ser.ffill().bfill().to_numpy(dtype=float)
    # keep real bars untouched; missing bars use prior close
    for arr, default in ((O, C2), (H, C2), (L, C2), (C, C2)):
        good = OK & np.isfinite(arr)
        arr[~good] = default[~good]
        # restore good
    # O/H/L/C already had real values; fill only missing
    return


def load_coin_bars(coin):
    """Return (bars5 dict on standard 100800 grid, source)."""
    if coin in set(v2.RACE_PAIRS) or coin in set(v2.CHEAP_CONTEST):
        b = fr.load_coin_data(coin)["5m"]
        ts = np.asarray(b["TS"], dtype=np.int64)
        if len(ts) != N_TOTAL or int(ts[0]) != T0:
            # align onto standard grid
            bars = _empty_bars()
            pos = ((ts - T0) // 300).astype(np.int64)
            ok = (pos >= 0) & (pos < N_TOTAL) & np.asarray(b["OK"], dtype=bool)
            p = pos[ok]
            for k in ("O", "H", "L", "C"):
                v = np.asarray(b[k], dtype=float)[ok]
                bars[k][p] = v
            bars["OK"][p] = True
            _fill_bars(bars["O"], bars["H"], bars["L"], bars["C"], bars["OK"])
            return bars, ("race_tape" if coin in set(v2.RACE_PAIRS) else "cheap_tape+db_1m")
        bars = {
            "TS": ts,
            "O": np.asarray(b["O"], dtype=float),
            "H": np.asarray(b["H"], dtype=float),
            "L": np.asarray(b["L"], dtype=float),
            "C": np.asarray(b["C"], dtype=float),
            "OK": np.asarray(b["OK"], dtype=bool),
        }
        _fill_bars(bars["O"], bars["H"], bars["L"], bars["C"], bars["OK"])
        return bars, ("race_tape" if coin in set(v2.RACE_PAIRS) else "cheap_tape+db_1m")
    # DB 5-minute coin
    con = sqlite3.connect(f"file:{(LIVE / 'ohlcv_cache.db').as_posix()}?mode=ro", uri=True)
    rows = con.execute(
        "select ts,open,high,low,close from ohlcv5m where pair=? and ts>=? and ts<? order by ts",
        (coin, T0, T_END)).fetchall()
    con.close()
    bars = _empty_bars()
    if rows:
        arr = np.asarray(rows, dtype=float)
        pos = ((arr[:, 0].astype(np.int64) - T0) // 300)
        ok = (pos >= 0) & (pos < N_TOTAL)
        p = pos[ok].astype(np.int64)
        for j, k in enumerate(("O", "H", "L", "C"), start=1):
            bars[k][p] = arr[ok, j]
        bars["OK"][p] = True
    _fill_bars(bars["O"], bars["H"], bars["L"], bars["C"], bars["OK"])
    return bars, "db_5m"


def load_pinned_coverage(coin):
    try:
        b = fr.load_gb_5m(coin)
        ts = np.asarray(b["TS"], dtype=np.int64)
        ok = np.asarray(b["OK"], dtype=bool)
        return int((ok & (ts >= T0) & (ts < T0 + TUNE_DAYS * 86400)).sum()), \
               int((ok & (ts >= T0 + TUNE_DAYS * 86400) & (ts < T_END)).sum())
    except Exception:
        return 0, 0


def select_universe():
    contest = contest_pairs()
    eligible = []
    dropped = []
    for coin in contest:
        tune_n = test_n = 0
        src = "none"
        try:
            b, src = load_coin_bars(coin)
            ts = b["TS"]; ok = b["OK"]
            tune_n = int((ok & (ts >= T0) & (ts < T0 + TUNE_DAYS * 86400)).sum())
            test_n = int((ok & (ts >= T0 + TUNE_DAYS * 86400) & (ts < T_END)).sum())
        except Exception:
            pass
        if tune_n == 0 and test_n == 0:
            src = "pinned_5m_only"
            tune_n, test_n = load_pinned_coverage(coin)
        total_t = TUNE_DAYS * BPD
        total_e = TEST_DAYS * BPD
        enough = (tune_n >= int(0.60 * total_t) and test_n >= int(0.40 * total_e))
        rec = {"coin": coin, "pair": coin[:-3] + "/USD", "source": src,
               "tune_bars": tune_n, "test_bars": test_n,
               "tune_pct": round(100.0 * tune_n / total_t, 1),
               "test_pct": round(100.0 * test_n / total_e, 1),
               "enough": bool(enough)}
        if enough:
            eligible.append(rec)
        else:
            dropped.append(rec)
    return contest, eligible, dropped


# Rotation window at each bar open timestamp: 4h Denver blocks, 60-180m.
_ROT_CACHE = None


def rot_window_min_by_idx():
    global _ROT_CACHE
    if _ROT_CACHE is not None:
        return _ROT_CACHE
    ts = _std_ts()
    dt = pd.to_datetime(ts, unit="s", utc=True).tz_convert("America/Denver")
    mins = (4 - (dt.hour.to_numpy() % 4)) * 60 - dt.minute.to_numpy()
    _ROT_CACHE = np.clip(mins, 60, 180).astype(float)
    return _ROT_CACHE


def signal_masks(bars, entry_keys=None):
    """Compute boolean signal masks on all bars for requested entries."""
    OK = bars["OK"]
    C = bars["C"]
    O = bars["O"]
    if entry_keys is None:
        entry_keys = ENTRY_KEYS
    need_up_dip = any(ENTRY[k]["family"] in ("up", "dip") for k in entry_keys)
    masks = {k: np.zeros(N_TOTAL, dtype=bool) for k in entry_keys}
    if need_up_dip:
        valid = np.zeros(N_TOTAL, dtype=bool)
        valid[72:] = (OK[72:] & OK[71:-1] & OK[:-72]
                      & np.isfinite(C[72:]) & np.isfinite(C[71:-1]) & np.isfinite(C[:-72])
                      & (C[:-72] > 0) & (C[71:-1] > 0))
        r6 = np.full(N_TOTAL, np.nan)
        r5 = np.full(N_TOTAL, np.nan)
        r6[72:] = C[72:] / C[:-72] - 1.0
        r5[72:] = C[72:] / C[71:-1] - 1.0
        for k in entry_keys:
            d = ENTRY[k]
            if d["family"] == "up":
                masks[k] = valid & (r6 >= d["t6"] - 1e-12) & (r5 >= d["t5"] - 1e-12)
            elif d["family"] == "dip":
                masks[k] = valid & (r6 <= -d["t6"] + 1e-12) & (r5 <= -d["t5"] + 1e-12)
    if any(ENTRY[k]["family"] == "racer" for k in entry_keys):
        valid = np.zeros(N_TOTAL, dtype=bool)
        # interpolate close 24m (4.8 bars) before current bar close:
        # 0.8 * C[i-5] + 0.2 * C[i-4]
        valid[5:] = (OK[5:] & OK[4:-1] & OK[:-5]
                     & np.isfinite(C[5:]) & np.isfinite(C[4:-1]) & np.isfinite(C[:-5])
                     & (C[4:-1] > 0) & (C[:-5] > 0))
        base = np.full(N_TOTAL, np.nan)
        base[5:] = 0.8 * C[:-5] + 0.2 * C[4:-1]
        r24 = np.full(N_TOTAL, np.nan)
        r24[5:] = C[5:] / base[5:] - 1.0
        green = C > O
        for k in entry_keys:
            if ENTRY[k]["family"] == "racer":
                masks[k] = valid & green & (r24 >= ENTRY[k]["mv"] - 1e-12)
    return masks


def prep_entry(bars, entry_key, lo, hi, push_frac, masks=None):
    """Precompute first watch-list push for every signal bar in [lo, hi)."""
    if masks is None:
        masks = signal_masks(bars, [entry_key])
    mask = masks[entry_key]
    s = np.flatnonzero(mask[lo:hi]).astype(np.int64) + lo
    if len(s) == 0:
        return {"sig": s, "push_idx": np.empty(0, dtype=np.int64),
                "push_px": np.empty(0, dtype=float),
                "push_off": np.empty(0, dtype=float),
                "wait_end": np.empty(0, dtype=np.int64)}
    O = bars["O"]; H = bars["H"]; C = bars["C"]; OK = bars["OK"]
    TS = bars["TS"]
    rot = rot_window_min_by_idx()
    add_bar = s + 1
    add_bar_safe = np.minimum(add_bar, N_TOTAL - 1)
    # window at add_ts = TS[s] + 300 = TS[add_bar] (bar open)
    win_min = rot[add_bar_safe]
    wait_bars = np.maximum(1, np.rint(win_min / 5.0).astype(np.int64))
    wait_end = np.minimum(add_bar + wait_bars, hi)
    level = C[s] * (1.0 + push_frac)
    push_idx = np.full(len(s), -1, dtype=np.int64)
    push_px = np.full(len(s), np.nan, dtype=float)
    push_off = np.zeros(len(s), dtype=float)
    max_wait = int(wait_bars.max()) if len(wait_bars) else 0
    for d in range(1, max_wait + 1):
        k = s + d
        valid = ((push_idx < 0) & (add_bar < wait_end) & (k < wait_end) & (k < hi))
        idx = np.flatnonzero(valid)
        if not len(idx):
            continue
        kk = k[idx]
        ok = OK[kk]
        hh = H[kk]
        hit = ok & np.isfinite(hh) & (hh >= level[idx])
        if not np.any(hit):
            continue
        j = idx[hit]
        kj = k[j]
        lv = level[j]
        O_k = O[kj]; H_k = H[kj]
        px = np.where(O_k >= lv, O_k, lv)
        denom = H_k - O_k
        frac = np.where((O_k >= lv) | (denom <= 0), 0.0,
                        (lv - O_k) / np.where(denom > 0, denom, 1.0))
        off = np.clip(frac * 300.0, 0.0, 300.0)
        push_idx[j] = kj
        push_px[j] = px
        push_off[j] = off
    return {"sig": s, "push_idx": push_idx, "push_px": push_px,
            "push_off": push_off, "wait_end": wait_end}


def _exit_one(O, H, L, C, k, entry, exit_spec, hi):
    """Return (exit_idx, exit_px, why) after push bar k, clipped to hi."""
    hold_bars = max(1, int(round(exit_spec["hold_min"] / 5.0)))
    start = k + 1
    end = min(start + hold_bars, hi)
    if start >= end:
        return None
    stop = float(exit_spec["stop"])
    goal = float(exit_spec["goal"])
    stop_px = entry * (1.0 - stop)
    goal_px = entry * (1.0 + goal) if goal is not None else None
    lo_arr = L[start:end]
    hi_arr = H[start:end]
    stop_hit = lo_arr <= stop_px
    if stop_hit.any():
        si = int(stop_hit.argmax())
    else:
        si = len(lo_arr)
    gi = len(lo_arr)
    if goal_px is not None:
        goal_hit = hi_arr >= goal_px
        if goal_hit.any():
            gi = int(goal_hit.argmax())
    if si < len(lo_arr) and si <= gi:
        j = start + si
        px = min(float(O[j]), stop_px)
        return j, px, "stop"
    if gi < len(lo_arr):
        j = start + gi
        px = max(float(O[j]), goal_px)
        return j, px, "goal"
    j = end - 1
    return j, float(C[j]), "hold"


def run_exit(bars, prep, exit_key, hi, collect=False):
    """Run one watch-list exit variant over precomputed pushes."""
    ex = EXITS[exit_key]
    O = bars["O"]; H = bars["H"]; L = bars["L"]; C = bars["C"]; TS = bars["TS"]
    sig = prep["sig"]; push_idx = prep["push_idx"]; push_px = prep["push_px"]
    wait_end = prep["wait_end"]
    active = -1
    n = 0
    wins = 0
    net_sum = 0.0
    why_counts = {"stop": 0, "goal": 0, "hold": 0}
    monthly = {}
    trades = [] if collect else None
    for m in range(len(sig)):
        s = int(sig[m])
        add_bar = s + 1
        if add_bar <= active:
            continue
        k = int(push_idx[m])
        if k < 0:
            active = max(active, int(wait_end[m]) - 1)
            continue
        if k + 1 >= hi:
            active = max(active, k)
            continue
        entry = float(push_px[m])
        if not np.isfinite(entry) or entry <= 0:
            active = max(active, int(wait_end[m]) - 1)
            continue
        out = _exit_one(O, H, L, C, k, entry, ex, hi)
        if out is None:
            active = max(active, k)
            continue
        j, exit_px, why = out
        net = STAKE * (exit_px / entry - 1.0 - RT_FRAC)
        n += 1
        if net > 0:
            wins += 1
        net_sum += net
        why_counts[why] = why_counts.get(why, 0) + 1
        active = max(active, j)
        if collect:
            push_ts = int(TS[k]) + int(round(float(prep["push_off"][m])))
            month = datetime.fromtimestamp(push_ts, timezone.utc).strftime("%Y-%m")
            trades.append({
                "signal_idx": s, "signal_ts": int(TS[s]),
                "signal_iso": datetime.fromtimestamp(int(TS[s]), timezone.utc).isoformat(timespec="seconds"),
                "push_idx": k, "push_ts": push_ts,
                "push_iso": datetime.fromtimestamp(push_ts, timezone.utc).isoformat(timespec="seconds"),
                "push_px": round(entry, 8), "watch_entry": round(float(C[s]), 8),
                "exit_idx": j, "exit_ts": int(TS[j]),
                "exit_iso": datetime.fromtimestamp(int(TS[j]), timezone.utc).isoformat(timespec="seconds"),
                "exit_px": round(float(exit_px), 8), "why": why,
                "net": round(float(net), 4), "month": month,
            })
            md = monthly.setdefault(month, {"n": 0, "net": 0.0, "wins": 0})
            md["n"] += 1; md["net"] += float(net); md["wins"] += int(net > 0)
    return {"n": int(n), "wins": int(wins), "net": round(float(net_sum), 2),
            "why": why_counts, "monthly": monthly,
            "win_rate": round(wins / n, 4) if n else None,
            "trades": trades}


def eval_setting(bars, entry_key, exit_key, lo, hi, push_frac, masks=None,
                 prep=None, collect=False):
    if prep is None:
        prep = prep_entry(bars, entry_key, lo, hi, push_frac, masks=masks)
    return run_exit(bars, prep, exit_key, hi, collect=collect)


def choose_tune(grid, entry_keys, exit_keys):
    """Select best setting on tune net: tune n>=10, fallback n>=1, then all."""
    cands = [(e, x) for e in entry_keys for x in exit_keys]
    def pick(min_n):
        viable = [(e, x) for e, x in cands if grid[(e, x)]["tune"]["n"] >= min_n]
        if not viable:
            return None
        pos = [(e, x) for e, x in viable if grid[(e, x)]["tune"]["net"] > 0]
        pool = pos if pos else viable
        return max(pool, key=lambda ex: (grid[ex]["tune"]["net"],
                                          grid[ex]["tune"]["n"],
                                          -ENTRY_KEYS.index(ex[0]),
                                          -EXIT_KEYS.index(ex[1])))
    return pick(MIN_TUNE_TRADES) or pick(1) or pick(0)


def shuffle_test_nets(bars, settings, push_frac, coin_idx, n_shuffles):
    """20 day-block shuffles; test net for each selected setting."""
    out = {fam: [] for fam, _e, _x in settings}
    # settings: list of (family, entry_key, exit_key)
    for rep in range(n_shuffles):
        rng = np.random.default_rng(20261221 + 100003 * int(coin_idx) + 97 * rep)
        sb = fr.shuffle_bars(bars, rng, BPD)
        masks = signal_masks(sb, list({e for _, e, _ in settings}))
        preps = {}
        for fam, e, x in settings:
            if e not in preps:
                preps[e] = prep_entry(sb, e, TB, N_TOTAL, push_frac, masks=masks)
            r = run_exit(sb, preps[e], x, N_TOTAL, collect=False)
            out[fam].append(float(r["net"]))
    return out


def run_coin(coin, coin_idx, push_frac):
    t0 = time.time()
    try:
        bars, src = load_coin_bars(coin)
        masks = signal_masks(bars)
        # Precompute pushes for every entry on tune and test.
        prep_t = {e: prep_entry(bars, e, 0, TB, push_frac, masks=masks) for e in ENTRY_KEYS}
        prep_e = {e: prep_entry(bars, e, TB, N_TOTAL, push_frac, masks=masks) for e in ENTRY_KEYS}
        grid = {}
        for e in ENTRY_KEYS:
            for x in EXIT_KEYS:
                rt = run_exit(bars, prep_t[e], x, TB, collect=False)
                re = run_exit(bars, prep_e[e], x, N_TOTAL, collect=False)
                grid[(e, x)] = {
                    "entry": e, "exit": x,
                    "tune": {"n": rt["n"], "wins": rt["wins"], "net": rt["net"],
                             "win_rate": rt["win_rate"], "why": rt["why"]},
                    "test": {"n": re["n"], "wins": re["wins"], "net": re["net"],
                             "win_rate": re["win_rate"], "why": re["why"]},
                }
        fam_entries = {"up": [e for e in ENTRY_KEYS if ENTRY[e]["family"] == "up"],
                       "dip": [e for e in ENTRY_KEYS if ENTRY[e]["family"] == "dip"],
                       "racer": [e for e in ENTRY_KEYS if ENTRY[e]["family"] == "racer"]}
        selected = {}
        for fam, entries in fam_entries.items():
            ex = choose_tune(grid, entries, EXIT_KEYS)
            e, x = ex
            g = grid[ex]
            selected[fam] = {
                "coin": coin, "family": fam, "entry": e, "exit": x,
                "entry_label": ENTRY[e]["label"], "exit_label": EXITS[x]["label"],
                "tune": dict(g["tune"]), "test": dict(g["test"]),
                "thresholds": {k: ENTRY[e].get(k) for k in ("t6", "t5", "mv", "mins") if k in ENTRY[e]},
            }
        settings = [(fam, selected[fam]["entry"], selected[fam]["exit"]) for fam in ("up", "dip", "racer")]
        sh = shuffle_test_nets(bars, settings, push_frac, coin_idx, N_SHUFFLES)
        for fam in ("up", "dip", "racer"):
            s = selected[fam]
            vals = sh.get(fam, [])
            smax = max(vals) if vals else 0.0
            s["shuffle_nets"] = [round(float(v), 2) for v in vals]
            s["shuffle_max"] = round(float(smax), 2)
            s["gates"] = {
                "tune_positive": bool(s["tune"]["net"] > 0),
                "test_positive": bool(s["test"]["net"] > 0),
                "beats_shuffle": bool(s["test"]["net"] > smax),
            }
            s["survivor"] = bool(s["tune"]["net"] > 0 and s["test"]["net"] > 0
                                 and s["test"]["net"] > smax)
            s["fail_reasons"] = []
            if not s["gates"]["tune_positive"]:
                s["fail_reasons"].append("tune_not_positive")
            if not s["gates"]["test_positive"]:
                s["fail_reasons"].append("test_not_positive")
            if not s["gates"]["beats_shuffle"]:
                s["fail_reasons"].append("does_not_beat_shuffle")
            # Detailed trades/year/month for selected setting
            rt = run_exit(bars, prep_t[s["entry"]], s["exit"], TB, collect=False)
            re = run_exit(bars, prep_e[s["entry"]], s["exit"], N_TOTAL, collect=True)
            s["monthly"] = {mk: {"n": v["n"], "net": round(v["net"], 2),
                                 "wins": v["wins"]}
                            for mk, v in sorted(re["monthly"].items())}
            s["test_trades_detail"] = re["trades"]
        # Convert grid keys to compact list
        grid_list = []
        for (e, x), r in grid.items():
            grid_list.append(r)
        return {"coin": coin, "pair": coin[:-3] + "/USD", "source": src,
                "family_selected": selected, "grid": grid_list,
                "seconds": round(time.time() - t0, 1)}
    except Exception as exc:
        return {"coin": coin, "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc()[-2000:],
                "seconds": round(time.time() - t0, 1)}


def fmt(v):
    if v is None:
        return "-"
    return f"${float(v):,.2f}"


def build_report(doc):
    lines = []
    lines.append("# Champion mover vs racer thrust — Scout watch-list path — paper only")
    lines.append("")
    lines.append(f"Run: {doc.get('written_at') or doc.get('generated_at')}. Paper only. No live config change. "
                 "sent:false, phone_push:false, live_config_changed:false.")
    lines.append("")
    lines.append(f"Contest coin list: **{len(doc['contest_coins'])}** coins from `kraken_scout/config.py`.")
    lines.append(f"**Coins tested: {len(doc['eligible_coins'])}** — " + ", ".join(doc["eligible_coins"]))
    lines.append("")
    lines.append(f"**Coins dropped for lack of enough 5m history: {len(doc['dropped_coins'])}** — "
                 + ", ".join(d["coin"] for d in doc["dropped_coins"]))
    lines.append("")
    lines.append("Data rule: at least 60% of tune-half 5m bars (Jan 1-Jun 30) and at least 40% "
                 "of test-half 5m bars (Jul 1-Dec 16). The 12 pinned-5m-only coins have no "
                 "Jan-Apr and only half of May, so they are dropped.")
    lines.append("")
    lines.append("## Dropped coins")
    lines.append("")
    lines.append("| Coin | Source | Tune 5m bars | Tune % | Test 5m bars | Test % |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for d in doc["dropped_coins"]:
        lines.append(f"| {d['coin']} | {d['source']} | {d['tune_bars']} | {d['tune_pct']}% | "
                     f"{d['test_bars']} | {d['test_pct']}% |")
    lines.append("")
    lines.append("## Data coverage of tested coins")
    lines.append("")
    lines.append("| Coin | Source | Tune 5m bars (%) | Test 5m bars (%) |")
    lines.append("|---|---|---:|---:|")
    for e in doc["eligible_detail"]:
        mark = "" if (e["tune_pct"] >= 99.0 and e["test_pct"] >= 99.0) else " (partial)"
        lines.append(f"| {e['coin']} | {e['source']} | {e['tune_bars']} ({e['tune_pct']}%){mark} | "
                     f"{e['test_bars']} ({e['test_pct']}%){mark} |")
    lines.append("")
    lines.append("## Method")
    lines.append("")
    lines.append("- Push figure: live tier snapshot push $" + f"{doc['push_usd']:.2f}, size ${doc['size']:,.0f}; "
                 "push threshold = watch entry * (1 + (push + size * cost_rt) / size) = watch entry * 1.0009.")
    lines.append("- 5m entry signal at bar close; watch row added at signal close; push checked on next 5m bars "
                 "inside the console rotation window (4h Denver blocks, 60-180m); enter at push price/time; "
                 "cost 0.08% round trip; size $1,000.")
    lines.append("- Champion up: close 6h return >= t6 and 5m close-to-close return >= t5. "
                 "Champion dip: close 6h return <= -t6 and 5m close-to-close return <= -t5.")
    lines.append("- Racer thrust on 5m tape: green 5m bar and close >= interpolated 24m-ago close * 1.025.")
    lines.append("- Exits: racer active exits = goal 0.8%, stop 5%, hold 720m. "
                 "Fixed = goal 2% or 3%, stop 1.5%, hold 60 or 120m. Stop checked before goal, then hold.")
    lines.append("- Selection: per coin and family (up, dip, racer), pick best tune setting over "
                 "thresholds x exits (tune trades >=10, fallback >=1), then report test against "
                 "20 day-block shuffles at the same setting.")
    lines.append("- Survivor: tune net > 0, test net > 0, test net > 20-shuffle test max.")
    lines.append("")
    # survivors
    survivors = []
    for coin, r in doc["coins"].items():
        if "error" in r:
            continue
        for fam in ("up", "dip", "racer"):
            s = r["family_selected"][fam]
            if s["survivor"]:
                survivors.append((coin, s))
    lines.append(f"## Survivors ({len(survivors)})")
    lines.append("")
    lines.append("| Coin | Family | Entry | Exit | Tune net (n) | Test net (n) | Shuffle max |")
    lines.append("|---|---|---|---|---:|---:|---:|")
    for coin, s in sorted(survivors, key=lambda x: (x[1]["family"], x[0])):
        lines.append(f"| {coin} | {s['family']} | {s['entry_label']} | {s['exit_label']} | "
                     f"{fmt(s['tune']['net'])} ({s['tune']['n']}) | "
                     f"{fmt(s['test']['net'])} ({s['test']['n']}) | {fmt(s['shuffle_max'])} |")
    if not survivors:
        lines.append("| none | | | | | | |")
    lines.append("")
    # exit comparison pooled across all tested coins and all entry thresholds
    lines.append("## Exit comparison — pooled across all tested coins and all entry thresholds")
    lines.append("")
    lines.append("| Exit | Tune trades | Tune net | Test trades | Test net | Tune-selected coin-families | Survivors |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for x in EXIT_KEYS:
        tn = te = 0
        tnet = enet = 0.0
        sel_n = sel_surv = 0
        for r in doc["coins"].values():
            if "error" in r:
                continue
            for g in r["grid"]:
                if g["exit"] == x:
                    tn += int(g["tune"]["n"]); tnet += float(g["tune"]["net"])
                    te += int(g["test"]["n"]); enet += float(g["test"]["net"])
            for f2 in ("up", "dip", "racer"):
                s = r["family_selected"][f2]
                if s["exit"] == x:
                    sel_n += 1
                    sel_surv += int(bool(s["survivor"]))
        lines.append(f"| {EXITS[x]['label']} | {tn} | {fmt(tnet)} | {te} | {fmt(enet)} | "
                     f"{sel_n} | {sel_surv} |")
    lines.append("")
    lines.append("The racer exits use the active racer plan: goal 0.8%, stop 5%, hold 720m. "
                 "The fixed exits use stop 1.5% and hold 60 or 120m. All rows use the same "
                 "watch-list entries, 0.08% round-trip contest cost, and $1,000 size.")
    lines.append("")
    # selected settings per coin (all)
    lines.append("## Setting table — tune-selected setting per coin and family")
    lines.append("")
    lines.append("| Coin | Family | Entry | Exit | Tune net (n) | Test net (n) | Shuffle max | Result |")
    lines.append("|---|---|---|---|---:|---:|---:|---|")
    for coin in doc["eligible_coins"]:
        r = doc["coins"].get(coin, {})
        if "error" in r:
            lines.append(f"| {coin} | ERROR | {r['error']} | | | | | |")
            continue
        for fam in ("up", "dip", "racer"):
            s = r["family_selected"][fam]
            res = "**SURVIVES**" if s["survivor"] else "dies: " + ", ".join(s["fail_reasons"])
            lines.append(f"| {coin} | {fam} | {s['entry_label']} | {s['exit_label']} | "
                         f"{fmt(s['tune']['net'])} ({s['tune']['n']}) | "
                         f"{fmt(s['test']['net'])} ({s['test']['n']}) | "
                         f"{fmt(s['shuffle_max'])} | {res} |")
    lines.append("")
    # threshold grid pooled summary
    lines.append("## Threshold grid summary (pooled across tested coins, all exits)")
    lines.append("")
    lines.append("This table shows whether 0.05% in 5m just fires on noise: trade counts "
                 "and pooled test net over all tested coins and all 5 exits for each 6h/5m threshold.")
    lines.append("")
    lines.append("| Family | 6h move | 5m move | Test trades (all exits) | Avg test net per coin ($) | Coins with any survivor at this threshold |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for fam in ("up", "dip"):
        for t6 in H6_LEVELS:
            for t5 in M5_LEVELS:
                ek = f"{fam}_t6_{t6*100:g}_t5_{t5*100:g}"
                if ek not in ENTRY:
                    continue
                total_n = 0
                total_net = 0.0
                surv_coins = set()
                for coin, r in doc["coins"].items():
                    if "error" in r:
                        continue
                    for g in r["grid"]:
                        if g["entry"] == ek:
                            total_n += g["test"]["n"]
                            total_net += g["test"]["net"]
                    for x in EXIT_KEYS:
                        # any survivor at this threshold (selected only; mark if selected entry matches & survivor)
                        pass
                    for f2 in ("up", "dip", "racer"):
                        s = r["family_selected"][f2]
                        if s["entry"] == ek and s["survivor"]:
                            surv_coins.add(coin)
                ncoins = len([1 for r in doc["coins"].values() if "error" not in r])
                lines.append(f"| {fam} | {t6*100:g}% | {t5*100:g}% | {total_n} | "
                             f"{total_net/max(1,ncoins):.2f} | {len(surv_coins)} |")
    lines.append("")
    # trades per month for survivors (test window months)
    lines.append("## Trades per month — survivors (test window Jul-Dec)")
    lines.append("")
    months = [f"2026-{m:02d}" for m in range(7, 13)]
    labels = ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    lines.append("| Coin | Family | " + " | ".join(labels) + " | Test total |")
    lines.append("|---|---|" + "|".join(["---:"] * len(months)) + "|---:|")
    for coin, s in sorted(survivors, key=lambda x: (x[0], x[1]["family"])):
        counts = []
        total = 0
        for mk in months:
            v = s.get("monthly", {}).get(mk, {}).get("n", 0)
            counts.append(str(v))
            total += v
        lines.append(f"| {coin} | {s['family']} | " + " | ".join(counts) + f" | {total} |")
    if not survivors:
        lines.append("| none | | " + " | ".join([""] * len(months)) + " | |")
    lines.append("")
    lines.append("Tune-window monthly counts are in the JSON (`monthly` keys Jan-Jun are 0 in "
                 "the test-only monthly map; tune trades are counted in the tune stats).")
    lines.append("")
    fb_path = HERE / "champion_mover_forward_books.json"
    if fb_path.exists():
        try:
            fb = json.loads(fb_path.read_text(encoding="utf-8"))
            lines.append("## Forward paper books started")
            lines.append("")
            for key, cfg in fb.items():
                b = cfg["backtest"]
                lines.append(f"- `{key}` — {cfg['coin']} {cfg['params'].get('direction')} "
                             f"{float(cfg['params'].get('t6', 0))*100:g}% / "
                             f"{float(cfg['params'].get('t5', 0))*100:g}% / "
                             f"{cfg['exit_rule']}; tune {fmt(b['tune_net'])} ({b['tune_n']}), "
                             f"test {fmt(b['test_net'])} ({b['test_n']}), "
                             f"shuffle max {fmt(b['shuffle_max'])}")
            lines.append("")
        except Exception:
            pass
    lines.append("## Limits")
    lines.append("")
    lines.append("- 5m signal timing, push and exits are simulated on 5m bars. "
                 "Exits use bar high/low; stop fills at min(open, stop) and goal at max(open, goal).")
    lines.append("- Partial/ladder steps in racer active plan do not run before the 0.8% goal, "
                 "so racer exits are modeled as goal 0.8%, stop 5%, hold 720m.")
    lines.append("- 0.05% 5m threshold fires often; trade counts are much larger than 0.25/0.5%.")
    lines.append("- Paper only; existing eight family books, three watch-path books, and seven wide books are not changed.")
    lines.append("")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--coins", default="")
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--shuffles", type=int, default=N_SHUFFLES)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    contest, eligible, dropped = select_universe()
    eligible_coins = [e["coin"] for e in eligible]
    if args.coins:
        wanted = [c.strip() for c in args.coins.split(",") if c.strip()]
    else:
        wanted = eligible_coins
    if args.limit:
        wanted = wanted[:args.limit]
    state = read_live_state()
    push_usd = float(state["push_usd"])
    size = float(state["contest_size"]) if state["contest_size"] > 0 else STAKE
    push_frac = (push_usd + size * RT_FRAC) / size
    log(f"start champion mover watchpath contest={len(contest)} eligible={len(eligible)} "
        f"dropped={len(dropped)} wanted={len(wanted)} push=${push_usd:.2f} size=${size:.0f} "
        f"push_frac={push_frac:.6f} shuffles={args.shuffles} workers={args.workers}")
    started = datetime.now(timezone.utc)
    results = {}
    if len(wanted) == 1 or args.workers <= 1:
        for coin in wanted:
            idx = contest.index(coin) if coin in contest else 999
            r = run_coin(coin, idx, push_frac)
            results[coin] = r
            if "error" in r:
                log(f"{coin} ERROR {r['error']}")
            else:
                sel = r["family_selected"]
                log(f"{coin} done {r['seconds']}s " + " ".join(
                    f"{fam}={sel[fam]['entry']}/{sel[fam]['exit']} "
                    f"tune={sel[fam]['tune']['net']}({sel[fam]['tune']['n']}) "
                    f"test={sel[fam]['test']['net']}({sel[fam]['test']['n']}) "
                    f"shuf={sel[fam]['shuffle_max']} surv={sel[fam]['survivor']}"
                    for fam in ("up", "dip", "racer")))
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(run_coin, coin, contest.index(coin) if coin in contest else 999,
                              push_frac): coin for coin in wanted}
            for fut in as_completed(futs):
                coin = futs[fut]
                try:
                    r = fut.result()
                except Exception as exc:
                    r = {"coin": coin, "error": f"{type(exc).__name__}: {exc}"}
                results[coin] = r
                if "error" in r:
                    log(f"{coin} ERROR {r['error']} {r.get('traceback','')}")
                else:
                    sel = r["family_selected"]
                    log(f"{coin} done {r['seconds']}s " + " ".join(
                        f"{fam}={sel[fam]['entry']}/{sel[fam]['exit']} "
                        f"tune={sel[fam]['tune']['net']}({sel[fam]['tune']['n']}) "
                        f"test={sel[fam]['test']['net']}({sel[fam]['test']['n']}) "
                        f"shuf={sel[fam]['shuffle_max']} surv={sel[fam]['survivor']}"
                        for fam in ("up", "dip", "racer")))
                # write partial checkpoint
                try:
                    OUT_JSON.write_text(json.dumps({
                        "kind": "champion_mover_watchpath_2026_12_21",
                        "partial": True, "coins": results,
                    }, indent=1), encoding="utf-8")
                except Exception:
                    pass
    finished = datetime.now(timezone.utc)
    doc = {
        "kind": "champion_mover_watchpath_2026_12_21",
        "written_at": finished.isoformat(timespec="seconds"),
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"),
        "elapsed_s": round((finished - started).total_seconds(), 1),
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False,
        "contest_coins": contest,
        "eligible_coins": wanted,
        "eligible_detail": [e for e in eligible if e["coin"] in wanted],
        "dropped_coins": dropped,
        "push_usd": push_usd, "size": size, "cost_rt_pct": 0.08,
        "push_frac": push_frac,
        "windows": {"tune": "2026-01-01..2026-06-30 UTC (181 days)",
                    "test": "2026-07-01..2026-12-16 UTC (169 days)"},
        "entries": ENTRY,
        "exits": EXITS,
        "shuffle_runs": args.shuffles,
        "coins": {c: results[c] for c in wanted},
    }
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    with open(PROOF_LOG, "w", encoding="utf-8") as fh:
        fh.write(f"# Champion mover watch-list backtest proof — {doc['finished_at']}\n")
        fh.write(f"eligible={len(eligible)} dropped={len(dropped)} tested={len(wanted)}\n")
        fh.write("Dropped: " + ", ".join(d["coin"] for d in dropped) + "\n\n")
        for coin in wanted:
            r = results.get(coin, {})
            if "error" in r:
                fh.write(f"{coin} ERROR {r['error']}\n")
                continue
            for fam in ("up", "dip", "racer"):
                s = r["family_selected"][fam]
                fh.write(f"{coin}|{fam} entry={s['entry']} exit={s['exit']} "
                         f"tune={s['tune']['net']}({s['tune']['n']}) "
                         f"test={s['test']['net']}({s['test']['n']}) "
                         f"shuffle_max={s['shuffle_max']} survivor={s['survivor']} "
                         f"fail={s['fail_reasons']}\n")
    log(f"done champion mover watchpath tested={len(wanted)} elapsed={doc['elapsed_s']}s out={OUT_MD.name}")


if __name__ == "__main__":
    main()
