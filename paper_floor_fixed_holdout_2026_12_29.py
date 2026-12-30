"""Floor-honest rerun of top 3 settings + live control, plus holdout and fresh bars.

Paper only. New files only. No live config read-modify-write. No pushes.
Old files are kept unchanged.

Floor fix: an open long trade is marked each bar with O/H/L/C of that bar.
Liquidation equity = balance + notional * (price/entry - 1 - fee_rt - spread).
If low reaches the floor-equity price level, the attempt ends on that bar.
Floor fill = min(open, floor_price) (gap down fills at open; never below open).
Stop fill = min(open, stop), goal = max(open, goal), stop/floor wins same-bar tie.
Entry fill = signal bar close. No future bars are used.
"""
from __future__ import annotations
import json, sys, time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np

import scout_paths

SB = scout_paths.sandbox_dir()
sys.path.insert(0, str(SB))
import paper_live_rule_fixed_2026_12_28 as fx

OUT_JSON = SB / "paper_floor_fixed_holdout_2026_12_29.json"
OUT_JOURNAL = SB / "paper_floor_fixed_holdout_2026_12_29_journal.jsonl"
HOLDOUT_NPZ = SB / "race_bars_holdout_2026_12_21.npz"
LIVE_CFG = scout_paths.live_file("racer_config.json")
MST = ZoneInfo("America/Denver")

COINS = fx.COINS
SPREAD = fx.SPREAD
FEE_RT = fx.FEE_RT
MINS = fx.MINS
MV = fx.MV
COOLDOWN_MIN = fx.COOLDOWN_MIN
RISK_VALUE = fx.RISK_VALUE
SPREAD_CAP_PCT = fx.SPREAD_CAP_PCT
T = fx.MINUTES
SPLIT = T // 2
LIVE_IDX = (fx.LIVE_START - fx.START) // 60

TIERS = json.load(open(LIVE_CFG, encoding="utf-8"))["tiers"]
TOP3 = [
    {"id": "s100_g5.0_st5.0_h240", "size_frac": 1.0, "goal": 0.050, "stop": 0.050, "hold": 240},
    {"id": "s100_g5.0_st2.6_h240", "size_frac": 1.0, "goal": 0.050, "stop": 0.026, "hold": 240},
    {"id": "s100_g4.0_st5.0_h240", "size_frac": 1.0, "goal": 0.040, "stop": 0.050, "hold": 240},
]
CONTROL = {"id": "live_control", "size_frac": 0.25, "goal": fx.GOAL, "stop": fx.STOP, "hold": fx.HOLD}
SETTINGS = TOP3 + [CONTROL]

def iso(ts): return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")

# ---------- signals from a tape ----------
def make_signals(bars, n):
    out = {}
    for c in COINS:
        C = bars[c]["C"].astype(np.float64)
        px = np.zeros(n, dtype=np.float64)
        last = np.nan
        V = bars[c]["V"]
        for i in range(n):
            if V[i] > 0 and C[i] > 0:
                last = C[i]
            px[i] = last if np.isfinite(last) else C[i]
        if fx.spread_pct(c) > SPREAD_CAP_PCT:
            out[c] = np.zeros(0, dtype=np.int32); continue
        cs = np.concatenate([[0.0], np.cumsum(C)])
        mask = np.zeros(n, dtype=bool)
        if n > 60:
            ii = np.arange(60, n)
            avg = (cs[61:n+1] - cs[1:n-59] - C[60:n] + px[60:n]) / 60.0
            denom = C[36:n-24]
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = px[60:n] / denom - 1.0
            ok = (C[60:n] > 0) & (denom > 0) & (px[60:n] > avg) & \
                 (px[60:n] < C[55:n-5]) & (ratio >= MV)
            mask[60:n] = ok
        out[c] = np.flatnonzero(mask).astype(np.int32)
    return out

def load_main():
    bars, closes, px = fx.load_all()
    sig = {}
    for c in COINS:
        C = closes[c]; pxv = px[c]; cs = np.concatenate([[0.0], np.cumsum(C)])
        mask = np.zeros(T, dtype=bool)
        if fx.spread_pct(c) <= SPREAD_CAP_PCT:
            avg = (cs[61:T+1] - cs[1:T-59] - C[60:T] + pxv[60:T]) / 60.0
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = pxv[60:T] / C[36:T-24] - 1.0
            mask[60:T] = (C[60:T] > 0) & (C[36:T-24] > 0) & \
                (pxv[60:T] > avg) & (pxv[60:T] < C[55:T-5]) & (ratio >= MV)
        sig[c] = np.flatnonzero(mask).astype(np.int32)
    return bars, px, sig

