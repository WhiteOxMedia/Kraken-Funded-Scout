"""Leave-one-out ablation of 7 live guards (2026-12-27). PAPER ONLY.

Built on sandbox/replay_funded_tuned_policy_ab_2026_12_25.py: same 1m tape,
same chronological starts (67 and 134), same Policy A funded paychecks,
same 0.97*P floor, 12% gross / 9.6% net paycheck, entry fees, depth cap.
No live file or live state is read or written. No live setting is changed.

Paths:
  * scanner: each tier's tuned contest rule -> tier's tuned funded rule
    (stage tune JSON, Policy A). Rules 1,2,4,5,6,7 act here.
  * racer: the live racer active setting (thrust 24m +2.601%, 1h above,
    5m down, spread <=2.5%, goal +3.022%, stop -2.671%, hold 1127m,
    all hours) on the same tape/starts/tiers. Rule 3 acts here.

Run: python sandbox/ablation_7_guards_20261227.py
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
for p in (str(ROOT), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

_c54_name = "contest_54_per_tier_2026_12_25"
if _c54_name not in sys.modules and not (ROOT / (_c54_name + ".py")).exists():
    _sp = _ilu.spec_from_file_location(_c54_name, ROOT / "CONTEST_54_PER_TIER_2026_12_25.py")
    _m = _ilu.module_from_spec(_sp)
    sys.modules[_c54_name] = _m
    _sp.loader.exec_module(_m)

import contest_ladder_search_2026_12_25 as cls
import contest_funded_stage_tune_2026_12_25 as st
import contest_54_per_tier_2026_12_25 as c54
import funded_score as fs

COST_RT = st.COST_RT
EPS = st.EPS
PAYCHECK_FRAC = st.PAYCHECK_FRAC
PAYCHECK_NET_FRAC = 0.096
WIN_FRAC = st.WIN_FRAC
FLOOR = st.FLOOR
CONTEST_GOAL = st.CONTEST_GOAL
WEEKLY_GOAL_PCT = 12.0
WEEKLY_DAYS = 7.0
DENVER = ZoneInfo("America/Denver")
OUT_JSON = ROOT / "ablation_7_guards_20261227.json"
STAGE_JSON = ROOT / "contest_funded_stage_tune_2026_12_25.json"
TIERS = ("t1k", "t10k", "t25k")
ALL_TIERS = ("t1k", "t10k", "t25k", "t100k")
RACER = {
    "threshold": 0.02601, "avg_1h": "above", "trend_5m": "down",
    "spread_cap_pct": 2.5, "goal": 0.03022, "stop": 0.02671,
    "hold_min": 1127,
}


def _pick_best_per_tier(doc):
    out = {}
    for rec in doc.get("tiers", []):
        tk = rec.get("tier")
        if tk in ALL_TIERS and tk not in out:
            out[tk] = (rec, rec["best"])
    missing = [t for t in ALL_TIERS if t not in out]
    if missing:
        raise RuntimeError(f"stage tune JSON missing tiers: {missing}")
    return out


def _denver_hours(ctx, t_min):
    N = int(ctx["N"])
    t0 = int(ctx["_man"]["t_end"]) - (N - 1) * 60
    out = np.empty(len(t_min), dtype=np.int16)
    for k, tm in enumerate(t_min):
        out[k] = datetime.fromtimestamp(t0 + int(tm) * 60, tz=DENVER).hour
    return out


def _events_scanner(tab, setting, ctx):
    return st.base_events(tab, setting, ctx)


def _events_racer(tab, ctx):
    mask = tab["score"] >= np.float32(RACER["threshold"])
    if RACER["avg_1h"] == "above":
        mask = mask & (tab["f60"] > 0)
    if RACER["trend_5m"] == "down":
        mask = mask & (tab["f5"] < 0)
    sp = ctx["spread_arr"]
    mask = mask & (np.where(np.isfinite(sp), sp, 1e9)[tab["coin"]] <= RACER["spread_cap_pct"])
    idx = np.flatnonzero(mask)
    return {
        "t": np.asarray(tab["t"][idx], dtype=np.int64),
        "coin": np.asarray(tab["coin"][idx], dtype=np.int64),
        "px": np.asarray(tab["px"][idx], dtype=np.float64),
        "score": np.asarray(tab["score"][idx], dtype=np.float64),
        "hour": np.asarray(tab["hour"][idx], dtype=np.int16),
    }


def eval_exit_ab(ctx, ci, t, entry_px, goal, stop, hold, wait_min=0, delay_stop=False):
    """Honest 1m exit with an optional post-buy exit-check wait."""
    N = int(ctx["N"])
    t = int(t)
    wait_min = int(wait_min)
    end = min(max(t + int(hold), t + wait_min), N - 1)
    if t + 1 > end:
        return None
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    inf = 1e18
    st_start = t + 1 + (wait_min if delay_stop else 0)
    go_start = t + 1 + wait_min
    sj = -1
    if st_start <= end:
        sj = c54.first_hit(ctx["tmin"][ci], ctx["tmax"][ci], ctx["size"],
                           st_start, end + 1, stop_px, inf)
    gj = -1
    if go_start <= end:
        gj = c54.first_hit(ctx["tmin"][ci], ctx["tmax"][ci], ctx["size"],
                           go_start, end + 1, -inf, goal_px)
    if sj >= 0 and (gj < 0 or sj <= gj):
        op = float(ctx["O"][ci, sj])
        return int(sj), min(op, stop_px), "stop"
    if gj >= 0:
        op = float(ctx["O"][ci, gj])
        return int(gj), max(op, goal_px), "goal"
    return int(end), float(ctx["Cf"][ci, end]), "time"


def _push_fill(ctx, c, pick_t, pick_px, push_pct, expiry_h):
    """Return (entry_t, entry_px) when the push fills, else None."""
    N = int(ctx["N"])
    if push_pct <= 0:
        return int(pick_t), float(pick_px)
    target = float(pick_px) * (1.0 + float(push_pct) / 100.0)
    start = int(pick_t) + 1
    if expiry_h is None:
        lim = N - 1
    else:
        lim = min(N - 1, int(pick_t) + int(round(float(expiry_h) * 60)))
    if start > lim:
        return None
    seg = ctx["H"][c, start:lim + 1]
    hits = np.flatnonzero(seg >= target)
    if len(hits) == 0:
        return None
    m = start + int(hits[0])
    op = float(ctx["O"][c, m])
    return int(m), float(max(op, target))


def generate_trades(ctx, ev, cfg, switches, path):
    """One-position-at-a-time replay with the selected switches."""
    t = ev["t"]; coins = ev["coin"]; px = ev["px"]; score = ev["score"]; hour = ev["hour"]
    hs = int(cfg.get("hour_start", 0) or 0)
    hl = int(cfg.get("hour_len", 24) if cfg.get("hour_len") is not None else 24)
    if hl < 24:
        m = ((hour.astype(np.int16) - hs) % 24) < hl
        t = t[m]; coins = coins[m]; px = px[m]; score = score[m]; hour = hour[m]
    if path == "scanner":
        overnight = switches.get("overnight", "20-24")
        if overnight != "off":
            cut = 22 if overnight == "22-24" else 20
            loc = _denver_hours(ctx, t)
            keep = loc < cut
            t = t[keep]; coins = coins[keep]; px = px[keep]; score = score[keep]
    n = len(t)
    if n == 0:
        return [], 0
    cd = int(cfg.get("cooldown_min") or 0)
    if path == "racer":
        cd = int(switches.get("cooldown_min", cd))
    push_pct = float(switches.get("push_pct", 0.0) or 0.0)
    expiry_h = switches.get("expiry_h", None)
    goal = float(cfg["goal"]); stop = float(cfg["stop"]); hold = int(cfg["hold_min"])
    wait_min = int(switches.get("exit_wait", 0) or 0)
    delay_stop = bool(switches.get("exit_stop_delayed", False))
    Lv = ctx["Lv"]
    last_buy = {}
    trades = []
    unfilled = 0
    i = 0
    while i < n:
        ti = int(t[i])
        j = i + 1
        while j < n and int(t[j]) == ti:
            j += 1
        best_k = -1; best_sc = -1e18; best_rank = 999
        for k in range(i, j):
            c = int(coins[k])
            if cd > 0 and ti - last_buy.get(c, -10**9) < cd:
                continue
            sc = float(score[k])
            if sc > best_sc or (sc == best_sc and c < best_rank):
                best_k = k; best_sc = sc; best_rank = c
        if best_k < 0:
            i = j
            continue
        c = int(coins[best_k])
        pick_px = float(px[best_k])
        if not np.isfinite(pick_px) or pick_px <= 0:
            i = j
            continue
        fill = _push_fill(ctx, c, ti, pick_px, push_pct, expiry_h)
        if fill is None:
            unfilled += 1
            i = j
            continue
        entry_t, entry_px = fill
        out = eval_exit_ab(ctx, c, entry_t, entry_px, goal, stop, hold,
                           wait_min=wait_min, delay_stop=delay_stop)
        if out is None:
            i = j
            continue
        exit_t, exit_px, reason = out
        gross = exit_px / entry_px - 1.0
        net = gross - COST_RT
        if reason == "stop":
            worst_g = gross
        else:
            seg = Lv[c, entry_t + 1:exit_t + 1]
            lo_min = float(seg.min()) if len(seg) else exit_px
            if not np.isfinite(lo_min):
                lo_min = exit_px
            worst_g = min(gross, lo_min / entry_px - 1.0)
        worst_frac = min(0.0, worst_g - COST_RT)
        trades.append((int(entry_t), int(exit_t), int(c), float(net), float(worst_frac)))
        last_buy[c] = int(entry_t)
        i = j
        while i < n and int(t[i]) <= exit_t:
            i += 1
    return trades, unfilled


class GState:
    """One account's survival-guard state during one chronological start."""
    def __init__(self, gcfg, P):
        self.c = dict(gcfg or {})
        self.mode = self.c.get("mode", "off")
        self.P = float(P)
        self.peak = float(P)
        self.streak = 0
        self.paused_until = None
        self.recovery_target = None
        self.probe = False
        self.weakened = False
        self.paused_min = 0.0
        self.blocked = 0
        self.trips = 0

    def _clear_pause(self):
        self.paused_until = None
        self.recovery_target = None
        self.probe = True

    def entry_mult(self, ts, balance):
        if self.mode == "off":
            return 1.0
        if self.mode == "size_down":
            return 0.5 if self.weakened else 1.0
        if self.paused_until is not None:
            if ts >= self.paused_until:
                self._clear_pause()
            elif self.c.get("clear_rec") and self.recovery_target is not None \
                    and balance >= self.recovery_target - EPS:
                self._clear_pause()
            else:
                if self.mode == "blocking":
                    self.blocked += 1
                    return None
                return 0.10
        if self.probe:
            return 0.5
        return 1.0

    def add_pause(self, ts):
        hrs = float(self.c.get("pause_h", 4.0))
        if self.c.get("size_down"):
            self.weakened = True
            return
        self.paused_until = ts + hrs * 60.0
        self.recovery_target = self.peak
        self.paused_min += hrs * 60.0
        self.trips += 1

    def close(self, pnl, balance, ts):
        if self.mode == "off":
            return
        self.peak = max(self.peak, balance)
        if pnl > 0:
            self.streak = 0
            self.probe = False
            self.weakened = False
            return
        self.streak += 1
        active_pause = self.paused_until is not None and ts < self.paused_until
        if active_pause or self.weakened:
            return
        dd_pct = (self.peak - balance) / self.P * 100.0 if self.P else 0.0
        if dd_pct >= float(self.c.get("dd", 0.9)) - 1e-9 or self.streak >= 4:
            self.add_pause(ts)


