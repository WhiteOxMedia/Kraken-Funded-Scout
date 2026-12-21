# Run: PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe check_scout_live.py
import json, hashlib, os, subprocess, sys
from datetime import datetime

SCANNER_LOG = "scanner.log"
CW = "contest_watch.json"
CA = "contest_account.json"

def last_lines(path, n=4):
    out = subprocess.run(["tail","-n",str(n),path], capture_output=True, text=True, check=True).stdout
    return [ln for ln in out.splitlines() if ln.strip()][-n:]

def sha_tail(path, n=16):
    h = hashlib.sha256(open(path,"rb").read()).hexdigest()
    return h[-n:]

def md5_tail(path, n=16):
    h = hashlib.md5(open(path,"rb").read()).hexdigest()
    return h[-n:]

def stat_mtime(path):
    return datetime.fromtimestamp(os.stat(path).st_mtime).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]+" MST"

def count(path, needle):
    out = subprocess.run(["grep","-F",needle,path], capture_output=True, text=True, errors="replace")
    return out.stdout.count("\n") if out.returncode==0 else 0

def powershell_pids():
    p = subprocess.run(["powershell","-NoProfile","-Command",
        "Get-CimInstance Win32_Process -Property ProcessId,Name | "
        "Where-Object { $_.ProcessId -eq 3916 -or $_.ProcessId -eq 2400 } | "
        "Select-Object ProcessId,Name | Format-Table -AutoSize"],
        capture_output=True, text=True, errors="replace")
    return p.stdout

print("=== kraken_scout live health + parity check ===")
print("NOW:", datetime.now().strftime("%Y-%m-%d %H:%M:%S %Z"))
print("scanner.log mtime:", stat_mtime(SCANNER_LOG))
print("scanner.log total lines:", sum(1 for _ in open(SCANNER_LOG, errors="ignore")))
print("scanner.log size bytes:", os.path.getsize(SCANNER_LOG))
print("scanner.log sha256-16:", sha_tail(SCANNER_LOG))
print("scanner.log md5-16:", md5_tail(SCANNER_LOG))
print()
print("--- last 4 scanner.log lines ---")
for i,ln in enumerate(last_lines(SCANNER_LOG,4),1):
    print(f"{i}\t{ln}")
print()
print("--- contest_watch.json: row count ---")
try:
    cw = json.load(open(CW,"r",encoding="utf-8"))
    print("rows:", len(cw))
except Exception as e:
    print("ERR:", e)
print()
print("--- contest_account.json ---")
try:
    ca = json.load(open(CA,"r",encoding="utf-8"))
    print("current_balance:", ca.get("current_balance"))
    print("updated_at:", ca.get("updated_at"))
    print("contest_id:", ca.get("contest_id"))
    print("cash:", ca.get("cash"))
    print("sum_positions_value:", ca.get("sum_positions_value"))
    print("total:", ca.get("total"))
except Exception as e:
    print("ERR:", e)
print()
print("--- scanner PIDs (2400 parent, 3916 scanner/pulse) ---")
print(powershell_pids().strip())
print()
print("--- grep tallies (entire scanner.log) ---")
for needle in [
    "R5 🌆 US Late — Full tournament",
    "R5 🌆 US Late — Quick ticker scan",
    "Tournament done in",
    "Next check in 30s",
    "EASY TO SELL",
    "the fire LANDS",
    "STRICT FIRES",
    "BRIDGE",
    "Ticker scan error",
    "Traceback",
    "Exception",
]:
    print(f"{needle}: {count(SCANNER_LOG, needle)}")
print()
print("--- per-minute 06:00-06:19 ---")
for m in range(0,20):
    print(f"06:{m:02d} -> {count(SCANNER_LOG, f' 06:{m:02d},')}")
print()
print("--- exit code: 0 = OK ---")
