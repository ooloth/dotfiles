---
name: design
description: Design the type progression, assertion plan, telemetry plan and test plan for approved work. Invoke after agreeing on the high-level approach and before writing any implementation.
argument-hint: '[task description or ticket reference]'
effort: high
model: opus
---

## Context

- Agreed task: $ARGUMENTS

## Your task

This is a design skill. Do not make side-effecting changes: no edits, writes, mutating shell
commands, commits, or ticket creation. Scratch files in a folder from `mktemp -d` are fine.
Read-only exploration is allowed.

### Phase 1: Understand the Scope

1. Read the agreed objective from $ARGUMENTS — if it's a ticket reference, read that ticket and its
   comments; if it's a description, use it directly. Ask the user to clarify if the scope is still
   ambiguous.
2. Load `~/.agents/standards/type-design.md`, `~/.agents/standards/correctness.md`,
   `~/.agents/standards/testing.md` and `~/.agents/standards/decision-making.md`. The last applies
   because Phase 2 chooses between options. When the slice adds a path, a store or a dependency, or
   changes a path someone waits on or whose data can grow, also load
   `~/.agents/standards/performance.md` for its Musts on what a design records about cost, on
   network hops and on complexity, and for its Should on the least a changed path could cost. When
   the slice sets out to move a measurable outcome, also load `~/.agents/standards/deployment.md`
   for its Shoulds on measured changes. Also load any language-specific reference file that applies
   to this codebase (`~/.agents/standards/rust.md`, `~/.agents/standards/python.md`, etc.).
3. Explore the codebase to understand:
   - Existing domain types and naming conventions
   - Existing testing patterns and what paradigms are already in use
   - Any related types or transformations this feature extends or composes with
4. Where the change touches code whose current form was chosen on purpose, such as auth, billing,
   a data migration or a hot path, read the commits that last changed it, with their messages and
   any ticket or PR they link. A reason recorded there constrains the design like any other, and a
   design that would undo one raises it with the user.
5. Identify: what raw input enters the system, what final output exits, and what intermediate states
   exist between them.
6. Run once every call to another program that the design's I/O makes and this work has not run
   yet: a CLI command, an API method, an action in another app. The approach may have named a call
   without running it, and the design adds calls of its own. Use arguments that change nothing,
   such as an ID that does not exist, and read what comes back. A call that is refused, or that
   answers in a shape the boundary types don't expect, goes back to the user before Phase 2, since
   the approach may no longer hold.

### Phase 2: Consider Alternatives

When the slice changes what an agent does, such as a skill, an agent definition or an instruction
file, the design is the instructions rather than a type progression: the bar the agent's output
must meet, and replays that test it, each a real input given to a fresh agent and what its output
must show to pass. Phase 7 then presents `# Design`, the bar, and a `## Replays 🧪` table with
`Input`, `A pass shows` and `Property` columns, in place of the types, assertions and telemetry
sections. Code in the slice, whether the approach named it or this design adds it, is justified
only by a replay that showed the instructions failing, or by a property prose cannot deliver at
all, such as narrowing a permission. Code without that justification, even when the approach
calls for it, is the first open decision, and the design presents the instructions-only version
beside it. Phases 3 to 6 apply only to code that is justified.

First, state the properties the design is scored against. Where `/discuss` produced a target
properties list, carry it forward and translate each into what it demands of the types. Do not
re-derive it. Where none exists, derive it here from what the code will actually do, and name what
observes each property that binds: a type, a test, an assertion, a check against recorded state, or
a measurement that already exists. A check that already runs, such as a lint, a test, a CI step or
a type, is that observer. New code whose only job is to observe a property is justified only when
no running check would fail on that property's breach. A property nothing observes is a gap for
Phase 5 to close or to escalate, never one carried forward on trust.

A harm counts here only when it has a source, as "A property that guards against a harm binds only
when you can name its source" in `<skill-base-dir>/../discuss/SKILL.md` says. Read that paragraph
now. It covers every property this phase adds, every check, record and test in Phases 4 to 6, and
every finding a reviewer reports. A harm with no source adds nothing to the design and is never an
open decision. It gets one line under **Decided by**, with what would show it is real. A carried
property is held to the same test, because it was approved on a recommendation: drop or narrow one
whose harm has no source, and say so in the design's opening paragraph.

