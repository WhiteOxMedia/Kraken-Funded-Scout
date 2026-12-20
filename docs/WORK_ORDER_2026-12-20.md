# Work order — 2026-12-20: Wire console plates into Scout decisions

> **Owner amendment 2026-12-20 (suspend rule 71, rule conflict named):**
> Anthony suspended rule 71 and gave Scout full control over its own
> console. This revises the "Rule 71 stays locked" line below and the same
> line in the 2026-12-18 order and Phase 1 doc. `racer_suspend.json` blocks
> new rule 71 entries; `live_rule_lock.locked` is false so Scout's console
> owns the rule. `active_setting` was not changed by this amendment.

Owner instruction: Anthony, 2026-12-20. This order amends the conflicting
parts of `docs/WORK_ORDER_2026-12-18.md` and
`docs/PHASE_1_SCOUT_PERSONALITY.md`. See "Rule conflict rule" below.

Why: the 2026-12-18 rule was written before Anthony moved past Overwatch-only
work to making Scout itself capable (pass its own contest, see the bigger
picture, put the pieces together in the right order, try things, and hold
hopes and dreams). Anthony did not know the plate wiring was not already
done when he made the 2026-12-18 rule. Scout still needs the plate wiring.

Base: Scout branch `scout-wick-rule-2026-12-11` at `07f89cf`.
Handoff: `reports/HANDOFF_from_Rambo_plate_wiring_2026-12-20.md`
(Rambo branch `scout/rambo-work-2026-12-20`).

## Rule conflict rule (applies from now on)

If a new rule contradicts a current rule, do not silently reject the new
rule. Its purpose is a revision or a rewrite. Say the conflict out loud,
name the old rule and the new rule, then follow the newer owner instruction
and record what changed in the changes/lessons file. Do not drop the old
rule in silence either. Where this order conflicts with
`docs/WORK_ORDER_2026-12-18.md` or `docs/PHASE_1_SCOUT_PERSONALITY.md`, this
order wins for the work below.

## What stays locked (no change from this order)

- Rule 71 stays locked. `active_setting` does not change.
  `racer_config.json` `live_rule_lock.locked` stays `true`.
- The cherry-picker entry rule does not change.
- Holdout days 92-122 (front tape) are not used to choose anything.
- Goal, stop, hold, risk, floor, and size caps do not change. Only the
  controls named below may move, and each starts OFF.
- No plate is deleted. All plates keep rendering on the console.
- Live files get a backup before each edit. Live changes follow paper tests.
- Live orders and live settings change only after the test for that item
  passes and Anthony signs off on the dial going to 1.
- Overwatch stays the only live proposer of a dial change. Front days are
  never used to choose.

## Owners and files

| Owner | Files / work |
|---|---|
| Rainforest (this machine) | Live repo edits with backup and tests: `app.py` plate labels only, `overwatch_gate_learning.py`, `overwatch_optimizer.py`, `auto_adjust.py` / telemetry alpha path, `racer_live.py`, `background_scanner.py` gate-relief call sites, `discipline.py`, `telemetry_adjust.py`, dial files. Branch `scout-wick-rule-2026-12-11`. |
| Rambo | Test tape and scorecard evidence for items 1-5 on a worker branch. Report only. No live edits. |
| Rocky | Independent check of the test tables: halves, quarters, trade counts, fees and spread charged once. Report only. No live edits. |
| Overwatch | Runs the weekly learning loop; proposes gate changes through the test bar. No plate deletion. |

Workers use their own branches and report back through the repo. Rainforest
pulls and applies only what passes the test bar.

## Dials (new, all default OFF)

Use the existing dial pattern (`*.dial.json` beside the state file, env var
overrides, default OFF). One dial per item, read live each cycle:
`gate_quality_wired=0`, `payer_ratio_wired=0`, `burial_alpha_wired=0`,
`stalled_exit_wired=0`, `tide_state_wired=0`. Rollback is delete the dial
or set it to 0. No restart needed.

## Common acceptance test (every wired item)

- Use only information known at decision time. No max-high or future
  outcome. A refusal or signal counts only after its forward window has
  closed (7-hour pricing window).
- Minimum sample: 30 refusals per gate or 5 complete 4-hour windows per coin
  set, unless the item sets a stricter rule.
- Compare against the current live decision on the same tape and period.
- Pass = positive effect on both 62-day halves and at least 3 of 4 fresh
  31-day quarters, after real fees and spread charged once, with at least 20
  trades.
- A fail goes into `FAILED_IDEAS.md`. Keep the dial OFF. Keep the plate on
  the console.
- After a pass, run a paper or canary check for at least 14 days or 20
  rotations before full live use. Anthony signs off before a dial goes to 1.

## Wiring items

### 1. Gate quality -> gate thresholds (partly done)

