########################
# ENVIRONMENT VARIABLES #
########################

###########
# ALIASES #
###########

alias neovim="nvim"
# tools/git/config/config starts git's difftool and mergetool with this NVIM_APPNAME too
alias nvim="NVIM_APPNAME=nvim-ide nvim"

v() {
  (have "nvim" && nvim "$@") || (have "vim" && vim "$@") || vi "$@"
}
