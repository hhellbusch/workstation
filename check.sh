#!/usr/bin/env bash
# Run every check that needs no sudo and no desktop session. The GitHub
# workflow runs this same script on each push.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
export PYTHONDONTWRITEBYTECODE=1

echo "== Ansible syntax"
ansible-playbook --syntax-check -i inventories/localhost.yml playbook.yml >/dev/null

echo "== Shell scripts"
shell_scripts=(bootstrap.sh check.sh files/home/.local/bin/* files/home/.bashrc.d/*.sh)
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck "${shell_scripts[@]}"
elif [[ -n "${CI:-}" ]]; then
  echo "shellcheck is not installed" >&2
  exit 1
else
  echo "shellcheck is not installed, so shell scripts were skipped. The agents profile installs it."
fi

echo "== Python"
python3 -c 'import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]' files/*.py files/*/*.py
python3 -m unittest discover --start-directory tests --quiet

echo "All checks passed."
