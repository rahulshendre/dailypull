import datetime as dt
import json

import httpx

from pipeline import config, health, sources

EDITOR = config.EDITORS[0][0]
MASTODON = f"Mastodon {config.MASTODON_INSTANCES[0]}"
NOW = dt.datetime(2026, 12, 3, 0, 20, tzinfo=dt.timezone.utc)
FEED, FEED_URL = config.FEEDS[0][0], config.FEEDS[0][1]
OTHER_FEED, OTHER_URL = config.FEEDS[1][0], config.FEEDS[1][1]


def healthy_status():
    status = {name: "ok 20" for name in health.busy_sources()}
    status.update({f"Tildes ~{g}": "ok 0" for g in config.TILDES_GROUPS})
    status["Tildes ~games"] = "ok 3"
    status["Some quiet blog"] = "ok 0"
    status["Reddit"] = "skipped (set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET to enable)"
    return status


def post(source, day, hour=8):
    stamp = dt.datetime(*day, hour, tzinfo=dt.timezone.utc).timestamp()
    return sources.candidate(source, f"A post from {source}", f"https://example.com/{source}/{day}", published=stamp)


# ---------- warnings ----------

def test_a_normal_day_has_no_warnings():
    # Quiet blogs and quiet Tildes groups are normal, and so is a skipped Reddit.
    assert health.warnings(healthy_status()) == []


def test_daily_sources_that_return_nothing_are_warned_about():
    status = healthy_status()
    status.update({"Hacker News": "ok 0", "GitHub Trending": "error HTTP 429", EDITOR: "ok 0",
                   MASTODON: "error ConnectTimeout", "Hacker News classics": "error no results"})
    assert health.warnings(status) == [
        "Hacker News returned no items (ok 0)",
        "GitHub Trending returned no items (error HTTP 429)",
        "Hacker News classics returned no items (error no results)",
        f"{MASTODON} returned no items (error ConnectTimeout)",
        f"{EDITOR} returned no items (ok 0)",
    ]


def test_tildes_is_warned_about_only_when_every_group_is_empty():
    status = healthy_status()
    status["Tildes ~games"] = "ok 0"
    status["Tildes ~science"] = "error HTTP 429"
    assert health.warnings(status) == [
        f"Tildes returned no items from any of its {len(config.TILDES_GROUPS)} groups"]


def test_sources_missing_from_the_status_are_not_warned_about():
    assert health.warnings({"Hacker News": "ok 5"}) == []


def test_item_count():
    assert health.item_count("ok 12") == 12
    assert health.item_count("ok 6084 (2 of 60 searches failed)") == 6084
    assert health.item_count("error HTTP 500") is None
    assert health.item_count("skipped (no keys)") is None


def test_warnings_become_annotations_on_github_actions(capsys, caplog):
    health.report(["Lobsters returned no items (ok 0)", "100% gone\nnext"], env={"GITHUB_ACTIONS": "true"})
    out = capsys.readouterr().out.splitlines()
    assert out == ["::warning title=Source returned nothing::Lobsters returned no items (ok 0)",
                   "::warning title=Source returned nothing::100%25 gone%0Anext"]
    assert "Lobsters returned no items (ok 0)" in caplog.text

    health.report(["Lobsters returned no items (ok 0)"], env={})
    assert capsys.readouterr().out == ""  # a local run only logs


# ---------- data/health.json ----------

def test_first_report_counts_groups_and_lists_failures():
    status = healthy_status()
    status.update({FEED: "ok 2", OTHER_FEED: "error HTTP 403", "Tildes ~games": "error HTTP 429"})
    items = [post(FEED, (2026, 12, 1)), post(FEED, (2026, 12, 2)), post(EDITOR, (2026, 11, 28))]
    report = health.build_report(status, items, NOW)

    assert report["version"] == 1 and report["generated_at"] == "2026-12-03T00:20:00Z"
    assert list(report["groups"]) == ["votes", "tildes", "editors", "feeds", "classics", "other"]
    assert report["groups"]["feeds"] == {"sources": 2, "ok": 1, "failed": 1, "items": 2}
    assert report["groups"]["votes"]["ok"] == 4 + len(config.MASTODON_INSTANCES)  # a skipped Reddit is not counted
    groups = len(config.TILDES_GROUPS)
    assert report["groups"]["tildes"] == {"sources": groups, "ok": groups - 1, "failed": 1, "items": 0}
    assert report["groups"]["other"]["sources"] == 1  # "Some quiet blog" is not a configured source
    assert report["failed"] == [
        {"name": OTHER_FEED, "status": "error HTTP 403", "since": "2026-12-03", "url": OTHER_URL},
        {"name": "Tildes ~games", "status": "error HTTP 429", "since": "2026-12-03"},
    ]
    assert report["warnings"] == [f"Tildes returned no items from any of its {groups} groups"]
    assert report["tracking_since"] == "2026-12-03"
    assert report["last_post"] == {"2026-12-02": [FEED], "2026-11-28": [EDITOR]}
    tracked = {s[0] for s in config.FEEDS} | {s[0] for s in config.EDITORS}
    assert OTHER_FEED in report["no_post_seen"] and FEED not in report["no_post_seen"]
    assert len(report["no_post_seen"]) == len(tracked) - 2


