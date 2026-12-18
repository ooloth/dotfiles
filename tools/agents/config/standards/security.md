# Security

Security belongs to safety: a system is secure when nobody it has not authorised can make it act,
read what it holds, or stop it serving others. Its performance and experience matter too, because a
check that is slow or awkward is the one someone turns off. At its maximum:

- **Safety:** nothing from outside the system makes it do what its own code did not intend. Every
  protected action is taken only by an identity allowed to take it on that particular resource, a
  secret reaches only the process that uses it, and every refused attempt and every change to
  production leaves a record of who and when.
- **Performance:** being secure costs a legitimate user no wait beyond the checks the trust decision
  needs, and no input an outsider sends makes the system spend more than a bounded amount of work
  on it.
- **Experience:** the safe way is the default way. A developer gets escaping, parameterised queries
  and secret handling without remembering a step, and a reviewer can see in the code where untrusted
  input enters and where each permission is checked.

Several claims turn on facts about the code, such as who wrote a piece of text, whether a request is
authenticated by a cookie, or what a refusal's record holds. Only code a reviewer can trace shows
such a fact, such as a check, a binding or a called function's implementation, and a comment or
docstring that says the same does not, because nothing keeps it true. Traceable code includes the
callers and called code anywhere in the repository, so a fact counts as not shown only where none of
that code shows it. A call shows where it sends and what it passes through its arguments, and shows
what else it does only through the called code. Code from outside the repository, such as a web
framework or an agent framework, counts as doing what its interface promises, such as binding a tool
argument or returning a handler's answer to the request that sent it, while a tool that runs
outside the repository, including one an agent framework provides, can reach whatever its
credentials allow, whatever its description promises.
When traceable code does not show a fact a claim turns on, the fact counts as the less safe case,
and a fact no claim turns on needs no showing. A fact set by configuration the repository does not
hold, such as the connection string a deployment supplies through the environment, is outside that
rule: the review reports it as not checked and asks where it is set, and configuration the
repository does hold, such as a deployment manifest, shows it like code.

## Must

**Inputs are validated at system boundaries.**
All data entering the system, such as a request, a command-line argument, an uploaded file, an
environment variable or another service's response, is validated before use. Validation happens at
the boundary, not deep in business logic. Validation includes size. An input an outsider can make
large, such as a request body or the response from a URL a caller chose, has a size limit, set by
the code or by the framework's default, that applies before the system reads it whole. An input
whose processing cost grows faster than its length is capped, before that processing, at a size
whose worst case is affordable, or handled by a method whose proven worst case is affordable at any
size the input can reach ("Algorithmic complexity is justified" in `performance.md`).
A compressed input's limit applies to what it expands to as well as to what arrives.

**Injection is not possible.**
Input never reaches an interpreter as code, and never chooses a file or address the system was not
meant to open. Each interpreter it reaches gets it through a form that keeps data apart from code,
such as a database query that takes values as parameters, a command run from a list of arguments in
which no input can be read as an option, such as by placing it after `--`, rather than a shell
string, HTML output that is escaped, a URL whose parameters are encoded, and a deserialiser that
cannot construct arbitrary objects. A path built from input resolves inside the directory meant for
it before it is opened, and a URL the server fetches on a caller's behalf, or because a model chose
it, reaches only the hosts it is meant to reach. Escaping is a property of the rendering approach
rather than a step someone remembers, so the only way to skip it is an explicit opt-out that shows
in the code.

**Text from an untrusted source cannot direct an action the text's author is not allowed to take.**
A model that reads text, such as a web page, an issue comment or an email, can follow instructions
written in it, and no escaping prevents that. Text is untrusted when anyone outside the organisation
running the system could have written any of it. That includes what a tool returns, such as a
fetched page or a note a customer typed into an order, text the organisation's own people wrote
where it quotes or carries outside text, and text a model wrote while untrusted text was in its
context, such as a stored summary or a memory a later session reads. Nothing shows which of the
model's actions untrusted text steered, so this claim covers every action the model takes while that
text is in its context, the job the model was given included.

Each action either stays within the author's permissions or waits for a person who wrote none of the
untrusted text to approve it, such as a member of staff approving in a queue no outside author can
reach. Text that staff paste or forward counts as written by whoever wrote what it carries, both for
whose permissions apply and for who may approve, so the member of staff who pasted a customer's
email wrote none of it.

