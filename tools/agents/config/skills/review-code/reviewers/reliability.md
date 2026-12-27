# Reliability

Question: Once this change is deployed and running, what happens when something is slow, fails,
overlaps or grows, and would anyone find out?

1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/reliability.md`,
   `~/.agents/standards/observability.md`, `~/.agents/standards/instrumentation.md`,
   `~/.agents/standards/async-coordination.md`, `~/.agents/standards/error-handling.md`,
   `~/.agents/standards/deployment.md`, `~/.agents/standards/dependencies.md` and
   `~/.agents/standards/config.md`. Leave these claims to other reviewers: "A large change ships as
   thin vertical slices, each verified end to end before the next builds on it", "A change couples
   independent designs only when separating them would gain nothing", and "Every combination of
   switches the system accepts is one every consumer of those switches handles". Read how the
   project handles similar operations in unchanged files.
2. Read the diff, then each changed function in full with its callers up to the program's real entry
   point: the binary, the script the scheduler runs, the handler the framework calls. Read a
   procedure an agent or a person follows, such as a skill or a runbook, the same way: its entry
   point is what starts it, and its steps, waits, retries and refusals are its code.
3. List every call that leaves the process, every wait, every loop over data that can grow, and
   every path that gives up. For each, say what bounds its time, its size and how many run at once.
4. For each path that gives up, trace whether the entry point can reach it, and what a person then
   sees: the exit code, the log line, the status shown, and whether the rest of the work goes on, is
   skipped or is reported as done. An unreachable failure path protects nothing. Watch for a handler
   that does not catch what it looks like it catches, such as an error thrown while building the
   argument to an async call, before there is a promise whose handler could see it.
5. Check what shipping it needs: a new dependency earns its place, config and environment values
   exist wherever it runs, old and new versions can run side by side, and a change to CI, a
   Dockerfile or a manifest is judged on the whole file, because what it lacks can be the problem.
6. When Context's Expected effect line names an outcome, check it against `deployment.md`'s Shoulds
   on measured changes. A line reading "promised, none recorded" is a finding.
