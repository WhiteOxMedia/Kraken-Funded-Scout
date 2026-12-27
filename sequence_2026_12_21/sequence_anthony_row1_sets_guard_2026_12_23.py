"""Anthony's row 1 on three coin sets, then one daily floor guard on the best set (Rocky).

Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or
phone push changed. No model file changed.

Row 1 exactly as tested:
  * Entries a, b, c, e: keeper fast (+2.5% 1m close move over 24m, $0.10 push,
    wait 180m), resistance flip (15m, 2 touches, retest break), John Wick
    (daily 50-day filter, 5m 3x lower wick, break of high), Initial Balance
    (1m, 9:30-10:30 ET, breakdown, steam-out, back, retest break).
  * One shared exit: goal +1.5%, stop -1.0%, hold 180 one-minute bars; exits
    scan the next 180 1m bars after the entry bar; stop first on tie; timeout
    at close of the last valid bar; full $1,000 slot; coin's own spread and own
    depth (entry excess at entry bar high, exit excess at exit bar low).
  * One position at a time, no swap. Rows sorted by entry minute, then coin
    order as listed in the set, then setup priority a,b,c,e, then push
    timestamp, signal number, signal minute; next entry must be at or after the
    last exit minute (same-bar re-entry allowed, as in the tested keeper path).
  * A coin set is ONE shared book across all coins in the set (one $1,000 slot
    shared by the set; not separate per-coin books). The keeper on the same set
    is the tested keeper entry/exit book with the same shared-book sequencing
    and the same coin order.
  * Sets: 1 = ADAUSD, BTCUSD, UNIUSD; 2 = ADAUSD, BTCUSD, UNIUSD, ZECUSD;
    3 = all 13 coins (ADAUSD, AVAXUSD, BTCUSD, ETHUSD, HYPEUSD, NEARUSD,
    SOLUSD, SUIUSD, TAOUSD, TRXUSD, UNIUSD, XRPUSD, ZECUSD).
  * Segments: tune 2026-09-21->2026-11-16 UTC (56 days, 12 starts every 5th day
    0..55); test 2026-11-16->2026-12-23 01:30 UTC (37.0625 days, 8 starts 0..35);
    whole year 2026-01-01->2026-12-23 01:30 UTC (356.0625 days, 72 starts 0..355).
    Daily 50-day bias and 20-day IB range for tune/test come from the whole
    tape; signals and trades run on the slice. Best set is picked on the ZEC
    tune half by passes, net, fewer floor touches, fewer trades (tie -> lower
    set number).
  * Floor guard on the best set: use UTC calendar days. At each UTC day's start
    record the day-start balance (realised balance at 00:00 UTC, before any
    trade that exits that day). Track the day's lowest equity from realised
    closes and open worst marks (same check as the floor). Once the day's
    equity falls to or below 1.5% under the day-start balance (day_start x
    0.985), stop opening new trades for the rest of that UTC day. An open trade
    still runs to its shared exit. Guard resets at the next UTC day. It is
    applied only to the best set's row 1 book; the keeper on the same set is
    unguarded.
  * Contest path every run: $1,000 start, target +12% ($1,120), floor -3%
    ($970); floor on worst open mark and realised close; pass = target before
    any floor touch; full $1,000 slot; positions open at tape end not counted.
  * "Beats the keeper on passes and floor touches at the same time" means
    strictly more passes (out of the same starts) AND strictly fewer floor
    touches on the same segment and coin set.
"""
from __future__ import annotations

