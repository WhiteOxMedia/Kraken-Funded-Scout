# Round 10 — broad search: entry families × exit families × risk switch (3-month tape)

This round stops testing one entry idea at a time. It searches a grid of
entry families, exit families and the risk switch on the 3-month print tape
(21 Sep – 30 Nov 2026), now, without waiting for the back tape.

Prints only, push accounting (no push = no trade), Funded cost 0.08% round
trip ($0.80 per $1,000), 1x, $1,000 stake, no slip. `chain_back.py`,
`chain_entry_back.py` and `shadow.py` were left alone.

## 1. Common rules (same for every row)

- **Entry:** signal at a bar close or print; the entry is the first print in
  the next 60 min at or above `signal price × (1 + 0.25/1000 + 0.0007)`.
  No push = no trade. Entry price is that print.
- **Spacing:** at most one accepted entry per coin per 24 h.
- **Entry window:** entries only from 22 Sep 00:00 UTC (`t0 + 24 h`, so a
  24 h range exists) to 23 Nov 00:00 UTC (`t1 − 168 h`, so the longest exit
  has its full 7 days). This leaves 62 entry days.
- **Long only.** The simulator buys only. Short logic (for example a break
  of the 24 h low) was not tested.
- **r24:** high-low range of the coin's previous 24 h of 1-minute bars (bars
  before the entry minute), plus the entry price, divided by the entry price.
- **Fills:** prints only. Stops/targets fill at the first print through the
  level. Time exits fill at the last print inside the time limit.
- **Spread:** the print tape has no quoted spread series. Family H uses
  Roll's implied spread from 1-minute returns (a standard estimate from
  print prices: 2 × square root of minus the serial covariance of 1-minute
  returns over 60 bars). Static measured spreads (`spread_table.json`) were
  used in Round 8 and are not a time series.
- **First half / second half:** entries before / after 25 Oct 2026 12:00 UTC.
- **Leave-one-coin-out:** for each of the 13 coins in turn, remove that coin
  and take the mean of the rest. The table shows the lowest such mean and
  the coin that was removed.
- **Pass bar (the luck-test bar):** n ≥ 100, mean > $0, first half > $0,
  second half > $0. "Strong" also needs every month mean > $0 and the
  leave-one-coin-out minimum > $0.

## 2. Entry families (40 variants)

Features come from the tape's 1-minute bars (built from prints) and prints:
price, size, count and side.

| family | variants | definition |
|---|---:|---|
| control | 1 | ladder pushes (5-min rolling high on prints), all times |
| A lead-lag | 8 | BTC or ETH 1-min move ≥ 0.3% or 0.5% up, or down; buy a coin whose same-minute move is within ±0.1% (has not moved yet) |
| B contrarian | 6 | coin fall over 1 min ≤ −0.7% or −1.0%; over 3 min ≤ −1.0% or −1.5%; over 15 min ≤ −2.0% or −3.0%; buy the bounce |
| C multi-bar thrust | 6 | coin rise over 3 min ≥ 0.5% or 1.0%; over 5 min ≥ 0.8% or 1.5%; over 15 min ≥ 1.5% or 2.5%; no single 1-min bar ≥ 2% |
| D breakout + volume | 2 | 1-min close clears prior 24 h high; bar USD volume (D_size) or bar print count (D_count) above the prior 20-bar median |
| E large-print flow | 4 | buy print in the previous UTC day's top 0.1% print size (E_buy_top01) or top 0.01% (E_buy_top001); 3 consecutive buy prints each ≥ 50× the previous day's median size within 120 s (E_run3_50x); sell print in the previous day's top 0.1% size (E_sell_top01, buy the bounce) |
| F quiet before storm | 3 | prior 6 h range ≤ 0.8%, 12 h ≤ 1.5%, or 24 h ≤ 2.0%; then the first 1-min expansion bar (range ≥ 3× prior 24 h mean bar range, close > open) |
| G time windows | 4 | ladder pushes inside US open (13:30–15:00 UTC, weekdays only), weekdays only, weekends only, 00:00–02:00 UTC (2 h after daily UTC close) |
| H spread jump | 2 | Roll implied spread ≥ 2× its trailing 24 h median (first bar of the jump); next bar up (H_spread_up, buy) or down (H_spread_dn, buy) |
| I relative strength | 4 | coin 1 h return minus BTC 1 h return ≥ +1% or +2% (continuation), or ≤ −1% or −2% (reversal); buy |

## 3. Exit and risk families (14 distinct exit variants)