When the slice is one of several on a ticket or approach, the list also carries every property that
governs the whole of that work, not only the ones this slice adds: a "nothing changes for existing
deployments" requirement, a compatibility promise, a constraint from the approach comment. Read the
approach record for them and list each one with its number, even where the slice seems not to touch
it. A slice that numbers its own properties apart from the ticket's, or opens with "outside S1 to
S7", has dropped them, and a regression against one then surfaces as a note after implementation
rather than as a failed property here. Score every alternative against them like any other row.
Score a "nothing changes" property by running one existing deployment through the alternative: take
the configuration it actually has, including the defaults it inherits by setting nothing, and an
input it handles today, and say what it got before and what it gets after. A new or changed default
reaches every deployment that does not set the value, so an alternative whose default changes any
answer fails the property, however correct the new answer is.

Where this phase derives a property rather than carrying one, it also says whether code outside
this slice could break it. Such a property is cross-cutting: Phase 6 plans a check over every
instance, and the design includes an entry for it in `docs/invariants/` when it has no sanctioned
exception or in `docs/standards/` when it has one, so whoever writes the code that could break it
reads the rule before the check fails. Where the project has neither folder, creating one is an
open decision.

Before any alternative, name the smallest change that delivers every carried property, and score
it first. Each alternative is that change plus something, and the addition has to deliver a carried
property the smallest change fails. A property this phase adds to the carried list does not count
for that until the user accepts it: list it under Open decisions with the option it would favour,
and score the options without it. A property whose content is that this change is guarded against
being undone later, such as "a test fails if someone removes the flag", is never added, because
every change could claim one and the checks that already run are what notice a later edit.

A Must in a standards file this design loads is a carried property whether or not the approach
listed it, so the smallest change cannot win by breaking one. Score each alternative against every
such Must the smallest change would break, such as `type-design.md`'s Must on a decision made from
several conditions.

The type story is required when that smallest change adds or changes a type or a function
signature. Where it does neither, such as a change to configuration or data, there is no
progression to design: the alternatives below compare the concrete changes instead, Phase 3 is
skipped, and the Types section says in one line that the slice adds no types and why, the same way
a test plan can be empty. A type or function an alternative introduces does not make the story
required; it is the addition that alternative has to justify.

Then sketch 2–3 meaningfully different type progressions for the same feature, or concrete changes
where the slice adds no types. For each, state:
- The shape of the progression (a one-line summary of the type structure), or the change itself
- How it scores against each target property, and which properties it fails to deliver
- What it leaves behind: the new functions, types, files, concepts or rules a maintainer keeps in
  mind
- Its main tradeoff

Then recommend one, naming the property that decides it. The effort to build an option is a
constraint, never a merit: "less refactoring" and "a smaller diff" name a one-time cost and never
why it wins. The types, concepts and moving parts an option leaves behind are different: a
maintainer lives with them, so they are scored as a cost against what the option delivers, and a
mechanism earns its place only through a property it delivers. Only carry the recommended design
forward.

### Phase 3: Design the Type Story

Map the full progression of types from input to output in domain terms:

```
Input: <RawType>
  ↓ <transformName>()
<IntermediateType> {
    field: DomainType,  // e.g. <one example value>
    ...
}
  ↓ <transformName>()
<FinalType> | <ErrorVariant> | <AlternativeOutcome>
```

The story covers decisions as well as data. List every boolean, every `Option` read as state, and
every guard clause or early return the slice's handlers will check. Each group of them that decides
one thing is an implicit state machine: name it as an outcome enum in the progression, with the one
pure function that produces it, so the handlers only act on its variants.

For each step:
- **Name the type in the domain's own words** — the nouns the ticket, the approach and the user
  already use for the thing it holds. Before naming any type, list those nouns, and give each type
  one of them or say why the domain has no word for it yet. Implementation language is wrong
  whether it is generic (`Map<String, Any>`, `ProcessedData`, `Result2`) or borrowed from a data
  structure or from what the code does with the value (`Item`, `Entry`, `Node`, `Record`,
  `Container`, `Wrapper`, `Info`, `Manager`, `Handler`). A reader should understand what the type
  represents from its name alone, in the words they would use about it.
