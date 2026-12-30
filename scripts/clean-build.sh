#!/bin/sh
# Recreate both workspaces from locked dependencies, without changing the active environments.
set -eu
export NEXT_TELEMETRY_DISABLED=1
export UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/.uv-cache}"
export XDG_CACHE_HOME="${XDG_CACHE_HOME:-$PWD/runs/cache}"
store=$(dirname "$(pnpm store path)")
for attempt in 1 2; do
  (
    temp=$(mktemp -d)
    trap 'rm -rf "$temp"' EXIT
    cp LICENSE .python-version .nvmrc package.json pnpm-lock.yaml pnpm-workspace.yaml "$temp/"
    rsync -a --exclude=node_modules --exclude=.next --exclude=dist --exclude=.venv \
      --exclude=__pycache__ --exclude='*.tsbuildinfo' --exclude=next-env.d.ts \
      apps services spec examples fixtures tests "$temp/"
    cd "$temp"
    echo "Clean install $attempt"
    uv sync --project services/factory --frozen --offline
    services/factory/.venv/bin/python -c 'import chart_chandler.api, pyproj, shapely'
    pnpm install --store-dir "$store" --offline --frozen-lockfile --ignore-scripts
    pnpm typecheck
    pnpm build
  )
done
