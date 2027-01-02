"""Build the depth-ladder crash-bid report on exact twin-freeze-5 (paper only)."""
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

# name, bid_x, goal_pct, label
ROWS = [
    ('dl_54_x5_g4', 5.0, 4.0,
     '54 pairs, bid 5.0%, goal 4% (reference 5% row)'),
    ('dl_54_x35_g4', 3.5, 4.0,
     '54 pairs, bid 3.5%, goal 4%'),
    ('dl_54_x30_g4', 3.0, 4.0,
     '54 pairs, bid 3.0%, goal 4%'),
    ('dl_54_x25_g4', 2.5, 4.0,
     '54 pairs, bid 2.5%, goal 4%'),
    ('dl_54_x20_g4', 2.0, 4.0,
     '54 pairs, bid 2.0%, goal 4%'),
    ('dl_54_x30_g2', 3.0, 2.0,
     '54 pairs, bid 3.0%, goal 2% (goal comparison)'),
]
DEPTH_NAMES = ['dl_54_x35_g4', 'dl_54_x30_g4', 'dl_54_x25_g4', 'dl_54_x20_g4']


def _read(fn):
    try:
        with open(fn, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception as exc:
        return {'error': str(exc)}


def load_row(spec):
    name, bid_x, goal, label = spec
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
    pass_le60 = sum(1 for d in pass_days if d <= 60.0 + 1e-9)
    pass_le90 = sum(1 for d in pass_days if d <= 90.0 + 1e-9)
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
        'name': name, 'label': label, 'bid_x': bid_x, 'goal_pct': goal,
        'turns': turns, 'entries': entries,
        'fills_per_start': entries / starts if starts else None,
        'passes': int(ts.get('passes_total') or 0),
        'pass_rate_pct': float(ts.get('pass_rate_all_starts_pct') or 0.0),
        'floor_hits': int(ts.get('floor_hits_total') or 0),
        'unresolved': int(ts.get('unresolved_total') or 0),
        'mean_days_to_pass': round(statistics.mean(pass_days), 4) if pass_days else None,
        'median_days_to_pass': ts.get('median_days_to_pass_median'),
        'pass_le_60d': int(pass_le60),
        'pass_le_90d': int(pass_le90),
        'pass_le_60d_pct_of_passes': (100.0 * pass_le60 / len(pass_days)) if pass_days else None,
        'pass_le_90d_pct_of_passes': (100.0 * pass_le90 / len(pass_days)) if pass_days else None,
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
    rows = [load_row(spec) for spec in ROWS]
    by = {r['name']: r for r in rows}
    prov = {
        'tag': TAG, 'tag_commit': TAG_COMMIT, 'worktree': WORKTREE,
        'code_path': CODE_PATH,
        'provenance_note': ('Exact tagged twin: twin-freeze-5 commit ' + TAG_COMMIT +
                            '; batch runner_slots_depth.py copied from the verified freeze-5 '
                            'more-fills batch (54-pair scope and fill-gap counters); no '
                            'worktree file changed.'),
        'paper_only': True, 'no_push_at_run': True, 'no_live_change': True,
        'no_restart': True, 'scoreboard_md_edited': False,
        'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'rules': {
            'tape': '1m tape, 54 contest coins; all 54 pairs covered on the twin dates; '
                    '20 paths x 138 starts = 2,760 path-starts.',
            'entry': 'Crash-bid entry same as fast $25k row: bid = prior close*(1-bid%) '
                     'rounded to the coin tick, limit fill on the bar low crossing, honest '
                     'bar-volume depth fill, depth gate 5% of thin hourly turnover x 0.5, no '
                     'stop, tide table 2 RISING / 1 FLAT / 1 OUT, 2 slots of $3,000, hold '
                     '480m, 0.40% round-trip fee, $25k floor $24,250.',
            'bid': 'Only the bid depth changes across the four depth rows: 3.5%, 3.0%, 2.5% '
                   'and 2.0%, all at goal 4%. The reference row uses bid 5.0%, goal 4% from '
                   'the prior more-fills batch (same runner and 54-pair scope). The goal '
                   'comparison row uses bid 3.0%, goal 2%.',
            'fills_per_start': 'Total entries / 2,760 path-starts (same convention as the '
                               'prior fast-row and more-fills reports).',
            'gap': 'Average wall-clock gap between consecutive fills in the same contest: '
                   'sum of minute differences between entry bars / count of such gaps; two '
                   'fills at the same minute add a 0-minute gap. Fills per day = 1440 / '
                   'average gap minutes.',
            'pass_days': 'Pass days are calendar days from contest start to pass in '
                         'per_tier_paths pass_days_all. <=60d / <=90d count passing '
                         'path-starts among all 2,760 path-starts.',
            'hold_cap': 'Share of closed trades that end at the hold cap = exits_time / all '
                        'closed trades. Goal exits include target exits plus target marks.',
        },
        'definitions': ('Turns = closed trades (round trips). Win rate = wins / all closed '
                        'trades. Mean win/loss are per winning/losing closed trade. Worst '
                        'path = minimum per-start minimum/balance in metrics files.'),
    }
    doc = {'provenance': prov, 'rows': rows}
    with open(os.path.join(BASE, 'depth_ladder_freeze5.json'), 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2)
    L = []
    a = L.append
    a('# Crash-bid depth ladder on twin-freeze-5 (paper only)')
    a('')
    a(f'- Tag: `{TAG}` (`{TAG_COMMIT}`); no port commit.')
    a(f'- Code path: `{CODE_PATH}`; batch runner `runner_slots_depth.py`; no worktree file changed.')
    a('- Paper only: no live change by this job. `scoreboard.md` was not edited.')
    a('- Tape: 1m tape; all 54 contest pairs covered on the twin dates; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.')
    a('')
    a('## Working definitions')
    a('')
    for k, v in prov['rules'].items():
        a(f'- **{k}**: {v}')
    a('')
    a('## Results')
    a('')
    a('| Row | Passes / 2,760 | Floor hits | Unresolved | Fills / start | Avg gap between fills (min) | Mean days to pass | Median days to pass | Pass <=60d | Pass <=90d | Win rate | Mean win $ | Mean loss $ | Worst path $ | Hold-cap exits share |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        a(f"| {r['label']} | {r['passes']} ({r['pass_rate_pct']:.2f}%) | {r['floor_hits']} | {r['unresolved']} | "
          f"{fmt(r['fills_per_start'])} ({r['entries']} total) | "
          f"{fmt(r['gap']['avg_min'])} | {fmt(r['mean_days_to_pass'])} | "
          f"{fmt(r['median_days_to_pass'])} | "
          f"{r['pass_le_60d']} ({fmt(r['pass_le_60d_pct_of_passes'])}% of passes) | "
          f"{r['pass_le_90d']} ({fmt(r['pass_le_90d_pct_of_passes'])}% of passes) | "
          f"{fmt(r['win_rate_pct'])}% | {usd(r['mean_win_usd'], True)} | "
          f"{usd(r['mean_loss_usd'])} | {fmt(r['worst_path'], '{:,.2f}')} | "
          f"{fmt(r['hold_cap_share_pct'])}% ({r['exits']['time_cap']} / {r['turns']}) |")
    a('')
    a('## Fill rate, exits and net')
    a('')
    a('| Row | Bid | Goal | Fills / start | Fills / day (from gap) | Avg gap (min) | Hold-cap exits | Goal exits | Target marks | Contest floor exits | Hold-cap share | Total net $ |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        e = r['exits']
        a(f"| {r['label']} | {fmt(r['bid_x'])}% | {fmt(r['goal_pct'])}% | "
          f"{fmt(r['fills_per_start'])} | {fmt(r['gap']['fills_per_day'])} | "
          f"{fmt(r['gap']['avg_min'])} | {e['time_cap']} | {e['target']} | {e['target_mark']} | "
          f"{e['contest_floor']} | {fmt(r['hold_cap_share_pct'])}% | {usd(r['total_net_usd'])} |")
    a('')
    a('## Plain answer')
    a('')
    base = by['dl_54_x5_g4']
    depth = [by[n] for n in DEPTH_NAMES]
    safe = [r for r in depth if r['floor_hits'] <= base['floor_hits']]
    fastest = [r for r in depth if r['mean_days_to_pass'] is not None and
               base['mean_days_to_pass'] is not None and
               r['mean_days_to_pass'] < base['mean_days_to_pass']]
    a(f"- **Reference 5% row (54 pairs, goal 4%, hold 480m):** {base['passes']} passes, {base['floor_hits']} floor hits, {fmt(base['fills_per_start'])} fills per start, average gap {fmt(base['gap']['avg_min'])} minutes = {fmt(base['gap']['fills_per_day'])} fills per day, mean days to pass {fmt(base['mean_days_to_pass'])} and median {fmt(base['median_days_to_pass'])}.")
    for r in depth:
        fl = 'same floor hits as 5%' if r['floor_hits'] == base['floor_hits'] else (
            f"{r['floor_hits'] - base['floor_hits']} more floor hits than 5%")
        u = f", {r['unresolved']} unresolved at tape end" if r['unresolved'] else ''
        a(f"- **Bid {fmt(r['bid_x'])}%, goal 4%:** {r['passes']} passes, {r['floor_hits']} floor hits ({fl}){u}, {fmt(r['fills_per_start'])} fills per start, average gap {fmt(r['gap']['avg_min'])} minutes = {fmt(r['gap']['fills_per_day'])} fills per day, mean days to pass {fmt(r['mean_days_to_pass'])}.")
    cmp = by['dl_54_x30_g2']
    a(f"- **Bid 3.0%, goal 2% comparison:** {cmp['passes']} passes, {cmp['floor_hits']} floor hits, {fmt(cmp['fills_per_start'])} fills per start, average gap {fmt(cmp['gap']['avg_min'])} minutes = {fmt(cmp['gap']['fills_per_day'])} fills per day, mean days to pass {fmt(cmp['mean_days_to_pass'])}.")
    if safe:
        best = max(safe, key=lambda r: (r['gap']['fills_per_day'] or 0.0, r['passes']))
        a(f"- **Which bid depth gives the most fills per day without raising floor hits?** Bid {fmt(best['bid_x'])}% at goal 4% gives {fmt(best['gap']['fills_per_day'])} fills per day (gap {fmt(best['gap']['avg_min'])} minutes) with {best['floor_hits']} floor hits, which is not above the 5% row's {base['floor_hits']}. It is {fmt(pct_chg(best['gap']['fills_per_day'], base['gap']['fills_per_day']))}% vs the 5% row on fills per day, with {best['passes']} passes and mean days to pass {fmt(best['mean_days_to_pass'])}.")
    else:
        top = max(depth, key=lambda r: r['gap']['fills_per_day'] or 0.0)
        least = min(depth, key=lambda r: (r['floor_hits'], -(r['gap']['fills_per_day'] or 0.0)))
        a(f"- **Which bid depth gives the most fills per day without raising floor hits?** None of the tested depths keeps floor hits at or below the 5% row's {base['floor_hits']}. Bid {fmt(top['bid_x'])}% has the highest fill rate ({fmt(top['gap']['fills_per_day'])} fills/day) but has {top['floor_hits']} floor hits ({top['floor_hits'] - base['floor_hits']} more than 5%). The smallest floor increase is bid {fmt(least['bid_x'])}% with {least['floor_hits']} floor hits ({least['floor_hits'] - base['floor_hits']} more than 5%) and {fmt(least['gap']['fills_per_day'])} fills/day.")
    if fastest:
        names = ', '.join(f"bid {fmt(r['bid_x'])}% ({fmt(r['mean_days_to_pass'])} mean days)" for r in fastest)
        a(f"- **Does any depth pass faster than the 5% row at {fmt(base['mean_days_to_pass'])} mean days?** Yes: {names}. All of these faster means come with far more floor hits than the 5% row.")
    else:
        a(f"- **Does any depth pass faster than the 5% row at {fmt(base['mean_days_to_pass'])} mean days?** No depth row has a lower mean days to pass than the 5% row ({fmt(base['mean_days_to_pass'])} days).")
    a('- **No row is a live change.** All rows stay as paper records.')
    a('')
    a('## Raw records vs metric files')
    a('')
    for r in rows:
        v = r['validation']
        a(f"- {r['name']}: files {r['metrics']['files']}; errors {v['errors']}; entries {r['metrics']['entries']} vs raw {r['raw']['entries']} match={v['entries_match']}; closes {r['metrics']['closes']} vs raw {r['raw']['turns']} match={v['turns_match']}; net cents {r['metrics']['net_cents']} vs raw {r['raw']['net_cents']} match={v['net_match']}; wins match={v['wins_match']}; losses match={v['losses_match']}; win_cents match={v['win_cents_match']}; loss_cents match={v['loss_cents_match']}; win+loss=net match={v['win_loss_sum_match']}; counts match={v['counts_match']}; gap_count match={v['gap_count_match']}.")
    a('')
    with open(os.path.join(BASE, 'depth_ladder_freeze5_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    for r in rows:
        print(r['name'], 'bid', r['bid_x'], 'goal', r['goal_pct'], 'passes', r['passes'],
              'floor', r['floor_hits'], 'fills/start', round(r['fills_per_start'], 3),
              'gap_min', round(r['gap']['avg_min'], 1) if r['gap']['avg_min'] else None,
              'fills/day', round(r['gap']['fills_per_day'], 4) if r['gap']['fills_per_day'] else None,
              'mean_days', r['mean_days_to_pass'], 'median', r['median_days_to_pass'],
              '<=60', r['pass_le_60d'], '<=90', r['pass_le_90d'],
              'wr', round(r['win_rate_pct'], 3), 'mean_win', r['mean_win_usd'],
              'mean_loss', r['mean_loss_usd'], 'worst_path', r['worst_path'],
              'hold_cap', round(r['hold_cap_share_pct'], 3), 'net', r['total_net_usd'],
              'val_ok', r['validation']['all_ok'])


if __name__ == '__main__':
    main()
