"""paper_h_lab.py — variants for Book H, tuned on one half and scored on the other.

September is the one dense month on the stored tape. It is split so the rules
are not fitted to the days they are scored on:

    tune   Sep 3  - Sep 18
    score  Sep 19 - Oct 3

Every variant runs the real book code (paper_books.tick) with one config. The
only redirects are the state and event files (temp folder), the phone (off),
the dissolve (out of the sample) and the newest bar (capped at the minute).

A variant counts only if it makes money on BOTH halves.

Usage:
    python paper_h_lab.py --half tune
    python paper_h_lab.py --half score --variants a-1.00,b-0.15
    python paper_h_lab.py --half tune --days 2 --variants a-1.00   (a timing run)
"""
import argparse
import collections
import json
import sqlite3
import statistics
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import paper_books as pb
from paper_baseline_replay import Tape, spread_snapshot

DB = "ohlcv_cache.db"
START = int(datetime(2026, 9, 3, tzinfo=timezone.utc).timestamp())
MID = int(datetime(2026, 9, 19, tzinfo=timezone.utc).timestamp())
END = int(datetime(2026, 10, 3, tzinfo=timezone.utc).timestamp())
HALVES = {"tune": (START, MID), "score": (MID, END)}
_ALL_PAIRS = list(pb.sb.pairs())
TMP = Path(tempfile.gettempdir()) / "h_lab"
TMP.mkdir(parents=True, exist_ok=True)


def v(stop, **extra):
    """A variant: G's entry, the cost its stop can carry, and its exits.

    cost_cap_usd = stop / 2 is the pricing rule, not a hand pick: a loss of
    $1.50 must be able to carry two round trips of the coin it is charged on.
    """
    cfg = dict(net_stop=float(stop), cost_cap_usd=round(float(stop) / 2.0, 2),
               cost_gate=False, quickfail=True, quickfail_after_push=True,
               quickfail_bounded=True, hold_field=True,
               push_phone=False, rise_lookback=2, cooldown=15, clock=120,
               count_from_push=True, target=None, trail=False,
               target_off=False, partial_net=0.0, exit_spike=0.0)
    cfg.update(extra)
    return cfg


VARIANTS = {
    # the book as it stands, for reference (no quick fail: that is his new rule)
    "G-ref":    dict(net_target=2.00, net_stop=3.00, cost_gate=True,
                     cost_cap_usd=None, hold_field=True, push_phone=False,
                     rise_lookback=2, cooldown=15, clock=120,
                     count_from_push=True),
    # (a) G rules with a lower target
    "a-1.00":   v(1.50, net_target=1.00, target_mode="max5"),
    "a-0.50":   v(1.00, net_target=0.50, target_mode="max5"),
    # (b) no fixed target: the trail takes the win
    "b-0.15":   v(1.50, net_target=1.00, target_mode="max5", target_off=True,
                  trail=True, trail_pct=0.0015),
    "b-0.30":   v(1.50, net_target=1.00, target_mode="max5", target_off=True,
                  trail=True, trail_pct=0.0030),
    # (c) half at the first take, half on the trail
    "c-half":   v(1.50, net_target=1.00, target_mode="max5", target_off=True,
                  trail=True, trail_pct=0.0015, partial_net=1.00),
    # (d) buy the pullback, sell into the next spike
    "d-spike":  v(1.50, net_target=1.00, target_mode="max5", target_off=True,
                  exit_spike=0.005),
    # the book as written in paper_books.py, read from the book table itself
    "H-live":   None,
}

# THE PUSH TRIGGER ON ITS OWN (Dec 13, Anthony: "like +$0.50"). H's rules, and
# only the dollar figure a trade's net must reach for the buy push changes.
# The push sets the entry price and the minute the trade is measured from, so
# it is the one number that moves when the size changes.
PUSHES = {
    "p010": {"push_usd": 0.10},    # today's rule: ten cents on every tier
    "p050": {"push_usd": 0.50},
    "s01":  {"push_pct": 0.0001},  # 0.01% of size: 0.10 / 0.50 / 1.00
    "s05":  {"push_pct": 0.0005},  # 0.05% of size: 0.50 / 2.50 / 5.00
}


