# Removed Knowledge

Question: For each statement the change removes, is it true at the head, needed by a reader to act
correctly, and stated nowhere else at the head, including in the code?

**Answer statement by statement first, then report every issue you would act on, most severe first,
one or two lines each. List the removals you judged safe as the instructions say. If the change
removes no prose, say so in one sentence and stop.**

Instructions:
1. Read `~/.agents/standards/README.md`, then `~/.agents/standards/documentation.md`, in particular
   the Musts "Comments and documents describe the present", "A rule is stated without the incident
   that produced it" and "History survives only as a forward-facing instruction". They describe
   removals that are correct.
2. Run the diff command from Context with `-M`, so a moved file reads as a rename. List every
   removed statement: a sentence, list item, table row or comment. Drop each one whose content
   reappears at the head, found by searching the head for its distinctive terms rather than its
   exact words. When a file's content moved into another, compare the two row by row and section by
   section, never file by file: a move that carries most of a file can still drop one row.
3. Sort each remaining statement into one of two kinds:
   - **Safe:** history or narration of how the code got here; a restatement of what the code at the
     head shows through its names, types or tests; a duplicate of text at the head (cite where); a
     description of a past state; or a claim false at the head (cite the evidence).
   - **Lost:** true at the head, read in the code; something a reader needs to act correctly, such
     as a reason, a constraint, a warning, a procedure, a symptom to diagnose by, or a guard someone
     might otherwise remove; and stated nowhere at the head.
4. For each lost statement, name where it belongs at the head: a doc, a decision record, a comment
   beside the code it explains, an invariant, or a ticket when it describes work still to do.
5. Never report a safe removal as a finding, and never recommend restoring narration or a
   restatement of the code.

For each issue: removed text (file:line at the base) | why a reader needs it | where it belongs at
the head. Then each safe removal in one line with its kind, or, when there are more than 30, a count
per kind with three examples each.
