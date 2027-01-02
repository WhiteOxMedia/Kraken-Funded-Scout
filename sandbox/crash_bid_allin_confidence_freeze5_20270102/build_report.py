"""Build the all-in confidence-score report on exact twin-freeze-5 (paper only)."""
import glob
import hashlib
import json
import os
import stat
import statistics
from collections import Counter
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
TAG = 'twin-freeze-5'
TAG_COMMIT = 'e108158286a1815ccd29c72e1fe068e961a50405'
WORKTREE = r'C:\scout_twin\tmp_pack\wt_twin_freeze_5'
CODE_PATH = WORKTREE + r'\paper_twin_2026_12_29.py'
STARTS = 2760
ROW = 'ai_conf_25000'
REF_ROW = (r'C:\scout_twin\scout_sandbox\fast_1k_ideas'
           r'\crash_bid_allin_guard_freeze5_20270102\rows\ai_ref_25000')


def _read(fn):
    with open(fn, encoding='utf-8') as fh:
        return json.load(fh)


def load_metrics(row_dir):
    files = sorted(glob.glob(os.path.join(row_dir, 'metrics', '*.json')))
    return [(os.path.basename(f), _read(f)) for f in files]


def load_row(row_dir):
    raw = _read(os.path.join(row_dir, 'crash_bid.json'))
    recs = load_metrics(row_dir)
    ts = raw['tier_summaries']['25k']
    tc = raw['tier_counters']['25k']
    cb = (ts.get('source_stats') or {}).get('crash_bid') or {}
    good = [r for _, r in recs if not r.get('error')]
    entries_m = sum(int(r.get('entries') or 0) for r in good)
    closes_m = sum(int(r.get('closes') or 0) for r in good)
    net_m = sum(int(r.get('net_cents') or 0) for r in good)
    wins_m = sum(int(r.get('wins') or 0) for r in good)
    losses_m = sum(int(r.get('losses') or 0) for r in good)
    win_cents_m = sum(int(r.get('win_cents') or 0) for r in good)
    loss_cents_m = sum(int(r.get('loss_cents') or 0) for r in good)
    trades = []
    for fn, r in recs:
        for t in (r.get('trades') or []):
            t2 = dict(t)
            t2['_file'] = fn
            trades.append(t2)
    trade_net = sum(int(t.get('net_cents') or 0) for t in trades)
    trade_wins = sum(1 for t in trades if int(t.get('net_cents') or 0) > 0)
    trade_losses = sum(1 for t in trades if int(t.get('net_cents') or 0) < 0)
    trade_none = sum(1 for t in trades if t.get('conf') is None)
    entries = int(ts.get('entries_total') or cb.get('entries') or 0)
    turns = int(ts.get('total_closed_trades') or cb.get('trades_closed') or 0)
    realized = float(cb.get('realized_dollars') or ts.get('net_dollars_realized') or 0.0)
    raw_net_cents = int(round(realized * 100.0))
    wins = int(tc.get('wins_crash_bid') or 0)
    losses = int(tc.get('losses_crash_bid') or 0)
    zeros = int(tc.get('zero_net_trades_crash_bid') or max(0, turns - wins - losses))
    win_cents = int(tc.get('win_cents_crash_bid') or 0)
    loss_cents = int(tc.get('loss_cents_crash_bid') or 0)
    paths = raw.get('per_tier_paths') or []
    pass_days = [float(x) for p in paths for x in (p.get('pass_days_all') or [])]
    loss_days = [float(x) for p in paths for x in (p.get('loss_days_all') or [])]
    unres_days = [float(x) for p in paths for x in (p.get('unresolved_days_all') or [])]
    val = {
        'errors': sum(1 for _, r in recs if r.get('error') or r.get('outcome') == 'error'),
        'entries_match': entries_m == entries,
        'turns_match': closes_m == turns,
        'net_match': net_m == raw_net_cents,
        'wins_match': wins_m == wins,
        'losses_match': losses_m == losses,
        'win_cents_match': win_cents_m == win_cents,
        'loss_cents_match': loss_cents_m == loss_cents,
        'win_loss_sum_match': win_cents + loss_cents == raw_net_cents,
        'counts_match': wins + losses + zeros == turns,
        'trades_count_match': len(trades) == turns,
        'trades_net_match': trade_net == raw_net_cents,
        'trades_wins_match': trade_wins == wins,
        'trades_losses_match': trade_losses == losses,
    }
    val['all_ok'] = bool(val['errors'] == 0 and all(
        v for k, v in val.items() if k not in ('errors', 'all_ok')))
    return {
        'name': ROW,
        'raw': raw, 'recs': recs, 'trades': trades,
        'turns': turns, 'entries': entries, 'closes': closes_m,
        'passes': int(ts.get('passes_total') or 0),
        'pass_rate_pct': float(ts.get('pass_rate_all_starts_pct') or 0.0),
        'floor_hits': int(ts.get('floor_hits_total') or 0),
        'unresolved': int(ts.get('unresolved_total') or 0),
        'mean_days_to_pass': round(statistics.mean(pass_days), 4) if pass_days else None,
        'median_days_to_pass': ts.get('median_days_to_pass_median'),
        'pass_le_7d': sum(1 for d in pass_days if d <= 7.0 + 1e-9),
        'pass_le_14d': sum(1 for d in pass_days if d <= 14.0 + 1e-9),
        'pass_le_30d': sum(1 for d in pass_days if d <= 30.0 + 1e-9),
        'floor_le_7d': sum(1 for d in loss_days if d <= 7.0 + 1e-9),
        'pass_days_count': len(pass_days),
        'loss_days_count': len(loss_days),
        'unres_days_count': len(unres_days),
        'wins': wins, 'losses': losses, 'zero_net_trades': zeros,
        'win_rate_pct': 100.0 * wins / turns if turns else None,
        'mean_win_usd': win_cents / 100.0 / wins if wins else None,
        'mean_loss_usd': loss_cents / 100.0 / losses if losses else None,
        'total_net_usd': realized,
        'trade_none': trade_none,
        'validation': val,
        'metrics_files': len(recs),
    }


