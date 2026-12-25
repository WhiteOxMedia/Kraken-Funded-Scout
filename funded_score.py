"""Shared funded-paycheck scoring (2026-12-25).

The north star is recurring funded-account paychecks after the contest is
passed.  A contest pass is a prerequisite, not the score.  Every ranker in
this repo orders candidates by the same four facts, in this order:

1. lifetime net funded paper paychecks after contest entry fees;
2. accounts with 2+ consecutive funded wins, then the longest streak;
3. floor survival rate (lowest floor-ended percent);
4. post-payout buffer kept.

Only chronological forward/paper paths are allowed.  This module never
reshuffles paths and never runs a Monte Carlo.

Two tuple forms are exposed:
  score_key(metrics)  -- higher is better (use with reverse=True)
  sort_key(metrics)   -- lower is better (use with plain sorted())
"""
from __future__ import annotations

from typing import Any

ENTRY_FEES_USD = {1000: 20.0, 10000: 90.0, 25000: 250.0, 100000: 1000.0}
PLAYER_SHARE = 0.80
PAYCHECK_GROSS_FRAC = 0.12
PAYCHECK_NET_FRAC = PAYCHECK_GROSS_FRAC * PLAYER_SHARE  # 0.096 of principal
MISSING_DAYS_SENTINEL = 1.0e9


def entry_fee_usd(tier: int | float | str | None) -> float:
    """Contest entry fee for a Funded tier. Unknown tiers add no fee.

    Accepts numeric tiers (1000) and labels used by the sandbox/tournament
    ("1k", "10k", "25k", "100k", also "t1k").
    """
    if tier is None:
        return 0.0
    if isinstance(tier, str):
        key = tier.strip().lower().lstrip("t")
        if key in ("1k", "10k", "25k", "100k"):
            tier = {"1k": 1000, "10k": 10000,
                    "25k": 25000, "100k": 100000}[key]
    try:
        return float(ENTRY_FEES_USD.get(int(tier), 0.0))
    except (TypeError, ValueError):
        return 0.0


def net_paycheck_usd(principal: float, count: float = 1.0) -> float:
    """Net player paycheck for `count` gross 12% paychecks on principal P."""
    return float(principal) * PAYCHECK_NET_FRAC * float(count)


def net_after_entry_fees(net_paychecks_usd: float,
                         entry_fee: float = 0.0,
                         entries: float = 1.0) -> float:
    """Lifetime net paychecks after paying contest entry fees."""
    return round(float(net_paychecks_usd) - float(entry_fee) * float(entries), 2)


def net_of_fee_roi_pct(tier: int | float | None,
                       final_balance: float,
                       principal: float | None = None) -> float:
    """Exact net-of-fee ROI percent on the starting principal.

    Pass example on $25,000: final balance $28,000, fee $250, net profit
    $2,750, ROI = 11.0%.  Unknown tiers use the final balance as principal
    only when `principal` is given; otherwise return 0.0.
    """
    if principal is None:
        try:
            principal = float(tier)
        except (TypeError, ValueError):
            principal = 0.0
    if not principal or float(principal) <= 0:
        return 0.0
    return round(100.0 * (float(final_balance) - float(principal)
                          - entry_fee_usd(tier)) / float(principal), 6)


def _sources(metrics: dict[str, Any] | None):
    """Yield flat metric dicts: nested buckets first, then the outer dict."""
    if not isinstance(metrics, dict):
        return
    for key in ("funded", "funded_paper", "forward", "unseen", "totals", "metrics"):
        inner = metrics.get(key)
        if isinstance(inner, dict):
            yield inner
    yield metrics


def _get(metrics: dict[str, Any] | None, *keys, default=None):
    for src in _sources(metrics):
        for key in keys:
            if key in src and src[key] is not None:
                return src[key]
    return default


def _num(metrics, *keys, default: float = 0.0) -> float:
    value = _get(metrics, *keys, default=default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _bool(metrics, *keys):
    value = _get(metrics, *keys)
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "y", "pass", "ready")
    return bool(value)


def contest_pass_eligible(metrics: dict[str, Any] | None) -> bool:
    """Contest pass is a prerequisite filter, not the main score."""
    explicit = _bool(metrics, "contest_pass_eligible", "contest_passed", "eligible")
    if explicit is not None:
        return explicit
    pass_75 = _bool(metrics, "pass_75")
    if pass_75 is not None:
        return pass_75
    for key in ("contest_passes", "contest_pass_count", "passes", "funded_accounts"):
        if _num(metrics, key, default=0.0) > 0:
            return True
    for key in ("contest_pass_rate_pct", "contest_pass_rate", "path_win_rate",
                "pass_rate"):
        if _num(metrics, key, default=0.0) > 0:
            return True
    # Old contest-only records carry `wins`. Funded records carry explicit
    # funded win keys, so only use `wins` when they do not.
    has_funded = _get(metrics, "funded_wins_total", "paychecks",
                      "lifetime_net_paychecks_usd") is not None
    if not has_funded and _num(metrics, "wins", default=0.0) > 0:
        return True
    return False