def _worth_mult(notional, goal, P, eff_floor):
    """Live weakened-size resize, capped at 1.0x base (WEAKENED_MAX_FRAC)."""
    if not eff_floor or eff_floor <= 0 or notional <= 0:
        return 1.0
    pace = float(P) * WEEKLY_GOAL_PCT / 100.0 / WEEKLY_DAYS
    bar = pace * float(eff_floor)
    if float(notional) * float(goal) >= bar - EPS:
        return 1.0
    want = bar / float(goal)
    size = min(float(notional), max(0.10 * float(notional), min(float(notional), want)))
    return size / float(notional)


def run_start(trades_c, trades_f, sm, P, slice_frac, depth, guard_cfg,
              worth_eff, goal_c, goal_f):
    floor = P * FLOOR
    target = P * (1.0 + CONTEST_GOAL)
    gc = GState(guard_cfg, P)
    bal = float(P)
    peak = float(P)
    max_dd = 0.0
    trades_exec = 0
    passed = False
    pass_t = None
    for (et, xt, ci, net, worst) in trades_c:
        if et < sm:
            continue
        mult0 = gc.entry_mult(et, bal)
        if mult0 is None:
            continue
        notion = min(float(P), float(depth[ci]))
        mult = mult0 * _worth_mult(notion, goal_c, P, worth_eff)
        if bal + notion * worst * mult <= floor + EPS:
            break
        nb = bal + notion * net * mult
        if nb <= floor + EPS:
            break
        bal = nb
        peak = max(peak, bal)
        max_dd = max(max_dd, (peak - bal) / P * 100.0)
        trades_exec += 1
        gc.close(notion * net * mult, bal, xt)
        if bal >= target - EPS:
            passed = True
            pass_t = int(xt)
            break
    if not passed:
        return {"passed": False, "funded": False, "paychecks": 0, "wins": 0,
                "floor_end": False, "max_dd": max_dd,
                "paused_hours": gc.paused_min / 60.0, "blocked": gc.blocked,
                "trades": trades_exec, "first_pay_m": None, "buffer": None,
                "trips": gc.trips}
    fg = GState(guard_cfg, P)
    fbal = float(P)
    fpeak = float(P)
    baseline = float(P)
    target_f = baseline + P * WIN_FRAC
    wins = 0; paychecks = 0; fail_f = False
    min_buf = None; first_pay = None
    for (et, xt, ci, net, worst) in trades_f:
        if et < pass_t:
            continue
        mult0 = fg.entry_mult(et, fbal)
        if mult0 is None:
            continue
        notion = min(float(slice_frac) * float(P), float(depth[ci]))
        mult = mult0 * _worth_mult(notion, goal_f, P, worth_eff)
        if fbal + notion * worst * mult <= floor + EPS:
            fail_f = True
            break
        nb = fbal + notion * net * mult
        if nb <= floor + EPS:
            fail_f = True
            break
        fbal = nb
        fpeak = max(fpeak, fbal)
        max_dd = max(max_dd, (fpeak - fbal) / P * 100.0)
        trades_exec += 1
        fg.close(notion * net * mult, fbal, xt)
        while fbal >= target_f - EPS:
            wins += 1
            fbal -= P * PAYCHECK_FRAC
            paychecks += 1
            if first_pay is None:
                first_pay = int(xt)
            baseline = fbal
            target_f = baseline + P * WIN_FRAC
            buf = 100.0 * (fbal - floor) / P
            min_buf = buf if min_buf is None else min(min_buf, buf)
            fg.peak = fbal
            fg.paused_until = None; fg.recovery_target = None; fg.weakened = False
    return {"passed": True, "funded": True, "paychecks": paychecks, "wins": wins,
            "floor_end": fail_f, "max_dd": max_dd,
            "paused_hours": gc.paused_min / 60.0 + fg.paused_min / 60.0,
            "blocked": gc.blocked + fg.blocked, "trades": trades_exec,
            "first_pay_m": first_pay, "buffer": min_buf, "trips": gc.trips + fg.trips}


