"""Little brother cost wall grid: does the bot's own rule pay at lower cost?

Paper test only. Read-only on all live bot and Scout files. No live rule,
book, bot, scanner, cache, DB, or push is touched.

Rule held fixed:
  * Entry: +2.50% close move over 24 minutes, long only; strongest mover;
    completed 15m BTC close above rising 20 EMA; one position; 90m cooldown.
  * Start $381.25, 35% ticket, $50 minimum ticket.
  * Exit grid: goals +1.50%, +2.00%, +2.60%; stops -1.25%, -1.50%; hold 180m.
  * Cost charged on entry and exit (not taken out of the price the bot sees):
    1.60%, 0.80%, 0.40%, 0.26%, 0.16% round trip.
  * Tapes: newest 15-coin tape (primary) and whole-year 13-coin cross-check.

Usage: python little_brother_cost_grid_2026_12_24.py
"""
from __future__ import annotations

import importlib.util
import json
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE_PATH = ROOT / "little_brother_jump_table_2026_12_24.py"
OUT_JSON = ROOT / "little_brother_cost_grid_2026_12_24.json"
OUT_MD = ROOT / "LITTLE_BROTHER_COST_GRID_2026_12_24.md"


def load_base():
    spec = importlib.util.spec_from_file_location("lb_base_cost_grid", str(BASE_PATH))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# (round-trip %, label, order_type, estimate_note)
COSTS = [
    (0.0160, "1.60%", "Instant Buy / today's market orders (0.80% each side actual fills)",
     "ESTIMATE for app Instant Buy (published 1% fee + variable spread); also matches published Pro Tier 1 taker 0.80%/side x2 = 1.60% round trip"),
    (0.0080, "0.80%", "Pro Tier 1 limit maker (published 0.40%/side x2 = 0.80% round trip)",
     "PUBLISHED fee if both fills are maker; at current balance this is the real Pro maker round trip"),
    (0.0040, "0.40%", "Estimate only; equals Pro limit maker at a higher volume tier (Tier 4 maker 0.20%/side x2 = 0.40%)",
     "ESTIMATE at current balance (higher tier needs about $25k 30-day volume or $50k assets)"),
    (0.0026, "0.26%", "Pro market taker assumption (0.26% round trip; low-fee taker label)",
     "ESTIMATE only; current published Pro Tier 1 taker is 0.80%/side = 1.60% round trip, so 0.26% round trip is not a current Tier-1 fee"),
    (0.0016, "0.16%", "Pro limit maker assumption (0.16% round trip; low-fee maker label)",
     "ESTIMATE only; current published Pro Tier 1 maker is 0.40%/side = 0.80% round trip, so 0.16% round trip is not a current Tier-1 fee"),
]
GOALS = [0.0150, 0.0200, 0.0260]
STOPS = [0.0125, 0.0150]
HOLD = 180


def usd(x):
    x = float(x)
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def pct(x, nd=3):
    return "-" if x is None else f"{float(x):+.{nd}f}%"


