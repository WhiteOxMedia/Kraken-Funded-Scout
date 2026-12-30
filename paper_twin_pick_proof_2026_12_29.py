"""Pick-level proof for the twin against all real live pick records."""
from __future__ import annotations

import collections
import datetime as dt
import json
import re
import statistics
from pathlib import Path

SB = Path(__file__).resolve().parent
SC = Path(r"C:/Users/birds/Workspace/kraken_scout")
META = json.loads((SB / "paper_twin_2026_12_29_cache_meta.json").read_text(encoding="utf-8"))
OUT = SB / "paper_twin_pick_proof_2026_12_29.json"

LOCAL_MST = dt.timezone(dt.timedelta(hours=-7))


def ep(t):
    return dt.datetime.fromisoformat(t).timestamp()


def utc(ts):
    return dt.datetime.fromtimestamp(float(ts), dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


START = int(META["START_TS"])
N0 = int(META["N0"])
END = START + N0 * 60

# ── load real pick records ───────────────────────────────────────────────
import sys
sys.path.insert(0, str(SB))
import paper_extension_bootstrap_liverule_2026_12_29 as lr
COINS = set(lr.COINS)


def db_of(coin):
    coin = str(coin).upper()
    return "XDGUSD" if coin == "DOGE" else coin + "USD"


def pair_of(coin):
    coin = str(coin).upper()
    return "DOGE/USD" if coin == "DOGE" else coin + "/USD"


# Alert journal
alerts = [json.loads(l) for l in (SC / "scout_alert_times.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
alert_pops = [r for r in alerts if r.get("popup_ts")]
alert_live = []
alert_times = collections.defaultdict(list)
for r in alert_pops:
    ts = ep(r["popup_ts"])
    coin = str(r.get("coin") or r.get("pair", "").split("/")[0]).upper()
    if START <= ts < END and db_of(coin) in COINS:
        alert_live.append({
            "pair": r["pair"].upper(), "coin": coin, "pick_ts": ts,
            "source": "live_scout_alert_times", "raw": r,
        })
        alert_times[coin].append(ts)

# Pre-hold scanner BUY popups
popups = [json.loads(l) for l in (SC / "popups.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]
pop_cutoff = dt.datetime(2026, 11, 25, 0, 0, tzinfo=LOCAL_MST).timestamp()
pre_live = []
pre_unsupported = []
pre_total = 0
for r in popups:
    if r.get("kind") != "BUY" or not str(r.get("title") or "").startswith("🟢 BUY"):
        continue
    ts = ep(r["ts"])
    if ts >= pop_cutoff:
        continue
    m = re.match(r"^🟢 BUY ([A-Z0-9]+)", r["title"])
    if not m:
        continue
    pre_total += 1
    coin = m.group(1)
    if db_of(coin) not in COINS:
        pre_unsupported.append({"coin": coin, "ts_utc": utc(ts)})
        continue
    if START <= ts < END:
        pre_live.append({
            "pair": pair_of(coin), "coin": coin, "pick_ts": ts,
            "source": "live_popups_pre_hold", "raw": r,
        })

# Scanner log BUY NOW HELD picks (Dec 16..29 logs)
log_live = []
log_all = 0
log_dup = 0
log_after_tape = 0
log_in_tape_ts = []
for fn in sorted(SC.glob("scanner.log.2026-12-*")):
    mday = re.search(r"(\d{4}-\d{2}-\d{2})$", fn.name)
    if not mday:
        continue
    day_s = mday.group(1)
    for line in fn.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "BUY NOW HELD" not in line:
            continue
        mm = re.search(r"^(\d\d):(\d\d) (AM|PM).*BUY NOW HELD.*?: ([A-Z0-9]+)/USD", line)
        if not mm:
            continue
        h = int(mm.group(1)) % 12 + (12 if mm.group(3) == "PM" else 0)
        ts = dt.datetime.fromisoformat(f"{day_s}T{h:02d}:{mm.group(2)}:00").replace(tzinfo=LOCAL_MST).timestamp()
        coin = mm.group(4).upper()
        if db_of(coin) not in COINS:
            continue
        log_all += 1
        if ts >= END:
            log_after_tape += 1
            continue
        if ts < START:
            continue
        log_in_tape_ts.append(ts)
        if any(abs(ts - a) <= 300 for a in (alert_times.get(coin) or [])):
            log_dup += 1
            continue
        log_live.append({
            "pair": pair_of(coin), "coin": coin, "pick_ts": ts,
            "source": "scanner_log_buy_now_held", "raw": None,
        })

live_all = pre_live + log_live + alert_live

# Twin records from the cache overlay
twin_all = [r for r in META["push_records"]
            if r.get("source") in ("live_popups_pre_hold", "scanner_log_buy_now_held",
                                   "live_scout_alert_times")]

L = collections.defaultdict(list)
T = collections.defaultdict(list)
for r in live_all:
    L[(r["pair"].upper(), int(r["pick_ts"] // 60 * 60), r["source"])].append(r)
for r in twin_all:
    T[(r["pair"].upper(), int(r["pick_ts"]), r["source"])].append(r)

matched_picks = []
missed_picks = []
invented_picks = []
for k in sorted(set(L) | set(T)):
    rl = L.get(k) or []
    tl = T.get(k) or []
    n = min(len(rl), len(tl))
    matched_picks.extend((rl[i], tl[i]) for i in range(n))
    missed_picks.extend(rl[n:])
    invented_picks.extend(tl[n:])

by_source = {}
for src in ("live_popups_pre_hold", "scanner_log_buy_now_held", "live_scout_alert_times"):
    lsrc = [r for r in live_all if r["source"] == src]
    tsrc = [r for r in twin_all if r["source"] == src]
    by_source[src] = {
        "real": len(lsrc),
        "twin": len(tsrc),
        "matched": sum(1 for r, _ in matched_picks if r["source"] == src),
        "missed": sum(1 for r in missed_picks if r["source"] == src),
        "invented": sum(1 for r in invented_picks if r["source"] == src),
        "pick_utc_min": utc(min((r["pick_ts"] for r in lsrc), default=0)) if lsrc else None,
        "pick_utc_max": utc(max((r["pick_ts"] for r in lsrc), default=0)) if lsrc else None,
    }

# ── push replay on the exact alert-journal picks (only window with threshold) ─
alert_cov_start = int(min(r["pick_ts"] for r in alert_live) // 60 * 60)
live_alert = [r["raw"] for r in alert_live]
twin_alert = [r for r in twin_all if r["source"] == "live_scout_alert_times"]
LA = collections.defaultdict(list)
TA = collections.defaultdict(list)
for r in live_alert:
    LA[(r["pair"].upper(), int(ep(r["popup_ts"]) // 60 * 60))].append(r)
for r in twin_alert:
    TA[(r["pair"].upper(), int(r["pick_ts"]))].append(r)

real_p = []
real_u = []
push_matched = []
push_missed = []
extra_pushes = []
for k, rl in LA.items():
    tl = TA.get(k) or []
    rl_sorted = sorted(rl, key=lambda r: ep(r["push_ts"]) if r.get("push_ts") else 9e18)
    for i, r in enumerate(rl_sorted):
        t = tl[i] if i < len(tl) else None
        if r.get("outcome") == "pushed":
            real_p.append(r)
            if t and t.get("outcome") == "pushed":
                delta = int(t["push_ts"] // 60) - int(ep(r["push_ts"]) // 60)
                price_pct = (float(t["push_price"]) / float(r["push_price"]) - 1.0) * 100.0
                push_matched.append((r, t, delta, price_pct))
            else:
                push_missed.append((r, t))
        else:
            real_u.append(r)
            if t and t.get("outcome") == "pushed":
                extra_pushes.append((r, t))

deltas = [d for _, _, d, _ in push_matched]
price_pct = [abs(p) for _, _, _, p in push_matched]
missed_detail = [{
    "pair": r["pair"],
    "popup_utc": utc(ep(r["popup_ts"])),
    "real_push_utc": utc(ep(r["push_ts"])),
    "popup_to_push_seconds": round(ep(r["push_ts"]) - ep(r["popup_ts"]), 3),
    "needed_pct": r.get("needed_pct"),
    "twin_outcome": (t or {}).get("outcome"),
    "reason": ("real push happened in the same minute as the popup; twin push search starts "
               "at the next 1m bar and tape never re-triggered inside TTL" if t else "no twin pick record"),
} for r, t in push_missed]
extra_detail = [{
    "pair": r["pair"],
    "popup_utc": utc(ep(r["popup_ts"])),
    "needed_pct": r.get("needed_pct"),
    "twin_push_utc": utc(t["push_ts"]),
    "twin_push_price": round(float(t["push_price"]), 8),
    "reason": "real live pick stayed unfilled; twin tape bar high crossed the trigger",
} for r, t in extra_pushes]

# Contest trades: unique pushes in the alert journal window.
trades = [json.loads(l) for l in (SC / "contest_trades.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
seen = set()
trade_rows = []
for r in trades:
    if not r.get("push_ts"):
        continue
    pts = ep(r["push_ts"])
    if not (alert_cov_start <= pts < END):
        continue
    key = (str(r.get("pair") or "").upper(), int(pts // 60))
    if key in seen:
        continue
    seen.add(key)
    trade_rows.append(r)
by_source_trades = {}
for src in sorted({str(r.get("entry_source") or "") for r in trade_rows}):
    sub = [r for r in trade_rows if str(r.get("entry_source") or "") == src]
    by_source_trades[src] = {"unique_pushes": len(sub)}
sim_trades = [r for r in trade_rows if r.get("entry_source") == "signal_simulation"]
sim_matched = 0
for r in sim_trades:
    if not r.get("popup_ts"):
        continue
    k = (r["pair"].upper(), int(ep(r["popup_ts"]) // 60 * 60))
    tl = TA.get(k) or []
    if any(t.get("outcome") == "pushed" and int(t["push_ts"] // 60) == int(ep(r["push_ts"]) // 60) for t in tl):
        sim_matched += 1
if "signal_simulation" in by_source_trades:
    by_source_trades["signal_simulation"]["matched_twin_exact_minute"] = sim_matched
if "racer_live_push_price" in by_source_trades:
    by_source_trades["racer_live_push_price"]["note"] = (
        "Separate racer_live thrust/hump entries, not scanner alert popups; twin pick map "
        "follows scanner alerts, so these are outside the pick overlay."
    )

# Record inventory (all real pick/decision records found)
gate_rows = [json.loads(l) for l in (SC / "contest_gate_log.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]
sim_all = [r for r in trades if r.get("entry_source") == "signal_simulation"]
sim_pops = [r for r in sim_all if r.get("popup_ts")]
sim_pops_in_tape = [r for r in sim_pops if START <= ep(r["popup_ts"]) < END]
inventory = [
    {
        "record": "scout_alert_times.jsonl",
        "rows": len(alerts),
        "rows_in_tape": len(alert_live),
        "range_utc": [utc(min(ep(r["popup_ts"]) for r in alert_pops)), utc(max(ep(r["popup_ts"]) for r in alert_pops))],
        "kind": "pick + push journal (exact pick_ts, pick_price, needed_pct)",
    },
    {
        "record": "popups.jsonl scanner BUY popups pre-hold",
        "rows": pre_total,
        "rows_in_tape": len(pre_live),
        "range_utc": [utc(min(ep(r["ts"]) for r in popups if r.get("kind") == "BUY" and str(r.get("title", "")).startswith("🟢 BUY") and ep(r["ts"]) < pop_cutoff)),
                      utc(max(ep(r["ts"]) for r in popups if r.get("kind") == "BUY" and str(r.get("title", "")).startswith("🟢 BUY") and ep(r["ts"]) < pop_cutoff))],
        "kind": "pick (immediate BUY popup before Nov 25 hold); no push threshold recorded",
        "unsupported_coins": len(pre_unsupported),
    },
    {
        "record": "popups.jsonl scanner BUY popups after Nov 25 hold",
        "rows": sum(1 for r in popups if r.get("kind") == "BUY" and str(r.get("title", "")).startswith("🟢 BUY") and ep(r["ts"]) >= pop_cutoff),
        "kind": "popup/push qualification ledger (hold hides popups until push figure) — not a complete pick set",
    },
    {
        "record": "scanner.log.2026-12-16..29 BUY NOW HELD",
        "rows": log_all,
        "rows_in_tape": log_all - log_after_tape,
        "rows_added_after_alert_dedupe": len(log_live),
        "duplicates_of_alert_within_300s": log_dup,
        "rows_after_tape_end": log_after_tape,
        "range_utc": [utc(min(log_in_tape_ts)), utc(max(log_in_tape_ts))],
        "added_range_utc": [utc(min(r["pick_ts"] for r in log_live)), utc(max(r["pick_ts"] for r in log_live))],
        "kind": "real scanner picks at minute resolution; push threshold not recorded before Dec 27",
    },
    {
        "record": "contest_gate_log.jsonl",
        "rows": len(gate_rows),
        "range_utc": [utc(min(ep(r["ts"]) for r in gate_rows)), utc(max(ep(r["ts"]) for r in gate_rows))],
        "kind": "breakout gate decision journal (routes standard/champion/mover-bridge), not a complete pick set; days Nov 15 and Dec 21-30 only",
    },
    {
        "record": "contest_trades.jsonl signal_simulation",
        "rows": len(sim_all),
        "rows_with_popup_ts": len(sim_pops),
        "rows_with_popup_ts_in_tape": len(sim_pops_in_tape),
        "popup_ts_range_utc": [utc(min(ep(r["popup_ts"]) for r in sim_pops)), utc(max(ep(r["popup_ts"]) for r in sim_pops))],
        "kind": "trade rows; only Dec 27+ rows carry popup_ts/pick_price; earlier rows have push_ts only",
    },
]

out = {
    "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    "coverage": {
        "tape_start_utc": utc(START), "tape_end_utc": utc(END),
        "covered_segments": [
            {
                "name": "pre_hold_popups",
                "start_utc": utc(min(r["pick_ts"] for r in pre_live)),
                "end_utc": utc(max(r["pick_ts"] for r in pre_live)),
                "picks": len(pre_live),
            },
            {
                "name": "scanner_logs_and_alert_journal",
                "start_utc": utc(min(r["pick_ts"] for r in (log_live + alert_live))),
                "end_utc": utc(max(r["pick_ts"] for r in (log_live + alert_live))),
                "picks": len(log_live) + len(alert_live),
            },
        ],
        "uncovered_gap_utc": ["2026-11-25 02:50:00 UTC", "2026-12-17 16:30:00 UTC"],
        "uncovered_reason": ("Scout Pro hold (Nov 25) hid BUY popups until the push figure; "
                             "scanner.log rotation only reaches Dec 16 (zero picks Dec 16); "
                             "no complete pick journal exists for Nov 25-Dec 16."),
        "before_first_record": "Tape starts 2026-08-13; no real pick record before 2026-09-21 21:08:40 UTC. Must be cut from any proven window.",
    },
    "record_inventory": inventory,
    "excluded_real_popups": pre_unsupported,
    "pick_source": META.get("pick_source"),
    "live_pick_overlay": META.get("live_pick_overlay"),
    "pick_set": {
        "real_popups": len(live_all),
        "twin_picks": len(twin_all),
        "matched_picks_exact_coin_and_minute": len(matched_picks),
        "distinct_pair_minute_keys": len(set((k[0], k[1]) for k in L) & set((k[0], k[1]) for k in T)),
        "missed_real_picks": len(missed_picks),
        "invented_twin_picks": len(invented_picks),
        "pick_multiset_equal": collections.Counter(
            (r["pair"].upper(), int(r["pick_ts"] // 60 * 60), r["source"]) for r in live_all
        ) == collections.Counter(
            (r["pair"].upper(), int(r["pick_ts"]), r["source"]) for r in twin_all
        ),
        "by_source": by_source,
    },
    "push_replay_on_same_picks": {
        "window_utc": [utc(alert_cov_start), utc(END)],
        "note": ("Only the alert journal (Dec 27+) records pick_price and needed_pct. "
                 "Pre-Dec-27 pick records are pick-level only; no push threshold was journaled."),
        "real_pushed": len(real_p),
        "real_unfilled": len(real_u),
        "twin_pushed_on_real_pushed": len(push_matched),
        "real_pushed_missed_by_twin": len(push_missed),
        "twin_pushed_on_real_unfilled_extra": len(extra_pushes),
        "matched_exact_minute": sum(1 for d in deltas if d == 0),
        "matched_within_1_minute": sum(1 for d in deltas if abs(d) <= 1),
        "minute_delta_twin_minus_real": {
            "median": statistics.median(deltas) if deltas else None,
            "mean": round(statistics.mean(deltas), 3) if deltas else None,
            "min": min(deltas) if deltas else None,
            "max": max(deltas) if deltas else None,
            "hist": dict(sorted(collections.Counter(deltas).items())),
        },
        "price_abs_diff_pct": {
            "median": round(statistics.median(price_pct), 5) if price_pct else None,
            "mean": round(statistics.mean(price_pct), 5) if price_pct else None,
            "max": round(max(price_pct), 5) if price_pct else None,
        },
        "top_price_gaps": [{
            "pair": r["pair"],
            "popup_utc": utc(ep(r["popup_ts"])),
            "real_push_price": float(r["push_price"]),
            "twin_push_price": round(float(t["push_price"]), 8),
            "price_diff_pct": round(p, 4),
            "minute_delta": d,
        } for r, t, d, p in sorted(push_matched, key=lambda x: abs(x[3]), reverse=True)[:8]],
        "missed_detail": missed_detail,
        "extra_push_detail": extra_detail,
    },
    "contest_trades": {
        "unique_push_rows": len(trade_rows),
        "by_entry_source": by_source_trades,
    },
    "pnuts_feed_gap": {
        "real_racer_entry_2026_12_27_15_40_utc": 0.02045,
        "tape_1m_bar_close_15_39_to_15_55_utc": 0.022,
        "tape_px_series_at_15_39_to_15_55_utc": 0.02045,
        "gap_pct_tape_bar_vs_real_entry": round((0.022 / 0.02045 - 1.0) * 100.0, 4),
        "split": (
            "Local DB ohlcv1m/tape OHLC bars are flat 0.022 with volume 0 from 15:34-15:59 UTC. "
            "The live racer saw 0.02045 (matches tape PX last volume-backed price), not the flat "
            "OHLC close. Racer log confirms entry 0.02045 at 08:40 local and a data-gap warning for "
            "15:39Z. So the tape bar feed and the live racer entry feed are not the same series."
        ),
    },
    "paper": True, "sent": False, "phone_push": False,
}
OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps(out["coverage"], indent=1))
print(json.dumps(out["pick_set"], indent=1))
print(json.dumps(out["push_replay_on_same_picks"], indent=1))
print("wrote", OUT)
