# agents

Config shared by every coding agent, rather than owned by one of them.

Not a tool — nothing here installs a binary. `tools/claude/`, `tools/codex/`,
`tools/gemini/` and `tools/pi/` each install and configure their own harness;
this folder holds what they all read. Amp reads it too, in an orb, where
`tools/amp/workspace-resume.bash` links `~/.agents/skills` and
`~/.agents/standards` into it.

`config/standards/` is linked to both `~/.claude/standards` and
`~/.agents/standards`, so any harness can load it.

`config/skills/` is linked to both `~/.claude/skills` and
`~/.agents/skills`, so any harness can load it. Third-party skills land in it too. The ones
`.gitignore` lists stay out of the repo, and Rex's `rex` stub, which `rex skill setup` writes, is
tracked.

`check-skills.py` checks every skill in `config/skills/` that git does not ignore against
`docs/invariants/skills.md`, from `scripts/checks/linting.bash`. `check-skill-rules.py` checks that
every allow rule in `tools/claude/config/settings.json` for a skill script matches the command every
skill writes for it. Their tests are in `tests/`.
`tests/test_standards_coverage.py` is a check of its own, which `scripts/checks/linting.bash` also
runs: it compares the standards files with `scan-standards`' themes and `review-code`'s reviewers,
and checks that `review-code`'s steps still point to the files they need.
