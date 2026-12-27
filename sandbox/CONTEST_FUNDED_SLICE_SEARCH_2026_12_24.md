# Depth-capped Monte Carlo slice search — 2026-12-24

Paper test only. Read-only on all live bot, Scout, contest, book, cache, DB, racer and push files. No live state was changed.

## Live contest Scout sizing check

- Open trade in `racer_live_state.json` and `contest_account.json`: `BUY:NEAR-1798150620`, NEARUSD, entry 2.2355, notional $295.25 on the $1,000.00 tier slot.
- Share of the $1,000 book: **29.525%** (about 29.5%). Share of the current balance at entry $1,031.47: 28.624%.
- That $295.25 is not a fixed 30% setting. It is slot $1,000.00 x tide 0.5000 x champion 0.5905 = $295.25. The open trade kept the old unfiltered setting (stop 0.015, no filters). The old rule applied the tide OUT multiplier 0.50 (`racer_live.py` line 61) and the champion size multiplier 0.5905 (`overwatch_optimizer.size_multiplier()`; `racer_live.py` lines 1481 / 1485).
- Base sizing is set by `_risk_values()` in `racer_live.py` (lines 767 to 782): risk_mode `percent`, risk_value **0.05** (5.00% of balance per trade), stop 0.02671, notional = min(tier `slot_usd`, risk_dollars / stop). Those values are in `racer_config.json` lines 58 (risk_value) and 12 / 21 / 30 / 39 (slot_usd by tier).
- **Important:** the now-live filtered rank 1 rule turns OFF the tide size step (`racer_live.py` line 1470) and the champion shortcut (line 1616). It also allows one position at a time (line 1456). So new entries use the base slot cap directly, not the old $295.25 mix:

| Tier | Start book | Tier slot cap | Risk 5% / live stop 2.671% | Filtered live base notional | Share of tier book |
|---|---:|---:|---:|---:|---:|
| $1,000.00 | $1,000.00 | $1,000.00 | $1,871.96 | $1,000.00 | 100.000% |
| $10,000.00 | $10,000.00 | $5,000.00 | $18,719.58 | $5,000.00 | 50.000% |
| $25,000.00 | $25,000.00 | $5,000.00 | $46,798.95 | $5,000.00 | 20.000% |
| $100,000.00 | $100,000.00 | $5,000.00 | $187,195.81 | $5,000.00 | 5.000% |

The open NEAR is 29.525% of the $1,000 book because of the old tide and champion multipliers. New filtered-rule entries at the $1,000 tier use the full $1,000 slot (100% of the start book); the other tiers use $5,000 slots (50% / 20% / 5% of their start books).

## Method

- Trade pool: same 528 exact-live-rule trades from both tapes and both halves (A_H1 218, A_H2 201, B_H1 43, B_H2 66); each trade has its net move after cost and worst open mark after cost scaled by the slice.
- Depth cap is ON for every case: each funded trade notional is capped at 20% of that coin's 1-minute dollar volume = median hourly USD volume x 0.20 / 60.
- 10,000 funded accounts per tier and slice; fresh tier principal; loss line 3% under principal; gross paycheck 12% of principal at +24% of principal; 80% player share; repeat until the loss line; 20,000-trade cap per account.
- Slices tested: 25%, 30%, 35%, 40%, 50%, 60% of current balance per trade. Pass rates from the same tape's rank 1 tier test: $1,000.00 = 32.95%, $10,000.00 = 28.41%, $25,000.00 = 37.50%, $100,000.00 = 26.14%.
- Money line uses the fee on every attempt: `pass rate x expected net per funded account - tier fee`. Accounts still alive at the 20,000-trade cap count the paychecks received up to the cap.

## Requested slices: 25% to 60% with depth cap

| Tier | Slice | Expected net per funded account | Mean paychecks | Median paychecks | Share pay nothing | Share hit line | Share alive at cap | Net per attempt (fee every attempt) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000.00 | 25% | $3,250.74 | 33.8619 | 10.00 | 42.64% | 90.22% | 9.78% | $1,051.27 |
| $1,000.00 | 30% | $1,816.18 | 18.9185 | 1.00 | 48.75% | 99.12% | 0.88% | $578.51 |
| $1,000.00 | 35% | $1,137.52 | 11.8492 | 0.00 | 53.49% | 99.97% | 0.03% | $354.86 |
| $1,000.00 | 40% | $746.28 | 7.7737 | 0.00 | 57.87% | 100.00% | 0.00% | $225.93 |
| $1,000.00 | 50% | $451.56 | 4.7038 | 0.00 | 62.85% | 100.00% | 0.00% | $128.81 |
| $1,000.00 | 60% | $304.68 | 3.1737 | 0.00 | 67.00% | 100.00% | 0.00% | $80.41 |
| $10,000.00 | 25% | $34,970.69 | 36.4278 | 45.00 | 20.21% | 21.32% | 78.68% | $9,844.86 |
| $10,000.00 | 30% | $35,148.86 | 36.6134 | 45.00 | 21.06% | 22.36% | 77.64% | $9,895.47 |
| $10,000.00 | 35% | $35,798.50 | 37.2901 | 46.00 | 20.85% | 21.99% | 78.01% | $10,080.03 |
| $10,000.00 | 40% | $35,581.25 | 37.0638 | 46.00 | 21.29% | 22.78% | 77.22% | $10,018.31 |
| $10,000.00 | 50% | $35,943.55 | 37.4412 | 46.00 | 20.52% | 21.86% | 78.14% | $10,121.24 |
| $10,000.00 | 60% | $35,943.55 | 37.4412 | 46.00 | 20.52% | 21.86% | 78.14% | $10,121.24 |
| $25,000.00 | 25% | $42,458.40 | 17.6910 | 18.00 | 1.93% | 1.93% | 98.07% | $15,671.90 |
| $25,000.00 | 30% | $42,458.40 | 17.6910 | 18.00 | 1.93% | 1.93% | 98.07% | $15,671.90 |
| $25,000.00 | 35% | $42,458.40 | 17.6910 | 18.00 | 1.93% | 1.93% | 98.07% | $15,671.90 |
| $25,000.00 | 40% | $42,458.40 | 17.6910 | 18.00 | 1.93% | 1.93% | 98.07% | $15,671.90 |
| $25,000.00 | 50% | $42,458.40 | 17.6910 | 18.00 | 1.93% | 1.93% | 98.07% | $15,671.90 |
| $25,000.00 | 60% | $42,458.40 | 17.6910 | 18.00 | 1.93% | 1.93% | 98.07% | $15,671.90 |
| $100,000.00 | 25% | $32,467.20 | 3.3820 | 3.00 | 0.00% | 0.00% | 100.00% | $7,485.75 |
| $100,000.00 | 30% | $32,467.20 | 3.3820 | 3.00 | 0.00% | 0.00% | 100.00% | $7,485.75 |
| $100,000.00 | 35% | $32,467.20 | 3.3820 | 3.00 | 0.00% | 0.00% | 100.00% | $7,485.75 |
| $100,000.00 | 40% | $32,467.20 | 3.3820 | 3.00 | 0.00% | 0.00% | 100.00% | $7,485.75 |
| $100,000.00 | 50% | $32,467.20 | 3.3820 | 3.00 | 0.00% | 0.00% | 100.00% | $7,485.75 |
| $100,000.00 | 60% | $32,467.20 | 3.3820 | 3.00 | 0.00% | 0.00% | 100.00% | $7,485.75 |

