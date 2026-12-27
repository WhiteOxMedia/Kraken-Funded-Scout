# AVAX+ADA and ZEC-guarded three-coin book (Rambo)

- Created: 2026-12-23T00:51:23+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.
- Each coin keeps its own rule, own spread from `spread_table.json`, own dip low and own pullback row. Real Scout watch-row path: watch close -> row net >= push figure within the rule hold cap -> enter at push price; exits scan the next hold minutes (goal, stop, stop first on tie, timeout at close). One position at a time, full $1,000 slot, no swap.
- Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts every 5th day; unseen 39-day slice full tape and 8 starts.
- A version counts only if it holds up unseen too: unseen net > $0 and zero unseen 8-start floor touches.

## 1. Rules and guard

| Coin | Pullback | Push | Goal | Stop | Hold | Spread RT |
|---|---:|---:|---:|---:|---:|---:|
| AVAXUSD | 0.625% | $0.10 | +5% | -2% | 90m | 0.0348% |
| ADAUSD | 0.625% | $1.00 | +3% | -1.5% | 90m | 0.0578% |
| ZECUSD | 0.250% | $1.00 | +8% | -2% | 90m | 0.0599% |

- **Variant 2 guard (one change only):** ZEC may take at most one trade per calendar day. Once ZEC takes a trade that day, later ZEC entries that day are skipped. AVAX and ADA are never blocked.
- **Why this guard:** it caps ZEC for the whole day. A short 30-minute window around AVAX/ADA signals only protects a small part of the day, so ZEC can still crowd the rest of the day.
- **Tie rule:** earliest push time first; exact same push time -> AVAXUSD, then ADAUSD, then ZECUSD. A trade arriving while a position is open is skipped.

## 2. Results — contest path

| Version | Coins | Main passes | Median days | Main floor touches | Main net $ | Main trades | Main worst balance $ | Main start min worst $ | Unseen net $ | Unseen trades | Unseen worst balance $ | Unseen 8-start passes/floors | Holds unseen? |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| Control: AVAX alone (own rule) | AVAXUSD | 31/45 | 76.25 | 1 | $328.91 | 33 | $997.25 | $962.99 | $100.04 | 6 | $992.77 | 0/8 / 0 | YES |
| Variant 1: AVAX + ADA only (own rules) | AVAXUSD, ADAUSD | 29/45 | 61.25 | 5 | $336.73 | 39 | $973.33 | $942.80 | $138.44 | 12 | $991.19 | 2/8 / 0 | YES |
| Variant 2: AVAX + ADA + ZEC, ZEC max one trade per day | AVAXUSD, ADAUSD, ZECUSD | 22/45 | 33.48 | 10 | $516.02 | 99 | $946.60 | $942.80 | $166.30 | 24 | $875.01 | 1/8 / 4 | NO |

- Prior unguarded three-coin book (`d400b0b`, not rerun): 16/45, 26.72d, 17 floors, +$568.16 on 202 trades, unseen +$313.13 on 31 trades, 4/8 passes, 2 floors; failed unseen guard.

- **Control: AVAX alone (own rule)** main full tape: 33 trades, coins {'AVAXUSD': 33}, worst balance $997.25; unseen full tape: 6 trades, coins {'AVAXUSD': 6}, worst balance $992.77; ZEC blocked attempts main/unseen: 0/0.
- **Variant 1: AVAX + ADA only (own rules)** main full tape: 39 trades, coins {'AVAXUSD': 23, 'ADAUSD': 16}, worst balance $973.33; unseen full tape: 12 trades, coins {'ADAUSD': 7, 'AVAXUSD': 5}, worst balance $991.19; ZEC blocked attempts main/unseen: 0/0.
- **Variant 2: AVAX + ADA + ZEC, ZEC max one trade per day** main full tape: 99 trades, coins {'ZECUSD': 64, 'AVAXUSD': 20, 'ADAUSD': 15}, worst balance $946.60; unseen full tape: 24 trades, coins {'ADAUSD': 5, 'ZECUSD': 15, 'AVAXUSD': 4}, worst balance $875.01; ZEC blocked attempts main/unseen: 191/14.

## 3. Keeper

**Keep: Control: AVAX alone (own rule).**

- It needs 31/45 main starts, median 76.25 days, 1 floor touches, $328.91 net on 33 main trades; worst balance $997.25. Unseen: $100.04 on 6 trades, worst balance $992.77, 0/8 starts passed, 0 floor touches.
- **Plain rules (one line per coin):**
  - AVAXUSD: Buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +5%, stop -2%, hold 90 minutes.

## 4. Controls and limits

- All runs use the real watch-row path, own per-coin spread, own dip row and own pullback; one position at a time, full $1,000 slot, no swap.
- AVAX alone control matches c4e10e4/d400b0b: 31/45, +$328.91 on 33 main trades, +$100.04 on 6 unseen trades. AVAX+ADA matches the d400b0b leave-one-out read: 29/45, +$336.73 on 39 main trades, +$138.44 on 12 unseen trades, 2/8 unseen passes.
- Variant 2 changes one thing only: ZEC may take at most one trade per calendar day (its own entry day). AVAX and ADA are never blocked.
- Tie rule: earliest push time first; exact same push time -> AVAXUSD, then ADAUSD, then ZECUSD. A trade arriving while a position is open is skipped.
- Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts; unseen 39-day slice full tape and 8 starts.
- A version counts only if it holds up unseen: unseen net > $0 and zero unseen 8-start floor touches. Unseen slice is 39 days and allows 8 starts; it is a short check. 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative.

Files: `sweep_out/sequence_ownrules_guard_rambo.json`, `sequence_ownrules_guard_2026_12_23.py`, this report.
