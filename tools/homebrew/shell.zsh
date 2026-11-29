########################
# ENVIRONMENT VARIABLES #
########################

# `brew shellenv` (which sets PATH, FPATH, MANPATH, INFOPATH) runs in tools/zsh/config/core.zsh,
# before the tools/ sourcing loop runs. It must run before tool-specific PATH prepends (e.g. fnm's
# shim), because it puts /opt/homebrew/bin at the front of PATH and would shadow them.
export HOMEBREW_NO_AUTO_UPDATE=1      # I'll update manually (don't slow down individual install/upgrade commands)
export HOMEBREW_NO_INSTALL_CLEANUP=1  # I'll clean up manually (don't slow down individual install/upgrade commands)
export HOMEBREW_NO_ASK=1              # Don't ask for confirmation before upgrading (so `u` can run unattended)

# Greedy is off everywhere. By default brew upgrades an auto_updates cask only when the version in
# the app's own Info.plist is behind the tap, so an app that updated itself is left alone and one
# whose updater stalled is caught up. Greedy instead compares the tap with the version brew
# installed, so it reinstalls apps that are already current and jumps to new major versions.
# The work laptop's IT updates some apps as root, which brew can't replace without admin rights,
# so work also turns off the default upgrade and leaves those apps to IT and their own updaters.
# Unset rather than skip, because tmux passes the variables on to new shells.
unset HOMEBREW_UPGRADE_GREEDY
if is_work; then
  export HOMEBREW_NO_UPGRADE_AUTO_UPDATES_CASKS=1
else
  unset HOMEBREW_NO_UPGRADE_AUTO_UPDATES_CASKS
fi

###########
# ALIASES #
###########

