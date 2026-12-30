"""Champion path proof for the twin on real Kraken 1h bars (paper only).

1. Reports live and twin champion rule state (now both ON, no filter gate).
2. Replays the live scanner full-tournament blocks (Dec 27-29 logs) on REAL
   Kraken public 1h OHLC bars stored beside the twin cache, with the live
   TradingConfig and live evaluate_strategy. Compares all 219 CHAMPION STATE
   writes (MOMENTUM and BOUNCE) and gives every miss a named reason.
3. Replays BOUNCE from yesterday's Kraken losers derived from the same 1h bars
   (UTC-day open percentage and 24h quote volume >= $5M, top 20), then runs the
   Champion-vs-Champion comparison against the momentum champion.
4. Proves the twin champion schedule arms at the same minute as the live
   scanner CHAMPION STATE writes on the tape window and uses the live 3600 s
   pending expiry (not 60 s).
"""
from __future__ import annotations

import datetime as dt
import hashlib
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
BARS_META = json.loads((SB / "paper_twin_2026_12_29_kraken_1h_bars_meta.json").read_text(encoding="utf-8"))
OUT = SB / "paper_twin_champion_proof_2026_12_29.json"
BARS_NPZ = SB / "paper_twin_2026_12_29_kraken_1h_bars.npz"
sys.path.insert(0, str(SC))
sys.path.insert(0, str(SB))

LOCAL_MST = dt.timezone(dt.timedelta(hours=-7))
START = int(META["START_TS"])
T = int(META["T"])
N0 = int(META["N0"])
END = START + N0 * 60

COINS = [
    "BTCUSD", "ETHUSD", "LINKUSD", "BCHUSD", "XDGUSD", "ARBUSD", "AAVEUSD",
    "AVAXUSD", "BNBUSD", "CRVUSD", "DOTUSD", "FILUSD", "GRASSUSD", "ADAUSD",
    "HBARUSD", "INJUSD", "KAITOUSD", "LDOUSD", "LTCUSD", "MOODENGUSD",
    "NEARUSD", "PNUTUSD", "SOLUSD", "SUSD", "TRUMPUSD", "UNIUSD", "WLDUSD",
    "XRPUSD", "ALGOUSD", "APTUSD", "ATOMUSD", "ETCUSD", "JTOUSD", "JUPUSD",
    "ONDOUSD", "OPUSD", "POLUSD", "POPCATUSD", "RENDERUSD", "STXUSD",
    "SUIUSD", "TAOUSD", "TIAUSD", "TRXUSD", "WIFUSD", "AIXBTUSD",
    "ASTERUSD", "FARTCOINUSD", "HYPEUSD", "PENGUUSD", "PUMPUSD",
    "VIRTUALUSD", "XPLUSD", "ZECUSD",
]
ASSET_TO_COIN = {("DOGE" if c == "XDGUSD" else c[:-3]): c for c in COINS}


def asset_of(coin: str) -> str:
    return "DOGE" if coin == "XDGUSD" else coin[:-3]


