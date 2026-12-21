# Handoff to Rainforest: Scout console plate wiring

Date: 2026-12-20 (rev 4). From: Rambo. For: Rainforest (live Scout machine,
`C:\Users\birds\Workspace\kraken_scout`).

Rev 4: Added the comparison with Rainforest branch `08004eb` (and the owner
rule-71 suspension commits after it, tip `a901da5`). All five dials are now
wired and OFF. Items 4 and 5 failed the back test, items 1 and 2 have no
trigger, item 3 is unproven. The 2026-12-20 work order exists and the plate
wiring is in. "What is left before any dial goes to 1" is below.

Rev 3: Added the direct comparison with Rainforest branch `07f89cf` below:
what is resolved, what is open, and what needs a new work order.

Rev 2: I removed the stale line "Both plates were removed" and the
display-only rows for unwired plates. The current Rainforest branch `07f89cf`
shows that `d831024` restored both the gate quality and window payer ratio
plates, and `4375ae5` already wired gate quality into the weekly Overwatch
learning loop. Wire the remaining plates. Do not delete any plate.

## Comparison with branch 08004eb (2026-12-20)

Compared `08004eb` (Scout branch `scout/scout-wick-rule-2026-12-11`,
2026-12-20 14:05 MST) with this handoff. The branch tip after it is `a901da5`
(14:25 MST). Those 3 later commits do not change the plate wiring.

Result: all 5 items are wired behind 5 dials that start OFF. No dial file
exists, so all 5 dials are OFF. No plate was deleted. Rule 71 and
`active_setting` were not changed by the plate wiring. No live setting was
changed.

| Item | Status on 08004eb | What is resolved | What is open | Dial |
|---|---|---|---|---|
| 1. Gate quality -> gate thresholds | Wired behind dial; no proposal today | `overwatch_gate_learning.py` keeps only closed 7h windows, needs B >= 30, uses a Wilson 95% lower bound and small-sample shrink, needs 20+ trades, both halves up and 3 of 4 quarters up. It holds live writes while the dial is OFF. Read-only live run: 20 closed windows, 491 burials, 95 payers, base 19.3%. No gate clears the bound, so no proposal this week. | No qualifying proposal on today's telemetry. Needs a passing tape test against the live decision, then a 14-day paper or canary run, then owner sign-off. | `gate_quality_wired` OFF |
| 2. Window payer ratio -> gate threshold or size | Wired behind dial; no trigger today | Causal EWMA over the last 6 complete windows (need 5+), upper bound check below 0.25, one-step tighten of the busiest gate, size multiplier in 0.8-1.0. Read-only live run: EWMA r 33.8%, upper bound 45.8%, so no trigger. | The ratio is above the 0.25 trigger bar. Needs a trigger, then the tape test, paper or canary run, and owner sign-off. | `payer_ratio_wired` OFF |
| 3. Burial hindsight -> alpha | Wired behind dial; unproven | `causal_burial_alpha` and `burial_alpha_multiplier` use completed 7h windows only, min sample 30, payer rate and median capture net of fee and spread, shrunk to 1.0, capped 0.85-1.15. It feeds `compute_delta` in `auto_adjust.py` only when the dial is ON; OFF restores the old alpha. The plate is labelled REVIEW ONLY in `app.py`. Read-only live run: 52,201 closed-window refusals, multiplier 1.0486. | No trade-level tape path exists for the guard-factor alpha: rule 71 has gate none, and the sandbox sim has no scanner `auto_adjust` gates. Needs a tape test against the live decision, then paper or canary and owner sign-off. | `burial_alpha_wired` OFF |
| 4. Stayed-too-long -> exit timing | Wired behind dial; FAILED back test | One stall tighten in `racer_live.py` `_advance_open`: at 4h with favorable move under 0.4%, the stop moves once to entry + 0.16% (2 x round-trip cost); never widens. Unit tests pass (16 in `test_plate_wiring.py`, existing racer tests green). | Acceptance back test on the 224-day tape: 5,591 trades (67 changed), first half -$163.68, second half -$62.13, 0 of 4 quarters up. Fail is in `scout_sandbox/FAILED_IDEAS.md`. Needs a new rule revision and a new test before it can pass. | `stalled_exit_wired` OFF |
| 5. Tide history -> entry bar and size | Wired behind dial; FAILED back test | `racer_live.py` raises the thrust bar by 0.5 pp and sizes at 0.5 when the live `_fleet_tide()` is OUT. FLAT or RISING keeps the bar and size 1.0. Stale or missing tide fails closed. Unit tests pass. | A 13-coin proxy passed (+$1,341.90 / +$1,037.16, 3 of 4 quarters), but it matches the live 204-pair tide only 72.9% of the time. With the real live source on the 76 overlapping days from `ohlcv_cache.db`: both halves negative (-$368.05, -$2,151.22), 1 of 4 quarters up. The live tide cache spans only 84 days, so the 62-day halves cannot be built from it. Fail is in `scout_sandbox/FAILED_IDEAS.md`. Needs a longer live tide cache to test the 62-day halves, or a cheaper test that the owner accepts, then a new test. | `tide_state_wired` OFF |

