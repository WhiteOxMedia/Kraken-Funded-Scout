"""Timing audit for losing trades (read-only on live bot code and records).

Reads:
  * the Kraken trading bot's trades table (read-only SELECTs through the bot's
    own db.py; no writes and no code changes in the bot folder),
  * Scout's racer trade records in contest_trades.jsonl (source == racer_live),
  * collected 1-minute bars in kraken_scout/ohlcv_cache.db (table ohlcv1m).

Writes (new files only, in kraken_scout/timing_audit/):
  * timing_record.jsonl  - one row per losing trade with timing judgment
  * timing_tally.json    - running per-coin tally + rotation-aware timing

How each losing trade is judged from the 1-minute bars:
  Entry (compare the buy with where the move started and peaked):
    - Window: 24 minutes of completed bars before the buy.
    - move start = lowest low in that window.
    - peak = highest high from the move start through 30 minutes after the buy.
    - progress = (buy - start) / (peak - start), clamped to 0..1.
    - progress >= 0.65 (or within 0.5% below the peak) -> "late", else "early".
    - late entry cost = (buy - start) * quantity  (paid above the move start).
    - early entry cost = (buy - lowest low in the first 30m after buy) * quantity
      when positive (adverse dip after an early buy); otherwise 0.
  Exit (compare the sell with where price went in the next while):
    - Look ahead 30 minutes after the sell.
    - future_close above sell + 0.1% -> "early" (sold before further rise).
    - future_close below sell - 0.1% -> "late" (price kept falling after sell).
    - inside the band -> use future high vs future low excursion from sell.
    - early exit cost = (highest high in the next 30m - sell) * quantity when >0.
    - late exit cost = (highest high since entry - sell) * quantity when >0
      (the give-back from the peak because the exit waited too long).

The per-coin "best timing" uses the coin's own 1-minute pace and 24h trend.
Rising/faster coins get a wider own-coin chase allowance and a longer rebound
window than slow coins, so rotation targets are not judged by a slow coin's
timing.

Usage (the bot venv has SQLAlchemy for its own db.py):
  C:/Users/birds/Workspace/kraken_xrp_trading_bot/.venv/Scripts/python.exe \
      C:/Users/birds/Workspace/kraken_scout/timing_audit/timing_tally.py
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCOUT = Path("C:/Users/birds/Workspace/kraken_scout")
BOT = Path("C:/Users/birds/Workspace/kraken_xrp_trading_bot")
OUT_DIR = SCOUT / "timing_audit"
RECORD_PATH = OUT_DIR / "timing_record.jsonl"
TALLY_PATH = OUT_DIR / "timing_tally.json"
BARS_DB = SCOUT / "ohlcv_cache.db"
RACER_TRADES = SCOUT / "contest_trades.jsonl"
ALERT_TIMES_PATH = Path(os.environ.get("SCOUT_ALERT_TIMES_FILE")
                        or (SCOUT / "scout_alert_times.jsonl"))

ENTRY_LOOKBACK_MIN = 24
ENTRY_PEAK_MIN = 30
EXIT_LOOKAHEAD_MIN = 30
LATE_PROGRESS = 0.65
NEAR_PEAK_PCT = 0.005
FLAT_BAND_PCT = 0.001

sys.path.insert(0, str(BOT))
import db  # noqa: E402  (bot's own db module, read-only SELECTs only)
from sqlalchemy import text  # noqa: E402


def _atomic_write_text(path: Path, text: str) -> None:
    """Write via a pid-suffixed temp file and replace, so the scanner never
    reads a half-written tally or record."""
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def coin_of(pair: str) -> str:
    return str(pair or "").split("/")[0].upper()


def bar_pair(pair: str) -> str:
    return str(pair or "").replace("/", "").upper()


def dt_utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def read_alert_times(path: Path):
    """Scout's pick journal (Dec 27): one row per pick — pop-up time, push
    time at +push_move_pct and the gap, or an unfilled pick with its peak."""
    rows = []
    try:
        with Path(path).open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    doc = json.loads(line)
                except ValueError:
                    continue
                if isinstance(doc, dict):
                    rows.append(doc)
    except OSError:
        pass
    return rows


def popup_to_push_stats(rows):
    """Per coin, the pop-up -> push gap in seconds (and unfilled picks).
    Fed into the same per-coin tally; no new rule reads it."""
    raw = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        c = str(r.get("coin") or coin_of(str(r.get("pair") or ""))).upper()
        if not c:
            continue
        d = raw.setdefault(c, {"picks": 0, "pushed": 0, "unfilled": 0,
                               "gaps": [], "unfilled_peak": []})
        d["picks"] += 1
        if r.get("outcome") == "pushed" and r.get("popup_to_push_s") is not None:
            d["pushed"] += 1
            try:
                d["gaps"].append(float(r["popup_to_push_s"]))
            except (TypeError, ValueError):
                pass
        elif r.get("outcome") == "unfilled":
            d["unfilled"] += 1
            try:
                d["unfilled_peak"].append(float(r.get("max_move_pct") or 0.0))
            except (TypeError, ValueError):
                pass
    out = {}
    for c, d in raw.items():
        gaps = sorted(d["gaps"])
        out[c] = {
            "picks": d["picks"], "pushed": d["pushed"], "unfilled": d["unfilled"],
            "unfilled_share": (round(d["unfilled"] / d["picks"], 3)
                               if d["picks"] else None),
            "gap_s_mean": round(statistics.mean(gaps), 1) if gaps else None,
            "gap_s_median": round(statistics.median(gaps), 1) if gaps else None,
            "gap_s_p25": _quantile(gaps, 0.25),
            "gap_s_p75": _quantile(gaps, 0.75),
            "gap_s_min": round(gaps[0], 1) if gaps else None,
            "gap_s_max": round(gaps[-1], 1) if gaps else None,
            "gap_s_last": round(d["gaps"][-1], 1) if d["gaps"] else None,
            "unfilled_peak_pct_mean": (round(statistics.mean(d["unfilled_peak"]), 3)
                                       if d["unfilled_peak"] else None),
        }
    return out


# ── THE PICK TIMING LESSON (Dec 27): per-coin twist from the pick journal.
# Unfilled picks count as "picker was early" — never a contest loss (no PnL,
# no fee). Bounded and reversible: pop-up wait 0..120 s, push move multiplier
# 0.80..1.20; fewer than 5 decided picks -> neutral (the base dial wins).
PICK_TIMING_MIN_PICKS = 5
PICK_WAIT_MAX_S = 120
PICK_MOVE_NUDGE = 0.20
PICK_SLOW_GAP_FACTOR = 1.5


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _quantile(vals, q):
    if not vals:
        return None
    if len(vals) == 1:
        return round(vals[0], 1)
    idx = (len(vals) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(vals) - 1)
    frac = idx - lo
    return round(vals[lo] + (vals[hi] - vals[lo]) * frac, 1)


def pick_timing_plan(stats: dict) -> dict:
    """Per-coin pick timing twist, learned from the pushed gaps and the
    unfilled picks in scout_alert_times.jsonl (via popup_to_push_stats).

    severity = clamp((unfilled_share - 0.5) / 0.5, -1, 1), halved on the
    early side for a slow coin (its median gap is > 1.5x the global median
    gap). Then:
      pick_wait_s = round(max(0, severity) * 120)   (0..120 s, early only)
      move_mult   = 1 + 0.20 * severity             (0.80..1.20)
    Decided = pushed + unfilled; under PICK_TIMING_MIN_PICKS -> neutral.
    """
    gaps_all = [d.get("gap_s_median") for d in stats.values()
                if (d.get("pushed") or 0) > 0
                and d.get("gap_s_median") is not None]
    global_gap = statistics.median(gaps_all) if gaps_all else None
    out = {}
    for c, d in stats.items():
        pushed = int(d.get("pushed") or 0)
        unfilled = int(d.get("unfilled") or 0)
        decided = pushed + unfilled
        share = d.get("unfilled_share")
        if share is None and decided:
            share = round(unfilled / decided, 3)
        rec = {
            "picks": d.get("picks"), "pushed": pushed, "unfilled": unfilled,
            "unfilled_share": share,
            "gap_s_mean": d.get("gap_s_mean"),
            "gap_s_median": d.get("gap_s_median"),
            "gap_s_p25": d.get("gap_s_p25"),
            "gap_s_p75": d.get("gap_s_p75"),
            "gap_s_min": d.get("gap_s_min"),
            "gap_s_max": d.get("gap_s_max"),
            "picker_early": bool(share is not None and share > 0.5),
            "neutral": True, "pick_wait_s": 0, "move_mult": 1.0,
            "reason": (f"only {decided} decided picks "
                       f"(needs {PICK_TIMING_MIN_PICKS}) — base dial"),
        }
        if decided >= PICK_TIMING_MIN_PICKS and share is not None:
            raw = _clamp((float(share) - 0.5) / 0.5, -1.0, 1.0)
            slow = bool(global_gap and d.get("gap_s_median") is not None
                        and float(d["gap_s_median"])
                        > PICK_SLOW_GAP_FACTOR * float(global_gap))
            sev = raw * 0.5 if (slow and raw > 0) else raw
            wait_s = int(round(max(0.0, sev) * PICK_WAIT_MAX_S))
            mult = round(1.0 + PICK_MOVE_NUDGE * sev, 3)
            rec.update({
                "neutral": False, "pick_wait_s": wait_s, "move_mult": mult,
                "severity": round(sev, 3), "slow_coin": slow,
                "reason": (
                    f"{'picker early' if rec['picker_early'] else 'fills reliably'}: "
                    f"{unfilled}/{decided} picks unfilled ({float(share) * 100:.0f}%), "
                    f"gap median {d.get('gap_s_median')}s"
                    + ("; slow coin (long gap) — early penalty halved"
                       if slow and raw > 0 else "")
                    + f" -> push move x{mult:.2f}, pop-up wait {wait_s}s"),
            })
        out[c] = rec
    return out


def iso_local(ts: float, offset_minutes: int = -420) -> str:
    """ISO string in Denver time (MST, UTC-7) for readable record fields."""
    tz = timezone(timedelta(minutes=offset_minutes))
    return datetime.fromtimestamp(ts, tz).isoformat()


def load_bars(con: sqlite3.Connection, pair: str, start_ts: int, end_ts: int):
    rows = con.execute(
        "select ts, open, high, low, close from ohlcv1m "
        "where pair=? and ts between ? and ? order by ts",
        (bar_pair(pair), int(start_ts), int(end_ts)),
    ).fetchall()
    return [{"ts": int(r[0]), "open": r[1], "high": r[2], "low": r[3],
             "close": r[4]} for r in rows]


def judge_trade(con, pair, entry_ts, exit_ts, entry_px, exit_px, qty):
    """Return timing fields from 1m bars, or a reason when bars are missing."""
    out = {
        "judged": False,
        "entry_timing": None,
        "exit_timing": None,
        "entry_progress": None,
        "late_entry_cost_usd": 0.0,
        "early_entry_cost_usd": 0.0,
        "early_exit_cost_usd": 0.0,
        "late_exit_cost_usd": 0.0,
    }
    if not entry_px or not exit_px or not qty or entry_ts is None or exit_ts is None:
        out["reason"] = "missing trade price, quantity or time"
        return out
    if not pair or not str(pair).upper().endswith("/USD"):
        out["reason"] = "no collected 1m bars for this pair"
        return out
    # Entry window: completed 1m bars up to the minute before the buy second.
    entry_floor = int(entry_ts // 60) * 60
    pre_start = entry_floor - ENTRY_LOOKBACK_MIN * 60
    pre_end = entry_floor - 60
    pre = load_bars(con, pair, pre_start, pre_end)
    if len(pre) < 6:
        out["reason"] = "no collected 1m bars before entry"
        return out
    start_bar = min(pre, key=lambda b: b["low"])
    start_px = float(start_bar["low"])
    peak_end = int(entry_ts + ENTRY_PEAK_MIN * 60)
    peak_bars = load_bars(con, pair, start_bar["ts"], peak_end)
    if not peak_bars:
        out["reason"] = "no collected 1m bars around entry"
        return out
    peak_bar = max(peak_bars, key=lambda b: b["high"])
    peak_px = float(peak_bar["high"])

    span = peak_px - start_px
    progress = (entry_px - start_px) / span if span > 0 else 0.5
    progress = max(0.0, min(1.0, progress))
    near_peak = entry_px >= peak_px * (1.0 - NEAR_PEAK_PCT)
    entry_timing = "late" if (progress >= LATE_PROGRESS or near_peak) else "early"

    # Adverse dip after an early entry (first 30m after buy).
    post_entry = load_bars(con, pair, entry_floor + 60, peak_end)
    min_after = min((b["low"] for b in post_entry), default=entry_px)
    late_cost = max(0.0, (entry_px - start_px) * qty)
    early_cost = max(0.0, (entry_px - min_after) * qty)

    # Exit look-ahead: next 30 minutes after the sell.
    exit_floor = int(exit_ts // 60) * 60
    future = load_bars(con, pair, exit_floor + 60,
                       int(exit_ts + EXIT_LOOKAHEAD_MIN * 60))
    if not future:
        out["reason"] = "no collected 1m bars after exit"
        out["entry_timing"] = entry_timing
        out["entry_progress"] = round(progress, 4)
        out["late_entry_cost_usd"] = round(late_cost, 2) if entry_timing == "late" else 0.0
        out["early_entry_cost_usd"] = round(early_cost, 2) if entry_timing == "early" else 0.0
        return out
    fut_high = max(float(b["high"]) for b in future)
    fut_low = min(float(b["low"]) for b in future)
    fut_close = float(future[-1]["close"])
    if fut_close > exit_px * (1.0 + FLAT_BAND_PCT):
        exit_timing = "early"
    elif fut_close < exit_px * (1.0 - FLAT_BAND_PCT):
        exit_timing = "late"
    else:
        exit_timing = "early" if (fut_high - exit_px) >= (exit_px - fut_low) else "late"

    # Peak since entry (for late-exit give-back).
    held = load_bars(con, pair, entry_floor, exit_floor)
    peak_since_entry = max([entry_px] + [float(b["high"]) for b in held])
    early_exit_cost = max(0.0, (fut_high - exit_px) * qty)
    late_exit_cost = max(0.0, (peak_since_entry - exit_px) * qty)

    out.update({
        "judged": True,
        "entry_timing": entry_timing,
        "exit_timing": exit_timing,
        "entry_progress": round(progress, 4),
        "move_start_px": round(start_px, 8),
        "move_start_at": iso_local(start_bar["ts"]),
        "move_peak_px": round(peak_px, 8),
        "move_peak_at": iso_local(peak_bar["ts"]),
        "future_30m_high": round(fut_high, 8),
        "future_30m_low": round(fut_low, 8),
        "future_30m_close": round(fut_close, 8),
        "peak_since_entry_px": round(peak_since_entry, 8),
        "late_entry_cost_usd": round(late_cost, 2) if entry_timing == "late" else 0.0,
        "early_entry_cost_usd": round(early_cost, 2) if entry_timing == "early" else 0.0,
        "early_exit_cost_usd": round(early_exit_cost, 2) if exit_timing == "early" else 0.0,
        "late_exit_cost_usd": round(late_exit_cost, 2) if exit_timing == "late" else 0.0,
    })
    return out


def read_bot_losing_trips():
    """FIFO-match the bot's own buys and sells from its Neon trades table."""
    session = db.get_session()
    try:
        rows = session.execute(text(
            "select id, timestamp, pair, side, volume, price, cost, fee, "
            "reason from trades where COALESCE(paper_mode, false) = false "
            "order by timestamp, id"
        )).fetchall()
    finally:
        session.close()
    lots = defaultdict(list)
    trips = []
    for r in rows:
        d = dict(r._mapping)
        pair = d["pair"]
        ts = d["timestamp"]
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        ts_epoch = ts.timestamp()
        if d["side"] == "buy":
            lots[pair].append({
                "id": d["id"], "ts": ts_epoch, "volume": float(d["volume"] or 0),
                "cost": float(d["cost"] or 0), "fee": float(d["fee"] or 0),
                "price": float(d["price"] or 0), "reason": d["reason"],
                "left": float(d["volume"] or 0),
            })
        elif d["side"] == "sell":
            sell_vol = float(d["volume"] or 0)
            rem = sell_vol
            net_proceeds = float(d["cost"] or 0) - float(d["fee"] or 0)
            while rem > 1e-12 and lots[pair]:
                lot = lots[pair][0]
                take = min(rem, lot["left"])
                frac = take / lot["volume"] if lot["volume"] else 0.0
                buy_total = (lot["cost"] + lot["fee"]) * frac
                sell_total = net_proceeds * (take / sell_vol) if sell_vol else 0.0
                pnl = sell_total - buy_total
                if pnl < 0:
                    trips.append({
                        "record_id": f"bot:{lot['id']}-{d['id']}:{round(take, 8)}",
                        "source": "trading_bot",
                        "pair": pair,
                        "coin": coin_of(pair),
                        "buy_id": lot["id"],
                        "sell_id": d["id"],
                        "entry_ts": lot["ts"],
                        "exit_ts": ts_epoch,
                        "entry_time_local": iso_local(lot["ts"]),
                        "exit_time_local": iso_local(ts_epoch),
                        "entry_price": lot["price"],
                        "exit_price": float(d["price"] or 0),
                        "quantity": take,
                        "net_result_usd": round(pnl, 2),
                        "entry_reason": lot["reason"],
                        "exit_reason": d["reason"],
                    })
                lot["left"] -= take
                rem -= take
                if lot["left"] <= 1e-12:
                    lots[pair].pop(0)
    return trips


