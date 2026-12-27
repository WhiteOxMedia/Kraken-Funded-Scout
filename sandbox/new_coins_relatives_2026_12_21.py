"""Run the 8 dead-family relatives on the newly fetched 23-coin tape.

Paper only. No live config or live rule change.
Reads tape from kraken_scout/ohlcv_cache.db tables ohlcv5m / ohlcv15m
(fetched by fetch_missing_tape_2026_12_21.py). Same tune/test windows,
same funded and spot costs, same 20-shuffle control as
family_relatives_2026_12_21.py.

For 5m coins: all relatives 1..7 run (relative 8 is BTCUSD daily only);
relative 6 uses the 5m path because no 1m tape was fetched.
For 15m-only coins: relatives 2, 5 and 7 run on 15m/1h bars; relatives
1, 3, 4 and 6 need 5m (or 1m) tape and are marked unavailable.
Relative 8 is BTCUSD daily only and is marked N/A for all new coins.
"""
from __future__ import annotations

import json
import math
import sqlite3
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import family_relatives_2026_12_21 as fr  # noqa: E402

DB_PATH = Path(r"C:/Users/birds/Workspace/kraken_scout/ohlcv_cache.db")
FETCH_JSON = HERE / "missing_tape_fetch_2026_12_21.json"
OUT_JSON = HERE / "new_coins_relatives_2026_12_21.json"
OUT_MD = HERE / "new_coins_relatives_2026_12_21.md"
LOG_PATH = HERE / "logs" / "new_coins_relatives_2026_12_21.log"

COINS = [
    "CRVUSD", "DOTUSD", "FILUSD", "GRASSUSD", "KAITOUSD", "LDOUSD",
    "MOODENGUSD", "PNUTUSD", "SUSD", "TRUMPUSD", "APTUSD", "ETCUSD",
    "JTOUSD", "JUPUSD", "POLUSD", "POPCATUSD", "STXUSD", "TIAUSD",
    "WIFUSD", "AIXBTUSD", "ASTERUSD", "VIRTUALUSD", "XPLUSD",
]
T0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
TEND = int(datetime(2026, 12, 17, tzinfo=timezone.utc).timestamp()) - 1
STEP = {"5m": 300, "15m": 900}
N_SHUFFLES = 20
MIN_TUNE_TRADES = fr.MIN_TUNE_TRADES
MIN_TEST_TRADES = fr.MIN_TEST_TRADES


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def _ffill_arr(v, ok):
    out = np.asarray(v, dtype=float).copy()
    good = np.flatnonzero(ok)
    if len(good) == 0:
        return out
    idx = np.searchsorted(good, np.arange(len(out)), side="right") - 1
    vals = out[good]
    fill = np.where(idx >= 0, vals[np.clip(idx, 0, len(vals) - 1)], vals[0])
    out[:] = np.where(ok, out, fill)
    return out


def load_bars_db(coin, interval):
    table = "ohlcv5m" if interval == "5m" else "ohlcv15m"
    step = STEP[interval]
    bpd = 86400 // step
    n = fr.N_DAYS * bpd
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    rows = con.execute(
        f"select ts, open, high, low, close from {table} "
        "where pair=? and ts>=? and ts<=? order by ts",
        (coin, T0, TEND)).fetchall()
    con.close()
    O = np.full(n, np.nan); H = np.full(n, np.nan)
    L = np.full(n, np.nan); C = np.full(n, np.nan)
    OK = np.zeros(n, dtype=bool)
    for ts, o, h, l, c in rows:
        if None in (o, h, l, c):
            continue
        o, h, l, c = float(o), float(h), float(l), float(c)
        if not all(np.isfinite(x) for x in (o, h, l, c)):
            continue
        if o <= 0 or c <= 0 or h < l:
            continue
        idx = (int(ts) - T0) // step
        if 0 <= idx < n:
            O[idx], H[idx], L[idx], C[idx] = o, h, l, c
            OK[idx] = True
    if not OK.any():
        return None
    O = _ffill_arr(O, OK); H = _ffill_arr(H, OK)
    L = _ffill_arr(L, OK); C = _ffill_arr(C, OK)
    TS = T0 + np.arange(n, dtype=np.int64) * step
    return {"O": O, "H": H, "L": L, "C": C, "OK": OK, "TS": TS}


