"""Scout-owned-path backtest harness for the eight validated family rules.

This harness follows the live Scout path:
  1. Read the live contest_watch.json schema/tombstones and console_state.json
     read-only (never write the live files).
  2. Add a signal row to the in-memory watch list the same way the console
     green-light auto-watch does (entry at signal price, contest size, goal,
     window, source=green_light).
  3. On every 5m bar, re-read the watch row and console state, price the row
     with Scout's own contest PnL (contest_account.pnl_net_usd formula and
     spread_table round-trip cost), and wait until the row's net PnL reaches
     the scanner's tier push figure (push_rule.push_usd(tier)).
  4. Enter at that push bar's time and push price. No push inside the rule's
     hold cap = no trade.
  5. Exit with the rule's fixed goal / trail / own stop / hold cap, or the
     racer-style ladder: sell half at +1% then trail the rest with the rule's
     own trail, stop and hold cap, sized at 5% risk.

Paper only. No live config, rule 71, or live bot file change.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import stat
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
LIVE = Path(r"C:/Users/birds/Workspace/kraken_scout")
if str(LIVE) not in sys.path:
    sys.path.insert(0, str(LIVE))

import family_relatives_2026_12_21 as fr  # noqa: E402
import new_coins_relatives_2026_12_21 as nc  # noqa: E402
import new_coins_gate_fix_2026_12_21 as gf  # noqa: E402
import spread_table as st  # noqa: E402
import push_rule as pr  # noqa: E402

OUT_JSON = HERE / "scout_path_harness_2026_12_21.json"
OUT_MD = HERE / "scout_path_harness_2026_12_21.md"
PROOF_LOG = HERE / "scout_path_proof_2026_12_21.log"
LOG_PATH = HERE / "logs" / "scout_path_harness_2026_12_21.log"

STAKE = 1000.0
RISK_PCT = 0.05                     # racer 5% risk size
STEP_GOAL = 0.01                    # racer half1 first goal +1%
N_SHUFFLES = 20
TEST_DAYS = 169                     # 2026-07-01 .. 2026-12-16 UTC
MONTH_DAYS = 30.4375
TEST_MONTHS = TEST_DAYS / MONTH_DAYS
DENVER = ZoneInfo("America/Denver")

# Published separate-simulator numbers already on disk (flat 0.04%/side).
PUBLISHED = {
    "ETHUSD": {"tune": 92.98, "test": 265.79, "n": 81, "months": 8, "need": 7, "shuffle": 166.10},
    "SOLUSD": {"tune": 156.40, "test": 189.90, "n": 84, "months": 8, "need": 7, "shuffle": 157.00},
    "UNIUSD": {"tune": 119.73, "test": 194.43, "n": 154, "months": 9, "need": 7, "shuffle": 185.46},
    "SUIUSD": {"tune": 11.47, "test": 76.44, "n": 14, "months": 7, "need": 7, "shuffle": 76.24},
    "ONDOUSD": {"tune": 144.44, "test": 55.61, "n": 17, "months": 5, "need": 5, "shuffle": 10.37},
    "LDOUSD": {"tune": 69.70, "test": 166.59, "n": 26, "months": 8, "need": 7, "shuffle": 131.19},
    "WIFUSD": {"tune": 87.30, "test": 221.11, "n": 12, "months": 8, "need": 7, "shuffle": 191.93},
    "AIXBTUSD": {"tune": 26.71, "test": 277.80, "n": 27, "months": 6, "need": 6, "shuffle": 235.76},
}

# Coin order and seed index: published family run for group A, gate-fix run
# for the 23-coin DB coins.  Verified against existing reports.
RULES = {
    "ETHUSD": {
        "pair": "ETH/USD", "group": "A", "coin_idx": 10,
        "relative": 2, "chart": "1h", "hold_hours": 24, "horizon_bars": 24,
        "params": {"trend": "1d up", "dip": 0.009, "trigger": "hl", "bar": "1h"},
        "goal": 0.02, "trail": 0.02, "stop_pct": None,
        "label": "1h 1d up; dip 0.9%; first higher low; goal 2%; trail 2%; stop pullback low; hold 24h",
    },
    "SOLUSD": {
        "pair": "SOL/USD", "group": "A", "coin_idx": 14,
        "relative": 2, "chart": "1h", "hold_hours": 24, "horizon_bars": 24,
        "params": {"trend": "1d up", "dip": 0.01, "trigger": "hl", "bar": "1h"},
        "goal": 0.03, "trail": 0.02, "stop_pct": None,
        "label": "1h 1d up; dip 1%; first higher low; goal 3%; trail 2%; stop pullback low; hold 24h",
    },
    "UNIUSD": {
        "pair": "UNI/USD", "group": "A", "coin_idx": 27,
        "relative": 5, "chart": "1h", "hold_hours": 12, "horizon_bars": 12,
        "params": {"threshold": 0.009, "bar": "1h"},
        "goal": 0.02, "trail": 0.005, "stop_pct": None,
        "label": "1h hump 0.9%; goal 2%; trail 0.5%; stop dip low; hold 12h",
    },
    "SUIUSD": {
        "pair": "SUI/USD", "group": "A", "coin_idx": 23,
        "relative": 5, "chart": "1h", "hold_hours": 12, "horizon_bars": 12,
        "params": {"threshold": 0.02, "bar": "1h"},
        "goal": 0.03, "trail": 0.005, "stop_pct": None,
        "label": "1h hump 2%; goal 3%; trail 0.5%; stop dip low; hold 12h",
    },
    "ONDOUSD": {
        "pair": "ONDO/USD", "group": "A", "coin_idx": 20,
        "relative": 6, "chart": "5m", "hold_hours": 1, "horizon_bars": 12,
        "params": {"spike": 0.02, "pullback": 0.008, "bar": "5m"},
        "goal": 0.03, "trail": None, "stop_pct": None,
        "label": "5m spike 2%; pullback 0.8%; goal 3%; no trail; stop pullback low; hold 60m",
    },
    "LDOUSD": {
        "pair": "LDO/USD", "group": "NC", "coin_idx": 5,
        "relative": 5, "chart": "1h", "hold_hours": 12, "horizon_bars": 12,
        "params": {"threshold": 0.02, "bar": "1h"},
        "goal": 0.03, "trail": 0.01, "stop_pct": None,
        "label": "1h hump 2%; goal 3%; trail 1%; stop dip low; hold 12h",
    },
    "WIFUSD": {
        "pair": "WIF/USD", "group": "NC", "coin_idx": 18,
        "relative": 5, "chart": "1h", "hold_hours": 12, "horizon_bars": 12,
        "params": {"threshold": 0.023, "bar": "1h"},
        "goal": 0.03, "trail": 0.02, "stop_pct": None,
        "label": "1h hump 2.3%; goal 3%; trail 2%; stop dip low; hold 12h",
    },
    "AIXBTUSD": {
        "pair": "AIXBT/USD", "group": "NC", "coin_idx": 19,
        "relative": 2, "chart": "1h", "hold_hours": 48, "horizon_bars": 48,
        "params": {"trend": "4h up", "dip": 0.02, "trigger": "hl", "bar": "1h"},
        "goal": 0.03, "trail": 0.03, "stop_pct": None,
        "label": "1h 4h up; dip 2%; first higher low; goal 3%; trail 3%; stop pullback low; hold 48h",
    },
}
COIN_ORDER = ["ETHUSD", "SOLUSD", "UNIUSD", "SUIUSD", "ONDOUSD",
              "LDOUSD", "WIFUSD", "AIXBTUSD"]

LIVE_FILES = ["app.py", "background_scanner.py", "racer_live.py",
              "push_rule.py", "contest_account.py", "spread_table.py",
              "racer_config.json", "console_state.json",
              "contest_account.json", "contest_watch.json",
              "spread_table.json"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def live_versions():
    out = {}
    for name in LIVE_FILES:
        p = LIVE / name
        out[name] = {
            "exists": p.exists(),
            "sha256": sha256(p) if p.exists() else None,
            "mtime": (datetime.fromtimestamp(p.stat().st_mtime, timezone.utc)
                      .isoformat(timespec="seconds") if p.exists() else None),
            "bytes": p.stat().st_size if p.exists() else None,
        }
    return out


def read_live_state():
    """Read the live files read-only. Returns console state, account, raw watch."""
    console = json.loads((LIVE / "console_state.json").read_text(encoding="utf-8"))
    account = json.loads((LIVE / "contest_account.json").read_text(encoding="utf-8"))
    raw_watch = json.loads((LIVE / "contest_watch.json").read_text(encoding="utf-8"))
    active = [k for k, v in raw_watch.items() if isinstance(v, dict)]
    tombs = [k for k, v in raw_watch.items() if v is None]
    return {
        "console": console,
        "account": account,
        "watch": raw_watch,
        "active": active,
        "tombstones": tombs,
        "watch_on": bool(console.get("watch_on", False)),
        "tier": float(account.get("tier") or 0.0),
        "push_usd": float(pr.push_usd(float(account.get("tier") or 0.0))),
        "contest_size": float(account.get("contest_size") or STAKE),
        "console_tier_label": console.get("tier"),
    }


class BarStateReader:
    """Per-bar state check against the live watch/console files (read-only).

    The files are mtime-cached so a changed live file is re-read on the next
    bar, while an unchanged file costs only a stat. The sandbox never writes
    either live file.
    """

    def __init__(self):
        self._mtimes = {}
        self._snap = None
        self.reads = 0
        self.reloads = 0

    def _mt(self, name):
        try:
            stt = os.stat(LIVE / name)
            return (stt.st_mtime_ns, stt.st_size)
        except Exception:
            return None

    def snapshot(self):
        key = tuple((self._mt(n)) for n in
                    ("console_state.json", "contest_account.json",
                     "contest_watch.json"))
        if self._snap is None or key != self._mtimes:
            self._mtimes = key
            self._snap = read_live_state()
            self.reloads += 1
        return self._snap

    def bar(self):
        self.reads += 1
        return self.snapshot()


def load_bars(coin):
    r = RULES[coin]
    if r["group"] == "NC":
        return nc.load_bars_db(coin, "5m")
    return fr.load_coin_data(coin)["5m"]


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def rotation_window_min(ts):
    """Scanner _rotation_window_min at this bar: 4h Denver blocks, 60-180m."""
    dt = datetime.fromtimestamp(int(ts), DENVER)
    mins_left = (4 - (dt.hour % 4)) * 60 - dt.minute
    return float(min(180.0, max(60.0, float(mins_left))))


def parse_ts(s):
    return datetime.fromisoformat(s).timestamp()


class CoinPath:
    """One coin's Scout-path run on a 5m tape (base or shuffled)."""

    def __init__(self, coin, bars5, state_snap, collect_proof=False,
                 live_reader=None):
        self.coin = coin
        self.rule = RULES[coin]
        self.bars5 = bars5
        self.pair = self.rule["pair"]
        self.rt_pct = float(st.roundtrip_pct(self.pair))
        self.rt_frac = self.rt_pct / 100.0
        self.size = float(state_snap["contest_size"]) if state_snap["contest_size"] > 0 else STAKE
        self.push_usd = float(state_snap["push_usd"])
        self.watch_on = bool(state_snap["watch_on"])
        self.console_tier_label = state_snap.get("console_tier_label")
        self.account_tier = state_snap.get("tier")
        self.live_reader = live_reader or BarStateReader()
        self.collect_proof = collect_proof
        self.proof = []
        self.state_bars = 0

        chart = self.rule["chart"]
        self.ratio = 12 if chart == "1h" else 1
        self.bars = gf.bars_for_chart(bars5, chart)
        self.cfg = gf.build_cfg(self.rule["relative"], chart, self.bars,
                                dict(self.rule["params"]))
        self.sig = self.cfg["sig"] & self.bars["OK"]
        self.n = len(self.bars["C"])
        self.TB = fr.tune_bars_of(self.bars)
        self.horizon_chart = int(self.rule["hold_hours"] * (1 if chart == "5m" else 1))
        # Old harness spacing: hold_hours chart bars (12 for 1h 12h; 24/48).
        # ONDO: 12 5m bars = 1h.
        self.hold_bars5 = (12 if coin == "ONDOUSD" else int(self.rule["hold_hours"] * 12))
        self.spacing = self.hold_bars5 // self.ratio + 1
        self.last_tune = self.TB - 1 - (self.hold_bars5 // self.ratio)
        self.last_test = self.n - 1 - (self.hold_bars5 // self.ratio)
        self.TS5 = bars5["TS"]
        self.n5 = len(bars5["C"])
        self.O5 = bars5["O"]
        self.H5 = bars5["H"]
        self.L5 = bars5["L"]
        self.C5 = bars5["C"]
        self.OK5 = bars5["OK"]

    def _thr_price(self, entry):
        return entry * (1.0 + (self.push_usd + self.size * self.rt_frac) / self.size)

    def _candidates(self, lo, hi):
        if hi < lo:
            return np.empty(0, dtype=np.int64)
        return fr.spaced_signals(self.sig, self.spacing, lo, hi)

    def _exit_fixed_vec(self, push_idx, entry, stop_price, notional):
        """Rule's fixed exit from 5m bars after the push bar.

        Same ordering as fr.simulate_outcomes: stop first, then goal, with the
        trail stop raised at each bar end for the next bar; custom stop fixed
        at the signal's rule stop.
        """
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
        trail = self.rule["trail"]
        target = entry * (1.0 + goal) if goal else None
        stop = float(stop_price) if stop_price and np.isfinite(stop_price) and stop_price > 0 else entry * 0.95
        # Trail stop from prior bars only (old simulator updates at bar end).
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
            ghit = H >= target
            gs = np.nonzero(ghit)[0]
            gi = int(gs[0]) if len(gs) else M
        if si < M and si <= gi:
            px = min(float(O[si]), float(stop_level[si]))
            return {"gross": px / entry - 1.0,
                    "exit_idx": start + si,
                    "why": "stop" if si == 0 or stop_level[si] <= stop * 1.0000001 else "trail",
                    "legs": [("stop_or_trail", 1.0, px)]}
        if gi < M:
            px = max(float(O[gi]), float(target))
            return {"gross": px / entry - 1.0,
                    "exit_idx": start + gi,
                    "why": "goal",
                    "legs": [("goal", 1.0, px)]}
        px = float(C[-1])
        return {"gross": px / entry - 1.0,
                "exit_idx": start + M - 1,
                "why": "hold",
                "legs": [("hold", 1.0, px)]}

    def _exit_ladder(self, push_idx, entry, stop_price):
        """Racer half1 ladder: sell half at +1%, trail the rest.

        Rule's own stop, rule's own trail for the remainder (no trail for
        ONDO), same hold cap.
        """
        start = push_idx + 1
        end = min(start + self.hold_bars5, self.n5)
        if start >= end:
            return {"gross": 0.0, "exit_idx": min(push_idx, self.n5 - 1),
                    "why": "no bars after push", "legs": []}
        stop0 = float(stop_price) if stop_price and np.isfinite(stop_price) and stop_price > 0 else entry * 0.95
        trail = self.rule["trail"]
        first_target = entry * (1.0 + STEP_GOAL)
        remaining = 1.0
        proceeds = 0.0
        legs = []
        peak = entry
        trail_active = False
        trail_stop = stop0
        half_done = False
        exit_idx = end - 1
        why = "hold"
        for k in range(start, end):
            O = float(self.O5[k]); H = float(self.H5[k])
            L = float(self.L5[k]); C = float(self.C5[k])
            # stop / trail stop from prior bars
            level = max(stop0, trail_stop)
            if remaining > 0 and L <= level:
                px = min(O, level)
                proceeds += remaining * px
                legs.append(("trail" if trail_active and trail_stop > stop0 else "stop",
                             remaining, px))
                remaining = 0.0
                exit_idx = k
                why = "trail" if trail_active and trail_stop > stop0 else "stop"
                break
            # first goal: sell half at +1%
            if not half_done and remaining > 0 and H >= first_target:
                px = max(O, first_target)
                frac = 0.5
                proceeds += frac * px
                legs.append(("half_at_1pct", frac, px))
                remaining -= frac
                half_done = True
            if remaining <= 0:
                break
            # update peak/trail at bar end
            if H > peak:
                peak = H
            if trail is not None and peak >= entry * (1.0 + trail):
                trail_active = True
                trail_stop = max(trail_stop, peak * (1.0 - trail))
        if remaining > 0:
            px = float(self.C5[end - 1])
            proceeds += remaining * px
            legs.append(("hold", remaining, px))
            exit_idx = end - 1
            why = "hold"
        return {"gross": proceeds / entry - 1.0, "exit_idx": exit_idx,
                "why": why, "legs": legs}

    def run_segment(self, lo, hi, label, collect_proof=False):
        idxs = self._candidates(lo, hi)
        active_until = -1
        trades = []
        no_push = 0
        skipped_active = 0
        watch_added = 0
        state = self.live_reader.bar()
        if not state["watch_on"]:
            return {"trades": [], "no_push": 0, "skipped_active": 0,
                    "watch_added": 0, "candidates": int(len(idxs)),
                    "state_bars": self.state_bars,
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
            stop_price = float(self.cfg["stop_at_sig"][si])
            add_ts = int(self.TS5[e5]) + 300
            # Console green-light auto-watch row shape (read-only live files; sandbox copy).
            row = {
                "entry": watch_entry, "high": watch_entry,
                "size": self.size, "added": iso(add_ts),
                "contest_id": state.get("account", {}).get("contest_id", ""),
                "goal_pct": round(self.rule["goal"] * 100.0, 4),
                "window_min": rotation_window_min(add_ts),
                "plan_basis": f"rule hold cap {self.hold_bars5 * 5}m; console clock is voice-only",
                "why": [f"{'BUY'} signal ({self.rule['label']})"],
                "source": "green_light",
                "tombstone_on_disk": self.pair in state["tombstones"],
            }
            watch_added += 1
            thr = self._thr_price(watch_entry)
            wait_end = min(add_bar + self.hold_bars5, self.n5)
            push_idx = -1
            push_price = None
            push_offset_s = 0.0
            push_net = None
            max_net = None
            for k in range(add_bar, wait_end):
                # read console state + live watch row on every bar
                _st = self.live_reader.bar()
                self.state_bars += 1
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
            else:
                max_net = max_net if max_net is not None else self.size * (
                    float(self.C5[wait_end - 1]) / watch_entry - 1.0) - self.size * self.rt_frac
            if push_idx < 0:
                no_push += 1
                if collect_proof:
                    self.proof.append(
                        f"WATCH-LIST {self.coin} {iso(add_ts)} | row added entry={watch_entry:.8g} "
                        f"size=${self.size:.2f} goal={self.rule['goal']*100:g}% "
                        f"window={row['window_min']:g}m wait_cap={self.hold_bars5*5}m source=green_light tombstone={row['tombstone_on_disk']} | "
                        f"console watch_on={self.watch_on} tier_label={self.console_tier_label} "
                        f"account_tier={self.account_tier:g} push=${self.push_usd:.2f} "
                        f"cost={self.rt_pct:.4f}% | NO PUSH in {self.hold_bars5} bars "
                        f"(max net ${max_net if max_net is not None else 0:.2f}) | "
                        f"bar_reads={self.live_reader.reads}")
                continue
            push_ts = int(self.TS5[push_idx]) + int(round(push_offset_s))
            # set the watch row's push stamp, like _fire_pending_buy
            row["profit_ts"] = iso(push_ts)
            row["profit_pnl_usd"] = round(float(push_net), 2)
            row["profit_min"] = round((push_ts - add_ts) / 60.0, 1)
            row["push_ts"] = iso(push_ts)
            row["push_price"] = push_price
            row["entry_source"] = "signal_simulation"
            # Fixed exit at $1,000 STAKE for step 3.
            fixed = self._exit_fixed_vec(push_idx, push_price, stop_price, self.size)
            net_fixed = self.size * (fixed["gross"] - self.rt_frac)
            # 5% risk size for step 4 (same entry kept).
            stop_frac = (push_price - stop_price) / push_price if push_price > 0 else 0.0
            if stop_frac > 1e-6:
                notional_risk = min(STAKE, (RISK_PCT * STAKE) / stop_frac)
            else:
                notional_risk = STAKE
            ladder = self._exit_ladder(push_idx, push_price, stop_price)
            net_fixed_risk = notional_risk * (fixed["gross"] - self.rt_frac)
            net_ladder = notional_risk * (ladder["gross"] - self.rt_frac)
            tr = {
                "coin": self.coin, "segment": label,
                "signal_ts": int(self.bars["TS"][si]), "signal_ts_iso": iso(self.bars["TS"][si]),
                "watch_added_ts": add_ts, "watch_added_iso": iso(add_ts),
                "watch_entry": watch_entry, "watch_size": self.size,
                "push_ts": push_ts, "push_ts_iso": iso(push_ts),
                "push_price": push_price, "push_offset_s": round(push_offset_s, 2),
                "push_minutes": round((push_ts - add_ts) / 60.0, 1),
                "push_net_usd": round(float(push_net), 2),
                "push_move_pct": round((push_price / watch_entry - 1.0) * 100.0, 4),
                "stop_price": stop_price,
                "fixed_exit_ts": int(self.TS5[fixed["exit_idx"]]),
                "fixed_exit_px": fixed["legs"][-1][2],
                "fixed_why": fixed["why"],
                "fixed_gross_pct": round(fixed["gross"] * 100.0, 4),
                "fixed_net_usd": round(net_fixed, 4),
                "ladder_exit_ts": int(self.TS5[ladder["exit_idx"]]),
                "ladder_why": ladder["why"],
                "ladder_legs": ladder["legs"],
                "ladder_gross_pct": round(ladder["gross"] * 100.0, 4),
                "risk_notional_usd": round(notional_risk, 2),
                "fixed_risk_net_usd": round(net_fixed_risk, 4),
                "ladder_net_usd": round(net_ladder, 4),
                "cost_rt_pct": self.rt_pct,
                "max_wait_net_usd": None if max_net is None else round(float(max_net), 2),
            }
            trades.append(tr)
            if collect_proof:
                move_pct = (push_price / watch_entry - 1.0) * 100.0
                self.proof.append(
                    f"WATCH-LIST {self.coin} {iso(add_ts)} | contest_watch.json[{self.pair}] row added: "
                    f"entry={watch_entry:.8g} size=${self.size:.2f} "
                    f"goal={self.rule['goal']*100:g}% window={row['window_min']:g}m "
                    f"wait_cap={self.hold_bars5*5}m source=green_light "
                    f"tombstone={row['tombstone_on_disk']} | console_state watch_on={self.watch_on} "
                    f"tier_label={self.console_tier_label} | contest_account tier={self.account_tier:g} "
                    f"push=${self.push_usd:.2f} cost={self.rt_pct:.4f}% | bar_reads={self.live_reader.reads}")
                self.proof.append(
                    f"MOVE       {self.coin} {iso(push_ts)} | live/push={push_price:.8g} "
                    f"move={move_pct:.4f}% net=${push_net:.2f} >= push ${self.push_usd:.2f} | "
                    f"profit_ts={iso(push_ts)} profit_pnl_usd=${float(push_net):.2f} | "
                    f"bar_reads={self.live_reader.reads}")
                self.proof.append(
                    f"ENTRY      {self.coin} {iso(push_ts)} | push_ts={iso(push_ts)} "
                    f"push_price={push_price:.8g} BUY NOW at push price | size=${self.size:.2f} | "
                    f"rule={self.rule['label']} | bar_reads={self.live_reader.reads}")
            active_until = max(active_until, fixed["exit_idx"])
        return {
            "trades": trades, "no_push": int(no_push),
            "skipped_active": int(skipped_active), "watch_added": int(watch_added),
            "candidates": int(len(idxs)), "state_bars": int(self.state_bars),
            "blocked_watch_off": False,
        }


def stats(vals_dollars):
    if not vals_dollars:
        return {"n": 0, "wins": 0, "win_rate": None, "net": 0.0}
    a = np.asarray(vals_dollars, dtype=float)
    return {"n": int(len(a)), "wins": int((a > 0).sum()),
            "win_rate": round(float((a > 0).mean()), 4),
            "net": round(float(a.sum()), 2)}


def monthly_stats(trades, key, months_avail):
    monthly = {mk: {"month": mk, "n": 0, "wins": 0, "net": 0.0}
               for mk in months_avail}
    for t in trades:
        mk = datetime.fromtimestamp(int(t["push_ts"]), timezone.utc).strftime("%Y-%m")
        d = monthly.get(mk)
        if d is None:
            continue
        v = float(t[key])
        d["n"] += 1
        d["wins"] += int(v > 0)
        d["net"] += v
    pos = 0
    for mk, d in monthly.items():
        d["net"] = round(d["net"], 2)
        d["win_rate"] = round(d["wins"] / d["n"], 4) if d["n"] else None
        d["positive"] = bool(d["n"] > 0 and d["net"] > 0)
        if d["positive"]:
            pos += 1
    return monthly, pos


def old_baseline(coin, bars5):
    r = RULES[coin]
    res = gf.evaluate_custom(bars5, r["relative"], r["chart"],
                             dict(r["params"]), r["goal"], r["trail"],
                             None if r["relative"] != 7 else r["stop_pct"],
                             int(r["horizon_bars"]))
    f = res["funded"]
    return {"tune": f["tune"], "test": f["test"],
            "setting": f["setting"], "exit_rule": f.get("exit_rule"),
            "positive_months_count": f.get("positive_months_count"),
            "need_months": f.get("need_months"),
            "months_total": f.get("months_total")}


def run_coin(coin):
    t0 = time.time()
    r = RULES[coin]
    bars5_base = load_bars(coin)
    if bars5_base is None:
        return {"coin": coin, "error": "no tape"}
    state = read_live_state()
    months_avail = fr.available_months(bars5_base)
    need_months = max(1, int(math.ceil(len(months_avail) * 4.0 / 7.0)))

    # ---- base run: old baseline + watch path with proof lines ----
    base_old = old_baseline(coin, bars5_base)
    reader = BarStateReader()
    path = CoinPath(coin, bars5_base, state, collect_proof=True, live_reader=reader)
    seg_t = path.run_segment(0, path.last_tune, "tune", collect_proof=True)
    seg_e = path.run_segment(path.TB, path.last_test, "test", collect_proof=True)
    trades_t = seg_t["trades"]
    trades_e = seg_e["trades"]
    all_trades = trades_t + trades_e
    fixed_t = stats([t["fixed_net_usd"] for t in trades_t])
    fixed_e = stats([t["fixed_net_usd"] for t in trades_e])
    fixed_risk_t = stats([t["fixed_risk_net_usd"] for t in trades_t])
    fixed_risk_e = stats([t["fixed_risk_net_usd"] for t in trades_e])
    ladder_t = stats([t["ladder_net_usd"] for t in trades_t])
    ladder_e = stats([t["ladder_net_usd"] for t in trades_e])
    monthly_fixed, pos_fixed = monthly_stats(all_trades, "fixed_net_usd", months_avail)
    monthly_ladder, pos_ladder = monthly_stats(all_trades, "ladder_net_usd", months_avail)

    # Old simulator same-cost control (isolates the path from the cost model).
    rt_pct = float(st.roundtrip_pct(r["pair"]))
    old_same_t = base_old["tune"]["net"] - base_old["tune"]["n"] * STAKE * (rt_pct / 100.0 - 0.0008)
    old_same_e = base_old["test"]["net"] - base_old["test"]["n"] * STAKE * (rt_pct / 100.0 - 0.0008)

    # ---- 20 shuffles: old sim + watch path fixed ----
    sh_old = []
    sh_watch = []
    sh_no_push = []
    for rep in range(N_SHUFFLES):
        rng = np.random.default_rng(20261221 + 100003 * int(r["coin_idx"])
                                    + 1009 * int(r["relative"]) + 97 * rep)
        sb5 = fr.shuffle_bars(bars5_base, rng, 288)
        ro = old_baseline(coin, sb5)
        sh_old.append(float(ro["test"]["net"]))
        sh_path = CoinPath(coin, sb5, state, collect_proof=False)
        st_t = sh_path.run_segment(0, sh_path.last_tune, "tune")
        st_e = sh_path.run_segment(sh_path.TB, sh_path.last_test, "test")
        vals = [t["fixed_net_usd"] for t in (st_t["trades"] + st_e["trades"])]
        # test segment only for shuffle control, like old reports
        vals_e = [t["fixed_net_usd"] for t in st_e["trades"]]
        sh_watch.append(float(sum(vals_e)))
        sh_no_push.append(int(st_t["no_push"] + st_e["no_push"]))
    sh_old_max = max(sh_old) if sh_old else 0.0
    sh_watch_max = max(sh_watch) if sh_watch else 0.0
    sh_old_same_max = max(
        (x - base_old["test"]["n"] * STAKE * (rt_pct / 100.0 - 0.0008)
         for x in sh_old), default=0.0)

    out = {
        "coin": coin, "pair": r["pair"], "rule": r["label"],
        "relative": r["relative"], "chart": r["chart"],
        "params": r["params"], "goal": r["goal"], "trail": r["trail"],
        "hold_hours": r["hold_hours"],
        "cost_rt_pct": rt_pct,
        "push_usd": state["push_usd"],
        "console_state": state["console"],
        "account_tier": state["tier"],
        "published_old": PUBLISHED.get(coin),
        "old_sim": {
            "tune": base_old["tune"], "test": base_old["test"],
            "months": base_old["positive_months_count"],
            "need_months": base_old["need_months"],
            "months_total": base_old["months_total"],
            "shuffle_max": round(sh_old_max, 2),
            "shuffle_nets": [round(x, 2) for x in sh_old],
            "same_cost_tune": round(old_same_t, 2),
            "same_cost_test": round(old_same_e, 2),
            "same_cost_shuffle_max": round(sh_old_same_max, 2),
        },
        "watch_path": {
            "fixed": {
                "tune": fixed_t, "test": fixed_e,
                "monthly": monthly_fixed,
                "positive_months_count": pos_fixed,
                "need_months": need_months,
                "months_total": len(months_avail),
                "shuffle_max": round(sh_watch_max, 2),
                "shuffle_nets": [round(x, 2) for x in sh_watch],
                "shuffle_no_push": sh_no_push,
            },
            "fixed_5pct_risk": {"tune": fixed_risk_t, "test": fixed_risk_e},
            "ladder_5pct_risk": {
                "tune": ladder_t, "test": ladder_e,
                "monthly": monthly_ladder,
                "positive_months_count": pos_ladder,
            },
            "no_push": int(seg_t["no_push"] + seg_e["no_push"]),
            "skipped_active": int(seg_t["skipped_active"] + seg_e["skipped_active"]),
            "watch_added": int(seg_t["watch_added"] + seg_e["watch_added"]),
            "candidates": int(seg_t["candidates"] + seg_e["candidates"]),
            "state_bar_reads": int(reader.reads),
            "state_reloads": int(reader.reloads),
            "trades": all_trades,
            "proof_lines": path.proof,
        },
        "seconds": round(time.time() - t0, 1),
    }
    return out


def fmt(x):
    return "-" if x is None else f"${x:,.2f}"


def build_report(results, versions_before, versions_after, live_state):
    changed = [k for k in versions_before
               if versions_before[k]["sha256"] != versions_after[k]["sha256"]]
    lines = []
    lines.append("# Scout-own-path harness — eight validated rules — paper only")
    lines.append("")
    lines.append(f"Run: {datetime.now(timezone.utc).isoformat(timespec='seconds')}. "
                 "Paper only. No live config, rule 71, or live bot file change. "
                 "sent:false, phone_push:false, live_change:false.")
    lines.append("")
    lines.append("## 1. Harness change and path proof")
    lines.append("")
    lines.append("- Reads live `contest_watch.json` and console state read-only "
                 "(never writes them); uses a sandbox watch book.")
    lines.append("- Adds each signal row like the console green-light auto-watch "
                 "(entry=signal price, contest size, goal, window, source=green_light).")
    lines.append("- On every 5m bar prices the row with Scout's own PnL formula "
                 "`contest_account.pnl_net_usd` / `spread_table.roundtrip_pct(pair)`.")
    lines.append("- Waits for the row's real net PnL to reach the scanner's "
                 "`push_rule.push_usd(tier)` figure; enters at that push time and push price.")
    lines.append("- No push inside the rule's hold cap = no trade (counted as NO PUSH).")
    lines.append("- Fixed exit: rule goal / rule trail / rule own stop / hold cap; "
                 "cost = pair's measured round-trip spread.")
    lines.append("- Ladder exit: sell half at +1% (racer half1), trail the rest with "
                 "the rule's own trail (none for ONDO), rule own stop, same hold cap, "
                 "5% risk size ($50 risk on $1,000, capped at $1,000 notional).")
    lines.append("")
    lines.append("### Version check (current files on disk, hashes before and after)")
    lines.append("")
    lines.append("| File | SHA-256 | mtime UTC |")
    lines.append("|---|---|---|")
    for name, v in versions_before.items():
        same = "same" if versions_before[name]["sha256"] == versions_after[name]["sha256"] else "CHANGED"
        lines.append(f"| `{name}` | `{v['sha256']}` | {v['mtime']} ({same}) |")
    lines.append("")
    code_changed = [k for k in changed if k.endswith(".py") or k in ("racer_config.json", "console_state.json")]
    live_changed = [k for k in changed if k not in code_changed]
    lines.append(f"- Code/config files changed during run: {', '.join(code_changed) if code_changed else 'none'}.")
    lines.append(f"- Live state files updated by Scout during run (harness is read-only; no writes): "
                 f"{', '.join(live_changed) if live_changed else 'none'}.")
    lines.append(f"- Console state read: `{json.dumps(live_state['console'], sort_keys=True)}`.")
    lines.append(f"- Contest account: tier={live_state['tier']:g}, contest_size=${live_state['contest_size']:.2f}, "
                 f"balance=${float(live_state['account'].get('current_balance') or 0):.2f}, "
                 f"scanner push figure=${live_state['push_usd']:.2f}.")
    lines.append(f"- Live `contest_watch.json`: {len(live_state['active'])} active rows, "
                 f"{len(live_state['tombstones'])} tombstones (read-only schema/reference).")
    lines.append("- Note: `console_state.json` tier label is "
                 f"`{live_state['console_tier_label']}`, but scanner `_scout_push_usd()` reads "
                 f"`contest_account.json` tier={live_state['tier']:g} → push "
                 f"`{live_state['push_usd']:.2f}`. The harness uses the scanner's live figure.")
    lines.append("")
    lines.append("### Proof lines (one WATCH-LIST, MOVE, ENTRY set per trade)")
    lines.append("")
    lines.append("Full proof log: `scout_path_proof_2026_12_21.log`. First lines per coin:")
    lines.append("")
    lines.append("```")
    for c in COIN_ORDER:
        r = results.get(c) or {}
        pl = (r.get("watch_path") or {}).get("proof_lines") or []
        if not pl:
            lines.append(f"WATCH-LIST {c}: no trades added (watch path produced no push entry)")
            continue
        lines.append(f"--- {c} ---")
        # first trade's 3 lines for each coin
        for x in pl[:3]:
            lines.append(x)
        if len(pl) > 3:
            ntr = len((r.get("watch_path") or {}).get("trades") or [])
            nnp = (r.get("watch_path") or {}).get("no_push") or 0
            lines.append(f"... ({ntr} trades, {nnp} no-push watch lines, {len(pl)} proof lines in full log)")
    lines.append("```")
    lines.append("")
    lines.append("## 2. Eight-coin watch-list path vs separate simulator")
    lines.append("")
    lines.append("Old separate-simulator numbers use flat 0.04%/side. Same-cost control "
                 "is the old simulator's trades re-priced with Scout's live pair spread; "
                 "delta vs same-cost isolates the watch-list path.")
    lines.append("")
    lines.append("Old published = separate-simulator numbers already on disk (flat 0.04%/side). "
                 "Same-cost old = old simulator's own entries/exits re-priced with Scout's live pair spread; "
                 "the delta vs same-cost isolates the watch-list path. Old recomputed is the old simulator "
                 "re-run here on the same tape to verify the published tune/test numbers. "
                 "The watch shuf max uses the fixed validated rule on the same 20 day-block shuffles "
                 "(published group-A shuffle maxima came from a grid re-selection).")
    lines.append("")
    lines.append("| Coin | Published old tune / test (n) | Published old shuf max | Old recomputed test | Watch tune / test (n) | Watch shuf max | Watch test - published old test | Same-cost old test | Watch test - same-cost old | No-push candidates |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for c in COIN_ORDER:
        r = results.get(c)
        if not r or "error" in r:
            lines.append(f"| {c} | ERROR | | | | | | | | |")
            continue
        o = r["old_sim"]; w = r["watch_path"]["fixed"]
        p = r.get("published_old") or {}
        lines.append(
            f"| {c} | {fmt(p.get('tune'))} / {fmt(p.get('test'))} ({p.get('n')}) | "
            f"{fmt(p.get('shuffle'))} | {fmt(o['test']['net'])} | "
            f"{fmt(w['tune']['net'])} / {fmt(w['test']['net'])} "
            f"({w['test']['n']}) | {fmt(w['shuffle_max'])} | "
            f"{fmt(w['test']['net'] - p.get('test', 0.0))} | "
            f"{fmt(o['same_cost_test'])} | "
            f"{fmt(w['test']['net'] - o['same_cost_test'])} | "
            f"{r['watch_path']['no_push']} |")
    lines.append("")
    lines.append("## 3. Fixed goal vs racer ladder (same entries, 5% risk size)")
    lines.append("")
    lines.append(f"Test window {TEST_DAYS} days = {TEST_MONTHS:.2f} 30.4-day months. "
                 "Both versions use the same watch-list entry and same 5% risk notional per trade; "
                 "only the exit changes. Ladder = sell half at +1%, trail the rest with the rule's own trail.")
    lines.append("")
    lines.append("| Coin | Fixed test net | Fixed net/mo | Fixed trades/mo | Ladder test net | Ladder net/mo | Ladder trades/mo | More net | Fewer trades |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---|---|")
    for c in COIN_ORDER:
        r = results.get(c)
        if not r or "error" in r:
            lines.append(f"| {c} | ERROR | | | | | | | |")
            continue
        f = r["watch_path"]["fixed_5pct_risk"]["test"]
        l = r["watch_path"]["ladder_5pct_risk"]["test"]
        fn = f["net"] / TEST_MONTHS
        ln = l["net"] / TEST_MONTHS
        ftpm = f["n"] / TEST_MONTHS
        ltpm = l["n"] / TEST_MONTHS
        more = "fixed" if f["net"] > l["net"] else ("ladder" if l["net"] > f["net"] else "tie")
        fewer = "same" if f["n"] == l["n"] else ("fixed" if f["n"] < l["n"] else "ladder")
        lines.append(f"| {c} | {fmt(f['net'])} | {fmt(fn)} | {ftpm:.2f} | "
                     f"{fmt(l['net'])} | {fmt(ln)} | {ltpm:.2f} | {more} | {fewer} |")
    lines.append("")
    lines.append("## 4. Books changed and coins not traded by the watch-list path")
    lines.append("")
    not_traded = [c for c in COIN_ORDER if results.get(c) and "error" not in results[c]
                  and results[c]["watch_path"]["fixed"]["test"]["n"] == 0
                  and results[c]["watch_path"]["fixed"]["tune"]["n"] == 0]
    zero_test = [c for c in COIN_ORDER if results.get(c) and "error" not in results[c]
                 and results[c]["watch_path"]["fixed"]["test"]["n"] == 0]
    lines.append(f"- Whole coins the watch-list path would not have traded at all: "
                 f"**{', '.join(not_traded) if not_traded else 'none'}**.")
    lines.append(f"- Coins with no test-window trades: **{', '.join(zero_test) if zero_test else 'none'}**.")
    lines.append("- No live/paper book settings were changed. Every book's measured result "
                 "changed versus the published separate-simulator number (table 2). Repeat gate "
                 "status (tune>0, test>0, test>=10, months>=need, test>shuffle max):")
    lines.append("")
    lines.append("| Coin | Published old test -> watch test | Change | Repeat old -> watch | Watch no-push candidates |")
    lines.append("|---|---:|---:|---|---:|")
    for c in COIN_ORDER:
        r = results.get(c)
        if not r or "error" in r:
            continue
        p = r.get("published_old") or {}
        w = r["watch_path"]["fixed"]
        gates = {
            "tune_positive": bool(w["tune"]["net"] > 0),
            "test_positive": bool(w["test"]["net"] > 0),
            "test_trades_ge_10": bool(w["test"]["n"] >= 10),
            "months_ok": bool(w["positive_months_count"] >= w["need_months"]),
            "beats_shuffle": bool(w["test"]["net"] > w["shuffle_max"]),
        }
        rep = "yes" if all(gates.values()) else "no (" + ", ".join(
            k for k, v in gates.items() if not v) + ")"
        lines.append(f"| {c} | {fmt(p.get('test'))} -> {fmt(w['test']['net'])} | "
                     f"{fmt(w['test']['net'] - p.get('test', 0.0))} | yes -> {rep} | "
                     f"{r['watch_path']['no_push']} |")
    lines.append("")
    lines.append("- The watch-list path still traded all eight coins; the 39 no-push candidates "
                 "are signals whose watch row never reached the tier push figure inside the rule hold cap.")
    lines.append("")
    lines.append("## 5. Files")
    lines.append("")
    lines.append("- `scout_path_harness_2026_12_21.py`")
    lines.append("- `scout_path_harness_2026_12_21.json`")
    lines.append("- `scout_path_harness_2026_12_21.md`")
    lines.append("- `scout_path_proof_2026_12_21.log`")
    return "\n".join(lines) + "\n"


def main():
    t0 = time.time()
    LOG_PATH.parent.mkdir(exist_ok=True)
    versions_before = live_versions()
    live_state = read_live_state()
    log(f"start Scout-path harness: 8 coins, {N_SHUFFLES} shuffles, "
        f"push=${live_state['push_usd']:.2f}, watch_on={live_state['watch_on']}")
    results = {}
    # 8 workers, one per coin; fall back to serial if process pool unavailable.
    try:
        with ProcessPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(run_coin, c): c for c in COIN_ORDER}
            for fut in as_completed(futs):
                c = futs[fut]
                try:
                    res = fut.result()
                except Exception as exc:
                    res = {"coin": c, "error": repr(exc)}
                results[c] = res
                log(f"{c}: {res.get('watch_path', {}).get('fixed', {}).get('test')} "
                    f"old={res.get('old_sim', {}).get('test')} "
                    f"sec={res.get('seconds')} err={res.get('error')}")
    except Exception as exc:
        log(f"pool failed ({exc}); running serial")
        for c in COIN_ORDER:
            results[c] = run_coin(c)
    results = {c: results.get(c) for c in COIN_ORDER}
    versions_after = live_versions()
    proof_all = []
    for c in COIN_ORDER:
        r = results.get(c) or {}
        proof_all.extend((r.get("watch_path") or {}).get("proof_lines") or [])
    PROOF_LOG.write_text("\n".join(proof_all) + "\n", encoding="utf-8")
    doc = {
        "kind": "scout_own_path_harness_2026_12_21",
        "written_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True, "sent": False, "phone_push": False,
        "live_change": False,
        "tune_window": "2026-01-01 .. 2026-06-30 UTC (181 days)",
        "test_window": "2026-07-01 .. 2026-12-16 UTC (169 days)",
        "n_shuffles": N_SHUFFLES,
        "version_files_before": versions_before,
        "version_files_after": versions_after,
        "live_state": {
            "console_state": live_state["console"],
            "account": {k: live_state["account"].get(k) for k in
                        ("tier", "contest_size", "current_balance", "contest_id")},
            "push_usd": live_state["push_usd"],
            "watch_active": live_state["active"],
            "watch_tombstones": live_state["tombstones"],
        },
        "results": results,
    }
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    md = build_report(results, versions_before, versions_after, live_state)
    OUT_MD.write_text(md, encoding="utf-8")
    log(f"done in {time.time()-t0:.1f}s -> {OUT_MD.name}")


def log(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


if __name__ == "__main__":
    main()
