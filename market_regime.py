"""Deterministic live market-regime reader (2026-12-25).

Fed by live Kraken public data:
- BTC 15m and 1h closes -> EMA20 vs EMA50 trend on both timeframes;
- BTC realized volatility from 15m log returns (annualized percent);
- watch-list breadth -> share of watched USD pairs trading above their
  session open (one Kraken Ticker call for the whole list).

Every tick is sorted into one of four regimes:
  TREND_UP    both timeframes EMA20 > EMA50 and breadth >= 0.50
  HIGH_VOL    realized volatility >= HIGH_VOL_PCT
  RISK_OFF    both timeframes EMA20 < EMA50 and breadth < 0.35
  CHOP_RANGE  everything else

Profiles change entry threshold, goal/stop geometry, hold time, slice size
and may sit out entries (RISK_OFF chop).  Funded slices are tuned apart from
contest slices; the $1k funded tier tests 35% / 50% / 65%.
"""
from __future__ import annotations

import copy
import json
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

TREND_UP = "TREND_UP"
CHOP_RANGE = "CHOP_RANGE"
HIGH_VOL = "HIGH_VOL"
RISK_OFF = "RISK_OFF"
REGIMES = (TREND_UP, CHOP_RANGE, HIGH_VOL, RISK_OFF)

HIGH_VOL_PCT = 85.0          # annualized realized volatility percent
TREND_BREADTH_MIN = 0.50
RISK_OFF_BREADTH_MAX = 0.35
EMA_FAST = 20
EMA_SLOW = 50

PROFILE_DIR = Path(__file__).resolve().parent
REGIME_LOG = Path(os.environ.get("SCOUT_REGIME_LOG")
                  or (PROFILE_DIR / "sandbox" / "regime_log.jsonl"))

# Watch list used for breadth when the caller passes none: the contest coins.
DEFAULT_WATCHLIST = (
    "BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "ADAUSD", "SUIUSD", "LINKUSD",
    "AVAXUSD", "DOTUSD", "LTCUSD", "BCHUSD", "HBARUSD", "XLMUSD", "UNIUSD",
    "APTUSD", "ARBUSD", "OPUSD", "NEARUSD", "ATOMUSD", "FILUSD", "ICPUSD",
    "ETCUSD", "WLDUSD", "TIAUSD", "INJUSD", "SEIUSD", "JUPUSD", "ONDOUSD",
    "POLUSD", "CRVUSD", "RENDERUSD", "TRUMPUSD", "WIFUSD", "BONKUSD",
    "FARTCOINUSD", "GRASSUSD", "KAITOUSD", "LDOUSD", "MOODENGUSD", "PNUTUSD",
    "POPCATUSD", "AIXBTUSD", "ASTERUSD",
)

# slice values are fractions of balance for one entry.  Funded slices are
# deliberately different from contest slices; $1k funded tests 35/50/65.
REGIME_PROFILES = {
    TREND_UP: {
        "entry_threshold_mult": 0.85,
        "goal_mult": 1.00,
        "stop_mult": 1.00,
        "hold_min": 720,
        "contest_slice": 0.50,
        "funded_slice": 0.65,
        "sit_out": False,
    },
    CHOP_RANGE: {
        "entry_threshold_mult": 1.25,
        "goal_mult": 0.75,
        "stop_mult": 0.75,
        "hold_min": 240,
        "contest_slice": 0.25,
        "funded_slice": 0.50,
        "sit_out": False,
    },
    HIGH_VOL: {
        "entry_threshold_mult": 1.50,
        "goal_mult": 0.80,
        "stop_mult": 1.25,
        "hold_min": 180,
        "contest_slice": 0.20,
        "funded_slice": 0.35,
        "sit_out": False,
    },
    RISK_OFF: {
        "entry_threshold_mult": 1.75,
        "goal_mult": 0.60,
        "stop_mult": 0.60,
        "hold_min": 120,
        "contest_slice": 0.0,
        "funded_slice": 0.0,
        "sit_out": True,
    },
}

FUNDED_1K_SLICE_TESTS = (0.35, 0.50, 0.65)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ema(values: list[float], span: int) -> float | None:
    """Deterministic EMA of the last value; None on empty input."""
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return None
    alpha = 2.0 / (float(span) + 1.0)
    out = vals[0]
    for v in vals[1:]:
        out = alpha * v + (1.0 - alpha) * out
    return out


