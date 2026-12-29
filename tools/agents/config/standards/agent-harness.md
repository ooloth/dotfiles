# Project Harness

A project's harness is sound when an agent encountering it for the first time
can understand its purpose, verify its own work by observing the running
system, and know what constraints govern its decisions — without asking the
author.

## Must

**A project context file exists and states what the project builds and why.**
`CLAUDE.md`, `AGENTS.md`, or an equivalent file is present at the repo root.
An agent reading only that file understands the system's purpose, domain, and
the problem it solves. The file is not a changelog or a setup guide — it is
an orientation document.

**How to run the project's checks is documented or discoverable.**
The commands to run tests, linting, type checking, and builds are stated
explicitly or reachable from a standard entry point. An agent can verify its
changes without asking what to run.

**Non-obvious constraints are stated explicitly.**
Gotchas, forbidden patterns, intentional deviations from convention, and
decisions that would surprise a competent agent are written down. An agent
should not have to discover these by making mistakes.

**A documented way to invoke the running system locally exists.**
The agent can exercise real code paths — not only run tests. A CLI command,
script, or documented invocation sequence lets the agent observe what the
system actually does, not only what tests assert it should do.
That invocation brings the system to a running, healthy state from whatever state it is in
(stopped, already running, or stuck), so the agent never has to work out which.

## Should

**An instruction that governs an act is loaded at that act, not at session start.**
Memory of a rule decays over a session, and work built on the paraphrase looks
compliant while breaking the rule. Four mechanisms, in order of reliability:
check what can be checked, put the load step inside the procedure where it is
needed, phrase triggers as recurring rather than preconditional, and keep the
rules short enough that re-reading is cheap.

**A project's context file holds only what every session needs, and names where the rest is.**
A harness loads the file into every request, so a section about one part of the system costs every
session that works on another part, and competes for attention with the rules that apply to all of
them. The file holds the project's purpose, its check commands, the constraints any change can
break, and a table of where the docs are. Guidance for one part, such as how to run one job safely,
lives in a README beside that part's code, where the table points, so a session working there reads
it when it starts that work.

**A fact a shared skill needs about one project lives in that project's docs, not in a copy of the
skill kept in that project.**
Copies of one skill kept in several projects drift apart: an improvement made in one copy never
reaches the others, and each copy's project facts reach only the sessions that run it. The shared
skill reads the project's context file and the docs it points to, and the project states there
what the skill needs, such as where work is tracked, how it is ordered and what makes a delay
costly, where every agent and maintainer reads it. A shared skill that does not yet read those docs
gains the step that reads them, rather than gaining a copy. A skill scoped to one project holds a
procedure no other project runs, not project facts wrapped around a shared procedure.

**A change to an agent instruction file is verified by replaying the failing
input through a fresh agent.**
Re-reading the edited file confirms only that it says what its author meant.
What matters is what an agent carrying no memory of the discussion does with
it, and that is observable: an ephemeral agent given only the instruction
files and the exact input that failed produces a result the author can hold
against the original failure. The replay uses the input that failed rather
than a friendly one, withholds the expected answer from the agent, and runs
again after every subsequent edit, since a result already reported describes
a file state that no longer exists. One input passing can be luck or wording
that fits only that input, so two or three variations of it run too. Where the
result is a count, such as how many problems an agent reports, each input runs
several times against both versions, because the same input can give very
different counts from one run to the next. The same
inputs also run against the file as it was before the change, and the change
counts as verified only where the new file does better than the old one; an
agent that already behaves well without the change shows the change is not
what produced the result. This is the closest an instruction file gets to a
test, and instruction files are otherwise unverified.

**A replay of a change to a project's instruction files runs in a new session, started the way the
real session starts, in the checkout that holds the change.**
Only that session loads the changed files the way a future session will: by itself, from the
checkout, with nothing carried over from the session that made the change. An agent started from
the session that made the change can carry that session's context, including the older instruction
files of the directory it began in, so a good result may come from what it inherited rather than
from the change. The replay runs under every condition that decides what the real session can do,
read or reach, and no broader ones, such as its permission mode, allowed tools, settings from every
source, sandbox, credentials and whether a person is there to answer. Starting it through the
launcher that starts the real session, where one exists, matches these together. Where a condition
cannot be matched, such as a session that runs only in the cloud, the replay records how it
differs. A stricter launch can refuse a tool call the instructions need and end the replay before
the behaviour under test, and a broader one can let through what the real session would refuse.