def size_rules(cfg: dict, size: float) -> dict:
    """Book H on another tier (Dec 13, Anthony's ask).

    A tier's whole risk moves with its size, so two rules are copied as a
    share of the size and nothing else is:

        the cost line  0.075% of the size  ($0.75 at 1k, $7.50 at 10k)
        the stop       0.15% of the size   ($1.50 at 1k, $15.00 at 10k)

    The +$0.10 push stays a dollar figure on every tier: it is his phone rule
    and tick() already reads it from TIER_USD, which is left at 1000. The goal
    floor ($1.00) and the 0.30% trail are also unchanged: the 5x-cost rule
    then makes the goal the same share of the account on every tier.
    """
    f = float(size) / 1000.0
    if f != 1.0:
        if cfg.get("net_stop") is not None:
            cfg["net_stop"] = round(float(cfg["net_stop"]) * f, 2)
        if cfg.get("cost_cap_usd") is not None:
            cfg["cost_cap_usd"] = round(float(cfg["cost_cap_usd"]) * f, 2)
    return cfg


def run(tag: str, over: dict, half: str, days: int | None = None,
        size: float = 1000.0, push: str | None = None) -> dict:
    t0_ts, t1_ts = HALVES[half]
    if days:
        t1_ts = min(t1_ts, t0_ts + int(days) * 86400)
    # G's entry (thrust, pullback, one slot) with the variant's own answers, or
    # the Book H config exactly as the runner would read it.
    cfg = dict(pb.BOOKS["G"]) if over is not None else dict(pb.BOOKS["H"])
    if over:
        cfg.update(over)
    cfg = size_rules(cfg, size)
    if push:
        cfg.update(PUSHES[push])
    # THE CONTEST'S OWN START (Dec 13): close() rolls a new contest when the
    # balance passes +12% or fails -3%, and it measures both against START. A
    # $10k book has to pass at $11,200 and fail at $9,700, not at $1,120 and
    # $970, so START follows the tier. At $1,000 this is unchanged.
    pb.START = float(size)
    name = (f"{tag}_{half}".replace(".", "") if size == 1000.0
            else f"{tag}_{half}_{int(size)}")
    cfg["state"] = TMP / f"{name}_state.json"
    cfg["events"] = TMP / f"{name}.jsonl"
    for f in (cfg["state"], cfg["events"]):
        if f.exists():
            f.unlink()
    cfg["state"].write_text(json.dumps(
        {"balance": float(size), "contest": 1, "cstart": None, "seen": [], "open": None,
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0, "record": [],
         "started": t0_ts}), encoding="utf-8")
    pb.BOOKS["G"] = cfg
    pb.PUSH_LOG = TMP / f"{name}_push.jsonl"
    if pb.PUSH_LOG.exists():
        pb.PUSH_LOG.unlink()
    pb.COUNT_FROM_PUSH = True
    pb.END_TRADES = 10 ** 9          # the dissolve is a separate, tested rule
    pb.END_DAYS = 10 ** 6
    pb.beat = lambda k: None

    latest = spread_snapshot()
    pb.sb.round_trip = lambda pair, default=0.08: (
        latest[pair]["round_trip_pct"] if pair in latest else default)
    # Only the coins this variant could ever enter are scanned. A coin over the
    # cost line is refused at the gate anyway, so the trades are identical and
    # the run is minutes, not hours.
    cap = cfg.get("cost_cap_usd")
    watch = [p for p in _ALL_PAIRS
             if (pb.cost(p) * float(size) <= float(cap) if cap
                 else (pb.cost_gate_ok(p, 1000.0, cfg)
                       if cfg.get("cost_gate") else True))]
    pb.sb.pairs = lambda: list(watch)
    print(f"  {name}: {len(watch)} coins may trade: {watch}", flush=True)

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    h = Tape(con, t0_ts, t1_ts)
    t0 = time.time()
    for t in range(t0_ts + 300, t1_ts, 60):
        h.now = t
        pb.tick("G", h, now=t)
        if (t - t0_ts) % 86400 < 60:
            print(f"  {name} {datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d} "
                  f"elapsed {time.time() - t0:.0f}s", flush=True)
    con.close()

    s = json.loads(cfg["state"].read_text(encoding="utf-8"))
    rows = [r for r in (s.get("record") or []) if "net" in r]
    ev = []
    try:
        ev = [json.loads(l) for l in
              cfg["events"].read_text(encoding="utf-8").splitlines()]
    except OSError:
        pass
    kinds = collections.Counter(e.get("event") for e in ev)
    nets = [float(r["net"]) for r in rows]
    wins = [n for n in nets if n > 0]
    losses = [n for n in nets if n <= 0]
    avg_w = statistics.mean(wins) if wins else 0.0
    avg_l = statistics.mean(losses) if losses else 0.0
    span = avg_w + abs(avg_l)
    holds = [float(r["hold_min"]) for r in rows if r.get("hold_min") is not None]
    res = {
        "variant": tag,
        "push": push,
        "push_usd_now": round(pb.push_figure(cfg, float(size)), 2),
        "size_usd": float(size),
        "half": half,
        "window": [datetime.fromtimestamp(t0_ts, timezone.utc).date().isoformat(),
                   datetime.fromtimestamp(t1_ts, timezone.utc).date().isoformat()],
        "closed_trades": len(nets),
        "net_pnl_usd": round(sum(nets), 2),
        "win_rate_pct": round(100.0 * len(wins) / len(nets), 1) if nets else 0.0,
        "biggest_loss_usd": round(min(nets), 2) if nets else 0.0,
        "avg_win_usd": round(avg_w, 2),
        "avg_loss_usd": round(avg_l, 2),
        "wins_needed_per_100": (round(100.0 * abs(avg_l) / span, 1) if span else None),
        "hold_min_avg": round(statistics.mean(holds), 1) if holds else None,
        "hold_min_max": round(max(holds), 1) if holds else None,
        "coins": len({r.get("pair") for r in rows if r.get("pair")}),
        "coin_list": sorted({r.get("pair") for r in rows if r.get("pair")}),
        "tradeable_coins": sorted(watch),
        "exits": dict(collections.Counter(r.get("cause") for r in rows)),
        "skips": {k: n for k, n in kinds.items() if str(k).startswith("skip")},
        "dropped_by_rise": int(kinds.get("skip_rise") or 0)
                            + int(kinds.get("skip_rise_inverse") or 0),
        "open_at_end": (s.get("open") or {}).get("pair"),
        "balance_left": round(float(s["balance"]), 2),
        "secs": round(time.time() - t0, 1),
    }
    print(json.dumps(res), flush=True)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--half", choices=("tune", "score", "both"), default="tune")
    ap.add_argument("--variants", default="")
    ap.add_argument("--days", type=int, default=None)
    ap.add_argument("--size", type=float, default=1000.0)
    ap.add_argument("--pushes", default="")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    tags = [t.strip() for t in a.variants.split(",") if t.strip()] or list(VARIANTS)
    pushes = [t.strip() for t in a.pushes.split(",") if t.strip()]
    halves = ("tune", "score") if a.half == "both" else (a.half,)
    out = []
    for tag in ([None] if pushes else tags):
        for push in (pushes or [None]):
            label = push or tag
            for half in halves:
                out.append(run(label, None if push else VARIANTS[tag], half,
                               a.days, a.size, push))
        tag = tag or "push"
        path = Path(a.out or f"scratch/h_lab_{label}.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([r for r in out if r["variant"] == label],
                                   indent=1), encoding="utf-8")
        print(f"\nwrote {path}", flush=True)
