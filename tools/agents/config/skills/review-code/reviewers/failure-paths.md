# Failure Paths

Question: For each failure path this change adds or moves — a throw, a non-zero exit, an error
return, a new branch that gives up — is it reachable from the program's real entry point, and when
it fires, what does the process observably do?

**Answer the question path by path first, then report every issue you would act on, most severe
first, one or two lines each. List anything you considered and rejected in one line each. If the
change adds no failure path, say so in one sentence and stop.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/error-handling.md`,
   `~/.agents/standards/reliability.md`, `~/.agents/standards/observability.md`,
   `~/.agents/standards/instrumentation.md`, and `~/.agents/standards/async-coordination.md`. Use
   these as your evaluation criteria.
2. Run the diff command from Context. List every failure path the diff adds or relocates. A path
   that merely changes its message is not one; a path that changes when, whether, or how loudly it
   fires is.
3. For each path, find the program's real entry point (the binary, the `main`, the script the
   scheduler runs, the handler the framework calls) and trace whether anything reachable from it
   reaches that path. Grep for importers of the module, then importers of those. Say plainly when
   nothing does: an unreachable failure path protects nothing, however correct it looks.
4. For each reachable path, read the enclosing function IN FULL plus its callers, and determine what
   actually happens when it fires. Name the observable outcome: exit code, what appears in logs, and
   whether remaining work continues, is skipped, or is silently reported as success.
5. Check specifically for handlers that do not catch what they look like they catch: a synchronous
   throw evaluated while building an argument, before the promise/future it is passed to exists; a
   throw in a constructor or at module load; an error raised outside the `try` that visually
   surrounds it; a rejected promise nothing awaits.
6. Judge each outcome against Context's Problem and Key outcomes. A change whose stated point is
   failing earlier or louder has not delivered it if the failure is caught and logged deep in the
   stack, or if the process still exits 0.

For each issue: file:line | the path | reachable from where, or not at all | what the process
actually does | why that is wrong given the intent | the claim it breaks (bold lead and file) and
its tier (Must/Should/Consider), or 'no claim' with the harm it causes
