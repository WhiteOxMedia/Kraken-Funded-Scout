"""Test the BUY NOW / SELL NOW-only phone push filter (Aug 30)."""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

# Tests never write the live runtime files. Every runtime store is redirected
# to a private temp folder before background_scanner is imported.
_TEST_RUNTIME = tempfile.TemporaryDirectory(prefix="scout_pushfilter_")
_TD = Path(_TEST_RUNTIME.name)
os.environ["SCOUT_RUNTIME_DIR"] = str(_TD)
os.environ["SCOUT_PUSH_RESULTS_FILE"] = str(_TD / "push_results.test.jsonl")
os.environ["SCOUT_PUSH_SENT_FILE"] = str(_TD / "push_sent.test.json")
os.environ["SCOUT_TRADE_OPEN_FILE"] = str(_TD / "trade_ids.test.json")
os.environ["SCOUT_NOTICES_FILE"] = str(_TD / "scout_notices.test.jsonl")
os.environ["SCOUT_POPUPS_FILE"] = str(_TD / "popups.test.jsonl")
os.environ["SCOUT_PUSH_CANARY_JSON"] = str(_TD / "push_canary.test.json")
os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(_TD / "scout_trade_ledger.test.jsonl")
_contest_src = Path(__file__).parent / "contest_account.json"
if _contest_src.exists():
    shutil.copy2(_contest_src, _TD / "contest_account.json")
else:
    (_TD / "contest_account.json").write_text(
        json.dumps({"tier": 1000, "contest_size": 1000, "current_balance": 1000,
                    "contest_id": "test-contest"}), encoding="utf-8")
os.environ["SCOUT_CONTEST_ACCOUNT_FILE"] = str(_TD / "contest_account.json")
os.environ["SCOUT_CONTEST_TRADES_FILE"] = str(_TD / "contest_trades.test.jsonl")

PASS, FAIL = 0, 0
lines = []


