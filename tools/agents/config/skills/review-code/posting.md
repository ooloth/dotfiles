# Step 5, continued: a PR someone else opened

The steps this file names are `SKILL.md`'s. The list at the top of `SKILL.md` says when this file's
work also needs `~/.agents/skills/review-code/dependency-updates.md`.

If a bot opened the PR (`author.is_bot`, such as Dependabot or Renovate), nobody will act on posted
findings: a bot cannot read a review or push a fix. A bot's PR never gets Request
Changes or inline comments, and `post_review.py` refuses both. Its body has the parts and order
below, with no credit and the list labelled `**What the findings address:**` since there are no
comments. Each group bullet in that list is followed by its findings' evidence as indented
sub-bullets, one per finding with a bold lead naming the problem, so the body holds one list and
no finding appears in it twice.

- **When the user can push to the repo** (`viewerPermission` is `ADMIN`, `MAINTAIN` or `WRITE`) and
  there are findings, ask which to fix on the PR's branch, recommending each design cause's call as
  What each design call does says, or the rethink choice when the Approach verdict is handled as
  `rethink`. The answer naming the fixes also approves committing them and pushing them to the PR's
  branch while the PR is open, with `git push origin HEAD:<PR head branch>`, merging trunk in first
  when the branch conflicts, never rebasing. An answer that chooses a redesign instead is handled as
  What each design call does says. A fix that adopts a release the review has not checked, such as a
  newer version than the PR's, checks that release first, as `dependency-updates.md` says. Recheck
  the fix commits at the new head, even when the fixes edit source files. Before the push,
  `review_dependency_bump.py` and `gh pr checks` still read the PR's old head, so make the script's
  checks by hand for each lockfile entry the fix commits change, as `dependency-updates.md` says,
  with the audit at the merge base and at the new head. Then make Step 1a's step 3 judgements on
  them, including the changelog for a runtime dependency. Run the project's checks and tests, then
  `prove-it-works` on the fix commits' claim, so the changed system runs and not only its tests.
  Step 1a keeps a release off this machine while it is being judged; once the user approves fixing
  the PR and every release the fixed head would install has passed the registry checks, with each
  flag settled, its head is the user's own change and runs here like one. Run `wrap-up-codebase` on
  the fix commits, applying its fixes and putting its asks to the user, before anything is pushed.
  Check the overlapping PRs' heads first, as Step 5's paragraph on the user's own PR says. Do not
  rerun the other review agents: the commits answer this review's findings, and a change gets one
  review round. Once pushed, run `review_dependency_bump.py` on the PR again and read `gh pr
  checks`, so the review of the new head rests on the script's report, not only the checks by hand.
  The pushed head becomes the saved state, along with its base and fresh runs of `base_moved.py` and
  `overlapping_prs.py`, so the check before posting compares against the PR as pushed and finds no
  head move from the fix commits or a trunk merge made for them. Then, unless the user chose a
  rework or a redesign, draft the review of the new head and ask Step 5's posting question. Its
  "yes" means what Step 4's verdict list gives for the findings left unfixed, with Request Changes
  becoming Comment, and that Comment names in its body each finding that holds the merge.
- **When there are no findings,** ask Step 5's posting question. Its "yes" uses Step 4's verdict.
- **When there are findings and the user cannot push,** ask Step 5's posting question. Its "yes"
  means what Step 4's verdict list gives, with Request Changes becoming Comment, and the findings in
  the body, or under `rethink` only the approach part.

When the user asks to fix the findings instead of posting, make the fixes through the usual commit
flow, recheck and push them as Step 5's paragraph on the user's own PR says, adding the "When the
user can push to the repo" bullet's checks for a dependency update, and return here. Any other new
commit on the head is checked as "Check what changed since the saved state" below says. Draft the
review of the new head before asking the posting question. For a dependency update that is usually
an Approve whose sentence before its list names each fix commit and what it resolves.

On any answer to Step 5's posting question other than "skip":