def evaluate_relative_15m(rid, bars15, pair, need_monthly=False):
    if rid in (1, 3, 4, 6, 8):
        return None
    charts = []
    if rid in (2, 5):
        charts = [("15m", bars15), ("1h", fr.resample_bars(bars15, 4))]
    elif rid == 7:
        charts = [("1h", fr.resample_bars(bars15, 4))]
    out = {"funded": None, "spot": None}
    for chart, bars in charts:
        ev = fr.evaluate_chart(rid, chart, bars, need_monthly=need_monthly)
        if ev is None:
            continue
        for fee in ("funded", "spot"):
            r = ev.get(fee)
            if r is None:
                continue
            cur = out[fee]
            if cur is None or r["tune"]["net"] > cur["tune"]["net"]:
                out[fee] = r
    if out["funded"] is None and out["spot"] is None:
        return None
    return out


def run_shuffles_15m(rid, bars15, coin_idx, n_shuffles):
    sh = {"funded": [], "spot": []}
    for rep in range(n_shuffles):
        rng = np.random.default_rng(20261221 + 100003 * coin_idx
                                    + 1009 * rid + 97 * rep)
        sb = fr.shuffle_bars(bars15, rng, 96)
        ev = evaluate_relative_15m(rid, sb, "X", need_monthly=False)
        if ev is None:
            sh["funded"].append(0.0)
            sh["spot"].append(0.0)
        else:
            sh["funded"].append(
                float((ev.get("funded") or {}).get("test", {}).get("net", 0.0)))
            sh["spot"].append(
                float((ev.get("spot") or {}).get("test", {}).get("net", 0.0)))
    return sh


def attach_shuffle(real, nets):
    for fee in ("funded", "spot"):
        r = real.get(fee)
        if r is None:
            continue
        nets_fee = nets.get(fee) or []
        sh_max = max(nets_fee) if nets_fee else 0.0
        sh_med = float(np.median(nets_fee)) if nets_fee else 0.0
        beats = bool(nets_fee and r["test"]["net"] > sh_max)
        r["shuffle"] = {
            "runs": len(nets_fee),
            "test_nets": [round(float(x), 2) for x in nets_fee],
            "max_test_net": round(float(sh_max), 2),
            "median_test_net": round(float(sh_med), 2),
            "beats_shuffle": beats,
        }
        r["repeat"] = bool(
            r["tune"]["net"] > 0.0 and r["test"]["net"] > 0.0
            and r["test"]["n"] >= MIN_TEST_TRADES
            and r.get("positive_months_count", 0) >= r["need_months"]
            and beats)
    return real


def run_coin(coin_idx):
    coin = COINS[coin_idx]
    t0 = time.time()
    meta = json.loads(FETCH_JSON.read_text(encoding="utf-8"))
    fm = meta["coins"].get(coin) or {}
    interval = fm.get("served_interval")
    if interval not in ("5m", "15m"):
        return {
            "coin": coin, "interval": interval or "none",
            "served": False, "relatives": {},
            "note": "no tape served by venue",
        }
    bars = load_bars_db(coin, interval)
    if bars is None:
        return {
            "coin": coin, "interval": interval, "served": False,
            "relatives": {}, "note": "cache had no usable bars",
        }
    out = {
        "coin": coin,
        "interval": interval,
        "served": True,
        "group": "new_tape",
        "bars_ok": int(bars["OK"].sum()),
        "bars_total_slots": int(len(bars["OK"])),
        "first_ok_utc": fr.datetime.fromtimestamp(
            int(bars["TS"][np.flatnonzero(bars["OK"])[0]]),
            timezone.utc).isoformat(timespec="seconds"),
        "last_ok_utc": fr.datetime.fromtimestamp(
            int(bars["TS"][np.flatnonzero(bars["OK"])[-1]]),
            timezone.utc).isoformat(timespec="seconds"),
        "coverage_pct": fm.get("coverage_pct"),
        "relatives": {},
    }
    if interval == "5m":
        data = {"group": "new_tape", "5m": bars, "1m": None}
    else:
        data = {"group": "new_tape", "5m": None, "1m": None, "15m": bars}
    runnable = [1, 2, 3, 4, 5, 6, 7] if interval == "5m" else [2, 5, 7]
    for rid in range(1, 9):
        rel_t0 = time.time()
        if rid == 8:
            out["relatives"]["8"] = {
                "not_applicable": "relative 8 is BTCUSD daily only; not run on this coin"
            }
            continue
        if rid not in runnable:
            out["relatives"][str(rid)] = {
                "unavailable": True,
                "reason": "needs 5m tape; venue served 15m only",
            }
            continue
        if interval == "5m":
            real = fr.evaluate_relative(rid, data, coin, need_monthly=True)
            if real is None:
                out["relatives"][str(rid)] = None
                continue
            sh = fr.run_rel_shuffles(rid, coin, data, coin_idx, N_SHUFFLES)
        else:
            real = evaluate_relative_15m(rid, bars, coin, need_monthly=True)
            if real is None:
                out["relatives"][str(rid)] = None
                continue
            sh = run_shuffles_15m(rid, bars, coin_idx, N_SHUFFLES)
        real = attach_shuffle(real, sh)
        out["relatives"][str(rid)] = {
            "funded": real.get("funded"),
            "spot": real.get("spot"),
            "repeat_funded": bool((real.get("funded") or {}).get("repeat")),
            "repeat_spot": bool((real.get("spot") or {}).get("repeat")),
            "seconds": round(time.time() - rel_t0, 1),
        }
    out["seconds"] = round(time.time() - t0, 1)
    reps_f = [rid for rid, v in out["relatives"].items()
              if isinstance(v, dict) and v.get("repeat_funded")]
    reps_s = [rid for rid, v in out["relatives"].items()
              if isinstance(v, dict) and v.get("repeat_spot")]
    log(f"{coin:<10} tape={interval} ok_bars={out['bars_ok']} "
        f"span={out['first_ok_utc']}..{out['last_ok_utc']} "
        f"funded_repeats={reps_f} spot_repeats={reps_s} "
        f"({out['seconds']}s)")
    return out


