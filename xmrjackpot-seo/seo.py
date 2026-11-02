"""Canonical URLs, per-route <head> and sitemap for xmrjackpot.com.

The site currently returns one shell for every path with a single <title> and
no <link rel="canonical">, so only the homepage can be indexed. This module
turns the fragment-only sections into real URLs:

    /            landing page
    /how-to-play how the pool and the drawing work
    /winners     past drawings and winners
    /download    the miner / Scout bundle

Each route gets its own title, description, canonical URL and Open Graph tags,
and is listed in the generated sitemap. It is standard-library only; the
optional ``register()`` helper imports FastAPI lazily.

Two rules keep this honest:

* ``render()`` is the only thing that writes a <head>. Do not also template a
  canonical by hand, or the page ends up with two.
* ``sitemap.xml`` is generated from ``ROUTES`` by ``sitemap_xml()``; the checked
  in file must equal that output (a test asserts it), so a new route cannot
  ship without appearing in the sitemap.

Content is deliberately out of scope here: a route that returns the full
landing page with a different <head> is still a duplicate. The route should
lead with its own <h1> and primary content, using ``route.section`` to decide
which view to render.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

SITE = "https://xmrjackpot.com"
SITE_NAME = "XMR Jackpot"
LASTMOD = "2026-10-24"

# Stable identifiers for the two site-wide entities. Every page's JSON-LD that
# mentions the publisher points at these, so the same organization is one node
# instead of one per URL.
ORGANIZATION_ID = f"{SITE}/#organization"
WEBSITE_ID = f"{SITE}/#website"


@dataclass(frozen=True)
class Route:
    """One indexable URL and the metadata it must be served with."""

    path: str
    title: str
    description: str
    section: str  # value written to <body data-seo-route="...">


ROUTES: tuple[Route, ...] = (
    Route(
        path="/",
        title="XMR Jackpot — Monero Mining Made Fun, Fair, and For Everyone",
        description=(
            "Mine Monero together, earn free entries, and win the daily grand "
            "prize. No risk, no fees, no deposits. Privacy-friendly mining pool "
            "with provably fair drawings."
        ),
        section="landing",
    ),
    Route(
        path="/how-to-play",
        title="How to Play — Mine Monero and Win the Daily Draw",
        description=(
            "Step by step: download the miner, mine Monero to earn entries, and "
            "enter the daily provably fair drawing. Free to play, no deposits."
        ),
        section="howto",
    ),
    Route(
        path="/winners",
        title="Winners & Daily Drawings — XMR Jackpot",
        description=(
            "Every daily drawing, its winner, and the prize paid out. Draw "
            "results are committed in advance and seeded by Monero block hashes."
        ),
        section="leaderboard",
    ),
    Route(
        path="/download",
        title="Download the Monero Miner — XMR Jackpot",
        description=(
            "Download the one-click Monero miner and the Kraken Scout bundle. "
            "Published SHA256 checksum, one-way mining, uninstall anytime."
        ),
        section="download",
    ),
)

BY_PATH: dict[str, Route] = {route.path: route for route in ROUTES}

_TITLE_RE = re.compile(r"<title>.*?</title>", re.IGNORECASE | re.DOTALL)
_DESCRIPTION_RE = re.compile(
    r'<meta\s+name=["\']description["\'][^>]*>', re.IGNORECASE
)
_CANONICAL_RE = re.compile(r'<link\s+rel=["\']canonical["\'][^>]*>', re.IGNORECASE)
_SOCIAL_RE = re.compile(
    r'<meta\s+(?:property|name)=["\'](?:og|twitter):[^"\']*["\'][^>]*>',
    re.IGNORECASE,
)
_BODY_RE = re.compile(r"<body(\s[^>]*)?>", re.IGNORECASE)
_JSONLD_RE = re.compile(
    r'<script\s+type=["\']application/ld\+json["\'][^>]*>.*?</script>',
    re.IGNORECASE | re.DOTALL,
)


def canonical(path: str) -> str:
    """The absolute canonical URL for *path* (no trailing slash but for root)."""
    if path == "/":
        return f"{SITE}/"
    return f"{SITE}{path.rstrip('/')}"


def organization_node() -> dict:
    """The site's Organization, from facts only the site asserts.

    No ``logo``, ``sameAs``, ``email``, ``address`` or ``foundingDate``: none of
    those exist on the site today, and inventing one is worse than omitting it.
    """
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "@id": ORGANIZATION_ID,
        "name": SITE_NAME,
        "url": f"{SITE}/",
    }


def website_node() -> dict:
    """The WebSite, linked to the Organization above.

    No ``potentialAction``: that would promise a site search, and the site has
    none. ``inLanguage`` is the language every page is written and declared in.
    """
    return {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "@id": WEBSITE_ID,
        "url": f"{SITE}/",
        "name": SITE_NAME,
        "inLanguage": "en",
        "publisher": {"@id": ORGANIZATION_ID},
    }


def site_nodes() -> tuple[dict, dict]:
    """The site-wide entities, in the order they are written to the page."""
    return organization_node(), website_node()


def _jsonld_script(node: dict) -> str:
    return (
        '<script type="application/ld+json">\n'
        f"{json.dumps(node, indent=2, ensure_ascii=False)}\n"
        "</script>"
    )


def site_jsonld() -> str:
    """The JSON-LD blocks every page carries, as one string."""
    return "\n".join(_jsonld_script(node) for node in site_nodes())


def _strip_site_jsonld(html: str) -> str:
    """Drop previously rendered site entities, so a second render cannot double
    them. Blocks that are not ours (a page's FAQPage, Product, ...) are kept."""

    def _drop(match: re.Match[str]) -> str:
        block = match.group(0)
        body = block[block.index(">") + 1 : block.rindex("<")]
        try:
            node = json.loads(body)
        except (ValueError, json.JSONDecodeError):
            return block
        # Declaring the entity is what marks a block as ours. A page's Product
        # only *references* the Organization's @id and must be left alone.
        if (
            isinstance(node, dict)
            and node.get("@type") in ("Organization", "WebSite")
            and node.get("@id") in (ORGANIZATION_ID, WEBSITE_ID)
        ):
            return ""
        return block

    return _JSONLD_RE.sub(_drop, html)


def head_tags(route: Route) -> str:
    """The full set of head tags a route must be served with."""
    url = canonical(route.path)
    title = _escape(route.title)
    description = _escape(route.description)
    return (
        f"<title>{title}</title>\n"
        f'<meta name="description" content="{description}">\n'
        f'<link rel="canonical" href="{url}">\n'
        f'<meta property="og:type" content="website">\n'
        f'<meta property="og:site_name" content="{SITE_NAME}">\n'
        f'<meta property="og:title" content="{title}">\n'
        f'<meta property="og:description" content="{description}">\n'
        f'<meta property="og:url" content="{url}">\n'
        f'<meta name="twitter:card" content="summary">\n'
        f'<meta name="twitter:title" content="{title}">\n'
        f'<meta name="twitter:description" content="{description}">\n'
        f"{site_jsonld()}\n"
    )


def render(route: Route, shell: str) -> str:
    """Return *shell* with its head replaced by *route*'s tags.

    Existing title, description, canonical and social tags are removed first,
    so the result has exactly one of each no matter what the shell shipped.
    """
    if "</head>" not in shell.lower():
        raise ValueError("shell has no </head>")

    html = _TITLE_RE.sub("", shell)
    html = _DESCRIPTION_RE.sub("", html)
    html = _CANONICAL_RE.sub("", html)
    html = _SOCIAL_RE.sub("", html)
    html = _strip_site_jsonld(html)

    head_end = re.search(r"</head>", html, re.IGNORECASE)
    assert head_end is not None
    html = f"{html[: head_end.start()]}{head_tags(route)}{html[head_end.start() :]}"
    return _with_body_route(html, route.section)


def _with_body_route(html: str, section: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        attrs = match.group(1) or ""
        if "data-seo-route" in attrs:
            return match.group(0)
        return f'<body{attrs} data-seo-route="{section}">'

    return _BODY_RE.sub(_replace, html, count=1)


def sitemap_xml(lastmod: str = LASTMOD) -> str:
    """The sitemap for every route, as a string."""
    entries = "\n".join(
        "  <url>\n"
        f"    <loc>{canonical(route.path)}</loc>\n"
        f"    <lastmod>{lastmod}</lastmod>\n"
        "  </url>"
        for route in ROUTES
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}\n"
        "</urlset>\n"
    )


def _escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def register(app: object, shell: str) -> None:
    """Register one FastAPI route per entry in ``ROUTES``.

    Import is local so the module can be used (and tested) without FastAPI.
    Call this before the SPA catch-all so the real routes win.
    """
    from fastapi.responses import HTMLResponse

    for route in ROUTES:

        def endpoint(_route: Route = route) -> HTMLResponse:
            return HTMLResponse(render(_route, shell))

        app.add_api_route(  # type: ignore[attr-defined]
            route.path,
            endpoint,
            methods=["GET"],
            include_in_schema=False,
        )
