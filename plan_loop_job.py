"""Scout job launcher for the paper plan loop.

Run by the job table and watchdog as ``python plan_loop_job.py --loop ...``.
It starts the package CLI so relative imports work.
"""
from plan_loop.__main__ import main


if __name__ == "__main__":
    raise SystemExit(main())
