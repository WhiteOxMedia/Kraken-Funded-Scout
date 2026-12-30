"""test_stay_close_shared_trend_20261227.py — scanner and racer share the
trend-turn exit on the same bars.

Checks that both sides call background_scanner.trend_turn_exit with the
same inputs (1h bars, limit 200, live-seeded last candle, TradingConfig
defaults, CONTEST_SELL_BAR = 50) and get the same exit on the same bars.

Run: .venv/Scripts/python.exe -X utf8 test_stay_close_shared_trend_20261227.py
"""
from __future__ import annotations

import inspect
import os
import tempfile
import types
from pathlib import Path

_TD = Path(tempfile.mkdtemp(prefix="stay_close_shared_"))
os.environ["SCOUT_RUNTIME_DIR"] = str(_TD)
os.environ["SCOUT_PUSH_SENT_FILE"] = str(_TD / "push_sent.json")
os.environ["SCOUT_PUSH_RESULTS_FILE"] = str(_TD / "push_results.jsonl")
os.environ["SCOUT_TRADE_OPEN_FILE"] = str(_TD / "trade_ids.json")
os.environ["SCOUT_POPUPS_FILE"] = str(_TD / "popups.jsonl")
os.environ["SCOUT_NOTICES_FILE"] = str(_TD / "scout_notices.jsonl")
os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(_TD / "scout_trade_ledger.jsonl")
os.environ["SCOUT_CONTEST_WATCH_FILE"] = str(_TD / "contest_watch.json")
os.environ["SCOUT_CONTEST_ACCOUNT_FILE"] = str(_TD / "contest_account.json")
os.environ["SCOUT_CONTEST_TRADES_FILE"] = str(_TD / "contest_trades.jsonl")
os.environ["SCOUT_RACER_LOG_FILE"] = str(_TD / "racer_live.log")
os.environ["SCOUT_RACER_STATE_FILE"] = str(_TD / "racer_state.json")
os.environ["SCOUT_RACER_CONFIG"] = str(Path(__file__).resolve().parent / "racer_config.json")

import background_scanner as bs
import racer_live as rl
import strategy
from config import TradingConfig


class FakeEx:
    def __init__(self, ohlcv):
        self.ohlcv = ohlcv
        self.calls = []

    def fetch_ohlcv(self, pair, timeframe="1h", limit=200):
        self.calls.append((pair, timeframe, limit))
        return self.ohlcv


def main():
    bars = [[i * 3_600_000, 1.0, 1.001, 0.998, 0.999, 1000.0]
            for i in range(60)]
    old_eval = strategy.evaluate_strategy
    strategy.evaluate_strategy = lambda df, cfg: types.SimpleNamespace(
        action="sell", confidence=80, reasons=["test bearish"])
    try:
        fx_s = FakeEx(bars)
        fx_r = FakeEx(bars)
        scanner_out = bs.trend_turn_exit(fx_s, "PENGU/USD", 1.005,
                                         cfg=TradingConfig())
        racer_out = rl._stay_close_trend_exit({"pair": "PENGU/USD"}, 1.005,
                                              trend_exchange=fx_r)
    finally:
        strategy.evaluate_strategy = old_eval
    assert scanner_out is not None and racer_out is not None, (scanner_out, racer_out)
    assert scanner_out == racer_out, (scanner_out, racer_out)
    assert scanner_out["reason"] == "TREND BROKE — 80% bearish, past the 50% bar", scanner_out
    assert fx_s.calls == fx_r.calls == [("PENGU/USD", "1h", 200)], (fx_s.calls, fx_r.calls)
    assert bs.CONTEST_SELL_BAR == 50
    # Both sides call the one helper (no copied rule).
    assert "trend_turn_exit(" in inspect.getsource(bs.contest_light)
    assert "trend_turn_exit(" in inspect.getsource(rl._stay_close_trend_exit)
    # And both agree on no-exit when the rule does not fire.
    old_eval = strategy.evaluate_strategy
    strategy.evaluate_strategy = lambda df, cfg: types.SimpleNamespace(
        action="hold", confidence=0, reasons=[])
    try:
        assert bs.trend_turn_exit(FakeEx(bars), "PENGU/USD", 1.005,
                                  cfg=TradingConfig()) is None
        assert rl._stay_close_trend_exit({"pair": "PENGU/USD"}, 1.005,
                                         trend_exchange=FakeEx(bars)) is None
    finally:
        strategy.evaluate_strategy = old_eval
    print("PASS scanner and racer share trend_turn_exit: same bars, same inputs, "
          "same exit and same no-exit")


if __name__ == "__main__":
    main()
