#!/usr/bin/env bash
# Post-deploy verification for xmrjackpot.com's indexing fixes.
#
#   BASE=https://xmrjackpot.com ./verify.sh
#
# Checks robots.txt, sitemap.xml, the http->https and www->apex redirects, that
# unknown paths return a real 404 instead of the SPA shell, and that each route
# carries its expected JSON-LD. Exit code is non-zero if anything is still
# broken, so it can gate a deploy step.
#
# The bundle is public now, so the default asserts that: HEAD 200, zip bytes,
# sidecar matching the published manifest. DOWNLOADS_PUBLIC=0 re-checks the
# retired admin gate instead (401), for the day it has to come back.
#
# Independent of that switch, every /downloads/ link on /download must be
# fetchable by anonymous clients: a page that offers a file the gate refuses is
# a dead end, and that is how the Product markup drifts out of date.

set -uo pipefail

BASE="${BASE:-https://xmrjackpot.com}"
CANONICAL="${CANONICAL:-https://xmrjackpot.com}"
EXPECTED_SITEMAP="Sitemap: $CANONICAL/sitemap.xml"
ROUTE_PATHS="/ /how-to-play /winners /download"
fails=0
checks=0

pass() { checks=$((checks + 1)); printf 'PASS  %s\n' "$1"; }
fail() { checks=$((checks + 1)); fails=$((fails + 1)); printf 'FAIL  %s\n' "$1"; }

status() { curl -sS -o /dev/null -w '%{http_code}' "$1"; }
ctype() { curl -sS -o /dev/null -w '%{content_type}' "$1"; }

echo "Checking $BASE"
echo

# ---------------------------------------------------------------- robots.txt
robots_code="$(status "$BASE/robots.txt")"
robots_type="$(ctype "$BASE/robots.txt")"
robots_body="$(curl -sS "$BASE/robots.txt")"

[ "$robots_code" = "200" ] && pass "robots.txt returns 200" \
  || fail "robots.txt returns $robots_code, expected 200"

case "$robots_type" in
  text/plain*) pass "robots.txt is text/plain" ;;
  *) fail "robots.txt content-type is '$robots_type', expected text/plain" ;;
esac

# Substring checks use shell pattern matching, not `grep -q | ...`: under
# pipefail an early-exiting grep SIGPIPEs the writer and flips the result.
case "$robots_body" in
  *"$EXPECTED_SITEMAP"*) pass "robots.txt advertises the sitemap" ;;
  *) fail "robots.txt has no '$EXPECTED_SITEMAP' line" ;;
 esac

robots_lc="$(printf '%s' "$robots_body" | tr '[:upper:]' '[:lower:]')"
case "$robots_lc" in
  *"<html"*) fail "robots.txt is returning HTML (the SPA shell)" ;;
  *) pass "robots.txt is not HTML" ;;
 esac

# ---------------------------------------------------------------- sitemap.xml
sitemap_code="$(status "$BASE/sitemap.xml")"
sitemap_type="$(ctype "$BASE/sitemap.xml")"
sitemap_body="$(curl -sS "$BASE/sitemap.xml")"

[ "$sitemap_code" = "200" ] && pass "sitemap.xml returns 200" \
  || fail "sitemap.xml returns $sitemap_code, expected 200"

case "$sitemap_type" in
  application/xml*|text/xml*) pass "sitemap.xml is XML ($sitemap_type)" ;;
  *) fail "sitemap.xml content-type is '$sitemap_type', expected application/xml" ;;
esac

case "$sitemap_body" in
  *"<urlset"*) pass "sitemap.xml has a urlset root" ;;
  *) fail "sitemap.xml has no <urlset> root" ;;
 esac

for path in $ROUTE_PATHS; do
  if [ "$path" = "/" ]; then loc="$CANONICAL/"; else loc="$CANONICAL$path"; fi
  case "$sitemap_body" in
    *"<loc>$loc</loc>"*) pass "sitemap.xml lists $loc" ;;
    *) fail "sitemap.xml does not list $loc" ;;
  esac
done

sitemap_lc="$(printf '%s' "$sitemap_body" | tr '[:upper:]' '[:lower:]')"
case "$sitemap_lc" in
  *"<html"*) fail "sitemap.xml is returning HTML (the SPA shell)" ;;
  *) pass "sitemap.xml is not HTML" ;;
 esac

if command -v python3 >/dev/null 2>&1; then
  if printf '%s' "$sitemap_body" | python3 -c \
      'import sys, xml.etree.ElementTree as ET; ET.fromstring(sys.stdin.read())' 2>/dev/null; then
    pass "sitemap.xml parses as XML"
  else
    fail "sitemap.xml is not well-formed XML"
  fi
