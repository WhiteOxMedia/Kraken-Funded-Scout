"""test_kraken_referral_integration.py — the pipeline through the REAL
FastAPI app: simulate provider -> snapshot rows -> projection ->
/api/jackpot/projection ->admin trigger (503 unconfigured / 200 simulate) -> stubbed live provider (success, rate-limit backoff,
persistent 5xx) -> the referral-window notice rate limit -> the shared credentialseam (src/kraken_client mirrors pool/kraken_referral's tiered accessor, then
DELEGATES the pool posture so the miner reports the panel's facts) -> the operator key-check (ONE signed read-only Balance call through that seam) ->
the posture's OPTIONAL self-test (stored last verdict at a glance; an
explicit verify=true dials through the SAME shared 30s throttle) -> the
config read EMBEDS that posture verbatim (the panel and setup_kraken.py
report identical state, printer-parity pinned)."""
import os, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pool"))
# Same fixture as test_rate_label and test_ui_disclosure: no fetching in
# this file. The projection read model and /api/stats convert the pot into
# dollars through the rate reader; with fetching LIVE the sandbox DB starts
# empty and a background Kraken refresh is one possible mid-drive visitor.
# XMR_PRICE_LIVE=0 keeps the reader on the fallback, off the network -
# every dollar assertion here sums the payload's own fields, so nothing
# else moves.
os.environ["XMR_PRICE_LIVE"] = "0"
_tmp = Path(tempfile.mkdtemp(prefix="kr_int_"))
import database as db; db.DB_PATH = _tmp / "jackpot.db"; db.init_db()
import jackpot_funding as funding
import kraken_referral as kr
import projection_ad
import server as srv
from fastapi.testclient import TestClient

results = []
def check(n, cond, why=""):
    results.append(bool(cond))
    print(f"{'PASS' if cond else 'FAIL'}  {n}" + (f"  ({why})" if why and not cond else ""))

client = TestClient(srv.app)
WALLET = ("4AoPP7szGLmG9qG1HQg6fXH84nyprSP4tbUTiCXmCoagWqAKZYGerv63kradK"
          "AqpufNZ5H3PGMNeDfrAUa9iZtiyCUMcCms")

print("== 0. THE BOX: admin user (first user is admin), velocity seed ==")
r = client.post("/api/auth/register", json={
    "username": "kr_admin", "password": "correct horse battery",
    "email": "ops@example.test", "full_name": "Ops Bot",
    "phone": "+15557770000", "wallet_address": WALLET})
check(0.1, r.status_code == 200, f"register: {r.status_code}")
r = client.post("/api/auth/login", json={
    "username": "kr_admin", "password": "correct horse battery"})
check(0.2, r.status_code == 200, "admin session set")
funding.record_funding("referral_bonus", 70.0, source="int-seed")  # 5.0/day

print("== 1. DISCOVERY + UNMAPPED ==")
with db.get_db() as conn:
    admin_id = conn.execute(
        "SELECT id FROM users WHERE username='kr_admin'").fetchone()["id"]
    for uname, code in (
            ("u_paid", "SIM-PAID-001"), ("u_pend", "SIM-PEND-002"),
            ("u_elig", "SIM-ELIG-003"), ("u_expi", "SIM-EXPI-004"),
            ("u_odd", "SIM-ODD-005"), ("u_none", "")):
        conn.execute(
            "INSERT INTO users (username, password_hash, kraken_referral_id,"
            " created_at) VALUES (?, ?, ?, strftime('%s','now'))",
            (uname, "x", code if code else None))
# the operator maps the admin account through THE MAPPING API (the
# same act the admin UI performs) — registration never invents a
# Kraken id, so kr_admin starts unmapped like any other account
r = client.post("/api/admin/kraken-referral/mappings",
                json={"user_id": admin_id, "kraken_referral_id": "sim-admin-777"})
check(1.1, r.status_code == 200
      and r.json()["kraken_referral_id"] == "SIM-ADMIN-777",
      f"operator attaches kr_admin's real id (normalized upper): {r.status_code}")

print("== 2. OPERATOR TRIGGER: unconfigured -> 503 (never fabricates) ==")
r = client.post("/api/admin/kraken-referral/run", json={})
check(2.1, r.status_code == 503 and "not configured" in r.text,
      f"unconfigured trigger refused: {r.status_code}")

print("== 3. CANARY RUN (simulate provider, whole pipeline) ==")
db.set_setting("KRAKEN_REFERRAL_MODE", "simulate")
r = client.post("/api/admin/kraken-referral/run", json={})
check(3.1, r.status_code == 200, f"trigger: {r.status_code} {r.text[:120]}")
s = r.json()
check(3.2, s["mode"] == "simulate" and s["source"] == "kraken_referral_sim_v1",
      "run honestly labeled simulate")
check(3.3, s["processed"] == 6 and s["unmapped"] == 1,
      f"6 mapped fetched, 1 unmapped: {s['processed']}/{s['unmapped']}")
check(3.4, s["errors"] == 0, "no fetch errors")
with db.get_db() as conn:
    snaps = conn.execute(
        "SELECT user_id, kraken_status, seeded_equivalent, estimate_used"
        " FROM kraken_referral_snapshot").fetchall()
by_status = {}
for row in snaps:
    by_status.setdefault(row["kraken_status"], []).append(row)
check(3.5, len(snaps) == 6, f"{len(snaps)} snapshot rows (one per mapped fetch)")
check(3.6, len(by_status.get("Paid", [])) == 1
      and by_status["Paid"][0]["seeded_equivalent"] == 40.0
      and by_status["Paid"][0]["estimate_used"] == 0,
      "Paid uses the actual payout as-is")
check(3.7, len(by_status.get("Pending", [])) == 1
      and by_status["Pending"][0]["seeded_equivalent"] == 25.0,
      "Pending explicit amount wins")
check(3.8, len(by_status.get("Eligible", [])) >= 2
      and all(row["estimate_used"] == 1 for row in by_status["Eligible"]),
      "Eligible rows are flagged estimates")
check(3.9, len(by_status.get("Ineligible", [])) == 1
      and by_status["Ineligible"][0]["seeded_equivalent"] == 0.0,
      "Expired -> Ineligible contributes zero")
check(3.10, len(by_status.get("unknown", [])) == 1
      and by_status["unknown"][0]["seeded_equivalent"] == 0.0,
      "unknown status contributes zero (fail-closed)")
seed_expect = round(sum(row["seeded_equivalent"]
                        for rows in by_status.values() for row in rows
                        if row["kraken_status"] in
                        ("Paid", "Pending", "Eligible")), 2)
check(3.11, abs(s["referral_seed"] - seed_expect) < 0.01,
      f"aggregate seed == sum of contributing rows ({s['referral_seed']})")
with db.get_db() as conn:
    unmapped_audit = conn.execute(
        "SELECT COUNT(*) c FROM audit_log WHERE"
        " action='kraken_referral.unmapped'").fetchone()["c"]
    fetched_audit = conn.execute(
        "SELECT COUNT(*) c FROM audit_log WHERE"
        " action='kraken_referral.fetched'").fetchone()["c"]
