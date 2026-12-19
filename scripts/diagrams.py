#!/usr/bin/env python3
"""Draw every diagram under docs/images from its words, so no label can leave its box.

Each box is sized from the longest line it holds, at a wide estimate of the font
(0.6 of the font size per character, 0.66 when bold), and every arrow starts and
ends on a box edge. Run `python3 scripts/diagrams.py` after changing a word, then
`python3 scripts/svgcheck.py docs/images/*.svg` to prove the fit.
"""
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "images")
FONT = "-apple-system, Segoe UI, Helvetica, Arial, sans-serif"
MONO = "Menlo, Consolas, monospace"

# Palette: one color per actor, used the same way in every picture, in the style of Landfall's drawing.
INK = {"fill": "#f8fafc", "stroke": "#334155", "text": "#0f172a", "sub": "#475569"}      # documents, GitHub, neutral
YOU = {"fill": "#fdf2f8", "stroke": "#db2777", "text": "#831843", "sub": "#9d174d"}      # the person
FOREMAN = {"fill": "#f5f3ff", "stroke": "#7c3aed", "text": "#3b0764", "sub": "#6b21a8"}  # the foreman
WORKER = {"fill": "#eff6ff", "stroke": "#3b82f6", "text": "#0f172a", "sub": "#0f172a"}   # a worker, an agent
CHECK = {"fill": "#fffbeb", "stroke": "#d97706", "text": "#78350f", "sub": "#92400e"}    # readers, checks, reviewers
MEMORY = {"fill": "#f0fdfa", "stroke": "#0d9488", "text": "#134e4a", "sub": "#115e59"}   # optional memory
GOOD = {"fill": "#f0fdf4", "stroke": "#16a34a", "text": "#14532d", "sub": "#14532d"}     # landed, merged, the fix list
JUDGE = {"fill": "#ecfeff", "stroke": "#0891b2", "text": "#164e63", "sub": "#155e75"}
WARN = {"fill": "#fff7ed", "stroke": "#ea580c", "text": "#7c2d12", "sub": "#7c2d12"}
RED = {"fill": "#fef2f2", "stroke": "#dc2626", "text": "#7f1d1d", "sub": "#7f1d1d"}
OUTBOX = {"fill": "#ffffff", "stroke": "#94a3b8", "text": "#0f172a", "sub": "#475569"}
GREY = "#334155"
DARK = "#0f172a"
SOFT = "#475569"


def width_of(text, size, bold=False):
    return len(text) * size * (0.66 if bold else 0.6)


