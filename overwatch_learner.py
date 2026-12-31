"""MISTAKE MEMORY — the blade-sharpening loop.

The governor handles pace and the one micro-tune after a three-loss streak.
This module answers the other question the user actually asked for: *where
is the same mistake being paid for twice?*

Every applied close with a setup fingerprint (route / tide / conviction band)
updates a small context table. A context that keeps losing is not paused --
it is put on PROBATION: the next entries in that context are sized down, so
the loop keeps collecting evidence while making a smaller mistake. A context
that turns positive earns full size back. That is the useful meaning of
"quicker": fewer repeats of the same loss, not more risk.

Pure summarize()/size_multiplier() are test seams. refresh() writes state.
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime
from pathlib import Path

STATE_FILE = Path(os.environ.get("SCOUT_OVERWATCH_LEARNING")
                  or Path(__file__).with_name("overwatch_learning.json"))
SCHEMA = 1
MIN_EVIDENCE = 3
PROBATION_MULT = 0.35
# No position at all: the same context has now paid the same loss repeatedly.
DEEP_PROBATION_MULT = 0.0
EARLY_EXIT_FRAC = 0.60


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _clamp(v, lo, hi):
    return max(lo, min(hi, float(v)))


def _bucket(conviction):
    c = _num(conviction, 0.0)
    if c >= 85:
        return "hi"
    if c >= 70:
        return "mid"
    return "lo"


def setup_key(row):
    setup = row.get("setup") if isinstance(row.get("setup"), dict) else {}
    route = str(setup.get("route") or row.get("route") or "?")
    # The contest route is named for its owner. The learner's internal
    # family stays "mover" so contest_mover_fast folds into the same
    # family as legacy mover_fast.
    _rl = route.strip().lower()
    if _rl.startswith("contest_mover"):
        route = "mover" + route[len("contest_mover"):]
    elif _rl.startswith("contest-mover"):
        route = "mover" + route[len("contest-mover"):]
    tide = str(setup.get("tide") or row.get("tide") or "?").upper()
    conv = setup.get("conviction", row.get("confidence"))
    return f"{route}|{tide}|{_bucket(conv)}"


def mistake(row):
    """Classify the mistake a close actually paid for, if any."""
    net = _num(row.get("pnl_net", row.get("_net")), 0.0)
    size = abs(_num(row.get("size"), 0.0))
    goal = abs(_num(row.get("goal_pct"), 0.0))
    expected = size * goal / 100.0
    reason = str(row.get("exit_reason") or row.get("why") or "").upper()
    if net < 0 and abs(net) >= max(0.50, size * 0.002):
        return "stop" if "STOP" in reason else "loss"
    if (net > 0 and expected >= 1.0
            and net < EARLY_EXIT_FRAC * expected
            and ("PROFIT GUARD" in reason or "TRAIL" in reason)):
        return "early_exit"
    return None


def _stats(vals):
    n = len(vals)
    if not n:
        return {"n": 0, "mean": None, "win_rate": None, "lower": None,
                "net": 0.0}
    mean = sum(vals) / n
    sd = (sum((x - mean) ** 2 for x in vals) / (n - 1)) ** 0.5 if n > 1 else 0.0
    se = sd / math.sqrt(n) if n > 1 else 0.0
    return {
        "n": n,
        "mean": round(mean, 4),
        "win_rate": round(sum(1 for x in vals if x > 0) / n, 4),
        "lower": round(mean - 1.96 * se, 4) if n > 1 else None,
        "net": round(sum(vals), 2),
    }


def summarize(rows):
    """Build the context/mistake table; no writes."""
    contexts = {}
    recent = []
    counts = {}
    for row in rows or []:
        if not isinstance(row, dict) or not row.get("applied", True):
            continue
        net = _num(row.get("pnl_net", row.get("_net")), 0.0)
        key = setup_key(row)
        ctx = contexts.setdefault(key, {"nets": [], "mistakes": {},
                                        "loss_convs": [], "win_convs": [],
                                        "last_ts": None})
        ctx["nets"].append(net)
        try:
            _conv = float((row.get("setup") or {}).get(
                "conviction", row.get("confidence")))
        except (TypeError, ValueError, AttributeError):
            _conv = None
        if _conv is not None:
            (ctx["loss_convs"] if net <= 0 else ctx["win_convs"]).append(_conv)
        kind = mistake(row)
        if kind:
            ctx["mistakes"][kind] = ctx["mistakes"].get(kind, 0) + 1
            counts[kind] = counts.get(kind, 0) + 1
            recent.append({"kind": kind, "pair": row.get("pair"),
                           "route": key, "net": round(net, 2),
                           "at": row.get("sold_at")})
        ctx["last_ts"] = (row.get("sold_at") or ctx["last_ts"])

    out = {}
    for key, ctx in contexts.items():
        st = _stats(ctx["nets"])
        st["mistakes"] = ctx["mistakes"]
        st["probation"] = bool(st["n"] >= MIN_EVIDENCE
                               and st["mean"] is not None
                               and st["mean"] <= 0)
        # THE LEARNED ENTRY FLOOR: a losing context teaches the entry gate
        # where it has already failed. Future entries must clear the highest
        # conviction that lost here (strictly above it). This is a rule
        # change, not another size discount: the same losing entry is no
        # longer allowed to repeat.
        st["loss_n"] = len(ctx["loss_convs"])
        st["win_n"] = len(ctx["win_convs"])
        _top_loss = int(max(ctx["loss_convs"])) if ctx["loss_convs"] else None
        # At the 100 ceiling there is no conviction above the mistake, so
        # the context is closed rather than given an unreachable bar. This
        # is the exact repeat the old min(100, top+1) allowed straight back
        # through at 100.
        st["entry_blocked"] = bool(st["probation"] and _top_loss is not None
                                   and _top_loss >= 100)
        st["entry_bar"] = (min(100, _top_loss + 1)
                           if st["probation"] and _top_loss is not None
                           else None)
        # "Without losing over and over": a deep block needs both bad
        # cumulative evidence and the RECENT repeat. One fresh win moves the
        # context back to ordinary probation instead of banning it forever.
        st["deep"] = bool(st["n"] >= MIN_EVIDENCE * 2
                          and st["lower"] is not None and st["lower"] < 0
                          and len(ctx["nets"]) >= 2
                          and all(x <= 0 for x in ctx["nets"][-2:]))
        out[key] = st

    top = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    return {
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "contexts": out,
        "mistakes": dict(counts),
        "recent": recent[-20:],
        "last_mistake": recent[-1] if recent else None,
        "top_mistake": ({"kind": top[0][0], "count": top[0][1]}
                        if top else None),
        "blocked": sum(1 for v in out.values() if v.get("deep")),
        "quickest_fix": _fix_text(top, out),
    }


def _fix_text(top, contexts):
    if not top:
        return "No repeat mistake in the sample; keep collecting closes."
    kind = top[0][0]
    prob = [k for k, v in contexts.items() if v.get("deep")]
    if prob:
        return (f"Hard-block the {len(prob)} context(s) repeating losses; "
                "only a fresh context win earns a position again.")
    if kind == "early_exit":
        return ("Repeated early exits: widen the trail arm one micro-step, "
                "not the entry gate.")
    if kind == "stop":
        return ("Repeated stops: put the worst context on probation size and "
                "raise the confidence bar before paying that price again.")
    return ("Repeated losses: probation-size the worst contexts and let the "
            "positive context earn full size back.")


def _state_path() -> Path:
    from live_state_guard import resolve_path
    return resolve_path("SCOUT_OVERWATCH_LEARNING",
                        "overwatch_learning.json", explicit=STATE_FILE)


def _load():
    try:
        doc = json.loads(_state_path().read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _save(doc):
    target = _state_path()
    tmp = str(target) + f".tmp.{os.getpid()}"
    Path(tmp).write_text(json.dumps(doc, indent=1), encoding="utf-8")
    os.replace(tmp, target)


def refresh(rows, persist=True):
    doc = summarize(rows)
    doc["schema"] = SCHEMA
    if persist:
        try:
            _save(doc)
        except OSError:
            pass
    return doc


def entry_rule(ctx, conviction=None, base_bar=0.0):
    """Return (allowed, required_bar, reason) for a context.

    The context's own losing convictions set the floor. A deep context is
    hard-blocked; a probation context raises the entry bar above the
    highest conviction that already lost there.
    """
    if not ctx or int(ctx.get("n") or 0) < MIN_EVIDENCE:
        return True, float(base_bar or 0.0), "insufficient evidence"
    if ctx.get("deep"):
        return False, None, "blocked: this context repeated its loss"
    if ctx.get("entry_blocked"):
        return (False, 100.0,
                "learned ceiling: conviction 100 already lost here")
    bar = max(float(base_bar or 0.0), float(ctx.get("entry_bar") or 0.0))
    try:
        _c = float(conviction)
    except (TypeError, ValueError):
        _c = None
    if ctx.get("entry_bar") is not None and _c is not None and _c < bar:
        return (False, bar,
                f"entry bar {bar:.0f} learned from {ctx.get('loss_n', 0)} "
                f"losses; this fire reads {_c:.0f}")
    return True, bar, f"entry bar {bar:.0f}" if bar else "no learned bar"


def entry_gate(route="", tide="", conviction=None, base_bar=0.0, doc=None):
    """Apply the persisted context's learned entry rule.

    The mover route is a family: `mover`, `mover_fast` and `mover-fast`
    all consult the strictest learned mover context for this tide/bucket.
    A losing fast mover therefore changes the rule for the whole mover
    funnel, not just the branch that happened to record the loss.
    """
    if doc is None:
        doc = _load()
    _rl = route.strip().lower()
    if _rl.startswith("contest_mover") or _rl.startswith("contest-mover"):
        route = "mover"
    elif route.startswith("mover"):
        route = "mover"
    key = setup_key({"setup": {"route": route, "tide": tide,
                               "conviction": conviction}})
    contexts = doc.get("contexts") or {}
    ctx = contexts.get(key)
    if route == "mover" and "|" in key:
        suffix = key.split("|", 1)[1]
        family = [c for k, c in contexts.items()
                  if k.endswith("|" + suffix)
                  and str(k.split("|", 1)[0]).replace("-", "_").startswith("mover")]
        if family:
            ctx = max(family, key=lambda c: (bool(c.get("deep")),
                                             bool(c.get("entry_blocked")),
                                             float(c.get("entry_bar") or 0),
                                             int(c.get("n") or 0)))
    return entry_rule(ctx, conviction=conviction, base_bar=base_bar)


def size_multiplier(route="", tide="", conviction=None, goal_pct=None):
    """Probation sizing from the last persisted mistake table."""
    doc = _load()
    key = setup_key({"setup": {"route": route, "tide": tide,
                               "conviction": conviction}})
    ctx = (doc.get("contexts") or {}).get(key)
    if not ctx or int(ctx.get("n") or 0) < MIN_EVIDENCE:
        return 1.0, "insufficient evidence"
    if ctx.get("deep"):
        return (DEEP_PROBATION_MULT,
                f"BLOCKED repeat loss {key}: {ctx.get('n')} closes")
    if (ctx.get("mean") or 0.0) <= 0:
        return PROBATION_MULT, f"probation {key}: mean {ctx.get('mean'):+.2f}%"
    return 1.0, f"earned size {key}: mean {ctx.get('mean'):+.2f}%"
