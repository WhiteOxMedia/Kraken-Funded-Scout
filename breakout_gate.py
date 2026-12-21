"""THE BREAKOUT GATE — the one tournament change that measured a +80% win rate (Nov 15).

The tournament used to crown the coin with the loudest signal and fire it whatever
position it held in its own hour range. `scratch/tournament_study.py` graded the
crown rule itself on 154 champion decisions from the same 5m tape (chronological,
no lookahead, 60m forward, net of the 0.080% round trip, fit = earlier 92,
holdout = later 62):

  * crowning the LOWEST `pos_hour` buy ("buy the dip") is significantly WORSE
    than the shipped crown: holdout −0.259%/trade, 95% CI −0.454..−0.065.
  * vetoing cheap coins, or scoring conf + pos_hour, changes nothing
    (+0.02, CI −0.019..+0.062) — timing as a *ranking key* does not pay.
  * what does pay is the opposite end of the band: a champion sitting at the
    **top of its prior-hour range** — a breakout continuing — wins far more
    often than it loses.

| pos_hour ≥ | fit n | fit win% | fit net | hold n | hold win% | hold 95% CI | hold net | hold mean 95% CI |
|---|---|---|---|---|---|---|---|---|
| 0.80 | 28 | 82.1 | +0.690 | 13 | 61.5 | 35–88 | +0.626 | +0.050..+1.202 |
| **0.85** | 24 | **87.5** | **+0.752** | 12 | 66.7 | 40–93 | +0.705 | +0.101..+1.308 |
| 0.90 | 20 | 85.0 | +0.786 | 8 | 87.5 | 65–100 | +0.964 | +0.166..+1.761 |
| 0.95 | 12 | 91.7 | +0.790 | 7 | 100.0 | — | +1.107 | +0.245..+1.969 |

The band is monotone in both halves (the higher the range position, the better the
trade), which is why this is not a single lucky slice. 0.85 is the fit-chosen
threshold — the widest band that still clears in the holdout with 12 samples and
a mean CI excluding zero — and over the whole 45d it reads 80.6% wins (n=36,
+0.736%, CI +0.444..+1.029) against 18.6% for everything below it.

So the live rule shipped here: **a buy is only crowned and fired when its
`entry_quality` (its position in the prior hour's range) is at least 0.85.**
Nothing else moves — no threshold relaxed, no stop widened, no death-line
touched, no protective exit delayed, and the ranking flags stay off. A coin with
no measurement at all (`entry_quality is None`, e.g. too little history) still
fires on the shipped rule: the gate can only ever REMOVE a fire it can prove is
mislocated, never invent one.
"""
from __future__ import annotations

# THE STUDY'S FITTED THRESHOLD (Nov 15) — HISTORY, NEVER A LIVE FLOOR.
# It is kept because the study record must stay readable and comparable; the
# live floor is `floor()`, learned from the gate's own journal (Dec 11).
STUDY_GATE_MEASURED = 0.85

BREAKOUT_STUDY_V = 1

