#!/usr/bin/env python3
"""Warn a repository opting in to the batch run about the three things its Gate may key on.

Kyroco's first real batch run (run 44591628232, November 19, 2026) went green,
but its Gate had to change in three ways first (Korium 601448c5):
  1. Under the starter the Gate runs as a called workflow on a push event, and
     github.workflow_ref names masthead-batch.yml, so logic keyed on
     workflow_dispatch misses a batch run.
  2. github.event.before as a diff base sees only the last push, not the batch.
  3. The verdict check is named "gate / gate", not "gate", and a workflow_run
     helper keyed on the workflow name "Gate" does not see "Masthead batch".

`gate.py snags` reads the stored Gate, the workflows it calls and the workflow_run helpers, and points at
each line that keys on one of the three, and at each workflow a push to landing or main would start. Lines
already fixed the way Kyroco did are not pointed at.

Run from anywhere: python3 hooks/tests/gate-snags-test.py
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
GATE = os.path.join(PLUGIN, "skills", "setup", "gate.py")

passed = 0
failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL {}{}".format(name, (": " + str(detail)[:600]) if detail else ""))


def repo(files):
    root = os.path.realpath(tempfile.mkdtemp(prefix="gate-snags-"))
    os.mkdir(os.path.join(root, ".git"))
    for rel, text in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    return root


def snags(root):
    env = dict(os.environ)
    env.pop("CLAUDE_PROJECT_DIR", None)
    env.pop("MASTHEAD_WORKSPACE", None)
    run = subprocess.run([sys.executable, GATE, "snags", "--root", root],
                         capture_output=True, text=True, env=env)
    try:
        return run.returncode, json.loads(run.stdout), run.stderr
    except ValueError:
        return run.returncode, None, run.stdout + run.stderr


STORED = '{\n  "workflow": ".github/workflows/gate.yml",\n  "starts": ["workflow_call", "workflow_dispatch"]\n}\n'

# A Gate that keys on all three, the way Kyroco's did before its first batch.
BEFORE = """name: Gate
on:
  pull_request:
  workflow_dispatch:   # started by hand
  workflow_call:
jobs:
  changes:
    runs-on: ubuntu-latest
    steps:
      - name: Diff base
        env:
          BASE: ${{ github.event.pull_request.base.sha || github.event.before }}
        run: git diff --name-only "$BASE...HEAD"
  plan-checks:
    if: github.event_name == 'pull_request' || endsWith(github.workflow_ref, '/gate.yml@refs/heads/main')
    uses: ./.github/workflows/gate-plan.yml
  gate:
    needs: [changes]
    runs-on: ubuntu-latest
    steps:
      - run: echo verdict
"""

PLAN = """name: Plan
on:
  workflow_call:
jobs:
  plan:
    runs-on: ${{ github.event_name == 'workflow_dispatch' && 'self-hosted' || 'ubuntu-latest' }}
    steps:
      - run: gh api "repos/x/y/commits/$SHA/check-runs?check_name=gate"
"""

RETRY = """name: Retry
on:
  workflow_run:
    workflows: [Gate]
    types: [completed]
jobs:
  retry:
    if: github.event.workflow_run.name == 'Gate'
    runs-on: ubuntu-latest
    steps:
      - run: echo retry
"""

# The same Gate after Kyroco's fixes: a batch arm beside each dispatch test,
# the diff against main, the helper listening to both names.
AFTER = """name: Gate
on:
  pull_request:
  workflow_dispatch:
  workflow_call:
