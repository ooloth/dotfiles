---
name: commit
description: Commit the changes in the working tree. On a repo's default branch, invoke only when the user explicitly signals to commit ("commit", "/commit", etc.), because implementation approval is not a commit signal there. A `/commit` that an orchestrating session started in a worker, with the user's commit signal quoted in its arguments, counts as that signal, for the tree the user reviewed. On a feature branch, in any repo, invoke it on your own once a slice's checks and proof pass.
allowed-tools: Bash
---

## Context

- Status: !`git status --short`
- All changes: !`git diff HEAD`

This context comes from the session's working directory. When the changes to commit live in another
repository or worktree, named in the arguments or earlier in the conversation, run
`git -C <path> status --short` and `git -C <path> diff HEAD` there and work from that output,
running every later step in that repository. There is nothing to commit only when both are empty in
the repository that holds the changes; then say so and stop.

## Your task

**Before running checks and tests:** you may skip steps 1 and 2 below ONLY if you can answer yes to
ALL of the following: (a) you ran the project's full check suite — not a subset — earlier in this
conversation and it passed; (b) you ran the project's full test suite — the same command CI would
run, with no path filters or -k flags — and it passed; not the subset of tests you think are
relevant to the changed files — all the tests (c) `git diff HEAD` is byte-for-byte identical to the
diff you saw when those runs completed. If any condition is false, run them now.

When those runs were the worktree runs described under step 2, which held only `HEAD` plus what
this commit will contain, condition (c) is met instead when `HEAD` is still that commit and
`git diff HEAD -- <path>...` for the commit's paths is identical to what the worktree held. Changes
to other files since then do not matter, because the worktree did not contain them.

**A commit the script finds no reader for skips step 2, and the script alone decides that.** Before
step 2, run `uv run <skill-base-dir>/scripts/check_unread.py <path>...` from the repository that
holds the changes, with the paths the commit will contain, a rename's old path included. It exits 0
only when every path is a Markdown file and nothing outside Markdown could see the change. For a
file that existed before and still exists, that means nothing names the file itself in a string. For
a file added, deleted or renamed, it means nothing names it or a directory above it in a string, and
nothing reads Markdown files by extension. Then skip step 2, and quote the script's output in the
report so the reader can see why. Step 1 still runs, because linters and formatters can read
Markdown. Exit 1 or 2 means step 2 runs as usual. Run it as a command of its own, with nothing
chained after it, because its exit 1 asks for the tests rather than reporting an error, and a `git
commit` chained after it with `;` commits before they run. Nothing else skips step 2, apart from the
earlier full run described above: a change that looks small, safe or documentation-only still runs
the full suite unless the script says otherwise.

1. Run all relevant checks. Fix any errors that are mechanical and contained to files this commit
   will contain (e.g. formatting, unused imports, trivial lint), never to another session's files.
   If fixing an error would require touching new files, making design decisions, or adding
   non-trivial logic — stop, report what failed and why, and wait for approval before proceeding.
   Discover what checks apply by consulting the project's CONTRIBUTING.md, Justfile and CLAUDE.md.
2. Unless `check_unread.py` exited 0 above, run the full test suite — the same command CI runs,
   with no path filters. Not just the tests you think are relevant to the changed files — all the
   tests. Do not run only the tests for changed files. Apply the same fix rule: mechanical failures
   in files this commit will contain only; escalate anything else.

   When a check from step 1 or a test from step 2 fails only in files this commit leaves out, such
   as another session's uncommitted work in the same checkout, that failure is not a reason to stop
   yet. Find out whether the commit itself passes. Run the full checks and tests again in a
   temporary worktree that holds `HEAD` plus exactly what the commit will contain:

   ```sh
   wt="$(mktemp -d)/wt" && git worktree add -q --detach "$wt" HEAD && echo "$wt"
   ```

   Copy each whole file the commit takes into the same path under the printed directory, or apply
   the commit's patch there with `git -C <dir> apply <patch>` when it takes only part of a file. Run
   the suite with `cd <dir> &&` at the start of the same command, because a working directory set in
   an earlier command may not carry over. Then remove the worktree with
   `git worktree remove --force <dir>`. If everything passes there, the failures belong to the files
   left out: commit, and tell the user which checks fail in the shared checkout and in which files.
   If anything fails there, stop and report it as above. Before blaming the commit, check whether
   the failure comes from an untracked or ignored file the worktree lacks, such as a local config
   or a built dependency, and say so if it does.
