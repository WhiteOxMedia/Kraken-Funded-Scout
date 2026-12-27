"""Score contest result files written by race_unseen_offsets.py.

Reads contest_results.jsonl (one result per line) and writes
contest_score.json. A row passes the 75% bar only when it has at least one
winning path and its closed-trade win rate is above 0.75. The score is a
measurement; it does not write the active setting.
"""
import argparse
import json
import sys
from pathlib import Path
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))
import funded_score as _fs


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
    principal = float(doc.get("principal") or a.get("principal") or 0.0)
    starts_n = len(doc.get("starts") or []) or int(a.get("starts") or 0)
    fees = _fs.entry_fee_usd(principal) * max(0, starts_n) if principal else 0.0
    net_paid = float(a.get("dollars_paid_net") or a.get("net_paychecks_usd") or 0.0)
    return {
        "job_id": doc.get("job_id"),
        "shard": doc.get("shard"),
        "tier": doc.get("tier"),
        "coin_rule": doc.get("coin_rule") or key,
        "coin": doc.get("full_leader") if key == "learned_leader" else doc.get("recent_leader"),
        "starts": starts_n,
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
        # Funded-paycheck rank fields (contest pass is only a prerequisite).
        "principal": principal,
        "contest_passes": wins,
        "contest_pass_eligible": bool(wins > 0),
        "lifetime_net_paychecks_usd": round(net_paid - fees, 2),
        "paychecks": int(a.get("paychecks") or 0),
        "net_paychecks_usd": round(net_paid, 2),
        "entry_fees_usd": round(fees, 2),
        "accounts_streak_ge2": int(a.get("accounts_streak_ge2") or 0),
        "longest_streak": int(a.get("longest_streak") or 0),
        "floor_survival_rate": round(1.0 - (int(floor_hits or 0) / max(1, paths)), 6),
        "post_payout_buffer_pct_principal": float(a.get("post_payout_buffer_pct_principal") or 0.0),
        "median_days_to_first_paycheck": a.get("median_days_to_first_paycheck"),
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
    rows.sort(key=lambda r: _fs.score_key(r), reverse=True)
    out = {
        "format": "scout_contest_score_v1",
        "at": datetime.now(timezone.utc).isoformat(),
        "source": str(src),
        "bar": "contest pass prerequisite; rank by net funded paychecks after entry fees, 2+ win streak accounts, floor survival, post-payout buffer (chronological only)",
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
