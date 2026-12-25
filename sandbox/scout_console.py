"""Scout console rebuilt for Overwatch and readable for Anthony.

GET /            short readable HTML page
GET /state.json  short machine-readable state:
                 job_running, last_result, current_config, contest_scoreboard,
                 top_candidates, tier_progress, recent_log, generated_at
"""
import json
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIERS = ["1k", "10k", "25k", "100k"]
WEEKLY_REPORT_FORMAT = "scout_dream_report_v1"
SEQUENCE_TESTS = [
    ("S1", "Gate before pick vs pick before gate"),
    ("S2", "Coin memory before pick vs after pick"),
    ("S3", "Same-bar exit order: stop-first, goal-first, trail-first, time-first"),
    ("S4", "Push to paper buy timing: current fill, same-bar close, next bar open, +60s"),
    ("S5", "Floor and fee reserve check before pick vs after pick"),
    ("S6", "Overwatch tune cadence: each trade, daily, weekly"),
    ("S7", "Push chain order: generate, validate, deliver, ledger write, console"),
    ("S8", "Shuffled control for the best sequence"),
]
TIER_LABEL = {"1k": "$1,000", "10k": "$10,000", "25k": "$25,000", "100k": "$100,000"}
OVERWATCH_RESULTS_FILE = "overwatch_results.json"
DAILY_CALIBRATION_FILE = "daily_calibration_result.json"
FRESH_HOLDOUT_META = "race_tape_holdout_2026_12_21.json"
FRESH_HOLDOUT_FREEZE = "holdout_fresh_freeze.json"
AVAX_DIP_BOOK_KEY = "watchpath_avax_dip_w15_x2p5_p0p625_g12_s2_h90_cushion"
AVAX_DIP_TALLY_FILE = f"paper_forward_{AVAX_DIP_BOOK_KEY}_tally.json"
FAST_BOOK_KEY = "watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180"
FAST_TALLY_FILE = f"paper_forward_{FAST_BOOK_KEY}_tally.json"
FAST_ZEC_BOOK_KEY = "watchpath_fast_zec_w24_x2p5_g1p5_s1_h180"
FAST_ZEC_TALLY_FILE = f"paper_forward_{FAST_ZEC_BOOK_KEY}_tally.json"


def _read_json(name, default=None):
    try:
        return json.loads((ROOT / name).read_text(encoding="utf-8"))
    except Exception:
        return {} if default is None else default


def _read_jsonl(name, n=10):
    p = ROOT / name
    if not p.exists():
        return []
    rows = []
    try:
        size = p.stat().st_size
        with p.open("r", encoding="utf-8", errors="ignore") as f:
            if size > 1048576:
                f.seek(size - 1048576)
                data = f.read()
                _head, sep, rest = data.partition("\n")
                lines = rest.splitlines() if sep else data.splitlines()
            else:
                lines = f.read().splitlines()
        for line in lines:
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
        return rows[-n:]
    except Exception:
        return []


def _read_state():
    for _ in range(10):
        try:
            return json.loads((ROOT / "overwatch_state.json").read_text(encoding="utf-8"))
        except Exception:
            time.sleep(0.02)
    return {}


def _top_candidates(n=10):
    p = ROOT / "overwatch.log"
    if not p.exists():
        return []
    try:
        size = p.stat().st_size
        with p.open("r", encoding="utf-8", errors="ignore") as f:
            if size > 400000:
                f.seek(size - 400000)
            lines = f.readlines()
    except Exception:
        return []
    rows = []
    for line in lines:
        if "contest_candidate" not in line:
            continue
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get("event") != "contest_candidate":
            continue
        rows.append({
            "at": e.get("at"), "round": e.get("round"),
            "field": e.get("field"), "value": e.get("value"),
            "pass_n": e.get("pass_n"), "best_days": e.get("best_days"),
            "median_days": e.get("median_days"),
            "first_pass_attempt": e.get("first_pass_attempt"),
            "worst_bal": e.get("worst_bal"),
            "worst_passing_bal": e.get("worst_passing_bal"),
        })
    def key(r):
        return (1 if r.get("pass_n") else 0,
                -(r.get("best_days") if r.get("best_days") is not None else 1e9),
                -(r.get("first_pass_attempt") or 1e9),
                -(r.get("pass_n") or 0))
    rows.sort(key=key)
    return rows[:n]


def _scout_record():
    """Read the Scout's own append-only push ledger (never inferred trades)."""
    try:
        import scout_trade_ledger as _stl
        return _stl.summary()
    except Exception as exc:
        return {
            "label": "Scout's own record",
            "source": "Scout's own pushes only (append-only ledger; no tap or inferred trade)",
            "ledger_file": None,
            "complete_from": None,
            "note": "No backfill. The record is complete from the first Scout push onward.",
            "open_trade": None, "closed_trades": 0, "win_rate": 0.0,
            "paths": [], "path_count": 0, "attempts": 0,
            "worst_balance": None, "days_to_12pct": None,
            "days_to_12pct_display": "unavailable",
            "error": str(exc),
        }


def _rule_suspend():
    """Current rule suspension file (live root first, then sandbox)."""
    for p in (Path(r"C:/Users/birds/Workspace/kraken_scout/racer_suspend.json"),
              ROOT / "racer_suspend.json"):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(doc, dict) and doc.get("suspended"):
                return doc
        except Exception:
            pass
    return None


def _back_tape():
    """Back tape metadata + strict-unseen score, if present."""
    meta = _read_json("race_tape_back.json", {})
    score = _read_json("back_tape_score.json", {})
    if not meta:
        return {"ready": False, "reason": "race_tape_back.json missing"}
    tiers = {}
    for t in TIERS:
        st = (((score.get("tiers") or {}).get(t) or {})
              .get("unseen_jan1_aug12") or {})
        tiers[t] = {k: st.get(k) for k in (
            "starts", "paths", "wins", "losses", "floor_hits", "trades",
            "trade_wins", "trade_win_rate", "path_win_rate", "worst_bal")}
    return {
        "ready": True,
        "file": meta.get("file"),
        "t0_iso": meta.get("t0_iso"), "end_iso": meta.get("end_iso"),
        "days": meta.get("days"), "unseen_days": meta.get("unseen_days"),
        "overlap_days": meta.get("overlap_days"),
        "strict_unseen": "1 Jan - 12 Aug (224 start days)",
        "read_days_92_122": False,
        "score_available": bool(score),
        "score_setting_matches": bool(score.get("setting") ==
                                      (_read_json("racer_config.json", {})
                                       .get("active_setting"))),
        "tiers": tiers,
    }


def _hump_console():
    """Hump theory and per-coin champion state for the Scout console."""
    models = _read_json("coin_prediction_models.json", {})
    scan = _read_json("coin_hump_picker_2026_12_21.json", {})
    rows = []
    for pair, c in (scan.get("coins") or {}).items():
        ff = (c.get("fees") or {}).get("funded") or {}
        sf = (c.get("fees") or {}).get("spot") or {}
        ft = ff.get("test") or {}
        st = sf.get("test") or {}
        rows.append({
            "coin": pair, "group": c.get("group"),
            "greenlight": bool(c.get("greenlight")),
            "funded_threshold": ff.get("threshold_label"),
            "funded_test_n": ft.get("n"),
            "funded_test_net": ft.get("net_usd"),
            "funded_median_hump_pct": ft.get("median_hump_pct"),
            "funded_low_to_peak_min": ft.get("median_low_to_peak_min"),
            "funded_low_to_exit_min": ft.get("median_low_to_exit_min"),
            "funded_months": f"{ff.get('positive_months_count_full', 0)}/{c.get('months_available', 0)}",
            "spot_threshold": sf.get("threshold_label"),
            "spot_test_n": st.get("n"),
            "spot_test_net": st.get("net_usd"),
            "spot_median_hump_pct": st.get("median_hump_pct"),
            "spot_low_to_peak_min": st.get("median_low_to_peak_min"),
            "spot_low_to_exit_min": st.get("median_low_to_exit_min"),
        })
    tune = _read_json("split_tune_result.json", {})
    sim_rows = []
    for rank, x in enumerate(tune.get("top") or [], 1):
        s = x.get("setting") or {}
        if s.get("family") != "hump":
            continue
        l = x.get("learned") or {}
        u = x.get("unseen") or {}
        sim_rows.append({
            "rank": rank, "threshold": (s.get("params") or {}).get("threshold"),
            "goal": s.get("goal"), "hold": s.get("hold"),
            "settings": s,
            "learned_wins": l.get("wins"), "learned_trades": l.get("trades"),
            "learned_win_rate": l.get("win_rate"),
            "tune_wins": u.get("wins"), "tune_trades": u.get("trades"),
            "tune_win_rate": u.get("win_rate"), "tune_best_days": u.get("best_days"),
        })
    return {
        "available": bool(scan),
        "source": "coin_hump_picker_2026_12_21.json",
        "simulation": {
            "result_at": tune.get("generated_at"),
            "cache_size": tune.get("cache_size"),
            "top_hump": sim_rows,
            "best_hump": sim_rows[0] if sim_rows else None,
        },
        "simulation_family": "hump",
        "simulator": "race_grid.py",
        "tuner": "race_split_tune.py",
        "live_sim": "racer_live.py",
        "greenlit": scan.get("greenlit_coins") or [],
        "greenlit_count": scan.get("greenlit_count", 0),
        "champion_rule": models.get("champion_rule"),
        "models": models.get("models") or {},
        "coins": rows,
    }


def _count_jsonl(name):
    p = ROOT / name
    if not p.exists():
        return 0
    try:
        with p.open("r", encoding="utf-8", errors="ignore") as f:
            return sum(1 for line in f if line.strip())
    except Exception:
        return 0


def _money(v):
    if isinstance(v, (int, float)):
        return f"${v:,.2f}"
    return "n/a"


def _pct(v):
    if isinstance(v, (int, float)):
        return f"{v * 100:.1f}%"
    return "n/a"


