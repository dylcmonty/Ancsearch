#!/usr/bin/env bash
# Installs the privacy pre-commit hook into this clone's .git/hooks.
set -euo pipefail
root="$(git rev-parse --show-toplevel)"
install -m 0755 "$root/scripts/hooks/pre-commit" "$root/.git/hooks/pre-commit"
mkdir -p "$HOME/.config/ancsearch"
[ -f "$HOME/.config/ancsearch/denylist.txt" ] || cat > "$HOME/.config/ancsearch/denylist.txt" <<'TXT'
# One term per line (surnames, unusual given names, places, kit IDs).
# Any staged file containing one of these whole words is blocked.
# This file lives outside the repository and is never committed.
TXT
echo "pre-commit privacy guard installed; edit ~/.config/ancsearch/denylist.txt"
