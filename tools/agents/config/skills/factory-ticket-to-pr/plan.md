# Planning stage

The ticket is the first argument, and `plan-only` may follow it. Tell every subagent also to change
nothing in the repo.

## 1. Check the inputs

Create the run folder and start `run.md` with its header and a `plan` section, as "The run
record" in `SKILL.md` says.

Read the ticket with all its comments
(`gh issue view <n> -R <repo> --json title,body,comments,parent`). When `parent` is set, read that
issue with its comments too. If it already has an approach or design comment, stop, as "Stop only
here" in `SKILL.md` says: this skill plans tickets that have none.

## 2. Approach: three lenses, reconciled, then challenged

### Three runs, one lens each

Spawn three subagents in one message. Give each the ticket reference, the repo path, the path of
the `discuss` skill (`~/.claude/skills/discuss/SKILL.md`) and one lens: **safety**, **performance**
or **experience**, as `~/.agents/standards/decision-making.md` defines their maximums. Tell each to:

- follow the skill's Phases 1 to 3, stating its recommended answer wherever the skill says to ask;
- consider only options that meet every binding property, and among those find the ones that come
  closest to its lens's maximum. If its lens does not bind on this ticket, say so in one line and
  use the lens **smallest change** instead: the fewest behaviours changed, files touched and lines
  that still meet every binding property;
- return each option in the same form: the mechanism in one line, how it delivers each binding
  property, its effect on safety, performance and experience, and the command that showed each
  claim.

Do not share one run's output with another.

### Reconcile

1. List every risk any run raised and which runs raised it. Check each against the code, by running
   it where you can. Keep every risk that is real, however many runs missed it.
2. List every fact the runs disagree on, and settle each by running a command. Keep the command and
   its output.
3. Merge options that share a mechanism, and score every distinct option as `discuss` Phase 3
   does, against one target-properties list built from the reconciled risks and facts.

### Choose, with evidence

1. If one option meets every binding property and is at least as good as every other on all three
   maximums, choose it, and record in one line why each other option loses.
2. Otherwise, run one challenge round. Spawn two subagents on Opus in one message, because a case
   either one misses goes unnoticed: one argues the strongest
   case for the runner-up, and the other tries to show the leader fails a binding property. Each
   must back every claim with a command it ran, a concrete failing scenario or a property shown to
   break, or report "no evidence found". Drop claims without evidence, then choose.
3. Whichever way the choice was made, spawn one subagent on Opus to attack it, because a scenario
   it misses goes unnoticed: find a scenario where the
   chosen approach breaks a binding property, or a risk no property covers, under the same evidence
   rule. It also names, in one line, what it did not check. A real finding goes back into step 3 of
   the reconciliation; "no evidence found" stands.
4. Write the **Assumptions** as `discuss` Phase 4 asks. The strongest argument that lost tells you
   where to look for them.
5. Settle the remaining open decisions under "Decisions nobody made".

Post the approach comment now, before any design work, so the plan is visible and durable while
design runs. Follow "How the comments read" below.

Then print a short summary in this session: the approaches weighed, the one chosen and the property
that decided it, and each decision taken without review. Anyone looking at this window should be
able to tell what is being designed without opening the ticket.

## 3. Design: three lenses, reconciled

Spawn three new subagents in one message. Give each the ticket reference, the repo path, the path
of the `design` skill (`~/.claude/skills/design/SKILL.md`) and one lens (safety, performance or
experience, with smallest change as the fallback, as in step 2). Tell each to read the agreed
approach from the approach comment on the ticket, not from you, so design works from the same text
implementation will read. Tell each to follow the skill's Phases 1 to 6, including Phase 2's
comparison of two or three type progressions scored against the properties, to state its
recommended answer wherever the skill says to ask, and to return its design, with every claim
about how code or a test setup behaves beside the command that showed it.

Then reconcile their outputs yourself:

1. List every constraint, failure variant and test any run proposed, and which runs proposed it.
   Keep each one that observes a target property or a real risk, however many runs missed it.
2. List every claim the runs disagree on, such as whether a setup takes effect or what a function
   returns, and settle each by running a command. Keep the command and its output.
3. Score every progression any run proposed in one table, so the chosen one is compared with the
   others rather than taken as given.
4. Build one design from the reconciled result, not from any one run's design, and settle its open
   decisions under "Decisions nobody made".
5. Spawn one subagent on Opus to attack the design's correctness plan, because a gap it misses shows
   up only as surviving mutants once the code exists. Give it the approach comment's properties and
   the reconciled design, and nothing from the runs that produced them. For each property, it names
   concrete ways the property could break, and for each says what in the plan would stop it: a type
   that makes it impossible, an assertion that halts on it, a recorded signal that shows it, or a
   test that fails on it. A break nothing in the plan stops is a finding, under the same evidence
   rule as the approach's attack. It also names, in one line, what it did not check. A real finding
   goes back into step 4 as whichever of a type, an assertion, a signal or a test fits it best; "no
   evidence found" stands.

If design has to stop, the approach comment stays on the ticket and the stop comment follows it.

## 4. Post the design

Run the name check that opens the `design` skill's Phase 7 on the reconciled design, then post the
design comment, following "How the comments read" below. Keep the approach comment's
property numbering.

## How the comments read

