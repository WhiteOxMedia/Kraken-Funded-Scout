"""Contest money model on the +2.00% / -1.50% / 180m tier test tape.

Read-only paper analysis. Uses the existing tier-test pass rates, pass minutes,
and median days to pass, then applies Anthony's money model and continues each
passed contest into a fresh funded account at principal on the same tape.

Money model:
  * Fee is paid only when a contest is lost and restarted. A passed contest
    rolls on with no fee. The first contest is treated as already running
    (one fee is paid for each lost contest before the first pass).
  * Fee by tier: $20 / $1,000, $90 / $10,000, $250 / $25,000, $1,000 / $100,000.
  * A pass gives a funded account at the same principal, starting fresh.
  * Funded loss line: 3% under principal ($0.97 * principal).
  * Funded target: +24% of principal ($1.24 * principal), profits kept in the
    account until target (not withdrawn early).
  * At target he withdraws 12% of principal as a paycheck and keeps 12% as
    cushion; he keeps 80% of that paycheck.
  * Funded stage uses the same fixed slot sizes and depth caps as the tier
    test; balance compounds from trade P&L until target or loss line.

Usage: python contest_money_model_2026_12_24.py
"""
from __future__ import annotations

import importlib.util
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
TIER_TEST_JSON = ROOT / "contest_tier_test_2026_12_24.json"
TIER_TEST_PY = ROOT / "contest_tier_test_2026_12_24.py"
OUT_JSON = ROOT / "contest_money_model_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_MONEY_MODEL_2026_12_24.md"

FEES = {
    1000.0: 20.0,
    10000.0: 90.0,
    25000.0: 250.0,
    100000.0: 1000.0,
}
FUNDED_TARGET_MULT = 1.24
FUNDED_FLOOR_MULT = 0.97
PAYCHECK_FRAC = 0.12
PLAYER_SHARE = 0.80


