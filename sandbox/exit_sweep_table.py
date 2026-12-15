"""Print the short exit-sweep comparison table from exit_sweep_report.json."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
r = json.loads((ROOT / "exit_sweep_report.json").read_text(encoding="utf-8"))
rows = r["rows"]
cur = r["current"]


def desc(x):
    return (f"{x['version']} [{x['style']}] g={x['goal_pct']}% "
            f"s={x['stop_pct']}% h={x['hold_min']} trail={x['trail_pct']} "
            f"parts={x['parts']} steps={x['steps_mult']}")


def line(x):
    t = x["tiers"]
    return (
        f"{x['version']} | style={x['style']} | goal={x['goal_pct']}% "
        f"stop={x['stop_pct']}% trail={x['trail_pct']} hold={x['hold_min']} | "
        f"T1 wins={x['t1_wins']}/{x['t1_paths']} pathWR={x['t1_path_wr']} "
        f"tradeWR={x['t1_trade_wr']} aboveCost={x['t1_above_cost']} "
        f"days={x['t1_days_med']} | all4={(x['all_tiers_win'])} | "
        f"tiers=" + ", ".join(
            f"{k}:{t[k]['wins']}/{t[k]['paths']}({(t[k]['path_wr'] or 0)*100:.1f}%,wr{(t[k]['trade_wr'] or 0)*100:.1f}%)"
            for k in ("1k", "10k", "25k", "100k"))
    )


print("versions", r["version_count"], "warnings", r["warnings"])
print("CURRENT:", line(cur))
for style in ("single", "ladder"):
    rs = [x for x in rows if x["style"] == style]
    print(f"\n=== {style} count={len(rs)} all4win={sum(1 for x in rs if x['all_tiers_win'])} ===")
    for label, key in [
        ("wins", lambda x: (x["t1_wins"] or 0)),
        ("pathWR", lambda x: (x["t1_path_wr"] or 0)),
        ("tradeWR", lambda x: (x["t1_trade_wr"] or 0)),
        ("aboveCost", lambda x: (x["t1_above_cost"] or 0)),
    ]:
        print(f"-- top 5 {style} by {label} --")
        for x in sorted(rs, key=key, reverse=True)[:5]:
            print(line(x))

cur_wins = cur["t1_wins"]
cur_path = cur["t1_path_wr"]
cur_trade = cur["t1_trade_wr"]
print("\n=== candidates vs current ===")
for label, pred in [
    ("wins>=cur AND pathWR>=cur AND all4win",
     lambda x: (x["t1_wins"] or 0) >= cur_wins and (x["t1_path_wr"] or 0) >= cur_path and x["all_tiers_win"]),
    ("wins>=cur AND tradeWR>=cur AND all4win",
     lambda x: (x["t1_wins"] or 0) >= cur_wins and (x["t1_trade_wr"] or 0) >= cur_trade and x["all_tiers_win"]),
    ("wins>=cur AND pathWR>=cur AND tradeWR>=cur",
     lambda x: (x["t1_wins"] or 0) >= cur_wins and (x["t1_path_wr"] or 0) >= cur_path and (x["t1_trade_wr"] or 0) >= cur_trade),
    ("tradeWR>=cur AND aboveCost>=cur AND wins>0",
     lambda x: (x["t1_trade_wr"] or 0) >= cur_trade and (x["t1_above_cost"] or 0) >= (cur["t1_above_cost"] or 0) and (x["t1_wins"] or 0) > 0),
    ("all4win AND wins>=500",
     lambda x: x["all_tiers_win"] and (x["t1_wins"] or 0) >= 500),
]:
    hits = sorted([x for x in rows if x["style"] != "current" and pred(x)],
                  key=lambda x: (-(x["t1_wins"] or 0), -(x["t1_trade_wr"] or 0)))
    print(f"\n-- {label}: {len(hits)} --")
    for x in hits[:12]:
        print(line(x))
