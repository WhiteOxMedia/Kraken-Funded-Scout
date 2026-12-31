"""THE OVERWATCH OPTIMIZER — live pace forecast + result-driven tuning.

The weekly projection answers "is the measured edge enough?" This module is
the part that *acts* on the answer. After every applied close it:

  * recomputes the current ETA from the contest's realized closes;
  * publishes the required ETA (the deadline) and the required daily pace;
  * grades every change it makes, and UNDOES a change whose closes lose money;
  * moves the entry-confidence gate, the take goal AND the size BOTH ways:
    three losses -> smaller and pickier; three wins -> bigger and earlier.

RENAMED Dec 11 (user rule: "the overwatch is an optimizer, not a restrictor"):
this module was `overwatch_governor`. It is not a brake: the pace may rise.
It never pauses or suspends trading. Every change carries its own `result`
column (closes after it, the money they made) and a verdict of kept or
reverted. The CURRENT EDGE plate is today's applied closes (contest
timezone); a thin day is published as LOW confidence rather than padded with
old closes. The scanner reads ``confidence_bias_points`` at entry,
``goal_bias_pct`` when it stamps a new watch goal, and ``size_multiplier()``
when it sizes the buy.

Pure build_snapshot() is the test seam. refresh() writes the state atomically.
"""
from __future__ import annotations

import json
import math
import os
import statistics
from datetime import datetime, timedelta
from pathlib import Path

SCHEMA = 1
LOSS_STREAK_TRIGGER = 3
CONFIDENCE_STEP = 1.0          # one point at a time, never a cliff
GOAL_STEP_PCT = 0.05           # 0.05 percentage point at a time
CONFIDENCE_MIN = -5.0
CONFIDENCE_MAX = 5.0
GOAL_MIN_PCT = -0.50
GOAL_MAX_PCT = 0.50
# SIZE IS A LEVER TOO (Dec 11): the optimizer may take less risk and MORE risk.
SIZE_STEP = 0.10
SIZE_MIN = 0.50
SIZE_MAX = 1.50
# CAUSAL PLATE TUNING (2026-12-21): gate quality and window payer ratio feed
# the entry gate and size only when their existing dials are ON.  Small
# steps, never raise size above the base, rollback by setting the dial to 0.
GATE_QUALITY_CONF_STEP = 0.5
GATE_QUALITY_SIZE_MULT = 0.9
PAYER_RATIO_CONF_STEP = 0.5
CAPTURE_RATIO_CONF_STEP = 0.5
CAPTURE_RATIO_SIZE_FLOOR = 0.8
RESULT_MIN_CLOSES = 3        # closes after a change before it is graded
ADJUSTMENTS_KEPT = 500       # the state keeps its whole recent history
# The state path resolves through SCOUT_OVERWATCH_STATE so the twin and the
# paper runners keep their own state; unset = the live file, unchanged.
STATE_FILE = Path(os.environ.get("SCOUT_OVERWATCH_STATE")
                  or Path(__file__).with_name("overwatch_state.json"))
DEFAULT_STOP_PCT = 2.5
DEFAULT_GOAL_PCT = 1.9


def _ca():
    import contest_account as ca
    return ca


def _learner():
    import overwatch_learner as learner
    return learner


def _hindsight():
    import overwatch_hindsight as hindsight
    return hindsight


def _hindsight_after_refresh(snap):
    hs = _hindsight()
    adj = (snap or {}).get("adjustment")
    if adj:
        try:
            new_conf = float(adj.get("confidence_bias_points") or 0.0)
            new_goal = float(adj.get("goal_bias_pct") or 0.0)
            new_size = float(adj.get("size_mult") or 1.0)
            changes = [
                {"field": "confidence_bias_points",
                 "from": round(new_conf - float(adj.get("confidence_delta") or 0.0), 3),
                 "to": round(new_conf, 3)},
                {"field": "goal_bias_pct",
                 "from": round(new_goal - float(adj.get("goal_delta_pct") or 0.0), 4),
                 "to": round(new_goal, 4)},
                {"field": "size_mult",
                 "from": round(new_size - float(adj.get("size_delta") or 0.0), 4),
                 "to": round(new_size, 4)},
            ]
            hs.record_change(
                source="overwatch_micro_adjust",
                reason=adj.get("reason") or "micro adjustment",
                changes=changes,
                at=adj.get("at"),
                key=(f"micro:{adj.get('at')}:"
                     f"{adj.get('close') or ''}"),
            )
        except Exception:
            pass
    hs.grade_due()


def _clamp(value, low, high):
    return max(low, min(high, float(value)))


def _state_path() -> Path:
    from live_state_guard import resolve_path
    return resolve_path("SCOUT_OVERWATCH_STATE", "overwatch_state.json",
                        explicit=STATE_FILE)


