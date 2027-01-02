"""Run one $25k/$100k crash-bid row on worktree e66ac39 with slot + honest depth fills.

No file in the worktree is changed. Hooks are installed in memory before run_full.
Slots come from the tier's saved slot count (open_limit from console tier settings).
Ticket comes from the crash-bid CLI ticket.

Depth fill model (entry only; exits unchanged):
  * The crash-bid limit price p0 is the existing fill price min(open, bid).
  * The bar's real base volume V is the total size available in that minute.
  * The order walks the bar from p0 toward the bar high H as it consumes V:
        price(q) = p0 + (H - p0) * (q / V),  0 <= q <= V
    so average price = p0 + (H - p0) * q / (2 V).
  * For a fixed ticket T, q solves integral_0^q price(u) du = T while q <= V.
    If T exceeds the cost of the whole bar volume, the fill is partial at q = V.
  * No fill exceeds V (the tape's real bar size); price never exceeds H.
  * Fill cost versus mid: (avg_fill / prev_close - 1) * 100 cents per dollar
    (positive = paid above mid, negative = filled below mid).
"""
import os
import sys
import json
import argparse
import math
import random
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = os.environ.get("K10_ROOT") or r'C:\scout_twin\tmp_pack\wt_twin_freeze_5'
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import paper_twin_2026_12_29 as tw

# Kraken AssetPairs tick_size for all 54 contest coins.
ALL_COIN_TICKS = {
    "AAVEUSD": 0.01, "ADAUSD": 0.000001, "AIXBTUSD": 0.00001,
    "ALGOUSD": 0.00001, "APTUSD": 0.0001, "ARBUSD": 0.0001,
    "ASTERUSD": 0.00001, "ATOMUSD": 0.0001, "AVAXUSD": 0.001,
    "BCHUSD": 0.01, "BNBUSD": 0.01, "BTCUSD": 0.1,
    "CRVUSD": 0.00001, "DOTUSD": 0.0001, "ETCUSD": 0.001,
    "ETHUSD": 0.01, "FARTCOINUSD": 0.00001, "FILUSD": 0.0001,
    "GRASSUSD": 0.0001, "HBARUSD": 0.00001, "HYPEUSD": 0.01,
    "INJUSD": 0.001, "JTOUSD": 0.00001, "JUPUSD": 0.00001,
    "KAITOUSD": 0.0001, "LDOUSD": 0.0001, "LINKUSD": 0.00001,
    "LTCUSD": 0.01, "MOODENGUSD": 0.00001, "NEARUSD": 0.0001,
    "ONDOUSD": 0.00001, "OPUSD": 0.00001, "PENGUUSD": 0.000001,
    "PNUTUSD": 0.00001, "POLUSD": 0.00001, "POPCATUSD": 0.00001,
    "PUMPUSD": 0.000001, "RENDERUSD": 0.001, "SOLUSD": 0.01,
    "STXUSD": 0.0001, "SUIUSD": 0.0001, "SUSD": 0.00001,
    "TAOUSD": 0.0001, "TIAUSD": 0.0001, "TRUMPUSD": 0.0001,
    "TRXUSD": 0.000001, "UNIUSD": 0.0001, "VIRTUALUSD": 0.0001,
    "WIFUSD": 0.0001, "WLDUSD": 0.0001, "XDGUSD": 0.0000001,
    "XPLUSD": 0.00001, "XRPUSD": 0.00001, "ZECUSD": 0.01,
}

ORIG_POOL_INIT = tw._pool_init_worker
ORIG_WORKER_DET_PAIR = tw.worker_det_pair
ORIG_WORKER_BOOTSTRAP = tw.worker_bootstrap
ORIG_WORKER_BOOT_GROUP = tw.worker_bootstrap_group

_K10_CAPS = None
_LASTC = None
_K10_STATS = None
_CUR_BOOT_SEED = None
_CUR_BOOT_PIDX = None
_CAND_CACHE = {}
_GSIG_CACHE = {}
_K10_CP_HORIZONS = None
_K10_CP_SNAPS = {}
_K10_BOOT_CAPTURE = []
_TIDE_STATE = None
_RISING_MASK = None
_COIN_MODELS = None
_K10_CFG = {"slots": 1, "ticket": 5000.0, "depth": True,
            "depth_fill": True, "line": 0.05, "safety": 0.5,
            "lookback_hours": 24, "slots_by_tide": None,
            "rotate": False, "goal_usd": 0.0, "arm_b": False}

# Confidence-score recording (paper study): use the tagged twin's own
# strategy.evaluate_strategy confidence on the last 200 1h bars available at
# the bid minute.  No new score formula and no worktree edit.
_K10_CONF_CFG = None
_K10_CONF_ERR = 0
_K10_BOOT = False


def _k10_conf_eval(df):
    global _K10_CONF_CFG, _K10_CONF_ERR
    try:
        if _K10_CONF_CFG is None:
            import strategy as _st
            from config import TradingConfig as _TC
            try:
                _st.disable_deep_analysis()
            except Exception:
                pass
            _cfg = _TC()
            _cfg.candle_interval = 60
            _cfg.lookback_candles = 200
            _cfg.min_confidence = 0.0
            _K10_CONF_CFG = (_cfg, _st.evaluate_strategy)
        _cfg, _ev = _K10_CONF_CFG
        sig = _ev(df, _cfg)
        return round(float(sig.confidence), 2)
    except Exception:
        _K10_CONF_ERR += 1
        return None


def _cfg_from_env():
    _sbt_raw = str(os.environ.get("K10_SLOTS_BY_TIDE", "") or "").strip()
    _sbt = None
    if _sbt_raw:
        _parts = [int(x.strip()) for x in _sbt_raw.split(",") if x.strip()]
        if len(_parts) == 3:
            _sbt = _parts  # RISING, FLAT, OUT
    return {
        "slots_by_tide": _sbt,
        "rotate": str(os.environ.get("K10_ROTATE", "0")).strip().lower() in ("1", "true", "on", "yes"),
        "goal_usd": float(os.environ.get("K10_GOAL_USD", "0") or 0.0),
        "arm_b": str(os.environ.get("TWIN_ARM_B", "0")).strip().lower() in ("1", "true", "on", "yes"),
        "all_coins": str(os.environ.get("K10_ALL_COINS", "0")).strip().lower() in ("1", "true", "on", "yes"),
        "loss_guard": str(os.environ.get("K10_LOSS_GUARD", "0")).strip().lower() in ("1", "true", "on", "yes"),
        "loss_guard_max": max(1, int(os.environ.get("K10_LOSS_GUARD_MAX", "2") or 2)),
        "rising_only": str(os.environ.get("K10_RISING_ONLY", "0")).strip().lower() in ("1", "true", "on", "yes"),
        "coin_loss_skip": str(os.environ.get("K10_COIN_LOSS_SKIP", "0")).strip().lower() in ("1", "true", "on", "yes"),
        "stop_bid_pct": float(os.environ.get("K10_STOP_BID_PCT", "0") or 0.0),
        "record_conf": str(os.environ.get("K10_RECORD_CONF", "0")).strip().lower() in ("1", "true", "on", "yes"),
        "slots": max(1, int(os.environ.get("K10_SLOTS", "1"))),
        "ticket": float(os.environ.get("K10_TICKET", "5000")),
        "depth": os.environ.get("K10_DEPTH", "1") not in ("0", "false", "False", ""),
        "depth_fill": os.environ.get("K10_DEPTH_FILL", "1") not in ("0", "false", "False", ""),
        "line": float(os.environ.get("K10_DEPTH_LINE", "0.05")),
        "safety": float(os.environ.get("K10_DEPTH_SAFETY", "0.5")),
        "lookback_hours": int(os.environ.get("K10_DEPTH_LOOKBACK_H", "24")),
    }


