"""Detail of the best round-2 row: mean, worst 10, best 10, per-coin split."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np

import round2 as r2


def main():
    t0, t1 = r2.unix(r2.T0), r2.unix(r2.T1)
    coins = [r2.load_coin(p, t0, t1) for p in r2.PAIRS]
    T, goal, width, cap = 168, 2.0, 0.003, 0.04
    tr = []
    for c in coins:
        for e in r2.entries(c, T, t0, t1):
            rx, kind = r2.exit_ladder(e, goal, width, cap)
            tr.append(dict(pair=c["pair"], ts=e["ts0"],
                           net=rx * r2.STAKE - r2.FEE_USD, kind=kind))
    nets = np.asarray([t["net"] for t in tr])
    print(f"best row ladder goal $2 trail 0.3% cap 4% T=168h: n={len(nets)}")
    print(f"  mean {nets.mean():+.3f}  median {np.median(nets):+.3f}  "
          f"win {100*(nets>0).mean():.1f}%  total {nets.sum():+.2f}")
    print(f"  worst 10: {[round(float(x),2) for x in np.sort(nets)[:10]]}")
    print(f"  best 10:  {[round(float(x),2) for x in np.sort(nets)[-10:]]}")
    top10 = np.sort(nets)[-10:].sum()
    print(f"  top 10 winners sum {top10:+.2f}, share of total net "
          f"{100*top10/nets.sum():.0f}%")
    by = {}
    for t in tr:
        s = by.setdefault(t["pair"], [0, 0.0])
        s[0] += 1
        s[1] += t["net"]
    print("  per coin:")
    for p, (n, tot) in sorted(by.items(), key=lambda x: -x[1][1]):
        print(f"    {p:<8}{n:>4} trades  net {tot:+8.2f}  mean {tot/n:+6.2f}")
    losses = [t for t in tr if t["net"] < 0]
    print(f"  losing trades {len(losses)} of {len(tr)}:")
    for t in sorted(losses, key=lambda x: x["net"])[:12]:
        print(f"    {t['pair']:<8} "
              f"{datetime.fromtimestamp(t['ts'], timezone.utc):%Y-%m-%d %H:%M}"
              f"  {t['net']:+8.2f}  ({t['kind']})")
    # risk sizing
    for budget in (0.005, 0.01, 0.02):
        f = min(1.0, budget / cap)
        print(f"  risk budget {100*budget:.1f}%: size {100*f:.0f}%, "
              f"mean ${nets.mean()*f:+.2f}, worst ${nets.min()*f:+.2f}, "
              f"total ${nets.sum()*f:+.0f}")
    json.dump(tr, open(r2.OUT / "round2_best_trades.json", "w"))


if __name__ == "__main__":
    main()
