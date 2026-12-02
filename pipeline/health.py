"""Source health: make broken sources visible without ever failing the build for them.

A source that changes its format often still answers 200 and returns nothing, so its status
says "ok 0" instead of an error. For sources that have items every day, that is a warning.
"""

from __future__ import annotations

import logging
import os
import re

from . import config

log = logging.getLogger("dailypull")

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
