"""Build the rounded whale variants report on exact twin-freeze-5 (paper only)."""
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

# (name, dir_root, label, kind, extras)
ROWS = [
    ('whale_10k_5_60_guard_cap2', 'rows_v2',
     'V1: whale 5%/60m, block <=60 bars and <=2% below entry, stop cap 2%', 'v1', {}),
    ('whale_10k_5_60_guard_cap15', 'rows_v2',
     'V2: same as V1, stop cap 1.5%', 'v2', {}),
    ('whale_10k_5_60_support', 'rows_v2',
     'V3: whale 5%/60m first support, stop 1.5% or under support, goal push high', 'v3', {}),
    ('whale_10k_gap_2r', 'rows_v2',
     'V4: gap breakout, stop under gap low, target 2x risk', 'v4', {}),
    ('whale_10k_gap_fixed2', 'rows_v2',
     'V5: same gap breakout, fixed +2% goal', 'v5', {}),
    ('cmp_10k_crashbid_x5_g4_h480', 'rows',
     'Comparison: current live $10k crash-bid 5% bid, +4% goal, 480m hold', 'cmp', {}),
]


def _read(fn):
    try:
        with open(fn, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception as exc:
        return {'error': str(exc)}


def load_row(spec):
    name, root, label, kind, extras = spec
    row_dir = os.path.join(BASE, root, name)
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
        'name': name, 'label': label, 'kind': kind,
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
                       ('whale_target_fixed', 'whale_target_level', 'whale_target_cap')},
        'depth_skips': int(tc.get('whale_depth_skips') or 0),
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
    byname = {r['name']: r for r in rows}
    v1 = byname['whale_10k_5_60_guard_cap2']
    v2 = byname['whale_10k_5_60_guard_cap15']
    v3 = byname['whale_10k_5_60_support']
    v4 = byname['whale_10k_gap_2r']
    v5 = byname['whale_10k_gap_fixed2']
    cmp = byname['cmp_10k_crashbid_x5_g4_h480']
    variants = [v1, v2, v3, v4, v5]
    prov = {
        'tag': TAG, 'tag_commit': TAG_COMMIT, 'worktree': WORKTREE,
        'code_path': CODE_PATH, 'port_commit': None,
        'provenance_note': ('Exact tagged twin: twin-freeze-5 commit ' + TAG_COMMIT +
                            '; no port was used. Variants implemented in batch copy '
                            'runner_whale.py and whale_signal.py; no worktree file changed.'),
        'paper_only': True, 'no_push_at_run': True, 'no_merge': True,
        'no_live_change': True, 'no_restart': True, 'scoreboard_md_edited': False,
        'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'rules': {
            'tape': '1m tape, 54 contest coins; 20 paths x 138 starts = 2,760 path-starts',
            'tier': '10k', 'slots': 1, 'ticket_usd': 3000.0,
            'fee_round_trip_pct': 0.40, 'depth_gate': True, 'bar_volume_fills': True,
            'rotation': False, 'hold_cap_min': 480,
            'v1_v2_guard': 'Push 5% in 60m (same detection as whale). Block = last down candle strictly before push start, now searched within 60 bars before push start; skip setup if block low < entry_price*(1-2%) (entry_price is signal close; runner also skips if block low < fill*(1-2%)). Stop = max(block low*0.997, fill*(1-cap)), cap 2.0% V1 / 1.5% V2.',
            'v3_support': 'Push 5% in 60m. Support candidates: range edge = highest high of 120 bars before push start; or last higher 2-bar swing low before push start (centres at least 3 bars before push start, searched back 240 bars, higher than prior swing low). Nearer to push-end close (higher candidate below push-end close) is first support. Entry = first bar after push whose low touches support and close is above support. Stop = max(support*0.997, fill*(1-1.5%)). Goal = push high if above fill, else 480m cap.',
            'v4_v5_gap': 'Range high X = highest high of prior 120 valid bars, and highest high of last 30 bars before break is strictly below X (price ranged under X for at least 30 minutes). Break bar closes above X and leaves a gap when its low > high of candle two bars before (gap low=h[t-2], gap top=l[t]). First later bar overlapping gap (low<=gap top and high>=gap low) enters at gap top or bar open if lower; if price trades fully below gap low first, setup dies. Stop = gap low*0.997. V4 goal = entry + 2*(entry-stop); V5 goal = fill*1.02. 480m cap.',
        },
        'turns_definition': 'Turns = closed trades (round trips). Entries per start day = total entries / 2,760 path-starts (same convention as earlier tables). Win = closed trade with net cents > 0; win rate = wins / all closed trades.',
    }
    doc = {'provenance': prov, 'rows': rows}
    with open(os.path.join(BASE, 'whale_freeze5_v2.json'), 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2)
    L = []
    a = L.append
    a('# Rounded whale / first-support / gap variants on twin-freeze-5 (paper only)')
    a('')
    a(f"- Tag: `{TAG}` (`{TAG_COMMIT}`); no port commit.")
    a(f"- Code path: `{CODE_PATH}`; batch implementation `runner_whale.py`, `whale_signal.py`, `build_whale_events_v2.py`; no worktree file changed.")
    a('- Paper only: no live change by this job. `scoreboard.md` was not edited.')
    a('- Tape: 1m tape for all 54 contest coins; 20 paths x 138 starts = 2,760 path-starts; $10k tier, 1 slot of $3,000; 0.40% round trip; depth gate on; bar-volume fills; rotation off.')
    a('- Turns = closed trades (round trips). Entries per start day = total entries / 2,760 path-starts (same convention as earlier crash-bid tables). Win = closed trade with net cents > 0; win rate = wins / all closed trades.')
    a('')
    a('## Working definitions')
    a('')
    for k, v in prov['rules'].items():
        if k in ('v1_v2_guard', 'v3_support', 'v4_v5_gap'):
            a(f"- **{k}**: {v}")
    a('')
    a('## Results')
    a('')
    a('| Row | Turns | Entries / start day | Mean days to pass | Median days to pass | Passes / 2,760 | Floor hits | Worst trade $ | Win rate | Worst path $ | Wins | Losses | Zero-net | Mean win $ | Mean loss $ | Total net $ |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        a(f"| {r['label']} | {r['turns']} | {fmt(r['entries_per_start_day'])} | {fmt(r['mean_days_to_pass'])} | "
          f"{fmt(r['median_days_to_pass'])} | {r['passes']} ({r['pass_rate_pct']:.2f}%) | {r['floor_hits']} | "
          f"{usd(r['worst_trade'], True)} | {fmt(r['win_rate_pct'])}% | {fmt(r['worst_path'], '{:,.2f}')} | "
          f"{r['wins']} | {r['losses']} | {r['zero_net_trades']} | {usd(r['mean_win_usd'], True)} | "
          f"{usd(r['mean_loss_usd'])} | {usd(r['total_net_usd'])} |")
    a('')
    a('## Exit mix and filters')
    a('')
    a('| Row | Target exits | Stop exits | Time-cap exits | Target marks | Contest floor exits | Target level | Target fixed | Target cap | Depth skips | Guard skips | Bad-stop skips |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        e = r['exits']; m = r['target_mix']
        a(f"| {r['label']} | {e['exits_target']} | {e['exits_stop']} | {e['exits_time']} | {e['exits_target_mark']} | {e['exits_contest_floor']} | {m['whale_target_level']} | {m['whale_target_fixed']} | {m['whale_target_cap']} | {r['depth_skips']} | {r['guard_skips']} | {r['bad_stop_skips']} |")
    a('')
    a('## Plain answer')
    a('')
    a('- **Entries per start day and worst single trade for each variant:**')
    for r in variants:
        a(f"  - {r['label']}: {fmt(r['entries_per_start_day'])} entries per start day; worst single trade {usd(r['worst_trade'], True)}.")
    a(f"- Comparison crash-bid row: {fmt(cmp['entries_per_start_day'])} entries per start day; worst single trade {usd(cmp['worst_trade'], True)}.")
    a('')
    a('- **Against crash-bid:**')
    for r in variants:
        beats = (r['passes'] > cmp['passes'] and r['floor_hits'] <= cmp['floor_hits'] and r['total_net_usd'] > cmp['total_net_usd'])
        wr_beats = (r['win_rate_pct'] or 0.0) > (cmp['win_rate_pct'] or 0.0)
        a(f"  - {r['label']}: passes {r['passes']} vs {cmp['passes']}; floor hits {r['floor_hits']} vs {cmp['floor_hits']}; win rate {fmt(r['win_rate_pct'])}% vs {fmt(cmp['win_rate_pct'])}%; mean days to pass {fmt(r['mean_days_to_pass'])} vs {fmt(cmp['mean_days_to_pass'])}; total net {usd(r['total_net_usd'])} vs {usd(cmp['total_net_usd'])}. Beats crash-bid on passes/floors/net: {'YES' if beats else 'NO'}; higher win rate: {'YES' if wr_beats else 'NO'}.")
    best = max(variants, key=lambda r: (r['passes'], r['total_net_usd']))
    a(f"- **Best variant on passes:** {best['label']} with {best['passes']} passes, {best['floor_hits']} floor hits and {usd(best['total_net_usd'])} total net. None of the five variants is a live change; paper only.")
    a('')
    a('## Raw records vs metric files')
    a('')
    for r in rows:
        v = r['validation']
        a(f"- {r['name']}: files {r['metrics']['files']} ({r['metrics']['det_files']} det + {r['metrics']['boot_files']} boot); errors {v['errors']}; entries {r['metrics']['entries']} vs raw {r['raw']['entries']} match={v['entries_match']}; closes {r['metrics']['closes']} vs raw {r['raw']['turns']} match={v['turns_match']}; net cents {r['metrics']['net_cents']} vs raw {r['raw']['net_cents']} match={v['net_match']}; wins match={v['wins_match']}; losses match={v['losses_match']}; win_cents match={v['win_cents_match']}; loss_cents match={v['loss_cents_match']}; win+loss=net match={v['win_loss_sum_match']}; counts match={v['counts_match']}.")
    a('')
    with open(os.path.join(BASE, 'whale_freeze5_v2_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    for r in rows:
        print(r['name'], 'turns', r['turns'], 'entries/day', round(r['entries_per_start_day'], 3),
              'mean_days', r['mean_days_to_pass'], 'median', r['median_days_to_pass'],
              'passes', r['passes'], 'floor', r['floor_hits'], 'wr', round(r['win_rate_pct'], 2),
              'worst_trade', r['worst_trade'], 'worst_path', r['worst_path'], 'net', r['total_net_usd'],
              'exits', r['exits'], 'target_mix', r['target_mix'], 'guard_skips', r['guard_skips'],
              'val_ok', r['validation']['all_ok'])


if __name__ == '__main__':
    main()
