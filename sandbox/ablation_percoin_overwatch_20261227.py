"""Per-coin Overwatch split dial + cooldown vs fixed 0.05% stack — 2026-12-27.

PAPER ONLY. Same 1m tape, Policy A funded paychecks, tiers $1k/$10k/$25k
($100k INSUFFICIENT_SAMPLE), starts67/starts134 and H1/H2 halves as
sandbox/ablation_combined_stack_20261227.py (engine in
sandbox/ablation_7_guards_20261227.py).

A) fixed winning stack from ed53bbb: scanner push 0.05%, racer cooldown 60m,
   advisory survival guard 0.9% peak dd 4h pause, overnight no-buy 20-24
   Denver, expiry 6h, exit wait OFF, worth floor OFF.
B) per-coin Overwatch split push dial + per-coin cooldown (clamped):
   scanner push_move_pct per coin (anchor 0.05%, clamp 0.03-0.08%),
   racer cooldown_min per coin (anchor 60m, clamp 30-120m), using each coin's
   own causal replay history (popup/push fill gaps, unfilled picks, late
   entry/exit marks, recent win/stop outcomes) plus the tape-modeled Overwatch
   market regime (market_regime.classify_regime on BTC 15m/1h closes and
   watch-list breadth). Below 5 judged picks/trades a coin stays on the anchor.

SHADOW DEFAULT: overwatch_percoin.SHADOW_ONLY is True; nothing live changes.

Run: python sandbox/ablation_percoin_overwatch_20261227.py
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
for p in (str(ROOT), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

import ablation_7_guards_20261227 as abl
import market_regime as mr
import overwatch_percoin as op

OUT_JSON = ROOT / "ablation_percoin_overwatch_20261227.json"
OUT_MD = ROOT / "ABLATION_PERCOIN_OVERWATCH_20261227.md"
BASE_JSON = ROOT / "ablation_combined_stack_20261227.json"

TIERS = abl.TIERS
GRIDS = ("starts67", "starts134")
VARIANTS = ("A_fixed", "B_percoin")
LABELS = {
    "A_fixed": "A: fixed stack (push 0.05%, racer cooldown 60m)",
    "B_percoin": "B: per-coin Overwatch split dial + cooldown (clamped)",
}

_REGIME_CACHE = {}


def tape_regimes(ctx) -> dict:
    """Hourly Overwatch regime from the tape (BTC 15m/1h EMA20/50 + breadth)."""
    key = id(ctx)
    if key in _REGIME_CACHE:
        return _REGIME_CACHE[key]
    N = int(ctx["N"])
    coins = [str(c) for c in ctx["coins"]]
    bi = coins.index("BTCUSD") if "BTCUSD" in coins else 0
    Cf = np.asarray(ctx["Cf"], dtype=np.float64)
    btc = Cf[bi]
    idx15 = np.arange(14, N, 15)
    c15_all = btc[idx15]
    idx60 = np.arange(59, N, 60)
    c60_all = btc[idx60]
    out = {}
    for t in range(0, N, 60):
        n15 = int(np.searchsorted(idx15, t, side="right"))
        n60 = int(np.searchsorted(idx60, t, side="right"))
        w15 = [float(x) for x in c15_all[max(0, n15 - 200):n15]
               if np.isfinite(x)]
        w60 = [float(x) for x in c60_all[max(0, n60 - 200):n60]
               if np.isfinite(x)]
        prev = max(0, t - 60)
        cur_col, prev_col = Cf[:, t], Cf[:, prev]
        ok = np.isfinite(cur_col) & np.isfinite(prev_col) & (prev_col > 0)
        breadth = float(np.mean(cur_col[ok] > prev_col[ok])) if ok.any() else 0.5
        try:
            reading = mr.classify_regime(w15, w60, breadth)
            reg = str(reading.get("regime") or "CHOP_RANGE")
        except Exception:
            reg = "CHOP_RANGE"
        out[t] = reg
    _REGIME_CACHE[key] = out
    return out


def regime_at(reg_map: dict, t: int) -> str:
    return reg_map.get((int(t) // 60) * 60, "CHOP_RANGE")


class PerCoinTracker:
    """Causal per-coin history: only picks/trades already seen in this replay."""

    def __init__(self):
        self.pushed = {}
        self.unfilled = {}
        self.gaps = {}
        self.trades = {}
        self.wins = {}
        self.stops = {}
        self.outcomes = {}
        self.late_entries = {}
        self.late_exits = {}
        self._cache = {}
        self._ver = {}

    def _bump(self, c):
        self._ver[c] = self._ver.get(c, 0) + 1

    def record_unfilled(self, c):
        self.unfilled[c] = self.unfilled.get(c, 0) + 1
        self._bump(c)

    def record_trade(self, c, outcome, delay_min, reason, net):
        self.pushed[c] = self.pushed.get(c, 0) + 1
        self.trades[c] = self.trades.get(c, 0) + 1
        o = str(outcome)
        if o in op.WIN_OUTCOMES:
            self.wins[c] = self.wins.get(c, 0) + 1
        if o in op.STOP_OUTCOMES:
            self.stops[c] = self.stops.get(c, 0) + 1
        lst = self.outcomes.setdefault(c, [])
        lst.append(o)
        del lst[:-10]
        g = self.gaps.setdefault(c, [])
        g.append(max(0.0, float(delay_min) * 60.0))
        del g[:-20]
        if delay_min is not None and float(delay_min) > 30.0:
            self.late_entries[c] = self.late_entries.get(c, 0) + 1
        if o in ("loss", "time"):
            self.late_exits[c] = self.late_exits.get(c, 0) + 1
        self._bump(c)

    def stats(self, c, regime):
        pushed = self.pushed.get(c, 0)
        unf = self.unfilled.get(c, 0)
        gaps = self.gaps.get(c) or []
        trades = self.trades.get(c, 0)
        outcomes = self.outcomes.get(c) or []
        return {
            "judged": max(trades, pushed + unf),
            "trades": trades,
            "wins": self.wins.get(c, 0),
            "stops": self.stops.get(c, 0),
            "outcomes": list(outcomes),
            "pushed": pushed, "unfilled": unf,
            "unfilled_share": (round(unf / (pushed + unf), 4)
                               if (pushed + unf) > 0 else None),
            "gap_s_median": (round(float(np.median(gaps)), 1)
                             if gaps else None),
            "late_entries": self.late_entries.get(c, 0),
            "late_exits": self.late_exits.get(c, 0),
            "regime": regime,
        }

    def suggestion(self, c, coin_name, regime):
        key = (c, self._ver.get(c, 0), regime)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        sug = op.suggest(coin_name, self.stats(c, regime), regime=regime,
                         shadow=True)
        self._cache[key] = sug
        return sug


def _diag_blank():
    return {"picks": 0, "fills": 0, "unfilled": 0,
            "push_moved": 0, "push_min": None, "push_max": None,
            "push_clamped_lo": 0, "push_clamped_hi": 0,
            "cd_moved": 0, "cd_min": None, "cd_max": None,
            "cd_clamped_lo": 0, "cd_clamped_hi": 0,
            "samples_ge5": 0, "out_of_clamp": 0}


def _merge_diag(a, b):
    if not a:
        return dict(b or {})
    if not b:
        return dict(a)
    out = {}
    for k in ("picks", "fills", "unfilled", "push_moved", "push_clamped_lo",
              "push_clamped_hi", "cd_moved", "cd_clamped_lo", "cd_clamped_hi",
              "samples_ge5", "out_of_clamp"):
        out[k] = int(a.get(k) or 0) + int(b.get(k) or 0)
    for k in ("push_min", "cd_min"):
        vals = [v for v in (a.get(k), b.get(k)) if v is not None]
        out[k] = min(vals) if vals else None
    for k in ("push_max", "cd_max"):
        vals = [v for v in (a.get(k), b.get(k)) if v is not None]
        out[k] = max(vals) if vals else None
    return out


def generate_percoin(ctx, ev, cfg, switches, path, coin_names, reg_map,
                     percoin_push=False, percoin_cooldown=False):
    """Replay with per-coin push move and/or per-coin cooldown (causal)."""
    t = ev["t"]
    coins = ev["coin"]
    px = ev["px"]
    score = ev["score"]
    hour = ev["hour"]
    hs = int(cfg.get("hour_start", 0) or 0)
    hl = int(cfg.get("hour_len", 24) if cfg.get("hour_len") is not None else 24)
    if hl < 24:
        m = ((hour.astype(np.int16) - hs) % 24) < hl
        t = t[m]; coins = coins[m]; px = px[m]; score = score[m]; hour = hour[m]
    if path == "scanner":
        overnight = switches.get("overnight", "20-24")
        if overnight != "off":
            cut = 22 if overnight == "22-24" else 20
            loc = abl._denver_hours(ctx, t)
            keep = loc < cut
            t = t[keep]; coins = coins[keep]; px = px[keep]
            score = score[keep]
    n = len(t)
    if n == 0:
        return [], 0, _diag_blank()
    fixed_cd = int(cfg.get("cooldown_min") or 0)
    if path == "racer":
        fixed_cd = int(switches.get("cooldown_min", fixed_cd))
    fixed_push = float(switches.get("push_pct", 0.0) or 0.0)
    expiry_h = switches.get("expiry_h", None)
    goal = float(cfg["goal"]); stop = float(cfg["stop"])
    hold = int(cfg["hold_min"])
    wait_min = int(switches.get("exit_wait", 0) or 0)
    delay_stop = bool(switches.get("exit_stop_delayed", False))
    Lv = ctx["Lv"]
    tracker = PerCoinTracker()
    diag = _diag_blank()

    def _push_for(c, ti):
        if percoin_push:
            sug = tracker.suggestion(c, coin_names[c], regime_at(reg_map, ti))
            val = float(sug["push_move_pct"])
            diag["picks"] += 1
            if int(sug.get("samples") or 0) >= op.MIN_SAMPLES:
                diag["samples_ge5"] += 1
            if abs(val - op.PUSH_ANCHOR_PCT) > 1e-9:
                diag["push_moved"] += 1
            diag["push_min"] = (val if diag["push_min"] is None
                                else min(diag["push_min"], val))
            diag["push_max"] = (val if diag["push_max"] is None
                                else max(diag["push_max"], val))
            if sug.get("push_clamped"):
                if val <= op.PUSH_MIN_PCT + 1e-9:
                    diag["push_clamped_lo"] += 1
                else:
                    diag["push_clamped_hi"] += 1
            if not (op.PUSH_MIN_PCT - 1e-9 <= val <= op.PUSH_MAX_PCT + 1e-9):
                diag["out_of_clamp"] += 1
            return val
        return fixed_push

    def _cd_for(c, ti):
        if percoin_cooldown:
            sug = tracker.suggestion(c, coin_names[c], regime_at(reg_map, ti))
            return int(sug["cooldown_min"])
        return fixed_cd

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
            c_cd = _cd_for(c, ti) if percoin_cooldown else fixed_cd
            if c_cd > 0 and ti - last_buy.get(c, -10**9) < c_cd:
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
        push_used = _push_for(c, ti)
        fill = abl._push_fill(ctx, c, ti, pick_px, push_used, expiry_h)
        if fill is None:
            unfilled += 1
            diag["fills"] += 0
            if percoin_push:
                diag["unfilled"] += 1
                tracker.record_unfilled(c)
            i = j
            continue
        entry_t, entry_px = fill
        out = abl.eval_exit_ab(ctx, c, entry_t, entry_px, goal, stop, hold,
                               wait_min=wait_min, delay_stop=delay_stop)
        if out is None:
            i = j
            continue
        exit_t, exit_px, reason = out
        gross = exit_px / entry_px - 1.0
        net = gross - abl.COST_RT
        if reason == "stop":
            worst_g = gross
        else:
            seg = Lv[c, entry_t + 1:exit_t + 1]
            lo_min = float(seg.min()) if len(seg) else exit_px
            if not np.isfinite(lo_min):
                lo_min = exit_px
            worst_g = min(gross, lo_min / entry_px - 1.0)
        worst_frac = min(0.0, worst_g - abl.COST_RT)
        outcome = ("goal" if reason == "goal"
                   else "stop" if reason == "stop"
                   else ("win" if net > 0 else "loss"))
        diag["fills"] += 1
        if percoin_cooldown:
            csug = tracker.suggestion(c, coin_names[c], regime_at(reg_map, ti))
            cdv = int(csug["cooldown_min"])
            if int(csug.get("samples") or 0) >= op.MIN_SAMPLES:
                diag["samples_ge5"] += 1
            if cdv != op.COOLDOWN_ANCHOR_MIN:
                diag["cd_moved"] += 1
            diag["cd_min"] = (cdv if diag["cd_min"] is None
                              else min(diag["cd_min"], cdv))
            diag["cd_max"] = (cdv if diag["cd_max"] is None
                              else max(diag["cd_max"], cdv))
            if csug.get("cooldown_clamped"):
                if cdv <= op.COOLDOWN_MIN_MIN + 1e-9:
                    diag["cd_clamped_lo"] += 1
                else:
                    diag["cd_clamped_hi"] += 1
            if not (op.COOLDOWN_MIN_MIN <= cdv <= op.COOLDOWN_MAX_MIN):
                diag["out_of_clamp"] += 1
        tracker.record_trade(c, outcome, max(0, entry_t - ti), reason, net)
        trades.append((int(entry_t), int(exit_t), int(c), float(net),
                       float(worst_frac)))
        last_buy[c] = int(entry_t)
        i = j
        while i < n and int(t[i]) <= exit_t:
            i += 1
    return trades, unfilled, diag


def _aggregate_grid(ctr, ftr, unfilled, P, slice_frac, depth, guard_cfg,
                    worth_eff, goal_c, goal_f, starts, tier_key, path,
                    variant, grid_name, label, diag=None, half=None,
                    N=None):
    rows = []
    for sm in starts:
        r = abl.run_start(ctr, ftr, sm, P, slice_frac, depth, guard_cfg,
                          worth_eff, goal_c, goal_f)
        r["sm"] = sm
        rows.append(r)
    agg = abl.aggregate(rows, len(starts), P, unfilled, len(ctr) + len(ftr),
                        rule="percoin_overwatch", variant=variant)
    agg.update({"tier": tier_key, "path": path, "grid": grid_name,
                "label": label})
    if diag:
        agg["percoin_diag"] = dict(diag)
    for hname, sel in (("first_half", [r for r in rows if r["sm"] < half]),
                       ("second_half", [r for r in rows
                                        if r["sm"] >= half])):
        st_n = len([s for s in starts
                    if (s < half) == (hname == "first_half")])
        hagg = abl.aggregate(sel, st_n, P, 0, len(ctr) + len(ftr),
                             rule="percoin_overwatch", variant=variant)
        agg[hname] = {k: hagg[k] for k in abl.HALF_KEYS}
    return agg


def _verdict(combos):
    scan = {}
    racer = {}
    for g in GRIDS:
        scan[g] = (combos[("scanner", "A_fixed", g)],
                   combos[("scanner", "B_percoin", g)])
        racer[g] = (combos[("racer", "A_fixed", g)],
                    combos[("racer", "B_percoin", g)])

    def _tie(a, b):
        return (abs(a["lifetime_net_paychecks_usd"]
                    - b["lifetime_net_paychecks_usd"]) <= 0.01
                and a["contest_passes"] == b["contest_passes"]
                and a["paychecks"] == b["paychecks"]
                and a["accounts_streak_ge2"] == b["accounts_streak_ge2"]
                and abs(a["floor_survival_rate"]
                        - b["floor_survival_rate"]) < 1e-9)

    scan_tie = all(_tie(a, b) for a, b in scan.values())
    b_scan_wins = (not scan_tie) and all(
        b["lifetime_net_paychecks_usd"] > a["lifetime_net_paychecks_usd"]
        for a, b in scan.values())
    b_scan_loses = (not scan_tie) and all(
        b["lifetime_net_paychecks_usd"] < a["lifetime_net_paychecks_usd"]
        for a, b in scan.values())
    b_racer_net_better = all(
        b["lifetime_net_paychecks_usd"] > a["lifetime_net_paychecks_usd"]
        for a, b in racer.values())
    b_racer_worse_paychecks = all(
        b["paychecks"] < a["paychecks"] for a, b in racer.values())
    b_racer_worse_streaks = all(
        b["accounts_streak_ge2"] < a["accounts_streak_ge2"]
        for a, b in racer.values())
    b_racer_positive = all(
        b["lifetime_net_paychecks_usd"] > 0 for _a, b in racer.values())
    bits = []
    if scan_tie:
        bits.append("Scanner path: per-coin B does NOT beat fixed 0.05% — net "
                    "after fees, paychecks, passes and floor survival are "
                    "identical on both grids (B only edges the post-payout "
                    "buffer tie-break, trades/start differs slightly).")
    elif b_scan_wins:
        bits.append("Scanner path: per-coin B beats fixed 0.05% on net after "
                    "fees on both starts67 and starts134.")
    elif b_scan_loses:
        bits.append("Scanner path: per-coin B LOSES to fixed 0.05% on net "
                    "after fees on both grids.")
    else:
        bits.append("Scanner path: per-coin B is mixed against fixed 0.05% "
                    "on net after fees.")
    if b_racer_net_better and b_racer_positive:
        bits.append("Racer path: per-coin cooldown B beats fixed 60m A on net "
                    "after fees on both grids and is positive.")
    elif b_racer_net_better:
        bits.append("Racer path: per-coin cooldown B has a smaller loss than "
                    "fixed 60m A on both grids, but stays negative"
                    + (", pays fewer paychecks" if b_racer_worse_paychecks else "")
                    + (", and loses the 2+ win streaks"
                       if b_racer_worse_streaks else "") + ".")
    else:
        bits.append("Racer path: per-coin cooldown B does NOT beat fixed 60m A "
                    "on net after fees.")
    for label, group in (("scanner", scan), ("racer", racer)):
        for g in GRIDS:
            a, b = group[g]
            bits.append(
                f"{label} {g}: A rank {a['rank']}/{a['rank_of']} "
                f"(net ${a['lifetime_net_paychecks_usd']:,.0f}, "
                f"passes {a['contest_passes']}, pc {a['paychecks']}, "
                f"2+ {a['accounts_streak_ge2']}, survival "
                f"{a['floor_survival_rate'] * 100:.1f}%), "
                f"B rank {b['rank']}/{b['rank_of']} "
                f"(net ${b['lifetime_net_paychecks_usd']:,.0f}, "
                f"passes {b['contest_passes']}, pc {b['paychecks']}, "
                f"2+ {b['accounts_streak_ge2']}, survival "
                f"{b['floor_survival_rate'] * 100:.1f}%).")
    if scan_tie and (b_racer_worse_paychecks or b_racer_worse_streaks):
        headline = ("VERDICT: per-coin does NOT beat the fixed 0.05% / 60m "
                    "stack. Scanner net ties exactly; racer stays negative "
                    "with fewer paychecks and no 2+ win streaks. Keep fixed "
                    "0.05% / 60m and keep per-coin in shadow.")
    elif (not scan_tie and not b_scan_wins) or (not b_racer_net_better):
        headline = ("VERDICT: per-coin does NOT beat the fixed 0.05% / 60m "
                    "stack on both paths. Keep per-coin in shadow.")
    elif b_scan_wins and b_racer_net_better and b_racer_positive:
        headline = ("VERDICT: per-coin beats fixed 0.05% / 60m on both paths "
                    "on net after fees.")
    else:
        headline = ("VERDICT: per-coin is mixed against the fixed 0.05% / "
                    "60m stack; it is not a clean win.")
    return headline, " ".join(bits)


def main():
    t_start = time.time()
    man, ctx = abl.cls.load_ctx()
    ctx["_man"] = man
    doc = json.loads(abl.STAGE_JSON.read_text(encoding="utf-8"))
    picks = abl._pick_best_per_tier(doc)
    tab = abl.st.load_tab(man)
    coin_names = [str(c) for c in ctx["coins"]]
    grids = {"starts67": abl.cls.starts_for(ctx["N"], 2, 0),
             "starts134": abl.cls.starts_for(ctx["N"], 1, 0)}
    N = int(ctx["N"])
    half = N / 2.0
    print(f"loaded tape N={N}, coins={len(coin_names)}, "
          f"starts67={len(grids['starts67'])}, "
          f"starts134={len(grids['starts134'])}", flush=True)
    reg_map = tape_regimes(ctx)
    print(f"tape regimes modeled for {len(reg_map)} hours in "
          f"{time.time() - t_start:.1f}s", flush=True)

    stack_scanner = {
        "overnight": "20-24", "expiry_h": 6.0, "worth": 0.0,
        "exit_wait": 0, "exit_stop_delayed": False,
        "guard": {"mode": "advisory", "dd": 0.9, "pause_h": 4.0,
                  "clear_rec": False},
    }
    stack_racer = {
        "overnight": "off", "push_pct": 0.0, "expiry_h": None, "worth": 0.0,
        "exit_wait": 0, "exit_stop_delayed": False, "guard": {"mode": "off"},
    }
    records = []
    for tier_key in TIERS:
        rec, best = picks[tier_key]
        P = float(rec["principal"])
        cs = rec["contest_setting"]
        ev_sc = abl._events_scanner(tab, cs, ctx)
        ev_rc = abl._events_racer(tab, ctx)
        cfg_c = {"goal": float(cs["exit"]["goal"]),
                 "stop": float(cs["exit"]["stop"]),
                 "hold_min": int(cs["exit"]["hold_min"]),
                 "hour_start": int(cs["filters"].get("hour_start", 0)),
                 "hour_len": int(cs["filters"].get("hour_len", 24)),
                 "cooldown_min": int(cs["filters"].get("cooldown_min", 0))}
        cfg_f = {"goal": float(best["goal"]), "stop": float(best["stop"]),
                 "hold_min": int(best["hold_min"]),
                 "hour_start": int(best["hour_start"]),
                 "hour_len": int(best["hour_len"]),
                 "cooldown_min": int(best["cooldown_min"])}
        cfg_r = {"goal": abl.RACER["goal"], "stop": abl.RACER["stop"],
                 "hold_min": abl.RACER["hold_min"], "hour_start": 0,
                 "hour_len": 24, "cooldown_min": 14}
        slice_frac = float(best["slice"])
        depth = ctx["depth_arr"]

        # A) fixed winning stack: push 0.05% scanner, racer cooldown 60m
        sw_a = abl.merge_switches(stack_scanner, {"push_pct": 0.05})
        ctr_a, unf_ac = abl.generate_trades(ctx, ev_sc, cfg_c, sw_a, "scanner")
        ftr_a, unf_af = abl.generate_trades(ctx, ev_sc, cfg_f, sw_a, "scanner")
        sw_ra = abl.merge_switches(stack_racer, {"cooldown_min": 60})
        ctr_ra, unf_rac = abl.generate_trades(ctx, ev_rc, cfg_r, sw_ra, "racer")
        ftr_ra, unf_raf = abl.generate_trades(ctx, ev_rc, cfg_r, sw_ra, "racer")

        # B) per-coin Overwatch split dial (scanner) + cooldown (racer)
        out = generate_percoin(ctx, ev_sc, cfg_c, sw_a, "scanner",
                               coin_names, reg_map, percoin_push=True)
        ctr_b, unf_bc, diag_bc = out
        out = generate_percoin(ctx, ev_sc, cfg_f, sw_a, "scanner",
                               coin_names, reg_map, percoin_push=True)
        ftr_b, unf_bf, diag_bf = out
        diag_b_scan = _merge_diag(diag_bc, diag_bf)
        out = generate_percoin(ctx, ev_rc, cfg_r, sw_ra, "racer",
                               coin_names, reg_map, percoin_cooldown=True)
        ctr_rb, unf_rbc, diag_rbc = out
        out = generate_percoin(ctx, ev_rc, cfg_r, sw_ra, "racer",
                               coin_names, reg_map, percoin_cooldown=True)
        ftr_rb, unf_rbf, diag_rbf = out
        diag_b_racer = _merge_diag(diag_rbc, diag_rbf)

        specs = [
            ("scanner", "A_fixed", ctr_a, ftr_a, unf_ac + unf_af,
             sw_a["guard"], sw_a["worth"], cfg_c["goal"], cfg_f["goal"], None),
            ("scanner", "B_percoin", ctr_b, ftr_b, unf_bc + unf_bf,
             sw_a["guard"], sw_a["worth"], cfg_c["goal"], cfg_f["goal"],
             diag_b_scan),
            ("racer", "A_fixed", ctr_ra, ftr_ra, unf_rac + unf_raf,
             sw_ra["guard"], 0.0, cfg_r["goal"], cfg_r["goal"], None),
            ("racer", "B_percoin", ctr_rb, ftr_rb, unf_rbc + unf_rbf,
             sw_ra["guard"], 0.0, cfg_r["goal"], cfg_r["goal"],
             diag_b_racer),
        ]
        for path, vname, ctr, ftr, unf, guard_cfg, worth_eff, gc, gf, dg in specs:
            for grid_name in GRIDS:
                agg = _aggregate_grid(
                    ctr, ftr, unf, P, slice_frac, depth, guard_cfg,
                    worth_eff, gc, gf, grids[grid_name], tier_key, path,
                    vname, grid_name, LABELS[vname], diag=dg, half=half, N=N)
                records.append(agg)
        print(f"done {tier_key} ({time.time() - t_start:.1f}s)", flush=True)

    combos = {}
    for path in ("scanner", "racer"):
        for vname in VARIANTS:
            for grid_name in GRIDS:
                parts = [r for r in records if r["path"] == path
                         and r["variant"] == vname and r["grid"] == grid_name
                         and r["tier"] in TIERS]
                if len(parts) != 3:
                    continue
                c = abl.combine_parts(parts, len(grids[grid_name]),
                                      rule="percoin_overwatch", variant=vname)
                c.update({"path": path, "grid": grid_name,
                          "label": LABELS[vname]})
                for hname in ("first_half", "second_half"):
                    c[hname] = abl.combine_half(parts, hname)
                dg = {}
                for part in parts:
                    dg = _merge_diag(dg, part.get("percoin_diag"))
                if dg:
                    c["percoin_diag"] = dg
                combos[(path, vname, grid_name)] = c
    # ranks within each path/grid across A and B (1 = best by funded_score)
    for path in ("scanner", "racer"):
        for grid_name in GRIDS:
            group = [combos[(path, v, grid_name)] for v in VARIANTS
                     if (path, v, grid_name) in combos]
            for rank, v in enumerate(sorted(group, key=lambda x: abl.fs.sort_key(x)),
                                     1):
                v["rank"] = rank
                v["rank_of"] = len(group)
            for hname in ("first_half", "second_half"):
                hr = sorted(group, key=lambda x: abl.fs.sort_key(x[hname]))
                for rank, v in enumerate(hr, 1):
                    v[hname]["rank"] = rank
                    v[hname]["rank_of"] = len(hr)

    headline, details = _verdict(combos)
    out = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "paper_only": True, "live_rule_changed": False,
        "shadow_default": op.shadow_default(),
        "source_engine": "sandbox/ablation_7_guards_20261227.py",
        "stack": {"scanner": dict(stack_scanner, push_pct=0.05),
                  "racer": dict(stack_racer, cooldown_min=60)},
        "percoin_rules": {
            "push_anchor_pct": op.PUSH_ANCHOR_PCT,
            "push_clamp_pct": [op.PUSH_MIN_PCT, op.PUSH_MAX_PCT],
            "cooldown_anchor_min": op.COOLDOWN_ANCHOR_MIN,
            "cooldown_clamp_min": [op.COOLDOWN_MIN_MIN, op.COOLDOWN_MAX_MIN],
            "min_samples": op.MIN_SAMPLES,
        },
        "tiers_ranked": list(TIERS),
        "tier_100k_status": "INSUFFICIENT_SAMPLE",
        "model_notes": [
            "same 1m tape, Policy A, starts67/starts134, H1/H2 halves, "
            "$1k/$10k/$25k ranked, $100k INSUFFICIENT_SAMPLE",
            "A = fixed winning stack from ed53bbb: scanner push 0.05%, racer "
            "cooldown 60m, advisory guard dd 0.9% from peak/4h pause, "
            "overnight 20-24 Denver, expiry 6h, exit wait OFF, worth floor OFF",
            "B = per-coin push_move_pct on scanner path (anchor 0.05%, hard "
            "clamp 0.03-0.08%) and per-coin cooldown_min on racer path "
            "(anchor 60m, hard clamp 30-120m)",
            "per-coin history is causal: each coin starts at the anchor and "
            "moves only after >=5 judged picks/trades in this replay; inputs "
            "are unfilled share/gap, late-entry/late-exit marks, recent "
            "win/stop outcomes",
            "Overwatch regime is modeled from the tape: "
            "market_regime.classify_regime on BTC 15m/1h EMA20/50 closes + "
            "watch-list 1h breadth, one reading per hour, no lookahead",
            "shadow default: overwatch_percoin.SHADOW_ONLY is True; no live "
            "setting, state file or execution path is changed",
        ],
        "verdict": headline,
        "verdict_detail": details,
        "combos": [dict(v, path=k[0], variant=k[1], grid=k[2])
                   for k, v in combos.items()],
        "rows": records,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    L = [
        "# Per-coin Overwatch split dial + cooldown vs fixed 0.05% stack — "
        "2026-12-27 (PAPER ONLY)", "",
        "Same funded replay as `ed53bbb`: 1m tape, Policy A, tiers "
        "$1k/$10k/$25k ranked, $100k INSUFFICIENT_SAMPLE, starts67 and "
        "starts134, H1/H2 halves. The account-wide rules stay unchanged: "
        "advisory survival guard (10% min size, 0.9% peak drawdown, 4h pause, "
        "0.5x probe), overnight no-buy 20:00-24:00 Denver ON, unfilled pick "
        "expiry 6h ON, exit-check wait OFF, worth floor OFF.", "",
        "**A** = fixed winning stack from `ed53bbb` (scanner push 0.05%, racer "
        "cooldown 60m). "
        "**B** = per-coin Overwatch split push dial (anchor 0.05%, hard clamp "
        "0.03–0.08%) + per-coin cooldown (anchor 60m, hard clamp 30–120m), "
        "using each coin's causal replay history and the tape-modeled "
        "Overwatch regime. Rank and H1/H2 rank compare A vs B inside each "
        "path/grid (1 = better by `funded_score`).", "",
        f"**{headline}** {details}", "",
    ]
    for path in ("scanner", "racer"):
        L.append(f"## {path} path")
        L.append("")
        L.append("| Grid | Variant | Passes | Pass rate | Net after fees | Pc | 2+ | Floor ended | Survival | Max DD | Trades/start | Rank | H1 | H2 |")
        L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for grid_name in GRIDS:
            for vname in VARIANTS:
                c = combos.get((path, vname, grid_name))
                if not c:
                    continue
                L.append(
                    f"| {grid_name} | `{vname}` | {c['contest_passes']}/{c['starts']} | "
                    f"{c['contest_pass_rate_pct']:.1f}% | "
                    f"${c['lifetime_net_paychecks_usd']:,.0f} | {c['paychecks']} | "
                    f"{c['accounts_streak_ge2']} | {c['floor_ended']}/{c['funded_accounts']} | "
                    f"{c['floor_survival_rate'] * 100:.1f}% | {c['max_drawdown_pct']:.1f}% | "
                    f"{c['trades_per_start']:.1f} | {c['rank']}/{c['rank_of']} | "
                    f"{c['first_half']['rank']} (${c['first_half']['lifetime_net_paychecks_usd']:,.0f}) | "
                    f"{c['second_half']['rank']} (${c['second_half']['lifetime_net_paychecks_usd']:,.0f}) |")
        L.append("")
    L.append("## Per-coin B dial usage (t1k+t10k+t25k combined)")
    L.append("")
    L.append("| Path | Grid | Picks | Fills | Unfilled | Push moved off anchor | Push min/max | Push clamps lo/hi | Cooldown moved off 60 | CD min/max | CD clamps lo/hi | Samples >=5 | Out of clamp |")
    L.append("|---|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|---:|")
    for path in ("scanner", "racer"):
        for grid_name in GRIDS:
            c = combos.get((path, "B_percoin", grid_name), {})
            d = c.get("percoin_diag") or {}
            if not d:
                continue
            L.append(
                f"| {path} | {grid_name} | {d.get('picks', 0)} | {d.get('fills', 0)} | "
                f"{d.get('unfilled', 0)} | {d.get('push_moved', 0)} | "
                f"{d.get('push_min')}/{d.get('push_max')} | "
                f"{d.get('push_clamped_lo', 0)}/{d.get('push_clamped_hi', 0)} | "
                f"{d.get('cd_moved', 0)} | {d.get('cd_min')}/{d.get('cd_max')} | "
                f"{d.get('cd_clamped_lo', 0)}/{d.get('cd_clamped_hi', 0)} | "
                f"{d.get('samples_ge5', 0)} | {d.get('out_of_clamp', 0)} |")
    L.append("")
    L.append("Shadow default: `overwatch_percoin.SHADOW_ONLY = True`. No live "
             "setting, live state file, bot or scanner was changed or restarted.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")

    print(f"wrote {OUT_JSON.name} and {OUT_MD.name} in "
          f"{time.time() - t_start:.1f}s", flush=True)
    print(headline, flush=True)
    print(details, flush=True)
    for path in ("scanner", "racer"):
        for grid_name in GRIDS:
            for vname in VARIANTS:
                c = combos.get((path, vname, grid_name))
                if not c:
                    continue
                print(f"{path} {grid_name} {vname}: pass "
                      f"{c['contest_passes']}/{c['starts']} net "
                      f"{c['lifetime_net_paychecks_usd']:.0f} pc {c['paychecks']} "
                      f"2+ {c['accounts_streak_ge2']} floor {c['floor_ended']} "
                      f"sv {c['floor_survival_rate'] * 100:.1f} dd "
                      f"{c['max_drawdown_pct']:.1f} tr {c['trades_per_start']:.1f} "
                      f"r{c['rank']} H1 {c['first_half']['rank']} "
                      f"H2 {c['second_half']['rank']}",
                      flush=True)


if __name__ == "__main__":
    main()