An author's permissions are what they could do themselves, under their own name and on their own
resources, such as cancelling only their own order. An identifier carried with the text, such as an
account number on a ticket, does not show who the author is, and neither does a label the model
reads inside the same text, such as `[staff]` before a message, even when the code added it. Where
the context holds text from several outside people, each mention of the author in this Must and the
two after it means every one of them: the permissions are the ones they all share, data is private
unless each of them could see it, an item is the author's own only where it is each one's, and a
reply goes to the author only where each of them reads it.

Private data is any data the author could not see themselves, so data the code limits to the
author's own resources, such as invoices bound to the signed-in customer, is not private to them. A
session can read private data once any is in its context from any source, such as staff notes the
code puts in the prompt, or once it holds a tool that can read it, whether or not it has called the
tool. Sending data out is any action that delivers information someone outside the organisation can
read, such as a reply to the author, a web request, which carries data in its address even when it
only reads, an email, a public comment, a post to a partner's webhook, a post to an address the text
could name, such as an email address typed into a form, or output holding an address that the
reader's software loads or previews by itself, such as an image in rendered markdown or a link in a
chat message, which is a web request to that address. A service the organisation uses that keeps
what it receives to itself and to the organisation's own people, such as a paging vendor, a payment
provider, a code host's API when the system reads from it, or the model's own provider, is not
someone outside.

Text the model writes that readers see as coming from the system or the organisation is beyond the
author's permissions, such as a comment under an account the maintainers use or a routing reason
shown to staff. A reply that only the author reads is not, and neither is output that only the
person inside the organisation who asked for the work reads, such as a summary for the employee who
requested it. A post to a fixed destination that only the organisation's own people read is beyond
the author's permissions too, unless the system already lets outside authors post there under their
own name, such as through a contact form. An automated digest of public posts is such a post, so it
waits for approval each time, while a draft placed in a queue to wait for approval is not one.

The grade turns on facts about the code: who wrote the text, what each tool can read, take and do,
where the model's output goes, and who approves. The paragraph before the Musts says which code
shows such a fact. Where none does, an author not shown to be authenticated is a member of the
public, data not shown to be visible to the author is private, a tool not shown to be limited can
read private data, take free text and have effects beyond what it is given, and output whose readers
are not shown is the system's own words.

An action needs no approval when the only part the text chooses is a value from a fixed set, the
code fixes everything else, and the only effect is that value landing on an item the text's author
wrote or owns, which includes the item the text is part of, such as the thread a first post opens,
or on the organisation's record of that author, such as a label on the issue being triaged. The
worst result is then a wrong value on the author's own item, even where others see it, because every
value in the set is one the organisation wrote. Leaving the action untaken counts as one of the
values, and the item's place in a sorted list moving with its value is part of the effect. Each of
these puts the action outside this case: a free-text argument; an effect on anything someone else
wrote or owns, such as hiding a post another user reported; a value that grants the author a status
others rely on, such as a certification, a verified badge or a cleared fraud check; a value other
code acts on beyond showing it, sorting by it or choosing which staff queue lists the item, such as
a label that starts a workflow; and a send in a session that can read private data.

**A session that can read private data sends nothing out while untrusted text is in its context,
unless a person approves each send.**
This holds even for a send the author could make themselves, because the send could carry data the
author never had. Untrusted text, private data, sending data out, who may approve, and what a fact
the code does not show counts as are as the Must on untrusted text defines them. Reading private
data needs no approval under this claim, because a read reaches nobody until something sends it, and
whether the author may read that data at all is the Must on identity and permission.

**An approval shows the approver every argument untrusted text could have influenced.**
Those arguments include the full address a request goes to, everything it sends, and an order
number the code took from a complaint. Arguments the code fixes to values the text cannot influence
need not appear. The approval shows content as plain text and loads nothing the content names, such
as an image in rendered markdown. An approval that hides such an argument does not count as one
under the two Musts above. Approval settles only those two, so a URL the model fetches still
reaches only the hosts it is meant to reach, as the Must on injection requires.

