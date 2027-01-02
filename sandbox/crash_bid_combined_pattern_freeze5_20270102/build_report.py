"""Build the combined support-reversal rule report on twin-freeze-5."""
import glob
import json
import os
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
PR61 = os.path.dirname(BASE) + r'\crash_bid_veto_patterns_freeze5_20270102'
TAG = 'twin-freeze-5'
TAG_COMMIT = 'e108158286a1815ccd29c72e1fe068e961a50405'
WORKTREE = r'C:\scout_twin\tmp_pack\wt_twin_freeze_5'
CODE_PATH = WORKTREE + r'\paper_twin_2026_12_29.py'

ROWS = [
    ('combined_alone', 'Combined rule alone', BASE),
    ('combined_resist', 'Combined rule + resistance-rejection veto', BASE),
    ('combined_choch', 'Combined rule + CHoCH veto', BASE),
]
COMPARE = [
    ('cmp_10k_crashbid_x5_g4_h480', 'PR #61 comparison: crash-bid 5% bid / +4% goal / 480m (no pattern)', PR61),
    ('pat_10k_sweep', 'PR #61 pattern row: sweep', PR61),
    ('pat_10k_morning_star', 'PR #61 pattern row: morning star', PR61),
    ('pat_10k_engulfing', 'PR #61 pattern row: engulfing', PR61),
    ('pat_10k_volume_reversal', 'PR #61 pattern row: volume reversal', PR61),
]


