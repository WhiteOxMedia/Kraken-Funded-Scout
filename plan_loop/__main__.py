"""CLI for the paper plan loop.

    python -m plan_loop --demo           reset paper state, test, promote, live watch, rollback
    python -m plan_loop --cycle          one test/promote pass (paper)
    python -m plan_loop --watch          one live-data paper watch pass
    python -m plan_loop --loop --interval 900 [--cycles N]
    python -m plan_loop --status         show paper state, ladder and log tail
"""
from __future__ import annotations

import argparse
import json

from . import config as C
from . import ladder as LAD
from . import live_feed, small_rules
from .loop import (get_tape, load_state, paths, run_cycle, run_loop, run_watch)


def _reset_paper() -> None:
    d = C.PAPER_DIR
    if d.exists():
        for name in ("state.json", "settings.json", "changes.jsonl",
                     "paper_trades.jsonl"):
            f = d / name
            if f.exists():
                f.unlink()


def _print_log(path, limit: int = 60) -> None:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    print(f"\nLOG {path} ({len(lines)} lines):")
    for ln in lines[-limit:]:
        try:
            doc = json.loads(ln)
        except ValueError:
            print("  " + ln)
            continue
        nums = doc.get("numbers") or {}
        print(f"  {doc.get('action'):<14} sleeve={doc.get('sleeve')} plan={doc.get('plan_id')}"
              f" rung={doc.get('rung')}")
        print(f"      reason: {doc.get('reason')}")
        print("      numbers: " + ", ".join(f"{k}={v}" for k, v in nums.items()))


def _print_ladder(state) -> None:
    rungs = LAD.build_rungs(state)
    cur = (state.get("ladder") or {}).get("rung")
    print("\nLADDER:")
    for r in rungs:
        mark = "*" if r["id"] == cur else " "
        hi = f"{r['high']:.0f}" if r["high"] is not None else "inf"
        print(f" {mark} {r['id']:<14} ${r['low']:.0f}-${hi:<8} kind={r['kind']:<5} "
              f"status={r.get('status')} plan={r.get('plan_id')}")


def demo() -> None:
    _reset_paper()
    small_rules.ensure_plugin_file()
    print("PAPER PLAN LOOP DEMO (paper only; live bot untouched)")
    tape = get_tape()
    print(f"gate tape (cached 5m): {len(tape.pairs)} coins, {tape.n_bars} bars")
    cyc = run_cycle("paper", tape=tape)
    print("\nCYCLE: test + promote (walk-forward gate)")
    for s, info in cyc["sleeves"].items():
        print(f"  ${s:<6} champion={info['champion']} passing={info['passing_count']}"
              f" tested={info.get('tested_plans')}")
    print(f"  catalog={cyc['catalog_size']} small_account_rules={cyc['small_rules']}")
    st = load_state("paper")
    _print_ladder(st)

    print("\nLIVE WATCH: fetching Kraken public hourly + daily prices")
    try:
        live = live_feed.load_live_market()
        print(f"  live fetched_at={live.get('fetched_at')} coins={len(live.get('coins') or [])} "
              f"hourly_bars={live.get('hourly_bars')} daily_bars={live.get('daily_bars')} "
              f"used_cache={live.get('used_cache')}")
        w = run_watch("paper", live=live)
    except Exception as exc:
        print(f"  live data unavailable: {exc}")
        w = {"error": str(exc), "sleeves": {}, "changes": []}
    if not w.get("error"):
        print(f"  watch bars={w.get('bars')} window_days={w.get('window_days')} "
              f"timeframe={w.get('timeframe')}")
        for s, info in w["sleeves"].items():
            print(f"  ${s:<6} trades={info.get('trades')} net={info.get('net_pct')}% "
                  f"final_plan={info.get('final_plan_id')}")
        lad = w.get("ladder") or {}
        print(f"  ladder rung={lad.get('rung')} base={lad.get('base_balance')} "
              f"realized={lad.get('realized_balance')} changes={lad.get('changes')}")
    else:
        print(f"  WATCH ERROR: {w['error']}")

    cyc2 = run_cycle("paper", tape=tape)
    print("\nCYCLE 2: re-test after rollback")
    for s, info in cyc2["sleeves"].items():
        print(f"  ${s:<6} champion={info['champion']} demoted={info['demoted']}")
    _print_log(C.PAPER_CHANGES, 80)
    print(f"\nSETTINGS FILE: {C.PAPER_SETTINGS}")
    print(C.PAPER_SETTINGS.read_text(encoding="utf-8")[:2600])


def status() -> None:
    state = load_state("paper")
    lad = state.get("ladder") or {}
    print(json.dumps({
        "cycles": state.get("cycles"),
        "updated_at": state.get("updated_at"),
        "ladder": {"rung": lad.get("rung"), "balance": lad.get("balance"),
                   "last_realized": lad.get("last_realized"),
                   "buffer_frac": lad.get("buffer_frac")},
        "rungs": LAD.ladder_table(state=state),
        "sleeves": {s: {
            "champion": (v.get("champion") or {}).get("plan", {}).get("id"),
            "paper": v.get("paper"),
            "demoted": [d["plan_id"] for d in v.get("demoted", [])],
        } for s, v in state["sleeves"].items()},
        "small_rule_errors": state.get("small_rule_errors") or [],
    }, indent=1))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Paper self-improving action-plan loop")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--demo", action="store_true", help="reset paper files and run promote+live watch demo")
    g.add_argument("--cycle", action="store_true", help="one test/promote pass")
    g.add_argument("--watch", action="store_true", help="one live-data paper watch pass")
    g.add_argument("--loop", action="store_true", help="continuous paper loop")
    g.add_argument("--status", action="store_true", help="show paper state")
    ap.add_argument("--interval", type=float, default=900.0, help="seconds between loop passes")
    ap.add_argument("--cycles", type=int, default=None, help="max loop passes (default: endless)")
    ap.add_argument("--mode", choices=("paper", "live"), default="paper")
    args = ap.parse_args(argv)

    if args.mode == "live":
        paths("live")  # raises unless PLAN_LOOP_LIVE_OK=1
    if args.demo:
        demo()
    elif args.cycle:
        s = run_cycle(args.mode)
        print(json.dumps(s, indent=1, default=str))
    elif args.watch:
        s = run_watch(args.mode)
        print(json.dumps(s, indent=1, default=str))
    elif args.loop:
        run_loop(args.mode, interval_s=args.interval, cycles=args.cycles)
    elif args.status:
        status()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
