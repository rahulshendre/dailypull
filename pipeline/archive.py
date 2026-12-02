"""Archive: one small file per day with the reads that were shown, kept in the repository.

  python3 -m pipeline.archive <today.json> --date <YYYY-MM-DD> [--dir archive]

Writes archive/<year>/<month>-<day>.json from a published today.json and prints its path, or
prints nothing when that day is already archived. The file keeps only what a dated page needs:
for each read its field, topic, title, link and source (and a classic's year). One read per
line, so a day is easy to read on GitHub and the file stays plain JSON.

Only the standard library is used, so the workflow can run this with the runner's own Python.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

VERSION = 1


def reads(doc: dict) -> list[dict]:
    """Every pick and classic of the day, once per field it was shown in, in page order."""
    out = []
    for field in doc["fields"]:
        topics = field["topics"]
        for kind in ("picks", "classics"):
            for item in doc.get(kind, []):
                topic = next((t for t in item["topics"] if t in topics), None)
                if topic is None:
                    continue
                row = {"field": field["id"], "topic": topic, "title": item["title"], "url": item["url"]}
                if kind == "picks":
                    row["source"] = item["source"]
                else:
                    row.update(source="Hacker News", year=item["year"])
                out.append(row)
    return out


def render(doc: dict) -> str:
    rows = ",\n".join(json.dumps(r, ensure_ascii=False) for r in reads(doc))
    return f'{{"version": {VERSION}, "date": "{doc["date"]}", "reads": [\n{rows}\n]}}\n'


def path_for(day: str, root: Path) -> Path:
    year, month_day = day[:4], day[5:]
    return root / year / f"{month_day}.json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("today", type=Path, help="a published data/today.json")
    ap.add_argument("--date", required=True, help="the day the list is for; a list from another day is refused")
    ap.add_argument("--dir", default="archive", type=Path)
    args = ap.parse_args(argv)

    doc = json.loads(args.today.read_text())
    if doc.get("date") != args.date:
        print(f"the list is for {doc.get('date')}, not {args.date}", file=sys.stderr)
        return 1
    path = path_for(args.date, args.dir)
    if path.exists():
        return 0  # archived by an earlier run today
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(doc))
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
