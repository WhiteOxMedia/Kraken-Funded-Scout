# Page copy

One file per route. Each is a complete `<section class="page">` with exactly one
`<h1>`, so it can replace the matching section in the shell.

| File | Route | Replaces | Section id |
| --- | --- | --- | --- |
| `how-to-play.html` | `/how-to-play` | the existing how-to section | `page-howto` |
| `winners.html` | `/winners` | the existing leaderboard section (which `/winners` currently 302s to) | `page-leaderboard` |
| `download.html` | `/download` | new — there is no download section today | `page-download` |

## How to serve it

The page served for a route must contain **only that route's section**, plus the
shared nav and footer. Dropping the section into the existing document is not
enough: the shell already contains five `<h1>` elements and every page's text,
so each URL would still look like the homepage to a crawler and the new `<h1>`
would be the sixth.

The `data-seo-route` attribute that `seo.render()` writes on `<body>` is how the
client can decide which section to activate; the server should not ship the
other sections at all for these three routes.

Swap the whole section, including its `id`, and keep the `seo-page` class so the
existing page styles apply.

## Tokens

Replace these from live data; they are the only placeholders in the copy.

| Token | Source |
| --- | --- |
| `{{LATEST_DRAW_AT}}` | timestamp of the latest completed drawing |
| `{{LATEST_WINNER}}` | winner identifier or shortened address |
| `{{LATEST_PRIZE_XMR}}` | prize paid for that drawing |
| `{{LATEST_VERIFY_ID}}` | id used by `/api/verify/{id}` |
| `{{DRAW_ROWS}}` | `<tr>` per completed drawing |
| `{{BUNDLE_SIZE}}` | `size_human` from `/api/downloads/bundle-info` |
| `{{BUNDLE_BUILT}}` | `built_utc` from the same manifest |
| `{{BUNDLE_SHA256}}` | `sha256` from the same manifest |
| `{{BUNDLE_VERSION}}` | `version` from the same manifest (`git describe`) |

Keep the empty state on the winners page for as long as no drawing has closed —
do not invent rows. The copy says "no drawing has completed yet", which is true
today (`total_drawings: 0`).

## Facts the copy relies on

All of these match the current site and `/api/stats`; change the copy if the
mechanics change.

- 100 accepted shares = one entry (`free_tickets_per_shares: 100`).
- Drawings every 24 hours (`drawing_interval_hours: 24`).
- 90% to the winner, 10% house tax.
- Seven-day claim window; unclaimed prizes return to the pool.
- Verification at `/api/verify/{id}`, commit-reveal seeded by Monero block hashes.
- No deposit, no entry fee, no purchase required.
- The miner sends hashpower one way and never handles wallet keys.

## Structured data

Four entities, each stated only with fields the page actually supports.

| Entity | Where it lives | Written by |
| --- | --- | --- |
| `Organization` | `<head>`, every route | `seo.organization_node()` |
| `WebSite` | `<head>`, every route | `seo.website_node()` |
| `FAQPage` | end of `how-to-play.html` | the page |
| `Product` | end of `download.html` | the page |
| `SoftwareApplication` | end of `download.html` | the page |

Site-wide entities belong in the head and in one place: `seo.py`. Do not also
hand-write an `Organization` block into a section — `render()` strips any block
that declares one of those two `@id`s before inserting its own, so a copy would
simply disappear, and a second render cannot double them. Page-level entities
belong in the section body, where `render()` leaves them alone; there are checks
for both directions.

### The rule that keeps this honest

Every field has to be backed by the page. `test_content.py` holds an
`ALLOWED_FIELDS` allowlist per entity and fails on anything outside it, so
adding `aggregateRating`, `review`, `availability`, `image`, `logo`, `sameAs`,
`operatingSystem` or a price field is a deliberate edit to the test and to the
visible copy — not something that slips in. `test_seo.py` pins the exact field
set of the two head nodes. Every `name` must also appear verbatim in the visible
copy, and every URL must be on `https://xmrjackpot.com`.

`Organization` claims only `name` and `url`: there is no logo path, no contact
address, no founding date and no social profile published on the site, and
inventing one is worse than omitting it. `WebSite` adds `inLanguage: "en"` (the
language the pages declare) and a `publisher` reference, and no
`potentialAction`, because the site has no search to offer.

### `FAQPage` on `/how-to-play`

One block, and its four `Question`s are exactly the four visible `<h3>`s in the
"Questions people ask" card, with the link markup removed from the answers.
**Edit the question and the JSON together** — leaving them out of sync is what
gets markup ignored or, worse, read as a mismatch.

Be clear-eyed about what it does: **Google retired FAQ rich results on 7 May
2026** and removed FAQ reporting from Search Console and the Rich Results Test
in June 2026. This markup will not produce the expandable Q&A panel in Google
Search, and there is no version of it that will. Keep it because `FAQPage` is
still a valid schema.org type that other consumers (Bing, AI answer engines,
assistants parsing the page) may read, and because it costs nothing. Do not add
it expecting a Google feature; if a stakeholder asks for "FAQ rich results",
the answer is that the feature no longer exists.

### `Product` and `SoftwareApplication` on `/download`

Two entities, deliberately not one: the **bundle** is the thing the page offers
(`Product`), and **Kraken Scout** is the application inside it
(`SoftwareApplication`), which is how the page already names it — "Kraken Scout
console". Both `@id`s are fragment ids on `/download`, so they cannot collide
with anything else on the site.

