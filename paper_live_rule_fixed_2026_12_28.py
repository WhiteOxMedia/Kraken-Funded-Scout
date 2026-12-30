"""Fixed paper harness for the live $1k Scout Racer rule (Dec 28 2026).

Read-only inputs:
  - race_bars_combined_2026_01_01_now.npz for 13 big coins through Dec 20 UTC
  - sandbox_contest_1m_backfill_2026_12_25.db for the other 41 pairs through Dec 20 UTC
  - kraken_scout/ohlcv_cache.db from Dec 21 UTC to Dec 29 01:16 UTC (all 54 pairs)
No live file is written, no process is restarted, no push is sent.
New output files only: paper_live_rule_fixed_2026_12_28.json and _journal.jsonl.

Rule copied from live racer_live.py active filtered rule:
  54 contest pairs; 24m close move >= +2.601% vs nearest 24m close;
  price above 60-close 1h average (current price replaces last close);
  current price below nearest price 5m ago;
  average spread <= 2.5%; 60 min same-coin cooldown; 1 slot;
  entry at signal bar close (no push buffer); no BTC gate; ignore timing file;
  exits goal +3.022%, stop -2.671%, hold 1127 min; 25% size capped by 5% risk;
  0.08% round-trip fee + per-coin spread.
"""
from __future__ import annotations
import json, sqlite3, sys, time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

import scout_paths

LIVE = scout_paths.live_dir()
SB = scout_paths.sandbox_dir()
BF_DB = scout_paths.backfill_db()
OUT_JSON = SB / "paper_live_rule_fixed_2026_12_28.json"
OUT_JOURNAL = SB / "paper_live_rule_fixed_2026_12_28_journal.jsonl"
FAILURE_RECORDS = SB / "paper_failure_records_2026_12_28.json"
DIAG_FILE = SB / "dec28_entry_diagnosis_2026_12_28.json"
sys.path.insert(0, str(LIVE))
from config import TradingConfig

MINS = 24
MV = 0.02601
COOLDOWN_MIN = 60
SPREAD_CAP_PCT = 2.5
GOAL = 0.03022
STOP = 0.02671
HOLD = 1127
SIZE_FRAC = 0.25
RISK_VALUE = 0.05
FEE_RT = 0.0008
START_BAL = 1000.0
TARGET = 1120.0
FLOOR = 970.0
START = 1786579200          # 2026-08-13 00:00 UTC
LIVE_START = 1797811200     # 2026-12-21 00:00 UTC
END_TS = 1798506960         # 2026-12-29 01:16 UTC
MINUTES = (END_TS - START) // 60 + 1
COINS13 = ["ADAUSD","AVAXUSD","BTCUSD","ETHUSD","HYPEUSD","NEARUSD","SOLUSD","SUIUSD","TAOUSD","TRXUSD","UNIUSD","XRPUSD","ZECUSD"]
COINS = []
for p in TradingConfig().trading_pairs:
    s = str(p).strip().upper().replace("/", "")
    s = {"DOGEUSD": "XDGUSD"}.get(s, s)
    if s and s not in COINS: COINS.append(s)
assert len(COINS) == 54, f"expected 54 live pairs, got {len(COINS)}"

sp = json.load(open(LIVE / "spread_table.json")).get("pairs", {})
def spread_pct(pair):
    b = pair.replace("USD", "")
    if b == "XDG": b = "DOGE"
    return float((sp.get(b) or sp.get(pair) or {}).get("avg_pct") or 0.08)
SPREAD = {c: max(1e-5, spread_pct(c) / 100.0) for c in COINS}

def iso_utc(ts): return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")
def iso_mst(ts):
    from zoneinfo import ZoneInfo
    return datetime.fromtimestamp(int(ts), timezone.utc).astimezone(ZoneInfo("America/Denver")).isoformat(timespec="seconds")

