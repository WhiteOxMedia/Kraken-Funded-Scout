"""weekly_projection.py -- READ-ONLY +12% weekly projection and checkpoints.

WHAT THIS ANSWERS (Nov 12 ask):
  * What did the contest actually earn?
  * What did the gates bury, in GROSS GOAL dollars, and what was it worth
    after the measured duds/losses and fees? Those are different numbers.
  * What did the exit side leave on the table?
  * At the current calibrated cadence, what does the book need per trade to
    reach +12% by the weekly checkpoint? Where is the next checkpoint?
  * Does the measured evidence support a weekly +12% bar, or is that only a
    target? The model says which, with sample sizes.

READ-ONLY CONTRACT
  This module reads contest_account.json, contest_trades.jsonl,
  snapshot_outcomes.jsonl and (optionally) the local verdict study. It never
  places orders, changes contest state, writes the ledger, or changes guards.
  `main()` writes only its own weekly_projection.json report.

THE GATE MODEL (deliberately conservative)
  The hindsight scorer stamps each suppressed candidate with a 180-minute
  outcome and a 1.5% goal. This module prices one entry at the contest's
  observed notional:
    * goal reached -> +1.5%, minus the round-trip fee
    * goal missed  -> the 180-minute move, floored at -2.0% (stop), minus fee
  Gross goal dollars (winners x goal x notional) are shown separately and are
  NOT treated as spendable expectancy. A gate is only "positive" when it has
  n >= 20 and its 95% CI for mean net/trade is above zero.

THE CHECKPOINTS
  The +12% line is $11,200 from a $10,000 start. The weekly deadline is the
  contest start + 7 days. The checkpoint path is linear from the start to the
  target across those seven days; the view shows the required balance, the
  current balance against it, and the required daily pace from now. A missed
  checkpoint is a management fact, not an instruction to force a trade.
"""
from __future__ import annotations

import json
import math
import statistics
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent
MST = ZoneInfo("America/Denver")
STATE_FILE = BASE / "contest_account.json"
TRADES_FILE = BASE / "contest_trades.jsonl"
OUTCOMES_FILE = BASE / "snapshot_outcomes.jsonl"

TARGET_PCT = 12.0
DEATH_PCT = 3.0
WEEKLY_DAYS = 7.0
GATE_GOAL_PCT = 1.5          # hindsight_scorer.outcome(..., 1.5, 180)
GATE_STOP_PCT = -2.0         # conservative counterfactual stop
FEE_RT_PCT = 0.08            # contest close math
MIN_GATE_N = 20              # a gate must earn this many samples
RECENT_N = 20


def _num(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _ts(v):
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=MST)
        return dt
    except (TypeError, ValueError):
        return None


def _tcrit(df):
    """Two-sided 95% t critical; normal approximation for large samples."""
    table = {
        1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571,
        6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
        11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131,
        16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
        21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060,
        26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042,
        40: 2.021, 60: 2.000, 120: 1.980,
    }
    return table.get(df, 1.960 if df > 120 else 2.042)


def _state():
    try:
        raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("state is not an object")
        return raw
    except Exception:
        return {"start_balance": 10000.0, "current_balance": 10000.0,
                "tier": 10000, "contest_id": None}


def _applied_rows():
    """Applied close rows from the one canonical live trade feed."""
    rows = []
    try:
        import live_trade_feed as _ltf
        _root = Path(__file__).resolve().parent
        if Path(TRADES_FILE) == _root / "contest_trades.jsonl":
            raw = _ltf.load_closes(applied_only=True)
        else:
            raw = _ltf.load_closes(path=TRADES_FILE)
        for r in raw:
            if not isinstance(r, dict) or r.get("applied") is not True:
                continue
            net = _num(r.get("pnl_net"))
            ts = _ts(r.get("sold_at"))
            if net is None or ts is None:
                continue
            r["_ts"] = ts
            r["_net"] = net
            r["_size"] = _num(r.get("size")) or 0.0
            rows.append(r)
    except Exception as exc:
        try:
            import wire_health as _wh_wp
            _wh_wp.raise_alert("live_trades.jsonl",
                               f"weekly projection feed read failed: {exc}",
                               gate="weekly_projection")
        except Exception:
            pass
        return []
    rows.sort(key=lambda r: r["_ts"])
    return rows