def write_report(doc):
    B = doc["tapes"]["B"]
    A = doc["tapes"]["A"]
    lines = []
    L = lines.append
    L("# Little brother cost wall — exit grid at five round-trip costs (2026-12-24)")
    L("")
    L("Paper test only. Read-only on all live bot and Scout files. No live rule, book, bot, scanner, cache, DB or push was changed.")
    L("")
    L("## Rules held fixed")
    L("")
    L("- **Entry:** +2.50% close move over 24 minutes, long only; strongest mover; completed 15-minute BTC close above a rising 20-period EMA; one position; 90-minute same-coin duplicate-buy cooldown.")
    L("- **Sizing:** start $381.25; 35% ticket; $50 minimum ticket.")
    L("- **Exit grid:** goals +1.50%, +2.00%, +2.60%; stops -1.25%, -1.50%; hold 180 minutes (stop first on a same-minute tie).")
    L("- **Cost:** charged on entry and on exit, not taken out of the price the bot sees. Each row is: net = gross - 2 x side - side x gross, where side = round-trip cost / 2.")
    L("- **Fills:** honest 1-minute bar engine; stop fills at min(bar open, stop), goal fills at max(bar open, goal), stop wins a same-minute tie, hold exits at the close of minute t+180 (or last close at tape end).")
    L("- **Watch list:** no stored historical Scout watch list exists; every coin with dense 1-minute history is eligible. Confirm this if the live watch-list filter must be replayed.")
    L("")
    L("## Data")
    L("")
    L(f"- Newest minute: **{doc['newest_minute_utc']} UTC**.")
    L("- Sources (read-only): `race_bars_combined_2026_01_01_now.npz`, `ohlcv_cache.db` ohlcv1m, `sandbox_new_coins_2026_12_22.db` (missing minutes only).")
    L(f"- **Primary Tape B (newest 15 coins):** {B['start_utc']} -> {B['end_utc']} UTC, {B['minutes']} minutes ({B['minutes']/1440:.2f} days): {', '.join(B['coins'])}.")
    L(f"- **Cross-check Tape A (whole-year 13 coins):** {A['start_utc']} -> {A['end_utc']} UTC, {A['minutes']} minutes ({A['minutes']/1440:.2f} days): {', '.join(A['coins'])}.")
    L(f"- **Coins left out of the 54 contest coins:** {len(B['left_out'])}; table at the end.")
    L("")
    L("## Cost rows and Kraken order types")
    L("")
    L("| Round trip | Per side | Order type it matches / label | Published or estimate? |")
    L("|---:|---:|---|---|")
    for rt, lab, typ, note in doc["cost_rows"]:
        L(f"| {lab} | {rt/2:.2f}% | {typ} | {note} |")
    L("")
    L("Notes: Kraken's published Pro fee schedule checked 2026-12-24 shows Tier 1 spot maker 0.40% and taker 0.80% per side (0.80% maker / 1.60% taker round trip). Kraken app Instant Buy quotes a 1% trading fee plus a variable spread. Therefore the 1.60% row is today's real fill cost / approximate Instant Buy cost; 0.80% is the published Pro Tier 1 maker round trip; 0.40%, 0.26% and 0.16% are lower-cost estimates, not current Tier-1 published fees.")
    L("")
    L("Grid count: 5 cost rows x 3 goals x 2 stops = **30 rows per tape**. All five listed cost rows were run.")
    L("")
    for key, res, title in (("B", B, "Primary: newest 15-coin tape"),
                            ("A", A, "Cross-check: whole-year 13-coin tape")):
        L(f"## {title}")
        L("")
        L(f"{res['minutes']} minutes, {len(res['coins'])} coins. BTC gate open {100*res['gate_ok_minutes']/res['minutes']:.1f}% of minutes; {res['signal_pairs']} coin-minute signals before slot allocation.")
        L("")
        L("| Cost (RT) | Goal | Stop | Trades | Win rate after cost | Mean per trade | Net $ | End balance | Worst loss | Worst run | Down days (UTC) | Worst day close (UTC) |")
        L("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
        for row in res["rows"]:
            d = row["daily_utc"]
            wd = d["worst_day"]
            wdtxt = (f"{wd['date']} {usd(wd['change_usd'])} ({wd['change_pct']:+.2f}%)"
                     if wd else "none")
            mark = "**" if row["net_usd"] > 0 else ""
            L(f"| {mark}{row['cost_label']}{mark} | {row['goal_pct']:.2f}% | {row['stop_pct']:.2f}% | "
              f"{row['trades']} | {row['win_rate_pct']:.1f}% | {pct(row['mean_net_pct'])} | "
              f"{usd(row['net_usd'])} | {usd(row['final_balance'])} | {usd(row['worst_single_loss_usd'])} | "
              f"{row['worst_loss_streak']} | {d['down_days']} of {d['days']} | {wdtxt} |")
        L("")
        positives = [r for r in res["rows"] if r["net_usd"] > 0]
        if positives:
            best = max(positives, key=lambda r: r["net_usd"])
            lowest_cost = min(r["round_trip_pct"] for r in positives)
            at_low = [r for r in positives if r["round_trip_pct"] == lowest_cost]
            L(f"- Positive rows: **{len(positives)}** of {len(res['rows'])}. Lowest positive cost on this tape: **{lowest_cost*100:.2f}% round trip** at " +
              "; ".join(f"goal +{r['goal_pct']:.2f}% / stop -{r['stop_pct']:.2f}% (net {usd(r['net_usd'])}, end {usd(r['final_balance'])})" for r in at_low) +
              f". Best by net: cost {best['cost_label']}, goal +{best['goal_pct']:.2f}% / stop -{best['stop_pct']:.2f}%, net {usd(best['net_usd'])}, end {usd(best['final_balance'])}.")
        else:
            L(f"- Positive rows: **0** of {len(res['rows'])}. No cost/goal/stop row makes money on this tape.")
        L("")
    # verdict across both tapes
    b_pos = [r for r in B["rows"] if r["net_usd"] > 0]
    a_pos = [r for r in A["rows"] if r["net_usd"] > 0]
    L("## Plain line")
    L("")
    if b_pos:
        low_b = min(r["round_trip_pct"] for r in b_pos)
        rows_low = [r for r in b_pos if r["round_trip_pct"] == low_b]
        best_low = max(rows_low, key=lambda r: r["net_usd"])
        a_match = [r for r in A["rows"]
                   if abs(r["round_trip_pct"] - low_b) < 1e-12
                   and abs(r["goal_pct"] - best_low["goal_pct"]) < 1e-12
                   and abs(r["stop_pct"] - best_low["stop_pct"]) < 1e-12]
        if a_match and a_match[0]["net_usd"] > 0:
            ar = a_match[0]
            low_line = (f"The lowest cost at which the bot's rule makes money on both tapes is "
                        f"{low_b*100:.2f}% round trip, with goal +{best_low['goal_pct']:.2f}% and stop "
                        f"-{best_low['stop_pct']:.2f}% (newest tape net {usd(best_low['net_usd'])}, end "
                        f"{usd(best_low['final_balance'])}; whole-year net {usd(ar['net_usd'])}, end "
                        f"{usd(ar['final_balance'])} from $381.25).")
        else:
            low_line = (f"On the newest 15-coin tape the lowest cost where the bot's rule makes money is "
                        f"{low_b*100:.2f}% round trip, with goal +{best_low['goal_pct']:.2f}% and stop "
                        f"-{best_low['stop_pct']:.2f}% (net {usd(best_low['net_usd'])}, end "
                        f"{usd(best_low['final_balance'])} from $381.25), but the whole-year tape does not pay on that row.")
    else:
        low_line = "No tested cost row makes money on the newest tape; the lowest cost tested (0.16% round trip) still loses."
    L(low_line)
    L("")
    L("## What Anthony must decide about order type")
    L("")
    L("The bot's current 1.60% round-trip cost is the wall: the same rule loses at 1.60% and needs a much cheaper fill to pay. To reach the lowest paying row, Anthony must decide whether to move the bot to a Kraken Pro limit-maker order path (with the risk that a limit order may not fill) or accept that market/instant orders cannot make this entry rule pay. The 0.26% taker and 0.16% maker round-trip rows are estimates, not current Tier-1 published fees; confirm the actual fee tier on the account before changing the order type.")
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
    L("Engine caveats: no stored historical watch list; flat-filled tape minutes are valid only where the source marks them; entries enter at the signal-minute close; exits use the first 1m high/low tap inside the hold; an open trade at tape end is marked at last valid close.")
    L("")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    t0 = time.time()
    base = load_base()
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
    tapes = {}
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
        gate = base.btc_gate_minute(data["BTCUSD"], minutes)
        by_t, times = base.candidate_events(data, eligible, gate, minutes)
        coin_order = {c: i for i, c in enumerate(eligible)}
        rows = []
        res = {
            "key": key,
            "start_utc": base.iso(t_start),
            "end_utc": base.iso(t_end),
            "minutes": minutes,
            "coins": eligible,
            "left_out": left_out if key == "B" else None,
            "gate_ok_minutes": int(gate.sum()),
            "signal_minutes": len(times),
            "signal_pairs": sum(len(v) for v in by_t.values()),
            "rows": rows,
        }
        for rt, cost_label, order_type, estimate_note in COSTS:
            base.FEE_SIDE = rt / 2.0
            for goal in GOALS:
                for stop in STOPS:
                    params = {
                        "goal": goal, "stop": stop, "hold": HOLD,
                        "label": f"cost {cost_label} | goal +{goal*100:.2f}% | stop -{stop*100:.2f}% | hold {HOLD}m",
                    }
                    result = base.simulate_portfolio(
                        data, eligible, by_t, times, params, minutes, coin_order,
                        t_start=t_start)
                    summ = base.summarize(result, params, data, t_start, t_end,
                                          minutes, coin_order)
                    rows.append({
                        "round_trip_pct": rt,
                        "cost_label": cost_label,
                        "side_pct": rt / 2.0,
                        "order_type": order_type,
                        "estimate_note": estimate_note,
                        "goal_pct": goal * 100.0,
                        "stop_pct": stop * 100.0,
                        "hold_min": HOLD,
                        "label": params["label"],
                        "trades": summ["trades"],
                        "wins": summ["wins"],
                        "win_rate_pct": summ["win_rate_pct"],
                        "mean_net_pct": summ["mean_net_pct"],
                        "mean_net_usd": summ["mean_net_usd"],
                        "median_net_pct": summ["median_net_pct"],
                        "net_usd": summ["net_usd"],
                        "final_balance": summ["final_balance"],
                        "worst_single_loss_usd": summ["worst_single_loss_usd"],
                        "worst_loss_streak": summ["worst_loss_streak"],
                        "daily_utc": summ["daily_utc"],
                        "daily_mt": summ["daily_mt"],
                        "outcomes": summ["outcomes"],
                        "trade_list": summ["trade_list"],
                    })
            print(f"Tape {key} cost {cost_label} done ({time.time()-t0:.1f}s)", flush=True)
        tapes[key] = res

    doc = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "newest_minute_utc": base.iso(t_end),
        "rules": {
            "entry": "+2.50% close move over 24 minutes, long only; strongest mover; "
                     "completed 15m BTC close above rising 20 EMA; one position; 90m cooldown",
            "start_balance_usd": base.START_BAL,
            "ticket_pct": 35.0,
            "min_ticket_usd": base.MIN_TICKET,
            "hold_min": HOLD,
            "cost_round_trip_pct_rows": [c[0] * 100.0 for c in COSTS],
            "cost_charged": "on entry and exit, not taken out of the price the bot sees",
            "fills": "1m high/low taps; stop first on tie; goal fill max(open, goal); stop fill min(open, stop); hold close at t+180",
            "watch_list": "no stored historical watch list; all dense-1m coins eligible",
        },
        "cost_rows": [[rt * 100.0, lab, typ, note] for rt, lab, typ, note in COSTS],
        "data": {
            "sources": [str(base.TAPE_NPZ), str(base.LIVE_DB), str(base.NEW_DB)],
            "read_only": True,
        },
        "tapes": tapes,
    }
    OUT_JSON.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    write_report(doc)
    print(f"wrote {OUT_MD.name} and {OUT_JSON.name} ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