**Secrets are not hardcoded, logged or shipped to anyone else.**
Credentials, API keys, tokens and passwords reach the system when it runs, from a secret store or
from the environment it is started with. A credential the system keeps in order to use it later,
such as a customer's key for another service or a password it signs in with on someone's behalf, is
held in a secret store or encrypted under a key held in one, never as plain text in a database or a
file. No secret, whether the system's own or one a caller
sends, appears in source code, in the logs, error messages and stack traces the system writes, or
in anything handed to someone else, such as a browser bundle, a mobile app or a container image
layer. This includes local development: a file of real values inside the project's directory, such
as an ignored env file, does not meet this, because only an ignore rule keeps it out of the
repository, and one wrong rule or one forced add commits it. Where a committed file describes
what the environment needs, it holds _references_ to a secret store rather than the values
themselves, so committing it is harmless by construction rather than by vigilance.

**Every protected operation checks identity, and permission for the resource it touches, before it
proceeds.**
A caller allowed to read their own record cannot read another's by changing an identifier in the
request. The permission is checked on the identifier the operation acts on, not on a copy read
separately. A request that names the resource more than once is refused, because the check and the
operation could each read a different one. Auth checks are not bypassable by omitting a parameter
or header, or by skipping a step of a sign-in that has several, such as a second factor. A check
that cannot reach an answer, such as one whose permission service times out, refuses. So does a
check whose rules come from a source that is missing, unconfigured or unreadable. Rules that name
what to block let everything through when they load as empty, so an empty rule set counts as an
answer only when the source was reached and holds no rules.

**A service behind an identity proxy takes a user's identity only from the proxy's signed assertion,
and verifies that assertion itself.**
A header or cookie that names a user, with no signature the service checks, can be sent by any
caller that reaches the service without passing through the proxy, such as another workload on the
same cluster or a port-forward. So the service verifies the assertion's signature against the
proxy's published keys, with the algorithm pinned rather than read from the token, and with its own
host as the audience, because a proxy usually signs every route's assertions with one key. A
request without a valid assertion is treated as anonymous, never identified some other way. A
network rule that admits only the proxy narrows who can try, but checks no identity, so it is a
second layer rather than a replacement.

**A statement of who can reach a resource counts every way to become an identity that holds
access.**
A grant names an identity, and anyone who can act as that identity reaches what it reaches: by
impersonating it, by minting a token for it, or by running a workload under it, such as a pod that
runs as a Kubernetes service account. Each of those abilities is itself granted, often at a broader
scope than the resource, such as a project or folder role that allows creating pods in every
namespace. So a statement that only certain identities reach a resource, in a design, a decision
record or a review, holds only once it also names who can act as those identities, and which grants
above the resource reach it by inheritance. A statement that counts only the grants made on the
resource itself overstates the boundary, and nothing in it shows that it does.

**Errors don't leak sensitive information.**
Messages returned to callers don't include sensitive details, such as stack traces, internal paths,
database schemas, user data, or whether an account exists where the caller could not otherwise learn
it. A request for a resource the caller may not access gets the same answer as a request for one
that does not exist, so a refusal does not show that the resource exists. Where accounts are not
public, a sign-in gives the same answer for an unknown account as for a wrong password, and a
password reset gives the same answer whether or not the account exists. Each takes the same time in
both cases, so neither the message nor its timing shows whether an account exists.

**Passwords, tokens and encryption use primitives built for the purpose.**
A password the system stores only to check what a caller presents, or any other such secret short
enough to guess, is hashed with a function designed to be slow and salted per value, never with a
general-purpose hash or reversible encryption. A secret the system has to present elsewhere is
outside that sentence, and the Must on secrets says how it is kept. A long random token can be
stored under a fast hash, because nobody can guess it to test against the hash. Whatever makes a
token, one-time code, session identifier or key unguessable, whether the value itself or the key it
is signed with or derived from, comes from the platform's cryptographically secure random source
rather than a general-purpose one. A key derived from a password is outside that sentence. A secret
is compared in time that does not depend on where the inputs differ. Encryption and signing come
from a maintained library's high-level interface rather than being assembled from lower-level
pieces.

