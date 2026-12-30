# Paper ladder live-match study (2026-12-29) - PAPER ONLY

No live change. No restart. Old files kept. Every record has `paper:true`, `sent:false`, `phone_push:false`.

## Step 1 - Live ledger cost check
- **scanner**: 4828 trades, $1,738,789.91 notional, mean spread cost 0.0739% (median 0.0801%, notional-weighted 0.0802%); signal->entry gap n=187, mean 0.26%, median 0.13%.
- **racer**: 51 trades, $16,991.58 notional, mean spread cost 0.2739% (median 0.3484%, notional-weighted 0.2173%); signal->entry gap n=0, mean n/a, median n/a.
- **all**: 4879 trades, $1,755,781.49 notional, mean spread cost 0.0760% (median 0.0801%, notional-weighted 0.0815%); signal->entry gap n=187, mean 0.26%, median 0.13%.

- **Plain answer on the ~0.8%**: The ~0.8% seen live is 0.80% per $1,000, i.e. $0.80 on a $1,000 ticket = 0.08% of ticket, not 0.8%. That 0.08% is the ledger spread charge. Racer rows have no real fills (push-price fallback), so racer round trip cannot be measured and its cost_rt/size is rounding noise. Scanner signal->fill gaps are measurable and average 0.2627% (187 rows), with a few very large gaps. Adding per-coin scanner spread cost and measured entry slip gives the charged table below; it is mostly spread at 0.08% plus signal-to-fill slippage, not a 0.8% platform fee.
- **Ledger split**: racer: entry and exit are push prices, real fills unknown, 44 manual_fill rows have available:false and real_entry null; scanner: cost_rt/size is the ledger spread charge and signal_entry->entry is measurable on 187 signal_simulation rows; exit fills are assumed at trigger with no separate measured exit slippage. Best defended split: entry side carries the measured signal->fill gap; exit side carries the spread charge; for the ladder both are put in one total per coin and charged 50/50 entry/exit.
- **Charged table overall mean round trip**: 0.3385% (median 0.2694%, range 0.0746% to 2.8670%).
- **Sim current spread model**: quoted mean 0.1604% once on exit; 54-pair table mean 0.1604%. **Gap** live charged table minus sim = +0.1781 pct points. (vs 54-pair mean +0.1782 pct points).

