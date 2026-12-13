#!/usr/bin/env python3
"""MAST-74: what each agent may do, read from the settings block of its file.

Reads only the frontmatter (between the first two --- lines) of agents/*.md, never the prose.
A change that gives an agent a tool its role must not have, changes its model or effort, or stops it loading
its Korium tools fails here.

Run from anywhere: python3 hooks/tests/agent-settings-test.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
WRITERS = ["Write", "Edit", "MultiEdit", "NotebookEdit"]
EDITORS = ["Edit", "MultiEdit", "NotebookEdit"]

# agent: (model, effort, tools it must not hold and must deny). Every agent holds Agent, to start readers of
# its own; hooks/helper-gate.py refuses any other (MAST-92). A worker that sets no model or effort gets these,
# so the review agents' rows are MAST-93 S1 to S4: the verifier on Haiku at high (S1), the adjudicator (S2),
# the architecture reviewer (S3) on Opus at high, where Robert put them back the same day, and the security
# reviewer (S4) on Opus at medium.
RULES = {
    "adjudicator": ("opus", "high", WRITERS),
    "architecture-reviewer": ("opus", "high", EDITORS),
    "builder": ("haiku", "high", ["Bash", "NotebookEdit"]),
    "database-designer": ("opus", "high", WRITERS),
    "diagnoser": ("opus", "medium", WRITERS),
    "reader": ("haiku", "high", WRITERS),
    "security-reviewer": ("opus", "medium", EDITORS),
    "verifier": ("haiku", "high", EDITORS),
}
# The only issue tracker calls an agent may hold: reads.
TRACKER_READS = {"get_issue", "list_comments", "issue_read"}


def settings(path):
    lines = path.read_text().split("\n")
    assert lines[0] == "---", f"{path.name}: no settings block"
    block = lines[1:lines.index("---", 1)]
    out = {}
    for line in block:
        if line[:1] in " #" or ":" not in line:
            continue
        key, _, value = line.partition(":")
        out[key] = value.strip()
    return out


def items(value):
    return [t.strip() for t in value.split(",") if t.strip()]


problems = []
files = sorted(p.stem for p in (ROOT / "agents").glob("*.md"))
for name in sorted(set(files) ^ set(RULES)):
    problems.append(f"{name}: agent file and rule table disagree")
for name in sorted(set(files) & set(RULES)):
    s = settings(ROOT / "agents" / f"{name}.md")
    model, effort, never = RULES[name]
    tools, denied = items(s.get("tools", "")), items(s.get("disallowedTools", ""))
    if s.get("model") != model:
        problems.append(f"{name}: model is {s.get('model')!r}, must be {model!r}")
    if s.get("effort") != effort:
        problems.append(f"{name}: effort is {s.get('effort')!r}, must be {effort!r}")
    if "Agent" not in tools or "Agent" in denied:
        problems.append(f"{name}: cannot start readers of its own (Agent)")
    for t in never:
        if t in tools:
            problems.append(f"{name}: holds {t}")
        if t not in denied:
            problems.append(f"{name}: does not deny {t}")
    for t in tools:
        if ("inear" in t or "github" in t.lower()) and t.rsplit("__", 1)[-1] not in TRACKER_READS:
            problems.append(f"{name}: holds issue tracker tool {t}, which may write")
    if "ToolSearch" not in tools:
        problems.append(f"{name}: cannot load its deferred Korium tools (no ToolSearch)")
    for server in ("mcp__korium", "mcp__claude_ai_korium"):
        if not any(t == server or t.startswith(server + "__") for t in tools):
            problems.append(f"{name}: does not load {server} tools")

if problems:
    print("\n".join(problems))
    sys.exit(1)
print(f"ok: {len(files)} agent settings blocks hold their limits")