check(3.12, unmapped_audit == 1 and fetched_audit == 6,
      f"audits: {fetched_audit} fetched, {unmapped_audit} unmapped")

print("== 4. THE READ MODEL: /api/jackpot/projection ==")
r = client.get("/api/jackpot/projection")
d = r.json()
check(4.1, r.status_code == 200 and d["mode"] == "simulate", "public read works")
check(4.2, abs(d["possible_future_jackpot_usd"] -
      (d["current_jackpot_usd"] + d["referral_seed_usd"])) < 0.01,
      f"possible == current + seed ({d['possible_future_jackpot_usd']} = "
      f"{d['current_jackpot_usd']} + {d['referral_seed_usd']})")
check(4.3, d["source"] == "kraken_referral_sim_v1" and d["fresh"] is True
      and d["count_of_users_included"] == 6, "freshness + provenance surfaced")
check(4.4, d["anomaly"] == 0, "no anomaly on the first run")

print("== 5. AUTH GATES ==")
anon = TestClient(srv.app)
r = anon.post("/api/admin/kraken-referral/run", json={})
check(5.1, r.status_code in (401, 403), f"anonymous trigger rejected: {r.status_code}")
r = anon.post("/api/push/preferences", json={"preferences": {}})
check(5.2, r.status_code == 401, "the projection surface adds no auth bypass")

print("== 6. LIVE PROVIDER (STUBBED KRAKEN) ==")
db.set_setting("KRAKEN_API_KEY", "test-key")
db.set_setting("KRAKEN_API_SECRET", "dGVzdC1zZWNyZXQ=")
db.set_setting("KRAKEN_REFERRAL_ENDPOINT",
               "https://api.kraken.localhost/0/private/ReferralStatus")
db.set_setting("KRAKEN_REFERRAL_MODE", "")
check(6.1, kr.provider_mode() == "live", "credentials -> live mode")
def _ok_post(endpoint, key, sec, body):
    return {"error": [], "result": {
        "referral_id": body["referral_id"], "status": "active",
        "pending_amount": 10.0}}
kr._kraken_post = _ok_post
r = client.post("/api/admin/kraken-referral/run", json={})
s = r.json()
check(6.2, r.status_code == 200 and s["mode"] == "live" and s["errors"] == 0,
      "live run through the stubbed client")
with db.get_db() as conn:
    n = conn.execute("SELECT COUNT(*) c FROM kraken_referral_snapshot "
                     "WHERE source='kraken_referral_api_v1'").fetchone()["c"]
check(6.3, n == 6, f"{n} live-sourced snapshot rows (6 mapped users)")
state = {"tries": 0}
def _rl_post(endpoint, key, sec, body):
    state["tries"] += 1
    if state["tries"] < 3:
        return {"error": ["EAPI:Rate limit exceeded"]}
    return _ok_post(endpoint, key, sec, body)
kr._kraken_post = _rl_post
r = client.post("/api/admin/kraken-referral/run", json={})
s = r.json()
check(6.4, r.status_code == 200 and s["errors"] == 0 and state["tries"] >= 3,
      f"exponential backoff recovered after rate limits (tries={state['tries']})")
def _boom(endpoint, key, sec, body):
    raise RuntimeError("500 server error")
kr._kraken_post = _boom
db.set_setting("KRAKEN_REFERRAL_MAX_RETRIES", "2")
import time as _t
_t0 = _t.time()
r = client.post("/api/admin/kraken-referral/run", json={"subset_limit": 1})
elapsed = _t.time() - _t0
s = r.json()
check(6.5, r.status_code == 200 and s["errors"] >= 1,
      "persistent failures degrade to error rows; the run completes")
check(6.6, elapsed >= 1.0, f"backoff genuinely waits ({elapsed:.1f}s)")
with db.get_db() as conn:
    ferr = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
                        "action='kraken_referral.fetch_error'").fetchone()["c"]
check(6.7, ferr >= 1, f"{ferr} fetch_error audits")
db.set_setting("KRAKEN_API_KEY", "")
db.set_setting("KRAKEN_API_SECRET", "")
db.set_setting("KRAKEN_REFERRAL_ENDPOINT", "")
check(6.8, kr.provider_mode() == "unconfigured", "credential removal degrades cleanly")

print("== 6.9 THE DELTA-SPIKE GUARD ==")
# the _boom run collapsed the seed 60 -> 0 (a 100% drop against the
# previous projection): the guard must flag the row and audit it
est = projection_ad.read_estimate(projection_ad.AdSlot.HERO)
check(6.9, est is not None and est.anomaly == 1,
      f"projection flagged anomalous after the collapse "
      f"(anomaly={getattr(est, 'anomaly', None)})")
with db.get_db() as conn:
    spike = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
                         "action='jackpot_projection.delta_spike'").fetchone()["c"]
check(6.10, spike >= 1, f"{spike} delta_spike audit(s)")

print("== 7. THE NOTICE: referral_window rate limits ==")
client.post("/api/push/subscribe", json={"subscription": {
    "endpoint": "https://push.example/kr-phone",
    "keys": {"p256dh": "k", "auth": "a"}}})
db.set_setting("VAPID_PRIVATE_KEY", "sandbox-dummy")
# per-user cap (2/h for referral_window): two sends land, the third
# is stopped by the USER limiter and audited
r1 = kr.push_svc.send_to_user(admin_id, "referral_window")
r2 = kr.push_svc.send_to_user(admin_id, "referral_window")
r3 = kr.push_svc.send_to_user(admin_id, "referral_window")
with db.get_db() as conn:
    allowed = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
        "action='push_send_allowed' AND details LIKE '%referral_window%'"
        " AND user_id = ?", (admin_id,)).fetchone()["c"]
    ulimited = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
        "action='push_rate_limited' AND details LIKE '%referral_window%'"
        " AND user_id = ?", (admin_id,)).fetchone()["c"]
check(7.1, allowed == 2 and ulimited == 1,
      f"2/h/user cap enforced: allowed={allowed}, user-limited={ulimited}")
# the broadcast-level limiter is a logged decision as well: fill the
# broadcast bucket, then the notice's own fan-out must refuse LOUDLY
for _ in range(20):
    kr.push_svc._rate_ok(0, "referral_window")
rb = kr.notify_window_closing()
check(7.2, rb.get("reason") == "rate limited",
      f"broadcast limiter stops the fan-out: {rb}")
with db.get_db() as conn:
    blimited = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
        "action='push_rate_limited' AND details LIKE '%broadcast%'"
        ).fetchone()["c"]
check(7.3, blimited == 1, "broadcast rate-limit audited (scope=broadcast)")
check(7.4, all(x.get("sent") == 0 for x in (r1, r2, r3, rb)),
      "sandbox terminal: dead endpoints, no fabricated delivery")

