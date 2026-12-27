"""Little brother entry sweep across bigger moves, exits, and cost rows.

Paper test only. Read-only on all live bot and Scout files. No live rule,
book, bot, scanner, cache, DB, or push is touched.

Shape held fixed:
  * Watch-list entry, one position, 35% ticket, $50 minimum, start $381.25.
  * Honest 1m engine, one-position strongest mover, completed 15m BTC close
    above rising 20 EMA, 90m same-coin duplicate-buy cooldown.
  * Entry sweep: +2.50%/24m baseline; +4/+5/+8/+12% over 24m;
    +2.50/+5% over 12m; then the best two entries also gated on price now
    above price 60m ago.
  * Exit grid: goals +1.50/+2.00/+3.00/+5.00%; stops -1.25/-1.50/-2.50%;
    holds 180/240/720 minutes.
  * Cost rows: 0.80% round trip (real Pro maker), plus 1.60% and 0.26%
    reference rows, charged on entry and exit.
  * Both tapes: newest 15-coin tape (primary) and whole-year 13-coin
    cross-check; each tape split into two equal time halves and each half
    run on its own from $381.25. A row qualifies only when net > 0 in the
    first and second half of BOTH tapes.

Usage: python little_brother_entry_sweep_2026_12_24.py
"""
from __future__ import annotations

import collections
import importlib.util
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
BASE_PATH = ROOT / "little_brother_jump_table_2026_12_24.py"
OUT_JSON = ROOT / "little_brother_entry_sweep_2026_12_24.json"
OUT_MD = ROOT / "LITTLE_BROTHER_ENTRY_SWEEP_2026_12_24.md"

EXIT_GOALS = [0.0150, 0.0200, 0.0300, 0.0500]
EXIT_STOPS = [0.0125, 0.0150, 0.0250]
EXIT_HOLDS = [180, 240, 720]
COSTS = [
    (0.0080, "0.80%", "real Pro maker round trip"),
    (0.0160, "1.60%", "reference: today's market / Instant Buy estimate"),
    (0.0026, "0.26%", "reference: low-fee taker estimate"),
]
ENTRY_DEFS = [
    {"key": "base_2.5_24", "label": "+2.50% / 24m (today's baseline)", "lookback": 24, "threshold": 0.0250, "trend": False},
    {"key": "plus4_24", "label": "+4.00% / 24m", "lookback": 24, "threshold": 0.0400, "trend": False},
    {"key": "plus5_24", "label": "+5.00% / 24m", "lookback": 24, "threshold": 0.0500, "trend": False},
    {"key": "plus8_24", "label": "+8.00% / 24m", "lookback": 24, "threshold": 0.0800, "trend": False},
    {"key": "plus12_24", "label": "+12.00% / 24m", "lookback": 24, "threshold": 0.1200, "trend": False},
    {"key": "plus2.5_12", "label": "+2.50% / 12m", "lookback": 12, "threshold": 0.0250, "trend": False},
    {"key": "plus5_12", "label": "+5.00% / 12m", "lookback": 12, "threshold": 0.0500, "trend": False},
]


def load_base():
    spec = importlib.util.spec_from_file_location("lb_base_entry_sweep", str(BASE_PATH))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def usd(x):
    x = float(x)
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def pct(x, nd=3):
    return "-" if x is None else f"{float(x):+.{nd}f}%"


