"""Round 8 - prespecified entry filters on the Round-7 winning shape.

Shape for every row (the Round-7 winner): T=168h time stop, goal 2.0 * the
coin's 24h high-low range, stop 1.0 * the 24h range, trail 0.5% below the
running high once the trade is in profit (armed only after high > entry,
never tighter than the initial stop). Prints only, push accounting (push
entry at signal * (1 + 0.25/1000 + 0.0007) within 60 min; one 168h slot per
coin), Funded cost 0.08% round trip, no slip. Control: all 117 pushes taken.

Every filter is prespecified from owner's words and tested one at a time
against the control. Filter groups:

  a  wick rule: spike of 1/2/3% within 60 min before the push (spike =
     max over the 60 min before the push / min over the 60 min ending at that
     max - 1), then the push price is at least 0.3/0.5/1.0% below that spike
     high (pullback = 1 - push_px / spike_high). 9 rows.
  b  above / below the coin's 24h volume-weighted average price at the push.
  c  last 4 hours up / down (push price vs price 4h before the push).
  d  higher low / lower low: low of the 24h before the push vs low of the
     24h before that.
  e  first / second push in that coin within 6h: count all ladder push events
     of that coin in the 6h before this push; pushes closer than 300s count
     as one push. First = no prior push in 6h; second = exactly one.
  f  risk rules as sequential filters on the 117 trades sorted by entry time:
     (i) one trade open at a time across all coins (no wait after exit);
     (ii) same, but after a loss wait 2h after its exit before the next
     entry; after a win enter at once when the slot is free. Control = all
     pushes taken. These two are sequential, not static masks.
  g  spread: spread_table.json avg_pct (multi-day measured round-trip spread)
     per coin; top third = 4 widest coins, bottom third = 4 narrowest coins;
     control and every static filter on those two subsets.

Clearing tests (all must hold for a filter to count):
  - n >= 100 (else "direction only")
  - whole-tape mean > $0.00, i.e. it clears the +$0.11 gap (control mean
    is -$0.112 per trade)
  - first half mean > 0 and second half mean > 0
  - not one month: total net with the best month removed is still > 0
    (and at least 2 of the 3 months positive)

Usage:  python entry8.py
Writes: entry_results.json
"""
from __future__ import annotations

import bisect
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import sqlite3

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import harmony as hy            # noqa: E402
import round4 as r4             # noqa: E402

OUT = HERE
T = 168
GM, SM, TR = 2.0, 1.0, 0.005
STAKE = hy.STAKE
FEE_USD = hy.FEE * STAKE
MID = hy.MID
PAIRS = hy.PAIRS


def load_ts_px_vol(pair, t0, t1, db=None):
    path = str(db or (HERE / "prints.db"))
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    lo, hi = int(t0 * 1e6), int(t1 * 1e6)
    q = ("SELECT ts_us FROM prints WHERE pair=? AND ts_us>=? AND ts_us<? "
         "ORDER BY ts_us")
    ts = np.fromiter((r[0] for r in con.execute(q, (pair, lo, hi))),
                     dtype=np.float64, count=-1)
    ts /= 1e6
    px = np.fromiter((r[0] for r in con.execute(
        "SELECT px FROM prints WHERE pair=? AND ts_us>=? AND ts_us<? "
        "ORDER BY ts_us", (pair, lo, hi))), dtype=np.float64, count=-1)
    vol = np.fromiter((r[0] for r in con.execute(
        "SELECT vol FROM prints WHERE pair=? AND ts_us>=? AND ts_us<? "
        "ORDER BY ts_us", (pair, lo, hi))), dtype=np.float64, count=-1)
    con.close()
    return ts, px, vol


