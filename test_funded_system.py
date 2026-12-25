"""Unit tests for the 2026-12-25 funded-paycheck system.

Covers:
  * fixed 0.97 * P funded floor (never ratcheted);
  * Policy B skip-1st-paycheck buffer math;
  * live market-regime classifier outputs and profile application;
  * Champion/Challenger promotion + rollback guardrails and audits;
  * funded ranking order and entry-fee math;
  * live wiring: phase push tags, tournament defensive sizing, paycheck record.

Run: python test_funded_system.py
"""
from __future__ import annotations

import json
import os
import pathlib
import tempfile

# Sandbox all state writes BEFORE importing modules that read env paths.
_TMP = pathlib.Path(tempfile.mkdtemp(prefix="funded_system_test_"))
os.environ["SCOUT_FUNDED_TOURNAMENT_DIR"] = str(_TMP / "tournament")
os.environ["SCOUT_CONTEST_ACCOUNT_FILE"] = str(_TMP / "contest_account.json")
os.environ["SCOUT_CONTEST_TRADES_FILE"] = str(_TMP / "contest_trades.jsonl")
os.environ["SCOUT_FUNDED_HISTORY_FILE"] = str(_TMP / "funded_paychecks.jsonl")
os.environ["SCOUT_REGIME_LOG"] = str(_TMP / "regime_log.jsonl")

import contest_account as ca
import funded_score as fs
import funded_tournament as ft
import market_regime as mr

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL += 1
        print("FAIL", name, detail)


print("== fixed 0.97 * P floor ==")
for p, floor in ((1000, 970.0), (10000, 9700.0),
                 (25000, 24250.0), (100000, 97000.0)):
    st = {"phase": "FUNDED", "principal": p, "tier": p}
    check(f"floor {p:g} = 0.97*P ({floor:.2f})",
          ca.funded_floor(st) == floor, ca.funded_floor(st))
check("floor ignores a stored/ratcheted funded_floor field",
      ca.funded_floor({"phase": "FUNDED", "principal": 10000,
                       "funded_floor": 50000.0}) == 9700.0)
check("win line = cycle baseline + 24% of P",
      ca.funded_win_line({"phase": "FUNDED", "principal": 1000,
                          "funded_cycle_start": 1000}) == 1240.0)
check("min post-payout balance = floor + 12% of P",
      ca.funded_min_post_payout_balance({"phase": "FUNDED",
                                         "principal": 1000}) == 1090.0)

print("== Policy B skip-1st-paycheck math ==")
p1 = ca.funded_payout_plan(1000, 1240, wins_completed=0, policy="B")
check("B 1st win skips paycheck: gross=0 net=0",
      p1["withdrawal_gross"] == 0.0 and p1["paycheck_net"] == 0.0
      and p1["skipped"], p1)
check("B 1st win leaves 1.24*P (27% cushion above 0.97*P floor)",
      p1["balance_after"] == 1240.0
      and p1["cushion_above_floor_usd"] == 270.0
      and abs(p1["buffer_pct_principal"] - 27.0) < 1e-6, p1)
p2 = ca.funded_payout_plan(1000, 1480, wins_completed=1, policy="B")
check("B 2nd win pays 12% gross / 9.6% net = $120/$96",
      p2["withdrawal_gross"] == 120.0 and p2["paycheck_net"] == 96.0
      and p2["balance_after"] == 1360.0, p2)
pcap = ca.funded_payout_plan(1000, 1110, wins_completed=1, policy="B")
check("B payout is capped at min post-payout buffer (floor + 12% P)",
      pcap["withdrawal_gross"] == 20.0 and pcap["balance_after"] == 1090.0
      and pcap["min_buffer_held"] and pcap["floor_held"], pcap)
pa = ca.funded_payout_plan(1000, 1240, wins_completed=0, policy="A")
check("Policy A pays on 1st win (gross $120, net $96)",
      pa["withdrawal_gross"] == 120.0 and pa["paycheck_net"] == 96.0
      and pa["balance_after"] == 1120.0, pa)

# Full settlement through the two-phase account engine.
ca.promote_to_funded(1000, policy="B")
st = ca.load_state()
check("promote_to_funded starts fresh at principal P",
      st["phase"] == "FUNDED" and st["current_balance"] == 1000.0
      and st["funded_floor"] == 970.0, st)
