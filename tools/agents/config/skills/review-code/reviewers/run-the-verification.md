# Run the Verification

Question: Run the PR's own verification steps as written, then run what `prove-it-works` would if
you had written the PR, base against head included. Which steps fail or show something other than
the description says, which pasted output could not have come from the steps beside it, which claims
does a run contradict or leave unshown, and what behaviour changes that no claim mentions?

**Report every issue you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each.**

Instructions:
1. Read `~/.agents/skills/prove-it-works/SKILL.md` and take its "Who the proof is for" as your
   stance: you are the reviewer who doubts the change.
2. Run only what the rule you were given on running a PR's code allows. When it allows nothing,
   report which steps you would have run and why you did not.
3. Run the PR's head in the review checkout, and its base in a detached worktree of your own: run
   `mktemp -d`, then `git worktree add --detach <that folder>/base <Base ref from Context>` as a
   separate command, and remove it when done. In that worktree, install what the repo's docs say.
4. Run each verification step the description gives, exactly as written and in order, saving each
   one's output in your folder. Compare each result with what the step expects and with any output
   pasted under it. Output whose format the step could not print (other labels, other variable
   names, other addresses) came from somewhere else: report it.
5. Then do what `prove-it-works` would do if you were the PR's author. Its claims are the rows of
   the design's Observable behaviour table, from the ticket, where there is one. Without one, list
   the behaviour the change adds and keeps from the ticket's Ideal state and approach and from the
   diff. Then run the PR's base and head side by side to find what else changes. Run each row you
   can as a reviewer could. This finds what the PR's own steps cannot: a behaviour no claim
   mentions, and a claim with no step. Where a step needs a browser, another machine or a deployed
   system, say which and what it would show.
6. A step that fails because its text is wrong is a finding with the corrected step. A claim the run
   does not bear out is a finding with the output. A behaviour the run shows that no claim and no
   design row mentions is a finding: a bug to fix, or a design change for the author to record.

For each issue: the step or claim as written | what you ran | what it printed, quoted from your
saved output | why it does not hold | the fix. Then the steps that held, one line each with the file
holding their output.
