"""Focused tests for the read-only whale recorder and readout."""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import whale_readout as readout
import whale_recorder as rec_mod

PASS = 0
FAIL = 0


def check(name: str, ok: bool, detail="") -> None:
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + ("  " + str(detail)
                                                   if detail != "" else ""))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


def raw_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(
        encoding="utf-8").splitlines() if line.strip()]


def rollup_rows(path: Path) -> list[dict]:
    return raw_rows(path)


def test_coin_list_and_cap():
    pairs = rec_mod.load_pairs()
    check("1.1 contest coin list has 54 unique pairs",
          len(pairs) == 54 and len(set(pairs)) == 54, len(pairs))
    check("1.2 subscription cap is 60 per connection, 2 connections",
          rec_mod.MAX_SUBSCRIPTIONS_PER_CONNECTION == 60
          and rec_mod.MAX_CONNECTIONS == 2,
          (rec_mod.MAX_SUBSCRIPTIONS_PER_CONNECTION,
           rec_mod.MAX_CONNECTIONS))
    plan = rec_mod.subscription_plan([f"C{i}/USD" for i in range(100)])
    check("1.3 subscription plan caps each channel at 60 symbols",
          len(plan) == 2 and all(len(syms) <= 60 for _ch, syms in plan)
          and [ch for ch, _ in plan] == ["trade", "book"],
          [(ch, len(syms)) for ch, syms in plan])
    plan54 = rec_mod.subscription_plan(pairs)
    check("1.4 all 54 coins subscribed on trade and book",
          len(plan54) == 2
          and all(syms == pairs for _ch, syms in plan54),
          [(ch, len(syms)) for ch, syms in plan54])


def test_trade_depth_raw_and_rollup():
    with tempfile.TemporaryDirectory(prefix="whale_test_") as td:
        data = Path(td)
        rec = rec_mod.WhaleRecorder(["BTC/USD", "ETH/USD"], data,
                                    start_epoch=0.0)
        t1 = readout.parse_utc("2027-01-02T01:00:05Z")
        t2 = readout.parse_utc("2027-01-02T01:00:40Z")
        rec.record_trade("BTC/USD", "buy", 100.0, 2.0, 11, ts_epoch=t1)
        rec.record_trade("BTC/USD", "sell", 110.0, 1.0, 12, ts_epoch=t2)
        rec.record_trade("ETH/USD", "buy", 20.0, 5.0, 13, ts_epoch=t1)
        # Book snapshot then update that removes the best bid.
        rec.ingest_book_message({
            "channel": "book", "type": "snapshot",
            "data": [{"symbol": "BTC/USD",
                      "bids": [{"price": 100.0, "qty": 3.0},
                               {"price": 99.0, "qty": 4.0}],
                      "asks": [{"price": 101.0, "qty": 2.0},
                               {"price": 102.0, "qty": 5.0}]}]})
        rec.ingest_book_message({
            "channel": "book", "type": "update",
            "data": [{"symbol": "BTC/USD",
                      "bids": [{"price": 100.0, "qty": 0.0}]}]})
        n_depth = rec.sample_depth(readout.parse_utc("2027-01-02T01:00:50Z"))
        check("2.1 depth snapshot samples one row per coin with a quote",
              n_depth == 1, n_depth)
        # A full 10-level snapshot followed by an 11th level: the feed does
        # not send qty=0 for levels out of scope, so the book must truncate.
        rec2 = rec_mod.WhaleRecorder(["BTC/USD"], data / "depth",
                                     start_epoch=0.0)
        bids10 = [{"price": p, "qty": 1.0} for p in range(100, 90, -1)]
        asks10 = [{"price": p, "qty": 1.0} for p in range(101, 111)]
        rec2.ingest_book_message({
            "channel": "book", "type": "snapshot",
            "data": [{"symbol": "BTC/USD",
                      "bids": bids10, "asks": asks10}]})
        rec2.ingest_book_message({
            "channel": "book", "type": "update",
            "data": [{"symbol": "BTC/USD",
                      "bids": [{"price": 100.5, "qty": 1.0}],
                      "asks": [{"price": 110.5, "qty": 1.0}]}]})
        book = rec2.books["BTC/USD"]
        check("2.1b book truncates to top 10 after each update",
              len(book["bids"]) == rec_mod.BOOK_DEPTH
              and len(book["asks"]) == rec_mod.BOOK_DEPTH
              and 100.5 in book["bids"] and 91.0 not in book["bids"]
              and 101.0 in book["asks"] and 110.5 not in book["asks"],
              (len(book["bids"]), len(book["asks"])))
        rec2.close()
        raw = raw_rows(data / "whale_raw_2027-01-02.jsonl")
        prints = [r for r in raw if r["kind"] == "print"]
        depths = [r for r in raw if r["kind"] == "depth"]
        check("2.2 raw file has one row per print and depth snapshot",
              len(prints) == 3 and len(depths) == 1, (len(prints), len(depths)))
        p = prints[0]
        check("2.3 print row has time, side, price, size",
              p["ts"] == "2027-01-02T01:00:05.000000Z" and p["side"] == "buy"
              and p["price"] == 100.0 and p["size"] == 2.0
              and p["pair"] == "BTC/USD", p)
        d = depths[0]
        check("2.4 depth row has best bid/ask and size at each after update",
              d["bid"] == 99.0 and d["bid_size"] == 4.0
              and d["ask"] == 101.0 and d["ask_size"] == 2.0, d)
        # Flush the 01:00 minute once its grace window has passed.
        flushed = rec.flush_due(readout.parse_utc("2027-01-02T01:02:00Z"))
        check("2.5 minute rollup flushes once", flushed == 1, flushed)
        mins = rollup_rows(data / "whale_minutes_2027-01-02.jsonl")
        check("2.6 rollup has one row per coin for the minute",
              len(mins) == 2 and {r["pair"] for r in mins} ==
              {"BTC/USD", "ETH/USD"}, len(mins))
        btc = [r for r in mins if r["pair"] == "BTC/USD"][0]
        eth = [r for r in mins if r["pair"] == "ETH/USD"][0]
        check("2.7 BTC rollup volume, VWAP and buy/sell split are exact",
              btc["trades"] == 2 and abs(btc["volume_usd"] - 310.0) < 1e-6
              and abs(btc["volume_base"] - 3.0) < 1e-6
              and abs(btc["buy_usd"] - 200.0) < 1e-6
              and abs(btc["sell_usd"] - 110.0) < 1e-6
              and abs(btc["vwap"] - 310.0 / 3.0) < 1e-5
              and btc["open"] == 100.0 and btc["high"] == 110.0
              and btc["low"] == 100.0 and btc["close"] == 110.0, btc)
        check("2.8 rollup carries depth summary without reading prints",
              btc["depth_n"] == 1 and btc["bid"] == 99.0
              and btc["bid_size"] == 4.0 and btc["ask"] == 101.0
              and btc["ask_size"] == 2.0
              and btc["spread_bps_avg"] > 0, btc)
        check("2.9 ETH rollup has its own volume",
              eth["trades"] == 1 and abs(eth["volume_usd"] - 100.0) < 1e-6
              and eth["depth_n"] == 0, eth)
        rec.close()


