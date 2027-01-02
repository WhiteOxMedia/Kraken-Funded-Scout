"""Live watcher for the Scout Racer active rule (Dec 16).

Reads racer_config.json's active_setting each scan. Implements the same
thrust entry, % risk sizing, stop, hold clock and exit plan as the clean
simulator, and sends hand-followable BUY / SELL pushes to the existing ntfy
topic through background_scanner._send_ntfy (or SCOUT_PUSH_DRY_RUN).

The first Buy push after a rule switch carries the full plan. Later Buy
pushes are short. Each sell push gives the coin, the exact step, the percent
of the position, and the dollar amount at the current entry size.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import scout_push as sp
import contest_rules6 as _rules6
import entry_exit_guards as _guards
import crash_bid_mode as _cbm

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "racer_config.json"
STATE_PATH = ROOT / "racer_live_state.json"
DB_PATH = ROOT / "ohlcv_cache.db"
SPREAD_PATH = ROOT / "spread_table.json"
MST = ZoneInfo("America/Denver")

# Kraken's database symbol for Dogecoin is XDGUSD, while the contest list and
# display pair use DOGE/USD.  Map both directions so the 54-pair list actually
# scans and labels Dogecoin as DOGE.
_DB_ALIASES = {"DOGEUSD": "XDGUSD"}
_DISPLAY_PAIRS = {"XDGUSD": "DOGE/USD"}


def _contest_db_coins() -> list[str]:
    """The 54 Kraken Funded contest pairs from config.py, as DB symbols."""
    from config import TradingConfig
    out: list[str] = []
    for pair in TradingConfig().trading_pairs:
        sym = str(pair).strip().upper().replace("/", "")
        sym = _DB_ALIASES.get(sym, sym)
        if sym and sym not in out:
            out.append(sym)
    return out


COINS = _contest_db_coins()
PUSH_BUFFER = 0.0007
SCAN_INTERVAL_S = 15.0
# ITEM 4 (stalled_exit_wired, default OFF): one fixed-age stall tighten.
STALL_AGE_MIN = 240          # fixed age = 4h
STALL_MIN_FAVORABLE = 0.004  # minimum favorable move = 0.4%
ROUND_TRIP_COST_PCT = 0.08   # Funded round trip, percent (0.04% a side)
SPOT_ROUND_TRIP_COST_PCT = _guards.SPOT_ROUND_TRIP_COST_PCT       # 0.3385%
CONTEST_ROUND_TRIP_COST_PCT = _guards.CONTEST_ROUND_TRIP_COST_PCT  # 0%
# Entry drift cap in percent points (current price vs signal price).
# Read live so a sweep/test can override without editing the file.
DRIFT_MAX_PCT = float(os.environ.get("DRIFT_MAX_PCT") or 3.0)


def _drift_max_pct() -> float:
    try:
        return float(os.environ.get("DRIFT_MAX_PCT") or DRIFT_MAX_PCT)
    except (TypeError, ValueError):
        return float(DRIFT_MAX_PCT)


def _exit_floor_rt_pct(pos: dict | None = None) -> float:
    return _guards.round_trip_cost_pct(pos or {})


def _note_small_profit_block(state, pos, kind, gain_pct, rt_pct, now, px):
    logger.info(
        "racer live SMALL-PROFIT EXIT FLOOR blocked %s %s — gain %+.3f%% "
        "is below round-trip cost %.4f%% at=%s price %.8g",
        kind, pos.get("trade_id") or pos.get("pair") or "?",
        float(gain_pct), float(rt_pct), _now_iso(now), float(px or 0.0))
    try:
        state["small_profit_exit_blocked"] = int(
            state.get("small_profit_exit_blocked") or 0) + 1
        pos["small_profit_blocks"] = int(pos.get("small_profit_blocks") or 0) + 1
        pos["small_profit_blocked_at"] = _now_iso(now)
        pos["small_profit_gain_pct"] = round(float(gain_pct), 4)
    except Exception:
        pass
# ITEM 5 (tide_state_wired, default OFF): unfavorable tide raises the bar
# by one step and cuts size into 0.5-1.0.
TIDE_BAR_STEP = 0.005        # +0.5 percentage point on the thrust bar
TIDE_SIZE_MULT = 0.50        # size multiplier for the OUT (unfavorable) state
PUSH_RETRY_S = 60.0
STATE_VERSION = 1
CATCHUP_MAX_MIN = 1440          # if no checkpoint exists, replay at most 24h
PREV_NEAREST_MAX_AGE_MIN = 60   # nearest 24m-ago bar may be at most 1h older
MISSED_KEEP = 200
HEARTBEAT_PATH = ROOT / "logs" / "racer_live.hb"
PID_PATH = ROOT / "racer_live.pid"
SUSPEND_PATH = ROOT / "racer_suspend.json"

logger = logging.getLogger("racer_live")
PUSH_SENT_KEEP_S = 48 * 3600
_last_rule_block_log = {"ts": 0.0, "key": ""}
_last_suspend_log = {"ts": 0.0, "key": ""}


class RuleChangeBlocked(RuntimeError):
    """A live rule change was refused because a position is still open."""


def _state_path() -> Path:
    return Path(os.environ.get("SCOUT_RACER_STATE_FILE") or STATE_PATH)


def _cursor_path() -> Path:
    return Path(_state_path()).with_name("racer_cursor.json")


def _config_path() -> Path:
    return Path(os.environ.get("SCOUT_RACER_CONFIG") or CONFIG_PATH)


def _saved_tier_shape(tier_key: str, tier: dict | None, balance: float | None = None) -> dict:
    """Tier dict with the saved per-tier slot shape applied for one balance.

    The saved tier block (tier_settings.slot_shape_for_tier) sets the open
    position limit (slots), the per-ticket slot size and the combined
    exposure cap.  $1k switches on balance: one $700 slot below the saved
    switch balance (default $1,070), two $500 slots from it.  Tiers without
    a saved block keep their racer_config slots.
    """
    out = dict(tier or {})
    try:
        import tier_settings as _ts_shape
        shape = _ts_shape.slot_shape_for_tier(tier_key, balance=balance)
        if shape.get("slots"):
            out["slots"] = max(1, int(shape["slots"]))
        if shape.get("slot_usd"):
            out["slot_usd"] = float(shape["slot_usd"])
        if shape.get("money_cap_usd") is not None:
            out["money_cap_usd"] = float(shape["money_cap_usd"])
        if shape.get("slot_switch_balance_usd") is not None:
            out["slot_switch_balance_usd"] = float(shape["slot_switch_balance_usd"])
    except Exception:
        pass
    out["slots"] = max(1, int(out.get("slots") or out.get("n_slots") or 1))
    return out


def _saved_crash_bid(tier_key: str) -> dict | None:
    """Saved crash-bid settings for the $25k tier only (fail closed)."""
    try:
        import tier_settings as _ts_cb
        return _ts_cb.crash_bid_for_tier(tier_key)
    except Exception:
        return None


def _crash_bid_limit(tier_key: str, tier: dict | None, tide_state,
                     table: dict | None = None) -> int:
    """Tier slots capped by the shared tide slot table."""
    base = max(1, int((tier or {}).get("slots") or 1))
    tbl = table
    if isinstance(tbl, dict) and tbl and not any(
            k in tbl for k in ("1k", "10k", "25k", "100k")):
        tbl = {str(tier_key): tbl}
    return _cbm.effective_slots(tier_key, tide_state, base, tbl)


def _previous_close(con: sqlite3.Connection | None, pair: str, ts_bar: int):
    """Last valid 1m close strictly before this bar (causal prev close)."""
    if con is None:
        return None
    try:
        row = con.execute(
            "SELECT close FROM ohlcv1m WHERE pair=? AND ts<? AND close>0 "
            "ORDER BY ts DESC LIMIT 1", (str(pair), int(ts_bar))).fetchone()
        return float(row[0]) if row and row[0] is not None else None
    except Exception:
        return None


def _open_crash_bid_position(state: dict, cb_cfg: dict, coin: str,
                             ts_bar: int, fill_px: float, cfg: dict,
                             setting: dict, tier_key: str, tier: dict,
                             account: dict, now: float,
                             tide_state=None, slots_limit=None) -> bool:
    """Open one fixed-ticket crash-bid paper position at the fill price."""
    params = dict(cb_cfg.get("crash_bid") or {})
    ticket = float(params.get("ticket_usd") or 0.0)
    target_pct = float(params.get("target_pct") or 0.0)
    hold_min = int(params.get("hold_min") or 0)
    if ticket <= 0.0 or target_pct <= 0.0 or hold_min <= 0 or fill_px <= 0.0:
        return False
    pair = str(coin[:-3] + "/USD") if str(coin).endswith("USD") else str(coin)
    if any(_pair_db(p.get("pair")) == str(coin)
           for p in (state.get("open") or []) if isinstance(p, dict)):
        return False
    balance = float(account.get("current_balance") or tier.get("start") or 0.0)
    cb_setting = {
        "family": "crash-bid",
        "entry_mode": "crash-bid",
        "params": {},
        "push_usd": float(setting.get("push_usd") or 0.0),
        "goal": target_pct / 100.0,
        "stop": 0.0,
        "hold": hold_min,
        "trail": None,
        "partial": "none",
        "ladder": "none",
        "risk_mode": "dollar",
        "risk_value": 0.0,
        "gate": "none",
        "floor_lock": "none",
        "no_rotate": True,
        "filters": {},
    }
    pos = {
        "pair": pair,
        "coin": _coin_short(pair),
        "entry_ts": int(ts_bar),
        "entry_price": float(fill_px),
        "signal_ts": int(ts_bar),
        "signal_px": float(fill_px),
        "strength": 0.0,
        "notional": float(ticket),
        "risk_usd": 0.0,
        "balance_at_entry": balance,
        "remaining_frac": 1.0,
        "steps_done": [],
        "exit_legs": [],
        "trade_id": f"BUY:{_coin_short(pair)}-{int(ts_bar)}",
        "plan": [],
        "setting": json.loads(json.dumps(cb_setting)),
        "opened_at": _now_iso(now),
        "tide_size_mult": 1.0,
        "tide_state": tide_state,
        "slots_limit": (int(slots_limit) if slots_limit is not None else None),
        "phase": str(setting.get("phase") or cfg.get("active_phase")
                     or _phase_tag(account)),
        "regime": str(setting.get("regime") or cfg.get("active_regime") or ""),
        "buy_push_queued": False,
        "buy_reason": (f"CRASH-BID — buy limit {float(params.get('x_pct') or 0.0):g}% "
                       f"under the previous 1m close, fill {sp.px(float(fill_px))}"),
        "tier_key": str(tier_key),
        "slot_usd": float(tier.get("slot_usd") or ticket),
        "size_frac": 0.0,
        "champion_reason": None,
        "champion_size_mult": 1.0,
        "champion_score_mult": 1.0,
        "champion_pvp_score": {},
        "guard_size_mult": 1.0,
        "guard_blocked": False,
        "guard_reason": "crash-bid fixed ticket",
        "guard_drawdown_pct": 0.0,
        "survival_guard": {"blocked": False, "decision": "crash-bid fixed ticket"},
        "entry_mode": "crash-bid",
        "crash_bid": dict(params),
        "fee_rt_pct": float(params.get("fee_rt_pct") or _cbm.CRASH_BID_FEE_RT_PCT),
        "_source": "crash_bid",
        "entry_fill_source": "crash_bid_limit",
    }
    state.setdefault("open", []).append(pos)
    try:
        _record_contest_entry(pos, cb_setting)
    except Exception as exc:
        logger.error("racer live CRASH-BID CONTEST LEDGER ENTRY FAILED %s: %s",
                     _coin_short(pair), exc)
        state["open"] = [p for p in state.get("open", []) if p is not pos]
        raise
    try:
        import background_scanner as bs
        bs.racer_trade_open(pair, pos["trade_id"], float(fill_px),
                            ts=float(ts_bar))
        bs.racer_watch_open(pair, float(fill_px), float(ticket),
                            target_pct, hold_min, pos["trade_id"],
                            why=f"RACER crash-bid paper entry — {pos['buy_reason']}",
                            added=pos.get("opened_at"))
    except Exception as exc:
        logger.warning("racer live crash-bid trade-open/watch failed for %s: %s",
                       pair, exc)
    logger.info(
        "racer live CRASH-BID ENTRY %s fill %.8g ticket $%.2f target +%.2f%% "
        "hold %d min tide %s limit %s",
        _coin_short(pair), float(fill_px), ticket, target_pct, hold_min,
        tide_state, slots_limit)
    return True


def _crash_bid_entries_for_bar(state: dict, cb_cfg: dict, bars_here: dict,
                               ts_bar: int, past: bool, cfg: dict,
                               setting: dict, tier_key: str, tier: dict,
                               account: dict, con: sqlite3.Connection | None,
                               now: float, counters: dict | None = None,
                               block_entries: bool = False) -> int:
    """Scan the 13 crash-bid coins at one closed bar and fill signals."""
    if block_entries or past:
        return 0
    params = dict(cb_cfg.get("crash_bid") or {})
    x_pct = float(params.get("x_pct") or 0.0)
    if x_pct <= 0.0:
        return 0
    table = cb_cfg.get("tide_slot_table")
    tide_state = _tide_state_now()
    limit = _crash_bid_limit(tier_key, tier, tide_state, table)
    if len(state.get("open") or []) >= limit:
        return 0
    open_coins = {_pair_db(p.get("pair"))
                  for p in (state.get("open") or []) if isinstance(p, dict)}
    opened = 0
    for coin in _cbm.CRASH_BID_COINS:
        if len(state.get("open") or []) >= limit:
            break
        if coin in open_coins:
            continue
        bar = bars_here.get(coin)
        if bar is None:
            continue
        ts_b, op, hi, lo, cl, _vol = bar
        if int(ts_b) != int(ts_bar):
            continue
        prev_close = _previous_close(con, coin, int(ts_bar))
        if prev_close is None or prev_close <= 0.0:
            continue
        fill_px = _cbm.crash_bid_fill(
            prev_close, float(op), float(hi), float(lo), float(cl),
            x_pct, float(_cbm.CRASH_BID_TICKS[coin]))
        if fill_px is None:
            continue
        if _open_crash_bid_position(
                state, cb_cfg, coin, int(ts_bar), float(fill_px), cfg,
                setting, tier_key, tier, account, now,
                tide_state=tide_state, slots_limit=limit):
            opened += 1
            open_coins.add(coin)
    if opened and counters is not None:
        counters["crash_bid_entries"] = (
            counters.get("crash_bid_entries", 0) + opened)
    return opened


def _plate_dial_on(name: str) -> bool:
    try:
        import plate_wiring
        return bool(plate_wiring.dial_on(name))
    except Exception:
        return False


def _tide_state_now():
    """Current causal tide state from the fresh 1h candle cache (fail closed)."""
    try:
        import background_scanner as bs
        _pct, state = bs._fleet_tide()
    except Exception:
        return None
    st = str(state or "").strip().upper()
    return st if st in ("RISING", "FLAT", "OUT") else None


def _tide_unfavorable() -> bool:
    """True only when tide_state_wired is ON and the current tide is OUT."""
    if not _plate_dial_on("tide_state_wired"):
        return False
    return _tide_state_now() == "OUT"


def _master_cooldown_no_buy(now: float) -> bool:
    """Same master cooldown read as the scanner: 20:00-24:00 Denver no buys.

    The scanner calls background_scanner.get_time_block(hour, dow) with the
    Denver clock; the racer asks the same function for the bar's close time.
    Fail-open on a read error, like the scanner gates.
    """
    try:
        import background_scanner as _bs
        _dt = datetime.fromtimestamp(float(now), MST)
        _blk = _bs.get_time_block(_dt.hour, _dt.weekday())
        return bool(_blk[5]) if _blk and len(_blk) > 5 else False
    except Exception:
        return False


def _champion_pvp_score() -> dict:
    """Read the pick-vs-pick paper score for the champion size multiplier."""
    try:
        import pick_vs_pick as _pvp
        sc = _pvp.summary()
        return sc if isinstance(sc, dict) else {}
    except Exception:
        return {}


def _load_champion(now: float | None = None):
    """Read the scanner's chosen champion. Fail-closed when absent/stale."""
    try:
        import champion_state
        return champion_state.load_champion(now=now)
    except Exception:
        return None


def _suspend_path() -> Path:
    return Path(os.environ.get("SCOUT_RACER_SUSPEND_FILE") or SUSPEND_PATH)


def _suspend_state(rule_hash: str | None = None) -> dict | None:
    """Read the rule suspension file. Match setting_sha256 when given.

    A suspended rule takes no new entries and clears old pending triggers.
    Exit handling for open positions still runs. Delete the file (or set
    suspended false) to resume.
    """
    path = _suspend_path()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except Exception:
        # Fail closed: an unreadable suspend file stays suspended.
        return {"suspended": True, "rule": "unreadable suspend file",
                "by": "fail-closed", "at": None,
                "reason": f"cannot read {path.name}"}
    try:
        doc = json.loads(raw)
    except Exception:
        return {"suspended": True, "rule": "unreadable suspend file",
                "by": "fail-closed", "at": None,
                "reason": f"cannot parse {path.name}"}
    if not isinstance(doc, dict) or not doc.get("suspended"):
        return None
    h = str(doc.get("setting_sha256") or "").strip()
    if h and rule_hash and h != rule_hash:
        return None
    return doc


def _push_sent_path() -> Path:
    return Path(os.environ.get("SCOUT_PUSH_SENT_FILE") or (ROOT / "push_sent.json"))


def _log_path() -> Path:
    return Path(os.environ.get("SCOUT_RACER_LOG_FILE")
                or (ROOT / "logs" / "racer_live.log"))


def _setup_logging() -> None:
    path = _log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for h in list(root.handlers):
        if getattr(h, "_racer_live_handler", False):
            root.removeHandler(h)
            try:
                h.close()
            except Exception:
                pass
    try:
        fh = logging.FileHandler(path, encoding="utf-8")
        fh.setFormatter(fmt)
        fh._racer_live_handler = True
        root.addHandler(fh)
    except OSError:
        pass
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    sh._racer_live_handler = True
    root.addHandler(sh)


