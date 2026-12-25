# FAILED IDEAS — Scout record (Round 12 reset, 2026-12-15)

This file is the record of old ideas. Nothing here is an active rule.
Every old config was backed up under `sandbox/old_config_backup/` before the
Scout was cleared. Old scripts and results stay as record only.

## Do not re-test these

- **The 19 Round-8 entry filters**: wick spike 1/2/3% with pullback 0.3/0.5/1.0%
  (9 rows), above/below 24h VWAP (2), last 4h up/down (2), higher/lower low vs
  prior 24h (2), first/second push in 6h (2), one-trade-at-a-time and
  one-trade+2h-after-loss (2), plus spread-band coin pick (counted in the 19
  filter family). All 19 failed: none reached 100 trades and none cleared the
  +$0.11 gap.
- **Round-7 shape as a standalone edge**: 168h time stop, goal 2.0 x 24h range,
  stop 1.0 x 24h range, trail 0.5% once in profit. Being the best of a grid did
  not make it an edge.
- **The cost cap**: Book H's $0.75 cost cap / goal floor of 5x round-trip cost,
  and the cost gate that skipped coins whose round trip was too wide. It was a
  filter, not a reason to trade; Book H made 0 trades.
- **Round-10 3-month winners**: the four rows that passed the n>=100, mean>0,
  both-halves bar: `A_eth_dn_3`/`5_t24h`, `B_3m_15`/`5_t24h`,
  `C_15m_25`/`2_trail1.0`, `C_15m_25`/`5_t15m`. They were luck: real pass 4
  vs shuffled 11/9/10; real positive n>=100 18 vs shuffled 29/27/26.
- **Old live rules**: Books A-H entries/exits/push thresholds/cooldowns/
  one-trade rules, the old coin list, the old flags, survival guard, streak
  protection, breakout gate, depth gate, evidence gate, and every old bar and
  threshold. All are CLOSED - OLD RULES, DO NOT RESTART.
- **Learning cherry picker v2 (blame separated, 2026-12-15)**: pick/exit labels separated; none beat same-exit all-coin baseline in tier 1 and held 10k/25k/100k. See the v2 cherry-picker section below.
- **Learning cherry picker and breakout-hold versions (2026-12-15)**: causal daily-learning picker and breakout entries tested under Scout normal exits and bot small-balance exits on the 224 unseen back-tape days. None beat the same-exit all-coin baseline in tier 1 and held 10k/25k/100k. See the cherry-picker section below.
- **Hot-coin filter versions (2026-12-15)**: 23 move/top-k/spike/win-record
  filters tested on the 224 unseen back-tape days. None beat the all-coin
  baseline in tier 1 and the other tiers. See the hot-coin section below.
- **80% clean-fill trust gate (dropped for good, 2026-12-23)**: the old
  TESTABLE rule (>=80% clean entry bars, >=80% clean exit bars, mean depth
  drag >= -0.05% per trade) is dropped. Report fill drag in dollars per trade
  and in total; do not use clean-bar share as a pass mark or veto.

- **Payer-ratio window and per-gate would-be-payer plates (2026-12-16)**:
  r did not predict the next window (mean next r 0.257 after a low-r
  window against the 0.25 bar; rank correlation 0.04; n=59) and the
  filter moved at most $0.01 median on both tapes. Removed from the
  console. Raw numbers in the section at the end of this file.

- **Live shadow `loss_wait_2h` (2026-12-16)**: 16 trades logged, 5 wins, mean -1.38 $ per trade on $1,000 = -0.138% per trade, total -22.08 $. Negative live result. Shadow left running to grow the count. Details at the end of this file.

## Every round and gate, one line each

