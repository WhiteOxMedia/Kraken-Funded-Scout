"""Scanner timing feedback from the losing-trade timing tally.

Reads timing_audit/timing_tally.json (built by timing_audit/timing_tally.py)
and turns each coin's rotation-aware timing advice into scanner behaviour:

  Entry:
    - "enter earlier": block a buy that is already late.  The move has used
      at least the coin's own entry_progress_cutoff of its 24m move, or the
      price is within 0.5% of the move peak.  Wait for the next setup.
    - "enter later": block a buy that is still too early.  Require the move
      to show confirmation: progress >= 1 - cutoff (the coin's allowance).
  Exit:
    - "exit sooner": tighten the profit-guard trail by x0.65 so a coin that
      gives back profit is sold sooner.
    - "exit later": give the coin its exit_rebound_window_min rebound window
      before a non-critical exit closes.  Hard stop, death-floor, lost-row
      and GO BIG exits never wait.  A rebound above the trigger (+0.25%) or
      above entry cancels the pending exit.

Rotation aware: every limit comes from the coin's own entry in the tally
(rotation_class, speed, typical 24m move, 24h trend).  Coins with no judged
losing sample keep the scanner's normal rules (no change).

The scanner calls auto_refresh() from its exit pass and after a close.
The tally script runs in a background subprocess (same Python) with a lock
and a short throttle, so the tally stays current as trades close in the
bot, the Scout scanner, or the racer.  All reads fail open: a missing or
unreadable tally or bar file changes nothing.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TALLY_PATH = ROOT / "timing_audit" / "timing_tally.json"
TALLY_SCRIPT = ROOT / "timing_audit" / "timing_tally.py"
BARS_DB = ROOT / "ohlcv_cache.db"
TRADES_FILE = ROOT / "contest_trades.jsonl"
REFRESH_LOG = ROOT / "logs" / "timing_refresh.log"
LOCK_PATH = ROOT / "timing_audit" / ".refresh.lock"
LAST_REFRESH_PATH = ROOT / "timing_audit" / ".last_refresh"

ENTRY_LOOKBACK_MIN = 24
NEAR_PEAK_PCT = 0.005
MIN_SPAN_PCT = 0.15
STALE_BAR_MIN = 10.0
REFRESH_MIN_INTERVAL_S = 20.0
REFRESH_MAX_AGE_S = 300.0
REFRESH_TIMEOUT_S = 180.0

_TALLY_CACHE = {"mtime": None, "doc": None}
_TALLY_LOCK = threading.Lock()
_REFRESH_STATE = {"inflight": False}
_REFRESH_LOCK = threading.Lock()

_NEUTRAL_PLAN = {
    "available": False,
    "trades": 0,
    "advice_entry": "no entry sample yet",
    "advice_exit": "no exit sample yet",
    "rotation_class": "unknown",
    "speed_vs_global_median": 1.0,
    "entry_progress_cutoff": 0.65,
    "exit_rebound_window_min": 30,
    "typical_24m_move_pct": None,
    "trend_24h_pct": None,
    "entry_enabled": False,
    "exit_sooner": False,
    "exit_later": False,
    "trail_mult": 1.0,
    "exit_delay_min": 0,
    "generated_at": None,
}


def coin_of(pair: str | None) -> str:
    return str(pair or "").split("/")[0].strip().upper()


def _now_ts(now=None) -> float:
    if now is None:
        return time.time()
    if isinstance(now, datetime):
        return now.timestamp()
    return float(now)


def _parse_iso_ts(value) -> float | None:
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return None


def load_tally() -> dict:
    """Read timing_tally.json, cached by file mtime.  Fail-open {}."""
    try:
        mtime = TALLY_PATH.stat().st_mtime
    except OSError:
        return {}
    with _TALLY_LOCK:
        if _TALLY_CACHE["mtime"] == mtime and _TALLY_CACHE["doc"] is not None:
            return _TALLY_CACHE["doc"]
        try:
            doc = json.loads(TALLY_PATH.read_text(encoding="utf-8"))
            if not isinstance(doc, dict):
                doc = {}
        except Exception:
            return {}
        _TALLY_CACHE["mtime"] = mtime
        _TALLY_CACHE["doc"] = doc
        return doc


def coin_plan(pair_or_coin: str | None, now=None) -> dict:
    """Rotation-aware timing plan for one coin from the current tally."""
    coin = coin_of(pair_or_coin)
    plan = dict(_NEUTRAL_PLAN)
    plan["coin"] = coin
    doc = load_tally()
    plan["generated_at"] = doc.get("generated_at")
    if not coin:
        return plan
    by_coin = doc.get("by_coin") or {}
    entry = by_coin.get(coin) or by_coin.get(f"{coin}/USD")
    if not isinstance(entry, dict):
        return plan
    try:
        judged = int(entry.get("trades") or 0)
    except (TypeError, ValueError):
        judged = 0
    pace = entry.get("pace") or {}
    if isinstance(pace, dict) and pace.get("available"):
        plan["typical_24m_move_pct"] = pace.get("typical_24m_move_pct")
        plan["trend_24h_pct"] = pace.get("trend_24h_pct")
    if judged <= 0:
        return plan
    bt = entry.get("best_timing") or {}
    if not isinstance(bt, dict):
        return plan
    adv_e = str(bt.get("best_entry_timing") or "")
    adv_x = str(bt.get("best_exit_timing") or "")
    try:
        cutoff = float(bt.get("entry_progress_cutoff") or 0.65)
    except (TypeError, ValueError):
        cutoff = 0.65
    cutoff = max(0.30, min(0.90, cutoff))
    try:
        window = int(round(float(bt.get("exit_rebound_window_min") or 30)))
    except (TypeError, ValueError):
        window = 30
    window = max(10, min(120, window))
    try:
        speed = float(bt.get("speed_vs_global_median") or 1.0)
    except (TypeError, ValueError):
        speed = 1.0
    plan.update({
        "available": True,
        "trades": judged,
        "advice_entry": adv_e,
        "advice_exit": adv_x,
        "rotation_class": str(bt.get("rotation_class") or "flat"),
        "speed_vs_global_median": round(speed, 3),
        "entry_progress_cutoff": round(cutoff, 2),
        "exit_rebound_window_min": window,
        "entry_enabled": adv_e in ("enter earlier", "enter later"),
        "exit_sooner": adv_x == "exit sooner",
        "exit_later": adv_x == "exit later",
        "trail_mult": 0.65 if adv_x == "exit sooner" else (1.30 if adv_x == "exit later" else 1.0),
        "exit_delay_min": window if adv_x == "exit later" else 0,
    })
    return plan


def _bar_state(coin: str, price: float | None = None, now=None) -> dict | None:
    """Current 24m move progress for a coin from collected 1m bars."""
    if not coin:
        return None
    now_ts = _now_ts(now)
    try:
        con = sqlite3.connect(f"file:{BARS_DB}?mode=ro", uri=True, timeout=4)
    except Exception:
        return None
    try:
        con.execute("PRAGMA busy_timeout=4000")
        rows = con.execute(
            "select ts, high, low, close from ohlcv1m where pair=? "
            "order by ts desc limit ?",
            (f"{coin}USD", ENTRY_LOOKBACK_MIN + 12),
        ).fetchall()
    except Exception:
        rows = []
    finally:
        con.close()
    rows = [r for r in rows if r and r[1] is not None and r[2] is not None]
    if len(rows) < 10:
        return None
    rows.reverse()
    last_ts = float(rows[-1][0])
    if last_ts > 1e11:          # milliseconds guard
        last_ts /= 1000.0
    age_min = (now_ts - last_ts) / 60.0
    if age_min > STALE_BAR_MIN or age_min < -5.0:
        return None
    try:
        live = float(price or 0.0)
    except (TypeError, ValueError):
        live = 0.0
    if live <= 0:
        live = float(rows[-1][3] or 0.0)
    if live <= 0:
        return None
    # Completed bars before the latest minute: the same 24m lookback the
    # tally uses (24 bars before the entry minute).
    pre = rows[:-1][-ENTRY_LOOKBACK_MIN:] if len(rows) > 1 else rows
    if len(pre) < 6:
        return None
    start_idx = min(range(len(pre)), key=lambda i: float(pre[i][2]))
    start_px = float(pre[start_idx][2])
    if start_px <= 0:
        return None
    window = pre[start_idx:] + [rows[-1]]
    peak_px = max([float(r[1]) for r in window] + [live])
    span = peak_px - start_px
    progress = (live - start_px) / span if span > 0 else 0.5
    progress = max(0.0, min(1.0, progress))
    span_pct = (span / start_px * 100.0) if start_px > 0 else 0.0
    return {
        "price": live,
        "start_px": start_px,
        "peak_px": peak_px,
        "progress": progress,
        "span_pct": span_pct,
        "move_24m_pct": (live / start_px - 1.0) * 100.0 if start_px > 0 else 0.0,
        # The 0.5% peak band only means "late" when the move itself is wider
        # than the band; on a tiny 0.3% range every price would look near-peak.
        "near_peak": (span_pct >= NEAR_PEAK_PCT * 100.0
                      and live >= peak_px * (1.0 - NEAR_PEAK_PCT)),
        "bar_age_min": round(age_min, 2),
        "bars": len(rows),
    }


def entry_check(pair: str, price: float | None = None, now=None) -> dict:
    """Judge a buy against the coin's timing tally.

    Returns {"allow": bool, "action": str, "adjusted": bool, "detail": str,
             "reason": str, "plan": dict, "state": dict|None}.
    Fail-open when the tally has no judged sample or bars are not fresh.
    """
    plan = coin_plan(pair, now)
    out = {"allow": True, "action": "allow", "adjusted": False,
           "detail": "", "reason": "", "plan": plan, "state": None}
    if not plan.get("entry_enabled"):
        return out
    coin = plan["coin"]
    state = _bar_state(coin, price, now)
    out["state"] = state
    if not state:
        out["detail"] = f"{coin} timing: no fresh 1m bars — fail-open"
        return out
    typ = plan.get("typical_24m_move_pct")
    typ_txt = f"{float(typ):.2f}%" if isinstance(typ, (int, float)) else "n/a"
    rc = plan["rotation_class"]
    cutoff = plan["entry_progress_cutoff"]
    prog = state["progress"]
    if state["span_pct"] < MIN_SPAN_PCT:
        out["detail"] = (f"{coin} timing ({rc}): 24m move {state['span_pct']:.2f}% "
                         f"is below the {MIN_SPAN_PCT:.2f}% move floor — no timing change")
        return out
    if plan["advice_entry"] == "enter earlier":
        if prog >= cutoff or state["near_peak"]:
            why = (f"late entry — {coin} used {prog * 100:.0f}% of its 24m move "
                   f"(cutoff {cutoff * 100:.0f}%), 24m move {state['move_24m_pct']:+.2f}% "
                   f"vs coin typical {typ_txt}; rotation {rc}"
                   + ("; price within 0.5% of the move peak" if state["near_peak"] else "")
                   + ". Tally says enter earlier; wait for the next setup.")
            out.update({"allow": False, "action": "block", "adjusted": True,
                        "reason": why, "detail": why})
            return out
        out.update({"adjusted": True,
                    "detail": (f"{coin} timing ({rc}): progress {prog * 100:.0f}% "
                               f"below the {cutoff * 100:.0f}% late cutoff — allow")})
        return out
    if plan["advice_entry"] == "enter later":
        confirm = max(0.15, round(1.0 - cutoff, 2))
        if prog < confirm:
            why = (f"early entry — {coin} is only at {prog * 100:.0f}% of its 24m move "
                   f"(needs {confirm * 100:.0f}% confirmation; cutoff {cutoff * 100:.0f}%), "
                   f"24m move {state['move_24m_pct']:+.2f}% vs coin typical {typ_txt}; "
                   f"rotation {rc}. Tally says enter later; wait for confirmation.")
            out.update({"allow": False, "action": "block", "adjusted": True,
                        "reason": why, "detail": why})
            return out
        out.update({"adjusted": True,
                    "detail": (f"{coin} timing ({rc}): progress {prog * 100:.0f}% "
                               f"confirmed past {confirm * 100:.0f}% — allow")})
        return out
    return out


def trail_factor(pair: str, now=None) -> float:
    """Multiplier for the profit-guard trail: <1 sooner, >1 later, 1 none."""
    plan = coin_plan(pair, now)
    if not plan.get("available"):
        return 1.0
    try:
        return max(0.5, min(1.5, float(plan.get("trail_mult") or 1.0)))
    except (TypeError, ValueError):
        return 1.0


def apply_trail_factor(pair: str, trail_pct: float, now=None) -> float:
    """Apply the coin's timing trail multiplier to a trail width (%)."""
    try:
        base = float(trail_pct)
    except (TypeError, ValueError):
        return trail_pct
    mult = trail_factor(pair, now)
    if abs(mult - 1.0) < 1e-6:
        return trail_pct
    return max(0.2, round(base * mult, 3))