def congrats_rep(rr, fee):
    r = rr.get(fee) if isinstance(rr, dict) else None
    if not r:
        return None
    return {
        "relative": r.get("relative"),
        "setting": r.get("setting"),
        "tune": r.get("tune"),
        "test": r.get("test"),
        "positive_months_count": r.get("positive_months_count"),
        "months_total": r.get("months_total"),
        "need_months": r.get("need_months"),
        "shuffle": r.get("shuffle"),
        "repeat": r.get("repeat"),
    }


def build_md(doc):
    lines = ["# New 23-coin tape — all eight relatives — paper only", ""]
    lines.append(f"Run: {doc['calculated_at']}. Paper only. No live config change. "
                 "sent:false, phone_push:false, paper_only:true.")
    lines.append("")
    lines.append("Tape: fetched from Kraken Futures public spot chart OHLC "
                 "for 2026-01-01..2026-12-16; 5m source, 15m fallback when "
                 "5m was refused. Tune: 2026-01-01..2026-06-30 (181 days). "
                 "Test: 2026-07-01..2026-12-16 (169 days, unseen).")
    lines.append("")
    lines.append("Costs: contest (funded) 0.04% per side. Real spot: 0.80% "
                 "taker entry, 0.40% maker fixed-goal exit, 0.80% taker "
                 "stop/trail/time exit. Per coin and relative, best tune net "
                 "is selected. Shuffle: 20 whole-UTC-day-block shuffles, same "
                 "grid, select on shuffled tune, test on shuffled test. Repeat: "
                 "tune net > 0, test net > 0, test trades >= 10, positive "
                 "months >= ceil(4/7 x available months), test net > max "
                 "shuffle test net.")
    lines.append("")
    lines.append(f"Coins with tape tested: {len(doc['tested_coins'])}. "
                 f"5m: {len(doc['served_5m'])}. 15m only: "
                 f"{len(doc['served_15m_only'])}. Not served: "
                 f"{len(doc['refused'])}.")
    lines.append("")
    lines.append(f"Funded repeats: {len(doc['funded_repeats'])}. "
                 f"Spot repeats: {len(doc['spot_repeats'])}.")
    lines.append("")
    lines.append("## Summary per coin with tape")
    lines.append("")
    lines.append("| Coin | Tape | Coverage | Relatives with funded repeat | "
                 "Best funded test net | Funded repeats | Best spot test net | "
                 "Spot repeats |")
    lines.append("|---|---|---:|---|---:|---|---:|---|")
    for coin in doc["tested_coins"]:
        c = doc["coins"][coin]
        rels = c.get("relatives", {})
        fr_list = [f"R{r}" for r in ("1", "2", "3", "4", "5", "6", "7")
                   if isinstance(rels.get(r), dict)
                   and rels[r].get("repeat_funded")]
        sr_list = [f"R{r}" for r in ("1", "2", "3", "4", "5", "6", "7")
                   if isinstance(rels.get(r), dict)
                   and rels[r].get("repeat_spot")]
        best_f = None
        best_s = None
        for r in ("1", "2", "3", "4", "5", "6", "7"):
            v = rels.get(r)
            if not isinstance(v, dict):
                continue
            f = v.get("funded"); sp = v.get("spot")
            if f and (best_f is None or f["test"]["net"] > best_f[0]):
                best_f = (f["test"]["net"], r, f)
            if sp and (best_s is None or sp["test"]["net"] > best_s[0]):
                best_s = (sp["test"]["net"], r, sp)
        cov = c.get("coverage_pct")
        lines.append(
            f"| {coin} | {c['interval']} | "
            f"{cov if cov is not None else round(100.0*c['bars_ok']/c['bars_total_slots'],2)}% | "
            f"{', '.join(fr_list) if fr_list else 'none'} | "
            f"{fr.fmt_money(best_f[0]) if best_f else '-'} "
            f"({('R'+best_f[1]) if best_f else '-'}) | "
            f"{len(fr_list)} | "
            f"{fr.fmt_money(best_s[0]) if best_s else '-'} "
            f"({('R'+best_s[1]) if best_s else '-'}) | "
            f"{len(sr_list)} |")
    lines.append("")
    lines.append("## Detail per coin")
    lines.append("")
    for coin in doc["tested_coins"]:
        c = doc["coins"][coin]
        lines.append(f"### {coin} — tape {c['interval']} — "
                     f"{c['bars_ok']} bars — coverage "
                     f"{c.get('coverage_pct')}% — "
                     f"{c['first_ok_utc'][:10]}..{c['last_ok_utc'][:10]}")
        lines.append("")
        lines.append("| Rel | Setting | Funded tune n/net | Funded test n/net | "
                     "Months | Funded shuffle | Funded repeat | "
                     "Spot test n/net | Spot repeat |")
        lines.append("|---:|---|---:|---:|---|---:|---|---:|---|")
        for r in ("1", "2", "3", "4", "5", "6", "7", "8"):
            rr = c["relatives"].get(r)
            if r == "8":
                lines.append("| 8 | BTCUSD daily only — N/A | - | - | - | - | - | - | - |")
                continue
            if not isinstance(rr, dict):
                lines.append("| " + r + " | no result | - | - | - | - | - | - | - |")
                continue
            if rr.get("unavailable"):
                lines.append(f"| {r} | UNAVAILABLE: {rr.get('reason')} | - | - | - | - | - | - | - |")
                continue
            f = rr.get("funded") or {}
            s = rr.get("spot") or {}
            lines.append(
                f"| {r} | {f.get('setting') or s.get('setting')} | "
                f"{f.get('tune', {}).get('n')} / {fr.fmt_money(f.get('tune', {}).get('net'))} | "
                f"{f.get('test', {}).get('n')} / {fr.fmt_money(f.get('test', {}).get('net'))} | "
                f"{f.get('positive_months_count')}/{f.get('months_total')} "
                f"(need {f.get('need_months')}) | "
                f"{fr.fmt_money((f.get('shuffle') or {}).get('max_test_net'))} | "
                f"{'YES' if rr.get('repeat_funded') else 'no'} | "
                f"{s.get('test', {}).get('n')} / {fr.fmt_money(s.get('test', {}).get('net'))} | "
                f"{'YES' if rr.get('repeat_spot') else 'no'} |")
        lines.append("")
    lines.append("## Coins with funded repeats")
    lines.append("")
    if doc["funded_repeats"]:
        lines.append("| Coin | Rel | Setting | Tune n/net | Test n/net | Months | Shuffle max |")
        lines.append("|---|---:|---|---:|---:|---|---:|")
        for x in doc["funded_repeats"]:
            lines.append(
                f"| {x['coin']} | {x['relative']} | {x['setting']} | "
                f"{x['tune']['n']} / {fr.fmt_money(x['tune']['net'])} | "
                f"{x['test']['n']} / {fr.fmt_money(x['test']['net'])} | "
                f"{x['positive_months_count']}/{x['months_total']} "
                f"(need {x['need_months']}) | "
                f"{fr.fmt_money((x.get('shuffle') or {}).get('max_test_net'))} |")
    else:
        lines.append("None.")
    lines.append("")
    lines.append("## Not served by venue")
    lines.append("")
    if doc["refused"]:
        for c in doc["refused"]:
            fm = doc["coins"].get(c, {})
            lines.append(f"- {c}: {fm.get('note') or 'no candles returned'}; "
                         f"errors: {fm.get('fetch_errors') or []}")
    else:
        lines.append("None.")
    lines.append("")
    lines.append("## 15m only")
    lines.append("")
    lines.append(", ".join(doc["served_15m_only"]) if doc["served_15m_only"]
                 else "None.")
    lines.append("")
    lines.append("## Files")
    lines.append("")
    lines.append("- `new_coins_relatives_2026_12_21.json`")
    lines.append("- `new_coins_relatives_2026_12_21.md`")
    return "\n".join(lines) + "\n"