def _load_prior(path=None):
    try:
        target = Path(path) if path else _state_path()
        doc = json.loads(target.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _ow_replace(tmp, target):
    """Replace target with tmp, retrying Windows reader/writer contention."""
    import time as _time
    for attempt in range(5):
        try:
            os.replace(tmp, target)
            return
        except OSError as exc:
            transient = (getattr(exc, "winerror", None) in (5, 32)
                         or getattr(exc, "errno", None) in (13, 32))
            if not transient or attempt == 4:
                raise
            _time.sleep(0.05 * (2 ** attempt))


def _save_prior(doc, path=None):
    target = Path(path) if path else _state_path()
    tmp = str(target) + f".tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    _ow_replace(tmp, target)


def _start_balance(acct) -> float:
    """The contest's starting balance, under ITS owner's name (Dec 11).

    contest_account owns this fact as `contest_size`; `start_balance` is the
    legacy name kept in old state files. Reading only the legacy key made the
    live account (which has `contest_size`) read 0.0 — the optimizer then
    built a checkpoint ladder from zero.
    """
    try:
        return float(acct.get("start_balance") or acct.get("contest_size") or 0.0)
    except (TypeError, ValueError, AttributeError):
        return 0.0


def _contest_start(acct):
    try:
        start = datetime.fromisoformat(
            str(acct.get("contest_id") or "").replace("Z", "+00:00"))
        if start.tzinfo is None:
            start = start.replace(tzinfo=_ca().MST)
        return start
    except (TypeError, ValueError):
        return None


def _read_rows(ca, trades_path=None):
    """Applied close rows from the one canonical live trade feed.

    An explicit trades_path keeps the legacy single-file read (tools/tests);
    the live path uses the canonical deduped feed instead of reading only
    contest_trades.jsonl.
    """
    if trades_path is not None:
        if hasattr(ca, "_rolling_trade_rows"):
            return ca._rolling_trade_rows(trades_path)
        path = Path(trades_path)
    else:
        try:
            import live_trade_feed as _ltf
            raw = _ltf.load_closes(applied_only=True)
            rows = []
            for row in raw:
                if not isinstance(row, dict) or row.get("applied") is not True:
                    continue
                if row.get("pnl_net") is None or not row.get("sold_at"):
                    continue
                ts = datetime.fromisoformat(
                    str(row["sold_at"]).replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=ca.MST)
                row["_ts"] = ts
                row["_net"] = float(row["pnl_net"])
                rows.append(row)
            return sorted(rows, key=lambda r: r["_ts"])
        except Exception as exc:
            try:
                import wire_health as _wh_ow
                _wh_ow.raise_alert("live_trades.jsonl",
                                   f"optimizer feed read failed: {exc}",
                                   gate="overwatch_optimizer")
            except Exception:
                pass
            return []
    if hasattr(ca, "_rolling_trade_rows"):
        return ca._rolling_trade_rows(trades_path)
    if trades_path is None:
        old_state = getattr(ca, "STATE_FILE", "contest_account.json")
        path = Path(old_state).with_name("contest_trades.jsonl")
    rows = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                if not isinstance(row, dict) or row.get("applied") is not True:
                    continue
                if row.get("pnl_net") is None or not row.get("sold_at"):
                    continue
                ts = datetime.fromisoformat(
                    str(row["sold_at"]).replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=ca.MST)
                row["_ts"] = ts
                row["_net"] = float(row["pnl_net"])
                rows.append(row)
            except (TypeError, ValueError, OverflowError):
                continue
    except OSError:
        return []
    return sorted(rows, key=lambda r: r["_ts"])


def _window_stats(rows, remaining):
    """Local rolling stats so the governor works with every account copy."""
    n = len(rows)
    if not n:
        return {"n": 0, "mean_net": None, "rate_per_day": None,
                "eta_days": None, "significant": False}
    net = sum(float(r["_net"]) for r in rows)
    mean = net / n
    span = ((rows[-1]["_ts"] - rows[0]["_ts"]).total_seconds() / 86400.0
            if n > 1 else None)
    rate = net / span if span and span > 0 else None
    eta = remaining / rate if rate and rate > 0 else None
    significant = False
    if n > 1:
        sd = statistics.stdev(float(r["_net"]) for r in rows)
        se = sd / (n ** 0.5)
        significant = bool(mean - 1.96 * se > 0 or mean + 1.96 * se < 0)
    return {"n": n, "net": round(net, 2), "mean_net": round(mean, 4),
            "rate_per_day": round(rate, 4) if rate is not None else None,
            "closes_per_day": (round(n / span, 4)
                               if span and span > 0 else None),
            "eta_days": round(eta, 2) if eta is not None else None,
            "significant": significant}


def _today_rows(rows, now):
    """Closes stamped TODAY in the contest's own timezone."""
    try:
        today = now.astimezone(_ca().MST).date()
        return [r for r in (rows or [])
                if r.get("_ts") is not None
                and r["_ts"].astimezone(_ca().MST).date() == today]
    except (AttributeError, TypeError, ValueError, OverflowError):
        return []


def _day_edge(rows):
    """Today's realized edge, in the same units as the rolling edge."""
    nets = [float(r["_net"]) for r in (rows or [])
            if r.get("_net") is not None]
    if not nets:
        return {"n": 0, "net": 0.0, "mean": None,
                "wins": 0, "losses": 0}
    wins = sum(1 for x in nets if x > 0)
    return {"n": len(nets), "net": round(sum(nets), 2),
            "mean": round(sum(nets) / len(nets), 4),
            "wins": wins, "losses": len(nets) - wins}


def _reconcile(acct, contest_rows, today_rows, now):
    """Explain today's edge against the account's since-start balance.

    The ledger's applied closes are rounded to cents; contest_account's
    current_balance can carry fractions.  This block makes the two visible
    side by side and names the residual instead of leaving the operator to
    wonder which number is wrong.
    """
    start = _start_balance(acct)
    current = float(acct.get("current_balance") or 0.0)
    account_net = current - start if start > 0 and current > 0 else None
    today_ids = {id(r) for r in (today_rows or [])}
    prior = [r for r in (contest_rows or []) if id(r) not in today_ids]
    today_net = sum(float(r.get("_net") or 0.0) for r in (today_rows or []))
    prior_net = sum(float(r.get("_net") or 0.0) for r in prior)
    ledger_net = today_net + prior_net
    rounding = ((account_net - ledger_net)
                if account_net is not None else None)
    by_day: dict[str, dict] = {}
    for r in prior:
        try:
            day = r["_ts"].astimezone(_ca().MST).date().isoformat()
        except (AttributeError, TypeError, ValueError, OverflowError):
            day = "unknown"
        slot = by_day.setdefault(day, {"date": day, "n": 0, "net": 0.0})
        slot["n"] += 1
        slot["net"] += float(r.get("_net") or 0.0)
    prior_days = [{**v, "net": round(v["net"], 2)}
                  for v in sorted(by_day.values(), key=lambda x: x["date"])]
    # Grade each prior day with the SAME two-condition rule.  A first day has
    # no prior close and is not green; without this flag a +$18 opening day
    # was counted inside the next day's streak even though it never earned a
    # GREEN verdict.  The fixed target makes net>0 equivalent to both
    # conditions once a prior close exists.
    running = 0.0
    seen = False
    for day in prior_days:
        close = start + running
        day["prior_close_balance"] = round(close, 2)
        day["close_balance"] = round(close + float(day["net"]), 2)
        day["green"] = bool(seen and float(day["net"]) > 0)
        seen = True
        running += float(day["net"])
    prior_closes = [{"pair": r.get("pair"),
                     "net": round(float(r.get("_net") or 0.0), 2),
                     "sold_at": r.get("sold_at")}
                    for r in prior]
    note = None
    if rounding is not None and abs(rounding) <= 0.05:
        note = ("penny rounding: applied P&L is recorded in cents while the "
                "account balance carries fractions")
    elif rounding is not None:
        note = ("UNRECONCILED: account delta differs from applied closes by "
                f"${rounding:+.2f}")
    return {
        "date": now.astimezone(_ca().MST).date().isoformat(),
        "account_start": round(start, 2),
        "account_current": round(current, 2),
        "account_net": (round(account_net, 2)
                        if account_net is not None else None),
        "today_net": round(today_net, 2),
        "prior_net": round(prior_net, 2),
        "ledger_net": round(ledger_net, 2),
        "rounding": round(rounding, 2) if rounding is not None else None,
        "prior_days": prior_days,
        "prior_closes": prior_closes,
        "note": note,
    }


def _daily_goal(acct, remaining, days_left, today_net, *, today_n=0,
                reconciliation=None):
    """Daily profit step plus the user's green-day definition.

    A day is GREEN only when BOTH are true versus the prior contest day's
    close: the account balance is higher, and the dollar distance to +12% is
    smaller.  With a fixed target those two conditions usually move together,
    but both are published separately so the rule is never hidden in algebra.
    The streak counts consecutive green days ending today; speed is measured
    by consistency, not by a forced trade or a bigger position.
    """
    start = _start_balance(acct)
    current = float(acct.get("current_balance") or 0.0)
    win = float(_ca().win_line(acct))
    normal = max(0.0, (win - start) / 7.0)
    required = (remaining / days_left) if days_left > 0 else None
    today = float(today_net or 0.0)
    gap = (required - today) if required is not None else None
    progress = ((today / required) * 100.0
                if required and required > 0 else None)
    rec = reconciliation or {}
    prior_days = list(rec.get("prior_days") or [])
    prior_net = rec.get("prior_net")
    has_prior = bool(prior_days) and prior_net is not None
    prior_close = (start + float(prior_net)) if has_prior else None
    prior_remaining = (max(0.0, win - prior_close)
                       if prior_close is not None else None)
    balance_delta = (current - prior_close
                     if prior_close is not None else None)
    distance_delta = (remaining - prior_remaining
                      if prior_remaining is not None else None)
    balance_higher = (bool(balance_delta > 0)
                      if balance_delta is not None else None)
    distance_better = (bool(distance_delta < 0)
                       if distance_delta is not None else None)
    has_today = bool(today_n)
    green = bool(has_today and has_prior and balance_higher and distance_better)
    if not has_today:
        status = "NO CLOSES TODAY"
    elif not has_prior:
        status = "FIRST DAY"
    elif green:
        status = "GREEN"
    else:
        status = "RED"
    streak = 0
    if green:
        streak = 1
        for day in reversed(prior_days):
            if "green" in day:
                if not day.get("green"):
                    break
                streak += 1
            elif float(day.get("net") or 0.0) > 0:
                streak += 1
            else:
                break
    prior_date = prior_days[-1].get("date") if prior_days else None
    if status == "GREEN":
        note = ("green: balance above the prior close and the +12% distance "
                "is smaller; keep the streak")
    elif status == "RED":
        note = ("red: green needs BOTH a higher balance and a smaller +12% "
                "distance than the prior close")
    elif status == "FIRST DAY":
        note = "waiting for a prior contest day before grading green/red"
    else:
        note = "no applied close today yet; green/red is not judged"
    return {
        "target_pct": 12.0,
        "target_balance": round(win, 2),
        "remaining_usd": round(max(0.0, remaining), 2),
        "days_left": round(days_left, 2),
        "normal_daily_usd": round(normal, 2),
        "required_daily_usd": round(required, 2) if required is not None else None,
        "today_net": round(today, 2),
        "today_closes": int(today_n),
        "today_gap_usd": round(gap, 2) if gap is not None else None,
        "today_progress_pct": (round(progress, 1)
                               if progress is not None else None),
        "today_profit_positive": bool(today > 0),
        "today_meets_required_pace": (bool(today >= required)
                                      if required is not None else None),
        "prior_date": prior_date,
        "prior_close_balance": round(prior_close, 2)
        if prior_close is not None else None,
        "prior_remaining_usd": round(prior_remaining, 2)
        if prior_remaining is not None else None,
        "balance_now": round(current, 2),
        "balance_delta_usd": round(balance_delta, 2)
        if balance_delta is not None else None,
        "distance_delta_usd": round(distance_delta, 2)
        if distance_delta is not None else None,
        "balance_higher": balance_higher,
        "distance_better": distance_better,
        "green": green,
        "status": status,
        "streak_days": int(streak),
        "consistency_days": int(streak),
        "note": note,
    }


def _median_goal(rows):
    goals = [float(r.get("goal_pct")) for r in (rows or [])
             if r.get("goal_pct") not in (None, "")]
    return statistics.median(goals) if goals else DEFAULT_GOAL_PCT


def _loss_streak(rows):
    """Consecutive losses ending at the newest applied close."""
    streak = 0
    for row in reversed(rows or []):
        if float(row.get("_net") or 0.0) < 0:
            streak += 1
        else:
            break
    return streak


def _confidence(rolling):
    n = int(rolling.get("n") or 0)
    mean = rolling.get("mean_net")
    if n < 10:
        return "LOW"
    if mean is not None and float(mean) > 0 and rolling.get("significant"):
        return "HIGH"
    if n < 20:
        return "MEDIUM"
    return "NEGATIVE" if mean is not None and float(mean) < 0 else "MEDIUM"


def _checkpoint(acct, now, win, current):
    start = _contest_start(acct)
    if start is None:
        return {"available": False, "status": "NO CONTEST CLOCK"}
    elapsed = max(0.0, (now - start).total_seconds() / 86400.0)
    day = max(1, min(7, int(elapsed) + 1))
    start_bal = _start_balance(acct)
    required = round(start_bal + (win - start_bal) * day / 7.0, 2)
    gap = round(current - required, 2)
    return {
        "available": True,
        "day": day,
        "required_balance": required,
        "gap_usd": gap,
        "status": "AHEAD" if gap >= 0 else "BEHIND",
        "elapsed_days": round(elapsed, 3),
    }


def _roadmap(acct, now, current, win, remaining, days_left, rolling,
             checkpoint):
    """Point A -> point B: the weekly recovery path and its pace checkpoints.

    The fixed contest line may already be behind. The roadmap is the path the
    book can actually follow from HERE: required balance at each remaining
    checkpoint, the gain between checkpoints, and the two levers that can pay
    it -- realized mean per close and closes per day. It is arithmetic, not a
    promise; the thesis names the lever the governor is trying to move.
    """
    start = _contest_start(acct)
    if start is None or days_left <= 0:
        return {"available": False,
                "reason": "NO CONTEST CLOCK OR DEADLINE PASSED"}
    deadline = start + timedelta(days=7)
    start_bal = _start_balance(acct)
    normal_daily = max(0.0, (win - start_bal) / 7.0)
    required_daily = remaining / days_left if days_left > 0 else None
    extra_daily = (max(0.0, required_daily - normal_daily)
                   if required_daily is not None else None)
    n = int(rolling.get("n") or 0)
    mean = rolling.get("mean_net")
    mean = float(mean) if mean is not None else None
    cadence = rolling.get("closes_per_day")
    cadence = float(cadence) if cadence is not None else None

    steps = max(1, int(math.ceil(days_left)))
    path = []
    previous = current
    for i in range(1, steps + 1):
        due = min(now + timedelta(days=i), deadline)
        required = current + remaining * i / steps
        gain = required - previous
        path.append({
            "label": f"R{i}",
            "due": due.isoformat(),
            "due_short": due.strftime("%a %m/%d %H:%M"),
            "required_balance": round(required, 2),
            "gain_from_prev_usd": round(gain, 2),
            "share_of_remaining_pct": round(100.0 * i / steps, 1),
            "required_closes_at_recent_mean": (
                round(gain / mean, 2) if mean and mean > 0 else None),
            "required_mean_at_recent_cadence": (
                round(gain / cadence, 2) if cadence and cadence > 0 else None),
            "status": "NEXT" if i == 1 else "PATH",
        })
        previous = required
    next_cp = path[0] if path else None
    required_mean = (remaining / (cadence * days_left)
                     if cadence and cadence > 0 and days_left > 0 else None)
    required_closes = (remaining / (mean * days_left)
                       if mean and mean > 0 and days_left > 0 else None)

    blockers = []
    if n < 3:
        thesis = ("Sample too thin to theorize an edge path; follow the "
                  "checkpoint balances and let the scanner collect closes.")
        kind = "WAIT FOR SAMPLE"
    elif mean is None or mean <= 0:
        thesis = (f"No arithmetic path at the recent mean of "
                  f"${mean or 0.0:+,.2f}/close. The next checkpoint needs a "
                  f"positive mean; the governor's micro gate tune is the "
                  f"correction, not a pause.")
        kind = "TURNAROUND NEEDED"
        blockers.append("recent mean per close is not positive")
    elif cadence is None or cadence <= 0:
        thesis = "No measured closes-per-day cadence yet; the path is the checkpoint ladder alone."
        kind = "WAIT FOR CADENCE"
    elif required_mean is not None and mean >= required_mean:
        thesis = (f"Current edge ${mean:+,.2f}/close at {cadence:.2f} closes/day "
                  f"covers the ${required_mean:,.2f}/close requirement; hold the "
                  f"gate mix and let the checkpoints pace the week.")
        kind = "COVERED BY CURRENT EDGE"
    else:
        thesis = (f"Need ${required_mean:,.2f}/close at {cadence:.2f} closes/day; "
                  f"recent mean is ${mean:+,.2f}. Close the "
                  f"${max(0.0, required_mean - mean):,.2f}/trade gap through the "
                  f"gate micro-tune. At the recent mean, cadence would have to "
                  f"reach {required_closes:.2f} closes/day, so sharpening the "
                  f"edge is the smaller correction.")
        kind = "EDGE SHORT"
        blockers.append(
            f"required mean ${required_mean:,.2f}/trade vs recent "
            f"${mean:+,.2f}")
    if required_closes is not None and cadence is not None and required_closes > cadence:
        blockers.append(
            f"needs {required_closes:.2f} closes/day at the recent mean; "
            f"recent cadence is {cadence:.2f}")

    return {
        "available": True,
        "point_a": {"at": now.isoformat(), "balance": round(current, 2)},
        "point_b": {"deadline": deadline.isoformat(),
                    "balance": round(win, 2)},
        "days_left": round(days_left, 3),
        "normal_daily_usd": round(normal_daily, 2),
        "required_daily_usd": (round(required_daily, 2)
                               if required_daily is not None else None),
        "extra_daily_usd": (round(extra_daily, 2)
                            if extra_daily is not None else None),
        "recent_mean_usd": round(mean, 4) if mean is not None else None,
        "recent_closes_per_day": (round(cadence, 3)
                                  if cadence is not None else None),
        "required_mean_per_trade": (round(required_mean, 2)
                                    if required_mean is not None else None),
        "required_closes_per_day": (round(required_closes, 2)
                                    if required_closes is not None else None),
        "sample_n": n,
        "confidence": _confidence(rolling),
        "feasibility": kind,
        "thesis": thesis,
        "blockers": blockers,
        "next_checkpoint": next_cp,
        "path": path,
        "current_contest_checkpoint": checkpoint,
    }


def _grade_one(prior, rows):
    """Give the newest open change its result, and undo it if it lost money.

    Only the newest change is graded, because a later change was applied on
    top of it: grading a stack would attribute one result to several changes.
    """
    adj = [dict(a) for a in (prior.get("adjustments") or [])]
    open_adj = next((a for a in reversed(adj)
                     if a.get("verdict") not in ("kept", "reverted")), None)
    if open_adj is None:
        return adj, None
    try:
        at = datetime.fromisoformat(str(open_adj.get("at")))
    except (TypeError, ValueError):
        return adj, None
    if at.tzinfo is None:
        at = at.replace(tzinfo=_ca().MST)
    after = [r for r in rows if r.get("_ts") is not None and r["_ts"] > at]
    net = round(sum(float(r.get("_net") or 0.0) for r in after), 2)
    open_adj["result"] = {"n": len(after), "net": net}
    if len(after) < RESULT_MIN_CLOSES:
        open_adj["verdict"] = "pending"
        return adj, None
    if net < 0.0:
        open_adj["verdict"] = "reverted"
        open_adj["result"]["why"] = (f"the {len(after)} closes after it made "
                                      f"${net:+.2f} — the change is undone")
    else:
        open_adj["verdict"] = "kept"
        open_adj["result"]["why"] = (f"the {len(after)} closes after it made "
                                      f"${net:+.2f} — the change stands")
    return adj, open_adj


def _revert(prev_conf, prev_goal, prev_size, adjustment):
    """Restore the biases a reverted change replaced."""
    conf = _clamp(prev_conf - float(adjustment.get("confidence_delta") or 0.0),
                  CONFIDENCE_MIN, CONFIDENCE_MAX)
    goal = _clamp(prev_goal - float(adjustment.get("goal_delta_pct") or 0.0),
                  GOAL_MIN_PCT, GOAL_MAX_PCT)
    step = float(adjustment.get("size_delta") or 0.0)
    size = _clamp(prev_size - step if step else prev_size, SIZE_MIN, SIZE_MAX)
    return conf, goal, size


def _micro_adjust(prior, streak, last_sold, wins=None):
    """One small correction per new 3-loss or 3-win run. Never a pause.

    Losses: pickier (confidence down), bank sooner (goal down), smaller size.
    Wins:   looser (confidence up), let it run (goal up), bigger size.
    At a rail, step the other way instead of getting stuck. A change that is
    still waiting for its own result is not stacked on.
    """
    adj = list(prior.get("adjustments") or [])
    if adj and adj[-1].get("verdict") in (None, "pending"):
        return None, prior
    wins = [float(w) for w in (wins or [])][-3:]
    good_run = len(wins) == 3 and all(w > 0.0 for w in wins)
    bad_run = streak >= LOSS_STREAK_TRIGGER
    if not last_sold or not (good_run or bad_run):
        return None, prior
    if str(prior.get("handled_through") or "") == str(last_sold):
        return None, prior

    prev_conf = _clamp(prior.get("confidence_bias_points") or 0.0,
                       CONFIDENCE_MIN, CONFIDENCE_MAX)
    prev_goal = _clamp(prior.get("goal_bias_pct") or 0.0,
                       GOAL_MIN_PCT, GOAL_MAX_PCT)
    prev_size = _clamp(prior.get("size_mult") or 1.0, SIZE_MIN, SIZE_MAX)
    direction = 1.0 if good_run else -1.0
    conf_delta = direction * (CONFIDENCE_STEP if
                              (direction > 0 and prev_conf < CONFIDENCE_MAX) or
                              (direction < 0 and prev_conf > CONFIDENCE_MIN)
                              else -CONFIDENCE_STEP)
    goal_delta = direction * (GOAL_STEP_PCT if
                              (direction > 0 and prev_goal < GOAL_MAX_PCT) or
                              (direction < 0 and prev_goal > GOAL_MIN_PCT)
                              else -GOAL_STEP_PCT)
    size_delta = direction * (SIZE_STEP if
                              (direction > 0 and prev_size < SIZE_MAX) or
                              (direction < 0 and prev_size > SIZE_MIN)
                              else -SIZE_STEP)
    new_conf = _clamp(prev_conf + conf_delta, CONFIDENCE_MIN, CONFIDENCE_MAX)
    new_goal = _clamp(prev_goal + goal_delta, GOAL_MIN_PCT, GOAL_MAX_PCT)
    new_size = _clamp(prev_size + size_delta, SIZE_MIN, SIZE_MAX)

    adjustment = {
        "at": datetime.now(_ca().MST).isoformat(timespec="seconds"),
        "close": str(last_sold),
        "loss_streak": int(streak),
        "run": "3 losses" if bad_run else "3 wins",
        "confidence_delta": round(new_conf - prev_conf, 3),
        "goal_delta_pct": round(new_goal - prev_goal, 4),
        "size_delta": round(new_size - prev_size, 4),
        "confidence_bias_points": round(new_conf, 3),
        "goal_bias_pct": round(new_goal, 4),
        "size_mult": round(new_size, 4),
        "reason": ("3-loss run: pickier, bank sooner, smaller" if bad_run
                   else "3-win run: looser, let it run, bigger"),
        "result": None,
        "verdict": "pending",
    }
    next_prior = dict(prior)
    next_prior.update({
        "schema": SCHEMA,
        "handled_through": str(last_sold),
        "confidence_bias_points": round(new_conf, 3),
        "goal_bias_pct": round(new_goal, 4),
        "size_mult": round(new_size, 4),
        "adjustments": (adj + [adjustment])[-ADJUSTMENTS_KEPT:],
    })
    return adjustment, next_prior


def build_snapshot(*, state=None, rows=None, now=None, prior=None,
                   trades_path=None):
    """Build the current governor reading; no file writes."""
    ca = _ca()
    acct = dict(state) if state is not None else ca.load_state()
    now = now or datetime.now(ca.MST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=ca.MST)
    rows = (list(rows) if rows is not None
            else _read_rows(ca, trades_path))
    start = _contest_start(acct)
    current_rows = [r for r in rows if start is None or r["_ts"] >= start]
    report_rows = current_rows if current_rows else rows
    # THE CURRENT EDGE IS TODAY (user rule, Nov 12): the live edge plate and
    # the money arithmetic read today's applied closes, not a stale 50-close
    # window.  With no close today we fall back visibly to the contest rows;
    # the basis is always published so nobody mistakes fallback for a day.
    today_rows = _today_rows(report_rows, now)
    edge_rows = today_rows or report_rows
    edge_basis = ("TODAY" if today_rows
                  else ("CURRENT CONTEST" if current_rows else "ALL APPLIED"))

    start_bal = _start_balance(acct)
    current = float(acct.get("current_balance") or 0.0)
    win = float(ca.win_line(acct))
    remaining = max(0.0, win - current)
    days_left = (max(0.0, (start + timedelta(days=7) - now).total_seconds()
                     / 86400.0) if start is not None else 0.0)
    rolling = _window_stats(edge_rows, remaining)
    if today_rows:
        # A partial day must not extrapolate its intraday span into a fake
        # 25-closes/day cadence: today's realized net is the day's rate and
        # today's count is the day's cadence.
        rolling["rate_per_day"] = rolling.get("net")
        rolling["closes_per_day"] = rolling.get("n")
        rolling["eta_days"] = (round(remaining / rolling["rate_per_day"], 2)
                               if rolling.get("rate_per_day") and
                               rolling["rate_per_day"] > 0 else None)
    rate = rolling.get("rate_per_day")
    eta = rolling.get("eta_days") if rate is not None and rate > 0 else None
    required_daily = round(remaining / days_left, 2) if days_left > 0 else None
    checkpoint = _checkpoint(acct, now, win, current)
    roadmap = _roadmap(acct, now, current, win, remaining, days_left,
                       rolling, checkpoint)
    roadmap["edge_basis"] = edge_basis
    today_edge = _day_edge(today_rows)
    today_edge["date"] = now.astimezone(_ca().MST).date().isoformat()
    roadmap["today_edge"] = today_edge
    try:
        import strategy_economics as _econ
        _econ_goal = _median_goal(rows)
        _econ_stop = DEFAULT_STOP_PCT
        try:
            _cap = float(ca.max_entry_usd(current, 15.0, start_bal))
        except Exception:
            _cap = None
        # The contest is progressive, not a seven-day sprint. Pass 0 days so
        # the pace-size check is disabled; the edge and reward/risk checks
        # remain authoritative.
        # The CURRENT EDGE plate is today, but the risk decision is NOT.
        # allow_new_risk stays on the confirmed rolling sample; an 8-close
        # day is evidence for the plate, never authority for new money.
        economics = _econ.assess(
            rows, remaining_usd=remaining, days_left=0.0,
            cadence=rolling.get("closes_per_day") or 0.0,
            goal_pct=_econ_goal, stop_pct=_econ_stop,
            max_size_usd=_cap, max_cadence=8.0)
    except Exception as _econ_exc:
        economics = {"verdict": "ECONOMICS UNAVAILABLE",
                     "allow_new_risk": False,
                     "reasons": [str(_econ_exc)]}
    streak = _loss_streak(current_rows or rows)
    last_sold = rows[-1].get("sold_at") if rows else None

    prior = dict(prior) if prior is not None else _load_prior()
    # THE RESULT COLUMN FIRST (Dec 11): grade the newest open change and undo
    # it if the closes after it lost money. Only then may a new one be made.
    graded, open_adj = _grade_one(prior, current_rows or rows)
    conf_bias = _clamp(prior.get("confidence_bias_points") or 0.0,
                       CONFIDENCE_MIN, CONFIDENCE_MAX)
    goal_bias = _clamp(prior.get("goal_bias_pct") or 0.0,
                       GOAL_MIN_PCT, GOAL_MAX_PCT)
    size_mult = _clamp(prior.get("size_mult") or 1.0, SIZE_MIN, SIZE_MAX)
    if open_adj is not None and open_adj.get("verdict") == "reverted":
        conf_bias, goal_bias, size_mult = _revert(
            conf_bias, goal_bias, size_mult, open_adj)
    prior = dict(prior, adjustments=graded,
                 confidence_bias_points=conf_bias,
                 goal_bias_pct=goal_bias, size_mult=size_mult)
    wins = [r.get("_net") for r in (current_rows or rows)[-3:]]
    adjustment, next_prior = _micro_adjust(prior, streak, last_sold, wins=wins)
    conf_bias = _clamp(next_prior.get("confidence_bias_points") or 0.0,
                       CONFIDENCE_MIN, CONFIDENCE_MAX)
    goal_bias = _clamp(next_prior.get("goal_bias_pct") or 0.0,
                       GOAL_MIN_PCT, GOAL_MAX_PCT)
    size_mult = _clamp(next_prior.get("size_mult") or 1.0, SIZE_MIN, SIZE_MAX)
    source = edge_basis
    today_edge["basis"] = edge_basis
    reconciliation = _reconcile(
        acct, current_rows or rows, today_rows, now)
    daily_goal = _daily_goal(
        acct, remaining, days_left, today_edge["net"],
        today_n=len(today_rows), reconciliation=reconciliation)

    if eta is None:
        eta_text = ("NEVER at the current rate" if rate is not None
                    else "NO SAMPLE")
    else:
        eta_text = f"{eta:.2f}d ({eta * 24.0:.1f}h)"

    try:
        learning = _learner().summarize(rows)
    except Exception as _learn_exc:
        learning = {"error": str(_learn_exc), "contexts": {},
                    "last_mistake": None, "top_mistake": None}

    return {
        "schema": SCHEMA,
        "updated_at": now.isoformat(),
        "state": {
            "confidence_bias_points": round(conf_bias, 3),
            "goal_bias_pct": round(goal_bias, 4),
            "size_mult": round(size_mult, 3),
            "pause": False,
            "full_speed": True,
            "may_change": ["confidence_bias_points", "goal_bias_pct",
                           "size_mult"],
            "rails": {"confidence": [CONFIDENCE_MIN, CONFIDENCE_MAX],
                      "goal_pct": [GOAL_MIN_PCT, GOAL_MAX_PCT],
                      "size": [SIZE_MIN, SIZE_MAX]},
        },
        "streak": {
            "losses": int(streak),
            "trigger": LOSS_STREAK_TRIGGER,
            "active": bool(streak >= LOSS_STREAK_TRIGGER),
            "last_three": [round(float(r["_net"]), 2)
                           for r in (current_rows or rows)[-3:]],
        },
        "eta": {
            "current_days": round(eta, 2) if eta is not None else None,
            "current_text": eta_text,
            "required_days": round(days_left, 2),
            "required_text": f"{days_left:.2f}d",
            "current_daily_usd": rate,
            "required_daily_usd": required_daily,
            "source": source,
            "edge_basis": edge_basis,
            "sample_n": rolling.get("n"),
            "mean_net": rolling.get("mean_net"),
            "confidence": _confidence(rolling),
            "significant": bool(rolling.get("significant")),
            "projected_finish_usd": (round(current + float(rate) * days_left, 2)
                                     if rate is not None else None),
        },
        "checkpoint": checkpoint,
        "today_edge": today_edge,
        "daily_goal": daily_goal,
        "reconciliation": reconciliation,
        "roadmap": roadmap,
        "economics": economics,
        "learning": learning,
        "adjustment": adjustment,
        "adjustments": list(next_prior.get("adjustments") or []),
    }


def reconcile(*, state=None, rows=None, now=None, trades_path=None):
    """Read-only current-edge vs account reconciliation for the console."""
    ca = _ca()
    acct = dict(state) if state is not None else ca.load_state()
    now = now or datetime.now(ca.MST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=ca.MST)
    rows = (list(rows) if rows is not None
            else _read_rows(ca, trades_path))
    start = _contest_start(acct)
    current_rows = [r for r in rows if start is None or r["_ts"] >= start]
    report_rows = current_rows if current_rows else rows
    today_rows = _today_rows(report_rows, now)
    rec = _reconcile(acct, report_rows, today_rows, now)
    win = float(ca.win_line(acct))
    current = float(acct.get("current_balance") or 0.0)
    remaining = max(0.0, win - current)
    days_left = ((start + timedelta(days=7) - now).total_seconds() / 86400.0
                 if start is not None else 0.0)
    rec["daily_goal"] = _daily_goal(
        acct, remaining, days_left, rec.get("today_net"),
        today_n=len(today_rows), reconciliation=rec)
    return rec


def refresh(*, state=None, rows=None, now=None, persist=True,
            trades_path=None):
    """Recompute the live governor and persist any new micro adjustment."""
    prior = _load_prior()
    snap = build_snapshot(state=state, rows=rows, now=now, prior=prior,
                          trades_path=trades_path)
    if persist:
        try:
            _learner().refresh(_read_rows(_ca(), trades_path))
        except Exception:
            pass
        doc = {
            "schema": SCHEMA,
            "updated_at": snap["updated_at"],
            "handled_through": (prior.get("handled_through")
                                if not snap.get("adjustment")
                                else snap["adjustment"]["close"]),
            "confidence_bias_points": snap["state"]["confidence_bias_points"],
            "goal_bias_pct": snap["state"]["goal_bias_pct"],
            "size_mult": snap["state"].get("size_mult", 1.0),
            "adjustments": snap.get("adjustments") or [],
        }
        try:
            _save_prior(doc)
        except OSError:
            pass
        try:
            _hindsight_after_refresh(snap)
        except Exception:
            pass
    return snap


def _tune_dials():
    """Read every wired plate dial live; default OFF on any read failure."""
    try:
        import plate_wiring as pw
        return {name: bool(pw.dial_on(name)) for name in pw.DIALS}
    except Exception:
        return {"gate_quality_wired": False, "payer_ratio_wired": False}


def _live_tuning_inputs():
    """Causal gate-quality/payer values plus every wired readout input."""
    try:
        import overwatch_gate_learning as gl
        inputs = dict(gl.causal_tuning_inputs() or {})
    except Exception:
        inputs = {}
    try:
        import readout_wiring as rw
        inputs.update(rw.collect_inputs() or {})
    except Exception:
        pass
    return inputs or None


def apply_gate_learning_tune(conf, size, inputs=None, dials=None):
    """Pure: apply the two causal plate signals to entry and size.

    OFF dials leave conf and size unchanged.  gate_quality_wired: poor gate
    quality (refused would-be-payer share at least 5 pp above the 0.25 bar)
    loosens the entry gate by 0.5 pt and trims size by 0.9x.  payer_ratio_wired:
    a low causal payer EWMA (upper bound below 0.25) tightens the entry gate
    by 0.5 pt and multiplies size by 0.8..1.0.  Size is never raised here.
    """
    conf = _clamp(conf, CONFIDENCE_MIN, CONFIDENCE_MAX)
    size = _clamp(size, SIZE_MIN, SIZE_MAX)
    dials = dials or {}
    inputs = inputs or {}
    notes = []
    gq = inputs.get("gate_quality") or {}
    if (dials.get("gate_quality_wired") and gq.get("available")
            and gq.get("poor")):
        conf = _clamp(conf - GATE_QUALITY_CONF_STEP,
                      CONFIDENCE_MIN, CONFIDENCE_MAX)
        size = _clamp(size * GATE_QUALITY_SIZE_MULT, SIZE_MIN, SIZE_MAX)
        notes.append(
            f"gate quality poor (share {gq.get('share')} above bar "
            f"{gq.get('bar')}): entry {-GATE_QUALITY_CONF_STEP:+.1f} pt, "
            f"size x{GATE_QUALITY_SIZE_MULT:.2f}")
    pr = inputs.get("payer_ratio") or {}
    if dials.get("payer_ratio_wired") and pr.get("low_persist"):
        mult = max(0.8, min(1.0, float(pr.get("size_multiplier") or 1.0)))
        conf = _clamp(conf + PAYER_RATIO_CONF_STEP,
                      CONFIDENCE_MIN, CONFIDENCE_MAX)
        size = _clamp(size * mult, SIZE_MIN, SIZE_MAX)
        notes.append(
            f"window payer ratio low (EWMA upper {pr.get('ewma_upper')} "
            f"below bar {pr.get('bar')}): entry +{PAYER_RATIO_CONF_STEP:.1f} "
            f"pt, size x{mult:.2f}")
    cr = inputs.get("capture_ratio") or {}
    if dials.get("capture_ratio_wired") and cr.get("available"):
        cap = max(0.10, min(1.0, float(cr.get("capture_ratio") or 1.0)))
        if cap < 1.0:
            tight = 1.0 - cap
            conf = _clamp(conf + CAPTURE_RATIO_CONF_STEP * tight,
                          CONFIDENCE_MIN, CONFIDENCE_MAX)
            mult = max(CAPTURE_RATIO_SIZE_FLOOR, cap)
            size = _clamp(size * mult, SIZE_MIN, SIZE_MAX)
            notes.append(
                f"median payer capture {cap:.0%} below 100%: entry "
                f"+{CAPTURE_RATIO_CONF_STEP * tight:.2f} pt, size x{mult:.2f}")
    # READOUT GROUP (2026-12-21): each wired console field feeds the same
    # entry bar and size multiplier behind its own ON dial.  Dial OFF keeps
    # the exact old output.  The existing rails stay the only clamp.
    try:
        import readout_wiring as _rw
        conf, size, _ro_notes = _rw.apply_readout_tune(
            conf, size, inputs, dials,
            clamp=lambda v, lo, hi: _clamp(v, lo, hi))
        notes.extend(_ro_notes)
    except Exception:
        pass
    return {"confidence_bias_points": round(conf, 3),
            "size_mult": round(size, 4), "notes": notes}


def effective_gate_learning_tune(base_conf, base_size, inputs=None,
                                 dials=None):
    """Live wrapper: read dials and causal inputs only when a dial is ON."""
    if dials is None:
        dials = _tune_dials()
    if not any(bool(v) for v in dials.values()):
        return {"confidence_bias_points": round(_clamp(
                    base_conf, CONFIDENCE_MIN, CONFIDENCE_MAX), 3),
                "size_mult": round(_clamp(base_size, SIZE_MIN, SIZE_MAX), 4),
                "notes": []}
    if inputs is None:
        inputs = _live_tuning_inputs()
    return apply_gate_learning_tune(base_conf, base_size, inputs, dials)


def confidence_bias_points() -> float:
    """Entry-confidence gate offset in points (negative = more permissive)."""
    try:
        base = _clamp(_load_prior().get("confidence_bias_points") or 0.0,
                      CONFIDENCE_MIN, CONFIDENCE_MAX)
    except (TypeError, ValueError):
        base = 0.0
    try:
        return _clamp(effective_gate_learning_tune(
            base, 1.0)["confidence_bias_points"],
            CONFIDENCE_MIN, CONFIDENCE_MAX)
    except Exception:
        return base


def goal_bias_pct() -> float:
    """Take-goal offset in percentage points (negative = bank sooner)."""
    try:
        return _clamp(_load_prior().get("goal_bias_pct") or 0.0,
                      GOAL_MIN_PCT, GOAL_MAX_PCT)
    except (TypeError, ValueError):
        return 0.0


PVP_CHAMPION_SIZE_STEP = 0.50  # win/net edge share -> champion size lean


def pick_vs_pick_size_multiplier(score: dict | None = None) -> float:
    """Champion-side size lean from the paper pick-vs-pick score (0.5..1.5).

    The score compares the racer's own picks against the champion mover picks.
    A positive champion edge (more closed-pair wins and/or higher net) raises
    the multiplier; a racer edge lowers it. No closed pair -> 1.0 (unchanged).
    """
    if score is None:
        try:
            import pick_vs_pick as _pvp
            score = _pvp.summary()
        except Exception:
            score = {}
    if not isinstance(score, dict):
        return 1.0
    try:
        closed = int(score.get("pairs_closed") or 0)
        racer_wins = int(score.get("racer_wins") or 0)
        champ_wins = int(score["champion_mover_wins"]
                         if score.get("champion_mover_wins") is not None
                         else score.get("champion_wins") or 0)
        racer_net = float(score.get("racer_net") or 0.0)
        champ_net = float(score.get("champion_mover_net")
                          if score.get("champion_mover_net") is not None
                          else score.get("champion_net") or 0.0)
    except (TypeError, ValueError, KeyError):
        return 1.0
    if closed <= 0:
        return 1.0
    win_edge = _clamp((champ_wins - racer_wins) / float(closed), -1.0, 1.0)
    net_scale = abs(racer_net) + abs(champ_net)
    net_edge = ((champ_net - racer_net) / net_scale) if net_scale > 1e-9 else 0.0
    edge = _clamp(0.5 * win_edge + 0.5 * net_edge, -1.0, 1.0)
    return _clamp(1.0 + PVP_CHAMPION_SIZE_STEP * edge, SIZE_MIN, SIZE_MAX)


def size_multiplier(pick_vs_pick_score: dict | None = None) -> float:
    """How much of the normal ticket the optimizer wants (0.5x .. 1.5x).

    When the champion path supplies the pick-vs-pick score, the paper
    racer-vs-champion result leans the champion multiplier inside the same
    0.5..1.5 rails.  Callers that pass nothing keep the exact old result.
    """
    try:
        base = _clamp(_load_prior().get("size_mult") or 1.0,
                      SIZE_MIN, SIZE_MAX)
    except (TypeError, ValueError):
        base = 1.0
    try:
        tuned = _clamp(effective_gate_learning_tune(0.0, base)["size_mult"],
                       SIZE_MIN, SIZE_MAX)
    except Exception:
        tuned = base
    if pick_vs_pick_score is None:
        return tuned
    return _clamp(tuned * pick_vs_pick_size_multiplier(pick_vs_pick_score),
                  SIZE_MIN, SIZE_MAX)


# =====================================================================
# Unified Scout controller (Round 12)
# One controller, one config writer, one log.  The old scanner controls
# above stay as read-only compatibility code; they are not in this path.
# =====================================================================
import argparse
import ctypes
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from datetime import timezone

_OW_SANDBOX = Path(os.environ.get(
    "SCOUT_SANDBOX",
    r"C:\Users\birds\Workspace\scout_sandbox"))
_OW_LIVE = Path(__file__).resolve().parent
_OW_CFG = _OW_SANDBOX / "racer_config.json"
_OW_LIVE_CFG = _OW_LIVE / "racer_config.json"
_OW_STATE = _OW_SANDBOX / "overwatch_state.json"
_OW_LOG = _OW_SANDBOX / "overwatch.log"
_OW_PROMO = _OW_SANDBOX / "promotions.jsonl"
_OW_LOCK = _OW_SANDBOX / "overwatch.lock"
_OW_REQ = _OW_SANDBOX / "overwatch_requests.jsonl"
_OW_GATE_FILE = _OW_SANDBOX / "overwatch_gate_audit.json"
_OW_LOCK_RL = threading.RLock()
_OW_START = datetime.now(timezone.utc).isoformat()
_OW_STOP = threading.Event()


def _ow_now():
    return datetime.now(timezone.utc).isoformat()


def _ow_sandbox_path():
    if str(_OW_SANDBOX) not in sys.path:
        sys.path.insert(0, str(_OW_SANDBOX))


def _ow_log(event, **data):
    row = {"at": _ow_now(), "controller": "overwatch_optimizer",
           "pid": os.getpid(), "event": event}
    row.update(data)
    try:
        with _OW_LOCK_RL:
            with _OW_LOG.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, default=str) + "\n")
    except Exception:
        pass


