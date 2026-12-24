# Performance

Performance is how little anyone waits on the path they wait on, and how little of the machine's
time, memory, network and battery the work spends, as `decision-making.md` defines it. At its
maximum:

- **Safety:** what the work costs stays bounded for every input a caller can send, so no input, load
  or wait stalls the system or exhausts a resource, and a faster path returns what the slower one
  would.
- **Performance:** every path someone waits on costs only the round trips and computation its answer
  requires, at the limits physics sets for the network and hardware it runs on, whatever design
  would reach them. It is judged at its slowest cases, and a process waiting for something spends
  nothing while it waits.
- **Experience:** code is as simple as the need allows, and where it is not, the count or
  measurement that justified the complexity is recorded where a maintainer will find it, so they
  can tell whether it still pays for itself.

## Must

**A design records what each path and store it adds will cost.**
The largest costs, such as the algorithm, the data layout and the number of round trips, are set by
the design, and they get more expensive to change as code is built on them. A path here is a
request, job or command that a caller waits on or that handles data which can grow, such as an
endpoint, a scheduled job or a consumer of a queue. A flag on an existing command, or a dependency
used only in development, adds none. A design that adds a path or a store, whether in a design
document or in the description or commit message of the change that builds it, estimates what each
costs at the scale it must handle and on the worst input it accepts, in round trips, data moved,
data stored, memory held and computation. One estimate, in either place, is enough. A cost that does
not bind gets a reason instead of a number, and one reason can cover several costs, such as that
nothing on the path grows with its input. Code read on its own, without the design or change that
added it, is not graded against this claim, because its record may sit where the reader was not
given it.

**A design adds no network hop it could avoid unless the hop buys a property nothing else
provides.**
A hop costs safety and performance, and through them experience. It adds latency to every operation
that crosses it, a failure mode that can stall rather than fail, and often a capacity ceiling
someone else sets. So an option that adds one names the property it buys. A property here is one
the system is required to have, such as a latency it must meet or data it must keep, as
`decision-making.md` derives them, and a gain such as a higher cache hit rate counts only where such
a requirement needs it. A saving in money or effort is not a property. Nor is a benefit the system
already owes by other means. The tell is a hop justified by price, by convenience, or by something
another requirement already delivers.

**Algorithmic complexity is justified, and judged at the worst input a caller can send.**
Operations over large or unbounded inputs use algorithms whose complexity is appropriate for the
expected scale and no higher than the task requires. Work that must read every element is linear at
best, and a lookup or a check on a bounded part of the input needs less. Where someone else controls
an input's size or shape, such as a client, a library or another team's data, the cost is judged at
the worst input they can send, not the typical one. A cost that is fine on real traffic but
quadratic on a crafted input is a denial of service. Two things bound it: a method whose proven
worst case is affordable at any size the input can reach, or a cap on the input's size, applied
before the work starts, at which the worst case is affordable. Costs that hide behind a single line
are examined like a nested loop, such as a backtracking regular expression, a recursive parser, or
string building that copies on every step. A cost paid on a shared path, such as an event loop, a
lock or a hook that runs on every request or log entry, is paid again by everything waiting on that
path. Work that grows quadratically or faster with an input that can grow names what keeps it
affordable beside it: the proven method, the cap, or, for an input nobody outside the code
controls, the reason it stays small. A sort or another standard method whose cost grows as n log n
needs no such note.

**Complexity added for speed carries the count or measurement that justified it.**
Code is as simple as the task allows unless something shows that the simple version is too slow. For
a cost that follows from structure, such as the number of round trips, the number of calls, or how
an algorithm grows on the worst input, a count is enough, and the design's estimate can be that
count. So a cache, a batched call or concurrent calls are justified by the round trips or calls they
remove. A count the code itself shows, such as two independent calls started together, one query in
place of one per item, or a cache that answers repeat requests without the call it wraps, needs no
comment. For anything else, such as a constant factor, a hand-written data structure, an object
pool, or a cache that saves computation rather than calls, a profile or a benchmark shows where the
time goes, and the record gives what was measured, on what input and hardware, how many runs, and
the figure for each form. The reason sits in a comment beside the code, stated as it is now, such as
"the plain form takes 40 ms on a 10,000-row page and this one 3 ms", and the full record may sit in
the change's description or commit message. A one-line memo from the standard library over a
function that reads nothing but its arguments adds no complexity a reader must carry, and needs no
record. Complexity added on a guess costs every later reader and may buy nothing.

**A cache's key holds every input its cached result depends on.**
A cache hands back an earlier answer in place of computing a fresh one. When its key leaves out an
input the answer depends on, such as the user, the locale or a flag set for each caller, one caller
gets the answer computed for another. That answer is wrong for them, and when it holds someone's
data, it is a leak. An input here is a value that can differ between two callers at the same moment,
such as an argument, the current user or tenant, or the locale. A value that is the same for every
caller at any one moment, such as today's date or a flag the whole process reads from a flag
service, is not an input: it changes over time, and the claim on staleness covers it. A cache kept
for one caller only, such as one held on a per-tenant object, needs no caller in its key. A key
built from several inputs keeps them apart, so two different sets of inputs never make the same key.

