#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Print one line each time a worker's state changes, for an orchestrator to run under Monitor.

It first prints every recorded worker's current state, so a watch started late, or re-armed after
Monitor's timeout, misses nothing that is already waiting. Then it follows `rex events --all` and
prints `<name> <change>` when a worker:

  blocked:<reason> <text>  waits on a person: `question`, `permission` (which includes a held
                           message and the folder-trust prompt), or any other reason Rex names
  turn-ended               ends a turn, which never means its work is finished
  working                  starts working again after any other state
  idle                     isn't working and hasn't just ended a turn
  error <text>             reports an error
  exited <code>            exits
  closed                   loses its pane
  unknown-state <text>     has reported nothing yet, reports a state this script doesn't know, or
                           Rex couldn't say

A worker started after the watch began is picked up from workers.json at its first event, or when
the last worker the watch knows closes.

It reads every event Rex reports for every session, which is one JSON parse per pane state change,
and reads workers.json again only for a pane it doesn't know or when its last known pane closes.

Exit status: 0 once every worker in workers.json has closed, 1 when Rex's event stream ends first
or the run folder or workers.json can't be read, 2 usage error.

Usage:
  uv run ~/.claude/skills/use-rex/scripts/watch_workers.py <run>
"""

import argparse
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
    state_of: Callable[[Worker], WorkerChange],
) -> Iterator[Announcement]:
    """Yields each change Rex's event lines bring to a worker, and stops once every worker
    recorded in workers.json has closed. `last` holds each worker's state when the lines start.
    `reload` reads workers.json again, for an event from a pane started after the watch began and
    when the last pane it knows closes, because a worker recorded since may not have sent an event
    yet. `state_of` asks Rex for such a worker's state."""
    open_blocks = {b for b in workers if not isinstance(last.get(b), Gone)}
    for line in lines:
        event = parse_event(line)
        if isinstance(event, Unrelated):
            continue
        if event.block not in workers:
            workers = reload() | workers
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
                workers = reload() | workers
                for block, worker in workers.items():
                    if block in last:
                        continue
                    last[block] = state_of(worker)
                    yield worker, last[block]
                    if not isinstance(last[block], Gone):
                        open_blocks.add(block)
                if not open_blocks:
                    return


def by_pane(run: Path) -> dict[BlockId, Worker]:
    """The recorded workers by pane. A record that can't be read mid-watch is reported and adds
    nobody, and the workers already known stay watched."""
    loaded = load_workers(run)
    if isinstance(loaded, Refusal):
        print(loaded.message, file=sys.stderr, flush=True)
        return {}
    return {w.block: w for w in loaded.values()}


def announce(worker: Worker, change: WorkerChange) -> None:
    print(f"{worker.name} {describe(change)}", flush=True)


def watch(run: Path) -> int:
    loaded = load_workers(run)
    if isinstance(loaded, Refusal):
        print(loaded.message, file=sys.stderr)
        return 1
    workers = {w.block: w for w in loaded.values()}
    # Rex's stream starts with what happens after it connects, so it starts before the snapshot:
    # a change during the snapshot then waits in the pipe instead of being lost
    with subprocess.Popen(
        ["rex", "events", "--all", "--json"], stdout=subprocess.PIPE, text=True
    ) as events:
        try:
            last = {block: current_state(worker) for block, worker in workers.items()}
            for block, worker in workers.items():
                announce(worker, last[block])
            if not (workers and all(isinstance(change, Gone) for change in last.values())):
                assert events.stdout is not None
                for worker, change in follow(
                    events.stdout, workers, last, lambda: by_pane(run), current_state
                ):
                    announce(worker, change)
        finally:
            events.terminate()
    if last and all(isinstance(change, Gone) for change in last.values()):
        return 0
    print("Rex's event stream ended; run this again to keep watching", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("run", help="the folder holding workers.json")
    args = parser.parse_args()
    return watch(Path(args.run))


if __name__ == "__main__":
    sys.exit(main())
