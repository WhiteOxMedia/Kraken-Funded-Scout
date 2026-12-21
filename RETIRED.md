# Retired Scout pieces

> **2026-12-17 merge restore:** Anthony asked to keep the new racer and restore the old Scout. Books A-F/H and `paper_books.py`, the full `config.py` with its 54 trading pairs, `push_rule.py`, the old rule-state files, and the `books` and `wick_paper` jobs are RESTORED and live again. The "closed"/"do not restart" text in the Round 12 section below is historical and no longer applies to those restored items. The racer, controller, collector and other data jobs stay live.

This is the record of pieces that are obsolete. They are kept for history.
Do not restart them or revive their old rules.

## Round 12 reset (2026-12-15)

- **Books A-F and H** — `paper_books.py` is a closed stub (`BOOKS = {}`).
  The old rules are void. The old file is kept in
  `sandbox/old_config_backup/live_configs/paper_books.py`.
- **Book labs** — `paper_h_lab.py`, `paper_slots.py`, `paper_g_replay.py`,
  `book_g_replay.py`, and `paper_baseline_replay.py` depend on the removed
  `paper_books` tables. They are not live paths.
- **`restart_h.ps1`** — it starts the closed `paper_books.py` stub. It cannot
  restart Book H.
- **`tier_calibration.py --check`** — it compared the $1,000 block with Book H.
  Book H is closed, so the check now says RETIRED. The tier blocks themselves
  are still readable with `--tier`.
- **`arming_gate.py`** — Overwatch marks the old arming gate inactive. Its
  state file is empty. Do not revive it.
- **`audit_log.py`** — no production caller after the reset. The old audit
  test expects a scanner helper that is gone.
- **`evidence_gate.py`** — no production caller after the reset. The old
  Enhanced Evidence Gate is not part of the current path.
- **`liquid_universe.py`** — no live scanner import; its config flags were
  removed by the reset.
- **`sure_thing.py`** — no live scanner or app import; the sure-thing route
  was removed.

## Old stack and old records

- **`start_detached.ps1`, `launch_stack.ps1`, `Launch Scout.bat`,
  `Launch Kraken.bat`, `stop_stack.ps1`** — these start or stop the old
  scanner, bot, volatility, Streamlit, and hindsight stack. The live stack is
  Overwatch plus the collectors.
- **`night_pnl.txt`, `test_night.py`, `wallet_study.json`, `diag_wallet.py`** —
  old studies and old trade dumps. No current writer.
- **`ops/payer_alert.py`, `ops/price_alert.py`, `ops/silent_alert.py`,
  `ops/canary_enable.py`** — no job in `ops/scout_jobs.json`; they call ntfy
  directly. Pushes are off.
- **`ops/fleet_sweep.py`, `ops/recovery_scenarios.py`** — they work, but no
  job starts them. They are manual tools, not part of the live path.
- **`contest_loop.py`** — old unattended paper loop. Keep it only as a replay
  tool; do not point it at live state.
- **`paper_forward.py`, `contest_book.py`** — they work, but no scheduler
  starts them. They are not part of the live path.
- **`hindsight_service.py`, `timing_shadow.py`** — not running and not in the
  job table. They are manual research tools.
- **`worth_ladder_controller.py`, `evidence_ladder.py`, `evidence_store.py`,
  `runtime_tripwire.py`, `surething_autorefit.py`** — no production caller.
  Keep them as manual tools only.
- **`scanner_next_push.py`** — diagnostic only. It prints the next push text
  and sends nothing.
- **`test_coin_history.py` promotion tests** — 16 checks pass; 9 old checks
  fail because `scratch/_timing_tournament.py` imports the removed
  `edge_policy.RISK_CAP_PCT`. The live coin-history store works. Do not revive
  the removed risk-cap rule to make the old test pass.
- **`full_audit.py`** — old end-to-end audit for the old scanner/bot/Streamlit
  stack. It is not the current nightly check.

## Stale tests and old audit tools

- **`test_coin_history.py`** — 16 checks pass. The 9 tournament checks fail in
  `scratch/_timing_tournament.py` because that old scratch file imports
  `edge_policy.RISK_CAP_PCT`, which the current `edge_policy.py` does not have.
  This is stale scratch tooling, not a live coin-history failure.
- **`test_scout_audit.py`** — it expects `background_scanner._build_evidence_context`
  and the old evidence gate. That helper is gone after the reset.
- **`test_scout_docs.py`** — it is a script, not a pytest suite; it ran no tests.
  It pins the old README exit ladder.
- **`full_audit.py`** — it compiles the old scanner/bot/Streamlit stack and uses
  the old `.venv` paths. It is not the current Overwatch/collector audit.
- **`coin_floors.py`** — no live scanner import after the reset; only old
  studies and the runtime-state list mention it.
- **`reports/`** — old hygiene and stale-purge records. They are history, not
  live status.
- **Old book tests** — `test_push_phone.py`, `test_no_push.py`,
  `test_push_trace.py`, `test_push_books.py`, `test_three_books.py`,
  `test_book_end.py`, `test_book_g.py`, and `test_book_h.py` still read
  `paper_books.BOOKS` or `paper_books.sb`. The books are closed, so these tests
  cannot run. The live push gate is covered by `test_pro_push_gate.py`.
- **Stale test pins** — `test_triwatch.py` looks for lowercase "Trend broke"
  while the scanner writes "TREND BROKE"; `test_contestselect.py` expects three
  choices while the Funded selector offers four; `test_buylow.py` and
  `test_liquid_universe.py` expect config flags removed by the reset;
  `test_climbout.py` expects the removed sure-thing route. These are test
  pins, not live-path failures.