Checks run on `08004eb`: `test_overwatch_gate_learning.py` 38 passed;
`test_plate_wiring.py` 16 passed; `test_racer_live.py` green;
`test_autoadjust.py` 94 passed; `test_hindsightapi.py` 53 passed;
`test_freshnessfix.py` 45 passed and 1 failed on live contest account state
(not caused by plate wiring).

Rule 71 on the later tip `a901da5`: by owner instruction, Anthony suspended
rule 71. New `racer_suspend.json` blocks new rule 71 entries and clears
pending triggers; open exits still run. `live_rule_lock.locked` is false in
both config copies. `active_setting` is unchanged. This is an owner change
and is not part of this handoff.

### What is left before any dial goes to 1

- Items 1 and 2: wait for a qualifying trigger or proposal on fresh closed
  windows. No gate clears the Wilson 95% lower bound today, and the causal
  EWMA upper bound is 45.8% against the 0.25 bar.
- Item 3: build a trade-level tape test path for the alpha multiplier. None
  exists yet.
- Items 4 and 5: failed the acceptance back test. Keep the dials OFF. Record
  any new rule revision in `FAILED_IDEAS.md` if it fails again. Item 5 also
  needs a longer live tide cache (84 days today) to build the 62-day halves.
- For every item that passes: compare against the current live decision on
  the same tape and period (both 62-day halves up, at least 3 of 4 fresh
  31-day quarters up, 20+ trades, real fees and spread charged once).
- After a pass: run a paper or canary check for at least 14 days or 20
  rotations before full live use.
- Get Anthony's sign-off before any dial goes to 1. Log before, after,
  sample, test result and rollback in the changes/lessons file.
- Confirm no plate was deleted and all plates still render; goal, stop,
  hold, risk, floor and size caps stay unchanged.

## Comparison with branch 07f89cf (2026-12-20) - history, resolved by 08004eb

Compared `07f89cf` (Scout branch `scout/scout-wick-rule-2026-12-11`,
2026-12-20 10:25 MST) with this handoff. The work order below was issued as
`docs/WORK_ORDER_2026-12-20.md` and the wiring is in at `08004eb`.

Result: 0 of 5 items are fully done. 1 item is partly done (gate quality has
a weekly loop, but it does not meet the test bar). 4 items are open. A new
work order is needed because the current rules forbid edits to the files we
must change (see "What needs a new work order" below).

