# Deployment

Deployment is how a merged change reaches the people it serves, and how a bad one is taken back. A
deploy is the moment a change meets production's data, traffic and spend, so it bears on all three
properties `decision-making.md` defines. At its maximum:

- **Safety:** a change reaches production without breaking anything already running, cannot
  corrupt stored data or spend without a limit, and can be undone. A bad one is noticed from
  production's own signals and reversed before it does lasting harm.
- **Performance:** a change reaches production in the time its build and checks need and no more,
  a deploy makes no user wait or lose a request, and reversing one is a single action.
- **Experience:** deploying is a decision, not a procedure. Nobody coordinates, remembers a step or
  holds the order of operations in their head, and a reviewer sees each change at a size they can
  judge whole.

## Must

**Every deployment can be undone, by a rollback or by a compensating path identified before it
ships.**
A change that a plain rollback cannot undo, such as one with a migration that drops data, a renamed
config key or a dropped field, names before it ships the steps that reverse or compensate for its
effect, and what those steps cannot bring back. Data deleted because `privacy.md` requires it is not
kept so that a deploy can be undone. A change that alters stored data, a schema, a config key or an
interface records whether a plain rollback undoes it.

## Should

**Changes are small and independently deployable, and the main branch is always deployable.**
Each merge can go to production on its own, without waiting for another change
to land first. The exception is a coordinated cutover that cannot be split, such as
moving between infrastructure providers, and that exception is named in the change.

**A large change ships as thin vertical slices, each verified end to end before the next builds
on it.**
Each slice runs end to end through every layer it needs, so it can be checked by running the system
and not only by its tests. The first slice carries the assumption most likely to be wrong, usually
how an external system actually behaves, so the slices after it build on something observed rather
than assumed. A piece that nothing calls yet cannot be exercised, so parts that cannot be verified
without each other stay in one slice. A change that alters no behaviour, such as a refactor or the
expand step of expand, migrate, contract, is a slice of its own.

**A change couples independent designs only when separating them would gain nothing.**
A change can introduce decisions that do not depend on each other, such as a new data model, a
change to behaviour existing callers rely on and a new integration. Such a change is split along
those decisions when reviewing or observing them apart is worth the extra change. It is worth it
when one decision rests on an assumption only the running system can confirm, or when each needs a
reviewer's full attention. Lines changed measure this poorly: tests and fixtures are cheap to read,
and one decision spread over many files is still one decision. A split that gains neither costs a
review and a deploy and returns nothing.

**Every change passes the project's automated checks before it reaches the main branch.**
The checks the project's contributing guide lists run on every change in CI,
and a failing check blocks the merge. A check that runs only on a developer's
machine runs when that developer remembers to, so the main branch stays
deployable only as long as everyone remembers.

CI runs those checks by calling the same task-runner command a developer runs, such as
`just check`, rather than naming each tool in the pipeline config. Two lists of checks drift
apart: a check added to one is missing from the other, so a change can pass CI and fail on a
laptop, or the reverse. With one list, a check added to it runs in CI with no pipeline change.
Where CI needs a setting a laptop doesn't, such as a cap on test workers, it passes that setting
to the same command instead of keeping its own copy of the list.

**A pre-commit hook that checks or fixes the repo's files runs a check the task runner's check
command also runs.**
It uses the same installed tool version and the same include and exclude rules as that command. At
commit time it checks the staged files among those the command covers, and where the check command
runs the hooks itself, it checks every file. A hook that checks something the command doesn't runs
only for developers who installed hooks, so CI never sees it unless CI runs the hooks too. A hook
that formats with its own pinned version writes changes the command then rejects. A hook that covers
fewer files than the command lets through files the command fails on, and one that covers more
changes files the command never checks. A hook that checks the commit itself rather than its files,
such as a commit-message linter or a guard against committing to the main branch, has no
counterpart in the check command and falls outside this rule.

