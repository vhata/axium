#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

uv sync --locked --all-packages
bash scripts/fmt-check.sh
bash scripts/lint.sh
bash scripts/typecheck.sh
bash scripts/test.sh
bash scripts/build.sh