def test_report_carries_history_forward_from_the_previous_one():
    previous = {
        "version": 1, "tracking_since": "2026-11-01",
        "failed": [{"name": OTHER_FEED, "status": "error HTTP 403", "since": "2026-11-20"},
                   {"name": FEED, "status": "error ConnectTimeout", "since": "2026-12-01"}],
        "last_post": {"2026-11-30": [FEED, "A feed that was removed"], "2026-10-02": [OTHER_FEED]},
    }
    status = {FEED: "ok 1", OTHER_FEED: "error HTTP 403", EDITOR: "error HTTP 500"}
    report = health.build_report(status, [post(FEED, (2026, 12, 2))], NOW, previous)

    # Still failing: the first day of the streak stays. Recovered: gone from the list.
    assert [(f["name"], f["since"]) for f in report["failed"]] == [(OTHER_FEED, "2026-11-20"),
                                                                   (EDITOR, "2026-12-03")]
    assert report["tracking_since"] == "2026-11-01"
    # A newer post moves a feed up, a quiet one keeps its old day, and removed feeds are dropped.
    assert report["last_post"] == {"2026-12-02": [FEED], "2026-10-02": [OTHER_FEED]}


def test_a_post_dated_in_the_future_counts_as_today():
    report = health.build_report({FEED: "ok 1"}, [post(FEED, (2027, 1, 1))], NOW)
    assert report["last_post"] == {"2026-12-03": [FEED]}


def test_broken_parts_of_the_previous_report_are_ignored():
    bad = {"version": 1, "tracking_since": "soon", "failed": ["x", {"name": FEED, "since": None}],
           "last_post": {"yesterday": [FEED], "2026-11-30": "not a list"}}
    report = health.build_report({FEED: "error HTTP 500"}, [], NOW, bad)
    assert report["failed"][0]["since"] == "2026-12-03"
    assert report["tracking_since"] == "2026-12-03" and report["last_post"] == {}

    wrong_types = {"version": 1, "failed": 3, "last_post": ["2026-11-30"], "tracking_since": None}
    report = health.build_report({FEED: "error HTTP 500"}, [], NOW, wrong_types)
    assert report["failed"][0]["since"] == "2026-12-03" and report["last_post"] == {}


def test_load_previous_from_a_file(tmp_path):
    path = tmp_path / "health.json"
    assert health.load_previous(None) == {}
    assert health.load_previous(str(path)) == {}  # the first run: nothing yet
    path.write_text("{not json")
    assert health.load_previous(str(path)) == {}
    path.write_text(json.dumps({"version": 99}))
    assert health.load_previous(str(path)) == {}  # a newer format is not guessed at
    path.write_text(json.dumps({"version": 1, "tracking_since": "2026-11-01"}))
    assert health.load_previous(str(path))["tracking_since"] == "2026-11-01"


def test_load_previous_from_the_live_site():
    def live(request):
        assert request.url.params.get("t")  # a fresh copy, not one the CDN cached
        return httpx.Response(200, json={"version": 1, "tracking_since": "2026-11-01"})

    def down(request):
        raise httpx.ConnectError("no route", request=request)

    url = "https://example.github.io/dailypull/data/health.json"
    assert health.load_previous(url, transport=httpx.MockTransport(live))["tracking_since"] == "2026-11-01"
    assert health.load_previous(url, transport=httpx.MockTransport(lambda r: httpx.Response(404))) == {}
    assert health.load_previous(url, transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<html>"))) == {}
    assert health.load_previous(url, transport=httpx.MockTransport(down)) == {}


def test_report_stays_small_after_years_of_history():
    # Every feed and editor tracked: most posted this week, a third went quiet each on a
    # different day over the years, and 40 feeds are failing.
    names = sorted({s[0] for s in config.FEEDS} | {s[0] for s in config.EDITORS})
    previous = {"version": 1, "tracking_since": "2024-01-01", "last_post": {}}
    for i, name in enumerate(names):
        days = i % 3 if i % 3 else 7 + i
        previous["last_post"].setdefault((NOW.date() - dt.timedelta(days=days)).isoformat(), []).append(name)
    status = {sources.status_key(s[0], s[1]): "ok 3" for s in config.FEEDS}
    for spec in config.FEEDS[:40]:
        status[sources.status_key(spec[0], spec[1])] = "error ConnectTimeout"
    status.update(healthy_status())
    report = health.build_report(status, [], NOW, previous)
    assert len(report["failed"]) == 40 and len(report["last_post"]) > 250
    assert len(json.dumps(report, ensure_ascii=False, separators=(",", ":"))) < 30_000
