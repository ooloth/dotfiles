# Terraform

Infrastructure code is correct when the configuration is the single source of
truth for what exists, a reviewer can predict the effect of applying it, and
the parts the tool genuinely cannot manage are named rather than left implied.

## Must

**Secret values are not written into configuration.**
A password, key, or token appears as a reference to a secret manager or a
runtime input, never as a literal or a `default` in `variables.tf`. State
records resolved values regardless, so state is treated as a secret store in
its own right — never committed, never printed in CI logs.

**Plan output is read before apply, and destroys are noticed.**
Deleting a resource block destroys the resource. Renaming a resource address
destroys and recreates it unless a `moved` block accompanies the rename. A plan
containing an unexpected `destroy` or `replace` is a stop, not a formality.

**Resources under management are not modified out of band.**
A console click or `gcloud`/`aws` CLI mutation of a managed resource is drift:
the next apply silently reverts it, or fails. When something must be done by
hand, it is done to a resource Terraform does not own, or the configuration is
updated to match.

## Should

**IAM grants are the narrowest role that satisfies the need.**
When a predefined role is materially wider than the permissions actually
required, the least-privilege form is a custom role naming those permissions.
Reaching for the broader predefined role is a decision that gets justified in a
comment, not a default.

**Temporary access is time-boxed and then deleted.**
A grant issued for one piece of work carries an expiry condition. Expiry does
not remove the resource — past the timestamp the binding grants nothing but
remains in state and in every plan, implying access that no longer exists. The
resource is deleted once the work it unblocked is done, and the comment on it
says so.

**A bucket that holds data some of the project's members may not read has a
policy Terraform owns outright.**
Cloud Storage gives every bucket created with uniform bucket-level access read
on its objects to the project's Viewers, and read and write to its Editors and
Owners (https://cloud.google.com/storage/docs/access-control/iam-roles,
"Modifiable behavior"). Grants added one member at a time, such as
`google_storage_bucket_iam_member`, leave those bindings in place, so a
statement that only the named members read the bucket is false, and anyone
later given Viewer on the project reads its objects with nothing in a plan to
show it. An authoritative policy, such as `google_storage_bucket_iam_policy`
built from a `google_iam_policy`, removes them, and the plan then lists every
binding on the bucket. Roles granted on the project and above still apply, so
that list is complete only for grants made on the bucket itself.

**Per-environment resources are separate resources, not widened ones.**
Extending an existing grant, firewall rule, or binding to cover a second
environment couples their lifecycles: a constraint chosen for one silently
governs the other. Each environment gets its own copy with its own parameters.

**What Terraform cannot reach is documented where it would have lived.**
Some state is outside the provider's reach — a `GRANT` on a private-IP
database, a value only a human can obtain, a step requiring network access the
CI runner lacks. The configuration says so at the point where a reader expects
the resource, names the constraint that forces it, and links to the procedure.
Silence reads as an oversight.

**The permission system Terraform manages is not the only one.**
Cloud IAM governs whether a principal can reach a resource; the resource's own
authorization model governs what it may then do. Terraform typically manages
only the first. A connection that succeeds and then denies every operation is
this gap, and the second system's setup is accounted for somewhere.

**Identifiers come from module outputs and data sources, not literals.**
Project IDs, subnet self-links, and service account emails are referenced
through the resource or module that produces them. A hardcoded ID survives the
rebuild of the thing it names.

**A grant justified by access to another resource takes its members from that resource's grants.**
When a principal is given access because it already holds access elsewhere, such
as reading data built from logs it can already read, naming the principal again
copies the reason without the link. Removing the original access then leaves the
second grant in place, and nothing notices. Reading each member from the grant
it depends on, through an output when the two live in separate stacks, keeps
them together, and a reference to a removed grant fails the plan. Where the two
stacks apply separately, the comment on the second grant says when a change to
the first reaches it. A second grant whose source lives outside Terraform says
so in a comment. A reference to the source grant fails the plan only when the
grant goes, so the guard also refuses a source grant that gains an IAM
condition, such as an expiry, which keeps the reference valid while the access
can end. A precondition that the source grant's `condition` is empty does this.
It reads a resource rather than configuration, the exception the plan-time guard
Should below allows for, because a grant's condition can be read only from the
grant.

**`for_each` is used over `count` for sets of named things.**
Removing an element from a `count` list reindexes and recreates everything
after it. `for_each` keys resources by a stable identifier, so removal affects
only that one.

**Provider and module versions are pinned.**
An unpinned provider means a plan's output depends on when it ran. Constraints
are explicit and the lockfile is committed.

**Precedent in the repository is followed, and departures are flagged.**
Before introducing a construct, the repository is searched for how the same
problem was solved elsewhere. A first-of-its-kind pattern is not disqualifying,
but it is called out for review rather than presented as routine.

**Comments explain the constraint, not the syntax.**
The valuable comment records why the resource has this shape — what was tried,
what forced the compromise, what a future reader would otherwise undo. The
resource type and arguments already say what it does.

**`fmt` and `validate` run before commit, and unrelated drift stays out.**
Pre-existing formatting drift in a file is not folded into a change with its
own review stakes — a security or privilege diff should contain nothing but the
change being reviewed.

