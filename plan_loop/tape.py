"""The 5m tape, indicators, tide switches and entry signals.

Reads the pinned 183-day aligned Kraken 5m tape (29 coins) and the real
spread table.  All indicators are causal: a value at bar i uses bars <= i.
Entry signals at bar i are used to buy at the OPEN of bar i+1.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C


def _ret(c: np.ndarray, n: int) -> np.ndarray:
    out = np.full(c.shape, np.nan, dtype=np.float64)
    if c.shape[1] > n:
        out[:, n:] = c[:, n:] / c[:, :-n] - 1.0
    return out


def _sma_matrix(c: np.ndarray, span: int) -> np.ndarray:
    p, t = c.shape
    out = np.full((p, t), np.nan, dtype=np.float64)
    if t < span:
        return out
    cs = np.cumsum(c, axis=1, dtype=np.float64)
    zeros = np.zeros((p, 1), dtype=np.float64)
    out[:, span - 1:] = (cs[:, span - 1:] - np.concatenate([zeros, cs[:, :-span]], axis=1)) / span
    return out


class Tape:
    def __init__(self, pairs, ts, o, h, l, c, spread_pct, daily=None):
        self.pairs = list(pairs)
        self.idx = {p: i for i, p in enumerate(self.pairs)}
        self.ts = np.asarray(ts, dtype=np.int64)
        self.o = np.asarray(o, dtype=np.float64)
        self.h = np.asarray(h, dtype=np.float64)
        self.l = np.asarray(l, dtype=np.float64)
        self.c = np.asarray(c, dtype=np.float64)
        self.spread_pct = np.asarray(spread_pct, dtype=np.float64)
        self.n_bars = int(len(self.ts))
        self._sma: dict[int, np.ndarray] = {}
        self._tides: dict[str, np.ndarray] = {}
        self._signals: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self._entries: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self._prevmax: dict[int, np.ndarray] = {}
        self._daily = daily          # optional {"ts", "pairs", "close"} live daily bars
        self._daily_cache = None

    # ── indicators ────────────────────────────────────────────────────────
    def sma(self, span: int) -> np.ndarray:
        span = int(span)
        if span not in self._sma:
            self._sma[span] = _sma_matrix(self.c, span)
        return self._sma[span]

    def _high_max(self, span: int) -> np.ndarray:
        """Highest high over the `span` bars BEFORE the current bar."""
        span = int(span)
        if span not in self._prevmax:
            out = np.full(self.h.shape, np.nan, dtype=np.float64)
            for p in range(len(self.pairs)):
                s = pd.Series(self.h[p])
                out[p] = s.rolling(span, min_periods=span).max().shift(1).to_numpy()
            self._prevmax[span] = out
        return self._prevmax[span]

    # ── daily bars ────────────────────────────────────────────────────────
    def daily_bars(self) -> tuple[np.ndarray, list[str], np.ndarray]:
        """Daily closes: the live daily feed when given, else built from the tape."""
        if self._daily_cache is not None:
            return self._daily_cache
        if self._daily is not None:
            d = self._daily
            self._daily_cache = (np.asarray(d["ts"], dtype=np.int64), list(d["pairs"]),
                                 np.asarray(d["close"], dtype=np.float64))
            return self._daily_cache
        day_ids = self.ts // 86400
        uniq = np.unique(day_ids)
        pos = np.searchsorted(day_ids, uniq, side="right") - 1
        d_ts = uniq.astype(np.int64) * 86400
        d_c = self.c[:, pos]
        self._daily_cache = (d_ts, list(self.pairs), d_c)
        return self._daily_cache

    # ── tide switches: True = allowed to hold a position ──────────────────
    def tide(self, name: str) -> np.ndarray:
        if name in self._tides:
            return self._tides[name]
        t = self.n_bars
        arr = np.zeros(t, dtype=bool)
        if name == "none":
            arr[:] = True
        elif name.startswith("btc_daily_ma"):
            n = int(name.replace("btc_daily_ma", ""))
            d_ts, d_pairs, d_c = self.daily_bars()
            if "BTC" in d_pairs and len(d_ts) >= n:
                cs = d_c[d_pairs.index("BTC")]
                csum = np.cumsum(cs, dtype=np.float64)
                ma = np.full(len(d_ts), np.nan, dtype=np.float64)
                ma[n - 1:] = (csum[n - 1:] - np.concatenate(([0.0], csum[:-n]))) / n
                k = np.searchsorted(d_ts + 86400, self.ts, side="right") - 1
                ok = k >= n - 1
                kk = np.clip(k, 0, len(d_ts) - 1)
                vals = np.zeros(t, dtype=bool)
                vals[ok] = cs[kk[ok]] > ma[kk[ok]]
                arr[:] = vals
        elif name.startswith("btc_ma"):
            n = int(name.replace("btc_ma", ""))
            b = self.idx["BTC"]
            s = self.sma(n)[b]
            if t > n:
                arr[n:] = self.c[b, n:] > s[n:]
        elif name.startswith("btc_mom"):
            n = int(name.replace("btc_mom", ""))
            b = self.idx["BTC"]
            if t > n:
                arr[n:] = self.c[b, n:] > self.c[b, :-n]
        elif name.startswith("breadth_ma"):
            n = int(name.replace("breadth_ma", ""))
            s = self.sma(n)
            valid = ~np.isnan(s)
            above = (self.c > s) & valid
            denom = valid.sum(axis=0).clip(min=1)
            frac = above.sum(axis=0) / denom
            if t > n:
                arr[n:] = frac[n:] >= 0.5
        elif name.startswith("breadth_mom"):
            n = int(name.replace("breadth_mom", ""))
            r = _ret(self.c, n)
            med = np.zeros(t, dtype=np.float64)
            if t > n:
                med[n:] = np.nanmedian(r[:, n:], axis=0)
            arr[:] = med > 0.0
        else:
            raise KeyError(f"unknown tide {name!r}")
        self._tides[name] = arr
        return arr

    # ── entry signals (generic rule spec) ─────────────────────────────────
    def _rule_signal(self, spec: dict) -> tuple[np.ndarray, np.ndarray]:
        key = json.dumps(spec, sort_keys=True)
        if key in self._signals:
            return self._signals[key]
        c = self.c
        typ = spec["type"]
        with np.errstate(all="ignore"):
            if typ == "mom":
                r = _ret(c, int(spec["bars"]))
                sig = r >= float(spec.get("min_pct", 0.0)) / 100.0
                if spec.get("max_pct") is not None:
                    sig = sig & (r <= float(spec["max_pct"]) / 100.0)
                score = r
            elif typ == "dip":
                fast = self.sma(int(spec["ma_fast"]))
                slow = self.sma(int(spec["ma_slow"]))
                sig = (c > slow) & (c <= fast * (1.0 - float(spec["dip_pct"]) / 100.0))
                score = -(c / fast - 1.0)
            elif typ == "breakout":
                prevmax = self._high_max(int(spec["bars"]))
                slow = self.sma(int(spec["trend_ma"]))
                sig = (c > prevmax) & (c > slow)
                score = c / prevmax - 1.0
            elif typ == "breakout_flat":
                prevmax = self._high_max(int(spec["bars"]))
                sig = c > prevmax
                score = c / prevmax - 1.0
            elif typ == "trend":
                f = self.sma(int(spec["ma_fast"]))
                s = self.sma(int(spec["ma_slow"]))
                h = self.sma(int(spec["hold_ma"]))
                sig = (f > s) & (c > h)
                score = c / h - 1.0
            elif typ == "above_ma":
                s = self.sma(int(spec["ma"]))
                sig = c > s
                sm = self.sma(int(spec.get("score_ma", 48)))
                score = c / sm - 1.0
                if spec.get("trend_ma"):
                    tm = self.sma(int(spec["trend_ma"]))
                    sig = sig & (c > tm)
            elif typ == "drop":
                r = _ret(c, int(spec["bars"]))
                s = self.sma(int(spec["trend_ma"]))
                sig = (r <= float(spec["max_pct"]) / 100.0) & (c > s)
                score = -r
            elif typ == "mom_flat":
                r = _ret(c, int(spec["bars"]))
                sig = r >= float(spec.get("min_pct", 0.0)) / 100.0
                score = -r
            else:
                raise KeyError(f"unknown entry rule {typ!r}")
        sig = np.nan_to_num(sig, nan=0.0).astype(bool)
        score = np.nan_to_num(score, nan=0.0, posinf=0.0, neginf=0.0)
        self._signals[key] = (sig, score)
        return sig, score

    def entries(self, spec: dict) -> tuple[np.ndarray, np.ndarray]:
        """Best entry at each bar's OPEN (signal came from the prior close).

        Returns (best_pair, best_score); best_pair == -1 means no entry.
        Only one position is held at a time, so the best-score coin is enough.
        """
        key = json.dumps(spec, sort_keys=True)
        if key in self._entries:
            return self._entries[key]
        sig, score = self._rule_signal(spec)
        p, t = sig.shape
        sig_s = np.zeros_like(sig, dtype=bool)
        sig_s[:, 1:] = sig[:, :-1]
        sc_s = np.full((p, t), -np.inf, dtype=np.float64)
        sc_s[:, 1:] = score[:, :-1]
        sc_s = np.where(sig_s, sc_s, -np.inf)
        any_sig = sig_s.any(axis=0)
        best_pair = np.where(any_sig, np.argmax(sc_s, axis=0), -1).astype(np.int64)
        best_score = np.where(any_sig, np.max(sc_s, axis=0), 0.0)
        self._entries[key] = (best_pair, best_score)
        return best_pair, best_score


def load_tape(path=None, spread_path=None) -> Tape:
    path = Path(path or C.TAPE_PATH)
    spread_path = Path(spread_path or C.SPREAD_PATH)
    doc = json.loads(path.read_text(encoding="utf-8"))
    pairs = sorted(doc["pairs"].keys())
    if not pairs:
        raise ValueError("tape has no pairs")
    first = np.asarray(doc["pairs"][pairs[0]], dtype=np.float64)
    ts = first[:, 0].astype(np.int64)
    n = len(ts)
    p = len(pairs)
    o = np.empty((p, n), dtype=np.float64)
    h = np.empty((p, n), dtype=np.float64)
    l = np.empty((p, n), dtype=np.float64)
    c = np.empty((p, n), dtype=np.float64)
    for i, name in enumerate(pairs):
        arr = np.asarray(doc["pairs"][name], dtype=np.float64)
        if len(arr) != n or not np.array_equal(arr[:, 0].astype(np.int64), ts):
            raise ValueError(f"pair {name} is not aligned with the tape")
        o[i], h[i], l[i], c[i] = arr[:, 1], arr[:, 2], arr[:, 3], arr[:, 4]
    del doc
    spread = np.full(p, C.DEFAULT_SPREAD_PCT, dtype=np.float64)
    try:
        table = json.loads(spread_path.read_text(encoding="utf-8")).get("pairs") or {}
        for i, name in enumerate(pairs):
            rec = table.get(name) or {}
            val = rec.get("avg_pct")
            if val is not None and 0.0 <= float(val) <= 5.0:
                spread[i] = float(val)
    except (OSError, ValueError):
        pass
    return Tape(pairs, ts, o, h, l, c, spread)
