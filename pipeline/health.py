"""Source health: make broken sources visible without ever failing the build for them.

A source that changes its format often still answers 200 and returns nothing, so its status
says "ok 0" instead of an error. For sources that have items every day, that is a warning.

Each build also publishes data/health.json:

- groups: per kind of source, how many answered, how many failed and how many items came in.
- warnings: the daily sources that returned nothing.
- failed: every source that failed, with its feed URL, the error and the first day of the
  current run of failures. One bad day is noise; a feed failing for weeks is dead.
- last_post: for each feed and editor, the last day it published something, as
  {day: [names]}, newest day first. no_post_seen lists the ones with nothing since tracking_since.

Feeds only hand over posts from the last few days, so the history comes from the previous
report, read back from the live site at the start of the build.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import time
from pathlib import Path

import httpx

from . import config, sources

log = logging.getLogger("dailypull")

VERSION = 1
DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
GROUP_ORDER = ["votes", "tildes", "editors", "feeds", "classics", "other"]

# Sources with items every day: zero from one of them means a format change or a block, not a
# quiet day. Tildes groups are judged together, since a small group is often quiet for days.
ALWAYS_BUSY = ["Hacker News", "Lobsters", "DEV", "GitHub Trending", "Hacker News classics"]


def busy_sources() -> list[str]:
    return (ALWAYS_BUSY + [f"Mastodon {i}" for i in config.MASTODON_INSTANCES]
            + [spec[0] for spec in config.EDITORS])


def item_count(state: str) -> int | None:
    """Items in a status line: "ok 12" is 12. An error or a skipped source is None."""
    m = re.match(r"ok (\d+)", state or "")
    return int(m.group(1)) if m else None


def warnings(status: dict) -> list[str]:
    """One line for each daily source that returned nothing this run."""
    out = [f"{name} returned no items ({status[name]})"
           for name in busy_sources() if name in status and not item_count(status[name])]
    tildes = [state for name, state in status.items() if name.startswith("Tildes ~")]
    if tildes and not sum(item_count(state) or 0 for state in tildes):
        out.append(f"Tildes returned no items from any of its {len(tildes)} groups")
    return out


def report(found: list[str], env: dict | None = None) -> None:
    """Log each warning. On GitHub Actions also print it as an annotation, which shows on the
    run's summary page instead of only deep in the log."""
    env = os.environ if env is None else env
    for line in found:
        log.warning(line)
        if env.get("GITHUB_ACTIONS") == "true":
            text = line.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            print(f"::warning title=Source returned nothing::{text}", flush=True)


# ---------- data/health.json ----------

def source_map() -> dict[str, tuple[str, str | None]]:
    """Each status key -> (its group, the feed URL to show when it fails)."""
    out = {name: ("votes", None) for name in ("Hacker News", "Lobsters", "DEV", "GitHub Trending", "Reddit")}
    out.update({f"Mastodon {i}": ("votes", None) for i in config.MASTODON_INSTANCES})
    out.update({f"Tildes ~{g}": ("tildes", None) for g in config.TILDES_GROUPS})
    out.update({spec[0]: ("editors", spec[1]) for spec in config.EDITORS})
    out.update({sources.status_key(spec[0], spec[1]): ("feeds", spec[1]) for spec in config.FEEDS})
    out["Hacker News classics"] = ("classics", None)
    return out


def load_previous(source: str | None, transport: httpx.BaseTransport | None = None) -> dict:
    """The last published report, from a URL (the live site) or a file. A missing, broken or
    older-format report counts as none, which is also what the first run sees."""
    if not source:
        return {}
    try:
        if source.startswith(("http://", "https://")):
            with httpx.Client(headers={"User-Agent": sources.USER_AGENT}, timeout=20, follow_redirects=True,
                              transport=transport) as client:
                resp = client.get(source, params={"t": int(time.time())})  # skip stale CDN copies
                resp.raise_for_status()
                data = resp.json()
        else:
            data = json.loads(Path(source).read_text())
    except (httpx.HTTPError, OSError, ValueError) as exc:
        why = f"HTTP {exc.response.status_code}" if isinstance(exc, httpx.HTTPStatusError) else type(exc).__name__
        log.info("no earlier health report at %s (%s), starting fresh", source, why)
        return {}
    if not isinstance(data, dict) or data.get("version") != VERSION:
        return {}
    return data


def _days(previous: dict) -> dict[str, str]:
    """name -> last post day, from the previous report."""
    known = {}
    last_post = previous.get("last_post")
    for day, names in (last_post.items() if isinstance(last_post, dict) else []):
        if DAY_RE.fullmatch(str(day)) and isinstance(names, list):
            known.update({str(n): day for n in names})
    return known


def build_report(status: dict, items: list[dict], now: dt.datetime, previous: dict | None = None) -> dict:
    """The health report for this run. `items` are the raw candidates, used for the newest post
    of each feed and editor; `previous` is the last published report, or empty."""
    previous = previous or {}
    today = now.date().isoformat()
    where = source_map()

    since = {}
    failed_before = previous.get("failed")
    for entry in failed_before if isinstance(failed_before, list) else []:
        if isinstance(entry, dict) and DAY_RE.fullmatch(str(entry.get("since"))):
            since[entry.get("name")] = entry["since"]
    groups: dict[str, dict] = {}
    failed = []
    for name, state in sorted(status.items()):
        if state.startswith("skipped"):
            continue
        group, url = where.get(name, ("other", None))
        counts = groups.setdefault(group, {"sources": 0, "ok": 0, "failed": 0, "items": 0})
        counts["sources"] += 1
        n = item_count(state)
        if n is None:
            counts["failed"] += 1
            entry = {"name": name, "status": state, "since": min(since.get(name, today), today)}
            if url:
                entry["url"] = url
            failed.append(entry)
        else:
            counts["ok"] += 1
            counts["items"] += n
    failed.sort(key=lambda e: (e["since"], e["name"].lower()))  # the longest failing first

    tracked = {spec[0] for spec in config.FEEDS} | {spec[0] for spec in config.EDITORS}
    last = {name: day for name, day in _days(previous).items() if name in tracked}
    for c in items:
        name, published = c.get("source"), c.get("published")
        if name in tracked and published:
            day = min(dt.datetime.fromtimestamp(published, dt.timezone.utc).date().isoformat(), today)
            last[name] = max(last.get(name, day), day)
    by_day: dict[str, list[str]] = {}
    for name in sorted(last, key=str.lower):
        by_day.setdefault(last[name], []).append(name)
    tracking_since = previous.get("tracking_since")

    return {
        "version": VERSION,
        "generated_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "groups": {g: groups[g] for g in GROUP_ORDER if g in groups},
        "warnings": warnings(status),
        "failed": failed,
        "tracking_since": tracking_since if DAY_RE.fullmatch(str(tracking_since)) else today,
        "last_post": dict(sorted(by_day.items(), reverse=True)),
        "no_post_seen": sorted(tracked - set(last), key=str.lower),
    }
