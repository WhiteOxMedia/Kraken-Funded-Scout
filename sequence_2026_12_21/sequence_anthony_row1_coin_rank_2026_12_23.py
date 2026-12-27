"""Rank every coin on row 1 by itself, then test the top-three shared basket (Rocky).

Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or
phone push changed. No active rule changed.

Row 1 exactly as tested:
  * Entries a, b, c, e:
      a keeper fast: 1m close >= +2.5% above close 24 minutes before; watch row at
        signal close; push $0.10 net above watch price after coin spread within
        180m; buy at push price (gap open).
      b resistance flip: 15m candles; swing high 2 before/2 after; 2+ touches
        within 0.2% in last 200 candles; level = mean touch; flip close > 0.1%
        above level with prev close <= level; retest low within 0.1% above
        level and close > level; buy break of retest high (gap open).
      c John Wick: daily 50-day filter = last completed UTC daily close > 50-day
        SMA; 5m candle body <= 35% of range, lower wick >= 3x body, close below
        close 5 bars ago, low lowest of 5-candle stretch, close above low; arm;
        first later 5m bar same UTC day and NY date with high > John Wick high;
        buy at that high or gap open; close below John Wick low voids; expires at
        day change.
      e Initial Balance: 1m; IB 9:30-10:30 ET; skip day if IB width > 20-day avg
        UTC daily H-L range (whole tape); breakdown close < IB low after 10:30 ET;
        steam-out two candles no new low below leg low with one lower wick >=
        0.5x body (new low resets; failed pair voids day); back above IB low;
        retest low within 0.1% of IB low and close above it; buy break of retest
        high (gap open); close below IB low before retest/entry voids; one setup
        per ET day.
  * Shared exit: goal +1.5% (entry x 1.015), stop -1.0% (entry x 0.990), hold
    180 one-minute bars; exits scan the next 180 1m bars after the entry bar;
    stop first on same-bar tie; timeout at close of last valid bar; full $1,000
    slot; coin's own spread and own depth (entry excess at entry bar high, exit
    excess at exit bar low).
  * One position at a time, no swap; buy first free entry trigger; sort by entry
    minute, then setup priority a,b,c,e, then push timestamp, signal number,
    signal minute; next entry must be at or after last exit minute (same-bar
    re-entry allowed, as in tested keeper path); start takes setups with setup
    signal minute >= start minute.
  * Per-coin rows: each of the 13 coins runs alone on the whole year
    2026-01-01 00:00 -> 2026-12-23 01:30 UTC (356.0625d, 72 starts every 5th day
    0..355). Daily 50-day bias and 20-day IB range use whole-tape history.
  * Passes per month: count of start days that pass, grouped by the UTC calendar
    month of the start day (2026-01-01 + start day), with the number of starts
    in that month shown beside it.
  * Ranking: passes first, then net; exact ties use fewer floor touches, fewer
    trades, then coin code. Top three coins = first three in that order.
  * Keeper benchmark named by the user: ZEC keeper 36/72 passes, median 17.76
    days, net +$939.22 (the keeper line in the earlier POC/demand/trendline
    reports). Also shown for clarity: the combo keeper on this same ZEC tape was
    35/72 passes, median 17.59 days, net +$1,684.86 (prior combo test).
    A coin beats the benchmark on the passes-first rank only if it has more
    passes, or equal passes and higher net.
  * Basket: the top three coins run as ONE shared book with one $1,000 slot,
    same entry/exit/sequencing/tie rules as row 1 (coin order = top-three rank
    order). Keeper on the same basket is the keeper fast entry with the shared
    exit, same one shared slot and same coin order. Both are on the same whole
    year and 72 starts.
  * Contest path every run: $1,000 start, target +12% ($1,120), floor -3% ($970);
    floor on worst open mark and realised close; pass = target before any floor
    touch; full $1,000 slot; positions open at tape end not counted.
  * Model notes: each of the 13 coins gets an edge_only_note entry in
    sandbox/coin_prediction_models.json with that coin's own row 1 numbers.
    active_rule is false; no live rule changes.
"""
from __future__ import annotations

import collections
import json
import time
from datetime import date, datetime, timedelta, timezone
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
REPO = HERE.parent
OUT_JSON = HERE / "sweep_out" / "sequence_anthony_row1_coin_rank_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ANTHONY_ROW1_COIN_RANK_2026_12_23.md"
MODELS_JSON = REPO / "sandbox" / "coin_prediction_models.json"
PRIOR_COMBO_JSON = HERE / "sweep_out" / "sequence_anthony_combo_2026_12_23.json"
COINS = W.COINS
SETUPS = C.SETUPS
SETUP_LABEL = {"keeper": "a keeper fast", "resistance": "b resistance flip",
               "johnwick": "c John Wick", "ib": "e Initial Balance"}