def _build_depth_caps():
    """Per-crash-coin capacity by UTC hour from the twin tape's own V and C.

    Capacity = 5% of the thin hour (p10 of prior 24 non-empty hourly dollar
    turnovers) x 0.5 safety. Empty hours are dropped. Unknown = 0 (refuse).
    Also builds the per-coin last valid close lookup used by flat-minute skips.
    """
    global _K10_CAPS, _LASTC
    O = tw._META["O"]; H = tw._META["H"]; L = tw._META["L"]
    C = tw._META["C"]
    V = tw._META["V"]
    T = int(tw._META.get("N0") or tw.T)
    N0 = int(C.shape[1])
    lasts = []
    coins = list(tw.COINS) if _K10_CFG.get("all_coins") else list(tw.CRASH_BID_COINS)
    for coin in coins:
        ci = tw.CI[coin]
        oc = O[ci, :N0].astype(np.float64)
        hc = H[ci, :N0].astype(np.float64)
        lc = L[ci, :N0].astype(np.float64)
        cc = C[ci, :N0].astype(np.float64)
        miss = (oc <= 0.0) & (hc <= 0.0) & (lc <= 0.0) & (cc <= 0.0)
        good = (cc > 0.0) & (~miss)
        ix = np.where(good, np.arange(N0, dtype=np.int64), -1)
        ix = np.maximum.accumulate(ix)
        last = np.full(N0, 1.0, dtype=np.float64)
        ok = ix >= 0
        last[ok] = cc[ix[ok]]
        lasts.append(last)
    _LASTC = lasts
    cfg = _K10_CFG
    line = float(cfg["line"])
    safety = float(cfg["safety"])
    lookback = int(cfg["lookback_hours"])
    n_hours = (T + 59) // 60
    caps = np.zeros((len(coins), n_hours), dtype=np.float64)
    for k, coin in enumerate(coins):
        ci = tw.CI[coin]
        d = C[ci, :T].astype(np.float64) * V[ci, :T].astype(np.float64)
        pad = np.zeros(n_hours * 60, dtype=np.float64)
        pad[:T] = d
        hb = pad.reshape(n_hours, 60).sum(axis=1)
        for h in range(n_hours):
            lo = max(0, h - lookback)
            vals = hb[lo:h]
            vals = vals[vals > 0.0]
            if len(vals) >= 24:
                sv = np.sort(vals)
                p10 = float(sv[int(round(0.10 * (len(sv) - 1)))])
                caps[k, h] = line * p10 * safety
    _K10_CAPS = caps


def _cap_for(k, g):
    if _K10_CAPS is None:
        return 0.0
    h = int(g) // 60
    if h < 0 or h >= _K10_CAPS.shape[1]:
        return 0.0
    return float(_K10_CAPS[k, h])


