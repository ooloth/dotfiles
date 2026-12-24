# Doc Claims

Question: Is every factual claim the change's prose makes true at the head, against the code,
config, deployment files, other repositories and tools it describes, and does every command, query
and step it gives work as written?

**Answer claim by claim first, then report every issue you would act on, most severe first, one or
two lines each. List anything you considered and rejected in one line each. If the change adds or
changes no prose that states a fact, say so in one sentence and stop.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/documentation.md`: the Musts
   "Docs reflect current behavior", "A doc or comment holds only what its source of truth cannot
   say", "Recorded facts name their source" and "Every command or procedure a doc says works has
   been shown to do what the doc says". Use these as your evaluation criteria. Also read the
   repository's own `docs/standards/` files, if it has any, for the copied facts it sanctions.
2. Run the diff command from Context. In your files, list every added or changed sentence that
   states a fact (what code does, a name, path, route, setting, default, count or limit, which
   environments differ, what a tool or vendor does, what a command returns) and every command, query
   and procedure step. Text the change moved counts as written by it. Before checking a claim, ask
   whether the doc should make it at all: a list of members, a count, a value or an ID range copied
   from code, configuration or a canonical page, or a description of code elsewhere, goes stale at
   the next change even when it is true today. Report such a claim as a finding whose fix is to
   delete it and point at its source (the `file::symbol`, the config file, the page, or the check
   that enforces it), not to correct it, and report it whether or not it is true now. A value a
   procedure needs in order to run, such as the log message a reader searches for, a resource name
   in a command, or a statement to execute, is part of the procedure and not a copied fact, and so
   is anything the repository's own standards sanction.
3. For each claim, read the source that decides it: the cited symbol and its callers, the settings
   class, the model or migration, the deployment files. For a claim about another repository, read
   it at its default branch if you can (a local clone after `git fetch`, or `gh api`), and if you
   cannot, say which repository and what you would have read. For a claim about a tool or vendor,
   read its `--help` or documentation and quote the line. A claim about code is checked against the
   code, never against another doc.
4. For each command, check every flag against `--help`. For each SQL statement, check every table,
   column and predicate against the models, and that a count meant to guard a write uses the same
   predicate as the write. Where it is cheap and changes nothing, run the command read-only or
   against a scratch database; never against a deployed environment, and never a write.
5. For each absolute claim (only, every, never, no, nothing, always, the one), search for the
   exception: another path, mode, environment or input for which it does not hold. An absolute claim
   is the kind most often false with nothing to show it.
6. For each procedure, walk it as its reader would: the state each step assumes, whether a step can
   act on the wrong row, environment or person, and what the reader is told when a result is not the
   one expected. Check each step's condition against the rest of the same doc and the docs it links,
   for a case described there that the condition also matches. A step that asks the reader to change
   data gives the statement to run.
7. A claim made false by the change's own code counts here only when the change also wrote the
   claim; a claim elsewhere that the code change makes false belongs to the
   reviewers that search outside the diff.
8. For each decision record the change adds or edits (in `docs/decisions/`, `docs/adrs/`, a
   top-level `adrs/`, or wherever the repo's context file says records live), examine it as
   **Examining a record** in `~/.claude/skills/write-decision-record/SKILL.md` says. Report each
   problem as an issue.

For each issue: file:line | the claim as written | the source that decides it (`file::symbol`,
command and its output, or quoted documentation) | false, unverified, or copied (true now, but
restating its source) and why | the fix. Then the claims found true, one line each with their
source, or, when there are more than 20, their count per file.
