"""Build champion mover variant 2 forward book config and drop note.

Keeps the full-window variant 1 XRP book, drops SUSD and AIXBT books, and
adds the three variant 2 full-window survivors: LDOUSD dip, TRUMPUSD up,
ETCUSD dip.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
CFG = HERE / "champion_mover_forward_books.json"
V2 = HERE / "champion_mover_variant2_2026_12_21.json"
OLD_BACKUP = HERE / "champion_mover_forward_books_variant1_2026_12_21.json"
PLAN_MD = HERE / "champion_mover_variant2_forward_books_plan_2026_12_21.md"
DROP_MD = HERE / "champion_mover_dropped_books_2026_12_21.md"

NOW = datetime.now(timezone.utc).isoformat(timespec="seconds")


def make_cfg(s):
    coin = s["coin"]
    pair = coin[:-3] + "/USD"
    entry = s["entry"].split("_")
    t6 = float(entry[2]) / 100.0
    t5 = float(entry[4]) / 100.0
    direction = entry[0]
    ex = s["exit"].replace("_half_trail", "")
    parts = ex.split("_")
    goal = float(parts[0][1:]) / 100.0
    stop = float(parts[1][1:]) / 100.0
    hold_min = int(parts[2][1:])
    cd = int(s["cooldown_min"])
    def pnum(x):
        return f"{x:g}".replace(".", "p")
    key = (f"champ_v2_{coin[:-3].lower()}_{direction}_{pnum(t6*100)}pct_"
           f"{pnum(t5*100)}pct_cd{cd}_g{pnum(goal*100)}_s{pnum(stop*100)}_h{hold_min}_half_trail")
    hold_hours = hold_min / 60.0
    hold_bars5 = int(round(hold_min / 5.0))
    backtest = {
        "tune_net": float(s["tune"]["net"]),
        "tune_n": int(s["tune"]["n"]),
        "test_net": float(s["test"]["net"]),
        "test_n": int(s["test"]["n"]),
        "shuffle_max": float(s["shuffle_max"]),
        "shuffle_test_n": int(s["test"]["n"]),
    }
    setting = (
        f"champion mover variant 2 {direction} {t6*100:g}% over 6h, then "
        f"{t5*100:g}% in 5m; cooldown {cd}m; goal {goal*100:g}%, stop "
        f"{stop*100:g}%, hold {hold_min}m; sell half at goal and trail rest "
        f"{stop*100:g}%; push $0.10, console rotation window, cost 0.08% "
        f"round trip; 5% risk size")
    entry_rule = (
        f"On each closed 5m bar: close 6h move {'up' if direction == 'up' else 'down'} "
        f"{t6*100:g}% or more and 5m close move {'up' if direction == 'up' else 'down'} "
        f"{t5*100:g}% or more, and no watch/trade in the last {cd} minutes of closed "
        f"time from the coin's last entry -> add watch row at signal close, no "
        f"confidence floor. Push when watch net reaches $0.10 inside the console "
        f"rotation window (60-180m); enter at push price. Else no trade.")
    exit_rule = (
        f"goal {goal*100:g}% and stop {stop*100:g}% below push entry; sell half at "
        f"first goal; trail the rest {stop*100:g}% under the high after the partial; "
        f"hold cap {hold_min}m; 5% risk size capped at $1,000 start stake.")
    cfg = {
        "coin": coin, "pair": pair, "relative": 0,
        "entry_family": "champion_mover",
        "model_id": f"{key}_paper",
        "chart": "5m", "chart_minutes": 5, "bar_minutes": 5,
        "hold_hours": hold_hours, "hold_bars5": hold_bars5,
        "spacing_chart_bars": 0,
        "params": {"direction": direction, "t6": t6, "t5": t5, "bar": "5m"},
        "goal": goal, "trail": stop, "trail_mode": "after_goal",
        "partial_at_goal": True, "cooldown_min": cd,
        "stop_pct": stop, "push_usd": 0.1, "window_min": None,
        "conf_floor": None, "fee_rt_pct": 0.08, "thin": False,
        "thin_reason": None,
        "setting": setting, "entry_rule": entry_rule, "exit_rule": exit_rule,
        "backtest": backtest,
        "survivor_source": {
            "variant": "champion_mover_variant2_2026_12_21",
            "coin": coin, "family": direction, "entry": s["entry"],
            "exit": s["exit"], "cooldown_min": cd,
            "entry_label": s["entry_label"], "exit_label": s["exit_label"],
            "monthly_test": s.get("monthly", {}),
        },
    }
    return key, cfg


def main():
    old = json.loads(CFG.read_text(encoding="utf-8"))
    OLD_BACKUP.write_text(json.dumps(old, indent=2), encoding="utf-8")
    keep = {}
    dropped = {}
    for k, v in old.items():
        if v["coin"] in ("SUSD", "AIXBTUSD"):
            dropped[k] = v
        else:
            keep[k] = v
    v2 = json.loads(V2.read_text(encoding="utf-8"))
    new = {}
    new_meta = []
    for coin, r in v2["coins"].items():
        if "error" in r:
            continue
        for fam in ("up", "dip"):
            s = r["family_selected"][fam]
            if not s.get("survivor"):
                continue
            key, cfg = make_cfg(s)
            assert coin in v2["eligible_coins"] and r.get("full_window"), coin
            assert s["full_window"], coin
            new[key] = cfg
            new_meta.append((key, cfg, s))
    merged = {**keep, **new}
    CFG.write_text(json.dumps(merged, indent=2), encoding="utf-8")
    # Archive dropped book state files; keep data for audit.
    arc = HERE / "dropped_champion_books_2026_12_21"
    arc.mkdir(exist_ok=True)
    moved = []
    for k in dropped:
        for pat in (f"paper_forward_{k}_state.json",
                    f"paper_forward_{k}_events.jsonl",
                    f"paper_forward_{k}_tally.json"):
            src = HERE / pat
            if src.exists():
                dst = arc / pat
                dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
                src.unlink()
                moved.append(pat)
    # Drop note with refill instructions.
    lines = [
        "# Champion mover books dropped — data gap",
        "",
        f"Written: {NOW}. Paper only; no live config change.",
        "",
        "## Dropped books",
        "",
        "| Book key | Coin | Latest valid 5m bar | Test 5m coverage | Closed trades |",
        "|---|---|---|---:|---:|",
    ]
    for k, cfg in dropped.items():
        lines.append(
            f"| `{k}` | {cfg['coin']} | 2026-10-12T17:15:00+00:00 (both) | "
            f"61.4% | 0 |")
    lines.extend([
        "",
        "SUSD and AIXBTUSD have real 5m data through 2026-10-12 17:15 UTC, then a gap "
        "to 2026-12-16. Their 61.4% test coverage is below the full-window rule "
        "(>=90% real 5m bars in tune and test, last bar in Dec 16). Both books had "
        "0 closed trades and $1,000 fresh balance, so dropping them loses no trades.",
        "",
        "## What would refill them",
        "",
        "1. Backfill **1m and 5m** bars for SUSD/USD and AIXBT/USD from "
        "2026-10-13 to now, not just 5m.",
        "2. Add both pairs to the live 1m collector so new bars keep arriving. "
        "The forward runner builds its 5m watch bars from the 1m cache; SUSD has "
        "0 rows of 1m now, and AIXBT has only 969 recent 1m rows.",
        "3. Rerun the variant 2 screen on the refilled full window. Restart the "
        "dropped books only if their rows still pass the tune/test/20-shuffle gates.",
        "",
        "The dropped config and state/event/tally files are archived in "
        "`dropped_champion_books_2026_12_21/`. Variant 1 config backup: "
        f"`{OLD_BACKUP.name}`.",
        "",
    ])
    DROP_MD.write_text("\n".join(lines), encoding="utf-8")
    # Plan note for active books.
    p = [
        "# Champion mover forward paper books — variant 2 update",
        "",
        f"Written: {NOW}. Paper only; sent:false; phone_push:false; no live rule change.",
        "",
        "Kept: the full-window variant 1 XRP book (no change to its state or rules).",
        "Dropped: SUSD and AIXBTUSD books (data ends 2026-10-12; see "
        f"`{DROP_MD.name}`).",
        "Added: three variant 2 survivors with 100% full-window 5m data:",
        "",
        "| Book key | Coin | Entry | Cooldown | Exit | Tune | Test | Shuffle max |",
        "|---|---|---|---:|---|---:|---:|---:|",
    ]
    for key, cfg, s in new_meta:
        p.append(
            f"| `{key}` | {cfg['coin']} | {s['entry_label']} | {cfg['cooldown_min']}m | "
            f"{s['exit_label']} | ${s['tune']['net']:,.2f} ({s['tune']['n']}) | "
            f"${s['test']['net']:,.2f} ({s['test']['n']}) | ${s['shuffle_max']:,.2f} |")
    p.extend([
        "",
        "Runner: watch-list path, $1,000 fresh per book, 5% risk notional capped at "
        "$1,000, $0.10 push, console rotation window, 0.08% round-trip cost. "
        "Variant 2 exits sell half at the goal and trail the rest by the stop distance. "
        "Paper only; no live entries.",
        "",
    ])
    PLAN_MD.write_text("\n".join(p), encoding="utf-8")
    print("kept", list(keep), "dropped", list(dropped), "new", [k for k, _, _ in new_meta])
    print("archived", len(moved), "files")


if __name__ == "__main__":
    main()