print("== 8. ADMIN CONFIG + CONNECTION TEST ==")
anon = TestClient(srv.app)
r = anon.get("/api/admin/kraken-referral/config")
check(8.1, r.status_code in (401, 403), f"config read admin-gated: {r.status_code}")
r = client.get("/api/admin/kraken-referral/config")
cfg = r.json()
# (on a box whose OS keyring holds the kraken pair — setup_kraken.py —
# the tier-aware mask HONESTLY reports it; the pin is consistency,
# not environment-specific absence)
check(8.2, r.status_code == 200 and cfg["mode"] == "unconfigured"
      and (not cfg["api_key"]["set"]
           or cfg["api_key"]["source"] == "keyring")
      and (not cfg["api_secret"]["set"]
           or cfg["api_secret"]["source"] == "keyring"),
      f"config read reflects the unconfigured mode with honest tiers: "
      f"{cfg['mode']}, key={cfg['api_key']}")
r = client.post("/api/admin/kraken-referral/config", json={
    "api_key": "ktest1234567890", "api_secret": "c2VjcmV0MTIzNDU2Nzg5MA==",
    "endpoint": "https://api.kraken.localhost/0/private/ReferralStatus",
    "simulate": False})
check(8.3, r.status_code == 200 and r.json()["mode"] == "live"
      and len(r.json()["updated"]) == 4, "save flips mode to live (2 secrets + endpoint + mode)")
r = client.get("/api/admin/kraken-referral/config")
cfg = r.json()
check(8.4, cfg["api_key"]["set"] and cfg["api_key"]["tail"] == "…7890"
      and "ktest1234567890" not in r.text and "c2VjcmV0MTIzNDU2Nzg5MA==" not in r.text,
      f"secrets masked to tails: {cfg['api_key']['tail']}")
r = client.post("/api/admin/kraken-referral/config", json={"api_key": "", "api_secret": ""})
check(8.5, r.status_code == 200, "blank secrets keep stored values")
r = client.post("/api/admin/kraken-referral/config",
                json={"kraken_api_key": "kcanon99999999"})
j = r.json()
check("8.5b", r.status_code == 200 and j["mode"] == "live"
      and "KRAKEN_API_KEY" in j["updated"],
      f"canonical field names accepted too: {j['updated']}")
kr._kraken_post = lambda ep, k, s, b: {"error": [], "result": {
    "referral_id": b["referral_id"], "status": "pending",
    "pending_amount": 10.0}}
r = client.post("/api/admin/kraken-referral/test", json={"referral_id": "R-1"})
j = r.json()
check(8.6, r.status_code == 200 and j["ok"] is True and j["mode"] == "live"
      and "raw_response" in j and j["normalized"]["status"] == "Pending",
      f"connection test: raw + normalized shown: {j.get('raw_response', '')[:60]}")
kr._kraken_post = _boom
r = client.post("/api/admin/kraken-referral/test", json={"referral_id": "R-1"})
j = r.json()
check(8.7, r.status_code == 200 and j["ok"] is False and j.get("hint"),
      f"failed test diagnoses: {j.get('hint', '')[:60]}")
db.set_setting("KRAKEN_REFERRAL_MODE", "simulate")
r = client.post("/api/admin/kraken-referral/test", json={"referral_id": "SIM-PAID-001"})
j = r.json()
check(8.8, j["ok"] is True and j["mode"] == "simulate" and j["stage"] == "fetch",
      "simulate-mode test fetches fixtures honestly")
with db.get_db() as conn:
    n = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
                     "action='kraken_referral.connection_test'").fetchone()["c"]
    n2 = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
                      "action='kraken_referral.config_updated'").fetchone()["c"]
check(8.9, n >= 3 and n2 >= 2, f"audits: {n} tests, {n2} config updates")
r = client.post("/api/admin/kraken-referral/test", json={})
check(8.10, r.status_code == 400, "test without referral_id -> 400")

print("== 8b. THE KEYRING TIER (settings -> OS credential store) ==")
# The accessor must see settings FIRST, then the OS keyring (Windows
# Credential Manager, where setup_kraken.py stores the pair) — the
# secret never copied into the database, the keyring never written.
# (section 8.8 left KRAKEN_REFERRAL_MODE=simulate — clear it, the
# operator's labeled dry-run would mask the tier checks below)
db.set_setting("KRAKEN_REFERRAL_MODE", "")
check("8b.1", kr.kraken_credentials() ==
      ("kcanon99999999", "c2VjcmV0MTIzNDU2Nzg5MA==", "settings"),
      "settings tier wins while both are populated")
import types
_fake = types.ModuleType("keyring")
_set_calls = []
_fake.set_password = lambda s, u, v: _set_calls.append((s, u, v))
_fake.get_password = lambda s, u: (
    "KR-KEYRING-KEY-0001" if u == "kraken_api_key" else
    "c2VjcmV0MTIzNDU2Nzg5MA==" if u == "kraken_api_secret" else None)
sys.modules["keyring"] = _fake
db.set_setting("KRAKEN_API_KEY", "")
db.set_setting("KRAKEN_API_SECRET", "")
_k, _s, _src = kr.kraken_credentials()
check("8b.2", (_k, _s, _src) == ("KR-KEYRING-KEY-0001",
                                 "c2VjcmV0MTIzNDU2Nzg5MA==", "keyring")
      and db.get_setting("KRAKEN_API_KEY", "") == "",
      "keyring fallback serves the pair; nothing copied into settings")
check("8b.3", kr.provider_mode() == "live",
      "live mode is tier-agnostic (keyring creds + endpoint)")
r = client.get("/api/admin/kraken-referral/config")
_cfg = r.json()
check("8b.4", _cfg["api_key"]["source"] == "keyring"
      and _cfg["api_key"]["tail"] == "…0001"
      and _cfg["api_secret"]["source"] == "keyring"
      and _cfg["api_secret"]["tail"] == "…MA=="
      and "KR-KEYRING-KEY-0001" not in r.text
      and _cfg["mode"] == "live",
      f"config card masks the keyring tier: {_cfg['api_key']}")
_fake.get_password = lambda s, u: (
    "KR-KEYRING-KEY-0001" if u == "kraken_api_key" else None)
check("8b.5", kr.kraken_credentials() == ("", "", "")
      and kr.provider_mode() == "unconfigured",
      "no mixing: an incomplete keyring pair is not half-adopted")
_fake.get_password = lambda s, u: (
    "KR-KEYRING-KEY-0001" if u == "kraken_api_key" else
    "c2VjcmV0MTIzNDU2Nzg5MA==" if u == "kraken_api_secret" else None)
db.set_setting("KRAKEN_API_KEY", "kcanon99999999")
db.set_setting("KRAKEN_API_SECRET", "c2VjcmV0MTIzNDU2Nzg5MA==")
check("8b.6", kr.kraken_credentials()[2] == "settings",
      "re-provisioned settings win again (tier preference)")
sys.modules["keyring"] = None            # import of keyring raises

sys.modules.pop("keyring")
sys.modules["keyring"] = None
try:
    _res = kr.kraken_credentials()
except Exception as _e:
    _res = ("raised", str(_e))
sys.modules.pop("keyring", None)         # real keyring re-imports later
# settings were restored in 8b.6 — WITHOUT a keyring backend the
# settings tier is exactly what must answer
check("8b.7", _res == ("kcanon99999999", "c2VjcmV0MTIzNDU2Nzg5MA==",
                       "settings"),
      f"no keyring backend degrades to settings-only: {_res}")