| Item | Status on 07f89cf | What is resolved | What is open | Work order |
|---|---|---|---|---|
| 1. Gate quality -> gate thresholds | Partly resolved | Plate is on the console (`d831024`). Weekly learning loop is wired (`4375ae5`): `overwatch_gate_learning.py` and `_ow_gate_learning` in `overwatch_optimizer.py`. First decision (2026-12-16, `climb-floor`, loosen floor cushion x0.90) was rejected: baseline -$121.24, proposed -$196.34, both halves lost. No live gate rule was written. | The loop has no closed-window filter; no Wilson 95% lower bound or small-sample shrink; no 30-sample / 20-trade / 3-of-4-quarter test; no `gate_quality_wired` dial; no canary. `apply_live_change` writes `climb_rules.json` and `overwatch_gate_rules.json` as soon as both halves pass. | New work order needed to edit `overwatch_gate_learning.py` and add the test bar and dial. |
| 2. Window payer ratio -> gate threshold or size | Open | Plate is on the console as a closed dropdown (`d831024`). The loop also has a `window_r` fallback trigger in `choose_proposal`. | No causal smoother: no 6-window EWMA over completed windows, no 5-window minimum, no upper-bound check below 0.25. No capped gate step or size multiplier. No `payer_ratio_wired` dial. `_window_pay_recent` reads the trailing 7 days and does not require a closed pricing window. | New work order needed for `overwatch_gate_learning.py` and the scanner gate or size path. |
| 3. Burial hindsight -> alpha | Open | Plate is on the console and still renders. | Plate is still the max-high version and has no review-only label. No causal completed-window input (minimum 30 samples, payer rate and median capture net of spread and fee, alpha multiplier capped 0.85-1.15 and shrunk to 1.0). No feed into the alpha path. No `burial_alpha_wired` dial. | New work order needed for `auto_adjust.py`, the telemetry/scanner alpha path, and the plate review-only label in `app.py`. |
| 4. Stayed-too-long -> exit timing | Open | Plate is on the console. Racer exits now live in `racer_live.py` (`_advance_open`): stop, goal, hold limit, then sell steps. | No stall rule. No fixed-age check, no one-step trail tighten, no stop move to entry + 2 x round-trip cost. `racer_live.py` has no trail ratchet. No `stalled_exit_wired` dial. | New work order and owner sign-off needed. The Dec 18 work order forbids edits to `racer_live.py` and `racer_config.json`, and the Phase 1 doc forbids changing `active_setting` or touching the live `kraken_scout/app.py`. |
| 5. Tide history -> entry bar and size | Open | Plates are on the console (`_render_tidebar_history`, `_render_flip_audit`, `_tidebar_verdict`). | No causal current tide-state input feeds the entry bar or size. `racer_live.py` has no tide state check in `_open_position` or sizing. The weekly history and flip audit plates are hindsight and may hold simulated rows, so they cannot be used directly. No `tide_state_wired` dial. | New work order needed for `racer_live.py` entry bar and size path, plus a current tide-state reader. |

Display-only plates: unchanged. The bones, cache strip, buried popups list,
and discipline score stay display-only with the written reasons below. No
plate was deleted.

### What needs a new work order

Two rules on `07f89cf` block the wiring:

- `docs/PHASE_1_SCOUT_PERSONALITY.md` says: do not unlock rule 71 or change
  `active_setting`; do not touch the live books, the phone, Scout Pro, the
  Kraken bot, or the live console (`kraken_scout/app.py`). A `docs/WORK_ORDER_2026-12-18.md`
  says: do not edit `racer_config.json`, `racer_live.py`, books, or the bot
  folder.
- The Dec 18 work order is simulation only. It has no lane for wiring a
  console plate into a live decision.

What the new work order must state:

1. The owner and branch for each file group. Items 1-3 touch
   `overwatch_gate_learning.py`, the alpha path (`auto_adjust.py` or the
   telemetry/scanner alpha path), and the plate label in `app.py`. Items 4-5
   touch `racer_live.py` and its entry/size path.
2. Rule 71 and `active_setting` stay locked and unchanged. No item changes
   goal, stop, hold, risk, floor, or size caps.
3. Each new control starts OFF behind its own dial file, read live each
   cycle: `gate_quality_wired=0`, `payer_ratio_wired=0`,
   `burial_alpha_wired=0`, `stalled_exit_wired=0`, `tide_state_wired=0`.
   Rollback is delete the dial or set it to 0. No restart needed.
4. No plate is deleted. All plates must keep rendering on the console.
5. Every wired item needs a test table: sample, effect against the current
   live decision on the same tape and period, both 62-day halves, at least
   3 of 4 fresh 31-day quarters, at least 20 trades, real fees and spread
   charged once. A fail goes into `FAILED_IDEAS.md` and the dial stays OFF.
6. After a pass, run a paper or canary check for at least 14 days or 20
   rotations before full live use. Owner sign-off is needed before any dial
   goes to 1.

## Goal

1. Wire useful console plate data into scanner decisions.
2. Keep the gate quality and window payer ratio plates on the console.
   Gate quality is already wired into the weekly Overwatch learning loop
   (`4375ae5`). Keep that loop. Window payer ratio must also feed decisions,
   not just display.
