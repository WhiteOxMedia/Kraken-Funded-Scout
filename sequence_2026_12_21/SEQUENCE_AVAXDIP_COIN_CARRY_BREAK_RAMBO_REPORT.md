# AVAX dip rule — coin carries vs coin breaks, then carries-only mix (Rambo)

- Created: 2026-12-23T00:31:31+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job or live data changed.
- Rule and path: same as `ad1da35` multi-coin test. 1m tape shared; turn-up close adds watch row at watch close; wait up to 90 minutes for real per-coin row net >= $0.10; enter at push price/time; exits scan next 90 1m bars (goal +5%, stop -2%, stop first on tie, timeout at close). Each coin uses its own spread cost from `spread_table.json` and its own `pullback_pct` row score. No swap.
- Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970), floor checked on worst open mark and realised close, pass = target before any floor touch. Main: 45 fresh starts every 5th day; unseen 39-day slice: 8 starts the slice allows. Full $1,000 slot, one position.

## 1. Group cut (fixed before results)

- **Carries the rule:** at least 5 of 45 main starts pass, main net > $0, and unseen net > $0.
- **Does nothing:** fewer than 5 main passes, main net > $0, and unseen net > $0.
- **Breaks it:** main net <= $0 or unseen net <= $0.

## 2. One coin at a time — all 9 coins

| Coin | Group | Main passes | Median days | Floor touches | Main net $ | Main trades | Unseen net $ | Unseen final $ | Unseen worst $ | Unseen trades | Unseen 8-start passes/floor |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ADAUSD | does_nothing | 0/45 | - | 13 | $82.17 | 28 | $36.01 | $1,036.01 | $991.19 | 11 | 0/8 / 0 |
| AVAXUSD | carries | 31/45 | 76.25 | 1 | $328.91 | 33 | $100.04 | $1,100.04 | $992.77 | 6 | 0/8 / 0 |
| ETHUSD | carries | 6/45 | 141.65 | 2 | $131.00 | 23 | $2.10 | $1,002.10 | $986.82 | 3 | 0/8 / 0 |
| HYPEUSD | does_nothing | 0/45 | - | 34 | $173.35 | 55 | $123.58 | $1,123.58 | $994.52 | 4 | 2/8 / 0 |
| SOLUSD | breaks | 0/45 | - | 12 | $69.47 | 27 | $-30.56 | $969.44 | $948.74 | 5 | 0/8 / 2 |
| SUIUSD | breaks | 0/45 | - | 27 | $-27.17 | 50 | $-6.12 | $993.88 | $971.76 | 18 | 0/8 / 0 |
| TAOUSD | carries | 8/45 | 51.00 | 26 | $146.43 | 83 | $30.92 | $1,030.92 | $999.03 | 6 | 0/8 / 0 |
| XRPUSD | breaks | 0/45 | - | 8 | $-10.81 | 18 | $-100.06 | $899.94 | $891.05 | 16 | 0/8 / 7 |
| ZECUSD | breaks | 1/45 | 16.06 | 34 | $-236.94 | 185 | $111.91 | $1,111.91 | $877.42 | 26 | 0/8 / 4 |

## 3. Groups

- **Carries the rule:** AVAXUSD, ETHUSD, TAOUSD.
- **Does nothing:** ADAUSD, HYPEUSD.
- **Breaks it:** SOLUSD, SUIUSD, XRPUSD, ZECUSD.

- Note: HYPEUSD has positive main and unseen net but 0/45 main passes and 34 main floor touches, so under the cut it is 'does nothing' on the contest path (it is not safe). TAOUSD passes 8/45 but has 26 main floor touches; it meets the fixed Carries cut because passes >=5 and both nets are positive.

## 4. Carries-only mixed test (no swap) vs AVAX-only

| Run | Coins | Main passes | Median days | Floor touches | Main net $ | Main trades | Unseen net $ | Unseen final $ | Unseen worst $ | Unseen trades | Unseen 8-start passes/floor |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| AVAX only (same watch-row path) | AVAXUSD | 31/45 | 76.25 | 1 | $328.91 | 33 | $100.04 | $1,100.04 | $992.77 | 6 | 0/8 / 0 |
| Carries-only mixed (no swap) | AVAXUSD, ETHUSD, TAOUSD | 6/45 | 71.06 | 26 | $264.83 | 99 | $78.75 | $1,078.75 | $992.77 | 9 | 0/8 / 0 |

- AVAX-only here is the same watch-row path run on AVAX alone, so the mix comparison isolates the coin mix (same path, same cost rule). The earlier next-open AVAX-only run (75c3155) made +$309.57 on 33 trades and +$56.53 unseen; this watch-row AVAX run makes +$328.91 and +$100.04.

## 5. Verdict

**Mixed carries-only test is worse than AVAX alone.** Mixed AVAXUSD, ETHUSD, TAOUSD: 6/45 passes, median 71.06 days, 26 floor touches, main net $264.83 on 99 trades, unseen net $78.75 on 9 trades (worst $992.77). AVAX alone on the same watch-row path: 31/45 passes, median 76.25 days, 1 floor touches, main net $328.91 on 33 trades, unseen net $100.04 on 6 trades (worst $992.77). Difference mixed minus AVAX: passes -25, main net $-64.08, unseen net $-21.29, floor touches +25. **Keep: AVAXUSD.**

## 6. Controls and limits

- All runs are no-swap (0 swaps on full tapes and all start runs); every trade coin belongs to the run's pool.
- Per-coin watch rows match S.gen_signals raw signal counts for both slices on all 9 coins.
- Per-coin spread costs from `spread_table.json`: ADAUSD 0.0578%; AVAXUSD 0.0348%; ETHUSD 0.0064%; HYPEUSD 0.0226%; SOLUSD 0.0140%; SUIUSD 0.0208%; TAOUSD 0.0592%; XRPUSD 0.0073%; ZECUSD 0.0599%.
- Same real Scout watch-row path as ad1da35: watch close -> row net >= $0.10 -> entry at push price, with 90-minute hold cap and 1m bars.
- AVAX-only comparator is the same watch-row path so the comparison isolates the coin mix. The earlier next-open AVAX run (75c3155) is context only.
- Unseen slice is 39 days and allows 8 starts; it is a short check. 1m bars cannot show the order inside a minute; stop-first ties are conservative.

Files: `sweep_out/sequence_avaxdip_coin_carry_break_rambo.json`, `sequence_avaxdip_coin_carry_break_2026_12_23.py`, this report.