### Exact per-coin table used (charged 50% entry / 50% exit)
| Coin | Scanner trades | Spread cost % | Entry slip % (n) | Total RT % | Half each side % | Sim spread % |
|---|---:|---:|---:|---:|---:|---:|
| BTC | 48 | 0.0786 | 0.2817 (1) | 0.3603 | 0.1802 | 0.0002 |
| ETH | 30 | 0.0862 | 0.0000 (2) | 0.0862 | 0.0431 | 0.0064 |
| LINK | 69 | 0.0900 | 0.1042 (3) | 0.1942 | 0.0971 | 0.0413 |
| BCH | 39 | 0.0955 | 0.1683 (2) | 0.2637 | 0.1319 | 0.0457 |
| DOGE | 97 | 0.0832 | 0.0962 (6) | 0.1793 | 0.0897 | 0.0046 |
| ARB | 154 | 0.0710 | 0.1602 (5) | 0.2312 | 0.1156 | 0.1123 |
| AAVE | 53 | 0.0917 | 0.1665 (3) | 0.2583 | 0.1291 | 0.0646 |
| AVAX | 40 | 0.0814 | 0.2584 (1) | 0.3398 | 0.1699 | 0.0348 |
| BNB | 35 | 0.0920 | 0.2037 (3) | 0.2957 | 0.1478 | 0.0144 |
| CRV | 141 | 0.0757 | 0.0936 (6) | 0.1693 | 0.0846 | 0.0985 |
| DOT | 58 | 0.0758 | 0.3023 (1) | 0.3781 | 0.1890 | 0.0485 |
| FIL | 73 | 0.0707 | 0.2248 (6) | 0.2954 | 0.1477 | 0.1666 |
| GRASS | 113 | 0.0346 | 0.1324 (5) | 0.1670 | 0.0835 | 0.1636 |
| ADA | 114 | 0.0864 | 0.2766 (2) | 0.3630 | 0.1815 | 0.0578 |
| HBAR | 100 | 0.0778 | 0.1487 (5) | 0.2265 | 0.1133 | 0.0427 |
| INJ | 86 | 0.0750 | 0.1532 (4) | 0.2282 | 0.1141 | 0.0442 |
| KAITO | 132 | 0.0774 | 0.0000 (2) | 0.0774 | 0.0387 | 0.7783 |
| LDO | 107 | 0.0688 | 0.2739 (4) | 0.3428 | 0.1714 | 0.5458 |
| LTC | 76 | 0.0922 | 0.2627 (0) | 0.3549 | 0.1775 | 0.0335 |
| MOODENG | 99 | 0.0693 | 0.3093 (6) | 0.3786 | 0.1893 | 0.1296 |
| NEAR | 61 | 0.0547 | 0.3192 (1) | 0.3739 | 0.1869 | 0.0382 |
| PNUT | 88 | 0.0831 | 2.7839 (5) | 2.8670 | 1.4335 | 0.3490 |
| SOL | 40 | 0.0774 | 0.3231 (2) | 0.4006 | 0.2003 | 0.0140 |
| S | 146 | 0.0757 | 0.0000 (3) | 0.0757 | 0.0379 | 0.4543 |
| TRUMP | 57 | 0.0696 | 0.1011 (2) | 0.1708 | 0.0854 | 0.2162 |
| UNI | 84 | 0.0761 | 0.2627 (0) | 0.3388 | 0.1694 | 0.0548 |
| WLD | 105 | 0.0607 | 0.1250 (5) | 0.1857 | 0.0928 | 0.0379 |
| XRP | 51 | 0.0746 | 0.0000 (1) | 0.0746 | 0.0373 | 0.0073 |
| ALGO | 127 | 0.0660 | 0.3801 (3) | 0.4461 | 0.2230 | 0.0952 |
| APT | 80 | 0.0604 | 0.2596 (8) | 0.3199 | 0.1600 | 0.1114 |
| ATOM | 51 | 0.0905 | 0.2627 (0) | 0.3532 | 0.1766 | 0.1197 |
| ETC | 28 | 0.0935 | 0.2627 (0) | 0.3562 | 0.1781 | 0.1853 |
| JTO | 106 | 0.0745 | 0.4674 (7) | 0.5420 | 0.2710 | 0.1041 |
| JUP | 137 | 0.0762 | 0.2303 (8) | 0.3065 | 0.1532 | 0.1119 |
| ONDO | 103 | 0.0549 | 0.1602 (4) | 0.2152 | 0.1076 | 0.0066 |
| OP | 134 | 0.0735 | 0.2387 (6) | 0.3122 | 0.1561 | 0.1868 |
| POL | 116 | 0.0882 | 0.0183 (3) | 0.1066 | 0.0533 | 0.0375 |
| POPCAT | 91 | 0.0834 | 0.2669 (1) | 0.3503 | 0.1751 | 0.3578 |
| RENDER | 82 | 0.0768 | 0.2627 (0) | 0.3395 | 0.1698 | 0.1094 |
| STX | 137 | 0.0735 | 0.1184 (6) | 0.1920 | 0.0960 | 0.1134 |
| SUI | 55 | 0.0796 | 0.1175 (3) | 0.1971 | 0.0985 | 0.0208 |
| TAO | 66 | 0.0864 | 0.0000 (4) | 0.0864 | 0.0432 | 0.0592 |
| TIA | 116 | 0.0652 | 0.2065 (5) | 0.2717 | 0.1358 | 0.0282 |
| TRX | 44 | 0.0827 | 0.0648 (3) | 0.1475 | 0.0738 | 0.0109 |
| WIF | 106 | 0.0666 | 0.5559 (2) | 0.6225 | 0.3112 | 0.0762 |
| AIXBT | 108 | 0.0750 | 1.3861 (1) | 1.4612 | 0.7306 | 2.1757 |
| ASTER | 66 | 0.0793 | 0.1512 (7) | 0.2305 | 0.1153 | 0.0752 |
| FARTCOIN | 151 | 0.0637 | 0.0663 (3) | 0.1301 | 0.0650 | 0.2663 |
| HYPE | 93 | 0.0894 | 0.1539 (3) | 0.2433 | 0.1217 | 0.0226 |
| PENGU | 110 | 0.0681 | 0.1990 (9) | 0.2671 | 0.1335 | 0.1535 |
| PUMP | 124 | 0.0638 | 0.2021 (4) | 0.2659 | 0.1329 | 0.0867 |
| VIRTUAL | 67 | 0.0762 | 0.1958 (4) | 0.2720 | 0.1360 | 0.2475 |
| XPL | 123 | 0.0707 | 0.3298 (3) | 0.4005 | 0.2002 | 0.2320 |
| ZEC | 101 | 0.0700 | 0.0993 (4) | 0.1693 | 0.0847 | 0.0599 |