def _stats(rows, remaining=1200.0):
    n = len(rows)
    if not n:
        return {"n": 0, "net": 0.0, "mean": None, "win_rate": None,
                "span_days": None, "closes_per_day": None,
                "rate_per_day": None, "eta_days": None}
    nets = [r["_net"] for r in rows]
    net = sum(nets)
    mean = net / n
    span = ((rows[-1]["_ts"] - rows[0]["_ts"]).total_seconds() / 86400.0
            if n > 1 else None)
    rate = (net / span) if span and span > 0 else None
    return {
        "n": n,
        "net": round(net, 2),
        "mean": round(mean, 4),
        "win_rate": round(sum(1 for x in nets if x > 0) / n, 4),
        "span_days": round(span, 4) if span is not None else None,
        "closes_per_day": round(n / span, 4) if span and span > 0 else None,
        "rate_per_day": round(rate, 4) if rate is not None else None,
        "eta_days": (round(remaining / rate, 2)
                     if rate and rate > 0 else None),
    }


def _window_stats(rows, days, now, remaining=1200.0):
    cutoff = now - timedelta(days=days)
    return _stats([r for r in rows if r["_ts"] >= cutoff], remaining)


def _current_rows(rows, state):
    start = _ts(state.get("contest_id"))
    if start is None:
        return []
    return [r for r in rows if r["_ts"] >= start]


