"""THE CONTEST WATCHDOG (Nov 11) — every WON contest becomes a lesson.

THE GAP: a paycheck crossed, the contest re-anchored, and the only trace was
one line in contest_history.jsonl (`result: won`). Nothing measured HOW the
+12% was reached — how long it took, how many trades it cost, which setups
paid, which exits bled, how deep the book went — so the next contest started
from the same blank page and the only path to "faster" was luck.

THE MECHANISM: on every win this module grades the contest window out of the
same ledger the death autopsy reads (contest_trades.jsonl): closes between the
old contest's start stamp and the crossing, bucketed by family, hold band,
hour band and exit reason. It appends ONE rich record to
contest_watchdog_reports.jsonl and rewrites contest_watchdog_playbook.json with
the aggregate. The scanner logs both at the crossing and the playbook again at
boot, so the lessons survive a restart.

THE PACE BAR (user rule, Nov 11: passing a contest every week or better every
day if possible, and whenever possible): a +12% contest passes inside a week
only while the book averages >= 12/7 = 1.71%/day, and inside a day only at
>= 12%/day. Every report states which bars the finished contest cleared and
what the current median implies — a target, never a promise, because no
report can conjure moves the tape is not offering.

THE HONESTY CLAUSE: this module only READS the book and WRITES its own two
files. It never touches sizing, the guards, the contest state or the order
path — advice the human (and the death mandate) can weigh, not a policy that
quietly changes itself. Sample gates (MIN_ROWS) keep a two-trade family from
being crowned, and every lesson carries its n.
"""
from __future__ import annotations

import json
import statistics
from datetime import datetime
from pathlib import Path

import death_lessons as _dl

SCHEMA = 1
REPORT_FILE = Path(__file__).parent / "contest_watchdog_reports.jsonl"
PLAYBOOK_FILE = Path(__file__).parent / "contest_watchdog_playbook.json"

MIN_ROWS = 8                 # a bucket must earn this many closes to advise
KEEP_REPORTS = 200           # playbook window
TARGET_PCT = 12.0            # the contest's +12% pass
WEEKLY_DAYS = 7.0
DAILY_DAYS = 1.0
HOUR_BAND = 4                # 4-hour windows, matching the session grid

# 4-hour bands, labelled the way the scanner's sessions read.
HOUR_LABELS = {(0, 4): "R1 Asia", (4, 8): "R2 Pre-US", (8, 12): "R3 EU/US",
               (12, 16): "R4 US PM", (16, 20): "R5 US Late",
               (20, 24): "cooldown"}


