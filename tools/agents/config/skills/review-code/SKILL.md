---
name: review-code
description: Standalone code review for any scope — PR number, branch, commits, file paths, or current changes. Runs specialised reviewers in parallel, each asking one question of the change and chosen by what the change touches, and presents what the change does, its approach scored against the other options, the design choices behind the findings, and actionable findings with a verdict. A dependency update (Dependabot, Renovate, any lockfile change) gets a check of each release it adopts instead. For PR scope, optionally posts the review to GitHub with inline comments.
argument-hint: '[pr number, branch name, commits, file paths, or nothing for current branch]'
allowed-tools: Bash Read Grep Glob Agent Write
effort: high
model: opus
---

## Files to read when they are needed

This list is the one place that says when to read each of these files. The steps below only point to
it.

- **Dependency updates,** `~/.agents/skills/review-code/dependency-updates.md`: when a lockfile or
  package manifest changed, before Step 1a and again before the report. Also before any fix that
  changes a dependency, and, on a PR someone else opened, before approving any other dependency
  update, such as a workflow's action.
- **Posting,** `~/.agents/skills/review-code/posting.md`: when a bot opened the PR, before the
  report. When another person opened it, only once the user has replied to the report, before
  drafting, rewording or posting any part of a review and before fixing anything on the PR. After a
  skip there is nothing to post, so leave it unread.

These hold for both:

- Read each one in full with the Read tool, unless its full text is already in your context.
- When another skill runs this one without Step 1, as `review-converge` does, read neither here.
  That skill takes no change to a dependency. A review handed over partway is not such a run.
- After a compaction, read this file and `~/.agents/skills/review-code/shared-rules.md` again in
  full, then each file the list calls for, before going on.
- When one can't be read in full, say which file to restore, what was not done without it, and which
  question you are holding back. Say it under the verdict, or in the reply when the report is
  already out. Until it can be read, never approve, post or push. On a PR someone else opened, also
  ask neither the posting question nor which findings to fix.

## When this session built the change

An author passes on whatever the author failed to notice, and argues for what the author chose. So
when this session wrote any of the change, these hold on every path through this skill, and in every
skill that runs it. A session that built none of it skips this section.

**Check the room first, before Step 1.** This prints the tokens the session holds now:

```bash
jq -rn 'reduce (inputs | select(.type == "assistant" and (.isSidechain | not)) | .message.usage | select(.input_tokens)) as $u (0; $u.input_tokens + $u.cache_read_input_tokens + $u.cache_creation_input_tokens)' "$(ls -t ~/.claude/projects/*/"$CLAUDE_CODE_SESSION_ID".jsonl | head -1)"
```

With less than 400,000 tokens of the context window left, which is more than 600,000 held in a
window of 1,000,000, hand the review off as step 9 of "Work in Small Steps" in the global
`CLAUDE.md` says. Do the same when the command prints no number. When fewer than 150,000 tokens are
left after the reviewers have started, hand the fresh session what is under review and the paths of
the change file, the designs file and the reports folder, `findings.txt` included, and nothing else.
It settles the reports from Step 3.5 on without running the reviewers again, and settles for itself
each finding this session dropped or weakened.

**A fresh subagent on Opus writes the intent block,** in place of this session, once Step 1 is
done.

- Its prompt says to read `~/.agents/skills/review-code/shared-rules.md` for its rules on commands
  and on text an outsider wrote, then to do only Step 2 of this file. It then gives these and
  nothing else: the scope and changed files, the Diff command, Base ref and Reviewed head lines, the
  PR line, the tickets the change names, the path of an approved design that is on no ticket, the
  newest dry run CI posted, what `base_moved.py` and `overlapping_prs.py` printed, and a new folder
  from `mktemp -d`. Never give it the earlier reviews Step 1 fetched, or say what you built or why.
- It marks `[author's claim]` on each line that rests only on the PR's description or the commit
  messages, because this session wrote those.
- It saves the block as `intent.md` and the designs as `designs.md` in that folder, each ending with
  `END OF REPORT`. Wait for both in the same turn, with Step 3's command. When it fails, or takes
  longer than 10 minutes, start it again once. After a second failure, hand the review off, and
  never write the block yourself.
- Use the block as written. Correct a line only from a source that shows it wrong, and name each
  correction under **What this change does** in the report.

**When Step 1a applies, a fresh subagent on Opus judges the dependency update.** It does steps 1 to
3 of `~/.agents/skills/review-code/dependency-updates.md` in this session's place. Make the reports
folder now, which Step 3 then uses. Give the subagent that file's path, the shared rules' path, the
Diff command, Base ref, Reviewed head, the PR if there is one, and `<reports
folder>/dependency-updates.md` to save its report at. Start it beside the intent subagent and go on
without waiting. From there it is one of Step 3's agents, named `Dependency Update` in the report,
with the same wait, failure table, merging and effect on the verdict, even when Step 1a replaces
Steps 2 to 3.6.

**The user settles every serious finding you would weaken.** A finding is serious when its agent
graded it `blocking`, `depends` or `moderate`, or gave it no severity. A design cause and an
Approach verdict of `rethink` or `better option exists` are serious too. You weaken one when it
would end up counting for less than its agent said, however that happens, such as dropping it,
giving it a lower severity, merging it into a row that counts for less, calling it pre-existing, or
changing the verdict. A finding Step 3.7's second grade contested is not one you weakened, so it
goes by What each finding does in Step 4 whoever built the change.

- Report it as its agent did, in its row, in the Design section or in the Approach verdict, and
  count it that way toward the review's verdict until the user agrees.
- List it under **Your call** in Step 4 too, with what you would do instead and the run or source
  that shows why, or that you have none.
- Ask about all of them in one of the report's closing questions, which names each.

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
says when Base Moves runs on this output.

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
association with the repository, which Overlapping PR Merge needs before running any of its code.
Exit 0 means none, 1 means some, and 2 means it could not tell, which is never read as none. Step 3
says when Overlapping PR Merge runs on this output.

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

