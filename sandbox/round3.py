"""Round 3 - is the one positive row (ladder goal +$2, trail 0.3%, cap 4%,
168h stop) a real edge or a fluke?

  1  plateau: neighbours of the row
  2  month / period test
  3  coin test (drop NEAR+HYPE; drop each coin in turn)
  4  the three cap losses, trade by trade
  5  sizing at a 1% per-trade risk cap at the four tiers
  6  contest simulation: 1/3/5/8 trades at once, real rules

Funded cost 0.08% round trip ($0.80 per $1,000). Prints only, push accounting.
"""
from __future__ import annotations

import bisect
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import fees
import round2 as r2

OUT = Path(__file__).resolve().parent
STAKE = r2.STAKE
FEE_USD = r2.FEE_USD
ROW = dict(goal=2.0, width=0.003, cap=0.04, T=168)
TIERS = (("$1,000", 1000.0, 20.0), ("$10,000", 10000.0, 90.0),
         ("$25,000", 25000.0, 250.0), ("$100,000", 100000.0, 1000.0))


def day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M")


def load_trades(coins, t0, t1, goal, width, cap, T):
    """All trades of one rule: pair, entry ts, exit ts, net, run, entry px..."""
    tr = []
    for c in coins:
        stamps = np.asarray(c["stamps"], float)
        px = np.asarray(c["px"], float)
        for e in r2.entries(c, T, t0, t1):
            rx, kind = r2.exit_ladder(e, goal, width, cap)
            j = int(np.searchsorted(stamps, e["ts0"], side="left"))
            # exit print: find the index the exit came from
            ex_ts = e["exit_ts"]
            if kind != "time":
                g = goal / STAKE + r2.FEE
                cap_m = e["r"] <= -cap
                i_cap = int(np.argmax(cap_m)) if cap_m.any() else None
                i_arm = int(np.searchsorted(e["high"], g, side="left"))
                if i_arm >= len(e["r"]):
                    i_arm = None
                i_exit = None
                if i_cap is not None and (i_arm is None or i_cap <= i_arm):
                    i_exit = i_cap
                elif i_arm is not None:
                    stop = np.maximum(0.0, e["high"] * (1.0 - width))
                    m = e["r"] <= stop
                    m[:i_arm + 1] = False
                    if m.any():
                        i_exit = int(np.argmax(m))
                if i_exit is not None:
                    ex_ts = float(e["ts"][i_exit])
            tr.append(dict(pair=c["pair"], ts=e["ts0"], exit_ts=ex_ts,
                           net=rx * STAKE - FEE_USD, r=rx, kind=kind,
                           entry_px=float(px[j]), exit_px=(float(px[j]) * (1 + rx)),
                           high=float(e["runmax"]),
                           exit_px_print=(float(px[j]) * (1 + rx))))
    tr.sort(key=lambda t: t["ts"])
    return tr


def stats(trades, t0, t1, label):
    if not trades:
        print(f"  {label:<26} no trades")
        return None
    nets = np.asarray([t["net"] for t in trades])
    mid = (t0 + t1) / 2
    h1 = nets[np.asarray([t["ts"] for t in trades]) < mid]
    h2 = nets[np.asarray([t["ts"] for t in trades]) >= mid]
    by = {}
    for t in trades:
        by[t["pair"]] = by.get(t["pair"], 0.0) + t["net"]
    top = max(by, key=by.get)
    rest = nets[np.asarray([t["pair"] for t in trades]) != top]
    print(f"  {label:<26}{len(nets):>5}{nets.mean():>+8.2f}"
          f"{np.median(nets):>+8.2f}{100*(nets>0).mean():>7.1f}"
          f"{(h1.mean() if len(h1) else 0):>+8.2f}"
          f"{(h2.mean() if len(h2) else 0):>+8.2f}"
          f"{(rest.mean() if len(rest) else 0):>+8.2f}"
          f"{top:>8}{100*by[top]/nets.sum() if nets.sum()>0 else 0:>6.0f}%")
    return dict(n=len(nets), mean=float(nets.mean()), med=float(np.median(nets)),
                win=float(100 * (nets > 0).mean()),
                h1=float(h1.mean()) if len(h1) else 0.0,
                h2=float(h2.mean()) if len(h2) else 0.0,
                ex_top=float(rest.mean()) if len(rest) else 0.0)