jobs:
  changes:
    runs-on: ubuntu-latest
    steps:
      - name: Diff base
        env:
          BASE: ${{ github.event.pull_request.base.sha || 'origin/main' }}
        run: git diff --name-only "$BASE...HEAD"
  plan-checks:
    if: >-
      github.event_name == 'pull_request'
      || (github.event_name == 'workflow_dispatch' && github.ref != 'refs/heads/main')
      || (github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/landing'
      && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/landing'))
      || (github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/hotfix'
      && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/hotfix'))
    runs-on: ubuntu-latest
    steps:
      - run: echo plan
  gate:
    needs: [plan-checks]
    uses: ./.github/workflows/gate-plan.yml
"""
# The batch arm as advised before a hotfix had its own pile.
LANDING_ONLY = AFTER.replace(
    "      || (github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/hotfix'\n"
    "      && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/hotfix'))\n", "")

# The helper fixed, not deleted: it lists both names and its test matches both.
RETRY_AFTER = RETRY.replace("workflows: [Gate]", "workflows: [Gate, Masthead batch]").replace(
    "    if: github.event.workflow_run.name == 'Gate'\n",
    "    if: github.event.workflow_run.name == 'Gate' || github.event.workflow_run.name == 'Masthead batch'\n")

# A called workflow fixed the way the snags say: the diff base keeps github.event.before only behind a
# batch arm, and the check lookup matches both names.
PLAN_AFTER = """name: Plan
on:
  workflow_call:
jobs:
  plan:
    runs-on: ubuntu-latest
    env:
      BASE: ${{ ((github.ref == 'refs/heads/landing' && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/landing')) || (github.ref == 'refs/heads/hotfix' && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/hotfix'))) && 'origin/main' || github.event.before }}
    steps:
      - run: gh api "repos/x/y/commits/$SHA/check-runs" --jq '.check_runs[] | select(.name == "gate" or .name == "gate / gate")'
"""

STARTER = "name: Masthead batch\non:\n  workflow_dispatch:\njobs: {}\n"

# Setup points at each line a batch run misses, and only those.
root = repo({".claude/gate.json": STORED, ".github/workflows/gate.yml": BEFORE,
             ".github/workflows/gate-plan.yml": PLAN, ".github/workflows/retry.yml": RETRY,
             ".github/workflows/masthead-batch.yml": STARTER,
             ".github/workflows/tests.yml": "name: Tests\non: push\njobs: {}\n",
             ".github/workflows/deploy.yml": "name: Deploy\non:\n  push:\n    branches-ignore: [landing]\njobs: {}\n",
             ".github/workflows/other.yml": "name: Other\non:\n  workflow_dispatch:\njobs: {}\n"})
code, out, err = snags(root)
found = {(s["workflow"], s["line"], s["kind"]) for s in (out or {}).get("snags", [])}
check("a Gate keyed the old way is pointed at each line a batch run misses, and only those",
      code == 0 and (out or {}).get("status") == "snags" and found == {
          (".github/workflows/gate.yml", 15, "event"),
          (".github/workflows/gate.yml", 12, "base"),
          (".github/workflows/gate-plan.yml", 8, "check"),
          (".github/workflows/retry.yml", 4, "helper"),
          (".github/workflows/retry.yml", 8, "check"),
          (".github/workflows/tests.yml", 2, "landing-push"),
          (".github/workflows/tests.yml", 2, "main-push"),
          (".github/workflows/deploy.yml", 3, "main-push")}, sorted(found) or err)

# The same Gate fixed the way Kyroco fixed it is clear.
root = repo({".claude/gate.json": STORED, ".github/workflows/gate.yml": AFTER,
             ".github/workflows/gate-plan.yml": PLAN_AFTER, ".github/workflows/retry.yml": RETRY_AFTER})
code, out, err = snags(root)
check("a Gate fixed the way Kyroco did has no snags",
      code == 0 and out and out.get("status") == "clear" and out.get("snags") == [], out or err)

# The push arm once advised is never true now that a batch starts on a go.
PUSH_ARM = AFTER.replace("github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/landing'",
                         "github.event_name == 'push' && github.ref == 'refs/heads/landing'")
root = repo({".claude/gate.json": STORED, ".github/workflows/gate.yml": PUSH_ARM})
code, out, err = snags(root)
check("the old push arm is pointed at, and only that line",
      [(s["line"], s["kind"]) for s in (out or {}).get("snags", [])] == [(18, "push")], out or err)

# A hotfix's run is on refs/heads/hotfix, so a batch arm that matches landing alone misses it.
root = repo({".claude/gate.json": STORED, ".github/workflows/gate.yml": LANDING_ONLY,
             ".github/workflows/gate-plan.yml": PLAN_AFTER, ".github/workflows/retry.yml": RETRY_AFTER})
code, out, err = snags(root)
check("a batch arm that matches landing alone is pointed at, and only that arm",
      [(s["workflow"], s["line"], s["kind"]) for s in (out or {}).get("snags", [])]
      == [(".github/workflows/gate.yml", 19, "hotfix")], out or err)

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