## Should

**A change to a path someone waits on, or whose data can grow, leaves it costing no more than the
least it could, except where a named reason explains the difference.**
The least is set by the answer the path has to give and by the physics of the hardware and network,
and by nothing the system has chosen. The framework, the language, the storage, the process
boundaries, the layout of the data and the layers between them are all choices, so none of them
counts as unavoidable, and a path that is as fast as its current design allows can still be hundreds
of times slower than the least. What remains is the round trips that must wait for one another, the
data that must move or be read, and the computation over it, each at the full rate that network,
disk, memory or processor can reach, with the data laid out to suit it and every spare core in use.
What similar code costs, or what is usually fast enough, says nothing about it. What the path costs
now is counted or measured on the same input, and at the slowest input it accepts. Each part of the
difference that someone would notice there, as a wait or as resources used, is either removed or
kept for a reason the change records. A layer is kept for what it gives this system now, weighed
against everything removing it would save, including code that exists only because the path is slow,
such as a cache. Code read on its own, without the change that wrote it, is not graded against this
claim, because its record may sit where the reader was not given it.

**Work a path repeats with the same result is done once and reused, where each repeat costs a round
trip, a subprocess, or a large read or parse.**
A value that does not change between passes of a loop, and that costs one of these, is computed
before the loop. A query that a request issues twice for the same rows, where the request has not
itself changed those rows in between, is issued once. A value that is the same on every run, such as
a tool's install path that a shell's start-up script looks up each time a shell opens, is worked out
ahead of time and read from where it was saved. A result kept this way is a cache, so the claims on
caches apply, and so does the Must on complexity added for speed. A cache with a stated rule for
staleness is the documented exception to `data-integrity.md`'s Shoulds on derived values, and that
rule bounds how far it drifts. Work cheaper than these, such as a string operation inside a loop,
follows whatever reads most clearly.

**A cache names what makes an entry stale, and serves no entry older than its readers can use.**
An entry is refreshed or dropped by a rule the code states, such as a time limit, a version in the
key, an event from the source, or a lifetime no longer than the data stays valid, such as one
request or one run. A time limit is no longer than the age of answer its readers can act on, so a
cached permission or session check expires within the delay the system allows a revocation to take.
A result that depends on code or settings, as well as on its inputs, has their version in its key or
its rule, so a deploy that changes the computation does not keep serving the old answer. A
computation that began before an entry was dropped does not store its answer after the drop. A store
of content under its own hash needs no rule, and neither does a memo, kept for one process, of a
function that reads nothing but its arguments. A cache with no rule serves an old answer for as long
as it lives, and nothing reports that it did. How many entries a cache may hold is
`correctness.md`'s Must "Loops and recursion have fixed upper bounds", which caps accumulating
collections.

**A hot path allocates once what it would otherwise allocate on every call.**
A hot path is one that a profile or a count shows taking a large share of the time, such as a
parser's inner loop. On it, a buffer or object is allocated once and reused, rather than allocated
on every call: sized ahead of time where its size is known, and grown and kept where it is not. Each
allocation costs time and, in a runtime with a garbage collector, collection work later. A reused
buffer serves one call at a time, such as one per thread or worker, and is cleared so nothing from
its previous use can be read. Elsewhere, allocation follows whatever reads most clearly, under the
Must on complexity added for speed.

**A loop makes no query, API call or subprocess per item where one batched call could serve them
all.**
Each call pays a round trip or a process start, so a loop over n items that calls once per item, the
N+1 pattern, waits n times where it could wait once. Where the store, service or tool offers a
batched form, such as a query on a list of keys, a bulk endpoint, or a command that takes many
arguments, the loop gathers its keys and makes one call. Where it offers none and someone waits on
the loop, the calls run at the same time, under the claim on independent waits. A call that crosses
no process or network boundary, such as a query against an embedded database, pays no round trip
and is outside this claim.

**Data is filtered, counted and joined where it is stored, and a read of many rows fetches only
what its caller uses.**
Moving rows to the application to discard most of them costs the transfer, the memory and the
decoding of each one, and the cost grows with the table rather than with the answer. So the work
happens in the store, such as counting with a count query rather than fetching every row, or
filtering in the query rather than in a loop over its result. A read of many rows, or of a row with
a large field, names the columns or fields its caller uses. A small, bounded table read once and
filtered in memory several times saves round trips and is outside this claim. Where the store
cannot do the work, such as a filter on a value only the application computes, and the data can
grow without bound, the read falls under the claim on large datasets.

**Large datasets are paginated or streamed.**
An operation that reads or returns a result set or a file that can grow without bound does so in
pages, with a page size the code caps, or as a stream, so the memory it holds is bounded by the page
rather than by the data. Fetching everything into memory is not the default for a collection that
can grow.