def aggregate(rows, starts_n, P, unfilled, tape_trades, rule=None, variant=None):
    passes = sum(1 for r in rows if r["passed"])
    funded = sum(1 for r in rows if r["funded"])
    paychecks = sum(r["paychecks"] for r in rows)
    wins_total = sum(r["wins"] for r in rows)
    floor_ended = sum(1 for r in rows if r["floor_end"])
    streak_ge2 = sum(1 for r in rows if r["wins"] >= 2)
    longest = max((r["wins"] for r in rows), default=0)
    streak_pairs = sum(max(0, r["wins"] - 1) for r in rows)
    valley = [r["buffer"] for r in rows if r["buffer"] is not None]
    buffers = min(valley) if valley else 0.0
    fees = fs.entry_fee_usd(P) * starts_n
    dollars = paychecks * PAYCHECK_NET_FRAC * float(P)
    net = fs.net_after_entry_fees(dollars, fees, 1.0)
    days = []
    for r in rows:
        if r["first_pay_m"] is not None:
            days.append((r["first_pay_m"] - r["sm"]) / 1440.0)
    med_days = round(float(np.median(days)), 2) if days else None
    out = {
        "variant": variant, "rule": rule, "starts": starts_n,
        "contest_passes": passes,
        "contest_pass_rate_pct": round(100.0 * passes / starts_n, 2) if starts_n else 0.0,
        "funded_accounts": funded, "paychecks": paychecks,
        "funded_wins_total": wins_total,
        "lifetime_net_paychecks_usd": net,
        "dollars_paid_net": round(dollars, 2),
        "entry_fees_usd": round(fees, 2),
        "accounts_streak_ge2": streak_ge2, "streak_pairs": streak_pairs,
        "longest_streak": longest, "floor_ended": floor_ended,
        "floor_ended_pct_of_funded": round(100.0 * floor_ended / funded, 2) if funded else 0.0,
        "floor_survival_rate": round(1.0 - floor_ended / funded, 6) if funded else 0.0,
        "post_payout_buffer_pct_principal": round(buffers, 4),
        "max_drawdown_pct": round(max((r["max_dd"] for r in rows), default=0.0), 3),
        "trades_per_start": round(float(np.mean([r["trades"] for r in rows])), 1) if rows else 0.0,
        "tape_trades": int(tape_trades), "unfilled_picks": int(unfilled),
        "paused_hours_per_start": round(float(np.mean([r["paused_hours"] for r in rows])), 3) if rows else 0.0,
        "blocked_entries_per_start": round(float(np.mean([r["blocked"] for r in rows])), 2) if rows else 0.0,
        "median_days_to_first_paycheck": med_days,
        "contest_pass_eligible": passes > 0,
    }
    out["funded_score_key"] = list(fs.score_key(out))
    out["funded_rank_key"] = list(fs.sort_key(out))
    return out


