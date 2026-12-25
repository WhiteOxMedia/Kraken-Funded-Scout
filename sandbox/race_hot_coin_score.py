"""Score the hot-coin filter results against the all-coin baseline.

Reads hot_coin_results.jsonl, writes HOT_COIN_RESULTS.md and hot_coin_score.json.
Does not edit any live setting.  A version can only count if it beats the
baseline on the unseen days in tier 1 (1k) first, then it is checked on the
other tiers.
"""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "hot_coin_results.jsonl"
OUT_MD = ROOT / "HOT_COIN_RESULTS.md"
OUT_JSON = ROOT / "hot_coin_score.json"
TIERS = ("1k", "10k", "25k", "100k")


def load_rows():
    rows = {}
    for line in SRC.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("format") != "scout_hot_coin_result_v1":
            continue
        rows[d["version"]] = d
    return rows


def tier_row(a):
    return {
        "wins": int(a.get("wins") or 0),
        "losses": int(a.get("losses") or 0),
        "paths": int(a.get("paths") or 0),
        "path_win_rate": float(a.get("path_win_rate") or 0.0),
        "days_to_12pct_best": a.get("days_to_12pct_best"),
        "days_to_12pct_median": a.get("days_to_12pct_median"),
        "days_to_12pct_mean": a.get("days_to_12pct_mean"),
        "trade_win_rate": float(a.get("trade_win_rate") or 0.0),
        "trades": int(a.get("trades") or 0),
        "entries_kept": int(a.get("entries_kept") or 0),
        "entries_total": int(a.get("entries_total") or 0),
        "entry_keep_rate": float(a.get("entry_keep_rate") or 0.0),
        "worst_bal": a.get("worst_bal"),
        "active_coins": a.get("active_coins") or [],
    }


def beats(base, cand):
    """Strict contest comparison: more wins, and no slower days to +12%."""
    if cand["wins"] <= base["wins"]:
        return False
    cm = cand.get("days_to_12pct_median")
    bm = base.get("days_to_12pct_median")
    if cm is not None and bm is not None and cm > bm:
        return False
    return True


