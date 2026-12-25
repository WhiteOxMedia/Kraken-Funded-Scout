# Wide watch-list hunt — every contest coin with data, hump + dip families

Run: 2026-12-21T19:31:34+00:00. Paper only. No live config change. sent:false, phone_push:false, live_config_changed:false.

Contest coin list: **54** coins from `kraken_scout/config.py`.
**Coins tested: 19** — BTCUSD, ETHUSD, ARBUSD, AVAXUSD, ADAUSD, HBARUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, ALGOUSD, SUIUSD, TAOUSD, TRXUSD, FARTCOINUSD, HYPEUSD, PENGUUSD, PUMPUSD, ZECUSD

**Coins dropped for lack of 1m/1h data: 35** — LINKUSD, BCHUSD, DOGEUSD, AAVEUSD, BNBUSD, CRVUSD, DOTUSD, FILUSD, GRASSUSD, INJUSD, KAITOUSD, LDOUSD, LTCUSD, MOODENGUSD, PNUTUSD, SUSD, TRUMPUSD, WLDUSD, APTUSD, ATOMUSD, ETCUSD, JTOUSD, JUPUSD, ONDOUSD, OPUSD, POLUSD, POPCATUSD, RENDERUSD, STXUSD, TIAUSD, WIFUSD, AIXBTUSD, ASTERUSD, VIRTUALUSD, XPLUSD

Data rule: need enough 1-minute history to build the 5m bars and 1h bars for the same tune/test windows as the eight-rule sweep (2026-01-01..2026-06-30 UTC and 2026-07-01..2026-12-16 UTC). Group A race tape (13) and cheap tape + DB 1m (6) pass. The 12 pinned-5m-only coins and the 23 coins without a full Jan1-Jun30 1m tape are dropped.

## Dropped coins and why

| Coin | Source found | Tune 1m bars | Test 1m bars | Why dropped |
|---|---|---:|---:|---|
| LINKUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| BCHUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| DOGEUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| AAVEUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| BNBUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| CRVUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| DOTUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| FILUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| GRASSUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| INJUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| KAITOUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| LDOUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| LTCUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| MOODENGUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| PNUTUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| SUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| TRUMPUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| WLDUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| APTUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| ATOMUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| ETCUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| JTOUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| JUPUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| ONDOUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| OPUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| POLUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| POPCATUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| RENDERUSD | pinned_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| STXUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| TIAUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| WIFUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| AIXBTUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| ASTERUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| VIRTUALUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |
| XPLUSD | fetched_5m_only | 0 | 0 | no full-window 1m tape for Jan 1-Jun 30 tune / Jul 1-Dec 16 test |

## Fixed family rules

- **hump (relative 5)**: 1h rise-dip-rise hump 0.9%; stop under dip low; goal 2%; rule trail 0.5%; stop dip low; hold 12h
- **dip (relative 2)**: 1h 1d up; dip 1% off prior hour high; first higher low; stop under pullback low; goal 3%; rule trail 2%; stop pullback low; hold 24h

## Knobs (same as eight-rule sweep)

- Push figure: $0.10, $0.25, $0.50, $1.00 (rule trail, console window).
- Rotation window: 60, 90, 120, 180 minutes at tune push.
- Trail: rule's own trail vs none at tune push/window.
- Confidence floor: 30%, 40%, 50% at tune push/window/trail.
- Each setting picked on tune half only; 20 day-block shuffles per variant; funded contest pair spread cost; 5% risk size; fixed goal exit.

Survivor rule: tune net > 0, test net > 0, and test net > the variant's 20-shuffle test maximum. A coin-family survives if any tested variant passes all three gates. The reported setting is the deepest knob stage with a passing variant; inside that stage, highest tune net among passing variants.

Note: the 20 day-block shuffles use a fixed seed built from the coin's contest index, its relative number and the shuffle number. The wide run uses the contest index, so its shuffle maxima can differ from the earlier narrow sweep.

## Survivors (7 of 38 coin-families)

| Coin | Family | Push | Window | Trail | Conf floor | Tune net (n) | Test net (n) | Shuffle max | Stage |
|---|---|---:|---:|---|---:|---:|---:|---:|---|
| AVAXUSD | hump | $0.10 | 90m | rule | 40% | $6.62 (4) | $69.54 (12) | $41.00 | 4_confidence |
| BTCUSD | hump | $1.00 | console | rule | off | $61.44 (33) | $113.81 (21) | $111.27 | 1_push |
| ETHUSD | dip | $0.25 | 90m | none | off | $202.11 (78) | $255.86 (71) | $213.85 | 3_trail |
| HBARUSD | dip | $0.50 | 90m | none | off | $165.05 (79) | $100.38 (35) | $34.94 | 3_trail |
| PUMPUSD | dip | $1.00 | 60m | none | 40% | $87.06 (13) | $8.47 (10) | $-2.03 | 4_confidence |
| SOLUSD | dip | $1.00 | 120m | rule | off | $295.75 (83) | $245.65 (73) | $222.41 | 3_trail |
| UNIUSD | hump | $1.00 | 180m | rule | 30% | $28.18 (13) | $115.17 (29) | $71.35 | 4_confidence |

## Failures (31 of 38 coin-families)

