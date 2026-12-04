#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pydantic>=2,<3", "playwright>=1.65,<2"]
# ///
"""Make an annotated screenshot of a web page: a 2x crop with notes in a margin, joined to elements.

Run:
  uv run annotate_screenshot.py --spec <spec.json> --out <folder>/<name>.png [--remote-host HOST]

with each header's value in the environment variable the spec names for it, such as
`ANNOTATE_TOKEN=$(...) uv run annotate_screenshot.py ...`.

It loads the page in headless Google Chrome and screenshots the region around one element at 2x,
reaching below the window when the element does, and measures where each target element sits. It
then draws the frame, a dashed box around each target, the note cards and the lines joining them on
a page of its own. It draws nothing into the page it captures, so the image shows what the page
renders, under whatever Content-Security-Policy it sends. The cards sit in a margin beside the
screenshot, so a note never covers it, level with their targets and pushed down to clear each other.

The spec is JSON:

  {
    "url": "http://127.0.0.1:8091/",
    "headers": [{"name": "X-Pomerium-Jwt-Assertion", "env": "ANNOTATE_TOKEN"}],
    "stubs": [{"url_glob": "**/api/perturbations", "body": "answer.json"}],
    "ready": "section[aria-label='Genes and perturbations'] tbody tr",
    "crop": {"element": "section[aria-label='Genes and perturbations'] table",
             "end_after": "section[aria-label='Genes and perturbations'] th:nth-child(2)"},
    "notes": [{"target": ".perturbation-name", "index": 0, "mark": "text",
               "text": "Kept as received: two spaces before, two between the words, one after"}],
    "side": "left",
    "width": 1100
  }

- `url` is a page on this machine (`localhost`, `127.x.x.x` or `::1`). Any other host runs only when
  the command names it with `--remote-host`, so a run that leaves this machine says so where the
  command is reviewed.
- `headers` name the environment variable that holds each value, so no value is written in the
  spec, the command line or the output. Each variable's name starts with `ANNOTATE_`, so only a
  value exported for this run can be sent, never a secret already in the environment. Headers are
  sent only to the page's own origin. A variable that is not set stops the run.
- `stubs` answer each request matching `url_glob` with a UTF-8 file in the spec's folder, as JSON
  when it ends in `.json` and as text otherwise. They show screens the real data never produces.
- `ready` is a selector the page must show before anything is measured.
- `crop.element` is the element to screenshot around. `end_after` cuts the crop at that element's
  right edge and fades the cut, for showing some columns of a wide table.
- `notes` holds 1 to 9 notes. Each marks the `index`-th match of `target` (counting from 0), around
  its text (`"mark": "text"`, the default) or its whole box (`"element"`).
- `side` puts the margin on the `left` (default) or `right`. `width` is the window width, 320 to
  2560, default 1100.

stdout gets a JSON summary: the URL as parsed, the remote host the command allowed (or null), the
crop in the page's CSS pixels, whether it was cut, each target's selector, index and box in the crop's CSS pixels, and the image's path, pixel
size and the CSS size of the frame it was taken from.

Every expected failure exits 1 with a sentence on stderr: a variable not set, Chrome missing, a page
that cannot be reached, answers an error or never shows `ready`, a selector without the element
asked for, a target outside the crop, and an output path that exists or cannot be written. The
output path is never written over, even by a file that appears during the run. Problems with the
arguments or the spec exit 2, all reported together, except a flag argparse cannot read at all,
which argparse reports alone. SIGTERM or SIGHUP stops the run, removes any staging file and exits
128 plus the signal's number.

Caller: the prove-it-works skill. Open the image afterwards and check it marks the intended elements
and shows nothing secret; this script cannot judge that.
"""

from __future__ import annotations

import argparse
import base64
import ipaddress
import json
import math
import os
import signal
import struct
import sys
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import Literal, assert_never
from urllib.parse import urlsplit

