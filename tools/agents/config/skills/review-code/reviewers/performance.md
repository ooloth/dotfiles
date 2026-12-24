# Performance

Question: What is the least each path this change touches could cost, bounded only by the network
and hardware it runs on, how far from that is it now, and what would close the gap?

**Answer path by path first, then report every finding you would act on, largest saving first, one
or two lines each. List anything you considered and rejected in one line each. If the change touches
no path that someone waits on or whose data can grow, say so in one sentence and stop.**

1. Read `~/.agents/standards/README.md` and `~/.agents/standards/performance.md`.
2. Read the diff, then list each path it touches that someone waits on or whose data can grow. For
   each, follow it from what starts it to what the person sees, or to where the data ends up.
3. **The least it could cost.** Before looking at how the code does it, work out what the answer
   itself needs: which answers must arrive before the next question can be asked, how much data must
   move or be read, and what must be computed. Assume a design free to change everything the system
   chose, its framework, language, storage, processes and layers included. Turn that into time and
   memory at the full rates of the network and hardware it runs on, and say where each rate comes
   from. Then name the design that would come closest.
4. **What it costs now.** Count it on the same input, and at the slowest input it accepts: the round
   trips that wait for one another, how many run at once, the processes started, and the bytes and
   passes over the data. Turn the counts into time with rates the repository records or a source you
   name. Time something only when the counts leave a finding open, as a single command on the built
   checkout with `timeout 60` in front, and give the number of runs and the spread. Build no
   benchmark, and never call a deployed or outside system to time it.
5. **Where the gap goes.** Split the difference into named parts, largest first. Keep apart what
   this design could remove and what only another design could. For each, say what would remove it,
   what that would save, and what it would cost in safety or in code to maintain. Take a recorded
   reason for keeping it as a claim to check.
6. Check Context's Recorded costs and Expected effect lines, and every cache, batch or other
   complexity added for speed, against the standard.

Report within five minutes of starting, listing any path you did not get to.

Show the figures for every path, including one with no finding, as a table: path | least | now | gap
and where it goes. A gap that is large as a ratio but too small for anyone to notice is a line in
the table, never a finding.

For each issue: file:line | the part of the gap | what it costs now and what it could cost | the
claim it breaks (bold lead) and its tier, or "no claim" with the harm it causes | the fix, and what
the fix costs