BREAKOUT_STUDY = {
    "measured_at": "2026-11-15",
    "source": "scratch/tournament_study.py",
    "method": ("154 champion decisions, chronological, no lookahead, 60m forward "
               "net of 0.080%; crown pool = top six buys by confidence; fit = "
               "earlier 92, holdout = later 62; threshold chosen on fit only"),
    "gate": "champion entry_quality >= the LEARNED floor (top of its prior-hour "
            "range); 0.85 was this study's fit, now history only",
    "fit_n": 24, "fit_win_pct": 87.5, "fit_net_per_dollar": 0.00752,
    "oos_n": 12, "oos_win_pct": 66.7, "oos_ci": [40, 93],
    "oos_net_per_dollar": 0.00705, "oos_mean_ci": [0.101, 1.308],
    "pooled_n": 36, "pooled_win_pct": 80.6, "pooled_net_per_dollar": 0.00736,
    "pooled_mean_ci": [0.444, 1.029],
    "below_n": 118, "below_win_pct": 18.6, "below_net_per_dollar": -0.00554,
    "rejected": {
        "crown_by_pos_hour": {"oos_delta": -0.259, "oos_ci": [-0.454, -0.065],
                              "why": "buying the lowest range position loses more than the shipped crown"},
        "crown_by_conf_plus_timing": {"oos_delta": 0.021, "oos_ci": [-0.019, 0.062],
                                      "why": "timing as a ranking key is noise"},
        "veto_high_pos_hour": {"oos_delta": -0.19, "oos_ci": [-0.365, -0.022],
                               "why": "vetoing the loudest movers costs, it does not save"},
    },
    "verdict": ("the 0.85 band measured 80.6% wins over 45d and clears the "
                "holdout; the LIVE floor is learned from the gate journal (Dec 11)"),
}


import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

# THE GATE'S OWN JOURNAL: one row per judged fire, so the next 45 days of live
# rows accumulate as evidence for or against the gate instead of evaporating
# into a log line. A veto is as much a record as a fire.
GATE_LOG = Path(__file__).resolve().with_name("contest_gate_log.jsonl")

# A JOURNAL THAT ONLY EVER GROWS is the point: it is the evidence. But it is
# also a TRACKED file, so a checkout / stash / restore can swap it back for its
# committed rows underneath a running gate — and nothing fails to write, so the
# failure warning in `record()` never fires. That is exactly what happened on
# Nov 20: the file went from 9,847 rows back to its 98 committed ones and four
# days of judged fires disappeared in silence. So the gate remembers the
# journal's shape beside it (in a sidecar, so a restart does not forget) and
# says so LOUDLY when the file comes back SHORTER than the last row it wrote,
# GONE, or with a last row OLDER than the last row it wrote.
WATERMARK_SUFFIX = ".watermark.json"


def _watermark_path(target: Path) -> Path:
    return target.with_name(target.name + WATERMARK_SUFFIX)


def _size(target: Path):
    """Bytes on disk, or None when there is no file. The cheap check."""
    try:
        return target.stat().st_size
    except OSError:
        return None


def _ts(raw):
    """A row timestamp as a real datetime (offsets differ across DST)."""
    try:
        return datetime.fromisoformat(str(raw))
    except (TypeError, ValueError):
        return None


def _last_row_ts(target: Path, size):
    """The `ts` of the file's last parseable row. Reads 8 KiB, never the file."""
    try:
        with open(target, "rb") as fh:
            fh.seek(max(0, (size or 0) - 8192))
            blob = fh.read()
    except OSError:
        return None
    for raw in reversed(blob.decode("utf-8", "replace").splitlines()):
        if not raw.strip():
            continue
        try:
            return json.loads(raw).get("ts")
        except Exception:                  # noqa: BLE001 - not a row, keep looking
            continue
    return None


def _read_watermark(target: Path):
    path = _watermark_path(target)
    try:
        wm = json.loads(path.read_text(encoding="utf-8"))
        return wm if isinstance(wm, dict) else None
    except FileNotFoundError:
        return None
    except Exception as exc:               # noqa: BLE001
        log.warning("gate journal watermark %s unreadable (%s) — re-baselining "
                    "from what is on disk", path, exc)
        return None


def _save_watermark(target: Path, size, last_ts, *, prev=None, reset=False) -> None:
    """Remember the journal's shape; a reported reset also leaves a trail here."""
    prev = prev or {}
    resets = list(prev.get("resets") or [])[-9:]
    if reset:
        resets.append({
            "seen": datetime.now(timezone.utc).astimezone().isoformat(),
            "bytes_before": prev.get("bytes"), "bytes_now": size or 0,
            "last_ts_before": prev.get("last_ts"), "last_ts_now": last_ts})
    path = _watermark_path(target)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps({"bytes": size or 0, "last_ts": last_ts,
                                   "resets": resets}), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:                 # noqa: BLE001 - a tripwire may not stop a fire
        log.warning("gate journal watermark %s could not be saved (%s) — a "
                    "reset would go unnoticed until the next successful write",
                    path, exc)


