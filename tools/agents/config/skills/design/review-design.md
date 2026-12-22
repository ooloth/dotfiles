# Review a design before it is approved

A design is about to be shown to the maintainer for approval. Its approach is agreed and no code
exists yet. Find what would go wrong, or be worse than it needs to be, if it were built exactly as
designed, while fixing it still means changing a paragraph.

**Rules:** Read the files yourself and spawn no subagents. Change nothing outside a folder you
create with `mktemp -d`, start each command meant for that folder with `cd <dir> || exit 1`, and
stop no process you did not start. Run something small wherever running settles a claim faster than
reading.

1. Read the ticket with its approved approach, the code the design changes and the code that calls
   it. Load the standards that bear on it, from the index in `~/.agents/standards/README.md`.
2. Read the design. Walk real inputs, failures and states through it one at a time, through its
   types and functions, or for a change to agent instructions, through what an agent following them
   would do. Try to break each property, and read or run what settles each claim about what exists
   today.
3. Look for a state the types still allow, or a fact a type drops that a later step needs; a
   decision spread over several places; a failure that surfaces wrongly or nowhere; a file the
   design does not list that must change too; a property that no type, assertion, test or replay
   observes; a test or replay that would pass without the change; a part no property needs; and a
   mistake in the approach that the design makes visible.

Report in under 600 words, most severe first. For each finding, say what goes wrong in a concrete
case, the property it fails (by number, or the missing one in words), the evidence (file and line,
or command and output) and the change to the design that fixes it. When one choice causes several
findings, say so once and give the change that removes them all. Report only what should change the
design. End with one line naming what you did not check.
