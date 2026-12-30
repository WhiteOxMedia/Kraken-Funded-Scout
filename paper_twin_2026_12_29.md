# Live-Scout twin paper study (2026-12-29)

Paper only. No live orders, no phone pushes, no live state changes.
Every decision comes from the live Scout code.

## Twin check
- Zero mismatches: True
- Decisions compared: 166,338
- Mismatch count: 0
- Real replay entries: 10; exits: 6

## Tape and model
- Coins: 54; daily starts: 138; paths: 5; cap multiplier: 2
- Sizing cushion fraction: 0.4
- Round-trip cost: 0.3385% mean (half entry, half exit); no contest fees

## Days to pass each tier

| Tier | Pass rate median % | Pass rate range % | Days to pass median | Days range | Floor survival median % | Cap unresolved median % | Flag |
|---|---:|---:|---:|---:|---:|---:|---|
| 1k | 2.8986 | 2.8986 to 2.8986 | 2.154861 | 2.154861 to 2.154861 | 70.2899 | 67.3913 | True |
| 10k | 2.8986 | 2.8986 to 2.8986 | 2.154861 | 2.154861 to 2.154861 | 44.9275 | 42.029 | True |
| 25k | 2.8986 | 2.8986 to 2.8986 | 2.159722 | 2.159722 to 2.159722 | 32.6087 | 29.7101 | True |
| 100k | 2.8986 | 2.8986 to 3.6232 | 5.558333 | 5.558333 to 6.058333 | 15.2174 | 12.3188 | True |

## Ladder to the first funded $100k paycheck

| Path | Total days to first funded $100k check | Net external cash USD | Failing rungs |
|---:|---:|---:|---|
| 0 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 1 | 1846.4907 | 148912.59 | ['1k', '10k', '25k', '100k'] |
| 2 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 3 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |
| 4 | 1952.3731 | 178668.81 | ['1k', '10k', '25k', '100k'] |

Total days median: 1952.3731; p10: 1888.84366; p90: 1952.3731; values: [1952.3731, 1846.4907, 1952.3731, 1952.3731, 1952.3731]
Net dollars median: 178668.81; p10: 160815.078; p90: 178668.81

| Path | Tier | Pass share % | Days to promotion | Break-even pass % | Clears break-even | Net cash to promotion USD |
|---:|---|---:|---:|---:|---|---:|
| 0 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 1574.53 |
| 0 | 10k | 2.8986 | 392.8997 | 18.767 | False | 11282.57 |
| 0 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 26630.48 |
| 0 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 139181.23 |
| 1 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 1574.53 |
| 1 | 10k | 2.8986 | 392.8997 | 18.767 | False | 11282.57 |
| 1 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 26630.48 |
| 1 | 100k | 3.6232 | 839.59 | 29.7158 | False | 109425.01 |
| 2 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 1574.53 |
| 2 | 10k | 2.8986 | 392.8997 | 18.767 | False | 11282.57 |
| 2 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 26630.48 |
| 2 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 139181.23 |
| 3 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 1574.53 |
| 3 | 10k | 2.8986 | 392.8997 | 18.767 | False | 11282.57 |
| 3 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 26630.48 |
| 3 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 139181.23 |
| 4 | 1k | 2.8986 | 222.8347 | 17.3454 | False | 1574.53 |
| 4 | 10k | 2.8986 | 392.8997 | 18.767 | False | 11282.57 |
| 4 | 25k | 2.8986 | 391.1663 | 19.0713 | False | 26630.48 |
| 4 | 100k | 2.8986 | 945.4724 | 29.7158 | False | 139181.23 |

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