# ------------------------------------------------------------------ 1 plateau
def plateau(coins, t0, t1):
    print("\n=== 1. Plateau around goal $2, trail 0.3%, cap 4%, 168h ===")
    goals = (1.5, 1.75, 2.0, 2.25, 2.5)
    widths = (0.002, 0.003, 0.004, 0.005)
    caps = (0.035, 0.04, 0.045, 0.05)
    Ts = (120, 168, 240)
    ents = {T: [] for T in Ts}
    for T in Ts:
        for c in coins:
            for e in r2.entries(c, T, t0, t1):
                e["pair"] = c["pair"]
                ents[T].append(e)
        print(f"  T={T}h entries {len(ents[T])}")
    mid = (t0 + t1) / 2
    rows = []
    for T in Ts:
        elist = ents[T]
        ts_list = [e["ts0"] for e in elist]
        pairs = [e["pair"] for e in elist]
        runs = [e["runmax"] for e in elist]
        tarr = np.asarray(ts_list)
        parr = np.asarray(pairs)
        for goal in goals:
            for w in widths:
                for cap in caps:
                    nets = np.asarray([r2.exit_ladder(e, goal, w, cap)[0]
                                       * STAKE - FEE_USD for e in elist])
                    st = r2.row_stats(nets, runs, ts_list, mid, pairs)
                    if st is None:
                        continue
                    ok = (st["mean"] > 0 and st["n"] >= 100 and st["h1"] > 0
                          and st["h2"] > 0 and st["ex_top_mean"] > 0)
                    rows.append(dict(goal=goal, width=w, cap=cap, T=T,
                                     ok=bool(ok), **{k: st[k] for k in
                                                     ("n", "mean", "med",
                                                      "win", "h1", "h2",
                                                      "ex_top_mean", "worst")}))
    (OUT / "round3_plateau.json").write_text(json.dumps(rows, indent=1))
    pos = [r for r in rows if r["mean"] > 0]
    big = [r for r in rows if r["n"] >= 100]
    ok = [r for r in rows if r["ok"]]
    print(f"  rows searched {len(rows)}; positive mean {len(pos)}; "
          f"100+ trades {len(big)}; positive mean with 100+ trades "
          f"{sum(1 for r in pos if r['n'] >= 100)}; pass both halves + no top "
          f"coin {len(ok)}")
    for T in Ts:
        sub = [r for r in rows if r["T"] == T]
        print(f"  T={T}h: {len(sub)} rows, positive "
              f"{sum(1 for r in sub if r['mean'] > 0)}, pass {sum(1 for r in sub if r['ok'])}")
    for cap in caps:
        sub = [r for r in rows if r["cap"] == cap and r["n"] >= 100]
        print(f"  cap {100*cap:.1f}%: {len(sub)} rows, mean of means "
              f"{np.mean([r['mean'] for r in sub]):+.2f}, positive "
              f"{sum(1 for r in sub if r['mean']>0)}")
    # a block view at T=168, goal 2.0
    print("\n  block at T=168, goal $2.00 (rows = trail, cols = cap):")
    for w in widths:
        cells = []
        for cap in caps:
            m = [r for r in rows if r["T"] == 168 and r["goal"] == 2.0
                 and r["width"] == w and r["cap"] == cap][0]
            cells.append(f"{m['mean']:+6.2f}")
        print(f"    trail {100*w:.1f}%: " + " ".join(cells))
    print("  block at T=168, cap 4% (rows = goal, cols = trail):")
    for g in goals:
        cells = []
        for w in widths:
            m = [r for r in rows if r["T"] == 168 and r["goal"] == g
                 and r["width"] == w and r["cap"] == 0.04][0]
            cells.append(f"{m['mean']:+6.2f}")
        print(f"    goal ${g:.2f}: " + " ".join(cells))
    return rows


