# xmrjackpot.com indexing fixes

Artifacts for the blockers found in the audit, plus real routes so the site has
more than one indexable URL.

| File | What it is |
| --- | --- |
| `robots.txt` | the file the site should serve at `/robots.txt` |
| `sitemap.xml` | sitemap for `/`, `/how-to-play`, `/winners`, `/download` |
| `seo.py` | route table, canonical head injection, sitemap generation |
| `content/` | H1, intro and section copy for the three new pages |
| `test_seo.py` | runnable checks for `seo.py` (69 assertions) |
| `test_content.py` | checks the copy is unique and complete (35 assertions) |
| `redirects.md` | exact rules to collapse `http` and `www` onto `https://xmrjackpot.com` |
| `404-handling.md` | route allowlist + code so unknown paths return a real 404 |
| `verify.sh` | post-deploy checks for all of the above |

Current state, for reference: `/robots.txt` and `/sitemap.xml` both return the
118,686-byte SPA shell as `text/html`; `http://` serves the same body as
`https://` without redirecting; `www` answers 522; `/how-to-play` and
`/download` return 200 with the homepage title, `/winners` 302s to a fragment,
and every unknown path returns 200 with the shell.

## 1. Serve the two files

They must be real responses with the right content type, registered **before**
any SPA catch-all.

FastAPI:

```python
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse, Response

app = FastAPI()
SEO_DIR = Path(__file__).resolve().parent / "seo"  # this directory


@app.get("/robots.txt", include_in_schema=False)
def robots_txt():
    return PlainTextResponse(
        (SEO_DIR / "robots.txt").read_text(encoding="utf-8"),
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml():
    return Response(
        content=(SEO_DIR / "sitemap.xml").read_text(encoding="utf-8"),
        media_type="application/xml",
        headers={"Cache-Control": "public, max-age=3600"},
    )
```

Flask:

```python
from flask import Response


@app.get("/robots.txt")
def robots_txt():
    return Response(
        (SEO_DIR / "robots.txt").read_text(encoding="utf-8"),
        mimetype="text/plain",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/sitemap.xml")
def sitemap_xml():
    return Response(
        (SEO_DIR / "sitemap.xml").read_text(encoding="utf-8"),
        mimetype="application/xml",
        headers={"Cache-Control": "public, max-age=3600"},
    )
```

If you serve them from nginx instead, use the `location =` blocks in
`redirects.md` and skip the routes — one source of truth, not both.

## 2. Real routes and canonicals

`seo.py` defines one `Route` per URL: path, `<title>`, description and the SPA
section that should be shown.

| URL | Title | `data-seo-route` |
| --- | --- | --- |
| `/` | XMR Jackpot — Monero Mining Made Fun, Fair, and For Everyone | `landing` |
| `/how-to-play` | How to Play — Mine Monero and Win the Daily Draw | `howto` |
| `/winners` | Winners & Daily Drawings — XMR Jackpot | `leaderboard` |
| `/download` | Download the Monero Miner — XMR Jackpot | `download` |

Wiring, before the 404 catch-all:

```python
from pathlib import Path

from seo import register

SHELL = Path("index.html").read_text(encoding="utf-8")
register(app, SHELL)  # adds /, /how-to-play, /winners, /download
```

**Drop the app's existing `/` handler.** `register()` serves `/` too, and
FastAPI matches routes in registration order: a leftover `/` route registered
before these would win and keep serving the old head (no canonical), while the
new URLs work — a half-migrated site that is easy to miss. Same for Flask,
where the first matching rule wins.

What `register()` serves for each route:

- the existing shell with its old `<title>`, description, canonical, `og:*` and
  `twitter:*` tags removed (so there is exactly one of each),
- a self-referencing `<link rel="canonical" href="https://xmrjackpot.com/...">`
  with no query and no trailing slash,
- `og:title`, `og:description`, `og:url`, `twitter:card`,
- `<body data-seo-route="howto">` (or `landing`, `leaderboard`, `download`) so
  the client can open the matching section on load.

Two changes to the current behaviour:

- **`/winners` must stop being a 302.** It currently redirects to
  `/#leaderboard`; make it a 200 page like the others.
- **`/download` is a page, `/downloads/` is the gated binary.** They are
  different paths and must not collide; `robots.txt` keeps `/downloads/`
  disallowed and allows `/download`.

### Content is the part code cannot do

`render()` fixes the head, but a route that returns the full landing page is
still a duplicate: four URLs, one document. Each route must lead with its own
`<h1>` and primary content — the how-to steps, the winners table, the download
card — and hide the rest. `route.section` exists precisely so the existing
`data-page` machinery can do that. Canonicals do not make duplicates rank; they
only stop them from competing.

The copy for the three pages lives in `content/`, one `<section>` per route with
a unique `<h1>`: about 570 words for how-to-play, 335 for winners, 360 for
download.
`content/README.md` lists the tokens to fill from live data and the two serving
rules: replace the whole section, and ship only that section for the route (the
shell already has five `<h1>`s, so appending would make the new one the sixth).

## 3. Redirects

Apply the Cloudflare rules from `redirects.md` (or the nginx blocks). This is
also what fixes the `www` 522: the 301 happens at the edge, before the origin.

## 4. 404 handling

Apply `404-handling.md` **after** the real routes are registered: the
`/{path:path}` catch-all must be last, and must raise 404 rather than return
the shell. `/api/*`, `/static/*` and `/downloads/*` keep their own responses.

## 5. Verify

```bash
python test_seo.py          # route table, head rendering, sitemap, FastAPI wiring
python test_content.py      # copy uniqueness, length, links, tokens
./verify.sh                 # live checks, or BASE=https://staging.example ./verify.sh
```

`test_seo.py` proves the pieces offline: one title/canonical/description per
page, self-referential URLs, sitemap in sync with `ROUTES`, each route serving
200 with the right head, unknown paths still 404.

`verify.sh` checks the deployed site: content types, both redirects with
path/query preservation, a canonical and a distinct title on each of the four
routes, every URL present in the sitemap, and that `/privacy`, `/terms` and
friends are not the shell with a 200.

## 6. Tell the search engines

- **Google Search Console** → Sitemaps → submit
  `https://xmrjackpot.com/sitemap.xml`; then URL Inspection on each new URL →
  Request indexing. Expect the "Sitemap is HTML" and "robots.txt is not valid"
  warnings to clear on the next fetch.
- **Bing Webmaster Tools** → add the site, submit the same sitemap, enable
  **IndexNow**. Bing currently has no evidence of the domain in its index.
- Both: request a re-crawl of `/` and the three new URLs after the deploy.

## Keeping the sitemap honest

`sitemap.xml` is generated by `seo.sitemap_xml()`; `test_seo.py` fails if the
checked-in file's URL list and the generator's disagree. After changing
`ROUTES`:

```bash
python -c "import seo; print(seo.sitemap_xml(), end='')" > sitemap.xml
```

`lastmod` comes from `seo.LASTMOD` — bump it by hand when page content actually
changes. Generating it from the current time on every request teaches Google to
ignore the field, and listing paths that still return the shell submits
duplicates.

## Structured data

`seo.py` writes `Organization` and `WebSite` JSON-LD into every page's `<head>`;
the page copy carries its own `FAQPage` on `/how-to-play` and `Product` plus
`SoftwareApplication` on `/download`. The field-by-field rules — what is
supported by visible copy, what is deliberately missing, and which tests pin
it — are in [content/README.md](content/README.md).

## What this does not fix

Backlinks are still missing: no external links were found, and the site links
no social profiles, so nothing points at the domain. Ranking for the new URLs
also needs their content to differ, per the section above.
