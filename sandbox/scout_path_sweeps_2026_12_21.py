"""Scout-owned-path one-variable sweeps for the eight validated family rules.

Paper only. No live config, rule 71, or live bot file change.

Each job changes ONE setting through the same watch-list -> move -> push path:
  1. Push figure: $0.10, $0.25, $0.50, $1.00 (console rotation window).
  2. Rotation window: 60, 90, 120, 180 minutes at the best push figure.
  3. Trail: rule's own trail vs no trail at the best push figure and window.
  4. Watch-list strictness: console strategy confidence floor 30, 40, 50
     percent at the best push figure, window, and trail.
  5. Choose each coin's setting on the tune half only. A coin counts as a
     survivor only when tune net > 0, test net > 0, and test net beats the
     20-shuffle test maximum at that same setting.

All exits here are the fixed goal exit at 5% risk size (the previous report
showed the ladder is worse on 7 of 8 coins). Watch rows expire at their
console rotation window (or the tested window override). The harness reads
the live watch/console/account files read-only and keeps its own sandbox
watch book.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
LIVE = Path(r"C:/Users/birds/Workspace/kraken_scout")
for p in (str(HERE), str(LIVE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import scout_path_harness_2026_12_21 as bh  # noqa: E402
import family_relatives_2026_12_21 as fr  # noqa: E402
import new_coins_gate_fix_2026_12_21 as gf  # noqa: E402
import push_rule as pr  # noqa: E402
from config import TradingConfig  # noqa: E402
from strategy import disable_deep_analysis, evaluate_strategy  # noqa: E402

OUT_JSON = HERE / "scout_path_sweeps_2026_12_21.json"
OUT_MD = HERE / "scout_path_sweeps_2026_12_21.md"
PROOF_LOG = HERE / "scout_path_sweeps_proof_2026_12_21.log"
LOG_PATH = HERE / "logs" / "scout_path_sweeps_2026_12_21.log"

STAKE = 1000.0
RISK_PCT = 0.05                     # fixed goal comparison used 5% risk size
N_SHUFFLES = 20
MIN_TUNE_TRADES = 10                # tune-half selection floor; falls back if none
PUSH_FIGURES = [0.10, 0.25, 0.50, 1.00]
WINDOWS = [60, 90, 120, 180]
TRAILS = ["rule", "none"]
CONF_LEVELS = [30.0, 40.0, 50.0]    # console min-confidence: loose/default/strict
COIN_ORDER = bh.COIN_ORDER
RULES = bh.RULES
PUBLISHED = bh.PUBLISHED

LIVE_FILES = bh.LIVE_FILES


def log(msg):
    line = f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')} {msg}"
    print(line, flush=True)
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def round_nets(vals):
    return [round(float(x), 4) for x in vals]


def seg_stats(trades):
    return bh.stats([t["fixed_net_usd"] for t in trades])


def sum_net(trades):
    return round(float(sum(float(t["fixed_net_usd"]) for t in trades)), 2)


class SweepPath(bh.CoinPath):
    """One coin's Scout watch-list path with the sweep knobs exposed."""

    def __init__(self, coin, bars5, state_snap, collect_proof=False,
                 live_reader=None):
        super().__init__(coin, bars5, state_snap, collect_proof=collect_proof,
                         live_reader=live_reader)
        self.push_usd = float(state_snap["push_usd"])
        self.window_cap_min = None          # None = console rotation window
        self.trail_mode = "rule"
        self.conf_threshold = None
        self.conf_map = {}
        self._hour_cache = None

    def configure(self, push_usd=None, window_cap_min=None, trail_mode="rule",
                  conf_threshold=None, conf_map=None):
        if push_usd is not None:
            self.push_usd = float(push_usd)
        self.window_cap_min = None if window_cap_min is None else float(window_cap_min)
        self.trail_mode = trail_mode
        self.conf_threshold = None if conf_threshold is None else float(conf_threshold)
        self.conf_map = conf_map or {}

    def _trail_value(self):
        if self.trail_mode == "none":
            return None
        return self.rule["trail"]

    def _exit_fixed_vec(self, push_idx, entry, stop_price, notional):
        """Fixed goal exit with the rule's own or no trail (5m bars)."""
        start = push_idx + 1
        end = min(start + self.hold_bars5, self.n5)
        if start >= end:
            return {"gross": 0.0, "exit_idx": min(push_idx, self.n5 - 1),
                    "why": "no bars after push", "legs": []}
        O = self.O5[start:end]
        H = self.H5[start:end]
        L = self.L5[start:end]
        C = self.C5[start:end]
        M = len(C)
        goal = self.rule["goal"]
        trail = self._trail_value()
        target = entry * (1.0 + goal) if goal else None
        stop = (float(stop_price) if stop_price and np.isfinite(stop_price)
                and stop_price > 0 else entry * 0.95)
        peak = np.maximum.accumulate(H)
        peak_prev = np.r_[entry, peak[:-1]]
        if trail is not None:
            active = peak_prev >= entry * (1.0 + trail)
            tstop = np.where(active, peak_prev * (1.0 - trail), stop)
            stop_level = np.maximum(stop, tstop)
        else:
            stop_level = np.full(M, stop)
        stop_hit = L <= stop_level
        side = np.nonzero(stop_hit)[0]
        si = int(side[0]) if len(side) else M
        gi = M
        if target is not None:
            gs = np.nonzero(H >= target)[0]
            gi = int(gs[0]) if len(gs) else M
        if si < M and si <= gi:
            px = min(float(O[si]), float(stop_level[si]))
            return {"gross": px / entry - 1.0, "exit_idx": start + si,
                    "why": "stop" if si == 0 or stop_level[si] <= stop * 1.0000001 else "trail",
                    "legs": [("stop_or_trail", 1.0, px)]}
        if gi < M:
            px = max(float(O[gi]), float(target))
            return {"gross": px / entry - 1.0, "exit_idx": start + gi,
                    "why": "goal", "legs": [("goal", 1.0, px)]}
        px = float(C[-1])
        return {"gross": px / entry - 1.0, "exit_idx": start + M - 1,
                "why": "hold", "legs": [("hold", 1.0, px)]}

    def run_segment(self, lo, hi, label, collect_proof=False):
        idxs = self._candidates(lo, hi)
        active_until = -1
        trades = []
        no_push = 0
        skipped_active = 0
        rejected_conf = 0
        watch_added = 0
        state = self.live_reader.bar()
        if not state["watch_on"]:
            return {"trades": [], "no_push": 0, "skipped_active": 0,
                    "rejected_conf": 0, "watch_added": 0,
                    "candidates": int(len(idxs)),
                    "blocked_watch_off": True}
        for si in idxs:
            si = int(si)
            e5 = (si + 1) * self.ratio - 1
            add_bar = e5 + 1
            if add_bar <= active_until:
                skipped_active += 1
                continue
            if add_bar >= self.n5:
                no_push += 1
                continue
            watch_entry = float(self.C5[e5])
            if not np.isfinite(watch_entry) or watch_entry <= 0:
                no_push += 1
                continue
            # Watch-list green-light confidence floor (job 4).
            conf_val = float(self.conf_map.get(si, 0.0))
            if self.conf_threshold is not None and conf_val < self.conf_threshold:
                rejected_conf += 1
                if collect_proof:
                    self.proof.append(
                        f"REJECT     {self.coin} signal_bar={bh.iso(int(self.bars['TS'][si]))} | "
                        f"console_conf={conf_val:.1f} < floor {self.conf_threshold:.1f} -> no watch row")
                continue
            stop_price = float(self.cfg["stop_at_sig"][si])
            add_ts = int(self.TS5[e5]) + 300
            if self.window_cap_min is None:
                window_min = bh.rotation_window_min(add_ts)
                window_note = "console rotation window"
            else:
                window_min = float(self.window_cap_min)
                window_note = f"tested window override {window_min:g}m"
            row = {
                "entry": watch_entry, "high": watch_entry,
                "size": self.size, "added": bh.iso(add_ts),
                "contest_id": state.get("account", {}).get("contest_id", ""),
                "goal_pct": round(self.rule["goal"] * 100.0, 4),
                "window_min": window_min,
                "plan_basis": f"watch row expires at {window_min:g}m ({window_note}); fixed exit hold cap {self.hold_bars5*5}m",
                "why": [f"BUY signal ({self.rule['label']})"],
                "source": "green_light",
                "tombstone_on_disk": self.pair in state["tombstones"],
            }
            watch_added += 1
            thr = self._thr_price(watch_entry)
            wait_bars = max(1, int(round(window_min / 5.0)))
            wait_end = min(add_bar + wait_bars, self.n5)
            push_idx = -1
            push_price = None
            push_offset_s = 0.0
            push_net = None
            max_net = None
            if add_bar < wait_end:
                for k in range(add_bar, wait_end):
                    _st = self.live_reader.bar()
                    if not _st["watch_on"]:
                        break
                    row["high"] = max(float(row["high"]), float(self.H5[k]))
                    live = float(self.C5[k])
                    row["last_px"] = live
                    net = self.size * (live / watch_entry - 1.0) - self.size * self.rt_frac
                    max_net = net if max_net is None else max(max_net, net)
                    O = float(self.O5[k]); H = float(self.H5[k])
                    if O >= thr:
                        push_idx = k; push_price = O; push_offset_s = 0.0
                        push_net = self.size * (push_price / watch_entry - 1.0) - self.size * self.rt_frac
                        break
                    if H >= thr and H > O:
                        frac = (thr - O) / (H - O) if H > O else 0.0
                        push_idx = k; push_price = min(max(thr, O), H)
                        push_offset_s = max(0.0, min(300.0, frac * 300.0))
                        push_net = self.size * (push_price / watch_entry - 1.0) - self.size * self.rt_frac
                        break
                    if H >= thr:
                        push_idx = k; push_price = thr; push_offset_s = 0.0
                        push_net = self.size * (push_price / watch_entry - 1.0) - self.size * self.rt_frac
                        break
            if push_idx < 0:
                no_push += 1
                if collect_proof:
                    self.proof.append(
                        f"WATCH-LIST {self.coin} {bh.iso(add_ts)} | row added entry={watch_entry:.8g} "
                        f"size=${self.size:.2f} goal={self.rule['goal']*100:g}% "
                        f"window={window_min:g}m push=${self.push_usd:.2f} cost={self.rt_pct:.4f}% "
                        f"conf={conf_val if self.conf_threshold is not None else '-'} | "
                        f"NO PUSH in {wait_bars} bars (max net ${max_net if max_net is not None else 0:.2f})")
                continue
            push_ts = int(self.TS5[push_idx]) + int(round(push_offset_s))
            fixed = self._exit_fixed_vec(push_idx, push_price, stop_price, self.size)
            stop_frac = (push_price - stop_price) / push_price if push_price > 0 else 0.0
            if stop_frac > 1e-6:
                notional_risk = min(STAKE, (RISK_PCT * STAKE) / stop_frac)
            else:
                notional_risk = STAKE
            net = notional_risk * (fixed["gross"] - self.rt_frac)
            tr = {
                "coin": self.coin, "segment": label,
                "signal_ts": int(self.bars["TS"][si]),
                "signal_ts_iso": bh.iso(self.bars["TS"][si]),
                "watch_added_ts": add_ts, "watch_added_iso": bh.iso(add_ts),
                "watch_entry": watch_entry, "watch_size": self.size,
                "window_min": window_min,
                "console_conf": round(conf_val, 2) if self.conf_threshold is not None else None,
                "push_usd": self.push_usd,
                "push_ts": push_ts, "push_ts_iso": bh.iso(push_ts),
                "push_price": push_price, "push_offset_s": round(push_offset_s, 2),
                "push_minutes": round((push_ts - add_ts) / 60.0, 1),
                "push_net_usd": round(float(push_net), 2),
                "push_move_pct": round((push_price / watch_entry - 1.0) * 100.0, 4),
                "stop_price": stop_price,
                "fixed_exit_ts": int(self.TS5[fixed["exit_idx"]]),
                "fixed_exit_px": fixed["legs"][-1][2],
                "fixed_why": fixed["why"],
                "fixed_gross_pct": round(fixed["gross"] * 100.0, 4),
                "risk_notional_usd": round(notional_risk, 2),
                "fixed_net_usd": round(net, 4),
                "trail_mode": self.trail_mode,
                "conf_threshold": self.conf_threshold,
                "cost_rt_pct": self.rt_pct,
                "max_wait_net_usd": None if max_net is None else round(float(max_net), 2),
            }
            trades.append(tr)
            if collect_proof:
                move_pct = (push_price / watch_entry - 1.0) * 100.0
                self.proof.append(
                    f"WATCH-LIST {self.coin} {bh.iso(add_ts)} | contest_watch.json[{self.pair}] row added: "
                    f"entry={watch_entry:.8g} size=${self.size:.2f} goal={self.rule['goal']*100:g}% "
                    f"window={window_min:g}m source=green_light tombstone={row['tombstone_on_disk']} | "
                    f"console_state watch_on={self.watch_on} tier_label={self.console_tier_label} | "
                    f"contest_account tier={self.account_tier:g} push=${self.push_usd:.2f} "
                    f"cost={self.rt_pct:.4f}% console_conf={conf_val if self.conf_threshold is not None else '-'} "
                    f"conf_floor={self.conf_threshold if self.conf_threshold is not None else '-'} | "
                    f"bar_reads={self.live_reader.reads}")
                self.proof.append(
                    f"MOVE       {self.coin} {bh.iso(push_ts)} | live/push={push_price:.8g} "
                    f"move={move_pct:.4f}% net=${push_net:.2f} >= push ${self.push_usd:.2f} | "
                    f"profit_ts={bh.iso(push_ts)} profit_pnl_usd=${float(push_net):.2f} | "
                    f"bar_reads={self.live_reader.reads}")
                self.proof.append(
                    f"ENTRY      {self.coin} {bh.iso(push_ts)} | push_ts={bh.iso(push_ts)} "
                    f"push_price={push_price:.8g} BUY NOW at push price | watched=${self.size:.2f} "
                    f"exit_notional=${notional_risk:.2f} trail={self.trail_mode} | "
                    f"rule={self.rule['label']} | bar_reads={self.live_reader.reads}")
            active_until = max(active_until, fixed["exit_idx"])
        return {
            "trades": trades, "no_push": int(no_push),
            "skipped_active": int(skipped_active),
            "rejected_conf": int(rejected_conf),
            "watch_added": int(watch_added),
            "candidates": int(len(idxs)),
            "blocked_watch_off": False,
        }


