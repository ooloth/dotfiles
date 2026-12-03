---
updated: 2026-12-03
update_when: a laptop is audited, the cleanup dry run runs cleanly, or `u` gains a cleanup step
decays: fast
status: open
---

# Should `u` uninstall brew packages that no Brewfile declares?

## Why it matters

Deleting a `tools/{name}/` folder leaves its formula or cask installed, because `u` only installs
and upgrades. Each laptop therefore drifts from what the repo declares, and nothing reports the
drift. Turning on automatic removal without checking first has the opposite risk: it uninstalls
something a laptop depends on but no Brewfile declares, such as a package installed by hand or a
dependency another tool calls at runtime. That breakage would show up later, far from the
cleanup that caused it, and would be hard to trace back.

## What would settle it

An audit of each laptop (home and work), listing every installed package that no Brewfile
declares and recording, for each one, whether it should be declared, uninstalled, or kept
deliberately undeclared. The audit needs `brew bundle cleanup` (without `--force`, which only
reports) to run cleanly first. On the work laptop it now does (see Findings); the home laptop is
not yet measured.

## Resolves into

A decision record in `../decisions/` on whether `tools/homebrew/update.bash` removes undeclared
packages, reports them, or does neither. If it removes them, the "Deprecating a Tool" and
"Replacing a Brew Package" steps in `tools/README.md` and step 6 of
`.claude/skills/add-tool/SKILL.md` stop needing a manual `brew uninstall`.

## Source

Raised on 2026-10-01 while adding `tools/prek/`. The approach relied on deleting a tool folder
being enough to remove a brew tool, as `tools/README.md` claimed. That claim was false, and the
README now says to run `brew uninstall`. The maintainer said they want to audit each laptop for
things that would disappear but shouldn't before adding automatic cleanup.

## Options

- **Do nothing (current).** Removing a tool takes a documented manual `brew uninstall`. Nothing
  is ever removed by surprise. The cost is invisible drift, plus every removal depending on
  someone remembering the step.
- **Report only.** `u` runs `brew bundle cleanup` without `--force` and prints what is installed
  but undeclared. It never removes anything, but it makes drift visible on every run. The cost is
  noise until each laptop's undeclared list is resolved, and the dry run has to run cleanly on
  each laptop first.
- **Remove automatically.** `u` runs `brew bundle cleanup --force`. The Brewfiles become the
  complete truth, and deleting a folder is enough. The cost is that anything installed by hand is
  deleted on the next `u`. That is only safe once both audits are done.
- **Report now, remove after the audits.** This is the order the maintainer described.

## Findings

Nothing here is settled until it graduates into a decision record.

- *Sourced:* `tools/homebrew/update.bash` runs `generate-brewfile.bash`, `brew update`,
  `brew trust --taps` on every tapped tap, `brew bundle`, `brew upgrade`, `brew autoremove` and
  `brew cleanup`. None of these uninstalls a package that has dropped out of `Brewfile.generated`.
  `brew autoremove` only removes dependencies that nothing installed needs any more.
- *Sourced:* `features/setup/setup.zsh` installs Homebrew but never runs `brew bundle`. On a new
  machine, Brewfile packages first arrive on the first `u`.
- *Measured (2026-10-01, work laptop):* `brew bundle cleanup
  --file=tools/homebrew/Brewfile.generated`
  printed a circular-dependency warning for `libtiff` and `webp`, then exited with
  `Error: No available formula with the name "spacelift-io/spacelift/spacectl"` without listing
  anything.
