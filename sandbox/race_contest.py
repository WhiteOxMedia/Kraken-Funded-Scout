"""Run the tier contest on the saved tape with the active setting.

Contest rule on each tier: a fresh tier-start balance. Pass at +12% before
the balance ever touches the tier floor (start - 3%). A failed attempt
restarts at once from the tier start balance on the next signal. The
scoreboard keeps attempts, wins, losses, days per win and trade win rate.
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl

TIERS = ["1k", "10k", "25k", "100k"]


def _stamp(minutes):
    ts = rg.T0 + int(minutes * 60)
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M")


def _summary(tier, st):
    return dict(
        tier=tier,
        start=rg.TIERS[tier]["start"],
        target=rg.TIERS[tier]["target"],
        floor=rg.TIERS[tier]["floor"],
        reached_12pct=bool(st.get("wins", 0) > 0),
        attempts=st.get("attempts"),
        wins=st.get("wins"),
        losses=st.get("losses"),
        unfinished=bool(st.get("unfinished")),
        first_win_attempt=st.get("first_win_attempt"),
        first_win_days=st.get("first_win_days"),
        first_win_worst_bal=st.get("first_win_worst_bal"),
        first_win_start_utc=_stamp(st["first_win_start_utc"]) if st.get("first_win_start_utc") is not None else None,
        first_win_end_utc=_stamp(st["first_win_end_utc"]) if st.get("first_win_end_utc") is not None else None,
        best_days=st.get("best_days"),
        median_days=st.get("median_days"),
        worst_bal_all=st.get("worst_bal"),
        worst_winning_path=st.get("worst_winning_path"),
        trades=st.get("trades"),
        trade_wins=st.get("wins_trades"),
        trade_losses=st.get("losses_trades"),
        win_rate=round(float(st.get("win_rate", 0.0)), 4),
    )


def run(setting=None, tiers=None, start_minute=0, end_minute=None,
        coins=None, cost_mult=1.0):
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    setting = setting or cfg.get("active_setting")
    ec = rl._cfg_for_eval(setting)
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    rows = {}
    t0 = time.time()
    for tier in (tiers or TIERS):
        only_si = (ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent")
                   else None)
        ent, outs = core.get_outcomes(
            D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
            ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
            ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
        use_coins = coins
        if use_coins is None and ec.get("coin_rule") == "learned_leader":
            import race_split as _sp
            leader, _ = _sp.learned_leader(setting, tier)
            if leader:
                use_coins = [leader]
        st = core.simulate_contest_sequence(
            D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            start_t=start_minute, end_t=end_minute, coins=use_coins,
            cost_mult=cost_mult, no_rotate=bool(ec.get("no_rotate", False)))
        rows[tier] = _summary(tier, st)
    doc = {"at": datetime.now(timezone.utc).isoformat(),
           "setting": setting, "coin_timing": "used", "tiers": rows,
           "scenario": {"start_minute": start_minute, "end_minute": end_minute,
                        "coins": coins, "cost_mult": cost_mult},
           "elapsed_s": round(time.time() - t0, 2)}
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="contest_results.json")
    ap.add_argument("--tier", default="all")
    a = ap.parse_args()
    tiers = TIERS if a.tier == "all" else [a.tier]
    doc = run(tiers=tiers)
    out = Path(a.out)
    if not out.is_absolute():
        out = ROOT / out
    out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    for tier, r in doc["tiers"].items():
        print(
            f"{tier:>4}  reached_12pct={r['reached_12pct']}  wins={r['wins']}  "
            f"losses={r['losses']}  attempts={r['attempts']}  "
            f"first_win_attempt={r['first_win_attempt']}  "
            f"first_win_days={r['first_win_days']}  best_days={r['best_days']}  "
            f"worst_all={r['worst_bal_all']}  worst_win={r['worst_winning_path']}  "
            f"win_rate={r['win_rate']} ({r['trade_wins']}/{r['trades']})")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
