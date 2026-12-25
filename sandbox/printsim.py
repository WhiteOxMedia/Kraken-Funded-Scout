"""Print-level fills. Same accounting rule, real events instead of bars.

The bar engine prices a stop at the stop level, which is an assumption. Here
every fill is a real print:

  push    the first print at or above the push level. owner buys at that print.
  stop    the first print at or below the stop price. It fills at that print.
  trail   the same: the first print through the trail level fills at that print.
  clock   the first print at or after the clock. It fills at that print.

A print has one price, so there is no ambiguity inside a minute: the sequence
of prints is the sequence of events. That is the thing bars cannot give us.

Everything else is unchanged: the contest starts at the push, no push means no
trade and no loss, the balance moves only on closed pushed trades, a try passes
at $1,120 and fails at $970.

Usage:
    python sandbox/printsim.py --status
    python sandbox/printsim.py --prove
    python sandbox/printsim.py --compare
    python sandbox/printsim.py --family 1
"""
from __future__ import annotations

import argparse
import bisect
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

import chal
import prints as pstore
import pushsim

OUT = Path(__file__).resolve().parent
COST = pushsim.COST
BOOK = chal.BOOK
SLIP = chal.SLIP


def unix(d):
    return chal.unix(d + " 00:00") if len(d) == 10 else chal.unix(d)


TAPES = [
    dict(key="sol-aug", label="SOL prints Aug 13-31", pairs=["SOLUSD"],
         t0="2026-08-13", t1="2026-09-01"),
    dict(key="sol-sep", label="SOL prints Sep 21-Oct 5", pairs=["SOLUSD"],
         t0="2026-09-21", t1="2026-10-05"),
    dict(key="bcs-oct", label="BTC/ETH/SOL prints Oct 24-Nov 7",
         pairs=["XBTUSD", "ETHUSD", "SOLUSD"],
         t0="2026-10-24", t1="2026-11-07"),
    dict(key="bcs-nov", label="6 coins prints Nov 7-11",
         pairs=["XBTUSD", "ETHUSD", "SOLUSD", "ADAUSD", "ARBUSD", "OPUSD"],
         t0="2026-11-07", t1="2026-11-12"),
]


