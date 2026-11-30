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
   `update.bash` without registering them, and every new zsh sources its `shell.zsh`. `i` only
   lists the `install.bash` files, so a new tool's `install.bash` is run directly.
5. **Shared formulae are fine**: The same formula may appear in multiple Brewfiles when it is both a
   standalone tool and a dependency of another tool (e.g. `jq` in `tools/jq/Brewfile` and
   `tools/yazi/Brewfile`). `brew bundle` deduplicates at install time.

## Adding a New Tool

1. Duplicate and rename the `@new` template directory at the root level of `/tools`
1. Update or delete each example file
1. `u` finds each `update.bash` on its own, so nothing needs registering

## Deprecating a Tool

1. For **non-brew tools**, run `{tool}/uninstall.bash` first
2. For **brew tools**, run `brew uninstall {formula}` (or `--cask`). `u` installs
   what the Brewfiles declare but never removes anything they no longer declare.
3. Move folder to `tools/@archive` (or delete it)
