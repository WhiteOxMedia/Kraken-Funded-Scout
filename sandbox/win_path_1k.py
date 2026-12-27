"""Replay an exact winning 1k contest path from race_grid_results.jsonl."""
import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

import race_grid as rg
import race_grid_core as core

ROOT = Path(__file__).resolve().parent
T0 = rg.T0
STOP_GRID = rg.STOP_GRID


def utc(minute):
    return datetime.fromtimestamp(T0 + int(minute) * 60, timezone.utc).strftime("%Y-%m-%d %H:%M")


def outcome_reason(D, c, i, si, entry_t, px, goal, trail, hold, stop_pct):
    b = D.bars[c]
    idx0 = entry_t + 1
    idx1 = min(entry_t + int(hold) + 1, rg.T)
    if idx1 <= idx0:
        return "time"
    h = b["H"][idx0:idx1]; l = b["L"][idx0:idx1]; cc = b["C"][idx0:idx1]
    M = len(h)
    gi = M
    if goal is not None:
        hit = h >= px * (1.0 + goal)
        if hit.any():
            gi = int(np.argmax(hit))
    tr_idx = M
    if trail is not None:
        peak = np.maximum.accumulate(h)
        tstop = peak * (1.0 - trail)
        hit = l <= tstop
        if hit.any():
            tr_idx = int(np.argmax(hit))
    if gi < M and gi <= tr_idx:
        base_idx = gi; base_r = "goal"
    elif tr_idx < M:
        base_idx = tr_idx; base_r = "trail"
    else:
        base_idx = M - 1; base_r = "time"
    spx = px * (1.0 - stop_pct)
    hit = l <= spx
    if hit.any():
        si_first = int(np.argmax(hit))
        if si_first <= base_idx:
            return "stop"
    return base_r


def replay(row, day):
    D = core._init_worker()
    tier_name = "1k"
    tier = rg.TIERS[tier_name]
    fam = row["family"]; params = row["params"]; push_usd = row["push_usd"]
    entries, outs = core.get_outcomes(
        D, fam, params, tier_name, push_usd, row["goal"], row["trail"],
        row["hold"], row.get("partial"), row.get("partial_plan"),
        row.get("ladder"), row.get("ladder_plan"),
        only_si=(row["stop_idx"] if row["risk_mode"] in ("dollar", "percent") else None))
    start_bal = tier["start"]; target = tier["target"]; floor = tier["floor"]
    base_slot = tier["slot"]; n_slots = tier["n_slots"]; unit = tier["unit"]
    stop_pct = float(STOP_GRID[row["stop_idx"]])
    s = day * 1440
    ptr = {c: int(np.searchsorted(entries[c]["t"], s)) for c in rg.COINS}
    balance = start_bal; open_pos = []; trades = []
    passed = False; pass_time = None; touched = False; guard = 0
    goal = row["goal"]
    while guard < 200000:
        guard += 1
        next_t = rg.T + 1; next_c = None
        for c in rg.COINS:
            tc = entries[c]["t"]
            if ptr[c] < len(tc) and tc[ptr[c]] < next_t:
                next_t = int(tc[ptr[c]]); next_c = c
        open_pos.sort(key=lambda z: z["exit_time"])
        ex_t = open_pos[0]["exit_time"] if open_pos else rg.T + 1
        if next_c is None and not open_pos:
            break
        if ex_t <= next_t and open_pos:
            pos = open_pos.pop(0)
            pnl = pos["notional"] * (pos["exit_gross"] - pos["cost"])
            balance += pnl
            exit_px = pos["px"] * (1.0 + pos["exit_gross"])
            trades.append(dict(
                coin=pos["coin"], entry_time=utc(pos["entry_t"]),
                entry_time_min=pos["entry_t"], entry_px=round(pos["px"], 8),
                dollars_in=round(pos["notional"], 2),
                exit_time=utc(ex_t), exit_time_min=ex_t,
                exit_px=round(exit_px, 8), exit_reason=pos["reason"],
                cost_pct=round(pos["cost"] * 100, 6),
                net=round(pnl, 4), balance=round(balance, 4),
                exit_gross=round(pos["exit_gross"], 6)))
            if balance <= floor:
                touched = True; break
            if balance >= target:
                passed = True; pass_time = ex_t; break
            continue
        c = next_c; i = ptr[c]; ptr[c] += 1
        t = int(entries[c]["t"][i])
        if t >= rg.T:
            continue
        cost = D.cost[c]
        if not core._gate_ok(D, entries, c, i, row["gate"], base_slot, goal, cost):
            continue
        cushion = max(0.0, balance - floor)
        if row["risk_mode"] == "dollar":
            risk_d = float(row["risk_value"]) * unit
            notional = min(base_slot, risk_d / stop_pct) if stop_pct > 0 else 0.0
            si = row["stop_idx"]
        elif row["risk_mode"] == "percent":
            risk_d = float(row["risk_value"]) * max(0.0, balance)
            notional = min(base_slot, risk_d / stop_pct) if stop_pct > 0 else 0.0
            si = row["stop_idx"]
        else:  # cushion / last_shot
            if row["risk_mode"] == "cushion":
                risk_d = float(row["risk_value"]) * cushion
            else:
                risk_d = (0.5 * cushion if cushion < 0.03 * start_bal else 0.25 * cushion)
            sp = max(0.001, min(0.05, risk_d / base_slot))
            si = int(np.argmin(np.abs(STOP_GRID - sp)))
            notional = base_slot
        if len(open_pos) >= n_slots:
            old = open_pos.pop(0)
            b_old = D.bars[old["coin"]]
            now_px = float(b_old["O"][min(t, rg.T - 1)])
            g_now = now_px / old["px"] - 1.0
            pnl = old["notional"] * (g_now - old["cost"])
            balance += pnl
            trades.append(dict(
                coin=old["coin"], entry_time=utc(old["entry_t"]),
                entry_time_min=old["entry_t"], entry_px=round(old["px"], 8),
                dollars_in=round(old["notional"], 2),
                exit_time=utc(t), exit_time_min=t,
                exit_px=round(now_px, 8), exit_reason="rotation (sold to fund new signal)",
                cost_pct=round(old["cost"] * 100, 6),
                net=round(pnl, 4), balance=round(balance, 4),
                exit_gross=round(g_now, 6)))
            if balance <= floor:
                touched = True; break
            if balance >= target:
                passed = True; pass_time = t; break
        o = outs[c]
        ex_pos = max(int(o["exit_idx"][i, si]), t + 1)
        eg = float(o["exit_gross"][i, si])
        if row["risk_mode"] in ("dollar", "percent"):
            stop_used = stop_pct
        else:
            stop_used = float(STOP_GRID[si])
        reason = outcome_reason(D, c, i, si, t, float(entries[c]["px"][i]),
                                goal, row["trail"], row["hold"], stop_used)
        pos = dict(coin=c, px=float(entries[c]["px"][i]), entry_t=t,
                   notional=notional, cost=cost, exit_time=ex_pos,
                   exit_gross=eg, reason=reason)
        open_pos.append(pos)
    return dict(passed=passed, pass_time=pass_time,
                pass_day=(pass_time - s) / 1440.0 if pass_time is not None else None,
                balance=round(balance, 4), touched=touched, trades=trades)


