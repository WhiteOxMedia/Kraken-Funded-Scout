"""Checks for the page copy and the JSON-LD it carries.

Run with: python test_content.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = "https://xmrjackpot.com"
ORG_ID = f"{SITE}/#organization"

PAGES = {
    "how-to-play": {"file": "how-to-play.html", "section": "page-howto", "min_words": 450, "min_h2": 4},
    "winners": {"file": "winners.html", "section": "page-leaderboard", "min_words": 250, "min_h2": 4},
    "download": {"file": "download.html", "section": "page-download", "min_words": 280, "min_h2": 4},
}

KNOWN_TOKENS = {
    "LATEST_DRAW_AT",
    "LATEST_WINNER",
    "LATEST_PRIZE_XMR",
    "LATEST_VERIFY_ID",
    "DRAW_ROWS",
    "BUNDLE_SIZE",
    "BUNDLE_BUILT",
    "BUNDLE_SHA256",
    "BUNDLE_VERSION",
}

ALLOWED_HREFS = re.compile(
    r"^(?:"
    r"/|"
    r"/download|"
    r"/how-to-play|"
    r"/winners|"
    r"/downloads/KrakenScoutBundle\.zip|"
    r"/api/verify/\{\{LATEST_VERIFY_ID\}\}"
    r")$"
)

# Which JSON-LD each page is allowed to carry, in document order. A page with no
# entry must carry none: schema on a page whose visible copy does not support it
# is the failure mode this whole section exists to catch.
EXPECTED_JSONLD = {
    "how-to-play": ["FAQPage"],
    "winners": [],
    "download": ["Product", "SoftwareApplication"],
}

# Fields each entity may state. Everything here is backed by the visible page;
# anything not on this list fails the run, so a rating, a review count, an
# availability claim or a logo URL cannot be added without the copy and a test
# that justifies it.
ALLOWED_FIELDS = {
    "FAQPage": {"@context", "@type", "mainEntity"},
    "Question": {"@type", "name", "acceptedAnswer"},
    "Answer": {"@type", "text"},
    "Product": {"@context", "@type", "@id", "name", "url", "brand", "offers"},
    "Offer": {"@type", "price", "priceCurrency", "availability", "url"},
    "SoftwareApplication": {
        "@context",
        "@type",
        "@id",
        "name",
        "applicationCategory",
        "isAccessibleForFree",
        "softwareVersion",
        "url",
        "downloadUrl",
        "publisher",
    },
}

# The bundle's own manifest derives this from `git describe --tags --always`
# (`monero_head` must match it). Bump it with the artifact: verify.sh compares
# it against /api/downloads/bundle-info so the page cannot drift from the file.
EXPECTED_SOFTWARE_VERSION = "v1.0.0-preprod-1-gec82f91"

# Properties whose values are schema.org enumeration URLs rather than links to
# this site.
ENUM_KEYS = {"availability", "itemCondition"}

# Social proof Google expects on a merchant listing and we cannot honestly
# provide: there are no reviews, no ratings and no public download stats yet.
NO_SOCIAL_PROOF = re.compile(
    r'"(aggregateRating|review|ratingValue|reviewCount|ratingCount|offerCount)"',
    re.IGNORECASE,
)

checks: list[tuple[str, bool, str]] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    checks.append((label, bool(condition), detail))


def visible_text(markup: str) -> str:
    # <script> and <style> contents are not page copy: strip them whole, or the
    # JSON-LD answers would read as duplicated sentences.
    text = re.sub(
        r"<(script|style)\b[^>]*>.*?</\1>", " ", markup, flags=re.S | re.I
    )
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def norm(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def sentences(text: str) -> set[str]:
    parts = re.split(r"(?<=[.!?])\s+", text)
    return {
        re.sub(r"\s+", " ", part).strip().lower()
        for part in parts
        if len(part.strip()) >= 40
    }


def jsonld_nodes(node: object, path: str = "root"):
    """Yield (path, dict) for every object in a JSON-LD tree."""
    if isinstance(node, dict):
        yield path, node
        for key, value in node.items():
            yield from jsonld_nodes(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from jsonld_nodes(value, f"{path}[{index}]")


def jsonld_strings(nodes: list[dict]):
    """Yield (path, string) for every string value in parsed JSON-LD."""
    for root in nodes:
        for path, child in jsonld_nodes(root):
            for key, value in child.items():
                if isinstance(value, str):
                    yield f"{path}.{key}", value


h1s: dict[str, str] = {}
seen_sentences: dict[str, str] = {}

for page, spec in PAGES.items():
    path = HERE / "content" / spec["file"]
    check(f"{page}: file exists", path.is_file(), str(path))
    if not path.is_file():
        continue

    markup = path.read_text(encoding="utf-8")
    text = visible_text(markup)
    words = re.findall(r"[A-Za-z0-9']+", text)

    h1 = re.findall(r"<h1[^>]*>(.*?)</h1>", markup, re.S | re.I)
    check(f"{page}: exactly one <h1>", len(h1) == 1, f"{len(h1)} found")
    if h1:
        h1_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h1[0])).strip()
        h1s[page] = h1_text
        check(f"{page}: H1 is not empty", len(h1_text) > 15, h1_text)

    check(
        f"{page}: section id is {spec['section']}",
        f'id="{spec["section"]}"' in markup,
    )
    check(
        f"{page}: at least {spec['min_words']} words",
        len(words) >= spec["min_words"],
        f"{len(words)} words",
    )
    h2_count = len(re.findall(r"<h2", markup, re.I))
    check(f"{page}: at least {spec['min_h2']} H2 sections", h2_count >= spec["min_h2"], str(h2_count))

    tokens = set(re.findall(r"\{\{([A-Z0-9_]+)\}\}", markup))
    check(f"{page}: only known tokens", tokens <= KNOWN_TOKENS, str(sorted(tokens - KNOWN_TOKENS)))

    hrefs = re.findall(r'href="([^"]+)"', markup)
    bad = [h for h in hrefs if not (h.startswith("https://") or ALLOWED_HREFS.match(h))]
    check(f"{page}: all links are known routes", not bad, str(bad))

    others = [h for h in hrefs if h.startswith("/") and h not in (f"/{page}", "/")]
    check(f"{page}: links to at least one other page", bool(others), str(others))
    check(
        f"{page}: no TODO placeholders",
        not re.search(r"\b(TODO|XXX|lorem ipsum)\b", markup, re.I),
    )

    for sentence in sentences(text):
        if sentence in seen_sentences:
            check(f"{page}: sentence unique (vs {seen_sentences[sentence]})", False, sentence[:60])
        else:
            seen_sentences[sentence] = page

check(
    "H1s are unique across pages",
    len(set(h1s.values())) == len(h1s),
    str(h1s),
)
check(
    "H1s differ from the homepage H1",
    all("daily raffle that feels" not in text.lower() for text in h1s.values()),
    str(h1s),
)

# ------------------------------------------------------------ structured data
import seo  # noqa: E402  (path-local import, used below)

check("SEO site constant matches this test", seo.SITE == SITE, seo.SITE)
check("SEO Organization id matches this test", seo.ORGANIZATION_ID == ORG_ID, seo.ORGANIZATION_ID)

markups: dict[str, str] = {}
nodes_by_page: dict[str, list[dict]] = {}

for page, expected_types in EXPECTED_JSONLD.items():
    markup = (HERE / "content" / f"{page}.html").read_text(encoding="utf-8")
    raw_blocks = re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', markup, flags=re.S
    )
    markups[page] = markup

    label = f"{page}: {len(expected_types)} JSON-LD block(s)"
    check(label, len(raw_blocks) == len(expected_types), f"{len(raw_blocks)} found")

    parsed: list[dict] = []
    for index, raw in enumerate(raw_blocks, start=1):
        check(f"{page}: block {index} has no unreplaced token", "{{" not in raw)
        try:
            node = json.loads(raw)
        except json.JSONDecodeError as exc:
            check(f"{page}: block {index} parses", False, str(exc))
            continue
        check(f"{page}: block {index} parses", True)
        if isinstance(node, dict):
            parsed.append(node)
        else:
            check(f"{page}: block {index} is a JSON object", False, type(node).__name__)

    nodes_by_page[page] = parsed
    check(
        f"{page}: JSON-LD types in document order",
        [node.get("@type") for node in parsed] == expected_types,
        str([node.get("@type") for node in parsed]),
    )

    page_text = norm(visible_text(markup))
    for index, node in enumerate(parsed, start=1):
        check(
            f"{page}: block {index} @context",
            node.get("@context") == "https://schema.org",
            str(node.get("@context")),
        )

        for path, child in jsonld_nodes(node):
            entity = child.get("@type")
            if entity is None:
                continue
            allowed = ALLOWED_FIELDS.get(entity)
            if allowed is None:
                check(f"{page}: {path} uses a known type", False, str(entity))
                continue
            extra = set(child) - allowed
            check(
                f"{page}: {path} ({entity}) states only backed fields",
                not extra,
                str(sorted(extra)),
            )

        for path, value in jsonld_strings([node]):
            key = path.rsplit(".", 1)[-1]
            if key.startswith("@"):
                continue
            if not value.startswith(("http://", "https://")):
                continue
            # Enum-valued properties point at the vocabulary, not the site.
            enum_url = key in ENUM_KEYS and value.startswith("https://schema.org/")
            check(
                f"{page}: {path} points at the site or the vocabulary",
                value.startswith(f"{SITE}/") or enum_url,
                value,
            )

        name = node.get("name")
        if name:
            check(
                f"{page}: block {index} name appears in the visible copy",
                norm(name) in page_text,
                name,
            )

    check(
        f"{page}: no invented ratings or reviews",
        not NO_SOCIAL_PROOF.search(markup),
        str(NO_SOCIAL_PROOF.search(markup).group(0) if NO_SOCIAL_PROOF.search(markup) else ""),
    )

# Every entity has its own @id, and none of them collides.
all_ids = [
    node.get("@id")
    for nodes in nodes_by_page.values()
    for node in nodes
    if node.get("@id")
]
check("JSON-LD @ids are unique across pages", len(set(all_ids)) == len(all_ids), str(all_ids))

# FAQPage: every question is one of the visible <h3>s, every answer is the
# visible answer text, and nothing is invented.
faq_markup = markups["how-to-play"]
faq_node = nodes_by_page["how-to-play"][0] if nodes_by_page["how-to-play"] else {}
entities = faq_node.get("mainEntity") or []
check("how-to-play: at least three FAQ entries", len(entities) >= 3, str(len(entities)))

questions = [entity.get("name", "") for entity in entities]
answers = [entity.get("acceptedAnswer", {}).get("text", "") for entity in entities]
check(
    "how-to-play: every entry is a Question with an Answer",
    all(
        entity.get("@type") == "Question"
        and entity.get("acceptedAnswer", {}).get("@type") == "Answer"
        and entity.get("name")
        and entity.get("acceptedAnswer", {}).get("text")
        for entity in entities
    ),
    str(entities)[:200],
)
check("how-to-play: FAQ questions are unique", len(set(questions)) == len(questions), str(questions))
check(
    "how-to-play: FAQ answers are markup-free",
    all("<" not in answer and ">" not in answer for answer in answers),
    str(answers)[:200],
)

faq_text = norm(visible_text(faq_markup))
h3_texts = [
    re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h3)).strip()
    for h3 in re.findall(r"<h3[^>]*>(.*?)</h3>", faq_markup, flags=re.S | re.I)
]
check(
    "how-to-play: every FAQ question is a visible <h3>",
    set(questions) == set(h3_texts),
    str(sorted(set(questions) ^ set(h3_texts))),
)
check(
    "how-to-play: every FAQ answer is the visible answer text",
    all(norm(answer) in faq_text for answer in answers),
    str([answer[:40] for answer in answers if norm(answer) not in faq_text]),
)

# Product + SoftwareApplication on /download, both about the bundle the page
# links to. The page's only download link is the offer target.
download_markup = markups["download"]
download_hrefs = re.findall(r'href="(/downloads/[^"]+)"', download_markup)
check("download: exactly one download link", len(download_hrefs) == 1, str(download_hrefs))
bundle_url = f"{SITE}{download_hrefs[0]}" if download_hrefs else ""

download_nodes = nodes_by_page["download"]
product = next((node for node in download_nodes if node.get("@type") == "Product"), {})
app = next((node for node in download_nodes if node.get("@type") == "SoftwareApplication"), {})
offers = product.get("offers", {})

check("download: product is the bundle", product.get("name") == "Kraken Scout Bundle", str(product.get("name")))
check("download: product @id is on this page", product.get("@id") == f"{SITE}/download#bundle", str(product.get("@id")))
check("download: product url is the download page", product.get("url") == f"{SITE}/download", str(product.get("url")))
check("download: product brand resolves to the Organization", product.get("brand", {}).get("@id") == ORG_ID, str(product.get("brand")))
check("download: bundle is offered at no cost", offers.get("price") == "0", str(offers.get("price")))
check(
    "download: zero price uses the documented currency encoding",
    offers.get("priceCurrency") == "USD",
    str(offers.get("priceCurrency")),
)
check("download: the offer points at the linked file", offers.get("url") == bundle_url, str(offers.get("url")))
check(
    "download: the artifact is in stock (the route is public)",
    offers.get("availability") == "https://schema.org/InStock",
    str(offers.get("availability")),
)
check(
    "download: product claims no image or rating it does not have",
    not ({"image", "aggregateRating", "review"} & set(product)),
    str(sorted(set(product))),
)

check("download: app is named in the visible copy", app.get("name") == "Kraken Scout", str(app.get("name")))
check("download: app @id is on this page", app.get("@id") == f"{SITE}/download#app", str(app.get("@id")))
check("download: app is categorised", app.get("applicationCategory") == "UtilitiesApplication", str(app.get("applicationCategory")))
check("download: app is marked free", app.get("isAccessibleForFree") is True, str(app.get("isAccessibleForFree")))
check("download: app downloadUrl is the linked file", app.get("downloadUrl") == bundle_url, str(app.get("downloadUrl")))
check("download: app publisher resolves to the Organization", app.get("publisher", {}).get("@id") == ORG_ID, str(app.get("publisher")))
check(
    "download: app states no operating system the page never mentions",
    "operatingSystem" not in app,
    str(app.get("operatingSystem")),
)
check(
    "download: app states the artifact version",
    app.get("softwareVersion") == EXPECTED_SOFTWARE_VERSION,
    str(app.get("softwareVersion")),
)
check(
    "download: the page prints the version it declares",
    "{{BUNDLE_VERSION}}" in download_markup,
)

# The titles in seo.py should read as the same subject as the H1s they head.
for route in seo.ROUTES:
    if route.path == "/":
        continue
    page = route.path.lstrip("/")
    check(
        f"{page}: seo.py has a route for this page",
        page in PAGES,
        route.path,
    )

# seo.render() rewrites the <head> only. Both the head entities it adds and the
# page's own blocks must survive a render, and nothing may be doubled.
for page, raw_expected in EXPECTED_JSONLD.items():
    shell = (
        "<!doctype html><html><head><title>old</title></head>"
        f"<body><main>{markups[page]}</main></body></html>"
    )
    rendered = seo.render(seo.BY_PATH[f"/{page}"], shell)
    raw_blocks = re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', markups[page], flags=re.S
    )
    check(
        f"{page}: page JSON-LD survives seo.render()",
        all(block.strip() in rendered for block in raw_blocks),
    )
    check(
        f"{page}: head entities are added exactly once",
        rendered.count('"@type": "Organization"') == 1
        and rendered.count('"@type": "WebSite"') == 1,
    )
    check(
        f"{page}: total JSON-LD blocks after render",
        rendered.count('type="application/ld+json"') == len(raw_expected) + 2,
        str(rendered.count('type="application/ld+json"')),
    )

failed = 0
for label, passed, detail in checks:
    print(f"{'PASS' if passed else 'FAIL'}  {label}" + ("" if passed else f"  [{detail}]"))
    failed += 0 if passed else 1

print(f"\n{len(checks) - failed}/{len(checks)} checks passed")
sys.exit(1 if failed else 0)