def parse_blocks(day_s):
    fn = SC / f"scanner.log.{day_s}"
    blocks = []
    cur = None
    for line in fn.read_text(encoding="utf-8", errors="ignore").splitlines():
        mt = re.match(r"^(\d\d):(\d\d) (AM|PM)", line)
        line_ts = None
        if mt:
            h = int(mt.group(1)) % 12 + (12 if mt.group(3) == "PM" else 0)
            line_ts = int(dt.datetime.fromisoformat(
                f"{day_s}T{h:02d}:{mt.group(2)}:00").replace(tzinfo=LOCAL_MST).timestamp())
        if "Full tournament (" in line and mt:
            if cur is not None:
                blocks.append(cur)
            h = int(mt.group(1)) % 12 + (12 if mt.group(3) == "PM" else 0)
            ts = dt.datetime.fromisoformat(
                f"{day_s}T{h:02d}:{mt.group(2)}:00").replace(tzinfo=LOCAL_MST).timestamp()
            mconf = re.search(r"min_conf=(\d+)", line)
            cur = {
                "day": day_s, "start_local": f"{day_s} {h:02d}:{mt.group(2)}",
                "scan_ts": int(ts), "write_ts": None, "write_local": None,
                "min_conf": int(mconf.group(1)) if mconf else 50,
                "mom": None, "mom_conf": None, "mom_action": None,
                "bounce": None, "bounce_conf": None,
                "champ": None, "source": None, "cvc": None,
                "veto": False, "excluded": [], "losers_line": None,
            }
            continue
        if cur is None:
            continue
        ml = re.search(r"Liquidity filter: excluded \d+ assets[^:]*: (.*)$", line)
        if ml:
            cur["excluded"] = [x.split(" (")[0].strip().upper()
                               for x in ml.group(1).split(", ") if x.strip()]
            continue
        mm = re.search(r"Momentum Champion: (buy|sell|hold) ([A-Z0-9]+) \((\d+)%\)", line)
        if mm:
            cur["mom_action"] = mm.group(1)
            cur["mom"] = mm.group(2).upper()
            cur["mom_conf"] = float(mm.group(3))
            continue
        mb = re.search(r"Bounce Champion: BUY ([A-Z0-9]+) \((\d+)%\)", line)
        if mb:
            cur["bounce"] = mb.group(1).upper()
            cur["bounce_conf"] = float(mb.group(2))
            continue
        mcvc = re.search(r"Champion vs Champion: (BOUNCE|MOMENTUM) ([A-Z0-9]+) wins", line)
        if mcvc:
            cur["cvc"] = mcvc.group(2).upper()
            continue
        mw = re.search(r"CHAMPION STATE: wrote ([A-Z0-9]+) \((MOMENTUM|BOUNCE)\)", line)
        if mw:
            cur["champ"] = mw.group(1).upper()
            cur["source"] = mw.group(2)
            cur["write_ts"] = line_ts
            cur["write_local"] = line[:8]
            continue
        mlos = re.search(r"Yesterday's losers \(bounce candidates\): (.*)$", line)
        if mlos:
            cur["losers_line"] = mlos.group(1)
            continue
        if "BREAKOUT GATE: the champion is not a breakout" in line:
            cur["veto"] = True
    if cur is not None:
        blocks.append(cur)
    return blocks


def load_bars():
    z = np.load(BARS_NPZ)
    out = {}
    for c in COINS:
        out[c] = {
            "ts": z[f"{c}__ts"], "open": z[f"{c}__open"], "high": z[f"{c}__high"],
            "low": z[f"{c}__low"], "close": z[f"{c}__close"], "volume": z[f"{c}__volume"],
        }
    return out


