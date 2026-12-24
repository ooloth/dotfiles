# Effects Elsewhere

Question: For each thing this change adds, gives a new meaning, restricts, renames or removes, what
outside the diff relies on it, and does each of those still hold?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

1. Read `~/.agents/standards/README.md`, from `~/.agents/standards/correctness.md` the Must
   "Implementation is complete and finished", and from `~/.agents/standards/config.md` the Should on
   combinations of switches.
2. Read the diff and make one list of every such thing: a setting, field, variant, command, route,
   path, message, rule, permission, default or side effect, and a value an existing reader will now
   receive. Beside each, write every identifier something else could reach it by: its name, its
   path, its key, its label, the helper that builds it.
3. Search the whole repository for each identifier outside the changed files, and any other
   repository that uses it and you can read. When you can't read one, say which and what you would
   have searched for. Search for the thing itself, never for the new rule, because the place most
   likely to be broken is one that does not mention the rule. Look at other readers and writers,
   validators and startup checks, every caller of a path that gained a side effect, the screens and
   messages in front of them, agent instructions, tests, docs, config, and open tickets that
   describe it.
4. Read each place you find and decide. It is **broken** when it calls, links or points to something
   gone, refused or renamed. It is **misleading** when it states the old behaviour as current. It is
   **left behind** when it still works but had to change too, such as a second reader that parses
   the value differently, a screen that does not show the new effect, or a gap that did not matter
   until now.
5. Where switches or modes can be combined, check every reader under each combination the system
   accepts. A comment or doc calling a combination supported is a claim to check.

Label each finding `[coupled change missing]` when the change should have made it, or
`[pre-existing gap made relevant]` when the gap was there already and this change is what makes it
matter. Say whether the author can fix it in this change, or whether it needs another repository,
another team's code or a decision the author can't make.

For each issue: file:line | what is wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or "no claim" with the harm it causes | what you ran or read that shows it |
the fix