Keep `_render_gate_quality` and the weekly loop (`4375ae5`). Harden the loop:
- Keep only refusals whose 7-hour pricing window has closed.
- Per gate, compute P/B and a Wilson 95% lower bound. Shrink small samples
  toward the pooled rate. Require B >= 30.
- Compare against the current live decision on the same tape and period.
- Pass = the common test above.
- Live gate changes stay behind `gate_quality_wired` (default 0). No live
  write from the loop while the dial is 0.

Files: `overwatch_gate_learning.py`, `overwatch_optimizer.py`,
`background_scanner.py` gate-relief call sites, `discipline.py`,
`telemetry_adjust.py`, plate label in `app.py`.

### 2. Window payer ratio -> gate threshold or size

Keep `_render_window_pay`. Add the causal smoother:
- Use completed windows only (older than the 7-hour pricing delay).
- EWMA of r over the last 6 complete windows. Require at least 5 windows.
- Optional: combine with the gate-level lower bound. Do not use the raw
  previous window.
- If low r persists (upper bound below 0.25), apply a capped step: move the
  gate mix one step, or set a size multiplier in 0.8-1.0. Never raise size
  above 1.0 without proven edge.
- Test against the live rule. If it has no edge, record the fail in
  `FAILED_IDEAS.md` and keep the plate.

Dial: `payer_ratio_wired` (default 0). Files: telemetry source, `app.py`
(`_window_pay_recent`, `_render_window_pay`), `overwatch_gate_learning.py`,
scanner gate threshold or size path.

### 3. Burial hindsight -> alpha

Keep `_render_burial_hindsight`. Mark the max-high plate review-only on the
page while the causal input is wired. Do not delete it.
- Use only refusals whose 7-hour window is complete.
- Per gate and quick bucket, compute completed payer rate and median
  capture (net of spread and fee) with a minimum sample of 30.
- Convert to an alpha multiplier capped at 0.85-1.15, shrunk toward 1.0.
- Feed the multiplier into the existing alpha path. Do not use max-high.

Dial: `burial_alpha_wired` (default 0). Files: `app.py`
(`_burial_hindsight`, `_render_burial_hindsight`), alpha/auto_adjust path,
`auto_adjust.py`, `telemetry_adjust.py`.

### 4. Stayed-too-long -> exit timing

Keep `_render_cooldown_review`. Racer exits are owned by `racer_live.py`
(`_advance_open`) after `07f89cf`. Build a causal stall rule on that path:
- At a fixed age (match the trade horizon, for example 4h or 24h), if the
  position has not reached a minimum favorable move and the trail has not
  tightened, tighten the trail by one ratchet step (for example 3.0% -> 2.0%
  or 2.0% -> 1.5%), or move the stop to entry + 2 x round-trip cost.
- Never widen a stop. Cap one tightening per trade.
- Test against the incumbent ladder on the live ledger tape with the
  control-cost bar. If control cost is worse, record the fail and keep the
  plate.

Dial: `stalled_exit_wired` (default 0). Owner sign-off is needed before the
dial goes to 1. Files: `racer_live.py` (entry into exit path), plate in
`app.py`, `background_scanner.py` (`scout_exit_check`), `discipline.py`,
`profit_guard.py`. No change to `active_setting`.

### 5. Tide history -> entry bar and size

Keep `_render_tidebar_history`, `_render_flip_audit`, `_tidebar_verdict`.
They are weekly hindsight and may hold simulated rows, so use only the
current causal tide state at decision time:
- Benched or unfavorable state: raise the entry bar by one step and set a
  size multiplier in 0.5-1.0.
- Normal state: keep the current bar and size 1.0.
- Never use a future week or a simulated flip row.
- Test on fresh data before wiring.

Dial: `tide_state_wired` (default 0). Files: plate and readers in `app.py`,
scanner drivers around 7754-7782, `tidebar_weekly.py`, entry bar/size path in
`racer_live.py`. No change to `active_setting`.

## Plates that stay display-only (with reason)

| Plate | Reason it stays display-only |
|---|---|
| The bones | Live wallet, positions and reconciliation display. The scanner already reads the account and watch file directly. No signal. |
| Cache strip | In-process cache counters. Operations view only. |
| Buried popups list | Raw refusal log with no priced outcome. It becomes an input only through the causal burial ledger; until then it is a record. |
| Discipline score and total left | Retrospective heuristic and hindsight estimate. Only the gate-relief and release fields are decision inputs. The score stays a display. |

No plate is deleted. Gate quality, window payer ratio, burial hindsight,
stayed-too-long, tide bar history, and flip audit stay on the console.

## Report back

- Test table for each item: sample, effect, both halves, quarters, pass/fail.
- Files changed and dial names.
- Live setting before and after for each dialed item.
- Confirmation that no plate was deleted and all plates still render.
- Confirmation that one full scanner cycle and the console render run clean
  with all modules present and fresh data.
- Updated display-only table with any new reasons.
- Any old rule that conflicted with this order, named with the resolution.
