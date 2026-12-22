- **`readme-check.py` checks the header's shape; Belayline's README follows it** (#322)
  A new `header` check (on by default) reports, each as its own rule: a title that is not a centred `<h1>` (`title`),
  the banner `docs/assets/header.*` or `banner.*` placed after the title (`banner`), a header without a link to the
  licence file or a licence badge (`licence`), a badge outside a centred block, row or table (`row`), a badge outside
  a link to its evidence (`links`), more than 8 badges on one row (`max`). README-STANDARD §1-2 stated these rules
  and nothing checked them. This repository's README now has that header; its banner is `docs/assets/header.png` (was
  `banner.png`), its "Contents" section is a `## Source map` with the house-style markers, and the cycle and Overflow
  diagrams are followed by the same facts in text.
  **Action**: on update, a consumer README with a bare `# Title`, its banner under the title, bare or unlinked badges,
  no licence line or more than 8 badges on a row gets errors from `readme-check.py` until its header follows
  `templates/README.md.template`. To keep a rule off, set it in `.harness/config.json`: `"readme": {"header":
  {"licence": false}}` (a repository without a licence), or `"header": false` for all six.