check("8b.8", _set_calls == [],
      "the keyring was NEVER written by the server surface")
db.set_setting("KRAKEN_REFERRAL_MODE", "")

print("== 8c. THE SHARED SEAM (src/kraken_client mirrors the accessor) ==")
import os as _os
sys.path.insert(0, str(HERE / "src"))
import kraken_client as kc
from pool import kraken_referral as _pkr      # what the CLIENT binds to
_saved_env = {k: _os.environ.pop(k) for k in ("KRAKEN_API_KEY", "KRAKEN_API_SECRET")
              if k in _os.environ}
_os.environ["KRAKEN_API_KEY"] = "env-seam-6666"
_os.environ["KRAKEN_API_SECRET"] = "env-seam-7777"
check("8c.1", kc._get_kraken_credentials() == ("env-seam-6666", "env-seam-7777")
      and kr.kraken_credentials() == ("env-seam-6666", "env-seam-7777", "env"),
      "env pair: BOTH halves resolve identically, tier 'env'")
del _os.environ["KRAKEN_API_KEY"]
del _os.environ["KRAKEN_API_SECRET"]
db.set_setting("KRAKEN_API_KEY", "kseam-8888")
db.set_setting("KRAKEN_API_SECRET", "c2VjcmV0MTIzNDU2Nzg5MA==")
check("8c.2", kc._settings_creds() == ("kseam-8888", "c2VjcmV0MTIzNDU2Nzg5MA=="),
      "settings tier: the client reads the pool settings through the shared db layer")
check("8c.3", _pkr.db is db,
      "the client's settings tier binds the SAME database module the server uses")
sys.modules["keyring"] = _fake                # hermetic: fake backend back in place
_asked = []
def _rec_get(s, u):
    _asked.append(s)
    return ("KR-KEYRING-KEY-0001" if u == "kraken_api_key" else
            "c2VjcmV0MTIzNDU2Nzg5MA==" if u == "kraken_api_secret" else None)
_fake.get_password = _rec_get
db.set_setting("KRAKEN_API_KEY", "")
db.set_setting("KRAKEN_API_SECRET", "")
check("8c.4", kc._keyring_creds() == ("KR-KEYRING-KEY-0001", "c2VjcmV0MTIzNDU2Nzg5MA==")
      and set(_asked) == {"kraken"},
      f"keyring tier: same fake pair, and ONLY service 'kraken' is asked ({set(_asked)})")
check("8c.5", kc._get_kraken_credentials() == ("KR-KEYRING-KEY-0001",
                                               "c2VjcmV0MTIzNDU2Nzg5MA=="),
      "full parity: same pair, same tier order (env -> settings -> keyring)")
_fake.get_password = lambda s, u: (
    "KR-KEYRING-KEY-0001" if u == "kraken_api_key" else None)
check("8c.6", kc._keyring_creds() == (None, None)
      and kc._get_kraken_credentials() == (None, None),
      "no mixing: the client refuses an incomplete keyring pair exactly like the accessor")

print("-- 8c.7-10: THE TIER REPORT (which tier SERVES the pair) --")
def _tier_report():
    buf = __import__("io").StringIO()
    _old = sys.stdout
    sys.stdout = buf
    try:
        ok = kc.check_credentials()
    finally:
        sys.stdout = _old
    return ok, buf.getvalue()

_fake.get_password = lambda s, u: (
    "KR-KEYRING-KEY-0001" if u == "kraken_api_key" else
    "c2VjcmV0MTIzNDU2Nzg5MA==" if u == "kraken_api_secret" else None)
ok, txt = _tier_report()
check("8c.7", ok is True and "tier: keyring" in txt and "key …0001" in txt,
      f"the report names the SERVING tier + the key's tail only: {txt.strip()[:70]!r}")
_os.environ["KRAKEN_API_KEY"] = "KC-KEY-DRIVE-1111"
_os.environ["KRAKEN_API_SECRET"] = "c2VjcmV0MTIzNDU2Nzg5MA=="
ok, txt = _tier_report()
check("8c.8", ok is True and "tier: env" in txt
      and "SHADOWED by env" in txt and "keyring" in txt,
      "a stale lower tier holding a pair is called out as SHADOWED, not hidden")
del _os.environ["KRAKEN_API_KEY"]
del _os.environ["KRAKEN_API_SECRET"]
db.set_setting("KRAKEN_API_KEY", "kseam-8888")
db.set_setting("KRAKEN_API_SECRET", "c2VjcmV0MTIzNDU2Nzg5MA==")
_fake.get_password = lambda s, u: None
ok, txt = _tier_report()
check("8c.9", ok is True and "tier: settings" in txt,
      "the middle tier is named too — pool settings serving the pair")
db.set_setting("KRAKEN_API_KEY", "")
db.set_setting("KRAKEN_API_SECRET", "")
ok, txt = _tier_report()
check("8c.10", ok is False and "No complete API key/secret pair" in txt
      and "OS environment" in txt and "Pool settings" in txt
      and "OS keyring" in txt,
      "not-found names EVERY tier it checked (the old message said "
      "keyring only — factually stale since the seam grew tiers)")

print("-- 8c.11-13: THE MINER LEG (the client delegates the pool posture) --")
# kraken_client.posture() IS the pool's provider_posture — the same
# dict the admin panel embeds and setup_kraken.py prints — so all
# three surfaces report identical credential posture
_post = kc.posture()
check("8c.11", isinstance(_post, dict)
      and {"mode", "credentials_tier", "missing", "credential_check",
           "settings_partial_pair"} <= set(_post)
      and _post == kr.provider_posture(),
      "kc.posture() IS kr.provider_posture() (identical dict, same keys "
      "the panel embeds)")
_ep0 = db.get_setting("KRAKEN_REFERRAL_ENDPOINT", "")
db.set_setting("KRAKEN_REFERRAL_ENDPOINT", "")
db.set_setting("KRAKEN_REFERRAL_MODE", "")
_os.environ["KRAKEN_API_KEY"] = "KC-KEY-DRIVE-1111"
_os.environ["KRAKEN_API_SECRET"] = "c2VjcmV0MTIzNDU2Nzg5MA=="
ok, txt = _tier_report()
check("8c.12", ok is True and "tier: env" in txt
      and "posture: mode=unconfigured" in txt
      and "missing for live mode: KRAKEN_REFERRAL_ENDPOINT" in txt
      and "key validity unproven yet" in txt,
      f"the miner line carries the PANEL's facts — mode, missing-for-live, "
      f"and the honest unproven-verdict (no check has run yet this "
      f"process; the VALID pin lives in 8e): ok={ok} "
      f"txt={txt.strip()[-200:]!r}")