def main():
    rows = load_rows()
    if "baseline_all" not in rows:
        raise SystemExit("baseline_all row missing")
    base_doc = rows["baseline_all"]
    base = {t: tier_row(base_doc["tiers"][t]) for t in TIERS}
    versions = []
    for v, d in rows.items():
        if v == "baseline_all":
            continue
        tr = {t: tier_row(d["tiers"][t]) for t in TIERS}
        flags = {t: beats(base[t], tr[t]) for t in TIERS}
        versions.append({
            "version": v,
            "filter": d.get("filter"),
            "tiers": tr,
            "beats_baseline": flags,
            "beats_tier1": flags["1k"],
            "beats_all_other_tiers": all(flags[t] for t in TIERS[1:]),
            "wins_delta_1k": tr["1k"]["wins"] - base["1k"]["wins"],
            "paths_delta_1k": tr["1k"]["paths"] - base["1k"]["paths"],
            "median_days_delta_1k": (
                None if tr["1k"]["days_to_12pct_median"] is None
                or base["1k"]["days_to_12pct_median"] is None
                else round(tr["1k"]["days_to_12pct_median"]
                           - base["1k"]["days_to_12pct_median"], 4)),
        })
    versions.sort(key=lambda r: (r["beats_tier1"], r["beats_all_other_tiers"],
                                 r["wins_delta_1k"],
                                 -(r["median_days_delta_1k"] or 0)),
                  reverse=True)
    winners = [r for r in versions
               if r["beats_tier1"] and r["beats_all_other_tiers"]]
    any_tier1 = [r for r in versions if r["beats_tier1"]]
    verdict = {
        "format": "scout_hot_coin_score_v1",
        "at": datetime.now(timezone.utc).isoformat(),
        "unseen_window": "back tape 2026-01-01..2026-08-12, 224 start days, 4 tiers",
        "rule": "reach +12% before balance touches -3%",
        "baseline": base,
        "versions": versions,
        "tier1_winners": [r["version"] for r in any_tier1],
        "full_winners": [r["version"] for r in winners],
        "winner": winners[0] if winners else None,
        "decision": ("winner: " + winners[0]["version"]) if winners
                    else "no version beat the all-coin baseline on unseen days",
        "live_setting_changed": False,
        "failed_idea_recorded": not bool(winners),
    }
    OUT_JSON.write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")

    lines = []
    lines.append("# Hot-coin filter test — unseen back tape")
    lines.append("")
    lines.append(f"Written {verdict['at']}")
    lines.append("")
    lines.append("- Window: back tape 2026-01-01..2026-08-12, 224 start days, "
                 "days 92-122 not read.")
    lines.append("- Rule: same exits, stops, costs and tiers as the active "
                 "all-coin flow; only coin pushes filtered.")
    lines.append("- Hot coin uses data known at the push bar only: closes up to "
                 "bar t-1; win record uses trades closed at or before t-1.")
    lines.append("- Contest rule: reach +12% before the balance touches -3%; "
                 "days counted to +12%.")
    lines.append("")
    lines.append("## Tier 1 ($1,000) unseen result vs all-coin baseline")
    lines.append("")
    lines.append("| version | wins | paths | path WR | days best | days median | days mean | trade WR | kept entries | vs baseline |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    def fmt(x):
        return "n/a" if x is None else f"{x:.2f}"
    lines.append(
        f"| **baseline_all** | {base['1k']['wins']} | {base['1k']['paths']} | "
        f"{base['1k']['path_win_rate']:.4f} | {fmt(base['1k']['days_to_12pct_best'])} | "
        f"{fmt(base['1k']['days_to_12pct_median'])} | {fmt(base['1k']['days_to_12pct_mean'])} | "
        f"{base['1k']['trade_win_rate']:.4f} | {base['1k']['entries_kept']}/{base['1k']['entries_total']} | — |")
    for v in versions:
        t = v["tiers"]["1k"]
        tag = "BEATS" if v["beats_tier1"] else "no"
        lines.append(
            f"| {v['version']} | {t['wins']} | {t['paths']} | {t['path_win_rate']:.4f} | "
            f"{fmt(t['days_to_12pct_best'])} | {fmt(t['days_to_12pct_median'])} | "
            f"{fmt(t['days_to_12pct_mean'])} | {t['trade_win_rate']:.4f} | "
            f"{t['entries_kept']}/{t['entries_total']} | {tag} |")
    lines.append("")
    lines.append("## Other tiers vs baseline")
    lines.append("")
    lines.append("| version | 10k wins (base) | 25k wins (base) | 100k wins (base) | beats 1k | beats all 3 other tiers |")
    lines.append("|---|---:|---:|---:|---|---|")
    for v in versions:
        t = v["tiers"]
        lines.append(
            f"| {v['version']} | {t['10k']['wins']} ({base['10k']['wins']}) | "
            f"{t['25k']['wins']} ({base['25k']['wins']}) | "
            f"{t['100k']['wins']} ({base['100k']['wins']}) | "
            f"{'yes' if v['beats_tier1'] else 'no'} | "
            f"{'yes' if v['beats_all_other_tiers'] else 'no'} |")
    lines.append("")
    if winners:
        w = winners[0]
        lines.append(f"**Decision:** `{w['version']}` beats the all-coin baseline "
                     f"on tier 1 and all other tiers. Filter: `{json.dumps(w['filter'])}`. "
                     "Live settings were not changed; use these numbers to decide.")
    else:
        lines.append("**Decision:** no hot-coin version beat the all-coin baseline "
                     "on unseen days in tier 1 and the other tiers. The current flow "
                     "stays active. Recorded in `FAILED_IDEAS.md`.")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"wrote {OUT_MD} / {OUT_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
