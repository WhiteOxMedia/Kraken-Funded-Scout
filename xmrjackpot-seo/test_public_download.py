"""Checks for downloads_public.py. Run with: python test_public_download.py

The point of this file is that lifting the admin wall is proven, not asserted:
an anonymous client gets the bytes, the checksum sidecar matches those bytes,
HEAD works for download managers, and every other gated path still answers 401.
"""

from __future__ import annotations

import hashlib
import sys
import tempfile
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

import downloads_public

checks: list[tuple[str, bool, str]] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    checks.append((label, bool(condition), detail))


ZIP_BYTES = b"PK\x03\x04 not a real zip, but it is a real download\n" * 40
ZIP_SHA = hashlib.sha256(ZIP_BYTES).hexdigest()

SHELL = "<!doctype html><html><body><h1>the SPA shell</h1></body></html>"


GATED = {"detail": "admin session or operator token required"}


def build_app(
    directory: Path, *, wildcard: bool = False, wildcard_before: bool = False
) -> FastAPI:
    """Stand-in for the deployed app.

    ``wildcard`` adds a gated ``/downloads/{filename}`` handler — ``before`` or
    after the public routes — so the tests can show which order actually
    publishes the artifact. Routing is first-match-wins, and a wildcard
    registered first swallows the artifact and answers 401.
    """
    app = FastAPI()

    def gated(filename: str) -> JSONResponse:
        return JSONResponse(GATED, status_code=401)

    @app.get("/downloads/admin-only.bin")
    def admin_only() -> JSONResponse:
        return JSONResponse(GATED, status_code=401)

    if wildcard and wildcard_before:
        app.add_api_route("/downloads/{filename}", gated, methods=["GET"])

    downloads_public.register_public_downloads(app, directory)

    if wildcard and not wildcard_before:
        app.add_api_route("/downloads/{filename}", gated, methods=["GET"])

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        raise HTTPException(status_code=404, detail="Not Found")

    return app


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    artifacts = root / "artifacts"
    artifacts.mkdir()
    (artifacts / "KrakenScoutBundle.zip").write_bytes(ZIP_BYTES)
    (artifacts / "KrakenScoutBundle.zip.sha256").write_text(ZIP_SHA + "\n", encoding="utf-8")
    (root / "secret.txt").write_text("outside the artifact directory", encoding="utf-8")

    client = TestClient(build_app(artifacts), base_url="https://xmrjackpot.com")

    # ---------------------------------------------------------------- the zip
    response = client.get("/downloads/KrakenScoutBundle.zip")
    check("anonymous GET of the bundle returns 200", response.status_code == 200, str(response.status_code))
    check("the bundle bytes are the file on disk", response.content == ZIP_BYTES, f"{len(response.content)} bytes")
    check(
        "the bundle is served as application/zip",
        response.headers.get("content-type", "").startswith("application/zip"),
        response.headers.get("content-type", ""),
    )
    check(
        "content-length matches the file",
        response.headers.get("content-length") == str(len(ZIP_BYTES)),
        response.headers.get("content-length", ""),
    )
    check(
        "the bundle is cacheable",
        "public" in response.headers.get("cache-control", ""),
        response.headers.get("cache-control", ""),
    )
    check(
        "the bundle is offered as an attachment",
        "attachment" in response.headers.get("content-disposition", ""),
        response.headers.get("content-disposition", ""),
    )

    # HEAD is what download managers and mirrors ask for first.
    head = client.head("/downloads/KrakenScoutBundle.zip")
    check("HEAD of the bundle returns 200", head.status_code == 200, str(head.status_code))
    check("HEAD returns no body", head.content == b"", str(len(head.content)))
    check(
        "HEAD advertises the file size",
        head.headers.get("content-length") == str(len(ZIP_BYTES)),
        head.headers.get("content-length", ""),
    )
    check(
        "HEAD advertises the media type",
        head.headers.get("content-type", "").startswith("application/zip"),
        head.headers.get("content-type", ""),
    )

    # ------------------------------------------------------------- checksum
    sidecar = client.get("/downloads/KrakenScoutBundle.zip.sha256")
    check("the checksum sidecar returns 200", sidecar.status_code == 200, str(sidecar.status_code))
    check(
        "the sidecar is plain text",
        sidecar.headers.get("content-type", "").startswith("text/plain"),
        sidecar.headers.get("content-type", ""),
    )
    check(
        "the sidecar hashes the bytes that were just served",
        sidecar.text.strip().split()[0] == hashlib.sha256(response.content).hexdigest(),
        sidecar.text.strip()[:80],
    )

    # ------------------------------------------------------- the wall stays
    gated = client.get("/downloads/admin-only.bin")
    check("other downloads stay behind the wall", gated.status_code == 401, str(gated.status_code))
    check(
        "the gated route keeps its own message",
        gated.json().get("detail") == "admin session or operator token required",
        str(gated.json())[:80],
    )

    # ------------------------------------------------------------ not public
    unknown = client.get("/downloads/something-else.zip")
    check("an unknown download is a 404", unknown.status_code == 404, str(unknown.status_code))
    check(
        "an unknown download is not the SPA shell",
        "the SPA shell" not in unknown.text,
        unknown.text[:60],
    )

    traversal = client.get("/downloads/%2E%2E%2Fsecret.txt")
    check(
        "a traversal attempt cannot reach outside the directory",
        traversal.status_code == 404 and "outside the artifact" not in traversal.text,
        f"{traversal.status_code} {traversal.text[:60]}",
    )
    check(
        "the file outside the directory was never served",
        b"outside the artifact" not in traversal.content,
    )

