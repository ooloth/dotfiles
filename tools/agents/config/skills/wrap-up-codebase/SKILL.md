---
name: wrap-up-codebase
description: Find everything in the repo that a change made untrue or that would mislead the next agent, and sort each finding into a fix, a question for the user, or a dismissal. Changes nothing itself; the caller acts on the list. Run it once before every push of new work to a feature branch, once before starting the review of a branch that lands by merge, once per session before asking for the commit signal on the session's last change on a default branch, and from wrap-up.
effort: high
model: opus
---

This skill finds and sorts. It edits nothing, commits nothing and posts nothing: whoever invoked it
acts on the list it returns, because what to do with a fix depends on who is waiting.

## The change

On a feature branch, in any repo, the change is the branch against the default branch
(`git diff <default>...HEAD`). Before a later push to a branch already pushed, it is only the
commits about to be pushed (`git diff origin/<branch>...HEAD`). On a default branch, it is the
working tree against `HEAD` plus any commits this session made. Name the range you used in the
list's first line.

## Scope

Start from what the change touched, and follow it outward to whatever a fresh agent would meet that
describes it: comments in distant files, docs (READMEs, CONTRIBUTING), agent instruction files
(defined under "Ask" below), decision records and question files, and callers or tests that rely
on how it works. Search the repo for the names of what the change added, renamed, moved or deleted,
several searches per turn. Judge each file by what it says now, not by what changed in it.

The scope also covers docs in the repo that describe planned or unfinished work this change bears
on: question files in `docs/questions/`, decision records not yet accepted, and anything that says
"future", "planned", "not yet", "TODO" or "WIP". A problem that predates the change goes under
**Out-of-scope problems noticed**, never under Fixes or Asks, however close to the change it sits:
only what this change made untrue or misleading becomes a fix or an ask.

The tracker is out of scope. `wrap-up-backlog` covers tickets.

## Three checks, run at once

The wait is set by the slowest subagent, so build the scope, launch both subagents in one message,
and make your own list while they run. Launch each with the Agent tool's `model` set to `"opus"`,
because what a subagent never reads cannot become a finding. Tell each to make its reads and
searches several per turn, not to spawn subagents of its own, and to report one finding per line as
`location | claim | why it misleads`, beside what its own question and the prose audit ask for, and
nothing else.

**Your own list.** You know what a fresh reader cannot: what you renamed, what you started and did
not finish, which name fitted the first plan but not what got built, and which gotcha you hit that
nothing in the repo records. For each thing the change touched, search for every claim about it.

**A fresh subagent.** Give it the in-scope file list, the command that prints the change and the
checklist below, and nothing from this session. Tell it to read the files itself and to follow them
into related files wherever that helps. Split a long list across several. Ask it: "You are about to
start work in this part of the codebase. Starting from these files, what would you believe that is
not true, what looks unfinished, and what is named or placed in a way that would send you in the
wrong direction? Give a file and line for each."

**A cold reader.** Give it only the repo path, plus any extra question the caller passes. Ask it:
"You are a new agent starting work on the repo at `<path>`, with no prior context. Read what you
would naturally read to orient yourself, starting from whatever entry point you would choose, and
stop once you understand how the repo works. Then report which files you read and in what order,
and what confused you, contradicted itself, looked stale, or would have led you astray if you had
trusted it, with a file and line for each." Orienting from the entry points is what sends it past
the README, the agent instructions and CONTRIBUTING, where stale claims about a change show up.

**A prose audit,** part of your own list and the fresh subagent's. List every comment, docstring
and doc sentence the change adds or edits, one per line, as `location | what it is for | what
could carry it instead`, and keep a sentence only when nothing in the last column could. Prose is
the last resort: nothing checks it, so each sentence is a claim someone keeps true by hand, and a
reader reads all of it to find the part that matters. A reason or tradeoff, a rejected option, or a
fact about a system outside the repo stays even when a test is added beside it, because a test pins
what the code does, never why another option lost or what an outside system does.

Your own list and the fresh subagent both look for:

- Comments, docstrings, READMEs and agent instruction files that are no longer true
- Comments and docs that restate what the code is free to change, such as a value, a structure or
  who calls what, instead of what must hold and why. The fix deletes the restatement or rewrites it
  as the property it serves, as the `documentation.md` Must on stating what must hold asks
- Prose doing a job something a machine checks could do. A rule the code must keep, such as a
  range, an order, a set of allowed values or a name that must match another file, becomes a type,
  an assertion, a validation at startup, a test, a lint rule or a schema or policy check. A warning
  not to change something becomes a test that fails when it changes. Steps a reader must run in
  order become a script or a task-runner target that runs them in that order. The fix names the
  mechanism, where it goes and what it checks, and deletes the prose
- Prose that explains what the code does or what a name means. The fix renames or restructures
  until the code says it, and deletes the prose