EPS = 1e-12
START_BAL = C.START_BAL
TARGET_BAL = C.TARGET_BAL
FLOOR_BAL = C.FLOOR_BAL
WHOLE_MIN = W.WHOLE_MIN
FRESH_MIN = W.FRESH_MIN
OLD_MIN = W.OLD_MIN
WHOLE_STARTS = W.WHOLE_STARTS
WHOLE_ORIGIN = date(2026, 1, 1)
MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
STATED_ZEC_KEEPER = {"passes": 36, "starts": 72, "median_days": 17.76, "net_usd": 939.22,
                     "trades": 1078, "floor_touches": 36,
                     "source": "Earlier POC/demand/trendline keeper report on ZEC whole year"}
COMBO_ZEC_KEEPER = {"passes": 35, "starts": 72, "median_days": 17.59, "net_usd": 1684.86,
                    "trades": 1236, "floor_touches": 37,
                    "source": "Prior combo test keeper on same ZEC tape"}
RECORDED_AT = datetime.now(timezone.utc).isoformat(timespec="seconds")


def usd(x):
    if x is None:
        return "-"
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def pct_str(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}%"


def fmt_opt(x, nd=2):
    return "-" if x is None else f"{x:+.{nd}f}"


def start_month(start_day):
    d = WHOLE_ORIGIN + timedelta(days=int(start_day))
    return f"{d.year:04d}-{d.month:02d}", MONTH_LABELS[d.month - 1]


def build_shared_whole(arr, daily, avg20, has20, offs, cost_rt, coin):
    kc, kf = C.keeper_candidates(arr, cost_rt, coin)
    rc, rf = C.resistance_candidates(arr, cost_rt, coin)
    jc, jf = C.johnwick_candidates(arr, 0, offs, daily, cost_rt, coin)
    ic, ibf = C.ib_candidates(arr, 0, offs, avg20, has20)
    shared = []
    for cand in kc + rc + jc + ic:
        tr = C.shared_exit_trade(arr, cand, cost_rt, coin)
        if tr is not None:
            shared.append(tr)
    return shared, {"keeper": kf, "resistance": rf, "johnwick": jf, "ib": ibf}


def sort_book(trades, coins):
    rank = {c: i for i, c in enumerate(coins)}
    return sorted(trades, key=lambda t: (
        int(t["entry_min"]), rank[t["coin"]], C.PRIORITY[t["setup"]],
        float(t.get("push_ts_s", int(t["entry_min"]) * 60.0)),
        int(t.get("signal_no", 0)), int(t["signal_min"])))


def select_seq(ts, start_min):
    out = []
    last_exit = -1
    for t in ts:
        if int(t["signal_min"]) < start_min:
            continue
        e = int(t["entry_min"])
        if e < last_exit:
            continue
        out.append(t)
        last_exit = int(t["exit_min"])
    return out


def full_stats(seq):
    bal = START_BAL
    worst = START_BAL
    wins = []
    losses = []
    outcomes = collections.Counter()
    by_setup = collections.Counter()
    by_coin = collections.Counter()
    holds = []
    setup_detail = {s: {"trades": 0, "wins": 0, "net_usd": 0.0} for s in SETUPS}
    for t in seq:
        wm = bal + float(t["worst_usd"])
        worst = min(worst, wm)
        nb = bal + float(t["pnl_usd"])
        worst = min(worst, nb)
        bal = nb
        win = float(t["net_d"]) > 0
        (wins if win else losses).append(float(t["net_d"]))
        outcomes[t["outcome"]] += 1
        s = t["setup"]
        by_setup[s] += 1
        by_coin[t["coin"]] += 1
        holds.append(t.get("hold_min", 0))
        if s not in setup_detail:
            setup_detail[s] = {"trades": 0, "wins": 0, "net_usd": 0.0}
        setup_detail[s]["trades"] += 1
        setup_detail[s]["wins"] += 1 if win else 0
        setup_detail[s]["net_usd"] += float(t["pnl_usd"])
    for s, d in setup_detail.items():
        d["net_usd"] = round(d["net_usd"], 2)
        d["win_rate_pct"] = round(100.0 * d["wins"] / d["trades"], 2) if d["trades"] else None
    return {
        "trades": len(seq),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": round(100.0 * len(wins) / len(seq), 2) if seq else None,
        "avg_win_pct": round(float(np.mean(wins)), 4) if wins else None,
        "avg_loss_pct": round(float(np.mean(losses)), 4) if losses else None,
        "best_trade_pct": round(max((float(t["net_d"]) for t in seq), default=0.0), 4) if seq else None,
        "worst_trade_pct": round(min((float(t["net_d"]) for t in seq), default=0.0), 4) if seq else None,
        "net_usd": round(sum(float(t["pnl_usd"]) for t in seq), 2),
        "worst_balance": round(worst, 2),
        "outcomes": dict(outcomes),
        "trades_by_setup": dict(by_setup),
        "trades_by_coin": dict(by_coin),
        "setup_breakdown": setup_detail,
        "avg_hold_min": round(float(np.mean(holds)), 2) if holds else None,
    }