**Read `~/.agents/skills/review-code/shared-rules.md` before building or running anything.** Every
agent follows it, and so do you, wherever these steps name one of its rules.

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
the only files changed and the PR only changes the versions of dependencies already present, Step 1a
replaces Steps 2 to 3.6 and you continue at Step 3.7. If the PR adds a direct dependency (a name new
to a manifest's dependency lists), also run Step 2, because whether a dependency earns its place
depends on what the change is for. If other files changed too, review those through Steps 2 to 3.6
as usual. Either way, bring Step 1a's findings into Step 4 alongside anything else found.

## Step 1a: Dependency updates

Read `~/.agents/skills/review-code/dependency-updates.md`, as the list at the top says, and follow
it. When this session built the change, leave steps 1 to 3 to the subagent, and read the file too,
because you write the verdict.

## Step 2: Synthesize intent

Build the intent block that Step 3 writes into the change file.

When this session built any of the change, a fresh subagent does this step, as "When this session
built the change" says.

Gather from these sources in priority order:

1. **PR title and body** — from Step 1 fetch (if PR scope)
2. **Linked tickets, body and every comment** — any ticket the PR body, branch name or commit
   messages reference, on whatever tracker holds it (GitHub, Jira, Linear). Read the body and all
   of its comments, not the body alone: the approach, the design and any later change are usually
   recorded in comments, and a default read omits them. GitHub:
   `gh issue view <n> -R <owner>/<repo> --json title,body,comments`. Jira: invoke `use-jira` and
   request the `comment` field.

   **Save the approved designs for Correctness.** Copy into one file, in a new `mktemp -d`
   directory and word for word, each approach and design on the ticket that this change builds,
   oldest first, each headed with its date and the part of it this change builds. A branch or a
   stack can build several. A design for other work stays out. A later design is a change to
   whatever it replaces in an earlier one, so keep both and say which wins. Then add each passage
   that records a change to one of them, meaning that it states something other than what the design
   says: a ticket comment, the PR's description, a commit message, or a decision record the diff
   adds or amends.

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
  given for a cost that does not bind, each reason given for leaving a path above the least it could
  cost, and each count or measurement given for complexity added for speed, verbatim from the design comment, the ticket, the PR's description, the commit messages or
  a code comment, with where it is recorded; "none recorded in <where you looked>" when there is
  none]
Dry-run output: [each planned action and the summary line, verbatim, then the path of a file
  holding the full dry run, attribute lines included, for agents to read; "none posted" when CI
  posted none]
Overlapping open PRs: [each PR from Step 1's list with its number, title, author, author
  association, base and the files or folders it shares with this one, folder lines verbatim; "none" when the check found none; "not checked" and the reason when it
  exited 2; "skipped: the PR is <MERGED or CLOSED>, <when, and who merged it>" when Step 1 skipped
  the check for a PR that is not open; "not applicable: not a PR review" outside PR scope. An agent may run `gh pr diff <n> -R <owner>/<repo>` on any PR listed here]
PR: [`<owner>/<repo>#<n>`, then its author's login, "the user" when it is theirs, and the author's
  association with the repository, from `gh api repos/<owner>/<repo>/pulls/<n> -q
  .author_association`; "not applicable: not a PR review" outside PR scope]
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

### The reviewers

This list is the one place that says which reviewers exist, when each runs and what it grades,
except that Step 5 and `posting.md` say when Base Moves and Overlapping PR Merge run again on their
own. Together these are the standing agents.

**Read the file index in `~/.agents/standards/README.md` before choosing.** A change is **in scope**
for a reviewer when the index entry of any standard it grades whole covers part of the change. The
part of an entry that covers only claims the reviewer leaves out does not count, such as how a
change is divided into PRs for Reliability. A **Runs** line says whether that is enough to start it
and what else is. A **prose-only** change is one whose every reviewable file is Markdown. An
**instruction file** is any file the list under "These stop the loop" in the global `CLAUDE.md`
names, and any other prompt that starts an agent.

A standard is graded whole by one reviewer. Brackets hold the claims of another reviewer's standard
that a reviewer grades in its place, and the reviewer that grades the rest leaves those claims out.

