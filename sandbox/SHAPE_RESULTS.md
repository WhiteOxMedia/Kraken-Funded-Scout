# Round 6 — the shape of the trade: can any exit shape pay with this entry?

Prints only, push accounting, Funded cost 0.08% round trip ($0.80 on $1,000),
no slip cushion. Entries are the ladder's push rule on the 13-coin print tape
(21 Sep – 30 Nov 2026): a 5-minute rolling-high break signal, then the first
print ≥ signal × (1 + 0.25/1000 + 0.0007) within 60 minutes is the entry; one
slot per coin at a time, so a trade's slot is T hours from its push (T = time
stop). Exits fill at the print that goes through the goal, stop or trail
level. Win = net > 0. Halves = entry time against the tape midpoint
25 Oct 12:00 UTC.

Push counts: **888** at T=24h, **298** at T=72h, **117** at T=168h (the 168h
count is the Round-2/3 ladder set). Script `sandbox/shape.py`, full numbers in
`sandbox/shape_results.json`, log `sandbox/logs/shape.log`. The back collector
was left running; `harmony_back.py` was not started.

Break-even win rate used below is the Round-5 arithmetic at Funded cost:
win nets goal − 0.08%, loss costs stop + 0.08%,
BE = (stop + 0.08) / (goal − 0.08 + stop + 0.08).

## 1. Delivered win-rate matrix

### T = 24h, 888 pushes — all 25 pairs

| goal/stop | n | win % | BE % | above BE | mean $ | median $ | h1 mean (n) | h2 mean (n) | worst $ |
|---|---:|---:|---:|:---:|---:|---:|---:|---:|---:|
| 1/1 | 888 | 44.1 | 54.0 | no | −1.94 | −10.81 | −2.30 (453) | −1.58 (435) | −16.07 |
| 1/2 | 888 | 56.6 | 69.3 | no | −2.84 | +9.21 | −2.77 (453) | −2.92 (435) | −23.43 |
| 1/3 | 888 | 63.5 | 77.0 | no | −2.97 | +9.23 | −2.29 (453) | −3.67 (435) | −37.35 |
| 1/4 | 888 | 66.0 | 81.6 | no | −3.35 | +9.23 | −2.38 (453) | −4.36 (435) | −49.09 |
| 1/5 | 888 | 67.5 | 84.7 | no | −3.56 | +9.24 | −2.35 (453) | −4.82 (435) | −53.03 |
| 2/1 | 888 | 30.5 | 36.0 | no | −2.36 | −10.85 | −2.69 (453) | −2.02 (435) | −16.07 |
| 2/2 | 888 | 42.8 | 52.0 | no | −3.49 | −9.14 | −3.16 (453) | −3.82 (435) | −27.45 |
| 2/3 | 888 | 49.4 | 61.6 | no | −3.66 | −0.75 | −2.93 (453) | −4.43 (435) | −46.90 |
| 2/4 | 888 | 52.5 | 68.0 | no | −4.08 | +2.07 | −2.95 (453) | −5.26 (435) | −49.09 |
| 2/5 | 888 | 54.2 | 72.6 | no | −4.17 | +4.04 | −2.91 (453) | −5.49 (435) | −53.03 |
| 3/1 | 888 | 23.3 | 27.0 | no | −3.09 | −10.87 | −3.47 (453) | −2.69 (435) | −16.07 |
| 3/2 | 888 | 34.6 | 41.6 | no | −4.59 | −20.81 | −3.68 (453) | −5.53 (435) | −27.45 |
| 3/3 | 888 | 42.0 | 51.3 | no | −4.35 | −5.93 | −2.62 (453) | −6.15 (435) | −46.90 |
| 3/4 | 888 | 45.3 | 58.3 | no | −4.65 | −2.99 | −2.78 (453) | −6.60 (435) | −53.17 |
| 3/5 | 888 | 47.0 | 63.5 | no | −4.80 | −1.82 | −2.84 (453) | −6.84 (435) | −53.17 |
| 4/1 | 888 | 19.8 | 21.6 | no | −3.84 | −10.88 | −4.38 (453) | −3.29 (435) | −16.07 |
| 4/2 | 888 | 30.4 | 34.7 | no | −5.65 | −20.82 | −4.63 (453) | −6.71 (435) | −27.45 |
| 4/3 | 888 | 37.5 | 44.0 | no | −5.24 | −9.08 | −3.63 (453) | −6.92 (435) | −46.90 |
| 4/4 | 888 | 41.0 | 51.0 | no | −5.50 | −5.70 | −3.73 (453) | −7.35 (435) | −53.17 |
| 4/5 | 888 | 42.8 | 56.4 | no | −5.59 | −4.57 | −3.72 (453) | −7.54 (435) | −53.17 |
| 5/1 | 888 | 18.1 | 18.0 | **yes** (+0.1 pp) | −4.42 | −10.88 | −4.94 (453) | −3.88 (435) | −16.07 |
| 5/2 | 888 | 28.8 | 29.7 | no | −6.23 | −20.83 | −5.07 (453) | −7.44 (435) | −27.45 |
| 5/3 | 888 | 35.7 | 38.5 | no | −5.98 | −10.55 | −4.35 (453) | −7.67 (435) | −46.90 |
| 5/4 | 888 | 39.3 | 45.3 | no | −6.24 | −6.41 | −4.45 (453) | −8.10 (435) | −53.17 |
| 5/5 | 888 | 41.1 | 50.8 | no | −6.31 | −5.24 | −4.32 (453) | −8.39 (435) | −53.17 |

