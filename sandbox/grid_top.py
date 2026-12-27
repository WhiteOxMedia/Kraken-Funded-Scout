"""Take the best combinations from the wide grid and run them on the other tapes.

Nothing is called good on one tape. This replays the winners from the longest
print tape on the 3-coin October tape and the 6-coin November tape.

Usage:
    python sandbox/grid_top.py --from grid_sol-aug.json --top 100
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

import chal
import grid
import printsim as ps

OUT = Path(__file__).resolve().parent


def replay(tape, rows, tag):
    taps = grid.load([t for t in ps.TAPES if t["key"] == tag][0])
    if not taps["pairs"]:
        print(f"{tag}: no prints")
        return []
    out = []
    for r in rows:
        cfg = dict(cap=r["cap"], goal=r["goal"], trail=r["trail"],
                   clock=r["clock"],
                   wide=None if r["wide"] == "off" else float(r["wide"]))
        tot = dict(pass_n=0, fail_n=0, unfin_n=0, trades=0, wins=0, net=0.0,
                   worst=0.0, dd=0.0, loss_run=0, no_push=0, setups=0, dists=[])
        for pt in taps["pairs"]:
            x = grid.run_pair(taps, pt, r["family"], r["spike"], r["push"],
                              r["stake"], cfg)
            for k in ("pass_n", "fail_n", "unfin_n", "trades", "no_push",
                      "setups", "wins"):
                tot[k] += x[k]
            tot["net"] += x["net"]
            tot["worst"] = min(tot["worst"], x["worst"])
            tot["dd"] = max(tot["dd"], x["dd"])
            tot["loss_run"] = max(tot["loss_run"], x["loss_run"])
            if x["med_dist"] is not None:
                tot["dists"].append(x["med_dist"])
        n = tot["trades"]
        out.append(dict(r, pass_n_b=tot["pass_n"], fail_n_b=tot["fail_n"],
                        trades_b=n, net_b=round(tot["net"], 2),
                        per_trade_b=round(tot["net"] / n, 2) if n else 0.0,
                        win_rate_b=(round(100 * tot["wins"] / n, 1) if n else 0.0),
                        worst_b=round(tot["worst"], 2),
                        dd_b=round(tot["dd"], 2), loss_run_b=tot["loss_run"],
                        no_push_b=tot["no_push"], setups_b=tot["setups"],
                        dist_b=(round(statistics.mean(tot["dists"]), 3)
                                if tot["dists"] else None),
                        tries_b=len(taps["tries"])))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", default="grid_sol-aug.json")
    ap.add_argument("--top", type=int, default=100)
    a = ap.parse_args()
    rows = json.loads((OUT / a.src).read_text())
    by_pass = rows[:a.top]
    by_pt = sorted(rows, key=lambda r: -r["per_trade"])[:a.top]
    seen = set()
    pick = []
    for r in by_pass + by_pt:
        k = (r["family"], r["spike"], r["push"], r["stake"], r["cap"],
             r["goal"], r["trail"], r["clock"], r["wide"])
        if k in seen:
            continue
        seen.add(k)
        pick.append(r)
    print(f"replaying {len(pick)} combinations (top {a.top} by passes + by "
          f"net per trade, deduplicated) from {a.src}")
    res = {}
    for tag in ("bcs-oct", "bcs-nov"):
        out = replay(None, pick, tag)
        res[tag] = out
        if not out:
            continue
        print(f"\n=== {tag}: top 12 by net per trade on that tape ===")
        print(f"{'fam':<4}{'spike':>6}{'push':>6}{'stake':>6}{'cap':>6}"
              f"{'goal':>6}{'trail':>7}{'clk':>4}{'wide':>6}{'PASS':>5}"
              f"{'trd':>6}{'net/trd':>8}{'win%':>6}{'dist':>7}{'nopush':>8}")
        for r in sorted(out, key=lambda x: -x["per_trade_b"])[:12]:
            print(f"{r['family']:<4}{100*r['spike']:>5.1f}%{r['push']:>6.2f}"
                  f"{r['stake']:>6.0f}{r['cap']:>6.2f}{r['goal']:>6.0f}"
                  f"{100*r['trail']:>6.2f}%{r['clock']:>4}{str(r['wide']):>6}"
                  f"{r['pass_n_b']:>5}{r['trades_b']:>6}{r['per_trade_b']:>8.2f}"
                  f"{r['win_rate_b']:>6.1f}"
                  f"{(r['dist_b'] or 0):>7.3f}{r['no_push_b']:>8,}")
    (OUT / "grid_top.json").write_text(json.dumps(res, indent=1))
    print("\nwrote sandbox/grid_top.json")


if __name__ == "__main__":
    main()
