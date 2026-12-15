"""Scout Racer learning loop.

--daily : score the active setting on today's tape, adjust values only inside
          the sweep-proven ranges, write the change and the lesson.
--weekly: re-run the sweep shard on the latest tape, re-score every setting,
          promote rows that still pass, drop rows that stopped passing, update
          the proven ranges, and record what changed and why.
--lessons: turn every sweep attempt (pass or fail) into a lesson record.
"""
import argparse
import copy
import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "racer_config.json"
CHANGES = ROOT / "racer_changes.jsonl"
LESSONS = ROOT / "racer_lessons.jsonl"
DAILY = ROOT / "racer_daily.jsonl"
WEEKLY = ROOT / "racer_weekly.jsonl"
COIN_TIMING = ROOT / "racer_coin_timing.json"
COIN_LESSONS = ROOT / "racer_coin_lessons.jsonl"
PUSH_RESULTS = ROOT / "race_push_memory_results.jsonl"
if not PUSH_RESULTS.exists():
    PUSH_RESULTS = ROOT / "race_push_results.jsonl"

# The Overwatch controller owns racer_config.json. This module can only write
# the setting through the callback that Overwatch installs in its own process.
_WRITE_CALLBACK = None


def _save_config(cfg, reason):
    if _WRITE_CALLBACK is None:
        raise RuntimeError(
            "racer_config.json is written only by overwatch_governor.py. "
            "Run Overwatch, or queue a request with --request daily/weekly.")
    _WRITE_CALLBACK(cfg, reason)


def _load_coin_timing():
    from race_grid import COINS
    doc = load(COIN_TIMING, {})
    for c in COINS:
        doc.setdefault(c, {
            "entry_hours": list(range(24)),
            "thrust_mins": 2, "thrust_move": 0.006,
            "wait_before_entry_min": 0, "trail_width": 0.25,
            "trail_kind": "dollar", "updates": 0,
        })
    return doc


def apply_coin_timing(source, tier="1k"):
    """Per-coin timing lesson: failed signals at the push stop teach the coin
    only -- its entry hour, thrust size, wait before entry and trail width."""
    from datetime import datetime, timezone
    if source in ("daily", "weekly"):
        # Push-memory rows are scored over the whole tape, including the
        # days 92-122 holdout. Do not choose timing changes from them.
        print("coin timing: skipped automatic update (holdout days are score-only)")
        return 0
    rows = []
    if PUSH_RESULTS.exists():
        for line in PUSH_RESULTS.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            if "tier_" + tier in r:
                rows.append(r)
    if not rows:
        print("coin timing: no push results yet")
        return 0
    # best passing push row (or newest if none pass)
    rows.sort(key=lambda r: -sum(r.get(f"tier_{t}", {}).get("pass_n", 0)
                                 for t in ("1k", "10k", "25k", "100k")))
    best = rows[0]
    tr = best.get(f"tier_{tier}", {})
    fbc = tr.get("failed_by_coin", {}) or {}
    ftm = tr.get("failed_timing", {}) or {}
    timing = _load_coin_timing()
    n_changed = 0
    for coin, count in fbc.items():
        if not count:
            continue
        before = copy.deepcopy(timing.get(coin, {}))
        cur = timing.setdefault(coin, before)
        info = ftm.get(coin, {})
        hours = info.get("hours", {})
        worst_hour = None
        allowed = set(int(h) for h in cur.get("entry_hours", []))
        if hours:
            eligible = [(int(h), int(c)) for h, c in hours.items()
                        if int(h) in allowed]
            if eligible:
                worst_hour = max(eligible, key=lambda kv: kv[1])[0]
        changes = []
        if worst_hour is not None and worst_hour in allowed and len(allowed) > 4:
            cur["entry_hours"] = [h for h in cur["entry_hours"] if h != worst_hour]
            changes.append(f"removed failing hour {worst_hour} from {coin} entry hours")
        new_mins = min(60, int(cur.get("thrust_mins", 2)) + 1)
        if new_mins != cur.get("thrust_mins"):
            cur["thrust_mins"] = new_mins
            changes.append(f"thrust lookback {before.get('thrust_mins')} -> {new_mins} min")
        new_mv = round(min(0.10, float(cur.get("thrust_move", 0.006)) * 1.15), 6)
        if new_mv != cur.get("thrust_move"):
            cur["thrust_move"] = new_mv
            changes.append(f"thrust size {before.get('thrust_move')} -> {new_mv}")
        new_wait = min(240, int(cur.get("wait_before_entry_min", 0)) + 5)
        if new_wait != cur.get("wait_before_entry_min"):
            cur["wait_before_entry_min"] = new_wait
            changes.append(f"wait before entry {before.get('wait_before_entry_min')} -> {new_wait} min")
        tw = float(cur.get("trail_width", 0.25))
        new_tw = round(tw * 0.85, 5)
        if new_tw != tw:
            cur["trail_width"] = new_tw
            changes.append(f"trail giveback {tw} -> {new_tw} (tighter)")
        cur["updates"] = int(cur.get("updates", 0)) + 1
        cur["last_failed"] = {"at": datetime.now(timezone.utc).isoformat(),
                              "tier": tier, "failed_count": count,
                              "hours": hours,
                              "median_minutes_after_signal": info.get("median_minutes_after_signal"),
                              "source_row": best.get("row_index")}
        rec = {"kind": "coin_timing_lesson", "at": datetime.now(timezone.utc).isoformat(),
               "source": source, "tier": tier, "coin": coin,
               "failed_count": count, "failed_hours": hours,
               "median_minutes_after_signal": info.get("median_minutes_after_signal"),
               "before": before, "after": cur, "changes": changes,
               "rule_row": best.get("row_index")}
        append(COIN_LESSONS, rec)
        append(CHANGES, dict(rec, action="coin_timing_adjust"))
        n_changed += 1
    save_json(COIN_TIMING, timing)
    print(f"coin timing: adjusted {n_changed} coins from row {best.get('row_index')}")
    return n_changed


