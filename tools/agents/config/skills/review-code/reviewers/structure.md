# Structure

Question: Is the internal organisation of this code sound?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/code-structure.md` and
   `~/.agents/standards/code-readability.md`, and from `~/.agents/standards/type-design.md` the Must
   headed "A decision made from several conditions is made by one pure function". Use these
   standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/,
   style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed.
4. Read related unchanged files to understand existing structural patterns and conventions.
5. Ask of every decision the change makes: is it made from conditions spread across handlers, flags,
   `Option`s read as state or early returns, where one function returning an explicit outcome type
   would make the combinations nobody listed impossible? Name the implicit state machine and the
   enum it would become.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or 'no claim' with the harm it causes | specific alternative
If structure is sound, report "Structure and internal organisation look solid."
