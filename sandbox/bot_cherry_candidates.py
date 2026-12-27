"""Portfolio-check the fee-search top candidates at the real 1.60% cost.

Reads the search result and the shared tapes.  Uses the exact live bot
sizing: 35% of available cash per ticket, buys blocked under $50, one
trade at a time, 90-minute same-coin duplicate cooldown.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import bot_cherry_live_eval as e

ROOT = Path(__file__).resolve().parent
FEE = 1.60
START_CASH = 379.39


def coin_indices(label: str):
    names = label.split("+")
    out = []
    for name in names:
        for i, c in enumerate(e.COINS):
            if c.replace("USD", "") == name:
                out.append(i)
                break
    return out


def eval_candidate(bars, gate, mv, days, cand, start_cash=START_CASH,
                   trade_pct=0.35):
    T = len(gate)
    half = (days // 2) * 1440
    idx = coin_indices(cand["coins"])
    out = {}
    for seg, (a, b) in {"half1": (0, half), "half2": (half, T)}.items():
        trades, cash = e.simulate(
            bars, gate, mv, a, b, FEE,
            entry_move_pct=cand["entry_move_pct"],
            goal_pct=cand["goal_pct"], stop_pct=cand["stop_pct"],
            hold_min=cand["hold_min"], trade_pct=trade_pct,
            min_cash_usd=50.0, cooldown_min=90, coin_idx=idx,
            start_cash=start_cash)
        st = e.stats(trades, FEE, cand["goal_pct"], cand["stop_pct"],
                     start_cash)
        st["final_cash"] = round(cash, 2)
        out[seg] = st
    return out


def main():
    t0 = time.time()
    search = json.loads((ROOT / "bot_cherry_fee_search_result.json")
                        .read_text(encoding="utf-8"))
    cands = search["top"][:40]
    back_bars, back_T = e.load_tape("race_bars_back.npz", e.DAYS_BACK)
    back_gate = e.btc_gate(back_bars, back_T)
    back_mv = e.move_matrix(back_bars, back_T)
    front_bars, front_T = e.load_tape("race_bars.npz", e.DAYS_FRONT)
    front_gate = e.btc_gate(front_bars, front_T)
    front_mv = e.move_matrix(front_bars, front_T)
    results = []
    for i, c in enumerate(cands):
        back = eval_candidate(back_bars, back_gate, back_mv,
                              e.DAYS_BACK, c)
        min_half = min(back["half1"]["mean_net_pct"],
                       back["half2"]["mean_net_pct"])
        results.append(dict(candidate=c, back=back,
                            min_half_portfolio_net_pct=min_half,
                            clears_fee_both_halves=bool(min_half > 0)))
        if (i + 1) % 10 == 0:
            print(f"checked {i+1}/{len(cands)} {time.time()-t0:.1f}s",
                  flush=True)
    results.sort(key=lambda r: r["min_half_portfolio_net_pct"], reverse=True)
    best = results[0]
    # Front-tape check + ticket-size check on the best portfolio candidate.
    fb = best["candidate"]
    front = eval_candidate(front_bars, front_gate, front_mv,
                           e.DAYS_FRONT, fb)
    tickets = {}
    for tp in (0.10, 0.20, 0.35, 0.50, 0.75, 1.00):
        tickets[f"{tp:.2f}"] = eval_candidate(
            back_bars, back_gate, back_mv, e.DAYS_BACK, fb, trade_pct=tp)
    out = dict(
        format="scout_bot_cherry_candidates_v1",
        created_at=datetime.now(timezone.utc).isoformat(),
        fee_rt_pct=FEE, start_cash_usd=START_CASH,
        trade_pct=0.35, min_cash_usd=50.0, cooldown_min=90,
        note=("Portfolio simulation of the fee-search top 40 signal-level "
              "candidates on the back tape halves, plus front-tape and "
              "ticket-size check for the best portfolio candidate."),
        any_portfolio_positive_both_halves=bool(
            any(r["clears_fee_both_halves"] for r in results)),
        results=results,
        best_portfolio_candidate=best,
        best_front=front,
        best_ticket_size_check=tickets,
        elapsed_s=None,
    )
    out["elapsed_s"] = round(time.time() - t0, 2)
    path = ROOT / "bot_cherry_fee_candidates_result.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path} elapsed={out['elapsed_s']}s")
    for r in results[:10]:
        c = r["candidate"]
        b = r["back"]
        print(f"{c['coins']:<24} g={c['goal_pct']} s={c['stop_pct']} "
              f"h={c['hold_min']} mv={c['entry_move_pct']} | "
              f"H1 n={b['half1']['trades']} net%={b['half1']['mean_net_pct']:+.3f} "
              f"H2 n={b['half2']['trades']} net%={b['half2']['mean_net_pct']:+.3f} "
              f"clear={r['clears_fee_both_halves']}")
    print("front:", front["half1"]["mean_net_pct"],
          front["half2"]["mean_net_pct"])


if __name__ == "__main__":
    main()
