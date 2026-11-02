# 404 handling: stop answering 200 for everything

Today every unknown path returns **200** with the 118,686-byte homepage. Google
reads that as an infinite set of duplicate pages, and it can pick a nonsense URL
as canonical. `/privacy`, `/terms`, `/how-to-play`, `/downloads` and `/download`
all behave this way; only `/static/*` produces a real 404.

The rule: a URL gets a 200 only if it is a real page. Everything else gets a
**404 status** with a small HTML body. Never redirect unknown paths to `/` —
that is a soft 404 and is treated as one.

## Route allowlist

| Path | Status | Content |
| --- | --- | --- |
| `/` | 200 | the app shell |
| `/how-to-play` | 200 | real page (see `seo.py`) |
| `/winners` | 200 | real page — currently 302s to `/#leaderboard` |
| `/download` | 200 | real page; gated assets stay under `/downloads/` |
| `/signup` | 302 → `/#signup` | keep as-is |
| `/leaderboard` | 302 → `/#leaderboard` | keep as-is |
| `/robots.txt` | 200 | `text/plain` (see `robots.txt`) |
| `/sitemap.xml` | 200 | `application/xml` (see `sitemap.xml`) |
| `/static/*` | 200 or 404 | real files only |
| `/api/*` | route-specific | JSON, unchanged |
| `/downloads/*` | 401 | auth-gated binary, unchanged |
| anything else | **404** | HTML, `noindex` |

`/privacy` and `/terms` should be either **real pages with their own content**
(best) or **404** until they exist. A shell with a fragment anchor does not
count as a page.

## FastAPI

Register the catch-all **after** every real route, so `/`, `/signup`,
`/leaderboard`, `/robots.txt`, `/sitemap.xml`, `/api/*`, `/static/*` and
`/downloads/*` still win. The `/{path:path}` route only sees what none of them
matched.

```python
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from seo import register  # xmrjackpot-seo/seo.py

app = FastAPI()
SHELL = (Path(__file__).parent / "index.html").read_text(encoding="utf-8")

# Registers / , /how-to-play , /winners and /download, each with its own
# <title>, description and canonical. Must run before the catch-all.
register(app, SHELL)

NOT_FOUND_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="robots" content="noindex">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Page not found — XMR Jackpot</title>
</head>
<body style="font-family:system-ui,sans-serif;text-align:center;padding:12vh 20px">
  <h1>Page not found</h1>
  <p>That URL does not exist. The jackpot lives on the home page.</p>
  <p><a href="/">Go to xmrjackpot.com</a></p>
</body>
</html>
"""


@app.exception_handler(404)
async def not_found(request: Request, exc: HTTPException):
    # JSON and binary routes keep their own error shape.
    if request.url.path.startswith(("/api/", "/static/", "/downloads/")):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    return HTMLResponse(
        NOT_FOUND_HTML,
        status_code=404,
        headers={"X-Robots-Tag": "noindex"},
    )


# Last route in the file: anything not registered above is a real 404.
@app.get("/{path:path}", include_in_schema=False)
async def spa_fallback(path: str, request: Request):
    raise HTTPException(status_code=404)
```

## Flask

```python
from pathlib import Path

from flask import Flask, Response, request

from seo import ROUTES, render  # xmrjackpot-seo/seo.py

app = Flask(__name__)
SHELL = (Path(__file__).parent / "index.html").read_text(encoding="utf-8")

for route in ROUTES:
    app.add_url_rule(
        route.path,
        endpoint=f"page:{route.path}",
        view_func=lambda _route=route: Response(
            render(_route, SHELL), mimetype="text/html"
        ),
    )


@app.errorhandler(404)
def not_found(_error):
    if request.path.startswith(("/api/", "/static/", "/downloads/")):
        return {"detail": "Not Found"}, 404
    return Response(NOT_FOUND_HTML, status=404, mimetype="text/html",
                    headers={"X-Robots-Tag": "noindex"})


@app.get("/<path:path>")
def spa_fallback(path):
    # Registered pages above never reach this; everything else is a 404.
    return NOT_FOUND_HTML, 404
```

## Expected statuses after the change

| Path | Before | After |
| --- | --- | --- |
| `/` | 200 | 200 |
| `/how-to-play` | 200 (shell, homepage title) | 200, own title + canonical |
| `/winners` | 302 → `/#leaderboard` | 200, own title + canonical |
| `/download` | 200 (shell, homepage title) | 200, own title + canonical |
| `/signup`, `/leaderboard` | 302 | 302 (unchanged) |
| `/privacy`, `/terms` | 200 (shell) | 404, or 200 once real pages exist |
| `/downloads` | 200 (shell) | 404 — the real page is `/download` |
| `/does-not-exist` | 200 (shell) | 404 |
| `/static/missing.js` | 404 JSON | 404 JSON (unchanged) |
| `/downloads/KrakenScoutBundle.zip` | 401 | 401 (unchanged) |
| `/robots.txt` | 200 HTML | 200 `text/plain` |
| `/sitemap.xml` | 200 HTML | 200 `application/xml` |

## Two details that are easy to get wrong

- **Status, not just content.** Returning the 404 page with a 200 is still a
  soft 404. The status code is the signal.
- **`noindex` on the error page** is what keeps the error URL itself out of the
  index; the `X-Robots-Tag` header covers clients that ignore the meta tag.
