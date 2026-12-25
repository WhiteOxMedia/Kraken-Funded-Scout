"""Explain the floor-hit attempts for the active tier-1 setting.

Runs the same 30 unseen starts (days 62-91) with trade recording, then groups
the floor-hit attempts by the largest loss component, coin and entry hour.
"""
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl
import race_split as sp


def load_setting():
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    return cfg.get("active_setting")


def run_floor_hits(setting, tier="1k", starts=range(62, 92)):
    ec = rl._cfg_for_eval(setting)
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    ent, outs = core.get_outcomes(
        D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
    leader, _ = sp.learned_leader(setting, tier)
    rows = []
    for day in starts:
        st = core.simulate_contest_sequence(
            D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            start_t=int(day) * 1440, coins=[leader],
            no_rotate=bool(ec.get("no_rotate", False)), record_trades=True)
        for rec in st.get("losses_detail_all") or []:
            rec = dict(rec)
            rec["origin_day"] = int(day)
            rows.append(rec)
    return leader, rows


def explain(rec):
    trades = rec.get("trades_log") or []
    floor = rec.get("floor_event") or {}
    closed = [t for t in trades if t.get("kind") != "rotate"]
    rotations = [t for t in trades if t.get("kind") == "rotate"]
    neg = [t for t in trades if float(t.get("pnl") or 0.0) < 0]
    pos = [t for t in trades if float(t.get("pnl") or 0.0) > 0]
    closed_loss = sum(float(t["pnl"]) for t in neg)
    closed_gain = sum(float(t["pnl"]) for t in pos)
    open_loss = sum(float(q.get("mark_pnl") or 0.0) for q in floor.get("open") or [])
    total_loss = float(rec.get("final_bal") or 0.0) - 1000.0
    biggest = min(neg, key=lambda t: float(t["pnl"])) if neg else None
    biggest_loss = float(biggest["pnl"]) if biggest else 0.0
    rotation_loss = sum(float(t["pnl"]) for t in rotations if float(t["pnl"]) < 0)
    open_abs = abs(open_loss)
    biggest_abs = abs(biggest_loss)
    rotation_abs = abs(rotation_loss)
    other_abs = max(0.0, abs(closed_loss) - biggest_abs - rotation_abs)
    parts = {
        "open_mark_at_floor": open_abs,
        "single_large_closed_loss": biggest_abs,
        "rotation_loss": rotation_abs,
        "many_small_closed_losses": other_abs,
    }
    cause = max(parts, key=parts.get) if any(parts.values()) else "floor_at_entry"
    if not trades and not floor.get("open"):
        cause = "floor_at_entry"
    coin = biggest["coin"] if biggest else ((floor.get("open") or [{}])[0].get("coin") if floor.get("open") else None)
    hour = int(biggest["entry_hour"]) if biggest else (
        int((floor.get("open") or [{}])[0].get("entry_t", 0) % 1440 // 60)
        if floor.get("open") else None)
    return {
        "origin_day": int(rec.get("origin_day", int(rec["start"]) // 1440)),
        "attempt": int(rec.get("attempt") or 0),
        "start_day": int(rec["start"]) // 1440,
        "days_to_floor": rec.get("days"),
        "trades": int(rec.get("trades") or 0),
        "closed_trades": len(closed),
        "rotation_trades": len(rotations),
        "losing_trades": len(neg),
        "winning_trades": len(pos),
        "closed_loss": round(closed_loss, 2),
        "closed_gain": round(closed_gain, 2),
        "open_mark_loss": round(open_loss, 2),
        "total_loss": round(total_loss, 2),
        "avg_loss_per_losing_trade": round(closed_loss / len(neg), 2) if neg else 0.0,
        "biggest_loss": round(biggest_loss, 2),
        "biggest_coin": coin,
        "biggest_entry_hour": hour,
        "cause": cause,
        "cause_amount": round(parts.get(cause, 0.0), 2),
        "coins": dict(Counter(t["coin"] for t in trades)),
        "entry_hours": dict(Counter(int(t["entry_hour"]) for t in trades)),
        "floor_event": floor,
    }


def main():
    setting = load_setting()
    leader, recs = run_floor_hits(setting)
    rows = [explain(r) for r in recs]
    by_cause = defaultdict(list)
    by_coin = defaultdict(list)
    by_hour = defaultdict(list)
    by_origin = defaultdict(list)
    for r in rows:
        by_cause[r["cause"]].append(r)
        by_origin[r["origin_day"]].append(r)
        if r["biggest_coin"]:
            by_coin[r["biggest_coin"]].append(r)
        if r["biggest_entry_hour"] is not None:
            by_hour[r["biggest_entry_hour"]].append(r)

    def agg(group):
        return {
            "count": len(group),
            "total_loss": round(sum(x["total_loss"] for x in group), 2),
            "avg_loss": round(statistics.mean(x["total_loss"] for x in group), 2),
            "avg_trades": round(statistics.mean(x["trades"] for x in group), 2),
            "avg_days": round(statistics.mean(x["days_to_floor"] for x in group), 2),
            "avg_loss_per_trade": round(statistics.mean(x["avg_loss_per_losing_trade"] for x in group), 2),
        }

    causes = {k: agg(v) for k, v in by_cause.items()}
    coins = {k: agg(v) for k, v in by_coin.items()}
    hours = {k: agg(v) for k, v in by_hour.items()}
    origins = {k: agg(v) for k, v in by_origin.items()}
    biggest_cause = max(causes.items(), key=lambda kv: abs(kv[1]["total_loss"])) if causes else None
    out = {
        "setting": setting,
        "leader": leader,
        "starts": 30,
        "floor_hits": len(rows),
        "causes": causes,
        "coins": coins,
        "hours": hours,
        "origins": origins,
        "biggest_cause": {"name": biggest_cause[0], **biggest_cause[1]} if biggest_cause else None,
        "rows": rows,
    }
    (ROOT / "floor_causes.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    lines = []
    lines.append(f"leader {leader}  floor hits {len(rows)}")
    lines.append("cause                         count  total_loss  avg_loss  avg_trades  avg_days  avg_loss/trade")
    for name, a in sorted(causes.items(), key=lambda kv: abs(kv[1]["total_loss"]), reverse=True):
        lines.append(f"{name:<28} {a['count']:>5} {a['total_loss']:>11.2f} {a['avg_loss']:>9.2f} "
                     f"{a['avg_trades']:>10.2f} {a['avg_days']:>9.2f} {a['avg_loss_per_trade']:>14.2f}")
    lines.append("")
    lines.append("coin    count  total_loss  avg_loss  avg_trades  avg_days")
    for name, a in sorted(coins.items(), key=lambda kv: abs(kv[1]["total_loss"]), reverse=True):
        lines.append(f"{name:<7} {a['count']:>5} {a['total_loss']:>11.2f} {a['avg_loss']:>9.2f} "
                     f"{a['avg_trades']:>10.2f} {a['avg_days']:>9.2f}")
    lines.append("")
    lines.append("hour  count  total_loss  avg_loss  avg_trades  avg_days")
    for name, a in sorted(hours.items(), key=lambda kv: abs(kv[1]["total_loss"]), reverse=True):
        lines.append(f"{name:>4} {a['count']:>5} {a['total_loss']:>11.2f} {a['avg_loss']:>9.2f} "
                     f"{a['avg_trades']:>10.2f} {a['avg_days']:>9.2f}")
    lines.append("")
    lines.append("origin start  floor_hits  total_loss  avg_loss  avg_trades  avg_days")
    for name, a in sorted(origins.items(), key=lambda kv: (-kv[1]["count"], kv[0])):
        lines.append(f"{name:>12} {a['count']:>11} {a['total_loss']:>11.2f} {a['avg_loss']:>9.2f} "
                     f"{a['avg_trades']:>10.2f} {a['avg_days']:>9.2f}")
    lines.append("")
    lines.append("per floor hit: origin attempt start trades loss avg/trade biggest coin hour days cause")
    for r in sorted(rows, key=lambda x: (x["origin_day"], x["attempt"])):
        lines.append(f"{r['origin_day']:>3} {r['attempt']:>3} {r['start_day']:>3} {r['trades']:>3} "
                     f"{r['total_loss']:>8.2f} {r['avg_loss_per_losing_trade']:>8.2f} "
                     f"{r['biggest_loss']:>8.2f} {str(r['biggest_coin']):<7} "
                     f"{str(r['biggest_entry_hour']):>4} {r['days_to_floor']:>6} {r['cause']}")
    txt = "\n".join(lines) + "\n"
    (ROOT / "floor_causes.txt").write_text(txt, encoding="utf-8")
    print(txt)
    print("wrote floor_causes.json / floor_causes.txt")


if __name__ == "__main__":
    main()
