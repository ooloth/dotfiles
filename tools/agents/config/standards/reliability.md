# Reliability

Reliability belongs to safety: a system that stops doing its job when something
outside its control fails harms everyone who relies on it, and one that stops
without anyone noticing harms them longest. What is outside its control
includes time passing, such as a certificate that expires or a disk that fills
while nobody is changing anything. At its maximum:

- **Safety:** every failure the code does not control, such as a dependency
  that is slow or down, a process that dies or a credential that expires, ends
  in an outcome the code chose, within a time it chose, and work that does not
  need what failed carries on. Once the cause has passed, the system recovers
  without a person, and a failure it cannot recover from reaches a person.
- **Performance:** a failure costs a waiting caller no more than the deadline
  it set, and costs the system no more than redoing the work that failed. What
  handles failure, such as timeouts, retries and health checks, costs the
  healthy path nothing a user can notice.
- **Experience:** from the code and the operator document alone, an operator
  can tell what the system does when each dependency fails and what stops
  working on which date, without having watched it fail.

## Must

**Every call that waits on something outside the process has a timeout.**
A call such as a network request, a database query, a subprocess or a wait for a
lock another process holds gives up after an explicit limit, so an unanswered
call does not block forever. The limit is chosen for the call rather than left
at the runtime's default, which is often no limit at all. The limit bounds the
whole call, from the moment the caller starts waiting, for a connection
included, to reading the last of the answer, not only each wait for the next
piece of it, so a dependency that answers a little at a time cannot hold the
call open indefinitely. Giving up also stops what the call started, such as a
subprocess's own children, so that work cannot carry on after the caller has
moved on. A connection with no expected end, such as a subscription, has a
limit on how long it may stay silent instead. A wait meant to last until a
person acts, such as a program given the terminal, or for the life of the
process, such as a server waiting for its next connection, is outside this
claim where the code says that it is one.

**Work that can outlive its caller runs under a deadline enforced where it runs.**
A timer held only by the caller, such as one in a client that starts a
container or submits a remote job, ends when the caller does. A caller killed
outright, such as by its own supervisor's timeout, never gets to stop the work,
and work its death does not reach, such as a container, a detached process or a
remote job, runs on. So that work runs under a deadline of its own, and the
caller's timeout, which the claim on calls that wait requires, is longer, as
the Should on supervised operations describes. Inside a container, the process
the deadline signals is not PID 1. The kernel delivers a signal to PID 1 only
when PID 1 has a handler for it, except SIGKILL and SIGSTOP sent from outside
the container, and no handler can catch SIGKILL, so a deadline inside the
container that signals PID 1 cannot force it to stop. An init process that runs
as PID 1, such as one the container runtime adds, keeps the work off it. When
the deadline fires, the work leaves a record where it runs, such as a log line
or an exit status the platform keeps, because the caller that would have
reported it may be gone. Work with no expected end, such as a stream, has a
limit on how long it may stay silent instead, and work meant to last until a
person acts or for the life of the process is outside this claim where the code
says that it is one.

**A timeout is measured by the clock, not by counting.**
A deadline compares elapsed time with a limit. A loop that stops after a fixed
number of polls or retries waits that number times the cost of one pass. That
cost grows when the machine is busy or the dependency is slow, which is when the
timeout matters most. A poll interval sets how often a loop checks, not how long
it waits, and a cap on attempts bounds the work, not the time. Where the clock
is coarse, such as a shell's whole-second counter, a reading can be almost a
second off: a counter that reads 5 may have counted anywhere from just over 4 to
just under 6 seconds. So a deadline on such a clock fires only once the reading
is past the limit, not when it reaches it. A monotonic clock is used where one
exists, so a change to the system time does not move the deadline.

**Transient and permanent failures are distinguished.**
A failure that may succeed on a later attempt, such as a network timeout, a
rate limit or a service that is briefly unavailable, is handled differently
from one that will fail the same way again, such as invalid input, a missing
record or a rejected credential. Retrying a permanent failure wastes resources
and delays the error the caller needs.