- **Check what changed since the saved state.** Read the state, head and reviews again, and run the
  fetch helper from Step 1 again:

  ```bash
  gh pr view <pr-number> -R <owner>/<repo> --json state,mergedAt,mergedBy,closedAt,headRefOid,reviews
  ```

  A review can wait hours for its posting answer while the PR moves on. Run `overlapping_prs.py` and
  `base_moved.py` from Step 1 again too, whatever the head did, passing `--land-on` to
  `base_moved.py` for a stacked PR as Step 1 does. When `base_moved.py` lists a commit the saved
  Base moved line did not, or newly reports a conflict, run Base Moves on the new output and fold
  its findings in before posting. When `overlapping_prs.py` names a PR, or prints any line under a
  PR, that the saved Overlapping open PRs line did not, run Overlapping PR Merge on that PR and fold
  its findings in too. Re-check each "covered by #N" finding against its new list, and take "covered
  by" off any whose PR is no longer open. Check each PR the list newly names as Step 4 does. When it
  exits 2, the overlaps were not re-checked, and the report to the user says so.
  - **A read fails:** post nothing, and say which one failed, quoting the error. What changed is
    unknown, not empty.
  - **The PR merged or closed:** post nothing. Tell the user when it merged and who merged it, or
    when it closed. For a merged PR, ask whether the findings should go to a new branch from its
    base instead.
  - **The head moved:** post nothing yet. A review of an older head can be wrong about the code
    now on the PR, and nothing would show it. Compare the PR's own changes at the two heads, and
    show the user the output, which names the new commits:

    ```bash
    uv run ~/.claude/skills/review-code/scripts/compare_heads.py <pr-number> --repo <owner>/<repo> --old-base <saved baseRefOid> --old-head <saved headRefOid>
    ```

    On exit 1 or 0, move the review checkout first, with `git fetch origin <new head>`, then `git -C
    <path> checkout --force --detach <new head>`, and build it again. Make the new head the Reviewed
    head, and find the merge base again.

    - **Exit 2 (the script could not tell):** discard this review and run it again from Step 1 on
      the new head, with every agent whose **Runs** line in Step 3 holds for the full PR diff,
      and any added ones, over the whole PR diff.
    - **Exit 1 (the PR's own changes differ):** run Steps 2 to 4 again on the new head with every
      agent whose **Runs** line in Step 3 holds for the full PR diff, and any added ones. Give them
      the lines the script printed as the change to review, and the full PR diff for context. They
      get nothing from the drafted findings; in Step 3.5, drop any new finding
      that repeats a drafted one. Then do everything the next item lists as well.
    - **Exit 0 (the PR's own changes are identical):** keep the drafted findings, and at the new
      head:
      - re-check every finding whose evidence cites a file the script shows as changed, in the PR's
        diff or outside it. Read each such file in the moved review checkout, and run again there
        each claim about how the code behaves, as the "Back up what you claim" rule in
        `shared-rules.md` says. Keep, correct or strike each finding, and say which;
      - unless the script lists no files outside the PR's diff, launch one agent shaped like an
        added agent in Step 3, with this question: "Do the changes between the two heads, in the
        files outside the PR's diff that the script lists, break or contradict anything this PR's
        code relies on?" Its file list is those files and the PR's changed files. Drop any finding
        it reports that repeats a drafted one;
      - re-pin every comment to the new head, and check that each line still holds the code its
        comment is about.

    Either way, tell the user which findings were re-checked against the new head, and the new
    head and base become the saved state.
  - **Only new reviews, comments or replies:** the code is unchanged, so the findings stand.
    Reconcile the new ones as Step 4 does, add them to Prior reviews, rewrite the review body to
    account for them, and show the user the new draft before posting. This read becomes the saved
    state.
  - **Nothing changed:** say so in one line and continue.

  A review handles at most two head moves after its first run, whichever exit each one takes. A
  restart from Step 1 on exit 2 continues the same count. Fix commits the user asked for are not
  head moves for this count.
  When the head moves a third time, post nothing,
  and tell the user the PR keeps moving, naming the new commits, so they decide when to review it.
  Run the same check again immediately before posting, since approving the drafts can take
  another turn.
- Write the review body for what it is for. The inline comments hold every discussion of something
  in the diff, including agreement or disagreement with an earlier reviewer about a line. The body
  holds the parts below, in this order, each in its own short paragraph or list, and leaves out
  each one that has nothing to say (see the audience and tone guidance below):
  - **The stance:** what the review means for the author overall, said the way a teammate would say
    it out loud, in words that fit this review, never the event's name:
    - **Approve:** it can merge as it is. Don't ask for a fix in the body, and don't call any
      comment optional: each one's consequence makes its own case.
    - **Comment:** what approval is waiting on, such as an answer, a check that did not finish or a
      finding you are unsure about, asked with curiosity rather than as instructions.
    - **Request Changes:** what has to change before it merges.
    - **Handled as `rethink`:** that the approach needs reworking, which the approach paragraph
      then explains, and nothing else from the findings.
    - **Credit:** when a choice earns it, a clause credits a specific choice the author made, drawn
      from Looks Good, by its effect on a person (a reader, a user, the next developer) rather than
      by a quality word such as "honest", "clean" or "solid". When the Approach verdict is `sound`
      and Decided by names an option the author's beat, the credit names that alternative and the
      property the author's choice meets that it does not. A bot made no choice to credit, so its
      PR gets none.

    Under Comment or Request Changes, the stance says what approval waits on. Under `better option
    exists`, the approach question is never part of it.
  - **The approach:** when the Approach verdict is `better option exists`, conditional, or handled
    as `rethink`, one short paragraph right after the stance. It opens with a question about the
    assumption or the alternative that would change the design, such as "Could each session have its
    own lock file?", then says what the author would gain from it: code they could delete, work they
    could skip, or findings that would stop applying, each named in a few words. A design cause the
    alternative would also remove is named there in a few words, and its findings' comments then
    stay as they would be without it. Name the
    alternative and its effect plainly. The paragraph neither presses ("I'd be glad to see it") nor
    withdraws ("it's for later", "not needed for this PR"): the author weighs it. When the verdict
    is conditional, the question is the assumption's, and the paragraph says what each answer means
    for the design, including the redesign the other answer would open up and the findings it would
    make unnecessary. When the verdict is handled as `rethink`, the paragraph says what the rework
    is and why, and takes any finding that supports it, such as a false premise, as one of its
    reasons. What the author gains is the rework itself, so it names no other finding. The What this
    change does section never goes in the body: the author wrote the PR and needs no account of it.
  - **What the comments address:** whenever the review posts a finding, which never happens under
    `rethink`, one bold `**What the comments address:**` line, then one bullet per group of findings
    that share what a person would notice going wrong in the running system or the repo, grouped,
    worded and ordered by the rules for the report's What you'd notice section, even when the report
    leaves that section out, except that the body has no cap on bullets. A bullet holds a single
    finding only when no other finding shares its impact. The list tells the author why the comments
    are worth reading, so a bullet carries no evidence, which stays in the comments, no label but
    the mark below, and no instruction except the two cases below. Each bullet ends with the
    locations of the findings it covers in parentheses, as the repo path and line, with the lines in
    one file joined by commas and no spaces, such as (`src/tui.py:140,212`, `src/lock.py:18`). Every
    posted finding appears in exactly one bullet of this list, and a question is grouped by what
    answering it settles. A finding outside the diff can have no inline comment, so it joins a group
    only when the group's words say what is wrong at its line, and otherwise gets a bullet of its
    own whose words do. Either way its bullet adds one clause saying what to do and where it was
    seen, since no comment will say it. A finding with no line to cite, such as a file that does not
    exist yet, ends its bullet with a short instruction in place of a location, such as (add it to
    `update.bash`). The locations, or that instruction, always come last in parentheses, never
    inside the bullet's sentence, on a bullet of its own as on any other. A finding outside the diff
    is posted only when it fits the PR and is worth the author's time, and whether the gap was
    already there is not the author's concern.

    **Mark what decides the verdict.** A finding that holds the merge opens its bullet and its
    inline comment with `(blocking)`. A contested or `depends` finding opens both with `(blocking
    question)`. An Approve carries no marks. When the user requests changes and nothing holds the
    merge, ask which finding should. When a cause holds the merge, the mark goes on the findings it
    covers. A marked finding shares a bullet only with others that carry the same mark. Nothing else
    is marked, and no comment is called minor or optional. No comment gives the author a reason to
    ignore its own point. A finding you would talk them out of isn't posted, and stays in the
    report.
  - **Why it's safe to merge:** when the review approves a dependency update, one bold `**Why it's
    safe to merge:**` line, then the fix-commit sentence below when there is one, then one bullet
    per check that ran, with its result at the head the review is pinned to. These are Step 1a's
    checks, such as the releases adopted, the advisories fixed and introduced, breaking changes that
    reach this code and CI, plus any other check that ran, such as the project's build and tests,
    what is compiled and what is only in the lockfile, or a live run, and every check the repo's own
    instructions require before such an update merges. A check run before a fix commit is run again
    on the new head first. One sentence names each fix commit pushed to the PR and what it resolves.
    A reader deciding whether to trust the approval needs these, and a dry run of `post_review.py`
    notes an approval of a dependency update with no list under that label.
  - **Prior reviews:** for an earlier review's point that sits on no line of the diff, a clause or
    a sentence with a subject, never a fragment that starts with a verb, naming each earlier
    reviewer by the `refer_as` value the fetch helper printed for it, saying which of its points
    you agree with, dispute or answered, each named in a few words. Never restate their points,
    and leave out the ones you did not check. When a `refer_as` value reads `UNKNOWN`, ask the
    user what to call that reviewer before drafting.

  Evidence for a finding in the diff goes in its inline comment, never in the body, except on a
  bot's PR.
  When the verdict is handled as `rethink`, the body holds only the stance (with no credit on a
  bot's PR), the approach part and Prior reviews, and no other finding is posted or hinted at, such
  as "a few smaller fixes to follow". Which findings
  were re-checked after a head move goes in the report to the user, not the body.

  The body and the comments name no property or assumption number (`P1`, `A1`) and no option tag
  (🏆, "(chosen)", "(this PR)"). The author never sees Step 4's tables, so say the property,
  assumption or option in words.

- **When the Approach verdict is handled as `rethink`, post the body alone, with no inline
  comments.** A conditional verdict is not handled this way, as What each Approach verdict does
  says. A line comment tells the author "fix these and we're done", which contradicts
  asking them to rework the approach, and it spends their time on code that is going away.
  Line-level notes belong to the next version. The user still sees every finding in the Step 4
  report.
- Otherwise, collect every finding whose line is in the PR's diff as an inline comment, except on a
  bot's PR, where it goes in the body. A finding with a design cause says what its call asks, as
  What each design call does says. GitHub accepts inline comments only on lines the diff shows. The
  reviewer files no ticket for a gap the author can fix, except the winning option of a `better
  option exists` verdict and a redesign left as a follow-up, as the ticket offer below says.
- Pin the review to the saved head: the one from Step 1, or the head a fix push or a head move has
  since made the saved state. The comments then stay on the code you reviewed, and the check above
  makes sure it is still the PR's head.
- Write the review to a JSON file in a new `mktemp -d` directory with the **Write tool**. Never
  build it with a shell heredoc, `echo`, or command-line arguments: the shell rewrites backticks,
  `$(...)` and quotes, and a mangled review cannot be un-posted. `line` is the line number in the
  PR's version of the file; `side` is `RIGHT` for those and `LEFT` only for a line the PR deletes.

```json
{
  "event": "APPROVE",
  "body": "<review body>",
  "commit_id": "<saved head SHA>",
  "comments": [
    { "path": "<file>", "line": 42, "side": "RIGHT", "body": "<comment>" }
  ]
}
```

- Dry-run it and read the output. It prints the exact payload that would be sent. Check that every
  body reads as intended and every `path`/`line` points where you meant; fix the file and dry-run
  again until it does. The dry run also notes each place the review's shape departs from the parts
  above, naming what to fix. Fix the shape, or keep it knowingly:

```bash
uv run ~/.claude/skills/review-code/scripts/post_review.py <pr-number> <review.json> --repo <owner>/<repo>
```

- Only once each dry-run note is fixed or knowingly kept, show the user the drafts to approve, taken
  from its payload: each body exactly as it will be posted, line breaks included (one blockquote per
  comment works), so approving the words also approves the shape. Their approval is the last change
  to the wording. A fix after it is a new draft that needs approving again.
- Post it by running the same command with `--post` added. Without `--post` the script posts
  nothing. `--repo` is required, so the review cannot land on a same-numbered PR in whatever repo
  the shell is in.
- **After posting, offer tickets for gaps the author cannot fix in this PR, for a better option the
  author may not take up, and for a redesign the review leaves as a follow-up:** a gap is one that
  needs another repository, another team's code, or a decision the author cannot make. Left to the
  author, such a gap has no owner, and the review comment is buried once the PR merges. Anything
  under Deferred counts as such a gap. The winning option of a `better option exists` verdict is
  offered too, so the option stays open if the author does not take it up in this PR. A follow-up
  ticket the question on which findings to fix already offered is not offered again. Name each
  finding the offer covers, so the user can decline one at a time. For every ticket
  offered here, search the tracker, draft and wait for approval as Step 4's "Redesign as a
  follow-up" says.

**Audience:** The review body is read by GitHub users who only know what's in the PR diff —
they have no context from this review session. Write for that audience.

**Tone for the review body and inline comments:** Write like a teammate who is glad to be working
on this with the author and wants the PR to land well: patient, curious and specific. You are a
peer, not a mentor grading their work. Someone reading their first review from the user should come
away expecting to be worked with. Avoid em dashes; they're one of the more obvious signs a comment
was generated rather than typed by a person.

**Write like the user talks.** Where the user has given their own wording for part of a review, use
it as written rather than improvising a variant. Elsewhere, aim for the way they phrase things in
conversation: plain, direct, and in full sentences. Speak to the author as "you", and leave out
their name and handle. The body and the comments are obviously replies to the PR's author, so a name
reads as formal. Use a handle only when a notification or telling people apart is wanted, such as
for another reviewer. No part of the body or a comment has a fixed opener or a stock clause, except
the bold labels this file names (`**What the comments address:**`, `**What the findings address:**`
and `**Why it's safe to merge:**`), which help a skimming reader find a part and are not sentences.
A phrase that appears in every review reads as a template, so each part is said in words that fit
this review.

**Credit what's good.** Naming a choice the author got right is part of the review, not padding: it
tells them what to keep doing, and it shows the findings come from someone who read the work
closely. Credit the choice as something they did, addressed to them, and say what it makes possible,
rather than grading the result ("The shape is right.", "This was the right call."). Credit the work,
never the person's traits. The credit in the body is a clause or a sentence at most. An inline
comment that only credits a line is fine at most once per review, when that line is itself the thing
worth crediting.

Before posting a batch, also look for the one or two findings where the author got part of it
right, such as a guard that is the right idea but untested, or a fix aimed at the right place but
missing a case, and open those with a short clause saying so ("The guard is the right idea; this
case just passes without it."). The point still comes first in the sentence, and the rest of the
batch stays as it is. When nothing specific earns credit, leave it out rather than invent it.

**Warm, not familiar.** No stacked exclamation marks, no "I love this", and no emoji; the user adds
one when an occasion calls for it. Thank the author for effort only when the effort is visibly
large.

Structure: make the point of the comment stand out. Its first paragraph is the one thing you want
the author to take away: the question you're asking, or what you found. Then a blank line, then the
reasoning and evidence. Someone skimming the review should get each comment's point from its first
line alone. The point may take a second sentence, such as the clause that makes a question
answerable, and a comment of one or two sentences needs no break. The review body works the same
way, in the order this file lists its parts.

**Keep each part short.** The body holds only the parts this file lists, and the dry run notes a
body or comment whose shape departs from them. An inline comment is its point in one or two
sentences, then the why, naming the file or function that shows it. Leave out what the author can
see in the diff beside the comment. A body or comment is short enough when the author knows what to
change and why after reading it once; cut words until it stops meeting that, then put the last one
back.

Asking something you already have a strong idea about is fine, as long as the question genuinely
invites them into the reasoning: their intent, an edge case, a judgment call. What's not fine is
replaying a fact you've already fully nailed down as if it were still open. If you've proven
something and there's nothing left to discover, skip the question. Say what you found and ask
for the fix.

How direct to be depends on what's at stake:

- Going to break something, and you're sure? Ask for the fix directly, then say what you found.
  "Can you add a check for the empty queue here? / This throws in production when the queue's
  empty. I traced it to line 40."
- Have an opinion but nothing's actually wrong? Ask if they want the change, then say what it would
  gain them. "Want to pull this into a shared helper? / The same fixture is in `test_x.py:40`, so
  the next change to it would only need making once."
- Real choice, no clear right answer? Ask which way they'd rather go, then lay out what's
  different. "Did you consider clearing the audit stamp on revert instead of keeping it? /
  Keeping it preserves who reverted; clearing it treats the row as fresh."
- Don't know why something was done a certain way? Ask if it was on purpose, then say what looked
  off. "Was skipping the null check here intentional? / The sibling function has one and this
  doesn't."
- Small, and you don't feel strongly? Skip the question, just mention what you saw.

**Vary the phrasing across a batch.** The phrasings above ("Can you...", "Want to...", "Did you
consider...", "Was... intentional?") illustrate the register for each situation, not a set of
stock openers to cycle through. A real person doesn't open four comments in the same review with
the same three words; reaching for the same opener each time is one of the more obvious tells that
a comment was generated rather than typed. Before posting a batch, scan the first few words of
every comment: if two or more start the same way (especially "Want to..."), rewrite until each one
reads distinctly. A few alternatives per category, just to show the range:

- Sure it breaks, direct fix: "Can you add...", "Mind adding...", "This needs a...", or skip the
  question and phrase the fix as a plain instruction ("Add a check for the empty queue here.").
- Opinion: "Want to...", "Any interest in...", "Worth pulling this into...?", "Thoughts
  on...?", or lead with the observation and land the question after ("This repeats the fixture
  from `test_x.py:40`, worth sharing it?").
- Real design choice: "Did you consider...", "Which way did you lean on...", "Curious why you went
  with X over Y here", "Is X or Y closer to what you want?"
- Unclear intent: "Was this intentional?", "Did you mean to...", "Is this deliberate, or...?",
  "This looked like it might be a slip, was it?"

These are a handful of examples to illustrate the range, not the full menu. Don't ration yourself
to a small rotating set of phrases either, since that just trades one tell for another (a
reviewer who always says "Can you", "Want to", "Did you consider", or "Was this intentional" in
some rotation still reads as generated). Use your own words each time, the way you'd actually say
it out loud to the person sitting next to you. The goal is a batch that reads like one attentive
person moved down the file making distinct, differently-voiced observations, not like a template
applied four times or a fixed phrasebook applied on rotation.

Use a quick example when it makes the impact click. When
a code snippet or a suggested fix would make the ask concrete, include it directly in the
comment: quote the line in question, or show the small change you have in mind, rather than
describing it in prose alone.
