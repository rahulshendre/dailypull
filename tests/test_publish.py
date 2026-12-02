"""The publish step: link previews, share cards, sitemap, robots.txt and the site's name."""

import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from pipeline import publish
from pipeline.fields import FIELDS

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DOC = {"date": "2026-12-03", "generated_at": "2026-12-03T00:20:00Z", "picks": [], "classics": []}


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def tag(page: str, pattern: str) -> str:
    match = re.search(pattern, page)
    assert match, pattern
    return match.group(1)


def built_site(tmp_path: Path, site_url: str) -> Path:
    site = tmp_path / "site"
    shutil.copytree(SITE, site, ignore=shutil.ignore_patterns("data", "*.xml", "*.webmanifest", "robots.txt"))
    for field in FIELDS:
        shutil.rmtree(site / field["id"], ignore_errors=True)
    publish.write_site(DOC, site, site_url)
    return site


def test_every_page_has_its_own_address_and_share_card(tmp_path):
    site = built_site(tmp_path, "https://example.org/")
    home = (site / "index.html").read_text()
    assert tag(home, r'<link rel="canonical" href="([^"]*)">') == "https://example.org/"
    assert tag(home, r'<meta property="og:url" content="([^"]*)">') == "https://example.org/"
    assert re.fullmatch(r"https://example\.org/assets/og/home\.png\?v=[0-9a-f]{10}",
                        tag(home, r'<meta property="og:image" content="([^"]*)">'))
    assert '<meta name="twitter:card" content="summary_large_image">' in home
    for field in FIELDS:
        page = (site / field["id"] / "index.html").read_text()
        url = f"https://example.org/{field['id']}/"
        assert tag(page, r'<link rel="canonical" href="([^"]*)">') == url
        assert tag(page, r'<meta property="og:url" content="([^"]*)">') == url
        image = tag(page, r'<meta property="og:image" content="([^"]*)">')
        assert image.startswith(f"https://example.org/assets/og/{field['id']}.png?v=")
        assert png_size(site / "assets" / "og" / f"{field['id']}.png") == (1200, 630)
        assert tag(page, r'<meta property="og:image:alt" content="([^"]*)">') == \
            f"Daily Pull for {field['audience']}: a few good reads a day"
        assert '<meta property="og:site_name" content="Daily Pull">' in page
        assert '<meta name="twitter:card" content="summary_large_image">' in page
    assert png_size(site / "assets" / "og" / "home.png") == (1200, 630)


def test_sitemap_and_robots_follow_the_site_address(tmp_path):
    site = built_site(tmp_path, "https://fewreads.example/")
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = ET.parse(site / "sitemap.xml").getroot().findall("s:url", ns)
    assert [u.findtext("s:loc", namespaces=ns) for u in urls] == \
        ["https://fewreads.example/"] + [f"https://fewreads.example/{f['id']}/" for f in FIELDS]
    assert {u.findtext("s:lastmod", namespaces=ns) for u in urls} == {"2026-12-03"}
    assert (site / "robots.txt").read_text() == \
        "User-agent: *\nAllow: /\n\nSitemap: https://fewreads.example/sitemap.xml\n"


def test_a_redrawn_card_gets_a_new_address(tmp_path):
    (tmp_path / publish.CARD_DIR).mkdir(parents=True)
    card = tmp_path / publish.CARD_DIR / "design.png"
    card.write_bytes(b"one")
    first = publish.card_url("https://example.org/", "design", tmp_path)
    card.write_bytes(b"two")
    assert publish.card_url("https://example.org/", "design", tmp_path) != first
    assert publish.card_url("https://example.org/", "design") == "https://example.org/assets/og/design.png"


def test_a_rename_needs_only_the_constant(tmp_path, monkeypatch):
    monkeypatch.setattr(publish, "SITE_NAME", "Fewreads")
    site = built_site(tmp_path, "https://example.org/")
    pages = [site / "index.html", site / "404.html", site / "design" / "index.html", site / "design" / "feed.xml",
             site / "feed.xml", site / "manifest.webmanifest"]
    for path in pages:
        text = path.read_text()
        assert "Fewreads" in text or "fewreads" in text, path
        assert "daily pull" not in text.lower(), path
    home = (site / "index.html").read_text()
    assert '<span class="mark-arrow" aria-hidden="true">↓</span>fewreads</a>' in home
    assert "<title>Fewreads: a few good reads for your work, every day</title>" in home
    assert "<title>Page not found: Fewreads</title>" in (site / "404.html").read_text()


def test_the_front_end_uses_the_same_name():
    js = (SITE / "assets" / "app.js").read_text()
    assert re.search(r'const SITE_NAME = "([^"]*)";', js).group(1) == publish.SITE_NAME


def test_the_committed_home_page_is_already_published():
    # After scripts/make_cards.py or a rename, re-run the build (or publish.write_site) and commit
    # site/index.html, so the page in the repository matches what the build serves.
    home = (SITE / "index.html").read_text()
    url = tag(home, r'<link rel="canonical" href="([^"]*)">')
    assert publish.render_home(home, url, publish.card_url(url, "home", SITE)) == home
    page = (SITE / "404.html").read_text()
    assert publish.render_404(page) == page
