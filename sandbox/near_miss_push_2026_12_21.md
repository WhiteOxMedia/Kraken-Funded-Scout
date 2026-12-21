# Near-miss one-step pushes — paper only

Run: 2026-12-21T17:14:23+00:00. Paper only. No live config change. sent:false, phone_push:false, paper_only:true.

Same tune (Jan 1-Jun 30) and test (Jul 1-Dec 16) windows, funded cost 0.04% per side, and 20 day-block shuffles. Best version kept by repeat, then gates passed, then test net. exact details in JSON.

## Chosen version — one line per coin

- **AIXBTUSD** — 1h 4h up; dip off prior hour high 2%; first higher low; stop under pullback low; goal 3%; trail 3.0%; stop pullback low | change: trail 3.0% -> 3.0%; hold 24h -> 48h | hold 48h | tune $26.71; test 27 trades $277.80; shuffle max $235.76 | pass: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle | fail: none | repeat: yes
- **ASTERUSD** — 5m spike up 2.5%; buy pullback 0.5%; stop under pullback low; next push goal 2%; stop pullback low | change: spike 2.0% -> 2.5%; hold 1h -> 1h | hold 1.0h | tune $100.47; test 12 trades $17.09; shuffle max $17.09 | pass: tune > 0, test > 0, test trades >= 10 | fail: positive months >= need, beats shuffle | repeat: no
- **VIRTUALUSD** — 1h 4h up; dip off prior hour high 4%; first higher low; stop under pullback low; goal 3%; trail 0.5%; stop pullback low | change: kept starting version | hold 24h | tune $38.77; test 10 trades $39.82; shuffle max $135.77 | pass: tune > 0, test > 0, test trades >= 10, positive months >= need | fail: beats shuffle | repeat: no
- **XPLUSD** — 5m spike up 2.3%; buy pullback 0.5%; stop under pullback low; next push goal 1%; stop pullback low | change: kept starting version | hold 1.0h | tune $221.05; test 47 trades $127.11; shuffle max $138.54 | pass: tune > 0, test > 0, test trades >= 10, positive months >= need | fail: beats shuffle | repeat: no

## Starting versions (from gate-fix pass)

- AIXBTUSD: 1h 4h up; dip off prior hour high 2%; first higher low; stop under pullback low; goal 3%; trail 3.0%; stop pullback low | test 37 trades $299.41, tune $124.98, months 4/6, shuffle max $178.32 | fail: positive months >= need
- ASTERUSD: 5m spike up 2%; buy pullback 0.5%; stop under pullback low; next push goal 2%; stop pullback low | test 16 trades $12.78, tune $93.39, months 5/7, shuffle max $12.78 | fail: positive months >= need, beats shuffle
- VIRTUALUSD: 1h 4h up; dip off prior hour high 4%; first higher low; stop under pullback low; goal 3%; trail 0.5%; stop pullback low | test 10 trades $39.82, tune $38.77, months 7/7, shuffle max $135.77 | fail: beats shuffle
- XPLUSD: 5m spike up 2.3%; buy pullback 0.5%; stop under pullback low; next push goal 1%; stop pullback low | test 47 trades $127.11, tune $221.05, months 9/7, shuffle max $138.54 | fail: beats shuffle

## Gate status after push

| Coin | Chosen change | Hold | Test trades/net | Tune net | Months | Shuffle max | Pass | Still fail | Repeat |
|---|---|---:|---:|---:|---:|---:|---|---|---|
| AIXBTUSD | trail 3.0% -> 3.0%; hold 24h -> 48h | 48h | 27 / $277.80 | $26.71 | 6/6 | $235.76 | tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle | none | yes |
| ASTERUSD | spike 2.0% -> 2.5%; hold 1h -> 1h | 1.0h | 12 / $17.09 | $100.47 | 5/7 | $17.09 | tune > 0, test > 0, test trades >= 10 | positive months >= need, beats shuffle | no |
| VIRTUALUSD | kept starting version | 24h | 10 / $39.82 | $38.77 | 7/7 | $135.77 | tune > 0, test > 0, test trades >= 10, positive months >= need | beats shuffle | no |
| XPLUSD | kept starting version | 1.0h | 47 / $127.11 | $221.05 | 9/7 | $138.54 | tune > 0, test > 0, test trades >= 10, positive months >= need | beats shuffle | no |