**The artifact that reaches production is the one that passed the checks.**
The build runs once, from a commit the checks passed on, and the deploy starts only after those
checks pass. Every environment deploys that output, named by a reference that cannot move, such as
an image digest or a version number that is never reused. A rebuild for each environment can ship
something no check has seen, because it can resolve different dependencies or a newer base image. A
deploy by a tag that can be moved, such as `latest`, can ship another build. What differs between
environments is configuration supplied when the artifact starts or is served. Where a framework
bakes values in at build time, such as a frontend bundle's public environment values, or a platform
builds from source, the change names that exception, and the lockfile, base image and toolchain are
pinned so each build resolves the same inputs. Cleanup that bounds stored artifacts, such as a
registry's retention rule, keeps the artifact that is serving and the ones a rollback may return to,
because a rollback or a scale-up that cannot pull its artifact fails when it is needed.

**Each deployed version works alongside the version before it.**
During a rollout, and after a rollback, old and new code run against the same
data, config and callers. New code reads what old code wrote, and old code
reads what new code wrote. A change to a schema, stored data shape, message
format, API or config key ships as expand, migrate, contract: the new form is
added alongside the old one, existing use moves to it, and the old form is
removed in a later deploy.

**Compatibility code serves a version or caller that exists.**
A shim, fallback or alias for an old shape of data or an old interface is written only for a
version that shipped or a caller that uses it, and is removed with the last of them.
Compatibility code for something never released keeps a second path alive that nothing
exercises.

**A new restriction on existing callers or data that no query can check in advance ships in
report-only mode before it is enforced.**
When the requests or records a new check would reject can't be listed by a query, such as old
clients, links already shared, or data whose problem shows only when it is read, the check first
ships in report-only mode. It logs each case it would reject and lets it through. A check that a
Must in `security.md` or `data-integrity.md` already requires, such as validation at a system
boundary or a permission check, is enforced from its first deploy, because letting a case through
breaks that Must. Enforcement waits until the logs have covered enough traffic to show each kind of
case, and each kind is either fixed or rejected on purpose. Enforcement can then proceed one kind at
a time. Where a query can list every violator, as with a constraint on stored rows, "Migrations
handle existing data" in `data-integrity.md` applies instead. The report-only logging is removed
once enforcement ships.

**A change that breaks consumers the team can change ships only after each of them has moved off
what it breaks.**
For example, a removed endpoint, a renamed config key or a dropped CLI flag fails whoever still uses
it. A consumer that ships in the same artifact as the producer changes in the same change, because
no version runs one without the other. Any other consumer the team can change moves first, and the
breaking change ships once none of them relies on the old form. Where a consumer deploys separately
from the producer, the Should on parts that deploy separately sets the order. A consumer outside the
team's reach falls under the claim on breaking changes in `api-design.md`, or in `cli-design.md` for
a command-line interface. A config key that systems outside the team's reach read is part of the
public interface, so `api-design.md`'s claim applies to it.

**Parts that deploy separately work in either order, or ship in a set order.**
When one change touches two parts that deploy on their own, such as a frontend and an API with
separate builds, one part runs ahead of the other for the gap between their deploys, and a browser
tab keeps its old frontend until it reloads. Each half works with the other part both before and
after the change. Otherwise the change is split into PRs that ship in sequence. The PR that adds
what the other part needs, such as a route, a field or an accepted value, is serving in every
environment before the PR that uses it, and a removal ships last, once nothing uses what it removes.

**Unfinished work ships turned off.**
Code for a feature that is not ready merges behind a flag that defaults to off,
so deploying code and releasing behaviour are separate steps. A flag that has
been fully on for all users is removed, along with the code path it disabled.

**Deploying needs no manual steps beyond the decision to deploy.**
Building, migrating, releasing, and the order those happen in, are done by the
pipeline. Each manual step is one a person can skip, do out of order or do
differently from the last person. A step that cannot be automated, such as a
change at a third-party provider, has its required order written down beside
the pipeline.

**Deploys of one part to one environment run one at a time, in the order their changes merged.**
Two deploys of the same part that run at once can finish in either order, so an older version can
replace a newer one with nothing to show it happened, and their migrations can run against each
other. Parts that deploy separately can run side by side, unless they share a database whose
migrations could run against each other. A deploy that starts while another of the same part is
running waits for it. A waiting deploy is dropped only when a newer one queued behind it contains
its change. A change that relies on an earlier one having served, such as the contract step of
expand, migrate, contract, merges only once that earlier change is serving, because a dropped deploy
never serves. A rollback is exempt from the order but not from running alone. It is one action,
such as a single pipeline command, that stops the deploy in progress where that is safe, and
otherwise waits for it, and that holds every queued deploy still containing the change it reverses
until that change is reverted or fixed on the main branch.