st["current_balance"] = 1240.0
st["contest_high"] = 1240.0
st2 = ca.settle_funded_win(st)
check("settle funded 1st win keeps floor 970 and skips payout",
      st2["funded_floor"] == 970.0 and st2["current_balance"] == 1240.0
      and st2["funded_wins"] == 1
      and st2["last_payout"]["paycheck_net"] == 0.0, st2.get("last_payout"))
st2["current_balance"] = 1480.0
st2["contest_high"] = 1480.0
st3 = ca.settle_funded_win(st2)
check("settle funded 2nd win pays $96 net and floor stays 970",
      st3["funded_floor"] == 970.0 and st3["current_balance"] == 1360.0
      and st3["funded_wins"] == 2
      and st3["last_payout"]["paycheck_net"] == 96.0, st3.get("last_payout"))
check("reanchor_after_win on FUNDED goes to fixed-floor settlement, not ratchet",
      ca.reanchor_after_win({**st, "current_balance": 1240.0,
                             "contest_high": 1240.0})["funded_floor"] == 970.0)

print("== recorded payout policy defaults ==")
check("Policy A is recorded default at all 4 tiers today",
      [ca.default_payout_policy(x) for x in (1000, 10000, 25000, 100000,
                                              "1k", "10k", "25k", "100k")]
      == ["A"] * 8)
check("engine config records default A and keeps Policy B",
      ca.FUNDED_PAYOUT_POLICY_CONFIG["default_by_tier"]
      == {"1k": "A", "10k": "A", "25k": "A", "100k": "A"}
      and ca.FUNDED_PAYOUT_POLICY_CONFIG["policy_b_retained"] is True
      and ca.FUNDED_PAYOUT_POLICY_CONFIG["tier_sample_status"]["100k"]
      == "INSUFFICIENT_SAMPLE", ca.FUNDED_PAYOUT_POLICY_CONFIG)
plan_default = ca.funded_payout_plan(1000, 1240, wins_completed=0)
check("funded_payout_plan defaults to Policy A (pays on 1st win)",
      plan_default["policy"] == "A"
      and plan_default["withdrawal_gross"] == 120.0
      and plan_default["balance_after"] == 1120.0, plan_default)
check("Policy B stays available and skips 1st paycheck",
      ca.funded_payout_plan(1000, 1240, wins_completed=0,
                            policy="B")["withdrawal_gross"] == 0.0)
st_a = ca.promote_to_funded(25000)
check("promote_to_funded records Policy A default on 25k",
      st_a["payout_policy"] == "A" and st_a["funded_floor"] == 24250.0, st_a)

print("== phase push tags ==")
check("contest push tag", ca.phase_push_label(
    {"phase": "CONTEST", "current_balance": 1000, "contest_high": 1000})
    == "CONTEST")
check("funded buffer-build push tag", ca.phase_push_label(
    {"phase": "FUNDED", "principal": 1000, "current_balance": 1100,
     "contest_high": 1100, "funded_cycle_start": 1000})
    == "FUNDED · BUFFER BUILD")
check("funded paycheck-ready push tag", ca.phase_push_label(
    {"phase": "FUNDED", "principal": 1000, "current_balance": 1250,
     "contest_high": 1250, "funded_cycle_start": 1000})
    == "FUNDED · PAYCHECK READY")
check("settlement wrote a paper-tournament paycheck record (live wiring)",
      any(r.get("event") == "paycheck" and r.get("net_paycheck_usd") == 96.0
          for r in ft.FundedTournament().records()),
      ft.FundedTournament().records()[-3:])

print("== regime classifier outputs ==")
up15 = [100.0 + i * 0.5 for i in range(120)]
up1h = [100.0 + i * 0.8 for i in range(120)]
down15 = [220.0 - i * 0.5 for i in range(120)]
down1h = [240.0 - i * 0.8 for i in range(120)]
flat = [100.0] * 120
check("TREND_UP: both EMAs up and breadth >= 0.50",
      mr.classify_regime(up15, up1h, breadth=0.75)["regime"] == "TREND_UP")
check("CHOP_RANGE: flat EMAs / mixed signal",
      mr.classify_regime(flat, flat, breadth=0.50)["regime"] == "CHOP_RANGE")
check("HIGH_VOL: realized vol >= 85% overrides trend",
      mr.classify_regime(up15, up1h, breadth=0.75,
                         vol_pct=90.0)["regime"] == "HIGH_VOL")
