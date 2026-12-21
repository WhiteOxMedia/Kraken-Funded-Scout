"""Walk-forward evaluation and the promotion gate.

Older data -> later data the plan has never seen:
  train window   : days 63..126  (2026-06-16 .. 2026-09-17)
  unseen window 1: days 126..147 (2026-09-17 .. 2026-10-08)
  unseen window 2: days 147..168 (2026-10-08 .. 2026-10-29)
A plan is promotable only when it is net positive AFTER fees, spread and
slippage on BOTH unseen windows, with enough trades in each and in total,
and it was also net positive on the older train window.
"""
from __future__ import annotations

from . import config as C
from .sim import simulate


def bar_range(days: tuple[int, int], tape) -> tuple[int, int]:
    return int(days[0] * C.BARS_PER_DAY), min(int(days[1] * C.BARS_PER_DAY), tape.n_bars)


def _brief(res: dict) -> dict:
    return {
        "net_pct": res["net_pct"],
        "n_trades": res["n_trades"],
        "wins": res["wins"],
        "win_rate_pct": res["win_rate_pct"],
        "avg_trade_pct": res["avg_trade_pct"],
        "max_dd_pct": res["max_dd_pct"],
        "ticket_blocks": res["ticket_blocks"],
        "final_balance": res["final_balance"],
    }


def evaluate_plan(plan: dict, tape) -> dict:
    a, b = bar_range(C.TRAIN_WINDOW_DAYS, tape)
    train = simulate(plan, tape, a, b)
    a1, b1 = bar_range(C.UNSEEN_WINDOWS_DAYS[0], tape)
    w1 = simulate(plan, tape, a1, b1)
    a2, b2 = bar_range(C.UNSEEN_WINDOWS_DAYS[1], tape)
    w2 = simulate(plan, tape, a2, b2)

    gate_reasons = []
    if w1["n_trades"] < C.MIN_TRADES_WINDOW:
        gate_reasons.append(f"unseen1 trades {w1['n_trades']} < {C.MIN_TRADES_WINDOW}")
    if w2["n_trades"] < C.MIN_TRADES_WINDOW:
        gate_reasons.append(f"unseen2 trades {w2['n_trades']} < {C.MIN_TRADES_WINDOW}")
    if w1["n_trades"] + w2["n_trades"] < C.MIN_TRADES_TOTAL:
        gate_reasons.append(f"total unseen trades {w1['n_trades'] + w2['n_trades']} < {C.MIN_TRADES_TOTAL}")
    if w1["net_pct"] <= 0:
        gate_reasons.append(f"unseen1 net {w1['net_pct']:.3f}% <= 0")
    if w2["net_pct"] <= 0:
        gate_reasons.append(f"unseen2 net {w2['net_pct']:.3f}% <= 0")
    if train["n_trades"] < C.MIN_TRAIN_TRADES:
        gate_reasons.append(f"train trades {train['n_trades']} < {C.MIN_TRAIN_TRADES}")
    if train["net_pct"] <= 0:
        gate_reasons.append(f"train net {train['net_pct']:.3f}% <= 0")

    n_unseen = w1["n_trades"] + w2["n_trades"]
    if n_unseen > 0:
        avg_trade = (w1["avg_trade_pct"] * w1["n_trades"]
                     + w2["avg_trade_pct"] * w2["n_trades"]) / n_unseen
    else:
        avg_trade = 0.0
    per_window = (w1["net_pct"] + w2["net_pct"]) / 2.0
    return {
        "plan": plan,
        "train": _brief(train),
        "unseen1": _brief(w1),
        "unseen2": _brief(w2),
        "passed": not gate_reasons,
        "gate_reasons": gate_reasons,
        "expectation": {
            "avg_trade_pct": round(avg_trade, 6),
            "per_window_net_pct": round(per_window, 6),
            "unseen_trades": n_unseen,
            "train_net_pct": train["net_pct"],
            "unseen1_net_pct": w1["net_pct"],
            "unseen2_net_pct": w2["net_pct"],
        },
    }


def rank_key(ev: dict) -> tuple:
    """Learn on the older train window; ties break on the unseen result."""
    tr = ev["train"]["net_pct"]
    unseen = ev["unseen1"]["net_pct"] + ev["unseen2"]["net_pct"]
    return (tr, unseen)


def evaluate_catalog(tape, catalog: list[dict], progress=None) -> list[dict]:
    out = []
    for k, plan in enumerate(catalog):
        out.append(evaluate_plan(plan, tape))
        if progress and (k + 1) % 60 == 0:
            progress(k + 1, len(catalog))
    return out


def rolling_walk_forward(tape, plans: list[dict]) -> list[dict]:
    """Rolling learn->test on the tape's 21-day folds (report/audit use).

    For each fold, rank every plan on the 63-day window BEFORE the fold,
    pick the best learned plan, and report its result on the unseen fold.
    """
    b = C.BARS_PER_DAY
    out = []
    for d0, d1 in C.FOLD_TEST_WINDOWS_DAYS:
        tr0, tr1 = max(0, d0 - C.TRAIN_DAYS) * b, d0 * b
        te0, te1 = d0 * b, min(d1 * b, tape.n_bars)
        best = None
        for plan in plans:
            tr = simulate(plan, tape, tr0, tr1)
            if tr["n_trades"] < C.MIN_TRAIN_TRADES or tr["net_pct"] <= 0:
                continue
            if best is None or tr["net_pct"] > best[1]["net_pct"]:
                best = (plan, tr)
        if best is None:
            out.append({"test_days": (d0, d1), "picked": None,
                        "test_net_pct": 0.0, "test_trades": 0, "passed": False})
            continue
        plan, tr = best
        te = simulate(plan, tape, te0, te1)
        out.append({
            "test_days": (d0, d1),
            "picked": plan["id"],
            "train_net_pct": tr["net_pct"],
            "train_trades": tr["n_trades"],
            "test_net_pct": te["net_pct"],
            "test_trades": te["n_trades"],
            "passed": bool(te["net_pct"] > 0 and te["n_trades"] >= C.MIN_TRADES_WINDOW),
        })
    return out