from playwright.sync_api import Browser, FloatRect, Route, sync_playwright
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Request as BrowserRequest
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, field_validator

ACCENT = "#8250df"  # a colour annotated pages are unlikely to use, so marks read as marks
CARD_GAP = 12.0
CARD_WIDTH = 236.0
GUTTER = 300.0  # the card plus room for its connector
CROP_PADDING_X, CROP_PADDING_Y = 12.0, 8.0
READY_TIMEOUT_MS = 15_000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


# The spec, parsed once at the start


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class HeaderFromEnv(_Frozen):
    name: str = Field(min_length=1, pattern=r"^[A-Za-z0-9-]+$")
    env: str = Field(min_length=1, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")

    @field_validator("env")
    @classmethod
    def exported_for_this_run(cls, env: str) -> str:
        if not env.startswith("ANNOTATE_") or env == "ANNOTATE_":
            raise ValueError(
                f"{env} must start with ANNOTATE_, so only a value exported for this run is sent"
            )
        return env


class RouteStub(_Frozen):
    url_glob: str = Field(min_length=1)
    body: Path

    @field_validator("body")
    @classmethod
    def inside_the_spec_folder(cls, body: Path) -> Path:
        if body.is_absolute() or ".." in body.parts:
            raise ValueError("must be a file in the spec's folder, given relative to it")
        return body


class CropSpec(_Frozen):
    element: str = Field(min_length=1)
    end_after: str | None = Field(default=None, min_length=1)


class NoteSpec(_Frozen):
    target: str = Field(min_length=1)
    index: int = Field(default=0, ge=0)
    text: str = Field(min_length=1, max_length=240)
    mark: Literal["text", "element"] = "text"


class ShotSpec(_Frozen):
    url: HttpUrl
    headers: tuple[HeaderFromEnv, ...] = ()
    stubs: tuple[RouteStub, ...] = ()
    ready: str = Field(min_length=1)
    crop: CropSpec
    notes: tuple[NoteSpec, ...] = Field(min_length=1, max_length=9)
    side: Literal["left", "right"] = "left"
    width: int = Field(default=1100, ge=320, le=2560)


@dataclass(frozen=True)
class StubAnswer:
    url_glob: str
    body: str
    content_type: str


@dataclass(frozen=True)
class ShotRequest:
    spec: ShotSpec
    stubs: tuple[StubAnswer, ...]
    out: Path
    remote_host: str | None  # the host outside this machine the command allowed, if any


@dataclass(frozen=True)
class BadArguments:
    problems: tuple[str, ...]


# Geometry


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class TargetBox:
    selector: str
    index: int
    box: Box  # in the crop's CSS pixels


@dataclass(frozen=True)
class Capture:
    png: bytes
    crop: Box  # in the page's CSS pixels, whole numbers
    cut_right: bool
    targets: tuple[TargetBox, ...]


@dataclass(frozen=True)
class CardPlacement:
    top: float
    height: float


@dataclass(frozen=True)
class ComposedImage:
    png: bytes
    css_width: int
    css_height: int


# Expected failures, each turned into one sentence by `sentence`


@dataclass(frozen=True)
class MissingEnvVars:
    names: tuple[str, ...]


@dataclass(frozen=True)
class ChromeMissing:
    reason: str


@dataclass(frozen=True)
class PageUnreachable:
    url: str
    reason: str


@dataclass(frozen=True)
class PageAnsweredError:
    url: str
    status: int


@dataclass(frozen=True)
class PageNotReady:
    url: str
    ready: str


@dataclass(frozen=True)
class SelectorMissing:
    selector: str
    index: int
    found: int


@dataclass(frozen=True)
class TargetOutsideCrop:
    selector: str
    index: int
    box: Box
    crop: Box


@dataclass(frozen=True)
class OutputExists:
    path: Path


@dataclass(frozen=True)
class OutputUnwritable:
    path: Path
    reason: str


Failure = (
    MissingEnvVars
    | ChromeMissing
    | PageUnreachable
    | PageAnsweredError
    | PageNotReady
    | SelectorMissing
    | TargetOutsideCrop
    | OutputExists
    | OutputUnwritable
)


@dataclass(frozen=True)
class Done:
    summary: str


Outcome = Done | Failure


# Pure layout


def place_cards(targets: list[Box], heights: list[float]) -> tuple[CardPlacement, ...]:
    """Place each card level with its target, pushed down to clear the card above it."""
    assert len(targets) == len(heights), "one card height per target"
    order = sorted(range(len(targets)), key=lambda i: targets[i].y + targets[i].height / 2)
    placed: dict[int, CardPlacement] = {}
    floor: float | None = None
    for i in order:
        level = max(0.0, targets[i].y + targets[i].height / 2 - heights[i] / 2)
        top = level if floor is None else max(level, floor)
        placed[i] = CardPlacement(top=top, height=heights[i])
        floor = top + heights[i] + CARD_GAP
    placements = tuple(placed[i] for i in range(len(targets)))
    ordered = [placements[i] for i in order]
    for above, below in zip(ordered, ordered[1:], strict=False):
        assert above.top <= below.top, "cards keep their targets' order"
        assert above.top + above.height + CARD_GAP <= below.top, "no two cards overlap"
    return placements


def stage_height(image_height: float, placements: tuple[CardPlacement, ...]) -> float:
    """The height of the area holding the screenshot and the cards, which grows to fit the cards."""
    return max(image_height, *(p.top + p.height for p in placements))


def png_pixels(png: bytes) -> tuple[int, int]:
    assert png[:8] == PNG_SIGNATURE, "Chrome returned a PNG"
    width, height = struct.unpack(">II", png[16:24])
    return width, height


# Arguments and the spec


def build_parser() -> argparse.ArgumentParser:
    # Nothing is required here, so parse_arguments can report every missing argument at once. The
    # usage line says which are required instead.
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        usage="%(prog)s --spec SPEC --out OUT [--remote-host HOST]",
    )
    parser.add_argument("--spec", help="the JSON spec this docstring describes (required)")
    parser.add_argument("--out", help="the PNG to write; nothing may exist there (required)")
    parser.add_argument("--remote-host", help="a host outside this machine the spec's url may name")
    return parser