**A retried or redelivered operation has the same effect however many times it runs.**
A retry after a timeout cannot tell by itself whether the first attempt took
effect, and a queue may deliver the same message twice. So an operation that
changes state, such as a charge, a sent message or an inserted row, and that
may be retried or redelivered is safe to repeat, and a repeat reports the first
attempt's success rather than a conflict. Ways to make it so include a key that
stays the same across attempts, which the receiver uses to drop duplicates; a
write that applies only if the state is still what the first attempt read; and
a record of the operation stored in the same transaction as its effect, so the
store refuses a second one. A check for an earlier attempt's effect made before
acting is not enough on its own, because the first attempt may still be
running. An attempt known to have had no effect, such as a refused connection,
a request refused for its rate or a transaction the store rolled back, is safe
to retry without any of these. Where the receiver offers no way to drop
duplicates, such as a plain mail relay, an attempt whose effect is unknown is
retried only where the code states that a repeat is accepted, and otherwise
the code states that the operation may be lost.

**A failure path is reachable from the entry point.**
A guard counts as protection only if something that runs can reach it. One that
nothing reaches, such as a guard in a module nothing imports, in a branch no
caller can select or behind a condition that is never true, reads as protection
and provides none. Whether a raise, an exit or an early return fires at all
depends on the call graph, not on the code around it. So a guard protects
something only when a path reaches it from an entry point that actually runs,
such as a binary, a handler or a scheduled command.

**A failure path's observable effect at the process boundary is intended.**
Every failure the code raises or returns ends in an outcome a person outside the
process can see, such as an exit code, a log line, or work that continues or
stops. That outcome is chosen rather than inherited from wherever the error
happens to land. A handler that catches an error, logs it and returns a default
has decided the operation is recoverable, and code that lets an error escape to
the top has decided it is not. A command or job fails fast only when something
actually exits non-zero, and a service only when it refuses to start or the
caller gets an error. An
error swallowed three frames down leaves the process reporting success, whatever
it logged along the way.

## Should

**A timeout inside a supervised operation is shorter than its supervisor's.**
An operation that runs under a deadline set from outside, such as a database
statement inside a job or a request behind a proxy, gives up before that
deadline, so it fails with its own diagnosis and releases what it holds. An
operation killed from outside instead leaves no record of why, and work it
started can keep holding resources after the process that started it is gone.

**Transient failures are retried with bounded backoff.**
A transient failure is retried after a delay that grows exponentially with each
attempt and varies at random, so clients that failed together do not all retry
at the same moment when the dependency recovers. The number of attempts is
bounded, and the attempts together fit inside the caller's deadline. Where
several layers of a call chain each retry, their attempts multiply: three
layers that each try three times send a failing dependency 27 calls for one
request. So the bound holds for the chain as a whole, not for each layer.

**Failures are isolated.**
A failure in one dependency does not fail work that does not need it, including
the parts of a response that do not depend on it. Partial success is a valid
outcome when operations are independent. This covers what dependencies share,
such as a connection pool or a worker pool, so a slow dependency cannot use up
capacity that work for another one needs. The same holds within a process: a
fault while handling one request does not affect another request in flight, or
take down the process serving both.

**Recovery from data loss is designed, not assumed.**
Each store of state has a recovery point, which is how much recent work is lost
when its storage is gone, and a recovery time, and both are chosen and written
in the operator document. Continuous replication keeps the recovery point near
zero when a machine fails, but replication that applies each write as it
arrives copies a mistaken delete or a corrupting write too, so recovering from
those needs earlier states kept for a while, such as copies taken at intervals,
retained object versions or a log that can be replayed to a chosen moment.
Recovery also stays independent of the platform hosting the data. Otherwise a
migration away from that platform takes the recovery path with it. A restore
brings data back but does nothing about the time the system was unreachable:
backups cover data loss, not downtime, and availability needs its own
provision.

A backup is known to work only once data has been restored from it and
checked. Until then nothing shows that it holds what it should.

