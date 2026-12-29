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

Claude Code deletes a session's logs once it has gone unused for
[`cleanupPeriodDays`](https://code.claude.com/docs/en/settings-reference#cleanupperioddays), a
setting in `settings.json`. `session_logs.py` copies every file under `~/.claude/projects/` to
`~/.local/share/claude-sessions/` first: transcripts, subagents' transcripts, tool output and each
project's memory files. A linked folder is not followed. Claude Code's own folder is only read, and
no log is ever removed from the saved one. Saving starts on each Mac when it first gets this script,
so a session deleted there before then is not in its saved folder.

A file has the same path below both folders, such as `<project>/<session ID>.jsonl`, so an analysis
of past sessions reads only the saved folder. Claude Code moves a session to another project folder
when it enters or leaves a worktree, and the saved folder then holds it in both. So count each
session ID, and each file under it, once, and read the copy with the largest transcript.

A file that is emptied or cut short keeps its fuller saved copy. When a file is rewritten, the older
version stays beside it as `<name>.before-<time>`, which `*.jsonl` does not match, except
`*.meta.json` and memory files, which are replaced. A secret that reached a session has to be
deleted from `~/.claude/projects/` first and then from every saved copy, `.before-` files included,
because the next save copies a live file again.

[Decision 023][d023] says why every session is kept, [025][d025] why the logs are copied, and
[024][d024] what starts the saves. On the Mac mini, exclude both folders from Backblaze, because
session logs stay on the Mac that made them.

A save starts when a turn finishes and when a session starts or ends, from hooks in `settings.json`,
and the status line requests one when the last is five minutes old. `tools/claude/session_logs.py`
prints how the last save went, what was lost and recent errors. With `--save` it saves first, and
exits 1 when anything could not be saved or another save ran the whole time. Only terminal sessions
have a status line. It shows the most serious of these, and how many more apply:

- `log check failed: <reason>`: the check could not run, a save could not be requested, or Claude
  Code did not say where this session's log is.
- `logs not saved since <day>` or `no record of logs being saved`: three saves in a row were
  requested and none finished.
- `logs written outside ~/.claude/projects`: this session's log is not saved, such as when
  [`CLAUDE_CONFIG_DIR`](https://code.claude.com/docs/en/env-vars) names another folder.
- `<n> logs unsaved since <day>`: saves run, but have not saved these logs for two days or more.
- `<n> log paths unreadable`: something under `~/.claude/projects/` could not be read.

A log deleted before its latest content was saved is lost. Its warning stops then, and
`session_logs.py` lists the newest 50.

[d023]: https://github.com/ooloth/dotfiles/blob/main/docs/decisions/023-every-claude-code-sessions-logs-are-kept-not-only-those-that-ran-a-review.md
[d024]: https://github.com/ooloth/dotfiles/blob/main/docs/decisions/024-claude-codes-own-hooks-and-status-line-start-the-saving-of-session-logs.md
[d025]: https://github.com/ooloth/dotfiles/blob/main/docs/decisions/025-session-logs-are-kept-as-copies-outside-claude-codes-own-folder.md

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