def _load_push_sent() -> dict:
    try:
        doc = json.loads(_push_sent_path().read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            out = {}
            for k, v in doc.items():
                try:
                    out[str(k)] = float(v)
                except (TypeError, ValueError):
                    continue
            return out
    except Exception:
        pass
    return {}


def _save_push_sent(doc: dict) -> None:
    path = _push_sent_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _push_already_sent(key: str, now: float) -> bool:
    if not key:
        return False
    doc = _load_push_sent()
    try:
        ts = float(doc.get(str(key)))
    except (TypeError, ValueError):
        return False
    return 0.0 <= (now - ts) < PUSH_SENT_KEEP_S


def _mark_push_sent(key: str, now: float) -> None:
    if not key:
        return
    doc = _load_push_sent()
    cut = now - PUSH_SENT_KEEP_S
    doc = {k: v for k, v in doc.items() if float(v) >= cut}
    doc[str(key)] = float(now)
    _save_push_sent(doc)


def _load_cursor() -> dict:
    try:
        doc = json.loads(_cursor_path().read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}


def _save_cursor(state: dict, now: float) -> None:
    try:
        path = _cursor_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps({
            "coin_cursor": state.get("coin_cursor") or {},
            "last_scan_at": _now_iso(now),
            "rule_hash": state.get("rule_hash"),
        }, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def _beat() -> None:
    try:
        path = Path(os.environ.get("SCOUT_RACER_HB_FILE") or HEARTBEAT_PATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


def _now_iso(now: float | None = None) -> str:
    return datetime.fromtimestamp(now if now is not None else time.time(),
                                  timezone.utc).isoformat()


def _usd(x: float) -> str:
    return f"${float(x):,.2f}"


def _pct(x: float) -> str:
    return f"{float(x) * 100:.4f}".rstrip("0").rstrip(".") + "%"


def _coin_short(pair: str) -> str:
    c = str(pair).replace("/", "").replace("USD", "").upper()
    return "DOGE" if c == "XDG" else c


def _pair_display(pair: str | None) -> str:
    """Display/contest pair form; Dogecoin DB XDGUSD -> DOGE/USD."""
    raw = str(pair or "").strip()
    p = raw.upper().replace("/", "")
    if p in _DISPLAY_PAIRS:
        return _DISPLAY_PAIRS[p]
    return raw


def _pair_exchange(pair: str | None) -> str:
    """CCXT/exchange pair form (SOL/USD) from a DB or display symbol."""
    p = str(pair or "").strip().upper()
    if "/" not in p and p.endswith("USD") and len(p) > 3:
        p = p[:-3] + "/USD"
    return _pair_display(p)

def _phase_tag(account: dict | None = None) -> str:
    """Active phase tag for Scout Pro pushes (CONTEST / FUNDED ...)."""
    try:
        import contest_account as _ca
        st = account if isinstance(account, dict) else _ca.load_state()
        return _ca.phase_push_label(st)
    except Exception:
        return "CONTEST"


def _neutral_regime(state: dict | None = None) -> dict:
    """Offline/test fallback: no live feed, no profile change."""
    import market_regime as _mr
    saved = (state or {}).get("regime_reading") if isinstance(state, dict) else None
    if isinstance(saved, dict) and saved.get("regime") in _mr.REGIMES:
        out = dict(saved)
        out["profile"] = _mr.profile_for(out["regime"])
        return out
    return {
        "regime": _mr.CHOP_RANGE,
        "profile": _mr.profile_for(_mr.CHOP_RANGE),
        "breadth": 0.5, "realized_vol_pct": 0.0,
        "sit_out": bool(_mr.profile_for(_mr.CHOP_RANGE).get("sit_out")),
        "data_ok": False,
        "source": "offline-fallback",
    }


def _read_regime(now: float | None = None) -> dict:
    """Live Kraken regime read (tests monkeypatch this function)."""
    import market_regime as _mr
    return _mr.read_live_regime(now=now)


def _tier_key(cfg: dict, account: dict | None) -> str:
    tiers = cfg.get("tiers") or {}
    acct = account or {}
    try:
        contest_tier = int(acct.get("tier") or 0)
    except (TypeError, ValueError):
        contest_tier = 0
    table = {1000: "1k", 10000: "10k", 25000: "25k", 100000: "100k"}
    key = table.get(contest_tier)
    if key and key in tiers:
        return key
    bal = float(acct.get("current_balance") or 0.0)
    if tiers:
        return min(tiers, key=lambda k: abs(float((tiers[k] or {}).get("start") or 0) - bal))
    return "1k"


def _account_state() -> dict:
    try:
        import contest_account as ca
        st = ca.load_state()
        if isinstance(st, dict):
            return st
    except Exception:
        pass
    try:
        return json.loads((ROOT / "contest_account.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _tier_push_figure(account: dict | None = None) -> float:
    """The phone push fires at the tier's own push figure, not $1.00.

    push_rule.push_usd(tier) reads the tier ($1,000 -> $0.10). Tier comes
    from the contest account state (`tier`), never from round(balance): a
    balance of $1,000.x rounds to 1001 and misses the tier map.
    """
    acct = account if isinstance(account, dict) else _account_state()
    try:
        tier = int(acct.get("tier") or 0)
    except (TypeError, ValueError):
        tier = 0
    try:
        import push_rule as pr
        if tier:
            return float(pr.push_usd(tier))
        try:
            bal = float(acct.get("contest_size") or acct.get("current_balance") or 0.0)
        except (TypeError, ValueError):
            bal = 0.0
        if bal > 0:
            return float(pr.push_usd(int(bal)))
        return float(getattr(pr, "DEFAULT_PUSH_USD", 0.10))
    except Exception:
        return 0.10


def _net_pnl_at(entry: float, price: float, size: float, pair: str) -> float:
    """Contest paper net PnL at a price, after the pair's round-trip cost."""
    try:
        import contest_account as ca
        p = str(pair or "").upper().strip()
        if "/" not in p and p.endswith("USD") and len(p) > 3:
            p = p[:-3] + "/USD"
        _gross, _cost, net = ca.pnl_net_usd(
            float(entry), float(price), float(size), p)
        return float(net)
    except Exception:
        return 0.0


def _load_spreads() -> dict:
    try:
        doc = json.loads(SPREAD_PATH.read_text(encoding="utf-8"))
        return doc.get("pairs") or {}
    except Exception:
        return {}


def _spread_pct(spreads: dict, pair: str) -> float:
    base = _coin_short(pair)
    ent = spreads.get(base) or spreads.get(base + "USD") or {}
    try:
        return float(ent.get("avg_pct") or 0.08)
    except (TypeError, ValueError):
        return 0.08


def _floor_spread_pct(spreads: dict, pair: str, account: dict | None = None) -> float:
    """Measured round-trip spread for the spread-clearing floor.

    Live uses spread_table through `spreads`.  The twin passes its tape
    cost table per pair on the account so its floor reads the tape's own
    measured spreads without changing the live spread-cap filter.
    """
    try:
        ov = (account or {}).get("_spread_clearing_by_pair") if isinstance(account, dict) else None
        if isinstance(ov, dict):
            key = _coin_short(pair)
            if ov.get(key) is not None:
                return float(ov[key])
            if ov.get(pair) is not None:
                return float(ov[pair])
    except Exception:
        pass
    return _spread_pct(spreads, pair)


def spread_clearing_floor_usd(goal_frac: float, spread_pct: float,
                              push_usd: float = 0.10,
                              spread_cap_pct: float | None = 2.5,
                              min_ticket_usd: float = 50.0) -> tuple[float | None, str]:
    """Smallest ticket whose net goal profit clears the pair's spread.

    The take at the goal must pay the pair's measured round-trip spread and
    still leave at least the tier's smallest net win (the phone-push figure;
    $0.10 at $1k).  The existing $50 order floor is a lower bound.  If the
    spread cap is exceeded or the spread is at/above the goal, no ticket
    clears it.  Returns (floor_usd or None, why).
    """
    try:
        goal = float(goal_frac or 0.0)
        sp = float(spread_pct or 0.0)
    except (TypeError, ValueError):
        return None, "goal or spread is unreadable"
    if spread_cap_pct is not None and sp > float(spread_cap_pct) + 1e-12:
        return None, (f"spread {sp:.3f}% is over the {float(spread_cap_pct):g}% "
                      "spread cap")
    edge = goal - sp / 100.0
    if edge <= 1e-12:
        return None, (f"spread {sp:.3f}% equals or exceeds the "
                      f"{goal * 100.0:.3f}% goal — no ticket clears it")
    try:
        fig = max(0.0, float(push_usd or 0.0))
    except (TypeError, ValueError):
        fig = 0.10
    need = (fig / edge) if fig > 0.0 else 0.0
    floor_min = max(50.0, float(min_ticket_usd or 0.0))
    floor = max(floor_min, need)
    return float(floor), (f"ticket >= ${floor:,.2f} clears spread {sp:.3f}% "
                          f"at goal {goal * 100.0:.3f}% with ${fig:.2f} net "
                          f"(order floor ${floor_min:,.0f})")


def _entry_filters(setting: dict) -> dict:
    """The optional entry filters of a live rule setting."""
    filt = (setting or {}).get("filters") if isinstance(setting, dict) else None
    return filt if isinstance(filt, dict) else {}


def _filter_summary(setting: dict) -> str:
    f = _entry_filters(setting)
    if not f:
        return ""
    bits: list[str] = []
    if str(f.get("avg_1h") or "").lower() == "above":
        bits.append("price above 1h avg")
    trend = str(f.get("trend_5m") or "").lower()
    if trend:
        bits.append(f"5m trend {trend}")
    try:
        hl = int(f.get("hour_len") if f.get("hour_len") is not None else 24)
        hs = int(f.get("hour_start") or 0)
    except (TypeError, ValueError):
        hl, hs = 24, 0
    if 0 < hl < 24:
        bits.append(f"hours {hs:02d}-{(hs + hl) % 24:02d} UTC")
    else:
        bits.append("all hours")
    if f.get("spread_cap_pct") is not None:
        try:
            bits.append(f"spread <= {float(f['spread_cap_pct']):g}%")
        except (TypeError, ValueError):
            pass
    if f.get("cooldown_min") is not None:
        try:
            bits.append(f"cooldown {int(f['cooldown_min'])}m")
        except (TypeError, ValueError):
            pass
    return "; ".join(bits)


def _cooldown_ok(state: dict, pair: str, ts_b: int, setting: dict) -> bool:
    f = _entry_filters(setting)
    try:
        cd_min = int(f.get("cooldown_min") or 0)
    except (TypeError, ValueError):
        cd_min = 0
    if cd_min <= 0:
        return True
    last = int((state.get("coin_last_entry") or {}).get(_pair_db(pair)) or 0)
    elapsed_s = int(ts_b) - last
    if last > 0 and elapsed_s < cd_min * 60:
        logger.info("racer cooldown skip: %s — %.1f min since last entry, needs %d min",
                    pair, max(0.0, elapsed_s / 60.0), cd_min)
        return False
    return True


def _setting_hash(setting: dict) -> str:
    import hashlib
    raw = json.dumps(setting or {}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _pos_setting(pos: dict, fallback: dict | None = None) -> dict:
    """Exit setting for one open position: the setting it was opened with.

    A live rule change applies to new pushes only, so an open push keeps its
    own goal, stop and hold.  Legacy positions without a snapshot use fallback.
    """
    snap = pos.get("setting") if isinstance(pos, dict) else None
    if isinstance(snap, dict) and snap:
        return snap
    return fallback or {}


def _load_config() -> dict:
    return json.loads(_config_path().read_text(encoding="utf-8"))


def _load_state() -> dict:
    try:
        doc = json.loads(_state_path().read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            return doc
    except Exception:
        pass
    return {}


def _save_state(state: dict) -> None:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, path)


def _connect_ro(db_path: Path | None = None) -> sqlite3.Connection:
    p = Path(db_path or DB_PATH).resolve()
    return sqlite3.connect(f"{p.as_uri()}?mode=ro", uri=True, timeout=5)


def _cutoff(now: float) -> int:
    """Latest closed 1-minute bar timestamp (bar open time)."""
    return int(now // 60) * 60 - 60


def _latest_closed_ts(con: sqlite3.Connection, pair: str, cutoff: int) -> int:
    row = con.execute(
        "SELECT MAX(ts) FROM ohlcv1m WHERE pair=? AND ts<=?", (pair, cutoff)
    ).fetchone()
    return int(row[0] or 0)


def _new_bars(con: sqlite3.Connection, pair: str, after_ts: int, cutoff: int):
    return con.execute(
        "SELECT ts, open, high, low, close, volume FROM ohlcv1m "
        "WHERE pair=? AND ts>? AND ts<=? ORDER BY ts",
        (pair, int(after_ts), int(cutoff)),
    ).fetchall()


def _close_at(con: sqlite3.Connection, pair: str, ts: int):
    row = con.execute(
        "SELECT close FROM ohlcv1m WHERE pair=? AND ts=?", (pair, int(ts))
    ).fetchone()
    return float(row[0]) if row and row[0] is not None else None


def _bar_at(con: sqlite3.Connection, pair: str, ts: int):
    """Exact 1m bar from the collector's ohlcv1m table (same source as scans)."""
    return con.execute(
        "SELECT ts, open, high, low, close, volume FROM ohlcv1m "
        "WHERE pair=? AND ts=?", (pair, int(ts))
    ).fetchone()


def _last_trade_bar(con: sqlite3.Connection, pair: str, ts: int):
    """Latest real trade bar at or before ts; fall back to any priced bar."""
    row = con.execute(
        "SELECT ts, open, high, low, close, volume FROM ohlcv1m "
        "WHERE pair=? AND ts<=? AND volume>0 AND close>0 "
        "ORDER BY ts DESC LIMIT 1", (pair, int(ts))
    ).fetchone()
    if row is None:
        row = con.execute(
            "SELECT ts, open, high, low, close, volume FROM ohlcv1m "
            "WHERE pair=? AND ts<=? AND close>0 "
            "ORDER BY ts DESC LIMIT 1", (pair, int(ts))
        ).fetchone()
    return row


def _nearest_price(con: sqlite3.Connection, pair: str, ts: int):
    """Nearest available priced bar at or before ts (even zero-volume)."""
    row = con.execute(
        "SELECT ts, close FROM ohlcv1m WHERE pair=? AND ts<=? AND close>0 "
        "ORDER BY ts DESC LIMIT 1", (pair, int(ts))
    ).fetchone()
    if row is None:
        return None, None
    return int(row[0]), float(row[1])


def _avg_1h_price(con: sqlite3.Connection, pair: str, ts_b: int,
                  px: float):
    """Mean of the last 60 one-minute closes, forward-filled, ending at ts_b."""
    ts_b = int(ts_b)
    start = ts_b - 59 * 60
    rows = con.execute(
        "SELECT ts, close FROM ohlcv1m WHERE pair=? AND ts>=? AND ts<=? "
        "AND close>0 ORDER BY ts",
        (pair, start - 3600, ts_b),
    ).fetchall()
    if not rows:
        return None
    prices: list[float] = []
    j = 0
    last = None
    for minute in range(start, ts_b + 1, 60):
        while j < len(rows) and int(rows[j][0]) <= minute:
            last = float(rows[j][1])
            j += 1
        if last is None or last <= 0.0:
            return None
        prices.append(last)
    if len(prices) < 60:
        return None
    if px and px > 0.0:
        prices[-1] = float(px)
    return sum(prices) / len(prices)


def signal_strength(con: sqlite3.Connection, pair: str, ts_b: int,
                    bar: tuple, mins: int, filters: dict | None = None,
                    spreads: dict | None = None):
    """Evaluate the thrust signal without dropping a valid signal on a
    missing or zero-volume minute.

    - A real-volume bar is used as-is; old rules require green (close > open).
    - A zero-volume/missing minute uses the last known trade price.
    - The 24m-ago price uses the nearest available bar at or before the
      target time, not an exact timestamp lookup.
    - When filters are given (the approved rank 1 live rule), apply the
      entry filters: price above 1h average, 5m trend, optional hours and
      spread cap.  The momentum condition itself is close vs the window ago.
    """
    ts_b = int(ts_b)
    _ts, op, _hi, _lo, cl, vol = bar
    op = float(op) if op is not None else 0.0
    cl = float(cl) if cl is not None else 0.0
    vol = float(vol or 0.0)
    if vol > 0.0 and cl > 0.0:
        px = cl
        green = cl > op if op > 0.0 else True
        used = "bar"
    else:
        row = _last_trade_bar(con, pair, ts_b)
        if row is None:
            return None
        px = float(row[4])
        if px <= 0.0:
            return None
        row_op = float(row[1]) if row[1] is not None else 0.0
        green = px > row_op if row_op > 0.0 else True
        used = "last_trade"
    filt = filters if isinstance(filters, dict) else {}
    if filt:
        if str(filt.get("avg_1h") or "").lower() == "above":
            avg = _avg_1h_price(con, pair, ts_b, px)
            if avg is None or px <= avg:
                return None
        trend = str(filt.get("trend_5m") or "").lower()
        if trend in ("down", "up"):
            _p5_ts, prev5 = _nearest_price(con, pair, ts_b - 5 * 60)
            if prev5 is None or prev5 <= 0.0:
                return None
            if trend == "down" and not (px < prev5):
                return None
            if trend == "up" and not (px > prev5):
                return None
        try:
            hl = int(filt.get("hour_len") if filt.get("hour_len") is not None else 24)
            hs = int(filt.get("hour_start") or 0)
        except (TypeError, ValueError):
            hl, hs = 24, 0
        if 0 < hl < 24:
            hour = (ts_b // 3600) % 24
            if ((hour - hs) % 24) >= hl:
                return None
        if filt.get("spread_cap_pct") is not None:
            try:
                cap = float(filt.get("spread_cap_pct"))
                if _spread_pct(spreads or {}, pair) > cap:
                    return None
            except (TypeError, ValueError):
                return None
    elif not green:
        return None
    target = ts_b - int(mins) * 60
    prev_ts, prev_px = _nearest_price(con, pair, target)
    if prev_px is None or prev_px <= 0.0:
        return None
    if prev_ts is None or (target - int(prev_ts)) > PREV_NEAREST_MAX_AGE_MIN * 60:
        return None
    strength = px / prev_px - 1.0
    return {
        "px": px,
        "prev_px": prev_px,
        "prev_ts": prev_ts,
        "strength": strength,
        "used": used,
    }


def hump_signal_strength(con: sqlite3.Connection, pair: str, ts_b: int,
                         threshold: float):
    """Evaluate a 5-minute hump trigger from live 1m bars ending at ts_b.

    Causal state machine: hunt a low, signal when close rises threshold from
    the low, then wait for a fall of threshold from the high before the next
    hump.  Only evaluated when the 1m bar closes a 5m bucket.
    """
    ts_b = int(ts_b)
    lo_ts = ts_b - 1200 * 60
    rows = con.execute(
        "SELECT ts, open, high, low, close, volume FROM ohlcv1m "
        "WHERE pair=? AND ts>? AND ts<=? ORDER BY ts",
        (pair, lo_ts, ts_b)).fetchall()
    if len(rows) < 10:
        return None
    groups = {}
    for ts, op, hi, lo, cl, _vol in rows:
        if cl is None or float(cl) <= 0:
            continue
        g = (int(ts) // 300) * 300
        cl = float(cl)
        if g not in groups:
            groups[g] = {"h": float(hi or cl), "l": float(lo or cl),
                         "c": cl, "last_ts": int(ts)}
        else:
            gr = groups[g]
            gr["h"] = max(gr["h"], float(hi or cl))
            gr["l"] = min(gr["l"], float(lo or cl))
            gr["c"] = cl
            gr["last_ts"] = int(ts)
    bars = [groups[g] for g in sorted(groups)]
    if len(bars) < 5 or bars[-1]["last_ts"] != ts_b:
        return None
    hunting = True
    low = float("inf")
    high = float("-inf")
    triggered = False
    for bar in bars:
        cv = bar["c"]
        triggered = False
        if hunting:
            if cv < low:
                low = cv
            if low > 0 and cv >= low * (1.0 + threshold):
                triggered = True
                hunting = False
                high = cv
        else:
            if cv > high:
                high = cv
            if high > 0 and cv <= high * (1.0 - threshold):
                hunting = True
                low = cv
    if not triggered:
        return None
    px = bars[-1]["c"]
    return {"px": px, "strength": float(px / low - 1.0), "used": "hump_5m"}


# ── The plan (from the active setting's clean simulator definitions) ────
def plan_steps(setting: dict) -> list[dict]:
    """Executable hand plan.

    The simulator plan is ladder + partial with an 80% aggregate cap, so the
    raw fractions of half1 + 3step over-allocate if read literally. Anthony's
    rule in words is: sell half at +1%, then sell the rest in the 3-step
    ladder. This turns that into copyable steps without ever selling more than
    100%: the ladder percentages are taken against the rest left after the
    partial (the half), at the ladder levels +1%, +3%, +6%.
    """
    partial = str(setting.get("partial") or "none")
    ladder = str(setting.get("ladder") or "none")
    steps: list[dict] = []
    rest_frac = 1.0
    partial_defs = {
        "half1": [(0.5, 0.010, "HALF AT +1%")],
        "half2": [(0.5, 0.020, "HALF AT +2%")],
        "half3": [(0.5, 0.030, "HALF AT +3%")],
    }
    ladder_defs = {
        "none": [],
        "2step": [(0.5, 0.020), (0.25, 0.050)],
        "3step": [(0.4, 0.010), (0.3, 0.030), (0.3, 0.060)],
        "trail2": [(0.5, 0.020)],
    }
    for i, (frac, lev, label) in enumerate(partial_defs.get(partial, []), 1):
        steps.append({
            "key": f"partial{i}",
            "label": label,
            "level": float(lev),
            "frac_of_orig": float(frac),
            "basis": f"{_pct(frac)} of position",
            "desc": f"{_pct(frac)} of position",
        })
        rest_frac -= float(frac)
    rest_frac = max(0.0, rest_frac)
    ladder_rows = ladder_defs.get(ladder, [])
    for i, (frac, lev) in enumerate(ladder_rows, 1):
        frac_orig = rest_frac * float(frac)
        label = f"LADDER STEP {i}/{len(ladder_rows)} (+{_pct(lev)})"
        steps.append({
            "key": f"ladder{i}",
            "label": label,
            "level": float(lev),
            "frac_of_orig": float(frac_orig),
            "ladder_frac": float(frac),
            "basis": f"{_pct(frac)} of the rest ({_pct(frac_orig)} of position)",
            "desc": f"{_pct(frac)} of the rest ({_pct(frac_orig)} of position)",
        })
    return steps


def _risk_values(setting: dict, tier: dict, balance: float) -> tuple[float, float, float]:
    """Return (risk_dollars, notional, stop_fraction).

    An optional tier size_frac caps the notional at that share of balance.
    Tier 1k uses 0.25 (25% of book per entry, from the depth-capped search).
    """
    stop = float(setting.get("stop") or 0.05)
    rv = float(setting.get("risk_value") or 0.05)
    mode = str(setting.get("risk_mode") or "percent")
    base_slot = float(tier.get("slot_usd") or tier.get("start") or 1000.0)
    if mode == "percent":
        risk_d = rv * max(0.0, float(balance))
        notional = min(base_slot, risk_d / stop) if stop > 0 else 0.0
    elif mode == "dollar":
        risk_d = rv * float(tier.get("unit") or 1.0)
        notional = min(base_slot, risk_d / stop) if stop > 0 else 0.0
    else:
        risk_d = rv * max(0.0, float(balance))
        notional = base_slot
    try:
        override = setting.get("size_frac_override")
        size_frac = (float(override) if override is not None
                     else float(tier.get("size_frac") or 0.0))
    except (TypeError, ValueError):
        size_frac = 0.0
    if size_frac > 0:
        notional = min(notional, max(0.0, float(balance)) * size_frac)
    # Tournament auto-rollback defensive sizing: multiplies new size when the
    # funded Champion breaches a drawdown/loss guardrail (1.0 in normal state).
    try:
        import funded_tournament as _ft
        tourn_mult = float(_ft.live_size_multiplier() or 1.0)
    except Exception:
        tourn_mult = 1.0
    if tourn_mult != 1.0:
        notional = float(notional) * tourn_mult
        risk_d = float(risk_d) * tourn_mult
    return risk_d, notional, stop


def _entry_rule_text(setting: dict) -> str:
    params = setting.get("params") or {}
    if str(setting.get("entry_mode") or "") == "crash-bid":
        return ("Crash-bid — buy limit 4.0% under the previous 1m close "
                "(fill at min(open, bid), one tick through the bid)")
    if str(setting.get("family") or "") == "hump":
        th = float(params.get("threshold") or 0.02)
        return (f"Hump — +{_pct(th)} rise from the swing low on any of the 13 coins")
    mins = int(params.get("mins") or 24)
    mv = float(params.get("mv") or 0.025)
    fs = _filter_summary(setting)
    if fs:
        return (f"Thrust — +{_pct(mv)} move over {mins} min; {fs}; "
                f"any of the {len(COINS)} contest coins")
    return (f"Thrust — +{_pct(mv)} move over {mins} min on any of the 13 coins")


def format_plan_lines(setting: dict, tier_key: str, tier: dict,
                      balance: float, notional: float, risk_d: float,
                      entry: float | None = None) -> list[str]:
    stop = float(setting.get("stop") or 0.05)
    hold = int(setting.get("hold") or 720)
    if str(setting.get("entry_mode") or "") == "crash-bid":
        goal = setting.get("goal")
        target_txt = (f"+{_pct(float(goal))} sell limit"
                      if goal is not None else "sell target")
        return [
            f"FULL PLAN — ${tier_key} crash-bid · fixed ticket",
            f"Entry: {_entry_rule_text(setting)}",
            f"Size: {_usd(notional)} (tier slot cap {_usd(float(tier.get('slot_usd') or 0))})",
            f"1. {target_txt} — sell 100% of the position",
            "Stop: none (crash-bid has no stop)",
            f"Hold limit: {hold} min ({hold / 60:g} h) — sell 100% of what is left",
            "Costs: 0.40% round trip (twin charge)",
        ]
    steps = plan_steps(setting)
    lines = [
        f"FULL PLAN — ${tier_key} contest · risk {_pct(float(setting.get('risk_value') or 0.05))} per trade = {_usd(risk_d)}",
        f"Entry: {_entry_rule_text(setting)}",
        f"Size: {_usd(notional)} (tier slot cap {_usd(float(tier.get('slot_usd') or 0))})",
    ]
    for i, st in enumerate(steps, 1):
        amt = notional * st["frac_of_orig"]
        lines.append(f"{i}. {st['label']}: sell {st['desc']} = {_usd(amt)}")
    stop_px = f" ({sp.px(entry * (1.0 - stop))})" if entry else ""
    lines.append(f"Stop: -{_pct(stop)}{stop_px} — sell 100% of what is left")
    lines.append(f"Hold limit: {hold} min ({hold / 60:g} h) — sell 100% of what is left")
    goal = setting.get("goal")
    goal_txt = ("Goal: none" if goal is None else
                f"Goal: +{_pct(float(goal))} — sell 100% of what is left")
    gate_txt = str(setting.get("gate") or "none")
    rotate_txt = "No rotation" if setting.get("no_rotate") else "Rotation on"
    lines.append(f"{goal_txt} · Gate: {gate_txt} · {rotate_txt}")
    return lines


def format_buy_push(pair: str, entry: float, notional: float, risk_d: float,
                    balance: float, tier_key: str, tier: dict, setting: dict,
                    reasons: str, full_plan: bool, now: datetime | None = None,
                    phase: str | None = None) -> str:
    c = _coin_short(pair)
    phase_txt = phase or _phase_tag()
    goal = setting.get("goal")
    stop = float(setting.get("stop") or 0.05)
    hold = int(setting.get("hold") or 720)
    at = now or datetime.now(MST)
    out_by = at + timedelta(minutes=hold)
    goal_txt = ("none — sell half at +1%, then 3-step ladder +1%/+3%/+6%"
                if goal is None else f"+{_pct(float(goal))}")
    if str(setting.get("entry_mode") or "") == "crash-bid":
        stop_txt = "none"
        risk_txt = "fixed ticket"
    else:
        stop_txt = sp.px(entry * (1.0 - stop))
        risk_txt = (f"{_pct(float(setting.get('risk_value') or 0.05))} "
                    f"({_usd(risk_d)})")
    lines = [
        f"Buy {c} Now — {_usd(notional)}",
        f"Phase: {phase_txt}",
        f"in {sp.px(entry)} · stop {stop_txt} · goal {goal_txt}",
        f"get out by {out_by:%H:%M} MST ({hold} min) · risk {risk_txt}",
        f"why: {reasons}",
    ]
    if full_plan:
        lines.append("")
        lines.extend(format_plan_lines(setting, tier_key, tier, balance,
                                       notional, risk_d, entry=entry))
    return "\n".join(lines)


def format_sell_step_push(pair: str, entry: float, notional: float,
                          kind: str, step: dict | None,
                          remaining_before: float, last_px: float | None = None,
                          reason: str | None = None,
                          goal: float | None = None,
                          stop: float | None = None,
                          hold: int | None = None) -> str:
    """A hand-copyable sell push for one step, stop or hold expiry.

    GOAL HIT is not a sell any more (Dec 27): see format_stay_close_push.
    """
    c = _coin_short(pair)
    phase_txt = _phase_tag()
    rem_usd = notional * max(0.0, remaining_before)
    stop_frac = float(stop if stop is not None else 0.05)
    hold_min = int(hold if hold is not None else 720)
    _stop_px = (entry * (1.0 - stop_frac)) if entry else None
    _stop_txt = (f"{sp.px(_stop_px)} (entry +{_pct(-stop_frac)})"
                 if stop_frac < 0 else
                 f"{sp.px(_stop_px)} (-{_pct(stop_frac)})") if entry else ""
    if kind in ("stop", "time", "trend", "watch", "target"):
        if kind == "stop":
            if stop_frac < 0:
                word = f"STOP HIT (entry +{_pct(-stop_frac)})"
            else:
                word = f"STOP HIT (-{_pct(stop_frac)})"
        elif kind == "time":
            word = f"HOLD LIMIT {hold_min / 60:g}H ({hold_min} min)"
        elif kind == "watch":
            word = "DEATH-LINE WATCH TRIPPED"
        elif kind == "target":
            word = (f"TARGET HIT (+{_pct(float(goal))})"
                    if goal is not None else "TARGET HIT")
        else:
            word = "TREND BROKE"
        head = (f"GET OUT NOW — SELL {c}: {word}" if kind in ("trend", "watch")
                else f"SELL {c} NOW — {word}")
        lines = [head, f"Sell 100% of what is left = {_usd(rem_usd)}",
                 f"100% of your remaining position ({_usd(rem_usd)})"]
        if _stop_txt and (stop_frac > 0 or kind == "stop"):
            lines.append(f"Stop price {_stop_txt}")
        if last_px:
            lines.append(f"last {sp.px(last_px)}")
    else:
        st = step or {}
        pct_level = float(st.get("level") or 0.0)
        amt = notional * float(st.get("frac_of_orig") or 0.0)
        rem_after = max(0.0, remaining_before - float(st.get("frac_of_orig") or 0.0))
        head = f"SELL {c} NOW — {st.get('label') or 'SELL STEP'}"
        lines = [head, f"Phase: {phase_txt}",
                 f"Sell {st.get('desc') or ''} = {_usd(amt)}",
                 f"Target price {sp.px(entry * (1.0 + pct_level))} (+{_pct(pct_level)} from entry {sp.px(entry)})"
                 + (f" · last {sp.px(last_px)}" if last_px else "")
                 + f" · after this {_usd(notional * rem_after)} left"]
        if _stop_txt:
            lines.append(f"Stop price {_stop_txt}")
    if reason:
        lines.append(f"why: {reason}")
    return "\n".join(lines)


def format_stay_close_push(pair: str, pct: float, goal_pct: float,
                           last_px: float | None = None,
                           stop: float | None = None) -> str:
    """The racer's GOAL HIT (Stay Close) hold push — no sell order.

    pct and goal_pct are percent points. The hold exits on the scanner's
    own trend-turn rule (shared helper) or the stop.
    """
    c = _coin_short(pair)
    lines = [
        f"GOAL HIT (Stay Close) — {c} {float(pct):+.1f}% "
        f"(+{float(goal_pct):.1f}% goal reached)",
        "HOLD — the Scout holds and stays close. It keeps watching the "
        "bars; the trend sends \"Get Out Now\" when it turns. Stop stays live.",
        "why: goal reached — racer holds; the trend exit is the scanner's "
        "own rule",
    ]
    if last_px:
        lines.append(f"last {sp.px(last_px)}")
    if stop is not None:
        lines.append(f"stop -{_pct(float(stop))}")
    return "\n".join(lines)


def _spread_reason(pair: str, strength: float, setting: dict, notional: float,
                   spreads: dict, min_strength: float | None = None) -> str:
    params = setting.get("params") or {}
    spct = _spread_pct(spreads, pair)
    if str(setting.get("family") or "") == "hump":
        th = float(params.get("threshold") or 0.02)
        return (f"HUMP — +{_pct(strength)} from the swing low "
                f"(rule +{_pct(th)}) on any of the 13 coins · "
                f"spread {spct:.3f}% (about {_usd(notional * spct / 100.0)} on this size)")
    mins = int(params.get("mins") or 24)
    mv = float(params.get("mv") or 0.025)
    fs = _filter_summary(setting)
    if fs:
        return (f"THRUST — +{_pct(strength)} move over {mins} min "
                f"(rule +{_pct(mv)}) on any of the {len(COINS)} contest coins · "
                f"{fs} · spread {spct:.3f}% "
                f"(about {_usd(notional * spct / 100.0)} on this size)")
    return (f"THRUST — +{_pct(strength)} move over {mins} min "
            f"(rule +{_pct(mv)}) on any of the 13 coins · "
            f"spread {spct:.3f}% (about {_usd(notional * spct / 100.0)} on this size)")


# ── State / scanning ────────────────────────────────────────────────────
def _default_send(text: str, prio: str, attempt: str, **kw) -> bool:
    """The ONE phone push path: Scout Pro's _push_to_phone.

    The racer's own hand-followable text and plan are kept verbatim
    (keep_text=True); the call adds the Scout Pro rules (one push per trade,
    ledger, popup journal) to the same push that already carries the words.
    """
    import background_scanner as bs
    side = str(kw.get("signal_side") or "")
    res = bs._push_to_phone(
        text,
        title=kw.get("title") or "Scout Pro",
        signal_side=(side or None),
        keep_text=True,
        trade_key=kw.get("trade_key"),
        ledger_price=kw.get("ledger_price"),
        ledger_price_source=kw.get("ledger_price_source"),
        record_ledger=bool(kw.get("record_ledger", True)),
        journal_kind=kw.get("journal_kind") or (
            "STAY CLOSE" if side == "hold" else
            "BUY" if side == "buy" else "GET OUT"),
        pair_window=False,
        pair=kw.get("pair"),
    )
    if not isinstance(res, dict):
        return False
    if res.get("skipped"):
        if res.get("skipped") == "anti_whipsaw":
            return False  # held by the shared churn guard — retry later
        return True  # already claimed/sent through the shared push path
    return bool(res.get("ok") or res.get("confirmed")
                or res.get("delivery") in ("sent", "dry_run", "retry_queued"))


def _queue_push(state: dict, text: str, kind: str, prio: str,
                trade_key: str, mark_plan: bool = False, now: float | None = None,
                signal_side: str | None = None,
                ledger_price: float | None = None,
                ledger_price_source: str | None = None,
                record_ledger: bool = True,
                journal_kind: str | None = None,
                pair: str | None = None):
    ts = time.time() if now is None else float(now)
    item = {
        "id": f"{trade_key}-{kind}-{int(ts * 1000)}",
        "text": text,
        "title": "Scout Pro",
        "prio": prio,
        "kind": kind,
        "trade_key": trade_key,
        "attempts": 0,
        "next_ts": ts,
        "mark_plan": bool(mark_plan),
        "signal_side": signal_side,
        "ledger_price": ledger_price,
        "ledger_price_source": ledger_price_source,
        "record_ledger": bool(record_ledger),
        "journal_kind": journal_kind,
        "pair": pair,
    }
    state.setdefault("push_queue", []).append(item)


def flush_pushes(state: dict, send_fn=None, now: float | None = None) -> int:
    """Send due pushes. Returns number accepted. Never uses real phone in tests."""
    ts = time.time() if now is None else float(now)
    fn = send_fn or _default_send
    sent = 0
    if send_fn is None:
        # The shared push path keeps its own retry queue (no topic / failed
        # send); drain it here too so the racer process delivers those.
        try:
            import background_scanner as _bs_retry
            _bs_retry._process_push_retries()
        except Exception as exc:
            logger.debug("racer live push retry drain skipped: %s", exc)
    q = list(state.get("push_queue") or [])
    keep = []
    for item in q:
        key = str(item.get("trade_key") or "")
        if key and _push_already_sent(key, ts):
            if item.get("mark_plan"):
                state["plan_announced"] = True
            logger.info("racer live push already in push_sent — skipped: %s", key)
            continue
        if ts < float(item.get("next_ts") or 0.0):
            keep.append(item)
            continue
        attempts = int(item.get("attempts") or 0)
        if attempts >= 2:
            continue
        attempt_label = "try 1" if attempts == 0 else "try 2"
        ok = False
        try:
            ok = bool(fn(item["text"], item["prio"], attempt_label,
                         title=item.get("title") or "Scout Pro",
                         kind=item.get("kind") or "other",
                         trade_key=item.get("trade_key"),
                         signal_side=item.get("signal_side"),
                         ledger_price=item.get("ledger_price"),
                         ledger_price_source=item.get("ledger_price_source"),
                         record_ledger=item.get("record_ledger", True),
                         journal_kind=item.get("journal_kind"),
                         pair=item.get("pair")))
        except Exception as exc:
            logger.warning("racer live push error (%s): %s", item.get("trade_key"), exc)
        if ok:
            sent += 1
            if item.get("mark_plan"):
                state["plan_announced"] = True
            if key and fn is not _default_send:
                # _default_send goes through _push_to_phone's claim, which
                # already wrote push_sent under the cross-process lock.
                try:
                    _mark_push_sent(key, ts)
                except Exception as exc:
                    logger.warning("racer live push_sent write failed (%s): %s", key, exc)
        else:
            attempts += 1
            if attempts < 2:
                item["attempts"] = attempts
                item["next_ts"] = ts + PUSH_RETRY_S
                keep.append(item)
            else:
                logger.warning("racer live push FAILED twice: %s %s",
                               item.get("kind"), item.get("trade_key"))
    state["push_queue"] = keep
    return sent


def _ensure_state(state: dict, con: sqlite3.Connection, cutoff: int,
                  rule_hash: str, now: float) -> dict:
    kept_open: list = []
    if (isinstance(state, dict) and state.get("open")
            and state.get("rule_hash")
            and state.get("rule_hash") != rule_hash):
        # A rule change applies to new pushes only: open positions keep their
        # own exit levels (each position stores its entry-time setting) and
        # are carried into the new rule's state unchanged.
        kept_open = list(state.get("open") or [])
        logger.warning(
            "racer live RULE CHANGE — open position(s) %s keep their own "
            "goal, stop and hold; new entries use the new rule (hash %s -> %s)",
            ", ".join(sorted({str(p.get("pair") or "?")
                               for p in kept_open})),
            str(state.get("rule_hash"))[:12], str(rule_hash)[:12])
    fresh = (not state or int(state.get("version") or 0) != STATE_VERSION
             or state.get("rule_hash") != rule_hash)
    if fresh:
        old_q = state.get("push_queue") if isinstance(state, dict) else []
        old_cursor = dict((state or {}).get("coin_cursor") or {}) \
            if isinstance(state, dict) else {}
        if not old_cursor:
            old_cursor = dict(_load_cursor().get("coin_cursor") or {})
        old_last: dict[str, int] = {}
        if isinstance(state, dict) and isinstance(state.get("coin_last_entry"), dict):
            for k, v in state["coin_last_entry"].items():
                try:
                    old_last[str(k)] = int(v)
                except (TypeError, ValueError):
                    continue
        state = {
            "version": STATE_VERSION,
            "rule_hash": rule_hash,
            "started_at": _now_iso(now),
            "plan_announced": False,
            "coin_cursor": {},
            "coin_last_entry": old_last,
            "pending_signals": [],
            "open": kept_open,
            "push_queue": old_q if isinstance(old_q, list) else [],
            "missed_signals": [],
        }
        for pair in COINS:
            prev = int(old_cursor.get(pair) or 0)
            if prev > 0:
                state["coin_cursor"][pair] = prev
            else:
                latest = _latest_closed_ts(con, pair, cutoff)
                state["coin_cursor"][pair] = max(
                    0, latest - CATCHUP_MAX_MIN * 60)
    state.setdefault("coin_cursor", {})
    state.setdefault("coin_last_entry", {})
    state.setdefault("pending_signals", [])
    state.setdefault("open", [])
    state.setdefault("push_queue", [])
    state.setdefault("missed_signals", [])
    for pos in state.get("open") or []:
        _p = _pair_db(pos.get("pair"))
        if _p:
            try:
                _ets = int(pos.get("entry_ts") or 0)
            except (TypeError, ValueError):
                _ets = 0
            if _ets > int(state["coin_last_entry"].get(_p) or 0):
                state["coin_last_entry"][_p] = _ets
    for pair in COINS:
        if pair not in state["coin_cursor"]:
            latest = _latest_closed_ts(con, pair, cutoff)
            state["coin_cursor"][pair] = max(
                0, latest - CATCHUP_MAX_MIN * 60)
    return state


def _weighted_exit_px(pos: dict) -> float:
    """Weighted-average exit price of the legs recorded so far."""
    legs = pos.get("exit_legs") or []
    total = sum(float(x.get("frac") or 0.0) for x in legs)
    if total <= 0:
        return float(pos.get("last_px") or pos.get("entry_price") or 0.0)
    return sum(float(x.get("price") or 0.0) * float(x.get("frac") or 0.0)
               for x in legs) / total


def _queue_sell_step(state: dict, pos: dict, st: dict, remaining_before: float,
                     last_px: float, now: float, closing: bool = False):
    pair = pos["pair"]
    reason = f"{st.get('label')} — rule sell step at +{_pct(st.get('level') or 0)}"
    text = format_sell_step_push(
        pair, float(pos["entry_price"]), float(pos["notional"]),
        "step", st, remaining_before, last_px=last_px, reason=reason)
    key = f"BUY:{_coin_short(pair)}-{int(pos['entry_ts'])}|sell-{st['key']}"
    lvl_px = float(pos["entry_price"]) * (1.0 + float(st.get("level") or 0.0))
    _queue_push(state, text, "exit", "urgent", key, now=now,
                signal_side="exit",
                ledger_price=(_weighted_exit_px(pos) if closing else lvl_px),
                ledger_price_source="racer_live_push_price",
                record_ledger=bool(closing), journal_kind="GET OUT")


def _queue_sell_close(state: dict, pos: dict, why: str, last_px: float,
                      now: float, kind: str, goal: float | None = None,
                      setting: dict | None = None,
                      stop_override: float | None = None,
                      reason: str | None = None):
    pair = pos["pair"]
    rem = float(pos.get("remaining_frac") or 0.0)
    stop_frac = float(stop_override if stop_override is not None
                      else ((setting or {}).get("stop") or 0.05))
    hold_min = int((setting or {}).get("hold") or 720)
    if kind == "stop":
        if stop_frac < 0:
            why_txt = f"the entry +{_pct(-stop_frac)} stall stop was hit"
        else:
            why_txt = f"the -{_pct(stop_frac)} stop was hit"
    elif kind == "trend":
        why_txt = reason or ("the trend turned — the scanner's trend exit")
    elif kind == "watch":
        why_txt = reason or ("the death-line watch tripped — flattening open exposure once")
    elif kind == "target":
        why_txt = reason or (f"the +{_pct(float(goal or 0.0))} sell limit was hit")
    else:
        why_txt = f"the {hold_min} min hold limit was reached"
    text = format_sell_step_push(
        pair, float(pos["entry_price"]), float(pos["notional"]),
        kind, None, rem, last_px=last_px, reason=why_txt, goal=goal,
        stop=stop_frac, hold=hold_min)
    key = f"BUY:{_coin_short(pair)}-{int(pos['entry_ts'])}|{kind}"
    _queue_push(state, text, f"exit-{kind}", "urgent", key, now=now,
                signal_side="exit", ledger_price=_weighted_exit_px(pos),
                ledger_price_source="racer_live_push_price",
                record_ledger=True, journal_kind="GET OUT")


def _queue_stay_close_push(state: dict, pos: dict, pct: float, goal_pct: float,
                           last_px: float, now: float,
                           setting: dict | None = None):
    """Queue ONE GOAL HIT (Stay Close) hold push: no exit leg, no ledger
    close, no sell. The old goal sell close is removed."""
    pair = pos["pair"]
    text = format_stay_close_push(
        pair, pct, goal_pct, last_px=last_px,
        stop=float((setting or {}).get("stop") or 0.05))
    key = f"BUY:{_coin_short(pair)}-{int(pos['entry_ts'])}|goal-stay-close"
    _queue_push(state, text, "goal-stay-close", "high", key, now=now,
                signal_side="hold", record_ledger=False,
                journal_kind="STAY CLOSE", pair=pair)


def _record_exit_leg(pos: dict, frac: float, price: float, kind: str,
                     now: float) -> None:
    if frac <= 0:
        return
    pos.setdefault("exit_legs", []).append({
        "frac": float(frac), "price": float(price),
        "kind": str(kind), "ts": _now_iso(now),
    })


def _record_contest_entry(pos: dict, setting: dict) -> None:
    import contest_account as ca
    key = str(pos.get("trade_id") or "")
    if not key:
        raise ValueError("racer position has no trade_id")
    goal = setting.get("goal")
    rec = ca.record_racer_entry(
        key=key, pair=pos["pair"], entry=float(pos["entry_price"]),
        size=float(pos["notional"]), entry_time=pos.get("opened_at") or _now_iso(),
        goal_pct=(round(float(goal) * 100.0, 4) if goal is not None else None),
        setting=setting,
        push_ts=pos.get("buy_push_ts") or pos.get("opened_at") or _now_iso(),
        phase=str(pos.get("phase") or setting.get("phase") or _phase_tag()),
        regime=str(pos.get("regime") or setting.get("regime") or ""),
        note="racer_live entry recorded at open; fill unknown — price from entry push",
    )
    pos["contest_entry_recorded"] = True
    logger.info("racer live contest ledger ENTRY %s entry %.6f size $%.2f",
                key, float(rec["entry"]), float(rec["size"]))


def _record_contest_close(pos: dict, setting: dict, now: float,
                          closed_by: str) -> None:
    if pos.get("contest_closed"):
        return
    import contest_account as ca
    legs = pos.get("exit_legs") or []
    total_frac = sum(float(x.get("frac") or 0.0) for x in legs)
    if total_frac <= 0:
        raise ValueError("racer close has no exit legs")
    exit_px = sum(float(x.get("price") or 0.0) * float(x.get("frac") or 0.0)
                  for x in legs) / total_frac
    sold_at = datetime.fromtimestamp(now, MST).isoformat()
    goal = setting.get("goal")
    goal_pct = round(float(goal) * 100.0, 4) if goal is not None else None
    held_min = max(0.0, (now - float(pos.get("entry_ts") or now)) / 60.0)
    note = ("racer_live exit recorded; real fills unknown — entry and exit "
            "prices are racer push prices")
    if abs(total_frac - 1.0) > 1e-6:
        note += f" (exit legs sum {total_frac:.6f})"
    _exit_kw = {}
    if str(pos.get("entry_mode") or "") == "crash-bid":
        _exit_kw["fee_rt_pct"] = float(pos.get("fee_rt_pct") or 0.40)
        _exit_kw["entry_source"] = "racer_live_crash_bid_limit"
    res = ca.record_racer_exit(
        key=str(pos.get("trade_id") or ""), pair=pos["pair"],
        entry=float(pos["entry_price"]), exit=float(exit_px),
        size=float(pos["notional"]), sold_at=sold_at,
        goal_pct=goal_pct, held_min=str(round(held_min)),
        closed_by=f"racer_{closed_by}",
        exit_reason=f"racer_live {closed_by} sell pushed; fill from push price",
        push_ts=sold_at, push_price=float(exit_px),
        entry_source="racer_live_push_price",
        phase=str(pos.get("phase") or setting.get("phase") or _phase_tag()),
        regime=str(pos.get("regime") or setting.get("regime") or ""),
        note=note,
        dedupe_key=f"{pos['pair']}|{sold_at}|racer_{closed_by}",
        **_exit_kw,
    )
    pos["contest_closed"] = True
    pos["contest_close_balance"] = res.get("balance")
    # LIVE LEARNING FEED (Dec 31): every racer close feeds the SAME learners
    # a scanner close feeds — survival guard, Overwatch refresh + mistake
    # memory, SAL after-close audit — and the per-trade knob log.
    try:
        import live_learners as _ll
        _ll.after_close(
            trade_id=str(pos.get("trade_id") or ""),
            pair=pos["pair"],
            net=(res.get("row") or {}).get("pnl_net"),
            balance=res.get("balance"),
            applied=bool(res.get("applied")),
            row=dict(res.get("row") or {}),
            watch={"pair": pos["pair"],
                   "entry": pos.get("entry_price"),
                   "high": pos.get("high_px"),
                   "goal_pct": goal_pct},
            source="racer_live",
        )
    except Exception as _ll_exc:
        logger.debug("racer live learner feed failed: %s", _ll_exc)
    try:
        _rules6.record_exit(
            path="racer", pair=pos["pair"], closed_by=closed_by,
            reason=f"racer_live {closed_by}",
            trade_id=str(pos.get("trade_id") or ""),
            pnl_net=(res.get("row") or {}).get("pnl_net"),
            exit_px=float(exit_px), now=now)
    except Exception as _r6_rx_e:
        logger.debug("racer live rules6 record_exit failed: %s", _r6_rx_e)
    # MIRROR LIVE CLOSE INTO THE CANONICAL LIVE TRADE LEDGER so every
    # downstream consumer reads the same live fills.
    try:
        import live_trade_feed as _ltf
        _mirrored, _mrow = _ltf.append_close(
            res.get("row") or {}, pos=pos,
            trade_id=str(pos.get("trade_id") or ""), source="racer_live")
        logger.info("racer live CANONICAL FEED close %s mirrored=%s",
                    pos.get("trade_id"), _mirrored)
    except Exception as _ltf_exc:
        logger.error("racer live CANONICAL FEED MIRROR ALERT %s: %s",
                     pos.get("trade_id"), _ltf_exc)
        try:
            import wire_health as _wh_feed
            _wh_feed.raise_alert("live_trades.jsonl",
                                 f"racer close mirror failed: {_ltf_exc}",
                                 gate="discipline_feed")
        except Exception:
            pass
    logger.info("racer live contest ledger EXIT %s exit %.6f net %s balance %s applied=%s",
                pos.get("trade_id"), exit_px,
                (res.get("row") or {}).get("pnl_net"), res.get("balance"),
                res.get("applied"))


def _queue_buy_push(state: dict, pos: dict, setting: dict, now: float,
                    net_usd: float, figure: float) -> None:
    """Stage the BUY push once the paper PnL reaches the tier figure."""
    pair = pos["pair"]
    full_plan = not bool(state.get("plan_announced"))
    reasons = str(pos.get("buy_reason") or "RACER paper entry")
    reasons = (f"{reasons} · paper net {_usd(net_usd)} "
               f"at tier push figure {_usd(figure)}")
    tier = {"slot_usd": float(pos.get("slot_usd") or pos.get("notional") or 0.0)}
    text = format_buy_push(
        pair, float(pos["entry_price"]), float(pos["notional"]),
        float(pos.get("risk_usd") or 0.0),
        float(pos.get("balance_at_entry") or 0.0),
        str(pos.get("tier_key") or "1k"), tier, setting, reasons,
        full_plan=full_plan,
        now=datetime.fromtimestamp(now, MST),
        phase=str(pos.get("phase") or _phase_tag()))
    _queue_push(state, text, "entry", "high", str(pos["trade_id"]),
                mark_plan=full_plan, now=now,
                signal_side="buy", ledger_price=float(pos["entry_price"]),
                ledger_price_source="racer_live_push_price",
                record_ledger=True, journal_kind="BUY")
    pos["buy_push_queued"] = True
    pos["buy_push_ts"] = _now_iso(now)
    pos["buy_push_net_usd"] = float(net_usd)
    logger.info("racer live BUY push staged %s paper net %s >= tier figure %s",
                pos.get("trade_id"), _usd(net_usd), _usd(figure))


DATA_GAP_KEEP = 200
DATA_GAP_LOG_EVERY_S = 300.0


def _pair_db(pair: str | None) -> str:
    p = str(pair or "").strip().upper().replace("/", "")
    return _DB_ALIASES.get(p, p)


def _note_data_gap(state: dict, pos: dict, ts_bar: int, now: float,
                   reason: str) -> None:
    """Record and log a missing bar for a held coin; the trade stays open."""
    pair = _pair_db(pos.get("pair"))
    if not pair:
        return
    ts_val = int(ts_bar or 0)
    last_bar = int(pos.get("last_bar_ts") or 0)
    gaps = state.setdefault("data_gaps", [])
    if not any(g.get("pair") == pair and int(g.get("ts") or 0) == ts_val
               for g in gaps[-DATA_GAP_KEEP:]):
        gaps.append({
            "pair": pair, "trade_id": pos.get("trade_id"), "ts": ts_val,
            "last_bar_ts": last_bar, "reason": str(reason),
            "logged_at": _now_iso(now),
        })
        if len(gaps) > DATA_GAP_KEEP:
            del gaps[:-DATA_GAP_KEEP]
    last_log = state.setdefault("data_gap_last_log", {})
    try:
        prev = float((last_log.get(pair) or {}).get("now") or 0.0)
    except (TypeError, ValueError):
        prev = 0.0
    if pair not in last_log or float(now) - prev >= DATA_GAP_LOG_EVERY_S:
        logger.warning(
            "racer live DATA GAP %s held trade %s — no bar at %s (%s; "
            "last bar %s) — staying open and retrying",
            pair, pos.get("trade_id") or "?", _utc(ts_val),
            reason, _utc(last_bar))
        last_log[pair] = {"ts": ts_val, "now": float(now)}


_TREND_EXCHANGE = {"ex": None}


def _trend_exchange():
    """Public Kraken OHLCV exchange — the scanner's own OHLCV source."""
    if _TREND_EXCHANGE["ex"] is None:
        import ccxt
        _TREND_EXCHANGE["ex"] = ccxt.kraken({"enableRateLimit": True,
                                             "timeout": 15000})
    return _TREND_EXCHANGE["ex"]


def _stay_close_trend_exit(pos: dict, live: float, trend_exchange=None, diag=None):
    """THE scanner's trend-turn exit, called for a stay-close racer trade.

    Same helper the scanner's contest_light calls
    (background_scanner.trend_turn_exit): same 1h bars (limit 200) from
    the exchange, same last-candle live seed, same TradingConfig defaults,
    same CONTEST_SELL_BAR rule. No copied rule here.
    """
    pair = _pair_exchange(pos.get("pair"))
    try:
        import background_scanner as bs
    except Exception as exc:
        logger.warning("racer live trend exit helper unavailable for %s: %s",
                       pair, exc)
        if isinstance(diag, dict):
            diag.update(ok=False, error=f"helper unavailable: {exc}")
        return None
    ex = trend_exchange if trend_exchange is not None else _trend_exchange()
    if ex is None:
        if isinstance(diag, dict):
            diag.update(ok=False, error="no trend exchange")
        return None
    return bs.trend_turn_exit(ex, pair, live, cfg=None, diag=diag)


def _death_watch_context(state: dict, bars_by_pair: dict, account: dict):
    """Whole other book back to the context for the death-line WATCH."""
    import background_scanner as _bs
    try:
        raw = _bs._load_contest_watch() or {}
    except Exception:
        raw = {}
    pending = getattr(_bs, "_PENDING_BUY_POPUPS", {})
    watch = {}
    for p, r in list(raw.items()):
        if not isinstance(r, dict):
            continue
        if p in pending or r.get("pick_pending"):
            continue
        watch[p] = r
    for pos in state.get("open") or []:
        p = pos.get("pair")
        if p and p not in watch and p not in pending:
            watch[p] = {
                "entry": float(pos.get("entry_price") or 0.0),
                "size": float(pos.get("notional") or 0.0),
                "added": pos.get("opened_at"),
            }
    marks = {}
    for p, r in watch.items():
        try:
            px = float(r.get("last_px") or 0.0)
        except (TypeError, ValueError):
            px = 0.0
        for key in (p, _pair_db(p), str(p).replace("/", "")):
            bar = bars_by_pair.get(key)
            if bar is not None and len(bar) >= 5:
                try:
                    px = float(bar[4])
                except (TypeError, ValueError):
                    pass
                break
        if px <= 0:
            for pos in state.get("open") or []:
                if pos.get("pair") == p:
                    px = float(pos.get("last_px") or pos.get("entry_price") or 0.0)
                    break
        if px > 0:
            marks[p] = px
    return watch, marks


def _advance_open(state: dict, setting: dict, bars_by_pair: dict, ts: int,
                  now: float, push_figure: float | None = None,
                  trend_exchange=None, allow_trend: bool = True,
                  account: dict | None = None,
                  con: sqlite3.Connection | None = None):
    """Check one minute's bar for every open position; queue sell pushes.

    Safer order: a stop closes the remainder first; then the hold limit;
    only when no full exit is hit do profit steps fire.
    GOAL HIT = STAY CLOSE (Dec 27): reaching the goal sells nothing and
    closes nothing. The position is marked stay_close, ONE hold push is
    queued, and the trade stays open. The old goal sell close is removed.
    A stay_close position skips the profit ladder and the hold clock; it
    exits on the stop (checked first, stays live) or on the scanner's own
    trend-turn rule via the shared helper (same bars, same settings, same
    push wording GET OUT NOW). remaining_frac is updated before every
    close push so the dollar amount is never the original size.
    """
    keep_open = []
    _watch_trip = None
    if account is not None and allow_trend and (state.get("open") or []):
        try:
            import live_death_guard as _ldg
            _w, _m = _death_watch_context(state, bars_by_pair, account)
            _wv = _ldg.assess(account, _w, _m)
            if _wv.get("watch_tripped"):
                _watch_trip = _wv
                logger.warning(
                    "racer live DEATH-LINE WATCH TRIPPED: equity $%.2f <= watch "
                    "$%.2f (real death line $%.2f) — flattening open exposure "
                    "once, then hard buy veto stays on",
                    float(_wv.get("equity") or 0.0),
                    float(_wv.get("watch_threshold") or 0.0),
                    float(_wv.get("real_death_line") or 0.0))
        except Exception as _wv_exc:
            logger.warning("racer live death-line watch check failed: %s",
                           _wv_exc)
    for pos in state.get("open") or []:
        # Each open push keeps the goal, stop and hold it was opened with.
        pset = _pos_setting(pos, setting)
        stop = float(pset.get("stop") or 0.05)
        hold_min = int(pset.get("hold") or 720)
        goal = pset.get("goal")
        goal = None if goal is None else float(goal)
        pair = pos.get("pair")
        db_pair = _pair_db(pair)
        last_bar = int(pos.get("last_bar_ts") or 0)
        if int(ts) <= last_bar:
            # This timestamp was already checked for the held trade; another
            # coin's catch-up bar must not look like a held-coin gap.
            keep_open.append(pos)
            continue
        bar = bars_by_pair.get(pair)
        if bar is None:
            bar = bars_by_pair.get(db_pair)
        if bar is None and con is not None:
            bar = _bar_at(con, db_pair, int(ts))
        if bar is None:
            latest = 0
            if con is not None:
                latest = _latest_closed_ts(con, db_pair, int(ts))
            if latest and int(ts) - int(latest) < 120:
                # A held coin in the collector's slow lane can be one closed
                # minute behind; wait for the next scan instead of a gap.
                keep_open.append(pos)
                continue
            _note_data_gap(state, pos, ts, now, "no bar at scan timestamp")
            keep_open.append(pos)
            continue
        ts_bar, op, hi, lo, cl, _vol = [float(x) if i else int(x) for i, x in enumerate(bar)]
        if ts_bar <= int(pos.get("entry_ts") or 0):
            keep_open.append(pos)
            continue
        entry = float(pos["entry_price"])
        if "buy_push_queued" not in pos:
            pos["buy_push_queued"] = True  # legacy positions pushed at entry
        if not pos.get("buy_push_queued"):
            fig = float(push_figure if push_figure is not None else 0.10)
            net_hi = _net_pnl_at(entry, max(float(hi), entry),
                                 float(pos.get("notional") or 0.0), pair)
            if net_hi >= fig:
                _queue_buy_push(state, pos, pset, now, net_hi, fig)
        if (str(pos.get("entry_mode") or "") == "crash-bid"
                or str(pos.get("_source") or "") == "crash_bid"):
            _cbp = pos.get("crash_bid") or {}
            _cb_tgt = float(_cbp.get("target_pct",
                                     float(pset.get("goal") or 0.02) * 100.0))
            _cb_hold = int(_cbp.get("hold_min", pset.get("hold") or 240))
            _cb_stop = float(_cbp.get("stop_pct") or 0.0)
            _cb_rem = float(pos.get("remaining_frac")
                            if pos.get("remaining_frac") is not None else 1.0)
            _cb_rem = max(0.0, min(1.0, _cb_rem))
            pos["high_px"] = max(float(pos.get("high_px") or entry), float(hi))
            _cb_closed = False
            _cb_kind = None
            _cb_ex = _cbm.crash_bid_exit(
                entry, int(pos["entry_ts"]) // 60, int(ts_bar) // 60,
                op, hi, lo, cl, _cb_tgt, _cb_hold, _cb_stop)
            if _cb_rem > 1e-9 and _cb_ex is not None:
                _cb_kind, _cb_px = _cb_ex
                pos["remaining_frac"] = _cb_rem
                _record_exit_leg(pos, _cb_rem, float(_cb_px), _cb_kind, now)
                _queue_sell_close(state, pos, _cb_kind, float(_cb_px), now,
                                  _cb_kind, goal=_cb_tgt / 100.0,
                                  setting=pset, stop_override=0.0)
                _cb_rem = 0.0
                _cb_closed = True
            elif _cb_rem > 1e-9 and _watch_trip is not None:
                pos["remaining_frac"] = _cb_rem
                _w_why = (f"death-line watch tripped: equity "
                          f"${float(_watch_trip.get('equity') or 0.0):,.2f} <= "
                          f"watch ${float(_watch_trip.get('watch_threshold') or 0.0):,.2f}")
                _record_exit_leg(pos, _cb_rem, cl, "watch", now)
                _queue_sell_close(state, pos, "watch", cl, now, "watch",
                                  setting=pset, reason=_w_why,
                                  stop_override=0.0)
                _cb_rem = 0.0
                _cb_closed = True
                _cb_kind = "watch"
            if _cb_closed:
                pos["remaining_frac"] = 0.0
                pos["closed_at"] = _now_iso(now)
                pos["close_kind"] = _cb_kind
                try:
                    _record_contest_close(pos, pset, now, _cb_kind or "close")
                except Exception as exc:
                    logger.error("racer live CONTEST LEDGER EXIT WRITE FAILED %s: %s",
                                 pair, exc)
                    raise
                finally:
                    try:
                        import background_scanner as _bs_watch
                        _bs_watch.racer_watch_close(pair, pos.get("trade_id"))
                    except Exception as exc:
                        logger.warning("racer live watch close failed for %s: %s",
                                       pair, exc)
            else:
                pos["remaining_frac"] = _cb_rem
                keep_open.append(pos)
            pos["last_bar_ts"] = ts_bar
            pos["last_px"] = cl
            continue
        done = set(pos.get("steps_done") or [])
        steps = pos.get("plan") or plan_steps(pset)
        rem = float(pos.get("remaining_frac") if pos.get("remaining_frac") is not None else 1.0)
        rem = max(0.0, min(1.0, rem))
        stop_px = float(pos.get("stop_px") or (entry * (1.0 - stop)))
        # ── RULE 3 (Dec 29): once the trade trades +2.5%, move the stop to
        # entry + 0.34%.  The new stop applies from the NEXT bar; the current
        # bar still checks the old stop first (stops stay instant, no same-bar
        # high-then-low lookahead).
        _be_new_stop = None
        if rem > 1e-9:
            try:
                _hi_max = max(float(pos.get("high_px") or 0.0), float(hi))
                pos["high_px"] = _hi_max
                _be_res = _rules6.breakeven_stop_update(
                    entry, _hi_max, stop_px, path="racer", pair=pair,
                    trade_id=pos.get("trade_id"), now=now)
                if _be_res.get("moved"):
                    _be_new_stop = float(_be_res["stop_px"])
            except Exception as _be_exc:
                logger.debug("racer live rules6 break-even stop failed for %s: %s",
                             pair, _be_exc)
        # ITEM 4: stayed-too-long -> one-step stall tighten (dial OFF by default)
        if (_plate_dial_on("stalled_exit_wired") and rem > 1e-9
                and not pos.get("stall_tightened")):
            age_min = (float(ts_bar) - float(pos.get("entry_ts") or ts_bar)) / 60.0
            fav = max(0.0, (float(hi) - entry) / entry) if entry > 0 else 0.0
            max_fav = max(fav, float(pos.get("max_fav_move") or 0.0))
            pos["max_fav_move"] = max_fav
            if age_min >= STALL_AGE_MIN and max_fav < STALL_MIN_FAVORABLE:
                new_stop = round(entry * (1.0 + 2.0 * ROUND_TRIP_COST_PCT / 100.0), 8)
                if new_stop > stop_px and float(cl) > new_stop:
                    pos["stop_px"] = new_stop
                    pos["stall_tightened"] = True
                    pos["stall_at"] = _now_iso(now)
                    stop_px = new_stop
                    logger.info(
                        "racer live STALL TIGHTEN %s age %.0fm max fav %.2f%% — "
                        "stop moved to entry + 2x cost %.6f",
                        pair, age_min, max_fav * 100.0, new_stop)
        goal_px = entry * (1.0 + goal) if goal is not None else None
        held_min = max(0.0, (float(ts_bar) - float(pos.get("entry_ts") or ts_bar)) / 60.0)
        logger.info(
            "racer live HELD BAR %s %s bar %s close %s stop %s goal %s held %.0fm",
            db_pair, pos.get("trade_id") or "?", _utc(int(ts_bar)),
            sp.px(cl), sp.px(stop_px),
            sp.px(goal_px) if goal_px is not None else "none", held_min)
        time_hit = ts_bar >= int(pos["entry_ts"]) + hold_min * 60
        closed = False
        close_kind = None
        if rem > 1e-9 and lo <= stop_px:
            pos["remaining_frac"] = rem
            if pos.get("stop_px") and entry and stop_px > entry:
                # moved stop above entry: negative means "entry + pct" wording
                eff_stop = -(stop_px / entry - 1.0)
            else:
                eff_stop = (stop_px / entry - 1.0) if pos.get("stop_px") else stop
            _record_exit_leg(pos, rem, stop_px, "stop", now)
            _queue_sell_close(state, pos, "stop", cl, now, "stop",
                              setting=pset, stop_override=eff_stop)
            rem = 0.0
            closed = True
            close_kind = "stop"
        elif rem > 1e-9 and _watch_trip is not None:
            # DEATH-LINE WATCH TRIPPED: flatten open exposure once. Entry
            # veto blocks new buys; this can never loop buy -> instant sell.
            pos["remaining_frac"] = rem
            _w_why = (f"death-line watch tripped: equity "
                      f"${float(_watch_trip.get('equity') or 0.0):,.2f} <= "
                      f"watch ${float(_watch_trip.get('watch_threshold') or 0.0):,.2f} "
                      f"(real death line "
                      f"${float(_watch_trip.get('real_death_line') or 0.0):,.2f}) "
                      f"— flattening open exposure once")
            _record_exit_leg(pos, rem, cl, "watch", now)
            _queue_sell_close(state, pos, "watch", cl, now, "watch",
                              setting=pset, reason=_w_why)
            rem = 0.0
            closed = True
            close_kind = "watch"
        elif (rem > 1e-9 and not pos.get("stay_close")
              and goal is not None and hi >= goal_px):
            # GOAL HIT = STAY CLOSE. No sell, no exit leg, no close row:
            # mark the position and its existing watch row, queue ONE hold
            # push. PnL and the contest book stay open until the real exit.
            if not pos.get("stay_close"):
                pos["stay_close"] = True
                pos["stay_close_ts"] = _now_iso(now)
                pos["stay_close_px"] = float(hi)
                _pct_now = (((float(hi) / entry) - 1.0) * 100.0
                            if entry > 0 else 0.0)
                pos["stay_close_pct"] = round(_pct_now, 2)
                pos["stay_close_goal_pct"] = round(goal * 100.0, 4)
                logger.info("racer live GOAL HIT (Stay Close) %s %+.1f%% vs "
                            "+%.1f%% goal — holding, no sell", pair,
                            _pct_now, goal * 100.0)
                _queue_stay_close_push(state, pos, _pct_now, goal * 100.0,
                                       cl, now, setting=pset)
                try:
                    import background_scanner as _bs_sc
                    _bs_sc.racer_watch_stay_close(
                        pair, pos.get("trade_id"), _pct_now, goal * 100.0)
                except Exception as exc:
                    logger.warning("racer live stay-close watch mark failed "
                                   "for %s: %s", pair, exc)
            # STAY CLOSE: the ladder and the hold clock do not sell it; the
            # stop above and the shared trend-turn exit below are the exits.
        elif rem > 1e-9 and pos.get("stay_close"):
            # Catch-up replay of past bars does not ask the exchange now:
            # the live bar (allow_trend=True) makes the one trend read.
            # TWO-CHECK TREND EXIT (Dec 28): TREND BROKE needs 2 consecutive
            # confirming passes (about one minute apart); the first pass is
            # stored on the position in racer_live_state.json. A pass that
            # shows the trend no longer broken clears the count. Hard stop
            # above stays instant and never passes through this confirmation.
            import background_scanner as _bs_tc
            _tt_diag = {}
            _tt = (_stay_close_trend_exit(pos, cl, trend_exchange, diag=_tt_diag)
                   if allow_trend else None)
            if not allow_trend:
                pass  # catch-up bar: not a live confirming pass; keep count
            elif isinstance(_tt_diag, dict) and _tt_diag and not _tt_diag.get("ok"):
                logger.info("racer live TREND CONFIRM %s trend read unavailable "
                            "(%s) — count kept", pair, _tt_diag.get("error"))
            elif _tt:
                _tc_passes = int(_bs_tc._churn_setting(
                    None, "trend_exit_confirm_passes",
                    _bs_tc.TREND_EXIT_CONFIRM_PASSES))
                _tc_changed, _tc_ready = _bs_tc._trend_confirm_update(
                    pos, True, now, reason=str(_tt.get("reason") or ""),
                    trade_id=str(pos.get("trade_id") or ""))
                if _tc_changed:
                    logger.info(
                        "racer live TREND CONFIRM %s %d/%d: %s",
                        _coin_short(pair),
                        int(pos.get("trend_confirm_count") or 0),
                        _tc_passes, _tt.get("reason"))
                if _tc_ready:
                    _aw_rem = _bs_tc._anti_whipsaw_remaining(pair, pos, now)
                    if _aw_rem > 0:
                        _aw_win = _bs_tc._churn_setting(
                            None, "anti_whipsaw_after_buy_s",
                            _bs_tc.ANTI_WHIPSAW_AFTER_BUY_S)
                        logger.info(
                            "racer live ANTI-WHIPSAW HOLD %s — trend exit "
                            "confirmed but the confirmed BUY push was %.0fs "
                            "ago; holds %.0fs more", pair,
                            max(0.0, _aw_win - _aw_rem), _aw_rem)
                    else:
                        _gain_pct = (((float(cl) / entry) - 1.0) * 100.0
                                     if entry else 0.0)
                        _rt_cost = _exit_floor_rt_pct(pos)
                        if _guards.small_profit_exit_blocked(
                                _gain_pct, _rt_cost, exit_kind="trend",
                                reason=_tt.get("reason")):
                            _note_small_profit_block(
                                state, pos, "trend", _gain_pct, _rt_cost,
                                now, cl)
                        else:
                            pos["remaining_frac"] = rem
                            _record_exit_leg(pos, rem, cl, "trend", now)
                            _queue_sell_close(state, pos, "trend", cl, now, "trend",
                                              setting=pset,
                                              reason=_tt.get("reason"))
                            rem = 0.0
                            closed = True
                            close_kind = "trend"
                else:
                    logger.info("racer live TREND CONFIRM %s — exit waits for "
                                "the next confirming pass", pair)
            else:
                _tc_changed, _ = _bs_tc._trend_confirm_update(
                    pos, False, now,
                    trade_id=str(pos.get("trade_id") or ""))
                if _tc_changed:
                    logger.info("racer live TREND CONFIRM RESET %s — trend no "
                                "longer broken; count cleared", pair)
        elif rem > 1e-9 and time_hit:
            _gain_pct = (((float(cl) / entry) - 1.0) * 100.0 if entry else 0.0)
            _rt_cost = _exit_floor_rt_pct(pos)
            if _guards.small_profit_exit_blocked(
                    _gain_pct, _rt_cost, exit_kind="time", reason="time"):
                _note_small_profit_block(state, pos, "time", _gain_pct,
                                         _rt_cost, now, cl)
            else:
                pos["remaining_frac"] = rem
                _record_exit_leg(pos, rem, cl, "time", now)
                _queue_sell_close(state, pos, "time", cl, now, "time", setting=pset)
                rem = 0.0
                closed = True
                close_kind = "time"
        else:
            for st in steps:
                if st["key"] in done or rem <= 1e-9:
                    continue
                lvl_px = entry * (1.0 + float(st["level"]))
                if hi >= lvl_px:
                    _gain_pct = (((float(lvl_px) / entry) - 1.0) * 100.0
                                 if entry else 0.0)
                    _rt_cost = _exit_floor_rt_pct(pos)
                    if _guards.small_profit_exit_blocked(
                            _gain_pct, _rt_cost, exit_kind="ladder",
                            reason=str(st.get("key") or "ladder")):
                        _note_small_profit_block(
                            state, pos, "ladder", _gain_pct, _rt_cost,
                            now, lvl_px)
                        continue
                    frac = min(float(st["frac_of_orig"]), rem)
                    rem_before = rem
                    pos["remaining_frac"] = rem_before
                    done.add(st["key"])
                    rem = max(0.0, rem_before - frac)
                    pos["remaining_frac"] = rem
                    pos.setdefault("steps_done", []).append(st["key"])
                    _record_exit_leg(pos, frac, lvl_px, st["key"], now)
                    _queue_sell_step(state, pos, st, rem_before, cl, now,
                                     closing=(rem <= 1e-9))
            if rem <= 1e-9:
                closed = True
                close_kind = "all_sell_steps"
        if closed:
            pos["remaining_frac"] = 0.0
            if not pos.get("buy_push_queued"):
                pos["buy_push_dropped"] = True
                tid = str(pos.get("trade_id") or "")
                state["push_queue"] = [
                    it for it in (state.get("push_queue") or [])
                    if not (str(it.get("kind")) == "entry"
                            and str(it.get("trade_key")) == tid)]
                logger.info("racer live %s closed before tier figure — "
                            "no buy push, no exit push", tid)
            pos["closed_at"] = _now_iso(now)
            pos["close_kind"] = close_kind
            if isinstance(pos.get("champion_reason"), dict):
                try:
                    _ch = pos["champion_reason"]
                    _pnl = (float(pos.get("notional") or 0.0) *
                            ((float(cl) / float(pos.get("entry_price") or cl)) - 1.0))
                    state.setdefault("champion_outcomes", []).append({
                        "pair": str(_ch.get("pair") or pos.get("pair") or ""),
                        "source": str(_ch.get("source") or "MOMENTUM"),
                        "win": bool(_pnl > 0), "pnl": round(_pnl, 4),
                        "closed_at": pos["closed_at"]})
                    if len(state["champion_outcomes"]) > 500:
                        state["champion_outcomes"] = state["champion_outcomes"][-500:]
                except Exception:
                    pass
            try:
                _record_contest_close(pos, pset, now, close_kind or "close")
            except Exception as exc:
                logger.error("racer live CONTEST LEDGER EXIT WRITE FAILED %s: %s",
                             pair, exc)
                raise
            finally:
                try:
                    import background_scanner as _bs_watch
                    _bs_watch.racer_watch_close(pair, pos.get("trade_id"))
                except Exception as exc:
                    logger.warning("racer live watch close failed for %s: %s",
                                   pair, exc)
        else:
            if _be_new_stop is not None:
                logger.info(
                    "racer live RULE3 STOP MOVE %s %s %.8g -> %.8g at=%s "
                    "— push-only path; no exchange stop order placed/replaced",
                    pair, pos.get("trade_id") or "?", float(stop_px),
                    float(_be_new_stop), _now_iso(now))
                pos["stop_px"] = float(_be_new_stop)
                pos["be_stop"] = True
                pos["be_stop_ts"] = _now_iso(now)
                stop_px = float(_be_new_stop)
            pos["remaining_frac"] = rem
            keep_open.append(pos)
        pos["last_bar_ts"] = ts_bar
        pos["last_px"] = cl
    state["open"] = keep_open


def _open_position(state: dict, pending: dict, bar: tuple, cfg: dict,
                   setting: dict, tier_key: str, tier: dict,
                   account: dict, spreads: dict, now: float) -> bool:
    pair = pending["pair"]
    display_pair = _pair_display(pair)
    balance = float(account.get("current_balance") or tier.get("start") or 0.0)
    if balance <= 0:
        return False
    # OPEN LIMIT (Jan 1 2027): the tier's saved slot count for THIS balance.
    # The saved tier block holds the approved shape (10k 1x$5,000, 25k
    # 2x$6,000, 100k 8x$7,500).  $1k is one $700 slot below the switch
    # balance and two $500 slots from it, both able to be open at once.
    tier = _saved_tier_shape(tier_key, tier, balance=balance)
    slots = int(tier.get("slots") or tier.get("n_slots") or 1)
    if len(state.get("open") or []) >= slots:
        return False  # no_rotate: skip new signal while all slots are full
    ts_bar, op, hi, lo, cl, _vol = bar
    entry = (float(pending["signal_px"]) if pending.get("entry_at_close")
             else max(float(op), float(pending["trigger_px"])))
    # ENTRY DRIFT GUARD: current price vs signal price; skip only when price
    # has already moved UP more than DRIFT_MAX_PCT since the signal.
    # signal_ref_px lets a caller pass the original signal/push price while
    # signal_px stays the entry fill reference (twin at bar close does this).
    signal_px = float(pending.get("signal_ref_px")
                      or pending.get("signal_px") or 0.0)
    current_px = float(cl) if cl else float(entry)
    _drift_blocked, _drift_pct = _guards.entry_drift_blocked(
        signal_px, current_px, _drift_max_pct())
    if _drift_blocked:
        logger.info(
            "racer live DRIFT SKIP %s — current %.8g is +%.2f%% above signal "
            "%.8g (DRIFT_MAX_PCT %.2f%%) at=%s",
            display_pair, current_px, float(_drift_pct or 0.0), signal_px,
            _drift_max_pct(), _now_iso(now))
        try:
            state["drift_skipped"] = int(state.get("drift_skipped") or 0) + 1
            _dlist = list(state.get("drift_skips") or [])
            _dlist.append({
                "at": _now_iso(now), "pair": display_pair,
                "signal_px": signal_px, "current_px": current_px,
                "drift_pct": round(float(_drift_pct or 0.0), 4),
                "max_pct": _drift_max_pct(),
            })
            state["drift_skips"] = _dlist[-100:]
        except Exception:
            pass
        return False
    # ── RULES 4+5+6 (Dec 29): streak pause, coin/BTC filter, one open across
    # scanner + racer.
    try:
        _r6_gate = _rules6.entry_gate(
            path="racer", pair=display_pair, price=float(entry),
            goal_pct=float(setting.get("goal") or 0.05) * 100.0,
            stop_pct=float(setting.get("stop") or 0.05) * 100.0,
            hold_min=float(setting.get("hold") or 720),
            trade_id=f"BUY:{_coin_short(pair)}-{int(ts_bar)}", now=now,
            max_open=int(slots))
        if not _r6_gate.get("allowed"):
            logger.info("racer live RULES6 GATE skip %s — %s",
                        display_pair, _r6_gate.get("reason"))
            return False
    except Exception as _r6_g_exc:
        logger.warning("racer live rules6 gate failed for %s (%s) — entry proceeds",
                       display_pair, _r6_g_exc)
    risk_d, notional, _stop = _risk_values(setting, tier, balance)
    # ITEM 5: unfavorable current tide cuts size into 0.5-1.0 (dial OFF by
    # default).  A filtered live rule is exact: no extra tide bar/size step.
    tide_mult = 1.0
    if not _entry_filters(setting) and _tide_unfavorable():
        tide_mult = TIDE_SIZE_MULT
        notional = float(notional) * tide_mult
        risk_d = float(risk_d) * tide_mult
    # ITEM 1 (Dec 30): SURVIVABILITY GUARD read on the entry path.  A paused
    # guard refuses the entry, the same as the scanner and the twin.  A served
    # pause uses the guard probe multiplier; else 1.0x.  The scanner/twin may
    # pass its own gate on the account; twin calls never read the live guard
    # file.  Record the guard values used.
    guard_mult = 1.0
    guard_used = {}
    try:
        import survival_guard as _sg
        _pre_gate = (account.get("_survival_guard_gate")
                     if isinstance(account, dict) else None)
        if isinstance(_pre_gate, dict):
            _sg_gate = _pre_gate
            _guard_preapplied = bool(
                account.get("_survival_guard_preapplied"))
        elif isinstance(account, dict) and account.get("_twin"):
            # Twin callers use their own in-memory guard; never read or
            # write the live survival_guard_state.json from the twin.
            _sg_gate = {"blocked": False, "size_multiplier": 1.0,
                        "probe": False}
            _guard_preapplied = False
        else:
            _sg_gate = _sg.entry_gate(account)
            _guard_preapplied = False
        guard_mult = (float(_sg_gate.get("size_multiplier") or 1.0)
                      if not _sg_gate.get("blocked") else 0.0)
        guard_used = {
            "blocked": bool(_sg_gate.get("blocked")),
            "reason": str(_sg_gate.get("reason") or ""),
            "size_multiplier": float(_sg_gate.get("size_multiplier") or 1.0),
            "applied_size_mult": float(guard_mult),
            "probe": bool(_sg_gate.get("probe")),
            "loss_streak": int(_sg_gate.get("loss_streak") or 0),
            "drawdown_pct": float(_sg_gate.get("drawdown_pct") or 0.0),
            "contest_size": _sg_gate.get("contest_size"),
            "contest_high": _sg_gate.get("contest_high"),
            "peak_balance": _sg_gate.get("peak_balance"),
            "paused_until": _sg_gate.get("paused_until"),
            "pauses": _sg_gate.get("pauses"),
        }
        if _sg_gate.get("blocked"):
            guard_used["decision"] = "blocked"
            logger.info(
                "racer live SURVIVABILITY GUARD %s REFUSED — reason=%s "
                "drawdown=%.2f%% loss_streak=%d paused_until=%s pauses=%d",
                display_pair, guard_used.get("reason") or "paused",
                guard_used.get("drawdown_pct") or 0.0,
                guard_used.get("loss_streak") or 0,
                guard_used.get("paused_until"),
                guard_used.get("pauses") or 0)
            state["survival_guard"] = {**dict(guard_used),
                                       "pair": display_pair,
                                       "at": _now_iso(now)}
            return False
        guard_used["decision"] = ("probe"
                                  if guard_mult < 1.0 else "clear")
        if guard_mult != 1.0 and not _guard_preapplied:
            notional = float(notional) * guard_mult
            risk_d = float(risk_d) * guard_mult
            logger.info(
                "racer live SURVIVABILITY GUARD %s x%.2f -> $%.2f "
                "probe=%s drawdown=%.2f%% loss_streak=%d",
                display_pair, guard_mult, notional,
                bool(guard_used.get("probe")),
                guard_used.get("drawdown_pct") or 0.0,
                guard_used.get("loss_streak") or 0)
    except Exception as _sg_exc:
        guard_used = {"error": str(_sg_exc), "applied_size_mult": 1.0,
                      "decision": "error"}
        logger.debug("racer live survival guard unavailable: %s", _sg_exc)
    # CHAMPION AS ANOTHER ENTRY REASON: the Overwatch tuner weighs it with
    # its size multiplier.  The racer's own signals keep their normal size.
    champ = pending.get("champion") if isinstance(pending.get("champion"), dict) else None
    champion_score_mult = 1.0
    champion_pvp_used = {}
    champion_mult = 1.0
    if champ:
        # The champion panel/state carries the size multiplier; overwatch is
        # only the fallback when the state has no explicit field.
        try:
            import overwatch_optimizer as _ow
            _pvp_sc = _champion_pvp_score()
            _pvp_factor = 1.0
            if _pvp_sc:
                try:
                    _pvp_factor = float(
                        _ow.pick_vs_pick_size_multiplier(_pvp_sc))
                except Exception:
                    _pvp_factor = 1.0
                champion_score_mult = _pvp_factor
                champion_pvp_used = {
                    "leader": _pvp_sc.get("leader"),
                    "pairs_closed": int(_pvp_sc.get("pairs_closed") or 0),
                    "racer_wins": int(_pvp_sc.get("racer_wins") or 0),
                    "champion_mover_wins": int(
                        _pvp_sc.get("champion_mover_wins")
                        if _pvp_sc.get("champion_mover_wins") is not None
                        else _pvp_sc.get("champion_wins") or 0),
                    "racer_net": float(_pvp_sc.get("racer_net") or 0.0),
                    "champion_mover_net": float(
                        _pvp_sc.get("champion_mover_net") or 0.0),
                    "size_multiplier": champion_score_mult,
                }
            if champ.get("size_mult") is not None:
                # Champion panel/state size is the base; the paper score
                # leans it inside the same 0.5..1.5 rails.
                _base_mult = max(0.5, min(1.5, float(champ.get("size_mult"))))
                champion_mult = max(0.5, min(1.5, _base_mult * _pvp_factor))
            else:
                # Overwatch is the fallback when the state has no explicit
                # size field; it applies the same paper score lean.
                try:
                    _ow_mult = float(_ow.size_multiplier(pick_vs_pick_score=_pvp_sc) or 1.0)
                except TypeError:
                    # Older/test stub size_multiplier() takes no argument.
                    _ow_mult = float(_ow.size_multiplier() or 1.0)
                champion_mult = max(0.5, min(1.5, _ow_mult))
        except Exception:
            champion_mult = 1.0
        if champion_mult != 1.0:
            notional = float(notional) * champion_mult
            risk_d = float(risk_d) * champion_mult
    # A tier size_frac is a hard cap on new size, after any multipliers.
    try:
        _override = setting.get("size_frac_override")
        _size_frac = (float(_override) if _override is not None
                      else float(tier.get("size_frac") or 0.0))
    except (TypeError, ValueError):
        _size_frac = 0.0
    if _size_frac > 0 and notional > 0:
        _cap = max(0.0, float(balance)) * _size_frac
        if notional > _cap:
            _ratio = _cap / float(notional)
            notional = _cap
            risk_d = float(risk_d) * _ratio
    if notional <= 0:
        return False
    # ── RULES 1+2 (Dec 29): cushion sizing and coast-to-finish. Existing
    # slot/size_frac caps stay the ceiling; these rules only shrink size.
    try:
        import contest_account as _ca_r6
        _r6_acct = _ca_r6.load_state()
        # The balance passed in is the account this entry is sized against;
        # the state file supplies the floor/target lines when the account dict
        # carries only a balance.
        _r6_eq = float(account.get("current_balance") or
                       _r6_acct.get("current_balance") or balance)
        _r6_line_state = account if account.get("contest_size") else _r6_acct
        _r6_floor = float(_ca_r6.death_line(_r6_line_state))
        _r6_target = float(_ca_r6.win_line(_r6_line_state))
        _r6_sz = _rules6.apply_entry_sizing(
            path="racer", pair=display_pair,
            trade_id=f"BUY:{_coin_short(pair)}-{int(ts_bar)}",
            equity=_r6_eq, floor=_r6_floor, target=_r6_target,
            goal_pct=float(setting.get("goal") or 0.0) * 100.0,
            stop_pct=float(setting.get("stop") or 0.0) * 100.0,
            size=float(notional), now=now)
        if _r6_sz.get("blocked") or float(_r6_sz.get("size") or 0.0) <= 0.0:
            logger.info("racer live RULES6 sizing blocked %s", display_pair)
            return False
        _r6_new = float(_r6_sz.get("size") or 0.0)
        if _r6_new < float(notional) - 1e-9:
            _r6_ratio = _r6_new / float(notional) if notional > 0 else 0.0
            logger.info("racer live RULES6 SIZED %s $%.2f -> $%.2f",
                        display_pair, float(notional), _r6_new)
            notional = _r6_new
            risk_d = float(risk_d) * _r6_ratio
    except Exception as _r6_s_exc:
        logger.warning("racer live rules6 sizing failed for %s (%s) — existing size kept",
                       display_pair, _r6_s_exc)
    # CONTEST TICKET CAP: the contest balance and the tier slot are the
    # ceiling.  The real spot wallet is read-only and never caps a contest
    # ticket.
    try:
        import ticket_cap as _tc
        _slot_cap = float(tier.get("slot_usd") or tier.get("start") or 0.0)
        _pre_cap = float(notional)
        notional = float(_tc.apply_ticket_cap(notional, balance, _slot_cap))
        if notional < _pre_cap - 1e-9:
            _ratio_cap = (notional / _pre_cap) if _pre_cap > 0 else 0.0
            risk_d = float(risk_d) * _ratio_cap
            logger.info(
                "racer live CONTEST TICKET CAP %s $%.2f -> $%.2f "
                "(contest balance $%.2f, slot $%.2f)",
                display_pair, _pre_cap, notional, balance, _slot_cap)
    except Exception as _tc_exc:
        logger.warning("racer live contest ticket cap skipped for %s (%s)",
                       display_pair, _tc_exc)
    # COMBINED OPEN EXPOSURE CAP (Jan 1 2027): all slots together never
    # exceed the tier money cap (slots x slot size; $1k switch cap $1,000).
    # This only shrinks the new ticket to the room left.
    try:
        _money_cap = float(tier.get("money_cap_usd")
                           or (slots * float(tier.get("slot_usd") or 0.0)))
        _used = sum(float(p.get("notional") or 0.0)
                    for p in (state.get("open") or []) if isinstance(p, dict))
        _room = max(0.0, _money_cap - _used)
        if notional > _room + 1e-9:
            _ratio_exp = (_room / float(notional)) if notional > 0 else 0.0
            logger.info(
                "racer live EXPOSURE CAP %s $%.2f -> $%.2f "
                "(open $%.2f, cap $%.2f)",
                display_pair, float(notional), _room, _used, _money_cap)
            notional = _room
            risk_d = float(risk_d) * _ratio_exp
    except Exception as _exp_exc:
        logger.warning("racer live exposure cap skipped for %s (%s)",
                       display_pair, _exp_exc)
    if notional <= 0.0:
        return False
    # SPREAD-CLEARING FLOOR (Jan 1 2027): never open a ticket that cannot
    # clear the pair's measured spread at the goal.  The existing $50 order
    # floor and the spread cap stay as they are.  A proposed ticket under
    # the floor is refused and named, never silently shrunk.  Legacy
    # settings with no goal keep working: the check needs a goal to exist.
    _sc_floor_usd = None
    _sc_spread_pct = 0.08
    _sc_goal_raw = setting.get("goal")
    try:
        _sc_goal = (float(_sc_goal_raw)
                    if _sc_goal_raw not in (None, "") else None)
    except (TypeError, ValueError):
        _sc_goal = None
    if _sc_goal is not None and _sc_goal > 0.0:
        try:
            _sc_spread_pct = _floor_spread_pct(spreads, display_pair, account)
            _sc_cap = _entry_filters(setting).get("spread_cap_pct")
            _sc_cap = 2.5 if _sc_cap is None else float(_sc_cap)
            try:
                _sc_fig = float(_tier_push_figure(account))
            except Exception:
                _sc_fig = 0.10
            _sc_floor_usd, _sc_why = spread_clearing_floor_usd(
                _sc_goal, _sc_spread_pct,
                push_usd=_sc_fig, spread_cap_pct=_sc_cap, min_ticket_usd=50.0)
            if _sc_floor_usd is None or float(notional) < _sc_floor_usd - 1e-9:
                _sc_ref = (f"proposed ${float(notional):,.2f} is under "
                           f"{_sc_why}") if _sc_floor_usd is not None else _sc_why
                logger.info("racer live SPREAD FLOOR skip %s — %s",
                            display_pair, _sc_ref)
                try:
                    state["spread_floor_skips"] = int(
                        state.get("spread_floor_skips") or 0) + 1
                except Exception:
                    pass
                return False
        except Exception as _sc_exc:
            logger.warning("racer live spread floor check failed for %s (%s) — fail closed",
                           display_pair, _sc_exc)
            return False
    # HARD BUY VETO (Dec 28): the death-line WATCH blocks a new racer entry
    # when equity is at/below the watch or the entry would re-trigger it.
    try:
        import background_scanner as _bs_dw
        _dw_w, _dw_m = _death_watch_context(state, {}, account)
        # The pending entry's price is the current mark for its own projected
        # stress; existing rows keep their stored/bar marks.
        if entry > 0:
            _dw_m[display_pair] = float(entry)
        _dw_veto = _bs_dw.death_line_watch_veto(
            display_pair, acct=account, watch=_dw_w, marks=_dw_m,
            extra_size_usd=float(notional), pair=display_pair,
            mark=float(entry))
        if _dw_veto.get("blocked"):
            # death_line_watch_veto already logged the skip with equity,
            # watch threshold, real floor and reason; do not duplicate it.
            return False
    except Exception as _dw_exc:
        logger.warning("racer live death-line watch veto failed for %s (%s) "
                       "— fail closed", display_pair, _dw_exc)
        return False
    steps = plan_steps(setting)
    pos = {
        "pair": display_pair,
        "coin": _coin_short(pair),
        "entry_ts": int(ts_bar),
        "entry_price": float(entry),
        "signal_ts": int(pending["signal_ts"]),
        "signal_px": float(pending["signal_px"]),
        "strength": float(pending.get("strength") or 0.0),
        "notional": float(notional),
        "risk_usd": float(risk_d),
        "spread_clearing_floor_usd": (float(_sc_floor_usd)
                                      if _sc_floor_usd is not None else None),
        "spread_pct": float(_sc_spread_pct),
        "balance_at_entry": balance,
        "remaining_frac": 1.0,
        "steps_done": [],
        "exit_legs": [],
        "trade_id": f"BUY:{_coin_short(pair)}-{int(ts_bar)}",
        "plan": steps,
        "setting": json.loads(json.dumps(setting)),
        "opened_at": _now_iso(now),
        "tide_size_mult": float(tide_mult),
        "tide_state": ("OUT" if tide_mult < 1.0 else None),
        "phase": str(setting.get("phase") or cfg.get("active_phase")
                     or _phase_tag(account)),
        "regime": str(setting.get("regime") or cfg.get("active_regime")
                      or pending.get("regime") or ""),
    }
    full_plan = not bool(state.get("plan_announced"))
    reasons = _spread_reason(display_pair, pos["strength"], setting, notional, spreads)
    if champ:
        champ_txt = (f"CHAMPION ({str(champ.get('source') or 'MOMENTUM')}) "
                     f"{champ.get('pair') or pair} "
                     f"{float(champ.get('confidence') or 0.0):.0f}%")
        reasons = (champ_txt + " — scanner head-to-head pick"
                   if pending.get("champion_only") else champ_txt + " — " + reasons)
    pos.update({
        "buy_push_queued": False,
        "buy_reason": reasons,
        "tier_key": str(tier_key),
        "slot_usd": float(tier.get("slot_usd") or tier.get("start") or notional),
        "size_frac": float(_size_frac or tier.get("size_frac") or 0.0),
        "champion_reason": (dict(champ) if champ else None),
        "champion_size_mult": float(champion_mult),
        "champion_score_mult": float(champion_score_mult),
        "champion_pvp_score": champion_pvp_used,
        "guard_size_mult": float(guard_mult),
        "guard_blocked": bool(guard_used.get("blocked")),
        "guard_reason": str(guard_used.get("reason") or guard_used.get("error") or ""),
        "guard_drawdown_pct": float(guard_used.get("drawdown_pct") or 0.0),
        "survival_guard": dict(guard_used),
    })
    state.setdefault("open", []).append(pos)
    state["survival_guard"] = {**dict(guard_used), "pair": display_pair,
                               "at": _now_iso(now)}
    if _entry_filters(setting):
        state.setdefault("coin_last_entry", {})[_pair_db(pair)] = int(
            pending.get("signal_ts") or ts_bar)
    try:
        _record_contest_entry(pos, setting)
    except Exception as exc:
        logger.error("racer live CONTEST LEDGER ENTRY WRITE FAILED %s: %s",
                     _coin_short(pair), exc)
        state["open"] = [p for p in state.get("open", []) if p is not pos]
        raise
    try:
        import background_scanner as bs
        bs.racer_trade_open(display_pair, pos["trade_id"], entry, ts=float(ts_bar))
        goal = setting.get("goal")
        bs.racer_watch_open(
            display_pair, entry, notional,
            (float(goal) * 100.0 if goal is not None else 0.0),
            int(setting.get("hold") or 720),
            pos["trade_id"],
            why=f"RACER paper entry — {reasons}",
            added=pos.get("opened_at"),
        )
    except Exception as exc:
        logger.warning("racer live trade-open/watch failed for %s: %s", pair, exc)
    logger.info("racer live PAPER ENTRY %s entry %.6f size $%.2f%s — "
                "BUY push held until paper net reaches tier figure",
                _coin_short(pair), entry, notional,
                " (full plan when it fires)" if full_plan else "")
    return True


def scan_once(config_path: Path | None = None, state_path: Path | None = None,
              db_path: Path | None = None, now: float | None = None,
              send_fn=None, trend_exchange=None) -> dict:
    """One live-rule scan: entries, exits and pending push delivery."""
    ts_now = time.time() if now is None else float(now)
    old_cfg = os.environ.get("SCOUT_RACER_CONFIG")
    old_state = os.environ.get("SCOUT_RACER_STATE_FILE")
    if config_path:
        os.environ["SCOUT_RACER_CONFIG"] = str(config_path)
    if state_path:
        os.environ["SCOUT_RACER_STATE_FILE"] = str(state_path)
    try:
        cfg = _load_config()
        setting = cfg.get("active_setting") or {}
        fam = str(setting.get("family") or "")
        if fam not in ("thrust", "hump"):
            logger.warning("racer live: active family %r is not supported — skipped",
                           setting.get("family"))
            return _load_state()
        account = _account_state()
        try:
            import contest_account as _ca
        except Exception:
            _ca = None
        tier_key = _tier_key(cfg, account)
        tier = _saved_tier_shape(
            tier_key, (cfg.get("tiers") or {}).get(tier_key) or {},
            balance=float(account.get("current_balance") or 0.0)
            or float(account.get("contest_size") or 0.0) or None)
        cb_cfg = _saved_crash_bid(tier_key)
        spreads = _load_spreads()
        rule_hash = _setting_hash(setting)
        susp = _suspend_state(rule_hash)
        if susp is not None:
            _skey = str(susp.get("setting_sha256") or susp.get("rule") or "")
            if (_last_suspend_log.get("key") != _skey
                    or ts_now - float(_last_suspend_log.get("ts") or 0.0) >= 300.0):
                logger.info(
                    "racer live rule %s SUSPENDED by %s — no new entries; "
                    "open exits still managed",
                    susp.get("rule") or susp.get("label") or "?",
                    susp.get("by") or "owner")
                _last_suspend_log.update(ts=ts_now, key=_skey)
        cutoff = _cutoff(ts_now)
        con = _connect_ro(db_path)
        try:
            try:
                state = _ensure_state(_load_state(), con, cutoff, rule_hash, ts_now)
            except RuleChangeBlocked as exc:
                msg = str(exc)
                if (_last_rule_block_log.get("key") != msg
                        or ts_now - float(_last_rule_block_log.get("ts") or 0.0) >= 60.0):
                    logger.error("racer live %s", msg)
                    _last_rule_block_log.update(ts=ts_now, key=msg)
                return _load_state()
            _prev_cb_cfg = state.get("crash_bid_settings")
            state["tier_key"] = tier_key
            state["tier_slots"] = int(tier.get("slots") or 1)
            state["entry_mode"] = "crash-bid" if cb_cfg else "live"
            state["crash_bid_settings"] = (dict(cb_cfg) if cb_cfg else None)
            state["crash_bid"] = (dict(cb_cfg.get("crash_bid") or {})
                                  if cb_cfg else None)
            state["tide_slot_table"] = (dict(cb_cfg.get("tide_slot_table") or {})
                                        if cb_cfg else None)
            if cb_cfg and _prev_cb_cfg != cb_cfg:
                _cbp_log = cb_cfg.get("crash_bid") or {}
                logger.info(
                    "racer live TIER %s CRASH-BID active — bid %.2f%% under "
                    "previous 1m close, target +%.2f%%, hold %d min, ticket "
                    "$%.2f, stop %.2f%%, fee %.2f%% RT, tide slots %s",
                    tier_key, float(_cbp_log.get("x_pct") or 0.0),
                    float(_cbp_log.get("target_pct") or 0.0),
                    int(_cbp_log.get("hold_min") or 0),
                    float(_cbp_log.get("ticket_usd") or 0.0),
                    float(_cbp_log.get("stop_pct") or 0.0),
                    float(_cbp_log.get("fee_rt_pct") or 0.0),
                    cb_cfg.get("tide_slot_table"))
            # ── LIVE REGIME READER (wired to entries, sizing and sit-out) ──
            # Production (no explicit test paths) reads live Kraken data by
            # default; tests/explicit config paths must opt in with
            # regime_profiles_enabled=true. The regime is logged on every
            # position and paycheck record even when profile changes are off.
            profile_on = bool(cfg.get("regime_profiles_enabled")
                              or setting.get("regime_profiles"))
            if (cfg.get("regime_profiles_enabled") is not False
                    and not (config_path or state_path or db_path)):
                profile_on = True
            try:
                import market_regime as _mr
                reading = (_read_regime(ts_now) if profile_on
                           else _neutral_regime(state))
                regime_name = str(reading.get("regime") or _mr.CHOP_RANGE)
                if regime_name not in _mr.REGIMES:
                    regime_name = _mr.CHOP_RANGE
                phase = _ca.account_phase(account) if _ca else "CONTEST"
                sit_out = bool(profile_on and reading.get("data_ok")
                               and reading.get("sit_out"))
                if profile_on and reading.get("data_ok"):
                    setting = _mr.apply_regime_profile(setting, regime_name,
                                                       phase=phase)
                else:
                    cfg = dict(cfg)
                    cfg["active_regime"] = regime_name
                    cfg["active_phase"] = phase
                state["regime"] = regime_name
                state["regime_reading"] = {
                    k: reading.get(k) for k in
                    ("regime", "breadth", "realized_vol_pct", "sit_out",
                     "data_ok", "at", "btc_ema20_15m", "btc_ema50_15m",
                     "btc_ema20_1h", "btc_ema50_1h")
                }
                state["regime_sit_out"] = sit_out
                state["phase"] = phase
                if sit_out:
                    logger.info(
                        "racer live REGIME SIT-OUT %s — no new entries; "
                        "open exits still managed", regime_name)
            except Exception as _rg_exc:
                logger.warning("racer live regime read failed: %s", _rg_exc)
                regime_name = "CHOP_RANGE"
                sit_out = False
                phase = "CONTEST"
                cfg = dict(cfg)
                cfg["active_regime"] = regime_name
                cfg["active_phase"] = phase
            # Chosen champion from the scanner tournament: an additional entry
            # reason beside the racer's own entries. A filtered live rule
            # keeps its own filters and entries; the champion-only pending
            # path is a separate entry reason and runs beside them.
            filt = _entry_filters(setting)
            filtered_rule = bool(filt)
            if filtered_rule:
                # A filtered rule enters only at its own signal close, never
                # from an old filtered pending trigger. Keep champion-only
                # pending triggers across scans until they expire or fire.
                state["pending_signals"] = [
                    p for p in (state.get("pending_signals") or [])
                    if isinstance(p, dict) and p.get("champion_only")]
            champ = _load_champion(ts_now)
            pvp = None
            pvp_state = None
            try:
                import pick_vs_pick as _pvp
                pvp = _pvp
                pvp_state = pvp.load_state()
            except Exception as _pvp_exc:
                logger.debug("racer live pick_vs_pick init skipped: %s", _pvp_exc)
            champ_db = ""
            scan_pairs = list(COINS)
            entry_pairs = set(COINS)
            # Exits get bars for every held coin, even one outside the 13.
            # Entry signals stay on the normal watch list (plus champion).
            for pos in state.get("open") or []:
                opair = _pair_db(pos.get("pair"))
                if not opair:
                    continue
                if opair not in scan_pairs:
                    scan_pairs.append(opair)
                if opair not in (state.get("coin_cursor") or {}):
                    start = int(pos.get("last_bar_ts") or pos.get("entry_ts") or 0)
                    if start <= 0:
                        latest = _latest_closed_ts(con, opair, cutoff)
                        start = max(0, latest - CATCHUP_MAX_MIN * 60)
                    state.setdefault("coin_cursor", {})[opair] = max(0, start)
            if champ:
                champ_db = str(champ.get("pair") or "").replace("/", "")
                if champ_db and champ_db not in scan_pairs:
                    scan_pairs.append(champ_db)
                if champ_db:
                    entry_pairs.add(champ_db)
                if champ_db and champ_db not in (state.get("coin_cursor") or {}):
                    latest = _latest_closed_ts(con, champ_db, cutoff)
                    state.setdefault("coin_cursor", {})[champ_db] = max(
                        0, latest - CATCHUP_MAX_MIN * 60)
            new_by_pair = {}
            max_ts_by_pair = {}
            for pair in scan_pairs:
                cursor = int((state.get("coin_cursor") or {}).get(pair) or 0)
                rows = _new_bars(con, pair, cursor, cutoff)
                new_by_pair[pair] = rows
                if rows:
                    max_ts_by_pair[pair] = int(rows[-1][0])
            for pos in state.get("open") or []:
                opair = _pair_db(pos.get("pair"))
                if not opair or new_by_pair.get(opair):
                    continue
                anchor = int(pos.get("last_bar_ts") or pos.get("entry_ts") or 0)
                # One late minute is the collector's normal cadence; a real
                # gap is two or more closed minutes without a bar.
                if cutoff >= anchor + 120:
                    _note_data_gap(state, pos, cutoff, ts_now,
                                   "no bar returned for held coin")
            by_ts: dict[int, dict[str, tuple]] = {}
            for pair, rows in new_by_pair.items():
                for row in rows:
                    by_ts.setdefault(int(row[0]), {})[pair] = row
            params = setting.get("params") or {}
            if fam == "hump":
                mins = 5
                mv = float(params.get("threshold") or 0.02)
                mv_eff = mv
            else:
                mins = int(params.get("mins") or 24)
                mv = float(params.get("mv") or 0.025)
                # ITEM 5: unfavorable current tide raises the entry bar one
                # step.  A filtered live rule keeps its approved threshold.
                tide_unfav = False if filtered_rule else _tide_unfavorable()
                mv_eff = (mv + TIDE_BAR_STEP) if tide_unfav else mv
            # LIVE GATE LEARNING (Dec 31): accepted changes in
            # overwatch_gate_rules.json move the entry threshold.  Dead
            # input -> neutral for this gate + loud wire alert.
            try:
                import wire_health as _wh_gr
                _grt = _wh_gr.gate_rule_tune()
                if _grt.get("ok"):
                    if _grt.get("bar_shift"):
                        _mv_pre = mv_eff
                        mv_eff = max(0.001, mv_eff * (
                            1.0 - 0.01 * float(_grt["bar_shift"])))
                        logger.info("racer live LIVE GATE RULES: entry "
                                    "threshold %.4f -> %.4f (bar %+.1f pt, "
                                    "%d rule(s))", _mv_pre, mv_eff,
                                    float(_grt["bar_shift"]),
                                    len(_grt.get("applied") or []))
                else:
                    logger.warning("racer live LIVE GATE RULES: dead "
                                   "input — neutral fallback (%s)",
                                   _grt.get("reason"))
            except Exception as _gr_exc:
                logger.warning("racer live LIVE GATE RULES: read failed "
                               "— neutral fallback (%s)", _gr_exc)
            push_usd = float(setting.get("push_usd") or 0.1)
            slot_usd = float(tier.get("slot_usd") or tier.get("start") or 1000.0)
            push_figure = _tier_push_figure(account)
            frac = push_usd / slot_usd + PUSH_BUFFER
            try:
                _pvp_bal = float(account.get("current_balance")
                                 or tier.get("start") or 0.0)
                pvp_size = _risk_values(setting, tier, _pvp_bal)[1]
            except Exception:
                pvp_size = float(tier.get("slot_usd") or tier.get("start") or 1000.0)
            if pvp_state is not None:
                # Paper-only champion mover side for the pick-vs-pick ledger.
                # This does not place a live entry; racer entries are unchanged.
                try:
                    import champion_mover_picks as _cmp
                    _cmp.sync_pvp(pvp_state, con, ts_now,
                                  push_usd=push_usd, slot_usd=slot_usd,
                                  rt_frac=0.0008, now=ts_now)
                except Exception as _cmp_exc:
                    logger.warning("champion mover pick_vs_pick sync failed: %s",
                                   _cmp_exc)
            missed = list(state.get("missed_signals") or [])
            if susp is not None or sit_out:
                # Clear stale triggers even when no new bars arrive.
                state["pending_signals"] = []
            last_no_buy = False
            for ts_bar in sorted(by_ts):
                bars_here = by_ts[ts_bar]
                past = int(ts_bar) < int(cutoff)
                no_buy = _master_cooldown_no_buy(float(ts_bar) + 60.0)
                last_no_buy = no_buy
                _open_ids_before = {str(p.get("trade_id") or p.get("pair"))
                                    for p in (state.get("open") or [])
                                    if isinstance(p, dict)}
                # 1) exits first (risk management still runs on missed bars)
                _advance_open(state, setting, bars_here, ts_bar, ts_now,
                              push_figure=push_figure,
                              trend_exchange=trend_exchange,
                              allow_trend=not past, account=account,
                              con=con)
                _open_ids_after = {str(p.get("trade_id") or p.get("pair"))
                                   for p in (state.get("open") or [])
                                   if isinstance(p, dict)}
                _closed_this_bar = bool(_open_ids_before - _open_ids_after)
                # Fresh after any watch flatten close so a same-bar entry
                # cannot use a stale pre-close balance for its hard veto.
                account = _account_state()
                if cb_cfg is not None:
                    if susp is None:
                        _crash_bid_entries_for_bar(
                            state, cb_cfg, bars_here, ts_bar, past, cfg,
                            setting, tier_key, tier, account, con, ts_now,
                            counters=counters,
                            block_entries=_closed_this_bar)
                if pvp_state is not None:
                    try:
                        pvp_bars = {p: b for p, b in bars_here.items()
                                    if p in entry_pairs}
                        if pvp_bars:
                            pvp.advance(pvp_state, pvp_bars, ts_bar,
                                        setting=setting, size=pvp_size, now=ts_now)
                    except Exception as _pvp_exc:
                        logger.warning("racer live pick_vs_pick advance failed: %s",
                                       _pvp_exc)
                # 2) expire old pending signals
                pend = [] if cb_cfg is None else []
                for p in state.get("pending_signals") or []:
                    if ts_bar > int(p.get("expires_ts") or 0):
                        if p.get("champion") or p.get("champion_only"):
                            state["champion_expired"] = int(state.get("champion_expired") or 0) + 1
                            state["champion_no_trades"] = int(state.get("champion_no_trades") or 0) + 1
                        continue
                    pend.append(p)
                # 3) pending entry triggers at this bar (COINS order)
                remaining_pend = []
                counters = {"entered": 0}
                for p in sorted(pend, key=lambda x: (COINS.index(x["pair"])
                                                     if x["pair"] in COINS else 99,
                                                     int(x.get("signal_ts") or 0))):
                    pair = p["pair"]
                    bar = bars_here.get(pair)
                    if bar is None:
                        remaining_pend.append(p)
                        continue
                    ts_b, op, hi, lo, cl, _v = bar
                    if int(ts_b) > int(p.get("expires_ts") or 0):
                        continue
                    if no_buy:
                        # Master cooldown 20:00-24:00 Denver: no new entries.
                        remaining_pend.append(p)
                        continue
                    if float(hi) >= float(p["trigger_px"]):
                        if past:
                            # Never take a trade from a missed bar. Record it
                            # honestly so the downtime gap is visible.
                            msg = (f"MISSED ENTRY: {_coin_short(pair)} signal "
                                   f"{_utc(int(p.get('signal_ts') or 0))} trigger "
                                   f"{_utc(int(ts_b))} — too old to enter "
                                   f"(catch-up, {max(0.0, (ts_now - int(ts_b)) / 60.0):.1f}m old)")
                            logger.warning("racer live %s", msg)
                            missed.append({
                                "pair": pair, "signal_ts": int(p.get("signal_ts") or 0),
                                "trigger_ts": int(ts_b), "reason": "too_old_catchup",
                                "text": msg,
                            })
                            continue
                        # consumed whether or not a slot was free
                        if _open_position(state, p, bar, cfg, setting, tier_key,
                                          tier, account, spreads, ts_now):
                            counters["entered"] += 1
                    else:
                        remaining_pend.append(p)
                # 4) new signals from this closed bar (thrust or hump)
                for pair, bar in bars_here.items():
                    if cb_cfg is not None or pair not in entry_pairs:
                        continue
                    if susp is not None or sit_out or no_buy:
                        continue
                    ts_b, op, hi, lo, cl, vol = bar
                    if fam == "hump":
                        if (int(ts_b) + 60) % 300 != 0:
                            continue
                        sig = hump_signal_strength(con, pair, int(ts_b), mv)
                    else:
                        sig = signal_strength(con, pair, int(ts_b), bar, mins,
                                              filters=filt, spreads=spreads)
                    if sig is None:
                        continue
                    strength = float(sig["strength"])
                    if strength < mv_eff:
                        if fam == "thrust" and strength >= mv:
                            logger.info(
                                "racer live TIDE OUT — entry bar raised to +%.2f%% "
                                "— skip %s +%.2f%%",
                                mv_eff * 100.0, _coin_short(pair),
                                strength * 100.0)
                        continue
                    if past:
                        if fam == "hump":
                            msg = (f"MISSED SIGNAL: {_coin_short(pair)} "
                                   f"+{_pct(strength)} hump at {_utc(int(ts_b))} "
                                   f"— too old to enter (catch-up, "
                                   f"{max(0.0, (ts_now - int(ts_b)) / 60.0):.1f}m old)")
                        else:
                            msg = (f"MISSED SIGNAL: {_coin_short(pair)} "
                                   f"+{_pct(strength)} over {mins}m at {_utc(int(ts_b))} "
                                   f"— too old to enter (catch-up, "
                                   f"{max(0.0, (ts_now - int(ts_b)) / 60.0):.1f}m old)")
                        logger.warning("racer live %s", msg)
                        missed.append({
                            "pair": pair, "signal_ts": int(ts_b),
                            "strength": strength, "px": float(sig["px"]),
                            "used": sig["used"], "reason": "too_old_catchup",
                            "text": msg,
                        })
                        continue
                    if filtered_rule and not _cooldown_ok(state, pair, int(ts_b), setting):
                        continue
                    trigger_sig_px = (float(sig["px"]) if filtered_rule
                                      else float(sig["px"]) * (1.0 + frac))
                    if pvp_state is not None:
                        try:
                            pvp.arm_racer(
                                pvp_state, pair, signal_ts=int(ts_b),
                                signal_px=float(sig["px"]),
                                trigger_px=trigger_sig_px,
                                strength=strength,
                                expires_ts=int(ts_b) + 60 * 60,
                                now=ts_now,
                                source=("racer_hump" if fam == "hump"
                                        else "racer_thrust"))
                        except Exception as _pvp_exc:
                            logger.warning("racer live pick_vs_pick arm failed: %s",
                                           _pvp_exc)
                    if filtered_rule:
                        # The approved rank 1 rule enters at the signal minute
                        # close, with no extra trigger buffer.  One position at
                        # a time; same-coin cooldown is measured from this
                        # signal minute.
                        _pend = {
                            "pair": pair,
                            "signal_ts": int(ts_b),
                            "signal_px": float(sig["px"]),
                            "strength": strength,
                            "trigger_px": float(sig["px"]),
                            "expires_ts": int(ts_b),
                            "entry_at_close": True,
                        }
                        if _open_position(state, _pend, bar, cfg, setting, tier_key,
                                          tier, account, spreads, ts_now):
                            counters["entered"] += 1
                        continue
                    _pend = {
                        "pair": pair,
                        "signal_ts": int(ts_b),
                        "signal_px": float(sig["px"]),
                        "strength": strength,
                        "trigger_px": float(sig["px"]) * (1.0 + frac),
                        "expires_ts": int(ts_b) + 60 * 60,
                    }
                    if champ and pair == champ_db:
                        _pend["champion"] = {
                            k: champ.get(k) for k in
                            ("pair", "source", "confidence", "entry_price",
                             "ts", "cvc_reason", "size_mult", "expires_ts", "dials")}
                    remaining_pend.append(_pend)
                # Champion-only entry reason: keep own signals untouched, add
                # the chosen champion as a second path when no entry is armed.
                if (champ and champ_db and cb_cfg is None and susp is None
                        and not sit_out and not no_buy
                        and champ_db in bars_here and not past
                        and not any(p.get("pair") == champ_db for p in remaining_pend)
                        and not any(p.get("pair") == champ_db
                                    for p in (state.get("open") or []))):
                    c_ts, c_op, c_hi, c_lo, c_cl, _cv = bars_here[champ_db]
                    c_entry = float(champ.get("entry_price") or c_cl)
                    # Champion split dials + panel expiry drive the entry.
                    try:
                        import champion_state as _cs_d
                        _dial = (champ.get("dials") if isinstance(champ.get("dials"), dict)
                                 else _cs_d.dial_for_tier(tier_key))
                    except Exception:
                        _dial = {"wait_min": 0, "step_pct": 0.0}
                    _wait_min = int(_dial.get("wait_min") or 0)
                    _step_pct = float(_dial.get("step_pct") or 0.0)
                    try:
                        _write_ts = float(champ.get("write_ts") or
                                          datetime.fromisoformat(str(champ.get("ts") or "").replace("Z", "+00:00")).timestamp())
                    except Exception:
                        _write_ts = float(c_ts)
                    _panel_exp = champ.get("expires_ts")
                    _expires = int(float(_panel_exp)) if _panel_exp is not None else int(_write_ts + _wait_min * 60)
                    if _wait_min > 0 and int(c_ts) < int(_write_ts + _wait_min * 60):
                        logger.info("racer live CHAMPION ENTRY waiting %s min for %s",
                                    _wait_min, _coin_short(champ_db))
                    elif int(c_ts) <= _expires:
                        _trig = c_entry * (1.0 + _step_pct / 100.0)
                        remaining_pend.append({
                            "pair": champ_db,
                            "signal_ts": int(c_ts),
                            "signal_px": float(c_cl),
                            "strength": 0.0,
                            "trigger_px": _trig,
                            "expires_ts": _expires,
                            "champion": {
                                k: champ.get(k) for k in
                                ("pair", "source", "confidence", "entry_price",
                                 "ts", "cvc_reason", "size_mult", "expires_ts", "dials")},
                            "champion_only": True,
                        })
                        state["champion_armed"] = int(state.get("champion_armed") or 0) + 1
                        logger.info(
                            "racer live CHAMPION ENTRY armed: %s (%s %.0f%%) "
                            "wait %s min step %.2f%% trigger %.6f",
                            _coin_short(champ_db), champ.get("source") or "MOMENTUM",
                            float(champ.get("confidence") or 0.0),
                            _wait_min, _step_pct, _trig)
                    else:
                        state["champion_expired"] = int(state.get("champion_expired") or 0) + 1
                        state["champion_no_trades"] = int(state.get("champion_no_trades") or 0) + 1
                state["pending_signals"] = remaining_pend
            if len(missed) > MISSED_KEEP:
                missed = missed[-MISSED_KEEP:]
            state["missed_signals"] = missed
            state["suspended"] = (
                {"rule": susp.get("rule"), "at": susp.get("at"),
                 "by": susp.get("by"), "reason": susp.get("reason")}
                if susp is not None else None)
            state["regime_sit_out"] = bool(sit_out)
            state["master_cooldown_no_buy"] = bool(last_no_buy)
            for pair, mts in max_ts_by_pair.items():
                state["coin_cursor"][pair] = mts
            flush_pushes(state, send_fn=send_fn, now=ts_now)
            if pvp_state is not None:
                try:
                    pvp.save_state(pvp_state)
                except Exception as _pvp_exc:
                    logger.warning("racer live pick_vs_pick save failed: %s",
                                   _pvp_exc)
            try:
                _rules6.tick_paper_picks_from_db(now=ts_now)
            except Exception as _r6_p_e:
                logger.debug("racer live rules6 paper tick skipped: %s", _r6_p_e)
            state["last_scan_at"] = _now_iso(ts_now)
            state["tier_key"] = tier_key
            state["tier_slots"] = int(tier.get("slots") or 1)
            state["entry_mode"] = "crash-bid" if cb_cfg else "live"
            state["crash_bid_settings"] = (dict(cb_cfg) if cb_cfg else None)
            state["crash_bid"] = (dict(cb_cfg.get("crash_bid") or {})
                                  if cb_cfg else None)
            state["tide_slot_table"] = (dict(cb_cfg.get("tide_slot_table") or {})
                                        if cb_cfg else None)
            _save_state(state)
            _save_cursor(state, ts_now)
            return state
        finally:
            con.close()
    finally:
        if config_path:
            if old_cfg is None:
                os.environ.pop("SCOUT_RACER_CONFIG", None)
            else:
                os.environ["SCOUT_RACER_CONFIG"] = old_cfg
        if state_path:
            if old_state is None:
                os.environ.pop("SCOUT_RACER_STATE_FILE", None)
            else:
                os.environ["SCOUT_RACER_STATE_FILE"] = old_state


def _utc(ts: int) -> str:
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def _pid_alive_python(pid: int) -> bool:
    try:
        import subprocess as _sp
        r = _sp.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                    capture_output=True, text=True, timeout=5)
        return "python" in (r.stdout or "").lower()
    except Exception:
        return False


def run_forever(interval: float = SCAN_INTERVAL_S):
    try:
        old = int(PID_PATH.read_text(encoding="ascii").strip())
        if old != os.getpid() and _pid_alive_python(old):
            logger.warning("racer live already running (pid %s) — exiting", old)
            return
    except Exception:
        pass
    logger.info("racer live watcher started (active rule from racer_config.json)")
    try:
        PID_PATH.write_text(str(os.getpid()), encoding="ascii")
    except OSError:
        pass
    while True:
        _beat()
        try:
            scan_once()
        except Exception as exc:
            logger.warning("racer live scan failed: %s", exc)
        time.sleep(max(5.0, float(interval)))


if __name__ == "__main__":
    _setup_logging()
    run_forever()
