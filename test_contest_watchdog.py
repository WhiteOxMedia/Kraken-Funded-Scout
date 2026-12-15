"""Pins the WIN-side watchdog: every paycheck becomes a graded lesson.

The gap this closes: a won contest used to leave one line in
contest_history.jsonl and nothing else, so the next contest began from a blank
page. These pin the grading (window, pace bars, sample gates), the persisted
record + playbook, and that a messy ledger can never raise into the scanner.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

import contest_watchdog as cw

T0 = datetime(2026, 11, 11, 0, 0, tzinfo=timezone.utc)
WON = T0 + timedelta(days=3)
CID = T0.isoformat()


def _close(ts, net, fam="champion-fast", held="20", bal=10000.0,
           exit_reason="TREND BROKE"):
    return {"sold_at": ts.isoformat(), "pnl_net": net, "held_min": held,
            "balance_after": bal, "pair": "TRX/USD", "exit_reason": exit_reason,
            "setup": {"v": 1, "route": fam, "tide": "FLAT"}}


def _rows(n=10, *, fam="champion-fast", net=12.0,
          start=T0 + timedelta(hours=1), exit_reason="TREND BROKE"):
    return [_close(start + timedelta(minutes=30 * i), net, fam=fam,
                   bal=10000.0 + net * (i + 1), exit_reason=exit_reason)
            for i in range(n)]


def test_window_filter_excludes_outside_and_unstamped():
    rows = ([_close(T0 - timedelta(hours=2), 5.0),
             _close(WON + timedelta(hours=1), 5.0),
             {"sold_at": "", "pnl_net": 5.0},
             {"pnl_net": 5.0}]
            + _rows(3))
    got = cw.window_closes(rows, T0, WON)
    assert len(got) == 3
    assert all(r["pnl_net"] == 12.0 for r in got)


def test_report_grades_the_contest_and_states_the_bars(tmp_path):
    rec = cw.report_win(contest_id=CID, start_balance=10000.0,
                        final_balance=11200.0, won_at=WON.isoformat(),
                        closes=_rows(10), report_path=tmp_path / "r.jsonl",
                        playbook_path=tmp_path / "p.json")
    assert rec["gain_pct"] == pytest.approx(12.0, abs=1e-6)
    assert rec["days"] == pytest.approx(3.0, abs=1e-4)
    assert rec["pace_pct_per_day"] == pytest.approx(4.0, abs=1e-3)
    assert rec["bars"] == {"weekly": True, "one_day_sprint": False}
    assert rec["trades"]["n"] == 10 and rec["trades"]["win_rate"] == 100.0
    assert rec["drawdown"]["deepest_pct"] == pytest.approx(0.0, abs=1e-9)
    assert any("weekly bar MET" in s for s in rec["lessons"])


def test_slow_contest_misses_both_bars(tmp_path):
    rec = cw.report_win(contest_id=CID, start_balance=10000.0,
                        final_balance=11200.0,
                        won_at=(T0 + timedelta(days=10)).isoformat(),
                        closes=_rows(4), report_path=tmp_path / "r.jsonl",
                        playbook_path=tmp_path / "p.json")
    assert rec["bars"] == {"weekly": False, "one_day_sprint": False}
    assert rec["pace_pct_per_day"] == pytest.approx(1.2, abs=1e-3)


def test_small_sample_family_never_earns_a_lesson(tmp_path):
    rec = cw.report_win(contest_id=CID, start_balance=10000.0,
                        final_balance=11200.0, won_at=WON.isoformat(),
                        closes=_rows(3, fam="tiny-family"),
                        report_path=tmp_path / "r.jsonl",
                        playbook_path=tmp_path / "p.json")
    assert not any("tiny-family" in s for s in rec["lessons"])
    assert rec["playbook"]["fastest_family"] is None


def test_bleeding_family_and_exit_become_mistakes(tmp_path):
    rows = _rows(8, fam="champion-fast", net=20.0)
    rows += _rows(8, fam="hail-mary", net=-9.0)
    rec = cw.report_win(contest_id=CID, start_balance=10000.0,
                        final_balance=11200.0, won_at=WON.isoformat(),
                        closes=rows, report_path=tmp_path / "r.jsonl",
                        playbook_path=tmp_path / "p.json")
    assert any("hail-mary" in m and "bled" in m for m in rec["mistakes"])
    assert any("champion-fast" in s for s in rec["lessons"])


def test_playbook_aggregates_across_wins(tmp_path):
    rp, pp = tmp_path / "r.jsonl", tmp_path / "p.json"
    cw.report_win(contest_id=CID, start_balance=10000.0, final_balance=11200.0,
                  won_at=WON.isoformat(), closes=_rows(8),
                  report_path=rp, playbook_path=pp)
    rec2 = cw.report_win(contest_id=(T0 + timedelta(days=3)).isoformat(),
                         start_balance=11200.0, final_balance=12544.0,
                         won_at=(T0 + timedelta(days=4)).isoformat(),
                         closes=_rows(8), report_path=rp, playbook_path=pp)
    pb = rec2["playbook"]
    assert pb["contests"] == 2
    assert pb["best_days"] == pytest.approx(1.0, abs=1e-6)
    assert pb["median_days"] == pytest.approx(2.0, abs=1e-6)
    assert pb["fastest_family"].startswith("champion-fast")
    assert len(cw.load_reports(rp)) == 2
    assert json.loads(pp.read_text(encoding="utf-8"))["contests"] == 2


def test_unreadable_start_stamp_still_records_the_win(tmp_path):
    rec = cw.report_win(contest_id="not-a-time", start_balance=10000.0,
                        final_balance=11200.0, won_at=WON.isoformat(),
                        closes=_rows(2), report_path=tmp_path / "r.jsonl",
                        playbook_path=tmp_path / "p.json")
    assert rec["days"] is None and rec["pace_pct_per_day"] is None
    assert "start stamp unreadable" in cw.report_text(rec)
    assert len(cw.load_reports(tmp_path / "r.jsonl")) == 1


def test_junk_ledger_rows_are_skipped_not_fatal(tmp_path):
    rows = [{"sold_at": None, "pnl_net": "x"}, {"sold_at": "bogus"},
            "not-a-dict", None] + _rows(2)
    rec = cw.report_win(contest_id=CID, start_balance=10000.0,
                        final_balance=11200.0, won_at=WON.isoformat(),
                        closes=rows, report_path=tmp_path / "r.jsonl",
                        playbook_path=tmp_path / "p.json")
    assert rec["trades"]["n"] == 2


def test_empty_ledger_still_records_the_win(tmp_path):
    rec = cw.report_win(contest_id=CID, start_balance=10000.0,
                        final_balance=11200.0, won_at=WON.isoformat(),
                        closes=[], report_path=tmp_path / "r.jsonl",
                        playbook_path=tmp_path / "p.json")
    assert rec["trades"]["n"] == 0
    assert rec["lessons"]           # the pace lesson is still earned
    assert "contest" in cw.report_text(rec)


def test_playbook_text_reads_like_a_briefing():
    doc = {"contests": 2, "median_days": 2.0, "best_days": 1.0,
           "median_pace_pct_per_day": 6.0, "fastest_family": "champion-fast",
           "best_hour": "R3 EU/US", "weekly_bar": True,
           "one_day_sprint": False}
    text = cw.playbook_text(doc)
    assert "2 contest(s)" in text and "weekly bar MET" in text
    assert "R3 EU/US" in text
    assert "no won contest" in cw.playbook_text({})


# ── THE CONSOLE ROWS (Nov 11) ────────────────────────────────────────
# The plate renders these verbatim, so the wording is pinned here rather
# than in a Streamlit test.

def test_playbook_rows_empty_and_populated():
    empty = cw.playbook_rows({})
    assert "no won contest" in empty[0]
    assert "1.71%/day" in empty[1]
    doc = {"contests": 2, "median_days": 2.0, "best_days": 1.0,
           "median_pace_pct_per_day": 6.0, "fastest_family": "champion-fast/X",
           "best_hour": "R3 EU/US", "weekly_bar": True,
           "one_day_sprint": False,
           "next_actions": ["keep firing champion-fast/X"]}
    rows = cw.playbook_rows(doc)
    assert "2 contest(s)" in rows[0] and "weekly bar MET" in rows[0]
    assert rows[1].startswith("bars — weekly MET · one-day sprint not yet")
    assert "keep firing champion-fast/X" in rows[1]


def test_contest_rows_carry_lessons_and_mistakes():
    rec = {"contest_id": "x", "start_balance": 10000.0,
           "final_balance": 11200.0, "days": 2.0, "gain_pct": 12.0,
           "pace_pct_per_day": 6.0,
           "trades": {"n": 10, "win_rate": 60.0, "exp": 1.2},
           "drawdown": {"deepest_pct": -0.5},
           "lessons": ["fire A", "fire B", "hold C", "fourth"],
           "mistakes": ["m1", "m2", "m3"]}
    rows = cw.contest_rows(rec)
    assert rows[0].startswith("contest x WON in 2d")
    assert rows[1] == "✓ fire A"
    assert not any("fourth" in r for r in rows)      # capped at 3 lessons
    assert rows[-1] == "✗ m2"                        # capped at 2 mistakes
    assert cw.contest_rows(None) == []


def test_history_rows_newest_first_and_capped():
    recs = [{"contest_id": str(i), "start_balance": 1.0,
             "final_balance": 1.12, "days": 1.0, "gain_pct": 12.0,
             "pace_pct_per_day": 12.0, "trades": {}, "drawdown": {}}
            for i in range(12)]
    rows = cw.history_rows(recs, limit=3)
    assert len(rows) == 3
    assert rows[0].startswith("contest 11")
    assert rows[-1].startswith("contest 9")
    assert cw.history_rows([]) == []
