"""Pair-follow predictor: 1k contest test, Bitcoin-only comparison, back tape.

Front selection uses only learned days 0-61 and tune days 62-91.  Days 92-122
are not read here.  The back tape is the strict unseen test.

Usage:
  python race_pair_contest.py --stage front --limit 12
  python race_pair_contest.py --stage back --pair "ETH->HYPE"
"""
from __future__ import annotations

import argparse
import copy
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
import race_grid as rg
import race_grid_core as core
import racer_learn as rl
import race_split as sp


def _summary(st):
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


def _setting(template, lead, follow, lag, relation, gate="btc_trend",
             min_corr=0.0, corr_look=60, watch_mins=24, watch_move=0.025):
    s = copy.deepcopy(template)
    s["family"] = "pair_follow"
    s["params"] = dict(
        lead=f"{lead}USD", follow=f"{follow}USD", lag=int(lag),
        relation=1 if int(relation) >= 0 else -1,
        watch_mins=int(watch_mins), watch_move=float(watch_move),
        min_corr=float(min_corr), corr_look=int(corr_look),
    )
    s["gate"] = gate
    s.pop("coin_rule", None)
    s["pair_rule"] = f"{lead}->{follow}"
    return s


def score_front(setting, coins, record_trades=False):
    out = {}
    for name, (a, b) in (("learned", (0, sp.LEARN_END)),
                         ("tune", (sp.LEARN_END, sp.TUNE_END))):
        st = sp.eval_setting(setting, "1k", a, b, coins=coins)
        out[name] = _summary(st)
    return out


def score_btc_only(template, follower, gate="btc_trend", min_corr=0.0):
    s = _setting(template, "BTC", follower, 0, 1, gate=gate, min_corr=min_corr)
    return score_front(s, [f"{follower}USD"]), s


def _load_pair_table():
    return json.loads((ROOT / "pair_table.json").read_text(encoding="utf-8"))


def candidate_list(table, limit=12):
    """Pick pair candidates from learned measurements only."""
    ll = table["lead_lag"]["learned"]
    rows = []
    for key, v in ll.items():
        tl = v["tradeable_long"]
        if tl["events"] < 15 or tl["follow_hit_rate"] is None:
            continue
        avg = float(tl["avg_follow_size_pct"])
        hit = float(tl["follow_hit_rate"])
        corr = float(v["corr_window"])
        # A-priori learned score: hit rate times follow size, requiring a
        # positive average follow and enough events.  Never reads tune.
        score = hit * max(0.0, avg) * (1.0 + max(0.0, corr)) * (1.0 + min(tl["events"], 300) / 300.0)
        rows.append((score, key, v))
    rows.sort(reverse=True, key=lambda x: x[0])
    # Always include top by hit and top by event count to avoid a narrow pool.
    picked = []
    seen = set()
    for score, key, v in rows:
        if key not in seen:
            seen.add(key); picked.append(v)
        if len(picked) >= limit:
            break
    return picked[:limit]


def run_front(limit=12, gate="btc_trend", min_corr=0.0, out_file="pair_contest_front.json"):
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    template = cfg["active_setting"]
    table = _load_pair_table()
    # Baseline active setting on the same front windows.
    active = {}
    for name, (a, b) in (("learned", (0, sp.LEARN_END)),
                         ("tune", (sp.LEARN_END, sp.TUNE_END))):
        ast = sp.eval_setting(template, "1k", a, b)
        active[name] = _summary(ast)
    print("active baseline", {k: (v["wins"], v["attempts"], v["trades"], v["win_rate"]) for k, v in active.items()}, flush=True)

    cands = candidate_list(table, limit=limit)
    results = []
    t0 = time.time()
    for i, v in enumerate(cands):
        leader, follower = v["leader"], v["follower"]
        lag = int(v["best_lag_min"])
        rel = int(v["relation_sign"])
        s = _setting(template, leader, follower, lag, rel, gate=gate,
                     min_corr=min_corr)
        f = score_front(s, [f"{follower}USD"])
        # Bitcoin-only comparison on the same follower.
        bs, bsetting = score_btc_only(template, follower, gate=gate, min_corr=min_corr)
        rec = {
            "pair": f"{leader}->{follower}",
            "leader": leader, "follower": follower,
            "lag_min": lag, "relation_sign": rel,
            "corr_learned": v["corr_window"],
            "leadlag_learned": v["tradeable_long"],
            "pair_rule": f,
            "btc_only": bs,
        }
        results.append(rec)
        def _short(f):
            l = f["learned"]; t = f["tune"]
            return (f"L {l['wins']}/{l['attempts']} un{l['unfinished_trades']}@{l['unfinished_balance']} "
                    f"T {t['wins']}/{t['attempts']} un{t['unfinished_trades']}@{t['unfinished_balance']}")
        print(f"[{i+1}/{len(cands)}] {leader}->{follower} lag {lag} "
              f"pair {_short(f)} | btc {_short(bs)}", flush=True)
    # Choose on learned only.  Closed 1k wins first; if no closed attempt, use
    # unfinished balance and trade win rate as the learned intermediate score.
    def rank(f):
        L = f["learned"]
        un_bal = L.get("unfinished_balance")
        un_tr = L.get("unfinished_trades") or 0
        un_wr = ((L.get("unfinished_wins_trades") or 0) / un_tr) if un_tr else 0.0
        return (1 if (L.get("wins") or 0) > 0 else 0,
                (L.get("wins") or 0) - (L.get("losses") or 0),
                float(un_bal if un_bal is not None else 1000.0),
                L.get("wins") or 0,
                float(L.get("win_rate") or 0.0),
                un_wr,
                un_tr,
                L.get("trades") or 0)
    best_pair = sorted(results, key=lambda r: rank(r["pair_rule"]), reverse=True)[0]
    non_btc = [r for r in results if r["leader"] != "BTC"]
    best_non_btc = sorted(non_btc, key=lambda r: rank(r["pair_rule"]), reverse=True)[0] if non_btc else None
    btc_only_best = sorted(results, key=lambda r: rank(r["btc_only"]), reverse=True)[0] if results else None
    out = {
        "gate": gate, "min_corr": min_corr,
        "active_baseline": active,
        "template": template,
        "candidates": results,
        "best_pair_by_learned": best_pair["pair"] if best_pair else None,
        "best_non_btc_by_learned": best_non_btc["pair"] if best_non_btc else None,
        "best_btc_only_by_learned": btc_only_best["pair"] if btc_only_best else None,
        "elapsed_s": round(time.time() - t0, 1),
    }
    (ROOT / out_file).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out_file} in {out['elapsed_s']}s", flush=True)
    return out


