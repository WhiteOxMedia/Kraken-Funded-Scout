# Own-rule combined book — AVAX + ADA + ZEC vs AVAX alone (Rambo)

- Created: 2026-12-23T00:46:19+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.
- Each coin keeps its own rule, own spread from `spread_table.json`, own dip low and own pullback row. Real Scout watch-row path: watch close -> row net >= push figure within the rule hold cap -> enter at push price; exits scan the next hold minutes (goal, stop, stop first on tie, timeout at close). One position at a time, full $1,000 slot, no swap.
- Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts every 5th day; unseen 39-day slice full tape and 8 starts.
- A version counts only if it holds up unseen too: unseen net > $0 and zero unseen 8-start floor touches (contest path).

## 1. Rules in the book

| Coin | Pullback | Push | Goal | Stop | Hold | Spread RT | Source |
|---|---:|---:|---:|---:|---:|---:|---|
| AVAXUSD | 0.625% | $0.10 | +5% | -2% | 90m | 0.0348% | existing AVAX watch-row rule (c4e10e4) |
| ADAUSD | 0.625% | $1.00 | +3% | -1.5% | 90m | 0.0578% | best qualifying setting, 3055ca5 sweep |
| ZECUSD | 0.250% | $1.00 | +8% | -2% | 90m | 0.0599% | best qualifying setting, 3055ca5 sweep |

- **Tie rule:** earliest push time takes the free slot. If two coins push at the exact same time, **AVAXUSD first, then ADAUSD, then ZECUSD**. Reason: AVAX is the proven control (31/45 main passes), and ADA (14/45) has more main passes than ZEC (13/45).
- Exact same-time tie events on the main full tape (combined): 2.
  - bar 46033: AVAXUSD took it over ADAUSD.
  - bar 51861: ADAUSD took it over ZECUSD.
- A trade that arrives while a position is open is skipped. No swap.

## 2. Results — contest path

| Version | Coins | Main passes | Median days | Main floor touches | Main net $ | Main trades | Main worst balance $ | Main start min worst $ | Unseen net $ | Unseen trades | Unseen worst balance $ | Unseen 8-start passes/floor | Holds unseen? |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| Combined AVAX + ADA + ZEC (each own rule) | AVAXUSD, ADAUSD, ZECUSD | 16/45 | 26.72 | 17 | $568.16 | 202 | $766.89 | $942.80 | $313.13 | 31 | $927.68 | 4/8 / 2 | NO |
| Control: AVAX alone (own rule) | AVAXUSD | 31/45 | 76.25 | 1 | $328.91 | 33 | $997.25 | $962.99 | $100.04 | 6 | $992.77 | 0/8 / 0 | YES |
| ADA + ZEC only (no AVAX) | ADAUSD, ZECUSD | 14/45 | 29.22 | 18 | $448.17 | 196 | $712.98 | $942.80 | $206.58 | 30 | $927.68 | 0/8 / 2 | NO |

### Full-tape detail by coin

- **Combined AVAX + ADA + ZEC (each own rule)** main full tape: 202 trades, coins {'ZECUSD': 175, 'AVAXUSD': 13, 'ADAUSD': 14}, outcomes {'time': 101, 'stop': 82, 'goal': 19}, worst balance $766.89; unseen full tape: 31 trades, coins {'ADAUSD': 3, 'ZECUSD': 24, 'AVAXUSD': 4}, worst balance $927.68.
- **Control: AVAX alone (own rule)** main full tape: 33 trades, coins {'AVAXUSD': 33}, outcomes {'time': 25, 'stop': 5, 'goal': 3}, worst balance $997.25; unseen full tape: 6 trades, coins {'AVAXUSD': 6}, worst balance $992.77.
- **ADA + ZEC only (no AVAX)** main full tape: 196 trades, coins {'ZECUSD': 177, 'ADAUSD': 19}, outcomes {'time': 96, 'stop': 82, 'goal': 18}, worst balance $712.98; unseen full tape: 30 trades, coins {'ADAUSD': 3, 'ZECUSD': 27}, worst balance $927.68.

## 3. Verdict

**combined book does not beat AVAX alone.**

- Combined AVAX+ADA+ZEC: main 16/45 passes, median 26.72 days, 17 floor touches, net $568.16 on 202 trades, worst balance $766.89. Unseen: net $313.13 on 31 trades, worst balance $927.68, 8-start passes/floors 4/8 / 2.
- AVAX alone control: main 31/45, median 76.25 days, 1 floor touches, net $328.91 on 33 trades, worst balance $997.25. Unseen: net $100.04 on 6 trades, worst balance $992.77, 8-start passes/floors 0/8 / 0.
- ADA+ZEC only: main 14/45, median 29.22 days, 18 floor touches, net $448.17 on 196 trades, worst balance $712.98. Unseen: net $206.58 on 30 trades, worst balance $927.68, 8-start passes/floors 0/8 / 2.
- **Drag coin: ZECUSD.** It takes most of the combined book trades and crowds out AVAX signals; combined main passes fall from 31/45 to 16/45 and floor touches rise from 1 to 17.
- **Next change:** Drop ZECUSD from the shared book; next test AVAXUSD + ADAUSD only, or give ZECUSD its own separate book so it cannot crowd out the other rules.
- Leave-one-out check (main passes / net / trades / floor; unseen net / trades / 8-start passes / 8-start floors):
  - Drop AVAXUSD: ADAUSD, ZECUSD -> main 14/45, $448.17, 196 trades, 18 floor; unseen $206.58, 30 trades, 8-start 0/8 pass, 2 floor; holds unseen False.
  - Drop ADAUSD: AVAXUSD, ZECUSD -> main 19/45, $671.85, 197 trades, 14 floor; unseen $280.38, 29 trades, 8-start 4/8 pass, 2 floor; holds unseen False.
  - Drop ZECUSD: AVAXUSD, ADAUSD -> main 29/45, $336.73, 39 trades, 5 floor; unseen $138.44, 12 trades, 8-start 2/8 pass, 0 floor; holds unseen True.
- Plain rule for each coin:
  - AVAXUSD: Buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +5%, stop -2%, hold 90 minutes.
  - ADAUSD: Buy ADAUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $1.00 profit; goal +3%, stop -1.5%, hold 90 minutes.
  - ZECUSD: Buy ZECUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.250% from the low, then the watch row reaches a $1.00 profit; goal +8%, stop -2%, hold 90 minutes.

## 4. Controls and limits

- All runs use the real watch-row path, own per-coin spread, own dip row and own pullback; one position at a time, full $1,000 slot, no swap.
- AVAX control matches c4e10e4 exactly: 31/45, +$328.91 on 33 main trades, +$100.04 on 6 unseen trades. ADA and ZEC best settings match 3055ca5 exactly.
- Tie rule: sort by push time; exact same push time -> AVAX, ADA, ZEC. A trade arriving while a position is open is skipped.
- Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts; unseen 39-day slice full tape and 8 starts.
- A version counts only if it holds up unseen: unseen net > $0 and zero unseen 8-start floor touches (contest path).
- Unseen slice is 39 days and allows 8 starts; it is a short check. 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. All unseen trade counts are shown in the table.

Files: `sweep_out/sequence_ownrules_combined_rambo.json`, `sequence_ownrules_combined_2026_12_23.py`, this report.
