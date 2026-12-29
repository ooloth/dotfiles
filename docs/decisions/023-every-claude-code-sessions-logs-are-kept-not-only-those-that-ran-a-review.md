---
number: 023
status: accepted
date: 2026-12-29
---

# 023 — Every Claude Code session's logs are kept, not only those that ran a review

## Forced by

- Claude Code deletes a session's transcript, its subagents' transcripts and its tool output once
  the session has gone unused for its retention period, and shows nothing when it does ([settings
  reference](https://code.claude.com/docs/en/settings-reference), read 2026-12-29). Work on what
  reviews cost and find rests on those logs ([#451](https://github.com/ooloth/dotfiles/issues/451)).
- A log nobody kept cannot be recovered, and which past sessions a later question needs is known
  only when the question is asked.
- On one Mac, sessions that ran a review were 1.8 of the 4.0 GB of logs in the live folder, which
  holds 30 days (file sizes summed 2026-12-29).

## Decision

Every session's logs are kept. No rule decides which sessions are worth keeping, so none can leave
one out by mistake.

This closes nothing that is costly to reopen: keeping fewer sessions later means deleting copies.
The other direction cannot be reopened, because the sessions left out would be gone.

## Rejected

- **Only sessions that ran a review.** Its strongest case: it takes half the space, and reviews are
  what has been analysed so far. Rejected because it needs a rule that recognises a review, and a
  session the rule misses is lost without any sign. Reverses if the logs outgrow the disk of a Mac
  that has to keep them.
- **Not yet, keeping logs by hand when an analysis needs them.** Rejected because by then the
  sessions it needs may already be deleted. Reverses if Claude Code stops deleting them.

## Risk

The logs hold whatever sessions read, including work data and any secret that reached a session, and
they outlast Claude Code's own copies. This decision sets no limit on how long, so without another
one they are never removed.

## Revisit when

A Mac runs short of disk because of the saved logs, or an employer limits how long session logs may
be kept.

## Also update

- [x] #460 holds how long they are kept and whether they leave the Mac
