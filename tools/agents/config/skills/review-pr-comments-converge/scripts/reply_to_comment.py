#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Reply to a PR inline review comment, and optionally resolve its thread.

The comment_id and thread_id are shown by fetch_pr_comments.py. Pass the comment_id here;
the thread_id is looked up automatically when --resolve is used.

Usage:
  reply_to_comment.py <pr-number> <comment-id> <body> [--resolve] [--repo OWNER/NAME]
  reply_to_comment.py <pr-number> <comment-id> --body-file PATH [--resolve] [--repo OWNER/NAME]

Arguments:
  pr-number   PR number (integer)
  comment-id  The comment_id from fetch_pr_comments.py output
  body        Reply text (quote in shell if it contains spaces)
  --body-file Read the reply text from this UTF-8 file instead, posted exactly as it holds it.
              No shell quoting is involved, so backticks and apostrophes in the reply are safe.
              Give either this or <body>, never both.
  --resolve   Also resolve the review thread after posting the reply
  --repo      Target repository. Without it the repo is inferred from $GH_REPO or the shell's
              working directory — so running this from a different checkout (including this
              skill's own directory) posts to *that* repo's PR of the same number. PR numbers
              are small and collide across repos, so the wrong target is a plausible repo with
              a plausible PR, not an error. Pass --repo whenever the cwd is not the target.
"""

import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

USAGE = (
    "Usage: reply_to_comment.py <pr-number> <comment-id> (<body> | --body-file PATH) "
    "[--resolve] [--repo OWNER/NAME]"
)

THREAD_LOOKUP_QUERY = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100) {
        nodes {
          id
          comments(first: 1) {
            nodes { databaseId }
          }
        }
      }
    }
  }
}
"""

RESOLVE_MUTATION = """
mutation($threadId: ID!) {
  resolveReviewThread(input: {threadId: $threadId}) {
    thread { isResolved }
  }
}
"""


def run(cmd: list[str], failure: str | Callable[[str], str]) -> str:
    """Run gh and return its output, or exit with `failure` and gh's own reason when it fails.

    `failure` is a message, or a function that builds one from gh's reason."""
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        reason = (result.stderr or result.stdout).strip()
        message = failure(reason) if callable(failure) else f"{failure}: {reason}"
        raise SystemExit(f"error: {message}")
    return result.stdout.strip()


# gh ends an HTTP error with the status, such as "gh: Unprocessable Entity (HTTP 422)"
REFUSED = re.compile(r"\(HTTP 4\d\d\)")


def post_failure(nwo: str, pr_number: int, comment_id: int) -> Callable[[str], str]:
    """Say whether the reply exists. A 4xx answer is GitHub refusing it. Any other failure, such as
    a 5xx or a dropped connection, can come after GitHub saved the reply, so it may exist."""

    def message(reason: str) -> str:
        if REFUSED.search(reason):
            return f"could not post the reply; nothing was posted: {reason}"
        return (
            "the reply may have been posted: GitHub's answer was not a refusal, or never arrived. "
            "Before posting again, look for it with "
            f"`gh api --paginate repos/{nwo}/pulls/{pr_number}/comments "
            f"-q '.[] | select(.in_reply_to_id == {comment_id}) | {{id, body}}'`: {reason}"
        )

    return message


def take_option(args: list[str], flag: str) -> tuple[list[str], str | None]:
    """Pull `--flag value` or `--flag=value` out of args. Positional order is preserved.

    Hand-rolled rather than argparse because the reply body is a positional that may begin with
    a dash, which argparse would read as an unknown option.
    """
    for i, arg in enumerate(args):
        if arg == flag:
            if i + 1 >= len(args):
                raise SystemExit(f"error: {flag} needs a value")
            return args[:i] + args[i + 2 :], args[i + 1]
        if arg.startswith(f"{flag}="):
            return args[:i] + args[i + 1 :], arg.split("=", 1)[1]
    return args, None


def read_body_file(path: str) -> str:
    """The reply body exactly as the file holds it, or exit naming the path before any gh call."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise SystemExit(
            f"error: could not read the reply body from {path}: {error}; nothing was posted"
        ) from error


def get_repo(explicit: str | None) -> tuple[str, str, str]:
    """Resolve the target repo. An explicit --repo wins; otherwise gh infers it from $GH_REPO,
    then from the working directory."""
    if explicit:
        nwo = explicit
    else:
        raw = run(
            ["gh", "repo", "view", "--json", "nameWithOwner"],
            failure="could not read the repo from the working directory",
        )
        nwo = json.loads(raw)["nameWithOwner"]

    if nwo.count("/") != 1 or not all(nwo.split("/")):
        raise SystemExit(f"error: repo must be OWNER/NAME, got {nwo!r}")

    owner, name = nwo.split("/", 1)
    return nwo, owner, name


def find_thread_id(owner: str, name: str, pr_number: int, comment_id: int) -> str:
    raw = run(
        [
            "gh",
            "api",
            "graphql",
            "-f",
            f"query={THREAD_LOOKUP_QUERY}",
            "-F",
            f"owner={owner}",
            "-F",
            f"name={name}",
            "-F",
            f"number={pr_number}",
        ],
        failure=f"could not look up the thread for comment {comment_id}; nothing was posted",
    )
    threads = json.loads(raw)["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
    for thread in threads:
        for comment in thread["comments"]["nodes"]:
            if comment["databaseId"] == comment_id:
                return thread["id"]
    raise SystemExit(f"error: no thread found for comment_id {comment_id} on PR {pr_number}")


def main() -> None:
    args = sys.argv[1:]
    resolve = "--resolve" in args
    args = [a for a in args if a != "--resolve"]
    args, repo_arg = take_option(args, "--repo")
    args, body_file = take_option(args, "--body-file")

    # The body comes from exactly one place, so three positionals without --body-file and two
    # with it. An extra word is most often a mistyped flag, such as --reslove, or a body given
    # twice, and posting anyway would drop one of them without a word.
    expected = 2 if body_file is not None else 3
    if len(args) > expected:
        print(
            f"error: unexpected argument(s): {' '.join(args[expected:])}. "
            "The flags are --resolve, --repo OWNER/NAME and --body-file PATH.",
            file=sys.stderr,
        )
    if len(args) != expected:
        print(USAGE, file=sys.stderr)
        sys.exit(1)

    pr_number = int(args[0])
    comment_id = int(args[1])
    body = read_body_file(body_file) if body_file is not None else args[2]

    nwo, owner, name = get_repo(repo_arg)

    # Named before the write, not after. Without --repo the target comes from the working
    # directory, and a wrong cwd yields a real repo with a real PR of the same number rather
    # than an error — so the only thing that catches it is seeing the target first.
    print(f"Target: {nwo}#{pr_number}, comment {comment_id}")

    # Found before posting, so a comment that is in no thread stops the run with nothing posted,
    # rather than leaving a live reply on a thread that was meant to be resolved.
    thread_id = find_thread_id(owner, name, pr_number, comment_id) if resolve else None

    run(
        [
            "gh",
            "api",
            f"repos/{nwo}/pulls/{pr_number}/comments/{comment_id}/replies",
            "-X",
            "POST",
            "-f",
            f"body={body}",
        ],
        failure=post_failure(nwo, pr_number, comment_id),
    )
    print(f"Replied to comment {comment_id}.")

    if thread_id is not None:
        run(
            [
                "gh",
                "api",
                "graphql",
                "-f",
                f"query={RESOLVE_MUTATION}",
                "-F",
                f"threadId={thread_id}",
            ],
            failure=f"the reply was posted, but resolving thread {thread_id} failed",
        )
        print(f"Resolved thread {thread_id}.")


if __name__ == "__main__":
    main()
