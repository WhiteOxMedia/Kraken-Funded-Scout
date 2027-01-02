"""Build the whale/order-block report on exact twin-freeze-5 (paper only)."""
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
    ('whale_10k_3_30_struct', 'Push 3% in 30m, stop below block, goal unmitigated level',
     3.0, 30, 0.0),
    ('whale_10k_5_60_struct', 'Push 5% in 60m, stop below block, goal unmitigated level',
     5.0, 60, 0.0),
    ('whale_10k_3_30_fixed2', 'Push 3% in 30m, stop below block, fixed +2% goal',
     3.0, 30, 2.0),
    ('cmp_10k_crashbid_x5_g4_h480', 'Current live $10k crash-bid 5% bid, +4% goal, 480m hold',
     5.0, None, 4.0),
]


def _read(fn):
    try:
        with open(fn, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception as exc:
        return {'error': str(exc)}


def load_row(spec):
    name, label, bid_or_x, push_n, target = spec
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
        'name': name, 'label': label,
        'rule': ('crash-bid' if name.startswith('cmp_') else 'whale'),
        'bid_pct': bid_or_x if name.startswith('cmp_') else None,
        'push_x_pct': None if name.startswith('cmp_') else bid_or_x,
        'push_n_min': push_n, 'target_pct_or_fixed': target,
        'turns': turns, 'entries': entries, 'entries_per_start_day': entries / starts if starts else None,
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
        'whale_target_mix': {k: int(tc.get(k) or 0) for k in
                             ('whale_target_fixed', 'whale_target_level', 'whale_target_cap')},
        'whale_depth_skips': int(tc.get('whale_depth_skips') or 0),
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


def main():
    rows = [load_row(spec) for spec in ROWS]
    byname = {r['name']: r for r in rows}
    cmp = byname['cmp_10k_crashbid_x5_g4_h480']
    w3 = byname['whale_10k_3_30_struct']
    w5 = byname['whale_10k_5_60_struct']
    wf = byname['whale_10k_3_30_fixed2']
    prov = {
        'tag': TAG, 'tag_commit': TAG_COMMIT, 'worktree': WORKTREE,
        'code_path': CODE_PATH, 'port_commit': None,
        'provenance_note': ('Exact tagged twin: twin-freeze-5 commit ' + TAG_COMMIT +
                            ' contains crash-bid paper mode and arm T tide code. No port was used. '
                            'The whale rule is implemented in the batch runner copy '
                            'runner_whale.py plus whale_signal.py; no file in the worktree was changed.'),
        'paper_only': True, 'no_push': True, 'no_merge': True,
        'no_live_change': True, 'no_restart': True, 'scoreboard_md_edited': False,
        'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'rules': {
            'tape': '1m tape, 54 contest coins', 'paths': 20, 'start_days': 138,
            'path_starts': 2760, 'tier': '10k', 'slots': 1, 'ticket_usd': 3000.0,
            'fee_round_trip_pct': 0.40, 'depth_gate': True, 'bar_volume_fills': True,
            'rotation': False, 'hold_cap_min': 480,
            'entry_rule': {
                'push': 'close[t] >= close[t-N]*(1+X/100), all bars t-N..t valid, new crossing at t (condition false at t-1). Start s=t-N; push high=max high[s..t]. Pairs: X=3% N=30; X=5% N=60.',
                'order_block': 'Last down candle (close<open) strictly before push start s, within 120 bars. Block low/high are that candle low/high.',
                'setup': 'After push, wait up to 480 minutes for a bar whose low<=block high and high>=block low (pullback into block). Rejection = a bar at/after pullback that touches the block (low<=block high) and closes above block low (close>block low).',
                'last_swing_high': 'Latest confirmed 2-bar swing high strictly below the push high, with centre before the first pullback bar. A 2-bar swing high is a valid bar whose high is strictly above the 2 bars before and the 2 bars after; it is confirmed 2 bars later. Search back up to 120 bars before push start; if none, skip setup.',
                'entry': 'First bar after rejection whose close is strictly above the last swing high; same bar can be rejection and entry. Fill at that bar close with the depth gate and bar-volume fill walk.',
                'stop': 'block low * (1 - 0.003), i.e. 0.3% just below block low; exit at min(open, stop) if the bar low reaches it.',
                'unmitigated_level': 'A push high not exceeded (high > level) by any later bar since that push. Goal at entry is the nearest active unmitigated level above entry close (the push own level if still active); if none exists, no price goal and the 480m cap applies.',
                'goal_variant': 'The fixed +2% row uses entry fill price * 1.02 instead of the unmitigated level; stop and 480m cap unchanged.',
                'time_cap': '480 minutes after entry for every trade when target/stop not hit; exit at close.',
                'fill_fee': 'Entry cost from the runner bar-volume depth walk from close toward bar high, limited by bar V; hourly depth cap same formula as crash-bid for all 54 coins; 0.40% round-trip contest fee on exit.',
            },
        },
        'turns_definition': 'Turns = closed trades (round trips). Entries per start day = total entries across 2,760 path-starts / 2,760 (same convention as earlier crash-bid tables).',
        'win_definition': 'Win = closed trade with net cents > 0. Win rate = wins / all closed trades. Loss = net < 0; zero-net trades are in the denominator.',
    }
    doc = {'provenance': prov, 'rows': rows}
    with open(os.path.join(BASE, 'whale_freeze5.json'), 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2)
    L = []
    a = L.append
    a('# Whale / order-block entry on frozen twin-freeze-5 (paper only)')
    a('')
    a(f"- Tag: `{TAG}` (`{TAG_COMMIT}`); no port commit; exact tag contains crash-bid and arm T tide code.")
    a(f"- Code path: `{CODE_PATH}`. Rule implemented in batch copy `{os.path.join(BASE, 'runner_whale.py')}` and `whale_signal.py`; precomputed path events in `whale_events_*.npz`. No worktree file changed.")
    a('- Paper only: no push, no merge, no live change, no restart. `scoreboard.md` was not edited.')
    a('- Tape: 1m tape for all 54 contest coins; 20 paths x 138 starts = 2,760 path-starts; $10k tier, 1 slot of $3,000; 0.40% round trip; depth gate on; bar-volume fills; rotation off.')
    a('- Turns = closed trades (round trips). Entries per start day = total entries / 2,760 path-starts (same convention as earlier crash-bid tables). Win = closed trade with net cents > 0; win rate = wins / all closed trades.')
    a('')
    a('## Working definitions')
    a('')
    for k, v in prov['rules']['entry_rule'].items():
        a(f"- **{k}**: {v}")
    a('')
    a('## Results')
    a('')
    a('| Row | Turns | Entries / start day | Mean days to pass | Median days to pass | Passes / 2,760 | Floor hits | Worst trade $ | Win rate | Worst path $ | Wins | Losses | Zero-net | Mean win $ | Mean loss $ | Total net $ |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    def usd(v, plus=False):
        if v is None:
            return 'N/A'
        sign = '+' if (plus and v >= 0) else ('-' if v < 0 else '')
        return f"{sign}${abs(v):,.2f}"
    for r in rows:
        a(f"| {r['label']} | {r['turns']} | {fmt(r['entries_per_start_day'])} | {fmt(r['mean_days_to_pass'])} | "
          f"{fmt(r['median_days_to_pass'])} | {r['passes']} ({r['pass_rate_pct']:.2f}%) | {r['floor_hits']} | "
          f"{usd(r['worst_trade'], True)} | {fmt(r['win_rate_pct'])}% | {fmt(r['worst_path'], '{:,.2f}')} | "
          f"{r['wins']} | {r['losses']} | {r['zero_net_trades']} | {usd(r['mean_win_usd'], True)} | "
          f"{usd(r['mean_loss_usd'])} | {usd(r['total_net_usd'])} |")
    a('')
    a('## Exit mix and target mix')
    a('')
    a('| Row | Target exits | Stop exits | Time-cap exits | Target marks | Contest floor exits | Whale target level | Whale target fixed | Whale target cap | Depth skips |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        e = r['exits']; m = r['whale_target_mix']
        a(f"| {r['label']} | {e['exits_target']} | {e['exits_stop']} | {e['exits_time']} | {e['exits_target_mark']} | {e['exits_contest_floor']} | {m['whale_target_level']} | {m['whale_target_fixed']} | {m['whale_target_cap']} | {r['whale_depth_skips']} |")
    a('')
    a('## Plain answer')
    a('')
    # Frequency: compare whale entries/start day against crash-bid and each other.
    maxw = max((w3['entries_per_start_day'] or 0.0), (w5['entries_per_start_day'] or 0.0), (wf['entries_per_start_day'] or 0.0))
    a(f"- **Does the whale entry fire often enough to matter?** It fires, but far less often than crash-bid, so it is not often enough to matter as a replacement for crash-bid. The whale rows made {w3['entries']:,}, {w5['entries']:,}, and {wf['entries']:,} entries, or {fmt(w3['entries_per_start_day'])}, {fmt(w5['entries_per_start_day'])}, and {fmt(wf['entries_per_start_day'])} entries per start-day (path-start) versus {cmp['entries']:,} entries and {fmt(cmp['entries_per_start_day'])} per start-day for crash-bid. That is {100.0*w3['entries']/cmp['entries']:.1f}%, {100.0*w5['entries']/cmp['entries']:.1f}%, and {100.0*wf['entries']/cmp['entries']:.1f}% of crash-bid entries. There are enough trades to measure the rule (7,021 to 11,267 closed trades), but not enough activity to be a drop-in replacement.")
    a(f"- **Structure target vs fixed +2% (both on 3%/30m push):** pass count {w3['passes']} structural vs {wf['passes']} fixed; floor hits {w3['floor_hits']} vs {wf['floor_hits']}; win rate {fmt(w3['win_rate_pct'])}% vs {fmt(wf['win_rate_pct'])}%; total net ${w3['total_net_usd']:,.2f} vs ${wf['total_net_usd']:,.2f}; worst trade {w3['worst_trade']:+,.2f} vs {wf['worst_trade']:+,.2f}. The structural goal did not help net or win rate: {w3['whale_target_mix']['whale_target_cap']:,} of {w3['turns']:,} entries ({100.0*w3['whale_target_mix']['whale_target_cap']/w3['turns']:.1f}%) had no active unmitigated level and depended on the 480m cap; the cap exits were {w3['exits']['exits_time']:,}.")
    a(f"- **Why the floors:** the 0.3%-below-block stop can be far below entry because the last down candle before the push can be an old, far-away bar. Worst trades were {w3['worst_trade']:+,.2f}, {w5['worst_trade']:+,.2f}, and {wf['worst_trade']:+,.2f} on a $3,000 ticket versus {cmp['worst_trade']:+,.2f} for crash-bid. Stop exits were {w3['exits']['exits_stop']:,}, {w5['exits']['exits_stop']:,}, and {wf['exits']['exits_stop']:,}. A single outsized stop loss can take a large part of the $300 floor cushion.")
    for r in (w3, w5, wf):
        beats = (r['passes'] > cmp['passes'] and r['floor_hits'] <= cmp['floor_hits'] and r['total_net_usd'] > cmp['total_net_usd'])
        wr_beats = (r['win_rate_pct'] or 0.0) > (cmp['win_rate_pct'] or 0.0)
        a(f"- **{r['label']} vs crash-bid:** passes {r['passes']} vs {cmp['passes']}; floor hits {r['floor_hits']} vs {cmp['floor_hits']}; win rate {fmt(r['win_rate_pct'])}% vs {fmt(cmp['win_rate_pct'])}%; mean days to pass {fmt(r['mean_days_to_pass'])} vs {fmt(cmp['mean_days_to_pass'])}; total net ${r['total_net_usd']:,.2f} vs ${cmp['total_net_usd']:,.2f}; worst trade {r['worst_trade']:+,.2f} vs {cmp['worst_trade']:+,.2f}. Beats crash-bid on passes, floor hits and total net: {'YES' if beats else 'NO'}. Higher win rate: {'YES' if wr_beats else 'NO'}.")
    a('- **Verdict:** NO whale row beats the comparison crash-bid row. Crash-bid passes 2,736 of 2,760 starts with 24 floor hits; the best whale row (5%/60m) passes 151 with 2,609 floor hits. Only 5%/60m has positive total net (+$83,098.83), but it still loses 94.5% of starts to the floor and has a 39.38% win rate and -$1,458.12 worst trade.')
    a('')
    a('## Needed from Anthony')
    a('')
    a('- No live change was made; whale is paper-only and not recommended for live on these numbers.')
    a('- Decide whether to keep whale as a research side probe (5%/60m is the only positive-net row) or drop it. If continuing, define a risk guard for the block stop: require the order block to be close/recent, or cap stop distance (e.g. max % from entry) so one trade cannot lose $1,300-$2,000 on a $3,000 ticket.')
    a('- Confirm whether the 0.3% offset below block low is intended as the only stop rule or whether a maximum stop distance is allowed. Current exact rule produced the worst-trade and floor results above.')
    a('')
    a('## Raw records vs metric files')
    a('')
    for r in rows:
        v = r['validation']
        a(f"- {r['name']}: files {r['metrics']['files']} ({r['metrics']['det_files']} det + {r['metrics']['boot_files']} boot); errors {v['errors']}; entries {r['metrics']['entries']} vs raw {r['raw']['entries']} match={v['entries_match']}; closes {r['metrics']['closes']} vs raw {r['raw']['turns']} match={v['turns_match']}; net cents {r['metrics']['net_cents']} vs raw {r['raw']['net_cents']} match={v['net_match']}; wins match={v['wins_match']}; losses match={v['losses_match']}; win_cents match={v['win_cents_match']}; loss_cents match={v['loss_cents_match']}; win+loss=net match={v['win_loss_sum_match']}; counts match={v['counts_match']}.")
    a('')
    with open(os.path.join(BASE, 'whale_freeze5_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    for r in rows:
        print(r['name'], 'turns', r['turns'], 'entries/day', round(r['entries_per_start_day'], 3),
              'mean_days', r['mean_days_to_pass'], 'median', r['median_days_to_pass'],
              'passes', r['passes'], 'floor', r['floor_hits'], 'wr', round(r['win_rate_pct'], 2),
              'worst_trade', r['worst_trade'], 'worst_path', r['worst_path'], 'net', r['total_net_usd'],
              'exits', r['exits'], 'target_mix', r['whale_target_mix'], 'val_ok', r['validation']['all_ok'])
    print('verdict maxw', maxw)


if __name__ == '__main__':
    main()
