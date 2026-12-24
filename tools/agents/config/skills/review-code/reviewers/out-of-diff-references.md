# Out-of-Diff References

Question: For each thing this change withdraws, restricts or renames — a route, page, command, flag,
field, column, config key, file path, URL, message or permission that is removed, gated, renamed or
narrowed — which references to it live OUTSIDE the diff, and does each one still work, or is it now
broken, dead or misleading?

**Answer thing by thing first, then report every issue you would act on, most severe first, one or
two lines each. List anything you considered and rejected in one line each. If the change withdraws,
restricts or renames nothing, say so in one sentence and stop.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/correctness.md` (the Must
   "Implementation is complete and finished") and `~/.agents/standards/config.md` (the Should on
   combinations of switches). Use these as your evaluation criteria.
2. Run the diff command from Context. List every thing the diff withdraws, restricts or renames, and
   for each, every identifier a reference to it could use: its name, its path or URL, its key, its
   label, and any helper that builds it.
3. Search the whole repository for each identifier, excluding the changed files. Search for the
   identifier itself, not for the rule the change introduces, because a reference that never
   mentions the rule is the one most likely to be broken. Include code that generates links or
   messages the system sends (emails, notifications, redirects), documentation, config and
   deployment files, and tests. If the project's deployment config or consumers live in another
   repository you can read, search there too; if you cannot, say which repository and what you would
   have searched for.
4. For each reference found, decide whether it still works after the change. A reference is broken
   when it calls, links, navigates or points to something that is now gone, refused or renamed;
   misleading when it describes the old state as current.
5. Where the change introduces switches, modes or options that can be combined, list each
   combination the system accepts (does not refuse at startup). For each accepted combination, check
   every consumer of those switches, including consumers outside the diff, and report any that
   misbehaves under it. Treat a comment or doc calling a combination supported as a claim to check.
6. Pre-existing references the change newly breaks are findings for this change: label them
   `[pre-existing]` for the line and say the change is what breaks them.

For each issue: file:line | the reference | the thing it points to | why it is broken or misleading
after this change | what would fix it, or which ticket should own it