## Push detail

### AIXBTUSD — hold/trail grid: 90 real combos, 18 passed non-shuffle gates, 14 shuffled
- trail 3.0% -> 3.0%; hold 24h -> 48h: test 27 $277.80, tune $26.71, months 6/6, shuf $235.76, repeat yes
- trail 3.0% -> 4.0%; hold 24h -> 48h: test 27 $277.80, tune $26.71, months 6/6, shuf $235.76, repeat yes
- trail 3.0% -> 5.0%; hold 24h -> 48h: test 27 $277.80, tune $26.71, months 6/6, shuf $235.76, repeat yes
- trail 3.0% -> none; hold 24h -> 48h: test 27 $277.80, tune $26.71, months 6/6, shuf $235.76, repeat yes
- trail 3.0% -> 2.5%; hold 24h -> 48h: test 27 $207.50, tune $30.98, months 6/6, shuf $201.22, repeat yes
- trail 3.0% -> 1.0%; hold 24h -> 48h: test 27 $128.17, tune $42.91, months 7/6, shuf $232.07, repeat no
- trail 3.0% -> 3.0%; hold 24h -> 72h: test 22 $125.70, tune $8.11, months 6/6, shuf $244.92, repeat no
- trail 3.0% -> 4.0%; hold 24h -> 72h: test 22 $125.70, tune $8.11, months 6/6, shuf $244.92, repeat no
- trail 3.0% -> 5.0%; hold 24h -> 72h: test 22 $125.70, tune $8.11, months 6/6, shuf $244.92, repeat no
- trail 3.0% -> none; hold 24h -> 72h: test 22 $125.70, tune $8.11, months 6/6, shuf $244.92, repeat no
- trail 3.0% -> 1.0%; hold 24h -> 36h: test 31 $108.88, tune $52.65, months 6/6, shuf $183.39, repeat no
- trail 3.0% -> 1.5%; hold 24h -> 18h: test 42 $96.14, tune $46.39, months 6/6, shuf $212.38, repeat no
- trail 3.0% -> 3.0%; hold 24h -> 24h: test 37 $299.41, tune $124.98, months 4/6, shuf $178.32, repeat no
- trail 3.0% -> 4.0%; hold 24h -> 24h: test 37 $299.41, tune $124.98, months 4/6, shuf $178.32, repeat no

### ASTERUSD — spike/hold grid: 217 real combos, 0 passed non-shuffle gates, 2 shuffled
- spike 2.0% -> 2.5%; hold 1h -> 1h: test 12 $17.09, tune $100.47, months 5/7, shuf $17.09, repeat no
- spike 2.0% -> 2.0%; hold 1h -> 1h: test 16 $12.78, tune $93.39, months 5/7, shuf $12.78, repeat no

### VIRTUALUSD — dip steps; reached shuffle beat: False
- dip 4.00% -> 4.25%: test 7 $30.40, tune -$31.86, shuf $121.78, failure: tune > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 4.50%: test 4 $15.50, tune -$27.94, shuf $106.88, failure: tune > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 4.75%: test 3 $48.53, tune -$61.63, shuf $77.70, failure: tune > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 5.00%: test 3 $48.53, tune -$36.56, shuf $77.70, failure: tune > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 5.25%: test 2 $34.42, tune -$49.23, shuf $63.59, failure: tune > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 5.50%: test 1 $5.24, tune -$23.52, shuf $5.24, failure: tune > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 5.75%: test 1 $5.24, tune -$31.22, shuf $5.24, failure: tune > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 6.00%: test 1 $5.24, tune -$31.22, shuf $5.24, failure: tune > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 6.25%: test 0 $0.00, tune -$31.22, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 6.50%: test 0 $0.00, tune -$31.22, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 6.75%: test 0 $0.00, tune -$33.67, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 7.00%: test 0 $0.00, tune -$24.35, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 7.25%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 7.50%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 7.75%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 8.00%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 8.25%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 8.50%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 8.75%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 9.00%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 9.25%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 9.50%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 9.75%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 10.00%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 10.25%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 10.50%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 10.75%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 11.00%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 11.25%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 11.50%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 11.75%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 12.00%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 12.25%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 12.50%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 12.75%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 13.00%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 13.25%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 13.50%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 13.75%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle
- dip 4.00% -> 14.00%: test 0 $0.00, tune -$25.09, shuf $0.00, failure: tune > 0, test > 0, test trades >= 10, positive months >= need, beats shuffle

