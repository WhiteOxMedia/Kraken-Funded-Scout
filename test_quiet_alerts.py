"""Quiet-mode proof: no PC pop-up/beep in a normal cycle, one quiet notice works."""
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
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

# 1. Removed noise primitives are gone from active code.
check("no browser toast calls in console", "st.toast(" not in app_src)
check("no embedded autoplay audio", "<audio autoplay" not in app_src and "audio/wav;base64" not in app_src)
check("no Windows popup in console", "WScript.Shell" not in app_src)
check("no Windows balloon in console", "NotifyIcon" not in app_src)
check("no Windows popup in scanner", "WScript.Shell" not in bs_src and "Popup(" not in bs_src)
check("no Windows balloon in tripwire", "NotifyIcon" not in trip_src)
check("no speech/popup in tide reminder", "SAPI.SpVoice" not in tide_src and "WScript.Shell" not in tide_src)
check("speech script only plays when -Play is passed",
      "if ($Play -and (-not $NoPlay))" in speak_src)

import background_scanner as bs

with tempfile.TemporaryDirectory(prefix="_quiet_test_") as td:
    td = Path(td)
    bs.VOICE_LOG_FILE = str(td / "voice_log.jsonl")
    bs.QUIET_NOTICE_FILE = str(td / "scout_notices.jsonl")

    # 2. Normal scanner cycle: popup box logs only, speech render is silent.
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
        check("popup box launches no Windows process", len(popen_calls) == 0, popen_calls)
        (td / "speak_loud.ps1").write_text("# dummy\n", encoding="utf-8")
        old_file = bs.__file__
        bs.__file__ = str(td / "background_scanner.py")
        pushed = []
        old_push = bs._push_to_phone_sided
        bs._push_to_phone_sided = lambda *a, **k: pushed.append((a, k))
        try:
            bs._speak_server("Normal cycle line", rate=2)
        finally:
            bs._push_to_phone_sided = old_push
            bs.__file__ = old_file
        argv0 = popen_calls[0] if popen_calls else []
        check("speech render requested with -NoPlay", "-NoPlay" in argv0, argv0[:8])
        check("speech render is not a Windows box", not any(
            ("WScript" in str(a) or "Popup" in str(a)) for a in argv0))
        check("phone push path still called", len(pushed) == 1)
        vlines = [l for l in (td / "voice_log.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        check("normal line logged once in HER WORDS",
              len(vlines) == 1 and json.loads(vlines[0])["text"] == "Normal cycle line")
    finally:
        subprocess.Popen = old_popen

    # 3. Kept quiet notice works: a real push success writes one PUSH notice.
    bs._push_topic = lambda: "quiet-test-topic"
    bs._push_dry_run = lambda: False
    bs._record_push_result = lambda *a, **k: None

    class FakeResp:
        status = 200

        def read(self):
            return b'{"id":"test"}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    old_urlopen = urllib.request.urlopen
    urllib.request.urlopen = lambda *a, **k: FakeResp()
    try:
        ok = bs._send_ntfy("Buy TEST Now", "high", "attempt 1/2",
                           title="Quiet Test Push", kind="entry")
    finally:
        urllib.request.urlopen = old_urlopen
    notices = [json.loads(l) for l in (td / "scout_notices.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    check("quiet notice written when push fires", ok and len(notices) == 1
          and notices[0]["kind"] == "PUSH" and "Quiet Test Push" in notices[0]["text"], notices)

    # 4. Console side: no sound injection; quiet notice renders; HER WORDS once.
    import app
    check("console sound function injects no audio", "<audio" not in app_src[
        app_src.index("def _play_sound"):app_src.index("def _play_sound") + 250])

    calls = []

    class FakeST:
        def __init__(self):
            self.session_state = {}

        def container(self):
            return FakeCtx()

        def expander(self, title, expanded=False):
            calls.append(("title", title))
            return FakeCtx()

        def markdown(self, text, **kw):
            calls.append(("md", str(text)))

    class FakeCtx:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    old_st = app.st
    old_app_file = app.__file__
    old_load_watch = app._load_watch
    try:
        app.st = FakeST()
        app.__file__ = str(td / "app.py")
        app._load_watch = lambda: {}
        app._play_sound("alarm")
        check("console play_sound makes no page element", calls == [], calls)

        # one older line + the newest line in HER WORDS
        (td / "voice_log.jsonl").write_text("\n".join([
            json.dumps({"ts": "2026-12-15T15:02:00-07:00", "text": "Older line once"}),
            json.dumps({"ts": "2026-12-15T15:03:00-07:00", "text": "Newest line once"}),
        ]) + "\n", encoding="utf-8")
        calls.clear()
        app._render_her_words()
        all_text = "\n".join(str(item[1]) for item in calls)
        check("HER WORDS shows newest text once (not in title and body)",
              all_text.count("Newest line once") == 1, all_text[:300])
        check("HER WORDS still shows older history once",
              all_text.count("Older line once") == 1)

        # quiet notice rendering from same notices file
        (td / "scout_notices.jsonl").write_text(
            json.dumps({"ts": "2026-12-15T17:10:00", "kind": notices[0]["kind"],
                        "text": notices[0]["text"]}) + "\n", encoding="utf-8")
        calls.clear()
        app._render_quiet_notice()
        rendered = "\n".join(str(item[1]) for item in calls)
        check("kept quiet notice renders in console without toast/sound",
              "NOTICE" in rendered and "Quiet Test Push" in rendered, rendered[:220])
    finally:
        app.st = old_st
        app.__file__ = old_app_file
        app._load_watch = old_load_watch

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