- **Search the repo for a type or field that already holds the same fact before adding one,** by the
  nouns listed above and by what the value is computed from, and reuse it or say why the new one
  holds a different fact. A derived value is stored only under the exception `data-integrity.md`'s
  Should on derived values allows, and the design names it.
- **Show every field with its type and one example value,** as the template does, never a field name
  alone. The example is a sample value, not an explanation. A primitive standing for a state meets
  `type-design.md`'s Must on primitives before the design is presented.
- **State what becomes impossible after this step** — what invalid states the type structure rules
  out that the previous type permitted.
- **Flag anything that requires runtime validation** — where the type system can't enforce a
  constraint and a check is needed instead.
- **For each error or failure variant, name what is retained at that point** — the values someone
  would need to reconstruct the input that produced it. `correctness.md` asks for deterministic
  behaviour so that a failure can be replayed, and replay also needs the input to still exist.
  Where it would not, that constrains the type: an input consumed as a stream cannot be replayed
  and a retained value can, so the choice belongs here rather than at implementation time.

The following are common ways a type story fails. This list is illustrative, not exhaustive — use
your judgment. Any design that fails to tell the domain story in types is wrong, whether or not the
specific failure appears here:
- A step returns the same type it received — the transformation is invisible to the type system
- A type name that would require a comment to explain its domain meaning
- A type named for the shape of its data or for what code does with it, where the ticket or the
  approach already has a word for the thing
- Invalid states at a given stage remain representable when structure could exclude them
- Error types that are too broad — a single `Error` or `Failure` variant where named variants would
  identify which step failed and why
- Types that cross layer boundaries — a persistence-layer type appearing in domain logic, or a
  domain type leaking into a serialisation layer

**Place each step in the tree.** For every type and function the progression adds, name the file it
goes in, by its full path. A path reads like a command a reader could guess: the folder names the
part of the system and the file names one concept or step within it, so `billing/invoices/totals.rs`
says where invoice totals are computed, and `src/total.rs` beside fifty unrelated files says
nothing. Where the repo's instructions or its current tree say to add files flat and that conflicts
with this, raise the conflict as an open decision instead of following either one silently.

### Phase 4: Derive the Assertion Plan

The assertion standards live in `~/.agents/standards/correctness.md` and are not restated here.
Read them before this phase; this phase turns them into an artifact.

Where types check structure, assertions check logic and state on every execution, including in
production. For each constraint the type story flagged as needing a runtime check, decide which of
four mechanisms owns it:

1. **Boundary validation** — something outside the code can violate it: absent config, malformed
   input, a failed call, a human editing the content it reads. Belongs in a schema or parser at
   the I/O boundary, returning an error rather than halting.
2. **Assertion** — only a bug in this codebase can violate it. Belongs at the site of the
   contract: preconditions on arguments, postconditions on returns, invariants on internal state.
3. **Recorded-signal check** — only a bug in this codebase can violate it, but no single call site
   can evaluate it, because the invariant spans processes, spans time, or holds over many
   executions rather than one. Every accepted job eventually reaches a terminal state; the number of
   rows written equals the number of events consumed; a cache agrees with its source. The check is
   still an assertion and still follows the standards above, but the site it belongs at does not
   exist yet, so the design creates it. State four things: the invariant, the record the check reads
   and where that record is written, where the check runs (a reconciliation pass, a periodic
   verifier, a comparison of two counters), and what a firing means.

   Such a check records and alerts rather than halting, and that is not a weaker assertion.
   `correctness.md` requires a halt because an assertion fires between computing wrong output and
   using it, so stopping prevents the consequence. A check that runs after the fact has no such
   moment: the output is already out, nothing is prevented by stopping, and halting the verifier
   stops the next check from running as well. What this check owes is a signal a person acts on.
4. **Test only** — none of the above applies.

Destination 3 belongs in the artifact only when a constraint from Phase 3 actually lands there.
Most slices have none, and inventing one to fill the section is worse than leaving it out. It
covers correctness alone: log formats and levels, span and metric naming, latency, cost, capacity,
and dashboard layout are outside this plan even when the same instrumentation would carry them.
A path's cost goes in the opening paragraph, as item 1 of Phase 7 says, and the rest is governed by
`~/.agents/standards/instrumentation.md` and `~/.agents/standards/performance.md`.

