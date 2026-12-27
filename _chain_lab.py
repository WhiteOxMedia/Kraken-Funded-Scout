"""Chained contest lab: all three 30-day windows from ONE carried balance.

Research harness. Read-only over the cached candles. The shipped defaults are
the baseline; each candidate changes entry selection (volatility filter) and/or
exit selection (time stop, break-even promotion) as explicit parameters, so a
winning candidate can be ported to config.py and the live scanner afterwards.

Window rule: a window is PASSED when balance >= window_start * 1.12 inside it;
it FAILS on the death line (balance <= window_start * 0.97). Balance and the
survivability guard carry from one window into the next. A position opened in
one window may close in the next (as live), and its PnL books where it closes.

Sizing mirrors LIVE: `min(size_frac of balance, contest_account.max_entry_usd)`
so no row's worst case may eat more than RISK_PER_TRADE_FRAC (34%) of the
remaining buffer. `buffer_cap_frac=None` restores the old uncapped flat sizing
for comparison only — never use it to argue a candidate is safe.

The two BOOK rules are modelled too (`book_caps=True`): aggregate notional may
not pass 60% of the balance, and the whole book's worst case in one 3% flush
may not pass half the remaining buffer. That second rule is what limits
`slots`: more concurrent rows buy *diversification*, not more exposure.

`fee_rt_pct` charges a round trip on the notional and now DEFAULTS to live's
own number, `contest_account.COST_ROUNDTRIP_PCT` (0.08 = the contest's 0.04%
spread each side, charged on the notional and booked net by pnl_net_usd). Pass
0.0 only when a table is explicitly labelled GROSS; gross results at high trade
counts are not a result.
"""
from __future__ import annotations

import functools
import heapq
import itertools
import json
import pickle
import sqlite3
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

import backtest_12pct_compare as bt
import contest_account as ca
import survival_guard as sg
from config import TradingConfig

START = bt.START
_WIN_TIMEZONE = ZoneInfo("America/Denver")
WIN = 1 + bt.WIN_PCT / 100
DEATH = 1 - bt.DEATH_PCT / 100
# matches background_scanner.MAX_AGGREGATE_EXPOSURE_FRAC (notional across every
# open row); the gap-stress half-buffer rule comes from contest_account
AGG_FRAC = 0.60
BOUNDS = [pd.Timestamp(a, tz="UTC") for a, _ in bt.WINDOWS] + \
         [pd.Timestamp(bt.WINDOWS[-1][1], tz="UTC")]
# THE SCANNER THE LAB IS SUPPOSED TO MEASURE. Live's Oct 9 unified rule sends a
# downward-trend fire to minimum size instead of refusing it, and the lab went
# five sessions without that rule -- so its "baseline" was a scanner nobody
# runs. Pass `**LIVE_ENTRY` into run() for any number that claims to describe
# live; omit it only to reproduce the old bare-baseline tables above.
LIVE_ENTRY = {"entry_ema": (9, 21), "weak_ema": 0.10}


def load():
    con = sqlite3.connect(f"file:{bt.DB}?mode=ro", uri=True)
    pairs = bt.load_pairs(con)
    con.close()
    atrs = {p: bt.atr14(df) for p, df in pairs.items()}
    cache = Path(tempfile.gettempdir()) / "kraken_scout_entries.pkl"
    events = sorted(bt.resolve_events(pairs, pickle.loads(cache.read_bytes())),
                    key=lambda e: e[0])
    return pairs, atrs, events