def _ow_read_state():
    try:
        doc = json.loads(_OW_STATE.read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            return doc
    except Exception:
        pass
    return {}


def _ow_write_state(doc):
    with _OW_LOCK_RL:
        tmp = _OW_STATE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, indent=2, default=str), encoding="utf-8")
        for _ in range(20):
            try:
                os.replace(tmp, _OW_STATE)
                return
            except PermissionError:
                time.sleep(0.05)
        os.replace(tmp, _OW_STATE)


def _ow_patch_state(**kw):
    with _OW_LOCK_RL:
        doc = _ow_read_state()
        doc.update(kw)
        doc["heartbeat"] = _ow_now()
        doc["controller"] = "overwatch_optimizer"
        doc["pid"] = os.getpid()
        doc["alive"] = True
        _ow_write_state(doc)
        return doc


def _ow_read_cfg():
    return json.loads(_OW_CFG.read_text(encoding="utf-8"))


def _ow_pid_alive(pid):
    """True only for a running process, not a dead PID kept open by a handle.

    OpenProcess alone stays true for a dead process while a watchdog still
    holds a handle to it. WaitForSingleObject(handle, 0) sees the exit.
    """
    try:
        pid = int(pid)
    except Exception:
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k32.WaitForSingleObject.restype = wintypes.DWORD
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        SYNCHRONIZE = 0x00100000
        WAIT_TIMEOUT = 0x00000102
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE,
                            False, pid)
        if not h:
            # Error 5 = access denied: a real process we cannot open.
            # Other errors (87 invalid parameter) mean the PID is gone.
            return ctypes.get_last_error() == 5
        try:
            return k32.WaitForSingleObject(h, 0) == WAIT_TIMEOUT
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _ow_acquire_lock():
    old = 0
    try:
        old = int(_OW_LOCK.read_text(encoding="utf-8").strip())
    except Exception:
        old = 0
    if old and old != os.getpid() and _ow_pid_alive(old):
        return False, old
    _OW_LOCK.write_text(str(os.getpid()), encoding="utf-8")
    return True, os.getpid()