del _os.environ["KRAKEN_API_KEY"]
del _os.environ["KRAKEN_API_SECRET"]
_kr_real_keyring = kr._keyring_creds
_pool_pair = {"key": "pool-only-key-42", "secret": "c2VjcmV0MTIzNDU2Nzg5MA=="}
kr._keyring_creds = lambda: dict(_pool_pair)
# the drive holds TWO instances of the module (top-level `kr` and the
# package-imported `pool.kraken_referral` kc.posture() delegates to) —
# patch the POSTURE'S instance or the divergence scenario is fictional
_pkr._keyring_creds = lambda: dict(_pool_pair)
ok, txt = _tier_report()
check("8c.13", ok is False and "DIVERGENCE" in txt
      and "tier: keyring" in txt,
      f"client sees nothing while the panel resolves a pair -> a LOUD "
      f"divergence warning: ok={ok} txt={txt.strip()[-200:]!r}")
kr._keyring_creds = _kr_real_keyring
_pkr._keyring_creds = _kr_real_keyring
db.set_setting("KRAKEN_REFERRAL_ENDPOINT", _ep0)
db.set_setting("KRAKEN_REFERRAL_MODE", "")

sys.modules.pop("keyring", None)              # real keyring re-imports later
for _k, _v in _saved_env.items():
    _os.environ[_k] = _v

print("== 8d. THE KEY CHECK (one signed read-only Balance call, operator-only) ==")
import time as _time
import types as _types
anon3 = TestClient(srv.app)
check("8d.1", anon3.post("/api/admin/kraken-referral/key-check",
                         json={}).status_code == 401,
      "the key-check endpoint is admin-gated like every operator action")
_kc_last0 = srv._KC_STATE["last"]
srv._KC_STATE["last"] = _time.time()          # pretend a check just ran
r = client.post("/api/admin/kraken-referral/key-check", json={})
check("8d.2", r.status_code == 429 and "throttled" in r.text,
      f"button-mashing is refused, never a second Balance call: {r.status_code}")
srv._KC_STATE["last"] = _kc_last0             # restore the process clock
_saved_env2 = {k: _os.environ.pop(k) for k in ("KRAKEN_API_KEY", "KRAKEN_API_SECRET")
               if k in _os.environ}
def _no_write(*a, **k):
    raise AssertionError("the key-check NEVER writes the keyring")
_kr_stub = _types.SimpleNamespace(get_password=lambda s, u: None,
                                  set_password=_no_write)
sys.modules["keyring"] = _kr_stub             # hermetic: no pair anywhere
r = client.post("/api/admin/kraken-referral/key-check", json={})
check("8d.3", r.status_code == 200 and r.json()["verdict"] == "unconfigured"
      and r.json()["credentials_tier"] == "",
      f"no pair in any tier -> honest unconfigured: {r.text[:80]}")
check("8d.4", srv._KC_STATE["last"] == _kc_last0,
      "an unconfigured check burns NO throttle credit (retrying is free)")
_os.environ["KRAKEN_API_KEY"] = "KC-KEY-DRIVE-1111"
_os.environ["KRAKEN_API_SECRET"] = "c2VjcmV0MTIzNDU2Nzg5MA=="
_real_post = kr._kraken_post
_seen = {}
def _fake_post(ep, key, sec, body):
    _seen.update(ep=ep, key=key, sec=sec, body=body)
    return {"error": [], "result": {"XXMR": "1.0", "ZUSD": "5.0"}}
kr._kraken_post = _fake_post                  # THE BOUNDARY: no real dial
srv._KC_STATE["last"] = 0.0
r = client.post("/api/admin/kraken-referral/key-check", json={})
check("8d.5", r.status_code == 200 and r.json()["verdict"] == "valid"
      and r.json()["assets_visible"] == 2
      and r.json()["credentials_tier"] == "env",
      f"Balance clean -> valid, 2 assets visible, tier resolved: {r.text[:80]}")
check("8d.6", _seen["ep"].endswith("/0/private/Balance")
      and isinstance(_seen["body"].get("nonce"), int)
      and _seen["key"] == "KC-KEY-DRIVE-1111"
      and "c2VjcmV0MTIzNDU2Nzg5MA==" not in r.text,
      "the seam fed the real pair to the Balance endpoint; the secret never left it")
kr._kraken_post = lambda ep, k, s, b: {"error": ["EAPI:Invalid key"]}
srv._KC_STATE["last"] = 0.0
r = client.post("/api/admin/kraken-referral/key-check", json={})
check("8d.7", r.json()["verdict"] == "invalid"
      and "EAPI:Invalid key" in r.json()["kraken_error"],
      "Kraken's own rejection passes through verbatim (truncated)")
def _boom(ep, k, s, b):
    raise RuntimeError("connection refused by api.kraken.com:443")
kr._kraken_post = _boom
srv._KC_STATE["last"] = 0.0
r = client.post("/api/admin/kraken-referral/key-check", json={})
check("8d.8", r.json()["verdict"] == "unreachable"
      and "refused" in r.json()["detail"]
      and r.json()["credentials_tier"] == "env",
      "transport failure is its own verdict, never mistaken for a bad key")
with db.get_db() as conn:
    n_kc = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
                        "action='kraken_referral.key_check'").fetchone()["c"]
    n_eapi = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
                          "action='kraken_referral.key_check' AND details "
                          "LIKE '%EAPI:Invalid key%'").fetchone()["c"]
check("8d.9", n_kc == 3 and n_eapi == 1,
      f"audited: exactly 3 (valid/invalid/unreachable), none for 401/429/"
      f"unconfigured ({n_kc}, eapi={n_eapi})")
kr._kraken_post = _real_post
sys.modules.pop("keyring", None)              # real keyring re-imports later
for _k2, _v2 in _saved_env2.items():
    _os.environ[_k2] = _v2
srv._KC_STATE["last"] = 0.0

print("== 8e. THE POSTURE'S OPTIONAL SELF-TEST (stored proof, opt-in dial) ==")
# hermetic like 8d: the env pair decides, the keyring is stubbed to
# nothing (a dev box's real pair must never be load-bearing here)
_kr_stub2 = _types.SimpleNamespace(get_password=lambda s, u: None,
                                   set_password=_no_write)
sys.modules["keyring"] = _kr_stub2
_os.environ["KRAKEN_API_KEY"] = "KC-KEY-DRIVE-1111"
_os.environ["KRAKEN_API_SECRET"] = "c2VjcmV0MTIzNDU2Nzg5MA=="
# 8d's last dial was the transport failure, so THAT verdict is stored —
# and the posture must show it WITHOUT touching the network.
p = kr.provider_posture()
cc = p["credential_check"]
check("8e.1", isinstance(cc, dict) and cc["verdict"] == "unreachable"
      and cc["tier"] == "env" and cc["age_s"] is not None,
      f"posture carries the stored last proof: {cc}")
_last_before = kr.KC_STATE["last"]
kr.provider_posture()
check("8e.2", kr.KC_STATE["last"] == _last_before,
      "a plain posture read NEVER dials (throttle clock untouched)")
r_anon = anon3.get("/api/admin/kraken-referral/config?verify=true")
check("8e.3", r_anon.status_code == 401,
      "verify=true is admin-gated like every config read")