**Connections verify the identity of the server they reach.**
A client connecting over TLS checks the server's certificate and host name, so nobody between them
can read or change what passes. Verification is not turned off, in code or by an environment
setting, to get past a certificate error: a development server with its own certificate is trusted
by adding that certificate, which keeps verification on. Credentials travel only over connections
verified this way, over a connection another protocol verifies, such as SSH with a known host key,
or over one that never leaves the machine, such as a Unix socket or the loopback interface. A
private network, a cluster's internal addresses and a cloud platform's own network all count as
leaving the machine. The one exception is the platform's instance metadata address, which the
platform itself answers.

**A state-changing request authenticated by a browser cookie is shown to come from the site's own
pages.**
A browser attaches cookies to requests that other sites trigger, so a cookie alone does not show
that the user meant the request. An endpoint that accepts a session cookie and changes state
confirms where the request came from, such as by a token the page embeds or a check of the request's
origin. A cookie setting that stops the browser sending the cookie on requests other sites start
adds a second layer but is not enough alone, because the browser counts every subdomain of the same
registered domain as the same site. An endpoint authenticated by a credential the client attaches
itself, such as a bearer token or an API key, is outside this claim, because a browser never
attaches one on its own.

**A secret in an HTTP request travels in its body or a header, and in its URL only where it can
travel nowhere else.**
A URL is copied into places its sender does not control, such as an HTTP library's debug logs and
error messages, a proxy, browser history and the receiving service's access logs. A token, key or
password in a URL reaches all of them, and redaction inside the process reaches none of the copies
outside it. Three cases can travel nowhere else. One is a provider that accepts the secret only in
the URL, in its path or its query string, which a comment where the URL is built says, citing the
provider's documentation. Another is a short-lived, single-use code that a sign-in protocol returns
in a redirect, such as an OAuth authorization code. The third is a link whose token is itself the
credential, such as a password-reset link, a share link or a signed storage URL, because the link is
what a person or program follows or passes on. A link that signs someone in or resets a password
stops working after its first use, and soon after it is sent when nobody uses it. Any other such
link can be revoked, or stops working once the time its holder needs to use it has passed, such as
minutes for a download the page starts at once, and its code sets that time rather than taking the
longest the platform allows. An API this system offers that takes a secret only in its URL, other
than through such a redirect or link, breaks this for every caller. Where one of these cases puts a
secret in a URL, the logs and error messages the system writes still leave it out, as the Must on
secrets requires, such as by raising its own error in place of the HTTP library's error that quotes
the URL.

## Should

**A command gets a secret from a store when it runs, not as a literal or an exported variable.**
A secret typed into a command is kept by shell history, terminal scrollback and anything that
records the session, and from there it reaches backups and whoever searches them. A variable
exported in a shell, or set in CI configuration for a whole job or for a step that starts a program
that does not need it, reaches every process started under it, including ones that print their
environment in an error report. Reading the secret from a secret store inside the command hands it
to that one process. Where the tool can read the secret from its environment, a file or standard
input, the command passes it that way, because an argument is visible to other users on the machine
in the process list while the command runs. A read that fails stops the command rather than running
the tool with an empty value, as in `value="$(<store> read <name>)" && TOKEN="$value" tool`, because
a tool that treats an empty value as unset can fall back to another credential. Where the tool takes
the secret only as an argument, as in `value="$(<store> read <name>)" && tool --token "$value"`, and
also writes its
own arguments to a log file, such as a cloud provider's command-line tool that records every command
it runs, the command turns that file logging off.

**Session cookies are hidden from page scripts, sent only over HTTPS and replaced at sign-in.**
A cookie that carries a session, or a credential that restores one such as a remember-me token, is
marked so that scripts on the page cannot read it and the browser sends it only over an encrypted
connection. A script injected into the page then cannot copy the session out, and nobody watching
the network sees it. Sign-in issues a new session identifier, and so does each later step that
widens what the session may do, such as a second factor, so an identifier an attacker planted in the
browser beforehand never gains those rights.

**An endpoint that checks a guessable credential limits repeated failed attempts.**
Checking a password, or a short code such as one sent for a second factor or a password reset, is
limited in failed attempts per account and per source. Without a limit, a password or a six-digit
code is found by trying candidates until one works. A long random token or key is outside this
claim, because trying candidates cannot find one.