**Code that waits for something to change blocks on a signal or sleeps between checks, rather than
spinning.**
A loop that checks a flag, a file or a status again as soon as the last check returns keeps a core
busy for the whole wait when the check returns at once, and floods the other side with requests
when the check crosses a network. That holds for another thread's flag as much as for another
process's file. Where the other side can signal, such as through a file-system event, a pipe, a
process exit, or an event or condition variable between threads, blocking on the signal with a
timeout sees the change soonest, and the waiter checks the state again on every wake. In async
code, the waiter awaits the signal rather than blocking its thread. Sleeping between checks also
meets this claim, for an interval set by how soon the change must be seen and by what the other side
can serve, and it is the way to wait where the only blocking form takes no timeout, such as a file
lock. A check that itself waits, such as a long poll, is not spinning, and nor is a brief spin
before blocking inside a lock's implementation. `reliability.md` covers how long the wait may last
in total.

**Independent waits on a path someone waits on run at the same time, not one after another, where
running them together is safe.**
Two network calls, queries, subprocesses or slow file reads that do not need each other's results
cost the slower of the two when they run together, and the sum of both when they run in turn. So on
a path a caller waits on, independent waits start together, within the bounds
`async-coordination.md` sets on concurrency and the rate the called service allows. Some waits keep
their order although neither uses the other's result, such as a permission check and the work it
guards, the queries of one transaction or one database session, and work that shares state. A local
read too short to notice, such as a small configuration file, gains nothing from running beside
another.

**A measured memory figure names the counter it was read from, and a figure for what a process
holds comes from the operating system's count of the process's physical memory.**
A figure with no counter named cannot be checked, and the common counters disagree. Naming a call
that returns several counters, such as a runtime's memory-usage function, does not name the counter.
A library's own size report can count a shared object once per reference, such as a dataframe's deep
memory count, which counts a string once for every row that points at it even when the rows share
one object. Resident set size misleads too: on some systems, such as macOS, it leaves out memory the
system has compressed. So a figure a decision rests on is read from the operating system's own
count, such as `footprint` or `vmmap --summary` on macOS, the sum of `Pss` and `SwapPss` in
`/proc/<pid>/smaps_rollup` on Linux, or the anonymous memory of a container's memory group, and the
record names which counter it read. A container's working set, as Kubernetes reports it, also counts
file cache, so a step that reads large files raises it. A figure for growth is read before and after
the step, and a figure that sets a limit is the peak during the step, such as `footprint`'s peak or
the memory group's `memory.peak`. Whether freed memory an allocator keeps counts in the footprint
depends on the platform and the allocator, so a drop measured on a laptop is confirmed on the
deployed system before it is relied on.

**A path someone waits on reads a process's memory from counters the kernel keeps, never by walking
the process's pages or objects.**
A walk visits everything it measures, so its cost grows with what the process holds. Reading
`/proc/<pid>/smaps_rollup`, as psutil's `memory_full_info()` does, took about 2.6 ms per GB of 4 KB
pages in a Linux container, which comes to close to a second for a process holding a few hundred GB.
A dataframe's deep memory count visits every object its columns point to in the same way. RSS, the
peak since a reset (`VmHWM` after writing `5` to `/proc/self/clear_refs`) and a container's memory
group (`memory.current` and `memory.peak`) are counters, and each costs microseconds whatever the
process holds. A figure only a walk can give, such as PSS or USS, is taken where nobody waits, such
as once as a worker starts.

## Consider

**A user-facing operation has a latency budget, set at a percentile.**
An operation a user waits for, such as a page load, an API response or a search, has a target
latency, expressed at a percentile rather than as an average. A user experiences the slow request,
not the mean of all requests, and an average conceals the tail that gets noticed. Regressions
against that target are caught before shipping.

**CPU-bound work on a path someone waits on, when it splits into independent parts, runs on several
cores where the machine has cores to spare.**
Parts that do not need each other's results, such as pages rendered from one document or files
parsed from one archive, take the longer of the slowest part and the total divided by the cores when
they run together, and the sum of all of them when they run in turn. Running them together costs
coordination and makes a failure harder to follow, so the time saved on the slowest case is weighed
against that cost, and work done one part after another on such a path is the case this claim
raises.

**Work whose result the waiting caller does not need runs off their path.**
Work done after the answer is known, such as sending a notification or recording an analytics event,
adds its time to the caller's wait though they never see its result. Moving it to a queue or a
background task cuts the wait but adds a way for the work to be lost, so the time saved is weighed
against what losing it would cost. Work the caller relies on is not of this kind, such as an audit
record that `data-integrity.md` puts in the same transaction as its change, a revocation the
response says is done, or an update the caller's next request reads.

## In scope

- Design documents and change descriptions that add a path, a store or a dependency, or that report
  a measurement
- Design choices that place work, data or a dependency across a network
- Paths a user or caller waits on, and their latency targets
- Loop bodies
- Database query sites
- Reads of large or unbounded data
- Hot-path functions and the memory they allocate
- Caches and the keys they store results under
- Code that waits for something to change, such as a polling loop

## Out of scope

- Test code not on production execution paths
- One-off scripts without performance requirements
