"""Test THE GOAL STAMP AT BOTH ENDS (Nov 6): a watch row that never got a
goal used to ship a zero at the entry and a null at the close, and every
study then classified the trade as goal_unknown — invisible to the clip and
to every composition read. Both ends now stamp the goal the exit rules
actually manage the trade to.

The helpers are exercised on their own (no scanner import: the module starts
loops at import, so the repo's convention is to read the source and exec the
function), and the wiring is pinned so a later edit cannot put a raw zero
back on either end.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import scratch_space   # scratch policy: nothing volatile lands in the repo root

PASS, FAIL = 0, 0
lines = []


def check(name, ok, detail=""):
    global PASS, FAIL
    lines.append(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    if ok:
        PASS += 1
    else:
        FAIL += 1


# the scanner is checked out with CRLF; normalise so the def boundaries
# below match on every machine
SRC = open("background_scanner.py", encoding="utf-8").read().replace("\r\n", "\n")


def extract(name):
    """The top-level def `name` and its indented body only — the next
    top-level statement (module constants, the next def) must not come
    along for the exec."""
    i = SRC.find("def " + name + "(")
    if i < 0:
        return ""
    bits = SRC[i:].split("\n")
    out = [bits[0]]
    for ln in bits[1:]:
        if ln.strip() and not ln.startswith((" ", "\t")):
            break
        out.append(ln)
    return "\n".join(out)


# ── 1. the shared fallback, executed on its own ───────────────────────
_OP = extract("_operative_goal_pct")
_CL = extract("_close_goal_pct")
check("the shared goal fallback exists", bool(_OP), SRC.find("def _operative_goal_pct("))
check("the close record goes through it", "_operative_goal_pct(" in _CL, _CL[-60:])

_FN = _OP + "\n\n" + _CL
_ns = {"_window_goal_pct": lambda pair: 2.4}
exec(_FN, _ns)
_op = _ns["_operative_goal_pct"]
_close = _ns["_close_goal_pct"]

check("a named goal is stamped unchanged",
      _op(1.8, "FARTCOIN/USD") == 1.8, _op(1.8, "FARTCOIN/USD"))
check("a fire with no goal takes the operative window goal",
      _op(None, "FARTCOIN/USD") == 2.4, _op(None, "FARTCOIN/USD"))
check("a zero goal takes the operative window goal",
      _op(0, "FARTCOIN/USD") == 2.4)
check("a '0' string takes the operative window goal",
      _op("0", "FARTCOIN/USD") == 2.4)
check("a junk goal takes the operative window goal instead of crashing",
      _op("abc", "FARTCOIN/USD") == 2.4)
check("a negative goal takes the operative window goal",
      _op(-1.2, "FARTCOIN/USD") == 2.4)

check("the close keeps a stamped goal",
      _close({"goal_pct": 1.8}, "FARTCOIN/USD") == 1.8)
check("the close rescues a row that somehow lost its goal",
      _close({}, "FARTCOIN/USD") == 2.4)
check("the close rescues a zeroed row",
      _close({"goal_pct": 0}, "FARTCOIN/USD") == 2.4)

_ns2 = {"_window_goal_pct": lambda pair: 0.0}
exec(_FN, _ns2)
check("an unavailable window goal falls back to 0, never a guess",
      _ns2["_operative_goal_pct"](None, "X") == 0.0)


def _boom(pair):
    raise RuntimeError("volatility engine down")


_ns3 = {"_window_goal_pct": _boom}
exec(_FN, _ns3)
check("a broken window read can neither block a fire nor a close",
      _ns3["_operative_goal_pct"](None, "X") == 0.0
      and _ns3["_close_goal_pct"]({}, "X") == 0.0)

# ── 2. the entry writes it ────────────────────────────────────────────
_i = SRC.find("def auto_track_popup(")
_entry = SRC[_i:SRC.find("\ndef ", _i + 1)]
check("the fire stamps the fallback, once, before the row is built",
      "_goal_e = _operative_goal_pct(goal_pct, pair)" in _entry
      and _entry.find("_goal_e = _operative_goal_pct")
      < _entry.find("w[pair] = {"),
      _entry.find("_goal_e = _operative_goal_pct"))
check("the watch row carries that goal",
      '"goal_pct": _goal_e,' in _entry)
check("a raw float(goal_pct or 0.0) cannot come back as the row's goal",
      '"goal_pct": float(goal_pct or 0.0)' not in _entry)
check("the AUTO-TRACK line reports the goal the row actually carries",
      "_goal_e, float(window_min or 0.0), source," in _entry)

# ── 2b. the FIRE RECORDS take the same fallback (Nov 6) ───────────────
# The watch row was the first end; the hindsight snapshot is the second —
# it is the row the graders and every fire-composition read actually load.
# Dec 21: the old sure-thing route was folded into the fired-route
# snapshot; the live fire snapshots are the champion/fired route and mover.
_SITES = (("the fired-route snapshot",
           '"goal_pct": _operative_goal_pct(_goal_pct,'),
          ("the mover snapshot",
           '"goal_pct": _operative_goal_pct(_m_goal,'))
for _tag, _needle in _SITES:
    check(f"{_tag} stamps the operative goal, not a raw zero",
          _needle in SRC, SRC.find(_needle))
check("no fire record can put a raw zero goal back",
      '"goal_pct": float(_goal_pct or 0.0)' not in SRC
      and '"goal_pct": float(_m_goal or 0.0)' not in SRC
      and '"goal_pct": _st_goal,' not in SRC)


def _stamped_before_log(needle):
    i = SRC.find(needle)
    j = SRC.find("_log_signal_snapshot(", i)
    return i > 0 and 0 < j - i < 3000

check("every fire record is stamped before it is logged",
      all(_stamped_before_log(n) for _t, n in _SITES))
check("the snapshot fallback is the same derivation as the watch row",
      SRC.count("def _operative_goal_pct(") == 1
      and SRC.count("_operative_goal_pct(") >= 6,
      SRC.count("_operative_goal_pct("))

# ── 3. the close writes it, and the self-audit grades the same value ──
_k = SRC.find("_goal_x = _close_goal_pct(w, pair)")
_write = SRC.find('"goal_pct": _goal_x,')
_audit = SRC.find('"exit": _live_x, "goal_pct": _goal_x,')
check("the close computes the fallback once, before it writes",
      _k > 0 and _write > _k, (_k, _write))
check("the ledger write uses the fallback, not the raw stamp",
      _write > 0 and '"goal_pct": w.get("goal_pct"),' not in SRC[_k:_write + 400],
      SRC[_write:_write + 24])
check("the self-audit grades the same goal the row records",
      _audit > _k, _audit)

print("\n".join(lines))
print(f"\nRESULT: {PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
