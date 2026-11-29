#!/usr/bin/env bash
# Cursor's default Linux image uses the same native toolchain as laptops and CI.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

as_root() {
  if [[ $(id -u) == 0 ]]; then "$@"; else sudo "$@"; fi
}

# The race detector, PostgreSQL client, scanner archive helpers, and downloads
# need OS packages. Docker must have a running daemon before `mise run check`.
as_root apt-get update
as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  bash binutils ca-certificates cpio curl gcc git libc6-dev make postgresql-client rpm2cpio xz-utils
if ! command -v docker >/dev/null; then
  as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends docker.io docker-compose-v2
fi
if ! docker compose version >/dev/null 2>&1; then
  as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends docker-compose-v2
fi
if ! docker buildx version >/dev/null 2>&1; then
  as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends docker-buildx
fi

mise_version=2026.10.21
if ! command -v mise >/dev/null || [[ $(mise --version) != "$mise_version "* ]]; then
  case $(uname -m) in
    x86_64) file=mise-v$mise_version-linux-x64 sha256=ccfe12d7a62c6fb9def2a20db1f210f13a51de881f21fd8c85db4b6312405d07 ;;
    aarch64) file=mise-v$mise_version-linux-arm64 sha256=a7c96627e56c075543fe1c1aafeb289d2588d6ddfd4d705fce4ae140c57e190c ;;
    *) echo "unsupported architecture: $(uname -m)" >&2; exit 1 ;;
  esac
  tmp=$(mktemp)
  trap 'rm -f "$tmp"' EXIT
  curl -fsSLo "$tmp" "https://github.com/jdx/mise/releases/download/v$mise_version/$file"
  echo "$sha256  $tmp" | sha256sum -c -
  as_root install -m 755 "$tmp" /usr/local/bin/mise
fi

# Put shims before .bashrc's noninteractive early return. No project secrets
# or application .env files are loaded into the agent environment.
if ! grep -q 'mise activate bash' "$HOME/.bashrc" 2>/dev/null; then
  # shellcheck disable=SC2016 # This expands in each new shell.
  { echo 'eval "$(mise activate bash --shims)"'; cat "$HOME/.bashrc" 2>/dev/null || true; } > "$HOME/.bashrc.mise"
  mv "$HOME/.bashrc.mise" "$HOME/.bashrc"
fi
mise trust --quiet
mise install
mise run setup