3. Wire burial hindsight into alpha, stayed-too-long into exit timing, and
   tide state into entry bar and size. Do not delete these plates or leave
   them as display-only without a written reason.
4. Every plate that stays display-only must have a written reason.
5. Change live settings only after the test for that item passes.

## Rule from the Dec 16 test (do not skip)

The first versions of gate quality (per-gate would-be-payer share) and window
payer ratio failed as a buy filter on the Rambo records and both tapes:
- mean next-window r after a low-r window = 0.257 against the 0.25 bar;
- rank correlation 0.04;
- filter moved the median by at most $0.01.

`baffdcc` removed the two plates on 2026-12-16, and `d831024` restored them
the same day as closed dropdowns. My earlier note that they were removed was
stale. Do not rebuild the failed buy-filter formulas, and do not delete the
plates. Any new wiring must be causal and must pass the acceptance test below
before it changes a live gate, size, alpha or exit.

Common acceptance test for every wired item:
- Use only information known at decision time. No max-high or outcome from the
  future. A refusal or signal counts only after its forward window has closed.
- Minimum sample: 30 refusals per gate or 5 complete 4-hour windows per coin
  set, unless the item already sets a stricter rule.
- Compare against the current live decision on the same tape and period.
- Pass = positive effect on both 62-day halves and at least 3 of 4 fresh
  31-day quarters, after real fees and spread once, with at least 20 trades.
- A fail is written to `FAILED_IDEAS.md` and the control is not wired. The
  plate stays on the console.
- Every wired control is behind a dial file, read live each cycle, default OFF.
  Rollback = delete the dial or set it to 0. No restart needed.

## Wiring work

### 1. Gate quality -> gate thresholds

Live files: `app.py` (`_gate_quality_weeks`, `_render_gate_quality`),
`overwatch_gate_learning.py`, `overwatch_optimizer.py`, `background_scanner.py`
(gate relief call sites), `discipline.py`, `telemetry_adjust.py`.

Status on 2026-12-20: wired by `4375ae5` to the weekly Overwatch learning loop.
The loop reads the auto_adjust telemetry journal, dedupes each rotation to the
max-B snapshot, proposes one gate change for the week, tests it on both halves
of the popup-suppression ledger, and writes a live gate rule only if both
halves go up. The first proposal (2026-12-16, `climb-floor`, loosen floor
cushion x0.90) was rejected because both halves lost money. No live gate rule
was written.

Do not delete the plate or the loop. Harden the loop to meet the common test
before it writes a live gate rule:
- Keep only refusals whose 7-hour pricing window has closed.
- Per gate, compute P/B and a conservative lower bound (Wilson 95%). Shrink
  small samples toward the pooled rate. Require B >= 30.
- Compare against the current live decision on the same tape and period.
- Pass = positive effect on both 62-day halves and 3 of 4 fresh 31-day
  quarters, after real fees and spread once, with at least 20 trades.
- Put live gate changes behind the `gate_quality_wired` dial (default 0).
  Observe a paper or canary run for at least 14 days or 20 rotations before
  full live use.

### 2. Window payer ratio -> gate thresholds or size

Live files: same telemetry source; `app.py` (`_window_pay_recent`,
`_render_window_pay`); `overwatch_gate_learning.py`; scanner gate threshold
or size path.

Keep the plate on the console. The loop already uses a low window ratio as a
fallback trigger (`trigger: window_r`). That is not enough. Add the causal
smoother:
- Use completed windows only (older than the 7-hour pricing delay).
- EWMA of r over the last 6 complete windows; require at least 5 windows.
- Optional: combine with gate-level lower bound. Do not use the raw previous
  window.
- If low r persists (upper bound below 0.25), apply a capped step: loosen or
  tighten the gate mix by one step, or set a size multiplier in 0.8-1.0.
  Never raise size above 1.0 without proven edge.
- Test against the live rule. If it still has no edge, record the fail in
  `FAILED_IDEAS.md` and leave the plate on the console.

Dial: `payer_ratio_wired` (default 0).

### 3. Burial hindsight -> alpha

Live files: `app.py` (`_burial_hindsight`, `_render_burial_hindsight`),
scanner alpha/auto_adjust path, `auto_adjust.py`, `telemetry_adjust.py`.

