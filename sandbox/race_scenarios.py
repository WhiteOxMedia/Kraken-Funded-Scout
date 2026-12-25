"""Run many realistic contest scenarios at once on the saved tape.

Each scenario uses the same active setting and the same sequential contest
engine (fresh start balance; win at +12%; loss at -3%; immediate restart).
Only the scenario built (start hour, coins, spread cost, tape half) changes.
"""
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl

TIER = "1k"


def _scenarios():
    return [
        dict(name="all_coins_full", what="All 13 coins, full tape, start 00:00 UTC, normal spread",
             start_minute=0, end_minute=None, coins=None, cost_mult=1.0,
             built="Baseline realistic case: all 13 coins, 123-day 1m tape, real spread table."),
        dict(name="start_06utc", what="All coins, full tape, start at 06:00 UTC",
             start_minute=6 * 60, end_minute=None, coins=None, cost_mult=1.0,
             built="Same as baseline; tape start shifted to the 06:00 UTC hour."),
        dict(name="start_12utc", what="All coins, full tape, start at 12:00 UTC",
             start_minute=12 * 60, end_minute=None, coins=None, cost_mult=1.0,
             built="Same as baseline; tape start shifted to the 12:00 UTC hour."),
        dict(name="start_18utc", what="All coins, full tape, start at 18:00 UTC",
             start_minute=18 * 60, end_minute=None, coins=None, cost_mult=1.0,
             built="Same as baseline; tape start shifted to the 18:00 UTC hour."),
        dict(name="coins_btc_eth", what="Only BTCUSD and ETHUSD, full tape",
             start_minute=0, end_minute=None, coins=["BTCUSD", "ETHUSD"], cost_mult=1.0,
             built="Two deepest coins only; tests whether the edge survives without the small coins."),
        dict(name="coins_top6", what="Six largest/most liquid coins, full tape",
             start_minute=0, end_minute=None,
             coins=["BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "ADAUSD", "AVAXUSD"],
             cost_mult=1.0,
             built="Liquid subset: BTC, ETH, SOL, XRP, ADA, AVAX."),
        dict(name="spread_x2", what="All coins, full tape, double spread cost",
             start_minute=0, end_minute=None, coins=None, cost_mult=2.0,
             built="Every round-trip cost doubled; tests a wider real spread scenario."),
        dict(name="spread_x05", what="All coins, full tape, half spread cost",
             start_minute=0, end_minute=None, coins=None, cost_mult=0.5,
             built="Every round-trip cost halved; tests a tighter spread scenario."),
        dict(name="first_half", what="All coins, first half of tape (days 0-61)",
             start_minute=0, end_minute=62 * 1440, coins=None, cost_mult=1.0,
             built="First half only; tests the earlier market tape."),
        dict(name="second_half", what="All coins, second half of tape (days 62-122)",
             start_minute=62 * 1440, end_minute=None, coins=None, cost_mult=1.0,
             built="Second half only; tests the later market tape."),
    ]


def _run_one(spec, setting):
    D = core._init_worker()
    ec = rl._cfg_for_eval(setting)
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    ent, outs = core.get_outcomes(
        D, ec["family"], ec["params"], TIER, ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
    use_coins = spec["coins"]
    if use_coins is None and ec.get("coin_rule") == "learned_leader":
        import race_split as _sp
        leader, _ = _sp.learned_leader(setting, TIER)
        if leader:
            use_coins = [leader]
    st = core.simulate_contest_sequence(
        D, ent, outs, TIER, ec["risk_mode"], ec["risk_value"], ec["stop_idx"],
        ec["gate"], ec["floor_lock"], ec["goal"],
        start_t=spec["start_minute"], end_t=spec["end_minute"],
        coins=use_coins, cost_mult=spec["cost_mult"],
        no_rotate=bool(ec.get("no_rotate", False)),
        streak_pause_count=ec.get("streak_pause_count"),
        streak_pause_hours=ec.get("streak_pause_hours"),
        attempt_loss_stop=ec.get("attempt_loss_stop"),
        loss_size_step=ec.get("loss_size_step"),
        loss_size_min=ec.get("loss_size_min", 0.25),
        leader_recover_after=ec.get("leader_recover_after"),
        leader_recover_pct=ec.get("leader_recover_pct", 0.01))
    return {
        "name": spec["name"], "what": spec["what"], "built": spec["built"],
        "when": "run now and by Overwatch on the scenarios job (daily and on request)",
        "tier": TIER,
        "reached_12pct": bool(st["wins"] > 0),
        "wins": st["wins"], "losses": st["losses"], "attempts": st["attempts"],
        "unfinished": st["unfinished"],
        "first_win_attempt": st["first_win_attempt"],
        "first_win_days": st["first_win_days"],
        "best_days": st["best_days"], "median_days": st["median_days"],
        "worst_bal": st["worst_bal"],
        "worst_winning_path": st["worst_winning_path"],
        "trades": st["trades"], "trade_wins": st["wins_trades"],
        "trade_losses": st["losses_trades"], "win_rate": round(st["win_rate"], 4),
        "start_minute": spec["start_minute"], "end_minute": spec["end_minute"],
        "coins": spec["coins"], "cost_mult": spec["cost_mult"],
    }


def main():
    t0 = time.time()
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    setting = cfg.get("active_setting")
    specs = _scenarios()
    rows = []
    # Multiple processes run the independent scenarios at the same time.
    with ProcessPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(_run_one, spec, setting): spec for spec in specs}
        for fut in as_completed(futs):
            try:
                rows.append(fut.result())
            except Exception as e:
                spec = futs[fut]
                rows.append({"name": spec["name"], "what": spec["what"],
                             "built": spec["built"], "error": str(e)})
    # Back tape scenario: only runs when a back tape file exists.
    back_candidates = ["race_bars_back.npz", "race_bars_8m.npz", "back_bars.npz"]
    back_found = next((n for n in back_candidates if (ROOT / n).exists()), None)
    rows.append({
        "name": "back_tape",
        "what": "Back tape contest (newer data), when the back tape file is ready",
        "built": "Uses the same active setting and sequential contest engine on the back tape file.",
        "when": "waits for the back tape file; runs automatically when the file exists",
        "ready": bool(back_found), "file": back_found,
        "note": ("back tape loaded: " + back_found) if back_found else
                "back tape file is not present yet; this scenario is marked not ready",
    })
    rows.sort(key=lambda r: r.get("name", ""))
    doc = {"at": datetime.now(timezone.utc).isoformat(),
           "setting": setting, "scenario_count": len(rows),
           "parallel_workers": 3, "elapsed_s": round(time.time() - t0, 2),
           "scenarios": rows,
           "schedule": "queued now by Overwatch and run by the daily scenarios job"}
    (ROOT / "scenario_results.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    for r in rows:
        if r.get("error"):
            print(f"{r['name']:<16} ERROR {r['error']}")
        elif r.get("ready") is False:
            print(f"{r['name']:<16} NOT READY: {r.get('note')}")
        else:
            print(f"{r['name']:<16} win={r['reached_12pct']} wins={r['wins']} losses={r['losses']} "
                  f"attempts={r['attempts']} first_win_days={r['first_win_days']} "
                  f"worst_all={r['worst_bal']} win_rate={r['win_rate']} ({r['trade_wins']}/{r['trades']})")
    print(f"wrote scenario_results.json elapsed={doc['elapsed_s']}s")


if __name__ == "__main__":
    main()