A write or send the replay must not make, such as a comment on a real ticket, is refused by
narrower credentials rather than a stricter launch, and a probe shows it refused before the replay
starts, as the Should on the sandbox and permission rules around an unattended session describes.
The replay records the command that started it, the settings sources it loaded, and every command
its session refused, whatever refused it. A refused command shows only that the agent chose it,
never that its result would have led to the right answer.

**A claim about how an instruction will behave is replayed before it is argued
from.**
Predicting that an instruction would be ignored, read too broadly, or filled in
as busywork is a claim about an observable thing, and the observation costs one
ephemeral agent and the input in question. Argued rather than run, the
prediction decides what gets written while never being checked, and it is
indistinguishable from taste to everyone including its author. The procedure is
the replay above, run before the decision instead of after it: give an agent
carrying no memory of the discussion the instruction as it would be written and
the input that would test it, withhold the expected answer, and read what it
does.

**A change that starts sessions or processes on its own has run once on the real
system before it counts as done.**
A replay against fake commands shows only what the fakes were written to show.
What the real harness asks interactively, such as Claude Code's question about
trusting a folder it has not opened before, appears in no fake, so a session
that would stop there passes every replay and then waits unseen. One run on the
real system, with its output read back, such as the new tab's screen, is what
shows the chain gets as far as doing its work. When that run is impossible, the
change is reported as unproven on the real system, with what to run and what to
look for.

**A session that starts other sessions learns their state from what their harness reports, never
from their screen, and never reads a turn ending as their work finishing.**
A full-screen agent's screen holds only what shows now, so a report longer than the screen, or a
question asked since the last look, is lost to a screen read, and the parent concludes from whatever
happened to be showing. The child's harness reports each change of state as it happens, such as
working, waiting at a question or a permission prompt, ending a turn or exiting, and its transcript
holds everything it said. A turn ending says only that the child stopped for now: a child that asks
a question or finishes one step ends its turn the same way as one that finished the work. So the
child names its outcome in the first line of a message to the parent, the parent wakes on each
reported change rather than checking on a schedule, and the parent checks a finished child's result
itself before relying on it.

**The sandbox and permission rules around an unattended session are shown to hold by what the
running session is refused, not by the settings written for it.**
A check of the settings file a script wrote shows only what that file says. The session runs with
every settings source merged: the user's broader allow rules combine with the file's narrow ones,
a project's committed hooks run outside the sandbox, and a file that fails validation can be
dropped without an error. Each of these leaves the written file looking correct while the rule it
states is not in force. So before the session starts, a short probe with the same settings, folder
and flags tries each kind of action the rules forbid, such as a read, a write and a connection, by
every route the session has to it, such as each credential that could make the write, and the
session runs only when the probe's own transcript shows each one attempted and refused. A probe
that skipped an action or a route shows nothing about it, so it stops the session too.

**Work a hook starts that has to finish after the session does runs as a detached process.**
A harness can end a hook that is still running when its session exits, even one it was told to run
in the background, as Claude Code does when a headless run ends. The work then stops partway, with
nothing to say so, and only when the session exits soon after the hook starts, so a test in a
session that stays open passes. A hook that starts a detached process, with its output redirected
away from the hook's own, and returns at once leaves the work to finish and the session free to go
on, as [Claude Code's hooks reference](https://code.claude.com/docs/en/hooks) advises (read
2026-12-29). The hook's status then says nothing about that work, so the work has its own deadline
and records its own failure where someone will see it. The change records the work finishing after a
session that exited straight after the hook ran.

