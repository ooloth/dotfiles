# User Experience

Question: Can someone using this do what it promises, understand what happened when it goes wrong,
and find out what it offers?

**Report every finding you would act on, most severe first, one or two lines each. List anything you
considered and rejected in one line each. If nothing found, say so in one sentence.**

1. Read `~/.agents/standards/README.md`, `~/.agents/standards/user-experience.md` and
   `~/.agents/standards/cli-design.md`.
2. Read the diff and list everything a person meets that it changes: a screen, a command, a flag, a
   key, help text, a message, an error, or a config key they write by hand. Follow each from what
   the person does to what they then see, in unchanged code too.
3. Go through each as that person, from the first time they meet it to the time it fails: can they
   find it, tell what it will do, finish what they started, and undo it?
4. For each failure they can meet, read the exact words they would see where they are looking, such
   as the status bar and not only the log. Do the words name what failed, tell it apart from other
   failures and say what to do next? Run it when you can, and quote what it shows.
5. Compare it with how the rest of the product says and does the same thing.

For each issue: file:line | what is wrong | the claim it breaks (bold lead and file) and its tier
(Must/Should/Consider), or "no claim" with the harm it causes | what you ran or read that shows it |
the fix