def tier_buckets(trades):
    """Buckets of 5 points: [0,5), [5,10), ..., [95,100]."""
    out = []
    for b in range(0, 100, 5):
        ts = [t for t in trades if t.get('conf') is not None
              and (b <= float(t['conf']) < b + 5 if b < 95
                   else b <= float(t['conf']) <= 100.0)]
        n = len(ts)
        w = sum(1 for t in ts if int(t['net_cents']) > 0)
        l = sum(1 for t in ts if int(t['net_cents']) < 0)
        z = n - w - l
        net = sum(int(t['net_cents']) for t in ts)
        out.append({
            'lo': b, 'hi': b + 5,
            'label': f'[{b},{b + 5})' if b < 95 else '[95,100]',
            'trades': n, 'wins': w, 'losses': l, 'zero': z,
            'win_rate_pct': (100.0 * w / n) if n else None,
            'mean_net_usd': (net / 100.0 / n) if n else None,
            'total_net_usd': net / 100.0,
        })
    none_n = sum(1 for t in trades if t.get('conf') is None)
    return out, none_n


def start_half_analysis(recs):
    """Expand to the 2,760 path-starts and split by mean score first five bids."""
    starts = []
    for fn, r in recs:
        if fn.startswith('day_'):
            if r.get('outcome') in ('target', 'loss'):
                # resolved deterministic starts count under each of the 20 paths
                for p in range(20):
                    starts.append({'id': f"day{r['start_day']:03d}_p{p:02d}",
                                   'rec': r})
        elif fn.startswith('boot_'):
            starts.append({'id': f"boot{int(r['start_day']):03d}_p{int(r['path']):02d}",
                           'rec': r})
    rows = []
    for s in starts:
        r = s['rec']
        tr = sorted(r.get('trades') or [],
                    key=lambda t: (int(t.get('entry_j', -1)),
                                   int(t.get('entry_ts') or 0)))
        first = tr[:5]
        sc = [float(t['conf']) for t in first if t.get('conf') is not None]
        mean = (sum(sc) / len(sc)) if sc else None
        passed = str(r.get('outcome')) == 'target'
        days = float(r.get('days') or 0.0)
        rows.append({
            'id': s['id'], 'mean_score': mean,
            'n_trades': len(tr), 'n_scored_first': len(sc),
            'has_five': len(tr) >= 5,
            'passed': passed,
            'fast': bool(passed and days <= 7.0 + 1e-9),
            'days': days, 'outcome': r.get('outcome'),
        })
    rows_sorted = sorted(rows, key=lambda x: (
        -1.0e9 if x['mean_score'] is None else x['mean_score'], x['id']))
    half = len(rows_sorted) // 2
    vals_all = [x['mean_score'] for x in rows_sorted if x['mean_score'] is not None]
    median_score = vals_all[half - 1] if vals_all else None
    below = [x for x in rows_sorted if x['mean_score'] is not None
             and x['mean_score'] < median_score - 1e-9]
    equal = [x for x in rows_sorted if x['mean_score'] is not None
             and abs(x['mean_score'] - median_score) <= 1e-9]
    above = [x for x in rows_sorted if x['mean_score'] is not None
             and x['mean_score'] > median_score + 1e-9]
    # Median falls inside a large tie at 6.56. For the requested equal halves,
    # split the tied starts by a stable hash of start id (outcome-neutral),
    # not by outcome or by start-day order.
    need_low = max(0, min(len(equal), half - len(below)))
    equal_hash = sorted(equal, key=lambda x: hashlib.sha256(
        str(x['id']).encode('utf-8')).hexdigest())
    low_rows = below + equal_hash[:need_low]
    high_rows = equal_hash[need_low:] + above

    def summarize(g):
        vals = [x['mean_score'] for x in g if x['mean_score'] is not None]
        npass = sum(1 for x in g if x['passed'])
        nfast = sum(1 for x in g if x['fast'])
        return {
            'starts': len(g),
            'measured': len(vals),
            'mean_score': (sum(vals) / len(vals)) if vals else None,
            'min_mean_score': min(vals) if vals else None,
            'max_mean_score': max(vals) if vals else None,
            'passes': npass,
            'pass_rate_pct': (100.0 * npass / len(g)) if g else None,
            'fast_passes_7d': nfast,
            'fast_pass_rate_pct': (100.0 * nfast / len(g)) if g else None,
            'starts_fewer_than_five': sum(1 for x in g if not x['has_five']),
            'starts_no_score': sum(1 for x in g if x['mean_score'] is None),
            'mean_trades': (sum(x['n_trades'] for x in g) / len(g)) if g else None,
        }

    low = summarize(low_rows)
    high = summarize(high_rows)
    eq = summarize(equal)
    return {
        'total_starts': len(rows_sorted),
        'starts_fewer_than_five': sum(1 for x in rows if not x['has_five']),
        'starts_no_score': sum(1 for x in rows if x['mean_score'] is None),
        'low': low, 'high': high,
        'median_score': median_score,
        'tie_count': len(equal),
        'tie_low_count': need_low,
        'tie_high_count': len(equal) - need_low,
        'below': summarize(below),
        'equal': eq,
        'above': summarize(above),
        'cut_low_max': low['max_mean_score'],
        'cut_high_min': high['min_mean_score'],
    }


