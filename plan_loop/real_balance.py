"""Read-only Kraken USD balance for the growth ladder.

One signed read of ``/0/private/Balance``.  There is no order endpoint, no
withdrawal and no file write.  Credentials come from the OS keyring
(service ``workshop``, same as the bot) or from env ``KRAKEN_API_KEY`` /
``KRAKEN_API_SECRET``.  Any failure returns ``ok=False``; the caller keeps its
paper balance and marks the source.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import config as C

API_URL = "https://api.kraken.com/0/private/Balance"
UA = "kraken-scout-plan-loop/1.0"
_LAST_NONCE = 0


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _credentials(service=None):
    service = C.BALANCE_KEYRING_SERVICE if service is None else service
    key = secret = ""
    try:
        import keyring
        key = keyring.get_password(service, "KRAKEN_API_KEY") or ""
        secret = keyring.get_password(service, "KRAKEN_API_SECRET") or ""
    except Exception:
        key = secret = ""
    if not key or not secret:
        key = (os.environ.get("KRAKEN_API_KEY") or "").strip()
        secret = (os.environ.get("KRAKEN_API_SECRET") or "").strip()
    if not key or not secret:
        raise RuntimeError("no Kraken API credentials in keyring or env")
    return key, secret


def _next_nonce() -> str:
    global _LAST_NONCE
    n = int(time.time() * 1000)
    if n <= _LAST_NONCE:
        n = _LAST_NONCE + 1
    _LAST_NONCE = n
    return str(n)


def _sign(path, data, secret, nonce):
    postdata = urllib.parse.urlencode({**data, "nonce": nonce})
    digest = hashlib.sha256((nonce + postdata).encode("utf-8")).digest()
    message = path.encode("utf-8") + digest
    # Kraken secrets are base64 text; the HMAC key is the decoded bytes.
    try:
        hm_key = base64.b64decode(secret, validate=True)
    except Exception:
        hm_key = secret.encode("utf-8")
    sig = hmac.new(hm_key, message, hashlib.sha512).digest()
    return postdata, base64.b64encode(sig).decode("ascii")


def fetch_usd_balance(timeout=None) -> float:
    """Signed read of /0/private/Balance.  Returns the USD total as float."""
    timeout = C.BALANCE_READ_TIMEOUT if timeout is None else float(timeout)
    key, secret = _credentials()
    path = "/0/private/Balance"
    nonce = _next_nonce()
    postdata, signature = _sign(path, {}, secret, nonce)
    req = urllib.request.Request(
        API_URL, data=postdata.encode("ascii"),
        headers={"API-Key": key, "API-Sign": signature, "User-Agent": UA,
                 "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        doc = json.loads(resp.read().decode("utf-8"))
    errors = doc.get("error") or []
    if errors:
        raise RuntimeError("; ".join(str(e) for e in errors))
    result = doc.get("result") or {}
    raw = result.get("ZUSD", result.get("USD"))
    if raw is None:
        raise RuntimeError("Kraken Balance has no ZUSD entry")
    usd = float(raw)
    if usd < 0:
        raise RuntimeError(f"Kraken Balance returned a negative ZUSD ({usd})")
    return usd


def read_kraken_usd(timeout=None) -> dict:
    """Read-only Kraken USD balance.  Never raises; ok=False on any failure."""
    try:
        usd = fetch_usd_balance(timeout=timeout)
        return {"ok": True, "usd": round(float(usd), 6),
                "source": "kraken_readonly_usd", "read_at": _now()}
    except Exception as exc:
        return {"ok": False, "usd": None, "source": "kraken_readonly_usd",
                "error": f"{exc.__class__.__name__}: {exc}", "read_at": _now()}
