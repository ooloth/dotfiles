---
name: use-gcloud
description: gcloud gotchas that make a read return the wrong data with no error, or make a command fail for a reason its error doesn't name. Read before every gcloud command, reads included. Re-invoke each time.
allowed-tools: [Bash, Read]
---

## A log read without `--bucket` reads every bucket in the project

`gcloud logging read --project=<project>` searches every log bucket the project holds, user-defined
buckets included, not only `_Default`. A check that lines are absent from `_Default`, or present
only in a restricted bucket, then counts lines from the other bucket and gives the wrong answer with
no error. Name the bucket the claim is about: `--bucket=_Default --location=global --view=_AllLogs`
for `_Default`, or the restricted bucket's own ID and location with `--view=_AllLogs`. Pair a check
that something is absent with a control query on the same bucket that does return lines, so an
empty result can't come from reading the wrong place.

## Log exclusions are read through the Logging API

`gcloud logging` has no `exclusions` command (`Invalid choice: 'exclusions'`). Read one from the
API, keeping the token off the command line:

    printf 'Authorization: Bearer %s\n' "$(gcloud auth print-access-token)" | curl -s -H @- https://logging.googleapis.com/v2/projects/<project>/exclusions/<name>

## `gcloud storage cp` needs read access to the destination

`gcloud storage cp` reads the destination object's metadata before it writes, and re-raises any
error but not-found (`googlecloudsdk/command_lib/storage/wildcard_iterator.py`), so an identity
holding only `roles/storage.objectCreator` gets a 403 before anything uploads. For a create-only
writer, upload with one XML-API `PUT` instead, with `x-goog-if-generation-match: 0` to refuse an
existing name. The new object's generation comes back in the `x-goog-generation` response header.
