# Redirect rules: one host, one scheme

Target: every request that is not already `https://xmrjackpot.com/...` gets a
**301** with the path and query string preserved.

| From | To | Status |
| --- | --- | --- |
| `http://xmrjackpot.com/...` | `https://xmrjackpot.com/...` | 301 |
| `https://www.xmrjackpot.com/...` | `https://xmrjackpot.com/...` | 301 |
| `http://www.xmrjackpot.com/...` | `https://xmrjackpot.com/...` | 301 |

`www` currently answers **522** because Cloudflare resolves it but the origin
does not serve that hostname. A Cloudflare Redirect Rule runs at the edge
before any origin call, so it fixes the 522 for visitors as well as the
duplicate-host problem. Do not fix `www` by pointing it at a second copy of the
site.

## Option A — Cloudflare (the site is already behind Cloudflare)

Zone `xmrjackpot.com` → **Rules → Redirect Rules → Create rule**.

### Rule 1: `www` to apex

- **When incoming requests match** (Custom filter expression):
  ```
  http.host eq "www.xmrjackpot.com"
  ```
- **Then**: URL redirect
  - Type: **Dynamic**
  - Expression:
    ```
    concat("https://xmrjackpot.com", http.request.uri.path)
    ```
  - Status code: **301**
  - **Preserve query string**: enabled

### Rule 2: force HTTPS on the apex

Prefer the toggle — **SSL/TLS → Edge Certificates → Always Use HTTPS: On**.
If you would rather keep it in the same place as Rule 1, use a redirect rule:

- **When incoming requests match**:
  ```
  http.host eq "xmrjackpot.com" and ssl ne "on"
  ```
- **Then**: URL redirect, type **Dynamic**,
  `concat("https://xmrjackpot.com", http.request.uri.path)`, status **301**,
  preserve query string enabled.

### Optional but recommended

- **SSL/TLS → Edge Certificates → HSTS**: enable, `max-age` 6 months,
  `includeSubDomains` on. Only add `preload` if every subdomain will stay HTTPS.
- Keep the `www` DNS record **proxied** (orange cloud). A DNS-only record would
  bypass the redirect rule and return the origin's 522 again.

## Option B — nginx at the origin

Use this when Cloudflare is not in front of the host, or as the fallback if a
redirect rule is ever removed.

```nginx
# HTTP: everything goes to HTTPS on the apex, path and query preserved.
server {
    listen 80;
    listen [::]:80;
    server_name xmrjackpot.com www.xmrjackpot.com;
    return 301 https://xmrjackpot.com$request_uri;
}

# HTTPS on www: canonicalise to the apex.
server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name www.xmrjackpot.com;

    # same certificate as the apex server block
    ssl_certificate     /etc/letsencrypt/live/xmrjackpot.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/xmrjackpot.com/privkey.pem;

    return 301 https://xmrjackpot.com$request_uri;
}

# HTTPS on the apex: the real app.
server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name xmrjackpot.com;

    ssl_certificate     /etc/letsencrypt/live/xmrjackpot.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/xmrjackpot.com/privkey.pem;

    # Serve the two SEO files directly so they never reach the SPA catch-all.
    root /var/www/xmrjackpot/seo;
    location = /robots.txt {
        default_type text/plain;
        add_header Cache-Control "public, max-age=3600";
    }
    location = /sitemap.xml {
        default_type application/xml;
        add_header Cache-Control "public, max-age=3600";
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host              $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
    }
}
```

With this block nginx answers `/robots.txt` and `/sitemap.xml` itself, so the
app routes in `README.md` are not needed — pick one place, not both, or make
sure they return the same bytes.

## Option C — application middleware (last resort)

Only needed if neither the edge nor the proxy can do it. Behind Cloudflare the
app sees plain HTTP, so trust `X-Forwarded-Proto`; restrict the redirect to the
public hostnames so local development and health checks keep working.

```python
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse

app = FastAPI()
CANONICAL_HOST = "xmrjackpot.com"


@app.middleware("http")
async def canonical_host_and_scheme(request: Request, call_next):
    host = request.headers.get("host", "").split(":")[0].strip().lower()
    if host not in {CANONICAL_HOST, f"www.{CANONICAL_HOST}"}:
        return await call_next(request)

    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    proto = proto.split(",")[0].strip().lower()

    if host == CANONICAL_HOST and proto == "https":
        return await call_next(request)

    raw_path = request.scope.get("raw_path", b"").decode("latin-1")
    path = raw_path or request.url.path
    url = f"https://{CANONICAL_HOST}{path}"
    if request.url.query:
        url += f"?{request.url.query}"
    return RedirectResponse(url, status_code=301)
```

Flask equivalent:

```python
from flask import Flask, redirect, request

app = Flask(__name__)
CANONICAL_HOST = "xmrjackpot.com"


@app.before_request
def canonical_host_and_scheme():
    host = request.host.split(":")[0].lower()
    if host not in {CANONICAL_HOST, f"www.{CANONICAL_HOST}"}:
        return None
    proto = request.headers.get("X-Forwarded-Proto", request.scheme).split(",")[0].strip().lower()
    if host == CANONICAL_HOST and proto == "https":
        return None
    url = f"https://{CANONICAL_HOST}{request.full_path.rstrip('?')}"
    return redirect(url, code=301)
```

## What must not change

- The 302s from `/signup` and `/leaderboard` into `/#signup` and
  `/#leaderboard` are fine: they land on the canonical URL and are not part of
  any duplicate set. Keep them 302, not 301.
- Do not add a redirect from unknown paths to `/` — that is a soft 404 and is
  handled in `404-handling.md`.
