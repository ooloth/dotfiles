---
number: 023
status: accepted
date: 2026-12-29
---

# 023 — Every Claude Code session's logs are kept, not only those that ran a review

## Forced by

- Claude Code deletes a session's transcript, its subagents' transcripts and its tool output about
  30 days after the session was last used, and shows nothing when it does. Work on what reviews
  cost and find rests on those logs ([#451](https://github.com/ooloth/dotfiles/issues/451)).
- A log nobody kept cannot be recovered, and which past sessions a later question needs is known
  only when the question is asked.
- On one Mac, sessions that ran a review were 1.8 of 4.0 GB of logs (measured 2026-12-29).

## Decision

Every session's logs are copied, on the Mac that made them, to a folder Claude Code never deletes
from. No rule decides which sessions are worth keeping, so none can leave one out by mistake.

This closes nothing that is costly to reopen: keeping fewer sessions later means deleting copies.
The other direction cannot be reopened, because the sessions left out would be gone.

## Rejected

- **Only sessions that ran a review.** Its strongest case: it takes half the space, and reviews are
  what has been analysed so far. Rejected because it needs a rule that recognises a review, and a
  session the rule misses is lost without any sign. Reverses if the logs outgrow the disk of a Mac
  that has to keep them.
- **Raising Claude Code's own retention period.** Its strongest case: it is one setting and copies
  nothing. Rejected because the logs then have no second copy, so one that Claude Code empties or
  deletes early is lost. Reverses if Claude Code gains a way to move old sessions out of its folder.
- **Not yet, copying logs by hand when an analysis needs them.** Rejected because by then the
  sessions it needs may already be deleted. Reverses if Claude Code stops deleting them.

## Risk

The logs hold whatever sessions read, including work data and any secret that reached a session, and
they now last longer than 30 days. How long is open in
[#460](https://github.com/ooloth/dotfiles/issues/460). Until it is answered nothing is removed, and
one Mac adds about 3.9 GB in 30 days (measured 2026-12-29).

## Revisit when

A Mac runs short of disk because of the saved logs, or an employer limits how long session logs may
be kept.

## Also update

- [x] #451's open question on which sessions are kept
- [x] #460 holds how long they are kept and whether they leave the Mac
