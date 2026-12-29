# My dotfiles 🦸

A highly opinionated development environment for macOS, including shell, editor and tool
configuration plus the agent skills and engineering workflows I use every day.

_**Disclaimer:** I update these configurations often as my preferences change. I recommend you
treat this repo as inspiration and fork and customize it if you'd like stability._

## 🤖 Agent-assisted development

I've been experimenting with coding agents as a way to make good engineering practices explicit and
repeatable, rather than just using them to generate code. Most of what's here exists because an
agent failed in a specific way and the fix had to be something that runs, not something I remember.
The same rules keep surfacing in different places: prove-it-works, the global instructions and
write-pr-description's verification steps each refuse to count a passing test suite as evidence
that a change works.

The skills and standards live in [`tools/agents/config/`](./tools/agents/config), symlinked into
both `~/.claude/` and `~/.agents/` so they belong to no single harness and any agent that reads the
shared location gets the same files. Claude Code's own global instructions, settings and subagent
definitions live in [`tools/claude/config/`](./tools/claude/config), symlinked into `~/.claude/`.

### Standards

[The standards library](./tools/agents/config/standards/README.md) is the set of files the rest
of this reads. Each standard is phrased as a claim about the code rather than an instruction to the
agent: "Errors are handled at the level with enough context to act," not "Handle errors at the right
level." That single rule is what lets one file serve three jobs unchanged, since a writing skill
reads it as "produce this," a review skill as "check for this," and a scan as "find violations of
this." Each is graded Must, Should or Consider, and only Must holds unconditionally.

[uphold-standards](./tools/agents/config/skills/uphold-standards/SKILL.md) is how they get loaded,
and it's short on purpose. An instruction that governs an act has to load at that act, not at the
start of a session, because memory of a rule decays and work built on the paraphrase looks
compliant while breaking it. So the trigger is phrased as recurring: a session making four changes
loads the standards four times.

### Deciding

[discuss](./tools/agents/config/skills/discuss/SKILL.md) explores a problem and decides what to do
without changing anything. Every claim is either verified, with the check named, or tagged as an
assumption. Where my description of the system and the code disagree, that becomes an open question
rather than being quietly resolved in either direction. Before I see an approach,
[review-approach](./tools/agents/config/skills/review-approach/SKILL.md) checks it, and `discuss`
shows me what that changed and what it declined.

[design](./tools/agents/config/skills/design/SKILL.md) works out the type progression, assertion
plan and test plan before anything is implemented. A constraint that can be asserted at runtime is
asserted _and_ tested, never one instead of the other: a test covers the inputs its author
imagined, an assertion covers the inputs production supplies.
[review-design](./tools/agents/config/skills/review-design/SKILL.md) checks each design the same
way. Both reviewers run in a fresh subagent that never sees the conversation behind the draft, and I
can run either on a ticket myself.

[next](./tools/agents/config/skills/next/SKILL.md) recommends one to three things to work on next in
any repo and stops, for when I have no goal in mind or have lost track of where I was. It ranks by
cost of delay against size, by the rule in
[prioritization.md](./tools/agents/config/standards/prioritization.md), and it learns each repo's
trackers and conventions from that repo's own docs rather than from a copy of the skill kept per
repo. [prioritize](./tools/agents/config/skills/prioritize/SKILL.md) answers the other question:
given a goal I name, which actions reach it with the most value first. It maps the path from where
things stand to the goal, including steps nobody has tracked, and gives each of the top ten steps
the sentence that decided its place, then stops;
[achieve-goal](./tools/agents/config/skills/achieve-goal/SKILL.md) carries the steps out.
[scan-ideas](./tools/agents/config/skills/scan-ideas/SKILL.md) applies `next`'s rule to the whole
backlog and lists what has gone stale.

### Reviewing

[review-code](./tools/agents/config/skills/review-code/SKILL.md) runs specialised reviewers in
parallel, each asking one question of the change, chosen by what the change touches; its Step 3
lists them. A claim about what the code does when it runs rests on a run, and other claims rest on a
read of the source. A claim that fails a check is struck rather than softened, and one nobody can
run goes to the author as a question. The session that built a change usually reviews it too: the
reviewers start blind, a fresh subagent writes what they are told, and I settle every serious
finding that session would drop or weaken. Findings are labelled introduced or pre-existing by
reading the base ref, not by impression. A finding's severity compares merging the change now with
waiting for the fix, and says why in a sentence. A problem holds the merge when it costs more to
merge than to wait for, or when CI fails on it and the fix needs review. When a second agent, not
told of the first grade, disagrees on the cost, I decide. Except for a review of dependency updates
alone, the report opens with a summary of the change and its approach scored against the other
options, before any finding. It says which approved designs the code was compared with, and each
departure nobody recorded is a finding. After the findings, it lists which ones each reviewer found.
When the approach needs a rethink, the posted review says so and has no line comments, because they
would be on code that is going away.

