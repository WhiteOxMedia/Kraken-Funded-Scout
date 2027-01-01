"""Tests for --freeze-live-dir in paper_twin_2026_12_29.py.

Paper only. No live file, live setting or live process is touched.
Run: python -X utf8 test_twin_freeze_live_dir_20270101.py

Covers:
  1. the copy is made once and reused (a second call does not re-copy);
  2. the run reads the frozen copy and not the live folder;
  3. the copy time, source path and copy path land in the run JSON;
  4. with the flag off the path lookup is the live folder;
  5. the twin CLI and shard runner expose the flag and forward it.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import paper_twin_2026_12_29 as tw
import scout_paths

PASS = 0
FAIL = 0
FAILED = []


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS  " + name)
    else:
        FAIL += 1
        FAILED.append(name)
        print("FAIL  " + name + "  " + str(detail))


def main():
    tmp = Path(tempfile.mkdtemp(prefix="twin_freeze_test_"))
    src = tmp / "live_src"
    (src / "sandbox" / "funded_tournament").mkdir(parents=True)
    (src / "racer_config.json").write_text(
        json.dumps({"active_setting": {"family": "FROZEN_ONE"}}),
        encoding="utf-8")
    (src / "console_state.json").write_text(
        json.dumps({"rule5": True}), encoding="utf-8")
    (src / "racer_suspend.json").write_text("{}", encoding="utf-8")
    (src / "spread_table.json").write_text("{}", encoding="utf-8")
    (src / "popups.jsonl").write_text("", encoding="utf-8")
    (src / "push_results.jsonl").write_text("", encoding="utf-8")
    (src / "scout_alert_times.jsonl").write_text("", encoding="utf-8")
    (src / "some_helper.py").write_text("X = 1\n", encoding="utf-8")
    (src / "heavy.db").write_text("not copied", encoding="utf-8")
    (src / "old.log").write_text("not copied", encoding="utf-8")
    (src / "backup.json.2026-12-30").write_text("not copied", encoding="utf-8")
    (src / "sandbox" / "racer_config.json").write_text("{}", encoding="utf-8")
    (src / "sandbox" / "funded_tournament" / "state.json").write_text(
        "{}", encoding="utf-8")

    saved_env = os.environ.get("SCOUT_LIVE_DIR")
    saved_live = {
        "LIVE": tw.LIVE,
        "LIVE_CFG_PATH": tw.LIVE_CFG_PATH,
        "LIVE_DB": tw.LIVE_DB,
        "LIVE_ALERT_TIMES": tw.LIVE_ALERT_TIMES,
        "LIVE_POPUPS": tw.LIVE_POPUPS,
        "LIVE_FREEZE": dict(tw.LIVE_FREEZE),
    }
    saved_sys_path = list(sys.path)
    dest = tmp / "frozen_run"
    os.environ["SCOUT_LIVE_DIR"] = str(src)
    try:
        info1 = tw._apply_freeze_live_dir(True, freeze_dir=dest)
        check("freeze: flag on makes the copy and returns details",
              isinstance(info1, dict) and info1.get("enabled") is True
              and bool(info1.get("copied_at_utc"))
              and info1.get("source_path") == str(src.resolve())
              and info1.get("copy_path") == str(dest.resolve()),
              info1)
        check("freeze: copy has config, code and small state files",
              (dest / "racer_config.json").is_file()
              and (dest / "console_state.json").is_file()
              and (dest / "some_helper.py").is_file()
              and (dest / "sandbox" / "racer_config.json").is_file()
              and (dest / "sandbox" / "funded_tournament"
                   / "state.json").is_file()
              and not (dest / "heavy.db").exists()
              and not (dest / "old.log").exists()
              and not (dest / "backup.json.2026-12-30").exists(),
              sorted(p.name for p in dest.iterdir()))
        check("freeze: path lookup points at the frozen copy",
              scout_paths.live_dir() == dest.resolve()
              and tw.LIVE == dest.resolve()
              and tw.LIVE_CFG_PATH == dest.resolve() / "racer_config.json"
              and os.environ.get("SCOUT_LIVE_DIR") == str(dest.resolve()),
              (scout_paths.live_dir(), tw.LIVE,
               os.environ.get("SCOUT_LIVE_DIR")))

        # Change the live source after the freeze: the run must read the copy.
        (src / "racer_config.json").write_text(
            json.dumps({"active_setting": {"family": "LIVE_CHANGED"}}),
            encoding="utf-8")
        (src / "console_state.json").write_text(
            json.dumps({"rule5": False}), encoding="utf-8")
        (src / "new_file_after_freeze.json").write_text(
            "{}", encoding="utf-8")
        cfg_now = tw.load_live_config()
        check("frozen read: load_live_config reads the copy, not the live folder",
              cfg_now["active_setting"]["family"] == "FROZEN_ONE",
              cfg_now)
        console_now = json.loads(
            (Path(scout_paths.live_dir()) / "console_state.json").read_text(
                encoding="utf-8"))
        check("frozen read: console state comes from the copy, not the live folder",
              console_now.get("rule5") is True,
              console_now)

        # Second call must reuse the copy and must not re-copy.
        (dest / "keep_me.txt").write_text("keep", encoding="utf-8")
        info2 = tw._apply_freeze_live_dir(True)
        check("freeze: second call reuses the copy (no re-copy)",
              info2.get("copied_at_utc") == info1.get("copied_at_utc")
              and info2.get("copy_path") == info1.get("copy_path")
              and (dest / "keep_me.txt").is_file()
              and not (dest / "new_file_after_freeze.json").exists()
              and json.loads((dest / "racer_config.json").read_text(
                  encoding="utf-8"))["active_setting"]["family"]
              == "FROZEN_ONE",
              (info1, info2))
        # Reset the in-process marker to prove the on-disk marker also reuses.
        tw.LIVE_FREEZE.update({"enabled": False, "copied_at_utc": None,
                               "source_path": None, "copy_path": None})
        info3 = tw._freeze_live_dir(freeze_dir=dest, source=src)
        check("freeze: marker reuse also holds for a direct call",
              info3.get("copied_at_utc") == info1.get("copied_at_utc")
              and (dest / "keep_me.txt").is_file()
              and not (dest / "new_file_after_freeze.json").exists(),
              info3)

        # The self-copy bug: with SCOUT_LIVE_DIR set, the copy target must be
        # a new run-owned temp folder, never the live source itself.
        os.environ["SCOUT_LIVE_DIR"] = str(src)
        tw.LIVE_FREEZE.update({"enabled": False, "copied_at_utc": None,
                               "source_path": None, "copy_path": None})
        info4 = tw._apply_freeze_live_dir(True)
        copy4 = Path(str(info4.get("copy_path") or "")).resolve()
        check("freeze: SCOUT_LIVE_DIR set -> copy path is a new temp folder, never the source",
              copy4 != src.resolve()
              and src.resolve() not in copy4.parents
              and copy4.is_dir()
              and (copy4 / "racer_config.json").is_file()
              and not (src / tw.LIVE_FREEZE_MARKER).exists()
              and (src / "racer_config.json").is_file(),
              (info4, copy4, src))
        shutil.rmtree(copy4, ignore_errors=True)

        # Even an explicit target equal to the source must redirect to a new
        # temp folder, never copy the live source onto itself.
        tw.LIVE_FREEZE.update({"enabled": False, "copied_at_utc": None,
                               "source_path": None, "copy_path": None})
        info5 = tw._freeze_live_dir(freeze_dir=src, source=src)
        copy5 = Path(str(info5.get("copy_path") or "")).resolve()
        check("freeze: explicit source target is redirected to a new temp folder",
              copy5 != src.resolve()
              and src.resolve() not in copy5.parents
              and copy5.is_dir()
              and not (src / tw.LIVE_FREEZE_MARKER).exists(),
              (info5, copy5, src))
        shutil.rmtree(copy5, ignore_errors=True)

        out = tw._freeze_live_dir_json({}, info1)
        blk = out.get("freeze_live_dir") or {}
        check("json: copy time, source path and copy path land in the run JSON",
              blk.get("copied_at_utc") == info1.get("copied_at_utc")
              and blk.get("source_path") == str(src.resolve())
              and blk.get("copy_path") == str(dest.resolve()),
              blk)
        plain = tw._freeze_live_dir_json({"tiers_run": ["1k"]}, None)
        check("json: no freeze block when the flag is off",
              "freeze_live_dir" not in plain, plain)

        src_run = (ROOT / "paper_twin_2026_12_29.py").read_text(
            encoding="utf-8")
        src_runner = (ROOT / "paper_twin_2026_12_29_shard_runner.py").read_text(
            encoding="utf-8")
        check("run_full: freeze option is applied and recorded in the JSON",
              "_apply_freeze_live_dir(freeze_live_dir)" in src_run
              and "_freeze_live_dir_json(out, freeze_info)" in src_run
              and "freeze_live_dir=args.freeze_live_dir" in src_run,
              "")
        check("shard runner: forwards --freeze-live-dir to run_full",
              '"--freeze-live-dir"' in src_runner
              and "freeze_live_dir=args.freeze_live_dir" in src_runner,
              "")
    finally:
        for k, v in saved_live.items():
            if k == "LIVE_FREEZE":
                tw.LIVE_FREEZE.clear()
                tw.LIVE_FREEZE.update(v)
            else:
                setattr(tw, k, v)
        sys.path[:] = saved_sys_path
        if saved_env is None:
            os.environ.pop("SCOUT_LIVE_DIR", None)
        else:
            os.environ["SCOUT_LIVE_DIR"] = saved_env

    before_path = str(tw.LIVE)
    before_env = os.environ.get("SCOUT_LIVE_DIR")
    off = tw._apply_freeze_live_dir(False)
    check("flag off: no copy, path lookup is the live folder",
          off is None
          and os.environ.get("SCOUT_LIVE_DIR") == before_env
          and str(tw.LIVE) == before_path
          and scout_paths.live_dir() == tw.LIVE
          and not tw.LIVE_FREEZE.get("enabled"),
          (off, tw.LIVE, os.environ.get("SCOUT_LIVE_DIR")))

    # When SCOUT_LIVE_DIR is unset, the source must fall back to a real live
    # folder instead of a path that does not exist.
    saved_default = scout_paths.DEFAULT_LIVE_DIR
    try:
        os.environ.pop("SCOUT_LIVE_DIR", None)
        scout_paths.DEFAULT_LIVE_DIR = str(tmp / "no_such_live_folder")
        fallback = tw._freeze_source_dir()
        check("freeze: SCOUT_LIVE_DIR unset -> real live folder fallback",
              fallback.is_dir() and fallback == ROOT.resolve(),
              (fallback, ROOT.resolve()))
    finally:
        scout_paths.DEFAULT_LIVE_DIR = saved_default
        if saved_env is None:
            os.environ.pop("SCOUT_LIVE_DIR", None)
        else:
            os.environ["SCOUT_LIVE_DIR"] = saved_env

    hp = subprocess.run(
        [sys.executable, "-X", "utf8",
         str(ROOT / "paper_twin_2026_12_29.py"), "--help"],
        capture_output=True, text=True, cwd=str(ROOT))
    check("cli: twin exposes --freeze-live-dir",
          hp.returncode == 0
          and "--freeze-live-dir" in (hp.stdout + hp.stderr),
          (hp.stdout + hp.stderr)[-400:])
    hs = subprocess.run(
        [sys.executable, "-X", "utf8",
         str(ROOT / "paper_twin_2026_12_29_shard_runner.py"), "--help"],
        capture_output=True, text=True, cwd=str(ROOT))
    check("cli: shard runner exposes --freeze-live-dir",
          hs.returncode == 0
          and "--freeze-live-dir" in (hs.stdout + hs.stderr),
          (hs.stdout + hs.stderr)[-400:])

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{PASS} pass, {FAIL} fail")
    if FAILED:
        print("FAILED:", FAILED)
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
