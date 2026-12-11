"""What part of the record earns? Read-only study over contest_trades.jsonl."""
import json
import statistics
from collections import defaultdict
from datetime import datetime

ROWS = []
with open("contest_trades.jsonl", encoding="utf-8") as fh:
    for line in fh:
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("applied") is True and r.get("pnl_net") is not None:
            ROWS.append(r)


def feat(r):
    s = r.get("setup") or {}
    try:
        sold = datetime.fromisoformat(str(r.get("sold_at")))
        held = float(r.get("held_min") or 0)
        buy = sold.timestamp() - held * 60.0
        hour = datetime.fromtimestamp(buy).hour
        dow = datetime.fromtimestamp(buy).strftime("%a")
    except Exception:
        hour, dow = None, None
    def band(c):
        if c is None:
            return "unknown"
        c = float(c)
        for lo, hi, name in ((0, 49, "0-49"), (50, 59, "50-59"), (60, 69, "60-69"),
                             (70, 79, "70-79"), (80, 89, "80-89"), (90, 101, "90-100")):
            if lo <= c < hi:
                return name
        return "unknown"
    eq = r.get("entry_quality")
    eqb = ("none" if eq is None else
           "eq<0.3" if float(eq) < 0.3 else "eq0.3-0.6" if float(eq) < 0.6 else "eq>=0.6")
    run = r.get("timing_above_low_pct")
    runb = ("unknown" if run is None else
            "run<25" if float(run) < 25 else "run25-50" if float(run) < 50 else
            "run50-75" if float(run) < 75 else "run>=75")
    er = s.get("er")
    volb = ("unknown" if er is None else
            "er<20" if float(er) < 20 else "er20-40" if float(er) < 40 else "er>=40")
    return {
        "confidence": band(s.get("conviction") or s.get("brain")),
        "pair": r.get("pair"),
        "hour": f"{hour:02d}" if hour is not None else "unknown",
        "dow": dow or "unknown",
        "tide": s.get("tide") or "unknown",
        "route": s.get("route") or "unknown",
        "vol": volb,
        "run": runb,
        "breakout": eqb,
        "exit": r.get("closed_by") or "unknown",
    }


def stats(rows):
    nets = [float(r["pnl_net"]) for r in rows]
    gross = [float(r.get("pnl_gross") or 0.0) for r in rows]
    sizes = [float(r.get("size") or 0.0) for r in rows]
    n = len(nets)
    wins = sum(1 for x in nets if x > 0)
    return {"n": n, "win_pct": round(100.0 * wins / n, 1) if n else 0.0,
            "mean_net": round(statistics.mean(nets), 4) if n else 0.0,
            "mean_gross": round(statistics.mean(gross), 4) if n else 0.0,
            "mean_c_per_dollar": round(sum(nets) / sum(sizes) * 100.0, 3)
                                  if sum(sizes) else 0.0}


print(f"applied closes: {len(ROWS)}")
print(f"overall: {stats(ROWS)}")
FEATS = list(feat(ROWS[0]).keys())
print("\n=== one fact at a time (n >= 30) ===")
for f in FEATS:
    groups = defaultdict(list)
    for r in ROWS:
        groups[feat(r)[f]].append(r)
    rows = sorted(((k, stats(v)) for k, v in groups.items() if len(v) >= 30),
                  key=lambda kv: -kv[1]["mean_net"])
    print(f"\n-- {f} --")
    for k, s in rows:
        print(f"  {str(k)[:26]:26s} n={s['n']:4d} win={s['win_pct']:5.1f}% "
              f"mean_net=${s['mean_net']:+.4f} gross=${s['mean_gross']:+.4f} "
              f"{s['mean_c_per_dollar']:+.3f}c/$")

# --- smallest positive combination, up to 3 conditions -------------------
CONDS = []
for f in FEATS:
    for r in ROWS:
        CONDS.append((f, feat(r)[f]))
CONDS = sorted(set(CONDS))


def subset(conds):
    return [r for r in ROWS if all(feat(r)[f] == v for f, v in conds)]


best = []
import itertools
for k in (1, 2, 3):
    found = []
    for combo in itertools.combinations(CONDS, k):
        rows = subset(combo)
        if len(rows) < 30:
            continue
        s = stats(rows)
        if s["mean_net"] > 0 and s["mean_gross"] > 0:
            found.append((s["mean_net"], combo, s))
    found.sort(key=lambda x: -x[0])
    print(f"\n=== {k} condition(s) with n>=30 and positive mean: {len(found)} ===")
    for m, combo, s in found[:5]:
        print(f"  ${s['mean_net']:+.4f} n={s['n']} win={s['win_pct']}% "
              f"gross=${s['mean_gross']:+.4f} :: {combo}")
    if found:
        best = found
        break

print("\n=== BEST THREE SINGLE SLICES THAT LOSE LEAST / EARN ===")
single = []
for c in CONDS:
    rows = subset([c])
    if len(rows) >= 30:
        single.append((stats(rows)["mean_net"], c, stats(rows)))
single.sort(key=lambda x: -x[0])
for m, c, s in single[:3]:
    print(f"  ${s['mean_net']:+.4f} n={s['n']} win={s['win_pct']}% :: {c}")

print("\n=== EXIT KIND: money lost per close (applied) ===")
by_exit = defaultdict(list)
for r in ROWS:
    by_exit[r.get("closed_by") or "unknown"].append(r)
for k, v in sorted(by_exit.items(), key=lambda kv: sum(float(r["pnl_net"]) for r in kv[1])):
    s = stats(v)
    total = round(sum(float(r["pnl_net"]) for r in v), 2)
    print(f"  {str(k)[:22]:22s} n={s['n']:4d} total=${total:+9.2f} "
          f"mean=${s['mean_net']:+.4f} win={s['win_pct']:5.1f}%")
