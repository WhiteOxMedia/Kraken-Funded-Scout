# Handoff to Rainforest: Scout console plate wiring

Date: 2026-12-20 (rev 2). From: Rambo. For: Rainforest (live Scout machine,
`C:\Users\birds\Workspace\kraken_scout`).

Rev 2: I removed the stale line "Both plates were removed" and the
display-only rows for unwired plates. The current Rainforest branch `07f89cf`
shows that `d831024` restored both the gate quality and window payer ratio
plates, and `4375ae5` already wired gate quality into the weekly Overwatch
learning loop. Wire the remaining plates. Do not delete any plate.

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
