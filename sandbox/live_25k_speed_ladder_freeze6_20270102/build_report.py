"""Build the live $25k speed ladder report from rows/t*_g*_h*."""
import glob
import json
import os
import re
import statistics
from concurrent.futures import ThreadPoolExecutor

BASE = os.path.dirname(os.path.abspath(__file__))
TAG = 'twin-freeze-6'
TAG_COMMIT = '53a5cd4c'
PATH_STARTS = 2760
LIVE_REF = {
    'ticket': 3000, 'goal': 2, 'hold': 240,
    'passes': 2752, 'floor_hits': 8, 'median_days': 547.6882,
    'earliest_days': 358.6667, 'win_rate': 63.3619, 'net_per_trade': 19.3448,
}
OUT_JSON = os.path.join(BASE, 'live_25k_speed_ladder_freeze6.json')
OUT_MD = os.path.join(BASE, 'live_25k_speed_ladder_freeze6_report.md')


def load_row(name):
    m = re.match(r't(\d+)_g(\d+)_h(\d+)$', name)
    if not m:
        return None
    ticket, goal, hold = int(m.group(1)), int(m.group(2)), int(m.group(3))
    row_dir = os.path.join(BASE, 'rows', name)
    rp = os.path.join(row_dir, 'crash_bid.json')
    if not os.path.exists(rp):
        return None
    raw = json.load(open(rp, encoding='utf-8'))
    ts = raw['tier_summaries']['25k']
    cb = (ts.get('source_stats') or {}).get('crash_bid') or {}
    tc = (raw.get('tier_counters') or {}).get('25k') or {}
    paths = raw.get('per_tier_paths') or []
    paths_run = [int(x) for x in (raw.get('paths_run') or [])] or list(range(len(paths)))
    files = sorted(glob.glob(os.path.join(row_dir, 'metrics', '*.json')))

    def _read(fn):
        try:
            with open(fn, encoding='utf-8') as fh:
                return json.load(fh)
        except Exception as exc:
            return {'error': str(exc)}

    with ThreadPoolExecutor(max_workers=8) as ex:
        recs = list(ex.map(_read, files))
    det = [r for r in recs if 'path' not in r]
    boot = [r for r in recs if 'path' in r]
    outcomes = {}
    for r in boot:
        outcomes[(int(r['path']), int(r['start_day']))] = str(r.get('outcome') or '')
    det_resolved = {int(r['start_day']): str(r.get('outcome') or '')
                    for r in det if str(r.get('outcome') or '') in ('target', 'loss')}
    for p in paths_run:
        for sd, out in det_resolved.items():
            outcomes.setdefault((int(p), int(sd)), out)
    for p in paths_run:
        for r in det:
            outcomes.setdefault((int(p), int(r['start_day'])),
                                str(r.get('outcome') or ''))
    pass_days = []
    for p in paths:
        pass_days.extend(float(x) for x in (p.get('pass_days_all') or []))
    closes = sum(int(r.get('closes') or 0) for r in recs)
    net_cents = sum(int(r.get('net_cents') or 0) for r in recs)
    rec_entries = sum(int(r.get('entries') or 0) for r in recs)
    errors = sum(1 for r in recs if r.get('error') or r.get('outcome') == 'error')
    worst_trade = None
    for r in recs:
        if r.get('worst_trade_cents') is not None:
            w = int(r['worst_trade_cents']) / 100.0
            worst_trade = w if worst_trade is None else min(worst_trade, w)
    passes = int(ts.get('passes_total') or 0)
    floor_hits = int(ts.get('floor_hits_total') or 0)
    entries = int(ts.get('entries_total') or 0)
    closes_raw = int(ts.get('total_closed_trades') or 0)
    realized = float(cb.get('realized_dollars') or 0.0)
    raw_net_cents = int(round(realized * 100.0))
    mean_net = (realized / closes_raw) if closes_raw else None
    metric_passes = sum(1 for o in outcomes.values() if o == 'target')
    metric_losses = sum(1 for o in outcomes.values() if o == 'loss')
    val = {
        'entries_match': rec_entries == entries,
        'closes_match': closes == closes_raw,
        'net_match': net_cents == raw_net_cents,
        'outcome_keys_2760': len(outcomes) == PATH_STARTS,
        'metric_errors': errors,
        'metric_entries': rec_entries, 'raw_entries': entries,
        'metric_closes': closes, 'raw_closes': closes_raw,
        'metric_net_cents': net_cents, 'raw_net_cents': raw_net_cents,
    }
    val['ok'] = (val['entries_match'] and val['closes_match']
                 and val['net_match'] and val['outcome_keys_2760']
                 and errors == 0
                 and metric_passes == passes
                 and metric_losses == floor_hits)
    return {
        'row': name, 'ticket': ticket, 'goal': goal, 'hold': hold,
        'passes': passes, 'pass_rate_pct': round(100.0 * passes / PATH_STARTS, 4),
        'metric_passes': metric_passes, 'metric_losses': metric_losses,
        'floor_hits': floor_hits, 'unresolved': int(ts.get('unresolved_total') or 0),
        'median_days_to_pass': (round(statistics.median(pass_days), 4)
                                if pass_days else None),
        'mean_days_to_pass': (round(statistics.mean(pass_days), 4)
                              if pass_days else None),
        'earliest_pass_days': round(min(pass_days), 4) if pass_days else None,
        'latest_pass_days': round(max(pass_days), 4) if pass_days else None,
        'pass_day_records': len(pass_days),
        'entries': entries, 'closed_trades': closes_raw,
        'wins': int(cb.get('wins') or 0),
        'win_rate_pct': cb.get('win_rate_pct'),
        'net_per_trade': round(mean_net, 6) if mean_net is not None else None,
        'total_net': round(realized, 2),
        'worst_trade': round(worst_trade, 2) if worst_trade is not None else None,
        'max_open': max((int(r.get('max_open') or 0) for r in recs), default=0),
        'entries_tide': {k: int(tc.get('entries_tide_' + k) or 0)
                         for k in ('RISING', 'FLAT', 'OUT', 'UNKNOWN')},
        'exits_target': int(tc.get('exits_target') or 0),
        'exits_time': int(tc.get('exits_time') or 0),
        'exits_stop': int(tc.get('exits_stop') or 0),
        'exits_target_mark': int(tc.get('exits_target_mark') or 0),
        'entries_partial_fill': int(tc.get('entries_partial_fill') or 0),
        'crash_bid_depth_skips': int(tc.get('crash_bid_depth_skips') or 0),
        'metric_files': len(recs), 'det_files': len(det), 'boot_files': len(boot),
        'validation': val,
    }


