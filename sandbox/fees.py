"""The real fee model. Every engine charges from here.

THE SCOUT'S PATH: Kraken Funded (the Kraken app challenge / funded account).
Everything in this repo is a Funded challenge trade, not a Kraken Pro
orderbook trade. owner's source, Kraken support "What Is Kraken Funded?"
(last updated 3 Dec 2026):

    "There are no other fees: no trading commissions during the challenge or
     in the funded state, and no withdrawal fees. Prices do include a 0.04%
     spread on each side of a trade. You buy a little above the market price
     and sell a little below. It's built into the price you see, so there's
     nothing extra to pay. On a $500 trade that's 20 cents each way, about
     40 cents to get in and out."

Kraken's Funded page says the same: "no commissions on any trade, just the
spread built into each trade".

So the Funded model is:

    per side      0.04%  (the spread, built into the price)
    round trip    0.08%  = $0.80 on a $1,000 trade
    maker/taker   no split, no rebate: a resting target and a market exit
                  cost the same spread
    extra slip    none. The spread IS the whole execution cost, so adding a
                  0.02% slip would charge the spread twice. A separate
                  0.02%/side slip is offered only as a stress column
                  ("funded_slip", 0.12% round trip = $1.20).
    holding cost  none. Funded is 1x only, no leverage, no margin, no
                  interest, and no swap or overnight fee. (Kraken Prop, a
                  different product on Kraken Pro, charges 0.033% a day of
                  margin funding on leveraged positions. Funded lists no
                  such fee and does not lend.)

The one other cost is the challenge fee, paid once up front ($20 on the
$1,000 plan). It is not per trade and never enters a trade's P&L or the push
level.

THE PRO ORDERBOOK TABLE BELOW IS NOT THE SCOUT'S PATH. It is kept for
reference only: the 0.40%/0.80% Kraken Pro tier schedule was wrongly applied
to Funded trades and every row priced with it is void.
"""
from __future__ import annotations

FUNDED = "funded"
FUNDED_SIDE = 0.0004          # 0.04% a side, the built-in spread
FUNDED_RT = 2 * FUNDED_SIDE   # 0.08% round trip = $0.80 per $1,000
SLIP = 0.0002                 # 0.02% a side, a stress only

# Per side, as fractions of the traded notional.
#   funded  -> the Scout's path (the pair is (spread side, spread side))
#   all the rest -> Kraken Pro orderbook, NOT the Scout's path
TIERS = {
    "funded": (FUNDED_SIDE, FUNDED_SIDE),
    # --- Pro orderbook table: NOT the Scout's path, do not price Scout rows ---
    "spot1": (0.0040, 0.0080),
    "spot2": (0.0030, 0.0060),
    "spot3": (0.0022, 0.0038),
    "spot6": (0.0012, 0.0025),
    "spot12": (0.0000, 0.0010),
    "fut1": (0.0002, 0.0005),
    "app": (0.0100, 0.0100),
    "krakenplus": (0.0000, 0.0000),
}
DEFAULT = FUNDED


def per_side(name, side="taker"):
    if name == FUNDED:
        return FUNDED_SIDE
    maker, taker = TIERS[name]
    return taker if side == "taker" else maker


def round_trip(name=DEFAULT, entry="taker", exit_="taker", slip=False):
    """Cost of both legs as a fraction of notional. Funded: 0.0008."""
    rt = per_side(name, entry) + per_side(name, exit_)
    if slip:
        rt += 2 * SLIP
    return rt


RT_DEFAULT = round_trip()                              # 0.0008
RT_SLIP = round_trip(slip=True)                        # 0.0012


def breakeven(name=DEFAULT, entry="taker", exit_="taker", slip=False):
    """The move a trade must make, in percent of price, just to pay for itself."""
    return 100.0 * round_trip(name, entry, exit_, slip=slip)


def breakeven_usd(name=DEFAULT, entry="taker", exit_="taker",
                  slip=False, stake=1000.0):
    """The same in dollars on the stake. Funded: $0.80 per $1,000."""
    return round_trip(name, entry, exit_, slip=slip) * stake


LABEL = {
    "funded": "Kraken Funded (0.04% spread a side, no commission)",
    "funded_slip": "Kraken Funded + 0.02% a side slip (stress)",
    # --- Pro orderbook: NOT the Scout's path ---
    "spot1": "Pro orderbook Tier 1 (0.40 / 0.80) - NOT the Scout's path",
    "spot2": "Pro orderbook Tier 2 (0.30 / 0.60) - NOT the Scout's path",
    "spot3": "Pro orderbook Tier 3 (0.22 / 0.38) - NOT the Scout's path",
    "spot6": "Pro orderbook Tier 6 (0.12 / 0.25) - NOT the Scout's path",
    "spot12": "Pro orderbook Tier 12 (0.00 / 0.10) - NOT the Scout's path",
    "fut1": "Pro futures Tier 1 (0.02 / 0.05) - NOT the Scout's path",
    "app": "Kraken app instant (1.00 + spread) - Pro, not Funded",
    "krakenplus": "Kraken+ (app fee waived, spread only) - Pro, not Funded",
}


def net_at(net_default, name, stake=1000.0, slip=False):
    """Re-price a net computed at the default fee to another model."""
    return net_default - (round_trip(name, slip=slip) - RT_DEFAULT) * stake
