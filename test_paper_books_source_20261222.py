"""Paper book health check reads its expected books from the writer code.

Proves:
  * a new book added to the writer source is accepted with no check edit;
  * a tally for an unknown book still warns;
  * a missing expected tally still warns;
  * a writer source that cannot be read warns.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import daily_health_check as d

PASS = FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


TD = tempfile.TemporaryDirectory(prefix="paper_books_source_test_")
TP = Path(TD.name)


def make_sandbox(name: str) -> Path:
    """Copy the real writer sources and extra-book configs into a temp dir."""
    sb = TP / name
    sb.mkdir()
    for fname in d.PAPER_BOOK_WRITER_FILES:
        shutil.copy2(d.SANDBOX / fname, sb / fname)
    for fname in d.PAPER_BOOK_EXTRA_CONFIGS:
        shutil.copy2(d.SANDBOX / fname, sb / fname)
    return sb


def write_tallies(sb: Path, skip: str | None = None) -> None:
    for name in d.paper_book_expected(sb):
        if name == skip:
            continue
        (sb / name).write_text("{}", encoding="utf-8")


def paper_part(sb: Path) -> dict:
    root = TP / "root"
    (root / "logs").mkdir(parents=True, exist_ok=True)
    bot = TP / "bot"
    bot.mkdir(exist_ok=True)
    (root / "_tidebarweekly.json").write_text('{"ok": true}', encoding="utf-8")
    (bot / "plan_settings.json").write_text(
        json.dumps({"sleeves": {"1000": {"plan_id": "x"}}}), encoding="utf-8")
    old = d.SANDBOX
    d.SANDBOX = sb
    try:
        parts = d.build_parts(
            report={"processes": [], "ledgers": [], "healthy": True},
            root=root, bot_dir=bot)
    finally:
        d.SANDBOX = old
    return next(p for p in parts if p["part"] == "data:paper_books")


# 1. Real writer sources: expected list matches every tally on disk.
sb = make_sandbox("real")
write_tallies(sb)
keys, errors = d.paper_book_keys(sb)
check("1.1 writer sources parse with no errors", not errors, errors)
check("1.2 expected keys come from all writers and config maps",
      {"family_rel2_ethusd", "watchpath_ondo_p050_w60_c40",
       "watchpath_avax_dip_w15_x2p5_p0p625_g12_s2_h90_cushion",
       "watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90",
       "watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180",
       "watchpath_fast_zec_w24_x2p5_g1p5_s1_h180",
       "watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180",
       "wide_avax_hump_p010_w90_rule_c40",
       "champ_xrp_up_3pct_0p5pct_racer_exits",
       "watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60"} <= set(keys),
      len(keys))
p = paper_part(sb)
check("1.3 all expected tallies present gives PASS",
      p["status"] == "PASS" and "writer code" in p["detail"], p)

# 2. Add a fake new book to the family writer source.  No check edit.
fam = sb / "family_rel_paper_books.py"
src = fam.read_text(encoding="utf-8")
marker = "BOOKS = {"
assert marker in src, "family writer BOOKS marker not found"
fam.write_text(
    src.replace(marker,
                marker + '\n    "family_rel9_fakeusd": {"coin": "FAKEUSD"},',
                1),
    encoding="utf-8")
fake_tally = "paper_forward_family_rel9_fakeusd_tally.json"
(sb / fake_tally).write_text("{}", encoding="utf-8")
keys2, errors2 = d.paper_book_keys(sb)
check("2.1 fake new writer book enters the expected list",
      "family_rel9_fakeusd" in keys2 and not errors2,
      [k for k in keys2 if "fake" in k])
p2 = paper_part(sb)
check("2.2 check accepts the fake new book tally with no edit",
      p2["status"] == "PASS"
      and str(len(d.paper_book_expected(sb))) in p2["detail"], p2)
check("2.3 no active book key list is hardcoded in the health check",
      "family_rel2_ethusd" not in
      (BASE / "daily_health_check.py").read_text(encoding="utf-8")
      and "watchpath_ondo_p050_w60_c40" not in
      (BASE / "daily_health_check.py").read_text(encoding="utf-8"))

# 3. A tally for an unknown book still warns.
unknown = sb / "paper_forward_family_rel99_unknown_tally.json"
unknown.write_text("{}", encoding="utf-8")
p3 = paper_part(sb)
check("3.1 unknown tally warns and names the file",
      p3["status"] == "WARN" and "unexpected" in p3["detail"]
      and unknown.name in p3["detail"], p3)
unknown.unlink()

# 4. A missing expected tally still warns.
drop = "paper_forward_watchpath_sol_p100_w120_notrail_tally.json"
(sb / drop).unlink()
p4 = paper_part(sb)
check("4.1 missing expected tally warns and names the file",
      p4["status"] == "WARN" and "missing" in p4["detail"]
      and drop in p4["detail"], p4)
(sb / drop).write_text("{}", encoding="utf-8")
check("4.2 restoring the tally gives PASS again",
      paper_part(sb)["status"] == "PASS" and (sb / drop).exists())

# 5. A writer source that cannot be read warns, not silently passes.
bad = make_sandbox("bad")
write_tallies(bad)
(bad / "watch_list_avax_dip_forward.py").unlink()
p5 = paper_part(bad)
check("5.1 unreadable writer source warns",
      p5["status"] == "WARN" and "source not readable" in p5["detail"]
      and "watch_list_avax_dip_forward.py" in p5["detail"], p5)

# 6. A book added to an extra-books config map is expected too.
wide = sb / "wide_forward_books.json"
wdoc = json.loads(wide.read_text(encoding="utf-8"))
wdoc["wide_fake_new_book"] = {}
wide.write_text(json.dumps(wdoc), encoding="utf-8")
(sb / "paper_forward_wide_fake_new_book_tally.json").write_text(
    "{}", encoding="utf-8")
p6 = paper_part(sb)
check("6.1 new book in extra-books config is accepted",
      p6["status"] == "PASS" and "wide_fake_new_book" in
      d.paper_book_keys(sb)[0], p6)

print(f"\n{PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
