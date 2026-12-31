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
LOSS_REPORT_FILE = Path(__file__).parent / "contest_loss_reports.jsonl"
LOSS_PLAYBOOK_FILE = Path(__file__).parent / "contest_loss_playbook.json"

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
    elif closes_path:
        rows = _dl.load_closes(closes_path)
    else:
        import live_trade_feed as _ltf
        rows = _ltf.load_closes(applied_only=True)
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


def _pair_rows(rows):
    groups = {}
    for r in rows:
        net = _num(r.get("pnl_net"))
        if net is None:
            continue
        groups.setdefault(str(r.get("pair") or "?"), []).append(net)
    return [dict(_stats(vals), pair=pair) for pair, vals in groups.items()]


def _duplicate_closes(rows):
    """Closes that share pair, entry and size inside one contest.

    Two closes for one position means the account was charged twice for it
    (the racer watch row and the racer's own ledger row are the known case).
    Reported, never silently dropped.
    """
    groups = {}
    for r in rows:
        pair = str(r.get("pair") or "?")
        entry = _num(r.get("entry"))
        size = _num(r.get("size"))
        if entry is None or size is None or size <= 0:
            continue
        groups.setdefault((pair, round(entry, 10), round(size, 10)), []).append(r)
    out = []
    for (pair, entry, size), grp in groups.items():
        if len(grp) < 2:
            continue
        kinds = [str(x.get("closed_by") or "").lower() for x in grp]
        # the racer double close is the known class: one watch/system close and
        # one racer close on the same entry and size. Same-price re-entries
        # (both getout) are ordinary trades, not a double count.
        if not (any(k.startswith("racer_") for k in kinds)
                and any(not k.startswith("racer_") for k in kinds)):
            continue
        out.append({
            "pair": pair, "entry": entry, "size": size,
            "closes": len(grp),
            "net": round(sum(_num(x.get("pnl_net")) or 0.0 for x in grp), 2),
            "at": [str(x.get("sold_at") or "") for x in grp],
            "closed_by": [str(x.get("closed_by") or "") for x in grp],
        })
    return sorted(out, key=lambda d: d["net"])


def _row_brief(r):
    if not isinstance(r, dict):
        return None
    return {
        "sold_at": r.get("sold_at"),
        "pair": r.get("pair"),
        "entry": r.get("entry"),
        "exit": r.get("exit"),
        "size": r.get("size"),
        "pnl_net": r.get("pnl_net"),
        "closed_by": r.get("closed_by"),
        "exit_reason": str(r.get("exit_reason") or "")[:180],
    }


