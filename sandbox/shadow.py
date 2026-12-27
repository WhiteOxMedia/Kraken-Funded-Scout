"""Round 9 - live shadow of the Round-7 shape with the Round-8 risk rule.

Runs beside the live Scout and never touches it. Read-only public Kraken
market data only: Trades, Spread and OHLC from https://api.kraken.com/0/public/
(GET with urllib). No API key, no private endpoint, no order, no push message
(no ntfy), no money, no phone alert.

What it does for the 13 plan coins, on live prints:
  - detects a push the Scout would send: a print that beats the highest print
    of the previous 300 s, then a print at or above signal_px *
    (1 + 0.25/1000 + 0.0007) within 60 minutes;
  - takes the push only if no trade is open and no loss cooldown is active
    (one trade open at a time across all coins; after a loss wait 2h from its
    exit before the next entry; after a win enter at once);
  - shape at entry (Round-7 winner): r24 = (24h high - 24h low) / push price
    from public 1h OHLC bars; goal = 2.0 * r24, stop = 1.0 * r24, trail 0.5%
    below the running high once in profit (never tighter than the initial
    stop), time stop 168h; Funded cost 0.08% round trip ($0.80 on $1,000);
  - records the live spread at entry (public Spread book: round-trip % =
    (ask - bid) / mid * 100);
  - follows the trade on live prints and writes the row and its outcome.

Files:  sandbox/shadow.csv          one row per taken push (header first)
        sandbox/SHADOW_STATUS.md    small daily status summary
        sandbox/logs/shadow.log     event log
        sandbox/shadow_state.json   open trade / cooldown / closed rows

Usage:  python sandbox/shadow.py     (loop forever, poll about every 14 s)
"""
from __future__ import annotations

import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = "https://api.kraken.com/0/public/"
UA = "kraken-shadow-read-only/1.0"
CSV_PATH = HERE / "shadow.csv"
STATUS_PATH = HERE / "SHADOW_STATUS.md"
STATE_PATH = HERE / "shadow_state.json"
LOG_PATH = HERE / "logs" / "shadow.log"
LOG_PATH.parent.mkdir(exist_ok=True)

PAIRS = [("XRPUSD", "XRPUSD"), ("SOLUSD", "SOLUSD"), ("HYPEUSD", "HYPEUSD"),
         ("SUIUSD", "SUIUSD"), ("AVAXUSD", "AVAXUSD"), ("UNIUSD", "UNIUSD"),
         ("ADAUSD", "ADAUSD"), ("NEARUSD", "NEARUSD"), ("TAOUSD", "TAOUSD"),
         ("TRXUSD", "TRXUSD"), ("BTCUSD", "XBTUSD"), ("ETHUSD", "ETHUSD"),
         ("ZECUSD", "ZECUSD")]
WIRE = dict(PAIRS)
COIN = {w: p for p, w in PAIRS}

STAKE = 1000.0
FEE_USD = 0.0008 * STAKE
T_S = 168 * 3600.0
GM, SM, TR = 2.0, 1.0, 0.005
LOSS_WAIT_S = 7200.0
PUSH_ADD = 0.25 / STAKE + 0.0007

