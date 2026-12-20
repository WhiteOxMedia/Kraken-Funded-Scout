"""push_rule.py — the PnL figure that lets the phone push fire (Dec 11).

Anthony's rule, in his words: "the push firs after the PnL reaches +$1.00 ... In
the 1k tier it change to be +$0.10 when the push happens."

So the figure belongs to the TIER, not to the code. A trade is tracked from the
moment it opens; the push fires the first time that trade's net PnL reaches the
tier figure. The push is a trigger for the phone only — it never closes a trade.
The trade still runs to its target, its stop, its 120-minute clock or a
quick-fail exit.

This module is the one place the figure is written down.
"""

# Tier balance -> push figure. The $1,000 tier: ten cents.
TIER_PUSH_USD = {1000: 0.10}

# Every tier not named above keeps the original dollar.
DEFAULT_PUSH_USD = 1.00


def push_usd(balance=None) -> float:
    """The push figure for a tier. Unknown tier -> the default dollar."""
    try:
        b = int(round(float(balance)))
    except (TypeError, ValueError):
        return DEFAULT_PUSH_USD
    return float(TIER_PUSH_USD.get(b, DEFAULT_PUSH_USD))


def reached(net, balance=None) -> bool:
    """True when this trade's net PnL has reached the tier figure."""
    try:
        n = float(net)
    except (TypeError, ValueError):
        return False
    return n >= push_usd(balance)
