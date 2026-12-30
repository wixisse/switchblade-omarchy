#!/bin/sh
# Install switchblade-omarchy: fetch the repo, link the CLI and generate commands/icons.
set -eu

repo="${SWITCHBLADE_OMARCHY_REPO:-https://github.com/wixisse/switchblade-omarchy.git}"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
dest="${SWITCHBLADE_OMARCHY_SRC:-$data_home/switchblade-omarchy/src}"

if ! command -v git >/dev/null 2>&1; then
  echo "switchblade-omarchy: git is required" >&2
  exit 1
fi

if [ -d "$dest/.git" ]; then
  git -C "$dest" pull --ff-only --quiet
else
  mkdir -p "$(dirname "$dest")"
  git clone --depth 1 --quiet "$repo" "$dest"
fi

exec "$dest/bin/switchblade-omarchy" install "$@"
