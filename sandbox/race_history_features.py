"""Coin-history feature layer for the Scout contest simulator.

Wires the live kraken_scout/coin_history.py code (capacity_usd, response_gate,
load) together with per-coin tape history:
  * own past moves (1h, 4h, 24h returns)
  * usual move size (trailing 7-day median absolute 1h/4h return)
  * spread (spread_table cost used by the racer)
  * hour behaviour (prior-day average return / up-rate for each UTC hour)
  * capacity / fillability (prior 7-day median hourly dollar volume -> live
    coin_history.capacity_usd, and live response_gate at entry time)

Front builder reads only days 0-91.  Back builder reads only the strict unseen
slice Jan 1 - Aug 12 (224 days).  Saves history_cache_front.npz /
history_cache_back.npz, history_thresholds.json and history_hit_table.json.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
LIVE = Path(r"<SCOUT_REPO>")
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]
BASE = {c: c.replace("USD", "") for c in COINS}
BAR_MIN = 15
FORWARD_BARS = 16      # 4 hours
USUAL_WINDOW = 672     # 7 days of 15m bars
USUAL_MIN = 96
CAP_DAYS = 7
_CH = None


def live_coin_history():
    global _CH
    if _CH is None:
        if str(LIVE) not in sys.path:
            sys.path.insert(0, str(LIVE))
        spec = importlib.util.spec_from_file_location(
            "live_kraken_coin_history", LIVE / "coin_history.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CH = mod
    return _CH


def _res15(z, coin, nmin):
    O = z[f"{coin}_O"][:nmin].astype(np.float64)
    H = z[f"{coin}_H"][:nmin].astype(np.float64)
    L = z[f"{coin}_L"][:nmin].astype(np.float64)
    C = z[f"{coin}_C"][:nmin].astype(np.float64)
    V = z[f"{coin}_V"][:nmin].astype(np.float64)
    n = nmin // BAR_MIN
    O15 = O[:n * BAR_MIN].reshape(n, BAR_MIN)[:, 0]
    H15 = H[:n * BAR_MIN].reshape(n, BAR_MIN).max(1)
    L15 = L[:n * BAR_MIN].reshape(n, BAR_MIN).min(1)
    C15 = C[:n * BAR_MIN].reshape(n, BAR_MIN)[:, -1]
    return O15, H15, L15, C15, V, C


def _spread_costs():
    sp = {}
    for path in (LIVE / "spread_table.json", ROOT / "spread_table.json"):
        if path.exists():
            d = json.loads(path.read_text(encoding="utf-8"))
            sp = d.get("pairs", {})
            break
    out = {}
    for c in COINS:
        k = BASE[c]
        ent = sp.get(k) or sp.get(k + "USD") or {}
        pct = float(ent.get("avg_pct", 0.08))
        out[c] = max(1e-5, pct / 100.0)
    return out


def _coin_features(z, coin, nmin, ch, costs):
    O15, H15, L15, C15, V, C1m = _res15(z, coin, nmin)
    n15 = len(C15)
    r15 = np.full(n15, np.nan)
    r15[1:] = C15[1:] / C15[:-1] - 1.0
    ret1h = np.full(n15, np.nan); ret1h[4:] = C15[4:] / C15[:-4] - 1.0
    ret4h = np.full(n15, np.nan); ret4h[16:] = C15[16:] / C15[:-16] - 1.0
    ret24h = np.full(n15, np.nan); ret24h[96:] = C15[96:] / C15[:-96] - 1.0
    usual1h = pd.Series(np.abs(ret1h)).rolling(
        USUAL_WINDOW, min_periods=USUAL_MIN).median().shift(1).to_numpy()
    usual4h = pd.Series(np.abs(ret4h)).rolling(
        USUAL_WINDOW, min_periods=USUAL_MIN).median().shift(1).to_numpy()
    n_days = nmin // 1440
    # Hour behaviour from prior days only.
    hc = C15[:n_days * 96].reshape(n_days, 24, 4)[:, :, -1]
    hflat = hc.reshape(-1)
    hr = np.full(len(hflat), np.nan)
    hr[1:] = hflat[1:] / hflat[:-1] - 1.0
    hr = hr.reshape(n_days, 24)
    hbias = np.zeros((n_days, 24))
    hup = np.full((n_days, 24), 0.5)
    for d in range(1, n_days):
        pr = hr[:d]
        with np.errstate(invalid="ignore"):
            hbias[d] = np.nanmean(pr, axis=0)
            hbias[d] = np.nan_to_num(hbias[d], nan=0.0)
            valid = np.isfinite(pr)
            cnt = valid.sum(axis=0)
            ups = ((pr > 0) & valid).sum(axis=0)
            hup[d] = np.where(cnt > 0, ups / np.maximum(cnt, 1), 0.5)
    hour_bias = np.repeat(hbias, 4, axis=1).reshape(-1)
    hour_up = np.repeat(hup, 4, axis=1).reshape(-1)
    # Capacity history from prior completed days; live capacity_usd formula.
    dollar = (V[:n_days * 1440] * C1m[:n_days * 1440]).reshape(n_days, 24, 60).sum(2)
    daily_med = np.median(dollar, axis=1)
    cap = np.zeros(n_days); cap_days = np.zeros(n_days, dtype=np.int16)
    med_hist = np.zeros(n_days)
    for d in range(n_days):
        lo = max(0, d - CAP_DAYS)
        vals = daily_med[lo:d]
        if len(vals):
            med_hist[d] = float(np.median(vals))
            cap[d] = float(ch.capacity_usd(med_hist[d]))
            cap_days[d] = len(vals)
    capacity = np.repeat(cap, 96)[:n15]
    capacity_days = np.repeat(cap_days, 96)[:n15]
    med_bar = np.repeat(med_hist, 96)[:n15]
    return {
        "ret1h": ret1h, "ret4h": ret4h, "ret24h": ret24h,
        "usual1h": usual1h.to_numpy() if hasattr(usual1h, "to_numpy") else np.asarray(usual1h),
        "usual4h": np.asarray(usual4h),
        "hour_bias": hour_bias, "hour_up": hour_up,
        "spread": np.full(n15, costs[coin]),
        "capacity": capacity, "capacity_days": capacity_days,
        "median_bar_usd": med_bar,
        "close15": C15,
    }


def build(tape, out_prefix, workers=1):
    ch = live_coin_history()
    if tape == "front":
        npz = ROOT / "race_bars.npz"
        nmin = 92 * 1440
    else:
        meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
        npz = ROOT / meta["file"]
        nmin = int(meta["unseen_days"]) * 1440
    z = np.load(npz)
    full_min = len(z["BTCUSD_C"])
    costs = _spread_costs()
    arrays = {}
    meta_feats = {}
    t0 = time.time()
    for c in COINS:
        f = _coin_features(z, c, nmin, ch, costs)
        for k in ("ret1h", "ret4h", "ret24h", "usual1h", "usual4h",
                  "hour_bias", "hour_up", "spread", "capacity",
                  "capacity_days", "median_bar_usd"):
            arrays[f"{c}_{k}"] = f[k].astype(np.float64)
        meta_feats[c] = {
            "spread_frac": costs[c],
            "spread_pct": round(costs[c] * 100, 5),
            "capacity_median_usd_last_seen": round(
                float(np.nanmedian(f["capacity"][(nmin // 15) // 2:])) if len(f["capacity"]) else 0.0, 2),
        }
        print(f"history features {c} done", flush=True)
    # live coin_history current snapshot (read-only)
    live_tbl = ch.load()
    live_now = {}
    for c in COINS:
        rec = (ch.coin(BASE[c], live_tbl) or ch.coin(BASE[c] + "/USD", live_tbl)
               or ch.coin(c, live_tbl) or {})
        live_now[c] = {
            "capacity_usd": rec.get("capacity_usd"),
            "capacity_median_usd": rec.get("capacity_median_usd"),
            "days": rec.get("days"),
            "trend_pct": rec.get("trend_pct"),
            "cost_rt_pct": rec.get("cost_rt_pct"),
            "cost_verdict": rec.get("cost_verdict"),
        }
    meta = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tape": tape, "source_tape": npz.name,
        "read_minutes": nmin, "full_minutes": full_min,
        "bar_minutes": BAR_MIN, "forward_bars": FORWARD_BARS,
        "forward_minutes": FORWARD_BARS * BAR_MIN,
        "usual_window_bars": USUAL_WINDOW, "capacity_days": CAP_DAYS,
        "detector": str(LIVE / "coin_history.py"),
        "live_coin_history_snapshot": live_now,
        "coins": meta_feats,
        "elapsed_s": round(time.time() - t0, 1),
        "read_days_92_122": False,
    }
    np.savez_compressed(ROOT / f"{out_prefix}.npz", **arrays)
    (ROOT / f"{out_prefix}_meta.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out_prefix}.npz in {meta['elapsed_s']}s", flush=True)


def build_thresholds_and_table(front_meta_path=None):
    """Learned thresholds (days 0-61 only) and feature hit-rate table."""
    fz = np.load(ROOT / "history_cache_front.npz")
    fmeta = json.loads((ROOT / "history_cache_front_meta.json").read_text(encoding="utf-8"))
    n15 = fmarker = 92 * 96  # 92 days x 96 fifteen-minute bars
    learn_end = 62 * 96
    windows = {"learned": (0, learn_end), "tune": (learn_end, n15)}
    # Thresholds only from learned 0-61.
    costs = [fmeta["coins"][c]["spread_frac"] for c in COINS]
    spread_cut = float(np.median(costs))
    usual_vals = []
    cap_vals = []
    for c in COINS:
        idx = np.arange(0, learn_end, 4)
        u = fz[f"{c}_usual4h"][idx]
        usual_vals.extend(u[np.isfinite(u)].tolist())
        cv = fz[f"{c}_capacity"][idx]
        cap_vals.extend(cv[np.isfinite(cv)].tolist())
    usual_cut = float(np.median(usual_vals)) if usual_vals else 0.0
    cap_cut = float(np.median(cap_vals)) if cap_vals else 0.0
    thresholds = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_window": "front learned days 0-61 only",
        "spread_cut_frac": round(spread_cut, 8),
        "usual4h_cut": round(usual_cut, 8),
        "capacity_cut_usd": round(cap_cut, 2),
        "hour_bias_cut": 0.0,
        "hour_up_cut": 0.5,
        "capacity_order_1k": 1000.0,
    }
    (ROOT / "history_thresholds.json").write_text(
        json.dumps(thresholds, indent=2) + "\n", encoding="utf-8")

    rows = []
    def add_row(window, coin, feature, direction, fwd, ok):
        if not ok or not np.isfinite(fwd):
            return
        signed = direction * fwd
        rows.append((window, coin, feature, direction, signed > 0, signed))

    for c in COINS:
        R = {k: fz[f"{c}_{k}"] for k in
             ("ret1h", "ret4h", "ret24h", "usual1h", "usual4h",
              "hour_bias", "hour_up", "spread", "capacity", "capacity_days")}
        C15 = fz[f"{c}_close15"] if f"{c}_close15" in fz.files else None
        # close15 is not stored in npz currently; derive from tape npz instead
        if C15 is None:
            z = np.load(ROOT / "race_bars.npz")
            arr = z[f"{c}_C"][:n15 * 15].astype(np.float64)
            C15 = arr.reshape(n15, 15)[:, -1]
        for wname, (a, b) in windows.items():
            for i in range(max(a, 97), b - FORWARD_BARS):
                if (i + 1) % 4 != 0:
                    continue  # hourly sample
                fwd = C15[i + FORWARD_BARS] / C15[i] - 1.0
                r1 = R["ret1h"][i]; r4 = R["ret4h"][i]
                u4 = R["usual4h"][i]; hb = R["hour_bias"][i]
                hu = R["hour_up"][i]; sp = R["spread"][i]
                cap = R["capacity"][i]; cd = R["capacity_days"][i]
                if not np.isfinite(r4) or not np.isfinite(u4) or not np.isfinite(hb):
                    continue
                # own past moves
                if np.isfinite(r1) and r1 > 0:
                    add_row(wname, c, "own_move_1h_up", 1, fwd, True)
                add_row(wname, c, "own_move_4h_up" if r4 > 0 else "own_move_4h_down",
                        1 if r4 > 0 else -1, fwd, r4 != 0)
                # usual move size buckets + momentum direction
                ub = "usual_size_low" if u4 <= usual_cut else "usual_size_high"
                add_row(wname, c, ub, 1 if r4 > 0 else -1, fwd, r4 != 0)
                # spread buckets + momentum direction
                sb = "spread_low" if sp <= spread_cut else "spread_high"
                add_row(wname, c, sb, 1 if r4 > 0 else -1, fwd, r4 != 0)
                # hour behaviour (direction is the prior-day hour bias sign)
                if hb != 0:
                    add_row(wname, c, "hour_bias_pos" if hb > 0 else "hour_bias_neg",
                            1 if hb > 0 else -1, fwd, True)
                add_row(wname, c, "hour_up_high" if hu >= 0.5 else "hour_up_low",
                        1, fwd, hu > 0)
                # capacity feature using live capacity formula
                add_row(wname, c, "capacity_pass_1000" if cap >= 1000 else "capacity_fail_1000",
                        1 if r4 > 0 else -1, fwd, r4 != 0 and cd >= 2)
                # combo long only
                ok_combo = (r4 > 0 and r4 >= 1.5 * u4 and hb > 0 and
                            sp <= spread_cut and cap >= 1000 and cd >= 2)
                add_row(wname, c, "combo_long", 1, fwd, ok_combo)

    def agg(sub):
        if not sub:
            return {"occurrences": 0, "hit_rate": None, "avg_move_after_pct": None}
        hits = sum(1 for x in sub if x[4])
        avg = sum(float(x[5]) for x in sub) / len(sub) * 100.0
        return {"occurrences": len(sub), "hit_rate": round(hits / len(sub), 4),
                "avg_move_after_pct": round(avg, 4)}

    out = {"meta": {"created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "windows": {"learned": "days 0-61", "tune": "days 62-91"},
                    "forward": "4h after hourly sample",
                    "read_days_92_122": False},
           "thresholds": thresholds, "by_feature": {}, "by_coin": {}}
    for w in windows:
        out["by_feature"][w] = {}
        feats = sorted({r[2] for r in rows if r[0] == w})
        for f in feats:
            out["by_feature"][w][f] = agg([r for r in rows if r[0] == w and r[2] == f])
        out["by_coin"][w] = {}
        for c in COINS:
            out["by_coin"][w][c] = {}
            for f in feats:
                out["by_coin"][w][c][f] = agg(
                    [r for r in rows if r[0] == w and r[1] == c and r[2] == f])
    (ROOT / "history_hit_table.json").write_text(
        json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print("wrote history_thresholds.json and history_hit_table.json", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", choices=("front", "back", "both", "table"), default="front")
    a = ap.parse_args()
    if a.tape in ("front", "both"):
        build("front", "history_cache_front")
    if a.tape in ("back", "both"):
        build("back", "history_cache_back")
    if a.tape in ("table", "front", "both"):
        if (ROOT / "history_cache_front.npz").exists() and a.tape in ("table", "both"):
            build_thresholds_and_table()
        elif a.tape == "front" and (ROOT / "history_cache_front.npz").exists():
            build_thresholds_and_table()


if __name__ == "__main__":
    main()