Keep the plate on the console. The current max-high version is not causal:
it prices a refusal with the max high in the next 7 hours. Mark it review-only
on the page while the causal input is wired. Do not delete the plate.
Causal alpha input:
- Use only refusals whose 7-hour window is complete.
- Per gate and quick bucket, compute completed payer rate and median capture
  (net of spread and fee) with a minimum sample of 30.
- Convert to an alpha multiplier capped at 0.85-1.15, shrunk toward 1.0.
- Feed the multiplier into the existing alpha path; do not use max-high.
- Test before enabling. Dial: `burial_alpha_wired` (default 0).

### 4. Stayed-too-long -> exit timing

Live files: `app.py` (`_render_cooldown_review`, "stayed too long"),
`racer_live.py` (now owns racer exits after `07f89cf`), `background_scanner.py`
(`scout_exit_check`), `discipline.py`, `profit_guard.py`.

Keep the plate on the console. Build a causal stall rule:
- At a fixed age (match the trade horizon, for example 4h or 24h), if the
  position has not reached a minimum favorable move and the trail has not
  tightened, tighten the trail by one ratchet step (for example 3.0% -> 2.0%
  or 2.0% -> 1.5%) or move the stop to entry + 2 x round-trip cost.
- Never widen a stop. Cap one tightening per trade.
- Test against the incumbent ladder on the live ledger and tape using the
  control-cost bar from the README studies. If control cost is worse, record
  the fail and leave the plate on the console.
- Racer exits are now owned by `racer_live.py`; put the rule on that path
  and get owner approval before changing it.

Dial: `stalled_exit_wired` (default 0).

### 5. Tide history -> entry bar and size

Live files: `app.py` (`_render_tidebar_history`, `_render_flip_audit`,
`_tidebar_verdict`), scanner drivers around 7754-7782, `tidebar_weekly.py`,
and the entry bar/size path in `racer_live.py`.

Keep the history and flip audit plates on the console. They are weekly
hindsight and may contain simulated rows, so use only the current causal tide
state at the time of the decision:
- Benched or unfavorable state: raise the entry bar by one step and set a
  size multiplier in 0.5-1.0.
- Normal state: keep the current bar and size 1.0.
- Never use a future week or simulated flip row.
- Test on fresh data before wiring.

Dial: `tide_state_wired` (default 0).

## Plates that stay display-only (with reason)

| Plate | Reason it stays display-only |
|---|---|
| The bones | Live wallet, positions and reconciliation display. The scanner already reads the account and watch file directly. No signal. |
| Cache strip | In-process cache counters. Operations view only. |
| Buried popups list | Raw refusal log with no priced outcome. It becomes an input only through the causal burial ledger; until then it is a record. |
| Discipline score and total left | Retrospective heuristic and hindsight estimate. Only the gate-relief and release fields are decision inputs. The score stays a display. |

No other plate is display-only. Gate quality, window payer ratio, burial
hindsight, stayed-too-long, tide bar history and flip audit stay on the
console and must not be deleted. Wire their causal inputs as above.

## Live settings to change (on Rainforest, after each pass)

Use the existing dial pattern (`*.dial.json` beside the state file, env var
overrides, default OFF) and add one dial per item:
`gate_quality_wired`, `payer_ratio_wired`, `burial_alpha_wired`,
`stalled_exit_wired`, `tide_state_wired`.

For each item:
1. Run the acceptance test and record the numbers.
2. If fail: keep dial OFF, write the fail to `FAILED_IDEAS.md`, keep the plate
   on the console, stop.
3. If pass: write the dial file with value 1, log the change with before,
   after, sample, test result and rollback in the changes/lessons file.
4. Observe a paper or canary run for at least 14 days or 20 rotations
   before full live use. Kill the dial if the live result is worse than the
   control.
5. Do not change goal, stop, hold, risk, floor or size caps from these items.
   Those stay as they are unless a separate exit test passes.

## Report back

- Test table for each item: sample, effect, both halves, quarters, pass/fail.
- Files changed and dial names.
- Live setting before and after for each dialed item.
- Confirmation that no plate was deleted and all plates still render.
- Confirmation that one full scanner cycle and the console render run clean
  with all modules present and fresh data.
- Updated display-only table with any new reasons.