def lifetime_net_paychecks_usd(metrics: dict[str, Any] | None) -> float:
    """Net funded paper paychecks after contest entry fees (USD)."""
    explicit = _get(metrics, "lifetime_net_paychecks_usd",
                    "net_paychecks_after_fees_usd",
                    "net_funded_paychecks_after_fees",
                    "net_paychecks_after_fees")
    if explicit is not None:
        return float(explicit)
    net_paid = _get(metrics, "dollars_paid_net", "net_paychecks_usd",
                    "gross_net_paychecks_usd", "net_usd")
    net_paid = float(net_paid or 0.0)
    fees = _get(metrics, "entry_fees_usd", "contest_entry_fees_usd")
    if fees is None:
        fee_each = _get(metrics, "entry_fee_usd", "contest_entry_fee_usd")
        if fee_each is not None:
            entries = _num(metrics, "contest_entries", "starts", "funded_accounts",
                           default=1.0)
            fees = float(fee_each) * max(0.0, entries)
        else:
            fees = 0.0
    return round(net_paid - float(fees), 2)


def _floor_survival(metrics: dict[str, Any] | None) -> float:
    explicit = _get(metrics, "floor_survival_rate")
    if explicit is not None:
        v = float(explicit)
        return v if v <= 1.0 else v / 100.0
    pct = _get(metrics, "floor_survival_pct")
    if pct is not None:
        return float(pct) / 100.0
    ended = _get(metrics, "floor_ended_pct_of_funded", "floor_ended_pct",
                 "floor_rate_pct")
    if ended is not None:
        return max(0.0, 1.0 - float(ended) / 100.0)
    rate = _get(metrics, "floor_ended_rate")
    if rate is not None:
        v = float(rate)
        return max(0.0, 1.0 - (v if v <= 1.0 else v / 100.0))
    return 0.0


def _post_payout_buffer(metrics: dict[str, Any] | None) -> float:
    """Post-payout buffer kept, as a fraction of principal when known."""
    explicit = _get(metrics, "post_payout_buffer_frac",
                    "post_payout_buffer_kept_frac")
    if explicit is not None:
        return float(explicit)
    pct = _get(metrics, "post_payout_buffer_pct_principal",
               "post_payout_buffer_kept_pct",
               "min_post_payout_buffer_pct_principal",
               "post_payout_min_buffer_pct")
    if pct is not None:
        v = float(pct)
        return v / 100.0 if abs(v) > 1.0 else v
    usd = _get(metrics, "post_payout_buffer_kept_usd",
               "post_payout_buffer_usd",
               "post_payout_min_buffer_usd")
    principal = _get(metrics, "principal", "funded_principal")
    if usd is not None:
        if principal and float(principal) > 0:
            return float(usd) / float(principal)
        return float(usd)
    return 0.0


def score_key(metrics: dict[str, Any] | None) -> tuple:
    """Ranking tuple; higher is better.

    Order: contest pass prerequisite, lifetime net paychecks after fees,
    accounts with 2+ funded wins, longest streak, floor survival (lowest
    floor-ended percent), post-payout buffer, then fewer days to first
    paycheck and more streak pairs as tie-breakers.
    """
    eligible = 1 if contest_pass_eligible(metrics) else 0
    net = round(lifetime_net_paychecks_usd(metrics), 2)
    streak_accounts = int(_num(metrics, "accounts_streak_ge2", "streak_accounts",
                               "funded_accounts_streak_ge2", default=0))
    longest = int(_num(metrics, "longest_streak", "longest_win_streak",
                       default=0))
    survival = round(_floor_survival(metrics), 6)
    buffer = round(_post_payout_buffer(metrics), 6)
    median_days = _get(metrics, "median_days_to_first_paycheck")
    try:
        days_key = -float(median_days) if median_days is not None else -MISSING_DAYS_SENTINEL
    except (TypeError, ValueError):
        days_key = -MISSING_DAYS_SENTINEL
    streak_pairs = int(_num(metrics, "streak_pairs", default=0))
    paychecks = int(_num(metrics, "paychecks", default=0))
    return (eligible, net, streak_accounts, longest, survival, buffer,
            days_key, streak_pairs, paychecks)


def sort_key(metrics: dict[str, Any] | None) -> tuple:
    """Ascending sort tuple (lower is better) built from score_key."""
    key = score_key(metrics)
    return tuple(-v for v in key)


def payout_policy_key(metrics: dict[str, Any] | None) -> tuple:
    """Chronological Policy A vs B score: net paychecks, 2+ wins, floor."""
    return (
        round(lifetime_net_paychecks_usd(metrics), 2),
        int(_num(metrics, "accounts_streak_ge2", "streak_accounts",
                 "funded_accounts_streak_ge2", default=0)),
        round(_floor_survival(metrics), 6),
    )


def choose_payout_policy(a_metrics: dict[str, Any] | None,
                         b_metrics: dict[str, Any] | None) -> str:
    """Return B only when B beats A on the chronological score; else A."""
    return "B" if payout_policy_key(b_metrics) > payout_policy_key(a_metrics) else "A"


def explain(metrics: dict[str, Any] | None) -> dict:
    """Human-readable numbers behind a rank key."""
    key = score_key(metrics)
    return {
        "contest_pass_prerequisite": bool(key[0]),
        "lifetime_net_paychecks_usd": key[1],
        "accounts_streak_ge2": key[2],
        "longest_streak": key[3],
        "floor_survival_rate": key[4],
        "post_payout_buffer_kept": key[5],
    }
