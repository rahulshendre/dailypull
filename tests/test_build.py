import datetime as dt
import json
import re
import time
from pathlib import Path

import pytest

from pipeline import build, classics, config, length, publish, sources
from pipeline.fields import FIELDS

ROOT = Path(__file__).resolve().parent.parent
WORDS = ["Kubernetes upgrade", "Postgres vacuum", "LLM agents", "Linux kernel", "Rust compiler",
         "Ransomware gang", "CSS layout", "Incident postmortem", "Open source license", "Career growth"]
SOURCES = ["Hacker News", "Lobsters"]


def fake_items(n=200):
    out = []
    for i in range(n):
        # Voting sites link many sites: one site per story, as on a real front page.
        out.append(sources.candidate(SOURCES[i % 2], f"{WORDS[i % len(WORDS)]} story {i}",
                                     f"https://site{i}.example.com/story/{i}", points=10 + i,
                                     published=time.time() - 3600))
    return out


def fake_classics():
    hits = [{"objectID": str(n), "title": f"{w} classic essay ({2000 + n})", "url": f"https://old.example/{n}",
             "points": 1000 - n, "created_at_i": 1_600_000_000} for n, w in enumerate(WORDS)]
    return classics.parse_hits(hits, this_year=2026)


@pytest.fixture
def fake_sources(monkeypatch):
    items = fake_items()

    async def gather_all():
        return [dict(i, votes=dict(i["votes"]), places=list(i["places"])) for i in items], \
            {"Hacker News": f"ok {len(items)}", "Lobsters": "error HTTPStatusError"}

    async def gather_classics():
        return fake_classics(), {"Hacker News classics": "ok 10"}

    async def measure(links):
        # Pretend only the first link could be measured.
        return {links[0]["url"]: 4} if links else {}

    monkeypatch.setattr(sources, "gather_all", gather_all)
    monkeypatch.setattr(classics, "gather", gather_classics)
    monkeypatch.setattr(length, "measure", measure)
    return items


def test_build_writes_valid_page_data(tmp_path, fake_sources):
    out, history = tmp_path / "data", tmp_path / "history.json"
    assert build.main(["--out", str(out), "--history", str(history)]) == 0

    doc = json.loads((out / "today.json").read_text())
    assert doc["version"] == 2
    assert doc["source_count"] == 2
    assert doc["topics"] == config.TOPICS
    assert [f["id"] for f in doc["fields"]] == [f["id"] for f in FIELDS]
    assert all(set(f["topics"]) <= set(config.TOPICS) for f in doc["fields"])
    # Every fake story has votes, so every field with picks is fully ranked by people.
    share = {f["id"]: f["human_share"] for f in doc["fields"]}
    assert share["engineering"] == 1.0 and set(share.values()) <= {0.0, 1.0}
    assert 10 <= len(doc["picks"]) <= config.MAX_PICKS
    scores = [p["score"] for p in doc["picks"]]
    assert scores == sorted(scores, reverse=True)
    # Reading time only where it was measured, never a default.
    assert doc["picks"][0]["minutes"] == 4
    assert all(p["minutes"] is None for p in doc["picks"][1:])
    assert all(c["minutes"] is None for c in doc["classics"])
    for p in doc["picks"]:
        assert re.fullmatch(r"https://site(\d+)\.example\.com/story/\1", p["url"])
        assert p["domain"] == p["url"].split("/")[2]
        assert set(p["topics"]) <= set(config.TOPICS)
        assert p["signals"] and p["signals"][0].endswith(("on Hacker News", "on Lobsters"))
    assert dt.datetime.fromisoformat(doc["next_refresh_at"].replace("Z", "+00:00")) > \
        dt.datetime.fromisoformat(doc["generated_at"].replace("Z", "+00:00"))

    assert 1 <= len(doc["classics"]) <= len(FIELDS)  # one a day per field
    for c in doc["classics"]:
        assert c["url"].startswith("https://old.example/") and c["year"] < 2026
        assert c["topics"] and len({config.FIELD_OF[t] for t in c["topics"]}) == 1
        assert "classic essay" in c["title"] and "(" not in c["title"]

    saved = json.loads(history.read_text())
    assert len(saved["shown"]) == len(doc["picks"])
    assert len(saved["classics"]) == len(doc["classics"])

    # A rerun on the same day gives the same list.
    assert build.main(["--out", str(out), "--history", str(history)]) == 0
    rerun = json.loads((out / "today.json").read_text())
    assert [p["url"] for p in rerun["picks"]] == [p["url"] for p in doc["picks"]]

    # The next day the same links and classics are not picked again.
    yesterday = (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)).isoformat()
    history.write_text(json.dumps({key: {u: yesterday for u in seen} for key, seen in saved.items()}))
    assert build.main(["--out", str(out), "--history", str(history)]) == 0
    second = json.loads((out / "today.json").read_text())
    assert not {p["url"] for p in second["picks"]} & {p["url"] for p in doc["picks"]}
    assert not {c["url"] for c in second["classics"]} & {c["url"] for c in doc["classics"]}


