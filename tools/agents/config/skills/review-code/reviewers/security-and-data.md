# Security and Data

Question: Is data protected from external threats, personal data mishandling, and write-time
corruption?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/security.md`,
   `~/.agents/standards/privacy.md`, and `~/.agents/standards/data-integrity.md`. Use these
   standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/,
   style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed, then read surrounding context.
4. If database models or migrations changed, read them in full.
5. Check every surface the change touches that `security.md` lists under In scope, such as a script,
   CI job or setup doc that handles a secret, or an agent session and its tool permissions, against
   the `security.md` claims for that surface, and not only the data the change stores.
6. For PR scope, open every image in the PR description (the signed URLs are in `gh api
   repos/<owner>/<repo>/pulls/<n> -H "Accept: application/vnd.github.html+json" -q .body_html`) and
   read the description's pasted output. Judge each against the repo's own data classification: a
   value, count, name or screenshot read from data the repo restricts is a finding even when no
   identifier appears, because the classification covers the data, not only its labels. If the
   repo's rules forbid this session from viewing that data, say so and stop rather than opening it.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or 'no claim' with the harm it causes | specific fix
Only report actual violations, not theoretical what-ifs. A flaw that only a rare or crafted input
reaches is an actual violation.
If no concerns found, report "No security or data concerns identified."