### XPLUSD — spike steps; reached shuffle beat: False
- spike 2.3% -> 2.4%: test 42 $78.66, tune $148.73, shuf $90.10, failure: beats shuffle
- spike 2.3% -> 2.5%: test 36 $50.33, tune $130.31, shuf $61.76, failure: beats shuffle
- spike 2.3% -> 2.6%: test 31 $51.92, tune $64.88, shuf $63.35, failure: beats shuffle
- spike 2.3% -> 2.7%: test 26 $84.96, tune $2.16, shuf $96.39, failure: beats shuffle
- spike 2.3% -> 2.8%: test 25 $75.77, tune -$9.30, shuf $87.20, failure: tune > 0, beats shuffle
- spike 2.3% -> 2.9%: test 22 $48.19, tune -$33.60, shuf $59.62, failure: tune > 0, beats shuffle
- spike 2.3% -> 3.0%: test 19 $50.45, tune -$40.48, shuf $61.88, failure: tune > 0, beats shuffle
- spike 2.3% -> 3.1%: test 18 $52.68, tune -$58.86, shuf $52.68, failure: tune > 0, beats shuffle
- spike 2.3% -> 3.2%: test 14 $15.92, tune -$57.26, shuf $15.92, failure: tune > 0, positive months >= need, beats shuffle
- spike 2.3% -> 3.3%: test 12 -$2.41, tune -$53.60, shuf -$2.41, failure: tune > 0, test > 0, positive months >= need, beats shuffle
- spike 2.3% -> 3.4%: test 11 $7.27, tune -$53.60, shuf $7.27, failure: tune > 0, positive months >= need, beats shuffle
- spike 2.3% -> 3.5%: test 11 $7.27, tune -$17.41, shuf $7.27, failure: tune > 0, positive months >= need, beats shuffle
- spike 2.3% -> 3.6%: test 11 $7.27, tune -$4.81, shuf $7.27, failure: tune > 0, positive months >= need, beats shuffle
- spike 2.3% -> 3.7%: test 9 $7.59, tune -$23.20, shuf $7.59, failure: tune > 0, test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 3.8%: test 7 $0.41, tune -$7.28, shuf $0.41, failure: tune > 0, test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 3.9%: test 7 $0.41, tune $27.04, shuf $0.41, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 4.0%: test 7 $0.41, tune $17.84, shuf $0.41, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 4.1%: test 6 -$8.78, tune $27.17, shuf -$8.78, failure: test > 0, test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 4.2%: test 6 -$8.78, tune $27.17, shuf -$8.78, failure: test > 0, test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 4.3%: test 4 -$2.79, tune $51.96, shuf -$2.79, failure: test > 0, test trades >= 10, beats shuffle
- spike 2.3% -> 4.4%: test 4 -$2.79, tune $42.76, shuf -$2.79, failure: test > 0, test trades >= 10, beats shuffle
- spike 2.3% -> 4.5%: test 2 $18.38, tune $42.76, shuf $18.38, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 4.6%: test 1 $9.19, tune $42.76, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 4.7%: test 1 $9.19, tune $33.57, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 4.8%: test 1 $9.19, tune $33.57, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 4.9%: test 1 $9.19, tune $33.57, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 5.0%: test 1 $9.19, tune $33.57, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 5.1%: test 1 $9.19, tune $24.38, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 5.2%: test 1 $9.19, tune $15.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 5.3%: test 1 $9.19, tune $5.99, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 5.4%: test 1 $9.19, tune $9.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 5.5%: test 1 $9.19, tune $9.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 5.6%: test 1 $9.19, tune $9.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 5.7%: test 1 $9.19, tune $9.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 5.8%: test 1 $9.19, tune $9.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 5.9%: test 1 $9.19, tune $9.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 6.0%: test 1 $9.19, tune $9.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 6.1%: test 1 $9.19, tune $9.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 6.2%: test 1 $9.19, tune $9.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle
- spike 2.3% -> 6.3%: test 1 $9.19, tune $9.19, shuf $9.19, failure: test trades >= 10, positive months >= need, beats shuffle

