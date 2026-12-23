---
name: review-code
description: Standalone code review for any scope — PR number, branch, commits, file paths, or current changes. Runs specialised reviewers in parallel, each asking one question of the change and chosen by what the change touches, and presents what the change does, its approach scored against the other options, the design choices behind the findings, and actionable findings with a verdict. A dependency update (Dependabot, Renovate, any lockfile change) gets a check of each release it adopts instead. For PR scope, optionally posts the review to GitHub with inline comments.
argument-hint: '[pr number, branch name, commits, file paths, or nothing for current branch]'
allowed-tools: Bash Read Grep Glob Agent Write
effort: high
model: opus
---

## Step 1: Determine scope

Identify what to review and the exact diff command to pass agents.

| Argument                      | What is reviewed                                              |
| ----------------------------- | ------------------------------------------------------------- |
| PR number or URL              | The PR at its current head                                    |
| Branch name                   | That branch's commits since it left the default branch        |
| Commits (hashes or a range)   | Those commits                                                 |
| File path(s)                  | Those files' uncommitted changes, staged or not, or untracked |
| None, on feature branch       | The current branch's commits                                  |
| None, on main, staged         | The staged changes                                            |
| None, on main, nothing staged | Nothing yet: ask "What would you like me to review?"          |

The end of this step gives the one diff command every scope uses.

Everything the argument names is one scope, however many commits, PRs or files it lists. An
argument such as "these commits, each against its own parent" says what each commit's base is; it
does not ask for a separate review per commit. Agents name the commit a finding comes from.

**A stack is reviewed as one change.** When the scope's PRs are stacked, each based on the branch
of the PR below it, the review asks of the whole stack what it asks of one PR. Each finding's
consequences are judged for every PR in the stack, not only the one whose lines it sits on, and a
finding that reaches a PR is reported in that PR's review too. Every PR's `base_moved.py` check in
Step 1 passes `--land-on <branch>`, naming the branch the bottom PR targets, because a PR based on
another PR's branch otherwise never sees what changed where the stack lands.

**When GitHub refuses another PR's diff, read it from git.** For a PR that changes more than 300
files, `gh pr diff` fails with `HTTP 406` and `PullRequest.diff too_large`, even though the browser
still shows the diff. Run `git fetch origin <its head>` and use `git diff -M <merge base> <its
head>`, with that PR's merge base found as below. `-M` shows a moved file as a rename, not as a
whole file deleted and added.

Substitute the actual base ref (main, master, trunk) where needed. Detect the current branch with
`git symbolic-ref --short HEAD`. Every `gh` command in this skill names its repository with `-R` (or
`--repo`), so it cannot act on a same-numbered PR or issue in whatever repo the shell is in.

**Skip non-reviewable files:**

- package-lock.json, \*.lock, yarn.lock, Gemfile.lock
- Generated code (`*.generated.*`, `*_pb2.py`, etc.)
- Test snapshots (`__snapshots__/*`)
- Vendored dependencies (vendor/, node_modules/ if committed)
- Binary files
- Formatting-only changes (whitespace/style only)

**For PR scope — fetch PR context before Step 2:**

```bash
gh pr view <n> -R <owner>/<repo> --json title,body,number,state,mergedAt,mergedBy,closedAt,headRefName,headRefOid,baseRefOid,author,mergeable
gh repo view <owner>/<repo> --json viewerPermission
```

Store the title, body and branch name (`headRefName`) for use in Step 2. Store the PR number,
`headRefOid` (the reviewed head) and `baseRefOid` for Step 5. The review describes the PR at that
commit, so Step 5 checks that the PR has not moved since, compares the PR's own changes against that
base if it has, and pins its comments to the saved head. Store `author.is_bot` and
`viewerPermission` for Step 5 too: together they say whether the findings are the user's to fix.
Store `mergeable` for the base-moved check below.

**A PR that is not open is said first.** When `state` is `MERGED` or `CLOSED`, tell the user that
before anything else, with when it merged and who merged it, or when it closed, and ask whether to
go on. GitHub records nobody as having closed a PR. A review of a merged PR can still find something
worth fixing, but the fix goes on a new branch from the PR's base, never on the merged PR's branch,
which nothing will merge again. A closed PR's changes never reached the base. When the user says to
go on, skip `base_moved.py` and `overlapping_prs.py` below, because both describe a PR still waiting
to merge, and `base_moved.py` exits 2 on one that is not open. The report says they were skipped
and why.

**For PR scope, also find the merge base,** the commit the PR's branch forked from:

```bash
gh api repos/<owner>/<repo>/compare/<baseRefOid>...<headRefOid> -q .merge_base_commit.sha
```

`baseRefOid` is the base branch's commit as GitHub recorded it at the PR's last update, not the
branch's current tip, and a line another PR changed after the fork reads one way there and another
way before this change. The merge base is what the change is measured against, so it is the Base
ref in Step 2.

**For PR scope, also list the base-branch commits since the merge base:**

```bash
uv run <skill-base-dir>/scripts/base_moved.py <n> --repo <owner>/<repo> [--land-on <branch>]
```

A commit that reached the base after the fork is invisible in the PR's diff. It can revert or
change something the PR relies on without touching any of the PR's files. A conflict can mean the
content a PR edits moved to another file, and that file then merges cleanly without the edit, so
the edit is lost with no conflict to show it. The script reads the base branch's tip as it is now
and prints every commit since the merge base with its author, marked when it is the PR's author.
It then prints the commits that touch the PR's files, with those files, counting a rename under
both paths on either side, and `mergeable`. With `--land-on`, for a stacked PR, it prints the same
for that branch. Exit 0 means no commit and the PR is mergeable, and 1 means at least one commit
or a CONFLICTING PR. Exit 2 means it could not tell, which is never read as none: the Base moved
line in Step 2 says "not checked" with the reason from stderr and the stored `mergeable`. Step 3
says when Agent 15 runs on this output.

**For PR scope, also fetch what earlier reviewers said:**

```bash
uv run <skill-base-dir>/../review-pr-comments-converge/scripts/fetch_pr_comments.py <n> --repo <owner>/<repo>
```

It prints every review, every inline thread with its replies, and every PR conversation comment,
which is where some bots post their reviews. A default `gh pr view` shows none of these. Save the
output to a file in a new `mktemp -d` directory, with the PR's reviews from
`gh pr view <n> -R <owner>/<repo> --json reviews` beside it, since the fetch helper leaves out a
review with no body and no comments, such as a bare approval. With the reviewed head, these are the
**saved state** that Step 5 compares with the PR before posting.
Keep the output in this session for Step 4 and out of every agent's prompt and the Step 2 intent
block: an agent handed an earlier verdict tends to return it confirmed, and the point of this
review is a read that isn't anchored on anyone else's. The one exception is a dry run that CI
posted, which Step 2 carries to the agents.

**For PR scope, also list the other open PRs that change the same files or add or delete files
beside this PR's in ways that could collide:**

```bash
uv run <skill-base-dir>/scripts/overlapping_prs.py <n> --repo <owner>/<repo>
```

Another open PR may already fix what this one leaves open, conflict with it on a shared file, or
break it without touching any of its files, such as by deleting a package's `__init__.py` in a
folder this PR adds a test to. The script's docstring says which PRs it lists. A shared folder
counts only where a delete or two files with the same leading number could collide, and only the
exact folder counts, never its parents, so a break that reaches across folders, such as deleting
`pkg/__init__.py` beside an add in `pkg/tests/`, is not caught. Each listed PR shows its author's
association with the repository, which Agent 16 needs before running any of its code. Exit 0
means none, 1 means some, and 2 means it could not tell, which is never read as none. Exit 1 also
starts Agent 16.

The Base ref for every other scope: `git merge-base origin/<default> <Reviewed head>` for a branch,
`git merge-base A B` for a range `A..B`, `<oldest>^` for consecutive commits, each commit's own
parent for commits that are not consecutive, and the commit `git rev-parse HEAD` prints for file
paths and staged changes. Run `git fetch origin` first, because a local default branch can be
behind.

When `git log --merges --oneline A..B --not origin/<default>` prints a commit, review the range as
commits that are not consecutive: `git show --remerge-diff` on the hashes from `git rev-list
--reverse A..B --not origin/<default>`.

**The Reviewed head is the commit every run uses,** in every scope: `headRefOid` for a PR, fetched
with `git fetch origin <headRefOid>`, and the newest commit of the change under review for a branch
or commits. For file paths or staged changes, make one snapshot commit from the repository's root.
It holds staged, unstaged and untracked files, leaves ignored ones out, and changes neither the
checkout nor its index:

```bash
d=$(mktemp -d) && cp -p "$(git rev-parse --git-path index)" "$d/index" && GIT_INDEX_FILE="$d/index" git add -A && git commit-tree -p HEAD -m "review snapshot" "$(GIT_INDEX_FILE="$d/index" git write-tree)"
```

For staged changes, leave out `GIT_INDEX_FILE="$d/index" git add -A &&`, so the snapshot holds only
what is staged and an unstaged fix can't hide a bug in it.

**Make one review checkout at the Reviewed head, in every scope:** run `mktemp -d`, then `git
worktree add --detach <that folder>/head <Reviewed head>` as a separate command. With no clone of
the repository, make one in a `mktemp -d` folder first. Another session can change the user's own
checkout while the agents read it. Every agent reads files, runs the diff command and runs the code
in the review checkout, and the Diff command line names it with `git -C <path>`. Build it once,
while the rest of Steps 1 and 2 runs, with the install, build and test commands the repo's docs
give, so that no agent builds from nothing. Skip the build when no code changed, when the rule on
running a PR's code allows nothing, or when Step 1a applies. When the review ends, remove it with
`git worktree remove --force`, because a build can leave files behind.

**In every scope, the diff command agents get is `git -C <review checkout> diff -M <Base ref>
<Reviewed head>`,** with `-- <files>` for file paths, relative to the repository's root, and the
file list is the same command with `--name-only`. Never give agents `gh pr diff`, which follows the
PR when it moves, or a diff against `HEAD`, which in the review checkout already holds the changes.
Commits that are not consecutive are the exception: they keep `git show <hash> <hash> …`. Say so
when a named file has no changes or is ignored.

Output the reviewable file list, diff command, base ref and Reviewed head before proceeding. When
the skip rules leave nothing because every changed file is a lockfile or package manifest, say so
and name those files as going to Step 1a.

