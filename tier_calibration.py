"""tier_calibration.py — one saved settings block per Funded tier.

Anthony runs one ladder: $1,000, $10,000, $25,000, $100,000. Each tier needs
its own numbers, because a bigger contest places bigger orders and the coins
cannot always carry them. Each block holds everything a tier needs:

    slot size and shape   slots, slot_count, money_cap_usd
    the depth line        depth_line (a share of a median bar)
    the cost line         cost_line_pct (a share of the slot)
    the push figure       push_usd (Anthony's ladder: .10/.50/1.25/5.00)
    the stop and goal     stop_share, goal_usd, goal_times_cost
    the trail             trail_pct
    the waits             wait_min, first_minute_exit
    the entry             thrust, rise_minutes
    the clock             clock_min
    the coins             coins

The $1,000 block is live Book H, to the rule. `--check` reads Book H's own
config and compares the block to it, key by key, so the block can be trusted
before a tier is ever run from it.

Usage:
    python tier_calibration.py                every block, and what it can fill
    python tier_calibration.py --tier 10000   one block, as JSON
    python tier_calibration.py --check        the $1,000 block against Book H
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIR = ROOT / "calibrations"
TIERS = (1000, 10000, 25000, 100000)

# Anthony's buy-push ladder, by tier.
PUSH_LADDER = {1000: 0.10, 10000: 0.50, 25000: 1.25, 100000: 5.00}

REQUIRED = ("tier_usd", "label", "slots", "slot_count", "money_cap_usd",
            "depth_line_pct", "depth_window_min", "depth_window_stat",
            "depth_safety", "cost_line_pct", "push_usd", "goal_usd",
            "goal_times_cost", "stop_share", "trail_pct", "wait_min",
            "first_minute_exit", "rise_minutes", "thrust", "clock_min",
            "max_per_coin", "win_rearms", "coins", "known")


def path_for(tier):
    t = int(round(float(str(tier).replace(",", "").replace("$", ""))))
    return DIR / f"tier_{t}.json"


def load(tier):
    """One block, as a dict. Raises if the tier has no block."""
    p = path_for(tier)
    if not p.exists():
        raise SystemExit(f"no block for ${tier}: {p} is missing")
    b = json.loads(p.read_text(encoding="utf-8"))
    # JSON keys are strings; the gate looks the tier up as a number.
    line = b.get("depth_line_pct")
    if isinstance(line, dict):
        b["depth_line_pct"] = {int(k): float(v) for k, v in line.items()}
    return b


def all_blocks():
    return {t: load(t) for t in TIERS if path_for(t).exists()}


def validate(block):
    """Everything that can be checked with arithmetic. Returns problems."""
    bad = []
    b = block
    for k in REQUIRED:
        if k not in b:
            bad.append(f"missing key {k}")
    if bad:
        return bad
    t = float(b["tier_usd"])
    slots = [float(x) for x in b["slots"]]
    if b["slot_count"] != len(slots):
        bad.append(f"slot_count {b['slot_count']} != {len(slots)} slots")
    if len(set(slots)) > 1 and not b.get("mixed_ok"):
        bad.append("mixed slot sizes without mixed_ok")
    total = sum(slots)
    if total > float(b["money_cap_usd"]) + 0.01:
        bad.append(f"slots total ${total:,.0f} over the cap "
                   f"${b['money_cap_usd']:,.0f}")
    if float(b["money_cap_usd"]) > t + 0.01:
        bad.append("money cap over the tier")
    stop_usd = float(b["stop_share"]) * t
    cost_usd = float(b["cost_line_pct"]) / 100.0 * t
    if cost_usd > stop_usd / 2.0 + 1e-9:
        bad.append(f"cost line ${cost_usd:.2f} over half the stop "
                   f"${stop_usd / 2.0:.2f}")
    want = PUSH_LADDER.get(int(round(t)))
    if want is not None and abs(float(b["push_usd"]) - want) > 1e-9:
        bad.append(f"push ${b['push_usd']} not the ladder figure ${want:.2f}")
    if float(b["goal_usd"]) <= 0 or int(b["goal_times_cost"]) != 5:
        bad.append("goal is not the larger of a dollar figure and 5 costs")
    line = b["depth_line_pct"].get(int(round(t))) \
        if isinstance(b.get("depth_line_pct"), dict) else None
    if line is None or not (0 < float(line) < 1):
        bad.append("no depth line for this tier, or not a share")
    try:
        win = int(b["depth_window_min"])
    except (TypeError, ValueError):
        win = 0
    if win <= 0:
        bad.append("depth_window_min is missing or not a window")
    if str(b["depth_window_stat"]).lower() not in ("median", "p10"):
        bad.append("depth_window_stat is not median or p10")
    try:
        safety = float(b["depth_safety"])
    except (TypeError, ValueError):
        safety = 0.0
    if not 0 < safety <= 1:
        bad.append("depth_safety is not a share")
    if not b["coins"]:
        bad.append("no coins")
    for c in b["coins"]:
        if not str(c).endswith("USD"):
            bad.append(f"coin {c} is not a Kraken pair")
    return bad


def coins_that_fit(tier, slots, cost_pct, depth_line, max_orders=None):
    """(coins that pass both lines at this tier, coins that fail depth only).

    Read only: coin_history for depth, the stored spread book for the round
    trip. No orders, no writes.
    """
    import paper_books as pb

    share = float(cost_pct) / 100.0
    size = max(float(x) for x in slots)
    deep, thin, costly = [], [], []
    try:
        pairs = list(pb.sb.pairs())
    except Exception:
        return [], [], []
    try:
        from paper_baseline_replay import spread_snapshot
        quotes = spread_snapshot()
    except Exception:
        quotes = {}
    for p in pairs:
        cap1 = pb.depth_capacity_usd(p)
        cap = cap1 * (float(depth_line) / 0.01) if cap1 else 0.0
        if cap < size:
            thin.append(p)
            continue
        deep.append(p)
        cost = float((quotes.get(p) or {}).get("round_trip_pct", 0.08))
        if cost <= float(cost_pct):
            continue
        costly.append((p, cost))
    ok = [p for p in deep if p not in [c[0] for c in costly]]
    return ok, thin, costly


def check_h(block=None):
    """The $1,000 block against live Book H's own config. [] means a match."""
    import paper_books as pb

    b = block or load(1000)
    if not getattr(pb, "BOOKS", None):
        return ["Book H is closed (Round 12 reset); --check is retired"]
    h = pb.BOOKS["H"]
    t = int(b["tier_usd"])
    bad = []

    def near(got, want, what, tol=1e-9):
        try:
            if abs(float(got) - float(want)) > tol:
                bad.append(f"{what}: block {got} vs H {want}")
        except (TypeError, ValueError):
            bad.append(f"{what}: cannot compare {got!r} with {want!r}")

    near(b["thrust"], h["thrust"], "thrust")
    near(b["clock_min"], h["clock"], "clock")
    near(b["wait_min"], h["cooldown"], "wait")
    near(b["trail_pct"], h["trail_pct"], "trail")
    near(b["rise_minutes"], h["rise_lookback"], "rise minutes")
    near(b["goal_usd"], h["net_target"], "goal")
    near(float(b["stop_share"]) * t, h["net_stop"], "stop in dollars")
    near(float(b["cost_line_pct"]) / 100.0 * t, h["cost_cap_usd"],
         "cost line in dollars")
    near(b["goal_times_cost"], 5 if h.get("target_mode") == "max5" else 0,
         "goal times cost")
    near(b["first_minute_exit"],
         1.0 if (h.get("quickfail") and h.get("quickfail_after_push")
                 and h.get("quickfail_bounded")) else 0.0,
         "first-minute exit")
    near(b["push_usd"], pb.push_figure(h, t), "push figure")
    near(b["depth_line_pct"].get(t), pb.depth_line(h, t), "depth line")
    near(b["depth_window_min"], h.get("depth_window_min"), "depth window")
    near(b["depth_safety"], h.get("depth_safety"), "depth safety")
    if str(b["depth_window_stat"]).lower() != str(
            h.get("depth_window_stat") or "").lower():
        bad.append(f"depth window stat: block {b['depth_window_stat']} vs H "
                   f"{h.get('depth_window_stat')}")
    near(len(b["slots"]), 1.0 if not h.get("slots") else len(h["slots"]),
         "slot count")
    if len(b["slots"]) == 1:
        near(b["slots"][0], pb.TIER_USD if t == pb.TIER_USD else t,
             "slot size")
    if not h.get("enabled"):
        bad.append("H is not enabled")
    if list(b["coins"]) != list(h.get("coins") or []):
        bad.append(f"coins: block {b['coins']} vs H {h.get('coins')}")
    if not h.get("count_from_push"):
        bad.append("H does not count from the push")
    if h.get("push_phone"):
        bad.append("H would buzz the phone")

    return bad


