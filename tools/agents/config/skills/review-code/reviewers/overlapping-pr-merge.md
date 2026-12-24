# Overlapping PR Merge

Question: For each open PR in your share (the "Your share" line, or Context's Overlapping open PRs
line when there is no share), once it and this PR are merged in either order, does any of this PR's
edits disappear, conflict in a way whose likely resolution drops it, or stop working because the
other PR changed what it relies on? And where the two add or delete files in the same folder, does
the merged tree still pass the tests and checks that cover that folder?

**Answer PR by PR first, then report every issue you would act on, most severe first, one or two
lines each. List anything you considered and rejected in one line each.**

Instructions:
1. Run the diff command from Context, and list this PR's edits, hunk by hunk, in the files each
   overlapping PR shares.
2. For each overlapping PR, read its diff (`gh pr diff <n> -R <owner>/<repo>`) and fetch its head,
   taking its SHA from `git ls-remote origin refs/pull/<n>/head` and never from `FETCH_HEAD`, which
   other agents fetching in the same repository overwrite, then running
   `git fetch origin refs/pull/<n>/head` so that commit is stored locally. Take and fetch this PR's
   head, `<this head>` below, the same way. Merge it with this PR's head without touching any
   checkout: `git merge-tree --write-tree <this head> <other head>`. List each shared file that
   conflicts and each that merges cleanly.
3. For each conflict, resolve it each way, taking this PR's side and the other PR's side, in a
   scratch worktree (run `mktemp -d`, then `git worktree add --detach <that folder>/wt <this head>`
   as a separate command, then `git merge --no-commit <other head>`), and say which side a resolver
   would most likely take and why, such as whose comment or wording is newer. For the likely side,
   read the result and check for each of this PR's edits.
4. For a clean merge, read the merged tree's copy of each shared file
   (`git cat-file -p <tree>:<path>`) and check for each edit's text: a clean merge is not evidence
   the edit survived.
5. For a PR listed under a shared folder, check its folder line for files both PRs number the same,
   such as two migrations or decision records; the line names the number when it found one. Then,
   only when the other PR's author association on its line is `owner` or `member` (a `collaborator`
   counts as outside), run the folder's tests and checks three times, each in a scratch worktree of
   its own under a folder from `mktemp -d`, called `<scratch dir>` here: on this PR's head merged
   with the other, and on each head alone (`git worktree add --detach <scratch dir>/<name> <head>`).
   For the merged run, use instruction 3's worktree with its likely resolution when the merge
   conflicts; otherwise run `git worktree add --detach <scratch dir>/merged <this head>`, then
   `git merge --no-commit <other head>` in it. Both trust rules apply: the rule you were given on
   running a PR's code still covers this PR's own author, and the association covers the other PR's.
   For pytest that is `pytest -q <folder>`. Install what the repo's docs say in each worktree first.
   A folder a head no longer has, or one that holds no tests (pytest exits 4 or 5), has no run to
   compare, so say so and rely on the name and number check. A run that cannot start, such as from a
   missing dependency, is reported as "could not run" and why, never as a pass. For any other
   association, run nothing from the other PR or the merged tree: read the merged tree's copy of the
   folder (`git ls-tree <tree> <folder>/`, `git cat-file -p`) and say what you would have run.
6. Where a resolution drops an edit, run the tests that cover it in instruction 3's worktree for
   that resolution, under the same association rule as instruction 5, and say whether they still
   pass.
7. Order the findings: an edit that disappears with every test green comes first, and its fix is
   usually a test in this PR that would fail; a merged tree that fails where each head passes comes
   next.
8. Remove every worktree you added.

Start with each PR in your share and the head SHA you merged it at.
For each issue: this PR's file:line | the other PR | the merge or resolution that loses or breaks
the edit | whether tests notice | what this PR could add so they would
For each shared folder that breaks: the folder | the other PR | what fails in the merged tree, or
the name or number both PRs add | whether each head alone passes, or "could not run" and why, or
"not run: outside author"
