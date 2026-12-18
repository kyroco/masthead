#!/usr/bin/env python3
"""`project_fact.py --ships` answers one of two ways: `landfall` or `pull-request`.

It is the one fact a session reads to tell which way a change reaches main.
It prints `landfall` when the repository's settings say it lands through
Landfall (PROJECT_LANDFALL), and `pull-request` for anything else, a
repository that opted in to the batch run included (MAST-143).

MAST-143 S1: a repository with PROJECT_LANDFALL on ships the Landfall way.
MAST-143 S2: a repository with no Landfall and no batch run ships the pull request way.
MAST-143 S3: a repository that opted in to the batch run, with no Landfall, ships the pull request way.

Run from anywhere: python3 hooks/tests/ships-fact-test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
FACT = os.path.join(PLUGIN, "hooks", "project_fact.py")

passed = 0
failed = 0

GATE_JSON = json.dumps({"workflow": ".github/workflows/gate.yml", "starts": ["workflow_call", "workflow_dispatch"]})
GATE_YML = "name: Gate\non:\n  workflow_call:\n  workflow_dispatch:\njobs: {}\n"
STARTER = "name: Masthead batch\non:\n  push:\n    branches: [landing]\njobs: {}\n"


def expect(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("FAIL {}: got {!r}, want {!r}".format(name, got, want))


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True,
                       env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                                GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))
    if r.returncode != 0:
        raise SystemExit("git {} failed: {}".format(" ".join(args), r.stderr))
    return r.stdout


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def repo(landing=None, on_main=None):
    """A clone of a fresh origin. `landing` and `on_main` map paths to text (None for no such branch)."""
    base = os.path.realpath(tempfile.mkdtemp(prefix="ships-fact-"))
    origin, work = os.path.join(base, "origin"), os.path.join(base, "work")
    git(base, "init", "-q", "--bare", "-b", "main", origin)
    git(base, "clone", "-q", origin, work)
    write(work, "README.md", "hi\n")
    for rel, text in (on_main or {}).items():
        write(work, rel, text)
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "main")
    git(work, "push", "-q", "origin", "HEAD:main")
    if landing is not None:
        git(work, "switch", "-q", "-c", "landing")
        for rel, text in landing.items():
            write(work, rel, text)
        git(work, "add", "-A")
        git(work, "commit", "-q", "--allow-empty", "-m", "landing")
        git(work, "push", "-q", "origin", "HEAD:landing")
        git(work, "switch", "-q", "main")
        git(work, "branch", "-q", "-D", "landing")
    git(work, "fetch", "-q", "origin")
    return base, work


def ships(cwd, project="same"):
    env = dict(os.environ)
    env.pop("CLAUDE_PROJECT_DIR", None)
    env.pop("MASTHEAD_WORKSPACE", None)
    if project == "same":
        env["CLAUDE_PROJECT_DIR"] = cwd
    elif project:
        env["CLAUDE_PROJECT_DIR"] = project
    r = subprocess.run([sys.executable, FACT, "--ships"], capture_output=True, text=True, cwd=cwd, env=env)
    return r.returncode, r.stdout.strip()


OPTED_IN = {".claude/gate.json": GATE_JSON, ".github/workflows/gate.yml": GATE_YML,
            ".github/workflows/masthead-batch.yml": STARTER}
made = []

# MAST-143 S2: no batch setup at all, no landing branch: the pull request way.
base, work = repo()
made.append(base)
expect("MAST-143 S2: no Landfall and no batch run", ships(work), (0, "pull-request"))

# MAST-143 S3: both batch files on origin/landing, the Gate's workflow there too, and no Landfall: still the pull
# request way, asked from a worktree with no project dir, as a worker's Bash call asks it.
base, work = repo(landing=OPTED_IN)
made.append(base)
tree = os.path.join(base, "tree")
git(work, "worktree", "add", "-q", "-b", "side", tree)
expect("MAST-143 S3: opted in to the batch run, no Landfall", ships(tree, project=None), (0, "pull-request"))


# A repository whose settings say it lands through Landfall ("on", with no server address)
# lands through it, and the folder Landfall's helper gives an agent (~/landfall/<its work branch, with each /
# made ->, outside the workspace) reads that repository's facts.
def fact_in(cwd, project, home, *args):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=project, HOME=home)
    r = subprocess.run([sys.executable, FACT] + list(args), capture_output=True, text=True, cwd=cwd, env=env)
    return r.returncode, r.stdout.strip()


LANDFALL_SETTINGS = json.dumps({"env": {"PROJECT_LANDFALL": "on",
                                        "ISSUE_TRACKER": "linear", "LINEAR_TEAM_KEY": "ABC"}})
# MAST-143 S1: the settings say on, even with the batch run set up: the Landfall way, with no address to give.
base, work = repo(landing=OPTED_IN)
made.append(base)
write(work, ".claude/settings.json", LANDFALL_SETTINGS)
home = os.path.join(base, "home")
expect("MAST-143 S1: Landfall on ships the Landfall way", fact_in(work, work, home, "--ships"), (0, "landfall"))
# The agent's folder is a checkout of the shared branch at ~/landfall/<work branch>.
folder = os.path.join(home, "landfall", "claude-project-thread-ada")
git(base, "clone", "-q", os.path.join(base, "origin"), folder)
expect("the folder ships the Landfall way", fact_in(folder, work, home, "--ships"), (0, "landfall"))
# The folder holds branch content, so its own settings never supply a fact, as in a worktree.
write(folder, ".claude/settings.json", json.dumps({"env": {"ISSUE_TRACKER": "github"}}))
expect("the folder's own settings are not read", fact_in(folder, work, home, "--tracker"), (0, "linear"))
# A worker started in a worktree has that worktree as its workspace; its Landfall folder still ships Landfall.
tree = os.path.join(base, "tree")
git(work, "worktree", "add", "-q", "-b", "side", tree)
expect("the folder of a worker in a worktree ships the Landfall way",
       fact_in(folder, tree, home, "--ships"), (0, "landfall"))
# MAST-135: a session's own helper (--folders ~/landfall/<folder>) gives ~/landfall/<folder>/<agent>.
nested = os.path.join(home, "landfall", "robert-def-1", "robert-def-1")
git(base, "clone", "-q", os.path.join(base, "origin"), nested)
write(nested, ".claude/settings.json", json.dumps({"env": {"ISSUE_TRACKER": "github"}}))
expect("MAST-135 S1: a session's own helper folder ships the Landfall way",
       fact_in(nested, work, home, "--ships"), (0, "landfall"))
expect("MAST-135 S1: and reads the repository's facts, not the folder's",
       fact_in(nested, work, home, "--tracker"), (0, "linear"))
# A repository with the Landfall switch written off reads no facts from a clone under ~/landfall.
base, work = repo(landing=OPTED_IN)
made.append(base)
write(work, ".claude/settings.json", json.dumps({"env": {"ISSUE_TRACKER": "linear", "PROJECT_LANDFALL": "off"}}))
home = os.path.join(base, "home")
folder = os.path.join(home, "landfall", "ada", "ada")
git(base, "clone", "-q", os.path.join(base, "origin"), folder)
expect("MAST-135 S2: a clone under ~/landfall reads no facts", fact_in(folder, work, home, "--tracker"), (0, "github"))

for path in made:
    shutil.rmtree(path, ignore_errors=True)
print("ships fact: {} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
