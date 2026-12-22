#!/usr/bin/env python3
"""Setup works out how a repository's Gate is run, and stores it after one yes.

`gate.py look` works out the Gate and writes nothing; `gate.py store` stores it, and `look` then answers
"stored". `project_fact.py --gate`, the reader the batch run calls, prints the stored answer and never works
it out. `gate.py documents` asks once which paths are documents, and stores the answer beside the Gate.

Run from anywhere: python3 hooks/tests/gate-fact-test.py
"""
import json
import os
import subprocess
import sys
import tempfile

import own_tmp  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
FACT = os.path.join(PLUGIN, "hooks", "project_fact.py")
GATE = os.path.join(PLUGIN, "skills", "setup", "gate.py")

passed = 0
failed = 0


GATE_YML = """# The checks.
name: Gate

on:
  pull_request:
  merge_group:
    types: [checks_requested]
  workflow_dispatch:
  workflow_call:
    secrets:
      TOKEN:
        required: false
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - run: echo on
"""

PR_ONLY = """name: tests
on:
  push:
  pull_request:
jobs: {}
"""


def expect(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("FAIL {}: got {!r}, want {!r}".format(name, got, want))


def repo():
    root = os.path.realpath(tempfile.mkdtemp(prefix="gate-fact-"))
    os.mkdir(os.path.join(root, ".git"))
    return root


def write(root, rel, text=""):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)
    return path


def snapshot(root):
    """Every file under root with its contents, to show nothing changed."""
    files = {}
    for folder, _, leaves in os.walk(root):
        for leaf in leaves:
            path = os.path.join(folder, leaf)
            with open(path, "rb") as handle:
                files[os.path.relpath(path, root)] = handle.read()
    return files


def env_for(project=None):
    env = dict(os.environ)
    env.pop("CLAUDE_PROJECT_DIR", None)
    env.pop("MASTHEAD_WORKSPACE", None)
    if project:
        env["CLAUDE_PROJECT_DIR"] = project
    return env


def run_gate(root, *args):
    r = subprocess.run([sys.executable, GATE] + list(args) + ["--root", root],
                       capture_output=True, text=True, env=env_for())
    return r.returncode, r.stdout, r.stderr


def look(root):
    code, out, err = run_gate(root, "look")
    return json.loads(out) if code == 0 else {"error": err}


def read_fact(cwd, project=None):
    r = subprocess.run([sys.executable, FACT, "--gate"], capture_output=True, text=True,
                       cwd=cwd, env=env_for(project))
    return r.returncode, r.stdout.strip()


# A workflow named Gate that can be started is found, and nothing is written.
root = repo()
write(root, ".github/workflows/gate.yml", GATE_YML)
write(root, ".github/workflows/tests.yml", PR_ONLY)
before = snapshot(root)
got = look(root)
expect("found", (got.get("status"), got.get("workflow"), got.get("starts")),
       ("found", ".github/workflows/gate.yml", ["workflow_call", "workflow_dispatch"]))
expect("look writes nothing", snapshot(root), before)

# With no workflow named Gate, the one on pull requests that can be started is the Gate.
root = repo()
write(root, ".github/workflows/ci.yaml", "name: CI\non: [pull_request, workflow_dispatch]\njobs: {}\n")
write(root, ".github/workflows/nightly.yml", "name: Nightly\non:\n  schedule:\n    - cron: '0 5 * * *'\n  workflow_dispatch:\njobs: {}\n")
got = look(root)
expect("by pull request", (got.get("status"), got.get("workflow")), ("found", ".github/workflows/ci.yaml"))

# Two candidates, so setup asks which.
root = repo()
write(root, ".github/workflows/a.yml", "name: A\non:\n  pull_request:\n  workflow_call:\njobs: {}\n")
write(root, ".github/workflows/b.yml", "name: B\n'on':\n  - merge_group\n  - workflow_dispatch\njobs: {}\n")
got = look(root)
expect("choose", (got.get("status"), [c["workflow"] for c in got.get("choices", [])]),
       ("choose", [".github/workflows/a.yml", ".github/workflows/b.yml"]))

# The pull-request workflow cannot be started alone but calls a reusable one that can: that one is the Gate.
root = repo()
write(root, ".github/workflows/ci.yml",
      "name: CI\non:\n  pull_request:\njobs:\n  checks:\n    uses: ./.github/workflows/checks.yml\n    secrets: inherit\n")
write(root, ".github/workflows/checks.yml", "name: Checks\non:\n  workflow_call:\njobs: {}\n")
got = look(root)
expect("reusable workflow", (got.get("status"), got.get("workflow"), got.get("starts")),
       ("found", ".github/workflows/checks.yml", ["workflow_call"]))

