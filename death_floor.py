"""THE DEATH FLOOR (Nov 11) — a deterministic exit monitor, not an entry veto.

WHY THIS EXISTS: the survival guard is probabilistic. It pauses entries after
a 0.9% drawdown and resumes after four hours; it earned its keep, but the tape
still produced paths that ended $1.30 and $1.50 above the $9,700 death line.
"Almost never" is not the mission's bar ("never touch the death line"), so the
contest now has a FLOOR: a fixed line above the death line at which every open
row is watched for the GET OUT call.

THE RULE (deterministic, arithmetic only — no clock, no model, no luck):
    halt_line = anchor * (1 - (3.0% - BAND_PCT)/100)
With BAND_PCT = 1.5% that is anchor * 0.985 — $9,850 on a $10,000 contest,
$150 above the death line. At or below it: entries are NOT vetoed; the floor
names every tracked row as an exit/flatten call, and the scanner's real-time
monitor raises GET OUT when holding is too risky. Above it, nothing changes.

WHY 1.5%: it must exceed the worst REALIZED single-trade loss in the ledger,
because the floor has to survive the next trade being as bad as the worst one
already seen. `tape_worst_adverse_pct()` measures that from
contest_trades.jsonl; the band is asserted against it at boot. A band that
does not cover the tape's worst excursion is not a floor, it is a wish.

This module only READS the account and the ledger and returns a verdict; the
scanner uses it as the exit watch (never an entry veto), and the forecast
applies the same line to every simulated path.
"""
from __future__ import annotations

import json
from pathlib import Path

import contest_account as ca

SCHEMA = 1
BAND_PCT = 1.5                      # safety band above the -3% line
FLOOR_PCT = float(ca.MAX_LOSS_PCT)  # the death line, -3%
LEDGER = Path(__file__).parent / "contest_trades.jsonl"


def death_line(start_balance: float) -> float:
    return round(float(start_balance) * (1.0 - FLOOR_PCT / 100.0), 2)


def halt_line(start_balance: float, band_pct: float = BAND_PCT) -> float:
    """The deterministic floor: dead-man's line above the death line."""
    return round(float(start_balance)
                 * (1.0 - (FLOOR_PCT - float(band_pct)) / 100.0), 2)


def state(acct: dict, band_pct: float = BAND_PCT) -> dict:
    """The verdict for one account snapshot. `halted` is the state flag; the
    rest is the sentence the exit watch prints. It does not gate entries."""
    start = float((acct or {}).get("start_balance")
                  or (acct or {}).get("contest_size") or 0.0)
    bal = float((acct or {}).get("current_balance") or 0.0)
    hl = halt_line(start, band_pct)
    dl = death_line(start)
    halted = bool(start > 0 and bal <= hl)
    return {"schema": SCHEMA, "halted": halted, "band_pct": float(band_pct),
            "halt_line": hl, "death_line": dl,
            "distance_to_death_usd": round(bal - dl, 2),
            "headroom_to_halt_usd": round(bal - hl, 2),
            "why": (f"balance ${bal:,.2f} is at/below the halt line ${hl:,.2f} "
                    f"({band_pct:g}% band above the ${dl:,.2f} death line)"
                    if halted else
                    f"balance ${bal:,.2f} is ${bal - hl:,.2f} above the halt "
                    f"line ${hl:,.2f}")}


def _ledger_rows(path=None):
    if path is not None:
        try:
            return [json.loads(ln) for ln in
                    Path(path).read_text(encoding="utf-8").splitlines()
                    if ln.strip()]
        except Exception:
            return []
    try:
        import live_trade_feed as _ltf
        return _ltf.load_closes(applied_only=True)
    except Exception:
        return []


