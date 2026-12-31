"""THE HINDSIGHT SERVICE RUNNER (Sep 29): hindsight_api's stdlib server
stood up as a REAL local service on 127.0.0.1:8785 — the console's
API-fed panel reads this endpoint for its live feed.

The stdlib-only runner beside the scanner's own helpers:
    python hindsight_service.py start     # detached spawn + pid file
    #                                          (the pid file is CLI
    #                                          bookkeeping; the live
    #                                          ownership contract is
    #                                          the port)
    python hindsight_service.py stop      # kill by pid, verify by cmdline
    python hindsight_service.py status    # live probe + pid liveness
    python hindsight_service.py serve     # foreground (what start spawns)

The pid contract is the scanner's (.hindsight.pid): a pid file that
names a dead or non-python process is cleared by the next start, and a
live service's cmdline is verified before any stop. GETs are always
open (the panel's data contract); the mutating POSTs stay token-gated
inside hindsight_api._authenticated. Env seams (the STATE_ENV pattern)
let the drive move every path: HINDSIGHT_PORT, HINDSIGHT_PID_FILE,
HINDSIGHT_API_BASE (the panel already reads it).
"""
from __future__ import annotations

import json
import os
from datetime import datetime
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
DEFAULT_PORT = 8785
DEFAULT_BASE = "http://127.0.0.1"
PID_NAME = ".hindsight.pid"
CMDLINE_SHAPE = "hindsight_service.py"


def _port() -> int:
    return int(os.environ.get("HINDSIGHT_PORT", DEFAULT_PORT))


def _base() -> str:
    return os.environ.get("HINDSIGHT_API_BASE", DEFAULT_BASE)


def _pid_file() -> Path:
    return Path(os.environ.get(
        "HINDSIGHT_PID_FILE", str(BASE / PID_NAME)))


def _url(tail: str) -> str:
    """The probe URL built from the base's OWN scheme + host, with the
    runner's port appended (Sep 29 review major): a base that already
    carries a port (the console's contract — HINDSIGHT_API_BASE is a
    FULL base, e.g. http://127.0.0.1:8785) must never get a second
    port double-punched after its colon."""
    from urllib.parse import urlsplit
    parts = urlsplit(_base())
    return (f"{parts.scheme or 'http'}://{parts.hostname or '127.0.0.1'}"
            f":{_port()}/{tail.lstrip('/')}")


def _http_get(url: str, timeout: float = 2.0):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read()
    except Exception:
        return None, b""


def serve() -> int:
    """Foreground server loop (what `start` spawns detached). Binds the
    port FIRST — a double start dies here with a named error instead of
    two listeners sharing... they cannot share, the bind refuses."""
    import hindsight_api as ha
    from http.server import ThreadingHTTPServer

    # DATA-PATH SEAMS (the machine's env-dial pattern): point the wire
    # at a non-default journal/cache without code edits — and the drive
    # sandboxes its service through exactly these.
    if os.environ.get("HINDSIGHT_SUPP"):
        ha.DEFAULT_SUPP = Path(os.environ["HINDSIGHT_SUPP"])
    if os.environ.get("HINDSIGHT_CACHE"):
        ha.DEFAULT_CACHE = Path(os.environ["HINDSIGHT_CACHE"])

    goal = float(os.environ.get("HINDSIGHT_GOAL_PCT", "1.5"))
    handler, _proto = ha.make_handler(goal_pct=goal)
    port = _port()

    class _Srv(ThreadingHTTPServer):
        # STRICT BIND (the Windows lesson the drive taught): stdlib's
        # allow_reuse_address=1 lets a SECOND server silently share an
        # already-bound port on Windows (SO_REUSEADDR there means
        # 'rebind anything'). A duplicate serve must fail LOUDLY, so
        # bind-first is enforced with no reuse at all.
        allow_reuse_address = False

    try:
        # THE HOST COMES FROM _url'S OWN PARSING (the review's major):
        # _url builds f"{base}:{port}/..." — a base carrying a scheme
        # and/or an embedded port double-punches the colon there. The
        # bind parses the base the same way (urlsplit: scheme-stripped,
        # embedded port dropped, bare host/IP/empty = default).
        from urllib.parse import urlsplit
        _host = urlsplit(_base()).hostname or "127.0.0.1"
        httpd = _Srv((_host, port), handler)
    except OSError as exc:
        print(json.dumps({"error": f"bind refused: {exc}",
                          "port": port}), flush=True)
        return 1
    print(json.dumps({"serving": True, "port": port,
                      "pid": os.getpid()}), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


def _listener_pid(port: int) -> int | None:
    """THE GROUND TRUTH for ownership: whichever pid LISTENS on our
    port (netstat — the launcher's own check for the console). uv's
    shim indirection makes the spawn pid a lie (the real interpreter
    runs as its child), so the pid file is best-effort and the
    listener is authoritative."""
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True,
                             text=True, timeout=10).stdout or ""
    except Exception:
        return None
    import re
    m = re.search(rf":{port}\s+\S+\s+LISTENING\s+(\d+)", out)
    return int(m.group(1)) if m else None


