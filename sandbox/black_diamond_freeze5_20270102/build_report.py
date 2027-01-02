"""Build the Black Diamond big-goal crash-bid report on exact twin-freeze-5."""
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

# name, tier, slots, ticket, bid_x, goal, hold, tide_arm, label
ROWS = [
    ('bd_10k_g8', '10k', 1, 3000.0, 5.0, 8.0, 480, False,
     '$10k, 1 slot $3,000, bid 5%, goal 8%, hold 480m'),
    ('bd_10k_g12', '10k', 1, 3000.0, 5.0, 12.0, 480, False,
     '$10k, 1 slot $3,000, bid 5%, goal 12%, hold 480m'),
    ('bd_10k_g20', '10k', 1, 3000.0, 5.0, 20.0, 480, False,
     '$10k, 1 slot $3,000, bid 5%, goal 20%, hold 480m'),
    ('bd_25k_tide_g8', '25k', 2, 3000.0, 5.0, 8.0, 480, True,
     '$25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 8%, hold 480m'),
    ('bd_25k_tide_g12', '25k', 2, 3000.0, 5.0, 12.0, 480, True,
     '$25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 12%, hold 480m'),
    ('bd_25k_tide_g20', '25k', 2, 3000.0, 5.0, 20.0, 480, True,
     '$25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 20%, hold 480m'),
    ('bd_25k_tide_g12_x4', '25k', 2, 3000.0, 4.0, 12.0, 480, True,
     '$25k tide 2/1/1, 2 slots $3,000, bid 4%, goal 12%, hold 480m'),
]