| Coin | Family | Tune-selected push / window / trail / conf | Tune net (n) | Test net (n) | Shuffle max | Why it died |
|---|---|---|---:|---:|---:|---|
| ADAUSD | dip | $1.00 / 180m / none / 40% | $-1.56 (13) | $-4.75 (14) | $207.42 | tune_not_positive, test_not_positive, does_not_beat_shuffle |
| ADAUSD | hump | $0.25 / 180m / rule / 40% | $-42.44 (13) | $-24.45 (25) | $91.54 | tune_not_positive, test_not_positive, does_not_beat_shuffle |
| ALGOUSD | dip | $1.00 / 120m / none / 30% | $286.33 (26) | $-102.13 (14) | $94.08 | test_not_positive, does_not_beat_shuffle |
| ALGOUSD | hump | $0.25 / 180m / none / 30% | $136.16 (31) | $-23.21 (6) | $43.05 | test_not_positive, does_not_beat_shuffle |
| ARBUSD | dip | $1.00 / 120m / rule / 40% | $-18.01 (15) | $-68.28 (7) | $33.23 | tune_not_positive, test_not_positive, does_not_beat_shuffle |
| ARBUSD | hump | $0.10 / 180m / rule / 50% | $14.45 (13) | $0.58 (1) | $26.98 | does_not_beat_shuffle |
| AVAXUSD | dip | $1.00 / 60m / rule / 30% | $-71.51 (15) | $89.50 (20) | $120.12 | tune_not_positive, does_not_beat_shuffle |
| BTCUSD | dip | $1.00 / 60m / none / 30% | $72.91 (14) | $-53.03 (14) | $105.85 | test_not_positive, does_not_beat_shuffle |
| ETHUSD | hump | $0.25 / 120m / rule / 30% | $33.55 (18) | $32.30 (5) | $45.40 | does_not_beat_shuffle |
| FARTCOINUSD | dip | $0.25 / 120m / rule / 30% | $45.28 (15) | $1.19 (11) | $102.68 | does_not_beat_shuffle |
| FARTCOINUSD | hump | $0.10 / 180m / rule / 50% | $-0.94 (10) | $-26.49 (3) | $20.97 | tune_not_positive, test_not_positive, does_not_beat_shuffle |
| HBARUSD | hump | $0.50 / 90m / none / 30% | $-16.90 (13) | $-52.90 (5) | $8.62 | tune_not_positive, test_not_positive, does_not_beat_shuffle |
| HYPEUSD | dip | $0.10 / 60m / none / 30% | $20.06 (18) | $33.87 (26) | $141.66 | does_not_beat_shuffle |
| HYPEUSD | hump | $0.10 / 180m / rule / 30% | $-15.26 (25) | $34.57 (21) | $77.25 | tune_not_positive, does_not_beat_shuffle |
| NEARUSD | dip | $1.00 / 90m / none / 30% | $16.92 (18) | $-46.07 (12) | $149.60 | test_not_positive, does_not_beat_shuffle |
| NEARUSD | hump | $0.50 / 120m / rule / 30% | $3.29 (25) | $-35.12 (28) | $48.77 | test_not_positive, does_not_beat_shuffle |
| PENGUUSD | dip | $0.25 / 60m / rule / 30% | $16.74 (18) | $-19.45 (8) | $31.05 | test_not_positive, does_not_beat_shuffle |
| PENGUUSD | hump | $1.00 / 120m / rule / 30% | $110.49 (31) | $-88.20 (13) | $1.02 | test_not_positive, does_not_beat_shuffle |
| PUMPUSD | hump | $0.10 / 60m / rule / 30% | $116.92 (46) | $46.95 (14) | $106.34 | does_not_beat_shuffle |
| SOLUSD | hump | $1.00 / 180m / rule / 30% | $7.00 (11) | $15.68 (14) | $65.47 | does_not_beat_shuffle |
| SUIUSD | dip | $0.50 / 90m / none / 40% | $-3.02 (14) | $22.39 (17) | $138.65 | tune_not_positive, does_not_beat_shuffle |
| SUIUSD | hump | $1.00 / 90m / rule / 40% | $11.35 (10) | $-19.06 (11) | $90.28 | test_not_positive, does_not_beat_shuffle |
| TAOUSD | dip | $1.00 / 60m / rule / 30% | $49.25 (18) | $-136.57 (19) | $148.07 | test_not_positive, does_not_beat_shuffle |
| TAOUSD | hump | $0.25 / 90m / rule / 30% | $5.85 (25) | $105.48 (24) | $116.41 | does_not_beat_shuffle |
| TRXUSD | dip | $0.10 / 60m / rule / 50% | $-5.35 (2) | $0.00 (0) | $0.00 | tune_not_positive, test_not_positive, does_not_beat_shuffle |
| TRXUSD | hump | $0.10 / 60m / rule / 30% | $3.44 (1) | $0.00 (0) | $0.00 | test_not_positive, does_not_beat_shuffle |
| UNIUSD | dip | $0.10 / 180m / rule / 30% | $-150.81 (22) | $199.14 (25) | $200.86 | tune_not_positive, does_not_beat_shuffle |
| XRPUSD | dip | $1.00 / 90m / none / 30% | $-0.72 (13) | $196.87 (13) | $151.84 | tune_not_positive |
| XRPUSD | hump | $0.10 / 60m / rule / 30% | $10.37 (12) | $9.18 (8) | $69.78 | does_not_beat_shuffle |
| ZECUSD | dip | $1.00 / 60m / none / 30% | $108.22 (14) | $-14.15 (22) | $144.60 | test_not_positive, does_not_beat_shuffle |
| ZECUSD | hump | $0.50 / 90m / rule / 30% | $46.41 (27) | $53.66 (37) | $148.95 | does_not_beat_shuffle |

## Limits

- Tune window is 2026-01-01..2026-06-30 UTC; test window is 2026-07-01..2026-12-16 UTC. Cheap 1m tapes have the known Aug 13-Sep 2 gap filled from prior close; race tapes are full.
- The 12 pinned-5m-only coins and 23 coins without full-window 1m tape were not tested; they are named in the dropped table.
- Paper only; the eight running family books and three running watch-path books are not changed.

