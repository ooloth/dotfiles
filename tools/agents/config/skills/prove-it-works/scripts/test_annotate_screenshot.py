"""Tests for annotate_screenshot.py.

The placement tests load the script in-process and drive its pure `place_cards` with generated
inputs. The rest run the script as a subprocess against a local server, started once per module,
that serves fixture pages with a strict Content-Security-Policy and answers 403 to any request
without the header the specs name, so every run goes through the real browser and the real page.
Those tests need Google Chrome; without it they skip and say why.

Run:
  uv run --with pytest --with pytest-xdist --with hypothesis --with 'pydantic==2.14.3' --with 'playwright>=1.65,<2' \
    pytest tools/agents/config/skills/prove-it-works/scripts/test_annotate_screenshot.py
"""

from __future__ import annotations

import functools
import importlib.util
import json
import os
import struct
import subprocess
import sys
import threading
import tomllib
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

SCRIPT = Path(__file__).with_name("annotate_screenshot.py")
TOKEN = "test-token-value-7f3a"  # a test value the fixture server expects in X-Test-Auth
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self' http://127.0.0.1:*"
)

TABLE_PAGE = """<!doctype html><html><head><link rel="stylesheet" href="/site.css"></head><body>
<h1>Fixture</h1>
<table id="grid"><thead><tr><th>Name</th><th>Count</th><th>Owner</th></tr></thead><tbody>
<tr><td><span class="name">alpha</span></td><td>3</td><td>ana@example.test</td></tr>
<tr><td><span class="name">beta</span></td><td>2</td><td>ben@example.test</td></tr>
<tr><td><span class="name">gamma</span></td><td>1</td><td>cara@example.test</td></tr>
</tbody></table>
<p id="outside">Outside the table</p>
<div id="stubbed"></div>
<script src="/config.js"></script>
<script src="/watch.js"></script>
</body></html>"""

SITE_CSS = (
    "body { font: 15px sans-serif; margin: 40px; } td, th { padding: 8px 24px; text-align: left; }"
)

# Reports any change to the page's DOM to the server, so a test can show the script altered nothing.
# It also fetches /api/message and shows its text, so a stub can be seen in the page.
WATCH_JS = """
const watcher = new MutationObserver(records => {
  const real = records.filter(r => !(r.target.id === 'stubbed'));
  if (real.length) fetch('/mutated', { method: 'POST', keepalive: true });
});
// Watching starts once the parser has finished, so only later changes count.
addEventListener('load', () => watcher.observe(document.documentElement,
  { subtree: true, childList: true, attributes: true, characterData: true }));
fetch('/api/message').then(r => r.text()).then(t => { document.getElementById('stubbed').textContent = t; });
// A request to another origin, so a test can show the headers stay on the page's own origin.
fetch(window.OTHER_ORIGIN + 'ping');
"""


class FixtureServer:
    def __init__(self) -> None:
        self.mutations = 0
        self.other_requests: list[
            bool
        ] = []  # for each request to the other origin, whether it carried X-Test-Auth
        server = self

        class OtherHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - the base class's name
                return

            def do_GET(self) -> None:
                server.other_requests.append(self.headers.get("X-Test-Auth") is not None)
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()

        self.other = ThreadingHTTPServer(("127.0.0.1", 0), OtherHandler)
        other_origin = f"http://127.0.0.1:{self.other.server_address[1]}/"
        threading.Thread(target=self.other.serve_forever, daemon=True).start()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - the base class's name
                return

            def _send(self, status: int, body: str, content_type: str) -> None:
                data = body.encode()
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Security-Policy", CSP)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:
                if self.headers.get("X-Test-Auth") != TOKEN:
                    self._send(403, "forbidden", "text/plain")
                    return
                pages = {
                    "/": (TABLE_PAGE, "text/html"),
                    "/site.css": (SITE_CSS, "text/css"),
                    "/watch.js": (WATCH_JS, "text/javascript"),
                    "/config.js": (
                        f"window.OTHER_ORIGIN = {json.dumps(other_origin)};",
                        "text/javascript",
                    ),
                    "/api/message": ("from the server", "text/plain"),
                }
                body, content_type = pages.get(self.path, ("missing", "text/plain"))
                self._send(200 if self.path in pages else 404, body, content_type)

            def do_POST(self) -> None:
                if self.path == "/mutated":
                    server.mutations += 1
                self._send(204, "", "text/plain")

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()


