# Shared sim result format and scorecard

This folder is the common spine for sim results from the three workers (Rainforest, Rambo, Rocky). Each worker writes result JSON files in the same small format. `sims/scorecard.py` reads a folder of those files and prints one ranked scorecard.

## File layout

- A result folder contains one or more `*.json` files.
- A JSON file contains **one result record object**, a **JSON array of result records**, or an object with `{"results": [ ... ]}`.
- One record describes one tested rule at one `segment`. If a rule is tested on several segments, write one record per segment (same `rule_name`, different `segment`) or write one `full` record with the gate evidence in `gate_detail`.
- Unknown numbers that the source did not record must be `null` (`final_usd`, `max_dd_pct`) or `gate_pass: false` with missing quarter evidence in `gate_detail`. Do not invent a number.

## Record fields

| Field | Type | Meaning / allowed values |
|---|---|---|
| `rule_name` | string | Short readable name for the tested rule (entry, exit, key settings). |
| `family` | string | Rule family used to group results, e.g. `dip`, `thrust`, `reversal_bearish`. |
| `coins` | string | Coin set label. Canonical values: `contest13`, `cheap13`, `liquid10`, `new23`, `all26`. Import-only labels used for today's converted sandbox files: `all35` (35-coin tape: contest 13 + 12 cheap + 10 new) and `all25` (25-coin cheap-edge tape: contest 13 + 12 cheap). Do not invent another label; add it to this schema and script first. |
| `tape` | object | `start` (`YYYY-MM-DD`), `end` (`YYYY-MM-DD`), `source` (text describing tape/data source). Optional `days`, `coin_count`. |
| `fees` | object | `maker_pct_per_side` (number, percent), `market_pct_per_side` (number, percent), `spread_rule` (text, e.g. `real spread once per round trip`). Values are **percent per side**, not fractions (0.4 = 0.40%). |
| `segment` | string | One of `fresh`, `half1`, `half2`, `q1`, `q2`, `q3`, `q4`, `full`. |
| `trades` | integer | Number of closed trades in this record's segment (>= 0). |
| `fills` | number | Fill rate in percent (0-100): share of signals that filled. Not a count. |
| `win_rate` | number | Winning trades in percent (0-100). |
| `mean_net_pct` | number | Mean net return per trade in percent, after fees and spread. Negative means a loss. |
| `final_usd` | number or null | End portfolio cash in USD from the source's start cash. `null` when the source has no equity curve. |
| `max_dd_pct` | number or null | Maximum drawdown in percent. `null` when the source does not record it. |
| `gate_pass` | boolean | `true` only when `gate_detail` proves all gate tests below; otherwise `false`. |
| `source_file` | string | Path of the original result file, relative to the workspace, e.g. `scout_sandbox/pattern_matrix_results.json`. |
| `date` | string | Date the result was produced or converted, `YYYY-MM-DD`. |

### Gate rule

`gate_pass` is `true` only when **all** of these are true:

1. Half 1 mean net is positive (and half 1 has at least `min_trades_per_half` trades).
2. Half 2 mean net is positive (and half 2 has at least `min_trades_per_half` trades).
3. At least 3 of the 4 quarters have positive mean net.
4. Minimum trades: **10 trades in each half** by default (`min_trades_per_half = 10`). Use the same minimum for both halves.

If quarter means are not recorded, the rule cannot pass the gate; set `gate_pass: false` and `quarter_means_pct: null`.

`gate_detail` is optional for a failing record, but required when `gate_pass` is `true`. Recommended for every record:

```json
"gate_detail": {
  "min_trades_per_half": 10,
  "half1_trades": 28,
  "half2_trades": 25,
  "half1_mean_net_pct": 0.0685,
  "half2_mean_net_pct": 0.053,
  "quarter_means_pct": [0.8927, -0.3219, 2.1382, -0.6055]
}
```

`quarter_means_pct` is either four numbers (q1..q4) or `null` when the source does not record quarters. The scorecard recomputes the gate from `gate_detail` and rejects any record whose `gate_pass` disagrees with the evidence.

## Example record

This is the best tested `reversal_bearish` plan from today's limit-pattern matrix. It passes both halves but fails the quarter gate (only 2 of 4 quarters positive), so `gate_pass` is `false`. It is also a paper short (Kraken spot cannot short).

```json
{
  "rule_name": "limit_matrix island_reversal_bear limit_level/15m T3/S8 H1440m (reversal_bearish)",
  "family": "reversal_bearish",
  "coins": "all35",
  "tape": {
    "start": "2026-01-01",
    "end": "2026-08-13",
    "source": "scout_sandbox/limit_pattern_results.json (35 coins, 1m/5m/15m pattern detections, 224-day tape, 112/112 halves, 4x56 quarters)",
    "days": 224,
    "coin_count": 35
  },
  "fees": {
    "maker_pct_per_side": 0.4,
    "market_pct_per_side": 0.8,
    "spread_rule": "real spread once per round trip"
  },
  "segment": "full",
  "trades": 53,
  "fills": 80.3,
  "win_rate": 69.81,
  "mean_net_pct": 0.0612,
  "final_usd": 121.92,
  "max_dd_pct": null,
  "gate_pass": false,
  "gate_detail": {
    "min_trades_per_half": 10,
    "half1_trades": 28,
    "half2_trades": 25,
    "half1_mean_net_pct": 0.0685,
    "half2_mean_net_pct": 0.053,
    "quarter_means_pct": [0.8927, -0.3219, 2.1382, -0.6055]
  },
  "source_file": "scout_sandbox/limit_pattern_results.json",
  "date": "2026-12-16"
}
```

## Scorecard behaviour

Command:

```text
python sims/scorecard.py <folder-of-json-files>
```

- Validates every file and record. Invalid JSON, missing fields, wrong types, unknown `coins`, or a `gate_pass` that disagrees with `gate_detail` stop the run with a clear error and non-zero exit code.
- Picks the best rule in each `family`: a gate passer first if the family has one; otherwise the highest `mean_net_pct` (tie-breaks: `final_usd`, `trades`, `win_rate`).
- Ranks families with gate passers first, then by `mean_net_pct`, then `final_usd`, then `trades`, then family name.
- Prints one ranked table (best rule per family) followed by the **failed-family list** (every family with no gate passer, with the heard gate evidence).
- A `null` `final_usd` or `max_dd_pct` prints as `unknown`; it does not crash ranking.

## Notes for today's converted sandbox evidence

- Today's pattern matrix, limit-pattern matrix, hump, exit-trend and cheap-round-2 files cover 35 coins (`all35`); cheap-edge dip/pick files cover 25 coins (`all25`); the bot limit test covers the 13 contest coins (`contest13`).
- No source file records max drawdown, so converted `max_dd_pct` fields are `null` (unknown).
- Hump, exit-trend, cheap-round-2, cheap-edge and bot-limit results do not record quarter means, so converted records have `quarter_means_pct: null` and `gate_pass: false`.
- Pattern matrix and limit-pattern records include q1..q4 quarter means; the gate is computed from them.
- The original sandbox result JSON files remain the source of truth; these records only put them into one comparable shape.
