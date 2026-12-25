"""Daily calibration on fresh contest-coin bars after 2026-12-20.

Once per UTC day:
  1. Add every complete new UTC day after 2026-12-20 to a separate tuning
     tape, race_bars_tune_2026_12_21.npz, built from the live ohlcv_cache.db.
  2. Score the live active setting plus candidate settings on the tuning tape.
  3. Write the result to daily_calibration_result.json for the console and
     Overwatch (the best setting and how much it beats the live rule by).

Read-only on live state. It never writes racer_config.json or proven_ranges.
It uses the tuning tape only. The fresh holdout tape is separate and is never
read or written by this job.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sqlite3
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))
import funded_score as _fs

LIVE_DB = ROOT.parent / "kraken_scout" / "ohlcv_cache.db"
CFG = ROOT / "racer_config.json"
TUNE_TAPE = ROOT / "race_bars_tune_2026_12_21.npz"
TUNE_META = ROOT / "race_tape_tune_2026_12_21.json"
RESULT = ROOT / "daily_calibration_result.json"
STATE = ROOT / "daily_calibration_state.json"
HEARTBEAT = ROOT / "daily_calibration.hb"
PIDFILE = ROOT / "daily_calibration.pid"

T0 = int(datetime(2026, 12, 21, tzinfo=timezone.utc).timestamp())
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]
TIERS = ("1k", "10k", "25k", "100k")
MEANINGFUL_START_DAYS = 31


def iso(ts):
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def setting_sha(setting):
    raw = json.dumps(setting or {}, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {} if default is None else default


def write_json_atomic(path, doc):
    tmp = Path(path).with_suffix(Path(path).suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def write_heartbeat(extra=None):
    doc = {"at": now_iso(), "pid": os.getpid()}
    if extra:
        doc.update(extra)
    try:
        tmp = HEARTBEAT.with_suffix(".hb.tmp")
        tmp.write_text(json.dumps(doc) + "\n", encoding="utf-8")
        os.replace(tmp, HEARTBEAT)
    except Exception:
        pass


def _heartbeat_thread(stop_evt, extra_ref):
    while not stop_evt.wait(20):
        write_heartbeat(extra_ref.get("last"))


def build_tuning_tape(now=None):
    """Add all complete UTC days after 2026-12-20 to the tuning tape."""
    now = now or datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_excl = int(day_start.timestamp())
    if end_excl <= T0:
        raise RuntimeError("no complete new UTC day after 2026-12-20 yet")
    T = int((end_excl - T0) // 60)
    days = T // 1440
    if T % 1440 != 0:
        raise RuntimeError("tuning tape length must be whole days")
    if not LIVE_DB.exists():
        raise RuntimeError(f"live db missing: {LIVE_DB}")
    old = read_json(TUNE_META, {})
    old_days = int(old.get("days") or 0)
    con = sqlite3.connect(f"file:{LIVE_DB.as_posix()}?mode=ro", uri=True)
    con.execute("PRAGMA busy_timeout=3000")
    out = {}
    coverage = {}
    for p in COINS:
        rows = con.execute(
            "SELECT ts, open, high, low, close, volume FROM ohlcv1m "
            "WHERE pair=? AND ts>=? AND ts<? ORDER BY ts",
            (p, T0, end_excl)).fetchall()
        if not rows:
            con.close()
            raise RuntimeError(f"{p}: no bars in tuning tape window")
        a = np.asarray(rows, dtype=np.float64)
        idx = ((a[:, 0].astype(np.int64) - T0) // 60).astype(np.int64)
        ok = (idx >= 0) & (idx < T)
        a, idx = a[ok], idx[ok]
        if not len(a):
            con.close()
            raise RuntimeError(f"{p}: no bars inside the tuning grid")
        o = np.full(T, np.nan); h = np.full(T, np.nan)
        l = np.full(T, np.nan); c = np.full(T, np.nan)
        v = np.zeros(T)
        o[idx] = a[:, 1]; h[idx] = a[:, 2]; l[idx] = a[:, 3]
        c[idx] = a[:, 4]; v[idx] = a[:, 5]
        valid = ~np.isnan(c)
        last = np.where(valid, np.arange(T), 0)
        np.maximum.accumulate(last, out=last)
        first_valid = int(np.argmax(valid))
        for arr in (o, h, l, c):
            filled = arr[last].copy()
            if first_valid > 0:
                filled[:first_valid] = arr[first_valid]
            arr[:] = filled
        c[valid] = a[:, 4]
        out[f"{p}_O"] = o.astype(np.float32)
        out[f"{p}_H"] = h.astype(np.float32)
        out[f"{p}_L"] = l.astype(np.float32)
        out[f"{p}_C"] = c.astype(np.float32)
        out[f"{p}_V"] = v.astype(np.float32)
        out[f"{p}_N"] = np.zeros(T, dtype=np.float32)
        out[f"{p}_BV"] = np.zeros(T, dtype=np.float32)
        out[f"{p}_SV"] = np.zeros(T, dtype=np.float32)
        out[f"{p}_OK"] = valid
        fi = int(np.argmax(valid))
        li = int(T - 1 - np.argmax(valid[::-1]))
        coverage[p] = {"bars": int(valid.sum()),
                       "missing_minutes": int(T - int(valid.sum())),
                       "first_utc": iso(T0 + fi * 60),
                       "last_utc": iso(T0 + li * 60)}
    con.close()
    tmp = TUNE_TAPE.with_name(TUNE_TAPE.stem + ".tmp.npz")
    np.savez(tmp, **out)
    os.replace(tmp, TUNE_TAPE)
    meta = {
        "format": "scout_tuning_tape_v1",
        "file": TUNE_TAPE.name,
        "source": "kraken_scout/ohlcv_cache.db table ohlcv1m (read-only)",
        "method": ("complete UTC days only from 2026-12-21 00:00; "
                   "missing minutes flat-filled with prior close, volume 0"),
        "t0": T0,
        "t0_iso": iso(T0),
        "end": end_excl,
        "end_iso": iso(end_excl),
        "last_bar_utc": iso(end_excl - 60),
        "days": days,
        "days_added": max(0, days - old_days),
        "minutes": T,
        "start_days": days,
        "meaningful_start_days": MEANINGFUL_START_DAYS,
        "coins": list(COINS),
        "coin_count": len(COINS),
        "keys": len(out),
        "holdout_isolated": True,
        "coverage": coverage,
        "updated_at": now_iso(),
    }
    write_json_atomic(TUNE_META, meta)
    return meta


def _load_candidate_settings(live):
    """Candidate settings around the live rule. Read-only on racer_config.json."""
    cands = []
    seen = set()

    def add(origin, setting):
        key = json.dumps(setting, sort_keys=True, separators=(",", ":"))
        if key in seen:
            return
        seen.add(key)
        cands.append({"id": f"c{len(cands):02d}", "origin": origin,
                      "setting": copy.deepcopy(setting)})

    add("live_active", live)
    for g in (0.015, 0.02, 0.025, 0.04, 0.05, 0.08):
        s = copy.deepcopy(live); s["goal"] = g; add("goal_neighbor", s)
    for st in (0.014, 0.019, 0.026, 0.036, 0.05):
        s = copy.deepcopy(live); s["stop"] = st; add("stop_neighbor", s)
    for h in (60, 240, 480, 720, 1440, 2880):
        s = copy.deepcopy(live); s["hold"] = h; add("hold_neighbor", s)
    for rv in (0.02, 0.03, 0.08, 0.10):
        s = copy.deepcopy(live); s["risk_mode"] = "percent"
        s["risk_value"] = rv; add("risk_neighbor", s)
    for tr in (0.01, 0.02, 0.03):
        s = copy.deepcopy(live); s["trail"] = tr; add("trail_neighbor", s)
    for pn, ln in (("half1", "none"), ("half1", "3step"),
                   ("none", "2step"), ("none", "3step")):
        s = copy.deepcopy(live); s["partial"] = pn; s["ladder"] = ln
        add("exit_plan_neighbor", s)
    params = live.get("params") or {}
    mins0 = int(params.get("mins", 24))
    mv0 = float(params.get("mv", 0.006))
    for mins in (12, 18, 30, 36):
        s = copy.deepcopy(live); s.setdefault("params", {})["mins"] = mins
        add("entry_mins_neighbor", s)
    for mv in (0.020, 0.023, 0.030, 0.035):
        s = copy.deepcopy(live); s.setdefault("params", {})["mv"] = mv
        add("entry_mv_neighbor", s)
    filt0 = live.get("filters") if isinstance(live.get("filters"), dict) else {}
    for label, patch in (
            ("filter_avg_1h_off", {"avg_1h": "none"}),
            ("filter_trend_5m_off", {"trend_5m": "none"}),
            ("filter_spread_cap_off", {"spread_cap_pct": None}),
            ("filter_cooldown_60", {"cooldown_min": 60}),
            ("filter_hours_00_12", {"hour_start": 0, "hour_len": 12})):
        if not filt0:
            break
        f = dict(filt0); f.update(patch)
        s = copy.deepcopy(live); s["filters"] = f
        add(label, s)
    return cands


def _filtered_entries(D, setting, rg):
    """Immediate-entry signals matching the live filtered rule on the tape.

    The live filtered rule enters at the signal minute close (no extra trigger
    buffer) and applies: price above 1h mean, 5m trend, UTC hours, spread cap,
    same-coin cooldown, and momentum over params.mins >= params.mv.
    """
    mins = int((setting.get("params") or {}).get("mins", 24))
    mv = float((setting.get("params") or {}).get("mv", 0.006))
    filt = setting.get("filters") if isinstance(setting.get("filters"), dict) else {}
    avg_on = str(filt.get("avg_1h") or "").lower() == "above"
    trend = str(filt.get("trend_5m") or "").lower()
    try:
        hl = int(filt.get("hour_len") if filt.get("hour_len") is not None else 24)
        hs = int(filt.get("hour_start") or 0)
    except (TypeError, ValueError):
        hl, hs = 24, 0
    cap = filt.get("spread_cap_pct")
    try:
        cap = None if cap is None else float(cap)
    except (TypeError, ValueError):
        cap = None
    try:
        cd_min = int(filt.get("cooldown_min") or 0)
    except (TypeError, ValueError):
        cd_min = 0
    T = int(rg.T)
    T0 = int(rg.T0)
    out = {}
    for c in rg.COINS:
        b = D.bars[c]
        C = b["C"]
        n = len(C)
        start = max(mins, 60 if avg_on else 0, 5 if trend else 0) + 1
        stop = n - 61  # signal bar leaves room for the simulator tail
        if stop <= start:
            out[c] = {"t": np.zeros(0, dtype=np.int64),
                      "px": np.zeros(0, dtype=np.float64)}
            continue
        idx = np.arange(start, stop, dtype=np.int64)
        px = C[idx]
        prev = C[idx - mins]
        valid = (px > 0) & (prev > 0) & np.isfinite(px) & np.isfinite(prev)
        strength = np.where(valid, px / np.where(prev > 0, prev, 1.0) - 1.0, -1e9)
        mask = valid & (strength >= mv)
        if avg_on:
            cs = np.concatenate([[0.0], np.cumsum(C)])
            avg = (cs[idx + 1] - cs[idx - 59]) / 60.0
            mask &= px > avg
        if trend in ("down", "up"):
            p5 = C[idx - 5]
            mask &= (p5 > 0)
            if trend == "down":
                mask &= px < p5
            else:
                mask &= px > p5
        if 0 < hl < 24:
            hour = ((T0 + idx * 60) // 3600) % 24
            mask &= ((hour - hs) % 24) < hl
        if cap is not None and D.cost[c] * 100.0 > cap:
            mask[:] = False
        keep = []
        last_ts = None
        for i in idx[mask]:
            ts_b = T0 + int(i) * 60
            if cd_min > 0 and last_ts is not None and ts_b - last_ts < cd_min * 60:
                continue
            keep.append(int(i))
            last_ts = ts_b
        if keep:
            ka = np.asarray(keep, dtype=np.int64)
            out[c] = {"t": (ka + 1).astype(np.int64), "px": C[ka].astype(np.float64)}
        else:
            out[c] = {"t": np.zeros(0, dtype=np.int64),
                      "px": np.zeros(0, dtype=np.float64)}
    return out


def _score_setting(D, setting, days, rg, core, rl, entries_cache):
    ec = rl._cfg_for_eval(setting)
    mins = int((setting.get("params") or {}).get("mins", 24))
    mv = float((setting.get("params") or {}).get("mv", 0.006))
    filt = setting.get("filters") if isinstance(setting.get("filters"), dict) else {}
    ekey = json.dumps({"mins": mins, "mv": mv, "filters": filt},
                      sort_keys=True, separators=(",", ":"))
    if ekey not in entries_cache:
        entries_cache[ekey] = _filtered_entries(D, setting, rg)
    entries = entries_cache[ekey]
    plan = list(ec.get("ladder_plan") or []) + list(ec.get("partial_plan") or [])
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    outs = core.build_outcomes(
        D, entries, ec["goal"], ec["trail"], ec["hold"], plan,
        only_si=only_si, timing=None)
    tier_out = {}
    total_wins = total_losses = total_unfinished = 0
    total_trades = total_trade_wins = 0
    total_net = 0.0
    worst_all = None
    for tier in TIERS:
        states = []
        for day in range(days):
            st = core.simulate_contest_sequence(
                D, entries, outs, tier, ec["risk_mode"], ec["risk_value"],
                ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
                start_t=int(day) * 1440, end_t=int(days) * 1440,
                coins=None, cost_mult=1.0,
                no_rotate=bool(ec.get("no_rotate", False)),
                streak_pause_count=ec.get("streak_pause_count"),
                streak_pause_hours=ec.get("streak_pause_hours"),
                attempt_loss_stop=ec.get("attempt_loss_stop"),
                loss_size_step=ec.get("loss_size_step"),
                loss_size_min=ec.get("loss_size_min", 0.25),
                leader_recover_after=ec.get("leader_recover_after"),
                leader_recover_pct=ec.get("leader_recover_pct", 0.01),
                record_trades=True)
            states.append(st)
        wins = sum(int(s.get("wins") or 0) for s in states)
        losses = sum(int(s.get("losses") or 0) for s in states)
        unfinished = sum(1 for s in states if s.get("unfinished"))
        pnls = []
        for s in states:
            for rec in (s.get("wins_detail_all") or []) + (s.get("losses_detail_all") or []):
                for tr in rec.get("trades_log") or []:
                    pnls.append(float(tr.get("pnl") or 0.0))
            for tr in s.get("unfinished_trade_log") or []:
                pnls.append(float(tr.get("pnl") or 0.0))
        trades = len(pnls)
        tw = sum(1 for p in pnls if p > 0)
        net = float(sum(pnls))
        worst = None
        for s in states:
            vals = [v for v in (s.get("worst_bal"), s.get("unfinished_worst_bal"))
                    if v is not None]
            if vals:
                v = min(float(x) for x in vals)
                worst = v if worst is None else min(worst, v)
        tier_out[tier] = {
            "starts": days,
            "paths": wins + losses,
            "wins": wins,
            "losses": losses,
            "unfinished_starts": unfinished,
            "trades": trades,
            "trade_wins": tw,
            "trade_losses": trades - tw,
            "trade_win_rate": round(tw / trades, 4) if trades else 0.0,
            "path_win_rate": round(wins / (wins + losses), 4) if (wins + losses) else 0.0,
            "net_usd": round(net, 2),
            "worst_bal": round(worst, 2) if worst is not None else None,
        }
        total_wins += wins; total_losses += losses
        total_unfinished += unfinished
        total_trades += trades; total_trade_wins += tw
        total_net += net
        if worst is not None:
            worst_all = worst if worst_all is None else min(worst_all, worst)
    totals = {
        "starts": days,
        "paths": total_wins + total_losses,
        "wins": total_wins,
        "losses": total_losses,
        "unfinished_starts": total_unfinished,
        "trades": total_trades,
        "trade_wins": total_trade_wins,
        "trade_losses": total_trades - total_trade_wins,
        "trade_win_rate": round(total_trade_wins / total_trades, 4) if total_trades else 0.0,
        "path_win_rate": round(total_wins / (total_wins + total_losses), 4)
        if (total_wins + total_losses) else 0.0,
        "net_usd": round(total_net, 2),
        "worst_bal": round(worst_all, 2) if worst_all is not None else None,
    }
    return {"tiers": tier_out, "totals": totals}


def _funded_metrics(score):
    """Project a calibration score onto the shared funded-paycheck order.

    Explicit funded fields are used when present; older contest-only scores
    are projected so the prerequisite, pass/streak and floor facts still
    rank in the one house order.
    """
    score = score or {}
    explicit = score.get("funded")
    if isinstance(explicit, dict) and explicit:
        return explicit
    t = score.get("totals") or {}
    wins = int(t.get("wins") or 0)
    losses = int(t.get("losses") or 0)
    paths = wins + losses
    tiers = score.get("tiers") or {}
    streak_accounts = 0
    longest = 0
    fees = 0.0
    paychecks = 0
    for tier_key, tr in tiers.items():
        try:
            principal = float(tr.get("principal") or tr.get("start") or 0.0)
            tier_wins = int(tr.get("wins") or 0)
        except (TypeError, ValueError):
            continue
        if tier_wins >= 2:
            streak_accounts += 1
            longest = max(longest, tier_wins)
        paychecks += tier_wins
        if principal <= 0:
            principal = next((float(k) for k in _fs.ENTRY_FEES_USD
                              if f"{int(k)}" == tier_key.replace("k", "000")), 0.0)
        fees += _fs.entry_fee_usd(principal) * int(tr.get("starts") or 0)
    net_usd = float(t.get("net_usd") or 0.0)
    return {
        "contest_passes": wins,
        "contest_pass_eligible": wins > 0,
        "funded_accounts": wins,
        "paychecks": paychecks,
        "lifetime_net_paychecks_usd": round(net_usd - fees, 2),
        "accounts_streak_ge2": streak_accounts,
        "longest_streak": longest,
        "floor_survival_rate": ((paths - losses) / paths) if paths else 0.0,
        "post_payout_buffer_pct_principal": 0.0,
        "trade_win_rate": float(t.get("trade_win_rate") or 0.0),
        "median_days_to_first_paycheck": None,
    }


def _rank_key(score):
    """Higher-is-better funded-paycheck rank key (funded_score.score_key)."""
    return _fs.score_key(_funded_metrics(score))


def _delta(best_score, live_score):
    bt = best_score.get("totals") or {}
    lt = live_score.get("totals") or {}
    return {
        "wins_delta": int(bt.get("wins") or 0) - int(lt.get("wins") or 0),
        "losses_delta": int(bt.get("losses") or 0) - int(lt.get("losses") or 0),
        "net_usd_delta": round(float(bt.get("net_usd") or 0.0) - float(lt.get("net_usd") or 0.0), 2),
        "trades_delta": int(bt.get("trades") or 0) - int(lt.get("trades") or 0),
        "trade_win_rate_delta": round(float(bt.get("trade_win_rate") or 0.0) - float(lt.get("trade_win_rate") or 0.0), 4),
        "per_tier_wins_delta": {
            tier: int(((best_score.get("tiers") or {}).get(tier) or {}).get("wins") or 0)
                    - int(((live_score.get("tiers") or {}).get(tier) or {}).get("wins") or 0)
            for tier in TIERS
        },
        "per_tier_net_usd_delta": {
            tier: round(float(((best_score.get("tiers") or {}).get(tier) or {}).get("net_usd") or 0.0)
                        - float(((live_score.get("tiers") or {}).get(tier) or {}).get("net_usd") or 0.0), 2)
            for tier in TIERS
        },
    }


def run_calibration(force=False):
    started = time.time()
    cfg = read_json(CFG, {})
    live = copy.deepcopy(cfg.get("active_setting") or {})
    if not live:
        raise RuntimeError("no active_setting in racer_config.json")
    meta = build_tuning_tape()
    days = int(meta["days"])

    import race_grid as rg
    import race_grid_core as core
    import racer_learn as rl

    core._WORKER_DATA = None
    rg._FEATURE_CACHE.clear()
    rg.use_tape(TUNE_TAPE, T0, days)
    core.T = rg.T
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()

    cands = _load_candidate_settings(live)
    entries_cache = {}
    live_sha = setting_sha(live)
    scored = []
    for cand in cands:
        c0 = time.time()
        score = _score_setting(D, cand["setting"], days, rg, core, rl, entries_cache)
        scored.append({"id": cand["id"], "origin": cand["origin"],
                       "is_live": cand["setting"] == live,
                       "setting_sha256": setting_sha(cand["setting"]),
                       "setting": cand["setting"], "score": score,
                       "elapsed_s": round(time.time() - c0, 2)})
        print(f"daily_calibration {now_iso()} {cand['id']} {cand['origin']} "
              f"wins={score['totals']['wins']} trades={score['totals']['trades']} "
              f"net=${score['totals']['net_usd']} "
              f"wr={score['totals']['trade_win_rate']} "
              f"elapsed={time.time()-c0:.1f}s", flush=True)
    live_row = next((r for r in scored if r["is_live"]), scored[0])
    ranked = sorted(scored, key=lambda r: _rank_key(r["score"]), reverse=True)
    best = ranked[0]
    challengers = [r for r in ranked if not r["is_live"]]
    best_ch = challengers[0] if challengers else None
    live_score = live_row["score"]
    best_delta = _delta(best["score"], live_score)
    ch_delta = _delta(best_ch["score"], live_score) if best_ch else None
    if best["is_live"]:
        summary = (f"Daily calibration {now_iso()[:10]} on {days} new tuning days: "
                   f"the live rule is best at {live_score['totals']['wins']} path wins "
                   f"and ${live_score['totals']['net_usd']:.2f} net USD; "
                   f"no candidate beats it by the rank rule.")
    else:
        summary = (f"Daily calibration {now_iso()[:10]} on {days} new tuning days: "
                   f"best {best['id']} ({best['origin']}) beats the live rule by "
                   f"{best_delta['wins_delta']:+d} path wins, "
                   f"${best_delta['net_usd_delta']:+.2f} net USD and "
                   f"{best_delta['trade_win_rate_delta']*100:+.2f}% closed-trade win rate.")
    top = []
    for r in ranked[:10]:
        top.append({
            "id": r["id"], "origin": r["origin"], "is_live": r["is_live"],
            "setting": r["setting"], "totals": r["score"]["totals"],
            "net_usd_vs_live": round(r["score"]["totals"]["net_usd"]
                                     - live_score["totals"]["net_usd"], 2),
            "wins_vs_live": r["score"]["totals"]["wins"] - live_score["totals"]["wins"],
        })
    doc = {
        "format": "scout_daily_calibration_result_v1",
        "at": now_iso(),
        "tuning_tape": {
            "file": meta["file"],
            "t0_iso": meta["t0_iso"],
            "last_bar_utc": meta["last_bar_utc"],
            "days": days,
            "minutes": meta["minutes"],
            "days_added": meta.get("days_added"),
            "start_days": days,
            "meaningful_start_days": MEANINGFUL_START_DAYS,
            "start_days_remaining": max(0, MEANINGFUL_START_DAYS - days),
            "enough_to_mean_something": days >= MEANINGFUL_START_DAYS,
        },
        "holdout_isolated": True,
        "scoring": {
            "starts": "every UTC day 0..days-1 on the tuning tape, each run to tape end",
            "tiers": list(TIERS),
            "entry": "immediate entry at signal minute close for the live filtered rule; live filter fields applied on the tape",
            "rank_rule": "most contest path wins across all tiers; then net USD from closed trades; then closed-trade win rate; then trade wins",
            "cost": "spread_table cost (default 0.08% when table is absent)",
        },
        "live_setting": live,
        "live_setting_sha256": live_sha,
        "live_score": live_score,
        "best": {"id": best["id"], "origin": best["origin"],
                 "is_live": best["is_live"], "setting": best["setting"],
                 "setting_sha256": best["setting_sha256"],
                 "score": best["score"], "beats_live": best_delta},
        "best_challenger": ({
            "id": best_ch["id"], "origin": best_ch["origin"],
            "setting": best_ch["setting"], "score": best_ch["score"],
            "beats_live": ch_delta,
        } if best_ch else None),
        "beat_live": best_delta,
        "candidate_count": len(scored),
        "top": top,
        "summary_line": summary,
        "note": ("Read-only on live state. Does not write racer_config.json or "
                 "proven_ranges. Uses the tuning tape only; the separate fresh "
                 "holdout tape is never read or written."),
        "elapsed_s": round(time.time() - started, 2),
    }
    write_json_atomic(RESULT, doc)
    state = read_json(STATE, {})
    today = datetime.now(timezone.utc).date().isoformat()
    state.update({
        "last_run_date": today,
        "last_run_at": doc["at"],
        "last_result_file": RESULT.name,
        "last_tuning_days": days,
        "last_tuning_days_added": meta.get("days_added"),
        "last_best_id": best["id"],
        "last_best_is_live": best["is_live"],
        "last_wins_delta": best_delta["wins_delta"],
        "last_net_usd_delta": best_delta["net_usd_delta"],
        "last_summary": summary,
        "elapsed_s": doc["elapsed_s"],
    })
    write_json_atomic(STATE, state)
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--interval", type=int, default=60)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    PIDFILE.write_text(str(os.getpid()) + "\n", encoding="utf-8")
    if not a.loop:
        doc = run_calibration(force=a.force)
        write_heartbeat({"last": doc["summary_line"], "days": doc["tuning_tape"]["days"]})
        print(doc["summary_line"], flush=True)
        return 0
    stop_evt = threading.Event()
    extra = {"last": None}
    wrote = False
    while not stop_evt.is_set():
        write_heartbeat(extra)
        today = datetime.now(timezone.utc).date().isoformat()
        state = read_json(STATE, {})
        if a.force or state.get("last_run_date") != today:
            extra["last"] = "calibration running"
            write_heartbeat(extra)
            hb_stop = threading.Event()
            hb_extra = {"last": "calibration running"}
            th = threading.Thread(target=_heartbeat_thread, args=(hb_stop, hb_extra), daemon=True)
            th.start()
            try:
                doc = run_calibration(force=a.force)
                print(f"{now_iso()} {doc['summary_line']}", flush=True)
                extra["last"] = doc["summary_line"]
                write_heartbeat({"last": doc["summary_line"], "days": doc["tuning_tape"]["days"]})
                wrote = True
            except Exception as exc:
                print(f"{now_iso()} daily_calibration error: {exc!r}", flush=True)
                extra["last"] = f"error: {exc!r}"
                write_heartbeat(extra)
            finally:
                hb_stop.set()
                th.join(timeout=1)
        time.sleep(max(10, int(a.interval)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
