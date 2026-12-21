"""test_profitguard.py — the adaptive profit guard (user spec, Sep 22).

HERMETIC first: the scanner seams (_fleet_tide, rotation_key_for_hour,
_now_mst) are stubbed before import, the thresholds/state files are
pointed into a tmp dir, and every modifier is pinned to fixed stubs so
each formula's arithmetic is computed, not read. LIVE probes of the real
book ride inside, clearly marked.
"""
import json
import math
import os
import sys
import time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

FAILS = []
PASSES = []


def check(n, cond, why=""):
    (PASSES if cond else FAILS).append(n)
    print(f"  {'PASS' if cond else 'FAIL'} {n}: {why}")


_MST = timezone(timedelta(hours=-6))
HERE = Path(__file__).resolve().parent
import tempfile
TMP = Path(tempfile.mkdtemp(prefix="pgtmp_"))
TMP.mkdir(exist_ok=True)
(TMP / "profit_guard_state.json").unlink(missing_ok=True)   # no cross-run leaks

# ── stubs BEFORE the import ──────────────────────────────────────────────
bs = types.ModuleType("background_scanner")
bs._fleet_tide = lambda max_age_s=300: (78.0, "RISING")
bs.rotation_key_for_hour = lambda h: ["00-04", "04-08", "08-12", "12-16",
                                      "16-20", "20-24"][min(h // 4, 5)]
bs._now_mst = lambda: datetime.now(_MST)
bs.TIDE_RISING_MIN = 75.0
bs.TIDE_OUT_MAX = 35.0
sys.modules["background_scanner"] = bs

import profit_guard as pg

_ORIG_RS = pg.rotation_strength
_ORIG_RUN = pg._run_lengths
_ORIG_AM = pg.asset_memory
_ORIG_FACTS = pg._daily_facts

_REAL_ROOT = pg.ROOT
pg.ROOT = TMP                    # thresholds + state + trades all in tmp now
# (the old suite-long STATE_FILE pin is GONE, Sep 24: state now follows
# ROOT per call — _state_file() derives it from the CURRENT ROOT, so
# every sandbox redirect below is hermetic without a manual pin. The
# explicit-pin contract is still proven at 9.0 and used by the LIVE
# probes with their byte-exact restore.)
(TMP / "rotation_thresholds.json").write_text(json.dumps({
    "median": {"weekday": {
        "08-12": {"avg_move": 2.4, "std": 1.5, "median_volume_usd": 60000,
                  "false_breakout_rate": 0.05},
        "16-20": {"avg_move": 0.8, "std": 0.9, "median_volume_usd": 4000,
                  "false_breakout_rate": 0.40}}}}), encoding="utf-8")


def _reset():
    pg._ENV_CACHE.update(ts=0.0, v=None)


# ════════ 1. EnvScore ════════
print("== 1. EnvScore = w_r * RS + w_t * TIDE ==")
_when = datetime(2026, 9, 22, 9, 0, tzinfo=_MST)          # weekday 08-12 cell
check(1.1, pg.rotation_strength(_when) == 5,
      "RotationStrength: 1 + 2.4/1.5 + liquidity + clean breakouts -> 5")
_when2 = datetime(2026, 9, 22, 17, 0, tzinfo=_MST)        # weekday 16-20 cell
check(1.2, pg.rotation_strength(_when2) == 1,
      "RotationStrength: thin liquidity + choppy breakouts clamp to 1")
check(1.3, pg.tide_score() == 5.0, "RISING tide scores 5")
bs._fleet_tide = lambda max_age_s=300: (20.0, "OUT")
check(1.4, pg.tide_score() == 0.0, "OUT tide scores 0")
bs._fleet_tide = lambda max_age_s=300: (60.0, "FLAT")
check(1.5, abs(pg.tide_score() - 3.25) < 1e-9,
      "FLAT interpolates breadth 60% -> 3.25 inside 2-4")
bs._fleet_tide = lambda max_age_s=300: (78.0, "RISING")
_reset()
check(1.6, abs(pg.env_score(_when, force=True) - 5.0) < 1e-9,
      "EnvScore = 0.6*5 + 0.4*5 = 5.0")
bs._fleet_tide = lambda max_age_s=300: (20.0, "OUT")
_reset()
check(1.7, abs(pg.env_score(_when, force=True) - 3.0) < 1e-9,
      "EnvScore with OUT tide = 0.6*5 (weights renormalized)")
bs._fleet_tide = lambda max_age_s=300: (_ for _ in ()).throw(RuntimeError("dead"))
pg.ROOT = HERE / "_pgtmp_nothresholds"
pg.ROOT.mkdir(exist_ok=True)
_reset()
check(1.8, pg.env_score(_when, force=True) is None,
      "both halves dead -> None (never an invented env)")

# ════════ 2. DiscMod ════════
print("== 2. DiscMod = 1 - penalty/10 ==")
check(2.1, pg.disc_mod_from_penalty(0) == 1.0, "penalty 0 -> 1.0")
check(2.2, pg.disc_mod_from_penalty(2.0) == 0.8, "penalty 2 -> 0.8 (typical)")
check(2.3, pg.disc_mod_from_penalty(10) == 0.0, "penalty 10 -> 0.0")
check(2.4, pg.disc_mod_from_penalty(12) == 0.0, "over-10 clamps to 0.0")
check(2.5, pg.disc_mod_from_penalty(None) is None, "None -> None (neutral)")

# ════════ 3. MLT_Corr + daily facts ════════
print("== 3. MLT_Corr = MoneyLeftOnTable / DailyGoal ==")
# HERMETICITY (Sep 27): discipline_penalty() composes the meta layers'
# LIVE RCL/SAL extra (meta_layers.discipline_penalty_extra reads that
# module's own production state file, which pg.ROOT does not redirect).
# The live stamp (1.968 on Sep 27) made 3.4/3.5/8.x pass only while the
# fleet was clean - the metalayers latent-bomb class, sibling of the
# STATE_FILE fix (1f4bc7c). Sections 3-8 are PURE-MATH pins: the extra
# is patched to zero here and restored before section 9 (whose LIVE
# probes want the real state). The dock itself stays proven by 3.6.
import meta_layers as _ml_fix
_ML_EXTRA_REAL = _ml_fix.discipline_penalty_extra
_ml_fix.discipline_penalty_extra = lambda: 0.0   # hermetic zero, sections 3-8
pg.ROOT = TMP
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 30.0,
                                     "daily_pace": 60.0}
check(3.1, pg.money_left_on_table() == 30.0, "yesterday's left reads from the facts")
check(3.4, pg.discipline_penalty() == 2.0, "score 80 -> penalty 2.0")
check(3.5, abs(pg.disc_mod_from_penalty(pg.discipline_penalty()) - 0.8) < 1e-9,
      "DiscMod composes from the same facts (0.8)")
# 3.6 THE DOCK IS REAL (Sep 27): with the extra present and weight
# active, the penalty MUST grow by exactly the dock - the composition
# pin that keeps the hermetic zero above from hiding the feature.
_ml_fix.discipline_penalty_extra = lambda: 0.5
import carve_out as _co_fix
_CO_PC_REAL = _co_fix.penalty_context
_co_fix.penalty_context = lambda when=None: (1.0, True)
try:
    check(3.6, abs(pg.discipline_penalty() - 2.5) < 1e-9,
          "the RCL/SAL dock composes: score 80 (2.0) + meta extra 0.5 "
          "(weight 1.0, active) = 2.5 exactly")
finally:
    _co_fix.penalty_context = _CO_PC_REAL
    _ml_fix.discipline_penalty_extra = lambda: 0.0   # back to the hermetic zero
# 3.6b-e THE GIVEBACK DOMINANCE DOCK (user ask, Oct 5): a day whose
#      biggest leave was money REACHED and handed back docks
#      tomorrow's guard even when the score's other components dilute
#      the sting. FLAT by design — no context weighting, which would
#      re-introduce the very dilution this dock defeats. The tier
#      tighten trigger is the floor (the fixtures sit outside every
#      tier: 50 clears the 10k 20.0; 3.0 clears nothing).
pg._daily_facts = lambda when=None: {
    "score": 80.0, "total_left": 60.0, "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
check("3.6b", abs(pg.discipline_penalty() - 4.0) < 1e-9,
      "giveback-dominant docks +2.0 (score 80: 2.0 + 2.0 = 4.0 — "
      "the dilution-proof sting)")
check("3.6c", abs(pg.disc_mod_from_penalty(pg.discipline_penalty()) - 0.6) < 1e-9,
      "the dock TIGHTENS tomorrow's guard (DiscMod 0.8 -> 0.6)")
pg._daily_facts = lambda when=None: {
    "score": 80.0, "total_left": 60.0, "daily_pace": 60.0,
    "usd_left": {"missed": 50.0, "giveback": 10.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
check("3.6d", abs(pg.discipline_penalty() - 2.0) < 1e-9,
      "a MISSED-dominant day docks nothing (the dock is the "
      "giveback's own channel, not a generic left-on-table tax)")
pg._daily_facts = lambda when=None: {
    "score": 80.0, "total_left": 3.0, "daily_pace": 60.0,
    "usd_left": {"missed": 0.0, "giveback": 3.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
check("3.6e", abs(pg.discipline_penalty() - 2.0) < 1e-9,
      "dust giveback (dominant, under the tighten trigger) docks "
      "nothing (the floor)")
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 30.0,
                                     "daily_pace": 60.0}
# ── 3.11a-e THE STAND-DOWN (user ask, Oct 5: the guard cannot be pulled
#      both ways at once): on a giveback-dominant day the dock tightens
#      DiscMod while MLT_Corr — reading the SAME total_left — would
#      loosen (1 + MLT) with the very same dollars. The reconciliation:
#      mlt_corr STANDS DOWN on the dock's exact days (the shared
#      _giveback_dominant_usd rule — the two consumers cannot drift).
#      One day, one exit verdict. Today's live ledger made the OPPOSITE
#      case (burial-dominant: dock silent, MLT loose — one voice by the
#      luck of the mix, not by design).
# (the live regime's adaptive goal would bend the pace — neutral it)
import carve_out as _co11
_co11_gb = _co11.goal_bounds
_co11_gc = _co11.goal_context
_co11.goal_bounds = lambda *a, **k: (0.0, 0.0)
_co11.goal_context = lambda when=None: (1.0, False)
pg._daily_facts = lambda when=None: {
    "score": 80.0, "total_left": 60.0, "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
check("3.11a", pg.mlt_corr() is None,
      "the giveback-dominant day STANDS THE MLT DOWN (the dock's own "
      "dollars cannot loosen here too)")
check("3.11b", abs(pg.discipline_penalty() - 4.0) < 1e-9
      and pg.mlt_corr() is None,
      "the dock tightens and the MLT yields on the SAME day — the two "
      "consumers act as one channel (the shared rule)")
pg._daily_facts = lambda when=None: {
    "score": 80.0, "total_left": 60.0, "daily_pace": 60.0,
    "usd_left": {"missed": 50.0, "giveback": 10.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
check("3.11c", pg.mlt_corr() == 1.0,
      "a MISSED-dominant day keeps the learning loop live (60/60 = "
      "+1.0 loosen — the leave story the giveback does not own)")
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 30.0,
                                     "daily_pace": 60.0}
check("3.11d", abs(pg.mlt_corr() - 0.5) < 1e-9,
      "no component map -> the MLT reads as before (fail-soft, the "
      "legacy rows)")
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 0.0,
                                     "daily_pace": 60.0,
                                     "usd_left": {"missed": 0.0,
                                                  "giveback": 0.0,
                                                  "missed_exit": 0.0,
                                                  "early_exit": 0.0,
                                                  "system_burial": 0.0}}
check("3.11e", pg.mlt_corr() == 0.0,
      "a clean day reads zero (the neutral the composite multiplies)")
# 3.12 THE FUNNEL'S OWN LEAVE IS NOT THE GUARD'S TO LOOSEN FOR (user
#      ask, Oct 6 - the audit's named residual): the MLT numerator read
#      the day's WHOLE total_left, so the gates' own burial leave -
#      money no exit ever touched, which no exit tuning recovers -
#      loosened the exit guard. The numerator now reads the leave the
#      EXITS could have recovered (total minus the funnel's own
#      system_burial dollars, the component map present); a map-less
#      row keeps the legacy whole-leave read (fail-soft), and the
#      dock + stand-down keep the giveback's channel untouched.
pg._daily_facts = lambda when=None: {
    "score": 80.0, "total_left": 1756.56, "daily_pace": 240.0,
    "usd_left": {"missed": 0.0, "giveback": 0.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 1756.56}}
check("3.12a", pg.money_left_on_table() == 0.0,
      "a burial-only day's MLT numerator is ZERO - the funnel's leave "
      "never loosens the exit guard (Oct 5's exact shape)")
check("3.12b", pg.mlt_corr() == 0.0,
      "burial-only loosen is zero (the neutral term, no phantom loosen "
      "on money the exits never saw)")
pg._daily_facts = lambda when=None: {
    "score": 80.0, "total_left": 645.0, "daily_pace": 240.0,
    "usd_left": {"missed": 540.0, "giveback": 0.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 105.0}}
check("3.12c", pg.money_left_on_table() == 540.0
      and abs(pg.mlt_corr() - 2.25) < 1e-9,
      "a mixed day's numerator counts ONLY the exits-recoverable leave "
      "($645 - $105 burial = $540, 540/240 = 2.25)")
pg._daily_facts = lambda when=None: {
    "score": 80.0, "total_left": 605.0, "daily_pace": 240.0,
    "usd_left": {"missed": 5.0, "giveback": 0.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 700.0}}
check("3.12d", pg.mlt_corr() == 0.0,
      "burial beyond the whole total (stale/partial facts) clamps the "
      "numerator at zero - the guard never TIGHTENS on the funnel's "
      "own leave either")
# 3.13 THE CHANNEL VERDICT - the guard's own words (user ask, Oct 6):
#      one fact naming which channel answered today, in the spec's own
#      doctrine - "the biggest leave names the channel that answers."
#      A giveback-dominant day speaks the GIVEBACK'S verdict (the dock
#      tightens while the correction yields); otherwise the LEAVE'S
#      verdict answers through the exits-recoverable numerator (the
#      burial's dollars are the funnel's, never the guard's loosen).
pg._daily_facts = lambda when=None: {
    "score": 80.0, "total_left": 60.0, "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cv1 = pg.channel_verdict(res={"readable": True, "factor": 1.4})
check("3.13a", isinstance(_cv1, dict) and _cv1.get("channel") == "giveback"
      and "dock" in _cv1.get("verdict", "")
      and "yields" in _cv1.get("verdict", ""),
      f"the giveback-dominant day speaks THE GIVEBACKS VERDICT {_cv1}")
pg._daily_facts = lambda when=None: {
    "score": 63.2, "total_left": 1756.56, "daily_pace": 240.0,
    "usd_left": {"missed": 0.0, "giveback": 0.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 1756.56}}
_cv2 = pg.channel_verdict(res={"readable": True, "factor": 1.4})
check("3.13b", isinstance(_cv2, dict) and _cv2.get("channel") == "leave"
      and "funnel" in _cv2.get("verdict", "")
      and "loosened" not in _cv2.get("verdict", ""),
      f"the burial-only day speaks THE LEAVES VERDICT, funnel-honest {_cv2}")
pg._daily_facts = lambda when=None: {
    "score": 80.0, "total_left": 30.0, "daily_pace": 60.0,
    "usd_left": {"missed": 25.0, "giveback": 0.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cv3 = pg.channel_verdict(res={"readable": True, "factor": 1.4})
check("3.13c", isinstance(_cv3, dict) and _cv3.get("channel") == "leave"
      and "loosened the guard" in _cv3.get("verdict", "")
      and "$30.00" in _cv3.get("verdict", ""),
      f"an exits-recoverable leave speaks the leaves loosen {_cv3}")
# 3.13e-g THE SECOND OPINION'S MEDIUM (Oct 6): the verdict may only
#      claim the mechanism the guard actually felt - a score-less day
#      never docks (the dock composes inside the penalty), a capped
#      penalty swallows the dock, a missing pace means NO MLT
#      correction exists to loosen with. Honesty over vocabulary.
pg._daily_facts = lambda when=None: {"total_left": 60.0, "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
check("3.13e", pg.channel_verdict() is None,
      "a score-less giveback-dominant day stays SILENT - the dock never reached the guard")
pg._daily_facts = lambda when=None: {"score": 15.0, "total_left": 60.0,
    "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cvc = pg.channel_verdict(res={"readable": True, "factor": 1.4})
check("3.13f", isinstance(_cvc, dict) and "clamped" in _cvc.get("verdict", "")
      and "nothing tightened" not in _cvc.get("verdict", ""),
      f"a capped-penalty giveback day names the cap, not a dock {_cvc}")
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 30.0,
    "usd_left": {"missed": 25.0, "giveback": 0.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
check("3.13g", pg.channel_verdict() is None,
      "an exits-recoverable leave with NO pace stays silent - there is no goal to loosen against")
# 3.13h-i THE SECOND OPINION'S P2s (Oct 6): a loosen may only claim to
#      be FELT - a correction that rounds to zero holds neutral, and a
#      composite already at the guard's ceiling cannot loosen further
#      (the ceiling is per-pair: the stamp's own factor answers).
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 0.01,
    "daily_pace": 240.0,
    "usd_left": {"missed": 0.01, "giveback": 0.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cvh = pg.channel_verdict(res={"readable": True, "factor": 1.4})
check("3.13h", isinstance(_cvh, dict) and "NEUTRAL" in _cvh.get("verdict", "")
      and "loosened" not in _cvh.get("verdict", ""),
      f"a correction that rounds to zero holds NEUTRAL {_cvh}")
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 30.0,
    "daily_pace": 60.0,
    "usd_left": {"missed": 25.0, "giveback": 0.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cvi = pg.channel_verdict(res={"readable": True, "factor": 2.0})
check("3.13i", isinstance(_cvi, dict) and "ceiling" in _cvi.get("verdict", "")
      and "loosened the guard" not in _cvi.get("verdict", ""),
      f"a composite at the ceiling claims NO further loosen {_cvi}")
# 3.13j THE CARRIED FACTOR (the second opinion's medium): a carried
#      stamp means the composite was NOT recomputed today - no channel
#      was felt, whatever the components say. The verdict says so.
pg._daily_facts = lambda when=None: {"score": 55.0, "total_left": 60.0,
    "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cvj = pg.channel_verdict(res={"readable": True, "factor": 1.3,
                               "carried_from": "2026-10-05"})
check("3.13j", isinstance(_cvj, dict) and "carried" in _cvj.get("verdict", "")
      and "docked" not in _cvj.get("verdict", "")
      and "loosened the guard" not in _cvj.get("verdict", ""),
      f"a carried factor claims NO felt channel {_cvj}")
# 3.13k-m THE SECOND OPINION'S ROUND TWO: the ceiling is PER-PAIR (the
#      meta band's gf_max can sit below the global 2.0), the FLOOR can
#      swallow a dock's tighten exactly as the ceiling swallows a
#      loosen, and every verdict carries an honest FELT flag.
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 30.0,
    "daily_pace": 60.0,
    "usd_left": {"missed": 25.0, "giveback": 0.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cvk = pg.channel_verdict(res={"readable": True, "factor": 1.6, "gf_max": 1.6})
check("3.13k", isinstance(_cvk, dict) and "ceiling" in _cvk.get("verdict", "")
      and "loosened the guard" not in _cvk.get("verdict", ""),
      f"a factor at its PER-PAIR band ceiling claims no loosen {_cvk}")
pg._daily_facts = lambda when=None: {"score": 55.0, "total_left": 60.0,
    "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cvl = pg.channel_verdict(res={"readable": True, "factor": 0.5})
check("3.13l", isinstance(_cvl, dict) and "floor" in _cvl.get("verdict", "")
      and "was docked" not in _cvl.get("verdict", ""),
      f"a factor at the floor cannot be docked wider-tight {_cvl}")
_cvm = pg.channel_verdict(res={"readable": True, "factor": 1.4})
check("3.13m", isinstance(_cvm, dict) and _cvm.get("felt") is True
      and pg.channel_verdict(res={"readable": True, "factor": 1.4,
                                  "carried_from": "2026-10-05"}).get("felt") is False,
      "every verdict carries an honest FELT flag - a carried net is not one")
# 3.13n THE PER-PAIR FLOOR (the second opinion's mirror medium): a
#      band floor above the global 0.5 can spend the last of the
#      width - the dock's tighten is not felt there either.
pg._daily_facts = lambda when=None: {"score": 55.0, "total_left": 60.0,
    "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cvn = pg.channel_verdict(res={"readable": True, "factor": 0.7, "gf_min": 0.8})
check("3.13n", isinstance(_cvn, dict) and "floor" in _cvn.get("verdict", "")
      and "was docked" not in _cvn.get("verdict", ""),
      f"a factor at its PER-PAIR band floor claims no dock {_cvn}")
# 3.13o THE FIXED-RULES FALLBACK (the second opinion's medium): a
#      readable-False read means the guard stands on the committed
#      fixed rules - no factor was computed, so NOTHING was felt.
pg._daily_facts = lambda when=None: {"score": 55.0, "total_left": 60.0,
    "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
check("3.13o", pg.channel_verdict(
                   res={"readable": False, "factor": 1.0}) is None,
      "an unreadable factor read speaks NOTHING - the fixed rules felt no dock")
# 3.13p-s THE RAIL IS NOT A FACTOR FLOOR (the second opinion): the
#      decay rail bounds the decay MODIFIER - folding it into the
#      factor's floor codified a false 'not felt'. The binding floors
#      are the band's gf_min AND the global clamp (whichever is
#      higher); the leave branch answers to the floor like the dock.
pg._daily_facts = lambda when=None: {"score": 55.0, "total_left": 60.0,
    "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cvp = pg.channel_verdict(res={"readable": True, "factor": 0.55,
                               "decay_rail": 0.7})
check("3.13p", isinstance(_cvp, dict) and _cvp.get("felt") is True
      and "was docked" in _cvp.get("verdict", ""),
      f"the decay rail is NOT a factor floor - a dock above the clamp is felt {_cvp}")
pg._daily_facts = lambda when=None: {"score": 55.0, "total_left": 60.0,
    "daily_pace": 60.0,
    "usd_left": {"missed": 10.0, "giveback": 50.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cvr = pg.channel_verdict(res={"readable": True, "factor": 0.5, "gf_min": 0.4})
check("3.13r", isinstance(_cvr, dict) and _cvr.get("felt") is False
      and "floor" in _cvr.get("verdict", ""),
      f"the binding floor is the HIGHER of the band floor and the clamp {_cvr}")
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 30.0,
    "daily_pace": 60.0,
    "usd_left": {"missed": 25.0, "giveback": 0.0, "missed_exit": 0.0,
                 "early_exit": 0.0, "system_burial": 0.0}}
_cvs = pg.channel_verdict(res={"readable": True, "factor": 0.5})
check("3.13s", isinstance(_cvs, dict) and _cvs.get("felt") is False
      and "loosened the guard" not in _cvs.get("verdict", "")
      and "floor" in _cvs.get("verdict", ""),
      f"a floor-pinned net claims NO loosen - the width cannot tell {_cvs}")
pg._daily_facts = lambda when=None: None

check("3.13d", pg.channel_verdict() is None,
      "an unreadable day is an honest silence - no channel verdict")
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 30.0,
                                     "daily_pace": 60.0}
_co11.goal_context = _co11_gc
_co11.goal_bounds = _co11_gb
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 30.0,
                                     "daily_pace": 60.0}
# THE ADAPTIVE GOAL (Sep 23): stubbed NEUTRAL for the raw pins above, then
# pinned scaling explicitly — the context multiplier folds into the pace
import carve_out as _co_pg
_gc_orig = _co_pg.goal_context
_gb_orig = _co_pg.goal_bounds
_co_pg.goal_bounds = lambda *a, **k: (0.0, 0.0)   # band neutral: the raw pins
                                                  # test the multiplier path,
                                                  # not the regime's band
_co_pg.goal_context = lambda when=None: (1.0, False)
check(3.2, pg.daily_goal_usd() == 60.0, "the pace reads from the facts")
check(3.3, abs(pg.mlt_corr() - 0.5) < 1e-9, "MLT_Corr = 30/60 = +0.5 (loosen)")
_co_pg.goal_context = lambda when=None: (1.2, True)
check(3.8, pg.daily_goal_usd() == 72.0,
      "the goal scales with the context (60 x 1.2 = 72)")
_co_pg.goal_context = lambda when=None: (1.0, False)
_co_pg.goal_bounds = lambda *a, **k: (0.0, 0.0)
check("3.8b", pg.daily_goal_usd() == 60.0,
      "a dark band restores the pace (no clamp applied)")
_co_pg.goal_context = lambda when=None: (1.4, True)
_co_pg.goal_bounds = lambda base, when=None, res=None: (round(base * 0.9, 2), round(base * 1.2, 2))
check("3.8c", abs(pg.daily_goal_usd() - 72.0) < 1e-9,
      "the pace clamps to the band ceiling (60x1.4=84 capped at 60x1.2=72)")
_co_pg.goal_context = lambda when=None: (1.1, True)
check("3.8d", abs(pg.daily_goal_usd() - 66.0) < 1e-9,
      "a pace inside the band passes through untouched (60x1.1=66)")
_co_pg.goal_context = _gc_orig
_co_pg.goal_bounds = _gb_orig
pg._daily_facts = lambda when=None: {"score": 100.0, "total_left": 0.0,
                                     "daily_pace": 0.0}
check(3.6, pg.mlt_corr() is None, "zero pace -> None (no divide-by-zero)")
pg._daily_facts = lambda when=None: None
check(3.7, pg.mlt_corr() is None and pg.discipline_penalty() is None
      and pg.money_left_on_table() is None,
      "unreadable facts -> every slow modifier None (honest)")

# ════════ 4. VolMod ════════
print("== 4. VolMod = CurrentVol / BaselineVol ==")
check(4.1, pg.vol_ratio("ZEC/USD") is None,
      "HERMETIC: no candle db in tmp -> None (neutral in product)")

# ── THE DIRECT WINDOW (Sep 23, user: "deepen the guard's direct candle
# window from 20 to 100"): a REAL sqlite fixture proves the floor moved
# WITH the window — 99 candles must answer None (a 20-floor would have
# answered here) and 100 must compute. The loud-tail ordering check is
# ATR-variant-proof: a louder last-15 block yields a strictly higher
# realized vol under Wilder, ewm, or rolling-mean smoothing alike.
import sqlite3 as _sq


def _candle_db(rows, path):
    # the REAL cache's shape: vol_ratio filters WHERE pair=?
    cc = _sq.connect(path)
    cc.execute("DROP TABLE IF EXISTS ohlcv")   # the fixture rebuilds per case
    cc.execute("CREATE TABLE ohlcv (pair TEXT, ts INTEGER, open REAL, high REAL, "
               "low REAL, close REAL, volume REAL)")
    cc.executemany("INSERT INTO ohlcv VALUES (?,?,?,?,?,?,?)",
                   [("ZEC/USD",) + r for r in rows])
    cc.commit()
    cc.close()


def _rows(n, loud_tail=0):
    # Fresh-hour timestamps (Dec 16): vol_ratio now refuses candles older
    # than VOL_MAX_AGE_MIN; the fixture must sit inside that window.
    ts0 = int(time.time()) - n * 300
    out = []
    for i in range(n):
        if loud_tail and i >= n - loud_tail:      # the loud block: +-1 range
            out.append((ts0 + i * 300, 100.0, 101.0, 99.0, 100.0, 10.0))
        else:                                     # the quiet body: zero range
            out.append((ts0 + i * 300, 100.0, 100.0, 100.0, 100.0, 10.0))
    return out


_keys = ["00-04", "04-08", "08-12", "12-16", "16-20", "20-24"]
(TMP / "rotation_thresholds.json").write_text(json.dumps(
    {"median": {"weekday": {k: {"std": 1.2} for k in _keys},
                "weekend": {k: {"std": 1.2} for k in _keys}}}), encoding="utf-8")
_db = TMP / "ohlcv_cache.db"
_candle_db(_rows(99), _db)
check(4.2, pg.vol_ratio("ZEC/USD") is None,
      "99 candles -> None: the floor moved WITH the window (a 20-floor "
      "would have answered here — this is the 20->100 pin)")
_candle_db(_rows(100), _db)
_quiet = pg.vol_ratio("ZEC/USD")
check(4.3, isinstance(_quiet, float) and _quiet >= 0.0,
      f"100 candles + a readable rotation cell -> a real ratio ({_quiet})")
_candle_db(_rows(100, loud_tail=15), _db)
_loud = pg.vol_ratio("ZEC/USD")
check(4.4, isinstance(_loud, float) and _loud > _quiet,
      f"a loud last-15 block prices STRICTLY higher than a quiet series "
      f"({_loud} > {_quiet}) — the current window's content drives the number")
_candle_db([(ts - 17 * 3600,) + tuple(rest) for ts, *rest in _rows(100)], _db)
check("4.4b 17-hour-old candles -> None (stale vol read fails closed)",
      pg.vol_ratio("ZEC/USD") is None,
      "the lone-wolf vol_mod cannot come from a 17h-old cache")
_candle_db(_rows(100), _db)   # fresh fixture restored for later sections
check(4.5, pg.VOL_WINDOW == 100 and "LIMIT ?" in (HERE / "profit_guard.py").read_text(encoding="utf-8")
      and "params=(pair, VOL_WINDOW)" in (HERE / "profit_guard.py").read_text(encoding="utf-8")
      and "LIMIT 20" not in (HERE / "profit_guard.py").read_text(encoding="utf-8"),
      "the window is the VOL_WINDOW dial (100), bound as a parameter — "
      "no LIMIT 20 literal survives to drift apart from the floor")
# 4.6 THE SAVE LOCK (Copilot's second [high] on 39079b5): the merge-
# save's read → guard → write → replace sequence is the one place a
# save-time guard's verdict can still be raced — a concurrent writer
# landing between the guard and the replace overwrites it. The whole
# body serializes under one process-wide lock: the heartbeat thread and
# the HTTP apply thread can no longer interleave inside _save (and the
# pid-suffixed tmp name stops being a same-process collision). The
# cross-process residual stays the standing merge-save contract.
_pg_src = (HERE / "profit_guard.py").read_text(encoding="utf-8")
check(4.6, "_SAVE_LOCK" in _pg_src
      and "with _SAVE_LOCK:" in _pg_src
      and "threading" in _pg_src,
      "the merge-save serializes read-guard-write under one process-wide "
      "lock — the save-time guard's verdict survives to the replace")
_db.unlink(missing_ok=True)
(TMP / "rotation_thresholds.json").unlink(missing_ok=True)

# ════════ 5. AssetMemory ════════
print("== 5. AssetMemory = asset run / fleet run ==")
pg._run_lengths = lambda: {"ZEC": 200.0, "ADA": 100.0, "__fleet__": 160.0}
check(5.1, abs(pg.asset_memory("ZEC/USD") - 1.25) < 1e-9,
      "ZEC runs 200 vs fleet 160 -> 1.25 (wider net)")
check(5.2, abs(pg.asset_memory("ADA/USD") - 0.625) < 1e-9,
      "ADA runs 100 vs fleet 160 -> 0.625 (tighter net)")
check(5.3, pg.asset_memory("NOPE/USD") == 1.0,
      "unknown asset -> 1.0 neutral (absence is not unreadability)")
pg._run_lengths = lambda: {}
check(5.4, pg.asset_memory("ZEC/USD") is None, "no book at all -> None")

# ════════ 6. FundingMod ════════
print("== 6. FundingMod ==")
check(6.1, pg.funding_mod("NOPE/USD") == 1.0,
      "unknown/unavailable funding -> honest neutral 1.0")

# ════════ 7. DecayMod ════════
print("== 7. DecayMod = exp(-t/tau) ==")
w_fresh = {"added": datetime.now(_MST).isoformat()}
check(7.1, pg.decay_mod(w_fresh) == 1.0, "fresh position -> 1.0")
w_old = {"added": (datetime.now(_MST) - timedelta(minutes=90)).isoformat()}
check(7.2, pg.decay_mod(w_old) == 0.7, "90 min = one tau -> floored at 0.7")
w_mid = {"added": (datetime.now(_MST) - timedelta(minutes=30)).isoformat()}
check(7.3, abs(pg.decay_mod(w_mid) - math.exp(-1 / 3)) < 0.01,
      "30 min -> e^(-1/3) ~ 0.717 (continuous decay)")
check(7.4, pg.decay_mod({"added": "2026-09-22T08:55:24"}) >= 0.7,
      "naive legacy stamp handled (no crash, floored)")
check(7.5, pg.decay_mod(None) == 1.0, "no row -> 1.0")
check(7.6, pg.decay_mod({"opened_ts": None, "added": w_fresh["added"]}) == 1.0,
      "opened_ts preferred, added is the fallback")

# ════════ 8. the composite + trailing rules ════════
print("== 8. GuardFactor composite ==")
pg._daily_facts = lambda when=None: {"score": 100.0, "total_left": 0.0,
                                     "daily_pace": 60.0}
pg.rotation_strength = lambda when=None: 5
pg.asset_memory = lambda p: 1.0
pg._run_lengths = lambda: {}
pg._FUNDING_CACHE.clear()
pg._FUNDING_CACHE["ZEC/USD"] = (1.0, time.time())
pg.ROOT = TMP
_reset()
_strong = pg.guard_factor("ZEC/USD", w_fresh)
check(8.1, abs(_strong["factor"] - 5.0 / 3.0) < 0.01 and _strong["readable"],
      "everything strong: env 5 -> term 1.67, all else neutral -> 1.67 "
      "(>1.2: let it run, unclamped)")
pg._daily_facts = lambda when=None: {"score": 0.0, "total_left": 0.0,
                                     "daily_pace": 60.0}
_reset()
_weak0 = pg.guard_factor("ZEC/USD", w_fresh)
check(8.2, _weak0["factor"] == 0.5 and _weak0["readable"],
      "discipline 0: DiscMod 0 -> clamped 0.5 (tighten hard)")
pg._daily_facts = lambda when=None: {"score": 80.0, "total_left": 30.0,
                                     "daily_pace": 60.0}
pg.rotation_strength = lambda when=None: 1
bs._fleet_tide = lambda max_age_s=300: (20.0, "OUT")
_reset()
_mixed = pg.guard_factor("ZEC/USD", w_fresh)
check(8.3, _mixed["factor"] == 0.5,
      "weak env 0.6 -> term 0.2, x disc 0.8 x (1+0.5) = 0.24 -> clamped "
      "0.5 (<0.9: tighten hard, the clamp floor holds)")
check(8.4, abs(pg.lockin_pct(_mixed) * _mixed["factor"] - 1.0) < 0.01,
      "the binding holds: LockInPct * GF = BaseLockIn (armed cap = goal*ARM*GF)")
check(8.5, abs(pg.trail_pct(3.0, _mixed) - 3.0 * 0.5) < 0.01,
      "TrailPct = BaseTrailPct * GF (0.5 -> 1.5%: the running trail scales)")
pg.rotation_strength = _ORIG_RS      # the real fn — nothresholds ROOT -> None
pg._daily_facts = lambda when=None: None
bs._fleet_tide = lambda max_age_s=300: (_ for _ in ()).throw(RuntimeError("dead"))
pg.ROOT = HERE / "_pgtmp_nothresholds"
pg._FUNDING_CACHE["ZEC/USD"] = (1.0, time.time())
_reset()
_dead = pg.guard_factor("ZEC/USD", w_fresh)
check(8.6, _dead["readable"] is False and _dead["factor"] == 1.0,
      "loop halves dead, nothing stored -> readable False, neutral 1.0 "
      "(the committed fixed rules stand)")
check(8.7, pg.trail_pct(3.0, _dead) is None and pg.lockin_pct(_dead) is None,
      "an unreadable factor yields NO trail/lock-in override")
for f in (pg.ROOT / "profit_guard_state.json",):
    # the fixture goes where the module CURRENTLY resolves state — the
    # sandbox ROOT — never a hardcoded TMP (the old shape wrote the
    # fixture to TMP while ROOT pointed here; the pin passed only
    # while the live production state stayed stale). The stamp is
    # YESTERDAY against the real clock: the carry rule refuses a
    # factor older than 2 days, so a hardcoded date would time-bomb.
    _yest = (datetime.now(_MST) - timedelta(days=1)).date().isoformat()
    f.write_text(json.dumps({"adjusted_on": _yest, "factor": 1.3}),
                 encoding="utf-8")
_reset()
_carried = pg.guard_factor("ZEC/USD", w_fresh)
_sf = pg._state_file()
check(8.8, _carried["readable"] is True and _carried["factor"] == 1.3
      and _carried["carried_from"] == _yest,
      f"loop dead but yesterday's factor stored -> carried (readable, 1.3) "
      f"[got readable={_carried.get('readable')} factor={_carried.get('factor')} "
      f"from={_carried.get('carried_from')} want-from={_yest} "
      f"root={pg.ROOT} sf={_sf} sf-exists={_sf.exists()} "
      f"sf-body={_sf.read_text(encoding='utf-8')[:60] if _sf.exists() else ''}]")
# THE HERMETIC-REDIRECT PIN (Sep 24, the 8.8 lesson): a ROOT redirect
# must move the state file with it — the old import-time STATE_FILE
# binding kept probes on the LIVE production file (the metalayers
# latent-bomb class: green until the scanner stamped a fresh factor).
pg._ENV_CACHE.update(ts=0.0, v=None)
(HERE / "_pgtmp_nothresholds" / "profit_guard_state.json").unlink(missing_ok=True)
_herm = pg.guard_factor("ZEC/USD", w_fresh)
check(8.81, _herm["readable"] is False and _herm["factor"] == 1.0,
      "a fresh ROOT with no state file carries NOTHING — the redirect is "
      "hermetic (the live stamp cannot leak through)")

# ════════ 9. the daily self-adjustment loop ════════
print("== 9. step 10: the cooldown self-adjustment ==")
_ml_fix.discipline_penalty_extra = _ML_EXTRA_REAL   # LIVE probes read the real state
pg.ROOT = TMP
# the state-path contract's other half: an EXPLICIT pin still wins over
# the ROOT derivation (the LIVE probes' documented restore mechanism)
pg.STATE_FILE = TMP / "pinned_state.json"
pg._ENV_CACHE.update(ts=0.0, v=None)
_yest2 = (datetime.now(_MST) - timedelta(days=1)).date().isoformat()
(TMP / "pinned_state.json").write_text(
    json.dumps({"adjusted_on": _yest2, "factor": 1.3}), encoding="utf-8")
_pinned = pg.guard_factor("ZEC/USD", w_fresh)
check(9.0, _pinned.get("carried_from") == _yest2,
      "an explicit STATE_FILE pin wins over the ROOT derivation (the LIVE "
      "probes' contract)")
# leak-audit: ok — hand the module back to the ROOT-derived path
pg.STATE_FILE = None
pg._daily_facts = lambda when=None: {"score": 90.0, "total_left": 15.0,
                                     "daily_pace": 60.0}
pg.rotation_strength = lambda when=None: 4
bs._fleet_tide = lambda max_age_s=300: (78.0, "RISING")
_reset()
(TMP / "profit_guard_state.json").unlink(missing_ok=True)
# THE FROZEN COOLDOWN CLOCK (hermetic by contract): self_adjust takes an
# explicit `now`, so the drive freezes it — the stamp's date can never
# flip with time of day (the metalayers shadow-bomb class).
from datetime import datetime as _dt, timezone as _tz
_ADJ_NOW = _dt(2026, 9, 22, 21, 0, tzinfo=_tz.utc)
_adj = pg.self_adjust(now=_ADJ_NOW)
check(9.1, _adj is not None and (TMP / "profit_guard_state.json").exists(),
      "first call adjusts and stamps the state file")
_st = json.loads((TMP / "profit_guard_state.json").read_text(encoding="utf-8"))
check(9.2, _st.get("adjusted_on") == "2026-09-22",
      "the stamp is the frozen clock's MST date (once per day)")
check(9.3, isinstance(_st.get("factor"), (int, float)),
      "GuardFactor stored for tomorrow's learning")
check(9.4, pg.self_adjust(now=_ADJ_NOW) is None,
      "second call same day -> None (idempotent)")
# THE DEGENERATION PIN (the review's recurring major, closed RED-first):
# a FULL STALE snapshot passed to the merge-save degenerates it into a
# whole-file rewrite — every key the snapshot carries overwrites the
# file's CURRENT value. self_adjust owns exactly its daily row + the
# history series; a foreign writer's key that lands (or changes)
# between the read and the save must survive untouched.
(TMP / "profit_guard_state.json").write_text(json.dumps(
    {"self_adjust_parts": {"env": 0.98}}), encoding="utf-8")
_captured = {}
_real_save = pg._save
def _midflight_writer(st):
    _captured.update(st)
    cur = json.loads((TMP / "profit_guard_state.json")
                     .read_text(encoding="utf-8"))
    cur["self_adjust_parts"] = {"env": 1.02}   # a newer value lands
    (TMP / "profit_guard_state.json").write_text(
        json.dumps(cur), encoding="utf-8")     # mid-flight
    _real_save(st)
pg._save = _midflight_writer
try:
    _adjF = pg.self_adjust(now=_ADJ_NOW)
finally:
    pg._save = _real_save
_stF = json.loads((TMP / "profit_guard_state.json")
                  .read_text(encoding="utf-8"))
check("9.4b", _adjF is not None
      and _stF.get("self_adjust_parts") == {"env": 1.02}
      and _stF.get("adjusted_on") == "2026-09-22",
      "the adjustment rides ON TOP of the foreign writer's NEWER value "
      "(a stale full snapshot would have rewritten it to the old one)")
check("9.4c", set(_captured) <= {"adjusted_on", "factor", "parts",
                                  "ts", "history_len", "history"},
      "self_adjust saves OWNER KEYS ONLY — never a full stale snapshot "
      f"[saved: {sorted(_captured)}]")
# THE MLT STAND-DOWN NOTE (user ask, Oct 6): when the guard's bake
# stands the money-left correction down for a giveback-dominant day,
# the reconciliation lands IN THE LEDGER hindsight serves - a per-day
# rider row (status stood_down), checksum-bound to the day facts it
# names, visible in hindsight, not just in code.
import hashlib as _hl
_gb_facts = {"score": 55.0, "total_left": 300.0, "daily_pace": 60.0,
             "usd_left": {"missed": 10.0, "giveback": 300.0,
                          "missed_exit": 0.0, "early_exit": 0.0,
                          "system_burial": 0.0}}
pg._daily_facts = lambda when=None: dict(_gb_facts)
pg.rotation_strength = lambda when=None: 4
bs._fleet_tide = lambda max_age_s=300: (78.0, "RISING")
(TMP / "profit_guard_state.json").write_text(json.dumps(
    {"adjusted_on": "2026-09-21", "factor": 1.3}), encoding="utf-8")
_adjGB = pg.self_adjust(now=_ADJ_NOW)
_gb_st = json.loads((TMP / "profit_guard_state.json")
                    .read_text(encoding="utf-8"))
_gb_rows = [r for r in (_gb_st.get("auto_adjust_ledger") or [])
            if r.get("status") == "stood_down"]
_check_line = "300.00/300.00"
check("9.4d", _adjGB is not None and _adjGB.get("mlt_corr") is None
      and len(_gb_rows) == 1
      and _gb_rows[0].get("day") == "2026-09-22"
      and "giveback" in _gb_rows[0].get("reason", "")
      and str(_gb_rows[0].get("evidence", "")).startswith(
          "mlt_stood_down:"),
      "a giveback-dominant bake LEDGERS the stand-down (status "
      "stood_down, hindsight-visible)"
      f" [adj={_adjGB} rows={_gb_st.get('auto_adjust_ledger')}]")
check("9.4e", len(_gb_rows) == 1
      and _hl.sha256(_check_line.encode("utf-8")).hexdigest()[:16]
          == str(_gb_rows[0].get("evidence", "")).split(":")[-1],
      "the note is checksum-bound to the day facts it names - "
      "hindsight can re-derive it")
# a bake the stand-down never touched must ledger NO new note - the
# rider exists only when the channel actually yields (count holds)
_ok_st = json.loads((TMP / "profit_guard_state.json")
                    .read_text(encoding="utf-8"))
_ok_n = len([r for r in (_ok_st.get("auto_adjust_ledger") or [])
             if r.get("status") == "stood_down"])
_ok_st["adjusted_on"] = "2026-09-21"
pg._daily_facts = lambda when=None: {"score": 90.0, "total_left": 15.0,
                                     "daily_pace": 60.0}
(TMP / "profit_guard_state.json").write_text(json.dumps(_ok_st),
                                            encoding="utf-8")
pg.self_adjust(now=_ADJ_NOW)
_ok_st2 = json.loads((TMP / "profit_guard_state.json")
                     .read_text(encoding="utf-8"))
_ok_n2 = len([r for r in (_ok_st2.get("auto_adjust_ledger") or [])
              if r.get("status") == "stood_down"])
check("9.4f", _ok_n == 1 and _ok_n2 == 1,
      "a bake the stand-down never touched ledgers NO new note "
      f"[before={_ok_n} after={_ok_n2}]")
(TMP / "profit_guard_state.json").unlink(missing_ok=True)
pg._daily_facts = lambda when=None: None
pg.rotation_strength = _ORIG_RS      # real fn — the stub must not leak in
bs._fleet_tide = lambda max_age_s=300: (_ for _ in ()).throw(RuntimeError("dead"))
pg.ROOT = HERE / "_pgtmp_nothresholds"
_reset()
check(9.5, pg.self_adjust(now=_ADJ_NOW) is None
      and not (TMP / "profit_guard_state.json").exists(),
      "nothing readable -> no adjust, NO stamp (retries next cycle)")
(TMP / "profit_guard_state.json").write_text("garbage", encoding="utf-8")
check(9.6, pg.stored_factor() is None,
      "corrupted state reads as None (never crashes the caller)")
pg.ROOT = TMP
pg._daily_facts = lambda when=None: {"score": 90.0, "total_left": 15.0,
                                     "daily_pace": 60.0}
_reset()
_adj2 = pg.self_adjust(now=_ADJ_NOW)
check(9.7, _adj2 is not None,
      "corrupted state does not block a fresh adjustment (restart-proof)")

# ── 9b. THE GUARD-FACTOR HISTORY (Sep 27): each day's adjustment is
# preserved as an append-only, day-deduped, pruned `history` array in
# the same state file — the time series the Sep 27 studies had to
# bracket (_gf_sensitivity) is on the record going forward.
_st2 = json.loads((TMP / "profit_guard_state.json").read_text(encoding="utf-8"))
_hist2 = _st2.get("history")
check("9b.1", isinstance(_hist2, list) and len(_hist2) == 1,
      "the first adjustment appends exactly one history row")
check("9b.2", _hist2 and _hist2[0].get("day") == "2026-09-22"
      and isinstance(_hist2[0].get("factor"), (int, float))
      and isinstance(_hist2[0].get("parts"), dict),
      "the history row is day-keyed and carries factor + parts")
check("9b.3", _adj2.get("history_len") == 1,
      "the adjust summary reports the history length (log-visible)")
check("9b.4", pg.factor_history() == _hist2,
      "factor_history() reads back the preserved series (the studies' seam)")
# a second day appends; a same-day re-run replaces its own row
_DAY2 = _dt(2026, 9, 23, 21, 0, tzinfo=_tz.utc)
pg.self_adjust(now=_DAY2)
_hist3 = json.loads((TMP / "profit_guard_state.json").read_text(
    encoding="utf-8")).get("history")
check("9b.5", isinstance(_hist3, list) and len(_hist3) == 2
      and [h.get("day") for h in _hist3] == ["2026-09-22", "2026-09-23"],
      "a second day APPENDS (the series grows, sorted by day)")
pg.self_adjust(now=_DAY2)
_hist4 = json.loads((TMP / "profit_guard_state.json").read_text(
    encoding="utf-8")).get("history")
check("9b.6", isinstance(_hist4, list) and len(_hist4) == 2,
      "a same-day re-run REPLACES its row (no stacking)")
# pruning: HISTORY_KEEP bounds the array
pg.HISTORY_KEEP = 2
_DAY3 = _dt(2026, 9, 24, 21, 0, tzinfo=_tz.utc)
pg.self_adjust(now=_DAY3)
_hist5 = json.loads((TMP / "profit_guard_state.json").read_text(
    encoding="utf-8")).get("history")
check("9b.7", isinstance(_hist5, list) and len(_hist5) == 2
      and _hist5[0].get("day") == "2026-09-23",
      "pruning keeps the newest HISTORY_KEEP rows (oldest dropped)")
pg.HISTORY_KEEP = 400
# a malformed history degrades, never blocks the day's adjust
(TMP / "profit_guard_state.json").write_text(
    json.dumps({"adjusted_on": "2026-09-01", "history": "garbage"}),
    encoding="utf-8")
_DAY4 = _dt(2026, 9, 25, 21, 0, tzinfo=_tz.utc)
_adj4 = pg.self_adjust(now=_DAY4)
_hist6 = json.loads((TMP / "profit_guard_state.json").read_text(
    encoding="utf-8")).get("history")
check("9b.8", _adj4 is not None and isinstance(_hist6, list)
      and len(_hist6) == 1 and _hist6[0].get("day") == "2026-09-25",
      "a garbage history degrades to a fresh series (never blocks the day)")

# ════════ 10. wiring census + LIVE probes ════════
print("== 10. wiring census + LIVE probes on the real book ==")
SRC = (HERE / "background_scanner.py").read_text(encoding="utf-8")
check(10.1, "import profit_guard as _pg" in SRC and "_pg.guard_factor(pair, w)" in SRC,
      "the exit watch computes the guard factor per position")
check(10.2, "ADAPTIVE GUARD" in SRC and "_pg.explain(" in SRC,
      "the fired GET OUT explains the factor in plain words")
check(10.3, "import profit_guard as _pgv" in SRC,
      "her voice computes the SAME stop the exit enforces (parity)")
check(10.4, "import profit_guard as _pgc" in SRC and "_pgc.self_adjust(now)" in SRC,
      "the 20:00 cooldown gate runs the daily self-adjustment")
check(10.5, '"opened_ts": _now_mst().isoformat()' in SRC,
      "auto-track rows carry opened_ts (the decay's clock)")
# scrub every stub and re-import REAL modules — the live probes must read
# the real book, not the section-1/8/9 stubs (the contamination the era
# drive taught us to check for)
pg.ROOT = _REAL_ROOT    # leak-audit: ok — the deliberate hand-back at the LIVE-probe section
# (Sep 23, the gate's first staged run) the LIVE probes read the REAL book
# from the module ROOT — but under the commit gate this drive runs from its
# scratch with the repo only as PYTHONPATH's fallback, so ROOT-as-HERE
# finds no contest_trades.jsonl and 10.7 fails against a healthy book.
# Resolve the real repo from PYTHONPATH (the first existing entry that
# holds the trades ledger); in-repo runs resolve HERE and behave exactly
# as before.
_REPO_ROOT = _REAL_ROOT
for _pp in os.environ.get("PYTHONPATH", "").split(os.pathsep):
    # clock-audit: ok — LIVE-PROBE (existence-only walk for the real repo root; documented gate-scratch-safe) (clockbombs census 4)
    if _pp and (Path(_pp) / "contest_trades.jsonl").exists():
        _REPO_ROOT = Path(_pp)
        break
pg.ROOT = _REPO_ROOT
_RealState = _REPO_ROOT / "profit_guard_state.json"
_RealBytes = _RealState.read_bytes() if _RealState.exists() else None
# leak-audit: ok — the LIVE probe wants the REAL module state, and the
# tail restores it byte-exact (or scrubs what this run created)
pg.STATE_FILE = _RealState
sys.modules.pop("profit_guard", None)
sys.modules.pop("background_scanner", None)
pg_real = __import__("profit_guard")
__import__("background_scanner")          # the real seams for tide/rotation
# the re-import resolves ROOT to its own dir — under the gate that's the
# scratch again, so the fresh module is pointed at the real repo too
pg_real.ROOT = _REPO_ROOT
# leak-audit: ok — same _RealState as pg's LIVE swap above; the same
# tail restore (or scrub) covers pg_real's view of the file
pg_real.STATE_FILE = _RealState
# Keep the live probe deterministic on a slow funding endpoint and avoid a
# full-history discipline rescan from an unstaged module outside the gate scratch.
pg_real._FUNDING_CACHE["ZEC/USD"] = (pg_real.FUNDING_NEUTRAL_MULT, pg_real.time.time())
pg_real._daily_facts = lambda when=None: None
_lres = pg_real.guard_factor("ZEC/USD", {"added": "2026-09-22T08:55:24-06:00"})
check(10.6, isinstance(_lres.get("factor"), (int, float)),
      "LIVE: the real book yields a factor")
print(f"        (live factor {_lres['factor']} readable={_lres['readable']} "
      f"env={_lres['env']} mlt={_lres['mlt_corr']} decay={_lres['decay_mod']})")
_rl = pg_real._run_lengths()
check(10.7, _rl.get("__fleet__", 0) > 0,
      "LIVE: fleet run length computes from contest_trades.jsonl")
print(f"        (fleet avg run {_rl.get('__fleet__', 0):.0f} min, "
      f"{sum(1 for k in _rl if k != '__fleet__')} assets)")
_lres_h = pg_real.guard_factor("ZEC/USD", {"added": "2026-09-22T08:55:24-06:00"})
check(10.8, pg_real.explain(_lres_h, "ZEC") and len(pg_real.explain(_lres_h, "ZEC")) > 10,
      "LIVE: the explain line is hearable")
print(f"        ({pg_real.explain(_lres_h, 'ZEC')})")
# (CodeRabbit major) the probe must never clobber the machine's real
# guard state: byte-exact restore. The 10.9 check only scrubs when this
# run CREATED the file — a pre-existing state file is the scanner's.
if _RealBytes is not None:
    _RealState.write_bytes(_RealBytes)
    print("        (real guard state restored byte-exact)")
    check(10.9, _RealState.exists(),
          "LIVE: the real guard state survived the probe untouched")
elif _RealState.exists():
    _RealState.unlink()
    print("        (probe-created state scrubbed — tonight's one-shot unstamped)")
    check(10.9, not _RealState.exists(),
          "LIVE: the probe-created one-shot stamp was scrubbed")
else:
    check(10.9, True, "LIVE: no state file existed — nothing to protect")

RESULT = f"{len(PASSES)} passed, {len(FAILS)} failed"
print(RESULT)


def main():
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    sys.exit(main())
