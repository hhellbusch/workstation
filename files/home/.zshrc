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

# Machine-local settings and secrets that stay out of this repo, such as
# PATH additions, a model provider, or tokens. Keep secrets in a file only
# you can read: chmod 600.
for zshrc_local in "$HOME"/.zshrc.d/*.zsh(N); do
  source "$zshrc_local"
done
unset zshrc_local