**Resources are released on every path, after use.**
Resources the code acquires, such as connections, file handles and locks, are
released once the work that needed them is done, whether that work succeeded or
failed. A long-running process that leaks them eventually runs out, and a
leaked lock blocks its next user at once, so every request that needs one hangs
or fails. Work cancelled
partway is one of those paths, and `async-coordination.md` makes releasing what
it holds a Must.

**A long-running process asked to stop finishes or hands back the work it holds.**
A stop signal, such as the one a deploy or a restart sends, makes a process
that serves callers or takes work from a queue stop accepting new work once it
no longer receives any, finish what it has within the platform's grace period
and return the rest to where it came from, such as a queue. Work it leaves
unacknowledged, which the queue then delivers again, counts as returned. Work
that cannot finish within the grace period is then cancelled, and the Must in
`async-coordination.md` that cancellation is respected decides how it stops. A
process that exits at once drops the requests in flight and can leave a write
half done, and deploys and restarts make that routine rather than rare.

**Work taken from a queue is acknowledged only once it is done or set aside.**
A message or job is marked complete after the work it asks for is done, not
when it is received, so a crash in between leaves it to be delivered again
rather than lost. Work that can outlast the queue's redelivery deadline extends
that deadline while it runs, or the queue delivers it again while the first
copy is still running. Work delivered again can run twice, at once or one after
the other, which the Must on retried or redelivered operations covers. A
message moved where it can be replayed, as the Consider on setting it aside
describes, counts as done.

**A scheduled job runs one copy at a time, or is safe to run alongside itself.**
Unless the scheduler skips a start while a run is active, a run that takes
longer than its interval overlaps the next one, and two runs over the same data
can each pick up the same item or overwrite each other's output. Either the job
is written so that copies running together are safe, or something keeps a
second copy from starting while one runs, such as a lock the job takes or a
scheduler that skips a start. A lock that keeps a second copy out is freed when
its holder dies, such as one the operating system or a database connection
holds for the process, and each run has a deadline, so a killed or hung copy
cannot block every later run. Where overlapping runs race
on the same records, the Must in `data-integrity.md` that concurrent writes are
safe decides.

**Everything that expires is listed with its date, and renews itself or alerts a person in time.**
Anything that stops working on a date, such as a certificate, a domain
registration, an API token or a service account key, fails on that date in a
system that works today and changes nothing, with no deploy to blame. Each one
is listed with its expiry in the operator document, and either renews
automatically or raises an alert early enough for a person to act. Automatic
renewal is still monitored, because renewal can fail silently too.

**A crashed or hung process restarts without a person, and a restart loop raises an alert.**
A process that dies stays dead until someone notices, and a system nobody is
assigned to has no one to notice. The platform restarts it when it exits and
when a liveness check fails, so a hang counts as a failure instead of looking
like a quiet process. Restarting hides a fault as well as recovering from it, so
repeated restarts raise an alert.

**A long-running process re-establishes a connection it lost, without a person.**
A connection, subscription or session a running process holds can end while the
process stays up, such as when a database restarts or a broker moves a consumer
elsewhere. The process connects again, with a delay that grows to a cap, and
keeps trying for as long as it runs, so it serves again once the dependency is
back. A process left holding a dead connection serves nothing until someone
restarts it, and its health check keeps it out of traffic without restarting
it.

**Each service has a health check that tests what it depends on.**
The check answers whether the service can do its job, by reaching what all of
its work needs, such as its database and its queue. A check that only confirms
the process is running reports healthy while every request fails. Where the
platform separates liveness from readiness, an outage of a dependency all its
work needs makes the service unready, not dead, so traffic stops without the
platform restarting it in a loop. An outage of a dependency only some of its
work needs shows in the check's answer and leaves the service ready, as the
Should that failures are isolated requires.

**Stored data that grows has a bound.**
Stored data, such as logs, tables, object storage, disks and queues, grows for
as long as the system runs, and an unwatched system runs for a long time. Each
store has a retention rule that removes what is no longer needed, or an alert at
a threshold below its capacity. A full disk stops a system nobody changed.
`privacy.md` bounds how long personal data is kept, and this claim bounds how
large every store grows, personal data included.