def _active_text(cfg):
    if not isinstance(cfg, dict) or not cfg:
        return "none"
    p = cfg.get("params") or {}
    bits = [str(cfg.get("family") or "?")]
    if "mins" in p or "mv" in p:
        bits.append(f"{p.get('mins')}m move {p.get('mv')}")
    if "threshold" in p:
        bits.append(f"hump threshold {p.get('threshold')}")
    for k in ("goal", "stop", "hold"):
        if cfg.get(k) is not None:
            bits.append(f"{k} {cfg.get(k)}")
    return ", ".join(bits)


def _journal():
    """Scout's own per-trade journal and coin memory (append-only, from own ledger)."""
    try:
        import scout_journal as _sj
        return _sj.summary()
    except Exception as exc:
        return {"ready": False, "error": str(exc), "trades": 0, "closed": 0, "open": 0,
                "coin_count": 0, "lessons": 0, "entries": [], "coins": []}


def _dreams(st):
    """Scout's charter and hopes and dreams, with live progress from state."""
    charter = _read_json("scout_charter.json", {})
    if not isinstance(charter, dict) or not charter.get("dreams"):
        return {"ready": False, "reason": "scout_charter.json missing"}
    rec = st.get("scout_record") or {}
    bt = st.get("back_tape") or {}
    cc = st.get("current_config") or {}
    lock = cc.get("live_rule_lock") or {}
    active = cc.get("active_setting") or {}
    jobs = st.get("job_running") or {}
    last = st.get("last_result") or {}
    lessons = _count_jsonl("racer_lessons.jsonl")
    coin_lessons = _count_jsonl("racer_coin_lessons.jsonl")
    closed = rec.get("closed_trades")
    wins = rec.get("wins")
    losses = rec.get("losses")
    flats = rec.get("flats")
    if flats is None and all(isinstance(x, int) for x in (closed, wins, losses)):
        flats = max(0, closed - wins - losses)
    balance = rec.get("balance")
    worst = rec.get("worst_balance")
    audit_ok = bool((rec.get("audit") or {}).get("ok"))
    paths = rec.get("paths") or []
    live_passes = sum(1 for p in paths if p.get("reached_12pct"))
    lb = _read_json("kraken_funded_leaderboard.json", {})
    items = []
    for src in charter.get("dreams") or []:
        d = dict(src)
        prog = []
        did = d.get("id")
        if did == "first_pass":
            if balance is None:
                status = "waiting"
            elif (float(balance) >= 1120.0 and audit_ok
                  and float(worst if worst is not None else 0) >= 970.0):
                status = "reached"
            else:
                status = "working"
            prog = [
                {"label": "Live paper balance", "value": _money(balance), "target": "$1,120"},
                {"label": "Worst balance (floor kept)", "value": _money(worst), "target": "$970 or more"},
                {"label": "Closed trades", "value": str(closed) if closed is not None else "n/a", "target": None},
                {"label": "Record", "value": (f"{wins or 0} wins / {losses or 0} losses / {flats or 0} flat ({_pct(rec.get('win_rate'))})"
                                              if closed is not None else "no push yet"), "target": None},
                {"label": "Ledger audit", "value": "OK" if audit_ok else "FAIL", "target": "OK"},
            ]
            if balance is None:
                nxt = "Wait for the first Scout push. The record starts at that moment."
            elif not audit_ok:
                nxt = ("Fix the ledger audit first (losses shown, no gaps, math checks). "
                       "Then reach $1,120 without touching $970.")
            elif float(balance) < 1120.0:
                _s = _rule_suspend()
                nxt = ("Hold the floor at $970 and reach $1,120. "
                       + ("Rule 71 is suspended. Scout controls its own console."
                          if _s else "No rule is suspended. Scout controls its own console."))
            else:
                nxt = "First pass reached. Write it in the record and move to the next tier."
        elif did == "four_tiers":
            tiers = bt.get("tiers") or {}
            if not bt.get("ready"):
                status = "waiting"
                nxt = "Back tape is not ready."
            else:
                status = "working" if bt.get("score_setting_matches") else "stale"
                for t in TIERS:
                    r = tiers.get(t) or {}
                    prog.append({"label": f"{TIER_LABEL[t]} strict unseen back tape",
                                 "value": (f"{r.get('wins')} wins / {r.get('paths')} paths; "
                                           f"trade WR {_pct(r.get('trade_win_rate'))}; "
                                           f"{r.get('trades')} trades; worst {_money(r.get('worst_bal'))}"),
                                 "target": None})
                if not bt.get("score_setting_matches"):
                    nxt = "Re-run the strict unseen back score for the active setting."
                else:
                    nxt = ("Prove one tier live forward at 0.08% and 0.12% round-trip cost. "
                           "100k must trade. Days 92-122 are scored only, never used to choose.")
        elif did == "live_proof":
            locked = bool(lock.get("locked"))
            susp = _rule_suspend()
            prog = [
                {"label": "Rule 71 lock", "value": (
                    f"SUSPENDED by {susp.get('by') or 'owner'} at {susp.get('at')} "
                    f"(lock {'LOCKED' if locked else 'open'})"
                    if susp else
                    (f"LOCKED by {lock.get('by')} at {lock.get('at')}" if locked else "open")),
                 "target": "Scout console controls its own rule"},
                {"label": "Active rule", "value": _active_text(active), "target": None},
                {"label": "Live forward closed trades", "value": str(closed if closed is not None else 0),
                 "target": "30 or more"},
                {"label": "Ledger audit", "value": "OK" if audit_ok else "FAIL", "target": "OK"},
            ]
            status = "reached" if (closed or 0) >= 30 and audit_ok else "working"
            if susp:
                nxt = ("Rule 71 is suspended. Scout controls its own console and chooses "
                       "the next tested rule; forward-test one rule at a time with 30+ closed "
                       "trades, positive after fees, audit clean.")
            elif locked:
                nxt = "Keep rule 71 locked. Promote no new active setting until this rule proves itself live."
            else:
                nxt = ("Lock and forward-test one rule at a time: 30+ closed forward trades, "
                       "positive after fees, audit clean.")
        elif did == "own_mind":
            status = "working"
            jn = st.get("journal") or {}
            j_trades = jn.get("trades") or 0
            j_closed = jn.get("closed") or 0
            j_open = jn.get("open") or 0
            j_coins = jn.get("coin_count") or 0
            prog = [
                {"label": "Closed trades", "value": str(closed if closed is not None else "n/a"), "target": None},
                {"label": "Daily/weekly lessons written", "value": str(lessons), "target": None},
                {"label": "Coin lessons written", "value": str(coin_lessons), "target": None},
                {"label": "Trade journal (one lesson per closed trade)",
                 "value": (f"{j_trades} trades ({j_closed} closed, {j_open} open)"
                           if jn.get("ready") else "not ready"),
                 "target": "one entry per closed trade"},
                {"label": "Coin memory (one memory per coin)",
                 "value": (f"{j_coins} coin(s)" if jn.get("ready") else "not ready"),
                 "target": "one memory per coin"},
            ]
            nxt = ("Keep my per-trade journal and coin memory current from my own ledger: "
                   "why I entered, what would prove me wrong, what happened, the exit, "
                   "and the lesson. Overwatch reads them; it does not write them. "
                   "Bring new rule ideas from the Scout console project tests.")
        elif did == "leaderboard":
            rank = lb.get("scout_rank") if isinstance(lb, dict) else None
            prog = [
                {"label": "Verified leaderboard rank", "value": (f"#{rank}" if rank else "not captured"),
                 "target": "verified #1"},
                {"label": "Verified +12% passes in my record", "value": str(live_passes),
                 "target": "1 or more"},
                {"label": "Pass receipt", "value": "date, time, worst balance", "target": None},
            ]
            status = "reached" if rank == 1 else ("working" if rank else "waiting")
            nxt = ("Record every pass with date, time and worst balance. "
                   "Capture a verified Kraken Funded leaderboard source before claiming a rank. No guess.")
        elif did == "community":
            status = "working" if audit_ok else "waiting"
            prog = [
                {"label": "Ledger audit", "value": "OK" if audit_ok else "FAIL", "target": "OK"},
                {"label": "Record complete from", "value": str(rec.get("complete_from") or "no push yet"),
                 "target": None},
                {"label": "Phase", "value": "1 - Scout finds its own mind", "target": None},
            ]
            nxt = ("Make the record audit-clean and show it. Show losses first. "
                   "Memberships and SEO stay in Phase 2, after the trading record is real.")
        else:
            status = "working"
            nxt = ""
        d["status"] = status
        d["progress"] = prog
        d["next"] = nxt
        items.append(d)
    focus = next((d for d in items if d.get("status") == "working"), items[0] if items else {})
    if jobs.get("current_job"):
        now_txt = (f"Overwatch is running {jobs.get('current_job')} "
                   f"(cycle {jobs.get('cycle')}, phase {jobs.get('phase')})")
    elif last.get("job"):
        now_txt = f"Overwatch last finished {last.get('job')} (rc {last.get('rc')})"
    else:
        now_txt = "Overwatch is between cycles"
    ow_focus = st.get("overwatch_dream_focus")
    if not isinstance(ow_focus, dict) or not ow_focus.get("id"):
        ow_focus = None
    if ow_focus:
        focus_txt = (f"Overwatch reports it is working on: {ow_focus.get('title')} "
                     f"(dream read {ow_focus.get('at')})")
    else:
        focus_txt = ("Overwatch has not reported a dream focus yet. "
                     "It starts reporting after its next restart with the new code.")
    return {
        "ready": True,
        "phase": charter.get("phase", 1),
        "phase_name": charter.get("phase_name"),
        "name": charter.get("name") or "Scout",
        "motto": charter.get("motto"),
        "who": charter.get("who"),
        "traits": charter.get("traits") or [],
        "non_negotiables": charter.get("non_negotiables") or [],
        "overwatch_role": charter.get("overwatch_role") or {},
        "phase_2_later": charter.get("phase_2_later") or [],
        "focus": {"id": focus.get("id"), "title": focus.get("title"),
                  "next": focus.get("next"), "overwatch_now": now_txt,
                  "overwatch_focus": ow_focus, "overwatch_focus_txt": focus_txt},
        "items": items,
    }