def btc_gate_minute_gap_safe(btc_arr, n):
    """Completed 15m BTC close above rising 20-period EMA, with gaps carried.

    A single missing 15m bucket must not poison every later EMA value.
    Empty buckets carry the last valid BTC close forward.
    """
    C, valid = btc_arr["C"], btc_arr["valid"]
    nb = n // 15
    bclose = np.full(nb, np.nan)
    for b in range(nb):
        sl = slice(b * 15, (b + 1) * 15)
        vv = valid[sl] & np.isfinite(C[sl]) & (C[sl] > 0)
        if vv.any():
            bclose[b] = C[sl][np.flatnonzero(vv)[-1]]
    last = np.nan
    for b in range(nb):
        if np.isfinite(bclose[b]):
            last = bclose[b]
        elif np.isfinite(last):
            bclose[b] = last
    ema = np.full(nb, np.nan)
    period = 20
    k = 2.0 / (period + 1.0)
    if nb >= period and np.isfinite(bclose[:period]).all():
        ema[period - 1] = bclose[:period].mean()
        for i in range(period, nb):
            if np.isfinite(bclose[i]):
                ema[i] = (bclose[i] - ema[i - 1]) * k + ema[i - 1]
    gate_b = np.zeros(nb, dtype=bool)
    gate_b[period:] = (
        np.isfinite(bclose[period:]) & np.isfinite(ema[period:])
        & (bclose[period:] > ema[period:])
        & (ema[period:] > ema[period - 1:-1])
    )
    last_b = (np.arange(n) + 1) // 15 - 1
    g = np.zeros(n, dtype=bool)
    ok = last_b >= period
    g[ok] = gate_b[last_b[ok]]
    return g


def build_entry_events(data, coins, gate, n, lookback, threshold, trend):
    by_t = collections.defaultdict(list)
    for c in coins:
        a = data[c]
        C, valid = a["C"], a["valid"]
        move = np.full(n, np.nan)
        if n > lookback:
            prev = C[:-lookback]
            ok = valid[lookback:] & valid[:-lookback] & np.isfinite(prev) & (prev > 0) \
                & np.isfinite(C[lookback:]) & (C[lookback:] > 0)
            move[lookback:] = np.where(
                ok, C[lookback:] / np.where(prev > 0, prev, 1.0) - 1.0, np.nan)
        cond = np.isfinite(move) & (move >= threshold) & gate
        if trend:
            tr = np.zeros(n, dtype=bool)
            if n > 60:
                tr[60:] = valid[60:] & valid[:-60] & np.isfinite(C[60:]) \
                    & np.isfinite(C[:-60]) & (C[60:] > C[:-60])
            cond &= tr
        cand = np.flatnonzero(cond)
        cand = cand[cand >= lookback]
        for t in cand:
            by_t[int(t)].append((c, float(move[int(t)])))
    return by_t, sorted(by_t.keys())


def slice_data(data, lo, hi):
    out = {}
    for c, a in data.items():
        out[c] = {k: a[k][lo:hi] for k in ("O", "H", "L", "C", "V", "valid")}
        out[c]["bars"] = int(a["valid"][lo:hi].sum())
    return out


def slice_events(by_t, times, lo, hi):
    b = {}
    ts = []
    for t in times:
        if lo <= t < hi:
            tt = t - lo
            b[tt] = by_t[t]
            ts.append(tt)
    return b, sorted(ts)


def prep_day_info(t_start, n, tz=timezone.utc):
    ends = []
    dates = []
    prev_d = None
    for i in range(n):
        d = datetime.fromtimestamp(t_start + 60 * i, tz).date()
        if prev_d is not None and d != prev_d:
            ends.append(i - 1)
            dates.append(str(prev_d))
        prev_d = d
    if prev_d is not None:
        ends.append(n - 1)
        dates.append(str(prev_d))
    return {"ends": np.asarray(ends, dtype=np.int64), "dates": dates}


def day_stats(eq, day_info, start_bal):
    closes = eq[day_info["ends"]]
    if len(closes) == 0:
        return {"days": 0, "down_days": 0, "worst_day": None,
                "min_day_close": start_bal,
                "ever_below_start_on_day_close": False}
    prev = np.concatenate(([start_bal], closes[:-1]))
    chg = closes - prev
    down = chg < -1e-9
    iw = int(np.argmin(chg))
    worst = None
    if chg[iw] < -1e-9:
        worst = {
            "date": day_info["dates"][iw],
            "close": round(float(closes[iw]), 4),
            "change_usd": round(float(chg[iw]), 4),
            "change_pct": round(float(chg[iw] / prev[iw] * 100.0) if prev[iw] > 0 else 0.0, 4),
        }
    return {
        "days": int(len(closes)),
        "down_days": int(down.sum()),
        "worst_day": worst,
        "min_day_close": round(float(np.min(closes)), 2),
        "ever_below_start_on_day_close": bool(np.any(closes < start_bal - 1e-9)),
    }