def shape_trade(e):
    """Round-7 winning shape on one entry: net, exit_ts, kind."""
    r = e["r"]
    if len(r) == 0:
        return None
    rng = e["rng"]
    gf = GM * rng
    sf = SM * rng
    ph = np.maximum.accumulate(np.concatenate(([0.0], r[:-1])))
    tlvl = (1.0 + ph) * (1.0 - TR) - 1.0
    lvl = np.where(ph > 0.0, np.maximum(-sf, tlvl), -sf)
    hit_s = r <= lvl
    hit_g = r >= gf
    hit = hit_s | hit_g
    if hit.any():
        i = int(np.argmax(hit))
        rx = float(r[i])
        kind = "goal" if (hit_g[i] and not hit_s[i]) else "stop"
    else:
        i = len(r) - 1
        rx = float(r[i])
        kind = "time"
    return dict(net=rx * STAKE - FEE_USD, exit_ts=float(e["ts"][i]), kind=kind)


def push_events(ts, px, sigs, t0, t1):
    """All ladder push event times of one coin in [t0, t1], deduped 300 s."""
    ev = []
    for i in sigs:
        t_i = float(ts[i])
        if t_i < t0:
            continue
        if t_i > t1:
            break
        p_i = float(px[i])
        j0 = i + 1
        j1 = int(np.searchsorted(ts, t_i + 3600.0, side="right"))
        if j1 <= j0:
            continue
        target = p_i * (1 + hy.PUSH_LADDER / STAKE + 0.0007)
        seg = px[j0:j1]
        hit = seg >= target
        if not hit.any():
            continue
        j = j0 + int(np.argmax(hit))
        t_hit = float(ts[j])
        if t_hit > t1:
            break
        if not ev or t_hit - ev[-1] >= 300.0:
            ev.append(t_hit)
    return ev


def build():
    rows = []
    t_start = time.time()
    for p in PAIRS:
        tt = time.time()
        ts, px, vol = load_ts_px_vol(p, hy.START, hy.END)
        if len(ts) < 10:
            continue
        sigs = hy.rolling_high_idx(ts, px, 300)
        ev = push_events(ts, px, sigs, hy.START, hy.END)
        ents = hy.ladder_entries(ts, px, sigs, T, hy.START, hy.END)
        for e in ents:
            ts0 = e["ts0"]
            j = int(np.searchsorted(ts, ts0, side="left"))
            push_px = float(px[j])
            l24 = int(np.searchsorted(ts, ts0 - 86400.0, side="left"))
            rng = float((px[l24:j + 1].max() - px[l24:j + 1].min()) / push_px)
            e["rng"] = rng
            tr = shape_trade(e)
            if tr is None:
                continue
            # a. wick: spike high over last 60 min, rise into that high, pullback
            l60 = int(np.searchsorted(ts, ts0 - 3600.0, side="left"))
            w = px[l60:j + 1]
            hi_i = l60 + int(np.argmax(w))
            hi = float(px[hi_i])
            lpre = int(np.searchsorted(ts, ts[hi_i] - 3600.0, side="left"))
            lo_spike = float(px[lpre:hi_i + 1].min())
            spike = hi / lo_spike - 1.0 if lo_spike > 0 else 0.0
            pull = 1.0 - push_px / hi if hi > 0 else 0.0
            # b. 24h VWAP
            sv = float(vol[l24:j + 1].sum())
            vwap = (float((px[l24:j + 1] * vol[l24:j + 1]).sum()) / sv
                    if sv > 0 else float("nan"))
            # c. 4h change
            k4 = int(np.searchsorted(ts, ts0 - 14400.0, side="right")) - 1
            ret4 = (push_px / float(px[k4]) - 1.0
                    if k4 >= 0 and px[k4] > 0 else float("nan"))
            # d. 24h low vs previous 24h low
            low24 = float(px[l24:j + 1].min())
            l48 = int(np.searchsorted(ts, ts0 - 172800.0, side="left"))
            low_prev = (float(px[l48:l24].min()) if l24 > l48
                        else float("nan"))
            # e. push rank in the last 6h (deduped events, strictly earlier)
            idx = bisect.bisect_left(ev, ts0)
            cnt_prior = idx - bisect.bisect_left(ev, ts0 - 21600.0)
            rank = cnt_prior + 1
            rows.append(dict(
                pair=p, ts0=ts0, rng=rng, net=tr["net"],
                exit_ts=tr["exit_ts"], kind=tr["kind"],
                spike=spike, pull=pull,
                vwap=vwap, above_vwap=bool(push_px > vwap),
                ret4=ret4, up4=bool(ret4 > 0), down4=bool(ret4 < 0),
                low24=low24, low_prev=low_prev,
                higher_low=bool(low24 > low_prev),
                lower_low=bool(low24 < low_prev),
                rank6=rank,
            ))
        print(f"  {p:<8} prints {len(ts):>9,} pushes {len(ev):>6,} "
              f"entries {len(ents):>3} in {time.time()-tt:.0f}s", flush=True)
        del ts, px, vol, sigs, ev, ents
    rows.sort(key=lambda x: x["ts0"])
    print(f"built {len(rows)} trades in {time.time()-t_start:.0f}s", flush=True)
    return rows


