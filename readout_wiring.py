"""Console readout fields -> real Overwatch entry and size decisions.

Every wired field has its own plate_wiring dial (default OFF, live files ON).
The extractors below read ONLY existing on-disk data/ledgers.  The pure
``apply_readout_tune`` function changes the Overwatch entry-confidence bias
and/or size multiplier; dial OFF leaves both unchanged.  No field is removed
from the console.

One field is honestly listed as not wired (see UNREACHABLE):
  * jackpot     - external pool HTTP view, no scanner ledger or trade outcome

The cache strip is wired: the console writes plate cache hits / requests /
misses and a timestamp to plate_cache_state.json once per render cycle, and
this module reads it for the scanner's entry gate and size decision.
"""
from __future__ import annotations

import json
import os
import stat
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# ── decision steps (small, reversible when the dial is set to 0) ─────────
TIGHTEN_CONF_STEP = 0.5       # pickier entry bar (+0.5 pt)
TIGHTEN_SIZE_MULT = 0.9       # smaller ticket
LOOSEN_CONF_STEP = -0.5       # easier entry bar (-0.5 pt)
WATCHDOG_REPEAT_MIN = 3       # a lesson must repeat this many times
WATCHDOG_LOW_WIN_RATE = 0.50
POPUP_SELL_RATE_BAR = 0.50    # half or more recent popups are exits
SUPPRESSION_RATE_BAR = 0.80   # 80%+ of candidates suppressed -> gate strict
BURIED_LEFT_USD_BAR = 1.0     # > $1 theoretical money left by gates
HER_WORDS_URGENT_BAR = 0.30   # 30%+ recent voice lines are exits
WATCHER_STALE_S = 180.0       # light panel marks a row SILENT after 180s
BONES_RESIDUAL_USD_BAR = 1.0  # contest balance vs ledger residual
CACHE_HIT_RATE_BAR = 0.50     # below half hits = stale plate cache
CACHE_MIN_REQUESTS = 1        # one request is enough to compute a rate
CACHE_STRIP_CONF_STEP = 0.5   # entry gate tightens by this many points
CACHE_STRIP_SIZE_MULT = 0.9   # size steps down
READOUT_CACHE_S = 10.0

UNREACHABLE = {
    "jackpot": ("external pool view only; needs one scanner-written outcome "
                "number: jackpot draw -> contest trade ID -> net USD"),
}

_CACHE = {"ts": 0.0, "doc": None}


def _now_aware(now=None):
    if now is None:
        return datetime.now().astimezone()
    if isinstance(now, datetime):
        return now if now.tzinfo else now.astimezone()
    try:
        t = datetime.fromisoformat(str(now).replace("Z", "+00:00"))
        return t if t.tzinfo else t.astimezone()
    except Exception:
        return datetime.now().astimezone()


def _read_json(path, default=None):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else default
    except Exception:
        return default


