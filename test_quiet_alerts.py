"""Pop-up restore proof: console toasts, Windows pop-ups, sounds and PC speech."""
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

PASS, FAIL = 0, 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + ("  " + str(detail) if detail else ""))
    if ok:
        PASS += 1
    else:
        FAIL += 1


app_src = (BASE / "app.py").read_text(encoding="utf-8")
bs_src = (BASE / "background_scanner.py").read_text(encoding="utf-8")
speak_src = (BASE / "speak_loud.ps1").read_text(encoding="utf-8")
trip_src = (BASE / "reminders" / "extension_tripwire.ps1").read_text(encoding="utf-8")
tide_src = (BASE / "reminders" / "tide_reminder.ps1").read_text(encoding="utf-8")

# 1. Restored noise primitives are back in active code.
check("console uses toasts for picks and alerts", "st.toast(" in app_src and "def _log_quiet" not in app_src)
check("console plays embedded alert sounds", "<audio autoplay" in app_src and "audio/wav;base64" in app_src)
check("console has Windows balloon notification",
      "System.Windows.Forms.NotifyIcon" in app_src and "ShowBalloonTip" in app_src)
check("console has Windows popup box for green light",
      "New-Object -ComObject WScript.Shell" in app_src and "4096+48" in app_src)
check("scanner has Windows popup box", "New-Object -ComObject WScript.Shell" in bs_src
      and "4096 + 48" in bs_src and "QUIET (window suppressed)" not in bs_src)
check("tripwire has Windows balloon", "NotifyIcon" in trip_src and "ShowBalloonTip" in trip_src
      and "PING SUPPRESSED" not in trip_src)
check("tide reminder has speech and popup",
      "SAPI.SpVoice" in tide_src and "WScript.Shell" in tide_src)
check("speech script plays by default", "$player.PlaySync()" in speak_src
      and "-NoPlay" not in speak_src and "-NoPlay" not in bs_src)
check("speech script has no playback switch", "[switch]$NoPlay" not in speak_src)

import background_scanner as bs

with tempfile.TemporaryDirectory(prefix="_popup_test_") as td:
    td = Path(td)
    (td / "assets").mkdir()
    for wav in (BASE / "assets").glob("alert_*.wav"):
        shutil.copy2(wav, td / "assets" / wav.name)
    bs.VOICE_LOG_FILE = str(td / "voice_log.jsonl")
    bs.QUIET_NOTICE_FILE = str(td / "scout_notices.jsonl")

    old_popen = subprocess.Popen
    popen_calls = []

    class FakeSpeak:
        def __init__(self, argv, **kw):
            popen_calls.append(list(argv))
            if "-OutFile" in argv:
                time.sleep(0.02)
                Path(argv[argv.index("-OutFile") + 1]).write_bytes(b"RIFF" + b"\x00" * 40)
            self.pid = 4242

        def poll(self):
            return 0

    try:
        subprocess.Popen = FakeSpeak
        bs._popup_box("BUY TEST", "BUY TEST\nEntry 1.0")
        box_calls = [c for c in popen_calls if any("Popup(" in str(a) for a in c)]
        check("popup box launches a Windows popup process",
              len(box_calls) == 1 and any("WScript.Shell" in str(a) for a in box_calls[0]),
              box_calls[:1])

        (td / "speak_loud.ps1").write_text("# dummy\n", encoding="utf-8")
        old_file = bs.__file__
        bs.__file__ = str(td / "background_scanner.py")
        pushed = []
        old_push = bs._push_to_phone_sided
        bs._push_to_phone_sided = lambda *a, **k: pushed.append((a, k))
        try:
            bs._speak_server("GET OUT NOW — SELL TEST", rate=1)
        finally:
            bs._push_to_phone_sided = old_push
            bs.__file__ = old_file
        speech_calls = [c for c in popen_calls if "speak_loud.ps1" in " ".join(c)]
        check("speech render requests PC playback (no -NoPlay)",
              bool(speech_calls) and "-NoPlay" not in speech_calls[0], speech_calls[:1])
        check("phone push path still called", len(pushed) == 1)
        vlines = [l for l in (td / "voice_log.jsonl").read_text(encoding="utf-8").splitlines()
                  if l.strip()]
        check("normal scanner line logged once in HER WORDS",
              len(vlines) == 1 and "GET OUT NOW" in json.loads(vlines[0])["text"], vlines)
    finally:
        subprocess.Popen = old_popen

    # 2. Console side: sounds, balloon, and a normal light-check toast.
    import app

    calls = []

    class FakeST:
        def __init__(self):
            self.session_state = {}

        def toast(self, text, icon=None, duration=None, **kw):
            calls.append(("toast", str(text), icon, duration))

        def markdown(self, text, **kw):
            calls.append(("md", str(text)))

    old_st = app.st
    old_app_file = app.__file__
    old_load_watch = app._load_watch
    old_load_state = app._load_console_state
    try:
        app.st = FakeST()
        app.__file__ = str(td / "app.py")
        app._play_sound("alarm")
        md = [c[1] for c in calls if c[0] == "md"]
        check("console sound injects autoplay audio",
              any("<audio autoplay" in m and "audio/wav;base64" in m for m in md), md[:1])

        balloon = []
        old_popen = subprocess.Popen
        try:
            subprocess.Popen = lambda argv, **kw: balloon.append(list(argv))
            app._desktop_notify("Alert title", "Alert body")
        finally:
            subprocess.Popen = old_popen
        check("console desktop balloon launches PowerShell NotifyIcon",
              len(balloon) == 1 and any("NotifyIcon" in str(a) and "ShowBalloonTip" in str(a)
                                        for a in balloon[0]), balloon[:1])

        calls.clear()
        app.st = FakeST()
        app._load_watch = lambda: {}
        app._load_console_state = lambda: {"goal_on": True}
        ran = app._light_check(None, None, None, {}, 0)
        toast_texts = [c[1] for c in calls if c[0] == "toast"]
        check("normal light-check cycle shows console toast",
              ran and any("no trades yet" in t for t in toast_texts), toast_texts)
        check("normal light-check cycle plays sound",
              any(c[0] == "md" and "<audio autoplay" in c[1] for c in calls))

        calls.clear()
        app.st = FakeST()
        app.st.session_state["her_words_last_ts"] = "2026-12-15T15:02:00-07:00"
        (td / "voice_log.jsonl").write_text("\n".join([
            json.dumps({"ts": "2026-12-15T15:02:00-07:00", "text": "Older line"}),
            json.dumps({"ts": "2026-12-17T09:05:00-07:00", "text": "GET OUT NOW — SELL TEST"}),
        ]) + "\n", encoding="utf-8")
        app._toast_new_her_words()
        toast_texts = [c[1] for c in calls if c[0] == "toast"]
        check("scanner alert line shows a console toast again",
              any("GET OUT NOW" in t for t in toast_texts), toast_texts)
        check("scanner alert toast also plays alarm sound",
              any(c[0] == "md" and "audio/wav;base64" in c[1] for c in calls))
    finally:
        app.st = old_st
        app.__file__ = old_app_file
        app._load_watch = old_load_watch
        app._load_console_state = old_load_state

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
