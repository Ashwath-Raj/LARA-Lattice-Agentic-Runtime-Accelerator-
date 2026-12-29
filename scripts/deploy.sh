#!/usr/bin/env sh
# Start the local workbench. No registry push or account configuration.
set -eu
cd "$(dirname "$0")/.."
case "${1:-}" in
    "") set -- -f compose.yaml ;;
    --local-ai) set -- -f compose.yaml -f compose.local-ai.yaml ;;
    *) echo 'Usage: scripts/deploy.sh [--local-ai]' >&2; exit 2 ;;
esac
exec docker compose "$@" up --build -d
