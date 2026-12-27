"""Pair-correlation and lead-lag table for the 13 contest coins.

Reads only the allowed front-tape window: days 0-91 (learned 0-61, tune
62-91).  Days 92-122 are sliced away immediately after loading and are never
measured or used here.

Outputs:
  pair_table.json  - full pair table (per window, per hour) and lead/lag table
  pair_report.txt  - short human-readable summary

Run: python race_pair_table.py
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]
SHORT = {c: c.replace("USD", "") for c in COINS}
DAY = 1440
LEARN_END = 62 * DAY
TUNE_END = 92 * DAY
WINDOWS = {
    "learned": (0, LEARN_END),
    "tune": (LEARN_END, TUNE_END),
    "all_allowed": (0, TUNE_END),
}
WATCH_LOOKBACK = 24       # active thrust watch: 24 minutes
WATCH_MOVE = 0.025        # active thrust watch: +2.5% (and -2.5% mirror)
LAG_RANGE = 15            # minutes, +/-; 1-minute tape resolution
FOLLOW_H = 30             # minutes after entry at the measured lag
MIN_EVENTS = 5


def _pair_key(a: str, b: str) -> str:
    return f"{SHORT[a]}|{SHORT[b]}"


def _corr(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    n = int(m.sum())
    if n < 30:
        return None, n
    xx = x[m]; yy = y[m]
    sx = float(xx.std()); sy = float(yy.std())
    if sx <= 0 or sy <= 0:
        return None, n
    return float(np.corrcoef(xx, yy)[0, 1]), n


def _move_stats(a, b):
    """Same-direction / opposite-direction frequency of nonzero returns."""
    m = np.isfinite(a) & np.isfinite(b)
    a = a[m]; b = b[m]
    nz = (a != 0.0) & (b != 0.0)
    n = int(nz.sum())
    if n == 0:
        return dict(n=0, together_pct=None, opposite_pct=None)
    aa = a[nz]; bb = b[nz]
    together = ((aa > 0) & (bb > 0)) | ((aa < 0) & (bb < 0))
    opposite = ((aa > 0) & (bb < 0)) | ((aa < 0) & (bb > 0))
    return dict(
        n=n,
        together_pct=round(float(together.mean()) * 100.0, 2),
        opposite_pct=round(float(opposite.mean()) * 100.0, 2),
    )


def _watch_events(close: np.ndarray, open_: np.ndarray):
    n = len(close)
    r = np.full(n, np.nan)
    r[WATCH_LOOKBACK:] = close[WATCH_LOOKBACK:] / close[:-WATCH_LOOKBACK] - 1.0
    up = np.where(np.isfinite(r) & (r >= WATCH_MOVE) & (close > open_))[0]
    dn = np.where(np.isfinite(r) & (r <= -WATCH_MOVE) & (close < open_))[0]
    return {"up": up, "down": dn}


def _follow_stats(leader_idx, follower_close, ws, we, lag, relation, direction):
    """Event follow stats for a leader watch event direction (+1 up, -1 down).

    Entry is at the close `lag` minutes after the leader event bar; follow
    return is measured over FOLLOW_H minutes from that entry close.
    """
    if len(leader_idx) == 0:
        return dict(events=0, follow_hit_rate=None, avg_follow_size_pct=None)
    nclose = len(follower_close)
    idx = leader_idx
    keep = (idx >= ws) & (idx + lag + FOLLOW_H < min(we, nclose))
    idx = idx[keep]
    if len(idx) == 0:
        return dict(events=0, follow_hit_rate=None, avg_follow_size_pct=None)
    j = idx + lag
    c0 = follower_close[j]
    c1 = follower_close[j + FOLLOW_H]
    ok = np.isfinite(c0) & np.isfinite(c1) & (c0 > 0)
    idx = idx[ok]; j = j[ok]; c0 = c0[ok]; c1 = c1[ok]
    if len(idx) == 0:
        return dict(events=0, follow_hit_rate=None, avg_follow_size_pct=None)
    ret = c1 / c0 - 1.0
    pred_dir = relation * direction  # expected follower move sign
    signed = pred_dir * ret
    return dict(
        events=int(len(signed)),
        follow_hit_rate=round(float((signed > 0).mean()), 4),
        avg_follow_size_pct=round(float(signed.mean()) * 100.0, 4),
        follower_direction="up" if pred_dir > 0 else "down",
    )


def _cross_corr_peak(rA, rB, sgn, lags=range(-LAG_RANGE, LAG_RANGE + 1)):
    """Best signed cross-correlation lag (minutes). Positive = A leads B."""
    n = len(rA)
    best = (-2.0, 0, None, 0)
    vals = {}
    for k in lags:
        if k >= 0:
            x = rA[:n - k] if k else rA
            y = rB[k:] if k else rB
        else:
            x = rA[-k:]
            y = rB[:n + k]
        c, nn = _corr(x, y)
        if c is None:
            continue
        sc = sgn * c
        vals[k] = round(c, 4)
        if sc > best[0] + 1e-12 or (abs(sc - best[0]) <= 1e-12 and abs(k) < abs(best[1])):
            best = (sc, k, c, nn)
    return dict(signed_corr=round(best[0], 4) if best[0] > -2 else None,
                best_lag_min=int(best[1]),
                corr_at_best=round(best[2], 4) if best[2] is not None else None,
                n_at_best=int(best[3]),
                corr_by_lag=vals)


def main():
    t0 = time.time()
    z = np.load(ROOT / "race_bars.npz")
    n = TUNE_END  # slice away days 92-122 before any calculation
    close = {c: z[f"{c}_C"][:n].astype(np.float64) for c in COINS}
    open_ = {c: z[f"{c}_O"][:n].astype(np.float64) for c in COINS}
    ok = {c: z[f"{c}_OK"][:n].astype(bool) for c in COINS}
    rets = {}
    for c in COINS:
        r = np.full(n, np.nan)
        r[1:] = close[c][1:] / close[c][:-1] - 1.0
        good = np.isfinite(r)
        good &= ok[c]
        good[1:] &= ok[c][:-1]
        good &= close[c] > 0
        r[~good] = np.nan
        rets[c] = r
    events = {c: _watch_events(close[c], open_[c]) for c in COINS}

    pairs = [(COINS[i], COINS[j]) for i in range(len(COINS))
             for j in range(i + 1, len(COINS))]

    out = {
        "meta": {
            "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "source": "race_bars.npz",
            "read_days_92_122": False,
            "allowed_minutes": n,
            "resolution_min": 1,
            "lag_resolution_sec": 60,
            "watch_rule": "active thrust 24m +2.5% (mirror -2.5% for opposite pairs)",
            "follow_horizon_min": FOLLOW_H,
            "windows": {
                "learned": {"days": [0, 61], "minutes": [0, LEARN_END]},
                "tune": {"days": [62, 91], "minutes": [LEARN_END, TUNE_END]},
                "all_allowed": {"days": [0, 91], "minutes": [0, TUNE_END]},
            },
        },
        "windows": {},
        "lead_lag": {},
        "summary": {},
    }

    # Pair correlation table: per window and per UTC hour.
    for wname, (ws, we) in WINDOWS.items():
        print(f"pair table {wname} ...", flush=True)
        wdata = {}
        rw = {c: rets[c][ws:we] for c in COINS}
        minutes = np.arange(we - ws) + ws
        hours = ((minutes // 60) % 24).astype(int)
        hour_masks = {h: hours == h for h in range(24)}
        for a, b in pairs:
            key = _pair_key(a, b)
            corr, nn = _corr(rw[a], rw[b])
            mv = _move_stats(rw[a], rw[b])
            by_hour = []
            for h in range(24):
                hm = hour_masks[h]
                rc, rhn = _corr(rw[a][hm], rw[b][hm])
                mvh = _move_stats(rw[a][hm], rw[b][hm])
                by_hour.append({
                    "hour_utc": h,
                    "corr": round(rc, 4) if rc is not None else None,
                    "n": rhn,
                    "together_pct": mvh["together_pct"],
                    "opposite_pct": mvh["opposite_pct"],
                })
            valid_h = [x["corr"] for x in by_hour if x["corr"] is not None and x["n"] >= 100]
            wdata[key] = {
                "coins": [SHORT[a], SHORT[b]],
                "corr": round(corr, 4) if corr is not None else None,
                "n": nn,
                "together_pct": mv["together_pct"],
                "opposite_pct": mv["opposite_pct"],
                "hour_corr_min": round(min(valid_h), 4) if valid_h else None,
                "hour_corr_max": round(max(valid_h), 4) if valid_h else None,
                "hours_positive": int(sum(1 for v in valid_h if v > 0)),
                "hours_measured": len(valid_h),
                "by_hour": by_hour,
            }
        out["windows"][wname] = wdata

    # Lead/lag: cross-correlation peak and event follow stats.
    ll = {}
    for wname, (ws, we) in WINDOWS.items():
        print(f"lead-lag {wname} ...", flush=True)
        wrec = {}
        rw = {c: rets[c][ws:we] for c in COINS}
        for a, b in pairs:
            key = _pair_key(a, b)
            corr_win = out["windows"][wname][key]["corr"]
            if corr_win is None:
                continue
            sgn = 1 if corr_win >= 0 else -1
            cc = _cross_corr_peak(rw[a], rw[b], sgn)
            k = cc["best_lag_min"]
            if k > 0:
                leader, follower, lag = a, b, k
                first = "leader_first"
            elif k < 0:
                leader, follower, lag = b, a, -k
                first = "leader_first"
            else:
                leader, follower, lag = a, b, 0
                first = "simultaneous"
            relation = sgn
            direction_leader = 1 if relation > 0 else -1
            # Leader watch events, direction that predicts follower UP.
            trade_dir = 1 if relation > 0 else -1
            trade_events = events[leader]["up" if trade_dir > 0 else "down"]
            up_events = events[leader]["up"]
            rec = {
                "pair": [SHORT[a], SHORT[b]],
                "corr_window": corr_win,
                "relation": "moves_together" if relation > 0 else "moves_opposite",
                "relation_sign": relation,
                "first": first,
                "leader": SHORT[leader],
                "follower": SHORT[follower],
                "best_lag_min": int(lag),
                "best_lag_sec_approx": int(lag * 60),
                "signed_cross_corr": cc["signed_corr"],
                "corr_at_best_lag": cc["corr_at_best"],
                "n_at_best_lag": cc["n_at_best"],
                "tradeable_long": _follow_stats(
                    trade_events, close[follower], ws, we, lag, relation, trade_dir),
                "leader_up_events": _follow_stats(
                    up_events, close[follower], ws, we, lag, relation, 1),
            }
            wrec[key] = rec
        ll[wname] = wrec
    out["lead_lag"] = ll
    out["summary"] = {
        "learned": {
            "top_together": sorted(
                [(k, v["corr"], v["together_pct"], v["opposite_pct"])
                 for k, v in out["windows"]["learned"].items()
                 if v["corr"] is not None],
                key=lambda x: x[1], reverse=True)[:12],
            "top_opposite": sorted(
                [(k, v["corr"], v["together_pct"], v["opposite_pct"])
                 for k, v in out["windows"]["learned"].items()
                 if v["corr"] is not None],
                key=lambda x: x[1])[:12],
        }
    }

    (ROOT / "pair_table.json").write_text(
        json.dumps(out, indent=2) + "\n", encoding="utf-8")

    # Human-readable summary.
    lines = []
    lines.append("PAIR CORRELATION TABLE - front tape days 0-61 and 62-91 only")
    lines.append("Tape resolution 1m; returns on minutes where both coins traded.")
    lines.append("")
    for wname in ("learned", "tune"):
        w = out["windows"][wname]
        lines.append(f"== {wname} top move-together pairs ==")
        rows = sorted([(v["corr"], k, v) for k, v in w.items()
                       if v["corr"] is not None], reverse=True)
        for corr, k, v in rows[:10]:
            lines.append(
                f"  {k:9s} corr {corr:+.3f} together {v['together_pct']:5.1f}% "
                f"opposite {v['opposite_pct']:5.1f}% hour range "
                f"{v['hour_corr_min']:+.2f}..{v['hour_corr_max']:+.2f}")
        lines.append(f"== {wname} top move-opposite pairs ==")
        for corr, k, v in rows[-10:]:
            lines.append(
                f"  {k:9s} corr {corr:+.3f} together {v['together_pct']:5.1f}% "
                f"opposite {v['opposite_pct']:5.1f}% hour range "
                f"{v['hour_corr_min']:+.2f}..{v['hour_corr_max']:+.2f}")
        lines.append("")
    lines.append("== Lead/lag (learned, 1m resolution) ==")
    rows = []
    for k, v in out["lead_lag"]["learned"].items():
        tl = v["tradeable_long"]
        if tl["events"] >= MIN_EVENTS:
            rows.append((tl["follow_hit_rate"], tl["avg_follow_size_pct"], k, v))
    rows.sort(reverse=True)
    for hit, avg, k, v in rows[:25]:
        lines.append(
            f"  {v['leader']:>5s}->{v['follower']:<5s} {v['relation']:<14s} "
            f"lag {v['best_lag_min']:2d}m hit {hit:.1%} avg {avg:+.3f}% "
            f"n={v['tradeable_long']['events']} corr {v['corr_window']:+.3f}")
    (ROOT / "pair_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote pair_table.json and pair_report.txt in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