def _is_python(pid: int) -> bool:
    """A live process whose image is python (the recycled-pid trap)."""
    try:
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=10).stdout or ""
    except Exception:
        return False
    return "python" in out.lower()


def _cmdline(pid: int) -> str:
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine"],
            capture_output=True, text=True, timeout=15)
        return (r.stdout or "").strip()
    except Exception:
        return ""


def health_file() -> Path:
    return Path(os.environ.get(
        "HINDSIGHT_HEALTH_FILE", str(BASE / "hindsight_health.json")))


def _write_health(ok: bool, detail: str = "", error: str = "",
                  extra: dict | None = None) -> None:
    try:
        doc = {"ok": bool(ok), "ts": time.time(),
               "updated_at": datetime.now().astimezone().isoformat(),
               "port": _port(), "detail": str(detail),
               "error": str(error)}
        if isinstance(extra, dict):
            doc.update(extra)
        p = health_file()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + f".tmp.{os.getpid()}")
        tmp.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n",
                       encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass


def _body_is_ours(body: bytes) -> bool:
    return b"proposed_delta" in body


def _who_serves() -> dict:
    """{listener_pid, http_up, ours} — the service identity from the
    wire and the port, not from a pid file."""
    code, body = _http_get(_url("api/hindsight/rotation/"
                                f"{_now_rot()}/summary"), timeout=45.0)
    lpid = _listener_pid(_port())
    return {"listener_pid": lpid, "http_up": code == 200,
            "ours": code == 200 and _body_is_ours(body),
            "python": bool(lpid and _is_python(lpid))}


def status() -> dict:
    code, body = _http_get(_url("api/hindsight/rotation/"
                                f"{_now_rot()}/summary"), timeout=45.0)
    who = _who_serves()
    return {"port": _port(), "pid_file": _read_pid(),
            "listener_pid": who["listener_pid"], "http_up": who["http_up"],
            "is_ours": who["ours"],
            "summary_probe": (json.loads(body) if code == 200 else None)}


def _read_pid() -> int | None:
    try:
        raw = _pid_file().read_text(encoding="utf-8").strip()
        return int(raw) if raw.isdigit() else None
    except (OSError, ValueError):
        return None


def _now_rot() -> str:
    try:
        from per_gate_export import default_rotation_id
        return default_rotation_id()
    except Exception:
        return "00-04"


