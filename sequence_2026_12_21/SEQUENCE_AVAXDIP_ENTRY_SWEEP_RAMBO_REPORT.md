# AVAX dip entry sweep with exit fixed (Rambo)

- Created: 2026-12-23T00:53:45+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.
- AVAXUSD only. Real Scout watch-row path: watch close -> row net >= push figure within 90 minutes -> enter at push price. Exit fixed at goal +5%, stop -2%, hold 90 minutes (stop first on tie, timeout at close). Full $1,000 slot, one position, no swap.
- Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts every 5th day; unseen 39-day slice full tape and 8 starts.
- Qualification: main trades >= 10, main net > $0, unseen net > $0. Main trades < 10 are marked THIN and do not count. Unseen trades < 10 are marked * (short unseen sample).

## 1. One dial at a time (baseline = 15m, 2.5% drop, 0.625% pullback, $0.10 push)

| Dial | Window m | Dip % | Pullback % | Push $ | Main passes | Median days | Main net $ | Main trades | Thin? | Main worst $ | Floor touches | Unseen net $ | Unseen trades | Unseen worst $ | Unseen 8-start passes/floor | Qualifies |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---|
| window | 10 | 2.5 | 0.625 | 0.10 | 27/45 | 92.69 | $189.12 | 24 | unseen* | $979.04 | 4 | $78.62 | 5* | $992.77 | 0/8 / 0 | YES |
| window | 15 | 2.5 | 0.625 | 0.10 | 31/45 | 76.25 | $328.91 | 33 | unseen* | $997.25 | 1 | $100.04 | 6* | $992.77 | 0/8 / 0 | YES |
| window | 30 | 2.5 | 0.625 | 0.10 | 23/45 | 61.52 | $264.77 | 53 | unseen* | $976.75 | 9 | $52.69 | 9* | $999.38 | 0/8 / 0 | YES |
| window | 60 | 2.5 | 0.625 | 0.10 | 13/45 | 51.52 | $365.56 | 88 | no | $994.58 | 21 | $10.01 | 12 | $998.88 | 0/8 / 6 | YES |
| dip | 15 | 1.5 | 0.625 | 0.10 | 16/45 | 76.66 | $268.66 | 108 | no | $975.75 | 18 | $187.05 | 23 | $992.77 | 6/8 / 0 | YES |
| dip | 15 | 2.5 | 0.625 | 0.10 | 31/45 | 76.25 | $328.91 | 33 | unseen* | $997.25 | 1 | $100.04 | 6* | $992.77 | 0/8 / 0 | YES |
| dip | 15 | 3.5 | 0.625 | 0.10 | 0/45 | - | $136.00 | 10 | unseen* | $963.09 | 8 | $23.47 | 2* | $998.98 | 0/8 / 0 | YES |
| dip | 15 | 5 | 0.625 | 0.10 | 0/45 | - | $59.98 | 4 | YES (main<10) | $983.43 | 1 | $24.37 | 1* | $998.98 | 0/8 / 0 | NO |
| pullback | 15 | 2.5 | 0.25 | 0.10 | 28/45 | 68.75 | $285.80 | 35 | unseen* | $992.35 | 4 | $69.81 | 8* | $993.70 | 0/8 / 0 | YES |
| pullback | 15 | 2.5 | 0.5 | 0.10 | 28/45 | 68.36 | $303.48 | 34 | unseen* | $997.25 | 4 | $102.90 | 6* | $993.70 | 0/8 / 0 | YES |
| pullback | 15 | 2.5 | 0.625 | 0.10 | 31/45 | 76.25 | $328.91 | 33 | unseen* | $997.25 | 1 | $100.04 | 6* | $992.77 | 0/8 / 0 | YES |
| pullback | 15 | 2.5 | 1 | 0.10 | 30/45 | 73.37 | $320.28 | 29 | unseen* | $997.25 | 4 | $89.53 | 7* | $999.38 | 0/8 / 0 | YES |
| pullback | 15 | 2.5 | 1.5 | 0.10 | 24/45 | 58.76 | $219.94 | 30 | unseen* | $960.34 | 10 | $66.92 | 7* | $998.99 | 0/8 / 0 | YES |
| push | 15 | 2.5 | 0.625 | 0.10 | 31/45 | 76.25 | $328.91 | 33 | unseen* | $997.25 | 1 | $100.04 | 6* | $992.77 | 0/8 / 0 | YES |
| push | 15 | 2.5 | 0.625 | 1.00 | 31/45 | 76.25 | $294.22 | 34 | unseen* | $996.37 | 1 | $100.56 | 6* | $998.31 | 0/8 / 0 | YES |
| push | 15 | 2.5 | 0.625 | 5.00 | 28/45 | 68.75 | $226.43 | 27 | unseen* | $977.12 | 4 | $75.58 | 6* | $1,000.00 | 0/8 / 0 | YES |

## 2. Best two changes together

- Combined changes: **push=1.0 + pullback=0.01** -> window 15m, dip 2.5%, pullback 1.000%, push $1.00.
- Result: 31/45 passes, median 76.26 days, net $326.07 on 28 trades, worst balance $997.25, 3 floor touches. Unseen: $90.91 on 7 trades, worst balance $1,000.00, 0/8 starts passed, 0 floor touches; qualifies True.

## 3. Best entry and comparison with current rule

- **Best entry:** window 15m, dip 2.5%, pullback 0.625%, push $0.10.
- **Plain rule:** Buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +5%, stop -2%, hold 90 minutes.
- **Against current (15m, 2.5%, 0.625%, $0.10):** passes 31/45 vs 31/45; net $328.91 vs $328.91 on 33 vs 33 trades; unseen $100.04 on 6 vs $100.04 on 6 trades. Median days 76.25 vs 76.25; worst balance $997.25 vs $997.25; floor touches 1 vs 1.
- **Verdict:** current entry is already the best under this sweep.

## 4. Controls and limits

- AVAXUSD only; real watch-row path; own spread 0.0348% from spread_table.json; full $1,000 slot; one position; no swap.
- Exit fixed at goal +5%, stop -2%, hold 90 minutes; wait cap 90 minutes; stop first on ties; timeout at close.
- Baseline matches c4e10e4/d400b0b exactly: 15m, 2.5% drop, 0.625% turn-up, $0.10 push -> 31/45, +$328.91 on 33 main trades, +$100.04 on 6 unseen trades.
- Qualification: main trades >= 10, main net > $0, unseen net > $0. Main trades < 10 are marked THIN and do not count. Unseen trades < 10 are marked * (short unseen sample).
- Best rank: main passes, main net, fewer floor touches, unseen net, fewer main trades. Better entry needs more main passes than baseline, or same passes and more net, while qualified.
- Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts; unseen 39-day slice full tape and 8 starts.

Files: `sweep_out/sequence_avaxdip_entry_sweep_rambo.json`, `sequence_avaxdip_entry_sweep_2026_12_23.py`, this report.