def configure_variants():
    guard_base = {"mode": "advisory", "dd": 0.9, "pause_h": 4.0, "clear_rec": False}
    sc_base = {"overnight": "20-24", "push_pct": 0.25, "expiry_h": 6.0,
               "worth": 0.25, "exit_wait": 0, "exit_stop_delayed": False,
               "guard": dict(guard_base)}
    sc = [("baseline_live", "baseline", "all as live", {})]
    def g(mode, dd=0.9, pause=4.0, clear=False, label=""):
        return ("guard_" + label, "1_guard", label,
                {"guard": {"mode": mode, "dd": dd, "pause_h": pause, "clear_rec": clear}})
    sc += [g("off", label="off_guard"),
           g("blocking", label="current_blocking"),
           g("advisory", dd=1.5, label="advisory_trip1.5"),
           g("blocking", dd=1.5, label="blocking_trip1.5"),
           g("advisory", dd=2.0, label="advisory_trip2.0"),
           g("blocking", dd=2.0, label="blocking_trip2.0"),
           g("advisory", dd=3.0, label="advisory_trip3.0"),
           g("blocking", dd=3.0, label="blocking_trip3.0"),
           g("advisory", pause=1.0, label="advisory_pause1h"),
           g("blocking", pause=1.0, label="blocking_pause1h"),
           g("advisory", pause=2.0, label="advisory_pause2h"),
           g("blocking", pause=2.0, label="blocking_pause2h"),
           g("advisory", clear=True, label="advisory_clear_recovery"),
           g("blocking", clear=True, label="blocking_clear_recovery"),
           g("size_down", label="size_down_0.5x")]
    for oname, lbl in (("off", "off"), ("22-24", "22-24")):
        sc.append((f"overnight_{lbl}", "2_overnight", f"overnight {lbl}",
                   {"overnight": oname}))
    for pv in (0.0, 0.10, 0.50):
        sc.append((f"push_{pv:g}", "4_push", f"push +{pv:g}%", {"push_pct": pv}))
    for wv, dly, lbl in ((15, False, "wait15_stops_live"),
                         (30, False, "wait30_stops_live"),
                         (15, True, "wait15_trailing_delayed"),
                         (30, True, "wait30_trailing_delayed_bridge_current")):
        sc.append((f"exitwait_{lbl}", "5_exit_wait", lbl,
                   {"exit_wait": wv, "exit_stop_delayed": dly}))
    for wf in (0.0, 0.10, 0.40):
        sc.append((f"worth_{wf:g}", "6_worth_floor", f"worth floor base {wf:g}",
                   {"worth": wf}))
    for ex, lbl in ((1.0, "1h"), (3.0, "3h"), (12.0, "12h"), (None, "none")):
        sc.append((f"expiry_{lbl}", "7_expiry", f"unfilled expiry {lbl}",
                   {"expiry_h": ex}))
    racer_base = {"overnight": "off", "push_pct": 0.0, "expiry_h": None,
                  "worth": 0.0, "exit_wait": 0, "exit_stop_delayed": False,
                  "cooldown_min": 14, "guard": {"mode": "off"}}
    racer = [("baseline_live", "baseline", "all as live (cooldown 14)", {})]
    for cdv in (0, 30, 60):
        racer.append((f"cooldown_{cdv}", "3_cooldown", f"cooldown {cdv} min",
                      {"cooldown_min": cdv}))
    return sc_base, sc, racer_base, racer


