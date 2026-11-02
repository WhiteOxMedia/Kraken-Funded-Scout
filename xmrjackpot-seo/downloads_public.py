"""Serve the KrakenScoutBundle artifact to anonymous visitors.

The bundle sits behind the admin wall today: ``/downloads/KrakenScoutBundle.zip``
returns 401 ``{"detail": "admin session or operator token required"}`` for
anyone without an admin session or operator token. That is why ``/download``
cannot honestly offer it and why ``Product.offers`` carries no ``availability``.

Register it **before** any wildcard handler on ``/downloads/{name}``, and
before the SPA catch-all:

    from downloads_public import register_public_downloads

    register_public_downloads(app, directory=Path(cfg.DOWNLOADS_DIR))

Routing is first-match-wins. A gated ``/downloads/{filename}`` handler that is
registered earlier will happily swallow ``KrakenScoutBundle.zip`` and answer 401
before this module is ever reached, so the two literal paths have to be matched
first — no dependency has to be removed from the wall to make that work. If the
wall is middleware rather than a route/dependency, order does not help: exempt
these two paths there instead (see README).

It serves exactly two filenames out of one directory. The name is never taken
from the request path, so a request cannot walk out of that directory; anything
else under ``/downloads/`` keeps whatever behaviour it has today, including the
401.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse, Response

# name -> media type. Adding a file means adding it here, deliberately.
ARTIFACTS: dict[str, str] = {
    "KrakenScoutBundle.zip": "application/zip",
    "KrakenScoutBundle.zip.sha256": "text/plain; charset=utf-8",
}

# The artifact changes only when a release is cut, so a short public TTL is
# enough to keep downloads off the origin without serving a stale binary for
# long. Bump nothing here: FileResponse sends ETag and Last-Modified too.
CACHE_CONTROL = "public, max-age=300"


def register_public_downloads(
    app: FastAPI | APIRouter, directory: str | Path
) -> None:
    """Add a public GET/HEAD route for each artifact in *directory*.

    Works on an app or a router; register it before anything that matches
    ``/downloads/{name}`` generically, or that wildcard wins the request.
    """
    base = Path(directory)

    def make_endpoint(filename: str, media_type: str):
        def endpoint() -> Response:
            path = base / filename
            if not path.is_file():
                # A missing artifact is a deployment fault, not a gate. Say so
                # with a plain 404 rather than a redirect to the SPA shell.
                raise HTTPException(status_code=404, detail="Not Found")
            return FileResponse(
                path,
                media_type=media_type,
                filename=filename,
                headers={"Cache-Control": CACHE_CONTROL},
            )

        def head() -> Response:
            path = base / filename
            if not path.is_file():
                raise HTTPException(status_code=404, detail="Not Found")
            return Response(
                status_code=200,
                media_type=media_type,
                headers={
                    "Cache-Control": CACHE_CONTROL,
                    "Content-Length": str(path.stat().st_size),
                },
            )

        endpoint.__name__ = f"download_{filename.replace('.', '_')}"
        head.__name__ = f"head_{filename.replace('.', '_')}"
        return endpoint, head

    for filename, media_type in ARTIFACTS.items():
        endpoint, head = make_endpoint(filename, media_type)
        app.add_api_route(
            f"/downloads/{filename}",
            endpoint,
            methods=["GET"],
            include_in_schema=False,
        )
        app.add_api_route(
            f"/downloads/{filename}",
            head,
            methods=["HEAD"],
            include_in_schema=False,
        )
