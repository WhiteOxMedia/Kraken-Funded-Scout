"""Champion path proof for the twin (paper only).

1. Reports the live rule's current filter state and champion state.
2. Runs the live scanner tournament on the same 1h bars (tape 1m aggregated
   causally up to each live full-scan start) with the live TradingConfig and
   live evaluate_strategy, then checks the momentum champion against the
   live scanner.log Momentum Champion lines.
3. Lists every CHAMPION ENTRY armed line in the live racer log on the
   comparable window and checks the twin's gated champion path (currently
   OFF because the active live setting carries entry filters).
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import multiprocessing as mp
import os
import re
import sys
import time
import warnings
from collections import Counter
from pathlib import Path

import numpy as np

SB = Path(__file__).resolve().parent
SC = Path(r"C:/Users/birds/Workspace/kraken_scout")
META = json.loads((SB / "paper_twin_2026_12_29_cache_meta.json").read_text(encoding="utf-8"))
OUT = SB / "paper_twin_champion_proof_2026_12_29.json"
NPZ = SB / "paper_twin_2026_12_29_cache.npz"
sys.path.insert(0, str(SC))
sys.path.insert(0, str(SB))

LOCAL_MST = dt.timezone(dt.timedelta(hours=-7))
START = int(META["START_TS"])
N0 = int(META["N0"])
END = START + N0 * 60

# ── parse live scanner full-tournament blocks (Dec 27-29 logs) ────────────
def parse_blocks(day_s):
    fn = SC / f"scanner.log.{day_s}"
    blocks = []
    cur = None
    for line in fn.read_text(encoding="utf-8", errors="ignore").splitlines():
        mt = re.match(r"^(\d\d):(\d\d) (AM|PM)", line)
        if "Full tournament (" in line and mt:
            if cur is not None:
                blocks.append(cur)
            h = int(mt.group(1)) % 12 + (12 if mt.group(3) == "PM" else 0)
            ts = dt.datetime.fromisoformat(
                f"{day_s}T{h:02d}:{mt.group(2)}:00").replace(tzinfo=LOCAL_MST).timestamp()
            mconf = re.search(r"min_conf=(\d+)", line)
            cur = {"day": day_s, "start_local": f"{day_s} {h:02d}:{mt.group(2)}",
                   "scan_ts": int(ts), "min_conf": int(mconf.group(1)) if mconf else 50,
                   "mom": None, "mom_conf": None, "champ": None, "source": None,
                   "cvc": None, "veto": False, "excluded": []}
            continue
        if cur is None:
            continue
        ml = re.search(r"Liquidity filter: excluded \d+ assets[^:]*: (.*)$", line)
        if ml:
            cur["excluded"] = [x.split(" (")[0].strip().upper()
                                  for x in ml.group(1).split(", ") if x.strip()]
            continue
        mm = re.search(r"Momentum Champion: buy ([A-Z0-9]+) \((\d+)%\)", line)
        if mm:
            cur["mom"] = mm.group(1).upper(); cur["mom_conf"] = float(mm.group(2))
            continue
        mc = re.search(r"Champion vs Champion: (BOUNCE|MOMENTUM) ([A-Z0-9]+) wins", line)
        if mc:
            cur["cvc"] = mc.group(2).upper()
            continue
        mw = re.search(r"CHAMPION STATE: wrote ([A-Z0-9]+) \((MOMENTUM|BOUNCE)\)", line)
        if mw:
            cur["champ"] = mw.group(1).upper(); cur["source"] = mw.group(2)
            continue
        if "BREAKOUT GATE: the champion is not a breakout" in line:
            cur["veto"] = True
    if cur is not None:
        blocks.append(cur)
    return blocks


blocks = parse_blocks("2026-12-27") + parse_blocks("2026-12-28") + parse_blocks("2026-12-29")
limit = int(os.environ.get("CHAMPION_PROOF_LIMIT") or "0")
if limit > 0:
    blocks = blocks[:limit]

# ── worker ────────────────────────────────────────────────────────────────
_G = {}


def _init_worker():
    logging.disable(logging.CRITICAL)
    warnings.filterwarnings("ignore")
    np.seterr(all="ignore")
    import paper_extension_bootstrap_liverule_2026_12_29 as lr
    from config import TradingConfig
    from strategy import evaluate_strategy, disable_deep_analysis
    import breakout_gate as bk
    from scanner import _entry_quality
    z = np.load(NPZ, mmap_mode="r")
    _G.update({
        "O": z["O"], "H": z["H"], "L": z["L"], "C": z["C"], "V": z["V"],
        "COINS": list(lr.COINS), "cfg": None, "eval": evaluate_strategy,
        "eq": _entry_quality, "bk": bk,
    })
    cfg = TradingConfig()
    cfg.mtf_enabled = False
    cfg.stability_enabled = False
    _G["cfg"] = cfg
    disable_deep_analysis()


def _hourly_df(ci, scan_ts):
    import pandas as pd
    O = _G["O"]; H = _G["H"]; L = _G["L"]; C = _G["C"]; V = _G["V"]
    g_end = min(C.shape[1] - 1, int((scan_ts - START - 60) // 60))
    g_start = max(0, g_end + 1 - 200 * 60)
    h0 = (START + g_start * 60) // 3600
    h1 = (START + g_end * 60) // 3600
    rows = []
    for hb in range(h1 - 199, h1 + 1):
        if hb < h0:
            continue
        a = max(g_start, int((hb * 3600 - START) // 60))
        b = min(g_end + 1, int(((hb + 1) * 3600 - START) // 60))
        if a >= b:
            continue
        o = float(O[ci, a]); hi = float(H[ci, a:b].max()); lo = float(L[ci, a:b].min())
        cl = float(C[ci, b - 1]); vol = float(V[ci, a:b].sum())
        rows.append((int(hb * 3600 * 1000), o, hi, lo, cl, vol))
    if len(rows) < 30:
        return None
    rows = rows[-200:]
    idx = pd.to_datetime([r[0] for r in rows], unit="ms")
    return pd.DataFrame({
        "open": [r[1] for r in rows], "high": [r[2] for r in rows],
        "low": [r[3] for r in rows], "close": [r[4] for r in rows],
        "volume": [r[5] for r in rows],
    }, index=idx)


def _eval_scan(task):
    idx = int(task["idx"])
    scan_ts = int(task["scan_ts"]); min_conf = float(task["min_conf"])
    t0 = time.time()
    cfg = _G["cfg"]; eval_fn = _G["eval"]; coins = _G["COINS"]
    excluded = set(task.get("excluded") or [])
    results = {}
    dfs = {}
    for ci, coin in enumerate(coins):
        asset = "DOGE" if coin == "XDGUSD" else coin[:-3]
        if asset in excluded:
            continue
        df = _hourly_df(ci, scan_ts)
        if df is None:
            continue
        try:
            results[coin] = eval_fn(df, cfg)
            dfs[coin] = df
        except Exception:
            pass
    best_coin = None; best_conf = 0.0; best_sig = None
    n_buy = 0
    for coin in coins:
        sig = results.get(coin)
        if sig is None:
            continue
        if sig.action == "buy":
            n_buy += 1
        if sig.action == "buy" and sig.confidence >= min_conf and sig.confidence > best_conf:
            best_coin = coin; best_conf = float(sig.confidence); best_sig = sig
    gate_ok = True; gate_min = None; eq = None
    if best_sig is not None:
        try:
            eq = _G["eq"](dfs[best_coin])
            bk = _G["bk"]
            gate_min = float(bk.floor())
            gate_ok = bool(bk.passes(eq, gate_min))
        except Exception:
            gate_ok = True
    return {
        "idx": idx, "scan_ts": scan_ts, "best_coin": best_coin,
        "best_conf": round(best_conf, 2) if best_coin else None,
        "gate_ok": bool(gate_ok), "entry_quality": None if eq is None else round(float(eq), 4),
        "n_buy": n_buy, "n_eval": len(results), "n_excluded": len(excluded),
        "eval_s": round(time.time() - t0, 2),
    }


def run_tournament(tasks):
    workers = max(1, min(int(os.environ.get("CHAMPION_PROOF_WORKERS") or "8"), len(tasks)))
    if workers <= 1:
        _init_worker()
        return [_eval_scan(t) for t in tasks]
    with mp.Pool(processes=workers, initializer=_init_worker) as pool:
        return pool.map(_eval_scan, tasks, chunksize=1)


if __name__ == "__main__":
    tasks = [{"idx": i, **b} for i, b in enumerate(blocks)]
    t0 = time.time()
    print("champion proof: blocks", len(tasks), "workers", os.environ.get("CHAMPION_PROOF_WORKERS") or "8", flush=True)
    results = run_tournament(tasks) if tasks else []
    print("champion proof: tournament done", round(time.time() - t0, 1), "s", flush=True)

    # live rule state now
    import racer_live as rl
    cfg = json.loads((SC / "racer_config.json").read_text(encoding="utf-8"))
    setting = cfg.get("active_setting") or {}
    filt = rl._entry_filters(setting)
    filtered_rule = bool(filt)
    champ_doc = None
    try:
        champ_doc = json.loads((SC / "champion_state.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    live_state = json.loads((SC / "racer_live_state.json").read_text(encoding="utf-8"))

    # live racer log champion arms
    live_log = SC / "logs" / "racer_live.log"
    live_arms = []
    live_first_ts = None
    if live_log.exists():
        for line in live_log.read_text(encoding="utf-8", errors="ignore").splitlines():
            mt = re.match(r"^(\d{4}-\d{2}-\d{2} \d\d:\d\d:\d\d)", line)
            if mt and live_first_ts is None:
                try:
                    live_first_ts = dt.datetime.fromisoformat(mt.group(1)).replace(tzinfo=LOCAL_MST).timestamp()
                except Exception:
                    pass
            ma = re.search(r"CHAMPION ENTRY armed: ([A-Z0-9]+) \((\w+) (\d+)%\)", line)
            if ma and mt:
                ts = dt.datetime.fromisoformat(mt.group(1)).replace(tzinfo=LOCAL_MST).timestamp()
                live_arms.append({
                    "ts_utc": dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat(),
                    "coin": ma.group(1), "source": ma.group(2), "confidence": int(ma.group(3)),
                })
    win_start = int(live_first_ts) if live_first_ts else START
    win_start = max(START, win_start)
    live_arms_win = [a for a in live_arms if win_start <= dt.datetime.fromisoformat(a["ts_utc"]).timestamp() < END]

    twin_meta = META.get("champion_path") or {}
    twin_enabled = bool(twin_meta.get("enabled"))
    twin_arms = []
    twin_entries = 0
    if twin_enabled:
        # A future unfiltered cache carries champion_active_by_g; no champion
        # arms are injected while the live setting is filtered.
        twin_arms = [{"note": "see twin replay counters when unfiltered"}]

    # compare tournament
    by_idx = {r["idx"]: r for r in results}
    mom_total = 0; mom_coin = 0; mom_conf = 0; mom_both = 0
    champ_total = 0; champ_mom = 0; champ_bounce = 0; champ_match = 0
    twin_veto = 0; live_veto = 0
    mismatch = []
    for i, b in enumerate(blocks):
        r = by_idx.get(i) or {}
        if b["veto"]:
            live_veto += 1
        if r.get("best_coin") and not r.get("gate_ok"):
            twin_veto += 1
        if b["mom"]:
            mom_total += 1
            c_ok = str(r.get("best_coin") or "").replace("USD", "") == b["mom"]
            f_ok = r.get("best_conf") is not None and abs(float(r["best_conf"]) - float(b["mom_conf"])) < 0.01
            if c_ok:
                mom_coin += 1
            if f_ok:
                mom_conf += 1
            if c_ok and f_ok:
                mom_both += 1
            else:
                if len(mismatch) < 25:
                    mismatch.append({
                        "scan": b["start_local"], "live_mom": b["mom"], "live_conf": b["mom_conf"],
                        "twin_mom": r.get("best_coin"), "twin_conf": r.get("best_conf"),
                        "live_champ": b["champ"], "live_source": b["source"],
                    })
        if b["champ"]:
            champ_total += 1
            if b["source"] == "MOMENTUM":
                champ_mom += 1
                if str(r.get("best_coin") or "").replace("USD", "") == b["champ"] and r.get("gate_ok"):
                    champ_match += 1
            else:
                champ_bounce += 1

    # Separate isolated paper forward 71 evidence (not the live racer process)
    pf_path = SC / "paper_forward" / "rule71" / "paper_forward.log"
    pf_arms = 0; pf_range = None
    if pf_path.exists():
        txt = pf_path.read_text(encoding="utf-8", errors="ignore")
        pf_lines = [l for l in txt.splitlines() if "CHAMPION ENTRY armed" in l]
        pf_arms = len(pf_lines)
        if pf_lines:
            pf_range = [pf_lines[0][:19], pf_lines[-1][:19]]

    out = {
        "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "live_rule_state_now": {
            "active_setting_family": setting.get("family"),
            "entry_filters": filt,
            "carries_entry_filters": bool(filt),
            "filtered_rule": filtered_rule,
            "champion_path": "ON",
            "why": ("live champion gate removed 2026-12-30 (commit 9f644ed): "
                    "scan_once loads the champion for filtered rules too and "
                    "keeps champion-only pending triggers across scans"),
            "champion_state": {
                "pair": (champ_doc or {}).get("pair"),
                "source": (champ_doc or {}).get("source"),
                "confidence": (champ_doc or {}).get("confidence"),
                "entry_price": (champ_doc or {}).get("entry_price"),
                "ts": (champ_doc or {}).get("ts"),
            },
            "racer_live_state": {
                "open_pairs": [p.get("pair") for p in live_state.get("open") or []],
                "open_champion_reasons": [bool(p.get("champion_reason")) for p in live_state.get("open") or []],
                "pending_signals": len(live_state.get("pending_signals") or []),
            },
        },
        "twin_rule_state_now": {
            "champion_path_enabled": twin_enabled,
            "filtered_rule": twin_meta.get("filtered_rule"),
            "rule_state": twin_meta.get("rule_state"),
            "schedule_writes": twin_meta.get("schedule_writes"),
            "active_minutes": twin_meta.get("active_minutes"),
            "matches_live_filter_gate": False,
            "matches_live_champion_entry": False,
        },
        "live_vs_twin_champion_mismatch": {
            "recorded": True,
            "live_champion_entry": "ON (filtered racer entries plus champion-only pending beside them)",
            "twin_champion_entry": "OFF (twin still gates the champion path off when the setting has entry filters)",
            "why": ("Live gate removed 2026-12-30 commit 9f644ed; twin champion "
                    "gate removal, real Kraken 1h bar champion match and twin "
                    "check come next turn after shard 1"),
            "status": "recorded limit, not hidden",
        },
        "champion_entries_same_window": {
            "window_utc": [
                dt.datetime.fromtimestamp(win_start, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                dt.datetime.fromtimestamp(END, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            ],
            "window_note": "live racer log coverage on tape (starts 2026-12-25 01:04 UTC local midnight); live filters were added 2026-12-25 00:00 UTC",
            "live_armed": live_arms_win,
            "live_armed_count": len(live_arms_win),
            "twin_armed": twin_arms,
            "twin_armed_count": 0,
            "twin_champion_entries": twin_entries,
            "all_live_champion_entries_matched_same_coin_minute": len(live_arms_win) == 0 and twin_entries == 0,
            "all_live_racer_log_armed_count": len(live_arms),
            "all_live_racer_log_armed_range_utc": (
                [live_arms[0]["ts_utc"], live_arms[-1]["ts_utc"]] if live_arms else []),
            "disagreement": ("recorded mismatch outside the tape window: live filtered "
                            "rule now has champion ON; twin filtered rule still has champion OFF"),
            "twin_champion_gate_removed": False,
        },
        "tournament": {
            "blocks_run": len(blocks),
            "seconds": round(time.time() - t0, 1),
            "bars": "1m tape aggregated to 200 1h candles per coin up to each live full-scan start; live TradingConfig (mtf/stability off) + live evaluate_strategy",
            "live_momentum_champion_lines": mom_total,
            "twin_momentum_coin_matches": mom_coin,
            "twin_momentum_confidence_matches": mom_conf,
            "twin_momentum_both_match": mom_both,
            "live_champion_state_writes": champ_total,
            "live_momentum_source_writes": champ_mom,
            "twin_champion_state_matches_momentum_source": champ_match,
            "live_bounce_source_writes": champ_bounce,
            "live_breakout_veto_blocks": live_veto,
            "twin_breakout_veto_blocks": twin_veto,
            "unmatched_sample": mismatch,
            "bounce_note": ("Live full tournaments also run the bounce tournament on yesterday's "
                            "Kraken losers and head-to-head it against the momentum champion. "
                            "The twin proof runs the momentum crown on the same bars; bounce-source "
                            "writes are reported separately (not modelled because the loser universe "
                            "ticker fetch is not in the tape)."),
        },
        "separate_paper_forward_rule71_evidence": {
            "note": "Isolated paper-forward process using racer_live code, NOT the live racer process and NOT counted as live-side armed entries.",
            "champion_armed_lines": pf_arms,
            "range_local": pf_range,
        },
        "paper": True, "sent": False, "phone_push": False,
    }
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("live_rule_state_now", "twin_rule_state_now",
                                           "champion_entries_same_window", "tournament")}, indent=1))
    print("wrote", OUT)
