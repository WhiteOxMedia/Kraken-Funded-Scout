"""Aggregate the exit-rule sweep shards into the Anthony decision table.

Reads every sweep_out/*__race_exit_sweep.json shard (or exit_sweep_results.jsonl
when shards are not all present) and writes exit_sweep_report.json +
exit_sweep_report.md. Reads no live settings and writes none.
"""
from __future__ import annotations

import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
TIERS = ("1k", "10k", "25k", "100k")


def _load():
    versions = {}
    meta = {}
    audit = None
    sources = []
    for p in sorted((ROOT / "sweep_out").glob("*__race_exit_sweep.json")):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"skip unreadable {p.name}: {exc}")
            continue
        sources.append(p.name)
        for v in doc.get("versions") or []:
            name = v.get("version")
            if name and not v.get("error"):
                versions[name] = v
            elif name:
                print(f"ERROR {name}: {v.get('error')}")
        for k in ("job_id", "unseen_days", "rule", "entry"):
            if k in doc:
                meta[k] = doc[k]
        if doc.get("part_sell_at_100") and audit is None:
            audit = doc["part_sell_at_100"]
    if not versions:
        jl = ROOT / "exit_sweep_results.jsonl"
        if jl.exists():
            for line in jl.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                doc = json.loads(line)
                for v in doc.get("versions") or doc.get("results") or []:
                    if v.get("version"):
                        versions[v.get("version")] = v
                if doc.get("part_sell_at_100") and audit is None:
                    audit = doc["part_sell_at_100"]
    return versions, meta, audit, sources


def _row(v):
    tiers = v.get("tiers") or {}
    t1 = tiers.get("1k") or {}
    rest = {t: tiers.get(t) or {} for t in TIERS[1:]}
    days = t1.get("days_to_12pct_median")
    row = {
        "version": v.get("version"),
        "style": v.get("style"),
        "goal_pct": round(float(v["goal"]) * 100, 2) if v.get("goal") is not None else None,
        "stop_pct": round(float(v["stop"]) * 100, 2) if v.get("stop") is not None else None,
        "trail_pct": round(float(v["trail"]) * 100, 2) if v.get("trail") is not None else None,
        "hold_min": v.get("hold"),
        "parts": v.get("parts"),
        "steps_mult": v.get("steps_mult"),
        "t1_wins": t1.get("wins"),
        "t1_paths": t1.get("paths"),
        "t1_path_wr": t1.get("path_win_rate"),
        "t1_trade_wr": t1.get("trade_win_rate"),
        "t1_above_cost": t1.get("above_cost_share"),
        "t1_days_med": days,
        "t1_floor_hits": t1.get("floor_hits"),
        "t1_early_stops": t1.get("early_stops"),
        "tiers": {
            t: {
                "wins": (tiers.get(t) or {}).get("wins"),
                "paths": (tiers.get(t) or {}).get("paths"),
                "path_wr": (tiers.get(t) or {}).get("path_win_rate"),
                "trade_wr": (tiers.get(t) or {}).get("trade_win_rate"),
                "above_cost": (tiers.get(t) or {}).get("above_cost_share"),
                "days_med": (tiers.get(t) or {}).get("days_to_12pct_median"),
                "floor_hits": (tiers.get(t) or {}).get("floor_hits"),
            }
            for t in TIERS
        },
        "all_tiers_win": all(((tiers.get(t) or {}).get("wins") or 0) > 0 for t in TIERS),
    }
    return row


def _sort_key(r):
    # Prefer more tier-1 wins, then better path WR, then better trade WR.
    return (
        -(r["t1_wins"] or 0),
        -(r["t1_path_wr"] or 0.0),
        -(r["t1_trade_wr"] or 0.0),
        r["t1_days_med"] if r["t1_days_med"] is not None else 1e9,
    )


def _pick(rows, style):
    rs = [r for r in rows if r["style"] == style]
    if not rs:
        return None
    return sorted(rs, key=_sort_key)[0]


def _best_path_wr(rows, style):
    rs = [r for r in rows if r["style"] == style and (r["t1_paths"] or 0) > 0]
    if not rs:
        return None
    return sorted(rs, key=lambda r: (-(r["t1_path_wr"] or 0), -(r["t1_paths"] or 0)))[0]


def _best_trade_wr(rows, style):
    rs = [r for r in rows if r["style"] == style and (r["t1_paths"] or 0) > 0]
    if not rs:
        return None
    return sorted(rs, key=lambda r: (-(r["t1_trade_wr"] or 0),
                                     -(r["t1_above_cost"] or 0),
                                     -(r["t1_wins"] or 0)))[0]


def _line(r):
    if not r:
        return "  (none)"
    tiers = " | ".join(
        f"{t}:{(r['tiers'][t]['wins'] or 0)}/{(r['tiers'][t]['paths'] or 0)}"
        f" ({(r['tiers'][t]['path_wr'] or 0)*100:.1f}%)"
        for t in TIERS
    )
    days = "n/a" if r["t1_days_med"] is None else f"{r['t1_days_med']:.2f}d"
    return (
        f"- `{r['version']}` [{r['style']}] g={r['goal_pct']}% s={r['stop_pct']}% "
        f"h={r['hold_min']}m trail={r['trail_pct']}% parts={r['parts']} steps={r['steps_mult']}\n"
        f"  - tier1: wins={r['t1_wins']} paths={r['t1_paths']} "
        f"pathWR={(r['t1_path_wr'] or 0)*100:.2f}% "
        f"tradeWR={(r['t1_trade_wr'] or 0)*100:.2f}% "
        f"aboveCost={(r['t1_above_cost'] or 0)*100:.2f}% days(med)={days} "
        f"floorHits={r['t1_floor_hits']} earlyStops={r['t1_early_stops']}\n"
        f"  - all tiers (wins/paths/pathWR): {tiers}\n"
        f"  - all four tiers win: {r['all_tiers_win']}"
    )


