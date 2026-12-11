---
name: use-gcloud
description: gcloud gotchas that make a read return the wrong data with no error. Read before every gcloud command, reads included. Re-invoke each time.
allowed-tools: [Bash, Read]
---

## A log read without `--bucket` reads every bucket in the project

`gcloud logging read --project=<project>` searches every log bucket the project holds, user-defined
buckets included, not only `_Default`. A check that lines are absent from `_Default`, or present
only in a restricted bucket, then counts lines from the other bucket and gives the wrong answer with
no error. Name the bucket the claim is about: `--bucket=_Default --location=global --view=_AllLogs`
for `_Default`, or the restricted bucket's own ID and location with `--view=_AllLogs`. Pair a check
that something is absent with a control query on the same bucket that does return lines, so an
empty result can't come from reading the wrong place. Seen 2026-12-10 in a work project, where a
read meant for `_Default` returned lines that were stored only in a restricted bucket.

## Log exclusions are read through the Logging API

`gcloud logging` has no `exclusions` command (`Invalid choice: 'exclusions'`). Read one from the
API, keeping the token off the command line:

    printf 'Authorization: Bearer %s\n' "$(gcloud auth print-access-token)" | curl -s -H @- https://logging.googleapis.com/v2/projects/<project>/exclusions/<name>