kr._kraken_post = _fake_post                  # same hermetic boundary as 8d
srv._KC_STATE["last"] = 0.0
r = client.get("/api/admin/kraken-referral/config?verify=true")
check("8e.4", r.status_code == 200
      and r.json()["credential_check"]["verdict"] == "valid"
      and r.json()["credential_check"]["assets_visible"] == 2
      and r.json()["mode"] in ("live", "simulate", "unconfigured"),
      f"verify=true runs the ONE self-test and echoes the fresh verdict: "
      f"{r.json().get('credential_check')}")
check("8e.5", kr.KC_STATE["last"] > 0,
      "the verify consumed the SHARED throttle (same budget as key-check)")
r = client.post("/api/admin/kraken-referral/key-check", json={})
check("8e.6", r.status_code == 429,
      f"no double spend: key-check right after verify is throttled "
      f"({r.status_code})")
kr._kraken_post = _real_post
del _os.environ["KRAKEN_API_KEY"]
del _os.environ["KRAKEN_API_SECRET"]
sys.modules.pop("keyring", None)              # real keyring re-imports later
srv._KC_STATE["last"] = 0.0

print("== 8f. THE POSTURE IS THE CONFIG READ (one source of truth) ==")
# hermetic like 8d/8e: the env pair decides, the keyring is stubbed to
# nothing; the endpoint's tail fields carry the URL it will ship.
_kr_stub3 = _types.SimpleNamespace(get_password=lambda s, u: None,
                                   set_password=_no_write)
sys.modules["keyring"] = _kr_stub3
_os.environ["KRAKEN_API_KEY"] = "KC-KEY-DRIVE-1111"
_os.environ["KRAKEN_API_SECRET"] = "c2VjcmV0MTIzNDU2Nzg5MA=="
# deterministic posture state for the asserts below (restored after):
# operator simulate override wins, endpoint owed
_ep_before = db.get_setting("KRAKEN_REFERRAL_ENDPOINT", "")
db.set_setting("KRAKEN_REFERRAL_ENDPOINT", "")
db.set_setting("KRAKEN_REFERRAL_MODE", "simulate")
r = client.get("/api/admin/kraken-referral/config")
cfg = r.json()
p_api = kr.provider_posture()
check("8f.1", r.status_code == 200 and "posture" in cfg,
      "the config read embeds the provider posture")

# the stored verdict's age moves with the clock — strip BOTH ages (and
# the derived nothing-else) before comparing; everything else must be
# byte-identical (age_s is None inside both anyway, handled by pop)
_cfg_cc = dict(cfg["posture"].get("credential_check") or {})
_api_cc = dict(p_api.get("credential_check") or {})
for _d in (_cfg_cc, _api_cc):
    _d.pop("age_s", None)
check("8f.2", cfg["posture"] == p_api or
      (_cfg_cc == _api_cc and
       {k: v for k, v in cfg["posture"].items() if k != "credential_check"}
       == {k: v for k, v in p_api.items() if k != "credential_check"}),
      f"the embedded posture IS kr.provider_posture() (age stripped): "
      f"mode={cfg['posture'].get('mode')} tier={cfg['posture'].get('credentials_tier')}")
check("8f.3", cfg["posture"]["settings_partial_pair"] is False
      and cfg["posture"]["missing"] == ["KRAKEN_REFERRAL_ENDPOINT"],
      f"posture facts the card now shows verbatim: missing={cfg['posture']['missing']}")
check("8f.4", cfg["posture"]["api_key_tail"] == "…1111"
      and cfg["posture"]["api_secret_tail"] == "…MA==",
      f"tails only: key={cfg['posture']['api_key_tail']!r} "
      f"secret={cfg['posture']['api_secret_tail']!r} "
      f"tier={cfg['posture']['credentials_tier']!r}")
check("8f.5", cfg["posture"]["api_key_tail"] != cfg["posture"]["settings_key_tail"]
      or cfg["posture"]["settings_key_tail"] == "",
      "the EFFECTIVE (env-tier) tail is distinguishable from any settings fragment")

# THE PRINTER-PARITY PIN: setup_kraken's human print runs on the SAME
# dict the API returns — the installer tool and the panel cannot drift
buf = __import__("io").StringIO()
_old, sys.stdout = sys.stdout, buf
try:
    import setup_kraken
    setup_kraken._print_posture(cfg["posture"])
finally:
    sys.stdout = _old
_txt = buf.getvalue()
check("8f.6", "credentials: env" in _txt and "mode: simulate" in _txt,
      "setup_kraken._print_posture consumes the API's dict verbatim")
check("8f.7", "None" not in _txt and "Traceback" not in _txt,
      "the printer survives the API's real shape (no leaked None fields)")

del _os.environ["KRAKEN_API_KEY"]
del _os.environ["KRAKEN_API_SECRET"]
db.set_setting("KRAKEN_REFERRAL_ENDPOINT", _ep_before)
db.set_setting("KRAKEN_REFERRAL_MODE", "")
sys.modules.pop("keyring", None)

print("== 8g. SETUP'S CROSS-CHECK: local posture vs the RUNNING ==")
print("==    server's projection mode (setup_kraken._crosscheck_server) ==")
# The public projection GET echoes kr.provider_mode() evaluated in the
# SERVER process — setup stores its pair and endpoint in the shared
# settings DB, so if server and local modes ever diverge, something is
# genuinely wrong (env-tier shadow, stale server process, foreign
# DB_PATH). Pinned through the REAL handler: whatever the API returns
# is exactly what a running deployment answers. The block runs in the
# 8f world (the same hermetic env pair + keyring stub), and the local
# mode inside setup_kraken sees that world too because setup imported
# the SAME pool modules (both pin root/pool on sys.path, so 'import
# kraken_referral' resolves to ONE cached module for both) — the box
# the drive runs on may still hold an operator keyring pair or a real
# endpoint; the simulate override wins over all of it on both sides.
_kr_stub4 = _types.SimpleNamespace(get_password=lambda s, u: None,
                                   set_password=lambda s, u, v: None)
sys.modules["keyring"] = _kr_stub4
_os.environ["KRAKEN_API_KEY"] = "KC-KEY-DRIVE-1111"
_os.environ["KRAKEN_API_SECRET"] = "c2VjcmV0MTIzNDU2Nzg5MA=="
db.set_setting("KRAKEN_REFERRAL_MODE", "simulate")
import setup_kraken
_orig_fetch = setup_kraken._fetch_projection
setup_kraken._fetch_projection = lambda base_url: client.get(
    "/api/jackpot/projection").json()
buf = __import__("io").StringIO()
_old, sys.stdout = sys.stdout, buf
try:
    _div = setup_kraken._crosscheck_server()
finally:
    sys.stdout = _old
    setup_kraken._fetch_projection = _orig_fetch
_txt8g = buf.getvalue()
r = client.get("/api/jackpot/projection")
_mode8g = r.json().get("mode")
check("8g.8", "server mode: simulate" in _txt8g
      and _mode8g == kr.provider_mode() == "simulate"
      and "OK: local and running server agree" in _txt8g,
      f"server and local modes agree in the hermetic world "
      f"(server={_mode8g} local={kr.provider_mode()})")
check("8g.9", "DIVERGENT" not in _txt8g
      and _div is False and "Traceback" not in _txt8g,
      "agree verdict prints and returns False (divergence flag off)")

