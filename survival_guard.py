"""THE SURVIVABILITY GUARD — stop feeding a losing run before it reaches the line.

WHY THIS EXISTS (Nov 10): the per-entry backtest showed the live exits win
56.8% of starts but still touch the -3% deathline on 38.8% of them. No exit
percentage fixes that: the death is slow and comes from a CLUSTER of losing
trades in a bad regime, so the missing piece is not another stop — it is a
guard on the DECISION to trade. This module is that guard, and it sits on the
live path (background_scanner.send_alert -> entry_gate) and in the backtest
harness (backtest_12pct_compare.simulate), so both measure the same rule.

TWO TRIPS, BOTH EVALUATED ONLY WHEN A TRADE CLOSES:
  * loss streak — `survival_guard_loss_streak` consecutive realized losses;
  * drawdown    — balance `survival_guard_dd_trip_pct` below the contest
                  PEAK balance (the high-water balance), in % of the contest
                  STARTING balance (so it is tier-independent).
A trip pauses NEW entries for the trip's cooldown. Nothing is sold: open
positions keep the exit watch's exits, because the guard's job is to stop the
bleeding, not to lock in a loss.

THE RESET (why this is not "stop forever"): when the cooldown expires the
guard clears the pause by itself, zeroes the streak and resumes in PROBE mode
— entries at `survival_guard_probe_fraction` of the normal spend. The first
winning trade restores full size. A new losing trade after the resume can trip
it again, so the guard is a brake that can re-engage, never a latch.

Trips are evaluated on OUTCOMES, not on read: a pause that expired while the
balance is still below its high must not immediately re-trip on the same
stale drawdown, or the guard would latch shut forever. Only a NEW loss can
trip again.

STATE is persisted (atomic replace) so a scanner restart cannot forget a
pause; it is deliberately a SEPARATE file from contest_account.json — the
guard must never write the money ledger.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

# State path resolves through SCOUT_SURVIVAL_GUARD_STATE so the twin and
# paper runners keep their own guard state; unset = the live file.
STATE_FILE = Path(os.environ.get("SCOUT_SURVIVAL_GUARD_STATE")
                  or (Path(__file__).parent / "survival_guard_state.json"))
STATE_VERSION = 1

# Defaults mirror config.TradingConfig's survival_guard_* fields; config wins
# when it provides them, so a tuned value is one edit in one place.
DEFAULTS = {
    "enabled": True,
    "loss_streak": 4,             # consecutive realized losses that trip
    "cooldown_hours": 12.0,       # pause length after a streak trip
    "dd_trip_pct": 1.5,           # drawdown from the contest peak, % of start
    "dd_cooldown_hours": 12.0,    # pause length after a drawdown trip
    "probe_fraction": 0.5,        # size multiplier on the first trade after a reset
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _owner_high() -> tuple[float, str | None]:
    """The contest high as its ONE owner, contest_account, records it.

    Dec 11: this guard kept a second copy and raised it from its own `balance`
    argument, so two writers held two numbers. The guard now only CACHES the
    owner's value (old state files and tests still read the field) and never
    raises it by itself. Unreadable owner -> (0.0, None): the cache stands,
    and no new high is invented.
    """
    try:
        import contest_account as _ca
        st = _ca.load_state()
        return _ca.contest_high(st), st.get("contest_high_at")
    except Exception:
        return 0.0, None


def params(cfg=None) -> dict:
    """The guard's thresholds: config first, module defaults second."""
    out = dict(DEFAULTS)
    try:
        if cfg is None:
            from config import DEFAULT_CONFIG as cfg
    except Exception:
        cfg = None
    for key in list(out):
        val = getattr(cfg, f"survival_guard_{key}", None) if cfg is not None else None
        if val is not None:
            out[key] = val
    out["enabled"] = bool(out["enabled"])
    out["loss_streak"] = max(1, int(out["loss_streak"]))
    out["cooldown_hours"] = max(0.0, float(out["cooldown_hours"]))
    out["dd_trip_pct"] = max(0.0, float(out["dd_trip_pct"]))
    out["dd_cooldown_hours"] = max(0.0, float(out["dd_cooldown_hours"]))
    out["probe_fraction"] = min(1.0, max(0.05, float(out["probe_fraction"])))
    return out


