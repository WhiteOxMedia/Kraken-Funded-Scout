# Wide watch-list hunt — every contest coin with data, hump + dip families

Run: 2026-12-21T20:16:00+00:00. Paper only. No live config change. sent:false, phone_push:false, live_config_changed:false.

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

Note: shuffle draws are fresh per run (day-block shuffles, fixed seed per variant from the sweep engine), so shuffle maxima can differ from the earlier narrow sweep.

## Survivors (1 of 4 coin-families)

| Coin | Family | Push | Window | Trail | Conf floor | Tune net (n) | Test net (n) | Shuffle max | Stage |
|---|---|---:|---:|---|---:|---:|---:|---:|---|
| PUMPUSD | dip | $1.00 | 60m | none | 40% | $87.06 (13) | $8.47 (10) | $-2.03 | 4_confidence |

## Failures (3 of 4 coin-families)

| Coin | Family | Tune-selected push / window / trail / conf | Tune net (n) | Test net (n) | Shuffle max | Why it died |
|---|---|---|---:|---:|---:|---|
| PENGUUSD | dip | $0.25 / 60m / rule / 30% | $16.74 (18) | $-19.45 (8) | $31.05 | test_not_positive, does_not_beat_shuffle |
| PENGUUSD | hump | $1.00 / 120m / rule / 30% | $110.49 (31) | $-88.20 (13) | $1.02 | test_not_positive, does_not_beat_shuffle |
| PUMPUSD | hump | $0.10 / 60m / rule / 30% | $116.92 (46) | $46.95 (14) | $106.34 | does_not_beat_shuffle |

## Limits

- Tune window is 2026-01-01..2026-06-30 UTC; test window is 2026-07-01..2026-12-16 UTC. Cheap 1m tapes have the known Aug 13-Sep 2 gap filled from prior close; race tapes are full.
- The 12 pinned-5m-only coins and 23 coins without full-window 1m tape were not tested; they are named in the dropped table.
- Paper only; the eight running family books and three running watch-path books are not changed.

