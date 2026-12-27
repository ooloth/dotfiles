# Skills

Facts about the shared skills in `tools/agents/config/skills/`, which `~/.claude/skills` and
`~/.agents/skills` both link to, so every agent session on the machine reads the same files.

- No file in a shared skill names a fixed path in a shared temp directory, such as
  `/tmp/changes.patch`. Two sessions running the same skill at once would read and write the same
  file, so one could stage the other's hunks or post the other's PR body. A skill that needs a
  scratch file gets a new directory from `mktemp -d` each time and uses the path it prints. The
  session scratchpad is not an alternative, because only Claude Code has one.
  `tools/agents/check-skills.py` checks every file in every skill that git does not ignore, from
  `scripts/checks/linting.bash`. The third-party skills in `skills/synced/`, and the ones
  `tools/orca/update.bash` installs from the Orca build, are gitignored, so it does not check them.
- A script in a shared skill that opens a Claude Code tab passes `--unattended` to the Rex launcher,
  so the session starts in auto mode, never in bypass mode, whatever the machine. Nobody watches a
  session a script starts, and it reads text other people wrote. A tab an agent opens from a skill's
  instructions while the user is at the keyboard needs no flag. `tools/agents/check-skills.py`
  fails a `.py`, `.bash` or `.sh` file, other than a `test_*` file, that names `claude-tab.bash`
  with no `--unattended` outside a comment.
- Only the `create-pr` skill opens a PR. It writes the description with `write-pr-description`,
  opens the draft and links it on its Jira, Linear or Monday ticket, and an instruction file that
  opens a PR itself skips all three. No other file in a skill, and no file in `tools/claude/config/`
  (`CLAUDE.md`, the agents and the routines), runs `gh pr create` or sends a body to the `pulls`
  endpoint with `gh api`, as `create-pr` does. `use-gh/SKILL.md` may name `gh pr create`, because
  it only lists the commands that take `--body-file`.
  `tools/agents/check-skills.py` checks every file git does not ignore in both places, from
  `scripts/checks/linting.bash`.
- A skill whose frontmatter has no `context: fork` keeps the session that loads it on Opus at `high`
  effort or above: it sets `model:` only to the alias `opus` or to `inherit`, and `effort:` only to
  `high`, `xhigh` or `max`. Without `context: fork`, both apply to that session for the rest of the
  turn ([skills frontmatter reference](https://code.claude.com/docs/en/skills), read 2026-11-06), so
  a cheaper model or a lower effort would do the rest of the turn's work. A pin of `high` still
  lowers a session running at `xhigh` or `max` for that turn; the floor is `high`, not the session's
  own level. Both end with the turn, so a skill that ends its turn to wait for its agents does the
  rest of its work at the session's own effort. A skill that needs its effort to the end waits for
  its agents within the turn, as `review-code` does. A skill that wants a cheaper model for
  mechanical work names it for the subagent it launches. `tools/agents/check-skills.py` checks the
  frontmatter of every `skills/<name>/SKILL.md` that git does not ignore, from
  `scripts/checks/linting.bash`. It does not check the gitignored third-party skills, which
  `.gitignore` lists, or the project skills in `.claude/skills/`.
- A skill script that an allow rule in `tools/claude/config/settings.json` lets run without a
  prompt is written as the command the rule matches,
  `uv run ~/.claude/skills/<skill>/scripts/<file>`, in every skill's Markdown file, and the rule
  names the same `~` path. Claude Code matches a Bash
  rule against the command's text, not the file it runs
  ([permissions](https://code.claude.com/docs/en/permissions), read 2026-11-26), and documents `~/`
  anchoring only for path rules. An agent expands `<skill-base-dir>` to the skill's absolute folder,
  such as `/Users/<user>/.claude/skills/<skill>`, which a `~` rule does not match, so the rule does
  not approve the command: a prompt in manual mode, the classifier's judgement in auto mode. A rule
  written with that absolute path matches only where the home folder has the same path.
  `tools/agents/check-skill-rules.py` fails a Bash allow rule naming a skill script that is not
  written this way, and any skill that writes the script's command another way, from
  `scripts/checks/linting.bash`.
- Every path to a shared skill's or standard's file, written as `~/.claude/…` or `~/.agents/…` in a
  skill or in `tools/claude/config/`, names a file or folder in this repo. An agent sent to a
  missing file skips the step or guesses at it. A placeholder such as `<file>.md` and anything under
  `@archive/` are exempt. `tools/agents/check-skills.py` checks this from
  `scripts/checks/linting.bash`.
- Every claim in `tools/agents/config/standards/`, except those in `prioritization.md`, has exactly
  one `review-code` reviewer that grades it, so none goes unchecked and no claim is graded twice.
  One reviewer owns each file and grades every claim in it but those the list gives to another. The
  list of reviewers in that skill's `SKILL.md` says which.
  `tools/agents/tests/test_standards_coverage.py` compares the list, the claims the reviewers' files
  quote and the standards. It can't tell whether a reviewer starts on every change its standards
  cover. `prioritization.md` has no reviewer because it governs rankings of work, which a diff
  rarely holds.
- A standing `review-code` reviewer is added only when it replaces one, or when a replay shows that
  no existing reviewer can find what it finds. Any other new question goes into the file of the
  reviewer whose question covers it. Each reviewer reads the change again, so each one added costs
  every later review it starts on. `tools/agents/tests/test_standards_coverage.py` holds the most
  reviewers the list may have, and the commit that raises it names the replay.