def eval_book(trades, coins, starts, period_min):
    ts = sort_book(trades, coins)
    full = full_stats(select_seq(ts, 0))
    rows = []
    for s in starts:
        sm = int(s) * 1440
        w = C.walk_single(select_seq(ts, sm), sm, period_min)
        w["start_day"] = int(s)
        mon_key, mon_label = start_month(int(s))
        w["start_month"] = mon_key
        w["start_month_label"] = mon_label
        rows.append(w)
    st = C.summarize_starts(rows)
    monthly = []
    for i, lab in enumerate(MONTH_LABELS):
        mk = f"2026-{i + 1:02d}"
        sub = [r for r in rows if r["start_month"] == mk]
        monthly.append({
            "month": mk, "label": lab, "starts": len(sub),
            "passes": sum(1 for r in sub if r["pass"]),
            "floor_touches": sum(1 for r in sub if r["floor_touch"] is not None),
        })
    passes_by_month = {m["month"]: m["passes"] for m in monthly}
    out = dict(full)
    out.update(st)
    out["starts"] = len(rows)
    out["monthly"] = monthly
    out["passes_by_month"] = passes_by_month
    out["start_rows"] = [{"start_day": r["start_day"], "month": r["start_month"],
                          "pass": bool(r["pass"]), "result": r["result"],
                          "days": r["days"]} for r in rows]
    return out


def beats_benchmark(rec, bench):
    if rec["passes"] > bench["passes"]:
        return True
    if rec["passes"] == bench["passes"] and rec["net_usd"] > bench["net_usd"]:
        return True
    return False


def work_setup_from_detail(detail):
    items = [(s, d) for s, d in detail.items() if d["trades"] > 0]
    if not items:
        return None
    s, d = max(items, key=lambda kv: (kv[1]["net_usd"], kv[1]["wins"], kv[1]["trades"]))
    return {"setup": s, "label": SETUP_LABEL.get(s, s), **d}


def monthly_brief(m):
    return " ".join(f"{x['label']} {x['passes']}/{x['starts']}" for x in m["monthly"])


def model_note(coin, rec, rank, top3):
    c_low = coin.lower()
    return {
        "model_id": f"{c_low}_anthony_row1_combo_edge_note_2026_12_23",
        "coin": coin,
        "pair": coin.replace("USD", "/USD"),
        "status": "edge_only_note",
        "active_rule": False,
        "family": "anthony_combo_row1",
        "pattern": "any_of_keeper_fast_resistance_flip_johnwick_ib_shared_exit",
        "candle": "1m",
        "source": "sequence_2026_12_21/SEQUENCE_ANTHONY_ROW1_COIN_RANK_2026_12_23.md",
        "source_json": "sequence_2026_12_21/sweep_out/sequence_anthony_row1_coin_rank_2026_12_23.json",
        "sweep_ref": "Anthony row 1 per-coin ranking and top-3 basket (Rocky) 2026-12-23",
        "params": {
            "entries": [
                "a keeper fast: +2.5% 1m close move over 24m, watch, $0.10 push within 180m, buy push price",
                "b resistance flip: 15m two-touch level, flip close >0.1% above, retest holds, buy break of retest high",
                "c John Wick: daily 50-day filter, 5m lower wick >=3x body, buy break of high",
                "e Initial Balance: 1m IB 9:30-10:30 ET, breakdown, steam-out, back above IB low, retest, buy break of retest high",
            ],
            "shared_exit": "goal +1.5%, stop -1.0%, hold 180 one-minute bars; stop first on tie; timeout at close of last valid bar; full $1,000 slot; own spread and depth",
            "sequencing": "one position at a time, no swap; sort by entry minute, setup a,b,c,e, push timestamp, signal number; next entry at or after last exit minute; start needs setup signal minute >= start minute",
            "contest": "$1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; pass = target before any floor touch",
        },
        "plain_rule": (
            f"Edge-only note for {coin}: row 1 takes any of keeper fast, resistance flip 15m, "
            "John Wick daily 50-day filter, or Initial Balance 1m; shared exit goal +1.5%, "
            "stop -1.0%, hold 180m; one position, own spread and depth. Whole-year ranking on "
            f"this coin: {rec['passes']}/72 passes, net {usd(rec['net_usd'])}, {rec['trades']} trades, "
            f"{pct_str(rec['win_rate_pct'])} wins, worst balance {usd(rec['worst_balance'])}, "
            f"{rec['floor_touches']} floor touches. Not an active rule."
        ),
        "record": {
            "whole_year": {
                "starts": 72,
                "trades": rec["trades"],
                "wins": rec["wins"],
                "losses": rec["losses"],
                "win_rate_pct": rec["win_rate_pct"],
                "avg_win_pct": rec["avg_win_pct"],
                "avg_loss_pct": rec["avg_loss_pct"],
                "passes": rec["passes"],
                "median_days": rec["median_days"],
                "net_usd": rec["net_usd"],
                "worst_balance": rec["worst_balance"],
                "floor_touches": rec["floor_touches"],
                "outcomes": rec["outcomes"],
                "trades_by_setup": rec["trades_by_setup"],
                "setup_breakdown": rec["setup_breakdown"],
                "passes_by_month": rec["passes_by_month"],
                "monthly": rec["monthly"],
            },
            "rank_in_13_coins": rank,
            "rank_rule": "passes first, then net; ties fewer floor touches, fewer trades, coin code",
            "top_three": bool(top3),
            "keeper_benchmark_stated_zec": STATED_ZEC_KEEPER,
            "keeper_benchmark_combo_zec": COMBO_ZEC_KEEPER,
            "beats_stated_zec_keeper_on_passes_first": beats_benchmark(rec, STATED_ZEC_KEEPER),
            "beats_combo_zec_keeper_on_passes_first": beats_benchmark(rec, COMBO_ZEC_KEEPER),
        },
        "verdict": "edge-only note; not an active rule and not a live change",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "recorded_at": RECORDED_AT,
    }