def _report_journal_loss(target: Path, wm: dict, size, last_ts, why: str) -> None:
    """The one line this journal could never write for itself."""
    was, now = int(wm.get("bytes") or 0), 0 if size is None else int(size)
    log.error(
        "GATE JOURNAL LOST ROWS — %s: %s. This gate last wrote %s bytes, last "
        "stamped %s; the file is now %s bytes, last stamped %s. Those rows "
        "were journalled and then erased, and nothing failed to write. The "
        "gate did not stop — grade the missing buys from their own "
        "entry_quality stamps (_gate_band_grade.py), and look for a "
        "checkout/stash/restore of the tracked contest_gate_log.jsonl before "
        "trusting the next gate read.",
        target, why, f"{was:,}", wm.get("last_ts"), f"{now:,}",
        last_ts or "no row")


def _journal_tripwire(target: Path) -> None:
    """Compare the journal on disk with the shape this gate last wrote.

    A normal row costs a `stat` and an 8 KiB tail read — the whole file is
    never scanned, because bytes and timestamps are all the evidence needed.
    """
    size, wm = _size(target), _read_watermark(target)
    last_ts = _last_row_ts(target, size)
    if not wm:                                       # never journalled here yet
        if size is not None:
            _save_watermark(target, size, last_ts)
        return
    wrote, tail = _ts(wm.get("last_ts")), _ts(last_ts)
    if size is None:
        why = "the journal file is gone"
    elif size < int(wm.get("bytes") or 0):
        why = "it is shorter than when this gate last wrote to it"
    elif wrote and tail and tail < wrote:
        why = ("its last row is older than the last row this gate wrote "
               "— it was rolled back in time")
    else:
        return
    _report_journal_loss(target, wm, size, last_ts, why)
    _save_watermark(target, size, last_ts, prev=wm, reset=True)


def _note_write(target: Path, ts: str) -> None:
    """Remember the journal's shape after a successful row."""
    _save_watermark(target, _size(target), ts, prev=_read_watermark(target))


# ── THE FLOOR (Dec 11): ONE owner, set by results ─────────────────────
# The gate carried two typed floors (0.85 the study's fit, 0.35 the Nov 24
# live dial) across six files, and they disagreed. A typed floor is a hand on
# the dial. This one is READ from the gate's own journal: the graded rows are
# joined to the trade book, and a floor only survives if the rows ABOVE it pay
# more than the rows below it. The journal's graded read showed the blocked
# set reaching +$1.00 MORE often than the passed set (29.5% vs 25.5%), so the
# learner starts from "no veto" and must earn any floor it sets.
FLOOR_FILE = Path(__file__).resolve().with_name("breakout_floor.json")
FLOOR_MIN_N = 200          # graded rows on EACH side before a floor is set
FLOOR_MIN_EDGE = 0.05      # the passed set must beat the blocked set by 5 points
FLOOR_STEP = 0.05
FLOOR_MAX = 0.95
FLOOR_FRESH_S = 86400.0    # a learned floor is good for one day
JOIN_WINDOW_S = 1800.0     # a fire matches its trade inside this window


def _save_floor(doc: dict) -> None:
    tmp = str(FLOOR_FILE) + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1)
        os.replace(tmp, FLOOR_FILE)
    except OSError as exc:               # noqa: BLE001 - a lost write keeps the old floor
        log.warning("breakout floor could not be saved (%s): %s", FLOOR_FILE, exc)