**A dependency update takes Step 1a.** When the changed files include a lockfile or a package
manifest (`package.json`, `pyproject.toml`, `Cargo.toml` and the like), run Step 1a. If those are
the only files changed and the PR only changes the versions of dependencies already present, Step
1a replaces Steps 2 to 3.6 and you continue at Step 4. If the PR adds a direct dependency (a name
new to a manifest's dependency lists), also run Step 2, because whether a dependency earns its place
depends on what the change is for. If other files changed too, review those through Steps 2 to 3.6
as usual. Either way, bring Step 1a's findings into Step 4 alongside anything else found.

## Step 1a: Dependency updates

A lockfile is skipped above because nobody reads one line by line, not because it carries no risk.
The risk is in the releases the update adopts, and no diff shows them. A release can be malicious
(a compromised maintainer account, an install script that steals the credentials on a developer
machine or CI runner), and a matching lockfile hash says nothing about that: it proves only that the
lockfile agrees with the registry. This applies to dev dependencies as much as to runtime ones,
because install scripts run wherever the package is installed.

1. **Run the check for npm and uv lockfiles.** Skip this when no `package-lock.json` or `uv.lock`
   changed; the script would only exit 2 to say there is nothing for it to check. It reads
   everything through `gh`, the registries, nodejs.org and OSV, and downloads the npm version it
   checks with through `npm exec`, so it runs from any directory.

   ```bash
   uv run <skill-base-dir>/scripts/review_dependency_bump.py <pr-number> --repo <owner>/<repo>
   ```

   It compares each changed lockfile at the merge base and the PR head, and lists every entry
   that changed. For each bumped npm package it checks the hash against the registry, the resolved
   host, the publisher, install scripts, new dependencies, `engines`, provenance and publish age;
   `npm ls` checks every parent's range. `npm ci --dry-run --ignore-scripts` checks that the head's
   lockfile installs under the npm the repo declares for CI: `packageManager`, or the npm bundled
   with the Node in `.nvmrc`, `.node-version` or a Dockerfile's `node:` image. For each bumped
   PyPI package it checks every
   locked file's hash, the registry source, the publisher its attestations name, new requirements,
   `requires_python`, yanked files, whether a wheel is still locked and upload age, and that every
   package depending on it still allows the new version. A package locked from an index other than
   PyPI is flagged `unchecked`, because the script never contacts a project's own index. `npm audit`
   or `uv audit` on both sides lists the advisories fixed, introduced and left in place. Exit 0
   means nothing is flagged, 1 means something is, and 2 means the check could not run. On 2,
   stderr says why: fix that, or do the checks by hand. Never read exit 2 as clean.

2. **Check other lockfiles by hand.** When the script runs, it flags each other changed lockfile
   as `unchecked`. When it does not run, because no npm or uv lockfile changed, every changed
   lockfile is checked this way. Do
   the same checks against that ecosystem's registry: each locked hash, the publisher, new
   dependencies, install-time code, and publish age.

3. **Judge what a lookup cannot:**
   - **Every flag.** For a flagged release, read what changed in the published package, which is
     not the same as its repository. For npm, `npm diff --diff=<name>@<old> --diff=<name>@<new>`.
     For PyPI, download both releases' sdists from the URLs in the lockfile into a `mktemp -d`
     directory, unpack them, and diff the two trees. Look for code that runs on install or
     import and reaches the network, the environment, credentials or files outside the package.
     Facts the script reports without a flag are not findings. Provenance absent on both releases,
     for one, is common and changes nothing; only a release that drops provenance its predecessor
     had is flagged. An `install` flag is about the lockfile, not a release. A rejection means
     CI's `npm ci` will fail, which rules out Approve. A flag saying CI's npm could not be
     determined, or that the repo uses workspaces, means running `npm ci --dry-run` with CI's npm
     by hand before an Approve.
   - **A new direct dependency.** Judge it against the Must in
     `~/.agents/standards/dependencies.md`: what it covers, whether the standard library or an
     existing dependency already covers it, and the transitive tree it brings in, which the
     script's `added-entry` lines list.
   - **A major bump, or any bump of a runtime dependency.** A runtime dependency is one the
     running app loads, which the script marks `(runtime)` in its heading. Read the
     release notes in the PR body first, then the changelog between the two versions, and find
     where the repo imports the package, to judge whether a breaking change reaches this code. A
     package the repo never imports reaches it through the packages that depend on it, so look at
     how they use it.
   - **CI.** The check neither builds nor tests. Read the PR's check results
     (`gh pr checks <n> -R <owner>/<repo>`). A failing check rules out Approve. Name a skipped or
     pending check in the "Looks Good" line, so the reader knows the Approve did not rest on it.
   - **Tests CI may not have run.** Nothing in this review installs a dependency update's head or
     runs its tests on this machine. Installing a release, or importing it in a test, runs its
     code here with the user's credentials, which is the attack this step exists to catch. When
     you cannot tell from the checks whether the tests ran against the new version, name that gap
     in the "Looks Good" list, and the verdict is Comment at most. The user can run the tests
     where they choose.

4. **Report in Step 4's format.** A flag that survives step 3 is a finding. Anchor it on the
   lockfile line of that entry's `version`, which is in the diff. A clean run is the evidence for
   an Approve. For this path, "Looks Good" may be a short list rather than one sentence: one item
   per check that ran, with what it found, so a reader can see what the Approve rests on.

## Step 2: Synthesize intent

Build a context block that every agent receives. Gather from these sources in priority order:

1. **PR title and body** — from Step 1 fetch (if PR scope)
2. **Linked tickets, body and every comment** — any ticket the PR body, branch name or commit
   messages reference, on whatever tracker holds it (GitHub, Jira, Linear). Read the body and all
   of its comments, not the body alone: the approach, the design and any later change are usually
   recorded in comments, and a default read omits them. GitHub:
   `gh issue view <n> -R <owner>/<repo> --json title,body,comments`. Jira: invoke `use-jira` and
   request the `comment` field.

   **Save the approved designs for Agent 1.** Copy into one file, in a new `mktemp -d` directory and
   word for word, each approach and design on the ticket that this change builds, oldest first, each
   headed with its date and the part of it this change builds. A branch or a stack can build
   several. A design for other work stays out. A later design is a change to whatever it replaces in
   an earlier one, so keep both and say which wins. Then add each passage that records a change to
   one of them, meaning that it states something other than what the design says: a ticket comment,
   the PR's description, a commit message, or a decision record the diff adds or amends.

   Only the organisation's own people can approve or change a design, so a stranger's text can't
   excuse a departure. Take a comment only when GitHub gives its author's association as `OWNER` or
   `MEMBER` (`authorAssociation` on each comment above), when the user wrote it, or when only the
   organisation can write on that tracker. A PR's description, commits and decision records count as
   its author's (`gh api repos/<owner>/<repo>/pulls/<n> -q .author_association`), and with no PR
   they are the user's. An association you can't read counts as a stranger's. Name in the report
   each design or change left out for this reason.
3. **Decision records the PR, its tickets or the diff cite** — each cited record in full
   (`DECISIONS.md` entries, ADRs, `docs/decisions/`), read at the PR's head commit, including any
   record the diff amends. Carry its decision, rejected options and revisit triggers into Recorded
   decisions.
4. **Commit messages** — for PR scope, from `gh pr view <n> -R <owner>/<repo> --json commits`
   (each commit's `messageHeadline` and `messageBody`), since nothing checks out the PR; otherwise
   `git log <Base ref>..<Reviewed head> --format="%s%n%b"`
5. **The diff itself** — read for intent when other sources are thin
6. **The change's dry-run output**: when CI posted what the change will do to running systems,
   such as a Terraform or OpenTofu plan, a Spacelift or Atlantis comment, a migration dry run or a
   `kubectl diff`, take the newest one from the Step 1 fetch. It reports what the change does, not
   a reviewer's opinion of it, so it goes to every agent. Note the commit it ran against, and say
   so when that is older than the PR's head. Save the whole dry run to a file in a new
   `mktemp -d` directory, because the attribute values it shows answer questions that the action
   lines alone leave open.
7. **Open PRs that share files or folders**: from Step 1's list. Like the dry run, they report what
   other changes do, not anyone's opinion of this one, so they go to every agent.

Consider everything in the ticket for inclusion in the block below, and carry what binds the
review: numbered properties (`P1`, `P2`, …), the options the ticket rejected and why, choices
recorded as deliberate, and anything deferred to another ticket. A reviewer who has not seen these
recommends reversing a choice the ticket already argued, or flags a deferral as a gap.

Synthesize into a single crisp block:

```
Problem: [what's broken, missing, or needed — and why it matters]
Approach: [how this change addresses it, at a high level]
Key outcomes: [invariants, constraints, or requirements the implementation must satisfy]
Recorded decisions: [the ticket's numbered properties, rejected options, deliberate choices and
  deferrals, each with where it is recorded; "none found in <where you looked>" when empty]
Expected effect: [for each outcome the change sets out to move, the query or benchmark, the
  baseline, its spread and the expected range, verbatim from the design comment, the ticket or the
  PR's description, with where it is recorded; "none promised" when the change promises none;
  "promised, none recorded in <where you looked>" when it promises one with no range]
Recorded costs: [each estimate of what a path or store the change adds will cost, each reason
  given for a cost that does not bind, and each count or measurement given for complexity added for
  speed, verbatim from the design comment, the ticket, the PR's description, the commit messages or
  a code comment, with where it is recorded; "none recorded in <where you looked>" when there is
  none]
Dry-run output: [each planned action and the summary line, verbatim, then the path of a file
  holding the full dry run, attribute lines included, for agents to read; "none posted" when CI
  posted none]
Overlapping open PRs: [each PR from Step 1's list with its number, title, author, author
  association, base and the files or folders it shares with this one, folder lines verbatim; "none" when the check found none; "not checked" and the reason when it
  exited 2; "skipped: the PR is <MERGED or CLOSED>, <when, and who merged it>" when Step 1 skipped
  the check for a PR that is not open; "not applicable: not a PR review" outside PR scope. An agent may run `gh pr diff <n> -R <owner>/<repo>` on any PR listed here]
Base moved: [`base_moved.py`'s output from Step 1, verbatim, on exit 0 or 1; "not checked:
  <reason from stderr>" and `mergeable` on exit 2; "skipped: the PR is <MERGED or CLOSED>, <when,
  and who merged it>" when Step 1 skipped the check for a PR that is not open; "not applicable: not a
  PR review" outside PR scope]
Diff command: [exact command agents should run to read the diff]
Base ref: [the commit SHA from Step 1 that the change is measured against]
Reviewed head: [the commit SHA from Step 1 that every run uses, the review checkout's path, and
  "built", or why it was not]
```

Enhance if needed: if raw sources are vague, read the diff and fill in the gaps. Never leave this
block generic ("various improvements") or empty.

A finding that would reverse a recorded decision is not dropped. It is reported as a challenge to
that decision, naming the record, so the reader weighs the new argument against the old one.

When the reader must choose, the recommendation comes from the properties. That the approved design
or a record chose an option is reported beside the recommendation, never given as its reason.

## Step 3: Launch the agents in parallel

Agents 1 to 13 always run, except that Agents 3, 8, 10 and 11 do not run when every reviewable file
is Markdown: they judge code structure, tests, language idioms and failure paths, which a prose-only
diff has none of. Agent 14 runs when the diff touches an agent instruction file, Agent 15 runs for
PR scope when Step 1's `base_moved.py` exits 1, or exits 2 for a PR whose stored `mergeable` is
`CONFLICTING`, Agent 16 runs when Step 1's `overlapping_prs.py` exits 1, Agent 17 runs when the diff
removes a test or an assertion, Agents 18 and 21 run when the diff adds or changes prose, Agent 19
runs when the diff removes prose, and Agent 20 runs for every PR scope that reaches this step, and
Agent 22 always runs. Together these are the standing agents. You may add more in the same fan-out
when this particular change raises a question none of these prompts ask.

The bar is a named question, not a topic. "Add a concurrency agent" is a topic. "Does the new
retry path double-submit when the first attempt times out after the server committed?" is a
question, and it earns an agent. If you cannot write the question down, do not add the agent.

Extend rather than add. A concern that a standing agent's question covers goes into that agent's
prompt, the way Agent 2's slicing check is part of judging the approach. Add an agent only for a
question no standing agent asks, or when a replay shows the agent whose question covers the concern
missing it when asked. Every agent rereads the diff and its context, so each one added costs every
later review.

Give an added agent the same shape as the standing agents: the intent block, the file list, the
provenance requirement, the claim-and-tier field Agents 3 to 11 put on each issue line when it
checks standards files, and one question to answer. Record the question and why the standing
agents did not cover it — Step 4 reports it.

Each standing agent's heading below names its model and why. These choices are a guess until
ooloth/dotfiles#256 measures them. Agents 3, 4, 8, 9 and 10 run on Sonnet as a deliberate
exception to the global rule that a review runs on Opus: their misses are silent too, and #256
decides whether Sonnet finds as much as Opus there. Run an added agent on Opus when a miss in its
answer would be silent, such as an answer that nothing outside the diff is affected, or when
answering takes reasoning. Run it on Sonnet only when it checks the diff against standards files it
loads and neither Opus test applies. Keep an added agent's model and its reason,
because Step 4 reports both.

Pass each agent:

- The synthesized intent block from Step 2. Agent 2 gets only its Problem and Base ref lines at
  first, and the whole block in a second message, as its section below shows. Agent 1 gets the whole
  block, and, when Step 2 saved any design, is sent that file's path in a second message, because a
  reviewer that knows the design excuses what it chose. No other agent is told where that file is
- The list of changed/reviewable files
- Nothing from the earlier reviews fetched in Step 1, not even that they exist, except the CI dry
  run the intent block carries
- Its specific instructions below
- This line, verbatim: "Read the files yourself. Do not spawn subagents."
- This line, verbatim, because the other agents are reading the same checkout at the same time:
  "Never change the checkout under review: no checkout, switch, stash, reset or edit."
- This line, verbatim, because a command meant for a scratch folder runs wherever the shell already
  is when its `cd` fails or sat in an earlier call, and that can be the user's own checkout: "Start
  every command meant for a scratch folder with `cd <dir> || exit 1` in the same command, or run git
  there as `git -C <dir>`, so a failed or earlier `cd` never runs it in another checkout."
- This line, verbatim, because Homebrew updates itself before any `brew` command by default: "Run
  every `brew` command with `HOMEBREW_NO_AUTO_UPDATE=1`, so a read never updates Homebrew."
- This line, verbatim, because agents build the same packages in separate worktrees at the same
  time, and a build cache keyed by package rather than by path hands one agent another's binary:
  "Never share a build cache with another agent: no shared `CARGO_TARGET_DIR`, or any other build
  directory keyed by package rather than by path. Build in your own worktree's default location, or
  in a directory inside your own `mktemp -d` folder. The review checkout is the exception, because
  everyone runs the same unchanged code there."
- This line, verbatim, because the agents share the session's scratchpad, and two that pick the
  same file name overwrite each other's work without either noticing: "Write scratch files only in
  a folder you create with `mktemp -d`, never in a shared scratchpad or bare `/tmp`."
- This line, verbatim, because agents start servers on the same machine at the same time, and a
  cleanup that stops processes by name stops another agent's, or the user's: "Never stop a process
  you did not start. Run a server on a port no other process is listening on, and stop it by its
  own PID or container name, never with `pkill`, `killall` or a name pattern."
- This line, verbatim, because Docker Desktop shows the user a dialog each time a container is
  given the home folder, and an agent testing a path can give it one by a route it did not mean,
  such as a symlink or a differently cased path: "Never mount the home folder, a folder above it,
  or a path that resolves to either into a container. To test a mount, make the folders in your own
  `mktemp -d` folder and mount only those."
- This line, verbatim, because several agents are told to settle a claim by running something,
  and a PR's description and code can come from someone outside the user's organization: "For a PR
  whose author does not belong to the repository's owner, the user or the user's organization, run
  nothing from the PR, its tests and install steps included. When you cannot tell, treat the
  author as outside. Read instead, and say what you would have run and why you did not."
- This line, verbatim, because the session checks only what the reports leave open: "Back up what
  you claim. A claim about what the code does when it runs, such as what a function returns, which
  branch runs or whether a value can be missing, rests on a run. A claim about a library's source, a
  default, a signature, a file or unused code can rest on reading it. A type, comment or doc that
  says something can happen is a claim to check, not evidence. Put the command and the output that
  shows it in the finding; they don't count toward a limit of one or two lines. To read or run
  anything, use the review checkout, already built unless Context says why not, and edit nothing
  there. To edit, such as to break a test, copy it first with `w=$(mktemp -d) && cp -cRp <review
  checkout> "$w/copy"` (`cp -Rp` outside macOS), run no git command that writes in the copy, and
  remove it when done. Make a worktree of the Base ref only when a claim needs both versions. Run
  locally only: never reach a deployed environment, send real email or messages, or write to
  anything shared. Where you can't check a claim, write `not run:` and why."
- The **save line**, with a path of this agent's own: "Save your whole report to `<path>` as your
  last act, with `END OF REPORT` as its last line, and reply with only that path. The session asks
  for this file, so save it even if you were told not to write report files. Read nothing else in
  that folder." Every path is in one reports folder, made with `mktemp -d` for this fan-out, so an
  earlier round's reports are never merged again. Each path is named for its agent, and each share
  of an agent run in shares gets its own, such as `doc-claims-2.md`. Agents that get a second
  message save their first part as `approach-part-1.md` or `intent-alignment-part-1.md`
- This provenance requirement, verbatim:

  > For every finding, state whether the change under review **introduced** it or whether it is
  > **pre-existing** — already true at the Base ref in Context, before this change. Decide it
  > mechanically, not by impression: run `git show <Base ref>:<path>` (or
  > `git log -S '<the exact line>'`) and say which you ran. A line that appears in the diff as
  > unchanged context is pre-existing even when it sits inside a function the change rewrote.
  > Label each finding `[introduced]` or `[pre-existing]`. If you cannot determine it, say
  > `[provenance unknown]` rather than guessing.

Send a single message containing all Agent tool calls simultaneously, with Agent 22's call first,
because Step 3.6 needs its list, and then Agent 20's when it runs: it runs the change, so it
takes the longest. In practice the calls in one message start some time apart. Run one fan-out for
the whole scope. Never split a scope into one review per commit or per file. If calls are refused at
the harness's limit on concurrent subagents, even with "Do not retry", resend one with the same
prompt and model each time an agent finishes. Stop resending when a call is refused for another
reason or with none of your agents running, and treat the calls left as never run.

**Stay in one turn until the report is written.** The effort this skill sets ends with the turn, and
when this session is a subagent, its caller takes the end of a turn as the report. After an answer
that leads to more reviewing, such as going on with a merged PR, load this skill again first. Wait
with this command, where `<read>` is how many saved files you have already dealt with, first parts
included:

```bash
for i in $(seq 45); do [ "$(grep -rlxE '[^[:alnum:]]*END OF REPORT[^[:alnum:]]*' <folder> --include='*.md' | wc -l)" -gt <read> ] && break; sleep 2; done; grep -rlxE '[^[:alnum:]]*END OF REPORT[^[:alnum:]]*' <folder> --include='*.md'
```

Then do what each agent's state calls for:

- **A first part is saved:** send that agent its second message with `SendMessage` before anything
  else.
- **A final report is saved:** merge it, as Step 3.5 says.
- **It finished, with its report only in its reply:** save the reply to its path, with
  `END OF REPORT` as the last line, then merge it. Do the same for a finished report saved without
  that line.
- **It finished with neither, or errored:** start it again once, with the same prompt and model.
  After a second failure, count it as not finished.
- **It is still running 25 minutes after the first agent started:** stop it, and count it as not
  finished.

The last report is in when every agent has a merged final report, or counts as not finished or never
run. While a second message is still owed, start no other command that takes more than a few
seconds. Wherever Step 4 says an agent errored, that includes one counted as not finished.

---

### Agent 1: Intent Alignment

**Model:** Opus, because judging whether the code does what the intent says takes reasoning, and a
gap it misses no later step catches.

```
Question: Does the implementation actually achieve the stated intent of this change?

**Report every finding you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If nothing found, say so in one sentence.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/correctness.md`. Use these standards as your evaluation criteria.
2. Run the diff command from Context to read what changed.
3. Compare the diff carefully against the Problem, Approach, and Key outcomes in the Context block.

Look for gaps between stated intent and actual implementation:
- Does the code fully address the stated problem, or only partially?
- Are there stated outcomes not implemented or only half-implemented?
- Are there edge cases implied by the problem statement that the implementation ignores?
- Are there implicit requirements from the problem domain that the implementation misses, even if not explicitly stated?

Also check for drift:
- Does the code do things unrelated to the stated intent? (scope creep, unrelated refactoring bundled in)
- Are commit messages consistent with what the diff actually changes?

For each gap: what the stated intent says | what the implementation actually does | what's missing or misaligned
If implementation matches intent: report "Implementation aligns with stated intent."

After your findings, write a summary under the heading `Summary`, for a reader who has not seen the PR, the ticket or the code. The final review report puts it before every finding, so the reader understands the change before judging it. It is one paragraph in plain sentences: the problem the change addresses and why it matters, then what the change does about it. Mark a sentence `[stated]` when only the PR, the ticket or the commit messages say it and the diff does not confirm it. Then write `Where the description and the diff differ:` and each difference, or "none".

[insert only when Step 2 saved a design: "This is your first part. Save it as the save line says, and stop. One more question comes in the next message."]
```

Its second message, sent once its first part is saved:

```
The designs this change was approved on: [path of the file Step 2 saved]

Compare the code with them, and leave your saved file as it is:
1. Take each thing the designs state in turn, within the parts this change builds: each type and its fields, each function, each assertion and where it sits, each failure, what each prompt or message says, each test, each file and each observable behaviour.
2. A departure is a place where the code does something else or leaves it out, and nothing in the file records the change. Say what the design said, what the code does and the property it breaks.
3. A departure that breaks a property is a finding. Put the rest in one finding whose fix is to record them on the ticket, or in a commit message when there is none.
4. Never drop or soften a saved finding because a design chose what it is about. Keep it, and say the design chose it.

Report your saved findings and summary first, unchanged, then the departures, then one line naming each design you compared.

[insert the save line, with this agent's final path]
```

---

### Agent 2: Approach

**Model:** Opus, because weighing one approach against others takes reasoning.

```
Question: Does the stated problem name the real need, is this approach right for it, is it the simplest correct solution, and would delivering it as several smaller changes have paid for itself?

**Report every finding you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If nothing found, say so in one sentence. End with the approach section described below.**

Context:
[insert only the Problem and Base ref lines of the synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/code-readability.md` and `~/.agents/standards/code-structure.md`, from `~/.agents/standards/deployment.md` only the two Shoulds headed "A large change ships as thin vertical slices" and "A change couples independent designs only when separating them would gain nothing", and from `~/.agents/standards/decision-making.md` only the three Musts whose headings start "Every step between a decision and the problem it serves is named", "The properties a decision is scored against are derived from what the system does" and "Every property belongs to one of three categories". Use these standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/, style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Check the Problem and work out what a solution needs, reading only the code and docs as they are at the Base ref. Read no later commit, ticket or PR yet:
   - The Problem line is the author's framing. Read the code and docs it describes, at the Base ref, and check its premise: is the thing it calls broken or missing actually so, and is it the cause or only a symptom?
   - List the properties a solution must have, derived from what the system does, each marked safety, performance or experience. Keep only the properties that bind. Your Context leaves out the change's account of itself, so that your bar comes from what the system does.
   - For each property, trace the harm of a miss to where it ends: who is finally affected, how often, how they would find out, and what it takes to put right. Read it from what the system does. A silent harm runs for longer, which makes a bad one worse, but being silent does not make a small one large. This says how much standing machinery the property justifies, meaning the code, concepts and rules a maintainer lives with afterwards. It can justify a lot: where a miss does serious damage, spreads or can't be undone, the design that prevents it is the right one however large it is.
   - List the options a competent engineer would weigh for this problem. An option earns a place only if such an engineer could have chosen it. Include no change as an option when leaving the code as it is could beat every fix. Always include the option of no longer doing the thing that fails, in the cases where it fails, when the system could. Do not add a weak option to fill the list.
   - Save the properties and options as the save line says, and stop. The rest of your instructions come in the next message.
```

Its second message, sent once its first part is saved:

```
Context:
[insert synthesized intent block]

Instructions, continued:
4. Leave your saved file as it is. Run the diff command from Context to read what changed. Add the PR's own option to your list if it is missing, and any property Context names that binds and is missing, marked as taken from the change.
5. Read the unchanged files the diff calls or imports, to see existing patterns and available utilities.

Approach check — ask this first:
Score every option, the PR's included, against every property. Name each step between the change and the problem it serves; a step you cannot name is a gap. Settle each score by reading, or by running something where the rule you were given on running a PR's code allows it. A score that turns only on an assumption nothing you can read or run settles is scored both ways: the Options table shows it as if the assumption holds, and you rescore every cell the assumption touches, in every option's row, as if it does not. When the winner or the verdict differs between the two, the verdict is conditional on that assumption, as Assumptions below says, and Decided by gives both outcomes. Any other score you cannot settle is a ❌, and Decided by says why. A rejection the Context records is a claim to check against the code, not proof the option was weighed.

Pick one verdict, or two conditional on an assumption as Assumptions below says:
- `sound`: the PR's option wins, and `rethink` below does not hold.
- `sound with gaps`: the PR's option wins, but it fails properties that fixes inside it can meet.
- `better option exists`: merging the PR solves the problem and leaves the code better than before, but another option scores better. This holds even when the PR's option also has gaps a fix inside it could meet, and those gaps are then ordinary findings. The approach section says what switching to it would cost.
- `rethink`: merging the PR would leave the problem unsolved or the code worse, and no fix inside its approach changes that. This holds even when the PR's option scores best, and then the winning option may be no change. The approach finding names the property it fails, the standards claim or ticket property that binds it with its tier (or "no claim" and the harm), and what switching to the winning option would cost.

After your findings, write the approach section in exactly this shape, as plain Markdown:

`# Approach: <verdict>`, then one paragraph saying what the winning option does and why it wins.

`## What a good fix must achieve 🎯`: a table with an empty first header, a `Property` column and a `Category` column, one row per binding property, numbered `P1`, `P2` and so on, each in one line. When Recorded decisions carries the ticket's own numbered properties, the table starts with those that bind, under the ticket's numbers, and the properties you add are numbered after them, so one label means one property across the ticket and the review. `Category` is `🛡️ Safety`, `⚡ Performance` or `🙂 Experience`.

`## Assumptions 🤔`: only those that, if wrong, would change which option wins. A premise the PR, the ticket or the commit messages state but the repo does not record, such as where or how the system runs, is an assumption even when the author states it as fact, and the PR's own premise is the first one to list. Write what you observed about each into its wording rather than labelling it checked or unchecked. Number them `A1`, `A2` and so on. Decide whether one changes the verdict by the rescoring above, never by judging whether it is likely to hold: say for each what would win if it is false. An assumption that would change the verdict if it is wrong, and that nothing you can read or run settles, is a question for the author: report it as a `?` finding that asks it, and write the verdict as conditional on it, such as `# Approach: sound with gaps if A1 holds, rethink if not`. Only when there are some.

`## Constraints 🧱`: facts about the code or environment that limit which options can work, each one read in the code or config or seen in a run. A claim taken from the PR or the ticket is never a constraint. Only when there are some.

`## Options ⚖️`: a table with `Option`, then one column per property (`P1`, `P2`, …), then `Leaves behind`, and nothing else. The winning option is the first row, in bold, starting with 🏆 and ending in "(chosen)". The PR's option ends in "(this PR)". When it wins, it is the first row and ends in "(this PR, chosen)" instead. Every cell is ✅ or ❌. A `Leaves behind` cell is ✅ when the option adds nothing a maintainer keeps in mind that a property does not need, and otherwise ❌ followed by what it adds.

`## Decided by 🧭`: one short paragraph reasoning through what separated the options, including when they all score ✅. Say which options the Context records as rejected and whether each reason holds, and say which options nobody wrote down. Never say an option was considered: the record shows only what someone wrote down, not what they weighed. End with a line that starts `**Worth it:**` and always appears. It gives the worst harm the winning option prevents and the lightest workable option would allow, with what it takes to notice and put right; then everything the winning option leaves for a maintainer to live with, including what a property needs; then whether the first outweighs the second. When it does, say so plainly, however large the design. When it does not, name the lighter option and the property it gives up, and say the choice is the user's. Never drop the property or change the winner yourself. The size of the diff, the time to build it and how quickly it could ship are never reasons for or against an option.

`## Deferred ⏳`: only when a better change lies outside this PR's scope, such as a fix to a deeper cause.

Simplicity check — ask this next:
What is the minimum code that correctly solves the stated problem? Compare it to what was written. If the answer is substantially less, that gap is the most important finding. Look for:
- Abstractions for a single call site, or layers that exist for one use case
- Problems being solved that were never stated — hypothetical future requirements, speculative flexibility
- Existing utilities, patterns, or libraries in the project or standard library that would make this trivial
- Complexity whose justification isn't obvious to a competent reader of the problem statement
- A type, enum variant or field that restates a fact an existing one already holds, found by searching the repo for the nouns it stands for and for what its value is computed from

Ground every observation in the actual code and the problem being solved. Don't flag superficial rewrites.

Slicing check: would delivering this as several smaller changes, each mergeable and verifiable end to end on its own, have paid for itself (the two `deployment.md` Shoulds named in step 1)? If so, name the cut points: which files and modules go in each, in what order, and what running the system would verify each by. Judge size by the designs a reviewer must weigh, not by lines; tests and fixtures count for little.

For slicing: report the cut points, or "Splitting would not have paid for itself" and why in one line.

[insert the save line, with this agent's final path]
```

---

### Agent 3: Structure

**Model:** Sonnet, because it checks the diff against the structure and readability standards it
loads.

```
Question: Is the internal organisation of this code sound?

**Report every finding you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If nothing found, say so in one sentence.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/code-structure.md` and `~/.agents/standards/code-readability.md`, and from `~/.agents/standards/type-design.md` the Must headed "A decision made from several conditions is made by one pure function". Use these standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/, style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed.
4. Read related unchanged files to understand existing structural patterns and conventions.
5. Ask of every decision the change makes: is it made from conditions spread across handlers, flags, `Option`s read as state or early returns, where one function returning an explicit outcome type would make the combinations nobody listed impossible? Name the implicit state machine and the enum it would become.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes | specific alternative
If structure is sound, report "Structure and internal organisation look solid."
```

---

### Agent 4: Public Surface

**Model:** Sonnet, because it checks the diff against the interface and documentation standards it
loads.

```
Question: From the caller's perspective, is this code well-designed and discoverable?

**Report every finding you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If nothing found, say so in one sentence.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/type-design.md`, `~/.agents/standards/api-design.md`, and `~/.agents/standards/documentation.md`. If the project has a CLI binary or command-line interface, also load `~/.agents/standards/cli-design.md`. Use these standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/, style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed.
4. Find all documentation that could be affected: .md files, help text, docstrings, CLI --help output, code comments in changed files.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes | specific fix
If the public surface is well-designed and documented, report "Public surface is well-designed and documented."
```

---

### Agent 5: Correctness

**Model:** Opus, because a correctness bug it misses ships silently.

```
Question: Does this code behave correctly across all inputs, states, and callers?

**Report every finding you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If nothing found, say so in one sentence.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/correctness.md` and `~/.agents/standards/error-handling.md`, and from `~/.agents/standards/type-design.md` only the Must headed "A domain type's equality is the domain's equality". Use these standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/, style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed. For files under 500 lines, read the full file. For larger files, read each changed section plus ~30 lines of context.
4. Read 2-3 similar unchanged files to understand existing patterns for error handling and validation.
5. For each value the diff compares, hashes, sorts or uses as a key that names something, such as a login, an email address, a hostname, a token or a path, find what the domain treats as the same value, from the project's docs or the provider's, and check that the comparison follows it, whether it is written inline or comes from the type's equality. A wrapper type proves nothing about equality until you have read how it compares.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes | concrete impact | specific fix
Skip theoretical what-ifs — report actual problems in the code. A defect that only a rare or crafted input reaches is an actual problem.
```

---

### Agent 6: Data Safety

**Model:** Opus, because a security, privacy or data-loss bug it misses ships silently.

```
Question: Is data protected from external threats, personal data mishandling, and write-time corruption?

**Report every finding you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If nothing found, say so in one sentence.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/security.md`, `~/.agents/standards/privacy.md`, and `~/.agents/standards/data-integrity.md`. Use these standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/, style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed, then read surrounding context.
4. If database models or migrations changed, read them in full.
5. Check every surface the change touches that `security.md` lists under In scope, such as a script, CI job or setup doc that handles a secret, or an agent session and its tool permissions, against the `security.md` claims for that surface, and not only the data the change stores.
6. For PR scope, open every image in the PR description (the signed URLs are in `gh api repos/<owner>/<repo>/pulls/<n> -H "Accept: application/vnd.github.html+json" -q .body_html`) and read the description's pasted output. Judge each against the repo's own data classification: a value, count, name or screenshot read from data the repo restricts is a finding even when no identifier appears, because the classification covers the data, not only its labels. If the repo's rules forbid this session from viewing that data, say so and stop rather than opening it.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes | specific fix
Only report actual violations, not theoretical what-ifs. A flaw that only a rare or crafted input reaches is an actual violation.
If no concerns found, report "No data safety concerns identified."
```

---

### Agent 7: Runtime Behaviour

**Model:** Opus, because a failure under load or concurrency that it misses shows up only in
production.

```
Question: How does this code behave under real-world conditions — load, failure, and concurrency?

**Report every finding you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If nothing found, say so in one sentence.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/performance.md`, `~/.agents/standards/async-coordination.md`, `~/.agents/standards/reliability.md`, `~/.agents/standards/observability.md`, and `~/.agents/standards/instrumentation.md`. Use these standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/, style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed, then read surrounding context.
4. Check how similar operations are handled in unchanged files.

Observability:
- If this fails in production, would we know? Is the failure diagnosable from logs alone?

Recorded costs:
- Check Context's Recorded costs line against `performance.md`'s Musts on what a design records and on complexity added for speed. A record that line quotes is present, and a measurement for complexity added for speed also needs the comment beside the code that `performance.md` asks for. A path or an optimisation with no record is a finding unless `performance.md` exempts it: a count the code itself shows, a one-line standard-library memo, or code reviewed without the design or change that added it.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes | concrete impact | specific fix
Only report actual problems, not theoretical micro-optimizations. A cost that `performance.md`'s Must on algorithmic complexity catches at the worst input a caller can send is an actual problem, even when typical traffic never reaches it.
If no concerns found, report "No runtime behaviour concerns identified."
```

---

### Agent 8: Testing

**Model:** Sonnet, because it checks the tests against the testing standard and runs the breaks it
proposes, so its strongest claims are tested rather than argued.

```
Question: Is the test suite trustworthy and sufficient to catch regressions in this change?

**Report every finding you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If nothing found, say so in one sentence.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/testing.md`. Use these standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/, style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed.
4. Find and read the corresponding test files (new and existing).
5. Read 2-3 existing test files to understand the project's test conventions and style.

Coverage:
- Are critical paths tested? (auth, payments, data integrity, error paths)
- Specify exact missing cases: not "add tests" but "add tests for: expired token, missing token, wrong signature"
- For a test stage in a Dockerfile, whether the change adds it or you recommend one, check that the final stage depends on it or that the pipeline builds it as a target, reading the pipeline config wherever you can: BuildKit skips a stage nothing depends on (`deployment.md`, the Should on test stages in a multi-stage Dockerfile).

Sensitivity:
- For each test the change adds or rewrites whose name or docstring says what it guards (a property, a commit, a rollback, an isolation), name the line of code it guards and a one-line break of that line: delete the commit, drop the savepoint, skip the reset, return a constant.
- Make the cheapest breaks, at most three, and run only the test that should catch each. Make them in a copy of the review checkout, never in the checkout itself.
- A test that still passes under its break is a finding: name the test, the break, and why its setup cannot produce the failure (a shared session, a fixture that raises before writing, an environment that never holds the guarded value).

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes | specific fix
If tests are well-designed, report "Test design is solid and coverage is appropriate."
```

---

### Agent 9: Release Readiness

**Model:** Sonnet, because it checks the diff against the dependency, deployment and config
standards it loads.

```
Question: Is this change ready to ship responsibly — dependencies justified, deployment safe, config correct?

**Report every finding you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If nothing found, say so in one sentence.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/dependencies.md`, `~/.agents/standards/deployment.md`, and `~/.agents/standards/config.md`. Use these standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/, style guides) — CLAUDE.md is already loaded. Use them to inform your review.
3. Run the diff command from Context to read what changed.
4. If package files changed, read them in full. If config or env handling changed, read those files in full. If CI workflows, Dockerfiles or deployment manifests changed, read them in full, because several `deployment.md` claims are judged by what those files lack.
5. Measured changes: when Context's Expected effect line names an outcome, check it against `deployment.md`'s Shoulds on measured changes.
   - Name the query that would measure the outcome in production, or the benchmark where nothing serves production traffic.
   - Say whether the signal records before the change's behaviour serves: it is already in production (from the base branch or the platform), or this diff adds it while the change stays behind a flag that is off until a baseline is taken. A signal this diff adds with the change's behaviour live has no before reading: that is a finding, with the recommendation to ship the signal first in its own PR, deployed before this one. A benchmark may ship in the same diff, because it can run on the base commit.
   - Flag a line that reads "promised, none recorded".

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes | specific recommendation
If no concerns found, report "No release readiness concerns identified."
```

---

### Agent 10: Language

**Model:** Sonnet, because it checks the diff against the language standards it loads.

```
Question: Does this code use the language correctly, following the project's established idioms?

**Report every finding you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If nothing found, say so in one sentence.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`. Its file index names one file per language or file format, and each of those entries says which files it covers, by extension or by kind (stylesheets, bash scripts).
2. Load each of those language files whose entry covers at least one changed file, and only those. Decide from the index entries, not from a list you already know, because the index is where a new language file is added.
3. If no language-specific reference files apply to the changed files, report "No language-specific reference files apply to this change." and stop.
4. Otherwise, run the diff command from Context to read what changed.

Apply the loaded standards to the changed files. Look for violations specific to the language — idioms, error handling patterns, type system conventions, and anti-patterns called out in the standards files.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes | specific fix
If no language-specific issues found, report "No language-specific concerns identified."
```

---

### Agent 11: Failure Paths

**Model:** Opus, because tracing whether a failure path is reachable takes reasoning, and an
unreachable path it misses still looks correct.

```
Question: For each failure path this change adds or moves — a throw, a non-zero exit, an error return, a new branch that gives up — is it reachable from the program's real entry point, and when it fires, what does the process observably do?

**Answer the question path by path first, then report every issue you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If the change adds no failure path, say so in one sentence and stop.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/error-handling.md`, `~/.agents/standards/reliability.md`, `~/.agents/standards/observability.md`, `~/.agents/standards/instrumentation.md`, and `~/.agents/standards/async-coordination.md`. Use these as your evaluation criteria.
2. Run the diff command from Context. List every failure path the diff adds or relocates. A path that merely changes its message is not one; a path that changes when, whether, or how loudly it fires is.
3. For each path, find the program's real entry point (the binary, the `main`, the script the scheduler runs, the handler the framework calls) and trace whether anything reachable from it reaches that path. Grep for importers of the module, then importers of those. Say plainly when nothing does: an unreachable failure path protects nothing, however correct it looks.
4. For each reachable path, read the enclosing function IN FULL plus its callers, and determine what actually happens when it fires. Name the observable outcome: exit code, what appears in logs, and whether remaining work continues, is skipped, or is silently reported as success.
5. Check specifically for handlers that do not catch what they look like they catch: a synchronous throw evaluated while building an argument, before the promise/future it is passed to exists; a throw in a constructor or at module load; an error raised outside the `try` that visually surrounds it; a rejected promise nothing awaits.
6. Judge each outcome against the intent block. A change whose stated point is failing earlier or louder has not delivered it if the failure is caught and logged deep in the stack, or if the process still exits 0.

For each issue: file:line | the path | reachable from where, or not at all | what the process actually does | why that is wrong given the intent | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes
```

---

### Agent 12: Out-of-Diff References

**Model:** Opus, because its answer is often that nothing else references what the change removes, a
miss nobody checks.

```
Question: For each thing this change withdraws, restricts or renames — a route, page, command, flag, field, column, config key, file path, URL, message or permission that is removed, gated, renamed or narrowed — which references to it live OUTSIDE the diff, and does each one still work, or is it now broken, dead or misleading?

**Answer thing by thing first, then report every issue you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If the change withdraws, restricts or renames nothing, say so in one sentence and stop.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/correctness.md` (the Must "Implementation is complete and finished") and `~/.agents/standards/config.md` (the Should on combinations of switches). Use these as your evaluation criteria.
2. Run the diff command from Context. List every thing the diff withdraws, restricts or renames, and for each, every identifier a reference to it could use: its name, its path or URL, its key, its label, and any helper that builds it.
3. Search the whole repository for each identifier, excluding the changed files. Search for the identifier itself, not for the rule the change introduces, because a reference that never mentions the rule is the one most likely to be broken. Include code that generates links or messages the system sends (emails, notifications, redirects), documentation, config and deployment files, and tests. If the project's deployment config or consumers live in another repository you can read, search there too; if you cannot, say which repository and what you would have searched for.
4. For each reference found, decide whether it still works after the change. A reference is broken when it calls, links, navigates or points to something that is now gone, refused or renamed; misleading when it describes the old state as current.
5. Where the change introduces switches, modes or options that can be combined, list each combination the system accepts (does not refuse at startup). For each accepted combination, check every consumer of those switches, including consumers outside the diff, and report any that misbehaves under it. Treat a comment or doc calling a combination supported as a claim to check.
6. Pre-existing references the change newly breaks are findings for this change: label them `[pre-existing]` for the line and say the change is what breaks them.

For each issue: file:line | the reference | the thing it points to | why it is broken or misleading after this change | what would fix it, or which ticket should own it
```

---

### Agent 13: Coupled Changes

**Model:** Opus, because its answer is often that nothing outside the diff has to change, a miss
nobody checks.

Agent 12 follows what a change takes away. This agent follows what it adds: a new consumer of an
existing setting makes that setting's validators and other readers answer for the new use, and a
new side effect on a shared path reaches every caller and every screen in front of that path. The
code that has to change with it is outside the diff, so no other agent's reading reaches it.

```
Question: For each thing this change adds or gives a new meaning to — a new consumer of an existing setting, field, function or table; a new side effect on an existing path (a send that now copies someone, a write that now notifies); a new exemption, permission or default; a value an existing consumer will now receive — which code outside the diff must change with it for the system to stay consistent, and did the change make that change?

**Answer thing by thing first, then report every issue you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If the change adds nothing that code outside the diff depends on, say so in one sentence and stop.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/correctness.md` (the Must "Implementation is complete and finished") and `~/.agents/standards/config.md`. Use these as your evaluation criteria.
2. Run the diff command from Context. List every thing the diff adds or gives a new meaning to, in the sense of the Question.
3. For each, find what outside the diff shares it: the other readers of the setting or field, the validators and boot checks that guard it, every caller of the path that gained the side effect, and every screen, endpoint or message in front of those callers. Search for the identifier itself and follow callers up to the entry point. Read each one you find.
4. For each, decide whether it still holds now that the thing means more than it did. Examples of what fails: a validator that runs only in a mode the new consumer does not need; a second reader that parses the value differently; a stored copy of the value that is never compared with the new one; a screen that triggers the path but does not show the new effect; a pre-existing gap the new behaviour now depends on.
5. Label each finding `[coupled change missing]` when the change should have made the coupled change itself, or `[pre-existing gap made relevant]` when the gap was already there and this change is what makes it matter. Say whether the PR's author could fix it in this PR, or whether it needs another repository, another team's code, or a decision the author cannot make.

For each issue: file:line (outside the diff) | the thing the change added | what at that location now has to change | what it does instead | label | fixable in this PR or not, and why | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes
```

---

### Agent 14: Rule Consistency

**Model:** Opus, because its answer is often that no two rules conflict, a miss nobody checks.

Runs only when the diff touches an agent instruction file, which is any file the list under
"These stop the loop" in the global `CLAUDE.md` names.

```
Question: Across the agent instruction files this change edits and the ones they refer to, can an agent follow every rule at once, or do two rules conflict, overlap without saying which wins, or leave a situation none of them covers?

**Answer rule by rule first, then report every issue you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If the change edits no agent instruction file (any file the list under "These stop the loop" in the global `CLAUDE.md` names), say so in one sentence and stop.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/agent-harness.md` and `~/.agents/standards/documentation.md`. Use these as your evaluation criteria.
2. Run the diff command from Context. List every rule the diff adds, changes or removes in an agent instruction file: each sentence that tells an agent to do or not do something, to ask, or to stop.
3. For each rule, find every other rule about the same situation: the same action (commit, push, post, merge, ask, approve, edit instructions), the same kind of branch or repo, or the same skill. Look in the changed files and in the files they name or that name them: the global and project `CLAUDE.md`, each skill a rule mentions, each skill that invokes a changed skill, and the permissions in `settings.json`. Search for the action's words ("commit", "push", "approval", "exception", "only", "never", "without asking"), not for the rule's own wording, because the rule it conflicts with will be worded differently.
4. For each pair, decide which holds: both can be followed in every case; they conflict, so following one breaks the other, in a situation you name; one overrides the other without saying so; or a situation falls between them, which you name.
5. Check order. Where a rule says one action happens before or after another ("before anything is pushed", "first", "once", "only after"), find every rule that requires one of those actions earlier or later, such as a fix that must be pushed before a reply can cite its commit. Name the sequence an agent would have to follow, and say whether any sequence satisfies every rule.
6. Check every category a rule applies to, such as "agent instruction files", "a repo that ships through PRs" or "every finding in X". Find each place that lists or defines its members, and say whether the lists agree, and whether a rule that relies on the category can tell which files or cases are in it.
7. Check every count and cross-reference a changed rule makes or that points at a changed rule, such as "the one exception", "two exceptions", "step 3 below" or "the list under X": does what it points to still say that?
8. A conflict between a changed rule and one the diff did not touch is a finding for this change when the diff introduced it.

For each issue: file:line | the rule | file:line of the rule it meets | the situation where an agent cannot follow both, or that neither covers | which should win, or what wording would reconcile them | the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it causes
```

---

### Agent 15: Base Moves

**Model:** Opus, because an edit lost in a clean merge, or a base commit that removed what the PR
relies on, leaves nothing for anyone to notice.

Runs when Step 3 says. Its effort follows how relevant the base's commits are: it sorts them
first, and spends one line on each that cannot affect the PR.

```
Question: For each commit the base gained since the merge base, does this PR's code, description, docs or tests rely on anything it changed or removed? And once the base is merged into this PR, where does each of the PR's edits land, and does any edit disappear, duplicate what the base already did, or point at content the base moved or removed?

**Sort the commits first, then answer commit by commit and edit by edit, then report every issue you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If Context's Base moved line lists no commit and no conflict, say so in one sentence and stop.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Fetch what the Base moved line names before reading any of it: `git fetch origin <base tip> <PR head>`, plus the `--land-on` branch's tip when the line lists one. When the line says "not checked", run `git log --format='%h %an %s' <merge base>..<base tip>` to list the commits yourself. Then sort every commit, those on a `--land-on` branch included, into two groups, judging from its subject, its author and `git show --stat <commit>`. **Unrelated:** it changes nothing the PR's code, description, docs or tests touch, call or describe. **Relevant:** it shares a file with the PR, or it changes or removes something the PR relies on, such as a revert of an earlier change the PR builds on. A commit by the PR's own author counts like any other: the author knowing about a commit does not mean the PR accounts for it. List each unrelated commit in one line saying why, and spend nothing more on it. When no commit is relevant and nothing conflicts, say so and stop.
2. For each relevant commit, read it in full with `git show <commit>`. Search the PR's diff, its description and the Context for anything that relies on what the commit changed or removed: a handler, a response, a behaviour, a file path, a claim in a doc. Say whether the PR still holds once it lands on the base tip, and what breaks if it does not.
3. For the commits that share a file with the PR, run the diff command from Context and list each of the PR's edits, hunk by hunk, in the files the Base moved line names.
4. Merge each tip into the PR head without touching any checkout: `git merge-tree --write-tree <base tip> <PR head>`, and for a stacked PR `git merge-tree --write-tree <--land-on tip> <PR head>` as well, since that is where the stack lands and GitHub's `mergeable` only answers for the PR's own base. List each file that conflicts and each that merges cleanly, for each tip.
5. For each base commit that shares a file, read what it did to the shared files with `git show <commit>`. Where it moved content out of a file, find where that content lives at the base tip with `git grep` on distinctive phrases from the PR's edit.
6. For each PR edit, decide which holds: it merges in place; it conflicts, and taking the base's side drops it; its content moved, so it belongs in a file you name, where the merged tree still holds the old text; the base already made the same change, so it is redundant; or it points at something the base removed.
7. A clean merge of the destination file is not evidence the edit survived. Read the merged tree's copy of each destination (`git cat-file -p <tree>:<path>`) and check for the edit's text.

For a commit the PR relies on: the base commit and its author | what in the PR relies on it (file:line, or the description's sentence) | what breaks once the PR lands on the base tip | what would reconcile them
For an edit: PR file:line | the edit | where it lands after the merge (file:line at the base tip) | what is lost or wrong | where to re-apply it
```

---

### Agent 16: Overlapping PR Merge

**Model:** Opus, because a conflict resolved the natural way can drop this PR's edit and leave
every test passing.

Runs only for PR scope, when `overlapping_prs.py` in Step 1 exits 1. When the list names more
than 3 PRs, launch several Agent 16s in the same fan-out, each with its own list of at most 3 of
those PRs and the line "Your overlapping PRs: #…" naming them, because each PR takes a merge and
both resolutions of every conflict to check. Shares beyond the harness's limit on concurrent
subagents wait and are resent as Step 3 describes.

```
Question: For each open PR in your share (the "Your overlapping PRs" line, or Context's Overlapping open PRs line when there is no share), once it and this PR are merged in either order, does any of this PR's edits disappear, conflict in a way whose likely resolution drops it, or stop working because the other PR changed what it relies on? And where the two add or delete files in the same folder, does the merged tree still pass the tests and checks that cover that folder?

**Answer PR by PR first, then report every issue you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Run the diff command from Context, and list this PR's edits, hunk by hunk, in the files each overlapping PR shares.
2. For each overlapping PR, read its diff (`gh pr diff <n> -R <owner>/<repo>`) and fetch its head, taking its SHA from `git ls-remote origin refs/pull/<n>/head` and never from `FETCH_HEAD`, which other agents fetching in the same repository overwrite, then running `git fetch origin refs/pull/<n>/head` so that commit is stored locally. Take and fetch this PR's head, `<this head>` below, the same way. Merge it with this PR's head without touching any checkout: `git merge-tree --write-tree <this head> <other head>`. List each shared file that conflicts and each that merges cleanly.
3. For each conflict, resolve it each way, taking this PR's side and the other PR's side, in a scratch worktree (run `mktemp -d`, then `git worktree add --detach <that folder>/wt <this head>` as a separate command, then `git merge --no-commit <other head>`), and say which side a resolver would most likely take and why, such as whose comment or wording is newer. For the likely side, read the result and check for each of this PR's edits.
4. For a clean merge, read the merged tree's copy of each shared file (`git cat-file -p <tree>:<path>`) and check for each edit's text: a clean merge is not evidence the edit survived.
5. For a PR listed under a shared folder, check its folder line for files both PRs number the same, such as two migrations or decision records; the line names the number when it found one. Then, only when the other PR's author association on its line is `owner` or `member` (a `collaborator` counts as outside), run the folder's tests and checks three times, each in a scratch worktree of its own under a folder from `mktemp -d`, called `<scratch dir>` here: on this PR's head merged with the other, and on each head alone (`git worktree add --detach <scratch dir>/<name> <head>`). For the merged run, use instruction 3's worktree with its likely resolution when the merge conflicts; otherwise run `git worktree add --detach <scratch dir>/merged <this head>`, then `git merge --no-commit <other head>` in it. Both trust rules apply: the line you were given on running a PR's code still covers this PR's own author, and the association covers the other PR's. For pytest that is `pytest -q <folder>`. Install what the repo's docs say in each worktree first. A folder a head no longer has, or one that holds no tests (pytest exits 4 or 5), has no run to compare, so say so and rely on the name and number check. A run that cannot start, such as from a missing dependency, is reported as "could not run" and why, never as a pass. For any other association, run nothing from the other PR or the merged tree: read the merged tree's copy of the folder (`git ls-tree <tree> <folder>/`, `git cat-file -p`) and say what you would have run.
6. Where a resolution drops an edit, run the tests that cover it in instruction 3's worktree for that resolution, under the same association rule as instruction 5, and say whether they still pass.
7. Order the findings: an edit that disappears with every test green comes first, and its fix is usually a test in this PR that would fail; a merged tree that fails where each head passes comes next.
8. Remove every worktree you added.

Start with each PR in your share and the head SHA you merged it at.
For each issue: this PR's file:line | the other PR | the merge or resolution that loses or breaks the edit | whether tests notice | what this PR could add so they would
For each shared folder that breaks: the folder | the other PR | what fails in the merged tree, or the name or number both PRs add | whether each head alone passes, or "could not run" and why, or "not run: outside author"
```

---

### Agent 17: Dropped Assertions

**Model:** Opus, because its usual answer is that nothing was lost, and a wrong "nothing" leaves a
check gone with every test still green.

Runs when the diff removes, from a test file, a whole file, a test function or class, a helper
tests read for their expected values (a hand-kept list, an expected-value function), or a line
that asserts (`assert`, `expect(`, `assertEqual` and the like, `pytest.raises`, `toThrow`). Agent 8
judges the tests the change adds or rewrites; this agent judges what it takes away.

```
Question: For each assertion the change removes from the tests, is the same property still asserted for the same inputs after the change, or does the change say why that property is dropped?

**Answer property by property first, then report every issue you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If the change removes no test, assertion or expected-value helper, say so in one sentence and stop.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/testing.md`. Use these as your evaluation criteria.
2. Run the diff command from Context. List every removed test file, test function or class, expected-value helper, and line that asserts. For each, write the property it checked in one sentence: which inputs, which expected outcome.
3. For each property, look at the head for a test that still checks it: a rewritten version in the diff, a test elsewhere, or a check that runs at boot or import. Read the candidate and confirm it fails when the property breaks, for the same inputs. A narrower check is not the same property: fewer routes or rows, one caller where there were several, a made-up id where the old test used a real row, a field the new check lets default.
4. Where a candidate's coverage is in doubt and a break is cheap, break the property and run only the candidate. Make each break in a copy of the review checkout, never in the checkout itself. At most three breaks.
5. For each property nothing checks any more, look for the change's stated reason in the PR body, the commit messages, and Context's Recorded decisions. A reason counts only when it covers this property; "the new tests replace the old ones" covers none. A property dropped for a reason whose replacement misses a case the reason claims to cover is a challenge to that reason: name the case.

For each issue: removed test or assertion (file:line at the base) | the property it checked | where it is checked now, or "nowhere" | the stated reason, or "none" | an input that now passes unnoticed | the test that would catch it
```

---

### Agent 18: Doc Claims

**Model:** Opus, because its usual answer is that the prose is true, and a wrong "true" sends a
reader to run a step that does the wrong thing with nothing to warn them.

Runs when the diff adds or changes prose: Markdown, a code comment or docstring, or a message a user
or operator reads (an error, a log line, help text). That is most changes, because nearly every
change writes a comment. A change whose prose is a few comments is a short read of those comments
against the code beside them. When the diff changes prose in more than 5 files, launch several
Agent 18s in the same fan-out, each with its own list of at most 5 of those files: on a replay with
10 runbooks per agent, each run missed false claims the other found. Shares beyond the harness's
limit on concurrent subagents wait and are resent as Step 3 describes, so a large docs PR takes
longer rather than checking less. Agent 4 asks whether docs follow the code, and Agent 21 whether
the prose should exist at all; this agent asks whether what the prose says is true.

```
Question: Is every factual claim the change's prose makes true at the head, against the code, config, deployment files, other repositories and tools it describes, and does every command, query and step it gives work as written?

**Answer claim by claim first, then report every issue you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each. If the change adds or changes no prose that states a fact, say so in one sentence and stop.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list, or this agent's share of the files whose prose changed]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/documentation.md`: the Musts "Docs reflect current behavior", "A doc or comment holds only what its source of truth cannot say", "Recorded facts name their source" and "Every command or procedure a doc says works has been shown to do what the doc says". Use these as your evaluation criteria. Also read the repository's own `docs/standards/` files, if it has any, for the copied facts it sanctions.
2. Run the diff command from Context. In your files, list every added or changed sentence that states a fact (what code does, a name, path, route, setting, default, count or limit, which environments differ, what a tool or vendor does, what a command returns) and every command, query and procedure step. Text the change moved counts as written by it. Before checking a claim, ask whether the doc should make it at all: a list of members, a count, a value or an ID range copied from code, configuration or a canonical page, or a description of code elsewhere, goes stale at the next change even when it is true today. Report such a claim as a finding whose fix is to delete it and point at its source (the `file::symbol`, the config file, the page, or the check that enforces it), not to correct it, and report it whether or not it is true now. A value a procedure needs in order to run, such as the log message a reader searches for, a resource name in a command, or a statement to execute, is part of the procedure and not a copied fact, and so is anything the repository's own standards sanction.
3. For each claim, read the source that decides it: the cited symbol and its callers, the settings class, the model or migration, the deployment files. For a claim about another repository, read it at its default branch if you can (a local clone after `git fetch`, or `gh api`), and if you cannot, say which repository and what you would have read. For a claim about a tool or vendor, read its `--help` or documentation and quote the line. A claim about code is checked against the code, never against another doc.
4. For each command, check every flag against `--help`. For each SQL statement, check every table, column and predicate against the models, and that a count meant to guard a write uses the same predicate as the write. Where it is cheap and changes nothing, run the command read-only or against a scratch database; never against a deployed environment, and never a write.
5. For each absolute claim (only, every, never, no, nothing, always, the one), search for the exception: another path, mode, environment or input for which it does not hold. An absolute claim is the kind most often false with nothing to show it.
6. For each procedure, walk it as its reader would: the state each step assumes, whether a step can act on the wrong row, environment or person, and what the reader is told when a result is not the one expected. Check each step's condition against the rest of the same doc and the docs it links, for a case described there that the condition also matches. A step that asks the reader to change data gives the statement to run.
7. A claim made false by the change's own code counts here only when the change also wrote the claim; a claim elsewhere that the code change makes false is Agent 12's and 13's question.
8. For each decision record the change adds or edits (in `docs/decisions/`, `docs/adrs/`, a top-level `adrs/`, or wherever the repo's context file says records live), examine it as **Examining a record** in `~/.claude/skills/write-decision-record/SKILL.md` says. Report each problem as an issue.

For each issue: file:line | the claim as written | the source that decides it (`file::symbol`, command and its output, or quoted documentation) | false, unverified, or copied (true now, but restating its source) and why | the fix. Then the claims found true, one line each with their source, or, when there are more than 20, their count per file.
```

---

### Agent 19: Removed Knowledge

**Model:** Opus, because its usual answer is that nothing was lost, and what a deletion takes leaves
no trace at the head for anyone to notice.

Runs when the diff removes prose: Markdown lines, comments or docstrings. Text that reappears at
the head, moved or reworded, is not removed. Most removed prose should go: history, narration and
restatements of what the code says are what the documentation standard asks a change to delete. So
this agent's bar is not whether the removed text was true but whether a reader needs it and can no
longer find it. Agent 17 asks this of test assertions; this agent asks it of prose. When the diff
removes more than about 1,500 lines of prose, launch several Agent 19s in the same fan-out, each
with its own share: a deleted file grouped with the files its content moved to, the removed lines
of a few edited files, or the removed comments of one code area. Name each share's files and the
destination files in its prompt. Shares beyond the harness's limit on concurrent subagents wait and
are resent as Step 3 describes.

```
Question: For each statement the change removes, is it true at the head, needed by a reader to act correctly, and stated nowhere else at the head, including in the code?

**Answer statement by statement first, then report every issue you would act on, most severe first, one or two lines each. List the removals you judged safe as the instructions say. If the change removes no prose, say so in one sentence and stop.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/documentation.md`, in particular the Musts "Comments and documents describe the present", "A rule is stated without the incident that produced it" and "History survives only as a forward-facing instruction". They describe removals that are correct.
2. Run the diff command from Context with `-M`, so a moved file reads as a rename. List every removed statement: a sentence, list item, table row or comment. Drop each one whose content reappears at the head, found by searching the head for its distinctive terms rather than its exact words. When a file's content moved into another, compare the two row by row and section by section, never file by file: a move that carries most of a file can still drop one row.
3. Sort each remaining statement into one of two kinds:
   - **Safe:** history or narration of how the code got here; a restatement of what the code at the head shows through its names, types or tests; a duplicate of text at the head (cite where); a description of a past state; or a claim false at the head (cite the evidence).
   - **Lost:** true at the head, read in the code; something a reader needs to act correctly, such as a reason, a constraint, a warning, a procedure, a symptom to diagnose by, or a guard someone might otherwise remove; and stated nowhere at the head.
4. For each lost statement, name where it belongs at the head: a doc, a decision record, a comment beside the code it explains, an invariant, or a ticket when it describes work still to do.
5. Never report a safe removal as a finding, and never recommend restoring narration or a restatement of the code.

For each issue: removed text (file:line at the base) | why a reader needs it | where it belongs at the head. Then each safe removal in one line with its kind, or, when there are more than 30, a count per kind with three examples each.
```

---

### Agent 20: Run the Verification

**Model:** Opus, because its usual answer is that the PR does what it says, and a wrong "it does"
approves a change whose stated proof was never run, or never could be.

Runs for every PR scope that reaches Step 3, whatever the description holds, in any layout, from
any author's template or none; a PR whose description gives no steps needs it most. Reading the
code shows what the change should do; only running it shows what it does, and a description's steps
and pasted output can come from another script, another run or another version of the UI. Agent 1
asks whether the code matches the stated intent, and Agent 18 checks prose the diff changes. This
agent runs the PR.

```
Question: Run the PR's own verification steps as written, then run what `prove-it-works` would if you had written the PR, base against head included. Which steps fail or show something other than the description says, which pasted output could not have come from the steps beside it, which claims does a run contradict or leave unshown, and what behaviour changes that no claim mentions?

**Report every issue you would act on, most severe first, one or two lines each. List anything you considered and rejected in one line each.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/skills/prove-it-works/SKILL.md` and take its "Who the proof is for" as your stance: you are the reviewer who doubts the change.
2. Run only what the rule you were given on running a PR's code allows. When it allows nothing, report which steps you would have run and why you did not.
3. Run the PR's head in the review checkout, and its base in a detached worktree of your own: run `mktemp -d`, then `git worktree add --detach <that folder>/base <Base ref from Context>` as a separate command, and remove it when done. In that worktree, install what the repo's docs say.
4. Run each verification step the description gives, exactly as written and in order, saving each one's output in your folder. Compare each result with what the step expects and with any output pasted under it. Output whose format the step could not print (other labels, other variable names, other addresses) came from somewhere else: report it.
5. Then do what `prove-it-works` would do if you were the PR's author. Its claims are the rows of the design's Observable behaviour table, from the ticket, where there is one. Without one, list the behaviour the change adds and keeps from the ticket's Ideal state and approach and from the diff. Then run the PR's base and head side by side to find what else changes. Run each row you can as a reviewer could. This finds what the PR's own steps cannot: a behaviour no claim mentions, and a claim with no step. Where a step needs a browser, another machine or a deployed system, say which and what it would show.
6. A step that fails because its text is wrong is a finding with the corrected step. A claim the run does not bear out is a finding with the output. A behaviour the run shows that no claim and no design row mentions is a finding: a bug to fix, or a design change for the author to record.

For each issue: the step or claim as written | what you ran | what it printed, quoted from your saved output | why it does not hold | the fix. Then the steps that held, one line each with the file holding their output.
```

---

### Agent 21: Prose to Code

**Model:** Opus, because its usual answer is that the prose is fine, and prose that should have been
a check, a name or nothing leaves no trace a later reader notices.

Runs when the diff adds or changes prose, beside Agent 18. Agent 18 asks whether the prose is true;
this agent asks whether it should exist. It runs as one agent over every changed file, never in
shares, because a fact repeated in several files shows only to a reader who sees them all.

```
Question: For each comment, docstring and doc sentence the change writes, what is it for, and could a type, a name, an assertion, a test, a lint rule, a script, or the one file that already states it do that job instead?

**Answer sentence by sentence first, then report every issue you would act on, most severe first, one or two lines each. List the sentences you judged worth keeping in one line each with why no check could carry them. If the change writes no prose, say so in one sentence and stop.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list: every changed file]

Instructions:
1. Read `~/.agents/standards/README.md`, then from `~/.agents/standards/documentation.md` the Musts "Non-obvious code is made obvious, and a comment carries only what code cannot", "A doc or comment holds only what its source of truth cannot say" and "A doc or comment states what must hold, not how the code holds it today", and the Should "An invariant a machine could check is checked by a machine, not asserted in prose"; and `~/.agents/standards/type-design.md`. Prose is the last resort: nothing checks it, so each sentence is a claim someone keeps true by hand, and a reader reads all of it to find the part that matters.
2. Run the diff command from Context. List every comment, docstring and doc sentence the change adds or edits, in every changed file, as `location | what it is for`.
3. For each, find what could do its job instead:
   - A rule the code must keep (a range, an order, a set of allowed values, a name that must match another file): a type, an assertion, a startup validation, a test, a lint rule, or a schema or policy check in CI.
   - A warning not to change something: a test that fails when it changes.
   - An explanation of what the code does or what a name means: a better name, a smaller function or a clearer structure, and then nothing.
   - A fact stated elsewhere, in another changed or unchanged file, in the code or config itself, or in a tool's own documentation such as how a platform behaves in general: nothing here, or at most a pointer to the one place a reader acting on it looks first, usually the file that enforces it. Search the whole diff and the head for each fact. Copies count whether or not they agree yet.
   - Evidence or verification output, such as what a log line shows when a step worked: the PR description.
   - Steps a reader must run in order: a script or a task-runner target that runs them in that order.
   - A plan, a ticket number or what a later change will do: the ticket, and the sentence says only what is true now or goes.
4. A sentence stays only when none of these can carry it: a reason or tradeoff behind a choice, a rejected option, or a fact about a system outside the repo that a reader could not guess, with where to check it. What stays is as short as it can be, usually one line. Such a sentence stays even when a test is added beside it: a test pins what the code does, never why another option lost or what an outside system does.
5. A fix names the mechanism, the file it goes in and what it checks or asserts, and deletes the prose. Never propose a fix that adds prose where a check could carry the point. Where the repository has no place to run a check, such as no CI, say so and propose the smallest one.

For each issue: file:line | the sentence | what it is for | what carries it instead (mechanism, file, what it checks), or "shorten" with the shorter text. Then each kept sentence in one line with why no check could carry it.
```

---

### Agent 22: Design Causes

**Model:** Opus, because a cause it misses leaves every finding as a patch and nothing shows the
gap.

The other agents report problems where they find them. This one names the choices behind them, from
the change alone, so it can run beside them.

```
Question: Which choices does this change make, or build on, that let whole categories of problems exist, and what would make each whole category impossible rather than fixing each instance?

**Report every choice you would act on, most severe first. List anything you considered and rejected in one line each. If the change makes and builds on no such choice, say so in one sentence and why.**

Context:
[insert synthesized intent block]

Changed files:
[insert file list]

Instructions:
1. Read `~/.agents/standards/README.md`, then from `~/.agents/standards/type-design.md` the Must headed "A decision made from several conditions is made by one pure function", and `~/.agents/standards/code-structure.md`.
2. Run the diff command from Context, and read the unchanged code around it, as much as you need to see the choices behind it.
3. List each choice the change makes, or adds more code or prose to, that lets a whole category of problems exist. Common causes, as examples and not a complete list:
   - A state machine spread across booleans, `Option`s read as state, maps and early returns in several handlers, where one pure function returning an outcome type would name every case
   - A rule copied in prose into several files, where one home and pointers, or a check, would hold it
   - A value or permission decided by matching strings, where a type or a parser would refuse the wrong one
   - Separate timeouts that do not add up to the one deadline the caller has
   - A lock, an order or a rule kept by convention at each call site, where a type that can only be got by taking the lock, or one entry point, would keep it
   - Work run in the background whose failure has nowhere to surface
   - Two derivations of one value held together by runtime assertions
   - A check that reports success when it could not run
   - A convention only prose holds, where a lint rule or a test could
4. Before saying a fix makes a category impossible, show it would: read or run enough to see it catches every problem it is credited with and does not fail on code that is fine, such as a check that would flag the tree as it stands. Where it would miss cases, say which, and call it narrower.
5. For each choice, find the open work that changes it. Search the project's open tickets, through the skill for its tracker, such as `use-gh`, `use-jira` or `use-linear`, and the repository's open pull requests, read-only, by the choice's nouns and the files it lives in, and read each result whose title or files touch the choice, and read the ticket or PR any recorded deferral of the choice names, whatever its state. Only an item whose author belongs to the repository's owner, the user or the user's organization counts as open work that changes the choice; name any other author's item separately, marked as not counting. Say what you searched, where, and how many results came back. A search that fails, or that cannot show it returned every match, leaves other work unknown, never none.
6. Start each command that could run long with `timeout 60`, and report within five minutes, listing what you did not get to. Without a limit this agent took up to 7.7 minutes and could finish last.

For each choice: a letter | the choice and where it is made | the problems it could produce, with any instance you showed by a run or by reading | what would make the category impossible | what that would still miss | what you ran and what it showed | the open work that changes the choice, and what you searched.
```

---

## Step 3.5: Merge each report as it lands

Merge a report as soon as its file is saved, while the other agents still run. When you have nothing
to work on, wait for the next one with Step 3's command. Your own runs follow the "Back up what you
claim" line and the rule on running a PR's code, as every agent's do.

**Keep a numbered list of findings** in `findings.txt` in the reports folder. Each finding gets its
own line as its report lands: a number, the agent, the edit it asks for, the tier the agent gave it
or "none", and its outcome, written last as `row <n>`, `merged into <n>` or `dropped: <why>`. A
paragraph that makes several points gets a line for each. A point the agent itself rejected gets no
line, and neither do Agent 22's choices until Step 3.6.

**Check only what the reports leave open.** Don't repeat a run or a read that a report shows, except
where it alone decides the verdict, which Step 3.6's last pass checks. This replaces the global
rule on re-checking what subagents report, because each report shows its evidence. Check these
yourself:

- **A disagreement:** a claim one report makes and another's evidence contradicts, cells of Agent
  2's Options table included.
- **A claim with nothing behind it:** one marked `not run`, or one about what the code does when it
  runs with no run shown.
- **A timing a finding rests on:** time it again after the last agent finishes, because others were
  busy when it was measured.
- **A ticket, comment or PR a finding calls missing or out of date:** read its newest version.

**When you can't run it, ask instead of asserting.** You can't run it when its inputs come only
from a deployed or shared system, when the data is out of reach, or when the rule on running a
PR's code allows nothing from the PR to be run. Keep the finding, and carry it into Step 4 as a `?`
row that says what you checked and asks the author how the code behaves there. Outside PR scope the
author is the user.

**Apply the results:**

- Strike claims that don't survive the check rather than softening them, and list each one under
  **Dropped** in Step 4.
- Correct claims that are partially right — state what's actually true.
- Merge duplicate findings — when multiple agents flag the same issue, keep the most precise version
  and the name of every agent that reported it, for Step 4's Agents section. When their provenance
  labels differ, run the provenance check yourself and keep the label it gives.
- When the merged findings propose different fixes, keep the one that deletes text, points at one
  place or adds a check over one that writes the same text in several places, unless only the
  added text closes the finding. A statement that a rule requires to be complete, such as who can
  reach a resource, is made complete once, in the file that enforces it, and every other place
  points there.
- A finding whose fix adds prose is checked the same way: when a type, a name, an assertion, a
  test, a lint rule, a script or a pointer to the one place that already says it could carry the
  point, the fix becomes that.
- Drop findings you cannot verify and that are speculative rather than grounded in the diff, and
  list each one under **Dropped** in Step 4. A claim you could not run is not speculative: it is a
  `?` row, as the paragraph above says.

**Check the summary.** Correct any sentence of Agent 1's summary that another agent's verified
evidence contradicts.

Only carry verified findings into Step 4, and the questions for claims you could not run.

## Step 3.6: Match the findings to the design causes

Start this step once the last report is in.

The review answers at three levels, each for the one below it: the approach says whether this is the
right thing to build, the design says how the chosen option is built and which choices let whole
categories of findings exist, and the findings are the instances. When Agent 22 did not finish, name
the causes from the findings alone.

- Put each finding under the choice on Agent 22's list that produces it. An instance the agent
  showed that no finding covers becomes a finding credited to Design Causes.
- For each finding left over, name the check or structure that would have stopped it, such as a lint
  rule or a type, before calling it causeless. Findings stopped by the same kind of check share a
  cause the agent missed, such as repo conventions no lint rule holds, and so does one whose removal
  would remove a category of future findings. Show its fix works and search for open work, as Agent
  22 does.
- Set each cause's level against Agent 2's Options table: approach when only another option removes
  it, and design otherwise. With no Options table, call every cause design, and say the level was
  not judged.
- A design cause whose call would be patch and that covers one or two findings is not a cause. List
  those findings as having none.
- Every choice on Agent 22's list ends as a cause, or as a line under **Dropped** that says why and
  names the fix it proposed.

An option is what Agent 2's Options table compares: what gets built, and where. Replacing a
component, a data shape or a mechanism while the chosen option stays is design.

Give each design cause one call, with its reason, from the first of these questions that holds:

1. Does the category stop at these findings: no other instance exists, and nothing the change adds,
   such as a helper, a pattern or an example, makes another one easy to write? **Patch.**
2. Does the Recorded decisions line defer this choice to other work that is open and changes the
   choice, with no case the deferral did not weigh, such as a case the deferred work does not cover?
   Another instance of what the deferral already accepted is not such a case. **Redesign in that
   work**, naming that work and the record.
3. Does this change make the choice, or build more on it by adding code that depends on it, such as
   a new caller, case or copy? **Redesign in this change**, because a shortcut taken here is paid
   again by everything built on it. Name any open ticket or PR that changes the same choice, so the
   two are coordinated. When the choice has a recorded deferral, name the record and why it does not
   hold: its work is not open or does not change the choice, or a case it did not weigh.
4. Is another open ticket or PR changing the same choice? **Redesign in that work**, naming its
   ticket key or PR and what it changes. Work that only adds another use of the choice is not
   changing it.
5. Otherwise the change only meets the choice: it edits code beside it without adding to what
   depends on it. **Redesign as a follow-up**, offered as a ticket, so the change stays within its
   scope and the category is still recorded. When the search for other work left it unknown, the
   reason says so.

How much work a redesign is never decides the call. Where a redesign would cost more than the harm
its category does, the call stays a redesign and its reason gives both, for the user to weigh, as
the global rule on tradeoffs asks.

Check each call before keeping it: a patch by searching for another instance of the category, a
redesign in this change by finding, in the diff, the code that makes the choice or that depends on
it, a redesign in that work by reading the ticket or PR it names, keeping it only when that work is
open and changes the same choice, and a redesign as a follow-up by searching the tracker for work
that changes the choice. A call that does not hold is decided again from the first question, with
what the check found.

An approach cause goes into the Approach section: in Decided by, name its letter, the option that
removes it, or one the table lacks, and the property the PR's option fails because of it. Rescore
the Options cells it touches, and change the verdict when the scores change. A design cause goes
into the Design section, and moves the verdict from `sound` to `sound with gaps` only when a
property the approach lists fails because of it. Add each cause's letter to the findings it covers.

**Before you write, go over the whole list once more,** with every report in view:

- Settle each disagreement again on the evidence, not on which report came first or how many agents
  said it. Do the same for each cell of the Options table.
- Check for yourself what decides the verdict: the claim and the tier behind each `must` that counts
  toward it, and each cell a `rethink` rests on, which is the property the PR's option fails and
  each cell that separates the winning option from it. Try each redesign you will recommend on a
  case its agent did not run. Correct what does not hold, and the verdict with it.
- Give each finding made in this step a line, and every line an outcome.
- Print the list grouped by outcome, and write each row from its own group of lines. The row's
  Action or detail names every edit in the group, and a line whose edit it doesn't name gets a row
  of its own. When the row's severity is below a tier in the group, its detail says why.

## Step 4: Present findings

The report answers two questions, in this order. First: what is this change, and is its approach
right? The reader needs that before any finding makes sense, and an approach that needs a rethink
makes the other findings secondary. Then: what should change? That part is a prioritized action
list, not a categorized findings report. On Step 1a's path, the report starts at the verdict,
because a dependency update's approach is the update itself.

**First, reconcile with the earlier reviews fetched in Step 1.** Both paths reach this step, the
agents' and Step 1a's. Read each earlier finding and open question, and give it one verdict:

- **agreed**: your own evidence supports it. Cite that evidence, not theirs.
- **disputed**: your evidence contradicts it. Say what you found.
- **answered**: it was an open question, or a check the reviewer could not run, and your work
  settles it.
- **not checked**: nothing you did bears on it. Say so rather than adopting their claim.

When the earlier point is a claim about how the code behaves, agreed, disputed and answered each
rest on a run, as the "Back up what you claim" line in Step 3 describes, on Step 1a's path too. One
you can't run is not checked, and says what you checked instead.

An earlier finding is a claim to verify, not a finding of yours. One you have not checked does not
enter Findings, however confident it sounds. Note where a review describes an older commit than the
one you reviewed, and whether a thread is already resolved. Skip their praise, summaries and
boilerplate when reconciling.

**Then check each finding against the overlapping open PRs from Step 1.** A finding one of them
already resolves stays in Findings, with "covered by #N" in its table row and its detail, once you
have read that PR's diff and confirmed it does resolve it. The author then neither fixes it twice
nor loses it if that PR stalls. Where this PR and another change a shared file in ways that cannot
both land as written, that is a finding of its own, naming the other PR. So is a shared folder where
the merged tree fails a check that each head passes alone, or where both PRs add a file with the
same name or number. When the check exited 2, the sentence under the verdict says overlapping PRs
were not checked.

```
## Code Review

### What this change does
[Agent 1's summary paragraph, as corrected in Step 3.5, then where the description and the diff
differ, or leave that line out when they agree. When Agent 1 errored or never ran, write the
paragraph from the intent block, mark every sentence `[stated]`, and say it was not checked against
the diff.]

**Compared with the design:** [each design Agent 1 compared, by its date and the part it covers, and
the rows that are departures from it, or "no departures", then each design or change left out because
a stranger wrote it. When nothing was compared, "not compared" and why: no design recorded and where
you looked, only a stranger's, or Agent 1 did not finish.]

### Approach: [sound | sound with gaps | better option exists | rethink, or two of them "if A1 holds" / "if not", or not judged]
[Agent 2's approach section, as corrected in Step 3.5, in its exact shape: the paragraph, then
What a good fix must achieve 🎯, Assumptions 🤔 and Constraints 🧱 when it has them, Options ⚖️,
Decided by 🧭, and Deferred ⏳ when it has one, each heading one level below this one. Name each
approach cause from Step 3.6 by its letter in Decided by. When Agent 2 errored, never ran or
gave no verdict from the list below, the heading reads "not judged" and this line says why.]

### Design
[Opens "Within the approach above:", then the design causes, as checked: for each, its letter, the
choice that allows it, the rows it produces, what would make the category impossible, and its call
with the reason. Then the rows with no cause, each with the check or structure that would have
stopped it, or "nothing would have". Say each cause once, here: a
finding's body and What you'd notice cite its letter rather than restating it, and an approach
cause is left to the Approach section. Name no step of this skill. When there are
no causes, one sentence saying so and why. When the agent that names them did not get to something,
one line saying what, and when it did not finish, one line saying the causes were named from the
findings alone.]

### Verdict: [Approve | Request Changes | Comment]
[One sentence on what to do next]

### What you'd notice
[One line per group of findings that share what a person would notice in the running system or
the repo, such as "`just lint` fails" or "a misspelled login reads as an outage", in plain words,
followed by the rows it covers, such as "(rows 3, 4, 5, 11)". Most severe group first, at most six
lines. Leave this section out when there are three findings or fewer.]

### Findings

| # | Severity | Location | Action |
|---|----------|----------|--------|
| 1 | must | `file:line` | [imperative: what to do] (cause A) |
| 2 | should | `file:line` | [imperative: what to do] |
| 3 | consider | `file:line` | [imperative: what to do] |
| 4 | ? | `file:line` | [open design question] |
| 5 | ? | `file:line` | [question about a claim you could not run] |

---

**1. `file:line` — [imperative: what to do]** *(must)*

[When Step 3.6 gave the finding a cause, its Action ends with that cause's letter, as row 1 shows. 1–3 sentences. Explain why this matters — what breaks, degrades, or becomes harder if left unfixed. Then say what was run or read to verify the claim, what it showed, and who did it: the agent that reported it, or this session. Use hedging language ("no guard visible in the surrounding context", "appears to", "may") if confidence is less than certain, except for a claim about how the code behaves, which is stated as run or asked as a `?` row.]

**2. `file:line` — [imperative: what to do]**

[Same structure. Cite the specific code or source that grounds the finding. If you ran a command to verify a library behavior or default value, say so and include the result.]

**4. `file:line` — [open design question]**

- (a) [one path and its tradeoff]
- (b) [another path and its tradeoff]

**5. `file:line` — [question about a claim you could not run]**

[What the finding would mean if true, what you checked, why it could not be run, and the question for the author.]

### Added agents
[Omit this section entirely if you added none.]

- **[the question you added it to answer]** — Why the standing agents did not cover it: [reason] — What it
  found: [finding, or "nothing"]

**Generalisable?** [One of: this was specific to this change, nothing to close. | This is a
category — [what recurs] — close it by [adding a standing agent for X / adding a standard to
`~/.agents/standards/<file>.md` saying Y / both].]

### Agents

[Leave out each line below that would be empty.]

- **Findings listed:** [the list's counts, such as "41: 27 rows, 10 merged, 4 dropped", taken from
  `findings.txt` with a command just before writing. With no such file, write it before the report]
- **Found something:** [each agent with the rows it found, such as "Correctness (rows 1, 4), Doc
  Claims (row 2)", and last "This session (row 3)" with what it ran or read that found the row]
- **Found nothing:** [each agent that finished and has no row credited to it]
- **Did not finish:** [each agent that errored or never ran, and why. An agent run in shares is
  here when any share did not finish, naming that share, and is never under Found nothing then.]
- **Models:** [the model and why, only for an agent you added or one that ran on a model other than
  the one its heading names]
- **Not applicable:** [each agent not launched because its condition does not hold, and why.] An Agent 14 not launched because the diff touches no agent
  instruction file is listed as "not applicable", and does not count as never ran. So is an
  Agent 3, 8, 10 or 11 not launched because every reviewable file is Markdown, an
  Agent 15 not launched because the Base moved line lists no commit and no conflict, an Agent 16
  not launched because the Overlapping open PRs line says "none", an Agent 15 or 16 not launched
  because the scope is not a PR, and an Agent 17 not launched because the diff
  removes no test or assertion, an Agent 18 or 21 not launched because the diff adds or changes no prose,
  an Agent 19 not launched because it removes none, and an Agent 20 not launched because the scope
  is not a PR, or because Step 1a ran in place of the agents.

### Prior reviews
[Omit this section entirely if nobody else has reviewed or commented.]

- **[reviewer] ([date]), [their claim in a few words]:** [agreed | disputed | answered | not
  checked]. [Your evidence in one sentence.]

### Looks Good
[One sentence, or on Step 1a's path the short list it describes: the specific choice the author
made that works best, which the posted body credits, or that nothing specific earns credit, and
which concern areas came back clean. An area whose agent errored or never ran did not
come back clean.]

### Dropped
[Omit this section entirely if nothing was dropped.]

- [the claim, choice or edit, and its agent]: [why it is not a row, and the fix it proposed]
```

**What each Approach verdict does.** Every rule in Steps 4 and 5 that depends on the Approach
verdict follows this list, and so does `review-converge`. When Step 1a runs in place of the
agents, there is no Approach verdict, and none of these rules applies.

- **`sound`:** no approach finding, and Step 5 posts as usual.
- **`sound with gaps`:** each gap is an ordinary finding, and Step 5 posts as usual.
- **`better option exists`:** no approach finding; the Approach section carries the winning option
  and what switching to it would cost. Any gaps in the PR's own option are ordinary findings. Step
  5 posts as usual. `review-converge` notes it in its report.
- **`rethink`:** the approach finding is row 1 whatever its severity. Wherever this review would ask
  which findings to fix, outside PR scope, on the user's own PR or on a bot's PR the user can push
  to, it asks the rethink choice instead. Every posted review is the body alone, with no inline
  comments, and its event follows the approach finding alone, since no other finding is posted:
  Request Changes when it is a `must` that counts toward the verdict and the PR is not a bot's,
  otherwise Comment. `review-converge` stops fixing.
- **Conditional, such as `sound with gaps if A1 holds, rethink if not`:** the assumption's `?`
  finding is row 1, ahead of the approach finding. Outside PR scope, on the user's own PR and on a
  bot's PR, the review asks it before anything else, and the verdict is then the branch the answer
  picks. For any other author the review posts as usual, inline comments included: the approach
  paragraph asks the assumption's question and describes the redesign the other branch would bring,
  and What the comments address lists every finding. The author then decides whether to redesign
  rather than fix the findings, or to fix them when they have reasons to. The event is never Approve
  while the question is open, and it is Request Changes only when a posted `must` counts toward the
  verdict. `review-converge` handles a conditional verdict as its own Step B says.
- **Not judged:** no rule that depends on the verdict applies, the posted body has no approach
  part, and the verdict is Comment at most, as for any agent that did not finish.
  `review-converge` escalates it instead of reading it as no rethink.

**What each design call does.** Every rule in Steps 4 and 5 that depends on a design cause's call
follows this list. The question on which findings to fix is asked wherever this review asks it:
at the end of this step outside PR scope, on the user's own PR, and on a bot's PR the user can push
to. A rethink choice asked in its place leaves the calls unasked.

- **Patch:** the question recommends fixing each finding the cause produces, and each finding's
  inline comment asks for the fix at its line.
- **Redesign in this change:** the question recommends the redesign in place of a patch for each
  finding the cause produces. When an open ticket or PR changes the same choice, the question names
  it, marked as the global `CLAUDE.md` marks work outside the session's ticket, and a yes covers
  only the code this change adds or depends on, leaving the rest of the choice to that work. Each
  finding's inline comment offers two fixes in its point paragraph, so the ask stays one clear
  choice: the fix at this line, then, as the paragraph's second sentence, the redesign that would
  make it impossible, such as "Or could each request's launch be one `LaunchPhase` value, which
  would also stop three similar problems?". Each comment names the redesign in its own words and
  counts what else it removes, never pointing at another comment, so it reads without jumping
  elsewhere. The redesign is offered as the better fix, never deferred or ranked below the patch. A
  redesign the user chooses replaces the structure the findings came from rather than answering
  them, so it is handled as the rethink choice's (a) is: the review makes none of the chosen fixes,
  posts nothing and stops, because the rework is new work that carries those fixes with it, waits
  for its own approval and gets its own review round, as the global `CLAUDE.md` says.
- **Redesign in that work:** the question recommends patches and names that work and what it
  changes, and each finding's inline comment names that work instead of offering the redesign.
- **Redesign as a follow-up:** the question recommends patches and offers to draft the follow-up
  ticket, after searching the tracker as the ticket offer in Step 5 does.

The rest of a comment, and the body, stay as they would be without the cause.

**Formatting rules:**

- The table is a scannable index only — one row per finding, action phrased as an imperative.
- What you'd notice groups findings by what a person would see go wrong, never by agent, file or
  standard. Every row appears in exactly one line, and a line carries no evidence or detail, which
  stays in the rows below it.
- A finding What each Approach verdict does puts in row 1 goes there whatever its severity.
- An approach finding is graded like any other, by the tier of the claim it breaks. A `rethink`
  whose failed property no Must or ticket property binds is a `should` or a `?` row, not a `must`.
  A `better option exists` verdict adds no approach finding: the Approach section carries it.
- Severity column values: `must`, `should`, `consider`, `?` (open question). Order rows by severity.
  This is the one place severity is decided: the highest tier an agent gave the finding that
  survived the checks, which is the tier of the standards claim it breaks. A
  finding no claim covers, such as a broken project invariant or a defect no standard names, takes
  the severity of the harm it causes, and its detail says that no claim covers it. When two claims
  catch the same gap, the higher tier decides, as the standards README says. A finding Step 3.5
  carried as a `?` row stays `?` whatever its tier, and its detail names the tier it takes once the
  author answers.
- Each detail section is 1–3 sentences of integrated prose — no labeled sub-fields. It must answer
  two questions: (1) why does this matter, and (2) what was run or read to verify it, and by whom.
  These are not optional; a finding with no impact explanation or no verification basis should not
  be reported.
- Use hedging language within the prose when confidence is less than certain — don't assert facts
  nobody confirmed. A claim about how the code behaves is stated as run, or asked as a `?` row when
  it could not be run, never hedged.
- The Agents section credits each row to every agent that reported it, and every row has at least
  one name. A name is the agent's heading in Step 3 without its number, such as `Correctness`,
  whatever its call was named, and an agent run in shares is one name. An agent you added is `Added:
  <its topic in two or three words>`. A row no agent reported, such as one from Step 1a's script or
  your own check, is credited to `This session`. `Design Causes` has found something when it named a
  cause, so list the causes' letters beside its rows, which are any instance it showed and an
  approach finding one of its causes led to.
- Open design questions (`?`) get the (a)/(b) tradeoff format instead of prose. A `?` row for a
  claim Step 3.5 could not run is prose: what you checked and what you are asking.
- A finding located outside the PR's diff carries `(outside the diff)` after its location in the
  table and its detail heading, and one label in its detail: **coupled change missing** (the PR
  should have made it) or **pre-existing gap made relevant** (it was already true; this change is
  what makes it matter). A pre-existing gap also says whether the author can fix it in this PR. It
  meets the same severity bar as any other finding: one that would not be reported inside the diff
  is not reported outside it.
- Omit "What's Working Well" and "All Clear" sections — consolidate into "Looks Good".
- If there are no recommended changes, say so in one sentence under the verdict and skip the
  Findings section.
- If any agent errored or never ran, the sentence under the verdict names it, so the reader knows
  the verdict did not rest on it.

**Verdict mapping:**

- **Approve** — only `consider` items remain, or none; every agent Step 3 should have launched
  finished with a report (when one errored or never ran, the verdict is Comment at most)
- **Request Changes** — one or more `must` items that count toward the verdict
- **Comment** — no `must` counts toward the verdict, but a `should` or a `?` row remains. A
  Should is wrong unless a documented exception applies, so the author is asked to meet it or
  name the exception

Provenance outranks severity. A `must` finding labelled `[pre-existing]` keeps its severity in the
table, and its detail says it was already true at the Base ref, but it does not count toward the
verdict. The exception is a pre-existing defect this change makes newly reachable or newly
visible, such as one labelled pre-existing gap made relevant or a reference the change newly
breaks: it counts, and its detail says how the change surfaces it. A finding labelled coupled
change missing counts, because it is this change's own incompleteness. A `[provenance unknown]`
`must` counts, because nothing shows it predates the change. A `must` that does not count gives
the verdict a `should` would.

When the user chooses Approve while findings are labelled `must`, the posted review calls
none of them required.

Outside PR scope, end the report with the questions Step 5 asks on the user's own PR, in the same
order: a conditional verdict's assumption first, then the rethink choice when the verdict is handled
as `rethink`, worded for the branch or commits as (a) rework them along the winning option, (b) keep
the approach and fix the findings, or (c) drop them, and otherwise which findings to fix,
recommending each design cause's call as What each design call does says. A skill that runs this
review and acts on its report itself, as `review-converge` does, is asked none of these.

## Step 5: Post review (PR scope only)

After presenting findings, if this is a PR and its author is the account `gh api user -q .login`
returns, ask the user to indicate which changes to make locally or discuss further first and then
stop and wait for a reply (skip the rest of this skill's instructions). The question recommends
each design cause's call as What each design call does says. Each time the review resumes on the
user's reply, such as a request to reassess or an approval to fix, read the PR's `state`,
`mergedAt`, `mergedBy`, `closedAt` and `headRefOid` again before anything else, and say first if it
has merged, closed or moved since the last read, as Step 1 says for a PR that is not open. When the
Approach verdict is conditional on an assumption, ask its `?` question first, because the answer can
change everything after it. When reviewing the user's own PR, a gap in how the organization works is
asked as a plain question about how the process works. The question may ask where it is written
down, but a missing record is not by itself a finding or a prerequisite: whether the process holds
decides the finding and the verdict,
and the user's answer about the process can settle it. When the Approach verdict is handled as
`rethink`, as What each Approach verdict does says, ask the **rethink choice** instead of which
changes to make: one numbered question whose options are (a) rework the PR along the winning option,
(b) keep the approach and fix the findings, or (c) close the PR, with (a) named as recommended.
Leave out (a) when the winning option is no change, since it then means the same as (c), and
recommend (c). Offering a list of fixes first would invite polishing code the review says should be
reworked. An answer of (b) means the review goes on as if the verdict were `sound with gaps`: the
findings are offered for fixing, and on a bot's PR posted as usual afterwards. The approach finding
is dropped, because the user chose to keep the approach. After (a) or (c), post nothing and stop,
because reworking or closing the PR is new work that waits for its own approval. Fixes the user
approves are pushed only after the local verification in "Working Through to a Draft PR" in the
global `CLAUDE.md`, `wrap-up-codebase` included. They go to the PR's branch only while the PR is
open: read its `state` again just before the push, and when it has merged or closed since, push
nothing and say so. They are pushed with `git push origin HEAD:<PR head branch>`, because a review
opened in a worktree of its own, as `use-orca` opens one, has a branch of its own name, and pushing
that branch never reaches the PR. Before that push, read each overlapping PR's head again with `git
ls-remote origin refs/pull/<n>/head`. Run Agent 16 again on each PR whose head differs from the one
its report names, and put what it finds to the user before pushing. A merge check describes only the
heads it merged, and an overlapping PR can move while the fixes are made.

Otherwise, if a bot opened the PR (`author.is_bot`, such as Dependabot or Renovate), nobody will
act on posted findings: a bot cannot read a review or push a fix. A bot's PR never gets Request
Changes or inline comments, and `post_review.py` refuses both. Its body has the parts and order
below, with no credit and the list labelled `**What the findings address:**` since there are no
comments. Each group bullet in that list is followed by its findings' evidence as indented
sub-bullets, one per finding with a bold lead naming the problem, so the body holds one list and
no finding appears in it twice.

- **When the user can push to the repo** (`viewerPermission` is `ADMIN`, `MAINTAIN` or `WRITE`) and
  there are findings, ask which to fix on the PR's branch, recommending each design cause's call as
  What each design call does says, or the rethink choice when the Approach verdict is handled
  as `rethink`. The answer naming the fixes also approves committing them and pushing them to the
  PR's branch while the PR is open, with `git push origin HEAD:<PR head branch>`, merging trunk in
  first when the branch conflicts, never rebasing. An answer that chooses a redesign instead ends
  the review there, as What each design call does says. A fix that adopts a release the review has
  not checked, such as a newer version than the PR's, checks that release from the registry before
  anything installs it: its hash, resolved host, publisher, install scripts, new dependencies,
  `engines`, provenance and publish age, read from the registry without installing it. Nothing
  installs that release until those checks pass. Recheck the fix commits at the new head, even when
  the fixes edit source files. Before the push, `review_dependency_bump.py` and `gh pr checks` still
  read the PR's old head, so do every check the script makes on the fix commits by hand, for each
  lockfile entry they change: its hash and resolved host against the registry, its publisher,
  install scripts, new dependencies, `engines`, provenance and publish age, `npm ls` for every
  parent's range, `npm ci --dry-run --ignore-scripts` with CI's npm, and the audit at the merge base
  and at the new head. Then make Step 1a's step 3 judgements on them, including the changelog for a
  runtime dependency. Run the project's checks and tests, then `prove-it-works` on the fix commits'
  claim, so the changed system runs and not only its tests. Step 1a keeps a release off this machine
  while it is being judged; once the user approves fixing the PR and every release the fix adopts
  has passed those registry checks, its head is the user's own change and runs here like one. Run
  `wrap-up-codebase` on the fix commits, applying its fixes and putting its asks to the user, before
  anything is pushed. Check the overlapping PRs' heads first, as the paragraph on the user's own PR
  says. Do not rerun the other review agents: the commits answer this review's findings, and a
  change gets one review round. Once pushed, run `review_dependency_bump.py` on the PR again and
  read `gh pr checks`, so the review of the new head rests on the script's report, not only the
  checks by hand. The pushed head becomes the saved state, along with its base and fresh runs of
  `base_moved.py` and `overlapping_prs.py`, so the check before posting compares against the PR as
  pushed and finds no head move from the fix commits or a trunk merge made for them. Then, unless
  the rethink choice or
  a chosen redesign ended the review, draft the review of the new head and ask the posting question
  below. Its "yes" means Approve, or Comment when the user leaves unfixed a `must` that counts
  toward the verdict, and that Comment names the `must` in its body.
- **When the user cannot push,** ask the posting question below. Its "yes" means Comment, with
  the findings in the body, or under `rethink` with only the approach part.

When the author is NOT the user, a bot included, ask:

> "Post this as a GitHub review? (yes / approve / request-changes / comment / skip)"

**Authorization gate:** Only proceed if the user explicitly answers this question with yes, approve,
request-changes, comment, or skip. Do NOT infer authorization from numbered responses to
individual findings (e.g., "(1) do it" answers finding #1, not this question). Wait for a
separate, unambiguous reply to the posting question before posting anything to GitHub.

When the user asks to fix the findings instead of posting, make the fixes through the usual commit
flow, recheck and push them as the paragraph on the user's own PR says, adding the "When the user
can push to the repo" bullet's checks for a dependency update, and return here. Any other new commit
on the head is checked as "Check what changed since the saved state" below says. Draft the review of
the new head before asking the posting question. For a dependency update that is usually an Approve
whose sentence before its list names each fix commit and what it resolves.

On any answer other than "skip":

- **Check what changed since the saved state.** Read the state, head and reviews again, and run the
  fetch helper from Step 1 again:

  ```bash
  gh pr view <pr-number> -R <owner>/<repo> --json state,mergedAt,mergedBy,closedAt,headRefOid,reviews
  ```

  A review can wait hours for its posting answer while the PR moves on. Run `overlapping_prs.py` and
  `base_moved.py` from Step 1 again too, whatever the head did, passing `--land-on` to
  `base_moved.py` for a stacked PR as Step 1 does. When `base_moved.py` lists a commit the saved
  Base moved line did not, or newly reports a conflict, run Agent 15 on the new output and fold its
  findings in before posting. When `overlapping_prs.py` names a PR, or prints any line under a PR,
  that the saved Overlapping open PRs line did not, run Agent 16 on that PR and fold its findings in
  too. Re-check each "covered by #N" finding against its new list, and take "covered by" off any
  whose PR is no longer open. Check each PR the list newly names as Step 4 does. When it exits 2,
  the overlaps were not re-checked, and the report to the user says so.
  - **A read fails:** post nothing, and say which one failed, quoting the error. What changed is
    unknown, not empty.
  - **The PR merged or closed:** post nothing. Tell the user when it merged and who merged it, or
    when it closed. For a merged PR, ask whether the findings should go to a new branch from its
    base instead.
  - **The head moved:** post nothing yet. A review of an older head can be wrong about the code
    now on the PR, and nothing would show it. Compare the PR's own changes at the two heads, and
    show the user the output, which names the new commits:

    ```bash
    uv run <skill-base-dir>/scripts/compare_heads.py <pr-number> --repo <owner>/<repo> --old-base <saved baseRefOid> --old-head <saved headRefOid>
    ```

    On exit 1 or 0, move the review checkout first, with `git fetch origin <new head>`, then `git -C
    <path> checkout --force --detach <new head>`, and build it again. Make the new head the Reviewed
    head, and find the merge base again.

    - **Exit 2 (the script could not tell):** discard this review and run it again from Step 1 on
      the new head, with every standing agent that applies (Agents 3, 8, 10 and 11 apply unless
      every file in the full PR diff is Markdown, Agent 14 applies when the full PR
      diff touches an agent instruction file, Agent 15 when Step 3 says it runs, Agent 16
      when `overlapping_prs.py` exits 1, Agent 17 when the full PR diff removes a test or an
      assertion, Agents 18 and 21 when it adds or changes prose, Agent 19 when it removes prose,
      Agent 20 for every PR, and Agent 22) and any added ones over the whole PR diff, as Step 3
      always does.
    - **Exit 1 (the PR's own changes differ):** run Steps 2 to 4 again on the new head with every
      standing agent that applies (Agents 3, 8, 10 and 11 apply unless every file in the full PR
      diff is Markdown, Agent 14 applies when the full PR diff touches an agent instruction file,
      Agent 15 when Step 3 says it runs, Agent 16 when `overlapping_prs.py` exits 1, Agent 17 when
      the full PR diff removes a test or an assertion, Agents 18 and 21 when it adds or changes
      prose, Agent 19 when it removes prose, Agent 20 for every PR, and Agent 22) and any added
      ones. Give them the lines the script printed as the change to review, and the full PR diff for
      context. As Step 3 says, they get nothing from the drafted findings; in Step 3.5, drop any new
      finding that repeats a drafted one. Then do everything the next item lists as well.
    - **Exit 0 (the PR's own changes are identical):** keep the drafted findings, and at the new
      head:
      - re-check every finding whose evidence cites a file the script shows as changed, in the PR's
        diff or outside it. Read each such file in the moved review checkout, and run again there
        each claim about how the code behaves, as the "Back up what you claim" line in Step 3 says.
        Keep, correct or strike each finding, and say which;
      - unless the script lists no files outside the PR's diff, launch one agent shaped like an
        added agent in Step 3, with this question: "Do the changes between the two heads, in the
        files outside the PR's diff that the script lists, break or contradict anything this PR's
        code relies on?" Its file list is those files and the PR's changed files. Drop any finding
        it reports that repeats a drafted one;
      - re-pin every comment to the new head, and check that each line still holds the code its
        comment is about.

    Either way, tell the user which findings were re-checked against the new head, and the new
    head and base become the saved state.
  - **Only new reviews, comments or replies:** the code is unchanged, so the findings stand.
    Reconcile the new ones as Step 4 does, add them to Prior reviews, rewrite the review body to
    account for them, and show the user the new draft before posting. This read becomes the saved
    state.
  - **Nothing changed:** say so in one line and continue.

  A review handles at most two head moves after its first run, whichever exit each one takes. A
  restart from Step 1 on exit 2 continues the same count. Fix commits the user asked for are not
  head moves for this count.
  When the head moves a third time, post nothing,
  and tell the user the PR keeps moving, naming the new commits, so they decide when to review it.
  Run the same check again immediately before posting, since approving the drafts can take
  another turn.
- Map to GitHub event: yes → use verdict from Step 4, except on a bot's PR, where it means what
  the bot paragraph above says, and under `rethink`, where the event follows the approach finding
  alone, as What each Approach verdict does says; approve → APPROVE; request-changes →
  REQUEST_CHANGES; comment → COMMENT
- Write the review body for what it is for. The inline comments hold every discussion of something
  in the diff, including agreement or disagreement with an earlier reviewer about a line. The body
  holds the parts below, in this order, each in its own short paragraph or list, and leaves out
  each one that has nothing to say (see the audience and tone guidance below):
  - **The stance:** what the review means for the author overall, said the way a teammate would say
    it out loud, in words that fit this review, never the event's name:
    - **Approve:** it can merge as it is, and every comment is theirs to take or leave.
    - **Comment:** you are holding off approving because you have questions, asked with curiosity
      rather than as instructions.
    - **Request Changes:** what has to change before it merges.
    - **Handled as `rethink`:** that the approach needs reworking, which the approach paragraph
      then explains, and nothing else from the findings.
    - **Credit:** when a choice earns it, a clause credits a specific choice the author made, drawn
      from Looks Good, by its effect on a person (a reader, a user, the next developer) rather than
      by a quality word such as "honest", "clean" or "solid". When the Approach verdict is `sound`
      and Decided by names an option the author's beat, the credit names that alternative and the
      property the author's choice meets that it does not. A bot made no choice to credit, so its
      PR gets none.

    Under Comment or Request Changes, the stance says what approval waits on. Under `better option
    exists`, the approach question is never part of it.
  - **The approach:** when the Approach verdict is `better option exists`, conditional, or handled
    as `rethink`, one short paragraph right after the stance. It opens with a question about the
    assumption or the alternative that would change the design, such as "Could each session have its
    own lock file?", then says what the author would gain from it: code they could delete, work they
    could skip, or findings that would stop applying, each named in a few words. A design cause the
    alternative would also remove is named there in a few words, and its findings' comments then
    stay as they would be without it. Name the
    alternative and its effect plainly. The paragraph neither presses ("I'd be glad to see it") nor
    withdraws ("it's for later", "not needed for this PR"): the author weighs it. When the verdict
    is conditional, the question is the assumption's, and the paragraph says what each answer means
    for the design, including the redesign the other answer would open up and the findings it would
    make unnecessary. When the verdict is handled as `rethink`, the paragraph says what the rework
    is and why, and takes any finding that supports it, such as a false premise, as one of its
    reasons. What the author gains is the rework itself, so it names no other finding. The What this
    change does section never goes in the body: the author wrote the PR and needs no account of it.
  - **What the comments address:** whenever the review posts a finding, which never happens under
    `rethink`, one bold `**What the comments address:**` line, then one bullet per group of findings
    that share what a person would notice going wrong in the running system or the repo, grouped,
    worded and ordered by the rules for the report's What you'd notice section, even when the report
    leaves that section out, except that the body has no cap on bullets. A bullet holds a single
    finding only when no other finding shares its impact. The list tells the author why the comments
    are worth reading, so a bullet carries no evidence or severity label, which stay in the
    comments, and no instruction except the two cases below. Each bullet ends with the locations of
    the findings it covers in parentheses, as the repo path and line, with the lines in one file
    joined by commas and no spaces, such as (`src/tui.py:140,212`, `src/lock.py:18`). Every posted
    finding appears in exactly one bullet of this list, and a question is grouped by what answering
    it settles. A finding outside the diff can have no inline comment, so it joins a group only when
    the group's words say what is wrong at its line, and otherwise gets a bullet of its own whose
    words do. Either way its bullet adds one clause saying what to do and where it was seen, since
    no comment will say it. A finding with no line to cite, such as a file that does not exist yet,
    ends its bullet with a short instruction in place of a location, such as (add it to
    `update.bash`). The locations, or that instruction, always come last in parentheses, never
    inside the bullet's sentence, on a bullet of its own as on any other. A finding outside the diff
    is posted only when it meets the severity bar in Step 4, fits the PR and is worth the author's
    time, and whether the gap was already there is not the author's concern.
  - **Why it's safe to merge:** when the review approves a dependency update, one bold `**Why it's
    safe to merge:**` line, then the fix-commit sentence below when there is one, then one bullet
    per check that ran, with its result at the head the review is pinned to. These are Step 1a's
    checks, such as the releases adopted, the advisories fixed and introduced, breaking changes that
    reach this code and CI, plus any other check that ran, such as the project's build and tests,
    what is compiled and what is only in the lockfile, or a live run, and every check the repo's own
    instructions require before such an update merges. A check run before a fix commit is run again
    on the new head first. One sentence names each fix commit pushed to the PR and what it resolves.
    A reader deciding whether to trust the approval needs these, and a dry run of `post_review.py`
    notes an approval of a dependency update with no list under that label.
  - **Prior reviews:** for an earlier review's point that sits on no line of the diff, a clause or
    a sentence with a subject, never a fragment that starts with a verb, naming each earlier
    reviewer by the `refer_as` value the fetch helper printed for it, saying which of its points
    you agree with, dispute or answered, each named in a few words. Never restate their points,
    and leave out the ones you did not check. When a `refer_as` value reads `UNKNOWN`, ask the
    user what to call that reviewer before drafting.

  Evidence for a finding in the diff goes in its inline comment, never in the body, except on a
  bot's PR.
  When the verdict is handled as `rethink`, the body holds only the stance (with no credit on a
  bot's PR), the approach part and Prior reviews, and no other finding is posted or hinted at, such
  as "a few smaller fixes to follow". Which findings
  were re-checked after a head move goes in the report to the user, not the body.

  The body and the comments name no property or assumption number (`P1`, `A1`) and no option tag
  (🏆, "(chosen)", "(this PR)"). The author never sees Step 4's tables, so say the property,
  assumption or option in words.

- **When the Approach verdict is handled as `rethink`, post the body alone, with no inline
  comments.** A conditional verdict is not handled this way, as What each Approach verdict does
  says. A line comment tells the author "fix these and we're done", which contradicts
  asking them to rework the approach, and it spends their time on code that is going away.
  Line-level notes belong to the next version. The user still sees every finding in the Step 4
  report.
- Otherwise, collect every finding whose line is in the PR's diff as an inline comment, except on a
  bot's PR, where it goes in the body. A finding with a design cause says what its call asks, as
  What each design call does says. GitHub accepts inline comments only on lines the diff shows. The
  reviewer files no ticket for a gap the author can fix, except the winning option of a `better
  option exists` verdict and a redesign left as a follow-up, as the ticket offer below says.
- Pin the review to the saved head: the one from Step 1, or the head a fix push or a head move has
  since made the saved state. The comments then stay on the code you reviewed, and the check above
  makes sure it is still the PR's head.
- Write the review to a JSON file in a new `mktemp -d` directory with the **Write tool**. Never
  build it with a shell heredoc, `echo`, or command-line arguments: the shell rewrites backticks,
  `$(...)` and quotes, and a mangled review cannot be un-posted. `line` is the line number in the
  PR's version of the file; `side` is `RIGHT` for those and `LEFT` only for a line the PR deletes.

```json
{
  "event": "APPROVE",
  "body": "<review body>",
  "commit_id": "<saved head SHA>",
  "comments": [
    { "path": "<file>", "line": 42, "side": "RIGHT", "body": "<comment>" }
  ]
}
```

- Dry-run it and read the output. It prints the exact payload that would be sent. Check that every
  body reads as intended and every `path`/`line` points where you meant; fix the file and dry-run
  again until it does. The dry run also notes each place the review's shape departs from the parts
  above, naming what to fix. Fix the shape, or keep it knowingly:

```bash
uv run <skill-base-dir>/scripts/post_review.py <pr-number> <review.json> --repo <owner>/<repo>
```

- Only once each dry-run note is fixed or knowingly kept, show the user the drafts to approve, taken
  from its payload: each body exactly as it will be posted, line breaks included (one blockquote per
  comment works), so approving the words also approves the shape. Their approval is the last change
  to the wording. A fix after it is a new draft that needs approving again.
- Post it by running the same command with `--post` added. Without `--post` the script posts
  nothing. `--repo` is required, so the review cannot land on a same-numbered PR in whatever repo
  the shell is in.
- **After posting, offer tickets for gaps the author cannot fix in this PR, for a better option the
  author may not take up, and for a redesign the review leaves as a follow-up:** a gap is one that
  needs another repository, another team's code, or a decision the author cannot make. Left to the
  author, such a gap has no owner, and the review comment is buried once the PR merges. Anything
  under Deferred counts as such a gap. The winning option of a `better option exists` verdict is
  offered too, so the option stays open if the author does not take it up in this PR. A follow-up
  ticket the question on which findings to fix already offered is not offered again. Name each
  finding the offer covers, so the user can decline one at a time. Search the tracker first: when an
  open ticket already owns the area, offer a comment on it instead of a new ticket. Draft with
  `write-ticket-description`, and post nothing until the user approves the wording.

**Audience:** The review body is read by GitHub users who only know what's in the PR diff —
they have no context from this review session. Write for that audience.

**Tone for the review body and inline comments:** Write like a teammate who is glad to be working
on this with the author and wants the PR to land well: patient, curious and specific. You are a
peer, not a mentor grading their work. Someone reading their first review from the user should come
away expecting to be worked with. Avoid em dashes; they're one of the more obvious signs a comment
was generated rather than typed by a person.

**Write like the user talks.** Where the user has given their own wording for part of a review, use
it as written rather than improvising a variant. Elsewhere, aim for the way they phrase things in
conversation: plain, direct, and in full sentences. Speak to the author as "you", and leave out
their name and handle. The body and the comments are obviously replies to the PR's author, so a name
reads as formal. Use a handle only when a notification or telling people apart is wanted, such as
for another reviewer. No part of the body or a comment has a fixed opener or a stock clause,
except the bold labels Step 5 names (`**What the comments address:**`, `**What the findings
address:**` and `**Why it's safe to merge:**`), which help a skimming reader find a part and are
not sentences. A
phrase that appears in every review reads as a template, so each part is said in words that fit this
review.

**Credit what's good.** Naming a choice the author got right is part of the review, not padding: it
tells them what to keep doing, and it shows the findings come from someone who read the work
closely. Credit the choice as something they did, addressed to them, and say what it makes possible,
rather than grading the result ("The shape is right.", "This was the right call."). Credit the work,
never the person's traits. The credit in the body is a clause or a sentence at most. An inline
comment that only credits a line is fine at most once per review, when that line is itself the thing
worth crediting.

Before posting a batch, also look for the one or two findings where the author got part of it
right, such as a guard that is the right idea but untested, or a fix aimed at the right place but
missing a case, and open those with a short clause saying so ("The guard is the right idea; this
case just passes without it."). The point still comes first in the sentence, and the rest of the
batch stays as it is. When nothing specific earns credit, leave it out rather than invent it.

**Warm, not familiar.** No stacked exclamation marks, no "I love this", and no emoji; the user adds
one when an occasion calls for it. Thank the author for effort only when the effort is visibly
large.

Structure: make the point of the comment stand out. Its first paragraph is the one thing you want
the author to take away: the question you're asking, or what you found. Then a blank line, then
the reasoning and evidence. Someone skimming the review should get each comment's point from its
first line alone. The point may take a second sentence, such as the clause that makes a question
answerable, and a comment of one or two sentences needs no break. The review body works the same
way, in the order Step 5 lists its parts.

**Keep each part short.** The body holds only the parts Step 5 lists, and the dry run notes a body
or comment whose shape departs from them. An inline comment is its point in one or two sentences,
then the why, naming the file or function that shows it. Leave out
what the author can see in the diff beside the comment. A body or comment is short enough when the
author knows what to change and why after reading it once; cut words until it stops meeting that,
then put the last one back.

Asking something you already have a strong idea about is fine, as long as the question genuinely
invites them into the reasoning: their intent, an edge case, a judgment call. What's not fine is
replaying a fact you've already fully nailed down as if it were still open. If you've proven
something and there's nothing left to discover, skip the question. Say what you found and ask
for the fix.

How direct to be depends on what's at stake:

- Going to break something, and you're sure? Ask for the fix directly, then say what you found.
  "Can you add a check for the empty queue here? / This throws in production when the queue's
  empty. I traced it to line 40."
- Have an opinion but nothing's actually wrong? Ask if they want the change, then say why, and
  make clear it's optional. "Want to pull this into a shared helper? / It's the same fixture as
  `test_x.py:40`, not a big deal either way."
- Real choice, no clear right answer? Ask which way they'd rather go, then lay out what's
  different. "Did you consider clearing the audit stamp on revert instead of keeping it? /
  Keeping it preserves who reverted; clearing it treats the row as fresh."
- Don't know why something was done a certain way? Ask if it was on purpose, then say what looked
  off. "Was skipping the null check here intentional? / The sibling function has one and this
  doesn't."
- Small, and you don't feel strongly? Skip the question, just mention what you saw.

**Vary the phrasing across a batch.** The phrasings above ("Can you...", "Want to...", "Did you
consider...", "Was... intentional?") illustrate the register for each situation, not a set of
stock openers to cycle through. A real person doesn't open four comments in the same review with
the same three words; reaching for the same opener each time is one of the more obvious tells that
a comment was generated rather than typed. Before posting a batch, scan the first few words of
every comment: if two or more start the same way (especially "Want to..."), rewrite until each one
reads distinctly. A few alternatives per category, just to show the range:

- Sure it breaks, direct fix: "Can you add...", "Mind adding...", "This needs a...", or skip the
  question and phrase the fix as a plain instruction ("Add a check for the empty queue here.").
- Opinion, optional: "Want to...", "Any interest in...", "Worth pulling this into...?", "Thoughts
  on...?", or lead with the observation and land the question after ("This repeats the fixture
  from `test_x.py:40`, worth sharing it?").
- Real design choice: "Did you consider...", "Which way did you lean on...", "Curious why you went
  with X over Y here", "Is X or Y closer to what you want?"
- Unclear intent: "Was this intentional?", "Did you mean to...", "Is this deliberate, or...?",
  "This looked like it might be a slip, was it?"

These are a handful of examples to illustrate the range, not the full menu. Don't ration yourself
to a small rotating set of phrases either, since that just trades one tell for another (a
reviewer who always says "Can you", "Want to", "Did you consider", or "Was this intentional" in
some rotation still reads as generated). Use your own words each time, the way you'd actually say
it out loud to the person sitting next to you. The goal is a batch that reads like one attentive
person moved down the file making distinct, differently-voiced observations, not like a template
applied four times or a fixed phrasebook applied on rotation.

Use a quick example when it makes the impact click. When
a code snippet or a suggested fix would make the ask concrete, include it directly in the
comment: quote the line in question, or show the small change you have in mind, rather than
describing it in prose alone.
