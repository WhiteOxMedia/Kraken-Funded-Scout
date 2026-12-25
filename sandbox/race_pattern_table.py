"""Hit-rate table for live pattern episodes (front allowed days 0-91 only)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]
SHORT = {c: c.replace("USD", "") for c in COINS}
FORWARD_BARS = 16  # 4 hours on 15m bars


def _closes():
    z = np.load(ROOT / "race_bars.npz")
    nmin = 92 * 1440
    n15 = nmin // 15
    out = {}
    for c in COINS:
        arr = z[f"{c}_C"][:nmin].astype(np.float64)
        out[c] = arr.reshape(n15, 15)[:, -1]
    return out


def main():
    doc = json.loads((ROOT / "pattern_front_events.json").read_text(encoding="utf-8"))
    C = _closes()
    n15 = len(C[COINS[0]])
    win_end_bar = {"learned": 62 * 96, "tune": 92 * 96}
    rows = []
    durations = []
    for c in COINS:
        for e in doc["events"][c]:
            bi = int(e["bar_idx"])
            t = int(e["t"])
            # never use a forward window that crosses into days 92-122
            if bi + FORWARD_BARS >= n15:
                continue
            if t < 62 * 1440:
                w = "learned"
            elif t < 92 * 1440 and bi + FORWARD_BARS < win_end_bar["tune"]:
                w = "tune"
            else:
                continue
            fwd = float(C[c][bi + FORWARD_BARS] / C[c][bi] - 1.0)
            direction = int(e["direction"])
            signed = direction * fwd if direction != 0 else fwd
            hit = signed > 0
            rows.append((w, c, e["pattern"], direction, hit, signed, fwd,
                         int(e["dur_min"]), float(e["confidence"])))
            durations.append((w, c, e["pattern"], int(e["dur_min"])))

    def agg(sub):
        if not sub:
            return {"occurrences": 0, "hit_rate": None,
                    "avg_move_after_pct": None, "avg_raw_forward_pct": None,
                    "avg_duration_min": None, "avg_confidence": None}
        n = len(sub)
        hits = sum(1 for x in sub if x[4])
        return {
            "occurrences": n,
            "hit_rate": round(hits / n, 4),
            "avg_move_after_pct": round(sum(float(x[5]) for x in sub) / n * 100.0, 4),
            "avg_raw_forward_pct": round(sum(float(x[6]) for x in sub) / n * 100.0, 4),
            "avg_duration_min": round(sum(int(x[7]) for x in sub) / n, 1),
            "avg_confidence": round(sum(float(x[8]) for x in sub) / n, 1),
        }

    out = {
        "meta": {
            "source": "pattern_front_events.json",
            "detector": "kraken_scout/patterns.py",
            "sample": "15m bars, hourly sample, lookback 50 bars, live detector",
            "forward": "4 hours (16 x 15m bars) after sampled pattern close",
            "hit": "direction * forward_return > 0; neutral patterns count fwd > 0",
            "duration": "consecutive hourly samples until the detector stops seeing it",
            "read_days_92_122": False,
        },
        "by_pattern": {}, "by_coin_pattern": {}, "by_coin": {},
    }
    for w in ("learned", "tune"):
        out["by_pattern"][w] = {}
        pats = sorted({r[2] for r in rows if r[0] == w})
        for p in pats:
            out["by_pattern"][w][p] = agg([r for r in rows if r[0] == w and r[2] == p])
        out["by_coin_pattern"][w] = {}
        out["by_coin"][w] = {}
        for c in COINS:
            out["by_coin_pattern"][w][SHORT[c]] = {}
            for p in pats:
                out["by_coin_pattern"][w][SHORT[c]][p] = agg(
                    [r for r in rows if r[0] == w and r[1] == c and r[2] == p])
            out["by_coin"][w][SHORT[c]] = agg(
                [r for r in rows if r[0] == w and r[1] == c])
    (ROOT / "pattern_hit_table.json").write_text(
        json.dumps(out, indent=2) + "\n", encoding="utf-8")
    for w in ("learned", "tune"):
        print(f"\n== {w} pattern hit table ==")
        for p, v in sorted(out["by_pattern"][w].items(),
                           key=lambda kv: -(kv[1]["occurrences"] or 0)):
            if not v["occurrences"]:
                continue
            print(f"{p:28s} n={v['occurrences']:5d} hit={v['hit_rate']:.3f} "
                  f"avg={v['avg_move_after_pct']:+.3f}% "
                  f"dur={v['avg_duration_min']:.0f}m conf={v['avg_confidence']:.0f}")
    print("wrote pattern_hit_table.json", flush=True)


if __name__ == "__main__":
    main()
