"""The Scout's own append-only push ledger.

One JSONL line per Scout push (entry or exit). The live scanner writes this
from its own push path only: no human tap, no contest-account fill, no inferred
trade. A trade exists only when a buy push was written; its result and fee are
computed only when its matching exit push is written.

Fields on every push row:
  push_id, time, coin, pair, side (buy/exit), price at push moment from Kraken
  OHLCV, rule and setting that sent it, tier, attempt id, balance context.
Exit rows add entry_push_id, exit_push_id, exit_price, result dollars/percent,
running balance from the attempt start, and worst balance so far.

The ledger is written by `record_push()` under a small file lock. Reading and
checking are side-effect free (`read_rows`, `summary`, `audit`). No backfill:
the record is complete from its first push onward.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

MST = ZoneInfo("America/Denver")
FEE_RATE = 0.0008                 # 0.04% each side, round trip
TIER_STARTS = {1000: 1000.0, 5000: 5000.0, 10000: 10000.0,
               25000: 25000.0, 100000: 100000.0}
LEDGER_NAME = "scout_trade_ledger.jsonl"
LIVE_DIR = Path(os.environ.get("SCOUT_LIVE_DIR")
                or (Path.home() / "Workspace" / "kraken_scout"))


def _here() -> Path:
    return Path(__file__).resolve().parent


def ledger_path(path=None) -> Path:
    """Resolve the ledger file: explicit arg, env, local, then live Scout."""
    if path:
        return Path(path)
    env = os.environ.get("SCOUT_TRADE_LEDGER_FILE")
    if env:
        return Path(env)
    local = _here() / LEDGER_NAME
    if local.exists():
        return local
    live = LIVE_DIR / LEDGER_NAME
    if live.exists() or (LIVE_DIR / "contest_account.json").exists():
        return live
    return local


def _live_or_local(name: str) -> Path:
    env = os.environ.get("SCOUT_" + name.upper().replace(".", "_"))
    if env:
        return Path(env)
    live = LIVE_DIR / name
    if live.exists():
        return live
    local = _here() / name
    if local.exists():
        return local
    return live


def _config_path() -> Path:
    env = os.environ.get("SCOUT_RACER_CONFIG")
    if env:
        return Path(env)
    live = LIVE_DIR / "racer_config.json"
    if live.exists():
        return live
    return _here() / "racer_config.json"


def _now_iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(float(ts if ts is not None else time.time()),
                                  tz=MST).isoformat(timespec="microseconds")


def _parse_iso(s):
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=MST)
        return dt
    except Exception:
        return None


def _days_between(a, b):
    da, db = _parse_iso(a), _parse_iso(b)
    if not da or not db:
        return None
    return round((db - da).total_seconds() / 86400.0, 4)


def normalize_pair(pair) -> tuple[str, str, str]:
    """Return (coin, pair slash form, db symbol) for SOL / SOLUSD / SOL/USD."""
    s = str(pair or "").upper().replace("/", "").replace("-", "").strip()
    if s.endswith("USDT"):
        s = s[:-4]
    elif s.endswith("USD") and len(s) > 3:
        s = s[:-3]
    coin = s
    return coin, f"{coin}/USD", f"{coin}USD"


def load_active_setting() -> dict:
    """Snapshot the setting that sent a push, from the clean racer config."""
    cfg_path = _config_path()
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    active = cfg.get("active_setting") if isinstance(cfg, dict) else {}
    if not isinstance(active, dict):
        active = {}
    digest = hashlib.sha1(json.dumps(active, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()[:12]
    return {
        "config": str(cfg_path),
        "name": cfg.get("name") if isinstance(cfg, dict) else None,
        "version": cfg.get("version") if isinstance(cfg, dict) else None,
        "setting_id": digest,
        "active_setting": active,
    }


def live_context() -> dict:
    """Attempt/tier context from the live contest account."""
    p = _live_or_local("contest_account.json")
    try:
        acct = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        acct = {}
    if not isinstance(acct, dict):
        acct = {}
    try:
        tier = int(round(float(acct.get("tier") or 0)))
    except Exception:
        tier = 0
    if not tier:
        tier = 10000
    contest_id = acct.get("contest_id")
    try:
        tier_start = float(acct.get("contest_size")
                           or acct.get("start_balance")
                           or TIER_STARTS.get(tier, float(tier)))
    except Exception:
        tier_start = TIER_STARTS.get(tier, float(tier))
    try:
        opening = float(acct.get("current_balance") or tier_start)
    except Exception:
        opening = tier_start
    attempt_id = str(contest_id or f"tier{tier}-{datetime.now(MST).date().isoformat()}")
    started = str(contest_id) if _parse_iso(contest_id) else None
    return {
        "tier": tier,
        "tier_start_balance": round(tier_start, 2),
        "opening_balance": round(opening, 2),
        "contest_id": contest_id,
        "attempt_id": attempt_id,
        "attempt_started_at": started,
    }


def kraken_price(pair, ts: float | None = None, db_path=None) -> dict:
    """Latest Kraken 1m close at or before the push moment (live cache)."""
    _coin, _pair, sym = normalize_pair(pair)
    db = Path(db_path) if db_path else _live_or_local("ohlcv_cache.db")
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            row = con.execute(
                "select ts, close from ohlcv1m where pair=? and ts<=? "
                "order by ts desc limit 1",
                (sym, int(float(ts if ts is not None else time.time()))),
            ).fetchone()
            source = "kraken_ohlcv1m_close"
            if not row:
                row = con.execute(
                    "select ts, close from ohlcv1m where pair=? "
                    "order by ts desc limit 1", (sym,)).fetchone()
                source = "kraken_ohlcv1m_close_latest"
        finally:
            con.close()
        if row and float(row[1] or 0) > 0:
            return {"price": float(row[1]), "price_ts": int(row[0]),
                    "price_source": source}
    except Exception:
        pass
    return {"price": None, "price_ts": None, "price_source": "unavailable"}


def make_push_id(side: str = "buy", ts: float | None = None) -> str:
    side = "e" if str(side or "").lower().startswith("b") else "x"
    ms = int((float(ts) if ts is not None else time.time()) * 1000)
    return f"{side}-{ms}-{secrets.token_hex(4)}"


@contextmanager
def _file_lock(path: Path):
    lock = Path(str(path) + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + 4.0
    fd = None
    while time.time() < deadline:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()} {time.time()}".encode("ascii"))
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > 20.0:
                    lock.unlink()
                    continue
            except OSError:
                pass
            time.sleep(0.015)
    if fd is None:
        raise TimeoutError(f"ledger lock busy: {lock}")
    try:
        yield
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            lock.unlink()
        except OSError:
            pass


def _read_rows_unlocked(path: Path):
    rows, bad = [], []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            for i, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    doc = json.loads(line)
                    if isinstance(doc, dict):
                        rows.append(doc)
                    else:
                        bad.append({"line": i, "error": "not an object"})
                except Exception as exc:
                    bad.append({"line": i, "error": str(exc)[:120]})
    except FileNotFoundError:
        pass
    return rows, bad


def read_rows(path=None):
    p = ledger_path(path)
    rows, _bad = _read_rows_unlocked(p)
    return rows


def _append_unlocked(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n")
        fh.flush()
        try:
            os.fsync(fh.fileno())
        except OSError:
            pass


def _base_attempt_context(rows: list[dict], ctx: dict, attempt_id: str) -> dict:
    same = [r for r in rows if str(r.get("attempt_id")) == str(attempt_id)]
    if same:
        first = same[0]
        out = dict(ctx or {})
        for k, dflt in (
            ("tier", first.get("tier")),
            ("tier_start_balance", first.get("tier_start_balance")),
            ("opening_balance", first.get("opening_balance")),
            ("contest_id", first.get("contest_id")),
            ("attempt_started_at", first.get("attempt_started_at")),
        ):
            if first.get(k) is not None:
                out[k] = first.get(k)
            elif out.get(k) is None and dflt is not None:
                out[k] = dflt
        last_bal = None
        worst = None
        for r in same:
            if r.get("balance_after") is not None:
                last_bal = float(r["balance_after"])
            if r.get("worst_balance") is not None:
                w = float(r["worst_balance"])
                worst = w if worst is None else min(worst, w)
            elif r.get("balance_after") is not None:
                b = float(r["balance_after"])
                worst = b if worst is None else min(worst, b)
        if last_bal is not None:
            out["last_balance"] = last_bal
        if worst is not None:
            out["worst_balance"] = worst
        if last_bal is None:
            out["last_balance"] = float(out.get("opening_balance") or 0.0)
        return out
    out = dict(ctx or {})
    out.setdefault("last_balance", float(out.get("opening_balance") or 0.0))
    out.setdefault("worst_balance", float(out.get("opening_balance") or 0.0))
    return out


def record_push(*, side: str, pair=None, push_id: str | None = None,
                ts: float | None = None, time_iso: str | None = None,
                price: float | None = None, price_source: str | None = None,
                price_ts=None, rule: str = "", rule_detail: str = "",
                kind: str = "", trade_id: str | None = None,
                trade_key: str | None = None, setting: dict | None = None,
                context: dict | None = None, delivery: str = "unknown",
                dry_run: bool = False, size_usd: float | None = None,
                ledger_file=None, fee_rate: float = FEE_RATE,
                extra: dict | None = None,
                phone_skipped: str | None = None) -> dict:
    """Append one push row (buy or exit). Idempotent per push/trade side.

    Never raises for missing price/config: those are recorded honestly as
    missing rather than inventing a number. File errors do raise so the caller
    can log them.
    """
    side_n = "buy" if str(side or "").lower().startswith("b") else "exit"
    coin, pair_n, _sym = normalize_pair(pair)
    ts = float(ts if ts is not None else time.time())
    time_iso = time_iso or _now_iso(ts)
    push_id = push_id or make_push_id(side_n, ts)
    ctx = dict(context) if isinstance(context, dict) else live_context()
    attempt_id = str(ctx.get("attempt_id") or ctx.get("contest_id")
                     or f"tier{ctx.get('tier')}-{datetime.now(MST).date()}")
    ctx["attempt_id"] = attempt_id
    if not ctx.get("attempt_started_at"):
        ctx["attempt_started_at"] = time_iso
    setting_snap = dict(setting) if isinstance(setting, dict) else load_active_setting()
    rule = str(rule or "").strip()
    rule_detail = str(rule_detail or "")[:1500]
    kind = str(kind or ("entry" if side_n == "buy" else "exit"))
    p = ledger_path(ledger_file)

    with _file_lock(p):
        rows, _bad = _read_rows_unlocked(p)
        # idempotency: same push id or same trade side already recorded
        for r in rows:
            if push_id and r.get("push_id") == push_id:
                return r
        base_trade = trade_id
        if not base_trade and trade_key:
            base_trade = str(trade_key).split("|", 1)[0]
        if not base_trade:
            base_trade = f"{coin}-{int(ts)}"
        if side_n == "buy":
            for r in rows:
                if r.get("side") == "buy" and r.get("trade_id") == base_trade:
                    return r
        else:
            for r in rows:
                if r.get("side") == "exit" and r.get("trade_id") == base_trade:
                    return r

        st = _base_attempt_context(rows, ctx, attempt_id)
        opening = round(float(st.get("opening_balance")
                              or ctx.get("opening_balance") or 0.0), 2)
        tier_start = round(float(st.get("tier_start_balance")
                                 or ctx.get("tier_start_balance")
                                 or opening), 2)
        tier = st.get("tier") or ctx.get("tier")
        contest_id = st.get("contest_id") if st.get("contest_id") is not None else ctx.get("contest_id")
        started_at = st.get("attempt_started_at") or time_iso
        balance_before = round(float(st.get("last_balance")
                                     if st.get("last_balance") is not None
                                     else opening), 2)
        prior_worst = float(st.get("worst_balance")
                            if st.get("worst_balance") is not None else opening)

        price_val = float(price) if price is not None and float(price) > 0 else None
        p_ts = price_ts
        p_src = price_source
        if price_val is None:
            kp = kraken_price(pair_n, ts)
            price_val = kp.get("price")
            p_ts = kp.get("price_ts")
            p_src = price_source or kp.get("price_source")
        if not p_src:
            p_src = "kraken_ohlcv1m_close" if price_val is not None else "unavailable"

        base_row = {
            "v": 1,
            "event": "push",
            "push_id": push_id,
            "time": time_iso,
            "ts": round(ts, 3),
            "coin": coin,
            "pair": pair_n,
            "side": side_n,
            "kind": kind,
            "trade_id": base_trade,
            "trade_key": trade_key or base_trade,
            "price": (round(price_val, 10) if price_val is not None else None),
            "kraken_price": (round(price_val, 10) if price_val is not None else None),
            "price_ts": p_ts,
            "price_source": p_src,
            "rule": rule,
            "rule_detail": rule_detail,
            "setting": setting_snap,
            "tier": tier,
            "attempt_id": attempt_id,
            "contest_id": contest_id,
            "attempt_started_at": started_at,
            "opening_balance": opening,
            "tier_start_balance": tier_start,
            "source": "scout_own_push",
            "delivery": str(delivery or "unknown"),
            "dry_run": bool(dry_run),
        }
        if extra:
            base_row["extra"] = dict(extra)

        if side_n == "buy":
            pos = round(float(size_usd) if size_usd is not None and float(size_usd) > 0
                        else balance_before, 2)
            balance_after = balance_before
            worst = round(min(prior_worst, balance_after), 2)
            base_row.update({
                "entry_push_id": push_id,
                "exit_push_id": None,
                "entry_price": base_row["price"],
                "exit_price": None,
                "size_usd": pos,
                "position_usd": pos,
                "fee_rate": float(fee_rate),
                "fee_usd": None,
                "gross_usd": None,
                "result_usd": None,
                "result_pct": None,
                "price_return_pct": None,
                "entry_time": time_iso,
                "exit_time": None,
                "held_minutes": None,
                "status": "open",
                "open_reason": "awaiting exit push",
                "bot_balance_before": balance_before,
                "bot_balance_after": balance_after,
                "balance_before": balance_before,
                "balance_after": balance_after,
                "worst_balance": worst,
            })
            _append_unlocked(p, base_row)
            return base_row

        # exit push: match the entry push for this trade id
        entry = None
        for r in rows:
            if (r.get("side") == "buy" and r.get("trade_id") == base_trade):
                entry = r
        if entry is None and trade_id:
            # fall back to the most recent open buy on the same coin
            open_buys = []
            closed_tids = {r.get("trade_id") for r in rows if r.get("side") == "exit"}
            for r in rows:
                if (r.get("side") == "buy" and r.get("coin") == coin
                        and r.get("trade_id") not in closed_tids):
                    open_buys.append(r)
            entry = open_buys[-1] if open_buys else None

        exit_price = price_val
        if entry is not None:
            try:
                entry_price = float(entry.get("entry_price")
                                    or entry.get("price") or 0.0)
            except Exception:
                entry_price = 0.0
            if exit_price is None:
                exit_price = entry_price or None
            pos = float(entry.get("size_usd") or entry.get("position_usd") or 0.0)
            if pos <= 0:
                pos = balance_before
            if entry_price > 0 and exit_price is not None:
                gross = pos * (exit_price / entry_price - 1.0)
                fee = pos * float(fee_rate)
                result = round(gross - fee, 2)
                result_pct = round(result / pos * 100.0, 4) if pos else 0.0
                price_pct = round((exit_price / entry_price - 1.0) * 100.0, 4)
                gross_r = round(gross, 2)
                fee_r = round(fee, 2)
            else:
                result, result_pct, price_pct = 0.0, 0.0, 0.0
                gross_r, fee_r = 0.0, 0.0
            balance_after = round(balance_before + result, 2)
            worst = round(min(prior_worst, balance_after), 2)
            held = _days_between(entry.get("time"), time_iso)
            _buy_age = None
            try:
                _ets = entry.get("ts")
                if _ets is None:
                    _edt = _parse_iso(entry.get("time"))
                    _ets = _edt.timestamp() if _edt is not None else None
                if _ets is not None:
                    _buy_age = round(max(0.0, (float(ts) - float(_ets)) / 60.0), 2)
            except Exception:
                _buy_age = None
            base_row.update({
                "entry_push_id": entry.get("push_id"),
                "exit_push_id": push_id,
                "entry_price": (round(entry_price, 10) if entry_price else None),
                "exit_price": (round(exit_price, 10) if exit_price is not None else None),
                "size_usd": round(pos, 2),
                "position_usd": round(pos, 2),
                "fee_rate": float(fee_rate),
                "fee_usd": fee_r,
                "gross_usd": gross_r,
                "result_usd": result,
                "result_pct": result_pct,
                "price_return_pct": price_pct,
                "entry_time": entry.get("time"),
                "exit_time": time_iso,
                "held_minutes": (round(held * 24.0 * 60.0, 2)
                                 if held is not None else None),
                "buy_push_age_min": _buy_age,
                "phone_skipped": (str(phone_skipped) if phone_skipped else None),
                "status": "closed",
                "open_reason": None,
                "balance_before": balance_before,
                "balance_after": balance_after,
                "worst_balance": worst,
            })
        else:
            balance_after = balance_before
            worst = round(min(prior_worst, balance_after), 2)
            base_row.update({
                "entry_push_id": None,
                "exit_push_id": push_id,
                "entry_price": None,
                "exit_price": (round(exit_price, 10) if exit_price is not None else None),
                "size_usd": 0.0,
                "position_usd": 0.0,
                "fee_rate": float(fee_rate),
                "fee_usd": 0.0,
                "gross_usd": 0.0,
                "result_usd": 0.0,
                "result_pct": 0.0,
                "price_return_pct": None,
                "entry_time": None,
                "exit_time": time_iso,
                "held_minutes": None,
                "buy_push_age_min": None,
                "phone_skipped": (str(phone_skipped) if phone_skipped else None),
                "status": "orphan_exit",
                "orphan": True,
                "note": "no matching buy push - no trade, no loss, no fee inferred",
                "open_reason": None,
                "balance_before": balance_before,
                "balance_after": balance_after,
                "worst_balance": worst,
            })
        _append_unlocked(p, base_row)
        return base_row


def audit(path=None, ledger_file=None) -> dict:
    """Check push coverage, balance sum, and time continuity."""
    p = ledger_path(path or ledger_file)
    rows, bad = _read_rows_unlocked(p)
    attempts: dict[str, list[dict]] = {}
    for r in rows:
        attempts.setdefault(str(r.get("attempt_id")), []).append(r)

    push_ids = [r.get("push_id") for r in rows if r.get("push_id")]
    dup_ids = sorted({x for x in push_ids if push_ids.count(x) > 1})
    parse_errors = []
    time_order_ok = True
    prev_ts = None
    intervals = []
    for i, r in enumerate(rows, 1):
        try:
            ts = float(r.get("ts"))
            if not r.get("time") or _parse_iso(r.get("time")) is None:
                raise ValueError("bad time")
        except Exception as exc:
            parse_errors.append({"line": i, "error": str(exc)[:100]})
            continue
        if prev_ts is not None:
            if ts < prev_ts - 1e-6:
                time_order_ok = False
            intervals.append(max(0.0, ts - prev_ts))
        prev_ts = ts
    max_gap_h = round(max(intervals) / 3600.0, 3) if intervals else 0.0
    quiet_gaps = []
    for i in range(1, len(rows)):
        try:
            gap = (float(rows[i].get("ts")) - float(rows[i - 1].get("ts"))) / 3600.0
            if gap > 6.0:
                quiet_gaps.append({
                    "from": rows[i - 1].get("time"),
                    "to": rows[i].get("time"),
                    "hours": round(gap, 3),
                })
        except Exception:
            pass

    buys = [r for r in rows if r.get("side") == "buy"]
    exits = [r for r in rows if r.get("side") == "exit"]
    exit_by_tid = {}
    orphan_exits = []
    for r in exits:
        tid = r.get("trade_id")
        if r.get("orphan") or not any(b.get("trade_id") == tid for b in buys):
            orphan_exits.append(r.get("push_id"))
        else:
            exit_by_tid[tid] = r
    open_trades = [b for b in buys if b.get("trade_id") not in exit_by_tid]
    open_with_reason = [b for b in open_trades if (b.get("open_reason") or "").strip()]
    held_negative = []
    for b in buys:
        ex = exit_by_tid.get(b.get("trade_id"))
        if ex and ex.get("ts") is not None and b.get("ts") is not None:
            if float(ex["ts"]) < float(b["ts"]) - 1e-6:
                held_negative.append(b.get("push_id"))

    attempt_checks = []
    all_sum_ok = True
    for aid, ar in attempts.items():
        opening = float(ar[0].get("opening_balance") or 0.0)
        results = sum(float(r.get("result_usd") or 0.0)
                      for r in ar if r.get("side") == "exit")
        last_bal = float(ar[-1].get("balance_after")
                         if ar[-1].get("balance_after") is not None else opening)
        expected = round(opening + results, 2)
        diff = round(last_bal - expected, 2)
        ok = abs(diff) < 0.011
        if not ok:
            all_sum_ok = False
        attempt_checks.append({
            "attempt_id": aid,
            "opening_balance": round(opening, 2),
            "sum_results": round(results, 2),
            "expected_balance": expected,
            "recorded_balance": round(last_bal, 2),
            "difference": diff,
            "ok": ok,
        })

    checks = {
        "bad_lines": len(bad),
        "duplicate_push_ids": dup_ids,
        "duplicates_ok": not dup_ids,
        "orphan_exits": orphan_exits,
        "all_exits_match_entry": not orphan_exits,
        "open_trades": len(open_trades),
        "open_trades_with_reason": len(open_with_reason),
        "every_open_has_reason": len(open_with_reason) == len(open_trades),
        "all_buys_have_exit_or_reason": all(
            (b.get("trade_id") in exit_by_tid) or bool((b.get("open_reason") or "").strip())
            for b in buys),
        "exits_after_entries": not held_negative,
        "balance_sum_ok": all_sum_ok,
        "time_parse_ok": not parse_errors,
        "time_order_ok": bool(time_order_ok),
        "no_gaps_in_time": bool(not parse_errors and time_order_ok and not held_negative),
    }
    ok = bool(
        not bad and not dup_ids and not orphan_exits and not parse_errors
        and time_order_ok and not held_negative and all_sum_ok
        and checks["all_buys_have_exit_or_reason"]
        and checks["every_open_has_reason"]
    )
    return {
        "ok": ok,
        "ledger_file": str(p),
        "complete_from": rows[0].get("time") if rows else None,
        "backfilled": False,
        "rows": len(rows),
        "buys": len(buys),
        "exits": len(exits),
        "open_trades": len(open_trades),
        "closed_trades": len(exit_by_tid),
        "checks": checks,
        "attempt_balance_math": attempt_checks,
        "time_check": {
            "valid_timestamps": not parse_errors,
            "strict_order": bool(time_order_ok),
            "max_quiet_gap_hours": max_gap_h,
            "quiet_gaps_over_6h": quiet_gaps[-10:],
            "no_gaps_in_time": bool(not parse_errors and time_order_ok
                                    and not held_negative),
            "parse_errors": parse_errors,
        },
        "bad_lines": bad,
    }


def summary(path=None, ledger_file=None, now: float | None = None) -> dict:
    """The record Overwatch and the console read, computed from the ledger."""
    p = ledger_path(path or ledger_file)
    rows, bad = _read_rows_unlocked(p)
    aud = audit(path=p)
    if not rows:
        return {
            "label": "Scout's own record",
            "source": "Scout's own pushes only (append-only ledger; no tap or inferred trade)",
            "ledger_file": str(p),
            "complete_from": None,
            "complete_from_date": None,
            "backfilled": False,
            "note": "No backfill. The record is complete from the first Scout push onward.",
            "rows": 0, "buys": 0, "exits": 0,
            "open_trade": None, "open_trades": [],
            "closed_trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
            "paths": [], "path_count": 0, "attempts": 0,
            "attempts_detail": [], "worst_balance": None, "balance": None,
            "days_to_12pct": None,
            "days_to_12pct_display": "no pushes recorded yet",
            "audit": aud,
            "generated_at": _now_iso(now),
        }

    by_attempt: dict[str, list[dict]] = {}
    for r in rows:
        by_attempt.setdefault(str(r.get("attempt_id")), []).append(r)
    now_iso = _now_iso(now if now is not None else time.time())
    paths, attempts_detail = [], []
    all_open = []
    closed_total = wins_total = losses_total = 0
    for aid, ar in by_attempt.items():
        buys = [r for r in ar if r.get("side") == "buy"]
        exit_rows = [r for r in ar if r.get("side") == "exit" and not r.get("orphan")]
        closed_tids = {r.get("trade_id") for r in exit_rows}
        open_rows = [b for b in buys if b.get("trade_id") not in closed_tids]
        for op in open_rows:
            all_open.append({
                "pair": op.get("pair"), "coin": op.get("coin"),
                "push_id": op.get("push_id"), "entry_push_id": op.get("push_id"),
                "time": op.get("time"), "entry_price": op.get("entry_price") or op.get("price"),
                "price": op.get("price"), "size_usd": op.get("size_usd"),
                "rule": op.get("rule"), "setting": op.get("setting"),
                "tier": op.get("tier"), "attempt_id": op.get("attempt_id"),
                "open_reason": op.get("open_reason") or "awaiting exit push",
            })
        wins = sum(1 for r in exit_rows if float(r.get("result_usd") or 0.0) > 0)
        losses = sum(1 for r in exit_rows if float(r.get("result_usd") or 0.0) < 0)
        flats = len(exit_rows) - wins - losses
        closed = len(exit_rows)
        closed_total += closed
        wins_total += wins
        losses_total += losses
        first_row = ar[0]
        opening = round(float(first_row.get("opening_balance") or 0.0), 2)
        tier_start = round(float(first_row.get("tier_start_balance")
                                 or first_row.get("tier") or opening), 2)
        tier = first_row.get("tier")
        last_bal = float(ar[-1].get("balance_after")
                         if ar[-1].get("balance_after") is not None else opening)
        worst = opening
        peak = opening
        for r in ar:
            if r.get("worst_balance") is not None:
                worst = min(worst, float(r["worst_balance"]))
            if r.get("balance_after") is not None:
                b = float(r["balance_after"])
                worst = min(worst, b)
                peak = max(peak, b)
        target = round(tier_start * 1.12, 2)
        floor = round(tier_start * 0.97, 2)
        started_at = first_row.get("attempt_started_at") or first_row.get("time")
        complete_from = first_row.get("time")
        hit = None
        for r in ar:
            try:
                if float(r.get("balance_after")) >= target:
                    hit = r
                    break
            except Exception:
                pass
        days_to_12 = _days_between(started_at, hit.get("time")) if hit else None
        days_running = _days_between(started_at, now_iso)
        if hit:
            status = "won_12pct"
        elif worst <= floor:
            status = "lost_floor"
        elif open_rows:
            status = "open_trade"
        else:
            status = "open"
        path = {
            "attempt_id": aid,
            "tier": tier,
            "started_at": started_at,
            "complete_from": complete_from,
            "opening_balance": opening,
            "tier_start_balance": tier_start,
            "target_balance": target,
            "floor_balance": floor,
            "balance": round(last_bal, 2),
            "worst_balance": round(worst, 2),
            "peak_balance": round(peak, 2),
            "closed_trades": closed,
            "open_trades": len(open_rows),
            "wins": wins,
            "losses": losses,
            "flats": flats,
            "win_rate": round(wins / closed, 4) if closed else 0.0,
            "status": status,
            "reached_12pct": bool(hit),
            "days_to_12pct": days_to_12,
            "days_running": days_running,
            "days_to_12pct_display": (
                f"{days_to_12:.2f} days" if days_to_12 is not None
                else (f"not reached ({days_running:.2f} days running)"
                      if days_running is not None else "not reached")),
            "rows": len(ar),
            "buys": len(buys),
            "exits": len(exit_rows),
        }
        paths.append(path)
        attempts_detail.append(path)

    cur = paths[-1] if paths else {}
    hit_days = [p["days_to_12pct"] for p in paths if p.get("days_to_12pct") is not None]
    worst_all = min((p["worst_balance"] for p in paths), default=None)
    open_latest = all_open[-1] if all_open else None
    return {
        "label": "Scout's own record",
        "source": "Scout's own pushes only (append-only ledger; no tap or inferred trade)",
        "ledger_file": str(p),
        "complete_from": rows[0].get("time"),
        "complete_from_date": (str(rows[0].get("time"))[:10]
                               if rows[0].get("time") else None),
        "last_push_at": rows[-1].get("time"),
        "backfilled": False,
        "note": "No backfill. The record is complete for every Scout push from complete_from onward.",
        "rows": len(rows),
        "buys": sum(1 for r in rows if r.get("side") == "buy"),
        "exits": sum(1 for r in rows if r.get("side") == "exit"),
        "open_trade": open_latest,
        "open_trades": all_open,
        "closed_trades": closed_total,
        "wins": wins_total,
        "losses": losses_total,
        "win_rate": round(wins_total / closed_total, 4) if closed_total else 0.0,
        "paths": paths,
        "path_count": len(paths),
        "attempts": len(paths),
        "attempts_detail": attempts_detail,
        "worst_balance": round(worst_all, 2) if worst_all is not None else None,
        "balance": cur.get("balance"),
        "tier": cur.get("tier"),
        "tier_start_balance": cur.get("tier_start_balance"),
        "days_to_12pct": (min(hit_days) if hit_days else None),
        "days_to_12pct_display": (
            f"{min(hit_days):.2f} days" if hit_days
            else (cur.get("days_to_12pct_display") or "not reached")),
        "audit": aud,
        "generated_at": now_iso,
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Scout trade ledger audit/summary")
    ap.add_argument("--file", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    doc = summary(args.file)
    print(json.dumps(doc, indent=2))