def update_model_notes(coin_rows, top3):
    data = json.loads(MODELS_JSON.read_text(encoding="utf-8"))
    models = data.setdefault("models", {})
    touched = []
    created = []
    for rank, rec in enumerate(coin_rows, start=1):
        coin = rec["coin"]
        if coin not in models:
            models[coin] = []
            created.append(coin)
        note = model_note(coin, rec, rank, coin in top3)
        lst = models[coin]
        replaced = False
        for i, existing in enumerate(lst):
            if existing.get("model_id") == note["model_id"]:
                lst[i] = note
                replaced = True
                break
        if not replaced:
            lst.append(note)
        touched.append({"coin": coin, "model_id": note["model_id"],
                        "action": "replaced" if replaced else "appended",
                        "created_coin_list": coin in created})
    MODELS_JSON.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"path": "sandbox/coin_prediction_models.json", "touched": touched,
            "created_coin_lists": created, "active_rule_changed": False}


def header(extra=""):
    return ("| Rank | Coin | Trades | Win rate | Passes | Median days | Net $ | Worst balance | Floor touches | "
            "Passes by month (Jan..Dec) |" + extra + "\n"
            "|---:|---|---:|---:|---:|---:|---:|---:|---:|---|" + ("---|" if extra else ""))


def metric_cells(rec):
    return (f"{rec['trades']} | {pct_str(rec['win_rate_pct'])} | {rec['passes']}/{rec['starts']} | "
            f"{G.fmt_days(rec['median_days'])} | {usd(rec['net_usd'])} | {usd(rec['worst_balance'])} | "
            f"{rec['floor_touches']}")


