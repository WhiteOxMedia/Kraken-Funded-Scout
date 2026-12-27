"""Always-on Scout simulator loop + automatic promotion / demotion.

One command starts it. It works through grid shards round after round, reranks
all results, keeps shuffled controls, and promotes only a setting that clears
the bar:
  - passes on the fitting tape
  - passes on unseen days (days >= 93 of the 123-day tape; or 8-month back tape)
  - beats the shuffled control
  - has 100+ trades
Open trades are never changed: only new signals read the new config.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "racer_config.json"
STATE = ROOT / "endless_loop_state.json"
PROMO = ROOT / "promotions.jsonl"
LIVE_CONFIG = Path(r"<SCOUT_REPO>\racer_config.json")
LIVE_BEFORE = Path(r"<SCOUT_REPO>\racer_config_before_round12.json")
TIERS = ("1k", "10k", "25k", "100k")


def _read_jsonl(p):
    out = []
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def _append(p, obj):
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj) + "\n")


def _all_rows():
    rows = []
    for name in ("race_grid_results.jsonl", "race_push_results.jsonl",
                 "race_push_memory_results.jsonl"):
        for r in _read_jsonl(ROOT / name):
            if "tier_1k" in r or "tier_10k" in r:
                r["_source"] = name
                rows.append(r)
    return rows


def _norm_row(r):
    t = "100k" if any(k.startswith("tier_") for k in r) else None
    st = {}
    for ti in TIERS:
        if f"tier_{ti}" in r:
            st[ti] = r[f"tier_{ti}"]
    return st


def _holdout_passes(st):
    """Passes on unseen last 30 days (days 93..122) using stored attempts."""
    n = 0
    for a in st.get("attempts_detail", []) or []:
        if a.get("day", 0) >= 93 and a.get("passed"):
            n += 1
    return n


def _shuffle_map():
    m = {}
    for r in _read_jsonl(ROOT / "race_grid_control.jsonl"):
        m[r.get("row_index")] = r
    return m


def _trades_count(r, tier="1k"):
    st = r.get(f"tier_{tier}", {})
    if st.get("trades_full") is not None:
        return int(st["trades_full"])
    # grid rows: count pushed entries for this row's rule (cached)
    if r.get("_tc") is not None:
        return r["_tc"]
    try:
        import race_grid_core as core
        D = core._init_worker()
        ent = core.get_entries(D, r["family"], r.get("params", {}), tier,
                               r.get("push_usd", 0.1))
        r["_tc"] = sum(len(ent[c]["t"]) for c in ent)
        return r["_tc"]
    except Exception:
        return 0


def check_promotion():
    rows = _all_rows()
    smap = _shuffle_map()
    candidates = []
    for r in rows:
        pn = sum(r.get(f"tier_{t}", {}).get("pass_n", 0) for t in TIERS)
        if pn <= 0:
            continue
        sh = smap.get(r.get("row_index"))
        sh_ok = False
        if sh is not None:
            sh_ok = any(sh.get("real", {}).get(t, {}).get("pass_n", 0) >
                        max([x.get(t, {}).get("pass_n", 0) for x in sh.get("shuffle", [])] or [0])
                        for t in TIERS)
        # unseen holdout from attempts_detail
        unseen = sum(_holdout_passes(r.get(f"tier_{t}", {})) for t in TIERS)
        trade_n = max([_trades_count(r, t) for t in TIERS] or [0])
        fit = pn
        candidates.append((fit, unseen, sh_ok, trade_n, r, sh))
    candidates.sort(key=lambda x: (-x[0], -x[3]))
    # First candidate that clears every bar.
    for fit, unseen, sh_ok, trade_n, r, sh in candidates:
        if fit > 0 and unseen > 0 and sh_ok and trade_n >= 100:
            return dict(r=r, fit=fit, unseen=unseen, sh_ok=sh_ok, trades=trade_n)
    return None


def _setting_from_row(r):
    if r.get("family") == "push_breakout":
        return {
            "family": "push_breakout", "watch": r.get("watch"),
            "watch_params": r.get("watch_params"), "window": r.get("window"),
            "push_usd": r.get("push_usd"), "stop_offset": r.get("stop_offset"),
            "trail_kind": r.get("trail_kind"), "trail_value": r.get("trail_value"),
            "cut_usd": r.get("cut_usd"), "memory_mode": r.get("memory_mode", "on"),
        }
    return {
        "family": r.get("family"), "params": r.get("params", {}),
        "push_usd": r.get("push_usd"), "goal": r.get("goal"),
        "stop": r.get("stop"), "trail": r.get("trail"),
        "hold": r.get("hold"), "partial": r.get("partial"),
        "ladder": r.get("ladder"), "risk_mode": r.get("risk_mode"),
        "risk_value": r.get("risk_value"), "gate": r.get("gate"),
        "floor_lock": r.get("floor_lock"),
    }


def promote_once():
    raise RuntimeError(
        "scout_endless_loop is retired. Overwatch (overwatch_governor.py) "
        "owns promotion and racer_config.json writes.")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    win = check_promotion()
    now = datetime.now(timezone.utc).isoformat()
    if not win:
        rec = {"at": now, "action": "no_change",
               "reason": "no setting cleared all bars (fit pass, unseen pass, beats shuffle, 100+ trades)",
               "active_setting": cfg.get("active_setting")}
        _append(PROMO, rec)
        print("no promotion:", rec["reason"])
        return rec
    r = win["r"]
    new = _setting_from_row(r)
    old = cfg.get("active_setting")
    live_before = None
    if LIVE_CONFIG.exists():
        try:
            live_before = json.loads(LIVE_CONFIG.read_text(encoding="utf-8")).get("active_setting")
        except Exception:
            live_before = None
    else:
        # snapshot: there was no racer config in the live folder; old config is backed up
        LIVE_BEFORE.write_text(json.dumps({"note": "no live racer_config existed before Round 12; old config backed up in sandbox/old_config_backup/live_configs", "active_setting": None}, indent=2), encoding="utf-8")
    live_changed = (live_before != new) or not LIVE_CONFIG.exists()
    if new != old:
        cfg["active_setting"] = new
        cfg["last_promotion"] = {
            "at": now, "row_index": r.get("row_index"),
            "fit_pass_n": win["fit"], "unseen_pass_n": win["unseen"],
            "beats_shuffle": win["sh_ok"], "trades": win["trades"],
            "source": r.get("_source"),
        }
        tmp = CONFIG.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        os.replace(tmp, CONFIG)
    if live_changed:
        # Write the live config only; no live trade files touched.
        shutil.copy2(CONFIG, LIVE_CONFIG)
    rec = {"at": now, "action": "promote" if (new != old or live_changed) else "keep",
           "old_setting": old, "new_setting": new,
           "live_before": live_before, "live_after": new,
           "numbers": {"fit_passes": win["fit"], "unseen_passes": win["unseen"],
                       "beats_shuffled_control": win["sh_ok"],
                       "trades": win["trades"], "row_index": r.get("row_index"),
                       "source": r.get("_source")},
           "note": "Promotion applies to new signals only. Open trades keep their exit plan. Human still taps trades in the app."}
    _append(PROMO, rec)
    print("promotion:", json.dumps(rec)[:500])
    return rec


def cycle(round_no, shard_dir=None):
    """Run one fresh grid shard and one push-family shard, then rerank."""
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {
        "started": datetime.now(timezone.utc).isoformat(), "round": 0, "offset": 336}
    st["round"] = int(st.get("round", 0)) + 1
    st["last_cycle"] = datetime.now(timezone.utc).isoformat()
    off = int(st.get("offset", 336))
    # one parallel grid shard (14 rows) + one push family shard (7 rows)
    try:
        subprocess.run([sys.executable, str(ROOT / "race_grid_run.py"),
                        "--rows", "14", "--offset", str(off), "--workers", "14",
                        "--seed", str(st["round"]), "--out",
                        str(ROOT / "race_grid_results.jsonl")],
                       cwd=str(ROOT), timeout=900, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        st["offset"] = off + 14
    except Exception as e:
        st["last_error"] = str(e)
    try:
        subprocess.run([sys.executable, str(ROOT / "race_push.py"),
                        "--rows", "7", "--offset", str(st["round"] * 7),
                        "--workers", "14", "--out",
                        str(ROOT / "race_push_results.jsonl")],
                       cwd=str(ROOT), timeout=900, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    try:
        subprocess.run([sys.executable, str(ROOT / "race_grid_shuffle.py")],
                       cwd=str(ROOT), timeout=900, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    st["rows_ranked"] = len(_all_rows())
    st["promotion"] = promote_once()
    STATE.write_text(json.dumps(st, indent=2), encoding="utf-8")
    return st


def main():
    print("scout_endless_loop is retired. Run overwatch_governor.py --run; "
          "Overwatch is the one controller and config writer.")
    return 2
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=int, default=10)
    args = ap.parse_args()
    if args.once:
        st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
        st["last_cycle"] = datetime.now(timezone.utc).isoformat()
        st["promotion"] = promote_once()
        st["rows_ranked"] = len(_all_rows())
        STATE.write_text(json.dumps(st, indent=2), encoding="utf-8")
        return
    while True:
        try:
            # wait for new day/tape cursor changes would be read here; for now keep sharding
            cycle(0)
        except Exception as e:
            try:
                st = json.loads(STATE.read_text(encoding="utf-8"))
            except Exception:
                st = {}
            st["last_error"] = str(e)
            st["last_cycle"] = datetime.now(timezone.utc).isoformat()
            STATE.write_text(json.dumps(st, indent=2), encoding="utf-8")
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
