# Tests

Question: Would the tests fail if this change's behaviour broke, and does every property a removed
test checked still have a test?

1. Read `~/.agents/standards/README.md` and `~/.agents/standards/testing.md`. Read the changed
   tests, the tests that cover the changed code, and two or three others for the project's
   conventions.
2. **Is it covered?** For each behaviour the change adds or alters, name the test that would fail
   without it. Name exactly what is missing: not "add tests" but "add a test for an expired token".
   Start with the paths where a failure does harm, and each way they can fail.
3. **Would it notice?** For each test the change adds or rewrites whose name says what it guards,
   name the line it guards and a one-line break of that line, such as skipping the reset or
   returning a constant.
4. **Is anything lost?** For each test, assertion or expected-value helper the change removes, write
   the property it checked: which inputs, which outcome. Find the test at the head that still checks
   it for the same inputs. A narrower check is not the same property, such as one caller where there
   were several. When nothing checks it, look for the change's stated reason in the PR, the commit
   messages and Context's Recorded decisions. "The new tests replace the old ones" covers no
   property. When the change gives a reason for dropping a property, name any case the removed test
   checked that the reason does not cover.
5. Make the cheapest and most telling breaks from steps 3 and 4, **at most three in all**, and run
   only the test that should catch each. A test that still passes under its break is a finding: name
   the test, the break and why its setup can't produce the failure.
