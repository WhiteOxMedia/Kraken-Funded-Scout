# Work order — 2026-12-18

> Amended by `docs/WORK_ORDER_2026-12-20.md`. Where this doc conflicts with
> that order (simulation-only scope and the ban on editing `racer_live.py`,
> `racer_config.json`, and the live console for plate wiring), the 2026-12-20
> order wins. Rule 71, `active_setting`, and `live_rule_lock` stay as written
> here. A new rule that contradicts an old rule must be named as a revision
> or rewrite, never silently rejected.

Owners: live Scout chat (Rainforest), Overwatch, Rocky, Rambo.
Sandbox folder: `C:\Users\birds\Workspace\scout_sandbox`.
Job file: `sweep_job.json` (`job_*_work_order`). All work is simulation only.

## Anthony's decision (2026-12-18)

- **Rule 71 stays locked** until it proves itself on live forward results.
- Simulations can run freely to find and prove new rules.
- No simulation changes a live rule. Overwatch stays the only proposer of a
  dial change. Risk-widening changes still need a canary and sign-off
  (`kraken_scout/governance/adjustment_policy.md`).
- **Do not change the cherry-picker entry rule** (13 coins, strongest
  24-minute move >= +2.50%, BTC 15m close above rising EMA20).

## Fee-first law (every test must obey it)

A rule counts as profitable only after the real cost of the path it trades:

| Path | Round trip cost | Stress |
|---|---|---|
| Kraken Funded (Scout) | 0.08% (0.04% a side) | 0.12% |
| Kraken bot (small balance) | 1.60% (0.80% a side) | 1.80% |

A goal inside the fee is a loss. The old bot goal +1.50% nets about -0.10%
on a goal hit at 1.60% round trip. The live bot code now uses a fee-safe
+2.60% goal (1.60% fee + 1.00% net margin) for gear one / small balance.
That is a protective floor only; the fee-first sims must pick the real exit.

## Promotion bar (a new rule goes live only when all pass)

1. Cost law passed on the path the rule trades.
2. Strict unseen back tape (2026-01-01..2026-08-12, 224 days):
   half 1 and half 2 mean net > 0, at least 10 trades in each half
   (target 100+ trades), at least 3 of 4 quarters positive.
3. All four tiers checked. Tier 100k must trade and be positive
   (or state why it cannot).
4. Beats shuffled control (`race_grid_shuffle.py`).
5. Live forward proof after promotion. Canary first when risk widens.
6. Result recorded in `kraken_scout/sims/scorecard_schema.md` format.
   Never use front days 92-122 (holdout) to choose a rule.

## Work by owner

### 1. Rocky — Scout fee-first evidence

Claim from `sweep_job.json` with runner `race_grid` (and one `race_contest`
shard, `rule71_100k_cost12bp_rt`). Each `rule71_*` shard runs
`race_evidence_back.py`: strict unseen back tape, one tier, flat Funded cost
0.08% or 0.12% round trip, trade-level halves and quarters plus contest paths.

Deliver `ROCKY_FEE_FIRST_REPORT.md` in the sandbox:
- Table for rule 71: tier, cost, trades, mean net %, half 1, half 2, four
  quarter means, gate pass, contest wins / paths / trades / trade win rate /
  worst balance, and 100k trade count.
- Name every cell that fails the promotion bar.
- **Cost model check:** the simulator uses real per-coin spread from
  `spread_table.json` (13-coin mean about 0.029% round trip), which is lower
  than the Funded 0.08% round trip. State how many current rows only pass
  under real spread and fail at 0.08% or 0.12%.
- With spare time: claim `race_grid` sample shards; test new entry or exit
  ideas on the back tape with `race_evidence_back.py` only. Write each idea
  as a scorecard record. No holdout use.

### 2. Rambo — Bot fee-first and the 100k tier

