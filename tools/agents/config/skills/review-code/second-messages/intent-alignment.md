# Intent Alignment: second message

The designs file your message names holds the designs this change was approved on. Compare the code
with them, and leave your saved file as it is:
1. Take each thing the designs state in turn, within the parts this change builds: each type and its
   fields, each function, each assertion and where it sits, each failure, what each prompt or
   message says, each test, each file and each observable behaviour.
2. A departure is a place where the code does something else or leaves it out, and nothing in the
   file records the change. Say what the design said, what the code does and the property it breaks.
3. A departure that breaks a property is a finding. Put the rest in one finding whose fix is to
   record them on the ticket, or in a commit message when there is none.
4. Never drop or soften a saved finding because a design chose what it is about. Keep it, and say
   the design chose it.

Report your saved findings and summary first, unchanged, then the departures, then one line naming
each design you compared.

Save this report as `intent-alignment.md`, as the save rule says.
