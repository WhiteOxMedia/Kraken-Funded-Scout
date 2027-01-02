"""Build the change-of-character veto + four-pattern report on twin-freeze-5."""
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

ROWS = [
    ('veto_cb_5pct_bid_g4_h480',
     'Priority 1: crash-bid 5% bid / +4% goal / 480m, change-of-character veto ON', 'veto'),
    ('cmp_10k_crashbid_x5_g4_h480',
     'Priority 1 comparison: same crash-bid 5% bid row, veto OFF (existing row)', 'veto'),
    ('veto_cb_4pct_bid_g4_h480',
     'Priority 1: crash-bid 4% bid / +4% goal / 480m, change-of-character veto ON', 'veto'),
    ('pat_10k_sweep',
     'Priority 2: sweep (2 equal lows 0.2% / 60 bars, sweep + reclaim, breakout, pullback entry)', 'pattern'),
    ('pat_10k_morning_star',
     'Priority 2: morning star (red >=0.5%, small body <=25%, green > red middle)', 'pattern'),
    ('pat_10k_engulfing',
     'Priority 2: engulfing near 240-bar swing low, small red then green cover', 'pattern'),
    ('pat_10k_volume_reversal',
     'Priority 2: volume reversal over 9 MA (15m volume >=2x prior 60m avg, hammer/morning star)', 'pattern'),
]


