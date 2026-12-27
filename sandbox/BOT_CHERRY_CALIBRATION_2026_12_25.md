# Bot cherry-picker calibration against real fees — 2026-12-25

No live bot setting, Scout rule, order, or live file was changed. Only the
offline replay and sandbox test scripts were written.

## Data and method

- 13-coin contest watch list: ADA, AVAX, BTC, ETH, HYPE, NEAR, SOL, SUI,
  TAO, TRX, UNI, XRP, ZEC.
- Back tape: `race_bars_back.npz`, strict unseen 2026-01-01..2026-08-12,
  224 days, split into two 112-day halves.
- Front tape: `race_bars.npz`, 2026-08-13..2026-12-20, 130 days, split into
  two 65-day halves.
- Exits are close-based (live 60-second tick checks current price), stop
  checked before goal, 180-minute time stop, no trail.
- Ticket = 35% of available cash; buys blocked when cash < $50. Starting
  cash = $379.39 (live cherry-picker balance on 2026-12-24).
- Flat round-trip fee charged on the ticket; no spread added. Break-even
  win rate = (stop + fee) / (goal + stop).
- Same-coin duplicate-buy cooldown = 90 minutes; one open trade at a time.

## 1. Exact live rule

Entry: strongest coin up >= +2.50% over 24 minutes while BTC 15m completed
close is above a rising EMA20. Goal +2.60%, stop -1.25%, hold 180 min.

Back tape halves (start cash $379.39 each half):

| Fee | Half | Trades | Win rate | Break-even win rate | Net USD/trade | Net %/trade | Total net USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1.60% | H1 | 184 | 30.98% | 74.03% | -$1.2849 | -1.5032% | -$236.42 |
| 1.60% | H2 | 192 | 23.96% | 74.03% | -$1.3780 | -1.7672% | -$264.58 |
| 1.80% | H1 | 184 | 30.43% | 79.22% | -$1.3793 | -1.7032% | -$253.79 |
| 1.80% | H2 | 192 | 23.44% | 79.22% | -$1.4537 | -1.9672% | -$279.11 |
| 0.80% | H1 | 184 | 34.24% | 53.25% | -$0.7586 | -0.7032% | -$139.58 |
| 0.80% | H2 | 192 | 28.12% | 53.25% | -$0.9497 | -0.9672% | -$182.34 |

Front tape halves (also negative on both halves at all three fees):

| Fee | Half | Trades | Win rate | Break-even win rate | Net USD/trade | Net %/trade |
|---|---:|---:|---:|---:|---:|---:|
| 1.60% | H1 | 199 | 26.13% | 74.03% | -$1.3269 | -1.6984% |
| 1.60% | H2 | 94 | 20.21% | 74.03% | -$1.8610 | -1.8676% |
| 1.80% | H1 | 199 | 26.13% | 79.22% | -$1.4028 | -1.8984% |
| 1.80% | H2 | 94 | 20.21% | 79.22% | -$2.0005 | -2.0676% |
| 0.80% | H1 | 199 | 30.15% | 53.25% | -$0.8921 | -0.8984% |
| 0.80% | H2 | 94 | 25.53% | 53.25% | -$1.2023 | -1.0676% |

The exact rule loses at all three fees on both back-tape halves and both
front-tape halves. Win rate is far below the break-even win rate at 1.60%
and 1.80%.

Files:
- `bot_cherry_live_eval.py`
- `bot_cherry_live_rule_result.json`
- Bot repo committed replay: `replay_cherry_gear1.py` and
  `replay_cherry_gear1_results.json`.

## 2. Search for a setting that clears 1.60% on both halves

Cost: 1.60% round-trip flat fee. Axes searched at signal level:
goal 1.0-10.0% (10 values), stop 0.5-5.0% (10 values), hold 30-720 min
(7 values), entry move 1.0-6.0% (9 values), all 8,191 non-empty coin
subsets, minimum 20 trades per half. Total: all 8,191 coin subsets across
6,300 parameter configs (700 configs had at least one subset with 20+
trades per half and were scored).

- Subsets with positive net on both back-tape halves: **0**.
- Top 40 signal-level attempts were then portfolio-checked with the exact
  35% ticket / $50 floor / one-trade rule: **0** cleared the fee on both
  halves.

Best signal-level attempt (still negative both halves):
BTC+TAO+ZEC, goal +8%, stop -5%, hold 720m, entry >= +5%: H1 -0.2325%,
H2 -0.3345% net per trade (104 / 172 signals).

Best portfolio-checked attempt (still negative both halves):
ADA+BTC+ETH+SUI+XRP+ZEC, goal +4%, stop -3%, hold 720m, entry >= +5%:
H1 9 trades, 44.44% win, -1.1168% net/trade (-$1.5001/trade, -$13.50);
H2 16 trades, 50.00% win, -0.9013% net/trade (-$1.2156/trade, -$19.45);
front tape H1 14 trades -1.1230%, H2 9 trades +1.3431% (inconsistent).

The best portfolio-checked attempt is less negative than the live rule on
the back-tape halves (live at 1.60%: H1 -1.5032%, H2 -1.7672%) but it does
not clear the fee on both halves and is not consistent on the front tape.
Ticket size 10-100% was checked on the best portfolio candidate: mean net
% per trade is unchanged (H1 -1.1168%, H2 -0.9013%); ticket size only
scales USD risk and does not change the sign. **No candidate clears 1.60%
on both halves. Nothing was promoted; Anthony decides.**

Files:
- `bot_cherry_fee_search.py`
- `bot_cherry_fee_search_result.json`
- `bot_cherry_candidates.py`
- `bot_cherry_fee_candidates_result.json`

## 3. Mutation audit CI

`kraken_xrp_trading_bot/.github/workflows/bot-mutation-audit.yml` now
checks out `WhiteOxMedia/Kraken-Funded-Scout` (override with
`vars.SCOUT_GIT_REPO`; ref override `vars.SCOUT_GIT_REF`) into `scout`,
locates the audit tool in either the old root layout or the new
`scout/engine/scratch/` layout, copies the Scout engine tree to the
hardcoded sibling path for the drives, runs the audit with
`BOT_MUTATION_AUDIT_BOT`, and uploads the journal and report. Trading code
is untouched.
