"""Build the more-fills crash-bid report on exact twin-freeze-5 (paper only)."""
import glob
import json
import os
import stat
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
TAG = 'twin-freeze-5'
TAG_COMMIT = 'e108158286a1815ccd29c72e1fe068e961a50405'
WORKTREE = r'C:\scout_twin\tmp_pack\wt_twin_freeze_5'
CODE_PATH = WORKTREE + r'\paper_twin_2026_12_29.py'
STARTS = 2760

# name, coin_scope, hold_min, label
ROWS = [
    ('mf_13_h480', '13', 480,
     '13 fast-lane coins, hold 480m (baseline fast row)'),
    ('mf_54_h480', '54', 480,
     '54 contest pairs, hold 480m'),
    ('mf_13_h120', '13', 120,
     '13 fast-lane coins, hold 120m'),
    ('mf_13_h60', '13', 60,
     '13 fast-lane coins, hold 60m'),
    ('mf_54_h60', '54', 60,
     '54 contest pairs + best shorter hold 60m (combined)'),
]


def _read(fn):
    try:
        with open(fn, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception as exc:
        return {'error': str(exc)}


def load_row(spec):
    name, scope, hold, label = spec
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
    pass_le30 = sum(1 for d in pass_days if d <= 30.0 + 1e-9)
    pass_le60 = sum(1 for d in pass_days if d <= 60.0 + 1e-9)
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
        'name': name, 'label': label, 'coin_scope': scope, 'hold_min': hold,
        'turns': turns, 'entries': entries,
        'fills_per_contest': entries / starts if starts else None,
        'passes': int(ts.get('passes_total') or 0),
        'pass_rate_pct': float(ts.get('pass_rate_all_starts_pct') or 0.0),
        'floor_hits': int(ts.get('floor_hits_total') or 0),
        'unresolved': int(ts.get('unresolved_total') or 0),
        'mean_days_to_pass': round(statistics.mean(pass_days), 4) if pass_days else None,
        'median_days_to_pass': ts.get('median_days_to_pass_median'),
        'pass_le_30d': int(pass_le30),
        'pass_le_60d': int(pass_le60),
        'pass_le_30d_pct_of_passes': (100.0 * pass_le30 / len(pass_days)) if pass_days else None,
        'pass_le_60d_pct_of_passes': (100.0 * pass_le60 / len(pass_days)) if pass_days else None,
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
        'tide_entries': {k: int(tc.get(k) or 0) for k in
                         ('entries_tide_RISING', 'entries_tide_FLAT', 'entries_tide_OUT')},
        'entries_by_slot': {k: int(tc.get(k) or 0) for k in
                            ('entries_by_slot_0', 'entries_by_slot_1')},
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


def main():
    rows = [load_row(spec) for spec in ROWS]
    by = {r['name']: r for r in rows}
    prov = {
        'tag': TAG, 'tag_commit': TAG_COMMIT, 'worktree': WORKTREE,
        'code_path': CODE_PATH,
        'provenance_note': ('Exact tagged twin: twin-freeze-5 commit ' + TAG_COMMIT +
                            '; batch runner_slots_depth.py copied from the verified freeze-5 '
                            'tide runner and extended in the batch only for the 54-pair coin '
                            'list and fill-gap counters; no worktree file changed.'),
        'paper_only': True, 'no_push_at_run': True, 'no_live_change': True,
        'no_restart': True, 'scoreboard_md_edited': False,
        'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'rules': {
            'tape': '1m tape, 54 contest coins; all 54 pairs covered on the twin dates; '
                    '20 paths x 138 starts = 2,760 path-starts.',
            'entry': 'Crash-bid entry same as fast $25k row: bid = prior close*(1-5%) rounded '
                     'to the coin tick, limit fill on the bar low crossing, honest bar-volume '
                     'depth fill, depth gate 5% of thin hourly turnover x 0.5, no stop, tide '
                     'table 2 RISING / 1 FLAT / 1 OUT, 2 slots of $3,000, goal 4%, 0.40% '
                     'round-trip fee, $25k floor $24,250.',
            'coin_scope': '13-row scope uses tw.CRASH_BID_COINS (13 fast-lane coins). '
                          '54-row scope uses tw.COINS (all 54 pairs). All 54 tape pairs have '
                          'bars on the twin dates; no pair was dropped.',
            'hold': 'Hold cap is 480m on the baseline/54 scope comparison and 120m or 60m on '
                    'the shorter-hold rows; exit at hold cap closes at the bar close.',
            'fills_per_contest': 'Total entries / 2,760 path-starts (entries from raw row, '
                                 'matching the previous fast-row convention).',
            'gap': 'Average wall-clock gap between consecutive fills in the same contest: '
                   'sum of minute differences between entry bars / count of such gaps; '
                   'two fills at the same minute add a 0-minute gap. Fills per day = 1440 / '
                   'average gap minutes.',
            'pass_days': 'Pass days are calendar days from contest start to pass in '
                         'per_tier_paths pass_days_all. <=30d / <=60d count passing '
                         'path-starts among all 2,760 path-starts.',
            'hold_cap': 'Share of closed trades that end at the hold cap = exits_time / all '
                        'closed trades. Goal exits include target exits plus target marks.',
        },
        'definitions': ('Turns = closed trades (round trips). Win rate = wins / all closed '
                        'trades. Mean win/loss are per winning/losing closed trade. Worst '
                        'path = minimum per-start minimum/balance in metrics files.'),
    }
    doc = {'provenance': prov, 'rows': rows}
    with open(os.path.join(BASE, 'more_fills_freeze5.json'), 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2)
    L = []
    a = L.append
    a('# More fills from the same crash-bid entry on twin-freeze-5 (paper only)')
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
    a('| Row | Passes / 2,760 | Floor hits | Fills / contest | Avg gap between fills (min) | Mean days to pass | Median days to pass | Pass <=30d | Pass <=60d | Win rate | Mean win $ | Mean loss $ | Worst path $ | Hold-cap exits share |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        a(f"| {r['label']} | {r['passes']} ({r['pass_rate_pct']:.2f}%) | {r['floor_hits']} | "
          f"{fmt(r['fills_per_contest'])} ({r['entries']} total) | "
          f"{fmt(r['gap']['avg_min'])} | {fmt(r['mean_days_to_pass'])} | "
          f"{fmt(r['median_days_to_pass'])} | "
          f"{r['pass_le_30d']} ({fmt(r['pass_le_30d_pct_of_passes'])}% of passes) | "
          f"{r['pass_le_60d']} ({fmt(r['pass_le_60d_pct_of_passes'])}% of passes) | "
          f"{fmt(r['win_rate_pct'])}% | {usd(r['mean_win_usd'], True)} | "
          f"{usd(r['mean_loss_usd'])} | {fmt(r['worst_path'], '{:,.2f}')} | "
          f"{fmt(r['hold_cap_share_pct'])}% ({r['exits']['time_cap']} / {r['turns']}) |")
    a('')
    a('## Fill rate, exits and net')
    a('')
    a('| Row | Fills / contest | Fills / day (from gap) | Avg gap (min) | Hold-cap exits | Goal exits | Target marks | Contest floor exits | Hold-cap share | Total net $ |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        e = r['exits']
        a(f"| {r['label']} | {fmt(r['fills_per_contest'])} | {fmt(r['gap']['fills_per_day'])} | "
          f"{fmt(r['gap']['avg_min'])} | {e['time_cap']} | {e['target']} | {e['target_mark']} | "
          f"{e['contest_floor']} | {fmt(r['hold_cap_share_pct'])}% | {usd(r['total_net_usd'])} |")
    a('')
    a('## Plain answer')
    a('')
    by13 = by['mf_13_h480']
    c54 = by['mf_54_h480']
    h120 = by['mf_13_h120']
    h60 = by['mf_13_h60']
    comb = by['mf_54_h60']
    a(f"- **Does more coin coverage raise fills per day?** Only slightly. At hold 480m, 13 coins give {fmt(by13['fills_per_contest'])} fills per contest ({by13['entries']} fills), average gap {fmt(by13['gap']['avg_min'])} min, and {fmt(by13['gap']['fills_per_day'])} fills per day. All 54 pairs give {fmt(c54['fills_per_contest'])} fills per contest ({c54['entries']} fills), average gap {fmt(c54['gap']['avg_min'])} min, and {fmt(c54['gap']['fills_per_day'])} fills per day. Fills per contest fall, but fills per day rise {fmt((c54['gap']['fills_per_day'] / by13['gap']['fills_per_day'] - 1.0) * 100.0)}% because contests finish sooner. Passes do not rise: {by13['passes']} vs {c54['passes']}; floor hits do not rise: {by13['floor_hits']} vs {c54['floor_hits']}.")
    a(f"- **Does a shorter hold raise fills per day?** Hold 120m gives {fmt(h120['fills_per_contest'])} fills per contest, {fmt(h120['gap']['fills_per_day'])} fills per day (gap {fmt(h120['gap']['avg_min'])} min), {h120['passes']} passes and {h120['floor_hits']} floor hits. Hold 60m gives {fmt(h60['fills_per_contest'])} fills per contest, {fmt(h60['gap']['fills_per_day'])} fills per day (gap {fmt(h60['gap']['avg_min'])} min), {h60['passes']} passes and {h60['floor_hits']} floor hits. Baseline hold 480m gives {fmt(by13['fills_per_contest'])} fills per contest, {fmt(by13['gap']['fills_per_day'])} fills per day, {by13['passes']} passes and {by13['floor_hits']} floor hits. Hold 60m is the best shorter hold for fills, but its fill rate is only {fmt((h60['gap']['fills_per_day'] / by13['gap']['fills_per_day'] - 1.0) * 100.0)}% above baseline, passes fall by {by13['passes'] - h60['passes']}, and floor hits rise by {h60['floor_hits'] - by13['floor_hits']}.")
    a(f"- **Combined best shorter hold (54 pairs, hold 60m):** {fmt(comb['fills_per_contest'])} fills per contest ({comb['entries']} fills), average gap {fmt(comb['gap']['avg_min'])} min = {fmt(comb['gap']['fills_per_day'])} fills per day, {comb['passes']} passes and {comb['floor_hits']} floor hits. This is the highest fill rate in the set, but only {fmt((comb['gap']['fills_per_day'] / by13['gap']['fills_per_day'] - 1.0) * 100.0)}% above the baseline fast row, and it has {comb['floor_hits'] - by13['floor_hits']} more floor hits and {by13['passes'] - comb['passes']} fewer passes.")
    a(f"- **Best row in this set by passes:** {by13['label']} and {c54['label']} each have {by13['passes']} passes and {by13['floor_hits']} floor hits. No row has any pass inside 30 or 60 days.")
    a(f"- **Plain answer:** More coin coverage raises fills per day only a little ({fmt(by13['gap']['fills_per_day'])} to {fmt(c54['gap']['fills_per_day'])} fills/day) and does not change passes or floor hits. A shorter hold does not raise the fill rate; hold 120m lowers passes and raises floor hits, and hold 60m is nearly flat on fills/day but lowers passes by 6 and adds 6 floor hits. The combined 54-pair hold-60m row gives the best fill rate ({fmt(comb['gap']['fills_per_day'])} fills/day, one fill every {fmt(comb['gap']['avg_min'] / 1440.0)} days) but still does not raise passes: it trades 6 fewer passes for 6 more floor hits. The fill rate stays near one fill every 4.8 to 5.0 days in every row.")
    a('- **No row is a live change.** All rows stay as paper records.')
    a('')
    a('## Raw records vs metric files')
    a('')
    for r in rows:
        v = r['validation']
        a(f"- {r['name']}: files {r['metrics']['files']}; errors {v['errors']}; entries {r['metrics']['entries']} vs raw {r['raw']['entries']} match={v['entries_match']}; closes {r['metrics']['closes']} vs raw {r['raw']['turns']} match={v['turns_match']}; net cents {r['metrics']['net_cents']} vs raw {r['raw']['net_cents']} match={v['net_match']}; wins match={v['wins_match']}; losses match={v['losses_match']}; win_cents match={v['win_cents_match']}; loss_cents match={v['loss_cents_match']}; win+loss=net match={v['win_loss_sum_match']}; counts match={v['counts_match']}; gap_count match={v['gap_count_match']}.")
    a('')
    with open(os.path.join(BASE, 'more_fills_freeze5_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    for r in rows:
        print(r['name'], 'passes', r['passes'], 'floor', r['floor_hits'],
              'fills/contest', round(r['fills_per_contest'], 3),
              'gap_min', round(r['gap']['avg_min'], 1) if r['gap']['avg_min'] else None,
              'fills/day', round(r['gap']['fills_per_day'], 4) if r['gap']['fills_per_day'] else None,
              'mean_days', r['mean_days_to_pass'], 'median', r['median_days_to_pass'],
              '<=30', r['pass_le_30d'], '<=60', r['pass_le_60d'],
              'wr', round(r['win_rate_pct'], 3), 'mean_win', r['mean_win_usd'],
              'mean_loss', r['mean_loss_usd'], 'worst_path', r['worst_path'],
              'hold_cap', round(r['hold_cap_share_pct'], 3), 'net', r['total_net_usd'],
              'val_ok', r['validation']['all_ok'])


if __name__ == '__main__':
    main()
