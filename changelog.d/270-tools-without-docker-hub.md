- **The security workflow no longer pulls from Docker Hub: Semgrep from PyPI, Trivy from ghcr.io** (#270)
  `security.yml` pulled `semgrep/semgrep` and `aquasec/trivy` anonymously from Docker Hub, which answers
  `429 Too Many Requests` on GitHub-hosted runners, so the check could fail before scanning anything. Trivy 0.62.1 is
  now the same image from `ghcr.io`, pinned by digest. Semgrep 1.122.0 is installed from PyPI with
  `actions/setup-python` (Python 3.12) and a hash lock of the image's package set. A failed download or digest is a red
  job that says nothing was scanned; findings, exit codes, inputs and the job name are unchanged, and `semgrep: false`
  or `trivy: false` still switch a scan off. A local rules path given to `semgrep-configs` is now read from the
  repository root: write it relative, not under `/src`. Also: actionlint's version and sha256 are written once, in
  `docs-security.yml`, which `scripts/actionlint.sh` reads (#271); `local-check.sh` accepts `<tool>>=<version>` and
  the harness's own requires `shellcheck>=0.11` (#335).
  **Action**: run `/harness-update` to the release that carries this change; it moves your pin of the reusable
  workflows. A project that restricts allowed actions allows `actions/setup-python`. An existing
  `scripts/local-check.sh` is not rewritten: copy the new engine part to use versioned tools.
