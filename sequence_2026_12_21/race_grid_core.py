import json
import math
import time
import traceback
from pathlib import Path
import numpy as np
from race_grid import *


_COIN_TIMING_PATH = Path(__file__).resolve().parent / "racer_coin_timing.json"
_TIMING_CACHE = {"sig": None, "doc": None, "key": None}


def load_coin_timing():
    """Read per-coin timing memory. Returns None when the file is absent."""
    try:
        st = _COIN_TIMING_PATH.stat()
        sig = (st.st_mtime_ns, st.st_size)
    except OSError:
        return None
    if _TIMING_CACHE["sig"] != sig:
        try:
            doc = json.loads(_COIN_TIMING_PATH.read_text(encoding="utf-8"))
            if not isinstance(doc, dict):
                doc = None
        except Exception:
            doc = None
        _TIMING_CACHE["sig"] = sig
        _TIMING_CACHE["doc"] = doc
        _TIMING_CACHE["key"] = _timing_key(doc)
    return _TIMING_CACHE["doc"]


def _resolve_timing(timing):
    if timing == "auto":
        return load_coin_timing()
    if timing is False or timing is None:
        return None
    return timing


def _timing_key(timing):
    if not timing:
        return None
    parts = []
    for c in COINS:
        t = timing.get(c) or {}
        hours = t.get("entry_hours")
        hk = tuple(int(h) for h in hours) if hours is not None else tuple(range(24))
        tw = t.get("trail_width")
        parts.append((c, hk, int(t.get("thrust_mins", 0)),
                      round(float(t.get("thrust_move", 0.0)), 9),
                      int(t.get("wait_before_entry_min", 0)),
                      None if tw is None else round(float(tw), 9),
                      t.get("trail_kind")))
    return tuple(parts)


def _timing_key_of(timing):
    if timing is None:
        return None
    if timing is _TIMING_CACHE["doc"] and _TIMING_CACHE["key"] is not None:
        return _TIMING_CACHE["key"]
    return _timing_key(timing)