import bisect
import collections
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_anthony_wick_rule_2026_12_23 as W
import sequence_widegrid_2026_12_23 as G
import sequence_zec_fresh_tune_test_2026_12_23 as Z
import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_anthony_topdown_johnwick_2026_12_23 as T
import sequence_anthony_initial_balance_2026_12_23 as IB
import sequence_anthony_combo_2026_12_23 as C

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_anthony_row1_sets_guard_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ANTHONY_ROW1_SETS_GUARD_2026_12_23.md"
COINS = W.COINS
SETS = [
    ("1", ["ADAUSD", "BTCUSD", "UNIUSD"], "Set 1: ADAUSD + BTCUSD + UNIUSD"),
    ("2", ["ADAUSD", "BTCUSD", "UNIUSD", "ZECUSD"], "Set 2: ADAUSD + BTCUSD + UNIUSD + ZECUSD"),
    ("3", list(COINS), "Set 3: all 13 coins"),
]
EPS = 1e-12
ORDER_USD = C.ORDER_USD
START_BAL = C.START_BAL
TARGET_BAL = C.TARGET_BAL
FLOOR_BAL = C.FLOOR_BAL
FRESH_MIN = W.FRESH_MIN
OLD_MIN = W.OLD_MIN
WHOLE_MIN = W.WHOLE_MIN
TUNE_MIN = W.TUNE_MINUTES
TEST_MIN = W.TEST_MINUTES
TUNE_STARTS = Z.TUNE_STARTS
TEST_STARTS = Z.TEST_STARTS
WHOLE_STARTS = W.WHOLE_STARTS
TUNE_OFF = C.TUNE_OFF
TEST_OFF = C.TEST_OFF
DAY_LOSS = 0.015


def usd(x):
    if x is None:
        return "-"
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def pct_str(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}%"


def fmt_opt(x, nd=2):
    return "-" if x is None else f"{x:+.{nd}f}"


def rank_key(r):
    return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])


def build_shared(arr, slice_offset, daily, avg20, has20, offs, cost_rt, coin):
    kc, _ = C.keeper_candidates(arr, cost_rt, coin)
    rc, _ = C.resistance_candidates(arr, cost_rt, coin)
    jc, _ = C.johnwick_candidates(arr, slice_offset, offs, daily, cost_rt, coin)
    ic, _ = C.ib_candidates(arr, slice_offset, offs, avg20, has20)
    shared = []
    for cand in kc + rc + jc + ic:
        tr = C.shared_exit_trade(arr, cand, cost_rt, coin)
        if tr is not None:
            shared.append(tr)
    return shared


def prepare_book(trades, coins):
    rank = {c: i for i, c in enumerate(coins)}
    ts = [t for t in trades if t["coin"] in rank]
    ts.sort(key=lambda t: (int(t["entry_min"]), rank[t["coin"]], C.PRIORITY[t["setup"]],
                           float(t.get("push_ts_s", int(t["entry_min"]) * 60.0)),
                           int(t.get("signal_no", 0)), int(t["signal_min"])))
    return ts, rank


def select_book(book, start_min, guard=False, day_loss=DAY_LOSS):
    ts, rank = book
    out = []
    last_exit = -1
    if not guard:
        for t in ts:
            if int(t["signal_min"]) < start_min:
                continue
            e = int(t["entry_min"])
            if e < last_exit:
                continue
            out.append(t)
            last_exit = int(t["exit_min"])
        return out, None
    day_state = {}
    exit_list = []
    exit_prefix = [0.0]
    bal_now = START_BAL
    skipped_guard = 0
    blocked_days = set()
    for t in ts:
        if int(t["signal_min"]) < start_min:
            continue
        e = int(t["entry_min"]); x = int(t["exit_min"])
        if e < last_exit:
            continue
        D = e // 1440
        if D not in day_state:
            idx = bisect.bisect_right(exit_list, D * 1440)
            ds = START_BAL + exit_prefix[idx]
            day_state[D] = {"start": ds, "min": ds}
        stD = day_state[D]
        if stD["min"] <= stD["start"] * (1.0 - day_loss) + 1e-9:
            skipped_guard += 1
            blocked_days.add(D)
            continue
        bal_before = bal_now
        exit_day = x // 1440
        for k in range(D, exit_day + 1):
            if k not in day_state:
                idx = bisect.bisect_right(exit_list, k * 1440)
                ds = START_BAL + exit_prefix[idx]
                day_state[k] = {"start": ds, "min": ds}
            stk = day_state[k]
            worst_eq = bal_before + min(0.0, float(t["worst_usd"]))
            if worst_eq < stk["min"]:
                stk["min"] = worst_eq
            if k == exit_day:
                eq_after = bal_before + float(t["pnl_usd"])
                if eq_after < stk["min"]:
                    stk["min"] = eq_after
            if stk["min"] <= stk["start"] * (1.0 - day_loss) + 1e-9:
                blocked_days.add(k)
        out.append(t)
        last_exit = x
        exit_list.append(x)
        exit_prefix.append(exit_prefix[-1] + float(t["pnl_usd"]))
        bal_now = bal_before + float(t["pnl_usd"])
    for k, st in day_state.items():
        if st["min"] <= st["start"] * (1.0 - day_loss) + 1e-9:
            blocked_days.add(k)
    return out, {"day_loss_pct": day_loss * 100.0,
                 "blocked_days": len(blocked_days),
                 "skipped_candidates": int(skipped_guard),
                 "first_blocked_days": sorted(int(k) for k in blocked_days)[:10]}


