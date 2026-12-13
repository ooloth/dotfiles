#!/usr/bin/env bash
# Runs every test, and fails after running them all if any failed.
#
# Run with: bash scripts/checks/tests.bash [path...]
#
# Given paths, such as one test file, it runs only those with pytest and skips the link.bash check.
#
# - link.bash scripts: scripts/checks/link-scripts.bash, alongside the pytest run below, with its
#   output printed after.
# - every test, in one pytest run spread across the machine's cores by pytest-xdist: pytest collects
#   every test_*.py at any depth under tools/, features/ and scripts/, as pytest.toml sets, which
#   takes in the shared skills' tests. pytest exits 5 when it collects nothing, which fails the run.
#   A test_*.py one folder down without a tests/ folder, such as tools/<tool>/test_x.py, fails too,
#   because it breaks the layout in decision 001.
#
# pytest runs from the repo's uv project with --locked, so the tests import what its dev group
# declares and uv.lock pins, and a lock out of step with pyproject.toml stops the run. Test files
# have no inline header (decision 001's 2026-12-12 addendum).
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
folders=("${repo}/tools" "${repo}/features" "${repo}/scripts")

# while-read rather than mapfile, which macOS's own bash 3.2, the one CI runs, does not have
stray=()
while IFS= read -r file; do
  stray+=("${file}")
done < <(find "${folders[@]}" -mindepth 2 -maxdepth 2 -name 'test_*.py' | sort)
if [[ ${#stray[@]} -gt 0 ]]; then
  printf '❌ Tests belong in a tests/ folder beside the code they test:\n' >&2
  printf '  %s\n' "${stray[@]#"${repo}/"}" >&2
  exit 1
fi

failed=()

if [[ $# -gt 0 ]]; then
  targets=()
  for path in "$@"; do
    targets+=("$(cd "$(dirname "${path}")" && pwd)/$(basename "${path}")")
  done
else
  targets=()
  logs="$(mktemp -d)"
  bash "${repo}/scripts/checks/link-scripts.bash" >"${logs}/link-scripts" 2>&1 &
  link_pid=$!
  trap 'kill "${link_pid}" 2>/dev/null; rm -rf "${logs}"' EXIT
fi

printf '\n== pytest\n'
# ${targets[@]+...} expands to nothing for an empty array under set -u in bash 3.2, so pytest
# collects pytest.toml's testpaths.
(cd "${repo}" && uv run --quiet --locked pytest -q -n auto --dist worksteal --durations=10 \
  ${targets[@]+"${targets[@]}"}) || failed+=("pytest")

if [[ $# -eq 0 ]]; then
  wait "${link_pid}" || failed+=("scripts/checks/link-scripts.bash")
  printf '\n== scripts/checks/link-scripts.bash\n'
  cat "${logs}/link-scripts"
fi

if [[ ${#failed[@]} -gt 0 ]]; then
  printf '\n❌ Failed:\n' >&2
  printf '  %s\n' "${failed[@]}" >&2
  exit 1
fi

printf '\n✅ All tests passed\n'
