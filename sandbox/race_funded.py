"""Funded phase after a +12% contest pass, on the 4-month tape.

Facts used:
- Challenge ends at +12%; funded starts from the contest pass balance.
- Funded floor is static 3% under the tier starting balance (does not move up).
- 1x spot only, no leverage: total open notional is capped at balance / n_slots
  per slot, so total open notional never exceeds balance.
- Funded profit split: 80% withdrawn each positive trade in withdraw80 mode;
  withdraw100 withdraws all positive profit; ride keeps all profit in.
- Risk is sized from the room above the floor: risk$ = share * (balance - floor).
  Stop distance is the rule's stop; notional = min(slot cap, risk$/stop).
"""
import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

import race_grid as rg
import race_grid_core as core

ROOT = Path(__file__).resolve().parent
STOP_GRID = rg.STOP_GRID
SHARES = [0.05, 0.10, 0.25, 0.50]
MODES = ["ride", "withdraw80", "withdraw100"]
OUT = ROOT / "funded_results.json"
MD = ROOT / "FUNDED_RESULTS.md"
TIERS = ["1k", "10k", "25k", "100k"]
# best contest rows per tier from the general grid table
ROW_FOR_TIER = {"1k": 65428696566, "10k": 65428696566,
                "25k": 243807289878, "100k": 243807289878}


