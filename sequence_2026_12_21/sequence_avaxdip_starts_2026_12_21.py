"""AVAXUSD dip start-day test, shuffled coin, and neighbour coins.

Batch: rambo (Rambo).  Paper only.  No live file changed.  No book started.

Rule and data: same as the AVAX dip contest check.
  Tape: race_bars_back.npz, first 224 days (2026-01-01..2026-08-12), 1m bars.
  Setup: AVAXUSD dip, W=15, X=2.5%, P=0.25*X=0.625%, goal 5%, stop 2.5%,
         hold cap 60 min, entry next 1m open, one position at a time.
  Cost: 0.08% round trip charged once on exit.
  Contest walk: start balance $1,000, 5% risk with the $1,000 slot cap
         (order = $1,000), target $1,120, floor $970, floor checked on
         open worst mark and on realised close.

Checks:
  1. Start-day test: start on every 5th day of the tape (days 0,5,...,220;
     45 starts).  Walk forward from that day to target/floor/tape end.
     Report pass count, median/best/worst days to pass, floor touches.
  2. Shuffled coin: 20 day-block shuffles of the AVAX series with the same
     seeds as the prior checks (`_shuffle_with_volume`).  Primary: keep the
     real AVAX dip entry times, take entry price and exit path from the
     shuffled AVAX series (same entry minutes, exits scanned on shuffled
     bars); run the 45-start test for each shuffle.  Secondary: rerun the
     whole dip signal generator on the shuffled series, same 45-start test.
  3. Neighbour coins: rank the other 12 tape coins by 30-day correlation to
     AVAX.  Definition: Pearson correlation of daily close-to-close returns
     over rolling 30-day windows, averaged over all windows in the 224-day
     tape.  Top three are tested with the same dip rule and same 45-start
     test at 1k (plain fill, 5% risk, slot cap).
  4. Verdict: paper only or phone push, with the numbers that decide it.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_avaxdip_contest_2026_12_21 as C

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
META = HERE / "race_tape_back.json"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_starts_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_STARTS_RAMBO_REPORT.md"
TAPE_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
N_DAYS = 224
T_END = N_DAYS * 1440
START_STEP = 5
START_DAYS = list(range(0, N_DAYS, START_STEP))
N_SHUFFLES = S.N_SHUFFLES


def _date(day):
    return (TAPE_START + timedelta(days=int(day))).strftime("%Y-%m-%d")


def load_coin(name):
    z = np.load(str(TAPE))
    arr = {}
    for k in ("O", "H", "L", "C"):
        arr[k] = np.asarray(z[f"{name}_{k}"][:T_END], dtype=np.float64)
    arr["V"] = np.asarray(z[f"{name}_V"][:T_END], dtype=np.float64)
    ok_key = f"{name}_OK"
    if ok_key in z.files:
        ok = np.asarray(z[ok_key][:T_END]).astype(bool)
    else:
        ok = np.ones(T_END, dtype=bool)
    arr["OK"] = ok
    arr["valid"] = (ok & np.isfinite(arr["C"]) & (arr["C"] > 0)
                    & np.isfinite(arr["O"]) & (arr["O"] > 0)
                    & np.isfinite(arr["H"]) & (arr["H"] > 0)
                    & np.isfinite(arr["L"]) & (arr["L"] > 0))
    return arr


def select_seq(raw, start_minute):
    out = []
    last_exit = -1
    for t in raw:
        if t["entry_minute"] < start_minute:
            continue
        if t["entry_minute"] < last_exit:
            continue
        out.append(t)
        last_exit = t["exit_minute"]
    return out


def _attach_trade_fields(t, arr):
    """Attach fields used by C.walk / contest walk."""
    i0 = int(t["entry_t"]) + 1
    i1 = int(t["exit_bar"]) + 1
    lo = float(np.min(arr["L"][i0:i1]))
    wg = min(t["gross_base"], lo / t["entry_px"] - 1.0)
    t["worst_base_pct"] = (wg - S.COST_RT) * 100.0
    t["worst_gross"] = wg
    t["entry_day"] = int(t["entry_minute"] // 1440)
    t["exit_day"] = int(t["exit_minute"] // 1440)
    t["entry_hour_utc"] = int((t["entry_minute"] % 1440) // 60)
    return t


def trades_on_shuffled_prices(sh, real_raw):
    """Real entry times; entry price and exit path from shuffled AVAX bars."""
    O = sh["O"]; H = sh["H"]; L = sh["L"]; C_arr = sh["C"]
    O_l = O.tolist(); H_l = H.tolist(); L_l = L.tolist(); C_l = C_arr.tolist()
    X = S.X_PCT / 100.0
    G = S.G_PCT / 100.0
    Hb = int(S.H_MIN)
    out = []
    for src in real_raw:
        t = int(src["entry_t"])
        if t >= T_END or not np.isfinite(O_l[t]) or O_l[t] <= 0:
            continue
        px = float(O_l[t])
        idx0 = t + 1
        idx1 = min(idx0 + Hb, T_END)
        M = idx1 - idx0
        if M <= 0:
            continue
        # exit scan, same goal/stop/hold logic as simulate_detailed
        si = M
        gi = M
        for j in range(M):
            lo = L_l[idx0 + j]
            hi = H_l[idx0 + j]
            if si == M and lo <= px * (1.0 - X):
                si = j
            if gi == M and hi >= px * (1.0 + G):
                gi = j
            if si != M and gi != M:
                break
        cap = M - 1
        if si <= cap and si <= gi:
            off = si
            exit_base = px * (1.0 - X)
            oc = "stop"
        elif gi <= cap and gi < si:
            off = gi
            exit_base = px * (1.0 + G)
            oc = "goal"
        else:
            off = cap
            exit_base = float(C_l[idx0 + cap])
            oc = "time"
        exit_bar = idx0 + off
        minute = t
        tnew = {
            "entry_t": t,
            "entry_minute": minute,
            "entry_px": px,
            "entry_bar_high": float(H_l[t]),
            "entry_bar_low": float(L_l[t]),
            "entry_bar_vol": float(sh["V"][t]),
            "exit_bar": exit_bar,
            "exit_minute": exit_bar,
            "exit_base_px": exit_base,
            "exit_bar_high": float(H_l[exit_bar]),
            "exit_bar_low": float(L_l[exit_bar]),
            "exit_bar_vol": float(sh["V"][exit_bar]),
            "outcome": oc,
            "day": int(minute // 1440),
            "gross_base": exit_base / px - 1.0,
            "net_pct_base": (exit_base / px - 1.0 - S.COST_RT) * 100.0,
        }
        out.append(_attach_trade_fields(tnew, sh))
    out.sort(key=lambda z: (z["entry_minute"], z["entry_t"]))
    return out


def start_day_test(raw, start_days=START_DAYS, label=""):
    rows = []
    for s in start_days:
        start_min = int(s) * 1440
        seq = select_seq(raw, start_min)
        if not seq:
            rows.append({
                "start_day": int(s), "start_date": _date(s),
                "pass": False, "result": "FAIL_no_trades",
                "days": None, "worst_balance": 1000.0,
                "floor_touch": None, "trades_executed": 0,
                "final_balance": 1000.0,
            })
            continue
        w = C.walk(seq, start=1000.0, target=1120.0, floor=970.0,
                   slot=1000.0, risk_pct=0.05, stop_pct=S.X_PCT / 100.0,
                   depth=False, cap_slot=True)
        days = None
        if w["pass"]:
            exit_min = w["events"][-1]["exit_minute"]
            days = round((exit_min - start_min) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            touch_min = (ft.get("exit_minute") if ft.get("at") == "close"
                         else ft.get("entry_minute"))
            days = round((touch_min - start_min) / 1440.0, 4) if touch_min is not None else None
        rows.append({
            "start_day": int(s),
            "start_date": _date(s),
            "pass": bool(w["pass"]),
            "result": w["result"],
            "days": days,
            "worst_balance": w["worst_balance"],
            "floor_touch": w["floor_touch"],
            "trades_executed": w["trades_executed"],
            "final_balance": w["final_balance"],
            "most_trades_one_day": w["most_trades_one_day"],
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    return {
        "label": label,
        "starts": len(rows),
        "step_days": START_STEP,
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4) if rows else 0.0,
        "resolved_starts": len(passes) + floor_n,
        "resolved_pass_rate": (round(len(passes) / (len(passes) + floor_n), 4)
                               if (len(passes) + floor_n) else 0.0),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n,
        "no_target": no_target,
        "no_trades": no_trades,
        "mean_worst_balance": round(float(np.mean(
            [r["worst_balance"] for r in rows])), 2) if rows else None,
        "min_worst_balance": round(float(min(
            r["worst_balance"] for r in rows)), 2) if rows else None,
        "per_start": rows,
    }


def correlation_rank():
    names = json.loads(META.read_text(encoding="utf-8")).get("coins") or []
    daily = {}
    for name in names:
        arr = load_coin(name)
        c = arr["C"].reshape(N_DAYS, 1440)[:, -1]
        daily[name] = c
    rets = {}
    for name, c in daily.items():
        r = np.full(N_DAYS - 1, np.nan)
        r[:] = c[1:] / c[:-1] - 1.0
        r[~np.isfinite(r)] = np.nan
        rets[name] = r
    av = rets["AVAXUSD"]
    out = []
    for name in names:
        if name == "AVAXUSD":
            continue
        r = rets[name]
        vals = []
        window = 30
        # rolling 30-day windows of daily returns over the 223 return days
        for i in range(0, len(av) - window + 1):
            a = av[i:i + window]
            b = r[i:i + window]
            m = np.isfinite(a) & np.isfinite(b)
            if m.sum() < 20:
                continue
            sa = float(np.std(a[m])); sb = float(np.std(b[m]))
            if sa <= 0 or sb <= 0:
                continue
            cc = float(np.corrcoef(a[m], b[m])[0, 1])
            if np.isfinite(cc):
                vals.append(cc)
        # full-tape daily correlation for context
        m = np.isfinite(av) & np.isfinite(r)
        full = (float(np.corrcoef(av[m], r[m])[0, 1])
                if m.sum() >= 20 and np.std(av[m]) > 0 and np.std(r[m]) > 0
                else None)
        out.append({
            "coin": name,
            "corr_30d_mean": round(float(np.mean(vals)), 4) if vals else None,
            "corr_30d_median": round(float(np.median(vals)), 4) if vals else None,
            "corr_30d_min": round(float(min(vals)), 4) if vals else None,
            "corr_30d_max": round(float(max(vals)), 4) if vals else None,
            "windows": len(vals),
            "corr_full_daily": round(full, 4) if full is not None else None,
        })
    out.sort(key=lambda z: (z["corr_30d_mean"] is not None,
                            z["corr_30d_mean"]), reverse=True)
    return out


def build_report(doc):
    L = []
    L.append("# AVAXUSD dip — start-day test, shuffled coin, neighbour coins")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Batch: `rambo` (Rambo); paper only. No book started, no live file changed.")
    L.append("- Tape: `race_bars_back.npz`, 224 days (2026-01-01..2026-08-12), 1m bars. Same cost 0.08% round trip. Same setup: AVAXUSD dip W15 X2.5% P0.25 G5% H60. Same contest rule: $1,000 start, 5% risk with $1,000 slot cap (order $1,000), target $1,120 (+12%), floor $970 (-3%), floor checked on worst open mark and realised close, one position at a time.")
    L.append(f"- Start days: every {START_STEP}th day, days {START_DAYS[0]}..{START_DAYS[-1]}, {len(START_DAYS)} starts.")
    L.append("")
    L.append("## 1. Start-day test — AVAXUSD dip")
    L.append("")
    a = doc["start_day_test"]
    L.append(f"- Starts: {a['starts']}")
    L.append(f"- Passes: {a['pass_n']} / {a['starts']} ({a['pass_rate'] * 100:.1f}%)")
    L.append(f"- Resolved starts (pass or floor): {a['resolved_starts']}; pass rate among resolved: {a['resolved_pass_rate'] * 100:.1f}%")
    L.append(f"- Median days to pass: {a['median_days']}")
    L.append(f"- Best days to pass: {a['best_days']}; worst days to pass: {a['worst_days']}")
    L.append(f"- Floor touches: {a['floor_touches']}; no target by tape end: {a['no_target']} (no trades: {a['no_trades']})")
    L.append(f"- Worst balance across starts: ${a['min_worst_balance']:,.2f} (mean ${a['mean_worst_balance']:,.2f})")
    L.append("")
    L.append("| Start day | Start date | Pass | Result | Days | Worst balance $ | Trades |")
    L.append("|---:|---|---|---|---:|---:|---:|")
    for r in a["per_start"]:
        d = "-" if r["days"] is None else f"{r['days']:.2f}"
        L.append(f"| {r['start_day']} | {r['start_date']} | "
                 f"{'PASS' if r['pass'] else 'FAIL'} | {r['result']} | {d} | "
                 f"{r['worst_balance']:,.2f} | {r['trades_executed']} |")
    L.append("")
    L.append("## 2. Shuffled coin — AVAX series shuffled in 20 day blocks")
    L.append("")
    sh = doc["shuffled_coin"]
    L.append(f"- Shuffles: {sh['runs']} (same seeds/permutations as prior checks), each shuffle runs the same {len(START_DAYS)}-start test.")
    L.append(f"- Primary (real dip entry times, entry/exit prices from shuffled AVAX): pass total {sh['primary_passes_total']} / {sh['primary_starts_total']} starts; mean {sh['primary_pass_mean_per_shuffle']:.2f} / {len(START_DAYS)} per shuffle; median {sh['primary_pass_median_per_shuffle']:.2f} / {len(START_DAYS)}; range {sh['primary_pass_min_per_shuffle']}..{sh['primary_pass_max_per_shuffle']} / {len(START_DAYS)}.")
    L.append(f"- Secondary (whole dip setup rerun on shuffled AVAX): pass total {sh['secondary_passes_total']} / {sh['secondary_starts_total']} starts; mean {sh['secondary_pass_mean_per_shuffle']:.2f} / {len(START_DAYS)} per shuffle; median {sh['secondary_pass_median_per_shuffle']:.2f}; range {sh['secondary_pass_min_per_shuffle']}..{sh['secondary_pass_max_per_shuffle']}.")
    L.append("")
    L.append("| Shuffle | Primary passes /45 | Secondary passes /45 | Primary median days |")
    L.append("|---:|---:|---:|---:|")
    for r in sh["per_shuffle"]:
        pd_txt = ("-" if r["primary_median_days"] is None
                  else f"{r['primary_median_days']:.2f}")
        L.append(f"| {r['rep']} | {r['primary_pass_n']} | {r['secondary_pass_n']} | "
                 f"{pd_txt} |")
    L.append("")
    L.append("## 3. Neighbour coins — 30-day correlation top three")
    L.append("")
    L.append("Correlation definition: Pearson correlation of daily close-to-close returns over rolling 30-day windows, averaged over all windows in the 224-day tape.")
    L.append("")
    L.append("| Rank | Coin | Mean 30d corr | Median 30d corr | Full-tape daily corr |")
    L.append("|---:|---|---:|---:|---:|")
    for i, r in enumerate(doc["correlation_table"], 1):
        L.append(f"| {i} | {r['coin']} | {r['corr_30d_mean']} | "
                 f"{r['corr_30d_median']} | {r['corr_full_daily']} |")
    L.append("")
    L.append("Same dip rule and same 45-start test at 1k (plain fill, 5% risk, slot cap):")
    L.append("")
    L.append("| Coin | Mean 30d corr | Passes / 45 | Pass rate | Median days | Best days | Worst days | Floor touches |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in doc["neighbour_coins"]:
        def _fv(x):
            return "-" if x is None else f"{x:.2f}"
        L.append(f"| {r['coin']} | {r['corr_30d_mean']} | {r['pass_n']} / {r['starts']} | "
                 f"{r['pass_rate'] * 100:.1f}% | {_fv(r['median_days'])} | "
                 f"{_fv(r['best_days'])} | {_fv(r['worst_days'])} | {r['floor_touches']} |")
    L.append("")
    L.append("## 4. Verdict")
    L.append("")
    L.append(f"- {doc['verdict']}")
    L.append("")
    return "\n".join(L)


def main():
    t0 = time.time()
    arr_av = load_coin("AVAXUSD")
    raw_av, seq_av = C.build_seq(arr_av)
    # 1. Start-day test on AVAX real tape.
    sd_av = start_day_test(raw_av, label="AVAXUSD")
    # 2. Shuffled coin: 20 shuffles with same seeds.
    sh_rows = []
    prim_pass = []
    sec_pass = []
    prim_days = []
    sec_days = []
    for rep in range(N_SHUFFLES):
        rng = S._rng(rep)
        sh = S._shuffle_with_volume(arr_av, rng)
        # Primary: real dip entry times, shuffled price path.
        raw_prim = trades_on_shuffled_prices(sh, raw_av)
        sd_p = start_day_test(raw_prim, label=f"shuffle_primary_{rep}")
        prim_pass.append(sd_p["pass_n"])
        if sd_p["median_days"] is not None:
            prim_days.append(sd_p["median_days"])
        # Secondary: whole dip setup on shuffled series.
        raw_sec, _seq_sec = C.build_seq(sh)
        sd_s = start_day_test(raw_sec, label=f"shuffle_secondary_{rep}")
        sec_pass.append(sd_s["pass_n"])
        if sd_s["median_days"] is not None:
            sec_days.append(sd_s["median_days"])
        sh_rows.append({
            "rep": rep,
            "primary_pass_n": sd_p["pass_n"],
            "primary_pass_rate": sd_p["pass_rate"],
            "primary_median_days": sd_p["median_days"],
            "primary_best_days": sd_p["best_days"],
            "primary_worst_days": sd_p["worst_days"],
            "primary_floor_touches": sd_p["floor_touches"],
            "secondary_pass_n": sd_s["pass_n"],
            "secondary_pass_rate": sd_s["pass_rate"],
            "secondary_median_days": sd_s["median_days"],
            "secondary_best_days": sd_s["best_days"],
            "secondary_worst_days": sd_s["worst_days"],
            "secondary_floor_touches": sd_s["floor_touches"],
            "primary_per_start": sd_p["per_start"],
            "secondary_per_start": sd_s["per_start"],
        })
    n_starts = len(START_DAYS)
    shuffled_doc = {
        "runs": N_SHUFFLES,
        "seed_base": S.SHUFFLE_BASE_SEED,
        "method": "day-block shuffle inside tune/test halves, stitch at previous close (same helper as prior AVAX checks)",
        "primary_definition": "real AVAX dip entry times; entry price = shuffled O[t]; exit goal/stop/hold scanned on shuffled H/L/C from t+1",
        "secondary_definition": "whole dip signal generator and exits rerun on the shuffled AVAX series",
        "starts_per_shuffle": n_starts,
        "primary_starts_total": N_SHUFFLES * n_starts,
        "primary_passes_total": int(sum(prim_pass)),
        "primary_pass_mean_per_shuffle": round(float(np.mean(prim_pass)), 3) if prim_pass else 0.0,
        "primary_pass_median_per_shuffle": round(float(np.median(prim_pass)), 3) if prim_pass else 0.0,
        "primary_pass_min_per_shuffle": int(min(prim_pass)) if prim_pass else 0,
        "primary_pass_max_per_shuffle": int(max(prim_pass)) if prim_pass else 0,
        "secondary_starts_total": N_SHUFFLES * n_starts,
        "secondary_passes_total": int(sum(sec_pass)),
        "secondary_pass_mean_per_shuffle": round(float(np.mean(sec_pass)), 3) if sec_pass else 0.0,
        "secondary_pass_median_per_shuffle": round(float(np.median(sec_pass)), 3) if sec_pass else 0.0,
        "secondary_pass_min_per_shuffle": int(min(sec_pass)) if sec_pass else 0,
        "secondary_pass_max_per_shuffle": int(max(sec_pass)) if sec_pass else 0,
        "per_shuffle": sh_rows,
    }
    # 3. Neighbour coins via 30-day correlation.
    corr_table = correlation_rank()
    neighbors = corr_table[:3]
    nb_rows = []
    for nb in neighbors:
        name = nb["coin"]
        arr = load_coin(name)
        raw_nb, _seq_nb = C.build_seq(arr)
        sd = start_day_test(raw_nb, label=name)
        row = dict(sd)
        row["corr_30d_mean"] = nb["corr_30d_mean"]
        row["corr_30d_median"] = nb["corr_30d_median"]
        row["corr_full_daily"] = nb["corr_full_daily"]
        row["coin"] = name
        row.pop("label", None)
        nb_rows.append(row)
    # 4. Verdict based on numbers.
    av_passes = sd_av["pass_n"]
    av_rate = sd_av["pass_rate"]
    nb_mean = float(np.mean([r["pass_n"] for r in nb_rows])) if nb_rows else 0.0
    nb_best = max([r["pass_n"] for r in nb_rows]) if nb_rows else 0
    prim_mean = shuffled_doc["primary_pass_mean_per_shuffle"]
    sec_mean = shuffled_doc["secondary_pass_mean_per_shuffle"]
    # Phone push bar: broad start-day pass rate (>=50% of 45 starts),
    # beats both shuffled-coin controls and neighbour coins clearly.
    push_ready = bool(av_rate >= 0.5 and av_passes > prim_mean * 1.5
                      and av_passes > sec_mean * 1.5
                      and av_passes > nb_best)
    if push_ready:
        verdict = (
            f"PHONE PUSH (research verdict only): AVAX dip passed {av_passes}/"
            f"{sd_av['starts']} starts ({sd_av['resolved_pass_rate'] * 100:.1f}% "
            f"of the {sd_av['resolved_starts']} starts that resolved before tape "
            f"end), median {sd_av['median_days']} days, {sd_av['floor_touches']} "
            f"floor touches; shuffled coin primary mean {prim_mean:.1f}/{n_starts} "
            f"(total {shuffled_doc['primary_passes_total']}/"
            f"{shuffled_doc['primary_starts_total']}), secondary mean "
            f"{sec_mean:.1f}/{n_starts}; neighbour best {nb_best}/{n_starts}. "
            "Live forward proof is still not started and no live file changed.")
    else:
        verdict = (
            f"PAPER ONLY: AVAX dip passed {av_passes}/{sd_av['starts']} starts "
            f"(median {sd_av['median_days']} days, floor touches "
            f"{sd_av['floor_touches']}); shuffled coin primary mean "
            f"{prim_mean:.1f}/{n_starts} (total {shuffled_doc['primary_passes_total']}/"
            f"{shuffled_doc['primary_starts_total']}), secondary mean "
            f"{sec_mean:.1f}/{n_starts}; neighbour coins mean {nb_mean:.1f}/{n_starts} "
            f"(best {nb_best}/{n_starts}). The start-day edge is not broad or "
            "separated enough for a phone push.")
    doc = {
        "format": "scout_sequence_avaxdip_starts_result_v1",
        "kind": "sequence_avaxdip_start_day_shuffled_coin_neighbours",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "tape": {
            "file": "race_bars_back.npz",
            "start": "2026-01-01",
            "end": "2026-08-12",
            "days": N_DAYS,
            "cost_rt": S.COST_RT,
        },
        "setup": {
            "coin": "AVAXUSD",
            "pattern": "dip",
            "window_min": S.W_MIN,
            "entry_move_pct": S.X_PCT,
            "pullback_frac": S.P_FRAC,
            "pullback_pct": S.X_PCT * S.P_FRAC,
            "stop_pct": S.X_PCT,
            "goal_pct": S.G_PCT,
            "hold_min": S.H_MIN,
            "entry": "next 1m open; one position at a time",
            "raw_signals": len(raw_av),
            "non_overlapping_day0": len(seq_av),
        },
        "contest_rule": {
            "start_balance": 1000.0,
            "target": 1120.0,
            "floor": 970.0,
            "risk_pct": 0.05,
            "slot_usd": 1000.0,
            "sizing": "notional = min(1000, 0.05*balance/0.025) = $1,000 (slot cap)",
            "floor_check": "open worst mark and realised close",
            "fill": "plain next 1m open (1k slot)",
            "start_step_days": START_STEP,
            "start_days": START_DAYS,
            "starts": len(START_DAYS),
        },
        "start_day_test": sd_av,
        "shuffled_coin": shuffled_doc,
        "correlation_definition": "mean rolling 30-day Pearson correlation of daily close-to-close returns over the 224-day tape",
        "correlation_table": corr_table,
        "neighbour_coins": nb_rows,
        "verdict_rule": "phone push needs >=50% of 45 starts passing, pass count > 1.5x both shuffled-coin mean pass counts per shuffle, and > best neighbour pass count; no live change from this research verdict",
        "verdict": verdict,
    }
    out = C.clean(doc)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    report = build_report(out)
    OUT_MD.write_text(report, encoding="utf-8")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD} elapsed={time.time()-t0:.2f}s")
    print(report[:6000])


if __name__ == "__main__":
    main()
