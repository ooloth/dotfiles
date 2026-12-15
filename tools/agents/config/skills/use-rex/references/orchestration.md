# Starting Claude Code workers and hearing from them

Read this before you start a Claude Code session in a Rex tab that works for yours and reports
back. Which steps get one is the calling skill's choice, such as `achieve-goal`'s rule for where
each step runs: a worker is for a step that needs a session of its own, never the default for a
code change, a commit or a merge. A worker is your subagent, not a window the user moves between:
its questions and results reach the user through your session, and the user opens its tab only for
a prompt that only that tab can take. A tab handed to the user, which nobody waits on, starts with
the launcher alone, as `SKILL.md` says.

You stay responsible for each worker until it reports `finished` and you have checked its result.
A worker tells you what happened only by `SendMessage`, and Rex tells you each time its state
changes. Never conclude anything about a worker from its screen.

## Run in auto mode

Workers always run in auto mode. A message between two sessions in different permission modes waits
in the receiving tab for its user to approve it, and nobody watches a worker's tab, so it is never
delivered. Claude Code's own notice says such a hold can also expire. So a session that starts
workers runs in auto mode too: on a Mac where `cc` starts in bypass mode, the user starts it with
`cc --permission-mode auto`. A worker's message arrives marked `from-mode="prompting"`, which is how
auto mode shows, not a sign that the modes differ. `start_worker.py` refuses to start a worker from
a session whose transcript last recorded another mode, and says how to switch. A caller that never
messages its workers, such as the factory's planner, which skips every question, passes
`--watch-only` and may start them from any mode: the watch and the worker's transcript, below, work
across modes, and only messages are held. If a `SendMessage` result or a `[Cross-session delivery
notice]` says a message was held, tell the user, start no more workers, and don't resend.

## Where a worker works

One Rex session per ticket, named after the ticket key, holds that ticket's tabs. Nothing creates it
for you: the user opens it and starts you in it, and the launcher opens each worker's tab in the
session you run in (decision 017). Each PR branch has its own worktree, and the worker for that PR
opens there. A ticket with two PRs in one repo gets two worktrees and two tabs. Two agents never
work in the same worktree at once, and you never edit a worktree a worker owns. Your own scratch
work, such as test-merging a branch with trunk, goes in a worktree under `mktemp -d` that you remove
afterwards. Before a worker opens in a new worktree, run whatever the repo's `CLAUDE.md` or
`CONTRIBUTING.md` says a fresh checkout needs, such as linking private modules or a first build. A
worktree without it fails the repo's checks for reasons that have nothing to do with the change, and
the worker stops at its first commit.

A worker opened in a folder Claude Code has never seen, such as a worktree under `mktemp -d`, stops
at the "trust this folder" prompt until the user answers it in that tab. The watch below reports it.
`--worktree` needs a repo Claude Code already trusts: in one it doesn't, `claude -w` exits with
status 1 ("Workspace trust not yet accepted") instead of showing the trust prompt, and the tab
closes, so the watch shows the worker exit and close.

## Start each worker with `start_worker.py`

Make one run folder with
`mkdir -p ~/.cache/claude-scratch && mktemp -d ~/.cache/claude-scratch/run.XXXXXX`, and write each
worker's brief to its own file there: the ticket, the PR, what to do, and what to report back. The
folder stays out of `$TMPDIR`, where macOS deletes files older than 3 days, because Rex resumes a
worker after a restart with the rules file `start_worker.py` writes into it, and Claude Code refuses
to start when that file is gone. Then start the worker:

```sh
uv run ~/.claude/skills/use-rex/scripts/start_worker.py <run> <name> '<tab label>' <directory> <run>/brief-<name>.md --session <rex session>
```

No allow rule covers `start_worker.py`, so in auto mode Claude Code's classifier checks each
start against what the user asked for.

A tab that runs one skill starts the same way with `--command '<the slash command and its
arguments>'` in place of the brief file. The command is then the worker's first prompt, as if the
user had typed it, which `merge-and-verify` needs to count it as the user starting it.

`<name>` is the worker's address for `SendMessage`, such as `eng-45-fix`. The tab label follows
`SKILL.md`'s rule for tab names. The script opens the tab through the launcher with `--unattended`,
chooses the worker's Claude session ID, records the worker in `<run>/workers.json`, and puts the
rules in `workers.md`, beside this file, into its system prompt with your name. Never open a
worker's tab any other way: a worker started without those rules doesn't know it must report to
you.

## Watch every worker until it finishes

As soon as the first worker starts, run `Monitor` on
`uv run ~/.claude/skills/use-rex/scripts/watch_workers.py <run>` with the longest timeout it allows,
and run it again each time it ends or expires while any worker is unfinished, and when you
start a worker after it has ended. It prints one line each time a worker's state changes,
including workers started after it began:

