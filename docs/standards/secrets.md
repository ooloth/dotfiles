# Secrets

How commands typed in this repo's interactive shells get the secrets they need, so no secret reaches
shell history, the clipboard or a tracked file. `features/secret/README.md` explains the commands.
`warn_secret_in_history` in `tools/zsh/config/hooks.zsh` keeps a line out of `~/.zsh_history` when
it holds a literal value in one of the shapes that README lists, such as after `--api-key` or in
`JIRA_API_TOKEN=`. It is a safety net for those shapes, not a guarantee for every secret.

**Should: a command that needs a secret reads it from the login Keychain, and the secret is stored
there first.** Store it once with `secret add <name>`, which asks for the value without showing it,
so it never reaches shell history, the clipboard or a command you typed. Hand it to that one command
without putting it in the command's arguments where the tool allows: as a variable set for the
command alone, `( t="$(secret get <name>)" && TOKEN="$t" tool )`, on standard input, or in a file.
Pass it as an argument, `( t="$(secret get <name>)" && tool --token "$t" )`, only where the tool
takes it no other way. The parentheses keep `t` in a subshell, so the secret is gone when the
command ends. The Should on commands in `tools/agents/config/standards/security.md` gives the
reasons, including why a failed read stops the command. `gcloud` writes each command's arguments,
values included, to a file under `~/.config/gcloud/logs/`, so a secret passed to it as an argument
is passed with `CLOUDSDK_CORE_DISABLE_FILE_LOGGING=true` set for that command. Read 2026-11-25 in
the SDK's `LogCommand` (`lib/googlecloudsdk/calliope/base.py`, version 594.0.1) and its file handler
(`lib/googlecloudsdk/core/log.py`); Google's [properties
page](https://cloud.google.com/sdk/docs/properties) gives the variable's naming. A tool that keeps
its own credential after a one-time login, such as `codefresh auth create-context` writing
`~/.cfconfig`, is the exception for later runs, but the one-time login still reads the secret this
way. Setup docs in this repo give the `secret add` step, never an instruction to paste a value into
a command. A script an agent runs reads its secret differently: it reads it from the login Keychain
itself rather than taking it in the command, so the secret never appears in a command the agent
writes or in what the agent reads back, as
`tools/agents/config/skills/use-jira/scripts/fetch_jira_backlog.py` does. This is this repo's choice
for the commands typed in its interactive shells and the scripts its agents run. Another project may
keep its secrets in another store, such as 1Password, for reasons its own records give.
