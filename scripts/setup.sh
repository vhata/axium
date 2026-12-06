#!/usr/bin/env bash
# Install locked development dependencies and this repository's tracked hooks.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

configured="$(git config --get core.hooksPath || true)"
if [ -n "$configured" ] && [ "$configured" != .githooks ]; then
  echo "setup: refusing to replace configured hooks path: $configured" >&2
  exit 1
fi
if [ -z "$configured" ]; then
  default_hooks="$(git rev-parse --git-path hooks)"
  for hook in "$default_hooks"/*; do
    case "$hook" in *.sample) continue ;; esac
    if [ -f "$hook" ] && [ -x "$hook" ]; then
      echo "setup: refusing to shadow existing hook: $hook" >&2
      exit 1
    fi
  done
fi
for hook in pre-commit pre-push; do
  if [ ! -x ".githooks/$hook" ]; then
    echo "setup: tracked hook is missing or not executable: .githooks/$hook" >&2
    exit 1
  fi
done

uv sync --locked --all-packages "$@"
git config --local core.hooksPath .githooks
echo "setup: dependencies synced; repository hooks use .githooks"
