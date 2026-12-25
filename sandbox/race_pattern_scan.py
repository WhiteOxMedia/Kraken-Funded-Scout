"""Scan the live kraken_scout/patterns.py detector into contest features.

Uses 15-minute bars, sampled once per hour, with the live detector lookback of
50 candles.  Front scan reads only days 0-91 (the holdout slice is cut before
any scan).  Back scan reads only the strict unseen Jan 1 - Aug 12 slice.

Outputs:
  pattern_events_front.json / pattern_events_back.json
  pattern_cache_front.npz / pattern_cache_back.npz
    per-coin bool masks pat_bull / pat_bear at 1-minute resolution
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
LIVE = Path(r"<SCOUT_REPO>")
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]
LOOKBACK = 50          # live detector default lookback_candles
BAR_MIN = 15
SAMPLE_EVERY = 4       # one sample per hour (4 x 15m bars)
FORWARD_MIN = 240      # 4 hours after the sampled pattern close
_PAT = None


def _get_pat():
    global _PAT
    if _PAT is None:
        if str(LIVE) not in sys.path:
            sys.path.insert(0, str(LIVE))
        spec = importlib.util.spec_from_file_location("live_kraken_patterns",
                                                       LIVE / "patterns.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _PAT = mod
    return _PAT


def _res15(z, coin, nmin):
    O = z[f"{coin}_O"][:nmin].astype(np.float64)
    H = z[f"{coin}_H"][:nmin].astype(np.float64)
    L = z[f"{coin}_L"][:nmin].astype(np.float64)
    C = z[f"{coin}_C"][:nmin].astype(np.float64)
    n = nmin // BAR_MIN
    O15 = O[:n * BAR_MIN].reshape(n, BAR_MIN)[:, 0]
    H15 = H[:n * BAR_MIN].reshape(n, BAR_MIN).max(1)
    L15 = L[:n * BAR_MIN].reshape(n, BAR_MIN).min(1)
    C15 = C[:n * BAR_MIN].reshape(n, BAR_MIN)[:, -1]
    return O15, H15, L15, C15


def _detections(pat, df, close_now):
    """Map (pattern_key -> (direction, confidence)) using live output."""
    r = pat.detect_all_patterns(df, lookback=LOOKBACK)
    out = {}

    def add(name, direction, conf):
        prev = out.get(name)
        c = float(conf) if conf is not None else 50.0
        if prev is None or c > prev[1]:
            out[name] = (int(direction), c)

    for key, dirn in (("double_bottom", 1), ("double_top", -1),
                      ("head_and_shoulders", -1),
                      ("inverse_head_and_shoulders", 1)):
        v = r.get(key)
        if v:
            add(key, dirn, v.get("confidence", 50.0))
    # Candlestick patterns: use the latest candle only (ignore stale earlier
    # candles that the live detector still reports from its 5-candle window).
    for c in (r.get("candlestick_patterns") or []):
        ci = int(c.get("candle_index", -1))
        if ci != 4:
            continue
        t = c.get("type")
        dirn = 1 if t == "bullish" else (-1 if t == "bearish" else 0)
        add(str(c.get("pattern")), dirn, c.get("confidence", 50.0))
    tr = r.get("trend") or {}
    tn = tr.get("trend")
    if tn == "uptrend":
        add("uptrend", 1, tr.get("strength", 50.0))
    elif tn == "downtrend":
        add("downtrend", -1, tr.get("strength", 50.0))
    elif tn == "sideways":
        add("sideways", 0, tr.get("strength", 0.0))
    sr = r.get("support_resistance") or {}
    sup = sr.get("nearest_support")
    res = sr.get("nearest_resistance")
    if sup is not None and close_now > 0:
        dist = (close_now - float(sup)) / float(sup)
        if -0.002 <= dist <= 0.015:
            add("at_support", 1, max(0.0, 100.0 * (1.0 - abs(dist) / 0.015)))
    if res is not None and close_now > 0:
        dist = (float(res) - close_now) / float(res)
        if -0.002 <= dist <= 0.015:
            add("at_resistance", -1, max(0.0, 100.0 * (1.0 - abs(dist) / 0.015)))
    ob = r.get("overall_bias")
    if ob == "bullish":
        add("overall_bias_bullish", 1, 50.0)
    elif ob == "bearish":
        add("overall_bias_bearish", -1, 50.0)
    return out


def scan_coin(coin, O15, H15, L15, C15, sample_idx, lookback=LOOKBACK):
    pat = _get_pat()
    active = {}
    events = []
    last_t = None

    def close_episode(key, end_t):
        ep = active.pop(key)
        n = max(1, int((end_t - ep["t"]) / 60))
        events.append({
            "t": int(ep["t"]), "end_t": int(end_t), "dur_min": int(end_t - ep["t"]),
            "pattern": ep["pattern"], "direction": int(ep["direction"]),
            "confidence": round(float(ep["confidence"]), 2),
            "bar_idx": int(ep["bar_idx"]),
            "last_close": float(ep["last_close"]),
        })

    for idx in sample_idx:
        if idx < lookback - 1 or idx >= len(C15):
            continue
        t = int((idx + 1) * BAR_MIN)
        last_t = t
        df = pd.DataFrame({
            "open": O15[idx - lookback + 1:idx + 1],
            "high": H15[idx - lookback + 1:idx + 1],
            "low": L15[idx - lookback + 1:idx + 1],
            "close": C15[idx - lookback + 1:idx + 1],
        })
        dets = _detections(pat, df, float(C15[idx]))
        for key, (direction, conf) in dets.items():
            if key in active:
                active[key]["last_t"] = t
                active[key]["confidence"] = max(active[key]["confidence"], conf)
                active[key]["last_close"] = float(C15[idx])
            else:
                active[key] = {
                    "t": t, "last_t": t, "pattern": key,
                    "direction": direction, "confidence": conf,
                    "bar_idx": int(idx), "last_close": float(C15[idx]),
                }
        for key in list(active):
            if active[key]["last_t"] != t:
                close_episode(key, t)
    # Close still-active episodes at the next hour boundary after last sample.
    end_active = (last_t + 60) if last_t is not None else 0
    for key in list(active):
        close_episode(key, end_active)
    events.sort(key=lambda e: (e["t"], e["pattern"]))
    return coin, events


def build(tape, out_prefix, workers=6):
    if tape == "front":
        npz = ROOT / "race_bars.npz"
        nmin = 92 * 1440
    else:
        meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
        npz = ROOT / meta["file"]
        nmin = int(meta["unseen_days"]) * 1440
    z = np.load(npz)
    full_min = len(z["BTCUSD_C"])
    jobs = []
    for coin in COINS:
        O15, H15, L15, C15 = _res15(z, coin, nmin)
        start = 51  # first hourly close with >= 50 15m bars
        sample_idx = list(range(start, len(C15), SAMPLE_EVERY))
        jobs.append((coin, O15, H15, L15, C15, sample_idx))
    t0 = time.time()
    events = {c: [] for c in COINS}
    if workers <= 1:
        for coin, *args in jobs:
            c, ev = scan_coin(coin, *args)
            events[c] = ev
            print(f"scanned {c}: {len(ev)} episodes", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(scan_coin, *j) for j in jobs]
            for f in as_completed(futs):
                c, ev = f.result()
                events[c] = ev
                print(f"scanned {c}: {len(ev)} episodes", flush=True)
    # per-minute veto masks over the entire tape length
    masks = {}
    for c in COINS:
        bull = np.zeros(full_min, dtype=bool)
        bear = np.zeros(full_min, dtype=bool)
        for e in events[c]:
            a = max(0, min(int(e["t"]), full_min))
            b = max(0, min(int(e["end_t"]), full_min))
            if b <= a:
                continue
            if e["direction"] > 0:
                bull[a:b] = True
            elif e["direction"] < 0:
                bear[a:b] = True
        masks[f"{c}_pat_bull"] = bull
        masks[f"{c}_pat_bear"] = bear
    meta = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tape": tape,
        "source_tape": npz.name,
        "read_minutes": nmin,
        "full_minutes": full_min,
        "bar_minutes": BAR_MIN,
        "sample_every_bars": SAMPLE_EVERY,
        "sample_every_minutes": BAR_MIN * SAMPLE_EVERY,
        "lookback_bars": LOOKBACK,
        "lookback_minutes": LOOKBACK * BAR_MIN,
        "forward_minutes": FORWARD_MIN,
        "detector": str(LIVE / "patterns.py"),
        "counts": {c: len(events[c]) for c in COINS},
        "elapsed_s": round(time.time() - t0, 1),
        "read_days_92_122": False,
    }
    (ROOT / f"{out_prefix}_events.json").write_text(
        json.dumps({"meta": meta, "events": events}, indent=2) + "\n",
        encoding="utf-8")
    np.savez_compressed(ROOT / f"{out_prefix}.npz", **masks)
    print(f"wrote {out_prefix}_events.json and {out_prefix}.npz in {meta['elapsed_s']}s",
          flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", choices=("front", "back"), default="front")
    ap.add_argument("--out", default=None)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    prefix = a.out or ("pattern_front" if a.tape == "front"
                       else "pattern_back")
    build(a.tape, prefix, a.workers)


if __name__ == "__main__":
    main()