A constraint in category 1, 2 or 3 is asserted **and** tested, never asserted instead of tested. A
test covers the inputs its author imagined; an assertion covers the inputs production supplies.
The two find different bugs, and the second kind is why an assertion multiplies the value of
fuzzing and property testing.

State for each assertion: the condition, the site, and whether it pins the positive space (what
must hold) or the negative space (what must never occur). Where both are meaningful, cover both.
Asserting the contract without its breach checks half of it.

Common ways an assertion plan fails:
- An assertion standing in for boundary validation, firing on external input a user can
  legitimately get wrong
- A constraint routed entirely into tests when it could have run against real data
- Assertions that abort on improbable-but-valid states rather than impossible ones
- Several conditions bundled into one assertion, so a failure reports that something broke
  without reporting which
- An invariant that spans executions routed to "test only", where the only thing that ever checks
  it is data a test author made up
- A recorded-signal check specified without naming the record it reads, which leaves it
  unimplementable

### Phase 5: Derive the Telemetry Plan

Types, assertions and tests each verify a property somebody named in advance, so between them they
cover the failures that were predicted. When the system misbehaves in a way nobody anticipated, none
of them fires and what remains is whatever it recorded. This phase decides what that is.

Work from questions, not from emissions. For each step in the type story and each failure variant,
ask what someone will need to know when this behaves wrong at three in the morning, then ask whether
the running system can already answer it. A question it can answer produces nothing here. A question
it cannot answer names one thing to record, and the entry states the question rather than the log
line, so a later reader can tell when the record stops being worth keeping.

Five sources of questions, beyond those the type story suggests on its own:

1. **What each failure variant retains.** Phase 3 named this per variant, because it constrains the
   types. Carry those forward rather than re-deriving them, and check that what is retained answers
   the question somebody would actually ask, not merely that something was retained.
2. **What a recorded-signal check reads.** Phase 4 named a record for every constraint routed to
   destination 3. Those are telemetry decisions already taken, so state them here too and keep the
   two plans from drifting.
3. **A branch the inputs and outputs do not reveal.** Where the code chose between paths and an
   observer holding the input and the output cannot tell which it took, the choice is recorded. This
   is the case neither of the others catches, because nothing failed.
4. **What a later slice decides from.** Where the approach puts a report-only deploy ahead of a
   change, this slice records what that later decision reads: each kind of case the change would
   affect, with enough detail to fix it or reject it on purpose. The entry names the slice that
   reads it, and the record is removed when that slice ships.
5. **What judges the change's effect.** Where the slice sets out to move a measurable outcome, the
   question is how much it moved, measured as `deployment.md`'s Shoulds on measured changes
   describe: by the query the approach named, or, where nothing serves production traffic, by a
   benchmark that can ship in the change's own PR. When the signal the query needs is not recording
   yet, it has to be recording before the change's behaviour serves, in one of two ways. It ships
   with the change while the change stays behind a flag that is off until the baseline is taken,
   and the entry names the flag. Or it ships in an earlier PR, deployed first: then this design
   becomes the design of that PR alone, saying that the change's design follows once its baseline
   is in, and you tell the user. If the approach did not plan for the signal, go back to `/discuss`
   instead.

State for each entry: the question, why the system cannot answer it today, and the smallest thing
that would let it. Where the answer needs a mechanism this slice does not own — an identifier that
crosses interfaces, a store that outlives the run — name it as an open decision and stop there. A
slice that invents a system-wide mechanism from the inside produces the third incompatible one, and
`/discuss` is where those are settled.

This plan covers what must be recorded and why, which `~/.agents/standards/observability.md`
grades: read it before writing the plan, including what a failure record holds, how long records
are kept, and which failures must reach a person. Log format, log levels, field naming, and keeping
telemetry out of the logic it instruments are implementation concerns governed by
`~/.agents/standards/instrumentation.md`, and they do not appear here.

Common ways a telemetry plan fails:
- An emission listed without the question it answers, so nothing says when it could be removed
- A question the system can already answer, restated as a gap
- Retention carried from Phase 3 without being checked against a question, so a variant retains a
  value nobody would ask for
- A system-wide mechanism invented inside one slice rather than escalated
- The plan growing because the section exists; a slice whose behaviour is fully visible in its
  inputs, outputs and exit code has nothing here and says so

