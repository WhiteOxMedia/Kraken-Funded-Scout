"""paper_books.py — two paper books on the live feed (Dec 11).

BOOK A, Anthony's wick: 0.5% thrust, pullback to the midpoint, 1.5% target,
0.3% stop, 120-minute clock, 2-hour wait after a loss only.
BOOK B, big moves: 2% thrust, pullback to the midpoint, 4% target, 0.5% stop,
120-minute clock, 2-hour cooldown, no skip filter.

Both: all 40 coins, the coin's real round-trip spread, all in, one position,
one push per event, titled "Scout Paper A" or "Scout Paper B", same three lines.
Each book keeps its own state file, so a restart keeps both.
No order, no money: this is a record.

EVERY BOOK COUNTS FROM ITS PUSH (Dec 13): the minute a trade's +$0.10 buy push
fires, the push price and that minute become the trade's entry, and the stop,
the target, the trail and the get-out clock run from there. A trade that never
pushes keeps its set up fill and stays silent.

BOOK H (Dec 14) is the calibrated entry with the trail taking the win: a
-$1.50 net stop, a 0.30% trail under the high, a goal of at least five round
trips, and the quick fail for a candle that does not pay the cost. Tuned on
Sep 3-18 and scored on Sep 19-Oct 3, it was the only version positive on both
halves ($9.73 and $9.99 on $1,000). It waits for Anthony's word.

BOOK G (Dec 13), Anthony's words: push at +$0.10, goal +$2.00 at a time, -$3.00
and get out, 15 minutes of wait, re-arm, wait for the set up, get back in. A's
entry, one slot, all in at $1,000. The exits are price moves of +0.20% (his
$2.00) and -0.30% (his $3.00); after the coin's measured round trip a win lands
near +$1.20 and a loss near -$3.80. A win re-arms at once; a loss waits 15
minutes. It pushes nothing to the phone, and it does not trade at all until
Anthony says start.
"""
import argparse
import json
import os
import sqlite3
import statistics
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import push_rule
import scout_push as sp
import spread_book as sb

# The tier the books are being run at. The push figure comes from push_rule:
# $0.10 at the $1,000 tier, $1.00 on every other tier.
TIER_USD = 1000.0

# COUNT FROM THE PUSH, or from the set up fill. Anthony's rule (Dec 13) counted
# every book from its push; the stored-price test then showed that measuring
# from the push price made all seven books worse (A -$512 -> -$953, wins 18.6%
# -> 9.1%; B, E and F turned from small wins into losses). Anthony said "do
# that", so A to F count from the set up fill again: the target, the stop, the
# trail, the get-out clock and the net PnL run from the fill, and the buy push
# is only a trigger. A book may set its own answer with "count_from_push".
COUNT_FROM_PUSH = False
# BOOK G KEEPS ITS OWN ANSWER (Dec 13): it was built and tested counting from
# the push price, and it is not running.
COUNT_FROM_PUSH_BOOKS = {"G"}

MST = ZoneInfo("America/Denver")
DB = "ohlcv_cache.db"
START = 1000.0
# A BOOK ENDS (Dec 12, Anthony's rule): 30 days from its start, or 20 closed
# trades, whichever comes first. It then writes one final results file, keeps
# its state file and stops trading and pushing. Nothing is deleted.
END_DAYS = 30
END_TRADES = 20
# A trade made while the newest bar is more than this many minutes behind the
# clock is marked on its own line with stale_min. Nothing is removed.
STALE_MAX = 5