def _gate_rows():
    """First suppression per (pair, rotation), with a graded outcome."""
    raw = []
    try:
        with open(OUTCOMES_FILE, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except (TypeError, ValueError):
                    continue
                if not isinstance(r, dict):
                    continue
                if r.get("kind") not in (None, "suppressed"):
                    continue
                o = r.get("outcome")
                if not isinstance(o, dict) or _num(o.get("mfe_pct")) is None:
                    continue
                r["_ts"] = _ts(r.get("ts"))
                if r["_ts"] is None:
                    continue
                raw.append(r)
    except OSError:
        return []
    first = {}
    for r in raw:
        rot = str(r.get("rot") or r["_ts"].strftime("%Y-%m-%d-%H"))
        first.setdefault((str(r.get("pair")), rot), r)
    return sorted(first.values(), key=lambda r: r["_ts"])


def _gate_report(notional):
    rows = _gate_rows()
    groups = {}
    for r in rows:
        o = r.get("outcome") or {}
        mfe = _num(o.get("mfe_pct")) or 0.0
        end = _num(o.get("end_move_pct")) or 0.0
        hit = mfe >= GATE_GOAL_PCT
        ret = (GATE_GOAL_PCT if hit else max(end, GATE_STOP_PCT)) - FEE_RT_PCT
        rec = {
            "gate": str(r.get("gate") or "unknown"),
            "pair": str(r.get("pair") or "?"),
            "ts": r["_ts"],
            "hit": hit,
            "ret": ret,
            "gross": GATE_GOAL_PCT if hit else 0.0,
            "mfe": mfe,
            "dd": _num(o.get("max_dd_pct")),
            "end": end,
        }
        groups.setdefault(rec["gate"], []).append(rec)

    table = []
    for gate, rs in groups.items():
        vals = [x["ret"] for x in rs]
        n = len(vals)
        mean = statistics.mean(vals) if n else 0.0
        sd = statistics.stdev(vals) if n > 1 else 0.0
        se = sd / math.sqrt(n) if n > 1 else None
        crit = _tcrit(n - 1) if n > 1 else None
        lo = mean - crit * se if se is not None else None
        hi = mean + crit * se if se is not None else None
        wins = sum(1 for x in rs if x["hit"])
        gross = sum(x["gross"] for x in rs) * notional / 100.0
        total_ev = sum(vals) * notional / 100.0
        table.append({
            "gate": gate,
            "n": n,
            "wins": wins,
            "win_rate": round(wins / n, 4) if n else None,
            "mean_pct": round(mean, 4),
            "ev_usd": round(mean * notional / 100.0, 2),
            "total_ev_usd": round(total_ev, 2),
            "gross_goal_usd": round(gross, 2),
            "ci_low_pct": round(lo, 4) if lo is not None else None,
            "ci_high_pct": round(hi, 4) if hi is not None else None,
            "positive": bool(n >= MIN_GATE_N and lo is not None and lo > 0),
        })
    table.sort(key=lambda x: -x["total_ev_usd"])
    first = rows[0]["_ts"] if rows else None
    last = rows[-1]["_ts"] if rows else None
    return {
        "unique_candidates": len(rows),
        "sample_start": first.isoformat() if first else None,
        "sample_end": last.isoformat() if last else None,
        "notional_usd": round(notional, 2),
        "goal_pct": GATE_GOAL_PCT,
        "stop_pct": GATE_STOP_PCT,
        "fee_rt_pct": FEE_RT_PCT,
        "gross_goal_usd": round(sum(x["gross_goal_usd"] for x in table), 2),
        "net_ev_usd": round(sum(x["total_ev_usd"] for x in table), 2),
        "positive_gates": [x["gate"] for x in table if x["positive"]],
        "gates": table,
    }


def _left_report(now, contest_start):
    try:
        import _verdict_study as vs
        graded = vs.grade_trades() or []
    except Exception as exc:
        return {"available": False, "error": str(exc), "days": 7,
                "n": 0, "realized": 0.0, "left": 0.0,
                "by_verdict": [], "current": None}
    cutoff = int((now - timedelta(days=7)).timestamp() * 1000)
    rows = [g for g in graded
            if int(g.get("ex_ms") or 0) >= cutoff]
    by = {}
    for g in rows:
        key = str(g.get("verdict") or "?").split(" - ")[0]
        rec = by.setdefault(key, {"verdict": key, "n": 0, "left": 0.0})
        rec["n"] += 1
        rec["left"] += float(g.get("left") or 0.0)
    by_verdict = sorted(
        ({"verdict": k, "n": v["n"], "left": round(v["left"], 2)}
         for k, v in by.items()), key=lambda x: -x["left"])
    current = None
    if contest_start is not None:
        cut = int(contest_start.timestamp() * 1000)
        cr = [g for g in graded if int(g.get("ex_ms") or 0) >= cut]
        current = {"n": len(cr),
                   "realized": round(sum(float(g.get("realized") or 0.0)
                                         for g in cr), 2),
                   "left": round(sum(float(g.get("left") or 0.0)
                                     for g in cr), 2)}
    return {
        "available": True,
        "days": 7,
        "n": len(rows),
        "realized": round(sum(float(g.get("realized") or 0.0)
                              for g in rows), 2),
        "left": round(sum(float(g.get("left") or 0.0) for g in rows), 2),
        "by_verdict": by_verdict,
        "current": current,
    }


def _checkpoints(state, now):
    start = _ts(state.get("contest_id"))
    start_bal = _num(state.get("start_balance")) or 10000.0
    current = _num(state.get("current_balance")) or start_bal
    target = round(start_bal * (1.0 + TARGET_PCT / 100.0), 2)
    death = round(start_bal * (1.0 - DEATH_PCT / 100.0), 2)
    if start is None:
        return {"available": False, "target": target,
                "death_line": death, "current": round(current, 2),
                "checkpoints": [], "weekly_status": "unknown"}
    deadline = start + timedelta(days=WEEKLY_DAYS)
    elapsed_days = max(0.0, (now - start).total_seconds() / 86400.0)
    days_left = max(0.0, (deadline - now).total_seconds() / 86400.0)
    path_now = start_bal + (target - start_bal) * min(
        elapsed_days / WEEKLY_DAYS, 1.0)
    checkpoints = []
    for day in range(1, int(WEEKLY_DAYS) + 1):
        due = start + timedelta(days=day)
        required = start_bal + (target - start_bal) * day / WEEKLY_DAYS
        gap = current - required
        if current >= target:
            status = "met"
        elif due <= now and gap < 0:
            status = "missed"
        elif gap >= 0:
            status = "ahead"
        else:
            status = "behind"
        checkpoints.append({
            "day": day,
            "due": due.isoformat(),
            "required_balance": round(required, 2),
            "gap_usd": round(gap, 2),
            "status": status,
            "hours_to_due": (round((due - now).total_seconds() / 3600.0, 1)
                             if due > now else 0.0),
        })
    next_cp = next((c for c in checkpoints if c["hours_to_due"] > 0), None)
    if current >= target:
        weekly = "WON"
    elif current <= death:
        weekly = "DEAD"
    elif now >= deadline:
        weekly = "WEEKLY BAR MISSED"
    else:
        weekly = "OPEN"
    remaining = max(target - current, 0.0)
    return {
        "available": True,
        "start": start.isoformat(),
        "weekly_deadline": deadline.isoformat(),
        "target": target,
        "death_line": death,
        "current": round(current, 2),
        "elapsed_days": round(elapsed_days, 3),
        "days_left": round(days_left, 3),
        "path_balance_now": round(path_now, 2),
        "gap_to_path_usd": round(current - path_now, 2),
        "remaining_usd": round(remaining, 2),
        "required_daily_from_now": (round(remaining / days_left, 2)
                                    if days_left > 0 else None),
        "weekly_bar_per_day": round((target - start_bal) / WEEKLY_DAYS, 2),
        "next_checkpoint": next_cp,
        "checkpoints": checkpoints,
        "weekly_status": weekly,
    }


def _current_goal(rows):
    goals = []
    for r in rows:
        g = _num(r.get("goal_pct"))
        if g and g > 0:
            goals.append(g)
    return statistics.median(goals) if goals else None


def _worth_floor_report(state, rows, cps, notional=None, current_rows=None):
    """The live worth-floor dial and the tranche it forces.

    The dial is a DOLLAR bar: effective x daily pace. It is not a generic
    leverage knob. A fire below the bar is resized UP to the smallest entry
    that pays it, but only inside the 3% guard's ceiling, the stress
    allowance and book room -- and the resize is skipped when the guard has
    no ceiling. Higher volatility usually makes the required entry SMALLER
    for a given bar (a higher goal_pct) while also shrinking the guard
    ceiling (window drawdown), so the dial is not a license to upsize a
    volatile coin.
    """
    try:
        import contest_account as _ca
        import background_scanner as _bs
    except Exception as exc:
        return {"available": False, "error": str(exc)}
    try:
        bal = float(state.get("current_balance") or 0.0)
        start = float(state.get("start_balance") or 10000.0)
        daily = _ca.daily_pace_usd(state)
        factors = _bs.worth_floor_auto_factors()
        frac = float(factors.get("effective") or 0.0)
        bar = daily * frac
        if notional is None or float(notional) <= 0:
            notional = statistics.median([r["_size"] for r in rows[-20:]
                                          if r.get("_size", 0) > 0]) \
                if rows else 0.0
        notional = float(notional or 0.0)
        if notional <= 0:
            notional = bal * 0.10
        goal = _current_goal(current_rows or rows) or 1.5
        ceiling = _ca.max_entry_usd(bal, 3.0, start)
        allowance = _ca.stress_allowance_usd(bal, start)
        try:
            watch = json.loads((BASE / "contest_watch.json").read_text(
                encoding="utf-8"))
            exposure = sum(float(r.get("size") or 0.0)
                           for r in watch.values() if isinstance(r, dict))
        except Exception:
            exposure = 0.0
        room = max(0.0, float(getattr(_bs, "MAX_AGGREGATE_EXPOSURE_FRAC", 0.6))
                   * bal - exposure)
        by_goal = {}
        for g in (1.0, 1.5, 2.0, 2.5, 3.0):
            try:
                pt = _ca.paying_tranche_usd(
                    notional, goal_pct=g, pace_bar_usd=bar,
                    ceiling_usd=ceiling, allowance_usd=allowance,
                    beta=1.0, book_room_usd=room)
                by_goal[f"{g:.1f}"] = {
                    "size_usd": round(float(pt.get("size") or 0.0), 2),
                    "ok": bool(pt.get("ok")),
                    "raised": bool(pt.get("raised")),
                    "pace_min_usd": round(float(pt.get("pace_min") or 0.0), 2),
                }
            except Exception as exc:
                by_goal[f"{g:.1f}"] = {"size_usd": 0.0, "ok": False,
                                       "error": str(exc)}
        assumed = by_goal.get(f"{goal:.1f}") or by_goal.get("1.5") or {}
        tranche = float(assumed.get("size_usd") or 0.0)
        gross = tranche * goal / 100.0
        ceilings = {}
        for dd in (2.0, 3.0, 5.0):
            try:
                ceilings[f"{dd:.1f}"] = round(_ca.max_entry_usd(bal, dd, start), 2)
            except Exception:
                ceilings[f"{dd:.1f}"] = 0.0
        recent20 = _stats(rows[-RECENT_N:], max(0.0, (cps.get("target") or 0.0) - bal))
        scaled_mean = (recent20["mean"] * tranche / notional
                        if recent20.get("mean") is not None and notional > 0
                        else None)
        scaled_rate = (scaled_mean * recent20["closes_per_day"]
                       if scaled_mean is not None and recent20.get("closes_per_day")
                       else None)
        return {
            "available": True,
            "auto": bool(factors.get("auto")),
            "base": round(float(factors.get("base") or 0.0), 4),
            "pace_factor": round(float(factors.get("pace") or 0.0), 4),
            "tide_factor": round(float(factors.get("tide") or 0.0), 4),
            "buffer_factor": round(float(factors.get("buffer") or 0.0), 4),
            "effective": round(frac, 4),
            "daily_pace_usd": round(daily, 2),
            "bar_usd": round(bar, 2),
            "notional_median_usd": round(notional, 2),
            "assumed_goal_pct": round(goal, 4),
            "tranche_assumed_usd": round(tranche, 2),
            "size_uplift_usd": round(tranche - notional, 2),
            "gross_at_goal_usd": round(gross, 2),
            "current_notional_pays_bar": bool(
                notional * goal / 100.0 + 1e-9 >= bar),
            "guard_ceiling_3pct_usd": round(ceiling, 2),
            "stress_allowance_usd": round(allowance, 2),
            "book_room_usd": round(room, 2),
            "open_exposure_usd": round(exposure, 2),
            "tranche_by_goal": by_goal,
            "guard_ceiling_by_dd": ceilings,
            "recent20_mean_usd": recent20.get("mean"),
            "scaled_mean_usd": round(scaled_mean, 4) if scaled_mean is not None else None,
            "scaled_rate_per_day": round(scaled_rate, 4) if scaled_rate is not None else None,
            "note": ("The bar is a dollar floor, not leverage. A higher goal "
                     "needs a SMALLER entry; higher profiled drawdown lowers "
                     "the guard ceiling. It can bridge only after the mean "
                     "per dollar is positive."),
        }
    except Exception as exc:
        return {"available": False, "error": str(exc)}


def _overwatch_report(state, rows, cps, now, notional=None):
    """The Nov 11 watchdog/overwatch pace bar and the $20 scalp target.

    Honest source note: the live scanner defines TAKE_IT_USD=20 and
    SCALP_TARGET_PCT=0.4, but TAKE_IT_USD is not wired into an exit order and
    the Sep 1 rule retired "counting the 20s" as the exit goal. The watchdog
    itself sets a 1.71%/day weekly pace bar, not a $20 per-trade entitlement.
    """
    try:
        import background_scanner as _bs
        goal_usd = float(getattr(_bs, "TAKE_IT_USD", 20.0) or 20.0)
        goal_pct = float(getattr(_bs, "SCALP_TARGET_PCT", 0.4) or 0.4)
    except Exception:
        goal_usd, goal_pct = 20.0, 0.4
    current = float(state.get("current_balance") or 0.0)
    start = float(state.get("start_balance") or 10000.0)
    target = float(cps.get("target") or round(start * 1.12, 2))
    remaining = max(target - current, 0.0)
    days_left = float(cps.get("days_left") or 0.0)
    recent20 = _stats(rows[-RECENT_N:], remaining)
    recent50 = _stats(rows[-50:], remaining)
    if notional is None or float(notional) <= 0:
        notional = (statistics.median([r["_size"] for r in rows[-20:]
                                       if r.get("_size", 0) > 0])
                    if rows else current * 0.10)
    notional = float(notional or current * 0.10)
    fee = notional * FEE_RT_PCT / 100.0
    goal_net = goal_usd - fee
    cadence = recent20.get("closes_per_day") or 0.0
    max_closes = cadence * days_left
    max_gross = max_closes * goal_usd
    required_winners = remaining / goal_usd if goal_usd > 0 else None
    needed_per_close = (remaining / max_closes) if max_closes > 0 else None
    required_closes_day = (required_winners / days_left
                           if required_winners is not None and days_left > 0
                           else None)
    recent7 = _window_stats(rows, 7, now, remaining)
    required_pace_pct = (remaining / current * 100.0 / days_left
                         if current > 0 and days_left > 0 else None)
    actual_pace_pct = (recent7.get("rate_per_day") / current * 100.0
                       if current > 0 and recent7.get("rate_per_day") is not None
                       else None)
    forecast = {}
    for name in ("contest_watchdog_playbook.json",
                 "_watchdog_forecast_playbook.json",
                 "_watchdog_forecast.json"):
        try:
            forecast = json.loads((BASE / name).read_text(encoding="utf-8"))
            if forecast.get("median_days") is not None:
                break
        except Exception:
            continue
    blockers = []
    if max_gross < remaining:
        blockers.append(f"every recent-cadence close at +${goal_usd:.0f} gross "
                        f"leaves ${remaining - max_gross:,.2f} of the gap")
    if required_closes_day is not None and cadence < required_closes_day:
        blockers.append(f"${goal_usd:.0f} per close needs {required_closes_day:.2f} "
                        f"closes/day; recent cadence is {cadence:.2f}")
    if forecast.get("weekly_bar") is False:
        blockers.append("the watchdog's recorded median is "
                        f"{forecast.get('median_days')} days, not weekly")
    return {
        "available": True,
        "scalp_goal_usd": round(goal_usd, 2),
        "scalp_goal_pct": round(goal_pct, 2),
        "goal_net_after_fee_usd": round(goal_net, 2),
        "goal_wired_to_exit": True,
        "source_note": ("The live TAKE IT is the watch row's goal_pct, routed "
                        "through the GET OUT close/clear path (Nov 12). "
                        "TAKE_IT_USD / SCALP_TARGET_PCT remain retired scalp "
                        "constants and are used here only as the $20 scenario."),
        "required_winners": round(required_winners, 2) if required_winners else None,
        "recent20_closes_per_day": round(cadence, 3),
        "recent50_closes_per_day": round(recent50.get("closes_per_day") or 0.0, 3),
        "max_closes_to_deadline": round(max_closes, 2),
        "max_gross_if_every_close_hits": round(max_gross, 2),
        "needed_per_close_usd": round(needed_per_close, 2) if needed_per_close else None,
        "required_closes_per_day": round(required_closes_day, 2) if required_closes_day else None,
        "weekly_bar_pct_per_day": round(TARGET_PCT / WEEKLY_DAYS, 3),
        "required_pace_pct_per_day": round(required_pace_pct, 3) if required_pace_pct else None,
        "recent7_pace_pct_per_day": round(actual_pace_pct, 3) if actual_pace_pct is not None else None,
        "forecast_median_days": forecast.get("median_days"),
        "forecast_weekly_bar": forecast.get("weekly_bar"),
        "supported": False,
        "blockers": blockers,
    }


def _projection(state, rows, gates, left, cps, now):
    current = _num(state.get("current_balance")) or 0.0
    start_bal = _num(state.get("start_balance")) or 10000.0
    target = round(start_bal * (1.0 + TARGET_PCT / 100.0), 2)
    remaining = max(target - current, 0.0)
    recent20 = _stats(rows[-RECENT_N:], remaining)
    recent50 = _stats(rows[-50:], remaining)
    recent7 = _window_stats(rows, 7, now, remaining)
    days_left = cps.get("days_left") or 0.0
    cadence = recent20.get("closes_per_day")
    required_mean = (remaining / (cadence * days_left)
                     if cadence and days_left > 0 else None)
    required_closes = (remaining / (recent20["mean"] * days_left)
                       if recent20.get("mean") and recent20["mean"] > 0
                       and days_left > 0 else None)
    baseline = (current + recent20["rate_per_day"] * days_left
                if recent20.get("rate_per_day") is not None else current)
    left_recovered = None
    if left.get("available"):
        left_recovered = current + ((recent7.get("net") or 0.0)
                                    + left.get("left", 0.0)) / 7.0 * days_left
    left_cover_pct = (left.get("left", 0.0) / remaining * 100.0
                      if remaining > 0 and left.get("available") else None)
    positive_gates = gates.get("positive_gates") or []
    supported = bool(
        required_mean is not None and recent20.get("mean") is not None
        and recent20["mean"] > 0 and recent20["mean"] >= required_mean
        and positive_gates
    )
    blockers = []
    if recent20.get("mean") is None or recent20["mean"] <= 0:
        blockers.append("recent 20 mean/trade is not positive")
    if not positive_gates:
        blockers.append("no gate has positive EV at n>=20 with a 95% CI above zero")
    if left_cover_pct is not None and left_cover_pct < 100:
        blockers.append(
            f"perfect capture of the last 7d left would cover only "
            f"{left_cover_pct:.0f}% of the remaining gap")
    if (required_mean is not None and recent20.get("mean") is not None
            and recent20["mean"] < required_mean):
        blockers.append(
            f"required mean is ${required_mean:,.2f}/trade at the recent "
            f"cadence; the recent mean is ${recent20['mean']:+,.2f}")
    return {
        "recent20": recent20,
        "recent50": recent50,
        "recent7": recent7,
        "required_daily_from_now": cps.get("required_daily_from_now"),
        "weekly_bar_per_day": cps.get("weekly_bar_per_day"),
        "required_mean_per_trade": (round(required_mean, 2)
                                    if required_mean is not None else None),
        "required_closes_per_day": (round(required_closes, 2)
                                    if required_closes is not None else None),
        "baseline_projected_balance": round(baseline, 2),
        "left_recovery_projected_balance": (round(left_recovered, 2)
                                            if left_recovered is not None
                                            else None),
        "left_cover_pct_of_gap": (round(left_cover_pct, 1)
                                  if left_cover_pct is not None else None),
        "gate_gross_goal_usd": gates.get("gross_goal_usd"),
        "gate_net_ev_usd": gates.get("net_ev_usd"),
        "positive_gates": positive_gates,
        "weekly_supported": supported,
        "blockers": blockers,
        "assumptions": {
            "gate_goal_pct": GATE_GOAL_PCT,
            "gate_stop_pct": GATE_STOP_PCT,
            "fee_rt_pct": FEE_RT_PCT,
            "gate_notional_usd": gates.get("notional_usd"),
            "recent_n": RECENT_N,
            "left_source": "verdict_study.grade_trades (local candle peaks)",
        },
    }


def build_report(now=None):
    now = now or datetime.now(MST)
    state = _state()
    rows = _applied_rows()
    contest_start = _ts(state.get("contest_id"))
    current_rows = _current_rows(rows, state)
    sizes = [r["_size"] for r in current_rows if r["_size"] > 0]
    if not sizes:
        sizes = [r["_size"] for r in rows[-5:] if r["_size"] > 0]
    notional = statistics.median(sizes) if sizes else (
        (_num(state.get("current_balance")) or 10000.0) * 0.10)
    gates = _gate_report(notional)
    left = _left_report(now, contest_start)
    cps = _checkpoints(state, now)
    worth = _worth_floor_report(state, rows, cps, notional=notional,
                                current_rows=current_rows)
    over = _overwatch_report(state, rows, cps, now, notional=notional)
    if worth.get("available") and over.get("available"):
        over["goal_pays_worth_bar"] = bool(
            over.get("goal_net_after_fee_usd", 0.0) >= worth.get("bar_usd", 0.0))
        if not over["goal_pays_worth_bar"]:
            over["blockers"].insert(
                0, f"the ${over['scalp_goal_usd']:.0f} scalp target nets "
                   f"${over['goal_net_after_fee_usd']:.2f} after fees, below "
                   f"the ${worth['bar_usd']:.2f} worth-floor bar")
    proj = _projection(state, rows, gates, left, cps, now)
    if worth.get("available") and over.get("available"):
        for _b in (over.get("blockers") or []):
            proj["blockers"].append(_b)
        if (worth.get("scaled_mean_usd") is not None
                and proj["recent20"].get("mean") is not None
                and worth["scaled_mean_usd"] < proj["recent20"]["mean"]):
            proj["blockers"].append(
                "worth-floor size uplift amplifies a negative mean: "
                f"${worth['scaled_mean_usd']:.2f}/trade at the larger tranche "
                f"vs ${proj['recent20']['mean']:.2f} at the current size")
    proj["worth_floor"] = worth
    proj["overwatch"] = over
    start_bal = _num(state.get("start_balance")) or 10000.0
    current = _num(state.get("current_balance")) or start_bal
    target = round(start_bal * (1.0 + TARGET_PCT / 100.0), 2)
    return {
        "generated_at": now.isoformat(),
        "actual": {
            "start_balance": round(start_bal, 2),
            "current_balance": round(current, 2),
            "target": target,
            "death_line": round(start_bal * (1.0 - DEATH_PCT / 100.0), 2),
            "remaining": round(max(target - current, 0.0), 2),
            "contest_pnl": round(current - start_bal, 2),
            "contest_pct": round((current / start_bal - 1.0) * 100.0, 4)
            if start_bal else None,
            "contest_start": (contest_start.isoformat()
                              if contest_start else None),
            "n": len(current_rows),
            "wins": sum(1 for r in current_rows if r["_net"] > 0),
            "avg_size": round(notional, 2),
        },
        "gates": gates,
        "left": left,
        "checkpoints": cps,
        "worth_floor": worth,
        "overwatch": over,
        "projection": proj,
    }


def main():
    rep = build_report()
    out = BASE / "weekly_projection.json"
    out.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    a = rep["actual"]
    c = rep["checkpoints"]
    g = rep["gates"]
    p = rep["projection"]
    print("WEEKLY +12% PROJECTION")
    print(f"actual: ${a['current_balance']:,.2f}  PnL ${a['contest_pnl']:+,.2f}"
          f"  target ${a['target']:,.2f}  to go ${a['remaining']:,.2f}"
          f"  ({a['n']} closes)")
    print(f"weekly: {c.get('weekly_status')}  deadline {c.get('weekly_deadline')}"
          f"  next checkpoint {c.get('next_checkpoint')}")
    print(f"gates: {g.get('unique_candidates')} unique candidates  "
          f"gross goal ${g.get('gross_goal_usd'):,.2f}  "
          f"net EV ${g.get('net_ev_usd'):+,.2f}  "
          f"positive n>=20: {g.get('positive_gates') or 'none'}")
    w = rep.get("worth_floor") or {}
    if w.get("available"):
        print(f"worth: {w['effective']*100:.1f}% of ${w['daily_pace_usd']:,.0f}"
              f"/day = ${w['bar_usd']:,.2f} bar | median "
              f"${w['notional_median_usd']:,.2f} at {w['assumed_goal_pct']:.2f}%"
              f" | 1.5% needs ${w['tranche_by_goal']['1.5']['size_usd']:,.2f}")
    o = rep.get("overwatch") or {}
    if o.get("available"):
        print(f"overwatch: ${o['scalp_goal_usd']:.0f} goal nets "
              f"${o['goal_net_after_fee_usd']:.2f} | {o['required_winners']:.1f} "
              f"wins needed | max gross at cadence "
              f"${o['max_gross_if_every_close_hits']:,.2f} | needs "
              f"${o['needed_per_close_usd']:,.2f}/close")
    if rep["left"].get("available"):
        print(f"left 7d: ${rep['left']['left']:,.2f}  "
              f"realized ${rep['left']['realized']:+,.2f}")
    print(f"recent20: n={p['recent20']['n']} mean ${p['recent20']['mean']:+,.2f}"
          f"  $/day {p['recent20']['rate_per_day']:+,.2f}"
          f"  required mean ${p['required_mean_per_trade']:,.2f}/trade"
          f"  supported={p['weekly_supported']}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
