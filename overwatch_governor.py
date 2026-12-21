"""Overwatch entry point — the controller lives in overwatch_optimizer.py.

The optimizer keeps the old Overwatch module and adds the Round 12 unified
Scout controller.  This shim keeps old imports working and gives one command
entry point.
"""
from overwatch_optimizer import *  # noqa: F401,F403
from overwatch_optimizer import _ow_main


if __name__ == "__main__":
    raise SystemExit(_ow_main())
