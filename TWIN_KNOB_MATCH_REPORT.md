# TWIN vs LIVE KNOB MATCH REPORT

- generated: 2026-12-31T21:41:56+00:00
- trades replayed (same live trades, same start): 60
- knobs compared per trade: 31
- mismatches: 0
- knob moves outside max step / hard limits: 0
- live knob_log.jsonl rows compared: 0
- rule 5 switch (live console_state.json): ON
- live rule-5 rows source file: contest_rules6_journal.jsonl
- live rule-5 decision rows compared: 30 (26 written 2026-12-31)
- live rule-5 decision mismatches: 0
- twin check decisions compared: 165378 (mismatches 0)

## Per-trade knob comparison

| # | trade_id | pair | net | live vs twin | knob moves |
|---|---|---|---|---|---|
| 0 | ASTER/USD|2026-12-28T09:49:55.662870-07:00 | ASTER/USD | 0.0 | MATCH | meta.sal_adjust: 1.0->1.05 |
| 1 | PENGU/USD|2026-12-28T10:01:22.022651-07:00 | PENGU/USD | 0.0 | MATCH | none |
| 2 | BUY:PNUT-1798476300 | PNUT/USD | -7.42 | MATCH | survival_guard.loss_streak: 0->1 |
| 3 | APT/USD|2026-12-28T10:09:34.730986-07:00 | APT/USD | 0.0 | MATCH | none |
| 4 | JUP/USD|2026-12-28T10:41:45.137712-07:00 | JUP/USD | 0.0 | MATCH | none |
| 5 | JUP/USD|2026-12-28T10:44:32.470297-07:00 | JUP/USD | 0.0 | MATCH | none |
| 6 | CRV/USD|2026-12-28T10:46:24.309035-07:00 | CRV/USD | 0.0 | MATCH | none |
| 7 | JUP/USD|2026-12-28T11:01:35.175265-07:00 | JUP/USD | 0.0 | MATCH | none |
| 8 | PENGU/USD|2026-12-28T11:09:03.450709-07:00 | PENGU/USD | 0.0 | MATCH | none |
| 9 | WLD/USD|2026-12-28T11:25:15.591990-07:00 | WLD/USD | 0.0 | MATCH | none |
| 10 | FARTCOIN/USD|2026-12-28T11:28:34.607749-07:00 | FARTCOIN/USD | 0.0 | MATCH | none |
| 11 | VIRTUAL/USD|2026-12-28T11:32:42.289273-07:00 | VIRTUAL/USD | 0.0 | MATCH | none |
| 12 | SUI/USD|2026-12-28T11:47:21.911548-07:00 | SUI/USD | 0.0 | MATCH | none |
| 13 | HBAR/USD|2026-12-28T12:44:14.112070-07:00 | HBAR/USD | 0.0 | MATCH | none |
| 14 | HBAR/USD|2026-12-28T13:04:31.073788-07:00 | HBAR/USD | 0.0 | MATCH | none |
| 15 | DOT/USD|2026-12-28T13:27:03.344792-07:00 | DOT/USD | 0.0 | MATCH | none |
| 16 | HYPE/USD|2026-12-28T13:57:56.163368-07:00 | HYPE/USD | 0.0 | MATCH | none |
| 17 | TRUMP/USD|2026-12-28T13:59:53.641966-07:00 | TRUMP/USD | 0.0 | MATCH | none |
| 18 | GRASS/USD|2026-12-28T14:07:54.514849-07:00 | GRASS/USD | 0.0 | MATCH | none |
| 19 | BUY:PNUT-1798489980 | PNUT/USD | -7.37 | MATCH | survival_guard.loss_streak: 1->2, survival_guard.paused: 0->1 |
| 20 | JTO/USD|2026-12-28T15:06:06.922796-07:00 | JTO/USD | 0.0 | MATCH | none |
| 21 | ALGO/USD|2026-12-28T15:07:50.921773-07:00 | ALGO/USD | 0.0 | MATCH | none |
| 22 | XPL/USD|2026-12-28T16:14:09.868722-07:00 | XPL/USD | 0.0 | MATCH | none |
| 23 | NEAR/USD|2026-12-28T17:20:59.550958-07:00 | NEAR/USD | 0.0 | MATCH | none |
| 24 | ARB/USD|2026-12-28T17:40:08.646106-07:00 | ARB/USD | 0.0 | MATCH | none |
| 25 | ZEC/USD|2026-12-28T18:28:23.910388-07:00 | ZEC/USD | 0.0 | MATCH | none |
| 26 | INJ/USD|2026-12-28T18:29:20.383612-07:00 | INJ/USD | 0.0 | MATCH | none |
| 27 | BUY:PUMP-1798492200 | PUMP/USD | 2.4 | MATCH | survival_guard.loss_streak: 2->0 |
| 28 | NEAR/USD|2026-12-28T21:27:17.541305-07:00 | NEAR/USD | 0.0 | MATCH | none |
| 29 | GRASS/USD|2026-12-29T00:33:43.207389-07:00 | GRASS/USD | 0.0 | MATCH | none |
| 30 | GRASS/USD|2026-12-29T00:51:22.343914-07:00 | GRASS/USD | 0.0 | MATCH | none |
| 31 | GRASS/USD|2026-12-29T02:01:14.607841-07:00 | GRASS/USD | 0.0 | MATCH | none |
| 32 | FIL/USD|2026-12-29T03:35:17.502947-07:00 | FIL/USD | 0.0 | MATCH | none |
| 33 | DOGE/USD|2026-12-29T04:47:18.796261-07:00 | DOGE/USD | 0.0 | MATCH | none |
| 34 | FIL/USD|2026-12-29T05:41:20.337714-07:00 | FIL/USD | 0.0 | MATCH | none |
| 35 | FARTCOIN/USD|2026-12-29T05:42:26.443482-07:00 | FARTCOIN/USD | 0.0 | MATCH | none |
| 36 | HYPE/USD|2026-12-29T05:46:30.427084-07:00 | HYPE/USD | 0.0 | MATCH | none |
| 37 | BUY:PENGU-1798547940 | PENGU/USD | -5.4 | MATCH | survival_guard.loss_streak: 0->1 |
| 38 | DOGE/USD|2026-12-29T06:07:33.414766-07:00 | DOGE/USD | 0.0 | MATCH | none |
| 39 | PENGU/USD|2026-12-29T06:15:10.828922-07:00 | PENGU/USD | -1.1 | MATCH | survival_guard.loss_streak: 1->2 |
| 40 | PENGU/USD|2026-12-29T06:58:05.729665-07:00 | PENGU/USD | 1.3 | MATCH | survival_guard.loss_streak: 2->0 |
| 41 | POL/USD|2026-12-29T08:02:21.003371-07:00 | POL/USD | 0.0 | MATCH | none |
| 42 | WLD/USD|2026-12-29T08:29:20.392462-07:00 | WLD/USD | 0.0 | MATCH | none |
| 43 | ONDO/USD|2026-12-29T08:29:33.025672-07:00 | ONDO/USD | 0.0 | MATCH | none |
| 44 | PENGU/USD|2026-12-29T08:41:16.182711-07:00 | PENGU/USD | -12.45 | MATCH | survival_guard.loss_streak: 0->1 |
| 45 | POL/USD|2026-12-29T08:41:34.919191-07:00 | POL/USD | 0.0 | MATCH | none |
| 46 | DOGE/USD|2026-12-29T09:00:43.713169-07:00 | DOGE/USD | 0.0 | MATCH | none |
| 47 | PENGU/USD|2026-12-29T09:08:20.632663-07:00 | PENGU/USD | 0.0 | MATCH | none |
| 48 | ARB/USD|2026-12-29T10:05:36.214998-07:00 | ARB/USD | 0.0 | MATCH | none |
| 49 | FIL/USD|2026-12-29T10:18:22.911967-07:00 | FIL/USD | 0.0 | MATCH | none |
| 50 | LTC/USD|2026-12-29T10:52:15.000767-07:00 | LTC/USD | -0.55 | MATCH | survival_guard.loss_streak: 1->2 |
| 51 | ZEC/USD|2026-12-29T11:32:00.761545-07:00 | ZEC/USD | 0.49 | MATCH | survival_guard.loss_streak: 2->0 |
| 52 | BUY:GRASS-1798549800 | GRASS/USD | 1.85 | MATCH | none |
| 53 | GRASS/USD|2026-12-29T15:50:09.719343-07:00 | GRASS/USD | 0.0 | MATCH | none |
| 54 | ALGO/USD|2026-12-29T19:07:58.442869-07:00 | ALGO/USD | 0.0 | MATCH | none |
| 55 | HYPE/USD|2026-12-30T07:33:12.826684-07:00 | HYPE/USD | -0.35 | MATCH | survival_guard.loss_streak: 0->1 |
| 56 | BUY:ZEC-1798608060 | ZEC/USD | 11.49 | MATCH | survival_guard.loss_streak: 1->0 |
| 57 | BUY:ALGO-1798702560 | ALGO/USD | -11.47 | MATCH | survival_guard.loss_streak: 0->1 |
| 58 | BUY:GRASS-1798725000 | GRASS/USD | -6.88 | MATCH | survival_guard.loss_streak: 1->2 |
| 59 | BUY:POPCAT-1798734180 | POPCAT/USD | -5.78 | MATCH | overwatch.confidence_bias_points: 0.0->-1.0, overwatch.goal_bias_pct: 0.0->-0.05, overwatch.size_mult: 1.0->0.9, survival_guard.loss_streak: 2->3 |