def load_holdout():
    z = np.load(HOLDOUT_NPZ)
    n = int(z["ADAUSD_C"].shape[0])
    bars = {c: {k: np.zeros(n, dtype=np.float32) for k in "OHLCV"} for c in COINS}
    for c in fx.COINS13:
        for k in "OHLCV":
            bars[c][k] = z[f"{c}_{k}"].astype(np.float32)
    sig = make_signals(bars, n)
    px = {}
    for c in COINS:
        C = bars[c]["C"].astype(np.float64); V = bars[c]["V"]
        p = np.zeros(n); last = np.nan
        for i in range(n):
            if V[i] > 0 and C[i] > 0: last = C[i]
            p[i] = last if np.isfinite(last) else C[i]
        px[c] = p
    return bars, px, sig, n

# ---------- floor-honest engine ----------
def simulate(sig_times, bars, px, start_i, end_i, *, start_bal=1000.0, target=1120.0,
             floor=970.0, goal=0.03022, stop=0.02671, hold=1127,
             size_frac=None, tier=None):
    """One slot. Floor is marked inside every open-trade bar.

    Sizing:
      fixed:   notional = min(size_frac*bal, risk_value*bal/stop)
      tier:    notional = min(tier.slot_usd, risk_value*bal/stop), capped by tier.size_frac if >0
    """
    bal = float(start_bal)
    attempt_start = start_i
    last_entry = {}
    passes_days = []
    floors = 0
    records = []
    trades = 0
    gross_pnl = fee_cost = spread_cost = net_pnl = 0.0
    worst = bal; peak = bal
    open_at_end = False
    exit_reasons = {}
    floor_triggered_intrabar = 0
    cur = start_i

    while cur < end_i:
        best_t = end_i + 1; best_c = None
        for c in COINS:
            times = sig_times.get(c, ())
            if len(times) == 0: continue
            lo = cur
            le = last_entry.get(c)
            if le is not None: lo = max(lo, le + COOLDOWN_MIN)
            pos = int(np.searchsorted(times, lo, side="left"))
            if pos < len(times):
                tt = int(times[pos])
                if tt < best_t:
                    best_t = tt; best_c = c
        if best_c is None or best_t >= end_i:
            break
        c = best_c; t = best_t
        last_entry[c] = t
        px0 = float(px[c][t])
        if not np.isfinite(px0) or px0 <= 0:
            cur = t + 1; continue
        if size_frac is not None:
            notional = min(float(size_frac) * max(0.0, bal), RISK_VALUE * max(0.0, bal) / float(stop))
        else:
            tc = tier
            notional = min(float(tc["slot_usd"]), RISK_VALUE * max(0.0, bal) / float(stop))
            sf = float(tc.get("size_frac") or 0.0)
            if sf > 0:
                notional = min(notional, max(0.0, bal) * sf)
        if notional < 1e-9:
            cur = t + 1; continue
        cost = FEE_RT + SPREAD[c]
        stop_lv = px0 * (1.0 - stop)
        goal_lv = px0 * (1.0 + goal)
        # Liquidation equity if closed at price p: bal + N*((p/px0)-1-cost).
        # Floor-equity price where that equals floor.
        floor_lv = px0 * (1.0 + (floor - bal) / notional + cost)
        if floor_lv >= px0:
            # Entry itself would put liquidation equity at/below floor: close at entry.
            ex = px0; ex_j = t; reason = "floor"
        else:
            ex = None; ex_j = t; reason = None
            last_j = min(t + hold, end_i - 1)
            for j in range(t + 1, last_j + 1):
                o = float(bars[c]["O"][j]); h = float(bars[c]["H"][j])
                l = float(bars[c]["L"][j]); cl = float(bars[c]["C"][j])
                if floor_lv > stop_lv:
                    risk_lv = floor_lv; risk_reason = "floor"
                else:
                    risk_lv = stop_lv; risk_reason = "stop"
                if l <= risk_lv:
                    ex = min(o, risk_lv); ex_j = j; reason = risk_reason
                    break
                if h >= goal_lv:
                    ex = max(o, goal_lv); ex_j = j; reason = "goal"
                    break
                if j >= t + hold:
                    ex = cl; ex_j = j; reason = "hold"
                    break
            if ex is None:
                open_at_end = True
                break
        gross = float(ex) / px0 - 1.0
        fee = notional * FEE_RT
        spr = notional * SPREAD[c]
        pnl = notional * (gross - FEE_RT - SPREAD[c])
        bal += pnl
        worst = min(worst, bal); peak = max(peak, bal)
        trades += 1
        gross_pnl += notional * gross
        fee_cost += fee
        spread_cost += spr
        net_pnl += pnl
        exit_reasons[reason] = exit_reasons.get(reason, 0) + 1
        if reason == "floor":
            floor_triggered_intrabar += 1
        kind = None
        if bal >= target:
            kind = "pass"
        elif bal <= floor:
            kind = "floor"
        elif reason == "floor":
            kind = "floor"
        if kind is not None:
            days = (ex_j - attempt_start) / 1440.0
            records.append({"attempt": len(records) + 1, "result": kind, "days": round(days, 4),
                            "end_ts": fx.START + ex_j * 60,
                            "balance": round(bal, 4)})
            if kind == "pass": passes_days.append(days)
            else: floors += 1
            bal = float(start_bal); attempt_start = ex_j
        cur = ex_j
    still = {"attempt": len(records) + 1, "result": "still_open_at_end",
             "days_open": round(max(0.0, (end_i - 1 - attempt_start) / 1440.0), 4),
             "balance": round(bal, 4), "open_position": bool(open_at_end)}
    all_attempts = records + [still]
    n = len(all_attempts)
    passes = len(passes_days)
    med = float(np.median(passes_days)) if passes_days else None
    return {
        "attempts": n, "completed_attempts": len(records), "passes": passes,
        "floor_hits": floors, "still_open_at_end": 1,
        "pass_rate": round(passes / n, 4) if n else None,
        "median_days_to_pass": round(med, 4) if med is not None else None,
        "best_days_to_pass": round(min(passes_days), 4) if passes_days else None,
        "trades": trades, "gross_pnl_usd": round(gross_pnl, 4),
        "fee_cost_usd": round(fee_cost, 4), "spread_cost_usd": round(spread_cost, 4),
        "net_pnl_usd": round(net_pnl, 4), "final_balance": round(bal, 4),
        "worst_balance": round(worst, 4), "peak_balance": round(peak, 4),
        "open_at_end": bool(open_at_end), "thin": bool(n < 10),
        "exit_reasons": exit_reasons, "floor_triggered_intrabar": floor_triggered_intrabar,
    }

