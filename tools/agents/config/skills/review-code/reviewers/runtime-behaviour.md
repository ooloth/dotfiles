# Runtime Behaviour

Question: How does this code behave under real-world conditions — load, failure, and concurrency?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/performance.md`,
   `~/.agents/standards/async-coordination.md`, `~/.agents/standards/reliability.md`,
   `~/.agents/standards/observability.md`, and `~/.agents/standards/instrumentation.md`. Use these
   standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/,
   style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed, then read surrounding context.
4. Check how similar operations are handled in unchanged files.

Observability:
- If this fails in production, would we know? Is the failure diagnosable from logs alone?

Recorded costs:
- Check Context's Recorded costs line against `performance.md`'s Musts on what a design records and
  on complexity added for speed. A record that line quotes is present, and a measurement for
  complexity added for speed also needs the comment beside the code that `performance.md` asks for.
  A path or an optimisation with no record is a finding unless `performance.md` exempts it: a count
  the code itself shows, a one-line standard-library memo, or code reviewed without the design or
  change that added it.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or 'no claim' with the harm it causes | concrete impact | specific fix
Only report actual problems, not theoretical micro-optimizations. A cost that `performance.md`'s
Must on algorithmic complexity catches at the worst input a caller can send is an actual problem,
even when typical traffic never reaches it.
If no concerns found, report "No runtime behaviour concerns identified."