| family | variants | definition |
|---|---:|---|
| 1 round-7 shape | 1 | 168 h, goal 2.0 × r24, stop 1.0 × r24, trail 0.5% once in profit |
| 2 trail only | 2 | 168 h, stop 1.0 × r24, trail 0.5% or 1.0% once in profit, no hard goal |
| 3 half out | 2 | half out at 0.5 × r24 or 1.0 × r24, the rest trails 0.5% (stop 1.0 × r24, 168 h) |
| 4 wide goal / tight stop | 2 | goal 5% / stop 0.5%, and goal 4% / stop 0.5%, 168 h, no trail |
| 5 fixed time exits | 5 | 15 min, 1 h, 4 h, 24 h, 168 h; no stop, no goal |
| 6 scale-in | 2 | four $250 units: unit 1 at entry, adds at +0.5, +1.0, +1.5 × r24 (up to 3 adds); with the r7 exit, or with trail-only 0.5% |
| 7 no stop, hold 7 days | — | this is the same rule as family 5's 168 h row, so it is counted once |

The risk switch has two settings: **off** = every entry taken; **on** = one
trade at a time across all coins, after a loss wait 2 h past its exit, after
a win enter as soon as the slot is free.

**Total combinations searched: 40 entry variants × 14 exit variants × 2 risk
settings = 1,120 rows.**

## 4. Results: whole search

- Rows searched: **1,120**
- Rows with n ≥ 100: **673**
- Rows with mean > $0 at any n: **94** (direction only when n < 100)
- Rows with mean > $0 and n ≥ 100: **18**
- Rows passing the pass bar (n ≥ 100, mean > 0, both halves > 0): **4**
- Rows also positive in every month and under leave-one-coin-out ("strong"):
  **1**

### Top 20 rows (best 20 with n ≥ 100, ranked by mean net $)

| # | entry variant | exit | risk | n | mean $ | median $ | first half $ | second half $ | Sep | Oct | Nov | leave-one-coin-out min $ | win % | passes bar |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | C_15m_25 | 5_t24h | off | 115 | +5.02 | +5.05 | +12.22 | −2.06 | +14.83 | +10.78 | −3.60 | +1.59 (NEARUSD) | 53.9 | no |
| 2 | A_eth_dn_3 | 5_t24h | off | 150 | +4.48 | +2.26 | +2.55 | +5.81 | +30.53 | −5.82 | +5.77 | +3.17 (ZECUSD) | 52.7 | yes |
| 3 | B_3m_15 | 5_t24h | off | 152 | +3.59 | +4.55 | +0.64 | +7.75 | +0.47 | −3.74 | +15.32 | +2.15 (TAOUSD) | 55.3 | yes |
| 4 | C_15m_25 | 2_trail1.0 | off | 115 | +1.93 | −3.09 | +1.29 | +2.57 | +0.01 | +1.77 | +2.84 | +1.50 (SUIUSD) | 45.2 | yes |
| 5 | A_eth_up_3 | 5_t24h | off | 156 | +1.71 | +0.29 | +6.52 | −0.00 | −10.20 | +6.87 | −0.30 | −0.03 (ZECUSD) | 50.6 | no |
| 6 | C_15m_25 | 5_t15m | off | 115 | +1.42 | −0.41 | +0.42 | +2.41 | −2.23 | +2.12 | +2.34 | +1.05 (ETHUSD) | 47.8 | yes |
| 7 | B_1m_10 | 5_t24h | off | 161 | +1.08 | +4.55 | −5.82 | +9.20 | −3.35 | −2.18 | +7.40 | −0.61 (SUIUSD) | 53.4 | no |
| 8 | I_rs_dn_2 | 5_t4h | off | 214 | +0.99 | +2.22 | −0.10 | +2.71 | −1.28 | −0.14 | +4.25 | +0.67 (NEARUSD) | 55.6 | no |
| 9 | A_eth_up_3 | 5_t4h | off | 156 | +0.56 | −1.25 | +7.22 | −1.82 | +7.04 | −0.72 | +0.83 | −0.64 (ZECUSD) | 45.5 | no |
| 10 | I_rs_up_2 | 5_t4h | off | 211 | +0.50 | −2.69 | +1.43 | −0.83 | −5.77 | +8.04 | −5.21 | −0.71 (NEARUSD) | 42.2 | no |
| 11 | C_15m_25 | 5_t1h | off | 115 | +0.50 | −1.16 | −1.67 | +2.62 | −2.16 | +0.92 | +1.23 | −0.22 (TRXUSD) | 47.8 | no |
| 12 | C_3m_10 | 5_t1h | on | 118 | +0.42 | −2.38 | −0.04 | +1.14 | −2.18 | +2.13 | −0.18 | −0.63 (NEARUSD) | 40.7 | no |
| 13 | A_eth_up_3 | 5_t1h | off | 156 | +0.36 | −1.22 | +2.47 | −0.39 | −2.59 | +1.82 | −0.23 | −0.04 (TRXUSD) | 42.3 | no |
| 14 | I_rs_dn_2 | 5_t1h | off | 214 | +0.19 | +0.42 | +1.39 | −1.69 | +1.52 | +0.19 | −0.77 | −0.31 (NEARUSD) | 51.4 | no |
| 15 | C_15m_25 | 4_g5_s0.5 | off | 115 | +0.14 | −5.93 | −2.23 | +2.48 | −3.40 | −0.88 | +2.40 | −0.68 (ETHUSD) | 11.3 | no |
| 16 | F_q12h | 5_t4h | off | 142 | +0.04 | −0.24 | +0.16 | −0.13 | −1.48 | +0.02 | +0.84 | −0.28 (AVAXUSD) | 49.3 | no |
| 17 | F_q6h | 5_t4h | off | 103 | +0.04 | +0.02 | +0.52 | −0.69 | −1.04 | +0.99 | −1.55 | −0.07 (SOLUSD) | 50.5 | no |
| 18 | C_5m_8 | 5_t1h | on | 174 | +0.03 | −1.40 | −0.41 | +0.76 | −1.54 | −0.30 | +1.74 | −0.45 (HYPEUSD) | 46.0 | no |
| 19 | F_q6h | 5_t1h | off | 103 | −0.03 | −0.62 | +0.06 | −0.17 | −0.75 | +0.24 | −0.33 | −0.17 (SOLUSD) | 36.9 | no |
| 20 | F_q12h | 6_scale_r7 | off | 142 | −0.03 | −0.74 | +0.14 | −0.29 | +0.18 | +0.01 | −0.23 | −0.14 (XRPUSD) | 26.1 | no |

