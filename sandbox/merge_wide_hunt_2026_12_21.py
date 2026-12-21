"""Merge retried wide-hunt pairs into the main result and rebuild reports."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import scout_path_wide_hunt_2026_12_21 as wh

HERE = Path(__file__).resolve().parent
MAIN = wh.OUT_JSON
RETRY = HERE / "scout_path_wide_hunt_retry.json"


def main():
    doc = json.loads(MAIN.read_text(encoding="utf-8"))
    retry = json.loads(RETRY.read_text(encoding="utf-8"))
    pairs = dict(doc.get("pairs") or {})
    replaced = []
    for key, res in retry.get("pairs", {}).items():
        if "error" in res:
            print("retry still error", key, res["error"])
            continue
        pairs[key] = res
        replaced.append(key)
    doc["pairs"] = pairs
    order = [f"{c}|{f}" for c in doc["eligible_coins"] for f in ("hump", "dip")]
    doc["pairs_ordered"] = {k: pairs.get(k) for k in order}
    doc["pairs"] = doc["pairs_ordered"]
    doc["survivors"] = [
        {"coin": r["coin"], "family": r["family"],
         "variant": r["selected"]["variant"],
         "tune": r["selected"]["tune"], "test": r["selected"]["test"],
         "shuffle_max": r["selected"]["shuffle_max"],
         "stage": r["selected_stage"]}
        for r in pairs.values()
        if "error" not in r and r.get("survivor")
    ]
    doc["finished_at"] = retry.get("finished_at") or datetime.now(timezone.utc).isoformat(timespec="seconds")
    doc["elapsed_s"] = round(float(doc.get("elapsed_s") or 0) + float(retry.get("elapsed_s") or 0), 1)
    doc["versions_after"] = retry.get("versions_after") or doc.get("versions_after")
    doc["retry"] = {
        "coins": ["PENGUUSD", "PUMPUSD"],
        "families": ["hump", "dip"],
        "reason": "First run hit a transient PermissionError reading live contest_watch.json.",
        "replaced_pairs": replaced,
        "retry_errors": [k for k, r in retry.get("pairs", {}).items() if "error" in r],
        "retry_elapsed_s": retry.get("elapsed_s"),
    }
    doc["changed_code_files"] = [
        k for k in (doc.get("versions_before") or {})
        if (doc.get("versions_before") or {}).get(k, {}).get("sha256")
        != (doc.get("versions_after") or {}).get(k, {}).get("sha256")
    ]
    MAIN.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    wh.OUT_MD.write_text(wh.build_report(doc), encoding="utf-8")
    with open(wh.PROOF_LOG, "w", encoding="utf-8") as fh:
        fh.write(f"# Wide watch-list hunt proof — {doc['generated_at']}\n")
        fh.write(f"Contest coins: {len(doc['contest_coins'])}; "
                 f"eligible tested: {len(doc['eligible_coins'])}; "
                 f"dropped: {len(doc['dropped_coins'])}\n")
        fh.write("Eligible: " + ", ".join(doc["eligible_coins"]) + "\n")
        fh.write("Dropped: " + ", ".join(d["coin"] for d in doc["dropped_coins"]) + "\n")
        fh.write(f"Tasks: {len(doc['pairs'])}; shuffles: {doc.get('shuffle_runs')}; "
                 f"elapsed_s: {doc['elapsed_s']}\n")
        fh.write(f"Retry: {json.dumps(doc['retry'])}\n\n")
        for key, r in doc["pairs"].items():
            if "error" in r:
                fh.write(f"{key} ERROR {r['error']}\n")
                continue
            s = r["selected"]
            v = s["variant"]
            fh.write(f"{key} survivor={r['survivor']} stage={r['selected_stage']} "
                     f"push={v['push_usd']} window={v['window_cap_min']} "
                     f"trail={v['trail_mode']} conf={v['conf_threshold']} "
                     f"tune={s['tune']['net']}({s['tune']['n']}) "
                     f"test={s['test']['net']}({s['test']['n']}) "
                     f"shuffle_max={s['shuffle_max']} "
                     f"gates={json.dumps(s['gates'])} "
                     f"fail={r.get('failure_reasons')}\n")
    print("merged", replaced)
    print("pairs", len(doc["pairs"]), "survivors", len(doc["survivors"]))
    print("errors", [(k, r.get("error")) for k, r in doc["pairs"].items() if r and "error" in r])


if __name__ == "__main__":
    main()