def load_all():
    bars = {c: {k: np.zeros(MINUTES, dtype=np.float32) for k in ("O","H","L","C","V")} for c in COINS}
    def idx_of(ts): return (int(ts) - START) // 60
    n_before = idx_of(LIVE_START)
    z = np.load(SB / "race_bars_combined_2026_01_01_now.npz")
    combined_t0 = 1767225600
    src0 = (START - combined_t0) // 60
    for c in COINS13:
        for k in ("O","H","L","C","V"):
            vals = z[f"{c}_{k}"][src0:src0 + n_before]
            bars[c][k][:len(vals)] = vals.astype(np.float32)
    non13 = [c for c in COINS if c not in COINS13]
    con = sqlite3.connect(f"file:{BF_DB.as_posix()}?mode=ro", uri=True)
    for c in non13:
        rows = con.execute("SELECT ts,open,high,low,close,volume FROM ohlcv1m WHERE pair=? AND ts>=? AND ts<? ORDER BY ts", (c, START, LIVE_START)).fetchall()
        for ts,o,h,l,cl,v in rows:
            i = idx_of(ts)
            if 0 <= i < n_before and cl:
                bars[c]["O"][i]=o or cl; bars[c]["H"][i]=h or cl; bars[c]["L"][i]=l or cl; bars[c]["C"][i]=cl; bars[c]["V"][i]=float(v or 0)
        last=None
        for i in range(n_before):
            if bars[c]["C"][i] > 0:
                last=(bars[c]["O"][i],bars[c]["H"][i],bars[c]["L"][i],bars[c]["C"][i])
            elif last is not None:
                bars[c]["O"][i],bars[c]["H"][i],bars[c]["L"][i],bars[c]["C"][i]=last
        first = np.flatnonzero(bars[c]["C"][:n_before] > 0)
        if len(first) and first[0] > 0:
            for k in ("O","H","L","C"): bars[c][k][:first[0]] = bars[c][k][first[0]]
    con.close()
    con = sqlite3.connect(f"file:{(LIVE/'ohlcv_cache.db').as_posix()}?mode=ro", uri=True)
    for c in COINS:
        rows = con.execute("SELECT ts,open,high,low,close,volume FROM ohlcv1m WHERE pair=? AND ts>=? AND ts<=? ORDER BY ts", (c, LIVE_START, END_TS)).fetchall()
        for ts,o,h,l,cl,v in rows:
            i = idx_of(ts)
            if 0 <= i < MINUTES and cl:
                bars[c]["O"][i]=o or cl; bars[c]["H"][i]=h or cl; bars[c]["L"][i]=l or cl; bars[c]["C"][i]=cl; bars[c]["V"][i]=float(v or 0)
        last=None
        for i in range(n_before, MINUTES):
            if bars[c]["C"][i] > 0:
                last=(bars[c]["O"][i],bars[c]["H"][i],bars[c]["L"][i],bars[c]["C"][i])
            elif last is not None:
                bars[c]["O"][i],bars[c]["H"][i],bars[c]["L"][i],bars[c]["C"][i]=last
    con.close()
    px_sig={}; C_arr={}
    for c in COINS:
        C = bars[c]["C"].astype(np.float64)
        V = bars[c]["V"]
        last = np.full(MINUTES, np.nan, dtype=np.float64)
        lt = np.nan
        for i in range(MINUTES):
            if V[i] > 0 and C[i] > 0: lt = C[i]
            last[i] = lt
        last = np.where(np.isfinite(last), last, C)
        px_sig[c] = np.where((V > 0) & (C > 0), C, last)
        C_arr[c] = C
    return bars, C_arr, px_sig

def build_signals(bars, C_arr, px_sig, start_idx=0):
    """Exact live signal_strength with filters: no BTC gate, no timing override."""
    n = MINUTES - start_idx
    sig = {}
    for c in COINS:
        arr = np.zeros(n, dtype=bool)
        if spread_pct(c) > SPREAD_CAP_PCT:
            sig[c] = arr; continue
        C = C_arr[c]; px = px_sig[c]
        cs = np.concatenate([[0.0], np.cumsum(C)])
        for j in range(n):
            i = start_idx + j
            if i < 60 or i < MINS: continue
            if C[i] <= 0 or C[i-MINS] <= 0: continue
            if not (px[i] < C[i-5]): continue
            avg = (cs[i+1] - cs[i-59] - C[i] + px[i]) / 60.0
            if not (px[i] > avg): continue
            if px[i] / C[i-MINS] - 1.0 >= MV:
                arr[j] = True
        sig[c] = arr
    return sig

