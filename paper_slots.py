"""paper_slots.py — Book H's rules over several slots (Dec 13).

The live books hold ONE position (paper_books.tick). This lab book holds a
LIST of slots, because Anthony's $10,000 rule splits the money. paper_books.py
is untouched: no runner reads this file.

Copied from H, rule for rule:
  * the entry: a 0.5% candle, then a pullback into that candle's lower half
    within two bars, the fill at the next bar's open, one open trade per coin;
  * the buy push: net must reach the push figure (0.05% of the SLOT) and the
    coin must have risen over the last two minutes  (no rise, no trade);
  * the push price becomes the entry, the stop level and the clock's start;
  * the stop: 0.15% of the slot (minus the coin's round trip);
  * the trail: 0.30% under the high water mark, up only, never below entry;
  * the first-minute exit after the push, bounded by the stop;
  * the cost line: round trip <= 0.075% of the slot; the goal is
    max($1.00, 5x the round trip) and it is never sold at;
  * a win re-arms at once, a 120-minute clock.

TWO CHANGES (Dec 13):
  1. THE WAIT IS PER SLOT. A loss puts THAT slot on the 15-minute wait; the
     other slots keep trading. With one slot this is exactly the old rule.
  2. SLOTS CAN DIFFER IN SIZE. Each coin is given a slot size (big coins take
     $2,500, small coins $1,000), and a book also has a total money ceiling,
     so the sum of the slots can be larger than the contest.
"""
from __future__ import annotations

import collections
import json
import statistics
import time
from pathlib import Path

import paper_books as pb

STALE_MAX = pb.STALE_MAX


def fresh(balance: float, started: float, watch: list, slots: list) -> dict:
    return {"balance": float(balance), "contest": 1, "cstart": None,
            "open": None, "opens": [], "seen": [], "trades": 0, "passes": 0,
            "fails": 0, "record": [], "started": started, "watch": list(watch),
            "slots": [{"size": float(s), "trade": None, "wait": 0.0}
                      for s in slots],
            "max_open": 0, "peak_deployed": 0.0, "busy_drops": 0,
            "two_open_minutes": 0, "two_open_mark": 0,
            "entries_while_open": 0, "busy_seen": [],
            "coin_busy_seen": [], "coin_busy_drops": 0}


def load(cfg) -> dict:
    return json.loads(Path(cfg["state"]).read_text(encoding="utf-8"))


def save(cfg, s) -> None:
    p = Path(str(cfg["state"]) + ".tmp")
    p.write_text(json.dumps(s, indent=1), encoding="utf-8")
    p.replace(cfg["state"])


def _net(o, px, slot, c):
    return (px / o["entry"] - 1.0) * slot - slot * c


def close_slot(cfg, s, o, net, cause, ts, exit_px) -> None:
    slot = float(o["usd"])
    # THE MEASURED WALK IS CHARGED HERE: the order pays its own way above the
    # touch on the way in and below it on the way out. It is money, not a moved
    # price: the tape still sets the stop and the trail.
    imp = float((cfg.get("impact_pct") or {}).get(o["pair"], 0.0))
    walk = slot * (imp / 100.0) * 2.0
    net = net - walk
    s["balance"] += net
    s["trades"] += 1
    row = {"trade_id": o.get("id"), "pair": o["pair"], "cause": cause,
           "entry": o["entry"], "exit": exit_px, "net": round(net, 2),
           "net_before": round(net + walk, 2), "walk": round(walk, 2),
           "usd": round(slot, 2), "pushed": bool(o.get("pushed")),
           "push_px": o.get("push_px"), "push_time": o.get("push_time"),
           "entry_setup": o.get("entry_setup"),
           "peak_net": round(float(o.get("peak_net") or 0.0), 2),
           "hold_min": round((float(ts) - float(o.get("push_time") or o["ts"]))
                             / 60.0, 1),
           "at": pb.datetime.now(pb.MST).isoformat()}
    s["record"].append(row)
    s["opens"] = [x for x in s["opens"] if x.get("id") != o.get("id")]
    # THE WAIT IS THE SLOT'S OWN (Dec 13). A win re-arms at once; a quick-fail
    # re-arms at once too (H's rule); any other loss puts THIS slot on 15 min.
    idx = o.get("slot")
    if isinstance(idx, int) and 0 <= idx < len(s["slots"]):
        s["slots"][idx]["trade"] = None
        if net <= 0 and cause != "quickfail":
            s["slots"][idx]["wait"] = float(ts) + float(cfg["cooldown"]) * 60


