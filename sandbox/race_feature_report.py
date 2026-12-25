"""Build PATTERN_HISTORY_REPORT.md from the saved test outputs."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIERS = ("1k", "10k", "25k", "100k")


def main():
    fc = json.loads((ROOT / "feature_contest_front.json").read_text())
    ph = json.loads((ROOT / "pattern_hit_table.json").read_text())
    hh = json.loads((ROOT / "history_hit_table.json").read_text())
    back = {}
    for nm, fn in (("history_move_veto", "feature_contest_back_move_veto.json"),
                   ("history_hour", "feature_contest_back_history_hour.json"),
                   ("pattern_support", "feature_contest_back_pattern_support.json"),
                   ("pattern_bullish_required", "feature_contest_back_pattern_bullish.json")):
        p = ROOT / fn
        if p.exists():
            back[nm] = json.loads(p.read_text())

    L = []
    L.append("# Pattern detector and coin-history report (2026-12-15)\n")
    L.append("Front tape scoring used only days 0-61 (learned) and days 62-91 "
             "(tune). Days 92-122 were not read. Back-tape scoring used the strict "
             "unseen window 1 Jan-12 Aug 2026 (224 days); the 39-day overlap was "
             "excluded.\n")
    L.append("Decision: **kept nothing**. All 22 pattern and coin-history "
             "candidates failed the front both-halves bar; the best front "
             "candidate also failed the 1k back-tape bar. No active config or "
             "Overwatch rule changed. Everything tested is recorded in "
             "`FAILED_IDEAS.md`.\n")

    L.append("## Wiring\n")
    L.append("- Live `kraken_scout/patterns.py` (`detect_all_patterns`) scanned "
             "on 15-minute bars, sampled hourly, lookback 50 bars, 4-hour "
             "forward horizon. Pattern episodes keep start time, end time, "
             "duration, pattern type, direction and confidence. File: "
             "`race_pattern_scan.py`; front/back caches `pattern_front.*`, "
             "`pattern_back.*`.\n")
    L.append("- Live `kraken_scout/coin_history.py` loaded read-only. Rolling "
             "prior-data features: 1h/4h/24h own move, usual 1h/4h move size, "
             "spread, hour bias and hour-up rate, rolling capacity USD and "
             "capacity days. `capacity_usd`, `response_gate` and `load` are "
             "used; thresholds learned on days 0-61 only. File: "
             "`race_history_features.py`; caches `history_cache_front/back.npz`.\n")
    L.append("- Simulator: standalone families `pattern_setup` and "
             "`history_setup` in `race_grid.signals_for`; gates "
             "`pattern_bearish_veto`, `pattern_bullish_required`, "
             "`history_hour_veto`, `history_hour_up_veto`, "
             "`history_spread_veto`, `history_usual_low_veto`, "
             "`history_move_veto`, `history_capacity_veto`, "
             "`history_combo_veto` in `race_grid_core._gate_ok`. Scorer: "
             "`race_feature_contest.py`.\n")

    L.append("\n## Pattern hit rates (15m bars, 4h forward, signed by pattern direction)\n")
    L.append("`avg` is the average move after in the pattern's predicted "
             "direction. For bearish patterns a negative avg means price rose "
             "(the pattern was wrong). Neutral patterns use raw forward return. "
             "Duration is the average episode length in minutes. Directions: "
             "bullish = double_bottom, inverse_head_and_shoulders, hammer, "
             "bullish_engulfing, morning_star, uptrend, at_support, "
             "overall_bias_bullish; bearish = double_top, head_and_shoulders, "
             "shooting_star, bearish_engulfing, evening_star, downtrend, "
             "at_resistance, overall_bias_bearish; neutral = doji, sideways.\n\n")
    L.append("| Pattern | Direction | Learned n | Learned hit | Learned avg | Tune n | Tune hit | Tune avg | Avg duration |\n")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|\n")
    bull = {"double_bottom", "inverse_head_and_shoulders", "hammer",
            "bullish_engulfing", "morning_star", "uptrend", "at_support",
            "overall_bias_bullish"}
    bear = {"double_top", "head_and_shoulders", "shooting_star",
            "bearish_engulfing", "evening_star", "downtrend", "at_resistance",
            "overall_bias_bearish"}
    for pat in sorted(ph["by_pattern"]["learned"], key=lambda p: -(
            ph["by_pattern"]["learned"][p]["occurrences"] or 0)):
        v = ph["by_pattern"]["learned"][pat]
        if not v["occurrences"]:
            continue
        u = ph["by_pattern"]["tune"].get(pat, {})
        d = "bullish" if pat in bull else ("bearish" if pat in bear else "neutral")
        L.append(f"| {pat} | {d} | {v['occurrences']} | {v['hit_rate']:.3f} | "
                 f"{v['avg_move_after_pct']:+.3f}% | {u.get('occurrences', 0)} | "
                 f"{u.get('hit_rate')} | {u.get('avg_move_after_pct')}% | "
                 f"{v['avg_duration_min']:.0f}m |\n")

    L.append("\nCoin-level pattern examples where learned looked best or the "
             "sign flipped (full 466-row coin table: `pattern_hit_rows.csv`; "
             "full JSON: `pattern_hit_table.json`):\n\n")
    L.append("| Pattern | Coin | Learned n | Learned hit | Learned avg | Tune n | Tune hit | Tune avg |\n")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|\n")
    rows = []
    for coin, pm in ph["by_coin_pattern"]["learned"].items():
        for pat, v in pm.items():
            u = ph["by_coin_pattern"]["tune"][coin].get(pat, {})
            if v["occurrences"] >= 40 and u.get("occurrences", 0) >= 20 and \
                    v["hit_rate"] is not None and u.get("hit_rate") is not None:
                gap = abs(v["hit_rate"] - u["hit_rate"])
                rows.append((gap, pat, coin, v, u))
    rows.sort(reverse=True)
    for gap, pat, coin, v, u in rows[:25]:
        L.append(f"| {pat} | {coin} | {v['occurrences']} | {v['hit_rate']:.3f} | "
                 f"{v['avg_move_after_pct']:+.3f}% | {u['occurrences']} | "
                 f"{u['hit_rate']:.3f} | {u['avg_move_after_pct']:+.3f}% |\n")

    L.append("\n## Coin-history feature hit rates (prior data only)\n")
    L.append("Direction is long (forward 4h return > 0). Features are defined "
             "from completed prior days only. Full 299-row per-coin table: "
             "`history_hit_rows.csv`; full JSON: `history_hit_table.json`.\n\n")
    L.append("| Feature | Learned n | Learned hit | Learned avg | Tune n | Tune hit | Tune avg |\n")
    L.append("|---|---:|---:|---:|---:|---:|---:|\n")
    for feat in sorted(hh["by_feature"]["learned"], key=lambda f: -(
            hh["by_feature"]["learned"][f]["occurrences"] or 0)):
        v = hh["by_feature"]["learned"][feat]
        if not v["occurrences"]:
            continue
        u = hh["by_feature"]["tune"].get(feat, {})
        L.append(f"| {feat} | {v['occurrences']} | {v['hit_rate']:.3f} | "
                 f"{v['avg_move_after_pct']:+.3f}% | {u.get('occurrences', 0)} | "
                 f"{u.get('hit_rate')} | {u.get('avg_move_after_pct')}% |\n")

    L.append("\nPer-coin history examples (n>=100 in learned, largest coin-level "
             "learned hit rate and spread):\n\n")
    L.append("| Feature | Coin | Learned n | Learned hit | Learned avg | Tune n | Tune hit | Tune avg |\n")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|\n")
    for feat in ("own_move_4h_up", "usual_size_low", "spread_low",
                 "hour_bias_pos", "hour_up_low", "capacity_pass_1000",
                 "combo_long"):
        toks = []
        for coin, fm in hh["by_coin"]["learned"].items():
            v = fm.get(feat)
            if v and v["occurrences"] >= 100:
                toks.append((v["hit_rate"], coin, v))
        toks.sort(reverse=True)
        for _, coin, v in toks[:1] + toks[-1:]:
            u = hh["by_coin"]["tune"][coin].get(feat, {})
            L.append(f"| {feat} | {coin} | {v['occurrences']} | {v['hit_rate']:.3f} | "
                     f"{v['avg_move_after_pct']:+.3f}% | {u.get('occurrences', 0)} | "
                     f"{u.get('hit_rate')} | {u.get('avg_move_after_pct')}% |\n")

    L.append("\n## Front contest score (wins/attempts; learned days 0-61 | tune days 62-91)\n")
    L.append("All candidates scored with the active exits, risk and coin rule. "
             "No candidate reached +12% in tune at any of the four tiers; no "
             "candidate reached +12% at 100k in either half.\n\n")
    L.append("| Candidate | Kind | 1k L / T | 10k L / T | 25k L / T | 100k L / T | Front pass |\n")
    L.append("|---|---|---|---|---|---|---|\n")
    for name, c in fc["candidates"].items():
        cells = []
        for t in TIERS:
            l = c["tiers"][t]["learned"]; u = c["tiers"][t]["tune"]
            cells.append(f"{l['wins']}/{l['attempts']} | {u['wins']}/{u['attempts']}")
        L.append(f"| {name} | {c['kind']} | " + " | ".join(cells) +
                 f" | {c['front_pass']} |\n")

    L.append("\n## Back-tape strict unseen test (224 days, 1 Jan-12 Aug)\n")
    L.append("| Candidate | Tier | Wins | Paths | Path WR | Trades | Trade WR | Unfinished trade WR |\n")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|\n")
    for nm, bdoc in back.items():
        for t in TIERS:
            s = bdoc["tiers"][t]
            L.append(f"| {nm} | {t} | {s['wins']} | {s['paths']} | "
                     f"{s['path_win_rate']:.4f} | {s['trades']} | "
                     f"{s['trade_win_rate']:.4f} | "
                     f"{s['unfinished_trade_win_rate']:.4f} |\n")
    L.append("\nPass bar: front wins > 0 in both learned and tune at 1k; back "
             "unseen path win rate > 0.50 and trade win rate > 0.75. All "
             "candidates failed front; the best front candidate "
             "(`history_move_veto`) also failed back 1k (62.43% trade WR, "
             "8.20% path WR).\n")

    (ROOT / "PATTERN_HISTORY_REPORT.md").write_text("".join(L), encoding="utf-8")
    print("wrote PATTERN_HISTORY_REPORT.md")


if __name__ == "__main__":
    main()