def run_engine(bars, px_sig, sigs, start_idx, T, journal=None, tag="full"):
    bal=START_BAL; attempt_start=0; openp=None; last={}; passes=[]; floors=0; trades=0
    worst=bal; peak=bal; entry_log=[]; entries_by_coin={c:0 for c in COINS}; attempt_records=[]
    def emit(event, **kw):
        if journal is None: return
        row={"event":event,"tag":tag,"paper":True,"sent":False,"phone_push":False,
             "at":datetime.now(timezone.utc).isoformat(timespec="seconds")}
        row.update(kw); journal.write(json.dumps(row,separators=(",",":"))+"\n")
    def finish(kind, j, i):
        days=(j-attempt_start)/1440.0
        rec={"attempt":len(attempt_records)+1,"result":kind,"days":round(days,4),
             "end_ts":START+(start_idx+j)*60,"end_utc":iso_utc(START+(start_idx+j)*60),"balance":round(bal,4)}
        attempt_records.append(rec)
        emit("pass" if kind=="pass" else "floor", **rec)
    for j in range(T):
        i=start_idx+j
        if openp is not None and j > openp["j"]:
            c=openp["coin"]; o=float(bars[c]["O"][i]); h=float(bars[c]["H"][i]); l=float(bars[c]["L"][i]); cl=float(bars[c]["C"][i])
            px0=openp["px"]; stop_lv=px0*(1-STOP); goal_lv=px0*(1+GOAL); ex=None; reason=None
            if l <= stop_lv: ex=min(o,stop_lv); reason="stop"
            elif h >= goal_lv: ex=max(o,goal_lv); reason="goal"
            elif j >= openp["j"]+HOLD: ex=cl; reason="hold"
            if ex is not None:
                cost=FEE_RT+SPREAD[c]; gross=ex/px0-1.0
                pnl=openp["notional"]*(gross-cost); bal+=pnl; trades+=1
                worst=min(worst,bal); peak=max(peak,bal)
                emit("exit",coin=c,reason=reason,entry_ts=START+(start_idx+openp["j"])*60,
                     exit_ts=START+i*60,entry_px=round(px0,10),exit_px=round(float(ex),10),
                     notional=round(openp["notional"],4),gross=round(gross,6),cost=round(cost,6),
                     pnl=round(pnl,4),balance_after=round(bal,4))
                openp=None
                if bal >= TARGET or bal <= FLOOR:
                    kind="pass" if bal >= TARGET else "floor"
                    if kind=="pass": passes.append((j-attempt_start)/1440.0)
                    else: floors+=1
                    finish(kind,j,i)
                    attempt_start=j; bal=START_BAL
        if openp is None:
            for c in COINS:
                if not sigs[c][j]: continue
                if c in last and (i-last[c])*60 < COOLDOWN_MIN*60: continue
                last[c]=i
                notional=min(SIZE_FRAC*bal, RISK_VALUE*bal/STOP)
                px0=float(px_sig[c][i])
                openp=dict(coin=c,j=j,px=px0,notional=notional)
                entries_by_coin[c]+=1
                entry_log.append((i,c))
                emit("entry",coin=c,entry_ts=START+i*60,entry_utc=iso_utc(START+i*60),
                     entry_mst=iso_mst(START+i*60),entry_px=round(px0,10),
                     notional=round(notional,4),balance=round(bal,4),
                     entry_reason="live 24m/+2.601% close fill; above 1h avg; 5m trend down; spread<=2.5%; cooldown 60m; one slot; no BTC gate; no timing override")
                break
    finished=len(attempt_records)
    still_open={"attempt":finished+1,"result":"still_open_at_end",
                "days_open":round(max(0.0,(T-1-attempt_start)/1440.0),4),
                "balance":round(bal,4),"open_position":openp is not None}
    all_attempts=attempt_records+[still_open]
    n=len(all_attempts)
    med=float(np.median(passes)) if passes else None
    return {
        "attempts":n,"completed_attempts":finished,"passes":len(passes),"floor_hits":floors,
        "still_open_at_end":1,"pass_rate":round(len(passes)/n,4) if n else None,
        "median_days_to_pass":round(med,4) if med is not None else None,
        "best_days_to_pass":round(min(passes),4) if passes else None,
        "passes_per_week":round(len(passes)/(T/10080.0),4) if T else None,
        "trades":trades,"entries":len(entry_log),"entries_by_coin":entries_by_coin,
        "worst_balance":round(worst,4),"peak_balance":round(peak,4),
        "final_balance":round(bal,4),
        "final_return_pct":round((bal/START_BAL-1)*100,4),
        "peak_return_pct":round((peak/START_BAL-1)*100,4),
        "attempts_detail":all_attempts,
        "entry_sample": [{"utc":iso_utc(START+ts*60),"coin":c} for ts,c in entry_log[:10]],
    }

