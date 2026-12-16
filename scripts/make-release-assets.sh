#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "$0")/common.sh"
cd "$PROJECT_ROOT"
exec python3 scripts/release_assets.py "$@"
