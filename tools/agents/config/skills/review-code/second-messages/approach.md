# Approach: second message

Context now means the change file this message names.

Instructions, continued:
4. Leave your saved file as it is. Run the diff command from Context to read what changed. Add the
   PR's own option to your list if it is missing, and any property Context names that binds and is
   missing, marked as taken from the change.
5. Read the unchanged files the diff calls or imports, to see existing patterns and available
   utilities.

Approach check — ask this first:
Score every option, the PR's included, against every property. Name each step between the change and
the problem it serves; a step you cannot name is a gap. Settle each score by reading, or by running
something where the rule you were given on running a PR's code allows it. A score that turns only on
an assumption nothing you can read or run settles is scored both ways: the Options table shows it as
if the assumption holds, and you rescore every cell the assumption touches, in every option's row,
as if it does not. When the winner or the verdict differs between the two, the verdict is
conditional on that assumption, as Assumptions below says, and Decided by gives both outcomes. Any
other score you cannot settle is a ❌, and Decided by says why. A rejection the Context records is a
claim to check against the code, not proof the option was weighed.

Pick one verdict, or two conditional on an assumption as Assumptions below says:
- `sound`: the PR's option wins, and `rethink` below does not hold.
- `sound with gaps`: the PR's option wins, but it fails properties that fixes inside it can meet.
- `better option exists`: merging the PR solves the problem and leaves the code better than before,
  but another option scores better. This holds even when the PR's option also has gaps a fix inside
  it could meet, and those gaps are then ordinary findings. The approach section says what switching
  to it would cost.
- `rethink`: merging the PR would leave the problem unsolved or the code worse, and no fix inside
  its approach changes that. This holds even when the PR's option scores best, and then the winning
  option may be no change. The approach finding names the property it fails, the standards claim or
  ticket property that binds it with its tier (or "no claim" and the harm), and what switching to
  the winning option would cost.

After your findings, write the approach section in exactly this shape, as plain Markdown:

`# Approach: <verdict>`, then one paragraph saying what the winning option does and why it wins.

`## What a good fix must achieve 🎯`: a table with an empty first header, a `Property` column and a
`Category` column, one row per binding property, numbered `P1`, `P2` and so on, each in one line.
When Recorded decisions carries the ticket's own numbered properties, the table starts with those
that bind, under the ticket's numbers, and the properties you add are numbered after them, so one
label means one property across the ticket and the review. `Category` is `🛡️ Safety`,
`⚡ Performance` or `🙂 Experience`.

`## Assumptions 🤔`: only those that, if wrong, would change which option wins. A premise the PR, the
ticket or the commit messages state but the repo does not record, such as where or how the system
runs, is an assumption even when the author states it as fact, and the PR's own premise is the first
one to list. Write what you observed about each into its wording rather than labelling it checked or
unchecked. Number them `A1`, `A2` and so on. Decide whether one changes the verdict by the rescoring
above, never by judging whether it is likely to hold: say for each what would win if it is false. An
assumption that would change the verdict if it is wrong, and that nothing you can read or run
settles, is a question for the author: report it as a `?` finding that asks it, and write the
verdict as conditional on it, such as `# Approach: sound with gaps if A1 holds, rethink if not`.
Only when there are some.

`## Constraints 🧱`: facts about the code or environment that limit which options can work, each one
read in the code or config or seen in a run. A claim taken from the PR or the ticket is never a
constraint. Only when there are some.

`## Options ⚖️`: a table with `Option`, then one column per property (`P1`, `P2`, …), then
`Leaves behind`, and nothing else. The winning option is the first row, in bold, starting with 🏆 and
ending in "(chosen)". The PR's option ends in "(this PR)". When it wins, it is the first row and
ends in "(this PR, chosen)" instead. Every cell is ✅ or ❌. A `Leaves behind` cell is ✅ when the
option adds nothing a maintainer keeps in mind that a property does not need, and otherwise ❌
followed by what it adds.

`## Decided by 🧭`: one short paragraph reasoning through what separated the options, including when
they all score ✅. Say which options the Context records as rejected and whether each reason holds,
and say which options nobody wrote down. Never say an option was considered: the record shows only
what someone wrote down, not what they weighed. End with a line that starts `**Worth it:**` and
always appears. It gives the worst harm the winning option prevents and the lightest workable option
would allow, with what it takes to notice and put right; then everything the winning option leaves
for a maintainer to live with, including what a property needs; then whether the first outweighs the
second. When it does, say so plainly, however large the design. When it does not, name the lighter
option and the property it gives up, and say the choice is the user's. Never drop the property or
change the winner yourself. The size of the diff, the time to build it and how quickly it could ship
are never reasons for or against an option.

`## Deferred ⏳`: only when a better change lies outside this PR's scope, such as a fix to a deeper
cause.

Simplicity check — ask this next:
What is the minimum code that correctly solves the stated problem? Compare it to what was written.
If the answer is substantially less, that gap is the most important finding. Look for:
- Abstractions for a single call site, or layers that exist for one use case
- Problems being solved that were never stated — hypothetical future requirements, speculative
  flexibility
- Existing utilities, patterns, or libraries in the project or standard library that would make this
  trivial
- Complexity whose justification isn't obvious to a competent reader of the problem statement
- A type, enum variant or field that restates a fact an existing one already holds, found by
  searching the repo for the nouns it stands for and for what its value is computed from

Ground every observation in the actual code and the problem being solved. Don't flag superficial
rewrites.

Slicing check: would delivering this as several smaller changes, each mergeable and verifiable end
to end on its own, have paid for itself (the two `deployment.md` Shoulds named in step 1)? If so,
name the cut points: which files and modules go in each, in what order, and what running the system
would verify each by. Judge size by the designs a reviewer must weigh, not by lines; tests and
fixtures count for little.

For slicing: report the cut points, or "Splitting would not have paid for itself" and why in one
line.

Save this report as `approach.md`, as the save rule says.