class Exits:
    """Resolve a trade once. Exit rules are functions of the entry candle."""

    def __init__(self, pairs, atrs, cfg, max_hold=None):
        self.pairs, self.atrs, self.cfg = pairs, atrs, cfg
        # the 14-day hold cap is expressed in BARS, so a slower frame needs a
        # smaller number: 336 at 1h, 84 at 4h. Default keeps live's 1h cap.
        self.max_hold = int(max_hold or bt.MAX_HOLD)
        self.cache = {}
        self._a = bt._arrays(pairs)

    def atr(self, p, i):
        return self.atrs[p].iloc[i]

    def close(self, p, i):
        return float(self._a[p][3][i])

    def ma(self, p, n, i):
        key = ("ma", p, n)
        s = self.cache.get(key)
        if s is None:
            s = self._a[p][3].cumsum()
            self.cache[key] = s
        if i + 1 < n:
            return None
        base = s[i - n] if i >= n else 0.0
        return float((s[i] - base) / n)

    def emas(self, p, spans):
        key = ("ema", p, spans)
        v = self.cache.get(key)
        if v is None:
            s = pd.Series(self._a[p][3])
            v = tuple(s.ewm(span=n, adjust=False).mean().to_numpy() for n in spans)
            self.cache[key] = v
        return v

    def resolve(self, p, i, be_r=None, time_h=None, trail_after=None, trail_gap=None,
                rev_ema=None, no_tp=False):
        key = (p, i, be_r, time_h, trail_after, trail_gap, rev_ema, no_tp)
        if key in self.cache:
            return self.cache[key]
        op_a, lo_a, hi_a, cl_a, idx = self._a[p]
        n_bars = len(cl_a)
        entry = float(cl_a[i])
        a = self.atr(p, i)
        if not (a and a > 0) or i + 1 >= n_bars:
            self.cache[key] = None
            return None
        stop, tp = bt.live_levels(entry, a, self.cfg)
        if stop is None or stop >= entry:
            self.cache[key] = None
            return None
        lim = min(n_bars, i + 1 + self.max_hold)
        if time_h:
            lim = min(lim, i + 1 + int(time_h))
        if no_tp:
            # let the winners run: the only ceiling is the trend itself
            tp = float("inf")
        _rev = self.emas(p, rev_ema) if rev_ema else None
        cur_stop, armed = stop, False
        risk = entry - stop
        be_level = entry + risk * be_r if be_r else None
        t_after = entry + risk * trail_after if trail_after else None
        trail_on, peak = False, entry
        out = None
        for j in range(i + 1, lim):
            o, lo, hi = op_a[j], lo_a[j], hi_a[j]
            if o <= cur_stop:
                out = (j, o, "stop"); break
            if o >= tp:
                out = (j, o, "target"); break
            if lo <= cur_stop:
                out = (j, cur_stop, "stop"); break
            if hi >= tp:
                out = (j, tp, "target"); break
            if _rev is not None:
                # live's own rule ("when the trend reverses then get out"):
                # EMA_short under EMA_long AND price under it -> close here
                _es_j, _el_j = _rev
                if _es_j[j] < _el_j[j] and cl_a[j] < _el_j[j]:
                    out = (j, cl_a[j], "revert"); break
            if be_level is not None and not armed and hi >= be_level:
                armed, cur_stop = True, max(cur_stop, entry)
            if t_after is not None:
                peak = max(peak, hi)
                if trail_on or hi >= t_after:
                    trail_on = True
                    cur_stop = max(cur_stop, peak - risk * trail_gap)
        if out is None:
            j = lim - 1
            out = (j, cl_a[j], "time")
        res = (out, stop, tp, entry, idx[out[0]])
        self.cache[key] = res
        return res


