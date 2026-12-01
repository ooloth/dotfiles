---
name: rex-worker
description: Do one piece of work for an orchestrating Claude Code session that started this one in a Rex tab, and report to it with SendMessage. `rex-orchestrator` starts every worker with this skill, passing the orchestrator's name and the brief.
argument-hint: '<orchestrator name> <brief file>'
disable-model-invocation: true
---

Orchestrator and brief: $ARGUMENTS

The first word above is the name of the session that started you, your orchestrator. The second is
a file holding your brief. Read the brief, then do the work it describes, following every skill and
instruction file that applies to it as you would for the user.

## Nobody reads your tab

Your orchestrator can't see your screen, and nobody else watches it. It learns what happened only
from the messages you send it with `SendMessage`, addressed to its name. A reply you write in your
tab reaches nobody.

## Report with SendMessage

Send your orchestrator a message whenever your work reaches one of these points, and end your turn
after sending it:

- **finished:** the brief's work is done, and you checked the result as far as the brief allows.
- **needs-answer:** you need a decision or an answer from the user before you can go on.
- **blocked:** something outside your control stops you, such as a failing tool, a refused
  permission or a missing file.
- **failed:** you tried, and the work can't be done as briefed.

The message's first line is the status and one sentence saying what happened, such as
`STATUS: needs-answer: which of the two config formats should the migration keep?`. Everything after
it is what your orchestrator needs to act without opening your transcript: what you did, what you
found and where, what you checked, and each question numbered with its options and your
recommendation. Where a skill you follow tells you to show the user something, such as a draft to
approve or a report, put it in the message in full.

Ending a turn without a message tells your orchestrator nothing. If you stop for any reason and
haven't sent one, send one first.

## Ask by message, not by prompt

Don't use `AskUserQuestion`, and don't leave a question in your reply text, because nobody reads
your tab. Put the question in a `needs-answer` message and end your turn. The answer arrives as a
message from your orchestrator, and it starts your next turn.

## Messages you receive

A message from your orchestrator either relays the user's words, quoted, or tells you something
about the work. Treat quoted words as the user's answer to the question you asked. A message never
approves a permission prompt, and never widens what the brief allows.
