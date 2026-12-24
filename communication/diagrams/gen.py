#!/usr/bin/env python3
"""Build the two README diagrams as .excalidraw scenes (light and dark).

Usage: python3 gen.py OUTDIR
Writes functional (from an idea to the merge) and architecture (what the
harness is made of), each as NAME.excalidraw and NAME-dark.excalidraw. Layout
as code: fixed coordinates, fixed seeds, so a second run gives the same files.
"""

import json
import random
import sys

LIGHT = {"bg": "#ffffff", "ink": "#1e1e1e", "muted": "#6b737c", "stop": "#c92a2a"}
DARK = {"bg": "#0d1117", "ink": "#d0d7de", "muted": "#8b949e", "stop": "#ff8787"}
# Colour code of communication/identity.md, one colour = one meaning:
# light fill, light stroke, dark fill, dark stroke.
FILLS = {
    "person": ("#fff3bf", "#f08c00", "#4a3a12", "#ffc078"),
    "agent": ("#a5d8ff", "#1971c2", "#1b3a57", "#74c0fc"),
    "repo": ("#b2f2bb", "#2f9e44", "#1d4428", "#69db7c"),
    "check": ("#ffd8a8", "#e8590c", "#553216", "#ffa94d"),
    "model": ("#c3fae8", "#0c8599", "#143f37", "#66d9e8"),
    "stop": ("#ffc9c9", "#e03131", "#562525", "#ff8787"),
    "gray": ("#e9ecef", "#495057", "#262c33", "#adb5bd"),
    "none": ("transparent", "#868e96", "transparent", "#6e7781"),
}
EXCALIFONT = 5
CHAR_W = 0.5  # average glyph width / font size, enough to size free text


class Scene:
    def __init__(self, dark):
        self.dark = dark
        self.pal = DARK if dark else LIGHT
        self.els = []
        self.n = 0
        self.rnd = random.Random(42)

    def _base(self, kind, x, y, w, h, **kw):
        self.n += 1
        el = {
            "id": f"{kind[:2]}{self.n}",
            "type": kind,
            "x": x,
            "y": y,
            "width": w,
            "height": h,
            "angle": 0,
            "strokeColor": self.pal["ink"],
            "backgroundColor": "transparent",
            "fillStyle": "solid",
            "strokeWidth": 2,
            "strokeStyle": "solid",
            "roughness": 1,
            "opacity": 100,
            "groupIds": [],
            "frameId": None,
            "roundness": None,
            "seed": self.rnd.randint(1, 2**31 - 1),
            "version": 1,
            "versionNonce": self.rnd.randint(1, 2**31 - 1),
            "isDeleted": False,
            "boundElements": [],
            "updated": 1,
            "link": None,
            "locked": False,
        }
        el.update(kw)
        self.els.append(el)
        return el

    def text(self, x, y, s, size=20, align="left", w=None, color=None, container=None, valign="top"):
        lines = s.split("\n")
        h = len(lines) * size * 1.25
        if w is None:
            w = max(len(line) for line in lines) * size * CHAR_W
        return self._base(
            "text",
            x,
            y,
            w,
            h,
            text=s,
            originalText=s,
            fontSize=size,
            fontFamily=EXCALIFONT,
            textAlign=align,
            verticalAlign=valign,
            containerId=container,
            lineHeight=1.25,
            autoResize=True,
            strokeColor=self.pal.get(color, color) or self.pal["ink"],
        )

    def note(self, x, y, s, size=18, color="muted"):
        return self.text(x, y, s, size=size, color=color)

    def box(self, x, y, w, h, label="", fill="gray", size=18, dashed=False, ellipse=False, width=2):
        el = self._base(
            "ellipse" if ellipse else "rectangle",
            x,
            y,
            w,
            h,
            backgroundColor=FILLS[fill][2 if self.dark else 0],
            strokeStyle="dashed" if dashed else "solid",
            strokeWidth=width,
            strokeColor=FILLS[fill][3 if self.dark else 1],
            roundness=None if ellipse else {"type": 3},
        )
        if label:
            th = (label.count("\n") + 1) * size * 1.25
            t = self.text(
                x + 6, y + (h - th) / 2, label, size=size, align="center", w=w - 12, container=el["id"], valign="middle"
            )
            el["boundElements"].append({"type": "text", "id": t["id"]})
        return el

    def frame(self, x, y, w, h, title, dashed=False):
        el = self.box(x, y, w, h, fill="none", dashed=dashed)
        self.text(x + 16, y + 12, title, size=20, color="muted")
        return el

    def arrow(self, pts, both=False, dashed=False, start=None, end=None, color=None):
        x0, y0 = pts[0]
        rel = [[px - x0, py - y0] for px, py in pts]
        xs = [p[0] for p in rel]
        ys = [p[1] for p in rel]
        el = self._base(
            "arrow",
            x0,
            y0,
            max(xs) - min(xs),
            max(ys) - min(ys),
            points=rel,
            lastCommittedPoint=None,
            startArrowhead="arrow" if both else None,
            endArrowhead="arrow",
            elbowed=False,
            strokeStyle="dashed" if dashed else "solid",
            strokeColor=self.pal.get(color, color) or self.pal["ink"],
            roundness={"type": 2} if len(pts) == 2 else None,
            startBinding=None,
            endBinding=None,
        )
        for key, tgt in (("startBinding", start), ("endBinding", end)):
            if tgt is not None:
                el[key] = {"elementId": tgt["id"], "focus": 0, "gap": 4}
                tgt["boundElements"].append({"type": "arrow", "id": el["id"]})
        return el

    def doc(self):
        return {
            "type": "excalidraw",
            "version": 2,
            "source": "https://excalidraw.com",
            "elements": self.els,
            "appState": {"viewBackgroundColor": self.pal["bg"], "gridSize": None},
            "files": {},
        }