def clear_exit_pending(w: dict) -> bool:
    """Drop a stored rebound wait when the exit condition cleared."""
    if isinstance(w, dict) and w.get("timing_exit_pending") is not None:
        try:
            del w["timing_exit_pending"]
        except Exception:
            w["timing_exit_pending"] = None
        return True
    return False


_BYPASS_WORDS = (
    "stopped out", "hard stop", "hard-stop", "death-line", "death line",
    "death floor", "watch lost", "lost this row", "no breakout",
)


def exit_timing_check(pair: str, w: dict, live: float, entry: float,
                      high: float, reason: str, now=None,
                      hard_stop: bool = False,
                      floor_exit: bool = False) -> dict:
    """Apply the coin's exit-timing advice to a wanted exit.

    Only "exit later" delays a non-critical exit, for the coin's own
    rebound window.  "exit sooner" acts through trail_factor().  Returns
    {"allow": bool, "action": str, "detail": str, "pending_changed": bool}.
    """
    plan = coin_plan(pair, now)
    out = {"allow": True, "action": "allow", "detail": "",
           "pending_changed": False, "plan": plan}
    if not plan.get("exit_later"):
        if clear_exit_pending(w):
            out["pending_changed"] = True
        return out
    if hard_stop or floor_exit or w.get("go_big"):
        if clear_exit_pending(w):
            out["pending_changed"] = True
        return out
    src = str(w.get("source") or "").lower()
    if "racer" in src or w.get("racer_key"):
        if clear_exit_pending(w):
            out["pending_changed"] = True
        return out
    why = str(reason or "").lower()
    if any(word in why for word in _BYPASS_WORDS):
        if clear_exit_pending(w):
            out["pending_changed"] = True
        return out
    now_ts = _now_ts(now)
    try:
        live = float(live or 0.0)
        entry = float(entry or 0.0)
    except (TypeError, ValueError):
        return out
    if live <= 0 or entry <= 0:
        return out
    # The tally reads losing trades.  A profitable exit is a bank (goal or
    # trail take), not the early loss sale this advice is about: never delay it.
    if live >= entry:
        if clear_exit_pending(w):
            out["pending_changed"] = True
        return out
    window_min = int(plan.get("exit_rebound_window_min") or 30)
    pending = w.get("timing_exit_pending")
    if not isinstance(pending, dict):
        w["timing_exit_pending"] = {
            "since": now_ts,
            "price": live,
            "reason": str(reason or "")[:180],
            "window_min": window_min,
            "coin": plan["coin"],
            "rotation_class": plan["rotation_class"],
        }
        out.update({
            "allow": False, "action": "delay", "pending_changed": True,
            "detail": (f"{plan['coin']} timing ({plan['rotation_class']}): exit later — "
                       f"wait up to {window_min} min for a rebound from ${live:.6g} "
                       f"before closing ({str(reason or 'exit signal')[:90]})"),
        })
        return out
    try:
        since = float(pending.get("since") or now_ts)
        trigger_px = float(pending.get("price") or live)
    except (TypeError, ValueError):
        del w["timing_exit_pending"]
        out.update({"allow": True, "pending_changed": True})
        return out
    if live >= trigger_px * 1.0025 or live >= entry:
        del w["timing_exit_pending"]
        out.update({
            "allow": False, "action": "rebound_hold", "pending_changed": True,
            "detail": (f"{plan['coin']} timing ({plan['rotation_class']}): rebound to "
                       f"${live:.6g} from ${trigger_px:.6g} (entry ${entry:.6g}) — "
                       f"exit signal cleared"),
        })
        return out
    waited_min = (now_ts - since) / 60.0
    if waited_min < window_min:
        out.update({
            "allow": False, "action": "delay", "pending_changed": False,
            "detail": (f"{plan['coin']} timing ({plan['rotation_class']}): exit later — "
                       f"rebound wait {waited_min:.1f}/{window_min} min; "
                       f"price ${live:.6g} vs trigger ${trigger_px:.6g}"),
        })
        return out
    del w["timing_exit_pending"]
    out.update({
        "allow": True, "action": "delay_expired", "pending_changed": True,
        "detail": (f"{plan['coin']} timing ({plan['rotation_class']}): rebound wait "
                   f"spent ({waited_min:.0f}/{window_min} min) — exit proceeds"),
    })
    return out


