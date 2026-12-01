# Dependencies

A codebase has healthy dependencies when every library earns its place,
is trustworthy, and does not accumulate unexamined risk over time.

## Must

**Each dependency is justified.**
A dependency earns its place by covering ground that would be unreasonable
to reimplement, and one that has stopped covering it is removed. Before
adding one, existing dependencies and standard library capabilities are
considered. The cost — a transitive dependency tree, a maintenance
obligation — is weighed against the benefit. The cost that persists is rarely the integration,
which is paid once. It is the second model of the world now being carried:
another vocabulary, another set of failure modes to recognise, and another
place to look when something breaks.

## Should

**Every package the code imports directly is declared in its manifest.**
A package that arrives only because another dependency requires it can
disappear when that dependency changes, and the import then fails at run
time rather than at install. When the import sits behind a guard that
degrades gracefully, the failure is silent and its message names the wrong
cause. Declaring the package, or the extra a library publishes for it,
makes the resolver keep it. A check such as `deptry` for Python or
`depcheck` for JavaScript compares imports with the manifest in CI, and
catches the next undeclared import as well as the current one.

**Dependencies are well-maintained.**
Added dependencies have recent activity, a responsive maintainer, and no
known critical vulnerabilities. A dependency with no recent activity carries
uncertainty about future compatibility and security response.

**Dependency integrity is verified.**
Lockfiles or checksums confirm that installed versions match what was
reviewed. Dependencies come from trusted, official sources.

**Each new release of a dependency is checked for signs of a compromised publish before it is
adopted.**
A matching lockfile hash proves only that the lockfile agrees with the registry, not that the
registry serves what the maintainer meant to publish. Compromised releases share signs a lookup can
find: a publisher different from the previous release's, install scripts that were not there
before, new dependencies, provenance the previous release had and this one lacks, and a publish
date only hours or days old. A release showing any of them is read before it is adopted. An update
tool's cooldown, which holds new releases back for a few days, keeps most compromised releases out
before anyone reviews them, because they are usually found and pulled within that time. A cooldown
works only where the registry says when each release was published. uv's `exclude-newer` refuses to
resolve at all against an index that serves no upload dates, as a private mirror may not (seen with
uv 0.13.10), so there the safeguard is a version bound below the new release, with a comment saying
to lift it once the release has been out a week and been read.

**Third-party code loaded at runtime is pinned and verified too.**
A script fetched from a CDN when a page loads has no manifest, no lockfile
and no install step, so nothing confirms that what runs today is what was
reviewed — and it executes with full access to the page. An exact version
is pinned and its integrity verified, by subresource integrity, a vendored
copy, or both. A floating tag is less audited than anything in a manifest,
not more, despite feeling lighter.

**Dependencies are scanned for known vulnerabilities.**
Security audits run regularly — `npm audit`, `cargo audit`, `pip-audit`, or
equivalent. Known vulnerabilities in transitive dependencies are not silently
accumulated; they are triaged and resolved or explicitly accepted.

**Dependency and base image updates arrive automatically as proposed changes, and CI checks each
one.**
A tool such as Dependabot or Renovate opens a change for each update to the
manifest's dependencies, the container base image and the CI actions. CI runs
on each one, so a passing update can be merged by whoever looks next, and a
failing one says what broke. Without this, a system nobody is assigned to falls
further behind every month, and the eventual upgrade is one large change made
under pressure, usually because a vulnerability forced it.

**Proposed updates are batched, held back for a few days, and separated by how risky they are.**
An update tool left at its defaults opens one change per package as soon as each release appears.
That is more changes than anyone reviews, and each release is adopted before there has been time to
find out it was compromised. So version updates arrive at most monthly, and only for releases at
least 7 days old. Minor and patch updates arrive as one grouped change per ecosystem. Each major
opens as its own change, so one breaking upgrade cannot hold back the rest, and the limit on open
changes leaves room for them beside the group. Packages that only work at matching versions, such as
a framework and its lint config, get a group of their own that takes majors too, so they never
arrive half-upgraded. Dependabot's security updates ignore the version-update groups and would open
one change per package, so they get groups of their own. Those take every update type, because
Dependabot decides whether an update fits a group from the package's newest release rather than
from its fix, so a group limited to minor and patch splits off any fix for a package with a newer
major. The cost is that a breaking fix can hold up the others in that change. Code that is kept but
not run, so that it can be turned back on, gets security updates only, with version updates turned
off.

*Sourced: Dependabot's options reference for `cooldown`, `groups`, `applies-to` and
`open-pull-requests-limit`, and `SemverGroupingRules` in dependabot-core for how a security
update's type is judged. Security-update groups have not yet been seen working in a repo with this
config, because none of these repos has had a security-update job run since its config merged.*

**CI actions are pinned to a full commit SHA, and the repository requires it.**
A tag such as `v4` can be moved to point at different code, and the workflow then runs that code
with the workflow's token. Pinning each action to a commit SHA fixes the code that runs, and the
update tool proposes each new pin as an ordinary update. Once every workflow is pinned, the
repository setting that requires pinning is turned on, so an unpinned action added later fails its
run instead of slipping through.
Dependabot creates no security alerts for actions pinned to a SHA, so their fixes arrive as version
updates, and a security-update group for actions never opens a change.

*Sourced: GitHub's "Secure use" reference for Actions.*

**The platforms the system runs on are within their support period, and their end dates are
known.**
The language runtime, the OS or base image, the cluster version and each
managed service have an end-of-support date set by someone else. After it,
security fixes stop, and the provider may upgrade or remove the platform on its
own schedule. Each date is recorded in the operator document, and an upgrade is
planned before the date arrives rather than forced after it.

## Consider

**Frontend dependencies are scrutinized for bundle size.**
Added libraries are weighed against their impact on bundle size. Libraries
that cover only the needed functionality are preferred over large
general-purpose alternatives when the use case is narrow.

## In scope

- Cargo.toml, package.json, requirements.txt, go.mod, Gemfile, and their lockfiles
- Third-party code loaded at runtime: script tags, dynamic imports from external origins
- Container base images, runtime version declarations, and update tool config such as
  `dependabot.yml` or `renovate.json`
- The versions of the platforms and managed services the system runs on

## Out of scope

- Dev-only and test-only dependencies, for vulnerability triage only. A vulnerability in their
  code rarely reaches users. They stay in scope for the release-trust standard above, because a
  malicious release runs on install wherever it is installed, including developer machines and CI
  runners that hold credentials.
