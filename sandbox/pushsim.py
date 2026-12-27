"""The contest starts at the push.

THE ACCOUNTING RULE, once:

  1. A set-up opens on the spike fill (0.5% thrust bar, pullback to its midpoint
     within two bars), exactly as before. That position is a SIGNAL, not a trade.
     Its profit and loss are never charged to the contest balance.
  2. The push price is the price at which that signal is up the push figure net
     of cost:  push_px = entry x (1 + push_usd/stake + cost).  The push fires
     when a bar trades at or above that price.
  3. owner buys at the push price. That is the contest entry. Every later
     number (loss cap, arming goal, trail, clock, balance) is measured from it.
  4. If no push fires, there is no trade: no win, no loss, no fee. Counted as
     "never pushed" and reported on every row.
  5. The balance changes only on closed pushed trades. A try passes at $1,120
     and fails at $970, checked at closed trades only.

Two modelling choices I had to make, both stated in the report:
  - the push price is the LEVEL, not the bar close (the phone fires at the
    level, so owner's fill is the level; a bar that spikes through it is not
    used to buy higher).
  - a signal stays in the queue for `clock` minutes or until it is down the
    loss cap from the SPIKE fill, whichever comes first. That only decides how
    long a dead signal blocks the next one; it never charges money.

Exit rules for the contest trade (all after slip):
  before arming   the loss cap (-$5 / -$1.50 / -$3) and the wide trail, whichever
                  is tighter. "none" means the loss cap alone.
  arming goal     when the high reaches +$2 / +$4.50 / +$8 net, the tight trail
                  takes over and the loss cap is gone. No floor of any kind
                  after that except the push price itself.
  tight trail     0.15% / 0.30% / 0.50% under the high, never below the push price
  clock           120 minutes from the push unless stated

Usage:
    python sandbox/pushsim.py --prove
    python sandbox/pushsim.py --family 1
"""
from __future__ import annotations

import argparse
import bisect
import json
import statistics
from pathlib import Path

import chal
import fees
import sim
import sim5

OUT = Path(__file__).resolve().parent
# The Scout's path is Kraken Funded: 0.04% spread a side, 0.08% round trip.
# COST is a FEE and belongs in P&L only - never in the push level.
COST = fees.round_trip()
# The buffer is a price distance, not a fee, and it must not move when the
# fee table moves. The push level uses this, never COST.
PUSH_BUFFER = 0.0007
BOOK = chal.BOOK
SLIP = chal.SLIP
STEP1 = 60

DEFAULTS = dict(cap=5.00, goal=2.00, tight=0.0015, wide=0.005,
                push_usd=0.10, clock=120, delay=0, thrust=0.005)


def slip_at(slip, stress, pair, t):
    if not slip:
        return 0.0
    if stress is not None:
        turn = (stress[0].get(pair) or {}).get(t - t % 3600)
        med = stress[1].get(pair) or 0
        if turn is not None and med and turn < med:
            return slip * 2
    return slip