def main():
    t0 = time.time()
    log("start new-coins relatives evaluation")
    fetch = json.loads(FETCH_JSON.read_text(encoding="utf-8"))
    with ProcessPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(run_coin, i): COINS[i] for i in range(len(COINS))}
        results = {}
        for fut in as_completed(futs):
            coin = futs[fut]
            try:
                results[coin] = fut.result()
            except Exception as exc:
                log(f"ERROR {coin}: {type(exc).__name__}: {exc}")
                results[coin] = {
                    "coin": coin, "served": False, "relatives": {},
                    "note": f"evaluation error: {type(exc).__name__}: {exc}",
                }
    ordered = {c: results[c] for c in COINS}
    tested = [c for c in COINS if ordered[c].get("served")]
    refused = [c for c in COINS if not ordered[c].get("served")]
    served_5m = [c for c in COINS if ordered[c].get("interval") == "5m"]
    served_15m_only = [c for c in COINS if ordered[c].get("interval") == "15m"]
    funded_repeats = []
    spot_repeats = []
    for coin in tested:
        c = ordered[coin]
        for rid in ("1", "2", "3", "4", "5", "6", "7"):
            rr = c.get("relatives", {}).get(rid)
            if not isinstance(rr, dict):
                continue
            if rr.get("repeat_funded"):
                rep = congrats_rep(rr, "funded")
                rep.update({"coin": coin, "interval": c["interval"]})
                funded_repeats.append(rep)
            if rr.get("repeat_spot"):
                rep = congrats_rep(rr, "spot")
                rep.update({"coin": coin, "interval": c["interval"]})
                spot_repeats.append(rep)
    for c in refused:
        fm = fetch.get("coins", {}).get(c, {})
        ordered[c]["fetch_errors"] = fm.get("errors") or []
        ordered[c]["note"] = ("venue returned no 5m and no 15m candles"
                              if fm.get("served_interval") == "none"
                              else ordered[c].get("note") or "not served")
    doc = {
        "kind": "new_coins_relatives_2026_12_21",
        "calculated_at": now_iso(),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "source_tape": fetch.get("cache_db"),
        "source_tables": {"5m": "ohlcv5m", "15m": "ohlcv15m"},
        "tape_source": "Kraken Futures public spot chart OHLC",
        "window": {"start": "2026-01-01", "end": "2026-12-16", "days": 350},
        "tune_window": {"start": "2026-01-01", "end": "2026-06-30", "days": 181},
        "test_window": {"start": "2026-07-01", "end": "2026-12-16", "days": 169},
        "costs": {
            "funded": "0.04% per side (contest)",
            "spot": ("0.80% taker entry; 0.40% maker fixed-goal exit; "
                     "0.80% taker stop/trail/time exit"),
        },
        "shuffle_runs": N_SHUFFLES,
        "rules": {
            "relative_8": "BTCUSD daily only; N/A for all 23 new coins",
            "relative_6": "5m path used because no 1m tape was fetched",
            "15m_only": "relatives 2, 5, 7 use 15m/1h; 1,3,4,6 need 5m and are unavailable",
        },
        "coins_requested": len(COINS),
        "tested_coins": tested,
        "served_5m": served_5m,
        "served_15m_only": served_15m_only,
        "refused": refused,
        "funded_repeats": funded_repeats,
        "spot_repeats": spot_repeats,
        "coins": ordered,
        "seconds": round(time.time() - t0, 1),
    }
    OUT_JSON.write_text(json.dumps(doc, indent=1, ensure_ascii=False),
                        encoding="utf-8")
    OUT_MD.write_text(build_md(doc), encoding="utf-8")
    log(f"done {doc['seconds']}s tested={len(tested)} "
        f"15m_only={served_15m_only} refused={refused} "
        f"funded_repeats={[(x['coin'], x['relative']) for x in funded_repeats]} "
        f"spot_repeats={[(x['coin'], x['relative']) for x in spot_repeats]}")


if __name__ == "__main__":
    main()
