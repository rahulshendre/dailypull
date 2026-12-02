"""Browser tests for the reader page. Run with a real Chromium through Playwright.

Locally, PW_CHANNEL=chrome uses the installed Google Chrome instead of a downloaded browser.
"""

import datetime as dt
import functools
import http.server
import json
import os
import re
import shutil
import socketserver
import threading
from pathlib import Path

import pytest

from pipeline import publish

playwright = pytest.importorskip("playwright.sync_api")

SITE = Path(__file__).resolve().parent.parent / "site"
TOPICS = {
    "ai": "AI and coding agents", "web": "Web and frontend", "backend": "Backend and databases",
    "devops": "DevOps and SRE", "cloud": "Kubernetes and cloud native", "security": "Security",
    "systems": "Linux and systems", "languages": "Programming languages", "oss": "Open source",
    "career": "Career and craft",
}


def iso(t):
    return t.isoformat(timespec="seconds").replace("+00:00", "Z")


def make_data(next_refresh_hours=6.0):
    now = dt.datetime.now(dt.timezone.utc)
    picks = []
    for n in range(6):
        picks.append({"id": f"ai{n}", "title": f"AI read {n}", "url": f"https://example.com/ai/{n}",
                      "domain": "example.com", "source": "Hacker News",
                      "signals": [f"{400 - n} points on Hacker News", "picked by Import AI"], "excerpt": "",
                      "topics": ["ai"], "minutes": 5, "kind": "article", "score": 9 - n,
                      "discussion": f"https://news.ycombinator.com/item?id={n}"})
    for n in range(2):
        picks.append({"id": f"ops{n}", "title": f"Ops read {n}", "url": f"https://example.com/ops/{n}",
                      "domain": "example.com", "source": "Charity Majors", "signals": [],
                      "excerpt": f"What on-call taught us, part {n}.", "topics": ["devops"],
                      "minutes": 7 if n == 0 else None,
                      "kind": "article", "score": 6})
    picks.append({"id": "evil", "title": "Evil link", "url": "javascript:alert(1)", "source": "X",
                  "signals": [], "topics": ["ai"], "minutes": 1, "kind": "article", "score": 10})
    picks.append({"id": "vid", "title": "A video", "url": "https://youtube.com/watch?v=1", "source": "Fireship",
                  "signals": [], "topics": ["web"], "minutes": 9, "kind": "video", "score": 5})
    classics = [{"id": "classic1", "title": "Reflections on Trusting Trust", "url": "https://example.com/trust",
                 "domain": "example.com", "year": 1984, "signals": ["posted to Hacker News 4 times, 2,000 points in all"],
                 "topics": ["security"], "minutes": 8, "kind": "article",
                 "discussion": "https://news.ycombinator.com/item?id=99"},
                {"id": "classic-bad", "title": "Bad classic", "url": "javascript:alert(2)", "year": 2000,
                 "signals": [], "topics": ["security"], "minutes": 8, "kind": "article"}]
    return {"version": 2, "date": now.date().isoformat(), "generated_at": iso(now),
            "next_refresh_at": iso(now + dt.timedelta(hours=next_refresh_hours)),
            "considered": 300, "source_count": 80, "topics": TOPICS, "picks": picks, "classics": classics}


class Server:
    def __init__(self, root: Path):
        handler = functools.partial(_QuietHandler, directory=str(root))
        self.httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        try:
            b = p.chromium.launch(channel=os.environ.get("PW_CHANNEL") or None)
        except Exception as exc:  # no browser installed: skip instead of failing the unit suite
            pytest.skip(f"no browser available: {exc}")
        yield b
        b.close()


@pytest.fixture
def site(tmp_path):
    root = tmp_path / "site"
    shutil.copytree(SITE, root, ignore=shutil.ignore_patterns("data"))
    (root / "data").mkdir()

    def write(data):
        (root / "data" / "today.json").write_text(json.dumps(data))
        publish.write_field_data(data, root / "data")

    write(make_data())
    publish.write_site(make_data(), root, "https://example.test/")  # /engineering/, /design/ and feeds
    server = Server(root)
    server.write = write
    server.root = root
    yield server
    server.close()


