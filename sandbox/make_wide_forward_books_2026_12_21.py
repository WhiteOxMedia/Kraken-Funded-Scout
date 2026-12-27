"""Build watch-path paper-forward book configs for wide-hunt survivors."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
HUNT_JSON = HERE / "scout_path_wide_hunt_2026_12_21.json"
OUT_JSON = HERE / "wide_forward_books.json"
OUT_MD = HERE / "wide_forward_books_plan_2026_12_21.md"

FAMILIES = {
    "hump": {
        "relative": 5, "chart": "1h", "chart_minutes": 60, "bar_minutes": 5,
        "hold_hours": 12, "hold_bars5": 144, "spacing_chart_bars": 13,
        "params": {"threshold": 0.009, "bar": "1h"},
        "goal": 0.02, "trail": 0.005,
        "entry": ("On each closed 1h bar: rise-dip-rise hump 0.9% "
                  "(relative-5 rule)."),
        "exit": "stop = dip bar low x 0.999",
    },
    "dip": {
        "relative": 2, "chart": "1h", "chart_minutes": 60, "bar_minutes": 5,
        "hold_hours": 24, "hold_bars5": 288, "spacing_chart_bars": 25,
        "params": {"trend": "1d up", "dip": 0.01, "trigger": "hl", "bar": "1h"},
        "goal": 0.03, "trail": 0.02,
        "entry": ("On each closed 1h bar: 1d trend up, prior hour high dipped "
                  "1%, first higher low (relative-2 rule)."),
        "exit": "stop = pullback low x 0.999",
    },
}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def book_key(coin, family, v):
    base = coin[:-3].lower() if coin.endswith("USD") else coin.lower()
    push = int(round(float(v["push_usd"]) * 100))
    win = "console" if v["window_cap_min"] is None else str(int(round(float(v["window_cap_min"]))))
    trail = "rule" if v["trail_mode"] == "rule" else "none"
    conf = "none" if v["conf_threshold"] is None else str(int(round(float(v["conf_threshold"]))))
    return f"wide_{base}_{family}_p{push:03d}_w{win}_{trail}_c{conf}"


def make_cfg(coin, family, r, hunt):
    fam = FAMILIES[family]
    sel = r["selected"]
    v = sel["variant"]
    tune = sel["tune"]
    test = sel["test"]
    shuffle_max = float(sel["shuffle_max"])
    key = book_key(coin, family, v)
    push = float(v["push_usd"])
    win = v["window_cap_min"]
    trail_mode = v["trail_mode"]
    conf = v["conf_threshold"]
    target = float(fam["goal"])
    trail = float(fam["trail"])
    trail_label = ("none" if trail_mode == "none" else
                   f"rule {trail * 100:g}%")
    conf_label = "off" if conf is None else f"{float(conf):.0f}%"
    win_label = ("console rotation window (4h Denver blocks, 60-180m)"
                 if win is None else f"{int(round(float(win)))}m window")
    conf_gate = ("No confidence floor." if conf is None else
                 f"Add watch row at signal close if console confidence >= {float(conf):.0f}%.")
    push_rule = (f"Push when watch net reaches ${push:.2f}; enter at push price "
                 f"inside {win_label}, else no trade.")
    thin = int(test["n"]) < 10
    setting = (f"wide hunt survivor ({family} family, stage {r['selected_stage']}); "
               f"push ${push:.2f}, {win_label}, trail {trail_label}, "
               f"confidence {conf_label}; {fam['entry']} goal {target * 100:g}%, "
               f"hold {fam['hold_hours']}h, 5% risk"
               + ("; THIN" if thin else ""))
    if trail_mode == "none":
        exit_rule = (f"Fixed goal +{target * 100:g}%; NO trail (passing variant); "
                     f"{fam['exit']}; max hold {fam['hold_hours']}h; 5% risk size.")
    else:
        exit_rule = (f"Fixed goal +{target * 100:g}%; rule trail {trail * 100:g}% "
                     f"under high after +{trail * 100:g}%; {fam['exit']}; "
                     f"max hold {fam['hold_hours']}h; 5% risk size.")
    cfg = {
        "coin": coin,
        "pair": (coin[:-3] + "/USD") if coin.endswith("USD") else coin,
        "relative": fam["relative"],
        "model_id": f"{key}_paper",
        "chart": fam["chart"],
        "chart_minutes": fam["chart_minutes"],
        "bar_minutes": fam["bar_minutes"],
        "hold_hours": fam["hold_hours"],
        "hold_bars5": fam["hold_bars5"],
        "spacing_chart_bars": fam["spacing_chart_bars"],
        "params": dict(fam["params"]),
        "goal": target,
        "trail": trail if trail_mode == "rule" else None,
        "trail_mode": trail_mode,
        "push_usd": push,
        "window_min": None if win is None else int(round(float(win))),
        "conf_floor": None if conf is None else float(conf),
        "thin": thin,
        "setting": setting,
        "entry_rule": f"{fam['entry']} {conf_gate} {push_rule}",
        "exit_rule": exit_rule,
        "backtest": {
            "tune_net": round(float(tune["net"]), 2),
            "tune_n": int(tune["n"]),
            "test_net": round(float(test["net"]), 2),
            "test_n": int(test["n"]),
            "shuffle_max": round(shuffle_max, 2),
            "shuffle_test_n": int(test["n"]),
            "selected_stage": r["selected_stage"],
            "selected_variant": v["key"],
            "seed": hunt.get("seed"),
            "window_tune": "2026-01-01..2026-06-30",
            "window_test": "2026-07-01..2026-12-16",
        },
        "wide_hunt": {
            "family": family,
            "coin": coin,
            "selected_stage": r["selected_stage"],
            "selected_variant": v["key"],
            "variant": v,
            "tune": tune,
            "test": test,
            "shuffle_max": shuffle_max,
            "shuffle_map": sel.get("shuffle_map"),
            "hunt_json": HUNT_JSON.name,
        },
    }
    if thin:
        cfg["thin_reason"] = (
            f"Backtest test half had {int(test['n'])} closed trades (<10); "
            "treat as thin until forward trades prove it."
        )
    return key, cfg


def main():
    hunt = json.loads(HUNT_JSON.read_text(encoding="utf-8"))
    pairs = hunt["pairs"]
    books = {}
    rows = []
    for pair_key in sorted(pairs):
        r = pairs[pair_key]
        if not r.get("survivor"):
            continue
        coin, family = pair_key.split("|")
        key, cfg = make_cfg(coin, family, r, hunt)
        books[key] = cfg
        v = r["selected"]["variant"]
        rows.append({
            "key": key, "coin": coin, "family": family,
            "push_usd": cfg["push_usd"], "window_min": cfg["window_min"],
            "trail_mode": cfg["trail_mode"], "conf_floor": cfg["conf_floor"],
            "thin": cfg["thin"],
            "tune_net": cfg["backtest"]["tune_net"],
            "tune_n": cfg["backtest"]["tune_n"],
            "test_net": cfg["backtest"]["test_net"],
            "test_n": cfg["backtest"]["test_n"],
            "shuffle_max": cfg["backtest"]["shuffle_max"],
            "selected_stage": r["selected_stage"],
            "selected_variant": v["key"],
        })
    OUT_JSON.write_text(json.dumps(books, indent=2), encoding="utf-8")
    lines = [
        "# Wide hunt forward books plan",
        "",
        f"Generated: {now_iso()}",
        "",
        f"Survivors: {len(books)}",
        "",
        "| key | coin | family | push | window | trail | conf | thin | tune net (n) | test net (n) | shuffle max | stage |",
        "|---|---|---|---:|---|---|---|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        win = "console" if row["window_min"] is None else f"{row['window_min']}m"
        conf = "off" if row["conf_floor"] is None else f"{row['conf_floor']:.0f}%"
        lines.append(
            f"| `{row['key']}` | {row['coin']} | {row['family']} | "
            f"${row['push_usd']:.2f} | {win} | {row['trail_mode']} | {conf} | "
            f"{'YES' if row['thin'] else 'no'} | "
            f"${row['tune_net']:.2f} ({row['tune_n']}) | "
            f"${row['test_net']:.2f} ({row['test_n']}) | "
            f"${row['shuffle_max']:.2f} | {row['selected_stage']} |")
    lines += [
        "",
        "Forward process uses the same watch-list runner with a separate PID, "
        "tally, log and pass-rule file. It does not touch the eight family books "
        "or the three earlier watch-path books. Paper only: sent=false, "
        "phone_push=false.",
        "",
        "Pass rule: after at least 20 closed trades, both halves of closed trades "
        "must pay, and net per closed trade must beat the backtest 20-shuffle "
        "test maximum per trade. Three consecutive losing trades -> watch_list "
        "only, size_enabled=false.",
    ]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"survivors={len(books)} config={OUT_JSON.name} plan={OUT_MD.name}")
    for row in rows:
        print(row["key"], row["coin"], row["family"], row["push_usd"],
              row["window_min"], row["trail_mode"], row["conf_floor"],
              "thin" if row["thin"] else "solid")


if __name__ == "__main__":
    main()