def chrome_missing() -> str | None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "Playwright is not installed"
    try:
        with sync_playwright() as p:
            p.chromium.launch(channel="chrome").close()
    except Exception as error:  # noqa: BLE001 - any launch failure means no usable Chrome
        return f"Google Chrome could not be launched: {error}".splitlines()[0]
    return None


@pytest.fixture(scope="module")
def server() -> Iterator[FixtureServer]:
    reason = chrome_missing()
    if reason is not None:
        pytest.skip(f"skipped: these tests drive Google Chrome, and {reason}")
    fixture = FixtureServer()
    yield fixture
    fixture.httpd.shutdown()
    fixture.other.shutdown()


def base_spec(url: str, **overrides: object) -> dict[str, object]:
    spec: dict[str, object] = {
        "url": url,
        "headers": [{"name": "X-Test-Auth", "env": "ANNOTATE_TEST_TOKEN"}],
        "ready": "#grid tbody tr",
        "crop": {"element": "#grid"},
        "notes": [{"target": ".name", "index": 1, "text": "The second name"}],
    }
    spec.update(overrides)
    return spec


def run(
    tmp_path: Path,
    spec: dict[str, object],
    env: dict[str, str] | None = None,
    out_name: str = "shot.png",
    extra: tuple[str, ...] = (),
) -> tuple[subprocess.CompletedProcess[str], Path]:
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(spec))
    out = tmp_path / out_name
    environment = {**os.environ, "ANNOTATE_TEST_TOKEN": TOKEN, **(env or {})}
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--spec", str(spec_path), "--out", str(out), *extra],
        capture_output=True,
        text=True,
        env=environment,
        timeout=120,
        check=False,
    )
    return result, out


def png_size(path: Path) -> tuple[int, int]:
    width, height = struct.unpack(">II", path.read_bytes()[16:24])
    return width, height


