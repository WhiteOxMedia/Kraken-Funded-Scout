"""test_push_rule.py — the push figure belongs to the tier.

Before: the code compared every trade against a flat $1.00.
Now: the tier's figure decides — $0.10 at the $1,000 tier, $1.00 elsewhere.

The comparison is the same one the scanner makes (net PnL >= figure). The push
is a trigger only: nothing here closes a trade.
Run: python test_push_rule.py
"""
import push_rule

TRADES = [
    ("a trade that touched +$0.40", 0.40),
    ("a trade that touched +$1.20", 1.20),
]
BEFORE_USD = 1.00          # the flat figure the code used before today


def main():
    tier = 1000
    now_usd = push_rule.push_usd(tier)
    print(f"tier ${tier:,} | figure before ${BEFORE_USD:.2f} | figure now ${now_usd:.2f}")
    print(f"10k tier keeps ${push_rule.push_usd(10000):.2f}")
    for label, net in TRADES:
        before = net >= BEFORE_USD
        after = push_rule.reached(net, tier)
        print(f"{label:32s} net ${net:5.2f} | before push={before} | now push={after}")


if __name__ == "__main__":
    main()
