"""THE FORWARD-SIM CONTEST - the Scout's own fires, one paper account, graded
by `contest_account.standing()`.

WHAT WAS MISSING (Nov 19): `contest_loop.py` grades a day at a time from
finely-sized fills, and `edge_forward.py` grades selectors over a tape. Neither
answers the only question the user's contest asks: would ONE account, starting
from today's real balance and taking the Scout's actual champion fires under
GO BIG sizing, still be above the anchored death line when the window closes?

WHAT THIS DOES: a decision replay, not a dollar replay. It reads the fired
closes the Scout actually made (`contest_trades.jsonl`; a row is a champion
fire whose entry and exit both happened), re-sizes each one with
`go_big_week.biggest()` against TODAY's balance - the coin's real capacity, the
real death-line headroom and the dollars still missing to the win line - and
re-prices it from that trade's own net return. The recorded dollars are never
added on top; only the decision (pair, entry, exit, net return) is reused.

Every simulated trade carries its sizing and the term that bound it, so the
run says why an order was smaller than the goal: "capacity" (the market cannot
take what the goal needs - `over_capacity`), "headroom" (the death line is
closer than the goal), "balance", "goal" (the goal is already covered),
"unmeasured" (no measured book or no measured move, so nothing may be sized).

The stop and take are the plan's own resting marks (`go_big_marks`, 1%/5% of
the contest start), so a loss can never be booked past the stop. The survival
mark is the worst MEASURED intratrade mark - the balance if the coin made its
measured worst adverse move while the position was open - and the balance path
is the sequence of post-exit balances.

THE VERDICT IS NOT COMPUTED HERE. The final account state is handed to
`contest_account.standing()`, and ALIVE / PASSED / WON / DEAD comes back from
that one grader, exactly as the scanner log and the console read it.

ADVISORY ONLY: no order path, no writes to the account state or the ledger.

    python contest_forward.py                 the live window, real stores
    python contest_forward.py --all           the whole ledger (stress run)
    python contest_forward.py --limit 40      the last 40 fires only
    python contest_forward.py --json          the same result as JSON
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import contest_account as ca
import go_big_week as gw

HERE = Path(__file__).resolve().parent
TRADES = HERE / "contest_trades.jsonl"
HISTORY = HERE / "coin_history.json"


def load_decisions(path: Path | str | None = None, *, since: datetime | None = None,
                   until: datetime | None = None,
                   applied_only: bool = True) -> list[dict]:
    """The Scout's fired closes, oldest first, as (ts, pair, ret_pct).

    A row is a decision only if the book actually took it (`applied`) and both
    the entry and the exit happened; `ret_pct` is the row's own net return on
    its own notional, which is the only part reused by the replay.
    """
    p = Path(path) if path else TRADES
    out: list[dict] = []
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict):
            continue
        if applied_only and r.get("applied") is False:
            continue
        stamp = r.get("sold_at") or r.get("ts")
        try:
            ts = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=ca.MST)
        if since is not None and ts < since:
            continue
        if until is not None and ts > until:
            continue
        try:
            size = float(r.get("size") or 0.0)
            pnl = float(r.get("pnl_net") or 0.0)
        except (TypeError, ValueError):
            continue
        if size <= 0:
            continue
        out.append({"ts": ts.isoformat(timespec="seconds"), "ts_dt": ts,
                    "pair": str(r.get("pair") or ""),
                    "ret_pct": pnl / size * 100.0,
                    "size_recorded": size, "pnl_recorded": pnl,
                    "held_min": r.get("held_min"),
                    "exit_reason": str(r.get("exit_reason") or "")[:120]})
    out.sort(key=lambda d: d["ts_dt"])
    return out


def size_decision(pair: str, balance: float, *, death_line: float,
                  win_line: float, table: dict | None = None) -> dict:
    """GO BIG for one fire: market capacity, headroom and the goal dollars."""
    goal = max(0.0, float(win_line) - float(balance))
    rec = None
    try:
        import coin_history as chist
        rec = chist.coin(pair, table) or {}
    except Exception:
        rec = {}
    move = None
    try:
        if rec.get("worst_move_pct"):
            move = float(rec["worst_move_pct"])
    except (TypeError, ValueError):
        move = None
    out = gw.biggest(pair, float(balance), table,
                     headroom_usd=float(balance) - float(death_line),
                     worst_move_pct=move, goal_usd=goal)
    out["headroom_usd_used"] = round(float(balance) - float(death_line), 2)
    out["worst_move_pct_used"] = move
    return out


def replay(decisions: list[dict], *, start_balance: float, balance: float,
           death_line: float, win_line: float, contest_id: str | None,
           table: dict | None = None, now: datetime | None = None) -> dict:
    """One paper account through the decisions, under the death line.

    Never writes anything. Stops at the death line (the contest is over) and
    reports the trade that did it. Returns the trade records, the balance path,
    the marks and the account state the grader will read.
    """
    now = now or datetime.now(ca.MST)
    start = float(start_balance)
    bal = float(balance)
    high = bal
    low = bal
    stress_low = bal
    stop_usd, take_usd = ca.go_big_marks(start)
    trades: list[dict] = []
    skips: list[dict] = []
    path: list[dict] = [{"ts": None, "balance": round(bal, 2), "note": "start"}]
    day_close: dict[str, float] = {}
    stopped_by = None
    for d in decisions:
        pair = str(d.get("pair") or "")
        if bal <= death_line:
            stopped_by = "death line"
            break
        sz = size_decision(pair, bal, death_line=death_line, win_line=win_line,
                           table=table)
        if not sz.get("ok"):
            skips.append({"ts": d["ts"], "pair": pair,
                          "limit": sz.get("limit"),
                          "why": str(sz.get("why") or "")[:240]})
            continue
        size = float(sz["usd"])
        raw = size * float(d["ret_pct"]) / 100.0
        pnl = max(-stop_usd, min(take_usd, raw))
        before = bal
        bal = before + pnl
        high = max(high, bal)
        low = min(low, bal)
        stress = before - min(stop_usd, size * abs(float(sz.get(
            "worst_move_pct_used") or 0.0)) / 100.0)
        stress_low = min(stress_low, stress)
        trades.append({
            "ts": d["ts"], "pair": pair,
            "balance_before": round(before, 2),
            "size_usd": round(size, 2),
            "limit": sz.get("limit"),
            "capacity_usd": sz.get("capacity_usd"),
            "goal_usd": sz.get("goal_usd"),
            "goal_size_usd": sz.get("goal_size_usd"),
            "goal_reachable": bool(sz.get("goal_reachable")),
            "over_capacity": bool(sz.get("over_capacity")),
            "shortfall_usd": sz.get("shortfall_usd"),
            "headroom_usd": sz.get("headroom_usd_used"),
            "worst_move_pct": sz.get("worst_move_pct_used"),
            "ret_pct": round(float(d["ret_pct"]), 4),
            "pnl_usd": round(pnl, 2),
            "stopped": bool(raw < -stop_usd - 1e-9),
            "took": bool(raw > take_usd + 1e-9),
            "balance_after": round(bal, 2),
            "stress_mark": round(stress, 2),
            "why": str(sz.get("why") or "")[:400],
        })
        day_close[d["ts"][:10]] = bal
        path.append({"ts": d["ts"], "balance": round(bal, 2),
                     "note": f"{pair} ${pnl:+,.2f}"})
        if bal <= death_line:
            stopped_by = "death line"
            break
    # days alive: every elapsed calendar day the replay covered (from the
    # window's own start, or the first fire when the replay reaches further
    # back) whose close - or, for a quiet day, the standing balance - stayed
    # above the line
    days_alive = 0
    days_covered = 0
    began_day = None
    if contest_id:
        try:
            began = datetime.fromisoformat(str(contest_id).replace("Z", "+00:00"))
            if began.tzinfo is None:
                began = began.replace(tzinfo=ca.MST)
            began_day = began.date()
        except (TypeError, ValueError):
            began_day = None
    if decisions:
        try:
            first_day = datetime.fromisoformat(decisions[0]["ts"]).date()
            last_day = datetime.fromisoformat(decisions[-1]["ts"]).date()
        except (TypeError, ValueError):
            first_day = last_day = now.date()
        if began_day is not None:
            first_day = min(first_day, began_day)
        last_day = min(last_day, now.date())
        day = first_day
        running = float(balance)
        while day <= last_day:
            key = day.isoformat()
            if key in day_close:
                running = day_close[key]
            days_covered += 1
            if running > death_line:
                days_alive += 1
            day += timedelta(days=1)
    state = {
        "tier": int(round(start)),
        # `contest_size` is the owner's name for the contest start; the legacy
        # `start_balance` rides along for older readers. Both are the same fact.
        "contest_size": round(start, 2),
        "start_balance": start,
        "current_balance": round(bal, 2),
        "contest_high": round(high, 2),
        "peak_balance": round(high, 2),
        "contest_high_at": now.isoformat(timespec="seconds"),
        "contest_id": contest_id,
        "updated_at": now.isoformat(timespec="seconds"),
    }
    return {
        "state": state,
        "trades": trades,
        "skips": skips,
        "path": path,
        "balance_in": round(float(balance), 2),
        "balance_out": round(bal, 2),
        "contest_high": round(high, 2),
        "peak": round(high, 2),
        "low_water_realized": round(low, 2),
        "low_water_stress": round(stress_low, 2),
        "death_line": round(float(death_line), 2),
        "win_line": round(float(win_line), 2),
        "stop_usd": stop_usd,
        "take_usd": take_usd,
        "days_alive": days_alive,
        "days_covered": days_covered,
        "stopped_by": stopped_by,
        "sized": len(trades),
        "skipped": len(skips),
        "over_capacity": sum(1 for t in trades if t["over_capacity"]),
        "goal_unreachable": sum(1 for t in trades if not t["goal_reachable"]),
    }


def grade(result: dict, *, now: datetime | None = None) -> dict:
    """The surviving account state, graded by the ONE contest grader."""
    return ca.standing(result["state"])


def report(result: dict, standing: dict, *, source: str = "",
           capacity_source: str = "") -> str:
    """The printable run: window, path, marks, fires/skips, verdict."""
    st = standing
    lines = []
    add = lines.append
    add("FORWARD-SIM CONTEST - the Scout's own champion fires, one paper account")
    add(f"source: {source or TRADES.name} + {capacity_source or HISTORY.name}")
    add("")
    add(f"balance in : ${result['balance_in']:>10,.2f}")
    add(f"balance out: ${result['balance_out']:>10,.2f}"
        f"   (high ${result['contest_high']:,.2f})")
    add(f"window     : {st.get('window_start') or '-'} -> "
        f"{st.get('window_end') or '-'}"
        + (f"   {st.get('days_remaining')} of {st.get('window_days')} days left"
           if st.get("days_remaining") is not None else ""))
    add(f"days alive : {result['days_alive']} of {result['days_covered']} "
        f"replayed days")
    add("")
    add(f"death line : ${result['death_line']:>10,.2f}   "
        f"win line ${result['win_line']:,.2f}")
    add(f"low-water  : ${result['low_water_realized']:>10,.2f} realized"
        f"  ({result['low_water_realized'] - result['death_line']:+,.2f} vs the line)")
    add(f"             ${result['low_water_stress']:>10,.2f} worst measured"
        f" mark  ({result['low_water_stress'] - result['death_line']:+,.2f} vs the line)")
    add(f"marks      : stop -${result['stop_usd']:,.2f} / take +${result['take_usd']:,.2f}"
        f" (resting, 1%/5% of start)")
    add("")
    add(f"FIRES {result['sized']} sized | {result['over_capacity']} over the coin's "
        f"capacity | {result['goal_unreachable']} short of the goal | "
        f"SKIPS {result['skipped']}")
    if result["stopped_by"]:
        add(f"STOPPED: {result['stopped_by']}")
    if result["trades"]:
        add("")
        add("  #  time              pair        size      limit      cap        "
            "ret%     pnl      balance   goal")
        for i, t in enumerate(result["trades"], 1):
            add(f"{i:>3}  {t['ts'][:16]}  {t['pair'][:11]:<11} "
                f"${t['size_usd']:>8,.0f}  {str(t['limit'])[:9]:<9} "
                f"${(t['capacity_usd'] or 0):>8,.0f} "
                f"{t['ret_pct']:>+7.2f}  {t['pnl_usd']:>+8,.2f}  "
                f"${t['balance_after']:>9,.2f}  "
                + ("OK" if t["goal_reachable"] else
                   ("OVER-CAP" if t["over_capacity"] else "short")))
    if result["skips"]:
        add("")
        add("skips:")
        for s in result["skips"]:
            add(f"  {s['ts'][:16]}  {s['pair'][:11]:<11} {str(s['limit']):<14} "
                f"{s['why'][:110]}")
    add("")
    add(f"VERDICT [{st.get('result')}]  balance ${st.get('current_balance'):,.2f} "
        f"vs line ${st.get('death_line'):,.2f}"
        f" (buffer ${st.get('buffer_usd'):,.2f})"
        f" - {st.get('to_go_usd'):,.2f} to the win line")
    if st.get("result") == "ALIVE":
        add(f"  ALIVE - {st.get('days_remaining')} of {st.get('window_days')} "
            f"days left, window ends {st.get('window_end')}")
    add("  graded by contest_account.standing() - never re-implemented here")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    want_json = "--json" in args
    whole = "--all" in args
    limit = None
    if "--limit" in args:
        try:
            limit = int(args[args.index("--limit") + 1])
        except (IndexError, ValueError):
            print("--limit needs a number", file=sys.stderr)
            return 2
    state = ca.load_state()
    st = ca.standing(state)
    start = float(state.get("start_balance")
                  or state.get("contest_size") or 0.0)
    bal = float(state["current_balance"])
    death = float(st["death_line"])
    win = float(st["win_line"])
    cid = state.get("contest_id")
    since = None
    if not whole and st.get("window_start"):
        try:
            since = datetime.fromisoformat(st["window_start"])
        except (TypeError, ValueError):
            since = None
    decisions = load_decisions(since=since)
    if limit:
        decisions = decisions[-limit:]
    try:
        import coin_history as chist
        table = chist.load()
        cap_src = (f"{HISTORY.name} (md5-checked store, participation "
                   f"{float(table.get('participation') or 0):.0%}, "
                   f"{len(table.get('coins') or {})} coins)")
    except Exception:
        table = None
        cap_src = f"{HISTORY.name} (unreadable)"
    if not decisions:
        print("no fired decisions to replay", file=sys.stderr)
        return 1
    result = replay(decisions, start_balance=start, balance=bal,
                    death_line=death, win_line=win, contest_id=cid, table=table)
    standing = grade(result)
    if want_json:
        print(json.dumps({"result": {**result, "trades": result["trades"],
                                     "skips": result["skips"]},
                          "standing": standing}, indent=1, default=str))
    else:
        print(report(result,
                     standing,
                     source=f"{TRADES.name} ({len(decisions)} "
                            f"{'ledger' if whole else 'window'} fires)",
                     capacity_source=cap_src))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
