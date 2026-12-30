"""THE LIVE ARM — the Scout's own champion and exit watch, replayed on candles.

The first backfill (`contest_backfill.py`) measured a rule I invented for the
study (`dip_turn`). This module measures the thing that actually passed the
contest: the running scanner's champion decision and its exit watch, driven
over the same hourly tape, under the same fixed win/death lines and the same
`go_big_week.biggest()` sizing.

NOTHING HERE RE-IMPLEMENTS A LIVE DECISION. The three live sources are
imported and called as the scanner calls them:

  * ENTRY SIGNAL - `strategy.evaluate_strategy(df, cfg)`, the call
    `scanner._evaluate_single` makes on the last `config.lookback_candles`
    (200) candles;
  * THE BREAKOUT GATE - `scanner._entry_quality(df)`: where the last close
    sits in the previous hour's range. The live scoreboard measured the
    champion gate at `champion_breakout_min = 0.85` (80.6% wins over 45d,
    clears its holdout), so the crown must be a BUY at or above it and at or
    above `min_confidence`;
  * THE EXIT - `tri_watch.exit_state(pair, gf)` and its `ExitMod > 0.35`
    force-exit gate, which closed 2646 of the journal's 2712 trades
    (`closed_by: getout`).

Each bar is read with `df.iloc[:t+1]`, so no read can see a bar the live
scanner could not have seen. `meta_layers._candles` is patched per bar to the
same truncated window that `tri_watch.trend_read` reads live (60 candles).

`dip_turn` stays as the comparison arm, unchanged, through
`contest_backfill.simulate()`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

import contest_account as ca
import contest_backfill as cb
import go_big_week as gw

ROOT = Path(__file__).resolve().parent
SIG_DIR = ROOT / "scratch" / "_live_sig"
LOOKBACK = 200          # config.lookback_candles: the window the live scan hands
EXIT_BARS = 60          # meta_layers._candles(pair, 60) inside tri_watch
MIN_CONF = 40.0         # config.min_confidence
BREAKOUT_MIN = 0.85     # config.champion_breakout_min (the measured gate)
EXITMOD_FORCE = 0.35    # tri_watch.EXITMOD_FORCE — the getout the journal shows
MAX_HOLD_BARS = cb.MAX_HOLD_BARS


# ── 1. the live read, once per pair per bar ──────────────────────────────

def _safe_name(sym: str) -> str:
    return sym.replace("/", "_").replace(":", "_")


def pair_table(pair: str, db: Path | str | None = None) -> dict | None:
    """One pair's live read at EVERY bar — no bar can see a later one.

    Per bar `i` this stores what the running scanner would have known at the
    close of that bar: the strategy's action/confidence, the champion's
    `entry_quality`, and the exit watch's `ExitMod`. The exit watch reads its
    candles through `meta_layers._candles`, so that name is patched to the
    truncated window — the live arithmetic, not a copy of it.
    """
    import meta_layers as ml
    import scanner as sc
    import tri_watch as tw
    from config import TradingConfig

    # the tape speaks bare symbols (BTC); the live modules speak BTC/USD
    frames = cb.load_cache(db or cb.DB, symbols=[pair])
    df = frames.get(pair)
    if df is None or len(df) < LOOKBACK + 2:
        return None
    live_pair = pair if "/" in pair else f"{pair}/USD"
    cfg = TradingConfig()
    n = len(df)
    ts = df["ts"].to_numpy(np.int64)
    buy = np.zeros(n, dtype=bool)
    conf = np.full(n, np.nan)
    eq = np.full(n, np.nan)
    em = np.full(n, np.nan)
    holder = {"i": 0}

    def _candles(_p, _k: int = 30):
        i = int(holder["i"])
        return df.iloc[max(0, i - EXIT_BARS + 1):i + 1].reset_index(drop=True)

    ml._candles = _candles
    for i in range(max(LOOKBACK - 1, 30), n):
        w = df.iloc[max(0, i - LOOKBACK + 1):i + 1]
        try:
            sig = sc.evaluate_strategy(w, cfg)
            buy[i] = str(getattr(sig, "action", "")).lower() == "buy"
            try:
                conf[i] = float(getattr(sig, "confidence", np.nan))
            except (TypeError, ValueError):
                pass
        except Exception:
            pass
        try:
            q = sc._entry_quality(w)
            eq[i] = np.nan if q is None else float(q)
        except Exception:
            pass
        holder["i"] = i
        try:
            v = tw.exit_state(live_pair, None).get("exit_mod")
            em[i] = np.nan if v is None else float(v)
        except Exception:
            pass
    return {"pair": pair, "ts": ts, "buy": buy, "conf": conf, "eq": eq,
            "em": em}


def _write_table(t: dict) -> str:
    SIG_DIR.mkdir(parents=True, exist_ok=True)
    path = SIG_DIR / f"{_safe_name(t['pair'])}.npz"
    np.savez(path, pair=np.array(t["pair"]), ts=t["ts"], buy=t["buy"],
             conf=t["conf"], eq=t["eq"], em=t["em"])
    return str(path)


def _worker(pair: str) -> tuple[str, str | None, float]:
    t0 = time.time()
    try:
        t = pair_table(pair)
        if t is None:
            return pair, None, time.time() - t0
        return pair, _write_table(t), time.time() - t0
    except Exception as exc:                     # a bad pair must not kill the run
        return pair, f"ERR {type(exc).__name__}: {exc}", time.time() - t0


def _stamp() -> dict:
    return {"lookback": LOOKBACK, "exit_bars": EXIT_BARS,
            "min_conf": MIN_CONF, "breakout_min": BREAKOUT_MIN,
            "exitmod_force": EXITMOD_FORCE, "v": 1}


def precompute(symbols: list[str], *, workers: int = 0, force: bool = False,
               log=print) -> dict:
    """Fill `scratch/_live_sig/` for every pair, in parallel, resumably."""
    SIG_DIR.mkdir(parents=True, exist_ok=True)
    stamp_path = SIG_DIR / "_stamp.json"
    stamp = _stamp()
    if force or not stamp_path.exists() or json.loads(
            stamp_path.read_text(encoding="utf-8")) != stamp:
        for p in SIG_DIR.glob("*.npz"):
            p.unlink()
        force = True
    todo = [s for s in symbols
            if force or not (SIG_DIR / f"{_safe_name(s)}.npz").exists()]
    if not todo:
        stamp_path.write_text(json.dumps(stamp), encoding="utf-8")
        return {"pairs": len(symbols), "built": 0, "errors": []}
    workers = int(workers or max(1, min(14, (os.cpu_count() or 4))))
    log(f"live read: {len(todo)} pair(s) x ~{LOOKBACK}-bar windows, "
        f"{workers} workers")
    errors: list[str] = []
    done = 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_worker, s): s for s in todo}
        for fut in as_completed(futs):
            pair, res, dt = fut.result()
            done += 1
            if res is None:
                errors.append(f"{pair}: no data")
            elif str(res).startswith("ERR"):
                errors.append(f"{pair}: {res}")
            log(f"  [{done}/{len(todo)}] {pair:<12} {dt:5.1f}s")
    stamp_path.write_text(json.dumps(stamp), encoding="utf-8")
    return {"pairs": len(symbols), "built": len(todo), "errors": errors}


def load_tables(symbols: list[str]) -> dict[str, dict]:
    """The cached live reads, per pair, oldest first."""
    out: dict[str, dict] = {}
    for sym in symbols:
        path = SIG_DIR / f"{_safe_name(sym)}.npz"
        if not path.exists():
            continue
        z = np.load(path, allow_pickle=False)
        out[sym] = {"ts": z["ts"], "buy": z["buy"], "conf": z["conf"],
                    "eq": z["eq"], "em": z["em"]}
    return out


# ── 2. the crown: the same BUY gate the running scanner applies ──────────

def build_live(tape: dict, tables: dict[str, dict], *,
               min_conf: float = MIN_CONF,
               breakout_min: float = BREAKOUT_MIN) -> dict:
    """Per bar: the champion the live scanner would crown, and its exit read.

    THE CROWN IS A BUY (the Nov 15 rule the scanner enforces): the loudest
    pair by confidence among the actionable buys, and only if it also clears
    the measured breakout gate (`entry_quality >= 0.85`) and `min_conf`.
    A bar whose loudest buy is below the gate crowns NOBODY — that is the
    live behaviour, not a fallback to the second-best coin.
    """
    syms = tape["symbols"]
    n = len(tape["grid"])
    conf = np.full((len(syms), n), np.nan)
    eq = np.full((len(syms), n), np.nan)
    buy = np.zeros((len(syms), n), dtype=bool)
    em: dict[str, np.ndarray] = {}
    for si, sym in enumerate(syms):
        t = tables.get(sym)
        r = tape["rows"][sym]
        em[sym] = np.full(len(r["ts"]), np.nan)
        if not t:
            continue
        pos = np.searchsorted(r["ts"], t["ts"])
        ok = pos < len(r["ts"])
        ok[ok] = r["ts"][pos[ok]] == t["ts"][ok]
        idx = pos[ok]
        conf[si, r["gpos"][idx]] = t["conf"][ok]
        eq[si, r["gpos"][idx]] = t["eq"][ok]
        buy[si, r["gpos"][idx]] = t["buy"][ok]
        em[sym][idx] = t["em"][ok]
    gate = (buy & ~np.isnan(conf) & (conf >= float(min_conf))
            & ~np.isnan(eq) & (eq >= float(breakout_min)))
    score = np.where(gate, conf + np.nan_to_num(eq) * 1e-6, -np.inf)
    crown = np.argmax(score, axis=0)
    crown[~np.isfinite(score).any(axis=0)] = -1
    return {"crown": crown.astype(np.int64), "conf": conf, "eq": eq,
            "buy": buy, "em": em, "min_conf": float(min_conf),
            "breakout_min": float(breakout_min), "n": n}


def live_exit(tape: dict, live: dict, symbol: str, row: int, *, entry: float,
              size_usd: float, stop_usd: float, take_usd: float,
              worst_move_pct: float | None = None,
              max_hold: int = MAX_HOLD_BARS) -> dict:
    """The first exit the position actually gets, live rules first.

    The order inside a bar is the journal's: the resting stop and the resting
    take are orders in the book, so they are checked before the exit watch's
    close read. The getout (`ExitMod > 0.35`) fires at the close of the bar
    that reads it — the price the live tick would have seen.

    The stop is the same one the backfill uses: the tighter of the plan's
    dollar stop and the coin's own measured adverse move, capped at
    `STOP_MAX_PCT` — the death line is never crossed to make a run look better.
    """
    r = tape["rows"][symbol]
    stop_px = cb._stop_price(entry, size_usd, stop_usd)
    try:
        move = float(worst_move_pct) if worst_move_pct else None
    except (TypeError, ValueError):
        move = None
    stop_frac = min(float(move or 0.0), cb.STOP_MAX_PCT) if move \
        else cb.STOP_MAX_PCT
    if stop_frac > 0:
        measured_px = entry * (1.0 - stop_frac / 100.0)
        stop_px = measured_px if stop_px is None else max(stop_px, measured_px)
    take_px = cb._take_price(entry, size_usd, take_usd)
    em = live.get("em", {}).get(symbol)
    last = min(len(r["close"]) - 1, int(row) + int(max_hold))
    for j in range(int(row) + 1, last + 1):
        if stop_px is not None and r["low"][j] <= stop_px:
            return {"row": j, "px": min(float(r["open"][j]), stop_px),
                    "why": "stop", "ts": int(r["ts"][j])}
        if take_px is not None and r["high"][j] >= take_px:
            return {"row": j, "px": max(float(r["open"][j]), take_px),
                    "why": "take", "ts": int(r["ts"][j])}
        if em is not None and j < len(em) and em[j] == em[j] \
                and float(em[j]) > EXITMOD_FORCE:
            return {"row": j, "px": float(r["close"][j]), "why": "getout",
                    "ts": int(r["ts"][j])}
    j = last
    return {"row": j, "px": float(r["close"][j]), "why": "hold",
            "ts": int(r["ts"][j])}


# ── 3. one account per anchor, live decisions only ───────────────────────

def simulate_live(tape: dict, live: dict, anchor_k: int, *,
                  start_balance: float = 10_000.0, table: dict | None = None,
                  contest_id: str | None = None,
                  max_entries: int | None = None,
                  cost_pct: float | None = None) -> dict:
    """One account from one anchor, live decisions only.

    The walk belongs to `contest_backfill` (which itself runs on
    `backtest_12pct_compare.simulate`); this supplies the live arm's two
    policies - the crown as the entry (`entry_rule="live"`) and the exit
    watch's getout as the exit (`live_exit`).
    """
    def _exit(t, pair, row, **kw):
        return live_exit(t, live, pair, row, **kw)

    return cb.simulate(tape, anchor_k, start_balance=start_balance,
                       table=table, contest_id=contest_id,
                       max_entries=max_entries, cost_pct=cost_pct,
                       entry_rule="live", live=live, exit_policy=_exit)


def run_arm(tape: dict, live: dict | None, *, start_balance: float = 10_000.0,
            table: dict | None = None, stride: int = cb.ANCHOR_STRIDE,
            limit: int | None = None, arm: str = "live",
            log=print) -> dict:
    """Every anchor of the tape, one arm. `live` is None for the dip arm."""
    n = len(tape["grid"])
    # the SAME anchor grid `contest_backfill.run_backfill` uses, so the two
    # arms are always read on the same starts
    anchors = list(range(cb.MIN_BARS, max(cb.MIN_BARS, n - 2),
                         max(1, int(stride))))
    if limit:
        anchors = anchors[:int(limit)]
    rows = []
    for i, k in enumerate(anchors):
        if arm == "live":
            res = simulate_live(tape, live, k, start_balance=start_balance,
                                table=table)
        else:
            res = cb.simulate(tape, k, start_balance=start_balance,
                              table=table, entry_rule="dip_turn")
        g = cb.grade(res)
        rows.append({"anchor_ts": res["anchor_ts"], "anchor": cb._iso(res["anchor_ts"]),
                     "verdict": g["result"], "balance_out": res["balance_out"],
                     "peak": res["peak"], "low": res["low"],
                     "low_stress": res["low_stress"], "trades": len(res["trades"]),
                     "days": res["days"], "ended": res["ended"],
                     "res": res, "grade": g})
        log(f"  {arm:<8} {i + 1:>3}/{len(anchors)} {rows[-1]['anchor'][:10]} "
            f"{g['result']:<5} out ${res['balance_out']:,.0f} "
            f"peak ${res['peak']:,.0f} n={len(res['trades'])}")
    return {"arm": arm, "rows": rows, "start_balance": float(start_balance),
            "anchors": len(anchors)}


# ── 4. the report ────────────────────────────────────────────────────────

# The CLI and the arm comparison live in `contest_backfill` (--arm live|both);
# this module is the live READ (the per-bar cache, the crown, the getout) and
# nothing else. `run_arm` stays for the tests, which drive both arms directly.