BOOKS = {
    "A": {"title": "Scout Paper A", "thrust": 0.005, "target": 0.015,
          "stop": 0.003, "clock": 120, "cooldown": 120, "push_phone": False,
          "state": Path("paper_a_state.json"), "events": Path("paper_a.jsonl")},
    "B": {"title": "Scout Paper B", "thrust": 0.02, "target": 0.04,
          "stop": 0.005, "clock": 120, "cooldown": 120, "push_phone": False,
          "state": Path("paper_b_state.json"), "events": Path("paper_b.jsonl")},
    # BOOK C, the real breakout (Dec 11): the thrust bar must close above the
    # highest high of the previous 30 minutes, and the pullback must hold at or
    # above that level. Target is max(5x the coin's spread, 1.5%).
    "C": {"title": "Scout Paper C", "thrust": 0.005, "target": 0.015,
          "stop": 0.003, "clock": 120, "cooldown": 120, "breakout": True,
          "push_phone": False,
          "state": Path("paper_c_state.json"), "events": Path("paper_c.jsonl")},
    # BOOK D, quick fail then re-arm (Dec 11): same entry as A, but the first
    # candle after the fill must close above the fill by the coin's round-trip
    # spread, or the trade exits at that close. A quick-fail exit re-arms at
    # once (no wait); a target does not wait either; a stop waits two hours.
    "D": {"title": "Scout Paper D", "thrust": 0.005, "target": 0.015,
          "stop": 0.003, "clock": 120, "cooldown": 120, "quickfail": True,
          "push_phone": False,
          "state": Path("paper_d_state.json"), "events": Path("paper_d.jsonl")},
    # BOOK E, let the few big winners run (Dec 11): B's entry, unchanged. The
    # exit has no cap. The stop sits 0.5% below the fill; once the trade is up
    # 1% the stop moves to the fill and cannot lose; after that it trails 1%
    # below the highest price reached and only ever moves up. 240-minute clock.
    "E": {"title": "Scout Paper E", "thrust": 0.02, "target": None,
          "stop": 0.005, "clock": 240, "cooldown": 120, "trail": True,
          "trail_pct": 0.01, "breakeven_at": 0.01, "push_phone": False,
          "state": Path("paper_e_state.json"), "events": Path("paper_e.jsonl")},
    # BOOK F, live from Dec 11: B's entry and B's 4% cap, with a late trail.
    # The cap holds a small trade exactly as B does. Only when a trade passes
    # +3% does the trail take over: the stop lifts to +2.5% on that bar, then
    # trails 1% under the high and only ever moves up. No target above 4%.
    "F": {"title": "Scout Paper F", "thrust": 0.02, "target": 0.04,
          "stop": 0.005, "clock": 120, "cooldown": 120, "trail": True,
          "trail_pct": 0.01, "trail_after": 0.03, "stop_at": 0.025,
          "push_phone": True,
          "state": Path("paper_f_state.json"), "events": Path("paper_f.jsonl")},
    # BOOK G, THE CALIBRATED BOOK (Dec 13), rebuilt in place of the old $2/$3
    # rule. One slot, all in at $1,000, $1,000 tier only. A coin may enter only
    # when its own round trip is a quarter of the goal at most and the goal is
    # at least five times that cost. The buy push fires only while the price is
    # rising over the last two minutes; no rise, no push and no trade. The win
    # is +$2.00 net and the loss -$3.00 net, counted from the push price and the
    # push minute. A win re-arms at once; a loss waits 15 minutes. It ends at 20
    # closed trades or 30 days like every other book.
    # NOT STARTED (Dec 13): it waits for Anthony's word, so main() skips a book
    # that is not enabled.
    "G": {"title": "Scout Paper G", "thrust": 0.005, "target": None,
          "stop": 0.003, "clock": 120, "cooldown": 15,
          "net_target": 2.00, "net_stop": 3.00,
          "cost_gate": True, "rise_lookback": 2,
          "buy_full_text": True, "push_phone": False, "enabled": False,
          "state": Path("paper_g_state.json"), "events": Path("paper_g.jsonl")},
    # BOOK H, THE TRAIL BOOK (Dec 14): the calibrated entry, with the trail
    # taking the win instead of a fixed target. Same entry as G: a 0.5% thrust,
    # the pullback to the midpoint, and a buy push at +$0.10 only while the
    # price rose over the last two minutes; no rise, no push and no trade. One
    # slot, all in at $1,000, $1,000 tier only. The goal is the larger of $1.00
    # and five round trips of the coin, so the target is never less than five
    # times what the trade pays; the book does not take that target, it is the
    # line the trade must be able to reach. The stop is -$1.50 net and a coin
    # may enter only when its round trip is at most half of it ($0.75), so the
    # stop can carry the cost it is charged. Once the price rises the stop
    # follows 0.30% under the highest price reached and only ever moves up, so
    # a win is booked only when the trail breaks: one big move pays for many
    # small losses. A trade that does not pay its round trip in the next minute
    # leaves at that close and re-arms at once, but never below the stop: a
    # candle that went through the stop is a stop. A loss waits 15 minutes.
    # Tuned on Sep 3-18, scored on Sep 19-Oct 3. Phone off. STARTED (Dec 13,
    # Anthony said "go live on H"); the rules above are unchanged.
    "H": {"title": "Scout Paper H", "thrust": 0.005, "target": None,
          "stop": 0.003, "clock": 120, "cooldown": 15,
          "net_target": 1.00, "net_stop": 1.50, "target_mode": "max5",
          "cost_cap_usd": 0.75, "cost_gate": False,
          "target_off": True, "trail": True, "trail_pct": 0.003,
          "quickfail": True, "quickfail_after_push": True,
          "quickfail_bounded": True, "rise_lookback": 2,
          "buy_full_text": True, "push_phone": False, "hold_field": True,
          # THE DEPTH GATE, WINDOWED (Dec 13). The line is a share of the
          # money that trades in 60 minutes, gated on the thin (10th
          # percentile) hour, with only half the admitted order usable. The
          # window is in the config because a share of a minute and a share of
          # an hour are different rules. AVAX is out: its thin hour leaves
          # $356, under a $1,000 order.
          "count_from_push": True,
          "depth_line_pct": {1000: 0.05}, "depth_window_min": 60,
          "depth_window_stat": "p10", "depth_safety": 0.5,
          "coins": ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "UNIUSD"],
          "enabled": True,
          "state": Path("paper_h_state.json"), "events": Path("paper_h.jsonl")},
}


def mark_unjudged(row):
    """A closed row written before the push flag existed was never judged.

    It reads null — not false, not 0.0 — so it is never counted as silent and
    never counted as buzzed. A real true or false is left exactly as it is.
    This is the one place the old rows are read, so the record and the exit
    events both go through it.
    """
    if not isinstance(row, dict):
        return row
    closed = row.get("event") == "exit" or ("cause" in row and "net" in row
                                            and "trade_id" in row)
    if closed:
        if "pushed" not in row:
            row["pushed"] = None
        if "peak_net" not in row:
            row["peak_net"] = None
    return row


def mark_unjudged_rows(rows):
    for row in rows or []:
        mark_unjudged(row)
    return rows or []


def load_events(cfg):
    """A book's event lines, with the old closed rows marked null."""
    out = []
    try:
        for line in open(cfg["events"], encoding="utf-8"):
            if line.strip():
                out.append(mark_unjudged(json.loads(line)))
    except OSError:
        pass
    return out


# ONE RECORD WITH LIVE SCOUT (Dec 19): paper and live pushes share the
# same push results record and fields. mode is only a label.
PUSH_LOG = Path(os.environ.get("SCOUT_PUSH_RESULTS_FILE")
                or (Path(os.environ.get("SCOUT_RUNTIME_DIR") or ".")
                    / "push_results.jsonl"))
PUSH_TOPIC = Path("push_topic.txt")
_urlopen = urllib.request.urlopen


def mark_push_unjudged(row):
    """A push line written before the trade id existed was never tied to a
    trade. It reads None — unjudged — never as a trade that did not exist.
    A line written before sent existed reads None too: no one knows whether the
    phone rang, so it is never counted either way."""
    if isinstance(row, dict):
        if "trade_id" not in row:
            row["trade_id"] = None
        if "pnl_usd" not in row:
            row["pnl_usd"] = None
        if "sent" not in row:
            row["sent"] = None
    return row


def load_pushes(path=None):
    """The push log, every line tied to its trade where the id is known."""
    out = []
    try:
        for line in open(path or PUSH_LOG, encoding="utf-8"):
            if line.strip():
                out.append(mark_push_unjudged(json.loads(line)))
    except OSError:
        pass
    return out


def load(cfg):
    try:
        s = json.loads(cfg["state"].read_text(encoding="utf-8"))
    except Exception:
        s = {"balance": START, "contest": 1, "cstart": None, "open": None,
             "seen": [], "trades": 0, "passes": 0, "fails": 0,
             "cooldown_until": 0, "record": [], "started": time.time()}
    mark_unjudged_rows(s.get("record"))
    return s