@pytest.fixture
def page(browser, site):
    ctx = browser.new_context(viewport={"width": 1100, "height": 900})
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("console", lambda m: pg.errors.append(m.text) if m.type == "error" else None)
    yield pg
    ctx.close()


def setup(page, topics=("AI and coding agents",), amount="3", field="engineering"):
    """First visit: one tap on a field shows its reads; then Topics keeps only `topics` and picks an amount."""
    page.wait_for_selector("#view-field:not([hidden])")
    page.click(f".field-pick[data-field='{field}']")
    page.wait_for_selector("#view-today:not([hidden])")
    page.click("#edit-topics")
    page.wait_for_selector("#view-setup:not([hidden])")
    page.evaluate("document.querySelectorAll('input[name=topic]').forEach((i) => { i.checked = false; })")
    for t in topics:
        page.click(f"label.topic:has-text('{t}')")
    page.click(f"#amount label:has-text('{amount}')")
    page.click("#setup-save")
    page.wait_for_selector("#view-today:not([hidden])")


def titles(page):
    return page.locator("#reads .read h2 a").all_inner_texts()


def test_first_visit_is_one_tap_from_the_list(page, site):
    page.goto(site.url)
    page.wait_for_selector("#view-field:not([hidden])")
    assert page.locator(".field-pick").count() == 14  # 13 fields and "Something else"
    assert page.locator("#field-cancel").is_hidden()
    page.click(".field-pick[data-field='engineering']")
    page.wait_for_selector("#view-today:not([hidden])")
    # every engineering topic, best first, and the classic from Security
    assert titles(page) == ["AI read 0", "AI read 1", "Reflections on Trusting Trust"]
    assert page.url == site.url + "engineering/"
    prefs = page.evaluate("JSON.parse(localStorage.getItem('dp.prefs.v1'))")
    assert prefs == {"field": "engineering", "topics": list(TOPICS), "count": 3}
    page.click("#edit-topics")  # topics and the count stay editable
    page.wait_for_selector("#view-setup:not([hidden])")
    assert page.inner_text("#setup-field") == "Software engineer"
    assert page.locator("#topic-grid input[name=topic]:checked").count() == len(TOPICS)
    assert page.locator("#more-fields").get_attribute("open") is None
    assert page.locator("#other-fields input[name=topic]:checked").count() == 0
    assert page.errors == []


def test_picking_another_field_starts_with_its_topics_and_keeps_the_count(page, site):
    page.goto(site.url)
    setup(page, topics=("DevOps and SRE",), amount="5")
    page.click("#edit-topics")
    page.click("#change-field")
    page.wait_for_selector("#view-field:not([hidden])")
    page.click(".field-pick[data-field='design']")
    page.wait_for_selector("#view-today:not([hidden])")
    prefs = page.evaluate("JSON.parse(localStorage.getItem('dp.prefs.v1'))")
    assert prefs == {"field": "design", "topics": ["ux", "visual", "type", "objects"], "count": 5}
    page.click("#edit-topics")
    page.click("#change-field")
    page.click(".field-pick[data-field='design']")  # the same field again keeps the reader's own topics
    page.wait_for_selector("#view-today:not([hidden])")
    assert page.evaluate("JSON.parse(localStorage.getItem('dp.prefs.v1'))") == prefs
    assert page.errors == []


def test_setup_needs_at_least_one_topic(page, site):
    page.goto(site.url)
    page.click(".field-pick[data-field='all']")
    page.click("#setup-save")
    assert page.locator("#setup-error").is_visible()
    page.click("label.topic:has-text('Planets and exploration')")
    assert page.locator("#setup-error").is_hidden()


