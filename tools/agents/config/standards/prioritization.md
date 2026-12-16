# Prioritization

A ranking of work is well made when the work it puts first is the work whose delay costs the most
for the effort it takes, and when a reader who disagrees can see why each item sits where it does.
It ranks work items: tickets, untracked steps toward a goal, work in flight, PRs waiting on review,
and the findings a review or scan reports. Choosing between options for one decision belongs to
`decision-making.md`. At its maximum:

- **Safety:** no item is placed by its kind rather than by what its delay costs, nothing people rely
  on is removed before its replacement serves them, no recommended item rests on a claim nobody
  checked, and every other unchecked item is marked as unchecked.
- **Performance:** toward a goal, the order reaches the goal's first milestone in the least calendar
  time. The reader learns the next action and its reason in one read, and the investigation goes
  deepest where a wrong rank would cost the most.
- **Experience:** the reader brings what they care about and nothing else. The ranking finds the
  work, including work nobody has tracked, asks the reader what matters wherever a rank turns on
  it, and gives its reasons in plain words the reader can overrule.

## Must

**Each rank rests on a judgement of cost of delay against size, and the sentence that decided it
is shown.**
Cost of delay is what each day of waiting costs the people the work serves: the pain, slowness,
loss or harm they meet, and how often they meet it. Size is how much the item takes compared with
the other items, judged from what can be counted: the steps it needs, the systems it touches, the
people or teams who must act before it is done, and the unknowns to settle first. Waiting on people
is usually most of the calendar time work takes, so handoffs weigh more than the amount of change.
Size is never stated as hours, days or weeks, because that presents a guess as a measurement. The
rank is a judgement, not a score, because estimates of either are too rough to compute
with and a formula fails on the first list unlike the ones it was written for. The shown sentence is
what makes the judgement checkable: a reader who disagrees knows what to dispute. Size counts here
although `decision-making.md` holds that the effort to build an option is never a merit. There, the
options are competing ways to meet one set of requirements, and only one gets built. Here, every
item is meant to get done and only the order is in question: doing a small valuable one first
delivers its value sooner while delaying a large one only a little.

**Harm that is happening now is ranked by what its delay costs beside the value the other work
would deliver, never by its kind.**
A bug, an exposure, a loss or a growing expense costs something each day it waits, and so does a
capability the people the work serves do not have yet. Neither wins by category. Harm under way
outranks other work where its cost of delay is the greater, as a breached contract, an open
security exposure or data being lost usually is, however large the fix. A bug a few people work
around, or an expense that grows slowly, can rank below an opportunity whose delay costs more.
Where the comparison turns on what those people value more, the ranking asks them, as the Must on
questions for the people the work serves says.

**A ranking toward a goal is ordered by when each step can start on the path to the goal's first
milestone, and the work after that milestone follows it.**
The first milestone is the smallest state that delivers the goal's value to the people it serves
without taking anything away from them. Where nothing worth delivering comes before the ideal
state, the first milestone is the ideal state. Every step it needs carries its value, because that
value arrives only when the last of them does, so a step that delivers nothing alone, such as
creating the place a deploy lands, ranks with the milestone rather than by its own worth. Within a
path, cost of delay against size is judged for the milestone as a whole, and start order sets the
ranks of its steps. Steps that wait
longest on other people or systems start first. Work that can be written before what it depends
on exists is written alongside it. Among the rest, a step that gets something running sooner ranks
earlier, because what running shows corrects the steps after it, as the first slice in
`deployment.md` and the cheapest-to-unwind entry in `decision-making.md` describe. Attention is
part of the path's cost. Work run alongside the path delays the milestone when it takes the
attention the path's next step needs, or when it can turn into an investigation of unknown size,
even though it waits on nothing. So parallel work is recommended only where it costs the path no
attention, or where its result feeds the path. Removing the old before its replacement serves the
people who rely on it leaves a gap in which someone looks for what they used and finds nothing. So
a step that removes something sits at the latest point the path needs it, even where it could
start sooner or waits on another team, and removing it sooner is a fix, weighed as the next Must
describes. Records of what was built, documentation, and removing what the milestone replaced come
after the milestone. A ranking of a backlog with no goal ranks each item by its own cost of delay
against size.

