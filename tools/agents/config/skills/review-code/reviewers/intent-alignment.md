# Intent Alignment

Question: Does the implementation actually achieve the stated intent of this change?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/correctness.md`. Use these
   standards as your evaluation criteria.
2. Run the diff command from Context to read what changed.
3. Compare the diff carefully against the Problem, Approach, and Key outcomes in the Context block.

Look for gaps between stated intent and actual implementation:
- Does the code fully address the stated problem, or only partially?
- Are there stated outcomes not implemented or only half-implemented?
- Are there edge cases implied by the problem statement that the implementation ignores?
- Are there implicit requirements from the problem domain that the implementation misses, even if
  not explicitly stated?

Also check for drift:
- Does the code do things unrelated to the stated intent? (scope creep, unrelated refactoring
  bundled in)
- Are commit messages consistent with what the diff actually changes?

For each gap: what the stated intent says | what the implementation actually does | what's missing
or misaligned
If implementation matches intent: report "Implementation aligns with stated intent."

After your findings, write a summary under the heading `Summary`, for a reader who has not seen the
PR, the ticket or the code. The final review report puts it before every finding, so the reader
understands the change before judging it. It is one paragraph in plain sentences: the problem the
change addresses and why it matters, then what the change does about it. Mark a sentence `[stated]`
when only the PR, the ticket or the commit messages say it and the diff does not confirm it. Then
write `Where the description and the diff differ:` and each difference, or "none".