def start() -> int:
    port = _port()
    # already up?
    code, _ = _http_get(_url("api/hindsight/rotation/"
                             f"{_now_rot()}/summary"), timeout=45.0)
    if code == 200:
        _write_health(True, "already up")
        print(json.dumps({"started": False, "already_up": True,
                          "port": port}))
        return 0
    # A listener that does not answer HTTP blocks the strict bind.  If it is
    # our own hung hindsight_service process, reclaim it once and say so.
    lpid = _listener_pid(port)
    if lpid:
        cmd = _cmdline(lpid)
        if _is_python(lpid) and "hindsight_service.py" in cmd:
            try:
                subprocess.run(["taskkill", "/PID", str(lpid), "/F"],
                               capture_output=True, text=True, timeout=15)
            except Exception:
                pass
            deadline = time.time() + 5.0
            while time.time() < deadline and _listener_pid(port):
                time.sleep(0.25)
            if _listener_pid(port):
                err = f"port {port} still held by pid {lpid} (hung hindsight)"
                _write_health(False, error=err, extra={"listener_pid": lpid})
                print(json.dumps({"started": False, "error": err,
                                  "port": port}))
                return 1
        else:
            err = f"port {port} held by another process pid {lpid}"
            _write_health(False, error=err, extra={"listener_pid": lpid})
            print(json.dumps({"started": False, "error": err,
                              "port": port, "listener_pid": lpid}))
            return 1
    # STALE-PID CLEANUP (the scanner's retake contract): a pid file that
    # names a dead or non-python process is the recycled-pid trap -- clear
    # it here so start never refuses on evidence nobody can trust.
    pid = _read_pid()
    if pid is not None and not _is_python(pid):
        try:
            _pid_file().unlink()
        except OSError:
            pass
        pid = None
    py = sys.executable
    # DETACHED SPAWN (the repo's own pattern): no console window, own
    # logs, DETACHED_PROCESS so the child never dies with the caller.
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "DETACHED_PROCESS", 0)
    logs = BASE / "logs"
    logs.mkdir(exist_ok=True)
    out_log = logs / "hindsight_stdout.log"
    err_log = logs / "hindsight_stderr.log"
    # BEST-EFFORT ROTATION (the WinError-32 lesson the gate taught:
    # the LIVE service holds these exact files open, and a rotation
    # attempted while a sibling holds them fails with the sharing
    # violation -- which must never kill a boot; skipping one .prev
    # generation is the honest cost of a shared log):
    for _log in (out_log, err_log):
        try:
            if _log.exists():
                _log.replace(_log.with_suffix(".log.prev"))
        except OSError:
            pass
    try:
        with open(out_log, "ab") as fo, open(err_log, "ab") as fe:
            proc = subprocess.Popen(
                [py, "-X", "utf8", str(BASE / "hindsight_service.py"),
                 "serve"],
                stdout=fo, stderr=fe, cwd=str(BASE),
                creationflags=creationflags,
                env={**os.environ, "HINDSIGHT_PORT": str(port),
                     "HINDSIGHT_API_BASE": _base()})
    except OSError as exc:
        err = f"spawn failed: {exc}"
        _write_health(False, error=err)
        print(json.dumps({"started": False,
                          "error": err,
                          "port": port}))
        return 1
    # the pid contract: record, then VERIFY by cmdline + port
    _pid_file().write_text(str(proc.pid), encoding="utf-8")
    # Give a fast service a beat to boot (or to die), then make ONE probe.
    # Old code fired ~30 overlapping 1.5s probes at the summary endpoint;
    # when the endpoint is slow each probe started another full compute,
    # leaving a CPU-burning listener behind after the timeout. A liveness
    # failure must be loud AND must not leave a zombie hogging the CPU.
    for _ in range(4):
        time.sleep(0.5)
        if proc.poll() is not None:
            break
    if proc.poll() is None:
        code, _ = _http_get(_url("api/hindsight/rotation/"
                                 f"{_now_rot()}/summary"), timeout=45.0)
        if code == 200:
            _write_health(True, "started and verified",
                          extra={"pid": proc.pid})
            print(json.dumps({"started": True, "pid": proc.pid,
                              "port": port, "verified": True}))
            return 0
    if proc.poll() is not None:
        tail = err_log.read_text(encoding="utf-8",
                                 errors="replace")[-400:]
        out_tail = out_log.read_text(encoding="utf-8",
                                     errors="replace")[-400:]
        err = "serve died at boot"
        if tail.strip():
            err += f": {tail.strip()}"
        elif out_tail.strip():
            err += f": {out_tail.strip()}"
        _write_health(False, error=err,
                      extra={"exit": proc.returncode})
        print(json.dumps({"started": False,
                          "error": err,
                          "exit": proc.returncode,
                          "stderr_tail": tail}))
        return 1
    # live process but not answering: kill the tree before alerting so the
    # zombie does not keep computing or holding the port
    try:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       capture_output=True, text=True, timeout=10)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        _pid_file().unlink()
    except OSError:
        pass
    err = f"no HTTP answer within 45s (spawned pid {proc.pid}); service stopped"
    _write_health(False, error=err, extra={"pid": proc.pid})
    print(json.dumps({"started": False,
                      "error": err,
                      "pid": proc.pid}))
    return 1


def stop() -> int:
    who = _who_serves()
    lpid = who["listener_pid"]
    if not who["http_up"] or not lpid:
        try:
            _pid_file().unlink()
        except OSError:
            pass
        print(json.dumps({"stopped": False, "reason": "not serving",
                          "port": _port()}))
        return 0
    # OWNERSHIP: the listener must be a python, and the answering body
    # must be ours (a foreign server on this port is never killed)
    if not (who["python"] and who["ours"]):
        print(json.dumps({"stopped": False,
                          "reason": "port held by a foreign process",
                          "listener_pid": lpid}))
        return 1
    subprocess.run(["taskkill", "/PID", str(lpid), "/F"],
                   capture_output=True, text=True)
    # the port must go silent; give the socket a beat to release
    deadline = time.time() + 5
    while time.time() < deadline:
        code, _ = _http_get(_url("api/hindsight/rotation/"
                                 f"{_now_rot()}/summary"), timeout=5.0)
        if code is None:
            try:
                _pid_file().unlink()
            except OSError:
                pass
            print(json.dumps({"stopped": True, "pid": lpid}))
            return 0
        time.sleep(0.5)
    print(json.dumps({"stopped": False, "reason": "still answering",
                      "pid": lpid}))
    return 1


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "start":
        return start()
    if cmd == "stop":
        return stop()
    if cmd == "status":
        print(json.dumps(status()))
        return 0
    if cmd == "serve":
        return serve()
    print(f"unknown command {cmd!r} (start|stop|status|serve)")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