def quick_metrics(result, base):
    tr = result["trades"]
    final = float(result["final"])
    pnls = [t["pnl"] for t in tr]
    nets = [t["net_pct"] for t in tr]
    wins = sum(1 for t in tr if t["win"])
    return {
        "trades": len(tr),
        "wins": wins,
        "win_rate_pct": round(100.0 * wins / len(tr), 2) if tr else 0.0,
        "mean_net_pct": round(float(np.mean(nets)), 4) if nets else 0.0,
        "mean_net_usd": round(float(np.mean(pnls)), 4) if pnls else 0.0,
        "net_usd": round(final - base.START_BAL, 2),
        "final_balance": round(final, 2),
        "worst_single_loss_usd": round(float(np.min(pnls)), 2) if pnls else 0.0,
        "worst_loss_streak": base.max_loss_streak(tr),
        "outcomes": dict(collections.Counter(t["reason"] for t in tr)),
    }


def run_segment(base, ctx, entry_key, params, cost_rt, segname):
    base.FEE_SIDE = cost_rt / 2.0
    seg_data, b, ts, nseg = ctx["entry_events"][entry_key][segname]
    return base.simulate_portfolio(
        seg_data, ctx["coins"], b, ts, params, nseg, ctx["coin_order"],
        t_start=0)


def full_metrics(base, ctx, entry_key, params, cost_rt):
    result = run_segment(base, ctx, entry_key, params, cost_rt, "full")
    m = quick_metrics(result, base)
    eq = base.equity_curve(result, ctx["data"], ctx["minutes"])
    m["daily_utc"] = day_stats(eq, ctx["day_info_utc"], base.START_BAL)
    return m


def build_entry_segments(ctx, ed):
    by_t, times = build_entry_events(
        ctx["data"], ctx["coins"], ctx["gate"], ctx["minutes"],
        ed["lookback"], ed["threshold"], ed["trend"])
    mid = ctx["minutes"] // 2
    bounds = {"full": (0, ctx["minutes"]), "h1": (0, mid), "h2": (mid, ctx["minutes"])}
    out = {}
    for sname, (lo, hi) in bounds.items():
        b, ts = slice_events(by_t, times, lo, hi)
        out[sname] = (ctx["seg_data"][sname], b, ts, hi - lo)
    return out


def add_rows_for_entry(base, ctxs, ed, rows):
    exit_params = []
    for goal in EXIT_GOALS:
        for stop in EXIT_STOPS:
            for hold in EXIT_HOLDS:
                exit_params.append({
                    "goal": goal, "stop": stop, "hold": hold,
                    "label": (f"goal +{goal*100:.2f}% / stop -{stop*100:.2f}% / "
                              f"hold {hold}m"),
                    "goal_pct": goal * 100.0, "stop_pct": stop * 100.0,
                })
    for key in ("B", "A"):
        ctxs[key]["entry_events"][ed["key"]] = build_entry_segments(ctxs[key], ed)
    for cost_rt, cost_label, cost_note in COSTS:
        for ex in exit_params:
            params = {"goal": ex["goal"], "stop": ex["stop"], "hold": ex["hold"],
                      "label": ex["label"]}
            row = {
                "entry_key": ed["key"], "entry_label": ed["label"],
                "trend_gated": bool(ed["trend"]),
                "goal_pct": ex["goal_pct"], "stop_pct": ex["stop_pct"],
                "hold_min": ex["hold"], "exit_label": ex["label"],
                "cost_pct": cost_rt * 100.0, "cost_label": cost_label,
                "cost_note": cost_note,
            }
            for tk in ("B", "A"):
                for sname in ("h1", "h2"):
                    r = run_segment(base, ctxs[tk], ed["key"], params, cost_rt, sname)
                    row[f"{tk}_{sname}"] = quick_metrics(r, base)
            nets = [row[f"{tk}_{s}"]["net_usd"] for tk in ("B", "A") for s in ("h1", "h2")]
            row["half_nets"] = nets
            row["n_pos_halves"] = sum(1 for x in nets if x > 0)
            row["combined_half_net"] = round(sum(nets), 2)
            row["min_half_net"] = round(min(nets), 2)
            row["max_half_net"] = round(max(nets), 2)
            row["qualifies"] = row["n_pos_halves"] == 4
            rows.append(row)


