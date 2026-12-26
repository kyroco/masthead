#!/usr/bin/env python3
"""`project_fact.py --landfall` answers `on` or `off`: whether this repository lands through Landfall.

Landfall is the one way a Masthead repository ships, and it lands every change on main. The fact is `on`
when the repository's settings say so (PROJECT_LANDFALL), and `off` for anything else: a repository that
is not set up yet.

Run from anywhere: python3 hooks/tests/landfall-fact-test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import own_tmp  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
FACT = os.path.join(PLUGIN, "hooks", "project_fact.py")

passed = 0
failed = 0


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


def repo(settings=None):
    """A clone of a fresh origin, with `settings` as the env block of its .claude/settings.json when given."""
    base = os.path.realpath(tempfile.mkdtemp(prefix="landfall-fact-"))
    origin, work = os.path.join(base, "origin"), os.path.join(base, "work")
    git(base, "init", "-q", "--bare", "-b", "main", origin)
    git(base, "clone", "-q", origin, work)
    with open(os.path.join(work, "README.md"), "w") as handle:
        handle.write("hi\n")
    if settings is not None:
        os.makedirs(os.path.join(work, ".claude"))
        with open(os.path.join(work, ".claude", "settings.json"), "w") as handle:
            json.dump({"env": settings}, handle)
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "main")
    git(work, "push", "-q", "origin", "HEAD:main")
    return base, work


def landfall(cwd, project, home):
    env = dict(os.environ, HOME=home)
    env.pop("CLAUDE_PROJECT_DIR", None)
    env.pop("MASTHEAD_WORKSPACE", None)
    if project:
        env["CLAUDE_PROJECT_DIR"] = project
    r = subprocess.run([sys.executable, FACT, "--landfall"], capture_output=True, text=True, cwd=cwd, env=env)
    return r.returncode, r.stdout.strip()


made = []
for name, settings, said in (
        ("no settings file", None, "off"),
        ("settings that do not name Landfall", {}, "off"),
        ("PROJECT_LANDFALL on", {"PROJECT_LANDFALL": "on"}, "on"),
        ("PROJECT_LANDFALL off", {"PROJECT_LANDFALL": "off"}, "off"),
        ("the old branch setting alone", {"PROJECT_LANDFALL_BRANCH": "main"}, "off")):
    base, work = repo(settings)
    made.append(base)
    expect("the Landfall fact with " + name, landfall(work, work, os.path.join(base, "home")), (0, said))

# Asked from a worktree with no project dir, as a worker's Bash call asks it: the main checkout's settings answer.
base, work = repo({"PROJECT_LANDFALL": "on"})
made.append(base)
tree = os.path.join(base, "tree")
git(work, "worktree", "add", "-q", "-b", "side", tree)
expect("the Landfall fact from a worktree", landfall(tree, None, os.path.join(base, "home")), (0, "on"))

for path in made:
    shutil.rmtree(path, ignore_errors=True)
print("landfall fact: {} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
