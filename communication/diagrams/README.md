# The two diagrams of the README

| Diagram | Shows | Follows |
|---|---|---|
| `functional` | from an idea to the merge: who acts, what can stop the change | the skills `intent`, `lot-start`, `lot-finish`; `docs/ESSENTIALS.md`; `guard-git.py`; `merge-gate.py`; `flow-metrics.py` |
| `architecture` | the parts of this repository, what a project receives, which workflows it calls | `harness.manifest`, `scripts/harness-sync.sh`, `templates/.github/workflows/`, `.github/workflows/` |

They are here and not in `docs/diagrams/` because `harness.manifest` copies the whole of `docs/` into every project,
and these two describe this repository only. Colours: [identity.md](../identity.md), one colour, one meaning.

## Change a diagram

Edit `gen.py` (the layout as code), never the generated files, in the same PR as the change it describes. The
`.excalidraw` scenes open on excalidraw.com. The export runs Excalidraw itself in a headless Chrome; its tools are not
committed. Build them once, outside the repository (Node.js and npm required):

```sh
tools=$HOME/.cache/excalidraw-tools && mkdir -p "$tools" && cd "$tools"
npm init -y >/dev/null
npm install --no-fund --no-audit --save-exact \
  @excalidraw/excalidraw@0.18.0 react@18.3.1 react-dom@18.3.1 esbuild@0.25.12
printf '%s\n' 'export { exportToSvg } from "@excalidraw/excalidraw";' >entry.js
npx esbuild entry.js --bundle --minify --format=iife --global-name=ExcalidrawLib \
  --define:process.env.NODE_ENV='"production"' --define:import.meta.env='{}' \
  --define:import.meta.url='"http://localhost/"' --loader:.css=empty \
  --outfile=excalidraw.bundle.js
mkdir -p fonts && cp -R node_modules/@excalidraw/excalidraw/dist/prod/fonts/Excalifont fonts/
```

Then, from the root of the repository (`CHROME=<path>` when Chrome is not at its macOS location):

```sh
d=communication/diagrams; names="functional functional-dark architecture architecture-dark"
python3 $d/gen.py $d
EXCALIDRAW_TOOLS=$HOME/.cache/excalidraw-tools python3 $d/render.py $d $(echo $names)
for n in $(echo $names); do python3 scripts/diagrams/render.py --dir $d --stamp "$n"; done
python3 scripts/diagrams/render.py --check --dir $d   # each SVG matches its scene; CI does not run this one
rm $d/*.png   # previews: look at them in both themes, do not commit them
```