# ------------------------------------------------------------------ 2 month
def period_test(coins, t0, t1):
    print("\n=== 2. The row on its own months / periods ===")
    months = [("Sep 21-30", r2.unix("2026-09-21"), r2.unix("2026-10-01")),
              ("Oct", r2.unix("2026-10-01"), r2.unix("2026-11-01")),
              ("Nov", r2.unix("2026-11-01"), r2.unix("2026-11-30"))]
    print("  calendar months (slots must fit inside the month):")
    out = {}
    for name, a, b in months:
        tr = load_trades(coins, a, b, **ROW)
        nets = np.asarray([t["net"] for t in tr]) if tr else np.asarray([])
        out[name] = dict(n=len(tr), mean=float(nets.mean()) if len(nets) else 0,
                         total=float(nets.sum()) if len(nets) else 0,
                         win=float(100 * (nets > 0).mean()) if len(nets) else 0)
        print(f"    {name:<12} {len(tr):>4} trades  mean "
              f"{(nets.mean() if len(nets) else 0):>+7.2f}  total "
              f"{(nets.sum() if len(nets) else 0):>+8.2f}  win "
              f"{(100*(nets>0).mean() if len(nets) else 0):>5.1f}%"
              + ("   under 100 trades" if len(tr) < 100 else ""))
    print("  four equal periods of 17.5 days:")
    cuts = [t0 + i * (t1 - t0) / 4 for i in range(5)]
    for i in range(4):
        tr = load_trades(coins, cuts[i], cuts[i + 1], **ROW)
        nets = np.asarray([t["net"] for t in tr]) if tr else np.asarray([])
        lbl = f"{datetime.fromtimestamp(cuts[i], timezone.utc):%d %b}"
        print(f"    {lbl:<12} {len(tr):>4} trades  mean "
              f"{(nets.mean() if len(nets) else 0):>+7.2f}  total "
              f"{(nets.sum() if len(nets) else 0):>+8.2f}  win "
              f"{(100*(nets>0).mean() if len(nets) else 0):>5.1f}%"
              + ("   under 100 trades" if len(tr) < 100 else ""))
        out[lbl] = dict(n=len(tr), mean=float(nets.mean()) if len(nets) else 0)
    (OUT / "round3_periods.json").write_text(json.dumps(out, indent=1))
    return out


# ------------------------------------------------------------------ 3 coins
def coin_test(trades, t0, t1, coins):
    print("\n=== 3. Coin test ===")
    print(f"  {'row':<28}{'trd':>6}{'mean':>8}{'median':>8}{'win%':>7}"
          f"{'h1':>8}{'h2':>8}{'ex-top':>8}{'top':>8}{'share':>6}")
    stats(trades, t0, t1, "all 13 coins")
    sub = [t for t in trades if t["pair"] not in ("NEARUSD", "HYPEUSD")]
    stats(sub, t0, t1, "drop NEAR+HYPE")
    out = {}
    for c in coins:
        sub = [t for t in trades if t["pair"] != c["pair"]]
        s = stats(sub, t0, t1, f"drop {c['pair']}")
        out[c["pair"]] = s
    pos = sum(1 for v in out.values() if v and v["mean"] > 0)
    print(f"  rows positive with one coin dropped: {pos} of {len(out)}")
    (OUT / "round3_coins.json").write_text(json.dumps(out, indent=1))
    return out


# ------------------------------------------------------------------ 4 losses
def losses(coins, trades, t0, t1):
    print("\n=== 4. The three big losses ===")
    bad = sorted([t for t in trades if t["net"] < -30], key=lambda t: t["net"])
    for t in bad:
        c = [x for x in coins if x["pair"] == t["pair"]][0]
        stamps = np.asarray(c["stamps"], float)
        px = np.asarray(c["px"], float)
        j = int(np.searchsorted(stamps, t["ts"], side="left"))
        k = int(np.searchsorted(stamps, t["exit_ts"], side="right")) - 1
        entry = float(px[j])
        exitp = float(px[k])
        lo = float(px[j:k + 1].min())
        hi = float(px[j:k + 1].max())
        print(f"  {t['pair']}  entry {day(t['ts'])}  @ {entry:.6g}")
        print(f"    exit print {day(t['exit_ts'])} @ {exitp:.6g}  "
              f"({100*(exitp/entry-1):+.3f}% from entry), kind {t['kind']}")
        print(f"    move from entry: low {100*(lo/entry-1):+.3f}%, "
              f"high {100*(hi/entry-1):+.3f}%")
        print(f"    net ${t['net']:+.2f} = {100*(exitp/entry-1):+.3f}% x $1,000 "
              f"- $0.80 fee; cap was -4.000% = -$40.00, so the extra is "
              f"${t['net'] + 40.0:+.2f} ({100*(exitp/entry+0.04):+.3f}% "
              f"through the cap)")
    return [dict(pair=t["pair"], ts=t["ts"], exit_ts=t["exit_ts"],
                 net=t["net"]) for t in bad]


