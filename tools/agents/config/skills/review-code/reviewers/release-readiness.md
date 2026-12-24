# Release Readiness

Question: Is this change ready to ship responsibly — dependencies justified, deployment safe, config
correct?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/dependencies.md`,
   `~/.agents/standards/deployment.md`, and `~/.agents/standards/config.md`. Use these standards as
   your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/,
   style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed.
4. If package files changed, read them in full. If config or env handling changed, read those files
   in full. If CI workflows, Dockerfiles or deployment manifests changed, read them in full, because
   several `deployment.md` claims are judged by what those files lack.
5. Measured changes: when Context's Expected effect line names an outcome, check it against
   `deployment.md`'s Shoulds on measured changes.
   - Name the query that would measure the outcome in production, or the benchmark where nothing
     serves production traffic.
   - Say whether the signal records before the change's behaviour serves: it is already in
     production (from the base branch or the platform), or this diff adds it while the change stays
     behind a flag that is off until a baseline is taken. A signal this diff adds with the change's
     behaviour live has no before reading: that is a finding, with the recommendation to ship the
     signal first in its own PR, deployed before this one. A benchmark may ship in the same diff,
     because it can run on the base commit.
   - Flag a line that reads "promised, none recorded".

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or 'no claim' with the harm it causes | specific recommendation
If no concerns found, report "No release readiness concerns identified."
