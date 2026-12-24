# Dropped Assertions

Question: For each assertion the change removes from the tests, is the same property still asserted
for the same inputs after the change, or does the change say why that property is dropped?

**Answer property by property first, then report every issue you would act on, most severe first,
one or two lines each. List anything you considered and rejected in one line each. If the change
removes no test, assertion or expected-value helper, say so in one sentence and stop.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/testing.md`. Use these as your
   evaluation criteria.
2. Run the diff command from Context. List every removed test file, test function or class,
   expected-value helper, and line that asserts. For each, write the property it checked in one
   sentence: which inputs, which expected outcome.
3. For each property, look at the head for a test that still checks it: a rewritten version in the
   diff, a test elsewhere, or a check that runs at boot or import. Read the candidate and confirm it
   fails when the property breaks, for the same inputs. A narrower check is not the same property:
   fewer routes or rows, one caller where there were several, a made-up id where the old test used a
   real row, a field the new check lets default.
4. Where a candidate's coverage is in doubt and a break is cheap, break the property and run only
   the candidate. Make each break in a copy of the review checkout, never in the checkout itself. At
   most three breaks.
5. For each property nothing checks any more, look for the change's stated reason in the PR body,
   the commit messages, and Context's Recorded decisions. A reason counts only when it covers this
   property; "the new tests replace the old ones" covers none. A property dropped for a reason whose
   replacement misses a case the reason claims to cover is a challenge to that reason: name the
   case.

For each issue: removed test or assertion (file:line at the base) | the property it checked | where
it is checked now, or "nowhere" | the stated reason, or "none" | an input that now passes unnoticed
| the test that would catch it
