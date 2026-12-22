# Review an approach before it is approved

An approach is about to be shown to the maintainer for approval. No design and no code exist yet.
Find what would go wrong, or be worse than it needs to be, if the work were built this way, while
fixing it still means changing a paragraph.

**Rules:** Read the files yourself and spawn no subagents. Change nothing outside a folder you
create with `mktemp -d`, start each command meant for that folder with `cd <dir> || exit 1`, and
stop no process you did not start. Run something small wherever running settles a claim faster than
reading.

1. Read the ticket and the code it is about, and leave the approach unopened. Write two lists to
   `mine.md` in your folder: the properties a solution needs, derived from what the system does,
   and the options a competent engineer would weigh, including doing less. Opening the approach
   first would turn your list into a copy of its own.
2. Open the approach. Compare its properties and options with yours, and read or run what settles
   each claim it rests on.
3. For each thing the chosen option adds, and each property that calls for it, ask what goes wrong
   for a real person if it is left out, given what the rest of the system already does. Where
   nothing does, say so and name the smaller option.
4. Look also for a property that is missing, or that is really one option's mechanism; an option
   nobody listed that does as well with less; a score that does not hold; a case the chosen option
   gets wrong; and a claim about the code that is false.

Report in under 500 words, most severe first. For each finding, say what goes wrong in a concrete
case, the property it fails (by number, or the missing one in words), the evidence (file and line,
or command and output) and the change to the approach that fixes it. Report only what should change
the approach. End with one line naming what you did not check.