@functools.lru_cache(maxsize=100_000)
def rot_info(ts) -> tuple[str, float]:
    """(rotation key, minutes into it) for a UTC candle timestamp.

    The rotation is the SCANNER's 4h Denver-local block (R1 00-04 ... R5 16-20,
    then the 20-24 cooldown), not a UTC 4h candle: with Denver at UTC-6/-7 the
    two are three hours apart, and live's no-buy window is the local one.
    """
    _t = pd.Timestamp(ts)
    _loc = (_t.tz_localize("UTC") if _t.tzinfo is None else _t).to_pydatetime()
    _loc = _loc.astimezone(_WIN_TIMEZONE)
    _start = (_loc.hour // 4) * 4
    _mins = (_loc.hour - _start) * 60.0 + _loc.minute + _loc.second / 60.0
    return f"{_start:02d}-{_start + 4:02d}", _mins


@functools.lru_cache(maxsize=8192)
def _beta(pair: str) -> float:
    """The live flush beta for this coin (profile drawdown / 3%, clamped)."""
    try:
        return float(ca.stress_beta(pair))
    except Exception:
        return 1.0


def _row_stop_pct(size_usd: float, buf: float) -> float:
    """A row's real stop as a % of its size: live's _hard_stop_usd
    (min(2.5% of size, half the buffer), floored at $0.50) in percent."""
    if size_usd <= 0:
        return 0.0
    hard = max(0.50, min(size_usd * 0.025, max(0.0, buf) * 0.5))
    return hard / size_usd * 100.0


def _st_bump(stats, key, n=1):
    """Count a live-path event (research instrumentation only)."""
    if stats is not None:
        stats[key] = int(stats.get(key) or 0) + n


def _st_max(stats, key, v):
    if stats is not None:
        stats[key] = max(float(stats.get(key) or 0.0), float(v))


def run(pairs, atrs, events, cfg, exits: Exits, slots=1, max_risk_pct=None,
        be_r=None, time_h=None, guard_on=True, size_frac=bt.TRADE_FRACTION,
        risk_budget=None, max_notional=None, trend_ma=None,
        trail_after=None, trail_gap=None, return_rows=False,
        guard_dd_base=None, buffer_cap_frac=ca.RISK_PER_TRADE_FRAC,
        guard_out=None,
        wdd_cap=None,
        book_caps=True, fee_rt_pct=ca.COST_ROUNDTRIP_PCT, below_ma=None,
        tape_guard=None,
        entry_ema=None, weak_ema=None, rev_ema=None, no_tp=False,
        pullback_atr=None, rot_guard=False, rot_filter=None,
        stats_out=None,
        start_balance=None, anchor_balance=None):
    """Sizing defaults to LIVE risk: spend `size_frac` of the balance, but never
    more than the 3% guard allows (`contest_account.max_entry_usd`, i.e. a
    trade's worst case may eat `RISK_PER_TRADE_FRAC` = 34% of the remaining
    buffer). Pass `buffer_cap_frac=None` for the old uncapped flat sizing."""
    _start_bal = float(start_balance or START)
    # THE CONTEST ANCHOR (user rule, Nov 11): the death line stays at the
    # contest's START balance while the balance and the buffer grow -- the
    # +12% target is earned progressively, with no per-window deadline.
    _anchor = float(anchor_balance or _start_bal)
    guard = sg.Guard(cfg=cfg, path=None, state=sg._blank(_start_bal)) if guard_on else None
    open_book = {}            # pair -> (size_usd, its flush loss in usd)
    # the tape read the regime policy uses: BTC's own 24h change at each bar.
    # A long-only book cannot win a falling market, so the option to stand
    # down is worth measuring against the option to trade through it.
    btc_ret = {}
    if tape_guard is not None:
        _btc = pairs.get("BTC/USD")
        if _btc is not None:
            _chg = _btc["close"].pct_change(24)
            btc_ret = {ts: float(v) for ts, v in _chg.items() if v == v}
    bal = _start_bal
    # live refuses to buy a downtrend: EMA_short > EMA_long AND close > EMA_long
    # on the 1h frame. A candidate filter has to survive that same bar, so the
    # lab has to hold it too before anything is ported.
    ema_up = {}
    if entry_ema is not None:
        _es_n, _el_n = entry_ema
        _arr = bt._arrays(pairs)
        for _p in pairs:
            _s = pd.Series(_arr[_p][3])
            ema_up[_p] = (_s.ewm(span=_es_n, adjust=False).mean().to_numpy(),
                          _s.ewm(span=_el_n, adjust=False).mean().to_numpy())
    windows = [dict(start=_start_bal, anchor=_anchor, min_bal=_start_bal, max_bal=_start_bal, passed=None,
                    died=False, trades=[])]
    heap = []                 # (exit_ts, seq, payload)
    busy = set()
    seq = 0
    gate, gate_expires = None, None
    wi = 0                    # current window index
    bounds_done = 0
    ev_i = 0

    def advance_to(t):
        """Book every exit strictly before `t`; then open the window starting at t."""
        # `gate`/`gate_expires` MUST be declared: without this the reset below
        # rebound a LOCAL, the outer gate kept its first (pre-trade) verdict,
        # and the survival guard was consulted exactly once per run — so no
        # guard setting could change any result. Nov 11: found by sweeping the
        # guard and getting byte-identical output.
        nonlocal bal, wi, bounds_done, gate, gate_expires
        while True:
            nd = BOUNDS[bounds_done] if bounds_done < len(BOUNDS) else None
            ne = heap[0][0] if heap else None
            # next thing to process
            cands = [x for x in (nd, ne) if x is not None]
            if not cands:
                return
            nxt = min(cands)
            if nxt > t:
                return
            if ne is not None and ne == nxt:
                _, _, pos = heapq.heappop(heap)
                busy.discard(pos["pair"])
                open_book.pop(pos["pair"], None)
                bal += pos["pnl"]
                k = pos["window"]
                windows[k]["trades"].append(pos["row"])
                windows[k]["min_bal"] = min(windows[k]["min_bal"], bal)
                windows[k]["max_bal"] = max(windows[k]["max_bal"], bal)
                if guard is not None:
                    _dd_base = (bal if guard_dd_base == "balance"
                                else windows[k].get("anchor", windows[k]["start"]))
                    guard.on_trade(pos["pnl"], bal, _dd_base,
                                   now=ne, persist=False)
                    gate = None
                w = windows[k]
                if w["passed"] is None and bal >= w.get("anchor", w["start"]) * WIN:
                    w["passed"] = True
                if w["passed"] is None and bal <= w.get("anchor", w["start"]) * DEATH:
                    w["passed"], w["died"] = False, True
                continue
            # a window boundary: record the carry-in balance
            b = bounds_done
            bounds_done += 1
            if 0 < b < len(BOUNDS) - 1:
                windows.append(dict(start=bal, min_bal=bal, max_bal=bal,
                                    passed=None, died=False, trades=[], anchor=_anchor))
                wi = len(windows) - 1

    for t, p, i in events:
        if t < BOUNDS[0] or t >= BOUNDS[-1]:
            continue
        advance_to(t)
        cw = windows[-1]
        if cw["passed"] is not None:
            continue
        if rot_guard or rot_filter is not None:
            _rkey, _rmins = rot_info(t)
            # live's cooldown: NO BUYS 20:00-24:00 Denver (get_time_block ->
            # no_buy). The lab traded through it; a rotation question can't.
            if rot_guard and _rkey == "20-24":
                continue
            if rot_filter is not None:
                _rmode, _rthr = rot_filter
                if _rmode == "fresh" and _rmins > _rthr:
                    continue
                if _rmode == "mid" and _rmins <= _rthr:
                    continue
                if _rmode == "hour" and int(_rmins // 60) != int(_rthr):
                    continue
        if len(heap) >= slots or p in busy:
            continue
        idx = bt._arrays(pairs)[p][4]
        if i >= len(idx) or i < 0:
            continue
        a = exits.atr(p, i)
        entry = exits.close(p, i)
        if not (a and a > 0):
            continue
        stop, tp = bt.live_levels(entry, a, cfg)
        if stop is None:
            continue
        if max_risk_pct is not None and (entry - stop) / entry * 100 > max_risk_pct:
            continue
        if trend_ma is not None:
            ma = exits.ma(p, trend_ma, i)
            if ma is None or entry <= ma:
                continue
        _trend_mult = 1.0
        if entry_ema is not None:
            _e_s, _e_l = ema_up[p]
            if not (_e_s[i] > _e_l[i] and entry > _e_l[i]):
                # THE UNIFIED RULE (live, Oct 9): a downward-trend fire is
                # ADVERSITY, not a wall -- it lands at minimum size
                # (`_min_size_weaken`, 0.10x) instead of being refused. The
                # lab has to model that, or it measures a scanner that does
                # not exist.
                if weak_ema is None:
                    continue
                _trend_mult = float(weak_ema)
        if pullback_atr is not None:
            # buy the dip INSIDE the uptrend: the close must sit at least
            # `pullback_atr` ATRs under the fast EMA, not at the high
            _e_s, _ = ema_up[p]
            if entry > _e_s[i] - float(pullback_atr) * a:
                continue
        if below_ma is not None:
            # the measured relative edge lives in coins already far under
            # their own average (mean reversion), not above it.
            _n, _frac = below_ma
            ma = exits.ma(p, _n, i)
            if ma is None or entry > ma * (1.0 - _frac):
                continue
        if tape_guard is not None:
            _r = btc_ret.get(t)
            if _r is None or _r < tape_guard:
                continue
        if guard is not None:
            if gate is None or (gate["blocked"] and gate_expires is not None
                                and t >= gate_expires):
                gate = guard.assess(bal, cw.get("anchor", cw["start"]), now=t, persist=False)
                gate_expires = (pd.Timestamp(gate["paused_until"])
                                if gate.get("paused_until") else None)
            if gate["blocked"]:
                _st_bump(stats_out, "guard_blocks")
                continue
            size_mult = float(gate["size_multiplier"] or 1.0)
            if size_mult < 1.0:
                _st_bump(stats_out, "guard_probe_entries")
        else:
            size_mult = 1.0
        res = exits.resolve(p, i, be_r=be_r, time_h=time_h,
                            trail_after=trail_after, trail_gap=trail_gap,
                            rev_ema=rev_ema, no_tp=no_tp)
        if res is None:
            continue
        (j, px, reason), stop, tp, entry, exit_ts = res
        if exit_ts >= BOUNDS[-1]:
            continue
        qty = bal * size_frac * size_mult * _trend_mult / entry
        if buffer_cap_frac is not None:
            # the LIVE 3% guard (contest_account.max_entry_usd): a trade's own
            # stop distance is its worst case, and it may consume at most
            # `buffer_cap_frac` of what is left above the death line. The dd
            # floor (0.5%) and the no-buffer-means-no-entry rule are live.
            buf = bal - cw.get("anchor", cw["start"]) * DEATH
            if buf <= 0:
                _st_bump(stats_out, "buffer_exhausted_skips")
                continue
            # LIVE measures its 3% guard against the coin's PROFILED window
            # drawdown (contest_account.window_drawdown_pct), not this row's
            # stop. `wdd_cap` switches the cap to that distance so a sizing
            # table can state what live would really trade.
            risk_ps = (max(float(wdd_cap(p)), 0.5) / 100.0
                       if wdd_cap is not None
                       else max((entry - stop) / entry, 0.005))
            cap_usd = min(bal, buf * buffer_cap_frac / risk_ps)
            if qty > cap_usd / entry:
                _st_bump(stats_out, "guard_cap_cuts")
                _st_max(stats_out, "_cap_unused", cap_usd)
            qty = min(qty, cap_usd / entry)
        spend = qty * entry
        _st_bump(stats_out, "fires_opened")
        _st_max(stats_out, "max_size_frac", (spend / bal) if bal else 0.0)
        _st_max(stats_out, "max_spend_usd", float(spend))
        cand = 0.0
        if book_caps:
            # live's two BOOK rules: aggregate notional <= 60% of balance, and
            # the whole book's worst case in one 3% flush <= half the buffer
            # (contest_account.stress_allowance_usd). Concurrency without these
            # is not a live configuration, it is a different strategy.
            if sum(s for s, _ in open_book.values()) + spend > AGG_FRAC * bal:
                _st_bump(stats_out, "book_agg_blocks")
                continue
            buf_now = bal - cw.get("anchor", cw["start"]) * DEATH
            allow = ca.stress_allowance_usd(bal, cw.get("anchor", cw["start"]))
            cand = ca.stress_row_loss_usd(
                spend, _row_stop_pct(spend, buf_now), _beta(p))
            if sum(loss for _, loss in open_book.values()) + cand > allow:
                _st_bump(stats_out, "book_stress_blocks")
                continue
        if risk_budget is not None:
            # equal RISK per trade: the stop distance, not a fixed notional,
            # decides the size (wide-stop trades carry less notional)
            risk_ps = (entry - stop) / entry
            if risk_ps <= 0:
                continue
            notional = bal * risk_budget * size_mult / risk_ps
            if max_notional is not None:
                notional = min(notional, bal * max_notional)
            qty = notional / entry
        fee = spend * fee_rt_pct / 100.0      # round trip, charged on notional
        pnl = qty * (px - entry) - fee
        row = {"pair": p, "entry": str(t), "exit": str(exit_ts), "reason": reason,
               "ret_pct": round((px - entry) / entry * 100, 3),
               "ret_net_pct": round((px - entry) / entry * 100 - fee_rt_pct, 3),
               "risk_pct": round((entry - stop) / entry * 100, 3),
               "spend": round(spend, 2),
               "bal_before": round(bal, 2),
               "size_frac": round(spend / bal, 5) if bal else None,
               "fee": round(fee, 4), "pnl": pnl}
        heapq.heappush(heap, (exit_ts, seq, {"pair": p, "pnl": pnl, "row": row,
                                             "window": len(windows) - 1}))
        busy.add(p)
        open_book[p] = (spend, cand)
        seq += 1
    advance_to(BOUNDS[-1])
    # book anything still open at the very end of the data
    while heap:
        _, _, pos = heapq.heappop(heap)
        bal += pos["pnl"]
        windows[pos["window"]]["trades"].append(pos["row"])
        windows[pos["window"]]["min_bal"] = min(
            windows[pos["window"]]["min_bal"], bal)
        windows[pos["window"]]["max_bal"] = max(
            windows[pos["window"]]["max_bal"], bal)

    if guard_out is not None:
        guard_out.append(dict(guard.state) if guard is not None else {})

    out = []
    for k, cw in enumerate(windows):
        tr = cw["trades"]
        rets = [x["ret_pct"] for x in tr]
        wins = [x for x in rets if x > 0]
        losses = [x for x in rets if x <= 0]
        aw = sum(wins) / len(wins) if wins else 0.0
        al = -sum(losses) / len(losses) if losses else 0.0
        end_bal = cw["start"] + sum(x["pnl"] for x in tr)
        passed = cw["passed"] if cw["passed"] is not None else end_bal >= cw["start"] * WIN
        out.append({
            "window": f"{bt.WINDOWS[k][0]} -> {bt.WINDOWS[k][1]}",
            "start_balance": round(cw["start"], 2),
            "trades": len(tr),
            "win_rate_pct": round(100 * len(wins) / len(tr), 2) if tr else 0.0,
            "avg_win_pct": round(aw, 2), "avg_loss_pct": round(al, 2),
            "payoff": round(aw / al, 2) if al else None,
            "breakeven_wr": round(100 * al / (aw + al), 1) if (aw + al) else None,
            # end_balance = start + every trade OPENED in this window, including
            # ones that close after the boundary (their PnL books where they
            # close). close_balance is the balance actually carried out of the
            # window — the contest's own measure, and the one to quote.
            "end_balance": round(end_bal, 2),
            "close_balance": None,
            "min_balance": round(cw["min_bal"], 2),
            "max_balance": round(cw["max_bal"], 2),
            "peak_pct": round((cw["max_bal"] / cw["start"] - 1) * 100, 2),
            "headroom_to_death": round(cw["min_bal"] - cw["start"] * DEATH, 2),
            "passed": bool(passed), "died": bool(cw["died"]),
        })
        if return_rows:
            out[-1]["rows"] = tr
    for k in range(len(out)):
        out[k]["close_balance"] = (round(out[k + 1]["start_balance"], 2)
                                   if k + 1 < len(out) else round(bal, 2))
    return out, bal


def main() -> int:
    pairs, atrs, events = load()
    cfg = TradingConfig()
    exits = Exits(pairs, atrs, cfg)
    base, _ = run(pairs, atrs, events, cfg, exits)
    print("BASELINE", json.dumps(base, indent=1))

    rows = []
    for slots, atr_mult, rr, rb, mn in itertools.product(
            (2, 3),
            (1.0, 1.25, 1.5, 2.0),
            (1.5, 2.0, 2.5, 3.5),
            (0.003, 0.004),
            (0.20,)):
        c = TradingConfig()
        c.atr_multiplier = atr_mult
        c.risk_reward_ratio = rr
        ex = Exits(pairs, atrs, c)
        res, final = run(pairs, atrs, events, c, ex, slots=slots,
                         risk_budget=rb, max_notional=mn)
        rows.append({"slots": slots, "atr_mult": atr_mult, "rr": rr,
                     "risk_budget": rb, "max_notional": mn,
                     "be_r": None, "time_h": None,
                     "trend_ma": None, "trail_after": None,
                     "final": round(final, 2),
                     "passed": [w["passed"] for w in res],
                     "died": any(w["died"] for w in res),
                     "ends": [w["end_balance"] for w in res],
                     "trades": [w["trades"] for w in res],
                     "payoff": [w["payoff"] for w in res],
                     "wr": [w["win_rate_pct"] for w in res],
                     "headroom": [w["headroom_to_death"] for w in res]})
    rows.sort(key=lambda r: (not all(r["passed"]), r["died"], -r["final"]))
    winners = [r for r in rows if all(r["passed"]) and not r["died"]]
    print(f"\n{len(winners)} candidates pass all three windows with no deathline\n")
    for r in rows[:25]:
        print(json.dumps(r))
    Path("_chain_grid.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