def _read(fn):
    try:
        with open(fn, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception as exc:
        return {'error': str(exc)}


def load_row(spec):
    name, label, root = spec
    row_dir = os.path.join(root, 'rows', name)
    raw = json.load(open(os.path.join(row_dir, 'crash_bid.json'), encoding='utf-8'))
    ts = raw['tier_summaries']['10k']
    tc = raw['tier_counters']['10k']
    cb = (ts.get('source_stats') or {}).get('crash_bid') or {}
    files = sorted(glob.glob(os.path.join(row_dir, 'metrics', '*.json')))
    with ThreadPoolExecutor(max_workers=8) as ex:
        recs = list(ex.map(_read, files))
    det = [r for r in recs if os.path.basename(r.get('_file', '')) == '']
    # deterministic files are day_NNN.json (no path key); bootstrap files boot_SDD_PP.json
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
    det_files = [f for f in files if os.path.basename(f).startswith('day_')]
    det_recs = [_read(f) for f in det_files]
    det_passes = sum(1 for r in det_recs if r.get('outcome') == 'target')
    det_starts = len(det_files)
    det_floor = sum(1 for r in det_recs if r.get('outcome') == 'loss')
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
        'name': name, 'label': label,
        'turns': turns, 'entries': entries,
        'entries_per_start_day': entries / starts if starts else None,
        'passes': int(ts.get('passes_total') or 0),
        'pass_rate_pct': float(ts.get('pass_rate_all_starts_pct') or 0.0),
        'det_passes': det_passes, 'det_starts': det_starts, 'det_floor': det_floor,
        'floor_hits': int(ts.get('floor_hits_total') or 0),
        'unresolved': int(ts.get('unresolved_total') or 0),
        'mean_days_to_pass': round(statistics.mean(pass_days), 4) if pass_days else None,
        'best_days_to_pass': round(min(pass_days), 4) if pass_days else None,
        'median_days_to_pass': round(statistics.median(pass_days), 4) if pass_days else None,
        'worst_trade': float(ts.get('worst_trade_usd') or 0.0),
        'worst_path': min(mins) if mins else None,
        'wins': wins, 'losses': losses, 'zero_net_trades': zeros,
        'win_rate_pct': 100.0 * wins / turns if turns else None,
        'mean_win_usd': win_cents / 100.0 / wins if wins else None,
        'mean_loss_usd': loss_cents / 100.0 / losses if losses else None,
        'total_net_usd': realized,
        'net_per_trade_usd': realized / turns if turns else None,
        'exits': {k: int(tc.get(k) or 0) for k in
                  ('exits_target', 'exits_stop', 'exits_time', 'exits_target_mark',
                   'exits_contest_floor')},
        'target_mix': {k: int(tc.get(k) or 0) for k in
                       ('whale_target_fixed', 'whale_target_level', 'whale_target_2r',
                        'whale_target_swing15', 'whale_target_cap')},
        'veto_skips': int(tc.get('whale_veto_skips') or 0) + int(tc.get('crash_bid_veto_skips') or 0),
        'depth_skips': int(tc.get('whale_depth_skips') or 0) + int(tc.get('crash_bid_depth_skips') or 0),
        'guard_skips': int(tc.get('whale_guard_skips') or 0),
        'bad_stop_skips': int(tc.get('whale_bad_stop_skips') or 0),
        'created_at_utc': raw.get('created_at_utc'),
        'raw': {'entries': entries, 'turns': turns, 'net_cents': raw_net_cents},
        'metrics': {'entries': entries_m, 'closes': closes_m, 'net_cents': net_m,
                    'wins': wins_m, 'losses': losses_m, 'win_cents': win_cents_m,
                    'loss_cents': loss_cents_m, 'files': len(recs),
                    'det_files': len(det_files), 'boot_files': len(recs) - len(det_files),
                    'errors': errors},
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
    comp = [load_row(spec) for spec in COMPARE]
    by = {r['name']: r for r in rows}
    done = {
        'tag': TAG, 'tag_commit': TAG_COMMIT, 'worktree': WORKTREE,
        'code_path': CODE_PATH, 'port_commit': None,
        'paper_only': True, 'no_live_change': True, 'no_restart': True,
        'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'rules': {
            'tape': '1m tape, 54 contest coins; 20 paths x 138 starts = 2,760 path-starts',
            'tier': '10k, 1 slot of $3,000, fee round trip 0.40%, depth gate on, '
                    'bar-volume fills on, rotation off; $10k floor $9,700; hold cap 480m',
            'support': 'Confirmed 2-bar swing low: low[p] strictly below lows of '
                       'p-2,p-1,p+1,p+2, confirmed at p+2, pivot in the last 240 '
                       'one-minute bars known at the signal bar; pattern low within '
                       '0.5% of the swing low level (abs(pattern_low - swing_low)/swing_low <= 0.005).',
            'signals': {
                'volume_reversal_priority_1': 'PR #61 volume reversal: 15m bars, volume '
                    '(tape C*V) >= 2x mean of prior 4 15m bars, low lowest of last 8 15m '
                    'bars, hammer (lower wick >= 2x body, body>0) or 15m morning star at '
                    'that low (this is the hammer over the 9-period moving average leg); '
                    'pattern low = 15m bar low; support checked at the 15m bar close; '
                    'entry at the first later 15m close above the 9-bar simple moving '
                    'average of 15m closes within 480m; entry minute = last minute of '
                    'that 15m bar; entry price = that 15m close.',
                'sweep_priority_2': 'PR #61 sweep: two confirmed 2-bar swing lows within '
                    '0.2% of the lower low and pivot centres <= 60 bars apart; sweep bar S '
                    'after both confirmations has low[S] below both lows and close[S] '
                    'above the higher low; support checked at low[S]; entry at close[S]; '
                    'pattern low = low[S]. No breakout or pullback wait in the combined rule.',
                'engulfing_priority_3': 'PR #61 bullish engulfing: red bar t with low[t] at '
                    'support (within 0.5% of confirmed swing low known by t in last 240 '
                    'bars); next bar g green, open[g] <= close[t], close[g] > open[t], '
                    'green body > red body; entry at close[g]; pattern low = min(low[t], low[g]).',
                'morning_star_priority_4': 'PR #61 morning star: bar i red with body >= 0.5% '
                    'of red close, bar i+1 body <= 25% of red body, bar j=i+2 green and close '
                    'above red midpoint (open+close)/2; support checked at pattern low = '
                    'min(low[i], low[i+1], low[j]); entry at close[j]. No pullback-high wait '
                    'in the combined rule.',
            },
            'priority': 'One position per coin. Highest priority signal wins: volume '
                        'reversal > sweep > engulfing > morning star. Same coin and same '
                        'minute collapses to the highest priority signal; events are ordered '
                        'by minute then priority so the one slot takes the higher priority.',
            'stop': 'Pattern low * 0.997, capped at 2% below fill (runner stop cap 2.0).',
            'goal': '2R = fill + 2 * (fill - capped stop); else close at the 480-minute cap. '
                    'Stop is checked before target inside a bar (same runner order as PR #61).',
            'fill_cost': 'Same runner fill and cost model as PR #61 pattern rows: entry limit '
                         'at signal candle close, honest bar-volume depth fill toward bar high, '
                         '0.40% round-trip contest fee, depth gate on.',
            'resistance_veto': 'Resistance level = confirmed 2-bar swing high (high[p] strictly '
                'above highs of p-2,p-1,p+1,p+2, confirmed p+2) with pivot in the last 240 '
                'one-minute bars known at bar t. Rejection bar t: bar low below the level, bar '
                'high within 0.5% of the level, body > 0 and upper wick (high - max(open,close)) '
                '>= 2x body. A rejection blocks buys on bars t through t+30 inclusive (30 minutes '
                'after the rejection bar) when the buy entry price is within 0.5% of that '
                'resistance level and the entry bar close is not above it. A buy at support (not '
                'within 0.5% of the rejected resistance) is still allowed; an entry bar close '
                'above the resistance level is allowed.',
            'choch_veto': 'PR #61 change-of-character intervals (veto_events.npz, same tape and '
                '20 path maps, half-open local-bar [start,end)): confirmed 2-bar swing low; '
                'structure = latest confirmed swing low in last 240 bars higher than the previous '
                'one; a close below it then a later red close confirms the change of character; '
                'veto from the next bar until a new higher low and a close above the latest '
                'confirmed swing high; no entry on a live veto bar for all 54 coins.',
        },
        'rows': rows, 'comparison': comp,
    }
    with open(os.path.join(BASE, 'combined_pattern_freeze5.json'), 'w', encoding='utf-8') as fh:
        json.dump(done, fh, indent=2)

    L = []
    a = L.append
    a('# Combined support-reversal rule on twin-freeze-5 (paper only)')
    a('')
    a(f'- Tag: `{TAG}` (`{TAG_COMMIT}`); no port commit.')
    a(f'- Code path: `{CODE_PATH}`; batch files `runner_combined.py`, `combined_signal.js`, '
      '`build_combined_events.py`; no worktree file changed.')
    a('- Paper only: no live change by this job. No setting change. Old scoreboard rows are '
      'not rewritten.')
    a('- Bed: same as PR #61 pattern rows: 1m tape for all 54 contest coins; 20 paths x 138 '
      'starts = 2,760 path-starts; $10k tier, 1 slot of $3,000; 0.40% round trip; depth gate '
      'on; bar-volume fills; rotation off; hold cap 480m; $10k floor $9,700.')
    a('- Rows are combined events filtered to support, with the same runner fill and cost '
      'model as PR #61. Row 2 uses a resistance-rejection filtered event stream; row 3 uses '
      'the PR #61 CHoCH veto intervals on the same combined event stream.')
    a('')
    a('## Combined rule definitions')
    a('')
    a(f"- **Support:** {done['rules']['support']}")
    a(f"- **Signals:** {done['rules']['priority']}")
    for k in ('volume_reversal_priority_1', 'sweep_priority_2', 'engulfing_priority_3',
              'morning_star_priority_4'):
        a(f"  - {k}: {done['rules']['signals'][k]}")
    a(f"- **Stop:** {done['rules']['stop']}")
    a(f"- **Goal:** {done['rules']['goal']}")
    a(f"- **Fill and cost:** {done['rules']['fill_cost']}")
    a(f"- **Resistance-rejection veto (row 2):** {done['rules']['resistance_veto']}")
    a(f"- **CHoCH veto (row 3):** {done['rules']['choch_veto']}")
    a('')
    a('## Results')
    a('')
    a('| Row | Closed trades | Win rate | Passes / 2,760 | Deterministic day-file passes / 138 | Floor hits | '
      'Mean days to pass | Best days to pass | Median days to pass | Net per trade | Total net $ | '
      'Entries | Veto skips |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows + comp:
        a(f"| {r['label']} | {r['turns']} | {fmt(r['win_rate_pct'])}% | "
          f"{r['passes']} ({fmt(r['pass_rate_pct'])}%) | {r['det_passes']} / {r['det_starts']} | "
          f"{r['floor_hits']} | {fmt(r['mean_days_to_pass'])} | {fmt(r['best_days_to_pass'])} | "
          f"{fmt(r['median_days_to_pass'])} | {usd(r['net_per_trade_usd'], True)} | "
          f"{usd(r['total_net_usd'])} | {r['entries']} | {r['veto_skips']} |")
    a('')
    a('Best days to pass = minimum days to pass across the passing path-starts. Passes / 2,760 = '
      'all path-starts that ended target (same convention as PR #61). Deterministic day-file '
      'passes / 138 = outcome target among the 138 day_*.json metric files (one deterministic '
      'run per start day); bootstrap paths add the rest. For the PR #61 crash-bid comparison '
      'the deterministic day files are all unresolved, so its passes show under / 2,760. Win '
      'rate = closed trades with net cents > 0 divided by all closed trades.')
    a('')
    a('## Exit mix')
    a('')
    a('| Row | Target exits | Stop exits | Time-cap exits | Target marks | Contest floor exits | '
      'Target 2R | Target level | Target swing+15R | Target fixed | Target cap | Depth skips | '
      'Bad-stop skips |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows + comp:
        e = r['exits']; m = r['target_mix']
        a(f"| {r['label']} | {e['exits_target']} | {e['exits_stop']} | {e['exits_time']} | "
          f"{e['exits_target_mark']} | {e['exits_contest_floor']} | {m['whale_target_2r']} | "
          f"{m['whale_target_level']} | {m['whale_target_swing15']} | {m['whale_target_fixed']} | "
          f"{m['whale_target_cap']} | {r['depth_skips']} | {r['bad_stop_skips']} |")
    a('')
    a('## Plain answer')
    a('')
    ca = by['combined_alone']
    cr = by['combined_resist']
    cc = by['combined_choch']
    cb = comp[0]
    a(f"- **Combined rule alone:** {ca['turns']} closed trades, win rate {fmt(ca['win_rate_pct'])}%, "
      f"{ca['passes']} passes / 2,760 ({fmt(ca['pass_rate_pct'])}%; {ca['det_passes']}/138 start days), "
      f"{ca['floor_hits']} floor hits, mean days to pass {fmt(ca['mean_days_to_pass'])}, best days "
      f"to pass {fmt(ca['best_days_to_pass'])}, net per trade {usd(ca['net_per_trade_usd'], True)}, "
      f"total net {usd(ca['total_net_usd'])}. Compare crash-bid 5% bid: {cb['turns']} closed trades, "
      f"win rate {fmt(cb['win_rate_pct'])}%, {cb['passes']} passes, {cb['floor_hits']} floor hits, "
      f"mean days to pass {fmt(cb['mean_days_to_pass'])}, net per trade {usd(cb['net_per_trade_usd'], True)}.")
    a(f"- **Combined + resistance-rejection veto:** {cr['turns']} closed trades, win rate "
      f"{fmt(cr['win_rate_pct'])}%, {cr['passes']} passes / 2,760 ({cr['det_passes']}/138 start days), "
      f"{cr['floor_hits']} floor hits, mean days to pass {fmt(cr['mean_days_to_pass'])}, best days "
      f"to pass {fmt(cr['best_days_to_pass'])}, net per trade {usd(cr['net_per_trade_usd'], True)}, "
      f"total net {usd(cr['total_net_usd'])}. Vs alone: passes {cr['passes'] - ca['passes']:+d}, "
      f"floor hits {cr['floor_hits'] - ca['floor_hits']:+d}, net per trade "
      f"{usd((cr['net_per_trade_usd'] or 0) - (ca['net_per_trade_usd'] or 0), True)}.")
    a(f"- **Combined + CHoCH veto:** {cc['turns']} closed trades, win rate {fmt(cc['win_rate_pct'])}%, "
      f"{cc['passes']} passes / 2,760 ({cc['det_passes']}/138 start days), {cc['floor_hits']} floor "
      f"hits, mean days to pass {fmt(cc['mean_days_to_pass'])}, best days to pass "
      f"{fmt(cc['best_days_to_pass'])}, net per trade {usd(cc['net_per_trade_usd'], True)}, total net "
      f"{usd(cc['total_net_usd'])} ({cc['veto_skips']} veto skips). Vs alone: passes "
      f"{cc['passes'] - ca['passes']:+d}, floor hits {cc['floor_hits'] - ca['floor_hits']:+d}, net "
      f"per trade {usd((cc['net_per_trade_usd'] or 0) - (ca['net_per_trade_usd'] or 0), True)}.")
    best = max(rows, key=lambda r: (r['passes'], r['total_net_usd']))
    a(f"- **Best combined row on passes:** {best['label']} with {best['passes']} passes, "
      f"{best['floor_hits']} floor hits, {usd(best['total_net_usd'])} total net and "
      f"{usd(best['net_per_trade_usd'], True)} net per trade.")
    a('')
    a('## Raw records vs metric files')
    a('')
    for r in rows + comp:
        v = r['validation']
        a(f"- {r['name']}: files {r['metrics']['files']} ({r['metrics']['det_files']} det + "
          f"{r['metrics']['boot_files']} boot); errors {v['errors']}; entries {r['metrics']['entries']} "
          f"vs raw {r['raw']['entries']} match={v['entries_match']}; closes {r['metrics']['closes']} vs "
          f"raw {r['raw']['turns']} match={v['turns_match']}; net cents {r['metrics']['net_cents']} vs "
          f"raw {r['raw']['net_cents']} match={v['net_match']}; wins match={v['wins_match']}; losses "
          f"match={v['losses_match']}; win_cents match={v['win_cents_match']}; loss_cents "
          f"match={v['loss_cents_match']}; win+loss=net match={v['win_loss_sum_match']}; counts "
          f"match={v['counts_match']}.")
    a('')
    with open(os.path.join(BASE, 'combined_pattern_freeze5_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    for r in rows:
        print(r['name'], 'turns', r['turns'], 'wr', round(r['win_rate_pct'] or 0, 2),
              'passes', r['passes'], 'det', f"{r['det_passes']}/{r['det_starts']}",
              'floor', r['floor_hits'], 'mean_days', r['mean_days_to_pass'],
              'best_days', r['best_days_to_pass'], 'net/trade', round(r['net_per_trade_usd'] or 0, 4),
              'total_net', r['total_net_usd'], 'val_ok', r['validation']['all_ok'])


if __name__ == '__main__':
    main()