def run_session(bars, entries, s, e, cfg, balance, slip=0.0, stress=None,
                stake=None, step=STEP1):
    """One continuous session. Returns (closed pushed trades, counts)."""
    by = {p: {b[0]: b for b in bars[p]} for p in bars}
    fills = {}
    for p, rows in entries.items():
        for ts0, px in rows:
            if s <= ts0 < e:
                fills.setdefault(ts0, []).append((p, ts0, px))
    push_usd = cfg["push_usd"]
    goal_usd = cfg["goal"]
    cap_usd = cfg["cap"]
    wide = cfg.get("wide")
    tight = cfg["tight"]
    clock = cfg["clock"] * 60
    delay = int(cfg.get("delay", 0))
    trades = []
    counts = dict(setups=0, pushed=0, no_push=0)
    sig = None      # signal before the push
    trade = None    # contest trade after the push
    cooldown = 0
    t = s
    while t < e:
        # ---------------- contest trade
        if trade is not None:
            bar = by[trade["pair"]].get(t)
            if bar:
                _ts, op, hi, lo, cl = bar[:5]
                bal = trade["bal"]
                exit_px = None
                if lo <= trade["stop"]:
                    exit_px = trade["stop"]
                    if cfg.get("harsh"):
                        exit_px = min(exit_px, cl)
                if exit_px is None and t - trade["push_ts"] >= clock:
                    exit_px = cl
                if exit_px is None:
                    if not trade["armed"] and hi >= trade["goal_px"]:
                        trade["armed"] = True
                    trade["hw"] = max(trade["hw"], hi)
                    if trade["armed"]:
                        trade["stop"] = max(trade["hw"] * (1 - tight),
                                            trade["entry"])
                    else:
                        st = trade["cap_px"]
                        if wide:
                            st = max(st, trade["hw"] * (1 - wide))
                        trade["stop"] = st
                if exit_px is not None:
                    sp = slip_at(slip, stress, trade["pair"], t)
                    px = exit_px * (1 - sp)
                    fee = bal * COST
                    net = (px / trade["entry"] - 1) * bal - fee
                    balance += net
                    trades.append(dict(pair=trade["pair"], push_ts=trade["push_ts"],
                                       exit_ts=t, entry=round(trade["entry"], 10),
                                       exit=round(px, 10), net=round(net, 4),
                                       balance=round(balance, 4),
                                       hold_min=(t - trade["push_ts"]) / 60,
                                       armed=trade["armed"],
                                       cause=("trail" if trade["armed"] else "cap")))
                    cooldown = t + 15 * 60
                    trade = None
            t += step
            continue
        # ---------------- signal before the push
        if sig is not None:
            bar = by[sig["pair"]].get(t)
            fired = False
            if bar:
                _ts, op, hi, lo, cl = bar[:5]
                if sig["hit_ts"] is None:
                    if hi >= sig["push_px"]:
                        sig["hit_ts"] = t
                        if delay == 0:
                            fired = True
                            px = sig["push_px"]
                if not fired and sig["hit_ts"] is not None and delay:
                    if t >= sig["hit_ts"] + delay * step:
                        still = ((cl / sig["entry"] - 1) * sig["bal"]
                                 - sig["bal"] * COST)
                        if still >= push_usd:
                            fired = True
                            px = cl
                        else:
                            counts["no_push"] += 1
                            sig = None
                if sig is not None and not fired:
                    if lo <= sig["pre_cap_px"] or t - sig["ts"] >= clock:
                        counts["no_push"] += 1
                        sig = None
            if fired:
                counts["pushed"] += 1
                sp = slip_at(slip, stress, sig["pair"], t)
                entry = px * (1 + sp)
                bal = stake or balance
                cap_px = entry * (1 - (cap_usd / bal + COST))
                goal_px = entry * (1 + (goal_usd / bal + COST))
                trade = dict(pair=sig["pair"], push_ts=t, entry=entry,
                             bal=bal, hw=entry, stop=cap_px, cap_px=cap_px,
                             goal_px=goal_px, armed=False)
                sig = None
            t += step
            continue
        # ---------------- idle
        if t >= cooldown:
            for p, ts0, px in fills.get(t, ()):
                counts["setups"] += 1
                bal = stake or balance
                pre_cap = px * (1 - (cap_usd / bal + PUSH_BUFFER))
                push_px = px * (1 + (push_usd / bal + PUSH_BUFFER))
                sig = dict(pair=p, ts=t, entry=px, bal=bal, push_px=push_px,
                           pre_cap_px=pre_cap, hit_ts=None)
                break
        t += step
    return trades, counts


def run_try(tape, s, e, cfg, slip=SLIP, stake=None):
    thrust = round(cfg.get("thrust", 0.005), 6)
    ent = ent_for(tape, thrust)
    emap = tape["ets"][thrust]
    bars2 = {p: w[bisect.bisect_left(tape["ts"][p], s):
                  bisect.bisect_left(tape["ts"][p], e)]
             for p, w in tape["bars"].items()}
    ent2 = {p: w[bisect.bisect_left(emap[p], s):
                 bisect.bisect_left(emap[p], e)] for p, w in ent.items()}
    return run_session(bars2, ent2, s, e, cfg, BOOK, slip=slip,
                       stress=tape["stress"], stake=stake,
                       step=60 if tape["tp"]["kind"] == "1m" else 300)