def main():
    row_dir = os.path.join(BASE, 'rows', ROW)
    row = load_row(row_dir)
    buckets, none_n = tier_buckets(row['trades'])
    halves = start_half_analysis(row['recs'])

    ref_ok = None
    ref = None
    if os.path.exists(os.path.join(REF_ROW, 'crash_bid.json')):
        ref = load_row(REF_ROW)
        keys = ('entries', 'turns', 'passes', 'floor_hits', 'unresolved',
                'total_net_usd', 'wins', 'losses', 'pass_le_7d', 'pass_le_14d',
                'pass_le_30d', 'floor_le_7d')
        ref_ok = all(row[k] == ref[k] for k in keys)

    done = {
        'provenance': {
            'tag': TAG, 'tag_commit': TAG_COMMIT, 'worktree': WORKTREE,
            'code_path': CODE_PATH,
            'provenance_note': (
                'Exact tagged twin twin-freeze-5 commit ' + TAG_COMMIT +
                '; batch runner_slots_depth.py copied from verified freeze-5 '
                'all-in guard runner and extended in memory to record the twin '
                'strategy confidence at every bid; no worktree file changed.'),
            'paper_only': True, 'no_push_at_run': True,
            'no_live_change': True, 'no_restart': True,
            'scoreboard_md_edited': False,
            'created_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'row_rules': (
                '54 contest pairs, tide table 2 RISING / 1 FLAT / 1 OUT, bid 3.0%, '
                'goal 2%, hold 240m, no stop, loss guard (2 losing trades in one UTC '
                'tape day then no entries until next day), $25k tier, floor $24,250, '
                'one slot of $25,000 all in, depth gate on, bar-volume fills, rotation '
                'off, 0.40% round-trip fee, 20 paths x 138 starts = 2,760 path-starts.'),
            'confidence_method': (
                'The tagged twin strategy confidence: strategy.evaluate_strategy '
                'on the last 200 1h bars (forming hour included), TradingConfig '
                'candle_interval=60, lookback_candles=200, min_confidence=0; no '
                'new formula. Deterministic paths use original tape 1h history '
                'up to the bid minute; bootstrap paths use the bootstrap seed '
                '1h window plus the bootstrap path mapped 1h bars, the same '
                'causal bars the twin TapeExchange uses. No score if fewer than '
                '30 completed/forming 1h bars.'),
            'bucket_scope': (
                'Bucket table uses all closed trades recorded by the row metrics '
                '(one run per deterministic resolved start, bootstrap starts '
                'separate), matching the row trade count. First-five split uses '
                'all 2,760 path-starts: each resolved deterministic start day '
                'counts under its 20 paths (same trades), while unresolved start '
                'days use their 20 path-specific bootstrap runs.'),
            'first_five_definition': (
                'First min(5, n) closed trades of each start sorted by entry '
                'minute; mean of their non-null confidence scores. Starts with '
                'fewer than five trades use all their trades; the count is shown.'),
            'seven_day_definition': (
                'Seven-day pass = outcome target and days <= 7.0 (same per_tier_paths '
                'pass_days_all days scale as prior reports).'),
        },
        'row': {k: row[k] for k in row if k not in ('raw', 'recs', 'trades')},
        'reference_match': ref_ok,
        'buckets': buckets,
        'bucket_no_score': none_n,
        'halves': halves,
    }
    with open(os.path.join(BASE, 'allin_confidence_freeze5.json'), 'w',
              encoding='utf-8') as fh:
        json.dump(done, fh, indent=2)

    L = []
    a = L.append
    a('# All-in crash-bid confidence score on twin-freeze-5 (paper only)')
    a('')
    a(f'- Tag: `{TAG}` (`{TAG_COMMIT}`); no port commit.')
    a(f'- Code path: `{CODE_PATH}`; batch runner `runner_slots_depth.py`; no worktree file changed.')
    a('- Paper only: no live change by this job. `scoreboard.md` was not edited.')
    a('- Row: 54 contest pairs, tide 2/1/1, bid 3.0%, goal 2%, hold 240m, no stop, loss guard, $25k tier, floor $24,250, one slot of $25,000 all in; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.')
    a('')
    a('## Confidence score method')
    a('')
    a(done['provenance']['confidence_method'])
    a('')
    a('## Row control')
    a('')
    a(f"- Entries: {row['entries']}; closed trades: {row['turns']}; passes: {row['passes']} ({row['pass_rate_pct']:.2f}%); floor hits: {row['floor_hits']}; unresolved: {row['unresolved']}.")
    a(f"- Passes <=7d: {row['pass_le_7d']}; <=14d: {row['pass_le_14d']}; <=30d: {row['pass_le_30d']}; floor hits <=7d: {row['floor_le_7d']}.")
    a(f"- Win rate: {row['win_rate_pct']:.2f}% ({row['wins']} wins / {row['losses']} losses / {row['zero_net_trades']} zero); mean win {row['mean_win_usd']:+.2f}; mean loss {row['mean_loss_usd']:.2f}; total net {row['total_net_usd']:.2f}.")
    a(f"- Trade records with a confidence score: {row['turns'] - row['trade_none']} / {row['turns']} (missing {row['trade_none']}).")
    a(f"- Matches PR #68 all-in reference row: {'YES' if ref_ok else ('NO' if ref_ok is False else 'not checked (reference path missing)')}.")
    a(f"- Raw-vs-metrics validation: {'ALL OK' if row['validation']['all_ok'] else 'FAIL'} ({row['validation']}).")
    a('')
    a('## Win rate and mean net by confidence bucket (5-point buckets)')
    a('')
    a('Bucket table uses all closed trades recorded by the row metrics. Mean net is mean net USD per closed trade; win rate is wins / trades in the bucket.')
    a('')
    a('| Score bucket | Trades | Wins | Losses | Win rate | Mean net $ | Total net $ |')
    a('|---|---:|---:|---:|---:|---:|---:|')
    for b in buckets:
        wr = 'N/A' if b['win_rate_pct'] is None else f"{b['win_rate_pct']:.2f}%"
        mn = 'N/A' if b['mean_net_usd'] is None else f"{b['mean_net_usd']:+.2f}"
        tn = f"{b['total_net_usd']:+.2f}" if b['trades'] else 'N/A'
        a(f"| {b['label']} | {b['trades']} | {b['wins']} | {b['losses']} | {wr} | {mn} | {tn} |")
    if none_n:
        a(f"| no score (<30 1h bars) | {none_n} | - | - | - | - | - |")
    a('')
    a('## First five trades: 2,760 starts split by mean score')
    a('')
    a(f"- Total starts: {halves['total_starts']}; starts with fewer than five trades: {halves['starts_fewer_than_five']}; starts with no score: {halves['starts_no_score']}.")
    a(f"- Median first-five mean score: {halves['median_score']:.2f}. Exactly {halves['tie_count']} starts ({100.0 * halves['tie_count'] / halves['total_starts']:.2f}% of all starts) have mean score {halves['median_score']:.2f}; the median split falls inside this tie.")
    a('- Equal-half split: sort all 2,760 starts by mean score of their first up to five bids; low half = first 1,380, high half = last 1,380. The tied starts at the median boundary are assigned by a stable hash of start id (outcome-neutral), so the halves are exactly equal without using pass/fail or start-day order.')
    a('')
    a('| Half | Starts | Mean of start mean scores | Min mean | Max mean | Passes | Pass rate | 7-day passes | Starts <5 trades |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for key, lab in (('low', 'Low half'), ('high', 'High half')):
        h = halves[key]
        a(f"| {lab} | {h['starts']} | {h['mean_score']:.3f} | {h['min_mean_score']:.2f} | {h['max_mean_score']:.2f} | "
          f"{h['passes']} | {h['pass_rate_pct']:.2f}% | {h['fast_passes_7d']} | {h['starts_fewer_than_five']} |")
    a('')
    a(f"Cut boundary: low max mean score {halves['cut_low_max']:.2f}; high min mean score {halves['cut_high_min']:.2f}; median tie count {halves['tie_count']} (low got {halves['tie_low_count']} of the tie, high got {halves['tie_high_count']}). Because all 140 seven-day passes lie inside the median tie, the seven-day count in each half is set by tie-breaking, not by score.")
    a('')
    a('Score groups either side of the median tie (the informative cut):')
    a('')
    a('| First-five mean score group | Starts | Mean score | Passes | Pass rate | 7-day passes | 7-day rate inside group |')
    a('|---|---:|---:|---:|---:|---:|---:|')
    for key, lab in (('below', 'Below 6.56'), ('equal', 'Equal 6.56'), ('above', 'Above 6.56')):
        h = halves[key]
        a(f"| {lab} | {h['starts']} | {h['mean_score']:.3f} | {h['passes']} | {h['pass_rate_pct']:.2f}% | "
          f"{h['fast_passes_7d']} | {h['fast_pass_rate_pct']:.2f}% |")
    a('')
    a('## Plain answer')
    a('')
    b0 = buckets[0]
    pos = [b for b in buckets if b['lo'] >= 5]
    pos_n = sum(b['trades'] for b in pos)
    pos_w = sum(b['wins'] for b in pos)
    pos_net = sum(b['total_net_usd'] for b in pos)
    band = next(b for b in buckets if b['lo'] == 30)
    ge60 = [b for b in buckets if b['lo'] >= 60]
    ge60_n = sum(b['trades'] for b in ge60)
    ge60_w = sum(b['wins'] for b in ge60)
    ge60_net = sum(b['total_net_usd'] for b in ge60)
    eqh = halves['equal']
    a(f"- **Does the score sort winners from losers?** Not as a useful monotonic ranking. The zero-score bucket holds {b0['trades']} of {row['turns']} trades ({100.0 * b0['trades'] / row['turns']:.1f}%), with {b0['win_rate_pct']:.2f}% wins and mean net {b0['mean_net_usd']:+.2f}. Trades with score > 0 are {pos_n} ({100.0 * pos_n / row['turns']:.1f}%), {100.0 * pos_w / pos_n:.2f}% wins, mean net {pos_net / pos_n:+.2f} — slightly better, not a clean sort. Buckets go in both directions: [30,35) has {band['win_rate_pct']:.2f}% wins and mean net {band['mean_net_usd']:+.2f} on {band['trades']} trades, while score >=60 has {100.0 * ge60_w / ge60_n:.2f}% wins and mean net {ge60_net / ge60_n:+.2f} on {ge60_n} trades; several middle/high buckets are 0% winners.")
    a(f"- **Does it predict a fast pass?** No. Every one of the {eqh['fast_passes_7d']} seven-day passes has first-five mean score exactly {halves['median_score']:.2f}, the same score as {halves['tie_count'] - eqh['fast_passes_7d']} other starts; the fast-pass rate inside that tie is {eqh['fast_pass_rate_pct']:.2f}% ({eqh['fast_passes_7d']}/{halves['tie_count']}), and {halves['below']['fast_passes_7d'] + halves['above']['fast_passes_7d']} fast passes occur outside the tie. The exact 6.56 tie does flag passes ({eqh['passes']}/{halves['tie_count']} = {eqh['pass_rate_pct']:.2f}% pass, versus {halves['below']['passes']}/{halves['below']['starts']} below and {halves['above']['passes']}/{halves['above']['starts']} above), but it cannot pick the first-week winners from the slow ones: all fast and slow deterministic target starts share the same 6.56 mean. Under the hash tie-break equal split, the low half has {halves['low']['passes']} passes ({halves['low']['pass_rate_pct']:.2f}%) and {halves['low']['fast_passes_7d']} seven-day passes, and the high half has {halves['high']['passes']} passes ({halves['high']['pass_rate_pct']:.2f}%) and {halves['high']['fast_passes_7d']} seven-day passes.")
    a('')
    a('## Validation')
    a('')
    a('Raw summary totals are compared with the sum of per-path metrics JSON files: entries, closes/turns, net cents, wins, losses, win/loss cents, win+loss sum, win/loss/zero counts, and trade-record count/net/wins/losses. Row control metrics are also compared with the PR #68 all-in reference row.')
    a('')
    if os.path.exists(os.path.join(BASE, f'allin_confidence_freeze5_report.md')):
        pass
    lines = '\n'.join(L) + '\n'
    with open(os.path.join(BASE, 'allin_confidence_freeze5_report.md'), 'w',
              encoding='utf-8') as fh:
        fh.write(lines)
    print(lines)


if __name__ == '__main__':
    main()