def _graded_rows(path=None):
    """The journal's graded fires: (entry_quality, net, reached +$1.00).

    A fire matches its trade by pair and by entry time (`sold_at - held_min`);
    the nearest fire inside JOIN_WINDOW_S is the trade's own. This is the same
    join `_gate_band_grade.py` reports on — the grader remains the report, and
    the floor it feeds is learned here, once, by the module that owns it.
    """
    target = Path(path) if path is not None else GATE_LOG
    trades = target.with_name("contest_trades.jsonl")
    books = []
    try:
        for line in trades.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict) or row.get("applied") is not True:
                continue
            if row.get("pnl_net") is None or not row.get("sold_at"):
                continue
            sold = _ts(row.get("sold_at"))
            try:
                held = float(row.get("held_min"))
            except (TypeError, ValueError):
                continue
            if sold is None:
                continue
            books.append({"pair": row.get("pair"),
                          "entry": sold - __import__("datetime").timedelta(minutes=held),
                          "net": float(row["pnl_net"])})
    except OSError:
        return []
    fires = []
    try:
        for line in target.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict) or row.get("source") != "scanner":
                continue
            if row.get("decision") not in ("fire", "unmeasured-fire"):
                continue
            if row.get("entry_quality") is None:
                continue
            ts = _ts(row.get("ts"))
            if ts is None:
                continue
            fires.append({"pair": row.get("pair"), "ts": ts,
                          "eq": float(row["entry_quality"])})
    except OSError:
        return []
    graded = []
    for b in books:
        best, best_gap = None, None
        for f in fires:
            if f["pair"] != b["pair"]:
                continue
            gap = abs((f["ts"] - b["entry"]).total_seconds())
            if gap <= JOIN_WINDOW_S and (best_gap is None or gap < best_gap):
                best, best_gap = f, gap
        if best is not None:
            graded.append({"eq": best["eq"], "net": b["net"],
                           "reached": b["net"] >= 1.0})
    return graded


def learn_floor(rows=None, path=None) -> dict:
    """Set the floor from graded results, or admit everything until it can."""
    graded = list(rows) if rows is not None else _graded_rows(path)
    n = len(graded)
    doc = {"learned_at": datetime.now(timezone.utc).astimezone().isoformat(),
           "n_graded": n, "min_n": FLOOR_MIN_N,
           "source": (Path(path) if path is not None else GATE_LOG).name,
           "value": 0.0}
    if n < FLOOR_MIN_N:
        doc["reason"] = (f"{n} graded rows (need {FLOOR_MIN_N}) — the floor can "
                         f"veto nothing until its own results exist")
        _save_floor(doc)
        log.info("BREAKOUT FLOOR %.2f — %s", doc["value"], doc["reason"])
        return doc
    # THE TEST IS THE ONE THE JOURNAL ALREADY ANSWERED: does the set ABOVE a
    # floor reach +$1.00 more often than the set below it? A floor that does
    # not clear the blocked set by a real margin is a veto that costs fires
    # and buys nothing, so it is not set. Money alone is not enough either:
    # a 1-point hit difference on 200 rows is noise, not a result.
    best = None
    for i in range(1, int(round(FLOOR_MAX / FLOOR_STEP)) + 1):
        f = round(i * FLOOR_STEP, 2)
        passed = [g for g in graded if g["eq"] >= f]
        blocked = [g for g in graded if g["eq"] < f]
        if len(passed) < FLOOR_MIN_N or len(blocked) < FLOOR_MIN_N:
            continue
        p_hit = sum(1 for g in passed if g["reached"]) / float(len(passed))
        b_hit = sum(1 for g in blocked if g["reached"]) / float(len(blocked))
        edge = p_hit - b_hit
        if edge < FLOOR_MIN_EDGE:
            continue
        key = (round(edge, 6), -f)                 # biggest edge, fewest vetoes
        if best is None or key > best[0]:
            best = (key, f, passed, blocked)
    if best is None:
        doc["value"] = 0.0
        doc["prior_read"] = ("the journal's graded read (Nov audit) had the "
                             "blocked set reaching +$1.00 MORE often than the "
                             "passed set, 29.5% vs 25.5%")
        doc["reason"] = (f"no floor above 0.00 lifted the +$1.00 rate over the "
                         f"blocked set by {FLOOR_MIN_EDGE*100:.0f} points on "
                         f"{n} graded rows — the veto does not pay, so nothing "
                         f"is vetoed")
        _save_floor(doc)
        log.info("BREAKOUT FLOOR %.2f — %s", doc["value"], doc["reason"])
        return doc
    _key, f, passed, blocked = best
    p_hit = sum(1 for g in passed if g["reached"]) / float(len(passed))
    p_net = sum(g["net"] for g in passed) / float(len(passed))
    b_hit = (sum(1 for g in blocked if g["reached"]) / float(len(blocked))
             if blocked else None)
    b_net = (sum(g["net"] for g in blocked) / float(len(blocked))
             if blocked else None)
    doc.update({
        "value": f, "passed_n": len(passed),
        "passed_hit_pct": round(p_hit * 100.0, 1),
        "passed_mean_net_usd": round(p_net, 4),
        "blocked_n": len(blocked),
        "blocked_hit_pct": (round(b_hit * 100.0, 1) if b_hit is not None else None),
        "blocked_mean_net_usd": (round(b_net, 4) if b_net is not None else None),
    })
    doc["reason"] = (
        f"floor {f:.2f} from {n} graded rows: above it {p_hit*100:.1f}% reach "
        f"+$1.00 (n={len(passed)}, mean ${p_net:+.2f})"
        + (f" vs {b_hit*100:.1f}% below it (n={len(blocked)}, mean ${b_net:+.2f})"
           if b_hit is not None else " and nothing sits below it"))
    _save_floor(doc)
    log.info("BREAKOUT FLOOR %.2f — %s", f, doc["reason"])
    return doc


