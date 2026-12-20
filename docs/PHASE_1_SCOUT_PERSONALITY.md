# Phase 1 — Scout finds its own mind (2026-12-18)

> Amended by `docs/WORK_ORDER_2026-12-20.md`. Where this doc conflicts with
> that order (for example the ban on touching `app.py` or `racer_live.py`
> for plate wiring), the 2026-12-20 order wins. Rule 71 and `active_setting`
> stay locked. A new rule that contradicts an old rule must be named as a
> revision or rewrite, never silently rejected.

Yes. Treat this as Phase 1. Phase 1 makes a trader with its own mind.
Phase 2 sells the story (xmrjackpot memberships and SEO through Overwatch)
after the trading record is real.

## Why this makes sense

Scout is not built to copy Anthony. It is built to find trades and rules
Anthony would not think of. A professional trader has three things that a
plain rule runner does not:

1. A written character and standards. What it will do, and what it will
   never do.
2. Hopes and dreams with numbers. What it is working toward now, next, and
   far away.
3. A coach and risk manager who keeps the long view, protects the floor,
   and asks "what could go wrong?" before "what could go right?"

Overwatch is that coach and risk manager. Scout keeps its own voice and its
own journal.

## Phase 1 scope (what is in)

1. **Scout charter and hopes and dreams on the console.** Done this turn.
   - `scout_sandbox/scout_charter.json` holds Scout's who, motto, traits,
     non-negotiables, six dreams and Overwatch's role.
   - `scout_console.py` at `http://127.0.0.1:8765/` shows "Scout's hopes and
     dreams" with live progress from real state (own record, back tape, rule
     lock, lessons). `/state.json` carries the same under `dreams`.
   - The panel names Scout's focus now and what Overwatch is doing at that
     moment. It never claims a rank or a pass that the data does not show.
   - Phase 1 phase name: "Scout finds its own mind".

2. **Scout's own journal and memory.** Done this turn.
   - One entry per trade: why I entered, what would prove me wrong, what
     happened, the exit, and the lesson.
   - One memory per coin: when it works, when it fails, what changed.
   - Append-only and owned by Scout. Overwatch reads it; it does not write it.
   - Shown in short form on the console.
   - Files: `scout_sandbox/scout_trade_journal.jsonl` and
     `scout_sandbox/scout_coin_memory.jsonl`, built only from Scout's own push
     ledger (`kraken_scout/scout_trade_ledger.jsonl`: `source=scout_own_push`,
     `dry_run=false`). `scout_journal.py` appends only missing trade events and
     never rewrites a line. The console shows both tables and `/state.json`
     carries `journal`. Overwatch stores a read-only copy (`scout_journal`) from
     the console state; it never writes the journal files.

3. **The Scout console project map and sequencing simulations.**
   Scout has systems that must work in the right order. The next sandbox
   simulations vary that order and the links between systems, not only the
   trade dials.

   Systems (nodes):
   - market tape and spread table
   - signal scanner (move, lookback, coin set)
   - gates and filters (BTC trend, volume, coin memory)
   - coin picker and slot/risk sizing (floor, fee reserve, tier slots)
   - push out (Scout Pro path) and push validity
   - paper book open, exit ladder and time stop
   - ledger write and audit
   - lessons and memory update
   - Overwatch: propose, test, promote, report
   - rule lock and forward-proof record
   - console: show the true state, hopes and dreams

   Links and timing questions ("if only"):
   - What must arrive before what? For example, does coin memory run before or
     after the coin pick? Does the fee and floor check run before or after
     the pick?
   - What happens when one 1-minute bar touches both goal and stop? Which
     exit rule runs first, and is that fill honest?
   - How soon after a signal does the push become a paper buy? Same bar
     close, next bar open, or one minute later?
   - When does a lesson write? Before the next signal can use it, or after?
   - How often should Overwatch re-tune: after each closed trade, daily, or
     weekly? Faster coaching may help or may overfit.
   - Where can a link fail and leave an orphan push, an open trade with no
     exit push, or a ledger gap? The audit shows gaps now; fix the order.

