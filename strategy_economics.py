"""STRATEGY ECONOMICS — the money rule the gates must obey.

The scanner can be very good at selecting volatility and still lose money:
a 1.9% goal against a 2.5% stop cannot pay a 0.08% round trip, and a 38%
win rate with a 0.88 payoff is not a calibration problem — it is a negative
expectancy problem.

This module is the single source of truth for that arithmetic. It does NOT
place orders, change goals, or write the ledger. It answers four questions:

  * What win rate does this goal/stop/fee combination need?
  * What is the realized net edge, with a lower confidence bound?
  * How much notional is required to make the weekly pace, inside a cap?
  * Should new risk be allowed at all?

The scanner reads ``allow_new_risk`` before a fire; the governor and console
read the same plan. A negative-edge book is allowed to keep scanning and
collect evidence, but it is not allowed to put new money at risk.
"""
from __future__ import annotations

import math
import statistics

FEE_RT_PCT = 0.08          # contest round-trip cost, percent of notional
MIN_REWARD_RISK = 1.25     # net reward / net risk required for a new setup
MIN_EDGE_N = 20            # evidence floor for a full-size edge verdict
PROBE_FRAC = 0.10          # size fraction while evidence is still forming
PROBE_MAX_CONSEC_LOSSES = 2  # two paid probes in a row stop the probing
MAX_GOAL_PCT = 3.0         # the scanner's goal band ceiling
EDGE_WINDOW = 50           # recent closes used for the live verdict


def _num(v, default=None):
    try:
        if v is None or v == "":
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


def net_reward_pct(goal_pct, fee_pct=FEE_RT_PCT):
    """The dollars a winning close keeps after the round trip, in percent."""
    return max(0.0, float(goal_pct) - float(fee_pct))


def risk_pct(stop_pct, fee_pct=FEE_RT_PCT):
    """The dollars a losing close gives up after the round trip, in percent."""
    return max(0.0, float(stop_pct) + float(fee_pct))


def payoff_ratio(goal_pct, stop_pct, fee_pct=FEE_RT_PCT):
    risk = risk_pct(stop_pct, fee_pct)
    return (net_reward_pct(goal_pct, fee_pct) / risk) if risk > 0 else None


def break_even_win_rate(goal_pct, stop_pct, fee_pct=FEE_RT_PCT):
    """Win rate at which the fee-aware payoff exactly breaks even."""
    reward = net_reward_pct(goal_pct, fee_pct)
    risk = risk_pct(stop_pct, fee_pct)
    if reward + risk <= 0:
        return None
    return risk / (reward + risk)


def expectancy_pct(win_rate, goal_pct, stop_pct, fee_pct=FEE_RT_PCT):
    """Expected net percent per close at a given win rate."""
    if win_rate is None:
        return None
    p = min(max(float(win_rate), 0.0), 1.0)
    return (p * net_reward_pct(goal_pct, fee_pct)
            - (1.0 - p) * risk_pct(stop_pct, fee_pct))


def goal_floor_for_rr(stop_pct, fee_pct=FEE_RT_PCT,
                      min_rr=MIN_REWARD_RISK, max_goal=MAX_GOAL_PCT):
    """Smallest goal that clears the fee-aware reward/risk bar.

    Returns ``(goal, ok)``. ``ok`` is False when the required goal is above
    the scanner's own ceiling — a setup that cannot pay its risk should be
    skipped, not given a fake goal.
    """
    required = float(stop_pct) * float(min_rr) + float(fee_pct)
    return min(float(max_goal), required), required <= float(max_goal)


def edge_stats(rows, window=EDGE_WINDOW, min_n=MIN_EDGE_N):
    """Realized net edge from applied closes, with a 95% lower bound."""
    nets = []
    for row in list(rows or [])[-int(window):]:
        if not isinstance(row, dict):
            continue
        net = _num(row.get("_net"), _num(row.get("pnl_net")))
        if net is not None:
            nets.append(float(net))
    n = len(nets)
    if not n:
        return {"n": 0, "mean": None, "lower": None, "upper": None,
                "win_rate": None, "avg_win": None, "avg_loss": None,
                "payoff": None, "break_even": None, "positive": False,
                "confirmed": False}
    mean = statistics.mean(nets)
    sd = statistics.stdev(nets) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n > 1 else None
    lower = mean - 1.96 * se if se is not None else None
    upper = mean + 1.96 * se if se is not None else None
    wins = [x for x in nets if x > 0]
    losses = [x for x in nets if x <= 0]
    avg_win = statistics.mean(wins) if wins else None
    avg_loss = statistics.mean(losses) if losses else None
    payoff = (avg_win / abs(avg_loss)
              if avg_win is not None and avg_loss not in (None, 0) else None)
    win_rate = len(wins) / n
    return {
        "n": n,
        "mean": round(mean, 4),
        "lower": round(lower, 4) if lower is not None else None,
        "upper": round(upper, 4) if upper is not None else None,
        "win_rate": round(win_rate, 4),
        "avg_win": round(avg_win, 4) if avg_win is not None else None,
        "avg_loss": round(avg_loss, 4) if avg_loss is not None else None,
        "payoff": round(payoff, 4) if payoff is not None else None,
        "break_even": (round(1.0 / (1.0 + payoff), 4)
                       if payoff not in (None, 0) else None),
        "positive": bool(mean > 0),
        "confirmed": bool(n >= int(min_n) and lower is not None and lower > 0),
    }