# No Gate that can be started: nothing written, and store of one is refused.
root = repo()
write(root, ".github/workflows/tests.yml", PR_ONLY)
before = snapshot(root)
expect("none status", look(root).get("status"), "none")
code, out, err = run_gate(root, "store", ".github/workflows/tests.yml")
expect("store refuses unstartable, writing nothing", (code, snapshot(root) == before), (1, True))

# The yes stores it; the next look reads it and does not work it out again.
root = repo()
write(root, ".github/workflows/gate.yml", GATE_YML)
code, out, err = run_gate(root, "store", ".github/workflows/gate.yml")
expect("store exit", code, 0)
with open(os.path.join(root, ".claude", "gate.json")) as handle:
    stored = json.load(handle)
expect("stored shape", stored, {"workflow": ".github/workflows/gate.yml", "starts": ["workflow_call", "workflow_dispatch"]})
write(root, ".github/workflows/Gate.yaml", "name: Gate\non: [workflow_dispatch]\njobs: {}\n")
got = look(root)
expect("stored wins", (got.get("status"), got.get("workflow")), ("stored", ".github/workflows/gate.yml"))

# The reader prints the stored answer from a subfolder, with no project dir, as a skill's shell runs it.
sub = os.path.join(root, "lib", "deep")
os.makedirs(sub)
code, out = read_fact(sub)
expect("reader answer", (code, json.loads(out) if out else None),
       (0, {"workflow": ".github/workflows/gate.yml", "starts": ["workflow_call", "workflow_dispatch"]}))
# The reader never works it out: a repository with a Gate workflow but nothing stored gets nothing.
fresh = repo()
write(fresh, ".github/workflows/gate.yml", GATE_YML)
expect("reader does not work it out", read_fact(fresh), (1, ""))

# A committed .claude/gate.json that is a symlink is never written through.
root = repo()
write(root, ".github/workflows/gate.yml", GATE_YML)
outside = os.path.realpath(tempfile.mkdtemp(prefix="gate-outside-"))
target = write(outside, "rcfile", "export KEEP=1\n")
os.makedirs(os.path.join(root, ".claude"))
os.symlink(target, os.path.join(root, ".claude", "gate.json"))
code, out, err = run_gate(root, "store", ".github/workflows/gate.yml")
with open(target) as handle:
    expect("store refuses a symlinked gate.json, the target untouched", (code, handle.read()), (1, "export KEEP=1\n"))


# Setup asks once which paths are documents, and stores the answer. A path offered here skips the Gate, so
# no code file is ever offered.
def documents_look(root):
    code, out, err = run_gate(root, "documents")
    return json.loads(out) if code == 0 else {"error": err}


root = repo()
write(root, ".github/workflows/gate.yml", GATE_YML)
write(root, "docs/guide.md", "guide\n")
write(root, "README.md", "readme\n")
write(root, "LICENSE", "license\n")
write(root, "mix.exs", "code\n")
write(root, "notes.txt", "not offered: .txt only for the named files\n")
run_gate(root, "store", ".github/workflows/gate.yml")
before = snapshot(root)
got = documents_look(root)
expect("never asked: setup offers the docs folder and the top-level documents",
       (got.get("status"), got.get("suggest"), snapshot(root) == before), ("ask", ["docs/*", "LICENSE", "README.md"], True))

code, out, err = run_gate(root, "documents", "--store", "docs/*", "README.md", "docs/*")
with open(os.path.join(root, ".claude", "gate.json")) as handle:
    stored = json.load(handle)
expect("the yes stores the paths beside the Gate, once each", (code, stored),
       (0, {"workflow": ".github/workflows/gate.yml", "starts": ["workflow_call", "workflow_dispatch"],
            "documents": ["docs/*", "README.md"]}))
expect("asked again, the answer is stored", documents_look(root), {"status": "stored", "documents": ["docs/*", "README.md"]})
run_gate(root, "store", ".github/workflows/gate.yml")
expect("storing the Gate again keeps the stored paths", documents_look(root),
       {"status": "stored", "documents": ["docs/*", "README.md"]})
code, out, err = run_gate(root, "documents", "--none")
expect("a no is stored as an empty list", (code, documents_look(root)), (0, {"status": "stored", "documents": []}))
before = snapshot(root)
code, out, err = run_gate(root, "documents", "--store", "docs/*", "*")
expect("a pattern that would skip the Gate for every pile is refused", (code != 0, snapshot(root) == before), (True, True))

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