_FLOOR_CACHE = {"at": 0.0, "doc": None}


def floor(force: bool = False) -> float:
    """THE live gate floor: one value, owned here, set by results."""
    now = time.time()
    cached = _FLOOR_CACHE.get("doc")
    if not force and cached and now - float(_FLOOR_CACHE.get("at") or 0) < 3600.0:
        return float(cached.get("value") or 0.0)
    doc = None
    try:
        doc = json.loads(FLOOR_FILE.read_text(encoding="utf-8"))
        if now - FLOOR_FILE.stat().st_mtime > FLOOR_FRESH_S:
            doc = None
    except (OSError, ValueError, TypeError):
        doc = None
    if not isinstance(doc, dict) or "value" not in doc:
        doc = learn_floor()
    _FLOOR_CACHE.update({"at": now, "doc": doc})
    return float(doc.get("value") or 0.0)


def floor_doc() -> dict:
    """The floor and where it came from, for the plate and the log."""
    floor()
    return dict(_FLOOR_CACHE.get("doc") or {})


def passes(entry_quality, minimum: float | None = None) -> bool:
    """True when a fire may proceed. No measurement -> ship the old rule.

    `minimum` defaults to the LEARNED floor. There is no typed floor left for
    a caller to pass, and none to disagree with: `floor()` is the one owner.
    """
    if entry_quality is None:
        return True
    if minimum is None:
        minimum = floor()
    try:
        return float(entry_quality) >= float(minimum)
    except (TypeError, ValueError):
        return True


def measure(exchange, pair: str, limit: int = 720):
    """The champion's position in its prior hour range, read from the pair's
    own hourly bars — the same number the live deep read stamps when it has a
    frame in hand. Fail-soft: no client, no bars, no verdict."""
    try:
        import scanner as _sc
        bars = exchange.fetch_ohlcv(pair, timeframe="1h", limit=limit)
        if not bars:
            return None
        return _sc._entry_quality(_sc._ohlcv_to_df(bars[-limit:]))
    except Exception as exc:               # noqa: BLE001 - measurement is optional
        log.debug("breakout measure(%s) unavailable: %s", pair, exc)
        return None


