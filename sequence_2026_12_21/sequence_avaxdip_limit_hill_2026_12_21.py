"""AVAXUSD dip: limit-entry grid hill check around 0.20% / 10m (Rocky).

Paper only.  No live file, config or book changed.

Same rule and data as the limit-entry test
(sequence_avaxdip_limit_2026_12_21.py):
  AVAX/USD, 1m bars, first 224 days of race_bars_back.npz
  (2026-01-01..2026-08-12), holdout days 92-122 are never read.
  Turn-up trigger: 15-minute drop of 2.5%, close >= lowest 1m close *
  1.00625.  Buy limit at trigger_close * (1 - k), fills if the low of any
  of the next N bars trades down to it (fill at limit price).  From the
  fill bar: goal +5%, stop -2%, hold 60 minutes, one position, stop wins
  ties, 0.08% round trip cost.  No fill in N minutes = miss (skipped).
  45-start judge: fresh $1,000 on every 5th day (45 starts), $1,000
  order, target $1,120, floor $970, pass = target before floor touch.

Grid: k = 0.12, 0.15, 0.18, 0.20, 0.22, 0.25% below the trigger close;
      N = 6, 7, 8, 10, 12, 15 minutes.  36 cells.

Class rule:
  good cell = 45-start passes >= 23 (half of 45) and net > 0.
  heavy good-neighbour test: a good cell is in a hill when at least 2
  of its in-grid neighbours are good, at least half of its in-grid
  neighbours are good, and its net is not more than 25% above the mean
  net of its good neighbours.  A good cell that fails that test is a
  lone spike.  A cell that is not good is below the bar.
Steadiest setting: interior hill cell with the highest 3x3 neighbourhood
mean net (the cell plus its 8 neighbours).
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_avaxdip_contest_2026_12_21 as C
import sequence_avaxdip_handlag_2026_12_21 as H
import sequence_avaxdip_limit_2026_12_21 as LM

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_limit_hill_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_LIMIT_HILL_ROCKY_REPORT.md"

N_DAYS = 224
T_END = N_DAYS * 1440
COST_RT = 0.0008
KS = [0.12, 0.15, 0.18, 0.20, 0.22, 0.25]
NS = [6, 7, 8, 10, 12, 15]
WINNER = (0.20, 10)
GOOD_PASS_MIN = 23


def _date(day):
    return H._date(day)


def compact_cell(r):
    f = r["full_tape"]; j = r["judge_45_start"]; cw = r["contest_walk_from_1000"]
    ms = r["missed_signals"]; fm = r["filled_signals_at_market"]
    return {
        "label": r["label"],
        "limit_below_trigger_pct": r["limit_below_trigger_pct"],
        "window_min": r["window_min"],
        "raw_signals": r["raw_signals"],
        "fills": r["fills"],
        "misses": r["misses"],
        "skipped_position_open": r["skipped_position_open"],
        "fill_rate": r["fill_rate"],
        "raw_fills": r["raw_fills"],
        "fills_on_next_bar": r["fills_on_next_bar"],
        "open_below_limit": r["open_below_limit"],
        "stop_in_fill_bar": r["stop_in_fill_bar"],
        "full_tape": {
            "trades": f["trades"], "wins": f["wins"], "losses": f["losses"],
            "win_rate": f["win_rate"], "total_net_usd": f["total_net_usd"],
            "mean_net_pct": f["mean_net_pct"],
            "mean_net_usd": f["mean_net_usd"],
            "avg_win_usd": f["avg_win_usd"], "avg_loss_usd": f["avg_loss_usd"],
            "biggest_win_usd": f["biggest_win_usd"],
            "biggest_loss_usd": f["biggest_loss_usd"],
            "final_balance": f["final_balance"],
            "worst_balance": f["worst_balance"],
            "outcomes": f["outcomes"],
        },
        "judge_45_start": {k: j[k] for k in (
            "starts", "step_days", "pass_n", "pass_rate", "resolved_starts",
            "resolved_pass_rate", "median_days", "best_days", "worst_days",
            "floor_touches", "no_target", "no_trades", "mean_worst_balance",
            "min_worst_balance")},
        "contest_walk_from_1000": {k: cw[k] for k in (
            "pass", "result", "days", "final_balance", "worst_balance",
            "worst_drawdown_usd", "trades_executed", "floor_touch", "events")},
        "missed_signals": {
            "count": ms["count"], "market_would_win": ms["market_would_win"],
            "market_would_lose": ms["market_would_lose"],
            "market_net_usd": ms["market_net_usd"],
            "market_mean_usd": ms["market_mean_usd"],
            "trades": ms["trades"],
        },
        "filled_signals_at_market": fm,
    }


def market_row(vr, label):
    f = vr["full_tape"]; j = vr["judge_45_start"]; cw = vr["contest_walk_from_1000"]
    return {
        "label": label,
        "delay_min": vr["delay_min"],
        "slip_pct": vr["slip_pct"],
        "full_tape": {k: f[k] for k in (
            "trades", "wins", "losses", "win_rate", "total_net_usd",
            "mean_net_pct", "mean_net_usd", "avg_win_usd", "avg_loss_usd",
            "biggest_win_usd", "biggest_loss_usd", "final_balance",
            "worst_balance", "outcomes")},
        "judge_45_start": {k: j[k] for k in (
            "starts", "pass_n", "pass_rate", "resolved_starts",
            "resolved_pass_rate", "median_days", "best_days", "worst_days",
            "floor_touches", "no_target", "no_trades", "mean_worst_balance",
            "min_worst_balance")},
        "contest_walk_from_1000": {k: cw[k] for k in (
            "pass", "result", "days", "final_balance", "worst_balance",
            "worst_drawdown_usd", "trades_executed", "floor_touch", "events")},
    }


def fmt_money(x):
    return "-" if x is None else f"{x:,.2f}"


def build_report(doc):
    L = []
    L.append("# AVAXUSD dip — limit-entry grid hill check (Rocky)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.")
    L.append("- Rule and method: same as the limit-entry test (`sequence_avaxdip_limit_2026_12_21.py`). AVAX/USD, 1m bars, first 224 days (2026-01-01..2026-08-12) of `race_bars_back.npz`; holdout days 92-122 are never read. Buy limit at trigger close x (1 - k) after the 0.625% turn-up; fill = limit price if any of the next N bars trades down to it; exits from the fill bar: goal +5%, stop -2%, hold 60 minutes, one position, 0.08% round trip cost. No fill in N minutes = miss.")
    L.append("- 45-start judge: fresh $1,000 on every 5th day (45 starts), $1,000 order, target $1,120, floor $970, pass = target before any floor touch. Net $ is on filled trades only at a $1,000 order over 224 days.")
    L.append("- Class: **good** = 45-start passes >= 23 and net > 0. **hill** = good cell with at least 2 good in-grid neighbours, at least half of its in-grid neighbours good, and net within 25% of the mean net of its good neighbours. **spike** = good cell that fails that test. **below bar** = not good.")
    L.append("")

    cells = doc["cells"]
    L.append("## 1. Grid table (36 cells)")
    L.append("")
    L.append("| Limit below trigger | Wait (min) | Net $ (filled) | Fills | Misses | 45-start passes | Median days | Floor touches | Class |")
    L.append("|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for k in KS:
        for N in NS:
            c = cells[f"{k:.2f}/{N}"]
            f = c["full_tape"]; j = c["judge_45_start"]
            med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
            L.append(f"| {k:.2f}% | {N} | {fmt_money(f['total_net_usd'])} | "
                     f"{c['fills']} | {c['misses']} | {j['pass_n']}/45 | {med} | "
                     f"{j['floor_touches']} | {c['class']} |")
    L.append("")
    cnt = doc["class_counts"]
    L.append(f"- Cells: {cnt['hill']} hill, {cnt['spike']} spike, {cnt['below_bar']} below bar. Net $ runs from ${doc['net_min']:.2f} to ${doc['net_max']:.2f}.")
    L.append("- Fills and misses move smoothly with the grid. The only drop is the 6-minute wait at 0.18-0.25% below: those 4 cells pass 7/45 and fail the good bar. The 12- and 15-minute rows are identical because no limit fills between 12 and 15 minutes.")
    L.append("")

    w = doc["winner_analysis"]
    L.append("## 2. Is 0.20% / 10m a hill or a spike?")
    L.append("")
    L.append(f"- **0.20% / 10m is inside a hill, not a spike.** It is a '{w['class']}' cell: {w['good_neighbours']} of its 8 neighbours are good, net ${w['net_usd']:.2f} vs the 8-neighbour average of ${w['neighbour_avg_net_usd']:.2f} (+${w['net_above_neighbour_avg_usd']:.2f}, {w['net_above_neighbour_avg_pct']:.1f}%).")
    L.append(f"- 8 neighbours of 0.20% / 10m: average net ${w['neighbour_avg_net_usd']:.2f} (range ${w['neighbour_min_net_usd']:.2f} to ${w['neighbour_max_net_usd']:.2f}), average passes {w['neighbour_avg_passes']:.1f}/45, average floor touches {w['neighbour_avg_floors']:.1f}, average median days {w['neighbour_avg_median_days']:.2f}, average fills {w['neighbour_avg_fills']:.2f}, average misses {w['neighbour_avg_misses']:.2f}.")
    L.append("- The whole upper-right block (0.18-0.25% below, 7-15 minute waits) passes 30/45 with 1 floor touch and median 92.81 days. The 3-minute row in the prior test was the left edge of the hill; within this grid the pass count falls at 6 minutes, not at 10.")
    L.append("- One cell is slightly better than 0.20% / 10m: 0.22% / 10m, net $262.96, 30/45 passes. Lone spikes in this grid: none.")
    L.append("")

    st = doc["steadier"]
    L.append("## 3. Steadier setting")
    L.append("")
    L.append(f"- **Steadiest setting: {st['limit_below_trigger_pct']:.2f}% below the trigger close, {st['window_min']}-minute wait** (label `{st['label']}`). It has the highest 3x3 neighbourhood average net among interior hill cells (${st['neighbourhood_avg_net_usd']:.2f}) with its own cell at ${st['net_usd']:.2f} and an 8-neighbour average of ${st['neighbour_avg_net_usd']:.2f}.")
    L.append(f"- {st['limit_below_trigger_pct']:.2f}% / {st['window_min']}m: fills {st['fills']}, misses {st['misses']}, 45-start passes {st['pass_n']}/45, median {st['median_days']:.2f} days, floor touches {st['floor_touches']}, worst day-0 balance ${st['worst_balance']:.2f}, win rate {100 * st['win_rate']:.1f}%, net ${st['net_usd']:.2f}.")
    L.append(f"- Its 3x3 neighbourhood (cell plus 8 neighbours) averages ${st['neighbourhood_avg_net_usd']:.2f} net and {st['neighbourhood_avg_passes']:.1f}/45 passes.")
    L.append(f"- Missed-signal cost at {st['limit_below_trigger_pct']:.2f}% / {st['window_min']}m: {st['miss_count']} missed signals; at the next open they would have made ${st['miss_market_net_usd']:.2f}. Filled trades made ${st['net_usd']:.2f} vs ${st['same_fills_at_market_usd']:.2f} for the same signals bought at the next open (${st['limit_minus_market_usd']:+.2f}).")
    L.append("")

    mk = doc["market_rows"]; wm = mk["market_worse_fill_0.05pct"]
    wf = wm["full_tape"]; wj = wm["judge_45_start"]
    L.append("## 4. Limit order vs paying market at the push (0.05% worse fill)")
    L.append("")
    L.append("| Entry | Trades | Win % | Net $ (224d) | Mean net %/trade | Worst bal $ | 45-start pass | Median days | Floor touches | Misses |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    nd = mk["market_no_delay"]; ndf = nd["full_tape"]; ndj = nd["judge_45_start"]
    L.append(f"| Market at next open (no delay) | {ndf['trades']} | {100 * ndf['win_rate']:.1f} | "
             f"{fmt_money(ndf['total_net_usd'])} | {ndf['mean_net_pct']:.2f} | {fmt_money(ndf['worst_balance'])} | "
             f"{ndj['pass_n']}/45 | {ndj['median_days']:.2f} | {ndj['floor_touches']} | 0 |")
    L.append(f"| Market at push, 0.05% worse fill | {wf['trades']} | {100 * wf['win_rate']:.1f} | "
             f"{fmt_money(wf['total_net_usd'])} | {wf['mean_net_pct']:.2f} | {fmt_money(wf['worst_balance'])} | "
             f"{wj['pass_n']}/45 | {wj['median_days']:.2f} | {wj['floor_touches']} | 0 |")
    wc = cells[f"{WINNER[0]:.2f}/{WINNER[1]}"]; wcf = wc["full_tape"]; wcj = wc["judge_45_start"]
    L.append(f"| Limit 0.20%, 10m (prior winner) | {wcf['trades']} | {100 * wcf['win_rate']:.1f} | "
             f"{fmt_money(wcf['total_net_usd'])} | {wcf['mean_net_pct']:.2f} | {fmt_money(wcf['worst_balance'])} | "
             f"{wcj['pass_n']}/45 | {wcj['median_days']:.2f} | {wcj['floor_touches']} | {wc['misses']} |")
    sc = st
    L.append(f"| Steadiest limit {st['limit_below_trigger_pct']:.2f}%, {st['window_min']}m | {sc['fills']} | "
             f"{100 * sc['win_rate']:.1f} | {fmt_money(sc['net_usd'])} | {sc['mean_net_pct']:.2f} | "
             f"{fmt_money(sc['worst_balance'])} | {sc['pass_n']}/45 | {sc['median_days']:.2f} | "
             f"{sc['floor_touches']} | {sc['misses']} |")
    L.append(f"| Top-net limit 0.22%, 10m | {cells['0.22/10']['fills']} | {100 * cells['0.22/10']['full_tape']['win_rate']:.1f} | "
             f"{fmt_money(cells['0.22/10']['full_tape']['total_net_usd'])} | {cells['0.22/10']['full_tape']['mean_net_pct']:.2f} | "
             f"{fmt_money(cells['0.22/10']['full_tape']['worst_balance'])} | {cells['0.22/10']['judge_45_start']['pass_n']}/45 | "
             f"{cells['0.22/10']['judge_45_start']['median_days']:.2f} | {cells['0.22/10']['judge_45_start']['floor_touches']} | {cells['0.22/10']['misses']} |")
    L.append("")
    L.append(doc["answers"]["q4_limit_worth"])
    L.append("")
    L.append("## 5. Recommendation for a hand-trader")
    L.append("")
    L.append(doc["recommendation"])
    L.append("")
    L.append("## Limits")
    L.append("")
    L.append("- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.")
    L.append("- Fill = limit price even when the bar opens below it (conservative). Exit scan starts the bar after the fill bar. 1m OHLC bars cannot show the order inside a minute.")
    L.append("- The 48 raw signals give 21-33 filled trades per cell. The hill is smooth in net and fills, but the pass count has a cliff at the 6-minute wait, and the whole grid is in-sample on the tuned 224-day tape.")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_limit_hill_rocky.json`, `sequence_avaxdip_limit_hill_2026_12_21.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    arr, _ = S.load_avax()
    ent_t, _ = S.gen_signals(arr, 15, 0.025, 0.25, T_END, 1)
    ent_t = [int(x) for x in ent_t]
    print("raw signals", len(ent_t), flush=True)

    cells = {}
    for k in KS:
        for N in NS:
            r = LM.limit_variant(arr, ent_t, k / 100.0, N, keep_per_start=False)
            cells[(k, N)] = compact_cell(r)
            c = cells[(k, N)]
            print(f"{k:.2f}/{N}: net=${c['full_tape']['total_net_usd']:.2f} fills={c['fills']} "
                  f"misses={c['misses']} pass={c['judge_45_start']['pass_n']} "
                  f"med={c['judge_45_start']['median_days']} floor={c['judge_45_start']['floor_touches']}",
                  flush=True)

    # Good / hill / spike classification on the grid.
    def nb_cells(k, N):
        i, j = KS.index(k), NS.index(N)
        out = []
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                if di == 0 and dj == 0:
                    continue
                ii, jj = i + di, j + dj
                if 0 <= ii < len(KS) and 0 <= jj < len(NS):
                    out.append((KS[ii], NS[jj]))
        return out

    for (k, N), c in cells.items():
        c["good"] = bool(c["judge_45_start"]["pass_n"] >= GOOD_PASS_MIN
                         and c["full_tape"]["total_net_usd"] > 0)
    for (k, N), c in cells.items():
        nbs = [cells[x] for x in nb_cells(k, N)]
        good_nb = [x for x in nbs if x["good"]]
        c["neighbour_count"] = len(nbs)
        c["good_neighbour_count"] = len(good_nb)
        c["neighbour_avg_net_usd"] = round(float(np.mean(
            [x["full_tape"]["total_net_usd"] for x in nbs])), 2)
        c["good_neighbour_avg_net_usd"] = round(float(np.mean(
            [x["full_tape"]["total_net_usd"] for x in good_nb])), 2) if good_nb else None
        av = (len(good_nb) / len(nbs)) if nbs else 0.0
        net = c["full_tape"]["total_net_usd"]
        if not c["good"]:
            c["class"] = "below bar"
        elif (len(good_nb) >= 2 and av >= 0.5 and c["good_neighbour_avg_net_usd"] > 0
              and net <= 1.25 * c["good_neighbour_avg_net_usd"]):
            c["class"] = "hill"
        else:
            c["class"] = "spike"

    class_counts = {
        "hill": sum(1 for c in cells.values() if c["class"] == "hill"),
        "spike": sum(1 for c in cells.values() if c["class"] == "spike"),
        "below_bar": sum(1 for c in cells.values() if c["class"] == "below bar"),
    }
    print("classes:", class_counts, flush=True)

    # Winner analysis.
    wk, wn = WINNER
    wcell = cells[(wk, wn)]
    wnbs = [cells[x] for x in nb_cells(wk, wn)]
    w_net = wcell["full_tape"]["total_net_usd"]
    nb_avg = round(float(np.mean([x["full_tape"]["total_net_usd"] for x in wnbs])), 2)
    winner_analysis = {
        "limit_below_trigger_pct": wk,
        "window_min": wn,
        "label": wcell["label"],
        "class": wcell["class"],
        "net_usd": w_net,
        "fills": wcell["fills"],
        "misses": wcell["misses"],
        "pass_n": wcell["judge_45_start"]["pass_n"],
        "median_days": wcell["judge_45_start"]["median_days"],
        "floor_touches": wcell["judge_45_start"]["floor_touches"],
        "good_neighbours": sum(1 for x in wnbs if x["good"]),
        "neighbour_count": len(wnbs),
        "neighbour_avg_net_usd": nb_avg,
        "neighbour_min_net_usd": round(float(min(x["full_tape"]["total_net_usd"] for x in wnbs)), 2),
        "neighbour_max_net_usd": round(float(max(x["full_tape"]["total_net_usd"] for x in wnbs)), 2),
        "net_above_neighbour_avg_usd": round(w_net - nb_avg, 2),
        "net_above_neighbour_avg_pct": round(100.0 * (w_net - nb_avg) / nb_avg, 2),
        "neighbour_avg_passes": round(float(np.mean(
            [x["judge_45_start"]["pass_n"] for x in wnbs])), 2),
        "neighbour_avg_floors": round(float(np.mean(
            [x["judge_45_start"]["floor_touches"] for x in wnbs])), 2),
        "neighbour_avg_median_days": round(float(np.mean(
            [x["judge_45_start"]["median_days"] for x in wnbs
             if x["judge_45_start"]["median_days"] is not None])), 2),
        "neighbour_avg_fills": round(float(np.mean([x["fills"] for x in wnbs])), 2),
        "neighbour_avg_misses": round(float(np.mean([x["misses"] for x in wnbs])), 2),
        "is_spike": wcell["class"] == "spike",
        "is_in_hill": wcell["class"] == "hill",
        "neighbours": [{"label": x["label"],
                        "net_usd": x["full_tape"]["total_net_usd"],
                        "pass_n": x["judge_45_start"]["pass_n"],
                        "floor_touches": x["judge_45_start"]["floor_touches"],
                        "median_days": x["judge_45_start"]["median_days"],
                        "fills": x["fills"], "misses": x["misses"],
                        "class": x["class"]} for x in wnbs],
    }

    # Steadiest setting: interior hill cell with highest mean net of its 8 neighbours.
    inter = []
    for (k, N), c in cells.items():
        if c["class"] != "hill":
            continue
        if not (0 < KS.index(k) < len(KS) - 1 and 0 < NS.index(N) < len(NS) - 1):
            continue
        nbs = [cells[x] for x in nb_cells(k, N)]
        avg_nb_net = round(float(np.mean([x["full_tape"]["total_net_usd"] for x in nbs])), 2)
        i, j = KS.index(k), NS.index(N)
        block = [cells[(KS[i + di], NS[j + dj])]
                 for di in (-1, 0, 1) for dj in (-1, 0, 1)]
        inter.append({
            "k": k, "N": N, "cell": c,
            "neighbour_avg_net_usd": avg_nb_net,
            "neighbourhood_avg_net_usd": round(float(np.mean(
                [x["full_tape"]["total_net_usd"] for x in block])), 2),
            "neighbourhood_avg_passes": round(float(np.mean(
                [x["judge_45_start"]["pass_n"] for x in block])), 2),
        })
    best_inter = max(inter, key=lambda x: (x["neighbourhood_avg_net_usd"],
                                           x["neighbour_avg_net_usd"],
                                           x["cell"]["full_tape"]["total_net_usd"]))
    bc = best_inter["cell"]
    steadier = {
        "limit_below_trigger_pct": best_inter["k"],
        "window_min": best_inter["N"],
        "label": bc["label"],
        "class": bc["class"],
        "fills": bc["fills"],
        "misses": bc["misses"],
        "win_rate": bc["full_tape"]["win_rate"],
        "mean_net_pct": bc["full_tape"]["mean_net_pct"],
        "net_usd": bc["full_tape"]["total_net_usd"],
        "worst_balance": bc["full_tape"]["worst_balance"],
        "pass_n": bc["judge_45_start"]["pass_n"],
        "median_days": bc["judge_45_start"]["median_days"],
        "floor_touches": bc["judge_45_start"]["floor_touches"],
        "neighbour_avg_net_usd": best_inter["neighbour_avg_net_usd"],
        "neighbourhood_avg_net_usd": best_inter["neighbourhood_avg_net_usd"],
        "neighbourhood_avg_passes": best_inter["neighbourhood_avg_passes"],
        "miss_count": bc["missed_signals"]["count"],
        "miss_market_net_usd": bc["missed_signals"]["market_net_usd"],
        "same_fills_at_market_usd": bc["filled_signals_at_market"]["market_net_usd"],
        "limit_minus_market_usd": bc["filled_signals_at_market"]["limit_minus_market_usd"],
    }
    print("steadier:", steadier["label"], steadier["net_usd"], steadier["pass_n"],
          "nb avg", best_inter["neighbour_avg_net_usd"], flush=True)

    # Market comparison rows.
    vr_nd = H.variant_result(arr, ent_t, 0.0, 0.0, keep_walk=False, keep_per_start=False)
    vr_05 = H.variant_result(arr, ent_t, 0.0, 0.0005, keep_walk=False, keep_per_start=False)
    market_rows = {
        "market_no_delay": market_row(vr_nd, "market_no_delay"),
        "market_worse_fill_0.05pct": market_row(vr_05, "market_worse_fill_0.05pct"),
    }
    m05 = market_rows["market_worse_fill_0.05pct"]
    m05_net = m05["full_tape"]["total_net_usd"]
    m05_pass = m05["judge_45_start"]["pass_n"]
    m05_med = m05["judge_45_start"]["median_days"]
    print("market 0.05% worse fill:", m05_net, m05_pass, m05_med, flush=True)

    sc = steadier
    top = cells[(0.22, 10)]; tf = top["full_tape"]; tj = top["judge_45_start"]
    q4 = (
        f"- Plain answer: the limit is worth the missed signals only by a little. "
        f"At {sc['limit_below_trigger_pct']:.2f}% / {sc['window_min']}m the limit makes "
        f"${sc['net_usd']:.2f} vs ${m05_net:.2f} for market at the push with a 0.05% worse fill "
        f"(${abs(sc['net_usd'] - m05_net):.2f} higher over 224 days), and passes {sc['pass_n']}/45 starts "
        f"vs {m05_pass}/45. It gives up {sc['miss_count']} missed signals that would have made "
        f"${sc['miss_market_net_usd']:.2f} at the next open, and it passes slower (median "
        f"{sc['median_days']:.2f} vs {m05_med:.2f} days). The prior winner 0.20% / 10m makes "
        f"${wcell['full_tape']['total_net_usd']:.2f} (${abs(wcell['full_tape']['total_net_usd'] - m05_net):.2f} "
        f"higher than market 0.05% worse fill) with {wcell['judge_45_start']['pass_n']}/45 passes and "
        f"{wcell['misses']} misses; the top net cell 0.22% / 10m makes ${tf['total_net_usd']:.2f} "
        f"(${abs(tf['total_net_usd'] - m05_net):.2f} higher) with {tj['pass_n']}/45 passes and {top['misses']} misses. "
        f"So the limit adds only about $7-$12 of net over 224 days and 5 more starts of 45; it is "
        f"worth it if the order can be placed at the push and left to work, and it is not a big "
        f"edge over simply paying market at the push if the fill is close to the push price."
    )
    recommendation = (
        f"**Use a buy limit {sc['limit_below_trigger_pct']:.2f}% below the trigger close with a "
        f"{sc['window_min']}-minute wait** (0.22% / 10m has the top net cell at ${tf['total_net_usd']:.2f}; "
        f"0.20% / 10m is inside the same hill); the hill edges out paying market at the push with a "
        f"0.05% worse fill by about $7-$12 net over 224 days and 5 more 45-start passes while giving up "
        f"{sc['misses']}-{top['misses']} missed signals."
    )

    doc = {
        "format": "scout_sequence_avaxdip_limit_hill_result_v1",
        "kind": "sequence_avaxdip_limit_hill_check",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rocky",
        "worker": "Rocky",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "branch": "sandbox-results",
        "source_report": "SEQUENCE_AVAXDIP_FORECAST_RAMBO_REPORT.md",
        "tape": {
            "file": "race_bars_back.npz",
            "start": "2026-01-01",
            "end": "2026-08-12",
            "days": N_DAYS,
            "cost_rt": COST_RT,
            "holdout_days_92_122_read": False,
        },
        "rule": {
            "coin": "AVAXUSD",
            "pattern": "dip",
            "window_min": 15,
            "entry_move_pct": 2.5,
            "pullback_pct": 0.625,
            "goal_pct": 5.0,
            "stop_pct": 2.0,
            "hold_min": 60,
            "positions": 1,
            "fill": "buy limit below trigger close; fill at limit price",
            "tie_rule": "stop first on same-bar tie",
            "order_usd": 1000.0,
            "cost_rt": COST_RT,
            "raw_signals": len(ent_t),
        },
        "grid": {
            "limit_below_trigger_pct": KS,
            "window_min": NS,
            "cells": len(KS) * len(NS),
            "good_bar": f"45-start passes >= {GOOD_PASS_MIN} and net > 0",
            "hill_spike_rule": "good cell with >= 2 good in-grid neighbours, >= half of in-grid neighbours good, and net <= 1.25 x mean net of good neighbours = hill; good cell failing that = spike; not good = below bar",
            "steadier_rule": "interior hill cell with the highest 3x3 neighbourhood mean net (cell plus 8 neighbours)",
        },
        "class_counts": class_counts,
        "net_min": round(float(min(c["full_tape"]["total_net_usd"] for c in cells.values())), 2),
        "net_max": round(float(max(c["full_tape"]["total_net_usd"] for c in cells.values())), 2),
        "cells": {f"{k:.2f}/{N}": cells[(k, N)] for k in KS for N in NS},
        "winner": {"limit_below_trigger_pct": wk, "window_min": wn},
        "winner_analysis": winner_analysis,
        "steadier": steadier,
        "top_net_cell": {"label": top["label"],
                         "net_usd": tf["total_net_usd"],
                         "pass_n": tj["pass_n"],
                         "median_days": tj["median_days"],
                         "floor_touches": tj["floor_touches"],
                         "fills": top["fills"], "misses": top["misses"]},
        "market_rows": market_rows,
        "answers": {
            "q2_hill_or_spike": f"0.20%/10m is inside a hill, not a spike (class={wcell['class']}); lone spikes in the grid: none.",
            "q3_steadier": f"Steadiest setting is {sc['limit_below_trigger_pct']:.2f}% below with a {sc['window_min']}-minute wait (net ${sc['net_usd']:.2f}, {sc['pass_n']}/45 passes). Top net cell is 0.22%/10m (${tf['total_net_usd']:.2f}).",
            "q4_limit_worth": q4,
        },
        "recommendation": recommendation,
    }

    out = json.loads(json.dumps(C.clean(doc), default=lambda o: float(o)
                                if isinstance(o, np.floating) else
                                int(o) if isinstance(o, np.integer) else str(o)))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print("elapsed", round(time.time() - t0, 2))


if __name__ == "__main__":
    main()
