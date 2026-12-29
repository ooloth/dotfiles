---
name: scan-harness
description: Audit the user's Claude Code agent harness for improvements — global config, project config, recent session patterns, and opportunities for better guardrails and feedback loops. Use when the user asks to improve their Claude Code setup.
model: opus
effort: high
---

## Context

Use up to 25 subagents to explore the following data sources:

1. Study the current project's documented agent harness intentions (if any), starting with every
   `CLAUDE.md` and `AGENTS.md` in the repo
2. Study the user's global Claude Code configuration in `~/.claude/` (custom skills are symlinked
   from ~/Repos/ooloth/dotfiles/tools/agents/config/skills, agents and settings from
   ~/Repos/ooloth/dotfiles/tools/claude/config/)
3. Study the project-level Claude Code configuration in `./.claude/`
4. Study the user's recent Claude Code sessions in `~/.local/share/claude-sessions/`. First run
   `~/Repos/ooloth/dotfiles/tools/claude/session_logs.py --save`, which brings it up to date and
   exits with anything but 0 when it can't. The folder holds a copy of each session, live or
   deleted, since saving began on this Mac, so choose sessions by date. When the dates asked about
   have few sessions or none, say that logs may be missing, not that nothing happened. A session
   that moved between folders is saved in each, so count each session ID, and each file under it,
   once, and read the copy with the largest transcript. Where the folder does not exist or the
   command exits with anything but 0, also use `~/.claude/projects/`, laid out the same way. The
   directory names start with `-`, so from inside either folder, glob them as `./*/*.jsonl`, or
   tools like grep read them as options. When `PRIVATE_VERTEX_ONLY_REPOS` in
   `~/Repos/ooloth/dotfiles/private.env` names any repo, some sessions can hold data only Vertex AI
   may receive. Then check that `echo "$CLAUDE_CODE_USE_VERTEX"` prints `1` before each read of a
   session, have every subagent do the same, and when it doesn't, stop reading and ask the user
5. Study the Claude Code skills docs: https://code.claude.com/docs/en/skills
6. Study the Claude Code hooks docs: https://code.claude.com/docs/en/hooks-guide
7. Study the Claude Code subagents docs: https://code.claude.com/docs/en/sub-agents
8. Study the Claude Code agent teams docs: https://code.claude.com/docs/en/agent-teams
9. Study the Claude Code /loop docs: https://code.claude.com/docs/en/scheduled-tasks

## Your task

1. Identify opportunities to improve the user's global Claude Code configuration
2. Identify opportunities to improve the current repo's project-level Claude Code configuration
3. Identify opportunities in the patterns you see across recent Claude Code sessions
4. Look for opportunities that would provide the context needed to help agents understand the intent
   of the project and make correct judgement calls
5. Look for opportunities to introduce clear guardrails helping agents validate their work
6. Test whether the harness is enough on its own: give two or three fresh agents, with no hints
   beyond the repo, a routine task (start the app and reach a signed-in screen, run the checks,
   reproduce a recent bug), and report where each got stuck
7. Focus especially on opportunities to introduce deterministic mechanisms that introduce reliable
   back pressure and a feedback loop that makes it obvious to agents what choices are correct and
   what invariants they must uphold at all times
8. Rank the findings by priority for the user to address (based on impact, cost of delay, ROI, etc)
9. Present the prioritized findings to the user, ensuring a summary table is included near the end
   of your response for clarity
10. Generate a self-contained HTML slide deck of the prioritized findings:
   - Make a new folder with `mktemp -d`, so the report leaves nothing in the repo
   - Write the report to `<folder>/scan-harness.html` — clean minimal styling, one
     slide per category plus a summary/title slide, keyboard arrow-key and click navigation between
     slides
   - `open <folder>/scan-harness.html`
11. Recommend a next action and wait for the user's response