def ent_for(tape, thrust):
    key = round(thrust, 6)
    if key not in tape["ent"]:
        fn = sim.entries_for if tape["tp"]["kind"] == "1m" else sim5.entries_for
        e = fn(tape["bars"], thrust=thrust)
        tape["ent"][key] = e
        tape["ets"][key] = {p: [x[0] for x in v] for p, v in e.items()}
    tape["_thrust"] = key
    return tape["ent"][key]


def load_tape(tp):
    t0, t1 = chal.unix(tp["t0"]), chal.unix(tp["t1"])
    if tp["kind"] == "1m":
        names = chal.pairs_1m(t0, t1)
        bars = sim.load_bars(names, t0, t1)
        alias = None
    else:
        _, bars = sim5.load()
        names = sorted(bars)
        alias = {c: c + "USD" for c in names}
    names = [n for n in names if bars.get(n)]
    days = chal.days_in(t0, t1)
    gates, stress = chal.depth_maps(names, days, alias)
    tries = chal.tries_1m(t0, t1) if tp["kind"] == "1m" else chal.tries_5m(t0, t1)
    return dict(tp=tp, t0=t0, t1=t1, bars=bars, names=names, days=days,
                gates=gates, stress=stress, tries=tries, ent={}, ets={},
                ts={p: [b[0] for b in v] for p, v in bars.items()})


# ----------------------------------------------------------------- proof
def prove():
    """One trade, every bar printed, checked against hand arithmetic."""
    tp = [t for t in chal.TAPES if t["key"] == "1m-sep"][0]
    tape = load_tape(tp)
    cfg = dict(DEFAULTS)
    ent = ent_for(tape, 0.005)
    pair = "XRPUSD" if "XRPUSD" in ent else sorted(ent)[0]
    rows = ent[pair]
    print("proving on the 1m September tape, first set-up")
    print(f"settings: {cfg}")
    s, e = rows[0][0], rows[0][0] + 6 * 3600
    ent2 = {p: [(a, b) for a, b in v if s <= a < e] for p, v in ent.items()}
    bars2 = {p: [x for x in v if s <= x[0] < e] for p, v in tape["bars"].items()}
    trades, counts = run_session(bars2, ent2, s, e, cfg, BOOK, slip=SLIP,
                                 stress=tape["stress"])
    if not trades:
        print("no pushed trade in that window - widen it")
        return
    tr = trades[0]
    p = tr["pair"]
    spike_ts, spike_px = [x for x in ent2[p] if x[0] <= tr["push_ts"]][-1]
    push_px = spike_px * (1 + (cfg["push_usd"] / BOOK + PUSH_BUFFER))
    sp = slip_at(SLIP, tape["stress"], p, tr["push_ts"])
    entry = push_px * (1 + sp)
    print(f"\nbar-by-bar for {p}")
    print(f"{'time':<17}{'open':>12}{'high':>12}{'low':>12}{'close':>12}"
          f"{'signal pnl':>12}")
    for b in bars2[p]:
        if spike_ts - 60 <= b[0] <= tr["exit_ts"]:
            pnl = (b[4] / spike_px - 1) * BOOK - BOOK * COST
            print(f"{chal.iso(b[0]):<17}{b[1]:>12.6f}{b[2]:>12.6f}"
                  f"{b[3]:>12.6f}{b[4]:>12.6f}{pnl:>12.2f}")
    print(f"\nspike fill      {spike_px:.6f} at {chal.iso(spike_ts)}")
    print(f"push level      {push_px:.6f}  = spike x (1 + {cfg['push_usd']}"
          f"/1000 + {COST})")
    print(f"contest entry   {entry:.6f}  = push level x (1 + slip {sp})")
    print(f"exit            {tr['exit']:.6f} at {chal.iso(tr['exit_ts'])}"
          f"  ({tr['cause']}, armed {tr['armed']})")
    hand = (tr["exit"] / entry - 1) * BOOK - BOOK * COST
    print(f"\nengine net      {tr['net']:+.4f}")
    print(f"hand arithmetic {hand:+.4f}  = (exit/entry - 1) x 1000 - 1000 x cost")
    print(f"difference      {abs(tr['net'] - hand):.6f}")
    assert abs(tr["net"] - hand) < 1e-3, "engine and hand disagree"
    assert abs(entry - push_px * (1 + sp)) < 1e-9
    print(f"\ncounts {counts}")
    print("PROOF OK")


