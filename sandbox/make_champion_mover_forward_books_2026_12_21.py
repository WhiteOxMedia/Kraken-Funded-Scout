"""Build paper-forward watch-list book configs for champion mover survivors."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
HUNT_JSON = HERE / "champion_mover_watchpath_2026_12_21.json"
OUT_JSON = HERE / "champion_mover_forward_books.json"
OUT_MD = HERE / "champion_mover_forward_books_plan_2026_12_21.md"


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _base(coin):
    if coin.endswith("USD") and len(coin) > 4:
        return coin[:-3].lower()
    return coin.lower()


def _pct_token(x):
    # 0.0025 -> 0p25; 0.03 -> 3
    v = float(x) * 100.0
    if abs(v - round(v)) < 1e-9:
        return f"{int(round(v))}"
    return f"{v:g}".replace(".", "p")


def _exit_token(exit_key):
    if exit_key.startswith("racer_exits"):
        return "racer_exits"
    # fixed_g3_s1.5_h120 -> g3_s1p5_h120
    parts = exit_key.split("_")
    goal = parts[1][1:-1] if False else exit_key.split("_")[1][1:]  # g3
    stop = exit_key.split("_")[2][1:]  # s1.5
    hold = exit_key.split("_")[3]  # h120
    return f"g{goal}_s{stop.replace('.', 'p')}_{hold}"


def book_key(coin, s):
    ent = s["entry"]
    ex = s["exit"]
    if ent.startswith("up_"):
        fam = "up"
    elif ent.startswith("dip_"):
        fam = "dip"
    else:
        fam = "racer"
    t6 = _pct_token(s["thresholds"].get("t6", 0))
    t5 = _pct_token(s["thresholds"].get("t5", 0))
    if fam == "racer":
        return f"champ_{_base(coin)}_racer_thrust_racer_exits"
    return f"champ_{_base(coin)}_{fam}_{t6}pct_{t5}pct_{_exit_token(ex)}"


def make_cfg(coin, s):
    key = book_key(coin, s)
    ent = s["entry"]
    ex = s["exit"]
    params = s["thresholds"]
    direction = "up" if ent.startswith("up_") else "dip"
    t6 = float(params.get("t6") or 0.0)
    t5 = float(params.get("t5") or 0.0)
    if ex.startswith("racer_exits"):
        goal = 0.008
        stop_pct = 0.05
        hold_min = 720
        hold_hours = 12
        exit_label = "racer exits: goal 0.8%, stop 5%, hold 720m"
    else:
        # fixed_g<goal>_s1.5_h<hold>
        goal = float(ex.split("_")[1][1:]) / 100.0
        stop_pct = float(ex.split("_")[2][1:]) / 100.0
        hold_min = int(ex.split("_")[3][1:])
        hold_hours = hold_min / 60.0
        exit_label = f"goal {goal*100:g}%, stop {stop_pct*100:g}%, hold {hold_min}m"
    hold_bars5 = int(round(hold_min / 5.0))
    pair = ("S/USD" if coin == "SUSD" else coin[:-3] + "/USD")
    thin = int(s["test"]["n"]) < 10
    setting = (f"champion mover {direction} {t6*100:g}% over 6h, then "
               f"{t5*100:g}% in 5m; {exit_label}; push $0.10, console rotation "
               f"window, cost 0.08% round trip; 5% risk size"
               + ("; THIN" if thin else ""))
    entry_rule = (f"On each closed 5m bar: close 6h move "
                  f"{'up' if direction == 'up' else 'down'} {t6*100:g}% or more "
                  f"and 5m close move {'up' if direction == 'up' else 'down'} "
                  f"{t5*100:g}% or more -> add watch row at signal close, no "
                  f"confidence floor. Push when watch net reaches $0.10 inside "
                  f"the console rotation window (60-180m); enter at push price. "
                  f"Else no trade.")
    exit_rule = (f"{exit_label}; fixed stop at {stop_pct*100:g}% below push entry; "
                 f"no trail; 5% risk size capped at $1,000 start stake.")
    return key, {
        "coin": coin, "pair": pair, "relative": 0,
        "entry_family": "champion_mover",
        "model_id": f"{key}_paper",
        "chart": "5m", "chart_minutes": 5, "bar_minutes": 5,
        "hold_hours": hold_hours, "hold_bars5": hold_bars5,
        "spacing_chart_bars": 0,
        "params": {"direction": direction, "t6": t6, "t5": t5, "bar": "5m"},
        "goal": goal, "trail": None, "trail_mode": "none",
        "stop_pct": stop_pct,
        "push_usd": 0.10, "window_min": None, "conf_floor": None,
        "fee_rt_pct": 0.08,
        "thin": thin,
        "thin_reason": "Backtest had fewer than 10 test trades." if thin else None,
        "setting": setting,
        "entry_rule": entry_rule,
        "exit_rule": exit_rule,
        "backtest": {
            "tune_net": float(s["tune"]["net"]),
            "tune_n": int(s["tune"]["n"]),
            "test_net": float(s["test"]["net"]),
            "test_n": int(s["test"]["n"]),
            "shuffle_max": float(s["shuffle_max"]),
            "shuffle_test_n": int(s["test"]["n"]),
        },
        "survivor_source": {
            "coin": coin, "family": s["family"],
            "entry": ent, "exit": ex,
            "entry_label": s["entry_label"], "exit_label": s["exit_label"],
        },
    }


def main():
    doc = json.loads(HUNT_JSON.read_text(encoding="utf-8"))
    books = {}
    rows = []
    for coin, r in doc["coins"].items():
        if "error" in r:
            continue
        for fam in ("up", "dip", "racer"):
            s = r["family_selected"][fam]
            if not s.get("survivor"):
                continue
            key, cfg = make_cfg(coin, s)
            books[key] = cfg
            rows.append((key, cfg, s))
    OUT_JSON.write_text(json.dumps(books, indent=2), encoding="utf-8")
    lines = [
        "# Champion mover forward paper books plan",
        "",
        f"Generated: {now_iso()}",
        "",
        f"Survivors: {len(books)}",
        "",
        "| key | coin | family | entry | exit | tune net (n) | test net (n) | shuffle max | shuffle/test trade |",
        "|---|---|---|---|---|---:|---:|---:|---:|",
    ]
    for key, cfg, s in rows:
        b = cfg["backtest"]
        bench = b["shuffle_max"] / max(1, b["shuffle_test_n"])
        lines.append(
            f"| `{key}` | {cfg['coin']} | {cfg['params']['direction']} | "
            f"{s['entry_label']} | {s['exit_label']} | "
            f"${b['tune_net']:.2f} ({b['tune_n']}) | "
            f"${b['test_net']:.2f} ({b['test_n']}) | "
            f"${b['shuffle_max']:.2f} | ${bench:.4f} |")
    lines += [
        "",
        "Forward process uses the existing watch-list runner with separate PID, tally, log and pass-rule file. "
        "It does not touch the eight family books, the three earlier watch-path books, or the seven wide books.",
        "",
        "Entry uses the exact champion mover thresholds selected on the tune half. "
        "Fixed exits use the selected fixed stop and hold; XRP uses the racer active exits. "
        "Contest cost is 0.08% round trip for these books. Paper only: sent=false, phone_push=false.",
        "",
        "Pass rule: after at least 20 closed trades, both halves of closed trades must pay, "
        "and net per closed trade must beat the backtest 20-shuffle test maximum per trade. "
        "Three consecutive losing trades -> watch_list only, size_enabled=false.",
    ]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"survivors={len(books)} config={OUT_JSON.name} plan={OUT_MD.name}")
    for key, cfg, s in rows:
        print(key, cfg["coin"], cfg["params"], cfg["backtest"])


if __name__ == "__main__":
    main()
