#!/usr/bin/env python3
"""Checks of the live page, run by .github/workflows/live.yml after every GitHub Pages deploy and once a week.

    python3 .github/scripts/check_live.py

- The page, its link-preview picture and its app files (manifest, icons, service worker) that are served are the
  ones in this commit. GitHub Pages' cache keeps a
  page for up to ten minutes, so it waits until the new one is served, for fifteen minutes at most.
- The page is served compressed, and small enough.
- The old address, pedromsantos.github.io/strumming-ladder/, sends readers to this one with a 301.
- Every link to another site still answers. Only a 404 or a 410 is a problem: another error, or no answer, can be
  the other site's bad moment, so it is reported as a warning and the check does not fail.
- http:// sends readers to https://. This is a setting ("Enforce HTTPS" in the repository's Pages settings), so
  until it is on this is a warning.

Nothing here runs the page's scripts, so these requests are not counted as visits. Exits 1 with one line per problem.
"""
import gzip
import http.client
import os
import re
import sys
import time
import urllib.error
import urllib.request

BASE = "https://pedromsantos.dev/strumming-ladder/"
OLD = "https://pedromsantos.github.io/strumming-ladder/"
MAX_GZIP = 200 * 1024        # 143 KB on 2026-12-15
WAIT, EVERY = 15 * 60, 30
UA = "strumming-ladder-checks (+https://github.com/pedromsantos/strumming-ladder)"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
problems, warnings = [], []


def get(url, gz=False):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **({"Accept-Encoding": "gzip"} if gz else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, dict(r.headers), r.read()


def no_redirect(url):
    m = re.match(r"(https?)://([^/]+)(/.*)", url)
    conn = (http.client.HTTPSConnection if m.group(1) == "https" else http.client.HTTPConnection)(m.group(2), timeout=30)
    conn.request("GET", m.group(3), headers={"User-Agent": UA})
    r = conn.getresponse()
    return r.status, r.getheader("Location")


def warn(text):
    warnings.append(text)
    print(f"::warning::{text}" if os.environ.get("GITHUB_ACTIONS") else f"warning: {text}")


page = open(os.path.join(ROOT, "index.html"), "rb").read()

# 1. the page served is this commit's
start = time.time()
while True:
    try:
        live = get(BASE + f"?check={int(time.time())}")[2]   # a new query each time: past the cache, to the new files
    except (urllib.error.URLError, OSError) as e:
        live = str(e).encode()
    if live == page or time.time() - start > WAIT:
        break
    print(f"waiting for the new page to be served ({int(time.time() - start)} s)")
    time.sleep(EVERY)
if live != page:
    problems.append(f"deploy: after {WAIT // 60} minutes, {BASE} still serves a page other than this commit's index.html")
for name in ("og.png", "manifest.webmanifest", "sw.js", "icon-192.png", "icon-512.png", "icon-maskable.png",
             "apple-touch-icon.png"):
    try:
        served = get(BASE + name + f"?check={int(time.time())}")[2]
    except (urllib.error.URLError, OSError) as e:
        served = str(e).encode()
    if served != open(os.path.join(ROOT, name), "rb").read():
        problems.append(f"deploy: the {name} served is not this commit's")

# 2. compressed, and small enough
status, headers, body = get(BASE, gz=True)
enc = {k.lower(): v for k, v in headers.items()}.get("content-encoding", "")
if enc != "gzip":
    problems.append(f"size: the page is not served compressed (Content-Encoding {enc!r})")
elif len(body) > MAX_GZIP:
    problems.append(f"size: {len(body):,} bytes compressed, over the ceiling of {MAX_GZIP:,}")
else:
    print(f"served compressed: {len(body):,} bytes ({len(gzip.decompress(body)):,} uncompressed)")

# 3. the old address
status, location = no_redirect(OLD)
if status != 301 or location != BASE:
    problems.append(f"old address: {OLD} answers {status} {location}, not 301 to {BASE}")

# 4. links to other sites
for url in sorted(set(re.findall(rb'href="(https?://[^"]+)"', page))):
    url = url.decode().replace("&amp;", "&")
    for attempt in range(3):
        try:
            code = get(url)[0]
            break
        except urllib.error.HTTPError as e:
            code = e.code
            if code in (404, 410):
                break
        except (urllib.error.URLError, OSError) as e:
            code = str(e)
        time.sleep(5)
    if code in (404, 410):
        problems.append(f"link: {url} answers {code}")
    elif code != 200:
        warn(f"link: {url} answers {code}")

# 5. http:// to https://
status, location = no_redirect(BASE.replace("https://", "http://"))
if not (status in (301, 308) and (location or "").startswith("https://")):
    warn(f"http://: answers {status} instead of sending readers to https:// (turn on Enforce HTTPS in the Pages settings)")

for p in problems:
    print(f"::error::{p}" if os.environ.get("GITHUB_ACTIONS") else p)
print(f"check_live: {len(problems)} problem(s), {len(warnings)} warning(s)")
sys.exit(1 if problems else 0)