fi

# -------------------------------------------------------------------- routes
route_titles="|"
for path in $ROUTE_PATHS; do
  if [ "$path" = "/" ]; then url="$CANONICAL/"; else url="$CANONICAL$path"; fi
  code="$(status "$BASE$path")"
  body="$(curl -sS "$BASE$path")"

  [ "$code" = "200" ] && pass "$path returns 200" \
    || fail "$path returns $code, expected 200"

  case "$body" in
    *"<link rel=\"canonical\" href=\"$url\">"*) pass "$path has a self-referencing canonical" ;;
    *) fail "$path has no <link rel=\"canonical\" href=\"$url\">" ;;
  esac

  title=""
  if [[ "$body" =~ \<title\>([^\<]*)\</title\> ]]; then
    title="${BASH_REMATCH[1]}"
  fi

  if [ -z "$title" ]; then
    fail "$path has no <title>"
  else
    case "$route_titles" in
      *"|$title|"*) fail "$path reuses the title '$title'" ;;
      *)
        pass "$path has a unique title"
        route_titles="$route_titles$title|"
        ;;
    esac
  fi
done

# ----------------------------------------------------------- structured data
expected_extra_schema() {
  case "$1" in
    /how-to-play) printf '%s' "FAQPage" ;;
    /download) printf '%s' "Product SoftwareApplication" ;;
    *) printf '%s' "" ;;
  esac
}

for path in $ROUTE_PATHS; do
  body="$(curl -sS "$BASE$path")"

  for type in Organization WebSite; do
    case "$body" in
      *"\"@type\": \"$type\""*) pass "$path carries $type JSON-LD" ;;
      *) fail "$path has no $type JSON-LD block" ;;
    esac
  done

  for type in $(expected_extra_schema "$path"); do
    case "$body" in
      *"\"@type\": \"$type\""*) pass "$path carries $type JSON-LD" ;;
      *) fail "$path has no $type JSON-LD block" ;;
    esac
  done
done

# ------------------------------------------- download page vs. what it links
# A page that offers a file anonymous clients cannot fetch is a dead end, and
# it is exactly how the Product availability claim drifts away from reality.
# Whatever /download links must answer without credentials.
download_page="$(curl -sS "$BASE/download")"
linked_files="$(printf '%s' "$download_page" \
  | grep -oE 'href="[^"]*/downloads/[^"]+"' \
  | sed -E 's/^href="//; s/"$//' \
  | sort -u || true)"

if [ -z "$linked_files" ]; then
  pass "/download links no files, so there is nothing to gate-check"
else
  while IFS= read -r href; do
    [ -n "$href" ] || continue
    case "$href" in
      http://*|https://*) url="$href" ;;
      *) url="$BASE$href" ;;
    esac

    code="$(curl -sSI -o /dev/null -w '%{http_code}' "$url")"
    if [ "$code" = "405" ] || [ "$code" = "501" ]; then
      # Some origins do not implement HEAD; a single-byte range is enough.
      code="$(curl -sS -r 0-0 -o /dev/null -w '%{http_code}' "$url")"
    fi

    case "$code" in
      200|206) pass "$href is fetchable by anonymous clients" ;;
      *) fail "/download offers $href, but anonymous clients get $code" ;;
    esac
  done <<< "$linked_files"
fi

