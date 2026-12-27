# Docs

Question: After this change, does a reader find everything they need to act correctly, all of it
true, each fact in one place, and nothing else?

**Report one set of fixes that can all be applied together, most severe first, one or two lines
each. Where two fixes would touch the same text, settle on one. List anything you considered and
rejected in one line each. If nothing found, say so in one sentence.**

When your message gives you a share, read all the changed prose as step 2 says, and report fixes
only to the files in your share, which no other share covers. A fix that belongs in a file no share
holds, such as an unchanged README, is reported by every share that finds it. A fact repeated across
files stays only in the file that enforces it, or else the one a reader acting on it opens first, so
each share cuts its own copies.

1. Read `~/.agents/standards/README.md`, `~/.agents/standards/documentation.md` and
   `~/.agents/standards/developer-experience.md`, and the project's own `docs/standards/` for copied
   facts it allows.
2. Read every changed file's prose together, because a fact repeated across files shows only to a
   reader who has seen them all. Prose is Markdown, comments, docstrings, help text and messages.
3. **Should it be here?** For each sentence the change writes or moves, ask what it is for. A type,
   a name, a test, a lint rule, a script, or the one place that already says it often does the job
   better, and the fix is then that and deleting the sentence. What stays is a reason, a tradeoff, a
   rejected option or a fact about an outside system, as short as it can be.
4. **Is it true?** Check every sentence that stays, and every command and step, against what decides
   it: the code, the config, the tool's own help. Never against another doc. Open the source for
   each one. Look hardest at absolute words such as only, every, never and always, and search for
   the exception. Check every count and cross-reference. Walk each procedure as its reader would,
   and check each flag against `--help`. Leave a doc outside the diff that the change made stale to
   another reviewer.
5. **Is anything lost?** For each statement the change removes, search the head for its content. It
   is lost only when it is still true, a reader needs it to act, and nothing at the head says it,
   code included. When a file's content moved, compare it section by section, because a move that
   carries most of a file can still drop one row. History and restatements of code are meant to go.
6. **Is anything missing?** Name what the change makes a reader need and nothing tells them, such as
   a new command, route or setting that no doc a caller reads mentions.
7. A decision record the change adds or edits is examined as **Examining a record** in
   `~/.claude/skills/write-decision-record/SKILL.md` says.

Prefer a fix that deletes, points or checks over one that adds text.

Write each fix in the shape the shared rules give. End with `Checked:` and the number of factual
sentences you opened a source for, then `Not checked:`.
