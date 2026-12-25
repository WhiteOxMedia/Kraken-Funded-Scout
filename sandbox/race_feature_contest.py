"""Contest scoring for live pattern and coin-history inputs and vetoes.

Front uses only days 0-61 (learned) and 62-91 (tune), all four tiers.  Days
92-122 are never read.  Back stage is the strict unseen Jan 1-Aug 12 tape.
"""
from __future__ import annotations

import argparse
import copy
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl
import race_split as sp

TIERS = ("1k", "10k", "25k", "100k")


def _summ(st):
    out = sp._summary(st)
    out.update({
        "unfinished": bool(st.get("unfinished")),
        "unfinished_balance": st.get("unfinished_balance"),
        "unfinished_worst_bal": st.get("unfinished_worst_bal"),
        "unfinished_trades": st.get("unfinished_trades"),
        "unfinished_wins_trades": st.get("unfinished_wins_trades"),
        "unfinished_losses_trades": st.get("unfinished_losses_trades"),
    })
    return out


def score_split(setting, tier):
    leader = None
    coins = None
    if setting.get("coin_rule") == "learned_leader":
        leader, _ = sp.learned_leader(setting, tier)
        if leader:
            coins = [leader]
    learned = sp.eval_setting(setting, tier, 0, sp.LEARN_END, coins=coins)
    tune = sp.eval_setting(setting, tier, sp.LEARN_END, sp.TUNE_END, coins=coins)
    L = _summ(learned)
    U = _summ(tune)
    if leader:
        L["leader"] = leader
        U["leader"] = leader
    return {"learned": L, "tune": U}


def make_candidates(template):
    cands = {}

    def add(name, kind, **changes):
        s = copy.deepcopy(template)
        for k, v in changes.items():
            if k == "params":
                s["params"] = copy.deepcopy(v)
            else:
                s[k] = v
        cands[name] = {"kind": kind, "setting": s}

    # Pattern standalone family: live patterns.py episodes, long-only.
    for variant, extra in (
        ("reversal", {}), ("candles", {}), ("trend", {}),
        ("support", {}), ("overall_bias", {}),
        ("all_bullish", {}), ("high_conf60", {"variant": "all_bullish", "min_conf": 60.0}),
    ):
        name = f"pattern_{variant}"
        p = {"variant": extra.get("variant", variant)}
        if "min_conf" in extra:
            p["min_conf"] = extra["min_conf"]
        add(name, "pattern_standalone", family="pattern_setup", params=p,
            gate=template.get("gate", "btc_trend"))

    # Coin-history standalone family: own move, usual size, spread, hour,
    # capacity, combo.
    for mode in ("move", "size", "hour", "spread", "capacity", "combo"):
        add(f"history_{mode}", "history_standalone", family="history_setup",
            params={"mode": mode}, gate=template.get("gate", "btc_trend"))

    # Vetoes on the active thrust rule.
    for gate in ("pattern_bearish_veto", "pattern_bullish_required"):
        add(gate, "pattern_veto", gate=gate)
    for gate in ("history_hour_veto", "history_hour_up_veto",
                 "history_spread_veto", "history_usual_low_veto",
                 "history_move_veto", "history_capacity_veto",
                 "history_combo_veto"):
        add(gate, "history_veto", gate=gate)
    return cands


def front_pass(res):
    """Strict front bar: reach +12% in both allowed halves at 1k."""
    l = res["tiers"]["1k"]["learned"]
    u = res["tiers"]["1k"]["tune"]
    return bool((l.get("wins") or 0) > 0 and (u.get("wins") or 0) > 0)