def test_topics_from_other_fields_can_be_added(page, site):
    page.goto(site.url)
    setup(page, topics=("DevOps and SRE",))
    page.click("#edit-topics")
    page.click("#more-fields summary")
    page.click("#other-fields label.topic:has-text('Typography')")
    page.click("#setup-save")
    page.wait_for_selector("#view-today:not([hidden])")
    prefs = page.evaluate("JSON.parse(localStorage.getItem('dp.prefs.v1'))")
    assert prefs == {"field": "engineering", "topics": ["devops", "type"], "count": 3}
    page.click("#edit-topics")
    assert page.locator("#more-fields").get_attribute("open") is not None


def test_something_else_lists_every_field(page, site):
    page.goto(site.url)
    page.click(".field-pick[data-field='all']")
    assert page.inner_text("#setup-field") == "Every field"
    assert page.locator("#topic-grid legend").count() == 13
    assert page.locator("input[name=topic]:checked").count() == 0
    assert page.locator("#more-fields").is_hidden()


def test_topics_saved_before_fields_existed_still_work(page, site):
    page.goto(site.url)
    page.evaluate("localStorage.setItem('dp.prefs.v1', JSON.stringify({topics: ['ai'], count: 3}))")
    page.reload()
    page.wait_for_selector("#view-today:not([hidden])")
    assert titles(page) == ["AI read 0", "AI read 1", "AI read 2"]
    page.click("#edit-topics")
    assert page.inner_text("#setup-field") == "Software engineer"


def test_shows_best_reads_for_chosen_topics(page, site):
    page.goto(site.url)
    setup(page)
    assert titles(page) == ["AI read 0", "AI read 1", "AI read 2"]
    assert page.locator("h1#today-date").inner_text().strip() != ""
    assert page.locator("#reads .signals").first.inner_text() == "400 points on Hacker News, picked by Import AI"
    assert page.locator("#reads .meta").first.inner_text().startswith("example.com")
    link = page.locator("#reads .read h2 a").first
    assert link.get_attribute("target") == "_blank"
    assert "noopener" in link.get_attribute("rel")
    assert page.locator("#reads .meta a:has-text('Discussion')").count() == 3
    assert "Ranked by people, not AI" in page.inner_text("#foot-sources")
    assert "80 sources" in page.inner_text("#foot-sources")
    assert page.title() == "3 reads for software engineers: Daily Pull"
    assert page.locator(".classic").count() == 0  # no classic in these topics
    assert page.errors == []


def test_unsafe_links_are_never_rendered(page, site):
    page.goto(site.url)
    setup(page, amount="5")
    assert "Evil link" not in titles(page)
    assert page.locator("a[href^='javascript']").count() == 0


def test_read_state_persists_and_done_message_appears(page, site):
    page.goto(site.url)
    setup(page, amount="1")
    page.click("#reads .tick")
    page.wait_for_function("document.querySelector('#reads .tick').getAttribute('aria-pressed') === 'true'")
    assert page.locator("#done").is_visible()
    assert page.inner_text("#done").startswith("All read. Next pull in")
    page.reload()
    page.wait_for_selector("#view-today:not([hidden])")
    assert page.locator("#reads .read").first.get_attribute("class") == "read is-read"


def test_opening_a_link_marks_it_read(page, site):
    page.goto(site.url)
    setup(page, amount="1")
    with page.context.expect_page() as popup:
        page.click("#reads .read h2 a")
    popup.value.close()
    assert page.locator("#reads .tick").first.get_attribute("aria-pressed") == "true"


def test_show_more_adds_the_next_batch(page, site):
    page.goto(site.url)
    setup(page)
    page.click("#more")
    assert titles(page) == [f"AI read {n}" for n in range(6)]
    assert page.locator("#more").is_hidden()


def test_change_field_and_cancel_keeps_topics(page, site):
    page.goto(site.url)
    setup(page)
    page.click("#edit-topics")
    page.click("#change-field")
    page.wait_for_selector("#view-field:not([hidden])")
    assert page.locator("#field-cancel").is_visible()
    page.click("#field-cancel")
    page.wait_for_selector("#view-today:not([hidden])")
    assert titles(page) == ["AI read 0", "AI read 1", "AI read 2"]