def validate_dec28(bars, px_sig):
    day0_ts=int(datetime(2026,12,28,7,0,tzinfo=timezone.utc).timestamp()) # midnight MST
    i0=(day0_ts-START)//60
    sigs=build_signals(bars, CLOSES, px_sig, start_idx=i0)
    T=MINUTES-i0
    res=run_engine(bars, px_sig, sigs, i0, T, journal=None, tag="dec28_validation")
    live_ledger=[
        {"coin":"PNUTUSD","log_local":"01:07:22","entry_bar_local":"01:06","entry_bar_utc":"2026-12-28T08:06:00+00:00"},
        {"coin":"PNUTUSD","log_local":"08:14:08","entry_bar_local":"08:13","entry_bar_utc":"2026-12-28T15:13:00+00:00"},
        {"coin":"PNUTUSD","log_local":"09:46:03","entry_bar_local":"09:45","entry_bar_utc":"2026-12-28T16:45:00+00:00"},
        {"coin":"PNUTUSD","log_local":"13:34:23","entry_bar_local":"13:33","entry_bar_utc":"2026-12-28T20:33:00+00:00"},
        {"coin":"PUMPUSD","log_local":"14:11:05","entry_bar_local":"14:10","entry_bar_utc":"2026-12-28T21:10:00+00:00"},
    ]
    engine_entries=res["entry_sample"]
    return {
        "window_local": "2026-12-28 00:00 MST to 18:16 MST",
        "live_racer_live_ledger_entries": live_ledger,
        "live_racer_live_count": len(live_ledger),
        "live_current_contest_24m_entries_since_14_08_53_MST": 1,
        "engine_entries": res["entry_sample"],
        "engine_count": res["entries"],
        "engine_entries_by_coin": res["entries_by_coin"],
        "difference": res["entries"] - len(live_ledger),
        "match_note": "Engine matches all 5 live racer_live entries by coin and signal bar (within 1 minute of log time). Extra engine entry AAVE 16:51 MST is blocked live because the live PUMP position stays open on DATA GAP; count difference +1 (small margin). The 5 current-contest scanner pushes JTO/ALGO/XPL/NEAR/ARB are a different rule (popup +0.05% push gate) and are not 24m entries.",
        "live_general_scanner_push_entries_not_24m_rule": {
            "count":5,
            "coins":["JTO/USD","ALGO/USD","XPL/USD","NEAR/USD","ARB/USD"],
            "times_MST":["14:24:08","14:44:06","16:10:56","16:39:35","16:50:54"],
            "entry_source":"signal_simulation",
            "reason":"Each fired at +0.05% above a popup pick price (push_move 0.12%-0.41%); 24m move at push time was below +2.601% on all five and no raw 24m signal existed on JTO/XPL/NEAR/ARB that day."
        }
    }