- A fact the change writes that is also stated elsewhere, in another file or in the code or config
  itself, whether or not the copies agree yet. The fix keeps it in the one place a reader acting on
  it looks first, usually the file that enforces it, and deletes the other copies or points them
  there
- An explanation of how a platform, library or tool behaves in general, which its own documentation
  already gives. The fix keeps only what is particular to this repo, with a link where a reader
  needs the rest
- Evidence or verification output written into a comment or doc, such as what a log line shows
  when a step worked. It belongs in the PR description
- Prose longer than its job. What survives the checks above is a reason or tradeoff, a rejected
  option, or a fact about a system outside the repo that a reader could not guess, with where to
  check it, and each is as short as it can be, usually one line
- TODOs, stubs, skipped tests, dead code and commented-out code
- Two coexisting ways of doing the same thing, where the next agent could copy the wrong one
- Names of files, functions, types or docs that no longer describe what they hold
- Docs that narrate history (the words `documentation.md` bans, such as "used to", "previously",
  "no longer", "originally") rather than describing the present
- Docs that track work still to do, which the same `documentation.md` Must rules out: an
  unchecked list of steps for one rollout or launch, a cutover section, or a qualifier such as
  "being removed (TICKET)" or "once X lands". Each step becomes a ticket, and the doc is
  rewritten to say what is true now. A procedure a reader repeats, such as rebuilding an
  environment, is not one
- Decision records, question files or standards that the change made stale
- A decision record the change adds or edits that has a problem when examined as **Examining a
  record** in `~/.claude/skills/write-decision-record/SKILL.md` says. A finding there that would
  otherwise be a fix is an ask, as the sort below says
- Learnings that exist only in the conversation and belong in a project doc
- A false claim kept with a correction further down, instead of replaced. The fix states the true
  thing where the topic is first raised, then searches the repo for the same claim elsewhere.
- A question file whose answer now exists elsewhere, still marked open
- A doc that contradicts a recorded decision
- A README or doc describing a check its script does not implement
- A change in progress that is not flagged where a reader will meet it
- In a public repo, a private value, as the repo's own docs define one, copied from a real session
  into an example, name or quote: a work channel name, ticket key or project
  name, a colleague, or a Slack ID. The correction replaces the value with a generic made-up one
  and keeps the rest of the text

Check every subagent finding against the files before keeping it.

## Sort each finding

Number every finding as it arrives, from your own list and every subagent, each prose audit line
that something else could carry included, and keep the numbered list in a file in a folder from
`mktemp -d`, one line each. Each line ends with one outcome: `fix`, `ask`, `dismissed`,
`out of scope`, or `merged into <n>` when another number covers the same thing. A sentence the prose
audit keeps gets no number, but is counted. When one part of a finding is a fix and another an ask,
each part gets its own number.

**Fix:** there is one clearly correct answer. The test is whether applying it requires the user to
make a choice; if not, it is a fix. Obvious corrections, consistency with the pattern used
everywhere else, and the mechanical part of a mixed finding are all fixes. A fix carries the exact
edit: the file, the old text and the new text.

**Ask:** the right answer depends on a decision only the user can make. Several valid approaches
depend on requirements or preferences; the fix would change a public interface, a data shape or a
contract; or it needs intent only the user has. A finding in an agent instruction file that would
otherwise be a fix is an ask, because editing one waits for the user's approval. An agent
instruction file is any file the list under "These stop the loop" in the global `CLAUDE.md` names.
Answer every analytical sub-question yourself, by reading or by a read-only query, so the ask is
only the decision: never ask whether something is a bug. Each ask gives at least two lettered
options with what each would do, and marks one recommended.

When a finding has a mechanical part and a decision, the mechanical part is a fix and only the
decision is an ask, except in an agent instruction file, where the whole finding is one ask, its
mechanical part included.

**Dismiss:** a finding that does not hold up against the files, with what shows that, or one whose
fix would cost more than the harm it prevents, with both the cost and the harm named, in an agent
instruction file too. That a finding is small is never the reason: a small fix is still a fix. A fix
too large for this change is an ask that offers a ticket.

## Return

One list, in this order. Each entry opens with its number and names the numbers merged into it:

1. **The cold read:** the files it read in order, and its answer to any extra question the caller
   passed.
2. **Fixes,** each with its location, what misleads, and the exact edit. Lead with whatever would
   actively mislead: a confident wrong signal before a gap, because a gap announces itself.
3. **Asks,** each with its location, what misleads, and its lettered options with one recommended.
4. **Dismissed,** one line for each, with its own reason. Never sum up several as a group or a
   count. The caller shows this section and the count to the user, who can overrule any of them.
5. **Out-of-scope problems noticed,** listed briefly.
6. **The count,** such as "83: 51 fixes, 6 asks, 9 dismissed, 14 merged, 3 out of scope", taken from
   the file with a command. Beside it, say how many findings each subagent returned and how many of
   its lines are in the file, and how many sentences the prose audit kept. A line with no outcome is
   settled before returning.