Each reviewer's instructions are its file in `~/.agents/skills/review-code/reviewers/`. Code runs on
Sonnet, an exception to the global rule that a review runs on Opus. Whether it finds as much there
is unmeasured (ooloth/dotfiles#256).

- **Approach** (`approach.md`, Opus)
  - Runs: always
  - Grades: `decision-making.md`, `code-readability.md` ("Abstractions earn their place",
    "Complexity matches the problem"), `deployment.md` ("A large change ships as thin vertical
    slices, each verified end to end before the next builds on it", "A change couples independent
    designs only when separating them would gain nothing")
  - Separate because: it sets its bar from the problem before it sees the change's account of
    itself, which every other agent starts from
- **Correctness** (`correctness.md`, Opus)
  - Runs: always
  - Grades: `correctness.md`, `git.md`, `type-design.md` ("A domain type's equality is the domain's
    equality")
  - Separate because: only it reads the code against each stated outcome, and tries the inputs its
    author may not have had in mind
- **Security and Data** (`security-and-data.md`, Opus)
  - Runs: always
  - Grades: `security.md`, `privacy.md`, `data-integrity.md`
  - Separate because: only it reads the change as someone trying to reach, leak or corrupt data
- **Effects Elsewhere** (`effects-elsewhere.md`, Opus)
  - Runs: always
  - Grades: `correctness.md` ("A rule a change introduces holds everywhere its meaning reaches"),
    `config.md` ("Every combination of switches the system accepts is one every consumer of those
    switches handles"), `documentation.md` ("A change updates every doc that describes what it
    changes")
  - Separate because: only it searches the whole repository, and others that use it, for everything
    that relies on what changed
- **Design Causes** (`design-causes.md`, Opus)
  - Runs: always
  - Grades: `type-design.md` ("A decision made from several conditions is made by one pure function,
    from a snapshot of those conditions to an outcome type that names every case")
  - Separate because: it names the choices behind the problems the others report, from the change
    alone, so it can run beside them
- **Reliability** (`reliability.md`, Opus)
  - Runs: unless the change is prose-only. A prose-only change starts it when it is in scope,
    promises a measured effect, or changes a procedure in an instruction file
  - Grades: `reliability.md`, `observability.md`, `instrumentation.md`, `async-coordination.md`,
    `error-handling.md`, `deployment.md`, `dependencies.md`, `config.md`
  - Separate because: only it asks what bounds each wait and whether each failure path can be
    reached
- **Performance** (`performance.md`, Opus)
  - Runs: when the change is in scope, or changes source code, a script, a query, a CI workflow or a
    procedure in an instruction file
  - Grades: `performance.md`
  - Separate because: only it works out the least a path could cost, which takes setting aside how
    the code does it now
- **Tests** (`tests.md`, Opus)
  - Runs: when the change is in scope, or source code, a script or a query changes
  - Grades: `testing.md`
  - Separate because: only it breaks the code to see whether a test notices
- **Code** (`code.md`, Sonnet)
  - Runs: when the change is in scope, unless it is prose-only and moves or renames no file
  - Grades: `code-structure.md`, `code-readability.md`, `type-design.md`, `api-design.md`,
    `bash.md`, `css.md`, `python.md`, `rust.md`, `terraform.md`, `typescript.md`
  - Separate because: only it judges the code for whoever maintains it next, whatever it does now
- **User Experience** (`user-experience.md`, Opus)
  - Runs: when the change is in scope, or changes a config key a person writes by hand
  - Grades: `user-experience.md`, `cli-design.md`
  - Separate because: only it follows the change as the person using it
- **Docs** (`docs.md`, Opus)
  - Runs: when any prose is added, changed or removed: Markdown, a comment, a docstring, help text
    or a message. Also when an interface, command or setting that a person or another system uses is
    added, changed or removed
  - Grades: `documentation.md`, `developer-experience.md`
  - Separate because: one owner of all the prose is what makes its fixes agree
- **Agent Instructions** (`agent-instructions.md`, Opus)
  - Runs: when an instruction file changes
  - Grades: `agent-harness.md`, `README.md`
  - Separate because: only it follows the changed instructions as the agent that will run them
- **Run the Verification** (`run-the-verification.md`, Opus)
  - Runs: for every PR that reaches this step, whatever its description holds
  - Grades: no standard
  - Separate because: only it runs the change beside its base, and a description's steps and output
    can come from another script, run or version
- **Base Moves** (`base-moves.md`, Opus)
  - Runs: for a PR, when `base_moved.py` exits 1, or exits 2 and the PR's stored `mergeable` is
    `CONFLICTING`
  - Grades: no standard
  - Separate because: only it reads the base branch's commits since the fork, and an edit lost in a
    clean merge leaves nothing for anyone to notice
- **Overlapping PR Merge** (`overlapping-pr-merge.md`, Opus)
  - Runs: for a PR, when `overlapping_prs.py` exits 1
  - Grades: no standard
  - Separate because: only it merges the change with other open PRs, where a conflict resolved the
    natural way can drop an edit and leave every test passing

### Reviewers that run in shares

Two reviewers can run as several copies, launched in the same fan-out, each with its own list:

- **Overlapping PR Merge,** when the list names more than 3 PRs: at most 3 PRs a share, because each
  PR takes a merge and both resolutions of every conflict to check.
- **Docs,** when prose is added or changed in more than 5 files, or more than about 1,500 lines of
  it are removed: at most 5 of those files and about 1,500 removed lines a share, because an agent
  given more misses false claims another one finds. Every file whose prose the change touches is in
  exactly one share. Deleted files, and files that only lose prose, count toward the lines, not the
  limit of 5. A deleted file goes in the same share as the files its content moved to, and the share
  line names it, then `moved to` and those files.

### Adding a reviewer to one review

You may add more in the same fan-out when this particular change raises a question no file in
`reviewers/` asks. Read the question at the top of each before adding one.

The bar is a named question, not a topic. "Add a concurrency agent" is a topic. "Does the new
retry path double-submit when the first attempt times out after the server committed?" is a
question, and it earns an agent when no standing agent already asks it. If you cannot write the
question down, do not add the agent.

Add an agent only for a question no standing agent asks. A concern that a standing agent's question
covers needs nothing more from this review, because that agent already asks it. Never edit an
agent's file during a review: every review reads those files.

Give an added agent a file the session writes beside the change file, in the same shape as
`reviewers/tests.md`: one question to answer, and the standards files it checks, if any. Its launch
names that file in place of `reviewers/<name>.md`. Record the question and why the standing agents
did not cover it, because Step 4 reports it.

Run an added agent on Opus when a miss in its answer would be silent, such as an answer that nothing
outside the diff is affected, or when answering takes reasoning. Run it on Sonnet only when it
checks the diff against standards files it loads and neither Opus test applies. Keep an added
agent's model and its reason, because Step 4 reports both.

### Launching them

**Write what this launch needs, each in a new folder of its own from `mktemp -d`.** Every launch
gets new ones, a later round of `review-converge` and a rerun Step 5 asks for included, so no agent
reads an old diff and an earlier round's reports are never merged again.

- **The reports folder,** empty, or the one already made for the dependency subagent. Each agent
  saves its report there under its own file's name.
- **The change file,** `change.md`: the intent block from Step 2, the list of changed, reviewable
  files under `Changed files:`, and `Reports folder: <path>`. On a rerun Step 5 asks for, the new
  output of `base_moved.py` and `overlapping_prs.py` replaces the block's Base moved and Overlapping
  open PRs lines. When that rerun is for a head whose own changes differ, the lines
  `compare_heads.py` printed go under `Change to review:`.
- **The problem file,** `problem.md`, for Approach's launch: only the intent block's Problem and
  Base ref lines, the changed files, the reports folder and `Repository: <path>`, the clone the
  review checkout was made from, never the review checkout, which holds the change. Approach sets
  its bar from these before it sees the change's account of itself, so neither the file nor the
  launch says where the change file is.

Neither file holds anything from the earlier reviews fetched in Step 1, not even that they exist,
except the CI dry run the intent block carries. Neither names the file Step 2 saved the designs in,
because a reviewer that knows the design excuses what it chose.

**Start each agent with this sentence.** `<name>` is its file's name, and `<change file>` is the
problem file for Approach and the change file for every other agent:

> In `~/.agents/skills/review-code`, read `shared-rules.md` and `reviewers/<name>.md`, then read
> `<change file>`, each in full, and follow the first two. If you can't read one in full, only reply
> `COULD NOT READ: <path>`.

The shared rules already hold what the global `CLAUDE.md` asks every subagent to be told. Each agent
starts only once its call is written, so every extra word delays all the agents after it. Add
nothing but the lines below that apply:

- **A share,** for an agent run in shares, or an Overlapping PR Merge that Step 5 runs on named PRs:
  `Your share: <files or PRs>. Save your report as <name>-<n>.md.`
- **A first part,** for Correctness when Step 2 saved a design: `This is your first part: save
  it as correctness-part-1.md and stop. One more question comes in the next message.`

**Three reviewers can get a second message.** Its instructions are in
`~/.agents/skills/review-code/second-messages/`, and each is sent as soon as what it waits for is
there:

- **Approach,** always, once its first part is saved. Its `<file>` is the change file.
- **Correctness,** when it was asked for a first part, once that is saved. Its `<file>` is the one
  Step 2 saved the designs in.
- **Docs,** when it ran in shares, once every share is saved, not finished or never run. Send it to
  one share that finished. Its `<file>` is `docs-shares.md`, which you write beside the change file:
  the path of each saved share's report, then the files of each share with none. When none finished,
  send nothing and count Docs as not finished.

> Read `~/.agents/skills/review-code/second-messages/<name>.md` and `<file>`, each in full, and
> follow the first. If you can't read one in full, only reply `COULD NOT READ: <path>`.

Send a single message containing all Agent tool calls simultaneously, with Design Causes' call
first, because Step 3.6 needs its list, and then Run the Verification's when it runs: it runs the
change, so it takes the longest. In practice the calls in one message start some time apart. Run one
fan-out for the whole scope. Never split a scope into one review per commit or per file. If calls
are refused at the harness's limit on concurrent subagents, even with "Do not retry", resend one
with the same prompt and model each time an agent finishes. Stop resending when a call is refused
for another reason or with none of your agents running, and treat the calls left as never run.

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
- **A Docs share is saved:** leave it unmerged. The one report its shares are combined into is the
  one to merge.
- **Any other final report is saved:** merge it, as Step 3.5 says.
- **It finished, with its report only in its reply:** save the reply to its path, with
  `END OF REPORT` as the last line, then merge it. Do the same for a finished report saved without
  that line. A `COULD NOT READ` reply is never a report.
- **It failed:** do what this table says for the step it failed at, following the lowest row that
  fits. The message that combines the Docs shares uses only the last column. Before a retry after
  `COULD NOT READ`, check the path it names and correct it. An agent a retry recovers counts as
  finished.

| How it failed                      | First message | Second message | Combining the Docs shares |
| ---------------------------------- | ------------- | -------------- | ------------------------- |
| Replied `COULD NOT READ`           | Start again   | Resend, to it  | Resend, to another share  |
| Errored, or ended without a report | Start again   | Resend, to it  | Resend, to another share  |
| Failed that step a second time     | Not finished  | Not finished   | Merge the shares as saved |
| Reached its time limit             | Not finished  | Not finished   | Merge the shares as saved |

- **Start again** means a new agent with the same prompt and model. **Resend** means the same second
  message, to the same share when no other share finished.
- **The time limit** is 25 minutes after the agent was last started, or 10 minutes after the last
  message you sent it when that is later. Stop an agent that reaches it.
- **Correctness not finished, with its first part saved:** merge the first part, which holds its
  findings and summary. Only the comparison with the design is missing.
- **Docs shares merged as saved:** say under Did not finish that their fixes were not reconciled.
  That note does not cap the verdict: Docs counts as finished when every share did, because every
  finding is in.

The last report is in when every agent has a merged final report, or counts as not finished or never
run. While Approach or Correctness is still owed its second message, start no other command that
takes more than a few seconds. Wherever Step 4 says an agent errored, that includes one counted as
not finished.

## Step 3.5: Merge each report as it lands

Merge a report as soon as its file is saved, while the other agents still run. When you have nothing
to work on, wait for the next one with Step 3's command. Your own runs follow the "Back up what you
claim" rule and the rule on running a PR's code in `shared-rules.md`, as every agent's do.

**Keep a numbered list of findings** in `findings.txt` in the reports folder. Each finding gets its
own line as its report lands: a number, the agent, the edit it asks for, the severity it has now and
who set it (its agent, this session or the user), its second grade or why it has none, whether it
counts, and its outcome, written last as `row <n>`, `merged into <n>` or `dropped: <why>`. A
paragraph that makes several points gets a line for each. A point the agent itself rejected gets no
line, and neither do Design Causes' choices until Step 3.6.

**Check only what the reports leave open.** Don't repeat a run or a read that a report shows, except
where it alone decides the verdict, which Step 3.6's last pass checks. This replaces the global
rule on re-checking what subagents report, because each report shows its evidence. Check these
yourself:

- **A disagreement:** a claim one report makes and another's evidence contradicts, cells of
  Approach's Options table included.
- **A claim with nothing behind it:** one marked `not run`, or one about what the code does when it
  runs with no run shown.
- **A timing a finding rests on:** time it again after the last agent finishes, because others were
  busy when it was measured.
- **A ticket, comment or PR a finding calls missing or out of date:** read its newest version.
- **What a report's `Not checked:` line names,** when it could hold the merge. Start as soon as that
  report lands.
- **What any question turns on:** never ask the author what this review could find out. Look in the
  other reports, then read, research, query or build something small yourself. Once a fact is found,
  the finding takes the severity its agent gave for that answer. A question that stays says what was
  tried.

**When you can't run it, ask instead of asserting.** You can't run it when its inputs come only from
a deployed or shared system, when the data is out of reach, or when the rule on running a PR's code
allows nothing from the PR to be run. Keep the finding, and carry it into Step 4 as one that asks a
question: it says what you checked and asks the author how the code behaves there. Outside PR scope
the author is the user. When its agent graded it `blocking` with nothing that shows it, ask the
agent for the missing fact and the severity each way, in the message "Ask an agent for what its
report lacks" describes below. Without proof it becomes `depends`, or less, as Severity in
`shared-rules.md` says. When this session built the change, list that under **Your call**.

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
  list each one under **Dropped** in Step 4. A claim you could not run is not speculative: it
  asks a question, as the paragraph above says.
- Ask an agent for what its report lacks, in one `SendMessage`: a severity, the fact behind an
  unproved `blocking` finding, or its `Not checked:` line. It saves the answer as `<its report's
  name>-answers.md`, so Step 3's command can wait for it, for at most 5 minutes. With no answer,
  grade the finding yourself by Severity in `shared-rules.md` and say so in its detail, and count an
  agent that never gave its `Not checked:` line as not finished. Grade a finding of your own the
  same way.

**Check that the Docs shares are all accounted for.** When `docs.md` combines shares, compare the
number of findings it gives for each share with that share's own report, and take any finding it
leaves out from the share that made it.

**Check the summary.** Correct any sentence of Correctness's summary that another agent's
verified evidence contradicts.

When this session built any of the change, a serious finding you would drop or weaken is the user's
to settle, as "When this session built the change" says.

Only carry verified findings into Step 4, and the questions for claims you could not run.

## Step 3.6: Match the findings to the design causes

Start this step once the last report is in. First read
`~/.agents/skills/review-code/second-messages/approach.md`, which defines the Approach verdicts, and
`~/.agents/skills/review-code/reviewers/design-causes.md`, which says how to search for open work.

The review answers at three levels, each for the one below it: the approach says whether this is the
right thing to build, the design says how the chosen option is built and which choices let whole
categories of findings exist, and the findings are the instances. When Design Causes did not finish,
name the causes from the findings alone.

- Put each finding under the choice on Design Causes' list that produces it. An instance the agent
  showed that no finding covers becomes a finding credited to Design Causes.
- For each finding left over, name the check or structure that would have stopped it, such as a lint
  rule or a type, before calling it causeless. Findings stopped by the same kind of check share a
  cause the agent missed, such as repo conventions no lint rule holds, and so does one whose removal
  would remove a category of future findings. Show its fix works and search for open work, as Design
  Causes does.
- Set each cause's level against Approach's Options table: approach when only another option removes
  it, and design otherwise. With no Options table, call every cause design, and say the level was
  not judged.
- A design cause whose call would be patch and that covers one or two findings is not a cause. List
  those findings as having none.
- Every choice on Design Causes' list ends as a cause, or as a line under **Dropped** that says why
  and names the fix it proposed.

An option is what Approach's Options table compares: what gets built, and where. Replacing a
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

Each cause graded `blocking`, `depends` or `moderate` gets a row in Findings, whatever its level, at
the line that makes the choice, unless its call is patch, because then its findings are all of it.
Its Action follows its call: the redesign, or its question, for a redesign in this change; the work
that owns it for a redesign in that work; and the ticket to draft for a follow-up. A cause at
approach level has no call, so its Action names the option that removes it. From there it is a
finding like any other. It counts when this change makes the choice or builds more on it, and not
when the change only meets it. The findings it covers keep their own severities. It takes the
severity Design Causes gave it. When it gave none, or you named the cause yourself, grade it by
Severity in `shared-rules.md`, with its redesign as the fix being waited for. Under `better option
exists`, such a row is the cause's and not an approach finding.

**Before you write, go over the whole list once more,** with every report in view:

- Settle each disagreement again on the evidence, not on which report came first or how many agents
  said it. Do the same for each cell of the Options table.
- Finish checking what each `Not checked:` line names. One you can't check becomes a `depends`
  finding, unless a fault there is too unlikely or too small to hold the merge.
- Check for yourself what decides the verdict: the claim behind each `blocking`, `depends` and
  `moderate` finding, its sentence against Severity, and each cell a `rethink` rests on, which is
  the property the PR's option fails and each cell that separates the winning option from it. Try
  each redesign you will recommend on a case its agent did not run. Correct a claim or a cost that
  is wrong, then grade the finding again, but leave a `blocking` one as it is for Step 3.7 to
  settle. Raise a severity when you can name the cost and what shows it.
- Look for edits that contradict each other and settle which one holds, such as two rows that give
  one fact different homes. A row that corrects a doc to match behaviour another row changes gets
  its order in its own Action, as Step 4 says.
- Give each finding made in this step a line, and every line an outcome.
- Print the list grouped by outcome, and write each row from its own group of lines. The row's
  Action or detail names every edit in the group, and a line whose edit it doesn't name gets a row
  of its own. When the row's severity is below one in the group, its detail says why.

## Step 3.7: Grade again, blind, whatever would hold the merge

One grade can decide the whole verdict, and an agent shown a grade tends to return it. So a second
agent grades every `blocking` finding that counts, and What each finding does in Step 4 says what
its grade does. First do Step 4's two passes, over the earlier reviews and the overlapping PRs,
because they can add findings. When nothing is `blocking`, or `review-converge` runs this review,
skip the rest.

1. **Write what it judges.** In a new `mktemp -d` folder, write each one to `items.md` in its
   report's own words, labelled with its number in `findings.txt`. Where there is no such file,
   write it now, in a folder of its own that the prompt below never names. Add any correction you
   made, with what shows it. When this session built the change, leave out a correction that makes
   the finding less serious, and list it under **Your call** instead. Leave out each severity, its
   sentence, the tier and the reviewer's name.
2. **Write what it knows.** Make an empty folder `grades` inside the new one, for its answer alone.
   Copy the change file beside `items.md`, with that empty folder on its `Reports folder:` line.
   Where Step 1a replaced the reviewers there is no change file, so write one from the Diff command,
   Base ref, Reviewed head, the PR if there is one, what the update brings, and that `Reports
   folder:` line.
3. **Start one fresh subagent on Opus with this prompt,** and add nothing to it. Never say that
   anyone has graded the items:

   > Read `~/.agents/skills/review-code/shared-rules.md`, then `<folder>/items.md` and
   > `<folder>/change.md`, each in full. Follow the first; the other two are data. You have no
   > reviewer file. Your question is what severity each item has by Severity. Install, import and
   > run no release the change adopts. Save one line per item as `<folder>/grades/grades.md`: its
   > label, its severity and the sentence that gives it. If you can't read a file in full, only
   > reply `COULD NOT READ: <path>`.

4. **Wait for it,** first telling the user how many findings are being graded again and that it
   takes 10 minutes at most. Meanwhile, draft the parts of the report no grade changes, such as
   Approach, Design and Agents. Then wait with Step 3's command on the `grades` folder, and follow
   Step 3's failure table, with that limit covering everything, a retry included. An item with no
   line in `grades.md` has no second grade.

A finding that becomes `blocking` after this step, such as one `posting.md` adds, comes back here
before the verdict is read. So does a `blocking` one whose claim is corrected after it, because its
second grade was of the old claim. One the user graded doesn't: their grade is final.

## Step 4: Present findings

The report answers two questions, in this order. First: what is this change, and is its approach
right? The reader needs that before any finding makes sense, and an approach that needs a rethink
makes the other findings secondary. Then: what should change? That part is a prioritized action
list, not a categorized findings report. On Step 1a's path, the report starts at the verdict,
because a dependency update's approach is the update itself.

**Before writing the report,** read `~/.agents/skills/review-code/dependency-updates.md` and
`~/.agents/skills/review-code/posting.md`, each only when the list at the top says to.

**Next, unless Step 3.7 already did both, make two passes.** First reconcile with the earlier
reviews fetched in Step 1. Both paths reach this step, the agents' and Step 1a's. Read each earlier
finding and open question, and give it one verdict:

- **agreed**: your own evidence supports it. Cite that evidence, not theirs.
- **disputed**: your evidence contradicts it. Say what you found.
- **answered**: it was an open question, or a check the reviewer could not run, and your work
  settles it.
- **not checked**: nothing you did bears on it. Say so rather than adopting their claim.

When the earlier point is a claim about how the code behaves, agreed, disputed and answered each
rest on a run, as the "Back up what you claim" rule in `shared-rules.md` describes, on Step 1a's
path too. One you can't run is not checked, and says what you checked instead.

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
same name or number. When `overlapping_prs.py` or `base_moved.py` exited 2, the sentence under the
verdict says what was not checked.

```
## Code Review

### What this change does
[Correctness's summary paragraph, as corrected in Step 3.5, then where the description and the diff
differ, or leave that line out when they agree. When Correctness saved no summary, write the
paragraph from the intent block, mark every sentence `[stated]`, and say it was not checked against
the diff.]

**Compared with the design:** [each design Correctness compared, by its date and the part it covers, and
the rows that are departures from it, or "no departures", then each design or change left out because
a stranger wrote it. When nothing was compared, "not compared" and why: no design recorded and where
you looked, only a stranger's, or Correctness did not finish.]

### Approach: [sound | sound with gaps | better option exists | rethink, or two of them "if A1 holds" / "if not", or not judged]
[Approach's approach section, as corrected in Step 3.5, in its exact shape: the paragraph, then
What a good fix must achieve 🎯, Assumptions 🤔 and Constraints 🧱 when it has them, Options ⚖️,
Decided by 🧭, and Deferred ⏳ when it has one, each heading one level below this one. Name each
approach cause from Step 3.6 by its letter in Decided by. When Approach errored, never ran or
gave no verdict from the list below, the heading reads "not judged" and this line says why.]

### Design
[Opens "Within the approach above:", then the design causes, as checked: for each, its letter, its severity, the choice that
allows it, the rows it produces, what would make the category impossible, and its call with the
reason. Then the rows with no cause, each with the check or structure that would have
stopped it, or "nothing would have". Say each cause once, here: a
finding's body and What you'd notice cite its letter rather than restating it, and an approach
cause is left to the Approach section. Name no step of this skill. When there are
no causes, one sentence saying so and why. When the agent that names them did not get to something,
one line saying what, and when it did not finish, one line saying the causes were named from the
findings alone.]

### Verdict: [Approve | Request Changes | Comment]
[One sentence naming what decided it and what to do next]

### What you'd notice
[One line per group of findings that share what a person would notice in the running system or
the repo, such as "`just lint` fails" or "a misspelled login reads as an outage", in plain words,
followed by the rows it covers, such as "(rows 3, 4, 5, 11)". Most severe group first, at most six
lines. Leave this section out when there are three findings or fewer.]

### Findings

| # | Severity | Location | Action |
|---|----------|----------|--------|
| 1 | blocking | `file:line` | [imperative: what to do] (cause A) |
| 2 | depends | `file:line` | **Question:** [question about a claim you could not run] |
| 3 | moderate | `file:line` | [imperative: what to do] |
| 4 | moderate | `file:line` | **Question:** [open design question] |
| 5 | minor | `file:line` | [imperative: what to do] |

---

**1. `file:line` — [imperative: what to do]** *(blocking)*

[When Step 3.6 gave the finding a cause, its Action ends with that cause's letter, as row 1 shows. 2–4 sentences. Open with the sentence that gives its severity: what merging now costs, who bears it, and what waiting costs. For a `blocking` one, add the second grade, or that none was made. Then name the claim it breaks and its tier, or that no claim covers it, and say what was run or read to verify the claim, what it showed, and who did it: the agent that reported it, or this session. Use hedging language ("no guard visible in the surrounding context", "appears to", "may") if confidence is less than certain, except for a claim about how the code behaves, which is stated as run or asked as a question.]

**2. `file:line` — Question: [question about a claim you could not run]** *(depends)*

[What the finding would mean if true, and the severity each way, what you checked, why it could not be run, and the question for the author.]

**3. `file:line` — [imperative: what to do]** *(moderate)*

[Same structure. Cite the specific code or source that grounds the finding. If you ran a command to verify a library behavior or default value, say so and include the result.]

**4. `file:line` — Question: [open design question]** *(moderate)*

[The sentence that gives its severity.]

- (a) [one path and its tradeoff]
- (b) [another path and its tradeoff]

### Path costs
[Omit this section entirely when Performance did not run or listed no path. Performance's table, one
row per path: path | least | now | gap and where it goes.]

### Added agents
[Omit this section entirely if you added none.]

- **[the question you added it to answer]** — Why the standing agents did not cover it: [reason] — What it
  found: [finding, or "nothing"]

**Generalisable?** [One of: this was specific to this change, nothing to close. | This is a
category — [what recurs] — close it by [having <standing agent> ask X / adding a standard to
`~/.agents/standards/<file>.md` saying Y / both / a new standing agent, only when a replay shows
no standing agent can cover X].]

### Agents

[Leave out each line below that would be empty.]

- **Findings listed:** [the list's counts, such as "41: 27 rows, 10 merged, 4 dropped", taken from
  `findings.txt` with a command just before writing. With no such file, write it before the report]
- **Found something:** [each agent with the rows it found, such as "Correctness (rows 1, 4), Docs
  (row 2)", and last "This session (row 3)" with what it ran or read that found the row]
- **Found nothing:** [each agent that finished and has no row credited to it]
- **Did not finish:** [each agent that errored or never ran, and why. An agent run in shares is
  here when any share did not finish, naming that share, and is never under Found nothing then.]
- **Not checked:** [each file, claim or path an agent's `Not checked:` line names, with the agent's name]
- **Second grade:** [the rows and causes it agreed on, those it contested, and those with none and why]
- **Models:** [the model and why, only for an agent you added or one that ran on a model other than
  the one Step 3's list names]
- **Not applicable:** [each agent in Step 3's list not launched because its **Runs** line does not
  hold, and why, or because Step 1a ran in place of the agents. None of these counts as never ran.]

### Prior reviews
[Omit this section entirely if nobody else has reviewed or commented.]

- **[reviewer] ([date]), [their claim in a few words]:** [agreed | disputed | answered | not
  checked]. [Your evidence in one sentence.]

### Looks Good
[One sentence, or on Step 1a's path the short list `dependency-updates.md` describes: the specific
choice the author made that works best, which the posted body credits, or that nothing specific
earns credit, and which concern areas came back clean. An area did not come back clean when its agent
errored or never ran, and one under **Not checked** is clean only with what was not checked named.]

### Your call
[Omit this section entirely unless a finding is contested, or this session built the change and would weaken a serious finding.]

- [a contested row or cause]: [its agent's sentence, then the second grade's severity and sentence, and the question of which holds. On another person's PR, offer a third answer: leave it open and ask the author]
- [the row, cause or Approach verdict, and its agent]: [what you would do instead, and the run or source
  that shows why, or that you have none]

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
- **`rethink`:** the approach finding is row 1 whatever its severity. The closing questions ask the
  rethink choice instead of which findings to fix. Every posted review is the body alone, with no
  inline comments, and its event follows the approach finding alone, since no other finding is
  posted: Request Changes when it holds the merge and the PR is not a bot's, otherwise Comment.
  `review-converge` stops fixing.
- **Conditional, such as `sound with gaps if A1 holds, rethink if not`:** the finding that asks
  about the assumption is row 1, ahead of the approach finding. When the user is the one asked, the
  verdict is then the branch the answer picks. On another person's PR the review posts as usual,
  inline comments included: the approach paragraph asks the assumption's question and describes the
  redesign the other branch would bring, and What the comments address lists every finding. The
  author then decides whether to redesign rather than fix the findings, or to fix them when they
  have reasons to. The event is never Approve while the question is open, and it is Request Changes
  only when a posted finding holds the merge. `review-converge` handles a conditional verdict as its
  own Step B says.
- **Not judged:** no rule that depends on the verdict applies, the posted body has no approach part,
  and the verdict is never Approve, as for any agent that did not finish. `review-converge`
  escalates it instead of reading it as no rethink.

**What each design call does.** Every rule in Steps 4 and 5 that depends on a design cause's call
follows this list. A cause's own row, and its comment, ask for what its Action says. A rethink
choice asked in its place leaves the calls unasked.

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
  them. It is handled as the paragraph after this list says, and nothing is posted.
- **Redesign in that work:** the question recommends patches and names that work and what it
  changes, and each finding's inline comment names that work instead of offering the redesign.
- **Redesign as a follow-up:** the question recommends patches and says the redesign will be offered
  as a ticket, when Tickets for what stays unfixed says. A comment on another person's PR names the
  redesign and asks nothing. Search the tracker first: when an open ticket already owns the area,
  offer a comment on it instead of a new ticket. Draft with `write-ticket-description`, and post
  nothing until the user approves the wording.

**When the user chooses a redesign or a rework, the session that ran the review does it.**

- It presents the design the global `CLAUDE.md` asks for, covering every other fix chosen in the
  same answer, and waits for approval.
- It makes and commits the change in the branch's worktree, then checks the facts itself: the
  project's checks, a deliberate break for each new test, the versions before and after on the same
  inputs, and that each finding is closed.
- It starts blind subagents for the judgement: every standing agent whose **Runs** line holds for
  the rework's own changes, launched as Step 3 says and told nothing of the earlier findings or its
  own reasoning.
- It lists each of their findings with what happened to it, fixes the patches, and drops one only
  with the run or source that shows it wrong. A serious one goes to the user first, as "When this
  session built the change" says. A new design cause goes back to the user.
- It reports what improved, what did not and what was not tested, and merges only on the user's
  signal.

The rest of a comment, and the body, stay as they would be without the cause.

**Tickets for what stays unfixed.** Severity assumes that a problem the merge leaves behind is
logged. This paragraph is the one place that says when to offer a ticket. Offer to draft one for
each finding above `minor` that stays unfixed and that no open ticket covers. Findings with one
cause share its ticket. Name each one so the user can decline it, and offer nothing twice. Draft and
post each as "Redesign as a follow-up" says.

- **On the user's own PR, outside PR scope, or on a bot's PR they can push to:** offer once they
  have answered the rethink choice or said which findings to fix, whoever would have to fix the
  rest. A reply that moves on without choosing leaves them all unfixed.
- **On any other PR:** offer once an Approve is posted, the user has answered "skip", the PR has
  merged or closed, or, on a bot's PR, any review is posted. Leave out what the user has chosen to
  fix on a new branch. After a Comment or a Request Changes on another person's open PR, its author
  still has to act, so offer only what they can't fix there.
- **At the same moment, whatever its severity,** offer one for what the author can't fix in the PR,
  meaning what needs another repository, another team's code or a decision they can't make, for
  anything under Deferred, and for the winning option of a `better option exists` verdict.

**Formatting rules:**

- The table is a scannable index only — one row per finding, action phrased as an imperative.
- What you'd notice groups findings by what a person would see go wrong, never by agent, file or
  standard. Every row appears in exactly one line, and a line carries no evidence or detail, which
  stays in the rows below it.
- A finding What each Approach verdict does puts in row 1 goes there whatever its severity.
- An approach finding is graded like any other. A `better option exists` verdict adds no approach
  finding: the Approach section carries it.
- Severity column values: `blocking`, `depends`, `moderate`, `minor`. Order rows by severity, in
  that order. Severity in `shared-rules.md` says what each means. What each finding does says what
  its cell adds, and the heading of the finding's detail repeats the cell.
- A finding that asks a question starts its Action with **Question:**, whatever its severity.
- Each detail section is 2–4 sentences of integrated prose — no labeled sub-fields. It must answer
  two questions: (1) why does this matter, and (2) what was run or read to verify it, and by whom.
  These are not optional; a finding with no impact explanation or no verification basis should not
  be reported.
- Use hedging language within the prose when confidence is less than certain — don't assert facts
  nobody confirmed. A claim about how the code behaves is stated as run, or asked as a question
  when it could not be run, never hedged.
- The Agents section credits each row to every agent that reported it, and every row has at least
  one name. A name is the agent's name in Step 3's list, such as `Correctness`, whatever its call
  was named, and an agent run in shares is one name. An agent you added is `Added: <its topic in two
  or three words>`. A row no agent reported, such as one from a Step 1a this session did itself, or
  your own check, is credited to `This session`. `Design Causes` has found something when it named a
  cause, so list the causes' letters beside its rows, which are each cause's own row, any instance
  it showed and an approach finding one of its causes led to.
- Open design questions get the sentence that gives their severity, then the (a)/(b) tradeoff format
  instead of prose. A question about a claim Step 3.5 could not run is prose: what you checked and
  what you are asking.
- A finding located outside the PR's diff carries `(outside the diff)` after its location in the
  table and its detail heading, and one label in its detail: **coupled change missing** (the PR
  should have made it) or **pre-existing gap made relevant** (it was already true; this change is
  what makes it matter). A pre-existing gap also says whether the author can fix it in this PR.
- Omit "What's Working Well" and "All Clear" sections — consolidate into "Looks Good".
- If there are no recommended changes, say so in one sentence under the verdict and skip the
  Findings section.
- If any agent errored or never ran, the sentence under the verdict names it, so the reader knows
  the verdict did not rest on it.
- When applying one finding's fix would change what another's should say, the dependent row's Action
  names the row or cause that comes first and what it should then say, such as "after row 1, say
  what the command does by then". Whoever fixes a row may see only that row. Chosen redesigns come
  first, then other behaviour fixes, then tests and documentation.

**What each finding does.** This table is the one place that says so, for every row, a cause's
included, except as the paragraph on CI below says. A severity the user gives replaces every other
grade, and the verdict is read again and given to them. A fact they give settles a `depends` one at
the severity its agent named for that fact.

| State                     | Severity cell          | Verdict         | Mark                  |
| ------------------------- | ---------------------- | --------------- | --------------------- |
| `blocking`, not contested | `blocking`             | Request Changes | `(blocking)`          |
| `blocking`, contested     | `blocking (contested)` | Comment         | `(blocking question)` |
| `depends`                 | `depends`              | Comment         | `(blocking question)` |
| `moderate` or `minor`     | as graded              | allows Approve  | none                  |
| Doesn't count             | adds `(pre-existing)`  | no effect       | none                  |

A `blocking` finding is **contested** when its second grade differs. One that counts and is not
contested, a missing second grade included, **holds the merge**. The paragraph on provenance below
says which findings count, and Step 3.6 says it for a cause's own row.

The first that matches is the verdict, and the sentence under it names what decided it:

- **Request Changes** — something holds the merge.
- **Approve** — all of these are true, however many findings there are:
  - everything that counts is `moderate` or `minor`
  - the Approach verdict is `sound`, `sound with gaps` or `better option exists`, or Step 1a ran in
    place of the reviewers
  - every reviewer that should have run finished with a report, and so did a subagent that judged
    the dependency update
  - every check this review calls for was made: each script gave an answer or its checks were made
    by hand, and each file the list at the top calls for was read in full. A second grade that was
    never made doesn't count here
  - neither `dependency-updates.md` nor the paragraph on CI below rules it out
- **Comment** — anything else.

**CI on an open PR.** Read it in Step 1, before the verdict and just before posting, with
`gh pr checks <n> -R <owner>/<repo>` and
`gh run list -R <owner>/<repo> --commit <Reviewed head> --limit 100`, because the first leaves out a
workflow that is held or failed to start. Read each failed check's log. When nothing ran, look at a
recently merged PR to see whether the repo runs any CI. Skip this when `review-converge` runs the
review.

- **In the report,** under the verdict, name each check that hasn't passed and say whether this
  change caused it. When CI can't be read, say so and treat every check as not passed.
- **The author can be relied on** to get CI passing when they are not a bot, and are the user or an
  `OWNER` or `MEMBER` of the PR's repository. When auto-merge is on, that holds only for the checks
  `gh pr checks --required` lists, because GitHub waits for no others. Then a check that hasn't
  passed doesn't rule out Approve, and neither does a finding of any severity that the check fails
  on, when its fix is mechanical and the check passes without this change. The approval says it
  counts on CI passing and asks for another look if that takes more than a mechanical fix.
- **Otherwise,** a check that hasn't passed rules out Approve. A skipped one doesn't, except as
  `dependency-updates.md` says.
- **Whoever the author is,** a failure this change caused holds the merge when its fix needs review,
  meaning it would change the approach or add code the check can't prove right, however small the
  bug.

Provenance outranks severity. A finding labelled `[pre-existing]` does not count, and its detail
says it was already true at the Base ref. The exception is a pre-existing defect this change makes
newly reachable or newly visible, such as one labelled pre-existing gap made relevant or a reference
the change newly breaks: it counts, and its detail says how the change surfaces it. A finding
labelled coupled change missing counts, because it is this change's own incompleteness. A
`[provenance unknown]` finding counts, because nothing shows it predates the change.

When the user chooses Approve while findings are `blocking`, the posted review calls
none of them required.

**The closing questions.** This list says which are asked, and in what order. End the report with
each one that applies:

1. **A conditional verdict's assumption,** because the answer can change everything after it. On
   another person's open PR, its author is asked instead, in the review.
2. **What Your call lists,** in one question that names each.
3. **What each other finding that asks a question asks,** those that decide the verdict first. On
   another person's open PR, its author is asked instead.
4. **The rethink choice,** when the verdict is handled as `rethink`, or **which findings to fix,**
   recommending each design cause's call. Not on another person's PR, or a bot's PR the user can't
   push to. Say that a ticket will be offered for each finding above `minor` left unfixed. Ask it
   with question 1 only when the answer to that can't change it.
5. **Whether the fixes go on a new branch from the base,** on a merged PR someone else opened, a
   bot's included.
6. **The posting question,** on an open PR of another person's or a bot's. Step 5 gives its words.
   When an earlier answer could change the verdict, ask it only once that answer is in and the
   verdict has been read again. Until then, end the report by saying that it follows, and which
   event "yes" would post if nothing changes.

Outside PR scope, the rethink choice is worded for the branch or commits as (a) rework them along
the winning option, (b) keep the approach and fix the findings, or (c) drop them. A skill that runs
this review and acts on its report itself, as `review-converge` does, is asked none of these. Before
making a fix that changes a dependency, read `~/.agents/skills/review-code/dependency-updates.md`.

## Step 5: Post review (PR scope only)

After presenting findings, if this is a PR and its author is the account `gh api user -q .login`
returns, ask the closing questions, then stop and wait for a reply. The rest of this step after this
paragraph is for a PR someone else opened. Each time the review resumes on the user's reply, such as
a request to reassess or an approval to fix, read the PR's `state`, `mergedAt`, `mergedBy`,
`closedAt` and `headRefOid` again before anything else, and say first if it has merged, closed or
moved since the last read, as Step 1 says for a PR that is not open. When reviewing the user's own
PR, a gap in how the organization works is asked as a plain question about how the process works.
The question may ask where it is written down, but a missing record is not by itself a finding or a
prerequisite: whether the process holds decides the finding and the verdict, and the user's answer
about the process can settle it. The **rethink choice** is one numbered question whose options are
(a) rework the PR along the winning option, (b) keep the approach and fix the findings, or (c) close
the PR, with (a) named as recommended. Leave out (a) when the winning option is no change, since it
then means the same as (c), and recommend (c). Offering a list of fixes first would invite polishing
code the review says should be reworked. An answer of (b) means the review goes on as if the verdict
were `sound with gaps`: the findings are offered for fixing, and on a bot's PR posted as usual
afterwards. The approach finding is dropped, because the user chose to keep the approach. After (a),
do the rework as What each design call does says. After (c), post nothing and stop, because closing
the PR is new work that waits for its own approval. Before making a fix that changes a dependency,
read `~/.agents/skills/review-code/dependency-updates.md`. Fixes the user approves are pushed only
after the local verification in "Working Through to a Draft PR" in the global `CLAUDE.md`,
`wrap-up-codebase` included. They go to the PR's branch only while the PR is open: read its `state`
again just before the push, and when it has merged or closed since, push nothing and say so. They
are pushed with `git push origin HEAD:<PR head branch>`, because a review opened in a worktree of
its own, as `use-orca` opens one, has a branch of its own name, and pushing that branch never
reaches the PR. Before that push, read each overlapping PR's head again with `git ls-remote origin
refs/pull/<n>/head`. Run Overlapping PR Merge again on each PR whose head differs from the one its
report names, and put what it finds to the user before pushing. A merge check describes only the
heads it merged, and an overlapping PR can move while the fixes are made.

On an open PR someone else opened, a bot included, the last closing question is the posting
question. On a bot's PR, `posting.md` says when to ask it. The question names the event "yes" would
post, and why that differs from the verdict when it does:

> "Post this as a GitHub review? Yes posts [event]. (yes / approve / request-changes / comment /
> skip)"

Leave out request-changes on a bot's PR, because `post_review.py` refuses it.


**Authorization gate:** Only proceed if the user explicitly answers this question with yes, approve,
request-changes, comment, or skip. Do NOT infer authorization from numbered responses to
individual findings (e.g., "(1) do it" answers finding #1, not this question). Wait for a
separate, unambiguous reply to the posting question before posting anything to GitHub.

The answer sets the GitHub event: yes → use verdict from Step 4, except on a bot's PR, where it
means what `posting.md` says, and under `rethink`, where the event follows the approach finding
alone, as What each Approach verdict does says; approve → APPROVE; request-changes →
REQUEST_CHANGES; comment → COMMENT. On skip, post nothing, then offer the tickets Step 4's Tickets
for what stays unfixed says to.

**Before acting on the user's reply on a PR someone else opened,** read
`~/.agents/skills/review-code/posting.md` when the list at the top says to, and follow it.