| Line | What it means | What you do |
| --- | --- | --- |
| `<name> blocked:question <text>` | Waiting at a question in its own tab | Bring the question to the user, unless the skill driving you says to hold it |
| `<name> blocked:permission <text>` | Waiting at a permission prompt, a held message or the folder-trust prompt | Tell the user which tab and what it waits on. Never answer it yourself |
| `<name> blocked:<other reason> <text>` | Waiting on something else Rex names, such as a login | Tell the user which tab and what it waits on |
| `<name> turn-ended` | Ended a turn. Never means its work is finished | Wait for its `STATUS:` message. If none came with the turn, read its last message (below) |
| `<name> error <text>` | Claude Code reported an error | Read its last message and tell the user |
| `<name> exited <code>` or `<name> closed` | The worker is gone | Unless it reported `finished`, its work isn't done. Tell the user |
| `<name> working` | Back at work after another state | Nothing |
| `<name> idle` | Not working, and no turn just ended, such as a session waiting for its first prompt | If it stays idle, read its last message and tell the user |
| `<name> unknown-state <text>` | The first line for a worker that has reported nothing yet, or a Rex failure | Run `show_workers.py`, and tell the user if it persists |

A worker reports with `SendMessage`, and its message starts your next turn even when your turn has
ended. The first line is `STATUS: finished`, `needs-answer`, `blocked` or `failed`, followed by one
sentence. Check a `finished` worker's result yourself, such as its commit, its PR or its test run,
before you call the work done. To read what a worker last said, run
`uv run ~/.claude/skills/use-rex/scripts/read_worker_report.py <run> <name>`.

Don't ask a worker to repeat or save its report, because its model can refuse that as
`reasoning_extraction`, and the refusal stays in its context. Once a worker's model refuses a
message, stop messaging it: close its tab and start a fresh worker in the same worktree with the
original brief and the old worker's last report, saved to a file in the run folder.

While any worker is unfinished, end your turn rather than waiting in it: the monitor's lines and the
workers' messages start your next turn, and so do the one-shot checks you scheduled, which fire only
while the session is idle. Before every reply, run
`uv run ~/.claude/skills/use-rex/scripts/show_workers.py <run>`, so the reply covers whatever
changed in between.

## Relay the user's words

When the user answers a worker's question in your session, send the answer to the worker with
`SendMessage`, quoted word for word, addressed to the worker's name. Never type into a worker's tab,
and never answer a worker's question on the user's behalf.

Some approved actions are allowed outright in `permissions.allow` in `~/.claude/settings.json`,
because the auto-mode classifier can't see an approval given in another session and would block
them. One that isn't can be blocked in a worker's tab. A rule reaches only sessions started after it
was added. If an approved action is still blocked, tell the user exactly what to type in the
worker's tab, and don't retry it yourself.

## Tabs that run one skill

- **A review:** never a worker. Open it with the launcher, as `SKILL.md` says, as a tab handed to
  the user, labelled `PR <n> (<author>): review-code`, in a detached worktree at the PR's head
  (`git worktree add --detach "$(mktemp -d)/review-<n>" <head-sha>`). Nobody waits on it: the user
  reads its report and discusses it in that tab. The session that opened the tab removes the
  worktree in its end-of-session clean-up, once Rex no longer lists the tab.
- **A review posted under the user's name,** of someone else's PR: start it the same way, as a tab
  handed to the user, with arguments that say to stop at its posting question. The user answers
  that question in the review's tab, and `review-code`'s own Step 5 posts what they approve.
- **A commit:** whoever made a change runs `/commit` for it in its own session, where the skill's
  `git status` reads the repo it changed: a worker for its own change, and you for yours. The
  user's commit signal covers only the tree they reviewed.
- **`merge-and-verify`:** open it in the ticket's session, labelled `PR <n> (<author>):
  merge-and-verify`, in the repo's main checkout rather than the PR's worktree, so its cleanup step
  can remove that worktree, with `--command '/merge-and-verify <owner>/<repo>#<n> approved by the
  user: "<their words, quoted exactly>"'`. Close the PR's own worker's tab first, once nothing but
  the merge is left, because cleanup never removes a worktree a running session has open. Name the
  environment in the command when the repo deploys to more than one. The merge gate, `merge.py`,
  has an allow rule, so a merge the user approved runs while they are away. Any other permission
  prompt is answered by the user in that tab. Close the tab once its report is posted and
  every question its final message asks is answered, but keep it open while an accepted watch or a
  scheduled *not measured yet* check is still to run, because both run in that tab.
- **A side job** for a ticket that runs a long time, or that the user may want to watch or approve,
  goes in a new tab in that ticket's session. A bounded question with one answer goes to a subagent
  instead.

Rename a tab when it starts a different skill. Close tabs whose job is finished, such as a commit
tab after its commit lands. Leave alone any tab you didn't open. Once every worker's tab in a run
has closed, remove the run folder you made under `~/.cache/claude-scratch`; keep it while any is
open, since Rex may resume that worker. A run folder another skill names, such as a factory run's
record, belongs to that skill and stays.
