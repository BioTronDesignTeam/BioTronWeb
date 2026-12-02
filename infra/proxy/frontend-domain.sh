#!/bin/sh
# Substitute the configured public domain in the frontend's static assets.
set -eu
: "${BASE_DOMAIN:?set BASE_DOMAIN for frontend images}"
case "$BASE_DOMAIN" in
  *[!a-zA-Z0-9.-]*|.*|*..*|*.) echo 'invalid BASE_DOMAIN' >&2; exit 1 ;;
esac
find /usr/share/nginx/html -type f \( -name '*.html' -o -name '*.js' -o -name '*.css' -o -name '*.xml' -o -name '*.txt' \) -exec sed -i "s/__BASE_DOMAIN__/$BASE_DOMAIN/g" {} +
