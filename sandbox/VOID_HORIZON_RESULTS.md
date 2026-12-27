# The horizon, at the real fee

Written 2026-12-14. Code: `sandbox/fees.py` (the fee table), `sandbox/horizon.py`,
logs `sandbox/logs/hor_oct.log` and `hor_nov.log`. Prints only, push accounting.
Nothing committed. The live Scout, H's config and its state files were not
touched. The collection kept running.

## 1. The fee is now a table in the code

`sandbox/fees.py` holds Kraken's published tiers as fractions per side:

| name | maker | taker | note |
|---|---|---|---|
| spot1 | 0.40% | 0.80% | $0+ a month — **the default** |
| spot2 | 0.30% | 0.60% | $2.5K+ |
| spot3 | 0.22% | 0.38% | $10K+ |
| spot6 | 0.12% | 0.25% | $100K+ |
| spot12 | 0.00% | 0.10% | $10M+ |
| fut1 | 0.02% | 0.05% | futures |
| app | 1.00% | 1.00% | Kraken app instant, plus spread |
| krakenplus | 0.00% | 0.00% | Kraken+ waives the app fee to $10K/month |

`pushsim.COST` was **0.0007** and is now **0.016** — spot Tier 1 taker on both
legs. The old value was 11 times too low. Slippage stays 0.0002 a side.

One trap found and fixed: the old code folded the fee into the **push level**, so
raising the fee raised the price a trade had to reach by 1.6% and nothing ever
pushed. The buffer is now its own constant, `pushsim.PUSH_BUFFER = 0.0007`, and
the fee touches P&L only.

## 2. Every row now prints the fee budget

At spot Tier 1 taker: **break-even move 1.64% = $16.40 per $1,000 trade** — 0.80%
a side, twice, plus 0.02% of slippage a side. **A set-up is good only if its
median run is 3 × 1.64% = 4.92%.**

## 3. The horizon test — October, 3 coins, 14 days

`x BE` is the median run divided by the break-even move.

| kind | hold | cap | trd | /mth | median run | x BE | net | worst |
|---|---|---|---|---|---|---|---|---|
| cont5 | 4h | 5% | 209 | 448 | 0.47% | **0.29** | -17.27 | -70.9 |
| cont5 | 12h | 5% | 141 | 302 | 0.61% | 0.37 | -17.94 | -82.2 |
| cont5 | 24h | 8% | 222 | 476 | 0.68% | 0.41 | -17.32 | -98.3 |
| cont5 | 72h | 5% | 277 | 594 | 0.62% | 0.38 | -17.33 | -82.2 |
| **cont5** | **168h** | **8%** | 1,293 | 2,771 | **4.16%** | **2.54** | -16.66 | -112.2 |
| cont5 | 168h | 5% | 519 | 1,112 | 3.59% | 2.19 | -17.08 | -82.2 |
| range30 | 72h | 5% | 189 | 405 | 0.53% | 0.33 | -17.88 | -82.2 |
| hourly | 168h | 8% | 357 | 765 | 3.62% | 2.21 | -17.29 | -112.2 |
| trend | 168h | 5% | 244 | 523 | 2.15% | 1.31 | -17.88 | -82.2 |

**The longer hold buys real room: the median run goes from 0.47% at four hours to
4.16% at a week — nine times bigger for the same fee.** That is the point the
user made and the data agrees with it.

**But no row reaches 3 × break-even.** The best is 2.54×. And every row loses
money: **the best net is -$16.66 a trade**, which is the fee itself ($16.40) plus
a few cents.

The reason is brutal and simple: at a 168-hour hold the **win rate is 0.0%**. The
price runs 3.6% to 4.2% in the trade's favour at some point, and a fixed-time exit
captures **none of it** — it sells wherever price happens to be when the clock
runs out. The run is real; the exit does not take it.

A caveat on sample: a 7-day hold on a 14-day tape allows only a few independent
windows, and the counts above come from many overlapping entries. The rows are
directions, not findings, on this tape length.

## 4. Fee paths on the best horizon (168h, cont5, 8% cap, run 4.16%)

| path | break-even move | net per trade | x BE |
|---|---|---|---|
| spot Tier 1 (0.40 / 0.80) | 1.64% | **-16.66** | 2.54 |
| spot Tier 3 (0.22 / 0.38), $10K a month | 0.80% | **-8.26** | 5.20 |
| futures Tier 1 (0.02 / 0.05) | 0.14% | **-1.66** | 29.7 |
| Kraken app instant (1.00 + spread) | 2.04% | **-20.66** | 2.04 |
| Kraken+ (fee waived, spread only) | 0.04% | **-0.66** | 104 |

**Even with the fee removed entirely the row loses $0.66 a trade.** That is the
finding of this round: the longest hold has the room and none of the capture.

Which path is real for owner:

- **Futures Tier 1 is not an option.** Kraken does not offer futures volume to US
  customers, and it needs a margin account and contract sizing. Do not count it.
- **Spot Tier 3 needs $10,000 a month of volume** — ten times what he trades. It
  is a hypothetical until the strategy works.
- **The path he actually taps is the app**, because the push goes to his phone.
  That is 1% plus the spread each way: a **2.04%** round trip, the worst number in
  the table.
- **Kraken+ at $4.99 a month waives that 1%** on up to $10,000 a month and leaves
  only the spread. It is the one real path with a break-even under our median run.

## 5. The minimum move per path, and what clears it

| path | minimum round trip honestly | 3x that | best median run in our data | clears? |
|---|---|---|---|---|
| spot Tier 1 | 1.64% | 4.92% | 4.16% | **no** |
| spot Tier 3 | 0.80% | 2.40% | 4.16% | yes, but needs $10K/month |
| futures Tier 1 | 0.14% | 0.42% | 4.16% | yes, but not available in the US |
| Kraken app | 2.04% | 6.12% | 4.16% | **no** |
| Kraken+ | spread only | spread x 3 | 4.16% | yes, and reachable |

**No set-up clears the 3× bar at the fee owner pays on spot Tier 1, and none
clears it on the app either.** The one set-up that clears a reachable path does
so on Kraken+ only, and it still loses $0.66 a trade because the exit gives the
run back.

## The answer

- **Break-even move at the fee owner will really pay:** 1.64% spot Tier 1
  ($16.40 a trade), or 2.04% on the app, or the spread alone with Kraken+.
- **Best horizon and set-up: a 168-hour hold on the five-minute continuation,
  with an 8% disaster cap — median run 4.16%, 2.54× break-even, net -$16.66.**
- **At Kraken+ rates the same row is -$0.66 a trade.**
- The Scout cannot pay for itself on this exchange yet, because its best gross
  edge is about 0.076% a trade and the cheapest reachable fee on a real account is
  a spread it cannot beat. **The next thing to test is the one thing not tested: an
  exit that takes the 3.6% run instead of giving it back — a trailing exit on the
  168-hour horizon.** The room is there; nothing yet collects it.
