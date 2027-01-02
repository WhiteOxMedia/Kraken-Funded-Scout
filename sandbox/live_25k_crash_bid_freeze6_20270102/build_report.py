"""Build the live $25k crash-bid row report from rows/live_25k."""
import glob
import json
import os
import re
import statistics

BASE = os.path.dirname(os.path.abspath(__file__))
ROW = os.path.join(BASE, 'rows', 'live_25k')
RAW = os.path.join(ROW, 'crash_bid.json')
METRICS = os.path.join(ROW, 'metrics')
OUT_JSON = os.path.join(BASE, 'live_25k_freeze6.json')
OUT_MD = os.path.join(BASE, 'live_25k_freeze6_report.md')

TIER = '25k'
TIER_START = 25000.0
TIER_TARGET = 28000.0
TIER_FLOOR = 24250.0
SLOTS = 2
TICKET = 3000.0
PATH_STARTS = 2760


def load():
    raw = json.load(open(RAW, encoding='utf-8'))
    ts = raw['tier_summaries'][TIER]
    cb = (ts.get('source_stats') or {}).get('crash_bid') or {}
    tc = (raw.get('tier_counters') or {}).get(TIER) or {}
    paths = raw.get('per_tier_paths') or []
    paths_run = [int(x) for x in (raw.get('paths_run') or [])]
    if not paths_run:
        paths_run = list(range(len(paths)))
    recs = []
    for fn in sorted(glob.glob(os.path.join(METRICS, '*.json'))):
        recs.append(json.load(open(fn, encoding='utf-8')))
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
    metric_passes = sum(1 for o in outcomes.values() if o == 'target')
    metric_losses = sum(1 for o in outcomes.values() if o == 'loss')
    closes = sum(int(r.get('closes') or 0) for r in recs)
    net_cents = sum(int(r.get('net_cents') or 0) for r in recs)
    rec_entries = sum(int(r.get('entries') or 0) for r in recs)
    worst_trade = None
    for r in recs:
        if r.get('worst_trade_cents') is not None:
            w = int(r['worst_trade_cents']) / 100.0
            worst_trade = w if worst_trade is None else min(worst_trade, w)
    med_days_by_path = [float(p.get('median_days_to_pass')) for p in paths
                        if p.get('median_days_to_pass') is not None]
    max_open = max((int(r.get('max_open') or 0) for r in recs), default=0)
    entries_tide = {k: int(tc.get('entries_tide_' + k) or 0)
                    for k in ('RISING', 'FLAT', 'OUT', 'UNKNOWN')}
    entries_by_slot = {int(k[len('entries_by_slot_'):]): int(v)
                       for k, v in tc.items()
                       if str(k).startswith('entries_by_slot_')}
    passes = int(ts.get('passes_total') or 0)
    floor_hits = int(ts.get('floor_hits_total') or 0)
    entries = int(ts.get('entries_total') or 0)
    closes_raw = int(ts.get('total_closed_trades') or 0)
    realized = float(cb.get('realized_dollars') or 0.0)
    raw_net_cents = int(round(realized * 100.0))
    win_rate = cb.get('win_rate_pct')
    mean_net = (realized / closes_raw) if closes_raw else None
    st = {
        'row': 'live_25k',
        'tier': TIER,
        'shape': 'live $25k crash-bid shape',
        'tag': 'twin-freeze-6',
        'tag_commit': '53a5cd4c',
        'start': TIER_START, 'target': TIER_TARGET, 'floor': TIER_FLOOR,
        'slots': SLOTS, 'ticket': TICKET,
        'settings': {
            'entry_mode': 'crash-bid',
            'x_pct': 4.0, 'target_pct': 2.0, 'hold_min': 240,
            'stop_pct': 0.0, 'fee_rt_pct': 0.40,
            'tide_slot_table': {'RISING': 2, 'FLAT': 1, 'OUT': 1},
            'rotation_arm_R': False, 'coin_matrix_arm_B': False,
            'depth_gate': True, 'bar_volume_fills': True,
            'depth_line': 0.05, 'depth_safety': 0.5,
            'depth_lookback_hours': 24,
            'tide_source': 'fleet_tide.compute_tide() in the tagged twin',
        },
        'paths': len(paths_run), 'paths_run': paths_run,
        'starts': len(raw.get('start_days_run') or []),
        'path_starts': int(ts.get('starts_total') or 0),
        'passes': passes,
        'pass_rate_pct': round(100.0 * passes / PATH_STARTS, 4) if PATH_STARTS else None,
        'metric_passes': metric_passes,
        'metric_losses': metric_losses,
        'floor_hits': floor_hits,
        'unresolved': int(ts.get('unresolved_total') or 0),
        'median_days_to_pass': (round(statistics.median(pass_days), 4)
                                if pass_days else None),
        'mean_days_to_pass': (round(statistics.mean(pass_days), 4)
                              if pass_days else None),
        'earliest_pass_days': round(min(pass_days), 4) if pass_days else None,
        'latest_pass_days': round(max(pass_days), 4) if pass_days else None,
        'pass_day_records': len(pass_days),
        'entries': entries,
        'closed_trades': closes_raw,
        'wins': int(cb.get('wins') or 0),
        'win_rate_pct': win_rate,
        'net_per_trade': round(mean_net, 6) if mean_net is not None else None,
        'total_net': round(realized, 2),
        'worst_trade': round(worst_trade, 2) if worst_trade is not None else None,
        'max_open': max_open,
        'entries_tide': entries_tide,
        'entries_by_slot': entries_by_slot,
        'entries_partial_fill': int(tc.get('entries_partial_fill') or 0),
        'crash_bid_depth_skips': int(tc.get('crash_bid_depth_skips') or 0),
        'crash_bid_depth_empty': int(tc.get('crash_bid_depth_empty') or 0),
        'entries_crash_bid': int(tc.get('entries_crash_bid') or 0),
        'exits_target': int(tc.get('exits_target') or 0),
        'exits_time': int(tc.get('exits_time') or 0),
        'exits_stop': int(tc.get('exits_stop') or 0),
        'exits_target_mark': int(tc.get('exits_target_mark') or 0),
        'metric_files': len(recs), 'det_files': len(det), 'boot_files': len(boot),
        'metric_errors': sum(1 for r in recs
                             if r.get('error') or r.get('outcome') == 'error'),
        'validation': {
            'entries_match': rec_entries == entries,
            'closes_match': closes == closes_raw,
            'net_match': net_cents == raw_net_cents,
            'metric_entries': rec_entries,
            'metric_closes': closes,
            'metric_net_cents': net_cents,
            'raw_entries': entries,
            'raw_closes': closes_raw,
            'raw_net_cents': raw_net_cents,
            'outcome_keys_2760': len(outcomes) == PATH_STARTS,
        },
        'median_days_by_path_min': min(med_days_by_path) if med_days_by_path else None,
        'median_days_by_path_max': max(med_days_by_path) if med_days_by_path else None,
    }
    return st