[review-converge](./tools/agents/config/skills/review-converge/SKILL.md) reviews and fixes in rounds
until nothing auto-fixable is left, escalating only the decisions that need an author, and never
committing its own fixes. When the review says the approach needs a rethink, it stops fixing. It
takes no change to a dependency, which `review-code` reviews. It spawns one fix agent per round
rather than one per file, because a fix and the test guarding it are coupled, and splitting by file
produces a serial chain of handoffs that looks like parallelism and isn't.

[review-pr-comments-converge](./tools/agents/config/skills/review-pr-comments-converge/SKILL.md)
answers reviewer feedback and doesn't take the reviewer's word for it: each comment is checked
against the current code, with a claim about how the code behaves run rather than read, or escalated
when it can't be run, before anything acts on it. It makes the safe, obvious fixes, runs the
project's checks on them and reports, and its own fixes never start another round. A fix that needs
a choice, isn't worth its complexity or didn't work reaches the author as a question.

[prove-it-works](./tools/agents/config/skills/prove-it-works/SKILL.md) proves or disproves a claim
about the running system, given one sentence naming the claim or a PR, commit or URL. It sets the
bar for proof and leaves the method to the model: every observation's raw output is saved and every
quote points to its file, so a reader who wasn't there can check each verdict. The test suite
doesn't count as any part of the proof, and neither does server state for a claim about what an app
shows: that comes from the app itself, as a terminal's text or a screenshot of one window that never
includes another app's.

[merge-and-verify](./tools/agents/config/skills/merge-and-verify/SKILL.md) takes an approved PR
through merge to proof of its effect. It starts when I ask to merge a PR, or runs only the verifying
when I say I merged one. It reads the deploy chain from the
repo's docs, counts the change as serving only when the live artifact's commit contains the merge,
and checks every five minutes or so in a fresh turn until the watch reaches one of its named
endings. Whatever the proof's verdicts, it posts the proof on the ticket, with each measured effect
set against the range expected before the change shipped, and lists the backlog changes what
shipped calls for, posting only the ones I approve. It closes the ticket on its own only when the
skill's close conditions hold, and otherwise asks me. Then it ends the way the result calls for:
when something broke, an offer to revert or to draft a fix; when the target wasn't shown, a
question about how the ticket ends; when every measured effect met its range, a Slack message
announcing it. Once I answer, the first also sends Slack a note, and the second does when some
measured effect met its range. Slack messages go only where
`PRIVATE_SLACK_REPORT_CHANNEL` is set.

[wrap-up-codebase](./tools/agents/config/skills/wrap-up-codebase/SKILL.md) finds everything in the
repo that a change made untrue or that would mislead the next agent, and sorts each finding into a
fix, a question for me or a dismissal. A cold reader given only the repo path orients itself from
the entry points and reports whatever confused it or looked stale. It runs before the change
lands, so its fixes land with it.
[wrap-up-backlog](./tools/agents/config/skills/wrap-up-backlog/SKILL.md) does the same for the
tracker's open tickets, and merge-and-verify runs it once its report is posted. Neither
changes anything itself: whoever runs it acts on the list.

[wrap-up](./tools/agents/config/skills/wrap-up/SKILL.md) ends a session with both passes, asking
the cold reader what it would do next and passing it only if it picks the right thing for the right
reason, plus a ledger in which every action the session raised gets exactly one status (done,
deferred, dropped or open) with evidence for it, so a request made in passing can't quietly
disappear. It fixes only what I approve.

### Writing

[write-pr-description](./tools/agents/config/skills/write-pr-description/SKILL.md) writes the
verification checklist a reviewer actually needs: its steps never run the test suite or CI, and a
step that only a deployed system can run waits in an After merge row. The bar is what a skeptic
would demand you prove without running tests or deploying.

