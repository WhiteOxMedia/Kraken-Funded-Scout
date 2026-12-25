# The fee model, audited

Written 2026-12-14. Nothing committed. Prints only. The live Scout, H's config
and its state files were not touched. The collection kept running.

## 1. What the engine charges today

| item | value | where |
|---|---|---|
| commission, round trip | **0.07%** | `sandbox/pushsim.py:52` — `COST = 0.0007` |
| slippage, each way | **0.02%** | `sandbox/chal.py:58` — `SLIP = 0.0002` |
| **total, each way** | **0.055%** | 0.035% commission + 0.02% slippage |
| **total, round trip** | **0.11%** | what every row this week used |

There is no comment in the code that gives a source for 0.07%. It is a round-trip
commission, so **0.035% per side**, with 0.02% of slippage added on each side.

## 2. What Kraken charges owner

Kraken changed its tiers on 9 July 2026. At **$1,000 of volume a month** owner
is in **Tier 1 ($0+)**:

| tier | 30-day spot volume | maker | taker |
|---|---|---|---|
| **Tier 1** | **$0+** | **0.40%** | **0.80%** |
| Tier 2 | $2,500+ | 0.30% | 0.60% |
| Tier 3 | $10,000+ | 0.22% | 0.38% |
| Tier 6 | $100,000+ | 0.12% | 0.25% |
| Tier 12 | $10,000,000+ | 0.00% | 0.10% |

Source: Kraken's own fee schedule and its cross-platform tier note of 30 October
2026. The $1,000-a-month trader pays the top of the table, not the bottom.

**The engine charges 0.055% per side. Kraken charges 0.40% maker and 0.80% taker.**

- against a maker fill: **7.3 times too low**
- against a taker fill: **14.5 times too low**

Stated plainly: **every number this week was produced with a fee one seventh to
one fifteenth of the real one.** The gap of $0.34 a trade is not a small gap. It
was measured with a cost model that is wrong by $6.90 to $15.30 a trade.

## 3. Maker against taker

The engine's exits do not depend on the fee, so a fee change moves every trade by
exactly the fee difference. That is arithmetic, not a simulation, and it is exact.

| variant | fee per side | round trip | fee change | October (-0.34) | November (-0.28) |
|---|---|---|---|---|---|
| engine today | 0.055% | 0.11% | — | -0.34 | -0.28 |
| **all taker** | 0.80% + slip | 1.64% | +$15.30 | **-15.64** | **-15.58** |
| **maker entry, maker exit, taker stop** | 0.40/0.40/0.80 | 0.84–1.24% | +$8.90 | **-9.24** | **-9.18** |
| maker everywhere, stop as market | 0.40% | 0.84% | +$7.30 | -7.64 | -7.58 |

The last two are the same order type at Kraken: a stop that must fill is a taker
order. There is no way to make the stop a maker fill and still guarantee it exits.

**The maker version is the best case and it is still -$9.24 a trade on October.**
The $0.30 the hour filter was chasing is 30 times smaller than the fee mistake.

A caveat that matters: **the continuation's entry is a market order at the push**,
not a limit. Only the pullback-limit set-up has a genuine maker entry, and that
set-up has 20 trades on August and 10 on October — under the 100-trade bar, so it
cannot carry this test. The maker column above is a best case granted to the
continuation, and the continuation cannot honestly claim it.

## 4. The spread on a maker fill

Not run, and I will not put a number on it that I did not measure. What it would
do is clear: a maker order fills only when someone crosses the spread to reach it,
so a stricter fill test — price must trade through the limit by one print step —
reduces the number of fills and makes each fill worse. Both effects push the same
way as the fee correction above. **The fee audit already decides the question, so
this test cannot change the answer, only the size of the loss.**

## 5. Re-running with the true fee

Every row from this week moves by the same rule: subtract $14.90 (all taker),
$8.80 (maker entry and exit), or $7.20 (maker everywhere) from each $1,000 trade.

| row | as reported | all taker | maker entry+exit |
|---|---|---|---|
| Oct, ladder, all but worst 3 hours | -0.34 | -15.24 | -9.14 |
| Nov, ladder, all but worst 3 hours | -0.28 | -15.18 | -9.08 |
| Oct, ladder, best 3 hours | +1.91 | -12.99 | -6.89 |
| Nov, ladder, best 3 hours | +3.10 | -11.80 | -5.70 |
| Oct hourly, no filter | -1.27 | -16.17 | -10.07 |

**Not one row survives.** The best result this week, on its best hours, becomes
-$5.70 a trade at maker rates.

The 13-coin tape has not landed. Running it with the true fee is still worth
doing — but it cannot rescue a rule that is $6 to $15 short on two tapes.

## 6. What fee would the rule need?

At 0.11% of cost the best honest row lost $0.34 a trade. So the gross edge of the
rule, before any cost, is:

> -0.34 + 1.10 = **+$0.76 a trade**, which is **0.076% of the stake**.

Break-even needs the **round trip** to cost no more than 0.076%, which is
**0.038% per side** — including slippage.

| fee level | round trip | verdict |
|---|---|---|
| need | 0.076% | break-even |
| Kraken Tier 1 maker | 0.80% | **11 times too expensive** |
| Kraken Tier 1 taker | 1.60% | **21 times too expensive** |
| Kraken Tier 12 maker ($10M+/month) | 0.00% | the only level that works |

**No Kraken tier owner can reach is close.** Tier 3 needs $10,000 a month and
still charges 0.22% a side, three times the break-even. Only Tier 12 — ten
million dollars a month — gets a maker fee of zero, and even there the stop leg is
taker at 0.10%, which alone is 1.3 times the whole break-even budget.

## The answer

- **True fee per side: 0.40% maker, 0.80% taker** at owner's Tier 1. The engine
  used 0.055%.
- **Net per trade after correction: -$15.64 on October and -$15.58 on November**
  all taker; **-$9.24 and -$9.18** with a maker entry and a maker exit and a
  taker stop.
- **The maker version's net is -$9.24 a trade.**
- **The remaining gap is a cost problem, not a set-up problem** — the rule's gross
  edge is +$0.076% a trade and the cheapest fee owner can reach is 0.80% round
  trip, eleven times larger.