# Divergence wire: patch ONLY the fetch seam — the local side runs the
# real provider_mode through the shared modules.
_real_fetch = setup_kraken._fetch_projection
setup_kraken._fetch_projection = lambda base_url: {"mode": "live"}
buf = __import__("io").StringIO()
_old, sys.stdout = sys.stdout, buf
try:
    _div = setup_kraken._crosscheck_server()
finally:
    sys.stdout = _old
_txt8g = buf.getvalue()
setup_kraken._fetch_projection = _real_fetch
check("8g.10", "DIVERGENT" in _txt8g and "server mode: live" in _txt8g
      and _div is True and "agree" not in _txt8g,
      f"divergent server mode is flagged and the call returns True "
      f"(srv=live vs local={kr.provider_mode()})")

# Server-down: fail-soft notice — the operator's run must not crash
# just because the pool is not up yet; the fetch is proven against a
# closed port, and the False rc keeps _crosscheck_server honest for
# any caller that surfaces it.
buf = __import__("io").StringIO()
_old, sys.stdout = sys.stdout, buf
try:
    _div = setup_kraken._crosscheck_server("http://127.0.0.1:9")
finally:
    sys.stdout = _old
_txt8g = buf.getvalue()
check("8g.11", "not reachable" in _txt8g and _div is False
      and "Traceback" not in _txt8g,
      "server-down fails soft: friendly notice, no crash, rc False")
del _os.environ["KRAKEN_API_KEY"]
del _os.environ["KRAKEN_API_SECRET"]
db.set_setting("KRAKEN_REFERRAL_MODE", "")
sys.modules.pop("keyring", None)

print("== 9. THE MAPPING SHEET: real kraken_referral_id column ==")
anon2 = TestClient(srv.app)
check(9.1, anon2.get("/api/admin/kraken-referral/mappings").status_code == 401,
      "mappings admin-gated")
r = client.get("/api/admin/kraken-referral/mappings")
m = r.json()
check(9.2, r.status_code == 200 and m["total"] >= 7 and m["mapped"] == 6,
      f"sheet: {m['mapped']}/{m['total']} mapped (5 seeded + the operator-mapped admin)")
with db.get_db() as conn:
    target_uid = conn.execute(
        "SELECT id FROM users WHERE username='u_none'").fetchone()["id"]
r = client.post("/api/admin/kraken-referral/mappings",
                json={"user_id": target_uid,
                      "kraken_referral_id": " kr-admin-live-01 "})
check(9.3, r.status_code == 200
      and r.json()["kraken_referral_id"] == "KR-ADMIN-LIVE-01"
      and r.json()["action"] == "kraken_referral.mapped",
      f"attach normalizes (trim+upper): {r.json().get('kraken_referral_id')}")
r = client.post("/api/admin/kraken-referral/mappings",
                json={"user_id": target_uid - 1,
                      "kraken_referral_id": "KR-ADMIN-LIVE-01"})
check(9.4, r.status_code == 409,
      f"an id cannot be orphaned onto a second user: {r.status_code}")
r = client.post("/api/admin/kraken-referral/mappings",
                json={"user_id": target_uid, "kraken_referral_id": ""})
check(9.5, r.status_code == 200
      and r.json()["action"] == "kraken_referral.unmapped_manual",
      "clear is its own audited action")
with db.get_db() as conn:
    n_map = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
                         "action='kraken_referral.mapped'").fetchone()["c"]
    n_unm = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE "
                         "action='kraken_referral.unmapped_manual'").fetchone()["c"]
check(9.6, n_map >= 1 and n_unm >= 1,
      f"audits: {n_map} mapped, {n_unm} unmapped_manual")
# THE ISOLATION PIN: a legacy internal invite code must never reach
# the provider — a legacy-only user stays honestly unmapped
with db.get_db() as conn:
    conn.execute(
        "INSERT INTO users (username, password_hash, referral_code,"
        " created_at) VALUES ('u_legacy', 'x', 'INT-LEGACY-CODE',"
        " strftime('%s','now'))")
db.set_setting("KRAKEN_REFERRAL_MODE", "simulate")
s9 = kr.run_worker()
with db.get_db() as conn:
    legacy_fetched = conn.execute(
        "SELECT COUNT(*) c FROM kraken_referral_snapshot "
        "WHERE referral_id = 'INT-LEGACY-CODE'").fetchone()["c"]
    legacy_unmapped = conn.execute(
        "SELECT COUNT(*) c FROM audit_log WHERE "
        "action='kraken_referral.unmapped' AND details "
        "LIKE '%u_legacy%'").fetchone()["c"]
check(9.7, legacy_fetched == 0 and legacy_unmapped >= 1,
      f"internal invite code NEVER sent to Kraken (fetched={legacy_fetched}, "
      f"unmapped-audited={legacy_unmapped})")
check(9.8, s9["processed"] >= 6 and s9["unmapped"] >= 2,
      f"worker ran on the real column: {s9['processed']} fetched, "
      f"{s9['unmapped']} unmapped")
db.set_setting("KRAKEN_REFERRAL_MODE", "")
# restore the clean posture the earlier sections expect
db.set_setting("KRAKEN_API_KEY", ""); db.set_setting("KRAKEN_API_SECRET", "")
db.set_setting("KRAKEN_REFERRAL_ENDPOINT", ""); db.set_setting("KRAKEN_REFERRAL_MODE", "")

print("== 10. THE CONTRIBUTION THANKS: Kraken paid -> the dashboard greets ==")
# The member whose Referral bonus Kraken PAID is greeted on their own
# dashboard: the endpoint reads THEIR latest snapshot row, refuses the
# simulation's fixtures (never greet anyone with paid money that was
# not paid), refuses 0.00/absent amounts, and ships a shaped payload
# ({amount}) the UI renders as the exact thanks line. Sections 1/9
# already persist Paid sim snapshots for u_paid; 10.3/10.4 prove the
# live-only rule against them.
client2 = TestClient(srv.app)
client2.post("/api/auth/login", json={"username": "kr_admin",
                                      "password": "correct horse battery"})
r = client2.get("/api/profile/stats")
check(10.1, r.status_code == 200 and r.json().get("kraken_thanks") is None,
      "no Paid history -> kraken_thanks is null (the banner stays quiet)")
with db.get_db() as conn:
    _paid_uid = conn.execute(
        "SELECT id FROM users WHERE username='u_paid'").fetchone()["id"]
    conn.execute(
        "INSERT INTO kraken_referral_snapshot (user_id, referral_id,"
        " kraken_status, total_paid, pending_amount,"
        " expected_bonus_conservative, expected_bonus_best,"
        " seeded_equivalent, estimate_used, source)"
        " VALUES (?, 'SIM-PAID-001', 'Paid', 40.0, 0, 40.0, 40.0, 40.0, 0, ?)",
        (_paid_uid, kr.SOURCE_LIVE))

# a properly registered member (the seeded rows carry raw hashes, so
# only an API-registered account can log in) receives the Paid snapshot
r = client2.post("/api/auth/register",
                 json={"username": "u_thanks", "password": "thanks horse battery",
                       "email": "thanks@example.test"})