4. **First sequence tests to queue after the current work-order job.**
   All use the strict unseen back tape (224 days). Front days 92-122 are
   scored only, never used to choose. Fee-first law applies. One fixed rule
   per test; only the order or timing changes.

   | Test | Variation | Question |
   |---|---|---|
   | S1 | Gate before pick vs pick before gate | Same entries? Less work? |
   | S2 | Coin memory before pick vs after pick | Avoid bad coins or cut winners? |
   | S3 | Same-bar exit order: stop-first (now), goal-first, trail-first, time-first | Which order is honest and best after fees? |
   | S4 | Push to paper buy timing: same bar close, next bar open, +60s | Does delay lose the edge? |
   | S5 | Floor and fee reserve check before pick vs after pick | Fewer broken floors, fewer fee-negative trades? |
   | S6 | Overwatch tune cadence: each trade, daily, weekly | Better forward numbers without overfit? |
   | S7 | Push chain order: generate, validate, deliver, ledger write, console | No orphan push, no ledger gap |
   | S8 | Shuffled control for the best sequence | Is the gain real or luck? |

   A sequence change is promoted only on the same bar as a rule: fee-first,
   both halves positive with at least 10 trades each, 3 of 4 quarters
   positive, all four tiers checked (100k must trade), beats shuffled
   control, then live forward proof. Rule 71 stays locked; no sequence test
   changes a live rule.

   **Runner built (2026-12-18): S3 and S4.**
   - `scout_sandbox/race_sequence_tests.py` runs S3 (stop-first, goal-first,
     trail-first, time-first) and S4 (current push fill, same-bar close,
     next-bar open, +60s). It holds one fixed rule (active rule 71, raw entry
     timing), uses the strict 224-day unseen back tape and clips exits at the
     unseen end. It charges the fee-first cost (0.08% round trip Funded,
     0.12% stress), checks the halves/quarters/tiers bar, reports same-bar
     tie counts, and never promotes or edits a live setting.
   - Result: `scout_sandbox/sweep_out/sequence_s3_s4_back_result.json`.
     Report: `scout_sandbox/SEQUENCE_S3_S4_REPORT.md`.
   - Findings: all S3 orders fail the fee-first bar; stop+goal same-bar ties
     are zero on rule 71, trail is off, so stop-first and goal-first give the
     same fills and time-first changes one hold-end exit. All S4 timings also
     fail the bar; every delay is worse than the current push fill.
   - Checks: `scout_sandbox/test_sequence_runner.py` (23 checks pass).
   - Next: S1, S2, S5, S6, S7, S8.

## How Overwatch helps Scout (Phase 1)

- `_ow_read_console_state()` in `overwatch_optimizer.py` reads `dreams` from
  the console state each cycle. It stores `scout_dreams` and `dream_focus` in
  `overwatch_state.json` and logs `dreams_read` with the focus dream. The
  running Overwatch process uses this after its next restart. Until then,
  the console panel says that no dream focus is reported yet.
- Keeps the nearest open dream as the focus (now: first pass at 1k).
- Picks sandbox tests that can move that focus and runs them (it already
  claims `race_grid` and `race_push` shards from `sweep_job.json`).
- Reports the focus dream in its state and on the console once the new code
  runs.
- Protects the floor, the fee law, the locked rule and the holdout.
- Proposes dial changes only through the policy; never trades Scout's paper
  book and never writes Scout's journal.
- Weekly dream report: progress, blockers, next test. Built on the
  console (2026-12-18): the "Weekly Overwatch dream report" panel and
  `/state.json` `dream_report` (format `scout_dream_report_v1`) show the
  ISO week, the focus dream, one progress row per dream, every real blocker,
  the rule lock as a gate, the sequence tests done/open and the next test.
  It reads only real state (Scout ledger, back tape, rule lock, sequence
  result). Overwatch stores the report in its state after its next restart.

## Phase 2 boundary (later, not now)

- Overwatch expands into xmrjackpot memberships and SEO.
- Community growth starts only after Phase 1 has an audit-clean, real
  trading record to show.
- No Phase 2 work starts in this phase.

## Do not do

- Do not unlock rule 71 or change `active_setting`.
- Do not change the cherry-picker entry rule.
- Do not use holdout days 92-122 to choose anything.
- Do not claim a leaderboard rank without a verified source.
- Do not touch the live books, the phone, Scout Pro, the Kraken bot or the
  live console (`kraken_scout/app.py`).
- Do not let Overwatch write Scout's journal or let Scout write live dials.

## Near-term order

1. Let the current work-order job finish (rule 71 evidence, bot fee-first,
   new grid/push samples).
2. Build the per-trade journal and the coin memory display on the console.
3. Sequence test runner: S3 and S4 built and run on the back tape. Next: S1,
   S2, S5, S6, S7, S8.
4. Weekly Overwatch dream report on the console. Done (2026-12-18):
   `scout_console.py` `_dream_report()` and the page panel;
   `overwatch_optimizer.py` stores `dream_report` and logs `dream_report_read`
   after its next restart. Checks: `test_scout_dream_report.py`.
5. Add a verified leaderboard capture (manual or user-supplied file) before
   any rank shows on the console.