def test_human_share_is_the_part_of_a_field_people_vouched_for():
    def sel(source, topic, points=0, editors=()):
        c = sources.candidate(source, "A title", f"https://{topic}.example.com/x", points=points, editors=editors)
        return {"cand": c, "topics": [topic], "score": 5.0}

    selected = [sel("Hacker News", "ai", points=200), sel("Some blog", "web"),
                sel("Some blog", "backend", editors=["Postgres Weekly"]), sel("Some blog", "markets")]
    field = {f["id"]: f for f in FIELDS}
    assert build.human_share(selected, field["engineering"]) == 0.67
    assert build.human_share(selected, field["finance"]) == 0.0
    assert build.human_share(selected, field["film"]) == 0.0  # no picks at all


def test_build_refuses_to_publish_when_sources_are_broken(tmp_path, fake_sources, monkeypatch):
    async def gather_all():
        return fake_items(5), {"Hacker News": "ok 5"}

    monkeypatch.setattr(sources, "gather_all", gather_all)
    out = tmp_path / "data"
    assert build.main(["--out", str(out), "--history", str(tmp_path / "h.json")]) == 2
    assert not (out / "today.json").exists()


def test_build_warns_about_an_empty_daily_source_but_still_publishes(tmp_path, fake_sources, caplog):
    out = tmp_path / "data"
    assert build.main(["--out", str(out), "--history", str(tmp_path / "h.json")]) == 0
    assert (out / "today.json").exists()
    warned = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert warned == ["Lobsters returned no items (error HTTPStatusError)"]


def test_build_publishes_a_health_report_and_carries_it_forward(tmp_path, fake_sources):
    out, previous = tmp_path / "data", tmp_path / "live-health.json"
    args = ["--out", str(out), "--history", str(tmp_path / "h.json"), "--previous-health", str(previous)]
    assert build.main(args) == 0  # the first run: no live report yet
    report = json.loads((out / "health.json").read_text())
    assert report["groups"]["votes"] == {"sources": 2, "ok": 1, "failed": 1, "items": len(fake_items())}
    assert report["failed"] == [{"name": "Lobsters", "status": "error HTTPStatusError",
                                 "since": dt.datetime.now(dt.timezone.utc).date().isoformat()}]
    assert report["warnings"] == ["Lobsters returned no items (error HTTPStatusError)"]

    previous.write_text(json.dumps({**report, "tracking_since": "2026-01-01",
                                    "failed": [{**report["failed"][0], "since": "2026-11-01"}]}))
    assert build.main(args) == 0
    report = json.loads((out / "health.json").read_text())
    assert report["tracking_since"] == "2026-01-01" and report["failed"][0]["since"] == "2026-11-01"


def test_build_works_when_classics_fail(tmp_path, fake_sources, monkeypatch):
    async def broken():
        return [], {"Hacker News classics": "error no results"}

    monkeypatch.setattr(classics, "gather", broken)
    out = tmp_path / "data"
    assert build.main(["--out", str(out), "--history", str(tmp_path / "h.json")]) == 0
    assert json.loads((out / "today.json").read_text())["classics"] == []


def test_old_history_files_still_load(tmp_path):
    path = tmp_path / "h.json"
    path.write_text(json.dumps({"shown": {"https://a.example": "2026-11-20"}}))
    assert build.load_history(path) == {"shown": {"https://a.example": "2026-11-20"}, "classics": {}}
    path.write_text("[1, 2]")
    assert build.load_history(path) == {"shown": {}, "classics": {}}