def main():
    versions, meta, audit, sources = _load()
    rows = [_row(v) for v in versions.values()]
    rows.sort(key=_sort_key)
    best_single_wins = _pick(rows, "single")
    best_single_wr = _best_path_wr(rows, "single")
    best_single_trade = _best_trade_wr(rows, "single")
    best_ladder_wins = _pick(rows, "ladder")
    best_ladder_wr = _best_path_wr(rows, "ladder")
    best_ladder_trade = _best_trade_wr(rows, "ladder")
    current = next((r for r in rows if r["style"] == "current"), None)
    all_positive = [r for r in rows if r["all_tiers_win"]]
    # A candidate must beat current on tier-1 path WR and trade WR without
    # losing wins/tier coverage; report it separately, never auto-deploy.
    cur_wr = (current or {}).get("t1_path_wr") or 0.0
    cur_tw = (current or {}).get("t1_trade_wr") or 0.0
    better_than_current = [
        r for r in rows if r["style"] != "current"
        and (r["t1_path_wr"] or 0) > cur_wr
        and (r["t1_trade_wr"] or 0) > cur_tw
        and r["all_tiers_win"]
    ]
    better_than_current.sort(key=_sort_key)
    warnings = []
    if len(versions) != 149:
        warnings.append(f"expected 149 versions, found {len(versions)}")
    report = {
        "sources": sources,
        "version_count": len(versions),
        "warnings": warnings,
        "meta": meta,
        "current": current,
        "best_single_by_wins": best_single_wins,
        "best_single_by_path_wr": best_single_wr,
        "best_single_by_trade_wr": best_single_trade,
        "best_ladder_by_wins": best_ladder_wins,
        "best_ladder_by_path_wr": best_ladder_wr,
        "best_ladder_by_trade_wr": best_ladder_trade,
        "better_than_current_on_t1_wr_and_trade_wr": better_than_current[:10],
        "all_tiers_win_count": len(all_positive),
        "top20_by_tier1_wins": rows[:20],
        "part_sell_at_100": audit,
        "rows": rows,
    }
    (ROOT / "exit_sweep_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")

    lines = []
    lines.append("# Exit sweep report")
    lines.append("")
    lines.append(f"Versions scored: {len(versions)} from {len(sources)} shard files.")
    if warnings:
        lines.append("WARNINGS: " + "; ".join(warnings))
    lines.append("")
    lines.append("Rule: +12% on $1,000 before balance touches -3% ($970), "
                 "strict unseen back tape (224 start days), all four tiers apart. "
                 "Entry fixed: thrust, all coins, +2.50% over 24 min, gate btc_trend.")
    lines.append("")
    lines.append("## Current exit")
    lines.append(_line(current))
    lines.append("")
    lines.append("## Best single sell (by tier-1 wins)")
    lines.append(_line(best_single_wins))
    lines.append("")
    lines.append("## Best single sell (by tier-1 path win rate)")
    lines.append(_line(best_single_wr))
    lines.append("")
    lines.append("## Best ladder (by tier-1 wins)")
    lines.append(_line(best_ladder_wins))
    lines.append("")
    lines.append("## Best single sell (by tier-1 trade win rate)")
    lines.append(_line(best_single_trade))
    lines.append("")
    lines.append("## Best ladder (by tier-1 path win rate)")
    lines.append(_line(best_ladder_wr))
    lines.append("")
    lines.append("## Best ladder (by tier-1 trade win rate)")
    lines.append(_line(best_ladder_trade))
    lines.append("")
    lines.append(f"Versions with wins in all four tiers: {len(all_positive)} / {len(rows)}")
    lines.append("")
    lines.append("Candidates beating current on BOTH tier-1 path WR and trade WR, "
                 "with wins in all four tiers:")
    if better_than_current:
        for r in better_than_current[:10]:
            lines.append(_line(r))
    else:
        lines.append("  NONE")
    lines.append("")
    lines.append("## Top 20 versions by tier-1 wins")
    for r in rows[:20]:
        lines.append(_line(r))
    lines.append("")
    lines.append("## Part-sell feasibility at $100")
    if audit:
        lines.append(f"- min ticket: ${audit.get('min_ticket_usd')} (trade pct {audit.get('trade_pct')}%), "
                     f"price source: {audit.get('price_source')}")
        lines.append(f"- all 25% parts possible: {audit.get('all_25pct_possible')}; "
                     f"all 40%: {audit.get('all_40pct_possible')}; "
                     f"all 50%: {audit.get('all_50pct_possible')}")
        for c in audit.get("coins") or []:
            lines.append(
                f"  - {c['coin']}: min order {c['min_order_volume']} @ ${c['price_at_unseen_end']} "
                f"= ${c['min_order_notional_usd']} ({c['min_part_fraction_possible']*100:.2f}% "
                f"of ${c['ticket_usd']} ticket) -> 25% part: {c['part_25pct_possible']}")
    else:
        lines.append("  audit not found in shard output")
    lines.append("")
    md = "\n".join(lines) + "\n"
    (ROOT / "exit_sweep_report.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