3. Try to divide the changes into themes. For example, pair one test case with its implementation
   and corresponding documentation updates. Or one new lint rule and all its fixes. Changes in one
   file or layer don't necessarily all belong in the same commit. Don't spend much time on this -
   just do your best to separate unrelated changes. Do NOT design commits that would require
   reverting and replaying changes; that's slow and risky and not worth it. A single commit is
   preferable in that case.

   Before committing, run `uv run <skill-base-dir>/scripts/check_branch.py <branch>` from the
   repository that holds the changes, naming the branch this session created or switched to, as its
   own earlier command shows rather than as `git branch` shows now. On exit 1 commit nothing:
   another session has switched the checkout, so say so and wait for the user.
4. Write each commit following the "Writing Commit Messages" style guide below. Commit only the
   paths this session changed, because another session may share this checkout, and a plain
   `git commit` also commits whatever that session has staged. Commit whole files with
   `git commit -F <message file> -- <path>...`, which commits those paths and leaves everything
   else in the index alone. List those paths with `--no-renames`, such as
   `git diff --cached --name-only --no-renames HEAD`, because a rename-detecting list names only a
   rename's target and the commit then leaves the source's deletion staged. A path-limited commit
   refuses an untracked file, so add each new file by name first with `git add -- <path>...`, which
   stages only those paths. Write the message file into a new `mktemp -d` directory, so a session
   committing at the same time can't overwrite it. To commit part of a file, see "Workflows >
   Committing part of a file". Never run `git commit` without paths, `git commit -a`, or
   `git add -A`, except to conclude a merge, as "Workflows > Concluding a merge" describes.
5. After each commit, run `git show --stat --format=%h HEAD` and confirm it lists only the paths you
   meant to commit. When the checks ran on a staged tree, compare `git rev-parse HEAD^{tree}` with
   that tree; a different tree means the commit is not what was checked. Note the hash. If it lists
   another path, or a later check shows `HEAD` is not the commit you made, stop and tell the user
   rather than fixing it, because another session may already have committed on top.
6. Never reset or amend relative to `HEAD` (`HEAD~1`, `--amend`). Between two commands another
   session can commit, and the command then rewrites its commit instead of yours. If the user
   approves undoing your commit, first check that `git rev-parse HEAD` is the hash you noted, then
   reset to that hash's parent by its full hash.
7. Push when the user asked you to, or when the commit is on a feature branch in a repo that ships
   through PRs and the work is ready for its draft PR or already has one. Inside "Working Through
   to a Draft PR", the work is ready only once every pre-push step it lists has run, the last being
   `wrap-up-codebase`, so the push waits for them. Never push the default branch without the user
   asking. To push:
   1. On a feature branch, first confirm from this session that `prove-it-works` has reported on
      the claim of the commit being pushed, and that no commit since has changed what it proved.
      If it hasn't, run it now and push only after it reports. Its report can say that part of the
      claim shows only after the push, such as a CI plan; that report is enough to push.
   2. Then read CI's result for the commit the remote branch already holds, so a red build is
      caught before more commits land on it. Invoke the `use-gh` skill, then run:

      ```sh
      gh run list -R <owner/repo> --commit "$(git rev-parse origin/<branch>)" --json workflowName,status,conclusion
      ```

      This reads what has already finished and never waits: a run still in progress, a branch with
      no remote yet, or a repo with no GitHub Actions runs is not a reason to wait or stop.
   3. If any of those runs concluded `failure`, do not push. Tell the user which workflow failed on
      which commit, and ask whether to push anyway or fix it first.
   4. Run `git push origin <branch>`. It pushes every commit on the branch, including any another
      session made, and the user wants that whole batch pushed, so it needs no check or question.
   5. In the report, list what the push sent, from the `old..new` range it printed
      (`git log --oneline <old>..<new>`), and name the commits this session did not make.
8. If a precommit hook fails and addressing the failure requires a design decision the user has not
   made, stop and present options and wait for approval.
9. When finished making all commits, continue implementing your next approved task. On the default
   branch, do not ever commit again unless
   explicitly asked to again. Each commit there requires a
   new, explicit user approval signal ("commit", "/commit", etc.). The invocation of /commit you
   just acted on authorized only the changes you just finished committing. It does not carry
   forward. On a feature branch, in any repo, commit each later slice the same
   way once its checks and proof pass.

## Writing Commit Messages

Write commit messages that follow the following style guidelines (if not superseded by guidance in
the project).

### Format

```
<subsystem>: <summary>

<reference issues/PRs/etc.>

<long form description>
```

### Rules

#### Subject line

- **Subsystem prefix:** Use a short, lowercase identifier for the area of code changed (e.g., ui,
  api, lib, ci, config, font). Determine this from the file paths in the diff. Use nested subsystems
  with / when helpful and exclusive (e.g. ui/sidebar, api/health).
- **Summary:** Lowercase start (not capitalized), imperative mood, no trailing period. Keep it
  concise — ideally under 60 characters total for the whole subject line.

#### References

