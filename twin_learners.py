"""THE TWIN LEARNER CHAIN (Dec 31 2026).

Runs the SAME live learner modules inside the twin worker, against the
twin's own per-run folder (env redirects set by the worker), at the live
cadence in SIMULATED time:

  per close      survival_guard (twin-local) + overwatch_optimizer.refresh
                 (micro-adjust + mistake memory) + meta_layers.audit_close
                 + per-trade knob log  -> via live_learners.after_close
  every 4h       discipline.evaluate_rotation   (rotation score + weights)
  20:00 MST      discipline.cooldown_review + profit_guard.self_adjust
  daily          profit_guard.self_adjust
  intraday 5min  background_scanner._track_day_giveback (tier ladder)
  weekly         overwatch_gate_learning.run_weekly

No live file is read or written: every state path is an env override
pointing into the worker's temp folder.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    MST = ZoneInfo("America/Denver")
except Exception:  # pragma: no cover
    MST = timezone(timedelta(hours=-7))

GIVEBACK_TICK_S = 300.0

_STATE = {"last_ts": None, "last_day": None, "last_week_check_day": None,
          "last_gb_ts": 0.0, "installed": False}
_ROT_END_KEY = {4: "00-04", 8: "04-08", 12: "08-12", 16: "12-16",
                20: "16-20", 0: "20-24"}


def _mst(ts: float) -> datetime:
    return datetime.fromtimestamp(float(ts), tz=MST)


def _iso_utc(ts: float) -> str:
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat()


def _state_path(env: str, fallback: str) -> Path:
    return Path(os.environ.get(env) or fallback)


def reset() -> None:
    _STATE.update(last_ts=None, last_day=None, last_week_check_day=None,
                  last_gb_ts=0.0)


def install() -> None:
    """Once per twin worker: make discipline read the twin's own popups."""
    if _STATE.get("installed"):
        return
    try:
        import discipline

        def _twin_popups_in_rotation(start, end):
            out: dict = {}
            path = os.environ.get("SCOUT_POPUPS_FILE")
            if not path:
                return []
            try:
                lines = Path(path).read_text(encoding="utf-8").splitlines()
            except OSError:
                return []
            rail = 0.0
            for line in lines:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    ts = datetime.fromisoformat(str(row.get("ts") or ""))
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=MST)
                    ts = ts.astimezone(MST)
                    if not (start <= ts < end):
                        continue
                    pair = str(row.get("pair") or "")
                    if not pair:
                        continue
                    conf = float(row.get("confidence") or 0.0)
                    if conf < rail:
                        continue
                    rec = {"pair": pair, "confidence": conf,
                           "entry": float(row.get("entry") or 0.0), "ts": ts}
                    if pair not in out or conf > out[pair]["confidence"]:
                        out[pair] = rec
                except Exception:
                    continue
            return list(out.values())

        discipline._popups_in_rotation = _twin_popups_in_rotation
        _STATE["installed"] = True
    except Exception:
        pass
    try:
        # Twin cadence reads the twin's own book, never the live book/DB.
        import _verdict_study as _vs
        _tp = os.environ.get("SCOUT_CONTEST_TRADES_FILE")
        if _tp:
            _vs.TRADES_PATH = Path(_tp)
        _sp = (os.environ.get("SCOUT_DISCIPLINE_SUPPRESSIONS")
               or os.environ.get("SCOUT_POPUP_SUPPRESSIONS"))
        if _sp:
            _vs.SUPPRESSIONS_PATH = Path(_sp)
    except Exception:
        pass


def init_account(P: float, cash: float, *, new_contest: bool = True,
                 now=None) -> None:
    """Write the twin contest account and start a combo-scored contest."""
    path = os.environ.get("SCOUT_CONTEST_ACCOUNT_FILE")
    if not path:
        return
    doc = {
        "tier": int(P), "contest_size": float(P), "start_balance": float(P),
        "current_balance": float(cash), "contest_high": float(cash),
        "contest_low": float(cash), "phase": "CONTEST",
        "contest_id": "paper_twin", "updated_at": _iso_utc(0) if False else None,
    }
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        tmp = str(path) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1)
        os.replace(tmp, path)
    except OSError:
        return
    if new_contest:
        try:
            import contest_combos as cc
            cc.on_new_contest(doc, reason="twin", now=now)
        except Exception:
            pass


