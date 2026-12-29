# claude

Claude Code, installed by `Brewfile` and configured from `config/`, where `link.bash` links the
global `CLAUDE.md`, `settings.json` and the subagent definitions into `~/.claude/`. The skills and
standards every session loads come from `tools/agents/config/` instead.

## Starting a session

`cc` starts Claude Code with this machine's permission mode, and `ccc` continues the last session.
Both run `cc.bash`, whose header says what it passes. On the work laptop each start first runs
`auth`, which logs in to any work tool whose credentials have expired, except a start with
`--unattended`, where nobody is there to finish a login. A caller can pass its own
`--permission-mode`; the header says how `cc.bash` treats it.

A repo whose work reaches into another repo names that repo in its own `CLAUDE.md` or `AGENTS.md`,
which every session in any of its checkouts reads, however it was started.

## The status line

`settings.json` runs `statusline.py` by its path in this repo. It shows the location and git state
on the left, and the model, the context used and the subscription's 5-hour and 7-day limits on the
right. When session logs are not being saved, a red warning comes first. `CONTRIBUTING.md` says how
to try a change to it by hand.

## Saved session logs

Claude Code deletes a session's logs once it has gone unused for `cleanupPeriodDays`, a setting in
`settings.json`. `session_logs.py` copies every file under `~/.claude/projects/` to
`~/.local/share/claude-sessions/` first: transcripts, subagents' transcripts, tool output and each
project's memory files. A file has the same path below both folders, such as
`<project>/<session ID>.jsonl`, so an analysis of past sessions reads only the saved folder. Saving
began on 2026-12-29, so sessions Claude Code had already deleted by then are not there.

A save starts when a turn finishes and when a session starts or ends, from hooks in `settings.json`,
and the status line starts one when the last is old. Nothing is removed from the saved folder. When
a file is rewritten rather than added to, the older version stays beside it as
`<name>.before-<time>`, which `*.jsonl` does not match. Only `*.meta.json` and memory files are
replaced without keeping the older version.

`tools/claude/session_logs.py` prints how the last save went and why any log was not saved. With
`--save` it saves first, which shows the error when saves cannot run. The status line shows:

- `logs not saved since <day>` or `logs never saved`: no save has finished lately.
- `<n> logs unsaved since <day>`: saves run, but have not saved these logs for two days or more.
- `<n> log folders unreadable`: a folder under `~/.claude/projects/` could not be read, or holds
  something that cannot be copied, such as a link to another folder.
- `logs written outside ~/.claude/projects`: this session's log is not in the folder that is
  saved.
- `log check failed`: the check could not run, or could not write to `~/.local/state/claude/`.

A log that is never saved is lost when Claude Code deletes it, and its warning goes with it.

## Moving sessions to Vertex AI

On the work laptop, every session `cc.bash` starts can use Vertex AI instead of the subscription,
so work can go on when the subscription's usage limit is reached. That needs
`PRIVATE_VERTEX_PROJECT` in `private.env`. A session started another way, or without it, has no
Vertex AI project and fails while sessions are on Vertex AI.
`CLAUDE_CODE_USE_VERTEX` in the `env` block of `settings.json` is the switch: `"1"` means Vertex AI
and `""` the subscription. Claude Code reloads the file in every running session, so they all move
together, from their next prompt.

`provider_switch.py` keeps which one sessions should use in `~/.local/state/claude/provider.json`,
with the time they move back from Vertex AI. Two things move sessions there on their own:

- **The status line,** when the 5-hour or weekly window it reports reaches 100%, until that window
  resets.
- **The `StopFailure` hook in `settings.json`,** when a turn fails with error `rate_limit`, whatever
  Claude Code's wording. The next prompt then goes to Vertex AI. A wording in `LIMIT_MESSAGES` keeps
  them there until that window resets, or for the window's full length when no reset time is
  recorded. Any other wording keeps them there until the latest reset of a window the status line
  last reported at 100%, or for `UNRECOGNISED_LIMIT_S` when there is none. A session already on
  Vertex AI, such as one `cc-vertex` started, moves nothing, because its 429 comes from Vertex AI
  itself.

Wording the switch doesn't know, from a subscription session's rate limit, is kept with when it was
seen, until newer unknown wording replaces it. `cc-switch` shows it until `LIMIT_MESSAGES` gains it,
so it can be added there.

While sessions are on Vertex AI, a used-up window that a status line reports and that resets after
their stay ends extends the stay to that reset. A session running on Vertex AI from its start
reports no usage windows, so this needs a session whose status line still shows the window. The
status line applies the state to `settings.json` on every refresh, moves sessions back once the
time passes, and shows `Vertex AI until <time>` meanwhile. Run `! cc-switch` in a session to see
which one they use, `! cc-switch vertex` to move them until the 5-hour limit resets, or
`! cc-switch subscription` to move them back. Moved back while a limit is still used up, they stay
on the subscription until it resets, with neither trigger moving them, and the status line shows
`subscription until <time>`.

A session `cc.bash` starts in a repo listed in `PRIVATE_VERTEX_ONLY_REPOS` always runs on Vertex AI,
because of the data it can reach. `cc.bash` finds the repo from the origin remote of the folder the
session starts in, so every checkout, worktree and clone of it counts, and gives the session the
same `--settings` `cc-vertex` uses. So these sessions follow neither the switch nor `cc-switch`. A
session started another way, such as a plain `claude`, or one started in another repo that reads
the listed repo's files, is not held. hub's investigations are held only on a device whose
`hub.toml` sets `[investigation] launcher` to `cc.bash`, as the work laptop's does. With Claude Code
2.1.332, on 2026-11-27, a `--settings` value beat the user settings file's at start, and beat a
project settings file's after that file was rewritten mid-session.

On the work laptop, `cc.bash` refuses to start, saying why on stderr and in a notification, while
the key is unset, when an entry is not `owner/name`, when a listed repo has no
`PRIVATE_VERTEX_PROJECT`, when a caller passes its own `--settings`, which would replace this one,
or when `--unattended` and `--permission-mode` are passed together. A shell or tmux server started
before the key was added keeps its old `PRIVATE_*` variables, and a session started from it refuses
until it gets the key: open a new terminal, or run `tmux set-environment -g` for the tmux server
whose windows hub opens.

`cc-vertex` starts a single session that stays on Vertex AI whatever the switch says. A commit
must never hold the switch at `"1"`, since personal Macs have no Vertex AI project.
`tests/test_settings.py` fails when the last commit holds it, so it catches one on the next check
run after the commit, not before.