def _tail_lines(path, n=200, max_bytes=2_000_000):
    """Read the last n non-empty lines without loading a huge ledger whole."""
    p = Path(path)
    try:
        size = p.stat().st_size
        with p.open("rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
                fh.readline()
            data = fh.read()
        lines = data.decode("utf-8", errors="replace").splitlines()
        return [x for x in lines if x.strip()][-int(n):]
    except Exception:
        return []


def _parse_ts(value):
    if isinstance(value, (int, float)):
        try:
            v = float(value)
            if v > 1e11:
                v /= 1000.0
            return datetime.fromtimestamp(v, tz=timezone.utc)
        except Exception:
            return None
    if not value:
        return None
    try:
        t = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        return t if t.tzinfo else t.astimezone()
    except Exception:
        return None


def _f(value):
    try:
        if value is None or value == "":
            return None
        v = float(value)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


# ── Group A: Watchdog playbook, lessons, win rate ───────────────────────
def watchdog_input(now=None, reports_path=None, learning_path=None):
    """Repeated lesson count + win rate from the watchdog/learning ledgers."""
    try:
        import contest_watchdog as cw
        rp = Path(reports_path) if reports_path else cw.REPORT_FILE
        if not reports_path and not rp.exists():
            reports = []
        else:
            reports = cw.load_reports(rp)
        if reports:
            text_counts = {}
            wins_n = 0.0
            wins_sum = 0.0
            for rec in reports:
                for key in ("lessons", "mistakes"):
                    for item in (rec.get(key) or []):
                        text = str(item).strip().lower()
                        if text:
                            text_counts[text] = text_counts.get(text, 0) + 1
                tr = rec.get("trades") or {}
                n = _f(tr.get("n")) or 0.0
                wr = _f(tr.get("win_rate"))
                if wr is not None and n > 0:
                    if wr > 1.0:
                        wr /= 100.0
                    wins_n += n
                    wins_sum += wr * n
            repeated = max(text_counts.values()) if text_counts else 0
            win_rate = (wins_sum / wins_n) if wins_n > 0 else None
            if repeated > 0 or win_rate is not None:
                return {"available": True, "source": "contest_watchdog",
                        "repeated_lesson_count": int(repeated),
                        "win_rate": (round(float(win_rate), 4)
                                     if win_rate is not None else None)}
    except Exception:
        pass
    path = Path(learning_path) if learning_path else (ROOT / "overwatch_learning.json")
    doc = _read_json(path, {})
    if not doc:
        return {"available": False, "repeated_lesson_count": 0, "win_rate": None}
    mistakes = doc.get("mistakes") or {}
    counts = []
    if isinstance(mistakes, dict):
        counts.extend(int(v) for v in mistakes.values()
                      if isinstance(v, (int, float)))
    top = doc.get("top_mistake") or {}
    if isinstance(top, dict) and isinstance(top.get("count"), (int, float)):
        counts.append(int(top["count"]))
    repeated = max(counts) if counts else 0
    n_sum = 0.0
    wr_sum = 0.0
    for ctx in (doc.get("contexts") or {}).values():
        if not isinstance(ctx, dict):
            continue
        n = _f(ctx.get("n")) or 0.0
        wr = _f(ctx.get("win_rate"))
        if wr is not None and n > 0:
            if wr > 1.0:
                wr /= 100.0
            n_sum += n
            wr_sum += wr * n
    win_rate = (wr_sum / n_sum) if n_sum > 0 else None
    return {"available": True, "source": "overwatch_learning",
            "repeated_lesson_count": int(repeated),
            "win_rate": (round(float(win_rate), 4)
                         if win_rate is not None else None)}


# ── Group B: Setup ETA, rolling ETA, weekly projection, mover ledger ─────
def setup_eta_input(now=None, report=None):
    """Best setup-route mean net per trade from stamped applied closes."""
    if report is None:
        try:
            import contest_account as ca
            report = ca.rolling_eta_report()
        except Exception:
            report = {}
    rows = []
    for key in ("route", "tide", "family"):
        for w in ((report.get("setup") or {}).get(key) or []):
            if int(w.get("n") or 0) <= 0:
                continue
            mean = _f(w.get("mean_net"))
            if mean is None:
                continue
            rows.append((mean, int(w.get("n") or 0), str(w.get("label") or "?")))
    if not rows:
        return {"available": False, "best_mean_net": None, "label": None}
    best_mean, n, label = max(rows, key=lambda x: x[0])
    return {"available": True, "best_mean_net": best_mean,
            "n": n, "label": label}


def rolling_eta_input(now=None, report=None):
    """Current-contest rolling ETA rate ($/day) from applied closes."""
    if report is None:
        try:
            import contest_account as ca
            report = ca.rolling_eta_report()
        except Exception:
            report = {}
    windows = report.get("windows") or []
    if not windows:
        return {"available": False, "rate_per_day": None, "eta_weeks": None}
    chosen = next((w for w in windows
                   if str(w.get("label") or "") == "CURRENT CONTEST"), windows[0])
    rate = _f(chosen.get("rate_per_day"))
    if rate is None:
        return {"available": False, "rate_per_day": None,
                "eta_weeks": None, "label": chosen.get("label")}
    return {"available": True, "rate_per_day": rate,
            "eta_weeks": _f(chosen.get("eta_weeks")),
            "net": _f(chosen.get("net")), "n": int(chosen.get("n") or 0),
            "label": str(chosen.get("label") or "CURRENT CONTEST"),
            "edge": chosen.get("edge")}


def weekly_projection_input(now=None, path=None):
    """Recent-20 mean net per trade from the weekly projection ledger."""
    p = Path(path) if path else (ROOT / "weekly_projection.json")
    doc = _read_json(p, {})
    proj = doc.get("projection") or {}
    r20 = proj.get("recent20") or {}
    mean = _f(r20.get("mean"))
    if mean is None:
        return {"available": False, "recent20_mean": None,
                "weekly_supported": None}
    return {"available": True, "recent20_mean": mean,
            "win_rate": _f(r20.get("win_rate")),
            "rate_per_day": _f(r20.get("rate_per_day")),
            "weekly_supported": bool(proj.get("weekly_supported"))}


def mover_ledger_input(now=None, ledgers=None):
    """Scout contest mover net USD from the mover ledger plate."""
    if ledgers is None:
        try:
            import mover_ledgers as ml
            ledgers = ml.side_by_side()
        except Exception:
            ledgers = {}
    scout = ledgers.get("scout") or {}
    closed = int(scout.get("closed") or 0)
    net = _f(scout.get("net"))
    if closed <= 0 or net is None:
        return {"available": False, "scout_net": None, "closed": closed,
                "win_rate": _f(scout.get("win_rate"))}
    return {"available": True, "scout_net": net, "closed": closed,
            "win_rate": _f(scout.get("win_rate")),
            "mean": _f(scout.get("mean"))}


# ── Group C: ledger-backed console fields ────────────────────────────────
def popup_history_input(now=None, path=None):
    """Share of sell/GET-OUT popups in the recent popup history."""
    p = Path(path) if path else (ROOT / "popups.jsonl")
    lines = _tail_lines(p, n=100)
    total = sells = 0
    for line in lines:
        try:
            d = json.loads(line)
        except Exception:
            continue
        if str(d.get("kind") or "").upper() == "TEST":
            continue
        total += 1
        kind = str(d.get("kind") or "").upper()
        title = str(d.get("title") or "").upper()
        if any(x in kind for x in ("OUT", "SELL")) or "SELL" in title:
            sells += 1
    if total <= 0:
        return {"available": False, "sell_rate": None, "n": 0}
    return {"available": True, "sell_rate": round(sells / total, 4),
            "sells": sells, "n": total}


def suppression_strip_input(now=None, suppressions_path=None, popups_path=None):
    """Suppression rate over the trailing 24h: suppressions / (supp + fired)."""
    now_dt = _now_aware(now)
    cutoff = now_dt - timedelta(hours=24)
    sp = Path(suppressions_path) if suppressions_path else (
        ROOT / "popup_suppressions.jsonl")
    sup = 0
    for line in _tail_lines(sp, n=2000):
        try:
            d = json.loads(line)
        except Exception:
            continue
        ts = _parse_ts(d.get("ts"))
        if ts is not None and ts >= cutoff:
            sup += 1
    pp = Path(popups_path) if popups_path else (ROOT / "popups.jsonl")
    fired = 0
    for line in _tail_lines(pp, n=1000):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if str(d.get("kind") or "").upper() == "TEST":
            continue
        ts = _parse_ts(d.get("ts"))
        if ts is not None and ts >= cutoff:
            fired += 1
    denom = sup + fired
    if denom <= 0:
        return {"available": False, "suppression_rate": None,
                "suppressions": sup, "fired": fired}
    return {"available": True,
            "suppression_rate": round(sup / denom, 4),
            "suppressions": sup, "fired": fired}


def buried_popups_input(now=None, path=None):
    """Latest theoretical money the gates left on the table (system_left)."""
    if path:
        p = Path(path)
        doc = _read_json(p, {})
    else:
        try:
            import wire_health as _wh_bp
            got = _wh_bp.gate_input("discipline_state.json",
                                    gate="buried_popups", now=now)
            if not got.get("ok"):
                return {"available": False, "system_left": None,
                        "buried_payers": 0, "wire_alert": got.get("reason")}
            doc = got.get("value") or {}
        except Exception as exc:
            return {"available": False, "system_left": None,
                    "buried_payers": 0, "wire_alert": str(exc)}
    hist = doc.get("history") or []
    if not hist:
        return {"available": False, "system_left": None, "buried_payers": 0}
    last = hist[-1] or {}
    sys_left = _f(last.get("system_left"))
    if sys_left is None:
        sys_left = _f(last.get("total_left"))
    if sys_left is None:
        return {"available": False, "system_left": None, "buried_payers": 0}
    return {"available": True, "system_left": sys_left,
            "buried_payers": len(last.get("system_pairs") or []),
            "buried_duds": len(last.get("system_duds") or []),
            "date": last.get("date"), "rot": last.get("rot")}


def her_words_input(now=None, path=None):
    """Share of urgent exit lines in the recent voice history."""
    p = Path(path) if path else (ROOT / "voice_log.jsonl")
    lines = _tail_lines(p, n=30)
    total = urgent = 0
    for line in lines:
        try:
            d = json.loads(line)
        except Exception:
            continue
        text = str(d.get("text") or "").upper()
        total += 1
        if any(x in text for x in ("GET OUT", "STOPPED OUT", "SELL NOW")):
            urgent += 1
    if total <= 0:
        return {"available": False, "urgent_rate": None, "n": 0}
    return {"available": True, "urgent_rate": round(urgent / total, 4),
            "urgent": urgent, "n": total}


def light_panel_input(now=None, path=None):
    """Count of watched rows whose liveness check is stale (> 180s)."""
    p = Path(path) if path else (ROOT / "contest_watch.json")
    doc = _read_json(p, {})
    if not doc:
        return {"available": False, "stale_count": 0, "max_age_s": None,
                "watched": 0}
    now_ts = _now_aware(now).timestamp()
    stale = 0
    max_age = None
    for row in doc.values():
        if not isinstance(row, dict):
            continue
        raw = (row.get("checked_ts") if row.get("checked_ts") is not None
               else row.get("last_checked"))
        ts = _parse_ts(raw)
        if ts is None:
            stale += 1
            continue
        age = max(0.0, now_ts - ts.timestamp())
        max_age = age if max_age is None else max(max_age, age)
        if age > WATCHER_STALE_S:
            stale += 1
    return {"available": True, "stale_count": stale,
            "max_age_s": (round(max_age, 2) if max_age is not None else None),
            "watched": len(doc)}


def cache_strip_path(path=None) -> Path:
    if path is not None:
        return Path(path)
    explicit = os.environ.get("SCOUT_PLATE_CACHE_FILE")
    if explicit:
        return Path(explicit)
    return ROOT / "plate_cache_state.json"


def write_cache_strip_state(doc: dict, path=None) -> dict:
    """Persist plate cache hits / requests / misses and a timestamp."""
    p = cache_strip_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    import time as _time
    # Unique temp per write: overlapping Streamlit reruns in one process
    # must never share a temp name or one rename steals the other's file.
    tmp = p.with_suffix(p.suffix + f".tmp.{os.getpid()}.{_time.time_ns()}")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n",
                   encoding="utf-8")
    # Windows refuses os.replace while another process has the target open
    # (scanner/console read it).  Retry briefly instead of losing the write
    # or spilling a half-written state file.
    last_exc = None
    for _ in range(10):
        try:
            os.replace(tmp, p)
            return doc
        except (PermissionError, FileNotFoundError) as exc:
            last_exc = exc
            _time.sleep(0.1)
    try:
        tmp.unlink()
    except OSError:
        pass
    if last_exc is not None:
        raise last_exc
    return doc