- *Measured (2026-10-03, Air):* `postgresql@14` was installed on request on 2026-02-27 and stayed
  linked after `tools/postgresql/Brewfile`'s `postgresql` alias moved to `postgresql@18`. `brew
  bundle` installed @18 but could not link it ("postgresql@18 was installed but not linked because
  postgresql@14 is already linked"), so `psql` ran version 14 with nothing reporting it. No
  Brewfile declared @14. It was unlinked and uninstalled by hand. The same thing will happen at the
  next major version, because a versioned formula's link is not moved when the alias moves.
- *Not yet measured:* the home laptop's dry-run output.
- *Measured (2026-10-05, work laptop):* `brew upgrade` in `u` failed on two casks that no
  Brewfile declares. `cursor` was still recorded as installed after `/Applications/Cursor.app`
  was removed outside brew, so the upgrade failed with "It seems the App source
  '/Applications/Cursor.app' is not there". `brave-browser` had been updated in place by
  something running as root (unconfirmed which; Jamf and Automox are both present), so
  replacing it needed sudo, which this account lacks. Both were tried on every run because
  `tools/homebrew/shell.zsh` then set `HOMEBREW_UPGRADE_GREEDY=1`, which makes `brew upgrade`
  include casks that update themselves. Of the 20 installed casks, Brave was the only root-owned
  app. Both were uninstalled by hand. Under greedy upgrades, undeclared casks were therefore not
  only silent drift: they could make `u` fail on every run. `tools/homebrew/shell.zsh` now unsets
  `HOMEBREW_UPGRADE_GREEDY` on every Mac.
- *Measured (2026-10-19, work laptop):* `terminal-notifier`, which `hub-daemon` calls at runtime,
  was installed only as a dependency of `sql-language-server`
  (`installed_on_request: false`). Uninstalling that language server would have let the
  `brew autoremove` in `u` remove it. It is now declared in `tools/terminal-notifier/Brewfile`,
  and `brew bundle` marked it installed on request.
- *Measured (2026-10-20, work laptop):* `brew upgrade` in `u` failed on five casks, `firefox`,
  `notion`, `obsidian`, `rectangle` and `visual-studio-code`. Each app in `/Applications` was
  owned by `root:admin` and already at the version brew was upgrading to, while brew's
  `Caskroom` still recorded the older one. Replacing them needed sudo, and sudo refused `cp` and
  `touch` as root for this account, which is not in the `admin` group. `appcleaner` and `vlc`
  are also root-owned and will fail the same way at their next release. `firefox` is one of the
  five, and `tools/firefox/Brewfile` declares it only on the Air, so it is installed on the work
  laptop with no Brewfile declaring it. The other four are declared on every machine, so root
  ownership breaks greedy upgrades of declared casks too, not only undeclared ones.
- *Measured (2026-11-30, work laptop):* Homebrew removed the `tflint` formula over its BUSL
  licence (Homebrew/homebrew-core#282587), and `tools/neovim/Brewfile` switched to
  `cask "terraform-linters/tap/tflint"`. With the formula still installed, installing the cask
  exited 0 but printed "There is already a Binary at '/opt/homebrew/bin/tflint' from formula
  tflint; skipping link", so the old 0.61.0 kept running. It linked only after
  `brew uninstall --formula tflint` and `brew reinstall --cask`. Like `postgresql@14`, a package a
  Brewfile stopped declaring silently shadowed the one it declares.
- *Measured (2026-11-30, work laptop):* `brew bundle cleanup
  --file=tools/homebrew/Brewfile.generated` ran cleanly and exited 0. It listed 39 formulae, 6
  casks, 10 taps and 5 VS Code extensions to remove, and 1 broken link. The `spacectl` error from
  2026-10-01 is gone. *Reasoned:* probably because `tools/spacectl/Brewfile` now declares its tap
  and cask on work, though tap trust also changed in that time.
- *Sourced (Homebrew 7.0.17, `bundle/subcommand/cleanup.rb:159`):* `brew bundle cleanup --force`
  replaces the trust store with only the Brewfile entries marked `trusted:`. Every tap or package
  trusted any other way, by `brew trust` or by `tools/homebrew/update.bash`, stops being trusted.
  So under "Remove automatically", a third-party package stays trusted only while its Brewfile
  entry is marked `trusted:`, and any other stays untrusted until the next `u` trusts its tap
  again.
- *Measured (2026-11-30, work laptop):* the `brew autoremove` in `u` uninstalled `python@3.13`,
  which no Brewfile declares and no formula needed any more. The uv tool environments for `keyring`
  and a work CLI had been built on it, so both stopped running, and every later uv install from the
  work index failed with `Incomplete credentials`, because uv gets its token from `keyring`. Like
  `terminal-notifier`, something a tool needs at runtime was removable because Homebrew didn't know
  about the dependency. Both were reinstalled on a uv-managed Python. #355 tracks keeping `u` from
  breaking them again.