def report_loss(*, contest_id="", tier=None, start_balance=0.0,
                final_balance=0.0, contest_high=None, death_line=None,
                lost_at=None, closes=None, closes_path=None,
                report_path=None, playbook_path=None) -> dict:
    """Grade ONE lost contest: what fell below the line, what caused it,
    and what the next contest should avoid. Never raises on a thin ledger."""
    start_bal = _num(start_balance) or 0.0
    final_bal = _num(final_balance) or 0.0
    began = _ts(contest_id)
    ended = _ts(lost_at) or datetime.now().astimezone()
    if closes is not None:
        rows = closes
    elif closes_path:
        rows = _dl.load_closes(closes_path)
    else:
        import live_trade_feed as _ltf
        rows = _ltf.load_closes(applied_only=True)
    rows = window_closes(rows, began, ended)

    loss_usd = round(final_bal - start_bal, 2)
    loss_pct = (round(100.0 * (final_bal / start_bal - 1.0), 4)
                if start_bal > 0 else None)
    elapsed_s = None
    if began is not None:
        try:
            elapsed_s = max((ended - began).total_seconds(), 0.0)
        except Exception:
            elapsed_s = None
    days = round(elapsed_s / 86400.0, 4) if elapsed_s else None

    fams = list(_family_rows(rows).values())
    hours = list(_hour_rows(rows).values())
    exits = list(_exit_rows(rows).values())
    hold = _hold_rows(rows)
    pairs = sorted(_pair_rows(rows), key=lambda p: p["net"])
    closes_sorted = sorted(
        [r for r in rows if _ts(r.get("sold_at")) is not None],
        key=lambda r: _ts(r.get("sold_at")))
    nets = [_num(r.get("pnl_net")) for r in rows
            if _num(r.get("pnl_net")) is not None]
    overall = _stats(nets)
    wins = [_num(r.get("pnl_net")) for r in rows
            if (_num(r.get("pnl_net")) or 0) > 0]
    losses = [_num(r.get("pnl_net")) for r in rows
              if (_num(r.get("pnl_net")) or 0) < 0]
    gross = sum(_num(r.get("pnl_gross")) or 0.0 for r in rows)
    fees = sum(_num(r.get("cost_rt")) or 0.0 for r in rows)
    largest_loss = min(
        (r for r in rows if _num(r.get("pnl_net")) is not None),
        key=lambda r: _num(r.get("pnl_net")) or 0.0, default=None)
    largest_loss = _row_brief(largest_loss)
    largest_win_row = max(
        (r for r in rows if _num(r.get("pnl_net")) is not None),
        key=lambda r: _num(r.get("pnl_net")) or 0.0, default=None)
    largest_win = _row_brief(largest_win_row)

    bal = [_num(r.get("balance_after")) for r in rows
           if _num(r.get("balance_after")) is not None]
    high = (_num(contest_high) if _num(contest_high) is not None
            else (max([start_bal] + bal) if bal else start_bal))
    deepest = (round(min(100.0 * (min(bal) / start_bal - 1.0), 0.0), 3)
               if (bal and start_bal > 0) else None)
    peak_gain = (round(100.0 * (high / start_bal - 1.0), 4)
                 if start_bal > 0 else None)
    giveback = (round(100.0 * (final_bal / high - 1.0), 4)
                if high > 0 else None)
    death = (_num(death_line) if _num(death_line) is not None
             else round(start_bal * 0.97, 2))

    # first close that put the running balance at/below the death line
    crossed_by = None
    crossed_at = None
    crossed_idx = None
    running = start_bal
    for i, r in enumerate(closes_sorted):
        net = _num(r.get("pnl_net")) or 0.0
        running += net
        if death and running <= death:
            crossed_by = _row_brief(r)
            crossed_by["balance_after"] = round(running, 2)
            crossed_at = r.get("sold_at")
            crossed_idx = i
            break
    post = closes_sorted[(crossed_idx + 1):] if crossed_idx is not None else []
    closes_after_line = len(post)
    net_after_line = round(sum(_num(r.get("pnl_net")) or 0.0 for r in post), 2)
    duplicates = _duplicate_closes(rows)

    top_loss_pairs = pairs[:5]
    top_loss_exits = sorted(exits, key=lambda e: e["net"])[:5]

    bits = ["Lost $%s (%+.2f%%) from $%s to $%s; death line $%s."
            % (format(abs(loss_usd), ",.2f"), loss_pct or 0.0,
               format(start_bal, ",.2f"), format(final_bal, ",.2f"),
               format(death, ",.2f"))]
    if crossed_by:
        bits.append("Crossed the line at %s on %s (%s %+.2f, %s)."
                    % (crossed_at, crossed_by.get("pair"),
                       crossed_by.get("closed_by") or "close",
                       _num(crossed_by.get("pnl_net")) or 0.0,
                       (crossed_by.get("exit_reason") or "")[:90]))
    if largest_loss and (_num(largest_loss.get("pnl_net")) or 0.0) < 0:
        bits.append("Largest single loss: %s %+.2f (%s)."
                    % (largest_loss.get("pair"),
                       _num(largest_loss.get("pnl_net")) or 0.0,
                       largest_loss.get("closed_by") or "close"))
    if top_loss_pairs and top_loss_pairs[0]["net"] < 0:
        p0 = top_loss_pairs[0]
        bits.append("Worst pair: %s $%+.2f over %d closes."
                    % (p0["pair"], p0["net"], p0["n"]))
    if fees:
        bits.append("Fees $%.2f." % fees)
    for dup in duplicates[:2]:
        bits.append("POSSIBLE DOUBLE COUNT: %s has %d closes at entry %s, "
                    "size $%s (net $%+.2f; %s)."
                    % (dup["pair"], dup["closes"], dup["entry"],
                       format(dup["size"], ",.2f"), dup["net"],
                       ", ".join(dup["closed_by"])))
    cause_summary = " ".join(bits)
    cause = {
        "summary": cause_summary,
        "loss_usd": loss_usd,
        "loss_pct": loss_pct,
        "crossed_at": crossed_at,
        "crossed_by": crossed_by,
        "closes_after_line": closes_after_line,
        "net_after_line": net_after_line,
        "largest_loss": largest_loss,
        "largest_win": largest_win,
        "top_loss_pairs": top_loss_pairs,
        "top_loss_exits": top_loss_exits,
        "duplicate_closes": duplicates,
        "fees_usd": round(fees, 2),
        "gross_usd": round(gross, 2),
        "peak_gain_pct": peak_gain,
        "giveback_pct": giveback,
    }

    lessons = []
    best_fam = sorted([f for f in fams if f["n"] >= MIN_ROWS],
                      key=lambda f: -f["net"])
    for f in [f for f in best_fam if f["net"] > 0][:2]:
        lessons.append("only %s paid: n=%d exp $%+.2f net $%+.2f"
                       % (f["family"], f["n"], f["exp"], f["net"]))
    if hold["winners_min"] is not None:
        lessons.append("winners held %g min median" % hold["winners_min"]
                       + (" vs losers %g" % hold["losers_min"]
                          if hold["losers_min"] is not None else ""))
    if peak_gain is not None and peak_gain > 0:
        lessons.append("peak +%.2f%% of start; gave back %.2f%% from the peak"
                       % (peak_gain, giveback or 0.0))

    mistakes = []
    if largest_loss and (_num(largest_loss.get("pnl_net")) or 0.0) < 0:
        mistakes.append("one close lost $%+.2f on %s (%s) — the death line "
                        "is -3%% of start"
                        % (_num(largest_loss.get("pnl_net")) or 0.0,
                           largest_loss.get("pair"),
                           largest_loss.get("closed_by") or "close"))
    for p in [p for p in pairs if p["n"] >= MIN_ROWS and p["net"] < 0][:2]:
        mistakes.append("%s bled $%+.2f over %d closes (exp $%+.2f)"
                        % (p["pair"], p["net"], p["n"], p["exp"]))
    for f in _bleeding(fams)[:2]:
        mistakes.append("%s bled $%+.2f over %d closes (exp $%+.2f)"
                        % (f["family"], f["net"], f["n"], f["exp"]))
    for e in _bleeding(exits)[:1]:
        mistakes.append("exit '%s' bled $%+.2f over %d closes"
                        % (e["exit"], e["net"], e["n"]))
    if fees > 0 and start_bal > 0 and fees / start_bal >= 0.003:
        mistakes.append("fees $%.2f = %.2f%% of the start"
                        % (fees, 100.0 * fees / start_bal))
    for dup in duplicates[:2]:
        mistakes.append("%s closed %d times at the same entry and size — "
                        "possible double count ($%+.2f)"
                        % (dup["pair"], dup["closes"], dup["net"]))

    rec = {
        "schema": SCHEMA,
        "result": "lost",
        "contest_id": contest_id,
        "tier": tier,
        "lost_at": ended.isoformat(),
        "start_balance": round(start_bal, 2),
        "final_balance": round(final_bal, 2),
        "contest_high": round(high, 2),
        "death_line": death,
        "loss_usd": loss_usd,
        "loss_pct": loss_pct,
        "elapsed_s": elapsed_s,
        "days": days,
        "peak_gain_pct": peak_gain,
        "giveback_pct": giveback,
        "gross_usd": round(gross, 2),
        "fees_usd": round(fees, 2),
        "avg_win_usd": round(sum(wins) / len(wins), 2) if wins else None,
        "avg_loss_usd": round(sum(losses) / len(losses), 2) if losses else None,
        "trades": overall,
        "drawdown": {
            "deepest_pct": deepest,
            "buffer_pct": (round(100.0 * (start_bal - min(bal)) / start_bal, 3)
                           if (bal and start_bal > 0) else None)},
        "hold": hold,
        "families": sorted(fams, key=lambda f: -f["net"]),
        "hours": sorted(hours, key=lambda h: -h["net"]),
        "exits": sorted(exits, key=lambda e: -e["net"]),
        "pairs": pairs,
        "duplicate_closes": duplicates,
        "cause": cause,
        "lessons": lessons,
        "mistakes": mistakes,
    }
    rec["playbook"] = build_loss_playbook(load_loss_reports(report_path) + [rec])
    try:
        p = Path(report_path or LOSS_REPORT_FILE)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        pb = Path(playbook_path or LOSS_PLAYBOOK_FILE)
        tmp = pb.with_suffix(pb.suffix + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(rec["playbook"], fh, indent=1, sort_keys=True)
        tmp.replace(pb)
    except Exception as exc:                     # persistence is best-effort
        rec["persist_error"] = str(exc)
    return rec


def load_loss_reports(path=None):
    rows = []
    try:
        with open(str(path or LOSS_REPORT_FILE), "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    doc = json.loads(line)
                except Exception:
                    continue
                if isinstance(doc, dict):
                    rows.append(doc)
    except Exception:
        return rows
    return rows


def build_loss_playbook(reports):
    rows = [r for r in (reports or []) if isinstance(r, dict)]
    if not rows:
        return {"schema": SCHEMA, "contests": 0, "median_days": None,
                "median_loss_pct": None, "worst_loss_pct": None,
                "most_common_loss_pair": None, "most_common_exit": None,
                "double_count_contests": 0, "total_fees": 0.0,
                "next_actions": ["no lost contest on record yet"]}
    days = [float(r["days"]) for r in rows if _num(r.get("days")) is not None]
    pcts = [float(r["loss_pct"]) for r in rows
            if _num(r.get("loss_pct")) is not None]
    pair_counts, exit_counts = {}, {}
    dup_contests = 0
    for r in rows:
        cause = r.get("cause") if isinstance(r.get("cause"), dict) else {}
        for p in (cause.get("top_loss_pairs") or [])[:1]:
            if isinstance(p, dict) and (_num(p.get("net")) or 0) < 0:
                pair_counts[p.get("pair")] = pair_counts.get(p.get("pair"), 0) + 1
        for e in (cause.get("top_loss_exits") or [])[:1]:
            if isinstance(e, dict) and (_num(e.get("net")) or 0) < 0:
                exit_counts[e.get("exit")] = exit_counts.get(e.get("exit"), 0) + 1
        if cause.get("duplicate_closes") or r.get("duplicate_closes"):
            dup_contests += 1
    actions = []
    if days:
        actions.append("median loss took %gd" % statistics.median(days))
    if dup_contests:
        actions.append("%d lost contest(s) had a position closed twice at the "
                       "same entry and size — check the double count first"
                       % dup_contests)
    if pair_counts:
        actions.append("most common worst pair: %s"
                       % sorted(pair_counts.items(), key=lambda kv: -kv[1])[0][0])
    if exit_counts:
        actions.append("most common worst exit: %s"
                       % sorted(exit_counts.items(), key=lambda kv: -kv[1])[0][0])
    return {"schema": SCHEMA, "contests": len(rows),
            "median_days": round(statistics.median(days), 2) if days else None,
            "median_loss_pct": round(statistics.median(pcts), 4) if pcts else None,
            "worst_loss_pct": round(min(pcts), 4) if pcts else None,
            "most_common_loss_pair": (sorted(pair_counts.items(),
                                             key=lambda kv: -kv[1])[0][0]
                                      if pair_counts else None),
            "most_common_exit": (sorted(exit_counts.items(),
                                        key=lambda kv: -kv[1])[0][0]
                                 if exit_counts else None),
            "double_count_contests": dup_contests,
            "total_fees": round(sum(_num(r.get("fees_usd")) or 0.0
                                    for r in rows), 2),
            "next_actions": actions}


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
    result = str(rec.get("result") or "won").strip().lower()
    if result in ("lost", "loss", "dead"):
        bits = ["contest %s LOST%s" % (rec.get("contest_id") or "?",
                                            " in %gd" % d if d is not None
                                            else " (start stamp unreadable)"),
                "$%s -> $%s (%+.2f%%)" % (
                    format(rec.get("start_balance", 0), ",.2f"),
                    format(rec.get("final_balance", 0), ",.2f"),
                    rec.get("loss_pct") or 0.0),
                "death $%s" % format(rec.get("death_line") or 0, ",.2f"),
                "%d trades, %s%% win, exp $%+.2f" % (t.get("n", 0),
                                                     t.get("win_rate", 0),
                                                     t.get("exp", 0.0)),
                ("deepest %g%%" % dd) if dd is not None else "deepest n/a"]
        cause = rec.get("cause")
        if isinstance(cause, dict) and cause.get("summary"):
            bits.append(str(cause["summary"]))
        return " | ".join(bits)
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
