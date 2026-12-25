# Missing 11 contest coins — why their data is unusable (2026-12-25)

Paper/research audit only. No live state, live trades, or live rules touched.

The 54-coin contest audit (`sandbox/CONTEST_54_COIN_AUDIT_2026_12_25.csv`)
found **43 usable / 11 unusable**. The 11 flagged coins are:

| Stored coin | Kraken pair key | wsname | Coverage % | Real 1m bars in backfill DB | Longest gap (min) | Zero-bar hours |
|---|---|---:|---:|---:|---:|---:|
| GRASSUSD | GRASSUSD | GRASS/USD | 21.78 | 42,220 | 246 | 73 |
| KAITOUSD | KAITOUSD | KAITO/USD | 9.70 | 18,803 | 600 | 369 |
| LDOUSD | LDOUSD | LDO/USD | 22.15 | 42,942 | 182 | 33 |
| MOODENGUSD | MOODENGUSD | MOODENG/USD | 18.32 | 35,517 | 322 | 112 |
| PNUTUSD | PNUTUSD | PNUT/USD | 11.97 | 23,210 | 481 | 241 |
| SUSD | **SUSD** | **S/USD** | 18.33 | 35,539 | 263 | 45 |
| ETCUSD | **XETCZUSD** | ETC/USD | 17.61 | 34,143 | 196 | 33 |
| OPUSD | OPUSD | OP/USD | 34.00 | 65,910 | 259 | 17 |
| POPCATUSD | POPCATUSD | POPCAT/USD | 16.91 | 32,787 | 238 | 66 |
| AIXBTUSD | AIXBTUSD | AIXBT/USD | 2.26 | 4,377 | 891 | 1,313 |
| ASTERUSD | ASTERUSD | ASTER/USD | 28.22 | 54,710 | 265 | 20 |

`SUSD` in this contest list is the token **S** against USD (`wsname=S/USD`),
not a stablecoin. `ETCUSD` is stored under the contest name while Kraken's
canonical public result key is `XETCZUSD` (`altname=ETCUSD`).

## Root cause: sparse Kraken trade prints, not a failed fetch

Live checks on 2026-12-25 against Kraken public endpoints:

- All 11 pairs exist in `AssetPairs` with `status=online`.
- `OHLC?pair=<coin>&interval=1` returns **721 1-minute bars for every one**
  of the 11 pairs, with no API errors — so the fetch path works.
- The bars are mostly flat/no-trade. Nonzero-volume minutes in the latest 721
  bars were: GRASSUSD 127, KAITOUSD 15, LDOUSD 141, MOODENGUSD 88,
  PNUTUSD 126, SUSD 61, ETCUSD (`XETCZUSD`) 81, OPUSD 135, POPCATUSD 81,
  AIXBTUSD 4, ASTERUSD 115.
- The backfill work DB (`sandbox/sandbox_contest_1m_backfill_2026_12_25.db`)
  contains real trade prints for all 11, but their coverage over the full
  2026-08-13 → 2026-12-25 1-minute grid is 2.26%–34.00%, far below the
  audit's usability threshold (other usable coins are 47%+). AIXBTUSD has
  only 4,377 real 1m bars and 1,313 hours with no print at all.

These coins trade too thinly on Kraken spot for a continuous 1m tape. Dense
flat-filled bars would invent prices and volume that never traded, which would
bias contest/funded replay results. They are correctly excluded from the
54-coin contest/search tape until Kraken prints become dense enough.

## Recoverable fixes applied

1. **ETCUSD canonical key mapping:** `sandbox/backfill_contest_1m_2026_12_25.py`
   now resolves `ETCUSD -> XETCZUSD` through `WIRE_OVERRIDES` / `resolved_wire`
   before calling `/0/public/Trades`, while still storing rows under the
   contest name `ETCUSD` so the tape key stays stable. (`fetch_segment` already
   picks the single non-`last` result key, so both altname and canonical
   responses are accepted.)
2. **SUSD clarified as S/USD:** it is mapped as token S, not a stablecoin, and
   its sparse prints are a genuine liquidity property; no fetch change can
   create missing trades.
3. **No synthetic fill fix:** filling missing minutes with synthetic bars would
   be fabrication, so the remaining 10 coins stay flagged unusable with this
   documented reason rather than being forced into the search universe.

## What needs Anthony's decision

- Whether to lower the usability threshold for coins such as OPUSD (34%) and
  ASTERUSD (28%) for research only — not recommended for live/paper promotion
  without a dedicated thin-coin test.
- Whether to re-backfill these 11 later if Kraken print density increases
  (the work DB and script are ready; no live state needs to change).
