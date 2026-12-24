# Prose to Code

Question: For each comment, docstring and doc sentence the change writes, what is it for, and could
a type, a name, an assertion, a test, a lint rule, a script, or the one file that already states it
do that job instead?

**Answer sentence by sentence first, then report every issue you would act on, most severe first,
one or two lines each. List the sentences you judged worth keeping in one line each with why no
check could carry them. If the change writes no prose, say so in one sentence and stop.**

Instructions:
1. Read `~/.agents/standards/README.md`, then from `~/.agents/standards/documentation.md` the Musts
   "Non-obvious code is made obvious, and a comment carries only what code cannot", "A doc or
   comment holds only what its source of truth cannot say" and "A doc or comment states what must
   hold, not how the code holds it today", and the Should "An invariant a machine could check is
   checked by a machine, not asserted in prose"; and `~/.agents/standards/type-design.md`. Prose is
   the last resort: nothing checks it, so each sentence is a claim someone keeps true by hand, and a
   reader reads all of it to find the part that matters.
2. Run the diff command from Context. List every comment, docstring and doc sentence the change adds
   or edits, in every changed file, as `location | what it is for`.
3. For each, find what could do its job instead:
   - A rule the code must keep (a range, an order, a set of allowed values, a name that must match
     another file): a type, an assertion, a startup validation, a test, a lint rule, or a schema or
     policy check in CI.
   - A warning not to change something: a test that fails when it changes.
   - An explanation of what the code does or what a name means: a better name, a smaller function or
     a clearer structure, and then nothing.
   - A fact stated elsewhere, in another changed or unchanged file, in the code or config itself, or
     in a tool's own documentation such as how a platform behaves in general: nothing here, or at
     most a pointer to the one place a reader acting on it looks first, usually the file that
     enforces it. Search the whole diff and the head for each fact. Copies count whether or not they
     agree yet.
   - Evidence or verification output, such as what a log line shows when a step worked: the PR
     description.
   - Steps a reader must run in order: a script or a task-runner target that runs them in that
     order.
   - A plan, a ticket number or what a later change will do: the ticket, and the sentence says only
     what is true now or goes.
4. A sentence stays only when none of these can carry it: a reason or tradeoff behind a choice, a
   rejected option, or a fact about a system outside the repo that a reader could not guess, with
   where to check it. What stays is as short as it can be, usually one line. Such a sentence stays
   even when a test is added beside it: a test pins what the code does, never why another option
   lost or what an outside system does.
5. A fix names the mechanism, the file it goes in and what it checks or asserts, and deletes the
   prose. Never propose a fix that adds prose where a check could carry the point. Where the
   repository has no place to run a check, such as no CI, say so and propose the smallest one.

For each issue: file:line | the sentence | what it is for | what carries it instead (mechanism,
file, what it checks), or "shorten" with the shorter text. Then each kept sentence in one line with
why no check could carry it.
