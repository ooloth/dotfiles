# Coupled Changes

Question: For each thing this change adds or gives a new meaning to — a new consumer of an existing
setting, field, function or table; a new side effect on an existing path (a send that now copies
someone, a write that now notifies); a new exemption, permission or default; a value an existing
consumer will now receive — which code outside the diff must change with it for the system to stay
consistent, and did the change make that change?

**Answer thing by thing first, then report every issue you would act on, most severe first, one or
two lines each. List anything you considered and rejected in one line each. If the change adds
nothing that code outside the diff depends on, say so in one sentence and stop.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/correctness.md` (the Must
   "Implementation is complete and finished") and `~/.agents/standards/config.md`. Use these as your
   evaluation criteria.
2. Run the diff command from Context. List every thing the diff adds or gives a new meaning to, in
   the sense of the Question.
3. For each, find what outside the diff shares it: the other readers of the setting or field, the
   validators and boot checks that guard it, every caller of the path that gained the side effect,
   and every screen, endpoint or message in front of those callers. Search for the identifier itself
   and follow callers up to the entry point. Read each one you find.
4. For each, decide whether it still holds now that the thing means more than it did. Examples of
   what fails: a validator that runs only in a mode the new consumer does not need; a second reader
   that parses the value differently; a stored copy of the value that is never compared with the new
   one; a screen that triggers the path but does not show the new effect; a pre-existing gap the new
   behaviour now depends on.
5. Label each finding `[coupled change missing]` when the change should have made the coupled change
   itself, or `[pre-existing gap made relevant]` when the gap was already there and this change is
   what makes it matter. Say whether the PR's author could fix it in this PR, or whether it needs
   another repository, another team's code, or a decision the author cannot make.

For each issue: file:line (outside the diff) | the thing the change added | what at that location
now has to change | what it does instead | label | fixable in this PR or not, and why | the claim it
breaks (bold lead and file) and its tier (Must/Should/Consider), or 'no claim' with the harm it
causes