def write_report(doc):
    B = doc["tapes"]["B"]
    A = doc["tapes"]["A"]
    rows = doc["rows"]
    qual = doc["qualifying"]
    lines = []
    L = lines.append
    L("# Little brother entry sweep — bigger moves, exits, and cost (2026-12-24)")
    L("")
    L("Paper test only. Read-only on all live bot and Scout files. No live rule, book, bot, scanner, cache, DB or push was changed.")
    L("")
    L("## Rules held fixed")
    L("")
    L("- **Shape:** watch-list entry, one position, 35% ticket, $50 minimum, start $381.25; strongest mover; completed 15-minute BTC close above a rising 20-period EMA; 90-minute same-coin duplicate-buy cooldown.")
    L("- **Entry sweep (each on its own):** +2.50% over 24m (today's baseline); +4%, +5%, +8%, +12% over 24m; +2.50% and +5% over 12m. The best two entries by combined four-half net at 0.80% (best exit row per entry) were rerun with a 1-hour up-trend gate: price now above price 60 minutes ago.")
    L("- **Exit grid:** goals +1.50%, +2.00%, +3.00%, +5.00%; stops -1.25%, -1.50%, -2.50%; holds 180, 240, 720 minutes. Stop wins a same-minute tie.")
    L("- **Cost rows:** 0.80% round trip is the real Pro maker case; 1.60% and 0.26% are reference rows. Cost is charged on entry and exit, not taken out of the price the bot sees.")
    L("- **Half test:** each tape is split into two equal time halves at its midpoint. Every half is run on its own from $381.25. A row qualifies only if net > 0 in H1 and H2 of BOTH tapes (four positive half-runs).")
    L("- **Fills:** honest 1-minute engine. Stop fills at min(bar open, stop), goal at max(bar open, goal), hold exits at the close of the last hold minute (or last close at tape end).")
    L("- **Watch list:** no stored historical Scout watch list exists; all coins with dense 1-minute history are eligible. Confirm this if the live watch-list filter must be replayed.")
    L("- **BTC gate gaps:** an empty 15-minute BTC bucket carries the last valid close forward so a missing minute does not poison the EMA for the rest of the tape.")
    L("")
    L("## Data")
    L("")
    L(f"- Newest minute: **{doc['newest_minute_utc']} UTC**.")
    L("- Sources (read-only): `race_bars_combined_2026_01_01_now.npz`, `ohlcv_cache.db` ohlcv1m, `sandbox_new_coins_2026_12_22.db` (missing minutes only).")
    L(f"- **Tape B (newest 15 coins):** {B['start_utc']} -> {B['end_utc']} UTC, {B['minutes']} minutes ({B['minutes']/1440:.2f} days): {', '.join(B['coins'])}.")
    L(f"- **Tape A (whole-year 13 coins):** {A['start_utc']} -> {A['end_utc']} UTC, {A['minutes']} minutes ({A['minutes']/1440:.2f} days): {', '.join(A['coins'])}.")
    L(f"- **Coins left out of the 54 contest coins:** {len(B['left_out'])}; table at the end.")
    L("")
    L("## Entry sweep and trend selection")
    L("")
    L("| Entry | Best exit at 0.80% | B H1/H2 nets | A H1/H2 nets | Positive halves | Combined half net | Selected for trend gate |")
    L("|---|---|---|---|---:|---:|---|")
    sel_keys = {x["key"] for x in doc["trend_entries_selected"]}
    for ed in [e for e in doc["entry_defs"] if not e.get("trend")]:
        cand = [r for r in rows if r["entry_key"] == ed["key"]
                and abs(r["cost_pct"] - 0.80) < 1e-9]
        if not cand:
            continue
        best = max(cand, key=lambda r: (r["combined_half_net"], r["min_half_net"]))
        L(f"| {ed['label']} | {best['exit_label']} | {usd(best['B_h1']['net_usd'])} / {usd(best['B_h2']['net_usd'])} | "
          f"{usd(best['A_h1']['net_usd'])} / {usd(best['A_h2']['net_usd'])} | {best['n_pos_halves']}/4 | "
          f"{usd(best['combined_half_net'])} | {'yes' if ed['key'] in sel_keys else 'no'} |")
    L("")
    sel_names = ", ".join(x["label"] for x in doc["trend_entries_selected"])
    L(f"Trend-gated entries built from the best two: **{sel_names}** (each requires close now > close 60 minutes ago).")
    L("")
    L("## Qualifying rows — positive on both halves of both tapes, best first")
    L("")
    if not qual:
        L("**No tested row is positive on both halves of both tapes at any of the three cost rows.**")
        L("")
    else:
        L("Sorted by the weakest of the four half-runs (min half net), then by combined four-half net. Each qualifying row has one line per tape with full-tape numbers.")
        L("")
        L("| Rank | Entry | Exit | Cost | Four half nets (B H1/H2 · A H1/H2) | Tape | Trades | Win rate after cost | Mean per trade | Net $ | End balance | Worst loss | Worst run | Down days (UTC) |")
        L("|---:|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for i, q in enumerate(qual, 1):
            half_txt = (f"{usd(q['B_h1']['net_usd'])}/{usd(q['B_h2']['net_usd'])} · "
                        f"{usd(q['A_h1']['net_usd'])}/{usd(q['A_h2']['net_usd'])}")
            for tk, tname in (("B", "Newest 15"), ("A", "Whole-year 13")):
                full = q["full"][tk]
                d = full["daily_utc"]
                L(f"| {i} | {q['entry_label']} | {q['exit_label']} | {q['cost_label']} | {half_txt} | {tname} | "
                  f"{full['trades']} | {full['win_rate_pct']:.1f}% | {pct(full['mean_net_pct'])} | "
                  f"{usd(full['net_usd'])} | {usd(full['final_balance'])} | "
                  f"{usd(full['worst_single_loss_usd'])} | {full['worst_loss_streak']} | "
                  f"{d['down_days']} of {d['days']} |")
        L("")
    quals_080 = [q for q in qual if abs(q["cost_pct"] - 0.80) < 1e-9]
    L(f"Counts by cost: 0.80%: {len(quals_080)}; 1.60%: {len([q for q in qual if abs(q['cost_pct'] - 1.60) < 1e-9])}; 0.26%: {len([q for q in qual if abs(q['cost_pct'] - 0.26) < 1e-9])}.")
    L("")
    if not quals_080:
        cl = doc["closest_080"]
        L("## Closest row at the real 0.80% cost")
        L("")
        L(f"No row is positive on both halves of both tapes at 0.80% round trip. The closest row is **{cl['entry_label']} / {cl['exit_label']}** at 0.80%: it was positive in **{cl['n_pos_halves']}/4** half-runs (B H1/H2 {usd(cl['B_h1']['net_usd'])} / {usd(cl['B_h2']['net_usd'])}; A H1/H2 {usd(cl['A_h1']['net_usd'])} / {usd(cl['A_h2']['net_usd'])}).")
        L("")
        for tk, tname in (("B", "Newest 15"), ("A", "Whole-year 13")):
            full = cl["full"][tk]
            d = full["daily_utc"]
            L(f"- **{tname}:** {full['trades']} trades, win rate {full['win_rate_pct']:.1f}%, mean {pct(full['mean_net_pct'])} per trade, net {usd(full['net_usd'])}, end {usd(full['final_balance'])}, worst loss {usd(full['worst_single_loss_usd'])}, worst run {full['worst_loss_streak']}, down days {d['down_days']} of {d['days']}.")
        L("")
        if cl.get("cost_needed_pct") is not None:
            L(f"What it would need: it needs round-trip cost at or below **{cl['cost_needed_pct']:.2f}%** (about {cl['cost_needed_side_pct']:.2f}% each side) to turn all four half-runs positive; that is {cl['cost_cut_pct_points']:.2f} percentage points below the real 0.80% Pro maker cost.")
        else:
            L("What it would need: even at zero cost it is not positive in all four half-runs, so it needs a different entry/exit or filter, not just a lower fee.")
        L("")
    # plain line at end
    if quals_080:
        best0 = quals_080[0]
        plain = (f"Yes: {len(quals_080)} row(s) are positive on both halves of both tapes at the real 0.80% Pro maker cost; "
                 f"best is {best0['entry_label']} with {best0['exit_label']} (combined four-half net {usd(best0['combined_half_net'])}; "
                 f"whole-year net {usd(best0['full']['A']['net_usd'])}).")
    else:
        cl = doc["closest_080"]
        if cl.get("cost_needed_pct") is not None:
            plain = (f"No row is positive on both halves of both tapes at the real 0.80% round trip; the closest is "
                     f"{cl['entry_label']} with {cl['exit_label']} ({cl['n_pos_halves']}/4 positive halves), which needs "
                     f"round-trip cost at or below {cl['cost_needed_pct']:.2f}% to qualify.")
        else:
            plain = (f"No row is positive on both halves of both tapes at the real 0.80% round trip; the closest is "
                     f"{cl['entry_label']} with {cl['exit_label']} ({cl['n_pos_halves']}/4 positive halves), "
                     f"which even at zero cost is not positive in all four, so it needs a different entry/exit or filter, not just a lower fee.")
    doc["plain_line"] = plain
    L("## Plain line")
    L("")
    L(plain)
    L("")
    L("## Coins left out")
    L("")
    L(f"{len(B['left_out'])} of the 54 contest coins lack dense 1-minute history over 2026-10-13 -> newest (99% of minutes needed).")
    L("")
    L("| Coin | Why left out |")
    L("|---|---|")
    for x in B["left_out"]:
        L(f"| {x['coin']} | {x['why']} |")
    L("")
    L("Engine caveats: no stored historical watch list; flat-filled tape minutes are valid only where the source marks them; entries enter at the signal-minute close; exits use the first 1m high/low tap inside the hold; an open trade at tape end is marked at last valid close; each half starts fresh at $381.25 with the same ticket and one-position rule.")
    L("")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    t0 = time.time()
    base = load_base()
    # Segment starts have no artificial extra warmup beyond the entry's own
    # lookback; candidate events already require their lookback bars.
    base.ENTRY_LOOKBACK = 0
    coins54 = base.contest_coins_54()
    assert len(coins54) == 54, len(coins54)
    tape = base.load_tape()
    live_rng = base.db_ranges(base.LIVE_DB)
    new_rng = base.db_ranges(base.NEW_DB)
    max_ts_all = max([v[2] for v in live_rng.values()]
                     + [base.T0_A + 60 * (next(iter(tape.values()))["n"] - 1)])
    t_end = ((max_ts_all // 60) - 2) * 60
    print(f"newest minute {base.iso(t_end)} UTC; loading ts ...", flush=True)
    live_ts = base.db_ts(base.LIVE_DB, coins54)
    new_ts = base.db_ts(base.NEW_DB, coins54)
    print(f"ts loaded ({time.time()-t0:.1f}s)", flush=True)
    ctxs = {}
    for key, t_start in (("B", base.T0_B), ("A", base.T0_A)):
        minutes = int((t_end - t_start) // 60) + 1
        tape_end_ts = base.T0_A + 60 * next(iter(tape.values()))["n"]
        eligible, left_out = base.build_eligible_and_left_out(
            coins54, tape, live_ts, new_ts, live_rng, new_rng, t_end, t_start,
            minutes, tape_end_ts)
        print(f"Tape {key}: {len(eligible)} coins: {' '.join(eligible)}", flush=True)
        need_live = [c for c in eligible if c in live_rng]
        need_new = [c for c in eligible if c in new_rng]
        live_bars = base.load_db_bars(base.LIVE_DB, need_live)
        new_bars = base.load_db_bars(base.NEW_DB, need_new)
        data = base.build_arrays(eligible, t_start, minutes, tape, live_bars,
                                 new_bars, base.T0_A)
        gate = btc_gate_minute_gap_safe(data["BTCUSD"], minutes)
        mid = minutes // 2
        seg_data = {
            "full": data,
            "h1": slice_data(data, 0, mid),
            "h2": slice_data(data, mid, minutes),
        }
        day_info = prep_day_info(t_start, minutes, timezone.utc)
        ctxs[key] = {
            "tape_key": key, "t_start": t_start, "t_end": t_end,
            "minutes": minutes, "mid": mid, "coins": eligible,
            "left_out": left_out if key == "B" else None,
            "gate": gate, "data": data, "seg_data": seg_data,
            "coin_order": {c: i for i, c in enumerate(eligible)},
            "day_info_utc": day_info, "entry_events": {},
        }
        print(f"Tape {key} data ready ({time.time()-t0:.1f}s)", flush=True)

    rows = []
    for ed in ENTRY_DEFS:
        add_rows_for_entry(base, ctxs, ed, rows)
        print(f"Entry {ed['label']} done ({time.time()-t0:.1f}s)", flush=True)
    # Pick best two entries by their best exit row's combined four-half net at 0.80%.
    scores = {}
    for ed in ENTRY_DEFS:
        cand = [r for r in rows if r["entry_key"] == ed["key"]
                and abs(r["cost_pct"] - 0.80) < 1e-9]
        best = max(cand, key=lambda r: (r["combined_half_net"], r["min_half_net"]))
        scores[ed["key"]] = best
    best_two_defs = sorted(ENTRY_DEFS,
                           key=lambda ed: (scores[ed["key"]]["combined_half_net"],
                                           scores[ed["key"]]["min_half_net"]),
                           reverse=True)[:2]
    trend_selected = []
    trend_defs = []
    for ed in best_two_defs:
        td = dict(ed)
        td["key"] = "trend_" + ed["key"]
        td["label"] = "Trend-gated " + ed["label"] + " (price now > price 60m ago)"
        td["trend"] = True
        trend_defs.append(td)
        b = scores[ed["key"]]
        trend_selected.append({
            "key": ed["key"], "label": ed["label"],
            "best_exit": b["exit_label"],
            "combined_half_net": b["combined_half_net"],
            "n_pos_halves": b["n_pos_halves"],
        })
    print(f"Trend-gated entries: {[d['label'] for d in trend_defs]} ({time.time()-t0:.1f}s)", flush=True)
    for td in trend_defs:
        add_rows_for_entry(base, ctxs, td, rows)
        print(f"Entry {td['label']} done ({time.time()-t0:.1f}s)", flush=True)

    qual = [r for r in rows if r["qualifies"]]
    qual.sort(key=lambda r: (r["min_half_net"], r["combined_half_net"]), reverse=True)
    # Full-tape details (with daily checks) for every qualifying row.
    for q in qual:
        params = {"goal": q["goal_pct"] / 100.0, "stop": q["stop_pct"] / 100.0,
                  "hold": q["hold_min"], "label": q["exit_label"]}
        q["full"] = {tk: full_metrics(base, ctxs[tk], q["entry_key"], params,
                                      q["cost_pct"] / 100.0)
                     for tk in ("B", "A")}
        print(f"Full metrics qualified {q['entry_label']} | {q['exit_label']} | cost {q['cost_label']} ({time.time()-t0:.1f}s)", flush=True)

    qual_080 = [r for r in qual if abs(r["cost_pct"] - 0.80) < 1e-9]
    closest = None
    if not qual_080:
        rows_080 = [r for r in rows if abs(r["cost_pct"] - 0.80) < 1e-9]
        rows_080.sort(key=lambda r: (r["n_pos_halves"], r["min_half_net"],
                                     r["combined_half_net"]), reverse=True)
        closest = dict(rows_080[0])
        params = {"goal": closest["goal_pct"] / 100.0,
                  "stop": closest["stop_pct"] / 100.0,
                  "hold": closest["hold_min"], "label": closest["exit_label"]}
        closest["full"] = {tk: full_metrics(base, ctxs[tk], closest["entry_key"],
                                             params, 0.0080) for tk in ("B", "A")}

        def all_four_positive(rt):
            for tk in ("B", "A"):
                for sname in ("h1", "h2"):
                    r = run_segment(base, ctxs[tk], closest["entry_key"], params,
                                    rt, sname)
                    if r["final"] - base.START_BAL <= 0:
                        return False
            return True

        if all_four_positive(0.0):
            lo, hi = 0.0, 0.0080
            for _ in range(16):
                mid_rt = (lo + hi) / 2.0
                if all_four_positive(mid_rt):
                    lo = mid_rt
                else:
                    hi = mid_rt
            closest["cost_needed_pct"] = round(lo * 100.0, 3)
            closest["cost_needed_side_pct"] = round(lo * 50.0, 3)
            closest["cost_cut_pct_points"] = round(0.80 - lo * 100.0, 3)
        else:
            closest["cost_needed_pct"] = None
            closest["cost_needed_side_pct"] = None
            closest["cost_cut_pct_points"] = None
        print(f"Closest 0.80 row: {closest['entry_label']} | {closest['exit_label']} | pos {closest['n_pos_halves']}/4 cost_needed={closest['cost_needed_pct']}", flush=True)

    doc = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "newest_minute_utc": base.iso(t_end),
        "rules": {
            "entry_sweep": [e["label"] for e in ENTRY_DEFS],
            "trend_gate": "price now above price 60 minutes ago; applied to best two entries",
            "trend_selection": "best two entries by highest combined four-half net of their best exit row at 0.80%",
            "exit_grid": {
                "goals_pct": [g * 100 for g in EXIT_GOALS],
                "stops_pct": [s * 100 for s in EXIT_STOPS],
                "holds_min": EXIT_HOLDS,
                "count": len(EXIT_GOALS) * len(EXIT_STOPS) * len(EXIT_HOLDS),
            },
            "cost_rows_pct": [c[0] * 100 for c in COSTS],
            "start_balance_usd": base.START_BAL,
            "ticket_pct": 35.0,
            "min_ticket_usd": base.MIN_TICKET,
            "one_position": True,
            "btc_gate": "completed 15m close above rising 20 EMA",
            "cooldown_min": 90,
            "half_test": "each tape split at midpoint; each half run independently from $381.25; qualify requires net > 0 in H1 and H2 of both tapes",
            "fills": "1m high/low taps; stop first on tie; goal fill max(open, goal); stop fill min(open, stop); hold close at t+hold",
            "watch_list": "no stored historical watch list; all dense-1m coins eligible",
        },
        "entry_defs": ENTRY_DEFS + trend_defs,
        "trend_entries_selected": trend_selected,
        "cost_rows": [[rt * 100.0, lab, note] for rt, lab, note in COSTS],
        "data": {
            "sources": [str(base.TAPE_NPZ), str(base.LIVE_DB), str(base.NEW_DB)],
            "read_only": True,
        },
        "tapes": {
            "B": {k: ctxs["B"][k] for k in ("tape_key", "t_start", "t_end", "minutes",
                                            "coins", "left_out")},
            "A": {k: ctxs["A"][k] for k in ("tape_key", "t_start", "t_end", "minutes",
                                            "coins", "left_out")},
        },
        "tapes_meta": {
            "B": {"start_utc": base.iso(ctxs["B"]["t_start"]),
                  "end_utc": base.iso(ctxs["B"]["t_end"]),
                  "minutes": ctxs["B"]["minutes"], "coins": ctxs["B"]["coins"],
                  "left_out": ctxs["B"]["left_out"]},
            "A": {"start_utc": base.iso(ctxs["A"]["t_start"]),
                  "end_utc": base.iso(ctxs["A"]["t_end"]),
                  "minutes": ctxs["A"]["minutes"], "coins": ctxs["A"]["coins"]},
        },
        "rows": rows,
        "qualifying": qual,
        "closest_080": closest,
        "plain_line": None,
    }
    # make report expect start_utc etc directly on tapes B/A
    doc["tapes"] = doc["tapes_meta"]
    write_report(doc)
    OUT_JSON.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    print(f"wrote {OUT_MD.name} and {OUT_JSON.name} ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