def load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return copy.deepcopy(default)


def save_json(path, doc):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def append(path, row):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def _cfg_for_eval(setting):
    import race_grid as rg
    stops = list(rg.STOP_GRID)
    stop = float(setting.get("stop", 0.004))
    si = min(range(len(stops)), key=lambda i: abs(stops[i] - stop))
    partials = {n: p for n, p in rg.PARTIALS}
    ladders = {n: p for n, p in rg.LADDERS}
    pn = setting.get("partial", "none")
    ln = setting.get("ladder", "none")
    return dict(
        row_index=-1, entry_id=-1, family=setting["family"],
        params=dict(setting.get("params", {})),
        push_usd=float(setting.get("push_usd", 0.10)),
        goal=setting.get("goal"), stop_idx=si, stop=stop,
        trail=setting.get("trail"), hold=int(setting.get("hold", 1440)),
        partial=pn, partial_plan=partials.get(pn),
        ladder=ln, ladder_plan=ladders.get(ln, []),
        risk_mode=setting.get("risk_mode", "cushion"),
        risk_value=float(setting.get("risk_value", 0.25)),
        gate=setting.get("gate", "none"),
        floor_lock=setting.get("floor_lock", "anthony"),
        no_rotate=bool(setting.get("no_rotate", False)),
        coin_rule=setting.get("coin_rule"),
        streak_pause_count=setting.get("streak_pause_count"),
        streak_pause_hours=setting.get("streak_pause_hours"),
        attempt_loss_stop=setting.get("attempt_loss_stop"),
        loss_size_step=setting.get("loss_size_step"),
        loss_size_min=float(setting.get("loss_size_min", 0.25)),
        leader_recover_after=setting.get("leader_recover_after"),
        leader_recover_pct=float(setting.get("leader_recover_pct", 0.01)),
    )


def contest_rank(tiers):
    """Tier-1 contest rank. Pass first, then fastest best day count, then
    fewer attempts to first pass, then more passing starts, then median days,
    then worst balance."""
    t = tiers.get("1k") or {}
    pass_n = int(t.get("pass_n") or 0)
    best = t.get("best_days")
    med = t.get("median_days")
    first = t.get("first_pass_attempt")
    wb = t.get("worst_bal")
    return (1 if pass_n > 0 else 0,
            -(float(best) if best is not None else 1e9),
            -(float(first) if first is not None else 1e9),
            pass_n,
            float(t.get("win_rate") or 0.0),
            -(float(med) if med is not None else 1e9),
            float(wb) if wb is not None else -1e18)