| Idea / round | What was tested | Number | Why it failed |
|---|---|---|---|
| Grid on SOL prints (Round 1) | 15,552 set-up/exit combinations, Aug SOL prints | top passed 10/70 Aug, 10/50 Oct, 0/14 Nov; honest net -$0.46/trade | first number +$1.61 was a truncation bug; no exit fixes tape-by-tape luck |
| All-exit search (Round 2) | 1,710 exit rows, 13 coins, Funded cost | 0 of 13 coins qualified for own setting | the one positive row was calendar alignment; mean bar not met |
| Positive-row check (Round 3) | 240-row plateau, month test, coin test, contest sim | 80/240 positive, all at 168h; 0/160 at 120h; fails month test | the row did not hold up; stop knob was a cliff |
| Book B recovery (Round 5) | Book B rules on print tape, slip cushion, shape | 4 settings; back tape 0/13 fresh; no proven row | no edge; tape too short; slip cushion not enough |
| Full print grid (Round 5/6) | 15,552 rows, set-up entries, cap/exit | 0/64 family-b rows positive in Oct; 0/64 in Nov | only the tape it was fitted on; withdrawn mean |
| Round-7 shape (Round 7) | 168h, goal 2x range, stop 1x range, trail 0.5% | best-looking single shape | not standalone edge; fails out-of-sample and month tests |
| 19 entry filters (Round 8) | wick, VWAP, 4h, low, push count, risk, spread | all 19 fail; max n=81; control mean -$0.11 | filters cut sample under 100; no gain clears cost |
| Live shadow (Round 9) | `loss_wait_2h` live shadow, snapshot 2026-12-16 12:00 UTC | 16 trades, 5 wins, mean -1.38 $ = -0.138%/trade, total -22.08 $ | fails live: negative mean; only 16 trades |
| Round 10 broad search | 40 entry x 14 exit x 2 risk = 1,120 rows | 4 pass bar vs shuffled 11/9/10; 18 positive n>=100 vs 29/27/26 | expected best of many tries; verdict luck |
| 3-month winners (Round 10) | the 4 bar-passers | n 150/152/115/115; means +4.48/+3.59/+1.93/+1.42 | all inside shuffled luck; not retestable as rules |
| Old 2%/1% shape | fixed goal 2%, stop 1% | 0/184 H-style passes on all tapes; poor contest pass | small target barely covers cost; stops get hit first |
| Book H exit (Round 11/12) | -$1.50 stop, 0.30% trail, goal max(5x cost,$1), quickfail | 0 of 184 tries passed; live Book H 0 trades | rules void; 0 trades and no proof; closed |
| -3% / +12% contest (Round 12) | fresh $1,000, spread 0.08%, push, 4 tiers | 1k 5.7%, 10k 8.0%, 25k 4.0%, 100k 0% baseline; maxday1 10k 17.2%, 25k maxday2 18.6%; 100k 0% | Oct-Dec every coin fell; long-only impossible in bear months; 100k depth-capped |
| $500 stake | half size vs $1,000 on same rules | 19/184 vs 38/184 passes; 2 of 50 Sep vs 13 of 50 | half size avoids the floor but rarely reaches +12% |
| H + slip | 0.02% extra entry/exit slip | best 22/184 passes, 0/50 Sep gate on | slip kills the thin edge |
| 5-minute Jun-Nov tape | 58 tries, 30 coins | trail-only 25/58, $500 17/58 | optimistic: swap prices, 5m trail touch, fake volume split |
| December minutes | 3 days, 6 tries | 0/6 on every rule; 87/107 coin-days below depth line | too short and too thin to answer |
| Cost gate (owner's) | skip coin if round trip > stop budget | Book H skipped XPLUSD repeatedly; goal floor 5x cost | reduces trades to zero; no positive sample |
| Depth gate (owner's) | 10th percentile of prior 24h depth, 5% usable | 1m/5m tests; 100k tier limited to ~5 coins | blocks low-depth coins and caps slots; 100k cannot fill 20 slots |
| Breakout gate | learned floor from gate journal | 0.85 vetoed 2,865 rows and fired 5 | gate taught itself to admit almost nothing; no evidence it pays |
| Survival guard / streak protection | 4-loss pause, 0.9% drawdown pause | cost contest passes; removed no deathline in shipped test | pauses killed the few winners, not the loser cluster |
| Evidence gate / arming gate | evidence thresholds before firing | active config moved thresholds by hand | no gate defended itself with live numbers; all cleared |
| Book A-G paper books | A-H live paper rules | Book H 0 trades; A/C old ledgers negative/tiny | no proven edge; closed as old rules |
| $1,000-tier-only rule | one coin all-in, $0.10 push | old live paper book H 0 trades | not enough attempts; tier push differs; old thresholds cleared |
| Round 12 new-entry candidates (old run) | squeeze, VWAP, 4h pullback, narrow rise, red-vs-BTC | baseline pass rates below majority; trend-pullback best ~10-14% at 1k/10k/25k, 0 at 100k | grid too small and no majority; superseded by the full grid sweep |

## What killed the old ideas, in plain words

1. The mean-per-trade question let a wide search pick lucky rows. Shuffled
   entry times and month splits showed those rows were luck.
2. Every gate was a rule that blocked trades. Most gates left too few trades to
   prove anything, or blocked the winners with the losers.
3. The live paper books had no proven edge. Book H had 0 trades.
4. Long-only trades in a falling market (Oct-Dec 2026) cannot reach +12% in
   most attempts. The $100,000 tier is also depth-limited: five $5,000 slots
   can fill in liquid coins, not twenty.
5. Old exits, push thresholds, cooldowns, one-trade rules, coin lists and
   flags are closed. The new racer starts with no old rule as an input.

## Pattern detector and coin-history inputs (tested 2026-12-15)

Live `kraken_scout/patterns.py` and `kraken_scout/coin_history.py` were wired
into the simulator/contest scorer as standalone families and veto gates. Front
used days 0-61 (learned) and 62-91 (tune), all four tiers; days 92-122 were not
read. Back used the strict unseen 1 Jan-12 Aug window (224 days). **Nothing was
kept.** Baseline active 1k front was learned 2 wins/3 attempts, tune 0 wins/1
attempt (21 trades, 57.14% trade WR). No candidate had a tune win at any tier;
no candidate had a learned win at 100k. Back pass bar is path WR > 50% and
trade WR > 75% at 1k.

| Idea | What was tested | Number | Why it failed |
|---|---|---|---|
| Pattern hit-rate study | live detector, 15m bars, hourly sample, 4h forward, 18 types x 13 coins | hit rates 42-59%; sign flips hammer 54.5%->42.4%, at_support 53.6%->45.1%, bullish engulfing 51.7%->45.4%, morning_star 51.1%->42.5%; double_top bearish avg -0.267% learned (price rose), evening_star 46.2% learned -> 59.3% tune | near coin flip and flips between halves; bearish calls often wrong in learned; duration 1h candles, 2.4h H&S, 4h S/R, 19h double bottom |
| `pattern_setup` reversal | double_bottom + inverse_head_and_shoulders standalone | 1k L 0/0, T 0/1 (15 trades, 26.7% WR); 0 attempts at 10k/25k/100k | no learned or tune wins; tune 26.7% WR |
| `pattern_setup` candles | hammer + bullish_engulfing + morning_star standalone | 0 attempts and 0 trades at all four tiers, both halves | no contest paths |
| `pattern_setup` trend | uptrend standalone | 0 attempts and 0 trades at all four tiers, both halves | no contest paths |
| `pattern_setup` support | at_support standalone, leader ZECUSD | 1k L 1/1 (54 trades, 79.6% WR), T 0/1 (34 trades, 64.7%); 10k T 0/1; back 1k 0 wins/295 paths, 10,779 trades, 59.41% WR | tune 0 wins and back below 75% trade WR / 50% path WR |
| `pattern_setup` overall_bias | overall_bias_bullish standalone | 0 attempts and 0 trades at all four tiers, both halves | no contest paths |
| `pattern_setup` all_bullish | all bullish types together | 1k T 0/1 (29 trades, 37.9% WR); 10k T 0/1 (40 trades, 32.5%); learned 0/0; 25k/100k 0 | no wins; tune WR 32-38% |
| `pattern_setup` high_conf60 | all bullish types with confidence >=60 | 0 attempts and 0 trades at all four tiers, both halves | no contest paths |
| `history_setup` move | own 24m/2.5% move standalone | 1k L 0/1 (127 trades, 72.4% WR); 10k L 0/2 (130 trades, 73.9%); tune 0/0 | no wins; below 75% trade WR |
| `history_setup` size | own 1h move >= 1.5 x usual 1h move | 1k L 0/1 (178 trades, 73.6%); 10k T 0/1 (88 trades, 72.7%); 0 wins | no wins; below 75% trade WR |
| `history_setup` hour | positive hour bias + 4h up | 1k L 1/10 (218 trades, 60.6%), T 0/1 (51 trades, 68.6%); 10k L 0/2 (249, 77.1%), T 0/3 (160, 71.3%); 25k L 0/1 (268, 80.2%); back 1k 5 wins/1937 paths, 89,571 trades, 61.04% WR, path WR 0.26%; back 10k/25k/100k 0 wins | tune 0 wins all tiers and back 1k far below bar |
| `history_setup` spread | low spread (learned median cut) + 4h up | 0 attempts and 0 trades at all four tiers, both halves | no contest paths |
| `history_setup` capacity | capacity >= $1,000, 2+ days, + 4h up | 1k T 0/1 (38 trades, 47.4%); 10k T 0/1 (20 trades, 50.0%); 0 wins | no wins; tune WR ~50% |
| `history_setup` combo | own move + hour + spread + capacity | 1k T 0/1 (45 trades, 48.9%); 0 wins all tiers | no wins; tune WR 48.9% |
| `pattern_bearish_veto` | block entries while bearish pattern active | 0 attempts and 0 trades at all four tiers, both halves | veto blocked every active entry |
| `pattern_bullish_required` | only enter while bullish pattern active | 1k L 0/3 (346 trades, 71.7%), T 0/1 (17, 52.9%); 10k L 1/5 (435, 81.6%), T 0/1 (32, 65.6%); 25k L 1/3 (600, 88.3%), T 0/0; no tune wins; back 1k 153 wins/1517 paths, 46,765 trades, 64.57% WR, path WR 10.09%; back 10k 80.19% WR, 25k 87.86% WR / 48.51% path WR, 100k 0 paths | front tune 0 wins; back 1k misses 75% trade WR and 50% path WR |
| `history_hour_veto` | block when hour bias <= 0 | 1k L 0/0, T 0/2 (19 trades, 36.8%); 10k L 0/4, T 0/1 (7 trades, 14.3%); 25k L 1/2, T 0/0; no wins | blocks active winners; tune 0 wins and WR 14-37% |
| `history_hour_up_veto` | block when hour-up rate < 0.5 | 1k L 1/7 (272 trades, 65.4%), T 0/1 (21, 52.4%); all other tiers 0 attempts | tune 0 wins all tiers |
| `history_spread_veto` | block when spread > learned median cut | 1k L 1/4 (58 trades, 70.7%), T 0/0; 10k/25k/100k 0 attempts | no tune wins; cuts sample too far |
| `history_usual_low_veto` | block when usual 4h move < learned cut | 1k L 0/6 (380 trades, 68.2%), T 0/2 (38 trades, 52.6% WR); 10k L 1/8, T 0/2 (35 trades, 68.6% WR); 25k L 1/7, T 0/0; 100k 0/0 | tune 0 wins all tiers |
| `history_move_veto` | block when own past 4h move <= 0; best front rank | 1k L 1/4 (165 trades, 73.9%), T 0/1 (22 trades, 59.1%); 10k L 1/2 (206, 85.9%), T 0/0; 25k L 1/6 (441, 89.6%), T 0/0; 100k 0/0; back 1k 145 wins/1768 paths, 42,850 trades, 62.43% WR, path WR 8.20%; back 10k 194 wins/1691 paths, 78.80% WR, path 11.47%; back 25k 145/278 paths, 87.40% WR, 52.16% path WR; back 100k 0 paths | front both-halves fail (tune 0 wins); back 1k misses 75% trade WR and 50% path WR |
| `history_capacity_veto` | require live capacity gate / response_gate at tier slot | 1k L 0/5 (308 trades, 68.2%), T 0/2 (38, 52.6%); 10k/25k/100k 0 attempts | no wins; tune 0 wins |
| `history_combo_veto` | require hour + spread + usual size + own move + capacity together | 0 attempts and 0 trades at all four tiers, both halves | veto too strict; blocked all entries |

Hit-rate conclusion: the pattern detector did not predict direction reliably.
Every pattern type sat near 50% and most flipped between learned and tune
(hammer 54.5%->42.4%, at_support 53.6%->45.1%, bullish engulfing 51.7%->45.4%, morning_star 51.1%->42.5%), while several bearish types pointed the wrong way in learned (double_top hit 46.5%, avg -0.267%; evening_star 46.2%, avg -0.188%; head_and_shoulders 48.6%, avg -0.169%). Coin-history features were the same: hour_bias_pos 51.4%->46.8%, hour_up_low 53.4%->46.2%, own_move_4h_up 50.9%->44.4%, capacity_pass 48.5%->48.3%, spread_low 49.1%->48.1%, combo_long 50.9%->49.2%; average moves after were only 0.03-0.18%, often below round-trip cost. Full tables are in `sandbox/pattern_hit_rows.csv`, `sandbox/history_hit_rows.csv`, `sandbox/pattern_hit_table.json`, `sandbox/history_hit_table.json`, and `sandbox/PATTERN_HISTORY_REPORT.md`. Do not retest these pattern or coin-history families/vetoes.

## Hot-coin filters (tested 2026-12-15)

owner asked whether the Scout should take only "hot coins" instead of every
coin's push. 24 versions (1 all-coin baseline + 23 filters) were scored by
`sandbox/race_hot_coin.py` on the strict unseen back tape (2026-01-01..2026-08-12,
224 start days, all four tiers; front days 92-122 were not read). Every version
kept the same active exits, stops, costs and tiers; only the coin pushes were
filtered. Every hot-coin rule uses data known at the push bar only: closes up
to bar t-1 for move/spike/top-k, and trades closed at or before t-1 for the
win-record versions. **Nothing was kept.** The current all-coin flow stays
active and no live setting was changed.

Baseline tier 1: 748 wins / 2,960 paths (25.27% path win rate), median 11.15
days to +12%, 124,087 trades, 70.74% trade win rate. No version had more than
748 tier-1 wins. Best tier-1 win counts: move_15_pos 652, move_120_pos 637,
winrec_last10_50 632, move_60_pos 627, top3_move_60 625, move_5_pos 624,
winrec_last5_50 605. move_15_pos had a higher tier-1 path win rate (32.88%)
and faster median (3.77 days), but fewer total wins and it lost on 10k
(444 vs 597 wins) and 25k (124 vs 223). Spike versions almost always failed
(0-41 tier-1 wins). Win-record versions kept 4,718-7,307 of 8,220 tier-1
entries and scored 392-632 wins. Baseline other tiers: 10k 597 wins, 25k 223,
100k 0; no version beat tier 1 first and then the other tiers. Full table:
`sandbox/HOT_COIN_RESULTS.md` and `sandbox/hot_coin_score.json`.

## Learning cherry picker (tested 2026-12-15)

owner asked for a self-learning cherry picker that picks coins at the push bar, improves daily from its own closed trades only, aims at breakouts, and is tested under the Scout normal exits and the bot small-balance exits. Versions were scored by `sandbox/race_cherry_picker.py` on the strict unseen back tape (2026-01-01..2026-08-12, 224 start days, all four tiers; front days 92-122 not read). **Nothing was kept.** The current all-coin flow stays active and no live setting was changed.

| version | exit set | tier-1 wins / paths | path WR | median days | 10k wins | 25k wins | 100k wins | vs same-exit baseline |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **baseline_higher_high_hold (baseline)** | higher_high_hold | 268 / 1370 | 0.1956 | 25.70 | 66 | 42 | 0 | — |
| **baseline_normal (baseline)** | normal | 748 / 2960 | 0.2527 | 11.15 | 597 | 223 | 0 | — |
| **baseline_small (baseline)** | small | 1141 / 8814 | 0.1295 | 4.63 | 529 | 334 | 1 | — |
| breakout_hold_higher_high_hold | higher_high_hold | 0 / 1 | 0.0000 | n/a | 0 | 0 | 0 | no tier-1 win beat; collapse at 10k/25k |
| cherry_learn_move_normal | normal | 213 / 628 | 0.3392 | 36.63 | 36 | 0 | 0 | no tier-1 win beat; collapse at 10k/25k |
| cherry_breakout_30_normal | normal | 207 / 470 | 0.4404 | 64.70 | 36 | 0 | 0 | no tier-1 win beat; collapse at 10k/25k |
| cherry_breakout_60_normal | normal | 0 / 114 | 0.0000 | n/a | 0 | 0 | 0 | no tier-1 win beat; collapse at 10k/25k |
| cherry_learn_move_small | small | 275 / 3865 | 0.0712 | 26.04 | 169 | 44 | 0 | no tier-1 win beat; collapse at 10k/25k/100k |
| cherry_breakout_60_small | small | 47 / 510 | 0.0922 | 65.36 | 8 | 0 | 0 | no tier-1 win beat; collapse at 10k/25k/100k |
| cherry_breakout_30_small | small | 4 / 1165 | 0.0034 | 29.78 | 0 | 0 | 0 | no tier-1 win beat; collapse at 10k/25k/100k |

The daily learner was causal: at each UTC day start it read only its own picked trades whose exit bar was strictly before that day start, raised per-coin and global feature thresholds on losing records, cooldown-dropped coins/rule, and eased thresholds on winning breakout picks. Full table: `sandbox/CHERRY_PICKER_RESULTS.md` and `sandbox/cherry_picker_score.json`.

## Learning cherry picker v2 (blame separated, tested 2026-12-15)

owner separated pick blame from exit blame and asked for dual-side learning plus gap checks. Every picked entry got an exit-free pick label (+1%/+2%/+4% before -3% in 120 min) and an exit capture label (net kept / best 120-min gain). Version results are on the strict unseen back tape (2026-01-01..2026-08-12, 224 start days, all four tiers). **Nothing was kept.** Current flow stays active; live settings were not changed.

| version | exit set | tier-1 wins/paths | path WR | median days | RR/RW/WR/WW (+1%) | vs baseline |
|---|---|---:|---:|---:|---|---|
| **baseline_normal_v2 (baseline)** | normal | 748/2959 | 0.2528 | 11.15 | 120/3833/1109/1509 | — |
| **baseline_small_v2 (baseline)** | small | 1141/8810 | 0.1295 | 4.63 | 1077/2876/432/2186 | — |
| blame_learn_move_normal | normal | 341/857 | 0.3979 | 42.37 | 188/774/89/463 | no tier-1 win beat |
| blame_learn_move_small | small | 550/5802 | 0.0948 | 5.82 | 214/844/115/511 | no tier-1 win beat |
| blame_breakout_30_normal | normal | 121/294 | 0.4116 | 62.15 | 80/285/47/219 | no tier-1 win beat |
| blame_breakout_60_normal | normal | 0/538 | 0.0000 | n/a | 23/93/19/87 | no tier-1 win beat |
| blame_breakout_30_small | small | 126/1888 | 0.0667 | 58.42 | 76/246/44/190 | no tier-1 win beat |
| blame_breakout_60_small | small | 0/421 | 0.0000 | n/a | 24/84/10/89 | no tier-1 win beat |

Merge check: duplicate rows = 0; missing versions = none. Full table and gap checks: `sandbox/CHERRY_PICKER_V2_RESULTS.md` and `sandbox/cherry_picker_v2_score.json`.

## Payer-ratio window and per-gate plates (tested 2026-12-16)

Both console plates were tested read-only on the worker-a records and both racer tapes, then removed from the console. Nothing reads them and they do not stay on screen as if they meant something.

### 1. Window payer ratio r = would-be payers / burials

- Source: `worker-a_scout_records/telemetry.jsonl`, 184 `auto_adjust` events. Deduped to the MAX-B snapshot per 4-hour rotation window: 80 usable windows (B > 0), 1,999 burials, 689 would-be payers, overall r 0.345. Usable dates: Sep 28-29 and Nov 24-Dec 15; no usable rows Oct 1-Nov 23.
- Consecutive 4-hour pairs (exact): n = 59. Pearson 0.26 (p 0.04). Spearman rank 0.04 (p 0.75).
- After a low-r window (r < 0.25): 35 pairs, mean next r 0.257 (median 0.175).
- After a high-r window (r >= 0.25): 24 pairs, mean next r 0.322 (median 0.200).
- Gap 0.065 (t 0.73, p 0.47). Next window low after low: 22/35 (63%) vs after high 13/24 (54%), chi-square p 0.78.
- All observed consecutive rows including gaps: n = 79, Pearson 0.19, Spearman 0.00; low mean 0.277 vs high mean 0.329; next low 30/48 vs 18/31.
- Result: a low-r window does not predict the next window. The one deciding number: mean next-window r after a low-r window = 0.257, still above the 0.25 bar.

### 2. Per-gate would-be-payer share

Gates with 30+ burials (P/B, share, 95% CI): climb-er 21/46 45.7% (32.2-59.8); knife 63/153 41.2% (33.7-49.1); climb-floor 70/185 37.8% (31.2-45.0); negative-expectancy-advisory 156/438 35.6% (31.3-40.2); deep-contranote 81/229 35.4% (29.5-41.8); stale-move 29/84 34.5% (25.2-45.2); tide-out 57/177 32.2% (25.8-39.4); climb-clearance 90/290 31.0% (26.0-36.6); worth-floor 94/311 30.2% (25.4-35.5).

Too few to judge (B < 30): deep-veto 5/21 23.8%; blowoff-yesterday 8/18 44.4%; too-thin 2/16 12.5%; sure-thing-deep-veto 5/10 50.0%; deep-direction 3/8 37.5%; quality-floor 4/8 50.0%; rcl-drift-reentry 1/2 50.0%; downward-trend 0/1 0%; fail-closed 0/1 0%; climb-out 0/1 0%. Per-window share ranges 0-100% for most large gates.

### 3. Backtest on both tapes

- The record r series has no overlap with the back tape and only Nov 24-Dec 13 overlap with the front tape. r was rebuilt on each tape from the fixed BTC gate: thrust 24m >= +2.5% on all 13 coins, BTCUSD 15m close > EMA20 and EMA rising on closed bars; gate refusals are burials; would-have-paid = reached +1.5% within 7 hours; r per 4h window.
- Rule: skip buys in a window when the prior window r < 0.25 (B >= 5). Two timings: next-window (literal; uses the 7h forward pricing, so it peeks ahead) and causal (use the window after its 7h pricing is complete). Thresholds tested: 0.15, 0.25, 0.35, 0.50.
- Execution: entry at next-minute open; exit goal +0.5%, stop -0.75%, hold 180 min; one slot, 99% of balance, target +12%, floor -3%; costs from spread_table.json. Front tape 123 start days; back tape 224 unseen start days. Tape r averages about 0.70; only about 17% of tape windows are below 0.25 (live record: 59% below 0.25).

| tape | start | rule | median final | runs above start | trades | worst balance |
|---|---:|---|---:|---:|---:|---:|
| front | $100 | no filter | $112.03 | 71/123 | 8,434 | $95.60 |
| front | $100 | r < 0.25 next-window | $112.03 | 71/123 | 8,357 | $95.60 |
| front | $100 | r < 0.25 causal | $112.03 | 71/123 | 8,545 | $95.60 |
| front | $130 | no filter | $145.64 | 71/123 | 8,434 | $124.28 |
| front | $130 | r < 0.25 next-window | $145.64 | 71/123 | 8,357 | $124.28 |
| front | $130 | r < 0.25 causal | $145.64 | 71/123 | 8,545 | $124.28 |
| back | $100 | no filter | $96.81 | 53/224 | 21,044 | $92.98 |
| back | $100 | r < 0.25 next-window | $96.81 | 43/224 | 23,946 | $92.98 |
| back | $100 | r < 0.25 causal | $96.82 | 59/224 | 20,098 | $92.98 |
| back | $130 | no filter | $125.85 | 53/224 | 21,044 | $120.87 |
| back | $130 | r < 0.25 next-window | $125.86 | 43/224 | 23,946 | $120.87 |
| back | $130 | r < 0.25 causal | $125.86 | 59/224 | 20,098 | $120.87 |

- Median final changed by at most $0.01 on both tapes at both sizes. Mean final moved from -$0.89 to +$0.54 per account with no gain on the front tape. No threshold lifted the median on either tape.
- Verdict: the payer ratio predicts nothing and moves no money. Removed from the console on 2026-12-16. Do not rebuild these plates or this filter.

## Live shadow failure — loss_wait_2h (2026-12-16)

- Rule: Round-7 shape (168h, goal 2.0x r24, stop 1.0x r24, trail 0.5% in profit), one trade at a time + wait 2h after a loss, Funded 0.08% round trip, $1,000 stake.
- Source: `sandbox/shadow.csv`, `sandbox/SHADOW_STATUS.md`. Snapshot 2026-12-16 12:00 UTC.
- Trades logged: 16, all closed; wins 5 (31.2%), losses 11.
- Mean per-trade return: -0.138% (-1.38 $ on $1,000). Total: -22.08 $
- Verdict: the registered `loss_wait_2h` row fails on live unseen data. Mean is negative and the sample is below 100 trades. Shadow was left running so the count grows; do not judge it before 100 trades and a positive mean.

## Anthony's 4/8/16 wick rule — failed test (2026-12-23)

- Rule: 4-over-8-over-16 crossover warning, pullback to the 8, bullish close at the 8, buy the break of that candle's high, stop at the 16, exit on a close below the 16; tested on 15m SMA on ZECUSD fresh split and 13 coins whole year.
- Result: best ZEC setting 15m SMA lost to the keeper on the test half (0/8 passes, -$153.21 on 65 trades vs keeper 3/8, +$598.17 on 276 trades). One stop-variant round: stop at the 8 was best, whole year 36/72 passes and +$1,518.43 vs keeper 35/72 and +$1,684.86, but test half 0/8, -$122.85.
- Verdict: failure record. Stop choice does not fix the entry; the entry fails (25% win rate, 0/8 test half for every stop choice). Do not rebuild this rule without a new entry.
- Reports: `sequence_2026_12_21/SEQUENCE_ANTHONY_WICK_RULE_2026_12_23.md`, `sequence_2026_12_21/SEQUENCE_ANTHONY_WICK_STOPS_2026_12_23.md`.

## Anthony's resistance-flip rule — failed test (2026-12-23)

- Rule: 15m resistance flip on ZECUSD (level = swing high touched twice within 0.2% in the last 200 candles; flip = close 0.1% above; retest from above holds; buy the break of the retest candle's high; stop 0.3% under the level). Tested exit was a close back below the level; exit-variant round tested target +1.5%, target +3.0%, a 1.0% rising trail from +1.0% up, and half at +1.5% plus trail.
- Result: tested exit lost at every time frame; best time frame 15m whole year 0/72, -$1,365.61 vs keeper 35/72, +$1,684.86. Best exit was target +3.0%: tune 3/12 +$17.09, test 1/8 +$84.67, whole year 15/72, +$241.98, 53 floor touches, worst $791.97 on 596 trades (keeper 35/72, +$1,684.86). No exit beat the keeper on tune, test or whole year. Target +1.5%: whole 11/72 +$223.81; trail 6/72 -$322.34; split 8/72 -$286.87.
- Edge-only note: target +3.0% beat its coin keeper row on 5 of 13 coins; TRXUSD best at 26/72, +$356.47, 13 floor touches, 146 trades vs its keeper row 0/72, -$44.89. Recorded under TRXUSD in `sandbox/coin_prediction_models.json` as `edge_only_note`, not an active rule.
- Verdict: failure record. Do not run as an active rule.
- Reports: `sequence_2026_12_21/SEQUENCE_ANTHONY_RESISTANCE_FLIP_2026_12_23.md`, `sequence_2026_12_21/SEQUENCE_ANTHONY_RESISTANCE_EXITS_2026_12_23.md`.

## Anthony's top-down daily-bias John Wick rule — failed test (2026-12-23)

- Rule: 5m John Wick 3x lower wick (body <= 35% of range, lower wick >= 3x body, low of a falling 5-candle stretch, close above that low); buy break of the John Wick high; stop 0.1% under its low; target IB mid (9:30-10:30 ET high/low midpoint); daily 50-day average bias; skip when target distance > daily ATR(14). Filter/entry variant round tested daily 50-day, daily 20-day, 5m 200-candle average, no filter; then break volume > 1.5x last-20 average, John Wick within 0.3% of a 2-touch level, and break within 3 candles.
- Result: no row beat the keeper on tune, test or whole year. Best row stayed daily 50-day + John Wick 3x + IB mid: tune 0/12, +$85.22 (keeper 5/12, +$89.63); test 0/8 with 0 trades because ZEC stayed below its 50-day average all test half (keeper 3/8, +$598.17); whole year 5/72, -$59.83, 50 floor touches, worst $798.80 on 222 trades (keeper 35/72, +$1,684.86).
- Filter round: daily 20-day whole 11/72, -$116.61 (closest on whole passes, 24 short; test 10 trades, -$44.23); 5m 200-candle average was the only row over 31.5% wins (43.5% on 85 trades) but was under its own 47.3% break-even, 0/72, -$35.30, test 13 trades -$30.65; no filter whole 9/72, -$222.72, test 65 trades -$197.78. Extra rows on daily50 all scored 0/72 and lowered tune net. Do not test the 200 average further.
- Edge-only notes kept: UNIUSD 44/72 +$132.55, TAOUSD 17/72 -$0.52, TRXUSD 0/72 -$11.74 vs their coin keeper rows; recorded in `sandbox/coin_prediction_models.json` as `edge_only_note`, not active rules.
- Verdict: failure record. Do not run as an active rule and do not test the 200 average further.
- Reports: `sequence_2026_12_21/SEQUENCE_ANTHONY_TOPDOWN_JOHNWICK_2026_12_23.md`, `sequence_2026_12_21/SEQUENCE_ANTHONY_TOPDOWN_VARIANTS_2026_12_23.md`.

## Anthony's volume POC pullback — failed test (2026-12-23)

- Rule: 5m bars; higher low then higher high at least 0.5% above the previous swing high; 40-bin volume profile from higher-low low to higher-high high with volume at each bar close; POC = heaviest bin; buy on first 5m close above the POC bin after a touch; stop 0.3% under POC bin low; target recent high; exit on close under POC bin low; no fixed time target. Tune 2026-09-21..2026-11-15; test 2026-11-16..2026-12-23; whole year 2026-01-01..2026-12-23.
- Result: ZEC tune 0/12 passes, -$340.73 on 163 trades, 27.6% wins, 11 floor touches; test 0/8, -$130.72 on 123 trades, 37.4% wins, 7 floor touches; whole year 0/72, -$1,472.18, 33.2% wins, average win $4.88 vs average loss $4.68, 70 floor touches, worst start-day balance $944.21 (full walk -$473.94). Keeper on same whole tape: 36/72 passes, median 17.76 days, +$939.22 on 1,078 trades, 45.8% wins, 36 floor touches. 13-coin one-position basket: 0/72, -$6,470.80, 5,697 trades, 31.8% wins, 72 floor touches; best single coin TRXUSD +$9.22 but 0/72 passes.
- Verdict: failure record. Dropped per Anthony. Do not rebuild without a new entry and exit design.
- Report: `sequence_2026_12_21/SEQUENCE_POC_DEMAND_RAMBO_REPORT.md` (POC idea) and `sequence_2026_12_21/SEQUENCE_DEMAND_VARIANTS_RAMBO_REPORT.md` (demand-zone exit variants).

## Anthony's Initial Balance rule — failed test (2026-12-23)

- Rule: 9:30-10:30 New York time IB high/low/mid on 1m and 5m candles; breakdown close below IB low after 10:30 ET; running out of steam = two candles with no new low below the leg low and one lower wick >= 0.5x body; back to value close above IB low; retest low within 0.1% of IB low and close above it; buy break of retest high; stop 0.1% under lowest low of breakdown leg; target IB mid or 1:2 reward; skip day if IB wider than 20-day average daily range; no shorts. Fresh 2026-09-21 to 2026-12-23 (19 starts) and whole year 2026-01-01 to 2026-12-23 (72 starts); contest +12% on $1,000 before $970, full slot, spread and depth; keeper on the same tape.
- Result: no row beat the keeper on ZEC or ETH. ZEC fresh best row 1m IB mid: 0/19 passes, +$59.75, 18 setup days, 11 trades, 72.7% wins, 0 floor touches; keeper 5/19, +$687.80, 376 trades, 14 floor touches. ZEC whole best row 1m IB mid: 0/72, +$77.49, 32 setup days, 17 trades, 70.6% wins; keeper 35/72, +$1,684.86, 1,236 trades. ETH fresh best 0/19 +$63.71 vs keeper 12/19 +$140.74; whole 0/72 +$21.41 vs keeper 61/72 +$453.78.
- Fault: the 5m IB mid target was too close (average 0.36-0.69R; 80-100% of trades below 1R). The 1m IB mid was better sized (0.96-1.69R) but the entry was too thin: ZEC whole 247 breakdown days -> 32 setup days -> 17 entries, against keeper 1,236 trades. The 1:2 reward set R to 2.00 but the win rate fell below break-even (ZEC whole 1m 38.9% vs 53.1%; 5m 34.6% vs 53.6%).
- Exception kept as edge-only note: BTCUSD whole 5m 1:2 got 8/72 passes, +$101.44, 59 setup days, 42 trades, 40.5% wins, 8 floor touches, worst $998.93; BTC keeper 0/72, -$30.18, 51 trades, 27 floor touches. Recorded under BTCUSD in `sandbox/coin_prediction_models.json` as `edge_only_note`, not active. Do not loosen the steam filter yet.
- Verdict: failure record overall. Do not loosen the steam filter yet.
- Report: `sequence_2026_12_21/SEQUENCE_ANTHONY_INITIAL_BALANCE_2026_12_23.md`.
## Anthony's demand-zone entry — dropped (2026-12-23)

- Entry: 5m bars; 2-bar swing fractal; move up at least 3 candles and at least 1% breaking the previous swing high; zone = last bearish candle at or before the swing low (20-bar search); first return must take at least as many candles as the move; confirmation = zone touch plus close above zone high with lower wick at least half body (green), or green engulfing candle; entry on confirmation close; stop 0.3% under zone low. Exit variant round tested six exits: 1.5R target, 2R target, half at 1R plus trail, no target plus move-to-entry and zone-close exit, row 3 plus skip stop distance > 0.6%, and row 6 daily 50-day filter on the best exit.
- Result: best exit for the entry was **row 2 target 2R**: whole year **11/72 passes, net -$1,040.86, 1,009 trades, 31.4% wins, average win $23.82, average loss -$12.42, payoff 1.92, 59 floor touches**. It still loses to the keeper's **36/72 passes and +$939.22**. No exit row had a tune-half pass; row 4's whole-year +$2,216.31 came from 1 win in 109 trades and row 4 lost on tune and test. Row 6 on all 13 coins: 0/72 combined, net -$317.40.
- Edge-only notes: SUIUSD (row 6 whole year 0/72, +$3.17, 50 trades, 52.0% wins, 28 floor touches), TRXUSD (0/72, +$85.85, 67 trades, 56.7% wins, 16 floor touches) and XRPUSD (0/72, +$16.18, 69 trades, 56.5% wins, 7 floor touches) are kept **only** as `edge_only_note` entries under those coins in `sandbox/coin_prediction_models.json`; they are not active rules.
- Verdict: the demand-zone entry is dropped per Anthony. Do not rebuild it. Keep the three coin notes as edge-only model entries only.
- Reports: `sequence_2026_12_21/SEQUENCE_POC_DEMAND_RAMBO_REPORT.md` and `sequence_2026_12_21/SEQUENCE_DEMAND_VARIANTS_RAMBO_REPORT.md`.

## Anthony's row 1 coin sets and daily floor guard — failed test (2026-12-23)

- Row 1 entries (keeper fast, resistance flip 15m, John Wick daily 50-day filter, Initial Balance 1m) with shared exit goal +1.5%, stop -1.0%, hold 180m; one shared $1,000 slot across each coin set, one position at a time, own spread and depth; keeper on the same set uses the same shared-book sequencing.
- Coin sets: 1 = ADAUSD, BTCUSD, UNIUSD; 2 = ADAUSD, BTCUSD, UNIUSD, ZECUSD; 3 = all 13 coins. Tune 56d (12 starts), test 37.0625d (8 starts), whole year 356.0625d (72 starts). Best set picked on tune: Set 2 (tune 1/12, -$35.42; test 3/8, +$312.98; whole year 18/72, +$1,115.07, 54 floor touches vs keeper 21/72, +$1,090.66, 51 floor touches). Set 3 whole year 16/72, +$970.05, 56 floor touches vs keeper 21/72, +$1,358.10, 51 floor touches.
- Floor guard on the best set: stop opening new trades for the rest of the UTC day once day equity falls 1.5% below the day-start balance (open worst marks and realised closes; open trade runs to shared exit). Set 2 + guard: tune 2/12, +$12.19, 7 floor touches vs keeper 2/12, 9 floor touches; test 0/8, -$199.31, 7 floor touches vs keeper 3/8, 5 floor touches; whole year 13/72, +$931.56, 57 floor touches vs keeper 21/72, 51 floor touches. No coin set plus the guard beats the keeper on passes and floor touches at the same time in any segment.
- Set 1 (ADAUSD, BTCUSD, UNIUSD) is the only set that beats the keeper on both on the whole year: row 1 16/72 passes, +$115.06, 54 floor touches, worst $680.64 vs keeper 3/72 passes, -$11.74, 65 floor touches, worst $809.74. It does not hold on tune (0/12 vs keeper 1/12, 8 vs 10 floor touches) or test (3/8 vs keeper 0/8, 4 vs 4 floor touches); keep it noted only, not an active rule.
- Verdict: failure record for the guard and all-set live use; record Set 1 as the only set that beats the keeper on both on the whole year, paper-only and not active.
- Report: `sequence_2026_12_21/SEQUENCE_ANTHONY_ROW1_SETS_GUARD_2026_12_23.md`.
## Anthony's trendline + stochastic exit — failed test, near-miss retest later (2026-12-23)

- Rule: 5m bars; Slow Stochastic 14 length, 3 for %K, 3 for %D, oversold 20, overbought 80; uptrend line through two or more swing lows with the most touches, 0.2% zone; long only. Exit test started from the keeper's own ZEC entries (+2.5% over 24 minutes, $0.10 push, buy at push price) and changed only the exit: 1 keeper exit (+1.5% goal, -1.0% stop, 180m hold), 2 sell on %K > 80 crossing below %D, 3 sell on 5m close below the uptrend line, 4 whichever of 2 or 3 first, 5 row 4 plus -1.0% stop and 180m cap.
- Result: **no row beat the keeper on both halves**, so it does not go live. Best near-miss was **row 3 (5m close below uptrend line)**: tune **3/12, +$125.83** against keeper 5/12, +$102.62; test **3/8, +$224.93** against keeper 2/8, +$169.95; whole year **16/72, +$971.56** against keeper 36/72, +$939.22. Keeper row 1: tune 5/12 +$102.62, test 2/8 +$169.95, whole 36/72 +$939.22. Rows 2/4/5 did not beat the keeper on either half.
- Part B entry (zone touch, %K under 20, %K cross above %D, buy break of cross candle high, stop 0.3% under swing low, target 2R) also failed: tune 0/12 -$156.22, test 1/8 -$145.70, whole 6/72 -$482.77 against keeper 36/72 +$939.22.
- Verdict: stochastic exit check does not go live. Keep row 3 as a **"retest with more live data" near-miss**, because it beat the keeper on test and came close on tune and whole-year net. Do not run it live yet.
- Report: `sequence_2026_12_21/SEQUENCE_TRENDLINE_STOCH_RAMBO_REPORT.md`.

## Ring-fence climb rows — failed test (2026-12-23)

- Rule: combo row 1 (keeper fast, resistance flip 15m, John Wick daily 50-day filter, Initial Balance 1m; shared exit +1.5%/-1.0%/180m) on ZEC/BTC/UNI whole year, 72 starts, same tier money model. Each row ring-fenced the $1,000 $100,000 challenge fee instead of letting restarts eat it. Row 1 ring-fence at $10,000 and climb directly to $100,000; row 2 ring-fence at $25,000 then climb to $100,000; row 3 row 2 with $2,000 fenced for one $1,000 retry at $100,000; row 4 row 1 with a rolling 4/20 $10,000 contest-pass gate before starting $100,000. Baseline row 5 stayed at $10,000 (prior baseline).
- Result: **no ring-fence row got a $100,000 paycheck (0/72 starts each).** Starts reaching the $100,000 challenge: row 1 42/72, row 2 36/72, row 3 36/72, row 4 22/72; every $100,000 contest failed, and row 3's retries failed too. Net cash and fees: row 1 -$37,950 on $112,590 fees (-0.3371 per fee $); row 2 -$165,160 on $393,400 (-0.4198); row 3 -$201,160 on $429,400 (-0.4685); row 4 +$13,940 on $94,300 (0.1478). Best ring-fence row was row 4. Stay-at-$10,000 baseline made $130,380 net ($123,720 at the $10,000 rung and $6,660 at $1,000) on $137,460 fees (0.9485 per fee $). No ring-fence row beat staying at $10,000.
- Report: `sequence_2026_12_21/SEQUENCE_TIER_LADDER_RINGFENCE_RAMBO_REPORT.md`.

## Six parked ideas at the big tiers — failed test (2026-12-23)

- Rule: six parked $1,000-tier ideas run at $10,000, $25,000 and $100,000 on the whole-year ZEC tape (old tape joined to the fresh 2026-09-21 slice; 356.0625 days): 4/8/16 SMA 15m stop at the 8; resistance flip 15m +3.0% target; John Wick daily 50-day + IB mid; Initial Balance 1m 1:2 target; demand zone 5m 2R; trendline exit row 3 on keeper entries.
- Money: challenge +12% before -3% floor, funded loss line 0.97T, payout trigger 1.24T, 12% paycheck, repeat; slots $10,000 x 1, $25,000 x 5 of $5,000, $100,000 x 20 of $5,000; real spread and 1m depth at each order size.
- Result: best parked idea per tier paid **$2,200 to $4,410 net with 2 to 6 paychecks** over the 72 starts ($10,000 4/8/16: $4,410, 6 paychecks; $25,000 trendline exit row 3: $3,100, 4 paychecks; $100,000 trendline exit row 3: $2,200, 2 paychecks), far under staying at $10,000 (**$130,380 net**, 405 paychecks). Fill drag is reported in dollars per trade and total; the money decides, with no fill-share gate. Trendline $25,000 beats its same-tape keeper ($3,100, 4 paychecks vs -$350, 1 paycheck) but still pays far under staying at $10,000.
- Verdict: parked ideas fail at the big tiers. None goes live.
- Report: `sequence_2026_12_21/SEQUENCE_PARKED_BIG_TIERS_RAMBO_REPORT.md`.
