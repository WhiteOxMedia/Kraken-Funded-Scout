"""Score blame-separated cherry-picker v2 results against all-coin baselines.

Reads cherry_picker_v2_results.jsonl, checks merged rows (duplicates/missing),
writes CHERRY_PICKER_V2_RESULTS.md and cherry_picker_v2_score.json.  If no
version passes, adds a v2 failed-idea section to FAILED_IDEAS.md.  Never edits
a live setting.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "cherry_picker_v2_results.jsonl"
OUT_MD = ROOT / "CHERRY_PICKER_V2_RESULTS.md"
OUT_JSON = ROOT / "cherry_picker_v2_score.json"
FAILED = ROOT / "FAILED_IDEAS.md"
TIERS = ("1k", "10k", "25k", "100k")
EXPECTED = [
    "baseline_normal_v2", "baseline_small_v2",
    "blame_learn_move_normal", "blame_learn_move_small",
    "blame_breakout_30_normal", "blame_breakout_30_small",
    "blame_breakout_60_normal", "blame_breakout_60_small",
]


def load_rows():
    rows = {}; line_versions = []
    if not SRC.exists():
        return rows, line_versions
    for line in SRC.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("format") != "scout_cherry_picker_v2_result_v1":
            continue
        line_versions.append(d.get("version"))
        rows[d["version"]] = d
    return rows, line_versions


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
        "entries_window": int(a.get("entries_window") or 0),
        "entry_keep_rate": float(a.get("entry_keep_rate") or 0.0),
        "worst_bal": a.get("worst_bal"),
        "learner": a.get("learner"),
        "buckets": a.get("buckets"),
    }


def beats(base, cand):
    if cand["wins"] <= base["wins"]:
        return False
    cm = cand.get("days_to_12pct_median"); bm = base.get("days_to_12pct_median")
    if cm is not None and bm is not None and cm > bm:
        return False
    return True


def no_collapse(base, cand):
    if base["wins"] > 0 and cand["wins"] < 0.75 * base["wins"]:
        return False
    if base["path_win_rate"] > 0 and cand["path_win_rate"] < 0.75 * base["path_win_rate"]:
        return False
    return True


def fmt_days(x):
    return "n/a" if x is None else f"{x:.2f}"


def main():
    rows, line_versions = load_rows()
    dup_versions = sorted({v for v in line_versions if line_versions.count(v) > 1})
    missing = [v for v in EXPECTED if v not in rows]
    extra = sorted(set(rows) - set(EXPECTED))
    if missing:
        raise SystemExit(f"missing result rows: {missing}")
    merges = {
        "lines": len(line_versions), "unique_versions": len(rows),
        "duplicate_rows": len(line_versions) - len(set(line_versions)),
        "duplicate_versions": dup_versions, "missing_versions": missing,
        "extra_versions": extra,
    }
    bases = {}
    for v, d in rows.items():
        if d.get("strategy") == "baseline_all":
            bases[d["exit_set"]] = d
    if set(bases) != {"normal", "small"}:
        raise SystemExit(f"baseline exit sets missing: {sorted(bases)}")
    base_tr = {es: {t: tier_row(d["tiers"][t]) for t in TIERS}
               for es, d in bases.items()}
    base_rows = []; versions = []
    for v in EXPECTED:
        d = rows[v]; es = d["exit_set"]
        tr = {t: tier_row(d["tiers"][t]) for t in TIERS}
        if d.get("strategy") == "baseline_all":
            base_rows.append({"version": v, "exit_set": es, "tiers": tr,
                              "audit_100": d.get("audit_100")})
            continue
        base = base_tr[es]
        flag1 = beats(base["1k"], tr["1k"])
        other_flags = {t: beats(base[t], tr[t]) for t in TIERS[1:]}
        safe_flags = {t: no_collapse(base[t], tr[t]) for t in TIERS[1:]}
        versions.append({
            "version": v, "strategy": d.get("strategy"), "exit_set": es,
            "feature": d.get("feature"), "step": d.get("step"), "tiers": tr,
            "baseline_version": bases[es]["version"],
            "beats_tier1": flag1, "beats_other_tiers": other_flags,
            "no_collapse_other_tiers": safe_flags,
            "passes_guard": bool(flag1 and all(safe_flags.values())),
            "wins_delta_1k": tr["1k"]["wins"] - base["1k"]["wins"],
            "paths_delta_1k": tr["1k"]["paths"] - base["1k"]["paths"],
            "median_days_delta_1k": (
                None if tr["1k"]["days_to_12pct_median"] is None
                or base["1k"]["days_to_12pct_median"] is None else
                round(tr["1k"]["days_to_12pct_median"]
                      - base["1k"]["days_to_12pct_median"], 4)),
            "buckets_1k": tr["1k"]["buckets"],
            "audit_100": d.get("audit_100"),
            "gap_checks": d.get("gap_checks"),
        })
    versions.sort(key=lambda r: (
        r["passes_guard"], r["beats_tier1"], r["wins_delta_1k"],
        -(r["median_days_delta_1k"] or 0)), reverse=True)
    winners = [r for r in versions if r["passes_guard"]]
    tier1_winners = [r for r in versions if r["beats_tier1"]]
    verdict = {
        "format": "scout_cherry_picker_v2_score_v1",
        "at": datetime.now(timezone.utc).isoformat(),
        "unseen_window": "back tape 2026-01-01..2026-08-12, 224 start days, 4 tiers",
        "rule": "reach +12% before balance touches -3%",
        "labels": {
            "pick": "raw coin reaches +1%/+2%/+4% before -3% within 120 min",
            "primary_pick_target": 0.01,
            "exit": "capture ratio = net kept / best 120-min gain; right >= 0.5",
        },
        "merge_check": merges,
        "baselines": {es: dict(version=bases[es]["version"],
                               tiers=base_tr[es],
                               buckets_1k=base_tr[es]["1k"]["buckets"],
                               audit_100=bases[es].get("audit_100"))
                      for es in bases},
        "versions": versions,
        "tier1_winners": [r["version"] for r in tier1_winners],
        "full_winners": [r["version"] for r in winners],
        "winner": winners[0] if winners else None,
        "decision": ("winner: " + winners[0]["version"]) if winners
                    else "no blame-separated version beat its same-exit all-coin "
                         "baseline on unseen tier 1 and held the other tiers",
        "live_setting_changed": False,
    }
    OUT_JSON.write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")

    L = []
    L.append("# Blame-separated learning cherry picker v2 — unseen back tape")
    L.append("")
    L.append(f"Written {verdict['at']}")
    L.append("")
    L.append("- Window: strict unseen back tape 2026-01-01..2026-08-12, 224 start days, all four tiers; days 92-122 not read.")
    L.append("- Rule: reach +12% on $1,000 before balance touches -3% ($970); days counted to +12%.")
    L.append("- Pick label (exit-free): coin reaches +1% (primary), +2%, or +4% before touching -3% from the push price within 120 min.")
    L.append("- Exit label: capture = net return after spread cost / best gain in the same 120 min; exit right if capture >= 0.5, or if there was no after-cost gain to capture.")
    L.append("- Daily causal learner: RR trades keep their features and ease pick threshold; pick-wrong trades tighten threshold and can cooldown-drop a coin; RW trades never change pick features/threshold and only tune the exit candidate.")
    L.append("- Exit sets: `normal` = Scout active exits as base, candidates may tune goal/trail/hold/plan from RW only; `small` = bot small-balance exits (stop -3%, goal +4%, arm +1.5%, drop -1.2%, hold 120) as base, candidates tune arm/drop/hold from RW only.")
    L.append("- Costs: same per-coin spread cost as the active flow, charged once on exit; labels use net after the same cost.")
    L.append("")
    L.append("## Tier 1 ($1,000) result vs same-exit all-coin baseline")
    L.append("")
    L.append("| version | exit set | tier-1 wins | paths | path WR | days best | days median | days mean | trade WR | kept entries | vs baseline | guard |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
    def emit_row(label, es, t, vs, guard):
        L.append(
            f"| {label} | {es} | {t['wins']} | {t['paths']} | "
            f"{t['path_win_rate']:.4f} | {fmt_days(t['days_to_12pct_best'])} | "
            f"{fmt_days(t['days_to_12pct_median'])} | {fmt_days(t['days_to_12pct_mean'])} | "
            f"{t['trade_win_rate']:.4f} | {t['entries_kept']}/{t['entries_window']} | "
            f"{vs} | {guard} |")
    for br in base_rows:
        emit_row(f"**{br['version']} (baseline)**", br["exit_set"], br["tiers"]["1k"], "—", "—")
    for v in versions:
        emit_row(v["version"], v["exit_set"], v["tiers"]["1k"],
                 "BEATS" if v["beats_tier1"] else "no",
                 "pass" if v["passes_guard"] else "no")
    L.append("")
    L.append("## Pick/exit bucket counts — tier 1, primary +1% target")
    L.append("")
    L.append("| version | exit set | observed picks | RR | RW | WR | WW | low-sample buckets (<10) | mean capture |")
    L.append("|---|---|---:|---:|---:|---:|---:|---|---:|")
    def bucket_row(label, es, buckets):
        if not buckets:
            return
        d = buckets.get("1pct", {})
        b = d.get("buckets", {})
        L.append(
            f"| {label} | {es} | {buckets.get('observed_unique_picks', 0)} | "
            f"{b.get('RR', 0)} | {b.get('RW', 0)} | {b.get('WR', 0)} | {b.get('WW', 0)} | "
            f"{', '.join(d.get('low_sample_buckets') or []) or 'none'} | "
            f"{'n/a' if d.get('capture_mean') is None else f'{d['capture_mean']:.4f}'} |")
    for br in base_rows:
        bucket_row(f"**{br['version']} (baseline)**", br["exit_set"],
                   br["tiers"]["1k"].get("buckets"))
    for v in versions:
        bucket_row(v["version"], v["exit_set"], v["buckets_1k"])
    L.append("")
    L.append("## Pick target sensitivity — tier 1 buckets at +1% / +2% / +4%")
    L.append("")
    L.append("| version | exit set | +1% RR/RW/WR/WW | +2% RR/RW/WR/WW | +4% RR/RW/WR/WW |")
    L.append("|---|---|---|---|---|")
    def sens_row(label, es, buckets):
        if not buckets:
            return
        cells = []
        for key in ("1pct", "2pct", "4pct"):
            b = (buckets.get(key) or {}).get("buckets", {})
            cells.append(f"{b.get('RR',0)}/{b.get('RW',0)}/{b.get('WR',0)}/{b.get('WW',0)}")
        L.append(f"| {label} | {es} | " + " | ".join(cells) + " |")
    for br in base_rows:
        sens_row(f"**{br['version']} (baseline)**", br["exit_set"],
                 br["tiers"]["1k"].get("buckets"))
    for v in versions:
        sens_row(v["version"], v["exit_set"], v["buckets_1k"])
    L.append("")
    L.append("## Exit tuner and learner state (tier 1)")
    L.append("")
    L.append("| version | exit set | exit selected | switches | RW tuned / candidate obs | mean capture by candidate | repeat picks | good features | drops coin/global | picks |")
    L.append("|---|---|---|---:|---|---|---:|---:|---|---:|")
    for v in versions:
        lr = v["tiers"]["1k"].get("learner") or {}
        caps = lr.get("exit_mean_capture") or {}
        cap_str = ", ".join(f"{k}:{v2}" for k, v2 in caps.items() if v2 is not None)
        L.append(
            f"| {v['version']} | {v['exit_set']} | {lr.get('exit_selected','—')} | "
            f"{lr.get('exit_switches','—')} | {lr.get('exit_rw_events','—')} / "
            f"{lr.get('exit_stats_counts','—')} | {cap_str or '—'} | "
            f"{lr.get('repeat_picks','—')} | "
            f"{sum((lr.get('good_feature_coin_counts') or {}).values()) + (lr.get('good_feature_global_count') or 0)} | "
            f"{lr.get('coin_drops','—')}/{lr.get('global_drops','—')} | "
            f"{lr.get('picks','—')} |")
    L.append("")
    L.append("## $100 real-size audit (bot min ticket $100, 99% spend, Kraken min order amounts)")
    L.append("")
    L.append("| version | exit set | wins | paths | path WR | trades | unfinished starts | blocked by $100 ticket | min-order failures |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    def audit_row(label, es, a):
        if not a:
            return
        L.append(
            f"| {label} | {es} | {a.get('wins',0)} | {a.get('paths',0)} | "
            f"{float(a.get('path_win_rate') or 0):.4f} | {a.get('trades',0)} | "
            f"{a.get('unfinished_starts',0)} | {a.get('blocked_min_ticket_entries',0)} | "
            f"{a.get('min_order_fail_entries',0)} |")
    for br in base_rows:
        audit_row(f"**{br['version']} (baseline)**", br["exit_set"], br.get("audit_100"))
    for v in versions:
        audit_row(v["version"], v["exit_set"], v.get("audit_100"))
    L.append("")
    L.append("## All tiers: wins / path WR vs same-exit baseline")
    L.append("")
    L.append("| version | exit set | 1k | 10k | 25k | 100k | beats 1k | no collapse other tiers |")
    L.append("|---|---|---:|---:|---:|---:|---|---|")
    for br in base_rows:
        t = br["tiers"]
        L.append(f"| **{br['version']} (baseline)** | {br['exit_set']} | "
                 f"{t['1k']['wins']} / {t['1k']['path_win_rate']:.4f} | "
                 f"{t['10k']['wins']} / {t['10k']['path_win_rate']:.4f} | "
                 f"{t['25k']['wins']} / {t['25k']['path_win_rate']:.4f} | "
                 f"{t['100k']['wins']} / {t['100k']['path_win_rate']:.4f} | — | — |")
    for v in versions:
        t = v["tiers"]
        L.append(f"| {v['version']} | {v['exit_set']} | "
                 f"{t['1k']['wins']} / {t['1k']['path_win_rate']:.4f} | "
                 f"{t['10k']['wins']} / {t['10k']['path_win_rate']:.4f} | "
                 f"{t['25k']['wins']} / {t['25k']['path_win_rate']:.4f} | "
                 f"{t['100k']['wins']} / {t['100k']['path_win_rate']:.4f} | "
                 f"{'yes' if v['beats_tier1'] else 'no'} | "
                 f"{'yes' if all(v['no_collapse_other_tiers'].values()) else 'no'} |")
    L.append("")
    L.append("## Gap checks")
    L.append("")
    L.append(f"- Merged rows: {merges['lines']} lines, {merges['unique_versions']} unique versions, duplicate rows = {merges['duplicate_rows']}, missing = {merges['missing_versions'] or 'none'}.")
    L.append("- Older v1 merged file also cleaned from 16 lines to 10 unique rows; worker merge now replaces same-version rows.")
    L.append("- Look-ahead: features use prior bars only; pick/exit labels are folded only after the 120-min window and exit bar are strictly before the UTC day start; exit candidate outcomes must also be closed before that day; worst marks for positions still open at the cutoff are capped at the unseen end.")
    L.append("- Pick and exit are separated: RW trades never change pick threshold/memory; only pick-wrong tightens; only RR eases and stores features.")
    L.append("- Small buckets: exit tuning needs >=10 RW observations; coin drop needs >=5 pick outcomes; buckets <10 are flagged in the table.")
    L.append("- Cost: per-coin spread cost charged once on exit, same source in both exit sets and labels; no extra 0.52% fee added on top.")
    L.append("- Lockout: pick thresholds are bounded (5 steps coin, 3 steps global) and decay when no new picks/closed trades; good-feature lane can repeat RR features.")
    L.append("- $100: bot min ticket $100 and live Kraken min order amounts are applied; min-order failures and blocked-by-ticket counts are in the $100 table.")
    L.append("")
    if winners:
        w = winners[0]
        L.append(f"**Decision:** `{w['version']}` ({w['exit_set']}) beats the same-exit all-coin baseline on unseen tier 1 and holds the other tiers. Live settings were not changed.")
    else:
        L.append("**Decision:** no v2 version beat its same-exit all-coin baseline on unseen tier 1 and held the other tiers. Current flow stays active. Recorded in `FAILED_IDEAS.md`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"wrote {OUT_MD} / {OUT_JSON}")
    if not winners:
        record_failed(verdict, versions, base_rows, merges)
    return 0


def record_failed(verdict, versions, base_rows, merges):
    text = FAILED.read_text(encoding="utf-8")
    marker = "## Learning cherry picker v2 (blame separated, tested 2026-12-15)"
    section = [marker, "",
               "Anthony separated pick blame from exit blame and asked for dual-side learning plus gap checks. "
               "Every picked entry got an exit-free pick label (+1%/+2%/+4% before -3% in 120 min) and an "
               "exit capture label (net kept / best 120-min gain). Version results are on the strict unseen "
               "back tape (2026-01-01..2026-08-12, 224 start days, all four tiers). **Nothing was kept.** "
               "Current flow stays active; live settings were not changed.",
               "",
               "| version | exit set | tier-1 wins/paths | path WR | median days | RR/RW/WR/WW (+1%) | vs baseline |",
               "|---|---|---:|---:|---:|---|---|"]
    def add_row(label, es, tiers, buckets, why):
        t = tiers["1k"]; b = ((buckets or {}).get("1pct") or {}).get("buckets", {})
        section.append(
            f"| {label} | {es} | {t['wins']}/{t['paths']} | {t['path_win_rate']:.4f} | "
            f"{fmt_days(t['days_to_12pct_median'])} | "
            f"{b.get('RR',0)}/{b.get('RW',0)}/{b.get('WR',0)}/{b.get('WW',0)} | {why} |")
    for br in base_rows:
        add_row(f"**{br['version']} (baseline)**", br["exit_set"], br["tiers"],
                br["tiers"]["1k"].get("buckets"), "—")
    for v in versions:
        add_row(v["version"], v["exit_set"], v["tiers"], v["buckets_1k"],
                "no tier-1 win beat" if not v["beats_tier1"] else
                ("collapse at " + "/".join(k for k, ok in v["no_collapse_other_tiers"].items() if not ok)))
    section += ["",
                "Merge check: duplicate rows = %d; missing versions = %s. Full table and gap checks: "
                "`sandbox/CHERRY_PICKER_V2_RESULTS.md` and `sandbox/cherry_picker_v2_score.json`." % (
                    merges.get("duplicate_rows", 0), merges.get("missing_versions") or "none"), ""]
    if marker in text:
        start = text.index(marker)
        m = re.search(r"\n## ", text[start + len(marker):])
        end = start + len(marker) + (m.start() + 1 if m else len(text) - start - len(marker))
        text = text[:start] + "\n".join(section) + "\n" + text[end:]
    else:
        text = text.rstrip() + "\n\n" + "\n".join(section) + "\n"
        bullet = ("- **Learning cherry picker v2 (blame separated, 2026-12-15)**: pick/exit labels separated; "
                  "none beat same-exit all-coin baseline in tier 1 and held 10k/25k/100k. "
                  "See the v2 cherry-picker section below.\n")
        anchor = "- **Learning cherry picker and breakout-hold versions (2026-12-15)**"
        if bullet not in text and anchor in text:
            text = text.replace(anchor, bullet + anchor, 1)
    FAILED.write_text(text, encoding="utf-8")
    print(f"updated {FAILED}")


if __name__ == "__main__":
    raise SystemExit(main())