**A deploy that fails or stops making progress ends in a known state and reaches a person.**
Each deploy has a deadline. One that fails or passes its deadline stops, or, while a migration is
running, lets the migration finish or fail first. It then leaves the version that was serving in
place or rolls back to it, releases the deploys queued behind it and raises an alert. A
hung deploy holds up every deploy behind it, the fix included, while production's signals still look
healthy because the old version is still serving.

**A deploy refuses no request and drops no work in flight.**
Old instances keep serving until new ones pass their readiness check, so some instance is always
ready to take a request. An old instance stops receiving new requests before it stops accepting
them. Where the platform removes it from routing and sends the stop signal at the same moment, the
instance keeps accepting for a short delay after the signal. The platform's wait before it forces an
old instance to exit is longer than that instance needs to finish or hand back what it holds, as
`reliability.md`'s Should on stopping describes. A platform that kills the old instance at once
fails every request in progress at every deploy, so frequent deploys show up as a steady error rate.
An application that cannot run two copies at once, such as one that writes to a single SQLite file,
names the gap in service and how long it lasts.

**A manual step's gate names a state the system is known to enter, and the command that reads it.**
A runbook step that waits on a condition, such as a controller having seen a commit or a resource
having gone, holds only if that condition is reachable. Controllers often skip work rather than
record it. For example, a GitOps parent with pruning off runs no sync for a commit that only removes
its children, so the runbook's condition "shows the merge commit as synced" never becomes true, and
an operator waiting for it can only wait indefinitely or guess. Each gate names the field or output
that changes, the command that reads it, and the value expected, and that value is one the author
has seen the system produce.

**A deploy is checked against production signals and a regression is reversed in one step.**
After a release, error rates, latency and the system's health checks are compared
against the previous version, and those signals can tell which version produced them. A regression
reaches someone, or something, that can act within minutes, and reversing it is a single action.
Where nothing serves production traffic, such as a published library or CLI, this does not apply.

**A change made to move a measurable outcome has its signal, baseline and expected range in place
before its behaviour serves.**
The outcome can be a latency, an error rate, a memory figure, a response size, or anything else the
change sets out to move. The signal that measures it is recording before the change's behaviour
serves: it ships in an earlier deploy, or with the change while the change stays behind a flag that
is off until the baseline is taken. A baseline is taken with the exact query the after-measurement
will use, repeated over separate windows of the same length until the spread between runs shows
the noise. The expected effect is written as a range whose width comes from that noise. Where
nothing serves production traffic, such as a published library or CLI, the signal is a benchmark,
run on the base commit and on the change on the same machine.

**A measured outcome's result is recorded against its range, and a result outside it is explained.**
After the change serves, the same query runs again over windows that start after it began serving
and match the baseline's length. The baseline, the result, the delta, the range and the verdict are
recorded together, with the gap between the estimate and the result, so the team can see whether its
estimates run high or low. A move no larger than the noise is no change, in either direction. A
result outside the range, better or worse, is explained before it is relied on, because either way
the model behind the estimate was wrong. A result short of the range, a result within the noise, and
a result that could not be measured all mean the change has not been shown to reach its target. Each
of those is settled one of three ways and recorded with its reason: accepted as close enough, kept
open with follow-up work for the gap, or closed as not achievable.

**A value the system cannot read back is confirmed by its effect.**
Once a write-only value is set, such as a secret held by another service, a credential in a store
the deployer cannot read, or a header or token pushed through someone else's API, nothing shows what
was stored. A plan, a diff or a successful write proves only that something was sent. A change that
sets such a value is confirmed after it takes effect by exercising what the value enables, such as
one authenticated request through the path it secures, and reading the result. A change to how the
value is set, such as a new attribute, a library or provider upgrade, or a rotation, is confirmed
the same way. The write can succeed with a wrong value, and the old value it replaced may already
have stopped working.