class Canvas:
    def __init__(self, w, h):
        self.w, self.h, self.parts, self.title = w, h, [], None

    def heading(self, title, sub):
        """A centered title and one line under it, drawn at the final width, as Landfall's drawing has."""
        self.title = (title, sub)

    def step(self, x, y, n, color=DARK):
        self.add(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="13" fill="{color}"/>')
        self.text(x, y + 5, str(n), size=13, color="#ffffff", anchor="middle", bold=True)

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, size=13, color=SOFT, anchor="start", bold=False, mono=False):
        weight = ' font-weight="700"' if bold else ""
        family = f' font-family="{MONO}"' if mono else ""
        shown = s.replace(" ", "\u00a0") if mono else s
        self.add(f'<text x="{x:.0f}" y="{y:.0f}" text-anchor="{anchor}" font-size="{size}"{weight}{family} fill="{color}">{esc(shown)}</text>')

    def box(self, x, y, lines, style, min_w=0, pad=14, dash=False, title_size=14, body_size=13, gap=5):
        """lines: [(text, kind)] with kind 'title', 'body' or 'mono'. Returns (x, y, w, h)."""
        widths = [width_of(t, title_size if k == "title" else body_size, bold=(k == "title")) for t, k in lines]
        w = max(min_w, max(widths) + 2 * pad)
        heights = [(title_size if k == "title" else body_size) + gap for t, k in lines]
        h = sum(heights) + 2 * pad - gap
        dashed = ' stroke-dasharray="6 3"' if dash else ""
        self.add(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="10" fill="{style["fill"]}" stroke="{style["stroke"]}" stroke-width="1.5"{dashed}/>')
        cy = y + pad
        for (t, k), lh in zip(lines, heights):
            size = title_size if k == "title" else body_size
            cy += size
            self.text(x + w / 2, cy - 2, t, size=size, color=style["text"] if k == "title" else style["sub"],
                      anchor="middle", bold=(k == "title"), mono=(k == "mono"))
            cy += gap
        return (x, y, w, h)

    def arrow(self, x1, y1, x2, y2, color=GREY, dash=False):
        dashed = ' stroke-dasharray="5 4"' if dash else ""
        self.add(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="{color}" stroke-width="1.8"{dashed} marker-end="url(#m{color[1:]})"/>')

    def path(self, d, color=GREY, dash=False, arrow=True):
        dashed = ' stroke-dasharray="5 4"' if dash else ""
        head = f' marker-end="url(#m{color[1:]})"' if arrow else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round"{dashed}{head}/>')

    def write(self, name):
        if self.title:
            t, sub = self.title
            self.parts.insert(0, f'<text x="{self.w / 2:.0f}" y="70" text-anchor="middle" font-size="15" fill="{SOFT}">{esc(sub)}</text>')
            self.parts.insert(0, f'<text x="{self.w / 2:.0f}" y="42" text-anchor="middle" font-size="26" font-weight="700" fill="{DARK}">{esc(t)}</text>')
        colors = {GREY, FOREMAN["stroke"], GOOD["stroke"], YOU["stroke"], CHECK["stroke"], RED["stroke"], WORKER["stroke"]}
        defs = "".join(f'<marker id="m{c[1:]}" viewBox="0 0 10 10" markerWidth="8" markerHeight="8" refX="9" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for c in sorted(colors))
        body = "\n  ".join(self.parts)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" font-family="{FONT}" font-size="14">\n'
               f'  <rect width="{self.w}" height="{self.h}" fill="#ffffff"/>\n  <defs>{defs}</defs>\n  {body}\n</svg>\n')
        with open(os.path.join(OUT, name), "w") as fh:
            fh.write(svg)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def mid(b):
    return b[0] + b[2] / 2


def bottom(b):
    return b[1] + b[3]


def right(b):
    return b[0] + b[2]


# ---------------------------------------------------------------- gates.svg
def gates():
    c = Canvas(1000, 400)
    c.text(40, 40, "A rule written in prose", size=20, color=DARK, bold=True)
    c.text(40, 66, '"Never push without running the tests."', size=14, color=SOFT)
    c.add('<rect x="40" y="90" width="400" height="150" rx="10" fill="#f9fafb" stroke="#d1d5db"/>')
    c.text(60, 116, "How strongly Claude follows it", size=13, color="#374151")
    c.add('<line x1="60" y1="216" x2="420" y2="216" stroke="#9ca3af"/>')
    c.text(60, 234, "hour 1", size=12); c.text(240, 234, "hour 2", size=12, anchor="middle"); c.text(420, 234, "hour 3", size=12, anchor="end")
    c.add('<path d="M 60 134 C 160 136, 240 164, 300 194 S 400 216, 420 216" fill="none" stroke="#dc2626" stroke-width="4" stroke-linecap="round"/>')
    c.text(40, 276, "It fades as the session gets long, and nobody notices", size=14, color=SOFT)
    c.text(40, 298, "until something has already slipped through.", size=14, color=SOFT)

    c.text(520, 40, "The same rule as a check", size=20, color=DARK, bold=True)
    c.text(520, 66, "A small check runs before the action, every time.", size=14, color=SOFT)
    claude = c.box(520, 100, [("Claude", "title")], WORKER, min_w=100)
    gate = c.box(680, 92, [("the check", "title"), ("tests passed on", "body"), ("this commit?", "body")], CHECK)
    c.arrow(right(claude), claude[1] + claude[3] / 2, gate[0] - 2, claude[1] + claude[3] / 2)
    c.text((right(claude) + gate[0]) / 2, claude[1] + claude[3] / 2 - 8, "git push", size=12, anchor="middle")
    pushed = c.box(right(gate) + 50, 104, [("pushed", "title")], GOOD, min_w=90)
    c.arrow(right(gate), gate[1] + 30, pushed[0] - 2, gate[1] + 30, color=GOOD["stroke"])
    c.text((right(gate) + pushed[0]) / 2, gate[1] + 22, "yes", size=12, color=GOOD["stroke"], anchor="middle")
    refused = c.box(mid(gate) - 130, bottom(gate) + 50, [("refused, with the reason", "title"), ('"run the tests, then push again"', "body")], RED, min_w=260)
    c.arrow(mid(gate), bottom(gate), mid(gate), refused[1] - 2, color=RED["stroke"])
    c.text(mid(gate) + 12, bottom(gate) + 28, "no", size=12, color=RED["stroke"])
    c.text(520, bottom(refused) + 40, "Claude reads the reason and does the right thing instead.", size=14, color=SOFT)
    c.text(520, bottom(refused) + 62, "The check runs the same way at hour one and at hour ten.", size=14, color=SOFT)
    c.text(520, bottom(refused) + 90, "In the Landfall way, a worker's hand-in of its own branch", size=12)
    c.text(520, bottom(refused) + 106, "needs no receipt: it ran the tests it chose.", size=12)
    c.text(520, bottom(refused) + 122, "A git push to landing typed by an agent is refused.", size=12)
    c.h = int(bottom(refused) + 142)
    c.write("gates.svg")


# ------------------------------------------------------------- workflow.svg
WORKER_STEPS = [
    "1. read the issue, the README, the decisions",
    "2. build, test first; search memory",
    "3. two reviewers side by side, lists merged",
    "4. fix by score, test first; one re-check",
]


def workflow():
    c = Canvas(1120, 700)
    c.heading("A run, from your issues to main", "You review the issues, a foreman plans, workers build side by side, and the work ships one of two ways.")
    work = c.box(40, 110, [("the work, written down", "title"), ("project README: why, shape, rules", "body"),
                          ("issues: from one template, drafted by an agent", "body"), ("decision records, mockups", "body")], INK)
    check = c.box(right(work) + 40, 110, [("/review-issue", "title"), ("you and an agent walk each issue, one question at a time", "body"),
                                         ("your answers go in word for word", "body"), ("ready only on your yes", "body")], CHECK)
    c.arrow(right(work), work[1] + 40, check[0] - 2, work[1] + 40)
    fy = bottom(check) + 60
    lines = [("/kickoff", "title"), ("reads the brief and every issue, learns which way the repo ships, works out the order", "body"),
             ("you decide how many workers run at once", "body")]
    fw = max(width_of(t, 14 if k == "title" else 12, bold=(k == "title")) for t, k in lines) + 28
    foreman = c.box((right(check) + 40) / 2 - fw / 2, fy, lines, FOREMAN)
    ey = (bottom(check) + foreman[1]) / 2
    c.path(f"M {mid(check):.0f} {bottom(check):.0f} L {mid(check):.0f} {ey:.0f} L {mid(foreman):.0f} {ey:.0f} L {mid(foreman):.0f} {foreman[1] - 2:.0f}")

    # three workers, the same four steps in both ways
    wy = bottom(foreman) + 70
    cols = []
    x = 40
    for n in ("41", "42", "45"):
        lines = [(f"worker for issue #{n}", "title")] + [(s, "body") for s in WORKER_STEPS]
        b = c.box(x, wy, lines, WORKER, pad=16)
        cols.append(b)
        x = right(b) + 36
    total = right(cols[-1])
    if total + 40 > c.w:
        c.w = int(total + 40)
    for b in cols:
        c.path(f"M {mid(foreman):.0f} {bottom(foreman):.0f} L {mid(foreman):.0f} {wy - 30} L {mid(b):.0f} {wy - 30} L {mid(b):.0f} {wy - 2}", color=FOREMAN["stroke"])
    c.text(mid(cols[0]), wy - 38, "one fresh session per issue, each in its own worktree", size=12, color=FOREMAN["sub"], anchor="middle")
    rx = right(cols[-1]) - 30
    c.path(f"M {rx:.0f} {wy:.0f} L {rx:.0f} {foreman[1] + foreman[3] / 2:.0f} L {right(foreman) + 2:.0f} {foreman[1] + foreman[3] / 2:.0f}", color=GREY, dash=True)
    c.text(right(foreman) + 12, foreman[1] + foreman[3] / 2 - 8, "questions and reports come back to the foreman", size=11, color=GREY)

    # the fork: which way the repository ships
    sy = bottom(cols[0]) + 56
    for b in cols:
        c.path(f"M {mid(b):.0f} {bottom(b):.0f} L {mid(b):.0f} {sy - 26}", color=GREY, arrow=False)
    c.path(f"M {mid(cols[0]):.0f} {sy - 26} L {mid(cols[-1]):.0f} {sy - 26}", color=GREY, arrow=False)
    c.text(mid(cols[0]) + 12, sy - 32, "which way does the repo ship?  project_fact.py --ships", size=12, color=GREY)
    half = (total - 40 - 30) / 2
    pr = c.box(40, sy, [("the pull request way", "title"),
                        ("5. the push check passes on the final commit", "body"),
                        ("6. one pull request, Fixes #41; the issue moves to In Review", "body"),
                        ("the foreman queues it once its checks pass and the worker cleaned up", "body"),
                        ("the merge moves main, and the issue is Done", "body")], GOOD, min_w=half, title_size=13)
    lf = c.box(right(pr) + 30, sy, [("the Landfall way", "title"),
                                    ("5. runs the tests it chose, and says which and why", "body"),
                                    ("6. hand-in.py commit, git push of its own branch, hand-in.py answer", "body"),
                                    ("Landfall lands it on landing; the worker posts its record,", "body"),
                                    ("sets the issue Done and cleans up; the foreman accepts the landing", "body")], GOOD, min_w=half, title_size=13)
    c.arrow(mid(pr), sy - 26, mid(pr), sy - 2, color=GOOD["stroke"])
    c.arrow(mid(lf), sy - 26, mid(lf), sy - 2, color=GOOD["stroke"])
    for b in (pr, lf):
        if right(b) + 40 > c.w:
            c.w = int(right(b) + 40)

    # the batch run, only on your go
    by = bottom(lf) + 46
    bw = max(width_of(t, 12) for t in ("one batch run tests all of landing; green moves main",
                                         "red: a helper names the change; its issue is reopened and fixed on top")) + 28
    batch = c.box(lf[0] + 48, by, [("you say go, before a deploy to dev", "title"),
                                       ("one batch run tests all of landing; green moves main", "body"),
                                       ("red: a helper names the change; its issue is reopened and fixed on top", "body")], YOU, title_size=13)
    c.arrow(mid(batch), bottom(lf), mid(batch), by - 2, color=YOU["stroke"], dash=True)
    if right(batch) + 40 > c.w:
        c.w = int(right(batch) + 40)

    end = c.box(40, by, [("then the foreman gives that worker its next issue", "body"),
                         ("the run ends when every issue is merged or landed,", "body"),
                         ("parked or skipped, one line per issue", "body")], FOREMAN, min_w=half)
    c.arrow(mid(pr), bottom(pr), mid(pr), by - 2, color=FOREMAN["stroke"])
    c.path(f"M {lf[0] + 20:.0f} {bottom(lf):.0f} L {lf[0] + 20:.0f} {end[1] + end[3] / 2:.0f} L {right(end) + 2:.0f} {end[1] + end[3] / 2:.0f}", color=FOREMAN["stroke"])
    low = max(bottom(batch), bottom(end))
    c.text(40, low + 30, "A worker that stops on a failure gets one message; a second failure parks the issue with a comment. Memory steps run only when Korium is connected.", size=12)
    c.h = int(low + 50)
    c.write("workflow.svg")


# --------------------------------------------------------------- review.svg
def review():
    c = Canvas(1100, 620)
    c.heading("The review", "Two reviewers who read cold, one merged list, one re-check.")
    worker = c.box(40, 170, [("the worker", "title"), ("finishes the change and sends", "body"), ("the issue, the diff, the design", "body")], WORKER)
    rx = right(worker) + 50
    revs = []
    y = 110
    for n in ("reviewer A", "reviewer B"):
        b = c.box(rx, y, [(n, "title"), ("scenario by scenario, then design,", "body"), ("queries and tests; scores 1 to 10", "body")], CHECK, min_w=230, pad=10)
        revs.append(b); y = bottom(b) + 8
    sec = c.box(rx, y, [("security reviewer, when needed", "body")], RED, min_w=230, pad=10)
    revs.append(sec); y = bottom(sec) + 8
    dbd = c.box(rx, y, [("database designer, when tables change", "body")], CHECK, min_w=230, pad=10)
    revs.append(dbd); y = bottom(dbd) + 10
    note = c.box(rx, y, [("each reads alone: no author's notes,", "body"), ("no editing, no network", "body")], OUTBOX, pad=10)
    c.arrow(right(worker), worker[1] + 40, revs[0][0] - 2, worker[1] + 40)

    jx = right(revs[0]) + 70
    merged = c.box(jx, 150, [("one merged list", "title"), ("reviewer B folds in A's list:", "body"), ("the same line and fault is", "body"), ("one item, found by both", "body")], JUDGE)
    c.arrow(right(revs[0]), revs[0][1] + 30, merged[0] - 2, merged[1] + 30)
    c.arrow(right(revs[1]), revs[1][1] + 30, merged[0] - 2, merged[1] + 60)

    ox = right(merged) + 60
    fix = c.box(ox, 110, [("fixed", "title"), ("every item found by both, and each", "body"), ("single item scored 8 or more, or", "body"), ("rejected with the line that shows it", "body")], GOOD)
    new = c.box(ox, bottom(fix) + 24, [("to the foreman", "title"), ("what the re-check still keeps:", "body"), ("it asks you; you rule", "body")], INK)
    out = c.box(ox, bottom(new) + 24, [("dropped", "title"), ("a single item scored under 8;", "body"), ("nothing is filed", "body")], OUTBOX)
    c.arrow(right(merged), merged[1] + 30, fix[0] - 2, fix[1] + fix[3] / 2, color=GOOD["stroke"])
    c.arrow(right(merged), merged[1] + 50, new[0] - 2, new[1] + new[3] / 2)
    c.arrow(right(merged), merged[1] + 70, out[0] - 2, out[1] + out[3] / 2, dash=True)
    widest = max(right(fix), right(new), right(out))
    if widest + 60 > c.w:
        c.w = int(widest + 60)

    # back to the worker, around the outside
    ay = max(bottom(out), bottom(note)) + 30
    lines = [("the same reviewer re-checks the fixes and each rejection, once;", "body"), ("the work leaves only once each item it keeps is fixed or ruled on", "body")]
    aw = max(width_of(t, 12) for t, _ in lines) + 28
    again = c.box(mid(merged) - aw / 2, ay, lines, CHECK)
    loop_y = bottom(again) + 30
    c.path(f"M {right(fix):.0f} {fix[1] + 20:.0f} L {widest + 24:.0f} {fix[1] + 20:.0f} L {widest + 24:.0f} {loop_y} L {mid(worker):.0f} {loop_y} L {mid(worker):.0f} {bottom(worker) + 2:.0f}", color=CHECK["stroke"])
    c.text(40, loop_y + 40, "Then, in the pull request way: the push check passes on the final commit, and one pull request goes up.", size=13, color=SOFT)
    c.text(40, loop_y + 60, "In the Landfall way: the worker runs the tests it chose, hands its own branch in with git, and Landfall lands it.", size=13, color=SOFT)
    c.h = int(loop_y + 80)
    c.write("review.svg")


# ------------------------------------------------------------- the day, six small pictures
def day1():
    c = Canvas(960, 230)
    c.add('<circle cx="90" cy="86" r="26" fill="#fce7f3" stroke="#db2777" stroke-width="2"/>')
    c.text(90, 91, "you", size=13, color=YOU["text"], anchor="middle", bold=True)
    c.text(90, 136, "Monday morning", size=12, anchor="middle")
    c.add('<rect x="160" y="40" width="360" height="110" rx="10" fill="#1f2937"/>')
    c.add('<circle cx="178" cy="56" r="4" fill="#f87171"/><circle cx="192" cy="56" r="4" fill="#fbbf24"/><circle cx="206" cy="56" r="4" fill="#34d399"/>')
    c.text(180, 100, "> /kickoff milestone 4", size=18, color="#e5e7eb", mono=True)
    c.text(180, 130, "one command, that's all you type", size=12, color="#9ca3af", mono=True)
    c.arrow(530, 95, 580, 95)
    items = ["milestone 4: nine issues", "#41 the sign-in page remembers the email", "#42 export a month as a file",
             "#43 refuse a save past the plan limit", "#44 show who can read a note", "#45, #46, #47, #48, #49"]
    c.box(590, 30, [(items[0], "title")] + [(t, "body") for t in items[1:]], INK)
    c.write("day-1-start.svg")


def day2():
    c = Canvas(1000, 250)
    fore = c.box(40, 70, [("the foreman", "title"), ("builds nothing yet.", "body"), ("It reads.", "body")], FOREMAN, min_w=150)
    docs = [("the project README", "why, shape, rules: the brief"), ("every issue, every comment", "your rulings arrive as comments"),
            ("the decision records", "named now, read by workers in full"), ("architecture notes and mockups", "named now, looked up by section")]
    y = 24
    boxes = []
    for t, s in docs:
        b = c.box(right(fore) + 50, y, [(t, "title"), (s, "body")], INK, title_size=13, pad=8)
        boxes.append(b); y = bottom(b) + 8
    c.arrow(right(fore), fore[1] + 40, boxes[1][0] - 2, fore[1] + 40)
    mem = c.box(right(fore) + 50, y, [("memory", "title"), ("what earlier sessions learned (optional)", "body")], MEMORY, title_size=13, pad=8, dash=True)
    boxes.append(mem)
    rule = c.box(max(right(b) for b in boxes) + 40, 60, [("the one rule of reading", "title"), ("The brief and every issue: all of it.", "body"), ("An answer quotes the section it read.", "body"),
                                        ("An issue read alone builds the wrong thing.", "body")], CHECK, title_size=13, pad=10)
    c.w = int(max(c.w, right(rule) + 30))
    c.h = int(max(bottom(boxes[-1]), bottom(rule)) + 24)
    c.write("day-2-read.svg")


def day3():
    c = Canvas(1000, 330)
    c.text(40, 34, "Before the run: you and an agent review each issue", size=17, color=DARK, bold=True)
    q = c.box(40, 50, [("/review-issue DEF-41", "title"), ("It reads the issue, your rulings, the code, and tries it live", "body"),
                       ("It says what it's about and your why, then the steps today", "body"), ("It asks about each gap, one at a time", "body"),
                       ("Only your words change it, read back first", "body")], CHECK, title_size=13)
    m = c.box(right(q) + 30, 50, [("ready only on your yes", "title"), ("The issue moves to Todo, with your yes quoted", "body"),
                                  ("The foreman starts only issues in Todo", "body"), ("One not reviewed yet is left out and named to you", "body")], CHECK, title_size=13)
    c.w = int(max(c.w, right(m) + 40))
    c.h = int(max(bottom(q), bottom(m)) + 24)
    c.write("day-3-check.svg")


def day4():
    c = Canvas(1000, 260)
    rows = ["Got it: this repo ships through Landfall.",
            "9 issues are ready, 3 can start now,",
            "6 wait until #41 lands. How many workers?",
            "",
            "#41  the sign-in page remembers the email",
            "#42  export a month as a file",
            "#44  show who can read a note"]
    plan = c.box(40, 30, [("the foreman, in a sentence", "title")] + [(r, "mono") for r in rows], FOREMAN, pad=16)
    c.arrow(right(plan), plan[1] + 90, right(plan) + 50, plan[1] + 90)
    cx = right(plan) + 100
    c.add(f'<circle cx="{cx + 60:.0f}" cy="{plan[1] + 40:.0f}" r="26" fill="#fce7f3" stroke="#db2777" stroke-width="2"/>')
    c.text(cx + 60, plan[1] + 45, "you", size=13, color=YOU["text"], anchor="middle", bold=True)
    c.text(cx + 60, plan[1] + 4, "you pick how many run at once", size=12, anchor="middle")
    ans = c.box(cx - 20, plan[1] + 90, [('"three"', "title"), ("nothing starts until you say a number", "body"),
                                        ("your no to an issue means it is not built", "body")], YOU)
    c.w = int(max(c.w, right(ans) + 40))
    c.text(40, bottom(plan) + 28, "In the pull request way the plan says so, and the 6 wait until #41's pull request merges.", size=12)
    c.h = int(bottom(plan) + 48)
    c.write("day-4-plan.svg")


def day5():
    c = Canvas(1000, 300)
    fore = c.box(40, 110, [("the foreman", "title"), ("starts three", "body")], FOREMAN, min_w=140)
    ws = []
    y = 40
    for n in ("41", "42", "44"):
        b = c.box(right(fore) + 70, y, [(f"worker for #{n}", "title"), ("its own session, its own copy of the repo", "body")], WORKER, title_size=13, pad=10)
        ws.append(b); y = bottom(b) + 12
    for b in ws:
        c.arrow(right(fore), fore[1] + fore[3] / 2, b[0] - 2, b[1] + b[3] / 2, color=FOREMAN["stroke"])
    plan = c.box(right(ws[0]) + 50, 40, [("a worker writes no plan and waits for no go", "title"),
                                        ("it reads its issue and the decisions, and builds;", "body"),
                                        ("two reviewers check the code", "body"),
                                        ("its first message is a question, a split, or its report:", "body"),
                                        ("its pull request, or the landing Landfall made", "body")], INK, title_size=13)
    c.arrow(right(ws[1]), ws[1][1] + ws[1][3] / 2, plan[0] - 2, ws[1][1] + ws[1][3] / 2)
    c.w = int(max(c.w, right(plan) + 40))
    low = max(bottom(plan), bottom(ws[-1]))
    c.text(40, low + 34, "Done, in the pull request way: every scenario has a passing test, the push check passes, and its pull request is open.", size=12)
    c.text(40, low + 52, "Done, in the Landfall way: every scenario has a passing test, it landed, its record is on the issue, the issue is Done, and it cleaned up.", size=12)
    c.text(40, low + 70, "A line the sources don't settle is a question for you, not a guess.", size=12)
    c.h = int(low + 90)
    c.write("day-5-workers.svg")


def day6():
    c = Canvas(1000, 300)
    c.add('<circle cx="90" cy="64" r="26" fill="#fce7f3" stroke="#db2777" stroke-width="2"/>')
    c.text(90, 69, "you", size=13, color=YOU["text"], anchor="middle", bold=True)
    c.add('<path d="M 128 56 h 26 v 20 a 6 6 0 0 1 -6 6 h -14 a 6 6 0 0 1 -6 -6 z" fill="#fde68a" stroke="#d97706"/><path d="M 154 62 h 6 a 5 5 0 0 1 0 10 h -6" fill="none" stroke="#d97706"/>')
    c.text(90, 180, "having coffee", size=12, anchor="middle")
    fore = c.box(330, 60, [("the foreman", "title"), ("relays your earlier answer", "body")], FOREMAN)
    ask = c.box(right(fore) + 110, 50, [("a worker asks", "title"), ('"does the limit count drafts, or only saved notes?"', "body"), ("it already re-read the issue's comments", "body")], WORKER, title_size=13)
    c.arrow(ask[0], ask[1] + 36, right(fore) + 2, ask[1] + 36)
    found = c.box(fore[0], bottom(fore) + 36, [("found in the decision record, line quoted:", "body"), ('"saved notes only." Written on the issue.', "body")], INK, pad=10)
    c.arrow(mid(fore), bottom(fore), mid(fore), found[1] - 2)
    c.path(f"M {fore[0]:.0f} {fore[1] + 30:.0f} L 230 {fore[1] + 30:.0f} L 230 150 L 90 150 L 90 92", color=YOU["stroke"], dash=True)
    c.text(160, 142, "what you have not answered", size=11, color=YOU["text"], anchor="middle")
    parked = c.box(right(found) + 30, found[1], [("a worker fails twice: the issue is parked,", "body"), ("with a comment saying what happened", "body")], WARN, pad=10)
    c.w = int(max(c.w, right(ask) + 40, right(parked) + 40))
    end = c.box(40, max(bottom(found), bottom(parked)) + 24, [("end of day: #41 landed, #42 landed, #43 landed, #44 parked (needs a decision), #45 landed ... one line per issue", "body"), ("in the pull request way each line says merged", "body")], GOOD, min_w=c.w - 80, pad=10)
    c.h = int(bottom(end) + 24)
    c.write("day-6-coffee.svg")


# ------------------------------------------------------------- work-map.svg
def workmap():
    c = Canvas(1000, 500)
    c.heading("A work map", "Example: an online shop's checkout. Each box is one task, kept as a file next to the code.")
    DONE = GOOD
    WAIT = OUTBOX
    waves = [
        ("wave 1: 2 workers", [
            ("pay-by-card", "Pay by card", "done: its check passed and it landed", DONE, []),
            ("address-form", "Enter a delivery address", "claimed: worker A pushed item-address-form", WORKER, []),
        ]),
        ("wave 2: 2 workers", [
            ("save-card", "Save the card for next time", "ready: anyone may claim it", CHECK, ["pay-by-card"]),
            ("receipt-email", "Email the receipt", "waiting on address-form", WAIT, ["address-form"]),
        ]),
        ("wave 3: 1 worker", [
            ("buy-again", "Buy again in one click", "waiting on save-card", WAIT, ["save-card"]),
        ]),
    ]
    boxes = {}
    x = 40
    top = 110
    for title, items in waves:
        y = top
        col = []
        for key, name, state, style, needs in items:
            lines = [(name, "title"), (f"task: {key}", "body"), (state, "body")]
            b = c.box(x, y, lines, style, min_w=270, title_size=13, pad=12)
            boxes[key] = b
            col.append(b)
            y = bottom(b) + 30
        c.text(x, top - 14, title, size=13, color=DARK, bold=True)
        x = max(right(b) for b in col) + 70
    for title, items in waves:
        for key, name, state, style, needs in items:
            b = boxes[key]
            for n in needs:
                a = boxes[n]
                c.arrow(right(a), a[1] + a[3] / 2, b[0] - 2, b[1] + b[3] / 2)
    low = max(bottom(b) for b in boxes.values())
    c.w = int(max(right(b) for b in boxes.values()) + 40)
    c.text(40, low + 34, "An arrow means the task on the right waits for the one on the left. A task is ready the moment everything it waits on has landed.", size=12)
    c.text(40, low + 52, "A worker claims a ready task by pushing its own branch, item-<task>. If two reach for the same one, git refuses the second push.", size=12)
    c.h = int(low + 72)
    c.write("work-map.svg")


# ------------------------------------------------------- how-masthead-works.svg (the README's flow)
def howitworks():
    c = Canvas(1100, 900)
    c.heading("How Masthead works", "Workers build your issues side by side, two reviewers check each one, and the work ships one of two ways.")
    y0 = 110
    issues = c.box(56, y0, [("your issues", "title"), ("or a milestone, each written", "body"), ("from one template", "body")], INK)
    review = c.box(right(issues) + 60, y0, [("/review-issue", "title"), ("you and an agent walk each issue;", "body"), ("ready only on your yes", "body")], YOU)
    fore = c.box(right(review) + 60, y0, [("/kickoff: the foreman", "title"), ("reads the brief and every issue,", "body"), ("plans the order, asks how many", "body")], FOREMAN)
    for a, b in ((issues, review), (review, fore)):
        c.arrow(right(a), a[1] + a[3] / 2, b[0] - 2, b[1] + b[3] / 2)
    for n, b in enumerate((issues, review, fore), 1):
        c.step(b[0] - 20, b[1] + 14, n)

    yes = c.box(0, bottom(fore) + 50, [("your yes: start 3 workers", "title")], YOU, pad=12)
    c.parts = c.parts[:-2]
    cx = (40 + right(fore)) / 2
    yes = c.box(cx - yes[2] / 2, bottom(fore) + 50, [("your yes: start 3 workers", "title")], YOU, pad=12)
    c.path(f"M {mid(fore):.0f} {bottom(fore):.0f} L {mid(fore):.0f} {bottom(fore) + 25:.0f} L {mid(yes):.0f} {bottom(fore) + 25:.0f} L {mid(yes):.0f} {yes[1] - 2:.0f}")
    c.step(yes[0] - 20, yes[1] + yes[3] / 2, 4)

    # three lanes, each a worker that writes, then two reviewers that check
    lw, gap = 300, 24
    lx = cx - (3 * lw + 2 * gap) / 2
    ly = bottom(yes) + 60
    lanes = []
    for i in range(3):
        x = lx + i * (lw + gap)
        c.add(f'<rect x="{x:.0f}" y="{ly:.0f}" width="{lw}" height="196" rx="12" fill="#ffffff" stroke="#94a3b8" stroke-width="1.5"/>')
        c.text(x + lw / 2, ly + 24, f"Worker {i + 1}", size=14, color=DARK, anchor="middle", bold=True)
        w = c.box(x + 16, ly + 36, [("writes the code and its tests", "title"), ("in its own copy of the repository", "body")], WORKER, min_w=lw - 32, title_size=13, pad=10)
        r = c.box(x + 16, bottom(w) + 30, [("two blind reviewers check it", "title"), ("the worker fixes what they find", "body")], CHECK, min_w=lw - 32, title_size=13, pad=10)
        c.arrow(mid(w), bottom(w), mid(w), r[1] - 2)
        c.path(f"M {mid(yes):.0f} {bottom(yes):.0f} L {mid(yes):.0f} {ly - 26:.0f} L {x + lw / 2:.0f} {ly - 26:.0f} L {x + lw / 2:.0f} {ly - 2:.0f}", color=FOREMAN["stroke"])
        lanes.append((x, ly, lw, 196))
    c.step(lx - 20, ly + 18, 5)

    # ship, one of two ways
    sy = ly + 196 + 64
    bar = sy - 30
    for l in lanes:
        c.path(f"M {mid(l):.0f} {bottom(l):.0f} L {mid(l):.0f} {bar:.0f}", arrow=False)
    c.path(f"M {mid(lanes[0]):.0f} {bar:.0f} L {mid(lanes[2]):.0f} {bar:.0f}", arrow=False)
    c.text(mid(lanes[0]) + 14, bar - 8, "which way does the repo ship?", size=12)
    half = (right(lanes[2]) - lanes[0][0] - 30) / 2
    pr = c.box(lanes[0][0], sy, [("the pull request way", "title"), ("one pull request per issue", "body"),
                                 ("each merge moves main, and the issue is Done", "body")], GOOD, min_w=half)
    lf = c.box(right(pr) + 30, sy, [("the Landfall way", "title"), ("the worker hands in with git;", "body"),
                                    ("Landfall lands it on landing in seconds,", "body"), ("and the issue is Done", "body")], GOOD, min_w=half)
    c.arrow(mid(pr), bar, mid(pr), sy - 2, color=GOOD["stroke"])
    c.arrow(mid(lf), bar, mid(lf), sy - 2, color=GOOD["stroke"])
    c.step(pr[0] - 20, sy + 18, 6, color=GOOD["stroke"])
    go = c.box(lf[0], bottom(lf) + 40, [("you say go, before a deploy to dev", "title"), ("one batch run tests all of landing;", "body"),
                                        ("green moves main, red goes back to its worker", "body")], YOU, min_w=lf[2])
    c.arrow(mid(lf), bottom(lf), mid(lf), go[1] - 2, color=YOU["stroke"], dash=True)
    c.w = int(max(right(fore), right(go), right(lanes[2])) + 40)
    c.h = int(bottom(go) + 30)
    c.write("how-masthead-works.svg")


if __name__ == "__main__":
    for draw in (gates, workflow, review, day1, day2, day3, day4, day5, day6, workmap, howitworks):
        draw()
    print("drawn:", ", ".join(sorted(os.listdir(OUT))))
