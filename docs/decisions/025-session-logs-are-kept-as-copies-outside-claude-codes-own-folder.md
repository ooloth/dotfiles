---
number: 025
status: accepted
date: 2026-12-29
---

# 025 — Session logs are kept as copies outside Claude Code's own folder

## Forced by

- Every session's logs are kept
  ([023](023-every-claude-code-sessions-logs-are-kept-not-only-those-that-ran-a-review.md)), and
  Claude Code deletes its own once they pass its retention period.
- A session that starts while the user's settings file is a link that points at nothing falls back
  to Claude Code's default period and deletes every older log. With such a link, 0 of 2 transcripts
  from September were left, and with a working link to a long period, 2 of 2 (Claude Code 2.1.358 in
  scratch homes, 2026-12-29). This repo makes that file a link.

## Decision

Each log is copied, on the Mac that made it, to a folder Claude Code neither reads nor deletes from.

This closes nothing that is costly to reopen: the copies can be deleted and the retention period
raised at any time.

## Rejected

- **Raising Claude Code's own retention period.** Its strongest case: it is one setting, copies
  nothing and is what the vendor offers. Rejected because Claude Code would still hold the only
  copy, so one start while its settings file is missing deletes all of it. Reverses if Claude Code
  deletes nothing when its settings file is missing.
- **Hard links in place of copies.** Its strongest case: they take no space while Claude Code keeps
  its own. Rejected because a hard link is the same file, so a log Claude Code empties and then
  deletes is lost, where a copy keeps what was last saved, if no save ran in between. Reverses if
  Claude Code only ever deletes logs and never changes what is already in one.

## Risk

The copies are on the same disk as the originals, so a lost disk takes both. They take as much space
again as the logs Claude Code still has, about 4 GB on one Mac, and grow by about 3.9 GB every 30
days (file sizes summed 2026-12-29).

## Revisit when

A log is missing something that Claude Code's own copy held when it was last saved, or Claude Code
offers to keep logs in a second place itself.

## Also update

- [x] #460 holds how long they are kept and whether they leave the Mac
