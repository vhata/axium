#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
clear_git_context
uv run --no-sync pytest "$@"
bash scripts/test-workflow.sh
