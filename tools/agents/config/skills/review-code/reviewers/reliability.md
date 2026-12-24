# Reliability

Question: Once this change is deployed and running, what happens when something is slow, fails,
overlaps or grows, and would anyone find out?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/reliability.md`,
   `~/.agents/standards/observability.md`, `~/.agents/standards/instrumentation.md`,
   `~/.agents/standards/async-coordination.md`, `~/.agents/standards/error-handling.md`,
   `~/.agents/standards/deployment.md`, `~/.agents/standards/dependencies.md` and
   `~/.agents/standards/config.md`. Leave how the change is divided into PRs to another reviewer.
   Read how the project handles similar operations in unchanged files.
2. Read the diff, then each changed function in full with its callers up to the program's real entry
   point: the binary, the script the scheduler runs, the handler the framework calls.
3. List every call that leaves the process, every wait, every loop over data that can grow, and
   every path that gives up. For each, say what bounds its time, its size and how many run at once.
4. For each path that gives up, trace whether the entry point can reach it, and what a person then
   sees: the exit code, the log line, the status shown, and whether the rest of the work goes on, is
   skipped or is reported as done. An unreachable failure path protects nothing. Watch for a handler
   that does not catch what it looks like it catches, such as a throw raised before the promise it
   is passed to exists.
5. Check what shipping it needs: a new dependency earns its place, config and environment values
   exist wherever it runs, old and new versions can run side by side, and a change to CI, a
   Dockerfile or a manifest is judged on the whole file, because what it lacks can be the problem.
6. When Context's Expected effect line names an outcome, check it against `deployment.md`'s Shoulds
   on measured changes. The signal that measures it has to record before the change's behaviour
   serves: one this diff adds with the behaviour live has no reading from before, and its fix is to
   ship the signal first. A line reading "promised, none recorded" is a finding.

For each issue: file:line | what is wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or "no claim" with the harm it causes | what you ran or read that shows it |
the fix
