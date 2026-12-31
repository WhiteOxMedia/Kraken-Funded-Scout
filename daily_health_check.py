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
import ast
import json
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import health_check

ROOT = Path(__file__).resolve().parent
BOT_DIR = ROOT.parent / "kraken_xrp_trading_bot"
SANDBOX = (ROOT.parent / "scout_sandbox"
           if (ROOT.parent / "scout_sandbox").is_dir()
           else ROOT / "sandbox")
RESULT_FILE = ROOT / "daily_health_check.json"
STATE_FILE = ROOT / "daily_health_check_state.json"
HEARTBEAT_FILE = ROOT / "logs" / "daily_health_check.hb"
PID_FILE = ROOT / "daily_health_check.pid"
DEFAULT_AT = "08:05"
TIDEBAR_MAX_AGE_DAYS = 8.0
# The expected paper books are read from the code that writes them, not from a
# list kept here.  These are the writer source files in the sandbox:
#   family_rel_paper_books.py         BOOKS dict (family-relative books)
#   watch_list_paper_books.py         BOOKS dict (watch-path books)
#   watch_list_avax_dip_forward.py    BOOK_KEY   (AVAX dip watch-path book)
#   watch_list_fast_zec_sui_near_forward.py BOOK_KEY (fast ZEC/SUI/NEAR book)
#   watch_list_fast_zec_forward.py    BOOK_KEY   (fast ZECUSD-alone book)
#   watch_list_funded100k_forward.py  BOOK_KEY   (Funded $100k 10-slot book)
# The watch-list runner also takes extra books from these config maps:
#   wide_forward_books.json           wide-hunt books
#   champion_mover_forward_books.json champion-mover books
# A key added to any of those is expected here with no edit to this file.
PAPER_BOOK_WRITER_FILES = (
    "family_rel_paper_books.py",
    "watch_list_paper_books.py",
    "watch_list_avax_dip_forward.py",
    "watch_list_fast_zec_sui_near_forward.py",
    "watch_list_fast_zec_forward.py",
    "watch_list_funded100k_forward.py",
)
PAPER_BOOK_EXTRA_CONFIGS = (
    "wide_forward_books.json",
    "champion_mover_forward_books.json",
)
# Kept records only.  These books are not run, but their tally is kept on
# purpose (the AVAX hold-60 book and the goal-5 hold-90 book are the records
# of the books replaced by the goal-12 + cushion hold-90 book).
PAPER_BOOK_RETIRED = (
    "watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60",
    "watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90",
)
# One-off two-book forward tracker (paper only).  Its writer,
# paper_forward_s25_livestack_2026_12_29.py, uses its own tally name instead
# of paper_forward_<book key>_tally.json, so it is listed here by tally name.
PAPER_BOOK_EXTRA_TALLIES = (
    "paper_forward_s25_livestack_2026_12_29_tally.json",
)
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


def _writer_book_keys(path: Path) -> tuple[list[str], str | None]:
    """Read BOOKS keys (or BOOK_KEY) from a writer source without importing it."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [], f"{path.name}: {exc}"
    keys: list[str] = []
    bad_key = False
    saw_books = False
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names = [node.target.id]
            value = node.value
        else:
            continue
        if value is None:
            continue
        if "BOOKS" in names and isinstance(value, ast.Dict):
            saw_books = True
            for k in value.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    keys.append(k.value)
                else:
                    bad_key = True
        elif ("BOOK_KEY" in names and isinstance(value, ast.Constant)
              and isinstance(value.value, str)):
            saw_books = True
            keys.append(value.value)
    if bad_key:
        return keys, f"{path.name}: BOOKS has a key that is not a plain string"
    if not saw_books or not keys:
        return [], f"{path.name}: no BOOKS or BOOK_KEY found"
    return keys, None


def paper_book_keys(sandbox: Path | None = None) -> tuple[list[str], list[str]]:
    """Return (expected book keys, source errors) read from the writer code."""
    sandbox = Path(sandbox) if sandbox is not None else SANDBOX
    keys: list[str] = list(PAPER_BOOK_RETIRED)
    errors: list[str] = []
    for name in PAPER_BOOK_WRITER_FILES:
        found, err = _writer_book_keys(sandbox / name)
        keys.extend(found)
        if err:
            errors.append(err)
    for name in PAPER_BOOK_EXTRA_CONFIGS:
        try:
            doc = json.loads((sandbox / name).read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or not doc:
                raise ValueError("not a non-empty book map")
            keys.extend(doc.keys())
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    seen: set[str] = set()
    unique: list[str] = []
    for k in keys:
        if k not in seen:
            seen.add(k)
            unique.append(k)
    return unique, errors


def paper_book_expected(sandbox: Path | None = None) -> list[str]:
    keys, _ = paper_book_keys(sandbox)
    names = [f"paper_forward_{k}_tally.json" for k in keys]
    names.extend(PAPER_BOOK_EXTRA_TALLIES)
    return names


def _paper_tally_files(sandbox: Path | None = None) -> list[Path]:
    sandbox = Path(sandbox) if sandbox is not None else SANDBOX
    try:
        return sorted(sandbox.glob("paper_forward_*_tally.json"))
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

    wire = report.get("wire")
    if isinstance(wire, dict):
        failures = wire.get("failures") or []
        if wire.get("ok"):
            parts.append({"part": "data:wire_health", "group": "data",
                          "status": "PASS",
                          "detail": f"{len(wire.get('inputs') or [])} live wires"})
        else:
            for f in failures:
                parts.append({"part": f"wire:{f.get('name')}",
                              "group": "wire", "status": "FAIL",
                              "detail": str(f.get("reason") or "")})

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

    # The expected paper book tallies come from the writer code.  Every book
    # the writer code names must have a tally, and no tally for an unknown book
    # may appear on disk.
    found = {p.name for p in _paper_tally_files()}
    keys, source_errors = paper_book_keys()
    expected = ({f"paper_forward_{k}_tally.json" for k in keys}
                | set(PAPER_BOOK_EXTRA_TALLIES))
    missing = sorted(expected - found)
    unexpected = sorted(found - expected)
    if not source_errors and not missing and not unexpected:
        parts.append({"part": "data:paper_books", "group": "data",
                      "status": "PASS",
                      "detail": f"{len(found)} tallies found, all "
                                f"expected books present (expected list read "
                                f"from writer code)"})
    else:
        detail = (f"{len(found)} tallies found (expected "
                  f"{len(expected)})")
        if source_errors:
            detail += "; source not readable: " + "; ".join(source_errors)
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
