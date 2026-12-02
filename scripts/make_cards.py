"""Draw the share cards (og:image) for the home page and every field page.

One 1200x630 PNG per page in site/assets/og/. Run it again after renaming the site
(SITE_NAME in pipeline/publish.py), moving it to another address (DAILYPULL_SITE_URL), or
changing a field, then commit the PNGs:

    DAILYPULL_SITE_URL=https://example.org/ python scripts/make_cards.py

Run it on a Mac: the cards are set in Georgia, which Linux runners do not have. It needs
Playwright and its Chromium (requirements-dev.txt), not the daily build.
"""

from __future__ import annotations

import html
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.config import SITE_URL  # noqa: E402
from pipeline.fields import FIELDS  # noqa: E402
from pipeline.publish import CARD_DIR, SITE_NAME  # noqa: E402

OUT = ROOT / "site" / CARD_DIR
WIDTH, HEIGHT = 1200, 630

# The site's own look: white page, black Georgia, blue links, the checkbox from the topic picker.
STYLE = """
* { box-sizing: border-box; }
html, body { margin: 0; }
body { width: 1200px; height: 630px; background: #FFFFFF; color: #000000; font-family: Georgia, serif; }
.card { width: 100%; height: 100%; border: 1px solid #C8C8C8; padding: 56px 72px 52px; display: flex; flex-direction: column; }
.top { display: flex; justify-content: space-between; align-items: baseline; padding-bottom: 22px; border-bottom: 1px solid #C8C8C8; }
.mark { font-size: 34px; font-weight: bold; }
.mark span { margin-right: 6px; }
.tag { font-size: 25px; color: #555555; }
h1 { margin: 44px 0 0; font-size: 84px; line-height: 1.05; letter-spacing: -0.5px; }
h1.long { font-size: 64px; margin-top: 38px; }
.topics { margin: 30px 0 0; padding: 0; list-style: none; display: grid; grid-template-columns: 1fr 1fr; gap: 14px 40px; font-size: 30px; }
.topics li { display: flex; align-items: center; gap: 16px; white-space: nowrap; }
.topics li::before {
  content: ""; flex: none; width: 26px; height: 26px; border-radius: 4px; background: #0075FF;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 26 26'%3E%3Cpath d='M7 13.5l4 4 8-9' fill='none' stroke='%23fff' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
}
.topics li.more { color: #555555; }
.topics li.more::before { visibility: hidden; }
.fields { margin: 30px 0 0; padding: 0; list-style: none; display: grid; grid-template-columns: repeat(3, 1fr); gap: 9px 30px; font-size: 26px; }
.fields li { color: #0000EE; text-decoration: underline; text-underline-offset: 3px; white-space: nowrap; }
.foot { margin-top: auto; display: flex; justify-content: space-between; align-items: baseline; font-size: 25px; color: #555555; }
.url { color: #0000EE; text-decoration: underline; text-underline-offset: 3px; }
"""

# A missing font falls back without an error, so compare widths with and without it.
HAS_GEORGIA = """
() => {
  const ctx = document.createElement("canvas").getContext("2d");
  const width = (font) => { ctx.font = font; return ctx.measureText("Reads for designers 0123").width; };
  return width("30px Georgia, monospace") !== width("30px monospace");
}
"""

# Drop topics from the end until the card fits, and say how many more there are.
FIT = """
() => {
  const list = document.querySelector(".topics");
  const foot = document.querySelector(".foot");
  if (!list) return;
  const total = list.children.length;
  const fits = () => list.getBoundingClientRect().bottom + 24 <= foot.getBoundingClientRect().top;
  while (!fits() && list.children.length > 2) {
    list.lastElementChild.remove();
    if (list.querySelector(".more")) list.querySelector(".more").remove();
    const more = document.createElement("li");
    more.className = "more";
    more.textContent = `and ${total - list.children.length} more`;
    list.append(more);
    if (!fits()) more.remove();
  }
}
"""


def page(heading: str, body: str, tag: str, foot_right: str, url: str, long: bool = False) -> str:
    esc = html.escape
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><style>{STYLE}</style>
<div class="card">
  <div class="top"><div class="mark"><span>↓</span>{esc(SITE_NAME.lower())}</div><div class="tag">{esc(tag)}</div></div>
  <h1{' class="long"' if long else ''}>{esc(heading)}</h1>
  {body}
  <div class="foot"><span class="url">{esc(url.split("://", 1)[-1])}</span><span>{esc(foot_right)}</span></div>
</div></html>"""


def short_label(field: dict) -> str:
    """'Founder or product manager' -> 'Founder', so 13 fields fit in three columns."""
    return field["label"].split(" or ")[0].split(",")[0]


def cards() -> dict[str, str]:
    out = {}
    names = "".join(f"<li>{html.escape(short_label(f))}</li>" for f in FIELDS)
    out["home"] = page("A few good reads for your work, every day.", f'<ul class="fields">{names}</ul>',
                       "no account, no email", "New every morning.", SITE_URL, long=True)
    for f in FIELDS:
        topics = "".join(f"<li>{html.escape(label)}</li>" for label in f["topics"].values())
        out[f["id"]] = page(f"For {f['audience']}", f'<ul class="topics">{topics}</ul>',
                            "a few good reads a day", "No account. No email.", f"{SITE_URL}{f['id']}/")
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        tab = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        for name, markup in cards().items():
            tab.set_content(markup)
            if not tab.evaluate(HAS_GEORGIA):
                sys.exit("Georgia is not installed here. Run this on a Mac.")
            tab.evaluate(FIT)
            tab.screenshot(path=str(OUT / f"{name}.png"))
            print(OUT.relative_to(ROOT) / f"{name}.png")
        browser.close()


if __name__ == "__main__":
    main()
