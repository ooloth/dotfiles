# Rule Consistency

Question: Across the agent instruction files this change edits and the ones they refer to, can an
agent follow every rule at once, or do two rules conflict, overlap without saying which wins, or
leave a situation none of them covers?

**Answer rule by rule first, then report every issue you would act on, most severe first, one or two
lines each. List anything you considered and rejected in one line each. If the change edits no agent
instruction file (any file the list under "These stop the loop" in the global `CLAUDE.md` names),
say so in one sentence and stop.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/agent-harness.md` and
   `~/.agents/standards/documentation.md`. Use these as your evaluation criteria.
2. Run the diff command from Context. List every rule the diff adds, changes or removes in an agent
   instruction file: each sentence that tells an agent to do or not do something, to ask, or to
   stop.
3. For each rule, find every other rule about the same situation: the same action (commit, push,
   post, merge, ask, approve, edit instructions), the same kind of branch or repo, or the same
   skill. Look in the changed files and in the files they name or that name them: the global and
   project `CLAUDE.md`, each skill a rule mentions, each skill that invokes a changed skill, and the
   permissions in `settings.json`. Search for the action's words ("commit", "push", "approval",
   "exception", "only", "never", "without asking"), not for the rule's own wording, because the rule
   it conflicts with will be worded differently.
4. For each pair, decide which holds: both can be followed in every case; they conflict, so
   following one breaks the other, in a situation you name; one overrides the other without saying
   so; or a situation falls between them, which you name.
5. Check order. Where a rule says one action happens before or after another ("before anything is
   pushed", "first", "once", "only after"), find every rule that requires one of those actions
   earlier or later, such as a fix that must be pushed before a reply can cite its commit. Name the
   sequence an agent would have to follow, and say whether any sequence satisfies every rule.
6. Check every category a rule applies to, such as "agent instruction files", "a repo that ships
   through PRs" or "every finding in X". Find each place that lists or defines its members, and say
   whether the lists agree, and whether a rule that relies on the category can tell which files or
   cases are in it.
7. Check every count and cross-reference a changed rule makes or that points at a changed rule, such
   as "the one exception", "two exceptions", "step 3 below" or "the list under X": does what it
   points to still say that?
8. A conflict between a changed rule and one the diff did not touch is a finding for this change
   when the diff introduced it.

For each issue: file:line | the rule | file:line of the rule it meets | the situation where an agent
cannot follow both, or that neither covers | which should win, or what wording would reconcile them
| the claim it breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with
the harm it causes
