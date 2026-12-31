"""Paper-only forward test for rule 71 with all six console dials ON.

Live rule 71 stays suspended in racer_suspend.json.  This runner calls
racer_live.scan_once with isolated state, a paper account, no phone pushes,
no live contest ledger writes and no live watch writes.  It reads the live
1m cache and the live dial files, and records entries, exits, the paper
balance and the live dial inputs in paper_forward/rule71/.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "paper_forward" / "rule71"
CONFIG_PATH = ROOT / "racer_config.json"
LIVE_SUSPEND_PATH = ROOT / "racer_suspend.json"
PAPER_STATE = OUT / "racer_state.json"
PAPER_ACCOUNT = OUT / "paper_account.json"
PAPER_LEDGER = OUT / "paper_trades.jsonl"
PAPER_EVENTS = OUT / "paper_events.jsonl"
PAPER_STATUS = OUT / "status.json"
PAPER_CLOSES = OUT / "contest_trades.jsonl"
PAPER_KNOB_LOG = OUT / "knob_log.jsonl"
PAPER_SNAPSHOT = OUT / "rule_snapshot.json"
PAPER_SUSPEND = OUT / "paper_suspend.json"
PAPER_PUSH_SENT = OUT / "push_sent.json"
PAPER_HB = OUT / "paper_forward.hb"
PAPER_LOG = OUT / "paper_forward.log"
LOCK_PORT = 48731
LOCK_NAME = "Global\\Rule71PaperForward"
_LOCK_SOCK = None
_LOCK_HANDLE = None

START_BALANCE = 1000.0
TARGET_BALANCE = 1120.0
FLOOR_BALANCE = 970.0
MIN_DAYS = 14.0
MIN_ROTATIONS = 20
DIALS = (
    "gate_quality_wired",
    "payer_ratio_wired",
    "burial_alpha_wired",
    "stalled_exit_wired",
    "tide_state_wired",
    "capture_ratio_wired",
)
SNAPSHOT_EVERY_S = 300.0
LOOP_S = 15.0

_LOG_READY = False
_LAST_SNAPSHOT = {"ts": 0.0, "doc": None}
_LAST_EVENT_SNAP = {"ts": 0.0}
_LAST_DIAL_WARN = {"key": "", "ts": 0.0}

import plate_wiring  # noqa: E402
import overwatch_gate_learning as gl  # noqa: E402
import contest_account as ca  # noqa: E402
import racer_live as rl  # noqa: E402


def _iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(
        time.time() if ts is None else float(ts), timezone.utc
    ).isoformat(timespec="seconds")


def _raw_iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(
        time.time() if ts is None else float(ts), timezone.utc
    ).isoformat()


def _write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, default=str) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, separators=(",", ":"), default=str) + "\n")


def _pid_alive(pid: int) -> bool:
    try:
        r = subprocess.run(
            ["tasklist", "/FI", f"PID eq {int(pid)}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=5)
        return str(int(pid)) in (r.stdout or "")
    except Exception:
        return False


def _acquire_lock() -> bool:
    global _LOCK_SOCK, _LOCK_HANDLE
    OUT.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = k32.CreateMutexW(None, False, LOCK_NAME)
        if not handle:
            return False
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            k32.CloseHandle(handle)
            logging.getLogger().warning(
                "rule71 paper forward already running (mutex %s) — exiting",
                LOCK_NAME)
            return False
        _LOCK_HANDLE = handle
        return True
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
        s.listen(1)
    except OSError:
        s.close()
        logging.getLogger().warning(
            "rule71 paper forward already running (lock port %s) — exiting",
            LOCK_PORT)
        return False
    _LOCK_SOCK = s
    return True


def _release_lock() -> None:
    global _LOCK_SOCK, _LOCK_HANDLE
    if _LOCK_HANDLE is not None:
        try:
            import ctypes
            ctypes.WinDLL("kernel32").CloseHandle(_LOCK_HANDLE)
        except Exception:
            pass
        _LOCK_HANDLE = None
    try:
        if _LOCK_SOCK is not None:
            _LOCK_SOCK.close()
    except OSError:
        pass
    _LOCK_SOCK = None


def _beat() -> None:
    try:
        PAPER_HB.parent.mkdir(parents=True, exist_ok=True)
        PAPER_HB.write_text(str(time.time()), encoding="ascii")
    except OSError:
        pass


def _setup() -> None:
    global _LOG_READY
    OUT.mkdir(parents=True, exist_ok=True)
    os.environ["SCOUT_RACER_STATE_FILE"] = str(PAPER_STATE)
    os.environ["SCOUT_RACER_CONFIG"] = str(CONFIG_PATH)
    os.environ["SCOUT_RACER_SUSPEND_FILE"] = str(PAPER_SUSPEND)
    os.environ["SCOUT_RACER_LOG_FILE"] = str(PAPER_LOG)
    os.environ["SCOUT_RACER_HB_FILE"] = str(PAPER_HB)
    os.environ["SCOUT_PUSH_SENT_FILE"] = str(PAPER_PUSH_SENT)
    # LEARNER + RULES6 ISOLATION (Dec 31): the paper runner used to read the
    # live rules6 and survival-guard files and wrote no learner state at all.
    # Every state path now points inside paper_forward/rule71/.
    os.environ["SCOUT_RULES6_STATE"] = str(OUT / "contest_rules6_state.json")
    os.environ["SCOUT_RULES6_JOURNAL"] = str(OUT / "contest_rules6_journal.jsonl")
    os.environ["SCOUT_CONTEST_WATCH_FILE"] = str(OUT / "contest_watch.json")
    os.environ["SCOUT_TRADE_OPEN_FILE"] = str(OUT / "trade_open.json")
    os.environ["SCOUT_CONSOLE_STATE"] = str(OUT / "console_state.json")
    os.environ["SCOUT_SURVIVAL_GUARD_STATE"] = str(OUT / "survival_guard_state.json")
    os.environ["SCOUT_OVERWATCH_STATE"] = str(OUT / "overwatch_state.json")
    os.environ["SCOUT_OVERWATCH_LEARNING"] = str(OUT / "overwatch_learning.json")
    os.environ["SCOUT_HINDSIGHT_LOG"] = str(OUT / "overwatch_hindsight.jsonl")
    os.environ["SCOUT_HINDSIGHT_CURSOR"] = str(OUT / "overwatch_hindsight_cursor.json")
    os.environ["SCOUT_PROFIT_GUARD_STATE"] = str(OUT / "profit_guard_state.json")
    os.environ["SCOUT_META_STATE"] = str(OUT / "meta_layers_state.json")
    os.environ["SCOUT_DISCIPLINE_STATE"] = str(OUT / "discipline_state.json")
    os.environ["SCOUT_DISCIPLINE_SUPPRESSIONS"] = str(OUT / "popup_suppressions.jsonl")
    os.environ["SCOUT_DISCIPLINE_VOICE"] = str(OUT / "voice_log.jsonl")
    os.environ["SCOUT_GATE_LEARNING_STATE"] = str(OUT / "overwatch_gate_learning.json")
    os.environ["SCOUT_GATE_DECISIONS"] = str(OUT / "overwatch_gate_decisions.jsonl")
    os.environ["SCOUT_GATE_RULES"] = str(OUT / "overwatch_gate_rules.json")
    os.environ["SCOUT_CLIMB_RULES"] = str(OUT / "climb_rules.json")
    os.environ["SCOUT_GATE_TELEMETRY"] = str(OUT / "gate_telemetry.jsonl")
    os.environ["SCOUT_GATE_LEDGERS"] = str(OUT / "popup_suppressions.jsonl")
    os.environ["SCOUT_AUTO_ADJUST_DIR"] = str(OUT / "auto_adjust")
    os.environ["SCOUT_KNOB_LOG"] = str(PAPER_KNOB_LOG)
    os.environ["SCOUT_LIVE_TRADES_FILE"] = str(PAPER_CLOSES)
    os.environ["SCOUT_CONTEST_TRADES_FILE"] = str(PAPER_CLOSES)
    os.environ["SCOUT_POPUPS_FILE"] = str(OUT / "popups.jsonl")
    # modules imported before _setup keep their frozen paths: re-pin them
    ca.STATE_FILE = PAPER_ACCOUNT
    ca.TRADES_FILE = PAPER_CLOSES
    gl.STATE_PATH = OUT / "overwatch_gate_learning.json"
    gl.DECISIONS_PATH = OUT / "overwatch_gate_decisions.jsonl"
    gl.RULES_PATH = OUT / "overwatch_gate_rules.json"
    gl.TELEMETRY_PATH = OUT / "gate_telemetry.jsonl"
    gl.LEDGER_PATHS = (OUT / "popup_suppressions.jsonl",)
    gl.CLIMB_RULES_PATH = OUT / "climb_rules.json"
    if not PAPER_SUSPEND.exists():
        _write_json(PAPER_SUSPEND, {
            "suspended": False,
            "label": "rule 71 paper-only forward test",
            "note": "Live racer_suspend.json is separate and stays true.",
        })
    if not _LOG_READY:
        rl._setup_logging()
        logging.getLogger().info(
            "rule71 paper forward: isolated folder %s; live suspension untouched",
            OUT)
        _LOG_READY = True


def _live_suspended() -> bool:
    doc = _read_json(LIVE_SUSPEND_PATH, {}) or {}
    return bool(isinstance(doc, dict) and doc.get("suspended"))


def _load_account() -> dict:
    doc = _read_json(PAPER_ACCOUNT, None)
    if isinstance(doc, dict) and float(doc.get("current_balance") or 0) > 0:
        return doc
    doc = {
        "tier": 1000,
        "current_balance": START_BALANCE,
        "contest_size": START_BALANCE,
        "start_balance": START_BALANCE,
        "target": TARGET_BALANCE,
        "floor": FLOOR_BALANCE,
        "peak_balance": START_BALANCE,
        "min_balance": START_BALANCE,
        "created_at": _iso(),
    }
    _write_json(PAPER_ACCOUNT, doc)
    return doc


def _paper_account_state() -> dict:
    return _load_account()


def _dials_snapshot(now: float, force: bool = False) -> dict:
    global _LAST_SNAPSHOT
    if (not force and _LAST_SNAPSHOT.get("doc") is not None
            and now - float(_LAST_SNAPSHOT.get("ts") or 0.0) < SNAPSHOT_EVERY_S):
        return _LAST_SNAPSHOT["doc"]
    states = plate_wiring.dial_states()
    try:
        tune = gl.causal_tuning_inputs()
    except Exception as exc:
        tune = {"error": str(exc)}
    try:
        burial = gl.burial_alpha_multiplier()
    except Exception as exc:
        burial = {"error": str(exc)}
    try:
        capture = gl.live_capture_ratio()
    except Exception as exc:
        capture = {"error": str(exc)}
    try:
        tide = rl._tide_state_now()
    except Exception as exc:
        tide = f"error:{exc}"
    doc = {
        "at": _iso(now),
        "dials": states,
        "dials_all_on": all(bool(states.get(k)) for k in DIALS),
        "gate_quality": (tune.get("gate_quality") if isinstance(tune, dict)
                         else None),
        "payer_ratio": (tune.get("payer_ratio") if isinstance(tune, dict)
                        else None),
        "burial_alpha": burial,
        "capture_ratio": capture,
        "tide_state": tide,
        "live_rule71_suspended": _live_suspended(),
    }
    _LAST_SNAPSHOT = {"ts": float(now), "doc": doc}
    return doc


def _paper_record_entry(pos: dict, setting: dict) -> None:
    if pos.get("contest_entry_recorded"):
        return
    snap = _dials_snapshot(time.time())
    row = {
        "event": "entry",
        "at": _iso(),
        "mode": "paper_only",
        "trade_id": pos.get("trade_id"),
        "pair": pos.get("pair"),
        "coin": pos.get("coin"),
        "entry_ts": pos.get("entry_ts"),
        "entry_iso": _iso(float(pos.get("entry_ts") or 0)),
        "entry_price": pos.get("entry_price"),
        "signal_ts": pos.get("signal_ts"),
        "strength": pos.get("strength"),
        "notional": pos.get("notional"),
        "risk_usd": pos.get("risk_usd"),
        "balance_at_entry": pos.get("balance_at_entry"),
        "tide_state": pos.get("tide_state"),
        "tide_size_mult": pos.get("tide_size_mult"),
        "dials": snap.get("dials"),
        "dials_all_on": snap.get("dials_all_on"),
        "gate_quality": snap.get("gate_quality"),
        "payer_ratio": snap.get("payer_ratio"),
        "burial_alpha": snap.get("burial_alpha"),
        "capture_ratio": snap.get("capture_ratio"),
        "plan": pos.get("plan"),
    }
    _append_jsonl(PAPER_EVENTS, row)
    pos["contest_entry_recorded"] = True
    logging.getLogger().info(
        "paper ENTRY %s %s entry %.8f size $%.2f tide=%s",
        pos.get("trade_id"), pos.get("pair"), float(pos.get("entry_price") or 0),
        float(pos.get("notional") or 0), pos.get("tide_state") or "normal")


def _paper_record_close(pos: dict, setting: dict, now: float,
                        closed_by: str) -> None:
    setting = setting if isinstance(setting, dict) else {}
    if pos.get("contest_closed"):
        return
    legs = pos.get("exit_legs") or []
    total_frac = sum(float(x.get("frac") or 0.0) for x in legs)
    if total_frac <= 0:
        raise ValueError("paper racer close has no exit legs")
    exit_px = sum(float(x.get("price") or 0.0) * float(x.get("frac") or 0.0)
                  for x in legs) / total_frac
    entry = float(pos.get("entry_price") or 0)
    notional = float(pos.get("notional") or 0)
    gross, cost, net = ca.pnl_net_usd(entry, exit_px, notional,
                                      str(pos.get("pair") or ""))
    acct = _load_account()
    balance_before = float(acct.get("current_balance") or START_BALANCE)
    balance = balance_before + float(net)
    acct["current_balance"] = round(balance, 6)
    acct["contest_size"] = round(balance, 6)
    acct["peak_balance"] = round(max(float(acct.get("peak_balance") or balance),
                                     balance), 6)
    acct["min_balance"] = round(min(float(acct.get("min_balance") or balance),
                                    balance), 6)
    acct["updated_at"] = _iso(now)
    _write_json(PAPER_ACCOUNT, acct)
    held_min = max(0.0, (float(now) - float(pos.get("entry_ts") or now)) / 60.0)
    row = {
        "event": "exit",
        "at": _iso(now),
        "mode": "paper_only",
        "trade_id": pos.get("trade_id"),
        "pair": pos.get("pair"),
        "coin": pos.get("coin"),
        "entry_ts": pos.get("entry_ts"),
        "entry_iso": _iso(float(pos.get("entry_ts") or 0)),
        "entry_price": entry,
        "exit_price": round(exit_px, 10),
        "notional": notional,
        "pnl_gross": round(float(gross), 6),
        "cost_rt": round(float(cost), 6),
        "pnl_net": round(float(net), 6),
        "balance_before": round(balance_before, 6),
        "balance_after": round(balance, 6),
        "held_min": round(held_min, 1),
        "closed_by": closed_by,
        "exit_legs": legs,
        "steps_done": pos.get("steps_done") or [],
        "max_fav_move": pos.get("max_fav_move"),
        "stall_tightened": bool(pos.get("stall_tightened")),
        "tide_state": pos.get("tide_state"),
        "tide_size_mult": pos.get("tide_size_mult"),
        "dials": _dials_snapshot(now).get("dials"),
    }
    _append_jsonl(PAPER_EVENTS, row)
    _append_jsonl(PAPER_LEDGER, row)
    # RECORD ITS OWN CLOSE + FEED THE SAME LEARNERS AS LIVE (Dec 31).
    close_row = {
        "sold_at": _iso(now), "pair": pos.get("pair"), "entry": entry,
        "exit": round(exit_px, 10), "size": notional,
        "pnl_net": round(float(net), 6), "balance_after": round(balance, 6),
        "applied": True, "closed_by": f"racer_{closed_by}",
        "exit_reason": f"rule71 paper close ({closed_by})",
        "goal_pct": (float(setting.get("goal")) * 100.0
                     if isinstance(setting, dict) and setting.get("goal") is not None
                     else pos.get("goal_pct")),
        "source": "rule71_paper",
    }
    try:
        _append_jsonl(PAPER_CLOSES, close_row)
    except OSError:
        pass
    try:
        import live_learners as _ll
        _ll.after_close(
            trade_id=str(pos.get("trade_id") or ""),
            pair=str(pos.get("pair") or ""), net=float(net),
            balance=round(balance, 6), applied=True, row=close_row,
            watch={"pair": pos.get("pair"), "entry": entry,
                   "high": pos.get("high_px"),
                   "goal_pct": close_row.get("goal_pct")},
            source="rule71_paper", contest_size=balance,
            knob_log_path=PAPER_KNOB_LOG)
    except Exception as _ll_exc:
        logging.getLogger().debug("rule71 learner feed failed: %s", _ll_exc)
    pos["contest_closed"] = True
    pos["contest_close_balance"] = round(balance, 6)
    logging.getLogger().info(
        "paper EXIT %s %s net $%.2f balance $%.2f (%s)",
        pos.get("trade_id"), pos.get("pair"), float(net), balance, closed_by)


def _no_push(*_args, **_kwargs) -> None:
    return None


def _no_hook(*_args, **_kwargs) -> None:
    return None


def _install_patches() -> None:
    import background_scanner as bs
    rl._account_state = _paper_account_state
    rl._record_contest_entry = _paper_record_entry
    rl._record_contest_close = _paper_record_close
    rl._queue_push = _no_push
    bs.racer_trade_open = _no_hook
    bs.racer_watch_open = _no_hook
    bs.racer_watch_close = _no_hook


def _new_state(now: float, cfg: dict) -> dict:
    setting = cfg.get("active_setting") or {}
    rule_hash = rl._setting_hash(setting)
    con = rl._connect_ro()
    try:
        cutoff = rl._cutoff(now)
        cursors = {pair: rl._latest_closed_ts(con, pair, cutoff)
                   for pair in rl.COINS}
    finally:
        con.close()
    state = {
        "version": rl.STATE_VERSION,
        "rule_hash": rule_hash,
        "started_at": _iso(now),
        "plan_announced": False,
        "coin_cursor": cursors,
        "pending_signals": [],
        "open": [],
        "push_queue": [],
        "missed_signals": [],
        "suspended": None,
    }
    _write_json(PAPER_STATE, state)
    return state


def _trades_summary() -> dict:
    rows = []
    try:
        with open(PAPER_LEDGER, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError:
        pass
    nets = [float(r.get("pnl_net") or 0.0) for r in rows]
    wins = sum(1 for x in nets if x > 0)
    return {
        "closed_trades": len(rows),
        "wins": wins,
        "losses": sum(1 for x in nets if x < 0),
        "win_rate": round(wins / len(rows), 4) if rows else None,
        "net_pnl": round(sum(nets), 6),
    }


def _write_status(now: float, state: dict | None, action: str) -> dict:
    acct = _load_account()
    snap = _dials_snapshot(now)
    st_doc = _read_json(PAPER_STATE, {}) or {}
    started_s = st_doc.get("started_at") or acct.get("created_at")
    try:
        started_ts = datetime.fromisoformat(str(started_s)).timestamp()
    except (TypeError, ValueError):
        started_ts = now
    elapsed_s = max(0.0, float(now) - float(started_ts))
    elapsed_days = round(elapsed_s / 86400.0, 4)
    rotations = int(elapsed_s // 14400)
    summary = _trades_summary()
    starts = [r for r in _read_events() if r.get("event") == "start"]
    start_balance = float((starts[0] if starts else {}).get("start_balance")
                          or acct.get("start_balance") or START_BALANCE)
    balance = float(acct.get("current_balance") or start_balance)
    open_rows = []
    for p in (state or {}).get("open") or []:
        open_rows.append({
            "trade_id": p.get("trade_id"),
            "pair": p.get("pair"),
            "entry_ts": p.get("entry_ts"),
            "entry_price": p.get("entry_price"),
            "notional": p.get("notional"),
            "tide_state": p.get("tide_state"),
            "tide_size_mult": p.get("tide_size_mult"),
            "stall_tightened": bool(p.get("stall_tightened")),
            "remaining_frac": p.get("remaining_frac"),
        })
    status = {
        "schema": "rule71_paper_forward_v1",
        "mode": "paper_only",
        "rule": 71,
        "updated_at": _iso(now),
        "started_at": started_s,
        "elapsed_days": elapsed_days,
        "rotations_elapsed": rotations,
        "requirement": {
            "min_days": MIN_DAYS,
            "min_rotations": MIN_ROTATIONS,
            "ready_to_review": bool(elapsed_days >= MIN_DAYS
                                    or rotations >= MIN_ROTATIONS),
            "note": "review after 14 days or 20 completed 4h rotations",
        },
        "start_balance": round(start_balance, 6),
        "balance": round(balance, 6),
        "net_pnl": round(balance - start_balance, 6),
        "return_pct": round((balance / start_balance - 1.0) * 100.0, 4)
        if start_balance else 0.0,
        "peak_balance": acct.get("peak_balance"),
        "min_balance": acct.get("min_balance"),
        "target": acct.get("target"),
        "floor": acct.get("floor"),
        "open_positions": open_rows,
        "open_count": len(open_rows),
        "trades": summary,
        "dials": snap.get("dials"),
        "dials_all_on": snap.get("dials_all_on"),
        "live_rule71_suspended": snap.get("live_rule71_suspended"),
        "live_inputs": {
            "gate_quality": snap.get("gate_quality"),
            "payer_ratio": snap.get("payer_ratio"),
            "burial_alpha": snap.get("burial_alpha"),
            "capture_ratio": snap.get("capture_ratio"),
            "tide_state": snap.get("tide_state"),
        },
        "last_action": action,
        "files": {
            "state": str(PAPER_STATE),
            "account": str(PAPER_ACCOUNT),
            "trades": str(PAPER_LEDGER),
            "events": str(PAPER_EVENTS),
            "log": str(PAPER_LOG),
        },
    }
    _write_json(PAPER_STATUS, status)
    return status


def _read_events() -> list[dict]:
    out = []
    try:
        with open(PAPER_EVENTS, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    out.append(row)
    except OSError:
        pass
    return out


def _ensure_started(now: float, cfg: dict) -> None:
    if PAPER_STATE.exists() and PAPER_ACCOUNT.exists():
        return
    state = _new_state(now, cfg)
    acct = _load_account()
    setting = cfg.get("active_setting") or {}
    snap = _dials_snapshot(now, force=True)
    _write_json(PAPER_SNAPSHOT, {
        "rule": 71,
        "mode": "paper_only",
        "started_at": _iso(now),
        "rule_hash": rl._setting_hash(setting),
        "active_setting": setting,
        "tiers": cfg.get("tiers"),
        "dials": snap.get("dials"),
        "live_rule71_suspended": _live_suspended(),
        "start_balance": acct.get("current_balance"),
    })
    _append_jsonl(PAPER_EVENTS, {
        "event": "start",
        "at": _iso(now),
        "mode": "paper_only",
        "rule": 71,
        "rule_hash": state.get("rule_hash"),
        "start_balance": acct.get("current_balance"),
        "target": acct.get("target"),
        "floor": acct.get("floor"),
        "dials": snap.get("dials"),
        "dials_all_on": snap.get("dials_all_on"),
        "live_rule71_suspended": _live_suspended(),
        "requirement": {"min_days": MIN_DAYS,
                        "min_rotations": MIN_ROTATIONS},
    })


def run_once(now: float | None = None) -> dict:
    _setup()
    ts_now = time.time() if now is None else float(now)
    _beat()
    cfg = rl._load_config()
    _ensure_started(ts_now, cfg)
    _install_patches()
    snap = _dials_snapshot(ts_now)
    if not snap.get("dials_all_on"):
        missing = [k for k in DIALS if not (snap.get("dials") or {}).get(k)]
        key = ",".join(missing)
        if (_LAST_DIAL_WARN.get("key") != key
                or ts_now - float(_LAST_DIAL_WARN.get("ts") or 0.0) >= 300.0):
            logging.getLogger().warning(
                "rule71 paper forward: dials not all ON: %s", missing)
            _append_jsonl(PAPER_EVENTS, {
                "event": "dial_condition_warning",
                "at": _iso(ts_now), "missing": missing,
                "dials": snap.get("dials"),
            })
            _LAST_DIAL_WARN.update(key=key, ts=ts_now)
    state = rl.scan_once(config_path=CONFIG_PATH, state_path=PAPER_STATE,
                         db_path=rl.DB_PATH, now=ts_now, send_fn=None)
    if ts_now - float(_LAST_EVENT_SNAP.get("ts") or 0.0) >= SNAPSHOT_EVERY_S:
        _append_jsonl(PAPER_EVENTS, {
            "event": "snapshot",
            "at": _iso(ts_now),
            "mode": "paper_only",
            "dials": snap.get("dials"),
            "dials_all_on": snap.get("dials_all_on"),
            "gate_quality": snap.get("gate_quality"),
            "payer_ratio": snap.get("payer_ratio"),
            "burial_alpha": snap.get("burial_alpha"),
            "capture_ratio": snap.get("capture_ratio"),
            "tide_state": snap.get("tide_state"),
            "live_rule71_suspended": snap.get("live_rule71_suspended"),
        })
        _LAST_EVENT_SNAP["ts"] = float(ts_now)
    action = "scan"
    if state.get("open"):
        action += f" open={len(state.get('open') or [])}"
    status = _write_status(ts_now, state, action)
    return status


def run_loop(interval: float = LOOP_S) -> None:
    _setup()
    while True:
        _beat()
        try:
            st = run_once()
            logging.getLogger().info(
                "paper forward scan ok: balance %.2f open %s trades %s",
                float(st.get("balance") or 0),
                st.get("open_count"),
                (st.get("trades") or {}).get("closed_trades"))
        except Exception as exc:
            logging.getLogger().warning("paper forward scan failed: %s", exc)
            try:
                _append_jsonl(PAPER_EVENTS, {
                    "event": "error", "at": _iso(), "error": str(exc)})
            except Exception:
                pass
        time.sleep(max(5.0, float(interval)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--loop", action="store_true")
    args = ap.parse_args()
    if not _acquire_lock():
        sys.exit(0)
    try:
        if args.once or not args.loop:
            st = run_once()
            print(json.dumps({
                "mode": st.get("mode"),
                "balance": st.get("balance"),
                "open_count": st.get("open_count"),
                "trades": st.get("trades"),
                "dials_all_on": st.get("dials_all_on"),
                "live_rule71_suspended": st.get("live_rule71_suspended"),
            }, indent=2))
        else:
            run_loop()
    finally:
        _release_lock()