**Count above break-even with the delivered win rate: 1 of 25** at T=24h
(goal 5% / stop 1%: 18.1% delivered vs 18.0% needed — by 0.1 points, and its
mean is still −$4.42). **Pairs with mean net > 0: 0 of 25.**
Best three by mean at T=24h: 1/1 −$1.94 (n 888, h1 −$2.30, h2 −$1.58);
2/1 −$2.36; 1/2 −$2.84.

Repeated at the other slot lengths (full tables in `shape_results.json`):
- T=72h, 298 pushes: **0 of 25** above break-even, **0 of 25** mean > 0.
  Best mean 1/2 −$1.61 (win 62.4% vs BE 69.3%, h1 −$0.94, h2 −$2.34);
  then 1/1 −$1.69; 1/3 −$2.24.
- T=168h, 117 pushes: **0 of 25** above break-even, **0 of 25** mean > 0.
  Best mean 1/5 −$1.22 (win 81.2% vs BE 84.7%, h1 −$0.56, h2 −$2.04);
  then 1/1 −$1.58; 1/4 −$2.15.

## 2. Inverted shapes (goal at least twice the stop)

18 rows: six shapes × three time stops. Cost 0.08%, print-through fills.

| T | goal/stop | n | win % | BE % | mean $ | median $ | h1 mean (n) | h2 mean (n) | worst $ | trades to +12% |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 24h | 4/2 | 888 | 30.4 | 34.7 | −5.65 | −20.82 | −4.63 (453) | −6.71 (435) | −27.45 | never |
| 24h | 6/2 | 888 | 27.8 | 26.0 | −6.77 | −20.83 | −5.44 (453) | −8.16 (435) | −27.45 | never |
| 24h | 6/3 | 888 | 34.3 | 34.2 | −6.61 | −11.48 | −4.87 (453) | −8.43 (435) | −46.90 | never |
| 24h | 8/3 | 888 | 34.1 | 28.0 | −6.21 | −11.62 | −4.10 (453) | −8.41 (435) | −46.90 | never |
| 24h | 10/4 | 888 | 37.5 | 29.1 | −6.79 | −7.14 | −4.64 (453) | −9.02 (435) | −53.17 | never |
| 24h | 12/5 | 888 | 39.3 | 29.9 | −6.97 | −6.20 | −4.41 (453) | −9.64 (435) | −53.17 | never |
| 72h | 4/2 | 298 | 27.5 | 34.7 | −5.90 | −20.86 | −3.23 (156) | −8.84 (142) | −22.63 | never |
| 72h | 6/2 | 298 | 22.5 | 26.0 | −6.46 | −20.87 | −4.80 (156) | −8.28 (142) | −35.27 | never |
| 72h | 6/3 | 298 | 28.5 | 34.2 | −8.39 | −30.86 | −3.40 (156) | −13.87 (142) | −37.45 | never |
| 72h | 8/3 | 298 | 25.5 | 28.0 | −9.30 | −30.86 | −3.20 (156) | −16.00 (142) | −37.45 | never |
| 72h | 10/4 | 298 | 28.2 | 29.1 | −12.62 | −40.84 | −2.22 (156) | −24.04 (142) | −42.27 | never |
| 72h | 12/5 | 298 | 28.5 | 29.9 | −17.32 | −50.82 | −5.32 (156) | −30.51 (142) | −59.91 | never |
| 168h | 4/2 | 117 | 23.1 | 34.7 | −8.08 | −20.87 | −3.24 (65) | −14.13 (52) | −22.51 | never |
| 168h | 6/2 | 117 | 16.2 | 26.0 | −9.64 | −20.87 | −6.35 (65) | −13.75 (52) | −22.51 | never |
| 168h | 6/3 | 117 | 27.4 | 34.2 | −8.57 | −30.86 | −7.03 (65) | −10.49 (52) | −32.63 | never |
| 168h | 8/3 | 117 | 20.5 | 28.0 | −12.53 | −30.88 | −9.09 (65) | −16.84 (52) | −32.63 | never |
| 168h | 10/4 | 117 | 18.8 | 29.1 | −19.81 | −40.88 | −17.20 (65) | −23.06 (52) | −43.20 | never |
| 168h | 12/5 | 117 | 19.7 | 29.9 | −23.47 | −50.87 | −16.84 (65) | −31.76 (52) | −52.29 | never |

