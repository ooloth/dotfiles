# A login bash reads this file and never ~/.bashrc, so it loads ~/.bashrc here. Without this line,
# a login shell, such as one a tool starts with bash -l, gets none of what ~/.bashrc sets.
[ -f "${HOME}/.bashrc" ] && . "${HOME}/.bashrc"