def _ow_release_lock():
    try:
        if int(_OW_LOCK.read_text(encoding="utf-8").strip()) == os.getpid():
            _OW_LOCK.unlink()
    except Exception:
        pass


def write_config(cfg, reason, source="overwatch", changes=None):
    """The only writer of the Scout racer config."""
    try:
        holder = int(_OW_LOCK.read_text(encoding="utf-8").strip())
    except Exception:
        holder = 0
    if holder != os.getpid():
        raise RuntimeError("racer_config.json is written only by the running Overwatch controller")
    # ANTHONY'S LIVE-RULE LOCK (Dec 16): an approved live switch stays put
    # until Anthony asks for a change. Tuning/promotion jobs may still write
    # metadata, but they can never replace active_setting while locked.
    try:
        old_cfg = json.loads(_OW_CFG.read_text(encoding="utf-8"))
    except Exception:
        old_cfg = {}
    lock = old_cfg.get("live_rule_lock") if isinstance(old_cfg, dict) else None
    if isinstance(lock, dict) and lock.get("locked"):
        kept = old_cfg.get("active_setting")
        try:
            incoming = json.dumps(cfg.get("active_setting"), sort_keys=True, default=str)
            current = json.dumps(kept, sort_keys=True, default=str)
        except Exception:
            incoming = current = None
        if kept is not None and incoming != current:
            cfg["active_setting"] = json.loads(json.dumps(kept))
            _ow_log("active_setting_locked", source=source, reason=reason,
                    attempted=incoming)
            reason = reason + " [active_setting kept by live_rule_lock]"
    if changes is not None:
        cfg["last_change"] = {
            "at": _ow_now(), "by": "overwatch_optimizer",
            "reason": reason, "changes": changes,
        }
    old_live = None
    try:
        old_live = json.loads(_OW_LIVE_CFG.read_text(encoding="utf-8"))
    except Exception:
        old_live = None
    cfg["last_controller_write"] = {
        "at": _ow_now(), "by": "overwatch_optimizer", "pid": os.getpid(),
        "source": source, "reason": reason,
    }
    with _OW_LOCK_RL:
        tmp = _OW_CFG.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        _ow_replace(tmp, _OW_CFG)
        shutil.copy2(_OW_CFG, _OW_LIVE_CFG)
    _ow_log("config_written", source=source, reason=reason,
            active_setting=cfg.get("active_setting"),
            config_sha_changed=(old_live != cfg))
    try:
        hchanges = _hindsight_config_changes(old_live, cfg)
        if hchanges:
            _hindsight().record_change(source=source, reason=reason,
                                       changes=hchanges)
    except Exception:
        pass
    return cfg


def _ow_flat_diff(before, after, prefix=""):
    out = []
    if isinstance(before, dict) and isinstance(after, dict):
        for k in sorted(set(before) | set(after)):
            p = f"{prefix}.{k}" if prefix else k
            if k not in before:
                out.append({"field": p, "from": None, "to": after[k]})
            elif k not in after:
                out.append({"field": p, "from": before[k], "to": None})
            else:
                out.extend(_ow_flat_diff(before[k], after[k], p))
    elif before != after:
        out.append({"field": prefix, "from": before, "to": after})
    return out


_HINDSIGHT_CFG_SKIP = {"last_controller_write", "last_change", "created",
                       "name", "purpose", "version"}


def _hindsight_config_changes(old, new):
    """Actual config changes only, without controller bookkeeping keys."""
    if not isinstance(old, dict) or not isinstance(new, dict):
        return []
    out = []
    for key in sorted(set(old) | set(new)):
        if key in _HINDSIGHT_CFG_SKIP:
            continue
        if old.get(key) == new.get(key):
            continue
        a, b = old.get(key), new.get(key)
        if isinstance(a, (dict, list)) or isinstance(b, (dict, list)):
            out.extend(_ow_flat_diff(a, b, key))
        else:
            out.append({"field": key, "from": a, "to": b})
    return out


def _ow_job_done(job, **detail):
    with _OW_LOCK_RL:
        doc = _ow_read_state()
        jobs = list(doc.get("jobs_done") or [])
        rec = {"at": _ow_now(), "job": job}
        rec.update(detail)
        jobs.append(rec)
        doc["jobs_done"] = jobs[-40:]
        doc["last_action"] = f"{job} done"
        doc["heartbeat"] = _ow_now()
        _ow_write_state(doc)
    _ow_log("job_done", job=job, **detail)


def _ow_console_up():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8765/", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def _ow_get_console_state(url="http://127.0.0.1:8765/state.json"):
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            if r.status != 200:
                return None
            doc = json.loads(r.read().decode("utf-8"))
            return doc if isinstance(doc, dict) else None
    except Exception:
        return None


def _ow_read_console_state():
    """Overwatch reads the console state, Scout's dreams and the push ledger."""
    cs = _ow_get_console_state()
    if cs is None:
        _ow_log("console_state_read_error")
        return None
    dreams = cs.get("dreams") if isinstance(cs.get("dreams"), dict) else {}
    dreams_ready = bool(dreams.get("ready"))
    focus = dreams.get("focus") if isinstance(dreams.get("focus"), dict) else {}
    dream_items = []
    for d in dreams.get("items") or []:
        if isinstance(d, dict):
            dream_items.append({"id": d.get("id"), "title": d.get("title"),
                                "status": d.get("status"), "next": d.get("next")})
    read_at = _ow_now()
    has_focus = bool(dreams_ready and focus.get("id"))
    scout_dreams = {
        "ready": dreams_ready,
        "phase": dreams.get("phase"),
        "phase_name": dreams.get("phase_name"),
        "focus": ({"id": focus.get("id"), "title": focus.get("title"),
                   "next": focus.get("next")} if has_focus else None),
        "items": dream_items,
        "read_at": read_at,
    }
    dream_focus = ({"id": focus.get("id"), "title": focus.get("title"),
                    "next": focus.get("next"), "at": read_at}
                   if has_focus else None)
    prev_focus = _ow_read_state().get("dream_focus")
    prev_focus_id = prev_focus.get("id") if isinstance(prev_focus, dict) else None
    # Scout's journal and coin memory: Overwatch reads the console copy only.
    # It never writes, edits or deletes Scout's journal files.
    journal = cs.get("journal") if isinstance(cs.get("journal"), dict) else None
    journal_view = None
    if journal is not None:
        journal_view = {
            "ready": bool(journal.get("ready")),
            "source": journal.get("source"),
            "journal_file": journal.get("journal_file"),
            "coin_memory_file": journal.get("coin_memory_file"),
            "append_only": journal.get("append_only"),
            "access": "read-only",
            "trades": journal.get("trades"),
            "closed": journal.get("closed"),
            "open": journal.get("open"),
            "lessons": journal.get("lessons"),
            "coin_count": journal.get("coin_count"),
            "coins": [{"coin": c.get("coin"), "trades": c.get("trades"),
                       "closed_trades": c.get("closed_trades"),
                       "net_usd": c.get("net_usd"),
                       "when_it_works": c.get("when_it_works"),
                       "when_it_fails": c.get("when_it_fails"),
                       "what_changed": c.get("what_changed"),
                       "written_at": c.get("written_at")}
                      for c in (journal.get("coins") or []) if isinstance(c, dict)],
            "read_at": read_at,
        }
    report = cs.get("dream_report") if isinstance(cs.get("dream_report"), dict) else None
    report_view = None
    if report is not None:
        report_view = {
            "ready": bool(report.get("ready")),
            "format": report.get("format"),
            "week": report.get("week"),
            "week_start": report.get("week_start"),
            "focus": report.get("focus"),
            "summary": report.get("summary"),
            "blockers": list(report.get("blockers") or []),
            "gates": list(report.get("gates") or []),
            "next_test": report.get("next_test"),
            "read_at": read_at,
        }
    results = cs.get("overwatch_results") if isinstance(cs.get("overwatch_results"), dict) else None
    results_view = None
    if results is not None:
        fresh = results.get("fresh_holdout") if isinstance(results.get("fresh_holdout"), dict) else {}
        results_view = {
            "ready": bool(results.get("results") or results.get("format")),
            "format": results.get("format"),
            "updated_at": results.get("updated_at"),
            "source_repo": results.get("source_repo"),
            "results": results.get("results"),
            "decisions": results.get("decisions"),
            "overwatch_gates": list(results.get("overwatch_gates") or []),
            "fresh_holdout": dict(fresh),
            "tier_sizing_live": results.get("tier_sizing_live"),
            "holdout_gate": results.get("holdout_gate"),
            "read_only": True,
            "read_at": read_at,
        }
    record = cs.get("scout_record")
    if not isinstance(record, dict):
        try:
            import scout_trade_ledger as _stl
            record = _stl.summary()
        except Exception as _rec_exc:
            record = None
            _ow_log("scout_record_read_error", error=str(_rec_exc)[:160])
    _ow_patch_state(
        console_read_at=_ow_now(),
        console_job_running=(cs.get("job_running") or {}).get("phase"),
        console_last_result=(cs.get("last_result") or {}).get("job"),
        console_contest_tier1=cs.get("contest_scoreboard", {}).get("1k"),
        console_top_candidates=cs.get("top_candidates", [])[:3],
        console_scout_record=record,
        scout_record=record,
        scout_dreams=scout_dreams,
        **({"dream_focus": dream_focus} if dream_focus else {}),
        **({"scout_journal": journal_view} if journal_view is not None else {}),
        **({"dream_report": report_view} if report_view is not None else {}),
        **({"overwatch_results": results_view} if results_view is not None else {}),
    )
    if results_view is not None:
        _ow_log("overwatch_results_read",
                results=list((results.get("results") or {}).keys()),
                holdout_gate=(results.get("holdout_gate") or {}),
                tier1_size_frac=((results.get("tier_sizing_live") or {}).get("1k") or {}).get("size_frac"))
    if report_view is not None:
        _ow_log("dream_report_read", week=report_view.get("week"),
                focus_id=(report_view.get("focus") or {}).get("id"),
                blockers=len(report_view.get("blockers") or []),
                next_test=((report_view.get("next_test") or {}).get("id")
                           if isinstance(report_view.get("next_test"), dict) else None))
    if has_focus:
        _ow_log("dreams_read", focus_id=dream_focus.get("id"),
                focus_title=dream_focus.get("title"), dreams=len(dream_items),
                phase=dreams.get("phase"))
        if prev_focus_id != dream_focus.get("id"):
            _ow_log("dream_focus", id=dream_focus.get("id"),
                    title=dream_focus.get("title"))
    else:
        _ow_log("dreams_read_error", reason="console state has no ready dreams block")
    _ow_log("console_state_read", job_running=(cs.get("job_running") or {}).get("phase"),
            last_result=(cs.get("last_result") or {}).get("job"),
            dream_focus_id=(dream_focus or {}).get("id"),
            dream_focus_title=(dream_focus or {}).get("title"),
            journal_trades=(journal or {}).get("trades"),
            journal_closed=(journal or {}).get("closed"),
            journal_access="read-only",
            tier1=cs.get("contest_scoreboard", {}).get("1k"),
            scout_record=({
                "complete_from": (record or {}).get("complete_from"),
                "open_trade": bool((record or {}).get("open_trade")),
                "closed_trades": (record or {}).get("closed_trades"),
                "win_rate": (record or {}).get("win_rate"),
                "paths": (record or {}).get("path_count"),
                "attempts": (record or {}).get("attempts"),
                "worst_balance": (record or {}).get("worst_balance"),
                "days_to_12pct": (record or {}).get("days_to_12pct_display"),
                "audit_ok": ((record or {}).get("audit") or {}).get("ok"),
            } if isinstance(record, dict) else None))
    return cs


