#!/usr/bin/env bash
# Runs actionlint 1.7.7 on the repository's workflows: scripts/actionlint.sh [actionlint arguments].
# Uses the `actionlint` on PATH when there is one. In CI (GITHUB_ACTIONS=true) it downloads the pinned release
# binary from GitHub Releases and verifies its SHA-256 first (never a pipe to a shell): the Docker Hub image
# `rhysd/actionlint` is out because anonymous Docker Hub pulls from GitHub runners hit 429 Too Many Requests.
# Elsewhere without the binary it exits 75 (EX_TEMPFAIL, "could not run"); scripts/local-check.sh needs `actionlint` on PATH and reports INCOMPLETE without it, never green.
# Checksum: actionlint_1.7.7_checksums.txt of the v1.7.7 release.
set -euo pipefail

VERSION=1.7.7
SHA256=023070a287cd8cccd71515fedc843f1985bf96c436b7effaecce67290e7e0757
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
