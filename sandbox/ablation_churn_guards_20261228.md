# Churn-guard paper verification — 2026-12-28 (PAPER ONLY)

Winning stack from `ablation_combined_stack_20261227.py`: advisory survival guard (0.9% peak DD, 4h pause, 0.5x probe), overnight no-buy 20:00-24:00 Denver, unfilled expiry 6h, racer cooldown 60 min, exit-check wait OFF, worth floor OFF. Same tape, Policy A, $1k/$10k/$25k, starts67 and starts134, both tape halves.

## 0. Winning 0.05% stack headline (before = live single-check trend exit, after = 2-check)

| Grid | Half | Before net | After net | Trades/start before -> after | Executed trades before -> after | Survival before -> after |
|---|---|---:|---:|---:|---:|---:|
| starts67 | both halves | $-23,736 | $-23,736 | 45.6 -> 49.1 | 9,169 -> 9,868 | 62.7% -> 76.5% |
| starts67 | H1 (first tape half) | $-12,240 | $-12,240 | 69.2 -> 72.5 | 7,060 -> 7,396 | 66.7% -> 65.0% |
| starts67 | H2 (second tape half) | $-11,496 | $-11,496 | 21.3 -> 25.0 | 2,109 -> 2,472 | 57.1% -> 92.9% |
| starts134 | both halves | $-47,472 | $-47,472 | 45.8 -> 48.8 | 18,396 -> 19,626 | 63.7% -> 77.4% |
| starts134 | H1 (first tape half) | $-24,480 | $-24,480 | 69.5 -> 72.0 | 14,185 -> 14,697 | 68.4% -> 67.9% |
| starts134 | H2 (second tape half) | $-22,992 | $-22,992 | 21.3 -> 24.9 | 4,211 -> 4,929 | 57.1% -> 91.1% |

## 1. Exact last-retune replay (no trend-turn exit in the replay)

The last retune's paper exits are fixed goal/stop/time, so the 2-check trend gate does not change this replay. Before == after (both are the `off` replay). Published numbers are reproduced below and checked byte-for-byte on the core fields.

| Push | Grid | Before net | After net | Passes (before=after) | Trades/start (before=after) | Survival (before=after) | Published match |
|---|---|---:|---:|---:|---:|---:|---|
| 0.05% | starts67 | $21,768 | $21,768 | 85/201 | 43.4 | 94.1% | True |
| 0.05% | starts134 | $43,920 | $43,920 | 169/402 | 42.6 | 95.3% | True |
| 0.25% | starts67 | $-21,432 | $-21,432 | 73/201 | 37.3 | 83.6% | n/a (not in published stack) |
| 0.25% | starts134 | $-42,960 | $-42,960 | 144/402 | 36.4 | 86.8% | n/a (not in published stack) |

## 2. Paper trend-exit overlay: single-check vs 2-check confirmation

Proxy: 1h forming EMA9<EMA21 & close<EMA21 & RSI14<45 (documented fast proxy; not exact live strategy score/exhaustion). Hard stops stay immediate; single = exit on first broken minute; confirm2 = exit only after 2 consecutive broken 1-minute passes.

| Push | Grid | Mode | Net after fees | Passes | Paychecks | Survival | Floor ended | Trades/start | Executed trades | Tape trend exits | H1 net | H1 survival | H1 trades/start | H1 executed | H2 net | H2 survival | H2 trades/start | H2 executed |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.05% | starts67 | single | $-23,736 | 67/201 | 4 | 62.7% | 25/67 | 45.6 | 9,169 | 121 | $-12,240 | 66.7% | 69.2 | 7,060 | $-11,496 | 57.1% | 21.3 | 2,109 |
| 0.05% | starts67 | confirm2 | $-23,736 | 68/201 | 4 | 76.5% | 16/68 | 49.1 | 9,868 | 116 | $-12,240 | 65.0% | 72.5 | 7,396 | $-11,496 | 92.9% | 25.0 | 2,472 |
| 0.05% | starts134 | single | $-47,472 | 135/402 | 8 | 63.7% | 49/135 | 45.8 | 18,396 | 121 | $-24,480 | 68.4% | 69.5 | 14,185 | $-22,992 | 57.1% | 21.3 | 4,211 |
| 0.05% | starts134 | confirm2 | $-47,472 | 137/402 | 8 | 77.4% | 31/137 | 48.8 | 19,626 | 116 | $-24,480 | 67.9% | 72.0 | 14,697 | $-22,992 | 91.1% | 24.9 | 4,929 |
| 0.25% | starts67 | single | $-24,120 | 67/201 | 0 | 82.1% | 12/67 | 46.3 | 9,301 | 106 | $-12,240 | 67.6% | 63.9 | 6,523 | $-11,880 | 100.0% | 28.1 | 2,778 |
| 0.25% | starts67 | confirm2 | $-24,120 | 77/201 | 0 | 93.5% | 5/77 | 51.5 | 10,362 | 108 | $-12,240 | 88.9% | 72.7 | 7,412 | $-11,880 | 100.0% | 29.8 | 2,950 |
| 0.25% | starts134 | single | $-48,240 | 131/402 | 0 | 84.0% | 21/131 | 45.1 | 18,149 | 106 | $-24,480 | 70.8% | 62.1 | 12,676 | $-23,760 | 100.0% | 27.6 | 5,473 |
| 0.25% | starts134 | confirm2 | $-48,240 | 149/402 | 0 | 94.0% | 9/149 | 49.6 | 19,955 | 108 | $-24,480 | 89.5% | 69.2 | 14,113 | $-23,760 | 100.0% | 29.5 | 5,842 |

## Plain read

- push 0.05% / starts67: 2-check vs single = net $+0, passes +1, survival +13.8 pts, executed trades +699.
- push 0.05% / starts134: 2-check vs single = net $+0, passes +2, survival +13.7 pts, executed trades +1230.
- push 0.25% / starts67: 2-check vs single = net $+0, passes +10, survival +11.4 pts, executed trades +1061.
- push 0.25% / starts134: 2-check vs single = net $+0, passes +18, survival +10.0 pts, executed trades +1806.

- The exact last-retune paper stack has no trend-turn exit, so the 2-check gate leaves its published net, trade count and survival unchanged.
- Under the fast 1h trend-exit proxy, 2-check vs single is net-neutral ($0) and improves survival by +13.8 / +13.7 pts at push 0.05%; trade count rises because delayed trend exits shift the one-position-at-a-time schedule. IMPORTANT: the proxy trend exit itself cuts net far below the published no-trend-exit replay (from $21,768 to -$23,736 at starts67), so the proxy cannot claim the live trend gate preserves the $21,768 stack; it only measures the 2-check change vs single-check on the same proxy.
- Caveat: the live gate-2 exit uses strategy.evaluate_strategy confidence >= 50 plus climax exhaustion; this paper proxy is qualitatively similar but not exact live code.