def _iso_week(now=None):
    """The report week (ISO year-week) and its Monday start date."""
    n = now or datetime.now(timezone.utc)
    cal = n.isocalendar()
    start = n.date() - timedelta(days=n.weekday())
    return f"{cal[0]}-W{cal[1]:02d}", start.isoformat()


def _sequence_status():
    """Built/open sequence tests from the strict unseen back result (read-only)."""
    res = _read_json("sweep_out/sequence_s3_s4_back_result.json", {})
    tests = res.get("tests") if isinstance(res.get("tests"), dict) else {}
    done, open_tests = [], []
    for tid, question in SEQUENCE_TESTS:
        t = tests.get(tid)
        if not isinstance(t, dict):
            open_tests.append({"id": tid, "question": question, "state": "not built"})
            continue
        variants = t.get("variants") if isinstance(t.get("variants"), dict) else {}
        best_name, best = None, None
        any_pass = False
        for name, v in variants.items():
            s = (v or {}).get("summary") or {}
            if s.get("all_tiers_gate_pass") or s.get("primary_gate_pass"):
                any_pass = True
            m = s.get("primary_mean_net_pct")
            if isinstance(m, (int, float)) and (best is None or m > best):
                best_name, best = name, m
        done.append({"id": tid, "question": question, "variants": len(variants),
                     "best_variant": best_name, "best_mean_net_pct": best,
                     "bar_passed": any_pass,
                     "state": "passes fee-first bar" if any_pass else "fails fee-first bar"})
    return done, open_tests, bool(res)


def _fresh_holdout_status(cfg=None):
    """Read-only status of the fresh holdout tape started 2026-12-21."""
    cfg = cfg if isinstance(cfg, dict) and cfg else _read_json("racer_config.json", {})
    meta = _read_json(FRESH_HOLDOUT_META, {})
    freeze = _read_json(FRESH_HOLDOUT_FREEZE, {})
    holdout_cfg = cfg.get("holdout") or {}
    saved = meta.get("start_days")
    try:
        saved_int = int(saved or 0)
    except Exception:
        saved_int = 0
    try:
        min_days = int(meta.get("min_start_days") or freeze.get("min_start_days") or 31)
    except Exception:
        min_days = 31
    tape_name = meta.get("file") or "race_bars_holdout_2026_12_21.npz"
    failed = bool(holdout_cfg.get("failed"))
    fresh_flag = bool(holdout_cfg.get("fresh_holdout_available"))
    return {
        "ready": bool(meta),
        "tape_file": (ROOT / tape_name).resolve().as_posix(),
        "tape_name": tape_name,
        "t0_iso": meta.get("t0_iso"),
        "last_bar_utc": meta.get("last_bar_utc"),
        "minutes": meta.get("minutes"),
        "days_saved": meta.get("days_saved"),
        "start_days": saved_int,
        "min_start_days": min_days,
        "start_days_remaining": max(0, min_days - saved_int),
        "enough_start_days": bool(meta) and saved_int >= min_days,
        "scored": bool(meta.get("scored")),
        "scoring_rule": meta.get("scoring_rule") or freeze.get("rule"),
        "freeze_file": FRESH_HOLDOUT_FREEZE,
        "frozen_at": freeze.get("frozen_at"),
        "frozen_setting_sha256": freeze.get("setting_sha256"),
        "holdout_failed": failed,
        "fresh_holdout_available": fresh_flag,
        "gate_blocked": failed and not fresh_flag,
    }


def _overwatch_results(cfg=None):
    """Results and decisions Overwatch reads from console state (read-only)."""
    cfg = cfg if isinstance(cfg, dict) and cfg else _read_json("racer_config.json", {})
    doc = _read_json(OVERWATCH_RESULTS_FILE, {})
    if not isinstance(doc, dict) or not doc:
        return None
    out = dict(doc)
    fresh = _fresh_holdout_status(cfg)
    out["fresh_holdout"] = fresh
    tiers = cfg.get("tiers") or {}
    out["tier_sizing_live"] = {
        t: {"size_frac": (tiers.get(t) or {}).get("size_frac"),
            "slots": (tiers.get(t) or {}).get("slots"),
            "slot_usd": (tiers.get(t) or {}).get("slot_usd")}
        for t in TIERS if isinstance(tiers.get(t), dict)
    }
    out["holdout_gate"] = {
        "holdout_failed": fresh["holdout_failed"],
        "fresh_holdout_available": fresh["fresh_holdout_available"],
        "gate_blocked": fresh["gate_blocked"],
        "fresh_tape": fresh["tape_name"],
        "fresh_start_days": fresh["start_days"],
        "min_start_days": fresh["min_start_days"],
        "days_saved": fresh["days_saved"],
        "scoring_rule": fresh["scoring_rule"],
    }
    dc = _read_json(DAILY_CALIBRATION_FILE, {})
    if isinstance(dc, dict) and dc:
        out.setdefault("results", {})["daily_calibration"] = {
            "file": DAILY_CALIBRATION_FILE,
            "at": dc.get("at"),
            "tuning_tape": dc.get("tuning_tape"),
            "holdout_isolated": dc.get("holdout_isolated"),
            "live_setting_sha256": dc.get("live_setting_sha256"),
            "live_score": dc.get("live_score"),
            "best": dc.get("best"),
            "best_challenger": dc.get("best_challenger"),
            "beat_live": dc.get("beat_live"),
            "candidate_count": dc.get("candidate_count"),
            "top": dc.get("top"),
            "summary_line": dc.get("summary_line"),
        }
        out["daily_calibration"] = out["results"]["daily_calibration"]
        line = dc.get("summary_line")
        if isinstance(line, str) and line:
            gates = [g for g in (out.get("overwatch_gates") or [])
                     if not (isinstance(g, str) and g.startswith("Daily calibration"))]
            gates.append(line if line.startswith("Daily calibration")
                         else "Daily calibration: " + line)
            out["overwatch_gates"] = gates
    out["read_only"] = True
    return out


def _dream_report(st):
    """Weekly Overwatch dream report: progress, blockers, next test (read-only)."""
    dr = st.get("dreams") or {}
    if not dr.get("ready"):
        return {"ready": False, "format": WEEKLY_REPORT_FORMAT,
                "reason": dr.get("reason") or "dreams not ready"}
    rec = st.get("scout_record") or {}
    bt = st.get("back_tape") or {}
    cfg = st.get("current_config") or {}
    lock = cfg.get("live_rule_lock") or {}
    owf = st.get("overwatch_dream_focus")
    focus = dr.get("focus") or {}
    week, week_start = _iso_week()
    bal = rec.get("balance")
    worst = rec.get("worst_balance")
    closed = rec.get("closed_trades")
    audit_ok = bool((rec.get("audit") or {}).get("ok"))
    done_seq, open_seq, seq_present = _sequence_status()
    progress = []
    for d in dr.get("items") or []:
        first = next((p for p in (d.get("progress") or [])
                      if p.get("value") not in (None, "", "n/a")), {})
        line = f"{first.get('label')}: {first.get('value')}" if first else ""
        progress.append({"id": d.get("id"), "title": d.get("title"),
                         "status": d.get("status"), "now": line,
                         "next": d.get("next")})
    blockers = []
    ores = st.get("overwatch_results") or _overwatch_results(cfg)
    fresh = (ores or {}).get("fresh_holdout") or _fresh_holdout_status(cfg)
    if not audit_ok:
        blockers.append(
            f"Ledger audit is FAIL (closed {closed}, balance {_money(bal)}). "
            "Fix the audit before Scout claims a pass.")
    if isinstance(bal, (int, float)) and bal < 1120.0:
        blockers.append(
            f"First pass not reached: balance {_money(bal)}, target $1,120 "
            f"(short {_money(1120.0 - float(bal))}). Floor $970 must hold.")
    if isinstance(closed, (int, float)) and closed < 30:
        blockers.append(
            f"Live forward proof is short: {int(closed)} closed trades, target 30+.")
    if bt.get("ready") and not bt.get("score_setting_matches"):
        blockers.append("Back tape score does not match the active setting.")
    lb_dream = next((d for d in dr.get("items") or []
                     if d.get("id") == "leaderboard"), None)
    if lb_dream and any(p.get("value") == "not captured"
                        for p in (lb_dream.get("progress") or [])):
        blockers.append("No verified leaderboard source yet: no rank is shown.")
    if not (isinstance(owf, dict) and owf.get("id")):
        blockers.append(
            "Overwatch has not reported a dream focus yet: it starts after its next restart.")
    if not seq_present:
        blockers.append("No sequence test result file yet (S1-S8 open).")
    elif open_seq:
        blockers.append("Sequence tests not built: "
                        + ", ".join(x["id"] for x in open_seq) + ".")
    if seq_present and done_seq and not any(x.get("bar_passed") for x in done_seq):
        blockers.append("No sequence change passes the fee-first bar yet ("
                        + ", ".join(x["id"] for x in done_seq) + " all fail).")
    if seq_present:
        blockers.append("S8 shuffled control and live forward proof are still required "
                        "before any promotion.")
    if fresh.get("holdout_failed") or fresh.get("gate_blocked"):
        blockers.append(
            f"Holdout gate is FAIL (diagnosis 3c88e4d): fresh holdout tape "
            f"{fresh.get('tape_name')} has {fresh.get('start_days', 0)} of "
            f"{fresh.get('min_start_days', 31)} start days saved "
            f"({fresh.get('days_saved', 0)} days). No fresh holdout data and "
            f"no promotion until it has {fresh.get('min_start_days', 31)} start days.")
    gates = []
    if lock.get("locked"):
        gates.append(f"Rule 71 is locked by {lock.get('by') or 'policy'}: "
                     "no new active setting until live forward proof.")
    for g in ((ores or {}).get("overwatch_gates") or []):
        if isinstance(g, str) and g and g not in gates:
            gates.append(g)
    next_test = open_seq[0] if open_seq else None
    summary = (f"Week {week}: focus {focus.get('title') or 'none'}. "
               f"Balance {_money(bal)}, worst {_money(worst)}, closed {closed}. "
               f"Blockers: {len(blockers)}. Next test: "
               f"{next_test['id'] + ' ' + next_test['question'] if next_test else 'none'}")
    return {
        "ready": True,
        "format": WEEKLY_REPORT_FORMAT,
        "report": "Weekly Overwatch dream report",
        "week": week,
        "week_start": week_start,
        "generated_at": st.get("generated_at"),
        "source": ("Read-only from Scout's own ledger, back tape, rule lock and "
                   "sequence test results"),
        "phase": dr.get("phase"),
        "phase_name": dr.get("phase_name"),
        "focus": {"id": focus.get("id"), "title": focus.get("title"),
                  "next": focus.get("next")},
        "overwatch_reported": {
            "reported": bool(isinstance(owf, dict) and owf.get("id")),
            "at": (owf or {}).get("at") if isinstance(owf, dict) else None,
            "title": (owf or {}).get("title") if isinstance(owf, dict) else None,
            "text": focus.get("overwatch_focus_txt"),
        },
        "progress": progress,
        "blockers": blockers,
        "gates": gates,
        "sequence_done": done_seq,
        "sequence_open": open_seq,
        "next_test": next_test,
        "summary": summary,
    }


