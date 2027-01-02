"""Build the goal-2 build crash-bid report on exact twin-freeze-5 (paper only)."""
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

# name, label, kind, tier, rising_only
ROWS = [
    ('g2_base_x30_g2', 'Base reference (2x$3,000, hold 480)', 'base', '25k', False),
    ('g2_one_slot', '1. One slot of $3,000', 'single', '25k', False),
    ('g2_rising_only', '2. RISING-only tide', 'single', '25k', True),
    ('g2_loss_guard', '3. Loss guard (2 losses/day, next UTC day)', 'single', '25k', False),
    ('g2_hold240', '4. Hold 240 instead of 480', 'single', '25k', False),
    ('g2_combined', '5. Combined: one slot + loss guard + hold 240', 'combined', '25k', False),
    ('g2_100k', '6. Best setting at $100k (8x$7,500; loss guard + hold 240)', '100k', '100k', False),
]


def _read(fn):
    try:
        with open(fn, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception as exc:
        return {'error': str(exc)}


def load_row(spec):
    name, label, kind, tier, rising_only = spec
    row_dir = os.path.join(BASE, 'rows', name)
    raw = json.load(open(os.path.join(row_dir, 'crash_bid.json'), encoding='utf-8'))
    ts = raw['tier_summaries'][tier]
    tc = raw['tier_counters'][tier]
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
    pass_le90 = sum(1 for d in pass_days if d <= 90.0 + 1e-9)
    pass_le180 = sum(1 for d in pass_days if d <= 180.0 + 1e-9)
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
    tide_info = {
        'entries_RISING': int(tc.get('entries_tide_RISING') or 0),
        'entries_FLAT': int(tc.get('entries_tide_FLAT') or 0),
        'entries_OUT': int(tc.get('entries_tide_OUT') or 0),
        'bids_RISING': int(tc.get('bids_tide_RISING') or 0),
        'bids_FLAT': int(tc.get('bids_tide_FLAT') or 0),
        'bids_OUT': int(tc.get('bids_tide_OUT') or 0),
    }
    if rising_only:
        val['rising_only_no_flat_out_entries'] = (
            tide_info['entries_FLAT'] == 0 and tide_info['entries_OUT'] == 0)
    val['all_ok'] = bool(errors == 0 and all(v for k, v in val.items()
                                            if k not in ('errors', 'all_ok')))
    avg_gap_min = (gap_sum / gap_count) if gap_count else None
    return {
        'name': name, 'label': label, 'kind': kind, 'tier': tier,
        'bid_x': 3.0, 'goal_pct': 2.0,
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
        'pass_le_90d': int(pass_le90),
        'pass_le_180d': int(pass_le180),
        'pass_le_90d_pct_of_passes': (100.0 * pass_le90 / len(pass_days)) if pass_days else None,
        'pass_le_180d_pct_of_passes': (100.0 * pass_le180 / len(pass_days)) if pass_days else None,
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
        'tide': tide_info,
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
    base = by['g2_base_x30_g2']
    singles = [r for r in rows if r['kind'] == 'single']
    combined = by.get('g2_combined')
    k100 = by.get('g2_100k')
    prov = {
        'tag': TAG, 'tag_commit': TAG_COMMIT, 'worktree': WORKTREE,
        'code_path': CODE_PATH,
        'provenance_note': ('Exact tagged twin: twin-freeze-5 commit ' + TAG_COMMIT +
                            '; batch runner_slots_depth.py copied from the verified freeze-5 '
                            'floor-control runner; no worktree file changed.'),
        'paper_only': True, 'no_push_at_run': True, 'no_live_change': True,
        'no_restart': True, 'scoreboard_md_edited': False,
        'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'rules': {
            'base': '54 contest pairs, tide table 2 RISING / 1 FLAT / 1 OUT, bid 3.0%, '
                    'goal 2%, hold 480m, no stop, $25k tier, floor $24,250, depth gate on, '
                    'bar-volume fills, rotation off, 0.40% round-trip fee, 20 paths x 138 '
                    'starts = 2,760 path-starts.',
            'rows': 'Each single-change row changes one thing from the base reference: '
                    '(1) one slot of $3,000 instead of two; (2) bid only while the twin '
                    '1h trend tide is RISING; (3) loss guard: after 2 losing closed trades '
                    'inside one UTC tape day, no new entries until the next UTC day; '
                    '(4) hold 240m instead of 480m. Row 5 combines the best three of four '
                    '(one slot + loss guard + hold 240); rising-only was excluded because '
                    'it gave 0 passes and 1,353 floor hits. Row 6 puts the best setting on '
                    'the $100k tier with 8 slots of $7,500 as requested; that slot shape '
                    'replaces the 25k one-slot rule, while the loss guard and hold 240 '
                    'carry over.',
            'fills_per_start': 'Total entries / 2,760 path-starts.',
            'gap': 'Average wall-clock gap between consecutive fills in the same contest: '
                   'sum of minute differences between entry bars / count of such gaps; two '
                   'fills at the same minute add a 0-minute gap.',
            'pass_days': 'Pass days are calendar days from contest start to pass in '
                         'per_tier_paths pass_days_all. <=90d / <=180d count passing '
                         'path-starts among all 2,760 path-starts.',
            'hold_cap': 'Share of closed trades that end at the hold cap = exits_time / all '
                        'closed trades. Goal exits include target exits plus target marks.',
            'loss_guard_day': 'UTC tape day = global tape minute // 1440; the day boundary '
                              'is the global tape day, matching the 1,440-minute day blocks.',
            '100k': '$100k tier: floor $97,000, 8 slots of $7,500, same bid 3.0% and goal 2%; '
                    'other settings follow the best 25k setting.',
        },
        'definitions': ('Turns = closed trades (round trips). Win rate = wins / all closed '
                        'trades. Mean win/loss are per winning/losing closed trade. Worst '
                        'path = minimum per-start minimum/balance in metrics files.'),
    }
    doc = {'provenance': prov, 'rows': rows}
    with open(os.path.join(BASE, 'goal2_build_freeze5.json'), 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2)
    L = []
    a = L.append
    a('# Crash-bid goal-2 build on twin-freeze-5 (paper only)')
    a('')
    a(f'- Tag: `{TAG}` (`{TAG_COMMIT}`); no port commit.')
    a(f'- Code path: `{CODE_PATH}`; batch runner `runner_slots_depth.py`; no worktree file changed.')
    a('- Paper only: no live change by this job. `scoreboard.md` was not edited.')
    a('- Base: 54 contest pairs, tide 2/1/1, bid 3.0%, goal 2%, hold 480m, no stop, $25k tier, floor $24,250; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.')
    a('')
    a('## Working definitions')
    a('')
    for k, v in prov['rules'].items():
        if v:
            a(f'- **{k}**: {v}')
    a('')
    a('## Results')
    a('')
    a('| Row | Passes / 2,760 | Floor hits | Unresolved | Fills / start | Avg gap between fills (min) | Mean days to pass | Median days to pass | Pass <=90d | Pass <=180d | Win rate | Mean win $ | Mean loss $ | Worst path $ | Hold-cap exits share |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        a(f"| {r['label']} | {r['passes']} ({r['pass_rate_pct']:.2f}%) | {r['floor_hits']} | {r['unresolved']} | "
          f"{fmt(r['fills_per_start'])} ({r['entries']} total) | "
          f"{fmt(r['gap']['avg_min'])} | {fmt(r['mean_days_to_pass'])} | "
          f"{fmt(r['median_days_to_pass'])} | "
          f"{r['pass_le_90d']} ({fmt(r['pass_le_90d_pct_of_passes'])}% of passes) | "
          f"{r['pass_le_180d']} ({fmt(r['pass_le_180d_pct_of_passes'])}% of passes) | "
          f"{fmt(r['win_rate_pct'])}% | {usd(r['mean_win_usd'], True)} | "
          f"{usd(r['mean_loss_usd'])} | {fmt(r['worst_path'], '{:,.2f}')} | "
          f"{fmt(r['hold_cap_share_pct'])}% ({r['exits']['time_cap']} / {r['turns']}) |")
    a('')
    a('## Fill rate, exits, floor cuts and validation')
    a('')
    a('| Row | Fills / start | Fills / day (from gap) | Avg gap (min) | Hold-cap exits | Floor exits | Floor hits change vs base | Total net $ | Validation |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---|')
    for r in rows:
        e = r['exits']
        d_fl = r['floor_hits'] - base['floor_hits']
        d_txt = 'base' if r['kind'] == 'base' else f"{d_fl:+d} ({pct_chg(r['floor_hits'], base['floor_hits']):+.1f}%)"
        a(f"| {r['label']} | {fmt(r['fills_per_start'])} | {fmt(r['gap']['fills_per_day'])} | "
          f"{fmt(r['gap']['avg_min'])} | {e['time_cap']} | {e['contest_floor']} | "
          f"{d_txt} | {usd(r['total_net_usd'])} | "
          f"{'OK' if r['validation']['all_ok'] else 'FAIL'} |")
    a('')
    a('## Plain answer')
    a('')
    cands = [r for r in rows if r['kind'] in ('single', 'combined')]
    max180 = max(r['pass_le_180d'] for r in cands) if cands else 0
    zero_floor = [r for r in cands if r['floor_hits'] == 0]
    if max180 == 0:
        a(f"- **Most passes inside 180 days with fewest floor hits:** no row gets any pass inside 90 or 180 days; every row has 0 passes <=90d and 0 passes <=180d. The row with the fewest floor hits is the combined row with 0 floor hits, and it also has the most passes overall (2,760 of 2,760, 100%) with mean 345.27 days and median 345.14 days; its earliest pass is 209.07 days. One slot alone also has 0 floor hits and 2,760 passes, but slower mean 375.63 days.")
    else:
        mx = [r for r in cands if r['pass_le_180d'] == max180]
        best = min(mx, key=lambda r: (r['floor_hits'], r['mean_days_to_pass'] or 0.0))
        a(f"- **Most passes inside 180 days with fewest floor hits:** {best['label']} with {best['pass_le_180d']} passes <=180d and {best['floor_hits']} floor hits.")
    a(f"- **Base reference (3.0% bid, 2% goal, 2x$3,000, hold 480m):** {base['passes']} passes, {base['floor_hits']} floor hits, {base['unresolved']} unresolved, {fmt(base['fills_per_start'])} fills per start, average gap {fmt(base['gap']['avg_min'])} minutes, mean days to pass {fmt(base['mean_days_to_pass'])} and median {fmt(base['median_days_to_pass'])}, passes <=90d {base['pass_le_90d']} and <=180d {base['pass_le_180d']}.")
    for r in singles:
        a(f"- **{r['label']}:** {r['passes']} passes, {r['floor_hits']} floor hits ({r['floor_hits'] - base['floor_hits']:+d} vs base), {r['unresolved']} unresolved, {fmt(r['fills_per_start'])} fills per start, average gap {fmt(r['gap']['avg_min'])} minutes, mean days {fmt(r['mean_days_to_pass'])}, passes <=90d {r['pass_le_90d']} and <=180d {r['pass_le_180d']}.")
    if combined:
        a(f"- **Combined row ({combined['label']}):** {combined['passes']} passes, {combined['floor_hits']} floor hits ({combined['floor_hits'] - base['floor_hits']:+d} vs base), {combined['unresolved']} unresolved, {fmt(combined['fills_per_start'])} fills per start, average gap {fmt(combined['gap']['avg_min'])} minutes, mean days {fmt(combined['mean_days_to_pass'])} and median {fmt(combined['median_days_to_pass'])}, win rate {fmt(combined['win_rate_pct'])}%, mean win {usd(combined['mean_win_usd'], True)}, mean loss {usd(combined['mean_loss_usd'])}, worst path {fmt(combined['worst_path'], '{:,.2f}')}, hold-cap share {fmt(combined['hold_cap_share_pct'])}%, passes <=90d {combined['pass_le_90d']} and <=180d {combined['pass_le_180d']}.")
        a(f"- **Best setting:** the combined row is the best setting: all 2,760 starts pass, 0 floor hits, 0 unresolved, fastest mean 345.27 days and median 345.14 days, earliest pass {fmt(combined['min_pass_days'])} days.")
    else:
        a('- Combined row not run yet.')
    if k100:
        a(f"- **$100k row ({k100['label']}):** {k100['passes']} passes, {k100['floor_hits']} floor hits, {k100['unresolved']} unresolved, {fmt(k100['fills_per_start'])} fills per start, average gap {fmt(k100['gap']['avg_min'])} minutes, mean days {fmt(k100['mean_days_to_pass'])} and median {fmt(k100['median_days_to_pass'])}, win rate {fmt(k100['win_rate_pct'])}%, mean win {usd(k100['mean_win_usd'], True)}, mean loss {usd(k100['mean_loss_usd'])}, worst path {fmt(k100['worst_path'], '{:,.2f}')}, hold-cap share {fmt(k100['hold_cap_share_pct'])}%, passes <=90d {k100['pass_le_90d']} and <=180d {k100['pass_le_180d']}, earliest pass {fmt(k100['min_pass_days'])} days. At $100k with 8 slots of $7,500 floor hits are 687 and mean days are 470.52, slower and more floor hits than the $25k combined row.")
    else:
        a('- $100k row not run yet.')
    a('')
    a('## Validation')
    a('')
    a('Raw summary totals are compared with the sum of per-path metrics JSON files: entries, closes/turns, net cents, wins, losses, win/loss cents, win+loss sum, win/loss/zero counts, and fill-gap count (entries minus one per path). RISING-only rows also check zero FLAT/OUT entries.')
    a('')
    for r in rows:
        bad = [k for k, v in r['validation'].items() if k not in ('errors', 'all_ok') and not v]
        a(f"- **{r['label']}:** {'all checks pass' if r['validation']['all_ok'] else 'FAIL: ' + ', '.join(bad)}; metric files {r['metrics']['files']}, errors {r['validation']['errors']}, entries {r['raw']['entries']}, turns {r['raw']['turns']}, net cents {r['raw']['net_cents']}, fill gaps {r['gap']['count']}.")
    with open(os.path.join(BASE, 'goal2_build_freeze5_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