### Phase 6: Derive the Test Plan

From the type boundaries, identify what needs behavioral verification. Constraints Phase 4
assigned to an assertion, to boundary validation, or to a recorded-signal check still appear here,
with the pairing named, so that none of them is mistaken for full coverage on its own. Where Phase 5
named a question the running system cannot answer and this slice cannot make answerable, the
behaviour behind it is a candidate for heavier coverage, since production will not report it.

A cross-cutting property gets a check over every instance in the codebase, not only a test of this
slice's transformations, so that a violation in code this slice never touched fails it. The test
plan names that check, what it enumerates, and the property it observes. Where a check that already
runs covers every instance, such as a lint over the whole tree, the plan names that check and adds
none.

Before choosing paradigms, weigh what a failure of each behaviour would cost against what its tests
would cost to keep. A behaviour whose failure shows itself at once and harms nothing beyond itself
can go untested, with that reason stated, and a test plan can be empty.

Then list the dimensions the behavior varies along, as `testing.md` names
them, and the values each takes. Each test case names the values it covers. Every value of each
dimension appears in some test, and so does each combination the code makes interact. A
combination left out is named as not covered, with the reason.

For each transformation:

1. **Compiler guarantees** — list what correct code gets for free from the type design. No tests
   needed for these.
2. **Everything else** — for each behavior the types don't enforce, choose the paradigm that best
   verifies it. Do not default to example-based unit tests. Actively consider whether another
   paradigm provides stronger or cheaper coverage:
   - **Property tests** — when an invariant must hold for any valid input, not just selected
     examples
   - **Fuzz tests** — when the input space is large and adversarial or malformed inputs are a
     concern
   - **Snapshot / golden-file tests** — when the output is complex and detecting unexpected change
     matters more than specifying the exact value
   - **Contract tests** — when this component is consumed by others and the interface is a shared
     commitment
   - **Mutation tests** — when you want confidence that the test suite would catch logic errors
   - **Integration tests** — when behavior is only meaningful across multiple layers together
   - **Example tests** — when none of the above apply, or when a specific edge case is important
     enough to document by name

   When Phase 4 assigned assertions to the code under test, weight the choice toward a
   generated-input paradigm where one fits. Each generated case exercises those assertions as well
   as the stated property, so the cheapest way to cover an asserted invariant is often to point a
   generator at it rather than write an example per case.

   For each test case, state what it verifies in domain terms, why the type system doesn't cover
   it, and which paradigm is most appropriate and why.

Every stub, override, fixture or environment value the test plan relies on is run once before it
goes in the plan: set it up, run the code, and confirm the value actually takes effect and the test
reaches the path it means to. Also confirm each test would fail without the change for the reason
it states, not because the setup broke first. A setup that does not take effect is redesigned here,
not discovered by whoever writes the tests.

Every claim the design makes about what existing code does today, in any section, is run once
before the design is presented: which input reaches which branch, what it logs, what it returns.
Run it through the real caller with that input, not the library call or helper on its own, and not
inferred from a test's name. A claim that the run contradicts is corrected or removed. One that
cannot be run is marked as unchecked. A library's behaviour is not the caller's: a caller can
return early, catch the error or never reach the call, so a claim drawn from the library alone
travels into the design comment, the PR and any follow-up ticket unchecked.

**List the observable behaviour.** After the test plan, list every behaviour of the running system a
user or operator could notice that this change affects: each one it adds or changes (`New`), and
each nearby one users rely on that must stay as it is (`Unchanged`). One row each, in plain words,
saying how it will be proven: a type, an assertion, a test row above, or a run a reviewer can repeat
from outside. Every binding property appears in at least one row. This table is the PR's
verification outline: `prove-it-works` takes its rows as the claims to prove, and
`write-pr-description` shows each row's behaviour in its words and order.

### Phase 7: Present and Stop

**Check the names first.** Give a fresh agent on Opus the progression's type and field names with
their types and each enum's variants, with the example values and comments removed, in its prompt,
and tell it to answer from those alone, reading no files, since the repo would show it the real
types. Ask what each holds. Each answer it gets wrong or cannot give marks a name to fix everywhere
the design uses it. Tell the user in the session whether the check renamed anything, renamed
nothing, or could not run and why.