def score_setting(setting):
    """Score only learn days 0-61 and tune days 62-91.

    Days 92-122 are the holdout. Daily/weekly parameter tuning must not read
    them, so this returns tune-window scores in the old summary shape.
    """
    import race_split as sp
    tier_scores = {}
    for t in ("1k", "10k", "25k", "100k"):
        U = sp.split_setting(setting, t).get("unseen") or {}
        tier_scores[t] = {
            "pass_n": int(U.get("wins") or 0),
            "attempts": U.get("attempts"),
            "wins": U.get("wins"), "losses": U.get("losses"),
            "win_rate": U.get("win_rate"),
            "best_days": U.get("best_days"), "median_days": U.get("median_days"),
            "worst_bal": U.get("worst_bal_all"),
            "worst_passing_bal": U.get("worst_winning_path"),
            "first_pass_attempt": U.get("first_win_attempt"),
            "trades": U.get("trades"),
            "wins_trades": U.get("trade_wins"), "losses_trades": U.get("trade_losses"),
            "window": [sp.LEARN_END, sp.TUNE_END],
        }
    total_pass = sum(v["pass_n"] for v in tier_scores.values())
    worst_vals = [v.get("worst_bal") for v in tier_scores.values()
                  if v.get("worst_bal") is not None]
    best_worst = max(worst_vals) if worst_vals else -1e18
    return tier_scores, total_pass, best_worst


