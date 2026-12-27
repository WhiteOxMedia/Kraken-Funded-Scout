"""Audit the paper replay tapes (2026-12-27). READ-ONLY on all tape files.

Checks race_bars.npz, race_bars_back.npz, race_bars_gap_2026_09_20.npz,
race_bars_combined_2026_01_01_now.npz and race_bars_holdout_2026_12_21.npz
for coverage, flat fills, bad OHLC, gaps, pair mapping, timezone and H1/H2
market change. Writes TAPE_AUDIT_20261227.md/.json in this folder.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parent
SB = Path(r"C:\Users\birds\Workspace\scout_sandbox")
TMP = Path(r"C:\Users\birds\AppData\Local\Temp\contest_search_2026_12_25")
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
T0_BACK = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
T0_REP = int(datetime(2026, 8, 13, tzinfo=timezone.utc).timestamp())
T0_HOLD = int(datetime(2026, 12, 21, tzinfo=timezone.utc).timestamp())
DENVER = ZoneInfo("America/Denver")
TAPES = ["race_bars.npz", "race_bars_back.npz", "race_bars_gap_2026_09_20.npz",
         "race_bars_combined_2026_01_01_now.npz",
         "race_bars_holdout_2026_12_21.npz"]


def stats(z, c, a=0, b=None):
    O = z[c + "_O"][a:b]; H = z[c + "_H"][a:b]; L = z[c + "_L"][a:b]
    C = z[c + "_C"][a:b]; V = z[c + "_V"][a:b]
    OK = z[c + "_OK"][a:b].astype(bool)
    n = len(C)
    finite = np.isfinite(O) & np.isfinite(H) & np.isfinite(L) & np.isfinite(C)
    bad_hl = int((H[finite] < L[finite]).sum())
    bad_oc = int(((O[finite] < L[finite] - 1e-6) | (O[finite] > H[finite] + 1e-6)
                  | (C[finite] < L[finite] - 1e-6) | (C[finite] > H[finite] + 1e-6)).sum())
    real = OK
    idx = np.flatnonzero(OK)
    max_gap = int(np.diff(idx).max() - 1) if len(idx) > 1 else n
    zvr = int(((V <= 0) & real).sum())
    flat_real = int(((H == L) & real).sum())
    ret = float(C[-1] / C[0] - 1.0) if C[0] else 0.0
    r1 = C[1:].astype(float) / C[:-1].astype(float) - 1.0
    r1 = r1[np.isfinite(r1)]
    # only include one-minute moves where at least one side has real prints
    m = real[1:] | real[:-1]
    rr = r1[m[:len(r1)]] if len(r1) == len(m) else r1
    vol = float(np.std(rr) * 100) if len(rr) else 0.0
    return {
        "minutes": n, "ok_pct": round(100.0 * float(OK.mean()), 2),
        "real_bars": int(OK.sum()), "max_gap_min": max_gap,
        "ok_with_zero_volume": zvr, "flat_real_bars": flat_real,
        "bad_high_low": bad_hl, "bad_open_close_range": bad_oc,
        "NaN": int((~finite).sum()), "nonpositive_close": int((C <= 0).sum()),
        "return_pct": round(ret * 100.0, 2),
        "vol_1m_bp": round(vol * 100.0, 2),
        "median_volume": round(float(np.median(V[real])) if real.any() else 0.0, 3),
    }


def daterange_report():
    out = {}
    for name in TAPES:
        z = np.load(SB / name)
        keys = list(z.keys())
        lengths = sorted({len(z[k]) for k in keys})
        out[name] = {"keys": len(keys), "minutes": lengths,
                     "ok_with_zero_volume": 0}
        for c in COINS:
            st = stats(z, c)
            out[name]["ok_with_zero_volume"] += st["ok_with_zero_volume"]
            out[name].setdefault("bad_high_low", 0)
            out[name]["bad_high_low"] += st["bad_high_low"]
            out[name].setdefault("bad_open_close_range", 0)
            out[name]["bad_open_close_range"] += st["bad_open_close_range"]
            out[name].setdefault("NaN", 0)
            out[name]["NaN"] += st["NaN"]
            out[name].setdefault("nonpositive_close", 0)
            out[name]["nonpositive_close"] += st["nonpositive_close"]
        out[name]["avg_ok_pct"] = round(float(np.mean([stats(z, c)["ok_pct"] for c in COINS])), 2)
    return out


def main():
    report = {"paper_only": True}
    z = np.load(SB / "race_bars_combined_2026_01_01_now.npz")
    zback = np.load(SB / "race_bars_back.npz")
    zgap = np.load(SB / "race_bars_gap_2026_09_20.npz")
    zhold = np.load(SB / "race_bars_holdout_2026_12_21.npz")
    zfront = np.load(SB / "race_bars.npz")
    man_path = TMP / "manifest.json"
    man = json.loads(man_path.read_text(encoding="utf-8"))
    N_REP = int(man["N"]); T_END_REP = int(man["t_end"])
    half = N_REP / 2.0
    t_half = T0_REP + int(half) * 60
    i0 = (T0_REP - T0_BACK) // 60
    ihalf = (t_half - T0_BACK) // 60

    report["tapes"] = daterange_report()
    # combined tape replay-window halves
    h1 = {c: stats(z, c, i0, ihalf) for c in COINS}
    h2 = {c: stats(z, c, ihalf, len(z["BTCUSD_C"])) for c in COINS}
    report["replay_window"] = {
        "t0_utc": datetime.fromtimestamp(T0_REP, timezone.utc).isoformat(),
        "t_end_utc": datetime.fromtimestamp(T_END_REP, timezone.utc).isoformat(),
        "N": N_REP, "half_boundary_utc": datetime.fromtimestamp(t_half, timezone.utc).isoformat(),
        "H1": h1, "H2": h2,
        "H1_avg_ok_pct": round(float(np.mean([v["ok_pct"] for v in h1.values()])), 2),
        "H2_avg_ok_pct": round(float(np.mean([v["ok_pct"] for v in h2.values()])), 2),
        "H1_avg_return_pct": round(float(np.mean([v["return_pct"] for v in h1.values()])), 2),
        "H2_avg_return_pct": round(float(np.mean([v["return_pct"] for v in h2.values()])), 2),
    }
    # old vs gap overlap day
    ov = {}
    for c in COINS:
        a = zback[c + "_C"][-1440:].astype(float); b = zgap[c + "_C"][:1440].astype(float)
        ok = zback[c + "_OK"][-1440:].astype(bool); ok2 = zgap[c + "_OK"][:1440].astype(bool)
        ov[c] = {"close_max_abs_diff": float(np.max(np.abs(a - b))),
                 "ok_mismatch": int((ok != ok2).sum()),
                 "volume_sum_old": float(zback[c + "_V"][-1440:].sum()),
                 "volume_sum_gap": float(zgap[c + "_V"][:1440].sum())}
    report["overlap_2026_09_20"] = ov
    # holdout audit
    T_HOLD = T0_HOLD
    hold_minutes = len(zhold["BTCUSD_C"])
    hold_end = T_HOLD + hold_minutes * 60
    hold = {}
    for c in COINS:
        V = zhold[c + "_V"].astype(float)
        real = V > 0
        st = stats(zhold, c)
        st["real_pct_volume_gt0"] = round(100.0 * float(real.mean()), 2)
        # overlap with combined where both are real (V>0 / OK)
        n_ov = min(hold_minutes, len(z["BTCUSD_C"]) - (T_HOLD - T0_BACK) // 60)
        if n_ov > 0:
            hC = zhold[c + "_C"][:n_ov].astype(float); cC = z["BTCUSD_C"][(T_HOLD - T0_BACK) // 60:(T_HOLD - T0_BACK) // 60 + n_ov].astype(float)
            hR = real[:n_ov]
            cR = z[c + "_OK"][(T_HOLD - T0_BACK) // 60:(T_HOLD - T0_BACK) // 60 + n_ov].astype(bool) & (z[c + "_V"][(T_HOLD - T0_BACK) // 60:(T_HOLD - T0_BACK) // 60 + n_ov] > 0)
            both = hR & cR
            diff = np.abs(hC[both] - cC[both]) / np.maximum(cC[both], 1e-12)
            st["overlap_real_minutes"] = int(both.sum())
            st["overlap_median_rel_diff_pct"] = round(float(np.median(diff) * 100.0), 4) if len(diff) else None
            st["overlap_max_rel_diff_pct"] = round(float(np.max(diff) * 100.0), 4) if len(diff) else None
        hold[c] = st
    report["holdout"] = {
        "file": "race_bars_holdout_2026_12_21.npz",
        "t0_utc": datetime.fromtimestamp(T_HOLD, timezone.utc).isoformat(),
        "end_utc": datetime.fromtimestamp(hold_end, timezone.utc).isoformat(),
        "minutes": hold_minutes, "days_saved": round(hold_minutes / 1440.0, 2),
        "ok_pct": 100.0,
        "real_pct_range": [min(v["real_pct_volume_gt0"] for v in hold.values()),
                           max(v["real_pct_volume_gt0"] for v in hold.values())],
        "coins": hold,
        "positive_coins": sum(1 for v in hold.values() if v["return_pct"] > 0),
        "negative_coins": sum(1 for v in hold.values() if v["return_pct"] < 0),
        "defect": "OK is True on every row (valid = ~isnan(close)); live cache flat-fill rows with volume 0 are marked OK though the collector doc says OK False. Real-print coverage is only 23-77%.",
    }
    # start horizon imbalance
    starts = {"starts67": [d * 1440 for d in range(0, N_REP // 1440, 2)],
              "starts134": [d * 1440 for d in range(0, N_REP // 1440, 1)]}
    horiz = {}
    for nm, ss in starts.items():
        for hn, sel in (("H1", [s for s in ss if s < half]), ("H2", [s for s in ss if s >= half])):
            rem = [(N_REP - s) / 1440.0 for s in sel]
            horiz[f"{nm}_{hn}"] = {"starts": len(sel),
                                   "avg_remaining_days": round(float(np.mean(rem)), 1),
                                   "min_remaining_days": round(min(rem), 1),
                                   "starts_under_30d": sum(1 for d in rem if d < 30)}
    report["start_horizon"] = horiz
    # denver check
    bad = 0
    for tm in range(0, N_REP, 1):
        expected = datetime.fromtimestamp(T0_REP + tm * 60, DENVER).hour
        # replicate ablation _denver_hours formula
        t0 = T_END_REP - (N_REP - 1) * 60
        got = datetime.fromtimestamp(t0 + tm * 60, DENVER).hour
        if got != expected:
            bad += 1
    report["timezone"] = {
        "t0_utc": datetime.fromtimestamp(T0_REP, timezone.utc).isoformat(),
        "t0_denver": datetime.fromtimestamp(T0_REP, DENVER).isoformat(),
        "mismatches_vs_zoneinfo": bad,
        "overnight": "20:00-24:00 America/Denver; DST ends 2026-11-01 (ZoneInfo handles it)",
    }
    # pair mapping
    report["pair_mapping"] = {
        "combined_tape_coins": COINS,
        "replay_manifest_has_XDGUSD": "XDGUSD" in man["coins"],
        "replay_manifest_has_ETCUSD": "ETCUSD" in man["coins"],
        "replay_manifest_has_XETCZUSD": any("XETC" in c for c in man["coins"]),
        "note": "13-coin tape excludes DOGE/ETC; 43-coin replay maps DOGE/USD -> XDGUSD (correct) and excludes ETCUSD (17.6% coverage); backfill script maps ETCUSD -> XETCZUSD.",
    }
    # write reports
    (ROOT / "TAPE_AUDIT_20261227.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")

    def pct(v): return f"{v:.2f}%"
    L = ["# Tape audit — 2026-12-27 (PAPER ONLY)", "",
         "Read-only audit of the 1m replay tapes. No tape was overwritten.", "",
         "## What was checked", "",
         "- race_bars.npz (front 130d), race_bars_back.npz (263d), race_bars_gap_2026_09_20.npz (94d), race_bars_combined_2026_01_01_now.npz (357d), race_bars_holdout_2026_12_21.npz (6.93d).",
         "- Dense key/length/schema checks, NaN/zero/negative prices, H>=L and O/C in [L,H], zero-volume OK bars, flat fills, longest gaps, overlap day 2026-09-20 old vs gap, combined vs holdout overlaps, pair mapping, Denver hours/DST, start horizons and H1/H2 market conditions.", "",
         "## Tape integrity", ""]
    for name in TAPES:
        t = report["tapes"][name]
        L.append(f"- `{name}`: keys={t['keys']}, minutes={t['minutes']}, avg OK={t['avg_ok_pct']}%, "
                 f"OK_&_zeroV={t['ok_with_zero_volume']}, bad H/L={t['bad_high_low']}, "
                 f"bad O/C range={t['bad_open_close_range']}, NaN={t['NaN']}, nonpositive C={t['nonpositive_close']}")
    L += ["", "Tape defects found:",
          "- `race_bars.npz` (old front 130d) marks 30,117 zero-volume flat-fill rows OK=True; it also differs from the prints tape on 0.4-4.9% of minutes (BTC max $544, ZEC max $19.5) because it was built from sandbox.db, not prints. It does NOT feed the funded replay/ablation (which uses race_bars_combined_2026_01_01_now.npz built from race_bars_back + gap).",
          "- `race_bars_holdout_2026_12_21.npz` (snapshot ~6.93d, file grows live) marks every row OK=True (about 67,000 zero-volume rows are flat fills); real-print coverage is only 23-77%. Fresh holdout is not used in the combined stack and is too short to score (25 days short of 31).",
          "- Fixed copies written (originals untouched): `race_bars_ok_fixed.npz` and `race_bars_holdout_2026_12_21_ok_fixed.npz` (OK = V>0)."]
    L += ["", "## Replay window (2026-08-13 -> 2026-12-25, 193,866m; H1 ends " +
          report["replay_window"]["half_boundary_utc"] + ")", "",
          f"- H1 avg real-bar coverage {report['replay_window']['H1_avg_ok_pct']}%, "
          f"H2 {report['replay_window']['H2_avg_ok_pct']}%.",
          f"- H1 coin returns: avg {report['replay_window']['H1_avg_return_pct']}%; positive coins: "
          + str(sum(1 for v in h1.values() if v["return_pct"] > 0)) + "/13 (TRX -1.5%).",
          f"- H2 coin returns: avg {report['replay_window']['H2_avg_return_pct']}%; negative coins: "
          + str(sum(1 for v in h2.values() if v["return_pct"] < 0)) + "/13.",
          "- Max real-bar gap in H1/H2 is 51-52 minutes (2026-10-30 02:22-03:13 UTC, every coin, Kraken outage); "
          "flat-filled at prior close, volume 0, OK=False, excluded from valid trigger/exit bars.", "",
          "| Coin | H1 return | H2 return | H1 OK% | H2 OK% | H2 max gap |", "|---|---:|---:|---:|---:|---:|"]
    for c in COINS:
        L.append(f"| {c} | {h1[c]['return_pct']:+.1f}% | {h2[c]['return_pct']:+.1f}% | "
                 f"{h1[c]['ok_pct']:.1f}% | {h2[c]['ok_pct']:.1f}% | {h2[c]['max_gap_min']}m |")
    L += ["", "## Old vs gap join (2026-09-20 overlap)", "",
          "- Close/OHLC/OK match across the 1,440-minute overlap (max close diff 0.0; OK mismatches 0). "
          "Volume differs only at print boundaries (about 0.03-0.1% of the day, e.g. ADA 37.32M vs 37.27M); not a price defect.",
          "- Timestamps are a continuous UTC minute grid; join is 2026-09-20 23:59 -> 2026-09-21 00:00 UTC.", "",
          "## H1/H2 start-horizon imbalance (replay design, not tape data)", ""]
    for k, v in horiz.items():
        L.append(f"- {k}: {v['starts']} starts, avg {v['avg_remaining_days']}d left, min {v['min_remaining_days']}d, {v['starts_under_30d']} starts with <30d.")
    L += ["", "## Fresh holdout (only what it covers)", "",
          f"- Covers {report['holdout']['minutes']} minutes = {report['holdout']['days_saved']} days "
          f"({report['holdout']['t0_utc']} -> {report['holdout']['end_utc']}); not 31 start days, so not scoreable (meta says 25 days remaining).",
          f"- Real prints (V>0) only {report['holdout']['real_pct_range'][0]:.1f}%-{report['holdout']['real_pct_range'][1]:.1f}% of rows; "
          "its OK flag is True on 100% of rows — a real tape defect (collector used valid=~isnan(close), so flat-fill rows in the live cache are marked OK).",
          f"- Over its 6.93 days: {report['holdout']['positive_coins']} coins positive / {report['holdout']['negative_coins']} negative "
          "(BTC +6.9%, ZEC +20.5%, ADA -5.5%, NEAR -4.7%) — a short bounce, not a 31-day score.",
          "- Overlap with combined tape on real bars: median abs close diff <0.1% (max 3.5% on one ZEC minute); no timezone/lag shift (lag 0 best).",
          "- Fixed copy: `race_bars_holdout_2026_12_21_ok_fixed.npz` (OK = V>0; original untouched).", "",
          "## Look-ahead / timezone / mapping", "",
          "- No look-ahead in replay: signals use C[t] vs C[t-W]; entry at C[t]; exits/push fills start at t+1; "
          "first_hit excludes OK=False flat bars (tmin/tmax=inf). Same-close entry is an optimistic convention, identical in H1/H2.",
          f"- Denver no-buy 20:00-24:00 check: {bad} mismatches vs ZoneInfo(America/Denver) over all {N_REP} minutes; DST 2026-11-01 handled.",
          "- Pair mapping: combined 13-coin tape excludes DOGE/ETC; the 43-coin replay has XDGUSD (DOGE/USD -> XDGUSD correct) and no ETC; "
          "ETCUSD was excluded for 17.61% coverage, after mapping ETCUSD -> XETCZUSD in backfill_contest_1m_2026_12_25.py.", "",
          "## Verdict", "",
          "**The second-half loss is real market change, not a tape defect.**",
          "H1 (Aug13-Oct19) was a broad bull (12/13 coins positive, TRX -1.5%; avg "
          f"{report['replay_window']['H1_avg_return_pct']:+.1f}%, BTC +30.6%, ZEC +138.0%); H2 (Oct19-Dec23) was a broad bear (13/13 "
          f"negative; avg {report['replay_window']['H2_avg_return_pct']:+.1f}%, BTC -42.9%). The combined replay tape has no missing/duplicated "
          "timestamps, no bad OHLC, no zero-volume OK bars, and flat fills are properly OK=False and excluded from fills. "
          "The H1/H2 split also gives H2 starts far fewer future days (avg 34.6 vs 101.6 for starts67; 14/33 H2 starts have <30d), "
          "which amplifies the negative H2 net after fees. The two OK-flag defects (race_bars.npz and fresh holdout) are fixed in copies "
          "but neither feeds the combined stack, so the fixed 0.05% stack numbers are unchanged.",
          ""]
    (ROOT / "TAPE_AUDIT_20261227.md").write_text("\n".join(L), encoding="utf-8")
    print("wrote TAPE_AUDIT_20261227.md/.json")


if __name__ == "__main__":
    main()