def record(pair: str, decision: str, entry_quality, *, route: str = "",
           confidence=None, cfg=None, path=None, source: str = "scanner") -> dict:
    """Write one gate-journal row. Never raises: a broken write must not stop
    a fire the gate already allowed."""
    row = {
        "ts": datetime.now(timezone.utc).astimezone().isoformat(),
        "pair": pair, "route": route, "decision": decision,
        # WHO wrote it: the running scanner's own cycles say "scanner"; a
        # replay/probe label themselves, so the journal can be classified
        # row-by-row instead of trusted on faith.
        "source": source,
        "entry_quality": None if entry_quality is None else round(float(entry_quality), 4),
        # THE FLOOR THAT ACTUALLY JUDGED THIS ROW: the one learned value, read
        # from the journal this row joins. A second copy could only disagree.
        "gate_min": floor(),
        "confidence": None if confidence is None else float(confidence),
        "gate_v": BREAKOUT_STUDY_V,
        "pooled_win_pct": BREAKOUT_STUDY["pooled_win_pct"],
        "pooled_n": BREAKOUT_STUDY["pooled_n"],
        "oos_win_pct": BREAKOUT_STUDY["oos_win_pct"],
        "oos_ci": BREAKOUT_STUDY["oos_ci"],
        "oos_net_per_dollar": BREAKOUT_STUDY["oos_net_per_dollar"],
    }
    target = Path(path) if path is not None else GATE_LOG
    try:
        # A journal swapped back to an older, shorter copy is the OTHER way
        # rows vanish without a failed write (Nov 16-19). Check before the
        # append, never instead of it: a tripwire may not stop a fire.
        _journal_tripwire(target)
    except Exception as exc:               # noqa: BLE001
        log.warning("gate journal tripwire failed on %s: %s", target, exc)
    try:
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
    except Exception as exc:               # noqa: BLE001
        # A journal that cannot write is a BLIND STUDY, not a trace. This used
        # to log at debug, so a broken or unwritable journal left no line in
        # scanner.log at all.
        log.warning("gate journal write FAILED (%s): %s — this %s row for %s "
                    "was NOT recorded", target, exc, decision, pair)
    else:
        try:
            _note_write(target, row["ts"])
        except Exception as exc:           # noqa: BLE001
            log.warning("gate journal watermark not updated for %s: %s",
                        target, exc)
    return row


def evaluate(pair: str, signal, *, cfg=None, exchange=None, route: str = "",
             path=None, source: str = "scanner"):
    """THE FIRE CHOKE POINT every route calls before it fires.

    Returns `(ok, entry_quality)`. A buy whose measured range position is below
    the gate is REFUSED and journalled; a measured breakout is allowed and
    journalled; an unmeasurable buy keeps the old behaviour (and says so), so
    the gate can only ever remove a fire it can prove is mislocated.
    """
    eq = getattr(signal, "entry_quality", None)
    on = bool(getattr(cfg, "champion_breakout_gate", True))
    minimum = floor()
    if not on:
        return True, eq
    if eq is None and exchange is not None:
        eq = measure(exchange, pair)
        if eq is not None:
            try:
                signal.entry_quality = eq
            except Exception:              # noqa: BLE001 - slotted signals
                pass
    ok = passes(eq, minimum)
    record(pair, "unmeasured-fire" if eq is None else ("fire" if ok else "veto"),
           eq, route=route, confidence=getattr(signal, "confidence", None),
           cfg=cfg, path=path, source=source)
    if not ok:
        log.info("  BREAKOUT GATE: %s sits %.2f in its prior-hour range "
                 "(need >= %.2f) — not a breakout, no fire (%s)",
                 pair, float(eq), minimum, route or "fire")
    return ok, eq
