"""Draw the home screen icons from site/assets/favicon.svg.

Run it again after changing the favicon, then commit the PNGs:

    python scripts/make_icons.py

It needs Playwright and its Chromium (requirements-dev.txt), not the daily build.
"""

from __future__ import annotations

import base64
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SVG = ROOT / "site" / "assets" / "favicon.svg"
OUT = ROOT / "site" / "assets" / "icons"

# name: (size in px, full_bleed, share of the icon the favicon tile covers)
# Full-bleed icons fill every pixel with the tile's black, because iOS (apple-touch-icon) and
# Android (maskable) cut their own shape. Maskable icons keep the arrow inside the middle 80%.
ICONS = {
    "icon-192.png": (192, False, 1.0),
    "icon-512.png": (512, False, 1.0),
    "maskable-512.png": (512, True, 0.8),
    "apple-touch-icon.png": (180, True, 1.0),
}

PAGE = """<!doctype html>
<style>
  html, body {{ margin: 0; background: transparent; }}
  .icon {{ width: {size}px; height: {size}px; display: grid; place-items: center; background: {background}; }}
  img {{ width: {tile}px; height: {tile}px; display: block; }}
</style>
<div class="icon"><img src="data:image/svg+xml;base64,{svg}" alt=""></div>
"""


def main() -> None:
    svg = base64.b64encode(SVG.read_bytes()).decode()
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, (size, full_bleed, share) in ICONS.items():
            page = browser.new_page(viewport={"width": size, "height": size}, device_scale_factor=1)
            page.set_content(PAGE.format(size=size, tile=round(size * share), svg=svg,
                                         background="#000" if full_bleed else "transparent"))
            page.locator(".icon").screenshot(path=str(OUT / name), omit_background=not full_bleed)
            page.close()
            print(OUT.relative_to(ROOT) / name)
        browser.close()


if __name__ == "__main__":
    main()