# ------------------------------------------------------------------ 6 contest
def contest(trades, start_book, slot_counts, t0, t1, risk_budget=0.01,
            cap=0.04):
    """One pass through the tape. Each contest: book = start_book, size =
    risk_budget/cap of the book per trade, pass at +12%, fail at -3%, no time
    limit. Trades in time order, at most `slots` open at once."""
    size_frac = min(1.0, risk_budget / cap)      # 25%
    events = []
    for i, t in enumerate(trades):
        events.append((t["ts"], 1, i))
        events.append((t["exit_ts"], 0, i))
    events.sort()
    res = {}
    for slots in slot_counts:
        book = start_book
        start = start_book
        active = {}
        contests = []
        cur = None
        taken = 0
        for ts, kind, i in events:
            if kind == 1:                        # entry
                if cur is None:
                    cur = dict(start_ts=ts, book=start)
                    book = start
                    active = {}
                if len(active) >= slots:
                    continue
                t = trades[i]
                notional = size_frac * book
                active[i] = notional
                taken += 1
            else:                                # exit
                if i not in active:
                    continue
                notional = active.pop(i)
                pnl = trades[i]["r"] * notional - fees.round_trip() * notional
                book += pnl
                if book >= start * 1.12:
                    contests.append(dict(end="pass", ts=ts,
                                         days=(ts - cur["start_ts"]) / 86400,
                                         book=book))
                    cur = None
                    active = {}
                elif book <= start * 0.97:
                    contests.append(dict(end="fail", ts=ts,
                                         days=(ts - cur["start_ts"]) / 86400,
                                         book=book))
                    cur = None
                    active = {}
        if cur is not None:
            contests.append(dict(end="unfin", ts=t1,
                                 days=(t1 - cur["start_ts"]) / 86400,
                                 book=book))
        passes = [c for c in contests if c["end"] == "pass"]
        fails = [c for c in contests if c["end"] == "fail"]
        unf = [c for c in contests if c["end"] == "unfin"]
        days = [c["days"] for c in passes]
        weeks = (t1 - t0) / 86400 / 7
        dec = max(1, len(passes) + len(fails))
        res[slots] = dict(contests=len(contests), passed=len(passes),
                          failed=len(fails), unfin=len(unf),
                          pass_rate=100 * len(passes) / dec,
                          floor_rate=100 * len(fails) / dec,
                          trades=taken, per_week=taken / weeks,
                          days_med=(float(np.median(days)) if days else None),
                          days_mean=(float(np.mean(days)) if days else None))
    return res


def main():
    t0, t1 = r2.unix(r2.T0), r2.unix(r2.T1)
    tt = time.time()
    coins = [r2.load_coin(p, t0, t1) for p in r2.PAIRS]
    print(f"loaded {len(coins)} coins in {time.time()-tt:.0f}s", flush=True)
    trades = load_trades(coins, t0, t1, **ROW)
    print(f"row trades: {len(trades)}", flush=True)

    plateau(coins, t0, t1)
    period_test(coins, t0, t1)
    coin_test(trades, t0, t1, coins)
    losses(coins, trades, t0, t1)

    print("\n=== 5. Sizing at a 1% per-trade risk cap (size 25%) ===")
    nets = np.asarray([t["net"] for t in trades])
    m, w = float(nets.mean()), float(nets.min())
    print(f"  {'tier':<10}{'book':>9}{'notional':>10}{'mean/trade':>12}"
          f"{'worst trade':>13}{'risk/trade':>12}{'floor concur':>13}")
    for name, book, fee in TIERS:
        f = 0.25 * book / STAKE
        print(f"  {name:<10}{book:>9,.0f}{0.25*book:>10,.0f}{m*f:>12.2f}"
              f"{w*f:>13.2f}{0.01*book:>12.0f}{3.0:>13.1f}")

    print("\n=== 6. Contest simulation (1% risk cap, 25% size, real rules) ===")
    print(f"  {'tier':<10}{'slots':>6}{'contests':>9}{'pass':>5}{'fail':>5}"
          f"{'unfin':>6}{'pass%':>7}{'floor%':>7}{'trades':>7}{'/week':>7}"
          f"{'days med':>9}{'days mean':>10}")
    allres = {}
    for name, book, fee in TIERS:
        r = contest(trades, book, (1, 3, 5, 8), t0, t1)
        allres[name] = r
        for slots in (1, 3, 5, 8):
            x = r[slots]
            dm = "-" if x["days_med"] is None else f"{x['days_med']:.0f}"
            da = "-" if x["days_mean"] is None else f"{x['days_mean']:.0f}"
            print(f"  {name:<10}{slots:>6}{x['contests']:>9}{x['passed']:>5}"
                  f"{x['failed']:>5}{x['unfin']:>6}{x['pass_rate']:>7.0f}"
                  f"{x['floor_rate']:>7.0f}{x['trades']:>7}"
                  f"{x['per_week']:>7.1f}{dm:>9}{da:>10}")
    (OUT / "round3_contest.json").write_text(json.dumps(allres, indent=1))
    (OUT / "round3_trades.json").write_text(json.dumps(trades))


if __name__ == "__main__":
    main()