def _ow_ensure_console():
    if _ow_console_up():
        return True
    try:
        out = (_OW_SANDBOX / "console.log").open("a", encoding="utf-8")
        p = subprocess.Popen([sys.executable, str(_OW_SANDBOX / "scout_console.py")],
                             cwd=str(_OW_SANDBOX), stdout=out, stderr=out)
        _ow_log("console_started", child_pid=p.pid)
        for _ in range(10):
            time.sleep(0.3)
            if _ow_console_up():
                return True
    except Exception as e:
        _ow_log("console_start_error", error=str(e))
    return _ow_console_up()


def _ow_run_script(script, args, job, timeout=1800):
    _ow_patch_state(phase=f"job:{job}", current_job=job, last_action=f"running {job}")
    _ow_log("job_start", job=job, script=script, args=args)
    t0 = time.time()
    try:
        sp = Path(_OW_SANDBOX) / script
        if not sp.exists():
            alt = Path(__file__).resolve().parent / "sandbox" / script
            if alt.exists():
                sp = alt
        p = subprocess.run([sys.executable, str(sp)] + list(args),
                           cwd=str(sp.parent), capture_output=True, text=True,
                           timeout=timeout)
        rc = p.returncode
        out = (p.stdout or "")[-1200:]
        err = (p.stderr or "")[-800:]
    except Exception as e:
        rc = -1; out = ""; err = str(e)
    res = {"rc": rc, "elapsed_s": round(time.time() - t0, 2),
           "stdout_tail": out, "stderr_tail": err}
    _ow_job_done(job, **res)
    _ow_patch_state(phase="cycle", current_job=None)
    return res


def _ow_call_racer_learn(which):
    _ow_sandbox_path()
    import racer_learn
    before = _ow_read_cfg()
    holder = {"reason": ""}

    def cb(cfg, reason):
        holder["reason"] = reason
        setting = cfg.get("active_setting")
        if setting:
            ok, split = _ow_unseen_candidate_ok(setting)
            if not ok:
                holder["blocked"] = True
                _ow_log("unseen_gate_blocked_write", source=f"racer_learn.{which}",
                        reason=reason, unseen=split.get("unseen"))
                return
        write_config(cfg, reason, source=f"racer_learn.{which}")

    racer_learn._WRITE_CALLBACK = cb
    _ow_patch_state(phase=f"job:{which}_learning", current_job=f"{which}_learning",
                    last_action=f"running {which} learning")
    _ow_log("job_start", job=f"{which}_learning")
    t0 = time.time()
    try:
        rc = int(racer_learn.daily() if which == "daily" else racer_learn.weekly())
        err = ""
    except Exception as e:
        rc = -1; err = str(e)
        _ow_log("job_error", job=f"{which}_learning", error=err,
                traceback=traceback.format_exc())
    after = _ow_read_cfg()
    diff = _ow_flat_diff(before, after)
    res = {"rc": rc, "elapsed_s": round(time.time() - t0, 2),
           "reason": holder["reason"], "config_diff": diff,
           "error": err}
    _ow_job_done(f"{which}_learning", **res)
    _ow_patch_state(phase="cycle", current_job=None, last_config_diff=diff)
    return res


def _ow_gate_audit(apply_best=True):
    """Run every active rule gate on the active setting; pick the best by
    tier-1 contest result (pass, faster day count, then balance)."""
    _ow_sandbox_path()
    import copy
    import race_grid as rg
    import race_grid_core as core
    import racer_learn as rl
    import race_split as sp
    _ow_patch_state(phase="job:gate_audit", current_job="gate_audit",
                    last_action="checking every gate on tune window 62-91 only")
    _ow_log("job_start", job="gate_audit")
    t0 = time.time()
    cfg = _ow_read_cfg()
    setting = cfg.get("active_setting") or {}
    base = rl._cfg_for_eval(setting)
    D = core._init_worker()
    results = {}
    gates = getattr(rg, "ACTIVE_GATES", [g for g in rg.FILTERS if g != "min_payoff_10"])
    for gate in gates:
        c = copy.deepcopy(base); c["gate"] = gate
        per = {}
        for t in rg.TIERS:
            only_si = c["stop_idx"] if c["risk_mode"] in ("dollar", "percent") else None
            ent, outs = core.get_outcomes(D, c["family"], c["params"], t,
                c["push_usd"], c["goal"], c["trail"], c["hold"], c["partial"],
                c["partial_plan"], c["ladder"], c["ladder_plan"], only_si=only_si)
            ent0 = core.get_entries(D, c["family"], c["params"], t, c["push_usd"])
            total = sum(len(ent0[cc]["t"]) for cc in rg.COINS)
            blocked = 0
            if gate != "none":
                for cc in rg.COINS:
                    e = ent0[cc]
                    for i in range(len(e["t"])):
                        if not core._gate_ok(D, ent0, cc, i, gate,
                                             rg.TIERS[t]["slot"], c["goal"], D.cost[cc]):
                            blocked += 1
            st = core.simulate_tier(D, ent, outs, t, c["risk_mode"], c["risk_value"],
                                    c["stop_idx"], gate, c["floor_lock"], c["goal"])
            per[t] = {"pass_n": st["pass_n"], "worst_bal": st["worst_bal"],
                      "best_days": st.get("best_days"),
                      "median_days": st.get("median_days"),
                      "worst_passing_bal": st.get("worst_passing_bal"),
                      "first_pass_attempt": st.get("first_pass_attempt"),
                      "attempts": total, "blocked": blocked}
        tune = sp.split_setting(c, "1k").get("unseen") or {}
        results[gate] = {"pass_n": sum(v["pass_n"] for v in per.values()),
                         "worst_bal": max(v["worst_bal"] for v in per.values()),
                         "blocked": sum(v["blocked"] for v in per.values()),
                         "entries": sum(v["attempts"] for v in per.values()),
                         "tune": tune,
                         "tiers": per}
    def _tune_rank(g):
        U = results[g].get("tune") or {}
        bd = U.get("best_days")
        return (int(U.get("wins") or 0), float(U.get("win_rate") or 0.0),
                -(float(bd) if bd is not None else 1e9))
    best_gate = max(results, key=_tune_rank)
    doc = {"at": _ow_now(), "active_setting": setting,
           "best_gate": best_gate, "current_gate": setting.get("gate"),
           "gates": results,
           "selection_window": [sp.LEARN_END, sp.TUNE_END],
           "holdout_used_to_choose": False,
           "old_arming_gate": "inactive: archived; no measured gain; not read in this path"}
    _OW_GATE_FILE.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    changed = False
    if apply_best and best_gate != setting.get("gate"):
        old_gate = setting.get("gate")
        probe = copy.deepcopy(setting)
        probe["gate"] = best_gate
        ok_unseen, probe_split = _ow_unseen_candidate_ok(probe)
    else:
        ok_unseen = False; probe_split = None
    hmeta = cfg.get("holdout") or {}
    promotion_blocked = bool(hmeta.get("failed")) and not bool(hmeta.get("fresh_holdout_available"))
    if promotion_blocked:
        _ow_log("holdout_promotion_blocked", source="overwatch_gate_audit",
                reason="active setting failed holdout 92-122; no fresh holdout available")
    if apply_best and best_gate != setting.get("gate") and ok_unseen and not promotion_blocked:
        cfg["active_setting"]["gate"] = best_gate
        detail = results[best_gate]
        old_detail = results.get(old_gate, {})
        ch = [{"field": "gate", "from": old_gate, "to": best_gate,
               "reason": (f"gate audit: {best_gate} blocks {detail['blocked']}/{detail['entries']} "
                          f"entries and passes {detail['pass_n']} vs {old_gate} "
                          f"{old_detail.get('pass_n')} passes")}]
        write_config(cfg, "gate audit chose the best gate by pass count and worst balance",
                     source="overwatch_gate_audit", changes=ch)
        changed = True
    res = {"rc": 0, "elapsed_s": round(time.time() - t0, 2),
           "best_gate": best_gate, "current_gate_after": cfg["active_setting"].get("gate"),
           "changed": changed,
           "summary": {g: {"pass_n": results[g]["pass_n"],
                           "blocked": results[g]["blocked"],
                           "worst_bal": results[g]["worst_bal"]} for g in results}}
    _ow_job_done("gate_audit", **res)
    _ow_patch_state(phase="cycle", current_job=None,
                    gate_audit={"at": doc["at"], "best_gate": best_gate,
                                "current_gate": cfg["active_setting"].get("gate"),
                                "summary": res["summary"]})
    _ow_log("gate_audit", best_gate=best_gate, changed=changed,
            summary=res["summary"])
    return res


def _ow_tune_params():
    """Tune active family entry parameters (lookback and move size) from results."""
    _ow_sandbox_path()
    import copy
    import race_grid as rg
    import racer_learn as rl
    _ow_patch_state(phase="job:param_tune", current_job="param_tune",
                    last_action="tuning family entry params")
    _ow_log("job_start", job="param_tune")
    t0 = time.time()
    cfg = _ow_read_cfg()
    cur = copy.deepcopy(cfg.get("active_setting") or {})

    def score(setting):
        # Tune window 62-91 only. Never read the days 92-122 holdout.
        U = _ow_split_check(setting, "1k").get("unseen") or {}
        wb = U.get("worst_bal_all")
        return int(U.get("wins") or 0), float(wb if wb is not None else -1e9)

    base_pass, base_worst = score(cur)
    changes = []
    family = cur.get("family")
    params = cur.get("params") or {}
    vals_by_key = {}
    for fam, p in rg.ENTRY_VARIANTS:
        if fam == family:
            for k, v in p.items():
                vals_by_key.setdefault(k, set()).add(v)
    for key, curval in list(params.items()):
        if key not in vals_by_key:
            continue
        vals = sorted(vals_by_key[key])
        if curval not in vals:
            continue
        idx = vals.index(curval)
        cand_vals = []
        for j in (idx - 1, idx + 1, idx - 2, idx + 2):
            if 0 <= j < len(vals):
                cand_vals.append(vals[j])
        best = None
        for v in cand_vals:
            trial = copy.deepcopy(cur)
            trial["params"][key] = v
            try:
                ps, wb = score(trial)
            except Exception as e:
                _ow_log("param_candidate_error", key=key, value=v, error=str(e))
                continue
            _ow_log("param_candidate", key=key, value=v, pass_n=ps, worst_bal=wb)
            if best is None or (ps, wb) > (best[1], best[2]):
                best = (v, ps, wb)
        if best and (best[1], best[2]) > (base_pass, base_worst):
            oldv = cur["params"][key]
            cur["params"][key] = best[0]
            changes.append({"field": f"params.{key}", "from": oldv, "to": best[0],
                            "reason": (f"param tune on tune window 62-91: wins {base_pass} -> {best[1]}, "
                                       f"worst_bal {base_worst:.2f} -> {best[2]:.2f}")})
            base_pass, base_worst = best[1], best[2]
    hmeta = cfg.get("holdout") or {}
    promotion_blocked = bool(hmeta.get("failed")) and not bool(hmeta.get("fresh_holdout_available"))
    if promotion_blocked and changes:
        _ow_log("holdout_promotion_blocked", source="overwatch_param_tune",
                reason="active setting failed holdout 92-122; no fresh holdout available")
        changes = []
    if changes:
        probe = copy.deepcopy(cur)
        ok_unseen, probe_split = _ow_unseen_candidate_ok(probe)
        if ok_unseen:
            cfg["active_setting"] = cur
            write_config(cfg, "family entry parameter tune from tune window 62-91",
                         source="overwatch_param_tune", changes=changes)
        else:
            _ow_log("unseen_gate_blocked_write", source="overwatch_param_tune",
                    unseen=probe_split.get("unseen") if probe_split else None)
            changes = []
    res = {"rc": 0, "elapsed_s": round(time.time() - t0, 2),
           "changes": changes, "pass_n": base_pass, "worst_bal": base_worst,
           "changed": bool(changes)}
    _ow_job_done("param_tune", **res)
    _ow_patch_state(phase="cycle", current_job=None)
    return res


def _ow_split_check(setting, tier="1k"):
    """Score learned days 0-61 and tune days 62-91 only.

    Days 92-122 are the holdout. This function never reads them.
    """
    _ow_sandbox_path()
    import race_split as sp
    return sp.split_setting(setting, tier)


