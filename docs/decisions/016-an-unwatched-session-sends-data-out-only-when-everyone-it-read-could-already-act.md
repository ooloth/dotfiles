---
number: 016
status: proposed
date: 2026-11-27
amended: 2026-11-29
---

# 016 — An unwatched session sends data out only when everyone it read could already act

## Forced by

The Musts on agent sessions in `tools/agents/config/standards/security.md` say each action outside
the text authors' permissions waits for a person who wrote none of the untrusted text, and that a
session which can read private data sends nothing out while untrusted text is in its context unless
a person approves each send. Two kinds of session run with nobody watching and send data out with
no such approval:

- `factory-ticket-to-pr` reads a ticket and its comments, then pushes, opens a draft PR and
  comments, and its Authority section says "No pauses for approval".
- Sessions `cc.bash --unattended` starts, such as the ones `monitor-prs` opens for PR feedback,
  run in auto mode, where "the classifier is the only guard that runs" against a push the text
  steered.

#338 tracks the gap and leaves open how a person approves an unwatched session's outbound action.
The Musts bind only when someone outside the organisation could have written the text, so most runs
are unaffected: the text is mine, or a colleague's on a work repository. They bind when a stranger
comments on one of my public repositories, when a session fetches a web page, or when text I or a
colleague wrote quotes a stranger's.

## Decision

Before an unwatched session starts, its launcher lists the authors of everything it hands the
session: the ticket and every comment, or the pull request, its reviews and their threads. Each
author whose GitHub `author_association` is `OWNER`, `MEMBER` or `COLLABORATOR` counts as inside.

- **Every author inside, and the session cannot fetch web pages:** the run sends data out as it does
  today.
- **Any author outside, or a fetch allowed:** the run is draft-only. It commits on its own branch
  and writes each comment, review reply and PR body to a file, but pushes and posts nothing. Its
  tab or window stays open with the drafts listed, and I approve each send there, as `monitor-prs`
  already leaves prepared feedback in an open tab (decision 010).

The launcher records which mode it chose and why in the run's first output, so a reader can tell
afterwards whether a run could have sent anything.

## Rejected

- **Every unwatched session is draft-only.** The strongest case for it: it is the simplest rule, it
  needs no author lookup that could be wrong, and it holds even for text the lookup cannot see,
  such as a linked page. It is rejected because it stops every factory run before its push,
  including the common case where only I wrote the ticket, which removes the factory's point. It
  reverses if the author lookup proves unreliable, such as a run that sent data out after reading
  text the lookup missed.
- **The auto-mode classifier as the guard, with the Must amended to accept it.** The strongest case
  for it: it already runs on every action, costs nothing more, and blocks most steered actions. It
  is rejected because a classifier that is wrong is wrong silently: nothing records the action it
  allowed, and the Must exists for exactly that failure. I chose to keep the Must when the review
  raised this. It reverses if the classifier gains a recorded, testable guarantee for actions
  steered by text the session read.
- **Not yet.** The gap is real only for strangers' text on public repositories, which is rare today.
  It is rejected because the factory and `monitor-prs` both run on public repositories, and a single
  steered push to a public repository cannot be taken back.

## Consequences

- `factory-ticket-to-pr`'s Authority section and `cc.bash`'s comment on what guards an unwatched
  session change to describe the two modes.
- The author lookup reads GitHub's API before the run starts. A lookup that fails counts as an
  author outside, so the run is draft-only rather than unguarded.
- An unwatched session in the sending mode holds no web-fetch permission.

## Addendum (2026-11-29) — gaps from the security.md refinement

The refined Musts count three more inputs as untrusted, and the author lookup above does not yet
see them:

- Text an owner, member or collaborator wrote that quotes or carries outside text, such as a ticket
  comment pasting a stranger's issue, counts as written by the stranger. The lookup counts it as
  inside.
- Text a model wrote while untrusted text was in its context, such as a factory run record a
  planning session wrote with a ticket in context (decision 014), counts as untrusted. The lookup
  never lists it.
- `COLLABORATOR` includes outside collaborators, who are not the organisation's own people.

Turning off web fetch also leaves one outbound path in the sending mode: an image in rendered
markdown, in a PR body or comment the session posts, is a web request when a reader's browser loads
it. Whether the launcher handles each of these, or treats such runs as draft-only, is open with
#338.

## Addendum (2026-12-15) — monitor-prs archived

`monitor-prs` was archived in [#352](https://github.com/ooloth/dotfiles/issues/352). The examples
above that name it describe the repo when this was decided. The factory still runs on public
repositories, so the reasoning stands without it.

## Addendum (2026-12-15) — allow rules approve pushes before the classifier

The Forced by section quotes `cc.bash` saying the classifier is the only guard on a push the text
steered. That understated the gap. `tools/claude/config/settings.json` allows `git push`,
`gh pr comment` and similar commands, and Claude Code approves an action an allow rule matches
before the classifier sees it
([permission modes](https://code.claude.com/docs/en/permission-modes), read 2026-12-15). So an
unwatched session's ordinary push or comment passes no check at all, and the decision above has to
cover those allow rules too.
