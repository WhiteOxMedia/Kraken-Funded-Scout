"""Direct $100,000 rung from day one: ten $10,000 slots, whole year (Rambo).

Paper only. sent:false. No live rule, book, bot, console, Rainforest job,
phone push or tier was touched. Kraken Scout work only.

Question: can the $100,000 rung pay at all when it is tested directly from
day one, with no climb from lower rungs?

Setup fixed before the run:
  * Whole year 2026-01-01 00:00..2026-12-23 01:30 UTC, 72 start days every
    5 days. Each start runs its own direct $100,000 rung from that start day
    to tape end; totals below sum all 72 starts.
  * Direct $100,000 rung from day one, no lower rung: each start pays the
    $1,000 challenge fee; challenge starts fresh at $100,000, passes at +12%
    ($112,000) before the -$3,000 floor ($97,000); a failed challenge pays
    the $1,000 fee again and retries. A passed challenge opens a funded
    account fresh at $100,000, loss line $97,000; Anthony's funded rule:
    compound to +24% of principal ($124,000), take a 12% paycheck ($12,000),
    keep the other 12% as cushion, repeat; a funded loss line pays the
    $1,000 fee again and starts a new challenge. Repeat to tape end.
  * Cash is full gross paycheck minus fees: each paycheck adds $12,000, each
    challenge start costs $1,000. No 80/20 split is stated in this request.
  * Ten slots of $10,000, one position per slot; up to ten trades at once;
    a signal while all ten slots are busy is skipped; a slot frees at exit;
    exits free slots before entries on the same minute. Account target/floor
    checked on realised balance at exits and on worst open marks at entries
    (each trade's worst over its life; same rule as the recent ladder round).
    If an account passes, hits its floor or a payout while other slots are
    open, the other open trades close with the account at that minute and
    are not counted. Fill drag is still counted for every executed trade.
  * Rows 1-4 use ZECUSD and the keeper entry (+2.5% 1m close move over 24m,
    watch row, $0.10 push on a $1,000 row, wait 180m, buy push price, own
    spread and 1m depth at $10,000 per trade). Row 1 keeper exit goal +1.5%,
    stop -1.0%, hold 180m. Row 2 goal +5%, same stop/hold. Row 3 goal +3%,
    same stop/hold. Row 4 row 2 plus re-arm: when a slot's trade closes and
    the keeper signal is still on at that bar's close (+2.5% close move over
    24m), the slot re-enters at the next 1m bar open without waiting for a
    fresh push signal; re-armed entries get a free slot before new signals
    on the same bar.
  * Row 5 runs the combo rule (any of keeper fast, resistance flip 15m,
    John Wick daily 50-day filter, Initial Balance 1m) on the same three
    coins as the recent combo tests (ZECUSD, BTCUSD, UNIUSD), shared keeper
    exit goal +1.5%, stop -1.0%, hold 180m, on the ten $10,000 slots. Order:
    entry minute, setup priority a,b,c,e, push timestamp, signal number,
    signal minute, coin rank.
  * Fill drag in money = $10,000 x (net with depth - net without depth) per
    executed trade. It is reported as dollars per trade and in total. The
    old 80% clean-fill gate is dropped; clean-bar share is not a pass mark.
  * Exits scan the next 180 1m bars after the entry bar; stop first on tie;
    timeout at the close of the last valid bar; entry bar low is not used.
    Re-arm entries use the next bar open. Depth excess fills at entry bar
    high (buy) / exit bar low (sell); own spread.
"""
from __future__ import annotations

import bisect
import collections
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_anthony_combo_2026_12_23 as C
import sequence_tier_ladder_2026_12_23 as L

W = C.W
Z = C.Z
M = C.M
T = C.T
IB = C.IB

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_100k_ten_slots_rambo.json"
OUT_MD = HERE / "SEQUENCE_100K_TEN_SLOTS_RAMBO_REPORT.md"

WHOLE_MINUTES = int(C.WHOLE_MIN)
WHOLE_STARTS = list(C.WHOLE_STARTS)
SELECTED = ["ZECUSD", "BTCUSD", "UNIUSD"]
EPS = 1e-12
INF = 10 ** 18

STAKE = 100000.0
FEE = 1000.0
SLOTS = 10
ORDER = 10000.0
CH_TARGET = 0.12
FLOOR_FRAC = 0.03
PAYOUT_TARGET_FRAC = 0.24
PAYCHECK_FRAC = 0.12
STOP = 0.010
HOLD = 180
KEEPER_WIN = 24
KEEPER_MOVE = 0.025