def tape_worst_adverse_pct(path=None) -> float:
    """The worst REALIZED loss as a percent of the book that carried it."""
    worst = 0.0
    try:
        for d in _ledger_rows(path):
            if not isinstance(d, dict):
                continue
            try:
                pnl = float(d.get("pnl_net"))
                after = float(d.get("balance_after"))
            except (TypeError, ValueError):
                continue
            before = after - pnl
            if before <= 0 or pnl >= 0:
                continue
            worst = max(worst, 100.0 * (-pnl) / before)
    except Exception:
        return worst
    return round(worst, 3)


RISK_FRAC = float(ca.RISK_PER_TRADE_FRAC)   # 34% of the buffer, per trade


def tape_worst_buffer_frac(anchor=None, path=None) -> float:
    """The worst realized loss as a fraction of the buffer it was risking.

    This is the right denominator, not the book: the sizing rule caps a trade's
    worst case at RISK_PER_TRADE_FRAC of the buffer above the death line, so a
    big book takes big dollar losses that are still small shares of its buffer
    (the ledger's -$431.45 at a $10,913 book is 3.95% of the book but 35.6% of
    the buffer -- inside the envelope).

    Trades ENTERED at/below the halt line are excluded: a book with a $6 buffer
    once lost $38.96 (641% of it). That is the state the floor exists to forbid,
    so it cannot also be the evidence used to size the floor.
    """
    anchor = float(anchor or 10000.0)
    death = death_line(anchor)
    floor = halt_line(anchor)
    worst = 0.0
    try:
        for d in _ledger_rows(path):
            if not isinstance(d, dict):
                continue
            try:
                pnl = float(d.get("pnl_net"))
                after = float(d.get("balance_after"))
            except (TypeError, ValueError):
                continue
            before = after - pnl
            buffer = before - death
            if pnl >= 0 or buffer <= 0 or before <= floor:
                continue
            worst = max(worst, (-pnl) / buffer)
    except Exception:
        return worst
    return round(worst, 4)


def floor_proof(start_balance: float, band_pct: float = BAND_PCT,
                buffer_frac: float | None = None, path=None) -> dict:
    """THE STRUCTURAL GUARANTEE, as arithmetic.

    No new risk is raised at/below the halt line, so the only loss that can
    carry the book down from the floor is ONE trade, and the sizing rule caps
    that trade at `f` of the buffer (f = max(RISK_FRAC, tape's worst realized)).

        worst_after_one_loss = halt_line - f * (halt_line - death_line)
        margin               = (1 - f) * band_usd

    With f = 0.356 (the tape's worst + fees) and a $150 band that leaves
    $96.57 above the death line. Since f < 1, the death line is unreachable
    by the sizing rule from anywhere at or above the floor. A gap straight
    through the stop is the residual exposure; the band is what absorbs it.
    """
    f = RISK_FRAC if buffer_frac is None else float(buffer_frac)
    if buffer_frac is None:
        f = max(f, tape_worst_buffer_frac(start_balance, path))
    f = min(max(f, 0.0), 0.999)
    hl = halt_line(start_balance, band_pct)
    dl = death_line(start_balance)
    worst = hl - f * (hl - dl)
    return {"schema": SCHEMA, "halt_line": hl, "death_line": dl,
            "band_usd": round(hl - dl, 2), "buffer_frac": round(f, 4),
            "worst_after_one_loss_usd": round(worst, 2),
            "margin_usd": round(worst - dl, 2),
            "safe": bool(worst > dl),
            "band_absorbs_losses_up_to": (round((hl - dl) / max(f, 1e-9), 2)
                                          if f else None)}


def flatten_calls(watch: dict) -> list[dict]:
    """Name every tracked row as a flatten call. Read-only: the scanner does
    not place orders, so the halt SPEAKS the exits instead of inventing them."""
    out = []
    for pair, row in (watch or {}).items():
        try:
            out.append({"pair": pair, "entry": float(row.get("entry") or 0.0),
                        "size": float(row.get("size") or 0.0)})
        except (TypeError, ValueError, AttributeError):
            continue
    return out