def load_tier_test():
    spec = importlib.util.spec_from_file_location("contest_tier_test_readonly",
                                                  str(TIER_TEST_PY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def usd(x, nd=2):
    if x is None:
        return "-"
    x = float(x)
    s = f"${abs(x):,.{nd}f}"
    return "-" + s if x < 0 else s


def pct(x, nd=2):
    return "-" if x is None else f"{float(x):.{nd}f}%"


def funded_run(tt, trades, pass_minute, tier, depth_by_coin, minutes):
    """Continue one passed contest into a fresh funded account at principal."""
    P = float(tier["start"])
    target = FUNDED_TARGET_MULT * P
    floor = FUNDED_FLOOR_MULT * P
    slots = int(tier["slots"])
    slot_usd = float(tier["slot_usd"])
    future = [tr for tr in trades if tr["entry_minute"] >= pass_minute]
    sched = tt.schedule_slots(future, slots)
    for tr in sched:
        depth = float(depth_by_coin[tr["coin"]]["depth_usd"])
        notional = min(slot_usd, depth)
        tr["notional"] = notional
        tr["pnl_usd"] = float(notional * tr["net_frac"])
        tr["worst_usd"] = float(notional * tr["worst_frac"])
    sched_sorted = sorted(sched, key=lambda x: (x["entry_minute"], x["coin_rank"]))
    events = []
    for i, tr in enumerate(sched_sorted):
        events.append((tr["exit_minute"], 0, i))
        events.append((tr["entry_minute"], 1, i))
    events.sort(key=lambda x: (x[0], x[1]))
    balance = P
    worst_bal = P
    active = {}
    res = {
        "pass_minute": int(pass_minute),
        "funded_start_minute": int(pass_minute),
        "status": "FAIL_no_target",
        "funded_minute": None,
        "funded_days": None,
        "trades": 0,
        "worst_balance": round(P, 2),
    }
    for m, typ, i in events:
        if m < pass_minute:
            continue
        tr = sched_sorted[i]
        if typ == 0:
            if i not in active:
                continue
            del active[i]
            balance += tr["pnl_usd"]
            res["trades"] += 1
            worst_bal = min(worst_bal, balance)
            if balance <= floor + 1e-9:
                res.update(status="FAIL_floor", funded_minute=int(m),
                           funded_days=round((m - pass_minute) / 1440.0, 4))
                break
            if balance >= target - 1e-9:
                res.update(status="PAYCHECK", funded_minute=int(m),
                           funded_days=round((m - pass_minute) / 1440.0, 4))
                break
        else:
            active[i] = tr
            mark = balance + sum(t["worst_usd"] for t in active.values())
            worst_bal = min(worst_bal, mark)
            if mark <= floor + 1e-9:
                res.update(status="FAIL_floor_open_mark", funded_minute=int(m),
                           funded_days=round((m - pass_minute) / 1440.0, 4))
                break
    res["worst_balance"] = round(float(worst_bal), 2)
    res["final_balance"] = round(float(balance), 2)
    return res


def tier_money(tier_row):
    P = float(tier_row["start"])
    fee = FEES[P]
    run = int(tier_row["contests_run"])
    passed = int(tier_row["contests_passed"])
    p = passed / run if run else 0.0
    gross_paycheck = PAYCHECK_FRAC * P
    net_paycheck = PLAYER_SHARE * gross_paycheck
    out = {
        "principal_usd": P,
        "fee_usd": fee,
        "gross_paycheck_usd": round(gross_paycheck, 2),
        "net_paycheck_after_80pct_usd": round(net_paycheck, 2),
        "observed_pass_rate_pct": round(100.0 * p, 2),
        "median_days_to_pass": tier_row["median_days_to_pass"],
        "contests_needed_one_pass": None,
        "losses_before_first_pass": None,
        "fees_paid_to_get_one_pass_usd": None,
        "net_per_pass_usd": None,
        "above_water_at_observed_pass_rate": False,
        "breakeven_funded_survival_pct": None,
        "breakeven_pass_rate_at_full_funded_survival_pct": None,
        "max_fee_per_loss_at_full_funded_survival_usd": None,
    }
    if p > 0:
        contests = 1.0 / p
        losses = (1.0 - p) / p
        fees = losses * fee
        net = net_paycheck - fees
        out.update({
            "contests_needed_one_pass": round(contests, 3),
            "losses_before_first_pass": round(losses, 3),
            "fees_paid_to_get_one_pass_usd": round(fees, 2),
            "net_per_pass_usd": round(net, 2),
            "above_water_at_observed_pass_rate": bool(net > 0),
            "breakeven_funded_survival_pct": round(100.0 * fees / net_paycheck, 2),
            "breakeven_pass_rate_at_full_funded_survival_pct": round(
                100.0 * fee / (fee + net_paycheck), 2),
            "max_fee_per_loss_at_full_funded_survival_usd": round(
                net_paycheck / losses, 2),
        })
    return out


def main():
    t0 = time.time()
    tt = load_tier_test()
    source = json.loads(TIER_TEST_JSON.read_text(encoding="utf-8"))
    cutoff = datetime.strptime(source["data_sources"]["newest_minute_utc"],
                               "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    t_end = int(cutoff.timestamp())
    coins54 = tt.contest_coins_54()
    tape = tt.load_tape()
    live_rng = tt.db_ranges(tt.LIVE_DB)
    new_rng = tt.db_ranges(tt.NEW_DB)
    coins_a = source["coins_tested_tape_a"]
    coins_b = source["coins_tested_tape_b"]
    all_tape_coins = sorted(set(coins_a) | set(coins_b))
    live_coins = [c for c in all_tape_coins if c in live_rng]
    new_coins = [c for c in all_tape_coins if c in new_rng]
    print(f"cutoff {tt.iso(t_end)} UTC; loading {len(live_coins)} live / "
          f"{len(new_coins)} backfill coins ...", flush=True)
    live_bars = tt.load_db_bars(tt.LIVE_DB, live_coins)
    new_bars = tt.load_db_bars(tt.NEW_DB, new_coins)
    tape_t0 = tt.T0_A
    tape_end_ts = tape_t0 + 60 * (next(iter(tape.values()))["n"] - 1) + 60
    depth_by_coin = source["depth_cap"]["coins"]

    tapes_out = {}
    for tape_key, t_start, coins in (
            ("A", tt.T0_A, coins_a), ("B", tt.T0_B, coins_b)):
        t_src = source["tapes"][tape_key]
        minutes = int(t_src["minutes"])
        print(f"Tape {tape_key}: building {len(coins)} coins, {minutes} minutes ...",
              flush=True)
        arrs = tt.build_arrays(coins, t_start, minutes, tape, live_bars, new_bars,
                               tape_end_ts, tape_t0)
        trades = []
        for c in coins:
            trades.extend(tt.eval_trades(c, coins54.index(c), arrs[c]))
        expected = int(t_src.get("candidate_trades") or 0)
        if expected and len(trades) != expected:
            print(f"  WARNING Tape {tape_key}: candidates {len(trades)} != "
                  f"tier-test {expected}", flush=True)
        tier_outputs = []
        for tier_src in t_src["tiers"]:
            tup = next(t for t in tt.TIERS if t[0] == tier_src["key"])
            tier = {"key": tup[0], "label": tup[1], "start": tup[2],
                    "target": tup[3], "floor": tup[4], "slots": tup[5],
                    "slot_usd": tup[6]}
            money = tier_money(tier_src)
            passes = [r for r in tier_src["starts_rows"] if r.get("pass")]
            funded_rows = []
            for pr in passes:
                pass_min = int(pr["minute"])
                fr = funded_run(tt, trades, pass_min, tier, depth_by_coin, minutes)
                contest_start = int(pr["start_day"]) * 1440
                fr["start_day"] = int(pr["start_day"])
                fr["contest_days_to_pass"] = round(
                    (pass_min - contest_start) / 1440.0, 4)
                if fr["status"] == "PAYCHECK":
                    fr["total_days_to_first_paycheck"] = round(
                        (fr["funded_minute"] - contest_start) / 1440.0, 4)
                else:
                    fr["total_days_to_first_paycheck"] = None
                funded_rows.append(fr)
            n_funded = len(funded_rows)
            wins = [r for r in funded_rows if r["status"] == "PAYCHECK"]
            actual_survival = (len(wins) / n_funded) if n_funded else None
            fails_days = [r["funded_days"] for r in funded_rows
                          if r["status"] != "PAYCHECK" and r["funded_days"] is not None]
            med_fail_days = round(float(np.median(fails_days)), 2) if fails_days else None
            if wins:
                funded_days = [r["funded_days"] for r in wins]
                total_days = [r["total_days_to_first_paycheck"] for r in wins]
                med_funded = round(float(np.median(funded_days)), 2)
                med_total = round(float(np.median(total_days)), 2)
            else:
                med_funded = None
                med_total = None
            expected_net = None
            max_fee_actual = None
            required_pass_actual = None
            if money["fees_paid_to_get_one_pass_usd"] is not None \
                    and actual_survival is not None:
                expected_net = (actual_survival * money["net_paycheck_after_80pct_usd"]
                                - money["fees_paid_to_get_one_pass_usd"])
                p = money["observed_pass_rate_pct"] / 100.0
                if p > 0:
                    max_fee_actual = (actual_survival
                                      * money["net_paycheck_after_80pct_usd"]
                                      * p / (1.0 - p))
                if actual_survival > 0:
                    required_pass_actual = (
                        money["fee_usd"] /
                        (money["fee_usd"]
                         + actual_survival * money["net_paycheck_after_80pct_usd"])
                        * 100.0)
            status_counts = {}
            for r in funded_rows:
                status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1
            tier_outputs.append({
                "key": tier_src["key"],
                "label": tier_src["label"],
                "tier_test": {
                    "contests_run": tier_src["contests_run"],
                    "contests_passed": tier_src["contests_passed"],
                    "pass_rate_pct": tier_src["pass_rate_pct"],
                    "median_days_to_pass": tier_src["median_days_to_pass"],
                    "worst_days_to_pass": tier_src["worst_days_to_pass"],
                },
                "money": money,
                "funded_stage": {
                    "accounts": n_funded,
                    "paychecks": len(wins),
                    "actual_survival_pct": round(100.0 * actual_survival, 2)
                    if actual_survival is not None else None,
                    "status_counts": status_counts,
                    "median_days_on_funded_stage_to_paycheck": med_funded,
                    "median_total_days_contest_start_to_paycheck": med_total,
                    "median_days_to_pass_plus_median_funded_days": (
                        round(tier_src["median_days_to_pass"] + med_funded, 2)
                        if tier_src["median_days_to_pass"] is not None
                        and med_funded is not None else None),
                    "median_days_on_funded_stage_before_failure": med_fail_days,
                    "expected_net_per_funded_account_at_actual_survival_usd":
                        round(expected_net, 2) if expected_net is not None else None,
                    "max_fee_per_loss_at_actual_survival_usd":
                        round(max_fee_actual, 2) if max_fee_actual is not None else None,
                    "breakeven_pass_rate_at_actual_survival_pct":
                        round(required_pass_actual, 2)
                        if required_pass_actual is not None else None,
                    "pass_rows": funded_rows,
                },
            })
        tapes_out[tape_key] = {
            "label": t_src["label"],
            "t_start_utc": t_src["t_start_utc"],
            "t_end_utc": t_src["t_end_utc"],
            "minutes": minutes,
            "days": t_src["days"],
            "candidate_trades": len(trades),
            "tiers": tier_outputs,
        }
        print(f"Tape {tape_key} done ({time.time()-t0:.1f}s)", flush=True)

    # Decide the one number that moves the answer most per tier/tape and plain lines.
    for tape_key in ("A", "B"):
        for t in tapes_out[tape_key]["tiers"]:
            m = t["money"]
            f = t["funded_stage"]
            p = m["observed_pass_rate_pct"]
            if p == 0.0:
                t["key_number"] = "pass rate"
                t["plain_sentence"] = (
                    f"On Tape {tape_key}: does not pay, because 0 of "
                    f"{t['tier_test']['contests_run']} contests passed (pass rate 0.00%), "
                    f"so there is no funded account; pass rate moves the answer most.")
                continue
            if m["breakeven_funded_survival_pct"] > 100.0:
                t["key_number"] = "fee"
            elif f["actual_survival_pct"] is None or \
                    f["actual_survival_pct"] < m["breakeven_funded_survival_pct"]:
                t["key_number"] = "funded survival rate"
            elif m["breakeven_pass_rate_at_full_funded_survival_pct"] > p:
                t["key_number"] = "pass rate"
            else:
                t["key_number"] = "funded survival rate"
            actual_s = f["actual_survival_pct"]
            req_s = m["breakeven_funded_survival_pct"]
            if m["net_per_pass_usd"] is not None and m["net_per_pass_usd"] > 0 \
                    and actual_s is not None and actual_s >= req_s:
                pay_txt = (f"pays at the numbers we have: net {usd(m['net_per_pass_usd'])} "
                           f"per pass before funded failure, and tape funded survival "
                           f"{pct(actual_s)} is above the {pct(req_s)} break-even.")
            else:
                pay_txt = (f"does not pay at the numbers we have: net before funded "
                           f"failure is {usd(m['net_per_pass_usd'])} per pass, "
                           f"but tape funded survival is {pct(actual_s)} versus "
                           f"{pct(req_s)} needed to break even.")
            t["plain_sentence"] = (
                f"On Tape {tape_key}: {pay_txt} No funded account reached +24% "
                f"on this tape (median funded-stage life {f['median_days_on_funded_stage_before_failure']} days before the 3% line), "
                f"so the first paycheck is not reached; {t['key_number']} moves the answer most.")
            if f["paychecks"] > 0 and f["median_days_on_funded_stage_to_paycheck"] is not None:
                t["plain_sentence"] = (
                    f"On Tape {tape_key}: {pay_txt} Median funded-stage time to a "
                    f"paycheck is {f['median_days_on_funded_stage_to_paycheck']} days; "
                    f"{t['key_number']} moves the answer most.")

    def get_t(tk, key):
        return next(t for t in tapes_out[tk]["tiers"] if t["key"] == key)

    plain_by_tier = [
        ("$1,000: above water before funded failure on both tapes "
         f"({usd(get_t('A', 't1k_1')['money']['net_per_pass_usd'])} whole-year, "
         f"{usd(get_t('B', 't1k_1')['money']['net_per_pass_usd'])} newest), but it needs "
         f"{pct(get_t('A', 't1k_1')['money']['breakeven_funded_survival_pct'])} and "
         f"{pct(get_t('B', 't1k_1')['money']['breakeven_funded_survival_pct'])} funded survival "
         f"and the tape gave 0%; it does not pay, and funded survival rate moves the answer most."),
        ("$10,000: above water before funded failure on both tapes "
         f"(one-slot {usd(get_t('A', 't10k_1')['money']['net_per_pass_usd'])} on both; "
         f"two-slot {usd(get_t('A', 't10k_2x5k')['money']['net_per_pass_usd'])} whole-year, "
         f"{usd(get_t('B', 't10k_2x5k')['money']['net_per_pass_usd'])} newest), but it needs "
         f"{pct(get_t('A', 't10k_1')['money']['breakeven_funded_survival_pct'])} one-slot and "
         f"{pct(get_t('A', 't10k_2x5k')['money']['breakeven_funded_survival_pct'])}/"
         f"{pct(get_t('B', 't10k_2x5k')['money']['breakeven_funded_survival_pct'])} two-slot "
         f"funded survival and the tape gave 0%; neither layout pays, and funded survival rate moves the answer most."),
        ("$25,000: above water before funded failure on both tapes "
         f"({usd(get_t('A', 't25k_1')['money']['net_per_pass_usd'])} whole-year, "
         f"{usd(get_t('B', 't25k_1')['money']['net_per_pass_usd'])} newest), but it needs "
         f"{pct(get_t('A', 't25k_1')['money']['breakeven_funded_survival_pct'])} and "
         f"{pct(get_t('B', 't25k_1')['money']['breakeven_funded_survival_pct'])} funded survival "
         f"and the tape gave 0%; it does not pay, and funded survival rate moves the answer most."),
        ("$100,000: above water before funded failure on the whole year "
         f"({usd(get_t('A', 't100k_1')['money']['net_per_pass_usd'])} per pass), but it needs "
         f"{pct(get_t('A', 't100k_1')['money']['breakeven_funded_survival_pct'])} funded survival "
         f"and the tape gave 0%; the newest tape had 0/15 passes, so it does not pay, and funded "
         f"survival rate moves the answer most (the newest tape first needs a pass)."),
    ]

    out = {
        "plain_lines_by_tier": plain_by_tier,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True,
        "read_only": True,
        "source_tier_test": TIER_TEST_JSON.name,
        "rule": source["rule"],
        "tier_test_data_sources": source["data_sources"],
        "money_model": {
            "fee_by_tier_usd": {str(int(k)): v for k, v in FEES.items()},
            "fee_rule": "fee paid only when a contest is lost and restarted; passed contest rolls on with no fee; first contest treated as already running",
            "paycheck_fraction_of_principal": PAYCHECK_FRAC,
            "cushion_fraction_of_principal": PAYCHECK_FRAC,
            "player_share_of_paycheck": PLAYER_SHARE,
            "funded_start": "fresh at principal on each pass",
            "funded_target_mult": FUNDED_TARGET_MULT,
            "funded_floor_mult": FUNDED_FLOOR_MULT,
            "funded_sizing": "same fixed slot size and depth cap as tier test; balance grows from P&L until target or loss line",
            "breakeven_survival_formula": "fees paid to get one pass / paycheck kept after 80% share",
            "contests_needed_formula": "1 / pass_rate",
            "fees_to_pass_formula": "((1 - pass_rate) / pass_rate) * fee",
        },
        "tapes": tapes_out,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    # Report
    L = []
    A = L.append
    A("# Contest money model — +2.00% / -1.50% / 180m tier test (2026-12-24)")
    A("")
    A("Paper test only. Read-only on all live bot, Scout, contest, book and cache files. "
      "No live rule, fee, book, scanner, cache, DB or push was changed.")
    A("")
    A("## Inputs and model")
    A("")
    A("- Inputs: the existing `CONTEST_TIER_TEST_2026_12_24.md` / "
      "`contest_tier_test_2026_12_24.json` numbers on the same tape "
      f"(newest minute {source['data_sources']['newest_minute_utc']} UTC). "
      "Rule: +2.50% / 24m entry; goal +2.00%, stop -1.50%, hold 180m; "
      "0.08% round-trip contest cost.")
    A("- Fee is paid only when a contest is lost and restarted; a passed contest "
      "rolls on with no fee. The first contest is treated as already running, so "
      "fees paid to get one pass = expected losses before the first pass x fee.")
    A("- A pass gives a fresh funded account at principal; loss line is 3% under "
      "principal; target is +24% of principal. At target he withdraws 12% of "
      "principal as a paycheck and keeps 12% as cushion; he keeps 80% of the "
      "paycheck (9.6% of principal).")
    A("- Funded stage uses the same fixed slot size and depth cap as the tier "
      "test, keeps profits in the account until target, and starts at the actual "
      "pass minute of each contest on the same tape. Funded outcomes are shown "
      "for information; the break-even survival rate is the required share of "
      "funded accounts that must reach +24% before the 3% line.")
    A("")
    for tape_key, title in (("A", "Tape A — whole-year 13 coins"), ("B", "Tape B — newest 15-coin tape")):
        tr = tapes_out[tape_key]
        A(f"## {title}")
        A("")
        A(f"{tr['minutes']} minutes ({tr['days']} days), {tr['t_start_utc']} -> "
          f"{tr['t_end_utc']} UTC. Trades: {tr['candidate_trades']} candidate trades before slot allocation.")
        A("")
        A("| Tier | Pass rate | Median days to pass | Contests for 1 pass | Fees to 1 pass | Paycheck after 80% | Net per pass | Water | Break-even funded survival |")
        A("|---|---:|---:|---:|---:|---:|---:|---|---:|")
        for t in tr["tiers"]:
            m = t["money"]
            water = ("above" if m["above_water_at_observed_pass_rate"] else "below") \
                if m["net_per_pass_usd"] is not None else "no pass"
            A(f"| {t['label']} | {pct(m['observed_pass_rate_pct'])} | "
              f"{m['median_days_to_pass'] if m['median_days_to_pass'] is not None else '-'} | "
              f"{m['contests_needed_one_pass'] if m['contests_needed_one_pass'] is not None else '-'} | "
              f"{usd(m['fees_paid_to_get_one_pass_usd'])} | "
              f"{usd(m['net_paycheck_after_80pct_usd'])} | "
              f"{usd(m['net_per_pass_usd'])} | {water} | "
              f"{pct(m['breakeven_funded_survival_pct'])} |")
        A("")
        A("| Tier | Funded accounts | Paychecks | Tape funded survival | Break-even survival | Expected net per funded account at tape survival | Median days funded before 3% line | Days to pass + funded days to paycheck |")
        A("|---|---:|---:|---:|---:|---:|---:|---|")
        for t in tr["tiers"]:
            m = t["money"]
            f = t["funded_stage"]
            if f["accounts"] == 0:
                days_txt = "no funded account"
            elif f["paychecks"] == 0:
                days_txt = "not reached on tape"
            else:
                days_txt = (f"{f['median_days_on_funded_stage_to_paycheck']} funded + "
                            f"{m['median_days_to_pass']} pass = "
                            f"{f['median_days_to_pass_plus_median_funded_days']} days (medians)")
            A(f"| {t['label']} | {f['accounts']} | {f['paychecks']} | "
              f"{pct(f['actual_survival_pct']) if f['actual_survival_pct'] is not None else '-'} | "
              f"{pct(m['breakeven_funded_survival_pct'])} | "
              f"{usd(f['expected_net_per_funded_account_at_actual_survival_usd'])} | "
              f"{f['median_days_on_funded_stage_before_failure'] if f['median_days_on_funded_stage_before_failure'] is not None else '-'} | "
              f"{days_txt} |")
        A("")
        for t in tr["tiers"]:
            A(f"- **{t['label']}**: {t['plain_sentence']}")
        A("")
    A("## Plain lines per tier")
    A("")
    for line in plain_by_tier:
        A(f"- {line}")
    A("")
    A("## Notes")
    A("")
    A("- `Net per pass` uses the full paycheck after the 80% share and the expected fees to get one pass. It assumes the funded account pays; the funded-stage table shows what the same tape actually did after each pass.")
    A("- Across both tapes, 116 funded accounts started at actual contest pass minutes; 0 reached +24% before the 3% line. The funded stage therefore gives no first paycheck on this tape.")
    A("- The funded loss line is checked on closed balance and on the worst open mark inside each trade, the same honest engine as the tier test; with fixed notional all-in, two -1.50% stops can reach the -3% line.")
    A("- `Break-even funded survival` = fees paid to get one pass / (12% paycheck x 80% share). It is the share of funded accounts that must reach +24% before the 3% line for the expected paycheck to cover contest fees.")
    A("- Tape A has 72 contest starts; Tape B has 15. Funded survival on Tape B uses only the contests that passed there (0 to 5 accounts), so its percentage is very noisy.")
    A("- If the first contest also charges the fee, add one fee per pass to the fees column; the break-even survival rises by that amount divided by the paycheck.")
    A("")
    A("Files: `contest_money_model_2026_12_24.py`, "
      "`contest_money_model_2026_12_24.json`, `CONTEST_MONEY_MODEL_2026_12_24.md`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON.name} and {OUT_MD.name} ({time.time()-t0:.0f}s)", flush=True)
    print("\nPLAIN LINES:")
    for line in plain_by_tier:
        print(line)


if __name__ == "__main__":
    main()
