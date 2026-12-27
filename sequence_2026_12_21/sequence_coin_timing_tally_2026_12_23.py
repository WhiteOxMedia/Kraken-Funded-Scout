"""Per-coin late/early entry and exit tally for the 13 contest coins (Rocky).

Paper only.  No live rule, book, bot, console, Rainforest job or phone push
changed.  sent:false.  No book started.

Anthony's rule is a running late/early tally per coin.  This is the same
tally as the AVAX timing study (98338ef), run for every contest coin with
each coin's own dip-rule settings.

Rule family (1m dip): AVAX/USD-style dip: 15-minute drop of 2.5%, turn up
from the coin's own low by its own pullback percent, entry at the next 1m
open (the push price), one position, full $1,000 order, stop wins
same-minute ties, goal / stop / hold from the coin's own settings.

Tally method (same as 98338ef):
  - Tape: race_bars_back.npz, days 0..223 (2026-01-01..2026-08-12, 224
    days).  Holdout days 92..122 are masked to NaN/invalid for every coin
    before any use and are never read.  Days 224..262 are not loaded.
  - Cost: flat 0.04% a side (0.08% round trip = $0.80 on $1,000), no
    commission, the same as the AVAX tally so the AVAX row repeats it.
    Each coin's own round-trip spread from spread_table.json is also
    reported (own_spread_net_usd).
  - Early/late tags: 5-minute window before and after the entry/exit bar
    (the fill price is the 0-minute point).  Entry late = the cheapest price
    in that window came before the entry; entry early = it came after; entry
    on time = the entry price was the cheapest.  Exit late = the highest
    price in the window came before the exit; exit early = it came after;
    exit on time = the exit fill was the highest.  Minutes = distance from
    the fill to the best price; percent = how much better that price was.
  - Shift scan (read only, no rule change): four waits (enter 1/3/5/10
    minutes after the turn-up bar) and eight exit shifts (sell 10/5/3/1
    minutes earlier, 1/3/5/10 minutes later).  Gain is dollars per trade on
    the $1,000 order vs the actual fill/exit, using closes of the 1m bars
    at that offset; wait = buying at that close instead of the entry price,
    sell shift = selling at that close with the same entry and the same
    0.08% round trip.  A coin is MARKED when a shift's mean gain is at
    least +$0.25 per trade for winners AND for losers (at least 5 trades in
    each group).  Near-miss = best shift has a positive mean in both groups
    but below the $0.25 bar.
  - Thin: fewer than 10 trades, or fewer than 5 winners, or fewer than 5
    losers.  Thin coins are not read for the shift scan.

Coin settings and where they come from:
  AVAXUSD  pullback 0.625%, goal 5%, stop 2%, hold 90m, push $0.10
           -> live paper book key watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90;
              frozen rule 98338ef / ad2789b control.
  ADAUSD   pullback 0.625%, goal 3%, stop 1.5%, hold 90m, push $1.00
           -> own-rule sweep 3055ca5 winner (also used in d400b0b, 873d242).
  ZECUSD   pullback 0.250%, goal 8%, stop 2%, hold 90m, push $1.00
           -> own-rule sweep 3055ca5 winner (also used in d400b0b, 873d242).
  HYPEUSD  pullback 0.500%, goal 5%, stop 3%, hold 120m, push $0.10
           -> own-rule sweep 3055ca5 winner.
  TAOUSD   pullback 0.625%, goal 8%, stop 2%, hold 60m, push $0.10
           -> own-rule sweep 3055ca5 winner.
  ETHUSD   pullback 1.000%, goal 8%, stop 2%, hold 90m, push $0.10
           -> own-rule sweep 3055ca5 winner.
  XRPUSD, SOLUSD, BTCUSD, SUIUSD, UNIUSD, NEARUSD, TRXUSD
           -> no own-rule setting yet (3055ca5 swept 5 coins only).  They
              use the shared AVAX dip rule from the multi-coin watch-list
              pool (ad1da35 / c4e10e4): pullback 0.625%, goal 5%, stop 2%,
              hold 90m, push $0.10.
The push figure is listed for reference only: this tally enters at the next
1m open after the turn-up bar (the 98338ef method), not on the watch-row
push path, so the push figure and the wait-for-push are not used here.

Outputs:
  sequence_2026_12_21/sweep_out/sequence_coin_timing_tally_rocky.json  (full)
  sequence_2026_12_21/SEQUENCE_COIN_TIMING_TALLY_ROCKY_REPORT.md
  sandbox/coin_timing_tally.json  (per-coin file beside coin_prediction_models.json)
  sandbox/coin_prediction_models.json  (adds a top-level timing_tally key;
      no existing key or model changed)
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_exit_study_2026_12_23 as E
import sequence_avaxdip_goal_forward_2026_12_23 as G
import sequence_avaxdip_tiers_2026_12_21 as S

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT_JSON = HERE / "sweep_out" / "sequence_coin_timing_tally_rocky.json"
OUT_MD = HERE / "SEQUENCE_COIN_TIMING_TALLY_ROCKY_REPORT.md"
SCOUT_TALLY = ROOT / "sandbox" / "coin_timing_tally.json"
SCOUT_MODELS = ROOT / "sandbox" / "coin_prediction_models.json"
SPREAD_TABLE = HERE / "spread_table.json"

Z = np.load(str(E.TAPE))
N_DAYS = 224
HOLD0, HOLD1 = 92, 123
FEE_RT_PCT = 0.08
ENTRY_MARKS = (1, 3, 5, 10)
EXIT_MARKS = (-10, -5, -3, -1, 1, 3, 5, 10)
TAG_WIN = 5
THIN_MIN_TRADES = 10
THIN_MIN_GROUP = 5
MARK_BAR_USD = 0.25

SHARED_SRC = ("shared AVAX dip rule from the multi-coin watch-list pool "
              "(ad1da35 / c4e10e4): goal 5%, stop 2%, hold 90m, pullback 0.625%; "
              "no own-rule setting yet")
SETTINGS = {
    "XRPUSD": dict(pullback=0.625, goal=5.0, stop=2.0, hold=90, push=0.10, own_rule=False, source=SHARED_SRC),
    "SOLUSD": dict(pullback=0.625, goal=5.0, stop=2.0, hold=90, push=0.10, own_rule=False, source=SHARED_SRC),
    "ETHUSD": dict(pullback=1.000, goal=8.0, stop=2.0, hold=90, push=0.10, own_rule=True,
                   source="own-rule sweep 3055ca5 winner: goal 8%, stop 2%, hold 90m, pullback 1.000%, push $0.10"),
    "BTCUSD": dict(pullback=0.625, goal=5.0, stop=2.0, hold=90, push=0.10, own_rule=False, source=SHARED_SRC),
    "ADAUSD": dict(pullback=0.625, goal=3.0, stop=1.5, hold=90, push=1.00, own_rule=True,
                   source="own-rule sweep 3055ca5 winner: goal 3%, stop 1.5%, hold 90m, pullback 0.625%, push $1.00 (also d400b0b, 873d242)"),
    "HYPEUSD": dict(pullback=0.500, goal=5.0, stop=3.0, hold=120, push=0.10, own_rule=True,
                    source="own-rule sweep 3055ca5 winner: goal 5%, stop 3%, hold 120m, pullback 0.500%, push $0.10"),
    "SUIUSD": dict(pullback=0.625, goal=5.0, stop=2.0, hold=90, push=0.10, own_rule=False, source=SHARED_SRC),
    "AVAXUSD": dict(pullback=0.625, goal=5.0, stop=2.0, hold=90, push=0.10, own_rule=True,
                    source="live h90 paper book watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90; frozen rule 98338ef / ad2789b control"),
    "UNIUSD": dict(pullback=0.625, goal=5.0, stop=2.0, hold=90, push=0.10, own_rule=False, source=SHARED_SRC),
    "NEARUSD": dict(pullback=0.625, goal=5.0, stop=2.0, hold=90, push=0.10, own_rule=False, source=SHARED_SRC),
    "TAOUSD": dict(pullback=0.625, goal=8.0, stop=2.0, hold=60, push=0.10, own_rule=True,
                   source="own-rule sweep 3055ca5 winner: goal 8%, stop 2%, hold 60m, pullback 0.625%, push $0.10"),
    "TRXUSD": dict(pullback=0.625, goal=5.0, stop=2.0, hold=90, push=0.10, own_rule=False, source=SHARED_SRC),
    "ZECUSD": dict(pullback=0.250, goal=8.0, stop=2.0, hold=90, push=1.00, own_rule=True,
                   source="own-rule sweep 3055ca5 winner: goal 8%, stop 2%, hold 90m, pullback 0.250%, push $1.00 (also d400b0b, 873d242)"),
}
COINS = ["XRPUSD", "SOLUSD", "ETHUSD", "BTCUSD", "ADAUSD", "HYPEUSD", "SUIUSD",
         "AVAXUSD", "UNIUSD", "NEARUSD", "TAOUSD", "TRXUSD", "ZECUSD"]


def load_spreads():
    d = json.loads(SPREAD_TABLE.read_text(encoding="utf-8"))
    pairs = d.get("pairs") or {}
    out = {}
    for coin in COINS:
        base = coin[:-3] if coin.endswith("USD") else coin
        row = pairs.get(coin) or pairs.get(base) or {}
        out[coin] = float(row.get("avg_pct")) if row.get("avg_pct") is not None else None
    return out


def load_coin(coin):
    n = N_DAYS * 1440
    a = {k: np.asarray(Z[f"{coin}_{k}"][:n], dtype=np.float64) for k in ("O", "H", "L", "C", "V")}
    ok = np.asarray(Z[f"{coin}_OK"][:n]).astype(bool)
    a["OK"] = ok
    a["valid"] = (ok & np.isfinite(a["C"]) & (a["C"] > 0) & np.isfinite(a["O"]) & (a["O"] > 0)
                  & np.isfinite(a["H"]) & (a["H"] > 0) & np.isfinite(a["L"]) & (a["L"] > 0))
    m = np.zeros(n, dtype=bool)
    m[HOLD0 * 1440:HOLD1 * 1440] = True
    for k in ("O", "H", "L", "C", "V"):
        a[k][m] = np.nan
    a["valid"] = a["valid"] & ~m
    a["OK"] = a["OK"] & ~m
    return a


def px_close(a, idx):
    idx = int(idx)
    if idx < 0 or idx >= len(a["C"]):
        return None
    c = float(a["C"][idx])
    return c if np.isfinite(c) and c > 0 else None


def analyze_coin(coin, spread_rt):
    st = SETTINGS[coin]
    a = load_coin(coin)
    spec = dict(key=coin, label="", kind="plain", goal=st["goal"], stop=st["stop"], hold=st["hold"])
    et, _ = S.gen_signals(a, 15, 0.025, st["pullback"] / 2.5, N_DAYS * 1440, 1)
    et = [int(x) for x in et]
    raw = E.build_raw(a, et, spec)
    seq = G.select_seq_strict(raw, 0)
    rows = []
    for t in seq:
        te = int(t["entry_minute"]); b = int(t["exit_minute"])
        ep = float(t["entry_px"]); xp = float(t["exit_base_px"])
        net = float(t["net_pct_base"])            # gross% - 0.08
        gross = net + FEE_RT_PCT
        net_own = gross - spread_rt if spread_rt is not None else None
        bef = {}
        aft = {}
        for d in ENTRY_MARKS:
            p = px_close(a, te - d)
            bef[d] = round((ep / p - 1.0) * 100.0, 4) if p else None
            p = px_close(a, te + d)
            aft[d] = round((p / ep - 1.0) * 100.0, 4) if p else None
        wait = {}
        for d in ENTRY_MARKS:
            p = px_close(a, te + d)
            wait[d] = round((ep / p - 1.0) * 100.0 * 10.0, 4) if p else None   # $ per $1,000 trade
        sell = {}
        for d in EXIT_MARKS:
            p = px_close(a, b + d)
            sell[d] = round((p / ep - 1.0) * 100.0 - FEE_RT_PCT - net, 4) if p else None  # % points = $10 per point
        we = [(0, ep)] + [(k, px_close(a, te + k)) for k in list(range(-TAG_WIN, 0)) + list(range(1, TAG_WIN + 1))]
        we = [(k, p) for k, p in we if p is not None]
        kmin, pmin = min(we, key=lambda kp: (kp[1], abs(kp[0])))
        wx = [(0, xp)] + [(k, px_close(a, b + k)) for k in list(range(-TAG_WIN, 0)) + list(range(1, TAG_WIN + 1))]
        wx = [(k, p) for k, p in wx if p is not None]
        kmax, pmax = max(wx, key=lambda kp: (kp[1], -abs(kp[0])))
        rows.append({
            "trade_no": len(rows) + 1,
            "entry_day": int(t["entry_day"]), "exit_day": int(t["exit_day"]),
            "entry_iso": G._iso(E.DT0, te), "exit_iso": G._iso(E.DT0, b),
            "outcome": t["outcome"],
            "entry_px": round(ep, 6), "exit_px": round(xp, 6),
            "net_pct": round(net, 4), "pnl_usd": round(net * 10.0, 4),
            "net_own_spread_pct": round(net_own, 4) if net_own is not None else None,
            "pnl_own_spread_usd": round(net_own * 10.0, 4) if net_own is not None else None,
            "group": "winner" if net > 0 else "loser",
            "entry_before_pct": {str(d): bef[d] for d in ENTRY_MARKS},
            "entry_after_pct": {str(d): aft[d] for d in ENTRY_MARKS},
            "wait_gain_usd": {str(d): wait[d] for d in ENTRY_MARKS},
            "sell_shift_usd": {str(d): sell[d] for d in EXIT_MARKS},
            "entry_tag": "on time" if kmin == 0 else ("late" if kmin < 0 else "early"),
            "entry_best_min": int(kmin),
            "entry_best_pct": round((ep - pmin) / ep * 100.0, 4),
            "exit_tag": "on time" if kmax == 0 else ("late" if kmax < 0 else "early"),
            "exit_best_min": int(kmax),
            "exit_best_pct": round((pmax - xp) / xp * 100.0, 4),
        })
    for r in rows:
        assert not (HOLD0 <= r["entry_day"] < HOLD1), (coin, r)
        assert not (HOLD0 <= r["exit_day"] < HOLD1), (coin, r)
    return {"signals": len(et), "rows": rows}


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(float(np.mean(xs)), 4) if xs else None


def tag_summary(rows, side, tag):
    xs = [r for r in rows if r[side + "_tag"] == tag]
    if not xs:
        return {"n": 0, "mean_min": None, "mean_pct": None}
    return {"n": len(xs),
            "mean_min": round(float(np.mean([abs(r[side + "_best_min"]) for r in xs])), 2),
            "mean_pct": round(float(np.mean([r[side + "_best_pct"] for r in xs])), 2)}


def shift_scan(rows):
    W = [r for r in rows if r["group"] == "winner"]
    L = [r for r in rows if r["group"] == "loser"]
    out = []
    if len(W) < THIN_MIN_GROUP or len(L) < THIN_MIN_GROUP:
        return {"readable": False, "shifts": [], "best": None, "marked": False, "near_miss": False}
    for d in ENTRY_MARKS:
        wv = [r["wait_gain_usd"][str(d)] for r in W if r["wait_gain_usd"][str(d)] is not None]
        lv = [r["wait_gain_usd"][str(d)] for r in L if r["wait_gain_usd"][str(d)] is not None]
        if len(wv) >= THIN_MIN_GROUP and len(lv) >= THIN_MIN_GROUP:
            wm = round(float(np.mean(wv)), 2); lm = round(float(np.mean(lv)), 2)
            out.append({"shift": f"wait_{d}", "plain": f"wait {d} more minute{'s' if d > 1 else ''} after the turn up",
                        "kind": "wait", "minutes": d, "winners_usd": wm, "losers_usd": lm, "min_usd": min(wm, lm)})
    for d in EXIT_MARKS:
        wv = [r["sell_shift_usd"][str(d)] for r in W if r["sell_shift_usd"][str(d)] is not None]
        lv = [r["sell_shift_usd"][str(d)] for r in L if r["sell_shift_usd"][str(d)] is not None]
        if len(wv) >= THIN_MIN_GROUP and len(lv) >= THIN_MIN_GROUP:
            wm = round(float(np.mean(wv)), 2); lm = round(float(np.mean(lv)), 2)
            lab = (f"sell {abs(d)} minute{'s' if abs(d) > 1 else ''} earlier" if d < 0
                   else f"sell {d} minute{'s' if d > 1 else ''} later")
            out.append({"shift": f"sell_{d:+d}", "plain": lab, "kind": "sell", "minutes": d,
                        "winners_usd": wm, "losers_usd": lm, "min_usd": min(wm, lm)})
    best = max(out, key=lambda x: (x["min_usd"], x["winners_usd"] + x["losers_usd"])) if out else None
    marked = bool(best and best["min_usd"] >= MARK_BAR_USD)
    near = bool(best and best["min_usd"] > 0 and not marked)
    return {"readable": True, "shifts": out, "best": best, "marked": marked, "near_miss": near}


def summarize_coin(coin, spread_rt, an):
    st = SETTINGS[coin]
    rows = an["rows"]
    W = [r for r in rows if r["group"] == "winner"]
    L = [r for r in rows if r["group"] == "loser"]
    net = round(sum(r["pnl_usd"] for r in rows), 2)
    outcomes = {}
    for r in rows:
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
    own_rows = [r for r in rows if r["pnl_own_spread_usd"] is not None]
    thin_reasons = []
    if len(rows) < THIN_MIN_TRADES:
        thin_reasons.append(f"trades {len(rows)} < {THIN_MIN_TRADES}")
    if len(W) < THIN_MIN_GROUP:
        thin_reasons.append(f"winners {len(W)} < {THIN_MIN_GROUP}")
    if len(L) < THIN_MIN_GROUP:
        thin_reasons.append(f"losers {len(L)} < {THIN_MIN_GROUP}")
    thin = bool(thin_reasons)
    scan = shift_scan(rows)

    def groups(grp):
        return {
            "n": len(grp),
            "entry": {"late": tag_summary(grp, "entry", "late"),
                      "early": tag_summary(grp, "entry", "early"),
                      "on_time": tag_summary(grp, "entry", "on time")},
            "exit": {"late": tag_summary(grp, "exit", "late"),
                     "early": tag_summary(grp, "exit", "early"),
                     "on_time": tag_summary(grp, "exit", "on time")},
        }

    summary = {
        "coin": coin,
        "settings": {"pullback_pct": st["pullback"], "goal_pct": st["goal"],
                     "stop_pct": st["stop"], "hold_min": st["hold"],
                     "push_usd_ref": st["push"], "has_own_rule": st["own_rule"]},
        "source": st["source"],
        "own_spread_rt_pct": spread_rt,
        "signals": an["signals"],
        "trades": len(rows), "winners": len(W), "losers": len(L),
        "net_usd": net,
        "net_own_spread_usd": round(sum(r["pnl_own_spread_usd"] for r in own_rows), 2) if own_rows else None,
        "winners_own_spread": sum(1 for r in own_rows if r["net_own_spread_pct"] > 0) if own_rows else None,
        "losers_own_spread": sum(1 for r in own_rows if r["net_own_spread_pct"] <= 0) if own_rows else None,
        "outcomes": outcomes,
        "fees_paid_usd": round(len(rows) * 0.80, 2),
        "thin": thin, "thin_reasons": thin_reasons,
        "groups": {"losers": groups(L), "winners": groups(W)},
        "shift_scan": {"readable": scan["readable"], "bar_usd": MARK_BAR_USD,
                       "marked": scan["marked"], "near_miss": scan["near_miss"],
                       "best": scan["best"],
                       "mark": ("thin" if thin else ("marked" if scan["marked"]
                                                     else ("near_miss" if scan["near_miss"] else "no"))),
                       "shifts": scan["shifts"]},
    }
    return summary


def main():
    t0 = time.time()
    spreads = load_spreads()
    coin_docs = {}
    detail_rows = {}
    for coin in COINS:
        an = analyze_coin(coin, spreads[coin])
        coin_docs[coin] = summarize_coin(coin, spreads[coin], an)
        detail_rows[coin] = an["rows"]
        d = coin_docs[coin]
        print(f"{coin:8s} P={d['settings']['pullback_pct']:<5g} G={d['settings']['goal_pct']:<3g} "
              f"S={d['settings']['stop_pct']:<4g} H={d['settings']['hold_min']:<3d} "
              f"tr={d['trades']:3d} W={d['winners']:2d} L={d['losers']:2d} net={d['net_usd']:8.2f} "
              f"own={d['net_own_spread_usd']} thin={d['thin']} mark={d['shift_scan']['mark']}"
              + (f" best={d['shift_scan']['best']['plain']} W {d['shift_scan']['best']['winners_usd']:+.2f} "
                 f"L {d['shift_scan']['best']['losers_usd']:+.2f}" if d['shift_scan']['best'] else ""),
              flush=True)

    # Cross-checks: AVAX row must repeat the 98338ef tally exactly.
    av = coin_docs["AVAXUSD"]
    assert av["trades"] == 32 and av["winners"] == 22 and av["losers"] == 10, av
    assert abs(av["net_usd"] - 309.28) < 0.05, av["net_usd"]
    aw = av["groups"]["winners"]; al = av["groups"]["losers"]
    assert [aw["entry"][k]["n"] for k in ("late", "early", "on_time")] == [20, 2, 0]
    assert [al["entry"][k]["n"] for k in ("late", "early", "on_time")] == [4, 5, 1]
    assert [aw["exit"][k]["n"] for k in ("late", "early", "on_time")] == [12, 7, 3]
    assert [al["exit"][k]["n"] for k in ("late", "early", "on_time")] == [7, 3, 0]
    assert av["outcomes"] == {"stop": 5, "goal": 3, "time": 24}, av["outcomes"]
    assert abs(av["net_own_spread_usd"] - 323.72) < 0.05, av["net_own_spread_usd"]
    assert av["shift_scan"]["mark"] == "no", av["shift_scan"]["best"]
    # Other coins (from the probe; deterministic on the masked tape).
    exp = {"XRPUSD": (18, 8, 10, -20.67), "SOLUSD": (26, 13, 13, 73.55), "ETHUSD": (20, 13, 7, 222.65),
           "BTCUSD": (7, 5, 2, 41.05), "ADAUSD": (31, 14, 17, 74.27), "HYPEUSD": (51, 27, 24, 279.28),
           "SUIUSD": (50, 26, 24, -34.40), "UNIUSD": (61, 29, 32, 27.98), "NEARUSD": (90, 43, 47, 63.88),
           "TAOUSD": (77, 38, 39, 136.38), "TRXUSD": (1, 0, 1, -0.78), "ZECUSD": (182, 80, 102, 406.11)}
    for c, (n, w, l, net) in exp.items():
        d = coin_docs[c]
        assert (d["trades"], d["winners"], d["losers"]) == (n, w, l), (c, d["trades"], d["winners"], d["losers"])
        assert abs(d["net_usd"] - net) < 0.05, (c, d["net_usd"])
    assert [c for c in COINS if coin_docs[c]["thin"]] == ["BTCUSD", "TRXUSD"]
    marked = [c for c in COINS if coin_docs[c]["shift_scan"]["mark"] == "marked"]
    near = [c for c in COINS if coin_docs[c]["shift_scan"]["mark"] == "near_miss"]
    assert marked == [], marked
    assert near == ["XRPUSD", "ETHUSD", "ADAUSD", "NEARUSD", "TAOUSD", "ZECUSD"], near
    for c in COINS:
        for r in detail_rows[c]:
            assert not (HOLD0 <= r["entry_day"] < HOLD1), (c, r)
            assert not (HOLD0 <= r["exit_day"] < HOLD1), (c, r)
    print("cross-checks OK", flush=True)

    created = datetime.now(timezone.utc).isoformat()
    readable = [c for c in COINS if not coin_docs[c]["thin"]]
    strongest = max(readable, key=lambda c: coin_docs[c]["net_usd"])
    weakest = min(readable, key=lambda c: coin_docs[c]["net_usd"])
    thin_list = [c for c in COINS if coin_docs[c]["thin"]]
    near_detail = []
    for c in near:
        b = coin_docs[c]["shift_scan"]["best"]
        near_detail.append({"coin": c, "shift": b["plain"], "winners_usd": b["winners_usd"],
                            "losers_usd": b["losers_usd"], "min_usd": b["min_usd"]})
    near_detail.sort(key=lambda x: -x["min_usd"])
    lift = None
    for c in readable:
        for s in coin_docs[c]["shift_scan"]["shifts"]:
            if s["winners_usd"] >= 0 and s["losers_usd"] > 0 and (lift is None or s["losers_usd"] > lift[2]):
                lift = (c, s["plain"], s["losers_usd"], s["winners_usd"])

    def counts_line(c):
        d = coin_docs[c]
        return (f"{c} P {d['settings']['pullback_pct']:g}% G {d['settings']['goal_pct']:g}% "
                f"S {d['settings']['stop_pct']:g}% H {d['settings']['hold_min']}m, {d['trades']} trades, "
                f"{d['winners']} winners, {d['losers']} losers, net {usd_signed(d['net_usd'])}")

    # Per-coin file for the Scout and Overwatch (same folder as coin_prediction_models.json).
    per_coin_file = {
        "format": "scout_coin_timing_tally_v1",
        "kind": "per_coin_late_early_entry_exit_tally",
        "paper_only": True, "sent": False, "phone_push": False, "live_config_changed": False,
        "description": "Per-coin running late/early entry and exit tally on the 1m dip rule, "
                       "one record per contest coin. Paper only; no live rule or book changed.",
        "created_at": created, "updated_at": created,
        "worker": "Rocky", "branch": "sandbox-results",
        "source_report": "sequence_2026_12_21/SEQUENCE_COIN_TIMING_TALLY_ROCKY_REPORT.md",
        "source_json": "sequence_2026_12_21/sweep_out/sequence_coin_timing_tally_rocky.json",
        "tally_method": "Same as the AVAX timing study 98338ef: next 1m open entry, 1m closes, 5-minute "
                        "window for the early/late tag, flat 0.04% a side (0.08% round trip), tuned tape "
                        "days 0..223 with holdout days 92..122 masked.",
        "definitions": {
            "entry_late": "cheapest price in the 5 minutes around the entry (entry price included) came before the entry",
            "entry_early": "cheapest price in that window came after the entry",
            "entry_on_time": "the entry price was the cheapest in the window",
            "exit_late": "highest price in the 5 minutes around the exit (exit fill included) came before the exit",
            "exit_early": "highest price in that window came after the exit",
            "exit_on_time": "the exit fill was the highest in the window",
            "minutes": "distance in minutes from the fill to the best price",
            "percent": "how much cheaper the best buy was than the entry fill (entry) or how much higher the best sell was than the exit fill (exit)",
        },
        "thin_rule": f"thin when trades < {THIN_MIN_TRADES} or winners < {THIN_MIN_GROUP} or losers < {THIN_MIN_GROUP}",
        "shift_mark_rule": f"marked when a shift's mean gain is at least +${MARK_BAR_USD:.2f} per $1,000 trade for winners and for losers (at least {THIN_MIN_GROUP} trades in each group); near_miss when both means are positive but below the bar",
        "coin_order": COINS,
        "marked_coins": marked,
        "near_miss_coins": near_detail,
        "thin_coins": thin_list,
        "strongest_readable": {"coin": strongest, "net_usd": coin_docs[strongest]["net_usd"]},
        "weakest_readable": {"coin": weakest, "net_usd": coin_docs[weakest]["net_usd"]},
        "coins": {c: coin_docs[c] for c in COINS},
    }
    SCOUT_TALLY.parent.mkdir(parents=True, exist_ok=True)
    SCOUT_TALLY.write_text(json.dumps(per_coin_file, indent=1), encoding="utf-8")

    # Add the compact per-coin summary to coin_prediction_models.json (no existing key changed).
    models_doc = json.loads(SCOUT_MODELS.read_text(encoding="utf-8"))
    old_keys = {k: models_doc[k] for k in list(models_doc.keys())}
    models_doc["timing_tally_file"] = "coin_timing_tally.json"
    models_doc["timing_tally_updated_at"] = created
    models_doc["timing_tally"] = {
        "format": "scout_coin_timing_tally_v1",
        "description": "Per-coin late/early entry and exit tally on the 1m dip rule (full record in coin_timing_tally.json).",
        "created_at": created,
        "rule": "1m dip: 15-minute drop 2.5%, turn up by the coin's pullback, next 1m open entry, goal/stop/hold from the coin's own settings",
        "cost": "flat 0.04% a side (0.08% round trip), same as the AVAX tally 98338ef; own-spread net also listed",
        "thin_rule": per_coin_file["thin_rule"],
        "shift_mark_rule": per_coin_file["shift_mark_rule"],
        "marked_coins": marked,
        "near_miss_coins": [x["coin"] for x in near_detail],
        "thin_coins": thin_list,
        "coins": {
            c: {
                "settings": coin_docs[c]["settings"], "source": coin_docs[c]["source"],
                "trades": coin_docs[c]["trades"], "winners": coin_docs[c]["winners"],
                "losers": coin_docs[c]["losers"], "net_usd": coin_docs[c]["net_usd"],
                "net_own_spread_usd": coin_docs[c]["net_own_spread_usd"],
                "entry_late_winners": coin_docs[c]["groups"]["winners"]["entry"]["late"]["n"],
                "entry_early_winners": coin_docs[c]["groups"]["winners"]["entry"]["early"]["n"],
                "entry_late_losers": coin_docs[c]["groups"]["losers"]["entry"]["late"]["n"],
                "entry_early_losers": coin_docs[c]["groups"]["losers"]["entry"]["early"]["n"],
                "exit_late_winners": coin_docs[c]["groups"]["winners"]["exit"]["late"]["n"],
                "exit_early_winners": coin_docs[c]["groups"]["winners"]["exit"]["early"]["n"],
                "exit_late_losers": coin_docs[c]["groups"]["losers"]["exit"]["late"]["n"],
                "exit_early_losers": coin_docs[c]["groups"]["losers"]["exit"]["early"]["n"],
                "thin": coin_docs[c]["thin"], "thin_reasons": coin_docs[c]["thin_reasons"],
                "shift_mark": coin_docs[c]["shift_scan"]["mark"],
                "best_shift": coin_docs[c]["shift_scan"]["best"],
            } for c in COINS
        },
    }
    for k, v in old_keys.items():
        if k in ("timing_tally", "timing_tally_file", "timing_tally_updated_at"):
            continue
        assert models_doc[k] == v, f"coin_prediction_models.json key changed: {k}"
    SCOUT_MODELS.write_text(json.dumps(models_doc, indent=1), encoding="utf-8")
    print(f"wrote {SCOUT_TALLY}")
    print(f"updated {SCOUT_MODELS} (added timing_tally keys only)")

    bar_line = (
        "**No coin is marked: no coin shows a timing shift that pays on both winners and losers "
        f"at ${MARK_BAR_USD:.2f} or more per $1,000 trade.** "
        + (f"The largest weakest-group gain is {near_detail[0]['coin']} {near_detail[0]['shift']} "
           f"(winners {usd_signed(near_detail[0]['winners_usd'])}, losers "
           f"{usd_signed(near_detail[0]['losers_usd'])} per trade)." if near_detail else "")
        + (f" The largest loser lift without a winner loss is {lift[1]} on {lift[0]} "
           f"(losers {usd_signed(lift[2])}, winners {usd_signed(lift[3])} per trade, "
           f"{coin_docs[lift[0]]['trades']} trades)." if lift else "")
        + " In every readable coin, waiting after the turn up helps losers and hurts winners, and "
          "selling earlier helps losers and hurts winners.")
    shift_sentence = (
        "The scan shows one pattern everywhere: losers are early on entry (price keeps falling after "
        "the buy) and late on exit (the top is before the sell), while winners are late on entry and "
        "mixed on exit. So every wait and every earlier sale helps losers and costs winners; the two "
        "groups move the same way around exits and the wrong way around entries. No rule was changed.")
    limits = [
        "Tally method matches the AVAX tally (98338ef): entry at the next 1m open after the turn-up bar, "
        "1m closes, 5-minute window for the early/late tag, flat 0.04% a side (0.08% round trip), no "
        "commission. The AVAX row therefore repeats 98338ef exactly (32 trades, 22 winners, 10 losers, "
        "+$309.28). The own-spread net column uses each coin's round-trip spread from spread_table.json; "
        "it changes net dollars and can flip a near-zero trade between winner and loser.",
        "Holdout days 92..122 are masked to NaN/invalid for every coin, as in 98338ef. Masking breaks the "
        "dip state machine differently per coin, so signal counts differ from the unmasked multi-coin pool "
        "report (ad1da35). Days 224..262 are not loaded.",
        "Entry is the next 1m open, not the watch-row push path. Each coin's push figure (section 2) is for "
        "reference only and its paper book's watch-row trade count differs from this tally.",
        "Six coins use their own setting: five from the per-coin own-rule sweep 3055ca5 (ETH, ADA, HYPE, "
        "TAO, ZEC) and AVAX from the live h90 paper book. The other seven (XRP, SOL, BTC, SUI, UNI, NEAR, TRX) have no own-rule setting yet; they "
        "use the shared AVAX dip rule from the multi-coin watch-list pool (ad1da35/c4e10e4). Their rows "
        "say how the shared rule behaves on those coins, not a tuned rule.",
        "Thin coins are marked and not read for the shift scan: BTCUSD (7 trades, 2 losers) and TRXUSD "
        "(1 trade, 1 loser). 1m bar gaps (BTCUSD has 7 signals on the masked tape, TRXUSD 1) cause this.",
        "The shift scan is a what-if measurement with look-ahead (it uses prices after the entry or exit) "
        "and is in-sample on the same 224-day tape used for every coin. It is a screen for candidates, "
        "not a rule test; the $0.25-per-trade bar is a reading aid, not a proven cost threshold.",
        "All coins are one coin at a time, no swap, one position, full $1,000 order, stop wins minus "
        "same-minute ties. 1m OHLC bars cannot show the order inside a minute; the timing marks are "
        "accurate to about one minute.",
        "Tuned tape only (days 0..223): the tally shows the past record of each coin's rule, not a "
        "forward test. No live rule, book, bot, console, Rainforest job or phone push changed.",
    ]
    doc = {
        "study": "13-coin late/early entry and exit tally on the 1m dip rule (same tally as the AVAX timing study 98338ef)",
        "created_utc": created, "branch": "sandbox-results", "worker": "Rocky",
        "paper_only": True, "sent": False, "live_changed": False,
        "coin_order": COINS,
        "settings_sources": {c: {"settings": coin_docs[c]["settings"], "source": coin_docs[c]["source"]} for c in COINS},
        "cost": {"fee_pct_per_side": 0.04, "fee_pct_round_trip": FEE_RT_PCT, "commission": 0.0,
                 "own_spread_rt_pct": spreads},
        "tapes": {"start_day": 0, "days": N_DAYS, "first_date": "2026-01-01", "last_date": "2026-08-12",
                  "holdout": "days 92..122 masked to NaN/invalid for every coin", "unseen": "days 224..262 not loaded"},
        "definitions": per_coin_file["definitions"],
        "thin_rule": per_coin_file["thin_rule"], "shift_mark_rule": per_coin_file["shift_mark_rule"],
        "mark_bar_usd": MARK_BAR_USD,
        "coins": coin_docs,
        "trades": detail_rows,
        "marked_coins": marked, "near_miss_coins": near_detail, "thin_coins": thin_list,
        "strongest_readable": {"coin": strongest, "net_usd": coin_docs[strongest]["net_usd"]},
        "weakest_readable": {"coin": weakest, "net_usd": coin_docs[weakest]["net_usd"]},
        "lambda_lift": ({"coin": lift[0], "shift": lift[1], "losers_usd": lift[2], "winners_usd": lift[3]}
                       if lift else None),
        "shift_sentence": bar_line + " " + shift_sentence,
        "limits": limits,
        "sandbox_files": {"coin_timing_tally.json": "sandbox/coin_timing_tally.json",
                          "coin_prediction_models.json": "sandbox/coin_prediction_models.json (adds top-level timing_tally keys only)"},
        "verdict_text": bar_line,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print("shift:", bar_line)
    print(f"strongest readable: {strongest} ({usd_signed(coin_docs[strongest]['net_usd'])}); "
          f"weakest readable: {weakest} ({usd_signed(coin_docs[weakest]['net_usd'])})")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


def usd_signed(x):
    if x is None:
        return "-"
    return ("-$" if x < 0 else "+$") + f"{abs(x):,.2f}"


def fmt_tag(t):
    if not t["n"]:
        return "0"
    return f"{t['n']} ({t['mean_min']:.1f}m, {t['mean_pct']:.2f}%)"


def build_report(doc):
    L = []
    A = L.append
    coins = doc["coins"]
    A("# 13-coin late/early entry and exit tally (Rocky)")
    A("")
    A(f"- Created: {doc['created_utc']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, "
      "console, Rainforest job or phone push changed. No book started.")
    A("- Rule family: 1m dip (AVAX-style): 15-minute drop of 2.5%, turn up from the coin's own low "
      "by its own pullback percent, entry at the next 1m open (the push price), one position, full "
      "$1,000 order, stop wins same-minute ties. Goal, stop, hold and pullback are the coin's own "
      "settings (section 2).")
    A("- Tally method (same as the AVAX timing study `98338ef`): 1m bar closes, 5-minute window for "
      "the early/late tag, flat 0.04% a side (0.08% round trip = $0.80 on $1,000), no commission. "
      "The AVAX row repeats `98338ef` exactly.")
    A("- Tape: days 0..223 (2026-01-01..2026-08-12, 224 days) of `race_bars_back.npz`. Holdout days "
      "92..122 are masked to NaN/invalid for every coin before any use and are never read. Days "
      "224..262 are not loaded.")
    A("- Net $ = sum of trade P&L on the full $1,000 order at flat 0.08% round trip. Net $ own spread "
      "= the same with the coin's own round-trip spread from `spread_table.json`.")
    A(f"- Thin rule: fewer than {THIN_MIN_TRADES} trades, or fewer than {THIN_MIN_GROUP} winners, "
      f"or fewer than {THIN_MIN_GROUP} losers. Thin coins are marked and not read for the shift scan.")
    A("")
    A("## 1. What early and late mean (same as the AVAX tally)")
    A("")
    A(f"- **Entry late**: the cheapest price in the {TAG_WIN} minutes before and after the entry "
      "(entry price included) came **before** the entry. We bought after the low; an earlier buyer "
      "paid less.")
    A(f"- **Entry early**: the cheapest price in that window came **after** the entry. We bought "
      "before the price stopped falling; a later buyer paid less.")
    A("- **Entry on time**: the entry price itself was the cheapest in the window.")
    A(f"- **Exit late**: the highest price in the {TAG_WIN} minutes around the exit (exit fill "
      "included) came **before** the exit. We sold after the top; an earlier seller got more.")
    A(f"- **Exit early**: the highest price in that window came **after** the exit. We sold before "
      "the top; a later seller got more.")
    A("- **Exit on time**: the exit fill was the highest price in the window.")
    A("- **Minutes** = distance from the fill to the best price. **Percent** = how much cheaper the "
      "best buy was than the entry fill (entry), or how much higher the best sell was than the exit "
      "fill (exit).")
    A("")
    A("## 2. Coin settings and where they came from")
    A("")
    A("| Coin | Pullback | Goal | Stop | Hold | Push (ref) | Own rule? | Settings source |")
    A("|---|---:|---:|---:|---:|---:|---|---|")
    for c in doc["coin_order"]:
        s = coins[c]["settings"]
        A(f"| {c} | {s['pullback_pct']:g}% | {s['goal_pct']:g}% | {s['stop_pct']:g}% | "
          f"{s['hold_min']}m | ${s['push_usd_ref']:.2f} | {'yes' if s['has_own_rule'] else 'no'} | "
          f"{coins[c]['source']} |")
    A("")
    A("- **Headers:** pullback = turn up from the coin's own dip low; goal and stop = percent of the "
      "entry price; hold = minutes; push = the coin's watch-row push figure for reference.")
    A("- **Where the sources live:** own-rule settings for HYPE, ADA, ZEC, TAO and ETH come from the "
      "per-coin own-rule sweep `3055ca5` (`SEQUENCE_COIN_OWN_RULE_SWEEP_RAMBO_REPORT.md`, JSON "
      "`sweep_out/sequence_coin_own_rule_sweep_rambo.json`); ADA and ZEC also ran in the combined "
      "book `d400b0b`/`873d242`. AVAX comes from the live h90 paper book key "
      "`watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90` and the frozen rule `98338ef`/`ad2789b`. "
      "XRP, SOL, BTC, SUI, UNI, NEAR and TRX have no own-rule setting (the sweep covered 5 coins "
      "only); they use the shared AVAX dip rule from the multi-coin watch-list pool `ad1da35` / "
      "`c4e10e4` (pullback 0.625%, goal 5%, stop 2%, hold 90m, push $0.10).")
    A("- The push figure is for reference only. This tally enters at the next 1m open after the "
      "turn-up bar (the `98338ef` method), not on the watch-row push path, so the push figure and "
      "the wait-for-push are not used here.")
    A("")
    A("## 3. Per-coin tally, losers and winners side by side")
    A("")
    A("| Coin | Trades | Winners | Losers | Net $ | Net $ own spread | Entry late W/L | Entry early W/L "
      "| Entry on time W/L | Exit late W/L | Exit early W/L | Exit on time W/L | Thin |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for c in doc["coin_order"]:
        d = coins[c]
        w = d["groups"]["winners"]; l = d["groups"]["losers"]

        def wl(side, tag):
            return f"{w[side][tag]['n']} / {l[side][tag]['n']}"
        own = "-" if d["net_own_spread_usd"] is None else usd_signed(d["net_own_spread_usd"])
        A(f"| {c} | {d['trades']} | {d['winners']} | {d['losers']} | {usd_signed(d['net_usd'])} | "
          f"{own} | {wl('entry', 'late')} | {wl('entry', 'early')} | {wl('entry', 'on_time')} | "
          f"{wl('exit', 'late')} | {wl('exit', 'early')} | {wl('exit', 'on_time')} | "
          f"{'THIN' if d['thin'] else 'no'} |")
    A("")
    A("- W/L = winners / losers. Entry and exit counts use the 5-minute window (section 1).")
    A("- AVAX repeats the `98338ef` tally exactly: 32 trades, 22 winners, 10 losers, +$309.28, entry "
      "winners 20 late / 2 early / 0 on time, entry losers 4 / 5 / 1, exit winners 12 / 7 / 3, exit "
      "losers 7 / 3 / 0, exits stop 5 / goal 3 / time 24.")
    A(f"- Strongest readable coin by net $: **{doc['strongest_readable']['coin']}** "
      f"({usd_signed(doc['strongest_readable']['net_usd'])}). Weakest readable coin by net $: "
      f"**{doc['weakest_readable']['coin']}** ({usd_signed(doc['weakest_readable']['net_usd'])}).")
    A("")
    A("## 4. Full counts with minutes and percent (winners and losers)")
    A("")
    A("Each late/early cell shows the count and, in brackets, the mean distance in minutes and the "
      "mean percent better than the fill. On time shows the count only.")
    A("")
    A("| Coin | Group | n | Entry late | Entry early | Entry on time | Exit late | Exit early | Exit on time |")
    A("|---|---|---:|---|---|---:|---|---|---:|")
    for c in doc["coin_order"]:
        d = coins[c]
        for gname, lab in (("losers", "Losers"), ("winners", "Winners")):
            g = d["groups"][gname]
            A(f"| {c} | {lab} | {g['n']} | {fmt_tag(g['entry']['late'])} | {fmt_tag(g['entry']['early'])} | "
              f"{g['entry']['on_time']['n']} | {fmt_tag(g['exit']['late'])} | {fmt_tag(g['exit']['early'])} | "
              f"{g['exit']['on_time']['n']} |")
    A("")
    A("## 5. Timing shift scan — would any shift pay on both winners and losers?")
    A("")
    A("- **Test:** for each readable coin, four waits (enter 1, 3, 5, 10 minutes after the turn-up "
      "bar) and eight exit shifts (sell 10, 5, 3, 1 minutes earlier; 1, 3, 5, 10 minutes later). "
      "Gain is dollars per trade on the $1,000 order vs the actual fill or exit, using the close of "
      "the bar at that offset: a wait buys at that later close instead of the entry price; a sell "
      "shift sells at that close with the same entry and the same 0.08% round trip. Positive = the "
      "shift adds money.")
    A(f"- **Mark rule (set before reading):** a coin is **marked** when a shift's mean gain is at "
      f"least +${MARK_BAR_USD:.2f} per $1,000 trade for winners **and** for losers (at least "
      f"{THIN_MIN_GROUP} trades in each group). A **near-miss** is a shift that is positive for both "
      f"groups but below that bar.")
    A(f"- **Result:** {doc['verdict_text']}")
    A("")
    A("| Coin | Readable? | Best shift (by weakest group) | Winners $/trade | Losers $/trade | Weakest $/trade | Mark |")
    A("|---|---|---|---:|---:|---:|---|")
    for c in doc["coin_order"]:
        d = coins[c]
        ss = d["shift_scan"]
        if not ss["readable"]:
            A(f"| {c} | no (thin) | - | - | - | - | thin |")
            continue
        b = ss["best"]
        A(f"| {c} | yes | {b['plain']} | {b['winners_usd']:+.2f} | {b['losers_usd']:+.2f} | "
          f"{b['min_usd']:+.2f} | {ss['mark']} |")
    A("")
    A("- **What the scan shows:** in every readable coin, waiting after the turn up helps losers "
      "(the price keeps falling after entry on losing trades) and hurts winners (the price keeps "
      "rising after entry on winning trades). Selling earlier helps losers (the top is before the "
      "exit on most losing trades) and hurts winners. The full 12-shift table for every coin is in "
      "the JSON.")
    if doc["near_miss_coins"]:
        A("- **Near-misses (positive for both groups, below the $0.25 bar):** " + "; ".join(
            f"{x['coin']} {x['shift']} (winners {x['winners_usd']:+.2f}, losers {x['losers_usd']:+.2f})"
            for x in doc["near_miss_coins"]) + ".")
    A("- No rule was changed. No coin is marked.")
    A("")
    A("## 6. Thin coins")
    A("")
    for c in doc["thin_coins"]:
        d = coins[c]
        A(f"- **{c} — THIN**: trades {d['trades']}, winners {d['winners']}, losers {d['losers']}, "
          f"net {usd_signed(d['net_usd'])}. Reason: {', '.join(d['thin_reasons'])}.")
    A("- The other 11 coins are readable (at least 10 trades and at least 5 in each group). BTCUSD "
      "has only 7 signals on the masked tape and TRXUSD 1, because of 1m bar gaps.")
    A("")
    A("## 7. Files saved for the Scout and Overwatch")
    A("")
    A("- `sandbox/coin_timing_tally.json` — the per-coin tally file (all 13 coins: settings, "
      "source, counts, minutes, percent, thin mark, shift mark). The Scout console reads per-coin "
      "model data from `sandbox/coin_prediction_models.json`, so this file sits beside it.")
    A("- `sandbox/coin_prediction_models.json` — added a top-level `timing_tally` block (compact "
      "per-coin summary, same numbers), plus `timing_tally_file` and `timing_tally_updated_at`. No "
      "existing key or model was changed (checked in the script).")
    A("- `sequence_2026_12_21/sweep_out/sequence_coin_timing_tally_rocky.json` — full study JSON "
      "(per-trade rows, all shifts, all coins).")
    A("- `sequence_2026_12_21/SEQUENCE_COIN_TIMING_TALLY_ROCKY_REPORT.md` — this report.")
    A("- `sequence_2026_12_21/sequence_coin_timing_tally_2026_12_23.py` — script.")
    A("")
    A("## 8. Limits")
    A("")
    for x in doc["limits"]:
        A(f"- {x}")
    A("")
    A("Files: `sweep_out/sequence_coin_timing_tally_rocky.json`, `sequence_coin_timing_tally_2026_12_23.py`, "
      "this report, `sandbox/coin_timing_tally.json`, `sandbox/coin_prediction_models.json`.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
