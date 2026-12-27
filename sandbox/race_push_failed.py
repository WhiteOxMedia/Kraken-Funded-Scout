"""Write every failed push signal of a chosen row, per coin and with timing."""
import json
from pathlib import Path
import numpy as np
import race_push as rp
from race_grid import COINS, TIERS

ROOT = Path(__file__).resolve().parent


def main():
    rows = []
    for line in (ROOT / "race_push_results.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        if "tier_1k" in r:
            rows.append(r)
    rows.sort(key=lambda r: -sum(r.get(f"tier_{t}", {}).get("pass_n", 0) for t in TIERS))
    if not rows:
        print("no rows")
        return
    best = rows[0]
    cfg = rp.decode(best["row_index"])
    D = rp._init()
    tier = "1k"
    trades = rp.make_trades(D, cfg["watch"], cfg["watch_params"], cfg["window"],
                            cfg["push_usd"], cfg["stop_offset"],
                            cfg["trail_kind"], cfg["trail_value"], tier)
    cut = cfg["cut_usd"] * (TIERS[tier]["slot"] / 1000.0)
    n = 0
    with (ROOT / "racer_failed_signals.jsonl").open("w", encoding="utf-8") as f:
        for c in COINS:
            for tr in trades[c]:
                if tr["peak_net"] < cut and tr["kind"] in ("stop", "trail"):
                    rec = {
                        "tier": tier, "coin": c,
                        "signal_hour": int((tr["signal_t"] % 1440) // 60),
                        "push_hour": int((tr["push_t"] % 1440) // 60),
                        "minutes_after_signal": int(tr["exit_t"] - tr["signal_t"]),
                        "minutes_after_push": int(tr["exit_t"] - tr["push_t"]),
                        "peak_net": round(float(tr["peak_net"]), 4),
                        "net": round(float(tr["net"]), 4),
                        "exit_kind": tr["kind"],
                        "rule_row": best["row_index"],
                    }
                    f.write(json.dumps(rec) + "\n"); n += 1
    print("wrote", n, "failed signal records for row", best["row_index"])


if __name__ == "__main__":
    main()
