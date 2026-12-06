#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
# Do not let an unstaged pyproject.toml change affect the staged checks.
if [ ! -x .venv/bin/python ]; then
  echo "check-staged: run bash scripts/setup.sh to create the project environment" >&2
  exit 1
fi
exec .venv/bin/python scripts/check_staged.py
