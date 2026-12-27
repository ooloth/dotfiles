# Agent Instructions

Question: Can an agent that has only these instructions follow them, in every case they claim to
cover, and end up doing what the change intends?

1. Read `~/.agents/standards/README.md`, whose Phrasing section governs every claim in a standards
   file, and `~/.agents/standards/agent-harness.md`.
2. Read the diff and list every rule it adds, changes or removes. Read each changed file in full,
   and the files it names or that name it: the global and project `CLAUDE.md`, each skill a rule
   mentions or that runs a changed one, and the permissions in `settings.json`.
3. **Follow it.** Walk each changed procedure as the agent that will run it, once for every kind of
   input it says it handles and every answer the user can give it, a refusal included. At each step
   ask what the agent has been given, what it would do next, what it does when a command fails or
   returns nothing, what it repeats, waits for or spends for nothing, and whether anyone would
   notice it going wrong. Run each command it gives that the shared rules allow.
4. **Set it beside the other rules.** For each rule, find every other rule about the same action,
   searching for the action's words such as commit, push, ask, approval, only, never. Name a case
   where following one breaks the other, where two apply and neither says which wins, or where none
   applies. Check order, and every list that defines a category a rule relies on. A conflict with a
   rule the diff did not touch is a finding when the diff introduced it.