## Live rule-5 decisions (contest_rules6_journal.jsonl)

| # | UTC date | pair | action | live decision | twin decision | match |
|---|---|---|---|---|---|---|
| 0 | 2026-12-29 | ZEC/USD | coin_filter | allow | allow | MATCH |
| 1 | 2026-12-29 | ZEC/USD | btc_trend_filter | skip_btc_1h_down | skip_btc_1h_down | MATCH |
| 2 | 2026-12-29 | ZEC/USD | coin_filter | allow | allow | MATCH |
| 3 | 2026-12-29 | ZEC/USD | btc_trend_filter | skip_btc_1h_down | skip_btc_1h_down | MATCH |
| 4 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 5 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 6 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 7 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 8 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 9 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 10 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 11 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 12 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 13 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 14 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 15 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 16 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 17 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 18 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 19 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 20 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 21 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 22 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 23 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 24 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 25 | 2026-12-31 | HBARUSD | coin_filter | skip_poor_coin | skip_poor_coin | MATCH |
| 26 | 2026-12-31 | PUMPUSD | coin_filter | allow | allow | MATCH |
| 27 | 2026-12-31 | PUMPUSD | btc_trend_filter | allow | allow | MATCH |
| 28 | 2026-12-31 | PUMPUSD | coin_filter | allow | allow | MATCH |
| 29 | 2026-12-31 | PUMPUSD | btc_trend_filter | allow | allow | MATCH |