def bars_from(px, step=60):
    """Minute bars from prints. Only minutes that traded exist - no filler."""
    out = []
    cur = None
    o = h = l = c = None
    for ts, p in px:
        m = int(ts // step) * step
        if m != cur:
            if cur is not None:
                out.append((cur, o, h, l, c))
            cur, o, h, l, c = m, p, p, p, p
        else:
            h = max(h, p)
            l = min(l, p)
            c = p
    if cur is not None:
        out.append((cur, o, h, l, c))
    return out


def entries_from(bars, thrust=0.005):
    return chal.sim.entries_for({"_": bars}, thrust=thrust)["_"]


def slip_at(slip, stress, pair, t):
    return pushsim.slip_at(slip, stress, pair, t)


def run_prints(px, entries, s, e, cfg, balance, slip=0.0, stress=None,
               stake=None):
    """Event walk over prints. One trade at a time, set-up by set-up."""
    push_usd = cfg["push_usd"]
    goal_usd = cfg["goal"]
    cap_usd = cfg["cap"]
    wide = cfg.get("wide")
    tight = cfg["tight"]
    clock = cfg["clock"] * 60
    setups = sorted((ts, p, p0) for p, rows in entries.items()
                    for ts, p0 in rows if s <= ts < e)
    stamps = {p: [x[0] for x in v] for p, v in px.items()}
    trades = []
    counts = dict(setups=0, pushed=0, no_push=0)
    cooldown = 0.0
    for ts0, p, p0 in setups:
        if ts0 < cooldown:
            continue
        series = px[p]
        counts["setups"] += 1
        bal = stake or balance
        push_px = p0 * (1 + push_usd / bal + pushsim.PUSH_BUFFER)
        pre_cap = p0 * (1 - (cap_usd / bal + pushsim.PUSH_BUFFER))
        i = bisect.bisect_left(stamps[p], ts0)
        fired = None
        j = i
        while j < len(series):
            pts, ppx = series[j]
            if pts - ts0 >= clock:
                break
            if ppx <= pre_cap:
                break
            if ppx >= push_px:
                fired = j
                break
            j += 1
        if fired is None:
            counts["no_push"] += 1
            continue
        counts["pushed"] += 1
        ppts, pprice = series[fired]
        entry = pprice * (1 + slip_at(slip, stress, p, ppts))
        cap_px = entry * (1 - (cap_usd / bal + COST))
        goal_px = entry * (1 + (goal_usd / bal + COST))
        stop = cap_px
        high = entry
        armed = False
        exit_px = exit_ts = None
        for k in range(fired + 1, len(series)):
            pts, pxx = series[k]
            if pxx <= stop:
                exit_px, exit_ts = pxx, pts
                break
            if pts - ppts >= clock:
                exit_px, exit_ts = pxx, pts
                break
            if pxx > high:
                high = pxx
                if not armed and high >= goal_px:
                    armed = True
                if armed:
                    stop = max(stop, high * (1 - tight), entry)
                elif wide:
                    stop = max(stop, high * (1 - wide))
        if exit_px is None:
            continue                      # tape ended inside the trade
        px_out = exit_px * (1 - slip_at(slip, stress, p, exit_ts))
        net = (px_out / entry - 1) * bal - bal * COST
        balance += net
        trades.append(dict(pair=p, push_ts=ppts, exit_ts=exit_ts,
                           entry=entry, exit=px_out, net=round(net, 4),
                           balance=round(balance, 4), armed=armed,
                           hold_min=(exit_ts - ppts) / 60,
                           cause="trail" if armed else "cap"))
        cooldown = exit_ts + 15 * 60
    return trades, counts


def load_tape(tp):
    t0, t1 = unix(tp["t0"]), unix(tp["t1"])
    px = {}
    bars = {}
    ents = {}
    for p in tp["pairs"]:
        series = pstore.load(p, t0, t1)
        if not series:
            continue
        px[p] = series
        bars[p] = bars_from(series)
        ents[p] = entries_from(bars[p])
    days = chal.days_in(t0, t1)
    gates, stress = chal.depth_maps(list(px), days)
    tries = chal.tries_1m(t0, t1)
    return dict(tp=tp, t0=t0, t1=t1, px=px, bars=bars, ent=ents, days=days,
                gates=gates, stress=stress, tries=tries)


# ------------------------------------------------------------------ prove
def prove():
    """One trade, print by print, both engines, and where they part."""
    cfg = dict(pushsim.DEFAULTS)
    chosen = None
    for tp in TAPES:
        tape = load_tape(tp)
        if not tape["px"]:
            continue
        s, e = tape["t0"], tape["t1"]
        bar_tr, bcnt = pushsim.run_session(tape["bars"], tape["ent"], s, e,
                                           cfg, BOOK, slip=SLIP,
                                           stress=tape["stress"], step=60)
        pr_tr, pcnt = run_prints(tape["px"], tape["ent"], s, e, cfg, BOOK,
                                 slip=SLIP, stress=tape["stress"])
        print(f"{tp['label']}: bar engine {len(bar_tr)} trades, "
              f"print engine {len(pr_tr)} trades, {pcnt['no_push']} never pushed")
        by_push = {int(t["push_ts"] // 60): t for t in bar_tr}
        diff = [t for t in pr_tr if int(t["push_ts"] // 60) in by_push
                and abs(by_push[int(t["push_ts"] // 60)]["exit"]
                        - t["exit"]) > 1e-9]
        print(f"  pushes matched: "
              f"{len([t for t in pr_tr if int(t['push_ts'] // 60) in by_push])}"
              f", differing exits: {len(diff)}")
        if diff and chosen is None:
            chosen = (tp, tape, bar_tr, pr_tr, pcnt, by_push, diff)
    if chosen is None:
        print("no trade where both engines differ yet")
        return
    tp, tape, bar_tr, pr_tr, pcnt, by_push, diff = chosen
    tr = max(diff, key=lambda t: abs(t["net"]
                                     - by_push[int(t["push_ts"] // 60)]["net"]))
    btr = by_push[int(tr["push_ts"] // 60)]
    p = tr["pair"]
    series = tape["px"][p]
    stamps = [x[0] for x in series]
    BAL = tr["balance"] - tr["net"]        # stake for this trade, not $1,000
    prior = [x for x in tape["ent"][p] if x[0] <= tr["push_ts"]]
    ts_setup, p_setup = prior[-1]
    push_px = p_setup * (1 + cfg["push_usd"] / BAL + COST)
    i = bisect.bisect_left(stamps, ts_setup)
    while i < len(series) and series[i][1] < push_px:
        i += 1
    sp_in = slip_at(SLIP, tape["stress"], p, series[i][0])
    entry = series[i][1] * (1 + sp_in)
    cap_px = entry * (1 - (cfg["cap"] / BAL + COST))
    goal_px = entry * (1 + (cfg["goal"] / BAL + COST))
    stop, high, armed = cap_px, entry, False
    walk, exit_i, reason = [], None, None
    for k in range(i + 1, len(series)):
        pts, pxx = series[k]
        hit = pxx <= stop
        late = pts - series[i][0] >= cfg["clock"] * 60
        walk.append((k, pts, pxx, stop, armed, hit, late))
        if hit or late:
            exit_i, reason = k, ("stop" if hit else "clock")
            break
        if pxx > high:
            high = pxx
            if not armed and high >= goal_px:
                armed = True
            if armed:
                stop = max(stop, high * (1 - cfg["tight"]), entry)
            elif cfg.get("wide"):
                stop = max(stop, high * (1 - cfg["wide"]))
    assert exit_i is not None, "no exit found in the prints"
    pts_out, px_out = series[exit_i]
    sp_out = slip_at(SLIP, tape["stress"], p, pts_out)
    hand = (px_out * (1 - sp_out) / entry - 1) * BAL - BAL * COST
    stamp = lambda x: (datetime.fromtimestamp(x, timezone.utc)
                       .strftime("%Y-%m-%d %H:%M:%S.")
                       + str(int((x % 1) * 1000)).zfill(3))
    print(f"\n--- one trade, print by print: {p} ---")
    print(f"  set-up bar     {stamp(ts_setup)}  price {p_setup:.6f}")
    print(f"  push level     {push_px:.6f}  (set-up + ${cfg['push_usd']:.2f} "
          f"+ cost)")
    print(f"  push print     {stamp(series[i][0])}  price {series[i][1]:.6f}")
    print(f"  contest entry  {entry:.6f}  (push price + slip {sp_in})")
    print(f"  stop (cap)     {cap_px:.6f}  (${-cfg['cap']:.2f} from entry)")
    print(f"  arming goal    {goal_px:.6f}  (+${cfg['goal']:.2f} from entry)")
    print(f"\n{'n':>5}{'time (UTC)':>26}{'price':>12}{'stop':>12}"
          f"{'armed':>7}{'exit':>6}{'clock':>7}{'vs entry':>10}")
    for (k, pts, pxx, st, ar, hit, late) in walk[-14:]:
        print(f"{k:>5}{stamp(pts):>26}{pxx:>12.6f}{st:>12.6f}"
              f"{'yes' if ar else '':>7}{'HIT' if hit else '':>6}"
              f"{'LATE' if late else '':>7}{100 * (pxx / entry - 1):>9.2f}%")
    print(f"\n  print engine    exit {px_out:.6f} at print {exit_i} "
          f"({reason}) -> net {tr['net']:+.4f}")
    print(f"  hand arithmetic {hand:+.4f}")
    print(f"  bar engine      exit {btr['exit']:.6f} -> net {btr['net']:+.4f}")
    print(f"  difference      {tr['net'] - btr['net']:+.4f} on this trade")
    near = [x[1] for x in series if abs(x[0] - btr["exit_ts"]) < 60]
    if near:
        closest = min(near, key=lambda v: abs(v - btr["exit"]))
        print(f"  the bar fill was {abs(closest / btr['exit'] - 1) * 100:.3f}% "
              f"from the nearest print in that minute")
    assert abs(hand - tr["net"]) < 1e-3, "hand arithmetic disagrees with engine"
    print("\nPROOF OK: the print engine fills on a real print; the bar engine "
          "fills on a level the tape may never have traded.")


# --------------------------------------------------------------- compare
def agg(rows, counts):
    p = sum(1 for r in rows if r["verdict"] == "PASS")
    f = sum(1 for r in rows if r["verdict"] == "FAIL")
    u = sum(1 for r in rows if r["verdict"] == "UNFIN")
    tr = sum(r["trades"] for r in rows)
    net = sum(r["net"] for r in rows)
    win = sum(1 for r in rows for x in r["nets"] if x > 0)
    lose = sum(1 for r in rows for x in r["nets"] if x <= 0)
    run = longest = 0
    for r in rows:
        run = 0
        for x in r["nets"]:
            if x <= 0:
                run += 1
                longest = max(longest, run)
            else:
                run = 0
    return dict(pass_n=p, fail_n=f, unfin_n=u, tries=len(rows), trades=tr,
                net=round(net, 2),
                per_trade=round(net / tr, 2) if tr else 0.0,
                win_rate=round(100 * win / max(1, win + lose), 1),
                worst=round(min((r["worst"] for r in rows), default=0.0), 2),
                worst_dd=round(max((r["dd"] for r in rows), default=0.0), 2),
                loss_run=longest, setups=counts["setups"],
                no_push=counts["no_push"],
                med_days=(round(statistics.median(
                    [r["days"] for r in rows if r["verdict"] == "PASS"]), 2)
                    if p else None))


def run_tape(tape, cfg, engine):
    rows = []
    totals = dict(setups=0, pushed=0, no_push=0)
    for t in tape["tries"]:
        s, e = t["s"], t["e"]
        ent = {p: [(a, b) for a, b in v if s <= a < e]
               for p, v in tape["ent"].items()}
        if engine == "bar":
            bars = {p: [x for x in v if s <= x[0] < e]
                    for p, v in tape["bars"].items()}
            tr, c = pushsim.run_session(bars, ent, s, e, cfg, BOOK, slip=SLIP,
                                        stress=tape["stress"], step=60)
        else:
            px = {p: [(a, b) for a, b in v if s <= a < e + 86400]
                  for p, v in tape["px"].items()}
            tr, c = run_prints(px, ent, s, e, cfg, BOOK, slip=SLIP,
                               stress=tape["stress"])
        for k in totals:
            totals[k] += c[k]
        verdict, idx, last = chal.cross(tr)
        cut = tr[:idx + 1] if idx is not None else tr
        bal, peak, dd = BOOK, BOOK, 0.0
        for x in cut:
            bal += x["net"]
            peak = max(peak, bal)
            dd = max(dd, peak - bal)
        rows.append(dict(verdict=verdict, trades=len(cut),
                         net=sum(x["net"] for x in cut),
                         nets=[x["net"] for x in cut],
                         worst=min((x["net"] for x in cut), default=0.0),
                         dd=dd,
                         days=((last["exit_ts"] - s) / 86400
                               if verdict == "PASS" and last else 0.0)))
    return agg(rows, totals)


def compare():
    cfg = dict(pushsim.DEFAULTS, cap=3.00, push_usd=0.25, wide=None)
    print(f"\nfills: bars vs prints, settings {cfg}")
    print(f"{'tape':<24}{'engine':>8}{'PASS':>6}{'FAIL':>6}{'UNFI':>6}"
          f"{'win%':>6}{'trades':>8}{'net':>10}{'net/trd':>8}{'worst':>8}"
          f"{'DD':>8}{'run':>4}{'nopush':>8}")
    out = {}
    for tp in TAPES:
        try:
            tape = load_tape(tp)
        except Exception as exc:  # noqa: BLE001
            print(f"{tp['label']}: {exc}")
            continue
        if not tape["px"]:
            print(f"{tp['label']}: no prints stored yet")
            continue
        for engine in ("bar", "print"):
            t = run_tape(tape, cfg, engine)
            out[f"{tp['key']}-{engine}"] = t
            md = "" if t["med_days"] is None else f" {t['med_days']}d"
            print(f"{tp['label'][:23]:<24}{engine:>8}{t['pass_n']:>6}"
                  f"{t['fail_n']:>6}{t['unfin_n']:>6}{t['win_rate']:>6.1f}"
                  f"{t['trades']:>8,}{t['net']:>10,.2f}{t['per_trade']:>8.2f}"
                  f"{t['worst']:>8.2f}{t['worst_dd']:>8.2f}{t['loss_run']:>4}"
                  f"{t['no_push']:>8,}{md}")
    (OUT / "print_compare.json").write_text(json.dumps(out, indent=1))
    print("\nwrote sandbox/print_compare.json")


def sweep(fam):
    tapes = []
    for tp in TAPES:
        try:
            t = load_tape(tp)
        except Exception:  # noqa: BLE001
            continue
        if t["px"]:
            tapes.append(t)
    if not tapes:
        raise SystemExit("no prints in the store yet")
    print(f"\n=== print fills, family {fam} ===")
    print("frame: push-entry accounting, $1,000 book, gate off, slip 0.02% "
          "each way, prints for every fill")
    print(f"{'variant':<26}{'PASS':>5}{'FAIL':>5}{'UNFI':>5}{'rate':>10}"
          f"{'win%':>6}{'trades':>7}{'net':>10}{'net/trd':>8}{'worst':>8}"
          f"{'DD':>8}{'run':>4}{'nopush':>8}")
    res = {}
    for label, cfg in pushsim.variants(fam):
        for t in tapes:
            r = run_tape(t, cfg, "print")
            res[f"{label}|{t['tp']['key']}"] = r
            md = "" if r["med_days"] is None else f" {r['med_days']}d"
            print(f"{label + ' ' + t['tp']['key'][-3:]:<26}{r['pass_n']:>5}"
                  f"{r['fail_n']:>5}{r['unfin_n']:>5}"
                  f"{r['pass_n']}/{r['tries']:<9}{r['win_rate']:>6.1f}"
                  f"{r['trades']:>7,}{r['net']:>10,.2f}{r['per_trade']:>8.2f}"
                  f"{r['worst']:>8.2f}{r['worst_dd']:>8.2f}{r['loss_run']:>4}"
                  f"{r['no_push']:>8,}{md}")
    (OUT / f"print_fam{fam}.json").write_text(json.dumps(res, indent=1))
    print(f"\nwrote sandbox/print_fam{fam}.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--prove", action="store_true")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--family", type=int, default=0)
    a = ap.parse_args()
    if a.status:
        pstore.status()
    elif a.prove:
        prove()
    elif a.compare:
        compare()
    elif a.family:
        sweep(a.family)
    else:
        raise SystemExit("give --status, --prove, --compare or --family N")


if __name__ == "__main__":
    main()
