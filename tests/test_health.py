from pipeline import config, health

EDITOR = config.EDITORS[0][0]
MASTODON = f"Mastodon {config.MASTODON_INSTANCES[0]}"


def healthy_status():
    status = {name: "ok 20" for name in health.busy_sources()}
    status.update({f"Tildes ~{g}": "ok 0" for g in config.TILDES_GROUPS})
    status["Tildes ~games"] = "ok 3"
    status["Some quiet blog"] = "ok 0"
    status["Reddit"] = "skipped (set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET to enable)"
    return status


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