- Before writing this section, decide: **does this commit fully resolve a linked GitHub issue?**
  - Yes → write `Fixes #X` (or `Closes #X`). This both references the issue and auto-closes it
    when the commit lands on the default branch — including a direct push, not just a merged PR.
    On a feature branch in a repo that ships through PRs the keyword usually does nothing: a
    squash merge drops the branch's commit messages, so what closes the issue, or keeps it open
    until `merge-and-verify` has proof, is the PR description, as `write-pr-description` says. In
    a repo that lands work by merge, the branch's commits reach the default branch whole, so
    `Fixes #X` closes the issue when the merge is pushed.
  - No, but it relates to one → write the bare number instead, e.g. `#1234`.
- List each reference on its own line after the subject, separated by a blank line.
- If there are no references, omit this section entirely (no blank line).
- Don't stop at the first matching pattern — a commit can be both "relates to #1234" and
  "resolves #5678" if it touches more than one ticket; check each linked issue against the
  resolves-or-relates question individually rather than defaulting to bare numbers for all of them.

#### Long form description

- Describe **what changed**, **what the previous behavior was**, and **how the new behavior works**
  at a high level
- Use plain prose, not bullet points. Wrap lines at ~72 characters.
- Focus on the why and how rather than restating the diff
- Keep the tone direct and technical without filler phrases
- Don't exceed a handful of paragraphs; less is more

## Workflows

### Committing part of a file

When a file holds changes destined for different commits, or another session's changes beside
yours, build the commit in a private index. `git add -p` needs a TTY and will not work in this
environment, and `git commit -- <path>` commits the whole file. A private index also keeps out
whatever another session has staged in the shared one.

Steps:

1.  `d="$(mktemp -d)" && git rev-parse HEAD > "$d/base" && git show HEAD:<file> > "$d/file" &&
    echo "$d"`. `base` records the commit the copy came from. The directory is new on
    every run, so another session doing the same can't overwrite the file or the index. A shell
    variable doesn't survive to the next command, so copy the printed path into the steps below.
2.  Make only this commit's changes to `<dir>/file`, as edits to the lines that change, so it holds
    `HEAD`'s text plus those lines and nothing else. Starting from `HEAD` rather than from a diff
    keeps out every other change, staged or not, even one on the next line to yours, where a diff
    would put both in one hunk.
3.  Once the checks have passed, build the index and commit in one command, with `<mode>` taken
    from `git ls-files -s -- <file>` (usually `100644`):

    ```sh
    old=$(cat <dir>/base) && GIT_INDEX_FILE=<dir>/index git read-tree "$old" \
      && GIT_INDEX_FILE=<dir>/index git update-index --cacheinfo \
        "<mode>,$(git hash-object -w <dir>/file),<file>" \
      && new=$(git commit-tree "$(GIT_INDEX_FILE=<dir>/index git write-tree)" -p "$old" \
        -F <message file>) && git update-ref HEAD "$new" "$old" && echo "$old $new"
    ```

    Another session can commit at any point after the copy in step 1, and a commit built on the
    older copy would silently undo its change. `old` is the commit the copy came from, so
    `update-ref` given `$old` refuses whenever the branch has moved since step 1, and nothing is
    committed: start again from step 1. `commit-tree` runs no commit hooks, so the checks in step 1
    of "Your task" are what stand in for them.
4.  Bring the shared index's entry for the file up to the new commit without touching anyone
    else's staged lines, by the same method as step 2: `git show :<file> > <dir>/staged`, make
    this commit's changes to `<dir>/staged` as edits to the same lines, then
    `git update-index --cacheinfo "<mode>,$(git hash-object -w <dir>/staged),<file>"`. The entry
    then holds what was staged plus this commit's lines, so `git diff --cached` shows only the
    other session's staged changes, and none of yours as a reversal. When nobody had the file
    staged, `<dir>/staged` holds the text of the commit before yours, and the result is the new
    commit's. If a line you change differs in `<dir>/staged` from `HEAD`, another session staged a
    change to that same line: leave the index as it is and tell the user. The working tree is not
    touched, so every other change stays there for its own commit.

### Concluding a merge

Git refuses a path-limited commit while a merge is in progress
(`fatal: cannot do a partial commit during a merge.`), so a merge left open by a conflict or by
`git merge --no-commit` is concluded with `git commit -F <message file>` and no paths. That commits
the whole index, including anything another session staged, so first list each staged path the
merged branch did not change:

```sh
comm -23 <(git diff --cached --name-only | sort) <(git diff --name-only HEAD...MERGE_HEAD | sort)
```

Empty output means the index holds only the merge: commit. Each path it prints is either one you
edited by hand to make the merge work, which you name in the commit message and the report, or
another session's staged work. For the second, stop and tell the user rather than unstaging it,
because unstaging changes that session's index.
