#!/usr/bin/env bash
# Build locally; this does not publish or change CI/hooks.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
export ZENSICAL_POLL_WATCHER="${ZENSICAL_POLL_WATCHER:-true}"
uv sync --locked --all-packages --group docs
uv run --no-sync python scripts/docs_prepare.py
uv run --no-sync zensical build -f .cache/zensical.yml --clean --strict
uv run --no-sync python scripts/docs_prepare.py --check-output
