"""The static site's launch files: link previews, icons, robots.txt and image sizes."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.robotparser import RobotFileParser

import pytest
from PIL import Image

WEB = Path(__file__).resolve().parents[2] / "web"
SITE = "https://astroidentify.space/"
PAGES = ("index.html", "analyze.html")


class _Head(HTMLParser):
    def __init__(self, page: str):
        super().__init__()
        self.meta: dict[str, str] = {}
        self.links: dict[str, str] = {}
        self.srcsets: list[str] = []
        self.feed((WEB / page).read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and "content" in a:
            self.meta[a.get("property") or a.get("name") or ""] = a["content"]
        elif tag == "link":
            self.links[a["rel"]] = a["href"]
        elif tag == "img" and "srcset" in a:
            self.srcsets.append(a["srcset"])


@pytest.mark.parametrize("page", PAGES)
def test_link_preview(page):
    head = _Head(page)
    for name in ("og:title", "og:description", "og:type", "og:image:alt"):
        assert head.meta[name]
    assert head.meta["twitter:card"] == "summary_large_image"
    path = "" if page == "index.html" else page
    assert head.links["canonical"] == head.meta["og:url"] == SITE + path
    assert head.meta["og:image"].startswith(SITE)
    with Image.open(WEB / head.meta["og:image"].removeprefix(SITE)) as image:
        size = (int(head.meta["og:image:width"]), int(head.meta["og:image:height"]))
        assert image.size == size == (1200, 630)


def test_touch_icon():
    for page in (*PAGES, "404.html"):
        with Image.open(WEB / _Head(page).links["apple-touch-icon"].lstrip("/")) as icon:
            assert icon.size == (180, 180) and icon.mode == "RGB"  # iOS shows alpha as black


def test_robots_allows_the_site_but_not_the_api():
    robots = RobotFileParser()
    robots.parse((WEB / "robots.txt").read_text().splitlines())
    assert robots.can_fetch("*", "/") and robots.can_fetch("*", "/analyze.html")
    assert not robots.can_fetch("*", "/api/config")


def test_srcset_widths_match_the_files():
    found = [item for srcset in _Head("index.html").srcsets for item in srcset.split(",")]
    config = (WEB / "src" / "config.js").read_text(encoding="utf-8")
    small = re.findall(r"file: '([^']+)', width: (\d+), fullWidth: (\d+)", config)
    for file, width, full in small:
        found += [f"assets/{file} {width}w", f"assets/{file.split('-')[0]}.webp {full}w"]
    assert len(found) == 7
    for item in found:
        path, width = item.split()
        with Image.open(WEB / path) as image:
            assert f"{image.width}w" == width, path


def test_404_page_uses_root_paths():
    html = (WEB / "404.html").read_text(encoding="utf-8")
    urls = re.findall(r'(?:href|src)="([^"]+)"', html)
    assert urls and all(url.startswith(("/", "https://")) for url in urls)


def test_privacy_page_is_linked():
    for page in PAGES:
        assert 'href="privacy.html"' in (WEB / page).read_text(encoding="utf-8")
    html = (WEB / "privacy.html").read_text(encoding="utf-8")
    for url in re.findall(r'(?:href|src)="([^":#]+)[^"]*"', html):
        assert (WEB / url).is_file() or url == "https", url