check("RISK_OFF: both EMAs down and breadth < 0.35",
      mr.classify_regime(down15, down1h, breadth=0.10)["regime"] == "RISK_OFF")
check("down trend with breadth 0.60 is not RISK_OFF",
      mr.classify_regime(down15, down1h, breadth=0.60)["regime"]
      == "CHOP_RANGE")
check("up trend with breadth 0.20 is not TREND_UP",
      mr.classify_regime(up15, up1h, breadth=0.20)["regime"]
      == "CHOP_RANGE")
prof_base = {"params": {"mv": 0.02}, "goal": 0.08, "stop": 0.04,
             "hold": 720, "family": "thrust"}
prof_up = mr.apply_regime_profile(prof_base, "TREND_UP", phase="FUNDED")
check("regime profile changes live decision fields (FUNDED slice 65%, hold)",
      prof_up["size_frac_override"] == 0.65
      and prof_up["hold"] == 720
      and abs(prof_up["params"]["mv"] - 0.02 * 0.85) < 1e-12
      and prof_up["regime"] == "TREND_UP", prof_up)
prof_chop = mr.apply_regime_profile(prof_base, "CHOP_RANGE", phase="CONTEST")
check("CHOP_RANGE tightens threshold, geometry and holding time",
      prof_chop["params"]["mv"] > prof_base["params"]["mv"]
      and prof_chop["goal"] < prof_base["goal"]
      and prof_chop["stop"] < prof_base["stop"]
      and prof_chop["hold"] == 240
      and prof_chop["size_frac_override"] == 0.25, prof_chop)
prof_ro = mr.apply_regime_profile(prof_base, "RISK_OFF", phase="FUNDED")
check("RISK_OFF sits out (slice 0, sit_out true)",
      prof_ro["size_frac_override"] == 0.0
      and prof_ro["regime_sit_out"] is True, prof_ro)

print("== funded ranking order + fees ==")
check("entry fees exact all 4 tiers",
      [fs.entry_fee_usd(x) for x in (1000, 10000, 25000, 100000)]
      == [20.0, 90.0, 250.0, 1000.0])
check("entry fees accept tier labels",
      [fs.entry_fee_usd(x) for x in ("1k", "10k", "25k", "100k")]
      == [20.0, 90.0, 250.0, 1000.0])
check("net-of-fee ROI exact on pass at all tiers",
      fs.net_of_fee_roi_pct(25000, 28000) == 11.0
      and fs.net_of_fee_roi_pct(100000, 112000) == 11.0
      and fs.net_of_fee_roi_pct(1000, 1120) == 10.0
      and fs.net_of_fee_roi_pct(10000, 11200) == 11.1)
base = {"contest_passes": 10, "lifetime_net_paychecks_usd": 500.0,
        "accounts_streak_ge2": 2, "longest_streak": 2,
        "floor_survival_rate": 0.90, "post_payout_buffer_pct_principal": 15.0}
c_pass = {"contest_passes": 0, "lifetime_net_paychecks_usd": 9999.0,
          "accounts_streak_ge2": 9, "longest_streak": 9,
          "floor_survival_rate": 1.0, "post_payout_buffer_pct_principal": 50.0}
c_net = {**base, "lifetime_net_paychecks_usd": 600.0,
         "accounts_streak_ge2": 0, "longest_streak": 1,
         "floor_survival_rate": 0.5, "post_payout_buffer_pct_principal": 0.0}
c_streak = {**base, "accounts_streak_ge2": 3}
c_long = {**base, "accounts_streak_ge2": 2, "longest_streak": 4}
c_floor = {**base, "floor_survival_rate": 0.95}
c_buf = {**base, "post_payout_buffer_pct_principal": 27.0}
order = sorted([c_pass, c_net, c_streak, c_long, c_floor, c_buf, base],
               key=fs.sort_key)
# Identical base/c_net? no: c_net has higher net; sorted ascending best first.
best_first = sorted([base, c_pass, c_net, c_streak, c_long, c_floor, c_buf],
                    key=fs.sort_key, reverse=False)
check("contest pass is prerequisite filter above everything",
      best_first.index(c_pass) > best_first.index(base))
check("more net paychecks beats streak/floor/buffer",
      fs.score_key(c_net) > fs.score_key(c_streak)
      and fs.score_key(c_net) > fs.score_key(base))
check("more 2+ streak accounts beats longer single streak",
      fs.score_key(c_streak) > fs.score_key(c_long))
