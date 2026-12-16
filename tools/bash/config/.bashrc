# TODO: populate this file from each tool's folder under tools/, the way tools/zsh/config/tools.zsh
# loads each tool's shell.zsh into .zshrc, instead of listing variables by hand here. The end state
# may be one source per tool that sends its environment variables to every file that needs them,
# this one and .zshenv included (ooloth/dotfiles#301).

# Claude Code's Bash tool runs bash (CLAUDE_CODE_SHELL in tools/claude/config/settings.json) and
# sources this file when it starts its shell. A session started from an interactive zsh inherits
# what zsh exported, but one started some other way, such as from a Rex tab, does not, so the
# variables a tool needs for an agent's commands to work are set here too. Keeping the file in the
# dotfiles makes any line an installer appends show up as a change.

# Google Cloud SDK, as tools/gcloud/shell.zsh sets it for zsh
if [ -d "${HOME}/google-cloud-sdk/bin" ]; then
  export PATH="${HOME}/google-cloud-sdk/bin:${PATH}"
fi

# Rust, as tools/rust/shell.zsh sets it for zsh
export CARGO_HOME="${HOME}/.config/cargo"
export RUSTUP_HOME="${HOME}/.config/rustup"
export PATH="${CARGO_HOME}/bin:${PATH}"
