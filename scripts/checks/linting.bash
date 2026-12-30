#!/usr/bin/env bash
# Lints every file a linter covers, and fails after running them all if any found a problem.
#
# Run with: /bin/bash scripts/checks/linting.bash
#
# Python: ruff check, with rules from ruff.toml at the root, at the version uv.lock pins.
# Shell: shellcheck on every *.sh and *.bash file outside hidden directories, and on every tracked
# file with no extension and a bash shebang, hidden directories included (such as .agents/setup),
# several at a time, with settings from .shellcheckrc.
# zsh utils: tools/zsh/utils.zsh parses as bash, because features/setup/wip/setup.bash, a draft
# that #127 reviews and nothing runs yet, sources it.
# Skills: every shared skill's SKILL.md frontmatter parses and keeps the session loading it on Opus
# at high effort or above, no file in a skill names a fixed temp path, no skill script opens a
# Claude tab without --unattended, no instruction file but create-pr's opens a PR, and every skill
# or standards file they name exists (tools/agents/check-skills.py).
# Skill-script allow rules: every Bash allow rule in tools/claude/config/settings.json that names a
# skill script is written `Bash(uv run ~/.claude/skills/<skill>/scripts/<file> *)`, and every skill
# writes that script's command the same way (tools/agents/check-skill-rules.py).
# Standards coverage: the standards files match scan-standards' themes and review-code's reviewers,
# the pointers to review-code's on-demand files are in place, and pointers that quote another file's
# words still match it (tools/agents/tests/test_standards_coverage.py, whose docstring says which).
# Each fails when it finds nothing to check.
set -uo pipefail

DOTFILES="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${DOTFILES}" || exit 1

failed=()

if [[ -z "$(find . -name '*.py' -not -path '*/__pycache__/*' -print -quit)" ]]; then
  echo "No Python files found, so ruff would check nothing." >&2
  failed+=("ruff check")
else
  echo "== ruff check"
  uv run --quiet --locked ruff check . || failed+=("ruff check")
fi

# Every *.sh and *.bash file outside hidden directories, and every tracked file with no extension
# whose first line is a bash shebang, such as tools/codefresh/bin/codefresh and .agents/setup,
# NUL-separated
shell_scripts() {
  find . \( -name '*.sh' -o -name '*.bash' \) -type f -not -path './.*' -print0
  local file first_line
  while IFS= read -r -d '' file; do
    [[ "${file##*/}" != *.* && -f "${file}" ]] || continue
    first_line=""
    IFS= read -r first_line <"${file}" || true
    if [[ "${first_line}" == '#!'*bash* ]]; then
      printf '%s\0' "./${file}"
    fi
  done < <(git ls-files -z)
}

echo "== shellcheck"
if [[ -z "$(shell_scripts | tr '\0' '\n' | head -1)" ]]; then
  echo "No shell scripts found, so shellcheck would check nothing." >&2
  failed+=("shellcheck")
else
  shell_scripts | xargs -0 -P 8 -n 16 shellcheck -s bash || failed+=("shellcheck")
fi

# .zsh files are not shellchecked, so zsh-only syntax would break the bash scripts sourcing it
# without any other check noticing
echo "== zsh utils parse as bash"
bash -n tools/zsh/utils.zsh || failed+=("zsh utils parse as bash")

echo "== skills"
uv run tools/agents/check-skills.py || failed+=("skills")
uv run tools/agents/check-skill-rules.py || failed+=("skill rules")
# Runs here as well as in the full tests, because a commit that edits only Markdown may skip those.
uv run --quiet --locked pytest -q tools/agents/tests/test_standards_coverage.py ||
  failed+=("standards coverage")

if [[ ${#failed[@]} -gt 0 ]]; then
  printf '\n❌ Linting failed: %s\n' "${failed[*]}" >&2
  exit 1
fi
