# Maker-entry / maker-goal-exit spot test — seven books

Run: 2026-12-21T17:20:56+00:00. Paper only. No live config change. sent:false, phone_push:false, paper_only:true.

Entry unchanged except the order type. Limit buy placed at the prior close or the rule's pullback low for the next bar only. Filled only if the next bar trades through it (low <= limit). Unfilled = no trade, no fee. Fees: 0.40% maker entry, 0.40% maker goal exit, 0.80% taker stop/trail/time exit. Goal round-trip fee is 0.80%; gross breakeven 0.8032%.

All seven books at goals 2%, 3%, 5%, 8% with each book's current trail and hold. Same 20 day-block shuffles. Repeat gates use filled test trades and unfilled as no trade.

## Full table — 7 coins x 4 goals x 2 limit placements

| Coin | Goal | Limit | Tune net | Test net | Test trades | Test unfilled | Test fill | Shuffle max | Repeat |
|---|---:|---|---:|---:|---:|---:|---:|---:|---|
| ETHUSD | 2% | prior_close | -$712.33 | -$488.68 | 81 | 0 | 100.0% | -$712.80 | no |
| ETHUSD | 2% | pullback_low | -$92.71 | -$99.06 | 10 | 71 | 12.3% | -$89.91 | no |
| ETHUSD | 3% | prior_close | -$764.41 | -$542.82 | 81 | 0 | 100.0% | -$668.73 | no |
| ETHUSD | 3% | pullback_low | -$92.71 | -$89.14 | 10 | 71 | 12.3% | -$79.99 | no |
| ETHUSD | 5% | prior_close | -$672.57 | -$718.04 | 81 | 0 | 100.0% | -$685.36 | no |
| ETHUSD | 5% | pullback_low | -$92.71 | -$98.74 | 10 | 71 | 12.3% | -$94.73 | no |
| ETHUSD | 8% | prior_close | -$688.78 | -$722.64 | 81 | 0 | 100.0% | -$684.30 | no |
| ETHUSD | 8% | pullback_low | -$92.71 | -$98.74 | 10 | 71 | 12.3% | -$94.73 | no |
| SOLUSD | 2% | prior_close | -$837.37 | -$674.72 | 83 | 1 | 98.8% | -$726.66 | no |
| SOLUSD | 2% | pullback_low | -$184.85 | -$102.24 | 9 | 75 | 10.7% | -$79.83 | no |
| SOLUSD | 3% | prior_close | -$755.25 | -$709.24 | 83 | 1 | 98.8% | -$678.28 | no |
| SOLUSD | 3% | pullback_low | -$174.93 | -$92.32 | 9 | 75 | 10.7% | -$79.83 | no |
| SOLUSD | 5% | prior_close | -$905.41 | -$672.17 | 83 | 1 | 98.8% | -$682.89 | no |
| SOLUSD | 5% | pullback_low | -$155.09 | -$72.48 | 9 | 75 | 10.7% | -$77.40 | no |
| SOLUSD | 8% | prior_close | -$982.22 | -$673.35 | 83 | 1 | 98.8% | -$687.88 | no |
| SOLUSD | 8% | pullback_low | -$173.99 | -$94.40 | 9 | 75 | 10.7% | -$78.84 | no |
| UNIUSD | 2% | prior_close | -$902.26 | -$1,327.86 | 148 | 6 | 96.1% | -$1,235.40 | no |
| UNIUSD | 2% | pullback_low | -$91.40 | -$109.54 | 10 | 144 | 6.5% | -$37.41 | no |
| UNIUSD | 3% | prior_close | -$964.13 | -$1,222.02 | 148 | 6 | 96.1% | -$1,171.77 | no |
| UNIUSD | 3% | pullback_low | -$83.49 | -$111.40 | 10 | 144 | 6.5% | -$42.13 | no |
| UNIUSD | 5% | prior_close | -$982.58 | -$1,381.17 | 148 | 6 | 96.1% | -$1,222.35 | no |
| UNIUSD | 5% | pullback_low | -$91.99 | -$121.07 | 10 | 144 | 6.5% | -$51.80 | no |
| UNIUSD | 8% | prior_close | -$1,004.39 | -$1,414.05 | 148 | 6 | 96.1% | -$1,241.64 | no |
| UNIUSD | 8% | pullback_low | -$91.99 | -$121.07 | 10 | 144 | 6.5% | -$51.80 | no |
| SUIUSD | 2% | prior_close | -$278.22 | $22.77 | 14 | 0 | 100.0% | -$64.93 | no |
| SUIUSD | 2% | pullback_low | $0.00 | -$4.31 | 2 | 12 | 14.3% | -$4.31 | no |
| SUIUSD | 3% | prior_close | -$275.26 | $23.66 | 14 | 0 | 100.0% | -$85.02 | no |
| SUIUSD | 3% | pullback_low | $0.00 | $5.61 | 2 | 12 | 14.3% | $5.61 | no |
| SUIUSD | 5% | prior_close | -$255.41 | -$24.42 | 14 | 0 | 100.0% | -$112.63 | no |
| SUIUSD | 5% | pullback_low | $0.00 | -$1.97 | 2 | 12 | 14.3% | -$1.97 | no |
| SUIUSD | 8% | prior_close | -$264.60 | $13.43 | 14 | 0 | 100.0% | -$96.30 | no |
| SUIUSD | 8% | pullback_low | $0.00 | -$1.97 | 2 | 12 | 14.3% | -$1.97 | no |
| ONDOUSD | 2% | prior_close | -$58.86 | -$147.70 | 17 | 0 | 100.0% | -$186.61 | no |
| ONDOUSD | 2% | pullback_low | -$68.67 | $0.00 | 0 | 17 | 0.0% | $0.00 | no |
| ONDOUSD | 3% | prior_close | -$36.77 | -$123.92 | 17 | 0 | 100.0% | -$172.75 | no |
| ONDOUSD | 3% | pullback_low | -$68.67 | $0.00 | 0 | 17 | 0.0% | $0.00 | no |
| ONDOUSD | 5% | prior_close | -$47.51 | -$169.05 | 17 | 0 | 100.0% | -$176.11 | no |
| ONDOUSD | 5% | pullback_low | -$68.67 | $0.00 | 0 | 17 | 0.0% | $0.00 | no |
| ONDOUSD | 8% | prior_close | -$29.69 | -$150.32 | 17 | 0 | 100.0% | -$157.38 | no |
| ONDOUSD | 8% | pullback_low | -$68.67 | $0.00 | 0 | 17 | 0.0% | $0.00 | no |
| LDOUSD | 2% | prior_close | -$116.49 | -$124.25 | 26 | 0 | 100.0% | -$144.22 | no |
| LDOUSD | 2% | pullback_low | $0.00 | -$17.62 | 1 | 25 | 3.9% | -$5.75 | no |
| LDOUSD | 3% | prior_close | -$132.15 | -$100.35 | 26 | 0 | 100.0% | -$123.71 | no |
| LDOUSD | 3% | pullback_low | $0.00 | -$17.62 | 1 | 25 | 3.9% | $4.17 | no |
| LDOUSD | 5% | prior_close | -$112.24 | -$109.52 | 26 | 0 | 100.0% | -$127.80 | no |
| LDOUSD | 5% | pullback_low | $0.00 | -$17.62 | 1 | 25 | 3.9% | $24.01 | no |
| LDOUSD | 8% | prior_close | -$211.99 | -$109.40 | 26 | 0 | 100.0% | -$125.02 | no |
| LDOUSD | 8% | pullback_low | $0.00 | -$17.62 | 1 | 25 | 3.9% | $53.77 | no |
| WIFUSD | 2% | prior_close | -$38.15 | $71.35 | 12 | 0 | 100.0% | $47.60 | no |
| WIFUSD | 2% | pullback_low | $0.00 | -$12.94 | 1 | 11 | 8.3% | $2.43 | no |
| WIFUSD | 3% | prior_close | -$53.82 | $150.09 | 12 | 0 | 100.0% | $106.51 | no |
| WIFUSD | 3% | pullback_low | $0.00 | -$12.94 | 1 | 11 | 8.3% | $8.85 | no |
| WIFUSD | 5% | prior_close | -$59.86 | $174.38 | 12 | 0 | 100.0% | $58.39 | no |
| WIFUSD | 5% | pullback_low | $0.00 | -$12.94 | 1 | 11 | 8.3% | $28.69 | no |
| WIFUSD | 8% | prior_close | -$5.23 | $233.33 | 12 | 0 | 100.0% | $57.82 | no |
| WIFUSD | 8% | pullback_low | $0.00 | -$12.94 | 1 | 11 | 8.3% | $58.45 | no |