### Exit check from ledger
- No separate real exit fills are in the ledger. Scanner exit prices are simulated trigger prices. BREAKOUT REACHED exits overshoot the goal (favorable), STOPPED OUT exits sit near the stop; no separate exit slippage can be measured.
- EXIT WATCH: n=3014, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -1.9004%, median -1.8119%.
- PROFIT GUARD FIRED: n=472, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -1.8937%, median -1.4442%.
- Trend broke: n=389, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -1.6736%, median -1.5986%.
- GET OUT: n=213, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -1.8800%, median -1.7586%.
- Climax candle: n=142, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -1.5565%, median -1.5599%.
- TIME EXPIRED: n=138, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -1.5868%, median -1.5288%.
- TREND BROKE: n=127, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -1.8726%, median -1.9091%.
- TAKE IT: n=117, exit vs entry*(1+goal) (positive = overshoot, not cost): mean 0.2241%, median 0.1321%.
- (none): n=71, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -1.5609%, median -1.2713%.
- BREAKOUT REACHED: n=69, exit vs entry*(1+goal) (positive = overshoot, not cost): mean 1.2450%, median 0.1124%.
- STOPPED OUT: n=35, exit vs entry (stop distance): mean -3.1524%, median -2.6119%.
- PLAN SPENT: n=24, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -1.9916%, median -2.0956%.
- WATCH LOST THIS ROW: n=15, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -3.5162%, median -1.5796%.
- DOLLAR GOAL TAKEN: n=1, exit vs entry*(1+goal) (positive = overshoot, not cost): mean -0.1252%, median -0.1252%.
- WINDOW'S UP: n=1, exit vs entry*(1+goal) (positive = overshoot, not cost): mean 0.5473%, median 0.5473%.

## Step 2 - Rule sets and exact (c) entry/exits
- (a) 24m thrust >= +2.601%, above 1h average, 5m down, spread <=2.5%, 60m coin cooldown, entry at signal bar close; exit goal +5.0%, stop -2.90%, hold 240m.
- (b) same 24m thrust entry as (a); exit goal +3.022%, stop -2.671%, hold 1127m, cooldown 60m.
- (c) entry: live scanner 0.05% push stack on the same 24m pick stream: pick at signal bar close; skip picks 20:00-24:00 Denver; wait up to 6h (360m) for a 1m high >= pick*1.0005; fill at max(open, target); 60m coin cooldown; one slot.
  exit: fixed live racer exits (+3.022% goal, -2.671% stop, 1127m hold) as the tractable fixed-goal stand-in for the live scanner path; scanner dynamic window goal/profit-guard trail are not separately modeled; goal-hold B/C use the scanner trend-turn proxy.
- stated approximation: live scanner exits use per-coin window goals and trail; this study holds fixed exits across tiers so 3x3 comparison is clean.
- All cells use identical sizing: one $5,000 slot cash-capped, slots=1, size_frac=0, risk 5%; identical volume cap, floor, compounding, resets. Funded side kept unchanged.

## Step 3 - Goal-hit hold: run past goal and give-back from peak
| Rule | Hold | Goal-touched trades | Run past goal mean % | Run past goal median % | Give-back mean % | Give-back median % |
|---|---|---:|---:|---:|---:|---:|
| a_current | A_bank | 20376 | 1.06 | 0.00 | 0.00 | 0.00 |
| a_current | B_stay_close | 6626 | 2.68 | 0.46 | 5.22 | 3.44 |
| a_current | C_half_hold | 8771 | 2.57 | 0.39 | 5.16 | 3.44 |
| b_live_racer | A_bank | 30714 | 0.60 | 0.00 | 0.00 | 0.00 |
| b_live_racer | B_stay_close | 10414 | 2.87 | 0.45 | 4.11 | 3.50 |
| b_live_racer | C_half_hold | 14277 | 2.93 | 0.45 | 4.14 | 3.50 |
| c_live_scanner | A_bank | 24529 | 0.76 | 0.00 | 0.00 | 0.00 |
| c_live_scanner | B_stay_close | 10399 | 2.90 | 0.36 | 4.43 | 4.22 |
| c_live_scanner | C_half_hold | 11793 | 2.92 | 0.36 | 4.45 | 4.22 |