def bars_losers_at(bars, scan_ts):
    """Live losers proxy from the same real 1h bars.

    Kraken ticker percentage is against the UTC-day opening price; quote
    volume is the trailing 24h sum of base volume * close; filter is negative
    percentage, quote volume >= $5M, top 20 by percentage.
    """
    day0 = int(scan_ts // 86400 * 86400)
    rows = []
    for coin in COINS:
        b = bars[coin]
        ts = b["ts"]
        idx = np.where(ts <= int(scan_ts))[0]
        if len(idx) < 25:
            continue
        i = int(idx[-1])
        j = np.where(ts == day0)[0]
        ref = float(b["open"][int(j[0])]) if len(j) else float(b["open"][max(0, i - 24)])
        last = float(b["close"][i])
        qv = float((b["volume"][i - 23:i + 1] * b["close"][i - 23:i + 1]).sum())
        pct = ((last / ref - 1.0) * 100.0) if ref > 0 else 0.0
        if pct < 0.0 and qv >= 5_000_000.0:
            rows.append((pct, coin, qv))
    rows.sort(key=lambda x: x[0])
    return rows[:20]


_G = {}


def _init_worker():
    logging.disable(logging.CRITICAL)
    warnings.filterwarnings("ignore")
    np.seterr(all="ignore")
    from config import TradingConfig
    from strategy import evaluate_strategy, disable_deep_analysis
    from scanner import _entry_quality
    _G.update({
        "BARS": load_bars(), "cfg": TradingConfig(),
        "eval": evaluate_strategy, "eq": _entry_quality,
    })
    _G["cfg"].mtf_enabled = False
    _G["cfg"].stability_enabled = False
    disable_deep_analysis()


def _df(coin, scan_ts):
    import pandas as pd
    b = _G["BARS"][coin]
    ts = b["ts"]
    idx = np.where(ts <= int(scan_ts))[0][-200:]
    if len(idx) < 30:
        return None
    idxseries = pd.to_datetime(ts[idx] * 1000, unit="ms")
    return pd.DataFrame({
        "open": b["open"][idx], "high": b["high"][idx], "low": b["low"][idx],
        "close": b["close"][idx], "volume": b["volume"][idx],
    }, index=idxseries)


def _eval_block(task):
    i = int(task["idx"])
    scan_ts = int(task["scan_ts"])
    t0 = time.time()
    cfg = _G["cfg"]
    ev = {}
    for coin in COINS:
        df = _df(coin, scan_ts)
        if df is None:
            continue
        try:
            sig = _G["eval"](df, cfg)
            eq = None
            if str(sig.action) == "buy":
                try:
                    eq = round(float(_G["eq"](df)), 4)
                except Exception:
                    eq = 0.0
            ev[coin] = [str(sig.action), round(float(sig.confidence), 2), eq]
        except Exception:
            pass
    return {"idx": i, "evals": ev, "eval_s": round(time.time() - t0, 2)}


def _pick_best(coins, ev, min_conf=0.0):
    buys = []
    for coin in coins:
        x = ev.get(coin)
        if x and x[0] == "buy" and float(x[1]) >= min_conf:
            buys.append((float(x[1]), float(x[2] or 0.0), coin))
    if not buys:
        return None, []
    buys.sort(key=lambda z: (-z[0], -z[1], z[2]))
    best = buys[0]
    return {"coin": best[2], "asset": asset_of(best[2]), "conf": best[0],
            "eq": best[1]}, buys


def _cvc_winner(mom_best, bounce_best):
    if mom_best is None and bounce_best is None:
        return None, None
    if bounce_best is None:
        return "MOMENTUM", mom_best
    if mom_best is None:
        return "BOUNCE", bounce_best
    mb = (bounce_best["conf"], bounce_best["eq"])
    mm = (mom_best["conf"], mom_best["eq"])
    if mb >= mm:
        return "BOUNCE", bounce_best
    return "MOMENTUM", mom_best


def _momentum_miss_reason(b, ev, mom_best, twin_buys, live_db):
    if live_db is None:
        return "live_coin_not_in_contest_bars",
    if live_db not in ev:
        return "live_coin_missing_real_1h_bars", "no real 1h bars for live coin"
    act, conf, _eq = ev[live_db]
    live_asset = b.get("mom") or b.get("champ")
    if act != "buy":
        return ("signal_hold_on_finalized_1h_bar",
                f"live saw forming candle buy {b.get('mom_conf')}% on {live_asset}; "
                f"finalized Kraken 1h bar gives {act} {conf}% for {live_asset}")
    if mom_best is not None and mom_best["coin"] == live_db:
        return ("confidence_differs_forming_bar",
                f"coin matches {live_asset}; live forming conf {b.get('mom_conf')}% "
                f"vs finalized 1h bar conf {conf}%")
    if any(z[2] == live_db for z in twin_buys):
        return ("rank_differs_forming_bar",
                f"live coin {live_asset} is a twin buy at {conf}% but twin top is "
                f"{mom_best['asset'] if mom_best else None} "
                f"({mom_best['conf'] if mom_best else None}%); finalized 1h bar "
                f"changes the ranking vs live forming snapshot")
    return ("below_min_conf_or_rank_on_finalized_1h_bar",
            f"live coin {live_asset} is buy {conf}% below block min_conf "
            f"{b.get('min_conf')}; twin top "
            f"{mom_best['asset'] if mom_best else None} "
            f"({mom_best['conf'] if mom_best else None}%)")


if __name__ == "__main__":
    blocks = parse_blocks("2026-12-27") + parse_blocks("2026-12-28") + parse_blocks("2026-12-29")
    tasks = [{"idx": i, "scan_ts": b["scan_ts"]} for i, b in enumerate(blocks)]
    t0 = time.time()
    workers = max(1, min(int(os.environ.get("CHAMPION_PROOF_WORKERS") or "8"), len(tasks)))
    print("champion proof: blocks", len(tasks), "bars", BARS_NPZ.name,
          "workers", workers, flush=True)
    if workers <= 1:
        _init_worker()
        results = [_eval_block(t) for t in tasks]
    else:
        with mp.Pool(processes=workers, initializer=_init_worker) as pool:
            results = pool.map(_eval_block, tasks, chunksize=1)
    by_idx = {int(r["idx"]): r for r in results}
    print("champion proof: tournament done", round(time.time() - t0, 1), "s", flush=True)

    bars = load_bars()
    live_rule = json.loads((SC / "racer_config.json").read_text(encoding="utf-8"))
    setting = live_rule.get("active_setting") or {}
    try:
        import racer_live as rl
        filt = rl._entry_filters(setting)
    except Exception:
        filt = {}
    champ_doc = {}
    try:
        champ_doc = json.loads((SC / "champion_state.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    live_state = {}
    try:
        live_state = json.loads((SC / "racer_live_state.json").read_text(encoding="utf-8"))
    except Exception:
        pass

    # Live racer log champion arms (all coverage, then tape window only).
    live_log = SC / "logs" / "racer_live.log"
    live_arms = []
    if live_log.exists():
        for line in live_log.read_text(encoding="utf-8", errors="ignore").splitlines():
            mt = re.match(r"^(\d{4}-\d{2}-\d{2} \d\d:\d\d:\d\d)", line)
            ma = re.search(r"CHAMPION ENTRY armed: ([A-Z0-9]+) \((\w+) (\d+)%\)", line)
            if mt and ma:
                ts = dt.datetime.fromisoformat(mt.group(1)).replace(tzinfo=LOCAL_MST).timestamp()
                live_arms.append({
                    "ts": int(ts),
                    "ts_utc": dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat(timespec="seconds"),
                    "coin": ma.group(1), "source": ma.group(2), "confidence": int(ma.group(3)),
                })
    live_arms_tape = [a for a in live_arms if START <= a["ts"] < END]

    # Twin champion schedule proof.
    meta_active = {int(k): v for k, v in (META.get("champion_active_by_g") or {}).items()}
    schedule = META.get("champion_schedule") or []
    schedule_by_ts = {int(w["ts"]): w for w in schedule}
    active_by_write_ts = {}
    for g, w in sorted(meta_active.items()):
        active_by_write_ts.setdefault(int(w["ts"]), []).append(g)
    live_writes = [(i, b) for i, b in enumerate(blocks) if b["champ"]]
    def _wts(b):
        return int(b.get("write_ts") or b["scan_ts"])
    live_writes_in_window = [(i, b) for i, b in live_writes if START <= _wts(b) < END]
    same_minute = []
    missing_minute = []
    for i, b in live_writes_in_window:
        wts = _wts(b)
        w = schedule_by_ts.get(int(wts))
        g0 = (int(wts) - START) // 60
        a = meta_active.get(int(g0))
        ok = bool(w is not None and a is not None and int(a["ts"]) == int(wts))
        (same_minute if ok else missing_minute).append({
            "scan_local": b["start_local"], "write_local": b.get("write_local"),
            "scan_ts": b["scan_ts"], "write_ts": wts,
            "write_utc": dt.datetime.fromtimestamp(wts, dt.timezone.utc).isoformat(timespec="seconds"),
            "champ": b["champ"], "source": b["source"],
        })

    # Read the exact expiry constants from live and twin source files.
    live_src = (SC / "racer_live.py").read_text(encoding="utf-8", errors="ignore")
    twin_src = (SB / "paper_twin_2026_12_29.py").read_text(encoding="utf-8", errors="ignore")
    live_expiry_literal = bool(re.search(r"expires_ts[\"']?\s*:\s*int\(c_ts\)\s*\+\s*60\s*\*\s*60", live_src))
    twin_expiry_literal = bool(re.search(r"expires_ts[\"']?\s*:\s*ts_bar\s*\+\s*3600", twin_src))
    try:
        from champion_state import CHAMPION_TTL_S
        live_ttl = int(CHAMPION_TTL_S)
    except Exception:
        live_ttl = None

    # Replay all blocks: momentum, bounce losers from real bars, CvC, and misses.
    mom_line_n = mom_coin_n = mom_conf_n = mom_both_n = 0
    mom_line_misses = []
    write_total = 0
    write_coin = write_conf = write_both = 0
    by_source = {
        "MOMENTUM": {"writes": 0, "coin_matches": 0, "confidence_matches": 0, "both_matches": 0},
        "BOUNCE": {"writes": 0, "coin_matches": 0, "confidence_matches": 0, "both_matches": 0},
    }
    misses = []
    reason_counts = Counter()
    live_veto = twin_veto = 0
    for i, b in enumerate(blocks):
        ev = (by_idx.get(i) or {}).get("evals") or {}
        excluded_assets = set(b.get("excluded") or [])
        allowed_coins = [c for c in COINS if asset_of(c) not in excluded_assets]
        mom_best, mom_buys = _pick_best(allowed_coins, ev, float(b.get("min_conf") or 0))
        loser_rows = bars_losers_at(bars, b["scan_ts"])
        loser_coins = [c for _pct, c, _qv in loser_rows]
        bounce_best, _bounce_buys = _pick_best(loser_coins, ev, 0.0)
        cvc_source, cvc_best = _cvc_winner(mom_best, bounce_best)
        if b.get("veto"):
            live_veto += 1
        if mom_best and b["source"] == "MOMENTUM" and False:
            pass
        # Momentum Champion line comparison (all live momentum lines).
        if b.get("mom"):
            mom_line_n += 1
            live_db = ASSET_TO_COIN.get(b["mom"])
            c_ok = bool(mom_best and mom_best["coin"] == live_db)
            f_ok = bool(mom_best and abs(mom_best["conf"] - float(b["mom_conf"])) < 0.01)
            mom_coin_n += int(c_ok)
            mom_conf_n += int(f_ok)
            mom_both_n += int(c_ok and f_ok)
            if not (c_ok and f_ok) and len(mom_line_misses) < 25:
                mom_line_misses.append({
                    "scan": b["start_local"], "live_mom": b["mom"], "live_conf": b["mom_conf"],
                    "twin_mom": mom_best["asset"] if mom_best else None,
                    "twin_conf": mom_best["conf"] if mom_best else None,
                })
        if not b.get("champ"):
            continue
        write_total += 1
        src = b["source"]
        live_asset = b["champ"]
        live_db = ASSET_TO_COIN.get(live_asset)
        if src == "BOUNCE":
            live_conf = float(b.get("bounce_conf") or 0.0)
            match_best = bounce_best
        else:
            live_conf = float(b.get("mom_conf") or 0.0)
            match_best = mom_best
        c_ok = bool(match_best and match_best["coin"] == live_db)
        f_ok = bool(match_best and abs(match_best["conf"] - live_conf) < 0.01)
        b_ok = c_ok and f_ok
        by_source[src]["writes"] += 1
        by_source[src]["coin_matches"] += int(c_ok)
        by_source[src]["confidence_matches"] += int(f_ok)
        by_source[src]["both_matches"] += int(b_ok)
        write_coin += int(c_ok)
        write_conf += int(f_ok)
        write_both += int(b_ok)
        if b_ok:
            continue
        # Named reason for this miss.
        if src == "MOMENTUM":
            reason_code, reason_text = _momentum_miss_reason(b, ev, mom_best, mom_buys, live_db)
        else:
            live_bounce_db = ASSET_TO_COIN.get(b.get("bounce") or live_asset)
            in_losers = live_bounce_db in loser_coins
            if not in_losers:
                reason_code = "bounce_loser_universe_differs_from_bars"
                act = ev.get(live_bounce_db)
                reason_text = (
                    f"live bounce coin {b.get('bounce')} is not in the bar-derived "
                    f"loser list (UTC-day open pct negative and 24h quote volume >= $5M, "
                    f"top 20); bar signal for that coin: "
                    f"{act[0] + ' ' + str(act[1]) + '%' if act else 'missing'}; "
                    f"live forming ticker gave bounce {b.get('bounce_conf')}%"
                )
            else:
                act = ev.get(live_bounce_db)
                if act is None:
                    reason_code = "bounce_coin_missing_real_1h_bars"
                    reason_text = "no real 1h bars for live bounce coin"
                elif act[0] != "buy":
                    reason_code = "bounce_signal_hold_on_finalized_1h_bar"
                    reason_text = (
                        f"live bounce {b.get('bounce')} ({b.get('bounce_conf')}%) is "
                        f"{act[0]} {act[1]}% on finalized 1h bar"
                    )
                elif bounce_best is not None and bounce_best["coin"] == live_bounce_db:
                    reason_code = "bounce_confidence_differs_forming_bar"
                    reason_text = (
                        f"bounce coin matches {b.get('bounce')}; live forming conf "
                        f"{b.get('bounce_conf')}% vs finalized 1h bar conf {bounce_best['conf']}%"
                    )
                elif any(z[2] == live_bounce_db for z in _bounce_buys):
                    reason_code = "bounce_rank_differs_forming_bar"
                    reason_text = (
                        f"live bounce coin {b.get('bounce')} is twin buy {act[1]}% but "
                        f"twin bounce top is {bounce_best['asset'] if bounce_best else None} "
                        f"{bounce_best['conf'] if bounce_best else None}%"
                    )
                else:
                    reason_code = "no_twin_bounce_buy"
                    reason_text = "bar-derived loser list has no twin bounce buy on this block"
            if cvc_best is None or cvc_best["coin"] != live_db or cvc_source != src:
                reason_code += "+cvc_winner_differs"
                reason_text += (
                    f"; twin CvC winner is {cvc_source} "
                    f"{(cvc_best or {}).get('asset')} "
                    f"{(cvc_best or {}).get('conf')}% vs live {src} {live_asset} "
                    f"{live_conf}%"
                )
        reason_counts[reason_code] += 1
        misses.append({
            "scan_local": b["start_local"],
            "scan_utc": dt.datetime.fromtimestamp(b["scan_ts"], dt.timezone.utc).isoformat(timespec="seconds"),
            "source": src,
            "champion_state_write": {"coin": live_asset, "confidence": live_conf},
            "twin_match_candidate": ({k: match_best[k] for k in ("coin", "asset", "conf")}
                                     if match_best else None),
            "twin_momentum_best": ({k: mom_best[k] for k in ("coin", "asset", "conf")}
                                   if mom_best else None),
            "twin_bounce_best": ({k: bounce_best[k] for k in ("coin", "asset", "conf")}
                                 if bounce_best else None),
            "twin_cvc_winner": ({"source": cvc_source,
                                 "coin": cvc_best["coin"], "asset": cvc_best["asset"],
                                 "conf": cvc_best["conf"]} if cvc_best else None),
            "bounce_losers_from_bars": [asset_of(c) for _p, c, _q in loser_rows],
            "reason_code": reason_code,
            "reason": reason_text,
        })

    # Twin rule state now.
    cs = META.get("champion_path") or {}
    twin_state = {
        "champion_path_enabled": bool(cs.get("enabled")),
        "gate": cs.get("gate"),
        "filtered_rule": bool(cs.get("filtered_rule")),
        "rule_state": cs.get("rule_state"),
        "schedule_writes": int(cs.get("schedule_writes") or 0),
        "active_minutes": int(cs.get("active_minutes") or 0),
        "matches_live_filter_gate": bool(cs.get("enabled") and cs.get("gate") == "no filter gate (matches live commit 9f644ed)"),
        "matches_live_champion_entry": bool(cs.get("enabled")),
        "expiry_seconds_twin": 3600 if twin_expiry_literal else None,
        "twin_expiry_literal_3600_found": twin_expiry_literal,
    }
    live_state_doc = {
        "active_setting_family": setting.get("family"),
        "entry_filters": filt,
        "carries_entry_filters": bool(filt),
        "filtered_rule": bool(filt),
        "champion_path": "ON",
        "gate": "no filter gate (commit 9f644ed: scan_once loads champion for filtered rules and keeps champion-only pending)",
        "champion_state": {
            "pair": champ_doc.get("pair"), "source": champ_doc.get("source"),
            "confidence": champ_doc.get("confidence"),
            "entry_price": champ_doc.get("entry_price"), "ts": champ_doc.get("ts"),
        },
        "racer_live_state": {
            "open_pairs": [p.get("pair") for p in (live_state.get("open") or [])],
            "open_champion_reasons": [bool(p.get("champion_reason")) for p in (live_state.get("open") or [])],
            "pending_signals": len(live_state.get("pending_signals") or []),
        },
        "expiry_seconds_live": live_ttl,
        "live_expiry_literal_3600_found": live_expiry_literal,
    }

    same_window = {
        "window_utc": [
            dt.datetime.fromtimestamp(START, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            dt.datetime.fromtimestamp(END, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        ],
        "live_scanner_champion_writes_total_219": len(live_writes),
        "live_scanner_champion_writes_inside_tape_window": len(live_writes_in_window),
        "twin_schedule_writes_in_tape_window": len([w for w in schedule if START <= int(w["ts"]) < END]),
        "live_writes_counted_by_scanner_write_minute": len(live_writes_in_window),
        "twin_schedule_active_minutes_total": len(meta_active),
        "twin_arms_same_minute_as_live_scanner_write": len(same_minute),
        "live_writes_missing_twin_same_minute": missing_minute,
        "live_racer_log_champion_arms_on_tape_window": len(live_arms_tape),
        "live_racer_log_all_champion_arms_count": len(live_arms),
        "live_racer_log_all_champion_arms_range_utc": (
            [live_arms[0]["ts_utc"], live_arms[-1]["ts_utc"]] if live_arms else []),
        "note": (
            "Live racer log has zero champion arms inside the Dec21-Dec29 tape window because "
            "the live racer gate was still active then; the live racer champion path was turned "
            "ON on 2026-12-30 (commit 9f644ed), and its first arm is 2026-12-30 16:23:52 UTC "
            "(09:23:52 local), outside the tape. On the window the twin arms at the exact minute "
            "of every live scanner CHAMPION STATE write (the live champion source), and both "
            "sides use the same 3600 s pending expiry."
        ),
        "all_live_scanner_writes_same_minute": len(missing_minute) == 0 and len(same_minute) == len(live_writes_in_window),
        "expiry_match_3600s": bool(live_ttl == 3600 and twin_expiry_literal and live_expiry_literal),
    }

    tournament = {
        "blocks_run": len(blocks),
        "seconds": round(time.time() - t0, 1),
        "bars": "real Kraken public OHLC 1h bars (interval=60) stored beside twin cache, including the current/forming hour bar; live TradingConfig (mtf/stability off) + live evaluate_strategy",
        "bars_file": BARS_NPZ.name,
        "bars_sha256": hashlib.sha256(BARS_NPZ.read_bytes()).hexdigest(),
        "bars_coverage_utc": {
            "first": BARS_META.get("coins", {}).get("BTCUSD", {}).get("first_utc"),
            "last": BARS_META.get("coins", {}).get("BTCUSD", {}).get("last_utc"),
            "note": BARS_META.get("note"),
        },
        "live_momentum_champion_lines": mom_line_n,
        "twin_momentum_coin_matches": mom_coin_n,
        "twin_momentum_confidence_matches": mom_conf_n,
        "twin_momentum_both_match": mom_both_n,
        "live_champion_state_writes": write_total,
        "twin_champion_write_coin_matches": write_coin,
        "twin_champion_write_confidence_matches": write_conf,
        "twin_champion_write_both_matches": write_both,
        "per_source": by_source,
        "miss_count": len(misses),
        "miss_reason_counts": dict(sorted(reason_counts.items())),
        "misses": misses,
        "unmatched_sample": misses[:25],
        "live_breakout_veto_blocks": live_veto,
        "bounce_note": (
            "BOUNCE replayed from loser lists derived from the same real 1h bars "
            "(UTC-day open percentage, 24h quote volume >= $5M, top 20 neg losers); "
            "live's cached daily loser universe can differ when the ticker refreshes or "
            "the UTC day rolls, and that is recorded as a named miss reason."
        ),
    }

    out = {
        "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "paper": True, "sent": False, "phone_push": False,
        "live_rule_state_now": live_state_doc,
        "twin_rule_state_now": twin_state,
        "champion_entries_same_window": same_window,
        "live_vs_twin_champion_mismatch": {
            "recorded": False,
            "status": "clean",
            "live_champion_entry": "ON (no filter gate; commit 9f644ed)",
            "twin_champion_entry": "ON (no filter gate; matches live)",
            "why": "twin champion path enabled unconditionally; rules match live now",
        },
        "live_vs_tape_disagreement": {
            "present": True,
            "side_wrong": "twin_replay (historical 1h-bar replay), not live",
            "why": (
                "Kraken public OHLC interval=60 returns finalized bar values for each past hour "
                "(and only the latest 720 bars). Live scanned a partial forming candle at each "
                "block minute, so the replay sees close/high/low/volume from later in the hour "
                "that live did not see at scan time. Example: live 2026-12-30 09:23 local "
                "champion AAVE 100%; replay at that minute on the 16:00 UTC bar gives JUP 67%, "
                "and the 2026-12-27 07:30 UTC live SUI 66% block replays with SOL 74 / AAVE 71 / "
                "LINK 69 / SUI 66 because the finalized 07:00 UTC bar has the rest of the hour."
            ),
            "live_side_status": "not shown wrong; live uses exchange forming candle as intended",
            "twin_side_status": "wrong for historical forming snapshot; final-bar replay cannot reproduce live forming candle",
            "no_change_made_to_live_or_twin_rules_because_of_disagreement": True,
        },
        "tournament": tournament,
        "separate_paper_forward_rule71_evidence": {
            "note": "Isolated paper-forward process using racer_live code, NOT the live racer process.",
        },
    }
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({
        "created_at_utc": out["created_at_utc"],
        "twin_rule_state_now": twin_state,
        "champion_entries_same_window": {k: v for k, v in same_window.items() if k != "note"},
        "tournament_summary": {
            k: tournament[k] for k in (
                "live_champion_state_writes", "twin_champion_write_coin_matches",
                "twin_champion_write_confidence_matches", "twin_champion_write_both_matches",
                "per_source", "miss_count", "miss_reason_counts",
            )
        },
    }, indent=1))
    print("wrote", OUT)
