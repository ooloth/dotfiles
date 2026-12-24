# Correctness

Question: Does this code behave correctly across all inputs, states, and callers?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/correctness.md` and
   `~/.agents/standards/error-handling.md`, and from `~/.agents/standards/type-design.md` only the
   Must headed "A domain type's equality is the domain's equality". Use these standards as your
   evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/,
   style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed. For files under 500 lines, read the full
   file. For larger files, read each changed section plus ~30 lines of context.
4. Read 2-3 similar unchanged files to understand existing patterns for error handling and
   validation.
5. For each value the diff compares, hashes, sorts or uses as a key that names something, such as a
   login, an email address, a hostname, a token or a path, find what the domain treats as the same
   value, from the project's docs or the provider's, and check that the comparison follows it,
   whether it is written inline or comes from the type's equality. A wrapper type proves nothing
   about equality until you have read how it compares.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or 'no claim' with the harm it causes | concrete impact | specific fix
Skip theoretical what-ifs — report actual problems in the code. A defect that only a rare or crafted
input reaches is an actual problem.
