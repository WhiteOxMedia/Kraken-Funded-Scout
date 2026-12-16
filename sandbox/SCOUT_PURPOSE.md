# What the Scout is supposed to do — one page, in its own words

Source: `kraken_scout/README.md`, `SCOUT_OPS.md`, `CONTEST_BOOK.md`,
`MONITOR_STRATEGY.md`, `docs/SCOUT_2026-12-11.md`, `RUNTIME_INVARIANTS.md`,
`overwatch_learner.py`, `auto_adjust.py`, `nightly_selfcheck.py`,
`backup_scout.ps1`.

The Scout is "the signal + execution brain: scans pairs, grades entries, runs
the bot's exit ladder, and reports to the operator." It does not place an order
by itself. It watches the tape, says what is worth buying, follows the open
book, and tells the operator what happened.

It reads real market data and real costs. The tape is 1-minute Kraken bars. The
cost is each coin's real round trip spread, plus the Funded challenge rules:
start $1,000, pass at +12% ($1,120), fail at −3% ($970), no time limit. The
contest book is the calibrated answer to "+12% without crossing −3%." The
document is honest that no configuration has yet passed a contest on fillable
liquidity. That is why the Scout keeps testing instead of claiming an edge.

The bot exit is one decision per cycle from an ordered ladder: SL −5% → TP +10%
→ knife → ATR trail → strategy sell → exhaustion → momentum-rider → THESIS DEAD.
"Live price is the truth." A trail runs first. The trail ratchets tighter as a
run earns it: 3% base, 2% at +1%, 1.5% at +2%, half-goal arm. A fixed guard
below the goal is poison. The exit rules must survive a control test; a good
dial must not break the control. The goal clock is contest-only; the bot rides
winners to its own exits.

The Scout learns. `overwatch_learner.py` is "MISTAKE MEMORY — the
blade-sharpening loop": it groups losing contexts and raises an entry bar from
losses. `auto_adjust.py` is a proportional self-adjust with a daily cap, a
bounded factor, an append-only ledger and a rollback path. Learning never
edits a live factor in place: every change rides a ledger and explains itself.
The same rule applies to the new racer: every setting change must have a
record, a reason, and a bound proven by the sweep.

The Scout is monitored and recoverable. The watchdog checks jobs every minute,
warns when one goes down, and restarts it. The nightly self-check writes PASS
or FAIL at 03:10 and alerts once. The daily backup zips state, configs and
reports at 03:30 and tests that the zip restores. Runtime state is never
stashed or hand-edited. One writer owns the contest id; a restart resumes the
same balance, ledger and open slots. `docs/SCOUT_2026-12-11.md` records the
proof: three restarts gave one contest id and the same balance.

The earlier rules failed for a reason. The wick entry did not pay its spread;
the 19 filters did not reach 100 trades; the Round-10 winners were luck against
the shuffled control. Those ideas are written in `FAILED_IDEAS.md` and do not
come back. The Scout's purpose is not to defend an old rule. It is to scan,
measure, learn within proven bounds, record every attempt, stay alive across
restarts, and report the truth about what the market did.

2026-12-15: Audit fixes, Scout ledger, claim lock, push-result fields, retired pieces, back tape, and group-speed job saved.
