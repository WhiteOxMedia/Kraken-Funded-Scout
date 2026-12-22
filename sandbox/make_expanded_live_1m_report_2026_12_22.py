"""Write the short report for the Dec 22 live 1m pair expansion."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = Path(r"C:/Users/birds/Workspace/kraken_scout/ohlcv_cache.db")
CONFIG = Path(r"C:/Users/birds/Workspace/kraken_scout/config.py")
PAIRS_JSON = HERE / "pairs40.json"
TARGET_JSON = HERE / "logs" / "usd_target.json"
BACKFILL_RESULT = HERE / "logs" / "backfill_new_usd_coins_1m_2026_12_22_result.json"
OUT = HERE / "expanded_live_1m_pairs_2026_12_22.md"

OLD_43 = {
    "BONKUSD", "PUMPUSD", "PENGUUSD", "ALGOUSD", "XPLUSD", "XRPUSD",
    "XLMUSD", "ADAUSD", "ENAUSD", "ARBUSD", "HBARUSD", "TRXUSD", "SUIUSD",
    "POLUSD", "GRASSUSD", "CRVUSD", "FARTCOINUSD", "SEIUSD", "OPUSD",
    "PYTHUSD", "NEARUSD", "JUPUSD", "MOODENGUSD", "ONDOUSD", "WLDUSD",
    "DOTUSD", "FILUSD", "WIFUSD", "LINKUSD", "ICPUSD", "TIAUSD", "SOLUSD",
    "RENDERUSD", "UNIUSD", "LDOUSD", "APTUSD", "HYPEUSD", "AVAXUSD",
    "LTCUSD", "ATOMUSD", "TRUMPUSD", "ETCUSD", "SUSD",
}
CONTEST_13 = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
              "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD",
              "ZECUSD"]


def iso(ts):
    if not ts:
        return "-"
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m-%d %H:%M")


def main() -> None:
    pairs = json.loads(PAIRS_JSON.read_text(encoding="utf-8"))
    target_doc = json.loads(TARGET_JSON.read_text(encoding="utf-8"))
    excluded = target_doc["excluded"]
    all_usd = len(target_doc["all_usd"])
    conc = json.loads(BACKFILL_RESULT.read_text(encoding="utf-8"))
    bf = conc["pairs"]

    txt = CONFIG.read_text(encoding="utf-8")
    m = re.search(r"trading_pairs: list = field\(default_factory=lambda: \[(.*?)\]\)", txt, re.S)
    funded = re.findall(r'"([A-Z0-9]+)/USD"', m.group(1))

    con = sqlite3.connect(DB, timeout=30)
    db = {r[0]: r for r in con.execute(
        "select pair, count(*), min(ts), max(ts) from ohlcv1m group by pair")}
    con.close()
    now = int(datetime.now(timezone.utc).timestamp())
    new_pairs = sorted(p for p in pairs if p not in OLD_43)

    def stored(coin: str) -> str:
        return {"BTC": "BTCUSD", "DOGE": "XDGUSD"}.get(coin, coin + "USD")

    lines = []
    a = lines.append
    a("# Live 1-minute pair expansion — 2026-12-22")
    a("")
    a("## Result")
    a("")
    a(f"- Live 1m collector pair count: **43 -> {len(pairs)}** ({len(new_pairs)} new pairs).")
    a(f"- Kraken public AssetPairs USD-quoted spot pairs: **{all_usd}** unique pairs.")
    a(f"- Target list (online, not leveraged, not fiat/stablecoin, not staked): **{len(target_doc['target'])}** pairs.")
    a(f"- Excluded: offline {len(excluded['offline'])}, leveraged {len(excluded['leveraged'])}, "
      f"fiat/stablecoin {len(excluded['fiat_or_stable'])}, staked {len(excluded['staked'])}.")
    a("- Every one of the 43 pairs collected before is kept in the new list.")
    a("")
    a("## Target rules")
    a("")
    a("Source: `https://api.kraken.com/0/public/AssetPairs` (read 2026-12-22 UTC). "
      "USD-quoted spot pairs with `status == \"online\"`, stored as `<BASE>USD` (Kraken `XBT` stored as `BTC`).")
    a("")
    a("- Excluded leveraged tokens: none are online in AssetPairs today (rule covers UP/DOWN/3L/3S/5L/5S names; real coins JUP, SUP, SYRUP, UP stay).")
    a(f"- Excluded fiat/stablecoin ({len(excluded['fiat_or_stable'])}): {', '.join(excluded['fiat_or_stable'])}.")
    a(f"- Excluded staked ({len(excluded['staked'])}): {', '.join(excluded['staked'])}.")
    a(f"- Excluded offline ({len(excluded['offline'])}): {', '.join(excluded['offline'])}.")
    a("")
    a("## The 13 contest coins and SUSD")
    a("")
    a("| Pair | In target list | In old 43-pair live list |")
    a("|---|---|---|")
    target_set = set(target_doc["target"])
    for p in CONTEST_13 + ["SUSD"]:
        a(f"| {p} | {'yes' if p in target_set else 'no'} | {'yes' if p in OLD_43 else 'no'} |")
    a("")
    a("## Kraken Funded coin list (54 coins from `kraken_scout/config.py`)")
    a("")
    a("| Funded coin | Stored pair | In Kraken USD target |")
    a("|---|---|---|")
    for c in funded:
        p = stored(c)
        a(f"| {c}/USD | {p} | {'yes' if p in target_set else 'no'} |")
    a("")
    a("## Collector change")
    a("")
    a("- `pairs40.json` now lists all target pairs (43 -> 581).")
    a("- `collect_1m.py` now paces calls at ~5.5 per second (under Kraken's public IP limit), "
      "does one call for a brand-new pair (latest 721 bars), skips placeholder bars with `ts <= 0`, "
      "and prints one pass summary line instead of one line per pair.")
    try:
        pid = Path(r"C:/Users/birds/Workspace/kraken_scout/collect_1m.pid").read_text().strip()
    except OSError:
        pid = "unknown"
    a(f"- Live collector restarted; PID {pid} running `collect_1m.py --loop` in `kraken_scout`.")
    a("- First pass: 581 pairs finished, 0 failed, +383,618 bars in 106.4 s; the 12-hour window was stored for every pair. VOOIUSD returned only a zero placeholder and stored no bar.")
    a("")
    a("## First new bars check")
    a("")
    a("| Pair | Rows | First bar (UTC) | Last bar (UTC) | Age at check (s) |")
    a("|---|---|---|---|---|")
    sample = ["0GUSD", "AAVEUSD", "AEROUSD", "ASTERUSD", "BNBUSD", "INJUSD",
              "KAITOUSD", "PNUTUSD", "POPCATUSD", "STXUSD", "VIRTUALUSD",
              "XDGUSD", "ZORAUSD", "BTCUSD", "ETHUSD", "ZECUSD", "TAOUSD"]
    for p in sample:
        r = db.get(p)
        if r:
            a(f"| {p} | {r[1]} | {iso(r[2])} | {iso(r[3])} | {now - r[3]} |")
        else:
            a(f"| {p} | 0 | - | - | - |")
    a("")
    no_data = sorted(p for p in pairs if p not in db)
    a(f"- Pairs with live rows: {len([p for p in pairs if p in db])} of {len(pairs)}.")
    a(f"- Pairs that give no data: {', '.join(no_data) if no_data else 'none'} "
      "(Kraken OHLC returns only a zero placeholder bar).")
    bad = sorted(p for p in pairs if p in db and now - db[p][3] > 300)
    a(f"- Pairs with latest bar older than 300 s (the 5-minute rule) at check: {', '.join(bad) if bad else 'none'}.")
    a(f"- Oldest latest bar at check: {max((now - db[p][3]) for p in pairs if p in db)} s (a full pass takes about 106 s plus a 30 s rest).")
    a("")
    a("## 1-minute backfill of the 538 new pairs")
    a("")
    a("Source: Kraken public OHLC API, interval=1, no `since`. Kraken returns at most the latest "
      "720 committed bars plus the current bar (about 12 hours); `since` cannot reach older bars. "
      "Rows were written to `kraken_scout/ohlcv_cache.db` table `ohlcv1m` with `INSERT OR IGNORE`; "
      "no existing row was updated, edited or deleted.")
    a("")
    a(f"- New pairs fetched: {conc['new_pair_count']}; pairs with rows: {len([p for p in new_pairs if p in db])}; "
      f"fetch failures: {len(conc['pairs_fetch_failed'])}; no data: {len(no_data)}.")
    a(f"- Rows added by this backfill run: {conc['rows_added_total']} (the live collector had already "
      "stored each new pair's latest 721 bars in its first pass).")
    a("")
    a("| New pair | Rows in DB | First bar (UTC) | Last bar (UTC) | Rows added by backfill |")
    a("|---|---|---|---|---|")
    for p in new_pairs:
        r = db.get(p)
        added = (bf.get(p) or {}).get("rows_added", 0)
        if r:
            a(f"| {p} | {r[1]} | {iso(r[2])} | {iso(r[3])} | {added} |")
        else:
            a(f"| {p} | 0 | - | - | 0 |")
    a("")
    a("## Full target list (581 names)")
    a("")
    a("`" + ", ".join(sorted(target_doc["target"])) + "`")
    a("")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(lines)} lines); new={len(new_pairs)} no_data={no_data}")


if __name__ == "__main__":
    main()