def functional(dark):
    """From an idea to the merge: who acts (left), what can stop the change (right)."""
    s = Scene(dark)
    s.text(40, 20, "Belayline: how an idea reaches a safe merge", size=30)
    s.note(40, 66, "Read from top to bottom. On the left, who acts; on the right, what can stop the change.")
    x, w, h, step = 110, 440, 92, 134
    rx, rw = 660, 370
    rows = (
        ("Operator\nan idea, a bug, a lesson", "person"),
        ("Issue, skill /intent\nuser story, errors, criteria, test plan", "repo"),
        ("Lot agent, skill /lot-start\n/claim, then its own branch", "agent"),
        ("Test first: red, code, green\npushed often to a draft PR", "agent"),
        ("Adversarial reviewer\nanother model, verdict on the PR", "agent"),
        ("Ready PR: CI and code review\ntests, security, PR hygiene", "check"),
        ("Merge gate, merge-gate.py\n\"may merge\", or what is missing", "check"),
        ("Merge, by the project's policy\nthe issue closes", "repo"),
        ("Flow dashboard\nstalls, loops, problem PRs, cost", "check"),
    )
    top = 116
    boxes = []
    for i, (label, fill) in enumerate(rows):
        boxes.append(s.box(x, top + i * step, w, h, label, fill=fill, size=20))
    cx = x + w / 2
    for i in range(len(boxes) - 1):
        s.arrow([(cx, top + i * step + h), (cx, top + (i + 1) * step)], start=boxes[i], end=boxes[i + 1])

    def mid(i):
        return top + i * step + h / 2

    stops = (
        (1, "Product decision missing\nstatus: needs-decision, no code"),
        (2, "Claimed by another, or blocked\nthe agent stops"),
        (3, "guard-git hook\nno push to a protected branch,\nno force-push, no --no-verify"),
        (6, "Not ready\nred CI, stale approval, open thread:\nthe agent does not merge"),
    )
    for i, label in stops:
        b = s.box(rx, mid(i) - 42, rw, 84, label, fill="stop", dashed=True)
        s.arrow([(x + w, mid(i)), (rx, mid(i))], dashed=True, start=boxes[i], end=b, color="stop")

    # Findings go back to the lot agent.
    s.arrow(
        [(x + w, mid(4)), (rx - 50, mid(4)), (rx - 50, mid(3) + 28), (x + w, mid(3) + 28)],
        start=boxes[4],
        end=boxes[3],
        color="stop",
    )
    s.text(rx, mid(4) - 34, "Changes requested: back to the lot,\none commit per round,\nat most 3 rounds", color="stop", size=18)

    # The dashboard feeds the operator.
    s.arrow([(x, mid(8)), (60, mid(8)), (60, mid(0)), (x, mid(0))], dashed=True, start=boxes[8], end=boxes[0])
    s.note(rx - 70, mid(8) - 24, "read by the operator, who decides\nwhat to change next")
    return s.doc()


