"""Self-improving action-plan loop (paper build, Dec 19 2026).

Action plans are full rules: entry, exit, stop, hold and a tide switch.
Each plan names the account balance (sleeve) it is for.

The loop tests every plan with a walk-forward test on the cached 5m tape
(older train window -> later unseen windows), promotes the best plan that
passes the gate, writes a small settings file, then watches the paper result
and demotes a plan whose result falls below its test expectation.

Paper only: every file this package writes lives under
``kraken_scout/paper_plan_loop/`` unless ``mode="live"`` is explicitly
requested and the safety flag is set.  No live bot file is touched.
"""