## Step 4 - All 9 combinations x 4 tiers and full ladders
| Rule | Hold | Tier | Pass % | Floor hit % | Floor survival % | Cap unres % | Median days | BE % | Clears BE | Flag >1% |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---|
| a_current | A_bank | 1k | 17.39 | 82.61 | 17.39 | 0.00 | 1.47 | 17.35 | True | False |
| a_current | A_bank | 10k | 39.93 | 60.07 | 39.93 | 0.00 | 24.46 | 18.77 | True | False |
| a_current | A_bank | 25k | 68.73 | 31.27 | 68.73 | 0.00 | 84.80 | 19.07 | True | False |
| a_current | A_bank | 100k | 59.86 | 38.30 | 61.70 | 1.85 | 325.76 | 29.72 | True | True |
| a_current | B_stay_close | 1k | 26.09 | 73.91 | 26.09 | 0.00 | 1.77 | 17.35 | True | False |
| a_current | B_stay_close | 10k | 23.88 | 76.12 | 23.88 | 0.00 | 9.67 | 18.77 | True | False |
| a_current | B_stay_close | 25k | 14.89 | 85.11 | 14.89 | 0.00 | 19.12 | 19.07 | False | False |
| a_current | B_stay_close | 100k | 6.88 | 92.93 | 7.07 | 0.18 | 305.26 | 29.72 | False | False |
| a_current | C_half_hold | 1k | 23.91 | 76.09 | 23.91 | 0.00 | 3.64 | 17.35 | True | False |
| a_current | C_half_hold | 10k | 25.47 | 74.53 | 25.47 | 0.00 | 30.51 | 18.77 | True | False |
| a_current | C_half_hold | 25k | 20.62 | 79.38 | 20.62 | 0.00 | 74.65 | 19.07 | True | False |
| a_current | C_half_hold | 100k | 18.08 | 75.14 | 24.86 | 6.78 | 521.56 | 29.72 | False | True |
| b_live_racer | A_bank | 1k | 11.49 | 88.51 | 11.49 | 0.00 | 3.05 | 17.35 | False | False |
| b_live_racer | A_bank | 10k | 3.51 | 96.49 | 3.51 | 0.00 | 35.20 | 18.77 | False | False |
| b_live_racer | A_bank | 25k | 6.34 | 93.66 | 6.34 | 0.00 | 74.76 | 19.07 | False | False |
| b_live_racer | A_bank | 100k | 13.99 | 85.72 | 14.28 | 0.29 | 286.26 | 29.72 | False | False |
| b_live_racer | B_stay_close | 1k | 13.77 | 86.23 | 13.77 | 0.00 | 1.12 | 17.35 | False | False |
| b_live_racer | B_stay_close | 10k | 17.50 | 82.50 | 17.50 | 0.00 | 5.56 | 18.77 | False | False |
| b_live_racer | B_stay_close | 25k | 12.28 | 87.72 | 12.28 | 0.00 | 18.02 | 19.07 | False | False |
| b_live_racer | B_stay_close | 100k | 29.75 | 70.25 | 29.75 | 0.00 | 224.76 | 29.72 | True | False |
| b_live_racer | C_half_hold | 1k | 14.06 | 85.94 | 14.06 | 0.00 | 2.06 | 17.35 | False | False |
| b_live_racer | C_half_hold | 10k | 17.10 | 82.90 | 17.10 | 0.00 | 8.05 | 18.77 | False | False |
| b_live_racer | C_half_hold | 25k | 23.33 | 76.67 | 23.33 | 0.00 | 112.45 | 19.07 | True | False |
| b_live_racer | C_half_hold | 100k | 50.94 | 46.16 | 53.84 | 2.90 | 395.76 | 29.72 | True | True |
| c_live_scanner | A_bank | 1k | 11.96 | 88.04 | 11.96 | 0.00 | 2.65 | 17.35 | False | False |
| c_live_scanner | A_bank | 10k | 7.10 | 92.90 | 7.10 | 0.00 | 4.60 | 18.77 | False | False |
| c_live_scanner | A_bank | 25k | 6.85 | 93.15 | 6.85 | 0.00 | 55.76 | 19.07 | False | False |
| c_live_scanner | A_bank | 100k | 16.88 | 82.61 | 17.39 | 0.51 | 275.63 | 29.72 | False | False |
| c_live_scanner | B_stay_close | 1k | 17.39 | 82.61 | 17.39 | 0.00 | 1.24 | 17.35 | True | False |
| c_live_scanner | B_stay_close | 10k | 8.62 | 91.38 | 8.62 | 0.00 | 5.84 | 18.77 | False | False |
| c_live_scanner | B_stay_close | 25k | 1.70 | 98.30 | 1.70 | 0.00 | 8.76 | 19.07 | False | False |
| c_live_scanner | B_stay_close | 100k | 7.50 | 92.46 | 7.54 | 0.04 | 217.76 | 29.72 | False | False |
| c_live_scanner | C_half_hold | 1k | 13.04 | 86.96 | 13.04 | 0.00 | 2.55 | 17.35 | False | False |
| c_live_scanner | C_half_hold | 10k | 5.69 | 94.31 | 5.69 | 0.00 | 6.15 | 18.77 | False | False |
| c_live_scanner | C_half_hold | 25k | 2.28 | 97.72 | 2.28 | 0.00 | 43.76 | 19.07 | False | False |
| c_live_scanner | C_half_hold | 100k | 10.07 | 88.80 | 11.20 | 1.12 | 362.76 | 29.72 | False | True |

