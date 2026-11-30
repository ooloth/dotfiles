---
name: use-orca
description: Orca gotchas, and which of Orca's own skills to load for each job. Read before every orca command, and whenever a session inside Orca (ORCA_AGENT_SESSION_ID set) is about to use a browser, start workers, create a worktree or show a draft for approval. Re-invoke each time.
allowed-tools: [Bash, Read]
---

Orca's own skills hold the commands. This skill holds what they don't say about this setup.

## Load Orca's skill for the job

- **Worktrees, terminals, handing work to another agent, automations, Orca's browser:** the
  `orca-cli` skill.
- **Workers whose results come back to you:** the `orchestration` skill.

`tools/orca/update.bash` installs both on every `u`, from the Orca build on the Mac. If either is
missing, `orca skills get orca-cli` or `orca skills get orchestration` prints the same guide.

Inside Orca, these win over the tools the global `CLAUDE.md` names for the same job, as its
"In Orca" section lists.

## Show drafts unfenced

Orca's chat renders Markdown tables, but nothing inside a code fence. Show a draft for approval as
plain Markdown copied from the file you will post from, so its tables are readable, and post that
file unchanged once it is approved.

## Opening a new session

The review handoff and the factory's build stage pick tmux or Rex, and Orca sets neither `TMUX` nor
`REX_SESSION`. Until ooloth/dotfiles#342 gives them an Orca path, follow the global `CLAUDE.md` for
that case: open nothing and give the user the command to run.
