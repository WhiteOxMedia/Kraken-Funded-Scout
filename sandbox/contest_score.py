"""Score contest result files written by race_unseen_offsets.py.

Reads contest_results.jsonl (one result per line) and writes
contest_score.json. A row passes the 75% bar only when it has at least one
winning path and its closed-trade win rate is above 0.75. The score is a
measurement; it does not write the active setting.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _primary(doc):
    results = doc.get("results") or {}
    for key in ("learned_leader", "recent_leader", "random_control"):
        if key in results:
            return key, results[key]
    return None, None


def score_doc(doc):
    key, result = _primary(doc)
    if not result:
        return None
    a = result.get("aggregate") or {}
    trades = int(a.get("trades") or a.get("trades_full") or 0)
    trade_wins = int(a.get("wins_trades") or a.get("trade_wins") or 0)
    wr = float(a.get("win_rate") or a.get("trade_win_rate") or 0.0)
    if not wr and trades:
        wr = trade_wins / trades
    wins = int(a.get("wins") or 0)
    losses = int(a.get("losses") or 0)
    paths = int(a.get("paths") or a.get("attempts") or 0)
    floor_hits = a.get("floor_hits")
    if floor_hits is None:
        floor_hits = max(0, losses - int(a.get("early_stops") or 0))
    return {
        "job_id": doc.get("job_id"),
        "shard": doc.get("shard"),
        "tier": doc.get("tier"),
        "coin_rule": doc.get("coin_rule") or key,
        "coin": doc.get("full_leader") if key == "learned_leader" else doc.get("recent_leader"),
        "starts": len(doc.get("starts") or []),
        "paths": paths,
        "wins": wins,
        "losses": losses,
        "floor_hits": int(floor_hits or 0),
        "trades": trades,
        "trade_wins": trade_wins,
        "trade_win_rate": round(wr, 4),
        "win_rate": round(wr, 4),
        "path_win_rate": round(float(a.get("path_win_rate") or 0.0), 4),
        "worst_winning_path": a.get("worst_winning_path"),
        "days_per_win_mean": a.get("days_per_win_mean"),
        "worst_bal": a.get("worst_bal"),
        "pass_75": bool(wins > 0 and wr > 0.75),
        "source": doc.get("format"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="contest_results.jsonl")
    ap.add_argument("--out", default="contest_score.json")
    args = ap.parse_args()
    src = Path(args.file)
    if not src.is_absolute():
        src = ROOT / src
    rows = []
    if src.exists():
        for line in src.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                doc = json.loads(line)
            except Exception:
                continue
            row = score_doc(doc)
            if row:
                rows.append(row)
    rows.sort(key=lambda r: (r["pass_75"], r["trade_win_rate"],
                             r["path_win_rate"], r["wins"], -r["floor_hits"]),
              reverse=True)
    out = {
        "format": "scout_contest_score_v1",
        "at": datetime.now(timezone.utc).isoformat(),
        "source": str(src),
        "bar": "closed-trade win rate > 0.75 and at least one winning path",
        "rows": rows,
        "best": rows[0] if rows else None,
    }
    dst = Path(args.out)
    if not dst.is_absolute():
        dst = ROOT / dst
    dst.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({"rows": len(rows), "best": out["best"]}, indent=2))
    print(f"wrote {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
