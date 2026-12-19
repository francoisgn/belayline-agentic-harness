- **README template in the house style; unknown `readme.architecture` value refused** (#303)
  The seeded `README.md` gets a commented banner slot, a centred title and tagline, one centred row of badges linked
  to their evidence, `## How it works` with the diagram and the same facts as text, and a `## Source map`.
  `readme-check.py` ignores images inside HTML comments and refuses an unknown `architecture` value (such as
  `"ascii"`, which was silently checked as `"excalidraw"`).
  **Action**: a project whose `.harness/config.json` sets `"readme": {"architecture": "ascii"}` (or any value other
  than `"excalidraw"`, `"any"`, `false`) changes it to `"any"` or `false`; the seeded template applies only to new
  READMEs.
