"""Compare twin push entries with real live push and contest trade records.

Read-only over the twin cache meta, scout_alert_times.jsonl and contest_trades.jsonl.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import statistics
from pathlib import Path

SB = Path(__file__).resolve().parent
LIVE = Path(r"C:/Users/birds/Workspace/kraken_scout")
META = SB / "paper_twin_2026_12_29_cache_meta.json"
ALERTS = LIVE / "scout_alert_times.jsonl"
TRADES = LIVE / "contest_trades.jsonl"
OUT = SB / "paper_twin_2026_12_29_push_vs_live.json"


def ep(ts: str) -> float:
    return dt.datetime.fromisoformat(ts).timestamp()


def utc(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def minute(ts: float) -> int:
    return int(ts // 60 * 60)


def load_jsonl(path: Path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows


def match(real_rows, twin_rows, price_key):
    """Greedy match per (pair, minute), closest price first."""
    by_key_real = collections.defaultdict(list)
    by_key_twin = collections.defaultdict(list)
    for r in real_rows:
        by_key_real[(r["pair"], r["minute"])].append(r)
    for t in twin_rows:
        by_key_twin[(t["pair"], t["minute"])].append(t)
    matches = []
    for key in sorted(set(by_key_real) | set(by_key_twin)):
        rlist = list(by_key_real.get(key) or [])
        tlist = list(by_key_twin.get(key) or [])
        used_t = set()
        for r in rlist:
            best = None
            best_d = None
            for i, t in enumerate(tlist):
                if i in used_t:
                    continue
                d = abs(float(t["price"]) - float(r["price"]))
                if best is None or d < best_d:
                    best = i
                    best_d = d
            if best is not None:
                used_t.add(best)
                matches.append((r, tlist[best]))
    matched_real_ids = {id(r) for r, _ in matches}
    matched_twin_ids = {id(t) for _, t in matches}
    missed = [r for r in real_rows if id(r) not in matched_real_ids]
    invented = [t for t in twin_rows if id(t) not in matched_twin_ids]
    return matches, missed, invented


def describe(matches, real_rows, twin_rows, missed, invented, id_key):
    minute_deltas = []
    price_rel = []
    for r, t in matches:
        minute_deltas.append((t["minute"] - r["minute"]) // 60)
        price_rel.append((t["price"] / r["price"] - 1.0) * 100.0)
    out = {
        "real_count": len(real_rows),
        "twin_count": len(twin_rows),
        "matched_count": len(matches),
        "real_missed_by_twin": len(missed),
        "twin_invented_vs_real": len(invented),
        "matched_exact_minute": sum(1 for d in minute_deltas if d == 0),
        "matched_within_1_minute": sum(1 for d in minute_deltas if abs(d) <= 1),
        "minute_delta_twin_minus_real": {
            "mean": round(statistics.mean(minute_deltas), 3) if minute_deltas else None,
            "median": round(statistics.median(minute_deltas), 3) if minute_deltas else None,
            "min": min(minute_deltas) if minute_deltas else None,
            "max": max(minute_deltas) if minute_deltas else None,
        },
        "price_abs_diff_pct": {
            "mean": round(statistics.mean(abs(x) for x in price_rel), 5) if price_rel else None,
            "median": round(statistics.median(abs(x) for x in price_rel), 5) if price_rel else None,
            "max": round(max(abs(x) for x in price_rel), 5) if price_rel else None,
        },
        "matched_minute_delta_hist": dict(sorted(collections.Counter(minute_deltas).items())),
        "missed_real_by_day": dict(sorted(collections.Counter(r["day"] for r in missed).items())),
        "missed_real_by_coin": dict(collections.Counter(r["coin"] for r in missed).most_common()),
        "invented_twin_by_day": dict(sorted(collections.Counter(t["day"] for t in invented).items())),
        "invented_twin_by_coin": dict(collections.Counter(t["coin"] for t in invented).most_common()),
        "matched_by_day": dict(sorted(collections.Counter(r["day"] for r, _ in matches).items())),
        "real_by_day": dict(sorted(collections.Counter(r["day"] for r in real_rows).items())),
        "twin_by_day": dict(sorted(collections.Counter(t["day"] for t in twin_rows).items())),
    }
    return out


def nearest_same_coin_gap(rows_from, rows_to):
    """For each row in rows_from, nearest same-coin push minute in rows_to."""
    by = collections.defaultdict(list)
    for t in rows_to:
        by[t["pair"]].append(t["minute"])
    for v in by.values():
        v.sort()
    gaps = []
    no_coin = 0
    for r in rows_from:
        arr = by.get(r["pair"]) or []
        if not arr:
            no_coin += 1
            continue
        import bisect
        pts = r["minute"]
        i = bisect.bisect_left(arr, pts)
        cand = [arr[j] for j in (i - 1, i) if 0 <= j < len(arr)]
        if cand:
            gaps.append(abs(min(cand, key=lambda x: abs(x - pts)) - pts) / 60.0)
    return {
        "rows": len(rows_from),
        "no_same_coin_in_other_set": no_coin,
        "with_same_coin": len(gaps),
        "within_1_min": sum(1 for x in gaps if x <= 1),
        "within_5_min": sum(1 for x in gaps if x <= 5),
        "within_30_min": sum(1 for x in gaps if x <= 30),
        "within_60_min": sum(1 for x in gaps if x <= 60),
        "min_abs_minutes": round(min(gaps), 3) if gaps else None,
        "median_abs_minutes": round(statistics.median(gaps), 3) if gaps else None,
    }


def main():
    meta = json.loads(META.read_text(encoding="utf-8"))
    start = int(meta["START_TS"])
    tape_end = start + int(meta["N0"]) * 60
    alerts = load_jsonl(ALERTS)
    all_alert_popups = [ep(r["popup_ts"]) for r in alerts if r.get("popup_ts")]
    cov_start = minute(min(all_alert_popups))
    print("coverage UTC", utc(cov_start), "to", utc(tape_end))
    print("twin entry_model", meta.get("entry_model"), "push events", meta.get("push_events"))

    real_pushes = []
    for r in alerts:
        if r.get("outcome") != "pushed" or not r.get("push_ts"):
            continue
        pts = ep(r["push_ts"])
        if not (cov_start <= pts < tape_end):
            continue
        real_pushes.append({
            "pair": str(r.get("pair") or "").upper(),
            "coin": str(r.get("coin") or "").upper(),
            "popup_ts": ep(r["popup_ts"]) if r.get("popup_ts") else None,
            "push_ts": pts,
            "minute": minute(pts),
            "day": dt.datetime.fromtimestamp(pts, dt.timezone.utc).date().isoformat(),
            "price": float(r.get("push_price")),
            "pick_price": float(r.get("pick_price") or 0.0),
            "needed_pct": float(r.get("needed_pct") or 0.0),
        })

    twin = []
    for r in meta.get("push_records") or []:
        if r.get("outcome") != "pushed":
            continue
        pts = float(r["push_ts"])
        pick_ts = float(r["pick_ts"])
        if not (cov_start <= pick_ts and pts < tape_end):
            continue
        twin.append({
            "pair": str(r["pair"]).upper(),
            "coin": str(r["pair"]).split("/")[0].upper(),
            "popup_ts": pick_ts,
            "push_ts": pts,
            "minute": minute(pts),
            "day": dt.datetime.fromtimestamp(pts, dt.timezone.utc).date().isoformat(),
            "price": float(r["push_price"]),
            "pick_price": float(r["pick_price"]),
            "needed_pct": float(r["needed_pct"]),
        })

    matches, missed, invented = match(real_pushes, twin, "price")
    alerts_summary = describe(matches, real_pushes, twin, missed, invented, "pair")
    alerts_summary["nearest_same_coin_gap_real_to_twin"] = nearest_same_coin_gap(real_pushes, twin)
    alerts_summary["nearest_same_coin_gap_twin_to_real"] = nearest_same_coin_gap(twin, real_pushes)

    # Contest trade records with push fields, same coverage window.
    # Real entry price is "entry" (note: real fills unknown; entry and exit are
    # racer push prices). "push_price" on racer_live rows can be a later value.
    trades = load_jsonl(TRADES)
    real_trades = []
    seen = set()
    trade_by_source = collections.defaultdict(list)
    for r in trades:
        if not r.get("push_ts"):
            continue
        pts = ep(r["push_ts"])
        if not (cov_start <= pts < tape_end):
            continue
        pair = str(r.get("pair") or "").upper()
        key = (pair, minute(pts))
        # A push can appear on more than one exit row; keep one unique push.
        if key in seen:
            continue
        seen.add(key)
        row = {
            "pair": pair,
            "coin": pair.split("/")[0],
            "source": str(r.get("entry_source") or ""),
            "popup_ts": ep(r["popup_ts"]) if r.get("popup_ts") else None,
            "push_ts": pts,
            "minute": minute(pts),
            "day": dt.datetime.fromtimestamp(pts, dt.timezone.utc).date().isoformat(),
            "price": float(r.get("entry") or r.get("push_price")),
            "pick_price": float(r.get("pick_price") or 0.0),
            "needed_pct": None,
        }
        real_trades.append(row)
        trade_by_source[row["source"]].append(row)
    tmatches, tmissed, tinvented = match(real_trades, twin, "price")
    trades_summary = describe(tmatches, real_trades, twin, tmissed, tinvented, "pair")
    trades_by_source = {}
    for src, rows in sorted(trade_by_source.items()):
        sm, smissed, sinv = match(rows, twin, "price")
        trades_by_source[src] = describe(sm, rows, twin, smissed, sinv, "pair")
        trades_by_source[src]["matched_rows"] = [
            {"pair": r["pair"], "push_utc": utc(r["push_ts"]),
             "real_price": r["price"], "twin_price": t["price"],
             "price_diff_pct": round((t["price"] / r["price"] - 1.0) * 100.0, 5)}
            for r, t in sm[:20]
        ]
    trades_summary["by_entry_source"] = trades_by_source

    # How many real alert pushes show up as contest trade records.
    trade_keys = {(r["pair"], r["minute"]) for r in real_trades}
    alert_as_trade = sum(1 for r in real_pushes if (r["pair"], r["minute"]) in trade_keys)
    alert_not_trade = [r for r in real_pushes if (r["pair"], r["minute"]) not in trade_keys]

    # Real pushes grouped by needed_pct versus twin gate.
    by_need = {}
    for need in sorted({r["needed_pct"] for r in real_pushes}):
        rsub = [r for r in real_pushes if r["needed_pct"] == need]
        msub = [(r, t) for r, t in matches if r["needed_pct"] == need]
        msub_set = {id(r) for r, _ in msub}
        by_need[str(need)] = {
            "real": len(rsub),
            "matched": len(msub),
            "missed": sum(1 for r in rsub if id(r) not in msub_set),
        }

    out = {
        "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "coverage_utc": {"start": utc(cov_start), "end": utc(tape_end)},
        "tape_window_check": {"start": utc(start), "end": utc(tape_end), "push_events_all_tape": meta.get("push_events")},
        "twin_entry_model": meta.get("entry_model"),
        "real_alert_pushes_vs_twin_candidates": alerts_summary,
        "real_contest_trade_pushes_vs_twin_candidates": trades_summary,
        "real_alert_pushes_found_in_contest_trades": alert_as_trade,
        "real_alert_pushes_not_in_contest_trades": len(alert_not_trade),
        "real_alert_pushes_by_needed_pct": by_need,
        "sample_missed_real": [
            {"pair": r["pair"], "push_utc": utc(r["push_ts"]), "price": r["price"],
             "needed_pct": r["needed_pct"]}
            for r in missed[:25]
        ],
        "sample_invented_twin": [
            {"pair": t["pair"], "push_utc": utc(t["push_ts"]), "price": t["price"],
             "pick_utc": utc(t["popup_ts"]), "needed_pct": t["needed_pct"]}
            for t in invented[:25]
        ],
        "paper": True, "sent": False, "phone_push": False,
    }
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out["real_alert_pushes_vs_twin_candidates"], indent=1))
    print("--- contest trade pushes vs twin ---")
    print(json.dumps(out["real_contest_trade_pushes_vs_twin_candidates"], indent=1))
    print("--- alert in trades / not in trades ---", alert_as_trade, len(alert_not_trade))
    print("--- by needed pct ---", json.dumps(by_need))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
