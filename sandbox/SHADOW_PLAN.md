# Round 9 — register the one surviving row, run a live shadow, stop fishing

Prints only, push accounting, live Scout rules and money untouched, no
commits, no branch, no finding under 100 trades. The running collector and the
first waiter were not touched.

## 1. The three registered rows (back tape)

The rows carried to 1 Jan – 21 Sep 2026 (8.7 months), all on the Round-7
winner shape (168h, goal 2.0 × 24h range, stop 1.0 × 24h range, trail 0.5% in
profit), start shifts 0, 1 and 2 days:

| row | Round-8 front tape (21 Sep – 30 Nov 2026) |
|---|---|
| loss_wait_2h — one trade at a time + wait 2h after a loss | +$1.01, 20 trades, h1 +$2.11, h2 +$0.27, all 3 months positive |
| wick1_pull0.3 — wick spike 1% / pullback 0.3% | +$0.96, 25 trades, h1 +$0.28, h2 +$1.28 |
| control — all pushes taken | −$0.11, 117 trades, h1 −$0.01, h2 −$0.24 |

Code `sandbox/entry_back.py` (computes the three rows for a given shift,
writes `entry_back_s{shift}.json`).

**Second waiter:** `sandbox/chain_entry_back.py`. It polls every 60 s for
`logs/chain_back.done` and never runs before that file exists. On partial tape
`entry_back.py` itself refuses: tested `python entry_back.py 0` →
`NOT READY: back tape is partial ... refusing to run`, exit 1. Started
2026-12-15 05:22:52 UTC, log line: `waiting: logs/chain_back.done not present;
nothing runs before it appears`. Heartbeat `logs/chain_entry.hb` says
`present: false`. When the first waiter finishes it runs
`entry_back.py 0`, `1`, `2` and writes `logs/chain_entry.done`.

Status: **waiting** (as required; `logs/chain_back.done` does not exist yet,
the tape is still XRPUSD-only at 05:19, 3.1M prints, 0 of 13 coins done).

## 2. Live shadow (read-only, beside the live Scout)

Code `sandbox/shadow.py`; started 2026-12-15 05:22:53 UTC and left running.
It uses only public Kraken market data (`Trades`, `Spread`, `OHLC` from
`https://api.kraken.com/0/public/`) and follows the live push rule:

- push the Scout would send: a print that beats the highest print of the
  previous 300 s, then a print at or above signal price × (1 + 0.25/1000 +
  0.0007) within 60 minutes;
- one trade at a time across all coins; after a loss wait 2h from the exit
  before the next entry; after a win enter at once;
- at entry: push time, push price, 24h range from public 1h OHLC bars, stop
  (1.0 × range), target (2.0 × range), 0.5% trail once in profit, 168h time
  stop, live spread at entry (best bid/ask, round-trip %);
- follows the trade on live prints and writes the outcome when it closes;
- Funded cost 0.08% round trip ($0.80 on $1,000).

Files: `sandbox/shadow.csv`, `sandbox/SHADOW_STATUS.md`,
`sandbox/logs/shadow.log`, `sandbox/shadow_state.json`.

**First line it wrote** — header of `sandbox/shadow.csv`:

```
status,coin,entry_utc,entry_ts,push_px,r24_pct,stop_px,target_px,trail_pct,time_stop_utc,live_spread_rt_pct,exit_utc,exit_ts,exit_px,exit_kind,net_usd
```

At this writing: 4 polls, 0 errors, 0 open trades, no live push yet (no trade
row yet). `SHADOW_STATUS.md` is being rewritten each poll with trades so far,
wins, mean and the live spread at each entry. The entry/exit code was tested
in a temporary copy with synthetic prints and live data (opened with live
spread 0.03624% and closed at a synthetic goal for +$5.44) without touching
the live files.

## 3. Safety check — it cannot place an order or send a push

The only network calls in `shadow.py`:

```
42:API = "https://api.kraken.com/0/public/"
84:def get_public(method, **params):
87:    req = urllib.request.Request(url, headers={"User-Agent": UA})
88:    with urllib.request.urlopen(req, timeout=20) as r:
99:    res = get_public("Trades", **p)
111:    res = get_public("OHLC", pair=wire, interval=1)
127:    res = get_public("Spread", pair=wire)
```

- Only HTTPS GET to the public market-data prefix; the only header is
  `User-Agent`. There is no API key, no signature, no `private` endpoint, no
  `AddOrder`, no POST.
- A search for `order|ntfy|telegram|webhook|smtp|post(` finds only comments
  and the status line "running (read-only, no orders, no pushes)" — no call.
- It writes only local files: `shadow.csv`, `SHADOW_STATUS.md`,
  `shadow_state.json`, `logs/shadow.log`.

So it cannot place an order, cannot send a push, and cannot touch the live
Scout. Waiter 1 heartbeat is fresh (0.8 s old); the collector is still
running (XRPUSD at 2026-05-19, 3,100 calls, 0 of 13 done).

## Closing answers

- **Second waiter:** running and waiting; `logs/chain_back.done` does not
  exist yet, so nothing has run. It will run the three registered rows for
  shifts 0, 1, 2 and write `entry_back_s{0,1,2}.json` when the first waiter
  finishes.
- **First shadow line:** the header of `sandbox/shadow.csv`:
  `status,coin,entry_utc,entry_ts,push_px,r24_pct,stop_px,target_px,trail_pct,time_stop_utc,live_spread_rt_pct,exit_utc,exit_ts,exit_px,exit_kind,net_usd`.
  No live push has been taken yet; the shadow is polling and will write the
  first trade row when a push fires.
- **With the 3 months exhausted, what single new evidence will change the
  answer?** One thing only: a registered row that stays positive with 100+
  trades and a mean above zero on data after this 3-month tape — the 8.7-month
  back tape (`entry_back_s0/1/2.json`) and then the live shadow outcomes.
