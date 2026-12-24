# Correctness

Question: Does this change do what it set out to do, and nothing else, for every input, state and
caller?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

1. Read `~/.agents/standards/README.md`, `~/.agents/standards/correctness.md` and
   `~/.agents/standards/git.md`, and from `~/.agents/standards/type-design.md` the Must headed "A
   domain type's equality is the domain's equality". Read the project's own docs that set rules for
   this code.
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

For each issue: file:line | what is wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or "no claim" with the harm it causes | what you ran or read that shows it |
the fix

After your findings, write a summary under the heading `Summary`, for a reader who has not seen the
PR, the ticket or the code. The final review report puts it before every finding, so the reader
understands the change before judging it. It is one paragraph in plain sentences: the problem the
change addresses and why it matters, then what the change does about it. Mark a sentence `[stated]`
when only the PR, the ticket or the commit messages say it and the diff does not confirm it. Then
write `Where the description and the diff differ:` and each difference, or "none".
