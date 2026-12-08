#!/usr/bin/env bash
# Documentation gate shared by local validation and documentation CI.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
bash scripts/docs-build.sh
uv run --no-sync python -m unittest discover -s scripts/tests -p 'test_docs_*.py'
uv run --no-sync python scripts/docs_render_test.py
