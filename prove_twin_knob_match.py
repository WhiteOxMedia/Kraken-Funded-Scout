"""PROVE THE TWIN IS A TRUE TWIN: knob-by-knob match on the same trades.

Replays the same live trades through two isolated processes:

  chain "live"  -> live_learners.after_close (the live close path)
  chain "twin"  -> twin_learners.after_close (the twin close path)

and compares EVERY knob, dial and switch after EVERY trade. It also checks
that every knob move obeys knob_registry's max step and hard rails, and,
when the live process has written knob_log.jsonl, compares the twin chain
against the live-logged values for the same trades.

Run:
  python prove_twin_knob_match.py                 # last 60 live trades
  python prove_twin_knob_match.py --trades 120
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TRADES_SRC = ROOT / "contest_trades.jsonl"
LIVE_LOG = ROOT / "knob_log.jsonl"
TMP_ACCOUNT_ID = "2026-01-01T00:00:00-07:00"


def _iso(ts):
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat()


def load_trades(limit=60):
    rows = []
    try:
        with open(TRADES_SRC, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict):
                    continue
                if row.get("applied") is not True or row.get("pnl_net") is None:
                    continue
                if not row.get("sold_at"):
                    continue
                rows.append(row)
    except OSError:
        return []
    rows.sort(key=lambda r: str(r.get("sold_at")))
    return rows[-int(limit):]


def _write_json(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, default=str)
    os.replace(tmp, path)


def _set_env(d: Path) -> None:
    env = {
        "SCOUT_OVERWATCH_STATE": d / "overwatch_state.json",
        "SCOUT_OVERWATCH_LEARNING": d / "overwatch_learning.json",
        "SCOUT_HINDSIGHT_LOG": d / "overwatch_hindsight.jsonl",
        "SCOUT_HINDSIGHT_CURSOR": d / "overwatch_hindsight_cursor.json",
        "SCOUT_HINDSIGHT_NUMBER": d / "contest_account.json",
        "SCOUT_PROFIT_GUARD_STATE": d / "profit_guard_state.json",
        "SCOUT_META_STATE": d / "meta_layers_state.json",
        "SCOUT_DISCIPLINE_STATE": d / "discipline_state.json",
        "SCOUT_DISCIPLINE_SUPPRESSIONS": d / "popup_suppressions.jsonl",
        "SCOUT_DISCIPLINE_VOICE": d / "voice_log.jsonl",
        "SCOUT_SURVIVAL_GUARD_STATE": d / "survival_guard_state.json",
        "SCOUT_GATE_LEARNING_STATE": d / "overwatch_gate_learning.json",
        "SCOUT_GATE_DECISIONS": d / "overwatch_gate_decisions.jsonl",
        "SCOUT_GATE_RULES": d / "overwatch_gate_rules.json",
        "SCOUT_CLIMB_RULES": d / "climb_rules.json",
        "SCOUT_GATE_TELEMETRY": d / "gate_telemetry.jsonl",
        "SCOUT_GATE_LEDGERS": d / "popup_suppressions.jsonl",
        "SCOUT_AUTO_ADJUST_DIR": d / "auto_adjust",
        "SCOUT_KNOB_LOG": d / "knob_log.jsonl",
        "SCOUT_CONTEST_ACCOUNT_FILE": d / "contest_account.json",
        "SCOUT_CONTEST_TRADES_FILE": d / "contest_trades.jsonl",
        "SCOUT_LIVE_TRADES_FILE": d / "live_trades.jsonl",
        "SCOUT_POPUPS_FILE": d / "popups.jsonl",
        "SCOUT_COMBO_SCOREBOARD": d / "contest_combo_scoreboard.json",
        "SCOUT_TWIN_STATE_DIR": d,
    }
    for key, val in env.items():
        os.environ[key] = str(val)


def _run_chain(chain: str, trades_file: Path, state_dir: Path,
               out_file: Path) -> int:
    _set_env(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    for name in ("live_trades.jsonl", "contest_trades.jsonl",
                 "knob_log.jsonl", "overwatch_state.json",
                 "overwatch_learning.json", "overwatch_hindsight.jsonl",
                 "overwatch_hindsight_cursor.json", "profit_guard_state.json",
                 "meta_layers_state.json", "discipline_state.json",
                 "popup_suppressions.jsonl", "voice_log.jsonl",
                 "survival_guard_state.json", "overwatch_gate_learning.json",
                 "overwatch_gate_decisions.jsonl", "overwatch_gate_rules.json",
                 "climb_rules.json", "gate_telemetry.jsonl", "popups.jsonl"):
        try:
            (state_dir / name).unlink()
        except OSError:
            pass
    (state_dir / "live_trades.jsonl").write_text("", encoding="utf-8")
    (state_dir / "contest_trades.jsonl").write_text("", encoding="utf-8")
    trades = json.loads(Path(trades_file).read_text(encoding="utf-8"))
    P = 1000.0
    cash = P
    peak = P
    account = {
        "tier": 1000, "contest_size": P, "start_balance": P,
        "current_balance": cash, "contest_high": peak, "contest_low": P,
        "phase": "CONTEST", "contest_id": TMP_ACCOUNT_ID,
    }
    _write_json(state_dir / "contest_account.json", account)

    import knob_registry as kr
    import live_learners as ll
    import twin_learners as tl
    import survival_guard as sg

    out = []
    guard_state = None
    for t in trades:
        net = float(t.get("net") or 0.0)
        cash = round(cash + net, 4)
        peak = max(peak, cash)
        account.update({"current_balance": cash, "contest_high": peak,
                        "updated_at": _iso(t.get("ts") or 0)})
        _write_json(state_dir / "contest_account.json", account)
        dt = datetime.fromisoformat(str(t.get("sold_at")))
        close_row = {
            "sold_at": dt.isoformat(), "pair": t.get("pair"),
            "entry": float(t.get("entry") or 1.0),
            "exit": float(t.get("exit") or 1.0),
            "size": float(t.get("size") or 0.0),
            "pnl_net": net, "balance_after": cash, "applied": True,
            "closed_by": t.get("closed_by") or "racer_live",
            "exit_reason": t.get("exit_reason") or "replay close",
            "goal_pct": t.get("goal_pct"),
        }
        if chain == "live":
            with open(state_dir / "contest_trades.jsonl", "a",
                      encoding="utf-8") as fh:
                fh.write(json.dumps(close_row, default=str) + "\n")
            res = ll.after_close(
                trade_id=str(t.get("trade_id") or ""),
                pair=str(t.get("pair") or ""), net=net, balance=cash,
                applied=True, row=close_row,
                watch={"pair": t.get("pair"),
                       "entry": close_row["entry"],
                       "high": max(close_row["entry"], close_row["exit"]),
                       "goal_pct": t.get("goal_pct")},
                source="live_replay", contest_size=P)
            stages = res.get("stages") or []
            after = res.get("after") or kr.snapshot()
            before = res.get("before") or {}
        else:
            before = kr.snapshot()
            g = sg.Guard(cfg=None, path=None, state=guard_state)
            g.on_trade(net, cash, P, now=dt.astimezone(timezone.utc),
                       persist=False)
            guard_state = g.state
            res = tl.after_close(
                ts=dt.timestamp(), trade_id=str(t.get("trade_id") or ""),
                pair=str(t.get("pair") or ""), entry=close_row["entry"],
                exit_px=close_row["exit"], size=close_row["size"],
                net=net, cash=cash, P=P,
                closed_by=str(t.get("closed_by") or "racer_live"),
                goal_pct=t.get("goal_pct"), peak=peak,
                guard_state=guard_state, before=before)
            stages = res.get("stages") or []
            after = res.get("after") or kr.snapshot()
        out.append({
            "trade_id": str(t.get("trade_id") or ""),
            "pair": t.get("pair"),
            "sold_at": dt.isoformat(),
            "net": net,
            "before": before,
            "after": after,
            "changed": {k: {"from": before.get(k), "to": v}
                        for k, v in (after or {}).items()
                        if before.get(k) != v},
            "limit_violations": kr.limit_violations(before, after, stages),
        })
    _write_json(Path(out_file), out)
    return 0


def _compare(live_rows, twin_rows, live_logged=None):
    mismatches = []
    trades = max(len(live_rows), len(twin_rows))
    for i in range(trades):
        lr = live_rows[i] if i < len(live_rows) else {}
        tr = twin_rows[i] if i < len(twin_rows) else {}
        la = lr.get("after") or {}
        ta = tr.get("after") or {}
        for key in sorted(set(la) | set(ta)):
            if la.get(key) != ta.get(key):
                mismatches.append({
                    "trade": i, "trade_id": lr.get("trade_id"),
                    "knob": key, "live": la.get(key), "twin": ta.get(key)})
    # compare against the live's own logged knob values (when present)
    logged_checks = 0
    if live_logged:
        logged_by_id = {}
        for row in live_logged:
            logged_by_id.setdefault(str(row.get("trade_id") or ""), row)
        for tr in twin_rows:
            row = logged_by_id.get(str(tr.get("trade_id") or ""))
            if not row:
                continue
            logged_checks += 1
            la = row.get("after") or {}
            ta = tr.get("after") or {}
            for key in sorted(set(la) | set(ta)):
                if key in la and key in ta and la.get(key) != ta.get(key):
                    mismatches.append({
                        "trade_id": tr.get("trade_id"), "knob": key,
                        "live_logged": la.get(key), "twin": ta.get(key),
                        "source": "live_knob_log"})
    return mismatches, logged_checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chain", choices=["live", "twin"], default=None)
    ap.add_argument("--dir", default=None)
    ap.add_argument("--trades-file", default=None)
    ap.add_argument("--out-file", default=None)
    ap.add_argument("--trades", type=int, default=60)
    ap.add_argument("--report", default=str(ROOT / "TWIN_KNOB_MATCH_REPORT.md"))
    ap.add_argument("--json", default=str(ROOT / "TWIN_KNOB_MATCH_REPORT.json"))
    args = ap.parse_args()
    if args.chain:
        return _run_chain(args.chain, Path(args.trades_file), Path(args.dir),
                          Path(args.out_file))

    live = load_trades(args.trades)
    if not live:
        print("no applied live trades in contest_trades.jsonl")
        return 2
    tmp = Path(tempfile.mkdtemp(prefix="twin_knob_match_"))
    tfile = tmp / "trades.json"
    seq = []
    for r in live:
        try:
            dt = datetime.fromisoformat(str(r["sold_at"]))
        except (TypeError, ValueError):
            continue
        seq.append({
            "trade_id": str(r.get("trade_id") or r.get("racer_key")
                            or f"{r.get('pair')}|{r.get('sold_at')}"),
            "pair": r.get("pair"), "net": float(r.get("pnl_net") or 0.0),
            "entry": r.get("entry"), "exit": r.get("exit"),
            "size": r.get("size"), "goal_pct": r.get("goal_pct"),
            "closed_by": r.get("closed_by"), "sold_at": dt.isoformat(),
            "exit_reason": r.get("exit_reason"),
            "ts": dt.timestamp(),
        })
    tfile.write_text(json.dumps(seq), encoding="utf-8")
    py = sys.executable
    live_out = tmp / "live_out.json"
    twin_out = tmp / "twin_out.json"
    for chain, out in (("live", live_out), ("twin", twin_out)):
        rc = subprocess.run(
            [py, str(Path(__file__).resolve()), "--chain", chain,
             "--dir", str(tmp / chain), "--trades-file", str(tfile),
             "--out-file", str(out)],
            cwd=str(ROOT), capture_output=True, text=True)
        if rc.returncode != 0:
            print(f"chain {chain} failed rc={rc.returncode}\n{rc.stderr[-2000:]}")
            return 3
    live_rows = json.loads(live_out.read_text(encoding="utf-8"))
    twin_rows = json.loads(twin_out.read_text(encoding="utf-8"))
    live_logged = None
    if LIVE_LOG.exists():
        try:
            live_logged = [json.loads(l) for l in
                           LIVE_LOG.read_text(encoding="utf-8").splitlines()
                           if l.strip()]
        except Exception:
            live_logged = None
    mismatches, logged_checks = _compare(live_rows, twin_rows, live_logged)
    limit_viol = []
    for side, rows in (("live", live_rows), ("twin", twin_rows)):
        for i, r in enumerate(rows):
            for v in r.get("limit_violations") or []:
                limit_viol.append({"side": side, "trade": i, **v})
    moved = []
    for i, r in enumerate(twin_rows):
        if r.get("changed"):
            moved.append({"trade": i, "trade_id": r.get("trade_id"),
                          "pair": r.get("pair"), "changed": r["changed"]})
    lines = [
        "# TWIN vs LIVE KNOB MATCH REPORT",
        "",
        f"- generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        f"- trades replayed (same live trades, same start): {len(live_rows)}",
        f"- knobs compared per trade: {len((live_rows[0].get('after') or {})) if live_rows else 0}",
        f"- mismatches: {len(mismatches)}",
        f"- knob moves outside max step / hard limits: {len(limit_viol)}",
        f"- live knob_log.jsonl rows compared: {logged_checks}",
        "",
        "## Per-trade knob comparison",
        "",
        "| # | trade_id | pair | net | live vs twin | knob moves |",
        "|---|---|---|---|---|---|",
    ]
    for i, (lr, tr) in enumerate(zip(live_rows, twin_rows)):
        ok = "MATCH" if not any(m.get("trade") == i for m in mismatches) else "MISMATCH"
        ch = tr.get("changed") or {}
        ch_txt = ", ".join(f"{k}: {ch[k]['from']}->{ch[k]['to']}"
                           for k in sorted(ch)) or "none"
        lines.append(f"| {i} | {lr.get('trade_id')} | {lr.get('pair')} | "
                     f"{lr.get('net')} | {ok} | {ch_txt} |")
    if mismatches:
        lines += ["", "## Mismatches", ""]
        for m in mismatches[:100]:
            lines.append(f"- {json.dumps(m, default=str)}")
    if limit_viol:
        lines += ["", "## Limit violations", ""]
        for v in limit_viol[:100]:
            lines.append(f"- {json.dumps(v, default=str)}")
    lines += ["", "## Knob states after the last trade (live chain == twin chain)", "",
              "```json", json.dumps(live_rows[-1].get("after") if live_rows else {},
                                    indent=1, sort_keys=True), "```", ""]
    Path(args.report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    doc = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "trades": len(live_rows),
        "knobs_compared": len((live_rows[0].get("after") or {})) if live_rows else 0,
        "mismatches": mismatches,
        "limit_violations": limit_viol,
        "live_logged_rows_compared": logged_checks,
        "knob_moves": moved,
        "final_knobs": live_rows[-1].get("after") if live_rows else {},
    }
    Path(args.json).write_text(json.dumps(doc, indent=1, default=str) + "\n",
                               encoding="utf-8")
    print(json.dumps({
        "trades": doc["trades"], "knobs_compared": doc["knobs_compared"],
        "mismatches": len(mismatches), "limit_violations": len(limit_viol),
        "live_logged_rows_compared": logged_checks,
        "knob_moves": len(moved)}, indent=1))
    return 0 if not mismatches and not limit_viol else 1


if __name__ == "__main__":
    raise SystemExit(main())