def probe_loss_streak(rows, window=EDGE_WINDOW):
    """Consecutive losing closes at the end of the PROBE-only history.

    Only rows stamped ``setup.probe`` count. A full-size loss is not a
    reason to stop probing, and untagged legacy closes are not silently
    treated as probes. No probe history = no pause yet.
    """
    streak = 0
    for row in reversed(list(rows or [])[-int(window):]):
        if not isinstance(row, dict):
            continue
        setup = row.get("setup") if isinstance(row.get("setup"), dict) else {}
        if not setup.get("probe"):
            break                    # a full-size close resets the probe streak
        net = _num(row.get("_net"), _num(row.get("pnl_net")))
        if net is None:
            continue
        if net <= 0:
            streak += 1
        else:
            break
    return streak


def recent_cadence(rows, window=EDGE_WINDOW):
    """Closes/day over the same recent window used for the edge verdict."""
    stamps = []
    for row in list(rows or [])[-int(window):]:
        if isinstance(row, dict) and row.get("_ts") is not None:
            try:
                stamps.append(row["_ts"])
            except Exception:
                continue
    if len(stamps) < 2:
        return 0.0
    span = (max(stamps) - min(stamps)).total_seconds() / 86400.0
    return (len(stamps) / span) if span > 0 else 0.0


def target_size_usd(remaining_usd, days_left, cadence, goal_pct,
                    fee_pct=FEE_RT_PCT):
    """Notional needed for each close to pay its share of the remaining gap."""
    remaining = max(0.0, float(remaining_usd or 0.0))
    days = max(0.0, float(days_left or 0.0))
    cadence = max(0.0, float(cadence or 0.0))
    net = net_reward_pct(goal_pct, fee_pct)
    if days <= 0 or cadence <= 0 or net <= 0:
        return None
    needed_per_close = (remaining / days) / cadence
    return needed_per_close / (net / 100.0)


