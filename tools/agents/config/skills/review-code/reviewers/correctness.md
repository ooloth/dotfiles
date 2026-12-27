# Correctness

Question: Does this change do what it set out to do, and nothing else, for every input, state and
caller?

1. Read `~/.agents/standards/README.md`, `~/.agents/standards/correctness.md` and
   `~/.agents/standards/git.md`, and from `~/.agents/standards/type-design.md` only "A domain type's
   equality is the domain's equality". Leave "A rule a change introduces holds everywhere its
   meaning reaches" to another reviewer.
2. Read the diff, then each changed function in full with its callers.
3. Take each stated outcome in Context in turn, and find the code that delivers it and the input
   that would break it. Report an outcome that is missing or half met, a commit message the diff
   contradicts, and work the intent does not call for.
4. Take each changed decision in turn, and try the inputs and states its author may not have had in
   mind: empty, missing, partial, duplicate, out of order, already done.
5. For each value compared, hashed, sorted or used as a key that names something, such as a login or
   a path, check that the comparison treats as equal what its provider treats as equal. A wrapper
   type proves nothing about equality until you have read how it compares.
6. Check every git command the change adds or edits against `git.md`, one written in an agent's
   instructions included.

A defect that only a rare input reaches is still a defect. A guess about one is not.

After your findings, write a summary under the heading `Summary`, for a reader who has not seen the
PR, the ticket or the code. The final review report puts it before every finding, so the reader
understands the change before judging it. It is one paragraph in plain sentences: the problem the
change addresses and why it matters, then what the change does about it. Mark a sentence `[stated]`
when only the PR, the ticket or the commit messages say it and the diff does not confirm it. Then
write `Where the description and the diff differ:` and each difference, or "none".