**A hook that does side work fails with a status that blocks nothing.**
A hook's exit status can be an instruction to the harness. In Claude Code, status 2 keeps the agent
working when the hook runs at the end of a turn, and refuses the call when it runs before a tool
([hooks reference](https://code.claude.com/docs/en/hooks), read 2026-12-29). The program that runs
the hook can use the same status for its own errors, as `uv` does when it finds no matching Python,
so a broken install would send the agent back to work at the end of every turn. So the hook's
command turns every failure into a status that blocks nothing on the event it runs on and still
reports a failure, because a status of 0 would hide it. In Claude Code that is 1 on most events, and
the reference's table of events says where it is not. Where an event ignores the status, the hook
records its failure another way.

**A hook whose job is to block also blocks when it fails, where the harness allows it.**
A guard that crashes, cannot start or runs out of time has checked nothing, and a harness can let
the action through, as Claude Code does on most events unless the hook sets `onFailure: "block"`
([hooks reference](https://code.claude.com/docs/en/hooks), read 2026-12-29). The setting has no
effect on a hook that runs in the background, so a guard never does. It has none on an event that
ends the agent's work either, such as `Stop`, because the agent cannot repair the guard, and
blocking on every failure would hold it at work. There the guard reports its own failure where a
person sees it and lets the work end. The change records the guard blocking when its script is
missing and when it runs out of time, or its report of each where the event cannot block.

**A file a later session resumes from holds what that session would otherwise get wrong or redo,
and nothing else.**
A session that resumes from a file trusts what it finds there and skips what it does not, so each
part of the file is tested by what goes wrong on resume without it. The user's goal in their own
words stays, because the work was chosen against it. Each item's state stays, with when it was last
read, so staleness shows. The reason behind an order stays, so the order is not reshuffled for
nothing. What was left out stays, with why, so it is not read again and added back. Questions still
open stay, so an answer can be matched to them. A history of changes, a record of past agreements
and anything a ticket already holds fail the test, and each makes the file slower to read and
quicker to go stale. A file saved after every reply makes ending a session cost nothing.

**A session starts a branch in a worktree of its own, not in a checkout another session may be
using.**
Switching branches in a shared checkout moves every other session in it onto the new branch: their
uncommitted changes go with it, and their next commit lands there instead of where they meant it
to. Nothing warns either session. `git worktree add` gives the branch its own directory, and the
shared checkout stays on the branch its other sessions expect. A project whose checks need files
beside the checkout, such as a sibling repo that a tracked relative link points into, says so where
its worktree setup is documented.

**Evidence an agent reports is written by the tool that observed it, and the report quotes it
from there.**
An agent that retypes a command's output can trim it, misremember it, or leave out the run that
cut against its conclusion, and a reader can't tell, because a retyped quote looks the same as a
faithful one. So each command and its raw output are saved as they run, with the artifact they
observed named beside them. The report quotes the saved files and lists every observation it
doesn't cite. The exception is an observation no tool can capture, such as a person reading a
device's screen, which the report labels as reported by that person.

**Usage patterns are described.**
How users or callers interact with the system is documented. An agent
understands the intended interaction model — what inputs the system accepts,
what outputs it produces, and what a typical session looks like.

**Key domain concepts are defined.**
Terms, entities, and relationships that a general-purpose agent might
misunderstand or map incorrectly to general programming concepts are
explained. An agent that misunderstands the domain will make plausible but
wrong decisions.

**Non-obvious architectural decisions are recorded with rationale.**
When the structure of the codebase reflects a deliberate tradeoff — a chosen
pattern, a rejected alternative, a constraint imposed by context — the reason
is written down. An agent that understands the why is less likely to
accidentally undo it.

**Agent tool permissions are explicitly configured.**
The harness states what operations are permitted and disallowed — file paths
the agent should not touch, commands it should not run, external systems it
should not call. Explicit configuration is more reliable than convention.

**The harness surfaces check failures automatically during agent sessions.**
When an agent's changes break a test, fail a lint rule, or violate a build
constraint, the failure is visible to the agent in the same session without
requiring human intervention. The mechanism — hooks, a mandatory check step,
a CI result the agent is instructed to read — is not prescribed; what matters
is that the agent can observe and self-correct.

**Observability signals are documented and discoverable.**
Logs, traces, and metrics the system emits are described: where they appear,
what format they use, and what the key fields mean. An agent should not need
to grep source code to discover that signals exist or to understand what they
say.

**The signals are rich enough to diagnose failures from the outside in.**
When a code path misbehaves at runtime, an agent reading logs or traces can
identify the cause without reading implementation code. This is the critical
distinction from tests: tests validate what the author thought to check;
runtime signals reveal what actually happened. Sparse or unstructured signals
force the agent back to static analysis, losing the validation power of a
running system.

**The agent is told how to trigger specific code paths.**
Beyond "run the test suite", the harness documents how to exercise particular
behaviours — "to test the auth flow, invoke X; to verify cache behaviour,
do Y." This lets the agent validate a hypothesis empirically rather than
only statically.

**Any state a bug depends on can be recreated from a command or a URL.**
Where a failure depends on state, such as a position in a game, a half-filled form, a component's
props or a very large record, that state can be set exactly from arguments or query parameters.
The agent then reproduces the same case on every run, and a person can hand it over as one link
or command. A reproduction that depends on clicking through the app to get there is slow and
differs each time.

**An agent reaches any signed-in screen in development without a person's credentials.**
Where the running system sits behind a login, development has a shortcut that signs an agent in
as a named test user in one step, such as a development-only route, and the project's context
file says how to use it. The shortcut exists only in development builds, and a check that runs
fails if it is reachable in any deployed environment.

**An agent asked to form a view of its own is given anyone else's only once its own is saved.**
An agent that has read an answer tends to repeat it or excuse it, and its report may not say so.
Calling the review independent does not prevent this, and neither does asking for the agent's own
list first, because an agent that holds a path can open it at any time. What the agent was asked
decides what it is given and when, by the first of these that fits:

- **Never:** a verdict on the work that it was not asked to check, such as the author's confidence
  in it or an earlier reviewer's findings.
- **Once its own view is saved to a file:** an answer to a question it must first answer itself, or
  an argument for that answer, such as a draft's options and the reasons for its choice. The first
  message neither holds nor names this material, and a second message sends it once the file
  exists. Where no second message can be sent, the prompt marks the material's path to be opened
  only after that file is written.
- **From the start:** everything else it needs, including the thing it was asked to judge, such as
  a draft to attack or a finding to check, and the requirements it judges that thing against.

**A judgement by one agent that decides an outcome alone is made again by a second agent that has
not seen it.**
Where one judgement decides something that is costly to get wrong, such as whether a change can
merge, a single borderline call flips the outcome from one run to the next. Clearer wording makes
those calls rarer and cannot remove them. An agent shown the first judgement tends to return it, so
the second is given the same facts and never learns that a first exists. It gets those facts in
full, in the words of whoever found them, because a summary can leave out what the judgement rests
on. Where the two disagree, a person decides, and sees both reasons. The second judgement is made
only for the calls that would decide the outcome, so its cost stays small beside the work it checks.

**A prompt that sends an agent to files says which hold instructions and which hold data.**
An agent told to follow everything it reads will also follow text an outsider wrote, such as a PR
description quoted in a context file.

## Consider

**The project's maturity is indicated.**
An agent should know whether it is working on a prototype, an internal tool,
or a production system. That context changes how aggressively Should
violations should be treated and how much churn is acceptable.

**Health check and status reads are commands the agent can run.**
A quick invocation the agent can run to assess overall system state, before and after a change,
is described. So is each read a person otherwise makes by hand to answer an operational question,
such as which version is deployed, which flags are on for a user, or which users hit an error. A
health check provides a fast outside-in signal that the system is behaving normally.

**Representative output is documented.**
Example log lines, trace snippets, or metric values under normal conditions
are recorded. An agent that has never run the system can recognise a normal
signal versus an anomalous one without needing to run it first.

**External integrations and non-obvious runtime dependencies are catalogued.**
Services, APIs, or environment conditions the system depends on at runtime
are listed. An agent that doesn't know a dependency exists cannot account for
its absence or failure.

**Cross-harness compatibility is maintained.**
If agent tools other than the primary harness are used alongside it, their
config files are symlinked to the canonical equivalents rather than
maintained separately — for example, `AGENTS.md` → `CLAUDE.md` and
`.agents/skills` → `.claude/skills`. A single source of truth prevents the
two from drifting.

## In scope

- `CLAUDE.md`, `AGENTS.md`, and any equivalent project context files
- `.claude/`, `.agents/`, and equivalent harness config directories
- Hooks and the scripts they run
- Skills, subagent definitions, routines, and any prompt that starts another agent
- `README.md` at the repo root
- Files under `docs/` or equivalent documentation directories

## Out of scope

- Production monitoring dashboards not accessible during local development
- Observability infrastructure the project does not own or configure
- Third-party tool configuration files unrelated to agent interaction