def finish_contest(P: float, cash: float, result: str, ts=None) -> None:
    """Score one finished twin contest into the combo scoreboard."""
    try:
        import contest_combos as cc
        when = _mst(float(ts)) if ts is not None else None
        cc.on_contest_end("paper_twin", result, final_balance=float(cash),
                          start_balance=float(P), now=when)
    except Exception:
        pass


def capture_state_files() -> dict:
    """Snapshot every per-run learner state file (for a fresh twin run)."""
    snap = {}
    for env in LEARNER_STATE_ENVS:
        path = os.environ.get(env)
        if not path:
            continue
        p = Path(path)
        try:
            if p.is_file():
                snap[str(p)] = p.read_bytes()
        except OSError:
            pass
    return snap


def restore_state_files(snap: dict | None) -> None:
    """Restore a per-run learner snapshot; paths not in it are cleared."""
    snap = snap or {}
    seen = set()
    for env in LEARNER_STATE_ENVS:
        path = os.environ.get(env)
        if not path:
            continue
        p = Path(path)
        seen.add(str(p))
        try:
            if str(p) in snap:
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = str(p) + f".tmp.{os.getpid()}"
                Path(tmp).write_bytes(snap[str(p)])
                os.replace(tmp, p)
            elif p.is_file():
                p.unlink()
        except OSError:
            pass
    for key, data in snap.items():
        if key in seen:
            continue
        try:
            p = Path(key)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        except OSError:
            pass


def read_back(base_setting: dict, phase: str = "CONTEST") -> dict:
    """Read every learner state file back the way live reads its own files."""
    import live_learners as ll
    st = ll.read_learner_state()
    profiles = ll.effective_regime_profiles(base_setting, phase=phase, state=st)
    return {
        "profiles": profiles,
        "learner_state": st,
        "survival_guard": st.get("survival_guard") or {},
    }


def _update_account(cash: float, P: float, peak=None, ts=None) -> None:
    path = os.environ.get("SCOUT_CONTEST_ACCOUNT_FILE")
    if not path:
        return
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        doc = {"tier": int(P), "contest_size": float(P),
               "start_balance": float(P), "phase": "CONTEST",
               "contest_id": "paper_twin"}
    high = max(float(doc.get("contest_high") or cash), float(cash),
               float(peak or 0.0))
    doc.update({"current_balance": round(float(cash), 6),
                "contest_high": round(high, 6),
                "contest_size": float(P),
                "start_balance": float(P),
                "updated_at": _iso_utc(ts or 0)})
    try:
        tmp = str(path) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


def note_entry(ts: float, pair: str, entry: float, confidence: float = 0.0,
               goal_pct=None) -> None:
    """Record a twin entry as a popup row (for the discipline learner)."""
    path = os.environ.get("SCOUT_POPUPS_FILE")
    if not path:
        return
    row = {"ts": _mst(ts).isoformat(), "pair": pair,
           "entry": float(entry or 0.0), "confidence": float(confidence or 0.0),
           "goal_pct": goal_pct, "source": "paper_twin"}
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, default=str) + "\n")
    except OSError:
        pass


def _mirror_guard_state(guard_state: dict | None) -> None:
    path = os.environ.get("SCOUT_SURVIVAL_GUARD_STATE")
    if not path or not isinstance(guard_state, dict):
        return
    try:
        tmp = str(path) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(guard_state, fh, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


def _append_close(row: dict) -> None:
    for env in ("SCOUT_CONTEST_TRADES_FILE",):
        path = os.environ.get(env)
        if not path:
            continue
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, default=str) + "\n")
        except OSError:
            pass