def _ow_holdout_score(setting, tier="1k"):
    """Score days 92-122 for the record only. Never used to choose."""
    _ow_sandbox_path()
    import race_split as sp
    return sp.holdout_setting(setting, tier)


def _ow_tune_window_ok(split):
    """True only when a split was scored on learn 0-61 and tune 62-91."""
    try:
        import race_split as sp
        w = (split or {}).get("window") or {}
        return w.get("tune") == [sp.LEARN_END, sp.TUNE_END]
    except Exception:
        return False


def _ow_funded_metrics(r, P=1000.0):
    """Map a split result onto the shared funded-paycheck rank fields."""
    import funded_score as _fs
    r = r or {}
    U = r.get("unseen") or {}
    L = r.get("learned") or {}
    wins = int(U.get("wins") or 0)
    losses = int(U.get("losses") or 0)
    floor_hits = U.get("floor_hits")
    if floor_hits is None:
        floor_hits = max(0, losses - int(U.get("early_stops") or 0))
    paths = int(U.get("attempts") or (wins + losses) or 0)
    net_paid = float(U.get("dollars_paid_net") or U.get("net_paychecks_usd") or 0.0)
    if not net_paid:
        # The split rows carry path dollar results; use them when present.
        net_paid = float(U.get("net_usd") or 0.0)
    starts_n = int(U.get("starts") or paths or 0)
    fees = _fs.entry_fee_usd(P) * starts_n
    longest = int(U.get("longest_streak") or (1 if wins > 0 else 0))
    return {
        "contest_passes": wins,
        "contest_pass_eligible": bool(wins > 0),
        "funded_accounts": wins,
        "paychecks": int(U.get("paychecks") or 0),
        "lifetime_net_paychecks_usd": round(net_paid - fees, 2),
        "accounts_streak_ge2": int(U.get("accounts_streak_ge2") or 0),
        "longest_streak": longest,
        "floor_survival_rate": max(0.0, 1.0 - int(floor_hits or 0) / max(1, paths)),
        "post_payout_buffer_pct_principal": float(U.get("post_payout_buffer_pct_principal") or 0.0),
        "median_days_to_first_paycheck": U.get("median_days_to_first_paycheck"),
        "trade_win_rate": float(U.get("win_rate") or 0.0),
        "learned_wins": int(L.get("wins") or 0),
        "best_days": U.get("best_days"),
    }


def _ow_unseen_candidate_ok(setting, tier="1k"):
    """Overwatch candidate rule: win +12% before the floor on the tune
    window (days 62-91) is the prerequisite. A learned-half or holdout pass
    is never enough."""
    import funded_score as _fs
    r = _ow_split_check(setting, tier)
    met = _ow_funded_metrics(r)
    return bool(_fs.contest_pass_eligible(met)) and _ow_tune_window_ok(r), r


def _ow_split_rank(r):
    """Higher-is-better funded-paycheck rank (funded_score.score_key)."""
    import funded_score as _fs
    U = (r or {}).get("unseen") or {}
    if int(U.get("wins") or 0) <= 0:
        return tuple(0 for _ in range(9))
    return _fs.score_key(_ow_funded_metrics(r))


def _ow_contest_tune(max_rounds=2):
    """Tune tier one on learn 0-61 and tune 62-91.

    Holdout days 92-122 are scored and logged for the record only. They are
    never used in the accept decision. A candidate is rejected when its split
    score does not declare the tune window [LEARN_END, TUNE_END].
    """
    _ow_sandbox_path()
    import copy as _copy
    import race_split as sp
    copy = _copy
    _ow_patch_state(phase="job:contest_tune", current_job="contest_tune",
                    last_action="tuning tier one on learn 0-61 and tune 62-91; holdout 92-122 scored only")
    _ow_log("job_start", job="contest_tune")
    t0 = time.time()
    cfg = _ow_read_cfg()
    cur = copy.deepcopy(cfg.get("active_setting") or {})
    if not cur:
        return {"rc": 1, "error": "no active setting"}
    run = _ow_run_script("race_split_tune.py",
                         ["--mode", "cycle", "--workers", "4", "--max-new", "80"],
                         "split_tune", timeout=1800)
    try:
        doc = json.loads((_OW_SANDBOX / "split_tune_result.json").read_text(encoding="utf-8"))
    except Exception as e:
        _ow_log("split_tune_result_error", error=str(e))
        _ow_patch_state(phase="cycle", current_job=None)
        return {"rc": 1, "error": str(e)}
    active_split = doc.get("active_split")
    if not active_split or not _ow_tune_window_ok(active_split):
        active_split = _ow_split_check(cur)
    best = doc.get("best_candidate")
    best_split = doc.get("best_split") or {}
    active_win_ok = _ow_tune_window_ok(active_split)
    best_win_ok = _ow_tune_window_ok(best_split)
    if not best_win_ok:
        _ow_log("holdout_guard_reject", reason="best split is not the tune window 62-91",
                window=(best_split or {}).get("window"))
    best_ok = bool(best and best_win_ok and sp.candidate_ok(best_split.get("unseen")))
    active_ok = bool(active_win_ok and sp.candidate_ok(active_split.get("unseen")))
    # A failed holdout cannot be reused. Tuning may continue on 62-91, but a
    # new setting is not promoted until it has a fresh holdout to score.
    hmeta = cfg.get("holdout") or {}
    promotion_blocked = bool(hmeta.get("failed")) and not bool(hmeta.get("fresh_holdout_available"))
    if promotion_blocked:
        _ow_log("holdout_promotion_blocked",
                reason="active setting failed holdout 92-122; no fresh holdout available",
                holdout_days=hmeta.get("days"), status=hmeta.get("status"))
    # Score the holdout for the record only. Do not compare it, rank it, or
    # use it in the accept decision below.
    holdout = _ow_holdout_score(cur)
    gate = {
        "at": _ow_now(),
        "rule": ("learn 0-61; tune 62-91; holdout 92-122 scored only, never used to choose"
                 " (+12% before floor at tune)"),
        "active_ok": active_ok, "best_ok": best_ok,
        "active_window_ok": active_win_ok, "best_window_ok": best_win_ok,
        "promotion_blocked": promotion_blocked,
        "active_split": active_split, "best_split": best_split,
        "best_candidate": best,
        "holdout": holdout, "holdout_used_to_choose": False,
    }
    _ow_log("unseen_gate_check", **gate)
    _ow_patch_state(unseen_gate={"at": gate["at"], "active_ok": active_ok,
                                 "best_ok": best_ok,
                                 "active_window_ok": active_win_ok,
                                 "best_window_ok": best_win_ok,
                                 "promotion_blocked": promotion_blocked,
                                 "active_unseen": active_split.get("unseen"),
                                 "best_unseen": best_split.get("unseen"),
                                 "best_setting": best,
                                 "holdout": holdout,
                                 "holdout_used_to_choose": False})
    changes = []
    changed = False
    if best_ok:
        best_key = json.dumps(best, sort_keys=True)
        cur_key = json.dumps(cur, sort_keys=True)
        accept = (not promotion_blocked and best_key != cur_key and
                  (not active_ok or
                   _ow_split_rank(best_split) > _ow_split_rank(active_split)))
        if accept:
            old = copy.deepcopy(cur)
            cfg["active_setting"] = best
            U = best_split.get("unseen") or {}
            L = best_split.get("learned") or {}
            changes = _ow_flat_diff(old, best, "active_setting")
            changes.append({"field": "split_gate", "from": active_ok, "to": True,
                            "reason": ("tune window 62-91 pass: "
                                       f"{U.get('wins')}/{U.get('attempts')} wins, "
                                       f"win_rate {U.get('win_rate')}, "
                                       f"days {U.get('best_days')}; "
                                       f"learned {L.get('wins')}/{L.get('attempts')}; "
                                       "holdout 92-122 not used")})
            reason = ("split tune tier one: tune window 62-91 "
                      f"{U.get('wins')}/{U.get('attempts')} wins, win rate {U.get('win_rate')}, "
                      f"days {U.get('best_days')}, worst winning balance {U.get('worst_winning_path')}; "
                      f"learned half {L.get('wins')}/{L.get('attempts')} wins; "
                      "holdout 92-122 scored only")
            write_config(cfg, reason, source="overwatch_contest_tune", changes=changes)
            changed = True
            cur = best
            holdout = _ow_holdout_score(cur)
    res = {"rc": 0, "elapsed_s": round(time.time() - t0, 2),
           "changed": changed, "unseen_gate": gate,
           "holdout": holdout,
           "active_after": cfg.get("active_setting"), "changes": changes}
    _ow_job_done("contest_tune", **{k: res[k] for k in
                                     ("rc", "elapsed_s", "changed")})
    _ow_patch_state(phase="cycle", current_job=None, contest_result={
        "at": _ow_now(), "setting": cfg.get("active_setting"),
        "learned": best_split.get("learned"), "unseen": best_split.get("unseen"),
        "holdout": holdout, "holdout_used_to_choose": False})
    _ow_log("contest_tune", changed=changed, best_ok=best_ok,
            active_ok=active_ok, elapsed_s=res["elapsed_s"],
            holdout_used_to_choose=False)
    return res


