#!/usr/bin/env python3
"""Deterministic checks of the published page, run by .github/workflows/checks.yml on every push and by the generator's
public build before anything is committed.

    python3 .github/scripts/check_page.py [index.html]

The page is generated from a larger source whose own page also holds material that is not published here. This is
the last guard against a build that lets any of it through. It also checks the page's address and link-preview
metadata, its link-preview picture, its in-page links, what it loads from other sites, its size, and the files that
make it an app that works offline (its manifest, icons and service worker). Exits 1 with one line per problem.
"""
import html.parser
import json
import os
import re
import struct
import sys

BASE = "https://pedromsantos.dev/strumming-ladder/"
# Unpublished material: element ids and link targets that must never be in the published page (the ids, other than
# numbered ones, that the source's own page has and this one does not, 2026-12-15).
PRIVATE_IDS = {"bank", "bn-bank", "bn-cells", "bn-q", "bn-qn", "bn-songs", "bn-songtable", "drills", "gq", "lq", "q", "qn",
               "readydata", "rq", "songs", "songtable"}
PRIVATE_HREF = re.compile(r"^(songs/|\.\./)|/site/guitar/|/music/|/tools/|\.md(#|$)")
# The Bossa Nova tab names no lesson site or video (the owner's choice).
PRIVATE_TEXT = re.compile(r"bossanovaguitar|youtube\.com|youtu\.be", re.I)
# The only script the page may load from another site: the visit counter.
SCRIPT_HOSTS = {"gc.zgo.at"}
MAX_BYTES = 1_800_000            # 1.49 MB on 2026-12-15
OG_SIZE = (1200, 630)
# The app: its manifest's icons (pixels and purpose) and the icon iOS uses (apple-touch-icon), beside the page.
APP_ICONS = {("icon-192.png", 192, "any"), ("icon-512.png", 512, "any"), ("icon-maskable.png", 512, "maskable")}
APPLE_ICON = ("apple-touch-icon.png", 180)


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids, self.hrefs, self.scripts, self.links, self.meta, self.text = set(), [], [], [], {}, []
        self.title, self._in_title, self._skip = "", False, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "a" and "href" in a:
            self.hrefs.append(a["href"])
        if tag == "script":
            self._skip += 1
            if a.get("src"):
                self.scripts.append(a["src"])
        if tag == "style":
            self._skip += 1
        if tag == "link":
            self.links.append(a)
        if tag == "meta":
            key = a.get("property") or a.get("name")
            if key:
                self.meta[key] = a.get("content", "")
        if tag in ("img", "iframe", "source", "video", "audio", "embed", "object"):
            self.scripts.append(a.get("src") or a.get("data") or "")
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if not self._skip:
            self.text.append(data)


def host(url):
    m = re.match(r"^(?:https?:)?//([^/:?#]+)", url)
    return m.group(1).lower() if m else None


def png_size(file):
    """The width and height of a PNG file, or None when it is missing or not a PNG."""
    try:
        head = open(file, "rb").read(24)
    except OSError:
        return None
    return struct.unpack(">II", head[16:24]) if head[:8] == b"\x89PNG\r\n\x1a\n" else None


