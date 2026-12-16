"""Focused checks for the Dec 15 console truth fixes.

Run: python test_freshnessfix.py
"""
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import freshness as F

PASS = FAIL = 0
lines = []


def check(name, ok, detail=""):
    global PASS, FAIL
    lines.append(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    if ok:
        PASS += 1
    else:
        FAIL += 1


now = time.time()
for name, limit in F.FILE_LIMITS.items():
    check(f"limit exists for {name}", limit > 0, limit)

# shared freshness: old file is stale, shows age + limit, never fresh
with tempfile.TemporaryDirectory() as td:
    p = Path(td) / "contest_account.json"
    old = {"updated_at": "2026-01-01T00:00:00+00:00", "current_balance": 1}
    p.write_text(json.dumps(old), encoding="utf-8")
    st = F.check_account(old, path=p, now=now)
    check("old account payload is STALE", st["stale"] and "STALE" in st["badge"]
          and "old" in st["badge"] and "limit" in st["badge"], st)
    from datetime import datetime
    fresh = {"updated_at": datetime.now().astimezone().isoformat()}
    st2 = F.check_account(fresh, path=p, now=now)
    check("fresh account payload passes", not st2["stale"], st2)
    check("value_or_stale hides stale numbers",
          "STALE" in F.value_or_stale("996.46", st), F.value_or_stale("996.46", st))

    side = Path(td) / "_tidebarweekly.json"
    side.write_text(json.dumps({"generated_ts": "2026-09-14T01:10:00+00:00"}),
                    encoding="utf-8")
    ts = F.check_tidebar({"generated_ts": "2026-09-14T01:10:00+00:00"},
                         path=side, now=now)
    check("25-93 day tide sidecar is STALE", ts["stale"] and ts["age_s"] > 86400, ts)

fg = F.check_flipgrade("2026-W37..2026-W38", now=now)
check("old flip-grade span is STALE", fg["stale"], fg)

with tempfile.TemporaryDirectory() as td:
    reg = Path(td) / "edge_registry.json"
    reg.write_text("{}", encoding="utf-8")
    os_old = time.time() - 30 * 86400
    import os
    os.utime(reg, (os_old, os_old))
    ed = F.check_edge(registry_path=reg, forward_path=reg, now=now)
    check("old edge registry is STALE", ed["stale"] and ed["registry"]["stale"], ed)

check("badges name REAL / DISPLAY ONLY / STALE",
      "REAL" in F.badge("real") and "DISPLAY ONLY" in F.badge("display")
      and "STALE" in F.badge("stale"))
check("page legend explains all three badges",
      "REAL" in F.legend_html() and "DISPLAY ONLY" in F.legend_html()
      and "STALE" in F.legend_html())

# source-level pins for the wrong-number fixes
app_src = Path("app.py").read_text(encoding="utf-8")
check("the failed payer-ratio plates are removed and recorded (tested 2026-12-16)",
      "_render_gate_quality" not in app_src
      and "_render_window_pay" not in app_src
      and "_gate_quality_weeks" not in app_src
      and "_window_pay_recent" not in app_src
      and "tested on 2026-12-16 and failed" in app_src
      and "0.257" in app_src and "0.04" in app_src and "$0.01" in app_src)
check("fee drag reads live constants",
      "fee_rt = FEE_RT_PCT" in app_src
      and "capture_floor = FILL_CAPTURE_FLOOR" in app_src)
check("capture claim no longer says alpha scales",
      "scales by this ratio, not the peak" not in app_src
      and "does not scale alpha by this ratio yet" in app_src)
check("peak timestamp is not truncated",
      "peak_ts', '')[:14]" not in app_src and "peak_ts', '')}" in app_src)
check("tier note no longer says every number scales",
      "Every number scales with the selected tier" not in app_src
      and "Tier-scaled: death line, buffer, pace, target" in app_src)
check("user-left fallback uses system_burial",
      "sys_left = sum(float(v or 0) for _k, v in _usd_left.items()" in app_src)
check("live floor reads background_scanner auto-tuned floor",
      "_bs_fl._worth_floor_frac()" in app_src and "(auto-tuned)" in app_src)
check("simulated verdicts are hidden from the chip",
      "no real decisions yet · " in app_src)
check("ON PACE uses overwatch reconcile daily_goal",
      "_og_p.reconcile(state=_acct)" in app_src
      and "_dg_p.get(\"green\")" in app_src)

# overwatch start-balance and watchdog alias
import overwatch_optimizer as O
check("overwatch reads start_balance via helper",
      "def _start_balance" in Path("overwatch_optimizer.py").read_text(encoding="utf-8"))
acct_state = json.loads(Path("contest_account.json").read_text(encoding="utf-8"))
rec = O.reconcile(state=acct_state)
check("reconcile numbers are real, not dashes",
      rec.get("ledger_net") is not None and rec.get("account_net") is not None
      and rec.get("rounding") is not None, rec)
check("account balance matches ledger residual",
      abs(float(rec.get("rounding") or 0) - (float(acct_state["current_balance"])
          - float(acct_state["contest_size"]) - float(rec.get("ledger_net") or 0))) < 0.011,
      (rec.get("rounding"), acct_state.get("current_balance")))
dg = rec.get("daily_goal") or {}
check("prior close is a balance, not -$4.01",
      float(dg.get("prior_close_balance") or 0) > 500,
      dg.get("prior_close_balance"))

import contest_watchdog as CW
with tempfile.TemporaryDirectory() as td:
    out = CW.report_win(start_balance=None, contest_size=1000.0,
                        contest_id="2026-12-01", final_balance=1120.0,
                        closes=[],
                        report_path=Path(td) / "reports.jsonl",
                        playbook_path=Path(td) / "playbook.json")
    check("report_win accepts contest_size alias on first win",
          isinstance(out, dict) and out.get("start_balance") == 1000.0
          and "persist_error" not in out, out)

print("\n".join(lines))
print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
