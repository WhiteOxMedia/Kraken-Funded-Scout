"""Item 13: daily health check push rules (tested with a fake push, no phone)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import daily_health_check as d

FAILS = []


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name
          + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main():
    # Message wording rules.
    ok_doc = {"overall": "PASS", "date": "2026-12-21",
              "checked_at": "2026-12-21T08:05:00",
              "parts": [{"part": "process:scanner", "status": "PASS",
                         "detail": "alive"}]}
    msg = d.result_message(ok_doc)
    check("13.1 pass push says all good", "All good." in msg
          and "PASS" in msg and "FAIL" not in msg, msg)
    fail_doc = {"overall": "FAIL", "date": "2026-12-21",
                "checked_at": "2026-12-21T08:05:00",
                "parts": [
                    {"part": "process:scanner", "status": "PASS", "detail": "alive"},
                    {"part": "process:bot", "status": "FAIL",
                     "detail": "pid 4292 not alive"},
                    {"part": "paper_books", "status": "WARN",
                     "detail": "3 tallies found (expected 4)"}]}
    fmsg = d.result_message(fail_doc)
    check("13.2 fail push names the failed part",
          "FAIL" in fmsg and "process:bot" in fmsg and "not alive" in fmsg, fmsg)
    check("13.3 warnings ride in the same fail message",
          "WARN" in fmsg and "paper_books" in fmsg and "expected 4" in fmsg, fmsg)
    warn_doc = {"overall": "WARN", "date": "2026-12-21",
                "checked_at": "2026-12-21T08:05:00",
                "parts": [{"part": "paper_books", "status": "WARN",
                           "detail": "3 tallies found"}]}
    wmsg = d.result_message(warn_doc)
    check("13.4 warn-only result rides in one message with the warning",
          "WARN" in wmsg and "paper_books" in wmsg, wmsg)

    # Real push path + once/day guard, using a fake push function (no phone).
    tmp = Path(tempfile.mkdtemp(prefix="health_push_test_"))
    result = tmp / "daily_health_check.json"
    state = tmp / "daily_health_check_state.json"
    sent = []
    saved_parts = d.build_parts
    d.build_parts = lambda **kw: [{"part": "process:scanner",
                                   "group": "process", "status": "PASS",
                                   "detail": "alive"}]
    try:
        def fake_push(text, prio, topic_override, record_file):
            sent.append({"text": text, "prio": prio})
            return {"ok": True, "sent": True}
        doc1 = d.run_once(result_path=result, state_path=state,
                          push_fn=fake_push)
        disk = json.loads(result.read_text(encoding="utf-8"))
        st = json.loads(state.read_text(encoding="utf-8"))
        check("13.5 run_once actually sends a push and records sent:true",
              len(sent) == 1 and doc1["sent"] is True
              and disk["sent"] is True
              and disk["push"].get("sent") is True
              and "All good." in sent[0]["text"], (doc1, sent))
        check("13.6 pass push uses default priority",
              sent[0]["prio"] == "default", sent[0]["prio"])
        check("13.7 once-a-day state is stored after the push",
              st.get("last_push_sent") is True
              and bool(st.get("last_push_date")), st)
        doc2 = d.run_once(result_path=result, state_path=state,
                          push_fn=fake_push)
        check("13.8 second run same day skips (one push a day)",
              len(sent) == 1 and doc2["sent"] is False
              and doc2["push"].get("skipped") == "already_pushed_today", doc2)
        # Next day sends again.
        st["last_push_date"] = "2020-01-01"
        state.write_text(json.dumps(st), encoding="utf-8")
        doc3 = d.run_once(result_path=result, state_path=state,
                          push_fn=fake_push)
        check("13.9 next day sends another push",
              len(sent) == 2 and doc3["sent"] is True, len(sent))
        # Fail path uses high priority and names the failed part.
        d.build_parts = lambda **kw: [{"part": "process:bot", "group": "process",
                                       "status": "FAIL", "detail": "not alive"}]
        st["last_push_date"] = "2020-01-01"
        state.write_text(json.dumps(st), encoding="utf-8")
        sent.clear()
        doc4 = d.run_once(result_path=result, state_path=state,
                          push_fn=fake_push)
        check("13.10 fail push is high priority and names the failed part",
              len(sent) == 1 and sent[0]["prio"] == "high"
              and "process:bot" in sent[0]["text"]
              and doc4["sent"] is True and doc4["overall"] == "FAIL",
              (sent, doc4.get("overall")))
    finally:
        d.build_parts = saved_parts

    src = (BASE / "daily_health_check.py").read_text(encoding="utf-8")
    check("13.11 default push uses the Scout Pro ntfy path",
          "bs._send_ntfy(" in src and 'title="Scout Pro"' in src
          and 'kind="health"' in src and 'mode="live"' in src)
    print(f"\nRESULT: {'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + str(FAILS)}")
    raise SystemExit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