def realized_vol_pct(closes: list[float], bars_per_year: float = 96 * 365) -> float:
    """Annualized realized volatility percent from log returns."""
    vals = [float(v) for v in closes if v and float(v) > 0]
    if len(vals) < 3:
        return 0.0
    rets = [math.log(vals[i] / vals[i - 1])
            for i in range(1, len(vals))]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / max(1, len(rets) - 1)
    return math.sqrt(var) * math.sqrt(bars_per_year) * 100.0


def classify_regime(btc_15m: list[float],
                    btc_1h: list[float],
                    breadth: float = 0.5,
                    vol_pct: float | None = None) -> dict:
    """Sort one tick into TREND_UP / CHOP_RANGE / HIGH_VOL / RISK_OFF."""
    c15 = [float(v) for v in (btc_15m or []) if v is not None]
    c1h = [float(v) for v in (btc_1h or []) if v is not None]
    b = max(0.0, min(1.0, float(breadth)))
    vol = float(vol_pct) if vol_pct is not None else realized_vol_pct(c15)
    e20_15, e50_15 = ema(c15[-200:], EMA_FAST), ema(c15[-200:], EMA_SLOW)
    e20_1h, e50_1h = ema(c1h[-200:], EMA_FAST), ema(c1h[-200:], EMA_SLOW)
    up_15 = e20_15 is not None and e50_15 is not None and e20_15 > e50_15
    up_1h = e20_1h is not None and e50_1h is not None and e20_1h > e50_1h
    dn_15 = e20_15 is not None and e50_15 is not None and e20_15 < e50_15
    dn_1h = e20_1h is not None and e50_1h is not None and e20_1h < e50_1h
    trend_up = bool(up_15 and up_1h)
    trend_down = bool(dn_15 and dn_1h)
    if vol >= HIGH_VOL_PCT:
        regime = HIGH_VOL
    elif trend_down and b < RISK_OFF_BREADTH_MAX:
        regime = RISK_OFF
    elif trend_up and b >= TREND_BREADTH_MIN:
        regime = TREND_UP
    else:
        regime = CHOP_RANGE
    profile = dict(REGIME_PROFILES[regime])
    return {
        "regime": regime,
        "profile": profile,
        "btc_ema20_15m": round(e20_15, 4) if e20_15 is not None else None,
        "btc_ema50_15m": round(e50_15, 4) if e50_15 is not None else None,
        "btc_ema20_1h": round(e20_1h, 4) if e20_1h is not None else None,
        "btc_ema50_1h": round(e50_1h, 4) if e50_1h is not None else None,
        "trend_up_15m": up_15,
        "trend_up_1h": up_1h,
        "trend_down_15m": dn_15,
        "trend_down_1h": dn_1h,
        "breadth": round(b, 4),
        "realized_vol_pct": round(vol, 4),
        "high_vol_threshold_pct": HIGH_VOL_PCT,
        "sit_out": bool(profile.get("sit_out")),
        "at": _now_iso(),
        "source": "deterministic-ema20-50-vol-breadth",
    }


def profile_for(regime: str) -> dict:
    """Profile copy for one regime; unknown names fall back to CHOP_RANGE."""
    if regime not in REGIME_PROFILES:
        regime = CHOP_RANGE
    return dict(REGIME_PROFILES[regime])


def apply_regime_profile(setting: dict, regime: str,
                         phase: str = "CONTEST") -> dict:
    """Return a copy of a racer setting adjusted for the active regime.

    Changes the entry threshold multiplier, goal/stop geometry, hold time,
    slice size and sit-out flag.  Unknown keys in `setting` ride through.
    """
    out = copy.deepcopy(setting or {})
    prof = profile_for(regime)
    params = dict(out.get("params") or {})
    emult = float(prof["entry_threshold_mult"])
    if "mv" in params and params["mv"] is not None:
        params["mv"] = float(params["mv"]) * emult
    if "threshold" in params and params["threshold"] is not None:
        params["threshold"] = float(params["threshold"]) * emult
    out["params"] = params
    if out.get("goal") is not None:
        out["goal"] = float(out["goal"]) * float(prof["goal_mult"])
    if out.get("stop") is not None:
        out["stop"] = float(out["stop"]) * float(prof["stop_mult"])
    out["hold"] = int(prof["hold_min"])
    funded = str(phase).upper() == "FUNDED"
    if funded:
        out["size_frac"] = float(prof["funded_slice"])
        out["size_frac_override"] = out["size_frac"]
    elif str(out.get("sizing_rule") or "").lower() == "solved_slot":
        # Solved-slot per-tier sizing (Dec 31 approval): one whole slot,
        # cash-capped, with no regime size-fraction cap. Funded keeps its
        # funded slice above; exits and regime geometry are unchanged.
        out["size_frac"] = 0.0
        out["size_frac_override"] = 0.0
    else:
        out["size_frac"] = float(prof["contest_slice"])
        out["size_frac_override"] = out["size_frac"]
    out["regime"] = regime if regime in REGIME_PROFILES else CHOP_RANGE
    out["regime_profile"] = prof
    out["regime_sit_out"] = bool(prof.get("sit_out"))
    out["phase"] = "FUNDED" if funded else "CONTEST"
    return out