# ------------------------------------------------ the route-order rule
# Registering the public routes before the gated wildcard is what publishes the
# artifact; the wall is not weakened, it simply stops shadowing these two names.
with tempfile.TemporaryDirectory() as tmp:
    ordering_root = Path(tmp)
    (ordering_root / "artifacts").mkdir()
    (ordering_root / "artifacts" / "KrakenScoutBundle.zip").write_bytes(ZIP_BYTES)
    (ordering_root / "artifacts" / "KrakenScoutBundle.zip.sha256").write_text(
        ZIP_SHA + "\n", encoding="utf-8"
    )
    artifacts = ordering_root / "artifacts"

    gated_after = TestClient(
        build_app(artifacts, wildcard=True, wildcard_before=False),
        base_url="https://xmrjackpot.com",
    )
    check(
        "public routes registered before a gated wildcard win",
        gated_after.get("/downloads/KrakenScoutBundle.zip").status_code == 200,
        str(gated_after.get("/downloads/KrakenScoutBundle.zip").status_code),
    )
    check(
        "the gated wildcard still covers every other file",
        gated_after.get("/downloads/anything-else.bin").status_code == 401,
        str(gated_after.get("/downloads/anything-else.bin").status_code),
    )

    gated_before = TestClient(
        build_app(artifacts, wildcard=True, wildcard_before=True),
        base_url="https://xmrjackpot.com",
    )
    check(
        "a gated wildcard registered first shadows the public route",
        gated_before.get("/downloads/KrakenScoutBundle.zip").status_code == 401,
        str(gated_before.get("/downloads/KrakenScoutBundle.zip").status_code),
    )

    # The same registration works on an APIRouter, for apps that gate a whole
    # router with a router-level dependency.
    router_app = FastAPI()
    public_downloads = APIRouter()
    downloads_public.register_public_downloads(public_downloads, artifacts)
    router_app.include_router(public_downloads)
    gated_router = APIRouter(dependencies=[])
    gated_router.add_api_route(
        "/downloads/{filename}",
        lambda filename: JSONResponse(GATED, status_code=401),
        methods=["GET"],
    )
    router_app.include_router(gated_router)
    router_client = TestClient(router_app, base_url="https://xmrjackpot.com")
    check(
        "registering on an APIRouter publishes the artifact too",
        router_client.get("/downloads/KrakenScoutBundle.zip").status_code == 200,
        str(router_client.get("/downloads/KrakenScoutBundle.zip").status_code),
    )
    check(
        "the router-level gate still covers other files",
        router_client.get("/downloads/other.bin").status_code == 401,
        str(router_client.get("/downloads/other.bin").status_code),
    )

# A deployment where the artifact is missing must say 404, not 500.
with tempfile.TemporaryDirectory() as empty:
    empty_client = TestClient(build_app(Path(empty)), base_url="https://xmrjackpot.com")
    missing = empty_client.get("/downloads/KrakenScoutBundle.zip")
    check("a missing artifact is a 404, not a crash", missing.status_code == 404, str(missing.status_code))
    missing_head = empty_client.head("/downloads/KrakenScoutBundle.zip")
    check("a missing artifact is a 404 for HEAD too", missing_head.status_code == 404, str(missing_head.status_code))

check(
    "only the two published artifacts are routed",
    set(downloads_public.ARTIFACTS) == {"KrakenScoutBundle.zip", "KrakenScoutBundle.zip.sha256"},
    str(sorted(downloads_public.ARTIFACTS)),
)

failed = 0
for label, passed, detail in checks:
    print(f"{'PASS' if passed else 'FAIL'}  {label}" + ("" if passed else f"  [{detail}]"))
    failed += 0 if passed else 1

print(f"\n{len(checks) - failed}/{len(checks)} checks passed")
sys.exit(1 if failed else 0)