def check(name, ok, detail=""):
    global PASS, FAIL
    lines.append(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    if ok:
        PASS += 1
    else:
        FAIL += 1


import background_scanner as bs

sent = []
orig_request = None


def fake_urlopen(req, timeout=None):
    sent.append(req)
    class _R:
        # A refused HTTP code keeps the retry-path assertions below exercising
        # the real failure branch; the filter tests only inspect what went on
        # the wire, never a successful delivery receipt.
        status = 500
        def read(self):
            return b'{"id":"test"}'
        def __enter__(self):
            return self
        def __exit__(self, *exc):
            return False
    return _R()


import urllib.request
import scratch_space   # scratch policy: nothing volatile lands in the repo root
urllib.request.urlopen = fake_urlopen

# pretend we have a topic
bs._push_topic = lambda: "test-topic"
# THE CHARTER LEG IS ANOTHER URLLIB CONSUMER (Sep 29): _charter_push's
# route posts its own JSON through urllib.request.urlopen, which the
# fake below would capture and double every count — environment-
# dependently (the pool route only HTTPs when reachable). The filter
# is this suite's subject and the charter emission mechanics have
# their own drive (test_charter_signal_push); neutralize the leg here
# so the counts measure the ntfy wire and the retry queue only.
bs._charter_push = lambda event: True
# The one-push-per-trade gate has its own suite; bypass it here so repeated
# sample texts in this filter matrix are not muted as same-trade duplicates
# and so this test never claims live trade keys.
bs._claim_trade_push = lambda key: True

def sent_texts():
    out = []
    for r in sent:
        out.append(r.data.decode("utf-8"))
    return out


# 1. BUY lines push (HIGH)
sent.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("Buy SOL! 92 percent sure! The twenty comes in 45 minutes!")
t = sent_texts()
check("buy line pushes", len(t) == 1, t)
check("buy priority high", sent[0].headers.get("Priority") == "high" if sent else False)

# 2. GET OUT pushes (URGENT)
sent.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("Get out now! Sell SOL! It gave back too much from the top!")
t = sent_texts()
check("get out pushes urgent", len(t) == 1 and sent[0].headers.get("Priority") == "urgent", t)

# 3. TAKE IT does NOT push (user rule, Aug 31: ".ntfy doesn't need the
# 'take it' alerts. Just 'buy now' and 'Get out now'" — the take-profit
# nudges repeat every minute during a run and spam the phone)
sent.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("Take it! ARB! Plus 20 dollars!")
check("take it NOT pushed (Aug 31 rule)", len(sent) == 0, sent_texts())
sent.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("Take it! 120 dollars up!")
check("take it (dollar form) NOT pushed", len(sent) == 0)

# 4. routine position update does NOT push
sent.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("ARB, plus 19 dollars, about 40 minutes left, stay close")
check("routine update NOT pushed", len(sent) == 0)

# 5. tide warning does NOT push
sent.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("Warning! The tide is going out! All ships sink together!")
check("tide warning NOT pushed", len(sent) == 0)

# 6. trade done does NOT push
sent.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("Trade done! Let's find the next one!")
check("trade done NOT pushed", len(sent) == 0)

import time as _time

# 7. BUY retries: the in-doubt queue carries BOTH call classes now
# (Sep 29: a missed BUY is the missed entry — the one call the desk
# can least afford to never hear). One second attempt ~60s later,
# armed whether or not ntfy accepted attempt 1.
# The charter leg is off here so the retry arms on the ntfy failure path.
bs._charter_push = lambda event: False
sent.clear()
bs._push_retry_q.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("Buy SOL! 91 percent sure! The recovery leg is on!")
check("a BUY arms exactly ONE retry in the queue",
      len(bs._push_retry_q) == 1, len(bs._push_retry_q))
_r = bs._push_retry_q[0]
check("the BUY retry rides ~60s out at HIGH priority (a second shot, "
      "not a second campaign)",
      59.0 <= _r["due"] - _r["why"] <= 61.0 and _r["prio"] == "high", _r)
sent.clear()
bs._push_retry_q.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("Get out now! Sell SOL! It gave back too much!")
check("a GET OUT still arms its retry at URGENT (the Sep 21 contract "
      "intact, one queue, both classes)",
      len(bs._push_retry_q) == 1 and bs._push_retry_q[0]["prio"] == "urgent")
# the processor fires a DUE retry through the same wire
sent.clear()
bs._push_retry_q.clear()
bs._push_retry_q.append({"text": "Buy SOL! 91 percent sure!", "prio": "high",
                         "due": 0.0, "why": 0.0})   # long overdue
bs._process_push_retries()
check("a due retry FIRES through the wire and drains the queue",
      len(sent) == 1 and len(bs._push_retry_q) == 0, (len(sent), sent_texts()))
check("the fired retry keeps the call's priority on the wire",
      sent and sent[0].headers.get("Priority") == "high")
# the 8-deep cap bounds a pathological burst
bs._push_retry_q.clear()
for _i in range(12):
    bs._push_retry_q.append({"text": f"x{_i}", "prio": "high",
                             "due": _time.time() + 3600.0, "why": _time.time()})
bs._process_push_retries()   # nothing due; the cap trims the armory
check("the queue cap holds at 8 (a burst can't grow the armory unbounded)",
      len(bs._push_retry_q) == 8, len(bs._push_retry_q))
bs._push_retry_q.clear()
bs._charter_push = lambda event: True

# 7. identical GET OUT repeats throttle to 5 min
import time as _time
sent.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "get out now! sell sol!", "ts": _time.time()}
bs._push_to_phone("Get out now! Sell SOL!")
check("identical repeat within 5min throttled", len(sent) == 0)
# but after 5+ min it pushes again
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "get out now! sell sol!", "ts": _time.time() - 301}
sent.clear()
bs._push_to_phone("Get out now! Sell SOL!")
check("identical after 5min pushes", len(sent) == 1)

# 8. different text pushes immediately even if recent
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "get out now! sell sol!", "ts": _time.time()}
sent.clear()
bs._push_to_phone("Buy NEAR! 100 percent sure!")
check("different text pushes immediately", len(sent) == 1)

# 9. THE SEND (Sep 21): urlopen is actually invoked — the regression that
#    built the request and dropped it is closed at the source
check("urlopen invoked with a sane timeout (10s text, 20s attach)",
      "_opener(req, timeout=20 if attach_path else 10)" in
      open("background_scanner.py", encoding="utf-8").read()
      and "urlopen_fn or urllib.request.urlopen" in
      open("background_scanner.py", encoding="utf-8").read())
check("push success logged", "sent ok (" in
      open("background_scanner.py", encoding="utf-8").read())