def merge_switches(base, patch):
    out = json.loads(json.dumps(base))
    for k, v in patch.items():
        if k == "guard" and isinstance(v, dict):
            out["guard"].update(v)
        else:
            out[k] = v
    return out


def combine_parts(parts, starts_n, rule=None, variant=None):
    passes = sum(p["contest_passes"] for p in parts)
    funded = sum(p["funded_accounts"] for p in parts)
    paychecks = sum(p["paychecks"] for p in parts)
    wins = sum(p["funded_wins_total"] for p in parts)
    floor_ended = sum(p["floor_ended"] for p in parts)
    streak = sum(p["accounts_streak_ge2"] for p in parts)
    spairs = sum(p["streak_pairs"] for p in parts)
    longest = max((p["longest_streak"] for p in parts), default=0)
    fees = sum(p["entry_fees_usd"] for p in parts)
    dollars = sum(p["dollars_paid_net"] for p in parts)
    net = round(dollars - fees, 2)
    bufs = [p["post_payout_buffer_pct_principal"] for p in parts if p["paychecks"] > 0]
    buffer = min(bufs) if bufs else 0.0
    meds = [p["median_days_to_first_paycheck"] for p in parts
            if p["median_days_to_first_paycheck"] is not None]
    med = round(float(np.median(meds)), 2) if meds else None
    out = {
        "variant": variant, "rule": rule, "starts": starts_n * len(parts),
        "starts_per_tier": starts_n, "contest_passes": passes,
        "contest_pass_rate_pct": round(100.0 * passes / (starts_n * len(parts)), 2)
        if starts_n else 0.0,
        "funded_accounts": funded, "paychecks": paychecks,
        "funded_wins_total": wins,
        "lifetime_net_paychecks_usd": net,
        "dollars_paid_net": round(dollars, 2), "entry_fees_usd": round(fees, 2),
        "accounts_streak_ge2": streak, "streak_pairs": spairs,
        "longest_streak": longest, "floor_ended": floor_ended,
        "floor_ended_pct_of_funded": round(100.0 * floor_ended / funded, 2) if funded else 0.0,
        "floor_survival_rate": round(1.0 - floor_ended / funded, 6) if funded else 0.0,
        "post_payout_buffer_pct_principal": round(buffer, 4),
        "max_drawdown_pct": round(max((p["max_drawdown_pct"] for p in parts), default=0.0), 3),
        "trades_per_start": round(float(np.mean([p["trades_per_start"] for p in parts])), 1),
        "tape_trades": sum(p["tape_trades"] for p in parts),
        "unfilled_picks": sum(p["unfilled_picks"] for p in parts),
        "paused_hours_per_start": round(float(np.mean([p["paused_hours_per_start"] for p in parts])), 3),
        "blocked_entries_per_start": round(float(np.mean([p["blocked_entries_per_start"] for p in parts])), 2),
        "median_days_to_first_paycheck": med,
        "contest_pass_eligible": passes > 0,
    }
    out["funded_score_key"] = list(fs.score_key(out))
    out["funded_rank_key"] = list(fs.sort_key(out))
    return out