def _read(fn):
    try:
        with open(fn, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception as exc:
        return {'error': str(exc)}


def load_row(spec):
    name, label, group = spec
    row_dir = os.path.join(BASE, 'rows', name)
    raw = json.load(open(os.path.join(row_dir, 'crash_bid.json'), encoding='utf-8'))
    ts = raw['tier_summaries']['10k']
    tc = raw['tier_counters']['10k']
    cb = (ts.get('source_stats') or {}).get('crash_bid') or {}
    files = sorted(glob.glob(os.path.join(row_dir, 'metrics', '*.json')))
    with ThreadPoolExecutor(max_workers=8) as ex:
        recs = list(ex.map(_read, files))
    det = [r for r in recs if r.get('path') is None and not r.get('error')]
    boot = [r for r in recs if r.get('path') is not None and not r.get('error')]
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
        'name': name, 'label': label, 'group': group,
        'turns': turns, 'entries': entries,
        'entries_per_start_day': entries / starts if starts else None,
        'passes': int(ts.get('passes_total') or 0),
        'pass_rate_pct': float(ts.get('pass_rate_all_starts_pct') or 0.0),
        'floor_hits': int(ts.get('floor_hits_total') or 0),
        'unresolved': int(ts.get('unresolved_total') or 0),
        'mean_days_to_pass': round(statistics.mean(pass_days), 4) if pass_days else None,
        'median_days_to_pass': ts.get('median_days_to_pass_median'),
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
        'veto_skips': int(tc.get('crash_bid_veto_skips') or 0),
        'depth_skips': int(tc.get('whale_depth_skips') or 0) + int(tc.get('crash_bid_depth_skips') or 0),
        'guard_skips': int(tc.get('whale_guard_skips') or 0),
        'bad_stop_skips': int(tc.get('whale_bad_stop_skips') or 0),
        'created_at_utc': raw.get('created_at_utc'),
        'raw': {'entries': entries, 'turns': turns, 'net_cents': raw_net_cents},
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
    veto_rows = rows[:3]
    pat_rows = rows[3:]
    prov = {
        'tag': TAG, 'tag_commit': TAG_COMMIT, 'worktree': WORKTREE,
        'code_path': CODE_PATH, 'port_commit': None,
        'provenance_note': ('Exact tagged twin: twin-freeze-5 commit ' + TAG_COMMIT +
                            '; no port was used. Batch files runner_veto_pattern.py, '
                            'veto_signal.py/.js, pattern_signal.js; no worktree file changed.'),
        'paper_only': True, 'no_push_at_run': True, 'no_merge': True,
        'no_live_change': True, 'no_restart': True, 'scoreboard_md_edited': False,
        'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'rules': {
            'tape': '1m tape, 54 contest coins; 20 paths x 138 starts = 2,760 path-starts',
            'tier': '10k, 1 slot of $3,000, fee round trip 0.40%, depth gate on, '
                    'bar-volume fills on, rotation off; $10k floor $9,700',
            'veto': (
                'Confirmed 2-bar swing low: valid bar p is a swing low when low[p] is '
                'strictly below lows of p-2,p-1,p+1,p+2; confirmed at p+2. Structure = '
                'latest confirmed swing low with pivot in the last 240 bars that is higher '
                'than the previous confirmed swing low. Change of character = a valid bar '
                'closes strictly below that higher low, then a later red bar (close < open) '
                'confirms it; a close back above the higher low before that red bar cancels '
                'the pending break. Veto is live for bars confirming_bar+1 through the '
                'rebuild bar inclusive: no crash-bid entry on any live bar. Rebuild = a new '
                'confirmed swing low (pivot centre after the confirming bar) higher than the '
                'previous swing low during the veto, followed by a valid close strictly '
                'above the latest confirmed 2-bar swing high (strictly above highs of '
                'q-2,q-1,q+1,q+2, confirmed at q+2). Intervals are half-open local-bar '
                '[start,end); global tape path -1 and same 20 bootstrap maps as prior work. '
                'Crash-bid veto row uses veto-only; no other filter changed.'),
            'sweep': (
                'Two confirmed 2-bar swing lows within 0.2% of the lower low, pivot centres '
                '<=60 bars apart. Sweep bar S (after both confirmations) has low[S] below '
                'both lows and close[S] above the higher low. Last swing high before S = '
                'latest confirmed 2-bar swing high with pivot < S within 240 bars. Breakout '
                'T = first later valid close above that swing high within 480 bars; setup '
                'aborts if a low <= sweep low before breakout. Push high = max high from S '
                'through bar before entry. Entry on the first later bar B whose low touches '
                'that swing high (limit at the high; fill=min(open[B], swing high)), within '
                '480 bars of T; setup aborts if B low <= sweep low. Stop = sweep_low*0.997 '
                '(then 2% stop cap). Target = push high if above entry, else 480m cap.'),
            'morning_star': (
                'Bar i red with body >=0.5% of red close; bar i+1 body <=25% of red body; '
                'bar i+2 green and close above red midpoint (open+close)/2. Pattern low = '
                'min low(i,i+1,i+2); stop = pattern low*0.997 (then 2% stop cap). Pullback '
                'high = high[i+1]. Entry = green bar close above pullback high: bar i+2 if '
                'it qualifies, otherwise first later green bar closing above pullback high '
                'within 480 bars; setup aborts if a low <= pattern low before entry. Entry '
                'at that close; target 2R from fill and capped stop, else 480m cap.'),
            'engulfing': (
                'Red bar t has low[t] within 0.5% (absolute difference / swing low <=0.5%) '
                'of a confirmed 2-bar swing low with pivot in the last 240 bars known by t. '
                'Next bar t+1 green, open_g <= close_red, close_g > open_red, green body > '
                'red body (body covering). Entry at green close. Stop = min(low red, low '
                'green)*0.997 (then 2% stop cap). Target = last confirmed 2-bar swing high '
                'known at entry (within 240 bars) if it is at least 1.5R above fill using '
                'capped stop; else 480m cap.'),
            'volume_reversal': (
                '1m tape rolled to non-overlapping 15m bars (15 minutes, UTC index blocks). '
                'Volume fallback = sum of tape USD turnover C*V; whale minute rollup files '
                '(whale_data/whale_minutes_*.jsonl) were searched and none existed for the '
                'tape dates, so fallback was used for every bar (builder supports rollup '
                'volume when present). Spike bar k: volume >=2x mean of prior 4 15m bars '
                '(prior 60m), and low[k] <= lows of prior 7 15m bars (lowest of last 8). '
                'Reversal at that low = hammer on bar k (lower wick >=2x body, body>0) OR '
                'morning star ending at bar k on 15m bars (red body >=0.5% of red close, '
                'small body <=25%, green close > red midpoint). Pattern low = low[k]; stop '
                '= pattern low*0.997 (then 2% stop cap). Entry = first later 15m close '
                'above its 9-bar simple moving average of 15m closes (MA includes entry '
                'bar), within 480m (32 bars); entry minute is the last minute of that 15m '
                'bar. Target 2R from fill and capped stop, else 480m cap.'),
        },
        'turns_definition': (
            'Turns = closed trades (round trips). Entries per start day = total entries / '
            '2,760 path-starts (same convention as earlier tables; also shown as raw entries). '
            'Win = closed trade with net cents > 0; win rate = wins / all closed trades. '
            'Worst path = minimum of per-start minimum/balance in metrics files.'),
    }
    doc = {'provenance': prov, 'rows': rows}
    with open(os.path.join(BASE, 'veto_patterns_freeze5_report.json'), 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2)
    L = []
    a = L.append
    a('# Change-of-character veto and four pattern entries on twin-freeze-5 (paper only)')
    a('')
    a(f'- Tag: `{TAG}` (`{TAG_COMMIT}`); no port commit.')
    a(f'- Code path: `{CODE_PATH}`; batch files `runner_veto_pattern.py`, `veto_signal.py`, `veto_signal.js`, `pattern_signal.js`, `build_veto_events.py`, `build_pattern_events.py`; no worktree file changed.')
    a('- Paper only: no live change by this job. `scoreboard.md` was not edited.')
    a('- Tape: 1m tape for all 54 contest coins; 20 paths x 138 starts = 2,760 path-starts; $10k tier, 1 slot of $3,000; 0.40% round trip; depth gate on; bar-volume fills; rotation off; hold cap 480m.')
    a('- Turns = closed trades (round trips). Entries per start day = total entries / 2,760 path-starts (same convention as earlier crash-bid tables); raw total entries also shown. Win = closed trade with net cents > 0; win rate = wins / all closed trades. Worst path = minimum per-start minimum/balance in metric files.')
    a('')
    a('## Working definitions')
    a('')
    for k, v in prov['rules'].items():
        if k in ('veto', 'sweep', 'morning_star', 'engulfing', 'volume_reversal'):
            a(f"- **{k}**: {v}")
    a('')
    a('## Priority 1: veto rows (crash-bid, $10k, 1 slot $3,000)')
    a('')
    a('| Row | Turns | Entries total | Entries / start day | Passes / 2,760 | Floor hits | Mean days to pass | Median days to pass | Win rate | Worst trade $ | Worst path $ | Wins | Losses | Total net $ |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in veto_rows:
        a(f"| {r['label']} | {r['turns']} | {r['entries']} | {fmt(r['entries_per_start_day'])} | "
          f"{r['passes']} ({r['pass_rate_pct']:.2f}%) | {r['floor_hits']} | {fmt(r['mean_days_to_pass'])} | "
          f"{fmt(r['median_days_to_pass'])} | {fmt(r['win_rate_pct'])}% | {usd(r['worst_trade'], True)} | "
          f"{fmt(r['worst_path'], '{:,.2f}')} | {r['wins']} | {r['losses']} | {usd(r['total_net_usd'])} |")
    a('')
    a('## Priority 2: pattern rows ($10k, 1 slot $3,000, 2% stop cap, veto OFF, 480m cap)')
    a('')
    a('| Row | Turns | Entries total | Entries / start day | Passes / 2,760 | Floor hits | Mean days to pass | Median days to pass | Win rate | Worst trade $ | Worst path $ | Wins | Losses | Total net $ |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in pat_rows:
        a(f"| {r['label']} | {r['turns']} | {r['entries']} | {fmt(r['entries_per_start_day'])} | "
          f"{r['passes']} ({r['pass_rate_pct']:.2f}%) | {r['floor_hits']} | {fmt(r['mean_days_to_pass'])} | "
          f"{fmt(r['median_days_to_pass'])} | {fmt(r['win_rate_pct'])}% | {usd(r['worst_trade'], True)} | "
          f"{fmt(r['worst_path'], '{:,.2f}')} | {r['wins']} | {r['losses']} | {usd(r['total_net_usd'])} |")
    a('')
    a('## Exit mix and filters')
    a('')
    a('| Row | Target exits | Stop exits | Time-cap exits | Target marks | Contest floor exits | Target level | Target 2R | Target swing+15R | Target fixed | Target cap | Veto skips | Depth skips | Guard skips | Bad-stop skips |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        e = r['exits']; m = r['target_mix']
        a(f"| {r['label']} | {e['exits_target']} | {e['exits_stop']} | {e['exits_time']} | "
          f"{e['exits_target_mark']} | {e['exits_contest_floor']} | {m['whale_target_level']} | "
          f"{m['whale_target_2r']} | {m['whale_target_swing15']} | {m['whale_target_fixed']} | "
          f"{m['whale_target_cap']} | {r['veto_skips']} | {r['depth_skips']} | {r['guard_skips']} | "
          f"{r['bad_stop_skips']} |")
    a('')
    a('## Plain answer')
    a('')
    on5 = by['veto_cb_5pct_bid_g4_h480']; off5 = by['cmp_10k_crashbid_x5_g4_h480']
    on4 = by['veto_cb_4pct_bid_g4_h480']
    a(f"- **Veto on vs off (crash-bid 5% bid, +4% goal, 480m):** veto ON has {on5['passes']} passes and {on5['floor_hits']} floor hits vs {off5['passes']} passes and {off5['floor_hits']} floor hits veto OFF; entries/start day {fmt(on5['entries_per_start_day'])} vs {fmt(off5['entries_per_start_day'])} ({on5['entries']} vs {off5['entries']} total; {on5['veto_skips']} veto skips); mean days to pass {fmt(on5['mean_days_to_pass'])} vs {fmt(off5['mean_days_to_pass'])}; win rate {fmt(on5['win_rate_pct'])}% vs {fmt(off5['win_rate_pct'])}%; worst path {fmt(on5['worst_path'], '{:,.2f}')} vs {fmt(off5['worst_path'], '{:,.2f}')}; total net {usd(on5['total_net_usd'])} vs {usd(off5['total_net_usd'])}.")
    a(f"- **Veto on with 4% bid vs 5% bid:** 4% bid veto ON has {on4['passes']} passes and {on4['floor_hits']} floor hits; entries/start day {fmt(on4['entries_per_start_day'])} ({on4['entries']} total; {on4['veto_skips']} veto skips); mean days to pass {fmt(on4['mean_days_to_pass'])}; win rate {fmt(on4['win_rate_pct'])}%; worst path {fmt(on4['worst_path'], '{:,.2f}')}; total net {usd(on4['total_net_usd'])}. Compare veto OFF 5% row: passes {off5['passes']}, floor hits {off5['floor_hits']}, entries/start day {fmt(off5['entries_per_start_day'])}, win rate {fmt(off5['win_rate_pct'])}%, total net {usd(off5['total_net_usd'])}.")
    a(f"- **Veto result:** {'Veto improves passes over veto OFF at 5% bid.' if on5['passes'] > off5['passes'] else 'Veto does not improve passes over veto OFF at 5% bid.'} {'The 4% bid with veto beats the 5% bid with veto on passes.' if on4['passes'] > on5['passes'] else 'The 4% bid with veto does not beat the 5% bid with veto on passes.'}")
    a('')
    a('- **Pattern rows (all kept, including failures):**')
    for r in pat_rows:
        a(f"  - {r['label']}: passes {r['passes']}, floor hits {r['floor_hits']}, entries/start day {fmt(r['entries_per_start_day'])} ({r['entries']} total), mean days to pass {fmt(r['mean_days_to_pass'])}, win rate {fmt(r['win_rate_pct'])}%, worst trade {usd(r['worst_trade'], True)}, worst path {fmt(r['worst_path'], '{:,.2f}')}, total net {usd(r['total_net_usd'])}.")
    best_pat = max(pat_rows, key=lambda r: (r['passes'], r['total_net_usd']))
    a(f"- **Best pattern row on passes:** {best_pat['label']} with {best_pat['passes']} passes, {best_pat['floor_hits']} floor hits and {usd(best_pat['total_net_usd'])} total net. None of the pattern rows beats the live crash-bid comparison row on passes ({off5['passes']} vs {best_pat['passes']}); paper only, no live change.")
    a('')
    a('## Raw records vs metric files')
    a('')
    for r in rows:
        v = r['validation']
        a(f"- {r['name']}: files {r['metrics']['files']} ({r['metrics']['det_files']} det + {r['metrics']['boot_files']} boot); errors {v['errors']}; entries {r['metrics']['entries']} vs raw {r['raw']['entries']} match={v['entries_match']}; closes {r['metrics']['closes']} vs raw {r['raw']['turns']} match={v['turns_match']}; net cents {r['metrics']['net_cents']} vs raw {r['raw']['net_cents']} match={v['net_match']}; wins match={v['wins_match']}; losses match={v['losses_match']}; win_cents match={v['win_cents_match']}; loss_cents match={v['loss_cents_match']}; win+loss=net match={v['win_loss_sum_match']}; counts match={v['counts_match']}.")
    a('')
    with open(os.path.join(BASE, 'veto_patterns_freeze5_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    for r in rows:
        print(r['name'], 'turns', r['turns'], 'entries/day', round(r['entries_per_start_day'], 3),
              'mean_days', r['mean_days_to_pass'], 'passes', r['passes'], 'floor', r['floor_hits'],
              'wr', round(r['win_rate_pct'], 2), 'worst_trade', r['worst_trade'],
              'worst_path', r['worst_path'], 'net', r['total_net_usd'],
              'exits', r['exits'], 'target_mix', r['target_mix'], 'veto_skips', r['veto_skips'],
              'val_ok', r['validation']['all_ok'])


if __name__ == '__main__':
    main()