def on_this_machine(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def parse_arguments(argv: list[str]) -> ShotRequest | BadArguments:
    """The command line and its spec as a request, or every problem with them."""
    raw = build_parser().parse_args(argv)
    spec_text: str | None = raw.spec
    out_text: str | None = raw.out
    remote_host: str | None = raw.remote_host
    problems: list[str] = []
    if out_text is None:
        problems.append("--out is required: the PNG to write")
    elif Path(out_text).suffix.lower() != ".png":
        problems.append(f"--out must be a .png file, not {Path(out_text).name}")
    elif not Path(out_text).parent.is_dir():
        problems.append(f"--out: the folder {Path(out_text).parent} does not exist")
    spec: ShotSpec | None = None
    if spec_text is None:
        problems.append("--spec is required: the JSON spec this script's docstring describes")
    else:
        try:
            spec = ShotSpec.model_validate_json(Path(spec_text).read_text())
        except OSError as error:
            problems.append(f"--spec: cannot read {spec_text}: {error.strerror}")
        except UnicodeDecodeError:
            problems.append(f"--spec: {spec_text} is not UTF-8 text")
        except ValidationError as error:
            for issue in error.errors():
                where = ".".join(str(part) for part in issue["loc"]) or "spec"
                problems.append(f"{where}: {issue['msg']}")
    if spec is not None:
        host = spec.url.host or ""
        if not on_this_machine(host) and host != remote_host:
            problems.append(
                f"url: the host {host} is not this machine; pass --remote-host {host} to allow it"
            )
    stubs: list[StubAnswer] = []
    if spec is not None and spec_text is not None:
        for stub in spec.stubs:
            path = Path(spec_text).parent / stub.body
            try:
                body = path.read_text()
            except OSError as error:
                problems.append(f"stubs: cannot read {path}: {error.strerror}")
                continue
            except UnicodeDecodeError:
                problems.append(f"stubs: {path} is not UTF-8 text")
                continue
            content_type = "application/json" if stub.body.suffix == ".json" else "text/plain"
            stubs.append(StubAnswer(url_glob=stub.url_glob, body=body, content_type=content_type))
    if problems or spec is None or out_text is None:
        return BadArguments(tuple(problems))
    return ShotRequest(spec=spec, stubs=tuple(stubs), out=Path(out_text), remote_host=remote_host)


def resolve_headers(spec: ShotSpec, environ: Mapping[str, str]) -> dict[str, str] | MissingEnvVars:
    missing = tuple(h.env for h in spec.headers if not environ.get(h.env))
    if missing:
        return MissingEnvVars(missing)
    return {h.name: environ[h.env] for h in spec.headers}


# The browser


PAGE_BOX = """el => { const r = el.getBoundingClientRect();
  return [r.x + scrollX, r.y + scrollY, r.width, r.height]; }"""
TEXT_BOX = """el => { const range = document.createRange(); range.selectNodeContents(el);
  const r = range.getBoundingClientRect(); return [r.x + scrollX, r.y + scrollY, r.width, r.height]; }"""


def origin(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    return parts.scheme, parts.netloc


def send_headers_to(
    page_origin: tuple[str, str], headers: dict[str, str]
) -> Callable[[Route, BrowserRequest], None]:
    """Add the headers to requests for the page's own origin only, so no other site receives them."""

    def handle(route: Route, request: BrowserRequest) -> None:
        if origin(request.url) == page_origin:
            route.continue_(headers={**request.headers, **headers})
        else:
            route.continue_()

    return handle


def answer_with(stub: StubAnswer) -> Callable[[Route], None]:
    def answer(route: Route) -> None:
        route.fulfill(status=200, content_type=stub.content_type, body=stub.body)

    return answer


def capture(browser: Browser, request: ShotRequest, headers: dict[str, str]) -> Capture | Failure:
    spec = request.spec
    url = str(spec.url)
    context = browser.new_context(
        viewport={"width": spec.width, "height": 900}, device_scale_factor=2
    )
    try:
        page = context.new_page()
        # Playwright tries the most recently added route first, so stubs answer before headers are added.
        page.route("**/*", send_headers_to(origin(url), headers))
        for stub in request.stubs:
            page.route(stub.url_glob, answer_with(stub))
        try:
            response = page.goto(url)
        except PlaywrightError as error:
            return PageUnreachable(url=url, reason=str(error).splitlines()[0])
        if response is not None and response.status >= 400:
            return PageAnsweredError(url=url, status=response.status)
        try:
            page.locator(spec.ready).first.wait_for(timeout=READY_TIMEOUT_MS)
        except PlaywrightTimeout:
            return PageNotReady(url=url, ready=spec.ready)
        crop_element = page.locator(spec.crop.element)
        if crop_element.count() == 0:
            return SelectorMissing(selector=spec.crop.element, index=0, found=0)
        x, y, w, h = crop_element.first.evaluate(PAGE_BOX)
        element_right = x + w + CROP_PADDING_X
        right = element_right
        if spec.crop.end_after is not None:
            end = page.locator(spec.crop.end_after)
            if end.count() == 0:
                return SelectorMissing(selector=spec.crop.end_after, index=0, found=0)
            ex, _, ew, _ = end.first.evaluate(PAGE_BOX)
            right = min(element_right, ex + ew)
        # Whole CSS pixels, so the 2x image's size is exactly twice the frame's.
        left, top = (
            math.floor(max(0.0, x - CROP_PADDING_X)),
            math.floor(max(0.0, y - CROP_PADDING_Y)),
        )
        right_edge, bottom = math.ceil(right), math.ceil(y + h + CROP_PADDING_Y)
        crop = Box(x=left, y=top, width=right_edge - left, height=bottom - top)
        targets: list[TargetBox] = []
        for note in spec.notes:
            matches = page.locator(note.target)
            found = matches.count()
            if found <= note.index:
                return SelectorMissing(selector=note.target, index=note.index, found=found)
            tx, ty, tw, th = matches.nth(note.index).evaluate(
                TEXT_BOX if note.mark == "text" else PAGE_BOX
            )
            box = Box(x=tx - crop.x, y=ty - crop.y, width=tw, height=th)
            if (
                box.x < 0
                or box.y < 0
                or box.x + box.width > crop.width
                or box.y + box.height > crop.height
            ):
                return TargetOutsideCrop(selector=note.target, index=note.index, box=box, crop=crop)
            targets.append(TargetBox(selector=note.target, index=note.index, box=box))
        clip: FloatRect = {"x": crop.x, "y": crop.y, "width": crop.width, "height": crop.height}
        # full_page lets the clip reach below the window; only the clipped region is captured.
        png = page.screenshot(clip=clip, full_page=True)
        return Capture(png=png, crop=crop, cut_right=right < element_right, targets=tuple(targets))
    finally:
        context.close()


COMPOSE_PAGE = """<!doctype html><html><head><style>
  body { margin: 0; font: 13px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif; }
  #frame { display: inline-block; padding: 28px 32px; background: #f6f8fa; }
  #stage { position: relative; }
  #shot { position: absolute; top: 0; border: 1px solid #d0d7de; border-radius: 8px; background: white;
          box-shadow: 0 1px 3px rgba(31,35,40,.08), 0 8px 24px rgba(31,35,40,.08); }
  #shot.cut { -webkit-mask-image: linear-gradient(to right, black calc(100% - 72px), transparent); }
  .card { box-sizing: border-box; position: absolute; padding: 8px 12px 8px 10px; background: white;
          color: #1f2328; border: 1px solid ACCENT40; border-radius: 10px;
          box-shadow: 0 2px 8px rgba(31,35,40,.10); display: flex; gap: 8px; }
  .n { flex: none; width: 18px; height: 18px; border-radius: 50%; background: ACCENT; color: white;
       font: 600 11px/18px system-ui; text-align: center; margin-top: 1px; }
  svg { position: absolute; left: 0; top: 0; overflow: visible; }
</style></head><body><div id="frame"><div id="stage"><img id="shot"><svg id="lines" width="1" height="1">
  <defs><marker id="dot" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="7" markerHeight="7">
    <circle cx="5" cy="5" r="4" fill="ACCENT"/></marker></defs></svg></div></div></body></html>""".replace(
    "ACCENT", ACCENT
)

ADD_CARDS = """([notes, width]) => notes.map((text, i) => {
  const card = document.createElement('div'); card.className = 'card'; card.style.width = width + 'px';
  const n = document.createElement('span'); n.className = 'n'; n.textContent = String(i + 1);
  card.append(n, document.createTextNode(text)); document.getElementById('stage').append(card);
  return card.offsetHeight;
})"""

DRAW = """([image, layout]) => {
  const stage = document.getElementById('stage'), shot = document.getElementById('shot');
  const svg = document.getElementById('lines'), ns = 'http://www.w3.org/2000/svg';
  Object.assign(stage.style, { width: layout.stageWidth + 'px', height: layout.stageHeight + 'px' });
  shot.src = image.src; if (image.cut) shot.classList.add('cut');
  Object.assign(shot.style, { left: layout.imageLeft + 'px', width: image.width + 'px', height: image.height + 'px' });
  const add = (tag, attrs) => {
    const e = document.createElementNS(ns, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); svg.append(e);
  };
  document.querySelectorAll('.card').forEach((card, i) => {
    const c = layout.cards[i], t = layout.targets[i];
    Object.assign(card.style, { left: c.left + 'px', top: c.top + 'px' });
    add('rect', { x: t.x - 4, y: t.y - 3, width: t.width + 8, height: t.height + 6, rx: 5, fill: 'ACCENT14',
                  stroke: 'ACCENT', 'stroke-width': 1.5, 'stroke-dasharray': '4 3' });
    const sx = c.edge, sy = c.top + c.height / 2, ey = t.y + t.height / 2;
    const ex = c.side === 'left' ? t.x - 6 : t.x + t.width + 6, mx = (sx + ex) / 2;
    add('path', { d: `M${sx},${sy} C${mx},${sy} ${mx},${ey} ${ex},${ey}`, fill: 'none', stroke: 'ACCENT',
                  'stroke-width': 1.5, 'marker-end': 'url(#dot)' });
  });
  return shot.decode();
}""".replace("ACCENT", ACCENT)


def compose(
    browser: Browser, shot: Capture, notes: tuple[NoteSpec, ...], side: Literal["left", "right"]
) -> ComposedImage:
    context = browser.new_context(device_scale_factor=2)
    try:
        page = context.new_page()
        page.set_content(COMPOSE_PAGE)
        heights = page.evaluate(ADD_CARDS, [[n.text for n in notes], CARD_WIDTH])
        placements = place_cards([t.box for t in shot.targets], [float(h) for h in heights])
        match side:
            case "left":
                image_left, card_left, card_edge = GUTTER, 0.0, CARD_WIDTH
            case "right":
                image_left = 0.0
                card_left = shot.crop.width + GUTTER - CARD_WIDTH
                card_edge = card_left
            case _:
                assert_never(side)
        image_right = image_left + shot.crop.width
        assert card_left + CARD_WIDTH <= image_left or card_left >= image_right, (
            "no card overlaps the screenshot"
        )
        layout = {
            "stageWidth": shot.crop.width + GUTTER,
            "stageHeight": stage_height(shot.crop.height, placements),
            "imageLeft": image_left,
            "cards": [
                {
                    "left": card_left,
                    "top": p.top,
                    "height": p.height,
                    "edge": card_edge,
                    "side": side,
                }
                for p in placements
            ],
            "targets": [
                {
                    "x": t.box.x + image_left,
                    "y": t.box.y,
                    "width": t.box.width,
                    "height": t.box.height,
                }
                for t in shot.targets
            ],
        }
        image = {
            "src": "data:image/png;base64," + base64.b64encode(shot.png).decode(),
            "width": shot.crop.width,
            "height": shot.crop.height,
            "cut": shot.cut_right,
        }
        page.evaluate(DRAW, [image, layout])
        frame = page.locator("#frame")
        png = frame.screenshot()
        css_width, css_height = frame.evaluate("el => [el.offsetWidth, el.offsetHeight]")
        assert png_pixels(png) == (2 * css_width, 2 * css_height), "the image is twice its CSS size"
        return ComposedImage(png=png, css_width=css_width, css_height=css_height)
    finally:
        context.close()


def write_new(out: Path, png: bytes) -> Path | OutputExists | OutputUnwritable:
    """Write the image without ever replacing a file at `out`, even one that appears meanwhile."""
    if os.path.lexists(out):
        return OutputExists(out)
    staging: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=out.parent, prefix=".annotate-", suffix=".png", delete=False
        ) as file:
            staging = file.name
            file.write(png)
        os.link(staging, out)
    except FileExistsError:
        return OutputExists(out)
    except OSError as error:
        return OutputUnwritable(out, error.strerror or str(error))
    finally:
        if staging is not None and os.path.lexists(staging):
            os.unlink(staging)
    return out


# The run


def run(request: ShotRequest, environ: Mapping[str, str]) -> Outcome:
    headers = resolve_headers(request.spec, environ)
    if isinstance(headers, MissingEnvVars):
        return headers
    if os.path.lexists(request.out):
        return OutputExists(request.out)
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="chrome")
        except PlaywrightError as error:
            return ChromeMissing(str(error).splitlines()[0])
        try:
            shot = capture(browser, request, headers)
            if not isinstance(shot, Capture):
                return shot
            image = compose(browser, shot, request.spec.notes, request.spec.side)
        finally:
            browser.close()
    written = write_new(request.out, image.png)
    if not isinstance(written, Path):
        return written
    pixels = png_pixels(image.png)
    summary = {
        "url": str(request.spec.url),
        "remote_host": request.remote_host,
        "crop": vars(shot.crop),
        "cut_right": shot.cut_right,
        "targets": [
            {"selector": t.selector, "index": t.index, "box": vars(t.box)} for t in shot.targets
        ],
        "out": str(written),
        "pixels": {"width": pixels[0], "height": pixels[1]},
        "css_size": {"width": image.css_width, "height": image.css_height},
    }
    return Done(json.dumps(summary, indent=2))