**None of the 18 inverted rows clears break-even: every mean is negative**
(best −$5.65, 4%/2% at 24h; every median is negative; both halves negative on
all 18). Five 24h rows print a raw win rate a little above the arithmetic
break-even line (6/2, 6/3, 8/3, 10/4, 12/5), but that win rate counts small
positive time-exit trades as wins while each losing trade carries the full
stop; their medians (−$6 to −$21) and means (−$6.21 to −$6.97) are negative,
so none clears break-even in money.

## 3. Trail without a goal (stop 2%, trail from the high)

Mechanics: the running high starts at the entry price; the stop is the higher
of the −2% hard stop and trail% below the running high (ratchet, only up).
So for a trail narrower than 2%, the trail is the stop from the first print;
for the 2% trail the two start equal. No goal. Time exit at the end of the
slot. Win = net > 0. "Top 10%" = the best 10% of trades by net (89 of 888 at
24h, 30 of 298 at 72h, 12 of 117 at 168h); because every total is negative,
the top-10% share of net is not a meaningful percentage, so the dollar sums
are shown: top-10% sum and total book.

| T | trail | n | win % | mean $ | median $ | h1 mean (n) | h2 mean (n) | worst $ | best $ | top 10% sum | total $ | trades to +12% |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 24h | 0.5% | 888 | 27.9 | −1.42 | −2.89 | −1.50 (453) | −1.33 (435) | −11.48 | +26.21 | +872 | −1,257 | never |
| 24h | 1.0% | 888 | 29.5 | −2.14 | −5.17 | −2.41 (453) | −1.86 (435) | −12.23 | +42.97 | +1,647 | −1,899 | never |
| 24h | 1.5% | 888 | 31.8 | −2.80 | −7.10 | −3.46 (453) | −2.10 (435) | −16.86 | +73.89 | +2,365 | −2,483 | never |
| 24h | 2.0% | 888 | 32.7 | −3.87 | −7.82 | −4.64 (453) | −3.08 (435) | −22.31 | +101.20 | +2,767 | −3,439 | never |
| 72h | 0.5% | 298 | 34.2 | −0.90 | −2.74 | −0.48 (156) | −1.36 (142) | −7.35 | +20.69 | +313 | −268 | never |
| 72h | 1.0% | 298 | 30.5 | −1.75 | −4.67 | −0.85 (156) | −2.74 (142) | −11.90 | +42.97 | +558 | −522 | never |
| 72h | 1.5% | 298 | 32.9 | −2.61 | −6.24 | −3.03 (156) | −2.15 (142) | −17.29 | +57.58 | +825 | −778 | never |
| 72h | 2.0% | 298 | 30.9 | −3.65 | −8.40 | −4.12 (156) | −3.13 (142) | −21.16 | +74.81 | +1,044 | −1,086 | never |
| 168h | 0.5% | 117 | 38.5 | −0.07 | −1.65 | +0.28 (65) | −0.51 (52) | −7.72 | +19.76 | +149 | −8 | never |
| 168h | 1.0% | 117 | 35.0 | −0.64 | −3.23 | +0.82 (65) | −2.45 (52) | −11.64 | +42.97 | +248 | −75 | never |
| 168h | 1.5% | 117 | 29.9 | −3.89 | −7.06 | −2.10 (65) | −6.13 (52) | −16.83 | +37.42 | +258 | −455 | never |
| 168h | 2.0% | 117 | 19.7 | −5.75 | −9.55 | −3.89 (65) | −8.08 (52) | −20.96 | +53.86 | +328 | −673 | never |