HALF_KEYS = ("contest_passes", "starts", "lifetime_net_paychecks_usd", "paychecks",
             "accounts_streak_ge2", "floor_ended", "floor_ended_pct_of_funded",
             "floor_survival_rate", "post_payout_buffer_pct_principal",
             "max_drawdown_pct", "trades_per_start", "unfilled_picks",
             "paused_hours_per_start", "blocked_entries_per_start")


def combine_half(parts, hname):
    passes = sum(p[hname]["contest_passes"] for p in parts)
    starts = sum(p[hname]["starts"] for p in parts)
    funded = passes  # every pass starts one funded account in this replay
    fe = sum(p[hname]["floor_ended"] for p in parts)
    net = round(sum(p[hname]["lifetime_net_paychecks_usd"] for p in parts), 2)
    pc = sum(p[hname]["paychecks"] for p in parts)
    streak = sum(p[hname]["accounts_streak_ge2"] for p in parts)
    surv = round(1.0 - fe / funded, 6) if funded else 0.0
    _hb = [p[hname]["post_payout_buffer_pct_principal"] for p in parts
           if p[hname]["paychecks"] > 0]
    buf = min(_hb) if _hb else 0.0
    out = {
        "contest_passes": passes, "starts": starts,
        "contest_pass_rate_pct": round(100.0 * passes / starts, 2) if starts else 0.0,
        "funded_accounts": funded,
        "lifetime_net_paychecks_usd": net, "paychecks": pc,
        "accounts_streak_ge2": streak, "floor_ended": fe,
        "floor_ended_pct_of_funded": round(100.0 * fe / funded, 2) if funded else 0.0,
        "floor_survival_rate": surv,
        "post_payout_buffer_pct_principal": buf,
        "max_drawdown_pct": max(p[hname]["max_drawdown_pct"] for p in parts),
        "trades_per_start": round(float(np.mean([p[hname]["trades_per_start"] for p in parts])), 1),
        "unfilled_picks": sum(p[hname]["unfilled_picks"] for p in parts),
        "paused_hours_per_start": round(float(np.mean([p[hname]["paused_hours_per_start"] for p in parts])), 3),
        "blocked_entries_per_start": round(float(np.mean([p[hname]["blocked_entries_per_start"] for p in parts])), 2),
        "contest_pass_eligible": passes > 0,
    }
    out["funded_score_key"] = list(fs.score_key(out))
    out["funded_rank_key"] = list(fs.sort_key(out))
    return out


