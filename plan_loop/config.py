"""Constants for the paper plan loop."""
from __future__ import annotations

from pathlib import Path

BASE = Path(__file__).resolve().parent.parent          # kraken_scout
WORKSPACE = BASE.parent

PAPER_DIR = BASE / "paper_plan_loop"
PAPER_STATE = PAPER_DIR / "state.json"
PAPER_SETTINGS = PAPER_DIR / "settings.json"
PAPER_CHANGES = PAPER_DIR / "changes.jsonl"
PAPER_TRADES = PAPER_DIR / "paper_trades.jsonl"
PAPER_LIVE_CACHE = PAPER_DIR / "live_market.json"
PAPER_SMALL_RULES = PAPER_DIR / "small_account_rules.json"
SCOUT_CONFIG = BASE / "racer_config.json"

# Live mode is built but OFF in this step.  It needs the env flag below.
LIVE_DIR = BASE / "plan_loop_live"
LIVE_FLAG_ENV = "PLAN_LOOP_LIVE_OK"

# The settings file interface for the bot.  It is NEVER written in paper mode.
LIVE_SETTINGS = WORKSPACE / "kraken_xrp_trading_bot" / "plan_settings.json"

TAPE_PATH = BASE / "scratch" / "kraken_5m_long_183d_aligned.json"
SPREAD_PATH = BASE / "spread_table.json"

BAR_SECONDS = 300
BARS_PER_DAY = 288
DEFAULT_SPREAD_PCT = 0.10        # full spread in % when the coin is not in the table
SLIP_PCT_PER_SIDE = 0.05         # 5 bps slippage each side

# The bot's floor ticket: a plan may not place an order below $50.
MIN_TICKET_USD = 50.0

# Sleeves the loop tests.  One plan per sleeve becomes the sleeve champion.
SLEEVES = (91, 250, 1000, 2500, 10000)

# Assumed fee per side in % for each sleeve.  Small tickets pay the bot's own
# small-balance cost (0.80%/side, round trip 1.60%); larger sleeves pay less.
FEE_SIDE_PCT = {
    91: 0.80,
    250: 0.80,
    1000: 0.40,
    2500: 0.26,
    10000: 0.16,
}

# Fraction of sleeve balance put in one position.  A plan whose ticket is
# below the $50 floor cannot trade at that sleeve (that is the ticket effect).
ALLOC_FRACS = (0.90, 0.50)

# Walk-forward windows, counted in days from the tape start.
TRAIN_DAYS = 63
TEST_DAYS = 21
TRAIN_WINDOW_DAYS = (63, 126)      # older data: 2026-06-16 .. 2026-09-17
UNSEEN_WINDOWS_DAYS = ((126, 147), (147, 168))   # two separate unseen windows
PAPER_WINDOW_DAYS = (168, 183)     # later paper watch window (Oct 29 .. Nov 13)
FOLD_TEST_WINDOWS_DAYS = ((63, 84), (84, 105), (105, 126), (126, 147), (147, 168))

# Promotion gate: net positive after all costs, on BOTH unseen windows.
MIN_TRADES_WINDOW = 6
MIN_TRADES_TOTAL = 15
MIN_TRAIN_TRADES = 12

# Paper watch: demote when the paper result falls below the plan's unseen test
# expectation, scaled to the time since promotion.  Evidence needs either
# MIN_WATCH_TRADES closed trades or MIN_WATCH_BARS bars with at least one trade.
MIN_WATCH_TRADES = 4
MIN_WATCH_DAYS = 5         # 5 days of watch bars with at least one trade

# Live watch: Kraken public OHLC (hourly + daily) replaces the cached tape.
LIVE_WATCH_DAYS = 15       # last 15 days of live hourly bars
LIVE_UNIVERSE = (
    "BTC", "ETH", "ZEC", "XRP", "SOL", "PEPE", "NEAR", "HYPE", "SUI",
    "LTC", "ADA", "TAO", "UNI", "DOGE", "LINK", "AVAX", "INJ", "AAVE",
    "PUMP", "BCH", "XLM", "ATOM", "ARB", "OP", "ONDO", "WLD", "RENDER",
    "BNB", "TRX",
)

# Growth ladder: rungs, buffer and starting paper balance.
LADDER_START_BALANCE = 91.0
LADDER_BUFFER_FRAC = 0.05   # 5% of the boundary: no rung change inside this band

# Read-only Kraken USD balance for the ladder (same keyring entry as the bot).
BALANCE_KEYRING_SERVICE = "workshop"
BALANCE_READ_TIMEOUT = 15.0
