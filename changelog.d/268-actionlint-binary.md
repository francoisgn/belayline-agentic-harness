- **Workflows lint without anonymous Docker Hub pulls: `docs-security.yml` installs the actionlint release binary** (#268)
  The reusable `docs-security.yml` ran actionlint from the Docker Hub image `rhysd/actionlint`; anonymous pulls from
  GitHub-hosted runners fail with `429 Too Many Requests`, so the check of every calling project could fail before
  linting. It now downloads the pinned actionlint 1.7.7 release binary from GitHub Releases and verifies its SHA-256
  before running it (the `run:` blocks are checked with the runner's shellcheck). `scripts/actionlint.sh` does the
  same for this repository's CI; `scripts/local-check.sh` uses an `actionlint` and a `shellcheck` on PATH and reports
  INCOMPLETE without either, never green.
  **Action**: bump your pin of the reusable workflows (`uses: …/docs-security.yml@<sha>`) to a commit with this
  change to escape the Docker Hub 429s. A project with its own `local-check.sh` that runs actionlint through docker
  can install the `actionlint` binary and run it directly.