@functools.cache
def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("annotate_screenshot", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["annotate_screenshot"] = module
    spec.loader.exec_module(module)
    return module


# Placement


targets_and_heights = st.lists(
    st.tuples(st.floats(0, 600), st.floats(4, 60), st.floats(20, 140)), min_size=1, max_size=9
)


# No deadline: the first example imports the script, Playwright included, which can take longer than
# Hypothesis's 200 ms while Chrome tests run on other workers.
@settings(deadline=None)
@given(targets_and_heights)
def test_cards_never_overlap_keep_their_targets_order_and_sit_level_unless_pushed(
    cases: list[tuple[float, float, float]],
) -> None:
    script = load_script()
    targets = [script.Box(x=0, y=y, width=50, height=h) for y, h, _ in cases]
    heights = [height for _, _, height in cases]

    placements = script.place_cards(targets, heights)

    order = sorted(range(len(targets)), key=lambda i: targets[i].y + targets[i].height / 2)
    previous_bottom = None
    for i in order:
        top, height = placements[i].top, placements[i].height
        assert height == heights[i]
        level = max(0.0, targets[i].y + targets[i].height / 2 - height / 2)
        if previous_bottom is None:
            assert top == level
        else:
            assert top >= previous_bottom + script.CARD_GAP
            assert top in (level, previous_bottom + script.CARD_GAP)
        previous_bottom = top + height


def test_a_card_below_the_image_makes_the_stage_taller() -> None:
    script = load_script()
    targets = [
        script.Box(x=0, y=10, width=50, height=20),
        script.Box(x=0, y=20, width=50, height=20),
    ]

    placements = script.place_cards(targets, [80, 80])

    assert script.stage_height(image_height=60, placements=placements) == placements[1].top + 80


# Arguments and spec


def test_a_spec_with_several_mistakes_reports_all_of_them(tmp_path: Path) -> None:
    spec: dict[str, object] = {
        "url": "not a url",
        "ready": "",
        "crop": {},
        "notes": [{"target": ".x", "text": ""}] * 10,
    }

    result, out = run(tmp_path, spec)

    assert result.returncode == 2
    for field in ("url", "crop.element", "notes"):
        assert field in result.stderr
    assert not out.exists()


# Running against a page


def test_a_note_marks_the_element_its_selector_and_index_name(
    server: FixtureServer, tmp_path: Path
) -> None:
    result, out = run(tmp_path, base_spec(server.url))

    assert result.returncode == 0, result.stderr
    summary = json.loads(result.stdout)
    target = summary["targets"][0]
    assert (target["selector"], target["index"]) == (".name", 1)
    second_name_y = summary["targets"][0]["box"]["y"]
    first = json.loads(
        run(
            tmp_path,
            base_spec(server.url, notes=[{"target": ".name", "text": "a"}]),
            out_name="a.png",
        )[0].stdout
    )
    assert second_name_y > first["targets"][0]["box"]["y"]
    assert out.exists()


def test_the_image_is_twice_the_css_size_of_its_frame(
    server: FixtureServer, tmp_path: Path
) -> None:
    result, out = run(tmp_path, base_spec(server.url))

    summary = json.loads(result.stdout)
    assert png_size(out) == (summary["pixels"]["width"], summary["pixels"]["height"])
    assert summary["pixels"]["width"] == 2 * summary["css_size"]["width"]


def test_a_crop_cut_after_a_column_says_so(server: FixtureServer, tmp_path: Path) -> None:
    spec = base_spec(server.url, crop={"element": "#grid", "end_after": "th:nth-child(2)"})

    result, _ = run(tmp_path, spec)

    summary = json.loads(result.stdout)
    assert summary["cut_right"] is True
    full = json.loads(run(tmp_path, base_spec(server.url), out_name="full.png")[0].stdout)
    assert summary["crop"]["width"] < full["crop"]["width"]


@pytest.mark.parametrize(
    ("note", "found"),
    [({"target": ".nope", "text": "x"}, 0), ({"target": ".name", "index": 5, "text": "x"}, 3)],
)
def test_a_selector_without_the_element_asked_for_stops_the_run(
    server: FixtureServer, tmp_path: Path, note: dict[str, object], found: int
) -> None:
    result, out = run(tmp_path, base_spec(server.url, notes=[note]))

    assert result.returncode == 1
    assert str(note["target"]) in result.stderr
    assert f"found {found}" in result.stderr
    assert not out.exists()


def test_a_target_outside_the_crop_stops_the_run(server: FixtureServer, tmp_path: Path) -> None:
    result, out = run(tmp_path, base_spec(server.url, notes=[{"target": "#outside", "text": "x"}]))

    assert result.returncode == 1
    assert "outside the crop" in result.stderr
    assert not out.exists()


def test_a_forbidden_page_stops_the_run_and_the_header_lets_it_through(
    server: FixtureServer, tmp_path: Path
) -> None:
    result, out = run(tmp_path, base_spec(server.url, headers=[]))

    assert result.returncode == 1
    assert "403" in result.stderr
    assert not out.exists()


def test_a_missing_variable_stops_the_run_and_no_header_value_is_printed(
    server: FixtureServer, tmp_path: Path
) -> None:
    environment = {k: v for k, v in os.environ.items() if k != "ANNOTATE_TEST_TOKEN"}
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(base_spec(server.url)))
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--spec", str(spec_path), "--out", str(tmp_path / "x.png")],
        capture_output=True,
        text=True,
        env=environment,
        timeout=120,
        check=False,
    )
    ok, _ = run(tmp_path, base_spec(server.url), out_name="ok.png")

    assert result.returncode == 1
    assert "ANNOTATE_TEST_TOKEN" in result.stderr
    assert TOKEN not in ok.stdout + ok.stderr + result.stdout + result.stderr


def test_an_existing_output_is_left_untouched(server: FixtureServer, tmp_path: Path) -> None:
    (tmp_path / "shot.png").write_bytes(b"earlier evidence")

    result, out = run(tmp_path, base_spec(server.url))

    assert result.returncode == 1
    assert out.read_bytes() == b"earlier evidence"


def test_the_captured_page_is_not_altered(server: FixtureServer, tmp_path: Path) -> None:
    before = server.mutations

    result, _ = run(tmp_path, base_spec(server.url))

    assert result.returncode == 0, result.stderr
    assert server.mutations == before


def test_a_stub_answers_the_request_it_names(server: FixtureServer, tmp_path: Path) -> None:
    (tmp_path / "message.txt").write_text("from the stub")
    spec = base_spec(
        server.url,
        stubs=[{"url_glob": "**/api/message", "body": "message.txt"}],
        ready="#stubbed:has-text('from the stub')",
    )

    result, out = run(tmp_path, spec)

    assert result.returncode == 0, result.stderr
    assert out.exists()


