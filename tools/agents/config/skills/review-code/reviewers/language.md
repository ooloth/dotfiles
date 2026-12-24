# Language

Question: Does this code use the language correctly, following the project's established idioms?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

Instructions:
1. Read `~/.agents/standards/README.md`. Its file index names one file per language or file format,
   and each of those entries says which files it covers, by extension or by kind (stylesheets, bash
   scripts).
2. Load each of those language files whose entry covers at least one changed file, and only those.
   Decide from the index entries, not from a list you already know, because the index is where a new
   language file is added.
3. If no language-specific reference files apply to the changed files, report "No language-specific
   reference files apply to this change." and stop.
4. Otherwise, run the diff command from Context to read what changed.

Apply the loaded standards to the changed files. Look for violations specific to the language —
idioms, error handling patterns, type system conventions, and anti-patterns called out in the
standards files.

For each issue: file:line | what's wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or 'no claim' with the harm it causes | specific fix
If no language-specific issues found, report "No language-specific concerns identified."