def main():
    t_start = time.time()
    man, ctx = cls.load_ctx()
    ctx["_man"] = man
    doc = json.loads(STAGE_JSON.read_text(encoding="utf-8"))
    picks = _pick_best_per_tier(doc)
    tab = st.load_tab(man)
    grids = {"starts67": cls.starts_for(ctx["N"], 2, 0),
             "starts134": cls.starts_for(ctx["N"], 1, 0)}
    N = int(ctx["N"])
    half = N / 2.0
    sc_base, sc_variants, racer_base, racer_variants = configure_variants()
    records = []
    print(f"loaded tape: N={N}, coins={len(ctx['coins'])}, "
          f"starts67={len(grids['starts67'])}, starts134={len(grids['starts134'])}",
          flush=True)
    for tier_key in ALL_TIERS:
        rec, best = picks[tier_key]
        P = float(rec["principal"])
        cs = rec["contest_setting"]
        ev_sc = _events_scanner(tab, cs, ctx)
        ev_rc = _events_racer(tab, ctx)
        cfg_c = {"goal": float(cs["exit"]["goal"]), "stop": float(cs["exit"]["stop"]),
                 "hold_min": int(cs["exit"]["hold_min"]),
                 "hour_start": int(cs["filters"].get("hour_start", 0)),
                 "hour_len": int(cs["filters"].get("hour_len", 24)),
                 "cooldown_min": int(cs["filters"].get("cooldown_min", 0))}
        cfg_f = {"goal": float(best["goal"]), "stop": float(best["stop"]),
                 "hold_min": int(best["hold_min"]),
                 "hour_start": int(best["hour_start"]), "hour_len": int(best["hour_len"]),
                 "cooldown_min": int(best["cooldown_min"])}
        cfg_r = {"goal": RACER["goal"], "stop": RACER["stop"],
                 "hold_min": RACER["hold_min"], "hour_start": 0, "hour_len": 24,
                 "cooldown_min": 14}
        slice_frac = float(best["slice"])
        depth = ctx["depth_arr"]
        report_only = tier_key == "t100k"
        variant_set = []
        if report_only:
            variant_set = [("scanner", sc_variants[0])]
        else:
            variant_set = ([("scanner", v) for v in sc_variants] +
                           [("racer", v) for v in racer_variants])
        for path, (vname, rule, label, patch) in variant_set:
            if path == "scanner":
                sw = merge_switches(sc_base, patch)
                ctr, unf_c = generate_trades(ctx, ev_sc, cfg_c, sw, "scanner")
                ftr, unf_f = generate_trades(ctx, ev_sc, cfg_f, sw, "scanner")
                worth_eff = sw["worth"]
                gcfg = sw["guard"]
                goal_c = cfg_c["goal"]; goal_f = cfg_f["goal"]
            else:
                sw = merge_switches(racer_base, patch)
                ctr, unf_c = generate_trades(ctx, ev_rc, cfg_r, sw, "racer")
                ftr, unf_f = generate_trades(ctx, ev_rc, cfg_r, sw, "racer")
                worth_eff = 0.0
                gcfg = sw["guard"]
                goal_c = goal_f = cfg_r["goal"]
            for grid_name, starts in grids.items():
                if report_only and grid_name != "starts67":
                    continue
                rows = []
                for sm in starts:
                    r = run_start(ctr, ftr, sm, P, slice_frac, depth,
                                  gcfg, worth_eff, goal_c, goal_f)
                    r["sm"] = sm
                    rows.append(r)
                agg = aggregate(rows, len(starts), P, unf_c + unf_f,
                                len(ctr) + len(ftr), rule=rule, variant=vname)
                agg.update({"tier": tier_key, "path": path, "grid": grid_name,
                            "label": label, "patch": patch,
                            "insufficient_sample": report_only})
                for hname, sel in (("first_half", [r for r in rows if r["sm"] < half]),
                                   ("second_half", [r for r in rows if r["sm"] >= half])):
                    st_n = len([s for s in starts
                                if (s < half) == (hname == "first_half")])
                    hagg = aggregate(sel, st_n, P, 0, len(ctr) + len(ftr),
                                     rule=rule, variant=vname)
                    agg[hname] = {k: hagg[k] for k in HALF_KEYS}
                records.append(agg)
            print(f"{path} {tier_key} {vname}: trades={len(ctr)}+{len(ftr)} "
                  f"unfilled={unf_c + unf_f}", flush=True)
    # combine tiers + ranks
    combos = {}
    for path in ("scanner", "racer"):
        meta = {}
        for r in records:
            if r["path"] == path and not r["insufficient_sample"] \
                    and r["grid"] == "starts67":
                meta[r["variant"]] = (r["rule"], r["label"])
        for grid_name in ("starts67", "starts134"):
            for vname, (rule, label) in meta.items():
                parts = [r for r in records if r["path"] == path
                         and r["variant"] == vname and r["grid"] == grid_name
                         and r["tier"] in TIERS]
                if len(parts) != 3:
                    continue
                c = combine_parts(parts, len(grids[grid_name]), rule=rule,
                                  variant=vname)
                c.update({"path": path, "grid": grid_name, "label": label})
                for hname in ("first_half", "second_half"):
                    c[hname] = combine_half(parts, hname)
                combos[(path, vname, grid_name)] = c
    for path in ("scanner", "racer"):
        for grid_name in ("starts67", "starts134"):
            group = [(k, v) for k, v in combos.items()
                     if k[0] == path and k[2] == grid_name]
            for rank, (k, v) in enumerate(sorted(group,
                                                  key=lambda kv: fs.sort_key(kv[1])), 1):
                v["rank"] = rank
                v["rank_of"] = len(group)
            for hname in ("first_half", "second_half"):
                hr = sorted(group, key=lambda kv: fs.sort_key(kv[1][hname]))
                for rank, (k, v) in enumerate(hr, 1):
                    v[hname]["rank"] = rank
                    v[hname]["rank_of"] = len(hr)
    out = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "paper_only": True,
        "live_rule_changed": False,
        "source_replay": "sandbox/replay_funded_tuned_policy_ab_2026_12_25.py",
        "tape": {"N": N, "coins": len(ctx["coins"]),
                 "starts67": len(grids["starts67"]),
                 "starts134": len(grids["starts134"]),
                 "t0_epoch": int(man["t_end"]) - (N - 1) * 60},
        "policy": "Policy A default: 12% gross / 9.6% net paycheck, fixed 0.97*P floor, entry fee per start",
        "tiers_ranked": list(TIERS),
        "tier_100k_status": "INSUFFICIENT_SAMPLE (reported in rows; never ranked)",
        "model_notes": [
            "survival guard drawdown modeled from balance peak (% of start); committed survival_guard.py now matches this (peak_balance, 2026-12-27)",
            "advisory guard = 10% entry size while paused (live wiring); blocking = entry refused while paused; probe 0.5x after clock",
            "worth floor auto-dial factors neutral 1.0 on tape; effective=clamp(base,.10,.40), base 0=OFF; weakened resize capped 1.0x",
            "push fills on 1m high >= pick*(1+X%); fill=max(open, threshold); unfilled pick dropped at expiry",
            "exit wait delays goal/time; hard stop live unless trailing-delayed variant; bridge-current variant delays stop too",
            "racer path uses live racer active setting (thrust 24m +2.601%, 1h above, 5m down, sp<=2.5%, goal 3.022%, stop 2.671%, hold 1127, cd 14); partial/ladder are none in active setting",
        ],
        "combos": [dict(v, path=k[0], variant=k[1], grid=k[2]) for k, v in combos.items()],
        "rows": records,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON.name} ({len(records)} rows, {len(combos)} combos) "
          f"in {time.time()-t_start:.1f}s", flush=True)
    for path in ("scanner", "racer"):
        for grid_name in ("starts67", "starts134"):
            base = combos.get((path, "baseline_live", grid_name))
            if not base:
                continue
            print(f"[{path} {grid_name}] baseline net=${base['lifetime_net_paychecks_usd']:,.2f} "
                  f"passes={base['contest_passes']}/{base['starts']} "
                  f"rank={base['rank']}/{base['rank_of']}", flush=True)


if __name__ == "__main__":
    main()