def month_of(ts0):
    return datetime.fromtimestamp(ts0, timezone.utc).strftime("%Y-%m")


MONTHS = ("2026-09", "2026-10", "2026-11")


def summarize(trades):
    if not trades:
        return None
    nets = np.asarray([t["net"] for t in trades], dtype=float)
    ts = np.asarray([t["ts0"] for t in trades], dtype=float)
    h1 = nets[ts < MID]
    h2 = nets[ts >= MID]
    months = {}
    for m in MONTHS:
        v = nets[np.asarray([month_of(t["ts0"]) == m for t in trades])]
        if len(v):
            months[m] = dict(n=int(len(v)), mean=round(float(v.mean()), 2),
                             total=round(float(v.sum()), 2))
        else:
            months[m] = dict(n=0, mean=None, total=0.0)
    month_totals = [months[m]["total"] for m in MONTHS]
    best_month_total = max(month_totals) if month_totals else 0.0
    not_one_month = (round(float(nets.sum()) - best_month_total, 2) > 0
                     and sum(1 for m in MONTHS if (months[m]["mean"] or -1) > 0) >= 2)
    return dict(
        n=int(len(nets)),
        mean=round(float(nets.mean()), 3),
        med=round(float(np.median(nets)), 2),
        total=round(float(nets.sum()), 2),
        win=round(100.0 * float((nets > 0).mean()), 1),
        h1_n=int(len(h1)),
        h1_mean=round(float(h1.mean()), 2) if len(h1) else None,
        h2_n=int(len(h2)),
        h2_mean=round(float(h2.mean()), 2) if len(h2) else None,
        months=months,
        worst=round(float(nets.min()), 2) if len(nets) else None,
        not_one_month=bool(not_one_month),
    )


def mask_rows(rows, mask):
    return [r for r, b in zip(rows, mask) if b]


def sequential(rows_sorted, loss_wait_s):
    """One position at a time; after a loss wait loss_wait_s past its exit."""
    busy = -1e18
    cooldown = -1e18
    out = []
    for r in rows_sorted:
        if r["ts0"] < busy or r["ts0"] < cooldown:
            continue
        out.append(r)
        busy = r["exit_ts"]
        cooldown = (r["exit_ts"] + loss_wait_s) if r["net"] <= 0 else r["exit_ts"]
    return out


def spread_table():
    cands = [HERE.parent / "kraken_scout" / "spread_table.json",
             Path(r"<SCOUT_REPO>\spread_table.json")]
    for p in cands:
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            out = {}
            for pair in PAIRS:
                base = pair[:-3]
                rec = d["pairs"].get(base)
                out[pair] = (dict(avg_pct=float(rec["avg_pct"]),
                                  days=int(rec.get("days", 0)), n=int(rec.get("n", 0)))
                             if rec else dict(avg_pct=0.08, days=0, n=0))
            return out, str(p), d.get("updated_at")
    raise SystemExit("spread_table.json not found")


