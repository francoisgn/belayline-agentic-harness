- **The security workflow no longer pulls from Docker Hub: Semgrep from PyPI, Trivy from ghcr.io** (#270)
  `security.yml` pulled `semgrep/semgrep` and `aquasec/trivy` anonymously from Docker Hub, which answers
  `429 Too Many Requests` on GitHub-hosted runners, so the check could fail before scanning anything. Trivy 0.62.1 is
  now the same image from `ghcr.io`, pinned by digest. Semgrep 1.122.0 is installed from PyPI, in the runner's own
  Python 3.12 (no new action), with a hash lock of the image's package set (rpds-py raised past a yanked version). A
  failed download or digest, or no Python 3.12, is a red job that says nothing was scanned; findings, exit codes,
  inputs and the job name are unchanged, local rules paths under `/src` included (write `/src/rules`, not
  `../src/rules`, which now fails), and `semgrep: false` or
  `trivy: false` still switch a scan off. Also: actionlint's version and sha256 are written once, in
  `docs-security.yml`, which `scripts/actionlint.sh` reads (#271); `local-check.sh` accepts `<tool>>=<version>` and
  the harness's own requires `shellcheck>=0.11` (#335).
  **Action**: run `/harness-update` to the release that carries this change; it moves your pin of the reusable
  workflows. A self-hosted runner also needs Python 3.12 (`docs/CI-BUDGET.md` §3). An existing
  `scripts/local-check.sh` is not rewritten: copy the new engine part to use versioned tools.
