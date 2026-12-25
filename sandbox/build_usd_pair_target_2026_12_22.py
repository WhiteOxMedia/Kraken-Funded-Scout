"""Build the live 1-minute pair target list from Kraken's public AssetPairs API.

Target = every USD-quoted spot pair with status online, excluding:
  * leveraged tokens (UP / DOWN / 3L / 3S / 5L / 5S tokens such as XBTUP,
    ETHDOWN; real coins like JUP, SUP, SYRUP and UP are kept);
  * fiat pairs and fiat-pegged / tokenized-fiat stablecoins (EUR, GBP, AUD,
    USDC, USDT, DAI, EURC, TGBP, ...);
  * staked variants (liquid-staking wrappers such as JITOSOL, MSOL, LSETH,
    METH, CMETH, and staking tickers with a digit or dot suffix).

The stored pair name follows the existing store convention: base + USD, with
Kraken's XBT mapped to BTC (XBT/USD -> BTCUSD).

Read-only by default.  --write-pairs updates the pairs40.json file given.
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request
from pathlib import Path

API = "https://api.kraken.com/0/public/AssetPairs"

# Fiat currencies and tokenized-fiat / fiat-pegged stablecoins.
FIAT_OR_STABLE = {
    # plain fiat
    "USD", "EUR", "GBP", "AUD", "CAD", "CHF", "JPY", "CNH", "CNY", "HKD",
    "SGD", "NZD", "SEK", "NOK", "DKK", "PLN", "MXN", "BRL", "ZAR", "INR",
    "KRW", "TRY", "RUB", "AED", "ARS", "CLP", "COP", "CZK", "HUF", "IDR",
    "ILS", "MYR", "PHP", "RON", "SAR", "THB", "TWD", "UAH", "VND",
    # tokenized fiat
    "AUDX", "BRL1", "CAD1", "EUR1", "GBP1", "JPY1", "MXN1", "USD1",
    "EURC", "EURCV", "EUROP", "EURQ", "EURR", "MXNB", "QCAD", "TGBP",
    "ZCHF", "USDR",
    # USD-pegged stablecoins (SUSD is S/USD, the Sonic contest coin, not one)
    "DAI", "GUSD", "TUSD", "FDUSD", "PYUSD", "RLUSD", "OUSD", "AUSD",
    "USDC", "USDT", "USDD", "USDE", "USDG", "USDGO", "USDPT", "USDQ",
    "USDS", "USDSM", "USDSUI", "USDUC", "USAT", "USTABLES", "STUSD",
    "REUSD", "MIM", "HONEY", "USDSM", "USDP",
}

# Liquid-staking wrappers and staked tickers (not base coins).
STAKED_BASES = {"JITOSOL", "MSOL", "LSETH", "METH", "CMETH", "STETH",
                "WSTETH", "RETH", "CBETH", "SOLV"}

# Real tickers that happen to end in UP.
NOT_LEVERAGED = {"JUP", "SUP", "SYRUP", "UP"}


def is_leveraged(base: str) -> bool:
    if base in NOT_LEVERAGED:
        return False
    if re.search(r"(UP|DOWN|3L|3S|5L|5S)$", base):
        return True
    return False


def is_staked(base: str) -> bool:
    if base in STAKED_BASES:
        return True
    if "." in base:
        return True
    # Staking tickers carry a trailing digit (ETH2, SOL2, ...); real tickers
    # with digits are kept unless they look like a staked wrapper.
    if re.search(r"(ETH|SOL|DOT|ADA|ATOM|MATIC|AVAX)2$", base):
        return True
    return False


def fetch_pairs() -> dict:
    req = urllib.request.Request(API, headers={"User-Agent": "kraken-scout/1m-target"})
    with urllib.request.urlopen(req, timeout=30) as r:
        doc = json.loads(r.read().decode())
    if doc.get("error"):
        raise RuntimeError(doc["error"])
    return doc["result"]


def stored_name(base: str) -> str:
    if base == "XBT":
        return "BTCUSD"
    return base + "USD"


def build_target() -> tuple[list[str], dict]:
    raw = fetch_pairs()
    all_usd = []
    kept = []
    excluded = {
        "offline": [], "leveraged": [], "fiat_or_stable": [], "staked": [],
    }
    seen = set()
    for key, info in raw.items():
        ws = (info.get("wsname") or "")
        if not ws.endswith("/USD"):
            continue
        base = ws.split("/")[0]
        stored = stored_name(base)
        if stored in seen and stored not in kept and stored not in (
                excluded["offline"] + excluded["leveraged"] + excluded["fiat_or_stable"] + excluded["staked"]):
            continue
        seen.add(stored)
        all_usd.append(stored)
        if info.get("status") != "online":
            excluded["offline"].append(stored)
            continue
        if base.upper() in FIAT_OR_STABLE or base.endswith("USD"):
            excluded["fiat_or_stable"].append(stored)
            continue
        if is_leveraged(base):
            excluded["leveraged"].append(stored)
            continue
        if is_staked(base):
            excluded["staked"].append(stored)
            continue
        kept.append(stored)
    kept = sorted(set(kept))
    for k in excluded:
        excluded[k] = sorted(set(excluded[k]))
    return kept, {"raw": raw, "all_usd": sorted(set(all_usd)), "excluded": excluded}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-pairs", default=None)
    ap.add_argument("--json-out", default=None)
    a = ap.parse_args()
    target, meta = build_target()
    print(f"all unique USD pairs in AssetPairs: {len(meta['all_usd'])}")
    for k, v in meta["excluded"].items():
        print(f"excluded {k}: {len(v)}: {v}")
    print(f"TARGET COUNT: {len(target)}")
    print("TARGET LIST:")
    print(json.dumps(target))
    if a.json_out:
        Path(a.json_out).write_text(json.dumps({
            "target": target,
            "excluded": meta["excluded"],
            "all_usd": meta["all_usd"],
        }, indent=1), encoding="utf-8")
    if a.write_pairs:
        p = Path(a.write_pairs)
        p.write_text(json.dumps(target), encoding="utf-8")
        print(f"wrote {a.write_pairs}: {len(target)} pairs")


if __name__ == "__main__":
    main()
