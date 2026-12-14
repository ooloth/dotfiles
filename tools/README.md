# Tools Directories

The @new template directory groups all the related files for a particular tool/use case.

## Architecture

```
{tool}/
├── config/                # Configuration files
├── tests/                 # test_*.py files, run by scripts/checks/tests.bash (optional)
├── Brewfile               # Homebrew formulae and casks (optional)
├── shell.zsh              # Aliases, variables and shell integration (optional)
├── link.bash              # Symlink configuration files (optional)
├── preflight.bash         # Checks update prerequisites before `u` changes anything (optional)
├── install.bash           # Installation logic that a Brewfile can't do (optional)
├── uninstall.bash         # Non-brew cleanup only (optional)
├── update.bash            # Update logic (optional)
├── utils.bash             # Shared utilities (optional)
├── {script}.py            # A script another program runs by its repo path (optional)
└── README.md              # Tool documentation (optional)
```

## Key Principles

1. **Feature Cohesion**: Everything related to a tool lives in one folder
2. **Self-Contained**: Each tool can be understood in isolation and deleted without affecting other
   tools. The exceptions are `tools/bash/` and `tools/macos/`, whose helpers other tools' scripts
   and Brewfiles load.
3. **Discoverable**: The root level of `/tools` shows all available tools
4. **Automatic integration**: `u` finds each tool's `Brewfile`, `preflight.bash`, `link.bash` and
   `update.bash` without registering them, and every new zsh sources its `shell.zsh`. `i <tool>`
   runs that tool's `install.bash`, and a bare `i` only lists them.
5. **Shared formulae are fine**: The same formula may appear in multiple Brewfiles when it is both a
   standalone tool and a dependency of another tool (e.g. `jq` in `tools/jq/Brewfile` and
   `tools/yazi/Brewfile`). `brew bundle` deduplicates at install time.

## Adding a New Tool

1. Duplicate and rename the `@new` template directory at the root level of `/tools`
1. Update or delete each example file
1. `u` finds each `update.bash` on its own, so nothing needs registering. A brew tool needs none:
   a full `u` bundles every Brewfile once, and `u <tool>` updates one tool, as `update_one_tool` in
   `features/update/tools.bash` describes

## Deprecating a Tool

1. If the tool has an `uninstall.bash`, run it first. A brew tool can have one too, for the cleanup
   brew can't do, such as packages another installer added
2. For **brew tools**, run `brew uninstall {formula}` (or `--cask`). `u` installs
   what the Brewfiles declare but never removes anything they no longer declare.
3. If `features/check/dotfiles.bash` checks for the tool with `check_tool`, remove that line, or
   `dcheck` and every full `u` fail without it
4. Move folder to `tools/@archive` (or delete it)
5. If its `link.bash` linked into a folder that only it uses and that `any_broken_symlink_dirs`
   or `repo_symlink_dirs` in `tools/bash/utils.bash` lists, open an issue to remove that folder
   from the list, and remove it once every Mac has pulled the move and run a full `u` or
   `symlinks`. `u <tool>` skips the sweep, so a Mac that ran only that still has the broken links.

## Replacing a Brew Package

When a Brewfile entry switches to a different package for the same command, such as a formula
replaced by a cask, run `brew uninstall --formula {name}` (or `--cask`) on the old package on each
Mac that has it, before the next `u` there. Otherwise the old one keeps its link in
`/opt/homebrew/bin`, and `brew bundle` installs the new one, prints `skipping link`, and still
exits 0, so `u` reports success while the old version runs.

If `u` already ran, uninstalling the old package leaves the command off PATH until the new one is
linked. A new formula is linked by the next `u`. A new cask is not, because `brew bundle` sees it
installed and leaves it alone, so run `brew reinstall --cask {cask}` after the uninstall.