[create-pr](./tools/agents/config/skills/create-pr/SKILL.md) is the one way a PR gets opened. It
commits and pushes the branch, opens a draft PR with the description `write-pr-description` writes,
and links the new PR on its Jira, Linear or Monday ticket.

[write-ticket-description](./tools/agents/config/skills/write-ticket-description/SKILL.md) covers
issues and epics, and records how tickets relate (parent, prerequisite) with the tracker's own
links rather than in the body, so a body never goes stale when tickets are renumbered or closed.

[write-progress-update](./tools/agents/config/skills/write-progress-update/SKILL.md) drafts a short
Slack update on what a work project finished and what comes next, gathered from Jira, GitHub and
Slack since the last update. It shows the candidate items with their sources first, then the
update, and once I approve it, posts it only to my own Slack channel, where I finalize it before
posting it where it belongs.

[write-review-request](./tools/agents/config/skills/write-review-request/SKILL.md) drafts one Slack
message per channel asking for reviews of my open work PRs, ranked by cost of delay to ship and
verify. It first shows a table of every open work PR and why each lands where it does, then posts
the approved drafts only to my own channel for me to copy where they belong.

They're opinionated and evolving because they're mostly an attempt to encode how I already like to
work.

## What's Included

```
docs/          # decisions, invariants, open questions, repo-specific standards
features/      # workflows that span tools: setup, install, update, check, test, run
scripts/       # the repo's checks: check.bash runs every category in checks/, as CI does
tools/         # one self-contained folder per tool, each owning its own
               # install, config, symlinks and update logic
├── agents/    # config shared by every coding agent: the standards library and skills
├── claude/    # Claude Code harness: CLAUDE.md, settings, subagents, routines
└── ...        # bash, git, neovim, tmux, zsh and the rest
```

## Prerequisites

1. Connect to the internet
2. Sign into iCloud in System Preferences (required for App Store installations via `mas`)
3. Install Xcode Command Line Tools:
   ```sh
   xcode-select --install
   ```
4. Update macOS:
   ```sh
   sudo softwareupdate --install --all --restart
   ```

## Installation

```sh
curl -s https://raw.githubusercontent.com/ooloth/dotfiles/main/features/setup/setup.zsh | zsh
```

This will:

1. Clone this repository to `~/Repos/ooloth/dotfiles`, or pull it if it is already there
2. Run the zsh scripts in `features/install/zsh/`, which create SSH keys, install Homebrew, switch
   to Homebrew's zsh, and install rust, uv, Node, global npm packages and the tmux and neovim
   dependencies
3. Link the configs with `features/install/zsh/deprecated/symlinks.zsh`
4. Configure macOS system preferences

It does not install the packages the tools' Brewfiles list. Run `u` afterwards: it installs them
and links the configs with each tool's `link.bash`.

Keep the repo at `~/Repos/ooloth/dotfiles`, including in a fork. Every link in `$HOME` leads there,
and the link step refuses to run from a checkout anywhere else.

Values this public repo must not name, such as internal hostnames and cloud project IDs, live in
`private.env` at the repo root, which git ignores. Copy `private.env.example` there and fill in the
keys this machine reads. Each tool names its key when it runs without one.

## Checking

```sh
dcheck        # verify symlinks, tools, the agent shell and feature aliases
```

`dcheck` is a read-only health check. It reports `OK`, `MISSING`, or
`WRONG TARGET` for every managed symlink and confirms that critical
tools are installed. It also starts an interactive zsh with and without
`CLAUDECODE` set, and confirms that the agent shell has no aliases and no
function named like a command, while your own shell keeps its aliases.
Last, it confirms each feature's aliases run that feature's own scripts.
Exits nonzero if anything is wrong. `u` runs it after a full update.

## Updating

```sh
u             # update everything, then run dcheck
u "homebrew"  # update one tool
symlinks      # update symlinks
```

The `u` function runs all updates. Before updating anything, it checks
each tool's prerequisites, such as the network or a running Docker daemon, and stops within a few
seconds if one is missing, saying which tool needs it and how to fix it.

## Contributing

I'm not accepting pull requests, but please feel free to...

- Open issues to discuss bugs, questions or suggestions
- Fork and customize this project however you like
- Demonstrate improvement opportunities using your fork

## Inspiration

- [Dotfiles community](https://dotfiles.github.io/)
- [Nick Nisi's dotfiles](https://github.com/nicknisi/dotfiles)
- The many developers who share their configurations publicly