check("push failure logged (never silent)", "phone push failed" in
      open("background_scanner.py", encoding="utf-8").read())

# 10. the full-reasons GET OUT body pushes as one URGENT message
sent.clear()
bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("GET OUT NOW — Sell SOL!\nWHY: Profit guard — it gave back 60 percent of the peak!\n"
                  "POSITION: entered 0.1500 · now 0.1600 · +6.7% (+54 dollars) · held 42 min\n"
                  "GOAL was +1.5% — the watch auto-closed; the grade is journaled.")
t = sent_texts()
check("full-reasons GET OUT pushes urgent",
      len(t) == 1 and sent[0].headers.get("Priority") == "urgent", t)
check("the reasons body rides intact (multi-line)",
      len(t) == 1 and "WHY:" in t[0] and "POSITION:" in t[0] and "GOAL was" in t[0])

# 11. THE URGENCY-CLASS MATRIX (Sep 22): every spelling the user named.
# Word-boundary regexes — case never matters, quote style never matters,
# punctuation never matters. Buy class pushes HIGH; sell class URGENT.
_MATRIX_BUY = [
    'Buy "SOL" now! 91 percent sure!',      # Buy "x" now (double quotes)
    "Buy SOL! 91 percent sure!",            # the real fire line
    "buy SOL now — the rotation turned!",   # buy now
    'BUY "XRP" NOW — new champion!',        # BUY "X" NOW
    "New pick! Buy ADA!",                   # the new-pick shape
    "GO! Buy ETH!",                         # the go! prefix
]
_MATRIX_SELL = [
    "Get out now! Sell SOL! It gave back too much!",
    "GET OUT NOW — Sell ETH!\nWHY: trend broke",    # the full-reasons body
    "get out — sell SOL — the trend broke!",
    'SELL "SOL" NOW! It reversed!',
    "Sell 'SOL' now!",                      # Sell 'x' now (single quotes)
    "Sell SOL now — take the money!",
    "GET OUT — SELL SOL",                   # bare, uppercase
    "get out — sell SOL",                   # bare, lowercase
    "STOPPED OUT — sell SUI!",
    "Time to sell SOL!",                    # word at line END (the old
    #                                         'sell ' substring missed this)
]
for _txt in _MATRIX_BUY:
    sent.clear()
    bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
    bs._push_state = {"text": "", "ts": 0.0}
    bs._push_to_phone(_txt)
    check(f"BUY class pushes HIGH: {_txt[:30]!r}",
          len(sent) == 1 and sent[0].headers.get("Priority") == "high",
          f"n={len(sent)}")
for _txt in _MATRIX_SELL:
    sent.clear()
    bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
    bs._push_state = {"text": "", "ts": 0.0}
    bs._push_to_phone(_txt)
    check(f"SELL class pushes URGENT: {_txt[:30]!r}",
          len(sent) == 1 and sent[0].headers.get("Priority") == "urgent",
          f"n={len(sent)}")

# 12. THE WARNING GUARD (Sep 22): a line that STARTS with 'warning' is a
#     console status call — its text NEVER pushes, even when it contains
#     'get out' or 'sell'. The 06:41 loss warning ('Warning! PUMP down 11
#     dollars! Get out or hold!') pushed URGENT through exactly that hole.
_MATRIX_WARN = [
    "Warning! PUMP down 11 dollars! Get out or hold!",
    "Warning! ARB gave back 60 percent! Take it or ride!",
    "Warning! The tide is going out! All ships sink together!",
    "warning! lowercase start is guarded too!",
]
for _txt in _MATRIX_WARN:
    sent.clear()
    bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
    bs._push_state = {"text": "", "ts": 0.0}
    bs._push_to_phone(_txt)
    check(f"WARNING never pushes: {_txt[:38]!r}", len(sent) == 0)

# 12b. NON-CONTEST COINS (Dec 19): a buy or sell for a coin outside the
#      13 contest coins never pushes. It is recorded as skipped.
for _txt in ("BUY ARB! 91 percent sure!", "Get out now! Sell WLD!",
             "Buy LTC! 92 percent sure!", "Buy PUMP! 91 percent sure!"):
    sent.clear()
    bs._PUSH_PAIR_STATE.clear()
    bs._push_state = {"text": "", "ts": 0.0}
    _res = bs._push_to_phone(_txt)
    check(f"non-contest coin NOT pushed: {_txt[:30]!r}",
          len(sent) == 0, sent_texts())
    check(f"non-contest coin records reason: {_txt[:30]!r}",
          isinstance(_res, dict) and _res.get("skipped") == "not_contest_coin",
          _res)

