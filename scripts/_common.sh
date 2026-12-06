#!/usr/bin/env bash
# Shared paths and Git-context cleanup for repository checks.
set -euo pipefail
AXIUM_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$AXIUM_ROOT"

clear_git_context() {
  local variable
  while IFS= read -r variable; do
    unset "$variable"
  done < <(git rev-parse --local-env-vars)
}