def test_change_topics_and_cancel(page, site):
    page.goto(site.url)
    setup(page)
    page.click("#edit-topics")
    page.wait_for_selector("#view-setup:not([hidden])")
    assert page.inner_text("#setup-save") == "Save topics"
    page.click("#setup-cancel")
    page.wait_for_selector("#view-today:not([hidden])")
    page.click("#edit-topics")
    page.click("label.topic:has-text('AI and coding agents')")
    page.click("label.topic:has-text('DevOps and SRE')")
    page.click("#setup-save")
    page.wait_for_selector("#view-today:not([hidden])")
    assert titles(page) == ["Ops read 0", "Ops read 1"]


def test_empty_topics_offer_everything(page, site):
    page.goto(site.url)
    setup(page, topics=("Career and craft",))
    assert page.locator("#empty").is_visible()
    page.click("#empty-all")
    page.wait_for_selector("#reads .read")  # every field's list is fetched now
    assert len(titles(page)) == 3
    assert page.locator("#notice").is_visible()


def test_one_classic_a_day_in_your_topics(page, site):
    page.goto(site.url)
    setup(page, topics=("AI and coding agents", "Security"))
    assert titles(page) == ["AI read 0", "AI read 1", "Reflections on Trusting Trust"]
    classic = page.locator("#reads .read.classic")
    assert classic.count() == 1
    assert classic.locator(".classic-label").inner_text() == "Classic from 1984"
    assert classic.locator(".signals").inner_text() == "Posted to Hacker News 4 times, 2,000 points in all"
    classic.locator(".tick").click()
    assert classic.get_attribute("class") == "read classic is-read"
    page.click("#more")
    assert titles(page)[-1] == "Reflections on Trusting Trust"
    assert "Bad classic" not in titles(page)
    assert page.errors == []


def test_no_classic_for_one_read_a_day(page, site):
    page.goto(site.url)
    setup(page, topics=("AI and coding agents", "Security"), amount="1")
    assert titles(page) == ["AI read 0"]


def test_reads_without_votes_show_their_summary(page, site):
    page.goto(site.url)
    setup(page, topics=("DevOps and SRE",))
    assert page.locator("#reads .excerpt").first.inner_text() == "What on-call taught us, part 0."
    assert page.locator("#reads .signals").count() == 0


def test_video_shows_watch_time(page, site):
    page.goto(site.url)
    setup(page, topics=("Web and frontend",))
    assert "9 min watch" in page.inner_text("#reads .meta")


def test_reading_time_shows_only_when_measured(page, site):
    page.goto(site.url)
    setup(page, topics=("DevOps and SRE",))
    assert "7 min read" in page.locator("#reads li", has_text="Ops read 0").locator(".meta").inner_text()
    assert "min read" not in page.locator("#reads li", has_text="Ops read 1").locator(".meta").inner_text()


def test_error_state_and_retry(page, site):
    for f in (site.root / "data").glob("*.json"):
        f.unlink()
    page.goto(site.url)
    page.click(".field-pick[data-field='engineering']")
    page.wait_for_selector("#view-error:not([hidden])")
    site.write(make_data())
    page.click("#retry")
    page.wait_for_selector("#view-today:not([hidden])")
    assert len(titles(page)) == 3


def test_late_list_shows_a_notice(page, site):
    site.write(make_data(next_refresh_hours=-5))
    page.goto(site.url)
    setup(page)
    assert "running late" in page.inner_text("#notice")


def test_keyboard_shortcuts(page, site):
    page.goto(site.url)
    setup(page)
    page.keyboard.press("j")
    page.keyboard.press("j")
    page.keyboard.press("x")
    ticks = page.locator("#reads .tick")
    assert ticks.nth(1).get_attribute("aria-pressed") == "true"
    assert ticks.nth(0).get_attribute("aria-pressed") == "false"