def metrics_book(book, starts, period_min, guard=False):
    seq0, ginfo = select_book(book, 0, guard)
    bal = START_BAL; worst = START_BAL
    wins = []; losses = []; outcomes = collections.Counter()
    by_setup = collections.Counter(); by_coin = collections.Counter(); holds = []
    for t in seq0:
        wm = bal + t["worst_usd"]
        worst = min(worst, wm)
        nb = bal + t["pnl_usd"]
        worst = min(worst, nb)
        bal = nb
        (wins if t["net_d"] > 0 else losses).append(t["net_d"])
        outcomes[t["outcome"]] += 1
        by_setup[t["setup"]] += 1
        by_coin[t["coin"]] += 1
        holds.append(t.get("hold_min", 0))
    rows = []
    for s in starts:
        sm = int(s) * 1440
        seq, _ = select_book(book, sm, guard)
        w = C.walk_single(seq, sm, period_min)
        w["start_day"] = int(s)
        rows.append(w)
    st = C.summarize_starts(rows)
    return {
        "trades": len(seq0), "wins": len(wins), "losses": len(losses),
        "win_rate_pct": round(100.0 * len(wins) / len(seq0), 2) if seq0 else None,
        "avg_win_pct": round(float(np.mean(wins)), 4) if wins else None,
        "avg_loss_pct": round(float(np.mean(losses)), 4) if losses else None,
        "best_trade_pct": round(max((t["net_d"] for t in seq0), default=0.0), 4) if seq0 else None,
        "worst_trade_pct": round(min((t["net_d"] for t in seq0), default=0.0), 4) if seq0 else None,
        "net_usd": round(sum(t["pnl_usd"] for t in seq0), 2),
        "worst_balance": round(worst, 2),
        "outcomes": dict(outcomes),
        "trades_by_setup": dict(by_setup),
        "trades_by_coin": dict(by_coin),
        "avg_hold_min": round(float(np.mean(holds)), 2) if holds else None,
        **st,
        "guard": ginfo,
    }