def check(path):
    problems = []
    raw = open(path, "rb").read()
    page = Page()
    page.feed(raw.decode("utf-8"))
    text = " ".join(page.text)

    # 1. nothing unpublished
    for i in sorted(PRIVATE_IDS & page.ids):
        problems.append(f"unpublished: element id '{i}'")
    for href in page.hrefs:
        if PRIVATE_HREF.search(href):
            problems.append(f"unpublished: link to {href}")
    for m in sorted(set(PRIVATE_TEXT.findall(text + " " + " ".join(page.hrefs)))):
        problems.append(f"unpublished: names a lesson site or video: {m}")

    # 2. address and link-preview metadata
    canon = [l.get("href") for l in page.links if l.get("rel") == "canonical"]
    if canon != [BASE]:
        problems.append(f"metadata: canonical link is {canon}, not [{BASE}]")
    want = {"og:url": BASE, "og:image": BASE + "og.png", "twitter:image": BASE + "og.png", "twitter:card": "summary_large_image"}
    for k, v in want.items():
        if page.meta.get(k) != v:
            problems.append(f"metadata: {k} is {page.meta.get(k)!r}, not {v!r}")
    for k in ("description", "og:title", "og:description", "twitter:title", "twitter:description"):
        if not page.meta.get(k, "").strip():
            problems.append(f"metadata: {k} is missing or empty")
    if not page.title.strip():
        problems.append("metadata: the page has no <title>")
    if b"github.io" in raw:
        problems.append("metadata: names the old github.io address")
    if not re.search(r"Version \d+, \d{1,2} \w+ \d{4}\.", text):
        problems.append("footer: no 'Version N, date.' line")

    # 3. the link-preview picture
    og = os.path.join(os.path.dirname(os.path.abspath(path)), "og.png")
    if not os.path.exists(og):
        problems.append("og.png: missing")
    else:
        head = open(og, "rb").read(24)
        if head[:8] != b"\x89PNG\r\n\x1a\n":
            problems.append("og.png: not a PNG file")
        elif struct.unpack(">II", head[16:24]) != OG_SIZE:
            problems.append(f"og.png: {struct.unpack('>II', head[16:24])} pixels, not {OG_SIZE}")

    # 4. every in-page link has a target
    for href in sorted(set(page.hrefs)):
        if href.startswith("#") and len(href) > 1 and href[1:] not in page.ids:
            problems.append(f"links: {href} has no element with that id")

    # 5. what the page loads from other sites: the visit counter only
    for src in page.scripts:
        h = host(src)
        if h and h not in SCRIPT_HOSTS:
            problems.append(f"third party: loads {src}")
    for l in page.links:
        rel = l.get("rel", "")
        if rel in ("stylesheet", "preload", "modulepreload", "prefetch", "icon", "manifest") and host(l.get("href", "")):
            problems.append(f"third party: <link rel={rel}> to {l.get('href')}")

    # 6. size
    if len(raw) > MAX_BYTES:
        problems.append(f"size: {len(raw):,} bytes, over the ceiling of {MAX_BYTES:,}")

    # 7. the app: installable, and offline once opened
    here = os.path.dirname(os.path.abspath(path))
    rel = lambda r: [l.get("href") for l in page.links if l.get("rel") == r]
    if rel("manifest") != ["manifest.webmanifest"]:
        problems.append(f"app: the manifest link is {rel('manifest')}, not ['manifest.webmanifest']")
    try:
        manifest_text = open(os.path.join(here, "manifest.webmanifest"), encoding="utf-8").read()
        manifest = json.loads(manifest_text)
    except (OSError, ValueError) as e:
        problems.append(f"app: manifest.webmanifest missing or not JSON ({e})")
        manifest_text, manifest = "", {}
    for k, v in (("name", page.title.strip()), ("start_url", "./"), ("scope", "./"), ("display", "standalone")):
        if manifest_text and manifest.get(k) != v:
            problems.append(f"app: the manifest's {k} is {manifest.get(k)!r}, not {v!r}")
    icons = {(i.get("src"), i.get("sizes"), i.get("purpose", "any")) for i in manifest.get("icons", [])}
    for f, n, purpose in sorted(APP_ICONS):
        if manifest_text and (f, f"{n}x{n}", purpose) not in icons:
            problems.append(f"app: the manifest does not list {f} ({n}x{n}, {purpose})")
        if png_size(os.path.join(here, f)) != (n, n):
            problems.append(f"app: {f} is missing or not a {n} x {n} PNG")
    if rel("apple-touch-icon") != [APPLE_ICON[0]]:
        problems.append(f"app: the apple-touch-icon link is {rel('apple-touch-icon')}, not [{APPLE_ICON[0]!r}]")
    if png_size(os.path.join(here, APPLE_ICON[0])) != (APPLE_ICON[1],) * 2:
        problems.append(f"app: {APPLE_ICON[0]} is missing or not a {APPLE_ICON[1]} x {APPLE_ICON[1]} PNG")
    try:
        worker = open(os.path.join(here, "sw.js"), encoding="utf-8").read()
    except OSError:
        problems.append("app: sw.js, the service worker, is missing")
        worker = ""
    for name, text in (("manifest.webmanifest", manifest_text), ("sw.js", worker)):
        if PRIVATE_HREF.search(text) or PRIVATE_TEXT.search(text):
            problems.append(f"unpublished: {name} names something that is not published")
    return problems


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "index.html"
    found = check(path)
    for p in found:
        print(p)
    print(f"check_page: {path}: " + (f"{len(found)} problem(s)" if found else "ok"))
    sys.exit(1 if found else 0)