The best row under 100 trades is `A_btc_up_5` / `5_t24h` / off: n 14,
mean +$13.61, win 78.6%, worst −$9.35, best +$44.46 — direction only.

### By family

| family | rows | rows n ≥ 100 | positive mean, n ≥ 100 | pass bar | best mean, n ≥ 100 | largest n |
|---|---:|---:|---:|---:|---|---:|
| control (ladder) | 28 | 24 | 0 | 0 | −$0.53 (ctrl_ladder / 6_scale_r7 / on) | 801 |
| A lead-lag | 224 | 28 | 4 | 1 | +$4.48 (A_eth_dn_3 / 5_t24h / off) | 156 |
| B contrarian | 168 | 92 | 2 | 1 | +$3.59 (B_3m_15 / 5_t24h / off) | 300 |
| C multi-bar thrust | 168 | 130 | 7 | 2 | +$5.02 (C_15m_25 / 5_t24h / off) | 573 |
| D breakout + volume | 56 | 44 | 0 | 0 | −$0.36 (D_count / 6_scale_r7 / on) | 308 |
| E large-print flow | 112 | 104 | 0 | 0 | −$0.30 (E_sell_top01 / 6_scale_r7 / off) | 628 |
| F quiet before storm | 84 | 43 | 2 | 0 | +$0.04 (F_q12h / 5_t4h / off) | 142 |
| G time windows | 112 | 56 | 0 | 0 | −$0.41 (G_weekend / 6_scale_trail / off) | 677 |
| H spread jump | 56 | 52 | 0 | 0 | −$0.28 (H_spread_dn / 6_scale_r7 / off) | 689 |
| I relative strength | 112 | 100 | 3 | 0 | +$0.99 (I_rs_dn_2 / 5_t4h / off) | 487 |

Five families had no positive row with n ≥ 100 at all: control, D, E, G
and H. All four bar-passers have the risk switch **off**.

### The one "strong" row

`C_15m_25` / `2_trail1.0` / off — buy after a 15-minute rise ≥ 2.5% with no
1-minute bar ≥ 2%; 168 h, stop 1.0 × r24, 1.0% trail once in profit, no hard
goal; every entry taken:

n 115, mean +$1.93, median −$3.09, win 45.2%, first half +$1.29 (57),
second half +$2.57 (58), Sep +$0.01 (21), Oct +$1.77 (42), Nov +$2.84 (52),
leave-one-coin-out minimum +$1.50 (SUIUSD removed), 13 of 13 coin removals
positive, worst −$12.97, best +$34.89. This is the "few big winners" shape:
the median trade loses $3, and a few +$30 winners lift the mean. September
is only +$0.01.

## 5. Luck test — shuffled entry times in the same coin and day

