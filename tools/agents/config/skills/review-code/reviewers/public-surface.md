# Public Surface

Question: From the caller's perspective, is this code well-designed and discoverable?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/type-design.md`,
   `~/.agents/standards/api-design.md`, and `~/.agents/standards/documentation.md`. If the project
   has a CLI binary or command-line interface, also load `~/.agents/standards/cli-design.md`. Use
   these standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/,
   style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed.
4. Find all documentation that could be affected: .md files, help text, docstrings, CLI --help
   output, code comments in changed files.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or 'no claim' with the harm it causes | specific fix
If the public surface is well-designed and documented, report "Public surface is well-designed and
documented."