def read_racer_losing_trips():
    """Read closed losing racer trades (source racer_live) from Scout's ledger."""
    out = []
    closed = 0
    if not RACER_TRADES.exists():
        return out, 0
    for line in RACER_TRADES.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("source") != "racer_live" and not r.get("racer_key"):
            continue
        if r.get("closed_by") is None and r.get("sold_at") is None:
            continue
        closed += 1
        pnl = r.get("pnl_net")
        if pnl is None:
            continue
        if float(pnl) >= 0:
            continue
        entry_px = float(r.get("entry") or 0)
        exit_px = float(r.get("exit") or 0)
        size = float(r.get("size") or 0)
        qty = size / entry_px if entry_px else 0.0
        exit_dt = datetime.fromisoformat(str(r.get("sold_at")))
        exit_ts = exit_dt.timestamp()
        m = re.search(r"-(\d{9,12})$", str(r.get("racer_key") or ""))
        entry_ts = float(m.group(1)) if m else None
        if entry_ts is None:
            entry_ts = exit_dt.timestamp()
        out.append({
            "record_id": f"racer:{r.get('racer_key') or r.get('sold_at')}",
            "source": "scout_racer",
            "pair": r.get("pair"),
            "coin": coin_of(r.get("pair")),
            "entry_ts": entry_ts,
            "exit_ts": exit_ts,
            "entry_time_local": iso_local(entry_ts),
            "exit_time_local": iso_local(exit_ts),
            "entry_price": entry_px,
            "exit_price": exit_px,
            "quantity": qty,
            "net_result_usd": round(float(pnl), 2),
            "entry_reason": r.get("exit_reason") or "racer entry",
            "exit_reason": r.get("exit_reason"),
            "racer_key": r.get("racer_key"),
        })
    return out, closed


