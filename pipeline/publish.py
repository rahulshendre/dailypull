"""Publish today's list as files the static site serves.

- data/<field>.json: only one field's picks and classics, so a reader loads about 20 KB, not
  the whole list. data/today.json stays the full list.
- <field>/index.html: a page per field at a clean address (/design/, /medicine/). It is the
  same page as the home page, told which field it is, with its own title and link preview.
- <field>/feed.xml and feed.xml: RSS, so a field can be followed in any feed reader.
- manifest.webmanifest: so the site installs to a home screen as an app.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

from .fields import FIELDS

# The site's name. site/assets/app.js has the same constant; scripts/make_cards.py reads this one.
SITE_NAME = "Daily Pull"
FEED_ITEMS = 10  # newest picks per feed; tomorrow's build brings the next ones


def field_doc(doc: dict, field: dict) -> dict:
    """Today's data limited to one field: its picks and classics, plus the shared header fields."""
    topics = set(field["topics"])
    out = {k: v for k, v in doc.items() if k not in ("picks", "classics", "topics", "fields")}
    out["field"] = field["id"]
    out["picks"] = [p for p in doc["picks"] if topics & set(p["topics"])]
    out["classics"] = [c for c in doc["classics"] if topics & set(c["topics"])]
    return out


def write_field_data(doc: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for field in FIELDS:
        path = out_dir / f"{field['id']}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(field_doc(doc, field), ensure_ascii=False, separators=(",", ":")))
        tmp.replace(path)


def _attr(text: str) -> str:
    return escape(text, {'"': "&quot;"})


def render_page(template: str, field: dict) -> str:
    """The home page as one field's page. Relative paths resolve from the site root through <base>."""
    name = f"Daily Pull for {field['audience']}"
    about = (f"A few good reads for {field['audience']} every day: {field['note']}. "
             "Ranked by people, not AI. No account, no email, no feed to scroll.")
    swaps = [
        (r'<html lang="en">', f'<html lang="en" data-field="{field["id"]}">'),
        (r'(<meta name="viewport"[^>]*>)', r'\1' + '\n<base href="../">'),
        (r"<title>[^<]*</title>", f"<title>{escape(name)}</title>"),
        (r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{_attr(about)}">'),
        (r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{_attr(name)}">'),
        (r'<meta property="og:description" content="[^"]*">',
         f'<meta property="og:description" content="{_attr(about)}">'),
        (r'<link rel="alternate" type="application/rss\+xml" title="[^"]*" href="[^"]*">',
         f'<link rel="alternate" type="application/rss+xml" title="{_attr(name)}" href="{field["id"]}/feed.xml">'),
    ]
    page = template
    for pattern, repl in swaps:
        page, n = re.subn(pattern, lambda m, r=repl: m.expand(r), page, count=1)
        if n != 1:
            raise ValueError(f"page template has no match for {pattern!r}")
    return page


def _rfc822(iso: str) -> str:
    return format_datetime(dt.datetime.fromisoformat(iso.replace("Z", "+00:00")))


def render_feed(doc: dict, site_url: str, field: dict | None = None) -> str:
    """RSS 2.0 with today's best picks (and the field's classic of the day)."""
    if field:
        data, title, home = field_doc(doc, field), f"Daily Pull for {field['audience']}", f"{site_url}{field['id']}/"
        about = f"A few good reads for {field['audience']} every day. Ranked by people, not AI."
    else:
        data, title, home = doc, "Daily Pull", site_url
        about = "A few good reads every day, from every field. Ranked by people, not AI."
    picks = sorted(data["picks"], key=lambda p: -p["score"])[:FEED_ITEMS]
    classic = data["classics"][:1] if field else []
    stamp = _rfc822(doc["generated_at"])
    items = []
    for p in picks + classic:
        why = ", ".join(p.get("signals") or [])
        summary = why[:1].upper() + why[1:] if why else (p.get("excerpt") or "")
        if p.get("year"):
            summary = f"A classic from {p['year']}. {summary}".strip()
        parts = [f"<title>{escape(p['title'])}</title>", f"<link>{escape(p['url'])}</link>",
                 f'<guid isPermaLink="true">{escape(p["url"])}</guid>', f"<pubDate>{stamp}</pubDate>"]
        if summary:
            parts.append(f"<description>{escape(summary)}</description>")
        if p.get("discussion"):
            parts.append(f"<comments>{escape(p['discussion'])}</comments>")
        items.append("<item>" + "".join(parts) + "</item>")
    feed_url = f"{home}feed.xml"
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f"<title>{escape(title)}</title><link>{escape(home)}</link>"
            f'<atom:link href="{escape(feed_url)}" rel="self" type="application/rss+xml"/>'
            f"<description>{escape(about)}</description><language>en</language>"
            f"<lastBuildDate>{stamp}</lastBuildDate><ttl>720</ttl>"
            + "".join(items) + "</channel></rss>\n")


def render_manifest() -> str:
    """The web app manifest, at the site root. The app opens the home page, which goes on to the
    reader's own field page."""
    def icon(name: str, size: int, **more: str) -> dict:
        return {"src": f"assets/icons/{name}", "sizes": f"{size}x{size}", "type": "image/png", **more}

    manifest = {
        "name": SITE_NAME,
        "short_name": SITE_NAME,
        "description": "A few good reads for your work, every day.",
        "id": "./",
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "background_color": "#FFFFFF",
        "theme_color": "#FFFFFF",
        "icons": [icon("icon-192.png", 192), icon("icon-512.png", 512),
                  icon("maskable-512.png", 512, purpose="maskable")],
    }
    return json.dumps(manifest, indent=2) + "\n"


def write_site(doc: dict, site_dir: Path, site_url: str) -> None:
    """Field pages and feeds next to the home page. Needs site/index.html as the page template."""
    template = (site_dir / "index.html").read_text()
    for field in FIELDS:
        folder = site_dir / field["id"]
        folder.mkdir(exist_ok=True)
        (folder / "index.html").write_text(render_page(template, field))
        (folder / "feed.xml").write_text(render_feed(doc, site_url, field))
    (site_dir / "feed.xml").write_text(render_feed(doc, site_url))
    (site_dir / "manifest.webmanifest").write_text(render_manifest())