Claim from `sweep_job.json` with runner `race_grid`. Each `botfee_*` shard
runs `race_bot_fee_sim.py` with the cherry-picker entry rule unchanged:
- Goals: 1.50 (control), 2.60, 3.00, 3.50, 4.00, 5.00 percent.
- Stops: 1.25, 2.00, 3.00 percent. Holds: 120, 180, 240 minutes.
- Fees: 1.60% round trip and 1.80% stress. Tape: 224 unseen back days.
- Output: one record per exit/fee with halves, quarters, final $1,000
  balance and max drawdown.

Deliver `RAMBO_BOT_FEE_REPORT.md` in the sandbox:
- Best exit by the two-halves/quarters gate and by final balance. Include the
  +1.50% control row (expected negative after fees).
- One-line answer: does the current cherry-picker entry rule have any
  fee-safe exit at 1.60% (and 1.80%)? If no, list what a new entry rule
  needs (for example a larger move threshold, a chop filter, maker-only
  entry, or no trade in bad BTC conditions) as separate test ideas.

Deliver `RAMBO_100K_DIAG.md`:
- Use the `rule71_100k_*` shard results. Explain why the 100k tier showed
  0 trades in `tier_progress` and compare with the back-tape result.
- Check slot cap ($5,000), 20 slots, depth limit ($25,000), push_usd $5.00,
  and the 5% risk sizing. Give a concrete fix and the numbers behind it.

### 3. Overwatch (running controller)

Overwatch already runs simulations every cycle:
- claims `race_grid` and `race_push` shards from `sweep_job.json` through
  `sweep_worker.py --claim`;
- runs `race_split_tune.py`, `race_grid_shuffle.py`, `race_back_score.py`
  (when stale), `contest_score.py`, and `race_funded.py` on request;
- owns `racer_config.json` and is the only proposer of dial changes.

With this job file Overwatch will claim the new work-order shards first
(they are runner `race_grid`). It keeps sampling new grid and push shards
after that. `live_rule_lock` stays true: `write_config` keeps
`active_setting` unchanged, so rule 71 cannot move.

### 4. Live Scout chat (Rainforest)

- Bot fee-first fix in `small_balance.py` and `gearbox.py`, with tests.
- Evidence-ladder runner `race_evidence_back.py`, job publisher
  `publish_work_order_job.py`, and this job file.
- Next: push road / Scout Pro validity line, Scout memory (one hindsight
  store + lesson per closed trade), one live-only control table, and a
  read-only rule 71 forward-proof tracker. Rule 71 is scored for the record
  only; no promotion while it is locked.

## Commands (same on any worker)

```text
cd C:\Users\birds\Workspace\scout_sandbox
python sweep_worker.py --job-file sweep_job.json --list

python sweep_worker.py --job-file sweep_job.json --claim --runner race_grid --workers 8 --worker-id Rocky
python sweep_worker.py --job-file sweep_job.json --claim --runner race_contest --workers 8 --worker-id Rocky

python sweep_worker.py --job-file sweep_job.json --claim --runner race_grid --workers 8 --worker-id Rambo
python sweep_worker.py --job-file sweep_job.json --claim --runner race_push --workers 8 --worker-id Rambo

python sweep_worker.py --job-file sweep_job.json --shard <N> --workers 8 --worker-id <Rocky|Rambo>
```

- `--claim` takes the next free shard for that runner. Every claim records
  `worker_id`, so shared work-stealing across Overwatch, Rocky and Rambo is
  safe.
- Custom shards (`race_evidence_back.py`, `race_bot_fee_sim.py`) write their
  JSON to `sweep_out/<job>__shard_N__<label>.json` through `--result`.
  Their worker `out` placeholder is intentionally not written, so these
  records never mix into `race_grid_results.jsonl`.
- General `grid_sample` and `push_sample` shards merge into
  `race_grid_results.jsonl` and `race_push_results.jsonl` as before.
- Do not edit `racer_config.json`, `racer_live.py`, books, or the bot folder.
  Put findings in the named report files and scorecard JSON only.