def main():
    rows = {}
    for line in (ROOT / "race_grid_results.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        if "tier_1k" in r:
            rows[r["row_index"]] = r
    out = {}
    for label, rid in (("narrow_rise_named_rule", 65428696566),
                       ("actual_4_57_day_row", 134202023820)):
        r = rows[rid]
        t = r["tier_1k"]
        passed = [a for a in t["attempts_detail"] if a["passed"]]
        best = min(passed, key=lambda a: a["pass_day"])
        rep = replay(r, best["day"])
        first = [a for a in t["attempts_detail"] if a["day"] < 62]
        second = [a for a in t["attempts_detail"] if a["day"] >= 62]
        out[label] = dict(
            row_index=rid, rule=r, stored={k: t[k] for k in
                ("attempts", "pass_n", "pass_rate", "median_days", "best_days", "worst_bal")},
            stored_best_attempt=best, replay_summary={k: rep[k] for k in
                ("passed", "pass_time", "pass_day", "balance", "touched")},
            replay_trades=rep["trades"],
            first_half=dict(passes=sum(1 for a in first if a["passed"]), attempts=len(first),
                            rate=sum(1 for a in first if a["passed"]) / len(first)),
            second_half=dict(passes=sum(1 for a in second if a["passed"]), attempts=len(second),
                             rate=sum(1 for a in second if a["passed"]) / len(second)),
            start_utc=utc(best["day"] * 1440),
            pass_utc=utc(rep["pass_time"]) if rep["pass_time"] is not None else None,
        )
        print(label, "trades", len(rep["trades"]), "stored pass_day", best["pass_day"],
              "replay pass_day", rep["pass_day"], "stored final", best["final_bal"],
              "replay bal", rep["balance"], "start", out[label]["start_utc"],
              "pass", out[label]["pass_utc"], "halves", out[label]["first_half"], out[label]["second_half"])
    (ROOT / "win_path_1k_data.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    for label in out:
        print("\n==", label, "rules", json.dumps(out[label]["rule"])[:400])
        print("n trades", len(out[label]["replay_trades"]))
        for i, tr in enumerate(out[label]["replay_trades"], 1):
            print(i, tr)


if __name__ == "__main__":
    main()
