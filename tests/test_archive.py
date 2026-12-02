import ast
import json
import sys
from pathlib import Path

from pipeline import archive

DOC = {
    "date": "2026-12-03",
    "generated_at": "2026-12-03T00:20:00Z",
    "fields": [{"id": "engineering", "label": "Software", "topics": ["ai", "web"]},
               {"id": "science", "label": "Science", "topics": ["physics", "biology"]},
               {"id": "design", "label": "Design", "topics": ["ux"]}],
    "picks": [
        {"title": "Agents that work", "url": "https://a.example/1", "source": "Hacker News", "topics": ["ai"],
         "score": 9.0, "signals": ["412 points on Hacker News"], "excerpt": "Long text that is not kept"},
        {"title": "Proteins and “models”", "url": "https://b.example/2", "source": "Quanta Magazine",
         "topics": ["biology", "ai"], "score": 8.0},
        {"title": "CSS grid", "url": "https://c.example/3", "source": "Lobsters", "topics": ["web"], "score": 7.0},
    ],
    "classics": [{"title": "Worse is better", "url": "https://d.example/4", "year": 1991, "topics": ["web"]}],
}


def test_a_day_keeps_only_what_a_dated_page_needs():
    assert archive.reads(DOC) == [
        {"field": "engineering", "topic": "ai", "title": "Agents that work", "url": "https://a.example/1",
         "source": "Hacker News"},
        {"field": "engineering", "topic": "ai", "title": "Proteins and “models”", "url": "https://b.example/2",
         "source": "Quanta Magazine"},
        {"field": "engineering", "topic": "web", "title": "CSS grid", "url": "https://c.example/3", "source": "Lobsters"},
        {"field": "engineering", "topic": "web", "title": "Worse is better", "url": "https://d.example/4",
         "source": "Hacker News", "year": 1991},
        {"field": "science", "topic": "biology", "title": "Proteins and “models”", "url": "https://b.example/2",
         "source": "Quanta Magazine"},
    ]


def test_the_file_is_plain_json_with_one_read_per_line():
    text = archive.render(DOC)
    data = json.loads(text)
    assert data["version"] == 1 and data["date"] == "2026-12-03"
    assert data["reads"] == archive.reads(DOC)
    lines = text.splitlines()
    assert len(lines) == 2 + len(data["reads"])
    assert "“models”" in text  # titles stay readable, not \u escapes


def test_main_writes_the_day_once(tmp_path, capsys):
    today = tmp_path / "today.json"
    today.write_text(json.dumps(DOC))
    root = tmp_path / "archive"
    assert archive.main([str(today), "--date", "2026-12-03", "--dir", str(root)]) == 0
    path = root / "2026" / "12-03.json"
    assert capsys.readouterr().out.strip() == str(path)
    first = path.read_text()

    # A rerun the same day finds the file and leaves it alone.
    today.write_text(json.dumps({**DOC, "picks": []}))
    assert archive.main([str(today), "--date", "2026-12-03", "--dir", str(root)]) == 0
    assert capsys.readouterr().out == ""
    assert path.read_text() == first


def test_main_refuses_a_list_from_another_day(tmp_path, capsys):
    today = tmp_path / "today.json"
    today.write_text(json.dumps(DOC))
    assert archive.main([str(today), "--date", "2026-12-04", "--dir", str(tmp_path / "archive")]) == 1
    assert "2026-12-03" in capsys.readouterr().err
    assert not (tmp_path / "archive").exists()


def test_archive_needs_only_the_standard_library():
    # The workflow runs it with the runner's own Python, without installing anything.
    tree = ast.parse(Path(archive.__file__).read_text())
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert names <= set(sys.stdlib_module_names)
