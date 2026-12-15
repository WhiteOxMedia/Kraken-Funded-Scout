"""Score the learning cherry-picker results against all-coin baselines.

Reads cherry_picker_results.jsonl, writes CHERRY_PICKER_RESULTS.md and
cherry_picker_score.json.  Appends the cherry-picker record to FAILED_IDEAS.md
when no version passes.  Never edits a live setting.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "cherry_picker_results.jsonl"
OUT_MD = ROOT / "CHERRY_PICKER_RESULTS.md"
OUT_JSON = ROOT / "cherry_picker_score.json"
FAILED = ROOT / "FAILED_IDEAS.md"
TIERS = ("1k", "10k", "25k", "100k")


def load_rows():
    rows = {}
    if not SRC.exists():
        return rows
    for line in SRC.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("format") != "scout_cherry_picker_result_v1":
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
        "learner": a.get("learner"),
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


def no_collapse(base, cand):
    """Other tiers must keep at least 75% of baseline wins and path WR."""
    if base["wins"] > 0:
        if cand["wins"] < 0.75 * base["wins"]:
            return False
    if base["path_win_rate"] > 0:
        if cand["path_win_rate"] < 0.75 * base["path_win_rate"]:
            return False
    if base["wins"] == 0 and base["path_win_rate"] == 0:
        # zero baseline is already the bottom; do not treat 0 vs 0 as collapse
        return True
    return True


def fmt_days(x):
    return "n/a" if x is None else f"{x:.2f}"


def main():
    rows = load_rows()
    bases = {}
    for v, d in rows.items():
        if d.get("strategy") == "baseline_all":
            bases[d["exit_set"]] = d
    if not bases:
        raise SystemExit("no baseline rows found")
    base_tr = {es: {t: tier_row(d["tiers"][t]) for t in TIERS}
               for es, d in bases.items()}
    versions = []
    base_rows = []
    for v, d in sorted(rows.items()):
        es = d["exit_set"]
        tr = {t: tier_row(d["tiers"][t]) for t in TIERS}
        if d.get("strategy") == "baseline_all":
            base_rows.append({
                "version": v, "strategy": d["strategy"], "exit_set": es,
                "tiers": tr,
            })
            continue
        base = base_tr.get(es)
        if base is None:
            raise SystemExit(f"missing baseline for exit set {es}")
        flag1 = beats(base["1k"], tr["1k"])
        other_flags = {t: beats(base[t], tr[t]) for t in TIERS[1:]}
        safe_flags = {t: no_collapse(base[t], tr[t]) for t in TIERS[1:]}
        versions.append({
            "version": v,
            "strategy": d.get("strategy"),
            "exit_set": es,
            "feature": d.get("feature"),
            "step": d.get("step"),
            "tiers": tr,
            "baseline_version": bases[es]["version"],
            "beats_tier1": flag1,
            "beats_other_tiers": other_flags,
            "no_collapse_other_tiers": safe_flags,
            "passes_guard": bool(flag1 and all(safe_flags.values())),
            "wins_delta_1k": tr["1k"]["wins"] - base["1k"]["wins"],
            "paths_delta_1k": tr["1k"]["paths"] - base["1k"]["paths"],
            "median_days_delta_1k": (
                None if tr["1k"]["days_to_12pct_median"] is None
                or base["1k"]["days_to_12pct_median"] is None
                else round(tr["1k"]["days_to_12pct_median"]
                           - base["1k"]["days_to_12pct_median"], 4)),
        })
    versions.sort(key=lambda r: (
        r["passes_guard"], r["beats_tier1"], r["wins_delta_1k"],
        -(r["median_days_delta_1k"] or 0)), reverse=True)
    winners = [r for r in versions if r["passes_guard"]]
    tier1_winners = [r for r in versions if r["beats_tier1"]]
    verdict = {
        "format": "scout_cherry_picker_score_v1",
        "at": datetime.now(timezone.utc).isoformat(),
        "unseen_window": "back tape 2026-01-01..2026-08-12, 224 start days, 4 tiers",
        "rule": "reach +12% before balance touches -3%",
        "guard": "tier 1 wins > baseline and median days <= baseline; "
                 "10k/25k/100k wins >= 75% of baseline and path WR >= 75% of baseline",
        "baselines": {es: dict(version=bases[es]["version"], tiers=base_tr[es])
                      for es in bases},
        "versions": versions,
        "tier1_winners": [r["version"] for r in tier1_winners],
        "full_winners": [r["version"] for r in winners],
        "winner": winners[0] if winners else None,
        "decision": ("winner: " + winners[0]["version"]) if winners
                    else "no cherry-picker version beat the same-exit all-coin "
                         "baseline on unseen tier 1 and held the other tiers",
        "live_setting_changed": False,
        "failed_idea_recorded": not bool(winners),
    }
    OUT_JSON.write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")

    lines = []
    lines.append("# Learning cherry picker — unseen back tape")
    lines.append("")
    lines.append(f"Written {verdict['at']}")
    lines.append("")
    lines.append("- Window: strict unseen back tape 2026-01-01..2026-08-12, "
                 "224 start days, all four tiers; days 92-122 not read.")
    lines.append("- Rule: reach +12% on $1,000 before balance touches -3% "
                 "($970); days counted to +12%.")
    lines.append("- Picks use data known at the push bar only. The daily learner "
                 "updates at UTC day starts from its own picked trades whose "
                 "exit bar is strictly before the day start.")
    lines.append("- Exit sets: `normal` = active Scout contest exits; "
                 "`small` = bot small-balance exits (stop -3%, goal +4%, "
                 "trail arm +1.5%, trail drop -1.2%, time stop 120 min); "
                 "`higher_high_hold` = hold while each bar makes a higher high "
                 "(hard stop -3%, active hold 180 min).")
    lines.append("- Same costs, tiers, gates and push entries as the active flow; "
                 "each version is compared with the all-coin baseline for its "
                 "same exit set.")
    lines.append("")
    lines.append("## Tier 1 ($1,000) unseen result and baselines")
    lines.append("")
    lines.append("| version | exit set | tier-1 wins | paths | path WR | days best | days median | days mean | trade WR | kept entries | vs baseline | guard |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
    for br in base_rows:
        t = br["tiers"]["1k"]
        lines.append(
            f"| **{br['version']} (baseline)** | {br['exit_set']} | {t['wins']} | "
            f"{t['paths']} | {t['path_win_rate']:.4f} | "
            f"{fmt_days(t['days_to_12pct_best'])} | "
            f"{fmt_days(t['days_to_12pct_median'])} | "
            f"{fmt_days(t['days_to_12pct_mean'])} | {t['trade_win_rate']:.4f} | "
            f"{t['entries_kept']}/{t['entries_total']} | — | — |")
    for v in versions:
        t = v["tiers"]["1k"]
        lines.append(
            f"| {v['version']} | {v['exit_set']} | {t['wins']} | {t['paths']} | "
            f"{t['path_win_rate']:.4f} | {fmt_days(t['days_to_12pct_best'])} | "
            f"{fmt_days(t['days_to_12pct_median'])} | "
            f"{fmt_days(t['days_to_12pct_mean'])} | {t['trade_win_rate']:.4f} | "
            f"{t['entries_kept']}/{t['entries_total']} | "
            f"{'BEATS' if v['beats_tier1'] else 'no'} | "
            f"{'pass' if v['passes_guard'] else 'no'} |")
    lines.append("")
    lines.append("## All tiers: wins and path WR vs same-exit baseline")
    lines.append("")
    lines.append("| version | exit set | 1k wins / pwr | 10k wins / pwr | 25k wins / pwr | 100k wins / pwr | beats 1k | no collapse other tiers |")
    lines.append("|---|---|---:|---:|---:|---:|---|---|")
    for br in base_rows:
        t = br["tiers"]
        lines.append(
            f"| **{br['version']} (baseline)** | {br['exit_set']} | "
            f"{t['1k']['wins']} / {t['1k']['path_win_rate']:.4f} | "
            f"{t['10k']['wins']} / {t['10k']['path_win_rate']:.4f} | "
            f"{t['25k']['wins']} / {t['25k']['path_win_rate']:.4f} | "
            f"{t['100k']['wins']} / {t['100k']['path_win_rate']:.4f} | — | — |")
    for v in versions:
        t = v["tiers"]
        lines.append(
            f"| {v['version']} | {v['exit_set']} | "
            f"{t['1k']['wins']} / {t['1k']['path_win_rate']:.4f} | "
            f"{t['10k']['wins']} / {t['10k']['path_win_rate']:.4f} | "
            f"{t['25k']['wins']} / {t['25k']['path_win_rate']:.4f} | "
            f"{t['100k']['wins']} / {t['100k']['path_win_rate']:.4f} | "
            f"{'yes' if v['beats_tier1'] else 'no'} | "
            f"{'yes' if all(v['no_collapse_other_tiers'].values()) else 'no'} |")
    lines.append("")
    lines.append("## Other tier detail")
    lines.append("")
    lines.append("| version | exit set | 10k wins (paths) | 25k wins (paths) | 100k wins (paths) | 10k median days | 25k median days |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for br in base_rows:
        t = br["tiers"]
        lines.append(
            f"| **{br['version']} (baseline)** | {br['exit_set']} | "
            f"{t['10k']['wins']} ({t['10k']['paths']}) | "
            f"{t['25k']['wins']} ({t['25k']['paths']}) | "
            f"{t['100k']['wins']} ({t['100k']['paths']}) | "
            f"{fmt_days(t['10k']['days_to_12pct_median'])} | "
            f"{fmt_days(t['25k']['days_to_12pct_median'])} |")
    for v in versions:
        t = v["tiers"]
        lines.append(
            f"| {v['version']} | {v['exit_set']} | "
            f"{t['10k']['wins']} ({t['10k']['paths']}) | "
            f"{t['25k']['wins']} ({t['25k']['paths']}) | "
            f"{t['100k']['wins']} ({t['100k']['paths']}) | "
            f"{fmt_days(t['10k']['days_to_12pct_median'])} | "
            f"{fmt_days(t['25k']['days_to_12pct_median'])} |")
    lines.append("")
    lines.append("## Learner state (tier 1)")
    lines.append("")
    lines.append("| version | exit set | feature | step | picks kept | closed ledger trades | updates | coin drops | global drops | final global threshold |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for br in base_rows:
        t = br["tiers"]["1k"]
        lines.append(
            f"| **{br['version']}** | {br['exit_set']} | all | — | "
            f"{t['entries_kept']} | — | — | — | — | — |")
    for v in versions:
        t = v["tiers"]["1k"]
        lr = t.get("learner") or {}
        lines.append(
            f"| {v['version']} | {v['exit_set']} | {lr.get('feature', v.get('feature'))} | "
            f"{lr.get('step', v.get('step'))} | {t['entries_kept']} | "
            f"{lr.get('closed_trades', '—')} | {lr.get('updates', '—')} | "
            f"{lr.get('coin_drops', '—')} | {lr.get('global_drops', '—')} | "
            f"{lr.get('final_global_threshold', '—')} |")
    lines.append("")
    if winners:
        w = winners[0]
        lines.append(f"**Decision:** `{w['version']}` ({w['exit_set']} exits) "
                     f"beats the same-exit all-coin baseline on unseen tier 1 "
                     f"and does not collapse on 10k/25k/100k. Live settings "
                     "were not changed; use these numbers to decide.")
    else:
        lines.append("**Decision:** no cherry-picker version beat the same-exit "
                     "all-coin baseline on unseen tier 1 and held the other "
                     "tiers. The current all-coin flow stays active. Recorded "
                     "in `FAILED_IDEAS.md`.")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"wrote {OUT_MD} / {OUT_JSON}")
    if not winners:
        record_failed(verdict, versions, base_rows)
    return 0


def record_failed(verdict, versions, base_rows):
    """Add or replace the cherry-picker failed-idea record."""
    text = FAILED.read_text(encoding="utf-8")
    marker = "## Learning cherry picker (tested 2026-12-15)"
    section = [marker, "",
               "Anthony asked for a self-learning cherry picker that picks coins at "
               "the push bar, improves daily from its own closed trades only, aims "
               "at breakouts, and is tested under the Scout normal exits and the "
               "bot small-balance exits. Versions were scored by "
               "`sandbox/race_cherry_picker.py` on the strict unseen back tape "
               "(2026-01-01..2026-08-12, 224 start days, all four tiers; front "
               "days 92-122 not read). **Nothing was kept.** The current all-coin "
               "flow stays active and no live setting was changed.",
               "",
               "| version | exit set | tier-1 wins / paths | path WR | median days | 10k wins | 25k wins | 100k wins | vs same-exit baseline |",
               "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for br in base_rows:
        t = br["tiers"]["1k"]
        section.append(
            f"| **{br['version']} (baseline)** | {br['exit_set']} | "
            f"{t['wins']} / {t['paths']} | {t['path_win_rate']:.4f} | "
            f"{fmt_days(t['days_to_12pct_median'])} | "
            f"{br['tiers']['10k']['wins']} | {br['tiers']['25k']['wins']} | "
            f"{br['tiers']['100k']['wins']} | — |")
    for v in versions:
        t = v["tiers"]["1k"]
        reason = []
        if not v["beats_tier1"]:
            reason.append("no tier-1 win beat")
        bad = [k for k, ok in v["no_collapse_other_tiers"].items() if not ok]
        if bad:
            reason.append("collapse at " + "/".join(bad))
        why = "; ".join(reason) or "failed guard"
        section.append(
            f"| {v['version']} | {v['exit_set']} | {t['wins']} / {t['paths']} | "
            f"{t['path_win_rate']:.4f} | "
            f"{fmt_days(t['days_to_12pct_median'])} | "
            f"{v['tiers']['10k']['wins']} | {v['tiers']['25k']['wins']} | "
            f"{v['tiers']['100k']['wins']} | {why} |")
    section += ["",
                "The daily learner was causal: at each UTC day start it read only "
                "its own picked trades whose exit bar was strictly before that day "
                "start, raised per-coin and global feature thresholds on losing "
                "records, cooldown-dropped coins/rule, and eased thresholds on "
                "winning breakout picks. Full table: `sandbox/CHERRY_PICKER_RESULTS.md` "
                "and `sandbox/cherry_picker_score.json`.", ""]
    if marker in text:
        # replace old section through next heading
        start = text.index(marker)
        m = re.search(r"\n## ", text[start + len(marker):])
        end = start + len(marker) + (m.start() + 1 if m else len(text) - start - len(marker))
        text = text[:start] + "\n".join(section) + "\n" + text[end:]
    else:
        text = text.rstrip() + "\n\n" + "\n".join(section) + "\n"
        bullet = ("- **Learning cherry picker and breakout-hold versions (2026-12-15)**: "
                  "causal daily-learning picker and breakout entries tested under Scout "
                  "normal exits and bot small-balance exits on the 224 unseen back-tape "
                  "days. None beat the same-exit all-coin baseline in tier 1 and held "
                  "10k/25k/100k. See the cherry-picker section below.\n")
        anchor = "- **Hot-coin filter versions (2026-12-15)**"
        if bullet not in text and anchor in text:
            text = text.replace(anchor, bullet + anchor, 1)
    FAILED.write_text(text, encoding="utf-8")
    print(f"updated {FAILED}")


if __name__ == "__main__":
    raise SystemExit(main())