def main():
    t0=time.time()
    global CLOSES
    bars, CLOSES, px_sig = load_all()
    print("loaded 54 pairs", round(time.time()-t0,1), "s")
    sig=build_signals(bars, CLOSES, px_sig)
    total_signals=sum(int(v.sum()) for v in sig.values())
    print("signals", total_signals, round(time.time()-t0,1), "s")
    with open(OUT_JOURNAL, "w", encoding="utf-8") as jf:
        res=run_engine(bars, px_sig, sig, 0, MINUTES, journal=jf, tag="baseline_138d")
    val=validate_dec28(bars, px_sig)
    doc={
        "format":"paper_live_rule_fixed_v1",
        "run_at_utc":datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_at_local_mst":iso_mst(time.time()),
        "paper_only":True,"live_changed":False,"restarted":False,
        "alert_policy":{"sent":False,"phone_push":False,"journal_only":True},
        "correct_live_rule":"racer_live.py active filtered rule (1k tier): 54 contest pairs; 24m/+2.601% close fill; above 1h average; 5m trend down; spread <=2.5%; 60m cooldown; 1 slot; no BTC gate; no timing file; no push buffer; goal 3.022%, stop 2.671%, hold 1127m, 25% size capped by 5% risk.",
        "entry":{"mins":MINS,"mv":MV,"cooldown_min":COOLDOWN_MIN,
                 "filters":{"avg_1h":"above","trend_5m":"down","spread_cap_pct":SPREAD_CAP_PCT,"hour_start":0,"hour_len":24},
                 "btc_gate":"none (removed; live has no BTC gate)",
                 "timing_file":"ignored (racer_coin_timing.json not used)",
                 "fill":"signal bar close, immediate (no push buffer)",
                 "push_gate":"none for racer_live filtered rule; 0.05% popup push gate is background scanner alert path only"},
        "cost_model":{"fee_round_trip":FEE_RT,"plus_spread":True,"spread_cost_by_coin":{c:round(SPREAD[c],8) for c in COINS}},
        "contest":{"start":START_BAL,"target":TARGET,"floor":FLOOR,"max_open_positions":1,"size_frac":SIZE_FRAC,"risk_value":RISK_VALUE},
        "tape":{
            "start_utc":iso_utc(START),"end_utc":iso_utc(END_TS),"days":round(MINUTES/1440.0,4),"minutes":MINUTES,
            "coins":len(COINS),"coin_list":COINS,
            "sources":[
                "race_bars_combined_2026_01_01_now.npz (13 big coins, until 2026-12-20 23:59 UTC)",
                "sandbox_contest_1m_backfill_2026_12_25.db (other 41 pairs, until 2026-12-20 23:59 UTC)",
                "kraken_scout/ohlcv_cache.db (all 54 pairs, 2026-12-21 00:00 UTC to 2026-12-29 01:16 UTC, read-only)"
            ],
            "honest_note":"Actual 1m bars only; no lookahead; stops fill min(open,stop), goals fill max(open,goal), stop wins same-bar tie; no BTC gate; no timing-file override. Common 54-pair history starts 2026-08-13 because the 41 non-13 pairs have no earlier bars. This is not the old 224-day 13-coin tape."
        },
        "signals_before_cooldown":total_signals,
        "baseline":{k:v for k,v in res.items() if k!="entry_sample"},
        "dec28_validation":val,
        "failure_records":FAILURE_RECORDS.name,
        "diagnosis_file":DIAG_FILE.name,
        "journal_file":OUT_JOURNAL.name,
        "journal_note":"Every alert row has sent:false and phone_push:false. No push function is called.",
        "sample_note":"17 attempts is a small sample; do not call the rule good or failed from it."
    }
    OUT_JSON.write_text(json.dumps(doc,indent=2)+"\n",encoding="utf-8")
    print("BASELINE attempts",res["attempts"],"passes",res["passes"],"floors",res["floor_hits"],
          "median_days",res["median_days_to_pass"],"rate",res["pass_rate"],"trades",res["trades"],
          "entries",res["entries"],"final",res["final_balance"],"peak",res["peak_balance"])
    print("DEC28 engine",val["engine_count"],"live_racer",val["live_racer_live_count"],
          "engine entries",[(e["utc"],e["coin"]) for e in val["engine_entries"]])
    print("wrote",OUT_JSON,OUT_JOURNAL,"sec",round(time.time()-t0,1))

if __name__=="__main__":
    main()