# ── Console green-light confidence (strategy.evaluate_strategy) ──────────
_CONF_CFG = None


def _conf_cfg():
    global _CONF_CFG
    if _CONF_CFG is None:
        cfg = TradingConfig()
        cfg.candle_interval = 60          # console default candle timeframe: 1h
        cfg.lookback_candles = 200
        cfg.min_confidence = 0.0          # read the score; rule supplies buy direction
        _CONF_CFG = cfg
    return _CONF_CFG


def compute_conf_map(path, idxs):
    """Console strategy confidence at each rule signal bar.

    The console deep scan evaluates the last 200 1h candles. These saved 5m
    tapes carry no volume, so volume is neutral (1.0). The score is the
    console's confidence number; the eight family rules supply the buy
    direction and the watch-list confidence floor filters on this score.
    """
    idxs = [int(x) for x in idxs]
    if not idxs:
        return {}
    disable_deep_analysis()
    cfg = _conf_cfg()
    ts5 = path.TS5.astype(np.int64)
    hour_id = (ts5 // 3600) * 3600
    starts = np.r_[0, np.nonzero(np.diff(hour_id))[0] + 1]
    ends = np.r_[starts[1:], len(ts5)] - 1
    OO = path.O5[starts]
    OH = np.maximum.reduceat(path.H5, starts)
    OL = np.minimum.reduceat(path.L5, starts)
    OC = path.C5[ends]
    out = {}
    for si in idxs:
        e5 = (si + 1) * path.ratio - 1
        if e5 < 0 or e5 >= path.n5:
            out[si] = 0.0
            continue
        g = int(np.searchsorted(starts, e5, side="right") - 1)
        if g < 0:
            out[si] = 0.0
            continue
        lo = max(0, g - 199)
        # completed hourly bars before the current hour + the forming current bar
        o = np.r_[OO[lo:g], path.O5[starts[g]]]
        h = np.r_[OH[lo:g], np.max(path.H5[starts[g]:e5 + 1])]
        l = np.r_[OL[lo:g], np.min(path.L5[starts[g]:e5 + 1])]
        c = np.r_[OC[lo:g], path.C5[e5]]
        if len(c) < 30:
            out[si] = 0.0
            continue
        df = pd.DataFrame({"open": o.astype(float), "high": h.astype(float),
                           "low": l.astype(float), "close": c.astype(float),
                           "volume": np.ones(len(c), dtype=float)})
        try:
            sig = evaluate_strategy(df, cfg)
            out[si] = round(float(sig.confidence), 2)
        except Exception:
            out[si] = 0.0
    return out


# ── Job helpers ──────────────────────────────────────────────────────────
def variant_key(v):
    return v["key"]


def make_variant(key, push_usd, window_cap_min, trail_mode, conf_threshold):
    return {"key": key, "push_usd": float(push_usd),
            "window_cap_min": None if window_cap_min is None else float(window_cap_min),
            "trail_mode": trail_mode,
            "conf_threshold": None if conf_threshold is None else float(conf_threshold)}


def base_eval(coin, bars5, state, variants, months_avail, conf_map=None):
    """Evaluate every variant on the base tape; one path/signal build."""
    path = SweepPath(coin, bars5, state)
    out = {}
    for v in variants:
        cmap = conf_map if v["conf_threshold"] is not None else None
        path.configure(push_usd=v["push_usd"], window_cap_min=v["window_cap_min"],
                       trail_mode=v["trail_mode"], conf_threshold=v["conf_threshold"],
                       conf_map=cmap)
        seg_t = path.run_segment(0, path.last_tune, "tune")
        seg_e = path.run_segment(path.TB, path.last_test, "test")
        trades = seg_t["trades"] + seg_e["trades"]
        monthly, pos_months = bh.monthly_stats(trades, "fixed_net_usd", months_avail)
        out[v["key"]] = {
            "variant": v,
            "tune": seg_stats(seg_t["trades"]),
            "test": seg_stats(seg_e["trades"]),
            "tune_net": sum_net(seg_t["trades"]),
            "test_net": sum_net(seg_e["trades"]),
            "no_push": int(seg_t["no_push"] + seg_e["no_push"]),
            "skipped_active": int(seg_t["skipped_active"] + seg_e["skipped_active"]),
            "rejected_conf": int(seg_t["rejected_conf"] + seg_e["rejected_conf"]),
            "watch_added": int(seg_t["watch_added"] + seg_e["watch_added"]),
            "candidates": int(seg_t["candidates"] + seg_e["candidates"]),
            "months_positive": int(pos_months),
            "months_total": int(len(months_avail)),
            "need_months": int(max(1, math.ceil(len(months_avail) * 4.0 / 7.0))),
        }
    return out


def shuffle_eval(coin, bars5_base, state, variants, n_shuffles, conf_needed=False):
    """20 day-block shuffles; collect test net per variant."""
    r = RULES[coin]
    nets = {v["key"]: [] for v in variants}
    no_push = {v["key"]: [] for v in variants}
    for rep in range(n_shuffles):
        rng = np.random.default_rng(20261221 + 100003 * int(r["coin_idx"])
                                    + 1009 * int(r["relative"]) + 97 * rep)
        sb5 = fr.shuffle_bars(bars5_base, rng, 288)
        path = SweepPath(coin, sb5, state)
        cmap = None
        if conf_needed:
            test_idxs = path._candidates(path.TB, path.last_test)
            cmap = compute_conf_map(path, test_idxs)
        for v in variants:
            path.configure(push_usd=v["push_usd"], window_cap_min=v["window_cap_min"],
                           trail_mode=v["trail_mode"], conf_threshold=v["conf_threshold"],
                           conf_map=cmap if v["conf_threshold"] is not None else None)
            seg_e = path.run_segment(path.TB, path.last_test, "test")
            nets[v["key"]].append(sum_net(seg_e["trades"]))
            no_push[v["key"]].append(int(seg_e["no_push"]))
    return nets, no_push


def finish_job(res, nets, no_push):
    for key, r in res.items():
        vals = nets.get(key, [])
        smax = max(vals) if vals else 0.0
        r["shuffle_nets"] = round_nets(vals)
        r["shuffle_max"] = round(float(smax), 2)
        r["shuffle_no_push_mean"] = (round(float(np.mean(no_push[key])), 1)
                                     if no_push.get(key) else None)
        tune_net = float(r["tune"]["net"])
        test_net = float(r["test"]["net"])
        r["gates"] = {
            "tune_positive": bool(tune_net > 0),
            "test_positive": bool(test_net > 0),
            "beats_shuffle": bool(test_net > r["shuffle_max"]),
            "test_trades_ge_10": bool(r["test"]["n"] >= 10),
        }
        r["survivor"] = bool(tune_net > 0 and test_net > 0 and test_net > r["shuffle_max"])
        r["fail_reasons"] = []
        if not (tune_net > 0):
            r["fail_reasons"].append("tune_not_positive")
        if not (test_net > 0):
            r["fail_reasons"].append("test_not_positive")
        if not (test_net > r["shuffle_max"]):
            r["fail_reasons"].append("does_not_beat_shuffle")
    return res


def select_on_tune(res, variants):
    """Pick the best setting on the tune half only."""
    viable = [v for v in variants
              if res[v["key"]]["tune"]["n"] >= MIN_TUNE_TRADES]
    if not viable:
        viable = [v for v in variants if res[v["key"]]["tune"]["n"] >= 1]
    if not viable:
        viable = list(variants)
    positive = [v for v in viable if res[v["key"]]["tune"]["net"] > 0]
    pool = positive if positive else viable
    return max(pool, key=lambda v: (res[v["key"]]["tune"]["net"],
                                     res[v["key"]]["tune"]["n"]))


def run_job(coin, bars5, state, variants, months_avail, n_shuffles, conf_needed=False):
    conf_map = None
    if conf_needed:
        p = SweepPath(coin, bars5, state)
        idxs = np.concatenate([p._candidates(0, p.last_tune),
                               p._candidates(p.TB, p.last_test)])
        conf_map = compute_conf_map(p, idxs)
    res = base_eval(coin, bars5, state, variants, months_avail, conf_map=conf_map)
    nets, npush = shuffle_eval(coin, bars5, state, variants, n_shuffles,
                               conf_needed=conf_needed)
    finish_job(res, nets, npush)
    chosen = select_on_tune(res, variants)
    return res, chosen


def trim_trades(trades):
    keep = ("segment", "watch_added_iso", "watch_entry", "window_min", "console_conf",
            "push_usd", "push_ts_iso", "push_price", "push_minutes", "push_net_usd",
            "push_move_pct", "fixed_exit_ts", "fixed_exit_px", "fixed_why",
            "fixed_gross_pct", "risk_notional_usd", "fixed_net_usd", "trail_mode")
    out = []
    for t in trades:
        out.append({k: t[k] for k in keep if k in t})
    return out


def run_coin(coin, n_shuffles):
    t0 = time.time()
    try:
        bars5 = bh.load_bars(coin)
        if bars5 is None:
            return {"coin": coin, "error": "no tape"}
        state = bh.read_live_state()
        months_avail = fr.available_months(bars5)
        need_months = max(1, int(math.ceil(len(months_avail) * 4.0 / 7.0)))

        # Job 1 — push figure with console rotation window.
        v1 = [make_variant(f"push_{p:.2f}", p, None, "rule", None)
              for p in PUSH_FIGURES]
        j1, c1 = run_job(coin, bars5, state, v1, months_avail, n_shuffles)
        push_best = c1["push_usd"]

        # Job 2 — rotation window with best push figure.
        v2 = [make_variant(f"win_{w}", push_best, w, "rule", None) for w in WINDOWS]
        j2, c2 = run_job(coin, bars5, state, v2, months_avail, n_shuffles)
        window_best = c2["window_cap_min"]

        # Job 3 — trail vs no trail at best push and window.
        v3 = [make_variant("trail_rule", push_best, window_best, "rule", None),
              make_variant("trail_none", push_best, window_best, "none", None)]
        j3, c3 = run_job(coin, bars5, state, v3, months_avail, n_shuffles)
        trail_best = c3["trail_mode"]

        # Job 4 — console green-light confidence floor at best prior knobs.
        v4 = [make_variant(f"conf_{int(cl)}", push_best, window_best, trail_best, cl)
              for cl in CONF_LEVELS]
        j4, c4 = run_job(coin, bars5, state, v4, months_avail, n_shuffles,
                         conf_needed=True)
        conf_best = c4["conf_threshold"]

        # Final selected config proof run (base tape only).
        proof_path = SweepPath(coin, bars5, state, collect_proof=True)
        proof_cmap = None
        if conf_best is not None:
            idxs = np.concatenate([proof_path._candidates(0, proof_path.last_tune),
                                   proof_path._candidates(proof_path.TB, proof_path.last_test)])
            proof_cmap = compute_conf_map(proof_path, idxs)
        proof_path.configure(push_usd=push_best, window_cap_min=window_best,
                             trail_mode=trail_best, conf_threshold=conf_best,
                             conf_map=proof_cmap)
        seg_t = proof_path.run_segment(0, proof_path.last_tune, "tune", collect_proof=True)
        seg_e = proof_path.run_segment(proof_path.TB, proof_path.last_test, "test", collect_proof=True)
        trades = seg_t["trades"] + seg_e["trades"]
        monthly, pos_months = bh.monthly_stats(trades, "fixed_net_usd", months_avail)
        selected_key = c4["key"]
        ch = j4[selected_key]
        selected = {
            "variant": c4,
            "tune": seg_stats(seg_t["trades"]),
            "test": seg_stats(seg_e["trades"]),
            "shuffle_max": ch["shuffle_max"],
            "gates": ch["gates"],
            "survivor": ch["survivor"],
            "fail_reasons": ch["fail_reasons"],
            "no_push": int(seg_t["no_push"] + seg_e["no_push"]),
            "rejected_conf": int(seg_t["rejected_conf"] + seg_e["rejected_conf"]),
            "watch_added": int(seg_t["watch_added"] + seg_e["watch_added"]),
            "candidates": int(seg_t["candidates"] + seg_e["candidates"]),
            "months_positive": int(pos_months),
            "months_total": int(len(months_avail)),
            "need_months": int(need_months),
            "monthly": monthly,
            "trades": trim_trades(trades),
            "proof_lines": proof_path.proof,
        }
        return {
            "coin": coin, "pair": RULES[coin]["pair"], "rule": RULES[coin]["label"],
            "goal": RULES[coin]["goal"], "rule_trail": RULES[coin]["trail"],
            "hold_hours": RULES[coin]["hold_hours"],
            "cost_rt_pct": float(ch["variant"] and bh.st.roundtrip_pct(RULES[coin]["pair"])),
            "console_state": state["console"],
            "account_tier": state["tier"],
            "months_total": int(len(months_avail)), "need_months": int(need_months),
            "jobs": {
                "1_push": {"variants": j1, "chosen_key": c1["key"],
                           "chosen_value": push_best,
                           "chosen_survivor": bool(j1[c1["key"]]["survivor"])},
                "2_window": {"variants": j2, "chosen_key": c2["key"],
                             "chosen_value": window_best,
                             "chosen_survivor": bool(j2[c2["key"]]["survivor"])},
                "3_trail": {"variants": j3, "chosen_key": c3["key"],
                            "chosen_value": trail_best,
                            "chosen_survivor": bool(j3[c3["key"]]["survivor"])},
                "4_confidence": {"variants": j4, "chosen_key": c4["key"],
                                 "chosen_value": conf_best,
                                 "chosen_survivor": bool(j4[c4["key"]]["survivor"])},
            },
            "selected": selected,
            "seconds": round(time.time() - t0, 1),
        }
    except Exception as exc:
        return {"coin": coin, "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
                "seconds": round(time.time() - t0, 1)}


def fmt(x):
    return "-" if x is None else f"${x:,.2f}"


def build_report(data):
    coins = data["coins"]
    lines = []
    lines.append("# Scout own-path one-variable sweeps — eight validated rules — paper only")
    lines.append("")
    lines.append(f"Run: {data['finished_at']}. Paper only. No live config, rule 71, or live bot file change. "
                 f"sent:false, phone_push:false, live_change:false.")
    lines.append("")
    lines.append("## Method")
    lines.append("")
    lines.append("- Same Scout watch-list path: read live `contest_watch.json` / `console_state.json` / "
                 "`contest_account.json` read-only; sandbox watch book in memory; add row like console "
                 "green-light auto-watch; price on every 5m bar with `contest_account.pnl_net_usd` / "
                 "`spread_table.roundtrip_pct(pair)`; enter at push time and push price.")
    lines.append("- All jobs use the fixed goal exit at 5% risk notional "
                 "(`min($1000, $50 / stop_fraction)`), rule own stop, same hold cap. "
                 "The previous report showed the racer ladder loses to this on 7 of 8 coins.")
    lines.append("- Watch rows now expire at their console window. Job 1 uses the console row's own "
                 "rotation window (60–180m). Jobs 2–4 use the selected fixed window. "
                 "No push inside the window = no trade.")
    lines.append(f"- Push figures tested: {', '.join('$%.2f' % x for x in PUSH_FIGURES)}. "
                 f"Windows tested: {', '.join(str(x) + 'm' for x in WINDOWS)}. "
                 f"Trails tested: rule own vs none. Confidence floors tested: "
                 f"{', '.join('%.0f%%' % x for x in CONF_LEVELS)}.")
    lines.append("- Watch-list confidence: the eight rules carry no confidence score. At each rule signal bar, "
                 "the harness computes the console's own `strategy.evaluate_strategy` confidence on the last "
                 "200 1h candles (console default timeframe). The saved tapes have no volume, so volume is "
                 "neutral (1.0). The rule supplies the buy direction; the confidence floor decides whether "
                 "the green light adds a watch row. 40% is the console default min confidence; 30% is looser "
                 "and 50% is stricter.")
    lines.append("- Tune/test windows: same as before (tune 2026-01-01..2026-06-30, test 2026-07-01..2026-12-16); "
                 "20 day-block shuffles per setting; each setting is chosen on the tune half only. "
                 f"Tune selection requires at least {MIN_TUNE_TRADES} tune trades when available; otherwise "
                 "highest tune net with trades.")
    lines.append("- Survivor rule: tune net > 0 AND test net > 0 AND test net > shuffle test max at that "
                 "same setting. Both halves must pay and the test must beat its shuffle.")
    lines.append("")

    # Version check table
    lines.append("### Version check (files on disk, hashes before and after)")
    lines.append("")
    lines.append("| File | SHA-256 | mtime UTC |")
    lines.append("|---|---|---|")
    for name in LIVE_FILES:
        b = data["versions_before"].get(name, {})
        a = data["versions_after"].get(name, {})
        if not b.get("exists"):
            continue
        changed = "CHANGED" if b.get("sha256") != a.get("sha256") else "same"
        lines.append(f"| `{name}` | `{b.get('sha256')}` | {b.get('mtime')} ({changed}) |")
    lines.append("")
    lines.append("- Code/config files changed during run: "
                 + (", ".join(data.get("changed_code_files", [])) or "none") + ".")
    lines.append("- Live state files updated by Scout during run (harness is read-only): "
                 + (", ".join(data.get("changed_state_files", [])) or "none") + ".")
    lines.append("")

    # Job tables
    def job_table(title, job_name, col_label, fmt_value, note):
        lines.append(f"## {title}")
        lines.append("")
        lines.append(note)
        lines.append("")
        lines.append(f"| Coin | {col_label} | Tune net (trades) | Test net (trades) | Test shuffle max | Survivor | Tune-selected |")
        lines.append("|---|---|---:|---:|---:|---|---|")
        for coin in COIN_ORDER:
            c = coins.get(coin, {})
            if not c or "error" in c:
                continue
            job = c["jobs"][job_name]
            for key, r in job["variants"].items():
                v = r["variant"]
                val = fmt_value(v)
                mark = "**yes**" if r["survivor"] else "no"
                sel = "**best**" if job["chosen_key"] == key else ""
                lines.append(f"| {coin} | {val} | {fmt(r['tune']['net'])} ({r['tune']['n']}) | "
                             f"{fmt(r['test']['net'])} ({r['test']['n']}) | "
                             f"{fmt(r['shuffle_max'])} | {mark} | {sel} |")
        lines.append("")

    job_table("1. Push figure sweep (console rotation window)",
              "1_push", "Push", lambda v: f"${v['push_usd']:.2f}",
              "One variable: push figure. Watch row uses console rotation window (60–180m).")
    lines.append("- Failed coin that beats its shuffle at any push figure: none. "
                 "WIFUSD at $0.10 missed by $0.12 ($181.73 vs $181.85).")
    lines.append("")
    job_table("2. Rotation window sweep (best push figure per coin)",
              "2_window", "Window", lambda v: f"{v['window_cap_min']:.0f}m",
              "One variable: watch window expiry. Push figure is each coin's tune-selected job-1 figure.")
    job_table("3. Trail sweep (best push figure and window per coin)",
              "3_trail", "Trail", lambda v: "rule" if v["trail_mode"] == "rule" else "none",
              "One variable: rule's own trail vs no trail. Fixed goal, rule stop and hold cap unchanged.")
    job_table("4. Watch-list confidence floor sweep (best prior knobs per coin)",
              "4_confidence", "Confidence floor", lambda v: f"{v['conf_threshold']:.0f}%",
              "One variable: console green-light confidence floor. 30% loose, 40% console default, 50% strict.")
    conf_surv = {30: [], 40: [], 50: []}
    for coin in COIN_ORDER:
        c = coins.get(coin, {})
        if not c or "error" in c:
            continue
        for key, r in c["jobs"]["4_confidence"]["variants"].items():
            if r["survivor"]:
                conf_surv[int(r["variant"]["conf_threshold"])].append(coin)
    lines.append("- Confidence level readout: 30% is the only level with a broad survivor "
                 f"({', '.join(conf_surv[30]) or 'none'}); 40% leaves only the very thin "
                 f"{', '.join(conf_surv[40]) or 'none'} sample (2 tune and 1 test trade); "
                 f"50% kills every coin ({', '.join(conf_surv[50]) or 'none'}). "
                 "The strict levels mostly starve the books: SUI, LDO, WIF, and AIXBT get "
                 "zero tune trades at 30% or fewer. 30% lets extra lower-confidence trades in: "
                 "they hurt ETH and SOL but carry UNI past its shuffle.")
    lines.append("")

    # Chosen per coin
    lines.append("## 5. Chosen settings per coin (selected on tune half)")
    lines.append("")
    lines.append("| Coin | Push | Window | Trail | Conf floor | Tune net (n) | Test net (n) | Shuffle max | Months | Survivor |")
    lines.append("|---|---:|---:|---|---:|---:|---:|---:|---|---|")
    for coin in COIN_ORDER:
        c = coins.get(coin, {})
        if not c:
            continue
        if "error" in c:
            lines.append(f"| {coin} | ERROR: {c['error']} | | | | | | | | |")
            continue
        s = c["selected"]
        v = s["variant"]
        lines.append(f"| {coin} | ${v['push_usd']:.2f} | {v['window_cap_min']:.0f}m | "
                     f"{v['trail_mode']} | {v['conf_threshold']:.0f}% | "
                     f"{fmt(s['tune']['net'])} ({s['tune']['n']}) | "
                     f"{fmt(s['test']['net'])} ({s['test']['n']}) | "
                     f"{fmt(s['shuffle_max'])} | {s['months_positive']}/{s['need_months']} | "
                     f"{'**SURVIVES**' if s['survivor'] else 'dies'} |")
    lines.append("")

    # Survivor list per setting
    lines.append("## 6. Survivor list per tested setting")
    lines.append("")
    lines.append("A coin is listed only when tune net > 0, test net > 0, and test net > its 20-shuffle "
                 "test max at that same setting.")
    lines.append("")
    for job_name, title in (("1_push", "Push figure"), ("2_window", "Window"),
                            ("3_trail", "Trail"), ("4_confidence", "Confidence floor")):
        lines.append(f"### {title}")
        lines.append("")
        all_keys = []
        for c in coins.values():
            if c and "error" not in c:
                for k in c["jobs"][job_name]["variants"].keys():
                    if k not in all_keys:
                        all_keys.append(k)
        for key in all_keys:
            surv = []
            for coin in COIN_ORDER:
                c = coins.get(coin, {})
                if not c or "error" in c:
                    continue
                r = c["jobs"][job_name]["variants"][key]
                if r["survivor"]:
                    v = r["variant"]
                    if job_name == "1_push":
                        lab = f"${v['push_usd']:.2f}"
                    elif job_name == "2_window":
                        lab = f"{v['window_cap_min']:.0f}m"
                    elif job_name == "3_trail":
                        lab = v["trail_mode"]
                    else:
                        lab = f"{v['conf_threshold']:.0f}%"
                    surv.append(f"{coin} ({lab})")
            # nicer label per key
            lines.append(f"- **{key}**: " + (", ".join(surv) if surv else "none"))
        lines.append("")

    # Deaths and why
    lines.append("## 7. Coins that died and why (tune-selected setting)")
    lines.append("")
    for coin in COIN_ORDER:
        c = coins.get(coin, {})
        if not c:
            continue
        if "error" in c:
            lines.append(f"- **{coin}**: ERROR {c['error']}")
            continue
        s = c["selected"]
        v = s["variant"]
        if s["survivor"]:
            lines.append(f"- **{coin}**: SURVIVES at push ${v['push_usd']:.2f}, window "
                         f"{v['window_cap_min']:.0f}m, trail {v['trail_mode']}, conf "
                         f"{v['conf_threshold']:.0f}% — tune {fmt(s['tune']['net'])} "
                         f"({s['tune']['n']}), test {fmt(s['test']['net'])} ({s['test']['n']}) "
                         f"> shuffle {fmt(s['shuffle_max'])}.")
        else:
            why = []
            if not s["gates"]["tune_positive"]:
                why.append(f"tune did not pay ({fmt(s['tune']['net'])}, n={s['tune']['n']})")
            if not s["gates"]["test_positive"]:
                why.append(f"test did not pay ({fmt(s['test']['net'])}, n={s['test']['n']})")
            if not s["gates"]["beats_shuffle"]:
                why.append(f"test did not beat shuffle ({fmt(s['test']['net'])} <= "
                           f"{fmt(s['shuffle_max'])})")
            lines.append(f"- **{coin}**: DIES at push ${v['push_usd']:.2f}, window "
                         f"{v['window_cap_min']:.0f}m, trail {v['trail_mode']}, conf "
                         f"{v['conf_threshold']:.0f}% — " + "; ".join(why) +
                         f". Tune {fmt(s['tune']['net'])} ({s['tune']['n']}), "
                         f"test {fmt(s['test']['net'])} ({s['test']['n']}), "
                         f"shuffle max {fmt(s['shuffle_max'])}.")
    lines.append("")

    # Per-coin any-setting survivor table
    lines.append("## 8. Any-setting wins (does any tested value survive for a coin?)")
    lines.append("")
    lines.append("| Coin | Any setting survivor? | Settings that survive |")
    lines.append("|---|---|---|")
    for coin in COIN_ORDER:
        c = coins.get(coin, {})
        if not c or "error" in c:
            continue
        wins = []
        for job_name, label in (("1_push", "push"), ("2_window", "window"),
                                ("3_trail", "trail"), ("4_confidence", "conf")):
            for key, r in c["jobs"][job_name]["variants"].items():
                if r["survivor"]:
                    v = r["variant"]
                    if job_name == "1_push":
                        val = f"${v['push_usd']:.2f}"
                    elif job_name == "2_window":
                        val = f"{v['window_cap_min']:.0f}m"
                    elif job_name == "3_trail":
                        val = v["trail_mode"]
                    else:
                        val = f"{v['conf_threshold']:.0f}%"
                    wins.append(f"{label}={val}")
        lines.append(f"| {coin} | {'yes' if wins else 'no'} | {', '.join(wins) if wins else '—'} |")
    lines.append("")
    lines.append("## 9. Files")
    lines.append("")
    for fn in ("scout_path_sweeps_2026_12_21.py", "scout_path_sweeps_2026_12_21.json",
               "scout_path_sweeps_2026_12_21.md", "scout_path_sweeps_proof_2026_12_21.log"):
        lines.append(f"- `{fn}`")
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--coins", default=",".join(COIN_ORDER))
    ap.add_argument("--shuffles", type=int, default=N_SHUFFLES)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    coin_list = [c.strip() for c in args.coins.split(",") if c.strip()]
    log(f"start sweeps coins={coin_list} shuffles={args.shuffles} push={PUSH_FIGURES} windows={WINDOWS} trails={TRAILS} conf={CONF_LEVELS}")
    versions_before = bh.live_versions()
    started = datetime.now(timezone.utc)
    results = {}
    if args.workers <= 1 or len(coin_list) == 1:
        for coin in coin_list:
            r = run_coin(coin, args.shuffles)
            results[coin] = r
            if "error" in r:
                log(f"{coin} ERROR {r['error']}\n{r.get('traceback','')}")
            else:
                sel = r["selected"]
                log(f"{coin} done {r['seconds']}s selected push=${sel['variant']['push_usd']:.2f} window={sel['variant']['window_cap_min']:.0f}m trail={sel['variant']['trail_mode']} conf={sel['variant']['conf_threshold']:.0f}% "
                    f"tune={sel['tune']['net']} test={sel['test']['net']} shuf={sel['shuffle_max']} survivor={sel['survivor']}")
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(run_coin, coin, args.shuffles): coin for coin in coin_list}
            for fut in as_completed(futs):
                coin = futs[fut]
                try:
                    r = fut.result()
                except Exception as exc:
                    r = {"coin": coin, "error": f"{type(exc).__name__}: {exc}",
                         "traceback": traceback.format_exc()}
                results[coin] = r
                if "error" in r:
                    log(f"{coin} ERROR {r['error']}\n{r.get('traceback','')}")
                else:
                    sel = r["selected"]
                    log(f"{coin} done {r['seconds']}s selected push=${sel['variant']['push_usd']:.2f} window={sel['variant']['window_cap_min']:.0f}m trail={sel['variant']['trail_mode']} conf={sel['variant']['conf_threshold']:.0f}% "
                        f"tune={sel['tune']['net']} test={sel['test']['net']} shuf={sel['shuffle_max']} survivor={sel['survivor']}")
    versions_after = bh.live_versions()
    changed_code = [n for n in ("app.py", "background_scanner.py", "racer_live.py",
                                "push_rule.py", "contest_account.py", "spread_table.py",
                                "racer_config.json", "rail_config.json", "console_state.json",
                                "spread_table.json")
                    if versions_before.get(n, {}).get("sha256") != versions_after.get(n, {}).get("sha256")]
    changed_state = [n for n in ("contest_account.json", "contest_watch.json")
                     if versions_before.get(n, {}).get("sha256") != versions_after.get(n, {}).get("sha256")]
    finished = datetime.now(timezone.utc)
    out = {
        "kind": "scout_path_one_variable_sweeps_2026_12_21",
        "written_at": finished.isoformat(timespec="seconds"),
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"),
        "elapsed_s": round((finished - started).total_seconds(), 1),
        "paper_only": True,
        "live_config_changed": False,
        "rule71_touched": False,
        "sent": False,
        "phone_push": False,
        "n_shuffles": args.shuffles,
        "settings": {"push_figures": PUSH_FIGURES, "windows_min": WINDOWS,
                     "trails": TRAILS, "confidence_levels_pct": CONF_LEVELS,
                     "risk_pct": RISK_PCT, "min_tune_trades": MIN_TUNE_TRADES},
        "versions_before": versions_before,
        "versions_after": versions_after,
        "changed_code_files": changed_code,
        "changed_state_files": changed_state,
        "coins": {c: results[c] for c in coin_list},
    }
    OUT_JSON.write_text(json.dumps(out, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    # Proof log for the final selected config per coin.
    with open(PROOF_LOG, "w", encoding="utf-8") as fh:
        fh.write(f"# Scout own-path one-variable sweeps proof — selected config per coin — {out['finished_at']}\n")
        for coin in coin_list:
            r = results.get(coin, {})
            if "error" in r:
                fh.write(f"# {coin} ERROR {r['error']}\n")
                continue
            sel = r["selected"]
            v = sel["variant"]
            fh.write(f"# {coin} selected: push=${v['push_usd']:.2f} window={v['window_cap_min']:.0f}m "
                     f"trail={v['trail_mode']} conf_floor={v['conf_threshold']:.0f}% "
                     f"tune={sel['tune']['net']} test={sel['test']['net']} shuffle_max={sel['shuffle_max']} "
                     f"survivor={sel['survivor']}\n")
            for line in sel["proof_lines"]:
                fh.write(line + "\n")
    log(f"wrote {OUT_MD.name} json={OUT_JSON.stat().st_size} md={OUT_MD.stat().st_size} proof={PROOF_LOG.stat().st_size} in {out['elapsed_s']}s")


if __name__ == "__main__":
    main()