- The lead sentence names the bundle on purpose: *"The Kraken Scout Bundle
  carries the mining bot…"*. `Product.name` is checked against that visible
  text. Rename one and you must rename the other.
- `offers.price` is `"0"`. Nothing on the site is sold, and the download button
  carries no price. `priceCurrency` is `"USD"` only because `Offer` requires a
  currency; zero is the same number in every currency, so this asserts no
  exchange rate.
- `offers.availability` is `https://schema.org/InStock`, and it is true only
  because the server's artifact routes are public. The site app
  (`pool/server.py`) serves the zip and its sidecar to anonymous clients, with
  HEAD, `nosniff` and `no-cache`; `test_bundle_serve.py` in that repo proves it
  against the real 7,589,609-byte artifact. If the gate ever goes back up, this
  field and its test come out with it.
- **No `aggregateRating` or `review`.** There are none to report, and both
  search engines treat invented ones as spam.
- `SoftwareApplication.operatingSystem` is absent because the page never states
  which systems it runs on. The checksum block shows `certutil` *and* `shasum`
  commands; that is a verification instruction, not a support statement. Add the
  field when the copy says which systems are supported.
- `applicationCategory: "UtilitiesApplication"` is a schema.org classification,
  not a marketing claim. `isAccessibleForFree: true` restates the page's "no
  account and no deposit".

### What none of this buys

Schema.org validity, not rich results. Google's software-app and merchant
listing features require ratings, availability and images that this site does
not have, and the FAQ feature is gone. The value here is that search engines and
AI answer engines can read the entity graph — same site, same product, same
organisation on every URL — instead of guessing from prose.

### Checking it

```bash
python test_content.py   # page copy + the page-level blocks
python test_seo.py       # head entities, render idempotence, sitemap, routes
./verify.sh              # after deploy: expected JSON-LD per route, and every
                         # file /download links is anonymously fetchable
```

The schema.org validator (`https://validator.schema.org/`) reports zero errors
for the rendered `/how-to-play` and `/download` pages. Google's Rich Results
Test no longer covers FAQ and does not offer either feature for these fields, so
it is not a useful gate here.

## The download gate, and why it is gone

The bundle used to sit behind the admin wall: `/downloads/KrakenScoutBundle.zip`
and its `.sha256` returned **401** (`admin session or operator token required`),
so the page's button and checksum instructions were dead ends and
`Product.offers` could not carry `availability`.

The gate is **lifted in the site app** (`pool/server.py`, which is outside this
folder): both artifact routes now answer anonymously, and both gained a `HEAD`
handler so mirrors and download managers get size and type without the body.
Every response keeps `X-Content-Type-Options: nosniff` and `Cache-Control:
no-cache`, so a checksum-pinned file is never served stale.

That change is only defensible because of the build guard:
`installer/finalize_bundle.py` **fails the build** if the private ntfy topic or
a denied file (`push_topic.txt`, `_ntfydiag.txt`, `.workshop/`) would ship, and
the topic has been untracked since kraken `3b95c02`. The gate went up in the
first place after an external IP pulled a pre-Phase-0 archive that still carried
the topic. If private internals ever get back into the archive, the gate has to
come back **before** anything is served — the comment block in `server.py`
points at the old code.

`test_bundle_serve.py` in the app repo pins the new contract against the real
artifact: anonymous GET of both files with bytes hashing to the manifest, HEAD
advertising 7,589,609 bytes and `application/zip` with no body, a non-admin
session and a bogus operator token both getting the same 200, and the payload
checks (installer present, xmrig pin inside `install.ps1`) still holding.

### The standalone module is now a spare

[downloads_public.py](../downloads_public.py) and
[test_public_download.py](../test_public_download.py) were written while the app
was not in reach; they prove the same contract against a stand-in app, including
the route-order trap (a gated wildcard registered first shadows the artifact).
The app is now the source of truth. Keep the pair as a reference, or delete it —
but do not let both drift apart.

### Verifying after deploy

```bash
DOWNLOADS_PUBLIC=1 ./verify.sh   # default now; 0 re-checks the old gate
```

It asserts HEAD 200, `application/zip`, sidecar 200, sidecar equal to
`/api/downloads/bundle-info`'s `sha256`, and `Content-Length` equal to its
`bytes` — then that every `/downloads/` link on `/download` is fetchable.

### Version: in the schema, from the build

`softwareVersion` is `v1.0.0-preprod-1-gec82f91` — `git describe --tags --always`
at the commit the bundle was built from, which is the manifest's `monero_head`.
`installer/finalize_bundle.py` now stamps that value into
`KrakenScoutBundle.zip.json`, so `/api/downloads/bundle-info` publishes it and
the page prints it next to the size and checksum.

It is not a hand-maintained number: the bundle records the commit, `git describe`
names it, and `test_content.py` pins the string. When a new artifact is built,
the constant and the page's JSON-LD move with it — and `verify.sh` fails if the
page and the manifest disagree, so a forgotten bump is a red check rather than a
wrong claim.

### Image: still nothing to point at

`Product.image` is absent because **no image exists**. `pool/static/img/` in the
app repo is an empty directory, every `/static/img/*` path 404s on the live
site, the homepage's only `<img>` has no `src`, and there is no `og:image`. A
placeholder or a generated card would be a fabricated product photo; the field
stays out until a real asset is served, and the allowlist in
[test_content.py](../test_content.py) will not let one in silently.