def main():
    names = sorted(os.path.basename(d) for d in glob.glob(os.path.join(BASE, 'rows', 't*_g*_h*')))
    rows = [load_row(n) for n in names]
    rows = [r for r in rows if r]
    ranked = sorted(rows,
                    key=lambda r: (r['median_days_to_pass'] is None,
                                   r['median_days_to_pass'] or 0,
                                   r['floor_hits'], r['ticket'], r['hold']))
    rank_no = 0
    for r in ranked:
        if r['floor_hits'] < 100:
            rank_no += 1
            r['rank'] = rank_no
        else:
            r['rank'] = None
    qualified = [r for r in ranked if r['floor_hits'] < 100]
    over = [r for r in ranked if r['floor_hits'] >= 100]
    beaten = [r for r in rows if r['hold'] == 240 and r['median_days_to_pass'] is not None
              and r['median_days_to_pass'] < LIVE_REF['median_days']]
    hold480 = sorted([r for r in rows if r['hold'] == 480],
                     key=lambda r: (r['median_days_to_pass'] is None,
                                    r['median_days_to_pass'] or 0))
    all_ok = all(r['validation']['ok'] for r in rows)
    st = {'tag': TAG, 'tag_commit': TAG_COMMIT, 'live_ref': LIVE_REF,
          'rows': rows, 'ranked': ranked, 'qualified': qualified,
          'over_100': over, 'beaten_live': [r['row'] for r in beaten],
          'hold480': hold480, 'all_validation_ok': all_ok}
    with open(OUT_JSON, 'w', encoding='utf-8') as fh:
        json.dump(st, fh, indent=2)

    def f(x, spec, none='N/A'):
        return none if x is None else spec.format(x)

    def table(rlist):
        L = []
        L.append('| rank | ticket | goal % | hold min | passes / 2,760 | floor hits | '
                 'median days to pass | earliest pass days | win rate % | net $/trade |')
        L.append('|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
        for r in rlist:
            rank = str(r['rank']) if r.get('rank') else 'not ranked'
            cells = [rank, f'${r["ticket"]:,}', f'{r["goal"]}', f'{r["hold"]}',
                     f'{r["passes"]} ({r["pass_rate_pct"]:.4f}%)', f'{r["floor_hits"]}',
                     f(r['median_days_to_pass'], '{:.2f}'),
                     f(r['earliest_pass_days'], '{:.2f}'),
                     f(r['win_rate_pct'], '{:.2f}'),
                     f(r['net_per_trade'], '{:+.2f}')]
            L.append('| ' + ' | '.join(cells) + ' |')
        return L

    L = []
    a = L.append
    a('# Live $25k speed ladder on twin-freeze-6 (paper only)')
    a('')
    a(f'Tag `{TAG}` at commit `{TAG_COMMIT}` (worktree code = tag; no live file '
      'changed). Paper only; nothing sent to Rainforest or Rocky. Frozen tape '
      'and live folder `freeze_1_sb`.')
    a('')
    a('Entry and all non-listed settings are exactly the live $25k block from '
      'the tagged `console_tier_settings.json`: crash-bid limit 4.0% under the '
      'prior 1-minute close while flat on the 54-coin contest tape, 2 saved '
      'slots, depth gate ON and bar-volume fills ON with no depth tuning, 0.40% '
      'round trip, no stop, tide slots RISING 2 / FLAT 1 / OUT 1 from '
      '`fleet_tide.compute_tide()` in the twin, rotation arm R off, coin matrix '
      'arm B off, floor $24,250. 20 paths x 138 starts = 2,760 path-starts.')
    a('')
    a('Each row changes only the crash-bid ticket, the goal (+target_pct) and '
      'the hold; the matching sizing slot dollars follow the ticket. The 12 '
      'base rows are ticket $6,000 / $7,500 / $10,000 / $12,500 x goal +2% / '
      '+3% / +4% x hold 240 minutes. A 480-minute hold row is added only for '
      'each base row that beats the live shape on median days to pass '
      '(live shape median 547.69 days).')
    a('')
    a('## Results table (sorted by median days to pass; rank only when floor '
      'hits are under 100)')
    a('')
    L.extend(table(ranked))
    a('')
    if qualified:
        a(f'Rows ranked under the floor-hits-under-100 rule: {len(qualified)}.')
    else:
        a('No row has floor hits under 100, so no row gets a rank under the '
          'floor-hits-under-100 rule. All rows are shown above sorted by median '
          'days to pass and marked "not ranked".')
    a('')
    a(f'Live shape reference (PR #71): ticket $3,000, goal +2%, hold 240 min, '
      f'{LIVE_REF["passes"]} / 2,760 passes, {LIVE_REF["floor_hits"]} floor hits, '
      f'median {LIVE_REF["median_days"]:.2f} days to pass, earliest '
      f'{LIVE_REF["earliest_days"]:.2f} days, win rate {LIVE_REF["win_rate"]:.2f}%, '
      f'net per trade +${LIVE_REF["net_per_trade"]:.4f}.')
    a('')
    a('Base rows that beat the live shape on median days to pass: '
      + (', '.join(st['beaten_live']) if st['beaten_live'] else 'none') + '.')
    a('')
    a('## Details and validation')
    a('')
    for r in ranked:
        v = r['validation']
        a(f'- `{r["row"]}`: entries {r["entries"]}; closed {r["closed_trades"]}; '
          f'wins {r["wins"]}; total net ${r["total_net"]:+.2f}; worst trade '
          f'${r["worst_trade"]:.2f}; max open {r["max_open"]}/2; exits target '
          f'{r["exits_target"]} / time {r["exits_time"]} / stop {r["exits_stop"]}; '
          f'partial fills {r["entries_partial_fill"]}; metric files '
          f'{r["metric_files"]} ({r["det_files"]} det + {r["boot_files"]} boot), '
          f'errors {v["metric_errors"]}; entries match={v["entries_match"]}, '
          f'closes match={v["closes_match"]}, net match={v["net_match"]}, '
          f'outcome keys 2,760={v["outcome_keys_2760"]}; validation OK={v["ok"]}.')
    a('')
    a('Raw summary totals are compared with the sum of per-path metrics JSON '
      'files: entries, closes and net cents, plus 2,760 path-start outcomes.')
    a('')
    a('## Rerun')
    a('')
    a('```')
    a('python make_configs.py   # build the 12 hold-240 and 11 hold-480 configs')
    a('bash run_rows.sh base    # run the 12 hold-240 rows')
    a('bash run_rows.sh hold480 t6000:g2 t6000:g3 t6000:g4 t7500:g2 t7500:g3 t7500:g4 t10000:g2 t10000:g3 t10000:g4 t12500:g2 t12500:g3')
    a('python build_report.py')
    a('```')
    with open(OUT_MD, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    print('ROWS', len(rows), 'qualified', len(qualified), 'over100', len(over),
          'hold480', len(hold480))
    for r in ranked:
        print(r['rank'], r['row'], 'passes', r['passes'], 'floor', r['floor_hits'],
              'median', r['median_days_to_pass'], 'earliest', r['earliest_pass_days'],
              'win%', r['win_rate_pct'], 'net', r['net_per_trade'],
              'total_net', r['total_net'], 'worst', r['worst_trade'])
    print('BEATEN_LIVE', st['beaten_live'])
    print('ALL_VALIDATION_OK', all_ok)
    if not all_ok:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
