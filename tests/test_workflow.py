"""The daily workflow's `check` step, run the way the runner runs it: bash -e, curl and jq."""

import datetime as dt
import functools
import http.server
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "daily.yml"

pytestmark = pytest.mark.skipif(not (shutil.which("bash") and shutil.which("curl") and shutil.which("jq")),
                                reason="needs bash, curl and jq")


def check_script() -> str:
    """The `run:` block of the "Is today's list already live?" step."""
    step = WORKFLOW.read_text().split("- name: Is today's list already live?", 1)[1]
    lines = []
    for line in step.split("run: |\n", 1)[1].splitlines():
        if line.strip() and not line.startswith(" " * 10):
            break
        lines.append(line[10:])
    return "\n".join(lines)


def decide(tmp_path: Path, base_url: str) -> bool:
    """True when the step says today's list is live, so the build is skipped."""
    script = check_script().replace("${{ steps.pages.outputs.base_url }}", base_url)
    out = tmp_path / "github_output"
    out.write_text("")
    subprocess.run(["bash", "-e", "-c", script], check=True, capture_output=True, timeout=60,
                   env={**os.environ, "GITHUB_OUTPUT": str(out)})
    return "built=true" in out.read_text()


@pytest.fixture
def live_site(tmp_path):
    """A local stand-in for the Pages site, serving whatever is in tmp_path/site."""
    root = tmp_path / "site"
    (root / "data").mkdir(parents=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *args: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield root, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_todays_live_list_skips_the_build(tmp_path, live_site):
    root, url = live_site
    (root / "data" / "today.json").write_text(json.dumps({"date": dt.datetime.now(dt.timezone.utc).date().isoformat()}))
    assert decide(tmp_path, url)


def test_anything_else_means_build(tmp_path, live_site):
    root, url = live_site
    (root / "data" / "today.json").write_text(json.dumps({"date": "2026-01-01"}))
    assert not decide(tmp_path, url)  # yesterday's list

    (root / "data" / "today.json").write_text("<html>not json</html>")
    assert not decide(tmp_path, url)

    (root / "data" / "today.json").unlink()
    assert not decide(tmp_path, url)  # 404: the first deploy, or a broken site


def test_a_failed_fetch_means_build(tmp_path):
    assert not decide(tmp_path, "http://127.0.0.1:9")  # nothing listens there
    assert not decide(tmp_path, "")  # configure-pages failed and gave no address
