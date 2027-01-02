"""Build the all-in guard crash-bid report on exact twin-freeze-5 (paper only)."""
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

# name, label, kind
ROWS = [
    ('ai_ref_25000', 'All-in reference ($25,000 one slot, hold 240, loss guard)', 'ref'),
    ('ai_coin_loss_skip', '1. Coin-day loss skip (+ hold 240, loss guard)', 'row'),
    ('ai_stop_bid_1pct', '2. Exit at 1% loss to bid price (+ hold 240, loss guard)', 'row'),
    ('ai_hold120', '3. Hold 120 (+ loss guard)', 'row'),
    ('ai_goal3', '4. Goal 3% (+ hold 240, loss guard)', 'row'),
]


def _read(fn):
    try:
        with open(fn, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception as exc:
        return {'error': str(exc)}


def load_row(spec):
    name, label, kind = spec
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
    paths = raw.get('per_tier_paths') or []
    pass_days = [float(x) for p in paths for x in (p.get('pass_days_all') or [])]
    loss_days = [float(x) for p in paths for x in (p.get('loss_days_all') or [])]
    unres_days = [float(x) for p in paths for x in (p.get('unresolved_days_all') or [])]
    mins = []
    for r in good:
        if r.get('min') is not None and r.get('balance') is not None:
            mins.append(min(float(r['min']), float(r['balance'])))
    starts = int(ts.get('starts_total') or STARTS)
    exits_time = int(tc.get('exits_time') or 0)
    exits_floor = int(tc.get('exits_contest_floor') or 0)
    exits_stop_bid = int(tc.get('exits_stop_bid') or 0)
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
        'name': name, 'label': label, 'kind': kind,
        'bid_x': 3.0, 'ticket': 25000, 'slots': 1,
        'turns': turns, 'entries': entries,
        'fills_per_start': entries / starts if starts else None,
        'passes': int(ts.get('passes_total') or 0),
        'pass_rate_pct': float(ts.get('pass_rate_all_starts_pct') or 0.0),
        'floor_hits': int(ts.get('floor_hits_total') or 0),
        'unresolved': int(ts.get('unresolved_total') or 0),
        'mean_days_to_pass': round(statistics.mean(pass_days), 4) if pass_days else None,
        'median_days_to_pass': ts.get('median_days_to_pass_median'),
        'min_pass_days': round(min(pass_days), 4) if pass_days else None,
        'pass_le_7d': sum(1 for d in pass_days if d <= 7.0 + 1e-9),
        'pass_le_14d': sum(1 for d in pass_days if d <= 14.0 + 1e-9),
        'pass_le_30d': sum(1 for d in pass_days if d <= 30.0 + 1e-9),
        'pass_le_60d': sum(1 for d in pass_days if d <= 60.0 + 1e-9),
        'pass_le_120d': sum(1 for d in pass_days if d <= 120.0 + 1e-9),
        'floor_le_7d': sum(1 for d in loss_days if d <= 7.0 + 1e-9),
        'floor_le_14d': sum(1 for d in loss_days if d <= 14.0 + 1e-9),
        'loss_days_count': len(loss_days),
        'unres_days_count': len(unres_days),
        'pass_days_count': len(pass_days),
        'worst_trade': float(ts.get('worst_trade_usd') or 0.0),
        'worst_path': min(mins) if mins else None,
        'wins': wins, 'losses': losses, 'zero_net_trades': zeros,
        'win_rate_pct': 100.0 * wins / turns if turns else None,
        'mean_win_usd': win_cents / 100.0 / wins if wins else None,
        'mean_loss_usd': loss_cents / 100.0 / losses if losses else None,
        'total_net_usd': realized,
        'exits': {'time_cap': exits_time, 'contest_floor': exits_floor,
                  'stop_bid': exits_stop_bid},
        'hold_cap_share_pct': cap_share,
        'coin_loss_skips': int(tc.get('coin_loss_day_skips') or 0),
        'gap': {'sum_min': gap_sum, 'count': gap_count, 'avg_min': avg_gap_min},
        'created_at_utc': raw.get('created_at_utc'),
        'raw': {'entries': entries, 'turns': turns, 'net_cents': raw_net_cents},
        'metrics': {'entries': entries_m, 'closes': closes_m, 'net_cents': net_m,
                    'wins': wins_m, 'losses': losses_m, 'win_cents': win_cents_m,
                    'loss_cents': loss_cents_m, 'files': len(recs), 'errors': errors,
                    'gap_count': gap_count},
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
    base = by['ai_ref_25000']
    new_rows = [r for r in rows if r['kind'] == 'row']
    prov = {
        'tag': TAG, 'tag_commit': TAG_COMMIT, 'worktree': WORKTREE,
        'code_path': CODE_PATH,
        'provenance_note': ('Exact tagged twin: twin-freeze-5 commit ' + TAG_COMMIT +
                            '; batch runner_slots_depth.py copied from the verified freeze-5 '
                            'ticket-ladder runner and extended with paper-only coin-loss-day '
                            'skip and stop-to-bid flags; no worktree file changed.'),
        'paper_only': True, 'no_push_at_run': True, 'no_live_change': True,
        'no_restart': True, 'scoreboard_md_edited': False,
        'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'rules': {
            'base': '54 contest pairs, tide table 2 RISING / 1 FLAT / 1 OUT, bid 3.0%, '
                    'goal 2%, hold 240m, no stop, loss guard (2 losing trades in one UTC '
                    'tape day then no entries until next day), $25k tier, floor $24,250, '
                    'one slot of $25,000 all in, depth gate on, bar-volume fills, rotation '
                    'off, 0.40% round-trip fee, 20 paths x 138 starts = 2,760 path-starts.',
            'rows': '',
            'day_distribution': 'Counts are from the existing all-in row per_tier_paths '
                                'pass_days_all and loss_days_all arrays (no rerun): number of '
                                'the 2,760 path-starts that passed by each day limit, and '
                                'number that hit the floor by each day limit.',
            'stop_bid_row': 'Row 2 changes exits only: it adds a stop exit at 1% below the '
                            'bid price (limit_px * 0.99). If the bar low touches that level '
                            'on any bar after the entry bar, the position closes at '
                            'min(bar open, stop level). The existing goal 2% target, hold '
                            '240m cap and floor exits are unchanged; loss guard stays on.',
            'coin_loss_skip_row': 'Row 1 adds: if a coin closes a losing trade on a UTC '
                                  'tape day, new bids on that same coin are skipped for the '
                                  'rest of that UTC day. Other coins can still bid.',
            'loss_guard_day': 'UTC tape day = global tape minute // 1440; the day boundary '
                              'is the global tape day, matching the 1,440-minute day blocks.',
        },
        'definitions': ('Turns = closed trades (round trips). Win rate = wins / all closed '
                        'trades. Mean win/loss are per winning/losing closed trade. Worst '
                        'path = minimum per-start minimum/balance in metrics files.'),
    }
    doc = {'provenance': prov, 'rows': rows}
    with open(os.path.join(BASE, 'allin_guard_freeze5.json'), 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2)
    L = []
    a = L.append
    a('# All-in crash-bid guard tests on twin-freeze-5 (paper only)')
    a('')
    a(f'- Tag: `{TAG}` (`{TAG_COMMIT}`); no port commit.')
    a(f'- Code path: `{CODE_PATH}`; batch runner `runner_slots_depth.py`; no worktree file changed.')
    a('- Paper only: no live change by this job. `scoreboard.md` was not edited.')
    a('- Base: 54 contest pairs, tide 2/1/1, bid 3.0%, goal 2%, hold 240m, no stop, loss guard, $25k tier, floor $24,250, one slot of $25,000 all in; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.')
    a('')
    a('## Working definitions')
    a('')
    for k, v in prov['rules'].items():
        if v:
            a(f'- **{k}**: {v}')
    a('')
    a('## Existing all-in row: day distribution (no rerun)')
    a('')
    a('| Measure | Count of 2,760 starts |')
    a('|---|---:|')
    a(f"| Passed inside 7 days | {base['pass_le_7d']} |")
    a(f"| Passed inside 14 days | {base['pass_le_14d']} |")
    a(f"| Passed inside 30 days | {base['pass_le_30d']} |")
    a(f"| Passed inside 60 days | {base['pass_le_60d']} |")
    a(f"| Passed inside 120 days | {base['pass_le_120d']} |")
    a(f"| Hit the floor inside 7 days | {base['floor_le_7d']} |")
    a(f"| Hit the floor inside 14 days | {base['floor_le_14d']} |")
    a('')
    a(f"Source counts: {base['pass_days_count']} pass days, {base['loss_days_count']} floor days, {base['unres_days_count']} unresolved days (sum {base['pass_days_count'] + base['loss_days_count'] + base['unres_days_count']}).")
    a('')
    a('## Results')
    a('')
    a('| Row | Passes / 2,760 | Floor hits | Unresolved | Mean days | Median days | Win rate | Mean win $ | Mean loss $ | Worst path $ | Pass <=7d | Pass <=14d | Pass <=30d | Floor hits <=7d |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        a(f"| {r['label']} | {r['passes']} ({r['pass_rate_pct']:.2f}%) | {r['floor_hits']} | "
          f"{r['unresolved']} | {fmt(r['mean_days_to_pass'])} | {fmt(r['median_days_to_pass'])} | "
          f"{fmt(r['win_rate_pct'])}% | {usd(r['mean_win_usd'], True)} | {usd(r['mean_loss_usd'])} | "
          f"{fmt(r['worst_path'], '{:,.2f}')} | {r['pass_le_7d']} | {r['pass_le_14d']} | "
          f"{r['pass_le_30d']} | {r['floor_le_7d']} |")
    a('')
    a('## Extra detail and validation')
    a('')
    a('| Row | Fills / start | Avg gap (min) | Stop-bid exits | Floor exits | Coin-day skips | Total net $ | Validation |')
    a('|---|---:|---:|---:|---:|---:|---:|---|')
    for r in rows:
        e = r['exits']
        a(f"| {r['label']} | {fmt(r['fills_per_start'])} | {fmt(r['gap']['avg_min'])} | "
          f"{e['stop_bid']} | {e['contest_floor']} | {r['coin_loss_skips']} | "
          f"{usd(r['total_net_usd'])} | {'OK' if r['validation']['all_ok'] else 'FAIL'} |")
    a('')
    a('## Plain answer')
    a('')
    qual = [r for r in new_rows if r['pass_rate_pct'] > 75.0 + 1e-9 and r['pass_le_7d'] > 0]
    if qual:
        best = max(qual, key=lambda r: (r['pass_le_7d'], r['pass_rate_pct']))
        a(f"- **Can any row keep more than 75% passes while giving a real number of seven-day passes?** Yes. {best['label']} gives {best['passes']} passes ({best['pass_rate_pct']:.2f}%) and {best['pass_le_7d']} seven-day passes ({best['floor_hits']} floor hits, {best['floor_le_7d']} floor hits inside 7 days, mean {fmt(best['mean_days_to_pass'])} days).")
        if len(qual) > 1:
            a('- Other qualifying rows: ' + '; '.join(f"{r['label']} ({r['passes']} passes, {r['pass_rate_pct']:.2f}%, {r['pass_le_7d']} seven-day passes)" for r in qual if r['name'] != best['name']) + '.')
    else:
        bestpr = max(new_rows, key=lambda r: (r['pass_rate_pct'], r['pass_le_7d']))
        a(f"- **Can any row keep more than 75% passes while giving a real number of seven-day passes?** No. The highest pass rate among the new rows is {bestpr['label']} at {bestpr['pass_rate_pct']:.2f}% ({bestpr['passes']} passes), with {bestpr['pass_le_7d']} seven-day passes. The all-in reference has {base['pass_rate_pct']:.2f}% passes and {base['pass_le_7d']} seven-day passes. No row reaches 75% passes.")
    for r in rows:
        a(f"- **{r['label']}:** {r['passes']} passes ({r['pass_rate_pct']:.2f}%), {r['floor_hits']} floor hits, {r['unresolved']} unresolved, mean {fmt(r['mean_days_to_pass'])} days, median {fmt(r['median_days_to_pass'])} days, win rate {fmt(r['win_rate_pct'])}%, mean win {usd(r['mean_win_usd'], True)}, mean loss {usd(r['mean_loss_usd'])}, worst path {fmt(r['worst_path'], '{:,.2f}')}, passes <=7d {r['pass_le_7d']}, <=14d {r['pass_le_14d']}, <=30d {r['pass_le_30d']}, floor hits <=7d {r['floor_le_7d']}.")
    a('')
    a('## Validation')
    a('')
    a('Raw summary totals are compared with the sum of per-path metrics JSON files: entries, closes/turns, net cents, wins, losses, win/loss cents, win+loss sum, win/loss/zero counts, and fill-gap count (entries minus one per path).')
    a('')
    for r in rows:
        bad = [k for k, v in r['validation'].items() if k not in ('errors', 'all_ok') and not v]
        a(f"- **{r['label']}:** {'all checks pass' if r['validation']['all_ok'] else 'FAIL: ' + ', '.join(bad)}; metric files {r['metrics']['files']}, errors {r['validation']['errors']}, entries {r['raw']['entries']}, turns {r['raw']['turns']}, net cents {r['raw']['net_cents']}, fill gaps {r['metrics']['gap_count']}.")
    with open(os.path.join(BASE, 'allin_guard_freeze5_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