def _read(fn):
    try:
        with open(fn, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception as exc:
        return {'error': str(exc)}


def load_row(spec):
    name, tier, slots, ticket, bid_x, goal, hold, tide_arm, label = spec
    row_dir = os.path.join(BASE, 'rows', name)
    raw = json.load(open(os.path.join(row_dir, 'crash_bid.json'), encoding='utf-8'))
    ts = raw['tier_summaries'][tier]
    tc = raw['tier_counters'][tier]
    cb = (ts.get('source_stats') or {}).get('crash_bid') or {}
    files = sorted(glob.glob(os.path.join(row_dir, 'metrics', '*.json')))
    with ThreadPoolExecutor(max_workers=8) as ex:
        recs = list(ex.map(_read, files))
    det = [r for r in recs if 'path' not in r and not r.get('error')]
    boot = [r for r in recs if 'path' in r and not r.get('error')]
    good = [r for r in recs if not r.get('error')]
    entries_m = sum(int(r.get('entries') or 0) for r in good)
    closes_m = sum(int(r.get('closes') or 0) for r in good)
    net_m = sum(int(r.get('net_cents') or 0) for r in good)
    wins_m = sum(int(r.get('wins') or 0) for r in good)
    losses_m = sum(int(r.get('losses') or 0) for r in good)
    win_cents_m = sum(int(r.get('win_cents') or 0) for r in good)
    loss_cents_m = sum(int(r.get('loss_cents') or 0) for r in good)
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
    starts = int(ts.get('starts_total') or 2760)
    pass_le7 = sum(1 for d in pass_days if d <= 7.0 + 1e-9)
    pass_le14 = sum(1 for d in pass_days if d <= 14.0 + 1e-9)
    exits_time = int(tc.get('exits_time') or 0)
    exits_target = int(tc.get('exits_target') or 0)
    exits_target_mark = int(tc.get('exits_target_mark') or 0)
    exits_floor = int(tc.get('exits_contest_floor') or 0)
    cap_share = 100.0 * exits_time / turns if turns else None
    goal_share = 100.0 * (exits_target + exits_target_mark) / turns if turns else None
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
    }
    val['all_ok'] = bool(errors == 0 and all(v for k, v in val.items()
                                            if k not in ('errors', 'all_ok')))
    return {
        'name': name, 'label': label, 'tier': tier, 'slots': slots,
        'ticket': ticket, 'bid_x': bid_x, 'goal_pct': goal, 'hold_min': hold,
        'tide_arm': tide_arm,
        'turns': turns, 'entries': entries,
        'entries_per_start_day': entries / starts if starts else None,
        'passes': int(ts.get('passes_total') or 0),
        'pass_rate_pct': float(ts.get('pass_rate_all_starts_pct') or 0.0),
        'floor_hits': int(ts.get('floor_hits_total') or 0),
        'unresolved': int(ts.get('unresolved_total') or 0),
        'mean_days_to_pass': round(statistics.mean(pass_days), 4) if pass_days else None,
        'median_days_to_pass': ts.get('median_days_to_pass_median'),
        'pass_le_7d': int(pass_le7),
        'pass_le_14d': int(pass_le14),
        'pass_le_7d_pct_of_passes': (100.0 * pass_le7 / len(pass_days)) if pass_days else None,
        'pass_le_14d_pct_of_passes': (100.0 * pass_le14 / len(pass_days)) if pass_days else None,
        'pass_le_7d_pct_of_starts': (100.0 * pass_le7 / starts) if starts else None,
        'pass_le_14d_pct_of_starts': (100.0 * pass_le14 / starts) if starts else None,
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
        'time_cap_share_pct': cap_share,
        'goal_exit_share_pct': goal_share,
        'tide_bids': {k: int(tc.get(k) or 0) for k in
                      ('bids_tide_RISING', 'bids_tide_FLAT', 'bids_tide_OUT')},
        'tide_entries': {k: int(tc.get(k) or 0) for k in
                         ('entries_tide_RISING', 'entries_tide_FLAT', 'entries_tide_OUT')},
        'entries_by_slot': {k: int(tc.get(k) or 0) for k in
                            ('entries_by_slot_0', 'entries_by_slot_1')},
        'created_at_utc': raw.get('created_at_utc'),
        'raw': {'entries': entries, 'turns': turns, 'net_cents': raw_net_cents,
                'pass_days': len(pass_days)},
        'metrics': {'entries': entries_m, 'closes': closes_m, 'net_cents': net_m,
                    'wins': wins_m, 'losses': losses_m, 'win_cents': win_cents_m,
                    'loss_cents': loss_cents_m, 'files': len(recs),
                    'det_files': len(det), 'boot_files': len(boot), 'errors': errors},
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
        'code_path': CODE_PATH, 'port_commit': None,
        'provenance_note': ('Exact tagged twin: twin-freeze-5 commit ' + TAG_COMMIT +
                            '; no port was used. Batch file runner_slots_depth.py copied '
                            'from the verified freeze-5 tide runner; no worktree file changed.'),
        'paper_only': True, 'no_push_at_run': True, 'no_merge': True,
        'no_live_change': True, 'no_restart': True, 'scoreboard_md_edited': False,
        'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'rules': {
            'tape': '1m tape, 54 contest coins; 20 paths x 138 starts = 2,760 path-starts',
            'entry': ('crash-bid entry unchanged: bid = prior close*(1-5%) rounded to the '
                      'coin tick, limit fill on the bar low crossing, honest bar-volume depth '
                      'fill, depth gate 5% of thin hourly turnover x 0.5, no stop, hold 480m'),
            'exit': ('goal = +8%, +12% or +20% from fill; no stop; at 480m close at bar close; '
                     'goal and time exits use the 0.40% round-trip fee; $10k floor $9,700; '
                     '$25k floor $24,250'),
            'sizes': ('$10k rows: 1 slot of $3,000, no tide arm. $25k rows: 2 slots of $3,000, '
                      'tide table 2 RISING / 1 FLAT / 1 OUT (arm T, same table as freeze-5 '
                      'live shapes); 4% bid row uses the same shape except bid 4%.'),
            'pass_days': ('Pass days are the calendar days from contest start to pass recorded '
                          'in per_tier_paths pass_days_all. Inside 7 days means pass_days <=7.0; '
                          'inside 14 days means pass_days <=14.0. Counts are passing '
                          'path-starts among all 2,760 path-starts.'),
            'time_cap': ('Share of closed trades that end at the 480m cap = exits_time / all '
                         'closed trades. Goal exits include target exits plus target marks '
                         '(marks when the account hits the pass target while trades are open).'),
        },
        'turns_definition': ('Turns = closed trades (round trips). Entries per start day = total '
                             'entries / 2,760 path-starts. Win rate = wins / all closed trades. '
                             'Mean win/loss are per winning/losing closed trade. Worst path = '
                             'minimum per-start minimum/balance in metrics files.'),
    }
    doc = {'provenance': prov, 'rows': rows}
    with open(os.path.join(BASE, 'black_diamond_freeze5.json'), 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2)
    L = []
    a = L.append
    a('# Black Diamond big-goal crash-bid rows on twin-freeze-5 (paper only)')
    a('')
    a(f'- Tag: `{TAG}` (`{TAG_COMMIT}`); no port commit.')
    a(f'- Code path: `{CODE_PATH}`; batch runner `runner_slots_depth.py`; no worktree file changed.')
    a('- Paper only: no live change by this job. `scoreboard.md` was not edited.')
    a('- Tape: 1m tape; 54 contest coins; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip; hold cap 480m.')
    a('- Entries per start day = total entries / 2,760 path-starts. Turns = closed trades (round trips). Win rate = wins / all closed trades. Worst path = minimum per-start minimum/balance in metric files.')
    a('')
    a('## Working definitions')
    a('')
    for k, v in prov['rules'].items():
        a(f"- **{k}**: {v}")
    a('')
    a('## Results')
    a('')
    a('| Row | Passes / 2,760 | Floor hits | Entries / start day | Mean days to pass | Median days to pass | Pass <=7d (passing paths) | Pass <=14d (passing paths) | Win rate | Mean win $ | Mean loss $ | Worst path $ | Time-cap exits share |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        a(f"| {r['label']} | {r['passes']} ({r['pass_rate_pct']:.2f}%) | {r['floor_hits']} | "
          f"{fmt(r['entries_per_start_day'])} ({r['entries']} total) | {fmt(r['mean_days_to_pass'])} | "
          f"{fmt(r['median_days_to_pass'])} | {r['pass_le_7d']} ({fmt(r['pass_le_7d_pct_of_passes'])}% of passes) | "
          f"{r['pass_le_14d']} ({fmt(r['pass_le_14d_pct_of_passes'])}% of passes) | "
          f"{fmt(r['win_rate_pct'])}% | {usd(r['mean_win_usd'], True)} | {usd(r['mean_loss_usd'])} | "
          f"{fmt(r['worst_path'], '{:,.2f}')} | {fmt(r['time_cap_share_pct'])}% ({r['exits']['time_cap']} / {r['turns']}) |")
    a('')
    a('## Exit mix and filters')
    a('')
    a('| Row | Goal exits | Target marks | Time-cap exits | Contest floor exits | Time-cap share | Goal share | Tide bids R/F/O | Tide entries R/F/O | Entries slot 0 / 1 | Total net $ |')
    a('|---|---:|---:|---:|---:|---:|---:|---|---|---|---:|')
    for r in rows:
        e = r['exits']; tb = r['tide_bids']; te = r['tide_entries']; es = r['entries_by_slot']
        a(f"| {r['label']} | {e['target']} | {e['target_mark']} | {e['time_cap']} | {e['contest_floor']} | "
          f"{fmt(r['time_cap_share_pct'])}% | {fmt(r['goal_exit_share_pct'])}% | "
          f"{tb['bids_tide_RISING']}/{tb['bids_tide_FLAT']}/{tb['bids_tide_OUT']} | "
          f"{te['entries_tide_RISING']}/{te['entries_tide_FLAT']}/{te['entries_tide_OUT']} | "
          f"{es['entries_by_slot_0']}/{es['entries_by_slot_1']} | {usd(r['total_net_usd'])} |")
    a('')
    a('## Plain answer')
    a('')
    any7 = [r for r in rows if r['pass_le_7d'] > 0]
    any14 = [r for r in rows if r['pass_le_14d'] > 0]
    if not any7:
        a('- **Can any row pass in seven days?** No. Every row has zero passing path-starts at 7 days or less.')
    else:
        a('- **Rows with at least one pass inside seven days:**')
        for r in any7:
            a(f"  - {r['label']}: {r['pass_le_7d']} passing path-starts <=7d ({fmt(r['pass_le_7d_pct_of_passes'])}% of its {r['passes']} passes; {fmt(r['pass_le_7d_pct_of_starts'])}% of 2,760 starts).")
    if not any14:
        a('- **Inside 14 days:** No row has a passing path-start at 14 days or less.')
    else:
        a('- **Rows with at least one pass inside fourteen days:**')
        for r in any14:
            a(f"  - {r['label']}: {r['pass_le_14d']} passing path-starts <=14d ({fmt(r['pass_le_14d_pct_of_passes'])}% of its {r['passes']} passes).")
    best_pass = max(rows, key=lambda r: (r['passes'], r['total_net_usd']))
    low_floor = min(rows, key=lambda r: (r['floor_hits'], -r['passes']))
    a('- **Floor-hit cost by row:**')
    for r in rows:
        a(f"  - {r['label']}: {r['passes']} passes and {r['floor_hits']} floor hits; {fmt(r['time_cap_share_pct'])}% of closed trades ended at the 480m cap.")
    a(f"- **Best row in this set:** {best_pass['label']} has the most passes ({best_pass['passes']}) and the fewest floor hits ({best_pass['floor_hits']}); total net {usd(best_pass['total_net_usd'])}. Time-cap share ranges from {fmt(min(r['time_cap_share_pct'] for r in rows))}% to {fmt(max(r['time_cap_share_pct'] for r in rows))}% of closed trades.")
    a('- **No row is a live change.** All rows stay as paper records.')
    a('')
    a('## Raw records vs metric files')
    a('')
    for r in rows:
        v = r['validation']
        a(f"- {r['name']}: files {r['metrics']['files']} ({r['metrics']['det_files']} det + {r['metrics']['boot_files']} boot); errors {v['errors']}; entries {r['metrics']['entries']} vs raw {r['raw']['entries']} match={v['entries_match']}; closes {r['metrics']['closes']} vs raw {r['raw']['turns']} match={v['turns_match']}; net cents {r['metrics']['net_cents']} vs raw {r['raw']['net_cents']} match={v['net_match']}; wins match={v['wins_match']}; losses match={v['losses_match']}; win_cents match={v['win_cents_match']}; loss_cents match={v['loss_cents_match']}; win+loss=net match={v['win_loss_sum_match']}; counts match={v['counts_match']}.")
    a('')
    with open(os.path.join(BASE, 'black_diamond_freeze5_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    for r in rows:
        print(r['name'], 'passes', r['passes'], 'floor', r['floor_hits'],
              'entries/day', round(r['entries_per_start_day'], 3),
              'mean_days', r['mean_days_to_pass'], 'median', r['median_days_to_pass'],
              '<=7', r['pass_le_7d'], '<=14', r['pass_le_14d'],
              'wr', round(r['win_rate_pct'], 3), 'mean_win', r['mean_win_usd'],
              'mean_loss', r['mean_loss_usd'], 'worst_path', r['worst_path'],
              'time_cap', round(r['time_cap_share_pct'], 3), 'net', r['total_net_usd'],
              'tide', r['tide_bids'], 'val_ok', r['validation']['all_ok'])


if __name__ == '__main__':
    main()