Write the approach comment as the `discuss` skill's Phase 4 describes its ticket comment, and the
design comment as the `design` skill's Phase 7 describes its ticket comment, adding only the
`Decided without you` section below. Fill each comment's `Reviewed before the code` section from the
subagent that attacked that plan in step 2 or 3, saying what that attack looked at, and start no
other reviewer for it. In the design comment it comes just before `Decided without you`. Apart from
the `Reviewed before the code` section, evidence and reasoning stay in this session; the comments
carry only the decision.

When you took a decision a triage test held for, the comment that records it has a `## Decided
without you 🧷` section: in the approach comment right after "Decided by", in the design comment as
its last section. One entry per decision: what was decided, in one line; the options weighed; the
reason it won; the test that held; and what would reopen it. It is where the user checks what was
decided for them before the draft PR merges. Planning commits nothing, so a decision taken here has
no record yet: the implementation writes the record from its entry.

## 5. Start the implementation

Before printing any final line below, finish the run record.

If the arguments include `plan-only`, skip this step and print `PLANNED: <link to the design
comment>; implementation not started (plan-only)` as the final line.

If a `Decided without you` entry adds a new dependency or external service, skip this step too,
because the implementation would install or call it before the user has seen the choice. Print
`PLANNED: <link to the design comment>; implementation not started: <the dependency or service>
waits for review. Start /factory-ticket-to-pr build <owner/repo#issue> <run-id> once you approve
it` as the final line.

When the design is the design of a signal's PR alone, because the `design` skill's "What judges
the change's effect" puts the change's own design after that signal's baseline, the implementation
builds the signal's PR. The design comment already says so, because the design does. Record it in
the run record, and end the final line with `; the change's own design follows once this signal's
baseline is taken`. That design is written with `/design`
once the baseline is in, not by a new run of this skill, which plans only tickets with no design
comment.

Find the main checkout with `git rev-parse --path-format=absolute --git-common-dir`; its parent
directory is the repo root.

Name the branch for the user's colleagues, who will read it: the ticket's key, then a few words from
its title, lowercase and joined by hyphens, such as `237-number-inline-comments-per-review` or
`ENG-45-retry-failed-exports`. Where the repo's docs name another branch convention, follow it. Add
`-2`, `-3` and so on if that branch already exists locally or on `origin`. The worktree name is the
branch name with each `/` replaced by `-`. Create the worktree from the default branch on `origin`:

```
git -C <repo root> fetch origin
git -C <repo root> worktree add <repo root>/.claude/worktrees/<worktree name> -b <branch> origin/<default branch>
```

Starting the build with `-w <worktree name>` then opens this worktree on this branch, instead of
creating a `worktree-<name>` branch of its own.

In tmux, choose the build session's ID with `uuidgen | tr 'A-Z' 'a-z'`, and write it into `run.md`
as the `build` section's **Session** before starting it, so the build can be followed from its first
second. Open the build session in whichever terminal encloses this one, so the user sees it beside
this session. When `TMUX` is set, run:

```
tmux new-window -d -n <worktree name> -c <repo root> "bash ~/Repos/ooloth/dotfiles/tools/claude/cc.bash --unattended --session-id <build session ID> -w <worktree name> '/factory-ticket-to-pr build <owner/repo#issue> <run-id>'"
```

and confirm with `tmux list-windows` that the window exists. Otherwise, when `REX_BLOCK` is set,
read the `use-rex` skill's `references/orchestration.md`, then start the build as a worker of this
session, with this run's folder as the worker run folder:

```
uv run ~/.claude/skills/use-rex/scripts/start_worker.py ~/.local/state/factory/runs/<run-id> build 'Issue <n> (<author>): factory-ticket-to-pr build' <repo root> --worktree <worktree name> --watch-only --command '/factory-ticket-to-pr build <owner/repo#issue> <run-id>'
```

`<author>` is the ticket author's login. The build adds its own `build` section to `run.md`. Watch
it as `orchestration.md` says. It has ended when any of these holds, and not before:

- the `build` section of `run.md` has an **Outcome**, which the build writes just before its final
  line;
- the watch prints `exited`, `closed` or `error`;
- the watch prints `blocked`, which nobody here can answer, so record it in `run.md`;
- `show_workers.py` shows the build's transcript unchanged for 30 minutes, whatever its state.

Until then print no final line. Check `run.md` after each watch line, run `show_workers.py` when
the watch expires, and run the watch again whenever it ends or expires. This session may run in
another permission mode than the build, so its messages would be held: read what it did from
`run.md`, and with `read_worker_report.py` when that has nothing. With neither `TMUX` nor
`REX_BLOCK` set, stop, as "Stop only here" in `SKILL.md` says. Inside Orca, a session opened as
`use-orca` says answers permission prompts as Orca decides, not as `--unattended` sets, and no Orca
path in the skills runs `cc.bash --unattended`.

`--unattended` comes first, as `cc.bash` requires, and starts the session in auto mode on every
machine, never in bypass mode, because nobody watches it and it reads ticket text other people
wrote.

In tmux, print `PLANNED: <link to the design comment>; implementation started in <the tmux
window>` as the final line. In Rex, once the build has ended, print `PLANNED: <link to the design
comment>; built: <PR URL>` when its **Outcome** is `PR: <PR URL>`. Otherwise print `PLANNED: <link
to the design comment>; build stopped: <reason>`, where the reason is the **Outcome**'s `STOPPED:`
sentence, or the watch's `blocked`, `error`, `exited` or `closed` line, or `no change for 30
minutes`.