CHOOSE_ANOTHER_OUT = "Choose a new --out path."


def sentence(failure: Failure) -> str:
    match failure:
        case MissingEnvVars(names):
            return f"Set {', '.join(names)}: the spec's headers take their values from these environment variables."
        case ChromeMissing(reason):
            return (
                f"Google Chrome could not be started ({reason}). Install Chrome, or check it opens."
            )
        case PageUnreachable(url, reason):
            return f"{url} could not be reached ({reason}). Check the server is running and the spec's url."
        case PageAnsweredError(url, status):
            return f"{url} answered {status}. Check the spec's headers and that the server is the one you meant."
        case PageNotReady(url, ready):
            seconds = READY_TIMEOUT_MS // 1000
            return f"{url} never showed {ready!r} within {seconds} seconds. Check the selector, or that the page loads in a browser."
        case SelectorMissing(selector, index, found):
            return f"{selector!r}: found {found} element(s), but index {index} needs at least {index + 1}. Check the selector against the page."
        case TargetOutsideCrop(selector, index, box, crop):
            return (
                f"{selector!r} (index {index}) at {box} is outside the crop {crop}. "
                "Choose a crop element that contains it, or a different target."
            )
        case OutputExists(path):
            return f"{path} already exists and is never written over. {CHOOSE_ANOTHER_OUT}"
        case OutputUnwritable(path, reason):
            return f"The image could not be written to {path}: {reason}. {CHOOSE_ANOTHER_OUT}"
        case _:
            assert_never(failure)