check("longer streak breaks tie after streak accounts",
      fs.score_key(c_long) > fs.score_key(base))
check("higher floor survival beats buffer after streak ties",
      fs.score_key(c_floor) > fs.score_key(c_buf))
check("higher buffer breaks tie after floor survival",
      fs.score_key(c_buf) > fs.score_key(base))
check("ascending sort puts best first",
      best_first[0] is c_net, [fs.explain(x) for x in best_first[:3]])
policy_a = {"contest_passes": 10, "lifetime_net_paychecks_usd": 500.0,
            "accounts_streak_ge2": 2, "floor_survival_rate": 0.90}
policy_b_better = {"contest_passes": 10, "lifetime_net_paychecks_usd": 600.0,
                   "accounts_streak_ge2": 2, "floor_survival_rate": 0.90}
policy_b_less = {"contest_passes": 10, "lifetime_net_paychecks_usd": 400.0,
                 "accounts_streak_ge2": 3, "floor_survival_rate": 0.95}
check("policy choice: B default only when it beats A on chronological score",
      fs.choose_payout_policy(policy_a, policy_b_better) == "B"
      and fs.choose_payout_policy(policy_a, policy_b_less) == "A"
      and fs.choose_payout_policy(policy_a, dict(policy_a)) == "A")

print("== challenger paper path Policy B ==")
spec = {"id": "t1k_s50_TREND_UP", "tier": "1k", "principal": 1000.0,
        "slice_frac": 0.5, "regime": "TREND_UP"}
trades = [
    {"ts": "2026-12-22T00:00:00+00:00", "net_usd": 480.0},  # +$240 on half
    {"ts": "2026-12-23T00:00:00+00:00", "net_usd": 480.0},
]
rows = ft.paper_funded_path(trades, spec, policy="B")
wins = [r for r in rows if r.get("event") in ("funded_win", "paycheck")]
check("paper Policy B first funded win skips paycheck and holds 1.24P",
      len(wins) >= 1 and wins[0]["withdrawal_gross_usd"] == 0.0
      and wins[0]["balance_after"] == 1240.0, rows)
check("paper Policy B second win pays net $96 and keeps 27%+ buffer",
      len(wins) >= 2 and wins[1]["net_paycheck_usd"] == 96.0
      and wins[1]["balance_after"] == 1360.0
      and wins[1]["buffer_pct_principal"] == 39.0, wins[:2])
check("paper records carry regime and tier",
      all(r.get("regime") == "TREND_UP" and r.get("tier") == "1k"
          for r in rows))
check("paper entry fee $20 for 1k tier",
      rows[0]["entry_fee_usd"] == 20.0, rows[0])

print("== promotion guardrails ==")
champ = {"contest_passes": 25, "resolved_paths": 25, "days_observed": 10.0,
         "lifetime_net_paychecks_usd": 500.0, "floor_survival_rate": 0.90}
chal = {"contest_passes": 20, "resolved_paths": 20, "days_observed": 7.0,
        "lifetime_net_paychecks_usd": 700.0, "floor_survival_rate": 0.92}
g = ft.can_promote(champ, chal)
check("safe challenger promotes (mins met, more net, better floor)",
      g["promote"] is True, g)
for label, bad in (
    ("missing contest pass", {**chal, "contest_passes": 0}),
    ("too few resolved paths", {**chal, "resolved_paths": 19}),
    ("too few forward days", {**chal, "days_observed": 6.9}),
    ("not more net paychecks", {**chal,
                                "lifetime_net_paychecks_usd": 500.0}),
    ("worse floor survival", {**chal, "floor_survival_rate": 0.89}),
):
    gb = ft.can_promote(champ, bad)
    check(f"promotion blocked: {label}", gb["promote"] is False, gb)

for _tier in ("1k", "10k", "25k"):
    g_ok = ft.can_promote(champ, chal, tier=_tier)
    check(f"auto-promotion allowed on sample tier {_tier}",
          g_ok["promote"] is True and g_ok["tier_sample_status"] == "OK", g_ok)
g100 = ft.can_promote(champ, chal, tier="100k")
check("$100k tier auto-promotion blocked as INSUFFICIENT_SAMPLE",
      g100["promote"] is False
      and g100["tier_sample_status"] == "INSUFFICIENT_SAMPLE"
      and "INSUFFICIENT_SAMPLE" in g100["reason"]
      and "paper and shadow calibration only" in g100["reason"], g100)