COLS = ["status", "coin", "entry_utc", "entry_ts", "push_px", "r24_pct",
        "stop_px", "target_px", "trail_pct", "time_stop_utc",
        "live_spread_rt_pct", "exit_utc", "exit_ts", "exit_px", "exit_kind",
        "net_usd"]


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def log(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def get_public(method, **params):
    """Read-only public market data GET. No key, no signature, no POST."""
    url = API + method + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        doc = json.loads(r.read().decode("utf-8"))
    if doc.get("error"):
        raise RuntimeError(f"{method}: {doc['error']}")
    return doc["result"]


def fetch_trades(wire, since_ns=None):
    p = {"pair": wire}
    if since_ns is not None:
        p["since"] = str(since_ns)
    res = get_public("Trades", **p)
    key = [k for k in res if k != "last"][0]
    out = []
    for row in res[key]:
        try:
            out.append((float(row[2]), float(row[0]), int(row[6])))
        except (IndexError, TypeError, ValueError):
            out.append((float(row[2]), float(row[0]), 0))
    return out, int(res["last"])


def fetch_r24(wire, push_px, now_ts):
    res = get_public("OHLC", pair=wire, interval=1)
    key = [k for k in res if k != "last"][0]
    bars = res[key]
    cur_h = int(now_ts // 3600 * 3600)
    done = [b for b in bars if int(b[0]) < cur_h]
    if len(done) < 24:
        return None
    last24 = done[-24:]
    hi = max(float(b[2]) for b in last24)
    lo = min(float(b[3]) for b in last24)
    if push_px <= 0 or hi <= lo:
        return None
    return (hi - lo) / push_px


def fetch_spread_rt(wire):
    res = get_public("Spread", pair=wire)
    key = [k for k in res if k != "last"][0]
    if not res[key]:
        return None
    row = res[key][-1]
    bid, ask = float(row[1]), float(row[2])
    mid = (bid + ask) / 2.0
    if mid <= 0 or ask < bid:
        return None
    return 100.0 * (ask - bid) / mid


class Shadow:
    def __init__(self):
        self.started = time.time()
        self.open = None
        self.cooldown_until = -1.0
        self.rows = []          # closed trades (dicts matching COLS)
        self.open_row = None
        self.skipped = 0
        self.buffers = {c: [] for c, _ in PAIRS}   # [(ts, px)] last ~10 min
        self.signals = {c: [] for c, _ in PAIRS}   # [(sig_ts, target)]
        self.since = {c: None for c, _ in PAIRS}
        self.last_id = {c: -1 for c, _ in PAIRS}
        self.last_px = {}
        self.polls = 0
        self.errors = 0
        self.last_poll = None
        self.load()
        self.write_csv()
        self.write_status()

    # ---------------------------------------------------------- persistence
    def load(self):
        if not STATE_PATH.exists():
            return
        try:
            d = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        self.started = d.get("started", self.started)
        self.open = d.get("open")
        self.cooldown_until = d.get("cooldown_until", -1.0)
        self.rows = d.get("rows", [])
        self.open_row = d.get("open_row")
        self.skipped = d.get("skipped", 0)
        self.polls = d.get("polls", 0)
        self.errors = d.get("errors", 0)

    def save(self):
        d = dict(started=self.started, open=self.open,
                 cooldown_until=self.cooldown_until, rows=self.rows,
                 open_row=self.open_row, skipped=self.skipped,
                 polls=self.polls, errors=self.errors)
        tmp = STATE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        tmp.replace(STATE_PATH)

    def write_csv(self):
        allrows = list(self.rows)
        if self.open_row is not None:
            allrows = allrows + [self.open_row]
        tmp = CSV_PATH.with_suffix(".tmp")
        with open(tmp, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore")
            w.writeheader()
            for r in allrows:
                w.writerow(r)
        tmp.replace(CSV_PATH)

    def write_status(self):
        n = len(self.rows)
        nets = [r["net_usd"] for r in self.rows if r.get("net_usd") not in (None, "")]
        wins = sum(1 for v in nets if v > 0)
        mean = sum(nets) / len(nets) if nets else None
        lines = [
            "# Shadow status",
            "",
            f"- state: **running** (read-only, no orders, no pushes)",
            f"- started (UTC): {utc(self.started)}",
            f"- last poll (UTC): {utc(self.last_poll) if self.last_poll else 'starting'}",
            f"- polls: {self.polls}  errors: {self.errors}  skipped pushes while blocked: {self.skipped}",
            f"- trades closed: {n}  wins: {wins}  "
            f"mean net: {'n/a' if mean is None else format(mean, '+.2f') + ' $'}",
            f"- open trade: "
            + ("none" if self.open is None else
               f"{self.open['coin']} @ {self.open['push_px']} since {self.open['entry_utc']} UTC"),
            f"- rule: Round-7 shape (168h, goal 2.0x r24, stop 1.0x r24, trail 0.5% in profit), "
            f"one trade at a time + wait 2h after a loss, Funded 0.08% round trip",
            "",
            "## Rows (shadow.csv)",
            "",
            "| status | coin | entry UTC | push px | r24 % | stop | target | time stop UTC | live spread RT % | exit UTC | exit px | exit kind | net $ |",
            "|---|---|---|---:|---:|---:|---:|---|---:|---|---:|---|---:|",
        ]
        for r in list(self.rows) + ([self.open_row] if self.open_row else []):
            lines.append(
                f"| {r.get('status')} | {r.get('coin')} | {r.get('entry_utc')} | "
                f"{r.get('push_px')} | {r.get('r24_pct')} | {r.get('stop_px')} | "
                f"{r.get('target_px')} | {r.get('time_stop_utc')} | "
                f"{r.get('live_spread_rt_pct')} | {r.get('exit_utc', '')} | "
                f"{r.get('exit_px', '')} | {r.get('exit_kind', '')} | "
                f"{r.get('net_usd', '')} |")
        tmp = STATUS_PATH.with_suffix(".tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        tmp.replace(STATUS_PATH)

    # ------------------------------------------------------------- trading
    def try_open(self, coin, push_ts, push_px):
        if self.open is not None or push_ts < self.cooldown_until:
            self.skipped += 1
            self.save()
            return
        wire = WIRE[coin]
        try:
            r24 = fetch_r24(wire, push_px, push_ts)
            spread = fetch_spread_rt(wire)
        except Exception as e:  # noqa: BLE001
            self.errors += 1
            log(f"entry data error {coin}: {e!r}")
            self.save()
            return
        if r24 is None or r24 <= 0:
            log(f"skip {coin}: no 24h OHLC range")
            self.skipped += 1
            self.save()
            return
        goal = push_px * (1.0 + GM * r24)
        stop = push_px * (1.0 - SM * r24)
        tstop = push_ts + T_S
        self.open = dict(
            coin=coin, wire=wire, entry_ts=push_ts, entry_utc=utc(push_ts),
            push_px=push_px, r24=r24, stop_px=stop, target_px=goal,
            time_stop_ts=tstop, time_stop_utc=utc(tstop),
            live_spread_rt_pct=spread, high_px=push_px)
        self.open_row = dict(
            status="OPEN", coin=coin, entry_utc=utc(push_ts),
            entry_ts=round(push_ts, 3), push_px=round(push_px, 8),
            r24_pct=round(100.0 * r24, 4), stop_px=round(stop, 8),
            target_px=round(goal, 8), trail_pct=0.5,
            time_stop_utc=utc(tstop),
            live_spread_rt_pct=(round(spread, 5) if spread is not None else ""),
            exit_utc="", exit_ts="", exit_px="", exit_kind="", net_usd="")
        log(f"OPEN {coin} push {push_px} r24 {100*r24:.3f}% stop {stop} "
            f"target {goal} spread {spread} time_stop {utc(tstop)}")
        self.save()
        self.write_csv()
        self.write_status()

    def check_exit_on_print(self, coin, t, px):
        o = self.open
        if o is None or o["coin"] != coin:
            return
        prev_high = o["high_px"]
        armed = prev_high > o["push_px"]
        lvl = max(o["stop_px"], prev_high * (1.0 - TR)) if armed else o["stop_px"]
        if px <= lvl:
            self.close(px, t, "trail" if (armed and lvl > o["stop_px"]) else "stop")
            return
        if px >= o["target_px"]:
            self.close(px, t, "goal")
            return
        if px > o["high_px"]:
            o["high_px"] = px

    def close(self, exit_px, exit_ts, kind):
        o = self.open
        if o is None:
            return
        net = (exit_px / o["push_px"] - 1.0) * STAKE - FEE_USD
        row = self.open_row
        row.update(status="CLOSED", exit_utc=utc(exit_ts),
                   exit_ts=round(exit_ts, 3), exit_px=round(exit_px, 8),
                   exit_kind=kind, net_usd=round(net, 2))
        self.rows.append(row)
        self.open = None
        self.open_row = None
        self.cooldown_until = (exit_ts + LOSS_WAIT_S) if net <= 0 else exit_ts
        log(f"CLOSE {o['coin']} {kind} at {exit_px} net {net:+.2f} "
            f"cooldown_until {utc(self.cooldown_until)}")
        self.save()
        self.write_csv()
        self.write_status()

    def check_time_stop(self, now_ts):
        o = self.open
        if o is None or now_ts < o["time_stop_ts"]:
            return
        px = self.last_px.get(o["coin"])
        if px is None:
            px = o["push_px"]
        self.close(px, o["time_stop_ts"], "time")

    def on_print(self, coin, t, px):
        """One new live print: update window, signals, push and open trade."""
        buf = self.buffers[coin]
        while buf and buf[0][0] <= t - 300.0:
            buf.pop(0)
        sigs = self.signals[coin]
        sigs[:] = [(st, tg) for st, tg in sigs if t - st <= 3600.0]
        wmax = max((p for _, p in buf), default=None)
        if wmax is not None and px > wmax:
            sigs.append((t, px * (1.0 + PUSH_ADD)))
        buf.append((t, px))
        if len(buf) > 20000:
            del buf[:len(buf) - 5000]
        self.last_px[coin] = px
        # push: first active signal whose target this print reaches
        for i, (st, tg) in enumerate(sigs):
            if px >= tg:
                del sigs[:i + 1]
                self.try_open(coin, t, px)
                break
        self.check_exit_on_print(coin, t, px)

    # ---------------------------------------------------------------- poll
    def poll(self):
        for coin, wire in PAIRS:
            try:
                trades, last = fetch_trades(wire, self.since[coin])
            except urllib.error.HTTPError as e:
                self.errors += 1
                log(f"trades http error {coin}: {e.code}")
                if e.code == 429:
                    time.sleep(5.0)
                continue
            except Exception as e:  # noqa: BLE001
                self.errors += 1
                log(f"trades error {coin}: {e!r}")
                continue
            first = self.since[coin] is None
            self.since[coin] = last
            keep = []
            for t, px, tid in trades:
                if tid and tid <= self.last_id[coin]:
                    continue
                if tid:
                    self.last_id[coin] = max(self.last_id[coin], tid)
                keep.append((t, px))
            keep.sort(key=lambda x: x[0])
            if first:
                # seed the 300 s rolling window; no signals from history
                now = keep[-1][0] if keep else time.time()
                for t, px in keep:
                    if t >= now - 300.0:
                        self.buffers[coin].append((t, px))
                if keep:
                    self.last_px[coin] = keep[-1][1]
                continue
            for t, px in keep:
                self.on_print(coin, t, px)
            time.sleep(0.08)
        self.polls += 1
        self.last_poll = time.time()
        self.check_time_stop(time.time())
        self.save()
        self.write_status()

    def run(self):
        log(f"shadow started: {len(PAIRS)} coins, public read-only endpoints "
            f"(Trades, Spread, OHLC); ended={False}")
        while True:
            t0 = time.time()
            try:
                self.poll()
            except Exception as e:  # noqa: BLE001
                self.errors += 1
                log(f"poll loop error: {e!r}")
            dt = time.time() - t0
            time.sleep(max(1.0, 14.0 - dt))


if __name__ == "__main__":
    Shadow().run()