### Full ladder per combination (funded $100k first check)
| Rule | Hold | Days to funded $100k check | Net external cash $ | Failing rungs at break-even | Worst rung |
|---|---|---:|---:|---|---|
| a_current | A_bank | 3425.85 | -3459.66 | none | 100k |
| a_current | B_stay_close | 20132.52 | 56911.25 | 25k,100k | 100k |
| a_current | C_half_hold | 14570.06 | 16474.00 | 100k | 100k |
| b_live_racer | A_bank | 17210.25 | 41569.12 | 1k,10k,25k,100k | 100k |
| b_live_racer | B_stay_close | 4298.72 | 10671.86 | 1k,10k,25k | 100k |
| b_live_racer | C_half_hold | 5594.95 | 1435.22 | 1k,10k | 100k |
| c_live_scanner | A_bank | 10491.49 | 30175.84 | 1k,10k,25k,100k | 100k |
| c_live_scanner | B_stay_close | 14937.97 | 98251.15 | 10k,25k,100k | 100k |
| c_live_scanner | C_half_hold | 22858.64 | 73232.34 | 1k,10k,25k,100k | 100k |

### Days spent on each rung (expected days to promotion)
| Rule | Hold | 1k | 10k | 25k | 100k |
|---|---|---:|---:|---:|---:|
| a_current | A_bank | 63.29 | 341.37 | 555.64 | 2465.55 |
| a_current | B_stay_close | 59.27 | 259.53 | 572.43 | 19241.28 |
| a_current | C_half_hold | 79.67 | 572.01 | 1359.20 | 12559.17 |
| b_live_racer | A_bank | 107.14 | 4048.89 | 4108.83 | 8945.39 |
| b_live_racer | B_stay_close | 62.52 | 224.95 | 634.32 | 3376.93 |
| b_live_racer | C_half_hold | 78.30 | 285.41 | 1762.46 | 3468.78 |
| c_live_scanner | A_bank | 96.52 | 355.45 | 2880.98 | 7158.54 |
| c_live_scanner | B_stay_close | 60.05 | 367.01 | 1871.36 | 12639.56 |
| c_live_scanner | C_half_hold | 90.09 | 525.96 | 6592.72 | 15649.87 |

## Verdict
- Best cell by the study ranking: **a_current + A_bank** (failing rungs: 0, minimum break-even margin +0.05 pt, days to funded $100k first check 3425.85, net external cash $-3459.66).
- **Plain-English verdict:** Run the current rule set (a: goal +5.0%, stop -2.90%, hold 240m, entry +2.601%/24m) with bank-at-goal (mode A). It is the only one of the nine combinations whose ladder clears every break-even rung (1k +0.05 pt, 10k +21.2 pt, 25k +49.7 pt, 100k +30.1 pt); days to first funded $100k check 3425.85, net external cash -$3,459.66.
- **Single change that drives the answer:** goal-hold mode A (bank at goal). Stay_close and half-hold give back about 4-5% from peak on average (median about 3.4-4.2%) after the goal touch, so the extra run past goal (median about 0.4%) does not pay for the give-back and the 25k/100k ladder rungs fail. The exit rule set also matters: under bank-at-goal only the current +5.0%/-2.90%/240m exits clear the ladder; live racer exits (+3.022%/-2.671%/1127m) fail all four rungs.
- Paper only: no live setting or path changed.
