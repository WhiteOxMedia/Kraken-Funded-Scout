"""Build the ticket-ladder crash-bid report on exact twin-freeze-5 (paper only)."""
import glob
import json
import os
import re
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
TAG = 'twin-freeze-5'
TAG_COMMIT = 'e108158286a1815ccd29c72e1fe068e961a50405'
WORKTREE = r'C:\scout_twin\tmp_pack\wt_twin_freeze_5'
CODE_PATH = WORKTREE + r'\paper_twin_2026_12_29.py'
STARTS = 2760

# name, ticket, label, kind
ROWS = [
    ('tk_ref_3000', 3000, '$3,000 reference (PR #66 combined)', 'ref'),
    ('tk_6000', 6000, '$6,000', 'row'),
    ('tk_9000', 9000, '$9,000', 'row'),
    ('tk_12500', 12500, '$12,500', 'row'),
    ('tk_25000', 25000, '$25,000 (all in, one position)', 'row'),
]


def _read(fn):
    try:
        with open(fn, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception as exc:
        return {'error': str(exc)}


def load_row(spec):
    name, ticket, label, kind = spec
    row_dir = os.path.join(BASE, 'rows', name)
    raw = json.load(open(os.path.join(row_dir, 'crash_bid.json'), encoding='utf-8'))
    ts = raw['tier_summaries']['25k']
    tc = raw['tier_counters']['25k']
    cb = (ts.get('source_stats') or {}).get('crash_bid') or {}
    files = sorted(glob.glob(os.path.join(row_dir, 'metrics', '*.json')))
    with ThreadPoolExecutor(max_workers=8) as ex:
        recs = list(ex.map(_read, files))
    good = [r for r in recs if not r.get('error')]
    entries_m = sum(int(r.get('entries') or 0) for r in good)
    closes_m = sum(int(r.get('closes') or 0) for r in good)
    net_m = sum(int(r.get('net_cents') or 0) for r in good)
    wins_m = sum(int(r.get('wins') or 0) for r in good)
    losses_m = sum(int(r.get('losses') or 0) for r in good)
    win_cents_m = sum(int(r.get('win_cents') or 0) for r in good)
    loss_cents_m = sum(int(r.get('loss_cents') or 0) for r in good)
    gap_sum = sum(float(r.get('fill_gap_sum_min') or 0.0) for r in good)
    gap_count = sum(int(r.get('fill_gap_count') or 0) for r in good)
    entries = int(ts.get('entries_total') or cb.get('entries') or 0)
    turns = int(ts.get('total_closed_trades') or cb.get('trades_closed') or 0)
    realized = float(cb.get('realized_dollars') or ts.get('net_dollars_realized') or 0.0)
    raw_net_cents = int(round(realized * 100.0))
    wins = int(tc.get('wins_crash_bid') or 0)
    losses = int(tc.get('losses_crash_bid') or 0)
    zeros = int(tc.get('zero_net_trades_crash_bid') or max(0, turns - wins - losses))
    win_cents = int(tc.get('win_cents_crash_bid') or 0)
    loss_cents = int(tc.get('loss_cents_crash_bid') or 0)
    errors = sum(1 for r in recs if r.get('error') or r.get('outcome') == 'error')
    pass_days = [float(x) for p in (raw.get('per_tier_paths') or [])
                 for x in (p.get('pass_days_all') or [])]
    mins = []
    for r in good:
        if r.get('min') is not None and r.get('balance') is not None:
            mins.append(min(float(r['min']), float(r['balance'])))
    starts = int(ts.get('starts_total') or STARTS)
    exits_time = int(tc.get('exits_time') or 0)
    exits_target = int(tc.get('exits_target') or 0)
    exits_target_mark = int(tc.get('exits_target_mark') or 0)
    exits_floor = int(tc.get('exits_contest_floor') or 0)
    cap_share = 100.0 * exits_time / turns if turns else None
    expected_gap_count = sum(max(0, int(r.get('entries') or 0) - 1) for r in good)
    val = {
        'errors': errors,
        'entries_match': entries_m == entries,
        'turns_match': closes_m == turns,
        'net_match': net_m == raw_net_cents,
        'wins_match': wins_m == wins,
        'losses_match': losses_m == losses,
        'win_cents_match': win_cents_m == win_cents,
        'loss_cents_match': loss_cents_m == loss_cents,
        'win_loss_sum_match': win_cents + loss_cents == raw_net_cents,
        'counts_match': wins + losses + zeros == turns,
        'gap_count_match': gap_count == expected_gap_count,
    }
    val['all_ok'] = bool(errors == 0 and all(v for k, v in val.items()
                                            if k not in ('errors', 'all_ok')))
    avg_gap_min = (gap_sum / gap_count) if gap_count else None
    return {
        'name': name, 'ticket': ticket, 'label': label, 'kind': kind,
        'bid_x': 3.0, 'goal_pct': 2.0, 'hold_min': 240,
        'turns': turns, 'entries': entries,
        'fills_per_start': entries / starts if starts else None,
        'passes': int(ts.get('passes_total') or 0),
        'pass_rate_pct': float(ts.get('pass_rate_all_starts_pct') or 0.0),
        'floor_hits': int(ts.get('floor_hits_total') or 0),
        'unresolved': int(ts.get('unresolved_total') or 0),
        'mean_days_to_pass': round(statistics.mean(pass_days), 4) if pass_days else None,
        'median_days_to_pass': ts.get('median_days_to_pass_median'),
        'min_pass_days': round(min(pass_days), 4) if pass_days else None,
        'max_pass_days': round(max(pass_days), 4) if pass_days else None,
        'worst_trade': float(ts.get('worst_trade_usd') or 0.0),
        'worst_path': min(mins) if mins else None,
        'wins': wins, 'losses': losses, 'zero_net_trades': zeros,
        'win_rate_pct': 100.0 * wins / turns if turns else None,
        'mean_win_usd': win_cents / 100.0 / wins if wins else None,
        'mean_loss_usd': loss_cents / 100.0 / losses if losses else None,
        'total_net_usd': realized,
        'net_per_trade_usd': realized / turns if turns else None,
        'exits': {'target': exits_target, 'target_mark': exits_target_mark,
                  'time_cap': exits_time, 'contest_floor': exits_floor},
        'hold_cap_share_pct': cap_share,
        'gap': {'sum_min': gap_sum, 'count': gap_count,
                'avg_min': avg_gap_min,
                'fills_per_day': (1440.0 / avg_gap_min) if avg_gap_min else None},
        'created_at_utc': raw.get('created_at_utc'),
        'raw': {'entries': entries, 'turns': turns, 'net_cents': raw_net_cents,
                'pass_days': len(pass_days)},
        'metrics': {'entries': entries_m, 'closes': closes_m, 'net_cents': net_m,
                    'wins': wins_m, 'losses': losses_m, 'win_cents': win_cents_m,
                    'loss_cents': loss_cents_m, 'files': len(recs), 'errors': errors,
                    'gap_sum_min': gap_sum, 'gap_count': gap_count},
        'validation': val,
    }


def fmt(v, pat='{:.2f}', fb='N/A'):
    return fb if v is None else pat.format(v)


def usd(v, plus=False):
    if v is None:
        return 'N/A'
    sign = '+' if (plus and v >= 0) else ('-' if v < 0 else '')
    return f"{sign}${abs(v):,.2f}"


def pct_chg(new, old):
    if new is None or old in (None, 0):
        return None
    return (new / old - 1.0) * 100.0


def main():
    specs = [s for s in ROWS if os.path.exists(
        os.path.join(BASE, 'rows', s[0], 'crash_bid.json'))]
    rows = [load_row(spec) for spec in specs]
    by = {r['name']: r for r in rows}
    base = by['tk_ref_3000']
    rows_asc = sorted(rows, key=lambda r: r['ticket'])
    prov = {
        'tag': TAG, 'tag_commit': TAG_COMMIT, 'worktree': WORKTREE,
        'code_path': CODE_PATH,
        'provenance_note': ('Exact tagged twin: twin-freeze-5 commit ' + TAG_COMMIT +
                            '; batch runner_slots_depth.py copied from the verified freeze-5 '
                            'goal-2 build runner; no worktree file changed.'),
        'paper_only': True, 'no_push_at_run': True, 'no_live_change': True,
        'no_restart': True, 'scoreboard_md_edited': False,
        'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'rules': {
            'base': '54 contest pairs, tide table 2 RISING / 1 FLAT / 1 OUT, bid 3.0%, '
                    'goal 2%, hold 240m, no stop, loss guard (2 losing trades in one UTC '
                    'tape day then no entries until next day), $25k tier, floor $24,250, '
                    'one slot, depth gate on, bar-volume fills, rotation off, 0.40% '
                    'round-trip fee, 20 paths x 138 starts = 2,760 path-starts.',
            'rows': 'Only the ticket changes: $3,000 (reference from PR #66 combined row), '
                    '$6,000, $9,000, $12,500 and $25,000 all in one position at a time. '
                    'The $3,000 reference is the copied PR #66 g2_combined row; the other '
                    'rows use the same runner, config block (floor $24,250) and one slot.',
            'pass_days': 'Pass days are calendar days from contest start to pass in '
                         'per_tier_paths pass_days_all. Earliest pass = minimum pass day '
                         'across all passing path-starts.',
            'loss_guard_day': 'UTC tape day = global tape minute // 1440; the day boundary '
                              'is the global tape day, matching the 1,440-minute day blocks.',
        },
        'definitions': ('Turns = closed trades (round trips). Win rate = wins / all closed '
                        'trades. Mean win/loss are per winning/losing closed trade. Worst '
                        'path = minimum per-start minimum/balance in metrics files.'),
    }
    doc = {'provenance': prov, 'rows': rows}
    with open(os.path.join(BASE, 'ticket_ladder_freeze5.json'), 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2)
    L = []
    a = L.append
    a('# Crash-bid ticket ladder on twin-freeze-5 (paper only)')
    a('')
    a(f'- Tag: `{TAG}` (`{TAG_COMMIT}`); no port commit.')
    a(f'- Code path: `{CODE_PATH}`; batch runner `runner_slots_depth.py`; no worktree file changed.')
    a('- Paper only: no live change by this job. `scoreboard.md` was not edited.')
    a('- Base: 54 contest pairs, tide 2/1/1, bid 3.0%, goal 2%, hold 240m, no stop, loss guard, $25k tier, floor $24,250, one slot; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.')
    a('')
    a('## Working definitions')
    a('')
    for k, v in prov['rules'].items():
        a(f'- **{k}**: {v}')
    a('')
    a('## Results')
    a('')
    a('| Row | Ticket | Passes / 2,760 | Floor hits | Unresolved | Mean days to pass | Median days to pass | Win rate | Mean win $ | Mean loss $ | Worst path $ | Earliest pass (days) |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows_asc:
        a(f"| {r['label']} | ${r['ticket']:,} | {r['passes']} ({r['pass_rate_pct']:.2f}%) | "
          f"{r['floor_hits']} | {r['unresolved']} | {fmt(r['mean_days_to_pass'])} | "
          f"{fmt(r['median_days_to_pass'])} | {fmt(r['win_rate_pct'])}% | "
          f"{usd(r['mean_win_usd'], True)} | {usd(r['mean_loss_usd'])} | "
          f"{fmt(r['worst_path'], '{:,.2f}')} | {fmt(r['min_pass_days'])} |")
    a('')
    a('## Extra detail and validation')
    a('')
    a('| Row | Fills / start | Avg gap (min) | Hold-cap exits | Floor exits | Total net $ | Validation |')
    a('|---|---:|---:|---:|---:|---:|---|')
    for r in rows_asc:
        e = r['exits']
        a(f"| {r['label']} | {fmt(r['fills_per_start'])} | {fmt(r['gap']['avg_min'])} | "
          f"{e['time_cap']} | {e['contest_floor']} | {usd(r['total_net_usd'])} | "
          f"{'OK' if r['validation']['all_ok'] else 'FAIL'} |")
    a('')
    a('## Plain answer')
    a('')
    no_floor = [r for r in rows_asc if r['floor_hits'] == 0]
    with_floor = [r for r in rows_asc if r['floor_hits'] > 0]
    if not with_floor:
        top = rows_asc[-1]
        a(f"- **How far the ticket can go before floor hits start:** no floor hits at any tested ticket up to ${top['ticket']:,} all in; the $3,000 row had 0 floor hits and the $25,000 row also had 0 floor hits.")
    else:
        first = with_floor[0]
        max_safe = max(no_floor, key=lambda r: r['ticket']) if no_floor else None
        if max_safe:
            a(f"- **How far the ticket can go before floor hits start:** floor hits start at ${first['ticket']:,} with {first['floor_hits']} floor hits; up to ${max_safe['ticket']:,} has 0 floor hits.")
        else:
            a(f"- **How far the ticket can go before floor hits start:** floor hits already start at ${first['ticket']:,} with {first['floor_hits']} floor hits.")
    ok = [r for r in rows_asc if r['pass_rate_pct'] >= 90.0 - 1e-9 and r['mean_days_to_pass'] is not None]
    if ok:
        fastest = min(ok, key=lambda r: r['mean_days_to_pass'])
        a(f"- **Fastest mean days with at least 90% passes:** ${fastest['ticket']:,} with {fastest['passes']} passes ({fastest['pass_rate_pct']:.2f}%), {fastest['floor_hits']} floor hits, mean {fmt(fastest['mean_days_to_pass'])} days and median {fmt(fastest['median_days_to_pass'])} days.")
    else:
        a("- **Fastest mean days with at least 90% passes:** no ticket kept at least 90% passes.")
    for r in rows_asc:
        a(f"- **${r['ticket']:,}:** {r['passes']} passes, {r['floor_hits']} floor hits, {r['unresolved']} unresolved, mean {fmt(r['mean_days_to_pass'])} days, median {fmt(r['median_days_to_pass'])} days, win rate {fmt(r['win_rate_pct'])}%, mean win {usd(r['mean_win_usd'], True)}, mean loss {usd(r['mean_loss_usd'])}, worst path {fmt(r['worst_path'], '{:,.2f}')}, earliest pass {fmt(r['min_pass_days'])} days.")
    a('')
    a('## Validation')
    a('')
    a('Raw summary totals are compared with the sum of per-path metrics JSON files: entries, closes/turns, net cents, wins, losses, win/loss cents, win+loss sum, win/loss/zero counts, and fill-gap count (entries minus one per path).')
    a('')
    for r in rows_asc:
        bad = [k for k, v in r['validation'].items() if k not in ('errors', 'all_ok') and not v]
        a(f"- **{r['label']}:** {'all checks pass' if r['validation']['all_ok'] else 'FAIL: ' + ', '.join(bad)}; metric files {r['metrics']['files']}, errors {r['validation']['errors']}, entries {r['raw']['entries']}, turns {r['raw']['turns']}, net cents {r['raw']['net_cents']}, fill gaps {r['gap']['count']}.")
    with open(os.path.join(BASE, 'ticket_ladder_freeze5_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
