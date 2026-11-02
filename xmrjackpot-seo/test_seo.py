"""Checks for seo.py. Run with: python test_seo.py"""

from __future__ import annotations

import html as html_lib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import seo

HERE = Path(__file__).resolve().parent

SHELL = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Old title that must be replaced</title>
<meta name="description" content="an old description">
<link rel="canonical" href="https://xmrjackpot.com/old-canonical">
<meta property="og:title" content="old og title">
<link rel="stylesheet" href="/static/style.css?v=20">
</head>
<body class="page">
<div id="app"><h1>home</h1></div>
<script src="/static/app.js?v=30"></script>
</body>
</html>
"""

checks: list[tuple[str, bool, str]] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    checks.append((label, bool(condition), detail))


def count(pattern: str, text: str) -> int:
    return len(re.findall(pattern, text, re.IGNORECASE))


# ---------------------------------------------------------------- route table
paths = [route.path for route in seo.ROUTES]
titles = [route.title for route in seo.ROUTES]
descriptions = [route.description for route in seo.ROUTES]

check("four routes are defined", len(seo.ROUTES) == 4, str(paths))
check("paths are unique", len(set(paths)) == len(paths), str(paths))
check("the three new routes exist", {"/how-to-play", "/winners", "/download"} <= set(paths), str(paths))
check("titles are unique", len(set(titles)) == len(titles), str(titles))
check("descriptions are unique", len(set(descriptions)) == len(descriptions))
check("titles are 20-65 chars", all(20 <= len(t) <= 65 for t in titles), str([len(t) for t in titles]))
check(
    "descriptions are 70-165 chars",
    all(70 <= len(d) <= 165 for d in descriptions),
    str([len(d) for d in descriptions]),
)

expected_canonicals = {
    "/": "https://xmrjackpot.com/",
    "/how-to-play": "https://xmrjackpot.com/how-to-play",
    "/winners": "https://xmrjackpot.com/winners",
    "/download": "https://xmrjackpot.com/download",
}
for path, expected in expected_canonicals.items():
    check(f"canonical({path})", seo.canonical(path) == expected, seo.canonical(path))

# --------------------------------------------------------------- head render
for route in seo.ROUTES:
    html = seo.render(route, SHELL)
    url = seo.canonical(route.path)
    check(f"{route.path}: exactly one <title>", count(r"<title>", html) == 1)
    check(f"{route.path}: exactly one canonical", count(r'rel="canonical"', html) == 1)
    check(
        f"{route.path}: canonical is self-referential",
        f'<link rel="canonical" href="{url}">' in html,
    )
    check(f"{route.path}: exactly one description", count(r'name="description"', html) == 1)
    check(f"{route.path}: og:url matches", f'<meta property="og:url" content="{url}">' in html)
    check(
        f"{route.path}: body carries the section",
        f'data-seo-route="{route.section}"' in html,
    )
    check(
        f"{route.path}: old title removed",
        "Old title that must be replaced" not in html,
    )
    check(
        f"{route.path}: old canonical removed",
        "old-canonical" not in html,
    )
    check(f"{route.path}: shell body kept", '<div id="app">' in html and "style.css" in html)
    check(
        f"{route.path}: escaped output stays valid",
        "<title>" + seo.canonical(route.path) not in html,
    )

no_title = seo.render(seo.BY_PATH["/download"], SHELL)
check("no duplicate canonical after a second render", count(r'rel="canonical"', seo.render(seo.BY_PATH["/download"], no_title)) == 1)

# ------------------------------------------------------- site JSON-LD / head

def jsonld_blocks(markup: str) -> list[str]:
    return re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', markup, flags=re.S
    )


for route in seo.ROUTES:
    page = seo.render(route, SHELL)
    raw = jsonld_blocks(page)
    check(f"{route.path}: two site JSON-LD blocks", len(raw) == 2, str(len(raw)))
    if len(raw) != 2:
        continue

    try:
        organization, website = (json.loads(block) for block in raw)
    except json.JSONDecodeError as exc:
        check(f"{route.path}: site JSON-LD parses", False, str(exc))
        continue
    check(f"{route.path}: site JSON-LD parses", True)

    check(
        f"{route.path}: site JSON-LD is in the head",
        page.index(raw[0]) < page.lower().index("</head>"),
    )
    check(
        f"{route.path}: site JSON-LD types",
        [organization.get("@type"), website.get("@type")] == ["Organization", "WebSite"],
        str([organization.get("@type"), website.get("@type")]),
    )
    check(
        f"{route.path}: Organization is the module's node",
        organization == seo.organization_node(),
        str(organization),
    )
    check(
        f"{route.path}: WebSite is the module's node",
        website == seo.website_node(),
        str(website),
    )
    check(
        f"{route.path}: WebSite publisher is the Organization",
        website.get("publisher", {}).get("@id") == seo.ORGANIZATION_ID,
        str(website.get("publisher")),
    )
    check(
        f"{route.path}: WebSite is in the page's language",
        website.get("inLanguage") == "en",
        str(website.get("inLanguage")),
    )
    check(
        f"{route.path}: WebSite promises no site search",
        "potentialAction" not in website,
        str(website.get("potentialAction")),
    )
    check(
        f"{route.path}: Organization invents no logo, address or profile",
        not ({"logo", "sameAs", "address", "email", "foundingDate"} & set(organization)),
        str(sorted(set(organization))),
    )
    check(
        f"{route.path}: Organization field set is exactly what the site states",
        set(organization) == {"@context", "@type", "@id", "name", "url"},
        str(sorted(set(organization))),
    )
    check(
        f"{route.path}: WebSite field set is exactly what the site states",
        set(website) == {"@context", "@type", "@id", "url", "name", "inLanguage", "publisher"},
        str(sorted(set(website))),
    )
    check(
        f"{route.path}: every site JSON-LD url is on the site",
        all(
            value.startswith(f"{seo.SITE}/")
            for node in (organization, website)
            for key, value in node.items()
            if isinstance(value, str) and value.startswith("http") and not key.startswith("@")
        ),
    )

rendered_twice = seo.render(seo.BY_PATH["/download"], seo.render(seo.BY_PATH["/download"], SHELL))
check("re-render does not duplicate site JSON-LD", len(jsonld_blocks(rendered_twice)) == 2, str(len(jsonld_blocks(rendered_twice))))

foreign = SHELL.replace(
    "</head>",
    '<script type="application/ld+json">{"@type": "BreadcrumbList"}</script></head>',
    1,
)
with_foreign = seo.render(seo.BY_PATH["/winners"], foreign)
check("a page's own JSON-LD survives render()", '"@type": "BreadcrumbList"' in with_foreign)
check("a foreign JSON-LD block is not stripped or doubled", len(jsonld_blocks(with_foreign)) == 3, str(len(jsonld_blocks(with_foreign))))

# ------------------------------------------------------------------- sitemap
declared = ET.parse(HERE / "sitemap.xml").getroot()
namespace = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
declared_locs = [element.text for element in declared.findall("s:url/s:loc", namespace)]
generated = ET.fromstring(seo.sitemap_xml())
generated_locs = [element.text for element in generated.findall("s:url/s:loc", namespace)]

check("sitemap.xml lists every route", declared_locs == [seo.canonical(r.path) for r in seo.ROUTES], str(declared_locs))
check("generated sitemap matches sitemap.xml", generated_locs == declared_locs, str(generated_locs))
check("sitemap locs are absolute https", all(loc.startswith("https://xmrjackpot.com/") for loc in declared_locs))
check("sitemap has no duplicates", len(set(declared_locs)) == len(declared_locs))

# ------------------------------------------------------- FastAPI integration
try:
    from fastapi import FastAPI, HTTPException
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover
    check("fastapi available for integration test", False, "fastapi not installed")
else:
    app = FastAPI()
    seo.register(app, SHELL)

    @app.get("/{path:path}", include_in_schema=False)
    async def fallback(path: str):
        raise HTTPException(status_code=404)

    client = TestClient(app, base_url="https://xmrjackpot.com")

    for route in seo.ROUTES:
        response = client.get(route.path)
        body = response.text
        check(f"GET {route.path} -> 200", response.status_code == 200, str(response.status_code))
        check(
            f"GET {route.path} serves its canonical",
            f'<link rel="canonical" href="{seo.canonical(route.path)}">' in body,
        )
        check(
            f"GET {route.path} serves its title",
            f"<title>{html_lib.escape(route.title, quote=False)}</title>" in body,
        )

    unknown = client.get("/nope")
    check("unknown path still 404s", unknown.status_code == 404, str(unknown.status_code))

failed = 0
for label, passed, detail in checks:
    print(f"{'PASS' if passed else 'FAIL'}  {label}" + ("" if passed else f"  [{detail}]"))
    failed += 0 if passed else 1

print(f"\n{len(checks) - failed}/{len(checks)} checks passed")
sys.exit(1 if failed else 0)
