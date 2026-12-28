"""The one canonical ledger-artifact filter, shared by every study.

Why this module exists
----------------------
The first pass through these fits used `held <= 400` as a proxy for "long
holds are broken, drop them". diag_holdaudit.py showed that proxy is far
too broad: the 400-2000 min bucket holds 17 genuine, profitable holds
(net +$124.86, mean +$7.34) that have strategy meaning. Dropping them
biased the after-mark bill, the goal-size/timing fit and the calibration
slopes toward the dead-engine rows they were meant to remove.

The actual artifacts are:

  dead_engine_hold  the 9 rows opened 2026-10-22 and force-sold
                    2026-10-31 08:38 after ~13,000 min with no engine
                    alive. Net -$422.68. Never a strategy outcome.
  synthetic_pair    FAKE/USD self-test closes that reached the live
                    ledger (4 rows, +$2.40, 2026-09-30 02:20-02:23).
  duplicate_minute  the same pair closed twice in the same minute.
  not_applied       a close the ledger itself marked as not applied
                    (applied is False): the row exists, the money never
                    moved. A replayed SOLD re-logs the same trade at a NEW
                    timestamp, which is exactly why the minute-keyed
                    duplicate rule cannot see it — the keys differ.
  nonmarket_pair    a close whose pair is not a real BASE/USD exchange
                    market. Nothing of this class should exist after the
                    writer guard; it is here so a bypassed write path can
                    never be counted as a strategy outcome.

An ABSENT `applied` key is not this: the 43 legacy rows that predate the
marker were applied, and they stay in.

THE MARKET GUARD (Nov 6)
------------------------
The close writer now REFUSES a pair that is not a real USD market, so the
synthetic self-test class cannot reach the book again — FAKE/USD closed four
times through the GET OUT path on 2026-09-30, booking $+2.40 of fake P&L.
is_real_usd_pair() is that rule, and the writer calls it; nonmarkets() is
the read-back check that names anything the rule would have refused, so the
ledger's own history stays visible instead of being quietly rewritten.

Everything else -- including 400-2000 min holds, EXIT WATCH bulk-exit
minutes and instant <2 min closes -- is a real engine decision and stays
in. Bulk-exit minutes are correlated, not fabricated: they belong in a
clustering caveat, not in an exclusion list.
"""

import re

DEAD_HOLD_MIN = 2000.0
FAKE_PREFIX = "FAKE"

# A synthetic self-test names its pair so a human can see it; this is the
# same idea stated as a rule the writer can enforce before the write.
SYNTHETIC_BASES = ("FAKE", "TEST", "DEMO", "DUMMY", "SAMPLE", "SYNTH",
                   "MOCK", "PAPER")
# Kraken tickers are alphanumeric upper case: S, X, BTC, WIF, 1INCH, 1000SATS.
# The minimum is ONE character on purpose: S/USD (Sonic) is a real market and
# appears 90 times in the live book, so a two-character floor refused real
# closes — the exact error this rule must never make.
_BASE_RE = re.compile(r"^[A-Z0-9]{1,15}$")


def is_real_usd_pair(pair) -> bool:
    """True only for a pair the live ledger may book: BASE/USD, exchange-style.

    Deliberately syntactic. A universe lookup would be stronger, but the close
    writer must not depend on a market list that can be stale the day a coin
    lists, and refusing a real close is worse than admitting a fake one — so
    the rule rejects the shapes that cannot be markets (wrong quote, no slash,
    spaces, digits-only bases) and the names a self-test would use. It blocks
    the self-test class, not a determined forger.
    """
    text = str(pair or "").strip().upper()
    if text.count("/") != 1:
        return False
    base, quote = (part.strip() for part in text.split("/"))
    if quote != "USD" or not _BASE_RE.match(base):
        return False
    if not any(ch.isalpha() for ch in base):     # "123/USD" is not a ticker
        return False
    return not any(base.startswith(mark) for mark in SYNTHETIC_BASES)


def _held(rec, held_key):
    try:
        return float(rec.get(held_key))
    except (TypeError, ValueError):
        return None


def reason(rec, held_key="held_min", seen=None):
    """Why this record is an artifact, or None if it is a real outcome."""
    held = _held(rec, held_key)
    if held is not None and held > DEAD_HOLD_MIN:
        return "dead_engine_hold"
    pair = str(rec.get("pair") or "").strip().upper()
    if pair.startswith(FAKE_PREFIX):
        return "synthetic_pair"
    # An EMPTY pair is missing data, not a bad market: it must not be dropped
    # here, or a card built without a pair would vanish from a study silently.
    if pair and not is_real_usd_pair(pair):
        return "nonmarket_pair"
    # The ledger's own marker. applied is False: the close was recorded but
    # the account never took the money, so it never counted as a trade. The
    # replay class is named on its own line — a replayed SOLD carries a new
    # sold_at, so it is invisible to the minute-keyed rule below.
    if rec.get("applied") is False:
        if "already applied" in str(rec.get("note") or "").lower():
            return "not_applied_replay"
        return "not_applied"
    # Duplicate detection needs a real close timestamp. Study cards often omit
    # sold_at; without this guard every repeat pair collapses into one "dupe".
    stamp = str(rec.get("sold_at") or "").strip()
    if seen is not None and stamp:
        key = (pair, stamp[:16])
        if key in seen:
            return "duplicate_minute"
        seen.add(key)
    return None


def nonmarkets(records, since=None):
    """Rows whose pair is not a real USD market -- the ledger's own check.

    Not a filter: the writer refuses such a close now, so a hit here is either
    history (the 2026-09-30 FAKE/USD self-tests) or a write path that bypassed
    the guard, and that distinction is the point. `since` is a YYYY-MM-DD
    prefix on sold_at; an UNDATED non-market row is always reported, because
    it cannot be excused as history.
    """
    out = []
    for rec in records:
        pair = str(rec.get("pair") or "").strip()
        if not pair or is_real_usd_pair(pair):
            continue
        if since:
            stamp = str(rec.get("sold_at") or "")
            if stamp and stamp[:10] < since:
                continue
        out.append(rec)
    return out


def drop(records, held_key="held_min"):
    """Split records into (clean, dropped); dropped is [(reason, rec), ...]."""
    clean, dropped, seen = [], [], set()
    for rec in records:
        why = reason(rec, held_key=held_key, seen=seen)
        if why:
            dropped.append((why, rec))
        else:
            clean.append(rec)
    return clean, dropped


def note(dropped, label="ledger"):
    """One-line, per-reason disclosure of what was removed and what it carried."""
    if not dropped:
        return f"  {label}: no artifacts found"
    tally, money = {}, {}
    for why, rec in dropped:
        tally[why] = tally.get(why, 0) + 1
        money[why] = money.get(why, 0.0) + float(rec.get("pnl_net") or 0.0)
    parts = [f"{why} n={tally[why]} (${money[why]:+,.2f})" for why in sorted(tally)]
    return f"  {label}: dropped " + ", ".join(parts)
