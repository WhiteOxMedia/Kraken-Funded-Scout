"""Paper-only forward books for the eight promoted family relatives.

One book per coin, $1,000 each, funded-only at 0.04% per side.
Reads live Kraken 1m prices from kraken_scout/ohlcv_cache.db (read-only).
No orders. No phone push. No live config or live rule change.

Books:
  family_rel2_ethusd  ETHUSD relative 2 (1h trend pullback) goal 2%, trail 2%
  family_rel2_solusd  SOLUSD relative 2 (1h trend pullback) goal 3%, trail 2%
  family_rel2_aixbtusd AIXBTUSD relative 2 (1h 4h-up pullback) goal 3%, trail 3%, hold 48h
  family_rel5_uniusd  UNIUSD relative 5 (1h hump) goal 2%, trail 0.5%
  family_rel5_ldousd  LDOUSD relative 5 (1h hump 2%) goal 3%, trail 1.0%
  family_rel5_wifusd  WIFUSD relative 5 (1h hump 2.3%) goal 3%, trail 2.0%
  family_rel5_suiusd  SUIUSD relative 5 (1h hump) goal 3%, trail 0.5%
  family_rel6_ondousd ONDOUSD relative 6 (5m spike wick) goal 3%, no trail

Every closed losing trade gets a timing mark (late/early on entry and exit)
in the coin's tally, using the same rule as kraken_scout/timing_audit:
  entry: 24m before buy; late if progress >= 0.65 or within 0.5% of peak.
  exit: 30m after sell; early if price rises >0.1%, late if price falls >0.1%,
        else whichever excursion (high vs low) is larger.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import fees  # noqa: E402
import family_relatives_2026_12_21 as fr  # noqa: E402

DB_PATH = Path(os.environ.get("PAPER_FORWARD_DB")
               or r"C:/Users/birds/Workspace/kraken_scout/ohlcv_cache.db")
MODELS_PATH = HERE / "coin_prediction_models.json"
LOG_PATH = HERE / "logs" / "paper_family_relatives.log"
PID_PATH = HERE / "paper_family_relatives.pid"
TALLY_ALL_PATH = HERE / "paper_family_relatives_tally.json"

FEE_SIDE = fees.FUNDED_SIDE          # 0.04% per side
STAKE = 1000.0
LOOP_S = 15.0

# Timing-audit constants (same as kraken_scout/timing_audit/timing_tally.py).
ENTRY_LOOKBACK_MIN = 24
ENTRY_PEAK_MIN = 30
EXIT_LOOKAHEAD_MIN = 30
LATE_PROGRESS = 0.65
NEAR_PEAK_PCT = 0.005
FLAT_BAND_PCT = 0.001

BOOKS = {
    "family_rel2_ethusd": {
        "coin": "ETHUSD", "relative": 2,
        "model_id": "family_rel2_ethusd_funded",
        "chart": "1h", "bar_minutes": 60, "horizon": 24,
        "params": {"trend": "1d up", "dip": 0.009, "trigger": "hl",
                   "bar": "1h"},
        "goal": 0.02, "trail": 0.02, "stop_mode": "config",
        "setting": ("1h 1d up; dip off prior hour high 0.9%; first higher "
                    "low; stop under pullback low; goal 2%; trail 2.0%; "
                    "stop pullback low"),
        "entry_rule": ("On each closed 1h bar: 1d trend up (close above "
                       "24h-ago close, 80% valid bars); prior hour high "
                       "rolled 0.9% below by a low in the last 2 bars; "
                       "current low above prior low (higher low). Buy next "
                       "1h open."),
        "exit_rule": ("Stop = lowest low of last 3 closed 1h bars x 0.999; "
                      "goal +2%; trail 2% under high after +2%; max hold "
                      "24 bars (24h)."),
        "stop_rule": "lowest low of last 3 closed 1h bars x 0.999",
    },
    "family_rel2_solusd": {
        "coin": "SOLUSD", "relative": 2,
        "model_id": "family_rel2_solusd_funded",
        "chart": "1h", "bar_minutes": 60, "horizon": 24,
        "params": {"trend": "1d up", "dip": 0.01, "trigger": "hl",
                   "bar": "1h"},
        "goal": 0.03, "trail": 0.02, "stop_mode": "config",
        "setting": ("1h 1d up; dip off prior hour high 1%; first higher "
                    "low; stop under pullback low; goal 3%; trail 2.0%; "
                    "stop pullback low"),
        "entry_rule": ("On each closed 1h bar: 1d trend up (close above "
                       "24h-ago close, 80% valid bars); prior hour high "
                       "rolled 1% below by a low in the last 2 bars; "
                       "current low above prior low (higher low). Buy next "
                       "1h open."),
        "exit_rule": ("Stop = lowest low of last 3 closed 1h bars x 0.999; "
                      "goal +3%; trail 2% under high after +2%; max hold "
                      "24 bars (24h)."),
        "stop_rule": "lowest low of last 3 closed 1h bars x 0.999",
    },
    "family_rel2_aixbtusd": {
        "coin": "AIXBTUSD", "relative": 2,
        "model_id": "family_rel2_aixbtusd_funded",
        "chart": "1h", "bar_minutes": 60, "horizon": 48,
        "params": {"trend": "4h up", "dip": 0.02, "trigger": "hl",
                   "bar": "1h"},
        "goal": 0.03, "trail": 0.03, "stop_mode": "config",
        "setting": ("1h 4h up; dip off prior hour high 2%; first higher "
                    "low; stop under pullback low; goal 3%; trail 3.0%; "
                    "stop pullback low"),
        "entry_rule": ("On each closed 1h bar: 4h trend up (close above "
                       "4h-ago close, 80% valid bars); prior hour high "
                       "rolled 2% below by a low in the last 2 bars; "
                       "current low above prior low (higher low). Buy next "
                       "1h open."),
        "exit_rule": ("Stop = lowest low of last 3 closed 1h bars x 0.999; "
                      "goal +3%; trail 3% under high after +3%; max hold "
                      "48 bars (48h)."),
        "stop_rule": "lowest low of last 3 closed 1h bars x 0.999",
    },
    "family_rel5_uniusd": {
        "coin": "UNIUSD", "relative": 5,
        "model_id": "family_rel5_uniusd_funded",
        "chart": "1h", "bar_minutes": 60, "horizon": 12,
        "params": {"threshold": 0.009, "bar": "1h"},
        "goal": 0.02, "trail": 0.005, "stop_mode": "config",
        "setting": ("1h rise-dip-rise hump 0.9%; stop under dip low; goal "
                    "2%; trail 0.5%; stop dip low"),
        "entry_rule": ("On each closed 1h bar: rise-dip-rise hump at 0.9%: "
                       "close 2 bars ago >= 0.9% above min low of bars -4..-2; "
                       "previous bar low <= that bar's high x 0.991; "
                       "previous low > base low; current close >= previous "
                       "low x 1.009 and > close 2 bars ago; 80% valid bars "
                       "in last 5. Buy next 1h open."),
        "exit_rule": ("Stop = previous (dip) bar low x 0.999; goal +2%; "
                      "trail 0.5% under high after +0.5%; max hold 12 "
                      "bars (12h)."),
        "stop_rule": "previous (dip) bar low x 0.999",
    },
    "family_rel5_ldousd": {
        "coin": "LDOUSD", "relative": 5,
        "model_id": "family_rel5_ldousd_funded",
        "chart": "1h", "bar_minutes": 60, "horizon": 12,
        "params": {"threshold": 0.02, "bar": "1h"},
        "goal": 0.03, "trail": 0.01, "stop_mode": "config",
        "setting": ("1h rise-dip-rise hump 2%; stop under dip low; goal "
                    "3%; trail 1.0%; stop dip low"),
        "entry_rule": ("On each closed 1h bar: rise-dip-rise hump at 2%: "
                       "close 2 bars ago >= 2% above min low of bars -4..-2; "
                       "previous bar low <= that bar's high x 0.98; "
                       "previous low > base low; current close >= previous "
                       "low x 1.02 and > close 2 bars ago; 80% valid bars "
                       "in last 5. Buy next 1h open."),
        "exit_rule": ("Stop = previous (dip) bar low x 0.999; goal +3%; "
                      "trail 1.0% under high after +1.0%; max hold 12 "
                      "bars (12h)."),
        "stop_rule": "previous (dip) bar low x 0.999",
    },
    "family_rel5_wifusd": {
        "coin": "WIFUSD", "relative": 5,
        "model_id": "family_rel5_wifusd_funded",
        "chart": "1h", "bar_minutes": 60, "horizon": 12,
        "params": {"threshold": 0.023, "bar": "1h"},
        "goal": 0.03, "trail": 0.02, "stop_mode": "config",
        "setting": ("1h rise-dip-rise hump 2.3%; stop under dip low; goal "
                    "3%; trail 2.0%; stop dip low"),
        "entry_rule": ("On each closed 1h bar: rise-dip-rise hump at 2.3%: "
                       "close 2 bars ago >= 2.3% above min low of bars -4..-2; "
                       "previous bar low <= that bar's high x 0.977; "
                       "previous low > base low; current close >= previous "
                       "low x 1.023 and > close 2 bars ago; 80% valid bars "
                       "in last 5. Buy next 1h open."),
        "exit_rule": ("Stop = previous (dip) bar low x 0.999; goal +3%; "
                      "trail 2.0% under high after +2.0%; max hold 12 "
                      "bars (12h)."),
        "stop_rule": "previous (dip) bar low x 0.999",
    },
    "family_rel5_suiusd": {
        "coin": "SUIUSD", "relative": 5,
        "model_id": "family_rel5_suiusd_funded",
        "chart": "1h", "bar_minutes": 60, "horizon": 12,
        "params": {"threshold": 0.02, "bar": "1h"},
        "goal": 0.03, "trail": 0.005, "stop_mode": "config",
        "setting": ("1h rise-dip-rise hump 2%; stop under dip low; goal "
                    "3%; trail 0.5%; stop dip low"),
        "entry_rule": ("On each closed 1h bar: rise-dip-rise hump at 2%: "
                       "close 2 bars ago >= 2% above min low of bars -4..-2; "
                       "previous bar low <= that bar's high x 0.98; "
                       "previous low > base low; current close >= previous "
                       "low x 1.02 and > close 2 bars ago; 80% valid bars "
                       "in last 5. Buy next 1h open."),
        "exit_rule": ("Stop = previous (dip) bar low x 0.999; goal +3%; "
                      "trail 0.5% under high after +0.5%; max hold 12 "
                      "bars (12h)."),
        "stop_rule": "previous (dip) bar low x 0.999",
    },
    "family_rel6_ondousd": {
        "coin": "ONDOUSD", "relative": 6,
        "model_id": "family_rel6_ondousd_funded",
        "chart": "5m", "bar_minutes": 5, "horizon": 12,
        "params": {"spike": 0.02, "pullback": 0.008, "bar": "5m"},
        "goal": 0.03, "trail": None, "stop_mode": "config",
        "setting": ("5m spike up 2%; buy pullback 0.8%; stop under "
                    "pullback low; next push goal 3%; stop pullback low"),
        "entry_rule": ("On each closed 5m bar: a 2% spike high (bar high "
                       ">= prior close x 1.02) in the last 6 bars; current "
                       "low <= that spike high x 0.992 (0.8% pullback). "
                       "Buy next 5m open."),
        "exit_rule": ("Stop = lowest low of current and prior 5m bar x "
                      "0.999; goal +3% next push; no trail; max hold 12 "
                      "bars (60m)."),
        "stop_rule": "lowest low of current and prior 5m bar x 0.999",
    },
}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ts_iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def log(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def paths_for(book_key):
    key = book_key
    return {
        "state": HERE / f"paper_forward_{key}_state.json",
        "events": HERE / f"paper_forward_{key}_events.jsonl",
        "tally": HERE / f"paper_forward_{key}_tally.json",
        "hb": HERE / "logs" / f"paper_forward_{key}.hb",
        "log": HERE / "logs" / f"paper_forward_{key}.log",
    }


def write_json(path, doc):
    tmp = str(path) + ".tmp"
    Path(tmp).write_text(json.dumps(doc, indent=1, ensure_ascii=False),
                         encoding="utf-8")
    Path(tmp).replace(path)


def log_event(book_key, row):
    cfg = BOOKS[book_key]
    p = paths_for(book_key)
    row = dict(row)
    row.setdefault("at", now_iso())
    row.setdefault("book", book_key)
    row.setdefault("coin", cfg["coin"])
    row.setdefault("model_id", cfg["model_id"])
    row.setdefault("relative", cfg["relative"])
    row["paper_only"] = True
    row["sent"] = False
    row["phone_push"] = False
    row["live_config_changed"] = False
    row.setdefault("fee_model", "funded")
    row.setdefault("fee_side_pct", FEE_SIDE * 100.0)
    with open(p["events"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False)
                 + "\n")


def _ffill(v):
    return pd.Series(v, dtype="float64").ffill().bfill().to_numpy()


def load_dense_1m(con, pair, start_ts, end_ts):
    """Dense 1m bars from the live cache; missing minutes carry prior close."""
    start_ts = int(start_ts)
    end_ts = int(end_ts)
    rows = con.execute(
        "select ts, open, high, low, close from ohlcv1m "
        "where pair=? and ts>=? and ts<=? order by ts",
        (pair, start_ts, end_ts)).fetchall()
    by_ts = {int(r[0]): r for r in rows}
    n = (end_ts - start_ts) // 60 + 1
    if n <= 0:
        return None
    O = np.full(n, np.nan)
    H = np.full(n, np.nan)
    L = np.full(n, np.nan)
    C = np.full(n, np.nan)
    OK = np.zeros(n, dtype=bool)
    for i in range(n):
        r = by_ts.get(start_ts + i * 60)
        if r is None:
            continue
        o, h, l, c = r[1], r[2], r[3], r[4]
        if None in (o, h, l, c):
            continue
        o, h, l, c = float(o), float(h), float(l), float(c)
        if not all(np.isfinite(x) for x in (o, h, l, c)):
            continue
        if o <= 0 or c <= 0 or h < l:
            continue
        O[i], H[i], L[i], C[i] = o, h, l, c
        OK[i] = True
    if not OK.any():
        return None
    O = _ffill(O); H = _ffill(H); L = _ffill(L); C = _ffill(C)
    return {"O": O, "H": H, "L": L, "C": C, "OK": OK,
            "TS": start_ts + np.arange(n, dtype=np.int64) * 60}


def resample_chart(bars1m, bar_minutes):
    """Build closed chart bars from dense 1m bars, aligned to UTC buckets."""
    k = int(bar_minutes)
    n_bars = len(bars1m["C"]) // k
    if n_bars <= 0:
        return None
    O1 = bars1m["O"][:n_bars * k].reshape(n_bars, k)
    H1 = bars1m["H"][:n_bars * k].reshape(n_bars, k)
    L1 = bars1m["L"][:n_bars * k].reshape(n_bars, k)
    C1 = bars1m["C"][:n_bars * k].reshape(n_bars, k)
    OK1 = bars1m["OK"][:n_bars * k].reshape(n_bars, k)
    O = np.empty(n_bars); H = np.empty(n_bars)
    L = np.empty(n_bars); C = np.empty(n_bars)
    OK = np.zeros(n_bars, dtype=bool)
    need = max(1, int(math.ceil(k * 0.8)))
    for i in range(n_bars):
        m = OK1[i]
        if int(m.sum()) < need:
            O[i] = C[i] = np.nan
            H[i] = L[i] = np.nan
            continue
        valid = np.flatnonzero(m)
        O[i] = O1[i, valid[0]]
        H[i] = H1[i, valid].max()
        L[i] = L1[i, valid].min()
        C[i] = C1[i, valid[-1]]
        OK[i] = True
    if not OK.any():
        return None
    O = _ffill(O); H = _ffill(H); L = _ffill(L); C = _ffill(C)
    TS = bars1m["TS"][0] + np.arange(n_bars, dtype=np.int64) * k * 60
    return {"O": O, "H": H, "L": L, "C": C, "OK": OK, "TS": TS}


def _cfg_rel2_custom(bars, chart, trend_name, dip, trigger):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    hour_bars = 4 if chart == "15m" else 1
    lb = (96 if chart == "15m" else 24) if trend_name == "1d up" else (
        16 if chart == "15m" else 4)
    trend = OK & (C > fr.shift_arr(C, lb)) & fr.ok_win(OK, lb, 0.8)
    hh_prev = fr.shift_arr(fr.roll_max(H, hour_bars), 1)
    plow = fr.roll_min(L, 3) * 0.999
    d = float(dip)
    dip_m = OK & np.isfinite(hh_prev) & (hh_prev > 0) & (
        L <= hh_prev * (1.0 - d))
    recent = fr.shift_arr(fr.roll_max(dip_m.astype(float), 2), 1) > 0
    tr = (L > fr.shift_arr(L, 1)) if trigger == "hl" else (C > O)
    sig = trend & recent & tr & OK
    dlab = f"{d * 100:g}%"
    tlab = "first higher low" if trigger == "hl" else "first green close"
    return {"label": (f"{chart} {trend_name}; dip off prior hour high "
                     f"{dlab}; {tlab}; stop under pullback low"),
            "sig": sig, "stop_at_sig": plow,
            "params": {"trend": trend_name, "dip": d, "trigger": trigger,
                       "bar": chart}}


def _cfg_rel5_custom(bars, chart, th):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    base_low = fr.shift_arr(fr.roll_min(L, 3), 2)
    c2 = fr.shift_arr(C, 2)
    h2 = fr.shift_arr(H, 2)
    l1 = fr.shift_arr(L, 1)
    dip_low = l1 * 0.999
    ok = OK & fr.ok_win(OK, 5, 0.8)
    t = float(th)
    first_rise = np.isfinite(base_low) & (base_low > 0) & (
        c2 >= base_low * (1.0 + t))
    dip = np.isfinite(h2) & (h2 > 0) & (l1 <= h2 * (1.0 - t))
    hold = np.isfinite(base_low) & (l1 > base_low)
    second_rise = np.isfinite(l1) & (l1 > 0) & (
        C >= l1 * (1.0 + t)) & (C > c2)
    sig = ok & first_rise & dip & hold & second_rise
    return {"label": (f"{chart} rise-dip-rise hump {t * 100:g}%; "
                     f"stop under dip low"),
            "sig": sig, "stop_at_sig": dip_low,
            "params": {"threshold": t, "bar": chart}}


def signal_cfg_for_book(book_key, bars):
    cfg = BOOKS[book_key]
    rel = cfg["relative"]
    p = cfg["params"]
    if rel == 2:
        cfgs = fr.configs_rel2(bars, cfg["chart"])
        for c in cfgs:
            cp = c["params"]
            if (cp.get("trend") == p["trend"] and
                    abs(cp.get("dip", -1) - p["dip"]) < 1e-12 and
                    cp.get("trigger") == p["trigger"]):
                return c
        return _cfg_rel2_custom(bars, cfg["chart"], p["trend"], p["dip"],
                                p["trigger"])
    elif rel == 5:
        cfgs = fr.configs_rel5(bars, cfg["chart"])
        for c in cfgs:
            if abs(c["params"].get("threshold", -1) - p["threshold"]) < 1e-12:
                return c
        return _cfg_rel5_custom(bars, cfg["chart"], p["threshold"])
    elif rel == 6:
        cfgs = fr.configs_rel6(bars, cfg["chart"])
        for c in cfgs:
            cp = c["params"]
            if (abs(cp.get("spike", -1) - p["spike"]) < 1e-12 and
                    abs(cp.get("pullback", -1) - p["pullback"]) < 1e-12):
                return c
    raise RuntimeError(f"no signal config for {book_key}")


def new_state(book_key, con, cutoff):
    cfg = BOOKS[book_key]
    p = paths_for(book_key)
    row = con.execute(
        "select max(ts) from ohlcv1m where pair=? and ts<=?",
        (cfg["coin"], int(cutoff))).fetchone()
    latest = int(row[0]) if row and row[0] is not None else None
    last_price = None
    last_bar_ts = 0
    bar_sec = cfg["bar_minutes"] * 60
    lookback_sec = 72 * 3600 if cfg["bar_minutes"] >= 60 else 6 * 3600
    if latest is not None:
        start_ts = ((latest - lookback_sec) // bar_sec) * bar_sec
        b1 = load_dense_1m(con, cfg["coin"], start_ts, latest)
        if b1 is not None:
            ch = resample_chart(b1, cfg["bar_minutes"])
            if ch is not None and len(ch["TS"]):
                last_bar_ts = int(ch["TS"][-1])
                last_price = float(ch["C"][-1])
    state = {
        "book": book_key,
        "coin": cfg["coin"],
        "relative": cfg["relative"],
        "model_id": cfg["model_id"],
        "status": "paper_forward",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "fee_model": "funded",
        "fee_side": FEE_SIDE,
        "fee_round_trip": 2.0 * FEE_SIDE,
        "fee_label": fees.LABEL["funded"],
        "stake_usd": STAKE,
        "start_balance": STAKE,
        "balance": STAKE,
        "realized_pnl": 0.0,
        "closed_trades": 0,
        "wins": 0,
        "losses": 0,
        "chart": cfg["chart"],
        "params": cfg["params"],
        "setting": cfg["setting"],
        "rule": cfg["setting"],
        "entry_rule": cfg["entry_rule"],
        "exit_rule": cfg["exit_rule"],
        "goal": cfg["goal"],
        "trail": cfg["trail"],
        "horizon_bars": cfg["horizon"],
        "started_at": now_iso(),
        "started_ts": time.time(),
        "last_bar_ts": last_bar_ts,
        "last_live_1m_ts": latest,
        "last_price": last_price,
        "last_check_at": now_iso(),
        "open": None,
        "pending_signal": None,
        "cooldown_until_ts": 0,
        "trades": [],
        "timing_written": [],
    }
    write_json(p["state"], state)
    log_event(book_key, {
        "event": "start",
        "reason": ("paper forward book started on live Kraken 1m feed; "
                   "funded-only; no phone push; no live rule change"),
        "status": "paper_forward",
        "rule": cfg["setting"],
        "entry_rule": cfg["entry_rule"],
        "exit_rule": cfg["exit_rule"],
        "start_balance": STAKE,
        "stake_usd": STAKE,
        "fee_model": "funded",
        "fee_side_pct": FEE_SIDE * 100.0,
        "last_closed_chart_bar_ts": last_bar_ts,
        "last_closed_chart_bar_iso": (ts_iso(last_bar_ts)
                                      if last_bar_ts else None),
        "last_price": last_price,
        "one_book_per_coin": True,
    })
    log(f"start {book_key} {cfg['coin']} R{cfg['relative']} | "
        f"balance=${STAKE:.0f} fee={FEE_SIDE*100:.2f}%/side "
        f"last_bar={ts_iso(last_bar_ts) if last_bar_ts else '-'} "
        f"price={last_price}")
    return state


def load_state(book_key):
    p = paths_for(book_key)
    try:
        s = json.loads(p["state"].read_text(encoding="utf-8"))
        if isinstance(s, dict) and s.get("model_id") == BOOKS[book_key]["model_id"]:
            return s
    except Exception:
        pass
    return None


def save_state(book_key, state):
    state["last_check_at"] = now_iso()
    write_json(paths_for(book_key)["state"], state)


def close_trade(book_key, state, pos, bar, exit_px, reason, outcome):
    cfg = BOOKS[book_key]
    entry_px = float(pos["entry_px"])
    exit_px = float(exit_px)
    stake = float(state["stake_usd"])
    gross = stake * (exit_px / entry_px - 1.0)
    entry_fee = stake * FEE_SIDE
    exit_fee = stake * (exit_px / entry_px) * FEE_SIDE
    net = gross - entry_fee - exit_fee
    now_ts = time.time()
    trade_id = f"{book_key}:{int(pos['entry_ts'])}"
    trade = {
        "trade_id": trade_id,
        "coin": cfg["coin"],
        "book": book_key,
        "model_id": cfg["model_id"],
        "relative": cfg["relative"],
        "entry_ts": int(pos["entry_ts"]),
        "entry_iso": ts_iso(pos["entry_ts"]),
        "exit_ts": int(bar["exit_ts"]),
        "exit_iso": ts_iso(bar["exit_ts"]),
        "entry_px": round(entry_px, 10),
        "exit_px": round(exit_px, 10),
        "stake_usd": stake,
        "gross_pnl": round(gross, 6),
        "entry_fee": round(entry_fee, 6),
        "exit_fee": round(exit_fee, 6),
        "net_pnl": round(net, 6),
        "net_result_usd": round(net, 2),
        "outcome": outcome,
        "exit_reason": reason,
        "bars_held": int(pos["bars_held"]),
        "stop_px": round(float(pos["stop_px"]), 10),
        "goal_px": (round(entry_px * (1.0 + cfg["goal"]), 10)
                    if cfg["goal"] else None),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
    }
    state["balance"] = float(state["balance"]) + net
    state["realized_pnl"] = float(state["realized_pnl"]) + net
    state["closed_trades"] = int(state["closed_trades"]) + 1
    if net > 0:
        state["wins"] = int(state["wins"]) + 1
    else:
        state["losses"] = int(state["losses"]) + 1
    state["trades"].append(trade)
    log_event(book_key, {
        "event": "exit",
        "trade_id": trade_id,
        "entry_ts": trade["entry_ts"],
        "entry_iso": trade["entry_iso"],
        "exit_ts": trade["exit_ts"],
        "exit_iso": trade["exit_iso"],
        "entry_px": trade["entry_px"],
        "exit_px": trade["exit_px"],
        "stake_usd": stake,
        "gross_pnl": trade["gross_pnl"],
        "entry_fee": trade["entry_fee"],
        "exit_fee": trade["exit_fee"],
        "net_pnl": trade["net_pnl"],
        "net_result_usd": trade["net_result_usd"],
        "balance_after": round(float(state["balance"]), 6),
        "outcome": outcome,
        "reason": reason,
        "bars_held": trade["bars_held"],
        "timing_status": ("pending_30m_after_exit"
                          if net < 0 else "not_losing"),
    })
    log(f"exit {book_key} {cfg['coin']} {outcome} {reason} "
        f"net=${net:+.2f} bal=${state['balance']:.2f} "
        f"entry={trade['entry_iso']} exit={trade['exit_iso']}")


def process_new_bars(book_key, state, con, bars_chart, latest_1m_ts):
    cfg = BOOKS[book_key]
    bar_sec = cfg["bar_minutes"] * 60
    horizon = int(cfg["horizon"])
    target = cfg["goal"]
    trail = cfg["trail"]
    changed = False
    new_ts = [int(t) for t in bars_chart["TS"] if int(t) > int(state["last_bar_ts"])]
    if not new_ts:
        state["last_live_1m_ts"] = latest_1m_ts
        return False
    sig_cfg = None
    # Build signal config once over the loaded chart window.
    try:
        sig_cfg = signal_cfg_for_book(book_key, bars_chart)
    except Exception as exc:
        log(f"signal config error {book_key}: {type(exc).__name__}: {exc}")
    sig_arr = sig_cfg["sig"] if sig_cfg is not None else np.zeros(len(bars_chart["C"]), dtype=bool)
    stop_arr = sig_cfg["stop_at_sig"] if sig_cfg is not None else np.full(len(bars_chart["C"]), np.nan)
    ts_to_idx = {int(t): i for i, t in enumerate(bars_chart["TS"])}

    for bar_ts in new_ts:
        idx = ts_to_idx.get(bar_ts)
        if idx is None:
            continue
        O = float(bars_chart["O"][idx]); H = float(bars_chart["H"][idx])
        L = float(bars_chart["L"][idx]); C = float(bars_chart["C"][idx])
        ok = bool(bars_chart["OK"][idx])
        bar = {"ts": bar_ts, "exit_ts": bar_ts + bar_sec,
               "O": O, "H": H, "L": L, "C": C, "OK": ok}

        # 1. Fill a pending entry at this bar's open.
        pend = state.get("pending_signal")
        if pend and bar_ts > int(pend["signal_bar_ts"]):
            stop_px = float(pend.get("stop_px") or 0.0)
            if not np.isfinite(stop_px) or stop_px <= 0:
                stop_px = O * 0.95
            pos = {
                "entry_ts": bar_ts,
                "entry_px": O,
                "stop_px": stop_px,
                "high": O,
                "bars_held": 0,
                "signal_bar_ts": int(pend["signal_bar_ts"]),
                "signal_close": float(pend["signal_close"]),
                "trade_id": f"{book_key}:{bar_ts}",
            }
            state["open"] = pos
            state["pending_signal"] = None
            log_event(book_key, {
                "event": "buy",
                "trade_id": pos["trade_id"],
                "entry_ts": bar_ts,
                "entry_iso": ts_iso(bar_ts),
                "entry_px": round(O, 10),
                "stop_px": round(stop_px, 10),
                "goal_pct": target,
                "stake_usd": float(state["stake_usd"]),
                "balance_after": round(float(state["balance"]), 4),
                "reason": (f"signal at {ts_iso(pend['signal_bar_ts'])}; "
                           f"fill next {cfg['chart']} open; "
                           f"rule={cfg['setting']}"),
                "signal_ts": int(pend["signal_bar_ts"]),
                "signal_close": round(float(pend["signal_close"]), 10),
            })
            log(f"buy {book_key} {cfg['coin']} entry={ts_iso(bar_ts)} "
                f"px={O:.10g} stop={stop_px:.10g}")

        # 2. Process an open position on this bar.
        pos = state.get("open")
        if pos is not None and bar_ts >= int(pos["entry_ts"]):
            pos["bars_held"] = int(pos["bars_held"]) + 1
            entry_px = float(pos["entry_px"])
            stop_px = float(pos["stop_px"])
            exited = False
            exit_px = None
            reason = None
            outcome = None
            if L <= stop_px:
                exit_px = O if O < stop_px else stop_px
                reason = f"stop hit -{(1.0 - stop_px / entry_px) * 100:.2f}%"
                outcome = "stop"
                exited = True
            else:
                if target:
                    tpx = entry_px * (1.0 + float(target))
                    if H >= tpx:
                        exit_px = max(O, tpx)
                        reason = f"goal hit +{float(target) * 100:.1f}%"
                        outcome = "goal"
                        exited = True
            if not exited:
                pos["high"] = max(float(pos["high"]), H)
                if trail:
                    if float(pos["high"]) >= entry_px * (1.0 + float(trail)):
                        ns = float(pos["high"]) * (1.0 - float(trail))
                        pos["stop_px"] = max(stop_px, ns)
                        stop_px = float(pos["stop_px"])
                if int(pos["bars_held"]) >= horizon:
                    exit_px = C
                    reason = f"hold clock {horizon} bars ({cfg['chart']})"
                    outcome = "timeout"
                    exited = True
            if exited:
                close_trade(book_key, state, pos, bar, exit_px, reason, outcome)
                state["open"] = None
                changed = True

        # 3. New signal on this closed bar (only when flat and not in cooldown).
        if (ok and state.get("open") is None and
                state.get("pending_signal") is None and
                bar_ts >= int(state.get("cooldown_until_ts") or 0) and
                idx < len(sig_arr) and bool(sig_arr[idx])):
            stop_px = float(stop_arr[idx])
            state["pending_signal"] = {
                "signal_bar_ts": bar_ts,
                "signal_close": C,
                "stop_px": stop_px,
                "created_at": now_iso(),
            }
            state["cooldown_until_ts"] = bar_ts + (horizon + 1) * bar_sec
            log_event(book_key, {
                "event": "decision",
                "action": "queue_entry",
                "signal_ts": bar_ts,
                "signal_iso": ts_iso(bar_ts),
                "signal_close": round(C, 10),
                "stop_px": round(stop_px, 10),
                "reason": (f"rule signal on closed {cfg['chart']} bar; "
                           f"entry at next {cfg['chart']} open"),
                "rule": cfg["setting"],
            })
            log(f"signal {book_key} {cfg['coin']} bar={ts_iso(bar_ts)} "
                f"close={C:.10g} stop={stop_px:.10g}")

        state["last_bar_ts"] = bar_ts
        changed = True

    state["last_live_1m_ts"] = latest_1m_ts
    return changed


# ── losing-trade timing tally ────────────────────────────────────────────
def load_bars_range(con, pair, start_ts, end_ts):
    rows = con.execute(
        "select ts, open, high, low, close from ohlcv1m "
        "where pair=? and ts>=? and ts<=? order by ts",
        (pair, int(start_ts), int(end_ts))).fetchall()
    return [{"ts": int(r[0]), "open": float(r[1]), "high": float(r[2]),
             "low": float(r[3]), "close": float(r[4])} for r in rows]


def judge_losing_trade(con, pair, trade, latest_1m_ts):
    """Same late/early entry and exit timing rule as timing_audit."""
    out = {
        "judged": False, "entry_timing": None, "exit_timing": None,
        "entry_progress": None, "late_entry_cost_usd": 0.0,
        "early_entry_cost_usd": 0.0, "early_exit_cost_usd": 0.0,
        "late_exit_cost_usd": 0.0, "entry_cost_usd": 0.0,
        "exit_cost_usd": 0.0, "reason": None,
    }
    entry_px = float(trade["entry_px"])
    exit_px = float(trade["exit_px"])
    entry_ts = int(trade["entry_ts"])
    exit_ts = int(trade["exit_ts"])
    qty = float(trade["stake_usd"]) / entry_px if entry_px > 0 else 0.0
    entry_floor = (entry_ts // 60) * 60
    pre_start = entry_floor - ENTRY_LOOKBACK_MIN * 60
    pre_end = entry_floor - 60
    pre = load_bars_range(con, pair, pre_start, pre_end)
    if len(pre) < 6:
        out["reason"] = "no collected 1m bars before entry"
        return out
    start_bar = min(pre, key=lambda b: b["low"])
    start_px = float(start_bar["low"])
    peak_end = int(entry_ts + ENTRY_PEAK_MIN * 60)
    peak_bars = load_bars_range(con, pair, start_bar["ts"], peak_end)
    if not peak_bars:
        out["reason"] = "no collected 1m bars around entry"
        return out
    peak_bar = max(peak_bars, key=lambda b: b["high"])
    peak_px = float(peak_bar["high"])
    span = peak_px - start_px
    progress = (entry_px - start_px) / span if span > 0 else 0.5
    progress = max(0.0, min(1.0, progress))
    near_peak = entry_px >= peak_px * (1.0 - NEAR_PEAK_PCT)
    entry_timing = "late" if (progress >= LATE_PROGRESS or near_peak) else "early"
    post_entry = load_bars_range(con, pair, entry_floor + 60, peak_end)
    min_after = min((b["low"] for b in post_entry), default=entry_px)
    late_cost = max(0.0, (entry_px - start_px) * qty)
    early_cost = max(0.0, (entry_px - min_after) * qty)
    out["entry_timing"] = entry_timing
    out["entry_progress"] = round(progress, 4)
    out["late_entry_cost_usd"] = round(late_cost, 2) if entry_timing == "late" else 0.0
    out["early_entry_cost_usd"] = round(early_cost, 2) if entry_timing == "early" else 0.0
    out["entry_cost_usd"] = (out["late_entry_cost_usd"]
                             if entry_timing == "late"
                             else out["early_entry_cost_usd"])
    # Exit timing needs 30 minutes of live bars after the exit.
    if latest_1m_ts < exit_ts + EXIT_LOOKAHEAD_MIN * 60:
        out["reason"] = "awaiting 30m after exit"
        return out
    exit_floor = (exit_ts // 60) * 60
    future = load_bars_range(con, pair, exit_floor + 60,
                             int(exit_ts + EXIT_LOOKAHEAD_MIN * 60))
    if not future:
        out["reason"] = "no collected 1m bars after exit"
        return out
    fut_high = max(float(b["high"]) for b in future)
    fut_low = min(float(b["low"]) for b in future)
    fut_close = float(future[-1]["close"])
    if fut_close > exit_px * (1.0 + FLAT_BAND_PCT):
        exit_timing = "early"
    elif fut_close < exit_px * (1.0 - FLAT_BAND_PCT):
        exit_timing = "late"
    else:
        exit_timing = "early" if (fut_high - exit_px) >= (exit_px - fut_low) else "late"
    held = load_bars_range(con, pair, entry_floor, exit_floor)
    peak_since_entry = max([entry_px] + [float(b["high"]) for b in held])
    early_exit_cost = max(0.0, (fut_high - exit_px) * qty)
    late_exit_cost = max(0.0, (peak_since_entry - exit_px) * qty)
    out.update({
        "judged": True,
        "entry_timing": entry_timing,
        "exit_timing": exit_timing,
        "entry_progress": round(progress, 4),
        "move_start_px": round(start_px, 8),
        "move_start_at": ts_iso(start_bar["ts"]),
        "move_peak_px": round(peak_px, 8),
        "move_peak_at": ts_iso(peak_bar["ts"]),
        "future_30m_high": round(fut_high, 8),
        "future_30m_low": round(fut_low, 8),
        "future_30m_close": round(fut_close, 8),
        "peak_since_entry_px": round(peak_since_entry, 8),
        "late_entry_cost_usd": out["late_entry_cost_usd"],
        "early_entry_cost_usd": out["early_entry_cost_usd"],
        "early_exit_cost_usd": round(early_exit_cost, 2) if exit_timing == "early" else 0.0,
        "late_exit_cost_usd": round(late_exit_cost, 2) if exit_timing == "late" else 0.0,
        "reason": None,
    })
    out["exit_cost_usd"] = (out["early_exit_cost_usd"]
                            if exit_timing == "early"
                            else out["late_exit_cost_usd"])
    return out


def update_tally(book_key, state, con, latest_1m_ts):
    cfg = BOOKS[book_key]
    p = paths_for(book_key)
    losing_rows = []
    late_e = early_e = early_x = late_x = 0
    cost_late_e = cost_early_e = cost_early_x = cost_late_x = 0.0
    judged_n = unjudged_n = 0
    for trade in state.get("trades", []):
        if float(trade.get("net_pnl") or 0.0) >= 0.0:
            continue
        timing = judge_losing_trade(con, cfg["coin"], trade, latest_1m_ts)
        row = {
            "trade_id": trade["trade_id"],
            "entry_ts": trade["entry_ts"],
            "entry_iso": trade["entry_iso"],
            "exit_ts": trade["exit_ts"],
            "exit_iso": trade["exit_iso"],
            "entry_px": trade["entry_px"],
            "exit_px": trade["exit_px"],
            "net_result_usd": trade["net_result_usd"],
            "exit_reason": trade["exit_reason"],
            **timing,
        }
        losing_rows.append(row)
        if timing.get("judged"):
            judged_n += 1
            if timing["entry_timing"] == "late":
                late_e += 1; cost_late_e += timing["late_entry_cost_usd"]
            else:
                early_e += 1; cost_early_e += timing["early_entry_cost_usd"]
            if timing["exit_timing"] == "early":
                early_x += 1; cost_early_x += timing["early_exit_cost_usd"]
            else:
                late_x += 1; cost_late_x += timing["late_exit_cost_usd"]
            if trade["trade_id"] not in state.setdefault("timing_written", []):
                log_event(book_key, {
                    "event": "timing",
                    "trade_id": trade["trade_id"],
                    "entry_timing": timing["entry_timing"],
                    "exit_timing": timing["exit_timing"],
                    "entry_progress": timing["entry_progress"],
                    "late_entry_cost_usd": timing["late_entry_cost_usd"],
                    "early_entry_cost_usd": timing["early_entry_cost_usd"],
                    "early_exit_cost_usd": timing["early_exit_cost_usd"],
                    "late_exit_cost_usd": timing["late_exit_cost_usd"],
                    "net_result_usd": trade["net_result_usd"],
                    "reason": "losing trade timing mark (late/early entry and exit)",
                })
                state["timing_written"].append(trade["trade_id"])
        else:
            unjudged_n += 1
    tally = {
        "generated_at": now_iso(),
        "book": book_key,
        "coin": cfg["coin"],
        "relative": cfg["relative"],
        "model_id": cfg["model_id"],
        "status": "paper_forward",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "fee_model": "funded",
        "fee_side_pct": FEE_SIDE * 100.0,
        "stake_usd": float(state["stake_usd"]),
        "start_balance": float(state["start_balance"]),
        "balance": round(float(state["balance"]), 2),
        "realized_pnl": round(float(state["realized_pnl"]), 2),
        "closed_trades": len(state.get("trades", [])),
        "wins": int(state.get("wins") or 0),
        "losses": int(state.get("losses") or 0),
        "win_rate": (round(int(state.get("wins") or 0)
                           / max(1, len(state.get("trades", []))), 4)
                     if state.get("trades") else None),
        "losing_trade_tally": {
            "total_losing": len(losing_rows),
            "judged": judged_n,
            "unjudged": unjudged_n,
            "late_entries": {"count": late_e, "cost_usd": round(cost_late_e, 2)},
            "early_entries": {"count": early_e, "cost_usd": round(cost_early_e, 2)},
            "early_exits": {"count": early_x, "cost_usd": round(cost_early_x, 2)},
            "late_exits": {"count": late_x, "cost_usd": round(cost_late_x, 2)},
            "trades": losing_rows,
        },
        "rules": {
            "entry_lookback_min": ENTRY_LOOKBACK_MIN,
            "entry_peak_window_min": ENTRY_PEAK_MIN,
            "late_progress_cutoff": LATE_PROGRESS,
            "near_peak_pct": NEAR_PEAK_PCT,
            "exit_lookahead_min": EXIT_LOOKAHEAD_MIN,
            "flat_band_pct": FLAT_BAND_PCT,
            "note": ("Losing trades are marked late or early on entry and "
                     "exit using the timing_audit rule; exit mark waits "
                     "for 30 minutes of bars after the exit."),
        },
    }
    write_json(p["tally"], tally)
    return tally


def cycle_book(book_key, con):
    cfg = BOOKS[book_key]
    p = paths_for(book_key)
    try:
        p["hb"].parent.mkdir(exist_ok=True)
        p["hb"].write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass
    cutoff = ((int(time.time()) - 60) // 60) * 60
    row = con.execute(
        "select max(ts) from ohlcv1m where pair=? and ts<=?",
        (cfg["coin"], int(cutoff))).fetchone()
    latest = int(row[0]) if row and row[0] is not None else None
    if latest is None:
        return None
    state = load_state(book_key)
    if state is None:
        state = new_state(book_key, con, cutoff)
    bar_sec = cfg["bar_minutes"] * 60
    if latest > int(state.get("last_live_1m_ts") or 0):
        lookback_sec = 72 * 3600 if cfg["bar_minutes"] >= 60 else 6 * 3600
        start_ts = ((int(state["last_bar_ts"]) - lookback_sec) // bar_sec) * bar_sec
        if start_ts < 0:
            start_ts = 0
        b1 = load_dense_1m(con, cfg["coin"], start_ts, latest)
        if b1 is not None:
            ch = resample_chart(b1, cfg["bar_minutes"])
            if ch is not None:
                process_new_bars(book_key, state, con, ch, latest)
        # Latest live price for the heartbeat/state.
        r2 = con.execute(
            "select close from ohlcv1m where pair=? and ts=?",
            (cfg["coin"], latest)).fetchone()
        if r2 and r2[0] is not None:
            state["last_price"] = float(r2[0])
    tally = update_tally(book_key, state, con, latest)
    save_state(book_key, state)
    return tally


def write_combined_tally(tallies):
    doc = {
        "generated_at": now_iso(),
        "kind": "family_relatives_paper_forward_tally",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "fee_model": "funded",
        "fee_side_pct": FEE_SIDE * 100.0,
        "one_book_per_coin": True,
        "start_balance_per_book": STAKE,
        "books": tallies,
    }
    write_json(TALLY_ALL_PATH, doc)


def pid_alive(pid):
    try:
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {int(pid)}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=5)
        return str(int(pid)) in (out.stdout or "")
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=float, default=LOOP_S)
    args = ap.parse_args()
    if args.loop and PID_PATH.exists():
        try:
            old = int(PID_PATH.read_text(encoding="utf-8").strip())
            if old != os.getpid() and pid_alive(old):
                log(f"paper loop already running pid={old}; exiting")
                return
        except Exception:
            pass
    if args.loop:
        PID_PATH.write_text(str(os.getpid()), encoding="utf-8")
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)
    con.execute("PRAGMA busy_timeout=10000")
    log(f"family relatives paper books start pid={os.getpid()} "
        f"books={len(BOOKS)} fee={FEE_SIDE*100:.2f}%/side")
    for book_key, cfg in BOOKS.items():
        log(f"active {book_key} {cfg['coin']} R{cfg['relative']} "
            f"setting={cfg['setting']} params="
            f"{json.dumps(cfg['params'], sort_keys=True)}")
    while True:
        tallies = {}
        for book_key in BOOKS:
            try:
                t = cycle_book(book_key, con)
                if t is not None:
                    tallies[book_key] = t
            except Exception as exc:
                log(f"cycle error {book_key}: {type(exc).__name__}: {exc}")
        if tallies:
            write_combined_tally(tallies)
        if not args.loop or args.once:
            break
        time.sleep(max(5.0, float(args.interval)))
    con.close()


if __name__ == "__main__":
    main()
