#!/usr/bin/env bash
# Refresh canonical inputs and serve a private local preview.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
export ZENSICAL_POLL_WATCHER="${ZENSICAL_POLL_WATCHER:-true}"
uv sync --locked --all-packages --group docs
exec uv run --no-sync python scripts/docs_prepare.py --serve "$@"