def main():
    rows = build()
    ctrl = summarize(rows)
    ctrl_mean = ctrl["mean"]
    print(f"\nCONTROL: n {ctrl['n']} mean {ctrl['mean']:+.3f} med "
          f"{ctrl['med']:+.2f} h1 {ctrl['h1_mean']:+.2f} ({ctrl['h1_n']}) "
          f"h2 {ctrl['h2_mean']:+.2f} ({ctrl['h2_n']}) worst "
          f"{ctrl['worst']:+.2f}", flush=True)

    # static filters: (key, group, label, mask function)
    def m_spike(s, p):
        return lambda r: r["spike"] >= s / 100.0 and r["pull"] >= p / 100.0

    static = [("control", "control", "all pushes taken (control)",
               lambda r: True)]
    for s in (1, 2, 3):
        for p in (0.3, 0.5, 1.0):
            static.append((f"a_spike{s}_pull{p}", "a wick",
                           f"a wick spike {s}% / pullback {p}%",
                           m_spike(s, p)))
    static += [
        ("b_above_vwap", "b vwap", "b above 24h VWAP", lambda r: r["above_vwap"]),
        ("b_below_vwap", "b vwap", "b below 24h VWAP", lambda r: not r["above_vwap"]),
        ("c_up4", "c 4h", "c last 4h up", lambda r: r["up4"]),
        ("c_down4", "c 4h", "c last 4h down", lambda r: r["down4"]),
        ("d_higher_low", "d low", "d higher low vs prior 24h",
         lambda r: r["higher_low"]),
        ("d_lower_low", "d low", "d lower low vs prior 24h",
         lambda r: r["lower_low"]),
        ("e_first6h", "e push count", "e first push in 6h",
         lambda r: r["rank6"] == 1),
        ("e_second6h", "e push count", "e second push in 6h",
         lambda r: r["rank6"] == 2),
    ]

    out_rows = []
    for key, grp, label, fn in static:
        tr = mask_rows(rows, [bool(fn(r)) for r in rows])
        st = summarize(tr)
        if st is None:
            st = dict(n=0, mean=None, med=None, total=0.0, win=None,
                      h1_n=0, h1_mean=None, h2_n=0, h2_mean=None,
                      months={m: dict(n=0, mean=None, total=0.0) for m in MONTHS},
                      worst=None, not_one_month=False)
        gain = (st["mean"] - ctrl_mean) if st["mean"] is not None else None
        clears = bool(key != "control" and st["n"] >= 100 and st["mean"] is not None
                      and st["mean"] > 0.0)
        positive_halves = bool(st["h1_mean"] is not None and st["h2_mean"] is not None
                               and st["h1_mean"] > 0 and st["h2_mean"] > 0)
        passes_all = bool(clears and positive_halves and st["not_one_month"])
        out_rows.append(dict(
            key=key, group=grp, label=label, seq=False, trades=tr,
            **{k: st[k] for k in ("n", "mean", "med", "total", "win",
                                  "h1_n", "h1_mean", "h2_n", "h2_mean",
                                  "months", "worst", "not_one_month")},
            gain_vs_control=round(gain, 3) if gain is not None else None,
            clears=clears, positive_halves=positive_halves,
            passes_all=passes_all,
            direction_only=bool(st["n"] < 100),
        ))

    # f. sequential risk rules
    for key, label, wait in (("f_one_at_a_time",
                              "f one trade open at a time (all coins)", 0.0),
                             ("f_loss_wait_2h",
                              "f one at a time + wait 2h after a loss", 7200.0)):
        tr = sequential(rows, wait)
        st = summarize(tr)
        gain = st["mean"] - ctrl_mean if st["mean"] is not None else None
        clears = bool(st["n"] >= 100 and st["mean"] is not None and st["mean"] > 0)
        positive_halves = bool(st["h1_mean"] is not None and st["h2_mean"] is not None
                               and st["h1_mean"] > 0 and st["h2_mean"] > 0)
        out_rows.append(dict(
            key=key, group="f risk", label=label, seq=True, trades=tr,
            **{k: st[k] for k in ("n", "mean", "med", "total", "win",
                                  "h1_n", "h1_mean", "h2_n", "h2_mean",
                                  "months", "worst", "not_one_month")},
            gain_vs_control=round(gain, 3) if gain is not None else None,
            clears=clears, positive_halves=positive_halves,
            passes_all=bool(clears and positive_halves and st["not_one_month"]),
            direction_only=bool(st["n"] < 100),
        ))

    # g. spreads
    spread, sp_path, sp_upd = spread_table()
    ordered = sorted(PAIRS, key=lambda p: spread[p]["avg_pct"])
    bottom = set(ordered[:4])      # 4 narrowest
    top = set(ordered[-4:])        # 4 widest
    spread_rows = []
    for pair in PAIRS:
        v = [r["net"] for r in rows if r["pair"] == pair]
        spread_rows.append(dict(pair=pair, avg_pct=round(spread[pair]["avg_pct"], 5),
                                days=spread[pair]["days"], n=len(v),
                                mean=round(float(np.mean(v)), 2) if v else None,
                                third=("top" if pair in top else
                                       "bottom" if pair in bottom else "middle")))
    thirds = {}
    for key, grp, label, fn in static:
        if grp == "control":
            continue
        tr_all = [r for r in rows if bool(fn(r))]
        for grp_name, aset in (("top", top), ("bottom", bottom)):
            tr = [r for r in tr_all if r["pair"] in aset]
            if tr:
                nets = np.asarray([r["net"] for r in tr], dtype=float)
                thirds.setdefault(key, {})[grp_name] = dict(
                    n=int(len(nets)), mean=round(float(nets.mean()), 2),
                    h1_mean=(round(float(nets[[r["ts0"] < MID for r in tr]].mean()), 2)
                             if any(r["ts0"] < MID for r in tr) else None),
                    h2_mean=(round(float(nets[[r["ts0"] >= MID for r in tr]].mean()), 2)
                             if any(r["ts0"] >= MID for r in tr) else None))
            else:
                thirds.setdefault(key, {})[grp_name] = dict(n=0, mean=None,
                                                            h1_mean=None, h2_mean=None)
    # control on the two thirds
    for grp_name, aset in (("top", top), ("bottom", bottom)):
        tr = [r for r in rows if r["pair"] in aset]
        nets = np.asarray([r["net"] for r in tr], dtype=float)
        thirds.setdefault("control", {})[grp_name] = dict(
            n=int(len(nets)), mean=round(float(nets.mean()), 2),
            h1_mean=(round(float(nets[[r["ts0"] < MID for r in tr]].mean()), 2)
                     if any(r["ts0"] < MID for r in tr) else None),
            h2_mean=(round(float(nets[[r["ts0"] >= MID for r in tr]].mean()), 2)
                     if any(r["ts0"] >= MID for r in tr) else None))

    # combinations: at most 2 static filters, only pairs with n >= 100
    singles = [(key, grp, label, fn) for key, grp, label, fn in static
               if key != "control"]
    combos = []
    for i in range(len(singles)):
        for j in range(i + 1, len(singles)):
            k1, g1, l1, f1 = singles[i]
            k2, g2, l2, f2 = singles[j]
            tr = [r for r in rows if bool(f1(r)) and bool(f2(r))]
            if len(tr) < 100:
                continue
            st = summarize(tr)
            combos.append(dict(
                keys=[k1, k2], label=f"{l1} AND {l2}", n=st["n"],
                mean=st["mean"], med=st["med"], total=st["total"],
                win=st["win"], h1_mean=st["h1_mean"], h2_mean=st["h2_mean"],
                months=st["months"], not_one_month=st["not_one_month"],
                worst=st["worst"]))
    combos.sort(key=lambda x: -x["mean"])
    best_combo = combos[0] if combos else None
    print(f"\ncombos of 2 static filters with n>=100: {len(combos)}")
    if combos:
        for c in combos[:5]:
            print(f"  mean {c['mean']:+.3f} n {c['n']} h1 {c['h1_mean']} "
                  f"h2 {c['h2_mean']} : {c['label']}")

    # print table
    print("\n=== ALL FILTERS vs CONTROL ===")
    header = (f"{'filter':<42} {'n':>5} {'mean':>7} {'gain':>7} {'h1':>7} "
              f"{'h2':>7} {'Sep':>6} {'Oct':>6} {'Nov':>6} {'clears':>6} "
              f"{'passes':>6}")
    print(header)
    for r in out_rows:
        mm = r["months"]
        def fm(m):
            v = mm[m]["mean"]
            return "  -  " if v is None else f"{v:+.2f}"
        print(f"{r['label']:<42} {r['n']:>5} {r['mean']:>+7.2f} "
              f"{r['gain_vs_control']:>+7.2f} "
              f"{(f'{r['h1_mean']:+.2f}' if r['h1_mean'] is not None else '  -  '):>7} "
              f"{(f'{r['h2_mean']:+.2f}' if r['h2_mean'] is not None else '  -  '):>7} "
              f"{fm('2026-09'):>6} {fm('2026-10'):>6} {fm('2026-11'):>6} "
              f"{str(r['clears']):>6} {str(r['passes_all']):>6}")

    print("\n=== COIN SPREADS (spread_table.json avg_pct, round trip %) ===")
    for s in sorted(spread_rows, key=lambda x: x["avg_pct"]):
        print(f"  {s['pair']:<8} {s['avg_pct']:>8.5f}%  n_coin_trades {s['n']:>2} "
              f"mean {s['mean']:+.2f}  [{s['third']}]")
    print(f"  source {sp_path} updated {sp_upd}")
    print("\n=== SPREAD THIRDS ===")
    for key, d in thirds.items():
        print(f"  {key:<18} top4-widest mean {d['top']['mean']} (n {d['top']['n']}) "
              f"| bottom4-narrowest mean {d['bottom']['mean']} "
              f"(n {d['bottom']['n']})")

    clearing = [r["key"] for r in out_rows if r["passes_all"]]
    clears_gap = [r["key"] for r in out_rows
                  if r["key"] != "control" and r["clears"]]
    print(f"\nfilters clearing the gap (mean > 0, n>=100): {clears_gap}")
    print(f"filters passing ALL tests: {clearing}")
    fails = [r["key"] for r in out_rows
             if r["key"] != "control" and not r["passes_all"]]
    print(f"filters failing at least one test: {len(fails)}")
    if best_combo:
        print(f"best combined set (<=2 filters): {best_combo['label']} "
              f"n {best_combo['n']} mean {best_combo['mean']:+.3f}")

    # write json (without bulky trade lists except summary)
    def slim(r):
        x = {k: v for k, v in r.items() if k != "trades"}
        return x
    out = dict(
        shape=dict(T_h=T, goal_mult=GM, stop_mult=SM, trail=TR,
                   rule="round-7 winner: goal/stop x 24h range, trail 0.5% armed in profit"),
        control=slim(out_rows[0]),
        rows=[slim(r) for r in out_rows],
        spread_source=sp_path, spread_updated=sp_upd,
        spreads=spread_rows, top4=sorted(top), bottom4=sorted(bottom),
        thirds=thirds,
        combo_count=len(combos), best_combo=best_combo,
        combos_top10=combos[:10],
        clearing=clearing, clears_gap=clears_gap, fails=fails,
    )
    (OUT / "entry_results.json").write_text(json.dumps(out, indent=1))
    print("wrote entry_results.json")


if __name__ == "__main__":
    main()
