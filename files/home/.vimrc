" Vim skips defaults.vim once this file exists. Load it so Vim keeps its
" stock behavior, including filetype indentation. /etc/vimrc turns on syntax.
unlet! skip_defaults_vim
source $VIMRUNTIME/defaults.vim

" Highlight code inside fenced markdown blocks. A name=syntax pair maps a
" fence label to the Vim syntax that colors it.
let g:markdown_fenced_languages = [
  \ 'bash=sh', 'shell=sh', 'sh', 'zsh',
  \ 'yaml', 'yml=yaml', 'json', 'toml', 'ini=dosini',
  \ 'python', 'py=python', 'go', 'dockerfile', 'diff',
  \ ]
