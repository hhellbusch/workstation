export ZSH="$HOME/.oh-my-zsh"
# Oh My Zsh updates this checkout with `omz update`.
zstyle ':omz:update' mode auto
# Kept outside the Oh My Zsh checkout so an update does not remove it.
ZSH_CUSTOM="$HOME/.config/oh-my-zsh"
ZSH_THEME="amuse-hank"
plugins=(git)

# Fedora sets EDITOR to nano only when it is unset.
export EDITOR=vim

if [[ -r "$ZSH/oh-my-zsh.sh" ]]; then
  source "$ZSH/oh-my-zsh.sh"
fi