def test_daily_rotation_and_keep():
    with tempfile.TemporaryDirectory(prefix="whale_rot_") as td:
        data = Path(td)
        rec = rec_mod.WhaleRecorder(["BTC/USD"], data, start_epoch=0.0)
        t1 = readout.parse_utc("2027-01-01T23:59:50Z")
        t2 = readout.parse_utc("2027-01-02T00:00:10Z")
        rec.record_trade("BTC/USD", "buy", 10.0, 1.0, 1, ts_epoch=t1)
        rec.sample_depth(t1)
        rec.record_trade("BTC/USD", "sell", 11.0, 1.0, 2, ts_epoch=t2)
        rec.flush_due(readout.parse_utc("2027-01-02T00:02:10Z"))
        raw1 = data / "whale_raw_2027-01-01.jsonl"
        raw2 = data / "whale_raw_2027-01-02.jsonl"
        min1 = data / "whale_minutes_2027-01-01.jsonl"
        min2 = data / "whale_minutes_2027-01-02.jsonl"
        check("3.1 raw files rotate by UTC day and both days exist",
              raw1.is_file() and raw2.is_file(),
              (raw1.exists(), raw2.exists()))
        check("3.2 old raw file is kept with its row",
              len(raw_rows(raw1)) == 1
              and raw_rows(raw1)[0]["ts"].startswith("2027-01-01"),
              len(raw_rows(raw1)))
        check("3.3 minute rollups rotate by minute UTC day and are kept",
              min1.is_file() and min2.is_file()
              and rollup_rows(min1)[0]["minute"] == "2027-01-01T23:59Z"
              and rollup_rows(min2)[0]["minute"] == "2027-01-02T00:00Z",
              (min1.exists(), min2.exists()))
        rec.close()