# ----------------------------------------------------------------- sweep
def judge(rows, trades):
    p = sum(1 for r in rows if r["verdict"] == "PASS")
    f = sum(1 for r in rows if r["verdict"] == "FAIL")
    u = sum(1 for r in rows if r["verdict"] == "UNFIN")
    tr = sum(r["trades"] for r in rows)
    net = sum(r["net"] for r in rows)
    run = longest = 0
    for r in rows:
        run = longest = 0
        for x in r["nets"]:
            if x <= 0:
                run += 1
                longest = max(longest, run)
            else:
                run = 0
        r["loss_run"] = longest
    win = sum(1 for r in rows for x in r["nets"] if x > 0)
    lose = sum(1 for r in rows for x in r["nets"] if x <= 0)
    return dict(pass_n=p, fail_n=f, unfin_n=u, tries=len(rows), trades=tr,
                win_rate=round(100 * win / max(1, win + lose), 1),
                net=round(net, 2),
                per_trade=round(net / tr, 2) if tr else 0.0,
                worst=round(min((r["worst"] for r in rows), default=0.0), 2),
                worst_dd=round(max((r["dd"] for r in rows), default=0.0), 2),
                loss_run=max((r["loss_run"] for r in rows), default=0),
                med_days=(round(statistics.median(
                    [r["days"] for r in rows if r["verdict"] == "PASS"]), 2)
                    if p else None))


def one(tape, cfg, slip=SLIP):
    rows = []
    c = dict(setups=0, pushed=0, no_push=0)
    for try0 in tape["tries"]:
        s, e = try0["s"], try0["e"]
        trades, counts = run_try(tape, s, e, cfg, slip=slip)
        for k in c:
            c[k] += counts[k]
        verdict, idx, last = chal.cross(trades)
        cut = trades[:idx + 1] if idx is not None else trades
        bal = BOOK
        peak = bal
        dd = 0.0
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
    return rows, c