def load_rows():
    rows = {}
    for line in (ROOT / "race_grid_results.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        if "tier_1k" in r:
            rows[r["row_index"]] = r
    return rows


def funded_sim(D, entries, outs, tier_name, row, pass_time, start_bal,
               share, mode, stop_idx):
    tier = rg.TIERS[tier_name]
    floor = tier["floor"]; target2 = 2.0 * tier["start"]; target3 = 3.0 * tier["start"]
    nslots = tier["n_slots"]
    stop_pct = float(STOP_GRID[stop_idx])
    s = int(pass_time)
    ptr = {c: int(np.searchsorted(entries[c]["t"], s)) for c in rg.COINS}
    balance = float(start_bal)
    worst = balance; peak = balance
    open_pos = []
    reached2 = None; reached3 = None
    floor_hit = False; withdrawn = 0.0; trades = 0
    guard = 0
    def settle(pnl):
        nonlocal balance, withdrawn, worst, peak, reached2, reached3
        trades_add = 1
        if pnl > 0 and mode == "withdraw80":
            pay = 0.8 * pnl; withdrawn += pay; balance += pnl - pay
        elif pnl > 0 and mode == "withdraw100":
            withdrawn += pnl; balance += 0.0
        else:
            balance += pnl
        worst = min(worst, balance)
        peak = max(peak, balance)
        if reached2 is None and balance >= target2:
            reached2 = True
        if balance >= target3:
            reached3 = True
        return trades_add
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
            trades += settle(pnl)
            if balance <= floor:
                floor_hit = True; break
            if reached3:
                break
            if reached2 and mode == "ride" and False:
                break
            continue
        c = next_c; i = ptr[c]; ptr[c] += 1
        t = int(entries[c]["t"][i])
        if t >= rg.T:
            continue
        risk_d = share * max(0.0, balance - floor)
        if risk_d <= 0:
            floor_hit = True; break
        slot_cap = balance / nslots
        notional = min(slot_cap, risk_d / stop_pct) if stop_pct > 0 else 0.0
        if notional <= 1e-6:
            continue
        cost = D.cost[c]
        if not core._gate_ok(D, entries, c, i, row["gate"], slot_cap, row["goal"], cost):
            continue
        if len(open_pos) >= nslots:
            old = open_pos.pop(0)
            b_old = D.bars[old["coin"]]
            now_px = float(b_old["O"][min(t, rg.T - 1)])
            g_now = now_px / old["px"] - 1.0
            pnl = old["notional"] * (g_now - old["cost"])
            trades += settle(pnl)
            if balance <= floor:
                floor_hit = True; break
            if reached3:
                break
        o = outs[c]
        ex_pos = max(int(o["exit_idx"][i, stop_idx]), t + 1)
        eg = float(o["exit_gross"][i, stop_idx])
        wg = float(o["worst_gross"][i, stop_idx])
        pos = dict(coin=c, px=float(entries[c]["px"][i]), notional=notional,
                   cost=cost, exit_time=ex_pos, exit_gross=eg, worst_gross=wg)
        open_pos.append(pos)
        mark = balance
        for q in open_pos:
            mark += q["notional"] * min(0.0, q["worst_gross"] - q["cost"])
        worst = min(worst, mark)
        if worst <= floor:
            floor_hit = True
            break
    return dict(reached2=bool(reached2), reached3=bool(reached3),
                floor_hit=floor_hit, worst_bal=float(worst), peak_bal=float(peak),
                final_bal=float(balance), withdrawn=float(withdrawn),
                trades=trades, pass_time=s, reached2_time=reached2,
                **{})


def funded_time(D, entries, outs, tier_name, row, pass_time, start_bal,
                share, mode, stop_idx):
    """Same as funded_sim but returns exact minute when 2x is first reached."""
    tier = rg.TIERS[tier_name]
    floor = tier["floor"]; target2 = 2.0 * tier["start"]; target3 = 3.0 * tier["start"]
    nslots = tier["n_slots"]; stop_pct = float(STOP_GRID[stop_idx])
    s = int(pass_time)
    ptr = {c: int(np.searchsorted(entries[c]["t"], s)) for c in rg.COINS}
    balance = float(start_bal); worst = balance; peak_bal = balance; open_pos = []
    hit2_t = None; hit3_t = None; floor_hit = False; withdrawn = 0.0; trades = 0
    def settle(pnl, at):
        nonlocal balance, withdrawn, worst, hit2_t, hit3_t, trades, peak_bal
        trades += 1
        if pnl > 0 and mode == "withdraw80":
            pay = 0.8 * pnl; withdrawn += pay; balance += pnl - pay
        elif pnl > 0 and mode == "withdraw100":
            withdrawn += pnl; balance += 0.0
        else:
            balance += pnl
        worst = min(worst, balance)
        peak_bal = max(peak_bal, balance)
        if hit2_t is None and balance >= target2:
            hit2_t = at
        if hit3_t is None and balance >= target3:
            hit3_t = at
    guard = 0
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
            settle(pnl, ex_t)
            if balance <= floor:
                floor_hit = True; break
            if hit3_t is not None:
                break
            continue
        c = next_c; i = ptr[c]; ptr[c] += 1
        t = int(entries[c]["t"][i])
        if t >= rg.T:
            continue
        if hit2_t is not None and mode == "ride":
            # stop the 2x measurement at first hit for speed; still want 3x separately in another call
            break
        risk_d = share * max(0.0, balance - floor)
        if risk_d <= 0:
            floor_hit = True; break
        slot_cap = balance / nslots
        notional = min(slot_cap, risk_d / stop_pct) if stop_pct > 0 else 0.0
        if notional <= 1e-6:
            continue
        cost = D.cost[c]
        if not core._gate_ok(D, entries, c, i, row["gate"], slot_cap, row["goal"], cost):
            continue
        if len(open_pos) >= nslots:
            old = open_pos.pop(0)
            b_old = D.bars[old["coin"]]
            now_px = float(b_old["O"][min(t, rg.T - 1)])
            g_now = now_px / old["px"] - 1.0
            pnl = old["notional"] * (g_now - old["cost"])
            settle(pnl, t)
            if balance <= floor:
                floor_hit = True; break
            if hit2_t is not None and mode == "ride":
                break
            if hit3_t is not None:
                break
        o = outs[c]
        ex_pos = max(int(o["exit_idx"][i, stop_idx]), t + 1)
        eg = float(o["exit_gross"][i, stop_idx])
        wg = float(o["worst_gross"][i, stop_idx])
        open_pos.append(dict(coin=c, px=float(entries[c]["px"][i]),
                             notional=notional, cost=cost, exit_time=ex_pos,
                             exit_gross=eg, worst_gross=wg))
        mark = balance
        for q in open_pos:
            mark += q["notional"] * min(0.0, q["worst_gross"] - q["cost"])
        worst = min(worst, mark)
        if worst <= floor:
            floor_hit = True; break
    return dict(reached2=hit2_t is not None, hit2_time=hit2_t,
                reached3=hit3_t is not None, hit3_time=hit3_t,
                floor_hit=floor_hit, worst_bal=float(worst),
                peak_bal=float(peak_bal), final_bal=float(balance),
                withdrawn=float(withdrawn), trades=trades)


def main():
    D = core._init_worker()
    rows = load_rows()
    out = {"written": datetime.now(timezone.utc).isoformat(),
           "shares": SHARES, "modes": MODES, "tiers": {}}
    for tier_name in TIERS:
        row = rows[ROW_FOR_TIER[tier_name]]
        entries, outs = core.get_outcomes(
            D, row["family"], row["params"], tier_name, row["push_usd"],
            row["goal"], row["trail"], row["hold"], row.get("partial"),
            row.get("partial_plan"), row.get("ladder"), row.get("ladder_plan"),
            only_si=row["stop_idx"])
        att = row[f"tier_{tier_name}"]["attempts_detail"]
        passed = [a for a in att if a.get("passed")]
        accounts = []
        for a in passed:
            day = a["day"]; s = day * 1440
            pt = s + int(round(a["pass_day"] * 1440))
            bal = float(a.get("final_bal") or rg.TIERS[tier_name]["start"] * 1.12)
            accounts.append((day, s, pt, bal))
        tier_res = {"rule_row": row["row_index"], "rule": {
            "family": row["family"], "params": row["params"],
            "goal": row["goal"], "stop": row["stop"], "trail": row["trail"],
            "hold": row["hold"], "risk_mode": row["risk_mode"],
            "risk_value": row["risk_value"], "gate": row["gate"]},
            "contest_passes": len(accounts), "funded_accounts": len(accounts),
            "scenarios": {}}
        for share in SHARES:
            for mode in MODES:
                recs = []
                for (day, s, pt, bal) in accounts:
                    r = funded_time(D, entries, outs, tier_name, row, pt, bal,
                                    share, mode, row["stop_idx"])
                    days2 = ((r["hit2_time"] - s) / 1440.0) if r["hit2_time"] is not None else None
                    days3 = ((r["hit3_time"] - s) / 1440.0) if r["hit3_time"] is not None else None
                    recs.append(dict(day=day, reached2=r["reached2"], reach2_days=days2,
                                     reached3=r["reached3"], reach3_days=days3,
                                     floor_hit=r["floor_hit"], worst=r["worst_bal"],
                                     peak=r["peak_bal"], final=r["final_bal"],
                                     withdrawn=r["withdrawn"],
                                     trades=r["trades"], start_bal=bal, pass_time=pt))
                n = len(recs)
                r2 = sum(1 for x in recs if x["reached2"])
                r3 = sum(1 for x in recs if x["reached3"])
                d2 = [x["reach2_days"] for x in recs if x["reach2_days"] is not None]
                d3 = [x["reach3_days"] for x in recs if x["reach3_days"] is not None]
                key = f"share{int(share*100)}_{mode}"
                tier_res["scenarios"][key] = dict(
                    funded_n=n, reach2_n=r2, reach2_rate=r2 / n if n else 0.0,
                    reach3_n=r3, reach3_rate=r3 / n if n else 0.0,
                    median_days_to_2x=float(np.median(d2)) if d2 else None,
                    median_days_to_3x=float(np.median(d3)) if d3 else None,
                    worst_bal=float(min(x["worst"] for x in recs)) if recs else None,
                    floor_hits=sum(1 for x in recs if x["floor_hit"]),
                    mean_withdrawn=float(np.mean([x["withdrawn"] for x in recs])) if recs else 0.0,
                    mean_final=float(np.mean([x["final"] for x in recs])) if recs else None,
                    median_final=float(np.median([x["final"] for x in recs])) if recs else None,
                    grew_final_n=sum(1 for x in recs if x["final"] > x["start_bal"]),
                    grew_peak_n=sum(1 for x in recs if x["peak"] > x["start_bal"]),
                    median_peak_multiple=float(np.median([x["peak"] / x["start_bal"] for x in recs])) if recs else None,
                    max_peak_multiple=float(max(x["peak"] / x["start_bal"] for x in recs)) if recs else None,
                    median_trades=float(np.median([x["trades"] for x in recs])) if recs else None)
        out["tiers"][tier_name] = tier_res
        print(tier_name, "accounts", len(accounts), "passes", row[f"tier_{tier_name}"]["pass_n"])
        for k in ("share25_ride", "share50_ride", "share10_ride", "share5_ride",
                  "share25_withdraw80", "share25_withdraw100"):
            v = tier_res["scenarios"].get(k)
            if v:
                print(" ", k, {kk: v[kk] for kk in ("reach2_n", "reach2_rate",
                      "median_days_to_2x", "worst_bal", "floor_hits",
                      "mean_withdrawn", "reach3_n")})
    OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")

    L = ["# Funded phase results — after the +12% contest pass", "",
         f"Written {datetime.now(timezone.utc).isoformat()}", "",
         "Facts: contest ends at +12%; funded floor stays 3% under the tier start; "
         "1x spot only; 80% profit split applies to funded profits. Risk is sized as a "
         "share of the room above the floor. This is a static-floor, no-leverage test.", ""]
    for tier_name in TIERS:
        tr = out["tiers"][tier_name]
        r = tr["rule"]
        L += [f"## Tier ${tier_name}", "",
              f"- Rule: {r['family']} {r['params']} goal={r['goal']} stop={r['stop']} "
              f"trail={r['trail']} hold={r['hold']} gate={r['gate']} (contest passes: {tr['contest_passes']} of 123 starts)",
              "", "| risk share | mode | funded accounts | final grew | peak grew | reach 2x | 2x rate | median days to 2x | reach 3x | worst balance | floor hits | mean withdrawn | median peak x |",
              "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for share in SHARES:
            for mode in MODES:
                k = f"share{int(share*100)}_{mode}"
                v = tr["scenarios"][k]
                L.append(f"| {int(share*100)}% | {mode} | {v['funded_n']} | {v['grew_final_n']} | {v['grew_peak_n']} | {v['reach2_n']} | "
                         f"{v['reach2_rate']*100:.1f}% | {v['median_days_to_2x']} | {v['reach3_n']} | "
                         f"{v['worst_bal']:.2f} | {v['floor_hits']} | {v['mean_withdrawn']:.2f} | "
                         f"{v['median_peak_multiple']:.3f} |")
        L.append("")
    MD.write_text("\n".join(L), encoding="utf-8")
    print("wrote", MD)


if __name__ == "__main__":
    main()
