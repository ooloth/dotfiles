# Code

Question: Can the next maintainer read, call and change this code safely, in its language's idioms?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

1. Read `~/.agents/standards/README.md`, `~/.agents/standards/code-structure.md`,
   `~/.agents/standards/code-readability.md`, `~/.agents/standards/type-design.md` and
   `~/.agents/standards/api-design.md`. Then read each of these whose entry in the README's index
   covers a changed file, and only those: `~/.agents/standards/bash.md`,
   `~/.agents/standards/css.md`, `~/.agents/standards/python.md`, `~/.agents/standards/rust.md`,
   `~/.agents/standards/terraform.md`, `~/.agents/standards/typescript.md`.
2. Read the project's own docs that set rules for this code, then the diff, then unchanged files
   that show how the project already does the same things.
3. **As its reader:** names, size and where things live.
4. **As its caller:** what the signature and types promise, what a caller could get wrong, and
   whether an existing helper or type already does the job.
5. **As the one who changes it next:** for every decision the change makes, ask whether it is made
   from conditions spread across handlers, flags, optional values read as state or early returns,
   where one function returning an explicit outcome type would make the combinations nobody listed
   impossible. Name the implicit state machine and the type it would become.
6. **In its language:** idioms, error handling, the type system, and whether the project's own
   linter passes on the changed files.

For each issue: file:line | what is wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or "no claim" with the harm it causes | what you ran or read that shows it |
the fix
