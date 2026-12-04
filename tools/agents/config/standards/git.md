# Git

Git work is correct when code that runs git never gets in the way of other git work in the same
repository, and a branch that takes in another branch's changes holds exactly the changes it means
to.

## Must

**A branch takes in the default branch by merging it, never by rebasing onto it.**
A rebase gives every commit on the branch a new hash, so a hash already cited in a review reply, a
ticket comment or a permalink stops pointing at the branch, and the force-push it needs rewrites
history a reviewer has already read.

**A branch built on another branch whose changes reached the default branch as one new commit takes
the default branch's tree, plus only its own changes.**
When the parent's changes land as one new commit, the default branch's history holds none of the
parent commits the branch carries, so git's merge base falls back to the default branch from before
the parent. A plain merge then keeps the branch's copies of the parent's earlier lines wherever the
default branch's final version does not overlap them, with no conflict to show it, and resolving
the conflicts that do appear one at a time can keep more. So the merge's base is the last parent
commit the branch contains, its merge base with the parent's final head, and afterwards the
branch's diff against the default branch lists only its own changes.

## Should

**A git read that runs alongside other git work never refreshes the index.**
`git status` and `git diff HEAD` rewrite `.git/index` when file timestamps are stale, and take
`.git/index.lock` to do it, so a commit running at that moment fails with "index.lock exists".
`git status` skips the refresh under `GIT_OPTIONAL_LOCKS=0`, but `git diff` ignores that
variable, so line counts come from `git diff-index`. Checked against git 2.56.0.

## In scope

- Code that runs git commands: scripts, hooks, status lines and prompts
- How a branch takes in changes from another branch