def assess(rows, *, remaining_usd, days_left, cadence, goal_pct, stop_pct,
           max_size_usd=None, max_cadence=None, window=EDGE_WINDOW,
           entry_ctx=None):
    """The complete money verdict for a new fire.

    ``allow_new_risk`` is deliberately conservative: a confirmed positive
    lower bound, a fee-aware reward/risk that clears the bar, and a target
    size that fits the risk cap (or a cadence that fits the cap). A negative
    book may keep scanning; it may not keep paying tuition.
    """
    edge = edge_stats(rows, window=window)
    goal = _num(goal_pct, 0.0) or 0.0
    stop = max(0.1, _num(stop_pct, 0.0) or 0.0)
    rr = payoff_ratio(goal, stop)
    required_win = break_even_win_rate(goal, stop)
    expected = expectancy_pct(edge.get("win_rate"), goal, stop)
    required_size = target_size_usd(remaining_usd, days_left, cadence, goal)
    cap = _num(max_size_usd)
    max_cad = _num(max_cadence)

    reasons = []
    if edge.get("n", 0) < MIN_EDGE_N:
        verdict = "WAIT FOR SAMPLE"
        allow = False
        reasons.append(f"only {edge.get('n', 0)} closes in the edge window; "
                       f"need {MIN_EDGE_N}")
    elif not edge.get("positive"):
        verdict = "NO POSITIVE EDGE"
        allow = False
        reasons.append(f"recent mean is ${edge.get('mean'):+,.2f}/close")
    elif not edge.get("confirmed"):
        # Positive mean but the 95% lower bound still touches zero: this is
        # evidence-forming, not a full-size trade canvas. It may only probe.
        verdict = "PROBE"
        allow = False
        reasons.append("positive mean but the 95% lower bound still touches "
                       "zero — probe size only")
    else:
        verdict = "TRADE"
        allow = True

    if rr is not None and rr < MIN_REWARD_RISK:
        allow = False
        verdict = "REWARD/RISK SHORT"
        reasons.append(f"net reward/risk {rr:.2f} < {MIN_REWARD_RISK:.2f}")
    if cap is not None and required_size is not None:
        if required_size > cap:
            # size cannot carry the pace; a higher cadence can still make it
            need_cadence = ((float(remaining_usd) / max(float(days_left), 1e-9))
                            / max(cap * net_reward_pct(goal) / 100.0, 1e-9))
            if max_cad is None or need_cadence > max_cad:
                allow = False
                verdict = "TARGET UNREACHABLE"
                reasons.append(
                    f"needs ${required_size:,.0f}/close; the risk cap is "
                    f"${cap:,.0f} and {need_cadence:.2f} closes/day "
                    f"exceeds the {max_cad or 0:.1f}/day ceiling")
    if edge.get("win_rate") is not None and required_win is not None:
        reasons.append(
            f"break-even win rate {required_win:.1%}; realized "
            f"{edge.get('win_rate'):.1%}")

    # LIVE PROBE (Nov 12, corrected): a probe is evidence-forming risk, so
    # it is only for a POSITIVE mean whose lower bound is not confirmed yet.
    # A negative book gets no live probe at all — that was the leak: the old
    # gate let "NO POSITIVE EDGE" and "REWARD/RISK SHORT" probe, so the loop
    # could pay the same negative edge over and over. Also stop probing after
    # two consecutive losing closes; a probe streak is not evidence, it is a
    # repeated loss. The mistake-memory gate still hard-blocks contexts.
    probe_size = (min(float(cap), max(50.0, float(cap) * 0.25))
                  if cap is not None and cap > 0 else None)
    _probe_loss_streak = probe_loss_streak(rows, window=window)
    allow_probe = bool(
        not allow and verdict == "PROBE"
        and probe_size is not None and probe_size >= 50.0
        and edge.get("n", 0) >= MIN_EDGE_N
        and edge.get("positive")
        and rr is not None and rr >= MIN_REWARD_RISK
        and _probe_loss_streak < PROBE_MAX_CONSEC_LOSSES)
    if allow_probe:
        reasons.append(
            f"live probe ${probe_size:,.0f} (25% of the risk cap); "
            "full size still refused")
    elif verdict == "PROBE" and _probe_loss_streak >= PROBE_MAX_CONSEC_LOSSES:
        reasons.append(
            f"probe paused: last {_probe_loss_streak} closes lost — wait for "
            "a win before paying another")

    # THE EARNING SLICE (Dec 11): the verdict above is about the WHOLE book,
    # and it stays. An entry that belongs to the slice the record shows earns
    # is judged by that slice instead of one mean over all closes. The slices
    # are data (`earn_slice.json`, written by the study), never typed here.
    slice_hit = None
    if not allow and entry_ctx:
        try:
            import earn_slice as _es
            slice_hit = _es.match(entry_ctx)
        except Exception as _slice_exc:      # noqa: BLE001 - keep the gate honest
            slice_hit = None
        if slice_hit:
            allow = True
            verdict = "SLICE ALLOWED"
            reasons.insert(0, (
                f"this entry is in {slice_hit['label']}: "
                f"{slice_hit['n']} closes, {slice_hit['win_pct']}% win, "
                f"${slice_hit['mean_net_usd']:+.2f} mean net (t "
                f"{slice_hit['t']}) — the gate still refuses the rest"))

    return {
        "verdict": verdict,
        "allow_new_risk": bool(allow),
        "slice": slice_hit,
        "allow_probe": allow_probe,
        "probe_loss_streak": _probe_loss_streak,
        "probe_paused": bool(verdict == "PROBE" and not allow_probe),
        "probe_size_usd": (round(probe_size, 2)
                           if probe_size is not None else None),
        "edge": edge,
        "goal_pct": round(goal, 4),
        "stop_pct": round(stop, 4),
        "fee_pct": FEE_RT_PCT,
        "net_reward_pct": round(net_reward_pct(goal), 4),
        "risk_pct": round(risk_pct(stop), 4),
        "reward_risk": round(rr, 3) if rr is not None else None,
        "required_win_rate": (round(required_win, 4)
                              if required_win is not None else None),
        "expected_pct": (round(expected, 4)
                         if expected is not None else None),
        "remaining_usd": round(float(remaining_usd or 0.0), 2),
        "days_left": round(float(days_left or 0.0), 3),
        "cadence": round(float(cadence or 0.0), 3),
        "required_size_usd": (round(required_size, 2)
                              if required_size is not None else None),
        "max_size_usd": round(cap, 2) if cap is not None else None,
        "target_fits_cap": (required_size <= cap
                            if required_size is not None and cap is not None
                            else None),
        "reasons": reasons,
    }