Big winners carry a lot but not enough: at the best trail row (0.5% trail,
168h) the top 12 trades (10%) made **+$149** while the whole book lost **−$8**
(the other 105 trades lost −$157). At 24h with a 0.5% trail the top 89 trades
made +$872 and the book lost −$1,257. Every one of the 12 trail rows has a
negative mean and negative median; the best is −$0.07 per trade (T=168h,
trail 0.5%, n 117, h1 +$0.28 on 65 trades, h2 −$0.51 on 52 trades). Cause
counts: at 168h all 117 exits are trail exits except 2 time exits at 2.0%;
at 24h/0.5% 879 trail and 9 time.

## 4. Trades to reach +12% at 1% risk sizing

At 1% risk sizing, size = 1% / stop: 50% of the book at a 2% stop, 33% at 3%,
25% at 4%, 20% at 5%. Trades to reach +$120 = 120 / (mean$ × size fraction),
when the mean is positive. **Every row above has mean ≤ 0, so the number is
"never" on all 25 + 18 + 12 rows** — no shape reaches the target, let alone in
a contest-sized number of trades. For scale: with a 2% stop (50% size) a shape
would need a full-stake mean of at least +$0.41 per trade to reach +12% in 600
trades; the closest observed mean anywhere is −$0.07 (trail 0.5%, 168h).

## Closing answers

- **How many of the 25 pairs clear break-even with the delivered win rate:**
  1 of 25 at the 24h time stop (goal 5% / stop 1%: 18.1% vs 18.0% needed, mean
  still −$4.42); 0 of 25 at 72h and 0 of 25 at 168h. **0 of 25 have mean net
  above zero at any time stop.**
- **The single best shape of all 55 tested rows:** stop 2%, no goal, 0.5%
  trail from the high, 168h time stop — **mean −$0.07 per trade, 117 trades,
  first half +$0.28 (65 trades), second half −$0.51 (52 trades)**, median
  −$1.65, worst −$7.72, best +$19.76, total −$8. It does not make money.
- **Does any shape of trade make money at the Funded cost with this entry?
  No.**