**Have the design reviewed before you present it.** In a new folder from `mktemp -d`, write
`design.md`, the design as you would present it, open decisions included, and `ticket.md`. That file
holds the ticket and its parent with every comment, then what was observed and where, when the
ticket doesn't say it, with no cause and no fix. It ends with the user's answers from this session,
each in their words, with the question it answered and what you recommended and why, or that you
recommended nothing. When no ticket holds the approved approach, add the approach as the user
approved it. In the same message as the name check, so the two waits overlap, start two fresh
subagents on Opus with the Agent tool. Each prompt says only to do what
`<skill-base-dir>/../review-design/SKILL.md` says, names its question, `Causes` for one and `Cases`
for the other, then gives the paths of `ticket.md`, the code and `design.md`. They get the design
from the start, because the design is what they judge.

Then read "Have the approach reviewed before you present it" in
`<skill-base-dir>/../discuss/SKILL.md` and do the same with both reports: settle each finding, and
decide whether each review counts, which here needs no list of the reviewer's own. When the two
reports give one part different verdicts, settle it by the evidence and tell the user both, or make
it an open decision where the evidence doesn't settle it.

**Review the revised design again,** with two fresh subagents given nothing of the earlier round but
the revised `design.md`, because a fix can be incomplete or add a problem of its own. Stop when a
round leads you to change nothing but wording. When a fifth round still changes more, settle its
findings and stop anyway, and tell the user what that round changed and that the result was not
itself reviewed, since a design still moving by then needs their judgement. A finding that the
approach itself is wrong goes to the user ahead of every other open decision, because they have
already approved it.

Present the design, written the same way in the terminal and in the ticket comment, so a reader
sees how the change fits together to solve the problem:

1. `# Design`, then one paragraph saying how the pieces of the change work together, and what is
   carried by structure, by runtime checks and by tests. When the slice adds a path or a store, the
   paragraph ends with what each will cost, as `performance.md`'s Must "A design records what each
   path and store it adds will cost" asks. When the slice changes a path someone waits on or whose
   data can grow, the paragraph also gives each reason `performance.md`'s Should on a changed path
   asks for.
2. In the terminal only, `## What the design must deliver 🎯`: the approach's property table (`P1`,
   `P2`, …), plus a row for each property Phase 2 derived, numbered after the approach's. On the
   ticket, the approach comment above already holds the approach's rows. Every property the design
   scores on that the approach comment does not define goes in the ticket comment as a table of just
   those rows, after the opening paragraph, introduced by one line saying the approach's properties
   still apply. A column or `(P5)` that the ticket defines nowhere leaves its reader unable to tell
   what it means.
3. `## Types 🧬`. When the slice adds or changes no type or function signature, this section opens
   with one line saying so and why, the options table below compares the concrete changes as
   **Changes considered**, and there is no Progression.
   - **Progressions considered:** the two or three from Phase 2 as an options table: `Option`, then
     one column per property they were scored on, then `Leaves behind`. The chosen one is the first
     row, in bold, starting with 🏆 and ending in "(chosen)". Every cell is ✅ or ❌. A `Leaves behind`
     cell says what the option adds for a maintainer to keep, with its rough size in lines of code
     and tests, such as "✅ a script and its tests, about 300 lines" or "✅ nothing". It is ✅ when a
     property needs everything the option adds, however large that is, and otherwise ❌.
   - **Decided by …:** why the chosen progression beat each of the others. End with a line that
     starts `**Worth it:**`. It gives both futures, against each other option that works and the
     lightest one that solves the problem, as the Should "A choice between a simpler option and a
     fuller one compares two futures" in `~/.agents/standards/decision-making.md` says, with how
     often the harm has really come up and how anyone would notice it. Choose by that, and
     say what the choice gives up.
   - **Progression:** the chosen type story as a code block, with a domain-named type at each stage,
     and every field shown as Phase 3 asks, and the transformation between them. Then a list of what
     each step rules out, each ending with the properties it delivers, such as `(P1, P4)`, and what
     each failure variant keeps for replay.
   - **Files:** every file the slice adds, moves or deletes, at its full path, so the layout is
     approved with the design.
   - **Slices:** the commits that build this design, in order, one line each, saying what each
     delivers and how it is verified. A design built in one commit says so.
