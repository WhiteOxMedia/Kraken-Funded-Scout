# Live $25k crash-bid shape on twin-freeze-6 (paper only)

Tag: `twin-freeze-6` at commit `53a5cd4` (worktree code = tag; no live file changed). Paper only; nothing sent to Rainforest or Rocky. The frozen tape and live folder are `freeze_1_sb`.

This row is the exact live $25k shape taken straight from the tagged `console_tier_settings.json` $25k block:

- Tier $25k, start $25,000, target $28,000 (+12%), floor $24,250 (-3%).
- Entry: crash-bid limit 4.0% under the prior 1-minute close while flat, 1-minute bars, 54-coin contest tape, fill at min(open, bid) with one tick through the bid; the live crash-bid coin list from `crash_bid_mode.CRASH_BID_COINS` is used.
- Size: $3,000 ticket per slot, saved slots 2, no depth tuning; depth gate ON and bar-volume fills ON with standard defaults (5% of the thin hour, 0.5 safety, prior 24 non-empty hours).
- Exit: sell limit at entry x 1.02 (+2.0%); if not filled, close at the close 240 minutes after entry; no stop.
- Tide slots as live: RISING 2, FLAT 1, OUT 1, from `fleet_tide.compute_tide()` through the tagged twin (`_twin_tide_at`).
- Rotation arm R OFF, coin matrix arm B OFF.
- Cost: 0.40% round trip (charged half on entry, half on exit).
- Windows: 20 paths x 138 starts = 2,760 path-starts (deterministic starts plus bootstrap paths, same twin summary method as the other rows).

## Results

| row | tier | shape | passes of 2,760 | pass rate % | floor hits | median days to pass | earliest pass days | win rate % | net $/trade | total net $ | entries | closed trades | worst trade $ | max open |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| live_25k | 25k | live $25k crash-bid shape (tag twin-freeze-6) | 2752 (99.7101%) | 99.7101 | 8 | 547.69 | 358.67 | 63.36 | +19.34 | +7204689.80 | 372435 | 372435 | -390.18 | 2 / 2 |

## Details

- Passes: 2752 of 2,760 path-starts (99.7101%). Metric outcome records target = 2752, loss = 8.
- Floor hits: 8 of 2,760; unresolved: 0.
- Median days to pass: 547.6882 over 2752 pass-day records; mean 595.9236; earliest pass 358.6667 days; latest 965.6167 days.
- Trades: entries 372435; closed trades 372435; wins 235982; win rate 63.3619%; net per trade $+19.3448; total net $+7204689.80; worst single trade $-390.18.
- Exits: target 200197; time 171147; stop 0; target mark 1075.
- Depth: partial fills 29229; depth skips 314618; depth empty 138; max concurrently open 2 of 2.
- Tide entries: RISING 140968; FLAT 43512; OUT 186536; UNKNOWN (fail-closed flat slot) 1419.
- Entry slots: slot 0 317965; slot 1 54470.
- Path median days to pass range: 392.08 to 914.82.
- Validation: metric files 2898 (138 deterministic + 2760 bootstrap), errors 0; entries 372435 vs raw 372435 (match=True); closed trades 372435 vs raw 372435 (match=True); net cents 720468980 vs raw 720468980 (match=True); outcome keys 2,760=True.

## Rerun

```
bash run_row.sh
python build_report.py
```

The runner (`run_live_25k_row.py`) uses the tag code files in the repo root, sets `SCOUT_TIER_SETTINGS_FILE` to the repo `console_tier_settings.json`, asserts the exact live $25k values, and hooks the twin only in memory. No live file is edited.