def stop_on_signal(signum: int, _frame: FrameType | None) -> None:
    """Turn SIGTERM or SIGHUP into an exit, so the staging file is removed and Chrome is closed."""
    print(f"Stopped by {signal.Signals(signum).name}; nothing was written.", file=sys.stderr)
    raise SystemExit(128 + signum)


def main(argv: list[str]) -> None:
    """The one place that prints an outcome and turns it into an exit status."""
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, stop_on_signal)
    match parse_arguments(argv):
        case BadArguments(problems):
            parser = build_parser()
            parser.print_usage(sys.stderr)
            for problem in problems:
                print(f"{parser.prog}: error: {problem}", file=sys.stderr)
            raise SystemExit(2)
        case ShotRequest() as request:
            pass
        case _ as unreachable:
            assert_never(unreachable)
    match run(request, os.environ):
        case Done(summary):
            print(summary)
        case (
            MissingEnvVars()
            | ChromeMissing()
            | PageUnreachable()
            | PageAnsweredError()
            | PageNotReady()
            | SelectorMissing()
            | TargetOutsideCrop()
            | OutputExists()
            | OutputUnwritable()
        ) as failure:
            raise SystemExit(sentence(failure))
        case _ as unreachable:
            assert_never(unreachable)


if __name__ == "__main__":
    main(sys.argv[1:])