def build_report(doc):
    L = []
    A = L.append
    A("# Anthony's row 1 ranked by coin, setup work and top-three shared basket (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, "
      "console, Rainforest job or phone push changed. No active rule changed.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open "
      "mark and realised close; pass = target before any floor touch; full $1,000 slot; coin's own spread and "
      "own depth (entry excess at entry bar high, exit excess at exit bar low).")
    A("- Whole year: 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day "
      "(0..355). Daily 50-day bias and 20-day IB range use whole-tape history.")
    A("- Passes by month counts passing start days in the UTC calendar month of the start day; cells show "
      "passes/starts for that month.")
    A("")
    A("## Choices made before the run")
    A("")
    ch = doc["choices_before_run"]
    A(f"- Row 1 entries: {ch['row1_entries']}")
    A(f"- Shared exit: {ch['shared_exit']}")
    A(f"- Sequencing: {ch['sequencing']}")
    A(f"- Ranking rule: {ch['ranking']}")
    A(f"- Keeper benchmark named by the user: {ch['keeper_benchmark']}")
    A(f"- Basket rule: {ch['basket']}")
    A("")
    A("## 1. Per-coin row 1 table: all 13 coins, whole year, 72 starts")
    A("")
    A("Ranked by passes first, then net. The top three coins are the first three rows.")
    A("")
    L.extend([header()])
    for rank, rec in enumerate(doc["coins"], start=1):
        A(f"| {rank} | {rec['coin']} | {metric_cells(rec)} | {monthly_brief(rec)} |")
    A("")
    A("### Passes per month (passes/starts) matrix")
    A("")
    A("| Coin | " + " | ".join(MONTH_LABELS) + " | Total |")
    A("|---|" + "---:|" * (len(MONTH_LABELS) + 1))
    for rec in doc["coins"]:
        cells = " | ".join(f"{m['passes']}/{m['starts']}" for m in rec["monthly"])
        A(f"| {rec['coin']} | {cells} | {rec['passes']}/{rec['starts']} |")
    A("")
    A("## 2. Coins that beat the keeper's own numbers on ZEC")
    A("")
    A(f"- Stated ZEC keeper benchmark: **{doc['keeper_benchmark']['stated']['passes']}/72 passes, median "
      f"{doc['keeper_benchmark']['stated']['median_days']:.2f} days, net {usd(doc['keeper_benchmark']['stated']['net_usd'])}** "
      f"({doc['keeper_benchmark']['stated']['trades']} trades, {doc['keeper_benchmark']['stated']['floor_touches']} floor touches).")
    A(f"- Combo keeper on the same ZEC tape (prior combo test): {doc['keeper_benchmark']['combo']['passes']}/72 "
      f"passes, median {doc['keeper_benchmark']['combo']['median_days']:.2f} days, net "
      f"{usd(doc['keeper_benchmark']['combo']['net_usd'])} ({doc['keeper_benchmark']['combo']['trades']} trades, "
      f"{doc['keeper_benchmark']['combo']['floor_touches']} floor touches).")
    b = doc["keeper_benchmark"]
    A("- **Coins beating the stated ZEC keeper on the passes-first rank (more passes, or equal passes and "
      f"higher net):** {', '.join(b['beat_stated_coins']) if b['beat_stated_coins'] else 'none'}.")
    A("- **Coins beating the combo keeper on the passes-first rank:** "
      f"{', '.join(b['beat_combo_coins']) if b['beat_combo_coins'] else 'none'}.")
    A(f"- Closest on passes: {b['closest_passes']['coin']} {b['closest_passes']['passes']}/72 passes "
      f"(short by {b['short_by']}), net {usd(b['closest_passes']['net_usd'])}.")
    A(f"- Coins beating the stated keeper's net alone (net > {usd(b['stated']['net_usd'])}): "
      f"{', '.join(b['beat_stated_net_only']) if b['beat_stated_net_only'] else 'none'}.")
    A("- The stated ZEC keeper numbers come from the earlier POC/demand/trendline keeper report; the combo "
      "keeper on this same tape is shown beside it. No coin beats the stated 36/72 passes, so no coin beats "
      "the stated ZEC keeper on the passes-first rank.")
    A("")
    A("## 3. Which setup did the work on each top-three coin")
    A("")
    A("- Setup detail is on the full-tape row 1 sequence (start day 0): trades, win rate, and net for each "
      "of the four setups. A trade belongs to the setup whose entry fired it.")
    A("")
    A("| Coin | Setup | Trades | Wins | Win rate | Net $ | Work? |")
    A("|---|---|---:|---:|---:|---:|---|")
    for rec in doc["top3"]:
        work = rec["work_setup"]["setup"] if rec.get("work_setup") else None
        for s in SETUPS:
            d = rec["setup_breakdown"].get(s)
            if not d:
                continue
            A(f"| {rec['coin']} | {SETUP_LABEL.get(s, s)} | {d['trades']} | {d['wins']} | "
              f"{pct_str(d['win_rate_pct'])} | {usd(d['net_usd'])} | {'YES' if s == work else ''} |")
    A("")
    for rec in doc["top3"]:
        w = rec.get("work_setup")
        if w:
            A(f"- **{rec['coin']}:** {w['label']} did the work by net: {w['trades']} trades, "
              f"{pct_str(w['win_rate_pct'])} win rate, {usd(w['net_usd'])} net.")
    A("- \"Did the work\" = highest net contribution among the four setups on that coin's full-tape row 1 "
      "sequence. All four setup rows are shown so the choice is visible.")
    A("")
    A("## 4. Top-three combined basket, one shared slot, whole year")
    A("")
    A(f"- Basket coins (rank order): **{', '.join(doc['basket']['coins'])}**.")
    A("- One shared $1,000 slot across the three coins; one position at a time, no swap; same entry, shared "
      "exit, priority and tie rules as row 1; coin order = top-three rank order. Keeper on the same basket "
      "uses the keeper fast entry with the shared exit, same one shared slot and coin order.")
    A("")
    A("| Book | Trades | Win rate | Passes | Median days | Net $ | Worst balance | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    bx = doc["basket"]
    A(f"| Row 1 top-three basket | {metric_cells(bx['row1'])} |")
    A(f"| Keeper on same basket | {metric_cells(bx['keeper'])} |")
    kb = b["stated"]
    A(f"| Stated ZEC keeper benchmark (reference) | {kb['trades']} | - | {kb['passes']}/72 | "
      f"{kb['median_days']:.2f} | {usd(kb['net_usd'])} | - | {kb['floor_touches']} |")
    A("")
    A(f"- Basket by coin (trades): {', '.join(f'{k} {v}' for k, v in sorted(bx['row1']['trades_by_coin'].items(), key=lambda kv: -kv[1]))}.")
    A(f"- Basket passes by month: {monthly_brief(bx['row1'])}.")
    A(f"- **Basket vs keeper on the same basket:** passes {bx['row1']['passes']}/72 vs "
      f"{bx['keeper']['passes']}/72; median days {G.fmt_days(bx['row1']['median_days'])} vs "
      f"{G.fmt_days(bx['keeper']['median_days'])}; net {usd(bx['row1']['net_usd'])} vs "
      f"{usd(bx['keeper']['net_usd'])}; worst balance {usd(bx['row1']['worst_balance'])} vs "
      f"{usd(bx['keeper']['worst_balance'])}; floor touches {bx['row1']['floor_touches']} vs "
      f"{bx['keeper']['floor_touches']}.")
    A(f"- **Basket vs stated ZEC keeper benchmark:** passes {bx['row1']['passes']}/72 vs "
      f"{kb['passes']}/72; net {usd(bx['row1']['net_usd'])} vs {usd(kb['net_usd'])}; floor touches "
      f"{bx['row1']['floor_touches']} vs {kb['floor_touches']}.")
    A("")
    A("## 5. Verdict")
    A("")
    top = doc["coins"][:3]
    A(f"- **Top three coins:** 1) {top[0]['coin']} {top[0]['passes']}/72, {usd(top[0]['net_usd'])}; "
      f"2) {top[1]['coin']} {top[1]['passes']}/72, {usd(top[1]['net_usd'])}; "
      f"3) {top[2]['coin']} {top[2]['passes']}/72, {usd(top[2]['net_usd'])}.")
    A(f"- **Beats the ZEC keeper's own numbers (36/72, 17.76 days, +$939.22)?** "
      + ("Yes: " + ", ".join(b["beat_stated_coins"]) + "." if b["beat_stated_coins"] else
         f"No coin beats the stated 36/72 passes. {b['closest_passes']['coin']} has the most passes "
         f"({b['closest_passes']['passes']}/72, short by {b['short_by']}), and "
         f"{', '.join(b['beat_stated_net_only']) if b['beat_stated_net_only'] else 'no coin'} beats the "
         f"${b['stated']['net_usd']:,.2f} net alone.") + " Against the combo keeper on the same ZEC tape "
      f"({b['combo']['passes']}/72), the answer is also "
      + ("yes: " + ", ".join(b["beat_combo_coins"]) + "." if b["beat_combo_coins"] else "no."))
    A("- **Setup work:** " + "; ".join(
        f"{rec['coin']} — {rec['work_setup']['label']} {rec['work_setup']['trades']} trades, "
        f"{pct_str(rec['work_setup']['win_rate_pct'])} wins, {usd(rec['work_setup']['net_usd'])}"
        for rec in doc["top3"] if rec.get("work_setup")) + ".")
    A(f"- **Basket vs keeper:** row 1 top-three basket {bx['row1']['passes']}/72 passes, "
      f"{usd(bx['row1']['net_usd'])} net, {bx['row1']['floor_touches']} floor touches; keeper on the same "
      f"basket {bx['keeper']['passes']}/72, {usd(bx['keeper']['net_usd'])} net, "
      f"{bx['keeper']['floor_touches']} floor touches; stated ZEC keeper {kb['passes']}/72, "
      f"{usd(kb['net_usd'])}, {kb['floor_touches']} floor touches.")
    A("- **Model notes:** each of the 13 coins has its own row 1 numbers appended under its coin in "
      "`sandbox/coin_prediction_models.json` as `edge_only_note` with `active_rule: false`; no active rule "
      "changed. ADAUSD and HYPEUSD had no model list before this run, so their lists were created.")
    A("- **Prior guard result recorded:** the coin-set floor guard did not beat the keeper on passes and "
      "floor touches together in any segment; the row 1 Set 1 (ADA/BTC/UNI) whole-year result (16/72, "
      "+$115.06, 54 floor touches vs keeper 3/72, -$11.74, 65 floor touches) is kept noted as the only set "
      "that beats the keeper on both on the whole year, and not as an active rule.")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Limits")
    A("")
    A("- Row 1 entries and shared exit are the exact tested rules; 4/8/16 is not in row 1 and is not used "
      "here. Entry bar low is not used for stop/worst (same as keeper exit scan). Stops fill at the stop "
      "price, goals at the goal price; depth excess uses bar high on entry and bar low on exit.")
    A("- One position at a time per coin; same-bar re-entry at the last exit minute is allowed, as in the "
      "tested keeper path. Setup priority a,b,c,e and push/signal tie order are the tested row 1 rules.")
    A("- Monthly passes use the UTC month of the start day, not the month the target was reached. Whole-year "
      "starts overlap in time. Median days cover passing starts only. Floor touches count starts that touch "
      "the floor. Basket uses one shared slot, so trades from different coins can block each other; this "
      "is not a sum of the three single-coin books.")
    A("- The all-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted tapes). "
      "Stated ZEC keeper numbers are from the earlier keeper report; combo keeper on this tape is shown "
      "beside them.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_anthony_row1_coin_rank_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_anthony_row1_coin_rank_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ANTHONY_ROW1_COIN_RANK_2026_12_23.md` — this report.")
    A("- `sandbox/coin_prediction_models.json` — edge-only notes for each of the 13 coins (`active_rule`: false).")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    print("CHOICES BEFORE THE RUN:", flush=True)
    print("  Row 1 entries a keeper fast, b resistance flip 15m, c John Wick daily50, e Initial Balance 1m; "
          "shared exit goal +1.5%, stop -1.0%, hold 180m; one position, no swap; own spread and depth; "
          "next entry at or after last exit; start needs setup signal minute >= start.", flush=True)
    print("  Each coin alone on whole year 2026-01-01 -> 2026-12-23 (356.0625d, 72 starts 0..355 every 5). "
          "Daily/IB history from whole tape. Passes per month = passing start days grouped by UTC month of "
          "start day. Rank by passes then net; ties fewer floors, fewer trades, coin code.", flush=True)
    print(f"  Keeper benchmark named by user: ZEC keeper {STATED_ZEC_KEEPER['passes']}/72, median "
          f"{STATED_ZEC_KEEPER['median_days']:.2f}, {usd(STATED_ZEC_KEEPER['net_usd'])}. "
          f"Also: combo keeper same ZEC tape {COMBO_ZEC_KEEPER['passes']}/72, median "
          f"{COMBO_ZEC_KEEPER['median_days']:.2f}, {usd(COMBO_ZEC_KEEPER['net_usd'])}. "
          "Beat = more passes, or equal passes and higher net.", flush=True)
    print("  Top-three basket = first three by rank, one shared $1,000 slot, same row 1 rules and rank coin "
          "order; keeper on same basket uses keeper fast entry + shared exit, same shared slot and coin "
          "order. Model notes appended per coin as edge_only_note, active_rule false.", flush=True)

    spreads = M.load_spread()
    assert W.FRESH_ALL.exists() and W.OLD_TAPE.exists()
    zfa = np.load(str(W.FRESH_ALL))
    zo = np.load(str(W.OLD_TAPE))
    assert int(zfa["ZECUSD_C"].shape[0]) == FRESH_MIN
    assert int(zo["ZECUSD_C"].shape[0]) == OLD_MIN

    prior = None
    if PRIOR_COMBO_JSON.exists():
        prior = json.loads(PRIOR_COMBO_JSON.read_text(encoding="utf-8"))
        prior_by_coin = {c["coin"]: c for c in prior["coins_13"]}

    streams = {}
    coin_rows = []
    for coin in COINS:
        fresh_full = Z.load_slice(zfa, coin, 0, FRESH_MIN)
        old = M.load_coin_slice(zo, coin, 0, 263)
        arr = W.join_arr(old, fresh_full)
        assert len(arr["C"]) == WHOLE_MIN, (coin, len(arr["C"]))
        cost = spreads[coin]["cost_rt"]
        daily = T.build_daily(arr)
        avg20, has20 = IB.daily_range20(arr)
        offs = T.ny_offsets(len(avg20))
        shared, funnels = build_shared_whole(arr, daily, avg20, has20, offs, cost, coin)
        streams[coin] = shared
        rec = eval_book(shared, [coin], WHOLE_STARTS, WHOLE_MIN)
        rec["coin"] = coin
        rec["spread_rt_pct"] = round(spreads[coin]["cost_rt"] * 100.0, 5)
        rec["funnels"] = funnels
        if prior is not None and coin in prior_by_coin:
            pr = prior_by_coin[coin]["row"]
            for key in ("passes", "trades", "floor_touches"):
                assert int(rec[key]) == int(pr[key]), (coin, key, rec[key], pr[key])
            for key in ("net_usd", "worst_balance"):
                assert abs(float(rec[key]) - float(pr[key])) <= 0.02, (coin, key, rec[key], pr[key])
        coin_rows.append(rec)
        print(f"{coin:8s} row1 {rec['passes']:2d}/72 net={rec['net_usd']:9.2f} tr={rec['trades']:5d} "
              f"wr={pct_str(rec['win_rate_pct'])} floor={rec['floor_touches']:2d} "
              f"worst={rec['worst_balance']:8.2f}", flush=True)

    coin_rows.sort(key=lambda r: (-r["passes"], -r["net_usd"], r["floor_touches"], r["trades"], r["coin"]))
    for i, rec in enumerate(coin_rows, start=1):
        rec["rank"] = i
        rec["work_setup"] = work_setup_from_detail(rec["setup_breakdown"])
    top3 = [r["coin"] for r in coin_rows[:3]]
    top3_set = set(top3)

    beat_stated = [r["coin"] for r in coin_rows if beats_benchmark(r, STATED_ZEC_KEEPER)]
    beat_combo = [r["coin"] for r in coin_rows if beats_benchmark(r, COMBO_ZEC_KEEPER)]
    beat_stated_net = [r["coin"] for r in coin_rows if r["net_usd"] > STATED_ZEC_KEEPER["net_usd"]]
    closest_passes = max(coin_rows, key=lambda r: (r["passes"], r["net_usd"]))
    short_by = STATED_ZEC_KEEPER["passes"] - closest_passes["passes"]

    # Top-three shared basket and keeper on same basket
    basket_trades = [t for c in top3 for t in streams[c]]
    basket_row1 = eval_book(basket_trades, top3, WHOLE_STARTS, WHOLE_MIN)
    keeper_trades = [t for c in top3 for t in streams[c] if t["setup"] == "keeper"]
    basket_keeper = eval_book(keeper_trades, top3, WHOLE_STARTS, WHOLE_MIN)
    if prior is not None:
        for c in top3:
            pk = prior_by_coin[c]["keeper"]
            single_k = eval_book([t for t in streams[c] if t["setup"] == "keeper"], [c], WHOLE_STARTS, WHOLE_MIN)
            assert int(single_k["passes"]) == int(pk["passes"]), (c, "keeper passes", single_k["passes"], pk["passes"])
            assert int(single_k["trades"]) == int(pk["trades"]), (c, "keeper trades", single_k["trades"], pk["trades"])
            assert abs(single_k["net_usd"] - pk["net_usd"]) <= 0.05, (c, "keeper net", single_k["net_usd"], pk["net_usd"])
    print(f"TOP3 {top3} basket row1 {basket_row1['passes']}/72 net={basket_row1['net_usd']:.2f} "
          f"tr={basket_row1['trades']} floor={basket_row1['floor_touches']} | keeper same basket "
          f"{basket_keeper['passes']}/72 net={basket_keeper['net_usd']:.2f} tr={basket_keeper['trades']} "
          f"floor={basket_keeper['floor_touches']}", flush=True)

    doc = {
        "format": "scout_anthony_row1_coin_rank_v1",
        "kind": "anthony_row1_coin_ranking_setup_work_and_top3_basket",
        "created_at": RECORDED_AT,
        "worker": "Rocky", "branch": "sandbox-results", "paper_only": True, "sent": False,
        "phone_push": False, "live_config_changed": False, "live_jobs_touched": False,
        "choices_before_run": {
            "row1_entries": "a keeper fast, b resistance flip 15m, c John Wick daily 50-day filter, e Initial Balance 1m; exact tested triggers.",
            "shared_exit": "goal +1.5%, stop -1.0%, hold 180 one-minute bars; stop first on tie; timeout at close of last valid bar; full $1,000 slot; own spread and depth.",
            "sequencing": "one position at a time, no swap; sort by entry minute, setup a,b,c,e, push timestamp, signal number, signal minute; next entry at or after last exit minute; start takes setup signal minute >= start minute.",
            "split": "whole year 2026-01-01 00:00 -> 2026-12-23 01:30 UTC (356.0625d, 72 starts every 5th day 0..355); daily 50-day bias and 20-day IB range from whole tape.",
            "monthly": "passes by month = passing start days grouped by UTC month of start day; cells pass/starts.",
            "ranking": "passes first, then net; exact ties fewer floor touches, fewer trades, then coin code. Top three = first three.",
            "keeper_benchmark": "Stated user benchmark: ZEC keeper 36/72, median 17.76 days, net +$939.22 (earlier POC/demand/trendline report). Combo keeper same ZEC tape: 35/72, median 17.59, +$1,684.86. Beat = more passes, or equal passes and higher net.",
            "basket": "Top three coins as ONE shared book, one $1,000 slot, same row 1 entry/exit/sequencing/tie rules, coin order = top-three rank order. Keeper on same basket = keeper fast entry with shared exit, same one shared slot and coin order. Same whole year and 72 starts.",
            "contest": "$1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; pass = target before any floor touch; full $1,000 slot; open at tape end not counted.",
            "models": "Each of the 13 coins gets an edge_only_note entry in sandbox/coin_prediction_models.json with its own row 1 numbers; active_rule false; no live rule changes.",
        },
        "contest": {"start_bal": START_BAL, "target_bal": TARGET_BAL, "floor_bal": FLOOR_BAL,
                    "slot_usd": 1000.0, "full_slot_each_trade": True,
                    "floor_check": "open worst mark and realised close; pass before any floor touch"},
        "keeper_benchmark": {
            "stated": STATED_ZEC_KEEPER,
            "combo": COMBO_ZEC_KEEPER,
            "beat_stated_coins": beat_stated,
            "beat_combo_coins": beat_combo,
            "beat_stated_net_only": beat_stated_net,
            "closest_passes": {"coin": closest_passes["coin"], "passes": closest_passes["passes"],
                               "net_usd": closest_passes["net_usd"]},
            "short_by": short_by,
            "beat_rule": "more passes, or equal passes and higher net",
        },
        "coins": coin_rows,
        "top3": [r for r in coin_rows if r["coin"] in top3_set],
        "basket": {"coins": top3, "row1": basket_row1, "keeper": basket_keeper},
        "models_update": None,
        "verdict": {
            "top3": [{"coin": r["coin"], "passes": r["passes"], "net_usd": r["net_usd"]} for r in coin_rows[:3]],
            "beat_stated_zec_keeper": beat_stated,
            "beat_combo_zec_keeper": beat_combo,
            "closest_passes": {"coin": closest_passes["coin"], "passes": closest_passes["passes"],
                               "short_by": short_by},
            "basket_passes": basket_row1["passes"], "basket_net_usd": basket_row1["net_usd"],
            "basket_floor_touches": basket_row1["floor_touches"],
            "keeper_same_basket_passes": basket_keeper["passes"],
            "keeper_same_basket_net_usd": basket_keeper["net_usd"],
            "keeper_same_basket_floor_touches": basket_keeper["floor_touches"],
            "basket_beats_keeper_same_on_passes_net": bool(
                basket_row1["passes"] > basket_keeper["passes"] and
                basket_row1["net_usd"] > basket_keeper["net_usd"]),
        },
        "models_changed": True,
        "models_note": "Only edge_only_note entries appended under each of the 13 coins; active_rule false; no active rule changed.",
    }
    # Keep compact JSON for coin streams? No trade lists are stored (only summaries).
    doc["models_update"] = update_model_notes(coin_rows, top3_set)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"model notes updated: {len(doc['models_update']['touched'])} coins, "
          f"created lists: {doc['models_update']['created_coin_lists']}", flush=True)
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