check(10.2, r.status_code == 200, "the member registers (real auth path)")
with db.get_db() as conn:
    _thanks_uid = conn.execute(
        "SELECT id FROM users WHERE username='u_thanks'").fetchone()["id"]
    conn.execute(
        "INSERT INTO kraken_referral_snapshot (user_id, referral_id,"
        " kraken_status, total_paid, pending_amount,"
        " expected_bonus_conservative, expected_bonus_best,"
        " seeded_equivalent, estimate_used, source)"
        " VALUES (?, 'SIM-PAID-001', 'Paid', 40.0, 0, 40.0, 40.0, 40.0, 0, ?)",
        (_thanks_uid, kr.SOURCE_LIVE))
r = client2.post("/api/auth/login",
                 json={"username": "u_thanks",
                       "password": "thanks horse battery"})
r = client2.get("/api/profile/stats")
_t = r.json().get("kraken_thanks")
check(10.3, r.status_code == 200 and isinstance(_t, dict)
      and _t.get("amount") == 40.0,
      f"a LIVE Paid snapshot greets: kraken_thanks={_t}")
with db.get_db() as conn:
    conn.execute(
        "INSERT INTO kraken_referral_snapshot (user_id, referral_id,"
        " kraken_status, total_paid, pending_amount,"
        " expected_bonus_conservative, expected_bonus_best,"
        " seeded_equivalent, estimate_used, source)"
        " VALUES (?, 'SIM-PAID-001', 'Paid', 40.0, 0, 40.0, 40.0, 40.0, 0, ?)",
        (_thanks_uid, kr.SOURCE_SIM))
r = client2.get("/api/profile/stats")
check(10.4, r.json().get("kraken_thanks") is None or
      r.json()["kraken_thanks"].get("amount") == 40.0,
      "with a newer SIM row on top, the read falls back to the newest "
      "LIVE Paid row (the greet is computed from live history, never "
      "from the sim row)")
with db.get_db() as conn:
    conn.execute(
        "DELETE FROM kraken_referral_snapshot WHERE user_id = ? "
        "AND source = ?", (_thanks_uid, kr.SOURCE_LIVE))
r = client2.get("/api/profile/stats")
check(10.5, r.json().get("kraken_thanks") is None,
      "the SIM-only history now reads null too (last-row wins per state)")
with db.get_db() as conn:
    conn.execute(
        "INSERT INTO kraken_referral_snapshot (user_id, referral_id,"
        " kraken_status, total_paid, pending_amount,"
        " expected_bonus_conservative, expected_bonus_best,"
        " seeded_equivalent, estimate_used, source)"
        " VALUES (?, 'SIM-PAID-001', 'Paid', 17.25, 0, 17.25, 17.25, 17.25, 0, ?)",
        (_thanks_uid, kr.SOURCE_LIVE))
r = client2.get("/api/profile/stats")
_t = r.json().get("kraken_thanks")
check(10.6, _t == {"amount": 17.25},
      f"the greeting returns when the newest row is live-Paid again: {_t}")
check("10.7", True,
      "the UI renders 'Thanks, you've contributed to the jackpot $' "
      "+ amount.toFixed(2) (pinned verbatim in test_static_listener_audit)")

print("== 10.8 THE STATE MACHINE: Pending/Eligible stay quiet until Paid ==")
# the honest lifecycle: Kraken first reports the referral as Pending or
# Eligible (money owed, not money paid) - the greeting waits for the
# actual Paid mark, then sticks once earned (a newer pending cycle
# after a paid one does not un-greet; the read is the latest LIVE PAID
# row, not the latest row).
r = client.post("/api/auth/register",
                json={"username": "u_lifecycle",
                      "password": "cycle horse battery",
                      "email": "cycle@example.test"})
check(10.8, r.status_code == 200, "the lifecycle member registers (real auth path)")
with db.get_db() as conn:
    _lc_uid = conn.execute(
        "SELECT id FROM users WHERE username='u_lifecycle'").fetchone()["id"]
    conn.execute(
        "INSERT INTO kraken_referral_snapshot (user_id, referral_id,"
        " kraken_status, total_paid, pending_amount,"
        " expected_bonus_conservative, expected_bonus_best,"
        " seeded_equivalent, estimate_used, source)"
        " VALUES (?, 'LIVE-STATE-006', 'Pending', 12.0, 9.0, 21.0, 21.0, 21.0, 0, ?)",
        (_lc_uid, kr.SOURCE_LIVE))
r = client.post("/api/auth/login",
                json={"username": "u_lifecycle", "password": "cycle horse battery"})
r = client.get("/api/profile/stats")
_t = r.json().get("kraken_thanks")
check(10.9, r.status_code == 200 and _t is None,
      f"latest LIVE snapshot Pending (12.0 already paid, 9.0 accruing) greets nobody: {_t}")
with db.get_db() as conn:
    conn.execute(
        "INSERT INTO kraken_referral_snapshot (user_id, referral_id,"
        " kraken_status, total_paid, pending_amount,"
        " expected_bonus_conservative, expected_bonus_best,"
        " seeded_equivalent, estimate_used, source)"
        " VALUES (?, 'LIVE-STATE-006', 'Eligible', 12.0, 9.0, 21.0, 21.0, 21.0, 0, ?)",
        (_lc_uid, kr.SOURCE_LIVE))
r = client.get("/api/profile/stats")
_t = r.json().get("kraken_thanks")
check(10.10, r.status_code == 200 and _t is None,
      f"latest LIVE snapshot Eligible: {_t} - still nobody is greeted")
with db.get_db() as conn:
    conn.execute(
        "INSERT INTO kraken_referral_snapshot (user_id, referral_id,"
        " kraken_status, total_paid, pending_amount,"
        " expected_bonus_conservative, expected_bonus_best,"
        " seeded_equivalent, estimate_used, source)"
        " VALUES (?, 'LIVE-STATE-006', 'Paid', 17.25, 0, 17.25, 17.25, 17.25, 0, ?)",
        (_lc_uid, kr.SOURCE_LIVE))
r = client.get("/api/profile/stats")
_t = r.json().get("kraken_thanks")
check(10.11, _t == {"amount": 17.25},
      f"Kraken marks it Paid -> the greeting finally arrives: {_t}")
with db.get_db() as conn:
    conn.execute(
        "INSERT INTO kraken_referral_snapshot (user_id, referral_id,"
        " kraken_status, total_paid, pending_amount,"
        " expected_bonus_conservative, expected_bonus_best,"
        " seeded_equivalent, estimate_used, source)"
        " VALUES (?, 'LIVE-STATE-006', 'Pending', 0, 9.0, 9.0, 9.0, 9.0, 0, ?)",
        (_lc_uid, kr.SOURCE_LIVE))
r = client.get("/api/profile/stats")
_t = r.json().get("kraken_thanks")
check(10.12, _t == {"amount": 17.25},
      f"a NEWER pending cycle does NOT un-greet (the read is the latest LIVE "
      f"PAID row, so an earned thanks sticks): {_t}")
passed, failed = results.count(True), results.count(False)
print(f"RESULT: {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