def after_close(*, ts: float, trade_id: str, pair: str, entry: float,
                exit_px: float, size: float, net: float, cash: float,
                P: float, closed_by: str, goal_pct=None, peak=None,
                guard_state: dict | None = None, before: dict | None = None,
                counters: dict | None = None) -> dict:
    """Run every live learner for one twin close (same order as live)."""
    counters = counters if counters is not None else {}
    try:
        _update_account(cash, P, peak=peak, ts=ts)
        dt = _mst(ts)
        row = {
            "sold_at": dt.isoformat(),
            "pair": pair, "entry": float(entry), "exit": float(exit_px),
            "size": float(size), "pnl_net": round(float(net), 4),
            "balance_after": round(float(cash), 4), "applied": True,
            "closed_by": f"racer_{closed_by}",
            "exit_reason": f"twin close ({closed_by})",
            "goal_pct": goal_pct,
            "source": "paper_twin",
        }
        _append_close(row)
        _mirror_guard_state(guard_state)
        import live_learners as ll
        res = ll.after_close(
            trade_id=trade_id or f"{pair}|{dt.isoformat()}",
            pair=pair, net=round(float(net), 4), balance=round(float(cash), 4),
            applied=True, row=row,
            watch={"pair": pair, "entry": float(entry),
                   "high": float(peak or entry),
                   "goal_pct": goal_pct},
            source="twin", contest_size=float(P), now=dt,
            guard_cb=lambda: None, before=before,
            knob_log_path=os.environ.get("SCOUT_KNOB_LOG"))
        counters["learners_close_runs"] = counters.get("learners_close_runs", 0) + 1
        try:
            counters["learner_profile_refreshes"] = (
                counters.get("learner_profile_refreshes", 0) + 1)
        except Exception:
            pass
        return res
    except Exception:
        counters["learners_close_errors"] = counters.get("learners_close_errors", 0) + 1
        return {}


def _rotation_boundaries(ts_from: float, ts_to: float):
    dt = _mst(ts_from).replace(minute=0, second=0, microsecond=0)
    while True:
        if dt.hour % 4 == 0 and dt.timestamp() > ts_from + 1e-6:
            break
        dt = dt + timedelta(hours=1)
    out = []
    while dt.timestamp() <= ts_to:
        out.append((dt.timestamp(), _ROT_END_KEY[dt.hour % 24]))
        dt = dt + timedelta(hours=4)
    return out


def _daily_review_boundaries(ts_from: float, ts_to: float):
    dt = _mst(ts_from).replace(hour=20, minute=0, second=0, microsecond=0)
    if dt.timestamp() <= ts_from + 1e-6:
        dt = dt + timedelta(days=1)
    out = []
    while dt.timestamp() <= ts_to:
        out.append(dt.timestamp())
        dt = dt + timedelta(days=1)
    return out