def _ow_contest_tune_legacy(max_rounds=2):
    """Old full-tape contest tune kept only for reference; not called."""
    _ow_sandbox_path()
    import copy
    import race_grid as rg
    import race_grid_core as core
    import racer_learn as rl
    _ow_patch_state(phase="job:contest_tune", current_job="contest_tune",
                    last_action="tuning tier-1 contest day count")
    _ow_log("job_start", job="contest_tune")
    t0 = time.time()
    cfg = _ow_read_cfg()
    cur = copy.deepcopy(cfg.get("active_setting") or {})
    if not cur:
        return {"rc": 1, "error": "no active setting"}
    proven = cfg.get("proven_ranges") or {}
    D = core._init_worker()

    def eval_t1(setting):
        ec = rl._cfg_for_eval(setting)
        only_si = (ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent")
                   else None)
        ent, outs = core.get_outcomes(
            D, ec["family"], ec["params"], "1k", ec["push_usd"], ec["goal"],
            ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
            ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
        st = core.simulate_tier(D, ent, outs, "1k", ec["risk_mode"],
                                ec["risk_value"], ec["stop_idx"], ec["gate"],
                                ec["floor_lock"], ec["goal"])
        return st, rl.contest_rank({"1k": st})

    def summary(st):
        bd = st.get("best_days"); md = st.get("median_days"); wp = st.get("worst_passing_bal"); wb = st.get("worst_bal")
        return {"pass_n": st.get("pass_n"), "attempts": st.get("attempts"),
                "best_days": round(bd, 4) if bd is not None else None,
                "median_days": round(md, 4) if md is not None else None,
                "worst_bal": round(wb, 2) if wb is not None else None,
                "worst_passing_bal": round(wp, 2) if wp is not None else None,
                "first_pass_attempt": st.get("first_pass_attempt")}

    def desc(st):
        s = summary(st)
        return (f"passes {s['pass_n']}/{s['attempts']}, best_days {s['best_days']}, "
                f"worst_on_passing_path {s['worst_passing_bal']}, worst_all {s['worst_bal']}")

    base_st, base_rank = eval_t1(cur)
    before = summary(base_st)
    changes = []

    def boundary(key):
        b = proven.get(key)
        return (float(b[0]), float(b[1])) if isinstance(b, list) and len(b) == 2 else (None, None)

    def field_trials(field):
        trials = []
        if field == "goal":
            lo, hi = boundary("goal")
            vals = sorted({float(v) for v in rg.GOALS if v is not None and
                           (lo is None or lo <= float(v) <= hi) and
                           (hi is None or float(v) <= hi)})
            for v in vals:
                if cur.get("goal") is None or abs(v - float(cur.get("goal"))) > 1e-12:
                    t = copy.deepcopy(cur); t["goal"] = v; trials.append((str(v), t))
        elif field == "stop":
            lo, hi = boundary("stop")
            vals = [float(v) for v in rg.STOPS if (lo is None or lo <= float(v)) and
                    (hi is None or float(v) <= hi)]
            for v in vals:
                if abs(v - float(cur.get("stop", -1))) > 1e-12:
                    t = copy.deepcopy(cur); t["stop"] = v; trials.append((str(v), t))
        elif field == "hold":
            lo, hi = boundary("hold")
            vals = [int(v) for v in rg.HOLDS if (lo is None or lo <= v) and
                    (hi is None or v <= hi)]
            for v in vals:
                if int(cur.get("hold", -1)) != v:
                    t = copy.deepcopy(cur); t["hold"] = v; trials.append((str(v), t))
        elif field == "push_usd":
            lo, hi = boundary("push_usd")
            vals = [float(v) for v in rg.PUSH_VALUES if (lo is None or lo <= float(v)) and
                    (hi is None or float(v) <= hi)]
            for v in vals:
                if abs(v - float(cur.get("push_usd", -1))) > 1e-12:
                    t = copy.deepcopy(cur); t["push_usd"] = v; trials.append((str(v), t))
        elif field == "risk":
            pr = proven.get("risk_value")
            if isinstance(pr, dict):
                for mode, val in rg.RISKS:
                    b = pr.get(mode)
                    if not b or not (b[0] <= float(val) <= b[1]):
                        continue
                    if mode == cur.get("risk_mode") and abs(float(val) - float(cur.get("risk_value", -1))) < 1e-12:
                        continue
                    t = copy.deepcopy(cur); t["risk_mode"] = mode; t["risk_value"] = float(val)
                    trials.append((f"{mode} {val}", t))
        elif field == "gate":
            gates = getattr(rg, "ACTIVE_GATES", [g for g in rg.FILTERS if g != "min_payoff_10"])
            for g in gates:
                if g != cur.get("gate"):
                    t = copy.deepcopy(cur); t["gate"] = g; trials.append((g, t))
        elif field == "floor_lock":
            for k in rg.RATCHETS:
                if k != cur.get("floor_lock"):
                    t = copy.deepcopy(cur); t["floor_lock"] = k; trials.append((k, t))
        return trials

    field_order = ["goal", "stop", "push_usd", "risk", "hold", "gate", "floor_lock"]
    for rnd in range(max_rounds):
        any_change = False
        for field in field_order:
            # Rebuild candidates from the latest cur after every accepted move.
            if field == "goal": from_disp = cur.get("goal")
            elif field == "stop": from_disp = cur.get("stop")
            elif field == "hold": from_disp = cur.get("hold")
            elif field == "push_usd": from_disp = cur.get("push_usd")
            elif field == "risk": from_disp = f"{cur.get('risk_mode')} {cur.get('risk_value')}"
            elif field == "gate": from_disp = cur.get("gate")
            else: from_disp = cur.get("floor_lock")
            best = None
            for to_disp, trial in field_trials(field):
                st, rk = eval_t1(trial)
                _ow_log("contest_candidate", round=rnd + 1, field=field,
                        value=to_disp, pass_n=st.get("pass_n"),
                        best_days=st.get("best_days"),
                        median_days=st.get("median_days"),
                        worst_bal=st.get("worst_bal"),
                        worst_passing_bal=st.get("worst_passing_bal"),
                        first_pass_attempt=st.get("first_pass_attempt"))
                if rk > base_rank and (best is None or rk > best[3]):
                    best = (to_disp, trial, st, rk)
            if best is not None:
                to_disp, trial, st, rk = best
                changes.append({"field": field, "from": from_disp, "to": to_disp,
                                "reason": f"contest tune tier1: {desc(base_st)} -> {desc(st)}",
                                "before": summary(base_st), "after": summary(st)})
                cur = trial if field == "risk" else copy.deepcopy(trial)
                if field == "risk":
                    cur = trial
                base_st, base_rank = st, rk
                any_change = True
        if not any_change:
            break
    after = summary(base_st)
    changed = bool(changes)
    if changed:
        cfg["active_setting"] = cur
        reason = ("contest tune tier 1: " +
                  "; ".join(f"{c['field']} {c['from']} -> {c['to']}" for c in changes) +
                  f"; {desc(base_st)}")
        write_config(cfg, reason, source="overwatch_contest_tune", changes=changes)
    res = {"rc": 0, "elapsed_s": round(time.time() - t0, 2),
           "changed": changed, "before": before, "after": after,
           "changes": changes}
    _ow_job_done("contest_tune", **res)
    _ow_patch_state(phase="cycle", current_job=None, contest_result=after)
    _ow_log("contest_tune", changed=changed, before=before, after=after)
    return res


def _ow_gate_evidence():
    return {
        "old_arming_gate": "inactive; archived in old_config_backup; no measured gain",
        "old_arming_gate_evidence": "Not in simulator or config path. Every rule gate is scored in the gate audit and must show blocked entries and pass results.",
        "rule_gate": "scored each daily gate audit",
        "gate_learning": "weekly telemetry+ledger plates propose one gate change; accepted only if money rises on both tape halves",
        "promotion_gate": "fit passes, unseen passes, beats shuffled control, 100+ trades",
    }


def _ow_promote_legacy():
    _ow_sandbox_path()
    import scout_endless_loop as sel
    _ow_patch_state(phase="job:promotion", current_job="promotion",
                    last_action="checking promotion bar")
    cfg = _ow_read_cfg()
    old = cfg.get("active_setting")
    try:
        live_before = json.loads(_OW_LIVE_CFG.read_text(encoding="utf-8")).get("active_setting")
    except Exception:
        live_before = None
    win = sel.check_promotion()
    now = _ow_now()
    if not win:
        rec = {"at": now, "action": "no_change", "controller": "overwatch_optimizer",
               "reason": "no setting cleared all bars (fit pass, unseen pass, beats shuffle, 100+ trades)",
               "active_setting": old}
        with _OW_PROMO.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        _ow_job_done("promotion", action="no_change")
        _ow_patch_state(phase="cycle", current_job=None)
        return rec
    r = win["r"]
    new = sel._setting_from_row(r)
    # Daily learning may have improved the active setting inside proven bounds.
    # Do not let the endless promotion bar replace it with a grid row that has
    # a lower fit pass count.
    active_fit = None; active_rank = None; row_rank = None
    if old:
        try:
            _ow_sandbox_path()
            import racer_learn as _rl
            act_tiers, active_fit, _ = _rl.score_setting(old)
            active_rank = _rl.contest_rank(act_tiers)
            row_rank = _rl.contest_rank({"1k": win["r"].get("tier_1k", {})})
        except Exception:
            active_fit = None
    if active_rank is not None and row_rank is not None and active_rank >= row_rank:
        rec = {"at": now, "action": "keep", "controller": "overwatch_optimizer",
               "reason": (f"active tier-1 contest rank {active_rank[:4]} at or above "
                          f"promotion row {row_rank[:4]}; daily/contest tuning kept"),
               "active_fit_passes": active_fit, "promotion_fit_passes": win["fit"],
               "old_setting": old, "new_setting": new,
               "numbers": {"fit_passes": win["fit"], "unseen_passes": win["unseen"],
                           "beats_shuffled_control": win["sh_ok"], "trades": win["trades"],
                           "row_index": r.get("row_index"), "source": r.get("_source")}}
        with _OW_PROMO.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        _ow_job_done("promotion", action="keep", active_fit_passes=active_fit,
                     row_index=r.get("row_index"), reason=rec["reason"])
        _ow_patch_state(phase="cycle", current_job=None)
        _ow_log("promotion_keep_active", active_fit_passes=active_fit,
                row_fit_passes=win["fit"], row_index=r.get("row_index"),
                active_rank=active_rank, row_rank=row_rank)
        return rec
    live_changed = (live_before != new)
    changed = (new != old) or live_changed
    if changed:
        cfg["active_setting"] = new
        cfg["last_promotion"] = {
            "at": now, "row_index": r.get("row_index"),
            "fit_pass_n": win["fit"], "unseen_pass_n": win["unseen"],
            "beats_shuffle": win["sh_ok"], "trades": win["trades"],
            "source": r.get("_source"),
        }
        ch = [{"field": "active_setting", "from": old, "to": new,
               "reason": f"promotion bar: fit {win['fit']} passes, unseen {win['unseen']} passes, beats shuffle {win['sh_ok']}, trades {win['trades']}"}]
        write_config(cfg, "promotion bar cleared by row " + str(r.get("row_index")),
                     source="overwatch_promotion", changes=ch)
    rec = {"at": now, "action": "promote" if changed else "keep",
           "old_setting": old, "new_setting": new,
           "live_before": live_before, "live_after": new,
           "controller": "overwatch_optimizer",
           "numbers": {"fit_passes": win["fit"], "unseen_passes": win["unseen"],
                       "beats_shuffled_control": win["sh_ok"],
                       "trades": win["trades"], "row_index": r.get("row_index"),
                       "source": r.get("_source")},
           "note": "Promotion applies to new signals only. Open trades keep their exit plan. Human still taps trades in the app."}
    with _OW_PROMO.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    _ow_job_done("promotion", action=rec["action"], row_index=r.get("row_index"),
                 numbers=rec["numbers"])
    _ow_patch_state(phase="cycle", current_job=None)
    _ow_log("promotion", action=rec["action"], row_index=r.get("row_index"),
            fit=win["fit"], unseen=win["unseen"], sh_ok=win["sh_ok"], trades=win["trades"])
    return rec


def _ow_promote():
    """Promotion bar from Anthony: a setting is tuned and may move to the next
    tier when its closed-trade win rate is greater than 75%. Tier one first."""
    _ow_sandbox_path()
    import race_split as sp
    _ow_patch_state(phase="job:promotion", current_job="promotion",
                    last_action="checking 75% trade win-rate promotion bar on tune 62-91 only")
    _ow_log("job_start", job="promotion_rule")
    t0 = time.time()
    cfg = _ow_read_cfg()
    old = cfg.get("active_setting")
    now = _ow_now()
    order = ["1k", "10k", "25k", "100k"]
    if not old:
        rec = {"at": now, "action": "promotion_wait", "reason": "no active setting"}
        return rec
    try:
        tiers = {}
        for t in order:
            U = _ow_split_check(old, t).get("unseen") or {}
            tiers[t] = {
                "trades": U.get("trades"),
                "wins_trades": U.get("trade_wins"),
                "losses_trades": U.get("trade_losses"),
                "win_rate": U.get("win_rate"),
                "attempts": U.get("attempts"),
                "wins": U.get("wins"), "losses": U.get("losses"),
                "first_win_days": U.get("first_win_days"),
                "best_days": U.get("best_days"),
                "worst_bal": U.get("worst_bal_all"),
                "worst_winning_path": U.get("worst_winning_path"),
            }
    except Exception as e:
        rec = {"at": now, "action": "promotion_error", "error": str(e)}
        _ow_log("promotion_rule_error", error=str(e))
        _ow_patch_state(phase="cycle", current_job=None)
        return rec
    details = {}
    for t in order:
        st = tiers.get(t) or {}
        tr = int(st.get("trades") or 0)
        tw = int(st.get("wins_trades") or 0)
        tl = int(st.get("losses_trades") or 0)
        wr = float(st.get("win_rate") or 0.0)
        tuned = bool(tr > 0 and wr > 0.75)
        funded_met = _ow_funded_metrics({"unseen": st})
        details[t] = {
            "win_rate": round(wr, 4), "trades": tr, "wins": tw,
            "losses": tl, "tuned": tuned,
            "attempts": st.get("attempts"), "contest_wins": st.get("wins"),
            "contest_losses": st.get("losses"),
            "first_win_days": st.get("first_win_days"),
            "best_days": st.get("best_days"),
            "worst_bal": round(st.get("worst_bal"), 2) if st.get("worst_bal") is not None else None,
            "worst_winning_path": (round(st.get("worst_winning_path"), 2)
                                   if st.get("worst_winning_path") is not None else None),
            "funded_metrics": funded_met,
            "funded_rank": list(_ow_split_rank({"unseen": st})),
        }
    promoted_to = None
    for i, t in enumerate(order):
        if details[t]["tuned"]:
            promoted_to = order[i + 1] if i + 1 < len(order) else "complete"
        else:
            break
    hmeta = cfg.get("holdout") or {}
    promotion_blocked = bool(hmeta.get("failed")) and not bool(hmeta.get("fresh_holdout_available"))
    if promotion_blocked:
        promoted_to = None
        _ow_log("holdout_promotion_blocked", source="overwatch_promotion_rule",
                reason="active setting failed holdout 92-122; no fresh holdout available")
    try:
        import funded_tournament as _ft
        _holdout_label = _ft.holdout_status()["label"]
    except Exception:
        _holdout_label = None
    progress = {
        "at": now,
        "rule": ("funded_score order: contest pass prerequisite; net funded "
                 "paychecks after fees, 2+ win streak accounts, floor survival, "
                 "post-payout buffer; chronological forward data only"),
        "window": [sp.LEARN_END, sp.TUNE_END],
        "holdout_used_to_choose": False,
        "holdout_status": _holdout_label,
        "promotion_blocked": promotion_blocked,
        "tiers": details,
        "promoted_to": promoted_to,
        "all_tiers_tuned": all(details[t]["tuned"] for t in order),
    }
    prev = cfg.get("tier_progress") or {}
    prev_key = json.dumps({k: prev.get(k) for k in ("tiers", "promoted_to", "all_tiers_tuned")}, sort_keys=True)
    new_key = json.dumps({k: progress.get(k) for k in ("tiers", "promoted_to", "all_tiers_tuned")}, sort_keys=True)
    changed = (prev_key != new_key) and not promotion_blocked
    if changed:
        cfg["tier_progress"] = progress
        ch = [{"field": "tier_progress", "from": prev.get("promoted_to"),
               "to": promoted_to,
               "reason": "trade win rate > 75% promotion bar; " +
                         ", ".join(f"{t}={details[t]['win_rate']:.4f}" for t in order)}]
        write_config(cfg, "promotion bar check: " + ", ".join(
            f"{t} win_rate {details[t]['win_rate']:.4f} ({details[t]['wins']}/{details[t]['trades']})" for t in order),
            source="overwatch_promotion_rule", changes=ch)
    rec = {"at": now, "action": "tier_promotion" if promoted_to else "promotion_wait",
           "promoted_to": promoted_to, "tiers": details,
           "elapsed_s": round(time.time() - t0, 2), "changed": changed}
    try:
        with _OW_PROMO.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except Exception:
        pass
    _ow_job_done("promotion_rule", **rec)
    _ow_patch_state(phase="cycle", current_job=None, tier_progress=progress)
    _ow_log("promotion_rule", promoted_to=promoted_to, changed=changed,
            tiers=details)
    return rec


def _ow_gate_learning(force=False):
    """Weekly learning loop from the two console plates (feedback, not a
    buy filter).  Reads telemetry + ledger read only, proposes ONE gate
    change, tests it on both halves of the ledger tape, accepts only if
    money rises on both halves, and logs the decision."""
    try:
        import overwatch_gate_learning as gl
        res = gl.run_weekly(force=bool(force))
        latest = res.get("latest_proposal") or {}
        last = res.get("last_decision") or latest
        summary = {
            "week": res.get("week") or res.get("last_run_week"),
            "skipped": bool(res.get("skipped")),
            "gate": last.get("gate"),
            "action": last.get("action"),
            "change": last.get("change"),
            "decision": last.get("decision"),
            "line": last.get("line"),
            "applied": bool(last.get("applied")),
        }
        if last.get("decision") == "accepted" and last.get("applied"):
            try:
                _hindsight().record_change(
                    source="overwatch_gate_learning",
                    reason=(last.get("line") or last.get("change")
                            or "weekly gate change"),
                    changes=[{"field": "gate:" + str(last.get("gate")),
                              "from": last.get("action"),
                              "to": last.get("change")}],
                    key=(f"gate_learning:{last.get('week')}:"
                         f"{last.get('gate')}:{last.get('change')}"))
            except Exception:
                pass
        _ow_log("gate_learning", **summary)
        _ow_patch_state(gate_learning=summary)
        return {"rc": 0, **summary}
    except Exception as exc:
        _ow_log("gate_learning_error", error=str(exc))
        return {"rc": -1, "error": str(exc)}


def _ow_job(job):
    if job == "daily":
        r = _ow_call_racer_learn("daily")
        _ow_gate_audit()
        _ow_tune_params()
        _ow_contest_tune()
        _ow_promote()
        _ow_read_console_state()
        _ow_run_script("race_scenarios.py", [], "scenarios", timeout=1800)
        return r
    if job == "weekly":
        r = _ow_call_racer_learn("weekly")
        _ow_run_script("racer_learn.py", ["--lessons"], "lessons", timeout=1800)
        _ow_gate_learning()
        return r
    if job == "lessons":
        return _ow_run_script("racer_learn.py", ["--lessons"], "lessons", timeout=1800)
    if job == "coin-timing":
        return _ow_run_script("racer_learn.py", ["--coin-timing"], "coin_timing", timeout=300)
    if job == "self-improve":
        # RETIRED Dec 15: the old baseline read all 123 days (including the
        # 92-122 holdout) and no longer matches the clean racer. Use
        # racer_learn.py or the fast/middle/slow group contest shards.
        rec = {"rc": 0, "retired": True,
               "reason": "racer_self_improve.py retired; use race_group_contest.py / racer_learn.py"}
        _ow_job_done("self_improve", **rec)
        _ow_log("self_improve_retired", reason=rec["reason"])
        return rec
    if job == "funded":
        return _ow_run_script("race_funded.py", [], "funded", timeout=1800)
    if job == "promotion":
        r = _ow_promote()
        _ow_read_console_state()
        return r
    if job == "gate-audit":
        return _ow_gate_audit()
    if job == "gate-learning":
        return _ow_gate_learning(force=True)
    if job == "param-tune":
        return _ow_tune_params()
    if job == "contest-tune":
        return _ow_contest_tune()
    if job == "split-tune":
        return _ow_contest_tune()
    if job == "split-report":
        return _ow_run_script("race_split_report.py", [], "split_report", timeout=1800)
    if job == "scenarios":
        return _ow_run_script("race_scenarios.py", [], "scenarios", timeout=1800)
    if job == "contest-score":
        return _ow_run_script("contest_score.py", [], "contest_score", timeout=300)
    if job == "holdout-score":
        return _ow_run_script("race_holdout_score.py", [], "holdout_score", timeout=600)
    _ow_log("unknown_job", job=job)
    return None


def _ow_drain_requests():
    if not _OW_REQ.exists():
        return []
    lines = _OW_REQ.read_text(encoding="utf-8", errors="ignore").splitlines()
    _OW_REQ.write_text("", encoding="utf-8")
    out = []
    for line in lines:
        try:
            r = json.loads(line)
            j = r.get("job") or r
            if isinstance(j, str):
                out.append(j)
        except Exception:
            s = line.strip()
            if s:
                out.append(s)
    if out:
        _ow_log("requests_drained", jobs=out)
    return out


def _ow_ensure_sweep_job(runner=None):
    """Write or reuse sweep_job.json so every computer can claim shard numbers
    from one portable job file. The local controller also claims from it."""
    _ow_sandbox_path()
    path = _OW_SANDBOX / "sweep_job.json"
    claims = _OW_SANDBOX / "sweep_claims"
    claims.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            job = None
        if job and job.get("format") == "scout_sweep_job_v1":
            free = False
            has_contest = False
            for s in job.get("shards", []):
                if s.get("runner") == "race_contest":
                    has_contest = True
                if runner and s.get("runner") != runner:
                    continue
                stem = f"{job.get('job_id')}__shard_{int(s.get('shard', -1))}"
                # A OneDrive conflict copy (-Rainforest suffix) is still an
                # owned claim. Check every variant, not only the canonical file.
                occupied = any(claims.glob(p) for p in (
                    f"{stem}.json", f"{stem}-*.json", f"{stem}.json-*"))
                if not occupied:
                    free = True
                    break
            # Never overwrite a job that still has free contest shards for
            # remote workers, even when the local runner's shards are done.
            if free or (has_contest and runner in (None, "race_grid", "race_push")):
                return job
    doc = _ow_read_state()
    off = int(doc.get("offset") or 532)
    rnd = int(doc.get("round") or 14)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    job_id = f"job_{stamp}_{off}_{rnd}"
    shards = []
    for i in range(8):
        shards.append({"shard": i, "runner": "race_grid", "seed": rnd,
                       "offset": off + 14 * i, "rows": 14})
    for i in range(8):
        shards.append({"shard": 8 + i, "runner": "race_push", "seed": 0,
                       "offset": rnd * 7 + 7 * i, "rows": 7})
    job = {
        "format": "scout_sweep_job_v1",
        "job_id": job_id,
        "created_at": _ow_now(),
        "tape": {"bars": "race_bars.npz", "coin_timing": "racer_coin_timing.json",
                 "days": 123, "sha256": ""},
        "out_dir": "sweep_out",
        "claim_dir": "sweep_claims",
        "merge": {"race_grid": "race_grid_results.jsonl",
                  "race_push": "race_push_results.jsonl"},
        "shards": shards,
    }
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(job, indent=2), encoding="utf-8")
    _ow_replace(tmp, path)
    _ow_patch_state(offset=off + 8 * 14, round=rnd + 8,
                    sweep_job_id=job_id, sweep_job_at=_ow_now())
    _ow_log("sweep_job_written", job_id=job_id, offset_start=off,
            round_start=rnd, shards=len(shards))
    return job