def metric_cells(m):
    wr = m.get("win_rate_pct")
    if wr is None and m.get("trades"):
        wr = round(100.0 * m["wins"] / m["trades"], 2)
    return (f"{m.get('trades', 0)} | {pct_str(wr, 1)} | {fmt_opt(m.get('avg_win_pct'))} | "
            f"{fmt_opt(m.get('avg_loss_pct'))} | {m.get('passes', 0)}/{m.get('starts', 0)} | "
            f"{G.fmt_days(m.get('median_days'))} | {usd(m.get('net_usd'))} | "
            f"{usd(m.get('worst_balance'))} | {m.get('floor_touches', 0)}")


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print("CHOICES BEFORE THE RUN:", flush=True)
    print("  Row 1: entries a keeper fast, b resistance flip, c John Wick, e Initial Balance; shared exit "
          "goal +1.5%, stop -1.0%, hold 180m; full $1,000 slot, own spread/depth; one position, no swap.", flush=True)
    print("  Coin set = one shared book across the set; sort by entry minute, set coin order, setup a,b,c,e, "
          "push timestamp, signal number; next entry at or after last exit minute. Keeper on same set uses the "
          "same shared-book sequencing and coin order.", flush=True)
    print("  Sets: 1 ADA/BTC/UNI; 2 ADA/BTC/UNI/ZEC; 3 all 13 coins. Tune 56d (12 starts), test 37.0625d "
          "(8 starts), whole year 356.0625d (72 starts). Best set picked on ZEC tune half by passes, net, "
          "fewer floor touches, fewer trades (tie -> lower set number).", flush=True)
    print("  Floor guard on best set only: UTC day; day-start balance before that day's exits; track realised "
          "closes and open worst marks; once day equity <= day_start x 0.985, stop opening new trades for the "
          "rest of that UTC day; open trade runs to shared exit; reset next UTC day. Keeper stays unguarded.", flush=True)
    print("  Beats keeper on passes and floors at the same time = strictly more passes AND strictly fewer floor "
          "touches on the same set and segment.", flush=True)

    spreads = M.load_spread()
    assert W.FRESH_ALL.exists() and W.OLD_TAPE.exists()
    zfa = np.load(str(W.FRESH_ALL))
    zo = np.load(str(W.OLD_TAPE))
    assert int(zfa["ZECUSD_C"].shape[0]) == FRESH_MIN
    assert int(zo["ZECUSD_C"].shape[0]) == OLD_MIN

    seg_order = [
        ("tune", TUNE_OFF, TUNE_MIN, TUNE_STARTS),
        ("test", TEST_OFF, TEST_MIN, TEST_STARTS),
        ("whole", 0, WHOLE_MIN, WHOLE_STARTS),
    ]
    results = {}
    best_set = None
    best_label = None
    for seg_name, slice_offset, period_min, starts in seg_order:
        ts_seg = time.time()
        streams = {}
        for coin in COINS:
            fresh_full = Z.load_slice(zfa, coin, 0, FRESH_MIN)
            old = M.load_coin_slice(zo, coin, 0, 263)
            whole_arr = W.join_arr(old, fresh_full)
            assert len(whole_arr["C"]) == WHOLE_MIN, (coin, len(whole_arr["C"]))
            cost = spreads[coin]["cost_rt"]
            daily = T.build_daily(whole_arr)
            avg20, has20 = IB.daily_range20(whole_arr)
            offs = T.ny_offsets(len(avg20))
            if seg_name == "whole":
                arr = whole_arr
            elif seg_name == "tune":
                arr = Z.load_slice(zfa, coin, 0, TUNE_MIN)
            else:
                arr = Z.load_slice(zfa, coin, TUNE_MIN, FRESH_MIN)
            shared = build_shared(arr, slice_offset, daily, avg20, has20, offs, cost, coin)
            streams[coin] = shared
        seg_out = {}
        books_tmp = {}
        for sid, set_coins, label in SETS:
            all_trades = [t for c in set_coins for t in streams[c]]
            keeper_trades = [t for c in set_coins for t in streams[c] if t["setup"] == "keeper"]
            book1 = prepare_book(all_trades, set_coins)
            bookk = prepare_book(keeper_trades, set_coins)
            m1 = metrics_book(book1, starts, period_min, guard=False)
            mk = metrics_book(bookk, starts, period_min, guard=False)
            seg_out[sid] = {"label": label, "coins": set_coins, "row1": m1, "keeper": mk}
            books_tmp[sid] = book1
            print(f"{seg_name:5s} {label:38s} ROW1 {m1['passes']}/{m1['starts']} net=${m1['net_usd']:9.2f} "
                  f"tr={m1['trades']:5d} floor={m1['floor_touches']:2d} worst=${m1['worst_balance']:8.2f} | "
                  f"KEEPER {mk['passes']}/{mk['starts']} net=${mk['net_usd']:9.2f} tr={mk['trades']:5d} "
                  f"floor={mk['floor_touches']:2d} worst=${mk['worst_balance']:8.2f}", flush=True)
        if seg_name == "tune":
            best_set = max(("1", "2", "3"),
                           key=lambda sid: (rank_key(seg_out[sid]["row1"]), -int(sid)))
            best_label = seg_out[best_set]["label"]
            print(f"BEST SET on tune: {best_label}", flush=True)
        mg = metrics_book(books_tmp[best_set], starts, period_min, guard=True)
        seg_out[best_set]["guard"] = mg
        gm = mg["guard"]
        print(f"  GUARD {best_label}: {mg['passes']}/{mg['starts']} net=${mg['net_usd']:.2f} "
              f"tr={mg['trades']} floor={mg['floor_touches']} worst=${mg['worst_balance']:.2f} "
              f"blocked_days={gm['blocked_days']} skipped={gm['skipped_candidates']}", flush=True)
        results[seg_name] = seg_out
        print(f"  segment {seg_name} done in {time.time()-ts_seg:.1f}s", flush=True)

    # Verdict fields
    simultaneous_unguarded = {}
    for seg_name in ("tune", "test", "whole"):
        hits = []
        for sid, _, _ in SETS:
            r1 = results[seg_name][sid]["row1"]; kp = results[seg_name][sid]["keeper"]
            if r1["passes"] > kp["passes"] and r1["floor_touches"] < kp["floor_touches"]:
                hits.append(sid)
        simultaneous_unguarded[seg_name] = hits
    guard_simultaneous = {}
    guard_less_floors = {}
    for seg_name in ("tune", "test", "whole"):
        g = results[seg_name][best_set]["guard"]; kp = results[seg_name][best_set]["keeper"]
        guard_simultaneous[seg_name] = bool(g["passes"] > kp["passes"]
                                            and g["floor_touches"] < kp["floor_touches"])
        guard_less_floors[seg_name] = bool(g["floor_touches"] < kp["floor_touches"])
    any_guard_simul = any(guard_simultaneous.values())

    doc = {
        "format": "scout_anthony_row1_sets_guard_v1",
        "kind": "anthony_row1_coin_sets_and_daily_floor_guard",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "choices_before_run": {
            "row1": "Entries a keeper fast, b resistance flip, c John Wick, e Initial Balance exactly as tested; shared exit goal +1.5%, stop -1.0%, hold 180 one-minute bars; exits scan next 180 1m bars after entry bar; stop first on tie; timeout at close of last valid bar; full $1,000 slot; own spread/depth; one position, no swap.",
            "coin_set_book": "A coin set is one shared book across all coins in the set (one $1,000 slot shared; not separate per-coin books). Sort by entry minute, set coin order, setup priority a,b,c,e, push timestamp, signal number, signal minute; next entry at or after last exit minute (same-bar re-entry allowed as keeper path). Keeper on the same set uses the same shared-book sequencing and coin order.",
            "sets": {sid: {"label": label, "coins": coins} for sid, coins, label in SETS},
            "segments": "Tune 2026-09-21 00:00 -> 2026-11-16 00:00 UTC (56d, 12 starts 0..55); test 2026-11-16 00:00 -> 2026-12-23 01:30 UTC (37.0625d, 8 starts 0..35); whole year 2026-01-01 00:00 -> 2026-12-23 01:30 UTC (356.0625d, 72 starts 0..355). Starts every 5th day. Daily 50-day bias and 20-day IB range for tune/test from whole tape; signals/trades on slice.",
            "best_set_pick": "Best set picked on the tune half by passes, net, fewer floor touches, fewer trades (tie -> lower set number).",
            "floor_guard": "On best set row 1 only: UTC calendar days. At each UTC day start, day-start balance = realised balance at 00:00 UTC before that day's exits. Track lowest day equity from realised closes and open worst marks (same check as floor). Once day equity <= day_start x 0.985 (1.5% under day start), stop opening new trades for the rest of that UTC day. An open trade runs to its shared exit. Guard resets next UTC day. Keeper unguarded.",
            "simultaneous_beat": "Strictly more passes AND strictly fewer floor touches than keeper on the same set and segment.",
            "contest": "$1,000 start, +12% target ($1,120), -3% floor ($970); floor on worst open mark and realised close; pass = target before any floor touch; full $1,000 slot; open at tape end not counted.",
        },
        "sets": [{"id": sid, "label": label, "coins": coins} for sid, coins, label in SETS],
        "results": results,
        "best_set": best_set,
        "best_set_label": best_label,
        "verdict": {
            "best_set": best_set,
            "best_set_label": best_label,
            "simultaneous_unguarded_by_segment": simultaneous_unguarded,
            "guard_simultaneous_by_segment": guard_simultaneous,
            "guard_floor_touches_less_than_keeper_by_segment": guard_less_floors,
            "any_guard_simultaneous": bool(any_guard_simul),
            "rank_key": "passes, net, fewer floor touches, fewer trades",
        },
        "models_changed": False,
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"\nbest set {best_set}; guard simultaneous {guard_simultaneous}; any={any_guard_simul}")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def header():
    return ("| Segment | Book | Trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | "
            "Worst balance | Floor touches |\n"
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")


def set_table(doc, sid):
    L = [header()]; A = L.append
    for seg_name, seg_label in (("tune", "Tune"), ("test", "Test"), ("whole", "Whole year")):
        z = doc["results"][seg_name][sid]
        A(f"| {seg_label} | Row 1 (a,b,c,e) | {metric_cells(z['row1'])} |")
        A(f"| {seg_label} | Keeper on same set | {metric_cells(z['keeper'])} |")
    return L


def build_report(doc):
    L = []; A = L.append
    v = doc["verdict"]; best = doc["best_set"]; blabel = doc["best_set_label"]
    A("# Anthony's row 1 on three coin sets, with one daily floor guard on the best set (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, "
      "console, Rainforest job or phone push changed. No model file changed.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open "
      "mark and realised close; pass = target before any floor touch; full $1,000 slot; coin's own spread and "
      "own depth (entry excess at entry bar high, exit excess at exit bar low).")
    A("- A coin set is ONE shared book across the coins in the set (one $1,000 slot; not separate per-coin "
      "books). The keeper on the same set uses the same shared-book sequencing and coin order.")
    A("- Segments: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test 2026-11-16 00:00 "
      "to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC "
      "(356.0625 days, 72 starts). Starts every 5th day. Daily 50-day bias and 20-day IB range for tune/test "
      "use whole-tape history; signals and trades run on the slice.")
    A("")
    A("## Choices made before the run")
    A("")
    ch = doc["choices_before_run"]
    A(f"- Row 1 entries and shared exit: {ch['row1']}")
    A(f"- Coin set book and tie order: {ch['coin_set_book']}")
    for s in doc["sets"]:
        A(f"- {s['label']}: {', '.join(s['coins'])}.")
    A(f"- Segments: {ch['segments']}")
    A(f"- Best set pick: {ch['best_set_pick']}")
    A(f"- Floor guard: {ch['floor_guard']}")
    A(f"- Simultaneous beat rule: {ch['simultaneous_beat']}")
    A("- Wins are net after spread and depth > 0; losses are net <= 0. Passes are out of the start days on "
      "that segment. Median days cover passing starts only. Floor touches count starts that touch the floor.")
    A("")
    A("## 1. Set 1: ADAUSD + BTCUSD + UNIUSD")
    A("")
    L.extend(set_table(doc, "1"))
    A("")
    A("## 2. Set 2: ADAUSD + BTCUSD + UNIUSD + ZECUSD")
    A("")
    L.extend(set_table(doc, "2"))
    A("")
    A("## 3. Set 3: all 13 coins")
    A("")
    L.extend(set_table(doc, "3"))
    A("")
    A("## 4. Best set and floor guard")
    A("")
    A(f"- **Best set picked on the tune half:** {blabel}.")
    A("")
    A("| Segment | Book | Trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Guard blocked days / skipped entries |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for seg_name, seg_label in (("tune", "Tune"), ("test", "Test"), ("whole", "Whole year")):
        z = doc["results"][seg_name][best]
        g = z["guard"]; gi = g.get("guard") or {}
        A(f"| {seg_label} | Row 1, no guard | {metric_cells(z['row1'])} | - |")
        A(f"| {seg_label} | Row 1 + guard | {metric_cells(g)} | "
          f"{gi.get('blocked_days', 0)} / {gi.get('skipped_candidates', 0)} |")
        A(f"| {seg_label} | Keeper on same set | {metric_cells(z['keeper'])} | - |")
    A("")
    A("## 5. Verdict")
    A("")
    A(f"- **Best set:** {blabel} wins the tune pick among sets 1-3 by passes, net, fewer floor touches, "
      f"fewer trades.")
    for seg_name, seg_label in (("tune", "Tune"), ("test", "Test"), ("whole", "Whole year")):
        r1 = doc["results"][seg_name][best]["row1"]
        g = doc["results"][seg_name][best]["guard"]
        kp = doc["results"][seg_name][best]["keeper"]
        A(f"- **{blabel} — {seg_label}:** row 1 {r1['passes']}/{r1['starts']} passes, {usd(r1['net_usd'])} net, "
          f"{r1['floor_touches']} floor touches; row 1 + guard {g['passes']}/{g['starts']} passes, "
          f"{usd(g['net_usd'])} net, {g['floor_touches']} floor touches; keeper {kp['passes']}/{kp['starts']} "
          f"passes, {usd(kp['net_usd'])} net, {kp['floor_touches']} floor touches.")
    A(f"- **Guard effect on the best set:** "
      + "; ".join(
          f"{seg_label} passes {doc['results'][seg_name][best]['row1']['passes']} -> "
          f"{doc['results'][seg_name][best]['guard']['passes']}, floor touches "
          f"{doc['results'][seg_name][best]['row1']['floor_touches']} -> "
          f"{doc['results'][seg_name][best]['guard']['floor_touches']}"
          for seg_name, seg_label in (("tune", "tune"), ("test", "test"), ("whole", "whole"))
      ) + ".")
    A(f"- **Does the best set + guard beat the keeper on passes AND floor touches at the same time?** "
      + ("Yes on at least one segment." if v["any_guard_simultaneous"] else "No, not on any segment (tune, test or whole year).")
      + " Per segment: " + "; ".join(
          f"{seg_name}: {'yes' if v['guard_simultaneous_by_segment'][seg_name] else 'no'} "
          f"(passes {doc['results'][seg_name][best]['guard']['passes']} vs {doc['results'][seg_name][best]['keeper']['passes']}, "
          f"floors {doc['results'][seg_name][best]['guard']['floor_touches']} vs {doc['results'][seg_name][best]['keeper']['floor_touches']})"
          for seg_name in ("tune", "test", "whole")) + ".")
    A(f"- **Any coin set, row 1 with no guard, beats the keeper on both passes and floors:** "
      + "; ".join(
          f"{seg_name}: " + (", ".join(f"set {x}" for x in v["simultaneous_unguarded_by_segment"][seg_name])
                             if v["simultaneous_unguarded_by_segment"][seg_name] else "none")
          for seg_name in ("tune", "test", "whole")) + ".")
    A(f"- **Guard floor effect vs keeper:** guard has fewer floor touches than keeper on "
      + ", ".join(f"{seg_name}={'yes' if v['guard_floor_touches_less_than_keeper_by_segment'][seg_name] else 'no'}"
                  for seg_name in ("tune", "test", "whole")) + ".")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Limits")
    A("")
    A("- Coin set trades use the exact tested entry triggers from the earlier row 1 test; shared exit replaces "
      "each entry's own exit. Entry bar low is not used for stop/worst (same as keeper exit scan). Stops fill "
      "at the stop price, goals at the goal price; depth excess uses bar high on entry and bar low on exit.")
    A("- One shared $1,000 slot per coin set; a trade arriving while a position is open is skipped, no swap. "
      "Same-bar re-entry at the last exit minute is allowed, as in the tested keeper path. Coin order decides "
      "exact same-minute ties.")
    A("- Floor guard uses UTC calendar days and day-start realised balance; open worst marks and realised "
      "closes can trigger the guard; open trades still run to their shared exit. Guard applies to the best "
      "set's row 1 book only, not the keeper.")
    A("- Tune/test slices rebuild 1m/5m/15m bars from the slice only; daily 50-day bias and 20-day IB range "
      "use whole-tape history. Whole-year starts share overlapping days. Mean/median days only cover passing "
      "starts. The all-coin fresh tape is a local Kraken Trades rebuild (same method as accepted tapes).")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_anthony_row1_sets_guard_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_anthony_row1_sets_guard_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ANTHONY_ROW1_SETS_GUARD_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