def test_storage_blocked_still_works(browser, site):
    ctx = browser.new_context()
    ctx.add_init_script("Object.defineProperty(window, 'localStorage', { get() { throw new Error('blocked'); } });")
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(site.url)
    setup(pg)
    pg.click("#reads .tick")
    assert pg.locator("#reads .tick").first.get_attribute("aria-pressed") == "true"
    assert errors == []
    ctx.close()


def test_mobile_layout_has_no_horizontal_scroll(browser, site):
    ctx = browser.new_context(viewport={"width": 360, "height": 740})
    pg = ctx.new_page()
    pg.goto(site.url)
    setup(pg)
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    ctx.close()


def test_theme_toggle_switches_and_is_remembered(page, site):
    page.goto(site.url)
    setup(page)
    background = lambda: page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert background() == "rgb(255, 255, 255)"
    assert page.inner_text("#theme-toggle") == "Dark"
    page.click("#theme-toggle")
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    assert background() == "rgb(0, 0, 0)"
    assert page.inner_text("#theme-toggle") == "Light"
    page.reload()
    page.wait_for_selector("#view-today:not([hidden])")
    assert background() == "rgb(0, 0, 0)"
    page.click("#theme-toggle")
    assert background() == "rgb(255, 255, 255)"
    assert page.errors == []


def test_dark_system_theme_is_followed_until_the_reader_picks(browser, site):
    ctx = browser.new_context(color_scheme="dark")
    pg = ctx.new_page()
    pg.goto(site.url)
    pg.wait_for_selector("#view-field:not([hidden])")
    assert pg.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)"
    assert pg.inner_text("#theme-toggle") == "Light"
    ctx.close()


def test_a_field_has_its_own_address_and_no_hash(page, site):
    page.goto(site.url)
    setup(page)
    assert page.url == site.url + "engineering/"
    assert page.locator(".mark").get_attribute("href") == site.url
    page.reload()
    page.wait_for_selector("#view-today:not([hidden])")
    page.keyboard.press("Tab")  # the skip link appears on keyboard focus
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "main"
    assert page.url == site.url + "engineering/"  # no "#main"
    assert titles(page) == ["AI read 0", "AI read 1", "AI read 2"]
    link = page.locator("#foot-feed a")
    assert link.inner_text() == "RSS feed" and link.get_attribute("href") == site.url + "engineering/feed.xml"
    assert page.errors == []


def test_a_field_page_opens_straight_to_its_reads(page, site):
    page.goto(site.url + "engineering/")
    page.wait_for_selector("#view-today:not([hidden])")
    assert page.title().endswith("Daily Pull")
    assert titles(page)[:2] == ["AI read 0", "AI read 1"]  # every engineering topic, best first
    assert page.evaluate("localStorage.getItem('dp.prefs.v1')") is None  # nothing saved until you change it
    page.click("#edit-topics")
    assert page.inner_text("#setup-field") == "Software engineer"
    assert page.errors == []


def test_a_field_page_loads_only_its_own_data(browser, site):
    ctx = browser.new_context()
    pg = ctx.new_page()
    seen = []
    pg.on("request", lambda r: seen.append(r.url) if "/data/" in r.url else None)
    pg.goto(site.url + "engineering/")
    pg.wait_for_selector("#view-today:not([hidden])")
    assert seen == [site.url + "data/engineering.json"]
    ctx.close()


def test_changing_field_on_a_field_page_moves_to_that_fields_address(page, site):
    page.goto(site.url + "engineering/")
    page.wait_for_selector("#view-today:not([hidden])")
    page.click("#edit-topics")
    page.click("#change-field")
    page.click(".field-pick[data-field='design']")
    page.wait_for_url(site.url + "design/")
    page.wait_for_selector("#view-today:not([hidden]), #empty")
    assert page.evaluate("JSON.parse(localStorage.getItem('dp.prefs.v1')).field") == "design"


def test_a_shared_field_page_says_what_it_is_once(page, site):
    page.goto(site.url + "engineering/")
    page.wait_for_selector("#view-today:not([hidden])")
    assert page.inner_text("#today-for") == ("A few good reads for software engineers, new every morning. "
                                             "Tick one when you've read it.")
    page.click("#reads .tick")
    page.reload()
    page.wait_for_selector("#view-today:not([hidden])")
    assert page.inner_text("#today-for") == "For software engineers"  # a returning reader is not told again