def _ow_back_tape_refresh(run_if_stale=False):
    """Auto-load the Jan-Sep back tape and its strict-unseen score.

    The back tape never reads front days 92-122; its strict unseen window is
    1 Jan - 12 Aug (224 start days from race_tape_back.json). If the score is
    absent or stale for the active setting, optionally run race_back_score.py.
    Fail-soft: a missing tape is reported as not ready, never fatal.
    """
    _ow_sandbox_path()
    meta_p = _OW_SANDBOX / "race_tape_back.json"
    score_p = _OW_SANDBOX / "back_tape_score.json"
    if not meta_p.exists():
        return None
    try:
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
    except Exception as exc:
        _ow_log("back_tape_error", error=str(exc)[:160])
        return None
    tape_file = _OW_SANDBOX / str(meta.get("file") or "race_bars_back.npz")
    if not tape_file.exists():
        info = {"at": _ow_now(), "ready": False, "file": str(tape_file),
                "reason": "back tape file missing", "read_days_92_122": False}
        _ow_patch_state(back_tape=info)
        return info
    active = (_ow_read_cfg() or {}).get("active_setting") or {}
    score = {}
    try:
        if score_p.exists():
            score = json.loads(score_p.read_text(encoding="utf-8"))
    except Exception:
        score = {}
    score_setting = score.get("setting") if isinstance(score, dict) else None
    matches = bool(score_setting == active)
    stale = (not score) or (not matches) or (score.get("read_days_92_122") is not False)
    if stale and run_if_stale:
        _ow_log("back_tape_score_start", reason="missing or stale for active setting")
        _ow_run_script("race_back_score.py", ["--all-tiers"],
                       "back_score", timeout=1800)
        try:
            if score_p.exists():
                score = json.loads(score_p.read_text(encoding="utf-8"))
                score_setting = score.get("setting")
                matches = bool(score_setting == active)
                stale = (score.get("read_days_92_122") is not False)
        except Exception as exc:
            _ow_log("back_tape_score_reload_error", error=str(exc)[:160])
    tiers = {}
    for t in ("1k", "10k", "25k", "100k"):
        st = (((score.get("tiers") or {}).get(t) or {})
              .get("unseen_jan1_aug12") or {})
        tiers[t] = {k: st.get(k) for k in (
            "starts", "paths", "wins", "losses", "floor_hits", "early_stops",
            "trades", "trade_wins", "trade_win_rate", "path_win_rate",
            "worst_bal", "worst_winning_path", "median_days", "best_days")}
    info = {
        "at": _ow_now(),
        "ready": True,
        "source": str(tape_file),
        "file": str(tape_file.name),
        "t0_iso": meta.get("t0_iso"),
        "end_iso": meta.get("end_iso"),
        "days": meta.get("days"),
        "unseen_days": meta.get("unseen_days"),
        "overlap_days": meta.get("overlap_days"),
        "strict_unseen": "1 Jan - 12 Aug (224 start days)",
        "read_days_92_122": False,
        "score_available": bool(score),
        "score_matches_active_setting": matches,
        "score_stale": stale,
        "score_elapsed_s": score.get("elapsed_s") if isinstance(score, dict) else None,
        "tiers": tiers,
    }
    sig = json.dumps({"file": info["source"], "unseen_days": info["unseen_days"],
                      "score_available": info["score_available"],
                      "matches": matches, "stale": stale,
                      "tiers": tiers}, sort_keys=True, default=str)
    prev = (_ow_read_state().get("back_tape") or {})
    info["signature"] = sig
    _ow_patch_state(back_tape=info)
    if prev.get("signature") != sig:
        _ow_log("back_tape_loaded", file=info["file"],
                unseen_days=info["unseen_days"],
                score_available=info["score_available"],
                score_matches_active_setting=matches,
                read_days_92_122=False,
                tier1=tiers.get("1k"))
    return info


def _ow_cycle():
    doc = _ow_patch_state(phase="cycle_start", last_action="cycle start")
    cycle = int(doc.get("cycle") or 0) + 1
    _ow_log("cycle_start", cycle=cycle)
    try:
        _hindsight().sync_micro_adjustments()
        _hindsight().grade_due()
    except Exception:
        pass
    _ow_ensure_console()
    requested = _ow_drain_requests()
    for job in requested:
        _ow_job(job)
    if any(j in ("daily", "weekly") for j in requested):
        _ow_promote()
    doc = _ow_read_state()
    off = int(doc.get("offset") or 378)
    rnd = int(doc.get("round") or 3) + 1
    _ow_ensure_sweep_job("race_grid")
    _ow_run_script("sweep_worker.py",
                   ["--job-file", "sweep_job.json", "--claim",
                    "--runner", "race_grid", "--workers", "14",
                    "--worker-id", "overwatch-local"],
                   "grid_shard", timeout=1800)
    _ow_ensure_sweep_job("race_push")
    _ow_run_script("sweep_worker.py",
                   ["--job-file", "sweep_job.json", "--claim",
                    "--runner", "race_push", "--workers", "14",
                    "--worker-id", "overwatch-local"],
                   "push_shard", timeout=1800)
    # Auto-load the back tape into Overwatch state as soon as its meta, bars
    # and score are present. If the score is stale for the active setting,
    # run race_back_score.py automatically (one tier-1 active setting check).
    _ow_back_tape_refresh(run_if_stale=True)
    _ow_run_script("race_grid_shuffle.py", [], "shuffle_control", timeout=1800)
    _ow_promote()
    now = datetime.now(timezone.utc)
    today = now.date().isoformat()
    try:
        import overwatch_gate_learning as _week_gl
        week = _week_gl.week_key(now)
    except Exception:
        cal = now.astimezone().isocalendar()
        week = f"{cal[0]}-W{cal[1]:02d}"
    doc = _ow_read_state()
    if doc.get("last_daily_date") != today:
        _ow_job("daily")
        _ow_patch_state(last_daily_date=today)
    if doc.get("last_weekly_week") != week:
        _ow_job("weekly")
        _ow_patch_state(last_weekly_week=week)
    # Keep tuning the tier-1 contest day count every cycle.
    _ow_contest_tune(max_rounds=1)
    # Score contest shards written by any worker on the shared job file.
    try:
        if (_OW_SANDBOX / "contest_results.jsonl").exists():
            _ow_run_script("contest_score.py", [], "contest_score", timeout=300)
    except Exception as exc:
        _ow_log("contest_score_error", error=str(exc))
    _ow_read_console_state()
    try:
        nrows = 0
        for fn in ("race_grid_results.jsonl", "race_push_results.jsonl",
                   "race_push_memory_results.jsonl"):
            p = _OW_SANDBOX / fn
            if p.exists():
                with p.open(encoding="utf-8", errors="ignore") as f:
                    nrows += sum(1 for line in f if line.strip() and '"tier_1k"' in line)
    except Exception:
        nrows = None
    _ow_patch_state(cycle=cycle, last_cycle=_ow_now(), phase="sleeping",
                    rows_ranked=nrows, current_job=None,
                    last_action="cycle complete",
                    gate_status=_ow_gate_evidence())
    _ow_log("cycle_done", cycle=cycle, rows_ranked=nrows)
    return cycle


def _ow_heartbeat():
    while not _OW_STOP.wait(5):
        try:
            _ow_patch_state(alive=True)
        except Exception:
            pass


def _ow_init_state():
    doc = _ow_read_state()
    if doc.get("controller") and doc.get("started"):
        _ow_patch_state(alive=True)
        return doc
    try:
        old = json.loads((_OW_SANDBOX / "endless_loop_state.json").read_text(encoding="utf-8"))
    except Exception:
        old = {}
    def last_at(fn):
        try:
            lines = (_OW_SANDBOX / fn).read_text(encoding="utf-8").splitlines()
            for line in reversed(lines):
                r = json.loads(line)
                if r.get("at"):
                    return r["at"]
        except Exception:
            pass
        return None
    daily_at = last_at("racer_daily.jsonl")
    weekly_at = last_at("racer_weekly.jsonl")
    def date_of(s):
        try:
            return datetime.fromisoformat(str(s).replace("Z", "+00:00")).date().isoformat()
        except Exception:
            return None
    def week_of(s):
        try:
            import overwatch_gate_learning as _week_gl
            return _week_gl.week_key(s)
        except Exception:
            return None
    doc = {
        "controller": "overwatch_optimizer", "started": _OW_START,
        "heartbeat": _OW_START, "alive": True, "pid": os.getpid(),
        "phase": "starting", "cycle": 0,
        "round": int(old.get("round") or 3),
        "offset": int(old.get("offset") or 378),
        "rows_ranked": int(old.get("rows_ranked") or 456),
        "last_cycle": old.get("last_cycle"),
        "last_daily_date": date_of(daily_at), "last_weekly_week": week_of(weekly_at),
        "last_action": "starting Overwatch controller",
        "config_owner": str(_OW_CFG), "live_config": str(_OW_LIVE_CFG),
        "config_writes_only_by": "overwatch_optimizer",
        "log_file": str(_OW_LOG), "promotion_file": str(_OW_PROMO),
        "gate_status": _ow_gate_evidence(),
        "jobs_done": [],
        "old_endless_loop": "stopped and retired; refuses to run or promote",
    }
    _ow_write_state(doc)
    return doc


def _ow_main(argv=None):
    ap = argparse.ArgumentParser(description="Overwatch unified Scout controller")
    ap.add_argument("--run", action="store_true", help="run the always-on controller")
    ap.add_argument("--once", action="store_true", help="run one cycle and exit")
    ap.add_argument("--interval", type=int, default=60)
    ap.add_argument("--request", choices=["daily", "weekly", "lessons", "coin-timing",
                                          "self-improve", "funded", "promotion",
                                          "gate-audit", "gate-learning",
                                          "param-tune"])
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args(argv)
    if args.request:
        with _OW_REQ.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": _ow_now(), "job": args.request}) + "\n")
        running = False
        try:
            pid = int(_OW_LOCK.read_text(encoding="utf-8").strip())
            running = _ow_pid_alive(pid)
        except Exception:
            running = False
        _ow_log("request_queued", job=args.request, controller_running=running)
        print(f"queued {args.request}; Overwatch running={running}")
        return 0
    if args.status:
        print(json.dumps(_ow_read_state(), indent=2))
        return 0
    ok, pid = _ow_acquire_lock()
    if not ok:
        print(f"Overwatch already running pid={pid}")
        return 3
    _ow_log("controller_start", pid=os.getpid(), interval=args.interval)
    try:
        _ow_init_state()
        cfg = _ow_read_cfg()
        write_config(cfg, "controller startup sync", source="overwatch_startup")
        _ow_patch_state(phase="starting", last_action="claiming config and console")
        _ow_ensure_console()
        _ow_patch_state(alive=True, started=_OW_START, pid=os.getpid(),
                        gate_status=_ow_gate_evidence())
        hb = threading.Thread(target=_ow_heartbeat, daemon=True)
        hb.start()
        if args.once:
            _ow_cycle()
            return 0
        while not _OW_STOP.is_set():
            try:
                _ow_cycle()
            except Exception as e:
                _ow_log("cycle_error", error=str(e), traceback=traceback.format_exc())
                _ow_patch_state(phase="error", last_action="cycle error", last_error=str(e))
            end = time.time() + max(5, args.interval)
            while time.time() < end and not _OW_STOP.is_set():
                if _OW_REQ.exists():
                    break
                time.sleep(2)
        return 0
    finally:
        _OW_STOP.set()
        _ow_patch_state(alive=False, phase="stopped", last_action="controller stopped")
        _ow_log("controller_stop", pid=os.getpid())
        _ow_release_lock()


if __name__ == "__main__":
    raise SystemExit(_ow_main())