def test_each_field_gets_its_own_data_page_and_feed(tmp_path, fake_sources):
    import xml.etree.ElementTree as ET
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text((ROOT / "site" / "index.html").read_text())
    assert build.main(["--out", str(site / "data"), "--history", str(tmp_path / "h.json"), "--site", str(site)]) == 0
    doc = json.loads((site / "data" / "today.json").read_text())

    eng = json.loads((site / "data" / "engineering.json").read_text())
    assert eng["field"] == "engineering" and eng["date"] == doc["date"]
    assert eng["picks"] and all(set(p["topics"]) & set(FIELDS[0]["topics"]) for p in eng["picks"])
    design = json.loads((site / "data" / "design.json").read_text())
    assert design["picks"] == [] and "topics" not in design  # nothing in the fake data is about design

    page = (site / "design" / "index.html").read_text()
    assert '<html lang="en" data-field="design">' in page
    assert '<base href="../">' in page and "base-uri 'self'" in page
    assert "<title>Daily Pull for designers</title>" in page
    assert '<meta property="og:title" content="Daily Pull for designers">' in page
    assert 'href="design/feed.xml"' in page

    channel = ET.parse(site / "engineering" / "feed.xml").getroot().find("channel")
    assert channel.findtext("title") == "Daily Pull for software engineers"
    assert channel.findtext("link") == config.SITE_URL + "engineering/"
    items = channel.findall("item")
    assert 1 <= len(items) <= publish.FEED_ITEMS + 1
    assert re.fullmatch(r"https://site\d+\.example\.com/story/\d+", items[0].findtext("link"))
    assert items[0].findtext("guid") == items[0].findtext("link")
    assert ET.parse(site / "feed.xml").getroot().find("channel").findtext("title") == "Daily Pull"


def test_page_template_must_have_every_slot():
    with pytest.raises(ValueError):
        publish.render_page("<html><head></head></html>", FIELDS[0])


def test_rerun_on_the_same_day_replaces_that_days_list(tmp_path):
    path = tmp_path / "h.json"
    path.write_text(json.dumps({"shown": {"https://a.example": "2026-11-25", "https://b.example": "2026-11-26"},
                                "classics": {"https://c.example": "2026-11-26"}}))
    assert build.load_history(path, dt.date(2026, 11, 26)) == {"shown": {"https://a.example": "2026-11-25"},
                                                                "classics": {}}


def test_next_refresh_is_next_first_try_utc():
    utc = dt.timezone.utc
    assert build.next_refresh(dt.datetime(2026, 11, 25, 19, 0, tzinfo=utc)) == dt.datetime(2026, 11, 26, 0, 17, tzinfo=utc)
    assert build.next_refresh(dt.datetime(2026, 11, 26, 0, 10, tzinfo=utc)) == dt.datetime(2026, 11, 26, 0, 17, tzinfo=utc)


def test_refresh_time_matches_the_first_scheduled_try():
    workflow = (Path(__file__).parent.parent / ".github" / "workflows" / "daily.yml").read_text()
    minute, hours = re.search(r'cron: "(\d+) (\S+) \* \* \*"', workflow).groups()
    first_hour = 0 if hours.startswith("*") else int(hours.split(",")[0].split("/")[0])
    assert (first_hour, int(minute)) == config.REFRESH_UTC


def test_history_drops_old_entries(tmp_path):
    path = tmp_path / "h.json"
    today = dt.date(2026, 11, 26)
    history = {"shown": {"https://old.example": "2026-10-01", "https://recent.example": "2026-11-20"},
               "classics": {"https://classic.example": "2024-01-01"}}
    build.save_history(path, history, ["https://new.example/"], ["https://another.example/"], today)
    saved = json.loads(path.read_text())
    assert set(saved["shown"]) == {"https://recent.example", "https://new.example"}
    assert set(saved["classics"]) == {"https://classic.example", "https://another.example"}


def test_frontend_fields_match_pipeline():
    js = (ROOT / "site" / "assets" / "app.js").read_text()
    block = re.search(r"/\* fields:start \*/(.*?)/\* fields:end \*/", js, re.S).group(1)
    assert json.loads(block) == [{k: f[k] for k in ("id", "label", "audience", "note", "topics")} for f in FIELDS]


def test_fields_are_well_formed():
    assert sum(len(f["topics"]) for f in FIELDS) == len(config.TOPICS)  # topic ids unique across fields
    assert len({f["id"] for f in FIELDS}) == len(FIELDS)
    for f in FIELDS:
        assert f["label"] and f["note"] and len(f["topics"]) >= 3, f["id"]
        assert set(f["keywords"]) == set(f["topics"]), f["id"]
        assert len(f["feeds"]) >= 8, f["id"]
        for topics in f["tildes"].values():
            assert set(topics) <= set(config.TOPICS), f["id"]


def test_excerpt_drops_links_boilerplate_and_newsletter_intros():
    art = lambda text: {"text": text, "kind": "article"}
    assert build.excerpt(art("https://archive.ph/pcUgy")) == ""
    assert build.excerpt(art("Too short to help.")) == ""
    assert build.excerpt(art("Why the liveness probe killed every pod at once. Continue reading on Stackademic »")) \
        == "Why the liveness probe killed every pod at once."
    out = build.excerpt(art("word " * 100))
    assert out.endswith("…") and len(out) <= 201 and not out.endswith(" …")
    assert build.excerpt({"text": "#812 November 24 Read on the Web JavaScript Weekly news and more", "kind": "newsletter"}) == ""