**A check that only the apply evaluates is run before merge where the provider allows it.**
Some checks run only when the provider sends the change, such as the `test`
blocks on a GCP URL map, which GCP evaluates on the update call and nowhere
else. Restrictions set above the project work the same way: a VPC Service
Controls perimeter or an organization policy constraint is enforced on the write
call, so a plan that creates a public uptime check inside a perimeter passes and
the apply fails with a 403. A plan shows none of them passing. A failure shows
up as a failed apply, and on a stack that applies on merge, every later run
fails the same way until the change is fixed or reverted. Where the provider has
a dry-run call that runs the check without changing anything, such as
`gcloud compute url-maps validate`, the PR carries its result. A change to a
resource in a project under such restrictions carries the ones that bear on it,
read from the perimeter's restricted services and the project's effective
policies. Where there is no dry-run but the resource can be made on its own,
outside Terraform, without changing what anything else reads, such as a log view
on an existing bucket, a throwaway copy with a name nothing references is created
by hand with the same arguments and deleted at once, and the PR carries both
results. A refusal there costs seconds; the same refusal on apply fails the
stack's runs until a fix merges. Where neither is possible, or the reviewer
lacks the permission it needs, the PR says so and names the check that confirms
it after the apply.

**A plan-time guard reads configuration, not a resource the same plan creates.**
Whether an attribute of a resource being created is known at plan depends on the provider and the
tool version, and nothing guarantees it. A precondition whose condition becomes unknown is deferred
to apply without warning. A guard meant to stop a bad value before anything is created then passes
every plan and fires only after the resource exists. The guard reads what a plan always knows:
locals, variables, or the configuration file itself through `file()`. An attribute that can be read
only from a resource, such as an IAM grant's condition, is read there, with the tool and provider
versions it was seen known at plan. A `terraform test` that plans the guard with mocked providers
and one deliberately bad value shows whether it fails at plan.

**A resource that a `create_before_destroy` replacement used to read is deleted in a later apply
than the replacement.**
Deleting its block in the same change makes OpenTofu and Terraform refuse the
plan with `Error: Cycle`, naming the replacement, its deposed object, the
deleted resource's destroy and the replacement's dependents. The block stays
in configuration, read by nothing, until the replacement has applied, and the
next change deletes it.

**A resource is deleted in a later apply than the change that stops its dependents reading it.**
OpenTofu and Terraform destroy a removed resource before the in-place update of whatever referenced
it. When the provider refuses to delete an object still in use, such as a GCP backend service a URL
map uses, the destroy fails, the update is skipped, and every later run fails the same way.
Adding `create_before_destroy` to the dependent in the same change
doesn't help. The block stays, read by nothing, until the dependent's update has applied.

**A log exclusion that pairs with a sink reads its filter from the sink.**
A `_Default` exclusion exists so the lines a sink routes elsewhere are not also kept in `_Default`.
When each holds its own copy of the filter, the two drift, and lines then land in both places or in
neither. Written as `filter = google_logging_project_sink.<name>.filter`, the exclusion matches
exactly what the sink routes, and the reference makes Terraform finish the sink's update before it
starts the exclusion's. A failed sink
update then stops the apply before the exclusion widens, so a widening never leaves lines excluded
with nowhere to go while the sink keeps its old filter. The edge orders the API calls, not when
each change takes effect: Cloud Logging says a sink change "might take a few minutes to apply"
(https://cloud.google.com/logging/docs/export/configure_export_v2), so even a successful widening
can lose a few minutes of lines. A filter that narrows gets no such protection, because the sink
stops matching first and the lines it drops are lost until the exclusion's update lands.

**A log view on a bucket that other projects' sinks write to selects lines by their source as well
as their labels.**
A sink copies a line into another project's log bucket with its resource labels unchanged, and
whoever wrote the line set those labels, so a line from one project can carry another project's
cluster, namespace and container names. A view whose filter checks only labels, such as
`resource.type`, `resource.labels.cluster_name` and `resource.labels.namespace_name`, then shows
that line to its readers, and nothing in the view's own configuration reveals it. Adding
`SOURCE("projects/<project>")` keeps a line from any other project out, because a routed line keeps
its source project's log name (https://cloud.google.com/logging/docs/logs-views). The check does not
stop a principal that writes entries straight into the bucket's own project, such as one holding
`roles/logging.logWriter` there. That is a question of who holds that grant, which the
least-privilege Should covers.

## Consider

**A repeated shape becomes a module.**
Three near-identical copies of the same resource group are a module waiting to
be extracted, provided the copies are genuinely the same thing rather than
coincidentally similar.

**State is split so blast radius is bounded.**
One state file spanning every environment means one bad apply can affect all of
them. Splitting by environment or by lifecycle bounds the damage and shortens
plan times.

**Resources carry labels that make cost and ownership attributable.**
A label naming the system, its environment and its owner turns an unexplained
line item into a question with an addressee.

## In scope

- `.tf`, `.tfvars`, and lockfiles
- CI/CD configuration that runs plan or apply
- Runbooks and READMEs describing manual steps adjacent to managed infrastructure

## Out of scope

- Generated files under `.terraform/`
- Vendored upstream modules not maintained in this repository