def coin_pace(con, coin):
    """Coin's own recent pace and 24h trend from its 1m bars."""
    pair = f"{coin}USD"
    rows = con.execute(
        "select ts, close, high, low from ohlcv1m where pair=? "
        "order by ts desc limit ?",
        (pair, 14 * 24 * 60 + 1500),
    ).fetchall()
    rows = list(reversed(rows))
    if len(rows) < 120:
        return {"available": False, "typical_24m_move_pct": None,
                "typical_30m_range_pct": None, "trend_24h_pct": None}
    closes = [float(r[1]) for r in rows]
    moves_24 = []
    ranges_30 = []
    stride = max(1, len(rows) // 1200)
    for i in range(24, len(rows) - 30, stride):
        p0 = closes[i - 24]
        if p0:
            moves_24.append(abs(closes[i] / p0 - 1.0) * 100.0)
        window_hi = max(float(x[2]) for x in rows[i:i + 30])
        window_lo = min(float(x[3]) for x in rows[i:i + 30])
        if closes[i]:
            ranges_30.append((window_hi - window_lo) / closes[i] * 100.0)
    last = closes[-1]
    day_idx = max(0, len(closes) - 1441)
    trend_24h = (last / closes[day_idx] - 1.0) * 100.0 if closes[day_idx] else 0.0
    return {
        "available": True,
        "typical_24m_move_pct": round(statistics.median(moves_24), 4) if moves_24 else None,
        "typical_30m_range_pct": round(statistics.median(ranges_30), 4) if ranges_30 else None,
        "trend_24h_pct": round(trend_24h, 4),
    }


def best_timing_for_coin(coin, tally, pace, median_speed):
    speed = pace.get("typical_24m_move_pct") if pace.get("available") else None
    trend = pace.get("trend_24h_pct") if pace.get("available") else None
    speed_factor = (speed / median_speed) if (speed and median_speed) else 1.0
    speed_factor = max(0.5, min(2.0, speed_factor))
    rising = trend is not None and trend > 0.5
    falling = trend is not None and trend < -0.5
    if rising and speed_factor >= 1.0:
        rotation_class = "rising_fast"
    elif rising:
        rotation_class = "rising_slow"
    elif falling and speed_factor < 1.0:
        rotation_class = "falling_slow"
    elif falling:
        rotation_class = "falling_fast"
    else:
        rotation_class = "flat"

    # Coin-scaled limits: fast/rising coins get a wider chase allowance and a
    # longer rebound window; slow/falling coins get tighter, faster timing.
    cutoff = 0.65 + 0.15 * (speed_factor - 1.0) + (0.10 if rising else -0.10 if falling else 0.0)
    cutoff = max(0.45, min(0.85, cutoff))
    scaled_horizon = EXIT_LOOKAHEAD_MIN * max(0.75, min(2.0, speed_factor))
    if rising:
        # Do not hold a rising coin to a slow coin's shorter timing.
        scaled_horizon = max(EXIT_LOOKAHEAD_MIN, scaled_horizon)
    elif falling:
        scaled_horizon = min(EXIT_LOOKAHEAD_MIN, scaled_horizon)
    exit_horizon = max(20, int(round(scaled_horizon)))

    le = tally["late_entries"]["count"]
    ee = tally["early_entries"]["count"]
    lx = tally["late_exits"]["count"]
    ex = tally["early_exits"]["count"]
    le_cost = tally["late_entries"]["cost_usd"]
    ee_cost = tally["early_entries"]["cost_usd"]
    lx_cost = tally["late_exits"]["cost_usd"]
    ex_cost = tally["early_exits"]["cost_usd"]

    if le > ee or (le == ee and le_cost > ee_cost):
        entry_advice = "enter earlier"
        entry_detail = (
            f"Late entries dominate ({le} late, {ee} early; late paid ${le_cost:.2f}). "
            f"Use this coin's cutoff: buy before {cutoff * 100:.0f}% of its 24m move "
            f"or within 0.5% of the peak; do not chase after its own typical 24m move "
            f"of {speed:.2f}%." if speed is not None else
            f"Late entries dominate; enter earlier (buy before {cutoff * 100:.0f}% of the move)."
        )
    elif ee > le or (ee == le and ee_cost > le_cost):
        entry_advice = "enter later"
        entry_detail = (
            f"Early entries dominate ({ee} early, {le} late; early drawdown ${ee_cost:.2f}). "
            f"Wait for confirmation; allow progress up to {cutoff * 100:.0f}% of the move."
        )
    else:
        entry_advice = "no entry sample yet"
        entry_detail = f"No judged losing entry timing yet; default cutoff {cutoff * 100:.0f}% of the move."

    if ex > lx or (ex == lx and ex_cost > lx_cost):
        exit_advice = "exit later"
        exit_detail = (
            f"Early exits dominate ({ex} early, {lx} late; missed ${ex_cost:.2f}). "
            f"Give this coin {exit_horizon} min to rebound before closing."
        )
    elif lx > ex or (lx == ex and lx_cost > ex_cost):
        exit_advice = "exit sooner"
        exit_detail = (
            f"Late exits dominate ({lx} late, {ex} early; give-back ${lx_cost:.2f}). "
            f"Exit near the coin's own peak; do not wait {exit_horizon} min on a fade."
        )
    else:
        exit_advice = "no exit sample yet"
        exit_detail = f"No judged losing exit timing yet; default rebound window {exit_horizon} min."

    role_note = (
        f"{coin} is {rotation_class} (24h {trend:+.2f}%, typical 24m move {speed:.2f}%, "
        f"speed x{speed_factor:.2f})."
        if pace.get("available") else f"{coin} has no recent 1m pace data."
    )
    return {
        "rotation_class": rotation_class,
        "speed_vs_global_median": round(speed_factor, 3),
        "entry_progress_cutoff": round(cutoff, 2),
        "exit_rebound_window_min": exit_horizon,
        "best_entry_timing": entry_advice,
        "entry_detail": entry_detail,
        "best_exit_timing": exit_advice,
        "exit_detail": exit_detail,
        "rotation_note": role_note,
    }


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(f"file:{BARS_DB}?mode=ro", uri=True)
    con.execute("PRAGMA busy_timeout=10000")

    bot_trips = read_bot_losing_trips()
    racer_trips, racer_closed = read_racer_losing_trips()
    losing = bot_trips + racer_trips

    records = []
    for t in losing:
        timing = judge_trade(con, t["pair"], t["entry_ts"], t["exit_ts"],
                             t["entry_price"], t["exit_price"], t["quantity"])
        rec = dict(t)
        rec.update(timing)
        rec["entry_cost_usd"] = round(
            timing.get("late_entry_cost_usd", 0.0)
            if rec.get("entry_timing") == "late" else
            timing.get("early_entry_cost_usd", 0.0), 2)
        rec["exit_cost_usd"] = round(
            timing.get("early_exit_cost_usd", 0.0)
            if rec.get("exit_timing") == "early" else
            timing.get("late_exit_cost_usd", 0.0), 2)
        records.append(rec)
    records.sort(key=lambda r: (r.get("exit_ts") or 0, r.get("record_id") or ""))

    record_text = "".join(json.dumps(rec, default=str) + "\n"
                          for rec in records)
    _atomic_write_text(RECORD_PATH, record_text)

    # Tally per coin.
    coins = sorted({r["coin"] for r in records})
    paces = {c: coin_pace(con, c) for c in coins}
    speeds = [p["typical_24m_move_pct"] for p in paces.values()
              if p.get("available") and p.get("typical_24m_move_pct")]
    median_speed = statistics.median(speeds) if speeds else 1.0

    by_coin = {}
    for coin in coins:
        recs = [r for r in records if r["coin"] == coin]
        judged = [r for r in recs if r.get("judged")]
        unjudged = [r for r in recs if not r.get("judged")]
        tally = {
            "trades": len(judged),
            "unjudged": len(unjudged),
            "late_entries": {
                "count": sum(1 for r in judged if r["entry_timing"] == "late"),
                "cost_usd": round(sum(r["late_entry_cost_usd"] for r in judged
                                      if r["entry_timing"] == "late"), 2),
            },
            "early_entries": {
                "count": sum(1 for r in judged if r["entry_timing"] == "early"),
                "cost_usd": round(sum(r["early_entry_cost_usd"] for r in judged
                                      if r["entry_timing"] == "early"), 2),
            },
            "early_exits": {
                "count": sum(1 for r in judged if r["exit_timing"] == "early"),
                "cost_usd": round(sum(r["early_exit_cost_usd"] for r in judged
                                      if r["exit_timing"] == "early"), 2),
            },
            "late_exits": {
                "count": sum(1 for r in judged if r["exit_timing"] == "late"),
                "cost_usd": round(sum(r["late_exit_cost_usd"] for r in judged
                                      if r["exit_timing"] == "late"), 2),
            },
            "net_result_usd": round(sum(float(r["net_result_usd"]) for r in recs), 2),
            "sources": dict(Counter(r["source"] for r in recs)),
            "pace": paces[coin],
        }
        tally["best_timing"] = best_timing_for_coin(coin, tally, paces[coin], median_speed)
        by_coin[coin] = tally

    # ── POP-UP -> PUSH GAP (Dec 27): per coin, from Scout's pick journal
    # (scout_alert_times.jsonl: pop-up time, push time at +push_move_pct
    # and the gap, or an unfilled pick with its peak move). It feeds the
    # same per-coin timing tally; nothing gates on it.
    alert_rows = read_alert_times(ALERT_TIMES_PATH)
    popup_to_push_by_coin = popup_to_push_stats(alert_rows)
    pick_timing_by_coin = pick_timing_plan(popup_to_push_by_coin)
    for _c, _stat in popup_to_push_by_coin.items():
        if _c in by_coin:
            by_coin[_c]["popup_to_push"] = _stat
            by_coin[_c]["pick_timing"] = pick_timing_by_coin.get(_c)

    unjudged_reasons = Counter(r.get("reason") or "unknown"
                               for r in records if not r.get("judged"))
    tally_doc = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "rules": {
            "entry_lookback_min": ENTRY_LOOKBACK_MIN,
            "entry_peak_window_min": ENTRY_PEAK_MIN,
            "late_progress_cutoff": LATE_PROGRESS,
            "near_peak_pct": NEAR_PEAK_PCT,
            "exit_lookahead_min": EXIT_LOOKAHEAD_MIN,
            "flat_band_pct": FLAT_BAND_PCT,
            "note": "Read-only on bot code and DB; the scanner reads this tally for per-coin entry and exit timing.",
            "popup_to_push": "gap_s = push time - pop-up time (seconds) per coin, from scout_alert_times.jsonl; feeds the per-coin pick timing twist (pop-up wait 0..120 s, push move x0.80..x1.20, neutral below 5 decided picks). Unfilled picks count as picker-early, never a contest loss.",
        },
        "sources": {
            "trading_bot": {
                "record": "Kraken bot trades table (Neon), read-only",
                "losing_trades_on_record": len(bot_trips),
            },
            "scout_racer": {
                "record": str(RACER_TRADES),
                "closed_trades_on_record": racer_closed,
                "losing_trades_on_record": len(racer_trips),
            },
        },
        "losing_trades_recorded": len(records),
        "judged": sum(1 for r in records if r.get("judged")),
        "unjudged": sum(1 for r in records if not r.get("judged")),
        "unjudged_reasons": dict(unjudged_reasons),
        "scout_picks": {
                "record": str(ALERT_TIMES_PATH),
                "rows": len(alert_rows),
            },
        "popup_to_push_by_coin": popup_to_push_by_coin,
        "pick_timing_by_coin": pick_timing_by_coin,
        "by_coin": by_coin,
    }
    _atomic_write_text(TALLY_PATH, json.dumps(tally_doc, indent=2))
    con.close()

    print(f"Wrote {RECORD_PATH} ({len(records)} losing trades)")
    print(f"Wrote {TALLY_PATH}")
    print(f"Judged {tally_doc['judged']} of {len(records)} losing trades; "
          f"racer closed={racer_closed} racer losing={len(racer_trips)}")
    print(f"{'coin':8} {'lateE':>5} {'cost':>7} {'earlyE':>6} {'cost':>7} "
          f"{'earlyX':>6} {'cost':>7} {'lateX':>5} {'cost':>7}  best entry / exit")
    for coin in sorted(by_coin, key=lambda c: (-by_coin[c]["trades"], c)):
        t = by_coin[coin]
        if t["trades"] == 0:
            continue
        b = t["best_timing"]
        print(f"{coin:8} {t['late_entries']['count']:5} {t['late_entries']['cost_usd']:7.2f} "
              f"{t['early_entries']['count']:6} {t['early_entries']['cost_usd']:7.2f} "
              f"{t['early_exits']['count']:6} {t['early_exits']['cost_usd']:7.2f} "
              f"{t['late_exits']['count']:5} {t['late_exits']['cost_usd']:7.2f}  "
              f"{b['best_entry_timing']} / {b['best_exit_timing']} "
              f"({b['rotation_class']})")


if __name__ == "__main__":
    main()