def test_readers_who_chose_a_field_are_not_told_what_it_is(page, site):
    page.goto(site.url)
    page.click(".field-pick[data-field='engineering']")
    page.wait_for_selector("#view-today:not([hidden])")
    assert page.inner_text("#today-for") == "For software engineers"


def test_reads_without_votes_do_not_claim_to_be_ranked_by_people(page, site):
    page.goto(site.url)
    setup(page, topics=("DevOps and SRE",))
    assert page.inner_text("#foot-sources").startswith("Picked from 80 blogs, journals and magazines, without AI.")


@pytest.mark.parametrize("zone", ["America/Los_Angeles", "Pacific/Kiritimati"])
def test_the_date_is_the_readers_own_and_the_late_notice_names_the_lists(browser, site, zone):
    data = make_data(next_refresh_hours=-5)
    data["date"] = "2026-12-02"
    site.write(data)
    ctx = browser.new_context(timezone_id=zone, locale="en-US")
    pg = ctx.new_page()
    pg.goto(site.url)
    setup(pg)
    local = pg.evaluate("new Date().toLocaleDateString('en-US', {weekday: 'long', month: 'long', day: 'numeric'})")
    weekday, month_day = local.split(", ", 1)
    assert pg.inner_text("#today-date").replace("\u00a0", " ") == f"{weekday}, {month_day}"
    assert pg.inner_text("#notice").startswith("This is the list from Wednesday, December 2.")
    ctx.close()


def test_something_else_asks_to_tick_and_shows_its_error_in_view(browser, site):
    ctx = browser.new_context(viewport={"width": 375, "height": 812})
    pg = ctx.new_page()
    pg.goto(site.url)
    pg.click(".field-pick[data-field='all']")
    assert pg.inner_text("#setup-lede").startswith("Tick the topics you want.")
    pg.click("#setup-save")  # far down the page, under every field's topics
    error = pg.locator("#setup-error")
    assert error.is_visible()
    box = error.bounding_box()
    assert 0 <= box["y"] and box["y"] + box["height"] <= 812
    assert pg.evaluate("document.activeElement.name") == "topic"
    ctx.close()


def test_focus_moves_to_each_views_heading(page, site):
    page.goto(site.url)
    page.wait_for_selector("#view-field:not([hidden])")
    assert page.evaluate("document.activeElement === document.body")  # a page load leaves focus alone
    page.focus(".field-pick[data-field='engineering']")
    page.keyboard.press("Enter")
    page.wait_for_selector("#view-today:not([hidden])")
    assert page.evaluate("document.activeElement.id") == "today-date"
    page.click("#edit-topics")
    assert page.evaluate("document.activeElement.textContent") == "What do you want to read about?"
    page.click("#setup-save")
    page.wait_for_selector("#view-today:not([hidden])")
    assert page.evaluate("document.activeElement.id") == "today-date"
    outline = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    assert outline == "none"
    page.click("#more")
    assert page.evaluate("document.activeElement.textContent") == "AI read 3"  # Show more keeps its own focus


def test_screen_readers_skip_the_separators(page, site):
    page.goto(site.url)
    setup(page)
    meta = page.locator("#reads .meta").first
    assert "|" not in meta.aria_snapshot()
    assert page.evaluate("getComputedStyle(document.querySelector('#reads .meta > span + span'), '::before').content") \
        == '"|" / ""'


def test_the_tick_keeps_its_name_and_says_what_a_click_does(page, site):
    page.goto(site.url)
    setup(page, amount="1")
    tick = page.locator("#reads .tick").first
    assert tick.get_attribute("aria-label") == "Read: AI read 0"
    assert tick.get_attribute("title") == "Mark as read"
    tick.click()
    assert tick.get_attribute("aria-label") == "Read: AI read 0"
    assert tick.get_attribute("aria-pressed") == "true"
    assert tick.get_attribute("title") == "Mark as unread"


