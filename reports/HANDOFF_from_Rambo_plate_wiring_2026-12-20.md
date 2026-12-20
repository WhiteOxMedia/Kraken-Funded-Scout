# Handoff to Rainforest: Scout console plate wiring

Date: 2026-12-20. From: Rambo. For: Rainforest (live Scout machine,
`C:\Users\birds\Workspace\kraken_scout`).

This PC has only the older OneDrive Scout copy (Nov 12). That copy is missing
9 imported modules and live data, so no code or live settings were changed
from here. Do this work in the live Scout checkout on Rainforest.

## Goal

1. Wire useful console plate data into scanner decisions.
2. Make gate quality and window payer ratio useful, not display-only.
   Both failed their first test on 2026-12-16. Fix the measurement, prove
   value out of sample, then wire. Do not simply show them again.
3. Every plate that stays display-only must have a written reason.
4. Change live settings only after the test for that item passes.

## Rule from the Dec 16 test (do not skip)

The first versions of gate quality (per-gate would-be-payer share) and window
payer ratio failed on the Rambo records and both tapes:
- mean next-window r after a low-r window = 0.257 against the 0.25 bar;
- rank correlation 0.04;
- filter moved the median by at most $0.01.

Both plates were removed. `sandbox/FAILED_IDEAS.md` says not to rebuild the
same formulas. Any new version must be causal and must pass the acceptance
test below before it changes a live gate, size, alpha or exit.

Common acceptance test for every wired item:
- Use only information known at decision time. No max-high or outcome from the
  future. A refusal or signal counts only after its forward window has closed.
- Minimum sample: 30 refusals per gate or 5 complete 4-hour windows per coin
  set, unless the item already sets a stricter rule.
- Compare against the current live decision on the same tape and period.
- Pass = positive effect on both 62-day halves and at least 3 of 4 fresh
  31-day quarters, after real fees and spread once, with at least 20 trades.
- A fail is written to `FAILED_IDEAS.md` and the control is not wired.
- Every wired control is behind a dial file, read live each cycle, default OFF.
  Rollback = delete the dial or set it to 0. No restart needed.

## Wiring work

### 1. Gate quality -> gate thresholds

Live files: `app.py` (`_gate_quality_weeks` 3346, `_render_gate_quality` 3412),
`background_scanner.py` (gate relief call sites around 1710, 2159, 8634,
10786), `discipline.py`, `telemetry_adjust.py`.

Build the causal version:
- Read the telemetry journal (`auto_adjust` events). Dedupe each rotation to
  the max-B snapshot.
- Keep only refusals whose 7-hour pricing window has closed.
- Per gate: compute P/B and a conservative lower bound (Wilson 95%). Shrink
  small samples toward the pooled rate. Require B >= 30.
- Map to a bounded gate adjustment: if the lower bound is above the pooled
  rate, loosen that gate by one existing gate-relief step; if below, tighten
  by one step or leave. Cap the change per rotation (one step max).
- Test the causal rule on the Rambo records and both tapes. If it fails,
  record the fail and do not wire.

Dial: `gate_quality_wired` (default 0). After a pass, set to 1 and record the
before/after in the changes log.

### 2. Window payer ratio -> gate thresholds or size

Live files: same telemetry source; `app.py` (`_window_pay_recent` 3467,
`_render_window_pay` 3533); scanner gate threshold or size path.

The one-window rule failed. Try a causal smoother:
- Use completed windows only (older than the 7-hour pricing delay).
- EWMA of r over the last 6 complete windows; require at least 5 windows.
- Optional: combine with gate-level lower bound. Do not use the raw previous
  window.
- If low r persists (upper bound below 0.25), apply a capped step: loosen or
  tighten the gate mix by one step, or set size multiplier in 0.8-1.0.
  Never raise size above 1.0 without proven edge.
- Test against the live rule. If it still has no edge, record the fail and do
  not wire.

Dial: `payer_ratio_wired` (default 0).

### 3. Burial hindsight -> alpha

Live files: `app.py` (`_burial_hindsight` 2948, `_render_burial_hindsight`
3587), scanner alpha/auto_adjust path around 6236 and 6554,
`auto_adjust.py`, `telemetry_adjust.py`.

The current plate is not causal: it prices a refusal with the max high in the
next 7 hours. Keep that plate display-only as a review tool.
Causal alpha input:
- Use only refusals whose 7-hour window is complete.
- Per gate and quick bucket, compute completed payer rate and median capture
  (net of spread and fee) with a minimum sample of 30.
- Convert to an alpha multiplier capped at 0.85-1.15, shrunk toward 1.0.
- Feed the multiplier into the existing alpha path; do not use max-high.
- Test before enabling. Dial: `burial_alpha_wired` (default 0).

### 4. Stayed-too-long -> exit timing

Live files: `app.py` (`_render_cooldown_review` 4597, "stayed too long"
4625), `background_scanner.scout_exit_check`, `discipline.py`,
`profit_guard.py`.

The plate is a daily hindsight label. Build a causal stall rule:
- At a fixed age (match the trade horizon, for example 4h or 24h), if the
  position has not reached a minimum favorable move and the trail has not
  tightened, tighten the trail by one ratchet step (for example 3.0% -> 2.0%
  or 2.0% -> 1.5%) or move the stop to entry + 2 x round-trip cost.
- Never widen a stop. Cap one tightening per trade.
- Test against the incumbent ladder on the live ledger and tape using the
  control-cost bar from the README studies. If control cost is worse, keep
  display-only.

Dial: `stalled_exit_wired` (default 0).

### 5. Tide history -> entry bar and size

Live files: `app.py` (`_render_tidebar_history` 6778, `_render_flip_audit`
6271, `_tidebar_verdict` 4966), scanner drivers around 7754-7782,
`tidebar_weekly.py`.

History and flip audit are weekly hindsight and may contain simulated rows.
Use only the current causal tide state at the time of the decision:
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
| Burial hindsight plate (current form) | Uses the max high in the next 7 hours. That is future information. Review only. The causal alpha version in item 3 is the decision input. |
| Tide bar history and flip audit | Weekly history and simulated flip rows. Review only. Only the current causal tide state in item 5 is a decision input. |
| Gate quality and window payer ratio (old formulas) | Failed the Dec 16 test. Do not show them as validated inputs. Only the new causal versions in items 1 and 2 may be enabled, and only after they pass. |

## Live settings to change (on Rainforest, after each pass)

Use the existing dial pattern (`*.dial.json` beside the state file, env var
overrides, default OFF) and add one dial per item:
`gate_quality_wired`, `payer_ratio_wired`, `burial_alpha_wired`,
`stalled_exit_wired`, `tide_state_wired`.

For each item:
1. Run the acceptance test and record the numbers.
2. If fail: keep dial OFF, write the fail to `FAILED_IDEAS.md`, stop.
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
- Confirmation that one full scanner cycle and the console render run clean
  with all modules present and fresh data.
- Updated display-only table with any new reasons.