def _http_json(url: str, timeout: float = 12.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "scout-regime/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def fetch_btc_closes(fetch_json=None, timeout: float = 12.0):
    """Live Kraken OHLC closes: (15m closes, 1h closes) for BTC/USD."""
    fj = fetch_json or (lambda u: _http_json(u, timeout=timeout))
    base = "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval="
    out = []
    for interval in (15, 60):
        doc = fj(base + str(interval))
        res = doc.get("result") or {}
        key = next((k for k in res if k != "last"), None)
        rows = res.get(key) or [] if key else []
        out.append([float(r[4]) for r in rows if len(r) > 4])
    return out[0], out[1]


def fetch_breadth(pairs=None, fetch_json=None, timeout: float = 12.0) -> float:
    """Share of watch-list USD pairs with last price above today's open."""
    want = list(pairs or DEFAULT_WATCHLIST)
    wire = ["XBTUSD" if p.upper() == "BTCUSD" else p for p in want]
    fj = fetch_json or (lambda u: _http_json(u, timeout=timeout))
    url = ("https://api.kraken.com/0/public/Ticker?pair="
           + ",".join(urllib.parse.quote(w) for w in wire))
    doc = fj(url)
    res = doc.get("result") or {}
    up = tot = 0
    for _key, tick in res.items():
        try:
            last = float((tick.get("c") or [None])[0])
            opn = float((tick.get("o") or [None])[0])
        except (TypeError, ValueError, IndexError):
            continue
        if opn > 0 and last > 0:
            tot += 1
            if last > opn:
                up += 1
    return (up / tot) if tot else 0.5


_CACHE = {"at": 0.0, "reading": None}
_CACHE_TTL_S = 60.0


def read_live_regime(pairs=None, fetch_json=None, now: float | None = None,
                     use_cache: bool = True, persist: bool = True) -> dict:
    """Read live Kraken data and classify the current market regime."""
    now_s = float(now if now is not None else time.time())
    if use_cache and _CACHE["reading"] is not None \
            and now_s - _CACHE["at"] < _CACHE_TTL_S:
        return copy.deepcopy(_CACHE["reading"])
    try:
        c15, c1h = fetch_btc_closes(fetch_json=fetch_json)
        breadth = fetch_breadth(pairs=pairs, fetch_json=fetch_json)
        reading = classify_regime(c15, c1h, breadth)
        reading["data_ok"] = bool(len(c15) >= EMA_SLOW and len(c1h) >= EMA_SLOW)
    except Exception as exc:  # noqa: BLE001 - never stop the scanner on a feed blip
        reading = classify_regime([], [], 0.5, vol_pct=0.0)
        reading["data_ok"] = False
        reading["error"] = str(exc)[:200]
    reading["fetched_at"] = _now_iso()
    _CACHE["at"] = now_s
    _CACHE["reading"] = copy.deepcopy(reading)
    if persist:
        log_regime(reading)
    return reading


def log_regime(reading: dict, path=None) -> None:
    """Append the active regime observation to the JSONL log."""
    target = Path(path) if path else REGIME_LOG
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "at": reading.get("at") or _now_iso(),
                "regime": reading.get("regime"),
                "breadth": reading.get("breadth"),
                "realized_vol_pct": reading.get("realized_vol_pct"),
                "btc_ema20_15m": reading.get("btc_ema20_15m"),
                "btc_ema50_15m": reading.get("btc_ema50_15m"),
                "btc_ema20_1h": reading.get("btc_ema20_1h"),
                "btc_ema50_1h": reading.get("btc_ema50_1h"),
                "sit_out": reading.get("sit_out"),
                "data_ok": reading.get("data_ok"),
            }, default=str) + "\n")
    except OSError:
        pass


def reset_cache() -> None:
    _CACHE["at"] = 0.0
    _CACHE["reading"] = None
