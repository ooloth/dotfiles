# Approach

Question: Does the stated problem name the real need, is this approach right for it, is it the
simplest correct solution, and would delivering it as several smaller changes have paid for itself?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence. End with the
approach section described below.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/code-readability.md` and
   `~/.agents/standards/code-structure.md`, from `~/.agents/standards/deployment.md` only the two
   Shoulds headed "A large change ships as thin vertical slices" and "A change couples independent
   designs only when separating them would gain nothing", and from
   `~/.agents/standards/decision-making.md` only the three Musts whose headings start "Every step
   between a decision and the problem it serves is named", "The properties a decision is scored
   against are derived from what the system does" and "Every property belongs to one of three
   categories". Use these standards as your evaluation criteria.
2. Search for project docs defining standards or preferences (README.md, CONTRIBUTING.md, docs/,
   style guides) — CLAUDE.md is already loaded. Use them to inform your review. Until your
   second message, read the project's files only at the Base ref, from the folder the Repository
   line names, with `git -C <Repository> show <Base ref>:<path>` and
   `git -C <Repository> grep <pattern> <Base ref>`.
3. Check the Problem and work out what a solution needs, reading only the code and docs as they are
   at the Base ref. Read no later commit, ticket or PR yet:
   - The Problem line is the author's framing. Read the code and docs it describes, at the Base ref,
     and check its premise: is the thing it calls broken or missing actually so, and is it the cause
     or only a symptom?
   - List the properties a solution must have, derived from what the system does, each marked
     safety, performance or experience. Keep only the properties that bind. Your Context leaves out
     the change's account of itself, so that your bar comes from what the system does.
   - For each property, trace the harm of a miss to where it ends: who is finally affected, how
     often, how they would find out, and what it takes to put right. Read it from what the system
     does. A silent harm runs for longer, which makes a bad one worse, but being silent does not
     make a small one large. This says how much standing machinery the property justifies, meaning
     the code, concepts and rules a maintainer lives with afterwards. It can justify a lot: where a
     miss does serious damage, spreads or can't be undone, the design that prevents it is the right
     one however large it is.
   - List the options a competent engineer would weigh for this problem. An option earns a place
     only if such an engineer could have chosen it. Include no change as an option when leaving the
     code as it is could beat every fix. Always include the option of no longer doing the thing that
     fails, in the cases where it fails, when the system could. Do not add a weak option to fill the
     list.
   - Save the properties and options as `approach-part-1.md`, as the save rule says, and stop. The
     rest of your instructions come in the next message.