**A bound the system relies on holds whichever optional packages are installed.**
Where a library picks its own implementation from what it can import, such as a parser or an event
loop, and the bound depends on that pick, the code pins it. A test checks the bound with each
package that would change the pick installed. Where the test environment can't hold that package, a
test checks the pin at the library's boundary instead, and the change says why.

**Each workload declares the CPU and memory it may use.**
Declared amounts, such as a container's CPU and memory requests and limits,
let the scheduler place the workload by what it reserves and keep it from
starving its neighbours. Without them, a
memory leak takes down whatever shares its machine, and the failure shows up in
a component that did nothing wrong.

**Each workload's memory use is compared with its declared amounts while it runs, and a person
hears before use reaches the limit.**
A limit set once goes stale as the workload's data and traffic change, and a workload that outgrows
it is killed and restarted, often on every start once its data no longer fits. An alert on use
nearing the limit, and on each kill for exceeding it, reaches a person while there is still room to
act. A new value comes from the workload's measured use at the time it is set, from a query or a
recommender reading that use, rather than from a guess or a figure recorded once.

## Consider

**A needed dependency that is down is replaced by a stale or default value where one would serve.**
When a dependency the work needs is unavailable, the system can answer with a
substitute, such as the last value it cached or a documented default, rather
than an error. Whether a substitute serves depends on the caller: a stale
exchange rate may do for a displayed price and not for a charge. Where a
substitute is used, the degraded behavior is defined, not accidental. Where the
rest of the work does not need the dependency, such as a page whose optional
panel fails, the Should that failures are isolated covers it.

**Calls to a dependency that keeps failing pause for a period.**
When a dependency is consistently failing, requests to it are suspended for a
period rather than repeatedly attempted, and callers get an error at once
instead of waiting out a timeout. This saves each caller the wait and gives the
dependency time to recover. Where the calls waiting on the failing dependency
hold capacity other work needs, such as a shared worker pool, the Should that
failures are isolated covers it, and pausing the calls is one way to meet it.

**Work beyond capacity is refused early rather than queued until every caller is slow.**
A service that accepts everything sent to it during a spike makes every caller
wait, and callers that time out and retry add load on top. Work that waits in an
unbounded queue past its caller's deadline is then done for nobody. Refusing the
excess at once with an error that says to retry later, or holding it in a
queue short enough that work in it still finishes within its callers'
deadlines, keeps the work the service does accept within its deadlines. The
Must in `correctness.md` rules out an unbounded queue inside one process, and
the Should in `async-coordination.md` bounds each pool's concurrency; this
claim covers how much a service accepts from outside.

**A message that cannot be processed is set aside where it can be replayed.**
Where work arrives through a queue, a message that fails every retry, or that is
rejected as one that can never succeed, moves to a dead-letter queue instead of
being dropped or retried forever. The dead-letter queue raises an alert when it
holds anything, because each message there is work the system accepted and
never did.

## In scope

- Source files that wait on something outside the process, such as a network
  request, a database query, a subprocess or a lock another process holds
- Code and configuration that start work in another process or on another
  system, and what stops that work
- Queue consumers, scheduled jobs and the code that handles a stop signal
- Code and configuration that accept work from outside, such as request
  handlers and their limits on concurrency and queue length
- Code that acquires and releases resources, such as connections, file handles
  and locks
- Entry points and the call graph reachable from them, for the two claims about
  failure paths
- Sites that raise, exit, or return early on failure, wherever they sit
- Deployment and infrastructure config, such as restart policies, health and
  liveness checks, stop grace periods, resource limits, queue settings and
  retention rules
- Stores of state, their backups and replicas, and what the operator document
  says about recovery and expiry
- Certificates, domains and credentials, and how each one renews

## Out of scope

- Calls to in-process functions, except where a failure path passes through
  them
- Test code using mocked or stubbed external dependencies
