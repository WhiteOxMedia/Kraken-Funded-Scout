"""Read-only whale flag readout for the 54 contest coins.

Reads whale_data/whale_flags.json, which whale_recorder.py updates every two
seconds. It prints, for each coin, the current UTC minute's traded USD volume
against that coin's own average over the last 60 completed minutes.

No trading logic, no network calls, no order code. Only stdlib.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

BASELINE_MINUTES = 60
MIN_BASELINE_MINUTES = 10
MIN_ELAPSED_S = 10.0
WHALE_MULT = 2.0
DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "whale_data"


def data_dir_from_env(cli_value: str | None = None) -> Path:
    if cli_value:
        return Path(cli_value)
    env = os.environ.get("WHALE_DATA_DIR")
    return Path(env) if env else DEFAULT_DATA_DIR


def utc_iso(epoch: float) -> str:
    return datetime.fromtimestamp(float(epoch), timezone.utc).isoformat(
        timespec="microseconds").replace("+00:00", "Z")


def minute_epoch(epoch: float) -> int:
    return int(float(epoch) // 60) * 60


def minute_key_from_epoch(epoch: float) -> str:
    return datetime.fromtimestamp(minute_epoch(epoch), timezone.utc).strftime(
        "%Y-%m-%dT%H:%MZ")


def parse_utc(text: str) -> float:
    value = str(text).strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def load_baselines(data_dir: Path, now_epoch: float, pairs=None,
                   lookback_minutes: int = BASELINE_MINUTES) -> dict:
    """Load completed per-minute volume rows for the last N minutes.

    Returns {pair: deque[(minute, volume_usd), ...]} in minute order.
    Missing minutes are skipped, so a restart does not invent fake history.
    """
    data_dir = Path(data_dir)
    cur = minute_epoch(now_epoch)
    start = cur - lookback_minutes * 60
    end = cur
    days = set()
    t = start
    while t < end:
        days.add(datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"))
        t += 60
    per_pair: dict[str, dict[str, float]] = {}
    wanted = set(pairs) if pairs else None
    for day in sorted(days):
        path = data_dir / f"whale_minutes_{day}.jsonl"
        if not path.is_file():
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        row = json.loads(line)
                        minute = str(row.get("minute") or "")
                        pair = str(row.get("pair") or "")
                        if not minute or not pair:
                            continue
                        if wanted is not None and pair not in wanted:
                            continue
                        me = parse_utc(minute)
                        if me < start or me >= end:
                            continue
                        vol = float(row.get("volume_usd") or 0.0)
                    except (ValueError, TypeError, json.JSONDecodeError):
                        continue
                    per_pair.setdefault(pair, {})[minute] = vol
        except OSError:
            continue
    out: dict[str, deque] = {}
    names = list(pairs) if pairs else sorted(per_pair)
    for pair in names:
        rows = sorted((per_pair.get(pair) or {}).items())
        out[pair] = deque(rows[-lookback_minutes:], maxlen=lookback_minutes)
    return out


def compute_readout(pairs, current_volume_usd: dict, current_trades: dict,
                    baselines: dict, now_epoch: float,
                    whale_mult: float = WHALE_MULT,
                    min_baseline: int = MIN_BASELINE_MINUTES,
                    min_elapsed_s: float = MIN_ELAPSED_S) -> dict:
    """Compare each coin's current-minute volume with its own recent average.

    A WHALE flag needs at least min_baseline completed minutes in the baseline,
    at least min_elapsed_s into the minute, and a projected full-minute volume
    >= whale_mult times the coin's own average.
    """
    cur = minute_epoch(now_epoch)
    elapsed = max(0.0, float(now_epoch) - cur)
    rows = []
    for pair in pairs:
        hist = [float(v) for _m, v in list(baselines.get(pair) or [])][-BASELINE_MINUTES:]
        n = len(hist)
        avg = sum(hist) / n if n else 0.0
        vol = float((current_volume_usd or {}).get(pair) or 0.0)
        trades = int((current_trades or {}).get(pair) or 0)
        if n and avg > 0:
            now_x = vol / avg
            proj_x = (vol / max(elapsed, 1.0) * 60.0) / avg
        else:
            now_x = None
            proj_x = None
        ready = n >= min_baseline and avg > 0 and elapsed >= min_elapsed_s
        flag = "WHALE" if (ready and proj_x is not None
                           and proj_x >= whale_mult) else ""
        rows.append({
            "pair": pair,
            "now_usd": round(vol, 2),
            "avg_usd": round(avg, 2),
            "baseline_n": n,
            "trades": trades,
            "now_x": round(now_x, 3) if now_x is not None else None,
            "proj_x": round(proj_x, 3) if proj_x is not None else None,
            "flag": flag,
        })
    rows.sort(key=lambda r: (
        r["proj_x"] if r["proj_x"] is not None else -1.0,
        r["now_x"] if r["now_x"] is not None else -1.0,
        r["pair"]), reverse=True)
    whales = [r for r in rows if r["flag"] == "WHALE"]
    return {
        "generated_at": utc_iso(now_epoch),
        "minute": minute_key_from_epoch(now_epoch),
        "elapsed_s": round(elapsed, 1),
        "baseline_minutes": BASELINE_MINUTES,
        "min_baseline": min_baseline,
        "min_elapsed_s": min_elapsed_s,
        "threshold_x": whale_mult,
        "whales": len(whales),
        "warming": sum(1 for r in rows if r["baseline_n"] < min_baseline),
        "coins": rows,
    }


def render_table(doc: dict, top: int = 0) -> str:
    rows = list(doc.get("coins") or [])
    if top and top > 0:
        rows = rows[:top]
    lines = [
        (f"Whale readout {doc.get('minute', '?')} UTC "
         f"(+{float(doc.get('elapsed_s') or 0):.0f}s) | "
         f"own average: last {doc.get('baseline_minutes', BASELINE_MINUTES)} min, "
         f"min {doc.get('min_baseline', MIN_BASELINE_MINUTES)} | "
         f"WHALE >= {float(doc.get('threshold_x') or WHALE_MULT):.1f}x projected"),
        f"{'Coin':<12}{'Now $':>12}{'Avg $':>12}{'Now x':>9}{'Proj x':>9}"
        f"{'Trades':>8}  Flag",
        "-" * 76,
    ]
    for r in rows:
        now_x = "-" if r.get("now_x") is None else f"{float(r['now_x']):.2f}x"
        proj_x = "-" if r.get("proj_x") is None else f"{float(r['proj_x']):.2f}x"
        flag = r.get("flag") or ("" if r.get("baseline_n", 0) >= doc.get(
            "min_baseline", MIN_BASELINE_MINUTES) else "warming")
        lines.append(
            f"{str(r.get('pair', '')):<12}"
            f"{float(r.get('now_usd') or 0):>12,.2f}"
            f"{float(r.get('avg_usd') or 0):>12,.2f}"
            f"{now_x:>9}{proj_x:>9}{int(r.get('trades') or 0):>8}  {flag}")
    lines.append(
        f"WHALE flags: {doc.get('whales', 0)} / {len(doc.get('coins') or [])} "
        f"(warming {doc.get('warming', 0)})")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Read the read-only whale flag readout.")
    ap.add_argument("--data-dir", default="",
                    help="default: WHALE_DATA_DIR or ./whale_data")
    ap.add_argument("--top", type=int, default=0,
                    help="show only the top N rows (0 = all 54)")
    ap.add_argument("--json", action="store_true", help="print JSON")
    args = ap.parse_args(argv)
    data_dir = data_dir_from_env(args.data_dir or None)
    path = data_dir / "whale_flags.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print(f"No whale readout yet at {path}. Is whale_recorder running?")
        return 1
    if args.json:
        print(json.dumps(doc, indent=2))
        return 0
    print(render_table(doc, top=args.top))
    try:
        age = time.time() - parse_utc(doc.get("generated_at") or "")
        if age > 60:
            print(f"NOTE: readout is {age:.0f}s old; recorder may be down.")
    except (ValueError, TypeError):
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