def _blank(contest_size: float, contest_id: str | None = None) -> dict:
    return {
        "version": STATE_VERSION,
        "loss_streak": 0,
        "contest_size": float(contest_size),
        "contest_high": float(contest_size),
        "peak_balance": float(contest_size),
        "contest_high_at": _now().isoformat(),
        "contest_id": contest_id,
        "paused_until": None,
        "pause_reason": "",
        "pauses": 0,
        "trips": {"loss_streak": 0, "drawdown": 0},
        "probe": False,
        "migration": [],
        "reset_history": [],
        "updated_at": _now().isoformat(),
    }


class Guard:
    """One guard instance = the live process's view of the persisted state.

    `path=None` keeps it in memory (the backtest harness replays history with
    its own clock); a Path makes every change restart-safe.
    """

    def __init__(self, cfg=None, path: Path | None = None, state: dict | None = None):
        self.params = params(cfg)
        self.path = Path(path) if path is not None else None
        if state is not None:
            self._s = dict(state)
        elif self.path is not None and self.path.exists():
            self._s = self._read()
        else:
            self._s = _blank(0.0)
        for key, val in _blank(float(self._s.get("contest_size")
                                     or self._s.get("contest_high") or 0.0),
                               self._s.get("contest_id")).items():
            self._s.setdefault(key, val)
        self._s["peak_balance"] = max(
            float(self._s.get("peak_balance") or 0.0),
            float(self._s.get("contest_size") or 0.0),
            float(self._s.get("contest_high") or 0.0))

    # ── persistence ────────────────────────────────────────────────────
    def _read(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else _blank(0.0)
        except Exception:
            return _blank(0.0)

    def reload(self) -> dict:
        """Pick up another process's write (scanner + console both record)."""
        if self.path is not None and self.path.exists():
            self._s = self._read()
        return self._s

    def _persist(self) -> None:
        if self.path is None:
            return
        self._s["updated_at"] = _now().isoformat()
        tmp = str(self.path) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(self._s, indent=1))
        os.replace(tmp, self.path)

    @property
    def state(self) -> dict:
        return dict(self._s)

    # ── the two events: a trade closed, a decision is about to be made ──
    def on_trade(self, net: float, balance: float, contest_size: float,
                 now: datetime | None = None, persist: bool = True) -> dict:
        """Record one realized trade and trip if it completed a bad pattern.

        Called from every place P&L is booked (scanner auto-exit, console
        SOLD), so the guard sees real outcomes only — a skipped or replayed
        close never reaches here.
        """
        now = now or _now()
        s = self._s
        bal = float(balance)
        # THE HIGH IS READ, NEVER RAISED HERE (Dec 11): contest_account owns
        # the contest high. The guard's separate peak_balance is the high-water
        # balance it uses for the drawdown-from-peak trip (Dec 27, Anthony).
        _high, _high_at = _owner_high()
        if _high > 0:
            s["contest_high"] = _high
            if _high_at:
                s["contest_high_at"] = _high_at
        _size = float(contest_size or s.get("contest_size") or 0.0)
        _peak = max(float(s.get("peak_balance") or 0.0), _size,
                    float(s.get("contest_high") or 0.0), bal)
        s["peak_balance"] = _peak
        if net is None:
            return self.state
        if float(net) > 0:
            s["loss_streak"] = 0
            s["probe"] = False
            if persist:
                self._persist()
            return self.state
        if float(net) == 0:
            return self.state
        s["loss_streak"] = int(s.get("loss_streak") or 0) + 1
        if s.get("paused_until") and _parse(s["paused_until"]) > now:
            if persist:
                self._persist()
            return self.state  # already paused; the trip counters wait
        p = self.params
        # Drawdown is measured from the PEAK balance, in % of contest START
        # (Dec 27, Anthony): a win raises the peak, so a later give-back trips
        # even while the balance is still above the contest start.
        dd_pct = (max(0.0, (_peak - bal) / _size * 100.0)
                  if _size else 0.0)
        reason, hours = "", 0.0
        # float tolerance: a trip configured at 0.9% must fire at 0.9%, but
        # (1000-991)/1000*100 evaluates to 0.8999999999999999, so an exact
        # `>=` silently demanded more than the configured distance.
        if p["dd_trip_pct"] > 0 and dd_pct >= p["dd_trip_pct"] - 1e-9:
            reason, hours = "drawdown", p["dd_cooldown_hours"]
            s["trips"]["drawdown"] = int(s["trips"].get("drawdown") or 0) + 1
        elif s["loss_streak"] >= p["loss_streak"]:
            reason, hours = "loss_streak", p["cooldown_hours"]
            s["trips"]["loss_streak"] = int(s["trips"].get("loss_streak") or 0) + 1
        if reason:
            s["paused_until"] = (now + timedelta(hours=hours)).isoformat()
            s["pause_reason"] = (f"{reason}: streak={s['loss_streak']} "
                                 f"dd={dd_pct:.2f}% below peak")
            s["pauses"] = int(s.get("pauses") or 0) + 1
        if persist:
            self._persist()
        return self.state

    def assess(self, balance: float, contest_size: float,
               now: datetime | None = None, persist: bool = True) -> dict:
        """Is a NEW entry allowed right now, and at what size multiplier?

        Never trips (see the module docstring): it only enforces a pause that
        a closed trade armed, and performs the reset when the cooldown ends.
        """
        now = now or _now()
        s = self._s
        p = self.params
        bal = float(balance)
        s["contest_size"] = float(contest_size or s.get("contest_size") or 0.0)
        # READ the owner's high; this guard may never move it (Dec 11).
        _high, _high_at = _owner_high()
        if _high > 0:
            s["contest_high"] = _high
            if _high_at:
                s["contest_high_at"] = _high_at
        _sz_a = float(contest_size or s.get("contest_size") or 0.0)
        _peak_a = max(float(s.get("peak_balance") or 0.0), _sz_a,
                      float(s.get("contest_high") or 0.0), bal)
        s["peak_balance"] = _peak_a
        out = {
            "blocked": False,
            "reason": "",
            "paused_until": None,
            "size_multiplier": 1.0,
            "probe": bool(s.get("probe")),
            "loss_streak": int(s.get("loss_streak") or 0),
            "contest_size": round(float(contest_size or s.get("contest_size") or 0.0), 2),
            "contest_high": round(float(s.get("contest_high") or 0.0), 2),
            "peak_balance": round(_peak_a, 2),
            "drawdown_pct": (round(max(0.0, (_peak_a - bal) / _sz_a * 100.0), 3)
                             if _sz_a else 0.0),
            "pauses": int(s.get("pauses") or 0),
        }
        if not p["enabled"]:
            out["reason"] = "guard disabled"
            return out
        until = _parse(s.get("paused_until")) if s.get("paused_until") else None
        if until is not None and now < until:
            out["blocked"] = True
            out["paused_until"] = until.isoformat()
            out["reason"] = (f"paused until {until.isoformat(timespec='minutes')} "
                             f"({s.get('pause_reason') or 'trip'})")
            return out
        if until is not None:
            # cooldown served: resume in probe mode, streak zeroed
            s["paused_until"] = None
            s["pause_reason"] = ""
            s["loss_streak"] = 0
            s["probe"] = True
            out["probe"] = True
            out["loss_streak"] = 0
            if persist:
                self._persist()
        if s.get("probe"):
            out["size_multiplier"] = p["probe_fraction"]
        return out

    # ── live convenience ───────────────────────────────────────────────
    def gate(self, acct: dict | None = None, now: datetime | None = None) -> dict:
        """Assess against the LIVE contest account (contest_account.json)."""
        if acct is None:
            import contest_account as ca
            acct = ca.load_state()
        start = float(acct.get("contest_size") or 0.0)
        bal = float(acct.get("current_balance") or 0.0)
        return self.assess(bal, start, now=now)