def save(cfg, s):
    tmp = str(cfg["state"]) + ".tmp"
    Path(tmp).write_text(json.dumps(s, indent=1), encoding="utf-8")
    Path(tmp).replace(cfg["state"])


def results_path(cfg):
    """The book's one final results file, named after its state file."""
    return Path(str(cfg["state"]).replace("_state.json", "_results.json"))


def book_over(cfg, s, now):
    """True when this book has served its purpose: 30 days, or 20 closed
    trades, whichever comes first."""
    if int(s.get("trades") or 0) >= END_TRADES:
        return True
    started = float(s.get("started") or 0.0)
    return bool(started) and float(now) >= started + END_DAYS * 86400.0


def finish(cfg, s, now):
    """Write the book's one final results file and mark it finished.

    The counts are read from the book's own record and from the push log that
    carries the book's title, so a book that never pushed (A-E) honestly shows
    zero buy pushes and zero skipped exits.
    """
    rows = [r for r in (s.get("record") or []) if isinstance(r, dict) and "net" in r]
    closed = len(rows)
    net = round(sum(float(r.get("net") or 0.0) for r in rows), 2)
    wins = sum(1 for r in rows if float(r.get("net") or 0.0) > 0)
    reached = sum(1 for r in rows if r.get("pushed") is True)
    pushes = [p for p in load_pushes()
              if p.get("book") == cfg["title"]
              or (not p.get("book") and p.get("title") == cfg["title"])]
    buys = sum(1 for p in pushes
               if str(p.get("text") or "").lower().startswith("buy")
               and p.get("sent") is True)
    skipped = sum(1 for p in pushes if p.get("phone_skipped"))
    days = round((float(now) - float(s.get("started") or now)) / 86400.0, 2)
    why = "20 closed trades" if closed >= END_TRADES else "30 days"
    win_rate = round(wins / closed, 4) if closed else None
    doc = {
        "book": cfg["title"],
        "finished_at": datetime.now(MST).isoformat(),
        "started": float(s.get("started") or 0.0),
        "days_run": days,
        "end_reason": why,
        "closed_trades": closed,
        "net_pnl_usd": net,
        "balance": round(float(s.get("balance") or 0.0), 2),
        "trades_reaching_push_bar": reached,
        "buy_pushes_sent": buys,
        "exits_skipped": skipped,
        "wins": wins,
        "win_rate": win_rate,
        "summary": (f"{cfg['title']} is finished ({why}). {closed} closed trades, "
                    f"net ${net:+,.2f}, {reached} reached the push bar, "
                    f"{buys} buy pushes sent, {skipped} exits skipped."),
    }
    path = results_path(cfg)
    tmp = str(path) + ".tmp"
    Path(tmp).write_text(json.dumps(doc, indent=1), encoding="utf-8")
    Path(tmp).replace(path)
    s["finished_at"] = doc["finished_at"]
    s["end_reason"] = why
    s["summary"] = doc["summary"]
    print(doc["summary"], flush=True)
    return doc


def push(text: str, title: str, trade_id=None, pnl=None,
         phone: bool = False, skipped=None) -> int | str | None:
    """Send a paper push through Scout Pro's ONE phone path (Dec 19).

    The path is background_scanner._push_to_phone. The push is named
    "Scout Pro" and recorded in the same push_results record and fields as
    live Scout. mode="paper" and book=this book's title are labels only.
    Paper never calls the phone, on any route. The record is written with
    sent false and phone_skipped "paper_not_pushed".
    """
    try:
        import background_scanner as _bs
        try:
            topic = PUSH_TOPIC.read_text(encoding="utf-8").strip() or None
        except Exception:
            topic = None
        side = ("exit" if str(text).lstrip().lower().startswith(
                    ("sell", "get out")) else "buy")
        book = str(title)
        key = (f"paper:{book}:{trade_id if trade_id is not None else 'na'}"
               f":{side}")
        res = _bs._push_to_phone(
            str(text), title="Scout Pro", signal_side=side,
            keep_text=True, trade_key=key, record_ledger=False,
            paper=True, paper_book=book,
            paper_trade_id=trade_id, paper_pnl=pnl,
            send_enabled=bool(phone), forced_skip=skipped,
            record_file=str(PUSH_LOG), topic_override=topic,
            urlopen_fn=_urlopen,
        )
        if isinstance(res, dict):
            return res.get("http_code", res.get("ok"))
    except Exception:
        pass
    return None


# ── the depth line (Dec 13) ────────────────────────────────────────────
# Every gate must defend itself with live numbers or be cut (Anthony's rule).
# The cost line prices the coin's spread; this line prices the coin's DEPTH:
# how many dollars one order can take out of a minute without being the market
# for that minute. The measure is the Scout's own: coin_history's capacity at
# 1% of a median bar dollars, taken from its stored days.
#
# The line is a share of a median bar and it is set PER TIER, because a bigger
# contest places bigger orders:
#     "depth_by_tier": {1000: 0.05}     # $1,000 tier: 5% of a bar
#     "depth_pct": 0.05                 # a fallback for every other tier
# No line set -> the coin is not checked (that is how A to F run today).
_DEPTH = {"mtime": None, "table": None}


def depth_table():
    """coin_history's stored table, re-read only when the file changes."""
    try:
        m = Path("coin_history.json").stat().st_mtime
        if _DEPTH["table"] is None or _DEPTH["mtime"] != m:
            import coin_history as ch
            _DEPTH["table"] = ch.load()
            _DEPTH["mtime"] = m
        return _DEPTH["table"]
    except Exception:
        return None


def depth_capacity_usd(pair) -> float:
    """Dollars this coin absorbs at 1% of a median bar (0 = not measured)."""
    t = depth_table()
    if not t:
        return 0.0
    rec = (t.get("coins") or {}).get(str(pair or "").replace("USD", "")) or {}
    hist = rec.get("capacity_median_usd")
    if int(rec.get("days") or 0) >= 2 and isinstance(hist, (int, float)):
        return float(hist)
    return float(rec.get("capacity_usd") or 0.0)


def depth_line(cfg, tier=None):
    """The share of the window's turnover this book takes, or None."""
    by = cfg.get("depth_line_pct") or cfg.get("depth_by_tier") or {}
    try:
        t = int(round(float(TIER_USD if tier is None else tier)))
    except (TypeError, ValueError):
        t = None
    if t in by:
        return by[t]
    return cfg.get("depth_pct")


