"""SELL HIGH (exit timing) as a champion ranking (Nov 18).

Among near-equal confidence candidates, prefer the coin with the better
exit-timing quality: a higher risk/reward ratio (take-profit further above
entry relative to the stop) means the move sells higher. Machinery only:
the flag ships OFF (same discipline as spend_rank) until the replay earns
it; every fire still records the score so a study can grade it.

No exit, stop, sizing or death-line rule reads this module.
"""
from __future__ import annotations


def score(signal) -> float | None:
    """Exit-timing quality: risk/reward ratio, or None if unmeasured."""
    try:
        inner = getattr(signal, "signal", None)
        rr = getattr(inner, "risk_reward", None) if inner is not None else None
        if rr is None:
            rr = getattr(signal, "risk_reward", None)
        if rr is None:
            return None
        return float(rr)
    except (TypeError, ValueError):
        return None


def apply(champion, results, config):
    """Run the (shadow) verdict; honour it only when sell_high_rank is on.

    Returns (champion, rank_record). Never raises.
    """
    flag_on = bool(getattr(config, "sell_high_rank", False))
    rec = {"flag": "sell_high_rank", "on": flag_on, "would": "hold",
           "applied": False}
    try:
        ch = score(champion)
        if ch is None:
            rec["would"] = "insufficient"
            return champion, rec
        pool = []
        for r in (results.values() if hasattr(results, "values") else results):
            s = score(r)
            if s is None:
                continue
            sig = getattr(r, "signal", None)
            if sig is None or getattr(sig, "action", "") != "buy":
                continue
            pool.append((r, s))
        if not pool:
            rec["would"] = "no_read"
            return champion, rec
        conf = None
        try:
            conf = float(getattr(champion.signal, "confidence", 0.0) or 0.0)
        except (TypeError, ValueError):
            conf = 0.0
        window = float(getattr(config, "sell_high_window", 10.0) or 10.0)
        cands = [t for t in pool
                 if (lambda c: (float(getattr(c[0].signal, "confidence", 0.0) or 0.0)
                                if hasattr(c[0], "signal") else 0.0))(t)
                 >= conf - window]
        if not cands:
            cands = [(champion, ch)] if (champion, ch) in pool else []
        if not cands:
            rec["would"] = "hold"
            return champion, rec
        best_r, best_s = max(cands, key=lambda t: (t[1],
            float(getattr(t[0].signal, "confidence", 0.0) or 0.0)))
        gain = round(float(best_s) - float(ch), 4)
        min_gain = float(getattr(config, "sell_high_min_gain", 0.15) or 0.15)
        rec.update({"champion_score": ch, "preferred": getattr(best_r, "pair", ""),
                    "preferred_score": best_s, "gain": gain, "min_gain": min_gain})
        if best_r is not champion and gain >= min_gain:
            rec["would"] = "prefer"
            rec["would_change"] = True
            if flag_on:
                rec["applied"] = True
                return best_r, rec
        rec["would"] = "hold"
        rec["would_change"] = False
        return champion, rec
    except Exception:
        rec["would"] = "insufficient"
        return champion, rec