# ── Tally refresh: keep timing_tally.json current as trades close ────────
def _tally_age_s(now=None) -> float | None:
    now_ts = _now_ts(now)
    try:
        mtime = TALLY_PATH.stat().st_mtime
    except OSError:
        return None
    return max(0.0, now_ts - mtime)


def _trades_mtime() -> float:
    try:
        return TRADES_FILE.stat().st_mtime
    except OSError:
        return 0.0


def _tally_generated_ts() -> float | None:
    doc = load_tally()
    ts = _parse_iso_ts(doc.get("generated_at"))
    if ts is not None:
        return ts
    try:
        return TALLY_PATH.stat().st_mtime
    except OSError:
        return None


def _refresh_is_due(now=None, force: bool = False) -> bool:
    now_ts = _now_ts(now)
    try:
        last = LAST_REFRESH_PATH.stat().st_mtime
    except OSError:
        last = 0.0
    if last and (now_ts - last) < REFRESH_MIN_INTERVAL_S:
        return False
    age = _tally_age_s(now_ts)
    if age is None:
        return True
    if force:
        return True
    if age >= REFRESH_MAX_AGE_S:
        return True
    gen = _tally_generated_ts()
    tm = _trades_mtime()
    if gen is not None and tm > gen + 1.0:
        return True
    return False