def depth_config(cfg, tier=None):
    """(share, window_min, stat, safety) or None when the book sets no line.

    THE WINDOW IS REQUIRED (Dec 13). A share of one minute and a share of one
    hour are different rules, and this repo compared the two by accident: the
    stored days were hourly and a collector read minutes. A line without
    `depth_window_min` raises here instead of guessing. A book that sets no
    line at all is not gated and keeps its old behaviour.

        "depth_line_pct":   {1000: 0.05}   the share, per tier
        "depth_window_min": 60            the window, in minutes (required)
        "depth_window_stat": "p10"        median | p10 (the thin window)
        "depth_safety":     0.5           only this share of the order is usable
    """
    line = depth_line(cfg, tier)
    if not line:
        return None
    win = cfg.get("depth_window_min")
    if not win:
        raise ValueError(
            f"{cfg.get('title') or cfg.get('state') or 'book'}: a depth line "
            f"({line}) needs depth_window_min in the config — a share of a bar "
            f"means nothing without the bar's length")
    stat = str(cfg.get("depth_window_stat") or "median").lower()
    if stat not in ("median", "p10"):
        raise ValueError(f"depth_window_stat {stat!r} is not median or p10")
    safety = cfg.get("depth_safety")
    safety = 0.5 if safety is None else float(safety)
    if not 0 < safety <= 1:
        raise ValueError(f"depth_safety {safety} is not a share")
    return float(line), int(win), stat, safety


# five-minute cache per pair, so an entry check does not re-read the tape
_DEPTH_BARS = {"stamp": {}, "series": {}}
_DEPTH_CON = {}


def depth_bars(con, pair, window_min, now=None, hours=12):
    """The pair's dollars per minute, empty minutes dropped (Dec 13).

    Dollars in a minute = volume in coins x that minute's close. Minutes with
    no trades are dropped, not counted as zero: a minute with no trade is no
    measure of what a coin can absorb.
    """
    now = int(now if now is not None else time.time())
    need = int(window_min) * max(1, int(hours)) + int(window_min)
    bucket = now // 300
    stamp = _DEPTH_BARS["stamp"].get((id(con), pair))
    if stamp == bucket:
        return _DEPTH_BARS["series"][(id(con), pair)]
    rows = con.execute("select ts, close, volume from ohlcv1m "
                       "where pair=? and ts>? order by ts",
                       (pair, now - need * 60)).fetchall()
    series = [(int(t), float(c) * float(v)) for t, c, v in rows if v and c]
    _DEPTH_BARS["stamp"][(id(con), pair)] = bucket
    _DEPTH_BARS["series"][(id(con), pair)] = series
    return series


def depth_turnover(con, pair, window_min, stat="median", now=None):
    """(the window statistic in dollars, how many windows it rests on)."""
    series = depth_bars(con, pair, window_min, now)
    m = int(window_min)
    if len(series) < m:
        return 0.0, 0
    dollars = [d for _t, d in series]
    sums = sorted(sum(dollars[i - m + 1:i + 1])
                  for i in range(m - 1, len(dollars)))
    if not sums:
        return 0.0, 0
    if stat == "p10":
        return sums[max(0, int(0.10 * (len(sums) - 1)))], len(sums)
    return float(statistics.median(sums)), len(sums)


def depth_capacity(pair, cfg, tier=None, con=None, now=None):
    """(whether the book is gated, the dollars this order may use).

    Capacity = the line's share of the window statistic, times the safety
    share: only half of the admitted order is usable, so a thin window still
    leaves room. A gated book with no tape to measure refuses rather than
    guesses.
    """
    conf = depth_config(cfg, tier)
    if conf is None:
        return False, None
    share, win, stat, safety = conf
    con = con if con is not None else _DEPTH_CON.get("con")
    if con is None:
        return True, 0.0
    turnover, windows = depth_turnover(con, pair, win, stat, now)
    if not turnover or not windows:
        return True, 0.0
    return True, float(share) * float(turnover) * float(safety)


def depth_ok(pair, order_usd, cfg, tier=None, con=None, now=None):
    """(may this order be taken, the coin's capacity under the line)."""
    gated, cap = depth_capacity(pair, cfg, tier, con, now)
    if not gated:
        return True, None
    return (float(cap or 0.0) >= float(order_usd)), float(cap or 0.0)


def push_figure(cfg, balance):
    """The dollar figure a trade's net must reach for the buy push (Dec 13).

    Anthony's rule is the tier's figure, and push_rule holds it: $0.10 at the
    $1,000 tier. A test book may ask for its own number instead:

        "push_usd": 0.50          a flat dollar figure on every tier
        "push_pct": 0.0001        0.01% of the balance ($0.10 at $1,000)

    No book in the runner sets either key, so the live books keep the tier
    figure and nothing about them changes.
    """
    share = cfg.get("push_pct")
    if share:
        return float(share) * float(balance)
    usd = cfg.get("push_usd")
    if usd is not None:
        return float(usd)
    return push_rule.push_usd(TIER_USD)


def push_reached(net, cfg, balance):
    return float(net) >= push_figure(cfg, balance)


def cost_gate_ok(pair, balance, cfg):
    """May this coin be traded at all? (Dec 13)

    Both tests must hold: the round trip costs less than a quarter of the goal,
    and the goal is at least five times the round trip. On the $1,000 book with
    a $2.00 goal the quarter test allows $0.50 and the one-fifth test allows
    $0.40, so $0.40 — a round trip of 0.04% — is the real line.
    """
    goal = float(cfg.get("net_target") or 0.0)
    c = cost(pair) * float(balance)          # dollars, both fees on its spread
    return bool(goal) and 0 < c < goal / 4.0 and goal >= 5.0 * c


def rise_ok(rows, ts, cl, minutes, mode="require"):
    """Did the close rise over the last `minutes` of bars? (Dec 13)

    The newest bar at or before ts - minutes*60 is the one compared with this
    bar's close. A gap in the tape uses the last bar before that minute; no bar
    there counts as no rise. mode "invert" answers the other way: it is how the
    measurement run takes only the set ups this rule refuses, so their money
    can be counted.
    """
    cut = float(ts) - int(minutes) * 60
    was = None
    for r in rows:                 # oldest first
        if r[0] > cut:
            break
        was = r[4]
    rose = was is not None and float(cl) > float(was)
    return (not rose) if mode == "invert" else rose