def run_setting(setting, sig, bars, px, start_i, end_i, *, tier_name="1k", use_tier_size=False):
    tc = TIERS[tier_name]
    if use_tier_size:
        return simulate(sig, bars, px, start_i, end_i,
                        start_bal=float(tc["start"]), target=float(tc["target"]),
                        floor=float(tc["floor"]), goal=setting["goal"], stop=setting["stop"],
                        hold=setting["hold"], tier=tc)
    return simulate(sig, bars, px, start_i, end_i,
                    start_bal=float(tc["start"]), target=float(tc["target"]),
                    floor=float(tc["floor"]), goal=setting["goal"], stop=setting["stop"],
                    hold=setting["hold"], size_frac=setting["size_frac"])

def main():
    t0 = time.time()
    bars, px, sig = load_main()
    print("main tape loaded", round(time.time() - t0, 1), "s", flush=True)
    hbars, hpx, hsig, HN = load_holdout()
    print("holdout loaded minutes", HN, "t0", iso(1797811200),
          "end", iso(1797811200 + (HN - 1) * 60), flush=True)

    windows = {
        "tune": (sig, bars, px, 0, SPLIT),
        "unseen": (sig, bars, px, SPLIT, T),
        "holdout_frozen_13coins": (hsig, hbars, hpx, 0, HN),
        "fresh_dec21_29_54pairs": (sig, bars, px, LIVE_IDX, T),
    }
    out = {"format": "paper_floor_fixed_holdout_v1",
           "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "paper_only": True, "live_changed": False, "restarted": False,
           "alert_policy": {"sent": False, "phone_push": False, "journal_only": True},
           "floor_fix": {
               "floor_rule": "mark open trade on each bar low; end attempt when liquidation equity <= floor",
               "equity_formula": "balance + notional*(price/entry - 1 - fee_rt - spread)",
               "floor_fill": "min(bar_open, floor_equity_price); gap fills at open, never below open",
               "stop_fill": "min(bar_open, stop); goal fill=max(bar_open, goal)",
               "tie_rule": "stop/floor wins over goal on same bar",
               "entry_fill": "signal bar close; no future bars",
               "old_harness_flaw": "old run_engine checked bal<=FLOOR only after close, booking full stop first",
           },
           "windows": {
               "tune": {"start_utc": iso(fx.START), "end_utc": iso(fx.START + SPLIT * 60), "minutes": SPLIT},
               "unseen": {"start_utc": iso(fx.START + SPLIT * 60), "end_utc": iso(fx.END_TS), "minutes": T - SPLIT},
               "holdout_frozen_13coins": {"file": HOLDOUT_NPZ.name, "start_utc": iso(1797811200),
                                          "end_utc": iso(1797811200 + (HN - 1) * 60), "minutes": HN,
                                          "coin_count": 13, "scored_before": False,
                                          "note": "only 13 contest coins are in frozen holdout npz; other 41 empty"},
               "fresh_dec21_29_54pairs": {"source": "kraken_scout/ohlcv_cache.db via fixed main tape",
                                          "start_utc": iso(fx.LIVE_START), "end_utc": iso(fx.END_TS),
                                          "minutes": T - LIVE_IDX, "coin_count": 54,
                                          "note": "last 8 days were already inside previous unseen half; this is a separate fresh-start 8-day window"},
           },
           "settings": {}, "holds_on_both": [], "tiers": {}}
    journal_rows = []
    for st in SETTINGS:
        out["settings"][st["id"]] = {"params": st, "results": {}}
        for wname, (wsig, wbars, wpx, a, b) in windows.items():
            r = run_setting(st, wsig, wbars, wpx, a, b)
            out["settings"][st["id"]]["results"][wname] = r
            print(st["id"], wname, f"P {r['passes']}/{r['attempts']} = {r['pass_rate']}",
                  "med", r["median_days_to_pass"], "fl", r["floor_hits"], "tr", r["trades"],
                  "intra_floor", r["floor_triggered_intrabar"], "fee", r["fee_cost_usd"],
                  "net", r["net_pnl_usd"], "thin", r["thin"], flush=True)
            journal_rows.append({"event": "floor_fixed_result", "paper": True,
                                 "sent": False, "phone_push": False,
                                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                 "setting": st["id"], "window": wname, **r})

    # Holds criterion, stated before tiers: on BOTH holdout and fresh,
    # pass_rate > control pass_rate AND net_pnl_usd > control net_pnl_usd.
    ctl = out["settings"]["live_control"]["results"]
    for st in TOP3:
        rr = out["settings"][st["id"]]["results"]
        hold = True
        for w in ("holdout_frozen_13coins", "fresh_dec21_29_54pairs"):
            a = rr[w]; c = ctl[w]
            ar = a["pass_rate"] if a["pass_rate"] is not None else -1
            cr = c["pass_rate"] if c["pass_rate"] is not None else -1
            if not (ar > cr and a["net_pnl_usd"] > c["net_pnl_usd"]):
                hold = False
        if hold:
            out["holds_on_both"].append(st["id"])
    print("HOLDS_ON_BOTH", out["holds_on_both"], flush=True)

    # Step 3: tiers only for settings that hold on both holdout and fresh.
    for sid in out["holds_on_both"]:
        st = next(s for s in TOP3 if s["id"] == sid)
        out["tiers"][sid] = {}
        for tn in ("10k", "25k", "100k"):
            r = run_setting(st, sig, bars, px, 0, T, tier_name=tn, use_tier_size=True)
            out["tiers"][sid][tn] = r
            print("TIER", sid, tn, f"P {r['passes']}/{r['attempts']} = {r['pass_rate']}",
                  "med", r["median_days_to_pass"], "fl", r["floor_hits"], "tr", r["trades"],
                  "fee", r["fee_cost_usd"], "net", r["net_pnl_usd"], "thin", r["thin"], flush=True)
    with open(OUT_JOURNAL, "w", encoding="utf-8") as jf:
        for row in journal_rows:
            jf.write(json.dumps(row, separators=(",", ":")) + "\n")
        jf.write(json.dumps({"event": "summary", "paper": True, "sent": False,
                             "phone_push": False, "holds_on_both": out["holds_on_both"],
                             "at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                            separators=(",", ":")) + "\n")
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print("wrote", OUT_JSON, OUT_JOURNAL, "elapsed", round(time.time() - t0, 1), "s", flush=True)

if __name__ == "__main__":
    main()