def reset_for_new_contest(contest_size: float, contest_id: str | None = None,
                          path: Path | None = STATE_FILE,
                          reason: str = "new contest") -> dict:
    """Re-set the guard to a new contest. The old values stay in the record."""
    path = _resolve_path(path) if path is not None else None
    old = {}
    if path is not None:
        try:
            old = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception:
            old = {}
    s = _blank(float(contest_size), contest_id)
    hist = list(old.get("reset_history") or [])
    hist.append({
        "at": _now().isoformat(),
        "reason": reason,
        "old_contest_size": old.get("contest_size"),
        "old_contest_high": old.get("contest_high"),   # legacy key kept readable
        "old_paused_until": old.get("paused_until"),
        "new_contest_size": float(contest_size),
        "new_contest_id": contest_id,
    })
    s["reset_history"] = hist[-20:]
    mig = list(old.get("migration") or [])
    # `peak_balance` is the LEGACY field name of the same fact (read once).
    if old and "contest_size" not in old and "peak_balance" in old:
        mig.append({"at": _now().isoformat(), "reason": "rename",
                    "old_peak_balance": old.get("peak_balance"),
                    "old_start_balance": old.get("start_balance")})
    s["migration"] = mig
    if path is not None:
        tmp = str(Path(path)) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(s, fh, indent=1)
        os.replace(tmp, path)
    return s