def run_back(leader, follower, lag, relation, gate="btc_trend",
             min_corr=0.0, out_file="pair_back_score.json"):
    """Score one pair rule on the back tape, strict unseen Jan 1-Aug 12."""
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    template = cfg["active_setting"]
    setting = _setting(template, leader, follower, lag, relation,
                       gate=gate, min_corr=min_corr)
    meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
    back_file = ROOT / meta["file"]
    # Fresh process: switch simulator to back tape before any Data is made.
    core._WORKER_DATA = None
    rg.use_tape(back_file, meta["t0"], meta["days"])
    core.T = rg.T
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    ec = rl._cfg_for_eval(setting)
    ent, outs = core.get_outcomes(
        D, ec["family"], ec["params"], "1k", ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=ec["stop_idx"]
        if ec["risk_mode"] in ("dollar", "percent") else None, timing="auto")
    coins = [f"{follower}USD"]

    def summarize(states):
        wins = sum(int(s.get("wins") or 0) for s in states)
        losses = sum(int(s.get("losses") or 0) for s in states)
        trades = sum(int(s.get("trades") or 0) for s in states)
        tw = sum(int(s.get("wins_trades") or 0) for s in states)
        early = sum(int(s.get("early_stops") or 0) for s in states)
        un_trades = sum(int(s.get("unfinished_trades") or 0) for s in states)
        un_tw = sum(int(s.get("unfinished_wins_trades") or 0) for s in states)
        return {
            "starts": len(states),
            "paths": wins + losses, "wins": wins, "failed_paths": losses,
            "floor_hits": losses - early, "early_stops": early,
            "unfinished": sum(1 for s in states if s.get("unfinished")),
            "trades": trades, "trade_wins": tw,
            "trade_win_rate": round(tw / trades, 4) if trades else 0.0,
            "path_win_rate": round(wins / (wins + losses), 4) if (wins + losses) else 0.0,
            "unfinished_trades": un_trades,
            "unfinished_trade_win_rate": round(un_tw / un_trades, 4) if un_trades else 0.0,
        }

    unseen_days = int(meta["unseen_days"])
    states = []
    for day in range(unseen_days):
        states.append(core.simulate_contest_sequence(
            D, ent, outs, "1k", ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            start_t=day * 1440, end_t=unseen_days * 1440, coins=coins,
            no_rotate=bool(ec.get("no_rotate", False)),
            streak_pause_count=ec.get("streak_pause_count"),
            streak_pause_hours=ec.get("streak_pause_hours")))
    unseen = summarize(states)
    out = {"setting": setting, "tape": meta, "unseen_jan1_aug12": unseen,
           "read_days_92_122": False}
    (ROOT / out_file).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print("BACK", leader, follower, unseen, flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=("front", "back"), default="front")
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--gate", default="btc_trend")
    ap.add_argument("--min-corr", type=float, default=0.0)
    ap.add_argument("--leader", default=None)
    ap.add_argument("--follower", default=None)
    ap.add_argument("--lag", type=int, default=0)
    ap.add_argument("--relation", type=int, default=1)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    if a.stage == "front":
        run_front(a.limit, a.gate, a.min_corr, a.out or "pair_contest_front.json")
    else:
        run_back(a.leader, a.follower, a.lag, a.relation, a.gate,
                 a.min_corr, a.out or "pair_back_score.json")


if __name__ == "__main__":
    main()
