"""THE DEATH-LINE LESSON (Nov 6) — the brain's autopsy, and the flip it earns.

THE PROBLEM: the contest account died at -$2,149.68 over 2,666 closes and the
engine learned nothing from it.  A breach was a wall: the scanner refused the
next fire, logged the buffer, and moved on.  A reset re-ran the same funnel at
the same sizes with the same holds, because no part of the book carried the
lesson across the line.

THE EVIDENCE (contest_trades.jsonl, 2,666 closes, net -$2,149.68, exp -$0.81):
    SIZE   the book's only non-negative band was the smallest one.  Above
           $200/trade every band lost, and >$600 lost $1,259 on 711 rows.
    HOLD   30-90 minutes PAID (+$194 over 339 closes); 90-120 lost $2.01 a
           trade and 120-180 lost $9.32 a trade on 110 rows (-$1,025).
    EXIT   2,018 of the 2,666 closes left through the exit watch for
           -$1,970 (PF 0.43); the one paying mechanism, "Trend broke",
           made +$74 on 227.
So the losing direction was never "buy" — it was BUY BIG AND RIDE LONG.  The
complete other direction is the mirror of that shape: small, and out fast.

THE MECHANISM: a breach is the only fully-observed, non-noisy feedback event
this book produces, so it is the one that is allowed to change the policy
without a backtest.  `record_breach` runs `post_mortem` over the ledger, picks
the caps from the bands that bled, and writes an ARMED MANDATE.  The mandate is
not advice: `background_scanner._strict_fire_refusal` consults `fire_verdict`,
which refuses any fire that would be born into the condemned shape and admits
exactly ONE small, short-window PROBE a day — the trickle that keeps the
evidence coming without paying the old tuition twice.

THE HONESTY CLAUSE: a flip is not a profit.  Inverting a losing book does not
make its opposite profitable, it only stops the bleeding while the probe
accumulates evidence.  So the mandate carries its own audit — after
AUDIT_MIN_CLOSES closes it either CONFIRMS (the flipped shape paid) or REVOKES
itself and says so.  The lesson is allowed to be wrong; it is not allowed to be
permanent by default.

Pure module: no exchange, no clock beyond an injected `now`, no contest_state
writes.  Every refusal fails CLOSED on a mandate file that exists but cannot be
read — a corrupt lesson must not silently restore the behaviour that died.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

SCHEMA = 1
MANDATE_FILE = Path(__file__).parent / "death_mandate.json"

# The band edges the autopsy measures against.  Absolute dollars for size
# (the ledger carries `size` in USD), minutes for hold (`held_min`).
SIZE_BANDS = (50.0, 100.0, 200.0, 300.0, 400.0, 600.0)
HOLD_BANDS = (15.0, 30.0, 60.0, 90.0, 120.0, 180.0)

# A band may condemn only with enough rows to mean something, and only when
# its per-trade expectancy is past the line that says "this is broken".
SIZE_BAND_MIN_N = 100
SIZE_LOSS_EXP = -0.50
HOLD_BAND_MIN_N = 40
HOLD_LOSS_EXP = -2.00

PROBES_PER_DAY = 1
AUDIT_MIN_CLOSES = 20

# THE WIDENING: a stamped setup family that proves itself at n >= 40 lifts the
# mandate's one-probe limit FOR THAT FAMILY. The book widens on evidence, never
# on elapsed time: until a family's own closes are positive, every fire is a
# single daily probe.
FAMILY_MIN_N = 40
FAMILY_MIN_EXP = 0.0      # net positive per trade, fees included
FAMILY_MIN_PF = 1.0


# ── small helpers ────────────────────────────────────────────────────
def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None          # NaN is not a number here


def _band(value, edges):
    """(label, lower_edge) for a value against ascending band edges."""
    for i, hi in enumerate(edges):
        if value < hi:
            lo = edges[i - 1] if i else None
            return (f"{lo:g}-{hi:g}" if lo is not None else f"<{hi:g}"), \
                   (lo if lo is not None else 0.0)
    return f"{edges[-1]:g}+", edges[-1]


def family_key(tags):
    """The ledger's family key: route / tide / climb[/MIN].

    THE ONE IMPLEMENTATION. `background_scanner._setup_family` and
    `diag_setupfamily._family` delegate here (the scanner keeps an inline
    fallback for the import-failure path), so the widening can never disagree
    with the stamps it is judging.
    """
    if not isinstance(tags, dict) or not tags:
        return "untagged"
    fam = "/".join([str(tags.get("route") or "?"),
                    str(tags.get("tide") or "?"),
                    "climb:" + str(tags.get("climb") or "?")])
    if tags.get("min_size"):
        fam += "/MIN"
    return fam


def _stats(vals):
    n = len(vals)
    if not n:
        return {"n": 0, "net": 0.0, "exp": 0.0, "win": 0.0, "pf": 0.0}
    net = sum(vals)
    wins = sum(v for v in vals if v > 0)
    loss = -sum(v for v in vals if v <= 0)
    return {"n": n,
            "net": round(net, 2),
            "exp": round(net / n, 2),
            "win": round(100.0 * sum(1 for v in vals if v > 0) / n, 0),
            # None means "no losing trade" (PF is infinite) — a finite sentinel
            # here would be a lie, and inf does not survive a JSON round trip.
            "pf": round(wins / loss, 2) if loss > 0 else (None if wins > 0 else 0.0)}


def _iso(now=None):
    if now is None:
        return datetime.now().astimezone().isoformat()
    return now.isoformat() if hasattr(now, "isoformat") else str(now)


# ── the autopsy ──────────────────────────────────────────────────────
def post_mortem(closes):
    """Measure the book by size band, hold band, exit mechanism and pair.

    Returns every bucket with its n/net/exp/win/pf, plus the CAP each axis
    earns: the lower edge of the FIRST band (in ascending order) with enough
    rows whose expectancy is past the line.  No band past the line -> no cap;
    the axis simply does not condemn anything.
    """
    rows = [r for r in (closes or []) if isinstance(r, dict)
            and _num(r.get("pnl_net")) is not None]
    out = {"n": len(rows), "net": round(sum(_num(r["pnl_net"]) for r in rows), 2),
           "axes": {}}

    def axis(name, key, edges, min_n, loss_exp, cap_kind):
        buckets = {}                       # label -> {"lo": edge, "vals": [...]}
        for r in rows:
            v = key(r)
            if v is None:
                label, lo = "?", None
            elif not edges:                # a categorical axis (exit, pair)
                label, lo = str(v)[:18], None
            else:
                label, lo = _band(v, edges)
            buckets.setdefault(label, {"lo": lo, "vals": []})["vals"].append(
                _num(r["pnl_net"]))
        ordered = [dict(_stats(b["vals"]), band=label, lo=b["lo"])
                   for label, b in buckets.items()]
        if edges:                          # ascending, unknown bucket last
            ordered.sort(key=lambda s: (s["band"] == "?",
                                        s["lo"] if s["lo"] is not None else 1e9))
        else:
            ordered.sort(key=lambda s: -s["net"])
        # the CAP: the lower edge of the first condemned band, once ordered
        cap = None
        for st in ordered:
            if (st["lo"] is not None and st["n"] >= min_n
                    and st["exp"] <= loss_exp):
                cap = st["lo"]
                break
        out["axes"][name] = {"kind": cap_kind, "buckets": ordered, "cap": cap}
        return cap

    axis("size", lambda r: _num(r.get("size")), SIZE_BANDS,
         SIZE_BAND_MIN_N, SIZE_LOSS_EXP, "spend")
    axis("hold", lambda r: _num(r.get("held_min")), HOLD_BANDS,
         HOLD_BAND_MIN_N, HOLD_LOSS_EXP, "window")
    axis("exit", lambda r: (str(r.get("exit_reason") or "")[:18].split(" \u2014")[0]
                            .strip() or "?"), (), 0, -1e9, "evidence")
    axis("pair", lambda r: str(r.get("pair") or "?").split("/")[0],
         (), 0, -1e9, "evidence")
    return out


def flip(post):
    """The posture the autopsy earns: the caps, and the sentence that says
    why.  An axis with no condemned band leaves its cap open (None) — the
    lesson only forbids what the ledger actually convicted."""
    size_cap = (post.get("axes", {}).get("size") or {}).get("cap")
    hold_cap = (post.get("axes", {}).get("hold") or {}).get("cap")
    why = []
    if size_cap is not None:
        why.append(f"spend < ${size_cap:,.0f} (every larger band lost money)")
    if hold_cap is not None:
        why.append(f"window < {hold_cap:g} min (the longer holds bled)")
    return {"size_cap_usd": size_cap, "hold_cap_min": hold_cap,
            "probes_per_day": PROBES_PER_DAY, "why": why}


def build_mandate(closes, *, state, line, contest_id, now=None):
    """The lesson document: what died, what it measured, what it forbids."""
    post = post_mortem(closes)
    f = flip(post)
    bal = _num((state or {}).get("current_balance"))
    start = _num((state or {}).get("start_balance")
                 or (state or {}).get("contest_size"))
    return {
        "schema": SCHEMA,
        "status": "armed",
        "armed_at": _iso(now),
        "contest_id": str(contest_id or ""),
        "breach": {"balance": bal, "start": start, "line": line,
                   "buffer": (round(bal - line, 2)
                              if (bal is not None and line is not None) else None)},
        "book": {"n": post["n"], "net": post["net"]},
        "flip": f,
        "evidence": post["axes"],
        "audit": {"status": "waiting", "n": 0, "net": 0.0,
                  "needs": AUDIT_MIN_CLOSES},
    }


# ── the verdict the fire gate obeys ──────────────────────────────────
def fire_verdict(mandate, *, spend, balance=None, win_min=None,
                 fires_today=0, family=None, stress_usd=None,
                 allowance_usd=None):
    """(admit, why) for a fire facing an armed mandate.

    Order matters: an unreadable mandate is a CLOSED book (fail-closed), a
    revoked one is no mandate at all, and an armed one admits exactly the
    day's single probe inside the flipped shape — unless the caller can state
    the fire's OWN stressed worst case and what the death line has left to
    lose (THE PROMOTION BRIDGE below), in which case the size band proxy
    yields to the measurement.
    """
    if not isinstance(mandate, dict):
        return True, ""
    status = str(mandate.get("status") or "")
    if status == "unreadable":
        return False, ("the death mandate exists but cannot be read (%s) — "
                       "the lesson stands CLOSED until it is fixed or deleted"
                       % (mandate.get("error") or "parse error"))
    if status != "armed":
        return True, ""

    flipd = mandate.get("flip") if isinstance(mandate.get("flip"), dict) else {}
    size_cap = _num(flipd.get("size_cap_usd"))
    hold_cap = _num(flipd.get("hold_cap_min"))
    probes = int(flipd.get("probes_per_day") or PROBES_PER_DAY)
    spend = _num(spend)

    # The HOLD cap is judged first: a long window is a SHAPE the book bled in,
    # and the promotion bridge below must never buy hold time — only size it
    # can measure. (Ordering only changes which sentence a fire that breaks
    # BOTH caps reads; it was refused either way.)
    if hold_cap is not None and _num(win_min) is not None and _num(win_min) >= hold_cap:
        return False, (f"a {_num(win_min):g}-minute window rides into the hold "
                       f"band that bled — the mandate caps it under "
                       f"{hold_cap:g} min (mortality by hold)")
    # ── THE PROMOTION BRIDGE (Nov 7): the size cap is a PROXY for "how much
    #    can this window lose", derived from a book whose exits gapped 7x. A
    #    proxy that refuses everything at $200 also refuses every fire that
    #    could ever pay the contest, so the death line is protected and the
    #    mission is impossible — the mandate starves the very closes its own
    #    audit needs. When the caller can state the fire's stressed worst
    #    case (beta-priced, stop-slipped) and the dollars the buffer has left
    #    to lose, the proxy is replaced by the measurement: a fire whose worst
    #    case fits inside what the line can absorb is admitted at its real
    #    size. The HOLD cap above still binds, the caller offers these numbers
    #    only after the gap-stress gate priced the whole book, and a dead
    #    account (allowance <= 0) promotes nothing.
    _st, _al = _num(stress_usd), _num(allowance_usd)
    if (_st is not None and _al is not None and _al > 0.0
            and 0.0 <= _st <= _al):
        return True, (f"PROMOTED ${_num(spend) or 0:,.0f} — its stressed "
                      f"worst case ${_st:,.0f} fits the ${_al:,.0f} the death "
                      f"line has left to lose (the size band is a proxy; "
                      f"this is the measurement)")
    if size_cap is not None and spend is not None and spend >= size_cap:
        return False, (f"${spend:,.0f} is in a size band the death line "
                       f"convicted — the mandate caps the probe under "
                       f"${size_cap:,.0f} (mortality by size)")
    # THE WIDENING: a family that has PAID at n >= FAMILY_MIN_N stops being a
    # probe. The caps above still bind it — evidence buys admission, never size
    # or hold time.
    widen = mandate.get("widen") if isinstance(mandate.get("widen"), dict) else {}
    if family and family in (widen.get("families") or []):
        ev = (widen.get("evidence") or {}).get(family) or {}
        _pf = ev.get("pf")
        return True, (f"PROVEN FAMILY {family} (n={ev.get('n')}, "
                      f"net ${_num(ev.get('net')) or 0:,.2f}, PF "
                      f"{('inf' if _pf is None else f'{_num(_pf):.2f}')}) — the "
                      f"one-probe limit is lifted for it; the envelope still "
                      f"caps the day")
    if int(fires_today or 0) >= probes:
        return False, (f"the mandate's {probes} probe(s) are spent (rolling "
                       f"24h) — after a death the book learns on a trickle, "
                       f"it does not churn")
    return True, (f"PROBE {int(fires_today or 0) + 1}/{probes}: inside the "
                  f"flipped shape ("
                  + (f"spend < ${size_cap:,.0f}" if size_cap is not None else "size open")
                  + ", "
                  + (f"window < {hold_cap:g} min" if hold_cap is not None else "window open")
                  + ")")


def audit(mandate, *, closes, now=None):
    """The flipped shape must pay for its own life.

    Closes after `armed_at` accumulate; at AUDIT_MIN_CLOSES the mandate either
    CONFIRMS (net > 0 — the flip is the new posture) or REVOKES (net <= 0 — the
    reversal did not pay either, and the engine says so instead of pretending).
    Returns a NEW document; the caller saves it.
    """
    if not isinstance(mandate, dict) or mandate.get("status") != "armed":
        return mandate
    armed_at = str(mandate.get("armed_at") or "")
    rows = [r for r in (closes or []) if isinstance(r, dict)
            and _num(r.get("pnl_net")) is not None
            and str(r.get("sold_at") or "") > armed_at]
    n = len(rows)
    net = round(sum(_num(r["pnl_net"]) for r in rows), 2)
    doc = json.loads(json.dumps(mandate))
    doc["audit"] = dict(doc.get("audit") or {},
                        n=n, net=net, needs=AUDIT_MIN_CLOSES,
                        checked_at=_iso(now))
    if n >= AUDIT_MIN_CLOSES:
        doc["audit"]["status"] = "confirmed" if net > 0 else "revoked"
        doc["status"] = "confirmed" if net > 0 else "revoked"
    return doc


def describe(mandate):
    """One log line an operator can act on."""
    if not isinstance(mandate, dict):
        return "no mandate"
    if mandate.get("status") == "unreadable":
        return ("UNREADABLE (%s) — the fire gate stands CLOSED"
                % (mandate.get("error") or "parse error"))
    f = mandate.get("flip") or {}
    st = mandate.get("status")
    bits = []
    if f.get("size_cap_usd") is not None:
        bits.append(f"spend < ${_num(f['size_cap_usd']):,.0f}")
    if f.get("hold_cap_min") is not None:
        bits.append(f"window < {_num(f['hold_cap_min']):g} min")
    bits.append(f"{int(f.get('probes_per_day') or PROBES_PER_DAY)} probe(s)/day")
    a = mandate.get("audit") or {}
    w = mandate.get("widen") if isinstance(mandate.get("widen"), dict) else {}
    wfam = w.get("families") or []
    wline = (" · WIDENED on " + ", ".join(wfam) if wfam else
             f" · one probe/day (no family has paid at n>={w.get('min_n', FAMILY_MIN_N)} yet)")
    if st == "armed":
        return (f"ARMED at the ${_num((mandate.get('breach') or {}).get('line')) or 0:,.0f} line "
                f"({(mandate.get('book') or {}).get('n', 0)} closes, "
                f"net ${_num((mandate.get('book') or {}).get('net')) or 0:,.2f}) — "
                + ", ".join(bits)
                + f" — audit {a.get('n', 0)}/{a.get('needs', AUDIT_MIN_CLOSES)}"
                + wline)
    if st == "confirmed":
        return (f"CONFIRMED — the flipped shape paid ${_num(a.get('net')) or 0:,.2f} "
                f"over {a.get('n', 0)} closes; the posture is the new normal")
    if st == "revoked":
        return (f"REVOKED — the flipped shape lost ${_num(a.get('net')) or 0:,.2f} "
                f"over {a.get('n', 0)} closes; the reversal did not pay either")
    return f"status {st}"


# ── the widening: evidence, not time ─────────────────────────────────
def family_table(closes):
    """Per-family expectancy over the STAMPED closes only.

    Untagged rows are not a family — they are the book before the stamp
    existed, and counting them would let a pre-stamp history vote on a
    stamp-era question."""
    groups = {}
    for r in (closes or []):
        if not isinstance(r, dict):
            continue
        tags = r.get("setup")
        if not isinstance(tags, dict) or not tags:
            continue
        net = _num(r.get("pnl_net"))
        if net is None:
            continue
        groups.setdefault(family_key(tags), []).append(net)
    return {fam: dict(_stats(vals), family=fam) for fam, vals in groups.items()}


def proven_families(closes, min_n=FAMILY_MIN_N, min_exp=FAMILY_MIN_EXP,
                    min_pf=FAMILY_MIN_PF):
    """The families that have EARNT the widening (sorted by net, best first)."""
    table = family_table(closes)
    good = [s for s in table.values()
            if s["n"] >= min_n and s["net"] > 0
            and s["exp"] >= min_exp
            and (s["pf"] is None or s["pf"] >= min_pf)]
    return sorted(good, key=lambda s: -s["net"])


def apply_evidence(mandate, closes, *, min_n=FAMILY_MIN_N, now=None):
    """Recompute which families have earnt the widening. NEW document.

    A family must keep earning it: the set is rebuilt from the ledger every
    time, so a family that stops paying loses the lift on the next read (no
    permanent promotion). `since` is preserved while the SET is unchanged, so
    the record shows when the current widening began.
    """
    if not isinstance(mandate, dict) or mandate.get("status") != "armed":
        return mandate
    table = family_table(closes)
    good = proven_families(closes, min_n=min_n)
    fams = sorted(s["family"] for s in good)
    doc = json.loads(json.dumps(mandate))
    prev = ((doc.get("widen") or {}).get("families") or [])
    prior_since = (doc.get("widen") or {}).get("since")
    doc["widen"] = {
        "families": fams,
        "since": (prior_since if sorted(prev) == fams else _iso(now))
                 if fams else None,
        "min_n": int(min_n),
        "tagged": sum(s["n"] for s in table.values()),
        "evidence": {s["family"]: {"n": s["n"], "net": s["net"],
                                   "exp": s["exp"],
                                   "pf": ("inf" if s["pf"] is None else s["pf"])}
                     for s in good},
        "checked_at": _iso(now),
    }
    return doc


# ── persistence ──────────────────────────────────────────────────────
def load_closes(path=None):
    """Every settled row of the contest ledger (bad lines are skipped, never
    fatal — the autopsy needs a book, not a guarantee)."""
    rows = []
    p = str(path or "")
    try:
        with open(p, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if isinstance(d, dict):
                    rows.append(d)
    except Exception:
        return rows
    return rows


def save_mandate(doc, path=None):
    """Atomic: a torn mandate must never be read as a valid lesson."""
    p = Path(path or MANDATE_FILE)
    tmp = p.with_suffix(p.suffix + ".tmp")
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, p)
    return p


def load_mandate(path=None):
    """(doc, error).  Missing file -> (None, None): the book never breached.
    Present but unreadable -> (unreadable doc, error): the gate closes."""
    p = Path(path or MANDATE_FILE)
    if not p.exists():
        return None, None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        bad = {"status": "unreadable", "error": str(exc)[:120]}
        return bad, str(exc)[:120]
    if not isinstance(doc, dict) or int(doc.get("schema") or 0) != SCHEMA:
        bad = {"status": "unreadable",
               "error": f"schema {doc.get('schema') if isinstance(doc, dict) else '?'} != {SCHEMA}"}
        return bad, bad["error"]
    return doc, None


def record_breach(*, state, line, contest_id, closes_path=None, path=None,
                  now=None):
    """Arm the lesson at the death line.  (doc, created).

    Idempotent per contest: a mandate already ARMED for this contest is
    returned untouched (the breach branch runs every cycle, per candidate).
    A mandate from an earlier contest, or one that REVOKED itself, is rebuilt
    from the ledger as it stands — the newest death is the lesson.
    """
    doc, _ = load_mandate(path)
    if (isinstance(doc, dict) and doc.get("status") == "armed"
            and str(doc.get("contest_id") or "") == str(contest_id or "")):
        return doc, False
    fresh = build_mandate(load_closes(closes_path), state=state, line=line,
                          contest_id=contest_id, now=now)
    save_mandate(fresh, path)
    return fresh, True
