#!/bin/sh
# Runs `prisma migrate` for one app against its own schema. The schema and the
# migrations stay with the app, in apps/<app>/prisma; DATABASE_URL names the
# database and, through ?schema=, the app's schema, where Prisma keeps that
# app's _prisma_migrations history. It connects as the cluster owner, which
# owns every schema; the app itself connects as its own role (see
# infra/database/initialize-roles.sh).
#
#   migrate <app>                    apply what is pending (migrate deploy),
#                                    then grants/<app>.sql
#   migrate <app> dev --name <name>  create a migration from schema.prisma
#   migrate <app> status             any other `prisma migrate` command
#
# The migrate image runs it with the app's name, as each app's *-migrate
# service does. For native development, run `mise run install`, then use
# scripts/with-env sprinter infra/database/migration-runner/run.sh from the repository root.
# Supply SPRINTER_MIGRATE_DATABASE_URL for owner access separately from the app.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
prisma=$here/node_modules/.bin/prisma

app=${1:-}
case $app in
  '' | *[!a-z]*) echo 'usage: migrate <app> [prisma migrate command and flags]' >&2; exit 2 ;;
esac
shift
schema=$root/apps/$app/prisma/schema.prisma
[ -f "$schema" ] || { echo "migrate: apps/$app has no prisma/schema.prisma" >&2; exit 2; }
# Refuse missing injected configuration before Prisma can discover dotenv files.
DATABASE_URL=${MIGRATE_DATABASE_URL:-${DATABASE_URL:-}}
: "${DATABASE_URL:?inject the migration owner URL through scripts/with-env}"
export DATABASE_URL
if [ $# -gt 0 ]; then exec "$prisma" migrate "$@" --schema "$schema"; fi

"$prisma" migrate deploy --schema "$schema"
# A migration that recreates a table drops the grants on it, and the tables
# Sprinter's read-only role reads exist only once their app has migrated, so
# the grants are made again after every deploy.
grants=$here/grants/$app.sql
if [ -f "$grants" ]; then
  "$prisma" db execute --schema "$schema" --file "$grants"
  echo "migrate: applied grants/$app.sql"
fi
