# Live-Scout twin paper study (2026-12-29) - honest uncensored run

Paper only. No live orders, no phone pushes, no live state changes.
Every decision comes from the live Scout code.

## Twin check
- Zero mismatches: True
- Decisions compared: 166,338
- Mismatch count: 0
- Real replay entries: 10; exits: 6

## Tape and model
- Coins: 54; daily starts: 138; paths: 20; cap multiplier: 8
- Max-mult cap: a start runs at most 8 x 198,797 = 1,590,376 one-minute bars (95,422,560 seconds) from its start. Real tape ends at minute 199811; after that, block bootstrap repeats 5-day blocks until the cap.
- Sizing cushion fraction: 0.4
- Round-trip cost: 0.3385% mean (half entry, half exit); no contest fees
- Cap-unresolved means still unresolved at the end of the generated tape. These are counted as unfinished starts.

## Days to pass each tier

| Tier | Pass median % | Pass p10 % | Pass p90 % | Break-even % | Days median | Days p10 | Days p90 | Cap unresolved weighted % | Unfinished starts | Cap flag >0.1% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1k | 2.8986 | 2.8986 | 2.8986 | 17.3454 | 2.154861 | 2.154861 | 2.154861 | 0.0 | 0 of 2760 | False |
| 10k | 2.8986 | 2.8986 | 2.8986 | 18.767 | 2.154861 | 2.154861 | 2.154861 | 0.0 | 0 of 2760 | False |
| 25k | 2.8986 | 2.8986 | 2.8986 | 19.0713 | 2.159722 | 2.159722 | 2.159722 | 0.0 | 0 of 2760 | False |
| 100k | 2.8986 | 2.8986 | 3.6232 | 29.7158 | 5.558333 | 5.558333 | 6.058333 | 0.0 | 0 of 2760 | False |

## Ladder to the first funded $100k paycheck

| Path | Total days to first funded $100k check | Net external cash USD | Failing rungs |
|---:|---:|---:|---|
| 0 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 1 | 1846.4907 | 148912.59 | ['1k', '10k', '25k', '100k'] |
| 2 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 3 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 4 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 5 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 6 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 7 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 8 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 9 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 10 | 1835.9812 | 140323.88 | ['1k', '10k', '25k', '100k'] |
| 11 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 12 | 1846.4907 | 148912.59 | ['1k', '10k', '25k', '100k'] |
| 13 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 14 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 15 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 16 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 17 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 18 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 19 | 1846.4907 | 148912.59 | ['1k', '10k', '25k', '100k'] |

Total days median: 1952.3731; p10: 1846.4907; p90: 1952.3731; values: [1952.3731, 1846.4907, 1952.3731, 1952.3731, 1952.3731, 1952.3731, 1952.3731, 1952.3731, 1952.3731, 1952.3731, 1835.9812, 1952.3731, 1846.4907, 1952.3731, 1952.3731, 1952.3731, 1952.3731, 1952.3731, 1952.3731, 1846.4907]
Net dollars median: 178668.81; p10: 148912.59; p90: 178668.81
Cap unresolved across all ladder rungs: 0.0000% (0 unfinished starts of 11,040).

| Path | Tier | Pass share % | Days to promotion | Break-even pass % | Clears break-even | Cap unresolved % | Net cash to promotion USD |
|---:|---|---:|---:|---:|---|---:|---:|
| 0 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 0 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 0 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 0 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 1 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 1 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 1 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 1 | 100k | 3.6232 | 839.59 | 29.7158 | False | 0.0 | 109425.01 |
| 2 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 2 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 2 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 2 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 3 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 3 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 3 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 3 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 4 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 4 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 4 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 4 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 5 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 5 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 5 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 5 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 6 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 6 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 6 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 6 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 7 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 7 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 7 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 7 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 8 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 8 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 8 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 8 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 9 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 9 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 9 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 9 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 10 | 1k | 3.6232 | 220.2477 | 17.3454 | False | 0.0 | 1240.42 |
| 10 | 10k | 3.6232 | 388.6866 | 18.767 | False | 0.0 | 8834.06 |
| 10 | 25k | 3.6232 | 387.4569 | 19.0713 | False | 0.0 | 20824.39 |
| 10 | 100k | 3.6232 | 839.59 | 29.7158 | False | 0.0 | 109425.01 |
| 11 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 11 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 11 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 11 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 12 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 12 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 12 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 12 | 100k | 3.6232 | 839.59 | 29.7158 | False | 0.0 | 109425.01 |
| 13 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 13 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 13 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 13 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 14 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 14 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 14 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 14 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 15 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 15 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 15 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 15 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 16 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 16 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 16 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 16 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 17 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 17 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 17 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 17 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 18 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 18 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 18 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 18 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 0.0 | 139181.23 |
| 19 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 0.0 | 1574.53 |
| 19 | 10k | 2.8986 | 392.8997 | 18.767 | False | 0.0 | 11282.57 |
| 19 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 0.0 | 26630.48 |
| 19 | 100k | 3.6232 | 839.59 | 29.7158 | False | 0.0 | 109425.01 |

## 40% vs 20% cushion at the $1k tier

| Setting | Pass median % | Pass p10 % | Pass p90 % | Days median | Days p10 | Days p90 | Break-even % | Cap unresolved % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 40% | 2.8986 | 2.8986 | 2.8986 | 2.154861 | 2.154861 | 2.154861 | 17.3454 | 0.0 |
| 20% | 2.8986 | 2.8986 | 2.971 | 2.154861 | 2.154861 | 2.2048610000000006 | 17.3454 | 0.0 |

- 40% beats 20% on median pass rate at $1k: **TIE** (2.8986% vs 2.8986%).
- 40% beats 20% on median days to pass at $1k: **TIE** (2.1549 vs 2.1549 days).
- 40% beats 20% on p90 pass rate at $1k: **NO** (2.8986% vs 2.971%).
- 40% beats 20% on p90 days to pass at $1k: **YES** (2.154861 vs 2.2048610000000006 days).
- The 40% cushion gives about 2-3 full stops before the $1k floor, against 4-5 at 20%.

## Old full-slot sim comparison
- Old full-slot cushion 40: {'tag': 'cushion_40', 'label': 'Job B: rule 1 cushion risk 40%', 'days': 7655.04, 'net_dollars': 3995.2, 'failing_rungs': [], 'all_rungs_clear_break_even': True, 'paper': True, 'sent': False, 'phone_push': False}
- Current stack cushion 20: {'days': 8128.03, 'net_dollars': 4458.95, 'paper': True, 'sent': False, 'phone_push': False}
- All rules off: {'days': 3425.85, 'net_dollars': -3459.66, 'paper': True, 'sent': False, 'phone_push': False}

## Sizing change in plain words
Live sizing changed from 20% to 40% of the distance to the 3% floor.
On a $1,000 account the floor is $970, which is $30 below the $1,000 start.
The cushion is that $30 distance to the floor.
At 20% a full-stop trade risks about $6 of the $30 cushion.
At 40% a full-stop trade risks about $12 of the $30 cushion.
With the current 2.671% stop, position size is about $225 at 20% and about $449 at 40%.
A full stop plus round-trip cost loses about $6.80 at 20% and about $13.50 at 40%.
About four to five full-stop losses can take the account to the $970 floor at 20%.
About two to three full-stop losses can take it to the floor at 40%.
So the 40% setting gives larger wins and also a higher chance of hitting the 3% floor.
