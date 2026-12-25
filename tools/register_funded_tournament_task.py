"""register_funded_tournament_task.py — register the daily paper tournament job.

Runs on Rainforest as the current user (no elevation needed, no service):
  python tools/register_funded_tournament_task.py           register/update
  python tools/register_funded_tournament_task.py --check   verify task XML

Task: ScoutFundedTournamentDaily, daily 06:05 local time, StartWhenAvailable,
battery-safe, 1 hour limit. Command:
  <python> <repo>/funded_tournament.py --daily

The paper tournament never writes live exit rules.  Check that it ran with:
  Get-ScheduledTaskInfo -TaskName ScoutFundedTournamentDaily
  schtasks /Query /TN ScoutFundedTournamentDaily /V /FO LIST
  python -c "import json; d=json.load(open('sandbox/funded_tournament/state.json')); print(d.get('last_daily_at'), d.get('last_daily_holdout'))"
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if HERE.name == "tools" else HERE
TASK_NAME = "ScoutFundedTournamentDaily"
RUN_HOUR = 6
RUN_MINUTE = 5
PYTHON = Path(sys.executable).resolve()
SCRIPT = ROOT / "funded_tournament.py"

PS_REGISTER = r"""
$ErrorActionPreference = 'Stop'
$action = New-ScheduledTaskAction -Execute '{python}' `
    -Argument '"{script}" --daily' `
    -WorkingDirectory '{repo}'
$daily = New-ScheduledTaskTrigger -Daily -At {hour:02d}:{minute:02d}
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName '{name}' `
    -Action $action -Trigger $daily -Settings $settings -Force | Out-Null
Write-Output 'registered'
"""


def register() -> int:
    script = PS_REGISTER.format(
        python=PYTHON, script=SCRIPT, repo=ROOT,
        hour=RUN_HOUR, minute=RUN_MINUTE, name=TASK_NAME)
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-Command", script],
        capture_output=True, text=True)
    if r.returncode != 0 or "registered" not in r.stdout:
        print(f"FAIL Register-ScheduledTask refused: "
              f"{(r.stderr or r.stdout).strip()[:400]}")
        return 1
    print(f"OK task '{TASK_NAME}' registered (daily {RUN_HOUR:02d}:{RUN_MINUTE:02d} "
          f"local, StartWhenAvailable, 1h limit, battery-safe)")
    return check()


def _task_xml() -> str:
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"Export-ScheduledTask -TaskName '{TASK_NAME}'"],
        capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def check() -> int:
    xml = _task_xml()
    if not xml:
        print(f"FAIL task '{TASK_NAME}' not found or not exportable")
        return 1
    problems = []
    if "<StartWhenAvailable>true</StartWhenAvailable>" not in xml:
        problems.append("StartWhenAvailable is off")
    if "<DailyTrigger>" not in xml and "<ScheduleByDay>" not in xml:
        problems.append("daily trigger missing")
    if "<ExecutionTimeLimit>PT1H</ExecutionTimeLimit>" not in xml:
        problems.append("ExecutionTimeLimit is not 1h")
    if "<DisallowStartIfOnBatteries>false" not in xml \
            or "<StopIfGoingOnBatteries>false" not in xml:
        problems.append("battery kill-switches are ON")
    if "--daily" not in xml or "funded_tournament.py" not in xml:
        problems.append("action does not run funded_tournament.py --daily")
    if str(PYTHON).lower() not in xml.lower():
        problems.append(f"action does not use python {PYTHON}")
    if str(ROOT).lower() not in xml.lower():
        problems.append(f"working directory does not point to {ROOT}")
    if problems:
        print("FAIL " + "; ".join(problems))
        return 1
    print(f"OK task '{TASK_NAME}' verified daily --daily, StartWhenAvailable, 1h limit")
    return 0


def main(argv):
    if "--check" in argv:
        return check()
    return register()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
