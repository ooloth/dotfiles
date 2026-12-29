# Step 1a: Dependency updates

The numbered steps below are this file's own. Every Step with a capital letter, and every report
section named here, is `SKILL.md`'s. A subagent sent here does steps 1 to 3 and reports its
findings, then each flag with what settled it or "unsettled", every check that failed, was skipped
or is pending, and whether the tests ran on the new version, because those decide the verdict.

**Nothing installs a release until its checks have passed.** That covers the releases a change
adopts and any a fix would adopt. The script in step 1 reads a PR's pushed head, so with no PR, or
for fixes not yet pushed, make its checks by hand on the diff, reading from the registry.

A lockfile is left out of the reviewable files because nobody reads one line by line, not because it
carries no risk. The risk is in the releases the update adopts, and no diff shows them. A release
can be malicious (a compromised maintainer account, an install script that steals the credentials on
a developer machine or CI runner), and a matching lockfile hash says nothing about that: it proves
only that the lockfile agrees with the registry. This applies to dev dependencies as much as to
runtime ones, because install scripts run wherever the package is installed.

1. **Run the check for npm and uv lockfiles.** Skip this when no `package-lock.json` or `uv.lock`
   changed; the script would only exit 2 to say there is nothing for it to check. It reads
   everything through `gh`, the registries, nodejs.org and OSV, and downloads the npm version it
   checks with through `npm exec`, so it runs from any directory.

   ```bash
   uv run ~/.claude/skills/review-code/scripts/review_dependency_bump.py <pr-number> --repo <owner>/<repo>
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

2. **Check every other changed lockfile by hand,** whether or not the script flags it `unchecked`.
   Do the same checks against that ecosystem's registry: each locked hash, the publisher, new
   dependencies, install-time code, and publish age.

3. **Judge what a lookup cannot:**
   - **Every flag.** For a flagged release, read what changed in the published package, which is not
     the same as its repository. For npm, `npm diff --diff=<name>@<old> --diff=<name>@<new>`. For
     PyPI, download both releases' sdists from the URLs in the lockfile into a `mktemp -d`
     directory, unpack them, and diff the two trees. Look for code that runs on install or import
     and reaches the network, the environment, credentials or files outside the package. Facts the
     script reports without a flag are not findings. Provenance absent on both releases, for one, is
     common and changes nothing; only a release that drops provenance its predecessor had is
     flagged. An `install` flag is about the lockfile, not a release. A rejection means CI's `npm
     ci` will fail, which rules out Approve. A flag saying CI's npm could not be determined, or that
     the repo uses workspaces, means running `npm ci --dry-run` with CI's npm by hand before an
     Approve.
   - **What settles a flag.** Every flag rules out Approve until it is settled, and nothing the
     publisher says about the release, such as its release notes, settles one:
     - A hash that is missing or doesn't match, and a release that has been withdrawn, are settled
       only by a corrected lockfile: the registry's own hash, or a release still offered.
     - `altered-entry`, `added-entry`, `resolved-host` and `source` are settled only once the
       entry's hash and URL match the registry's for that version, checked by hand, because the
       script compares those only for a changed version. A package new to the tree also needs what
       it runs on install and on import read.
     - `release` for the old version alone means the script skipped the new one, so it is settled by
       making step 1's checks on the new one by hand.
     - A flag about whether the release fits this repo, such as `engines`, `python`, `parents`,
       `tree`, `install` or `advisories`, is settled by its effect here.
     - `unchecked` is settled by making by hand the check its message names, as step 2 does for a
       whole lockfile.
     - `age` alone is settled by the release reaching the age the flag names, or by the reading
       below.
     - Any other, such as a changed publisher or a new install script, is settled by reading
       everything the release changed in the files that install, which on PyPI is the locked wheel
       where there is one, and finding nothing harmful. When there is too much to read in full, or
       part can't be read, it stays unsettled, and the report gives its size.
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
   - **CI.** The check neither builds nor tests. Read the PR's check results (`gh pr checks <n> -R
     <owner>/<repo>`). A failing check rules out Approve. So does a pending one until it finishes,
     and a skipped one until you can say why it doesn't matter to this update, which the "Looks
     Good" list then says.
   - **Tests CI may not have run.** Nothing in this review installs a dependency update's head or
     runs its tests on this machine, until its checks have passed and the user has chosen to go on
     with it. Installing a release, or importing it in a test, runs its code here with the user's
     credentials, which is the attack this step exists to catch. When you cannot tell from the
     checks whether the tests ran against the new version, name that gap in the "Looks Good" list,
     and the verdict is never Approve. The user can run the tests where they choose.

4. **Report in Step 4's format.** A flag that survives step 3 is a finding, graded by
   Severity in `~/.agents/skills/review-code/shared-rules.md`. Anchor it on the
   lockfile line of that entry's `version`, which is in the diff. A clean run is the evidence for
   an Approve. For this path, "Looks Good" may be a short list rather than one sentence: one item
   per check that ran, with what it found, so a reader can see what the Approve rests on.