## Unfilled counts both windows

| Coin | Goal | Limit | Tune filled/potential | Tune unfilled | Test filled/potential | Test unfilled | Fill rate (tune/test) |
|---|---:|---|---:|---:|---:|---:|---:|
| ETHUSD | 2% | prior_close | 82/85 | 3 | 81/81 | 0 | 96.5% / 100.0% |
| ETHUSD | 2% | pullback_low | 7/85 | 78 | 10/81 | 71 | 8.2% / 12.3% |
| ETHUSD | 3% | prior_close | 82/85 | 3 | 81/81 | 0 | 96.5% / 100.0% |
| ETHUSD | 3% | pullback_low | 7/85 | 78 | 10/81 | 71 | 8.2% / 12.3% |
| ETHUSD | 5% | prior_close | 82/85 | 3 | 81/81 | 0 | 96.5% / 100.0% |
| ETHUSD | 5% | pullback_low | 7/85 | 78 | 10/81 | 71 | 8.2% / 12.3% |
| ETHUSD | 8% | prior_close | 82/85 | 3 | 81/81 | 0 | 96.5% / 100.0% |
| ETHUSD | 8% | pullback_low | 7/85 | 78 | 10/81 | 71 | 8.2% / 12.3% |
| SOLUSD | 2% | prior_close | 97/98 | 1 | 83/84 | 1 | 99.0% / 98.8% |
| SOLUSD | 2% | pullback_low | 15/98 | 83 | 9/84 | 75 | 15.3% / 10.7% |
| SOLUSD | 3% | prior_close | 97/98 | 1 | 83/84 | 1 | 99.0% / 98.8% |
| SOLUSD | 3% | pullback_low | 15/98 | 83 | 9/84 | 75 | 15.3% / 10.7% |
| SOLUSD | 5% | prior_close | 97/98 | 1 | 83/84 | 1 | 99.0% / 98.8% |
| SOLUSD | 5% | pullback_low | 15/98 | 83 | 9/84 | 75 | 15.3% / 10.7% |
| SOLUSD | 8% | prior_close | 97/98 | 1 | 83/84 | 1 | 99.0% / 98.8% |
| SOLUSD | 8% | pullback_low | 15/98 | 83 | 9/84 | 75 | 15.3% / 10.7% |
| UNIUSD | 2% | prior_close | 90/98 | 8 | 148/154 | 6 | 91.8% / 96.1% |
| UNIUSD | 2% | pullback_low | 12/98 | 86 | 10/154 | 144 | 12.2% / 6.5% |
| UNIUSD | 3% | prior_close | 90/98 | 8 | 148/154 | 6 | 91.8% / 96.1% |
| UNIUSD | 3% | pullback_low | 12/98 | 86 | 10/154 | 144 | 12.2% / 6.5% |
| UNIUSD | 5% | prior_close | 90/98 | 8 | 148/154 | 6 | 91.8% / 96.1% |
| UNIUSD | 5% | pullback_low | 12/98 | 86 | 10/154 | 144 | 12.2% / 6.5% |
| UNIUSD | 8% | prior_close | 90/98 | 8 | 148/154 | 6 | 91.8% / 96.1% |
| UNIUSD | 8% | pullback_low | 12/98 | 86 | 10/154 | 144 | 12.2% / 6.5% |
| SUIUSD | 2% | prior_close | 15/15 | 0 | 14/14 | 0 | 100.0% / 100.0% |
| SUIUSD | 2% | pullback_low | 0/15 | 15 | 2/14 | 12 | 0.0% / 14.3% |
| SUIUSD | 3% | prior_close | 15/15 | 0 | 14/14 | 0 | 100.0% / 100.0% |
| SUIUSD | 3% | pullback_low | 0/15 | 15 | 2/14 | 12 | 0.0% / 14.3% |
| SUIUSD | 5% | prior_close | 15/15 | 0 | 14/14 | 0 | 100.0% / 100.0% |
| SUIUSD | 5% | pullback_low | 0/15 | 15 | 2/14 | 12 | 0.0% / 14.3% |
| SUIUSD | 8% | prior_close | 15/15 | 0 | 14/14 | 0 | 100.0% / 100.0% |
| SUIUSD | 8% | pullback_low | 0/15 | 15 | 2/14 | 12 | 0.0% / 14.3% |
| ONDOUSD | 2% | prior_close | 20/20 | 0 | 17/17 | 0 | 100.0% / 100.0% |
| ONDOUSD | 2% | pullback_low | 5/20 | 15 | 0/17 | 17 | 25.0% / 0.0% |
| ONDOUSD | 3% | prior_close | 20/20 | 0 | 17/17 | 0 | 100.0% / 100.0% |
| ONDOUSD | 3% | pullback_low | 5/20 | 15 | 0/17 | 17 | 25.0% / 0.0% |
| ONDOUSD | 5% | prior_close | 20/20 | 0 | 17/17 | 0 | 100.0% / 100.0% |
| ONDOUSD | 5% | pullback_low | 5/20 | 15 | 0/17 | 17 | 25.0% / 0.0% |
| ONDOUSD | 8% | prior_close | 20/20 | 0 | 17/17 | 0 | 100.0% / 100.0% |
| ONDOUSD | 8% | pullback_low | 5/20 | 15 | 0/17 | 17 | 25.0% / 0.0% |
| LDOUSD | 2% | prior_close | 16/16 | 0 | 26/26 | 0 | 100.0% / 100.0% |
| LDOUSD | 2% | pullback_low | 0/16 | 16 | 1/26 | 25 | 0.0% / 3.9% |
| LDOUSD | 3% | prior_close | 16/16 | 0 | 26/26 | 0 | 100.0% / 100.0% |
| LDOUSD | 3% | pullback_low | 0/16 | 16 | 1/26 | 25 | 0.0% / 3.9% |
| LDOUSD | 5% | prior_close | 16/16 | 0 | 26/26 | 0 | 100.0% / 100.0% |
| LDOUSD | 5% | pullback_low | 0/16 | 16 | 1/26 | 25 | 0.0% / 3.9% |
| LDOUSD | 8% | prior_close | 16/16 | 0 | 26/26 | 0 | 100.0% / 100.0% |
| LDOUSD | 8% | pullback_low | 0/16 | 16 | 1/26 | 25 | 0.0% / 3.9% |
| WIFUSD | 2% | prior_close | 13/13 | 0 | 12/12 | 0 | 100.0% / 100.0% |
| WIFUSD | 2% | pullback_low | 0/13 | 13 | 1/12 | 11 | 0.0% / 8.3% |
| WIFUSD | 3% | prior_close | 13/13 | 0 | 12/12 | 0 | 100.0% / 100.0% |
| WIFUSD | 3% | pullback_low | 0/13 | 13 | 1/12 | 11 | 0.0% / 8.3% |
| WIFUSD | 5% | prior_close | 13/13 | 0 | 12/12 | 0 | 100.0% / 100.0% |
| WIFUSD | 5% | pullback_low | 0/13 | 13 | 1/12 | 11 | 0.0% / 8.3% |
| WIFUSD | 8% | prior_close | 13/13 | 0 | 12/12 | 0 | 100.0% / 100.0% |
| WIFUSD | 8% | pullback_low | 0/13 | 13 | 1/12 | 11 | 0.0% / 8.3% |

## Repeats

Repeats: none