**A fix for harm the path will end anyway is weighed against the delay it adds to the path, and
the ranking recommends one and says why.**
Some harm under way stops at the milestone regardless, such as an old system that leaks until its
users move off it. A fix applied first ends that harm sooner, and takes effort, attention or
reviewers the path would otherwise use. The ranking names the harm that runs until the milestone
and the delay the fix adds, recommends the better of the two, and gives the sentence that decided
it. A fix adds delay when it needs the people, reviewers or attention the path needs, or when it
can turn into an investigation of unknown size, even if it needs nothing else from the path. Only a
fix that costs the path none of these runs alongside it.

**A rank that turns on something only the people the work serves can weigh is put to them as a
question, with the ranks each answer would move.**
How much exposure is acceptable for a sooner result, whether a user losing a feature for a day is
worse than a cost growing for a month, and what the goal is for, are judgements the ranking cannot
make from the system. A ranking that assumes them reads as derived and moves the work in a
direction nobody chose. As many questions are asked as the ranks need, and each names the rows its
answer would move. The ranking still completes on its best answer to each, named beside the
question, so the reader's answer adjusts finished work rather than starting it.

**A cost that jumps at a date ranks by the date and by what has to happen before it.**
A renewal, an audit or a release costs little to delay until its date and a great deal after. Such
an item names its date, and ranks higher the nearer the date is and the more steps and handoffs
stand between it and done. Whether the work still fits before the date is the reader's judgement,
since it turns on calendar time the ranking cannot see.

**Ticket metadata is evidence, not a verdict.**
Priority, severity, labels, estimates and status are often defaults, stale, or set by someone
weighing different things. Where an item's metadata disagrees with its consequences, it ranks by
its consequences and the ranking names the disagreement.

**An item whose problem no longer exists has no cost of delay.**
Each item the ranking recommends or places near the top has its problem confirmed against the
current system, and so does each item that moves into that place once others are checked. One
whose problem is gone, or sits in code nothing calls, leaves the ranking and is reported as stale
with the evidence. Items further down are covered by the Should on where investigation goes.

**Work that waits on an unmade decision ranks as that decision.**
The decision takes the work's rank, and the ranking names the work it unblocks. How deeply the
decision is then derived follows `decision-making.md`. Where several decisions wait, they keep the
slots their work earns, and `decision-making.md` decides only which of them fills which slot, such
as a decision that another derives from taking the earlier slot. The decision is the choice, not
its record. A choice already made by someone with the authority to make it is not waiting, and the
work cites where it was made until its record is written.

**A ranking toward a goal includes the steps nobody has tracked.**
It compares the goal with the current state and names every step between them, tracked or not, and
ranks untracked steps beside tracked ones. Untracked steps are tracked alongside the work, and
tracking ranks ahead of the work only where someone who must act on a step cannot otherwise see
it.

## Should

**Investigation goes deepest where a wrong rank would cost the most.**
The items near the top, and any whose metadata and consequences disagree, are checked against the
system. Items further down may rank on what their tickets say, and the ranking marks them as
unchecked.

**Work in flight ranks ahead of new work of comparable cost of delay.**
Work already started loses value each day it waits: context fades, branches go stale and conflicts
build up, while nothing it was meant to deliver reaches anyone.

**Ties and unknowns are named rather than broken silently.**
Where two items cannot be separated, or a cost of delay depends on a fact nobody has, the ranking
says so and names the fact that would separate them.

**A ranking given no end goal frames one from its scope, says how, and ranks against it without
waiting.**
A scope with no end, such as a maintenance epic or a backlog, still has a purpose: the most value
delivered for the effort, soonest. The ranking states that purpose in the scope's own terms, such
as cutting the most cost of delay fastest, moving the system toward its maximum safety,
performance and experience, or acting on the high-return ideas before the speculative ones. It
names the framing first, so the reader can correct it, and does the comparing the reader would
otherwise have to do. A framed purpose has no first milestone, so each item ranks against it by its
own cost of delay against size. A ranking that stops to ask for a goal leaves that work undone.

**A ranking redone after its reader overrules a rank follows the principle the reader gave.**
Evidence the reader did not have is raised once, with the ranks it would move. The same rule is not
argued again.

## Consider

**A slice that delivers most of a large item's cost of delay can rank far above the whole.**
This holds when most of that cost comes from one part of the item.

## In scope

- Rankings of tickets, backlog items, untracked steps toward a goal, work in flight, PRs waiting
  on review, and the findings a review or scan reports
- Any report or recommendation of what to work on next

## Out of scope

- Choosing between options for one decision, and which waiting decision fills which of the slots
  their work earns: `decision-making.md`
- A project's own costs, orders and conventions, which live in its docs and take precedence where
  they settle something this file leaves open. They never override a Must here, such as ranking by
  a priority field instead of by consequences.