def cadence_between(ts_from: float, ts_to: float, exchange, cash: float,
                    P: float, unrealized: float = 0.0,
                    counters: dict | None = None) -> list:
    """Run every cadence-gated learner due between two simulated times."""
    counters = counters if counters is not None else {}
    ran = []
    if ts_to is None:
        return ran
    install()
    ts_from = float(ts_from if ts_from is not None else ts_to - 60.0)
    ts_to = float(ts_to)
    if ts_to <= ts_from:
        return ran
    import logging as _logging
    _logging.disable(_logging.CRITICAL)
    watch_file = os.environ.get("SCOUT_CONTEST_WATCH_FILE")

    # 1) discipline: every 4h rotation boundary
    for ep, rot_key in _rotation_boundaries(ts_from, ts_to):
        try:
            import discipline as disc
            res = disc.evaluate_rotation(exchange, rot_key, when=_mst(ep),
                                         speak=False, watch_file=watch_file)
            counters["learners_discipline_rotations"] = (
                counters.get("learners_discipline_rotations", 0) + 1)
            ran.append(("discipline_rotation", ep, rot_key,
                        (res or {}).get("score")))
        except Exception:
            counters["learners_discipline_errors"] = (
                counters.get("learners_discipline_errors", 0) + 1)

    # 2) 20:00 MST daily review + 3) daily profit-guard self-adjust
    for ep in _daily_review_boundaries(ts_from, ts_to):
        when = _mst(ep)
        try:
            import discipline as disc
            rev = disc.cooldown_review(exchange, when=when, speak=False,
                                       watch_file=watch_file)
            counters["learners_daily_reviews"] = (
                counters.get("learners_daily_reviews", 0) + 1)
            ran.append(("discipline_daily_review", ep, None,
                        (rev or {}).get("score")))
        except Exception:
            counters["learners_daily_review_errors"] = (
                counters.get("learners_daily_review_errors", 0) + 1)
        try:
            import profit_guard as pg
            out = pg.self_adjust(when)
            if out is not None:
                counters["learners_profit_guard_days"] = (
                    counters.get("learners_profit_guard_days", 0) + 1)
            ran.append(("profit_guard_daily", ep, None,
                        (out or {}).get("factor")))
        except Exception:
            counters["learners_profit_guard_errors"] = (
                counters.get("learners_profit_guard_errors", 0) + 1)

    # 4) weekly gate learning (once per simulated local day; skips in-week)
    day_key = _mst(ts_to).date().isoformat()
    if _STATE.get("last_week_check_day") != day_key:
        _STATE["last_week_check_day"] = day_key
        try:
            import overwatch_gate_learning as gl
            gl.run_weekly(now=_mst(ts_to), force=False)
            counters["learners_gate_weekly_checks"] = (
                counters.get("learners_gate_weekly_checks", 0) + 1)
            ran.append(("gate_weekly", ts_to, None, None))
        except Exception:
            counters["learners_gate_weekly_errors"] = (
                counters.get("learners_gate_weekly_errors", 0) + 1)

    # 5) intraday giveback tiers (every 5 simulated minutes)
    if float(ts_to) - float(_STATE.get("last_gb_ts") or 0.0) >= GIVEBACK_TICK_S:
        _STATE["last_gb_ts"] = float(ts_to)
        try:
            import background_scanner as bs
            gb = bs._track_day_giveback(float(unrealized or 0.0))
            counters["learners_giveback_ticks"] = (
                counters.get("learners_giveback_ticks", 0) + 1)
            ran.append(("giveback_tick", ts_to, None,
                        (gb or {}).get("tightens")))
        except Exception:
            counters["learners_giveback_errors"] = (
                counters.get("learners_giveback_errors", 0) + 1)
    return ran


# ── the knob-file isolation check (Group 3 proof) ──────────────────────
LEARNER_STATE_ENVS = (
    "SCOUT_OVERWATCH_STATE", "SCOUT_OVERWATCH_LEARNING",
    "SCOUT_HINDSIGHT_LOG", "SCOUT_HINDSIGHT_CURSOR",
    "SCOUT_PROFIT_GUARD_STATE", "SCOUT_META_STATE",
    "SCOUT_DISCIPLINE_STATE", "SCOUT_DISCIPLINE_SUPPRESSIONS",
    "SCOUT_DISCIPLINE_VOICE", "SCOUT_SURVIVAL_GUARD_STATE",
    "SCOUT_GATE_LEARNING_STATE", "SCOUT_GATE_DECISIONS",
    "SCOUT_GATE_RULES", "SCOUT_CLIMB_RULES", "SCOUT_GATE_TELEMETRY",
    "SCOUT_AUTO_ADJUST_DIR", "SCOUT_KNOB_LOG", "SCOUT_LIVE_TRADES_FILE",
    "SCOUT_CONTEST_TRADES_FILE", "SCOUT_CONTEST_ACCOUNT_FILE",
    "SCOUT_POPUPS_FILE", "SCOUT_COMBO_SCOREBOARD",
)


def isolated_state_paths() -> dict:
    """{env: resolved path} for every learner state file (for checks)."""
    return {k: os.environ.get(k) for k in LEARNER_STATE_ENVS}