## Knob states after the last trade (live chain == twin chain)

```json
{
 "discipline.weight.early_exit": 0.5,
 "discipline.weight.giveback": 0.9,
 "discipline.weight.missed": 1.0,
 "discipline.weight.missed_exit": 1.25,
 "discipline.weight.system_burial": 1.0,
 "meta.discipline_penalty_extra": 0.0,
 "meta.sal_adjust": 1.05,
 "overwatch.confidence_bias_points": -1.0,
 "overwatch.goal_bias_pct": -0.05,
 "overwatch.size_mult": 0.9,
 "profit_guard.factor": 1.0,
 "survival_guard.loss_streak": 3,
 "survival_guard.paused": 1,
 "switch.bones_wired": 1,
 "switch.burial_alpha_wired": 1,
 "switch.buried_popups_wired": 1,
 "switch.cache_strip_wired": 1,
 "switch.capture_ratio_wired": 1,
 "switch.gate_quality_wired": 1,
 "switch.her_words_wired": 1,
 "switch.light_panel_wired": 1,
 "switch.mover_ledger_wired": 1,
 "switch.payer_ratio_wired": 1,
 "switch.popup_history_wired": 1,
 "switch.rolling_eta_wired": 1,
 "switch.setup_eta_wired": 1,
 "switch.stalled_exit_wired": 1,
 "switch.suppression_strip_wired": 1,
 "switch.tide_state_wired": 1,
 "switch.watchdog_lesson_wired": 1,
 "switch.weekly_projection_wired": 1
}
```