def front_rank_key(item):
    name, res = item
    tiers = res["tiers"]
    won_halves = 0
    wins = 0
    best_wr = 0.0
    for t in TIERS:
        l = tiers[t]["learned"]; u = tiers[t]["tune"]
        if (l.get("wins") or 0) > 0:
            won_halves += 1
        if (u.get("wins") or 0) > 0:
            won_halves += 1
        wins += int(l.get("wins") or 0) + int(u.get("wins") or 0)
        best_wr = max(best_wr, float(u.get("win_rate") or 0.0),
                      float(l.get("win_rate") or 0.0))
    l1 = tiers["1k"]["learned"]; u1 = tiers["1k"]["tune"]
    return (
        1 if front_pass(res) else 0,
        won_halves,
        int(u1.get("wins") or 0) + int(l1.get("wins") or 0),
        wins,
        best_wr,
        name,
    )


def run_front():
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    template = cfg["active_setting"]
    cands = make_candidates(template)
    t0 = time.time()
    out = {
        "meta": {
            "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "front_windows": {"learned": "days 0-61", "tune": "days 62-91"},
            "read_days_92_122": False,
            "front_pass": "wins > 0 in both learned and tune at 1k",
            "back_pass": "unseen 1k path_win_rate > 0.50 and trade_win_rate > 0.75",
            "tiers": list(TIERS),
            "baseline": template,
        },
        "baseline": {"tiers": {}},
        "candidates": {},
    }
    print("scoring baseline ...", flush=True)
    for tier in TIERS:
        r = score_split(template, tier)
        out["baseline"]["tiers"][tier] = r
        l = r["learned"]; u = r["tune"]
        print(f"BASE {tier:>4s} L {l.get('leader')} W{l['wins']:>2d}/A{l['attempts']:>2d} "
              f"tr{l['trades']:>4d} wr{l['win_rate']:.3f} | "
              f"T W{u['wins']:>2d}/A{u['attempts']:>2d} tr{u['trades']:>4d} "
              f"wr{u['win_rate']:.3f}", flush=True)
    for name, c in cands.items():
        setting = c["setting"]
        res = {"kind": c["kind"], "setting": setting, "tiers": {}}
        for tier in TIERS:
            try:
                res["tiers"][tier] = score_split(setting, tier)
            except Exception as e:
                res["tiers"][tier] = {"error": repr(e)}
        res["front_pass"] = front_pass(res) if all(
            "error" not in res["tiers"][t] for t in TIERS) else False
        out["candidates"][name] = res
        # save incremental after each candidate
        (ROOT / "feature_contest_front.json").write_text(
            json.dumps(out, indent=2) + "\n", encoding="utf-8")
        bits = []
        for tier in TIERS:
            rr = res["tiers"][tier]
            if "error" in rr:
                bits.append(f"{tier}:ERR")
                continue
            l = rr["learned"]; u = rr["tune"]
            bits.append(f"{tier}:L{l['wins']}/{l['attempts']} U{u['wins']}/{u['attempts']} "
                        f"wrL{l['win_rate']:.2f} wrU{u['win_rate']:.2f} trU{u['trades']}")
        print(f"{name:26s} pass={res['front_pass']} | " + " | ".join(bits), flush=True)
    out["elapsed_s"] = round(time.time() - t0, 1)
    (ROOT / "feature_contest_front.json").write_text(
        json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote feature_contest_front.json in {out['elapsed_s']}s", flush=True)


def summarize_states(states):
    wins = sum(int(s.get("wins") or 0) for s in states)
    losses = sum(int(s.get("losses") or 0) for s in states)
    trades = sum(int(s.get("trades") or 0) for s in states)
    tw = sum(int(s.get("wins_trades") or 0) for s in states)
    un_trades = sum(int(s.get("unfinished_trades") or 0) for s in states)
    un_tw = sum(int(s.get("unfinished_wins_trades") or 0) for s in states)
    days = [d for s in states for d in (s.get("win_days") or [])]
    return {
        "starts": len(states),
        "paths": wins + losses,
        "wins": wins,
        "failed_paths": losses,
        "floor_hits": losses - sum(int(s.get("early_stops") or 0) for s in states),
        "early_stops": sum(int(s.get("early_stops") or 0) for s in states),
        "unfinished": sum(1 for s in states if s.get("unfinished")),
        "trades": trades,
        "trade_wins": tw,
        "trade_win_rate": round(tw / trades, 4) if trades else 0.0,
        "path_win_rate": round(wins / (wins + losses), 4) if (wins + losses) else 0.0,
        "days_per_win_mean": round(statistics.mean(days), 4) if days else None,
        "unfinished_trades": un_trades,
        "unfinished_trade_win_rate": (round(un_tw / un_trades, 4)
                                      if un_trades else 0.0),
    }


def run_back(name, tiers=TIERS, out_file="feature_contest_back.json"):
    front = json.loads((ROOT / "feature_contest_front.json").read_text(encoding="utf-8"))
    if name == "baseline":
        setting = copy.deepcopy(front["meta"]["baseline"])
    else:
        cand = front["candidates"][name]
        setting = cand["setting"]
    meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
    back_file = ROOT / meta["file"]
    # Guard: pattern features must exist for the back window.
    uses_pattern = (setting["family"] == "pattern_setup" or
                    str(setting.get("gate", "")).startswith("pattern_"))
    if uses_pattern:
        if not (ROOT / "pattern_back.npz").exists() or not (ROOT / "pattern_back_events.json").exists():
            raise SystemExit("back pattern cache missing; run race_pattern_scan.py --tape back first")
    if setting["family"] == "history_setup" or str(setting.get("gate", "")).startswith("history_"):
        if not (ROOT / "history_cache_back.npz").exists():
            raise SystemExit("back history cache missing")
    t0 = time.time()
    # Leaders learned only on front days 0-61, before switching tape.
    leaders = {}
    for tier in tiers:
        if setting.get("coin_rule") == "learned_leader":
            leader, _ = sp.learned_leader(setting, tier)
            leaders[tier] = leader or "NEARUSD"
        else:
            leaders[tier] = None
    core._WORKER_DATA = None
    rg.use_tape(back_file, meta["t0"], meta["days"])
    core.T = rg.T
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    ec = rl._cfg_for_eval(setting)
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    kw = dict(
        streak_pause_count=ec.get("streak_pause_count"),
        streak_pause_hours=ec.get("streak_pause_hours"),
        attempt_loss_stop=ec.get("attempt_loss_stop"),
        loss_size_step=ec.get("loss_size_step"),
        loss_size_min=ec.get("loss_size_min", 0.25),
        leader_recover_after=ec.get("leader_recover_after"),
        leader_recover_pct=ec.get("leader_recover_pct", 0.01),
    )
    unseen_days = int(meta["unseen_days"])
    out = {"candidate": name, "setting": setting,
           "tape": {"file": meta["file"], "unseen_days": unseen_days},
           "read_days_92_122": False, "tiers": {}}
    for tier in tiers:
        ent, outs = core.get_outcomes(
            D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
            ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
            ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
        coins = [leaders[tier]] if leaders.get(tier) else None
        states = []
        for day in range(unseen_days):
            states.append(core.simulate_contest_sequence(
                D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
                ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
                start_t=day * 1440, end_t=unseen_days * 1440, coins=coins,
                no_rotate=bool(ec.get("no_rotate", False)), **kw))
        s = summarize_states(states)
        s["leader_from_front_learned"] = leaders.get(tier)
        out["tiers"][tier] = s
        print(f"BACK {name} {tier:>4s} leader={leaders.get(tier)} {s}", flush=True)
    out["elapsed_s"] = round(time.time() - t0, 1)
    (ROOT / out_file).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out_file} in {out['elapsed_s']}s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["front", "back"], required=True)
    ap.add_argument("--candidate", default=None)
    ap.add_argument("--tiers", default="all")
    ap.add_argument("--out", default="feature_contest_back.json")
    args = ap.parse_args()
    if args.stage == "front":
        run_front()
    else:
        tiers = TIERS if args.tiers == "all" else tuple(args.tiers.split(","))
        name = args.candidate or "baseline"
        run_back(name, tiers, args.out)


if __name__ == "__main__":
    main()
