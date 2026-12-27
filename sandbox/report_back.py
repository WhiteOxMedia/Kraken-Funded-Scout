"""Aggregate back-tape metrics for the registered rows, harmony_back and volscale."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import back_metrics as bm  # noqa: E402
import harmony as hy  # noqa: E402

SHIFTS = (0, 1, 2)
T1 = hy.unix("2026-09-21")


def shift_t0(s):
    return hy.unix("2026-01-01") + s * 86400.0


def load(path):
    p = HERE / path
    if not p.exists():
        return None
    return json.loads(p.read_text())


def row_from_entry(name, s, doc):
    r = doc["rows"][name]
    if "trades_compact" not in r:
        return None
    return r["trades_compact"]


def row_from_harmony(name, s, doc):
    if doc is None or name not in doc:
        return None
    r = doc[name]
    return r.get("trades_compact") if isinstance(r, dict) else None


def row_from_volscale(s, doc):
    if doc is None:
        return None
    return doc.get("trades_compact")


def collect():
    rows = {}
    entry_labels = {"control": "control", "wick1_pull0.3": "wick1_pull0.3",
                    "loss_wait_2h": "loss_wait_2h"}
    for key, label in entry_labels.items():
        per = {}
        for s in SHIFTS:
            doc = load(f"entry_back_s{s}.json")
            if doc:
                tr = row_from_entry(key, s, doc)
                if tr is not None:
                    per[s] = tr
        rows[label] = per
    h_labels = [("bookb_fee", "harmony Book B fee"),
                ("bookb_slip", "harmony Book B slip"),
                ("ladder_fee", "harmony ladder fee"),
                ("ladder_slip", "harmony ladder slip"),
                ("bench_fee", "harmony bench fee"),
                ("bench_slip", "harmony bench slip"),
                ("rule4_fee", "harmony rule4 fee"),
                ("rule4_slip", "harmony rule4 slip")]
    for key, label in h_labels:
        per = {}
        for s in SHIFTS:
            doc = load(f"harmony_back_shift{s}.json")
            if doc:
                tr = row_from_harmony(key, s, doc)
                if tr is not None:
                    per[s] = tr
        rows[label] = per
    per = {}
    for s in SHIFTS:
        doc = load(f"volscale_back_s{s}.json")
        if doc:
            tr = row_from_volscale(s, doc)
            if tr is not None:
                per[s] = tr
    rows["volscale best"] = per
    return rows


def fmt(v, nd=3):
    if v is None:
        return "-"
    return f"{v:+.{nd}f}" if isinstance(v, (int, float)) else str(v)


def main():
    rows = collect()
    for label, per in rows.items():
        if not per:
            print(f"\n## {label}: NO DATA")
            continue
        print(f"\n## {label}")
        finals = []
        passes = []
        for s in SHIFTS:
            if s not in per:
                print(f"  shift {s}: missing")
                continue
            t0 = shift_t0(s)
            tr = per[s]
            m = bm.evaluate(tr, t0, T1)
            finals.append(m["final_100"])
            passes.append(bool(m["pass_checks"]["passed"]))
            top = m.get("top_coin")
            top_share = m.get("top_coin_share_pct")
            gross_share = m.get("top_coin_gross_share_pct")
            print(f"  s{s}: n={m['n']} mean_ret%={fmt(m['mean_return_pct'])} "
                  f"median_final={m['final_100']:.2f} "
                  f"h1={fmt(m['h1_mean'])} h2={fmt(m['h2_mean'])} "
                  f"h1n={m['h1_n']} h2n={m['h2_n']} "
                  f"top={top} share={fmt(top_share,1)} gross_share={fmt(gross_share,1)} "
                  f"pass={m['pass_checks']['passed']} "
                  f"checks={m['pass_checks']}")
        # pooled across shifts (all trades from all available shifts)
        alltr = [t for s in SHIFTS for t in per.get(s, [])]
        if alltr:
            t0 = shift_t0(0)
            m = bm.evaluate(alltr, t0, T1)
            med_final = float(np.median(finals)) if finals else None
            print(f"  POOLED: n={m['n']} mean_ret%={fmt(m['mean_return_pct'])} "
                  f"median_shift_final={fmt(med_final,2)} "
                  f"runs_above_start={sum(1 for f in finals if f > 100)}/{len(finals)} "
                  f"final100={[round(f,2) for f in finals]} "
                  f"h1={fmt(m['h1_mean'])} h2={fmt(m['h2_mean'])} "
                  f"top={m.get('top_coin')} share={fmt(m.get('top_coin_share_pct'),1)} "
                  f"gross_share={fmt(m.get('top_coin_gross_share_pct'),1)} "
                  f"best_month={m.get('best_month')} month_share={fmt(m.get('best_month_share_pct'),1)} "
                  f"checks={m['pass_checks']} pass_shifts={sum(passes)}/{len(passes)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