def _avax_dip_forward():
    """AVAX dip paper-forward book on the watch-list path (read-only)."""
    p = ROOT / AVAX_DIP_TALLY_FILE
    doc = _read_json(AVAX_DIP_TALLY_FILE, {})
    if not isinstance(doc, dict) or not doc:
        st = _read_json(f"paper_forward_{AVAX_DIP_BOOK_KEY}_state.json", {})
        if isinstance(st, dict) and st:
            doc = {
                "book": st.get("book") or AVAX_DIP_BOOK_KEY,
                "coin": st.get("coin"), "pair": st.get("pair"),
                "status": st.get("status"), "paper_only": True,
                "sent": False, "phone_push": False,
                "started_at": st.get("started_at"),
                "last_check_at": st.get("last_check_at"),
                "balance": st.get("balance"),
                "closed_trades": st.get("closed_trades"),
                "trades": st.get("trades") or [],
                "open_position": st.get("open"),
                "paused": st.get("paused"),
                "pause_reason": st.get("pause_reason"),
            }
        else:
            return {"ready": False, "book": AVAX_DIP_BOOK_KEY,
                    "tally_file": AVAX_DIP_TALLY_FILE,
                    "reason": f"{AVAX_DIP_TALLY_FILE} missing"}
    out = dict(doc)
    out["ready"] = True
    out["book"] = out.get("book") or AVAX_DIP_BOOK_KEY
    out["tally_file"] = out.get("tally_file") or AVAX_DIP_TALLY_FILE
    out["tally_path"] = str(p)
    out["trades"] = out.get("trades") or out.get("recent_trades") or []
    return out


def _fast_forward():
    """Fast ZEC/SUI/NEAR paper-forward book on the watch-list path (read-only)."""
    p = ROOT / FAST_TALLY_FILE
    doc = _read_json(FAST_TALLY_FILE, {})
    if not isinstance(doc, dict) or not doc:
        st = _read_json(f"paper_forward_{FAST_BOOK_KEY}_state.json", {})
        if isinstance(st, dict) and st:
            doc = {
                "book": st.get("book") or FAST_BOOK_KEY,
                "coins": st.get("coins"), "pairs": st.get("pairs"),
                "status": st.get("status"), "paper_only": True,
                "sent": False, "phone_push": False,
                "started_at": st.get("started_at"),
                "last_check_at": st.get("last_check_at"),
                "balance": st.get("balance"),
                "closed_trades": st.get("closed_trades"),
                "trades": st.get("trades") or [],
                "open_position": st.get("open"),
                "watch_rows": st.get("watch") or {},
                "rule_text": st.get("rule_text"),
                "settings": st.get("settings"),
                "expected": st.get("expected"),
            }
        else:
            return {"ready": False, "book": FAST_BOOK_KEY,
                    "tally_file": FAST_TALLY_FILE,
                    "reason": f"{FAST_TALLY_FILE} missing"}
    out = dict(doc)
    out["ready"] = True
    out["book"] = out.get("book") or FAST_BOOK_KEY
    out["tally_file"] = out.get("tally_file") or FAST_TALLY_FILE
    out["tally_path"] = str(p)
    out["trades"] = out.get("trades") or out.get("recent_trades") or []
    return out


def _fast_zec_forward():
    """Fast ZECUSD-alone paper-forward book on the watch-list path (read-only)."""
    p = ROOT / FAST_ZEC_TALLY_FILE
    doc = _read_json(FAST_ZEC_TALLY_FILE, {})
    if not isinstance(doc, dict) or not doc:
        st = _read_json(f"paper_forward_{FAST_ZEC_BOOK_KEY}_state.json", {})
        if isinstance(st, dict) and st:
            doc = {
                "book": st.get("book") or FAST_ZEC_BOOK_KEY,
                "coins": st.get("coins"), "pairs": st.get("pairs"),
                "status": st.get("status"), "paper_only": True,
                "sent": False, "phone_push": False,
                "started_at": st.get("started_at"),
                "last_check_at": st.get("last_check_at"),
                "balance": st.get("balance"),
                "closed_trades": st.get("closed_trades"),
                "trades": st.get("trades") or [],
                "open_position": st.get("open"),
                "watch_rows": st.get("watch") or {},
                "rule_text": st.get("rule_text"),
                "settings": st.get("settings"),
                "expected": st.get("expected"),
            }
        else:
            return {"ready": False, "book": FAST_ZEC_BOOK_KEY,
                    "tally_file": FAST_ZEC_TALLY_FILE,
                    "reason": f"{FAST_ZEC_TALLY_FILE} missing"}
    out = dict(doc)
    out["ready"] = True
    out["book"] = out.get("book") or FAST_ZEC_BOOK_KEY
    out["tally_file"] = out.get("tally_file") or FAST_ZEC_TALLY_FILE
    out["tally_path"] = str(p)
    out["trades"] = out.get("trades") or out.get("recent_trades") or []
    return out


def state():
    ow = _read_state()
    cfg = _read_json("racer_config.json", {})
    contest = _read_json("contest_results.json", {})
    jobs = ow.get("jobs_done") or []
    last = jobs[-1] if jobs else {}
    log = _read_jsonl("overwatch.log", 8)
    promos = _read_jsonl("promotions.jsonl", 3)
    st = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "job_running": {
            "phase": ow.get("phase"), "current_job": ow.get("current_job"),
            "pid": ow.get("pid"), "alive": ow.get("alive"),
            "heartbeat": ow.get("heartbeat"), "cycle": ow.get("cycle"),
            "offset": ow.get("offset"), "round": ow.get("round"),
        },
        "last_result": {k: last.get(k) for k in
                        ("at", "job", "rc", "elapsed_s", "changed", "best_gate",
                         "action", "elapsed_s", "before", "after", "reason") if k in last},
        "current_config": {
            "active_setting": cfg.get("active_setting"),
            "live_rule_lock": cfg.get("live_rule_lock"),
            "rule_suspended": _rule_suspend(),
            "last_controller_write": cfg.get("last_controller_write"),
            "proven_ranges": cfg.get("proven_ranges"),
            "tier_progress": cfg.get("tier_progress"),
        },
        "contest_scoreboard": contest.get("tiers", {}),
        "scout_record": _scout_record(),
        "back_tape": _back_tape(),
        "top_candidates": _top_candidates(10),
        "overwatch_results": _overwatch_results(cfg),
        "tier_progress": cfg.get("tier_progress") or ow.get("tier_progress"),
        "console_read_at": ow.get("console_read_at"),
        "overwatch_dream_focus": ow.get("dream_focus"),
        "recent_log": [{k: e.get(k) for k in ("at", "event", "job", "changed", "best_gate")}
                       for e in log[-8:]],
        "recent_promotions": promos,
    }
    st["journal"] = _journal()
    st["dreams"] = _dreams(st)
    st["dream_report"] = _dream_report(st)
    st["hump"] = _hump_console()
    st["avax_dip_forward"] = _avax_dip_forward()
    st["fast_forward"] = _fast_forward()
    st["fast_zec_forward"] = _fast_zec_forward()
    return st


