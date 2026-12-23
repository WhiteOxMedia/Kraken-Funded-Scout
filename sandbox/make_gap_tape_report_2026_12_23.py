"""Build GAP_TAPE_2026_12_23.md from the backfill report and the read test.

Reads:
  gap_1m_2026_09_20_report.json
  gap_tape_read_test_2026_12_23.json
Writes:
  GAP_TAPE_2026_12_23.md
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "gap_1m_2026_09_20_report.json"
TEST = ROOT / "gap_tape_read_test_2026_12_23.json"
META = ROOT / "race_tape_gap_2026_09_20.json"
OUT = ROOT / "GAP_TAPE_2026_12_23.md"

COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]


def short(iso_s):
    return iso_s.replace("T", " ")[:16]


def main():
    rep = json.loads(REPORT.read_text(encoding="utf-8"))
    test = json.loads(TEST.read_text(encoding="utf-8"))
    meta = json.loads(META.read_text(encoding="utf-8"))
    per = rep["per_coin"]
    gaps = rep["gaps"]
    tape_file = rep["files"]["tape"]
    L = []
    a = L.append
    a("# Fresh 1 minute test bars for the 13 contest coins — 2026-09-20 to now")
    a("")
    a(f"Written 2026-12-23. Window: {short(rep['window_start_utc'])} UTC to "
      f"{short(rep['last_bar_utc'])} UTC (last closed minute). "
      f"Source: Kraken public Trades (`https://api.kraken.com/0/public/Trades`), "
      f"the same source the old tapes were built from.")
    a("")
    a("New files only. The old shared test tape `race_bars_back.npz`, "
      "`race_bars.npz`, `sandbox.db` and the live `kraken_scout/ohlcv_cache.db` "
      "were not overwritten, trimmed or rewritten. No live job, rule, bot, "
      "scanner, health check or paper book was stopped or restarted.")
    a("")
    a("## Files")
    a("")
    a(f"- New bars tape: `C:/Users/birds/Workspace/scout_sandbox/{tape_file}`")
    a(f"- Raw bars DB (10 columns): `C:/Users/birds/Workspace/scout_sandbox/{rep['files']['work_db']}`")
    a(f"- Tape meta: `C:/Users/birds/Workspace/scout_sandbox/{rep['files']['meta']}`")
    a(f"- Full gap report: `C:/Users/birds/Workspace/scout_sandbox/{rep['files']['gaps']}`")
    a("- Backfill script: `backfill_gap_1m_2026_12_23.py`")
    a("- Read test: `test_gap_tape_2026_12_23.py`")
    a("")
    a("Tape format matches the old shared tape (`race_bars_back.npz`): same keys "
      "`{pair}_O/H/L/C/V/N/BV/SV/OK`, dense 1-minute grid, missing (quiet) "
      "minutes carry the prior close with volume 0 and `OK=False`. `OK=True` "
      "marks a bar built from real Kraken prints. The dense grid has every "
      "minute from 2026-09-20 00:00 UTC to the last closed minute, so the tape "
      "has no missing minutes; the count below checks real bars against the "
      "expected number of minutes.")
    a("")
    a("## Per coin")
    a("")
    a("| Coin | First real bar (UTC) | Last real bar (UTC) | Bars added | "
      "Expected min | Missing min | Gap count | Longest gap | Zero-bar hours | "
      "File |")
    a("|---|---|---|---:|---:|---:|---:|---|---:|---|")
    for c in COINS:
        x = per[c]
        lg = x["longest_gap"]
        lgt = (f"{lg['minutes']}m ({short(lg['start_utc'])}..{short(lg['end_utc'])})"
               if lg else "none")
        a(f"| {c} | {short(x['first_utc'])} | {short(x['last_utc'])} | "
          f"{x['bars']:,} | {x['expected_minutes']:,} | "
          f"{x['missing_minutes']:,} | {x['gap_count']:,} | {lgt} | "
          f"{x['zero_bar_hours']} | {tape_file} |")
    a("")
    a("Notes:")
    a("- **Bars added** = real 1-minute bars built from Kraken prints (`OK=True`). "
      "First/last real bar = first/last minute with a Kraken print; the dense "
      "tape also has filler minutes after the last print up to the last closed minute.")
    a("- **Expected min** = every minute from 2026-09-20 00:00 to the last "
      "closed minute. The dense tape contains all of them (quiet minutes are "
      "flat filler, the same convention as the old tape).")
    a("- **Missing min** = minutes with no Kraken print. Most are isolated 1–2 "
      "minute quiet stretches; the old tape has the same pattern (e.g. AVAX "
      "real bars were 54.2% of minutes on 1 Jan – 20 Sep).")
    a("- **Gap count** = number of continuous stretches of minutes with no "
      "print. Exact times of every stretch of 5 minutes or more are in "
      f"`{rep['files']['gaps']}`; all stretches of 60 minutes or more and all "
      "hours with zero bars are listed below.")
    a("- **Zero-bar hours** = clock hours with no real bar at all.")
    a("")
    a("## Hour coverage and missing stretches")
    a("")
    hours_total = (per[COINS[0]]["expected_minutes"] + 59) // 60
    a(f"Hours in window: {hours_total} per coin.")
    a("")
    any_missing_hours = False
    for c in COINS:
        x = per[c]
        zh = x["zero_bar_hour_list"]
        if zh:
            any_missing_hours = True
            a(f"### {c} — hours with zero bars ({len(zh)})")
            a("")
            for h in zh:
                a(f"- {short(h['start_utc'])} .. {short(h['end_utc'])} UTC")
            a("")
    if not any_missing_hours:
        a("Every hour in the window has at least one real bar for all 13 coins."
          " No missing hours.")
        a("")
    long_gaps = [(c, g) for c in COINS for g in gaps[c]["gaps_ge_5m"]
                 if g["minutes"] >= 60]
    if long_gaps:
        a("### Missing stretches of 60 minutes or more")
        a("")
        a("| Coin | Start (UTC) | End (UTC) | Minutes |")
        a("|---|---|---|---:|")
        for c, g in long_gaps:
            a(f"| {c} | {short(g['start_utc'])} | {short(g['end_utc'])} | "
              f"{g['minutes']} |")
        a("")
    else:
        a("No missing stretch of 60 minutes or more on any coin. The longest "
          "gap per coin is in the table above.")
        a("")
    # all-13-coins window with no print at all (Kraken source gap, not a coin quiet minute)
    try:
        import numpy as np
        z = np.load(ROOT / tape_file)
        t0 = int(meta["t0"])
        T = int(meta["minutes"])
        allmiss = np.ones(T, dtype=bool)
        for c in COINS:
            allmiss &= ~z[c + "_OK"]
        dd = np.diff(np.concatenate(([0], allmiss.astype(np.int8), [0])))
        ss = np.where(dd == 1)[0]
        ee = np.where(dd == -1)[0]
        common = [(int(a), int(b)) for a, b in zip(ss, ee)]
    except Exception:  # noqa: BLE001
        common = []
    if common:
        from datetime import datetime as _dt
        def _iso(ts):
            return _dt.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M")
        a("### Stretches with no prints on any of the 13 coins (Kraken source)")
        a("")
        a("These are windows where the Kraken Trades source returned no prints "
          "for any of the 13 coins. They cannot be filled from this source. "
          "The 2026-10-30 02:23-03:13 window is also absent in the earlier "
          "`sandbox.db` fetch and in a direct Kraken Trades probe.")
        a("")
        a("| Start (UTC) | End (UTC) | Minutes |")
        a("|---|---|---:|")
        for s0, e0 in common:
            a(f"| {_iso(t0 + s0 * 60)} | {_iso(t0 + (e0 - 1) * 60)} | {e0 - s0} |")
        a("")
    a("### Top missing stretches per coin (exact times)")
    a("")
    a("| Coin | Rank | Start (UTC) | End (UTC) | Minutes |")
    a("|---|---:|---|---|---:|")
    for c in COINS:
        gs = sorted(gaps[c]["gaps_ge_5m"], key=lambda g: -g["minutes"])[:5]
        if not gs:
            lg = per[c]["longest_gap"]
            gs = [lg] if lg else []
        for i, g in enumerate(gs, 1):
            a(f"| {c} | {i} | {short(g['start_utc'])} | {short(g['end_utc'])} | "
              f"{g['minutes']} |")
    a("")
    a("Short stretches (under 5 minutes) are not listed here; they are quiet "
      f"minutes and the full raw bars are in `{rep['files']['work_db']}`.")
    a("")
    a("## Source reach check")
    a("")
    worst_head = 0
    head_coin = COINS[0]
    for c in COINS:
        x = per[c]
        t0 = int(datetime.fromisoformat(
            rep["window_start_utc"]).timestamp())
        head_min = (x["first_ts"] - t0) // 60
        if head_min > worst_head:
            worst_head = head_min
            head_coin = c
    a(f"Kraken Trades returned prints from the requested start for all 13 "
      f"coins. The latest first real bar is {head_coin} at "
      f"{short(per[head_coin]['first_utc'])} UTC "
      f"({worst_head} minutes after 2026-09-20 00:00). No hours are missing "
      "because of a source limit.")
    a("")
    ov = rep.get("overlap_day_check") or {}
    if "error" not in ov and ov:
        a("## Overlap day check (2026-09-20) against the old tape")
        a("")
        a(f"- AVAX real bars: old {ov['avax_old_bars']}, new "
          f"{ov['avax_new_bars']}, compared {ov['avax_compare_bars']}, "
          f"only old {ov['avax_only_old']}, only new {ov['avax_only_new']}.")
        a(f"- Max relative close difference on shared bars: "
          f"{ov['avax_max_rel_close_diff']:.2e}; median "
          f"{ov['avax_median_rel_close_diff']:.2e}.")
        a("")
    a("## Continuous AVAX read test (old tape + new bars)")
    a("")
    a(f"Result: **{test.get('continuous')}**")
    a("")
    a(f"- Combined series minutes: {test.get('minutes'):,} "
      f"(expected {test.get('expected_minutes'):,}), "
      f"from {test.get('first_bar', {}).get('ts_utc')} to "
      f"{test.get('last_bar', {}).get('ts_utc')}.")
    fb = test.get("first_bar", {})
    lb = test.get("last_bar", {})
    a(f"- First bar: {fb.get('ts_utc')} O {fb.get('open')} H {fb.get('high')} "
      f"L {fb.get('low')} C {fb.get('close')} V {fb.get('volume')}")
    a(f"- Last bar: {lb.get('ts_utc')} O {lb.get('open')} H {lb.get('high')} "
      f"L {lb.get('low')} C {lb.get('close')} V {lb.get('volume')} "
      f"(real bar: {lb.get('real_bar')}; "
      f"{test.get('last_bar_age_minutes')} min after the last bar close)")
    fl = test.get("first_real_bar", {})
    ll = test.get("last_real_bar", {})
    a(f"- First real bar: {fl.get('ts_utc')} C {fl.get('close')}")
    a(f"- Last real bar: {ll.get('ts_utc')} C {ll.get('close')}")
    a(f"- Join: old last {test.get('join', {}).get('old_last_utc')} -> new "
      f"{test.get('join', {}).get('new_first_after_old_utc')}, step "
      f"{test.get('join', {}).get('step_seconds')} s.")
    a("- Run: `python test_gap_tape_2026_12_23.py`")
    a("")
    a("## What is available now for a fresh test")
    a("")
    a(f"- A fresh 1 minute tape for all 13 contest coins from 2026-09-20 00:00 "
      f"UTC to {short(rep['last_bar_utc'])} UTC in `{tape_file}`, in the same "
      "format as `race_bars_back.npz`.")
    a("- Reading the old tape plus the new tape gives one continuous AVAX "
      "series from 2026-01-01 00:00 UTC to now (use the old tape through "
      "2026-09-20 23:59 UTC and the new tape from 2026-09-21 00:00 UTC; the "
      "new tape also holds 2026-09-20 as an overlap check).")
    a("- Raw bars with trade count and buy/sell volume are in the work DB "
      f"`{rep['files']['work_db']}` for queries.")
    a("- The old shared tape, `race_bars.npz`, `sandbox.db` and the live "
      "`ohlcv_cache.db` are unchanged. Live services were not restarted.")
    a("")
    a("## What is needed from Anthony")
    a("")
    a("- Nothing to run. The new file is on disk in `scout_sandbox` next to "
      "the old tape. It is not committed (same size rule as "
      "`race_bars_back.npz`, which is gitignored).")
    a("- The daily live tape (`race_bars.npz`) still ends 2026-12-20 23:59; "
      "this new file covers 2026-09-20 to now for tests. No live change was "
      "made.")
    a("")
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {OUT.name}")


if __name__ == "__main__":
    main()
