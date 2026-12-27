# Design Causes

Question: Which choices does this change make, or build on, that let whole categories of problems
exist, and what would make each whole category impossible rather than fixing each instance?

**Report every choice you would act on, most severe first. List anything you considered and rejected
in one line each. If the change makes and builds on no such choice, say so in one sentence and
why.**

Instructions:
1. Read `~/.agents/standards/README.md`, then from `~/.agents/standards/type-design.md` only
   "A decision made from several conditions is made by one pure function, from a snapshot of those
   conditions to an outcome type that names every case".
2. Run the diff command from Context, and read the unchanged code around it, as much as you need to
   see the choices behind it.
3. List each choice the change makes, or adds more code or prose to, that lets a whole category of
   problems exist. Common causes, as examples and not a complete list:
   - A state machine spread across booleans, `Option`s read as state, maps and early returns in
     several handlers, where one pure function returning an outcome type would name every case
   - A rule copied in prose into several files, where one home and pointers, or a check, would hold
     it
   - A value or permission decided by matching strings, where a type or a parser would refuse the
     wrong one
   - Separate timeouts that do not add up to the one deadline the caller has
   - A lock, an order or a rule kept by convention at each call site, where a type that can only be
     got by taking the lock, or one entry point, would keep it
   - Work run in the background whose failure has nowhere to surface
   - Two derivations of one value held together by runtime assertions
   - A check that reports success when it could not run
   - A convention only prose holds, where a lint rule or a test could
4. Before saying a fix makes a category impossible, show it would: read or run enough to see it
   catches every problem it is credited with and does not fail on code that is fine, such as a check
   that would flag the tree as it stands. Where it would miss cases, say which, and call it
   narrower.
5. For each choice, find the open work that changes it. Search the project's open tickets, through
   the skill for its tracker, such as `use-gh`, `use-jira` or `use-linear`, and the repository's
   open pull requests, read-only, by the choice's nouns and the files it lives in, and read each
   result whose title or files touch the choice, and read the ticket or PR any recorded deferral of
   the choice names, whatever its state. Only an item whose author belongs to the repository's
   owner, the user or the user's organization counts as open work that changes the choice; name any
   other author's item separately, marked as not counting. Say what you searched, where, and how
   many results came back. A search that fails, or that cannot show it returned every match, leaves
   other work unknown, never none.
6. Start each command that could run long with `timeout 60`, and report within five minutes, listing
   what you did not get to. Without a limit this agent took up to 7.7 minutes and could finish last.

For each choice: a letter | the choice and where it is made | the problems it could produce, with
any instance you showed by a run or by reading | what would make the category impossible | what that
would still miss | what you ran and what it showed | the open work that changes the choice, and what
you searched.