def page(st):
    esc = lambda x: (str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    j = st.get("job_running") or {}
    cfg = (st.get("current_config") or {}).get("active_setting") or {}
    last = st.get("last_result") or {}
    out = ["<!doctype html><html><head><meta charset='utf-8'><title>Scout Console</title>",
           "<style>body{font-family:system-ui,Arial,sans-serif;margin:18px;background:#f7f9fb;color:#17202a}",
           "table{border-collapse:collapse;width:100%;background:#fff;font-size:13px;margin:6px 0 16px}",
           "th,td{border:1px solid #d7dde3;padding:5px 7px;text-align:left}th{background:#eaf0f5}",
           "code{background:#eef2f6;padding:1px 4px;border-radius:3px}small{color:#5b6770}",
           ".pill{display:inline-block;padding:2px 7px;border-radius:9px;background:#f1f5f9;color:#475569;font-size:12px}",
           ".pill.working{background:#dbeafe;color:#1d4ed8}.pill.reached{background:#dcfce7;color:#166534}",
           ".pill.stale{background:#fef3c7;color:#92400e}</style></head><body>"]
    out.append("<h1>Scout Console - Overwatch state</h1>")
    out.append(f"<p><small>Updated {esc(st.get('generated_at'))} UTC. Also available as <a href='/state.json'>/state.json</a>.</small></p>")
    dr = st.get("dreams") or {}
    if dr.get("ready"):
        out.append(f"<h2>Scout's hopes and dreams <small>- Phase {esc(dr.get('phase'))}: {esc(dr.get('phase_name'))}</small></h2>")
        out.append(f"<p><b>{esc(dr.get('name'))}</b>: <i>{esc(dr.get('motto'))}</i></p>")
        out.append(f"<p>{esc(dr.get('who'))}</p>")
        fo = dr.get("focus") or {}
        out.append(f"<p><b>Focus now:</b> {esc(fo.get('title'))}. <b>Next:</b> {esc(fo.get('next'))}<br>"
                   f"<small>{esc(fo.get('overwatch_now'))}</small><br>"
                   f"<small><b>{esc(fo.get('overwatch_focus_txt'))}</b></small></p>")
        out.append("<table><tr><th>Dream</th><th>Hope</th><th>What I will do</th>"
                   "<th>Now (from real data)</th><th>Status</th><th>Next step</th></tr>")
        for d in dr.get("items") or []:
            prog_html = "<br>".join(
                f"{esc(p.get('label'))}: <b>{esc(p.get('value'))}</b>"
                + (f" <small>(target {esc(p.get('target'))})</small>" if p.get("target") else "")
                for p in d.get("progress") or [])
            out.append(f"<tr><td><b>{esc(d.get('title'))}</b><br><small>{esc(d.get('horizon'))}</small></td>"
                       f"<td>{esc(d.get('hope'))}</td><td>{esc(d.get('dream'))}</td>"
                       f"<td>{prog_html}</td>"
                       f"<td><span class='pill {esc(d.get('status'))}'>{esc(d.get('status'))}</span></td>"
                       f"<td>{esc(d.get('next'))}<br><small>{esc(d.get('measure'))}</small></td></tr>")
        out.append("</table>")
        out.append("<table><tr><th>My character - how I trade</th><td><ul>"
                   + "".join(f"<li><b>{esc(t.get('name'))}</b>: {esc(t.get('line'))}</li>"
                             for t in dr.get("traits") or [])
                   + "</ul></td></tr>")
        out.append("<tr><th>Non-negotiables</th><td><ul>"
                   + "".join(f"<li>{esc(x)}</li>" for x in dr.get("non_negotiables") or [])
                   + "</ul></td></tr>")
        orr = dr.get("overwatch_role") or {}
        out.append(f"<tr><th>{esc(orr.get('title') or 'Overwatch')}</th><td><ul>"
                   + "".join(f"<li>{esc(x)}</li>" for x in orr.get("lines") or [])
                   + "</ul></td></tr>")
        if dr.get("phase_2_later"):
            out.append("<tr><th>Phase 2 later (not now)</th><td>"
                       + esc(", ".join(str(x) for x in dr.get("phase_2_later")))
                       + "</td></tr>")
        out.append("</table>")
    wr = st.get("dream_report") or {}
    out.append("<h2>Weekly Overwatch dream report</h2>")
    if wr.get("ready"):
        out.append(f"<p><b>Week {esc(wr.get('week'))}</b> (from {esc(wr.get('week_start'))}). "
                   f"<b>Focus:</b> {esc((wr.get('focus') or {}).get('title'))}<br>"
                   f"<small>{esc(wr.get('source'))}</small></p>")
        owr = wr.get("overwatch_reported") or {}
        out.append(f"<p><b>Overwatch report:</b> {esc(owr.get('text'))}</p>")
        out.append("<table><tr><th>Dream</th><th>Status</th><th>Progress now</th>"
                   "<th>Next step</th></tr>")
        for p in wr.get("progress") or []:
            out.append(f"<tr><td><b>{esc(p.get('title'))}</b></td>"
                       f"<td><span class='pill {esc(p.get('status'))}'>{esc(p.get('status'))}</span></td>"
                       f"<td>{esc(p.get('now'))}</td><td>{esc(p.get('next'))}</td></tr>")
        out.append("</table>")
        out.append("<p><b>Blockers</b></p>")
        if wr.get("blockers"):
            out.append("<ul>" + "".join(f"<li>{esc(b)}</li>" for b in wr.get("blockers")) + "</ul>")
        else:
            out.append("<p><small>No blockers reported.</small></p>")
        if wr.get("gates"):
            out.append("<p><b>Gates</b></p><ul>"
                       + "".join(f"<li>{esc(g)}" for g in wr.get("gates")) + "</ul>")
        nt = wr.get("next_test")
        out.append(f"<p><b>Next test:</b> {esc((nt.get('id') + ' - ' + nt.get('question')) if nt else 'none open')}</p>")
        out.append("<table><tr><th>Sequence test</th><th>Question</th><th>State</th></tr>")
        for s in wr.get("sequence_done") or []:
            out.append(f"<tr><td>{esc(s.get('id'))}</td><td>{esc(s.get('question'))}</td>"
                       f"<td>{esc(s.get('state'))}; best {esc(s.get('best_variant'))} "
                       f"({esc(s.get('best_mean_net_pct'))}% mean net, 1k)</td></tr>")
        for s in wr.get("sequence_open") or []:
            out.append(f"<tr><td>{esc(s.get('id'))}</td><td>{esc(s.get('question'))}</td>"
                       f"<td>{esc(s.get('state'))}</td></tr>")
        out.append("</table>")
    else:
        out.append(f"<p><small>{esc(wr.get('reason') or 'dream report not ready')}</small></p>")
    out.append("<h2>Overwatch</h2><table>")
    out.append(f"<tr><th>Status</th><td>{'ALIVE' if j.get('alive') else 'not marked alive'}</td></tr>")
    out.append(f"<tr><th>PID / phase</th><td>{esc(j.get('pid'))} / {esc(j.get('phase'))} ({esc(j.get('current_job'))})</td></tr>")
    out.append(f"<tr><th>Cycle / round / offset</th><td>{esc(j.get('cycle'))} / {esc(j.get('round'))} / {esc(j.get('offset'))}</td></tr>")
    out.append(f"<tr><th>Heartbeat</th><td>{esc(j.get('heartbeat'))}</td></tr>")
    out.append(f"<tr><th>Last result</th><td>{esc(last.get('job'))} rc={esc(last.get('rc'))} elapsed={esc(last.get('elapsed_s'))}s reason={esc(last.get('reason'))}</td></tr>")
    out.append("</table>")
    out.append("<h2>Current config</h2><table>")
    for k in ("family", "params", "goal", "stop", "hold", "trail", "push_usd",
              "risk_mode", "risk_value", "gate", "floor_lock", "partial", "ladder"):
        out.append(f"<tr><th>{esc(k)}</th><td>{esc(cfg.get(k))}</td></tr>")
    lk = (st.get("current_config") or {}).get("live_rule_lock") or {}
    _susp = st.get("current_config", {}).get("rule_suspended") or _rule_suspend()
    out.append(f"<tr><th>Rule lock</th><td>{'SUSPENDED' if _susp else ('LOCKED' if lk.get('locked') else 'open')} - {esc((_susp or lk).get('by'))} at {esc((_susp or lk).get('at'))}</td></tr>")
    out.append(f"<tr><th>Last write</th><td>{esc((st.get('current_config') or {}).get('last_controller_write'))}</td></tr></table>")
    av = st.get("avax_dip_forward") or {}
    out.append("<h2>AVAX dip paper-forward book (watch-list path) — goal 12%, cushion slot, hold 90 minutes</h2>")
    if av.get("ready"):
        stg = av.get("settings") or {}
        exp = av.get("expected") or {}
        rf = av.get("red_flags") or {}
        cmp_ = av.get("comparison") or {}
        status = av.get("status")
        pill = "reached" if status == "paper_forward" else "working"

        def _signed(v):
            return f"${float(v):+.2f}" if isinstance(v, (int, float)) else "n/a"

        def _num(v, fmt="{}"):
            return fmt.format(v) if isinstance(v, (int, float)) else "n/a"

        out.append(f"<p><b>Book key:</b> <code>{esc(av.get('book'))}</code> · "
                   f"<b>Status:</b> <span class='pill {esc(pill)}'>{esc(status)}</span> · "
                   f"<b>Paper only:</b> sent:{esc(av.get('sent'))} · "
                   f"phone_push:{esc(av.get('phone_push'))}</p>")
        out.append(f"<p><b>Rule:</b> {esc(av.get('rule_text'))}</p>")
        out.append(f"<p><b>Started:</b> {esc(av.get('started_at'))} · "
                   f"<b>Last closed 1m bar:</b> {esc(av.get('last_processed_1m_iso'))} "
                   f"({esc(av.get('last_price'))}) · "
                   f"<b>Last check:</b> {esc(av.get('last_check_at'))}</p>")
        out.append(f"<p><b>Tally file:</b> <code>{esc(av.get('tally_file'))}</code> · "
                   f"<b>State:</b> <code>{esc(av.get('state_file'))}</code> · "
                   f"<b>Events:</b> <code>{esc(av.get('events_file'))}</code>"
                   + (f" · <b>Pause note:</b> <code>{esc(av.get('pause_note_file'))}</code>"
                      if av.get('pause_note_file') else "") + "</p>")
        out.append("<table>")
        slot_rule = stg.get("slot_rule") or (
            "cushion slot: full $1,000 slot while balance > $990; "
            "half $500 slot at $990 or below")
        out.append(f"<tr><th>Settings</th><td>15m window, {esc(stg.get('drop_pct'))}% drop, "
                   f"{esc(stg.get('pullback_from_low_pct'))}% pullback from low, "
                   f"entry next 1m open at push price; goal {esc(stg.get('goal_pct'))}%, "
                   f"stop {esc(stg.get('stop_pct'))}%, hold {esc(stg.get('hold_min'))} minutes, "
                   f"one position; {esc(slot_rule)}; "
                   f"cost {esc(stg.get('fee_round_trip_pct'))}% round trip</td></tr>")
        out.append(f"<tr><th>Balance / start</th><td>{_money(av.get('balance'))} / "
                   f"{_money(av.get('start_balance'))} (peak {_money(av.get('peak_balance'))}, "
                   f"worst {_money(av.get('worst_balance'))}, realised {_signed(av.get('realized_pnl'))})</td></tr>")
        out.append(f"<tr><th>Closed trades</th><td>{esc(av.get('closed_trades'))} "
                   f"({esc(av.get('wins'))} wins / {esc(av.get('losses'))} losses)</td></tr>")
        out.append(f"<tr><th>Win rate</th><td>{((str(av.get('win_rate_pct')) + '%') if isinstance(av.get('win_rate_pct'), (int, float)) else 'n/a')} now "
                   f"(expected {esc(exp.get('win_rate_pct'))}%)</td></tr>")
        out.append(f"<tr><th>Average win / loss</th><td>{_money(av.get('avg_win_usd'))} / "
                   f"{_money(av.get('avg_loss_usd'))} now (expected ${esc(exp.get('avg_win_usd'))} / "
                   f"-${abs(float(exp.get('avg_loss_usd') or 0)):.2f})</td></tr>")
        out.append(f"<tr><th>Trades per week</th><td>{esc(av.get('trades_per_week'))} now "
                   f"(expected {esc(exp.get('trades_per_week'))})</td></tr>")
        out.append(f"<tr><th>Days to +12%</th><td>{esc(av.get('days_to_12pct') if av.get('days_to_12pct') is not None else 'not reached yet')} "
                   f"(expected median {esc(exp.get('median_days_to_12pct'))} days)</td></tr>")
        out.append(f"<tr><th>Red flags</th><td>loss streak {esc(rf.get('loss_streak'))} / "
                   f"limit {esc(rf.get('loss_streak_limit'))}; drawdown from peak "
                   f"${esc(rf.get('drawdown_from_peak_usd'))} / limit ${esc(rf.get('drawdown_limit_usd'))} "
                   f"(max marked ${esc(rf.get('max_drawdown_marked_usd'))}, max realised "
                   f"${esc(rf.get('max_drawdown_realised_usd'))}); entries last 7d "
                   f"{esc(rf.get('entries_last_7d'))} / limit {esc(rf.get('weekly_trade_limit'))}; "
                   f"paused: <b>{esc(av.get('paused'))}</b>"
                   + (f" — {esc(av.get('pause_reason'))} at {esc(av.get('paused_at'))}"
                      if av.get('paused') else "") + "</td></tr>")
        if av.get("paused") and av.get("red_flag"):
            out.append(f"<tr><th>Pause note</th><td>{esc(json.dumps(av.get('red_flag'), ensure_ascii=False))}</td></tr>")
        out.append("</table>")
        op = av.get("open_position") or {}
        if op:
            out.append("<p><b>Open position:</b> "
                       f"push {esc(op.get('push_iso'))} @ {esc(op.get('push_price'))} · "
                       f"entry {esc(op.get('entry_iso'))} @ {esc(op.get('entry_px'))} · "
                       f"stop {esc(op.get('stop_px'))} · goal {esc(op.get('goal_px'))} · "
                       f"timeout {esc(op.get('timeout_iso'))} · "
                       f"notional {_money(op.get('notional_usd'))} · bars {esc(op.get('bars_held'))}</p>")
        if av.get("trades"):
            out.append("<p><b>Recorded trades (push/entry/exit, reason, net, balance after)</b></p>")
            out.append("<table><tr><th>#</th><th>Push time (UTC)</th><th>Push price</th>"
                       "<th>Entry time (UTC)</th><th>Entry price</th>"
                       "<th>Exit time (UTC)</th><th>Exit price</th><th>Reason</th>"
                       "<th>Net $</th><th>Balance after</th></tr>")
            for t in reversed(av.get("trades") or []):
                out.append(f"<tr><td>{esc(t.get('trade_id'))}</td>"
                           f"<td>{esc(t.get('push_iso'))}</td><td>{esc(t.get('push_price'))}</td>"
                           f"<td>{esc(t.get('entry_iso'))}</td><td>{esc(t.get('entry_px'))}</td>"
                           f"<td>{esc(t.get('exit_iso'))}</td><td>{esc(t.get('exit_px'))}</td>"
                           f"<td>{esc(t.get('reason'))}</td>"
                           f"<td>{_signed(t.get('net_result_usd'))}</td>"
                           f"<td>{_money(t.get('balance_after'))}</td></tr>")
            out.append("</table>")
        else:
            out.append("<p><small>No closed trades yet. The book records each push, entry, exit, reason, net and balance after in its tally file.</small></p>")
    else:
        out.append(f"<p><small>{esc(av.get('reason') or 'AVAX dip forward book not ready')}</small></p>")
    ff = st.get("fast_forward") or {}
    out.append("<h2>Fast paper-forward book (watch-list path) — ZEC, SUI, NEAR; +2.5%/24m; goal 1.5%, stop 1%, hold 180 minutes</h2>")
    if ff.get("ready"):
        stg = ff.get("settings") or {}
        exp = ff.get("expected") or {}
        status = ff.get("status")
        pill = "reached" if status == "paper_forward" else "working"
        coins_l = ff.get("coins") or stg.get("coins") or ["ZECUSD", "SUIUSD", "NEARUSD"]

        def _signed_f(v):
            return f"${float(v):+.2f}" if isinstance(v, (int, float)) else "n/a"

        out.append(f"<p><b>Book key:</b> <code>{esc(ff.get('book'))}</code> · "
                   f"<b>Coins:</b> {esc(', '.join(str(c) for c in coins_l))} · "
                   f"<b>Status:</b> <span class='pill {esc(pill)}'>{esc(status)}</span> · "
                   f"<b>Paper only:</b> sent:{esc(ff.get('sent'))} · "
                   f"phone_push:{esc(ff.get('phone_push'))}</p>")
        out.append(f"<p><b>Rule:</b> {esc(ff.get('rule_text'))}</p>")
        out.append(f"<p><b>Started:</b> {esc(ff.get('started_at'))} · "
                   f"<b>Last closed 1m bar:</b> {esc(ff.get('last_processed_1m_iso'))} · "
                   f"<b>Last check:</b> {esc(ff.get('last_check_at'))}</p>")
        out.append(f"<p><b>Tally file:</b> <code>{esc(ff.get('tally_file'))}</code> · "
                   f"<b>State:</b> <code>{esc(ff.get('state_file'))}</code> · "
                   f"<b>Events:</b> <code>{esc(ff.get('events_file'))}</code></p>")
        out.append("<table>")
        out.append(f"<tr><th>Settings</th><td>Coins {esc(', '.join(str(c) for c in coins_l))}; "
                   f"+{esc(stg.get('move_pct'))}% move over {esc(stg.get('window_min'))} minutes; "
                   f"watch row at signal close, wait up to {esc(stg.get('wait_cap_min'))} minutes "
                   f"for ${esc(stg.get('push_usd'))} push, enter at push price; "
                   f"goal {esc(stg.get('goal_pct'))}%, stop {esc(stg.get('stop_pct'))}%, "
                   f"hold {esc(stg.get('hold_min'))} minutes; "
                   f"{esc(stg.get('slot_rule'))}; cost own coin round-trip spread</td></tr>")
        out.append(f"<tr><th>Expected (Rambo 356d)</th><td>{esc(exp.get('paychecks'))} paychecks, "
                   f"net ${esc(exp.get('net_after_fees_usd'))} after fees, "
                   f"held {esc(exp.get('quarters_held'))} quarters "
                   f"({esc(exp.get('quarter_failed'))} failed)</td></tr>")
        out.append(f"<tr><th>Balance / start</th><td>{_money(ff.get('balance'))} / "
                   f"{_money(ff.get('start_balance'))} (peak {_money(ff.get('peak_balance'))}, "
                   f"worst {_money(ff.get('worst_balance'))}, realised {_signed_f(ff.get('realized_pnl'))})</td></tr>")
        out.append(f"<tr><th>Closed trades</th><td>{esc(ff.get('closed_trades'))} "
                   f"({esc(ff.get('wins'))} wins / {esc(ff.get('losses'))} losses)</td></tr>")
        out.append("</table>")
        op = ff.get("open_position") or {}
        if op:
            out.append("<p><b>Open position:</b> "
                       f"{esc(op.get('coin'))} push {esc(op.get('push_iso'))} @ {esc(op.get('push_price'))} · "
                       f"entry {esc(op.get('entry_iso'))} @ {esc(op.get('entry_px'))} · "
                       f"stop {esc(op.get('stop_px'))} · goal {esc(op.get('goal_px'))} · "
                       f"timeout {esc(op.get('timeout_iso'))} · "
                       f"notional {_money(op.get('notional_usd'))} · bars {esc(op.get('bars_held'))}</p>")
        wr = ff.get("watch_rows") or {}
        live_wr = [(c, w) for c, w in wr.items() if w]
        if live_wr:
            out.append("<p><b>Watch rows:</b> " + esc("; ".join(
                f"{c} signal {w.get('signal_iso')} @ {w.get('watch_price')} "
                f"push {w.get('push_threshold_px')} expires {w.get('expire_iso')}"
                for c, w in live_wr)) + "</p>")
        if ff.get("trades"):
            out.append("<p><b>Recorded trades (coin, push, entry, exit, reason, net, balance after)</b></p>")
            out.append("<table><tr><th>#</th><th>Coin</th><th>Push time (UTC)</th>"
                       "<th>Push price</th><th>Entry time (UTC)</th><th>Entry price</th>"
                       "<th>Exit time (UTC)</th><th>Exit price</th><th>Reason</th>"
                       "<th>Net $</th><th>Balance after</th></tr>")
            for t in reversed(ff.get("trades") or []):
                out.append(f"<tr><td>{esc(t.get('trade_id'))}</td><td>{esc(t.get('coin'))}</td>"
                           f"<td>{esc(t.get('push_iso'))}</td><td>{esc(t.get('push_price'))}</td>"
                           f"<td>{esc(t.get('entry_iso'))}</td><td>{esc(t.get('entry_px'))}</td>"
                           f"<td>{esc(t.get('exit_iso'))}</td><td>{esc(t.get('exit_px'))}</td>"
                           f"<td>{esc(t.get('reason'))}</td>"
                           f"<td>{_signed_f(t.get('net_result_usd'))}</td>"
                           f"<td>{_money(t.get('balance_after'))}</td></tr>")
            out.append("</table>")
        else:
            out.append("<p><small>No closed trades yet. The book records each watch row, push, entry, exit, reason, net and balance after in its tally file.</small></p>")
    else:
        out.append(f"<p><small>{esc(ff.get('reason') or 'Fast forward book not ready')}</small></p>")
    fz = st.get("fast_zec_forward") or {}
    out.append("<h2>Fast paper-forward book (watch-list path) — ZEC alone; +2.5%/24m; goal 1.5%, stop 1%, hold 180 minutes</h2>")
    if fz.get("ready"):
        stg = fz.get("settings") or {}
        exp = fz.get("expected") or {}
        status = fz.get("status")
        pill = "reached" if status == "paper_forward" else "working"
        coins_l = fz.get("coins") or stg.get("coins") or ["ZECUSD"]

        def _signed_fz(v):
            return f"${float(v):+.2f}" if isinstance(v, (int, float)) else "n/a"

        out.append(f"<p><b>Book key:</b> <code>{esc(fz.get('book'))}</code> · "
                   f"<b>Coins:</b> {esc(', '.join(str(c) for c in coins_l))} · "
                   f"<b>Status:</b> <span class='pill {esc(pill)}'>{esc(status)}</span> · "
                   f"<b>Paper only:</b> sent:{esc(fz.get('sent'))} · "
                   f"phone_push:{esc(fz.get('phone_push'))}</p>")
        out.append(f"<p><b>Rule:</b> {esc(fz.get('rule_text'))}</p>")
        out.append(f"<p><b>Started:</b> {esc(fz.get('started_at'))} · "
                   f"<b>Last closed 1m bar:</b> {esc(fz.get('last_processed_1m_iso'))} · "
                   f"<b>Last check:</b> {esc(fz.get('last_check_at'))}</p>")
        out.append(f"<p><b>Tally file:</b> <code>{esc(fz.get('tally_file'))}</code> · "
                   f"<b>State:</b> <code>{esc(fz.get('state_file'))}</code> · "
                   f"<b>Events:</b> <code>{esc(fz.get('events_file'))}</code></p>")
        out.append("<table>")
        out.append(f"<tr><th>Settings</th><td>Coins {esc(', '.join(str(c) for c in coins_l))}; "
                   f"+{esc(stg.get('move_pct'))}% move over {esc(stg.get('window_min'))} minutes; "
                   f"watch row at signal close, wait up to {esc(stg.get('wait_cap_min'))} minutes "
                   f"for ${esc(stg.get('push_usd'))} push, enter at push price; "
                   f"goal {esc(stg.get('goal_pct'))}%, stop {esc(stg.get('stop_pct'))}%, "
                   f"hold {esc(stg.get('hold_min'))} minutes; "
                   f"{esc(stg.get('slot_rule'))}; cost own coin round-trip spread</td></tr>")
        out.append(f"<tr><th>Expected (Rambo whole year)</th><td>{esc(exp.get('paychecks'))} paychecks, "
                   f"{esc(exp.get('per_month'))} a month, "
                   f"net ${esc(exp.get('net_after_fees_usd'))} after fees "
                   f"({esc(exp.get('basis'))})</td></tr>")
        out.append(f"<tr><th>Balance / start</th><td>{_money(fz.get('balance'))} / "
                   f"{_money(fz.get('start_balance'))} (peak {_money(fz.get('peak_balance'))}, "
                   f"worst {_money(fz.get('worst_balance'))}, realised {_signed_fz(fz.get('realized_pnl'))})</td></tr>")
        out.append(f"<tr><th>Closed trades</th><td>{esc(fz.get('closed_trades'))} "
                   f"({esc(fz.get('wins'))} wins / {esc(fz.get('losses'))} losses)</td></tr>")
        out.append("</table>")
        op = fz.get("open_position") or {}
        if op:
            out.append("<p><b>Open position:</b> "
                       f"{esc(op.get('coin'))} push {esc(op.get('push_iso'))} @ {esc(op.get('push_price'))} · "
                       f"entry {esc(op.get('entry_iso'))} @ {esc(op.get('entry_px'))} · "
                       f"stop {esc(op.get('stop_px'))} · goal {esc(op.get('goal_px'))} · "
                       f"timeout {esc(op.get('timeout_iso'))} · "
                       f"notional {_money(op.get('notional_usd'))} · bars {esc(op.get('bars_held'))}</p>")
        wr = fz.get("watch_rows") or {}
        live_wr = [(c, w) for c, w in wr.items() if w]
        if live_wr:
            out.append("<p><b>Watch rows:</b> " + esc("; ".join(
                f"{c} signal {w.get('signal_iso')} @ {w.get('watch_price')} "
                f"push {w.get('push_threshold_px')} expires {w.get('expire_iso')}"
                for c, w in live_wr)) + "</p>")
        if fz.get("trades"):
            out.append("<p><b>Recorded trades (coin, push, entry, exit, reason, net, balance after)</b></p>")
            out.append("<table><tr><th>#</th><th>Coin</th><th>Push time (UTC)</th>"
                       "<th>Push price</th><th>Entry time (UTC)</th><th>Entry price</th>"
                       "<th>Exit time (UTC)</th><th>Exit price</th><th>Reason</th>"
                       "<th>Net $</th><th>Balance after</th></tr>")
            for t in reversed(fz.get("trades") or []):
                out.append(f"<tr><td>{esc(t.get('trade_id'))}</td><td>{esc(t.get('coin'))}</td>"
                           f"<td>{esc(t.get('push_iso'))}</td><td>{esc(t.get('push_price'))}</td>"
                           f"<td>{esc(t.get('entry_iso'))}</td><td>{esc(t.get('entry_px'))}</td>"
                           f"<td>{esc(t.get('exit_iso'))}</td><td>{esc(t.get('exit_px'))}</td>"
                           f"<td>{esc(t.get('reason'))}</td>"
                           f"<td>{_signed_fz(t.get('net_result_usd'))}</td>"
                           f"<td>{_money(t.get('balance_after'))}</td></tr>")
            out.append("</table>")
        else:
            out.append("<p><small>No closed trades yet. The book records each watch row, push, entry, exit, reason, net and balance after in its tally file.</small></p>")
    else:
        out.append(f"<p><small>{esc(fz.get('reason') or 'Fast ZEC forward book not ready')}</small></p>")
    hp = st.get("hump") or {}
    out.append("<h2>Hump theory and coin champions</h2>")
    if hp.get("available"):
        cr = hp.get("champion_rule") or {}
        out.append(f"<p><small>Family <code>{esc(hp.get('simulation_family'))}</code> runs in "
                   f"<code>{esc(hp.get('simulator'))}</code>, tuner <code>{esc(hp.get('tuner'))}</code>, "
                   f"live simulation <code>{esc(hp.get('live_sim'))}</code>. "
                   f"Green-lit: <b>{esc(hp.get('greenlit_count'))}</b>. "
                   f"Keep champion until: {esc(cr.get('keep_until'))}.</small></p>")
        sim = hp.get("simulation") or {}
        hump_sim = sim.get("top_hump") or []
        if hump_sim:
            out.append("<p><b>Scout live theory tests (learn 0-61 / tune 62-91; holdout unused)</b></p>")
            out.append("<table><tr><th>Rank</th><th>Hump threshold</th><th>Goal</th>"
                       "<th>Hold</th><th>Learn wins</th><th>Learn trades</th>"
                       "<th>Tune wins</th><th>Tune trades</th><th>Tune trade win %</th>"
                       "<th>Best win days</th></tr>")
            for h in hump_sim:
                out.append(
                    f"<tr><td>#{esc(h.get('rank'))}</td><td>{esc(h.get('threshold'))}</td>"
                    f"<td>{esc(h.get('goal'))}</td><td>{esc(h.get('hold'))}</td>"
                    f"<td>{esc(h.get('learned_wins'))}</td><td>{esc(h.get('learned_trades'))}</td>"
                    f"<td>{esc(h.get('tune_wins'))}</td><td>{esc(h.get('tune_trades'))}</td>"
                    f"<td>{round(float(h.get('tune_win_rate') or 0) * 100.0, 1)}%</td>"
                    f"<td>{esc(h.get('tune_best_days'))}</td></tr>")
            out.append("</table>")
        out.append("<table><tr><th>Coin</th><th>Grp</th><th>Funded thr</th>"
                   "<th>Funded test n</th><th>Funded test net</th><th>Median hump</th>"
                   "<th>Timing low→peak / low→exit</th><th>Months+</th>"
                   "<th>Spot test net</th><th>Spot median hump</th><th>Green-lit</th></tr>")
        for r in hp.get("coins") or []:
            out.append(
                f"<tr><td><b>{esc(r.get('coin'))}</b></td><td>{esc(r.get('group'))}</td>"
                f"<td>{esc(r.get('funded_threshold'))}</td>"
                f"<td>{esc(r.get('funded_test_n'))}</td>"
                f"<td>{_money(r.get('funded_test_net'))}</td>"
                f"<td>{esc(r.get('funded_median_hump_pct'))}%</td>"
                f"<td>{esc(r.get('funded_low_to_peak_min'))} / {esc(r.get('funded_low_to_exit_min'))} min</td>"
                f"<td>{esc(r.get('funded_months'))}</td>"
                f"<td>{_money(r.get('spot_test_net'))}</td>"
                f"<td>{esc(r.get('spot_median_hump_pct'))}%</td>"
                f"<td><b>{'YES' if r.get('greenlight') else 'no'}</b></td></tr>")
        out.append("</table>")
    else:
        out.append("<p><small>hump scan not ready</small></p>")
    rec = st.get("scout_record") or {}
    out.append("<h2>Scout's own record (from the Scout's own pushes only)</h2>")
    out.append(f"<p><small>{esc(rec.get('source'))}. Record complete from <b>{esc(rec.get('complete_from') or 'no push yet')}</b>. No backfill — complete for every Scout push from that moment onward.</small></p>")
    out.append("<table>")
    op = rec.get("open_trade") or {}
    out.append(f"<tr><th>Open trade</th><td>{esc(op.get('pair') or 'none')} {('· entry ' + str(op.get('entry_price')) + ' · $' + str(op.get('size_usd')) + ' · ' + str(op.get('time')) + ' · ' + str(op.get('open_reason'))) if op else ''}</td></tr>")
    out.append(f"<tr><th>Closed trades</th><td>{esc(rec.get('closed_trades'))} (wins {esc(rec.get('wins'))} / losses {esc(rec.get('losses'))})</td></tr>")
    out.append(f"<tr><th>Win rate</th><td>{esc(rec.get('win_rate'))}</td></tr>")
    out.append(f"<tr><th>Paths / attempts</th><td>{esc(rec.get('path_count'))} / {esc(rec.get('attempts'))}</td></tr>")
    out.append(f"<tr><th>Worst balance</th><td>{esc(rec.get('worst_balance'))}</td></tr>")
    out.append(f"<tr><th>Balance</th><td>{esc(rec.get('balance'))}</td></tr>")
    out.append(f"<tr><th>Days to +12%</th><td>{esc(rec.get('days_to_12pct_display'))}</td></tr>")
    out.append(f"<tr><th>Ledger file</th><td><code>{esc(rec.get('ledger_file'))}</code></td></tr>")
    aud = rec.get("audit") or {}
    out.append(f"<tr><th>Checks</th><td>{'OK' if aud.get('ok') else 'FAIL'} — rows {esc(aud.get('rows'))}, open {esc(aud.get('open_trades'))}, closed {esc(aud.get('closed_trades'))}, balance sum {esc((aud.get('checks') or {}).get('balance_sum_ok'))}, no gaps in time {esc((aud.get('checks') or {}).get('no_gaps_in_time'))}</td></tr>")
    out.append("</table>")
    if rec.get("paths"):
        out.append("<table><tr><th>Path / attempt</th><th>Tier</th><th>Complete from</th><th>Balance</th>"
                   "<th>Worst balance</th><th>Closed</th><th>Open</th><th>Win rate</th><th>Status</th><th>Days to +12%</th></tr>")
        for p in rec.get("paths") or []:
            out.append(f"<tr><td>{esc(p.get('attempt_id'))}</td><td>{esc(p.get('tier'))}</td>"
                       f"<td>{esc(p.get('complete_from'))}</td><td>{esc(p.get('balance'))}</td>"
                       f"<td>{esc(p.get('worst_balance'))}</td><td>{esc(p.get('closed_trades'))}</td>"
                       f"<td>{esc(p.get('open_trades'))}</td><td>{esc(p.get('win_rate'))}</td>"
                       f"<td>{esc(p.get('status'))}</td><td>{esc(p.get('days_to_12pct_display'))}</td></tr>")
        out.append("</table>")
    jn = st.get("journal") or {}
    out.append("<h2>Scout's trade journal (from my own ledger)</h2>")
    if jn.get("ready"):
        out.append(f"<p><small>{esc(jn.get('source'))} Append-only files: "
                   f"<code>{esc(Path(str(jn.get('journal_file') or '')).name)}</code>, "
                   f"<code>{esc(Path(str(jn.get('coin_memory_file') or '')).name)}</code>. "
                   f"Overwatch access: {esc(jn.get('overwatch_access'))}.</small></p>")
        out.append(f"<p><b>{esc(jn.get('trades'))}</b> trades "
                   f"({esc(jn.get('closed'))} closed, {esc(jn.get('open'))} open), "
                   f"<b>{esc(jn.get('lessons'))}</b> lessons. "
                   f"Showing latest {len(jn.get('entries') or [])} trades.</p>")
        out.append("<table><tr><th>Opened</th><th>Closed</th><th>Coin</th><th>Status</th>"
                   "<th>Why I entered</th><th>What would prove me wrong</th><th>What happened</th>"
                   "<th>Exit</th><th>Lesson</th></tr>")
        for e in jn.get("entries") or []:
            ex = e.get("exit") or {}
            exit_txt = (f"{esc(ex.get('at'))} - {esc(ex.get('rule'))}" if ex else "none yet")
            out.append(f"<tr><td>{esc(e.get('opened_at'))}</td><td>{esc(e.get('closed_at') or '')}</td>"
                       f"<td>{esc(e.get('coin'))}</td>"
                       f"<td><span class='pill {esc(e.get('status'))}'>{esc(e.get('status'))}</span></td>"
                       f"<td>{esc(e.get('why_entered'))}</td>"
                       f"<td>{esc(e.get('what_would_prove_me_wrong'))}</td>"
                       f"<td>{esc(e.get('what_happened'))}</td>"
                       f"<td>{exit_txt}</td><td>{esc(e.get('lesson'))}</td></tr>")
        out.append("</table>")
        out.append("<h2>Scout's coin memory (from my own ledger)</h2>")
        out.append("<table><tr><th>Coin</th><th>Trades (closed / open)</th><th>Wins / losses / flat</th>"
                   "<th>Net</th><th>Fees</th><th>Best</th><th>Worst</th><th>When it works</th>"
                   "<th>When it fails</th><th>What changed</th><th>Last update</th></tr>")
        for c in jn.get("coins") or []:
            out.append(f"<tr><td><b>{esc(c.get('coin'))}</b></td>"
                       f"<td>{esc(c.get('closed_trades'))} / {esc(c.get('open_trades'))}</td>"
                       f"<td>{esc(c.get('wins'))} / {esc(c.get('losses'))} / {esc(c.get('flats'))}</td>"
                       f"<td>{_money(c.get('net_usd'))}</td><td>{_money(c.get('fees_usd'))}</td>"
                       f"<td>{_money(c.get('best_usd'))}</td><td>{_money(c.get('worst_usd'))}</td>"
                       f"<td>{esc(c.get('when_it_works'))}</td>"
                       f"<td>{esc(c.get('when_it_fails'))}</td>"
                       f"<td>{esc(c.get('what_changed'))}</td>"
                       f"<td>{esc(c.get('written_at'))}</td></tr>")
        out.append("</table>")
    else:
        out.append(f"<p><small>{esc(jn.get('error') or 'journal not ready')}</small></p>")
    bt = st.get("back_tape") or {}
    out.append("<h2>Back tape (strict unseen, 1 Jan - 12 Aug)</h2>")
    if bt.get("ready"):
        out.append(f"<p><small>{esc(bt.get('file'))} · {esc(bt.get('days'))} days · "
                   f"{esc(bt.get('unseen_days'))} unseen start days · "
                   f"score available {esc(bt.get('score_available'))} · "
                   f"matches active setting {esc(bt.get('score_setting_matches'))} · "
                   f"front days 92-122 read: {esc(bt.get('read_days_92_122'))}</small></p>")
        out.append("<table><tr><th>Tier</th><th>Paths</th><th>Wins</th><th>Losses</th>"
                   "<th>Floor hits</th><th>Trades</th><th>Trade win rate</th><th>Worst balance</th></tr>")
        for t in TIERS:
            r = (bt.get("tiers") or {}).get(t) or {}
            out.append(f"<tr><td>{TIER_LABEL[t]}</td><td>{esc(r.get('paths'))}</td>"
                       f"<td>{esc(r.get('wins'))}</td><td>{esc(r.get('losses'))}</td>"
                       f"<td>{esc(r.get('floor_hits'))}</td><td>{esc(r.get('trades'))}</td>"
                       f"<td>{esc(r.get('trade_win_rate'))}</td><td>{esc(r.get('worst_bal'))}</td></tr>")
        out.append("</table>")
    else:
        out.append(f"<p><small>{esc(bt.get('reason') or 'not ready')}</small></p>")
    out.append("<h2>Contest scoreboard</h2><table><tr><th>Tier</th><th>Reached +12%</th><th>Wins</th><th>Losses</th>"
               "<th>Attempts</th><th>First win attempt</th><th>First win days</th><th>Best days</th>"
               "<th>Worst on winning path</th><th>Worst all</th><th>Trade win rate</th></tr>")
    sb = st.get("contest_scoreboard") or {}
    for t in TIERS:
        r = sb.get(t) or {}
        out.append(f"<tr><td>{TIER_LABEL[t]}</td><td>{esc(r.get('reached_12pct'))}</td>"
                   f"<td>{esc(r.get('wins'))}</td><td>{esc(r.get('losses'))}</td>"
                   f"<td>{esc(r.get('attempts'))}</td><td>{esc(r.get('first_win_attempt'))}</td>"
                   f"<td>{esc(r.get('first_win_days'))}</td><td>{esc(r.get('best_days'))}</td>"
                   f"<td>{esc(r.get('worst_winning_path'))}</td><td>{esc(r.get('worst_bal_all'))}</td>"
                   f"<td>{esc(r.get('win_rate'))} ({esc(r.get('trade_wins'))}/{esc(r.get('trades'))})</td></tr>")
    out.append("</table>")
    out.append("<h2>Top candidates (recent contest tune)</h2><table><tr><th>Field</th><th>Value</th>"
               "<th>Passes</th><th>Best days</th><th>First pass attempt</th><th>Worst all</th></tr>")
    for c in st.get("top_candidates") or []:
        out.append(f"<tr><td>{esc(c.get('field'))}</td><td>{esc(c.get('value'))}</td>"
                   f"<td>{esc(c.get('pass_n'))}</td><td>{esc(c.get('best_days'))}</td>"
                   f"<td>{esc(c.get('first_pass_attempt'))}</td><td>{esc(c.get('worst_bal'))}</td></tr>")
    out.append("</table>")
    tp = st.get("tier_progress") or {}
    if tp:
        out.append(f"<h2>Promotion bar (trade win rate &gt; 75%)</h2><p><b>Promoted to:</b> {esc(tp.get('promoted_to'))}</p><table>"
                   "<tr><th>Tier</th><th>Trade win rate</th><th>Wins / losses</th><th>Tuned</th></tr>")
        for t in TIERS:
            d = (tp.get("tiers") or {}).get(t) or {}
            out.append(f"<tr><td>{TIER_LABEL[t]}</td><td>{esc(d.get('win_rate'))}</td>"
                       f"<td>{esc(d.get('wins'))} / {esc(d.get('losses'))}</td><td>{esc(d.get('tuned'))}</td></tr>")
        out.append("</table>")
    out.append("</body></html>")
    return "".join(out)


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/state.json", "/state", "/health.json"):
            body = json.dumps(state(), indent=2).encode("utf-8")
            ctype = "application/json; charset=utf-8"
        elif path in ("/", "/index.html"):
            body = page(state()).encode("utf-8")
            ctype = "text/html; charset=utf-8"
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