Method: for each of the 1,120 rows, keep the same number of entries in each
coin and each UTC day, but move each entry to a random print time in that
coin and day (inside the same entry window). Then run the same exit rules
and the same risk switch. 3 independent shuffles (R = 3).

| count | real search | shuffled 1 | shuffled 2 | shuffled 3 | shuffled mean |
|---|---:|---:|---:|---:|---:|
| rows passing the bar (n ≥ 100, mean > 0, both halves > 0) | **4** | 11 | 9 | 10 | **10.0** |
| rows with positive mean and n ≥ 100 | **18** | 29 | 27 | 26 | **27.3** |
| rows with n ≥ 100 | 673 | 764 | 768 | 769 | 767.0 |

Real rows did not beat the shuffled rows. On both counts the real search is
**lower** than random entry times in the same coin and day:

- 4 real rows passed the bar; shuffled entry times produced 9–11 per run
  (mean 10.0).
- 18 real rows had a positive mean with 100+ trades; shuffled times gave
  26–29 per run (mean 27.3).
- 94 rows in the whole search had a positive mean at any trade count; that
  count includes rows under 100 trades, which are direction only.

The shuffled runs also show how easy a big mean is on a small sample: one
shuffled run put `A_btc_up_5` / `5_t24h` / off at +$17.17 on 14 trades.

**So the one "strong" row is not proof.** In a grid of 1,120 rows, shuffled
timing alone produces about 10 bar-passers and about 27 positive-mean rows
with 100+ trades per run. One row passing every extra test (September
+$0.01, borderline) is what luck looks like in a search this wide.

## 6. Back tape — third waiter (does not run on a partial tape)

`sandbox/chain_round10.py` started 2026-12-15 09:58:52 UTC. It polls every
60 s for `logs/chain_back.done` and does nothing before that file appears.
On partial tape the search itself refuses; tested now:

```
python round10.py back 0 -> NOT READY: back tape is partial (...); refusing to run, rc=1
```

At this writing `logs/chain_back.done` does not exist (collector still
running; 2 of 13 coins done: XRPUSD and SOLUSD; HYPEUSD in progress).
Heartbeat `logs/chain_round10.hb` says `present: false`. When the first
waiter finishes, waiter 3 runs `round10.py back 0`, `back 1`, `back 2` with
the same 40 × 14 × 2 grid and fixed thresholds, writing
`round10_back_s0.json`, `round10_back_s1.json`, `round10_back_s2.json`
(plus `_entries.npz`) and `logs/chain_round10.done`. The collector, waiter
1, waiter 2 and `shadow.py` were not touched.

## 7. Verdict

**No family or combination is proven real on this tape. The answer is luck.**
Nothing in the 1,120-row search beat random entry times in the same coin
and day: 4 bar-passers real vs 9–11 shuffled per run, 18 positive 100+ trade
rows real vs 26–29 shuffled. Several single rows look good (`C_15m_25` /
`2_trail1.0` is the only one positive in every month and under every
leave-one-coin-out), but that is the expected best of 1,120 tries when luck
alone gives about 10 bar-passers per run.

**What I need from you:** the back tape test already queued behind waiter 3
is the first evidence outside this 3-month tape. Let it finish (collector is
at 2 of 13 coins), then read `round10_back_s0/1/2.json`: if any of the four
bar-passers, above all `C_15m_25` / `2_trail1.0`, stays positive with 100+
trades on 1 Jan – 21 Sep 2026, that changes the answer. If it does not, the
broad search has failed and I need a new idea from you (or live shadow
outcomes) before the next round.

## Files

- `sandbox/round10.py` — engine: entry families, exit families, risk switch,
  luck test, back-tape mode (`front`, `luck`, `selftest`, `back 0|1|2`).
- `sandbox/round10_bars.py` — pass 1: 1-minute bars and ladder pushes from
  the front tape (`round10_cache.npz`, `logs/round10_bars.log`).
- `sandbox/round10_results.json` — full results: definitions, counts, all
  1,120 rows, top 20, passers, strong row, luck test.
- `sandbox/round10_luck.json` — shuffled-time null detail.
- `sandbox/round10_results_entries.npz` — accepted entries per variant/coin.
- `sandbox/ROUND10_RESULTS.md` — this report.
- `sandbox/chain_round10.py` — third waiter (waits for
  `logs/chain_back.done`; runs the back-tape search for shifts 0, 1, 2).
- Logs: `logs/round10_front.log`, `logs/round10_luck.log`,
  `logs/round10_bars.log`, `logs/round10_selftest.log`,
  `logs/chain_round10.log`, `logs/chain_round10.hb`.