def rebase_to_push(o, push_px, push_ts, cfg):
    """The push price becomes this trade's entry, and the push minute its start.

    Anthony's rule (Dec 13): the PnL the books track counts from the push, not
    from the set up fill. So the stop, the target, the trail and the get-out
    clock all run from the push price and the push time, and the net charged at
    the exit is counted from there too. The set up fill stays on the trade as
    entry_setup, so the record still shows where the trade came from.
    """
    if not o.get("entry_setup"):
        o["entry_setup"] = o["entry"]
    o["entry"] = float(push_px)
    o["push_px"] = float(push_px)
    o["push_time"] = float(push_ts)
    o["push_at"] = float(push_ts)
    o["ts"] = float(push_ts)
    o["last_ts"] = float(push_ts)
    o["stop_px"] = float(push_px) * (1 - float(o.get("stop_frac")
                                              or cfg["stop"]))
    o["high_water"] = float(push_px)
    o.pop("trailing", None)          # a late trail starts again at the push


def buy_push_text(cfg, o, pnl_now, entry_px=None, push_ts=None, usd=None):
    """The buy line a book writes the moment its trade first reaches the tier
    figure.

    A-F write two words, "Buy X Now": that is all their record has ever
    carried. Book G writes the whole instruction Anthony reads on a lock
    screen — the size, the entry, the target, the stop, the time to get out
    and why the trade fired — because G is the book being judged on its own
    pushes.
    """
    if not cfg.get("buy_full_text"):
        return sp.short_entry(o["pair"])
    # The push tells him what to do at the price the push goes out at, which
    # is also the price the trade will be measured from.
    entry = float(entry_px if entry_px is not None else o["entry"])
    when = float(push_ts if push_ts is not None
                 else (o.get("push_at") or o.get("ts") or 0))
    tgt = entry * (1 + float(o.get("target_pct") or cfg.get("target") or 0.0))
    stop_px = entry * (1 - float(o.get("stop_frac") or cfg["stop"]))
    out_by = datetime.fromtimestamp(when + int(cfg["clock"]) * 60, MST)
    usd = float(usd if usd is not None else (o.get("usd") or 0.0))

    def lvl(x):
        """A level a person can tell apart from the entry: the coin's own
        places under $1, four places above it. A 0.20% move must not read as
        the same number twice."""
        return sp.px(x) if abs(float(x)) < 1 else f"{float(x):,.4f}"

    return (f"Buy {sp.coin(o['pair'])} Now — ${usd:,.0f}\n"
            f"in {lvl(entry)} · out {lvl(tgt)} · stop {lvl(stop_px)}\n"
            f"get out by {out_by:%H:%M} ({int(cfg['clock'])} min)\n"
            f"why: wick pullback · net {pnl_now:+,.2f} · "
            f"cost {cost(o['pair']) * 100:.2f}%")


