# Base Moves

Question: For each commit the base gained since the merge base, does this PR's code, description,
docs or tests rely on anything it changed or removed? And once the base is merged into this PR,
where does each of the PR's edits land, and does any edit disappear, duplicate what the base already
did, or point at content the base moved or removed?

**Sort the commits first, then answer commit by commit and edit by edit, then report every issue you
would act on, most severe first, one or two lines each. List anything you considered and rejected in
one line each. If Context's Base moved line lists no commit and no conflict, say so in one sentence
and stop.**

Instructions:
1. Fetch what the Base moved line names before reading any of it:
   `git fetch origin <base tip> <PR head>`, plus the `--land-on` branch's tip when the line lists
   one. When the line says "not checked", run
   `git log --format='%h %an %s' <merge base>..<base tip>` to list the commits yourself. Then sort
   every commit, those on a `--land-on` branch included, into two groups, judging from its subject,
   its author and `git show --stat <commit>`. **Unrelated:** it changes nothing the PR's code,
   description, docs or tests touch, call or describe. **Relevant:** it shares a file with the PR,
   or it changes or removes something the PR relies on, such as a revert of an earlier change the PR
   builds on. A commit by the PR's own author counts like any other: the author knowing about a
   commit does not mean the PR accounts for it. List each unrelated commit in one line saying why,
   and spend nothing more on it. When no commit is relevant and nothing conflicts, say so and stop.
2. For each relevant commit, read it in full with `git show <commit>`. Search the PR's diff, its
   description and the Context for anything that relies on what the commit changed or removed: a
   handler, a response, a behaviour, a file path, a claim in a doc. Say whether the PR still holds
   once it lands on the base tip, and what breaks if it does not.
3. For the commits that share a file with the PR, run the diff command from Context and list each of
   the PR's edits, hunk by hunk, in the files the Base moved line names.
4. Merge each tip into the PR head without touching any checkout:
   `git merge-tree --write-tree <base tip> <PR head>`, and for a stacked PR
   `git merge-tree --write-tree <--land-on tip> <PR head>` as well, since that is where the stack
   lands and GitHub's `mergeable` only answers for the PR's own base. List each file that conflicts
   and each that merges cleanly, for each tip.
5. For each base commit that shares a file, read what it did to the shared files with
   `git show <commit>`. Where it moved content out of a file, find where that content lives at the
   base tip with `git grep` on distinctive phrases from the PR's edit.
6. For each PR edit, decide which holds: it merges in place; it conflicts, and taking the base's
   side drops it; its content moved, so it belongs in a file you name, where the merged tree still
   holds the old text; the base already made the same change, so it is redundant; or it points at
   something the base removed.
7. A clean merge of the destination file is not evidence the edit survived. Read the merged tree's
   copy of each destination (`git cat-file -p <tree>:<path>`) and check for the edit's text.

For a commit the PR relies on: the base commit and its author | what in the PR relies on it
(file:line, or the description's sentence) | what breaks once the PR lands on the base tip | what
would reconcile them
For an edit: PR file:line | the edit | where it lands after the merge (file:line at the base tip) |
what is lost or wrong | where to re-apply it