**Access follows least privilege.**
Each identity, such as a service account, an API token, a deploy key or the set of tools an agent
holds, has only the permissions its work needs, so a leak or a bug in it can do only that much harm.
Broader access, such as admin where read-only suffices or write where read suffices, gives a leak or
a bug more to damage.

**A check that lets an action through without approval passes only what it knows to be safe.**
A check that lists what to stop, such as the commands an agent may not run or the API calls a
gateway blocks, passes everything its author did not list: an action the tool or API gains later,
an alias, or a spelling nobody thought of. Nothing shows the miss. So the check lists what may pass,
such as the actions known only to read, and asks for approval on, or refuses, everything else, input
it cannot parse included. A missing entry then costs a prompt or a refusal someone sees, rather than
an action nobody saw. Such a check is the fallback for an identity that has to keep an ability;
where the work can be done with narrower credentials, such as a read-only token, the Should on least
privilege is the stronger fix, because nothing then needs classifying.

**Every route a service exposes has a declared access rule, and the service refuses to start while
a route has none.**
A check written inside each handler holds only while every author remembers to write it, and a
missed one shows nothing until someone reads data they should not. Declaring each route's rule in
one place the service reads, such as a table of routes or a marker on each route, lets one shared
check enforce it before any handler runs, and lets the service compare the declarations with the
routes it actually serves when it starts. A route with no declaration then stops the deploy instead
of serving, which a test alone does not do where a failing check can still be merged. The comparison
also refuses a declaration for a route that no longer exists, so the list stays a true account a
reviewer can read. A route meant to be public declares that it is public, so an open route is one
someone chose. The exception is a service whose every route has the same rule, applied by one check
that runs for every request: there is nothing to declare.

**Refused sign-ins and denied permissions are recorded.**
Each rejected password or one-time code, each refused key or token that never expires, such as an
API key, each token refused for a reason other than being unknown or expired, such as a bad
signature, and each request refused for lack of permission leaves a record of the account it named
where there is one, the source and the time, in an access-controlled audit store the system's
operators read. An attacker who is refused every time is still trying, and without the record the
only sign of the attempt is the one that succeeds. The record holds no credential the caller sent. A
token that expires, such as a session cookie, a short-lived access token or a share link, needs no
record when it is refused as unknown or expired, because ordinary expiry produces the same refusal.
A permission check that only decides what to show, such as whether to draw a delete button, refuses
nothing.

**Changes to production are traceable to who made them and when.**
Each change to production, such as a deploy, a configuration change, a permission grant or a manual
action in a cloud console, leaves a record naming the person, or the service identity for an
automated change, and the time. The platform's audit log is turned on and kept long enough to cover
the gap between a change and the failure it causes. When a system breaks with no deploy to blame,
this record is how a manual change is found.

## Consider

**A leaked credential can be revoked on its own and replaced without a code change.**
A credential that leaks stays useful to whoever holds it until it stops working. Where replacing it
means editing code and shipping a release, the gap between the leak and the fix is as long as that
takes. Where it can be revoked only by revoking every credential of its kind, such as by rotating
the key that signs them all, the fix logs out everyone, and where it cannot be revoked at all, the
gap lasts until it expires.

**Endpoints that accept unauthenticated, high-volume or costly requests are rate-limited.**
An endpoint that accepts unauthenticated or high-volume requests, or one where a single request
costs far more than a typical one, such as a full export or a large report, has an explicit rate
limit, so one caller cannot use up the capacity others need. A limit in the application covers abuse
that passes an upstream control, such as requests spread across many sources that each stay under a
network limit.

## In scope

- HTTP handlers and CLI argument parsing
- File I/O, and URLs the system fetches
- Authentication and authorization enforcement, sessions and cookies
- Secret handling, password storage, token generation and encryption
- Outbound connections
- Model calls that read untrusted text, as the Must on untrusted text defines it, whatever the
  session holds or wherever its output goes
- Agent sessions and their tool permissions
- Rate limits on endpoints
- Audit logging and production access configuration for the cloud project or account
- Shell commands, scripts and CI job configuration that handle secrets
- Setup docs that say where secrets go

## Out of scope

- Test code using known-safe fixture values
- The permission check on an internal admin endpoint whose permissive access is documented and
  intended
- Where dependencies come from and how their integrity is checked, which `dependencies.md` covers
