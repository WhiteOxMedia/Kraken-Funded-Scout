"""Combine the accepted floor fixes and re-tune the hold (day count)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from race_floor_fix import load_setting, coin_rank, run_variant


def main():
    setting = load_setting()
    ranked = coin_rank(setting)
    leader = ranked[0]
    second = ranked[1] if len(ranked) > 1 else None
    combos = []

    def add(name, **kw):
        u, l = run_variant(setting, **kw)
        combos.append({"name": name, "args": kw, "unseen": u, "learned": l})

    add("stop1.25_hold120", stop_scale=1.25, hold=120)
    add("stop1.25_hold120_switch3", stop_scale=1.25, hold=120,
        switch_after_losses=3, switch_coins=[leader, second])
    add("stop1.25_hold120_block3", stop_scale=1.25, hold=120,
        block_hours=[12, 17, 22])
    add("stop1.25_hold120_block2", stop_scale=1.25, hold=120,
        block_hours=[12, 17])
    add("stop1.25_hold120_switch3_block3", stop_scale=1.25, hold=120,
        switch_after_losses=3, switch_coins=[leader, second],
        block_hours=[12, 17, 22])
    add("hold120_switch3", hold=120, switch_after_losses=3,
        switch_coins=[leader, second])
    add("stop1.25_switch3", stop_scale=1.25, switch_after_losses=3,
        switch_coins=[leader, second])
    add("stop1.25_hold120_size0.25", stop_scale=1.25, hold=120,
        size_after_loss=0.25)

    # Re-tune the hold on the best simple pair.
    holds = []
    for h in (60, 90, 120, 150, 180, 240, 360, 480):
        u, l = run_variant(setting, stop_scale=1.25, hold=h)
        holds.append({"hold": h, "unseen": u, "learned": l})

    def ok(x):
        u, l = x["unseen"], x["learned"]
        return (u["path_win_rate"] > 0.50 and u["trade_win_rate"] > 0.75
                and u["wins"] > 0 and l["wins"] > 0)

    for c in combos:
        c["accepted"] = bool(ok(c))
    accepted = [c for c in combos if c["accepted"]]
    accepted.sort(key=lambda c: (c["unseen"]["days_per_win_mean"] or 1e9,
                                 -c["unseen"]["path_win_rate"]))
    hold_ok = [h for h in holds if ok(h)]
    hold_ok.sort(key=lambda h: (h["unseen"]["days_per_win_mean"] or 1e9,
                                -h["unseen"]["path_win_rate"]))
    out = {
        "setting": setting,
        "leader": leader,
        "second": second,
        "combos": combos,
        "accepted": [c["name"] for c in accepted],
        "best_combo": accepted[0] if accepted else None,
        "hold_tune": holds,
        "best_hold": hold_ok[0] if hold_ok else None,
        "rule": "unseen path win rate > 0.50, unseen trade win rate > 0.75, learned half wins",
    }
    (ROOT / "floor_combo_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    lines = []
    lines.append(f"leader {leader}  second {second}")
    lines.append(f"{'combo':<32} {'U paths':>7} {'U wins':>6} {'U floor':>7} {'U trade':>8} {'U path':>7} {'U days':>7} {'L wins':>6} {'L trade':>8} {'ok':>3}")
    for c in combos:
        u, l = c["unseen"], c["learned"]
        lines.append(f"{c['name']:<32} {u['paths']:>7} {u['wins']:>6} {u['floor_hits']:>7} "
                     f"{u['trade_win_rate']:>8.4f} {u['path_win_rate']:>7.4f} "
                     f"{str(u['days_per_win_mean']):>7} {l['wins']:>6} {l['trade_win_rate']:>8.4f} "
                     f"{'YES' if c['accepted'] else 'no':>3}")
    lines.append("")
    lines.append(f"{'hold':>5} {'U paths':>7} {'U wins':>6} {'U floor':>7} {'U trade':>8} {'U path':>7} {'U days':>7} {'L wins':>6} {'L trade':>8} {'ok':>3}")
    for h in holds:
        u, l = h["unseen"], h["learned"]
        lines.append(f"{h['hold']:>5} {u['paths']:>7} {u['wins']:>6} {u['floor_hits']:>7} "
                     f"{u['trade_win_rate']:>8.4f} {u['path_win_rate']:>7.4f} "
                     f"{str(u['days_per_win_mean']):>7} {l['wins']:>6} {l['trade_win_rate']:>8.4f} "
                     f"{'YES' if ok(h) else 'no':>3}")
    lines.append("")
    lines.append("best combo: " + (accepted[0]["name"] if accepted else "none"))
    lines.append("best hold: " + (str(hold_ok[0]["hold"]) if hold_ok else "none"))
    txt = "\n".join(lines) + "\n"
    (ROOT / "floor_combo_results.txt").write_text(txt, encoding="utf-8")
    print(txt)
    print("wrote floor_combo_results.json / floor_combo_results.txt")


if __name__ == "__main__":
    main()
