#!/usr/bin/env bash
# Derive per-instance URLs; credentials remain in Infisical with app prefixes.
set -euo pipefail
: "${BASE_DOMAIN:?set BASE_DOMAIN in Infisical}"
: "${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD in Infisical}"
: "${SPRINTER_DB_PASSWORD:?set SPRINTER_DB_PASSWORD in Infisical}"
case $BASE_DOMAIN in
  *[!a-z0-9.-]*|.*|*..*|*.) echo 'invalid BASE_DOMAIN' >&2; exit 1 ;;
esac
for name in POSTGRES_PASSWORD SPRINTER_DB_PASSWORD; do
  [[ ${!name} =~ ^[A-Za-z0-9._~-]+$ ]] || { echo "$name must be URL-safe" >&2; exit 1; }
done
db="postgres:5432/${POSTGRES_DB:-biotron}"
owner="${POSTGRES_USER:-biotron}:$POSTGRES_PASSWORD"
# These templates contain environment references, never literal credentials.
: "${SPRINTER_DATABASE_URL:=postgresql://sprinter_app:$SPRINTER_DB_PASSWORD@$db?schema=sprinter}" # trufflehog:ignore
: "${SPRINTER_MIGRATE_DATABASE_URL:=postgresql://$owner@$db?schema=sprinter}" # trufflehog:ignore
: "${EXOGUI_FRONTEND_URL:=https://exogui.$BASE_DOMAIN}"
: "${SPRINTER_FRONTEND_URL:=https://sprinter.$BASE_DOMAIN}"
: "${EXOGUI_OAUTH_CALLBACK_URL:=https://exogui.$BASE_DOMAIN/api/auth/github/callback}"
: "${SPRINTER_OAUTH_CALLBACK_URL:=https://sprinter.$BASE_DOMAIN/api/auth/github/callback}"
: "${EXOGUI_COOKIE_SECURE:=true}"
: "${SPRINTER_COOKIE_SECURE:=true}"
export SPRINTER_DATABASE_URL SPRINTER_MIGRATE_DATABASE_URL EXOGUI_FRONTEND_URL SPRINTER_FRONTEND_URL
export EXOGUI_OAUTH_CALLBACK_URL SPRINTER_OAUTH_CALLBACK_URL EXOGUI_COOKIE_SECURE SPRINTER_COOKIE_SECURE
exec "$@"