def _build_rising_mask():
    """True at global tape minutes where the twin 1h trend tide is RISING.

    Same rule as fleet_tide.compute_tide on the twin's hourly closes,
    computed incrementally so the whole tape takes milliseconds.
    """
    global _RISING_MASK
    try:
        C = tw._META["C"]
        n0 = int(C.shape[1])
        mask = np.zeros(n0, dtype=bool)
        hourly = tw._twin_tide_hourly()
        coins = list(hourly.keys())
        nh = max(1, (n0 + 59) // 60)
        mat = np.zeros((len(coins), nh), dtype=np.float64)
        for i, coin in enumerate(coins):
            vals = hourly.get(coin) or []
            m = min(nh, len(vals))
            if m > 0:
                mat[i, :m] = np.asarray(vals[:m], dtype=np.float64)
        alpha = 2.0 / (21.0 + 1.0)
        om = 1.0 - alpha
        ema = np.zeros(len(coins), dtype=np.float64)
        cnt = np.zeros(len(coins), dtype=np.int32)
        last = np.zeros(len(coins), dtype=np.float64)
        rising_h = np.zeros(nh + 1, dtype=bool)
        for h in range(1, nh + 1):
            vals = mat[:, h - 1]
            pos = vals > 0.0
            if np.any(pos):
                first = pos & (cnt == 0)
                ema[first] = vals[first]
                nxt = pos & (~first)
                ema[nxt] = om * ema[nxt] + alpha * vals[nxt]
                cnt[pos] += 1
                last[pos] = vals[pos]
            active = cnt >= 25
            total = int(active.sum())
            if total >= 10:
                above = int((active & (last > ema)).sum())
                rising_h[h] = (100.0 * above / total) >= 75.0
        g = np.arange(n0, dtype=np.int64)
        hidx = np.clip((g + 1) // 60, 0, nh)
        mask = rising_h[hidx]
        _RISING_MASK = mask
    except Exception as exc:
        print("RISING_MASK_ERR", repr(exc), flush=True)
        _RISING_MASK = None


def _build_tide_states():
    """Tide state at every tape minute from the tape's own 1m closes.

    Scanner tide: breadth = share of tracked coins with current close above
    their own 1h trend line (EMA21 on hourly closes).  Here the hourly series
    is built from the tape's 1m closes: each completed hour uses its last
    valid 1m close, and at minute g the current forming hourly close is the
    tape close at g.  EMA21 is the scanner alpha 2/(21+1).  A coin counts
    only when it has 24 completed valid hours plus the current minute (25
    hourly values, the scanner minimum).  Breadth >=75 is RISING, <=35 OUT,
    else FLAT.  Before 25 hourly values or with under 10 coins the state is
    FLAT (warm-up / missing data fail-safe).
    Codes: 0 FLAT, 1 RISING, 2 OUT.
    """
    global _TIDE_STATE
    try:
        C = np.asarray(tw._META["C"], dtype=np.float64)
        ncoin, n0 = int(C.shape[0]), int(C.shape[1])
        if n0 <= 0 or ncoin < 10:
            _TIDE_STATE = np.zeros(max(1, n0), dtype=np.int8)
            return
        alpha = 2.0 / (21.0 + 1.0)
        state = np.zeros(n0, dtype=np.int8)  # 0 FLAT
        ema_prev = np.zeros(ncoin, dtype=np.float64)
        cnt_prev = np.zeros(ncoin, dtype=np.int32)
        nh = (n0 + 59) // 60
        ci_all = np.arange(ncoin)
        for h in range(nh):
            lo = h * 60
            hi = min(lo + 60, n0)
            block = C[:, lo:hi]
            valid = block > 0.0
            active = valid & (cnt_prev[:, None] >= 24)
            trend = alpha * block + (1.0 - alpha) * ema_prev[:, None]
            above = (block > trend) & active
            total = active.sum(axis=0)
            ab = above.sum(axis=0)
            pct = 100.0 * np.divide(ab.astype(np.float64), total.astype(np.float64),
                                     out=np.zeros(hi - lo, dtype=np.float64),
                                     where=total >= 10)
            st = np.zeros(hi - lo, dtype=np.int8)
            ok = total >= 10
            st[ok & (pct >= 75.0)] = 1
            st[ok & (pct <= 35.0)] = 2
            state[lo:hi] = st
            rev = valid[:, ::-1]
            has = rev.any(axis=1)
            if np.any(has):
                pos = rev.argmax(axis=1)
                hc = np.where(has, block[ci_all, (hi - lo - 1) - pos], 0.0)
                good = has & (hc > 0.0)
                if np.any(good):
                    first = cnt_prev[good] == 0
                    prevg = ema_prev[good]
                    newg = np.where(first, hc[good],
                                    alpha * hc[good] + (1.0 - alpha) * prevg)
                    ema_prev[good] = newg
                    cnt_prev[good] += 1
        _TIDE_STATE = state
    except Exception as exc:
        print("TIDE_BUILD_ERR", repr(exc), flush=True)
        _TIDE_STATE = None


def k10_pool_init(specs, events, regime_by_g, prehistory, subdirs, lc, q):
    global _K10_CFG, _COIN_MODELS
    ORIG_POOL_INIT(specs, events, regime_by_g, prehistory, subdirs, lc, q)
    cfg = _cfg_from_env()
    # The runner CLI --slots is the tier shape for this frozen-scoreboard row.
    try:
        cb = tw._META.get("crash_bid") or {}
        tk = float(cb.get("ticket_usd") or 0.0)
        if tk > 0:
            cfg["ticket"] = tk
    except Exception:
        pass
    _K10_CFG = cfg
    tw._META["k10_cfg"] = dict(_K10_CFG)
    if _K10_CFG.get("arm_b"):
        try:
            _mpath = (os.environ.get("TWIN_COIN_MODELS_FILE") or
                      os.path.join(os.path.dirname(os.path.abspath(tw.__file__)),
                                   "coin_models_fit.json"))
            _mdoc = json.load(open(_mpath, encoding="utf-8"))
            _COIN_MODELS = dict(_mdoc.get("models") or {})
            print("ARM_B_LOADED", len(_COIN_MODELS), _mpath, flush=True)
        except Exception as _exc:
            print("ARM_B_LOAD_ERR", repr(_exc), flush=True)
            _COIN_MODELS = None
    else:
        _COIN_MODELS = None
    _build_depth_caps()
    if _K10_CFG.get("slots_by_tide"):
        _build_tide_states()
    if _K10_CFG.get("rising_only"):
        _build_rising_mask()
    tw._run_crash_bid_window = k10_run_window
    tw.worker_det_pair = k10_worker_det_pair
    tw.worker_bootstrap = k10_boot_one
    tw.worker_bootstrap_group = k10_boot_group
    tw._META["entry_mode"] = "crash-bid"


def _stats_init(P):
    global _K10_STATS
    _K10_STATS = {
        "peak": float(P), "min": float(P), "worst_trade_cents": None,
        "closes": 0, "net_cents": 0, "entries": 0, "partial_entries": 0,
        "filled_notional": 0.0, "closed_notional": 0.0,
        "fill_cost_num": 0.0, "fill_cost_den": 0.0,
        "fill_cost_simple_sum": 0.0, "fill_cost_count": 0,
        "impact_num": 0.0, "fill_ratio_sum": 0.0,
        "max_open": 0, "slots": 0,
        "wins": 0, "win_cents": 0, "losses": 0, "loss_cents": 0,
        "zero_net_trades": 0,
        "fill_gap_sum_min": 0.0, "fill_gap_count": 0,
        "first_fill_j": None, "last_fill_j": None,
        "loss_guard_day": None, "loss_guard_count": 0,
        "loss_guard_block_day": None,
        "coin_loss_day": {},
        "trades": [],
    }


def _stats_mark(eq):
    if _K10_STATS is None:
        return
    eq = float(eq)
    if eq > _K10_STATS["peak"]:
        _K10_STATS["peak"] = eq
    if eq < _K10_STATS["min"]:
        _K10_STATS["min"] = eq


def _stats_fields():
    if _K10_STATS is None:
        return {
            "entries": 0, "partial_entries": 0, "filled_notional": 0.0,
            "closed_notional": 0.0, "fill_cost_cents_per_dollar": None,
            "fill_cost_cents_simple": None, "avg_fill_ratio": None,
            "avg_fill_impact_pct": None, "max_open": 0,
            "fill_gap_sum_min": 0.0, "fill_gap_count": 0,
            "first_fill_j": None, "last_fill_j": None,
        }
    s = _K10_STATS
    ent = int(s.get("entries") or 0)
    den = float(s.get("fill_cost_den") or 0.0)
    cnt = int(s.get("fill_cost_count") or 0)
    return {
        "entries": ent,
        "partial_entries": int(s.get("partial_entries") or 0),
        "filled_notional": float(s.get("filled_notional") or 0.0),
        "closed_notional": float(s.get("closed_notional") or 0.0),
        "fill_cost_cents_per_dollar": (float(s.get("fill_cost_num") or 0.0) / den
                                       if den > 0.0 else None),
        "fill_cost_cents_simple": (float(s.get("fill_cost_simple_sum") or 0.0) / cnt
                                   if cnt > 0 else None),
        "avg_fill_ratio": (float(s.get("fill_ratio_sum") or 0.0) / ent
                           if ent > 0 else None),
        "avg_fill_impact_pct": (float(s.get("impact_num") or 0.0) / den
                                if den > 0.0 else None),
        "max_open": int(s.get("max_open") or 0),
        "wins": int(s.get("wins") or 0),
        "win_cents": int(s.get("win_cents") or 0),
        "losses": int(s.get("losses") or 0),
        "loss_cents": int(s.get("loss_cents") or 0),
        "zero_net_trades": int(s.get("zero_net_trades") or 0),
        "fill_gap_sum_min": float(s.get("fill_gap_sum_min") or 0.0),
        "fill_gap_count": int(s.get("fill_gap_count") or 0),
        "first_fill_j": s.get("first_fill_j"),
        "last_fill_j": s.get("last_fill_j"),
    }


def k10_worker_det_pair(task):
    global _K10_STATS, _CUR_BOOT_SEED, _CUR_BOOT_PIDX, _K10_BOOT
    _K10_STATS = None
    _CUR_BOOT_SEED = None
    _CUR_BOOT_PIDX = None
    _K10_BOOT = False
    r = ORIG_WORKER_DET_PAIR(task)
    sn0 = r.get("state_snap")
    if isinstance(sn0, dict):
        rl0 = sn0.get("racer")
        if isinstance(rl0, dict):
            sg0 = rl0.get("_sg_state")
            if isinstance(sg0, dict):
                for _k in ("contest_high_at", "updated_at"):
                    if _k in sg0:
                        sg0[_k] = "1970-01-01T00:00:00+00:00"
    dbg = os.environ.get("K10_DEBUG_SNAP")
    if dbg and r.get("state_snap"):
        try:
            import hashlib as _hl
            sn = r.get("state_snap") or {}
            rax = sn.get("racer") or {}
            with open(dbg, "a", encoding="utf-8") as _dfh:
                _dfh.write(json.dumps({
                    "sd": int(task[1]), "outcome": r.get("outcome"),
                    "hash": _hl.sha256(json.dumps(sn, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:12],
                    "cash": sn.get("cash"),
                    "open": rax.get("open"),
                    "racer_keys": sorted(rax.keys()),
                    "r6": sn.get("r6_state"),
                    "trade_open": sn.get("trade_open"),
                    "picks_track": sn.get("picks_track"),
                }, default=str) + "\n")
        except Exception:
            pass
    mdir = os.environ.get("K10_METRICS_DIR")
    if mdir:
        try:
            os.makedirs(mdir, exist_ok=True)
            c = r.get("counters") or {}
            rec = {
                "start_day": int(task[1]), "outcome": r.get("outcome"),
                "phase": r.get("phase"), "balance": r.get("balance"),
                "days": r.get("days"),
                "error": r.get("error"),
                "peak": float(_K10_STATS["peak"]) if _K10_STATS else None,
                "min": float(_K10_STATS["min"]) if _K10_STATS else None,
                "worst_trade_cents": (int(_K10_STATS["worst_trade_cents"])
                                      if _K10_STATS and _K10_STATS["worst_trade_cents"] is not None else None),
                "closes": int(_K10_STATS["closes"]) if _K10_STATS else 0,
                "net_cents": int(_K10_STATS["net_cents"]) if _K10_STATS else 0,
                "counter_trades": int(c.get("trades", 0)),
                "counter_net_cents": int(c.get("realized_cents_crash_bid", 0)),
            }
            rec.update(_stats_fields())
            rec["trades"] = [dict(t) for t in (
                (_K10_STATS or {}).get("trades") or [])]
            with open(os.path.join(mdir, f"day_{int(task[1]):03d}.json"), "w", encoding="utf-8") as fh:
                json.dump(rec, fh)
        except Exception:
            pass
    return r


def k10_boot_one(task):
    global _K10_STATS, _CUR_BOOT_SEED, _CUR_BOOT_PIDX, _K10_BOOT
    _K10_STATS = None
    _K10_BOOT = True
    try:
        if len(task) >= 6:
            _CUR_BOOT_SEED = task[5]
            _CUR_BOOT_PIDX = int(task[2])
    except Exception:
        _CUR_BOOT_SEED = None
        _CUR_BOOT_PIDX = None
    r = ORIG_WORKER_BOOTSTRAP(task)
    stat = None
    if _K10_STATS is not None:
        stat = dict(_K10_STATS)
        if isinstance(stat.get("coin_loss_day"), dict):
            stat["coin_loss_day"] = dict(stat["coin_loss_day"])
        stat["trades"] = [dict(t) for t in (stat.get("trades") or [])]
        _K10_STATS = stat
    try:
        sd = int(task[1]); pidx = int(task[2])
        _K10_BOOT_CAPTURE.append((sd, pidx, stat))
    except Exception:
        pass
    return r


def k10_boot_group(task):
    global _K10_BOOT_CAPTURE, _K10_STATS, _K10_CP_HORIZONS, _K10_CP_SNAPS
    global _CUR_BOOT_SEED, _CUR_BOOT_PIDX, _K10_BOOT
    _K10_BOOT = True
    _K10_BOOT_CAPTURE = []
    _K10_CP_HORIZONS = None
    _K10_CP_SNAPS = {}
    tier_key, pidx_grp, state_snap, members, seed, cache_path, cache_cap = task
    members = [(int(sd), int(al)) for sd, al in members]
    max_sd, max_allowed = max(members, key=lambda x: x[1])
    _CUR_BOOT_SEED = seed
    _CUR_BOOT_PIDX = int(pidx_grp)
    _K10_CP_HORIZONS = set(int(al) for _sd, al in members)
    _K10_STATS = None
    res_max = k10_boot_one((tier_key, max_sd, pidx_grp, state_snap,
                            max_allowed, seed, cache_path, cache_cap))
    snaps = dict(_K10_CP_SNAPS)
    _K10_CP_HORIZONS = None
    _K10_CP_SNAPS = {}
    bykey = {}
    for sd, pidx, stat in _K10_BOOT_CAPTURE:
        bykey[(int(sd), int(pidx))] = stat
    max_stat = bykey.get((max_sd, int(pidx_grp)))
    out = []
    max_out = str(res_max.get("outcome") or "")
    if max_out in ("target", "loss"):
        end_idx = int(res_max.get("end_idx") or 0)
        Ttot = int(tw._META["T"])
        for sd, al in members:
            if al > end_idx:
                r = dict(res_max)
                r["start_day"] = int(sd)
                r["allowed_minutes"] = int(al)
                r["days_total"] = round((Ttot + end_idx - sd * 1440) / 1440.0, 6)
                r["counters"] = dict(res_max.get("counters") or {})
                out.append(r)
                bykey[(int(sd), int(pidx_grp))] = max_stat
            else:
                sn = snaps.get(al)
                if sn is not None:
                    r = dict(res_max)
                    stt = sn["stat"]
                    r.update({
                        "start_day": int(sd),
                        "outcome": "unresolved", "at_cap": True,
                        "allowed_minutes": int(al), "end_idx": int(al) - 1,
                        "days_total": round((Ttot + int(al) - 1 - sd * 1440) / 1440.0, 6),
                        "end_cash": round(float(sn["end_cash"]), 4),
                        "peak_balance": round(float(stt.get("peak") or 0.0), 4),
                        "open_at_end": bool(sn["open"]),
                        "counters": dict(sn["counters"]),
                    })
                    out.append(r)
                    bykey[(int(sd), int(pidx_grp))] = stt
                else:
                    out.append(k10_boot_one((tier_key, sd, pidx_grp, state_snap,
                                             al, seed, cache_path, cache_cap)))
                    for _sd2, _pi2, _st2 in _K10_BOOT_CAPTURE:
                        bykey[(int(_sd2), int(_pi2))] = _st2
    elif len(members) == 1:
        out = [res_max]
    else:
        Ttot = int(tw._META["T"])
        for sd, al in members:
            if al == max_allowed:
                r = dict(res_max)
                r["start_day"] = int(sd)
                out.append(r)
                bykey[(int(sd), int(pidx_grp))] = max_stat
                continue
            sn = snaps.get(al)
            if sn is not None:
                r = dict(res_max)
                stt = sn["stat"]
                r.update({
                    "start_day": int(sd),
                    "outcome": "unresolved", "at_cap": True,
                    "allowed_minutes": int(al), "end_idx": int(al) - 1,
                    "days_total": round((Ttot + int(al) - 1 - sd * 1440) / 1440.0, 6),
                    "end_cash": round(float(sn["end_cash"]), 4),
                    "peak_balance": round(float(stt.get("peak") or 0.0), 4),
                    "open_at_end": bool(sn["open"]),
                    "counters": dict(sn["counters"]),
                })
                out.append(r)
                bykey[(int(sd), int(pidx_grp))] = stt
            else:
                out.append(k10_boot_one((tier_key, sd, pidx_grp, state_snap,
                                         al, seed, cache_path, cache_cap)))
                for _sd2, _pi2, _st2 in _K10_BOOT_CAPTURE:
                    bykey[(int(_sd2), int(_pi2))] = _st2
    out = {"results": out}
    fallback = max_stat
    mdir = os.environ.get("K10_METRICS_DIR")
    if mdir:
        try:
            os.makedirs(mdir, exist_ok=True)
            for r in (out.get("results") or []):
                sd = int(r.get("start_day", -1))
                pidx = int(r.get("path", pidx_grp))
                stat = bykey.get((sd, pidx)) or fallback
                c = r.get("counters") or {}
                bal = r.get("end_cash")
                if bal is None:
                    bal = r.get("balance")
                if stat is not None:
                    rec = {
                        "start_day": sd, "path": pidx,
                        "outcome": r.get("outcome"),
                        "balance": bal,
                        "days": r.get("days_total"),
                        "error": r.get("error"),
                        "peak": float(stat["peak"]),
                        "min": float(stat["min"]),
                        "worst_trade_cents": (int(stat["worst_trade_cents"])
                                              if stat.get("worst_trade_cents") is not None else None),
                        "closes": int(stat["closes"]),
                        "net_cents": int(stat["net_cents"]),
                        "counter_trades": int(c.get("trades", 0)),
                        "counter_net_cents": int(c.get("realized_cents_crash_bid", 0)),
                    }
                    # Temporarily expose this stat to the shared field helper.
                    _K10_STATS = stat
                    rec.update(_stats_fields())
                    rec["trades"] = [dict(t) for t in (stat.get("trades") or [])]
                else:
                    rec = {
                        "start_day": sd, "path": pidx,
                        "outcome": r.get("outcome"),
                        "balance": bal,
                        "days": r.get("days_total"),
                        "error": r.get("error"),
                        "peak": float(bal) if bal is not None else None,
                        "min": float(bal) if bal is not None else None,
                        "worst_trade_cents": None,
                        "closes": int(c.get("trades", 0)),
                        "net_cents": int(c.get("realized_cents_crash_bid", 0)),
                        "counter_trades": int(c.get("trades", 0)),
                        "counter_net_cents": int(c.get("realized_cents_crash_bid", 0)),
                    }
                    _K10_STATS = None
                    rec.update(_stats_fields())
                    rec["trades"] = []
                with open(os.path.join(mdir, f"boot_{sd:03d}_{pidx:02d}.json"), "w", encoding="utf-8") as fh:
                    json.dump(rec, fh)
        except Exception:
            import traceback as _tb
            print("BOOT_METRICS_ERR", tier_key, pidx_grp, _tb.format_exc(), flush=True)
    return out


def _depth_fill(px_limit, bar_high, bar_volume, ticket):
    """Honest bar-volume fill walk from limit price to bar high.

    Returns (qty_base, cost_usd, avg_price) or None. Total qty <= bar V.
    """
    try:
        p0 = float(px_limit)
        T = float(ticket)
        V = float(bar_volume)
        H = float(bar_high)
    except (TypeError, ValueError):
        return None
    if not (p0 > 0.0 and T > 0.0 and V > 0.0) or not math.isfinite(V):
        return None
    if not math.isfinite(H) or H < p0:
        H = p0
    D = H - p0
    if D <= 1e-12:
        q = min(T / p0, V)
        if q <= 0.0:
            return None
        cost = p0 * q
        return q, cost, p0
    disc = p0 * p0 + (2.0 * D * T / V)
    if disc < 0.0:
        disc = 0.0
    q = (V / D) * (math.sqrt(disc) - p0)
    if q > V:
        q = V
    if q <= 0.0:
        return None
    cost = p0 * q + D * (q * q) / (2.0 * V)
    if cost > T and q < V - 1e-12:
        cost = T
    if cost <= 0.0:
        return None
    avg = cost / q
    if avg > H + 1e-9:
        avg = H
    return q, cost, avg


def k10_run_window(st, start_j, end_j, idx_map, base_global, ts_base, counters):
    """Crash-bid window with saved slot limit, one position per coin, depth gate
    and bar-volume depth fills."""
    global _K10_STATS, _K10_CP_SNAPS
    twm = tw
    EPS = 1e-9
    counters = counters if counters is not None else {}

    def _cp_store(cp, bal, cashv, openflag):
        if _K10_CP_HORIZONS is None:
            return
        cp = int(cp)
        if cp not in _K10_CP_HORIZONS or cp in _K10_CP_SNAPS:
            return
        stat = dict(_K10_STATS) if _K10_STATS is not None else None
        if stat is not None and isinstance(stat.get("coin_loss_day"), dict):
            stat["coin_loss_day"] = dict(stat["coin_loss_day"])
        if stat is not None:
            stat["trades"] = [dict(t) for t in (stat.get("trades") or [])]
        if stat is not None:
            stat["peak"] = float(stat.get("peak") if stat.get("peak") is not None else bal)
            stat["min"] = float(stat.get("min") if stat.get("min") is not None else bal)
        _K10_CP_SNAPS[cp] = {
            "stat": stat, "counters": dict(counters),
            "balance": float(bal), "end_cash": float(cashv),
            "open": bool(openflag),
        }

    def _raw_end_bal(gcur):
        b = cash
        for p in positions:
            ci0 = int(p["ci"])
            cl0 = float(C[ci0, gcur])
            if twm._bar_is_missing(float(O[ci0, gcur]), float(H[ci0, gcur]),
                                   float(L[ci0, gcur]), cl0):
                cl0 = twm._last_valid_close(ci0, gcur,
                                            fallback=float(p.get("entry_price") or 0.0))
            b += float(p["qty"]) * cl0 * fee_keep
        return b
    cb = twm._META.get("crash_bid") or {}
    x_pct = float(cb.get("x_pct", twm.CRASH_BID_DEFAULTS["x_pct"]))
    target_pct = float(cb.get("target_pct", twm.CRASH_BID_DEFAULTS["target_pct"]))
    hold_min = int(cb.get("hold_min", twm.CRASH_BID_DEFAULTS["hold_min"]))
    ticket = float(cb.get("ticket_usd", twm.CRASH_BID_DEFAULTS["ticket_usd"]))
    fee_rt_pct = float(cb.get("fee_rt_pct", twm.CRASH_BID_FEE_RT_PCT))
    fee_keep = 1.0 - fee_rt_pct / 100.0
    cfg = twm._META.get("k10_cfg") or _cfg_from_env()
    slots = int(cfg.get("slots", 1))
    slots_by_tide = cfg.get("slots_by_tide")
    rotate_on = bool(cfg.get("rotate"))
    goal_usd_global = float(cfg.get("goal_usd") or 0.0)
    arm_b_on = bool(cfg.get("arm_b"))
    coin_models = _COIN_MODELS if isinstance(_COIN_MODELS, dict) else {}
    rot_next = 0
    depth_on = bool(cfg.get("depth", True))
    depth_fill_on = bool(cfg.get("depth_fill", True))
    loss_guard_on = bool(cfg.get("loss_guard"))
    loss_guard_max = max(1, int(cfg.get("loss_guard_max") or 2))
    rising_only = bool(cfg.get("rising_only"))
    coin_loss_skip = bool(cfg.get("coin_loss_skip"))
    stop_bid_pct = float(cfg.get("stop_bid_pct") or 0.0)
    record_conf = bool(cfg.get("record_conf"))
    conf_cache = {}
    coins = list(twm.COINS) if cfg.get("all_coins") else list(twm.CRASH_BID_COINS)
    coin_ci = [twm.CI[c] for c in coins]
    ticks = [float(ALL_COIN_TICKS.get(c, twm.CRASH_BID_TICKS.get(c))) for c in coins]
    pairs = [c[:-3] + "/USD" for c in coins]
    npairs = len(coin_ci)
    O = twm._META["O"]; H = twm._META["H"]; L = twm._META["L"]
    C = twm._META["C"]; V = twm._META["V"]
    P = float(st.get("_cash") if st.get("_cash") is not None else (twm._META.get("P") or 0.0))
    floor = float(twm._META["floor"])
    target = float(twm._META["target"])
    start_j = int(start_j); end_j = int(end_j)
    if _K10_STATS is None:
        _stats_init(P)
    if _K10_STATS is not None:
        _K10_STATS["slots"] = max(int(_K10_STATS.get("slots") or 0), slots)
    cash = float(st.get("_cash") or P)
    positions = list(st.get("open") or [])
    used_slots = set()
    for p in positions:
        s = p.get("slot")
        if s is None:
            s = next((i for i in range(slots) if i not in used_slots), 0)
            p["slot"] = int(s)
        used_slots.add(int(p["slot"]))
        if p.get("_last_px") is None:
            p["_last_px"] = float(p.get("entry_price") or 0.0)
    slot_block = {}

    prev_close = [None] * npairs
    g_first = int(twm._global_of(start_j, idx_map, base_global))
    g_prev = (int(twm._global_of(start_j - 1, idx_map, base_global))
              if start_j > 0 else g_first - 1)
    for k, ci in enumerate(coin_ci):
        if g_prev >= 0:
            oc = float(O[ci, g_prev]); oh = float(H[ci, g_prev])
            ol = float(L[ci, g_prev]); oc2 = float(C[ci, g_prev])
            if oc2 > 0.0 and not twm._bar_is_missing(oc, oh, ol, oc2):
                prev_close[k] = oc2
            else:
                prev_close[k] = twm._last_valid_close(ci, g_prev, fallback=None)

    def _refresh_prev(g):
        for k, ci in enumerate(coin_ci):
            oc = float(O[ci, g]); oh = float(H[ci, g])
            ol = float(L[ci, g]); oc2 = float(C[ci, g])
            if oc2 > 0.0 and not twm._bar_is_missing(oc, oh, ol, oc2):
                prev_close[k] = oc2

    def _bar(pos, g):
        ci = int(pos["ci"])
        o = float(O[ci, g]); h = float(H[ci, g])
        l = float(L[ci, g]); c = float(C[ci, g])
        v = float(V[ci, g])
        return o, h, l, c, v, twm._bar_is_missing(o, h, l, c)

    def _conf_at(ci, jj, g):
        """Tagged twin strategy confidence for coin ci at this bid minute.
        Uses the same causal 1h bars the twin path has: original/extension
        tape history for deterministic runs, or bootstrap seed + mapped
        local hours for a bootstrap path.  Returns None if <30 1h bars."""
        key = (int(ci), int(jj))
        if key in conf_cache:
            return conf_cache[key]
        ci = int(ci); jj = int(jj); g = int(g)
        rows = []

        def _agg(gm):
            if gm is None or len(gm) == 0:
                return None
            oc = O[ci, gm].astype(np.float64)
            hc = H[ci, gm].astype(np.float64)
            lc = L[ci, gm].astype(np.float64)
            cc = C[ci, gm].astype(np.float64)
            vc = V[ci, gm].astype(np.float64)
            ok = ~((oc <= 0.0) & (hc <= 0.0) & (lc <= 0.0) & (cc <= 0.0))
            if not bool(ok.any()):
                return None
            return [float(oc[ok][0]), float(hc[ok].max()),
                    float(lc[ok].min()), float(cc[ok][-1]),
                    float(vc[ok].sum())]

        try:
            if _K10_BOOT:
                hcur = jj // 60
                lo = max(0, hcur - 199)
                for hh in range(lo, hcur):
                    s0 = hh * 60; e0 = (hh + 1) * 60 - 1
                    r = _agg(idx_map[s0:e0 + 1])
                    if r is not None:
                        rows.append(r)
                if len(rows) < 199:
                    seed = (twm._META.get("boot_seed") or {}).get(ci) or []
                    need = 199 - len(rows)
                    if seed and need > 0:
                        rows = [list(x[1:6]) for x in seed[-need:]] + rows
                r = _agg(idx_map[hcur * 60:jj + 1])
                if r is not None:
                    rows.append(r)
            else:
                hcur = g // 60
                lo = max(0, hcur - 199)
                for hh in range(lo, hcur):
                    s0 = hh * 60; e0 = (hh + 1) * 60 - 1
                    r = _agg(np.arange(s0, e0 + 1, dtype=np.int64))
                    if r is not None:
                        rows.append(r)
                r = _agg(np.arange(hcur * 60, g + 1, dtype=np.int64))
                if r is not None:
                    rows.append(r)
            if len(rows) < 30:
                val = None
            else:
                df = pd.DataFrame(rows, columns=["open", "high", "low",
                                                  "close", "volume"])
                val = _k10_conf_eval(df)
        except Exception:
            val = None
        conf_cache[key] = val
        return val

    def _gday_of(jj):
        try:
            return int(twm._global_of(int(jj), idx_map, base_global)) // 1440
        except Exception:
            return int(jj) // 1440

    def _close_one(pos, px, kind, j):
        nonlocal cash, rot_next
        qty = float(pos["qty"])
        basis = float(pos.get("notional") or ticket)
        _rrot = rotate_on
        proceeds = qty * float(px) * fee_keep
        cash += proceeds
        st["_cash"] = cash
        net_cents = int(round((proceeds - basis) * 100.0))
        if loss_guard_on and _K10_STATS is not None:
            _lgd = _gday_of(j)
            if _K10_STATS.get("loss_guard_day") != _lgd:
                _K10_STATS["loss_guard_day"] = int(_lgd)
                _K10_STATS["loss_guard_count"] = 0
            if net_cents < 0:
                _K10_STATS["loss_guard_count"] = int(
                    _K10_STATS.get("loss_guard_count") or 0) + 1
                if int(_K10_STATS["loss_guard_count"]) >= loss_guard_max:
                    _K10_STATS["loss_guard_block_day"] = int(_lgd)
        if coin_loss_skip and _K10_STATS is not None and net_cents < 0:
            _cl = _K10_STATS.get("coin_loss_day")
            if not isinstance(_cl, dict):
                _cl = {}
                _K10_STATS["coin_loss_day"] = _cl
            _cl[int(pos.get("ci"))] = _gday_of(j)
        _te = pos.get("tide_entry")
        if _te:
            counters["trades_tide_" + _te] = counters.get(
                "trades_tide_" + _te, 0) + 1
            counters["realized_cents_tide_" + _te] = counters.get(
                "realized_cents_tide_" + _te, 0) + net_cents
            if net_cents > 0:
                counters["wins_tide_" + _te] = counters.get(
                    "wins_tide_" + _te, 0) + 1
        if _K10_STATS is not None:
            _K10_STATS["closes"] += 1
            _K10_STATS["net_cents"] += net_cents
            _K10_STATS["closed_notional"] += basis
            if not isinstance(_K10_STATS.get("trades"), list):
                _K10_STATS["trades"] = []
            _K10_STATS["trades"].append({
                "entry_j": int(pos.get("entry_j", -1)),
                "entry_ts": int(pos.get("entry_ts", 0)),
                "entry_g": (None if pos.get("conf_g") is None else int(pos.get("conf_g"))),
                "ci": int(pos.get("ci", -1)),
                "pair": str(pos.get("pair") or ""),
                "slot": int(pos.get("slot", 0)),
                "conf": pos.get("conf_score"),
                "net_cents": int(net_cents),
                "exit": str(kind),
            })
            w = _K10_STATS["worst_trade_cents"]
            if w is None or net_cents < w:
                _K10_STATS["worst_trade_cents"] = net_cents
            if net_cents > 0:
                _K10_STATS["wins"] = int(_K10_STATS.get("wins") or 0) + 1
                _K10_STATS["win_cents"] = int(_K10_STATS.get("win_cents") or 0) + net_cents
            elif net_cents < 0:
                _K10_STATS["losses"] = int(_K10_STATS.get("losses") or 0) + 1
                _K10_STATS["loss_cents"] = int(_K10_STATS.get("loss_cents") or 0) + net_cents
            else:
                _K10_STATS["zero_net_trades"] = int(_K10_STATS.get("zero_net_trades") or 0) + 1
        wc = counters.get("worst_trade_cents")
        counters["worst_trade_cents"] = net_cents if wc is None else min(int(wc), net_cents)
        counters["trades"] = counters.get("trades", 0) + 1
        counters["trades_crash_bid"] = counters.get("trades_crash_bid", 0) + 1
        if net_cents > 0:
            counters["wins_crash_bid"] = counters.get("wins_crash_bid", 0) + 1
            counters["win_cents_crash_bid"] = counters.get("win_cents_crash_bid", 0) + net_cents
        elif net_cents < 0:
            counters["losses_crash_bid"] = counters.get("losses_crash_bid", 0) + 1
            counters["loss_cents_crash_bid"] = counters.get("loss_cents_crash_bid", 0) + net_cents
        else:
            counters["zero_net_trades_crash_bid"] = counters.get("zero_net_trades_crash_bid", 0) + 1
        counters["realized_cents_crash_bid"] = (
            counters.get("realized_cents_crash_bid", 0) + net_cents)
        counters["exits_" + kind] = counters.get("exits_" + kind, 0) + 1
        slot_block[int(pos.get("slot", 0))] = int(j) + 1
        if _rrot:
            try:
                _kc = coin_ci.index(int(pos.get("ci")))
            except Exception:
                _kc = -1
            rot_next = (int(_kc) + 1) % int(npairs)

    def _close_all(pos_list, prices, kind, j):
        for p, px in zip(list(pos_list), list(prices)):
            _close_one(p, px, kind, j)
        for p in list(pos_list):
            if p in positions:
                positions.remove(p)

    def _prices(pos_list, g, mode):
        out = []
        for p in pos_list:
            o, h, l, c, v, miss = _bar(p, g)
            if miss:
                out.append(float(p.get("_last_px") or p.get("entry_price") or 0.0))
            elif mode == "open":
                out.append(o)
            elif mode == "low":
                out.append(l)
            else:
                out.append(c)
        return out

    # Flat-minute candidate scan: crash-bid entries can only happen on a bar
    # where a coin's low trades through its crash bid and the hour's depth gate
    # admits the ticket. While flat we jump between these bars; open-position
    # minutes still run one by one. A global-tape signal mask is built once per
    # worker; random-day boot maps look it up and only recompute day-boundary
    # bars where the previous local bar is not the original g-1 bar.
    def _pred_sig(gs, gp):
        nn = int(gs.shape[0])
        if nn <= 0:
            return np.zeros(0, dtype=bool)
        vp = gp >= 0
        sig = np.zeros(nn, dtype=bool)
        for kk, ci in enumerate(coin_ci):
            oc = O[ci, gs].astype(np.float64)
            hc = H[ci, gs].astype(np.float64)
            lc = L[ci, gs].astype(np.float64)
            cc = C[ci, gs].astype(np.float64)
            miss = (oc <= 0.0) & (hc <= 0.0) & (lc <= 0.0) & (cc <= 0.0)
            prev = np.ones(nn, dtype=np.float64)
            if np.any(vp):
                prev[vp] = _LASTC[kk][gp[vp]]
            tick = float(ticks[kk])
            bid = np.floor(prev * (1.0 - x_pct / 100.0) / tick + 1e-9) * tick
            tol = 1e-12 * np.maximum(1.0, np.abs(bid))
            cond = (~miss) & vp & (prev > 0.0) & (lc <= bid - tick + tol)
            if depth_fill_on:
                cond &= (V[ci, gs].astype(np.float64) > 0.0)
            if depth_on and _K10_CAPS is not None:
                hh = gs // 60
                capk = _K10_CAPS[kk]
                inb = (hh >= 0) & (hh < capk.shape[0])
                capv = np.zeros(nn, dtype=np.float64)
                if np.any(inb):
                    capv[inb] = capk[hh[inb]]
                cond &= (capv + 1e-9 >= ticket)
            if rising_only and _RISING_MASK is not None:
                _rm = _RISING_MASK
                _rn = int(_rm.shape[0])
                _gv = (gs >= 0) & (gs < _rn)
                _gclip = np.clip(gs, 0, max(0, _rn - 1))
                cond &= _gv & _rm[_gclip]
            sig |= cond
        return sig

    def _scan_gs(gs, gp0):
        nn = int(gs.shape[0])
        if nn <= 0:
            return np.empty(0, dtype=np.int64)
        gp = np.empty(nn, dtype=np.int64)
        gp[0] = int(gp0)
        if nn > 1:
            gp[1:] = gs[:-1]
        return np.flatnonzero(_pred_sig(gs, gp)).astype(np.int64)

    nn = int(end_j) - int(start_j)
    if nn > 0:
        gkey = (round(float(x_pct), 8), float(ticket), bool(depth_on),
                bool(depth_fill_on), bool(rising_only))
        gsig = _GSIG_CACHE.get(gkey)
        if gsig is None:
            N0t = int(C.shape[1])
            gall = np.arange(N0t, dtype=np.int64)
            gsig = _pred_sig(gall, gall - 1)
            _GSIG_CACHE[gkey] = gsig
        if idx_map is not None:
            gs = np.asarray(idx_map[int(start_j):int(end_j)], dtype=np.int64)
            gp0 = (int(idx_map[int(start_j) - 1]) if int(start_j) > 0
                   else int(gs[0]) - 1)
        else:
            gs = np.arange(int(start_j) + int(base_global),
                           int(end_j) + int(base_global), dtype=np.int64)
            gp0 = int(gs[0]) - 1
        gp = np.empty(nn, dtype=np.int64)
        gp[0] = gp0
        if nn > 1:
            gp[1:] = gs[:-1]
        base = gsig[gs].copy()
        bmask = (gp != gs - 1) | (gp < 0)
        if np.any(bmask):
            base[bmask] = _pred_sig(gs[bmask], gp[bmask])
        cand = np.flatnonzero(base).astype(np.int64) + int(start_j)
    else:
        cand = np.empty(0, dtype=np.int64)
    cand_ptr = 0
    cand_len = int(cand.shape[0])
    j = start_j
    while j < end_j:
        if not positions:
            while cand_ptr < cand_len and int(cand[cand_ptr]) < int(j):
                cand_ptr += 1
            if cand_ptr >= cand_len or int(cand[cand_ptr]) > int(j):
                _stats_mark(cash)
                if cash >= target - EPS:
                    counters["passes"] = counters.get("passes", 0) + 1
                    st["open"] = []
                    return {"outcome": "target", "end_idx": int(max(start_j, j - 1)),
                            "balance": cash, "counters": counters}
                if cash <= floor + EPS:
                    counters["floor_hits"] = counters.get("floor_hits", 0) + 1
                    counters["floor_guard_cents"] = counters.get("floor_guard_cents", 0) + 1
                    st["open"] = []
                    return {"outcome": "loss", "end_idx": int(max(start_j, j - 1)),
                            "balance": cash, "counters": counters}
                if cand_ptr >= cand_len:
                    if _K10_CP_HORIZONS is not None:
                        for _h in sorted(_K10_CP_HORIZONS):
                            if int(j) < int(_h) <= int(end_j):
                                _cp_store(_h, cash, cash, False)
                    break
                jn = int(cand[cand_ptr])
                if _K10_CP_HORIZONS is not None:
                    _stop = min(jn, int(end_j))
                    for _h in sorted(_K10_CP_HORIZONS):
                        if int(j) < int(_h) <= int(_stop):
                            _cp_store(_h, cash, cash, False)
                j = jn
                if j >= end_j:
                    break
                if start_j > 0:
                    gprev = int(twm._global_of(j - 1, idx_map, base_global))
                else:
                    gprev = (int(twm._global_of(0, idx_map, base_global)) - 1
                             if j == 0 else int(twm._global_of(j - 1, idx_map, base_global)))
                for kk in range(npairs):
                    prev_close[kk] = (float(_LASTC[kk][gprev])
                                      if gprev >= 0 else None)
        g = int(twm._global_of(j, idx_map, base_global))

        if positions:
            opx = _prices(positions, g, "open")
            lpx = _prices(positions, g, "low")
            open_eq = cash + sum(float(p["qty"]) * px * fee_keep
                                 for p, px in zip(positions, opx))
            low_eq = cash + sum(float(p["qty"]) * px * fee_keep
                                for p, px in zip(positions, lpx))
            if open_eq <= floor + EPS:
                _close_all(positions, opx, "contest_floor", j)
                counters["floor_hits"] = counters.get("floor_hits", 0) + 1
                st["open"] = []
                _stats_mark(cash)
                return {"outcome": "loss", "end_idx": int(j),
                        "balance": cash, "counters": counters}
            if low_eq <= floor + EPS:
                denom = low_eq - open_eq
                alpha = ((floor - open_eq) / denom) if denom < -1e-12 else 1.0
                alpha = max(0.0, min(1.0, alpha))
                prices = [o + alpha * (l - o) for o, l in zip(opx, lpx)]
                _close_all(positions, prices, "contest_floor", j)
                counters["floor_hits"] = counters.get("floor_hits", 0) + 1
                st["open"] = []
                _stats_mark(cash)
                return {"outcome": "loss", "end_idx": int(j),
                        "balance": cash, "counters": counters}
            remaining = []
            for p in positions:
                o, h, l, c, v, miss = _bar(p, g)
                if miss:
                    counters["zero_bars_skipped"] = counters.get("zero_bars_skipped", 0) + 1
                    _zk = "zero_bars_skipped_" + str(coins[coin_ci.index(int(p["ci"]))])
                    counters[_zk] = counters.get(_zk, 0) + 1
                    remaining.append(p)
                    continue
                if c > 0.0:
                    p["_last_px"] = c
                entry = float(p["entry_price"])
                qty = float(p["qty"])
                entry_j = int(p["entry_j"])
                closed = False
                if j > entry_j:
                    _pgoal_pct = float(p.get("target_pct", target_pct))
                    _pgoal_usd = float(p.get("goal_usd") or 0.0)
                    _pstop_pct = float(p.get("stop_pct") or 0.0)
                    _phold = int(p.get("hold_min", hold_min))
                    if _pgoal_usd > 0.0 and qty > 0.0:
                        tgt_px = entry + _pgoal_usd / qty
                    else:
                        tgt_px = entry * (1.0 + _pgoal_pct / 100.0)
                    tol = 1e-12 * max(1.0, abs(tgt_px))
                    if _pstop_pct > 0.0:
                        stop_px = entry * (1.0 - _pstop_pct / 100.0)
                        stol = 1e-12 * max(1.0, abs(stop_px))
                        if l <= stop_px + stol:
                            _close_one(p, min(o, stop_px), "stop", j)
                            closed = True
                    if not closed and stop_bid_pct > 0.0:
                        _bid_px = float(p.get("limit_px") or entry)
                        _bidstop_px = _bid_px * (1.0 - stop_bid_pct / 100.0)
                        _bstol = 1e-12 * max(1.0, abs(_bidstop_px))
                        if l <= _bidstop_px + _bstol:
                            _close_one(p, min(o, _bidstop_px), "stop_bid", j)
                            closed = True
                    if not closed and h >= tgt_px - tol:
                        _close_one(p, max(o, tgt_px), "target", j)
                        closed = True
                    elif not closed and j >= entry_j + _phold:
                        _close_one(p, c, "time", j)
                        closed = True
                if not closed:
                    remaining.append(p)
            positions = remaining

        cpx = _prices(positions, g, "close") if positions else []
        eq_close = cash + sum(float(p["qty"]) * px * fee_keep
                              for p, px in zip(positions, cpx))
        _stats_mark(eq_close)
        if eq_close >= target - EPS:
            if positions:
                counters["target_marks"] = counters.get("target_marks", 0) + len(positions)
                _close_all(positions, cpx, "target_mark", j)
            counters["passes"] = counters.get("passes", 0) + 1
            st["open"] = []
            _stats_mark(cash)
            return {"outcome": "target", "end_idx": int(j),
                    "balance": cash, "counters": counters}
        if eq_close <= floor + EPS:
            had_pos = bool(positions)
            if positions:
                _close_all(positions, cpx, "contest_floor", j)
            counters["floor_hits"] = counters.get("floor_hits", 0) + 1
            if not had_pos:
                counters["floor_guard_cents"] = counters.get("floor_guard_cents", 0) + 1
            st["open"] = []
            _stats_mark(cash)
            return {"outcome": "loss", "end_idx": int(j),
                    "balance": cash, "counters": counters}

        tide_state_name = None
        tide_cap = slots
        arm_t_on = False
        try:
            arm_t_on = (bool(twm._META.get("arm_T")) or
                        str(os.environ.get("TWIN_ARM_T", "")).strip().lower()
                        in ("1", "true", "on", "yes"))
        except Exception:
            arm_t_on = False
        if arm_t_on and hasattr(twm, "_twin_tide_at") and hasattr(twm, "_twin_tide_slots"):
            try:
                rd = twm._twin_tide_at(int(g))
                tide_state_name = str(rd.get("state") or "FLAT").upper()
                _tk = str(twm._META.get("tier_key") or os.environ.get("K10_TIER") or "")
                lim = int(twm._twin_tide_slots(_tk, tide_state_name))
                tide_cap = max(0, min(int(slots), lim))
                counters["bids_tide_" + tide_state_name] = (
                    counters.get("bids_tide_" + tide_state_name, 0) + 1)
            except Exception:
                counters["arm_t_error"] = counters.get("arm_t_error", 0) + 1
                tide_state_name = "FLAT"
                tide_cap = 1
        elif slots_by_tide:
            tcode = 0
            if _TIDE_STATE is not None and 0 <= int(g) < int(_TIDE_STATE.shape[0]):
                tcode = int(_TIDE_STATE[int(g)])
            tide_state_name = ("FLAT", "RISING", "OUT")[tcode]
            # slots_by_tide order is RISING, FLAT, OUT
            tide_cap = int(slots_by_tide[0] if tcode == 1 else
                           (slots_by_tide[1] if tcode == 0 else slots_by_tide[2]))
            tide_cap = max(0, min(int(slots), int(tide_cap)))
            counters["bids_tide_" + tide_state_name] = (
                counters.get("bids_tide_" + tide_state_name, 0) + 1)
        if rising_only and tide_state_name != "RISING":
            tide_cap = 0
        if loss_guard_on and _K10_STATS is not None:
            _bd = _K10_STATS.get("loss_guard_block_day")
            if _bd is not None and int(_bd) == int(g) // 1440:
                tide_cap = 0
        open_slots = set(int(p.get("slot", 0)) for p in positions)
        free = [s for s in range(tide_cap) if s not in open_slots
                and int(slot_block.get(s, -1)) <= j]
        if free:
            open_coins = set(int(p["ci"]) for p in positions)
            if rotate_on:
                _scan_k = [(int(rot_next) + _rr) % int(npairs) for _rr in range(int(npairs))]
            else:
                _scan_k = list(range(int(npairs)))
            for k in _scan_k:
                ci = coin_ci[k]
                if not free:
                    break
                if int(ci) in open_coins:
                    continue
                if coin_loss_skip and _K10_STATS is not None:
                    _cld = _K10_STATS.get("coin_loss_day")
                    if isinstance(_cld, dict) and int(_cld.get(int(ci), -1)) == int(g) // 1440:
                        counters["coin_loss_day_skips"] = counters.get(
                            "coin_loss_day_skips", 0) + 1
                        continue
                pc = prev_close[k]
                if pc is None or pc <= 0.0:
                    continue
                o, h, l, c, v, miss = _bar({"ci": ci}, g)
                if miss:
                    continue
                px = twm._crash_bid_fill(pc, o, h, l, c, x_pct, ticks[k])
                if px is None:
                    continue
                if depth_on:
                    cap = _cap_for(k, g)
                    if cap + 1e-9 < ticket:
                        counters["crash_bid_depth_skips"] = counters.get(
                            "crash_bid_depth_skips", 0) + 1
                        dk = "crash_bid_depth_skips_" + coins[k]
                        counters[dk] = counters.get(dk, 0) + 1
                        continue
                if depth_fill_on:
                    fr = _depth_fill(px, h, v, ticket)
                    if fr is None:
                        counters["crash_bid_depth_empty"] = counters.get(
                            "crash_bid_depth_empty", 0) + 1
                        continue
                    qty, cost, fpx = fr
                else:
                    qty = ticket / px
                    cost = ticket
                    fpx = px
                if cost <= 0.0 or qty <= 0.0:
                    continue
                if cash < cost - 1e-12:
                    counters["crash_bid_insufficient_cash"] = counters.get(
                        "crash_bid_insufficient_cash", 0) + 1
                    break
                slot = free.pop(0)
                cash -= cost
                st["_cash"] = cash
                ratio = cost / ticket if ticket > 0 else 0.0
                cc = (fpx - pc) / pc * 100.0 if pc > 0 else 0.0
                impact_pct = ((fpx - px) / px * 100.0) if px > 0 else 0.0
                partial = ratio < 1.0 - 1e-9
                _conf_val = (_conf_at(int(ci), int(j), int(g))
                             if record_conf else None)
                pos = {
                    "pair": pairs[k], "ci": int(ci),
                    "entry_price": float(fpx),
                    "qty": float(qty),
                    "notional": float(cost),
                    "entry_ticket": float(ticket),
                    "limit_px": float(px),
                    "entry_mid": float(pc),
                    "fill_cost_cents_per_dollar": float(cc),
                    "fill_impact_pct": float(impact_pct),
                    "fill_ratio": float(ratio),
                    "fill_partial": bool(partial),
                    "entry_j": int(j),
                    "entry_ts": int(ts_base + j * 60),
                    "_source": "crash_bid",
                    "entry_fill_source": "crash_bid_limit_depth",
                    "slot": int(slot), "_last_px": float(fpx),
                    "tide_entry": tide_state_name,
                    "conf_score": _conf_val,
                    "conf_g": int(g),
                }
                _pos_goal_pct = float(target_pct)
                _pos_stop_pct = 0.0
                _pos_hold = int(hold_min)
                _pos_goal_usd = 0.0
                if arm_b_on:
                    _m = coin_models.get(coins[k])
                    if isinstance(_m, dict):
                        _pos_goal_pct = float(_m.get("goal_pct", target_pct))
                        _pos_stop_pct = float(_m.get("stop_pct", 0.0))
                        _pos_hold = int(_m.get("hold_min", hold_min))
                        counters["coin_model_entries"] = counters.get("coin_model_entries", 0) + 1
                elif goal_usd_global > 0.0:
                    _pos_goal_usd = float(goal_usd_global)
                pos["target_pct"] = _pos_goal_pct
                pos["stop_pct"] = _pos_stop_pct
                pos["hold_min"] = _pos_hold
                pos["goal_usd"] = _pos_goal_usd
                if len(positions) > 0:
                    counters["entries_while_open"] = counters.get(
                        "entries_while_open", 0) + 1
                positions.append(pos)
                _K10_STATS["max_open"] = max(int(_K10_STATS.get("max_open") or 0),
                                             len(positions))
                open_coins.add(int(ci))
                counters["entries"] = counters.get("entries", 0) + 1
                counters["entries_crash_bid"] = counters.get("entries_crash_bid", 0) + 1
                counters["entries_by_slot_%d" % int(slot)] = (
                    counters.get("entries_by_slot_%d" % int(slot), 0) + 1)
                if tide_state_name:
                    counters["entries_tide_" + tide_state_name] = (
                        counters.get("entries_tide_" + tide_state_name, 0) + 1)
                if partial:
                    counters["entries_partial_fill"] = counters.get("entries_partial_fill", 0) + 1
                _ek = "entries_crash_bid_" + coins[k]
                counters[_ek] = counters.get(_ek, 0) + 1
                if _K10_STATS is not None:
                    _last_fj = _K10_STATS.get("last_fill_j")
                    if _last_fj is not None:
                        _gap = max(0, int(j) - int(_last_fj))
                        _K10_STATS["fill_gap_sum_min"] = float(_K10_STATS.get("fill_gap_sum_min") or 0.0) + float(_gap)
                        _K10_STATS["fill_gap_count"] = int(_K10_STATS.get("fill_gap_count") or 0) + 1
                    else:
                        _K10_STATS["first_fill_j"] = int(j)
                    _K10_STATS["last_fill_j"] = int(j)
                    _K10_STATS["entries"] = int(_K10_STATS.get("entries") or 0) + 1
                    if partial:
                        _K10_STATS["partial_entries"] = int(_K10_STATS.get("partial_entries") or 0) + 1
                    _K10_STATS["filled_notional"] = float(_K10_STATS.get("filled_notional") or 0.0) + cost
                    _K10_STATS["fill_cost_den"] = float(_K10_STATS.get("fill_cost_den") or 0.0) + cost
                    _K10_STATS["fill_cost_num"] = float(_K10_STATS.get("fill_cost_num") or 0.0) + cost * cc
                    _K10_STATS["fill_cost_simple_sum"] = float(_K10_STATS.get("fill_cost_simple_sum") or 0.0) + cc
                    _K10_STATS["fill_cost_count"] = int(_K10_STATS.get("fill_cost_count") or 0) + 1
                    _K10_STATS["impact_num"] = float(_K10_STATS.get("impact_num") or 0.0) + cost * impact_pct
                    _K10_STATS["fill_ratio_sum"] = float(_K10_STATS.get("fill_ratio_sum") or 0.0) + ratio
            if positions:
                cpx2 = _prices(positions, g, "close")
                eq2 = cash + sum(float(p["qty"]) * px * fee_keep
                                 for p, px in zip(positions, cpx2))
                _stats_mark(eq2)

        if _K10_CP_HORIZONS is not None and (int(j) + 1) in _K10_CP_HORIZONS:
            _cp_store(int(j) + 1, _raw_end_bal(g), cash, bool(positions))
        _refresh_prev(g)
        j += 1

    bal = cash
    if positions:
        gi = int(twm._global_of(max(start_j, end_j - 1), idx_map, base_global))
        for p in positions:
            ci = int(p["ci"])
            cl = float(C[ci, gi])
            if twm._bar_is_missing(float(O[ci, gi]), float(H[ci, gi]),
                                   float(L[ci, gi]), cl):
                cl = twm._last_valid_close(ci, gi,
                                           fallback=float(p.get("entry_price") or 0.0))
            bal += float(p["qty"]) * cl * fee_keep
    _stats_mark(bal)
    st["_cash"] = cash
    st["open"] = positions
    return {"outcome": "unresolved", "end_idx": int(end_j) - 1,
            "balance": bal, "counters": counters}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", required=True)
    ap.add_argument("--slots", type=int, required=True)
    ap.add_argument("--ticket", type=float, required=True)
    ap.add_argument("--depth", type=int, default=1)
    ap.add_argument("--depth-fill", type=int, default=1)
    ap.add_argument("--x", type=float, default=5.0)
    ap.add_argument("--target", type=float, default=4.0)
    ap.add_argument("--hold", type=int, default=480)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--metrics-dir", required=True)
    ap.add_argument("--start-days", default="")
    args = ap.parse_args()
    os.environ["K10_SLOTS"] = str(args.slots)
    os.environ["K10_TICKET"] = str(args.ticket)
    os.environ["K10_DEPTH"] = str(args.depth)
    os.environ["K10_DEPTH_FILL"] = str(args.depth_fill)
    os.environ["K10_METRICS_DIR"] = args.metrics_dir
    os.makedirs(args.metrics_dir, exist_ok=True)
    tw._pool_init_worker = k10_pool_init
    tw.worker_det_pair = k10_worker_det_pair
    tw.worker_bootstrap = k10_boot_one
    tw.worker_bootstrap_group = k10_boot_group
    tw._run_crash_bid_window = k10_run_window
    tw.run_full(tiers=[args.tier], paths=list(tw.ALL_PATHS),
                out_json=Path(args.out_json), max_mult=8, write_report=False,
                exit_mode=None, entry_model="push", learners_on=True,
                entry_mode="crash-bid",
                crash_bid_x=args.x,
                crash_bid_target=args.target, crash_bid_hold=args.hold,
                crash_bid_ticket=args.ticket,
                start_days=([int(x.strip()) for x in args.start_days.split(",")]
                            if args.start_days else None))


if __name__ == "__main__":
    main()