g100_ok = ft.can_promote(champ, {**chal, "resolved_paths": 100}, tier="100k")
check("$100k sample guard releases at 100 resolved chronological starts",
      g100_ok["promote"] is True
      and g100_ok["tier_sample_status"] == "OK", g100_ok)
_specs_100 = [s for s in ft.challenger_specs() if s["tier"] == "100k"]
check("challenger grid flags all $100k specs paper/shadow only",
      len(_specs_100) == 12
      and all(s["sample_status"] == "INSUFFICIENT_SAMPLE"
              and s["paper_only"] is True
              and s["live_promotion"] == "BLOCKED_INSUFFICIENT_SAMPLE"
              for s in _specs_100), _specs_100[:1])
# Audit-log check: a good $100k challenger is refused with a clear reason.
t100 = ft.FundedTournament(_TMP / "tournament_100k_block")
t100.set_champion({"id": "old_champ", "metrics": champ})
t100.state["challengers"]["100k_cand"] = {
    "id": "100k_cand", "tier": "100k", "principal": 100000.0,
    "slice_frac": 0.45, "regime": "TREND_UP", "setting": {"goal": 0.08}}
t100.save()
recs100 = []
for i in range(20):
    aid = f"k100-{i}"
    recs100.append({"ts": f"2026-12-21T00:{i:02d}:00+00:00",
                    "candidate_id": "100k_cand", "funded_account_id": aid,
                    "tier": "100k", "principal": 100000.0,
                    "entry_fee_usd": 1000.0, "regime": "TREND_UP",
                    "event": "contest_pass", "contest_passed": True})
    recs100.append({"ts": f"2026-12-28T00:{i:02d}:00+00:00",
                    "candidate_id": "100k_cand", "funded_account_id": aid,
                    "tier": "100k", "principal": 100000.0,
                    "regime": "TREND_UP", "event": "paycheck",
                    "net_paycheck_usd": 9600.0,
                    "post_payout_buffer_pct_principal": 27.0})
t100.add_records(recs100)
res100 = t100.score_candidates(now="2026-12-29T00:00:00+00:00", promote=True)
check("good $100k challenger is not promoted",
      res100["promoted"] is None
      and t100.state["champion"]["id"] == "old_champ"
      and any(d["challenger_id"] == "100k_cand"
              and d["gate"]["tier_sample_status"] == "INSUFFICIENT_SAMPLE"
              for d in res100["decisions"]), res100.get("decisions"))
check("$100k refusal is written to audit JSON and Markdown with reason",
      any(e.get("action") == "promotion_blocked"
          and e.get("sample_status") == "INSUFFICIENT_SAMPLE"
          and "INSUFFICIENT_SAMPLE" in str(e.get("reason"))
          and "100k_cand" in (e.get("blocked_challengers") or [])
          for e in json.loads(t100.audit_json.read_text()))
      and "promotion_blocked" in t100.audit_md.read_text()
      and "INSUFFICIENT_SAMPLE" in t100.audit_md.read_text(),
      t100.audit_md.read_text())

print("== rollback guardrails + audit ==")
normal = ft.check_guardrails(1000, 1000, high=1240, consecutive_losses=0)
normal = ft.check_guardrails(1000, 1000, high=1000, consecutive_losses=0)
check("normal balance does not trigger rollback", normal["rollback"] is False,
      normal)
check("drawdown >= 2% of P triggers rollback",
      ft.check_guardrails(1215, 1000, high=1240)["rollback"] is True)
check("consecutive losses >= 4 triggers rollback",
      ft.check_guardrails(1200, 1000, high=1200,
                          consecutive_losses=4)["rollback"] is True)
check("fixed floor breach triggers rollback",
      ft.check_guardrails(970, 1000, high=1000)["rollback"] is True)

tdir = _TMP / "tournament_gate"
t = ft.FundedTournament(tdir)
t.set_champion({"id": "old_champ", "setting": {"goal": 0.08},
                "metrics": champ})
t.state["challengers"]["new_champ"] = {
    "id": "new_champ", "tier": "1k", "principal": 1000.0,
    "slice_frac": 0.5, "regime": "TREND_UP", "setting": {"goal": 0.10}}