def score_contest(setting, tiers=("1k", "10k", "25k", "100k")):
    """Sequential contest scoreboard with immediate restart after win/loss."""
    import race_grid_core as core
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    ec = _cfg_for_eval(setting)
    out = {}
    for tier in tiers:
        only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
        ent, outs = core.get_outcomes(
            D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
            ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
            ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
        coins = None
        if ec.get("coin_rule") == "learned_leader":
            import race_split as _sp
            leader, _ = _sp.learned_leader(setting, tier)
            if leader:
                coins = [leader]
        out[tier] = core.simulate_contest_sequence(
            D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            no_rotate=bool(ec.get("no_rotate", False)), coins=coins,
            streak_pause_count=ec.get("streak_pause_count"),
            streak_pause_hours=ec.get("streak_pause_hours"),
            attempt_loss_stop=ec.get("attempt_loss_stop"),
            loss_size_step=ec.get("loss_size_step"),
            loss_size_min=ec.get("loss_size_min", 0.25),
            leader_recover_after=ec.get("leader_recover_after"),
            leader_recover_pct=ec.get("leader_recover_pct", 0.01))
    return out


def daily():
    cfg = load(CONFIG, {})
    proven = cfg.get("proven_ranges", {})
    cur = cfg.get("active_setting")
    if not cur:
        append(DAILY, {"at": datetime.now(timezone.utc).isoformat(),
                       "status": "no_active_setting",
                       "note": "No setting passed the weekly re-run. Waiting for promotion."})
        print("daily: no active setting (dropped by weekly); nothing to adjust")
        return 0
    market = {}
    try:
        import racer
        market = racer.market_context()
    except Exception as e:
        market = {"error": str(e)}
    t0 = time.time()
    try:
        base_scores, base_pass, base_worst = score_setting(cur)
    except Exception as e:
        row = {"at": datetime.now(timezone.utc).isoformat(), "status": "score_error",
               "error": str(e), "market": market, "setting": cur}
        append(DAILY, row)
        print("daily score error:", e)
        return 1
    # Bounded adjustments inside ALL proven ranges named by the config note.
    # The old daily only tried goal/stop/hold; trail, push_usd and risk_value
    # were named in proven_ranges but stuck.  Wire them to the same score test.
    import race_grid as rg
    old_setting = copy.deepcopy(cur)
    cur_pass, cur_worst = base_pass, base_worst
    cur_scores = base_scores
    cur_rank = contest_rank(base_scores)
    changes = []
    fields = ["goal", "stop", "hold", "trail", "push_usd", "risk_value"]
    for key in fields:
        if key == "risk_value":
            pr = proven.get("risk_value")
            bounds = pr.get(cur.get("risk_mode")) if isinstance(pr, dict) else None
            if not bounds:
                continue
            vals = sorted({float(v) for mode, v in rg.RISKS
                           if mode == cur.get("risk_mode") and bounds[0] <= float(v) <= bounds[1]})
            cand_vals = [v for v in vals if abs(v - float(cur.get(key, 0))) > 1e-12]
        else:
            bounds = proven.get(key) if isinstance(proven.get(key), list) else None
            if not bounds:
                continue
            lo, hi = bounds
            if key in ("goal", "stop", "hold"):
                step = {"goal": 0.005, "stop": 0.001, "hold": 60}[key]
                v = cur.get(key)
                if v is None:
                    continue
                cand_vals = [round(v + d, 6) for d in (-step, step) if lo <= v + d <= hi]
            elif key == "trail":
                cand_vals = sorted({float(v) for v in rg.TRAILS
                                    if v is not None and lo <= float(v) <= hi})
            elif key == "push_usd":
                cand_vals = sorted({float(v) for v in rg.PUSH_VALUES if lo <= float(v) <= hi})
            else:
                continue
        if not cand_vals:
            continue
        cur_val = cur.get(key)
        cand_vals = sorted(cand_vals, key=lambda v: abs(float(v) - float(cur_val if cur_val is not None else 0)))[:3]
        best = None
        for nv in cand_vals:
            if cur_val is not None and abs(float(nv) - float(cur_val)) < 1e-12:
                continue
            cand = copy.deepcopy(cur)
            cand[key] = nv
            try:
                sc, ps, wb = score_setting(cand)
            except Exception:
                continue
            cand_rank = contest_rank(sc)
            if cand_rank > cur_rank:
                if best is None or cand_rank > best[5]:
                    best = (nv, ps, wb, cand, sc, cand_rank)
        if best is not None:
            nv, ps, wb, cand, sc, best_rank = best
            t1_old = cur_scores.get("1k", {})
            t1_new = sc.get("1k", {})
            changes.append({
                "field": key, "from": cur_val, "to": nv,
                "reason": (f"tier-1 contest improved inside proven range {bounds}: "
                           f"passes {t1_old.get('pass_n')} -> {t1_new.get('pass_n')}, "
                           f"best days {t1_old.get('best_days')} -> {t1_new.get('best_days')}; "
                           f"all-tier pass_n {cur_pass} -> {ps}"),
                "pass_n_before": cur_pass, "pass_n_after": ps,
                "worst_bal_before": round(cur_worst, 2), "worst_bal_after": round(wb, 2),
                "tier1_before": {k: t1_old.get(k) for k in
                                 ("pass_n", "best_days", "median_days", "worst_bal",
                                  "worst_passing_bal", "first_pass_attempt")},
                "tier1_after": {k: t1_new.get(k) for k in
                                ("pass_n", "best_days", "median_days", "worst_bal",
                                 "worst_passing_bal", "first_pass_attempt")},
            })
            cur = cand; cur_pass, cur_worst = ps, wb; cur_scores = sc; cur_rank = best_rank
    changed = bool(changes)
    reason = "daily score improved inside proven ranges"
    if changed:
        reason = "daily score improved inside proven ranges: " + "; ".join(
            f"{c['field']} {c['from']} -> {c['to']}" for c in changes)
        cfg["active_setting"] = cur
        cfg["last_change"] = {"at": datetime.now(timezone.utc).isoformat(),
                              "from": old_setting, "to": cur, "reason": reason,
                              "changes": changes, "pass_n": cur_pass,
                              "worst_bal": cur_worst,
                              "tier1_contest": {k: cur_scores.get("1k", {}).get(k) for k in
                                                ("pass_n", "best_days", "median_days",
                                                 "worst_bal", "worst_passing_bal",
                                                 "first_pass_attempt")}}
        _save_config(cfg, reason)
        append(CHANGES, cfg["last_change"])
    lesson = {
        "kind": "daily_lesson", "at": datetime.now(timezone.utc).isoformat(),
        "market": market, "setting_used": old_setting,
        "score": base_scores, "pass_n_total": base_pass,
        "changed": changed, "changes": changes,
        "new_setting": cfg["active_setting"],
        "pass_n_after": cur_pass, "worst_bal_after": cur_worst,
        "elapsed_s": round(time.time() - t0, 2),
        "note": "Daily lesson. Values move only inside ranges proven by the sweep.",
    }
    append(DAILY, lesson)
    append(LESSONS, lesson)
    # Per-coin failed-signal timing lesson (coin-specific only).
    apply_coin_timing("daily", "1k")
    print(f"daily done: pass_n={base_pass} changed={changed} elapsed={time.time()-t0:.1f}s")
    return 0


def weekly():
    cfg = load(CONFIG, {})
    week = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out_path = ROOT / f"race_grid_weekly_{week}.jsonl"
    cmd = [sys.executable, str(ROOT / "race_grid_run.py"),
           "--rows", "14", "--workers", "14", "--seed",
           str(int(datetime.now(timezone.utc).strftime("%Y%W"))),
           "--days", "92", "--out", str(out_path)]
    t0 = time.time()
    try:
        subprocess.run(cmd, cwd=str(ROOT), timeout=900, check=False)
    except Exception as e:
        append(WEEKLY, {"at": datetime.now(timezone.utc).isoformat(),
                        "status": "sweep_error", "error": str(e)})
    # Re-score only this week's front-tape shard. The main table contains
    # older rows that were measured on days 92-122; using them for a choice
    # would read the holdout. The front shard is days 0-91 only.
    if not out_path.exists():
        append(WEEKLY, {"at": datetime.now(timezone.utc).isoformat(),
                        "status": "sweep_missing",
                        "error": f"no front-tape shard at {out_path.name}"})
        print("weekly stopped: the front-tape shard was not written")
        return 1
    files = [out_path]
    rows = []
    for fp in files:
        if not fp.exists():
            continue
        for line in fp.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            if "tier_1k" in r:
                rows.append(r)
    passed = []
    for r in rows:
        pn = sum(r.get(f"tier_{t}", {}).get("pass_n", 0) for t in ("1k", "10k", "25k", "100k"))
        if pn > 0:
            passed.append((pn, r))
    passed.sort(key=lambda x: -x[0])
    cfg = load(CONFIG, {})
    changes = []
    old_active = cfg.get("active_setting")
    try:
        _, active_pass, active_worst = score_setting(old_active) if old_active else ({}, 0, 0)
    except Exception:
        active_pass, active_worst = 0, 0
    if passed:
        best_pn, best = passed[0]
        old = cfg.get("active_setting", {})
        if old_active and active_pass >= best_pn:
            changes.append({"at": datetime.now(timezone.utc).isoformat(),
                            "action": "keep", "setting": old,
                            "pass_n": active_pass, "worst_bal": active_worst,
                            "reason": ("current daily-tuned setting still matches or beats "
                                       f"the sweep rows on latest tape ({active_pass} passes vs {best_pn})")})
        else:
            new = {
                "family": best["family"], "params": best.get("params", {}),
                "push_usd": best.get("push_usd"), "goal": best.get("goal"),
                "stop": best.get("stop"), "trail": best.get("trail"),
                "hold": best.get("hold"), "partial": best.get("partial"),
                "ladder": best.get("ladder"), "risk_mode": best.get("risk_mode"),
                "risk_value": best.get("risk_value"), "gate": best.get("gate"),
                "floor_lock": best.get("floor_lock"),
            }
            if new != old:
                cfg["active_setting"] = new
                changes.append({"at": datetime.now(timezone.utc).isoformat(),
                                "action": "promote", "from": old, "to": new,
                                "pass_n": best_pn, "reason": "still passes on re-run"})
        # Update EVERY proven range named in config: goal, stop, hold,
        # trail, push_usd, risk_value, families.
        goals = [r["goal"] for _, r in passed if r.get("goal") is not None]
        stops = [r["stop"] for _, r in passed if r.get("stop") is not None]
        holds = [r["hold"] for _, r in passed if r.get("hold") is not None]
        pr = cfg.setdefault("proven_ranges", {})
        if goals:
            pr["goal"] = [min(goals), max(goals)]
        if stops:
            pr["stop"] = [min(stops), max(stops)]
        if holds:
            pr["hold"] = [min(holds), max(holds)]
        trails = [r["trail"] for _, r in passed if r.get("trail") is not None]
        if trails:
            pr["trail"] = [min(trails), max(trails)]
        pushes = [r["push_usd"] for _, r in passed if r.get("push_usd") is not None]
        if pushes:
            pr["push_usd"] = [min(pushes), max(pushes)]
        risks = {}
        for _, r in passed:
            mode = r.get("risk_mode")
            val = r.get("risk_value")
            if mode and val is not None:
                risks.setdefault(mode, []).append(float(val))
        if risks:
            pr["risk_value"] = {m: [min(v), max(v)] for m, v in risks.items()}
        pr["families"] = sorted(set(r["family"] for _, r in passed)) or pr.get("families", [])
        pr["last_week_passed_rows"] = len(passed)
    else:
        old = cfg.get("active_setting")
        try:
            _, act_pass, _ = score_setting(old) if old else ({}, 0, 0)
        except Exception:
            act_pass = 0
        if old and act_pass > 0:
            changes.append({"at": datetime.now(timezone.utc).isoformat(),
                            "action": "keep", "setting": old, "pass_n": act_pass,
                            "reason": "direct score still passes on latest tape"})
        else:
            cfg["paused_setting"] = old
            cfg["active_setting"] = None
            changes.append({"at": datetime.now(timezone.utc).isoformat(),
                            "action": "drop", "from": old,
                            "reason": "stopped passing on this week's re-run; dropped out"})
        cfg.setdefault("proven_ranges", {})["last_week_passed_rows"] = 0
    _save_config(cfg, "weekly re-run / promotion or demotion")
    for c in changes:
        append(CHANGES, c)
    rec = {"kind": "weekly_lesson", "at": datetime.now(timezone.utc).isoformat(),
           "rows_scored": len(rows), "passing_rows": len(passed),
           "changes": changes, "new_setting": cfg.get("active_setting"),
           "elapsed_s": round(time.time() - t0, 2)}
    append(WEEKLY, rec)
    append(LESSONS, rec)
    apply_coin_timing("weekly", "1k")
    print(f"weekly done: rows={len(rows)} passing={len(passed)} changes={len(changes)}")
    return 0


def expand_lessons():
    """Write one lesson per contest attempt from the saved sweep table."""
    import numpy as np
    z = np.load(ROOT / "race_bars.npz")
    btc = z["BTCUSD_C"]
    day_ret = {}
    for d in range(123):
        a = btc[d * 1440:(d + 1) * 1440]
        day_ret[d] = float(a[-1] / a[0] - 1.0)
    n = 0
    src = ROOT / "race_grid_results.jsonl"
    if not src.exists():
        print("no sweep results yet")
        return 1
    rows = []
    for line in src.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        if "tier_1k" in r:
            rows.append(r)
    pass_map = {}
    for r in rows:
        for t in ("1k", "10k", "25k", "100k"):
            tr = r.get(f"tier_{t}", {})
            for a in tr.get("attempts_detail", []):
                if a.get("passed"):
                    pass_map.setdefault((t, a.get("day")), {
                        "row_index": r.get("row_index"), "family": r.get("family"),
                        "goal": r.get("goal"), "stop": r.get("stop"),
                        "hold": r.get("hold"), "pass_day": a.get("pass_day")})
    with (ROOT / "racer_sweep_lessons.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            rule = {k: r.get(k) for k in ("row_index", "family", "params", "push_usd",
                                          "goal", "stop", "trail", "hold", "partial",
                                          "ladder", "risk_mode", "risk_value", "gate",
                                          "floor_lock")}
            for t in ("1k", "10k", "25k", "100k"):
                tr = r.get(f"tier_{t}", {})
                for a in tr.get("attempts_detail", []):
                    key = (t, a.get("day"))
                    wwp = pass_map.get(key) if not a.get("passed") else {
                        "same_rule_passed": True}
                    lesson = {
                        "kind": "attempt_lesson",
                        "tier": t, "start_day": a.get("day"),
                        "market": {"btc_day_return": round(day_ret.get(a.get("day"), 0.0), 5)},
                        "rule": rule,
                        "result": {k: a.get(k) for k in ("passed", "pass_day",
                                                         "worst_bal", "floor_hit",
                                                         "final_bal")},
                        "what_would_have_passed": wwp,
                    }
                    f.write(json.dumps(lesson) + "\n"); n += 1
    print(f"wrote {n} attempt lessons to racer_sweep_lessons.jsonl")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--daily", action="store_true")
    ap.add_argument("--weekly", action="store_true")
    ap.add_argument("--lessons", action="store_true")
    ap.add_argument("--coin-timing", action="store_true")
    args = ap.parse_args()
    if args.daily:
        return daily()
    if args.weekly:
        return weekly()
    if args.lessons:
        return expand_lessons()
    if args.coin_timing:
        apply_coin_timing("manual", "1k")
        return 0
    print("use --daily, --weekly or --lessons")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
