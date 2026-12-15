# Chat ownership

Three working chats touch this repo: the live Scout chat, the sandbox chat and
the site chat. Each chat owns its files. **A chat must not edit a file outside
its list.** If a change needs two lists, ask Anthony; he names one chat to make
the change. This file changes no code.

## Live Scout chat

Owns the live books and their guard:

- `paper_books.py`, `paper_*.jsonl`, `paper_*_state.json`, `paper_*_results.json`,
  `paper_daily.jsonl`, `paper_books.pid`
- `push_rule.py`, `tier_calibration.py`, `h_refusals.py`, `calibrations\`
- `watchdog_jobs.py`, `nightly_selfcheck.py`, `start_scout_jobs.ps1`,
  `backup_scout.ps1`, `restart_h.ps1`, `ops\scout_jobs.json`, `ops\err_notes.txt`
- `collect_1m.py`, `collect_new_coins.py`, `wick_paper.py`, `new_coin_history.json`
- `sandbox\backfill_1m.py`, `sandbox\start_backfill.ps1` and its runtime files
  `sandbox\logs\backfill.hb`, `.pid`, `.lock` (the live backfill job)
- `logs\paper_*`, `logs\collect_*`, `logs\*.hb`,
  `logs\nightly_selfcheck.txt`, `logs\start_scout_jobs.log`, `backups\`
- `SCOUT_OPS.md`

## Sandbox chat

Owns the data work and the lab:

- `sandbox\` data and analysis: `sandbox\sandbox.db`, `sandbox\progress.json`,
  `sandbox\REPORT.md`, `sandbox\INVENTORY.md`, the depth and window scripts
  (not `backfill_1m.py` or its runtime files, which are the live job)
- `scratch\`
- the sandbox's own analysis files at the repo root (`depth_*`, `windows.json`
  when used for the lab)

## Site chat

Owns the website and the Pro pages:

- `pool\`, `xmrjackpot-seo\`, `deployctl\`
- the site's tests and assets inside those folders
- `scout_app.json` and the Pro gate files under `pool\static\`

## Shared, by Anthony's word only

- `kraken_scout\app.py` (the console), `background_scanner.py`, `config.py`,
  `contest_*`, and the rest of the scanner stack
- `README.md`, `CHAT_OWNERSHIP.md`, `CODEOWNERS_PATHS`
- `requirements*.txt`, `pyproject.toml`, `.github\`

A chat that needs a shared file states the change and waits for Anthony. The
phone, Scout Pro and the live books are not for another chat to change.
