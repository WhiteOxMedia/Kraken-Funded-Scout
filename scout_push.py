"""scout_push.py — the whole instruction in one phone push (Dec 11).

The real contest is traded by hand in the Kraken app. The Scout cannot place
that order, so the PUSH is the product. One entry push must carry everything a
person needs on a lock screen: the coin, the exact dollars, the entry, the
target, the stop, and the time to get out.

Three short lines. No jargon. No percentages alone.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config import TradingConfig

MST = ZoneInfo("America/Denver")



def coin_name(pair_or_coin) -> str:
    """The base coin from a pair or coin: 'SOL/USD' or 'SOLUSD' -> 'SOL'."""
    s = str(pair_or_coin or "").upper().strip()
    if "/" in s:
        return s.split("/", 1)[0]
    if s.endswith("USDT"):
        return s[:-4]
    if s.endswith("USD"):
        return s[:-3]
    return s


# THE CONTEST COINS (Dec 24): ONE shared source of truth, built from the
# 54-pair Kraken Funded contest list in config.TradingConfig.trading_pairs.
# Only these coins may send a phone push; every other coin goes to the
# trading bot with no phone push. The 13-coin fast lane in collect_1m.py
# is a separate scanning priority and is not this list.
CONTEST_PAIRS = tuple(str(p) for p in TradingConfig().trading_pairs)


def _coins_from_pairs(pairs) -> tuple:
    out = []
    for p in pairs:
        c = coin_name(p)
        if c and c not in out:
            out.append(c)
    return tuple(out)


CONTEST_COINS = _coins_from_pairs(CONTEST_PAIRS)
CONTEST_COIN_SET = frozenset(CONTEST_COINS)


def is_contest_coin(pair_or_coin) -> bool:
    """True for every coin in the 54-pair Kraken Funded contest list."""
    return coin_name(pair_or_coin) in CONTEST_COIN_SET


def px(x: float) -> str:
    """A price a person can read: 6 places under $1, 2 places above."""
    if x is None:
        return "—"
    if abs(x) < 1:
        return f"{x:.6f}".rstrip("0").rstrip(".")
    return f"{x:,.2f}"


def coin(pair: str) -> str:
    return str(pair).replace("/", "").replace("USD", "").replace("USDT", "")


def entry_text(pair: str, usd: float, entry: float, target: float,
               stop: float, clock_min: int = 120, at: datetime | None = None,
               paper: bool = False) -> str:
    """The entry instruction. `usd` is the whole size, not a fraction."""
    at = at or datetime.now(MST)
    out_by = at + timedelta(minutes=int(clock_min))
    tag = " PAPER" if paper else ""
    return (f"BUY {coin(pair)} ${usd:,.0f}{tag}\n"
            f"in {px(entry)} · out {px(target)} · stop {px(stop)}\n"
            f"get out by {out_by:%H:%M} ({int(clock_min)} min)")


def exit_text(pair: str, cause: str, exit_px: float, net: float,
              balance: float, paper: bool = False) -> str:
    """The exit instruction, naming the cause: target, stop or time."""
    word = {"target": "target hit", "stop": "stop hit",
            "clock": "time up", "time": "time up"}.get(str(cause).lower(), cause)
    tag = " PAPER" if paper else ""
    money = ("+" if net >= 0 else "-") + f"${abs(net):,.2f}"
    return (f"SELL {coin(pair)} — {word}{tag}\n"
            f"out {px(exit_px)} · {money} · book ${balance:,.2f}")


def trade_id(pair: str, entry_ts: float) -> str:
    """The identity of ONE trade: the coin and the minute it was entered.

    Two trades on the same coin are two ids. A push key built from this can
    never mute a second trade the way `pair|kind` did.
    """
    return f"{coin(pair)}-{int(entry_ts)}"


def short_entry(pair: str) -> str:
    """Two words and a coin. Nothing else goes on the phone."""
    return f"Buy {coin(pair)} Now"


def short_exit(pair: str) -> str:
    return f"Sell {coin(pair)} Now"
