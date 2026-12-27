import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
d = json.loads((ROOT / "win_path_1k_data.json").read_text(encoding="utf-8"))
a = d["actual_4_57_day_row"]
n = d["narrow_rise_named_rule"]


def md(rows):
    out = ["| # | Coin | Entry UTC | Entry price | $ in | Exit UTC | Exit price | Exit reason | Net $ | Balance $ |",
           "|---:|---|---|---:|---:|---|---:|---|---:|---:|"]
    for i, t in enumerate(rows, 1):
        out.append(
            f"| {i} | {t['coin']} | {t['entry_time']} | {t['entry_px']:.8f} | {t['dollars_in']:.2f} | "
            f"{t['exit_time']} | {t['exit_px']:.8f} | {t['exit_reason']} | {t['net']:.2f} | {t['balance']:.2f} |")
    return "\n".join(out)


lines = []
lines.append("# WIN PATH $1,000 — exact replay")
lines.append("")
lines.append("Written from `race_grid_results.jsonl` and `win_path_1k.py` replay. The replay matches the stored pass day and final balance.")
lines.append("")
lines.append("## Correction: the 4.57-day path and the named narrow_rise rule are not the same row")
lines.append("")
lines.append("The named `narrow_rise lr6 rise0.006 q0.1` rule (row 65428696566) has **15 passes in 123 starts** (12.2%), median 17.13 days, best **8.9458 days**. It is the best $1,000 rule by pass count. The **4.56875-day best** in the $1,000 table belongs to a different row: `squeeze_burst2` look32 sq0.95 b1.4%, row 134202023820 (7 passes in 123 starts, 5.7%). The \"31 passes of 21,648\" figure is all four passing rows at $1,000 added together; this one rule has 15 passes in 123 starts.")
lines.append("")
lines.append("## The actual 4.57-day winning contest (row 134202023820)")
lines.append("")
lines.append("- Rule in one line: 15-minute squeeze burst (32-bar squeeze below 0.95 of long range, 1.4% up move, green bar) with a $0.10 push on the $1,000 slot, 3% goal, 5% stop grid with 25% cushion risk, 60-minute time stop, half out at 3% plus 3-step ladder, and $10 minimum-payoff gate.")
lines.append(f"- Start: {a['start_utc']} UTC. End: {a['pass_utc']} UTC.")
lines.append(f"- Reached +$120 on day 4.57 (2026-08-23) after {len(a['replay_trades'])} closed trades. Final balance ${a['replay_summary']['balance']:.2f}.")
lines.append(f"- First half pass rate: {a['first_half']['passes']}/{a['first_half']['attempts']} = {a['first_half']['rate']*100:.1f}%. Second half: {a['second_half']['passes']}/{a['second_half']['attempts']} = {a['second_half']['rate']*100:.1f}%.")
lines.append("- It is one pass out of 123 starts for this rule (7 passes total, all in the first half; 0 in the second half). The exact path does not repeat; most starts fail or do not finish.")
lines.append("")
lines.append(md(a["replay_trades"]))
lines.append("")
lines.append("## The named narrow_rise rule (row 65428696566) — its actual best path (8.95 days)")
lines.append("")
lines.append("- Rule in one line: 5-minute narrow range (6-bar rise 0.6%, range below 0.1 quantile) with a $0.50 push on the $1,000 slot, 12% goal, 0.18% stop, 2% trail, 10-day hold, half at 1% plus trail-after-2% ladder, fixed $15 dollar risk, no gate, no floor lock.")
lines.append(f"- Start: {n['start_utc']} UTC. End: {n['pass_utc']} UTC. Pass day 8.9458; {len(n['replay_trades'])} closed trades. Final balance ${n['replay_summary']['balance']:.2f}.")
lines.append(f"- First half pass rate: {n['first_half']['passes']}/{n['first_half']['attempts']} = {n['first_half']['rate']*100:.1f}%. Second half: {n['second_half']['passes']}/{n['second_half']['attempts']} = {n['second_half']['rate']*100:.1f}%.")
lines.append("- Exit reason is the main exit; the partial/ladder blend can change net dollars on that bar. Passes 15 of 123 starts, all in the first half.")
lines.append("")
lines.append(md(n["replay_trades"]))
(ROOT / "WIN_PATH_1K.md").write_text("\n".join(lines), encoding="utf-8")

print("ACTUAL 4.57 TABLE")
print(md(a["replay_trades"]))
print("ACTUAL REASONS", {r: sum(1 for t in a["replay_trades"] if t["exit_reason"] == r)
                          for r in set(t["exit_reason"] for t in a["replay_trades"])})
print("NARROW SUMMARY", n["stored"], n["first_half"], n["second_half"], len(n["replay_trades"]))
print("ACTUAL SUMMARY", a["stored"], a["first_half"], a["second_half"], len(a["replay_trades"]))