def test_the_footer_waits_for_the_list_so_nothing_jumps(browser, site):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    held = []
    pg.route("**/data/engineering.json", lambda route: held.append(route))
    pg.goto(site.url + "engineering/")
    pg.wait_for_function("document.querySelectorAll('#view-loading:not([hidden])').length === 1")
    pg.wait_for_timeout(100)
    assert pg.locator("#foot").is_hidden()
    assert pg.locator("#keys").is_hidden()
    held[0].continue_()
    pg.wait_for_selector("#view-today:not([hidden])")
    assert pg.locator("#foot").is_visible()
    shift = pg.evaluate("""() => new Promise((done) => {
      let total = 0;
      new PerformanceObserver((list) => {
        for (const e of list.getEntries()) if (!e.hadRecentInput) total += e.value;
      }).observe({ type: "layout-shift", buffered: true });
      setTimeout(() => done(total), 200);
    })""")
    assert shift < 0.01
    ctx.close()


def unfold_ics(raw: bytes) -> list[str]:
    """Check the wire format of an iCalendar file (RFC 5545 section 3.1) and return its content lines."""
    assert raw.endswith(b"\r\n")
    assert raw.count(b"\n") == raw.count(b"\r\n") and raw.count(b"\r") == raw.count(b"\r\n")  # CRLF only
    physical = raw[:-2].split(b"\r\n")
    assert all(len(line) <= 75 for line in physical), [line for line in physical if len(line) > 75]
    return raw.decode("utf-8").replace("\r\n ", "").split("\r\n")[:-1]


def test_remind_me_every_day_makes_a_daily_calendar_event(page, site):
    page.goto(site.url)
    page.click(".field-pick[data-field='medicine']")
    page.wait_for_selector("#view-today:not([hidden])")
    assert page.locator("#remind").is_visible()
    page.click("#remind summary")
    page.fill("#remind-time", "07:30")
    with page.expect_download() as download:
        page.click("#remind-get")
    assert download.value.suggested_filename == "daily-pull-reminder.ics"
    raw = Path(download.value.path()).read_bytes()
    assert b"\r\n " in raw  # the long description is folded
    lines = unfold_ics(raw)
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-1] == "END:VCALENDAR"
    assert lines.count("BEGIN:VEVENT") == 1 and lines.count("END:VEVENT") == 1
    event = lines[lines.index("BEGIN:VEVENT") + 1:lines.index("BEGIN:VALARM")]
    props = dict(line.split(":", 1) for line in event)
    assert "VERSION:2.0" in lines and any(line.startswith("PRODID:") for line in lines)
    assert re.fullmatch(r"[0-9a-f-]{32,36}", props["UID"])
    assert re.fullmatch(r"\d{8}T\d{6}Z", props["DTSTAMP"])  # UTC
    assert re.fullmatch(r"\d{8}T073000", props["DTSTART"])  # floating: no Z, no TZID
    assert props["RRULE"] == "FREQ=DAILY"
    assert props["SUMMARY"] == "Daily Pull: today's reads"
    assert props["URL"] == site.url + "medicine/"
    assert props["DESCRIPTION"] == ("A few good reads for doctors\\, nurses and med students\\, new every morning: "
                                    + site.url + "medicine/")
    assert "TRIGGER:PT0S" in lines
    assert page.locator("#remind-done").is_visible()

    with page.expect_download() as again:
        page.click("#remind-get")
    second = dict(line.split(":", 1) for line in unfold_ics(Path(again.value.path()).read_bytes())
                  if line.startswith("UID:"))
    assert second["UID"] != props["UID"]
    assert page.errors == []