def can_fill(b):
    """Which of the block's coins the live gate admits, and the money at work.

    Read only: the gate is measured on the tape, exactly as the book measures
    it, with the block's own window, stat and safety share.
    """
    import sqlite3

    import paper_books as pb
    cfg = {"title": b["label"], "depth_line_pct": {int(b["tier_usd"]):
                                                  b["depth_line_pct"][int(b["tier_usd"])]},
           "depth_window_min": b["depth_window_min"],
           "depth_window_stat": b["depth_window_stat"],
           "depth_safety": b["depth_safety"]}
    size = max(float(x) for x in b["slots"])
    if not hasattr(pb, "depth_capacity"):
        return {"coins": [], "caps": {}, "size": size, "max_at_work": 0.0,
                "share": 0.0, "thin": [], "costly": [],
                "note": "Book H is closed; capacity check retired"}
    con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
    admits, caps = [], {}
    try:
        for c in b["coins"]:
            _gated, cap = pb.depth_capacity(c, cfg, int(b["tier_usd"]), con=con)
            caps[c] = round(float(cap or 0.0), 2)
            if float(cap or 0.0) >= size:
                admits.append(c)
    finally:
        con.close()
    reach = size * min(len(admits), int(b["slot_count"]))
    return {"coins": admits, "caps": caps, "size": size,
            "max_at_work": reach,
            "share": (reach / float(b["tier_usd"])) if b["tier_usd"] else 0.0,
            "thin": [], "costly": []}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tier", help="print one block as JSON")
    ap.add_argument("--check", action="store_true",
                    help="compare the $1,000 block with Book H")
    args = ap.parse_args()

    if args.tier:
        b = load(args.tier)
        print(json.dumps(b, indent=1))
        bad = validate(b)
        if bad:
            print("\nPROBLEMS: " + "; ".join(bad))
            sys.exit(1)
        return

    if args.check:
        bad = check_h()
        if bad and bad[0].startswith("Book H is closed"):
            print("RETIRED: " + bad[0])
            sys.exit(2)
        if bad:
            print("the $1,000 block does NOT match Book H:")
            for x in bad:
                print("  - " + x)
            sys.exit(1)
        print("the $1,000 block matches Book H, key by key.")
        return

    for t, b in all_blocks().items():
        fill = can_fill(b)
        bad = validate(b)
        line = b["depth_line_pct"].get(int(b["tier_usd"]), 0.0)
        print(f"\n{b['label']}  slots {b['slot_count']} x ${b['slots'][0]:,.0f}"
              f"{' (mixed)' if len(set(b['slots'])) > 1 else ''}  "
              f"depth {line:.0%} of a {b['depth_window_min']}-minute "
              f"{b['depth_window_stat']}, half usable  "
              f"cost {b['cost_line_pct']}%  push ${b['push_usd']:.2f}")
        caps = {k.replace('USD', ''): f"${v:,.0f}"
                for k, v in fill.get("caps", {}).items()}
        if fill.get("note"):
            print("  " + str(fill["note"]))
        print(f"  capacity per coin on the live tape: {caps}")
        print(f"  a ${fill.get('size', 0):,.0f} order passes for: {len(fill['coins'])} "
              f"{[c.replace('USD', '') for c in fill['coins']]}")
        print(f"  the most this block can put to work: "
              f"${fill['max_at_work']:,.0f} "
              f"({fill['share']:.0%} of the tier)")
        if fill.get("note"):
            print("  " + str(fill["note"]))
        if bad:
            print("  PROBLEMS: " + "; ".join(bad))
        print(f"  known: {b['known']}")


if __name__ == "__main__":
    main()