def free_slot(s, size, now, cap):
    """A slot of this size that is not open, not waiting, and fits the money."""
    used = sum(float(x["usd"]) for x in s["opens"])
    for i, sl in enumerate(s["slots"]):
        if sl["trade"] is not None:
            continue
        if abs(float(sl["size"]) - float(size)) > 1e-9:
            continue
        if float(sl.get("wait") or 0) > now:
            continue
        if cap and used + float(sl["size"]) > float(cap) + 1e-9:
            continue
        return i
    return None


def tick(cfg, con, now: int) -> None:
    s = load(cfg)
    now = int(now)
    cap = float(cfg.get("max_deployed") or 0.0)
    for p in s["watch"]:
        rows = con.execute("select ts, open, high, low, close from ohlcv1m "
                          "where pair=? and ts>? order by ts",
                          (p, now - 4 * 3600)).fetchall()
        if not rows:
            continue
        c = pb.cost(p)
        for o in [x for x in s["opens"] if x["pair"] == p]:
            slot = float(o["usd"])
            if not o.get("checked") and o.get("pushed"):
                first = next((b for b in rows if b[0] > o["ts"]), None)
                if first is not None:
                    ts1, _o1, h1, l1, c1 = first
                    o["checked"] = True
                    pk = _net(o, h1, slot, c)
                    if pk > float(o.get("peak_net") or -1e18):
                        o["peak_net"] = pk
                    stop_lvl = float(o.get("stop_px")
                                     or o["entry"] * (1 - float(o["stop_frac"])))
                    through = l1 <= stop_lvl
                    if c1 < o["entry"] * (1 + c) and not through:
                        close_slot(cfg, s, o, _net(o, c1, slot, c),
                                   "quickfail", ts1, c1)
                        break
            stop = float(o.get("stop_px") or o["entry"] * (1 - float(o["stop_frac"])))
            gone = False
            for ts, op, hi, lo, cl in rows:
                if ts <= float(o.get("last_ts") or o["ts"]):
                    continue
                pk = _net(o, hi, slot, c)
                if pk > float(o.get("peak_net") or -1e18):
                    o["peak_net"] = pk
                pnl = _net(o, cl, slot, c)
                if not o.get("pushed") and pb.push_reached(pnl, cfg, slot):
                    look = int(cfg.get("rise_lookback") or 0)
                    if look and not pb.rise_ok(rows, ts, cl, look):
                        pb.log(cfg, {"event": "skip_rise", "pair": p,
                                     "trade_id": o.get("id"), "close": cl,
                                     "lookback_min": look,
                                     "net_at_trigger": round(pnl, 2)})
                        s["opens"] = [x for x in s["opens"]
                                      if x.get("id") != o.get("id")]
                        if isinstance(o.get("slot"), int):
                            s["slots"][o["slot"]]["trade"] = None
                        gone = True
                        break
                    o["pushed"] = True
                    pb.push(pb.buy_push_text(cfg, o, pnl, cl, ts, slot),
                            cfg["title"], trade_id=o.get("id"), pnl=pnl,
                            phone=False)
                    pb.rebase_to_push(o, cl, ts, cfg)
                    stop = float(o["stop_px"])
                    continue
                if lo <= stop:
                    if not o.get("pushed"):
                        pb.log(cfg, {"event": "skip_setup", "pair": p,
                                     "why": "stop", "trade_id": o.get("id"),
                                     "close": stop})
                        s["opens"] = [x for x in s["opens"]
                                      if x.get("id") != o.get("id")]
                        if isinstance(o.get("slot"), int):
                            s["slots"][o["slot"]]["trade"] = None
                        gone = True
                        break
                    cause = "trail" if stop > o["entry"] else "stop"
                    close_slot(cfg, s, o, _net(o, stop, slot, c), cause, ts, stop)
                    gone = True
                    break
                if hi > float(o.get("high_water") or 0):
                    o["high_water"] = hi
                new_stop = max(o["entry"],
                               float(o["high_water"]) * (1 - cfg["trail_pct"]))
                if new_stop > stop:
                    stop = new_stop
                    o["stop_px"] = stop
                if ts - o["ts"] >= cfg["clock"] * 60:
                    if not o.get("pushed"):
                        pb.log(cfg, {"event": "skip_setup", "pair": p,
                                     "why": "clock", "trade_id": o.get("id"),
                                     "close": cl})
                        s["opens"] = [x for x in s["opens"]
                                      if x.get("id") != o.get("id")]
                        if isinstance(o.get("slot"), int):
                            s["slots"][o["slot"]]["trade"] = None
                        gone = True
                        break
                    close_slot(cfg, s, o, _net(o, cl, slot, c), "clock", ts, cl)
                    gone = True
                    break
                o["last_ts"] = ts
            if gone:
                continue
        # ── one new entry ─────────────────────────────────────────────
        opened = False
        size = float((cfg.get("coin_slot") or {}).get(p, cfg.get("slot_usd") or 0))
        if not size:
            continue
        for idx in range(len(rows) - 1):
            ts, op, hi, lo, cl = rows[idx]
            if ts in s["seen"] or op <= 0:
                continue
            if (cl - op) / op < cfg["thrust"]:
                continue
            mid = (hi + lo) / 2
            for j in (idx + 1, idx + 2):
                if j >= len(rows):
                    continue
                if rows[j][3] <= mid:
                    # THE COST LINE IS A SHARE OF THE SLOT (0.075%), so a
                    # mixed book can price each slot size with one number.
                    if c > float(cfg.get("cost_cap_pct") or 1.0):
                        if ts not in s["seen"]:
                            s["seen"].append(ts)
                            pb.log(cfg, {"event": "skip_cost", "pair": p,
                                         "round_trip_pct": round(c * 100, 4),
                                         "cost_usd": round(c * size, 2)})
                        break
                    # HOW MANY SLOTS MAY THIS COIN HOLD? (Dec 13) One is H's
                    # rule; a test book may allow a second set up to take a
                    # second slot while the first is still open.
                    mine = [x for x in s["opens"] if x["pair"] == p]
                    if len(mine) >= int(cfg.get("max_per_coin") or 1):
                        cs = s.setdefault("coin_busy_seen", [])
                        if [p, ts] not in cs:
                            cs.append([p, ts])
                            s["coin_busy_drops"] = int(
                                s.get("coin_busy_drops") or 0) + 1
                        pb.log(cfg, {"event": "skip_coin_busy", "pair": p,
                                     "open_on_coin": len(mine)})
                        break
                    slot_idx = free_slot(s, size, now, cap)
                    if slot_idx is None:
                        # NO ROOM: every slot of this size is open or waiting,
                        # or the contest money is all deployed. The SAME set up
                        # bar is seen again on the next minute, so it is only
                        # counted once: the count is set ups lost, not minutes.
                        bs = s.setdefault("busy_seen", [])
                        if [p, ts] not in bs:
                            bs.append([p, ts])
                            s["busy_drops"] = int(s.get("busy_drops") or 0) + 1
                        pb.log(cfg, {"event": "skip_busy", "pair": p,
                                     "slot_usd": size,
                                     "open": len(s["opens"])})
                        break
                    late = int(round((now - rows[j][0]) / 60))
                    if late > STALE_MAX:
                        break
                    s["seen"].append(ts)
                    push_at = rows[j][0]
                    nxt = rows[j + 1] if j + 1 < len(rows) else None
                    fill = float(nxt[1]) if nxt else float(rows[j][4])
                    goal = max(float(cfg["net_target"]), 5.0 * c * size)
                    tgt = goal / size + c
                    stop_frac = float(cfg.get("stop_share") or 0.0015) - c
                    if s["opens"]:
                        s["entries_while_open"] += 1
                    tid = pb.sp.trade_id(p, push_at)
                    s["opens"].append({
                        "pair": p, "entry": fill, "midpoint": mid, "usd": size,
                        "slot": slot_idx, "target_pct": tgt,
                        "stop_frac": stop_frac,
                        "stop_px": fill * (1 - stop_frac),
                        "high_water": fill, "pushed": False,
                        "last_ts": push_at, "push_at": push_at, "ts": push_at,
                        "id": tid})
                    s["slots"][slot_idx]["trade"] = tid
                    s["max_open"] = max(int(s.get("max_open") or 0),
                                        len(s["opens"]))
                    used = sum(float(x["usd"]) for x in s["opens"])
                    s["peak_deployed"] = max(float(s.get("peak_deployed") or 0),
                                             used)
                    pb.log(cfg, {"event": "entry", "pair": p, "entry": fill,
                                 "usd": size, "trade_id": tid,
                                 "slots_open": len(s["opens"]),
                                 "deployed": round(used, 2)})
                    opened = True
                    break
            if opened:
                break
    cut = now - 86400
    s["seen"] = [t for t in s["seen"] if t > cut][-500:]
    if s.get("busy_seen"):
        s["busy_seen"] = [x for x in s["busy_seen"] if x[1] > cut][-800:]
    if s.get("coin_busy_seen"):
        s["coin_busy_seen"] = [x for x in s["coin_busy_seen"]
                               if x[1] > cut][-800:]
    if len(s["opens"]) >= 2 and float(s.get("two_open_mark") or 0) < now:
        s["two_open_minutes"] = int(s.get("two_open_minutes") or 0) + 1
        s["two_open_mark"] = now
    save(cfg, s)