def _parse(value) -> datetime:
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except Exception:
        return _now() - timedelta(days=1)  # unreadable = expired, never a latch


def _resolve_path(path):
    """Resolve the env override at call time (the twin / paper runner's
    own state); tests keep their sandbox; the live default stays live."""
    from live_state_guard import resolve_path
    p = STATE_FILE if path is None else path
    return resolve_path("SCOUT_SURVIVAL_GUARD_STATE",
                        "survival_guard_state.json", explicit=p)


def load_guard(cfg=None, path: Path | None = STATE_FILE) -> Guard:
    return Guard(cfg=cfg, path=_resolve_path(path))


def entry_gate(acct: dict | None = None, cfg=None, path: Path | None = STATE_FILE,
               now: datetime | None = None, guard: Guard | None = None) -> dict:
    """THE LIVE DECISION: may the scanner raise a new buy right now?

    Returns the assess() dict; `blocked` is the only field the scanner's gate
    needs, the rest is the sentence it prints in the suppression log.
    """
    if acct is None:
        try:
            import contest_account as _ca
            acct = _ca.load_state()
        except Exception:
            acct = None
    path = _resolve_path(path)
    g = guard or load_guard(cfg=cfg, path=path)
    if acct:
        _cid = str(acct.get("contest_id") or "")
        _gcid = str(g.state.get("contest_id") or "")
        if _cid and _gcid != _cid:
            reset_for_new_contest(float(acct.get("contest_size") or 0.0),
                                  _cid, path=path, reason="contest id changed")
            g = load_guard(cfg=cfg, path=path)
    return g.gate(acct, now=now)


def record_close(net: float, balance: float, contest_size: float | None = None,
                 cfg=None, path: Path | None = STATE_FILE,
                 now: datetime | None = None) -> dict:
    """THE LIVE RECORD: one realized trade reached the ledger — tell the guard.

    `contest_size` defaults to the live contest account, so a caller that
    just booked P&L does not have to re-derive the drawdown base.
    """
    if contest_size is None:
        try:
            import contest_account as _ca
            contest_size = float(_ca.load_state()["contest_size"])
        except Exception:
            contest_size = 0.0
    path = _resolve_path(path)
    g = load_guard(cfg=cfg, path=path)
    try:
        return g.on_trade(net, balance, contest_size, now=now)
    except Exception:
        return g.state  # the guard must never break the money path