**A deployed system's spend has a ceiling, and crossing a threshold below that ceiling raises an
alert.**
Hard limits, such as maximum instances, autoscaling caps and quotas, bound how
fast a runaway loop or a traffic spike can spend. A budget alert set below the
ceiling reaches a person before the ceiling is hit. The budget alert alone is
not enough, because it reports spend only once billing has recorded it, and a
runaway process can spend faster than billing reports. Where nothing deployed
can scale or incur usage charges, this does not apply.

**A migration blocks no request for longer than the application's normal variation in latency.**
A lock blocks requests both while it is held and while the migration waits to take it. A statement
waiting for a lock behind a long transaction queues every later query on that table, even when it
would hold the lock only for a moment. Some schema changes rewrite or scan a whole table while
holding a lock, such as adding a column whose default is computed for every row or building an
index without the database's concurrent option. These run in a form that takes only brief locks. A
migration that takes a lock stops waiting for it after a short limit, such as a lock timeout, and
retries. A backfill updates rows in batches, each in its own short transaction, so no transaction
holds locks on most of a table. What a migration does to the values in existing rows falls under
"Migrations handle existing data" in `data-integrity.md`.

**The deploy artifact and the local development workflow are separate decisions.**
How something is packaged for production does not dictate how it is run while
being written, and rejecting a tool for one does not decide the other. A
container may be required by the target platform while day-to-day work runs the
process directly; a build step may exist in CI and nowhere else. Conflating them makes every edit
pay production's packaging cost, such as an image rebuild. The packaged form is checked by the
production-like run that `developer-experience.md` describes, not by the edit-run loop.

**A test stage in a multi-stage Dockerfile is one the final stage depends on.**
BuildKit builds only the stages the target stage depends on ("BuildKit only
builds the stages that the target stage depends on", Docker's
[multi-stage builds](https://docs.docker.com/build/building/multi-stage/) page,
under "Differences between legacy builder and BuildKit"). So a stage that runs
tests against the built artifact, and that nothing copies from, is skipped
without a message, and the image builds whether the tests pass or fail. The
test stage writes a file once its tests pass, and the final stage copies that file, so the tests
run on every build and a failure stops the image. A cached test layer replays an earlier run's
success, so a build that has to run the tests afresh passes `--no-cache-filter <stage>`.

## Consider

**Risky rollouts have a flag.**
Changes that affect a large surface area, modify critical paths, or carry
uncertainty benefit from a feature flag that allows staged rollout and
instant kill-switch.

**Releases are verified and reverted automatically.**
Where traffic is high enough for signals to separate a regression from noise,
a canary or progressive rollout halts and rolls back without waiting for a
person. Below that volume, automatic rollback fires on noise or never fires.

**The time from merge to serving in production is known, and spent on work rather than waiting.**
A fix that rolls forward reaches users no sooner than the pipeline delivers it. Steps that wait
rather than work, such as a queue for a shared runner, a fixed delay that observes nothing, or
stages that could run side by side but run in turn, lengthen every deploy, the urgent one included.
A wait that observes the release, such as a canary's bake time, or that lets traffic drain from an
old instance, is part of the work. A pipeline whose time is recorded shows when it has grown.

**Deployed resources carry labels that make cost and ownership attributable.**
Each resource names the system it belongs to, its environment and its owner, so a bill can
be split by system and an unknown resource can be traced to an owner.
`terraform.md` states this for resources Terraform manages. It holds equally
for resources created any other way.

## In scope

- Application code that runs in a deployed environment
- CI/CD pipeline configs
- Migration files
- Deployment scripts, Dockerfiles, and infrastructure-as-code manifests
- How a change is divided into PRs, in any repo that ships through them
- Pre-commit hook config and the task runner's check command
- Runbooks and the manual steps a deploy needs
- Change descriptions that record a measured outcome's signal, baseline, range and result

## Out of scope

- Code that never runs outside a developer's machine, apart from how its changes are divided
  into PRs, the pre-commit hooks that check it, and the check command and CI that run its checks
