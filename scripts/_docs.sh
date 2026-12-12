# Keep the renderer installed across exact syncs of the development environment.
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
export UV_PROJECT_ENVIRONMENT="$AXIUM_ROOT/.cache/docs-venv"
export ZENSICAL_POLL_WATCHER="${ZENSICAL_POLL_WATCHER:-true}"