def run_half(cfg, con, t0: int, t1: int) -> dict:
    for t in range(t0 + 300, t1, 60):
        con.now = t
        tick(cfg, con, t)
    s = load(cfg)
    rows = [r for r in (s.get("record") or []) if "net" in r]
    nets = [float(r["net"]) for r in rows]
    wins = [n for n in nets if n > 0]
    holds = [float(r["hold_min"]) for r in rows]
    try:
        ev = [json.loads(l) for l in
              Path(cfg["events"]).read_text(encoding="utf-8").splitlines()]
    except OSError:
        ev = []
    kinds = collections.Counter(e.get("event") for e in ev)
    return {
        "closed_trades": len(nets),
        "net_pnl_usd": round(sum(nets), 2),
        "net_before_usd": round(sum(float(r.get("net_before", r["net"]))
                                    for r in rows), 2),
        "walk_usd": round(sum(float(r.get("walk") or 0.0) for r in rows), 2),
        "win_rate_pct": round(100.0 * len(wins) / len(nets), 1) if nets else 0.0,
        "biggest_loss_usd": round(min(nets), 2) if nets else 0.0,
        "hold_min_avg": round(statistics.mean(holds), 1) if holds else None,
        "coins": len({r["pair"] for r in rows}),
        "coin_list": sorted({r["pair"] for r in rows}),
        "per_coin_trades": dict(collections.Counter(r["pair"] for r in rows)),
        "exits": dict(collections.Counter(r["cause"] for r in rows)),
        "dropped_by_rise": int(kinds.get("skip_rise") or 0),
        "max_open": int(s.get("max_open") or 0),
        "peak_deployed_usd": round(float(s.get("peak_deployed") or 0.0), 2),
        "two_open_minutes": int(s.get("two_open_minutes") or 0),
        "entries_while_open": int(s.get("entries_while_open") or 0),
        "busy_drops": int(s.get("busy_drops") or 0),
        "coin_busy_drops": int(s.get("coin_busy_drops") or 0),
        "balance_left": round(float(s["balance"]), 2),
    }