def _num(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _ts(v):
    """ISO stamp -> datetime (None when unreadable). Tolerates 'Z'."""
    if not v:
        return None
    try:
        s = str(v).strip().replace("Z", "+00:00")
        return datetime.fromisoformat(s)
    except Exception:
        return None


def _band(hour: int) -> str:
    lo = (hour // HOUR_BAND) * HOUR_BAND
    hi = lo + HOUR_BAND
    return HOUR_LABELS.get((lo, hi), "%02d-%02d" % (lo, hi))


def _stats(vals) -> dict:
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"n": 0, "net": 0.0, "exp": 0.0, "wins": 0, "win_rate": 0.0}
    wins = sum(1 for v in vals if v > 0)
    return {"n": len(vals),
            "net": round(sum(vals), 2),
            "exp": round(sum(vals) / len(vals), 2),
            "wins": wins,
            "win_rate": round(100.0 * wins / len(vals), 1)}


def window_closes(closes, start=None, end=None):
    """Closes whose `sold_at` falls inside [start, end]. A row without a
    readable stamp is EXCLUDED (it cannot be attributed to this contest),
    never guessed into it."""
    out = []
    for r in closes or []:
        if not isinstance(r, dict):
            continue
        t = _ts(r.get("sold_at"))
        if t is None:
            continue
        if start is not None and t < start:
            continue
        if end is not None and t > end:
            continue
        out.append(r)
    return out


def _family_rows(rows):
    groups = {}
    for r in rows:
        tags = r.get("setup")
        if not isinstance(tags, dict) or not tags:
            continue
        net = _num(r.get("pnl_net"))
        if net is None:
            continue
        groups.setdefault(_dl.family_key(tags), []).append(net)
    return {fam: dict(_stats(vals), family=fam) for fam, vals in groups.items()}


def _hour_rows(rows):
    groups = {}
    for r in rows:
        t = _ts(r.get("sold_at"))
        net = _num(r.get("pnl_net"))
        if t is None or net is None:
            continue
        groups.setdefault(_band(t.hour), []).append(net)
    return {band: dict(_stats(vals), band=band) for band, vals in groups.items()}


def _exit_rows(rows):
    groups = {}
    for r in rows:
        net = _num(r.get("pnl_net"))
        if net is None:
            continue
        why = str(r.get("exit_reason") or r.get("closed_by") or "?")
        why = why.split(" \u2014")[0][:48].strip() or "?"
        groups.setdefault(why, []).append(net)
    return {why: dict(_stats(vals), exit=why) for why, vals in groups.items()}


def _hold_rows(rows):
    out = {"winners_min": None, "losers_min": None, "n": 0}
    wins, losses = [], []
    for r in rows:
        h = _num(r.get("held_min"))
        net = _num(r.get("pnl_net"))
        if h is None or net is None:
            continue
        (wins if net > 0 else losses).append(h)
    out["n"] = len(wins) + len(losses)
    if wins:
        out["winners_min"] = round(statistics.median(wins), 1)
    if losses:
        out["losers_min"] = round(statistics.median(losses), 1)
    return out


def _earned(buckets):
    """The buckets that may advise: enough closes AND positive expectancy."""
    return sorted([b for b in buckets if b["n"] >= MIN_ROWS and b["exp"] > 0],
                  key=lambda b: -b["net"])


def _bleeding(buckets):
    return sorted([b for b in buckets if b["n"] >= MIN_ROWS and b["net"] < 0],
                  key=lambda b: b["net"])


def load_reports(path=None):
    rows = []
    try:
        with open(str(path or REPORT_FILE), "r", encoding="utf-8") as fh:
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


def build_playbook(reports):
    """The aggregate the next contest reads: how fast wins actually came,
    which shape paid, and what the current pace implies for the weekly bar
    and the separate one-day sprint."""
    rows = [r for r in (reports or []) if isinstance(r, dict)]
    if not rows:
        return {"schema": SCHEMA, "contests": 0, "median_days": None,
                "best_days": None, "median_pace_pct_per_day": None,
                "weekly_bar": False, "one_day_sprint": False,
                "fastest_family": None, "best_hour": None,
                "next_actions": ["no won contest on record yet — the first "
                                 "paycheck starts the record"]}
    days = [float(r["days"]) for r in rows if _num(r.get("days")) is not None]
    paces = [float(r["pace_pct_per_day"]) for r in rows
             if _num(r.get("pace_pct_per_day")) is not None]
    fams, hours = {}, {}

    def _pair(bucket):
        return (_num(bucket.get("net")) or 0.0, int(_num(bucket.get("n")) or 0))

    def _agg(pairs):
        """A report carries BUCKETS (net + n), not individual trades: the
        aggregate has to weight by n, or two contests look like two trades and
        the sample gate silently disables every lesson."""
        net = sum(p[0] for p in pairs)
        n = sum(p[1] for p in pairs)
        return {"n": n, "net": round(net, 2),
                "exp": round(net / n, 2) if n else 0.0}

    for r in rows:
        for f in (r.get("families") or []):
            fams.setdefault(f["family"], []).append(_pair(f))
        for h in (r.get("hours") or []):
            hours.setdefault(h.get("band"), []).append(_pair(h))
    fastest = None
    if fams:
        good = [dict(_agg(v), family=f) for f, v in fams.items()
                if _agg(v)["n"] >= MIN_ROWS]
        if good:
            fastest = sorted(good, key=lambda s: -s["exp"])[0]["family"]
    best_hour = None
    if hours:
        hstats = [dict(_agg(v), band=b) for b, v in hours.items()
                  if _agg(v)["n"] >= MIN_ROWS]
        if hstats:
            best_hour = sorted(hstats, key=lambda s: -s["exp"])[0]["band"]
    med_days = round(statistics.median(days), 2) if days else None
    med_pace = round(statistics.median(paces), 2) if paces else None
    actions = []
    if med_days is not None:
        bar = "WEEKLY" if med_days <= WEEKLY_DAYS else "slower than weekly"
        actions.append("median win %gd (%s); bar is %.2f%%/day of the anchor"
                       % (med_days, bar, TARGET_PCT / WEEKLY_DAYS))
    if fastest:
        actions.append("the paying shape is %s — fire it when it appears, "
                       "ahead of unproven families" % fastest)
    if best_hour:
        actions.append("%s is the paying window — prefer entries there when "
                       "the tape is offering moves" % best_hour)
    if med_pace is not None:
        actions.append("current pace %g%%/day implies a win every %sd"
                       % (med_pace,
                          round(TARGET_PCT / med_pace, 2) if med_pace > 0 else "n/a"))
    return {"schema": SCHEMA, "contests": len(rows),
            "median_days": med_days,
            "best_days": round(min(days), 2) if days else None,
            "median_pace_pct_per_day": med_pace,
            "weekly_bar": bool(med_days is not None and med_days <= WEEKLY_DAYS),
            "one_day_sprint": bool(med_days is not None and med_days <= DAILY_DAYS),
            "fastest_family": fastest, "best_hour": best_hour,
            "next_actions": actions}


def report_win(*, contest_id="", start_balance=0.0, contest_size=None,
               final_balance=0.0, won_at=None, closes=None, closes_path=None,
               report_path=None, playbook_path=None) -> dict:
    """Grade ONE finished contest and persist the lesson. Never raises on a
    thin or messy ledger: an empty window still records the win and its pace,
    it just cannot advise on shapes it never saw."""
    if contest_size is not None and not start_balance:
        start_balance = contest_size
    start_bal = _num(start_balance) or 0.0
    final_bal = _num(final_balance) or 0.0
    began = _ts(contest_id)
    ended = _ts(won_at) or datetime.now().astimezone()
    if closes is not None:
        rows = closes
    else:
        rows = _dl.load_closes(
            closes_path or Path(__file__).parent / "contest_trades.jsonl")
    rows = window_closes(rows, began, ended)

    gain_pct = (round(100.0 * (final_bal / start_bal - 1.0), 4)
                if start_bal > 0 else None)
    elapsed_s = None
    if began is not None:
        try:
            elapsed_s = max((ended - began).total_seconds(), 0.0)
        except Exception:
            elapsed_s = None
    days = round(elapsed_s / 86400.0, 4) if elapsed_s else None
    pace = (round(gain_pct / days, 4)
            if (gain_pct is not None and days) else None)

    fams = list(_family_rows(rows).values())
    hours = list(_hour_rows(rows).values())
    exits = list(_exit_rows(rows).values())
    hold = _hold_rows(rows)
    nets = [_num(r.get("pnl_net")) for r in rows
            if _num(r.get("pnl_net")) is not None]
    overall = _stats(nets)
    bal = [_num(r.get("balance_after")) for r in rows
           if _num(r.get("balance_after")) is not None]
    deepest = (round(min(100.0 * (min(bal) / start_bal - 1.0), 0.0), 3)
               if (bal and start_bal > 0) else None)

    lessons = []
    for f in _earned(fams)[:2]:
        lessons.append("fire %s: n=%d exp $%+.2f net $%+.2f"
                       % (f["family"], f["n"], f["exp"], f["net"]))
    if hold["winners_min"] is not None:
        lessons.append("winners held %g min median" % hold["winners_min"]
                       + (" vs losers %g" % hold["losers_min"]
                          if hold["losers_min"] is not None else ""))
    if pace is not None:
        lessons.append("pace %g%%/day — weekly bar %s, one-day sprint %s"
                       % (pace, "MET" if days <= WEEKLY_DAYS else "missed",
                          "MET" if days <= DAILY_DAYS else "missed"))
    mistakes = []
    for f in _bleeding(fams)[:2]:
        mistakes.append("%s bled $%+.2f over %d closes (exp $%+.2f)"
                        % (f["family"], f["net"], f["n"], f["exp"]))
    for e in _bleeding(exits)[:1]:
        mistakes.append("exit '%s' bled $%+.2f over %d closes"
                        % (e["exit"], e["net"], e["n"]))
    if deepest is not None and deepest <= -2.0:
        mistakes.append("book dipped %g%% of the anchor — close to the -3%% "
                        "line; exits were late somewhere" % deepest)

    rec = {
        "schema": SCHEMA,
        "contest_id": contest_id,
        "won_at": ended.isoformat(),
        "start_balance": round(start_bal, 2),
        "final_balance": round(final_bal, 2),
        "gain_pct": gain_pct,
        "elapsed_s": elapsed_s,
        "days": days,
        "pace_pct_per_day": pace,
        "bars": {"weekly": bool(days is not None and days <= WEEKLY_DAYS),
                 "one_day_sprint": bool(days is not None and days <= DAILY_DAYS)},
        "trades": overall,
        "drawdown": {
            "deepest_pct": deepest,
            "buffer_pct": (round(100.0 * (start_bal - min(bal)) / start_bal, 3)
                           if (bal and start_bal > 0) else None)},
        "hold": hold,
        "families": sorted(fams, key=lambda f: -f["net"]),
        "hours": sorted(hours, key=lambda h: -h["net"]),
        "exits": sorted(exits, key=lambda e: -e["net"]),
        "lessons": lessons,
        "mistakes": mistakes,
    }
    rec["playbook"] = build_playbook(load_reports(report_path) + [rec])

    try:
        p = Path(report_path or REPORT_FILE)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        pb = Path(playbook_path or PLAYBOOK_FILE)
        tmp = pb.with_suffix(pb.suffix + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(rec["playbook"], fh, indent=1, sort_keys=True)
        tmp.replace(pb)
    except Exception as exc:                     # persistence is best-effort
        rec["persist_error"] = str(exc)
    return rec


def playbook(path=None):
    try:
        with open(str(path or PLAYBOOK_FILE), "r", encoding="utf-8") as fh:
            doc = json.load(fh)
        return doc if isinstance(doc, dict) else build_playbook([])
    except Exception:
        return build_playbook([])


def report_text(rec) -> str:
    if not isinstance(rec, dict):
        return "no report"
    d = rec.get("days")
    pace = rec.get("pace_pct_per_day")
    t = rec.get("trades") or {}
    dd = (rec.get("drawdown") or {}).get("deepest_pct")
    bits = ["contest %s WON%s" % (rec.get("contest_id") or "?",
                                  " in %gd" % d if d is not None
                                  else " (start stamp unreadable)"),
            "$%s -> $%s (+%.2f%%)" % (format(rec.get("start_balance", 0), ",.2f"),
                                      format(rec.get("final_balance", 0), ",.2f"),
                                      rec.get("gain_pct") or 0.0),
            ("%g%%/day" % pace) if pace is not None else "pace n/a",
            "%d trades, %s%% win, exp $%+.2f" % (t.get("n", 0),
                                                 t.get("win_rate", 0),
                                                 t.get("exp", 0.0)),
            ("deepest %g%%" % dd) if dd is not None else "deepest n/a"]
    return " | ".join(bits)


def playbook_text(doc) -> str:
    if not isinstance(doc, dict) or not doc.get("contests"):
        return "no won contest on record yet — the first paycheck starts it"
    bits = ["%d contest(s) on record" % doc["contests"],
            "median %sd" % doc.get("median_days"),
            "best %sd" % doc.get("best_days"),
            "pace %s%%/day" % doc.get("median_pace_pct_per_day")]
    if doc.get("fastest_family"):
        bits.append("fastest %s" % doc["fastest_family"])
    if doc.get("best_hour"):
        bits.append("best window %s" % doc["best_hour"])
    bits.append("weekly bar " + ("MET" if doc.get("weekly_bar") else "not yet")
                + ", one-day sprint "
                + ("MET" if doc.get("one_day_sprint") else "not yet"))
    return " | ".join(bits)


# ── CONSOLE ROWS (Nov 11) ────────────────────────────────────────────
# The plate renders these verbatim; keeping the wording here means the log,
# the console and the tests can never drift into three different stories.

def playbook_rows(doc) -> list[str]:
    """Two lines: the standing record, and the bar the next win is judged by."""
    if not isinstance(doc, dict) or not doc.get("contests"):
        return ["no won contest on record yet — the first paycheck writes "
                "the first report",
                "the bar: +12% inside 7 days (1.71%/day) — or inside 1 day "
                "at 12%/day, when the tape offers it"]
    nxt = (doc.get("next_actions") or ["—"])[0]
    return [playbook_text(doc),
            "bars — weekly %s · one-day sprint %s · next: %s" % (
                "MET" if doc.get("weekly_bar") else "not yet",
                "MET" if doc.get("one_day_sprint") else "not yet", nxt)]


def contest_rows(rec, *, max_lessons=3, max_mistakes=2) -> list[str]:
    """One graded contest: the headline, then what paid and what bled."""
    if not isinstance(rec, dict):
        return []
    rows = [report_text(rec)]
    rows += ["✓ " + s for s in (rec.get("lessons") or [])[:max_lessons]]
    rows += ["✗ " + s for s in (rec.get("mistakes") or [])[:max_mistakes]]
    return rows


def history_rows(reports, limit=8) -> list[str]:
    """Newest first, one line per graded contest."""
    return [report_text(r) for r in list(reports or [])[-int(limit):][::-1]]