def cache_strip_input(now=None, path=None):
    """Read persisted plate cache counters; low hit rate = stale cache."""
    p = cache_strip_path(path)
    doc = _read_json(p, {})
    if not doc:
        return {"available": False, "hits": 0, "requests": 0, "misses": 0,
                "hit_rate": None, "timestamp": None, "age_s": None,
                "low_hit_rate": False}
    try:
        hits = int(doc.get("hits") or 0)
        requests = int(doc.get("requests") or 0)
        misses = doc.get("misses")
        misses = int(misses) if misses is not None else max(0, requests - hits)
    except (TypeError, ValueError):
        return {"available": False, "hits": 0, "requests": 0, "misses": 0,
                "hit_rate": None, "timestamp": None, "age_s": None,
                "low_hit_rate": False}
    rate = _f(doc.get("hit_rate"))
    if rate is None and requests > 0:
        rate = hits / float(requests)
    raw_ts = None
    for key in ("timestamp", "ts", "updated_ts", "updated_at"):
        if doc.get(key) not in (None, ""):
            raw_ts = doc.get(key)
            break
    parsed = _parse_ts(raw_ts)
    age = None
    if parsed is not None:
        age = round(max(0.0, _now_aware(now).timestamp() - parsed.timestamp()), 2)
    available = requests >= CACHE_MIN_REQUESTS and rate is not None
    low = bool(available and rate < CACHE_HIT_RATE_BAR)
    return {"available": available, "hits": hits, "requests": requests,
            "misses": misses, "hit_rate": (round(float(rate), 4)
                                             if rate is not None else None),
            "timestamp": raw_ts, "age_s": age, "low_hit_rate": low,
            "source": str(p)}


