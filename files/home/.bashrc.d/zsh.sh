# shellcheck shell=bash
# Interactive terminals start zsh. The account shell stays bash.
if [[ $- == *i* && -t 1 && -z "${ZSH_VERSION:-}" ]] && command -v zsh >/dev/null; then
  SHELL="$(command -v zsh)"
  export SHELL
  exec zsh
fi