def test_missing_arguments_are_reported_together(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], capture_output=True, text=True, timeout=60, check=False
    )

    assert result.returncode == 2
    assert "--spec is required" in result.stderr
    assert "--out is required" in result.stderr


def test_an_output_that_is_not_a_png_is_refused(tmp_path: Path) -> None:
    result, out = run(tmp_path, base_spec("http://127.0.0.1:9/"), out_name="shot.jpg")

    assert result.returncode == 2
    assert "must be a .png file" in result.stderr
    assert not out.exists()


@pytest.mark.parametrize("body", ["../outside.txt", "/etc/hosts"])
def test_a_stub_outside_the_spec_folder_is_refused(tmp_path: Path, body: str) -> None:
    spec = base_spec("http://127.0.0.1:9/", stubs=[{"url_glob": "**/x", "body": body}])

    result, _ = run(tmp_path, spec)

    assert result.returncode == 2
    assert "spec's folder" in result.stderr


def test_a_page_that_cannot_be_reached_stops_the_run(server: FixtureServer, tmp_path: Path) -> None:
    closed = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    port = closed.server_address[1]
    closed.server_close()

    result, out = run(tmp_path, base_spec(f"http://127.0.0.1:{port}/"))

    assert result.returncode == 1
    assert "could not be reached" in result.stderr
    assert not out.exists()


def test_headers_go_only_to_the_page_origin(server: FixtureServer, tmp_path: Path) -> None:
    before = len(server.other_requests)

    result, _ = run(tmp_path, base_spec(server.url))

    assert result.returncode == 0, result.stderr
    later = server.other_requests[before:]
    assert later, "the page made no request to the other origin"
    assert not any(later)


def test_playwright_is_installed_in_the_range_the_script_declares() -> None:
    header = SCRIPT.read_text().split("# ///")[1]
    declared = next(part for part in header.split('"') if part.startswith("playwright"))
    repo = Path(__file__).parents[6]

    assert f"'{declared}'" in (repo / "scripts" / "checks" / "tests.bash").read_text()
    dev_group = tomllib.loads((repo / "pyproject.toml").read_text())["dependency-groups"]["dev"]
    assert declared in dev_group, dev_group


# Where a run may reach, and what it may send


def test_a_page_outside_this_machine_is_refused_unless_the_command_names_its_host(
    tmp_path: Path,
) -> None:
    result, out = run(tmp_path, base_spec("https://attacker.example/"))

    assert result.returncode == 2
    assert "--remote-host attacker.example" in result.stderr
    assert not out.exists()


def test_naming_another_host_does_not_allow_the_page_host(tmp_path: Path) -> None:
    result, _ = run(
        tmp_path, base_spec("https://attacker.example/"), extra=("--remote-host", "preview.example")
    )

    assert result.returncode == 2
    assert "--remote-host attacker.example" in result.stderr


def test_naming_the_page_host_lets_the_run_go_ahead(server: FixtureServer, tmp_path: Path) -> None:
    result, out = run(
        tmp_path,
        base_spec("http://unreachable.invalid/"),
        extra=("--remote-host", "unreachable.invalid"),
    )

    assert result.returncode == 1
    assert "could not be reached" in result.stderr
    assert not out.exists()


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "[::1]"])
def test_this_machine_needs_no_flag(server: FixtureServer, tmp_path: Path, host: str) -> None:
    closed = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    port = closed.server_address[1]
    closed.server_close()

    result, _ = run(tmp_path, base_spec(f"http://{host}:{port}/"))

    assert result.returncode == 1
    assert "could not be reached" in result.stderr


def test_a_header_variable_without_the_annotate_prefix_is_refused(tmp_path: Path) -> None:
    spec = base_spec(
        "http://127.0.0.1:9/", headers=[{"name": "X-Test-Auth", "env": "GITHUB_TOKEN"}]
    )

    result, out = run(tmp_path, spec)

    assert result.returncode == 2
    assert "ANNOTATE_" in result.stderr
    assert not out.exists()


def test_the_summary_says_whether_the_run_left_this_machine(
    server: FixtureServer, tmp_path: Path
) -> None:
    result, _ = run(tmp_path, base_spec(server.url))

    assert json.loads(result.stdout)["remote_host"] is None
