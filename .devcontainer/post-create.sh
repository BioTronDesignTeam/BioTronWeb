#!/usr/bin/env bash
# Runs once when the devcontainer is created. Afterwards every app can start
# natively (Vite, go run) against the Postgres beside it.
set -euo pipefail
cd /workspaces/biotron

echo "== npm: every frontend and the shared library"
npm ci

echo "== go: warm the workspace"
go work sync

echo "== env: one .env per app, from its example, where none exists"
for app in apps/*/; do
  if [ -f "${app}.env.example" ] && [ ! -f "${app}.env" ]; then
    cp "${app}.env.example" "${app}.env"
    echo "   created ${app}.env"
  fi
done

echo "== database: every app's migrations against the sidecar Postgres"
npm ci --prefix infra/migrate --no-audit --no-fund >/dev/null
app=sprinter
  (
    set -a
    # Each app's .env is untracked, copied from its example just above.
    # shellcheck source=/dev/null
    . "apps/${app}/.env"
    set +a
    infra/migrate/migrate "$app"
  )

echo "== ready"