def bones_input(now=None, ledger=None):
    """Absolute contest balance-vs-ledger residual (integrity gap USD)."""
    if ledger is None:
        try:
            import contest_account as ca
            ledger = ca.contest_ledger()
        except Exception:
            ledger = {}
    residual = _f(ledger.get("residual"))
    if residual is None:
        return {"available": False, "residual_abs": None, "residual": None}
    return {"available": True, "residual": residual,
            "residual_abs": abs(residual), "rows": int(ledger.get("rows") or 0)}


def collect_inputs(now=None, use_cache=True):
    """Collect every wired readout input from disk (fail-soft)."""
    if now is None and use_cache:
        age = time.time() - float(_CACHE.get("ts") or 0.0)
        if _CACHE.get("doc") is not None and age < READOUT_CACHE_S:
            return json.loads(json.dumps(_CACHE["doc"]))
    doc = {
        "watchdog": watchdog_input(now),
        "setup_eta": setup_eta_input(now),
        "rolling_eta": rolling_eta_input(now),
        "weekly_projection": weekly_projection_input(now),
        "mover_ledger": mover_ledger_input(now),
        "popup_history": popup_history_input(now),
        "suppression_strip": suppression_strip_input(now),
        "buried_popups": buried_popups_input(now),
        "her_words": her_words_input(now),
        "light_panel": light_panel_input(now),
        "bones": bones_input(now),
        "cache_strip": cache_strip_input(now),
    }
    if now is None:
        _CACHE["ts"] = time.time()
        _CACHE["doc"] = json.loads(json.dumps(doc))
    return doc


