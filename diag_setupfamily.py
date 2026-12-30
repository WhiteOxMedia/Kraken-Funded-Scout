"""diag_setupfamily.py — EXPECTANCY BY SETUP FAMILY (Nov 6).

WHY THIS EXISTS: the Nov 6 study had to reconstruct every trade's family
by joining closes to popup TEXT (pair + entry time) and parsing lines like
"TIDE: OUT 41%" / "CLIMB-OUT FAIL: ...". 2,597 of 2,666 closes matched —
69 rows were unmeasurable, and every future re-run would pay the same
join-and-parse tax. The scanner now stamps the family at fire time
(_setup_tags -> the watch row -> the close's "setup" key), so the study is
a group-by on the ledger itself.

WHAT IT ANSWERS (the fifth directive): which setup family is positive
after fees? Fees are already inside pnl_net (the 0.08% RT cost), so a
positive expectancy here is net of cost.

Reading the report:
  n        closes in the family (small n is noise — the verdict bar is 40)
  win%     share of net-positive closes
  net      summed pnl_net (USD)
  exp      net / n (the number the risk budget is paid from)
  PF       gross win / gross loss
  untagged rows stay their own bucket: never silently dropped, never
  folded into a family they might not belong to.

Hermetic: TRADES_FILE is a module constant the suite rebinds.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

TRADES_FILE = Path(__file__).parent / "contest_trades.jsonl"
OUT = Path(__file__).parent / "_setupfamily.txt"
MIN_N = 40          # the verdict bar: below this a family is a story, not a sample


def _read_jsonl(path: Path) -> list[dict]:
    """Every parseable dict row; junk lines never kill the tail."""
    rows = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    rows.append(rec)
    except OSError:
        return []
    return rows


def _family(rec: dict) -> str:
    """The ledger's own family key — same shape as background_scanner's
    _setup_family, reimplemented here so the study runs with no scanner
    import (a report must never need the engine to boot)."""
    tags = rec.get("setup")
    if not isinstance(tags, dict) or not tags:
        return "untagged"
    fam = "/".join([str(tags.get("route") or "?"),
                    str(tags.get("tide") or "?"),
                    "climb:" + str(tags.get("climb") or "?")])
    if tags.get("min_size"):
        fam += "/MIN"
    return fam


def _pf(net_wins: float, net_losses: float) -> str:
    if net_losses <= 0:
        return "inf" if net_wins > 0 else "—"
    return f"{net_wins / net_losses:.2f}"


def _table(groups: dict[str, list[dict]], label: str) -> list[str]:
    lines = [f"{label:<44} {'n':>5} {'win%':>5} {'net':>10} {'exp':>7} {'PF':>6}"]
    lines.append("-" * len(lines[0]))
    for fam in sorted(groups, key=lambda k: -sum(
            float(r.get("pnl_net") or 0.0) for r in groups[k])):
        rows = groups[fam]
        nets = [float(r.get("pnl_net") or 0.0) for r in rows]
        n = len(nets)
        net = sum(nets)
        wins = sum(1 for x in nets if x > 0)
        gross_win = sum(x for x in nets if x > 0)
        gross_loss = -sum(x for x in nets if x < 0)
        lines.append(f"{fam:<44} {n:>5} {100.0 * wins / n:>4.0f}% "
                     f"{net:>10.2f} {net / n:>7.2f} {_pf(gross_win, gross_loss):>6}")
    lines.append("")
    return lines


def run_study(trades_path: Path | None = None) -> list[str]:
    """Group the ledger by fire-time family. Returns the report lines."""
    path = Path(trades_path) if trades_path else TRADES_FILE
    rows = _read_jsonl(path)
    lines: list[str] = []
    lines.append("SETUP-FAMILY EXPECTANCY (net of the 0.08% RT cost)")
    lines.append(f"ledger: {path}")
    lines.append(f"closes: {len(rows)}")
    if not rows:
        lines.append("")
        lines.append("no closes yet — the stamp lands on the next fire.")
        return lines

    families: dict[str, list[dict]] = {}
    routes: dict[str, list[dict]] = {}
    for rec in rows:
        families.setdefault(_family(rec), []).append(rec)
        tags = rec.get("setup") if isinstance(rec.get("setup"), dict) else {}
        routes.setdefault(str(tags.get("route") or "untagged"), []).append(rec)

    lines.append("")
    lines.extend(_table(families, "FAMILY (route/tide/climb[/MIN])"))
    lines.extend(_table(routes, "ROUTE"))

    tagged = len(rows) - len(families.get("untagged", []))
    lines.append(f"tagged: {tagged}/{len(rows)} "
                 f"({100.0 * tagged / len(rows):.0f}%)")

    # the honest verdict: is any family a SAMPLE that pays? (n >= MIN_N)
    paying = [fam for fam, rs in families.items()
              if fam != "untagged" and len(rs) >= MIN_N
              and sum(float(r.get("pnl_net") or 0.0) for r in rs) > 0]
    lines.append("")
    if paying:
        lines.append("VERDICT: paying families at n >= %d — %s"
                     % (MIN_N, ", ".join(sorted(paying))))
    else:
        lines.append("VERDICT: no family pays at n >= %d — the funnel has no "
                     "measurable edge yet (keep cutting, do not calibrate)."
                     % MIN_N)
    return lines


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else TRADES_FILE
    lines = run_study(path)
    report = "\n".join(lines)
    print(report)
    try:
        OUT.write_text(report + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"(report write failed: {exc})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