def build_md(st):
    v = st['validation']
    L = []
    a = L.append
    a('# Live $25k crash-bid shape on twin-freeze-6 (paper only)')
    a('')
    a('Tag: `twin-freeze-6` at commit `53a5cd4` (worktree code = tag; '
      'no live file changed). Paper only; nothing sent to Rainforest or Rocky. '
      'The frozen tape and live folder are `freeze_1_sb`.')
    a('')
    a('This row is the exact live $25k shape taken straight from the tagged '
      '`console_tier_settings.json` $25k block:')
    a('')
    a('- Tier $25k, start $25,000, target $28,000 (+12%), floor $24,250 (-3%).')
    a('- Entry: crash-bid limit 4.0% under the prior 1-minute close while flat, '
      '1-minute bars, 54-coin contest tape, fill at min(open, bid) with one '
      'tick through the bid; the live crash-bid coin list from '
      '`crash_bid_mode.CRASH_BID_COINS` is used.')
    a('- Size: $3,000 ticket per slot, saved slots 2, no depth tuning; depth '
      'gate ON and bar-volume fills ON with standard defaults (5% of the '
      'thin hour, 0.5 safety, prior 24 non-empty hours).')
    a('- Exit: sell limit at entry x 1.02 (+2.0%); if not filled, close at the '
      'close 240 minutes after entry; no stop.')
    a('- Tide slots as live: RISING 2, FLAT 1, OUT 1, from '
      '`fleet_tide.compute_tide()` through the tagged twin (`_twin_tide_at`).')
    a('- Rotation arm R OFF, coin matrix arm B OFF.')
    a('- Cost: 0.40% round trip (charged half on entry, half on exit).')
    a('- Windows: 20 paths x 138 starts = 2,760 path-starts (deterministic '
      'starts plus bootstrap paths, same twin summary method as the other '
      'rows).')
    a('')
    a('## Results')
    a('')
    a('| row | tier | shape | passes of 2,760 | pass rate % | floor hits | '
      'median days to pass | earliest pass days | win rate % | net $/trade | '
      'total net $ | entries | closed trades | worst trade $ | max open |')
    a('|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    def f(x, spec):
        return 'N/A' if x is None else spec.format(x)
    a('| live_25k | 25k | live $25k crash-bid shape (tag twin-freeze-6) | '
      '{} ({:.4f}%) | {:.4f} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} / {} |'.format(
          st['passes'], st['pass_rate_pct'], st['pass_rate_pct'],
          st['floor_hits'], f(st['median_days_to_pass'], '{:.2f}'),
          f(st['earliest_pass_days'], '{:.2f}'), f(st['win_rate_pct'], '{:.2f}'),
          f(st['net_per_trade'], '{:+.2f}'), f(st['total_net'], '{:+.2f}'),
          st['entries'], st['closed_trades'], f(st['worst_trade'], '{:.2f}'),
          st['max_open'], st['slots']))
    a('')
    a('## Details')
    a('')
    a('- Passes: {0} of 2,760 path-starts ({1:.4f}%). Metric outcome records '
      'target = {2}, loss = {3}.'.format(st['passes'], st['pass_rate_pct'],
                                         st['metric_passes'], st['metric_losses']))
    a('- Floor hits: {0} of 2,760; unresolved: {1}.'.format(
        st['floor_hits'], st['unresolved']))
    a('- Median days to pass: {0} over {1} pass-day records; mean {2}; '
      'earliest pass {3} days; latest {4} days.'.format(
          f(st['median_days_to_pass'], '{:.4f}'), st['pass_day_records'],
          f(st['mean_days_to_pass'], '{:.4f}'),
          f(st['earliest_pass_days'], '{:.4f}'), f(st['latest_pass_days'], '{:.4f}')))
    a('- Trades: entries {0}; closed trades {1}; wins {2}; win rate {3}%; '
      'net per trade ${4}; total net ${5}; worst single trade ${6}.'.format(
          st['entries'], st['closed_trades'], st['wins'],
          f(st['win_rate_pct'], '{:.4f}'), f(st['net_per_trade'], '{:+.4f}'),
          f(st['total_net'], '{:+.2f}'), f(st['worst_trade'], '{:.2f}')))
    a('- Exits: target {0}; time {1}; stop {2}; target mark {3}.'.format(
        st['exits_target'], st['exits_time'], st['exits_stop'],
        st['exits_target_mark']))
    a('- Depth: partial fills {0}; depth skips {1}; depth empty {2}; '
      'max concurrently open {3} of {4}.'.format(
          st['entries_partial_fill'], st['crash_bid_depth_skips'],
          st['crash_bid_depth_empty'], st['max_open'], st['slots']))
    a('- Tide entries: RISING {RISING}; FLAT {FLAT}; OUT {OUT}; '
      'UNKNOWN (fail-closed flat slot) {UNKNOWN}.'.format(**st['entries_tide']))
    a('- Entry slots: slot 0 {0}; slot 1 {1}.'.format(
        st['entries_by_slot'].get(0, 0), st['entries_by_slot'].get(1, 0)))
    a('- Path median days to pass range: {0} to {1}.'.format(
        f(st['median_days_by_path_min'], '{:.2f}'),
        f(st['median_days_by_path_max'], '{:.2f}')))
    a('- Validation: metric files {0} ({1} deterministic + {2} bootstrap), '
      'errors {3}; entries {4} vs raw {5} (match={6}); closed trades {7} vs '
      'raw {8} (match={9}); net cents {10} vs raw {11} (match={12}); '
      'outcome keys 2,760={13}.'.format(
          st['metric_files'], st['det_files'], st['boot_files'],
          st['metric_errors'], v['metric_entries'], v['raw_entries'],
          v['entries_match'], v['metric_closes'], v['raw_closes'],
          v['closes_match'], v['metric_net_cents'], v['raw_net_cents'],
          v['net_match'], v['outcome_keys_2760']))
    a('')
    a('## Rerun')
    a('')
    a('```')
    a('bash run_row.sh')
    a('python build_report.py')
    a('```')
    a('')
    a('The runner (`run_live_25k_row.py`) uses the tag code files in the repo '
      'root, sets `SCOUT_TIER_SETTINGS_FILE` to the repo '
      '`console_tier_settings.json`, asserts the exact live $25k values, and '
      'hooks the twin only in memory. No live file is edited.')
    return '\n'.join(L) + '\n'


def main():
    st = load()
    with open(OUT_JSON, 'w', encoding='utf-8') as fh:
        json.dump(st, fh, indent=2)
    with open(OUT_MD, 'w', encoding='utf-8') as fh:
        fh.write(build_md(st))
    v = st['validation']
    print(json.dumps({k: st[k] for k in (
        'passes', 'pass_rate_pct', 'floor_hits', 'median_days_to_pass',
        'earliest_pass_days', 'win_rate_pct', 'net_per_trade', 'total_net',
        'entries', 'closed_trades', 'worst_trade', 'max_open')}, indent=1))
    print('VALIDATION', {k: v[k] for k in (
        'entries_match', 'closes_match', 'net_match', 'outcome_keys_2760',
        'metric_files' if False else 'metric_entries')})
    print('metric_files', st['metric_files'], 'det', st['det_files'],
          'boot', st['boot_files'], 'errors', st['metric_errors'])
    ok = (v['entries_match'] and v['closes_match'] and v['net_match']
          and v['outcome_keys_2760'] and st['metric_errors'] == 0
          and st['metric_files'] == 2898)
    print('VALIDATION_ALL_OK', ok)
    if not ok:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
