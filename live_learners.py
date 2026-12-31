"""THE LIVE CLOSE-LEARNING FEED (Dec 31 2026).

Every live close — a racer close, a scanner GET OUT close, a console SOLD,
the rule71 paper runner and the twin — runs the SAME learners through this
one function, in the same order:

  1. survival_guard.record_close        (loss streak / drawdown pause)
  2. overwatch_optimizer.refresh         (micro-adjust + mistake memory)
  3. meta_layers.audit_close             (SAL after-close audit)
  4. knob_registry.log_trade             (per-trade knob log, before/after)

Every step fails soft: a broken learner must never break the money path.
"""
from __future__ import annotations

import knob_registry as kr

LEARNERS = ("survival_guard", "overwatch_refresh_mistake_memory", "sal_audit")


def after_close(*, trade_id: str, pair: str, net, balance, applied: bool,
                row: dict | None = None, watch: dict | None = None,
                source: str = "live", contest_size=None, now=None,
                guard_cb=None, before: dict | None = None,
                rows=None, refresh_state=None, log: bool = True,
                knob_log_path=None) -> dict:
    """Run every live learner for one close and log the knob move."""
    before = dict(before) if before is not None else kr.snapshot()
    stages = []
    cur = before

    # 1) the survivability guard (in-memory callback for the twin)
    if applied and net is not None:
        try:
            if guard_cb is not None:
                guard_cb()
            else:
                import survival_guard as sg
                size = contest_size
                if size is None:
                    try:
                        import contest_account as ca
                        size = float((ca.load_state() or {}).get("contest_size") or 0.0)
                    except Exception:
                        size = 0.0
                sg.record_close(float(net), float(balance), size, now=now)
        except Exception:
            pass
        nxt = kr.snapshot()
        stages.append((LEARNERS[0], cur, nxt))
        cur = nxt

    # 2) Overwatch refresh: micro-adjust AND the mistake memory (learner)
    try:
        import overwatch_optimizer as ow
        kwargs = {}
        if rows is not None:
            kwargs["rows"] = rows
        if now is not None:
            kwargs["now"] = now
        if refresh_state is not None:
            kwargs["state"] = refresh_state
        ow.refresh(**kwargs)
    except Exception:
        pass
    nxt = kr.snapshot()
    stages.append((LEARNERS[1], cur, nxt))
    cur = nxt

    # 3) the SAL after-close audit
    try:
        import meta_layers as ml
        kwargs = {}
        if now is not None:
            kwargs["when"] = now
        ml.audit_close(dict(row or {}), dict(watch or {}), **kwargs)
    except Exception:
        pass
    nxt = kr.snapshot()
    stages.append((LEARNERS[2], cur, nxt))
    cur = nxt

    # 4) the per-trade knob log
    if log:
        kr.log_trade(
            trade_id,
            {"net": net, "balance": balance, "applied": bool(applied),
             "pair": pair},
            before, cur, stages=stages, source=source,
            path=knob_log_path)
    return {"before": before, "after": cur, "stages": stages}