def _push_entries(D, sigs, tier, push_usd, timing=None):
    slot = tier["slot"]
    frac = push_usd / slot + PUSH_BUFFER
    out = {}
    for c in COINS:
        b = D.bars[c]
        tk = timing.get(c) if timing else None
        wait = max(0, int(tk.get("wait_before_entry_min", 0))) if tk else 0
        allowed = None
        if tk and tk.get("entry_hours") is not None:
            allowed = set(int(h) for h in tk["entry_hours"])
        arr = dict(t=[], px=[], depth=[], vol=[], loud=[], spread=[],
                   chase=[], session=[])
        for (ts, spx, strength) in sigs[c]:
            ts = int(ts)
            start = ts + wait
            if start >= T - 60:
                continue
            lvl = spx * (1.0 + frac)
            hi = b["H"][start:min(start + 60, T)]
            if len(hi) == 0:
                continue
            rel = int(np.argmax(hi >= lvl))
            if hi[rel] < lvl:
                continue
            k = start + rel
            if allowed is not None and ((k % 1440) // 60) not in allowed:
                continue
            fpx = max(float(b["O"][k]), lvl)
            arr["t"].append(k)
            arr["px"].append(fpx)
            arr["depth"].append(bool(D.avg15[c][k] >= tier["depth"]))
            arr["vol"].append(bool(b["V"][k] > D.volmed20[c][k]))
            arr["loud"].append(bool(((k % 1440) // 60) in D.loud_hours))
            arr["spread"].append(bool(D.spread_ok[c]))
            prev = b["C"][k - 60] if k >= 60 else b["O"][0]
            arr["chase"].append(bool((b["C"][k] / prev - 1.0) <= 0.02))
            arr["session"].append(bool(12 <= ((k % 1440) // 60) < 16))
        for kk in arr:
            if kk == "px":
                arr[kk] = np.asarray(arr[kk], dtype=np.float64)
            elif kk == "t":
                arr[kk] = np.asarray(arr[kk], dtype=np.int64)
            else:
                arr[kk] = np.asarray(arr[kk], dtype=bool)
        out[c] = arr
    return out


def get_entries(D, fam, p, tier_name, push_usd, timing="auto"):
    timing = _resolve_timing(timing)
    tkey = _timing_key_of(timing)
    key = (fam, tuple(sorted(p.items())), tier_name, push_usd, tkey)
    if key in D.entry_cache:
        return D.entry_cache[key]
    tier = TIERS[tier_name]
    sigs = signals_for(D, fam, p, timing)
    out = _push_entries(D, sigs, tier, push_usd, timing)
    if fam == "pair_follow":
        # Own gate for pair entries: relation * trailing return correlation
        # at the entry bar must clear min_corr.  Correlation is computed from
        # minute returns up to the bar before the fill, so it is known when
        # the entry order is live.
        lead = p["lead"]; follow = p["follow"]
        rel = 1 if int(p.get("relation", 1)) >= 0 else -1
        look = max(10, int(p.get("corr_look", 60)))
        lo, lf = D.bars[lead], D.bars[follow]
        rl = np.full(T, np.nan); rf = np.full(T, np.nan)
        rl[1:] = lo["C"][1:] / lo["C"][:-1] - 1.0
        rf[1:] = lf["C"][1:] / lf["C"][:-1] - 1.0
        rc = pd.Series(rl).rolling(look, min_periods=max(8, look // 2)).corr(
            pd.Series(rf)).to_numpy()
        e = out[follow]
        vals = []
        for tt in e["t"]:
            k = max(0, min(int(tt) - 1, T - 1))
            c = rc[k]
            vals.append(bool(np.isfinite(c) and rel * float(c) >= float(p.get("min_corr", 0.0))))
        e["pair_ok"] = np.asarray(vals, dtype=bool)
        order = np.argsort(e["t"], kind="stable")
        for kk in e:
            e[kk] = e[kk][order]
    if fam in ("pattern_setup", "history_setup"):
        for c in COINS:
            e = out[c]
            if len(e.get("t", [])) > 1:
                order = np.argsort(e["t"], kind="stable")
                for kk in e:
                    e[kk] = e[kk][order]
    D.entry_cache[key] = out
    return out


def build_outcomes(D, entries, goal, trail, hold, plan, only_si=None, timing=None, coins=None):
    res = {}
    stops = STOP_GRID
    only_si = None if only_si is None else int(only_si)
    js = [only_si] if only_si is not None else list(range(len(stops)))
    plan = plan or []
    coin_list = list(COINS if coins is None else coins)
    for c in coin_list:
        ent = entries[c]
        n = len(ent["t"])
        ex_idx = np.zeros((n, len(stops)), dtype=np.int32)
        ex_g = np.zeros((n, len(stops)), dtype=np.float64)
        w_g = np.zeros((n, len(stops)), dtype=np.float64)
        b = D.bars[c]
        tk = timing.get(c) if timing else None
        coin_trail = trail
        if tk and tk.get("trail_width") is not None:
            coin_trail = float(tk["trail_width"])
        for i in range(n):
            t = int(ent["t"][i]); px = float(ent["px"][i])
            idx0 = t + 1
            idx1 = min(t + int(hold) + 1, T)
            if idx1 <= idx0:
                ex_idx[i, :] = min(t, T - 1)
                ex_g[i, :] = 0.0
                w_g[i, :] = 0.0
                continue
            h = b["H"][idx0:idx1]; l = b["L"][idx0:idx1]
            cc = b["C"][idx0:idx1]
            M = len(h)
            gi = M
            if goal is not None:
                hit = h >= px * (1.0 + goal)
                if hit.any():
                    gi = int(np.argmax(hit))
            tr_idx = M; tr_g = 0.0
            if coin_trail is not None:
                peak = np.maximum.accumulate(h)
                tstop = peak * (1.0 - coin_trail)
                hit = l <= tstop
                if hit.any():
                    ti = int(np.argmax(hit)); tr_idx = ti
                    tr_g = min(float(cc[ti]), float(tstop[ti])) / px - 1.0
            if gi < M and gi <= tr_idx:
                base_idx = gi; base_g = goal
            elif tr_idx < M:
                base_idx = tr_idx; base_g = tr_g
            else:
                base_idx = M - 1; base_g = float(cc[-1]) / px - 1.0
            sp = px * (1.0 - stops[js])
            hit_s = l[:, None] <= sp[None, :]
            any_s = hit_s.any(axis=0)
            stop_i = np.argmax(hit_s, axis=0)
            for jj, j in enumerate(js):
                si = int(stop_i[jj]) if any_s[jj] else M
                if si <= base_idx:
                    ei = si; eg = -float(stops[j])
                else:
                    ei = base_idx; eg = base_g
                if plan:
                    hit_frac = 0.0; add = 0.0
                    for frac, lev in plan:
                        if frac <= 0:
                            continue
                        lvl = px * (1.0 + lev)
                        hitl = (h[:ei + 1] >= lvl)
                        if hitl.any():
                            hit_frac += frac; add += frac * lev
                    if hit_frac > 0:
                        take = min(hit_frac, 0.8)
                        eg = add * (take / hit_frac) + (1.0 - take) * eg
                ex_idx[i, j] = idx0 + ei
                ex_g[i, j] = eg
                low = float(np.min(l[:ei + 1])) / px - 1.0
                w_g[i, j] = min(eg, low)
        res[c] = dict(exit_idx=ex_idx, exit_gross=ex_g, worst_gross=w_g)
    return res


def get_outcomes(D, fam, p, tier_name, push_usd, goal, trail, hold,
                 partial_name, partial_plan, ladder_name, ladder_plan,
                 only_si=None, timing="auto", coins=None):
    timing = _resolve_timing(timing)
    tkey = _timing_key_of(timing)
    ckey = None if coins is None else tuple(coins)
    key = (fam, tuple(sorted(p.items())), tier_name, push_usd, goal, trail,
           hold, partial_name, ladder_name, only_si, tkey, ckey)
    if key in D.out_cache:
        return D.out_cache[key]
    entries = get_entries(D, fam, p, tier_name, push_usd, timing)
    plan = list(ladder_plan) + list(partial_plan or [])
    out = build_outcomes(D, entries, goal, trail, hold, plan, only_si, timing,
                         coins=coins)
    D.out_cache[key] = (entries, out)
    return entries, out


def _history_capacity_ok(D, c, idx, slot):
    """Use live coin_history.response_gate with the rolling tape capacity."""
    feats = history_features_for(D)
    cap_arr = feats.get(f"{c}_capacity")
    cd_arr = feats.get(f"{c}_capacity_days")
    if cap_arr is None or cd_arr is None:
        return True
    k = min(max(int(idx), 0), len(cap_arr) - 1)
    days = int(cd_arr[k]) if k < len(cd_arr) else 0
    cap = float(cap_arr[k])
    if days < 2 or cap <= 0:
        return False
    ch = live_coin_history()
    if ch is None:
        return cap >= float(slot)
    base = BASE.get(c, c.replace("USD", ""))
    tbl = {"coins": {base: {
        "capacity_usd": cap, "capacity_median_usd": cap,
        "capacity_worst_usd": cap, "days": days, "bars": 24,
        "trend_pct": None, "cost_verdict": "ok", "cost_measured": True,
    }}}
    try:
        g = ch.response_gate(base, float(slot), tbl)
        return g.get("verdict") in ("ok", "thin")
    except Exception:
        return cap >= float(slot)


def _gate_ok(D, entries, c, i, gate, slot, goal, cost):
    e = entries[c]
    if gate == "none":
        return True
    if gate == "depth":
        return bool(e["depth"][i])
    if gate == "loudest_hours":
        return bool(e["loud"][i])
    if gate == "btc_trend":
        return bool(D.btc_uptrend[int(e["t"][i])])
    if gate == "vol_confirm":
        return bool(e["vol"][i])
    if gate == "spread_filter":
        return bool(e["spread"][i])
    if gate == "anti_chase":
        return bool(e["chase"][i])
    if gate == "session_open":
        return bool(e["session"][i])
    if gate == "pair_corr":
        po = e.get("pair_ok")
        return bool(po[i]) if po is not None and i < len(po) else False
    if gate in ("pattern_bearish_veto", "pattern_bullish_required"):
        masks = pattern_masks_for(D)
        if not masks:
            return True
        key = f"{c}_pat_bear" if gate == "pattern_bearish_veto" else f"{c}_pat_bull"
        arr = masks.get(key)
        if arr is None or len(arr) == 0:
            return True
        t = int(e["t"][i])
        k = min(max(t, 0), len(arr) - 1)
        v = bool(arr[k])
        return (not v) if gate == "pattern_bearish_veto" else v
    if gate.startswith("history_"):
        feats = history_features_for(D)
        if not feats:
            return True
        th = history_thresholds()
        t = int(e["t"][i])
        idx = t // 15
        def arr(name):
            a = feats.get(f"{c}_{name}")
            if a is None or len(a) == 0:
                return None
            return float(a[min(max(idx, 0), len(a) - 1)])
        hb = arr("hour_bias"); hu = arr("hour_up")
        sp = arr("spread"); u4 = arr("usual4h"); r4 = arr("ret4h")
        spread_cut = float(th.get("spread_cut_frac", 0.0003))
        usual_cut = float(th.get("usual4h_cut", 0.007))
        if gate == "history_hour_veto":
            return hb is not None and hb > 0.0
        if gate == "history_hour_up_veto":
            return hu is not None and hu >= 0.5
        if gate == "history_spread_veto":
            return sp is not None and sp <= spread_cut
        if gate == "history_usual_low_veto":
            return u4 is not None and u4 >= usual_cut
        if gate == "history_move_veto":
            return r4 is not None and r4 > 0.0
        if gate == "history_capacity_veto":
            return _history_capacity_ok(D, c, idx, slot)
        if gate == "history_combo_veto":
            return bool(hb is not None and hb > 0.0 and
                        hu is not None and hu >= 0.5 and
                        sp is not None and sp <= spread_cut and
                        u4 is not None and u4 >= usual_cut and
                        r4 is not None and r4 > 0.0 and
                        _history_capacity_ok(D, c, idx, slot))
        return True
    return True


def simulate_tier(D, entries, outs, tier_name, risk_mode, risk_value,
                  stop_idx, gate, ratchet_name, goal, coins=None):
    tier = TIERS[tier_name]
    start_bal = tier["start"]; target = tier["target"]; floor = tier["floor"]
    base_slot = tier["slot"]; n_slots = tier["n_slots"]; unit = tier["unit"]
    locks = RATCHETS[ratchet_name]
    stop_pct = float(STOP_GRID[stop_idx])
    coin_list = list(COINS if coins is None else coins)
    attempts = []
    for day in DAYS:
        s = day * 1440
        ptr = {c: int(np.searchsorted(entries[c]["t"], s)) for c in coin_list}
        balance = start_bal
        worst_bal = start_bal
        open_pos = []
        touched_floor = False
        passed = False
        pass_day = None
        a_trades = 0; a_wins = 0; a_losses = 0
        guard = 0
        cur_floor = floor
        while guard < 200000:
            guard += 1
            for trig, fl in locks:
                if balance >= start_bal * (1.0 + trig):
                    cur_floor = max(cur_floor, start_bal * (1.0 + fl))
            next_t = T + 1; next_c = None
            for c in coin_list:
                tc = entries[c]["t"]
                if ptr[c] < len(tc) and tc[ptr[c]] < next_t:
                    next_t = int(tc[ptr[c]]); next_c = c
            open_pos.sort(key=lambda z: z["exit_time"])
            ex_t = open_pos[0]["exit_time"] if open_pos else T + 1
            if next_c is None and not open_pos:
                break
            if ex_t <= next_t and open_pos:
                pos = open_pos.pop(0)
                pnl = pos["notional"] * (pos["exit_gross"] - pos["cost"])
                a_trades += 1
                if pnl > 0: a_wins += 1
                else: a_losses += 1
                balance += pnl
                worst_bal = min(worst_bal, balance)
                if balance <= cur_floor:
                    touched_floor = True
                    break
                if balance >= target:
                    passed = True
                    pass_day = max(0.0, (ex_t - s) / 1440.0)
                    break
                continue
            c = next_c; i = ptr[c]; ptr[c] += 1
            t = int(entries[c]["t"][i])
            if t >= T:
                continue
            cost = D.cost[c]
            if not _gate_ok(D, entries, c, i, gate, base_slot, goal, cost):
                continue
            cushion = max(0.0, balance - cur_floor)
            if cushion <= 0:
                touched_floor = True; break
            if risk_mode == "cushion":
                risk_d = float(risk_value) * cushion
                sp = max(0.001, min(0.05, risk_d / base_slot))
                si = int(np.argmin(np.abs(STOP_GRID - sp)))
                notional = base_slot
            elif risk_mode == "dollar":
                risk_d = float(risk_value) * unit
                sp = stop_pct
                notional = min(base_slot, risk_d / sp) if sp > 0 else 0.0
                si = stop_idx
            elif risk_mode == "percent":
                risk_d = float(risk_value) * max(0.0, balance)
                sp = stop_pct
                notional = min(base_slot, risk_d / sp) if sp > 0 else 0.0
                si = stop_idx
            elif risk_mode == "last_shot":
                if cushion < 0.03 * start_bal:
                    risk_d = 0.5 * cushion
                else:
                    risk_d = 0.25 * cushion
                # Normalize by tier start, not the fixed $5k base slot, so
                # the same cushion percent picks the same stop percent at
                # every tier (tier 1k is unchanged: start == base_slot).
                sp = max(0.001, min(0.05, risk_d / start_bal))
                si = int(np.argmin(np.abs(STOP_GRID - sp)))
                notional = base_slot
            else:
                continue
            if notional < 1e-6:
                continue
            if len(open_pos) >= n_slots:
                old = open_pos.pop(0)
                b_old = D.bars[old["coin"]]
                now_px = float(b_old["O"][min(t, T - 1)])
                g_now = now_px / old["px"] - 1.0
                pnl = old["notional"] * (g_now - old["cost"])
                a_trades += 1
                if pnl > 0: a_wins += 1
                else: a_losses += 1
                balance += pnl
                worst_bal = min(worst_bal, balance)
                if balance <= cur_floor:
                    touched_floor = True; break
                if balance >= target:
                    passed = True; pass_day = max(0.0, (t - s) / 1440.0); break
            o = outs[c]
            ex_t_pos = int(o["exit_idx"][i, si])
            ex_t_pos = max(ex_t_pos, t + 1)
            eg = float(o["exit_gross"][i, si])
            wg = float(o["worst_gross"][i, si])
            pos = dict(coin=c, px=float(entries[c]["px"][i]), exit_time=ex_t_pos,
                       exit_gross=eg, worst_gross=wg, notional=notional,
                       cost=cost, stop_idx=si)
            open_pos.append(pos)
            wmark = balance
            for q in open_pos:
                wmark += q["notional"] * min(0.0, q["worst_gross"] - q["cost"])
            worst_bal = min(worst_bal, wmark)
            if worst_bal <= cur_floor:
                touched_floor = True
                break
        if not passed:
            if not touched_floor:
                worst_bal = min(worst_bal, balance)
                if balance >= target:
                    passed = True
                    pass_day = max(0.0, (T - 1 - s) / 1440.0)
        attempts.append(dict(day=day, passed=bool(passed and not touched_floor),
                             pass_day=pass_day, worst_bal=worst_bal,
                             floor_hit=touched_floor, final_bal=balance,
                             trades=a_trades, wins=a_wins, losses=a_losses))
    pass_days = [a["pass_day"] for a in attempts if a["passed"]]
    pass_attempts = [a for a in attempts if a["passed"]]
    first_pass_attempt = next((i + 1 for i, a in enumerate(attempts) if a["passed"]), None)
    total_trades = sum(a["trades"] for a in attempts)
    total_wins = sum(a["wins"] for a in attempts)
    total_losses = sum(a["losses"] for a in attempts)
    return dict(
        attempts=len(attempts),
        trades=total_trades, wins=total_wins, losses=total_losses,
        win_rate=float(total_wins / total_trades) if total_trades else 0.0,
        attempts_detail=attempts,
        pass_n=len(pass_days),
        pass_rate=len(pass_days) / max(1, len(attempts)),
        median_days=float(np.median(pass_days)) if pass_days else None,
        best_days=float(min(pass_days)) if pass_days else None,
        worst_bal=float(min(a["worst_bal"] for a in attempts)),
        worst_passing_bal=(float(min(a["worst_bal"] for a in pass_attempts))
                           if pass_attempts else None),
        first_pass_attempt=first_pass_attempt,
        floor_hits=sum(1 for a in attempts if a["floor_hit"]),
        mean_final=float(np.mean([a["final_bal"] for a in attempts])),
        median_final=float(np.median([a["final_bal"] for a in attempts])),
    )


def simulate_contest_sequence(D, entries, outs, tier_name, risk_mode, risk_value,
                              stop_idx, gate, ratchet_name, goal,
                              start_t=0, end_t=None, coins=None, cost_mult=1.0,
                              no_rotate=False, daily_loss_limit=None,
                              size_after_loss=None, stop_scale=1.0,
                              switch_after_losses=None, switch_coins=None,
                              block_hours=None, record_trades=False,
                              streak_pause_count=None, streak_pause_hours=None,
                              attempt_loss_stop=None, loss_size_step=None,
                              loss_size_min=0.25,
                              leader_recover_after=None,
                              leader_recover_pct=0.01):
    """Continuous contest with immediate restart after a win or a loss.

    A fresh tier-start balance begins at start_t. An attempt ends at target
    (win) or floor (loss). A new attempt starts at once on the next signal.
    The scoreboard keeps attempts, wins, losses, days per win and trade wins
    and losses (closed trades only).

    Optional floor guards (all off by default):
      daily_loss_limit    stop new entries for the rest of a UTC day after
                          this fraction of the tier start is lost.
      size_after_loss     multiply the next trade size after a losing trade.
      stop_scale          multiply the stop distance.
      switch_after_losses switch to the next coin after this many losses.
      switch_coins        ordered coin list for the switch rule.
      block_hours         UTC entry hours to skip.
      record_trades       keep every closed trade and the floor event.
      streak_pause_count  after this many losing trades, pause entries;
      streak_pause_hours  pause length in hours.
      attempt_loss_stop   stop the attempt early when cumulative closed loss
                          reaches this fraction of the tier start.
      loss_size_step      multiply size after each loss; reset on a win;
      loss_size_min       smallest size multiplier.
      leader_recover_after leave the leader coin after this losing streak;
      leader_recover_pct  return after the leader rises this fraction from
                          its low since leaving.
    """
    tier = TIERS[tier_name]
    start_bal = float(tier["start"]); target = float(tier["target"])
    floor = float(tier["floor"]); base_slot = float(tier["slot"])
    n_slots = int(tier["n_slots"]); unit = float(tier["unit"])
    locks = RATCHETS[ratchet_name]
    stop_pct = float(STOP_GRID[stop_idx])
    if switch_coins:
        coin_list = list(switch_coins)
    else:
        coin_list = list(COINS if coins is None else coins)
    end_t = T if end_t is None else min(int(end_t), T)
    start_t = max(0, int(start_t))
    ptr = {c: int(np.searchsorted(entries[c]["t"], start_t)) for c in coin_list}
    wins = 0; losses = 0
    wins_detail = []; losses_detail = []
    win_days = []; loss_days = []
    first_win_attempt = None; first_win_days = None; first_win_worst = None
    first_win_start = None; first_win_end = None
    worst_all = start_bal
    attempt_no = 0; attempt_start = start_t; balance = start_bal
    worst_bal = start_bal; cur_floor = floor; open_pos = []
    attempt_trades = 0; attempt_wins = 0; attempt_losses = 0
    attempt_trade_log = []
    attempt_floor_event = None
    last_trade_loss = False
    consec_losses = 0
    pause_streak = 0
    pause_until = 0
    size_factor = 1.0
    early_stops = 0
    attempt_early_stop = False
    leader_coin = coin_list[0] if (leader_recover_after and len(coin_list) >= 2) else None
    away_from_leader = False
    leader_low = None
    active_coin = (leader_coin if leader_coin else
                   (coin_list[0] if switch_coins else None))
    current_day = None
    day_start_equity = start_bal
    day_blocked = False
    block_hours = set(int(h) for h in (block_hours or []))

    def equity():
        e = balance
        for q in open_pos:
            e += q["notional"] * min(0.0, q["worst_gross"] - q["cost"])
        return e

    def reset(at):
        nonlocal attempt_no, attempt_start, balance, worst_bal, cur_floor
        nonlocal open_pos, attempt_trades, attempt_wins, attempt_losses
        nonlocal attempt_trade_log, attempt_floor_event, last_trade_loss
        nonlocal consec_losses, active_coin, current_day, day_start_equity, day_blocked
        nonlocal pause_streak, pause_until, size_factor, attempt_early_stop
        nonlocal away_from_leader, leader_low
        attempt_no += 1; attempt_start = at; balance = start_bal
        worst_bal = start_bal; cur_floor = floor; open_pos = []
        attempt_trades = 0; attempt_wins = 0; attempt_losses = 0
        attempt_trade_log = []; attempt_floor_event = None
        last_trade_loss = False; consec_losses = 0
        pause_streak = 0; pause_until = 0; size_factor = 1.0
        attempt_early_stop = False
        away_from_leader = False; leader_low = None
        active_coin = (leader_coin if leader_coin else
                       (coin_list[0] if switch_coins else None))
        current_day = None; day_start_equity = start_bal; day_blocked = False

    def log_trade(pos, pnl, at, kind):
        if not record_trades:
            return
        attempt_trade_log.append({
            "coin": pos["coin"], "entry_t": int(pos.get("entry_t", 0)),
            "exit_t": int(at), "entry_hour": int(pos.get("entry_t", 0) % 1440 // 60),
            "exit_hour": int(at % 1440 // 60), "pnl": round(float(pnl), 4),
            "notional": round(float(pos["notional"]), 4),
            "exit_gross": round(float(pos["exit_gross"]), 6),
            "cost": round(float(pos["cost"]), 6),
            "balance_after": round(float(balance), 2), "kind": kind,
        })

    def finish(kind, at):
        nonlocal wins, losses, first_win_attempt, first_win_days, first_win_worst
        nonlocal first_win_start, first_win_end, worst_all, attempt_floor_event
        nonlocal early_stops
        days = max(0.0, (at - attempt_start) / 1440.0)
        worst_all = min(worst_all, worst_bal)
        if kind == "loss" and attempt_floor_event is None:
            attempt_floor_event = {"at": int(at), "balance": round(balance, 2),
                                   "worst_bal": round(worst_bal, 2), "open": []}
        if kind == "loss" and attempt_early_stop:
            early_stops += 1
        rec = {"attempt": attempt_no, "start": attempt_start, "end": at,
               "days": round(days, 4), "worst_bal": round(worst_bal, 2),
               "trades": attempt_trades, "wins": attempt_wins,
               "losses": attempt_losses, "final_bal": round(balance, 2),
               "early_stop": bool(kind == "loss" and attempt_early_stop)}
        if record_trades:
            rec["trades_log"] = list(attempt_trade_log)
            rec["floor_event"] = attempt_floor_event
        if kind == "win":
            wins += 1; win_days.append(days); wins_detail.append(rec)
            if first_win_attempt is None:
                first_win_attempt = attempt_no; first_win_days = days
                first_win_worst = worst_bal; first_win_start = attempt_start
                first_win_end = at
        else:
            losses += 1; loss_days.append(days); losses_detail.append(rec)

    def switch_coin(at):
        nonlocal active_coin, consec_losses
        if not switch_coins or len(switch_coins) < 2:
            return
        idx = switch_coins.index(active_coin)
        active_coin = switch_coins[(idx + 1) % len(switch_coins)]
        ptr[active_coin] = max(ptr[active_coin],
                               int(np.searchsorted(entries[active_coin]["t"], at)))
        consec_losses = 0

    def after_loss(at, coin):
        nonlocal last_trade_loss, consec_losses, pause_streak, pause_until
        nonlocal size_factor, away_from_leader, leader_low, active_coin
        last_trade_loss = True
        consec_losses += 1
        pause_streak += 1
        if loss_size_step:
            size_factor = max(float(loss_size_min),
                              size_factor * float(loss_size_step))
        if (streak_pause_count and streak_pause_hours and
                pause_streak >= int(streak_pause_count)):
            pause_until = max(pause_until,
                              int(at) + int(float(streak_pause_hours) * 60))
            pause_streak = 0
        if leader_recover_after and leader_coin:
            if (coin == leader_coin and not away_from_leader and
                    consec_losses >= int(leader_recover_after)):
                away_from_leader = True
                leader_low = float(D.bars[leader_coin]["C"][min(int(at), T - 1)])
                active_coin = coin_list[1]
                ptr[active_coin] = max(
                    ptr[active_coin],
                    int(np.searchsorted(entries[active_coin]["t"], at)))
                consec_losses = 0
        elif switch_coins and coin == active_coin:
            if switch_after_losses and consec_losses >= int(switch_after_losses):
                switch_coin(at)

    def after_win():
        nonlocal last_trade_loss, consec_losses, pause_streak, size_factor
        last_trade_loss = False; consec_losses = 0
        pause_streak = 0; size_factor = 1.0

    reset(start_t)
    guard = 0
    while guard < 400000:
        guard += 1
        for trig, fl in locks:
            if balance >= start_bal * (1.0 + trig):
                cur_floor = max(cur_floor, start_bal * (1.0 + fl))
        next_t = end_t + 1; next_c = None
        scan = [active_coin] if switch_coins else coin_list
        for c in scan:
            tc = entries[c]["t"]
            if ptr[c] < len(tc) and tc[ptr[c]] < next_t:
                next_t = int(tc[ptr[c]]); next_c = c
        open_pos.sort(key=lambda z: z["exit_time"])
        ex_t = open_pos[0]["exit_time"] if open_pos else end_t + 1
        if ex_t > end_t:
            ex_t = end_t + 1
        if next_c is None and not open_pos:
            break
        if leader_recover_after and leader_coin and away_from_leader:
            check_t = min(next_t if next_c is not None else end_t + 1,
                          ex_t, end_t)
            if check_t <= end_t:
                px = float(D.bars[leader_coin]["C"][min(check_t, T - 1)])
                if leader_low is None or px < leader_low:
                    leader_low = px
                if (leader_low is not None and
                        px >= leader_low * (1.0 + float(leader_recover_pct))):
                    active_coin = leader_coin
                    away_from_leader = False
                    leader_low = None
                    consec_losses = 0
                    ptr[leader_coin] = max(
                        ptr[leader_coin],
                        int(np.searchsorted(entries[leader_coin]["t"], check_t)))
                    continue
        if ex_t <= next_t and open_pos:
            pos = open_pos.pop(0)
            pnl = pos["notional"] * (pos["exit_gross"] - pos["cost"])
            attempt_trades += 1
            if pnl > 0: attempt_wins += 1
            else: attempt_losses += 1
            balance += pnl
            worst_bal = min(worst_bal, balance)
            log_trade(pos, pnl, ex_t, "close")
            if pnl <= 0:
                after_loss(ex_t, pos["coin"])
            else:
                after_win()
            if balance <= cur_floor:
                finish("loss", ex_t); reset(ex_t); continue
            if (attempt_loss_stop and
                    (start_bal - balance) >= float(attempt_loss_stop) * start_bal):
                attempt_early_stop = True
                finish("loss", ex_t); reset(ex_t); continue
            if balance >= target:
                finish("win", ex_t); reset(ex_t); continue
            continue
        c = next_c; i = ptr[c]; ptr[c] += 1
        t = int(entries[c]["t"][i])
        if t >= end_t or t >= T:
            break
        day = t // 1440
        if current_day != day:
            current_day = day
            day_start_equity = equity()
            day_blocked = False
        if daily_loss_limit and not day_blocked:
            if equity() - day_start_equity <= -float(daily_loss_limit) * start_bal:
                day_blocked = True
        if day_blocked:
            continue
        if block_hours and ((t % 1440) // 60) in block_hours:
            continue
        if pause_until and t < pause_until:
            continue
        cost = D.cost[c] * float(cost_mult)
        if not _gate_ok(D, entries, c, i, gate, base_slot, goal, cost):
            continue
        cushion = max(0.0, balance - cur_floor)
        if cushion <= 0:
            finish("loss", t); reset(t); continue
        if risk_mode == "cushion":
            risk_d = float(risk_value) * cushion
            sp = max(0.001, min(0.05, risk_d / base_slot))
            si = int(np.argmin(np.abs(STOP_GRID - sp)))
            notional = base_slot
        elif risk_mode == "dollar":
            risk_d = float(risk_value) * unit
            sp = stop_pct
            notional = min(base_slot, risk_d / sp) if sp > 0 else 0.0
            si = stop_idx
        elif risk_mode == "percent":
            risk_d = float(risk_value) * max(0.0, balance)
            sp = stop_pct
            notional = min(base_slot, risk_d / sp) if sp > 0 else 0.0
            si = stop_idx
        elif risk_mode == "last_shot":
            risk_d = (0.5 if cushion < 0.03 * start_bal else 0.25) * cushion
            # Normalize by tier start, not the fixed $5k base slot, so
            # the same cushion percent picks the same stop percent at
            # every tier (tier 1k is unchanged: start == base_slot).
            sp = max(0.001, min(0.05, risk_d / start_bal))
            si = int(np.argmin(np.abs(STOP_GRID - sp)))
            notional = base_slot
        else:
            continue
        if stop_scale and float(stop_scale) != 1.0:
            sp = max(0.001, min(0.05, sp * float(stop_scale)))
            si = int(np.argmin(np.abs(STOP_GRID - sp)))
            if risk_mode in ("dollar", "percent"):
                notional = min(base_slot, risk_d / sp) if sp > 0 else 0.0
        if size_after_loss and last_trade_loss:
            notional *= float(size_after_loss)
        if size_factor != 1.0:
            notional *= size_factor
        if notional < 1e-6:
            continue
        if len(open_pos) >= n_slots:
            if no_rotate:
                # New rule: do not rotate out a live position for a new
                # signal. Skip the new signal while the slot is full.
                continue
            old = open_pos.pop(0)
            b_old = D.bars[old["coin"]]
            now_px = float(b_old["O"][min(t, T - 1)])
            g_now = now_px / old["px"] - 1.0
            pnl = old["notional"] * (g_now - old["cost"])
            attempt_trades += 1
            if pnl > 0: attempt_wins += 1
            else: attempt_losses += 1
            balance += pnl
            worst_bal = min(worst_bal, balance)
            log_trade(old, pnl, t, "rotate")
            if pnl <= 0:
                after_loss(t, old["coin"])
            else:
                after_win()
            if balance <= cur_floor:
                finish("loss", t); reset(t); continue
            if (attempt_loss_stop and
                    (start_bal - balance) >= float(attempt_loss_stop) * start_bal):
                attempt_early_stop = True
                finish("loss", t); reset(t); continue
            if balance >= target:
                finish("win", t); reset(t); continue
        o = outs[c]
        ex_t_pos = max(int(o["exit_idx"][i, si]), t + 1)
        eg = float(o["exit_gross"][i, si])
        wg = float(o["worst_gross"][i, si])
        pos = dict(coin=c, px=float(entries[c]["px"][i]), entry_t=t,
                   exit_time=ex_t_pos, exit_gross=eg, worst_gross=wg,
                   notional=notional, cost=cost, stop_idx=si)
        open_pos.append(pos)
        wmark = balance
        for q in open_pos:
            wmark += q["notional"] * min(0.0, q["worst_gross"] - q["cost"])
        worst_bal = min(worst_bal, wmark)
        if worst_bal <= cur_floor:
            if record_trades:
                attempt_floor_event = {
                    "at": int(t), "balance": round(balance, 2),
                    "worst_bal": round(worst_bal, 2),
                    "open": [{"coin": q["coin"], "entry_t": int(q.get("entry_t", 0)),
                              "notional": round(float(q["notional"]), 4),
                              "mark_pnl": round(float(q["notional"] * min(0.0, q["worst_gross"] - q["cost"])), 4)}
                             for q in open_pos],
                }
            finish("loss", t); reset(t); continue
    unfinished = bool(open_pos or attempt_trades > 0 or balance != start_bal)
    all_trades = sum(d["trades"] for d in wins_detail + losses_detail)
    all_wins = sum(d["wins"] for d in wins_detail + losses_detail)
    all_losses = sum(d["losses"] for d in wins_detail + losses_detail)
    return dict(
        wins=wins, losses=losses, attempts=wins + losses, unfinished=unfinished,
        unfinished_balance=round(balance, 2) if unfinished else None,
        unfinished_worst_bal=round(worst_bal, 2) if unfinished else None,
        unfinished_trades=attempt_trades if unfinished else 0,
        unfinished_wins_trades=attempt_wins if unfinished else 0,
        unfinished_losses_trades=attempt_losses if unfinished else 0,
        unfinished_trade_log=list(attempt_trade_log) if (unfinished and record_trades) else [],
        win_days=[round(d, 4) for d in win_days],
        loss_days=[round(d, 4) for d in loss_days],
        first_win_attempt=first_win_attempt,
        first_win_days=round(first_win_days, 4) if first_win_days is not None else None,
        first_win_worst_bal=round(first_win_worst, 2) if first_win_worst is not None else None,
        first_win_start_utc=first_win_start, first_win_end_utc=first_win_end,
        best_days=round(min(win_days), 4) if win_days else None,
        median_days=round(float(np.median(win_days)), 4) if win_days else None,
        worst_bal=round(worst_all, 2),
        worst_winning_path=(round(min(d["worst_bal"] for d in wins_detail), 2)
                            if wins_detail else None),
        trades=all_trades, wins_trades=all_wins, losses_trades=all_losses,
        win_rate=float(all_wins / all_trades) if all_trades else 0.0,
        early_stops=early_stops,
        wins_detail=wins_detail[-20:], losses_detail=losses_detail[-20:],
        wins_detail_all=wins_detail, losses_detail_all=losses_detail,
    )


def decode_row(idx):
    axes = [ENTRY_VARIANTS, PUSH_VALUES, GOALS, STOPS, TRAILS, HOLDS,
            PARTIALS, LADDERS, RISKS, FILTERS, FLOOR_LOCKS]
    out = []
    x = int(idx)
    for ax in reversed(axes):
        out.append(x % len(ax)); x //= len(ax)
    out.reverse()
    ei, pi, gi, si, ti, hi, pai, li, ri, fi, fli = out
    fam, p = ENTRY_VARIANTS[ei]
    return dict(
        row_index=int(idx),
        entry_id=ei, family=fam, params=dict(p),
        push_usd=PUSH_VALUES[pi],
        goal=GOALS[gi],
        stop_idx=si, stop=STOPS[si],
        trail=TRAILS[ti],
        hold=HOLDS[hi],
        partial=PARTIALS[pai][0], partial_plan=PARTIALS[pai][1],
        ladder=LADDERS[li][0], ladder_plan=LADDERS[li][1],
        risk_mode=RISKS[ri][0], risk_value=RISKS[ri][1],
        gate=FILTERS[fi],
        floor_lock=FLOOR_LOCKS[fli],
    )


_WORKER_DATA = None


def _init_worker():
    global _WORKER_DATA
    if _WORKER_DATA is None:
        _WORKER_DATA = Data()
    return _WORKER_DATA


def eval_row(D, cfg):
    t0 = time.time()
    out = dict(cfg)
    for tier_name in TIERS:
        only_si = (cfg["stop_idx"] if cfg["risk_mode"] in ("dollar", "percent")
                   else None)
        ent0 = get_entries(D, cfg["family"], cfg["params"], tier_name,
                           cfg["push_usd"])
        nent = sum(len(ent0[c]["t"]) for c in COINS)
        if nent > 6000:
            out[f"tier_{tier_name}"] = dict(
                attempts=123, attempts_detail=[], pass_n=0, pass_rate=0.0,
                median_days=None, best_days=None, worst_bal=None,
                floor_hits=0, mean_final=None, median_final=None,
                dense_skipped=True, entries=nent)
            continue
        ent, outs = get_outcomes(
            D, cfg["family"], cfg["params"], tier_name, cfg["push_usd"],
            cfg["goal"], cfg["trail"], cfg["hold"], cfg["partial"],
            cfg["partial_plan"], cfg["ladder"], cfg["ladder_plan"],
            only_si=only_si)
        st = simulate_tier(D, ent, outs, tier_name, cfg["risk_mode"],
                           cfg["risk_value"], cfg["stop_idx"], cfg["gate"],
                           cfg["floor_lock"], cfg["goal"])
        out[f"tier_{tier_name}"] = st
    out["elapsed_s"] = time.time() - t0
    return out


def sample_rows(k, seed, start=0):
    N = N_STRATEGY
    stride = max(1, int(N * 0.6180339887498949))
    while math.gcd(stride, N) != 1:
        stride += 1
    rows = []
    for j in range(start, start + k):
        rows.append((j * stride + seed) % N)
    seen = set(); res = []
    for r in rows:
        if r not in seen:
            seen.add(r); res.append(r)
    return res


def _worker_task(row):
    D = _init_worker()
    try:
        cfg = decode_row(row)
        res = eval_row(D, cfg)
        D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
        return res
    except Exception as e:
        return dict(row_index=int(row), error=f"{type(e).__name__}: {e}",
                    traceback=traceback.format_exc())
