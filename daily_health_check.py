"""Daily read-only health check with one result file and one Scout Pro push.

Runs the whole existing health_check.py pass once a day on the Scout schedule.
Writes ONE result file (daily_health_check.json) with PASS / WARN / FAIL for
each part.  The console reads that file in its own panel.  The phone push uses
the Scout Pro ntfy path, with a per-day state guard so it sends at most once a
day.  Read-only on money and rules: no restarts, no dial changes, no orders.

CLI:
    python daily_health_check.py --loop
    python daily_health_check.py --once [--no-push]
    python daily_health_check.py --once --simulate-fail scanner --topic-empty
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import health_check

ROOT = Path(__file__).resolve().parent
BOT_DIR = ROOT.parent / "kraken_xrp_trading_bot"
SANDBOX = ROOT.parent / "scout_sandbox"
RESULT_FILE = ROOT / "daily_health_check.json"
STATE_FILE = ROOT / "daily_health_check_state.json"
HEARTBEAT_FILE = ROOT / "logs" / "daily_health_check.hb"
PID_FILE = ROOT / "daily_health_check.pid"
DEFAULT_AT = "08:05"
TIDEBAR_MAX_AGE_DAYS = 8.0
PAPER_BOOK_KEYS = (
    # Eight family-relative books.
    "family_rel2_aixbtusd",
    "family_rel2_ethusd",
    "family_rel2_solusd",
    "family_rel5_ldousd",
    "family_rel5_suiusd",
    "family_rel5_uniusd",
    "family_rel5_wifusd",
    "family_rel6_ondousd",
    # Three watch-path books.
    "watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60",  # kept record, hold 60
    "watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90",  # active book, hold 90
    "watchpath_ondo_p050_w60_c40",
    "watchpath_sol_p100_w120_notrail",
    "watchpath_uni_p100_w180_c30",
)
PAPER_BOOK_EXPECTED = tuple(f"paper_forward_{k}_tally.json"
                           for k in PAPER_BOOK_KEYS)
MST = ZoneInfo("America/Denver")


def _now_local() -> datetime:
    return datetime.now(MST)


def _atomic_write(path: Path, doc) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False),
                   encoding="utf-8")
    os.replace(tmp, path)


def _load_state(path: Path = STATE_FILE) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            return doc
    except Exception:
        pass
    return {}


def _beat() -> None:
    try:
        HEARTBEAT_FILE.parent.mkdir(parents=True, exist_ok=True)
        HEARTBEAT_FILE.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


def _paper_tally_files() -> list[Path]:
    try:
        family = list(SANDBOX.glob("paper_forward_family_rel*_tally.json"))
        watch = list(SANDBOX.glob("paper_forward_watchpath_*_tally.json"))
        return sorted(family + watch)
    except Exception:
        return []


def build_parts(report: dict | None = None, root: Path = ROOT,
                bot_dir: Path = BOT_DIR,
                simulate_fail: str | None = None) -> list[dict]:
    """Turn the whole health pass into PASS/WARN/FAIL rows, one per part."""
    report = report if report is not None else health_check.run_health(
        root=root, bot_dir=bot_dir)
    parts: list[dict] = []
    for name, ok, detail in report.get("processes") or []:
        parts.append({"part": f"process:{name}", "group": "process",
                      "status": "PASS" if ok else "FAIL",
                      "detail": str(detail)})
    for name, ok, detail in report.get("ledgers") or []:
        parts.append({"part": f"ledger:{name}", "group": "ledger",
                      "status": "PASS" if ok else "FAIL",
                      "detail": str(detail)})

    # The bot's repaired plan settings file must be present and readable.
    ps = Path(bot_dir) / "plan_settings.json"
    try:
        if ps.exists():
            doc = json.loads(ps.read_text(encoding="utf-8"))
            sleeves = {k: v for k, v in (doc.get("sleeves") or {}).items()
                       if v}
            parts.append({"part": "bot:plan_settings", "group": "config",
                          "status": "PASS",
                          "detail": f"present; {len(sleeves)} active sleeve rule(s)"})
        else:
            parts.append({"part": "bot:plan_settings", "group": "config",
                          "status": "FAIL",
                          "detail": "plan_settings.json is missing"})
    except Exception as exc:
        parts.append({"part": "bot:plan_settings", "group": "config",
                      "status": "FAIL",
                      "detail": f"unreadable: {exc}"})

    # Tide bar freshness is a warning, never a money-path failure.
    tb = Path(root) / "_tidebarweekly.json"
    try:
        age_days = (time.time() - tb.stat().st_mtime) / 86400.0
        if age_days > TIDEBAR_MAX_AGE_DAYS:
            parts.append({"part": "data:tidebar_weekly", "group": "data",
                          "status": "WARN",
                          "detail": f"{age_days:.1f} days old (limit "
                                    f"{TIDEBAR_MAX_AGE_DAYS:.0f})"})
        else:
            parts.append({"part": "data:tidebar_weekly", "group": "data",
                          "status": "PASS",
                          "detail": f"fresh ({age_days:.2f} days old)"})
    except Exception as exc:
        parts.append({"part": "data:tidebar_weekly", "group": "data",
                      "status": "WARN",
                      "detail": f"not readable: {exc}"})

    # The expected paper book tallies must exist on disk, and no unexpected
    # family or watch-path tally may appear.
    found = {p.name for p in _paper_tally_files()}
    expected = set(PAPER_BOOK_EXPECTED)
    missing = sorted(expected - found)
    unexpected = sorted(found - expected)
    if not missing and not unexpected:
        parts.append({"part": "data:paper_books", "group": "data",
                      "status": "PASS",
                      "detail": f"{len(expected)} tallies found, all "
                                f"expected books present"})
    else:
        detail = (f"{len(found)} tallies found (expected "
                  f"{len(expected)})")
        if missing:
            detail += "; missing: " + ", ".join(missing)
        if unexpected:
            detail += "; unexpected: " + ", ".join(unexpected)
        parts.append({"part": "data:paper_books", "group": "data",
                      "status": "WARN",
                      "detail": detail})

    if simulate_fail:
        parts.append({"part": f"simulated:{simulate_fail}", "group": "test",
                      "status": "FAIL",
                      "detail": "simulated failure for the test path"})
    return parts


def overall_for(parts: list[dict]) -> str:
    if any(p.get("status") == "FAIL" for p in parts):
        return "FAIL"
    if any(p.get("status") == "WARN" for p in parts):
        return "WARN"
    return "PASS"


def result_message(doc: dict) -> str:
    """One phone-push text: pass = all good; fail names failed parts;
    warnings ride in the same message."""
    overall = doc.get("overall") or "FAIL"
    parts = doc.get("parts") or []
    fails = [p for p in parts if p.get("status") == "FAIL"]
    warns = [p for p in parts if p.get("status") == "WARN"]
    head = f"Scout daily health {overall} — {doc.get('date')} {doc.get('checked_at')}"
    if overall == "PASS":
        return f"{head}\nAll good. {len(parts)} checks passed."
    lines = [head]
    if fails:
        lines.append("FAIL: " + "; ".join(
            f"{p.get('part')} ({p.get('detail')})" for p in fails))
    if warns:
        lines.append("WARN: " + "; ".join(
            f"{p.get('part')} ({p.get('detail')})" for p in warns))
    if fails:
        lines.append(f"{len(parts) - len(fails)} other checks did not fail.")
    return "\n".join(lines)


def _default_push(text: str, prio: str, topic_override=None,
                  record_file=None) -> dict:
    """Same Scout Pro ntfy path as the scanner."""
    try:
        import background_scanner as bs
        ok = bs._send_ntfy(
            text, prio, "daily_health", title="Scout Pro", kind="health",
            mode="live", topic_override=topic_override,
            record_file=record_file)
        return {"ok": bool(ok), "sent": bool(ok), "title": "Scout Pro",
                "kind": "health", "attempt": "daily_health"}
    except Exception as exc:
        return {"ok": False, "sent": False, "title": "Scout Pro",
                "kind": "health", "attempt": "daily_health",
                "error": str(exc)[:300]}


def run_once(result_path: Path = RESULT_FILE,
             state_path: Path = STATE_FILE,
             simulate_fail: str | None = None,
             no_push: bool = False,
             topic_override=None,
             record_file=None,
             push_fn=None,
             report: dict | None = None,
             root: Path = ROOT,
             bot_dir: Path = BOT_DIR,
             update_state: bool = True) -> dict:
    """One whole health pass -> one result file (and at most one push/day)."""
    now = _now_local()
    today = now.strftime("%Y-%m-%d")
    parts = build_parts(report=report, root=root, bot_dir=bot_dir,
                        simulate_fail=simulate_fail)
    overall = overall_for(parts)
    state = _load_state(state_path)
    doc = {
        "checked_at": now.isoformat(timespec="seconds"),
        "date": today,
        "overall": overall,
        "read_only": True,
        "parts": parts,
        "counts": {
            "PASS": sum(1 for p in parts if p["status"] == "PASS"),
            "WARN": sum(1 for p in parts if p["status"] == "WARN"),
            "FAIL": sum(1 for p in parts if p["status"] == "FAIL"),
        },
        "sent": False,
        "push": None,
    }
    if no_push:
        doc["push"] = {"ok": False, "sent": False,
                       "skipped": "manual_no_push"}
    elif state.get("last_push_date") == today:
        doc["push"] = {"ok": False, "sent": False,
                       "skipped": "already_pushed_today"}
    else:
        text = result_message(doc)
        prio = "high" if overall == "FAIL" else "default"
        fn = push_fn or _default_push
        try:
            res = fn(text, prio, topic_override, record_file)
            if not isinstance(res, dict):
                res = {"ok": bool(res), "sent": bool(res)}
        except Exception as exc:
            res = {"ok": False, "sent": False, "error": str(exc)[:300]}
        res.setdefault("title", "Scout Pro")
        res.setdefault("kind", "health")
        res.setdefault("attempt", "daily_health")
        doc["sent"] = bool(res.get("sent"))
        doc["push"] = res
        if update_state:
            state["last_push_date"] = today
            state["last_push_at"] = now.isoformat(timespec="seconds")
            state["last_push_sent"] = doc["sent"]
    _atomic_write(result_path, doc)
    if update_state:
        state["last_run_date"] = today
        state["last_checked_at"] = doc["checked_at"]
        state["overall"] = overall
        _atomic_write(state_path, state)
    return doc


def _due(now: datetime, at_hm: str) -> bool:
    try:
        hh, mm = [int(x) for x in at_hm.split(":", 1)]
    except Exception:
        hh, mm = 8, 5
    return (now.hour, now.minute) >= (hh, mm)


def run_loop(at_hm: str = DEFAULT_AT, interval_s: float = 30.0) -> None:
    try:
        PID_FILE.write_text(str(os.getpid()), encoding="ascii")
    except OSError:
        pass
    while True:
        _beat()
        try:
            now = _now_local()
            today = now.strftime("%Y-%m-%d")
            state = _load_state(STATE_FILE)
            if state.get("last_run_date") != today and _due(now, at_hm):
                doc = run_once()
                print(f"[{now.isoformat(timespec='seconds')}] daily health "
                      f"{doc.get('overall')} sent={doc.get('sent')}", flush=True)
        except Exception as exc:
            print(f"daily health loop error: {exc}", flush=True)
        time.sleep(max(5.0, float(interval_s)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Scout daily health check")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--at", default=DEFAULT_AT, help="local daily time HH:MM")
    ap.add_argument("--interval", type=float, default=30.0)
    ap.add_argument("--simulate-fail", default=None,
                    help="add a synthetic FAIL part for the test path")
    ap.add_argument("--no-push", action="store_true",
                    help="skip the phone push for a manual test")
    ap.add_argument("--topic-empty", action="store_true",
                    help="test the push fail path with no topic (no network)")
    ap.add_argument("--result-file", default=str(RESULT_FILE))
    ap.add_argument("--state-file", default=str(STATE_FILE))
    ap.add_argument("--push-log", default=None)
    args = ap.parse_args(argv)
    if args.loop:
        run_loop(at_hm=args.at, interval_s=args.interval)
        return 0
    doc = run_once(
        result_path=Path(args.result_file),
        state_path=Path(args.state_file),
        simulate_fail=args.simulate_fail,
        no_push=args.no_push,
        topic_override="" if args.topic_empty else None,
        record_file=args.push_log,
    )
    print(json.dumps(doc, indent=1, ensure_ascii=False))
    return 0 if doc.get("overall") != "FAIL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
