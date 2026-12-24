#!/usr/bin/env bash
# Runs the pinned actionlint on the repository's workflows: scripts/actionlint.sh [actionlint arguments].
# Uses the `actionlint` on PATH when there is one. In CI (GITHUB_ACTIONS=true) it downloads the pinned release
# binary from GitHub Releases and verifies its SHA-256 first (never a pipe to a shell): the Docker Hub image
# `rhysd/actionlint` is out because anonymous Docker Hub pulls from GitHub runners hit 429 Too Many Requests.
# Elsewhere without the binary it exits 75 (EX_TEMPFAIL, "could not run"); scripts/local-check.sh needs `actionlint` on PATH and reports INCOMPLETE without it, never green.
# Version and checksum are read from the install step of .github/workflows/docs-security.yml, the one place they are
# written (scripts/tests/test_pinned_tools.py).
set -euo pipefail

PINS="$(dirname "$0")/../.github/workflows/docs-security.yml"
pin() { sed -n "s/^ *$1: *\([0-9a-f.]*\).*/\1/p" "$PINS"; }
VERSION="$(pin ACTIONLINT_VERSION)"
SHA256="$(pin ACTIONLINT_SHA256)"
if [ -z "$VERSION" ] || [ -z "$SHA256" ]; then
  echo "ACTIONLINT_VERSION or ACTIONLINT_SHA256 not found in $PINS" >&2
  exit 1
fi
URL="https://github.com/rhysd/actionlint/releases/download/v${VERSION}/actionlint_${VERSION}_linux_amd64.tar.gz"

if ! command -v actionlint >/dev/null 2>&1; then
  if [ "${GITHUB_ACTIONS:-}" != true ]; then
    echo "actionlint is not installed (v${VERSION}: https://github.com/rhysd/actionlint/releases): cannot lint the workflows" >&2
    exit 75
  fi
  dir="$(mktemp -d)"
  curl -sSfL -o "$dir/actionlint.tar.gz" "$URL"
  echo "${SHA256}  $dir/actionlint.tar.gz" | sha256sum -c -
  tar -xzf "$dir/actionlint.tar.gz" -C "$dir" actionlint
  export PATH="$dir:$PATH"
fi
exec actionlint "$@"