def test_remind_shows_only_with_the_list(page, site):
    page.goto(site.url)
    page.wait_for_selector("#view-field:not([hidden])")
    assert page.locator("#remind").is_hidden()


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def test_the_site_installs_to_a_home_screen(page, site):
    page.goto(site.url + "design/")  # a field page finds the one manifest at the site root
    page.wait_for_selector("#view-today:not([hidden]), #empty")
    href = page.evaluate("document.querySelector('link[rel=manifest]').href")
    assert href == site.url + "manifest.webmanifest"
    manifest = page.request.get(href).json()
    assert manifest["name"] == manifest["short_name"] == publish.SITE_NAME
    assert manifest["start_url"] == "./" and manifest["display"] == "standalone"
    assert manifest["theme_color"] == manifest["background_color"] == "#FFFFFF"
    for icon in manifest["icons"]:
        width, height = png_size(site.root / icon["src"])
        assert icon["sizes"] == f"{width}x{height}" and icon["type"] == "image/png"
    assert {i.get("purpose", "any") for i in manifest["icons"]} == {"any", "maskable"}
    touch = page.evaluate("document.querySelector('link[rel=apple-touch-icon]').href")
    assert touch == site.url + "assets/icons/apple-touch-icon.png"
    assert png_size(site.root / "assets/icons/apple-touch-icon.png") == (180, 180)


def test_the_browser_bar_follows_the_theme_the_reader_picks(page, site):
    page.goto(site.url)
    page.wait_for_selector("#view-field:not([hidden])")
    colors = lambda: page.eval_on_selector_all("meta[name=theme-color]", "ms => ms.map((m) => m.content)")
    assert colors() == ["#FFFFFF", "#000000"]  # light and dark, from the system
    page.click("#theme-toggle")
    assert colors() == ["#000000", "#000000"]
    page.reload()
    page.wait_for_selector("#view-field:not([hidden])")
    assert colors() == ["#000000", "#000000"]


def test_reading_on_a_shared_field_page_remembers_the_field(page, site):
    page.goto(site.url + "engineering/")
    page.wait_for_selector("#view-today:not([hidden])")
    page.click("#reads .tick")
    prefs = page.evaluate("JSON.parse(localStorage.getItem('dp.prefs.v1'))")
    assert prefs == {"field": "engineering", "topics": list(TOPICS), "count": 3}
    page.goto(site.url)
    page.wait_for_selector("#view-today:not([hidden])")
    assert page.url == site.url + "engineering/"


def test_reading_another_field_never_replaces_saved_topics(page, site):
    page.goto(site.url)
    setup(page, field="design", topics=("Typography",))
    saved = page.evaluate("localStorage.getItem('dp.prefs.v1')")
    page.goto(site.url + "engineering/")
    page.wait_for_selector("#view-today:not([hidden])")
    page.click("#reads .tick")
    assert page.evaluate("localStorage.getItem('dp.prefs.v1')") == saved


def test_each_field_is_a_real_link_to_its_page(page, site):
    page.goto(site.url)
    page.wait_for_selector("#view-field:not([hidden])")
    links = page.locator("#field-list a.field-pick")
    assert links.count() == 13
    assert links.first.get_attribute("href") == site.url + "engineering/"
    assert page.locator("#field-list button.field-pick[data-field='all']").count() == 1
    with page.context.expect_page() as tab:
        page.click(".field-pick[data-field='design']", modifiers=["ControlOrMeta"])
    tab.value.wait_for_load_state()
    assert tab.value.url == site.url + "design/"
    tab.value.close()
    assert page.locator("#view-field").is_visible()  # this page stays where it was
    assert page.evaluate("localStorage.getItem('dp.prefs.v1')") is None


def test_summaries_stop_after_three_lines_on_phones(browser, site):
    ctx = browser.new_context(viewport={"width": 375, "height": 812})
    pg = ctx.new_page()
    pg.goto(site.url)
    setup(pg, topics=("DevOps and SRE",))
    clamp = "getComputedStyle(document.querySelector('#reads .excerpt')).webkitLineClamp"
    assert pg.evaluate(clamp) == "3"
    pg.set_viewport_size({"width": 1100, "height": 900})
    assert pg.evaluate(clamp) == "none"  # wide screens show the whole summary
    ctx.close()
