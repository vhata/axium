#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
clear_git_context
uv run --no-sync python -m unittest discover -s scripts/tests -p 'test_*.py' "$@"
