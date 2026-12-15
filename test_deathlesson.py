"""THE DEATH-LINE LESSON (Nov 6 — user rule: "if the death line is reached
then the brain needs to learn from that so it goes the complete other
direction").

The claim under test is narrow and numeric: a breach produces an AUTOPSY of
the book, the autopsy convicts only what the ledger actually convicted, the
conviction becomes caps the fire gate obeys (refusal, not advice), and the
flip must pay for its own life or revoke itself. No test here asserts that a
reversal makes money — the audit exists precisely because it might not.
"""
import ast
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

PASS, FAIL = 0, 0
lines = []


def check(name, ok, detail=""):
    global PASS, FAIL
    lines.append(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    if ok:
        PASS += 1
    else:
        FAIL += 1


import death_lessons as dl

_TMP = Path(tempfile.mkdtemp(prefix="deathlesson_"))
_MANDATE = _TMP / "death_mandate.json"


def close(net, size=100.0, held=30.0, exit_reason="EXIT WATCH", pair="AAA/USD",
          sold_at="2026-11-05T08:00:00-07:00"):
    return {"pnl_net": net, "size": size, "held_min": str(held),
            "exit_reason": exit_reason, "pair": pair, "sold_at": sold_at}


# ── 1. THE AUTOPSY MATH ──────────────────────────────────────────────
_book = [close(+10.0, size=40.0, held=30.0), close(-5.0, size=40.0, held=30.0),
         close(-9.0, size=250.0, held=150.0), close(-9.0, size=250.0, held=150.0),
         close(-9.0, size=250.0, held=150.0)]
_pm = dl.post_mortem(_book)
check("autopsy: the book's own net and count survive the pass",
      _pm["n"] == 5 and abs(_pm["net"] - (-22.0)) < 1e-9, (_pm["n"], _pm["net"]))
_big = [b for b in _pm["axes"]["size"]["buckets"] if b["band"] == "200-300"][0]
check("autopsy: a band's n/net/exp/pf are the settled numbers",
      _big["n"] == 3 and abs(_big["net"] + 27.0) < 1e-9
      and abs(_big["exp"] + 9.0) < 1e-9 and _big["pf"] == 0.0, _big)
check("autopsy: the small band (one win, one loss) is measured separately",
      [b for b in _pm["axes"]["size"]["buckets"] if b["band"] == "<50"][0]["net"] == 5.0)
check("autopsy: rows without a settled pnl are not counted at all",
      dl.post_mortem([{"size": 10}, {"pnl_net": None}, close(-1.0)])["n"] == 1)
check("autopsy: an unreadable size lands in its own '?' bucket, never dropped",
      any(b["band"] == "?" for b in
          dl.post_mortem([{"pnl_net": -1.0, "size": "n/a"}])["axes"]["size"]["buckets"]))
check("autopsy: junk in never raises", dl.post_mortem(None)["n"] == 0)

# ── 2. THE CAP IS CONVICTED, NOT CHOSEN ──────────────────────────────
# Enough rows to clear SIZE_BAND_MIN_N, spread so only the large band bleeds.
_rows = [close(+1.0, size=40.0) for _ in range(120)]
_rows += [close(-3.0, size=250.0) for _ in range(120)]
_pm2 = dl.post_mortem(_rows)
check("cap: the first band past the line earns the cap (its lower edge)",
      _pm2["axes"]["size"]["cap"] == 200.0, _pm2["axes"]["size"]["cap"])
check("cap: a thin band never convicts (n < 100 says nothing)",
      dl.post_mortem([close(-9.0, size=250.0) for _ in range(6)])["axes"]["size"]["cap"] is None)
check("cap: an axis that never bled leaves its cap open",
      dl.post_mortem([close(+100.0, size=40.0, held=30.0) for _ in range(200)])["axes"]["size"]["cap"]
      is None)
_hold_rows = [close(+1.0, held=30.0) for _ in range(50)]
_hold_rows += [close(-5.0, held=150.0) for _ in range(50)]
check("cap: the hold axis convicts the first >= $2/trade band",
      dl.post_mortem(_hold_rows)["axes"]["hold"]["cap"] == 120.0,
      dl.post_mortem(_hold_rows)["axes"]["hold"]["cap"])
check("flip: the caps and their WHY travel together",
      dl.flip(_pm2)["size_cap_usd"] == 200.0
      and any("spend < $200" in w for w in dl.flip(_pm2)["why"]))

# ── 3. THE MANDATE DOCUMENT ──────────────────────────────────────────
_STATE = {"current_balance": 9483.02, "start_balance": 10000.0}
_m = dl.build_mandate(_rows, state=_STATE, line=9700.0, contest_id="C1",
                      now=datetime(2026, 11, 6, 9, 0, tzinfo=timezone.utc))
check("mandate: armed, schema-stamped, and carrying the breach arithmetic",
      _m["status"] == "armed" and _m["schema"] == dl.SCHEMA
      and abs(_m["breach"]["buffer"] + 216.98) < 0.01, _m["breach"])
check("mandate: it carries the evidence, not just the verdict",
      _m["evidence"]["size"]["buckets"] and _m["book"]["n"] == 240)
check("mandate: the audit starts waiting at 0/20",
      _m["audit"]["status"] == "waiting" and _m["audit"]["needs"] == 20)

# ── 4. THE VERDICT THE GATE OBEYS ────────────────────────────────────
ok, why = dl.fire_verdict(_m, spend=600.0, win_min=60.0, fires_today=0)
check("verdict: a size in the convicted band is REFUSED, and says why",
      ok is False and "mortality by size" in why, why)
# a book whose HOLD bands bled earns a window cap of its own
_mh = dl.build_mandate(_hold_rows, state=_STATE, line=9700.0, contest_id="C2")
check("cap: the hold-book mandate carries its window cap",
      (_mh["flip"] or {}).get("hold_cap_min") == 120.0, _mh["flip"])
ok, why = dl.fire_verdict(_mh, spend=50.0, win_min=180.0, fires_today=0)
check("verdict: a window riding into the hold band is REFUSED",
      ok is False and "mortality by hold" in why, why)
ok, why = dl.fire_verdict(_mh, spend=50.0, win_min=60.0, fires_today=0)
check("verdict: a short window under the cap passes the hold check",
      ok is True and "window < 120 min" in why, why)
ok, why = dl.fire_verdict(_m, spend=120.0, win_min=60.0, fires_today=0)
check("verdict: the flipped shape is ADMITTED as the day's probe",
      ok is True and "PROBE 1/1" in why, why)
ok, why = dl.fire_verdict(_m, spend=120.0, win_min=60.0, fires_today=1)
check("verdict: the probe is ONE a day — a second fire is refused",
      ok is False and "probe(s) are spent" in why, why)
check("verdict: no mandate means no gate (a book that never breached)",
      dl.fire_verdict(None, spend=9999.0, win_min=999.0) == (True, ""))
check("verdict: a revoked mandate has no teeth left",
      dl.fire_verdict({**_m, "status": "revoked"}, spend=9999.0,
                      win_min=999.0, fires_today=99)[0] is True)
check("verdict: an UNREADABLE mandate stands CLOSED (fail-closed)",
      dl.fire_verdict({"status": "unreadable", "error": "torn"},
                      spend=10.0, win_min=10.0)[0] is False)
check("verdict: an exact-cap spend is inside the condemned band",
      dl.fire_verdict(_m, spend=200.0, win_min=60.0)[0] is False)

# ── 5. PERSISTENCE, IDEMPOTENCE, FAIL-CLOSED LOAD ────────────────────
dl.save_mandate(_m, _MANDATE)
_loaded, _err = dl.load_mandate(_MANDATE)
check("io: a saved mandate round-trips byte-for-byte as data",
      _err is None and _loaded == json.loads(json.dumps(_m)))
_doc, _new = dl.record_breach(state=_STATE, line=9700.0, contest_id="C1",
                              closes_path=None, path=_MANDATE)
check("io: a second breach on the SAME contest does not rewrite the lesson",
      _new is False and _doc["armed_at"] == _m["armed_at"])
_MANDATE.write_text("{not json", encoding="utf-8")
_bad, _bad_err = dl.load_mandate(_MANDATE)
check("io: a torn file loads as UNREADABLE, with the error kept",
      _bad["status"] == "unreadable" and bool(_bad_err))
check("io: and the gate then refuses everything (the lesson is closed)",
      dl.fire_verdict(_bad, spend=1.0, win_min=1.0)[0] is False)
check("io: a missing file is not an error (the book never breached)",
      dl.load_mandate(_TMP / "absent.json") == (None, None))
_MANDATE.write_text(json.dumps({**_m, "schema": 99}), encoding="utf-8")
check("io: an unknown schema is unreadable, never silently obeyed",
      dl.load_mandate(_MANDATE)[0]["status"] == "unreadable")

# ── 6. THE AUDIT MUST BE ABLE TO KILL THE FLIP ───────────────────────
_armed = {**_m, "status": "armed",
          "armed_at": "2026-11-06T09:00:00+00:00"}
_after_bad = [close(-1.0, sold_at="2026-11-06T10:00:00+00:00") for _ in range(20)]
_rev = dl.audit(_armed, closes=_after_bad)
check("audit: 20 losing closes REVOKE the flip (it did not pay either)",
      _rev["status"] == "revoked" and _rev["audit"]["status"] == "revoked",
      _rev["audit"])
_after_good = [close(+1.0, sold_at="2026-11-06T10:00:00+00:00") for _ in range(20)]
_con = dl.audit(_armed, closes=_after_good)
check("audit: 20 paying closes CONFIRM it",
      _con["status"] == "confirmed", _con["audit"])
check("audit: closes from BEFORE the breach are not evidence",
      dl.audit(_armed, closes=[close(-1.0, sold_at="2026-11-01T10:00:00+00:00")] * 40)
      ["audit"]["n"] == 0)
check("audit: 19 closes is not enough to decide",
      dl.audit(_armed, closes=_after_bad[:19])["status"] == "armed")
check("audit: describe() states the verdict in one operator line",
      "REVOKED" in dl.describe(_rev) and "CONFIRMED" in dl.describe(_con))

# ── 6b. THE WIDENING: evidence, not time ────────────────────────────
def stamped(net, route="champion", tide="FLAT", climb="PASS", min_size=False,
            sold_at="2026-11-06T10:00:00-07:00"):
    return {"pnl_net": net, "sold_at": sold_at,
            "setup": {"route": route, "tide": tide, "climb": climb,
                      "min_size": min_size}}

check("family: the key is route/tide/climb[/MIN] (the ledger's own shape)",
      dl.family_key({"route": "champion", "tide": "FLAT", "climb": "PASS"})
      == "champion/FLAT/climb:PASS"
      and dl.family_key({"route": "mover", "tide": "OUT", "min_size": True})
      == "mover/OUT/climb:?/MIN")
_bs = None
try:
    import background_scanner as _bs
    _tags = [{"route": "champion", "tide": "OUT", "climb": "FAIL",
              "min_size": True},
             {"route": "sure_thing", "tide": "FLAT", "climb": "PASS"},
             {}, None]
    check("family: the scanner delegates to the same key (no second brain)",
          all(_bs._setup_family(t) == dl.family_key(t) for t in _tags))
except Exception as _exc:
    check("family: scanner parity (import failed)", False, _exc)

check("widen: untagged closes are not a family",
      dl.family_table([{"pnl_net": 5.0}, close(1.0)]) == {})
_fam39 = [stamped(+1.0) for _ in range(39)]
check("widen: 39 closes is NOT evidence (the bar is 40)",
      dl.proven_families(_fam39) == [])
_fam40 = _fam39 + [stamped(+1.0)]
check("widen: 40 positive closes prove the family",
      len(dl.proven_families(_fam40)) == 1
      and dl.proven_families(_fam40)[0]["family"] == "champion/FLAT/climb:PASS")
check("widen: a no-loss family reads PF inf, not 0 (it is unbeaten, not dead)",
      dl.proven_families(_fam40)[0]["pf"] is None)
check("widen: a positive family that is only break-even by PF is not proven",
      dl.proven_families([stamped(+1.0) for _ in range(20)]
                         + [stamped(-1.0) for _ in range(20)]) == [])
_m40 = dl.apply_evidence(_m, _fam40)
check("widen: the mandate records the proven family and its numbers",
      _m40["widen"]["families"] == ["champion/FLAT/climb:PASS"]
      and _m40["widen"]["evidence"]["champion/FLAT/climb:PASS"]["n"] == 40
      and _m40["widen"]["evidence"]["champion/FLAT/climb:PASS"]["pf"] == "inf"
      and _m40["widen"]["since"], _m40.get("widen"))
check("widen: untagged history cannot widen the book",
      dl.apply_evidence(_m, [close(+9.0) for _ in range(200)])["widen"]["families"] == [])
_m40b = dl.apply_evidence(_m40, _fam40, now=datetime(2026, 11, 7, 1, tzinfo=timezone.utc))
check("widen: re-reading the same evidence does not reset 'since'",
      _m40b["widen"]["since"] == _m40["widen"]["since"])
_wdrawn = dl.apply_evidence(_m40, _fam39 + [stamped(-50.0)],
                            now=datetime(2026, 11, 7, 2, tzinfo=timezone.utc))
check("widen: the lift is WITHDRAWN when the family stops paying (no tenure)",
      _wdrawn["widen"]["families"] == [], _wdrawn.get("widen"))
check("widen: a revoked mandate does not widen",
      dl.apply_evidence({**_m, "status": "revoked"}, _fam40)["status"] == "revoked")

ok, why = dl.fire_verdict(_m40, spend=120.0, win_min=60.0, fires_today=1,
                          family="champion/FLAT/climb:PASS")
check("widen: a PROVEN family fires past the spent probe",
      ok is True and "PROVEN FAMILY" in why, why)
ok, why = dl.fire_verdict(_m40, spend=120.0, win_min=60.0, fires_today=1,
                          family="champion/OUT/climb:FAIL")
check("widen: an unproven family still gets ONE probe a day",
      ok is False and "spent" in why, why)
ok, why = dl.fire_verdict(_m40, spend=900.0, win_min=60.0, fires_today=0,
                          family="champion/FLAT/climb:PASS")
check("widen: evidence buys admission, NEVER size (the cap still refuses)",
      ok is False and "mortality by size" in why, why)
# the hold cap lives on the mandate built from the hold-book (_mh)
_m40h = dl.apply_evidence(_mh, _fam40)
ok, why = dl.fire_verdict(_m40h, spend=50.0, win_min=200.0, fires_today=0,
                          family="champion/FLAT/climb:PASS")
check("widen: it never buys hold time either",
      ok is False and "mortality by hold" in why, why)
ok, why = dl.fire_verdict(_m40, spend=120.0, win_min=60.0, fires_today=0)
check("widen: a fire with NO family stamp is still a probe",
      ok is True and "PROBE" in why, why)
check("widen: the mandate's own line says WIDENED and names the family",
      "WIDENED on champion/FLAT/climb:PASS" in dl.describe(_m40), dl.describe(_m40))
check("widen: with no proven family the line says one probe/day",
      "one probe/day" in dl.describe(_m))

# ── 7. THE WIRING (the lesson is useless unless the gate obeys it) ───
src = Path("background_scanner.py").read_text(encoding="utf-8")
tree = ast.parse(src)
_fns = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
check("wiring: _death_mandate and _arm_death_mandate exist", 
      {"_death_mandate", "_arm_death_mandate"} <= set(_fns))
_gate_src = ast.get_source_segment(src, _fns["_strict_fire_refusal"]) or ""
check("wiring: the fire gate consults fire_verdict", "fire_verdict" in _gate_src)
check("wiring: a failed mandate computation refuses, never admits",
      "fails CLOSED" in _gate_src or "fail CLOSED" in _gate_src, _gate_src[-300:])
check("wiring: the gate orders size/hold BEFORE it clears the fire",
      _gate_src.index("fire_verdict") < _gate_src.rindex("return None"))
check("wiring: the gate can see the window (win_min)",
      "win_min" in _gate_src)
check("wiring: the mandate is ADVISORY at the fire gate (it can no "
      "longer delete a popup)",
      "DEATH MANDATE (ADVISORY" in src)
check("wiring: the fire passes its real window into the gate",
      "win_min=float(_win_min or 0.0)" in src)
check("wiring: the fire passes its FAMILY into the gate",
      "family=_setup_family(_fire_setup)" in src)
check("wiring: the stamp is computed ONCE above the gate and reused by the watch",
      src.count("_fire_setup = _setup_tags(") == 1
      and "setup=_fire_setup," in src)
check("wiring: the champion and mover routes both carry the advisory",
      "_book_advisory = _strict_fire_refusal(" in src
      and "_m_book_adv = _strict_fire_refusal(" in src)
check("wiring: the boot audit also re-reads the widening",
      "_dl.apply_evidence(_new, _closes)" in src)
check("wiring: the boot banner publishes the mandate",
      "DEATH MANDATE:" in src and "describe(_dm_boot)" in src)
check("wiring: a corrupt mandate is announced at read time",
      "death mandate unreadable" in src)
check("wiring: the boot read runs the audit, not just the readout",
      "_dm_boot = _audit_death_mandate()" in src)
check("wiring: the audit persists its own verdict",
      "_dl.save_mandate(_new)" in src)

out = "\n".join(lines) + "\n\nRESULT: %d passed, %d failed\n" % (PASS, FAIL)
Path(str(_TMP / "test_deathlesson.txt")).write_text(out, encoding="utf-8")
print(out, end="")
if FAIL:
    raise SystemExit(1)