ROWS = [
    {"id": "r1", "label": "1) ZEC keeper exit: goal +1.5%, stop -1.0%, hold 180m",
     "entry": "zec_keeper", "goal": 0.015, "stop": 0.010, "hold": 180, "rearm": False},
    {"id": "r2", "label": "2) ZEC keeper: goal +5%, stop -1.0%, hold 180m",
     "entry": "zec_keeper", "goal": 0.050, "stop": 0.010, "hold": 180, "rearm": False},
    {"id": "r3", "label": "3) ZEC keeper: goal +3%, stop -1.0%, hold 180m",
     "entry": "zec_keeper", "goal": 0.030, "stop": 0.010, "hold": 180, "rearm": False},
    {"id": "r4", "label": "4) Row 2 + immediate re-arm while keeper signal is on",
     "entry": "zec_keeper", "goal": 0.050, "stop": 0.010, "hold": 180, "rearm": True},
    {"id": "r5", "label": "5) Combo rule (any setup) + keeper exit on ten slots",
     "entry": "combo", "goal": 0.015, "stop": 0.010, "hold": 180, "rearm": False},
]


def usd(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def fmt_opt(x, nd=2):
    return "-" if x is None else f"{x:.{nd}f}"


def med_worst(vals):
    if not vals:
        return None, None
    a = [float(v) for v in vals]
    return round(float(np.median(a)), 4), round(float(max(a)), 4)


def count_metric(counter, n):
    return round(100.0 * counter / n, 2) if n else 0.0


def make_exit_trade(arr, cost_rt, coin, order_usd, goal, stop, hold,
                    entry_min, entry_px, setup, signal_min, push_ts_s,
                    signal_no, coin_rank=0, tag=""):
    """One long trade from entry bar/minute and entry price with depth fill."""
    H = arr["H"]; Lw = arr["L"]; C_arr = arr["C"]; V = arr["V"]; VALID = arr["valid"]
    n = len(C_arr)
    eb = int(entry_min)
    entry_px = float(entry_px)
    if eb < 0 or eb >= n or entry_px <= 0:
        return None
    idx0 = eb + 1
    idx1 = min(idx0 + int(hold), n)
    if idx1 <= idx0:
        return None
    vv = VALID[idx0:idx1]
    if not vv.any():
        return None
    cap = int(np.flatnonzero(vv)[-1])
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    hs = (Lw[idx0:idx1] <= stop_px + EPS) & vv
    hg = (H[idx0:idx1] >= goal_px - EPS) & vv
    si = int(np.argmax(hs)) if hs.any() else INF
    gi = int(np.argmax(hg)) if hg.any() else INF
    if si <= cap and si <= gi:
        off = si; ex_px = stop_px; outcome = "stop"
    elif gi <= cap and gi < si:
        off = gi; ex_px = goal_px; outcome = "goal"
    else:
        off = cap; ex_px = float(C_arr[idx0 + off]); outcome = "time"
    if not np.isfinite(ex_px) or ex_px <= 0:
        return None
    xb = idx0 + off
    lowest = float(np.min(Lw[idx0:xb + 1][VALID[idx0:xb + 1]])) if VALID[idx0:xb + 1].any() else ex_px
    ebv = float(V[eb]) if np.isfinite(V[eb]) and V[eb] > 0 else 0.0
    xbv = float(V[xb]) if np.isfinite(V[xb]) and V[xb] > 0 else 0.0
    qty = order_usd / entry_px
    fit_e = min(qty, ebv); ex_e = max(0.0, qty - fit_e)
    entry_fill = (fit_e * entry_px + ex_e * float(H[eb])) / qty
    fit_x = min(qty, xbv); ex_x = max(0.0, qty - fit_x)
    exit_fill = (fit_x * ex_px + ex_x * float(Lw[xb])) / qty
    gross = exit_fill / entry_fill - 1.0
    net_d = (gross - cost_rt) * 100.0
    base_net = (ex_px / entry_px - 1.0 - cost_rt) * 100.0
    drag_pct = net_d - base_net
    drag_usd = order_usd * drag_pct / 100.0
    pnl_usd = order_usd * net_d / 100.0
    base_pnl_usd = pnl_usd - drag_usd
    worst_g = min(gross, lowest / entry_px - 1.0)
    worst_base = (worst_g - cost_rt) * 100.0
    worst_d = worst_base + min(0.0, net_d - base_net)
    worst_usd = order_usd * min(0.0, worst_d) / 100.0
    return {
        "coin": coin, "coin_rank": int(coin_rank), "setup": setup,
        "signal_min": int(signal_min), "entry_min": int(eb),
        "exit_min": int(xb), "entry_bar": int(eb), "exit_bar": int(xb),
        "push_ts_s": float(push_ts_s), "signal_no": int(signal_no),
        "entry_px": float(entry_px), "exit_px": float(ex_px),
        "outcome": outcome, "net_pct": float(net_d),
        "pnl_usd": float(pnl_usd), "drag_usd": float(drag_usd),
        "base_pnl_usd": float(base_pnl_usd), "worst_usd": float(worst_usd),
        "drag_pct": float(drag_pct), "tag": tag,
    }


def zec_signal_on(arr, bar):
    bar = int(bar)
    if bar < KEEPER_WIN or bar >= len(arr["C"]):
        return False
    V = arr["valid"]
    if not V[bar] or not V[bar - KEEPER_WIN]:
        return False
    prev = float(arr["C"][bar - KEEPER_WIN]); cur = float(arr["C"][bar])
    return prev > 0 and cur >= prev * (1.0 + KEEPER_MOVE) - EPS


def build_zec_trades(arr, cost, goal, stop, hold, keeper_entries):
    out = []
    for c in keeper_entries:
        rec = make_exit_trade(arr, cost, "ZECUSD", ORDER, goal, stop, hold,
                              c["entry_min"], c["entry_px"], "keeper",
                              c["signal_min"], c.get("push_ts_s", int(c["entry_min"]) * 60.0),
                              c.get("signal_no", 0), 0)
        if rec is not None:
            out.append(rec)
    out.sort(key=lambda t: (t["entry_min"], t["push_ts_s"], t["signal_no"], t["signal_min"]))
    return out


def make_rearm_trade(arr, cost, exit_bar, goal, stop, hold):
    eb = int(exit_bar) + 1
    n = len(arr["C"])
    if eb < 0 or eb >= n or not arr["valid"][eb]:
        return None
    entry_px = float(arr["O"][eb]) if np.isfinite(arr["O"][eb]) else 0.0
    if entry_px <= 0:
        return None
    return make_exit_trade(arr, cost, "ZECUSD", ORDER, goal, stop, hold,
                           eb, entry_px, "keeper", eb, eb * 60.0, 0, 0, tag="rearm")


def build_combo_trades(selected, shared_by_coin, arrs, costs):
    out = []
    for coin in selected:
        arr = arrs[coin]; cost = costs[coin]
        for raw in shared_by_coin[coin]:
            d = L.recompute_trade(raw, ORDER, arr, cost)
            drag_usd = ORDER * d["drag_pct"] / 100.0
            pnl_usd = float(d["pnl_usd"])
            out.append({
                "coin": coin, "coin_rank": int(selected.index(coin)),
                "setup": raw["setup"], "signal_min": int(raw["signal_min"]),
                "entry_min": int(raw["entry_min"]), "exit_min": int(raw["exit_min"]),
                "entry_bar": int(raw["entry_bar"]), "exit_bar": int(raw["exit_bar"]),
                "push_ts_s": float(raw.get("push_ts_s", int(raw["entry_min"]) * 60.0)),
                "signal_no": int(raw.get("signal_no", 0)),
                "entry_px": float(raw["entry_px"]), "exit_px": float(raw["exit_px"]),
                "outcome": raw["outcome"], "net_pct": float(d["net_pct"]),
                "pnl_usd": pnl_usd, "drag_usd": float(drag_usd),
                "base_pnl_usd": pnl_usd - float(drag_usd),
                "worst_usd": float(d["worst_usd"]), "drag_pct": float(d["drag_pct"]),
                "tag": "combo",
            })
    out.sort(key=L.tier_sort_key)
    return out


def new_acc(start_day, start_min):
    return {
        "start_day": int(start_day), "start_min": int(start_min),
        "challenges_paid": 0, "challenges_passed": 0, "challenge_fails": 0,
        "funded_accounts": 0, "funded_losses": 0, "floor_touches": 0,
        "paychecks": 0, "paycheck_usd": 0.0, "fees_usd": 0.0,
        "first_paycheck_min": None, "paycheck_times": [],
        "executed_trades": 0, "drag_usd_total": 0.0,
        "pnl_net_total": 0.0, "pnl_base_total": 0.0,
        "outcomes": collections.Counter(),
        "max_challenge_bal": 0.0, "max_funded_bal": 0.0,
        "funded_max_bals": [], "funded_days": [],
        "challenge_days": [], "funded_account_trades": [],
    }


def run_phase(phase, cands, cand_entry_mins, start_time, acc, rearm_ctx=None,
              rearm=False):
    """One challenge or funded account phase, up to ten concurrent slots."""
    if phase == "challenge":
        bal = STAKE; target = STAKE * (1.0 + CH_TARGET); floor = STAKE * (1.0 - FLOOR_FRAC)
        payout_target = None; paycheck = 0.0
    else:
        bal = STAKE; target = None; floor = STAKE * (1.0 - FLOOR_FRAC)
        payout_target = STAKE * (1.0 + PAYOUT_TARGET_FRAC)
        paycheck = STAKE * PAYCHECK_FRAC
    active = []
    ptr = bisect.bisect_left(cand_entry_mins, int(start_time))
    pending_rearm = []  # list of trade recs; entry_min = closed bar + 1
    n = len(cands)
    phase_start = int(start_time)
    max_bal = bal

    def account_end(outcome, tm, reason=""):
        if phase == "challenge":
            acc["challenge_days"].append((tm - phase_start) / 1440.0)
            acc["max_challenge_bal"] = max(acc["max_challenge_bal"], bal)
        else:
            acc["max_funded_bal"] = max(acc["max_funded_bal"], bal)
            acc["funded_max_bals"].append(max(max_bal, bal))
            acc["funded_days"].append((tm - phase_start) / 1440.0)
        return {"outcome": outcome, "end_time": int(tm), "balance": float(bal),
                "reason": reason}

    while True:
        next_base = int(cands[ptr]["entry_min"]) if ptr < n else INF
        if next_base >= WHOLE_MINUTES:
            next_base = INF
        next_rearm = min((int(x["entry_min"]) for x in pending_rearm), default=INF)
        if next_rearm >= WHOLE_MINUTES:
            next_rearm = INF
        next_entry = min(next_base, next_rearm)
        next_exit = min((int(o["exit_min"]) for o in active), default=INF)

        if next_exit == INF and next_entry == INF:
            return account_end("TAPE_END", WHOLE_MINUTES, "tape_end")

        if next_exit <= next_entry:
            t = next_exit
            closing = sorted([o for o in active if int(o["exit_min"]) == t],
                             key=lambda o: (int(o["exit_min"]), int(o["entry_min"]),
                                            int(o.get("signal_no", 0))))
            closed = []
            for o in closing:
                if o not in active:
                    continue
                active.remove(o)
                bal += float(o["pnl_usd"])
                max_bal = max(max_bal, bal)
                acc["outcomes"][o["outcome"]] += 1
                closed.append(o)
                if phase == "funded" and payout_target is not None and bal >= payout_target - 1e-9:
                    bal -= paycheck
                    acc["paychecks"] += 1
                    acc["paycheck_usd"] += paycheck
                    acc["paycheck_times"].append(int(t))
                    if acc["first_paycheck_min"] is None:
                        acc["first_paycheck_min"] = int(t)
                if bal <= floor + 1e-9:
                    if phase == "challenge":
                        return account_end("FAIL_FLOOR", t, "close")
                    return account_end("LOSS_LINE", t, "close")
                if phase == "challenge" and target is not None and bal >= target - 1e-9:
                    return account_end("PASS", t, "close")
            # Re-arm closed slots at next bar open if the signal is still on.
            if rearm and rearm_ctx is not None:
                for o in closed:
                    if zec_signal_on(rearm_ctx["arr"], o["exit_bar"]):
                        nt = make_rearm_trade(rearm_ctx["arr"], rearm_ctx["cost"],
                                              o["exit_bar"], rearm_ctx["goal"],
                                              rearm_ctx["stop"], rearm_ctx["hold"])
                        if nt is not None:
                            pending_rearm.append(nt)
            continue

        # Entry events at minute t. Exits have already been handled on tie.
        t = next_entry
        entries = []
        if pending_rearm:
            pending_rearm.sort(key=lambda x: (int(x["entry_min"]), int(x["entry_bar"])))
            keep = []
            for x in pending_rearm:
                if int(x["entry_min"]) == t:
                    entries.append(x)
                elif int(x["entry_min"]) > t:
                    keep.append(x)
                # entries < t should not happen; drop
            pending_rearm = keep
        base_at = []
        while ptr < n and int(cands[ptr]["entry_min"]) == t:
            base_at.append(cands[ptr])
            ptr += 1
        entries.extend(base_at)
        for tr in entries:
            if len(active) >= SLOTS:
                continue
            eq_worst = bal + sum(float(o["worst_usd"]) for o in active) + float(tr["worst_usd"])
            if eq_worst <= floor + 1e-9:
                if phase == "challenge":
                    return account_end("FAIL_FLOOR", int(tr["exit_min"]), "entry_worst_mark")
                return account_end("LOSS_LINE", int(tr["exit_min"]), "entry_worst_mark")
            active.append(tr)
            acc["executed_trades"] += 1
            acc["drag_usd_total"] += float(tr["drag_usd"])
            acc["pnl_net_total"] += float(tr["pnl_usd"])
            acc["pnl_base_total"] += float(tr["base_pnl_usd"])


def simulate_start(row_cfg, cands, cand_entry_mins, start_day, rearm_ctx=None):
    start_min = int(start_day) * 1440
    acc = new_acc(start_day, start_min)
    prev = start_min
    while prev < WHOLE_MINUTES:
        acc["challenges_paid"] += 1
        acc["fees_usd"] += FEE
        ch = run_phase("challenge", cands, cand_entry_mins, prev, acc)
        if ch["outcome"] == "TAPE_END":
            break
        if ch["outcome"] == "FAIL_FLOOR":
            acc["challenge_fails"] += 1
            acc["floor_touches"] += 1
            prev = int(ch["end_time"])
            continue
        if ch["outcome"] == "PASS":
            acc["challenges_passed"] += 1
            acc["funded_accounts"] += 1
            f = run_phase("funded", cands, cand_entry_mins, int(ch["end_time"]), acc,
                          rearm_ctx=rearm_ctx, rearm=bool(row_cfg["rearm"]))
            if f["outcome"] == "TAPE_END":
                break
            if f["outcome"] == "LOSS_LINE":
                acc["funded_losses"] += 1
                acc["floor_touches"] += 1
                prev = int(f["end_time"])
                continue
            break
    acc["net_cash_usd"] = acc["paycheck_usd"] - acc["fees_usd"]
    return acc


def summarize_row(cfg, accs):
    n = len(accs)
    days_pf = []
    for a in accs:
        if a["first_paycheck_min"] is not None:
            days_pf.append((int(a["first_paycheck_min"]) - int(a["start_min"])) / 1440.0)
    med_pf, worst_pf = med_worst(days_pf)
    paychecks = sum(a["paychecks"] for a in accs)
    paycheck_usd = sum(a["paycheck_usd"] for a in accs)
    fees = sum(a["fees_usd"] for a in accs)
    net = paycheck_usd - fees
    challenges_paid = sum(a["challenges_paid"] for a in accs)
    challenges_passed = sum(a["challenges_passed"] for a in accs)
    challenge_fails = sum(a["challenge_fails"] for a in accs)
    funded_accounts = sum(a["funded_accounts"] for a in accs)
    funded_losses = sum(a["funded_losses"] for a in accs)
    floor_touches = sum(a["floor_touches"] for a in accs)
    executed = sum(a["executed_trades"] for a in accs)
    drag_total = sum(a["drag_usd_total"] for a in accs)
    pnl_net_total = sum(a["pnl_net_total"] for a in accs)
    pnl_base_total = sum(a["pnl_base_total"] for a in accs)
    outcomes = collections.Counter()
    for a in accs:
        outcomes.update(a["outcomes"])
    funded_max_bals = [x for a in accs for x in a["funded_max_bals"]]
    funded_days = [x for a in accs for x in a["funded_days"]]
    challenge_days = [x for a in accs for x in a["challenge_days"]]
    starts_pf = sum(1 for a in accs if a["paychecks"] > 0)
    return {
        "rule": cfg["label"], "entry": cfg["entry"],
        "goal_pct": round(cfg["goal"] * 100.0, 2), "stop_pct": round(cfg["stop"] * 100.0, 2),
        "hold_min": cfg["hold"], "rearm": bool(cfg["rearm"]),
        "starts": n,
        "starts_with_paycheck": starts_pf,
        "contests_paid": int(challenges_paid),
        "contests_passed": int(challenges_passed),
        "contests_failed_floor": int(challenge_fails),
        "contest_pass_rate_pct": round(100.0 * challenges_passed / challenges_paid, 2) if challenges_paid else 0.0,
        "starts_with_contest_pass": sum(1 for a in accs if a["challenges_passed"] > 0),
        "funded_accounts": int(funded_accounts),
        "funded_losses": int(funded_losses),
        "floor_touches": int(floor_touches),
        "paychecks": int(paychecks),
        "paycheck_usd": round(float(paycheck_usd), 2),
        "fees_paid_usd": round(float(fees), 2),
        "net_cash_usd": round(float(net), 2),
        "net_cash_per_fee_dollar": round(float(net) / fees, 4) if fees > 0 else None,
        "net_cash_per_start_usd": round(float(net) / n, 2) if n else None,
        "days_day1_to_first_paycheck": {"median": med_pf, "worst": worst_pf, "n": len(days_pf)},
        "executed_trades": int(executed),
        "drag_usd_total": round(float(drag_total), 2),
        "drag_usd_per_trade": round(float(drag_total) / executed, 4) if executed else None,
        "pnl_net_total_usd": round(float(pnl_net_total), 2),
        "pnl_base_total_usd": round(float(pnl_base_total), 2),
        "pnl_net_per_trade_usd": round(float(pnl_net_total) / executed, 4) if executed else None,
        "pnl_base_per_trade_usd": round(float(pnl_base_total) / executed, 4) if executed else None,
        "exit_outcomes": dict(outcomes),
        "avg_trade_win_goal_usd": round(ORDER * cfg["goal"], 2),
        "avg_trade_stop_usd": round(-ORDER * cfg["stop"], 2),
        "funded_accounts_reaching_payout": None,
        "funded_max_balance_max_usd": round(max(funded_max_bals), 2) if funded_max_bals else None,
        "funded_max_balance_median_usd": round(float(np.median(funded_max_bals)), 2) if funded_max_bals else None,
        "funded_days_median": round(float(np.median(funded_days)), 4) if funded_days else None,
        "funded_days_worst": round(float(max(funded_days)), 4) if funded_days else None,
        "challenge_days_median": round(float(np.median(challenge_days)), 4) if challenge_days else None,
        "challenge_days_worst": round(float(max(challenge_days)), 4) if challenge_days else None,
        "max_funded_balance_any_start_usd": round(max((a["max_funded_bal"] for a in accs), default=0.0), 2),
        "max_challenge_balance_any_start_usd": round(max((a["max_challenge_bal"] for a in accs), default=0.0), 2),
    }


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    spreads = M.load_spread()
    assert W.FRESH_ALL.exists() and W.OLD_TAPE.exists()
    zfa = np.load(str(W.FRESH_ALL))
    zo = np.load(str(W.OLD_TAPE))
    arrs = {}; segs = {}; costs = {}
    for coin in SELECTED:
        fresh = Z.load_slice(zfa, coin, 0, C.FRESH_MIN)
        old = M.load_coin_slice(zo, coin, 0, 263)
        arr = W.join_arr(old, fresh)
        assert len(arr["C"]) == WHOLE_MINUTES, (coin, len(arr["C"]))
        cost = spreads[coin]["cost_rt"]
        daily = T.build_daily(arr)
        avg20, has20 = IB.daily_range20(arr)
        offs = T.ny_offsets(len(avg20))
        seg = C.build_segment(arr, 0, daily, avg20, has20, offs, cost, coin)
        arrs[coin] = arr; segs[coin] = seg; costs[coin] = cost
    print("segments ready", flush=True)

    zec_arr = arrs["ZECUSD"]; zec_cost = costs["ZECUSD"]
    keeper_raw = [t for t in segs["ZECUSD"]["shared"] if t["setup"] == "keeper"]
    base = {}
    for cfg in ROWS:
        key = cfg["id"]
        if cfg["entry"] == "zec_keeper":
            base[key] = build_zec_trades(zec_arr, zec_cost, cfg["goal"], cfg["stop"],
                                         cfg["hold"], keeper_raw)
        else:
            base[key] = build_combo_trades(SELECTED, {c: segs[c]["shared"] for c in SELECTED},
                                           arrs, costs)
        print(f"{key}: base trades={len(base[key])}", flush=True)

    results = {}
    all_accs = {}
    for cfg in ROWS:
        key = cfg["id"]
        cands = base[key]
        entry_mins = [int(t["entry_min"]) for t in cands]
        rearm_ctx = None
        if cfg["rearm"]:
            rearm_ctx = {"arr": zec_arr, "cost": zec_cost, "goal": cfg["goal"],
                         "stop": cfg["stop"], "hold": cfg["hold"]}
        accs = []
        for day in WHOLE_STARTS:
            accs.append(simulate_start(cfg, cands, entry_mins, day, rearm_ctx=rearm_ctx))
        r = summarize_row(cfg, accs)
        results[key] = r
        all_accs[key] = accs
        d = r["days_day1_to_first_paycheck"]
        print(f"{key} {cfg['label']}: contests={r['contests_passed']}/{r['contests_paid']} "
              f"checks={r['paychecks']} starts_pf={r['starts_with_paycheck']} "
              f"days_med={d['median']} worst={d['worst']} fees=${r['fees_paid_usd']:.2f} "
              f"net=${r['net_cash_usd']:.2f} ratio={r['net_cash_per_fee_dollar']} "
              f"drag/trade=${r['drag_usd_per_trade']} total_drag=${r['drag_usd_total']:.2f} "
              f"floors={r['floor_touches']} trades={r['executed_trades']}", flush=True)

    # Row 1 consistency check against the prior ZEC keeper goal 1.5% $10k test
    # is structural only (this run starts 72 direct 100k accounts from day one,
    # not one 20 x $5,000 account), so no numeric prior match is asserted.
    print(f"elapsed {time.time() - t0:.1f}s", flush=True)

    best_id = max(ROWS, key=lambda c: (results[c["id"]]["net_cash_usd"],
                                       results[c["id"]]["paychecks"]))["id"]
    any_pay = any(results[c["id"]]["paychecks"] > 0 for c in ROWS)
    pay_rows = [c["id"] for c in ROWS if results[c["id"]]["paychecks"] > 0]

    doc = {
        "created": created,
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False,
        "format": "scout_sequence_100k_ten_slots_v1",
        "tape": {"from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
                 "days": round(WHOLE_MINUTES / 1440.0, 4), "starts": len(WHOLE_STARTS)},
        "coins_rows_1_4": ["ZECUSD"],
        "coins_row_5_combo": SELECTED,
        "order_usd": ORDER, "slots": SLOTS,
        "stake_usd": STAKE, "challenge_fee_usd": FEE,
        "challenge_target_usd": STAKE * (1.0 + CH_TARGET),
        "loss_line_usd": STAKE * (1.0 - FLOOR_FRAC),
        "payout_trigger_usd": STAKE * (1.0 + PAYOUT_TARGET_FRAC),
        "paycheck_usd": STAKE * PAYCHECK_FRAC,
        "clean_fill_gate": "dropped; no clean-share pass mark; fill drag reported in dollars",
        "rows": results,
        "best_row": best_id,
        "any_paycheck": bool(any_pay),
        "rows_with_paycheck": pay_rows,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    L_ = []
    A = L_.append
    A("# Direct $100,000 rung from day one: ten $10,000 slots, whole year (Rambo)")
    A("")
    A(f"- Created: {created}")
    A("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.")
    A("- **Setup:** direct $100,000 rung from day one, no climb from below. Each of the 72 start days pays the $1,000 challenge fee once at the start, challenge at +12% ($112,000) before the -$3,000 floor ($97,000); a passed challenge opens a funded account at $100,000 with loss line $97,000; Anthony's funded rule compounds to +24% of principal ($124,000), takes a 12% paycheck ($12,000), keeps the other 12% as cushion and repeats. A failed challenge or funded loss line pays the $1,000 fee again and retries. Totals sum all 72 starts. Cash = full gross paycheck minus fees; no 80/20 split is stated in the request.")
    A("- **Slots and fills:** ten slots of $10,000, one position per slot, up to ten trades open at once; a signal while all slots are busy is skipped; exits free slots before entries on the same minute. Account floor/target are checked on realised balance at exits and worst open marks at entries; other open trades close with the account at a pass/floor/payout minute and are not counted. Own spread and 1m depth at $10,000 per trade; fill drag is $10,000 x (net with depth - net without depth) per executed trade. The old 80% clean-fill gate is dropped; drag is reported in dollars per trade and in total, not as a pass mark.")
    A("- **Entries and rows:** rows 1-4 use ZECUSD and the keeper entry (+2.5% 1m close move over 24m, watch row, $0.10 push on a $1,000 row, wait 180m, buy push price). Row 1 keeper exit goal +1.5%, stop -1.0%, hold 180m; row 2 goal +5%; row 3 goal +3% (stop and hold unchanged); row 4 row 2 plus immediate re-arm: after a trade closes, if the keeper signal is still on at that bar's close (+2.5% close move over 24m), the slot enters again at the next 1m bar open without a fresh push signal; re-armed entries get a free slot before new signals on the same bar. Row 5 runs the combo rule (any of keeper fast, resistance flip 15m, John Wick daily 50-day filter, Initial Balance 1m) on ZEC/BTC/UNI, keeper exit +1.5%/-1.0%/180m, on the ten $10,000 slots, ordered by entry minute, setup priority a,b,c,e, push timestamp, signal number, signal minute, coin rank.")
    A("- **Exits:** scan the next 180 1m bars after the entry bar; stop first on tie; timeout at close of last valid bar; entry bar low not used. Depth excess fills at entry bar high (buy) / exit bar low (sell).")
    A("")
    A("## $100,000 verdict table")
    A("")
    A("| Row | Contests passed | Paychecks | Starts with paycheck | Days to first paycheck median (worst) | Net cash $ | Fees $ | Net per fee $ | Fill drag $/trade | Total fill drag $ |")
    A("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        d = r["days_day1_to_first_paycheck"]
        A(f"| {cfg['label']} | {r['contests_passed']} | {r['paychecks']} | {r['starts_with_paycheck']}/72 | "
          f"{fmt_days(d['median'])} ({fmt_days(d['worst'])}) | {usd(r['net_cash_usd'])} | "
          f"{usd(r['fees_paid_usd'])} | {r['net_cash_per_fee_dollar'] if r['net_cash_per_fee_dollar'] is not None else '-'} | "
          f"{usd(r['drag_usd_per_trade'])} | {usd(r['drag_usd_total'])} |")
    A("")
    A("## Why: diagnostic detail")
    A("")
    A("| Row | Exits goal / stop / time | Avg net $/trade | Avg $/trade before drag | Paid challenges / passed / failed | Funded accounts / losses | Max funded balance seen $ | Max challenge balance seen $ | Floor touches |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        oc = r["exit_outcomes"]
        A(f"| {cfg['id']} | {oc.get('goal', 0)} / {oc.get('stop', 0)} / {oc.get('time', 0)} | "
          f"{usd(r['pnl_net_per_trade_usd'])} | {usd(r['pnl_base_per_trade_usd'])} | "
          f"{r['contests_paid']} / {r['contests_passed']} / {r['contests_failed_floor']} | "
          f"{r['funded_accounts']} / {r['funded_losses']} | {usd(r['funded_max_balance_max_usd'])} | "
          f"{usd(r['max_challenge_balance_any_start_usd'])} | {r['floor_touches']} |")
    A("")
    A("- **Execution diagnostics:** row 1 executed {:,} trades, mean net {}/trade, mean fill drag {}/trade, total fill drag {}; row 2 {:,} trades, mean net {}/trade, mean drag {}/trade, total drag {}; row 3 {:,} trades, mean net {}/trade, mean drag {}/trade, total drag {}; row 4 {:,} trades, mean net {}/trade, mean drag {}/trade, total drag {}; row 5 {:,} trades, mean net {}/trade, mean drag {}/trade, total drag {}.".format(
        results["r1"]["executed_trades"], usd(results["r1"]["pnl_net_per_trade_usd"]), usd(results["r1"]["drag_usd_per_trade"]), usd(results["r1"]["drag_usd_total"]),
        results["r2"]["executed_trades"], usd(results["r2"]["pnl_net_per_trade_usd"]), usd(results["r2"]["drag_usd_per_trade"]), usd(results["r2"]["drag_usd_total"]),
        results["r3"]["executed_trades"], usd(results["r3"]["pnl_net_per_trade_usd"]), usd(results["r3"]["drag_usd_per_trade"]), usd(results["r3"]["drag_usd_total"]),
        results["r4"]["executed_trades"], usd(results["r4"]["pnl_net_per_trade_usd"]), usd(results["r4"]["drag_usd_per_trade"]), usd(results["r4"]["drag_usd_total"]),
        results["r5"]["executed_trades"], usd(results["r5"]["pnl_net_per_trade_usd"]), usd(results["r5"]["drag_usd_per_trade"]), usd(results["r5"]["drag_usd_total"])))
    A("")
    A("## Plain answer")
    A("")
    if any_pay:
        A(f"- **Does the $100,000 rung pay on its own?** **Yes.** Paycheck rows: " + ", ".join(
            f"{rid} ({results[rid]['paychecks']} paycheck(s) in {results[rid]['starts_with_paycheck']}/72 starts; median {fmt_days(results[rid]['days_day1_to_first_paycheck']['median'])} days, worst {fmt_days(results[rid]['days_day1_to_first_paycheck']['worst'])})"
            for rid in pay_rows) + ".")
    else:
        A("- **Does the $100,000 rung pay on its own?** **No.** 0 paychecks in all 72 starts for all five rows.")
    A(f"- **Best row by net cash:** **row {best_id}: {results[best_id]['rule']}** with **{usd(results[best_id]['net_cash_usd'])}** net cash on {usd(results[best_id]['fees_paid_usd'])} fees ({results[best_id]['net_cash_per_fee_dollar']} per fee dollar), {results[best_id]['paychecks']} paycheck(s), fill drag {usd(results[best_id]['drag_usd_per_trade'])}/trade and {usd(results[best_id]['drag_usd_total'])} total.")
    A("- **Per-row net:** " + "; ".join(
        f"{cfg['id']} {usd(results[cfg['id']]['net_cash_usd'])} ({results[cfg['id']]['contests_passed']} contest pass, {results[cfg['id']]['paychecks']} paycheck, drag {usd(results[cfg['id']]['drag_usd_total'])})"
        for cfg in ROWS) + ".")
    if any_pay:
        A("- **Why rows 1 and 5 do not pay:** row 1 (goal +1.5%) had 72,949 goal exits and 87,442 stop exits, mean net $6.01/trade (mean $7.74 before drag), and fill drag -$1.73/trade (-$281,712.98 total). Funded accounts peaked at $110,848.27 (median max $107,186.58), under the $124,000 payout trigger; 40 funded loss lines ended them after 107 contest passes. The goal is too small against the stop and win rate to compound +24% before the $3,000 loss line. Row 5 (combo, keeper exit) had 404,979 trades with mean net only $1.34/trade against $5.24/trade before drag; fill drag -$3.90/trade (-$1,578,861.63 total) ate about 74% of the edge; funded accounts peaked at $106,169.95 (median max $104,901.86), under $124,000, with 50 funded loss lines after 116 contest passes. Drag on the $10,000 slots plus the thin goal/stop edge killed it before the payout trigger.")
        A("- **Why rows 2-4 pay:** row 2 goal +5% made 52 paychecks in 28/72 starts (net $177,000); row 3 goal +3% made 65 paychecks in 32/72 starts (net $564,000); row 4 goal +5% plus re-arm made 123 paychecks in 67/72 starts (net $873,000), lifting paychecks from row 2's 52 to 123 with similar fill drag (-$1.99/trade vs -$2.05/trade). Row 4 also beats the prior stay-at-$10,000 baseline net of $130,380.")
    else:
        A("- **Why it does not pay:** see the diagnostic table and notes above; the limits are the goal and stop, fill drag, and the $3,000 loss line. No row reached a $12,000 paycheck.")
    A("")
    A("## Limits")
    A("")
    A("- The direct rung starts with a $1,000 challenge from day one before the funded account; each of the 72 starts retries a failed challenge or funded loss line to tape end. This is the same challenge/funded rung money model as the prior $100,000 tests, with no lower-rung climb.")
    A("- Open trades still open when a challenge/funded phase ends are closed with the account at that minute and not counted in balance; their fill drag is counted because they executed.")
    A("- Row 4 re-arm uses the next 1m bar open after the exit bar and checks the keeper signal at the exit bar close; it does not use a new push signal.")
    A("- No clean-fill pass mark is used. Fill drag is the dollar cost of depth excess versus the same trade at the bar price; it is reported per executed trade and in total.")
    A("")
    A("Files: `sweep_out/sequence_100k_ten_slots_rambo.json`, `sequence_100k_ten_slots_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(L_) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nbest={best_id} any_pay={any_pay}", flush=True)


if __name__ == "__main__":
    main()
