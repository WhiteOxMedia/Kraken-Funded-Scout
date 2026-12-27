"""Collect fresh holdout bars after 2026-12-20 for the 13 contest coins.

Source (read-only): kraken_scout/ohlcv_cache.db table ohlcv1m.
Output:
  race_bars_holdout_2026_12_21.npz  (117 keys, same layout as race_bars.npz)
  race_tape_holdout_2026_12_21.json (meta, days saved, start-day count)
  holdout_fresh_freeze.json         (frozen once, before the first tape write)

Rules:
- The tape starts 2026-12-21 00:00 UTC, right after the old tape ends
  (2026-12-20 23:59 UTC). The old tape and old holdout files are not touched.
- Only closed 1-minute bars are saved: last closed minute = floor(now/60)*60 - 60.
- Missing minutes are flat at the last close, volume 0, OK False.
- N/BV/SV come from ohlcv1m_gap_2026_09_20.db where present, else 0
  (the live ohlcv_cache.db has no trade count or buy/sell volume columns).
- The active setting is frozen once. Do not score until 31 start days.
- Loop mode (--loop) keeps adding new days as bars arrive.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
LIVE_DB = ROOT.parent / "kraken_scout" / "ohlcv_cache.db"
GAP_DB = ROOT / "ohlcv1m_gap_2026_09_20.db"
SANDBOX_CFG = ROOT / "racer_config.json"
LIVE_CFG = ROOT.parent / "kraken_scout" / "racer_config.json"

TAPE = ROOT / "race_bars_holdout_2026_12_21.npz"
META = ROOT / "race_tape_holdout_2026_12_21.json"
FREEZE = ROOT / "holdout_fresh_freeze.json"
HEARTBEAT = ROOT / "holdout_collector.hb"
PIDFILE = ROOT / "holdout_collector.pid"

T0 = int(datetime(2026, 12, 21, tzinfo=timezone.utc).timestamp())  # 1797811200
MIN_START_DAYS = 31
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]


def iso(ts):
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def setting_sha(setting):
    raw = json.dumps(setting, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def write_json_atomic(path, doc):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {} if default is None else default


def ensure_freeze():
    """Freeze the current active setting once, before the first tape write."""
    if FREEZE.exists():
        doc = read_json(FREEZE, {})
        if doc.get("format") != "scout_fresh_holdout_freeze_v1":
            raise RuntimeError("holdout_fresh_freeze.json has an unexpected format")
        sha = setting_sha(doc.get("setting") or {})
        if doc.get("setting_sha256") and sha != doc["setting_sha256"]:
            raise RuntimeError("holdout_fresh_freeze.json setting hash mismatch")
        return doc, False
    cfg = read_json(SANDBOX_CFG, {})
    setting = cfg.get("active_setting") or {}
    if not setting:
        raise RuntimeError("no active_setting in racer_config.json")
    sha = setting_sha(setting)
    live = read_json(LIVE_CFG, {})
    live_setting = live.get("active_setting") or {}
    doc = {
        "format": "scout_fresh_holdout_freeze_v1",
        "frozen_at": now_iso(),
        "frozen_by": "collect_fresh_holdout.py",
        "holdout_tape": TAPE.name,
        "holdout_t0": T0,
        "holdout_t0_iso": iso(T0),
        "holdout_start": "2026-12-21 00:00 UTC (after old tape day 2026-12-20 23:59 UTC)",
        "min_start_days": MIN_START_DAYS,
        "setting": setting,
        "setting_sha256": sha,
        "live_setting": live_setting,
        "live_setting_sha256": setting_sha(live_setting) if live_setting else None,
        "live_setting_matches": bool(live_setting) and setting_sha(live_setting) == sha,
        "scored": False,
        "rule": "Do not score this holdout until the fresh tape has 31 start days.",
    }
    write_json_atomic(FREEZE, doc)
    return doc, True


def _query_side_db(db_path, end_excl):
    """Return {pair: rows} of N/BV/SV from the gap DB, if it is readable."""
    out = {}
    if not Path(db_path).exists():
        return out
    try:
        con = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True)
        for p in COINS:
            try:
                rows = con.execute(
                    "SELECT ts, trade_count, buy_volume, sell_volume FROM ohlcv1m "
                    "WHERE pair=? AND ts>=? AND ts<? ORDER BY ts",
                    (p, T0, end_excl)).fetchall()
            except sqlite3.Error:
                rows = []
            if rows:
                out[p] = rows
        con.close()
    except sqlite3.Error:
        return {}
    return out


def build_arrays(now=None):
    """Read all closed bars from T0 to now and build the dense tape arrays."""
    now = now or datetime.now(timezone.utc)
    last_closed = (int(now.timestamp()) // 60) * 60 - 60
    if last_closed < T0:
        raise RuntimeError("no closed bar after 2026-12-21 00:00 UTC yet")
    end_excl = last_closed + 60
    T = int((end_excl - T0) // 60)
    if not LIVE_DB.exists():
        raise RuntimeError(f"live db missing: {LIVE_DB}")
    side = _query_side_db(GAP_DB, end_excl)
    con = sqlite3.connect(f"file:{LIVE_DB.as_posix()}?mode=ro", uri=True)
    con.execute("PRAGMA busy_timeout=3000")
    out = {}
    coverage = {}
    for p in COINS:
        rows = con.execute(
            "SELECT ts, open, high, low, close, volume FROM ohlcv1m "
            "WHERE pair=? AND ts>=? AND ts<? ORDER BY ts",
            (p, T0, end_excl)).fetchall()
        if not rows:
            con.close()
            raise RuntimeError(f"{p}: no bars in fresh holdout window")
        a = np.asarray(rows, dtype=np.float64)
        idx = ((a[:, 0].astype(np.int64) - T0) // 60).astype(np.int64)
        ok = (idx >= 0) & (idx < T)
        a, idx = a[ok], idx[ok]
        if not len(a):
            con.close()
            raise RuntimeError(f"{p}: no bars inside the fresh holdout grid")
        o = np.full(T, np.nan); h = np.full(T, np.nan)
        l = np.full(T, np.nan); c = np.full(T, np.nan)
        v = np.zeros(T); n = np.zeros(T); bv = np.zeros(T); sv = np.zeros(T)
        o[idx] = a[:, 1]; h[idx] = a[:, 2]; l[idx] = a[:, 3]
        c[idx] = a[:, 4]; v[idx] = a[:, 5]
        srows = side.get(p) or []
        if srows:
            s = np.asarray(srows, dtype=np.float64)
            sidx = ((s[:, 0].astype(np.int64) - T0) // 60).astype(np.int64)
            sok = (sidx >= 0) & (sidx < T)
            s, sidx = s[sok], sidx[sok]
            n[sidx] = s[:, 1]; bv[sidx] = s[:, 2]; sv[sidx] = s[:, 3]
        valid = ~np.isnan(c)
        last = np.where(valid, np.arange(T), 0)
        np.maximum.accumulate(last, out=last)
        first_valid = int(np.argmax(valid))
        for arr in (o, h, l, c):
            filled = arr[last].copy()
            if first_valid > 0:
                filled[:first_valid] = arr[first_valid]
            arr[:] = filled
        c[valid] = a[:, 4]
        out[f"{p}_O"] = o.astype(np.float32)
        out[f"{p}_H"] = h.astype(np.float32)
        out[f"{p}_L"] = l.astype(np.float32)
        out[f"{p}_C"] = c.astype(np.float32)
        out[f"{p}_V"] = v.astype(np.float32)
        out[f"{p}_N"] = n.astype(np.float32)
        out[f"{p}_BV"] = bv.astype(np.float32)
        out[f"{p}_SV"] = sv.astype(np.float32)
        out[f"{p}_OK"] = valid
        fi = int(np.argmax(valid))
        li = int(T - 1 - np.argmax(valid[::-1]))
        coverage[p] = {
            "bars": int(valid.sum()),
            "missing_minutes": int(T - int(valid.sum())),
            "first_utc": iso(T0 + fi * 60),
            "last_utc": iso(T0 + li * 60),
            "first_ts": T0 + fi * 60,
            "last_ts": T0 + li * 60,
        }
    con.close()
    return out, coverage, T, end_excl, last_closed


def collect_once(force=False):
    """Add all new closed minutes to the holdout tape. Returns meta summary."""
    freeze, created = ensure_freeze()
    tmp = TAPE.with_name(TAPE.stem + ".tmp.npz")
    now = datetime.now(timezone.utc)
    old = read_json(META, {})
    if (not force and TAPE.exists() and old.get("minutes")
            and old.get("t0") == T0):
        last_closed = (int(now.timestamp()) // 60) * 60 - 60
        end_excl = last_closed + 60
        if int(old.get("end") or 0) == end_excl:
            meta = dict(old)
            meta["checked_at"] = now.isoformat()
            write_json_atomic(META, meta)
            _heartbeat(meta)
            return meta, created
    arrays, coverage, T, end_excl, last_closed = build_arrays(now)
    np.savez(tmp, **arrays)
    os.replace(tmp, TAPE)
    start_days = int(T // 1440)
    meta = {
        "format": "scout_fresh_holdout_tape_v1",
        "file": TAPE.name,
        "source": "kraken_scout/ohlcv_cache.db table ohlcv1m (read-only)",
        "side_source": "ohlcv1m_gap_2026_09_20.db for N/BV/SV where present; else 0",
        "method": ("closed 1m bars; dense grid from 2026-12-21 00:00 UTC; "
                   "missing minutes flat-filled with prior close, volume 0, OK false"),
        "t0": T0,
        "t0_iso": iso(T0),
        "end": int(end_excl),
        "end_iso": iso(end_excl),
        "last_bar_utc": iso(last_closed),
        "minutes": int(T),
        "days_saved": round(T / 1440.0, 4),
        "start_days": start_days,
        "min_start_days": MIN_START_DAYS,
        "start_days_remaining": max(0, MIN_START_DAYS - start_days),
        "score_ready": bool(start_days >= MIN_START_DAYS),
        "scored": False,
        "scoring_rule": ("Do not score this holdout until it has 31 start days. "
                         "The old holdout gate is failed and stays blocked."),
        "freeze_file": FREEZE.name,
        "frozen_at": freeze.get("frozen_at"),
        "frozen_setting_sha256": freeze.get("setting_sha256"),
        "coins": list(COINS),
        "coin_count": len(COINS),
        "keys": len(arrays),
        "bars_source_note": ("Live ohlcv_cache.db covers 2026-12-21 00:00 UTC to now; "
                             "old sandbox.db ends 2026-12-20 23:59 UTC and is not read."),
        "coverage": coverage,
        "updated_at": now.isoformat(),
        "checked_at": now.isoformat(),
    }
    write_json_atomic(META, meta)
    _heartbeat(meta)
    return meta, created


def _heartbeat(meta):
    try:
        HEARTBEAT.write_text(json.dumps({
            "at": now_iso(), "pid": os.getpid(),
            "days_saved": meta.get("days_saved"),
            "start_days": meta.get("start_days"),
            "minutes": meta.get("minutes"),
            "end": meta.get("end"),
        }) + "\n", encoding="utf-8")
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--interval", type=int, default=300)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    PIDFILE.write_text(str(os.getpid()) + "\n", encoding="utf-8")
    while True:
        try:
            meta, created = collect_once(force=a.force)
            print(f"{now_iso()} holdout collector pid={os.getpid()} "
                  f"freeze_new={created} minutes={meta.get('minutes')} "
                  f"days_saved={meta.get('days_saved')} "
                  f"start_days={meta.get('start_days')}/31 "
                  f"last_bar={meta.get('last_bar_utc')} tape={TAPE.name}",
                  flush=True)
        except Exception as exc:
            print(f"{now_iso()} holdout collector error: {exc!r}", flush=True)
        if not a.loop:
            break
        time.sleep(max(30, int(a.interval)))


if __name__ == "__main__":
    main()