def _spawn_refresh() -> bool:
    with _REFRESH_LOCK:
        if _REFRESH_STATE["inflight"]:
            return False
        now_ts = time.time()
        try:
            if LOCK_PATH.exists():
                lock_age = now_ts - LOCK_PATH.stat().st_mtime
                if lock_age < REFRESH_TIMEOUT_S:
                    return False
                LOCK_PATH.unlink(missing_ok=True)
            fd = os.open(str(LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, str(os.getpid()).encode("ascii", "ignore"))
            finally:
                os.close(fd)
        except Exception:
            return False
        _REFRESH_STATE["inflight"] = True

    def _run():
        try:
            REFRESH_LOG.parent.mkdir(parents=True, exist_ok=True)
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            with open(REFRESH_LOG, "a", encoding="utf-8") as fh:
                fh.write(f"[{datetime.now(timezone.utc).isoformat()}] "
                         f"timing refresh start pid={os.getpid()}\n")
                fh.flush()
                proc = subprocess.run(
                    [sys.executable, str(TALLY_SCRIPT)],
                    cwd=str(ROOT), stdout=fh, stderr=subprocess.STDOUT,
                    timeout=REFRESH_TIMEOUT_S, creationflags=creationflags,
                )
                fh.write(f"[{datetime.now(timezone.utc).isoformat()}] "
                         f"timing refresh done exit={proc.returncode}\n")
            LAST_REFRESH_PATH.write_text(str(time.time()), encoding="utf-8")
        except Exception as exc:
            try:
                with open(REFRESH_LOG, "a", encoding="utf-8") as fh:
                    fh.write(f"[{datetime.now(timezone.utc).isoformat()}] "
                             f"timing refresh failed: {exc}\n")
            except Exception:
                pass
        finally:
            try:
                LOCK_PATH.unlink(missing_ok=True)
            except Exception:
                pass
            with _REFRESH_LOCK:
                _REFRESH_STATE["inflight"] = False

    threading.Thread(target=_run, name="timing-tally-refresh",
                     daemon=True).start()
    return True


def auto_refresh(now=None, force: bool = False) -> bool:
    """Start a background tally refresh when stale or a trade file moved."""
    try:
        if not _refresh_is_due(now, force=force):
            return False
        return _spawn_refresh()
    except Exception:
        return False


def notify_close(pair: str | None = None) -> None:
    """A trade closed: refresh the tally in the background (throttled)."""
    auto_refresh(force=True)


def report_lines() -> list[str]:
    """Human-readable plan for every coin in the current tally."""
    doc = load_tally()
    by_coin = doc.get("by_coin") or {}
    lines = [
        f"timing_tally generated_at={doc.get('generated_at')} "
        f"judged={doc.get('judged')} losing={doc.get('losing_trades_recorded')}",
        f"{'coin':8} {'entry':14} {'cutoff':>6} {'exit':14} {'window':>6} "
        f"{'trail':>5} {'rotation':12} what the scanner does",
    ]
    for coin in sorted(by_coin):
        entry = by_coin[coin]
        if not isinstance(entry, dict) or int(entry.get("trades") or 0) <= 0:
            continue
        plan = coin_plan(coin)
        acts = []
        if plan["entry_enabled"] and plan["advice_entry"] == "enter earlier":
            acts.append(f"block buys past {plan['entry_progress_cutoff'] * 100:.0f}% progress or at peak")
        elif plan["entry_enabled"] and plan["advice_entry"] == "enter later":
            confirm = max(0.15, round(1.0 - plan["entry_progress_cutoff"], 2))
            acts.append(f"block buys below {confirm * 100:.0f}% progress (wait for confirmation)")
        else:
            acts.append("no entry change")
        if plan["exit_sooner"]:
            acts.append(f"trail x{plan['trail_mult']:.2f} (exit sooner)")
        elif plan["exit_later"]:
            acts.append(f"delay non-critical exits up to {plan['exit_delay_min']} min for a rebound")
        else:
            acts.append("no exit change")
        lines.append(
            f"{coin:8} {plan['advice_entry']:14} {plan['entry_progress_cutoff']:6.2f} "
            f"{plan['advice_exit']:14} {plan['exit_rebound_window_min']:6d} "
            f"x{plan['trail_mult']:4.2f} {plan['rotation_class']:12} " + "; ".join(acts)
        )
    return lines


if __name__ == "__main__":
    for line in report_lines():
        print(line)
