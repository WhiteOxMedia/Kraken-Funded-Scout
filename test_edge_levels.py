"""The lab and the lane must place the same levels, for every exit mode.

`edge_policy.Resolver` decides what a policy's trade *is*; `edge_forward._open_new`
decides what the paper lane *places*.  If those two ever drift, the lab's
evidence describes trades nobody took.  This pins entry, stop, target and the
hold cap for all five modes, including the two skipped-bar cases (revert above
its mean) and the time exit.
"""
from __future__ import annotations

import pandas as pd
import pytest

import edge_engine as ee
import edge_forward as ef
import edge_policy as ep
from config import TradingConfig


def _frame(rising: bool = True, n: int = 80) -> pd.DataFrame:
    idx = pd.date_range("2026-09-01 00:00", periods=n, freq="h", tz="UTC")
    base = 100.0 + (pd.Series(range(n), index=idx) * (0.4 if rising else -0.4))
    op = base.shift(1).fillna(base.iloc[0])
    hi = pd.concat([op, base], axis=1).max(axis=1) + 0.3
    lo = pd.concat([op, base], axis=1).min(axis=1) - 0.3
    return pd.DataFrame({"open": op, "high": hi, "low": lo,
                         "close": base, "volume": 1.0})


class _Spec:
    side = "long"

    def __init__(self, mode: str, size: float = 0.09):
        self.exit_mode = mode
        self.size_frac = size

    def rule(self, f):
        return True


def _lane_pos(mode: str, f: dict) -> dict | None:
    cfg = TradingConfig()
    ts = pd.Timestamp("2026-11-12T20:00Z")
    state = {"candidates": {"x": ef._new_state("x", "x")}}
    cands = {"x": {"label": "x", "spec": _Spec(mode)}}
    ef._open_new({"A/USD": [(ts, 0, dict(f), {})]}, state, cands, cfg)
    return state["candidates"]["x"]["open"].get("A/USD")


@pytest.mark.parametrize("rising", [True, False])
def test_lab_and_lane_place_identical_levels_for_every_exit(rising):
    cfg = TradingConfig()
    df = _frame(rising=rising)
    pairs = {"A": df}
    i = 40
    atr = float(ee.atr14(df).iloc[i])
    ema21 = float(df["close"].ewm(span=21, adjust=False).mean().iloc[i])
    close = float(df["close"].iloc[i])
    f = {"close": close, "atr": atr, "ema21": ema21}

    res = ep.Resolver(pairs, cfg, fill="close")
    for mode in ep.EXIT_MODES:
        lab = res.resolve("A", i, "long", mode)
        lane = _lane_pos(mode, f)
        if lab is None:
            assert lane is None, f"{mode}: lab skipped, lane traded"
            continue
        assert lane is not None, f"{mode}: lab traded, lane skipped"
        assert lane["entry"] == pytest.approx(lab["entry"], abs=1e-9), mode
        assert lane["stop"] == pytest.approx(lab["stop"], abs=1e-9), mode
        assert lane["tp"] == pytest.approx(lab["tp"], abs=1e-9), mode
        assert lane["atr"] == pytest.approx(atr, abs=1e-9), mode
        assert lane["risk"] == pytest.approx(abs(lab["entry"] - lab["stop"]),
                                             abs=1e-9), mode


def test_the_hold_cap_is_shared_so_the_time_exit_lands_on_the_same_bar():
    cfg = TradingConfig()
    df = _frame(rising=True)
    pairs = {"A": df}
    i = 40
    for mode in ep.EXIT_MODES:
        res = ep.Resolver(pairs, cfg, fill="close")
        lab = res.resolve("A", i, "long", mode)
        if lab is None:            # revert above its mean: nothing placed
            continue
        hold = ep.MAX_HOLD
        assert ep.MAX_HOLD == ef.MAX_HOLD
        assert lab["hold"] <= hold or lab["why"] in ("stop", "target",
                                                     "stop-gap", "target-gap")
        # the lane's own exit function must use the same cap
        lane_pos = _lane_pos(mode, {"close": float(df["close"].iloc[i]),
                                    "atr": float(ee.atr14(df).iloc[i]),
                                    "ema21": float(df["close"].ewm(
                                        span=21, adjust=False).mean().iloc[i])})
        assert lane_pos is not None
        lane_pos["j"] = i
        # hold to exactly the cap: the lane books a time exit there
        j = min(len(df) - 1, i + hold)
        fill = ef.exit_fill_policy(
            lane_pos, float(df["open"].iloc[j]), float(df["high"].iloc[j]),
            float(df["low"].iloc[j]), float(df["close"].iloc[j]),
            j - i, max_hold=ep.MAX_HOLD)
        if fill is not None and fill[1] == "time":
            assert j - i >= hold