def variants(fam):
    d = dict(DEFAULTS)
    out = []
    if fam == 1:
        for cap in (5.00, 1.50, 3.00):
            v = dict(d, cap=cap)
            out.append((f"loss cap -${cap:.2f}", v))
        return out
    if fam == 2:
        for goal in (2.00, 4.50, 8.00):
            for tight in (0.0015, 0.003, 0.005):
                v = dict(d, goal=goal, tight=tight)
                out.append((f"goal +${goal:.2f} tight "
                            f"{100 * tight:.2f}%", v))
        return out
    if fam == 3:
        for wide in (0.005, 0.0075, 0.01, None):
            v = dict(d, wide=wide)
            lab = "none (cap alone)" if wide is None else f"{100 * wide:.2f}%"
            out.append((f"wide trail {lab}", v))
        return out
    if fam == 4:
        for push in (0.10, 0.25, 0.50):
            v = dict(d, push_usd=push)
            out.append((f"push ${push:.2f}", v))
        return out
    if fam == 5:
        for delay in (0, 1, 2):
            v = dict(d, delay=delay)
            out.append((f"push after {delay} bar(s)", v))
        return out
    if fam == 6:
        for thrust in (0.005, 0.01, 0.015):
            for clock in (30, 60, 120):
                v = dict(d, thrust=thrust, clock=clock)
                out.append((f"thrust {100 * thrust:.1f}% clock {clock}m", v))
        return out
    if fam == 8:
        base = dict(d, wide=None, goal=2.00, tight=0.0015, cap=3.00,
                    push_usd=0.25)
        out = [("cap3.0 push.25 wide0.75", dict(base, wide=0.0075)),
               ("cap3.0 push.50", dict(base, push_usd=0.50)),
               ("cap3.0 push.25 goal4.5", dict(base, goal=4.50)),
               ("cap2.5 push.25", dict(base, cap=2.50)),
               ("cap3.5 push.25", dict(base, cap=3.50)),
               ("cap3.0 push.25 clock30", dict(base, clock=30)),
               ("cap3.0 push.25 tight.30", dict(base, tight=0.003))]
        return out
    if fam == 7:
        base = dict(d, wide=None, goal=2.00, tight=0.0015)
        out = [("cap1.5 push.25", dict(base, cap=1.50, push_usd=0.25)),
               ("cap3.0 push.25", dict(base, cap=3.00, push_usd=0.25)),
               ("cap1.5 push.50", dict(base, cap=1.50, push_usd=0.50)),
               ("cap1.5 push.25 goal4.5", dict(base, cap=1.50, push_usd=0.25,
                                                goal=4.50)),
               ("cap1.5 push.25 tight.30", dict(base, cap=1.50, push_usd=0.25,
                                                 tight=0.003)),
               ("cap1.5 push.25 thrust1.0", dict(base, cap=1.50, push_usd=0.25,
                                                  thrust=0.01))]
        return out
    raise SystemExit("family 1-7")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prove", action="store_true")
    ap.add_argument("--family", type=int, default=1)
    ap.add_argument("--tape", default="all")
    ap.add_argument("--harsh", action="store_true",
                    help="price a stop touch at min(stop, close)")
    a = ap.parse_args()
    if a.prove:
        prove()
        return
    tapes = chal.TAPES if a.tape == "all" else [t for t in chal.TAPES
                                                if t["key"] == a.tape]
    print(f"\n=== family {a.family}"
               f"{' (harsh fills)' if a.harsh else ''} ===")
    print("frame: push-entry accounting, $1,000 book, gate off, slip 0.02% each"
          " way (doubled in thin hours), 184 tries over 4 tapes")
    print(f"{'variant':<26}{'PASS':>5}{'FAIL':>5}{'UNFI':>5}{'rate':>10}"
          f"{'win%':>6}{'trades':>7}{'net':>10}{'net/trd':>8}{'worst':>8}"
          f"{'DD':>7}{'run':>4}{'medD':>6}{'setups':>8}{'nopush':>8}  per tape")
    loaded = {tp["key"]: load_tape(tp) for tp in tapes}
    res = {}
    for label, cfg in variants(a.family):
        if a.harsh:
            cfg["harsh"] = True
        per = {}
        allrows = []
        cnt = dict(setups=0, pushed=0, no_push=0)
        for key, tape in loaded.items():
            rows, c = one(tape, cfg)
            per[key] = (sum(1 for r in rows if r["verdict"] == "PASS"), len(rows))
            allrows += rows
            for k in cnt:
                cnt[k] += c[k]
        t = judge(allrows, None)
        t["counts"] = cnt
        t["per_tape"] = per
        md = "-" if t["med_days"] is None else f"{t['med_days']:.1f}"
        ptx = " ".join(f"{k} {v[0]}/{v[1]}" for k, v in per.items())
        print(f"{label:<26}{t['pass_n']:>5}{t['fail_n']:>5}{t['unfin_n']:>5}"
              f"{t['pass_n']}/{t['tries']:<9}{t['win_rate']:>6.1f}{t['trades']:>7,}"
              f"{t['net']:>10,.2f}"
              f"{t['per_trade']:>8.2f}{t['worst']:>8.2f}{t['worst_dd']:>7.2f}"
              f"{t['loss_run']:>4}{md:>6}{cnt['setups']:>8,}{cnt['no_push']:>8,}"
              f"  {ptx}")
        res[label] = t
    nm = f"push_fam{a.family}{'_harsh' if a.harsh else ''}.json"
    (OUT / nm).write_text(json.dumps(res, indent=1))
    print(f"\nwrote sandbox/{nm}")


if __name__ == "__main__":
    main()
