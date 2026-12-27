"""Ready-to-fire back-tape runner for round 5.

Do not run it early: it refuses unless sandbox/prints_back.db has all 13
coins marked done in its own pcursor AND each coin reaches 21 Sep 2026.

When the back tape lands (about 39 hours after start; check with
    python sandbox/printcollect_back.py --status
) run ONE command from the project root:

    python sandbox/harmony_back.py

It runs, for start dates 1 Jan, 2 Jan and 3 Jan 2026 (shift 0, 1, 2 days so
a Monday grid cannot fake a result again) to 21 Sep 2026, in time order:

  * Book B (2% thrust, pullback, 4% target, 0.5% stop, 120m clock, push
    accounting) at 0.08% and at 0.12% (slip)
  * the round-2 ladder (goal +$2, trail 0.3%, cap 4%, 168h, push entry)
    at 0.08% and 0.12%
  * the no-signal slot benchmark for that ladder at 0.08% and 0.12%
  * the round-4 rule (2 of 3: Tue, 7-day high distance <= -11.44%, hour 03)
    at 0.08% and 0.12%
  * the round-4 predictability table re-run on the back tape (first 60%
    edges, last 40% untouched) - the real out-of-sample test.

Writes harmony_back_shift{0,1,2}.json and round4_table_back_s{0,1,2}.json.
Reads prints_back.db read-only. Never touches prints.db or the live Scout.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import harmony as hy            # noqa: E402
import round4 as r4             # noqa: E402

BACK_DB = HERE / "prints_back.db"
BACK_START = "2026-01-01"
BACK_END = "2026-09-21"
SHIFTS = (0, 1, 2)
PAIRS = hy.PAIRS


def ready():
    """Return (ok, report). ok only when the whole back tape is complete."""
    if not BACK_DB.exists():
        return False, "prints_back.db does not exist"
    con = sqlite3.connect(f"file:{BACK_DB.as_posix()}?mode=ro", uri=True)
    try:
        cur = dict((r[0], r[1:]) for r in con.execute(
            "SELECT pair, next_ns, calls, done FROM pcursor"))
    except sqlite3.Error as exc:
        con.close()
        return False, f"no pcursor table: {exc}"
    end_us = int(hy.unix(BACK_END) * 1e6)
    start_us = int(hy.unix(BACK_START) * 1e6)
    lines = []
    ok = True
    for p in PAIRS:
        row = con.execute(
            "SELECT count(*), min(ts_us), max(ts_us) FROM prints WHERE pair=?",
            (p,)).fetchone()
        n, lo, hi = row
        c = cur.get(p)
        done = bool(c and c[2])
        cov = bool(n and lo is not None and lo <= start_us + 86400 * 1e6
                   and hi is not None and hi >= end_us - 60 * 1e6)
        if not (done and cov):
            ok = False
        first = (hy.datetime.fromtimestamp(lo / 1e6, hy.timezone.utc)
                 .strftime("%Y-%m-%d") if lo else "none")
        last = (hy.datetime.fromtimestamp(hi / 1e6, hy.timezone.utc)
                .strftime("%Y-%m-%d") if hi else "none")
        lines.append(f"  {p:<9} rows {n:>10,}  first {first}"
                     f"  last {last}"
                     f"  done {int(done)}  covers {int(cov)}")
    con.close()
    return ok, "\n".join(lines)


def main():
    ok, rep = ready()
    print("sandbox/prints_back.db readiness:")
    print(rep)
    if not ok:
        print("\nNOT READY: do not run on a partial tape. Wait until all 13 "
              "coins are done and reach 21 Sep 2026.")
        print("Check: python sandbox/printcollect_back.py --status")
        return 1
    print("\nREADY: starting the back-tape runs.")
    db = str(BACK_DB)
    for shift in SHIFTS:
        t0 = hy.unix(BACK_START) + shift * 86400.0
        t1 = hy.unix(BACK_END)
        t0s = hy.datetime.fromtimestamp(t0, hy.timezone.utc).strftime("%Y-%m-%d")
        out = dict(shift=shift, t0=t0s, t1=BACK_END)
        print(f"\n=== shift {shift}: {t0s} -> {BACK_END} ===", flush=True)
        t = time.time()
        b_fee, info_fee = hy.book_b_trades(db, t0, t1, hy.FEE,
                                           push_accounting=True)
        b_slip, info_slip = hy.book_b_trades(db, t0, t1, hy.FEE_SLIP,
                                             push_accounting=True)
        out["bookb_fee"] = dict(stats=hy.stats(b_fee, label="bookb fee"),
                                info=info_fee)
        out["bookb_slip"] = dict(stats=hy.stats(b_slip, label="bookb slip"),
                                 info=info_slip)
        lad = hy.ladder_trades(db, t0, t1, hy.FEE)
        bench = hy.ladder_trades(db, t0, t1, hy.FEE, with_signals=False)
        tr4 = hy.rule4_trades(db, t0, t1, hy.FEE)
        ex = (hy.FEE_SLIP - hy.FEE) * hy.STAKE
        for nm, trades in (("ladder", lad), ("bench", bench), ("rule4", tr4)):
            out[f"{nm}_fee"] = hy.stats(trades, label=f"{nm} fee")
            out[f"{nm}_slip"] = hy.stats(trades, cost_extra=ex,
                                         label=f"{nm} slip")
        print(f"settings built in {time.time()-t:.0f}s", flush=True)
        for nm in ("bookb", "ladder", "bench", "rule4"):
            for col in ("fee", "slip"):
                s = out[nm + "_" + col]
                s = s["stats"] if isinstance(s, dict) and "stats" in s else s
                if s is None:
                    print(f"  {nm:<8}{col:<5} no trades")
                else:
                    print(f"  {nm:<8}{col:<5} n {s['n']:>4}  mean {s['mean']:+7.2f}"
                          f"  med {s['med']:+7.2f}  h1 {s['h1_mean']:+7.2f}"
                          f"  h2 {s['h2_mean']:+7.2f}  worst {s['worst']:+7.2f}")
        # round-4 predictability table on this window (out-of-sample test)
        t = time.time()
        name = f"round4_table_back_s{shift}.json"
        r4.study(db=db, t0s=t0s, t1s=BACK_END, name=name)
        doc = json.loads((HERE / name).read_text())
        rows = doc["rows"]
        for H in ("4", "12", "24", "168"):
            cand = [r for r in rows if r.get(H) and r[H]["n"] >= 100]
            cand.sort(key=lambda r: -r[H]["ratio"])
            top = cand[0] if cand else None
            if top:
                x = top[H]
                print(f"  table H={H:>3}h top: {top['feat']} {top['bucket']} "
                      f"n {x['n']:,} ratio {x['ratio']:.3f}")
        out["table"] = name
        (HERE / f"harmony_back_shift{shift}.json").write_text(
            json.dumps(out, indent=1))
        print(f"  table built in {time.time()-t:.0f}s; wrote "
              f"harmony_back_shift{shift}.json", flush=True)
    print("\nback-tape runs finished for shifts 0, 1, 2.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
