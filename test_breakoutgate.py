"""test_breakoutgate.py — the breakout gate, and the study that earned it (Nov 15).

The gate is the one tournament change this session measured into existence, so it
gets the same contract treatment as the ranking flags: the rule, its defaults, its
record, its live wire, and the promise that it can only ever REMOVE a fire.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import tempfile
import traceback

import background_scanner as bs
import breakout_gate as bg
import config
import scanner as sc
import near_miss as _nm
_nm.PATH = pathlib.Path(tempfile.mkdtemp(prefix="bg_nm_")) / "near_miss.jsonl"

PASS = FAIL = 0
lines = []


def _gate_on():
    """The measured gate, switched on explicitly.

    The shipped default is OFF (Nov 24: it is the last rule that deletes a
    buy, and a deleted buy is a popup that never happens). Every check below
    that grades the rule itself turns it on rather than leaning on a default,
    so flipping the ship-state can never silently hollow out the contract.
    """
    c = config.TradingConfig()
    c.champion_breakout_gate = True
    # Dec 11: the floor is LEARNED (`breakout_gate.floor()`), not a config
    # field. A test that needs a specific floor patches `bg.floor` for the
    # duration of the call instead of setting a value that no longer exists.
    return c


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        lines.append(f"PASS  {name}")
    else:
        FAIL += 1
        lines.append(f"FAIL  {name}  {detail}")


print("== 1. the rule: a breakout in its own hour range, and nothing else")
check("1.1 the study's 0.85 is kept as HISTORY and no typed floor is shipped",
      bg.STUDY_GATE_MEASURED == 0.85 and not hasattr(bg, "BREAKOUT_MIN")
      and not hasattr(config.TradingConfig(), "champion_breakout_min"))
check("1.2 an unmeasured fire (None) proceeds — the gate can only remove fires",
      bg.passes(None) is True)
check("1.3 a top-of-range champion passes the study rule",
      bg.passes(0.85, 0.85) and bg.passes(0.99, 0.85))
check("1.4 against that study rule a mid-range coin does not",
      bg.passes(0.849, 0.85) is False and bg.passes(0.2, 0.85) is False)
check("1.5 garbage fails open, never closed", bg.passes("n/a") is True)

print("== 2. it is switchable, and its shape cannot relax anything")
check("2.1 the config ships the gate ON and owns no floor of its own",
      config.TradingConfig().champion_breakout_gate is True
      and not hasattr(config.TradingConfig(), "champion_breakout_min"))
import types as _types
_dflt_log = pathlib.Path(tempfile.mkdtemp()) / "default_gate.jsonl"


def _dflt(eq):
    ok, _ = bg.evaluate(
        "DIP/USD", _types.SimpleNamespace(entry_quality=eq, confidence=70.0),
        cfg=config.TradingConfig(), route="test-default", path=_dflt_log)
    rows = [json.loads(l) for l in
            _dflt_log.read_text(encoding="utf-8").splitlines() if l.strip()]
    return ok, rows[-1]


_ok_hi, _row_hi = _dflt(0.40)
check("2.1b a 0.40 buy fires at the LEARNED floor",
      _ok_hi is (0.40 >= bg.floor()) and _row_hi["decision"] in ("fire", "veto"),
      _row_hi)
check("2.1b2 the journal stamps the floor that actually judged it",
      _row_hi["gate_min"] == bg.floor(), _row_hi.get("gate_min"))
_ok_lo, _row_lo = _dflt(0.30)
check("2.1c the bottom-third verdict follows the same learned floor",
      _ok_lo is (0.30 >= bg.floor()) and _row_lo["decision"] in ("fire", "veto"),
      _row_lo)
_cc = open("background_scanner.py", encoding="utf-8").read()
_cc = _cc[_cc.index("def crown_cycle("):_cc.index("def bounce_tournament(")]
check("2.2 only buys reach the gate, and only once a crown exists",
      'if sig.action != "buy" or sig.confidence < min_conf:' in _cc
      and _cc.index('if sig.action != "buy"') < _cc.index("_bk_gate.evaluate(")
      and _cc.index("if not (best_pair and best_signal):") < _cc.index("_bk_gate.evaluate("))
import ast
_tree = ast.parse(open("breakout_gate.py", encoding="utf-8").read())
_names = {n.id for n in ast.walk(_tree) if isinstance(n, ast.Name)}
_attrs = {n.attr for n in ast.walk(_tree) if isinstance(n, ast.Attribute)}
check("2.3 the gate touches no stop, goal or death-line — it only judges the entry",
      not {n for n in _names | _attrs
           if any(k in n.lower() for k in ("death", "stop", "goal", "leverage"))},
      sorted(_names | _attrs))

print("== 3. the study behind it is a record, not a claim")
st = bg.BREAKOUT_STUDY
check("3.1 it names the gate, the sample and the method",
      "0.85" in st["gate"] and st["fit_n"] > 0 and st["oos_n"] > 0
      and "no lookahead" in st["method"], st["gate"])
check("3.2 the holdout clears: win rate above the 18.6% rest, mean CI above zero",
      st["oos_win_pct"] > st["below_win_pct"] and st["oos_mean_ci"][0] > 0
      and len(st["oos_ci"]) == 2)
check("3.3 the pool, 45 days, reads at or above the +80% target",
      st["pooled_win_pct"] >= 80.0 and st["pooled_mean_ci"][0] > 0,
      (st["pooled_n"], st["pooled_win_pct"]))
check("3.4 the rejected crown rules are recorded with their numbers",
      set(st["rejected"]) == {"crown_by_pos_hour", "crown_by_conf_plus_timing",
                              "veto_high_pos_hour"}
      and st["rejected"]["crown_by_pos_hour"]["oos_ci"][1] < 0)
check("3.5 the verdict keeps the study's number and names the live floor",
      "0.85" in st["verdict"] and "learned" in st["verdict"])

print("== 4. the live cycle function obeys it (the real function, not a copy)")
_orig_eq = sc._entry_quality
_orig_gate_log = bg.GATE_LOG
bg.GATE_LOG = pathlib.Path(tempfile.mkdtemp()) / "gate_section4.jsonl"


class _DeadEx:
    def fetch_ohlcv(self, *a, **k):
        raise RuntimeError("offline")

    def fetch_ticker(self, *a, **k):
        return {"high": 10.0, "low": 8.0, "last": 9.0, "quoteVolume": 5e6}


def _cycle(eq, cfg=None, want_fire=True):
    """`crown_cycle` is what the running loop calls every full scan."""
    sc._entry_quality = lambda df, n=None, _v=eq: _v
    res = {"DIP/USD": sc.Signal(action="buy", confidence=70, price=1.0, reasons=["r"])}
    fired = []
    out = bs.crown_cycle(_DeadEx(), res, {"DIP/USD": object()},
                         cfg or _gate_on(), 50,
                         fire=(lambda p, s, t: fired.append(p)) if want_fire else None)
    return out, res, fired


_orig_floor4 = bg.floor
try:
    # the veto path is tested at the study's 0.85 floor, explicitly patched
    bg.floor = lambda *a, **k: 0.85
    _o1, _r1, _f1 = _cycle(0.40)
    check("4.1 a champion mid-range is NOT crowned and does NOT fire",
          _o1["pair"] is None and _o1["signal"] is None and _f1 == []
          and _o1["decision"] == "veto", (_o1["pair"], _o1["decision"], _f1))
    check("4.2 ... and the cycle's own veto row is journalled",
          [r["decision"] for r in
           [json.loads(l) for l in bg.GATE_LOG.read_text(encoding="utf-8").splitlines()]]
          [-1] == "veto")
    bg.floor = _orig_floor4
    _o2, _r2, _f2 = _cycle(0.93)
    check("4.3 a champion at the top of its hour range is crowned, and fired once",
          _o2["pair"] == "DIP/USD" and _o2["signal"] is not None
          and _o2["decision"] == "fire" and _f2 == ["DIP/USD"]
          and _o2["signal"].entry_quality == 0.93,
          (_o2["pair"], _o2["decision"], _f2))
    _cfgoff = config.TradingConfig()
    _cfgoff.champion_breakout_gate = False
    _o3, _r3, _f3 = _cycle(0.10, cfg=_cfgoff)
    check("4.4 with the flag off the old behaviour stands (so it is reversible)",
          _o3["pair"] == "DIP/USD" and _f3 == ["DIP/USD"], (_o3["pair"], _f3))
    _o4, _r4, _f4 = _cycle(None)
    check("4.5 an unmeasured champion still fires (fail-open, never fail-closed)",
          _o4["pair"] == "DIP/USD" and _f4 == ["DIP/USD"], _o4["pair"])
finally:
    sc._entry_quality = _orig_eq
    bg.GATE_LOG = _orig_gate_log
    bg.floor = _orig_floor4

print("== 5. the evidence rides the fire and the close")
print("== 5. the evidence rides the fire and the close")
_row = {"breakout_gate": dict(st), "breakout_gate_v": bg.BREAKOUT_STUDY_V}
_fam = bs._family_fields(_row)
check("5.1 the journal's one writer carries the gate's study",
      (_fam.get("breakout_gate") or {}).get("pooled_win_pct") == st["pooled_win_pct"]
      and _fam.get("breakout_gate_v") == 1)
check("5.2 a legacy row lands empty and versioned",
      bs._family_fields(None)["breakout_gate"] is None
      and bs._family_fields(None)["breakout_gate_v"] == 0)
_src_bg = open("background_scanner.py", encoding="utf-8").read()
check("5.3 the row is stamped with it at fire time, beside the exit study",
      '"breakout_gate": dict(_bk_gate.BREAKOUT_STUDY)' in _src_bg
      and '"exit_study": dict(EXIT_STUDY)' in _src_bg)
check("5.4 the gate runs inside the per-cycle crown function, before any fire",
      _src_bg.index("def crown_cycle(") < _src_bg.index("_bk_gate.evaluate(")
      < _src_bg.index("if fire is not None:"))
check("5.5 the running loop calls that function — no inline crown, no bypass",
      "_cyc = crown_cycle(exchange, results, all_data, cfg, min_conf)" in _src_bg
      and "best_pair, best_signal, _cands, _ranks = deep_crown_pool(" not in _src_bg)

print("== 6. the choke point: every fire judged once, and journalled either way")
import tempfile

_tmp = pathlib.Path(tempfile.mkdtemp()) / "gate.jsonl"
_real_log = bg.GATE_LOG
try:
    bg.GATE_LOG = _tmp
    _sig_low = sc.Signal(action="buy", confidence=70, price=1.0, reasons=["r"])
    _sig_low.entry_quality = 0.40
    _orig_floor6 = bg.floor
    bg.floor = lambda *a, **k: 0.85      # the study rule, patched for this path
    _ok1, _eq1 = bg.evaluate("DIP/USD", _sig_low, cfg=_gate_on(), route="test")
    _rows1 = [json.loads(l) for l in _tmp.read_text(encoding="utf-8").splitlines()]
    check("6.1 a sub-gate buy is refused at the choke point", _ok1 is False and _eq1 == 0.40)
    check("6.2 the refusal is a journal row with gate v, entry_quality and pooled/OOS",
          _rows1[-1]["decision"] == "veto" and _rows1[-1]["gate_v"] == 1
          and _rows1[-1]["entry_quality"] == 0.4
          and _rows1[-1]["pooled_win_pct"] == bg.BREAKOUT_STUDY["pooled_win_pct"]
          and len(_rows1[-1]["oos_ci"]) == 2, _rows1[-1])
    _sig_high = sc.Signal(action="buy", confidence=70, price=1.0, reasons=["r"])
    _sig_high.entry_quality = 0.95
    bg.floor = _orig_floor6
    _ok2, _ = bg.evaluate("RIP/USD", _sig_high, cfg=_gate_on(), route="test")
    _rows2 = [json.loads(l) for l in _tmp.read_text(encoding="utf-8").splitlines()]
    check("6.3 a breakout buy is allowed and journalled as a fire",
          _ok2 is True and _rows2[-1]["decision"] == "fire" and _rows2[-1]["pair"] == "RIP/USD")
    _sig_none = sc.Signal(action="buy", confidence=70, price=1.0, reasons=["r"])
    _ok3, _ = bg.evaluate("NEW/USD", _sig_none, cfg=_gate_on(), route="test")
    _rows3 = [json.loads(l) for l in _tmp.read_text(encoding="utf-8").splitlines()]
    check("6.4 an unmeasurable buy keeps the old behaviour, and says so",
          _ok3 is True and _rows3[-1]["decision"] == "unmeasured-fire")
    _cfgoff2 = config.TradingConfig()
    _cfgoff2.champion_breakout_gate = False
    _n_before = len(_rows3)
    _ok4, _ = bg.evaluate("DIP/USD", _sig_low, cfg=_cfgoff2, route="test")
    _n_after = len([l for l in _tmp.read_text(encoding="utf-8").splitlines() if l.strip()])
    check("6.5 with the gate off nothing is refused and nothing is journalled",
          _ok4 is True and _n_after == _n_before)

    class _Bars:
        def fetch_ohlcv(self, *a, **k):
            bars = []
            for i in range(30):
                px = 10.0 + i * 0.1
                bars.append([i * 3600000, px, px + 0.05, px - 0.05, px, 100.0])
            return bars

    class _DeadBars(_Bars):
        def fetch_ohlcv(self, *a, **k):
            raise RuntimeError("dead")

    _measured = bg.measure(_Bars(), "X/USD")
    check("6.6 the choke can measure a pair it was not handed a frame for",
          _measured is not None and 0.9 < _measured <= 1.0, _measured)
    check("6.7 ... and a dead venue measures nothing (no invented verdict)",
          bg.measure(_DeadBars(), "X/USD") is None)
finally:
    bg.GATE_LOG = _real_log
    try:
        bg.floor = _orig_floor6
    except NameError:
        pass

_src = open("background_scanner.py", encoding="utf-8").read()
_send = _src[_src.index("def send_alert("):]
_send = _send[:_send.index("def log_winner(")]
check("6.8 the alert route judges every buy at the choke point before any write",
      "_bk_gate.evaluate(" in _send
      and _send.index("_bk_gate.evaluate(") < _send.index("write_buy_signal"))
check("6.9 the mover route is judged BEFORE its bridge write, and only once",
      'route="mover-bridge"' in _src
      and _src.index('route="mover-bridge"') < _src.index("sid = _write_confirmed_buy_bridge(")
      and _src.count('route="mover-bridge"') == 1
      and "_m_gate_ok" not in _src)
check("6.10 the crown's refusal is journalled by the same choke, under its own route",
      'route="champion"' in _src
      and "_bk_gate.evaluate(" in _src[_src.index("def crown_cycle("):
                                         _src.index("def bounce_tournament(")])

print("== 7. the journal cannot be silently reset underneath the gate")
import logging as _logging


class _Capture(_logging.Handler):
    def __init__(self):
        super().__init__(level=_logging.DEBUG)
        self.records = []

    def emit(self, rec):
        self.records.append(rec)


_cap = _Capture()
_prev_level = bg.log.level
bg.log.addHandler(_cap)
bg.log.setLevel(_logging.DEBUG)
_keep_gate_log7 = bg.GATE_LOG
_j = pathlib.Path(tempfile.mkdtemp()) / "journal.jsonl"
_wmp = bg._watermark_path(_j)
try:
    bg.GATE_LOG = _j
    for _i in range(3):
        bg.record("DIP/USD", "fire", 0.9)
    _wm1 = json.loads(_wmp.read_text(encoding="utf-8"))
    check("7.1 every recorded row leaves a watermark beside the journal",
          _wmp.exists() and _wm1["bytes"] == _j.stat().st_size
          and bool(_wm1["last_ts"]), _wm1)
    check("7.2 a growing journal raises nothing",
          not [r for r in _cap.records if r.levelno >= _logging.ERROR])

    _kept = _j.read_text(encoding="utf-8").splitlines()
    _j.write_text(_kept[0] + "\n", encoding="utf-8")     # the Nov 20 reset
    _cap.records.clear()
    bg.record("DIP/USD", "veto", 0.20)
    _errs = [r for r in _cap.records if r.levelno >= _logging.ERROR]
    check("7.3 a journal swapped back to its committed rows is an ERROR naming "
          "the loss",
          len(_errs) == 1 and "LOST ROWS" in _errs[0].getMessage()
          and "shorter than" in _errs[0].getMessage()
          and "bytes" in _errs[0].getMessage(),
          [r.getMessage() for r in _errs])
    _wm2 = json.loads(_wmp.read_text(encoding="utf-8"))
    _last_reset = _wm2["resets"][-1]
    check("7.4 ... and the reset is kept on the record, not just printed",
          _last_reset["bytes_before"] > _last_reset["bytes_now"] > 0
          and bool(_last_reset["last_ts_before"]), _wm2)

    _cap.records.clear()
    _old = [json.loads(l) for l in _j.read_text(encoding="utf-8").splitlines()]
    for _r in _old:
        _r["ts"] = "2020-01-01T00:00:00+00:00"
    _j.write_text("".join(json.dumps(r) + "\n" for r in _old) * 2, encoding="utf-8")
    bg.record("DIP/USD", "fire", 0.95)
    _errs = [r for r in _cap.records if r.levelno >= _logging.ERROR]
    check("7.5 a journal restored to an older copy (same size, older last row) "
          "is caught too",
          len(_errs) == 1 and "rolled back" in _errs[0].getMessage(),
          [r.getMessage() for r in _errs])

    _j.unlink()
    _cap.records.clear()
    bg.record("JUP/USD", "fire", 0.95)
    _errs = [r for r in _cap.records if r.levelno >= _logging.ERROR]
    check("7.6 a journal that vanishes is an ERROR, not a fresh start",
          len(_errs) == 1 and "gone" in _errs[0].getMessage(),
          [r.getMessage() for r in _errs])

    _cap.records.clear()
    bg.record("JUP/USD", "fire", 0.95)
    bg.record("JUP/USD", "fire", 0.95)
    check("7.7 one reset is reported once, not on every later row",
          not [r for r in _cap.records if r.levelno >= _logging.ERROR])
    check("7.8 the tripwire never blocks the append it guards",
          len([l for l in _j.read_text(encoding="utf-8").splitlines()
               if l.strip()]) == 3)
finally:
    bg.log.removeHandler(_cap)
    bg.log.setLevel(_prev_level)
    bg.GATE_LOG = _keep_gate_log7

print("\n".join(lines))
print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
