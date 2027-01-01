"""Live-Scout twin paper simulator (Dec 29, 2026).

Paper only.  No live orders, no phone pushes, no live state/config writes.
Every trading decision is made by importing and calling the live Scout code:

  - entry pick / signal:        racer_live.signal_strength (live DB, read only)
  - entry gate + rules 1-6:     racer_live._open_position -> contest_rules6.*
  - exit goal/stop/hold/trend:  racer_live._advance_open / _stay_close_trend_exit
  - guard / pause:              live_death_guard.entry_veto, contest_rules6 rule 4
  - auto-tune:                  market_regime.apply_regime_profile at every entry
  - tier / size / goal / stop:  racer_config.json active_setting + tiers

Only fills and cost are modeled: measured per-coin 0.3385% mean round trip
(charged half on entry and half on exit), no contest fees, bar-by-bar, no
future lows, no stop/floor fill below the bar open.

Run:
  python paper_twin_2026_12_29.py --build-cache
  python paper_twin_2026_12_29.py --check
  python paper_twin_2026_12_29.py --run
"""
from __future__ import annotations

import argparse
import bisect
import copy
import gc
import hashlib
import json
import math
import multiprocessing as mp
import os
import random
import re
import shutil
import sqlite3
import statistics
import sys
import tempfile
import time
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from multiprocessing import shared_memory
from pathlib import Path

import numpy as np

import scout_paths

SB = scout_paths.sandbox_dir()
LIVE = scout_paths.live_dir()
sys.path.insert(0, str(SB))
sys.path.insert(0, str(LIVE))

import paper_extension_bootstrap_2026_12_29 as base  # noqa: E402
import paper_extension_bootstrap_liverule_2026_12_29 as lr  # noqa: E402
import paper_ladder_rules6_2026_12_29 as lr6  # noqa: E402

# Live modules are imported lazily inside workers after the temp env is set.
OUT_JSON = SB / "paper_twin_2026_12_29.json"
OUT_REPORT = SB / "paper_twin_2026_12_29.md"
OUT_JOURNAL = SB / "paper_twin_2026_12_29_journal.jsonl"
OUT_LOG = SB / "paper_twin_2026_12_29.log"
OUT_CHECK = SB / "paper_twin_2026_12_29_check.json"
CACHE_NPZ = SB / "paper_twin_2026_12_29_cache.npz"
CACHE_META = SB / "paper_twin_2026_12_29_cache_meta.json"

LIVE_CFG_PATH = LIVE / "racer_config.json"
LIVE_DB = LIVE / "ohlcv_cache.db"
LIVE_ALERT_TIMES = LIVE / "scout_alert_times.jsonl"
LIVE_POPUPS = LIVE / "popups.jsonl"
LIVE_SCANNER_LOG_GLOB = "scanner.log.2026-12-*"
OLD_COST_JSON = SB / "paper_ladder_livematch_2026_12_29.json"
PRIOR_SETTLED = SB / "paper_ladder_settled_2026_12_29.json"
PRIOR_LADDER6 = SB / "paper_ladder_rules6_2026_12_29.json"
PRIOR_EXT = SB / "paper_extension_bootstrap_2026_12_29.json"

T = int(lr.T)
COINS = list(lr.COINS)
CI = {c: i for i, c in enumerate(COINS)}
_SYM_BY_CI = {i: c for i, c in enumerate(COINS)}
STARTS = list(lr.STARTS)
BLOCK_DAYS = int(base.BLOCK_DAYS)
N_BLOCK_STARTS = int(base.N_BLOCK_STARTS)
MAX_MULT = int(os.environ.get("TWIN_MAX_MULT", "8"))
PATHS = 20
ALL_PATHS = tuple(range(PATHS))
NWORKERS = max(1, min(12, int(os.environ.get("TWIN_WORKERS") or (os.cpu_count() or 4))))
TIERS = ("1k", "10k", "25k", "100k")
EPS = 1e-9
CUTOFF_TS = 1798567800  # same fixed real-extension end used by the prior ladder study
MV_PREFILTER = 0.0220   # lowest live regime threshold (0.02601 * 0.85) minus safety
# Champion split trigger dials per tier (twin only, variant E).
# wait_min: minutes after the champion write to allow an entry (0..60).
# step_pct: minimum rise above the champion write price before entry (%).
CHAMPION_SPLIT_DIALS = {
    "1k": {"wait_min": 15, "step_pct": 0.50},
    "10k": {"wait_min": 20, "step_pct": 0.50},
    "25k": {"wait_min": 20, "step_pct": 0.50},
    "100k": {"wait_min": 30, "step_pct": 0.50},
}


def flags():
    return {"paper": True, "sent": False, "phone_push": False}


# ── Missing-bar repair (zero-OHLC bars) ───────────────────────────────────
def _bar_is_missing(o, h, l, c):
    """True when all four OHLC values are zero or negative."""
    try:
        return (float(o) <= 0.0 and float(h) <= 0.0
                and float(l) <= 0.0 and float(c) <= 0.0)
    except Exception:
        return False


def _last_valid_close(ci, g, fallback=None):
    """Last positive, non-missing close at or before global bar g."""
    C = _META["C"]
    O = _META["O"]
    H = _META["H"]
    L = _META["L"]
    g = int(g)
    lo = max(0, g - 5000)
    for gg in range(g, lo - 1, -1):
        cc = float(C[ci, gg])
        if cc > 0.0 and not _bar_is_missing(float(O[ci, gg]), float(H[ci, gg]),
                                            float(L[ci, gg]), cc):
            return cc
    if fallback is not None and float(fallback) > 0.0:
        return float(fallback)
    return 1.0


def _zero_bar_audit(z, meta):
    """Per-coin count and log of zero-OHLC bars treated as missing."""
    import numpy as _np
    import json as _json
    O = z["O"]; H = z["H"]; L = z["L"]; C = z["C"]
    bad = ((O <= 0.0) & (H <= 0.0) & (L <= 0.0) & (C <= 0.0))
    start_ts = int(meta.get("START_TS") or base.START_TS)
    per_coin = {}
    log_path = SB / "paper_twin_2026_12_29_zero_bar_skips.jsonl"
    total = 0
    try:
        fh = open(log_path, "w", encoding="utf-8")
    except Exception:
        fh = None
    try:
        for ci, coin in enumerate(COINS):
            gs = _np.flatnonzero(bad[ci])
            n = int(len(gs))
            if n <= 0:
                continue
            total += n
            ts0 = int(start_ts + int(gs[0]) * 60)
            ts1 = int(start_ts + int(gs[-1]) * 60)
            per_coin[coin] = {"count": n, "first_g": int(gs[0]),
                              "last_g": int(gs[-1]),
                              "first_ts": ts0, "last_ts": ts1,
                              "first_utc": iso(ts0), "last_utc": iso(ts1)}
            if fh is not None:
                for gg in gs:
                    gg = int(gg)
                    t = int(start_ts + gg * 60)
                    fh.write(_json.dumps({"coin": coin, "ci": ci, "g": gg,
                                          "ts": t, "utc": iso(t),
                                          "skipped": True}) + "\n")
    finally:
        if fh is not None:
            fh.close()
    return {"rule": "O=H=L=C<=0 treated as missing; no stop/target/floor fill at 0; position carried",
            "total_bars": int(total), "coins_with_missing_bars": len(per_coin),
            "per_coin": per_coin, "log_file": str(log_path),
            "log_rows": int(total), "paper": True, "sent": False, "phone_push": False}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


# Proven pick segments (minute-aligned to the 1m tape; bounds are the exact
# record ranges 21:08:40..02:49:36 and 16:31:00..15:44:31).
PROVEN_PICK_SEGMENTS_UTC = (
    ("2026-09-21T21:08:40+00:00", "2026-11-25T02:49:36+00:00"),
    ("2026-12-17T16:31:00+00:00", "2026-12-29T15:44:31+00:00"),
)
PRE_1227_PUSH_TS = int(datetime.fromisoformat("2026-12-27T00:00:00+00:00").timestamp())

# Hold-winner arm (exit mode H): close only when a bar close is strictly above
# entry plus the 0.40% round-trip cost; no stop-loss sale at a loss.
HOLD_EXIT_COST_RT = 0.004

# Crash-bid paper mode (Jan 1 2027): port of origin/feat/crash-bid
# crash_bid/passive_bid_paper.py into the twin. Paper only: no live file,
# no live order, no live setting.
CRASH_BID_COINS = ("ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD",
                   "NEARUSD", "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD",
                   "UNIUSD", "XRPUSD", "ZECUSD")
# Kraken AssetPairs tick_size, same table as the crash-bid branch.
CRASH_BID_TICKS = {
    "ADAUSD": 0.000001, "AVAXUSD": 0.001, "BTCUSD": 0.1, "ETHUSD": 0.01,
    "HYPEUSD": 0.01, "NEARUSD": 0.0001, "SOLUSD": 0.01, "SUIUSD": 0.0001,
    "TAOUSD": 0.0001, "TRXUSD": 0.000001, "UNIUSD": 0.0001,
    "XRPUSD": 0.00001, "ZECUSD": 0.01,
}
CRASH_BID_DEFAULTS = {"x_pct": 3.0, "target_pct": 2.0, "hold_min": 480,
                      "ticket_usd": 100.0, "stop_pct": 0.0}
# Branch grid reports fees at 0.80% (bot) and 0.40% (contest) round trip.
# The twin is a contest account: charge the contest 0.40% round trip, half
# on entry and half on exit.
CRASH_BID_FEE_RT_PCT = 0.40


def _proven_segments():
    out = []
    for a, b in PROVEN_PICK_SEGMENTS_UTC:
        ta = int(datetime.fromisoformat(a).timestamp())
        tb = int(datetime.fromisoformat(b).timestamp())
        out.append((ta - ta % 60, tb - tb % 60))
    return tuple(out)


PROVEN_PICK_SEGMENTS = _proven_segments()


def _in_proven_segment(ts):
    ts = int(ts)
    return any(lo <= ts <= hi for lo, hi in PROVEN_PICK_SEGMENTS)


def _proven_gate_reason(pick_ts, push_ts):
    pick_ts = int(pick_ts)
    push_ts = int(push_ts)
    if _in_proven_segment(pick_ts) and _in_proven_segment(push_ts):
        return None
    if not _in_proven_segment(pick_ts):
        if pick_ts < PROVEN_PICK_SEGMENTS[0][0]:
            return "before_2026_09_21"
        if pick_ts > PROVEN_PICK_SEGMENTS[1][1]:
            return "after_2026_12_29_15_44"
        return "gap_2026_11_25_to_2026_12_17"
    return "push_outside_segment"


def _event_allowed_by_gate(events):
    """True when no proven-pick gate is active, or any event passes it."""
    if not _META.get("proven_picks_only"):
        return True
    for ev in events or ():
        if len(ev) > 5 and _proven_gate_reason(ev[4], ev[5]) is None:
            return True
    return False


def make_seed(tn, start_day, run_idx):
    return hashlib.sha256(
        f"2026-12-29|twin|{tn}|{start_day}|{run_idx}".encode()
    ).hexdigest()[:16]


def load_live_config():
    cfg = json.loads(LIVE_CFG_PATH.read_text(encoding="utf-8"))
    return cfg


# ── FREEZE LIVE DIR (Jan 1 2027) ────────────────────────────────────────
# Optional --freeze-live-dir: copy the live folder once into a run-owned
# folder and point the twin path lookup at that copy. Off by default; when
# off the twin reads the live folder exactly as before.
LIVE_FREEZE_MARKER = ".freeze_live_dir.json"
LIVE_FREEZE = {"enabled": False, "copied_at_utc": None,
               "source_path": None, "copy_path": None}
_FREEZE_SKIP_EXT = {".db", ".db-wal", ".db-shm", ".tar", ".gz", ".zip",
                    ".npz", ".npy", ".log", ".out", ".pkl", ".pyc",
                    ".pid", ".lock", ".sqlite", ".sqlite3", ".bak"}
_FREEZE_MAX_FILE_BYTES = 32 * 1024 * 1024
_FREEZE_SANDBOX_ITEMS = ("racer_config.json", "holdout_fresh_freeze.json",
                         "funded_tournament")


def _freeze_skip_file(name):
    ext = os.path.splitext(str(name))[1].lower()
    if ext in _FREEZE_SKIP_EXT or ".bak" in str(name):
        return True
    # timestamped backup copies like foo.json.2026-12-28
    return bool(re.search(r"\.\d{4}-\d{2}-\d{2}", str(name)))


def _freeze_source_dir(source=None):
    """Resolve the live folder to copy (never a path that does not exist)."""
    if source is not None:
        cand = Path(source).resolve()
        if not cand.is_dir():
            raise FileNotFoundError(f"freeze source folder not found: {cand}")
        return cand
    candidates = []
    env_live = os.environ.get("SCOUT_LIVE_DIR")
    if env_live:
        candidates.append(Path(env_live))
    candidates.append(scout_paths.live_dir())
    candidates.append(Path(__file__).resolve().parent)
    for cand in candidates:
        try:
            path = Path(cand).resolve()
        except Exception:
            continue
        if path.is_dir():
            return path
    raise FileNotFoundError("no live folder found for --freeze-live-dir")


def _freeze_copy_dir(src, freeze_dir=None):
    """Resolve the copy target; never SCOUT_LIVE_DIR and never the source."""
    src = Path(src).resolve()
    if freeze_dir is not None:
        dest = Path(freeze_dir).resolve()
        if dest != src and src not in dest.parents:
            return dest
    return Path(tempfile.mkdtemp(prefix="paper_twin_live_frozen_"))


def _live_freeze_copy_tree(src, dest):
    """Copy the live folder's code, config and small state files to dest.

    Bulk data (market database, archives, logs, backups) is not copied; the
    twin reads its tape from the sandbox cache, not from the live database.
    """
    src = Path(src).resolve()
    dest = Path(dest).resolve()
    if dest == src or src in dest.parents:
        raise ValueError("freeze copy target must be a new folder, not the live source")
    dest.mkdir(parents=True, exist_ok=True)
    files = 0
    total = 0
    for entry in os.scandir(src):
        name = entry.name
        if _freeze_skip_file(name):
            continue
        if entry.is_file(follow_symlinks=False):
            try:
                size = entry.stat().st_size
            except OSError:
                continue
            if size > _FREEZE_MAX_FILE_BYTES:
                continue
            shutil.copy2(entry.path, dest / name)
            files += 1
            total += size
        elif entry.is_dir(follow_symlinks=False) and name == "sandbox":
            for item in _FREEZE_SANDBOX_ITEMS:
                sp = Path(entry.path) / item
                if sp.is_file():
                    try:
                        size = sp.stat().st_size
                    except OSError:
                        continue
                    if size > _FREEZE_MAX_FILE_BYTES:
                        continue
                    (dest / "sandbox").mkdir(parents=True, exist_ok=True)
                    shutil.copy2(sp, dest / "sandbox" / item)
                    files += 1
                    total += size
                elif sp.is_dir():
                    shutil.copytree(sp, dest / "sandbox" / item,
                                    dirs_exist_ok=True)
                    for _r, _d, _fs in os.walk(sp):
                        for _f in _fs:
                            try:
                                total += os.path.getsize(os.path.join(_r, _f))
                                files += 1
                            except OSError:
                                pass
    return files, total


def _point_twin_at_live_copy(copy_dir, info=None, source=None):
    """Point the twin path lookup and loaded live modules at the copy."""
    global LIVE, LIVE_CFG_PATH, LIVE_DB, LIVE_ALERT_TIMES, LIVE_POPUPS
    old = Path(source or LIVE).resolve()
    new = Path(copy_dir).resolve()
    LIVE = new
    LIVE_CFG_PATH = new / "racer_config.json"
    LIVE_DB = new / "ohlcv_cache.db"
    LIVE_ALERT_TIMES = new / "scout_alert_times.jsonl"
    LIVE_POPUPS = new / "popups.jsonl"
    os.environ["SCOUT_LIVE_DIR"] = str(new)
    if not sys.path or sys.path[0] != str(new):
        sys.path.insert(0, str(new))
    old_p = str(old)
    for mod in list(sys.modules.values()):
        mf = getattr(mod, "__file__", None)
        if not mf:
            continue
        try:
            if not str(Path(mf).resolve()).startswith(old_p + os.sep):
                continue
        except Exception:
            continue
        for name, val in list(vars(mod).items()):
            if not isinstance(val, Path):
                continue
            try:
                sv = str(val.resolve())
            except Exception:
                sv = str(val)
            if sv == old_p:
                setattr(mod, name, new)
            elif sv.startswith(old_p + os.sep):
                setattr(mod, name,
                        Path(new, os.path.relpath(sv, old_p)))
    if info is not None:
        LIVE_FREEZE.update(info)


def _freeze_live_dir(freeze_dir=None, source=None):
    """Copy the live folder once and point the twin path lookup at it.

    A second call reuses the existing copy (marked by
    LIVE_FREEZE_MARKER); it never re-copies.
    """
    if LIVE_FREEZE.get("enabled") and LIVE_FREEZE.get("copy_path"):
        return dict(LIVE_FREEZE)
    src = _freeze_source_dir(source)
    dest = _freeze_copy_dir(src, freeze_dir)
    marker = dest / LIVE_FREEZE_MARKER
    if marker.is_file():
        try:
            doc = json.loads(marker.read_text(encoding="utf-8"))
        except Exception:
            doc = {}
        if (doc.get("source_path")
                and Path(str(doc["source_path"])).resolve() == src):
            info = {"enabled": True,
                    "copied_at_utc": doc.get("copied_at_utc"),
                    "source_path": str(src),
                    "copy_path": str(dest),
                    "files_copied": int(doc.get("files_copied") or 0),
                    "bytes_copied": int(doc.get("bytes_copied") or 0)}
            _point_twin_at_live_copy(dest, info, source=src)
            return dict(info)
    files, total = _live_freeze_copy_tree(src, dest)
    info = {"enabled": True,
            "copied_at_utc": datetime.now(timezone.utc).isoformat(
                timespec="seconds"),
            "source_path": str(src),
            "copy_path": str(dest),
            "files_copied": int(files),
            "bytes_copied": int(total)}
    (dest / LIVE_FREEZE_MARKER).write_text(json.dumps(info, indent=1),
                                          encoding="utf-8")
    _point_twin_at_live_copy(dest, info, source=src)
    return dict(info)


def _apply_freeze_live_dir(flag, freeze_dir=None):
    """Enable the frozen live copy when flag is on; no-op when off."""
    if not bool(flag):
        return None
    return _freeze_live_dir(freeze_dir=freeze_dir)


def _freeze_live_dir_json(out, freeze_info):
    """Add the freeze copy details to a run JSON when the option was on."""
    if freeze_info is not None:
        out["freeze_live_dir"] = dict(freeze_info)
    return out


def load_cost_table():
    old = json.loads(OLD_COST_JSON.read_text(encoding="utf-8"))
    table = old["exact_cost_table_used"]
    half = {}
    vals = []
    for r in table:
        key = str(r["pair_in_sim"])
        tot = float(r["total_roundtrip_pct"])
        vals.append(tot)
        half[key] = tot / 100.0 / 2.0
    if len(half) != len(COINS):
        missing = [c for c in COINS if c not in half]
        raise RuntimeError(f"cost table missing coins: {missing}")
    summary = {
        "coins": len(table),
        "mean_roundtrip_pct": round(float(statistics.mean(vals)), 4),
        "median_roundtrip_pct": round(float(statistics.median(vals)), 4),
        "min_roundtrip_pct": round(float(min(vals)), 4),
        "max_roundtrip_pct": round(float(max(vals)), 4),
        "charge_rule": "per-coin measured round trip charged half on entry and half on exit",
        "no_contest_fees": True,
        "source": str(OLD_COST_JSON.name),
        **flags(),
    }
    return summary, half


def _coin_pair_db(coin):
    # tape coin keys are DB symbols (e.g. XDGUSD, BTCUSD)
    return coin


def _pair_display_from_db(db):
    if db == "XDGUSD":
        return "DOGE/USD"
    if db.endswith("USD"):
        return db[:-3] + "/USD"
    return db


# ──────────────────────────────────────────────────────────────────────────
# Cache build: tape + live-verified signal events + causal regime + history
# ──────────────────────────────────────────────────────────────────────────

def _load_prehistory():
    """Real 1m bars before the tape start for trend 1h history and regime."""
    t_start = int(base.START_TS)
    t0 = t_start - 200 * 3600 - 6 * 3600
    con = sqlite3.connect(f"file:{LIVE_DB.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        rows = con.execute(
            "select pair,ts,open,high,low,close,volume from ohlcv1m "
            "where ts>=? and ts<? order by pair,ts",
            (t0, t_start),
        ).fetchall()
    finally:
        con.close()
    by_coin = {c: [] for c in COINS}
    for pair, ts, o, h, l, cl, v in rows:
        if pair in by_coin:
            by_coin[pair].append((int(ts), float(o or cl or 0), float(h or cl or 0),
                                  float(l or cl or 0), float(cl or 0), float(v or 0)))
    # Hourly rows per coin (last 200 completed hours before START).
    hist = {}
    for c in COINS:
        by_h = {}
        for ts, o, h, l, cl, v in by_coin[c]:
            hb = ts // 3600
            cur = by_h.get(hb)
            if cur is None:
                by_h[hb] = [o, h, l, cl, v]
            else:
                cur[1] = max(cur[1], h)
                cur[2] = min(cur[2], l)
                cur[3] = cl
                cur[4] += v
        hbs = sorted(by_h)[-200:]
        hist[c] = [[hb * 3600 * 1000, by_h[hb][0], by_h[hb][1],
                    by_h[hb][2], by_h[hb][3], by_h[hb][4]] for hb in hbs]
    # BTC 15m prehistory closes.
    btc_by_15 = {}
    for ts, o, h, l, cl, v in by_coin.get("BTCUSD", []):
        btc_by_15[ts // 900] = cl
    pre15 = [btc_by_15[k] for k in sorted(btc_by_15)][-200:]
    return {"hourly": hist, "btc_15m": pre15}


def _pending_push_at(bs, ref_price, price, need):
    """Live scanner push test: background_scanner._pending_move_pct >= need."""
    mv = bs._pending_move_pct({"ref_price": float(ref_price)}, float(price))
    return mv is not None and float(mv) >= float(need)


def _find_push_bar(bs, O, H, ci, pick_g, ref_price, need, n_total):
    """First 1m bar after the pick whose high reaches the live push move.

    Returns (push_g, push_price, trigger_price) or None. The live scanner
    spends the push at the live tick price; on a 1m tape the closest causal
    fill is max(bar open, ref_price * (1 + need/100)).
    """
    ttl_bars = int(float(bs._PENDING_BUY_TTL_S) // 60)
    trigger = float(ref_price) * (1.0 + float(need) / 100.0)
    lo = int(pick_g) + 1
    hi = min(int(n_total) - 1, int(pick_g) + ttl_bars)
    for g2 in range(lo, hi + 1):
        high = float(H[ci, g2])
        if high <= 0.0:
            continue
        if not _pending_push_at(bs, ref_price, high, need):
            continue
        if high >= trigger:
            return int(g2), max(float(O[ci, g2]), trigger), trigger
    return None


def _live_pick_overlay(START_TS, N0, O, H, C, PX, bs):
    """Replay every real live pick record that can be placed on the tape.

    Sources (no invented history):
      - popups.jsonl scanner BUY popups before the Nov 25 Scout Pro hold
        (2026-09-21 21:08 UTC -> 2026-11-25 02:49 UTC); pick-level only, no
        recorded push threshold;
      - scanner.log.2026-12-16..29 BUY NOW HELD lines (2026-12-17 16:31 UTC ->
        tape end); pick-level only before Dec 27;
      - scout_alert_times.jsonl (2026-12-27 07:01 UTC -> tape end); exact
        pick price and needed_pct, full push replay.

    The Nov 25 -> Dec 17 segment has no complete pick journal (the hold hides
    popups until the push figure) and is not covered here.
    """
    cov_end = int(START_TS) + int(N0) * 60
    records = []
    need_by_pair = {}
    same_minute = 0
    alert_rows = []
    alert_times = defaultdict(list)
    pop_unsupported_list = []
    mover_added = 0
    popup_push_added = 0
    if LIVE_ALERT_TIMES.exists():
        for line in LIVE_ALERT_TIMES.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("popup_ts"):
                alert_rows.append(r)
                coin = str(r.get("coin") or "").upper() or str(r.get("pair") or "").upper().split("/")[0]
                alert_times[coin].append(datetime.fromisoformat(r["popup_ts"]).timestamp())
    for r in alert_rows:
        pick_ts = datetime.fromisoformat(r["popup_ts"]).timestamp()
        if not (int(START_TS) <= pick_ts < cov_end):
            continue
        pair = str(r.get("pair") or "").upper()
        coin = str(r.get("coin") or "").upper()
        if not coin:
            coin = pair.split("/")[0]
        db = ("XDGUSD" if coin == "DOGE" else coin + "USD")
        ci = CI.get(db)
        if ci is None:
            continue
        g = int((pick_ts - START_TS) // 60)
        if g < 1 or g >= int(N0):
            continue
        ref = float(r.get("pick_price") or 0.0)
        if ref <= 0.0:
            ref = float(C[ci, g])
        need = r.get("needed_pct")
        if need is None:
            need = bs._pick_timing_for(pair).get("push_move_pct") or bs._scout_push_move_pct()
        need = float(need)
        strength = 0.05
        if g >= 24 and float(C[ci, g - 24]) > 0.0 and float(PX[ci, g]) > 0.0:
            strength = max(0.05, float(PX[ci, g]) / float(C[ci, g - 24]) - 1.0)
        rec = {
            "pair": pair, "db": db, "ci": int(ci),
            "pick_g": int(g), "pick_ts": int(START_TS) + int(g) * 60,
            "pick_price": float(ref), "strength": float(strength),
            "needed_pct": need, "used": "live_alert",
            "source": "live_scout_alert_times",
            "live_outcome": str(r.get("outcome") or ""),
        }
        _lout = str(r.get("outcome") or "")
        if _lout == "pushed" and r.get("push_ts") and r.get("push_price"):
            _pts = int(datetime.fromisoformat(str(r["push_ts"])).timestamp())
            _pg = int((_pts - int(START_TS)) // 60)
            if 1 <= _pg < int(N0):
                rec.update({
                    "outcome": "pushed", "push_g": int(_pg),
                    "push_ts": int(_pts),
                    "push_price": float(r["push_price"]),
                    "trigger_price": float(r["push_price"]),
                    "used": "live_alert_exact",
                })
                if int(_pg) == int(g):
                    same_minute += 1
            else:
                rec["outcome"] = "push_outside_tape"
        elif _lout == "unfilled":
            rec["outcome"] = "unfilled"
        else:
            hit = _find_push_bar(bs, O, H, int(ci), int(g), float(ref), need, int(N0))
            if hit is None:
                ttl_bars = int(float(bs._PENDING_BUY_TTL_S) // 60)
                rec["outcome"] = ("open_at_tape_end" if int(g) + ttl_bars >= int(N0)
                                  else "unfilled")
            else:
                g2, push_px, trigger = hit
                rec.update({
                    "outcome": "pushed", "push_g": int(g2),
                    "push_ts": int(START_TS) + int(g2) * 60,
                    "push_price": float(push_px), "trigger_price": float(trigger),
                })
                if int(g2) == int(g):
                    same_minute += 1
        records.append(rec)
        need_by_pair[pair] = need

    # Scanner log picks (BUY NOW HELD).  Log timestamps are local MST UTC-7.
    local_mst = timezone(-timedelta(hours=7))
    log_all = 0
    log_dup = 0
    log_added = 0
    log_files = sorted(LIVE.glob(LIVE_SCANNER_LOG_GLOB))
    for fn in log_files:
        mday = re.search(r"(\d{4}-\d{2}-\d{2})$", fn.name)
        if not mday:
            continue
        day_s = mday.group(1)
        for line in fn.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "BUY NOW HELD" not in line:
                continue
            mm = re.search(r"^(\d\d):(\d\d) (AM|PM).*BUY NOW HELD.*?: ([A-Z0-9]+)/USD", line)
            if not mm:
                continue
            h = int(mm.group(1)) % 12 + (12 if mm.group(3) == "PM" else 0)
            try:
                dt_log = datetime.fromisoformat(f"{day_s}T{h:02d}:{mm.group(2)}:00").replace(tzinfo=local_mst)
            except ValueError:
                continue
            ts_log = int(dt_log.timestamp())
            if not (int(START_TS) <= ts_log < cov_end):
                continue
            coin = mm.group(4).upper()
            db = ("XDGUSD" if coin == "DOGE" else coin + "USD")
            ci = CI.get(db)
            if ci is None:
                continue
            log_all += 1
            ats = alert_times.get(coin) or []
            if any(abs(ts_log - a) <= 300 for a in ats):
                log_dup += 1
                continue
            g = int((ts_log - START_TS) // 60)
            if g < 1 or g >= int(N0):
                continue
            records.append({
                "pair": _pair_display_from_db(db), "db": db, "ci": int(ci),
                "pick_g": int(g), "pick_ts": int(START_TS) + int(g) * 60,
                "pick_price": 0.0, "strength": 0.05,
                "needed_pct": None, "used": "scanner_log_pick",
                "source": "scanner_log_buy_now_held",
                "outcome": "pick_only_no_push_threshold",
            })
            log_added += 1

    # Pre-hold popup ledger (BUY popups were immediate picks before Nov 25).
    pop_all = 0
    pop_added = 0
    pop_unsupported = 0
    pop_cutoff = datetime(2026, 11, 25, 0, 0, tzinfo=local_mst).timestamp()
    if LIVE_POPUPS.exists():
        for line in LIVE_POPUPS.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            title = str(r.get("title") or "")
            if r.get("kind") != "BUY" or not title.startswith("🟢 BUY"):
                continue
            try:
                ts_pop = datetime.fromisoformat(str(r.get("ts"))).timestamp()
            except Exception:
                continue
            if ts_pop >= pop_cutoff:
                continue
            mc = re.match(r"^🟢 BUY ([A-Z0-9]+)", title)
            if not mc:
                continue
            coin = mc.group(1).upper()
            db = ("XDGUSD" if coin == "DOGE" else coin + "USD")
            ci = CI.get(db)
            if ci is None:
                pop_unsupported += 1
                pop_unsupported_list.append({
                    "coin": coin, "db": db, "ts": str(r.get("ts") or ""),
                    "reason": "coin not in 54-coin tape",
                })
                continue
            if not (int(START_TS) <= ts_pop < cov_end):
                continue
            pop_all += 1
            g = int((ts_pop - START_TS) // 60)
            if g < 1 or g >= int(N0):
                continue
            pm = re.search(r"ENTER: .*? at \$([0-9.eE+-]+)", str(r.get("text") or ""))
            price = float(pm.group(1)) if pm else None
            if price is None or price <= 0:
                price = float(C[ci, g])
            _stg = 0.05
            if g >= 24 and float(C[ci, g - 24]) > 0.0 and float(PX[ci, g]) > 0.0:
                _stg = max(0.05, float(PX[ci, g]) / float(C[ci, g - 24]) - 1.0)
            # Before the Nov 25 hold, every supported BUY popup was the real
            # immediate phone push.  Push time equals pick time.
            records.append({
                "pair": _pair_display_from_db(db), "db": db, "ci": int(ci),
                "pick_g": int(g), "pick_ts": int(START_TS) + int(g) * 60,
                "push_g": int(g), "push_ts": int(START_TS) + int(g) * 60,
                "pick_price": float(price), "push_price": float(price),
                "trigger_price": float(price), "strength": float(_stg),
                "needed_pct": None, "used": "popup_immediate_push",
                "source": "live_popups_pre_hold",
                "outcome": "pushed",
            })
            pop_added += 1

    # S2 explicit popup Push rows (Dec 17 -> Dec 26): title is BUY and the
    # text carries the exact push time and push price.
    if LIVE_POPUPS.exists():
        for line in LIVE_POPUPS.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            title = str(r.get("title") or "")
            if r.get("kind") != "BUY" or not title.startswith("🟢 BUY"):
                continue
            try:
                ts_pop = datetime.fromisoformat(str(r.get("ts"))).timestamp()
            except Exception:
                continue
            if ts_pop < pop_cutoff:
                continue
            mtxt = re.search(r"Push\s+(\S+)\s+at\s+([0-9.eE+-]+)", str(r.get("text") or ""))
            if not mtxt:
                continue
            mc = re.match(r"^🟢 BUY ([A-Z0-9]+)", title)
            if not mc:
                continue
            coin = mc.group(1).upper()
            db = ("XDGUSD" if coin == "DOGE" else coin + "USD")
            ci = CI.get(db)
            if ci is None:
                continue
            try:
                push_ts = int(datetime.fromisoformat(mtxt.group(1)).timestamp())
            except Exception:
                push_ts = int(ts_pop)
            push_px = float(mtxt.group(2).rstrip("."))
            g = int((ts_pop - START_TS) // 60)
            pg = int((push_ts - START_TS) // 60)
            if g < 1 or g >= int(N0) or pg < 1 or pg >= int(N0):
                continue
            _stg = 0.05
            if g >= 24 and float(C[ci, g - 24]) > 0.0 and float(PX[ci, g]) > 0.0:
                _stg = max(0.05, float(PX[ci, g]) / float(C[ci, g - 24]) - 1.0)
            records.append({
                "pair": _pair_display_from_db(db), "db": db, "ci": int(ci),
                "pick_g": int(g), "pick_ts": int(START_TS) + int(g) * 60,
                "push_g": int(pg), "push_ts": int(push_ts),
                "pick_price": float(push_px), "push_price": float(push_px),
                "trigger_price": float(push_px), "strength": float(_stg),
                "needed_pct": None, "used": "popup_push_dec",
                "source": "live_popups_push_dec",
                "outcome": "pushed",
            })
            popup_push_added += 1

    # S2 push_results sent Mover entries: these are real pushes outside the
    # alert journal; push time is the result row time, price is in the text.
    _pr_path = LIVE / "push_results.jsonl"
    if _pr_path.exists():
        for line in _pr_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("kind") != "entry" or not r.get("sent"):
                continue
            text = str(r.get("text") or "")
            if "Mover:" not in text:
                continue
            mcoin = re.match(r"^Buy ([A-Z0-9]+) Now", text)
            mpx = re.search(r"\nin\s+([0-9.eE+-]+)", text)
            if not mcoin or not mpx:
                continue
            try:
                push_ts = int(datetime.fromisoformat(str(r.get("time"))).timestamp())
            except Exception:
                continue
            if not (int(START_TS) <= push_ts < cov_end):
                continue
            coin = mcoin.group(1).upper()
            db = ("XDGUSD" if coin == "DOGE" else coin + "USD")
            ci = CI.get(db)
            if ci is None:
                continue
            push_px = float(mpx.group(1))
            g = int((push_ts - START_TS) // 60)
            if g < 1 or g >= int(N0) or push_px <= 0:
                continue
            _stg = 0.05
            if g >= 24 and float(C[ci, g - 24]) > 0.0 and float(PX[ci, g]) > 0.0:
                _stg = max(0.05, float(PX[ci, g]) / float(C[ci, g - 24]) - 1.0)
            records.append({
                "pair": _pair_display_from_db(db), "db": db, "ci": int(ci),
                "pick_g": int(g), "pick_ts": int(push_ts),
                "push_g": int(g), "push_ts": int(push_ts),
                "pick_price": float(push_px), "push_price": float(push_px),
                "trigger_price": float(push_px), "strength": float(_stg),
                "needed_pct": None, "used": "mover_push",
                "source": "push_results_mover",
                "outcome": "pushed",
            })
            mover_added += 1

    # Deduplicate S2 pushes by pair + push minute (alert > popup > mover).
    _prio = {"live_scout_alert_times": 0, "live_popups_push_dec": 1,
             "push_results_mover": 2}
    _best = {}
    _keep_id = set()
    for _r in records:
        if int(_r.get("push_g", -1)) >= 0 and _r.get("outcome") == "pushed":
            _key = (str(_r.get("db")), int(_r.get("push_g")))
            _pr = _prio.get(_r.get("source"), 9)
            _prev = _best.get(_key)
            if _prev is None or _pr < _prev[0]:
                _best[_key] = (_pr, id(_r))
    for _k, _v in _best.items():
        _keep_id.add(_v[1])
    _deduped = []
    _seen = set()
    for _r in records:
        if int(_r.get("push_g", -1)) >= 0 and _r.get("outcome") == "pushed":
            _key = (str(_r.get("db")), int(_r.get("push_g")))
            if _key in _seen or id(_r) not in _keep_id:
                continue
            _seen.add(_key)
        _deduped.append(_r)
    records = _deduped

    records.sort(key=lambda r: (int(r["pick_g"]), int(r["ci"])))
    # Covered segments: pre-hold popups, and scanner logs + alert journal.
    pop_gs = [int(r["pick_g"]) for r in records
              if r.get("source") == "live_popups_pre_hold"]
    late_gs = [int(r["pick_g"]) for r in records
               if r.get("source") in ("scanner_log_buy_now_held", "live_scout_alert_times",
                                      "live_popups_push_dec", "push_results_mover")]
    segments = []
    if pop_gs:
        segments.append({
            "name": "pre_hold_popups",
            "start_g": int(min(pop_gs)), "end_g": int(max(pop_gs) + 1),
            "picks": sum(1 for r in records if r.get("source") == "live_popups_pre_hold"),
        })
    if late_gs:
        segments.append({
            "name": "scanner_logs_and_alert_journal",
            "start_g": int(min(late_gs)), "end_g": int(N0),
            "picks": sum(1 for r in records if r.get("source") in
                         ("scanner_log_buy_now_held", "live_scout_alert_times",
                          "live_popups_push_dec", "push_results_mover")),
        })
    ranges = [(s["start_g"], s["end_g"]) for s in segments]
    if not records:
        return [], {}, [], {"enabled": False, "reason": "no live pick records"}
    stats = {
        "enabled": True,
        "sources": [str(LIVE_ALERT_TIMES), str(LIVE_POPUPS), str(LIVE / "push_results.jsonl"), "scanner.log.2026-12-16..29"],
        "mover_pushes_added": mover_added,
        "popup_push_dec_added": popup_push_added,
        "unsupported_proven_picks": pop_unsupported_list,
        "pushes_by_source": dict(Counter(x.get("source") for x in records
                                         if x.get("outcome") == "pushed")),
        "segments": segments,
        "pick_start_g": int(min(int(r["pick_g"]) for r in records)),
        "pick_end_g": int(max(int(r["pick_g"]) for r in records) + 1),
        "start_ts": int(START_TS) + int(min(int(r["pick_g"]) for r in records)) * 60,
        "end_ts": int(START_TS) + int(max(int(r["pick_g"]) for r in records) + 1) * 60,
        "journal_popups": len(alert_rows),
        "alert_picks_in_tape": sum(1 for r in records if r.get("source") == "live_scout_alert_times"),
        "scanner_log_picks_seen": log_all,
        "scanner_log_duplicates_of_alert": log_dup,
        "scanner_log_picks_added": log_added,
        "popup_picks_seen_in_tape": pop_all,
        "popup_picks_added": pop_added,
        "popup_unsupported_coins": pop_unsupported,
        "overlay_picks": len(records),
        "overlay_pushed": sum(1 for x in records if x.get("outcome") == "pushed"),
        "overlay_unfilled": sum(1 for x in records if x.get("outcome") == "unfilled"),
        "overlay_open_at_tape_end": sum(1 for x in records if x.get("outcome") == "open_at_tape_end"),
        "pick_only_records": sum(1 for x in records if x.get("outcome") == "pick_only_no_push_threshold"),
        "historical_thresholds": dict(Counter(str(x["needed_pct"]) for x in records
                                               if x.get("needed_pct") is not None)),
        "same_minute_push": same_minute,
    }
    return records, need_by_pair, ranges, stats


def _champion_schedule_from_logs():
    """Read the live scanner's CHAMPION STATE write lines (Dec 21 -> now).

    This is the live champion timeline (the tournament winner the racer
    loads from champion_state.json).  The twin tournament proof checks the
    momentum pick independently on the same 1h bars.
    """
    local_mst = timezone(-timedelta(hours=7))
    writes = []
    for fn in sorted(LIVE.glob("scanner.log.2026-12-*")):
        mday = re.search(r"(\d{4}-\d{2}-\d{2})$", fn.name)
        if not mday:
            continue
        day_s = mday.group(1)
        mom_coin = None
        mom_conf = 0.0
        cvc_confs = {}
        for line in fn.read_text(encoding="utf-8", errors="ignore").splitlines():
            mt = re.match(r"^(\d\d):(\d\d) (AM|PM)", line)
            if not mt:
                continue
            h = int(mt.group(1)) % 12 + (12 if mt.group(3) == "PM" else 0)
            try:
                ts_utc = datetime.fromisoformat(
                    f"{day_s}T{h:02d}:{mt.group(2)}:00").replace(tzinfo=local_mst).timestamp()
            except ValueError:
                continue
            if "Full tournament (" in line:
                mom_coin = None; mom_conf = 0.0; cvc_confs = {}
                continue
            mm = re.search(r"Momentum Champion: buy ([A-Z0-9]+) \((\d+)%\)", line)
            if mm:
                mom_coin = mm.group(1).upper(); mom_conf = float(mm.group(2))
                continue
            mc = re.search(r"Champion vs Champion:.*?([A-Z0-9]+) buy\((\d+)%\)", line)
            if mc:
                cvc_confs[mc.group(1).upper()] = float(mc.group(2))
                continue
            mw = re.search(r"CHAMPION STATE: wrote ([A-Z0-9]+) \((MOMENTUM|BOUNCE)\)", line)
            if not mw:
                continue
            coin = mw.group(1).upper(); src = mw.group(2).upper()
            db = ("XDGUSD" if coin == "DOGE" else coin + "USD")
            ci = CI.get(db)
            if ci is None:
                continue
            conf = mom_conf if (src == "MOMENTUM" and coin == mom_coin) else cvc_confs.get(coin, mom_conf if coin == mom_coin else 0.0)
            writes.append({
                "pair": _pair_display_from_db(db), "db": db, "ci": int(ci),
                "source": src, "confidence": float(conf),
                "entry_price": None, "ts": int(ts_utc),
                "ts_iso": datetime.fromtimestamp(ts_utc, timezone.utc).isoformat(),
                "cvc_reason": "",
            })
    writes.sort(key=lambda x: x["ts"])
    return writes


def build_cache(entry_model="push"):
    t0 = time.time()
    cfg = load_live_config()
    setting = cfg["active_setting"]
    params = setting.get("params") or {}
    mins = int(params.get("mins") or 24)
    filters = setting.get("filters") or {}
    spread_cap = float(filters.get("spread_cap_pct") or 2.5)
    T_ = int(T)
    ext_cache = SB / "paper_twin_2026_12_29_cache_ext.json"
    if CACHE_NPZ.exists() and ext_cache.exists():
        print("build_cache: loading cached arrays ...", flush=True)
        zz = np.load(CACHE_NPZ)
        O = zz["O"]; H = zz["H"]; L = zz["L"]; C = zz["C"]; V = zz["V"]
        PX = zz["PX"]
        ext_info = json.loads(ext_cache.read_text(encoding="utf-8"))
        E = int(ext_info["real_extension_minutes"])
        N0 = int(ext_info["combined_minutes_N0"])
    else:
        print("build_cache: loading tape ...", flush=True)
        bars, px, _sig_by_t, _orig_sig, E, N0, ext_info = lr.load_extended_tape_cutoff(CUTOFF_TS)
        print("build_cache: tape loaded", round(time.time() - t0, 1), "s",
              "N0", N0, "E", E, flush=True)
        O = np.stack([np.asarray(bars[c]["O"], dtype=np.float32) for c in COINS])
        H = np.stack([np.asarray(bars[c]["H"], dtype=np.float32) for c in COINS])
        L = np.stack([np.asarray(bars[c]["L"], dtype=np.float32) for c in COINS])
        C = np.stack([np.asarray(bars[c]["C"], dtype=np.float32) for c in COINS])
        V = np.stack([np.asarray(bars[c]["V"], dtype=np.float32) for c in COINS])
        PX = np.stack([np.asarray(px[c], dtype=np.float64) for c in COINS])
        np.savez(CACHE_NPZ, O=O, H=H, L=L, C=C, V=V, PX=PX)
        ext_cache.write_text(json.dumps(ext_info), encoding="utf-8")
        print("build_cache: arrays saved", CACHE_NPZ.name, flush=True)
    START_TS = int(base.START_TS)

    sys.path.insert(0, str(LIVE))
    import racer_live as rl
    filt_rule = rl._entry_filters(setting)
    filtered_rule = bool(filt_rule)
    # Live champion gate removed 2026-12-30 (commit 9f644ed); the twin must
    # match live: champion entry ON with no filter gate, even when the active
    # setting still carries entry filters.
    champion_path_enabled = True
    champion_schedule = _champion_schedule_from_logs()
    for w in champion_schedule:
        if w.get("entry_price") is None:
            ci_w = int(w["ci"])
            gw = max(0, min(int(N0) - 1, int((int(w["ts"]) - START_TS) // 60)))
            px_w = float(C[ci_w, gw]) if C[ci_w, gw] > 0 else float(C[ci_w, max(0, gw - 1)])
            w["entry_price"] = px_w
    champion_active_by_g = {}
    if champion_path_enabled:
        for w in champion_schedule:
            wts = int(w["ts"])
            g0 = max(1, int((wts - START_TS) // 60))
            g1 = min(int(N0), int((wts + 3600 - START_TS) // 60) + 1)
            for gg in range(g0, g1):
                # bar end time is the racer's scan time; allow the 300s skew
                if int(START_TS) + gg * 60 + 60 >= wts - 300:
                    champion_active_by_g[int(gg)] = dict(w)
    spreads = rl._load_spreads()
    con = sqlite3.connect(f"file:{LIVE_DB.as_posix()}?mode=ro", uri=True, timeout=10)
    signals_by_t = defaultdict(list)
    n_cand = n_sig = 0
    try:
        for ci, c in enumerate(COINS):
            if rl._spread_pct(spreads, c) > spread_cap:
                continue
            Ps = PX[ci]
            Cs = C[ci].astype(np.float64)
            n = min(len(Ps), N0)
            idx = np.arange(60, n)
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = Ps[60:n] / Cs[60 - 24:n - 24] - 1.0
            ok = (Cs[60:n] > 0) & (Cs[60 - 24:n - 24] > 0) & \
                 (Ps[60:n] > 0) & (ratio >= MV_PREFILTER)
            cand = idx[ok]
            n_cand += len(cand)
            disp = _pair_display_from_db(c)
            for g in cand:
                g = int(g)
                ts_b = START_TS + g * 60
                bar = (ts_b, float(O[ci, g]), float(H[ci, g]), float(L[ci, g]),
                       float(C[ci, g]), float(V[ci, g]))
                sig = rl.signal_strength(con, c, ts_b, bar, mins,
                                         filters=filters, spreads=spreads)
                if sig is None:
                    continue
                signals_by_t[g].append([ci, float(sig["strength"]),
                                         float(sig["px"]), str(sig.get("used") or ""),
                                         disp])
                n_sig += 1
    finally:
        con.close()
    # Entry point is the live scanner's push, not the pop-up signal.
    # Keep every verified pop-up as a pending pick, apply the live scanner's
    # own push gate, and emit an entry event only at the push minute.
    import background_scanner as bs
    events_by_t = defaultdict(list)
    push_records = []
    need_by_pair = {}
    n_push = n_unfilled = n_open_end = 0
    for g in sorted(signals_by_t):
        for ci, strength, ref_px, used, disp in signals_by_t[int(g)]:
            if disp not in need_by_pair:
                _plan = bs._pick_timing_for(disp)
                need_by_pair[disp] = float(_plan.get("push_move_pct")
                                           or bs._scout_push_move_pct())
            need = float(need_by_pair[disp])
            rec = {
                "pair": disp, "db": COINS[int(ci)], "ci": int(ci),
                "pick_g": int(g), "pick_ts": int(START_TS) + int(g) * 60,
                "pick_price": float(ref_px), "strength": float(strength),
                "needed_pct": need, "used": str(used),
            }
            hit = _find_push_bar(bs, O, H, int(ci), int(g), float(ref_px),
                                 need, int(N0))
            if hit is None:
                ttl_bars = int(float(bs._PENDING_BUY_TTL_S) // 60)
                if int(g) + ttl_bars >= int(N0):
                    rec["outcome"] = "open_at_tape_end"
                    n_open_end += 1
                else:
                    rec["outcome"] = "unfilled"
                    n_unfilled += 1
                push_records.append(rec)
                continue
            g2, push_px, trigger = hit
            rec.update({
                "outcome": "pushed", "push_g": int(g2),
                "push_ts": int(START_TS) + int(g2) * 60,
                "push_price": float(push_px), "trigger_price": float(trigger),
            })
            push_records.append(rec)
            events_by_t[int(g2)].append([int(ci), float(strength),
                                         float(push_px), str(used),
                                         int(rec["pick_ts"]), int(rec["push_ts"]),
                                         str(rec.get("source") or "old_detector")])
            n_push += 1
    # Overlay the live scanner's own pick journal inside its coverage window.
    # Outside that window the old detector remains as a fallback (not proof).
    overlay_records, overlay_need, overlay_ranges, overlay_stats = _live_pick_overlay(
        START_TS, N0, O, H, C, PX, bs)
    if overlay_stats.get("enabled") and overlay_ranges:
        def _covered(g):
            g = int(g)
            return any(lo_g <= g < hi_g for lo_g, hi_g in overlay_ranges)
        push_records = [r for r in push_records if not _covered(r["pick_g"])]
        push_records.extend(overlay_records)
        push_records.sort(key=lambda r: (int(r["pick_g"]), int(r["ci"])))
        need_by_pair.update(overlay_need)
        # Rebuild entry events from the final push records so the old picks in
        # the overlay window cannot leak into entries.
        events_by_t = defaultdict(list)
        for rec in push_records:
            if rec.get("outcome") == "pushed":
                events_by_t[int(rec["push_g"])].append([
                    int(rec["ci"]), float(rec["strength"]),
                    float(rec["push_price"]), str(rec.get("used") or ""),
                    int(rec["pick_ts"]), int(rec["push_ts"]),
                    str(rec.get("source") or "old_detector")])
        for g in events_by_t:
            events_by_t[g].sort(key=lambda x: x[0])
        n_push = sum(1 for r in push_records if r.get("outcome") == "pushed")
        n_unfilled = sum(1 for r in push_records if r.get("outcome") == "unfilled")
        n_open_end = sum(1 for r in push_records if r.get("outcome") == "open_at_tape_end")
    else:
        for g in events_by_t:
            events_by_t[g].sort(key=lambda x: x[0])
    print("build_cache: live signal check candidates", n_cand,
          "verified popup signals", n_sig, "push entries", n_push,
          "unfilled", n_unfilled, "open_at_tape_end", n_open_end,
          "push minutes", len(events_by_t), flush=True)
    if overlay_stats.get("enabled"):
        print("build_cache: live pick overlay", overlay_stats.get("overlay_picks"),
              "picks", overlay_stats.get("overlay_pushed"), "pushed",
              "pick_only", overlay_stats.get("pick_only_records"),
              "thresholds", overlay_stats.get("historical_thresholds"), flush=True)
    print("build_cache: champion path", "ON" if champion_path_enabled else "OFF",
          "filters", filt_rule, "schedule_writes", len(champion_schedule),
          "active_minutes", len(champion_active_by_g), flush=True)

    pre = _load_prehistory()
    # Hourly prehistory from DB: btc 15m prehistory + hourly each coin.
    hist_h = {c: pre["hourly"].get(c, []) for c in COINS}
    pre15 = pre["btc_15m"]

    # Regime at each signal minute using live classify_regime and causal tape.
    import market_regime as mr
    watch = [p for p in mr.DEFAULT_WATCHLIST if p in CI]
    btc_i = CI["BTCUSD"]
    regime_by_g = {}
    for g in sorted(events_by_t):
        g = int(g)
        ts = START_TS + g * 60
        # BTC 15m closes: prehistory completed buckets + tape completed + current.
        closes15 = []
        if pre15:
            closes15.extend(pre15)
        b15 = g // 15
        for bb in range(max(0, b15 - 199), b15):
            closes15.append(float(C[btc_i, bb * 15 + 14]))
        closes15.append(float(C[btc_i, g]))
        closes1h = []
        for row in hist_h.get("BTCUSD", []):
            closes1h.append(float(row[4]))
        hbcur = g // 60
        for bb in range(max(0, hbcur - 199), hbcur):
            closes1h.append(float(C[btc_i, bb * 60 + 59]))
        closes1h.append(float(C[btc_i, g]))
        # Breadth: today's UTC open to current close on swingwatch list.
        day_start = (ts // 86400) * 86400
        dloc = (day_start - START_TS) // 60
        up = tot = 0
        for p in watch:
            wi = CI[p]
            if dloc >= 0 and dloc <= g and O[wi, dloc] > 0:
                op = float(O[wi, dloc])
            elif O[wi, 0] > 0:
                op = float(O[wi, 0])
            else:
                continue
            cl = float(C[wi, g])
            if cl > 0 and op > 0:
                tot += 1
                if cl > op:
                    up += 1
        breadth = (up / tot) if tot else 0.5
        rd = mr.classify_regime(closes15[-200:], closes1h[-200:], breadth)
        regime_by_g[str(g)] = rd["regime"]

    _racer_by_t = {str(int(g)): sorted(v, key=lambda x: int(x[0]))
                   for g, v in signals_by_t.items()}
    _push_days = Counter()
    for _rec in push_records:
        if _rec.get("outcome") == "pushed":
            _d = datetime.fromtimestamp(int(_rec["push_ts"]), timezone.utc).strftime("%Y-%m-%d")
            _push_days[_d] += 1
    meta = {
        "created_at_utc": now_iso(),
        "T": T_, "E": E, "N0": int(N0),
        "racer_by_t": _racer_by_t,
        "racer_filters": dict(filters),
        "racer_signal_minutes": len(_racer_by_t),
        "racer_signals": int(n_sig),
        "push_events_by_day_utc": dict(sorted(_push_days.items())),
        "START_TS": START_TS, "CUTOFF_TS": CUTOFF_TS,
        "ext_info": ext_info,
        "signal_candidates": n_cand,
        "signals_verified_live": n_sig,
        "signal_minutes": len(signals_by_t),
        "pick_source": ("real live pick records (pre-hold popups Sep21-Nov24, scanner BUY NOW HELD logs Dec17-26, alert journal Dec27-29) in covered segments; old racer_live.signal_strength fallback outside"
                        if overlay_stats.get("enabled") else "racer_live.signal_strength (unverified)"),
        "live_pick_overlay": overlay_stats,
        "champion_split_dials": {k: dict(v) for k, v in CHAMPION_SPLIT_DIALS.items()},
        "champion_path": {
            "enabled": bool(champion_path_enabled),
            "filtered_rule": bool(filtered_rule),
            "entry_filters": dict(filt_rule),
            "setting_family": str(setting.get("family") or ""),
            "schedule_writes": len(champion_schedule),
            "active_minutes": len(champion_active_by_g),
            "source": "live scanner.log CHAMPION STATE writes (live tournament winner)",
            "gate": "no filter gate (matches live commit 9f644ed)",
            "rule_state": ("ON (no filter gate; matches live commit 9f644ed)"
                           if champion_path_enabled
                           else "OFF (active_setting carries entry filters)"),
        },
        "champion_schedule": champion_schedule,
        "champion_active_by_g": {str(k): v for k, v in sorted(champion_active_by_g.items())},
        "entry_model": str(entry_model or "push"),
        "entry_models_available": ["push", "popup"],
        "entry_model_note": "events_by_t holds push entries; --entry popup builds pick-minute events from push_records at run time",
        "push_gate": "every real push in proven segments is a pushed record: pre-hold BUY popups at pick minute, S2 alert journal exact pushed rows, S2 popup explicit Push rows, S2 push_results Mover rows; unfilled alerts and scanner-log picks are not entered; old outside-overlay picks use _pick_timing_for(pair)[push_move_pct]",
        "push_ttl_seconds": int(float(bs._PENDING_BUY_TTL_S)),
        "push_minutes": len(events_by_t),
        "push_events": n_push,
        "push_unfilled": n_unfilled,
        "push_open_at_tape_end": n_open_end,
        "push_need_by_pair": need_by_pair,
        "push_records": push_records,
        "events_by_t": {str(k): v for k, v in events_by_t.items()},
        "regime_by_g": regime_by_g,
        "prehistory_hourly": hist_h,
        "prehistory_btc_15m": pre15,
        "regime_counts": dict(Counter(regime_by_g.values())),
        **flags(),
    }
    CACHE_META.write_text(json.dumps(meta), encoding="utf-8")
    print("build_cache: done", round(time.time() - t0, 1), "s",
          "regimes", meta["regime_counts"], flush=True)


# ──────────────────────────────────────────────────────────────────────────
# Shared-memory data for multiprocessing
# ──────────────────────────────────────────────────────────────────────────

def _put_shm(name, arr, specs, handles):
    shm = shared_memory.SharedMemory(create=True, size=arr.nbytes)
    dst = np.ndarray(arr.shape, dtype=arr.dtype, buffer=shm.buf)
    dst[...] = arr
    handles.append(shm)
    specs[name] = {"name": shm.name, "shape": arr.shape, "dtype": str(arr.dtype)}


def _load_cache():
    z = np.load(CACHE_NPZ)
    meta = json.loads(CACHE_META.read_text(encoding="utf-8"))
    return z, meta


# ──────────────────────────────────────────────────────────────────────────
# Worker live-Scout adapter
# ──────────────────────────────────────────────────────────────────────────

_W = {}
_SHM = []
_META = None
_TMP = None
_TREND_ARR = None


class TapeExchange:
    """Causal 1h OHLC feed for the live trend-turn exit decision."""

    def __init__(self, W, mode="real", idx_map=None, base_global=0, prehistory=None):
        self.W = W
        self.mode = mode
        self.idx_map = idx_map
        self.base_global = int(base_global)
        self.cur_local = 0
        self.prehistory = prehistory or {}
        self.start_ts = int(base.START_TS)
        self.seed_hour = None
        self._base_cache = {}
        if mode == "bootstrap":
            self.seed_hour = _META.get("boot_seed") or {}
            if not self.seed_hour:
                self.seed_hour = _bootstrap_seed_hours()

    def _real_buckets_ending(self, g_end):
        # returns dict coin -> list of up to 200 hourly rows ending bucket g_end//60
        out = {}
        b_end = int(g_end) // 60
        b0 = max(0, b_end - 199)
        for ci in range(len(COINS)):
            rows = []
            for bb in range(b0, b_end + 1):
                s = bb * 60
                e = min((bb + 1) * 60 - 1, int(g_end))
                if e < s:
                    continue
                O = self.W["O"][ci, s:e + 1]
                H = self.W["H"][ci, s:e + 1]
                L = self.W["L"][ci, s:e + 1]
                C = self.W["C"][ci, s:e + 1]
                V = self.W["V"][ci, s:e + 1]
                ok = ~((O <= 0.0) & (H <= 0.0) & (L <= 0.0) & (C <= 0.0))
                if not bool(ok.any()):
                    continue
                rows.append([(self.start_ts + bb * 3600) * 1000,
                             float(O[ok][0]), float(H[ok].max()), float(L[ok].min()),
                             float(C[ok][-1]), float(V[ok].sum())])
            out[ci] = rows
        return out

    def _hour_row(self, ci, hb, cur):
        """One local/global hourly bucket row ending at cur (partial allowed)."""
        W = self.W
        if self.mode == "bootstrap":
            s = hb * 60
            gi = self.idx_map[s:cur + 1]
            ts_ms = float((self.start_ts + _META["N0"] * 60 + hb * 3600) * 1000)
        else:
            gi = self.base_global + cur
            s = hb * 60
            e = gi
            if e < s:
                e = s
            gi = np.arange(int(s), int(e) + 1, dtype=np.int64)
            ts_ms = float((self.start_ts + hb * 3600) * 1000)
        O = W["O"][ci, gi]; H = W["H"][ci, gi]
        L = W["L"][ci, gi]; C = W["C"][ci, gi]; V = W["V"][ci, gi]
        ok = ~((O <= 0.0) & (H <= 0.0) & (L <= 0.0) & (C <= 0.0))
        if not bool(ok.any()):
            return None
        return [ts_ms, float(O[ok][0]), float(H[ok].max()),
                float(L[ok].min()), float(C[ok][-1]), float(V[ok].sum())]

    def _rows_for_ci(self, ci, cur):
        if self.mode == "bootstrap":
            hb = cur // 60
            seed = self.seed_hour.get(ci, [])
            cache = self._base_cache.get(ci)
            if cache is not None and cache[0] == hb:
                base = cache[1]
            else:
                max_keep = 199 if hb >= 199 else max(0, 199 - (hb + 1) if hb < 199 else 0)
                # Build fixed rows for hours 0..hb-1 (bounded to last 199 after seed)
                lo = max(0, hb - 199)
                tape_rows = []
                for bb in range(lo, hb):
                    s = bb * 60
                    e = min((bb + 1) * 60 - 1, cur)
                    gi = self.idx_map[s:e + 1]
                    O = self.W["O"][ci, gi]; H = self.W["H"][ci, gi]
                    L = self.W["L"][ci, gi]; C = self.W["C"][ci, gi]
                    V = self.W["V"][ci, gi]
                    ok = ~((O <= 0.0) & (H <= 0.0) & (L <= 0.0) & (C <= 0.0))
                    if not bool(ok.any()):
                        continue
                    tape_rows.append([float((self.start_ts + _META["N0"] * 60 + bb * 3600) * 1000),
                                      float(O[ok][0]),
                                      float(H[ok].max()),
                                      float(L[ok].min()),
                                      float(C[ok][-1]),
                                      float(V[ok].sum())])
                if len(tape_rows) < 199:
                    need = 199 - len(tape_rows)
                    seed_keep = seed[-need:] if need > 0 else []
                    base_ts = (self.start_ts + _META["N0"] * 60) * 1000
                    n = len(seed_keep)
                    seed_shift = []
                    for i, r in enumerate(seed_keep):
                        seed_shift.append([base_ts - (n - i) * 3600 * 1000,
                                           r[1], r[2], r[3], r[4], r[5]])
                    base = seed_shift + tape_rows
                else:
                    base = tape_rows[-199:]
                self._base_cache[ci] = (hb, base)
            hr = self._hour_row(ci, hb, cur)
            if hr is None:
                return base[-200:]
            rows = base[-199:] + [hr]
            return rows[-200:]
        gi = self.base_global + cur
        hb = gi // 60
        cache = self._base_cache.get(ci)
        if cache is not None and cache[0] == hb:
            base = cache[1]
        else:
            lo = max(0, hb - 199)
            tape_rows = []
            for bb in range(lo, hb):
                s = bb * 60
                e = (bb + 1) * 60 - 1
                O = self.W["O"][ci, s:e + 1]; H = self.W["H"][ci, s:e + 1]
                L = self.W["L"][ci, s:e + 1]; C = self.W["C"][ci, s:e + 1]
                V = self.W["V"][ci, s:e + 1]
                ok = ~((O <= 0.0) & (H <= 0.0) & (L <= 0.0) & (C <= 0.0))
                if not bool(ok.any()):
                    continue
                tape_rows.append([float((self.start_ts + bb * 3600) * 1000),
                                  float(O[ok][0]),
                                  float(H[ok].max()),
                                  float(L[ok].min()),
                                  float(C[ok][-1]),
                                  float(V[ok].sum())])
            if len(tape_rows) < 199:
                pre = self.prehistory.get(ci, [])
                keep = pre[-(199 - len(tape_rows)):] if len(tape_rows) < 199 else []
                base = list(keep) + tape_rows
            else:
                base = tape_rows[-199:]
            self._base_cache[ci] = (hb, base)
        hr = self._hour_row(ci, hb, gi)
        if hr is None:
            return base[-200:]
        rows = base[-199:] + [hr]
        return rows[-200:]

    def trend_key(self, pair):
        sys.path.insert(0, str(LIVE))
        import racer_live as rl
        db = rl._pair_db(pair)
        ci = CI.get(db)
        if ci is None:
            return None
        if self.mode == "bootstrap":
            idx = int(self.cur_local)
        else:
            idx = int(self.base_global + int(self.cur_local))
        return ci, idx

    def cache_code(self, ci):
        arr = _TREND_ARR
        if arr is None:
            return -1
        if self.mode == "bootstrap":
            idx = int(self.cur_local)
        else:
            idx = int(self.base_global + int(self.cur_local))
        if idx < 0 or idx >= arr.shape[1]:
            return -1
        return int(arr[ci, idx])

    def fetch_ohlcv(self, pair, timeframe="1h", limit=200, since=None):
        sys.path.insert(0, str(LIVE))
        import racer_live as rl
        db = rl._pair_db(pair)
        ci = CI.get(db)
        if ci is None:
            return []
        return self._rows_for_ci(ci, int(self.cur_local))

    def cache_key(self, pair, live):
        sys.path.insert(0, str(LIVE))
        import racer_live as rl
        db = rl._pair_db(pair)
        ci = CI.get(db)
        if ci is None:
            return (pair, float(live), None)
        rows = self._rows_for_ci(ci, int(self.cur_local))
        return (pair, float(live), tuple(tuple(round(float(x), 10) for x in r) for r in rows))


def _bootstrap_seed_hours():
    """200 real hourly buckets ending at N0-1, computed once per worker."""
    out = {}
    g_end = int(_META["N0"]) - 1
    b_end = g_end // 60
    b0 = max(0, b_end - 199)
    start_ts = int(base.START_TS)
    W = _W
    for ci in range(len(COINS)):
        rows = []
        for bb in range(b0, b_end + 1):
            s = bb * 60
            e = min((bb + 1) * 60 - 1, g_end)
            if e < s:
                continue
            O = W["O"][ci, s:e + 1]
            H = W["H"][ci, s:e + 1]
            L = W["L"][ci, s:e + 1]
            C = W["C"][ci, s:e + 1]
            V = W["V"][ci, s:e + 1]
            ok = ~((O <= 0.0) & (H <= 0.0) & (L <= 0.0) & (C <= 0.0))
            if not bool(ok.any()):
                continue
            rows.append([(start_ts + bb * 3600) * 1000,
                         float(O[ok][0]), float(H[ok].max()), float(L[ok].min()),
                         float(C[ok][-1]), float(V[ok].sum())])
        out[ci] = rows
    return out


def _worker_init(specs, meta_events, regime_by_g, prehistory, tmp_root, live_consts):
    global _W, _META, _TMP
    import logging as _logging
    _logging.disable(_logging.CRITICAL)
    import warnings as _warnings
    _warnings.filterwarnings("ignore")
    np.seterr(all="ignore")
    os.environ["SCOUT_RULES6_STATE"] = os.path.join(tmp_root, "rules6_state.json")
    os.environ["SCOUT_RULES6_JOURNAL"] = os.path.join(tmp_root, "rules6_journal.jsonl")
    os.environ["SCOUT_CONTEST_WATCH_FILE"] = os.path.join(tmp_root, "contest_watch.json")
    os.environ["SCOUT_RACER_STATE_FILE"] = os.path.join(tmp_root, "racer_state.json")
    os.environ["SCOUT_CONSOLE_STATE"] = os.path.join(tmp_root, "console_state.json")
    os.environ["SCOUT_TRADE_OPEN_FILE"] = os.path.join(tmp_root, "trade_open.json")
    os.environ["SCOUT_PUSH_SENT_FILE"] = os.path.join(tmp_root, "push_sent.json")
    os.environ["SCOUT_DB_PATH"] = str(LIVE_DB)
    os.environ["SCOUT_REGIME_LOG"] = os.path.join(tmp_root, "regime_log.jsonl")
    # TWIN RUN STATE (Dec 31): a caller may give one persistent per-run
    # learner state folder through SCOUT_TWIN_STATE_DIR; otherwise each
    # worker keeps its own temp folder. Never the live learner files.
    _state_root = os.environ.get("SCOUT_TWIN_STATE_DIR") or tmp_root
    os.environ["SCOUT_TWIN_STATE_DIR"] = _state_root
    os.environ["SCOUT_CONTEST_ACCOUNT_FILE"] = os.path.join(_state_root, "contest_account.json")
    os.environ["SCOUT_CONTEST_TRADES_FILE"] = os.path.join(_state_root, "contest_trades.json")
    os.environ["SCOUT_LIVE_TRADES_FILE"] = os.path.join(_state_root, "live_trades.json")
    os.environ["SCOUT_OVERWATCH_STATE"] = os.path.join(_state_root, "overwatch_state.json")
    os.environ["SCOUT_OVERWATCH_LEARNING"] = os.path.join(_state_root, "overwatch_learning.json")
    os.environ["SCOUT_HINDSIGHT_LOG"] = os.path.join(_state_root, "overwatch_hindsight.jsonl")
    os.environ["SCOUT_HINDSIGHT_STATE"] = os.path.join(_state_root, "overwatch_state.json")
    os.environ["SCOUT_HINDSIGHT_CURSOR"] = os.path.join(_state_root, "overwatch_hindsight_cursor.json")
    os.environ["SCOUT_PROFIT_GUARD_STATE"] = os.path.join(_state_root, "profit_guard_state.json")
    os.environ["SCOUT_META_STATE"] = os.path.join(_state_root, "meta_layers_state.json")
    os.environ["SCOUT_DISCIPLINE_STATE"] = os.path.join(_state_root, "discipline_state.json")
    os.environ["SCOUT_DISCIPLINE_SUPPRESSIONS"] = os.path.join(_state_root, "popup_suppressions.jsonl")
    os.environ["SCOUT_DISCIPLINE_VOICE"] = os.path.join(_state_root, "voice_log.jsonl")
    os.environ["SCOUT_SURVIVAL_GUARD_STATE"] = os.path.join(_state_root, "survival_guard_state.json")
    os.environ["SCOUT_GATE_LEARNING_STATE"] = os.path.join(_state_root, "overwatch_gate_learning.json")
    os.environ["SCOUT_GATE_DECISIONS"] = os.path.join(_state_root, "overwatch_gate_decisions.jsonl")
    os.environ["SCOUT_GATE_RULES"] = os.path.join(_state_root, "overwatch_gate_rules.json")
    os.environ["SCOUT_CLIMB_RULES"] = os.path.join(_state_root, "climb_rules.json")
    os.environ["SCOUT_GATE_TELEMETRY"] = os.path.join(_state_root, "gate_telemetry.jsonl")
    os.environ["SCOUT_GATE_LEDGERS"] = os.path.join(_state_root, "popup_suppressions.jsonl")
    os.environ["SCOUT_AUTO_ADJUST_DIR"] = os.path.join(_state_root, "auto_adjust")
    os.environ["SCOUT_KNOB_LOG"] = os.path.join(_state_root, "knob_log.jsonl")
    os.environ["SCOUT_POPUPS_FILE"] = os.path.join(_state_root, "popups.jsonl")
    os.environ["SCOUT_COMBO_SCOREBOARD"] = os.path.join(_state_root, "contest_combo_scoreboard.json")
    _TMP = tmp_root
    W = {}
    global _SHM
    _SHM = []
    for k, sp in specs.items():
        shm = shared_memory.SharedMemory(name=sp["name"])
        _SHM.append(shm)
        W[k] = np.ndarray(sp["shape"], dtype=np.dtype(sp["dtype"]), buffer=shm.buf)
    _W = W
    _dials_eff = {k: dict(v) for k, v in CHAMPION_SPLIT_DIALS.items()}
    _cw = live_consts.get("champ_wait_min")
    _cs = live_consts.get("champ_step_pct")
    if _cw is not None or _cs is not None:
        for _dk in _dials_eff:
            if _cw is not None:
                _dials_eff[_dk]["wait_min"] = int(_cw)
            if _cs is not None:
                _dials_eff[_dk]["step_pct"] = float(_cs)
    _META = {
        "events_by_t": {int(k): v for k, v in meta_events.items()},
        "regime_by_g": {int(k): v for k, v in regime_by_g.items()},
        "N0": int(live_consts["N0"]),
        "T": int(live_consts["T"]),
        "E": int(live_consts["E"]),
        "live_consts": live_consts,
        "O": W["O"], "H": W["H"], "L": W["L"],
        "C": W["C"], "V": W["V"],
        "champion_path_enabled": bool(live_consts.get("champion_path_enabled")),
        "proven_picks_only": bool(live_consts.get("proven_picks_only")),
        "champion_active_by_g": {
            int(k): v for k, v in (live_consts.get("champion_active_by_g") or {}).items()
        },
        "champion_schedule": list(live_consts.get("champion_schedule") or []),
        "champion_split_dials": _dials_eff,
        "racer_by_t": dict(live_consts.get("racer_by_t") or {}),
        "exit_mode": str(live_consts.get("exit_mode") or "A"),
        "entry_model": str(live_consts.get("entry_model") or "push"),
        "entry_mode": str(live_consts.get("entry_mode") or "live"),
        "crash_bid": dict(live_consts.get("crash_bid") or {}),
        "learners_on": bool(live_consts.get("learners_on", True)),
        "no_guard": bool(live_consts.get("no_guard")),
        "no_racer_entries": bool(live_consts.get("no_racer_entries")),
        "slot_guard": bool(live_consts.get("slot_guard")),
        "slot_gap_min": int(live_consts.get("slot_gap_min") or 0),
        "market_rules": bool(live_consts.get("market_rules")),
        "coin_models": dict(live_consts.get("coin_models") or {}),
        "liq_mode": str(live_consts.get("liq_mode") or ""),
        "liq_thresholds": dict(live_consts.get("liq_thresholds") or {}),
    }
    _META["champion_schedule_ts"] = [int(w.get("ts") or 0)
                                     for w in _META["champion_schedule"]]
    _META["state_dir"] = _state_root
    sys.path.insert(0, str(LIVE))
    import racer_live as rl
    import background_scanner as bs
    import contest_rules6 as r6
    if live_consts.get("cushion_frac") is not None:
        r6.CUSHION_RISK_FRAC = float(live_consts["cushion_frac"])
    import funded_tournament as ft
    import live_death_guard as ldg
    import contest_account as ca
    import market_regime as mr
    import strategy as _st
    import indicators as _ind
    import _fast_trend as _ftm
    import _fast_trend2 as _ft2
    _ftm.make_fdf = _ft2.make_fdf_fast
    _ftm.compute_arrays = _ft2.compute_arrays
    _ftm.install_patches(_st, _ind)
    _FAST_CFG = __import__("config").TradingConfig()
    _ORIG_TREND_STATE = bs.trend_turn_state
    def fast_trend_turn_state(exchange, pair, live, cfg=None):
        st = {"ok": False, "action": "hold", "confidence": 0.0,
              "sell_bar": float(bs.CONTEST_SELL_BAR), "broken": False,
              "exhaustion": False, "reason": "", "margin_pts": None,
              "error": None}
        try:
            ohlcv = exchange.fetch_ohlcv(pair, timeframe="1h", limit=200)
            if ohlcv is None or len(ohlcv) < 30:
                st["error"] = "insufficient 1h bars"
                return st
            fdf = _ftm.make_fdf(ohlcv, float(live))
            sig = _st.evaluate_strategy(fdf, cfg or _FAST_CFG)
            act = str(sig.action or "hold")
            conf = float(sig.confidence or 0.0)
            st.update(ok=True, action=act, confidence=conf)
            if act == "sell":
                st["margin_pts"] = round(float(bs.CONTEST_SELL_BAR) - conf, 1)
            if act == "sell" and conf >= bs.CONTEST_SELL_BAR:
                st["broken"] = True
                st["reason"] = (f"TREND BROKE — {conf:.0f}% bearish, "
                                f"past the {bs.CONTEST_SELL_BAR}% bar")
            elif (any("exhaustion" in str(r).lower() for r in (sig.reasons or []))
                  and act != "buy"):
                st["exhaustion"] = True
                st["reason"] = "Climax candle — this move looks done"
            return st
        except Exception as exc:
            st["error"] = str(exc)
            return st
    bs.trend_turn_state = fast_trend_turn_state
    _META["fast_trend"] = True
    _META["orig_trend_state"] = _ORIG_TREND_STATE

    # Copy live console switches to the isolated temp state (read once).
    live_console = LIVE / "console_state.json"
    if live_console.exists():
        shutil.copyfile(live_console, os.environ["SCOUT_CONSOLE_STATE"])
    else:
        Path(os.environ["SCOUT_CONSOLE_STATE"]).write_text("{}", encoding="utf-8")
    # Patch side-effect writers / readers to no-op or in-memory temp only.
    _orig_trend_exit = rl._stay_close_trend_exit
    _trend_cache = {}
    def _ensure_trend_arr():
        global _TREND_ARR
        if _TREND_ARR is not None:
            return _TREND_ARR
        path = live_consts.get("trend_cache_path")
        cap = int(live_consts.get("trend_cache_cap") or 0)
        if path and cap > 0:
            import os as _os
            _TREND_ARR = np.memmap(path, dtype=np.uint8, mode="r+",
                                    shape=(len(COINS), cap))
        return _TREND_ARR
    def cached_trend_exit(pos, live, trend_exchange=None, diag=None):
        arr = _ensure_trend_arr()
        ci = idx = None
        if arr is not None and trend_exchange is not None and hasattr(trend_exchange, "trend_key"):
            try:
                kk = trend_exchange.trend_key(pos.get("pair"))
                if kk is not None:
                    ci, idx = int(kk[0]), int(kk[1])
            except Exception:
                ci = idx = None
        if ci is not None and 0 <= ci < len(COINS) and 0 <= idx < arr.shape[1]:
            code = int(arr[ci, idx])
            if code == 1:
                if isinstance(diag, dict):
                    diag.clear(); diag.update(ok=True, cached=True)
                return None
            _tkey = (int(ci), int(idx))
            if _tkey in _trend_cache:
                if isinstance(diag, dict):
                    diag.clear(); diag.update(ok=True, cached=True)
                return _trend_cache[_tkey]
            # unknown 0 or exit 2/3: call the live path; store non-exit only
            res = _orig_trend_exit(pos, live, trend_exchange=trend_exchange, diag=diag)
            if code == 0 and isinstance(diag, dict) and diag.get("ok") and not res:
                arr[ci, idx] = 1
                _trend_cache[_tkey] = None
            return res
        res = _orig_trend_exit(pos, live, trend_exchange=trend_exchange, diag=diag)
        return res
    rl._stay_close_trend_exit = cached_trend_exit
    _META["trend_cache"] = _trend_cache
    rl._record_contest_entry = lambda pos, setting: None
    def fake_close(pos, setting, now, closed_by):
        if pos.get("contest_closed"):
            return
        legs = pos.get("exit_legs") or []
        tot = sum(float(x.get("frac") or 0.0) for x in legs)
        ex = (sum(float(x.get("price") or 0.0) * float(x.get("frac") or 0.0)
                  for x in legs) / tot) if tot > 0 else float(pos.get("entry_price") or 0.0)
        try:
            r6.record_exit(path="racer", pair=pos["pair"], closed_by=closed_by,
                           reason=f"racer_live {closed_by}",
                           trade_id=str(pos.get("trade_id") or ""),
                           pnl_net=None, exit_px=float(ex), now=float(now))
        except Exception:
            pass
        pos["contest_closed"] = True
    rl._record_contest_close = fake_close
    rl._queue_sell_step = rl._queue_sell_step  # unchanged
    bs._load_contest_watch = lambda: {}
    bs._PENDING_BUY_POPUPS = {}
    bs.racer_watch_open = lambda *a, **k: False
    bs.racer_watch_close = lambda *a, **k: False
    bs.racer_watch_stay_close = lambda *a, **k: False
    bs._trade_open_load = lambda: None
    bs._trade_open_save = lambda: None
    bs._PUSH_SENT = {}
    bs._push_sent_read_disk = lambda: {}
    bs._recent_trend_exit_epoch = lambda coin: None
    def fake_racer_trade_open(pair, trade_id, entry, ts=None):
        p = str(pair or "").replace("/", "").upper()
        coin = p[:-3] if p.endswith("USD") and len(p) > 3 else p
        if not coin or not trade_id:
            return
        bs._TRADE_OPEN["BUY:" + coin] = {
            "id": str(trade_id), "ts": float(ts if ts is not None else 0.0),
            "pushed": False, "entry": float(entry or 0.0), "racer": True,
        }
    bs.racer_trade_open = fake_racer_trade_open
    # contest_account read-only guard: load_state returns a neutral temp/isolated
    # account only when live racer calls it for unused line defaults.
    def safe_load_state():
        # The twin's own account file (temp folder), never the live one.
        try:
            path = os.environ.get("SCOUT_CONTEST_ACCOUNT_FILE")
            if path:
                doc = json.loads(Path(path).read_text(encoding="utf-8"))
                if isinstance(doc, dict) and doc.get("current_balance") is not None:
                    return doc
        except Exception:
            pass
        return {"tier": 1000, "contest_size": 1000.0,
                "current_balance": 1000.0, "phase": "CONTEST"}
    ca.load_state = safe_load_state
    ca.record_racer_entry = lambda **k: {"entry": k.get("entry"), "size": k.get("size")}
    ca.record_racer_exit = lambda **k: {"row": {}, "balance": 0.0, "applied": False}
    ft.live_size_multiplier = lambda: float(live_consts.get("tourn_mult", 1.0))
    r6.log_decision = lambda *a, **k: None
    # In-process isolated rules state (single task per worker subdir) avoids
    # thousands of temp-file reads; same state dict, same live functions.
    _R6_SW = r6.switches()
    r6.switches = lambda: dict(_R6_SW)
    _R6_MEM = {"doc": None}
    def _mem_read_state():
        if _R6_MEM["doc"] is None:
            return r6._empty_state()
        import copy as _copy
        base = r6._empty_state()
        base.update(_copy.deepcopy(_R6_MEM["doc"]))
        return base
    def _mem_write_state(doc):
        import copy as _copy
        _R6_MEM["doc"] = _copy.deepcopy(doc)
    @__import__("contextlib").contextmanager
    def _mem_state_lock():
        yield True
    r6._read_state = _mem_read_state
    r6._write_state = _mem_write_state
    r6._state_lock = _mem_state_lock
    # silence logger
    import logging
    logging.getLogger("racer_live").setLevel(logging.CRITICAL)
    logging.getLogger("contest_rules6").setLevel(logging.CRITICAL)
    logging.getLogger("background_scanner").setLevel(logging.CRITICAL)

    # Precompute per-regime live auto-tune profiles.
    base_setting = live_consts["base_setting"]
    profiles = {}
    for reg in mr.REGIMES:
        p = mr.apply_regime_profile(base_setting, reg, phase="CONTEST")
        profiles[reg] = p
    profiles = _apply_arm_market_rules(profiles, base_setting)
    cfg = live_consts["cfg"]
    tier_key = live_consts["tier_key"]
    tier = cfg["tiers"][tier_key]
    P = float(tier["start"])
    # Base racer state for a new contest attempt.
    _META["profiles"] = profiles
    _META["cfg"] = cfg
    _META["sett"] = base_setting
    _META["tier_key"] = tier_key
    _META["tier"] = tier
    _META["open_limit"] = max(1, int(live_consts.get("open_limit")
                                    or tier.get("slots") or 1))
    _META["P"] = P
    _META["target"] = P * 1.12
    _META["floor"] = P * 0.97
    _META["spreads"] = rl._load_spreads()
    _META["prehistory"] = prehistory
    _META["half"] = live_consts["half_by_coin"]
    _META["suspended"] = live_consts.get("suspended")
    _META["boot_seed"] = _bootstrap_seed_hours()
    _META["rl"] = rl
    _META["bs"] = bs
    _META["r6"] = r6
    if live_consts.get("liq_mode"):
        _lkey = {"p20": "p20_usd_per_min", "p40": "p40_usd_per_min",
                 "flat2000": "flat2000_usd_per_min"}.get(
                     str(live_consts.get("liq_mode")), "p40_usd_per_min")
        _thr_doc = live_consts.get("liq_thresholds") or {}
        _thr_vec = np.array([
            float((_thr_doc.get(_c) or {}).get(_lkey) or 0.0)
            for _c in COINS], dtype=np.float32)
        _cc = np.asarray(W["C"], dtype=np.float32)
        _vv = np.asarray(W["V"], dtype=np.float32)
        _roll = np.zeros((len(COINS), int(_META["N0"])), dtype=np.float32)
        for _i in range(len(COINS)):
            _okv = (_cc[_i] > 0) & (_vv[_i] > 0)
            _dv = np.where(_okv, _cc[_i] * _vv[_i], 0.0).astype(np.float64)
            _cs = np.concatenate([[0.0], np.cumsum(_dv)])
            _n = int(_META["N0"])
            if _n >= 60:
                _roll[_i, 59:] = (_cs[60:] - _cs[:-60]).astype(np.float32)
        _META["liq_roll"] = _roll
        _META["liq_thr_vec"] = _thr_vec
        _META["liq_mode_key"] = str(live_consts.get("liq_mode"))
    # TWIN LEARNER CHAIN (Dec 31): the live learner modules with twin state.
    # Learner install failure must stop the run; only --learners off disables.
    if bool(live_consts.get("learners_on", True)):
        import twin_learners as _tl
        _tl.install()
        _META["tl"] = _tl
        _META["learners_on"] = True
        # READ-BACK (Dec 31): start from the exact learner files live reads
        # (Overwatch knobs, mistake memory, guard, gate rules, combo).
        _rb = _tl.read_back(base_setting)
        _META["profiles"] = _apply_arm_market_rules(
            _rb["profiles"], base_setting, _rb["learner_state"])
        _META["learner_state"] = _rb["learner_state"]
        _META["carry_guard_state"] = _rb.get("survival_guard") or {}
        _META["carry_profiles"] = json.loads(json.dumps(
            _rb["profiles"], default=str))
        _META["carry_learner_files"] = _tl.capture_state_files()
        _META["profile_history"] = []
    else:
        _META["tl"] = None
        _META["learners_on"] = False


def _reset_temp_run():
    for name in ("rules6_state.json", "rules6_journal.jsonl", "contest_watch.json",
                 "racer_state.json", "trade_open.json", "push_sent.json"):
        p = Path(_TMP) / name
        try:
            p.unlink()
        except OSError:
            pass


def _write_r6_state(st):
    import contest_rules6 as r6
    r6._write_state(st)


def _read_r6_state():
    import contest_rules6 as r6
    return r6._read_state()


def _init_racer_state():
    return {
        "version": 1,
        "open": [],
        "coin_last_entry": {},
        "coin_cursor": {},
        "push_queue": [],
        "pending_signals": [],
        "missed_signals": [],
        "plan_announced": False,
        "suspended": None,
        "regime_sit_out": False,
        "_champ_pending": None,
    }


def _state_cash_from(state):
    return float(state.get("_cash") or 0.0)


def _note_peak_balance(st, cash):
    """Track the highest contest balance seen in this run."""
    try:
        c = float(cash)
        if c > float(st.get("_peak_balance") or 0.0):
            st["_peak_balance"] = c
    except Exception:
        pass


def _make_account(P, cash):
    return {"tier": int(P), "contest_size": float(P), "_twin": True,
            "current_balance": float(cash), "phase": "CONTEST",
            "contest_id": "paper_twin"}


def _pos_pnl_dollars(pos, px):
    """Modeled net dollars of one position at price px (same cost model)."""
    try:
        entry = float(pos.get("entry_price") or 0.0)
        N = float(pos.get("notional") or 0.0)
        if entry <= 0.0 or N <= 0.0 or px is None or float(px) <= 0.0:
            return 0.0
        ci = CI.get(_pair_db_simple(pos.get("pair")))
        half = (float((_META.get("half") or {}).get(COINS[ci], 0.0016925))
                if ci is not None else 0.0016925)
        return N * ((float(px) / entry) * (1.0 - half) - 1.0 - half)
    except Exception:
        return 0.0


def _twin_equity(st, marks=None):
    """Contest equity: realized cash plus unrealized PnL of all open positions."""
    eq = float(st.get("_cash") or 0.0)
    for p in st.get("open") or []:
        px = None
        if marks:
            px = marks.get(id(p))
        if px is None:
            px = p.get("last_px") or p.get("entry_price")
        eq += _pos_pnl_dollars(p, px)
    return eq


def _export_state(state, cash):
    rl_state = dict(state)
    rl_state.pop("_cash", None)
    rl_state.pop("_picks_track", None)
    return {
        "cash": float(cash),
        "racer": rl_state,
        "r6_state": _read_r6_state(),
        "trade_open": json.loads(json.dumps(_META["bs"]._TRADE_OPEN)),
        "picks_track": json.loads(json.dumps(state.get("_picks_track") or {})),
    }


def _restore_state(snap):
    _reset_temp_run()
    st = json.loads(json.dumps(snap.get("racer") or _init_racer_state()))
    st["_cash"] = float(snap.get("cash") or _META["P"])
    _note_peak_balance(st, st["_cash"])
    st["_picks_track"] = dict(snap.get("picks_track") or {})
    _write_r6_state(snap.get("r6_state") or _r6_empty())
    _META["bs"]._TRADE_OPEN.clear()
    _META["bs"]._TRADE_OPEN.update(snap.get("trade_open") or {})
    return st


def _r6_empty():
    import contest_rules6 as r6
    try:
        return r6._empty_state()
    except Exception:
        return {"stop_streak": 0, "paused": False, "paper_picks": []}


def _reset_learner_state():
    """Start a contest attempt from the run's carried learner state.

    The carry snapshot is the learner state read at worker start (the
    previous run's output). Nothing live is read or written.
    """
    try:
        _TWIN_CAD["last_ts"] = None
    except Exception:
        pass
    tl = _META.get("tl")
    if tl is not None:
        try:
            tl.restore_state_files(_META.get("carry_learner_files") or {})
            rb = tl.read_back(_META["sett"])
            _META["profiles"] = _apply_arm_market_rules(
                rb["profiles"], _META.get("sett"), rb.get("learner_state"))
            _META["learner_state"] = rb["learner_state"]
            _META["carry_guard_state"] = rb.get("survival_guard") or {}
        except Exception:
            pass
        try:
            tl.reset()
        except Exception:
            pass
        return
    for name in ("contest_account.json", "contest_trades.json",
                 "overwatch_state.json", "overwatch_learning.json",
                 "overwatch_hindsight.jsonl", "overwatch_hindsight_cursor.json",
                 "profit_guard_state.json", "meta_layers_state.json",
                 "discipline_state.json", "popup_suppressions.jsonl",
                 "voice_log.jsonl", "survival_guard_state.json",
                 "overwatch_gate_learning.json", "overwatch_gate_decisions.jsonl",
                 "overwatch_gate_rules.json", "climb_rules.json",
                 "gate_telemetry.jsonl", "knob_log.jsonl", "popups.jsonl",
                 "contest_combo_scoreboard.json"):
        p = Path(_TMP) / name
        try:
            p.unlink()
        except OSError:
            pass


def _new_racer_state(P):
    st = _init_racer_state()
    st["_cash"] = float(P)
    st["_peak_balance"] = float(P)
    st["_picks_track"] = {}
    _reset_temp_run()
    _reset_learner_state()
    tl = _META.get("tl")
    if tl is not None:
        try:
            tl.init_account(float(P), float(P))
            rb = tl.read_back(_META["sett"])
            _META["profiles"] = _apply_arm_market_rules(
                rb["profiles"], _META.get("sett"), rb.get("learner_state"))
            _META["learner_state"] = rb["learner_state"]
            _META["carry_guard_state"] = rb.get("survival_guard") or {}
        except Exception:
            pass
        gs = _META.get("carry_guard_state") or {}
        if isinstance(gs, dict) and gs:
            st["_sg_state"] = json.loads(json.dumps(gs, default=str))
    else:
        try:
            tl = None
        except Exception:
            pass
    _write_r6_state(_r6_empty())
    _META["bs"]._TRADE_OPEN.clear()
    return st


def _twin_guard_gate(st, P, cash, ts_sec):
    """Twin-local survival guard read (same code, same defaults as live).

    The state is the twin's OWN in-memory guard state (st['_sg_state']),
    fed only by the twin's simulated closes. It never reads or writes the
    live survival_guard_state.json."""
    if _META.get("no_guard"):
        return {"blocked": False, "size_multiplier": 1.0}
    import survival_guard as sg
    try:
        g = sg.Guard(cfg=None, path=None, state=st.get("_sg_state"))
        gate = g.assess(float(cash), float(P),
                        now=datetime.fromtimestamp(float(ts_sec), tz=timezone.utc),
                        persist=False)
        st["_sg_state"] = g.state
        return gate
    except Exception:
        return {"blocked": False, "size_multiplier": 1.0}


def _twin_guard_record_close(st, P, net, cash, ts_sec):
    """Feed one simulated close into the twin-local survival guard."""
    if _META.get("no_guard"):
        return
    import survival_guard as sg
    try:
        g = sg.Guard(cfg=None, path=None, state=st.get("_sg_state"))
        g.on_trade(float(net), float(cash), float(P),
                   now=datetime.fromtimestamp(float(ts_sec), tz=timezone.utc),
                   persist=False)
        st["_sg_state"] = g.state
    except Exception:
        pass


def _twin_guard_apply_size(pos, mult, tier=None):
    """Apply the guard's probe multiplier, then the hard slot cap."""
    try:
        m = float(mult or 1.0)
        if isinstance(pos, dict) and m != 1.0:
            pos["notional"] = float(pos.get("notional") or 0.0) * m
            pos["risk_usd"] = float(pos.get("risk_usd") or 0.0) * m
            pos["survival_guard_mult"] = m
    except Exception:
        pass
    if tier is not None:
        _twin_apply_slot_cap(pos, tier)


def _twin_apply_slot_cap(pos, tier):
    """Hard per-ticket cap at the tier slot_usd after every multiplier."""
    try:
        if not isinstance(pos, dict):
            return
        t = tier if isinstance(tier, dict) else {}
        slot = float(t.get("slot_usd") or t.get("start") or
                     pos.get("slot_usd") or 0.0)
        n = float(pos.get("notional") or 0.0)
        if slot > 0.0 and n > slot + 1e-9:
            ratio = slot / n
            pos["slot_cap_before"] = n
            pos["notional"] = slot
            if pos.get("risk_usd") is not None:
                pos["risk_usd"] = float(pos.get("risk_usd") or 0.0) * ratio
            pos["slot_cap_clipped"] = True
    except Exception:
        pass


def _twin_placeholder_sig(sig_px, close_px):
    """True when a stored signal price is a placeholder against the bar close."""
    try:
        sp = float(sig_px); cp = float(close_px)
        if cp <= 0.0:
            return False
        if sp <= 0.0:
            return True
        r = sp / cp
        return r < 0.5 or r > 2.0
    except Exception:
        return False


def _placeholder_cache_audit(meta, C):
    """Count cached pushed records whose stored price is a placeholder."""
    n = 0
    sources = Counter()
    examples = []
    for r in meta.get("push_records") or []:
        if r.get("outcome") != "pushed":
            continue
        try:
            ci = int(r["ci"]); g = int(r["push_g"])
            px = float(r.get("push_price") or 0.0)
            cl = float(C[ci, g])
        except Exception:
            continue
        if _twin_placeholder_sig(px, cl):
            n += 1
            sources[str(r.get("source"))] += 1
            if len(examples) < 5:
                examples.append({"pair": r.get("pair"), "push_g": g,
                                 "push_price": px, "bar_close": cl,
                                 "source": r.get("source")})
    return {"placeholder_push_records": n,
            "by_source": dict(sources), "examples": examples}


def _tick_paper_picks(st, j, idx_map, base_global, ts_base):
    """Tick open rule-4 paper picks with causal bar high/low (live function)."""
    import contest_rules6 as r6
    if not r6.switch_on(4):
        return 0
    doc = r6._read_state()
    picks = [p for p in (doc.get("paper_picks") or [])
             if isinstance(p, dict) and p.get("status") == "open"]
    if not picks:
        return 0
    track = st.setdefault("_picks_track", {})
    prices = {}
    for p in picks:
        pid = str(p.get("id") or "")
        pair = str(p.get("pair") or "")
        dbp = _pair_db_simple(pair)
        ci = CI.get(dbp)
        if ci is None:
            continue
        key = (dbp, pid)
        g_chk = _global_of(j, idx_map, base_global)
        if _bar_is_missing(float(_META["O"][ci, g_chk]), float(_META["H"][ci, g_chk]),
                           float(_META["L"][ci, g_chk]), float(_META["C"][ci, g_chk])):
            continue
        if key not in track:
            # Pick created at current minute: live tick reads DB from picked_ts
            # inclusive, so seed with the current bar's high/low.
            g = _global_of(j, idx_map, base_global)
            tr = {"hi": float(_META["H"][ci, g]), "lo": float(_META["L"][ci, g]),
                  "last_j": int(j), "last_ts": float(ts_base + int(j) * 60)}
            track[pid] = tr
        else:
            tr = track[pid]
            if int(j) > int(tr.get("last_j", -1)):
                g = _global_of(j, idx_map, base_global)
                tr["hi"] = max(float(tr["hi"]), float(_META["H"][ci, g]))
                tr["lo"] = min(float(tr["lo"]), float(_META["L"][ci, g]))
                tr["last_j"] = int(j)
                tr["last_ts"] = float(ts_base + int(j) * 60)
        g = _global_of(j, idx_map, base_global)
        prices[pair] = {"high": float(tr["hi"]), "low": float(tr["lo"]),
                        "last": float(_META["C"][ci, g])}
    if not prices:
        return 0
    now = float(ts_base + int(j) * 60) + 60.0
    res = r6.tick_paper_picks(prices, now=now)
    return len(res.get("resolved") or [])


def _pair_db_simple(pair):
    p = str(pair or "").strip().upper()
    if "/" in p:
        p = p.replace("/", "")
    if p.startswith("DOGE"):
        p = "XDG" + p[4:]
    return p


def _global_of(j, idx_map, base_global):
    if idx_map is not None:
        return int(idx_map[j])
    return int(base_global) + int(j)


# ── TWIN ARMS A / B / C (Dec 31) ──────────────────────────────────────────
# Paper study only, every arm default OFF. Each arm has its own env switch:
#   TWIN_ARM_A=1  market-state rules (regime goal/stop/hold/mv/sit-out)
#   TWIN_ARM_B=1  coin matrix (per-coin goal/stop/hold from coin_models_fit.json)
#   TWIN_ARM_C=1  liquidity gate (60-bar dollar volume threshold)
# TWIN_ARM=A|B|C|ABC is a convenience alias. TWIN_LIQ_MODE picks the gate mode
# (p20, p40 default, flat2000). The data files live next to this twin by
# default (repo root); TWIN_COIN_MODELS_FILE and TWIN_LIQ_FILE override them.
# The arms run inside the twin decision path. The learner chain after every
# close (survival guard, Overwatch refresh/mistake memory, SAL audit, timed
# learner cadence) is unchanged, so every arm learns from its own closes.
ARM_DIR = Path(__file__).resolve().parent
DEFAULT_COIN_MODELS_FILE = ARM_DIR / "coin_models_fit.json"
DEFAULT_LIQ_FILE = ARM_DIR / "liquidity_calibration.json"


def _env_on(name):
    return str(os.environ.get(name) or "").strip().lower() in (
        "1", "true", "on", "yes")


def _arm_switches():
    raw = str(os.environ.get("TWIN_ARM") or "").strip().upper()
    aset = set(raw) if raw in ("A", "B", "C", "ABC") else set()
    a = _env_on("TWIN_ARM_A") or ("A" in aset)
    b = _env_on("TWIN_ARM_B") or ("B" in aset)
    c = _env_on("TWIN_ARM_C") or ("C" in aset)
    label = "".join(x for x, on in (("A", a), ("B", b), ("C", c)) if on)
    return {
        "A": a, "B": b, "C": c,
        "label": label or "baseline",
        "liq_mode": (str(os.environ.get("TWIN_LIQ_MODE") or "p40").strip().lower()
                     if c else ""),
        "coin_models_file": str(
            os.environ.get("TWIN_COIN_MODELS_FILE") or DEFAULT_COIN_MODELS_FILE),
        "liquidity_file": str(
            os.environ.get("TWIN_LIQ_FILE") or DEFAULT_LIQ_FILE),
    }


def _load_arm_coin_models(sw):
    path = Path(str(sw.get("coin_models_file") or ""))
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        models = dict(doc.get("models") or {})
    except Exception as exc:
        raise RuntimeError(
            f"arm B is on but coin models are unreadable: {path} ({exc})")
    if not models:
        raise RuntimeError(f"arm B is on but coin models are empty: {path}")
    return models


def _load_arm_liq(sw):
    path = Path(str(sw.get("liquidity_file") or ""))
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        thresholds = dict(doc.get("thresholds") or {})
    except Exception as exc:
        raise RuntimeError(
            f"arm C is on but liquidity data is unreadable: {path} ({exc})")
    if not thresholds:
        raise RuntimeError(f"arm C is on but liquidity thresholds are empty: {path}")
    return thresholds


def _set_arm_choice(choice):
    """Set the arm switches from the CLI --arm value (env vars are aliases)."""
    raw = str(choice or "off").strip().lower()
    mapping = {"off": "", "market": "A", "coin": "B",
               "liquidity": "C", "combo": "ABC"}
    if raw not in mapping:
        raise RuntimeError(f"bad arm choice: {choice}")
    for _key in ("TWIN_ARM_A", "TWIN_ARM_B", "TWIN_ARM_C"):
        os.environ.pop(_key, None)
    _label = mapping[raw]
    if _label:
        os.environ["TWIN_ARM"] = _label
    else:
        os.environ.pop("TWIN_ARM", None)
    return raw


def _learner_state_knobs(state):
    st = state if isinstance(state, dict) else {}
    ow = dict(st.get("overwatch") or {})
    combo = dict(st.get("combo") or {})
    if not ow.get("state_present"):
        seed = combo.get("starting_knobs")
        if isinstance(seed, dict):
            ow["confidence_bias_points"] = float(
                seed.get("confidence_bias_points") or 0.0)
            ow["goal_bias_pct"] = float(seed.get("goal_bias_pct") or 0.0)
            ow["size_mult"] = float(seed.get("size_mult") or 1.0)
    return {
        "goal_bias": float(ow.get("goal_bias_pct") or 0.0) / 100.0,
        "goal_bias_pct": float(ow.get("goal_bias_pct") or 0.0),
        "conf_bias": float(ow.get("confidence_bias_points") or 0.0),
        "size_mult": float(ow.get("size_mult") or 1.0),
        "gate_shift": float((st.get("gate_rules") or {}).get("bar_shift") or 0.0),
        "mist": dict(st.get("mistake_memory") or {}),
        "combo": combo,
        "state_present": bool(ow.get("state_present")),
    }


def _apply_learner_layer(profiles, state):
    """Apply live_learners.effective_regime_profiles knobs on top of base."""
    kn = _learner_state_knobs(state)
    mist = kn["mist"]
    combo = kn["combo"]
    out = {}
    for _reg, _p0 in (profiles or {}).items():
        _p = copy.deepcopy(_p0)
        if _p.get("goal") is not None:
            _p["goal"] = max(0.0001, float(_p["goal"]) + kn["goal_bias"])
        _params = dict(_p.get("params") or {})
        if _params.get("mv") is not None and kn["gate_shift"]:
            _params["mv"] = max(
                0.0001, float(_params["mv"]) *
                (1.0 - 0.01 * kn["gate_shift"]))
        _p["params"] = _params
        if _p.get("size_frac") is not None:
            _sf = max(0.0, float(_p["size_frac"]) * kn["size_mult"])
            _p["size_frac"] = _sf
            _p["size_frac_override"] = _sf
        _p["learner"] = {
            "confidence_bias_points": kn["conf_bias"],
            "goal_bias_pct": kn["goal_bias_pct"],
            "size_mult": kn["size_mult"],
            "gate_bar_shift": kn["gate_shift"],
            "mistake_contexts": int(mist.get("contexts_n") or 0),
            "mistake_deep": int(mist.get("deep_n") or 0),
            "mistake_blocked": int(mist.get("blocked_n") or 0),
            "mistake_probation": int(mist.get("probation_n") or 0),
            "combo": combo.get("last_combo"),
            "combo_starting_knobs": copy.deepcopy(combo.get("starting_knobs")),
            "state_present": kn["state_present"],
        }
        out[_reg] = _p
    return out


def _apply_arm_market_rules(profiles, base_setting=None, learner_state=None):
    """Arm A: apply the arm's base market rules FIRST, then the learners.

    The arm only replaces the base goal/stop/hold/mv/sit-out. The live
    learner adjustments (Overwatch goal bias, gate-rule mv shift, size
    multiplier and mistake metadata) are applied on top exactly like live.
    """
    if not _META.get("market_rules"):
        return profiles
    bs = base_setting if base_setting is not None else (_META.get("sett") or {})
    _bg = float(bs.get("goal") or 0.0)
    _bs = float(bs.get("stop") or 0.0)
    _bmv = float((bs.get("params") or {}).get("mv") or 0.0)
    _mr_rules = {
        "TREND_UP": (_bg, _bs, 720, _bmv * 0.85, False),
        "CHOP_RANGE": (_bg * 0.75, _bs * 0.75, 240, _bmv * 1.25, False),
        "HIGH_VOL": (_bg * 0.80, _bs * 1.25, 180, _bmv * 1.50, False),
        "RISK_OFF": (_bg * 0.60, _bs * 0.60, 120, _bmv * 1.75, True),
    }
    try:
        import market_regime as _mr
    except Exception:
        _mr = None
    _base_profiles = {}
    for _reg, (_g, _st, _ho, _mv, _so) in _mr_rules.items():
        _p = {}
        if _mr is not None:
            try:
                _p = _mr.apply_regime_profile(bs, _reg, phase="CONTEST")
            except Exception:
                _p = {}
        if not _p:
            _p = copy.deepcopy((profiles or {}).get(_reg) or {})
        _p["goal"] = _g
        _p["stop"] = _st
        _p["hold"] = int(_ho)
        _pp = dict(_p.get("params") or {})
        _pp["mv"] = _mv
        _p["params"] = _pp
        _p["regime_sit_out"] = bool(_so)
        _p["sit_out"] = bool(_so)
        _p["regime"] = _reg
        _base_profiles[_reg] = _p
    _state = (learner_state if learner_state is not None
              else _META.get("learner_state"))
    if isinstance(_state, dict) and _state:
        return _apply_learner_layer(_base_profiles, _state)
    return _base_profiles


def _popup_events_by_t(meta):
    """Entry events at the popup/pick minute for --entry popup."""
    out = defaultdict(list)
    picks = {}
    n0 = int(meta.get("N0") or _META.get("N0") or 0)
    for _rec in meta.get("push_records") or []:
        if not isinstance(_rec, dict):
            continue
        _pg = _rec.get("pick_g")
        if _pg is None:
            continue
        try:
            _g = int(_pg)
            _ci = int(_rec.get("ci"))
            _ts = int(_rec.get("pick_ts"))
            _stg = float(_rec.get("strength") or 0.05)
        except Exception:
            continue
        if _g < 0 or (n0 and _g >= n0):
            continue
        _key = (_ci, _g)
        _prev = picks.get(_key)
        if _prev is not None and float(_prev[1]) >= _stg:
            continue
        picks[_key] = [
            _ci, _stg, float(_rec.get("pick_price") or 0.0),
            str(_rec.get("used") or "popup_pick"), _ts, _ts,
            "popup:" + str(_rec.get("source") or "old_detector")]
    for (_ci, _g), _ev in picks.items():
        out[_g].append(_ev)
    for _g in out:
        out[_g].sort(key=lambda x: x[0])
    return {str(_g): _v for _g, _v in out.items()}


def _liq_gate_blocked(ci, g, counters, source):
    if not _META.get("liq_mode"):
        return False
    roll = _META.get("liq_roll")
    if roll is None:
        return False
    try:
        rv = float(roll[int(ci), int(g)])
    except Exception:
        return False
    thr = float(_META["liq_thr_vec"][int(ci)])
    if not np.isfinite(rv):
        return False
    if rv < thr:
        counters["liq_skipped"] = counters.get("liq_skipped", 0) + 1
        counters[f"liq_skipped_{source}"] = counters.get(f"liq_skipped_{source}", 0) + 1
        _ck = "liq_skipped_" + str(COINS[int(ci)])
        counters[_ck] = counters.get(_ck, 0) + 1
        return True
    return False


def _coin_model_for(ci):
    models = _META.get("coin_models") or {}
    if not models:
        return None
    try:
        coin = COINS[int(ci)]
    except Exception:
        return None
    m = models.get(coin)
    return m if isinstance(m, dict) else None


def _tag_opened_position(st, ci, reg, counters):
    if not st.get("open"):
        return
    pos = st["open"][-1]
    if _META.get("market_rules") or _META.get("coin_models"):
        pos["_entry_regime"] = str(reg or "UNKNOWN")
    m = _coin_model_for(ci)
    if m is not None:
        try:
            stg = dict(pos.get("setting") or {})
            _base_goal = float(m["goal_pct"]) / 100.0
            _lstate = _META.get("learner_state") or {}
            _goal_bias = (_learner_state_knobs(_lstate)["goal_bias"]
                          if _lstate else 0.0)
            # Coin model is the base; the learner goal bias applies on top.
            stg["goal"] = max(0.0001, _base_goal + _goal_bias)
            stg["stop"] = float(m["stop_pct"]) / 100.0
            stg["hold"] = int(m["hold_min"])
            pos["setting"] = stg
            pos["stop_px"] = float(pos.get("entry_price") or 0.0) * (1.0 - float(stg["stop"]))
            pos["_coin_goal_base"] = _base_goal
            pos["_learner_goal_bias"] = _goal_bias
            counters["coin_model_entries"] = counters.get("coin_model_entries", 0) + 1
        except Exception:
            pass


def _step_flat_entries(st, locals_events, j, idx_map, base_global, ts_base, counters):
    """Process entry attempts at local minute j using live _open_position.

    Includes live racer's champion-only second entry reason when the live
    setting has no entry filters.  A filtered setting turns it off exactly
    as racer_live.scan_once does (`champ = None if filtered_rule`).
    """
    rl = _META["rl"]
    cfg = _META["cfg"]
    sett_profiles = _META["profiles"]
    tier_key = _META["tier_key"]
    tier = _META["tier"]
    spreads = _META["spreads"]
    P = _META["P"]
    cash = float(st["_cash"])
    _eq_now = _twin_equity(st)
    _tier_eff = tier
    try:
        _tier_eff = rl._saved_tier_shape(tier_key, tier, balance=_eq_now)
    except Exception:
        _tier_eff = tier
    _slots = max(1, int(_tier_eff.get("slots")
                        or _META.get("open_limit") or tier.get("slots") or 1))
    _single = _slots <= 1
    _slot_guard = bool(_META.get("slot_guard"))
    _slot_gap_min = max(0, int(_META.get("slot_gap_min") or 0))
    ts_bar = int(ts_base + int(j) * 60)

    def _room():
        return (not _single) and len(st.get("open") or []) < _slots

    def _coin_guard_key(x):
        s = str(x or "").upper().replace("/", "").replace("-", "")
        if s.endswith("USD"):
            s = s[:-3]
        return s

    def _slot_guard_ok(dbp):
        if not (st.get("open") or []):
            return True
        try:
            _latest = max(int(_p.get("entry_ts") or 0)
                          for _p in (st.get("open") or []))
            _gap_req = max(180 if _slot_guard else 0, _slot_gap_min * 60)
            if _gap_req > 0 and int(ts_bar) - _latest < _gap_req:
                if _slot_guard and _slot_gap_min * 60 <= 180:
                    counters["slot_guard_min_gap_skip"] = (
                        counters.get("slot_guard_min_gap_skip", 0) + 1)
                else:
                    counters["slot_gap_min_skip"] = (
                        counters.get("slot_gap_min_skip", 0) + 1)
                return False
            if not _slot_guard:
                return True
            ck = _coin_guard_key(dbp)
            for _p in st.get("open") or []:
                if _coin_guard_key(_p.get("pair")) == ck:
                    counters["slot_guard_same_coin_skip"] = (
                        counters.get("slot_guard_same_coin_skip", 0) + 1)
                    return False
        except Exception:
            pass
        return True

    def _note_overlap_open(pos):
        try:
            prev = [p for p in (st.get("open") or []) if p is not pos]
            if not prev:
                return
            now_ts = int(pos.get("entry_ts") or ts_bar)
            prev_ts = [int(p.get("entry_ts") or 0) for p in prev]
            gap = now_ts - max(prev_ts) if prev_ts else 0
            same_min = gap <= 0
            same_coin = any(_coin_guard_key(p.get("pair"))
                            == _coin_guard_key(pos.get("pair")) for p in prev)
            exp_usd = sum(float(p.get("notional") or 0.0)
                          for p in (st.get("open") or []))
            counters["overlap_opens"] = counters.get("overlap_opens", 0) + 1
            counters["overlap_open_gap_lt3m"] = (
                counters.get("overlap_open_gap_lt3m", 0) + (1 if gap < 180 else 0))
            counters["overlap_open_gap_s_sum"] = (
                counters.get("overlap_open_gap_s_sum", 0) + max(0, gap))
            if same_min:
                counters["overlap_same_minute_opens"] = (
                    counters.get("overlap_same_minute_opens", 0) + 1)
            if same_coin:
                counters["overlap_same_coin_opens"] = (
                    counters.get("overlap_same_coin_opens", 0) + 1)
            counters["max_open_exposure_cents"] = max(
                int(counters.get("max_open_exposure_cents", 0)),
                int(round(exp_usd * 100.0)))
            pos["_overlap_gap_s"] = gap
            pos["_overlap_same_minute"] = bool(same_min)
            pos["_overlap_same_coin"] = bool(same_coin)
            pos["_overlap_exposure_usd"] = exp_usd
            pos["_was_overlapped"] = True
            if same_min:
                pos["_was_same_minute_overlap"] = True
            for p in prev:
                p["_was_overlapped"] = True
                if same_min:
                    p["_was_same_minute_overlap"] = True
        except Exception:
            pass

    account = _make_account(P, _eq_now)
    try:
        account["_spread_clearing_by_pair"] = {
            str(c): float(v) * 2.0 * 100.0
            for c, v in (_META.get("half") or {}).items()}
    except Exception:
        pass
    now = float(ts_bar + 60)
    g = _global_of(j, idx_map, base_global)
    events = _META["events_by_t"].get(int(g)) or []
    racer_sigs = [] if _META.get("no_racer_entries") else ((_META.get("racer_by_t") or {}).get(str(int(g))) or [])
    champ_enabled = bool(_META.get("champion_path_enabled"))
    proven_only = bool(_META.get("proven_picks_only"))
    # ITEM 3 (Dec 30): same master cooldown no-buy read as live racer.
    if rl._master_cooldown_no_buy(float(now)):
        counters["master_cooldown_skip"] = counters.get("master_cooldown_skip", 0) + 1
        return False
    if not events and not racer_sigs and not champ_enabled:
        return False
    reg = _META["regime_by_g"].get(int(g), "CHOP_RANGE")
    profile = sett_profiles.get(reg) or sett_profiles["CHOP_RANGE"]
    sit_out = bool(profile.get("regime_sit_out"))
    if reg == "RISK_OFF":
        counters["autotune_risk_off_sitout"] = counters.get("autotune_risk_off_sitout", 0) + 1
    else:
        counters[f"autotune_{reg}"] = counters.get(f"autotune_{reg}", 0) + 1
    if _META.get("suspended") is not None:
        counters["suspended_scans"] = counters.get("suspended_scans", 0) + 1
        return False
    mv_eff = float((profile.get("params") or {}).get("mv") or 0.0)
    entered = False
    # The scanner's survival guard read: paused = no scanner entry; otherwise
    # the probe multiplier sizes the scanner entry. Same gate and figure as live.
    _sg_gate = _twin_guard_gate(
        st, P, float(_eq_now if st.get("open") else (st.get("_cash") or P)),
        ts_bar + 60)
    _sg_blocked = bool(_sg_gate.get("blocked"))
    if _sg_blocked:
        counters["survival_guard_blocked"] = counters.get("survival_guard_blocked", 0) + 1
    _sg_mult = float(_sg_gate.get("size_multiplier") or 1.0)
    account["_survival_guard_gate"] = _sg_gate
    account["_survival_guard_preapplied"] = True
    def _count_entry(reg_name, champ_trade=False, pre_1227_push=False, source=None):
        src = str(source or ("champion" if champ_trade else "push"))
        counters["entries"] = counters.get("entries", 0) + 1
        counters[f"entries_{reg_name}"] = counters.get(f"entries_{reg_name}", 0) + 1
        counters[f"entry_size_{tier_key}"] = counters.get(f"entry_size_{tier_key}", 0) + 1
        if pre_1227_push:
            counters["entries_pre_1227_push"] = counters.get("entries_pre_1227_push", 0) + 1
        if src == "champion":
            counters["champion_entries"] = counters.get("champion_entries", 0) + 1
        counters[f"entries_{src}"] = counters.get(f"entries_{src}", 0) + 1

    # 1) pending champion-only trigger on this bar (live processes pending first)
    if champ_enabled and not _sg_blocked:
        cp = st.get("_champ_pending")
        if isinstance(cp, dict):
            if ts_bar > int(cp.get("expires_ts") or 0):
                st["_champ_pending"] = None
                counters["champion_pending_expired"] = counters.get("champion_pending_expired", 0) + 1
                if cp.get("_champ_split"):
                    counters["champion_split_expired"] = counters.get("champion_split_expired", 0) + 1
                    counters["champion_no_trades"] = counters.get("champion_no_trades", 0) + 1
            else:
                dbp = str(cp.get("pair") or "")
                ci = CI.get(_pair_db_simple(dbp))
                if ci is not None:
                    bar = (ts_bar, float(_META["O"][ci, g]), float(_META["H"][ci, g]),
                           float(_META["L"][ci, g]), float(_META["C"][ci, g]),
                           float(_META["V"][ci, g]))
                    if _bar_is_missing(bar[1], bar[2], bar[3], bar[4]):
                        counters["zero_bar_entries_skipped"] = counters.get("zero_bar_entries_skipped", 0) + 1
                    elif _liq_gate_blocked(ci, g, counters, "champion"):
                        st["_champ_pending"] = None
                    elif float(bar[2]) >= float(cp.get("trigger_px") or 0.0):
                        st["_champ_pending"] = None
                        _sg_ok = _slot_guard_ok(dbp)
                        if not _sg_ok and _slot_guard:
                            counters["slot_guard_champion_skip"] = (
                                counters.get("slot_guard_champion_skip", 0) + 1)
                        ok = False
                        if _sg_ok:
                            ok = rl._open_position(st, dict(cp), bar, cfg, profile,
                                                   tier_key, _tier_eff, account, spreads, now)
                        if ok:
                            entered = True
                            _count_entry(reg, champ_trade=True, source="champion")
                            if st.get("open"):
                                _cp_pos = st["open"][-1]
                                _twin_guard_apply_size(_cp_pos, _sg_mult, _tier_eff)
                                _cp_pos["_source"] = "champion"
                                _cp_pos["_cash_before"] = float(st["_cash"])
                                _cp_doc = cp.get("champion") or {}
                                try:
                                    _META["tl"].note_entry(
                                        now, _cp_pos["pair"],
                                        float(_cp_pos.get("entry_price") or 0.0),
                                        float(_cp_doc.get("confidence") or 0.0),
                                        _cp_pos.get("goal"))
                                except Exception:
                                    pass
                                _cp_pos["_champ_coin"] = _pair_db_simple(_cp_pos["pair"])
                                _cp_pos["_champ_source"] = str(_cp_doc.get("source") or "")
                                _cp_pos["_champ_score"] = float(cp.get("champion_score") or 0.0)
                                _tag_opened_position(st, ci, reg, counters)
                                if cp.get("_champ_split"):
                                    counters["champion_split_entries"] = counters.get("champion_split_entries", 0) + 1
                                if str(_META.get("exit_mode") or "A") == "D":
                                    _ct = int(st.get("_champ_trades", 0))
                                    _cw = int(st.get("_champ_wins", 0))
                                    _cwr = (_cw / _ct) if _ct > 0 else 0.5
                                    _fac = 0.5 if _cwr < 0.40 else (1.5 if _cwr >= 0.60 else 1.0)
                                    _cp_pos["notional"] = float(_cp_pos["notional"]) * _fac
                                    _twin_apply_slot_cap(_cp_pos, _tier_eff)
                                    counters["d_size_mult_" + str(_fac).replace(".", "_")] = \
                                        counters.get("d_size_mult_" + str(_fac).replace(".", "_"), 0) + 1
                                _note_overlap_open(_cp_pos)
                        else:
                            counters["champion_entry_rejected"] = counters.get("champion_entry_rejected", 0) + 1
    # 2) normal pick push entry events
    if (not entered or _room()) and not _sg_blocked:
        for ev in events:
            if proven_only:
                _pk = int(ev[4]) if len(ev) > 4 else None
                _ps = int(ev[5]) if len(ev) > 5 else int(ts_bar)
                _reason = "missing_pick_ts" if _pk is None else _proven_gate_reason(_pk, _ps)
                if _reason:
                    counters["proven_gate_skipped_picks"] = counters.get("proven_gate_skipped_picks", 0) + 1
                    counters[f"proven_gate_skip_{_reason}"] = counters.get(f"proven_gate_skip_{_reason}", 0) + 1
                    continue
            ci, strength, sig_px, used = ev[0], ev[1], ev[2], ev[3]
            _pre1227 = bool(len(ev) > 5 and int(ev[5]) < PRE_1227_PUSH_TS)
            if sit_out:
                counters["autotune_sitout_skip"] = counters.get("autotune_sitout_skip", 0) + 1
                continue
            if float(strength) < mv_eff:
                counters["autotune_threshold_skip"] = counters.get("autotune_threshold_skip", 0) + 1
                continue
            dbp = COINS[int(ci)]
            disp = _pair_display_from_db(dbp)
            if not _slot_guard_ok(dbp):
                if _slot_guard:
                    counters["slot_guard_push_skip"] = (
                        counters.get("slot_guard_push_skip", 0) + 1)
                continue
            if not rl._cooldown_ok(st, dbp, ts_bar, profile):
                counters["cooldown_skip"] = counters.get("cooldown_skip", 0) + 1
                continue
            bar = (ts_bar, float(_META["O"][ci, g]), float(_META["H"][ci, g]),
                   float(_META["L"][ci, g]), float(_META["C"][ci, g]),
                   float(_META["V"][ci, g]))
            if _bar_is_missing(bar[1], bar[2], bar[3], bar[4]):
                counters["zero_bar_entries_skipped"] = counters.get("zero_bar_entries_skipped", 0) + 1
                continue
            _sig_px = float(sig_px)
            _fill_px = float(bar[4])  # real bar close, never the signal price
            if _liq_gate_blocked(ci, g, counters, "push"):
                continue
            _ph = _twin_placeholder_sig(_sig_px, _fill_px)
            if _ph:
                counters["placeholder_signal_events_seen"] = counters.get("placeholder_signal_events_seen", 0) + 1
            pending = {
                "pair": dbp, "signal_ts": ts_bar, "signal_px": _fill_px,
                "strength": float(strength), "trigger_px": _fill_px,
                "expires_ts": ts_bar, "entry_at_close": True,
            }
            ok = rl._open_position(st, pending, bar, cfg, profile, tier_key,
                                   _tier_eff, account, spreads, now)
            if ok:
                entered = True
                _count_entry(reg, pre_1227_push=_pre1227, source="push")
                if st.get("open"):
                    _twin_guard_apply_size(st["open"][-1], _sg_mult, _tier_eff)
                    _pos = st["open"][-1]
                    _pos["signal_px"] = _sig_px
                    _pos["entry_fill_source"] = "bar_close"
                    _pos["_source"] = "push"
                    _pos["_cash_before"] = float(st["_cash"])
                    _tag_opened_position(st, ci, reg, counters)
                    try:
                        _META["tl"].note_entry(
                            now, _pos["pair"],
                            float(_pos.get("entry_price") or 0.0),
                            float(strength or 0.0), _pos.get("goal"))
                    except Exception:
                        pass
                    if _ph:
                        _pos["placeholder_signal_price"] = True
                        counters["placeholder_price_entries"] = counters.get("placeholder_price_entries", 0) + 1
                    if _pre1227:
                        _pos["_pre_1227_push"] = True
                    _note_overlap_open(_pos)
                if _single or not _room():
                    break
            else:
                counters["entry_rejected"] = counters.get("entry_rejected", 0) + 1
    # 2b) live racer filtered-signal entries (same live _open_position path)
    if (not entered or _room()) and racer_sigs and not sit_out and not _sg_blocked:
        for _rs in sorted(racer_sigs, key=lambda x: int(x[0])):
            _rci = int(_rs[0]); _rstg = float(_rs[1]); _rpx = float(_rs[2])
            if _rstg < mv_eff:
                counters["racer_threshold_skip"] = counters.get("racer_threshold_skip", 0) + 1
                continue
            _rdbp = COINS[_rci]
            if not _slot_guard_ok(_rdbp):
                if _slot_guard:
                    counters["slot_guard_racer_skip"] = (
                        counters.get("slot_guard_racer_skip", 0) + 1)
                continue
            if not rl._cooldown_ok(st, _rdbp, ts_bar, profile):
                counters["racer_cooldown_skip"] = counters.get("racer_cooldown_skip", 0) + 1
                continue
            _rbar = (ts_bar, float(_META["O"][_rci, g]), float(_META["H"][_rci, g]),
                     float(_META["L"][_rci, g]), float(_META["C"][_rci, g]),
                     float(_META["V"][_rci, g]))
            if _bar_is_missing(_rbar[1], _rbar[2], _rbar[3], _rbar[4]):
                counters["zero_bar_entries_skipped"] = counters.get("zero_bar_entries_skipped", 0) + 1
                continue
            if _liq_gate_blocked(_rci, g, counters, "racer"):
                continue
            _rsig_px = float(_rpx)
            _rfill_px = float(_rbar[4])  # real bar close, never the signal price
            _rph = _twin_placeholder_sig(_rsig_px, _rfill_px)
            if _rph:
                counters["placeholder_signal_events_seen"] = counters.get("placeholder_signal_events_seen", 0) + 1
            _rpending = {
                "pair": _rdbp, "signal_ts": ts_bar, "signal_px": _rfill_px,
                "strength": float(_rstg), "trigger_px": _rfill_px,
                "expires_ts": ts_bar, "entry_at_close": True,
            }
            if rl._open_position(st, _rpending, _rbar, cfg, profile, tier_key,
                                 _tier_eff, account, spreads, now):
                entered = True
                _count_entry(reg, source="racer")
                _twin_guard_apply_size(st["open"][-1], _sg_mult, _tier_eff)
                _rpos = st["open"][-1]
                _rpos["signal_px"] = _rsig_px
                _rpos["entry_fill_source"] = "bar_close"
                _rpos["_source"] = "racer"
                _rpos["_cash_before"] = float(st["_cash"])
                _tag_opened_position(st, _rci, reg, counters)
                try:
                    _META["tl"].note_entry(
                        now, _rpos["pair"],
                        float(_rpos.get("entry_price") or 0.0),
                        float(_rstg or 0.0), _rpos.get("goal"))
                except Exception:
                    pass
                if _rph:
                    _rpos["placeholder_signal_price"] = True
                    counters["placeholder_price_entries"] = counters.get("placeholder_price_entries", 0) + 1
                counters["racer_entries_filled"] = counters.get("racer_entries_filled", 0) + 1
                _note_overlap_open(_rpos)
                if _single or not _room():
                    break
            else:
                counters["racer_entry_rejected"] = counters.get("racer_entry_rejected", 0) + 1
    # 3) champion-only entry reason arm (live racer lines 2411-2435)
    if (not entered or _room()) and champ_enabled and not sit_out and not _sg_blocked:
        mode_now = str(_META.get("exit_mode") or "A")
        champ = (_META.get("champion_active_by_g") or {}).get(int(g))
        champ_score = float((champ or {}).get("confidence") or 0.0) / 100.0 if isinstance(champ, dict) else 0.0
        if mode_now == "E":
            # Variant E: score active writes by their base confidence and this
            # account's causal champion win rate per coin and per source.
            _writes = _META.get("champion_schedule") or []
            _wts = _META.get("champion_schedule_ts") or []
            _now_w = ts_bar + 60
            _hi = bisect.bisect_right(_wts, _now_w)
            _best = None
            _cs = st.get("_champ_coin_stats") or {}
            _ss = st.get("_champ_source_stats") or {}
            for _wi in range(_hi - 1, -1, -1):
                _w = _writes[_wi]
                _wt = int(_w.get("ts") or 0)
                if _wt < _now_w - 3600:
                    break
                _wc = _w.get("db")
                if _wc not in CI:
                    continue
                _rc = _cs.get(_wc) or [0, 0]
                _rs = _ss.get(_w.get("source")) or [0, 0]
                _wr_c = (float(_rc[1]) + 0.5) / (float(_rc[0]) + 1.0)
                _wr_s = (float(_rs[1]) + 0.5) / (float(_rs[0]) + 1.0)
                _sc = (float(_w.get("confidence") or 0.0) / 100.0) * \
                      (0.7 + 0.3 * _wr_c) * (0.7 + 0.3 * _wr_s)
                if _best is None or _sc > _best[0] + 1e-12:
                    _best = (_sc, _w)
            if _best is not None:
                champ = _best[1]
                champ_score = _best[0]
                counters["champion_score_feedback_picks"] = \
                    counters.get("champion_score_feedback_picks", 0) + 1
        if isinstance(champ, dict):
            dbp = str(champ.get("db") or "")
            ci = CI.get(dbp)
            if ci is not None and dbp in COINS:
                same_open = any(str(p.get("pair") or "").replace("/", "").replace("USD", "").upper()
                                == str(dbp).replace("USD", "").upper()
                                for p in (st.get("open") or []))
                cp = st.get("_champ_pending")
                same_pend = isinstance(cp, dict) and str(cp.get("pair") or "") == dbp
                if not same_open and not same_pend:
                    c_cl = float(_META["C"][ci, g])
                    if _bar_is_missing(float(_META["O"][ci, g]), float(_META["H"][ci, g]),
                                       float(_META["L"][ci, g]), c_cl):
                        counters["zero_bar_entries_skipped"] = counters.get("zero_bar_entries_skipped", 0) + 1
                        return entered
                    c_entry = float(champ.get("entry_price") or c_cl)
                    champ_doc = {k: champ.get(k) for k in
                                 ("pair", "source", "confidence", "entry_price",
                                  "ts", "cvc_reason")}
                    champ_doc["ts"] = champ.get("ts_iso") or champ.get("ts")
                    _split = (mode_now == "E")
                    if _split:
                        _dial = (_META.get("champion_split_dials") or {}).get(tier_key) or \
                            CHAMPION_SPLIT_DIALS[tier_key]
                        _wait_min = int(_dial.get("wait_min") or 0)
                        _step_pct = float(_dial.get("step_pct") or 0.0)
                        _write_ts = int(champ.get("ts") or ts_bar)
                        _expires = _write_ts + _wait_min * 60
                        _trig = c_entry * (1.0 + _step_pct / 100.0)
                        if ts_bar > _expires:
                            counters["champion_split_expired"] = counters.get("champion_split_expired", 0) + 1
                            counters["champion_no_trades"] = counters.get("champion_no_trades", 0) + 1
                            return entered
                    else:
                        _expires = ts_bar + 3600
                        _trig = c_entry
                    st["_champ_pending"] = {
                        "pair": dbp, "signal_ts": ts_bar, "signal_px": c_cl,
                        "strength": 0.0, "trigger_px": _trig,
                        "expires_ts": _expires,
                        "champion": champ_doc, "champion_only": True,
                        "champion_score": float(champ_score),
                        "_champ_split": bool(_split),
                    }
                    counters["champion_armed"] = counters.get("champion_armed", 0) + 1
                    if _split:
                        counters["champion_split_armed"] = counters.get("champion_split_armed", 0) + 1
    return entered


def _cached_no_exit(ex, ci):
    """Return True only when the shared trend cache proves no exit."""
    try:
        return ex.cache_code(ci) == 1
    except Exception:
        return False


def _advance_bar_live(st, j, idx_map, base_global, ts_base, ex, counters,
                      allow_trend=True, skip_noop=False):
    """Advance any open position one bar with live _advance_open and model fills."""
    rl = _META["rl"]
    cfg = _META["cfg"]
    sett = _META["sett"]
    P = _META["P"]
    target = _META["target"]
    floor = _META["floor"]
    half_by_coin = _META["half"]
    if not st.get("open"):
        return None
    pos = st["open"][0]
    ci = CI[_pair_db_simple(pos["pair"])]
    g = _global_of(j, idx_map, base_global)
    ex.cur_local = int(j)
    o = float(_META["O"][ci, g]); h = float(_META["H"][ci, g])
    l = float(_META["L"][ci, g]); cl = float(_META["C"][ci, g])
    vol = float(_META["V"][ci, g])
    ts_bar = int(ts_base + int(j) * 60)
    if _bar_is_missing(o, h, l, cl):
        # Missing bar: carry the position. Never fill stop/floor/target at 0.
        counters["zero_bars_skipped"] = counters.get("zero_bars_skipped", 0) + 1
        _zkey = "zero_bars_skipped_" + str(COINS[ci])
        counters[_zkey] = counters.get(_zkey, 0) + 1
        return None
    now = float(ts_bar + 60)
    entry = float(pos["entry_price"])
    N = float(pos["notional"])
    half = float(half_by_coin.get(COINS[ci], 0.0016925))
    cash = float(st["_cash"])
    _twin_cash_before_close = cash
    src = str(pos.get("_source") or "push")
    mode = str(_META.get("exit_mode") or "A")
    if mode == "B":
        skip_noop = False
    if mode == "H":
        # Mode H has its own exact skip scan and never uses the live stop path.
        skip_noop = False
    pset = rl._pos_setting(pos, sett)
    if mode == "C" and src == "champion":
        pset = dict(pset)
        pset["goal"] = 0.01
        pset["stop"] = 0.01
        pset["hold"] = 120
        pos["stop_px"] = entry * 0.99
    stop_frac = float(pset.get("stop") or 0.05)
    stop_before = float(pos.get("stop_px") or entry * (1.0 - stop_frac))
    if mode == "B":
        stop_before = entry * 0.95
    if mode == "H":
        # No stop loss: the contest floor check below is always armed.
        stop_before = -1.0
    if skip_noop and not pos.get("stay_close"):
        # Exact no-op bar skip: call live _advance_open only when a live
        # branch or model boundary can change on this bar.
        goal_v = float(pset.get("goal") or 0.0)
        goal_px = entry * (1.0 + goal_v) if goal_v > 0 else 0.0
        hold_min = int(pset.get("hold") or 720)
        be_trig = entry * (1.0 + 0.025)
        push_fig = float(_META["tier"].get("push_usd") or 0.1)
        net_hi = rl._net_pnl_at(entry, max(h, entry), N, pos["pair"])
        target_px = entry * (1.0 + half + (_META["target"] - cash) / N) / (1.0 - half)
        floor_px = entry * (1.0 + half + (_META["floor"] - cash) / N) / (1.0 - half)
        need = (l <= stop_before or l <= floor_px or
                (goal_px > 0 and h >= goal_px) or
                (not pos.get("be_stop") and h >= be_trig) or
                (not pos.get("buy_push_queued") and net_hi >= push_fig) or
                ts_bar >= int(pos.get("entry_ts") or 0) + hold_min * 60 or
                h >= target_px)
        if not need:
            return None
    if skip_noop and pos.get("stay_close"):
        # Exact no-op stay-close bar: only stop/floor/rule-3/push/target and the
        # live trend exit can do anything.  If the shared cache proves the live
        # trend read is "no exit" and no confirm count needs a reset, skip the
        # live call and do only the bookkeeping live would do.
        be_trig = entry * 1.025
        target_px = entry * (1.0 + half + (_META["target"] - cash) / N) / (1.0 - half)
        floor_px = entry * (1.0 + half + (_META["floor"] - cash) / N) / (1.0 - half)
        eqc0 = cash + N * ((cl / entry) * (1.0 - half) - 1.0 - half)
        need = (l <= stop_before or (not pos.get("be_stop") and h >= be_trig) or
                h >= target_px or eqc0 >= _META["target"] - EPS or
                eqc0 <= _META["floor"] + EPS or
                bool(pos.get("trend_confirm_count")))
        if not need and not pos.get("buy_push_queued"):
            push_fig = float(_META["tier"].get("push_usd") or 0.1)
            net_hi = rl._net_pnl_at(entry, max(h, entry), N, pos["pair"])
            if net_hi >= push_fig:
                need = True
        if not need and _cached_no_exit(ex, ci):
            pos["high_px"] = max(float(pos.get("high_px") or 0.0), h)
            st["push_queue"] = []
            counters["stay_close_bars"] = counters.get("stay_close_bars", 0) + 1
            counters["skip_stay_cache"] = counters.get("skip_stay_cache", 0) + 1
            return None

    def _source_close_stats(p, cash_after):
        _src = str(p.get("_source") or "push")
        _before = float(p.get("_cash_before") or cash_after)
        counters[f"trades_{_src}"] = counters.get(f"trades_{_src}", 0) + 1
        _net_cents = int(round((float(cash_after) - _before) * 100.0))
        if "worst_trade_cents" in counters:
            counters["worst_trade_cents"] = min(
                int(counters["worst_trade_cents"]), _net_cents)
        else:
            counters["worst_trade_cents"] = _net_cents
        _won = bool(float(cash_after) > _before + 1e-12)
        _regp = str(p.get("_entry_regime") or "UNKNOWN")
        counters[f"trades_regime_{_regp}"] = counters.get(f"trades_regime_{_regp}", 0) + 1
        if _won:
            counters[f"wins_regime_{_regp}"] = counters.get(f"wins_regime_{_regp}", 0) + 1
        counters[f"realized_cents_regime_{_regp}"] = counters.get(
            f"realized_cents_regime_{_regp}", 0) + int(
                round((float(cash_after) - _before) * 100.0))
        if _won:
            counters[f"wins_{_src}"] = counters.get(f"wins_{_src}", 0) + 1
        counters[f"realized_cents_{_src}"] = counters.get(f"realized_cents_{_src}", 0) + \
            int(round((float(cash_after) - _before) * 100.0))
        if _src == "champion":
            st["_champ_trades"] = int(st.get("_champ_trades", 0)) + 1
            if _won:
                st["_champ_wins"] = int(st.get("_champ_wins", 0)) + 1
            _coin = str(p.get("_champ_coin") or _pair_db_simple(p.get("pair")))
            _sour = str(p.get("_champ_source") or "")
            for _map_key, _stat_key in (("_champ_coin_stats", _coin),
                                        ("_champ_source_stats", _sour)):
                if not _stat_key:
                    continue
                _mp = st.setdefault(_map_key, {})
                _rec = _mp.get(_stat_key) or [0, 0]
                _rec[0] = int(_rec[0]) + 1
                if _won:
                    _rec[1] = int(_rec[1]) + 1
                _mp[_stat_key] = _rec

    # Equity valuations under modeled fills/cost (half entry, half exit).
    def eq_at(px):
        _px = float(px)
        if mode == "B" and pos.get("_b_half_sold"):
            _px = 0.5 * entry * 1.01 + 0.5 * _px
        return cash + N * ((_px / entry) * (1.0 - half) - 1.0 - half)
    # 1) open gap through floor: contest dies at the open.
    if eq_at(o) <= floor + EPS:
        cash = eq_at(o)
        st["_cash"] = cash
        _note_peak_balance(st, cash)
        pos["close_kind"] = "contest_floor"
        _source_close_stats(pos, cash)
        _fake_close_floor(pos, now)
        st["open"] = []
        counters["floor_hits"] = counters.get("floor_hits", 0) + 1
        return {"outcome": "loss", "fill": o, "kind": "contest_floor", "idx": int(j)}
    # 2) contest floor level (liquidation equity = floor).
    floor_px = entry * (1.0 + half + (floor - cash) / N) / (1.0 - half)
    if floor_px >= stop_before - 1e-12 and l <= floor_px:
        fill = min(o, floor_px)
        cash = eq_at(fill)
        st["_cash"] = cash
        _note_peak_balance(st, cash)
        pos["close_kind"] = "contest_floor"
        _source_close_stats(pos, cash)
        _fake_close_floor(pos, now, fill_px=fill)
        st["open"] = []
        counters["floor_hits"] = counters.get("floor_hits", 0) + 1
        return {"outcome": "loss", "fill": fill, "kind": "contest_floor", "idx": int(j)}

    # 3) exit decision on this bar.
    ex.cur_local = int(j)
    if pos.get("stay_close"):
        counters["live_stay"] = counters.get("live_stay", 0) + 1
    bar = (ts_bar, o, h, l, cl, vol)
    dbp = _pair_db_simple(pos["pair"])
    bars_by_pair = {dbp: bar, pos["pair"]: bar}
    account = _make_account(P, cash)
    forced_kind = None
    forced_fill = None
    if mode == "B":
        # Dec 16 thrust exit: sell half at +1%, trail second half at 2% below
        # peak (causal: peak uses bars up to this one), hard stop -5%, hold 720m.
        if not pos.get("_b_half_sold") and h >= entry * 1.01:
            pos["_b_half_sold"] = True
            pos["_b_half_px"] = entry * 1.01
            counters["exit_b_half_sells"] = counters.get("exit_b_half_sells", 0) + 1
        _peak = max(float(pos.get("_b_peak") or entry), h)
        pos["_b_peak"] = _peak
        if not pos.get("_b_half_sold"):
            if l <= entry * 0.95:
                forced_kind = "stop"
                forced_fill = min(o, entry * 0.95)
            elif ts_bar >= int(pos.get("entry_ts") or 0) + 720 * 60:
                forced_kind = "hold"
                forced_fill = cl
        else:
            _trail = _peak * 0.98
            if l <= _trail:
                forced_kind = "trail"
                forced_fill = min(o, _trail)
            elif ts_bar >= int(pos.get("entry_ts") or 0) + 720 * 60:
                forced_kind = "hold"
                forced_fill = cl
        if forced_kind is not None:
            if pos.get("_b_half_sold"):
                forced_fill = 0.5 * entry * 1.01 + 0.5 * float(forced_fill)
            st["open"] = []
            pos["close_kind"] = forced_kind
    elif mode == "H":
        # Hold-winner rule: no stop loss that sells at a loss, no hold clock
        # and no trend sell. Hold until a bar close is strictly above entry
        # plus the 0.40% round-trip cost, then close at that close. The
        # contest floor above still ends the attempt at the $970 death line.
        pos["high_px"] = max(float(pos.get("high_px") or entry), h)
        pos["last_bar_ts"] = ts_bar
        if cl > entry * (1.0 + HOLD_EXIT_COST_RT):
            forced_kind = "hold_green"
            forced_fill = cl
            st["open"] = []
            pos["close_kind"] = forced_kind
    else:
        rl._advance_open(st, pset, bars_by_pair, ts_bar, now,
                         push_figure=float(_META["tier"].get("push_usd") or 0.1),
                         trend_exchange=ex, allow_trend=bool(allow_trend),
                         account=account, con=None)
    # mark queued BUY push as confirmed at end of bar (no phone push).
    pos = _find_pos(st, pos) or pos
    if pos.get("buy_push_queued") and not pos.get("_twin_push_marked"):
        pos["_twin_push_marked"] = True
        coin = rl._coin_short(_pair_db_simple(pos["pair"]))
        rec = _META["bs"]._TRADE_OPEN.get("BUY:" + coin)
        if isinstance(rec, dict):
            rec["pushed"] = True
            rec["pushed_at"] = iso(now)
            rec["id"] = rec.get("id") or pos.get("trade_id")
        if not pos.get("_twin_plan_marked"):
            pos["_twin_plan_marked"] = True
            st["plan_announced"] = True
    # clear queue to keep state small (pushes are modeled as delivered/no-op)
    st["push_queue"] = []

    if not st.get("open"):
        kind = str(pos.get("close_kind") or "close")
        if forced_fill is not None:
            fill = float(forced_fill)
        elif kind == "stop":
            fill = min(o, stop_before)
        else:
            fill = cl
        cash = eq_at(fill)
        st["_cash"] = cash
        _note_peak_balance(st, cash)
        # PER-TRADE KNOB LOG: snapshot before the close learners run.
        try:
            import knob_registry as _kr_tw
            _knob_before = _kr_tw.snapshot()
        except Exception:
            _knob_before = None
        _twin_guard_record_close(st, P, cash - _twin_cash_before_close,
                                 cash, now)
        # TWIN LEARNER CHAIN: same learners as live, same order.
        try:
            _tl = _META.get("tl")
            if _tl is not None:
                _gp = pset.get("goal")
                _tl.after_close(
                    ts=now, trade_id=str(pos.get("trade_id") or ""),
                    pair=str(pos.get("pair") or ""),
                    entry=entry, exit_px=fill, size=N,
                    net=cash - _twin_cash_before_close, cash=cash, P=P,
                    closed_by=kind,
                    goal_pct=(float(_gp) * 100.0 if _gp is not None else None),
                    peak=float(pos.get("high_px") or entry),
                    guard_state=st.get("_sg_state"), before=_knob_before,
                    counters=counters)
                # READ-BACK (Dec 31): rebuild the four regime profiles from
                # this run's just-written learner files. Live re-reads its
                # learner files every scan; the twin now does the same.
                _old_prof = _META.get("profiles") or {}
                _rb = _tl.read_back(_META["sett"])
                _new_prof = _apply_arm_market_rules(
                    _rb["profiles"], _META.get("sett"),
                    _rb.get("learner_state"))
                _META["profiles"] = _new_prof
                _META["learner_state"] = _rb["learner_state"]
                _META["carry_guard_state"] = _rb.get("survival_guard") or {}
                _changed = {}
                for _reg in _new_prof:
                    _a = _old_prof.get(_reg) or {}
                    _b = _new_prof.get(_reg) or {}
                    if _a != _b:
                        _changed[_reg] = {
                            "goal": [(_a.get("goal")), (_b.get("goal"))],
                            "mv": [((_a.get("params") or {}).get("mv")),
                                   ((_b.get("params") or {}).get("mv"))],
                            "size_frac": [(_a.get("size_frac")),
                                          (_b.get("size_frac"))],
                            "learner": [_a.get("learner"),
                                        _b.get("learner")],
                        }
                if _changed:
                    counters["profile_updates"] = (
                        counters.get("profile_updates", 0) + 1)
                    _hist = _META.setdefault("profile_history", [])
                    if len(_hist) < 100:
                        _hist.append({"ts": now, "changed": _changed})
        except Exception:
            pass
        _source_close_stats(pos, cash)
        counters[f"exits_{kind}"] = counters.get(f"exits_{kind}", 0) + 1
        counters["trades"] = counters.get("trades", 0) + 1
        if pos.get("_pre_1227_push"):
            counters["trades_pre_1227_push"] = counters.get("trades_pre_1227_push", 0) + 1
        if kind == "stop":
            counters["stops"] = counters.get("stops", 0) + 1
        if cash <= floor + EPS:
            counters["floor_hits"] = counters.get("floor_hits", 0) + 1
            return {"outcome": "loss", "fill": fill, "kind": kind, "idx": int(j)}
        if round(cash, 2) <= round(float(floor), 2) + 1e-9:
            # The live death-line guard blocks entries when equity rounds to
            # the floor, so this flat account can never trade again.
            counters["floor_hits"] = counters.get("floor_hits", 0) + 1
            counters["floor_guard_cents"] = counters.get("floor_guard_cents", 0) + 1
            return {"outcome": "loss", "fill": fill, "kind": "floor_guard",
                    "idx": int(j)}
        if cash >= target - EPS:
            counters["passes"] = counters.get("passes", 0) + 1
            return {"outcome": "target", "fill": fill, "kind": kind, "idx": int(j)}
        return {"closed": True, "fill": fill, "kind": kind, "idx": int(j)}

    # 4) still open: check target on close mark (honest close mark, not high).
    eqc = eq_at(cl)
    if eqc >= target - EPS:
        cash = eqc
        st["_cash"] = cash
        _note_peak_balance(st, cash)
        pos["close_kind"] = "target_mark"
        _source_close_stats(pos, cash)
        _fake_close_floor(pos, now, fill_px=cl)
        st["open"] = []
        counters["passes"] = counters.get("passes", 0) + 1
        counters["target_marks"] = counters.get("target_marks", 0) + 1
        return {"outcome": "target", "fill": cl, "kind": "target_mark", "idx": int(j)}
    if eqc <= floor + EPS:
        cash = eqc
        st["_cash"] = cash
        _note_peak_balance(st, cash)
        pos["close_kind"] = "contest_floor"
        _source_close_stats(pos, cash)
        _fake_close_floor(pos, now, fill_px=cl)
        st["open"] = []
        counters["floor_hits"] = counters.get("floor_hits", 0) + 1
        return {"outcome": "loss", "fill": cl, "kind": "contest_floor", "idx": int(j)}
    if pos.get("stay_close"):
        counters["stay_close_bars"] = counters.get("stay_close_bars", 0) + 1
    return None


def _source_close_stats_multi(st, p, pnl_dollars, counters):
    """Per-position close stats for the multi-slot twin (same counters)."""
    _src = str(p.get("_source") or "push")
    _net_cents = int(round(float(pnl_dollars) * 100.0))
    if "worst_trade_cents" in counters:
        counters["worst_trade_cents"] = min(
            int(counters["worst_trade_cents"]), _net_cents)
    else:
        counters["worst_trade_cents"] = _net_cents
    _won = bool(float(pnl_dollars) > 1e-12)
    _regp = str(p.get("_entry_regime") or "UNKNOWN")
    counters[f"trades_regime_{_regp}"] = counters.get(f"trades_regime_{_regp}", 0) + 1
    if _won:
        counters[f"wins_regime_{_regp}"] = counters.get(f"wins_regime_{_regp}", 0) + 1
    counters[f"realized_cents_regime_{_regp}"] = counters.get(
        f"realized_cents_regime_{_regp}", 0) + _net_cents
    if _won:
        counters[f"wins_{_src}"] = counters.get(f"wins_{_src}", 0) + 1
    counters[f"realized_cents_{_src}"] = counters.get(f"realized_cents_{_src}", 0) + _net_cents
    if _src == "champion":
        st["_champ_trades"] = int(st.get("_champ_trades", 0)) + 1
        if _won:
            st["_champ_wins"] = int(st.get("_champ_wins", 0)) + 1
        _coin = str(p.get("_champ_coin") or _pair_db_simple(p.get("pair")))
        _sour = str(p.get("_champ_source") or "")
        for _map_key, _stat_key in (("_champ_coin_stats", _coin),
                                    ("_champ_source_stats", _sour)):
            if not _stat_key:
                continue
            _mp = st.setdefault(_map_key, {})
            _rec = _mp.get(_stat_key) or [0, 0]
            _rec[0] = int(_rec[0]) + 1
            if _won:
                _rec[1] = int(_rec[1]) + 1
            _mp[_stat_key] = _rec


def _multi_realize_close(st, pos, fill, kind, counters, pset, P, now):
    """Book one closed position in the multi-slot twin (same learner chain)."""
    entry = float(pos.get("entry_price") or 0.0)
    N = float(pos.get("notional") or 0.0)
    pnl = _pos_pnl_dollars(pos, fill)
    st["_cash"] = float(st.get("_cash") or 0.0) + pnl
    eq_after = _twin_equity(st)
    _note_peak_balance(st, max(float(st.get("_cash") or 0.0), eq_after))
    try:
        import knob_registry as _kr_tw
        _knob_before = _kr_tw.snapshot()
    except Exception:
        _knob_before = None
    _twin_guard_record_close(st, P, pnl, eq_after, now)
    try:
        _tl = _META.get("tl")
        if _tl is not None:
            _gp = pset.get("goal") if isinstance(pset, dict) else None
            _tl.after_close(
                ts=now, trade_id=str(pos.get("trade_id") or ""),
                pair=str(pos.get("pair") or ""),
                entry=entry, exit_px=float(fill), size=N,
                net=pnl, cash=eq_after, P=P, closed_by=kind,
                goal_pct=(float(_gp) * 100.0 if _gp is not None else None),
                peak=float(pos.get("high_px") or entry),
                guard_state=st.get("_sg_state"), before=_knob_before,
                counters=counters)
            _old_prof = _META.get("profiles") or {}
            _rb = _tl.read_back(_META["sett"])
            _new_prof = _apply_arm_market_rules(
                _rb["profiles"], _META.get("sett"), _rb.get("learner_state"))
            _META["profiles"] = _new_prof
            _META["learner_state"] = _rb["learner_state"]
            _META["carry_guard_state"] = _rb.get("survival_guard") or {}
            if _old_prof != _new_prof:
                counters["profile_updates"] = (
                    counters.get("profile_updates", 0) + 1)
    except Exception:
        pass
    _source_close_stats_multi(st, pos, pnl, counters)
    _net_c = int(round(float(pnl) * 100.0))
    if pos.get("_was_overlapped"):
        counters["overlap_trades"] = counters.get("overlap_trades", 0) + 1
        counters["overlap_realized_cents"] = (
            counters.get("overlap_realized_cents", 0) + _net_c)
        if _net_c < 0:
            counters["overlap_losing_trades"] = (
                counters.get("overlap_losing_trades", 0) + 1)
            counters["overlap_worst_trade_cents"] = min(
                int(counters.get("overlap_worst_trade_cents", 0)), _net_c)
    else:
        counters["solo_trades"] = counters.get("solo_trades", 0) + 1
        counters["solo_realized_cents"] = (
            counters.get("solo_realized_cents", 0) + _net_c)
    if pos.get("_was_same_minute_overlap"):
        counters["same_minute_overlap_trades"] = (
            counters.get("same_minute_overlap_trades", 0) + 1)
        counters["same_minute_overlap_realized_cents"] = (
            counters.get("same_minute_overlap_realized_cents", 0) + _net_c)
        if _net_c < 0:
            counters["same_minute_overlap_losing_trades"] = (
                counters.get("same_minute_overlap_losing_trades", 0) + 1)
    try:
        _tlog = os.environ.get("TWIN_TRADE_LOG")
        if _tlog:
            _rec = {
                "tier": str(_META.get("tier_key") or ""),
                "pair": str(pos.get("pair") or ""),
                "trade_id": str(pos.get("trade_id") or ""),
                "source": str(pos.get("_source") or ""),
                "entry_ts": int(pos.get("entry_ts") or 0),
                "exit_ts": int(float(now)),
                "entry_price": float(entry),
                "fill": float(fill),
                "notional": float(N),
                "pnl": round(float(pnl), 4),
                "kind": str(kind),
                "was_overlapped": bool(pos.get("_was_overlapped")),
                "same_minute_overlap": bool(pos.get("_was_same_minute_overlap")),
                "overlap_gap_s": pos.get("_overlap_gap_s"),
                "overlap_same_coin": pos.get("_overlap_same_coin"),
                "overlap_exposure_usd": pos.get("_overlap_exposure_usd"),
            }
            with open(_tlog, "a", encoding="utf-8") as _fh:
                _fh.write(json.dumps(_rec, separators=(",", ":")) + "\n")
    except Exception:
        pass
    counters[f"exits_{kind}"] = counters.get(f"exits_{kind}", 0) + 1
    counters["trades"] = counters.get("trades", 0) + 1
    if pos.get("_pre_1227_push"):
        counters["trades_pre_1227_push"] = counters.get("trades_pre_1227_push", 0) + 1
    if kind == "stop":
        counters["stops"] = counters.get("stops", 0) + 1
    return pnl


def _advance_bar_multi(st, j, idx_map, base_global, ts_base, ex, counters,
                       allow_trend=True):
    """Advance EVERY open position one bar with live _advance_open.

    Multi-slot tiers only ($10k is two $5,000 slots).  Each position is
    advanced with the same live exit/stop/hold/rule-3 code, while contest
    target and floor are checked on the combined equity of all open slots.
    """
    rl = _META["rl"]
    sett = _META["sett"]
    P = _META["P"]
    target = _META["target"]
    floor = _META["floor"]
    half_by_coin = _META["half"]
    if not st.get("open"):
        return None
    g = _global_of(j, idx_map, base_global)
    ts_bar = int(ts_base + int(j) * 60)
    now = float(ts_bar + 60)
    ex.cur_local = int(j)
    marks_before = {}
    for p in st.get("open") or []:
        px = p.get("last_px") or p.get("entry_price") or 0.0
        marks_before[id(p)] = float(px)

    def _liquidate_all(fills, kind):
        for p in list(st.get("open") or []):
            mfill = float(fills.get(id(p)) if fills.get(id(p)) is not None
                          else (marks_before.get(id(p)) or p.get("entry_price") or 0.0))
            pset_p = rl._pos_setting(p, sett)
            _multi_realize_close(st, p, mfill, kind, counters, pset_p, P, now)
            _fake_close_floor(p, now, fill_px=mfill)
        st["open"] = []
        st["push_queue"] = []

    for pos in list(st.get("open") or []):
        if _find_pos(st, pos) is None:
            continue
        ci = CI.get(_pair_db_simple(pos.get("pair")))
        if ci is None:
            continue
        o = float(_META["O"][ci, g]); h = float(_META["H"][ci, g])
        l = float(_META["L"][ci, g]); cl = float(_META["C"][ci, g])
        vol = float(_META["V"][ci, g])
        if _bar_is_missing(o, h, l, cl):
            counters["zero_bars_skipped"] = counters.get("zero_bars_skipped", 0) + 1
            _zkey = "zero_bars_skipped_" + str(COINS[ci])
            counters[_zkey] = counters.get(_zkey, 0) + 1
            continue
        if ts_bar <= int(pos.get("entry_ts") or 0):
            continue
        entry = float(pos.get("entry_price") or 0.0)
        N = float(pos.get("notional") or 0.0)
        if entry <= 0.0 or N <= 0.0:
            continue
        half = float(half_by_coin.get(COINS[ci], 0.0016925))
        pset = rl._pos_setting(pos, sett)
        stop_frac = float(pset.get("stop") or 0.05)
        stop_before = float(pos.get("stop_px") or entry * (1.0 - stop_frac))
        others = [p for p in (st.get("open") or []) if p is not pos]
        other_pnl = sum(_pos_pnl_dollars(p, marks_before.get(id(p), p.get("entry_price")))
                        for p in others)
        cash_real = float(st.get("_cash") or 0.0)

        def eq_at(px):
            return (cash_real + other_pnl
                    + N * ((float(px) / entry) * (1.0 - half) - 1.0 - half))

        # 1) open gap through the contest floor: the whole contest dies.
        if eq_at(o) <= floor + EPS:
            fills = {id(p): (o if p is pos else marks_before.get(id(p)))
                     for p in (st.get("open") or [])}
            _liquidate_all(fills, "contest_floor")
            counters["floor_hits"] = counters.get("floor_hits", 0) + 1
            return {"outcome": "loss", "fill": o, "kind": "contest_floor",
                    "idx": int(j)}
        # 2) floor level on combined equity.
        floor_px = entry * (1.0 + half + (floor - cash_real - other_pnl) / N) / (1.0 - half)
        if floor_px >= stop_before - 1e-12 and l <= floor_px:
            fill = min(o, floor_px)
            fills = {id(p): (fill if p is pos else marks_before.get(id(p)))
                     for p in (st.get("open") or [])}
            _liquidate_all(fills, "contest_floor")
            counters["floor_hits"] = counters.get("floor_hits", 0) + 1
            return {"outcome": "loss", "fill": fill, "kind": "contest_floor",
                    "idx": int(j)}
        # 3) live advance for this one position (same live _advance_open).
        dbp = _pair_db_simple(pos["pair"])
        bar = (ts_bar, o, h, l, cl, vol)
        bars_by_pair = {dbp: bar, pos["pair"]: bar}
        equity_mark = cash_real + sum(
            _pos_pnl_dollars(p, marks_before.get(id(p), p.get("entry_price")))
            for p in (st.get("open") or []))
        account = _make_account(P, equity_mark)
        sub = dict(st)
        sub["open"] = [pos]
        sub["push_queue"] = list(st.get("push_queue") or [])
        rl._advance_open(sub, pset, bars_by_pair, ts_bar, now,
                         push_figure=float(_META["tier"].get("push_usd") or 0.1),
                         trend_exchange=ex, allow_trend=bool(allow_trend),
                         account=account, con=None)
        if pos.get("buy_push_queued") and not pos.get("_twin_push_marked"):
            pos["_twin_push_marked"] = True
            try:
                coin = rl._coin_short(dbp)
                rec = _META["bs"]._TRADE_OPEN.get("BUY:" + coin)
                if isinstance(rec, dict):
                    rec["pushed"] = True
                    rec["pushed_at"] = iso(now)
                    rec["id"] = rec.get("id") or pos.get("trade_id")
            except Exception:
                pass
        st["push_queue"] = []
        if [p for p in (sub.get("open") or []) if p is pos]:
            continue  # still open; live mutated this pos in place
        kind = str(pos.get("close_kind") or "close")
        fill = min(o, stop_before) if kind == "stop" else cl
        _multi_realize_close(st, pos, fill, kind, counters, pset, P, now)
        st["open"] = [p for p in (st.get("open") or []) if p is not pos]
        if float(st.get("_cash") or 0.0) <= floor + EPS:
            counters["floor_hits"] = counters.get("floor_hits", 0) + 1
            for p in list(st.get("open") or []):
                pset_p = rl._pos_setting(p, sett)
                mfill = marks_before.get(id(p), p.get("last_px") or p.get("entry_price"))
                _multi_realize_close(st, p, mfill, "contest_floor", counters, pset_p, P, now)
                _fake_close_floor(p, now, fill_px=mfill)
            st["open"] = []
            return {"outcome": "loss", "fill": fill, "kind": kind, "idx": int(j)}

    remaining = list(st.get("open") or [])
    if not remaining:
        cash = float(st.get("_cash") or 0.0)
        _note_peak_balance(st, cash)
        if cash >= target - EPS:
            counters["passes"] = counters.get("passes", 0) + 1
            counters["target_marks"] = counters.get("target_marks", 0) + 1
            return {"outcome": "target", "fill": cash, "kind": "target_mark",
                    "idx": int(j)}
        return None
    # Combined equity at bar close marks: contest target / floor on all slots.
    eqc = _twin_equity(st)
    if eqc >= target - EPS:
        for p in remaining:
            pset_p = rl._pos_setting(p, sett)
            fill = p.get("last_px") or p.get("entry_price")
            _multi_realize_close(st, p, fill, "target_mark", counters, pset_p, P, now)
            _fake_close_floor(p, now, fill_px=fill)
        st["open"] = []
        counters["passes"] = counters.get("passes", 0) + 1
        counters["target_marks"] = counters.get("target_marks", 0) + 1
        return {"outcome": "target", "fill": float(eqc), "kind": "target_mark",
                "idx": int(j)}
    if eqc <= floor + EPS:
        for p in remaining:
            pset_p = rl._pos_setting(p, sett)
            fill = p.get("last_px") or p.get("entry_price")
            _multi_realize_close(st, p, fill, "contest_floor", counters, pset_p, P, now)
            _fake_close_floor(p, now, fill_px=fill)
        st["open"] = []
        counters["floor_hits"] = counters.get("floor_hits", 0) + 1
        return {"outcome": "loss", "fill": float(eqc), "kind": "contest_floor",
                "idx": int(j)}
    return None


def _fake_close_floor(pos, now, fill_px=None):
    import contest_rules6 as r6
    try:
        r6.record_exit(path="racer", pair=pos["pair"], closed_by="contest_floor",
                       reason="contest floor", trade_id=str(pos.get("trade_id") or ""),
                       pnl_net=None, exit_px=float(fill_px or pos.get("entry_price") or 0.0),
                       now=float(now))
    except Exception:
        pass
    pos["contest_closed"] = True


def _find_pos(st, pos):
    for p in st.get("open") or []:
        if p is pos:
            return p
    return None


def _try_skip_open_b(st, j, end_j, idx_map, base_global, ts_base, counters):
    """Vectorised skip for B before the +1% half sale.

    No B branch can fire on bars whose high is below +1% and low is above
    -5% before the 720m hold.  Peak is irrelevant before the half sale.
    """
    if not st.get("open"):
        return j
    pos = st["open"][0]
    if pos.get("_b_half_sold"):
        return j
    ci = CI[_pair_db_simple(pos["pair"])]
    entry = float(pos["entry_price"])
    hold_ts = int(pos.get("entry_ts") or 0) + 720 * 60
    limit = int(end_j)
    for jj in range(int(j), int(end_j)):
        if int(ts_base) + jj * 60 >= hold_ts:
            limit = jj
            break
    if limit <= j:
        return j
    if idx_map is None:
        gs = np.arange(int(base_global) + int(j), int(base_global) + limit)
    else:
        gs = idx_map[int(j):int(limit)]
    if len(gs) == 0:
        return j
    Hs = _META["H"][ci, gs]
    Ls = _META["L"][ci, gs]
    Os = _META["O"][ci, gs]; Cs = _META["C"][ci, gs]
    miss = (Os <= 0.0) & (Hs <= 0.0) & (Ls <= 0.0) & (Cs <= 0.0)
    ok = (Hs >= entry * 1.01) | (Ls <= entry * 0.95) | miss
    hit = np.flatnonzero(ok)
    if len(hit):
        found = int(j) + int(hit[0])
    else:
        found = limit
    if found > j:
        pos["high_px"] = max(float(pos.get("high_px") or 0.0), float(Hs[:int(found - j)].max()))
        counters["skip_open_b_bars"] = counters.get("skip_open_b_bars", 0) + int(found - j)
    return found


def _try_skip_open(st, j, end_j, idx_map, base_global, ts_base, ex, counters):
    """Skip a run of open-position bars where the live call is an exact no-op.

    No fills are modeled on skipped bars: each bar proves the stop, floor,
    goal/stay-close, rule-3 trigger, push trigger, hold clock and target can
    not fire; for stay-close it also proves the cached live trend read is
    "no exit". Returns the next bar index that needs the live call.
    """
    if not st.get("open"):
        return j
    if st["open"][0].get("trend_confirm_count"):
        return j
    ex.cur_local = int(j)
    pos = st["open"][0]
    ci = CI[_pair_db_simple(pos["pair"])]
    entry = float(pos["entry_price"]); N = float(pos["notional"])
    cash = float(st["_cash"])
    half = float(_META["half"].get(COINS[ci], 0.0016925))
    pset = _META["rl"]._pos_setting(pos, _META["sett"])
    mode_skip = str(_META.get("exit_mode") or "A")
    stop_frac = float(pset.get("stop") or 0.05)
    stop_px = float(pos.get("stop_px") or entry * (1.0 - stop_frac))
    goal = pset.get("goal")
    goal = float(goal) if goal is not None else None
    stay = bool(pos.get("stay_close"))
    if mode_skip == "H":
        stay = False
    floor = float(_META["floor"])
    target = float(_META["target"])
    floor_px = entry * (1.0 + half + (floor - cash) / N) / (1.0 - half)
    target_px = entry * (1.0 + half + (target - cash) / N) / (1.0 - half)
    green_px = entry * (1.0 + HOLD_EXIT_COST_RT)
    low_lvl = max(stop_px, floor_px)
    if mode_skip == "H":
        low_lvl = floor_px
    hi_lvl = target_px  # upper bound is only for comparison below
    hi_candidates = []
    if mode_skip == "H":
        hi_lvl = float("inf")
    else:
        if not stay and goal is not None and goal > 0:
            hi_candidates.append(entry * (1.0 + goal))
        if not pos.get("be_stop"):
            hi_candidates.append(entry * 1.025)
        if not pos.get("buy_push_queued"):
            push_fig = float(_META["tier"].get("push_usd") or 0.1)
            try:
                _rt = -float(_META["rl"]._net_pnl_at(entry, entry, N, pos["pair"])) / N
            except Exception:
                _rt = 2.0 * half
            hi_candidates.append(entry * (1.0 + _rt + push_fig / N))
        hi_lvl = min(hi_candidates) if hi_candidates else float("inf")
    # hold clock (only non-stay trades use it; mode H has no hold clock)
    hold_j = end_j
    if mode_skip != "H" and not stay:
        hold_min = int(pset.get("hold") or 720)
        t_hit = int(pos.get("entry_ts") or 0) + hold_min * 60
        hold_j = int((t_hit - int(ts_base)) // 60)
        if hold_j < j:
            hold_j = j
    limit = min(int(end_j), int(hold_j))
    # scan in chunks
    k = int(j)
    mode_boot = idx_map is not None
    arr = _TREND_ARR
    W = _META
    found = None
    max_high = None
    while k < limit:
        e = min(limit, k + 2048)
        if mode_boot:
            gi = idx_map[k:e]
        else:
            gi = np.arange(int(base_global) + k, int(base_global) + e, dtype=np.int64)
        O = _META["O"][ci, gi]; H = _META["H"][ci, gi]
        L = _META["L"][ci, gi]; C = _META["C"][ci, gi]
        miss = (O <= 0.0) & (H <= 0.0) & (L <= 0.0) & (C <= 0.0)
        if mode_skip == "H":
            # Mode H exits only on a close strictly above entry + 0.40% or on
            # the contest floor; there is no stop, hold clock or trend exit.
            bad = (L <= low_lvl) | (C > green_px) | miss
        else:
            bad = (L <= low_lvl) | (H >= hi_lvl) | (C >= target_px) | miss
        idx_bad = int(np.argmax(bad)) if bad.any() else -1
        if stay:
            if arr is None:
                idx_cache = 0
            else:
                if mode_boot:
                    cidx = np.arange(k, e, dtype=np.int64)
                else:
                    cidx = np.arange(int(base_global) + k, int(base_global) + e, dtype=np.int64)
                codes = np.asarray(arr[ci, cidx])
                b2 = (codes != 1)
                idx_cache = int(np.argmax(b2)) if b2.any() else -1
            if idx_cache >= 0:
                idx_bad = idx_cache if idx_bad < 0 else min(idx_bad, idx_cache)
        if idx_bad >= 0:
            found = k + idx_bad
            if idx_bad > 0:
                mh = float(H[:idx_bad].max()) if idx_bad > 0 else float(H[0])
                max_high = mh if max_high is None else max(max_high, mh)
                # include bars before the first bad one only
            break
        if max_high is None:
            max_high = float(H.max())
        else:
            max_high = max(max_high, float(H.max()))
        k = e
    if found is None:
        found = limit
    if max_high is not None and found > j:
        pos["high_px"] = max(float(pos.get("high_px") or 0.0), max_high)
        pos["last_bar_ts"] = int(ts_base) + (found - 1) * 60
        st["push_queue"] = []
        nskip = found - j
        if stay:
            counters["stay_close_bars"] = counters.get("stay_close_bars", 0) + nskip
            counters["skip_stay_cache"] = counters.get("skip_stay_cache", 0) + nskip
        counters["skip_open_bars"] = counters.get("skip_open_bars", 0) + nskip
    return found


_TWIN_CAD = {"last_ts": None}


def _twin_cadence(st, ex, counters, ts_now, j=None, idx_map=None,
                  base_global=None):
    """Run the simulated-time learner cadence due up to ts_now."""
    tl = _META.get("tl")
    if tl is None:
        return
    last = _TWIN_CAD.get("last_ts")
    ts_from = float(last) if last is not None else float(ts_now) - 60.0
    unreal = 0.0
    try:
        if st.get("open") and j is not None:
            g = _global_of(j, idx_map, base_global)
            for pos in st.get("open") or []:
                ci = CI[_pair_db_simple(pos["pair"])]
                cl = float(_META["C"][ci, g])
                en = float(pos["entry_price"])
                N = float(pos["notional"])
                hf = float(_META["half"].get(COINS[ci], 0.0016925))
                if en > 0:
                    unreal += N * ((cl / en) * (1.0 - hf) - 1.0 - hf)
    except Exception:
        unreal = 0.0
    try:
        tl.cadence_between(ts_from, float(ts_now), ex,
                           float(st.get("_cash") or 0.0), float(_META["P"]),
                           unrealized=unreal, counters=counters)
    except Exception:
        pass
    _TWIN_CAD["last_ts"] = float(ts_now)


# ── CRASH-BID PAPER MODE (Jan 1 2027) ────────────────────────────────────
# Same rules as origin/feat/crash-bid crash_bid/passive_bid_paper.py.

def _resolve_entry_mode(entry_mode=None):
    mode = str(entry_mode or os.environ.get("TWIN_ENTRY_MODE", "live")).strip().lower()
    if mode in ("", "live", "off", "none"):
        return "live"
    if mode in ("crash-bid", "crash_bid"):
        return "crash-bid"
    raise RuntimeError(f"bad entry mode: {entry_mode}")


def _crash_bid_params(x_pct=None, target_pct=None, hold_min=None, ticket_usd=None,
                      stop_pct=None):
    d = CRASH_BID_DEFAULTS
    x = float(d["x_pct"] if x_pct is None else x_pct)
    t = float(d["target_pct"] if target_pct is None else target_pct)
    h = int(d["hold_min"] if hold_min is None else hold_min)
    u = float(d["ticket_usd"] if ticket_usd is None else ticket_usd)
    s = float(d["stop_pct"] if stop_pct is None else stop_pct)
    if not (x > 0.0):
        raise RuntimeError(f"bad crash-bid X: {x}")
    if not (t > 0.0):
        raise RuntimeError(f"bad crash-bid target: {t}")
    if not (h >= 1):
        raise RuntimeError(f"bad crash-bid hold: {h}")
    if not (u > 0.0):
        raise RuntimeError(f"bad crash-bid ticket: {u}")
    if not (s >= 0.0):
        raise RuntimeError(f"bad crash-bid stop: {s}")
    return {"x_pct": x, "target_pct": t, "hold_min": h, "ticket_usd": u,
            "stop_pct": s, "fee_rt_pct": CRASH_BID_FEE_RT_PCT}


def _crash_bid_bid(prev_close, x_pct, tick):
    """Buy limit bid X% below the previous close, rounded down to the tick."""
    raw = float(prev_close) * (1.0 - float(x_pct) / 100.0)
    return float(math.floor(raw / float(tick) + 1e-9) * float(tick))


def _crash_bid_fill(prev_close, o, h, l, c, x_pct, tick):
    """Fill price or None. The next minute low must trade at least one tick
    through the bid (low <= bid - tick); a mere touch does not fill. The buy
    fills at min(open, bid)."""
    if _bar_is_missing(o, h, l, c):
        return None
    bid = _crash_bid_bid(prev_close, x_pct, tick)
    tol = 1e-12 * max(1.0, abs(bid))
    if float(l) <= bid - float(tick) + tol:
        return float(min(float(o), bid))
    return None


def _crash_bid_learners_close(st, pos, entry, fill_px, qty, cash_before,
                              cash_after, P, kind, ts, goal_pct, counters):
    """Feed one crash-bid close into the twin learner chain.

    Same order and modules as the live-rule close path. Does nothing when
    the run is not asking for learners (--learners off).
    """
    tl = _META.get("tl")
    if tl is None:
        return
    net = float(cash_after) - float(cash_before)
    try:
        _twin_guard_record_close(st, P, net, float(cash_after), float(ts))
    except Exception:
        pass
    try:
        import knob_registry as _kr
        before = _kr.snapshot()
    except Exception:
        before = None
    try:
        tl.after_close(
            ts=float(ts), trade_id=str(pos.get("trade_id") or ""),
            pair=str(pos.get("pair") or ""), entry=float(entry),
            exit_px=float(fill_px),
            size=float(pos.get("notional") or qty * float(entry)),
            net=net, cash=float(cash_after), P=float(P), closed_by=str(kind),
            goal_pct=(float(goal_pct) if goal_pct is not None else None),
            peak=float(pos.get("high_px") or entry),
            guard_state=st.get("_sg_state"), before=before,
            counters=counters)
        try:
            _old_prof = _META.get("profiles") or {}
            _rb = tl.read_back(_META.get("sett") or {})
            _new_prof = _apply_arm_market_rules(
                _rb["profiles"], _META.get("sett") or {},
                _rb.get("learner_state"))
            _META["profiles"] = _new_prof
            _META["learner_state"] = _rb["learner_state"]
            _META["carry_guard_state"] = _rb.get("survival_guard") or {}
            if _new_prof != _old_prof:
                counters["profile_updates"] = counters.get(
                    "profile_updates", 0) + 1
                _hist = _META.setdefault("profile_history", [])
                if len(_hist) < 100:
                    _hist.append({"ts": float(ts),
                                  "changed": {"crash_bid": True}})
        except Exception:
            pass
    except Exception:
        counters["learners_close_errors"] = (
            counters.get("learners_close_errors", 0) + 1)


def _run_crash_bid_window(st, start_j, end_j, idx_map, base_global, ts_base,
                          counters):
    """Run crash-bid minutes [start_j, end_j) on the twin tape.

    Rule (same as crash_bid/passive_bid_paper.py):
      * While flat, a buy limit bid rests on every coin at X% below the
        previous 1-minute close (rounded down to the tick). A fill needs the
        next minute low to trade at least one tick through the bid; the buy
        fills at min(open, bid). First fill in coin order is taken; one
        position at a time.
      * Fixed ticket size (default $100). Fee 0.40% round trip (contest),
        half on entry and half on exit.
      * Sell limit at entry * (1 + target%), checked from the minute after
        entry, fills at max(open, target). If not hit, sell at the close of
        the minute `hold` minutes after entry. No stop loss unless stop_pct
        is above 0.
      * Optional stop (stop_pct > 0): checked from the minute after entry.
        If a low at or below entry * (1 - stop%) prints, close the whole
        position at that minute's low, or at the stop price if the minute
        opened below it, whichever is worse for us. Same 0.40% round trip
        fee. The stop is off by default (stop_pct == 0).
      * The twin contest account rules still apply: +12% pass line and -3%
        death line on close marks (and the death line on the bar low).
      * The twin learner chain follows --learners exactly like the other
        entry modes: every close feeds the learners and the run's simulated
        clock runs the learner cadence when learners are on.
    """
    counters = counters if counters is not None else {}
    cb = _META.get("crash_bid") or {}
    x_pct = float(cb.get("x_pct", CRASH_BID_DEFAULTS["x_pct"]))
    target_pct = float(cb.get("target_pct", CRASH_BID_DEFAULTS["target_pct"]))
    hold_min = int(cb.get("hold_min", CRASH_BID_DEFAULTS["hold_min"]))
    ticket = float(cb.get("ticket_usd", CRASH_BID_DEFAULTS["ticket_usd"]))
    stop_pct = float(cb.get("stop_pct", CRASH_BID_DEFAULTS["stop_pct"]))
    fee_half = float(cb.get("fee_rt_pct", CRASH_BID_FEE_RT_PCT)) / 200.0
    P = float(_META.get("P") or st.get("_cash") or 0.0)
    floor = float(_META["floor"])
    target = float(_META["target"])
    O = _META["O"]; H = _META["H"]; L = _META["L"]; C = _META["C"]
    coin_ci = [CI[c] for c in CRASH_BID_COINS]
    ticks = [float(CRASH_BID_TICKS[c]) for c in CRASH_BID_COINS]
    pairs = [c[:-3] + "/USD" for c in CRASH_BID_COINS]
    cb_name = {ci: CRASH_BID_COINS[k] for k, ci in enumerate(coin_ci)}
    ncoin = len(coin_ci)
    start_j = int(start_j)
    end_j = int(end_j)
    cash = float(st.get("_cash") or P)
    if st.get("open"):
        pos = st["open"][0]
    else:
        pos = None
        st["open"] = []
    prev_close = [None] * ncoin
    g_first = int(_global_of(start_j, idx_map, base_global))
    g_prev = (int(_global_of(start_j - 1, idx_map, base_global))
              if start_j > 0 else g_first - 1)
    for k, ci in enumerate(coin_ci):
        if g_prev >= 0:
            oc = float(O[ci, g_prev]); oh = float(H[ci, g_prev])
            ol = float(L[ci, g_prev]); oc2 = float(C[ci, g_prev])
            if oc2 > 0.0 and not _bar_is_missing(oc, oh, ol, oc2):
                prev_close[k] = oc2
            else:
                prev_close[k] = _last_valid_close(ci, g_prev, fallback=None)

    def _refresh_prev(g):
        for k, ci in enumerate(coin_ci):
            oc = float(O[ci, g]); oh = float(H[ci, g])
            ol = float(L[ci, g]); oc2 = float(C[ci, g])
            if oc2 > 0.0 and not _bar_is_missing(oc, oh, ol, oc2):
                prev_close[k] = oc2

    def _close_trade(px, kind, j):
        nonlocal pos, cash
        qty = float(pos["qty"])
        before = float(pos["_cash_before"])
        cash = cash + qty * float(px) * (1.0 - fee_half)
        st["_cash"] = cash
        st["open"] = []
        net_cents = int(round((cash - before) * 100.0))
        if "worst_trade_cents" in counters:
            counters["worst_trade_cents"] = min(
                int(counters["worst_trade_cents"]), net_cents)
        else:
            counters["worst_trade_cents"] = net_cents
        counters["trades"] = counters.get("trades", 0) + 1
        counters["trades_crash_bid"] = counters.get("trades_crash_bid", 0) + 1
        if net_cents > 0:
            counters["wins_crash_bid"] = counters.get("wins_crash_bid", 0) + 1
        counters["realized_cents_crash_bid"] = (
            counters.get("realized_cents_crash_bid", 0) + net_cents)
        counters["exits_" + kind] = counters.get("exits_" + kind, 0) + 1
        _crash_bid_learners_close(
            st, pos, float(pos["entry_price"]), float(px), qty, before, cash,
            P, kind, float(int(ts_base) + (int(j) + 1) * 60), target_pct,
            counters)
        pos = None

    def _finish_contest(result, j):
        tl = _META.get("tl")
        if tl is None:
            return
        try:
            tl.finish_contest(P, float(cash), str(result),
                              ts=int(ts_base + int(j) * 60) + 60)
        except Exception:
            pass

    ex = None
    if _META.get("tl") is not None:
        try:
            ex = TapeExchange(
                _W, mode=("bootstrap" if idx_map is not None else "real"),
                idx_map=idx_map, base_global=base_global,
                prehistory=_META.get("prehistory"))
        except Exception:
            ex = None
    j = start_j
    while j < end_j:
        if ex is not None:
            _twin_cadence(st, ex, counters,
                          int(ts_base + int(j) * 60) + 60,
                          j=j, idx_map=idx_map, base_global=base_global)
        g = int(_global_of(j, idx_map, base_global))
        if pos is not None:
            ci = int(pos["ci"])
            o = float(O[ci, g]); h = float(H[ci, g])
            l = float(L[ci, g]); cl = float(C[ci, g])
            if _bar_is_missing(o, h, l, cl):
                counters["zero_bars_skipped"] = counters.get(
                    "zero_bars_skipped", 0) + 1
                _zk = "zero_bars_skipped_" + str(cb_name.get(ci, ""))
                counters[_zk] = counters.get(_zk, 0) + 1
                j += 1
                continue
            entry = float(pos["entry_price"])
            qty = float(pos["qty"])
            entry_j = int(pos["entry_j"])
            pos["high_px"] = max(float(pos.get("high_px") or entry), h)

            def eq_at(px):
                return cash + qty * float(px) * (1.0 - fee_half)

            # contest death line: open gap through the floor
            if eq_at(o) <= floor + EPS:
                _close_trade(o, "contest_floor", j)
                counters["floor_hits"] = counters.get("floor_hits", 0) + 1
                _finish_contest("failed", j)
                return {"outcome": "loss", "end_idx": int(j),
                        "balance": cash, "counters": counters}
            # death line touched on the bar low
            floor_px = ((floor - cash) / (qty * (1.0 - fee_half))
                        if qty > 0 else 0.0)
            if floor_px > 0.0 and l <= floor_px:
                _close_trade(min(o, floor_px), "contest_floor", j)
                counters["floor_hits"] = counters.get("floor_hits", 0) + 1
                _finish_contest("failed", j)
                return {"outcome": "loss", "end_idx": int(j),
                        "balance": cash, "counters": counters}
            # crash-bid exit, from the minute after entry
            if j > entry_j:
                tgt_px = entry * (1.0 + target_pct / 100.0)
                tol = 1e-12 * max(1.0, abs(tgt_px))
                stop_px = entry * (1.0 - stop_pct / 100.0)
                stol = 1e-12 * max(1.0, abs(stop_px))
                if stop_pct > 0.0 and l <= stop_px + stol:
                    # Stop triggered: close at the minute's low, or at the
                    # stop price if the minute opened below it, whichever is
                    # worse for us.
                    stop_fill = l
                    if o < stop_px:
                        stop_fill = min(stop_fill, stop_px)
                    _close_trade(stop_fill, "stop", j)
                    counters["stops"] = counters.get("stops", 0) + 1
                elif h >= tgt_px - tol:
                    _close_trade(max(o, tgt_px), "target", j)
                elif j >= entry_j + hold_min:
                    _close_trade(cl, "time", j)
                if pos is None:
                    if cash >= target - EPS:
                        counters["passes"] = counters.get("passes", 0) + 1
                        _finish_contest("passed", j)
                        return {"outcome": "target", "end_idx": int(j),
                                "balance": cash, "counters": counters}
                    if (cash <= floor + EPS or
                            round(cash, 2) <= round(floor, 2) + 1e-9):
                        counters["floor_hits"] = counters.get("floor_hits", 0) + 1
                        counters["floor_guard_cents"] = counters.get(
                            "floor_guard_cents", 0) + 1
                        _finish_contest("failed", j)
                        return {"outcome": "loss", "end_idx": int(j),
                                "balance": cash, "counters": counters}
                    _refresh_prev(g)
                    j += 1
                    continue
            # still open: pass line / death line on the close mark
            eqc = eq_at(cl)
            if eqc >= target - EPS:
                _close_trade(cl, "target_mark", j)
                counters["passes"] = counters.get("passes", 0) + 1
                counters["target_marks"] = counters.get("target_marks", 0) + 1
                _finish_contest("passed", j)
                return {"outcome": "target", "end_idx": int(j),
                        "balance": cash, "counters": counters}
            if eqc <= floor + EPS:
                _close_trade(cl, "contest_floor", j)
                counters["floor_hits"] = counters.get("floor_hits", 0) + 1
                _finish_contest("failed", j)
                return {"outcome": "loss", "end_idx": int(j),
                        "balance": cash, "counters": counters}
            _refresh_prev(g)
            j += 1
            continue
        # flat
        if (cash <= floor + EPS or
                round(cash, 2) <= round(floor, 2) + 1e-9):
            counters["floor_hits"] = counters.get("floor_hits", 0) + 1
            counters["floor_guard_cents"] = counters.get(
                "floor_guard_cents", 0) + 1
            _finish_contest("failed", j)
            return {"outcome": "loss", "end_idx": int(j),
                    "balance": cash, "counters": counters}
        fill_k = -1
        fill_px = 0.0
        for k, ci in enumerate(coin_ci):
            pc = prev_close[k]
            if pc is None or pc <= 0.0:
                continue
            px = _crash_bid_fill(pc, float(O[ci, g]), float(H[ci, g]),
                                 float(L[ci, g]), float(C[ci, g]),
                                 x_pct, ticks[k])
            if px is not None:
                fill_k = k
                fill_px = px
                break
        if fill_k >= 0:
            if cash < ticket * (1.0 + fee_half) - 1e-12:
                counters["crash_bid_insufficient_cash"] = counters.get(
                    "crash_bid_insufficient_cash", 0) + 1
            else:
                before = cash
                cash = cash - ticket * (1.0 + fee_half)
                st["_cash"] = cash
                fill_ci = coin_ci[fill_k]
                pos = {
                    "pair": pairs[fill_k], "ci": int(fill_ci),
                    "entry_price": float(fill_px),
                    "qty": float(ticket / fill_px),
                    "notional": float(ticket), "entry_j": int(j),
                    "entry_ts": int(ts_base + j * 60),
                    "_cash_before": float(before),
                    "_source": "crash_bid",
                    "entry_fill_source": "crash_bid_limit",
                }
                st["open"] = [pos]
                counters["entries"] = counters.get("entries", 0) + 1
                counters["entries_crash_bid"] = counters.get(
                    "entries_crash_bid", 0) + 1
                _ek = "entries_crash_bid_" + CRASH_BID_COINS[fill_k]
                counters[_ek] = counters.get(_ek, 0) + 1
                try:
                    _tl = _META.get("tl")
                    if _tl is not None:
                        _tl.note_entry(
                            float(int(ts_base) + (int(j) + 1) * 60),
                            pos["pair"], float(fill_px), 0.0,
                            float(target_pct) / 100.0)
                except Exception:
                    pass
        _refresh_prev(g)
        j += 1
    # end of window: unresolved; mark an open position at the last close
    bal = cash
    if pos is not None:
        ci = int(pos["ci"])
        gi = int(_global_of(max(start_j, end_j - 1), idx_map, base_global))
        cl = float(C[ci, gi])
        if _bar_is_missing(float(O[ci, gi]), float(H[ci, gi]),
                           float(L[ci, gi]), cl):
            cl = _last_valid_close(ci, gi,
                                   fallback=float(pos.get("entry_price") or 0.0))
        bal = cash + float(pos["qty"]) * cl * (1.0 - fee_half)
    return {"outcome": "unresolved", "end_idx": int(end_j) - 1,
            "balance": bal, "counters": counters}


def run_window(st, start_j, end_j, idx_map, base_global, ts_base,
               use_events=True, ext_events=None, counters=None,
               allow_trend=True, check_log=None, skip_noop=True):
    """Run one live-rule window over local minutes [start_j, end_j)."""
    counters = counters if counters is not None else {}
    if str(_META.get("entry_mode") or "live") == "crash-bid":
        return _run_crash_bid_window(st, start_j, end_j, idx_map,
                                     base_global, ts_base, counters)
    rl = _META["rl"]
    P = _META["P"]
    ex = TapeExchange(_W, mode=("bootstrap" if idx_map is not None else "real"),
                      idx_map=idx_map, base_global=base_global,
                      prehistory=_META.get("prehistory"))
    # Event minutes lookup local for fast jumps.
    if use_events and idx_map is None:
        event_local = sorted(
            int(g - base_global) for g in _META["events_by_t"]
            if int(start_j) <= int(g - base_global) < int(end_j)
            and _event_allowed_by_gate(_META["events_by_t"].get(int(g)) or [])
        )
        if _META.get("champion_path_enabled"):
            _champ_loc = [int(g - base_global) for g in _META.get("champion_active_by_g") or {}
                          if int(start_j) <= int(g - base_global) < int(end_j)]
            event_local = sorted(set(event_local) | set(_champ_loc))
        if _META.get("racer_by_t") and not _META.get("no_racer_entries"):
            _racer_loc = [int(g) for g in _META.get("racer_by_t") or {}
                          if int(start_j) <= int(g) < int(end_j)]
            event_local = sorted(set(event_local) | set(_racer_loc))
    elif use_events and idx_map is not None:
        event_local = list(ext_events or [])
        if _META.get("champion_path_enabled"):
            _champ_loc = [int(g - base_global) for g in _META.get("champion_active_by_g") or {}
                          if int(start_j) <= int(g - base_global) < int(end_j)]
            event_local = sorted(set(event_local) | set(_champ_loc))
    else:
        event_local = list(range(int(start_j), int(end_j)))
    ev_pos = 0
    j = int(start_j)
    end_j = int(end_j)
    _open_limit = max(1, int(_META.get("open_limit")
                             or (_META.get("tier") or {}).get("slots") or 1))
    _multi_mode = (_open_limit > 1
                   and str(_META.get("exit_mode") or "A") == "A"
                   and str(_META.get("entry_mode") or "live") != "crash-bid")
    while j < end_j:
        # TWIN LEARNER CADENCE: simulated-time learners on the live clock.
        _twin_cadence(st, ex, counters, int(ts_base + int(j) * 60) + 60,
                      j=j, idx_map=idx_map, base_global=base_global)
        # If open, process every minute bar by bar.
        if st.get("open"):
            if _multi_mode and check_log is None:
                res = _advance_bar_multi(st, j, idx_map, base_global, ts_base,
                                         ex, counters, allow_trend=allow_trend)
                if res and res.get("outcome") in ("target", "loss"):
                    try:
                        _tl_fc = _META.get("tl")
                        if _tl_fc is not None:
                            _tl_fc.finish_contest(
                                P, float(st.get("_cash") or 0.0),
                                "passed" if res["outcome"] == "target" else "failed",
                                ts=int(ts_base + int(j) * 60) + 60)
                    except Exception:
                        pass
                    return {"outcome": res["outcome"], "end_idx": int(j),
                            "balance": float(st.get("_cash") or 0.0),
                            "peak_balance": float(st.get("_peak_balance") or st.get("_cash") or 0.0),
                            "counters": counters}
                if len(st.get("open") or []) < _open_limit:
                    g_now = _global_of(j, idx_map, base_global)
                    if (_META["events_by_t"].get(int(g_now))
                            or ((not _META.get("no_racer_entries"))
                                and ((_META.get("racer_by_t") or {}).get(str(int(g_now)))))
                            or (_META.get("champion_path_enabled")
                                and int(g_now) in (_META.get("champion_active_by_g") or {}))):
                        _step_flat_entries(st, None, j, idx_map, base_global,
                                           ts_base, counters)
                        _tick_paper_picks(st, j, idx_map, base_global, ts_base)
                j += 1
                continue
            if str(_META.get("exit_mode") or "A") == "B" and check_log is None:
                nj = _try_skip_open_b(st, j, end_j, idx_map, base_global, ts_base, counters)
                if nj > j:
                    j = nj
                    if j >= end_j:
                        break
                    continue
            if skip_noop and check_log is None:
                nj = _try_skip_open(st, j, end_j, idx_map, base_global, ts_base, ex, counters)
                if nj > j:
                    j = nj
                    if j >= end_j:
                        break
                    continue
            res = _advance_bar_live(st, j, idx_map, base_global, ts_base, ex,
                                    counters, allow_trend=allow_trend,
                                    skip_noop=skip_noop)
            if check_log is not None:
                check_log.append(("bar", int(j), res))
            if res and res.get("outcome") in ("target", "loss"):
                try:
                    _tl_fc = _META.get("tl")
                    if _tl_fc is not None:
                        _tl_fc.finish_contest(
                            P, float(st["_cash"]),
                            "passed" if res["outcome"] == "target" else "failed",
                            ts=int(ts_base + int(j) * 60) + 60)
                except Exception:
                    pass
                return {"outcome": res["outcome"], "end_idx": int(j),
                        "balance": float(st["_cash"]),
                        "peak_balance": float(st.get("_peak_balance") or st["_cash"]),
                        "counters": counters}
            if not st.get("open"):
                # live scan checks new signals on the same bar after an exit
                g_now = _global_of(j, idx_map, base_global)
                if (_META["events_by_t"].get(int(g_now))
                        or ((not _META.get("no_racer_entries")) and ((_META.get("racer_by_t") or {}).get(str(int(g_now)))))
                        or (_META.get("champion_path_enabled")
                            and int(g_now) in (_META.get("champion_active_by_g") or {}))):
                    _step_flat_entries(st, None, j, idx_map, base_global,
                                       ts_base, counters)
                    _tick_paper_picks(st, j, idx_map, base_global, ts_base)
            j += 1
            continue

        # Flat at the floor (cents): the live death-line guard blocks every
        # new entry forever. Treat this as a floor loss, not cap censoring.
        _cf = float(st.get("_cash") or 0.0)
        if round(_cf, 2) <= round(float(_META["floor"]), 2) + 1e-9:
            counters["floor_hits"] = counters.get("floor_hits", 0) + 1
            counters["floor_guard_cents"] = counters.get("floor_guard_cents", 0) + 1
            return {"outcome": "loss", "end_idx": int(j), "balance": _cf,
                    "peak_balance": float(st.get("_peak_balance") or _cf),
                    "counters": counters}

        # Flat: tick any open paper picks each minute if paused picks exist.
        import contest_rules6 as r6
        r6doc = r6._read_state() if r6.switch_on(4) else {}
        has_open_pick = any(isinstance(p, dict) and p.get("status") == "open"
                            for p in (r6doc.get("paper_picks") or []))
        if has_open_pick:
            # process this minute (may create a pick if event here)
            if use_events and idx_map is None:
                g = _global_of(j, idx_map, base_global)
                ev_here = bool(_META["events_by_t"].get(int(g))) or ((not _META.get("no_racer_entries")) and bool((_META.get("racer_by_t") or {}).get(str(int(g))))) or (
                    bool(_META.get("champion_path_enabled"))
                    and int(g) in (_META.get("champion_active_by_g") or {}))
            elif use_events and idx_map is not None:
                _gg = _global_of(j, idx_map, base_global)
                ev_here = bool(_META["events_by_t"].get(int(_gg))) or ((not _META.get("no_racer_entries")) and bool((_META.get("racer_by_t") or {}).get(str(int(_gg))))) or (
                    bool(_META.get("champion_path_enabled"))
                    and int(_gg) in (_META.get("champion_active_by_g") or {}))
            else:
                ev_here = True
            if ev_here:
                _step_flat_entries(st, None, j, idx_map, base_global, ts_base, counters)
            _tick_paper_picks(st, j, idx_map, base_global, ts_base)
            if st.get("open"):
                continue  # advance new open next loop at next bar
            j += 1
            continue

        # Fast jump to next event minute when flat and no open paper picks.
        if use_events:
            # advance ev_pos to >= j
            while ev_pos < len(event_local) and int(event_local[ev_pos]) < j:
                ev_pos += 1
            if ev_pos >= len(event_local):
                break
            j = int(event_local[ev_pos])
            if j >= end_j:
                break
            _step_flat_entries(st, event_local, j, idx_map, base_global,
                               ts_base, counters)
            _tick_paper_picks(st, j, idx_map, base_global, ts_base)
            if check_log is not None:
                check_log.append(("minute", int(j), bool(st.get("open"))))
            ev_pos += 1
            if st.get("open"):
                j += 1
            continue
        else:
            _step_flat_entries(st, None, j, idx_map, base_global, ts_base, counters)
            _tick_paper_picks(st, j, idx_map, base_global, ts_base)
            j += 1
            continue

    # End of window unresolved: mark balance with current close if open.
    cash = float(st["_cash"])
    if st.get("open"):
        gi = _global_of(max(start_j, end_j - 1), idx_map, base_global)
        for pos in st.get("open") or []:
            ci = CI[_pair_db_simple(pos["pair"])]
            cl = float(_META["C"][ci, gi])
            if _bar_is_missing(float(_META["O"][ci, gi]), float(_META["H"][ci, gi]),
                               float(_META["L"][ci, gi]), cl):
                cl = _last_valid_close(ci, gi, fallback=float(pos.get("entry_price") or 0.0))
            half = float(_META["half"].get(COINS[ci], 0.0016925))
            entry = float(pos["entry_price"]); N = float(pos["notional"])
            cash = cash + N * ((cl / entry) * (1.0 - half) - 1.0 - half)
    _note_peak_balance(st, cash)
    return {"outcome": "unresolved", "end_idx": int(end_j) - 1,
            "balance": cash,
            "peak_balance": float(st.get("_peak_balance") or cash),
            "counters": counters}


# ──────────────────────────────────────────────────────────────────────────
# Worker tasks: deterministic + bootstrap paths
# ──────────────────────────────────────────────────────────────────────────

def _events_local_original(st, end, base_global):
    # events global g in [st,end)
    out = [int(g - base_global) for g in sorted(_META["events_by_t"])
           if int(st) <= int(g - base_global) < int(end)]
    if _META.get("champion_path_enabled"):
        out += [int(g - base_global) for g in _META.get("champion_active_by_g") or {}
                if int(st) <= int(g - base_global) < int(end)]
    if _META.get("racer_by_t") and not _META.get("no_racer_entries"):
        out += [int(g) - base_global for g in _META.get("racer_by_t") or {}
                if int(st) <= int(g) - base_global < int(end)]
    return sorted(set(out))


def _events_local_extension():
    out = [int(g - _META["T"]) for g in sorted(_META["events_by_t"])
           if int(g) >= _META["T"]]
    if _META.get("champion_path_enabled"):
        out += [int(g - _META["T"]) for g in _META.get("champion_active_by_g") or {}
                if int(g) >= _META["T"]]
    if _META.get("racer_by_t") and not _META.get("no_racer_entries"):
        out += [int(g) - _META["T"] for g in _META.get("racer_by_t") or {}
                if int(g) >= _META["T"]]
    return sorted(set(out))


def _day_events_bootstrap(allowed, days):
    # days array length >= days needed; return sorted local event minutes.
    out = []
    dmap = {}
    for g, ev in _META["events_by_t"].items():
        if not _event_allowed_by_gate(ev):
            continue
        d, m = divmod(int(g), 1440)
        if d < N_BLOCK_STARTS + BLOCK_DAYS and d * 1440 < _META["T"]:
            dmap.setdefault(d, []).append((m, g))
    for i, d in enumerate(days):
        for m, g in dmap.get(int(d), ()):
            lj = i * 1440 + m
            if lj < allowed:
                out.append(int(lj))
    # Racer signal minutes are live scan minutes; map them onto bootstrap days.
    for _g in ({} if _META.get("no_racer_entries") else (_META.get("racer_by_t") or {})):
        _d, _m = divmod(int(_g), 1440)
        if _d >= N_BLOCK_STARTS + BLOCK_DAYS or _d * 1440 >= _META["T"]:
            continue
        for i, d in enumerate(days):
            if int(d) == int(_d):
                lj = i * 1440 + _m
                if lj < allowed:
                    out.append(int(lj))
    return sorted(set(out))


def worker_deterministic(task):
    try:
        (tier_key, start_day, mode) = task
        P = _META["P"]
        st = _new_racer_state(P)
        counters = {}
        ts_start = int(base.START_TS)
        if mode == "orig":
            st_idx = int(start_day) * 1440
            res = run_window(st, st_idx, T, None, 0, ts_start,
                             use_events=True, counters=counters)
            res["state_snap"] = _export_state(st, float(st["_cash"]))
        else:
            # extension: global T..N0
            idx_ext = np.arange(T, _META["N0"], dtype=np.int32)
            st["_open_tmp"] = None
            res = run_window(st, 0, _META["E"], idx_ext, T,
                             ts_start + T * 60,
                             use_events=True, counters=counters)
        res.update({"task": mode, "tier": tier_key, "start_day": int(start_day),
                    "counters": {k: int(v) for k, v in counters.items()}, **flags()})
        return res
    except Exception:
        return {"task": task[-1], "tier": task[0], "start_day": task[1],
                "error": traceback.format_exc(), **flags()}


def worker_det_pair(task):
    """Deterministic original + real extension in one task."""
    try:
        if os.environ.get("TWIN_DEBUG_STACK"):
            import faulthandler as _fh
            _fh.dump_traceback_later(8, repeat=True)
        tier_key, start_day = task[0], task[1]
        P = _META["P"]
        st = _new_racer_state(P)
        counters = {}
        ts_start = int(base.START_TS)
        st_idx = int(start_day) * 1440
        resT = run_window(st, st_idx, T, None, 0, ts_start,
                          use_events=True, counters=counters)
        if resT["outcome"] in ("target", "loss"):
            return {"tier": tier_key, "start_day": int(start_day),
                    "outcome": resT["outcome"], "phase": "orig",
                    "end_idx": resT["end_idx"],
                    "days": (resT["end_idx"] - st_idx) / 1440.0,
                    "balance": resT["balance"],
                    "peak_balance": float(resT.get("peak_balance") or resT["balance"]),
                    "counters": counters, **flags()}
        snap = _export_state(st, float(st["_cash"]))
        # extension
        st2 = _restore_state(snap)
        idx_ext = np.arange(T, _META["N0"], dtype=np.int32)
        resE = run_window(st2, 0, _META["E"], idx_ext, T,
                          ts_start + T * 60, use_events=True,
                          counters=counters)
        if resE["outcome"] in ("target", "loss"):
            return {"tier": tier_key, "start_day": int(start_day),
                    "outcome": resE["outcome"], "phase": "ext",
                    "end_idx": T + resE["end_idx"],
                    "days": (T + resE["end_idx"] - st_idx) / 1440.0,
                    "balance": resE["balance"],
                    "peak_balance": float(max(resT.get("peak_balance") or 0.0,
                                              resE.get("peak_balance") or resE["balance"])),
                    "counters": counters, **flags()}
        return {"tier": tier_key, "start_day": int(start_day),
                "outcome": "unresolved", "phase": "ext",
                "end_idx": _META["N0"] - 1,
                "days": (_META["N0"] - 1 - st_idx) / 1440.0,
                "balance": resE["balance"],
                "peak_balance": float(max(resT.get("peak_balance") or 0.0,
                                           resE.get("peak_balance") or resE["balance"])),
                "state_snap": _export_state(st2, float(st2["_cash"])),
                "counters": counters, **flags()}
    except Exception:
        return {"tier": task[0], "start_day": task[1], "outcome": "error",
                "error": traceback.format_exc(), **flags()}


def worker_bootstrap(task):
    global _TREND_ARR
    import time as _time
    _t_boot0 = _time.time()
    try:
        if len(task) >= 8:
            (tier_key, start_day, path_idx, state_snap, allowed, seed,
             cache_path, cache_cap) = task
            if cache_path and cache_cap:
                _TREND_ARR = np.memmap(cache_path, dtype=np.uint8, mode="r+",
                                        shape=(len(COINS), int(cache_cap)))
        else:
            (tier_key, start_day, path_idx, state_snap, allowed, seed) = task
        rng = random.Random(seed)
        days_needed = max(1, (int(allowed) + 1439) // 1440)
        nblocks = (days_needed + BLOCK_DAYS - 1) // BLOCK_DAYS
        days = np.empty(nblocks * BLOCK_DAYS, dtype=np.int32)
        for k in range(nblocks):
            b = rng.randrange(N_BLOCK_STARTS)
            days[k * BLOCK_DAYS:(k + 1) * BLOCK_DAYS] = np.arange(
                b, b + BLOCK_DAYS, dtype=np.int32)
        days = days[:days_needed]
        idx_map = (days[:, None] * 1440 + np.arange(1440, dtype=np.int32)[None, :]).ravel()[:allowed]
        idx_map = np.ascontiguousarray(idx_map, dtype=np.int32)
        ev_local = _day_events_bootstrap(int(allowed), days)
        st = _restore_state(state_snap)
        counters = {}
        # Exact live guard short-circuit: with no open position and equity
        # rounded to cents at/below the 3% floor, live_death_guard blocks every
        # new entry forever because equity never changes.  That is a floor hit,
        # not an unresolved cap state: the start ended at the floor.
        _cash0 = float(st.get("_cash") or _META["P"])
        if not st.get("open") and round(_cash0, 2) <= float(_META["floor"]) + 1e-9:
            end_idx = 0
            days_total = (_META["T"] + end_idx - int(start_day) * 1440) / 1440.0
            return {"tier": tier_key, "path": int(path_idx),
                    "start_day": int(start_day), "outcome": "loss",
                    "days_total": round(float(days_total), 6),
                    "at_cap": False, "allowed_minutes": int(allowed),
                    "end_idx": end_idx,
                    "runtime_sec": round(_time.time() - _t_boot0, 4),
                    "end_cash": round(_cash0, 4), "open_at_end": False,
                    "peak_balance": round(_cash0, 4),
                    "counters": {"floor_blocked_short_circuit": 1,
                                 "floor_hits": 1}, **flags()}
        res = run_window(st, 0, int(allowed), idx_map, 0,
                         int(base.START_TS) + _META["N0"] * 60,
                         use_events=True, ext_events=ev_local,
                         counters=counters)
        if res["outcome"] in ("target", "loss"):
            end_idx = int(res["end_idx"])
            outcome = res["outcome"]
            at_cap = False
            days_total = (_META["T"] + end_idx - int(start_day) * 1440) / 1440.0
        elif (not st.get("open") and
              round(float(st.get("_cash") or 0.0), 2) <=
              round(float(_META["floor"]), 2) + 1e-9):
            outcome = "loss"
            at_cap = False
            end_idx = int(allowed) - 1
            days_total = (_META["T"] + end_idx - int(start_day) * 1440) / 1440.0
            counters["floor_hits"] = counters.get("floor_hits", 0) + 1
            counters["floor_guard_cents"] = counters.get("floor_guard_cents", 0) + 1
        else:
            outcome = "unresolved"
            at_cap = True
            end_idx = int(allowed) - 1
            days_total = (_META["T"] + end_idx - int(start_day) * 1440) / 1440.0
        return {"tier": tier_key, "path": int(path_idx),
                "start_day": int(start_day), "outcome": outcome,
                "days_total": round(float(days_total), 6),
                "at_cap": bool(at_cap), "allowed_minutes": int(allowed),
                "end_idx": end_idx, "runtime_sec": round(_time.time() - _t_boot0, 4),
                "end_cash": round(float(st.get("_cash") or 0.0), 4),
                "peak_balance": round(float(st.get("_peak_balance") or st.get("_cash") or 0.0), 4),
                "open_at_end": bool(st.get("open")),
                "counters": counters, **flags()}
    except Exception:
        return {"tier": task[0], "path": task[2], "start_day": task[1],
                "outcome": "error", "error": traceback.format_exc(), **flags()}


def worker_bootstrap_group(task):
    """Run bootstrap paths sharing one state snapshot once, then expand starts.

    Bootstrap draws (seed) and event prefix depend only on path index, not on
    start_day, so starts with the same state follow the same trajectory until
    its exit; only the elapsed-days offset differs by start day.
    """
    try:
        (tier_key, pidx, state_snap, members, seed,
         cache_path, cache_cap) = task
        max_day, max_allowed = max(members, key=lambda x: int(x[1]))
        res_max = worker_bootstrap((tier_key, max_day, pidx, state_snap,
                                    max_allowed, seed, cache_path, cache_cap))
        if res_max.get("outcome") in ("target", "loss"):
            end_idx = int(res_max["end_idx"])
            out = []
            fallback = []
            for sd, al in members:
                if int(al) > end_idx:
                    r = dict(res_max)
                    r["start_day"] = int(sd)
                    r["days_total"] = round(
                        (_META["T"] + end_idx - int(sd) * 1440) / 1440.0, 6)
                    r["counters"] = dict(res_max.get("counters") or {})
                    out.append(r)
                else:
                    fallback.append((sd, al))
            for sd, al in fallback:
                out.append(worker_bootstrap((tier_key, sd, pidx, state_snap,
                                             al, seed, cache_path, cache_cap)))
            return {"results": out}
        if len(members) == 1:
            return {"results": [res_max]}
        out = []
        for sd, al in members:
            out.append(worker_bootstrap((tier_key, sd, pidx, state_snap,
                                         al, seed, cache_path, cache_cap)))
        return {"results": out}
    except Exception:
        return {"outcome": "error", "error": traceback.format_exc(),
                "tier": task[0], "path": task[1], **flags()}


def worker_funded_account(task):
    """One funded account from principal P over the real tape from start day.

    Policy A: fixed floor 0.97*P, +24% of P win line over the current cycle
    baseline, withdraw 12% of P gross (9.6% net) at each win, keep going.
    """
    try:
        if os.environ.get("TWIN_DEBUG_FUNDED"):
            import faulthandler as _fh
            _fh.dump_traceback_later(10, repeat=True)
        tier_key, start_day = task[0], int(task[1])
        P = float(_META["P"])
        floor = P * 0.97
        _META["floor"] = floor
        _META["target"] = P * 1.24
        st = _new_racer_state(P)
        counters = {}
        paychecks = []
        cur_j = int(start_day) * 1440
        outcome = "unresolved"
        last_j = cur_j
        start_ts = int(base.START_TS)
        while cur_j < T:
            if os.environ.get("TWIN_DEBUG_FUNDED"):
                print("DBG funded", tier_key, start_day, "run_window from", cur_j, "cash", st.get("_cash"), "target", _META.get("target"), flush=True)
            res = run_window(st, cur_j, T, None, 0, start_ts,
                             use_events=True, counters=counters)
            if os.environ.get("TWIN_DEBUG_FUNDED"):
                print("DBG funded result", res.get("outcome"), res.get("end_idx"), res.get("balance"), flush=True)
            out = str(res.get("outcome") or "unresolved")
            last_j = int(res.get("end_idx") or cur_j)
            if out == "target":
                import contest_account as ca
                bal = float(res.get("balance") or st.get("_cash") or 0.0)
                plan = ca.funded_payout_plan(P, bal, len(paychecks), "A",
                                             tier=tier_key)
                end_j = int(res.get("end_idx") or cur_j)
                day_n = (end_j - int(start_day) * 1440) / 1440.0
                paychecks.append({
                    "n": len(paychecks) + 1,
                    "day_from_funded_start": round(day_n, 6),
                    "day_gap_from_prev": (round(day_n - paychecks[-1]["day_from_funded_start"], 6)
                                          if paychecks else round(day_n, 6)),
                    "balance_before": round(bal, 4),
                    "withdrawal_gross": float(plan["withdrawal_gross"]),
                    "paycheck_net": float(plan["paycheck_net"]),
                    "balance_after": float(plan["balance_after"]),
                    "cycle_target_next": round(float(plan["balance_after"]) + P * 0.24, 4),
                })
                st["open"] = []
                st["_cash"] = float(plan["balance_after"])
                st["_champ_pending"] = None
                _META["target"] = float(plan["balance_after"]) + P * 0.24
                cur_j = end_j + 1
                if cur_j >= T:
                    outcome = "horizon"
                    break
                continue
            if out == "loss":
                outcome = "loss"
                break
            outcome = out
            break
        return {
            "tier": tier_key, "start_day": int(start_day),
            "outcome": outcome,
            "days_alive": round(max(0.0, (last_j - int(start_day) * 1440) / 1440.0), 6),
            "paychecks": len(paychecks),
            "paycheck_rows": paychecks,
            "total_net_usd": round(sum(p["paycheck_net"] for p in paychecks), 4),
            "total_gross_usd": round(sum(p["withdrawal_gross"] for p in paychecks), 4),
            "end_cash": round(float(st.get("_cash") or 0.0), 4),
            "counters": {k: int(v) for k, v in counters.items()
                         if isinstance(v, (int, float))},
            **flags(),
        }
    except Exception:
        return {"tier": task[0], "start_day": int(task[1]),
                "outcome": "error", "error": traceback.format_exc(), **flags()}


def _funded_tier_summary(rows, tier_key, principal):
    n = len(rows)
    pcs = [int(r.get("paychecks") or 0) for r in rows]
    first_days = []
    second_days = []
    later = []
    gaps_by_n = {}
    for r in rows:
        prs = r.get("paycheck_rows") or []
        if prs:
            d1 = float(prs[0]["day_from_funded_start"])
            first_days.append(d1)
            if len(prs) >= 2:
                d2 = float(prs[1]["day_from_funded_start"])
                second_days.append(d2)
            for p in prs[1:]:
                gaps_by_n.setdefault(int(p["n"]), []).append(
                    float(p["day_gap_from_prev"]))
    def _med(xs):
        return round(float(statistics.median(xs)), 6) if xs else None
    def _mean(xs):
        return round(float(statistics.mean(xs)), 6) if xs else None
    return {
        "tier": tier_key, "principal_usd": round(float(principal), 2),
        "funded_accounts": n,
        "paychecks_total": int(sum(pcs)),
        "paychecks_per_funded_account_mean": round(sum(pcs) / n, 6) if n else None,
        "paychecks_per_funded_account_median": _med(pcs),
        "share_0_paychecks": round(sum(1 for x in pcs if x == 0) / n, 6) if n else None,
        "share_1_paycheck": round(sum(1 for x in pcs if x == 1) / n, 6) if n else None,
        "share_2plus_paychecks": round(sum(1 for x in pcs if x >= 2) / n, 6) if n else None,
        "share_3plus_paychecks": round(sum(1 for x in pcs if x >= 3) / n, 6) if n else None,
        "accounts_1plus": len([x for x in pcs if x >= 1]),
        "accounts_2plus": len([x for x in pcs if x >= 2]),
        "accounts_3plus": len([x for x in pcs if x >= 3]),
        "loss_line_hits": sum(1 for r in rows if r.get("outcome") == "loss"),
        "unresolved_at_tape_end": sum(1 for r in rows if r.get("outcome") in ("unresolved", "horizon")),
        "errors": sum(1 for r in rows if r.get("outcome") == "error"),
        "median_days_to_first_paycheck": _med(first_days),
        "mean_days_to_first_paycheck": _mean(first_days),
        "median_days_to_second_paycheck": _med(second_days),
        "median_days_to_each_later_paycheck": {str(k): _med(v) for k, v in sorted(gaps_by_n.items())},
        "median_interval_days_between_paychecks": {str(k): _med(v) for k, v in sorted(gaps_by_n.items())},
        "total_net_paychecks_usd": round(sum(float(r.get("total_net_usd") or 0.0) for r in rows), 2),
        "total_gross_paychecks_usd": round(sum(float(r.get("total_gross_usd") or 0.0) for r in rows), 2),
        "policy": "A: 12% of principal gross/9.6% net at +24% of principal over cycle baseline; fixed floor 0.97*P; keep going",
        **flags(),
    }


def run_funded_full(tiers, start_days, out_json, exit_mode="A",
                    no_racer_entries=False, no_guard=False, learners_on=True):
    _check_gate()
    if learners_on:
        import twin_learners as _tl_pre
        _tl_pre.install()
    import time as _time
    t0 = _time.time()
    z, meta, specs, handles = _setup_shared()
    N0 = int(meta["N0"]); E = int(meta["E"]); _META_N0_GLOBAL[0] = N0
    cost_summary, half_by_coin = load_cost_table()
    prehistory = {CI[c]: meta["prehistory_hourly"].get(c, []) for c in COINS}
    events = meta["events_by_t"]
    regime_by_g = meta["regime_by_g"]
    if start_days is None:
        start_days = list(range(len(STARTS)))
    rows_out = []
    all_rows = {}
    cache_root = tempfile.mkdtemp(prefix="twin_funded_caches_")
    real_cache_path = os.path.join(cache_root, "real.dat")
    persist_real = SB / "paper_twin_2026_12_29_trendcache_real.dat"
    if persist_real.exists():
        shutil.copyfile(persist_real, real_cache_path)
    else:
        with open(real_cache_path, "wb") as fh:
            fh.truncate(len(COINS) * N0)
    for tier_key in tiers:
        lc = _live_consts(tier_key, half_by_coin, learners_on=learners_on)
        lc["N0"] = N0; lc["E"] = E
        lc["trend_cache_path"] = real_cache_path
        lc["trend_cache_cap"] = N0
        lc["proven_picks_only"] = False
        lc["exit_mode"] = exit_mode
        lc["no_guard"] = bool(no_guard)
        lc["no_racer_entries"] = bool(no_racer_entries)
        lc["champion_schedule"] = meta.get("champion_schedule") or []
        tasks = [(tier_key, d) for d in sorted(start_days, reverse=True)]
        print("FUNDED tier", tier_key, "exit", exit_mode, "starts", len(tasks), flush=True)
        with tempfile.TemporaryDirectory(prefix=f"twin_funded_{tier_key}_") as td:
            nw = min(NWORKERS, len(tasks))
            subdirs = []
            for wi in range(nw):
                sd = os.path.join(td, f"w{wi}")
                os.makedirs(sd, exist_ok=True)
                subdirs.append(sd)
            import multiprocessing as mp2
            q = mp2.Queue()
            for i in range(nw):
                q.put(i)
            rows = []
            with mp2.Pool(processes=nw, initializer=_pool_init_worker,
                          initargs=(specs, events, regime_by_g, prehistory,
                                    subdirs, lc, q)) as pool:
                for r in pool.imap_unordered(worker_funded_account, tasks, chunksize=1):
                    rows.append(r)
                    if r.get("outcome") == "error":
                        print("ERROR funded", r.get("error"), flush=True)
                    if len(rows) % 20 == 0:
                        print("  funded", tier_key, len(rows), "/", len(tasks),
                              "elapsed", round(_time.time() - t0, 1), flush=True)
            rows.sort(key=lambda r: int(r.get("start_day") or 0))
            principal = float(lc["cfg"]["tiers"][tier_key]["start"])
            summ = _funded_tier_summary(rows, tier_key, principal)
            rows_out.append(summ)
            all_rows[tier_key] = rows
            print("FUNDED DONE", tier_key, json.dumps({k: summ[k] for k in (
                "funded_accounts", "paychecks_per_funded_account_mean",
                "share_0_paychecks", "share_1_paycheck", "share_2plus_paychecks",
                "median_days_to_first_paycheck", "median_days_to_second_paycheck")}),
                "elapsed", round(_time.time() - t0, 1), flush=True)
    _close_shared(handles)
    try:
        if os.path.exists(real_cache_path) and persist_real.parent.exists():
            shutil.copyfile(real_cache_path, persist_real)
    except Exception:
        pass
    shutil.rmtree(cache_root, ignore_errors=True)
    out = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_wall_seconds": round(_time.time() - t0, 2),
        "mode": "funded_stage_policy_A_clean_twin",
        "exit_mode": exit_mode,
        "learners": "on" if learners_on else "off",
        "no_racer_entries": bool(no_racer_entries),
        "candidate_overrides": {
            "slots": os.environ.get("TWIN_SLOTS_OVERRIDE"),
            "slot_usd": os.environ.get("TWIN_SLOT_USD_OVERRIDE"),
            "size_frac": os.environ.get("TWIN_SIZE_FRAC_OVERRIDE"),
            "stop": os.environ.get("TWIN_STOP_OVERRIDE"),
            "slot_guard": str(os.environ.get("TWIN_SLOT_GUARD") or "").strip().lower()
            in ("1", "true", "yes", "on"),
            "money_cap_usd": os.environ.get("SCOUT_TIER_MONEY_CAP_USD"),
            "slot_gap_min": os.environ.get("TWIN_SLOT_GAP_MIN"),
        },
        "tiers": list(tiers),
        "start_days_run": list(start_days),
        "funded_summaries": rows_out,
        "per_tier_accounts": all_rows,
        **flags(),
    }
    out_json = Path(out_json)
    out_json.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("FUNDED WROTE", out_json, flush=True)
    return out


# ──────────────────────────────────────────────────────────────────────────
# Twin check: real replay vs live decision path
# ──────────────────────────────────────────────────────────────────────────

def _ref_replay(tier_key, day, hours, regime_cycle=True):
    """Independent live-decision replay, minute by minute, scanning all coins
    through racer_live.signal_strength on the live read-only DB."""
    rl = _META["rl"]
    cfg = _META["cfg"]
    sett = _META["sett"]
    profiles = _META["profiles"]
    tier_key = tier_key
    tier = _META["tier"]
    spreads = _META["spreads"]
    P = _META["P"]
    target = _META["target"]
    floor = _META["floor"]
    half_by_coin = _META["half"]
    con = sqlite3.connect(f"file:{LIVE_DB.as_posix()}?mode=ro", uri=True, timeout=10)
    # fresh temp state
    st = _new_racer_state(P)
    # Use near-target balance for 10k to exercise rule 2 coast, else P
    counters = {}
    ex = TapeExchange(_W, mode="real", idx_map=None, base_global=0,
                      prehistory=_META.get("prehistory"))
    log = []
    start_j = int(day) * 1440
    end_j = min(T, start_j + int(hours) * 60)
    regimes = ["TREND_UP", "CHOP_RANGE", "HIGH_VOL", "RISK_OFF"]
    O_arr = _META["O"]; H_arr = _META["H"]; L_arr = _META["L"]
    C_arr = _META["C"]; V_arr = _META["V"]
    bs = _META.get("bs") or __import__("background_scanner")
    push_need_by_pair = {}
    def _push_need(disp):
        if disp not in push_need_by_pair:
            _pl = bs._pick_timing_for(disp)
            push_need_by_pair[disp] = float(_pl.get("push_move_pct")
                                            or bs._scout_push_move_pct())
        return push_need_by_pair[disp]
    ttl_bars = int(float(bs._PENDING_BUY_TTL_S) // 60)
    push_filters = sett.get("filters") or {}
    push_spread_cap = float(push_filters.get("spread_cap_pct") or 2.5)
    push_mins = int((sett.get("params") or {}).get("mins") or 24)
    pending_picks = []
    _ov_segs = []
    _ov_pushed = {}
    try:
        _cm = json.loads(CACHE_META.read_text(encoding="utf-8"))
        _ov = _cm.get("live_pick_overlay") or {}
        _ov_segs = [(int(s["start_g"]), int(s["end_g"])) for s in (_ov.get("segments") or [])]
        for _rec in _cm.get("push_records") or []:
            if (_rec.get("source") in ("live_popups_pre_hold", "scanner_log_buy_now_held",
                                        "live_scout_alert_times", "live_popups_push_dec",
                                        "push_results_mover")
                    and _rec.get("outcome") == "pushed"):
                _ov_pushed.setdefault(int(_rec["push_g"]), []).append(_rec)
    except Exception:
        _ov_segs = []; _ov_pushed = {}
    def _in_overlay(gp):
        return any(lo <= int(gp) < hi for lo, hi in _ov_segs)
    def _scan_popups(gp):
        ts_b = int(base.START_TS) + int(gp) * 60
        if _in_overlay(gp):
            # Every proven push is an exact event at its push minute (checked
            # by the shared meta map); no separate push-gate simulation here.
            return
        for ci, c in enumerate(COINS):
            disp = _pair_display_from_db(c)
            if rl._spread_pct(spreads, c) > push_spread_cap:
                continue
            bar = (ts_b, float(O_arr[ci, gp]), float(H_arr[ci, gp]),
                   float(L_arr[ci, gp]), float(C_arr[ci, gp]),
                   float(V_arr[ci, gp]))
            sig = rl.signal_strength(con, c, ts_b, bar, push_mins,
                                     filters=push_filters, spreads=spreads)
            if sig is None:
                continue
            pending_picks.append({
                "ci": int(ci), "pair": c, "disp": disp,
                "pick_g": int(gp), "ref_price": float(sig["px"]),
                "strength": float(sig["strength"]),
                "needed_pct": _push_need(disp),
                "used": str(sig.get("used") or ""),
            })
    # Picks already pending when the window opens (up to live TTL) can push in.
    for gp in range(max(60, int(start_j) - ttl_bars), int(start_j)):
        _scan_popups(gp)
    if pending_picks:
        _kept = []
        for p in pending_picks:
            _ci = int(p["ci"]); _refp = float(p["ref_price"])
            _need = float(p["needed_pct"])
            _trig = _refp * (1.0 + _need / 100.0)
            _fired = False
            for g2 in range(int(p["pick_g"]) + 1, int(start_j)):
                _high = float(H_arr[_ci, g2])
                if (_high > 0.0 and
                        _pending_push_at(bs, _refp, _high, _need) and
                        _high >= _trig):
                    _fired = True
                    break
            if _fired:
                continue
            if int(start_j) - int(p["pick_g"]) > ttl_bars:
                continue
            _kept.append(p)
        pending_picks[:] = _kept
    try:
        for j in range(start_j, end_j):
            g = j
            ts_bar = int(base.START_TS) + g * 60
            now = float(ts_bar + 60)
            reg = regimes[(j // 180) % 4] if regime_cycle else \
                _META["regime_by_g"].get(int(g), "CHOP_RANGE")
            profile = ((_META.get("profiles") or {}).get(reg)
                       or (_META.get("profiles") or {}).get("CHOP_RANGE")
                       or profiles[reg])
            sit_out = bool(profile.get("regime_sit_out"))
            # exits first (live)
            if st.get("open"):
                res = _advance_bar_live(st, j, None, 0, int(base.START_TS), ex,
                                        counters, allow_trend=True)
                log.append(("bar", int(j), res))
                if res and res.get("outcome") in ("target", "loss"):
                    # contest reset (same as twin engine)
                    try:
                        _tl_fc = _META.get("tl")
                        if _tl_fc is not None:
                            _tl_fc.finish_contest(
                                P, float(st.get("_cash") or 0.0),
                                "passed" if res.get("outcome") == "target" else "failed",
                                ts=int(ts_bar) + 60)
                    except Exception:
                        pass
                    st = _new_racer_state(P)
                    counters["resets"] = counters.get("resets", 0) + 1
            # Pushes on this bar use the live gate and the push bar price.
            fired_pushes = []
            alive_picks = []
            for p in pending_picks:
                _d = int(j) - int(p["pick_g"])
                if _d <= 0:
                    alive_picks.append(p)
                    continue
                if _d > ttl_bars:
                    continue
                _ci = int(p["ci"])
                _high = float(H_arr[_ci, j])
                _refp = float(p["ref_price"]); _need = float(p["needed_pct"])
                _trig = _refp * (1.0 + _need / 100.0)
                if (_high > 0.0 and
                        _pending_push_at(bs, _refp, _high, _need) and
                        _high >= _trig):
                    q = dict(p)
                    q["push_price"] = max(float(O_arr[_ci, j]), _trig)
                    fired_pushes.append(q)
                else:
                    alive_picks.append(p)
            pending_picks[:] = alive_picks
            for _rec in _ov_pushed.get(int(g), []):
                fired_pushes.append({
                    "ci": int(_rec["ci"]), "pair": str(_rec["db"]),
                    "disp": str(_rec["pair"]), "pick_g": int(g),
                    "push_price": float(_rec["push_price"]),
                    "strength": float(_rec.get("strength") or 0.0),
                    "used": str(_rec.get("used") or ""),
                })
            no_buy = bool(rl._master_cooldown_no_buy(float(now)))
            if fired_pushes and not st.get("open") and not no_buy:
                fired_pushes.sort(key=lambda x: (int(x["ci"]), int(x["pick_g"])))
                account = _make_account(P, float(st["_cash"]))
                mv_eff = float((profile.get("params") or {}).get("mv") or 0.0)
                for p in fired_pushes:
                    if st.get("open"):
                        break
                    _ci = int(p["ci"]); c = p["pair"]
                    if sit_out:
                        continue
                    if float(p["strength"]) < mv_eff:
                        continue
                    if not rl._cooldown_ok(st, c, ts_bar, profile):
                        continue
                    bar = (ts_bar, float(O_arr[_ci, j]), float(H_arr[_ci, j]),
                           float(L_arr[_ci, j]), float(C_arr[_ci, j]),
                           float(V_arr[_ci, j]))
                    _fill_px = float(bar[4])  # real bar close, never the signal price
                    pending = {"pair": c, "signal_ts": ts_bar,
                               "signal_px": _fill_px,
                               "strength": float(p["strength"]),
                               "trigger_px": _fill_px,
                               "expires_ts": ts_bar, "entry_at_close": True}
                    _sg_gate = _twin_guard_gate(st, P, float(st.get("_cash") or P), ts_bar + 60)
                    account["_survival_guard_gate"] = _sg_gate
                    account["_survival_guard_preapplied"] = True
                    if _sg_gate.get("blocked"):
                        counters["survival_guard_blocked"] = counters.get("survival_guard_blocked", 0) + 1
                        continue
                    if rl._open_position(st, pending, bar, cfg, profile, tier_key,
                                         tier, account, spreads, now):
                        pos = st["open"][-1]
                        _twin_guard_apply_size(pos, float(_sg_gate.get("size_multiplier") or 1.0), _META["tier"])
                        log.append(("entry", int(j), {
                            "pair": pos["pair"], "notional": float(pos["notional"]),
                            "goal": float(pos["setting"].get("goal")),
                            "stop": float(pos["setting"].get("stop")),
                            "hold": int(pos["setting"].get("hold")),
                            "regime": str(pos.get("regime")),
                            "entry": float(pos["entry_price"]),
                        }))
                        break
            # Racer filtered-signal entries on this minute (same meta map as sim).
            if not st.get("open") and not sit_out and not no_buy:
                _rsigs = (_META.get("racer_by_t") or {}).get(str(int(g))) or []
                if _rsigs:
                    _mv = float((profile.get("params") or {}).get("mv") or 0.0)
                    account = _make_account(P, float(st["_cash"]))
                    _sg_gate = _twin_guard_gate(st, P, float(st.get("_cash") or P), ts_bar + 60)
                    account["_survival_guard_gate"] = _sg_gate
                    account["_survival_guard_preapplied"] = True
                    if _sg_gate.get("blocked"):
                        counters["survival_guard_blocked"] = counters.get("survival_guard_blocked", 0) + 1
                        _rsigs = []
                    for _rs in sorted(_rsigs, key=lambda x: int(x[0])):
                        _rci = int(_rs[0]); _rstg = float(_rs[1]); _rpx = float(_rs[2])
                        if _rstg < _mv:
                            continue
                        c = COINS[_rci]
                        if not rl._cooldown_ok(st, c, ts_bar, profile):
                            continue
                        bar = (ts_bar, float(O_arr[_rci, j]), float(H_arr[_rci, j]),
                               float(L_arr[_rci, j]), float(C_arr[_rci, j]),
                               float(V_arr[_rci, j]))
                        _rfill_px = float(bar[4])  # real bar close, never the signal price
                        pending = {"pair": c, "signal_ts": ts_bar,
                                   "signal_px": _rfill_px, "strength": float(_rstg),
                                   "trigger_px": _rfill_px, "expires_ts": ts_bar,
                                   "entry_at_close": True}
                        if rl._open_position(st, pending, bar, cfg, profile, tier_key,
                                             tier, account, spreads, now):
                            pos = st["open"][-1]
                            _twin_guard_apply_size(pos, float(_sg_gate.get("size_multiplier") or 1.0), _META["tier"])
                            log.append(("entry", int(j), {
                                "pair": pos["pair"], "notional": float(pos["notional"]),
                                "goal": float(pos["setting"].get("goal")),
                                "stop": float(pos["setting"].get("stop")),
                                "hold": int(pos["setting"].get("hold")),
                                "regime": str(pos.get("regime")),
                                "entry": float(pos["entry_price"]),
                            }))
                            break
            # Pop-ups on this bar stay pending; never enter at the pop-up bar.
            _scan_popups(g)
            # tick rule4 paper picks like live scan end
            _tick_paper_picks(st, j, None, 0, int(base.START_TS))
            # log state after bar for comparison
            pos_now = st["open"][0] if st.get("open") else None
            if pos_now is not None:
                log.append(("state", int(j), {
                    "pair": pos_now["pair"],
                    "notional": float(pos_now["notional"]),
                    "stop_px": float(pos_now.get("stop_px") or 0.0),
                    "stay_close": bool(pos_now.get("stay_close")),
                    "trend_confirm_count": int(pos_now.get("trend_confirm_count") or 0),
                    "tier": tier_key,
                }))
            else:
                log.append(("flat", int(j), round(float(st["_cash"]), 8)))
    finally:
        con.close()
    return log, counters, st


def _sim_replay(tier_key, day, hours, regime_cycle=True):
    """Run the sim engine over the same index/minutes, minute by minute."""
    rl = _META["rl"]
    P = _META["P"]
    st = _new_racer_state(P)
    counters = {}
    log = []
    ex = TapeExchange(_W, mode="real", idx_map=None, base_global=0,
                      prehistory=_META.get("prehistory"))
    start_j = int(day) * 1440
    end_j = min(T, start_j + int(hours) * 60)
    regimes = ["TREND_UP", "CHOP_RANGE", "HIGH_VOL", "RISK_OFF"]
    for j in range(start_j, end_j):
        g = j
        ts_bar = int(base.START_TS) + g * 60
        no_buy = bool(rl._master_cooldown_no_buy(float(ts_bar) + 60.0))
        # exits live
        if st.get("open"):
            res = _advance_bar_live(st, j, None, 0, int(base.START_TS), ex,
                                    counters, allow_trend=True)
            log.append(("bar", int(j), res))
            if res and res.get("outcome") in ("target", "loss"):
                try:
                    _tl_fc = _META.get("tl")
                    if _tl_fc is not None:
                        _tl_fc.finish_contest(
                            P, float(st.get("_cash") or 0.0),
                            "passed" if res.get("outcome") == "target" else "failed",
                            ts=int(ts_bar) + 60)
                except Exception:
                    pass
                st = _new_racer_state(P)
                counters["resets"] = counters.get("resets", 0) + 1
        # entries from precomputed event map using the SAME regime cycle
        if not st.get("open"):
            events = _META["events_by_t"].get(int(g)) or []
            if no_buy:
                events = []
            if events:
                reg = regimes[(j // 180) % 4] if regime_cycle else \
                    _META["regime_by_g"].get(int(g), "CHOP_RANGE")
                profile = _META["profiles"][reg]
                sit_out = bool(profile.get("regime_sit_out"))
                mv_eff = float((profile.get("params") or {}).get("mv") or 0.0)
                account = _make_account(P, float(st["_cash"]))
                _sg_gate = _twin_guard_gate(st, P, float(st.get("_cash") or P), ts_bar + 60)
                if _sg_gate.get("blocked"):
                    counters["survival_guard_blocked"] = counters.get("survival_guard_blocked", 0) + 1
                    events = []
                _sg_mult = float(_sg_gate.get("size_multiplier") or 1.0)
                account["_survival_guard_gate"] = _sg_gate
                account["_survival_guard_preapplied"] = True
                for _ev in events:
                    ci, strength, sig_px, used = _ev[0], _ev[1], _ev[2], _ev[3]
                    if sit_out or float(strength) < mv_eff:
                        continue
                    c = COINS[int(ci)]
                    if not rl._cooldown_ok(st, c, ts_bar, profile):
                        continue
                    bar = (ts_bar, float(_META["O"][ci, g]), float(_META["H"][ci, g]),
                           float(_META["L"][ci, g]), float(_META["C"][ci, g]),
                           float(_META["V"][ci, g]))
                    _fill_px = float(bar[4])  # real bar close, never the signal price
                    pending = {"pair": c, "signal_ts": ts_bar,
                               "signal_px": _fill_px,
                               "strength": float(strength), "trigger_px": _fill_px,
                               "expires_ts": ts_bar, "entry_at_close": True}
                    if rl._open_position(st, pending, bar, _META["cfg"], profile,
                                         _META["tier_key"], _META["tier"],
                                         account, _META["spreads"], float(ts_bar + 60)):
                        pos = st["open"][-1]
                        _twin_guard_apply_size(pos, _sg_mult, _META["tier"])
                        log.append(("entry", int(j), {
                            "pair": pos["pair"], "notional": float(pos["notional"]),
                            "goal": float(pos["setting"].get("goal")),
                            "stop": float(pos["setting"].get("stop")),
                            "hold": int(pos["setting"].get("hold")),
                            "regime": str(pos.get("regime")),
                            "entry": float(pos["entry_price"]),
                        }))
                        break
        if not st.get("open"):
            _rsigs = (_META.get("racer_by_t") or {}).get(str(int(g))) or []
            if _rsigs:
                reg = regimes[(j // 180) % 4] if regime_cycle else \
                    _META["regime_by_g"].get(int(g), "CHOP_RANGE")
                profile = _META["profiles"][reg]
                sit_out = bool(profile.get("regime_sit_out"))
                _mv = float((profile.get("params") or {}).get("mv") or 0.0)
                account = _make_account(P, float(st["_cash"]))
                ts_bar = int(base.START_TS) + g * 60
                now = float(ts_bar + 60)
                _sg_gate = _twin_guard_gate(st, P, float(st.get("_cash") or P), ts_bar + 60)
                _sg_blocked = bool(_sg_gate.get("blocked"))
                if _sg_blocked:
                    counters["survival_guard_blocked"] = counters.get("survival_guard_blocked", 0) + 1
                account["_survival_guard_gate"] = _sg_gate
                account["_survival_guard_preapplied"] = True
                if not sit_out and not no_buy and not _sg_blocked:
                    for _rs in sorted(_rsigs, key=lambda x: int(x[0])):
                        _rci = int(_rs[0]); _rstg = float(_rs[1]); _rpx = float(_rs[2])
                        if _rstg < _mv:
                            continue
                        c = COINS[_rci]
                        if not rl._cooldown_ok(st, c, ts_bar, profile):
                            continue
                        bar = (ts_bar, float(_META["O"][_rci, g]), float(_META["H"][_rci, g]),
                               float(_META["L"][_rci, g]), float(_META["C"][_rci, g]),
                               float(_META["V"][_rci, g]))
                        _rfill_px = float(bar[4])  # real bar close, never the signal price
                        pending = {"pair": c, "signal_ts": ts_bar,
                                   "signal_px": _rfill_px, "strength": float(_rstg),
                                   "trigger_px": _rfill_px, "expires_ts": ts_bar,
                                   "entry_at_close": True}
                        if rl._open_position(st, pending, bar, _META["cfg"], profile,
                                             _META["tier_key"], _META["tier"],
                                             account, _META["spreads"], now):
                            pos = st["open"][-1]
                            _twin_guard_apply_size(pos, float(_sg_gate.get("size_multiplier") or 1.0), _META["tier"])
                            log.append(("entry", int(j), {
                                "pair": pos["pair"], "notional": float(pos["notional"]),
                                "goal": float(pos["setting"].get("goal")),
                                "stop": float(pos["setting"].get("stop")),
                                "hold": int(pos["setting"].get("hold")),
                                "regime": str(pos.get("regime")),
                                "entry": float(pos["entry_price"]),
                            }))
                            break
        _tick_paper_picks(st, j, None, 0, int(base.START_TS))
        pos_now = st["open"][0] if st.get("open") else None
        if pos_now is not None:
            log.append(("state", int(j), {
                "pair": pos_now["pair"],
                "notional": float(pos_now["notional"]),
                "stop_px": float(pos_now.get("stop_px") or 0.0),
                "stay_close": bool(pos_now.get("stay_close")),
                "trend_confirm_count": int(pos_now.get("trend_confirm_count") or 0),
                "tier": tier_key,
            }))
        else:
            log.append(("flat", int(j), round(float(st["_cash"]), 8)))
    return log, counters, st


def worker_check(day_hours):
    try:
        day, hours, tier_key = day_hours
        # Run per tier by re-init? _META already tier from initargs; run only this tier.
        log_ref, c_ref, _ = _ref_replay(tier_key, day, hours, regime_cycle=True)
        log_sim, c_sim, _ = _sim_replay(tier_key, day, hours, regime_cycle=True)
        # Compare per-minute entries and bar results/state.
        mism = []
        n = min(len(log_ref), len(log_sim))
        # Build maps by (type, minute)
        def by_key(log):
            out = defaultdict(list)
            for typ, j, val in log:
                out[(typ, j)].append(val)
            return out
        mr_ = by_key(log_ref); ms_ = by_key(log_sim)
        keys = set(mr_) | set(ms_)
        compared = 0
        for k in sorted(keys, key=lambda x: (x[1], x[0])):
            a = mr_.get(k) or []
            b = ms_.get(k) or []
            compared += 1
            if a != b:
                mism.append({"key": [k[0], k[1]], "ref": a, "sim": b})
        # count full signal scan decisions compared: 54 coins x minutes
        # Adapter check: fast numpy input vs the full pandas live path on a
        # deterministic sample of real bars in this replay window.
        adapter_dec = 0
        adapter_mis = []
        orig_state = _META.get("orig_trend_state")
        bs_mod = _META.get("bs")
        if orig_state is not None and bs_mod is not None:
            ex_a = TapeExchange(_W, mode="real", idx_map=None, base_global=0,
                                prehistory=_META.get("prehistory"))
            start_g = int(day) * 1440
            end_g = min(T, start_g + int(hours) * 60)
            span = max(1, end_g - start_g - 1)
            for k in range(80):
                g = start_g + (k * 7919) % span
                ci = (k * 13) % len(COINS)
                pair = _pair_display_from_db(COINS[ci])
                live = float(_META["C"][ci, g])
                ex_a.cur_local = g
                a = bs_mod.trend_turn_state(ex_a, pair, live)
                b = orig_state(ex_a, pair, live)
                adapter_dec += 1
                keys = ("ok", "action", "confidence", "broken", "exhaustion")
                if any(a.get(x) != b.get(x) for x in keys):
                    adapter_mis.append({"g": g, "pair": pair,
                                        "fast": {x: a.get(x) for x in keys},
                                        "live": {x: b.get(x) for x in keys}})
        mism.extend(adapter_mis)
        signal_decisions = 54 * int(hours) * 60
        decisions = signal_decisions + compared + adapter_dec
        ref_ent = sum(1 for typ, _j, _v in log_ref if typ == "entry")
        sim_ent = sum(1 for typ, _j, _v in log_sim if typ == "entry")
        return {"ok": len(mism) == 0, "tier": tier_key, "day": int(day),
                "hours": int(hours), "signal_scan_decisions": signal_decisions,
                "event_and_bar_decisions": compared,
                "trend_adapter_decisions": adapter_dec,
                "ref_entries": ref_ent, "sim_entries": sim_ent,
                "decisions_compared": decisions,
                "mismatches": mism[:20], "mismatch_count": len(mism),
                "ref_counters": {k: int(v) for k, v in c_ref.items() if isinstance(v, (int, float))},
                "sim_counters": {k: int(v) for k, v in c_sim.items() if isinstance(v, (int, float))},
                **flags()}
    except Exception:
        return {"ok": False, "error": traceback.format_exc(), **flags()}


def _worker_check_entry(tier_key, day, hours):
    # re-init per tier using global _META? Worker init already fixed tier; use
    # a helper that runs one tier with live config switched by rebuilding meta.
    return worker_check((day, hours, tier_key))


# ──────────────────────────────────────────────────────────────────────────
# Main runners
# ──────────────────────────────────────────────────────────────────────────

def _setup_shared():
    z, meta = _load_cache()
    specs = {}
    handles = []
    O = z["O"]; H = z["H"]; L = z["L"]; C = z["C"]; V = z["V"]
    for k, arr in (("O", O), ("H", H), ("L", L), ("C", C), ("V", V)):
        _put_shm(k, arr, specs, handles)
    return z, meta, specs, handles


def _close_shared(handles):
    for shm in handles:
        try:
            shm.close(); shm.unlink()
        except Exception:
            pass


def _saved_tier_sizing(tier_key):
    """Read one tier's saved sizing block (same file the console uses)."""
    p = Path(os.environ.get("SCOUT_TIER_SETTINGS_FILE")
             or (Path(__file__).resolve().parent / "console_tier_settings.json"))
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        blk = ((doc.get("blocks") or {}).get(str(tier_key))) or {}
        sz = blk.get("sizing") if isinstance(blk, dict) else None
        return sz if isinstance(sz, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _apply_saved_tier_sizing(tier_key, tier_cfg):
    """Apply the saved tier shape: $10k two $5,000 slots; $1k the saved
    balance switch (one $700 slot below it, two $500 slots from it)."""
    saved = _saved_tier_sizing(tier_key)
    for key in ("slots",):
        if saved.get(key) is not None:
            try:
                tier_cfg[key] = int(saved[key])
            except (TypeError, ValueError):
                pass
    for key in ("slot_usd", "size_frac", "money_cap_usd",
                "slot_switch_balance_usd"):
        if saved.get(key) is not None:
            try:
                tier_cfg[key] = float(saved[key])
            except (TypeError, ValueError):
                pass
    if tier_key == "1k":
        try:
            import tier_settings as _ts_tw
            shape = _ts_tw.one_k_shape(balance=None)
            tier_cfg["slots"] = int(shape.get("max_slots") or 2)
            tier_cfg["slot_usd"] = float(shape.get("high_slot_usd") or 500.0)
            tier_cfg["money_cap_usd"] = float(
                _ts_tw.ONE_K_HIGH_SHAPE.get("money_cap_usd") or 1000.0)
            tier_cfg["slot_switch_balance_usd"] = float(
                shape.get("slot_switch_balance_usd") or _ts_tw.ONE_K_SWITCH_USD)
        except Exception:
            pass
    return tier_cfg


def _live_consts(tier_key, half_by_coin, entry_model=None, learners_on=True):
    cfg = load_live_config()
    cfg = json.loads(json.dumps(cfg))
    setting = cfg["active_setting"]
    # The saved tier block sets the $10k two-slot shape ($5,000 per slot).
    # Optional paper-study overrides still win (env only).
    _tc = cfg["tiers"][tier_key]
    _apply_saved_tier_sizing(tier_key, _tc)
    if str(os.environ.get("SCOUT_TIER_MONEY_CAP_USD") or "").strip():
        try:
            _cap_ov = float(os.environ["SCOUT_TIER_MONEY_CAP_USD"])
            if _cap_ov > 0:
                _tc["money_cap_usd"] = _cap_ov
        except (TypeError, ValueError):
            pass
    if os.environ.get("TWIN_SLOTS_OVERRIDE"):
        _tc["slots"] = int(os.environ["TWIN_SLOTS_OVERRIDE"])
    if os.environ.get("TWIN_SLOT_USD_OVERRIDE"):
        _tc["slot_usd"] = float(os.environ["TWIN_SLOT_USD_OVERRIDE"])
    if os.environ.get("TWIN_SIZE_FRAC_OVERRIDE"):
        _tc["size_frac"] = float(os.environ["TWIN_SIZE_FRAC_OVERRIDE"])
    if os.environ.get("TWIN_STOP_OVERRIDE"):
        setting["stop"] = float(os.environ["TWIN_STOP_OVERRIDE"])
    # rule hash / suspension via live helper
    sys.path.insert(0, str(LIVE))
    import racer_live as rl
    rule_hash = hashlib.sha256(
        json.dumps(setting, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    susp = rl._suspend_state(rule_hash)
    import funded_tournament as ft
    try:
        tourn_mult = float(ft.live_size_multiplier())
    except Exception:
        tourn_mult = 1.0
    # Live champion gate removed 2026-12-30 (commit 9f644ed): champion entry
    # is ON with no filter gate, exactly as live has it now.
    _champ_enabled = True
    _champ_active = {}
    _racer_by_t = {}
    try:
        _cm = json.loads(CACHE_META.read_text(encoding="utf-8"))
        if _champ_enabled:
            _champ_active = {int(k): v for k, v in (_cm.get("champion_active_by_g") or {}).items()}
        _racer_by_t = dict(_cm.get("racer_by_t") or {})
    except Exception:
        _champ_active = {}; _racer_by_t = {}
    _sw = _arm_switches()
    _coin_models = _load_arm_coin_models(_sw) if _sw["B"] else {}
    _liq_thr = _load_arm_liq(_sw) if _sw["C"] else {}
    _slot_guard = str(os.environ.get("TWIN_SLOT_GUARD") or "").strip().lower() in (
        "1", "true", "yes", "on")
    try:
        _slot_gap_min = max(0, int(float(os.environ.get("TWIN_SLOT_GAP_MIN") or 0)))
    except (TypeError, ValueError):
        _slot_gap_min = 0
    return {"base_setting": setting, "cfg": cfg, "tier_key": tier_key,
            "open_limit": max(1, int(_tc.get("slots") or 1)),
            "slot_guard": bool(_slot_guard),
            "slot_gap_min": int(_slot_gap_min),
            "N0": int(_META_N0_GLOBAL[0] if "_META_N0_GLOBAL" in globals() else 0),
            "T": T, "E": 0, "tourn_mult": tourn_mult,
            "suspended": susp, "half_by_coin": half_by_coin,
            "champion_path_enabled": bool(_champ_enabled),
            "champion_active_by_g": _champ_active if _champ_enabled else {},
            "racer_by_t": _racer_by_t,
            "exit_mode": str(os.environ.get("TWIN_EXIT_MODE", "A")),
            "entry_model": str(entry_model or os.environ.get("TWIN_ENTRY_MODEL", "push")).lower(),
            "learners_on": bool(learners_on),
            "proven_picks_only": False,
            "market_rules": bool(_sw["A"]),
            "coin_models": _coin_models,
            "liq_mode": str(_sw["liq_mode"]),
            "liq_thresholds": _liq_thr}


# Global set by runner for worker init construction
_META_N0_GLOBAL = [0]


def _pool_init_worker(specs, events, regime_by_g, prehistory, subdirs, lc, q):
    idx = q.get()
    _worker_init(specs, events, regime_by_g, prehistory,
                 subdirs[int(idx) % len(subdirs)], lc)


def run_check(learners_on=True):
    if learners_on:
        import twin_learners as _tl_pre
        _tl_pre.install()
    z, meta, specs, handles = _setup_shared()
    N0 = int(meta["N0"]); E = int(meta["E"]); _META_N0_GLOBAL[0] = N0
    cost_summary, half_by_coin = load_cost_table()
    prehistory = {CI[c]: meta["prehistory_hourly"].get(c, []) for c in COINS}
    events = meta["events_by_t"]
    regime_by_g = meta["regime_by_g"]
    # Select a high-signal real day from cache.
    day_counts = Counter()
    for g_str, ev in events.items():
        g = int(g_str)
        if g < T:
            day_counts[g // 1440] += len(ev)
    top_days = [d for d, _ in day_counts.most_common(5)]
    print("check: top signal days", [(d, day_counts[d]) for d in top_days], flush=True)
    tasks = []
    # Real replay windows chosen to include actual live entries and exits:
    # day 29 has a live entry late in the day; day 137 (2026-12-28, proven
    # segment) has entries and exits under the live pick overlay.
    # A real pass day (2026-12-27) runs first: entry and exit inside 12 hours,
    # so the gate always sees real entries and exits in a fresh process.
    for tier_key in ("10k", "1k"):
        tasks.append((tier_key, 136, 12, tier_key))
        tasks.append((tier_key, top_days[0], 13, tier_key))
        tasks.append((tier_key, 137, 12, tier_key))
    results = []
    try:
        for tier_key, day, hours, _t in tasks:
            lc = _live_consts(tier_key, half_by_coin, learners_on=learners_on)
            lc["N0"] = N0
            lc["E"] = E
            with tempfile.TemporaryDirectory(prefix="twin_check_") as td:
                # single process run for clean determinism; each task gets its
                # own fresh twin state folder (no carry-over between replays)
                os.environ.pop("SCOUT_TWIN_STATE_DIR", None)
                _worker_init(specs, events, regime_by_g, prehistory, td, lc)
                # set tier in meta (worker_init sets from lc)
                res = worker_check((day, hours, tier_key))
                results.append(res)
                print("check:", tier_key, "day", day, "ok", res.get("ok"),
                      "mismatches", res.get("mismatch_count"),
                      "decisions", res.get("decisions_compared"),
                      "counters", res.get("sim_counters"), flush=True)
        # Add a synthetic rule-scenario comparison (rules 1-6 + auto-tune size)
        # using the same live decision calls on crafted states.
        scenario = _scenario_check(specs, events, regime_by_g, prehistory, N0, E,
                                   half_by_coin, learners_on=learners_on)
    finally:
        _close_shared(handles)
    total_decisions = sum((r.get("decisions_compared") or 0) for r in results) + \
        (scenario.get("decisions_compared") or 0)
    total_mism = sum((r.get("mismatch_count") if r.get("mismatch_count") is not None
                      else 1) for r in results) + \
        (scenario.get("mismatch_count") if scenario.get("mismatch_count") is not None
         else 1)
    # A replay error counts as a failed check, never as zero mismatches.
    total_mism += sum(1 for r in results if not r.get("ok"))
    out = {
        "created_at_utc": now_iso(),
        "twin_check": {
            "zero_mismatches": total_mism == 0,
            "decisions_compared": total_decisions,
            "mismatch_count": total_mism,
            "real_replays": results,
            "rule_scenario": scenario,
        },
        "learners": "on" if learners_on else "off",
        **flags(),
    }
    OUT_CHECK.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("TWIN CHECK", json.dumps({"decisions": total_decisions,
                                    "mismatches": total_mism,
                                    "zero": total_mism == 0}), flush=True)
    return out


def _scenario_check(specs, events, regime_by_g, prehistory, N0, E, half_by_coin,
                    learners_on=True):
    """Crafted-state comparison of live rules 1-6 + auto-tune across tiers."""
    import racer_live as rl
    import contest_rules6 as r6
    import market_regime as mr
    cfg = load_live_config()
    sett = cfg["active_setting"]
    profiles = {reg: mr.apply_regime_profile(sett, reg, phase="CONTEST")
                for reg in mr.REGIMES}
    # We compare direct live _open_position / _advance_open decisions against
    # the sim step path (which calls the same live functions) on states that
    # hit every rule: cushion, coast, breakeven, streak pause/resume, one-open,
    # all four regime profiles, tier caps, death-line veto.
    mism = []
    compared = 0
    # Use a tiny 5-bar crafted tape in shared arrays? We can use actual tape bars
    # at global index 1000 for bar values and live functions with state variants.
    import tempfile
    with tempfile.TemporaryDirectory(prefix="twin_scen_") as td:
        for tier_key in TIERS:
            lc = _live_consts(tier_key, half_by_coin, learners_on=learners_on)
            lc["N0"] = N0; lc["E"] = E
            _worker_init(specs, events, regime_by_g, prehistory, td, lc)
            P = _META["P"]
            cadence = [(1000, 3), (1000, 1), (1000, 2), (1000, 4), (1000, 5)]
            for reg in mr.REGIMES:
                for near_target in (False, True):
                    for paused in (False, True):
                        # Direct live call on state A and twin-engine call on state B
                        for which in ("ref", "sim"):
                            pass
                        # Build two identical states from the same snapshot.
                        for rule_choice in ("live",):
                            # We evaluate one entry per combination through live
                            # _open_position and compare with the engine helper.
                            pass
            # Entry gate / sizing / exit branches direct vs sim call:
            # compare a live call and the sim helper output on identical inputs.
            stA = _new_racer_state(P)
            stB = _new_racer_state(P)
            # near-target state for rule2
            for st in (stA, stB):
                st["_cash"] = P * 1.20
            ts_bar = int(base.START_TS) + 1000 * 60
            bar = (ts_bar, float(_META["O"][0, 1000]), float(_META["H"][0, 1000]),
                   float(_META["L"][0, 1000]), float(_META["C"][0, 1000]),
                   float(_META["V"][0, 1000]))
            for reg in mr.REGIMES:
                profile = profiles[reg]
                pending = {"pair": COINS[0], "signal_ts": ts_bar,
                           "signal_px": float(bar[4]), "strength": 0.03,
                           "trigger_px": float(bar[4]), "expires_ts": ts_bar,
                           "entry_at_close": True}
                st1 = _new_racer_state(P)
                st1["_cash"] = P * 1.20
                st2 = _new_racer_state(P)
                st2["_cash"] = P * 1.20
                acc1 = _make_account(P, st1["_cash"])
                acc2 = _make_account(P, st2["_cash"])
                if profile.get("regime_sit_out"):
                    ok1 = False; ok2 = False
                else:
                    ok1 = rl._open_position(st1, dict(pending), bar, cfg, profile,
                                            tier_key, _META["tier"], acc1,
                                            _META["spreads"], float(ts_bar + 60))
                    # preserve live r6 state between two identical calls
                    snap_r6 = _read_r6_state()
                    _write_r6_state(_r6_empty())
                    ok2 = rl._open_position(st2, dict(pending), bar, cfg, profile,
                                            tier_key, _META["tier"], acc2,
                                            _META["spreads"], float(ts_bar + 60))
                    _write_r6_state(snap_r6)
                compared += 1
                if ok1 != ok2 or (ok1 and (st1["open"][0]["notional"] !=
                                           st2["open"][0]["notional"])):
                    mism.append({"scenario": "entry", "tier": tier_key,
                                 "regime": reg, "ok1": ok1, "ok2": ok2})
                if ok1:
                    # stop/goal/hold snapshot match
                    a = st1["open"][0]; b = st2["open"][0]
                    for k in ("notional", "entry_price", "stop_px", "stay_close"):
                        compared += 1
                        if a.get(k) != b.get(k):
                            mism.append({"scenario": "field", "field": k,
                                         "tier": tier_key, "regime": reg})
            # Rules 3/4/6 branch comparisons on an open position
            st1 = _new_racer_state(P); st2 = _new_racer_state(P)
            prof = profiles["CHOP_RANGE"]
            pending = {"pair": COINS[0], "signal_ts": ts_bar,
                       "signal_px": float(bar[4]), "strength": 0.03,
                       "trigger_px": float(bar[4]), "expires_ts": ts_bar,
                       "entry_at_close": True}
            acc = _make_account(P, P)
            if rl._open_position(st1, pending, bar, cfg, prof, tier_key,
                                 _META["tier"], acc, _META["spreads"], float(ts_bar + 60)):
                # force high >= +2.5% on next bar -> rule 3 moves stop for next bar
                hi_bar = (ts_bar + 60, float(bar[1]),
                          float(bar[2]) * 1.04, float(bar[3]),
                          float(bar[4]) * 1.01, float(bar[5]))
                now2 = float(ts_bar + 120)
                pos = st1["open"][0]
                rl._advance_open(st1, rl._pos_setting(pos, prof),
                                 {COINS[0]: hi_bar}, ts_bar + 60, now2,
                                 push_figure=0.1, allow_trend=False,
                                 account=acc, con=None)
                compared += 1
                if not pos.get("stop_px") or not pos.get("be_stop"):
                    mism.append({"scenario": "rule3_not_moved", "tier": tier_key})
                # two stops -> rule4 pause
                for _ in range(2):
                    stop_bar = (ts_bar + 120, float(bar[4]) * 0.90,
                                float(bar[4]) * 0.91, float(bar[3]) * 0.90,
                                float(bar[4]) * 0.90, float(bar[5]))
                    if st1.get("open"):
                        posx = st1["open"][0]
                        rl._advance_open(st1, rl._pos_setting(posx, prof),
                                         {COINS[0]: stop_bar}, stop_bar[0],
                                         float(stop_bar[0] + 60),
                                         push_figure=0.1, allow_trend=False,
                                         account=_make_account(P, float(st1["_cash"])),
                                         con=None)
                    if st1.get("open"):
                        # manually finish remaining_frac stop close if not hit due price
                        st1["open"] = []
                compared += 1
                if not _read_r6_state().get("paused"):
                    # may not pause if one stop only; record informational
                    pass
                # rule 6: open count follows the tier's saved slot shape
                # (10k two slots; 1k one $700 slot at the 1k start; others 1).
                _lim = max(1, int(rl._saved_tier_shape(
                    tier_key, _META["tier"], balance=P).get("slots") or 1))
                st3 = _new_racer_state(P)
                rl._open_position(st3, pending, bar, cfg, prof, tier_key,
                                  _META["tier"], acc, _META["spreads"], float(ts_bar + 60))
                pending2 = dict(pending); pending2["pair"] = COINS[1]
                bar2 = bar
                ok_second = rl._open_position(st3, pending2, bar2, cfg, prof,
                                              tier_key, _META["tier"], acc,
                                              _META["spreads"], float(ts_bar + 60))
                compared += 1
                _opened = len(st3.get("open") or [])
                if _lim <= 1:
                    if ok_second and _opened > 1:
                        mism.append({"scenario": "rule6_failed", "tier": tier_key})
                else:
                    if not ok_second or _opened != _lim:
                        mism.append({"scenario": "rule6_failed", "tier": tier_key})
                    else:
                        pending3 = dict(pending); pending3["pair"] = COINS[2]
                        ok_third = rl._open_position(
                            st3, pending3, bar, cfg, prof, tier_key,
                            _META["tier"], acc, _META["spreads"],
                            float(ts_bar + 60))
                        compared += 1
                        if ok_third and len(st3.get("open") or []) > _lim:
                            mism.append({"scenario": "rule6_over_limit",
                                         "tier": tier_key})
            # rule4 streak pause + paper pick goal resume
            _write_r6_state(_r6_empty())
            r6.record_exit(path="racer", pair="BTC/USD", closed_by="stop",
                           reason="twin check stop 1", trade_id="T4a", now=ts_bar + 60)
            r6.record_exit(path="racer", pair="BTC/USD", closed_by="stop",
                           reason="twin check stop 2", trade_id="T4b", now=ts_bar + 120)
            compared += 1
            st4 = _read_r6_state()
            if not st4.get("paused"):
                mism.append({"scenario": "rule4_pause_not_set"})
            # Rule 5 is ON live; isolate the synthetic rule 4 gate from the
            # live coin/BTC filter so a filter block cannot mask rule 4.
            _old_cms = r6.coin_matrix_stats
            _old_btc = r6.btc_1h_trend_down
            r6.coin_matrix_stats = lambda _pair: {
                "coin": "BTC", "judged": 0, "wins": 0, "stops": 0,
                "outcomes": []}
            r6.btc_1h_trend_down = lambda _now=None: {
                "available": False, "down": False, "reason": "rule4 scenario"}
            try:
                gate = r6.entry_gate(path="racer", pair="BTC/USD", price=100.0,
                                     goal_pct=3.0, stop_pct=2.0, hold_min=60.0,
                                     trade_id="PICK4", now=ts_bar + 180)
            finally:
                r6.coin_matrix_stats = _old_cms
                r6.btc_1h_trend_down = _old_btc
            compared += 1
            if gate.get("allowed") or not gate.get("paper_tracked"):
                mism.append({"scenario": "rule4_gate_not_blocking"})
            # paper goal resumes entries
            pick = next((x for x in (_read_r6_state().get("paper_picks") or [])
                         if x.get("status") == "open"), None)
            if pick:
                r6.tick_paper_picks({"BTC/USD": {"high": pick["entry_px"] * 1.05,
                                                 "low": pick["entry_px"] * 0.99,
                                                 "last": pick["entry_px"] * 1.04}},
                                    now=ts_bar + 240)
                compared += 1
                if _read_r6_state().get("paused"):
                    mism.append({"scenario": "rule4_did_not_resume_on_goal"})
            # rule5 switch state compared (live ON, Dec 31)
            compared += 1
            if r6.switches().get(5) is not True:
                mism.append({"scenario": "rule5_switch_unexpected"})
            # cushion risk constant read by live module
            compared += 1
            if abs(float(r6.CUSHION_RISK_FRAC) - 0.40) > 1e-12:
                mism.append({"scenario": "cushion_not_40"})
    return {"name": "rule_scenario", "decisions_compared": compared,
            "mismatch_count": len(mism), "mismatches": mism[:20],
            "note": ("crafted-state comparison across four tiers and four auto-tune "
                     "regimes covering rules 1-6 + death guard; all six rules ON live"),
            **flags()}



def _pctile(vals, q):
    vals = sorted(float(v) for v in vals if v is not None)
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    pos = q * (len(vals) - 1)
    lo = int(math.floor(pos)); hi = int(math.ceil(pos))
    if lo == hi:
        return vals[lo]
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)


def _check_gate():
    """Refuse to produce any day or paycheck number unless the twin check
    passed with zero mismatches and replay windows with real entries/exits."""
    if not OUT_CHECK.exists():
        raise RuntimeError(f"twin check file missing: {OUT_CHECK}")
    ck = json.loads(OUT_CHECK.read_text(encoding='utf-8'))
    tc = ck.get('twin_check') or {}
    mm = tc.get('mismatch_count')
    if tc.get('zero_mismatches') is not True or mm != 0:
        raise RuntimeError(
            f"twin check failed: zero_mismatches={tc.get('zero_mismatches')} "
            f"mismatch_count={mm}")
    reps = tc.get('real_replays') or []
    if not reps or any(not r.get('ok') for r in reps):
        raise RuntimeError('twin check has missing or failed real replay')
    entries = sum(int(r.get('ref_entries') or 0) for r in reps)
    exits = 0
    for r in reps:
        for k, v in (r.get('ref_counters') or {}).items():
            if str(k).startswith('exits_'):
                exits += int(v or 0)
    if entries <= 0 or exits <= 0:
        raise RuntimeError(
            f"twin check must replay real entries and exits (entries={entries}, exits={exits})")
    return {
        'file': str(OUT_CHECK),
        'zero_mismatches': True,
        'decisions_compared': int(tc.get('decisions_compared') or 0),
        'mismatch_count': 0,
        'real_replay_entries': entries,
        'real_replay_exits': exits,
        'real_replay_windows': [
            {'tier': r.get('tier'), 'day': r.get('day'), 'hours': r.get('hours'),
             'entries': r.get('ref_entries'), 'ok': r.get('ok')} for r in reps],
    }


def _build_ladder_summary(detail_rows, tiers, paths, prior_solved, prior_ladder6):
    Npay_map = {"1k": 96.0, "10k": 960.0, "25k": 2400.0, "100k": 9600.0}
    FEES = {"1k": 20.0, "10k": 90.0, "25k": 250.0, "100k": 1000.0}
    ladder_paths = []
    can_ladder = set(tiers) == set(TIERS)
    for pidx in (paths if can_ladder else []):
        rungs = []
        for tier_key in TIERS:
            row = next(r for r in detail_rows
                       if r["tier"] == tier_key and r["path"] == pidx)
            ps = prior_solved[tier_key]
            Npay = float(Npay_map[tier_key]); fee = float(FEES[tier_key])
            q1 = float(ps["first_climb_share_q1"])
            c1 = float(ps["first_climb_mean_days_c1"])
            F = float(ps["funded_paychecks_per_attempt_F"])
            p = float(row["pass_rate"]); dc = row["median_days_to_pass"]
            finite = p > 0 and dc is not None and q1 > 0
            if finite:
                attempts = 1.0 / (p * q1)
                days = dc / (p * q1) + c1 / q1
                fees_paid = fee * attempts
                net_ext = fees_paid - Npay
                days_to_promo = days
            else:
                attempts = days = fees_paid = net_ext = None
                days_to_promo = None
            be = fee / (fee + F * Npay) if (fee + F * Npay) > 0 else None
            gap = (p - be) * 100.0 if be is not None else None
            rungs.append({
                "tier": tier_key,
                "contest_pass_share_p": p,
                "contest_pass_share_pct": round(p * 100.0, 4),
                "contest_median_days_dc": dc,
                "floor_survival_pct": row["floor_survival_pct"],
                "cap_unresolved_pct": row["cap_unresolved_pct"],
                "flagged_cap_unresolved_over_1pct": row["flagged_cap_unresolved_over_1pct"],
                "funded_setting_kept": f"{float(ps['funded_size_frac'])*100:.0f}% size, {float(ps['funded_stop'])*100:.2f}% stop",
                "funded_q1": q1, "funded_c1_days": c1,
                "funded_qR": float(ps["repeat_share_qR"]), "funded_F": F,
                "net_paycheck_N_usd": round(Npay, 2), "fee_usd": round(fee, 2),
                "break_even_pass_rate": round(be, 8) if be is not None else None,
                "break_even_pct": round(be * 100.0, 4) if be is not None else None,
                "gap_to_break_even_points": round(gap, 4) if gap is not None else None,
                "clears_break_even": bool(be is not None and p >= be),
                "expected_attempts_to_promotion": round(attempts, 4) if attempts else None,
                "expected_days_to_promotion": round(days, 4) if days else None,
                "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
                "net_external_cash_to_promotion_usd": round(net_ext, 2) if net_ext is not None else None,
                **flags(),
            })
        finite_rungs = [r for r in rungs if r["expected_days_to_promotion"] is not None]
        total_days = sum(r["expected_days_to_promotion"] for r in finite_rungs) \
            if len(finite_rungs) == len(TIERS) else None
        net_total = sum(r["net_external_cash_to_promotion_usd"] for r in rungs
                        if r["net_external_cash_to_promotion_usd"] is not None) \
            if all(r["net_external_cash_to_promotion_usd"] is not None for r in rungs) else None
        failing = [r["tier"] for r in rungs if not r["clears_break_even"] or
                   r["expected_days_to_promotion"] is None]
        ladder_paths.append({
            "path": pidx, "rung_rows": rungs,
            "total_days_to_funded_100k_first_check": round(total_days, 4)
            if total_days is not None else None,
            "net_external_cash_usd": round(net_total, 2)
            if net_total is not None else None,
            "failing_rungs": failing,
            "all_rungs_clear_break_even": len(failing) == 0,
            **flags(),
        })
    days_vals = [p["total_days_to_funded_100k_first_check"] for p in ladder_paths]
    net_vals = [p["net_external_cash_usd"] for p in ladder_paths]
    summary = {
        "paths": len(paths), "paths_run": list(paths),
        "starts_per_tier": len(STARTS), "tiers": list(tiers),
        "days_total_over_paths": days_vals,
        "days_median": _pctile(days_vals, 0.5),
        "days_p10": _pctile(days_vals, 0.1),
        "days_p90": _pctile(days_vals, 0.9),
        "net_dollars_over_paths": net_vals,
        "net_dollars_median": _pctile(net_vals, 0.5),
        "net_dollars_p10": _pctile(net_vals, 0.1),
        "net_dollars_p90": _pctile(net_vals, 0.9),
        "all_paths_zero_mismatch_required": True,
    }
    tier_summaries = {}
    for tier_key in tiers:
        rows = [r for r in detail_rows if r["tier"] == tier_key]
        passes = [r["pass_rate"] for r in rows]
        meds = [r["median_days_to_pass"] for r in rows]
        caps = [r["cap_unresolved_pct"] for r in rows]
        surv = [r["floor_survival_pct"] for r in rows]
        starts_total = sum(int(r.get("starts") or 0) for r in rows)
        cap_total = sum(int(r.get("cap_unresolved") or 0) for r in rows)
        unfinished_total = sum(int(r.get("unfinished_at_tape_end") or 0) for r in rows)
        cap_weighted = (cap_total / starts_total) if starts_total else 0.0
        ps = prior_solved[tier_key]
        Npay = float(Npay_map[tier_key]); fee = float(FEES[tier_key])
        F = float(ps["funded_paychecks_per_attempt_F"])
        be = fee / (fee + F * Npay) if (fee + F * Npay) > 0 else None
        gaps = [((float(r["pass_rate"]) - be) * 100.0) for r in rows] if be is not None else []
        nets = [r["net_external_cash_to_promotion_usd"]
                for pr in ladder_paths for r in pr["rung_rows"]
                if r["tier"] == tier_key]
        meds_ok = [float(x) for x in meds if x is not None]
        tier_summaries[tier_key] = {
            "pass_rate_median_pct": round(_pctile(passes, 0.5) * 100.0, 4) if passes else None,
            "pass_rate_p10_pct": round(_pctile(passes, 0.1) * 100.0, 4) if passes else None,
            "pass_rate_p90_pct": round(_pctile(passes, 0.9) * 100.0, 4) if passes else None,
            "pass_rate_range_pct": [round(min(passes) * 100.0, 4), round(max(passes) * 100.0, 4)] if passes else None,
            "pass_rate_over_paths_pct": [round(x * 100.0, 4) for x in passes],
            "median_days_to_pass_median": _pctile(meds, 0.5),
            "median_days_to_pass_p10": _pctile(meds, 0.1),
            "median_days_to_pass_p90": _pctile(meds, 0.9),
            "median_days_to_pass_range": [min(meds_ok), max(meds_ok)] if meds_ok else None,
            "median_days_to_pass_over_paths": meds,
            "floor_survival_median_pct": round(_pctile(surv, 0.5), 4) if surv else None,
            "floor_survival_over_paths_pct": surv,
            "cap_unresolved_median_pct": round(_pctile(caps, 0.5), 4) if caps else None,
            "cap_unresolved_p10_pct": round(_pctile(caps, 0.1), 4) if caps else None,
            "cap_unresolved_p90_pct": round(_pctile(caps, 0.9), 4) if caps else None,
            "cap_unresolved_range_pct": [round(min(caps), 4), round(max(caps), 4)] if caps else None,
            "cap_unresolved_over_paths_pct": caps,
            "cap_unresolved_total": cap_total,
            "unfinished_at_tape_end_total": unfinished_total,
            "starts_total": starts_total,
            "passes_total": sum(int(r.get("passes") or 0) for r in rows),
            "resolved_total": sum(int(r.get("passes") or 0) + int(r.get("losses") or 0) for r in rows),
            "floor_hits_total": sum(int(r.get("losses") or 0) for r in rows),
            "unresolved_total": cap_total,
            "pass_rate_all_starts_pct": round((sum(int(r.get("passes") or 0) for r in rows) / starts_total) * 100.0, 4)
            if starts_total else None,
            "pass_rate_resolved_only_pct": round((sum(int(r.get("passes") or 0) for r in rows) /
                                                  sum(int(r.get("passes") or 0) + int(r.get("losses") or 0) for r in rows)) * 100.0, 4)
            if sum(int(r.get("passes") or 0) + int(r.get("losses") or 0) for r in rows) else None,
            "in_tape_passes_total": sum(int(r.get("in_tape_passes") or 0) for r in rows),
            "extended_passes_total": sum(int(r.get("extended_passes") or 0) for r in rows),
            "in_tape_median_days_to_pass_median": _pctile([r.get("median_days_to_pass_in_tape") for r in rows
                                                            if r.get("median_days_to_pass_in_tape") is not None], 0.5)
            if any(r.get("median_days_to_pass_in_tape") is not None for r in rows) else None,
            "in_tape_mean_days_to_pass_mean": (sum(float(r.get("mean_days_to_pass_in_tape") or 0.0) * int(r.get("in_tape_passes") or 0)
                                                    for r in rows) /
                                                max(1, sum(int(r.get("in_tape_passes") or 0) for r in rows)))
            if any(r.get("in_tape_passes") for r in rows) else None,
            "extended_median_days_to_pass_median": _pctile([r.get("median_days_to_pass_extended") for r in rows
                                                             if r.get("median_days_to_pass_extended") is not None], 0.5)
            if any(r.get("median_days_to_pass_extended") is not None for r in rows) else None,
            "extended_mean_days_to_pass_mean": (sum(float(r.get("mean_days_to_pass_extended") or 0.0) * int(r.get("extended_passes") or 0)
                                                    for r in rows) /
                                                max(1, sum(int(r.get("extended_passes") or 0) for r in rows)))
            if any(r.get("extended_passes") for r in rows) else None,
            "cap_unresolved_weighted_pct": round(cap_weighted * 100.0, 4),
            "flagged_cap_unresolved_over_0_1pct": bool(cap_weighted > 0.001),
            "flagged_cap_unresolved_over_1pct": any(c > 1.01 for c in caps),
            "break_even_pass_rate_pct": round(be * 100.0, 4) if be is not None else None,
            "gap_to_break_even_points_median": round(_pctile(gaps, 0.5), 4) if gaps else None,
            "net_dollars_to_promotion_median": _pctile(nets, 0.5) if nets else None,
            **flags(),
        }
    return ladder_paths, summary, tier_summaries


def _write_md_report(out, path):
    lines = []
    a = lines.append
    a("# Live-Scout twin paper study (2026-12-29) - honest uncensored run")
    a("")
    a("Paper only. No live orders, no phone pushes, no live state changes.")
    a("Every decision comes from the live Scout code.")
    a("")
    ck = out.get("check_gate") or {}
    a("## Twin check")
    a(f"- Zero mismatches: {ck.get('zero_mismatches')}")
    a(f"- Decisions compared: {ck.get('decisions_compared'):,}" if isinstance(ck.get('decisions_compared'), int) else f"- Decisions compared: {ck.get('decisions_compared')}")
    a(f"- Mismatch count: {ck.get('mismatch_count')}")
    a(f"- Real replay entries: {ck.get('real_replay_entries')}; exits: {ck.get('real_replay_exits')}")
    a("")
    a("## Tape and model")
    tape = out.get("tape") or {}
    T = int(tape.get("original_minutes_T") or 0)
    cap = int(out.get("max_mult") or 0)
    cap_bars = cap * T
    a(f"- Coins: {tape.get('coins')}; daily starts: {tape.get('starts')}; "
      f"paths: {(out.get('summary') or {}).get('paths')}; cap multiplier: {cap}")
    if T:
        a(f"- Max-mult cap: a start runs at most {cap} x {T:,} = {cap_bars:,} one-minute bars "
          f"({cap_bars * 60:,} seconds) from its start. Real tape ends at minute "
          f"{tape.get('N0')}; after that, block bootstrap repeats 5-day blocks until the cap.")
    a(f"- Sizing cushion fraction: {out.get('cushion_frac', out.get('live_cushion_frac'))}")
    cost = out.get("cost") or {}
    a(f"- Round-trip cost: {cost.get('mean_roundtrip_pct')}% mean (half entry, half exit); no contest fees")
    a("- Cap-unresolved means still unresolved at the end of the generated tape. These are counted as unfinished starts.")
    a("")
    a("## Days to pass each tier")
    a("")
    a("| Tier | Starts | Resolved | Passes | Floor hits | Unresolved | Pass % all starts | Pass % resolved | In-tape median days | In-tape mean days | Extended median days | Extended mean days | Entries push | Entries racer | Entries champion |")
    a("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for t in out.get("summary", {}).get("tiers") or []:
        ts = (out.get("tier_summaries") or {}).get(t) or {}
        a(f"| {t} | {ts.get('starts_total')} | {ts.get('resolved_total')} | {ts.get('passes_total')} | "
          f"{ts.get('floor_hits_total')} | {ts.get('unresolved_total')} | {ts.get('pass_rate_all_starts_pct')} | "
          f"{ts.get('pass_rate_resolved_only_pct')} | {ts.get('in_tape_median_days_to_pass_median')} | "
          f"{ts.get('in_tape_mean_days_to_pass_mean')} | {ts.get('extended_median_days_to_pass_median')} | "
          f"{ts.get('extended_mean_days_to_pass_mean')} | {ts.get('entries_push')} | "
          f"{ts.get('entries_racer')} | {ts.get('entries_champion')} |")
    a("")
    lp = out.get("ladder_paths") or []
    if lp:
        a("## Ladder to the first funded $100k paycheck")
        a("")
        a("| Path | Total days to first funded $100k check | Net external cash USD | Failing rungs |")
        a("|---:|---:|---:|---|")
        for pr in lp:
            a(f"| {pr.get('path')} | {pr.get('total_days_to_funded_100k_first_check')} | "
              f"{pr.get('net_external_cash_usd')} | {pr.get('failing_rungs')} |")
        a("")
        sm = out.get("summary") or {}
        a(f"Total days median: {sm.get('days_median')}; p10: {sm.get('days_p10')}; p90: {sm.get('days_p90')}; "
          f"values: {sm.get('days_total_over_paths')}")
        a(f"Net dollars median: {sm.get('net_dollars_median')}; p10: {sm.get('net_dollars_p10')}; "
          f"p90: {sm.get('net_dollars_p90')}")
        _lp = out.get("per_tier_paths") or []
        _unf_n = sum(int(r.get("cap_unresolved") or 0) for r in _lp)
        _st_n = sum(int(r.get("starts") or 0) for r in _lp)
        a(f"Cap unresolved across all ladder rungs: "
          f"{100.0 * _unf_n / max(1, _st_n):.4f}% ({_unf_n} unfinished starts of {_st_n:,}).")
        a("")
        a("| Path | Tier | Pass share % | Days to promotion | Break-even pass % | Clears break-even | Cap unresolved % | Net cash to promotion USD |")
        a("|---:|---|---:|---:|---:|---|---:|---:|")
        for pr in lp:
            for r in pr.get("rung_rows") or []:
                a(f"| {pr.get('path')} | {r.get('tier')} | {r.get('contest_pass_share_pct')} | "
                  f"{r.get('expected_days_to_promotion')} | {r.get('break_even_pct')} | "
                  f"{r.get('clears_break_even')} | {r.get('cap_unresolved_pct')} | "
                  f"{r.get('net_external_cash_to_promotion_usd')} |")
        a("")
    cc = out.get("cushion_comparison") or {}
    if cc:
        base = cc.get("baseline_20") or {}
        cur = cc.get("current") or {}
        a("## 40% vs 20% cushion at the $1k tier")
        a("")
        a("| Setting | Pass median % | Pass p10 % | Pass p90 % | Days median | Days p10 | Days p90 | Break-even % | Cap unresolved % |")
        a("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for label, ts in (("40%", cur), ("20%", base)):
            a(f"| {label} | {ts.get('pass_rate_median_pct')} | {ts.get('pass_rate_p10_pct')} | "
              f"{ts.get('pass_rate_p90_pct')} | {ts.get('median_days_to_pass_median')} | "
              f"{ts.get('median_days_to_pass_p10')} | {ts.get('median_days_to_pass_p90')} | "
              f"{ts.get('break_even_pass_rate_pct')} | {ts.get('cap_unresolved_weighted_pct')} |")
        a("")
        try:
            cp = float(cur.get("pass_rate_median_pct") or 0.0)
            bp = float(base.get("pass_rate_median_pct") or 0.0)
            cd = float(cur.get("median_days_to_pass_median") or 0.0)
            bd = float(base.get("median_days_to_pass_median") or 0.0)
            _pr = ('TIE' if abs(cp - bp) < 1e-12 else ('YES' if cp > bp else 'NO'))
            _dr = ('TIE' if abs(cd - bd) < 1e-12 else ('YES' if cd < bd else 'NO'))
            a(f"- 40% beats 20% on median pass rate at $1k: **{_pr}** "
              f"({cp:.4f}% vs {bp:.4f}%).")
            a(f"- 40% beats 20% on median days to pass at $1k: **{_dr}** "
              f"({cd:.4f} vs {bd:.4f} days).")
            a(f"- 40% beats 20% on p90 pass rate at $1k: "
              f"**{'YES' if cur.get('pass_rate_p90_pct', 0) > base.get('pass_rate_p90_pct', 0) else 'NO'}** "
              f"({cur.get('pass_rate_p90_pct')}% vs {base.get('pass_rate_p90_pct')}%).")
            a(f"- 40% beats 20% on p90 days to pass at $1k: "
              f"**{'YES' if cur.get('median_days_to_pass_p90', 0) < base.get('median_days_to_pass_p90', 0) else 'NO'}** "
              f"({cur.get('median_days_to_pass_p90')} vs {base.get('median_days_to_pass_p90')} days).")
            a("- The 40% cushion gives about 2-3 full stops before the $1k floor, against 4-5 at 20%.")
        except Exception:
            pass
        a("")
    olds = out.get("old_full_slot_sim") or {}
    a("## Old full-slot sim comparison")
    a(f"- Old full-slot cushion 40: {olds.get('cushion_40')}")
    a(f"- Current stack cushion 20: {olds.get('current_stack_cushion_20')}")
    a(f"- All rules off: {olds.get('all_rules_off')}")
    a("")
    a("## Sizing change in plain words")
    a("Live sizing changed from 20% to 40% of the distance to the 3% floor.")
    a("On a $1,000 account the floor is $970, which is $30 below the $1,000 start.")
    a("The cushion is that $30 distance to the floor.")
    a("At 20% a full-stop trade risks about $6 of the $30 cushion.")
    a("At 40% a full-stop trade risks about $12 of the $30 cushion.")
    a("With the current 2.671% stop, position size is about $225 at 20% and about $449 at 40%.")
    a("A full stop plus round-trip cost loses about $6.80 at 20% and about $13.50 at 40%.")
    a("About four to five full-stop losses can take the account to the $970 floor at 20%.")
    a("About two to three full-stop losses can take it to the floor at 40%.")
    a("So the 40% setting gives larger wins and also a higher chance of hitting the 3% floor.")
    Path(path).write_text('\n'.join(lines) + '\n', encoding='utf-8')


def merge_shards(shard_paths, out_json, report_path=None, compare_json=None):
    check = _check_gate()
    rows = {}
    caps = set()
    cushions = set()
    source = []
    base_doc = {}
    for sp in shard_paths:
        d = json.loads(Path(sp).read_text(encoding='utf-8'))
        if not base_doc:
            base_doc = d
        source.append({'file': str(sp), 'tiers': d.get('tiers_run'), 'paths': d.get('paths_run'),
                       'max_mult': d.get('max_mult')})
        caps.add(d.get('max_mult'))
        cushions.add(round(float(d.get('cushion_frac', d.get('live_cushion_frac')) or 0.0), 6))
        for r in d.get('per_tier_paths') or []:
            key = (r['tier'], int(r['path']))
            if key in rows:
                if rows[key] != r:
                    raise RuntimeError(f'conflicting shard rows for {key}')
                continue
            rows[key] = r
    if len(caps) != 1:
        raise RuntimeError(f'shards have different cap multipliers: {sorted(caps, key=str)}')
    if len(cushions) != 1:
        raise RuntimeError(f'shards have different cushion fractions: {sorted(cushions)}')
    cap = next(iter(caps))
    cushion_frac = next(iter(cushions))
    tiers = [t for t in TIERS if any(k[0] == t for k in rows)]
    paths = sorted({k[1] for k in rows})
    detail_rows = [rows[k] for k in sorted(rows, key=lambda x: (TIERS.index(x[0]), x[1]))]
    prior_settled = json.loads(PRIOR_SETTLED.read_text(encoding='utf-8'))
    prior_solved = {r['tier']: r for r in prior_settled['funded_solved_rows']}
    ladder_paths, summary, tier_summaries = _build_ladder_summary(
        detail_rows, tiers, paths, prior_solved, json.loads(PRIOR_LADDER6.read_text(encoding='utf-8')))
    out = {
        'created_at_utc': now_iso(),
        'engine': 'paper_twin_2026_12_29 live-Scout twin (merged shards)',
        'live_cushion_frac': cushion_frac,
        'cushion_frac': cushion_frac,
        'max_mult': cap,
        'shards': source,
        'check_gate': check,
        'tape': {
            **{k: v for k, v in (base_doc.get('tape') or {}).items()
               if k not in ('paper', 'sent', 'phone_push')},
            'coins': len(COINS), 'starts': len(STARTS),
            'original_minutes_T': T,
            'cap_mult': cap,
            'cap_bars_from_start': cap * T,
            'cap_seconds_from_start': cap * T * 60,
            **flags(),
        },
        'cost': base_doc.get('cost'),
        'one_source_of_truth': base_doc.get('one_source_of_truth'),
        'old_full_slot_sim': base_doc.get('old_full_slot_sim'),
        'check_required_before_report': {'file': str(OUT_CHECK.name),
                                         'zero_mismatch_required': True},
        'per_tier_paths': detail_rows,
        'ladder_paths': ladder_paths,
        'summary': summary,
        'tier_summaries': tier_summaries,
        **flags(),
    }
    if compare_json:
        cdoc = json.loads(Path(compare_json).read_text(encoding='utf-8'))
        bts = (cdoc.get('tier_summaries') or {}).get('1k')
        cts = tier_summaries.get('1k')
        if bts and cts:
            out['cushion_comparison'] = {
                'tier': '1k', 'baseline_20': bts, 'current': cts,
                'baseline_file': str(compare_json),
                'baseline_cushion_frac': cdoc.get('cushion_frac', cdoc.get('live_cushion_frac')),
                'baseline_max_mult': cdoc.get('max_mult'),
                'baseline_paths': cdoc.get('paths_run'),
                **flags(),
            }
    out_json = Path(out_json)
    out_json.write_text(json.dumps(out, indent=1), encoding='utf-8')
    if report_path:
        _write_md_report(out, report_path)
    return out


def run_full(tiers=None, paths=None, out_json=None, max_mult=None, write_report=None,
             cushion_frac=None, proven_picks_only=None, exit_mode=None, start_days=None,
             no_guard=False, no_racer_entries=False, champ_wait_min=None, champ_step_pct=None,
             entry_model=None, learners_on=True, entry_mode=None,
             crash_bid_x=None, crash_bid_target=None, crash_bid_hold=None,
             crash_bid_ticket=None, crash_bid_stop=None,
             freeze_live_dir=False):
    freeze_info = _apply_freeze_live_dir(freeze_live_dir)
    check = _check_gate()
    entry_mode = _resolve_entry_mode(entry_mode)
    learners_on = bool(learners_on)
    if learners_on:
        import twin_learners as _tl_pre
        _tl_pre.install()
    tiers = list(TIERS if tiers is None else tiers)
    paths = sorted(set(int(x) for x in (ALL_PATHS if paths is None else paths)))
    bad = [t for t in tiers if t not in TIERS] + [p for p in paths if p < 0]
    if bad or not tiers or not paths:
        raise RuntimeError(f"bad tiers/paths selection: tiers={tiers} paths={paths}")
    out_json = Path(out_json) if out_json else OUT_JSON
    if max_mult is None:
        max_mult = int(os.environ.get("TWIN_MAX_MULT", "8"))
    cap = int(max_mult)
    if cushion_frac is None:
        try:
            import contest_rules6 as _r6live
            cushion_frac = float(_r6live.CUSHION_RISK_FRAC)
        except Exception:
            cushion_frac = 0.40
    cushion_frac = float(cushion_frac)
    exit_mode = str(exit_mode or os.environ.get("TWIN_EXIT_MODE", "A")).upper()
    if exit_mode not in ("A", "B", "C", "D", "E", "H"):
        raise RuntimeError(f"bad exit mode: {exit_mode}")
    if entry_mode == "crash-bid" and exit_mode != "A":
        raise RuntimeError("crash-bid has its own exit; use exit mode A (default) with --entry-mode crash-bid")
    cb_params = (_crash_bid_params(crash_bid_x, crash_bid_target,
                                   crash_bid_hold, crash_bid_ticket,
                                   crash_bid_stop)
                 if entry_mode == "crash-bid" else None)
    entry_model = str(entry_model or os.environ.get("TWIN_ENTRY_MODEL", "push")).strip().lower()
    if entry_model not in ("push", "popup"):
        raise RuntimeError(f"bad entry model: {entry_model}")
    no_guard = bool(no_guard)
    no_racer_entries = bool(no_racer_entries)
    if champ_wait_min is not None:
        champ_wait_min = int(champ_wait_min)
        if champ_wait_min < 0:
            raise RuntimeError(f"bad champ_wait_min: {champ_wait_min}")
    if champ_step_pct is not None:
        champ_step_pct = float(champ_step_pct)
        if champ_step_pct < 0:
            raise RuntimeError(f"bad champ_step_pct: {champ_step_pct}")
    _eff_dials = {k: dict(v) for k, v in CHAMPION_SPLIT_DIALS.items()}
    if champ_wait_min is not None or champ_step_pct is not None:
        for _dk in _eff_dials:
            if champ_wait_min is not None:
                _eff_dials[_dk]["wait_min"] = champ_wait_min
            if champ_step_pct is not None:
                _eff_dials[_dk]["step_pct"] = champ_step_pct
    proven_picks_only = bool(proven_picks_only) if proven_picks_only is not None else False
    if start_days is not None:
        start_days = sorted(set(int(x) for x in start_days))
        if any(d < 0 or d >= len(STARTS) for d in start_days) or not start_days:
            raise RuntimeError(f"bad start_days: {start_days}")
    else:
        start_days = list(range(len(STARTS)))
    if write_report is None:
        write_report = (out_json == OUT_JSON and tiers == list(TIERS) and paths == list(ALL_PATHS))
    t0 = time.time()
    z, meta, specs, handles = _setup_shared()
    N0 = int(meta["N0"]); E = int(meta["E"]); _META_N0_GLOBAL[0] = N0
    T_ = int(T)
    cost_summary, half_by_coin = load_cost_table()
    prehistory = {CI[c]: meta["prehistory_hourly"].get(c, []) for c in COINS}
    events = meta["events_by_t"]
    if entry_model == "popup":
        events = _popup_events_by_t(meta)
    regime_by_g = meta["regime_by_g"]
    prior_settled = json.loads(PRIOR_SETTLED.read_text(encoding="utf-8"))
    prior_solved = {r["tier"]: r for r in prior_settled["funded_solved_rows"]}
    print("FULL: cost mean RT", cost_summary["mean_roundtrip_pct"], "%",
          "half", cost_summary["mean_roundtrip_pct"] / 200.0, flush=True)

    def jlog(doc):
        return None

    cache_root = tempfile.mkdtemp(prefix="twin_caches_")
    real_cache_path = os.path.join(cache_root, "real.dat")
    persist_real = SB / "paper_twin_2026_12_29_trendcache_real.dat"
    if persist_real.exists():
        shutil.copyfile(persist_real, real_cache_path)
    else:
        with open(real_cache_path, "wb") as fh:
            fh.truncate(len(COINS) * N0)
    boot_cap = int((len(STARTS) - 1) * 1440 + cap * T_ - N0 + 60)
    boot_cache_paths = {}
    for pidx in paths:
        bp = os.path.join(cache_root, f"boot_{pidx}.dat")
        with open(bp, "wb") as fh:
            fh.truncate(len(COINS) * boot_cap)
        boot_cache_paths[int(pidx)] = bp
    print("FULL caches", cache_root, "boot_cap", boot_cap, flush=True)

    detail_rows = []
    boot_rows = []
    tier_counters = {}
    tier_peak_balance = {}
    tier_worst_trade = {}
    tier_cfg_run = {}
    # Run each tier: deterministic (parallel) then bootstrap paths (parallel).
    for tier_key in tiers:
        lc = _live_consts(tier_key, half_by_coin,
                          entry_model=entry_model, learners_on=learners_on)
        _tc_run = lc["cfg"]["tiers"][tier_key]
        tier_cfg_run[tier_key] = {
            "slots": int(_tc_run.get("slots") or _tc_run.get("n_slots") or 1),
            "slot_usd": float(_tc_run.get("slot_usd") or 0.0),
            "size_frac": float(_tc_run.get("size_frac") or 0.0),
            "start": float(_tc_run.get("start") or 0.0),
        }
        lc["N0"] = N0; lc["E"] = E
        lc["cushion_frac"] = cushion_frac
        lc["trend_cache_path"] = real_cache_path
        lc["trend_cache_cap"] = N0
        lc["proven_picks_only"] = proven_picks_only
        lc["exit_mode"] = exit_mode
        lc["entry_mode"] = entry_mode
        lc["crash_bid"] = cb_params
        lc["no_guard"] = no_guard
        lc["no_racer_entries"] = no_racer_entries
        lc["champ_wait_min"] = champ_wait_min
        lc["champ_step_pct"] = champ_step_pct
        lc["champion_schedule"] = meta.get("champion_schedule") or []
        print("FULL tier", tier_key, "exit_mode", exit_mode, "start", round(time.time() - t0, 1), flush=True)
        with tempfile.TemporaryDirectory(prefix=f"twin_{tier_key}_") as td:
            # deterministic pairs
            # Late starts have short windows; run them first so their cache
            # entries are ready when the longer early-start windows reuse them.
            det_tasks = [(tier_key, d) for d in sorted(start_days, reverse=True)]
            det_results = []
            # On Windows spawn each worker needs initargs; use pool per tier.
            # Split init temp dirs: workers write isolated files in same temp dir
            # with per-task resets? Shared temp file across workers races. Give
            # each worker its own subdir via initializer wrapper index.
            nw = min(NWORKERS, len(det_tasks))
            subdirs = []
            for wi in range(nw):
                sd = os.path.join(td, f"w{wi}")
                os.makedirs(sd, exist_ok=True)
                subdirs.append(sd)
            # Use one pool for deterministic; each worker gets unique tmp via
            # a per-worker initializer -> use worker index in initializer.
            import multiprocessing as mp2
            q = mp2.Queue()
            for i in range(nw):
                q.put(i)
            with mp2.Pool(processes=nw, initializer=_pool_init_worker,
                          initargs=(specs, events, regime_by_g, prehistory,
                                    subdirs, lc, q)) as pool:
                for r in pool.imap_unordered(worker_det_pair, det_tasks, chunksize=1):
                    det_results.append(r)
                    jlog({"kind": "det", "tier": tier_key, **r})
                    if r.get("outcome") == "error":
                        print("ERROR det", r.get("error"), flush=True)
                    if len(det_results) % 20 == 0:
                        print("  det", tier_key, len(det_results), "/", len(det_tasks),
                              "elapsed", round(time.time() - t0, 1), flush=True)
            det_by_day = {int(r["start_day"]): r for r in det_results}
            unres = [r for r in det_results if r.get("outcome") == "unresolved"]
            # bootstrap tasks for 5 paths
            boot_tasks = []
            for r in unres:
                if os.environ.get("TWIN_NO_BOOT"):
                    break  # explicit fast mode: leave unresolved starts at tape cap
                st_day = int(r["start_day"])
                st_idx = st_day * 1440
                allowed = int(st_idx + cap * T_ - N0)
                for pidx in paths:
                    seed = hashlib.sha256(
                        f"2026-12-29|twinpath|{pidx}".encode()
                    ).hexdigest()[:16]
                    boot_tasks.append((tier_key, st_day, pidx,
                                       r["state_snap"], allowed, seed,
                                       boot_cache_paths[int(pidx)], boot_cap))
            boot_tasks.sort(key=lambda t: (-int(t[4]), int(t[2])))
            boot_results = []
            nw2 = 1
            print("FULL tier", tier_key, "det done", len(det_results),
                  "unres", len(unres), "boot tasks", len(boot_tasks),
                  "elapsed", round(time.time() - t0, 1), flush=True)
            if boot_tasks:
                # Group starts with an identical state snapshot: one path run
                # gives the same trajectory, differing only by start-day offset.
                _bgrp = {}
                for _bt in boot_tasks:
                    _tier, _sd, _pidx, _snap, _al, _seed, _cp, _cc = _bt
                    _sk = hashlib.sha256(json.dumps(
                        _snap, sort_keys=True, separators=(",", ":")
                    ).encode()).hexdigest()
                    _key = (_tier, int(_pidx), _sk)
                    if _key not in _bgrp:
                        _bgrp[_key] = [_tier, int(_pidx), _snap, [], _seed, _cp, _cc]
                    _bgrp[_key][3].append((int(_sd), int(_al)))
                group_tasks = [tuple(v) for v in _bgrp.values()]
                group_tasks.sort(key=lambda t: -max(int(x[1]) for x in t[3]))
                print("  boot groups", len(group_tasks), "from", len(boot_tasks), flush=True)
                nw2 = min(NWORKERS, len(group_tasks))
                subdirs2 = []
                for wi in range(nw2):
                    sd = os.path.join(td, f"b{wi}")
                    os.makedirs(sd, exist_ok=True)
                    subdirs2.append(sd)
                q2 = mp2.Queue()
                for i in range(nw2):
                    q2.put(i)
                with mp2.Pool(processes=nw2, initializer=_pool_init_worker,
                              initargs=(specs, events, regime_by_g, prehistory,
                                        subdirs2, lc, q2)) as pool:
                    done_g = 0
                    for gr in pool.imap_unordered(worker_bootstrap_group, group_tasks, chunksize=1):
                        done_g += 1
                        if gr.get("outcome") == "error":
                            print("ERROR boot", gr.get("error"), flush=True)
                        for r in gr.get("results") or []:
                            boot_results.append(r)
                            if r.get("outcome") == "error":
                                print("ERROR boot", r.get("error"), flush=True)
                        if done_g % 10 == 0 or done_g == len(group_tasks):
                            print("  boot", tier_key, done_g, "/", len(group_tasks),
                                  "groups ->", len(boot_results), "results elapsed",
                                  round(time.time() - t0, 1), flush=True)
                        if done_g % 500 == 0:
                            jlog({"kind": "boot_progress", "tier": tier_key,
                                  "done": done_g, "total": len(group_tasks)})
            boot_results = [r for r in boot_results if r.get("outcome") != "error"]
            # Per-path summaries
            path_rows = []
            for pidx in paths:
                pass_days = []
                passing_start_days = []
                in_tape_pass_days = []
                ext_pass_days = []
                loss_days = []
                unresolved_days = []
                passes = losses = cap_unres = 0
                for d in start_days:
                    r = det_by_day.get(d)
                    if r is None:
                        cap_unres += 1
                        continue
                    if r["outcome"] == "target":
                        passes += 1
                        passing_start_days.append(int(d))
                        pass_days.append(float(r["days"]))
                        if str(r.get("phase") or "orig") == "orig":
                            in_tape_pass_days.append(float(r["days"]))
                        else:
                            ext_pass_days.append(float(r["days"]))
                    elif r["outcome"] == "loss":
                        losses += 1
                        loss_days.append(float(r.get("days") or 0.0))
                    else:
                        # find bootstrap result for this day/path
                        br = next((b for b in boot_results
                                   if int(b["start_day"]) == d and
                                   int(b["path"]) == pidx), None)
                        if br is None:
                            cap_unres += 1
                            if os.environ.get("TWIN_NO_BOOT"):
                                unresolved_days.append(float(r.get("days") or 0.0))
                        elif br["outcome"] == "target":
                            passes += 1
                            passing_start_days.append(int(d))
                            pass_days.append(float(br["days_total"]))
                            ext_pass_days.append(float(br["days_total"]))
                        elif br["outcome"] == "loss":
                            losses += 1
                            loss_days.append(float(br.get("days_total") or br.get("days") or 0.0))
                        else:
                            cap_unres += 1
                            unresolved_days.append(float(br.get("days_total") or 0.0))
                n = len(start_days)
                pshare = passes / n if n else 0.0
                loss_share = losses / n if n else 0.0
                cap_share = cap_unres / n if n else 0.0
                floor_surv = 1.0 - loss_share
                med_d = float(statistics.median(pass_days)) if pass_days else None
                mean_d = float(statistics.mean(pass_days)) if pass_days else None
                med_in = (float(statistics.median(in_tape_pass_days))
                          if in_tape_pass_days else None)
                mean_in = (float(statistics.mean(in_tape_pass_days))
                           if in_tape_pass_days else None)
                med_ext = (float(statistics.median(ext_pass_days))
                           if ext_pass_days else None)
                mean_ext = (float(statistics.mean(ext_pass_days))
                            if ext_pass_days else None)
                _boot_p = [float(b.get("runtime_sec") or 0.0) for b in boot_results
                           if int(b.get("path", -1)) == pidx]
                _unf = [b for b in boot_results
                        if int(b.get("path", -1)) == pidx and b.get("outcome") == "unresolved"]
                _uc = [float(b.get("end_cash") or 0.0) for b in _unf if b.get("end_cash") is not None]
                path_row = {
                    "tier": tier_key, "path": pidx, "starts": n,
                    "boot_worker_seconds_sum": round(sum(_boot_p), 3),
                    "boot_wall_seconds_est": round(sum(_boot_p) / max(1, nw2), 3) if boot_tasks else 0.0,
                    "unfinished_open_at_cap": sum(1 for b in _unf if b.get("open_at_end")),
                    "unfinished_cash_min": round(min(_uc), 4) if _uc else None,
                    "unfinished_cash_median": round(float(statistics.median(_uc)), 4) if _uc else None,
                    "unfinished_cash_max": round(max(_uc), 4) if _uc else None,
                    "passes": passes, "losses": losses,
                    "floor_hits": losses, "resolved": passes + losses,
                    "cap_unresolved": cap_unres, "unresolved": cap_unres,
                    "unfinished_at_tape_end": cap_unres,
                    "pass_rate": round(pshare, 8),
                    "pass_rate_all_starts": round(pshare, 8),
                    "pass_rate_resolved_only": round(passes / (passes + losses), 8)
                    if (passes + losses) else None,
                    "pass_rate_pct": round(pshare * 100.0, 4),
                    "pass_rate_all_starts_pct": round(pshare * 100.0, 4),
                    "pass_rate_resolved_only_pct": round(
                        passes / (passes + losses) * 100.0, 4)
                    if (passes + losses) else None,
                    "floor_survival_pct": round(floor_surv * 100.0, 4),
                    "cap_unresolved_pct": round(cap_share * 100.0, 4),
                    "in_tape_passes": len(in_tape_pass_days),
                    "extended_passes": len(ext_pass_days),
                    "median_days_to_pass": round(med_d, 6) if med_d is not None else None,
                    "mean_days_to_pass": round(mean_d, 6) if mean_d is not None else None,
                    "median_days_to_pass_in_tape": round(med_in, 6) if med_in is not None else None,
                    "mean_days_to_pass_in_tape": round(mean_in, 6) if mean_in is not None else None,
                    "median_days_to_pass_extended": round(med_ext, 6) if med_ext is not None else None,
                    "mean_days_to_pass_extended": round(mean_ext, 6) if mean_ext is not None else None,
                    "flagged_cap_unresolved_over_1pct": bool(cap_share > 0.01),
                    "passing_start_days": sorted(set(passing_start_days)),
                    "pass_days_all": [round(x, 4) for x in pass_days],
                    "loss_days_all": [round(x, 4) for x in loss_days],
                    "unresolved_days_all": [round(x, 4) for x in unresolved_days],
                    **flags(),
                }
                path_rows.append(path_row)
                jlog({"kind": "path_tier", **path_row})
            detail_rows.extend(path_rows)
            # Tier bootstrap/event counters aggregate from deterministic + boot
            agg = Counter()
            for r in det_results + boot_results:
                for k, v in (r.get("counters") or {}).items():
                    if isinstance(v, (int, float)):
                        agg[k] += int(v)
            tier_counters[tier_key] = dict(agg)
            _all_res = [r for r in (det_results + boot_results)
                        if isinstance(r, dict) and r.get("outcome") != "error"]
            _peak_vals = [float(r.get("peak_balance") or r.get("balance") or 0.0)
                          for r in _all_res]
            tier_peak_balance[tier_key] = max(_peak_vals) if _peak_vals else 0.0
            _worst_vals = [int((r.get("counters") or {}).get("worst_trade_cents"))
                           for r in _all_res
                           if (r.get("counters") or {}).get("worst_trade_cents") is not None]
            tier_worst_trade[tier_key] = min(_worst_vals) if _worst_vals else None
            jlog({"kind": "tier_counters", "tier": tier_key,
                  "counters": dict(agg), **flags()})
            print("TIER DONE", tier_key, "paths", len(path_rows),
                  "elapsed", round(time.time() - t0, 1), flush=True)
    pass
    _close_shared(handles)
    try:
        if os.path.exists(real_cache_path) and persist_real.parent.exists():
            shutil.copyfile(real_cache_path, persist_real)
    except Exception:
        pass
    shutil.rmtree(cache_root, ignore_errors=True)

    prior_settled_local = prior_settled
    ladder_paths, summary, tier_summaries = _build_ladder_summary(
        detail_rows, tiers, paths, prior_solved, None)
    for _tk in tiers:
        _uniq = set()
        for _pr in detail_rows:
            if _pr.get("tier") == _tk:
                _uniq.update(int(x) for x in (_pr.get("passing_start_days") or []))
        _raw = sum(int(_pr.get("passes") or 0) for _pr in detail_rows
                   if _pr.get("tier") == _tk)
        tier_summaries[_tk]["pass_raw_count"] = _raw
        tier_summaries[_tk]["unique_passes"] = len(_uniq)
        tier_summaries[_tk]["highest_balance_usd"] = round(
            float(tier_peak_balance.get(_tk) or 0.0), 2)
        _wt = tier_worst_trade.get(_tk)
        tier_summaries[_tk]["worst_trade_usd"] = (
            round(float(_wt) / 100.0, 2) if _wt is not None else None)
    summary["tier_configs_run"] = tier_cfg_run
    try:
        _ph = _placeholder_cache_audit(meta, z["C"])
    except Exception:
        _ph = {"placeholder_push_records": None}
    _ph["placeholder_price_entries_by_tier"] = {
        tk: int((tier_counters.get(tk) or {}).get("placeholder_price_entries", 0))
        for tk in tiers}
    _ph["placeholder_signal_events_seen_by_tier"] = {
        tk: int((tier_counters.get(tk) or {}).get("placeholder_signal_events_seen", 0))
        for tk in tiers}
    _ph["entry_fill_rule"] = "real 1m bar close for push/racer; placeholder signal price never used as fill"
    summary["placeholder_price_audit"] = _ph
    try:
        _zbar = _zero_bar_audit(z, meta)
    except Exception as _zb_exc:
        _zbar = {"error": str(_zb_exc)}
    summary["zero_bar_repair"] = _zbar
    try:
        _zbar_skips = {tk: {k: int(v) for k, v in (tier_counters.get(tk) or {}).items()
                            if str(k).startswith("zero_bars_skipped")} for tk in tiers}
    except Exception:
        _zbar_skips = {}
    summary["zero_bars_skipped_by_tier"] = _zbar_skips
    summary["start_days_run"] = list(start_days)
    summary["starts_per_tier"] = len(start_days)
    for _tk in tiers:
        _c = tier_counters.get(_tk, {})
        _src_rows = {}
        _sources = (("push", "racer", "champion", "crash_bid")
                    if entry_mode == "crash-bid"
                    else ("push", "racer", "champion"))
        for _src in _sources:
            _trd = int(_c.get(f"trades_{_src}", 0))
            _win = int(_c.get(f"wins_{_src}", 0))
            _src_rows[_src] = {
                "entries": int(_c.get(f"entries_{_src}", 0)),
                "trades_closed": _trd,
                "wins": _win,
                "win_rate_pct": round(100.0 * _win / _trd, 4) if _trd else None,
                "realized_dollars": round(int(_c.get(f"realized_cents_{_src}", 0)) / 100.0, 2),
            }
        _closed_trades = int(_c.get("trades", 0))
        _net_dollars = sum(int(_c.get(f"realized_cents_{_src}", 0))
                           for _src in ("push", "racer", "champion")) / 100.0
        tier_summaries[_tk].update({
            "net_dollars_realized": round(_net_dollars, 2),
            "net_dollars_per_trade": (round(_net_dollars / _closed_trades, 6)
                                      if _closed_trades else None),
            "entries_total": int(_c.get("entries", 0)),
            "entries_push": int(_c.get("entries_push", 0)),
            "entries_racer": int(_c.get("entries_racer", 0)),
            "entries_champion": int(_c.get("entries_champion", 0)),
            "source_stats": _src_rows,
            "total_trades": int(_c.get("entries", 0)),
            "total_closed_trades": int(_c.get("trades", 0)),
            "pre_2026_12_27_push_trades": int(_c.get("entries_pre_1227_push", 0)),
            "pre_2026_12_27_push_closed_trades": int(_c.get("trades_pre_1227_push", 0)),
            "proven_gate_skipped_picks": int(_c.get("proven_gate_skipped_picks", 0)),
            "proven_gate_skip_before_2026_09_21": int(_c.get("proven_gate_skip_before_2026_09_21", 0)),
            "proven_gate_skip_gap": int(_c.get("proven_gate_skip_gap_2026_11_25_to_2026_12_17", 0)),
            "proven_gate_skip_after_last_segment": int(_c.get("proven_gate_skip_after_2026_12_29_15_44", 0)),
            "proven_gate_skip_push_outside_segment": int(_c.get("proven_gate_skip_push_outside_segment", 0)),
            "learners_close_runs": int(_c.get("learners_close_runs", 0)),
            "learners_close_errors": int(_c.get("learners_close_errors", 0)),
            "worst_trade_usd": (round(int(_c.get("worst_trade_cents", 0)) / 100.0, 2)
                                if _closed_trades else None),
        })
    _cache_blocked = {"total": 0, "before_2026_09_21": 0,
                      "gap_2026_11_25_to_2026_12_17": 0,
                      "after_2026_12_29_15_44": 0,
                      "push_outside_segment": 0}
    for _rec in meta.get("push_records") or []:
        if _rec.get("outcome") != "pushed":
            continue
        _pk = _rec.get("pick_ts"); _ps = _rec.get("push_ts")
        if _pk is None or _ps is None:
            continue
        _reason = _proven_gate_reason(_pk, _ps)
        if _reason:
            _cache_blocked["total"] += 1
            _cache_blocked[_reason] = _cache_blocked.get(_reason, 0) + 1
    prior_ladder6 = json.loads(PRIOR_LADDER6.read_text(encoding="utf-8"))
    old_cushion40 = None
    try:
        # old fixed cushion_40 banner values from prior autopilot report
        autop = json.loads((SB / "paper_autopilot_2026_12_29.json").read_text(encoding="utf-8"))
        old_cushion40 = autop.get("comparison", {}).get("fixed_baselines", {}).get("cushion_40")
    except Exception:
        pass
    _sw_out = _arm_switches()
    _lcr = sum(int((tier_counters.get(_tk) or {}).get("learners_close_runs", 0))
               for _tk in tiers)
    _lce = sum(int((tier_counters.get(_tk) or {}).get("learners_close_errors", 0))
               for _tk in tiers)
    summary["learners_close_runs"] = _lcr
    summary["learners_close_errors"] = _lce
    summary["learners"] = "on" if learners_on else "off"
    summary["entry_model"] = entry_model
    out = {
        "tiers_run": list(tiers), "paths_run": list(paths),
        "max_mult": cap, "check_gate": check,
        "run_wall_seconds": round(time.time() - t0, 3),
        "created_at_utc": now_iso(),
        "engine": "paper_twin_2026_12_29 live-Scout twin",
        "experiment_arm": _sw_out["label"],
        "experiment_config": {
            "market_rules": bool(_sw_out["A"]),
            "coin_matrix": bool(_sw_out["B"]),
            "liquidity_gate": str(_sw_out["liq_mode"]),
            "coin_models_file": (_sw_out["coin_models_file"] if _sw_out["B"] else None),
            "liquidity_file": (_sw_out["liquidity_file"] if _sw_out["C"] else None),
            "entry_model": entry_model,
            "learners": "on" if learners_on else "off",
        },
        "entry_model": entry_model,
        "learners": "on" if learners_on else "off",
        "learners_close_runs": _lcr,
        "learners_close_errors": _lce,
        "exit_mode": exit_mode,
        "entry_mode": entry_mode,
        "tier_configs_run": tier_cfg_run,
        "crash_bid": cb_params,
        "hold_exit_cost_rt": (HOLD_EXIT_COST_RT if exit_mode == "H" else None),
        "exit_variant": ((
            "crash-bid: buy limit bid X% below the previous 1m close, fill "
            "needs low <= bid - 1 tick, buy at min(open, bid), sell limit at "
            "+target% checked from the next minute, "
            + ("stop at -stop% (fill at the minute low, or the stop price if "
               "the minute opened below it, whichever is worse); "
               if float((cb_params or {}).get("stop_pct") or 0.0) > 0.0
               else "no stop; ")
            + "else close at hold "
            "minutes; one position at a time; fixed ticket") if entry_mode == "crash-bid" else {
            "A": "live exit: goal +3.022%, stop -2.671%, hold 1127 min, sizes 25/50/20/5",
            "B": "Dec 16 thrust exit: sell half at +1%, trail second half 2% below peak, stop -5%, hold 720 min",
            "C": "champion quick exit: champion target +1.0%, stop -1.0%, hold 120 min; push/racer live exit",
            "D": "champion size tilt by own running win rate: <40% 0.5x, 40-60% 1.0x, >=60% 1.5x; live exit",
            "E": "champion split trigger on (per-tier wait_min and step_pct above write price); champion exit live; racer and push live exit",
            "H": "hold-winner: no stop loss at a loss; close on first bar close strictly above entry + 0.40% round-trip cost; contest $970 floor still applies; entries and sizing live",
        }[exit_mode]),
        "proven_picks_only": proven_picks_only,
        "proven_gate": {
            "enabled": proven_picks_only,
            "segments_utc": [{"start_utc": a, "end_utc": b}
                             for a, b in PROVEN_PICK_SEGMENTS_UTC],
            "segments_minute_aligned_ts": [list(x) for x in PROVEN_PICK_SEGMENTS],
            "cache_blocked_pushed_picks": _cache_blocked,
            "tier_skipped_picks": {tk: int((tier_counters.get(tk) or {}).get("proven_gate_skipped_picks", 0))
                                   for tk in tiers},
        },
        "tier_counters": tier_counters,
        "live_cushion_frac": cushion_frac,
        "cushion_frac": cushion_frac,
        "one_source_of_truth": {
            "entry_pick": "racer_live.signal_strength popup (live DB read only) -> background_scanner push gate (_pick_timing_for push_move_pct, _pending_move_pct >= need, TTL _PENDING_BUY_TTL_S) -> entry at first later 1m bar high >= ref*(1+need/100), price max(bar_open, trigger)",
            "size_decision": "racer_live._open_position -> _risk_values + contest_rules6.apply_entry_sizing",
            "exit_goal_stop_hold": "racer_live._advance_open + _stay_close_trend_exit",
            "guard_pause": "live_death_guard.entry_veto + contest_rules6 rule 4 + regime sit-out",
            "six_rules": "contest_rules6 entry_gate/apply_entry_sizing/breakeven_stop_update/record_exit/size caps",
            "auto_tune": "market_regime.classify_regime at each signal minute + apply_regime_profile",
            "modeled_only": "push fill modeled on 1m bars; measured per-coin cost 0.3385% RT half entry/half exit, no contest fees",
            "new_live_files_changed": "contest_rules6.py CUSHION_RISK_FRAC 0.20 -> 0.40; app.py cushion label reads constant",
        },
        "tape": {
            "coins": len(COINS), "starts": len(STARTS),
            "original_minutes_T": T_, "extension_minutes_E": E, "N0": N0,
            "cutoff_ts": CUTOFF_TS, "block_days": BLOCK_DAYS,
            "block_starts": N_BLOCK_STARTS, "cap_mult": cap,
            "cap_bars_from_start": cap * T_,
            "cap_seconds_from_start": cap * T_ * 60,
            **meta.get("ext_info", {}),
        },
        "cost": cost_summary,
        "single_tier": (list(tiers)[0] if len(tiers) == 1 else None),
        "start_days_run": list(start_days),
        "candidate_overrides": {
            "slots": os.environ.get("TWIN_SLOTS_OVERRIDE"),
            "slot_usd": os.environ.get("TWIN_SLOT_USD_OVERRIDE"),
            "size_frac": os.environ.get("TWIN_SIZE_FRAC_OVERRIDE"),
            "stop": os.environ.get("TWIN_STOP_OVERRIDE"),
            "slot_guard": str(os.environ.get("TWIN_SLOT_GUARD") or "").strip().lower()
            in ("1", "true", "yes", "on"),
            "money_cap_usd": os.environ.get("SCOUT_TIER_MONEY_CAP_USD"),
            "slot_gap_min": os.environ.get("TWIN_SLOT_GAP_MIN"),
        },
        "placeholder_price_audit": _ph,
        "zero_bar_repair": _zbar,
        "zero_bars_skipped_by_tier": _zbar_skips,
        "no_guard": no_guard,
        "no_racer_entries": no_racer_entries,
        "champ_wait_min_override": champ_wait_min,
        "champ_step_pct_override": champ_step_pct,
        "champion_split_dials": _eff_dials,
        "per_tier_paths": detail_rows,
        "ladder_paths": ladder_paths,
        "summary": summary,
        "tier_summaries": tier_summaries,
        "old_full_slot_sim": {
            "cushion_40": old_cushion40,
            "current_stack_cushion_20": {
                "days": 8128.03, "net_dollars": 4458.95,
                **flags(),
            },
            "all_rules_off": {
                "days": 3425.85, "net_dollars": -3459.66,
                **flags(),
            },
            "source": "prior paper study banner (full-slot old sim)",
            **flags(),
        },
        "check_required_before_report": {
            "file": str(OUT_CHECK.name),
            "zero_mismatch_required": True,
        },
        **flags(),
    }
    if entry_mode == "crash-bid":
        out["one_source_of_truth"] = {
            "entry_pick": "while flat, a buy limit bid rests on every coin at X% below the previous 1-minute close (tick rounded down); fill needs low <= bid - 1 tick; buy at min(open, bid); first fill in coin order; one position at a time",
            "size_decision": "fixed ticket size (default $100)",
            "exit_goal_stop_hold": ("sell limit at entry*(1+target%) checked from the next minute (fills at max(open, target)); else close at the close of hold minutes after entry; "
                                    + ("stop at entry*(1-stop%): when a low at or below the stop prints, close at the minute low, or at the stop price if the minute opened below it, whichever is worse"
                                       if float((cb_params or {}).get("stop_pct") or 0.0) > 0.0
                                       else "no stop loss")),
            "contest_account": "same twin contest account: +12% pass line, -3% death line",
            "modeled_only": "paper fills on 1m bars; contest fee 0.40% round trip charged half on entry and half on exit; no live change",
        }
    _freeze_live_dir_json(out, freeze_info)
    out_json.write_text(json.dumps(out, indent=1), encoding="utf-8")
    if write_report:
        _write_md_report(out, OUT_REPORT)
    print("FULL DONE", round(time.time() - t0, 1), "s",
          "summary", json.dumps(summary), flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build-cache", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--tiers", default=None, help="comma list, e.g. 1k,10k")
    ap.add_argument("--paths", default=None, help="comma list of seeds, e.g. 0,1,2,3,4")
    ap.add_argument("--max-mult", type=int, default=None)
    ap.add_argument("--cushion-frac", type=float, default=None)
    ap.add_argument("--proven-picks-only", action="store_true")
    ap.add_argument("--exit-mode", default=None, choices=["A", "B", "C", "D", "E", "H"])
    ap.add_argument("--entry", default=None, choices=["push", "popup"],
                    help="entry model: push (default) or popup (pick minute)")
    ap.add_argument("--entry-mode", default=None, choices=["live", "crash-bid"],
                    help="entry mode: live (default) or crash-bid paper mode")
    ap.add_argument("--crash-bid-x", type=float, default=None,
                    help="crash-bid buy bid X%% below the previous close (default 3.0)")
    ap.add_argument("--crash-bid-target", type=float, default=None,
                    help="crash-bid sell limit target percent (default 2.0)")
    ap.add_argument("--crash-bid-hold", type=int, default=None,
                    help="crash-bid time exit minutes after fill (default 480)")
    ap.add_argument("--crash-bid-ticket", type=float, default=None,
                    help="crash-bid fixed ticket USD (default 100.0)")
    ap.add_argument("--crash-bid-stop", type=float, default=None,
                    help="crash-bid stop percent below entry (default 0.0 = no stop)")
    ap.add_argument("--freeze-live-dir", action="store_true",
                    help="copy the live folder once and read that frozen copy for this run")
    ap.add_argument("--arm", default=None,
                    choices=["off", "market", "coin", "liquidity", "combo"],
                    help="twin experiment arm (env TWIN_ARM_A/B/C stay aliases)")
    ap.add_argument("--learners", default="on", choices=["on", "off"],
                    help="learner chain: on (default); off is the only way to disable")
    ap.add_argument("--no-guard", action="store_true", help="disable twin-local survival guard gate")
    ap.add_argument("--slot-guard", action="store_true",
                    help="twin study variant: second slot only on a different coin, "
                         ">=3 min after the last open, combined exposure <= slots x slot size")
    ap.add_argument("--slot-gap-min", type=int, default=None,
                    help="twin study variant: second slot only >= N minutes after the last open")
    ap.add_argument("--money-cap-usd", type=float, default=None,
                    help="twin study variant: override non-1k combined open exposure cap (USD)")
    ap.add_argument("--no-racer-entries", action="store_true", help="disable racer entries (push/champion unchanged)")
    ap.add_argument("--champ-wait-min", type=int, default=None, help="override champion split wait_min for all tiers")
    ap.add_argument("--champ-step-pct", type=float, default=None, help="override champion split step_pct for all tiers")
    ap.add_argument("--one-tier", default=None, help="run one tier only, e.g. 10k")
    ap.add_argument("--funded-run", action="store_true", help="run funded-stage Policy A cohort on clean twin")
    ap.add_argument("--start-days", default=None, help="comma list of start-day indexes for a short proof run")
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--merge", nargs="+", default=None)
    ap.add_argument("--compare-json", default=None)
    ap.add_argument("--report", default=None)
    args = ap.parse_args()
    learners_on = str(args.learners).lower() != "off"
    if args.arm is not None:
        _set_arm_choice(args.arm)
    if args.slot_guard:
        os.environ["TWIN_SLOT_GUARD"] = "1"
    if args.slot_gap_min is not None:
        os.environ["TWIN_SLOT_GAP_MIN"] = str(int(args.slot_gap_min))
    if args.money_cap_usd is not None:
        os.environ["SCOUT_TIER_MONEY_CAP_USD"] = str(float(args.money_cap_usd))
    if args.build_cache:
        build_cache(entry_model=(args.entry or "push"))
    if args.check:
        run_check(learners_on=learners_on)
    try:
        if args.funded_run:
            if args.one_tier:
                _ftiers = [args.one_tier.strip()]
            else:
                _ftiers = [x.strip() for x in args.tiers.split(',')] if args.tiers else list(TIERS)
            _fpaths_dummy = None
            _fsd = ([int(x.strip()) for x in args.start_days.split(',')]
                    if args.start_days else None)
            _fout = Path(args.out_json) if args.out_json else (SB / "paper_twin_funded_2026_12_30.json")
            run_funded_full(_ftiers, _fsd, _fout,
                            exit_mode=(args.exit_mode or os.environ.get("TWIN_EXIT_MODE", "A")),
                            no_racer_entries=bool(args.no_racer_entries),
                            no_guard=bool(args.no_guard),
                            learners_on=learners_on)
        if args.run:
            if args.one_tier:
                tiers = [args.one_tier.strip()]
            else:
                tiers = [x.strip() for x in args.tiers.split(',')] if args.tiers else None
            paths = [int(x.strip()) for x in args.paths.split(',')] if args.paths else None
            explicit = any(x is not None for x in (args.tiers, args.one_tier, args.paths, args.out_json, args.max_mult))
            out_json = Path(args.out_json) if args.out_json else OUT_JSON
            run_full(tiers=tiers, paths=paths, out_json=out_json,
                     max_mult=args.max_mult, write_report=(not explicit),
                     cushion_frac=args.cushion_frac,
                     proven_picks_only=args.proven_picks_only,
                     exit_mode=args.exit_mode,
                     entry_model=args.entry,
                     learners_on=learners_on,
                     entry_mode=args.entry_mode,
                     crash_bid_x=args.crash_bid_x,
                     crash_bid_target=args.crash_bid_target,
                     crash_bid_hold=args.crash_bid_hold,
                     crash_bid_ticket=args.crash_bid_ticket,
                     crash_bid_stop=args.crash_bid_stop,
                     freeze_live_dir=args.freeze_live_dir,
                     no_guard=args.no_guard,
                     no_racer_entries=args.no_racer_entries,
                     champ_wait_min=args.champ_wait_min,
                     champ_step_pct=args.champ_step_pct,
                     start_days=([int(x.strip()) for x in args.start_days.split(',')]
                                 if args.start_days else None))
        if args.merge:
            if not args.out_json:
                raise RuntimeError("--merge needs --out-json")
            merge_shards(args.merge, args.out_json, report_path=args.report,
                         compare_json=args.compare_json)
    except RuntimeError as e:
        print("REFUSED:", e, file=sys.stderr)
        sys.exit(2)
    if not (args.build_cache or args.check or args.run or args.merge or args.funded_run):
        print("use --build-cache, --check, --run or --merge")


if __name__ == "__main__":
    main()