# 13. word boundaries keep chatter out — 'buyer'/'resell' contain the
#     stems but are not calls
for _txt in ("the buyer stepped in", "we resell nothing",
             "Take it! ARB! Plus 20 dollars!",
             "ARB, plus 19 dollars, about 40 minutes left, stay close"):
    sent.clear()
    bs._PUSH_PAIR_STATE.clear()   # Nov 25: per-pair window fresh per check
    bs._push_state = {"text": "", "ts": 0.0}
    bs._push_to_phone(_txt)
    check(f"chatter never pushes: {_txt[:36]!r}", len(sent) == 0)

# 12. THE PER-PAIR PUSH DEDUPE (Nov 25): the same coin cannot buzz the
#     phone twice on the same side inside the window, whatever the wording
#     (the identical-text throttle missed a re-fire with a new reason
#     line). A BUY and its GET OUT are separate events and both pass.
bs._PUSH_PAIR_STATE.clear()
sent.clear()
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("BUY SOL! 91 percent sure! Room 3.1%!")
check("the first BUY of a pair pushes", len(sent) == 1, sent_texts())
sent.clear()
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("BUY SOL! 88 percent sure! Room 2.4%, a NEW reason line!")
check("a second BUY of the same pair inside 10 min is muted",
      len(sent) == 0, sent_texts())
sent.clear()
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("Get out now! Sell SOL! Trend broke!")
check("the pair's GET OUT still pushes (side is part of the key)",
      len(sent) == 1, sent_texts())
# Nov 25: BUY -> GET OUT -> BUY. The exit closes the position, so the
# pair's spent BUY window is cleared — a re-entry inside ten minutes is a
# new position. The pair cannot be silenced by its own exit.
sent.clear()
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("BUY SOL! 93 percent sure! Back in, the dip held!")
check("a re-entry BUY buzzes after the pair's GET OUT cleared its window",
      len(sent) == 1, sent_texts())
sent.clear()
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("BUY SOL! 89 percent sure! Yet another reason line!")
check("the re-entered BUY re-arms its own 10 min window",
      len(sent) == 0, sent_texts())
sent.clear()
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("Get out now! Sell SOL! Second exit, different words!")
check("the GET OUT's own window survives the BUY clear",
      len(sent) == 0, sent_texts())
sent.clear()
bs._push_state = {"text": "", "ts": 0.0}
bs._push_to_phone("BUY ETH! 90 percent sure!")
check("another pair is untouched by SOL's window", len(sent) == 1, sent_texts())
sent.clear()
bs._push_state = {"text": "", "ts": 0.0}
_PAIR_KEY = bs._push_pair_key("BUY SOL! again", False)
bs._PUSH_PAIR_STATE[_PAIR_KEY] = _time.time() - bs.PUSH_PAIR_WINDOW_S - 1
bs._push_to_phone("BUY SOL! 95 percent sure! Back after the window!")
check("the same pair pushes again once the window expires",
      len(sent) == 1, sent_texts())
_SRC = open("background_scanner.py", encoding="utf-8").read()
check("the dedupe names the pair it muted (log contract)", "PUSH DEDUPE" in _SRC)
check("the window never looks at PnL (pure noise gate)",
      "PUSH_PAIR_WINDOW_S = 600.0" in _SRC
      and "_net_pnl_usd" not in _SRC.split("PUSH_PAIR_WINDOW_S = 600.0")[1]
          .split("def _push_pair_key")[0])

lines.append(f"\nRESULT: {PASS} passed, {FAIL} failed")
open(scratch_space.report_temp('_pushfilter_check.txt'), "w", encoding="utf-8").write("\n".join(lines))

print(f"RESULT: {PASS} passed, {FAIL} failed")


def main():
    raise SystemExit(1 if FAIL else 0)   # the fleet-honesty fix (Sep 30): DONE-only tails failed closed
    print("DONE")


if __name__ == "__main__":
    sys.exit(main())
