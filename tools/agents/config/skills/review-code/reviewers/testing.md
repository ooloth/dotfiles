# Testing

Question: Is the test suite trustworthy and sufficient to catch regressions in this change?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/testing.md`. Use these standards
   as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/,
   style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed.
4. Find and read the corresponding test files (new and existing).
5. Read 2-3 existing test files to understand the project's test conventions and style.

Coverage:
- Are critical paths tested? (auth, payments, data integrity, error paths)
- Specify exact missing cases: not "add tests" but "add tests for: expired token, missing token,
  wrong signature"
- For a test stage in a Dockerfile, whether the change adds it or you recommend one, check that the
  final stage depends on it or that the pipeline builds it as a target, reading the pipeline config
  wherever you can: BuildKit skips a stage nothing depends on (`deployment.md`, the Should on test
  stages in a multi-stage Dockerfile).

Sensitivity:
- For each test the change adds or rewrites whose name or docstring says what it guards (a property,
  a commit, a rollback, an isolation), name the line of code it guards and a one-line break of that
  line: delete the commit, drop the savepoint, skip the reset, return a constant.
- Make the cheapest breaks, at most three, and run only the test that should catch each. Make them
  in a copy of the review checkout, never in the checkout itself.
- A test that still passes under its break is a finding: name the test, the break, and why its setup
  cannot produce the failure (a shared session, a fixture that raises before writing, an environment
  that never holds the guarded value).

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or 'no claim' with the harm it causes | specific fix
If tests are well-designed, report "Test design is solid and coverage is appropriate."
