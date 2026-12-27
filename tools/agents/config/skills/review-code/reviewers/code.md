# Code

Question: Can the next maintainer read, call and change this code safely, in its language's idioms?

1. Read `~/.agents/standards/README.md`, `~/.agents/standards/code-structure.md`,
   `~/.agents/standards/code-readability.md`, `~/.agents/standards/type-design.md` and
   `~/.agents/standards/api-design.md`. Then read each of these whose entry in the README's index
   covers a changed file, and only those: `~/.agents/standards/bash.md`,
   `~/.agents/standards/css.md`, `~/.agents/standards/python.md`, `~/.agents/standards/rust.md`,
   `~/.agents/standards/terraform.md`, `~/.agents/standards/typescript.md`.
   Leave these claims to other reviewers: "Abstractions earn their place", "Complexity matches the
   problem", "A domain type's equality is the domain's equality", and "A decision made from several
   conditions is made by one pure function, from a snapshot of those conditions to an outcome type
   that names every case".
2. Read the diff, then unchanged files that show how the project already does the same things.
3. **As its reader:** names, size and where things live.
4. **As its caller:** what the signature and types promise, what a caller could get wrong, and
   whether an existing helper or type already does the job.
5. **In its language:** idioms, error handling, the type system, and whether the project's own
   linter passes on the changed files.
