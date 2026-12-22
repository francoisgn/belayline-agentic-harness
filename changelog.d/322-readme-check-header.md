- **`readme-check.py` checks the header's shape; Belayline's README follows it** (#322)
  A new `header` check (on by default, `"readme": {"header": false}` switches it off) reports a banner placed after
  the title, a title that is not a centred `<h1>`, a header without a licence line or licence badge, badges not on
  one centred `<p align="center">` row, a badge without a link to its evidence, and more than 8 badges
  (README-STANDARD §1-2, which nothing checked). This repository's README now has that header; its banner is
  `docs/assets/header.png` (was `banner.png`), its "Contents" section is a `## Source map` with the house-style
  markers, and the cycle and Overflow diagrams are followed by the same facts in text.
  **Action**: on update, a consumer README with a bare `# Title`, badges one per line, unlinked badges or no licence
  line gets errors from `readme-check.py` until its header follows `templates/README.md.template`, or the project
  sets `"readme": {"header": false}` in `.harness/config.json`.