## Best slice per tier

| Tier | Best slice | Expected net per funded account | Mean / median paychecks | Share pay nothing | Share hit line | Share of trades capped | Net per attempt (fee every attempt) |
|---|---:|---:|---|---:|---:|---:|---:|
| $1,000.00 | 25% | $3,250.74 | 33.8619 / 10.00 | 42.64% | 90.22% | 18.51% | $1,051.27 |
| $10,000.00 | 50% | $35,943.55 | 37.4412 / 46.00 | 20.52% | 21.86% | 100.00% | $10,121.24 |
| $25,000.00 | 25% | $42,458.40 | 17.6910 / 18.00 | 1.93% | 1.93% | 100.00% | $15,671.90 |
| $100,000.00 | 25% | $32,467.20 | 3.3820 / 3.00 | 0.00% | 0.00% | 100.00% | $7,485.75 |

The same random seed is used for every slice inside a tier (common random numbers). When the depth cap binds every active trade, slice changes are exact ties, not noise. The table shows the lowest slice of each exact tie.

- Tie at $10,000.00: 50%, 60% all give the same net per attempt because the depth cap binds the trades.
- Tie at $25,000.00: 25%, 30%, 35%, 40%, 50%, 60% all give the same net per attempt because the depth cap binds the trades.
- Tie at $100,000.00: 25%, 30%, 35%, 40%, 50%, 60% all give the same net per attempt because the depth cap binds the trades.

## Best slice versus the live path

Two live references are shown:
- **Observed live open**: the NEAR trade at 29.525% of the $1,000 book (about 30%).
- **Filtered live base**: the configured slot share per tier under the now-live filtered rule (100% / 50% / 20% / 5% of tier start book).

| Tier | Best slice | Best net per attempt | Net at observed live 29.525% | Best minus observed live | Net at filtered live slot share | Filtered live share | Best minus filtered live |
|---|---:|---:|---:|---:|---:|---:|---:|
| $1,000.00 | 25% | $1,051.27 | $618.96 | $432.31 | $19.99 | 100.000% | $1,031.28 |
| $10,000.00 | 50% | $10,121.24 | $9,945.44 | $175.80 | $10,121.24 | 50.000% | $0.00 |
| $25,000.00 | 25% | $15,671.90 | $15,671.90 | $0.00 | $15,671.90 | 20.000% | $0.00 |
| $100,000.00 | 25% | $7,485.75 | $7,485.75 | $0.00 | $7,485.75 | 5.000% | $0.00 |

## Plain answer

- $1,000.00 -> 25% (clear best).
- $10,000.00 -> 50% (tied best: 50%, 60%; keep live 50.000% -- same net per attempt because the depth cap binds).
- $25,000.00 -> 25% (tied best: 25%, 30%, 35%, 40%, 50%, 60%; keep live 20.000% -- same net per attempt because the depth cap binds).
- $100,000.00 -> 25% (tied best: 25%, 30%, 35%, 40%, 50%, 60%; keep live 5.000% -- same net per attempt because the depth cap binds).
- Against the filtered live base slot, change size: $1,000.00 cut from 100.000% to 25% and gain $1,031.28 per attempt.
- No change needed against the filtered live base: $10,000.00 live filtered 50.000% (same net, cap binds); $25,000.00 live filtered 20.000% (same net, cap binds); $100,000.00 live filtered 5.000% (same net, cap binds).
- Higher-tier slices are ties because the depth cap is the real position limit; changing the slice percentage there does not change the dollars traded.

## Files

- `contest_funded_slice_search_2026_12_24.json` — full JSON.
- `CONTEST_FUNDED_SLICE_SEARCH_2026_12_24.md` — this report.
- `contest_funded_slice_search_2026_12_24.py` — script.