def test_readout_flag_and_baseline():
    with tempfile.TemporaryDirectory(prefix="whale_flag_") as td:
        data = Path(td)
        now = readout.parse_utc("2027-01-02T02:00:20Z")
        # Seed 20 completed minutes for BTC at $1,000/min and ETH at $500/min.
        lines = []
        for i in range(1, 21):
            minute = readout.minute_key_from_epoch(
                readout.minute_epoch(now) - i * 60)
            lines.append(json.dumps({"minute": minute, "pair": "BTC/USD",
                                     "volume_usd": 1000.0}))
            lines.append(json.dumps({"minute": minute, "pair": "ETH/USD",
                                     "volume_usd": 500.0}))
        (data / "whale_minutes_2027-01-02.jsonl").write_text(
            "\n".join(lines) + "\n", encoding="utf-8")
        rec = rec_mod.WhaleRecorder(["BTC/USD", "ETH/USD", "SOL/USD"], data,
                                    start_epoch=now)
        # BTC spends $1,000 in 20 seconds -> projected 3x its own average.
        rec.record_trade("BTC/USD", "buy", 100.0, 10.0, 1, ts_epoch=now)
        # ETH spends $1,000 -> projected 6x, should flag too.
        rec.record_trade("ETH/USD", "buy", 100.0, 10.0, 2, ts_epoch=now)
        doc = rec.write_readout(now)
        by_pair = {r["pair"]: r for r in doc["coins"]}
        check("4.1 BTC compares against its own average",
              by_pair["BTC/USD"]["baseline_n"] == 20
              and abs(by_pair["BTC/USD"]["avg_usd"] - 1000.0) < 0.01
              and abs(by_pair["BTC/USD"]["now_usd"] - 1000.0) < 0.01
              and abs(by_pair["BTC/USD"]["proj_x"] - 3.0) < 0.05,
              by_pair["BTC/USD"])
        check("4.2 ETH uses its own average and flags WHALE",
              abs(by_pair["ETH/USD"]["avg_usd"] - 500.0) < 0.01
              and abs(by_pair["ETH/USD"]["proj_x"] - 6.0) < 0.05
              and by_pair["ETH/USD"]["flag"] == "WHALE",
              by_pair["ETH/USD"])
        check("4.3 SOL with no baseline is warming, not flagged",
              by_pair["SOL/USD"]["baseline_n"] == 0
              and by_pair["SOL/USD"]["flag"] == ""
              and by_pair["SOL/USD"]["now_x"] is None,
              by_pair["SOL/USD"])
        check("4.4 flags file written atomically and readable",
              (data / "whale_flags.json").is_file()
              and json.loads((data / "whale_flags.json").read_text(
                  encoding="utf-8"))["whales"] == 2,
              (data / "whale_flags.json").exists())
        table = readout.render_table(doc)
        check("4.5 readout table lists every coin and the WHALE flag",
              "BTC/USD" in table and "ETH/USD" in table
              and "SOL/USD" in table and "WHALE" in table
              and "warming" in table,
              table.splitlines()[-1])
        # Early in the minute (< 10 s elapsed) no flag yet.
        early = readout.compute_readout(
            ["BTC/USD"], {"BTC/USD": 1000.0}, {"BTC/USD": 1},
            rec.baselines, readout.minute_epoch(now) + 5.0)
        check("4.6 no WHALE flag before 10 seconds elapsed",
              early["coins"][0]["flag"] == "", early["coins"][0])
        rec.close()


def test_job_wiring_and_isolation():
    jobs = json.loads((BASE / "ops" / "scout_jobs.json").read_text(
        encoding="utf-8"))["jobs"]
    job = jobs.get("whale_recorder") or {}
    check("5.1 whale_recorder is an enabled Scout job with --loop",
          job.get("enabled") is True and job.get("script") == "whale_recorder.py"
          and "--loop" in (job.get("args") or [])
          and job.get("python") == "C:\\Python314\\python.exe"
          and job.get("heartbeat") == "logs/whale_recorder.hb"
          and bool(job.get("pid")), job)
    job_name = "whale_recorder"
    check("5.2 job table has the new job", job_name in jobs, list(jobs)[-3:])
    import ast
    tree = ast.parse((BASE / "whale_recorder.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    banned = {"background_scanner", "racer_live", "paper_twin_2026_12_29",
              "paper_books", "bot_runner", "push_rule"}
    check("5.3 recorder imports no live trading module",
          not (imported & banned), sorted(imported))
    src = (BASE / "whale_recorder.py").read_text(encoding="utf-8")
    check("5.4 recorder uses no REST endpoint and no push helper",
          "api.kraken.com" not in src and "ntfy" not in src.lower()
          and "push(" not in src, "read-only public websocket")


def main() -> int:
    test_coin_list_and_cap()
    test_trade_depth_raw_and_rollup()
    test_daily_rotation_and_keep()
    test_readout_flag_and_baseline()
    test_job_wiring_and_isolation()
    print(f"\nRESULT: {PASS} passed, {FAIL} failed")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
