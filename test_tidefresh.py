"""test_tidefresh.py — the tide must be fresh or refuse (Dec 16).

Fresh (<= TIDE_MAX_AGE_MIN, 120 min): breadth passes.
17-hour-old candles: STALE, age shown, no breadth -> (None, None).
Missing read: STALE, no breadth -> (None, None).
Also pins the fail-closed wire in the scanner and console.
"""
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import background_scanner as bs
import volatility_engine as ve
import scratch_space   # scratch policy: nothing volatile lands in the repo root

PASS, FAIL = 0, 0
lines = []


def check(name, ok, detail=""):
    global PASS, FAIL
    lines.append(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    print(lines[-1])
    if ok:
        PASS += 1
    else:
        FAIL += 1


def _make_db(path, age_min):
    """12 pairs x 30 hourly rising closes; newest candle age_min old."""
    end_ms = int((time.time() - age_min * 60.0) * 1000)
    cc = sqlite3.connect(path)
    try:
        cc.execute("DROP TABLE IF EXISTS ohlcv")
        cc.execute("CREATE TABLE ohlcv (pair TEXT, ts INTEGER, open REAL, "
                   "high REAL, low REAL, close REAL, volume REAL)")
        rows = []
        for p in range(12):
            pair = f"P{p}/USD"
            for i in range(30):
                ts = end_ms - (29 - i) * 3_600_000
                close = 100.0 + i * 1.0 + p
                rows.append((pair, ts, close, close + 0.5, close - 0.5,
                             close, 10.0))
        cc.executemany("INSERT INTO ohlcv VALUES (?,?,?,?,?,?,?)", rows)
        cc.commit()
    finally:
        cc.close()


TMP = Path(tempfile.mkdtemp(prefix="tidefresh_"))
try:
    fresh_db = str(TMP / "fresh.db")
    stale_db = str(TMP / "stale.db")
    missing_db = str(TMP / "missing.db")
    now = time.time()
    _make_db(fresh_db, 1.0)
    _make_db(stale_db, 17 * 60.0)

    # 1. fresh passes
    st_fresh = bs._fleet_tide_status(max_age_s=0, db_path=fresh_db,
                                     now_ts=now)
    pct_f, state_f = bs._fleet_tide(max_age_s=0, db_path=fresh_db,
                                    now_ts=now)
    check("fresh tide passes (1 min old, breadth computed)",
          st_fresh.get("fresh") is True and state_f == "RISING"
          and pct_f == 100.0 and st_fresh.get("age_min") is not None
          and st_fresh["age_min"] <= 2.0, st_fresh)

    # 2. 17-hour-old refuses with the age and the limit
    st_stale = bs._fleet_tide_status(max_age_s=0, db_path=stale_db,
                                     now_ts=now)
    pct_s, state_s = bs._fleet_tide(max_age_s=0, db_path=stale_db,
                                    now_ts=now)
    check("17-hour-old tide refuses (STALE, age ~1020 min, limit 120 min)",
          st_stale.get("fresh") is False and pct_s is None and state_s is None
          and st_stale.get("pct") is None and st_stale.get("state") is None
          and isinstance(st_stale.get("age_min"), (int, float))
          and 1015.0 <= st_stale["age_min"] <= 1025.0
          and "min old" in str(st_stale.get("reason", ""))
          and "120" in str(st_stale.get("reason", ""))
          and "collector behind" in str(st_stale.get("reason", "")).lower(), st_stale)

    # 3. missing read refuses
    st_missing = bs._fleet_tide_status(max_age_s=0, db_path=missing_db,
                                       now_ts=now)
    pct_m, state_m = bs._fleet_tide(max_age_s=0, db_path=missing_db,
                                    now_ts=now)
    check("missing tide read refuses (no db file, no creation)",
          st_missing.get("fresh") is False and pct_m is None
          and state_m is None and not os.path.exists(missing_db)
          and "missing" in str(st_missing.get("reason", "")).lower(),
          st_missing)

    # 4. empty read refuses too
    empty_db = str(TMP / "empty.db")
    cc = sqlite3.connect(empty_db)
    cc.execute("CREATE TABLE ohlcv (pair TEXT, ts INTEGER, open REAL, "
               "high REAL, low REAL, close REAL, volume REAL)")
    cc.commit()
    cc.close()
    st_empty = bs._fleet_tide_status(max_age_s=0, db_path=empty_db,
                                     now_ts=now)
    pct_e, state_e = bs._fleet_tide(max_age_s=0, db_path=empty_db,
                                    now_ts=now)
    check("empty tide read refuses",
          st_empty.get("fresh") is False and pct_e is None and state_e is None,
          st_empty)

    # 5. the chosen limit and the fail-closed wires
    check("age limit is 120 minutes (1h candle + one missed cycle)",
          bs.TIDE_MAX_AGE_MIN == 120.0, bs.TIDE_MAX_AGE_MIN)
    scanner_src = (Path(__file__).parent / "background_scanner.py").read_text(
        encoding="utf-8")
    _send = scanner_src.find("def send_alert(")
    _gate = scanner_src.find("_fleet_tide_status()", _send)
    _bk = scanner_src.find("THE BREAKOUT GATE", _send)
    check("scanner refuses stale/missing tide before the funnel",
          _send > 0 and _gate > _send and (_bk < 0 or _gate < _bk)
          and 'tide-stale' in scanner_src, "tide gate precedes breakout gate")
    app_src = (Path(__file__).parent / "app.py").read_text(encoding="utf-8")
    check("console _tide_line shows STALE with age/limit and collector behind",
          "STALE" in app_src and "_fleet_tide_status" in app_src
          and "no new entries until fresh" in app_src
          and "collector behind" in app_src.lower(),
          "console stale display wired")
    check("Quick Check hard gate refuses stale tide",
          "not _tide_stale" in app_src and "NO GREEN — TIDE STALE" in app_src,
          "QC fail-closed wired")
    _main_pos = scanner_src.find("def main(")
    _loop_tide = scanner_src.find("_fleet_tide_status()", _main_pos)
    check("scanner logs COLLECTOR BEHIND and probes tide every cycle",
          "COLLECTOR BEHIND" in scanner_src
          and "_warn_collector_behind" in scanner_src
          and _main_pos > 0 and _loop_tide > _main_pos,
          "scanner collector-behind log wired")

    # 5b. the hourly collector proves its own freshness and is supervised
    ve_fresh = ve.newest_candle_status(db_path=fresh_db, now_ts=now)
    ve_stale = ve.newest_candle_status(db_path=stale_db, now_ts=now)
    check("collector freshness proof: fresh vs stale with age/limit/collector behind",
          ve_fresh.get("fresh") is True
          and ve_stale.get("fresh") is False
          and "min old" in str(ve_stale.get("reason", ""))
          and "120" in str(ve_stale.get("reason", ""))
          and "collector behind" in str(ve_stale.get("reason", "")).lower(),
          ve_stale)
    ve_src = (Path(__file__).parent / "volatility_engine.py").read_text(
        encoding="utf-8")
    _jobs = json.loads((Path(__file__).parent / "ops" / "scout_jobs.json").read_text(
        encoding="utf-8")).get("jobs", {})
    _vjob = _jobs.get("volatility_engine", {})
    check("hourly collector is supervised with heartbeat and behind log",
          "COLLECTOR BEHIND" in ve_src and "HEARTBEAT_FILE" in ve_src
          and "def log_collector_freshness" in ve_src
          and bool(_vjob.get("enabled"))
          and "volatility_engine.hb" in str(_vjob.get("heartbeat"))
          and "volatility_engine.py" in str(_vjob.get("script")),
          _vjob)

    # 6. lone wolf on the 17-hour-old tide: NO discount (freshness is permission)
    _orig_db = bs.TIDE_CACHE_DB
    _orig_cache = dict(bs._tide_cache)

    class _NoTicker:
        def fetch_ticker(self, pair):
            raise AssertionError("stale tide must refuse before the ticker")

    try:
        bs.TIDE_CACHE_DB = stale_db
        bs._tide_cache.clear()
        bs._tide_cache.update(ts=0.0, pct=None, state=None, checked=False,
                              fresh=False, age_min=None, candle_ts=None,
                              reason="no reading")
        pts_lw, note_lw = bs.lone_wolf_discount(_NoTicker(), "XMR/USD")
        check("17-hour-old tide -> lone wolf gives no discount",
              pts_lw == 0 and note_lw == "", (pts_lw, note_lw))
    finally:
        bs.TIDE_CACHE_DB = _orig_db
        bs._tide_cache.clear()
        bs._tide_cache.update(_orig_cache)
finally:
    try:
        for p in TMP.iterdir():
            p.unlink()
        TMP.rmdir()
    except Exception:
        pass

lines.append(f"\nRESULT: {PASS} passed, {FAIL} failed")
Path(scratch_space.report_temp("_tidefresh_check.txt")).write_text(
    "\n".join(lines), encoding="utf-8")
print(f"RESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
