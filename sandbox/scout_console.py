"""Scout console rebuilt for Overwatch and readable for Anthony.

GET /            short readable HTML page
GET /state.json  short machine-readable state:
                 job_running, last_result, current_config, contest_scoreboard,
                 top_candidates, tier_progress, recent_log, generated_at
"""
import json
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIERS = ["1k", "10k", "25k", "100k"]
TIER_LABEL = {"1k": "$1,000", "10k": "$10,000", "25k": "$25,000", "100k": "$100,000"}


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
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            rows.append(json.loads(line))
        except Exception:
            pass
    return rows[-n:]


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


def state():
    ow = _read_state()
    cfg = _read_json("racer_config.json", {})
    contest = _read_json("contest_results.json", {})
    jobs = ow.get("jobs_done") or []
    last = jobs[-1] if jobs else {}
    log = _read_jsonl("overwatch.log", 8)
    promos = _read_jsonl("promotions.jsonl", 3)
    return {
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
            "last_controller_write": cfg.get("last_controller_write"),
            "proven_ranges": cfg.get("proven_ranges"),
            "tier_progress": cfg.get("tier_progress"),
        },
        "contest_scoreboard": contest.get("tiers", {}),
        "scout_record": _scout_record(),
        "back_tape": _back_tape(),
        "top_candidates": _top_candidates(10),
        "tier_progress": cfg.get("tier_progress") or ow.get("tier_progress"),
        "console_read_at": ow.get("console_read_at"),
        "recent_log": [{k: e.get(k) for k in ("at", "event", "job", "changed", "best_gate")}
                       for e in log[-8:]],
        "recent_promotions": promos,
    }


def page(st):
    esc = lambda x: (str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    j = st.get("job_running") or {}
    cfg = (st.get("current_config") or {}).get("active_setting") or {}
    last = st.get("last_result") or {}
    out = ["<!doctype html><html><head><meta charset='utf-8'><title>Scout Console</title>",
           "<style>body{font-family:system-ui,Arial,sans-serif;margin:18px;background:#f7f9fb;color:#17202a}",
           "table{border-collapse:collapse;width:100%;background:#fff;font-size:13px;margin:6px 0 16px}",
           "th,td{border:1px solid #d7dde3;padding:5px 7px;text-align:left}th{background:#eaf0f5}",
           "code{background:#eef2f6;padding:1px 4px;border-radius:3px}small{color:#5b6770}</style></head><body>"]
    out.append("<h1>Scout Console — Overwatch state</h1>")
    out.append(f"<p><small>Updated {esc(st.get('generated_at'))} UTC. Also available as <a href='/state.json'>/state.json</a>.</small></p>")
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
    out.append(f"<tr><th>Last write</th><td>{esc((st.get('current_config') or {}).get('last_controller_write'))}</td></tr></table>")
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