t.save()
# Write chronological forward paper records for new_champ meeting the gate.
recs = []
for i in range(20):
    aid = f"acct-{i}"
    recs.append({"ts": f"2026-12-21T00:{i:02d}:00+00:00",
                 "candidate_id": "new_champ", "funded_account_id": aid,
                 "tier": "1k", "principal": 1000.0, "entry_fee_usd": 20.0,
                 "regime": "TREND_UP", "event": "contest_pass",
                 "contest_passed": True})
    recs.append({"ts": f"2026-12-28T00:{i:02d}:00+00:00",
                 "candidate_id": "new_champ", "funded_account_id": aid,
                 "tier": "1k", "principal": 1000.0, "regime": "TREND_UP",
                 "event": "paycheck", "net_paycheck_usd": 96.0,
                 "post_payout_buffer_pct_principal": 27.0})
t.add_records(recs)
res = t.score_candidates(now="2026-12-29T00:00:00+00:00", promote=True)
check("challenger auto-promoted to Champion on forward records",
      res["promoted"] == "new_champ"
      and t.state["champion"]["id"] == "new_champ", res)
check("promotion written to JSON audit log",
      any(e.get("action") == "promote"
          and e.get("champion_id") == "new_champ"
          for e in json.loads(t.audit_json.read_text())))
check("promotion written to Markdown audit log",
      t.audit_md.exists() and "new_champ" in t.audit_md.read_text())
rb = t.rollback_check(balance=1210, principal=1000, high=1240,
                      now="2026-12-30T00:00:00+00:00")
check("new Champion rollback restores prior Champion setting",
      rb["rolled_back"] is True and rb["to"] == "old_champ"
      and t.state["champion"]["id"] == "old_champ", rb)
check("rollback written to JSON and Markdown audit logs",
      any(e.get("action") == "rollback" for e in
          json.loads(t.audit_json.read_text()))
      and "rollback" in t.audit_md.read_text())
# No prior Champion -> defensive sizing, wired to live size decision.
tdir2 = _TMP / "tournament_defensive"
t2 = ft.FundedTournament(tdir2)
t2.set_champion({"id": "fresh_champ", "setting": {"goal": 0.08},
                 "metrics": champ})
rb2 = t2.rollback_check(balance=1210, principal=1000, high=1240)
check("rollback with no prior Champion enables defensive sizing 0.5",
      rb2["rolled_back"] and rb2["defensive"] and t2.state["defensive"]
      and ft.live_size_multiplier(tdir2) == 0.5, rb2)
# racer_live uses the tournament defensive multiplier in actual sizing.
import sys
for _p in (str(pathlib.Path.cwd() / "scout" / "engine"),
           str(pathlib.Path.cwd() / "scout")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import racer_live as rl
setting = {"stop": 0.05, "risk_mode": "percent", "risk_value": 0.05,
           "size_frac_override": 1.0}
tier = {"slot_usd": 1000.0, "start": 1000.0}
_, notional_normal, _ = rl._risk_values(setting, tier, 1000.0)
os.environ["SCOUT_FUNDED_TOURNAMENT_DIR"] = str(tdir2)
# live_size_multiplier() with no arg uses the imported DEFAULT_STATE_DIR;
# pass explicit check via monkeypatched default path by writing into it too.
_DEF_DIR = pathlib.Path(ft.DEFAULT_STATE_DIR)
if _DEF_DIR != tdir2:
    _DEF_DIR.mkdir(parents=True, exist_ok=True)
    (_DEF_DIR / "state.json").write_text(
        (tdir2 / "state.json").read_text(encoding="utf-8"), encoding="utf-8")
_, notional_def, _ = rl._risk_values(setting, tier, 1000.0)
check("racer_live new-position sizing halves under defensive state",
      notional_normal > 0
      and abs(notional_def - notional_normal * 0.5) < 1e-6,
      (notional_normal, notional_def))
# restore default tournament state to non-defensive for other tests
try:
    (_DEF_DIR / "state.json").write_text(
        json.dumps({"defensive": False, "defensive_size_mult": 0.5}),
        encoding="utf-8")
except Exception:
    pass

print("== holdout fresh status ==")
h1 = ft.holdout_status(now="2026-12-25T12:00:00+00:00")
h2 = ft.holdout_status(now="2027-01-21T00:00:00+00:00")
check("holdout status 4 / 31 days · NOT READY on Dec 25",
      h1["label"] == "4 / 31 days · NOT READY" and h1["ready"] is False, h1)
check("holdout status 31 / 31 days · READY on Jan 21",
      h2["label"] == "31 / 31 days · READY" and h2["ready"] is True, h2)

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