# ----------------------------------------------------------------- redirects
read -r http_code http_loc < <(curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' "http://xmrjackpot.com/")
if [ "$http_code" = "301" ] && [ "${http_loc#https://xmrjackpot.com/}" != "$http_loc" ]; then
  pass "http://xmrjackpot.com/ 301s to $http_loc"
else
  fail "http://xmrjackpot.com/ returned $http_code (-> '$http_loc'), expected 301 to https://xmrjackpot.com/"
fi

read -r www_code www_loc < <(curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' "https://www.xmrjackpot.com/")
if [ "$www_code" = "301" ] && [ "${www_loc#https://xmrjackpot.com/}" != "$www_loc" ]; then
  pass "www 301s to $www_loc"
elif [ "$www_code" = "522" ]; then
  fail "www still returns 522 (Cloudflare cannot reach the origin for that host)"
else
  fail "www returned $www_code (-> '$www_loc'), expected 301 to https://xmrjackpot.com/"
fi

# path and query must survive the redirect
read -r q_code q_loc < <(curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' "https://www.xmrjackpot.com/a/b?x=1")
[ "$q_loc" = "https://xmrjackpot.com/a/b?x=1" ] \
  && pass "redirect preserves path and query" \
  || fail "redirect produced '$q_loc', expected https://xmrjackpot.com/a/b?x=1"

# --------------------------------------------------------------- 404 handling
unknown="$BASE/this-path-should-not-exist-xmr"
unknown_code="$(status "$unknown")"
[ "$unknown_code" = "404" ] && pass "unknown paths return 404" \
  || fail "unknown path returns $unknown_code, expected 404 (soft 404)"

home_body="$(curl -sS "$BASE/")"
for path in /privacy /terms /how-to-play /downloads; do
  code="$(status "$BASE$path")"
  if [ "$code" = "404" ]; then
    pass "$path returns 404"
  elif [ "$code" = "200" ]; then
    body="$(curl -sS "$BASE$path")"
    if [ "$body" = "$home_body" ]; then
      fail "$path returns 200 with the homepage body (soft 404)"
    else
      pass "$path is a real page (200, unique body)"
    fi
  else
    fail "$path returned $code, expected 404 or a real 200 page"
  fi
done

# ------------------------------------------------------------------- downloads
artifact_url="$BASE/downloads/KrakenScoutBundle.zip"
sidecar_url="$BASE/downloads/KrakenScoutBundle.zip.sha256"

if [ "${DOWNLOADS_PUBLIC:-1}" = "1" ]; then
  dl_head="$(curl -sSI "$artifact_url" | tr -d '\r')"
  dl_code="$(curl -sSI -o /dev/null -w '%{http_code}' "$artifact_url")"
  dl_type="$(curl -sSI -o /dev/null -w '%{content_type}' "$artifact_url")"
  dl_len="$(printf '%s' "$dl_head" | awk 'tolower($1)=="content-length:" {print $2; exit}')"

  [ "$dl_code" = "200" ] && pass "bundle HEAD returns 200 to anonymous clients" \
    || fail "bundle HEAD returned $dl_code, expected 200 (still behind the admin wall?)"

  case "$dl_type" in
    application/zip*) pass "bundle is served as application/zip" ;;
    *) fail "bundle content-type is '$dl_type', expected application/zip" ;;
  esac

  sidecar="$(curl -sS "$sidecar_url")"
  sidecar_code="$(status "$sidecar_url")"
  [ "$sidecar_code" = "200" ] && pass "checksum sidecar returns 200" \
    || fail "checksum sidecar returned $sidecar_code, expected 200"

  if command -v python3 >/dev/null 2>&1; then
    # Fetch the manifest ONCE: the checksum, the size and the version all come
    # from this body. (Reading it inside the process substitution left
    # $manifest empty, which made the version check compare '' with ''.)
    manifest="$(curl -sS "$BASE/api/downloads/bundle-info")"
    read -r expected_sha expected_bytes < <(
      printf '%s' "$manifest" | python3 -c \
        'import json, sys; d = json.load(sys.stdin); print(d.get("sha256", ""), d.get("bytes", ""))' 2>/dev/null | tr -d '\r'
    )
    sidecar_sha="$(printf '%s' "$sidecar" | awk '{print $1}')"
    if [ -n "$expected_sha" ] && [ "$sidecar_sha" = "$expected_sha" ]; then
      pass "checksum sidecar matches /api/downloads/bundle-info"
    else
      fail "sidecar sha256 '$sidecar_sha' does not match the manifest's '$expected_sha'"
    fi
    if [ -n "$expected_bytes" ] && [ "$dl_len" = "$expected_bytes" ]; then
      pass "bundle size matches the manifest ($expected_bytes bytes)"
    else
      fail "bundle Content-Length is '$dl_len', manifest says '$expected_bytes'"
    fi

    # The page states a version; the artifact publishes one. They are only
    # allowed to differ if someone forgot to bump the markup with a build.
    manifest_version="$(printf '%s' "$manifest" | python3 -c \
      'import json, sys; print(json.load(sys.stdin).get("version", ""))' 2>/dev/null | tr -d '\r')"
    page_version="$(curl -sS "$BASE/download" \
      | sed -n 's/.*"softwareVersion": "\([^"]*\)".*/\1/p' | head -1)"
    if [ -n "$page_version" ] && [ "$page_version" = "$manifest_version" ]; then
      pass "softwareVersion matches the published manifest ($page_version)"
    else
      fail "softwareVersion on the page is '$page_version', manifest says '$manifest_version'"
    fi
  fi
else
  download_code="$(status "$artifact_url")"
  [ "$download_code" = "401" ] && pass "gated download still returns 401 (DOWNLOADS_PUBLIC=0)" \
    || fail "download returned $download_code, expected 401 with DOWNLOADS_PUBLIC=0"
fi

echo
if [ "$fails" -eq 0 ]; then
  echo "All $checks checks passed."
  exit 0
fi
echo "$fails of $checks checks failed."
exit 1
