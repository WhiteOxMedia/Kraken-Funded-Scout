"""Report twin proven pushes per UTC day and segment against the real push log."""
import json
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

import paper_twin_2026_12_29 as t

SB = Path(r"C:\Users\birds\Workspace\scout_sandbox")
META = SB / "paper_twin_2026_12_29_cache_meta.json"
OUT_JSON = SB / "paper_twin_2026_12_29_push_days.json"
OUT_MD = SB / "paper_twin_2026_12_29_push_days.md"


def utc(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc)


def day(ts):
    return utc(ts).strftime("%Y-%m-%d")


def gate_ok(rec):
    if rec.get("outcome") != "pushed":
        return False
    return t._proven_gate_reason(rec.get("pick_ts"), rec.get("push_ts")) is None


def main():
    meta = json.loads(META.read_text(encoding="utf-8"))
    records = meta.get("push_records") or []
    segs = list(t.PROVEN_PICK_SEGMENTS)
    unsupported = meta.get("live_pick_overlay", {}).get("unsupported_proven_picks") or []

    twin = Counter()
    real = Counter()
    sources = Counter()
    for r in records:
        if not gate_ok(r):
            continue
        d = day(r["push_ts"])
        seg_idx = 0 if int(r["push_ts"]) < int(segs[1][0]) else 1
        key = (seg_idx, d)
        twin[key] += 1
        real[key] += 1
        sources[(seg_idx, r.get("source"))] += 1
    for u in unsupported:
        ts = int(datetime.fromisoformat(u["ts"]).timestamp())
        if int(segs[0][0]) <= ts < int(segs[0][1]):
            key = (0, day(ts))
            real[key] += 1

    rows = []
    for seg_idx, (lo, hi) in enumerate(segs):
        d0 = utc(lo).date()
        d1 = utc(hi).date()
        cur = d0
        while cur <= d1:
            ds = cur.strftime("%Y-%m-%d")
            tw = twin[(seg_idx, ds)]
            rw = real[(seg_idx, ds)]
            if tw or rw:
                rows.append({
                    "segment": seg_idx + 1,
                    "day_utc": ds,
                    "twin_pushes": tw,
                    "real_log_pushes": rw,
                    "difference": tw - rw,
                })
            cur += timedelta(days=1)

    seg_totals = []
    for seg_idx, (lo, hi) in enumerate(segs):
        seg_totals.append({
            "segment": seg_idx + 1,
            "start_utc": utc(lo).isoformat(),
            "end_utc": utc(hi).isoformat(),
            "twin_pushes": sum(v for (s, _), v in twin.items() if s == seg_idx),
            "real_log_pushes": sum(v for (s, _), v in real.items() if s == seg_idx),
            "days_with_pushes": len({d for (s, d), v in twin.items()
                                     if s == seg_idx and v > 0}),
            "sources": {str(k): v for k, v in sources.items() if k[0] == seg_idx},
        })

    doc = {
        "note": ("Twin gate-allowed pushed records per UTC day against the real "
                 "push log. Segment 1 real log includes 2 TESTMIRA pushes that "
                 "cannot replay because TESTMIRA is not in the 54-coin tape."),
        "proven_segments": [
            {"segment": i + 1,
             "start_utc": utc(lo).isoformat(), "end_utc": utc(hi).isoformat()}
            for i, (lo, hi) in enumerate(segs)
        ],
        "segments": seg_totals,
        "unique_pushes_total": sum(twin.values()),
        "real_log_pushes_total": sum(real.values()),
        "unsupported_proven_picks": unsupported,
        "days": rows,
    }
    OUT_JSON.write_text(json.dumps(doc, indent=2), encoding="utf-8")

    lines = [
        "# Twin pushes per UTC day per proven segment",
        "",
        "Gate-allowed pushes in the rebuilt twin cache, against the real push log.",
        "",
        "| Segment | Start UTC | End UTC | Twin pushes | Real log pushes | Days with pushes |",
        "|---|---|---|---:|---:|---:|",
    ]
    for s in seg_totals:
        lines.append(
            f"| {s['segment']} | {s['start_utc']} | {s['end_utc']} | "
            f"{s['twin_pushes']} | {s['real_log_pushes']} | {s['days_with_pushes']} |"
        )
    lines += [
        "",
        f"Total twin pushes: **{doc['unique_pushes_total']}**. "
        f"Total real log pushes: **{doc['real_log_pushes_total']}**.",
        "",
        "Unsupported proven picks (bars missing):",
    ]
    for u in unsupported:
        lines.append(f"- {u['coin']} ({u['db']}) at {u['ts']}: {u['reason']}")
    lines += [
        "",
        "| Segment | UTC day | Twin pushes | Real log pushes | Difference |",
        "|---:|---|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| {r['segment']} | {r['day_utc']} | {r['twin_pushes']} | "
            f"{r['real_log_pushes']} | {r['difference']} |"
        )
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", OUT_JSON.name, OUT_MD.name)
    print("segments", seg_totals)


if __name__ == "__main__":
    main()
