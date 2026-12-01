#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Print one line each time a worker's state changes, for an orchestrator to run under Monitor.

It first prints every recorded worker's current state, so a watch started late, or re-armed after
Monitor's timeout, misses nothing that is already waiting. Then it follows `rex events --all` and
prints `<name> <change>` when a worker:

  blocked:<reason> <text>  waits at a question, a permission prompt, a held message or a login
  turn-ended               ends a turn, which never means its work is finished
  working                  starts working again after any other state
  error <text>             reports an error
  exited <code>            exits
  closed                   loses its pane
  unknown-state <state>    reports a state this script doesn't know

A worker started after the watch began is picked up from workers.json at its first event.

Exit status: 0 once every worker's pane has closed, 1 when Rex's event stream ends first or
workers.json can't be read.

Usage:
  uv run ~/.claude/skills/rex-orchestrator/scripts/watch_workers.py <run>
"""

import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from workers import (
    BlockId,
    Gone,
    Refusal,
    Unrelated,
    Worker,
    WorkerChange,
    change_for,
    current_state,
    describe,
    load_workers,
    parse_event,
)

Announcement = tuple[Worker, WorkerChange]


def follow(
    lines: Iterable[str],
    workers: dict[BlockId, Worker],
    last: dict[BlockId, WorkerChange],
    reload: Callable[[], dict[BlockId, Worker]],
) -> Iterator[Announcement]:
    """Yields each change Rex's event lines bring to a worker, and stops once every worker's pane
    has closed. `last` holds each worker's state when the lines start. `reload` reads workers.json
    again, for an event from a pane started after the watch began."""
    open_blocks = {b for b in workers if not isinstance(last.get(b), Gone)}
    for line in lines:
        event = parse_event(line)
        if isinstance(event, Unrelated):
            continue
        if event.block not in workers:
            workers = reload()
            if event.block not in workers:
                continue
            open_blocks.add(event.block)
        change = change_for(event)
        # Changes are frozen dataclasses, so a repeat compares equal: a worker reports `working`
        # again with each tool it runs, and only the first of a run is news
        if change is None or change == last.get(event.block):
            continue
        last[event.block] = change
        yield workers[event.block], change
        if isinstance(change, Gone):
            open_blocks.discard(event.block)
            if not open_blocks:
                return


def by_pane(run: Path) -> dict[BlockId, Worker]:
    loaded = load_workers(run)
    return {} if isinstance(loaded, Refusal) else {w.block: w for w in loaded.values()}


def announce(worker: Worker, change: WorkerChange) -> None:
    print(f"{worker.name} {describe(change)}", flush=True)


def watch(run: Path) -> int:
    loaded = load_workers(run)
    if isinstance(loaded, Refusal):
        print(loaded.message, file=sys.stderr)
        return 1
    workers = {w.block: w for w in loaded.values()}
    last = {block: current_state(worker) for block, worker in workers.items()}
    for block, worker in workers.items():
        announce(worker, last[block])
    if workers and all(isinstance(change, Gone) for change in last.values()):
        return 0

    events = subprocess.Popen(
        ["rex", "events", "--all", "--json"], stdout=subprocess.PIPE, text=True
    )
    assert events.stdout is not None
    finished = False
    for worker, change in follow(events.stdout, workers, last, lambda: by_pane(run)):
        announce(worker, change)
        finished = isinstance(change, Gone) and all(isinstance(c, Gone) for c in last.values())
    events.terminate()
    if finished:
        return 0
    print("Rex's event stream ended; run this again to keep watching", file=sys.stderr)
    return 1


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    return watch(Path(sys.argv[1]))


if __name__ == "__main__":
    sys.exit(main())