4. `## Assertions 🛡️`: open with what the types cannot enforce. Then one item per constraint: what
   is checked, which mechanism (boundary validation for input from outside the code, an assertion
   for what only a bug can break, a recorded-signal check for what spans runs or processes), and
   why the types can't rule it out. A legitimate outcome, such as no match, is not invalid input. A
   recorded-signal check also gets four labelled lines: *Invariant*, *Record*, *Check* and *A firing
   means*. When nothing needs a runtime check, the section is one line saying why.
5. `## Telemetry 📡`: one line saying why nothing needs recording, or a list of the questions the
   running system cannot answer, each with what to record.
   **Expected effect**, as a subsection of Telemetry, whenever the slice sets out to move a
   measurable outcome, and left out otherwise. For each outcome: the query that measures it in
   production, or the benchmark where nothing serves production traffic; the baseline it returned,
   with how many runs, the window each run covered, and the spread between them; the expected range
   after the change; and how the range was derived, from the baseline's spread and the estimate
   behind the change. Where the signal ships with the change behind a flag, the subsection names
   the query and how many runs the baseline will take, and the baseline and range are added to the
   ticket before the flag turns on. When the work is not on a ticket, this subsection goes where the
   end of this phase says. `merge-and-verify` measures the change against it.
6. `## Tests 🧪`: open with one sentence on what neither the types nor the assertions cover, which is
   why these need tests. Then a table with columns `Expectation` (one claim per row), `Property` and
   `Technique`, and after it one line per technique used, saying why it fits the behaviour it tests.
   Setup and how each test is run are left to the implementer. When the test plan is empty, the
   section is one line saying why.
7. `## Observable behaviour 👀`: the Phase 6 table, with columns `Status` (`New` or `Unchanged`),
   `Behaviour` and `Proven by`, new rows first.
8. `## Recorded rules 📜`, only when Phase 2 found a cross-cutting property: for each one, the file
   in `docs/invariants/` or `docs/standards/` its entry goes in, and the entry's exact wording.
   Approving the design approves that wording, so the implementer writes it without stopping.
9. `## Deferred ⏳`, only when the design found something worth doing that this work does not do,
   such as a bug found on the way: what it is, the evidence for it, and why it falls outside this
   work.

Write for someone who wants to see how the change fits together to solve the problem, so they can
read the diff with that picture in mind. The story is the change itself: how input becomes outcome,
and what can no longer go wrong. The tests and tooling around it are not the story. Everything you
did to work the design out stays in this session. Say each thing once, plainly, and stop when the
picture is clear. Every section answers why, not only what: why this progression beat the others,
why each assertion can't be a type, why each behaviour needs a test, and why that technique. A
reader shown only the conclusions can't check the decision. The opening paragraph says how the
pieces fit, not what each file changes. A Technique cell names the technique and nothing else, and
the reasons under the table say why it fits the behaviour, never how a test is set up. A section
with nothing to say is one line saying so, so the design's length follows the size of the change.
Nothing appears outside the sections above.

In the terminal, follow it with `## What the review changed 🔎`, as the `discuss` skill describes it,
then `## Open decisions ❓`: naming or structural choices the user should
weigh in on before implementation, including any mechanism Phase 5 found this slice does not own.
Then ask for explicit approval, saying that a yes also posts the design above on the ticket when the
work is on a ticket.

If the user pushes back, requests changes, or raises questions: incorporate the feedback, revise
the type story and/or test plan, re-present the full artifact, and stop again. Do not implement
until the user gives explicit approval.

When the work is on a ticket (GitHub Issue, Linear, Jira, etc.), the comment is the design above
without the approach's rows of the property table, what the review changed, the open decisions and
the approval request. An open decision settled during design goes in the section it affects, with
its reason. Post it once the user approves the design: that yes covers the comment, except on a
ticket that isn't the user's own work, where they approve its wording first. If answers to the open
decisions change the text, show the changed text, and post it once they approve that. When the work
is not on a ticket, no comment is written, and the Expected effect subsection and the opening
paragraph's cost estimate and reasons go in the PR's description, or in the commit message where the
repo lands work by merge. On a ticket or off one, a settled decision that something else will be
built on also goes through the project's decision process, as the global `CLAUDE.md` says. Then
proceed with the first slice.