def log(cfg, row):
    row["at"] = datetime.now(MST).isoformat()
    with open(cfg["events"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    # THE PUSH IS THE TIER'S FIGURE (Dec 11). An entry no longer pushes: the
    # push fires from tick() the first time the open trade's net PnL reaches
    # push_rule.push_usd(TIER_USD) — $0.10 at the $1,000 tier. It never closes
    # the trade. A quick-fail that closes on the first bar never pushes.
    if row.get("event") == "exit":
        # ANTHONY'S RULE (Dec 11): no buy push, no exit push. A book that may
        # buzz the phone sends the exit only when that trade's buy push went
        # out (o["pushed"], set in tick()). With no buy push the line is still
        # written, sent false, and says why: phone_skipped = no_buy_push.
        # A book with push_phone false is unchanged: it never called the phone.
        phone = bool(cfg.get("push_phone"))
        skipped = "no_buy_push" if (phone and not row.get("pushed")) else None
        push(sp.short_exit(row["pair"]), cfg["title"],
             trade_id=row.get("trade_id"), pnl=row.get("net"),
             phone=bool(phone and not skipped), skipped=skipped)


def cost(pair: str) -> float:
    return sb.round_trip(pair, 0.08) / 100.0


def close(cfg, s, o, net, cause, ts, exit_px, cool=True, wall=None):
    # wall is the clock the book believes in. Live passes the tick's now, which
    # is the real clock; a replay passes its own minute, so a wait is measured
    # against the tape and not against today.
    wall = float(wall if wall is not None else time.time())
    s["balance"] += net
    s["trades"] += 1
    # THE SILENCE IS RECORDED (Dec 11). A trade that closed without ever
    # reaching the tier figure says so on its own line: pushed=false, and the
    # best net PnL it ever reached. So a trade that never buzzed is counted,
    # not guessed.
    row = {"trade_id": o.get("id"), "pair": o["pair"], "cause": cause,
           "entry": o["entry"], "exit": exit_px, "net": round(net, 2),
           "pushed": bool(o.get("pushed")),
           "push_px": o.get("push_px"),
           "push_time": o.get("push_time"),
           "entry_setup": o.get("entry_setup"),
           "peak_net": round(float(o.get("peak_net") or 0.0), 2),
           "at": datetime.now(MST).isoformat()}
    # A BOOK THAT MEASURES ITS HOLD (Dec 14): minutes from the push that started
    # the trade to the bar it left on. Only a book that asks for it writes it,
    # so the A to F records keep their old shape.
    if cfg.get("hold_field"):
        row["hold_min"] = round((float(ts) - float(o.get("push_time")
                                                     or o["ts"])) / 60.0, 1)
    if o.get("half_done"):
        row["half_net"] = round(float(o.get("half_net") or 0.0), 2)
    s.setdefault("record", []).append(row)
    # EVERY TRADE IS KEPT (Dec 11). The old line cut the record at 500 and hid
    # 418 of Book D's 918 September trades. Nothing is dropped now.
    stale = int(round((wall - float(ts)) / 60))
    row = {"event": "exit", "pair": o["pair"], "cause": cause,
           "trade_id": o.get("id"), "exit_px": exit_px,
           "net": round(net, 2), "balance": round(s["balance"], 2),
           "pushed": bool(o.get("pushed")),
           "push_px": o.get("push_px"),
           "entry_setup": o.get("entry_setup"),
           "peak_net": round(float(o.get("peak_net") or 0.0), 2)}
    if stale > STALE_MAX:
        s["record"][-1]["stale_min"] = stale
        row["stale_min"] = stale
    log(cfg, row)
    s["open"] = None
    # ANTHONY'S CORRECTION (Dec 11): the two-hour wait comes after a LOSS.
    # After a WIN the next push may come at once. Net is after the spread, so a
    # trade that only looks flat still counts as a loss.
    # The wait starts when the book sees the exit, not at the bar stamp: a stale
    # feed must never turn the two-hour wait into no wait at all.
    s["cooldown_until"] = int(max(ts, wall)) + cfg["cooldown"] * 60 \
        if (cool and net < 0) else 0
    if s["balance"] >= START * 1.12:
        s["passes"] += 1
        log(cfg, {"event": "PASS", "contest": s["contest"],
                  "balance": round(s["balance"], 2)})
        s["balance"], s["contest"] = START, s["contest"] + 1
    elif s["balance"] <= START * 0.97:
        s["fails"] += 1
        log(cfg, {"event": "FAIL", "contest": s["contest"],
                  "balance": round(s["balance"], 2)})
        s["balance"], s["contest"] = START, s["contest"] + 1


def beat(key):
    """The runner's pulse, so a finished book never looks like a dead runner."""
    try:
        open(f"logs/paper_{key}.hb", "w").write(str(time.time()))
    except OSError:
        pass


def tick(key: str, con, now=None):
    cfg = BOOKS[key]
    s = load(cfg)
    now = int(now or time.time())
    # A FINISHED BOOK (Dec 12): it keeps its state file and its pulse, and it
    # trades nothing and pushes nothing. The other books run on untouched.
    if s.get("finished_at"):
        beat(key)
        return
    # THE END, WHEN NO TRADE IS OPEN. A trade already open is allowed to close
    # first, so no position is left hanging in the state file.
    if book_over(cfg, s, now) and not s.get("open"):
        finish(cfg, s, now)
        save(cfg, s)
        beat(key)
        return
    _DEPTH_CON["con"] = con          # the depth gate reads the same tape
    watch = list(dict.fromkeys((cfg.get("coins") or sb.pairs())
                               + ([s["open"]["pair"]] if s["open"] else [])))
    for p in watch:
        rows = con.execute("select ts, open, high, low, close from ohlcv1m "
                           "where pair=? and ts>? order by ts",
                           (p, now - 4 * 3600)).fetchall()
        if s["open"] and s["open"]["pair"] == p:
            o = s["open"]
            if (cfg.get("quickfail") and not o.get("checked")
                    and (o.get("pushed")
                         or not cfg.get("quickfail_after_push"))):
                # A PUSH-ENTRY BOOK JUDGES THE CANDLE AFTER ITS PUSH (Dec 14):
                # before the push the trade does not exist yet, so the set up
                # is left to the rising rule and to no-push-no-trade.
                first = next((bar for bar in rows if bar[0] > o["ts"]), None)
                if first is not None:
                    ts1, _o1, _h1, _l1, c1 = first
                    o["checked"] = True
                    pk = ((_h1 / o["entry"] - 1) * s["balance"]
                          - s["balance"] * cost(p))
                    if pk > float(o.get("peak_net") or -1e18):
                        o["peak_net"] = pk
                    # THE QUICK FAIL NEVER BEATS THE STOP (Dec 14): when the
                    # candle went through the stop level, the stop filled first,
                    # so the trade is left to the stop check below and the loss
                    # stays the one the book set.
                    stop_lvl = float(o.get("stop_px")
                                     or o["entry"] * (1 - cfg["stop"]))
                    through = bool(cfg.get("quickfail_bounded")
                                   and _l1 <= stop_lvl)
                    if c1 < o["entry"] * (1 + cost(p)) and not through:
                        # A quick-fail exit re-arms at once, win or loss.
                        close(cfg, s, o, (c1 / o["entry"] - 1) * s["balance"]
                              - s["balance"] * cost(p), "quickfail", ts1, c1,
                              cool=False, wall=now)
                        save(cfg, s)
                        continue
            trail = bool(cfg.get("trail"))
            stop = float(o.get("stop_px") or o["entry"] * (1 - cfg["stop"]))
            target = o["entry"] * (1 + float(o.get("target_pct") or cfg["target"] or 0))

            def full_net(px, o=o, p=p, s=s):
                """What the whole trade nets if it leaves at px.

                After a half sale the money already booked is added to the
                half that is still running. Without a half sale it is the old
                arithmetic, unchanged.
                """
                c = s["balance"] * cost(p)
                if o.get("half_done"):
                    return (float(o.get("half_net") or 0.0)
                            + (px / o["entry"] - 1) * s["balance"] * 0.5
                            - c * 0.5)
                return (px / o["entry"] - 1) * s["balance"] - c

            for ts, op, hi, lo, cl in rows:
                if ts <= float(o.get("last_ts") or o["ts"]):
                    continue        # each bar is judged once, against the stop
                                    # that existed before it
                peak = ((hi / o["entry"] - 1) * s["balance"]
                        - s["balance"] * cost(p))
                if peak > float(o.get("peak_net") or -1e18):
                    o["peak_net"] = peak
                # THE PUSH: once per trade, the first moment its net PnL reaches
                # the tier figure. The trade stays open.
                pnl_now = ((cl / o["entry"] - 1) * s["balance"]
                           - s["balance"] * cost(p))
                if not o.get("pushed") and push_reached(pnl_now, cfg,
                                                        s["balance"]):
                    look = int(cfg.get("rise_lookback") or 0)
                    if look:
                        mode = str(cfg.get("rise_mode") or "require")
                        if not rise_ok(rows, ts, cl, look, mode):
                            # NO RISE, NO TRADE (Dec 13): the set up is dropped
                            # and named. No push, no entry, no trade, no sell.
                            log(cfg, {"event": ("skip_rise_inverse"
                                                if mode == "invert" else "skip_rise"),
                                      "pair": p, "trade_id": o.get("id"),
                                      "setup_entry": (o.get("entry_setup")
                                                      or o["entry"]),
                                      "close": cl, "lookback_min": look,
                                      "net_at_trigger": round(pnl_now, 2)})
                            s["open"] = None
                            break
                    o["pushed"] = True
                    push(buy_push_text(cfg, o, pnl_now, cl, ts, s["balance"]),
                         cfg["title"], trade_id=o.get("id"), pnl=pnl_now,
                         phone=bool(cfg.get("push_phone")))
                    if cfg.get("count_from_push",
                               COUNT_FROM_PUSH or (key in COUNT_FROM_PUSH_BOOKS)):
                        # The trade is measured from this price and this minute
                        # on. The bar that sent the push cannot also exit it.
                        rebase_to_push(o, cl, ts, cfg)
                        stop = float(o["stop_px"])
                        target = float(o["entry"]) * (
                            1 + float(o.get("target_pct") or cfg["target"] or 0))
                        continue
                # The stop is checked against the level set BEFORE this bar, so
                # a bar cannot both set a new stop and be stopped by it.
                if lo <= stop:
                    if cfg.get("rise_lookback") and not o.get("pushed"):
                        # NO PUSH, NO TRADE (Dec 13): a set up that never lifted
                        # is dropped and named, not booked as a quiet loss.
                        log(cfg, {"event": "skip_setup", "pair": p, "why": "stop",
                                  "trade_id": o.get("id"),
                                  "setup_entry": o.get("entry_setup") or o["entry"],
                                  "close": stop})
                        s["open"] = None
                        break
                    cause = "trail" if (trail and stop > o["entry"]) else "stop"
                    close(cfg, s, o, full_net(stop), cause, ts, stop, wall=now)
                    break
                if trail:
                    # The high water mark only goes up, so the stop only goes up.
                    if hi > float(o.get("high_water") or 0):
                        o["high_water"] = hi
                    hw = float(o["high_water"])
                    # trail_after > 0 is a LATE trail (Book F): the cap holds
                    # until the trade passes that gain, and only then does the
                    # trail take over, with a floor under it.
                    gate = float(cfg.get("trail_after") or 0.0)
                    if not gate or hw >= o["entry"] * (1 + gate):
                        new_stop = max(o["entry"], hw * (1 - cfg.get("trail_pct", 0.01)))
                        if gate:
                            new_stop = max(new_stop,
                                           o["entry"] * (1 + float(cfg.get("stop_at") or 0.0)))
                            o["trailing"] = True
                        if new_stop > stop:
                            stop = new_stop
                            o["stop_px"] = stop
                # THE HALF SALE (Dec 14, Book H variant c): half the trade
                # leaves at the first take and the rest keeps running on the
                # trail, so one big move pays for many small losses.
                part = float(cfg.get("partial_net") or 0.0)
                if (part and o.get("pushed") and not o.get("half_done")
                        and pnl_now >= part):
                    half = ((cl / o["entry"] - 1) * s["balance"] * 0.5
                            - s["balance"] * cost(p) * 0.5)
                    o["half_done"] = True
                    o["half_net"] = half
                    o["half_px"] = cl
                    o["half_ts"] = ts
                    o["last_ts"] = ts
                    log(cfg, {"event": "half", "pair": p,
                              "trade_id": o.get("id"), "exit_px": cl,
                              "net": round(half, 2)})
                    continue
                # SELL INTO THE NEXT SPIKE (Dec 14, Book H variant d): a bar
                # that jumps this much in one minute is the spike the trade
                # was waiting for, so the trade sells at that close.
                spike = float(cfg.get("exit_spike") or 0.0)
                if (spike and o.get("pushed") and op > 0
                        and (cl / op - 1) >= spike):
                    close(cfg, s, o, full_net(cl), "spike", ts, cl, wall=now)
                    break
                # The trade's own target percentage decides: a book with a
                # dollar goal (G) sets it from the goal and the coin's cost.
                tgt_pct = float(o.get("target_pct") or cfg.get("target") or 0.0)
                if (tgt_pct and hi >= target and not cfg.get("target_off")
                        and not (trail and o.get("trailing"))):
                    close(cfg, s, o, full_net(target), "target", ts, target,
                          wall=now)
                    break
                if ts - o["ts"] >= cfg["clock"] * 60:
                    if cfg.get("rise_lookback") and not o.get("pushed"):
                        log(cfg, {"event": "skip_setup", "pair": p, "why": "clock",
                                  "trade_id": o.get("id"),
                                  "setup_entry": o.get("entry_setup") or o["entry"],
                                  "close": cl})
                        s["open"] = None
                        break
                    close(cfg, s, o, full_net(cl), "clock", ts, cl, wall=now)
                    break
                o["last_ts"] = ts
        if s["open"] or now < float(s.get("cooldown_until") or 0):
            continue
        for idx in range(len(rows) - 1):
            ts, op, hi, lo, cl = rows[idx]
            if ts in s["seen"] or op <= 0:
                continue
            if (cl - op) / op < cfg["thrust"]:
                continue
            level = None
            if cfg.get("breakout"):
                if idx < 30:
                    continue
                level = max(r[2] for r in rows[idx - 30:idx])
                if cl <= level:          # a spike, not a breakout
                    continue
            mid = (hi + lo) / 2
            for j in (idx + 1, idx + 2):
                if j >= len(rows):
                    continue                 # no bar there: nothing to check
                if level is not None and (rows[j][3] < level or rows[j][4] < level):
                    continue                 # the broken level did not hold
                if rows[j][3] <= mid:
                    cap = float(cfg.get("cost_cap_usd") or 0.0)
                    if ((cfg.get("cost_gate")
                         and not cost_gate_ok(p, s["balance"], cfg))
                            or (cap and cost(p) * s["balance"] > cap)):
                        # A COIN TOO COSTLY TO TRADE (Dec 13): the round trip is
                        # most of the goal on these coins, so the coin is
                        # skipped and named with its cost. A book may also set
                        # a dollar cap on the round trip, so a loss can carry
                        # the cost it is charged.
                        if ts not in s["seen"]:
                            s["seen"].append(ts)
                            log(cfg, {"event": "skip_cost", "pair": p,
                                      "round_trip_pct": round(cost(p) * 100, 4),
                                      "cost_usd": round(cost(p) * s["balance"], 2),
                                      "goal_usd": float(cfg.get("net_target") or 0.0)})
                        break
                    # THE DEPTH LINE (Dec 13): an order the coin cannot absorb
                    # is refused and named with its capacity, the line and the
                    # window the line was measured on.
                    if depth_config(cfg) is not None:
                        ok_d, dcap = depth_ok(p, s["balance"], cfg)
                        if not ok_d:
                            if ts not in s["seen"]:
                                s["seen"].append(ts)
                                log(cfg, {
                                    "event": "skip_depth", "pair": p,
                                    "order_usd": round(s["balance"], 2),
                                    "capacity_usd": round(float(dcap or 0.0), 2),
                                    "line_pct": round(100.0 * float(
                                        depth_line(cfg) or 0.0), 3),
                                    "window_min": int(cfg.get(
                                        "depth_window_min") or 0),
                                    "window_stat": str(cfg.get(
                                        "depth_window_stat") or "median"),
                                    "safety": float(cfg.get("depth_safety") or 0.5),
                                    "why": ("no measured capacity"
                                            if not dcap else
                                            "order above the depth line")})
                            break
                    # A LATE BAR NEVER OPENS A TRADE (Dec 11). If the bar the
                    # setup came from is more than STALE_MAX minutes behind the
                    # clock, refuse it and write the skip down. Exits are not
                    # blocked: a book that holds a position must be able to leave.
                    late = int(round((now - rows[j][0]) / 60))
                    if late > STALE_MAX:
                        if ts not in s["seen"]:
                            s["seen"].append(ts)
                            log(cfg, {"event": "skip_late", "pair": p,
                                      "bar": rows[j][0], "late_min": late})
                        break
                    s["seen"].append(ts)
                    # ANTHONY'S CORRECTION (Dec 11): he enters when the push
                    # fires, not at the wick midpoint. push_at is the stamp the
                    # push is sent; the fill is the first price after it. The
                    # midpoint is kept for comparison only, and the clock
                    # starts at push_at.
                    push_at = rows[j][0]
                    nxt = rows[j + 1] if j + 1 < len(rows) else None
                    fill = float(nxt[1]) if nxt else float(rows[j][4])
                    tid = sp.trade_id(p, push_at)
                    tgt = cfg["target"]
                    if cfg.get("breakout"):
                        tgt = max(5.0 * cost(p), cfg["target"])
                    stop_frac = float(cfg["stop"])
                    if cfg.get("net_target") is not None:
                        # THE CALIBRATED BOOK (Dec 13): +$2.00 net means the
                        # price must move $2.00 plus the coin's round trip, and
                        # -$3.00 net means $3.00 less that same cost.
                        c = cost(p)
                        goal = float(cfg["net_target"])
                        if cfg.get("target_mode") == "max5":
                            # THE FIVE-TIMES RULE (Dec 14): the goal is never
                            # less than five round trips of this coin, so the
                            # target is always five times what the trade pays.
                            goal = max(goal, 5.0 * c * s["balance"])
                        tgt = goal / s["balance"] + c
                        stop_frac = float(cfg["net_stop"]) / s["balance"] - c
                    s["open"] = {"pair": p, "entry": fill, "midpoint": mid,
                                 "usd": round(s["balance"], 2),
                                 "target_pct": tgt, "stop_frac": stop_frac,
                                 "stop_px": fill * (1 - stop_frac),
                                 "high_water": fill, "pushed": False,
                                 "last_ts": push_at,
                                 "push_at": push_at, "ts": push_at,
                                 "fill_source": "next open" if nxt else "last close",
                                 "id": tid}
                    # No wait is set here. close() sets it, and only on a loss.
                    row = {"event": "entry", "pair": p, "entry": fill,
                           "midpoint": mid, "push_at": push_at,
                                                         "trade_id": tid, "usd": round(s["balance"], 2),
                              "target": (fill * (1 + float(tgt)) if tgt else None),
                           "stop": fill * (1 - stop_frac),
                           "contests": s["contest"],
                           "balance": round(s["balance"], 2)}
                    stale = int(round((now - float(push_at)) / 60))
                    if stale > STALE_MAX:
                        row["stale_min"] = stale
                    log(cfg, row)
                    break
            if s["open"]:
                break
    cut = now - 86400
    s["seen"] = [t for t in s["seen"] if t > cut][-500:]
    save(cfg, s)
    # the last trade is closed: the book writes its results and stops
    if not s.get("open") and not s.get("finished_at") and book_over(cfg, s, now):
        finish(cfg, s, now)
        save(cfg, s)
    beat(key)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    a = ap.parse_args()
    # A DEPTH LINE MUST NAME ITS WINDOW (Dec 13). Check every enabled book
    # before the first tick: a bad gate stops the runner, it never trades
    # ungated.
    for _k in BOOKS:
        _c = BOOKS[_k]
        if not _c.get("enabled", True):
            continue
        try:
            _conf = depth_config(_c)
        except ValueError as _exc:
            raise SystemExit(f"book {_k}: {_exc}")
        # THE BOOT LINE (Dec 13): what this process loaded, printed once, so a
        # restart can be checked from outside without asking the process.
        _coins = _c.get("coins")
        _gate = ("none" if not _conf else
                 f"{_conf[0]:.0%} of a {_conf[1]}-min {_conf[2]}, "
                 f"safety {_conf[3]}")
        print(f"boot {_k}: tier=${TIER_USD:,.0f} "
              f"coins={len(_coins) if _coins else 'all watched'} "
              f"{_coins if _coins else ''} "
              f"push=${push_figure(_c, TIER_USD):.2f} "
              f"stop=${float(_c.get('net_stop') or 0):.2f} gate={_gate}",
              flush=True)
    con = sqlite3.connect(DB, timeout=30)
    while True:
        for key in BOOKS:
            if not BOOKS[key].get("enabled", True):
                continue                # a book Anthony has not started yet
            try:
                tick(key, con)
            except Exception as exc:
                print(f"{key} tick error: {exc}", flush=True)
        # The newest bar this book read, so the watchdog can see a lagging feed.
        try:
            mx = con.execute("select max(ts) from ohlcv1m").fetchone()[0]
            (Path("logs") / "paper_books_bar.json").write_text(
                json.dumps({"ts": mx, "at": time.time()}), encoding="utf-8")
        except Exception:
            pass
        if not a.loop:
            break
        time.sleep(60)


if __name__ == "__main__":
    main()