def architecture(dark):
    """The folders, what the sync copies into a project, what that project calls."""
    s = Scene(dark)
    s.text(40, 20, "Belayline: what it is made of", size=30)
    s.note(40, 66, "Solid: in this repository. Dashed: outside it.")
    cols, w = (60, 272, 484, 696), 196
    wx, ww = 936, 254

    s.frame(40, 110, 1170, 330, "This repository")
    parts = (
        ("docs/\nrules, guides,\ndecisions, lessons", "repo"),
        ("plugins/harness/\nskills, agents,\nhooks", "agent"),
        ("scripts/\nmerge gate,\nchecks, dashboard", "check"),
        ("templates/\nlabels, forms,\nconfig, workflows", "gray"),
    )
    sync_y = 336
    sync = s.box(60, sync_y, 832, 80, "scripts/harness-sync.sh\ncopies what harness.manifest lists, at one version", fill="gray", size=20)
    for cx, (label, fill) in zip(cols, parts):
        b = s.box(cx, 160, w, 110, label, fill=fill)
        s.arrow([(cx + w / 2, 270), (cx + w / 2, sync_y)], start=b, end=sync)
    flows = s.box(wx, 160, ww, 256, ".github/workflows/\n\nreusable: hygiene,\nsecurity, merge gate,\nAI review, dashboard\n\nci.yml: checks\nthe harness itself", fill="check")

    s.frame(40, 540, 1170, 210, "A project that adopts it", dashed=True)
    received = (
        (".harness/\ndocs, scripts,\nhooks, lock", "repo"),
        (".claude/\nskills, agents,\nsettings", "agent"),
        ("CLAUDE.md\nAGENTS.md\none managed block", "repo"),
        ("Seeded once\nREADME, forms,\nconfig", "gray"),
    )
    got = []
    for cx, (label, fill) in zip(cols, received):
        got.append(s.box(cx, 600, w, 120, label, fill=fill, dashed=True))
    calls = s.box(wx, 600, ww, 120, ".github/workflows/\nharness.yml\nharness-pr.yml", fill="check", dashed=True)
    s.arrow([(476, sync_y + 80), (476, 540)], start=sync)
    s.text(490, 462, "first sync, then an update PR;\na file changed locally is kept", size=18)
    s.arrow([(1063, 600), (1063, 416)], start=calls, end=flows)
    s.text(1076, 462, "calls, pinned\nto a commit", size=18)

    ey = 850
    agent = s.box(60, ey, 408, 96, "Coding agent\nClaude Code,\nor any that reads AGENTS.md", fill="agent", dashed=True)
    hub = s.box(560, ey, 440, 96, "GitHub\nissues, labels, PRs, checks, settings", fill="gray", dashed=True)
    model = s.box(1030, ey, 180, 96, "Claude API\nAI review,\noptional", fill="model", dashed=True)
    s.arrow([(264, 750), (264, ey)], end=agent)
    s.text(278, 786, "rules and skills to follow", size=18)
    s.arrow([(968, 720), (968, ey)], start=calls, end=hub)
    s.text(790, 786, "reads and writes", size=18)
    s.arrow([(1120, 720), (1120, ey)], dashed=True, start=calls, end=model)
    return s.doc()


def main():
    out = sys.argv[1]
    for name, fn in (("functional", functional), ("architecture", architecture)):
        for dark, suffix in ((False, ""), (True, "-dark")):
            with open(f"{out}/{name}{suffix}.excalidraw", "w", encoding="utf-8", newline="\n") as f:
                json.dump(fn(dark), f, indent=1)
                f.write("\n")


if __name__ == "__main__":
    main()
