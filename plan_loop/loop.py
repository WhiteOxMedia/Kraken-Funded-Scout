"""The self-improving loop: test, promote, watch live prices, demote.

Paper mode (default) writes ONLY under ``kraken_scout/paper_plan_loop/``:
  state.json        champions, ladder, expectations, rankings, paper results
  settings.json     the small settings file the bot reads (rungs + sleeves)
  changes.jsonl     every change (promote/demote/rung_up/rung_down) with
                    the reason and the numbers
  paper_trades.jsonl  latest live paper watch trades
  live_market.json  latest raw Kraken public hourly + daily OHLC cache
  small_account_rules.json  plug-in file for small-rung rules

The walk-forward gate learns on the cached 5m tape.  The paper watch uses
live Kraken public hourly and daily prices (live_feed.py).

Live mode needs ``--mode live`` AND env ``PLAN_LOOP_LIVE_OK=1``.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from . import config as C
from . import ladder as LAD
from . import live_feed
from . import small_rules
from .plans import build_catalog, to_watch_plan
from .real_balance import read_kraken_usd
from .sim import simulate
from .tape import load_tape
from .walkforward import bar_range, evaluate_catalog, rank_key

_TAPE_CACHE: dict[str, object] = {}
HEARTBEAT_PATH = C.BASE / "logs" / "plan_loop.hb"


def _beat_heartbeat() -> None:
    """Write the job heartbeat so the watchdog sees the loop is alive."""
    try:
        HEARTBEAT_PATH.parent.mkdir(parents=True, exist_ok=True)
        HEARTBEAT_PATH.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def paths(mode: str = "paper") -> dict:
    if mode == "paper":
        return {
            "dir": C.PAPER_DIR,
            "state": C.PAPER_STATE,
            "settings": C.PAPER_SETTINGS,
            "changes": C.PAPER_CHANGES,
            "trades": C.PAPER_TRADES,
        }
    if mode == "live":
        if os.environ.get(C.LIVE_FLAG_ENV) != "1":
            raise RuntimeError("live mode is locked: set PLAN_LOOP_LIVE_OK=1 to allow it")
        d = C.LIVE_DIR
        return {
            "dir": d,
            "state": d / "state.json",
            "settings": C.LIVE_SETTINGS,
            "changes": d / "changes.jsonl",
            "trades": d / "live_trades.jsonl",
        }
    raise ValueError(f"unknown mode {mode!r}")


def _read_json(path: Path, default):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        return doc if isinstance(doc, type(default)) else default
    except (OSError, ValueError, TypeError):
        return default


def _write_json(path: Path, doc) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _empty_state(mode: str) -> dict:
    return {
        "mode": mode,
        "created_at": _now(),
        "updated_at": _now(),
        "cycles": 0,
        "ladder": {
            "balance": C.LADDER_START_BALANCE,
            "last_realized": C.LADDER_START_BALANCE,
            "rung": None,
            "since": None,
            "buffer_frac": C.LADDER_BUFFER_FRAC,
            "start_balance": C.LADDER_START_BALANCE,
        },
        "sleeves": {
            str(s): {"champion": None, "expected": {}, "passing": [],
                     "demoted": [], "paper": None}
            for s in C.SLEEVES
        },
    }


def load_state(mode: str = "paper") -> dict:
    p = paths(mode)
    st = _read_json(p["state"], {})
    if not st or "sleeves" not in st:
        st = _empty_state(mode)
    for s in C.SLEEVES:
        st["sleeves"].setdefault(str(s), {"champion": None, "expected": {},
                                          "passing": [], "demoted": [], "paper": None})
    lad = st.setdefault("ladder", {})
    lad.setdefault("balance", C.LADDER_START_BALANCE)
    lad.setdefault("last_realized", lad["balance"])
    lad.setdefault("rung", None)
    lad.setdefault("buffer_frac", C.LADDER_BUFFER_FRAC)
    lad.setdefault("start_balance", C.LADDER_START_BALANCE)
    return st


def save_state(state: dict, mode: str = "paper") -> None:
    state["updated_at"] = _now()
    _write_json(paths(mode)["state"], state)


def append_change(entry: dict, mode: str = "paper") -> dict:
    p = paths(mode)
    p["dir"].mkdir(parents=True, exist_ok=True)
    entry = {"ts": _now(), "mode": mode, **entry}
    with open(p["changes"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def write_settings(state: dict, mode: str = "paper") -> dict:
    """Rewrite the small settings file: ladder rungs, active plan, sleeves."""
    scout = LAD.load_scout_plans()
    rungs = LAD.build_rungs(state, scout)
    lad = state.get("ladder") or {}
    cur = next((r for r in rungs if r.get("id") == lad.get("rung")), None)
    active_plan = None
    if cur:
        active_plan = {
            "rung": cur["id"], "label": cur["label"], "status": cur.get("status"),
            "kind": cur.get("kind"), "plan_id": cur.get("plan_id"),
        }
        if cur["kind"] == "loop" and cur.get("plan"):
            active_plan.update({
                "rule": cur["plan"].get("rule"), "entry": cur["plan"].get("entry"),
                "tide": cur["plan"].get("tide"), "tide_switch": cur["plan"].get("tide_switch"),
                "exit": cur["plan"].get("exit"), "target_pct": cur["plan"].get("target_pct"),
                "stop_pct": cur["plan"].get("stop_pct"), "hold_bars": cur["plan"].get("hold_bars"),
                "alloc_frac": cur["plan"].get("alloc_frac"),
            })
        elif cur["kind"] == "scout" and cur.get("plan"):
            sp = cur["plan"]
            active_plan.update({
                "family": sp.get("family"), "params": sp.get("params"),
                "goal": sp.get("goal"), "stop": sp.get("stop"),
                "hold": sp.get("hold"), "risk_mode": sp.get("risk_mode"),
                "risk_value": sp.get("risk_value"), "slots": sp.get("slots"),
                "slot_usd": sp.get("slot_usd"),
            })
    doc = {
        "mode": mode,
        "updated_at": _now(),
        "ladder": {
            "balance": lad.get("balance"),
            "last_realized": lad.get("last_realized"),
            "rung": lad.get("rung"),
            "buffer_frac": lad.get("buffer_frac", C.LADDER_BUFFER_FRAC),
        },
        "active_plan": active_plan,
        "rungs": LAD.ladder_table(rungs),
        "sleeves": {},
    }
    for s in C.SLEEVES:
        sl = state["sleeves"][str(s)]
        ch = sl.get("champion")
        if not ch:
            doc["sleeves"][str(s)] = None
            continue
        plan = ch["plan"]
        exp = ch.get("expected") or {}
        doc["sleeves"][str(s)] = {
            "plan_id": plan["id"],
            "rule": plan["entry"],
            "entry": plan["entry_desc"],
            "tide": plan["tide"],
            "tide_switch": plan["tide_desc"],
            "exit": plan["exit_type"],
            "target_pct": plan["target_pct"],
            "fade_ma": plan["fade_ma"],
            "stop_pct": plan["stop_pct"],
            "hold_bars": plan["hold_bars"],
            "alloc_frac": plan["alloc_frac"],
            "fee_side_pct": plan["fee_side_pct"],
            "expected_avg_trade_pct": exp.get("avg_trade_pct"),
            "expected_window_net_pct": exp.get("per_window_net_pct"),
        }
    _write_json(paths(mode)["settings"], doc)
    return doc


def get_tape():
    if "tape" not in _TAPE_CACHE:
        _TAPE_CACHE["tape"] = load_tape()
    return _TAPE_CACHE["tape"]


def bars_per_day(tape) -> int:
    try:
        step = int(tape.ts[1] - tape.ts[0])
        if step > 0:
            return max(1, int(round(86400.0 / step)))
    except Exception:
        pass
    return C.BARS_PER_DAY


def _pro_note(ev: dict) -> dict:
    """Numbers attached to a promotion/demotion log line."""
    return {
        "train_net_pct": ev["train"]["net_pct"],
        "train_trades": ev["train"]["n_trades"],
        "unseen1_net_pct": ev["unseen1"]["net_pct"],
        "unseen1_trades": ev["unseen1"]["n_trades"],
        "unseen2_net_pct": ev["unseen2"]["net_pct"],
        "unseen2_trades": ev["unseen2"]["n_trades"],
        "unseen_avg_trade_pct": ev["expectation"]["avg_trade_pct"],
        "max_dd_unseen1_pct": ev["unseen1"]["max_dd_pct"],
        "max_dd_unseen2_pct": ev["unseen2"]["max_dd_pct"],
    }


def _champion_record(ev: dict) -> dict:
    return {
        "plan": ev["plan"],
        "expected": ev["expectation"],
        "numbers": _pro_note(ev),
        "since": _now(),
    }


def _ensure_ladder(state: dict, mode: str) -> None:
    lad = state["ladder"]
    if not lad.get("rung"):
        LAD.step_ladder(state, float(lad.get("balance", C.LADDER_START_BALANCE)),
                        mode, log_fn=lambda e: append_change(e, mode))


def run_cycle(mode: str = "paper", tape=None, catalog=None, progress=None,
              save: bool = True) -> dict:
    """Test every plan, promote the best passing plan for each sleeve."""
    tape = tape or get_tape()
    errors: list[str] = []
    if catalog is None:
        catalog = build_catalog()
        have = {p["id"] for p in catalog}
        for rule in small_rules.load_small_rules(errors=errors):
            if rule["id"] in have:
                errors.append(f"{rule['id']}: duplicate catalog id skipped")
                continue
            catalog.append(rule)
            have.add(rule["id"])
    state = load_state(mode)
    results = evaluate_catalog(tape, catalog, progress=progress)
    state["small_rule_errors"] = errors

    summary = {"mode": mode, "at": _now(), "sleeves": {}, "changes": [],
               "catalog_size": len(catalog), "small_rules": len(catalog) - len(build_catalog())}
    for s in C.SLEEVES:
        sl = state["sleeves"][str(s)]
        mine = [r for r in results if r["plan"]["sleeve"] == s]
        passing = sorted([r for r in mine if r["passed"]], key=rank_key, reverse=True)
        demoted_ids = {d["plan_id"] for d in sl.get("demoted", [])}
        available = [r for r in passing if r["plan"]["id"] not in demoted_ids]
        best = available[0] if available else None
        prev = sl.get("champion")

        sl["passing"] = [
            {"plan": r["plan"], "expected": r["expectation"], "numbers": _pro_note(r)}
            for r in available[:25]
        ]
        sl["tested_plans"] = len(mine)
        sl["passing_count"] = len(passing)

        if best is not None:
            new_id = best["plan"]["id"]
            if prev is None or prev["plan"]["id"] != new_id:
                if prev is None:
                    reason = ("best plan that passed the unseen gate "
                              f"(net positive on both unseen windows, >= {C.MIN_TRADES_WINDOW} trades each)")
                    action = "promote"
                else:
                    reason = (f"better plan passed the unseen gate and beat "
                              f"{prev['plan']['id']} on the older train window")
                    action = "promote"
                sl["champion"] = _champion_record(best)
                sl["paper"] = None
                entry = append_change({
                    "action": action,
                    "sleeve": s,
                    "plan_id": new_id,
                    "from_plan_id": prev["plan"]["id"] if prev else None,
                    "reason": reason,
                    "numbers": _pro_note(best),
                }, mode)
                summary["changes"].append(entry)
        elif prev is not None:
            entry = append_change({
                "action": "demote",
                "sleeve": s,
                "plan_id": prev["plan"]["id"],
                "reason": "no plan passes the unseen gate now",
                "numbers": {"passing_count": len(passing),
                            "tested_plans": len(mine)},
            }, mode)
            sl["champion"] = None
            summary["changes"].append(entry)

        summary["sleeves"][s] = {
            "champion": sl["champion"]["plan"]["id"] if sl.get("champion") else None,
            "passing_count": len(passing),
            "tested_plans": len(mine),
            "demoted": [d["plan_id"] for d in sl.get("demoted", [])],
        }

    _ensure_ladder(state, mode)
    state["cycles"] = int(state.get("cycles") or 0) + 1
    state["last_cycle"] = {"at": summary["at"], "tested": len(catalog),
                           "small_rules": summary["small_rules"]}
    write_settings(state, mode)
    if save:
        save_state(state, mode)
    return summary


def _paper_trade_rows(res: dict, sleeve: int, plan_id: str, mode: str) -> list[dict]:
    rows = []
    for t in res["trades"]:
        rows.append({"mode": mode, "sleeve": sleeve, "plan_id": plan_id, **t})
    return rows


def run_watch(mode: str = "paper", tape=None, window_days=None, live: dict | None = None,
              save: bool = True) -> dict:
    """Watch the paper result on live Kraken hourly + daily prices.

    Each cycle re-reads the fresh live data and compares the paper result of
    every champion plan with its unseen test expectation, scaled to the time
    since promotion.  Below expectation -> demote and promote the next best.
    The ladder balance is marked from the active rung's plan and can change
    rungs (with the buffer).  Only real changes are written to changes.jsonl.
    """
    live_meta = None
    if tape is None:
        try:
            live = live or live_feed.load_live_market()
            tape = live["hourly"]
            live_meta = {k: live.get(k) for k in
                         ("fetched_at", "source", "coins", "hourly_bars", "daily_bars",
                          "hourly_from_ts", "hourly_to_ts", "used_cache", "errors")}
            live_meta["coins"] = len(live.get("coins") or [])
        except Exception as exc:
            return {"mode": mode, "at": _now(), "error": f"live data unavailable: {exc}",
                    "sleeves": {}, "changes": []}
    window_days = C.LIVE_WATCH_DAYS if window_days is None else int(window_days)
    bpd = bars_per_day(tape)
    end_bar = tape.n_bars
    start_bar = max(0, end_bar - int(window_days * bpd))
    if end_bar - start_bar < 2:
        return {"mode": mode, "at": _now(), "error": "live tape is too short for a watch",
                "sleeves": {}, "changes": []}
    test_window_bars = C.TEST_DAYS * bpd
    min_watch_bars = C.MIN_WATCH_DAYS * bpd
    state = load_state(mode)
    summary = {"mode": mode, "at": _now(), "sleeves": {}, "changes": [],
               "window_days": window_days, "bars": end_bar - start_bar,
               "from_ts": int(tape.ts[start_bar]), "to_ts": int(tape.ts[end_bar - 1]),
               "timeframe": "hourly" if bpd <= 24 else "5m",
               "live_data": live_meta}
    all_rows: list[dict] = []

    for s in C.SLEEVES:
        sl = state["sleeves"][str(s)]
        ch = sl.get("champion")
        if not ch:
            sl["paper"] = {"done": True, "trades": 0, "start_balance": s,
                           "final_balance": s, "net_pct": 0.0,
                           "final_plan_id": None, "window_days": window_days,
                           "note": "no champion in cash", "live_data": live_meta}
            summary["sleeves"][s] = sl["paper"]
            continue

        cur = start_bar
        cash = float(s)
        plan = to_watch_plan(ch["plan"], tape)
        exp_window = float(ch["expected"]["per_window_net_pct"])
        exp_trade = float(ch["expected"]["avg_trade_pct"])
        promo_bar = cur
        promo_cash = cash
        trades_seen: list[dict] = []
        sleeve_changes: list[dict] = []
        demoted_ids = {d["plan_id"] for d in sl.get("demoted", [])}

        while plan is not None and cur < end_bar:
            res = simulate(plan, tape, cur, end_bar, start_balance=cash)
            trades = res["trades"]
            trigger = None
            run_cash = cash
            for n, t in enumerate(trades, 1):
                run_cash += float(t["net_usd"])
                exit_bar = int(t["exit_bar"])
                elapsed = exit_bar - promo_bar + 1
                actual = (run_cash / promo_cash - 1.0) * 100.0 if promo_cash > 0 else 0.0
                expected = exp_window * min(1.0, elapsed / test_window_bars)
                evidence = (n >= C.MIN_WATCH_TRADES) or (elapsed >= min_watch_bars and n >= 1)
                if evidence and actual < expected:
                    trigger = (n, actual, expected, t)
                    break
            if trigger is None:
                all_rows.extend(_paper_trade_rows(res, s, plan["id"], mode))
                trades_seen.extend(res["trades"])
                cash = res["final_balance"]
                break

            n, actual, expected, t = trigger
            exit_bar = int(t["exit_bar"])
            sub = simulate(plan, tape, cur, exit_bar + 1, start_balance=cash)
            sub_trades = sub["trades"]
            all_rows.extend(_paper_trade_rows(sub, s, plan["id"], mode))
            trades_seen.extend(sub_trades)
            cash = sub["final_balance"]
            n_done = len(sub_trades)
            elapsed = exit_bar - promo_bar + 1
            actual = (cash / promo_cash - 1.0) * 100.0 if promo_cash > 0 else 0.0
            expected = exp_window * min(1.0, elapsed / test_window_bars)

            entry = append_change({
                "action": "demote",
                "sleeve": s,
                "plan_id": plan["id"],
                "reason": "paper result on live prices fell below the plan's test expectation",
                "numbers": {
                    "paper_trades": n_done,
                    "paper_net_pct": round(actual, 6),
                    "expected_net_pct": round(expected, 6),
                    "test_window_expectation_pct": round(exp_window, 6),
                    "expected_avg_trade_pct": exp_trade,
                    "elapsed_hours": round(elapsed * (86400.0 / bpd) / 3600.0, 2),
                    "last_trade_pct": sub_trades[-1]["net_pct"] if sub_trades else None,
                },
            }, mode)
            sleeve_changes.append(entry)
            demoted_ids.add(plan["id"])
            sl["demoted"].append({
                "plan_id": plan["id"], "at": entry["ts"],
                "reason": "paper below expectation on live prices",
                "paper_trades": n_done,
                "paper_net_pct": round(actual, 6),
                "expected_net_pct": round(expected, 6),
            })

            old_id = plan["id"]
            nxt = next((x for x in sl.get("passing", [])
                        if x["plan"]["id"] not in demoted_ids), None)
            if nxt is None:
                plan = None
                sl["champion"] = None
                e2 = append_change({
                    "action": "demote_to_cash",
                    "sleeve": s,
                    "plan_id": old_id,
                    "reason": "no next passing plan after demotion; sleeve stays in cash",
                    "numbers": {"passing_plans": len(sl.get("passing", [])),
                                "paper_net_pct": round(actual, 6),
                                "expected_net_pct": round(expected, 6)},
                }, mode)
                sleeve_changes.append(e2)
                cur = exit_bar + 1
                break

            new_id = nxt["plan"]["id"]
            sl["champion"] = {
                "plan": nxt["plan"],
                "expected": nxt["expected"],
                "numbers": nxt["numbers"],
                "since": _now(),
            }
            e2 = append_change({
                "action": "promote",
                "sleeve": s,
                "plan_id": new_id,
                "from_plan_id": old_id,
                "reason": f"next best plan after demotion of {old_id} on live prices",
                "numbers": nxt["numbers"],
            }, mode)
            sleeve_changes.append(e2)
            plan = to_watch_plan(nxt["plan"], tape)
            exp_window = float(nxt["expected"]["per_window_net_pct"])
            exp_trade = float(nxt["expected"]["avg_trade_pct"])
            cur = exit_bar + 1
            promo_bar = cur
            promo_cash = cash

        paper_net = (cash / float(s) - 1.0) * 100.0
        sl["paper"] = {
            "done": True,
            "start_balance": float(s),
            "final_balance": round(cash, 6),
            "net_pct": round(paper_net, 6),
            "trades": len(trades_seen),
            "final_plan_id": sl["champion"]["plan"]["id"] if sl.get("champion") else None,
            "window_days": window_days,
            "bars": end_bar - start_bar,
            "timeframe": summary["timeframe"],
            "from_ts": summary["from_ts"],
            "to_ts": summary["to_ts"],
            "live_data": live_meta,
        }
        summary["changes"].extend(sleeve_changes)
        summary["sleeves"][s] = sl["paper"]

    # ── growth ladder: realized balance marks the active rung's plan ──────
    _ensure_ladder(state, mode)
    lad = state["ladder"]
    scout = LAD.load_scout_plans()
    rungs = LAD.build_rungs(state, scout)
    by_id = {r["id"]: r for r in rungs}
    base = float(lad.get("balance", C.LADDER_START_BALANCE))
    realized = base
    cur_rung = by_id.get(lad.get("rung"))
    ladder_result = {"rung": lad.get("rung"), "base_balance": base,
                     "realized_balance": base, "sleeve": None}
    if cur_rung and cur_rung["kind"] == "loop":
        sleeve = cur_rung["sleeve"]
        paper = state["sleeves"][str(sleeve)].get("paper") or {}
        ladder_result["sleeve"] = sleeve
        if paper.get("final_plan_id"):
            net = float(paper.get("net_pct") or 0.0)
            realized = base * (1.0 + net / 100.0)
        ladder_result["realized_balance"] = round(realized, 6)
    ladder_result["paper_realized_balance"] = round(realized, 6)
    # The rung uses the real read-only Kraken USD balance when it can be read.
    # A deposit or withdrawal moves the rung.  If the read fails, the paper
    # mark stays and the source says so.
    real = read_kraken_usd()
    if real.get("ok"):
        realized = float(real["usd"])
        ladder_result["source"] = "kraken_readonly_usd"
        ladder_result["kraken_usd"] = realized
        ladder_result["read_at"] = real.get("read_at")
    else:
        ladder_result["source"] = "paper"
        ladder_result["kraken_error"] = real.get("error")
    ladder_result["realized_balance"] = round(realized, 6)
    rung_entries = LAD.step_ladder(
        state, realized, mode, scout_plans=scout,
        log_fn=lambda e: append_change(e, mode))
    summary["changes"].extend(rung_entries)
    summary["ladder"] = {**ladder_result, "rung": state["ladder"].get("rung"),
                         "changes": len(rung_entries)}

    # Latest watch trades replace the previous snapshot (not appended).
    p = paths(mode)
    if all_rows or True:
        p["dir"].mkdir(parents=True, exist_ok=True)
        tmp = p["trades"].with_name(f"{p['trades'].name}.tmp.{os.getpid()}")
        with open(tmp, "w", encoding="utf-8") as fh:
            for row in all_rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        os.replace(tmp, p["trades"])
    write_settings(state, mode)
    if save:
        save_state(state, mode)
    return summary


def run_loop(mode: str = "paper", interval_s: float = 900.0, cycles: int | None = None,
             do_watch: bool = True) -> None:
    """Keep testing: each pass tests all plans, promotes, and checks live paper results."""
    k = 0
    while cycles is None or k < cycles:
        _beat_heartbeat()
        try:
            cyc = run_cycle(mode)
            print(f"[cycle {cyc['at']}] tested={cyc['catalog_size']} "
                  f"changes={len(cyc['changes'])}", flush=True)
        except Exception as exc:
            print(f"[cycle error {_now()}] {exc}", flush=True)
        if do_watch:
            try:
                w = run_watch(mode)
                if w.get("error"):
                    print(f"[watch {w['at']}] error: {w['error']}", flush=True)
                else:
                    lad = w.get("ladder") or {}
                    print(f"[watch {w['at']}] bars={w['bars']} "
                          f"changes={len(w['changes'])} rung={lad.get('rung')} "
                          f"balance={lad.get('realized_balance')} "
                          f"src={lad.get('source')}", flush=True)
            except Exception as exc:
                print(f"[watch error {_now()}] {exc}", flush=True)
        _beat_heartbeat()
        k += 1
        if cycles is not None and k >= cycles:
            break
        end = time.time() + max(1.0, interval_s)
        while time.time() < end:
            _beat_heartbeat()
            time.sleep(min(30.0, max(1.0, end - time.time())))