# ── decision application (pure: callers pass inputs and dials) ───────────
def apply_readout_tune(conf, size, inputs=None, dials=None, clamp=None):
    """Apply wired readout fields to Overwatch entry bias and size.

    ``clamp(value, low, high)`` is passed by overwatch_optimizer so its own
    rails remain the only clamp.  Returns (conf, size, notes).
    """
    conf = float(conf)
    size = float(size)
    inputs = inputs or {}
    dials = dials or {}
    notes = []

    def _set_both(c, s):
        nonlocal conf, size
        if clamp is None:
            conf, size = c, s
        else:
            conf = clamp(c, -5.0, 5.0)
            size = clamp(s, 0.5, 1.5)

    # Watchdog: a repeated lesson becomes a weight on entry bar + size.
    wd = inputs.get("watchdog") or {}
    if dials.get("watchdog_lesson_wired") and wd.get("available"):
        repeated = int(wd.get("repeated_lesson_count") or 0)
        if repeated >= WATCHDOG_REPEAT_MIN:
            wr = _f(wd.get("win_rate"))
            factor = 1.0 if (wr is None or wr < WATCHDOG_LOW_WIN_RATE) else 0.5
            _set_both(conf + TIGHTEN_CONF_STEP * factor,
                      size * (1.0 - (1.0 - TIGHTEN_SIZE_MULT) * factor))
            notes.append(
                f"watchdog lesson repeated {repeated}x (win rate {wr}): "
                f"entry {TIGHTEN_CONF_STEP * factor:+.2f} pt, "
                f"size x{1.0 - (1.0 - TIGHTEN_SIZE_MULT) * factor:.2f}")

    # Setup ETA: best setup subset has no positive mean -> pickier/smaller.
    se = inputs.get("setup_eta") or {}
    if dials.get("setup_eta_wired") and se.get("available"):
        if float(se.get("best_mean_net") or 0.0) <= 0.0:
            _set_both(conf + TIGHTEN_CONF_STEP, size * TIGHTEN_SIZE_MULT)
            notes.append(
                f"setup ETA best mean {se.get('best_mean_net')} ({se.get('label')})"
                f" <= 0: entry +{TIGHTEN_CONF_STEP:.1f} pt, size x{TIGHTEN_SIZE_MULT:.2f}")

    # Rolling ETA: current-contest realized rate <= 0 -> pickier/smaller.
    re_ = inputs.get("rolling_eta") or {}
    if dials.get("rolling_eta_wired") and re_.get("available"):
        rate = _f(re_.get("rate_per_day"))
        if rate is not None and rate <= 0.0:
            _set_both(conf + TIGHTEN_CONF_STEP, size * TIGHTEN_SIZE_MULT)
            notes.append(
                f"rolling ETA rate ${rate:+.2f}/day <= 0: entry "
                f"+{TIGHTEN_CONF_STEP:.1f} pt, size x{TIGHTEN_SIZE_MULT:.2f}")

    # Weekly projection: recent-20 mean per trade <= 0 -> pickier/smaller.
    wp = inputs.get("weekly_projection") or {}
    if dials.get("weekly_projection_wired") and wp.get("available"):
        mean = _f(wp.get("recent20_mean"))
        if mean is not None and mean <= 0.0:
            _set_both(conf + TIGHTEN_CONF_STEP, size * TIGHTEN_SIZE_MULT)
            notes.append(
                f"weekly projection recent20 mean ${mean:+.2f}/trade <= 0: "
                f"entry +{TIGHTEN_CONF_STEP:.1f} pt, size x{TIGHTEN_SIZE_MULT:.2f}")

    # Mover ledger: Scout contest mover net < 0 -> pickier/smaller.
    ml = inputs.get("mover_ledger") or {}
    if dials.get("mover_ledger_wired") and ml.get("available"):
        net = _f(ml.get("scout_net"))
        if net is not None and net < 0.0:
            _set_both(conf + TIGHTEN_CONF_STEP, size * TIGHTEN_SIZE_MULT)
            notes.append(
                f"mover ledger scout net ${net:+.2f} < 0: entry "
                f"+{TIGHTEN_CONF_STEP:.1f} pt, size x{TIGHTEN_SIZE_MULT:.2f}")

    # Popup history: exits dominate recent popups -> pickier/smaller.
    ph = inputs.get("popup_history") or {}
    if dials.get("popup_history_wired") and ph.get("available"):
        rate = _f(ph.get("sell_rate"))
        if rate is not None and rate >= POPUP_SELL_RATE_BAR:
            _set_both(conf + TIGHTEN_CONF_STEP, size * TIGHTEN_SIZE_MULT)
            notes.append(
                f"popup history sell share {rate:.2f} >= {POPUP_SELL_RATE_BAR}: "
                f"entry +{TIGHTEN_CONF_STEP:.1f} pt, size x{TIGHTEN_SIZE_MULT:.2f}")

    # Suppression strip: most candidates buried -> gate is too strict -> loosen.
    ss = inputs.get("suppression_strip") or {}
    if dials.get("suppression_strip_wired") and ss.get("available"):
        rate = _f(ss.get("suppression_rate"))
        if rate is not None and rate >= SUPPRESSION_RATE_BAR:
            _set_both(conf + LOOSEN_CONF_STEP, size)
            notes.append(
                f"suppression rate {rate:.2f} >= {SUPPRESSION_RATE_BAR}: "
                f"entry {LOOSEN_CONF_STEP:+.1f} pt (gate too strict)")

    # Buried popups: theoretical money left by gates > $1 -> loosen entry.
    bp = inputs.get("buried_popups") or {}
    if dials.get("buried_popups_wired") and bp.get("available"):
        left = _f(bp.get("system_left"))
        if left is not None and left > BURIED_LEFT_USD_BAR:
            _set_both(conf + LOOSEN_CONF_STEP, size)
            notes.append(
                f"buried popups system_left ${left:+.2f} > ${BURIED_LEFT_USD_BAR:.0f}: "
                f"entry {LOOSEN_CONF_STEP:+.1f} pt")

    # Her words: urgent exit lines dominate recent voice -> pickier/smaller.
    hw = inputs.get("her_words") or {}
    if dials.get("her_words_wired") and hw.get("available"):
        rate = _f(hw.get("urgent_rate"))
        if rate is not None and rate >= HER_WORDS_URGENT_BAR:
            _set_both(conf + TIGHTEN_CONF_STEP, size * TIGHTEN_SIZE_MULT)
            notes.append(
                f"her words urgent rate {rate:.2f} >= {HER_WORDS_URGENT_BAR}: "
                f"entry +{TIGHTEN_CONF_STEP:.1f} pt, size x{TIGHTEN_SIZE_MULT:.2f}")

    # Light panel: watched rows silent -> exit watch unhealthy -> pickier/smaller.
    lp = inputs.get("light_panel") or {}
    if dials.get("light_panel_wired") and lp.get("available"):
        stale = int(lp.get("stale_count") or 0)
        if stale > 0:
            _set_both(conf + TIGHTEN_CONF_STEP, size * TIGHTEN_SIZE_MULT)
            notes.append(
                f"light panel silent watchers {stale}: entry "
                f"+{TIGHTEN_CONF_STEP:.1f} pt, size x{TIGHTEN_SIZE_MULT:.2f}")

    # Bones: balance-vs-ledger residual > $1 -> integrity doubt -> pickier/smaller.
    bn = inputs.get("bones") or {}
    if dials.get("bones_wired") and bn.get("available"):
        gap = _f(bn.get("residual_abs"))
        if gap is not None and gap > BONES_RESIDUAL_USD_BAR:
            _set_both(conf + TIGHTEN_CONF_STEP, size * TIGHTEN_SIZE_MULT)
            notes.append(
                f"bones residual ${gap:+.2f} > ${BONES_RESIDUAL_USD_BAR:.0f}: "
                f"entry +{TIGHTEN_CONF_STEP:.1f} pt, size x{TIGHTEN_SIZE_MULT:.2f}")

    # Cache strip: low plate hit rate means stale cache -> pickier/smaller.
    cs = inputs.get("cache_strip") or {}
    if dials.get("cache_strip_wired") and cs.get("available"):
        rate = _f(cs.get("hit_rate"))
        if rate is None:
            req = _f(cs.get("requests")) or 0.0
            hits = _f(cs.get("hits")) or 0.0
            rate = (hits / req) if req > 0 else None
        if rate is not None and rate < CACHE_HIT_RATE_BAR:
            _set_both(conf + CACHE_STRIP_CONF_STEP,
                      size * CACHE_STRIP_SIZE_MULT)
            notes.append(
                f"cache strip hit rate {rate:.2f} < {CACHE_HIT_RATE_BAR:.2f} "
                f"(hits {cs.get('hits')}/{cs.get('requests')}): entry "
                f"+{CACHE_STRIP_CONF_STEP:.1f} pt, size "
                f"x{CACHE_STRIP_SIZE_MULT:.2f}")

    return conf, size, notes


def field_proof(inputs_a, inputs_b, dial_name, base=(0.0, 1.0)):
    """Small helper for tests/final proof: A/B/OFF output tuple."""
    import overwatch_optimizer as ow
    on = {dial_name: True}
    off = {dial_name: False}
    a = ow.apply_gate_learning_tune(base[0], base[1], inputs_a, on)
    b = ow.apply_gate_learning_tune(base[0], base[1], inputs_b, on)
    z = ow.apply_gate_learning_tune(base[0], base[1], inputs_b, off)
    return ((a["confidence_bias_points"], a["size_mult"]),
            (b["confidence_bias_points"], b["size_mult"]),
            (z["confidence_bias_points"], z["size_mult"]))
