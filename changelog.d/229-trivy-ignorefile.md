- **`security.yml`: Trivy reads a dated list of accepted advisories** (#229): new input `trivy-ignorefile` (path of
  a file of the repository, from its root; default empty: behaviour unchanged). When set, the SCA step runs Trivy
  with `--ignorefile /src/<path>`: Trivy runs in a container with the repository mounted at `/src`, so a
  `.trivyignore` at the root was never read. The step fails on a path outside the repository or a file that does
  not exist (Trivy skips a missing ignore file without a word). The file holds one advisory id per line, with a
  dated comment, the removal condition and an expiry `exp:YYYY-MM-DD`, and lists the same advisories as the
  project's audit exception ([CI-BUDGET](docs/CI-BUDGET.md) §3). **Action**: none (a project whose security job is
  red on an accepted advisory may add the file and set `trivy-ignorefile`).
