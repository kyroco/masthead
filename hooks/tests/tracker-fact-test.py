#!/usr/bin/env python3
"""A repository says where its issues live, and whether its tests are labeled.

`project_fact.py --tracker` prints `github` or `linear` for the repository, from
ISSUE_TRACKER in the env block of its .claude settings; no setting, or one that
names neither, is GitHub, exactly as before. `--linear-team` prints the team key
from LINEAR_TEAM_KEY, upper case, or nothing. `--test-labels` prints `on` or
`off`, from PROJECT_TEST_LABELS; no setting is `off`.

Run from anywhere: python3 hooks/tests/tracker-fact-test.py
"""
import json
import os
import subprocess
import sys
import tempfile

import own_tmp  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "project_fact.py")

passed = 0
failed = 0


def repo():
    root = tempfile.mkdtemp(prefix="tracker-fact-")
    os.mkdir(os.path.join(root, ".git"))
    os.mkdir(os.path.join(root, ".claude"))
    return root


def settings(root, env, leaf="settings.json"):
    with open(os.path.join(root, ".claude", leaf), "w") as handle:
        json.dump({"env": env}, handle)


def ask(root, flag, cwd=None, project=True):
    """Run the real script. project=False is a skill's Bash call: Claude Code
    sets CLAUDE_PROJECT_DIR only for hooks, so the shell there has none."""
    env = dict(os.environ)
    env.pop("CLAUDE_PROJECT_DIR", None)
    env.pop("CLAUDE_CODE_REMOTE", None)
    env.pop("MASTHEAD_WORKSPACE", None)
    if project:
        env["CLAUDE_PROJECT_DIR"] = root
    out = subprocess.run([sys.executable, SCRIPT, flag], cwd=cwd or root, env=env,
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()


def expect(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("FAIL {}: got {!r}, want {!r}".format(name, got, want))


# Scenario 1: a repository whose settings name no tracker, or one Masthead does not know, uses GitHub.
root = repo()
expect("no settings file", ask(root, "--tracker"), "github")
settings(root, {"ISSUE_TRACKER": "gitlab"})
expect("a tracker Masthead does not know", ask(root, "--tracker"), "github")

# Scenario 2: setup writes the answer to either settings file.
root = repo()
settings(root, {"ISSUE_TRACKER": "linear", "LINEAR_TEAM_KEY": "ABC"})
expect("linear in settings.json", ask(root, "--tracker"), "linear")
expect("team key", ask(root, "--linear-team"), "ABC")
root = repo()
settings(root, {"ISSUE_TRACKER": "Linear ", "LINEAR_TEAM_KEY": "kor"}, "settings.local.json")
expect("linear in settings.local.json, any case", ask(root, "--tracker"), "linear")
expect("team key in upper case", ask(root, "--linear-team"), "KOR")

# The personal file wins, as it does in Claude Code itself.
root = repo()
settings(root, {"ISSUE_TRACKER": "github"})
settings(root, {"ISSUE_TRACKER": "linear", "LINEAR_TEAM_KEY": "KOR"}, "settings.local.json")
expect("personal file over shared file", ask(root, "--tracker"), "linear")

# A skill runs the check through the Bash tool, which has no CLAUDE_PROJECT_DIR. The repository the shell is in answers.
root = repo()
settings(root, {"ISSUE_TRACKER": "linear", "LINEAR_TEAM_KEY": "KOR"})
sub = os.path.join(root, "lib")
os.mkdir(sub)
expect("skill's shell, a folder inside", ask(root, "--tracker", cwd=sub, project=False), "linear")

# A worker's shell in a git worktree reads the main checkout's answer, so every worker of one repository agrees.
main = tempfile.mkdtemp(prefix="tracker-main-")
subprocess.run(["git", "init", "-q", main], check=True)
subprocess.run(["git", "-C", main, "-c", "user.name=t", "-c", "user.email=t@t",
                "commit", "-q", "--allow-empty", "-m", "init"], check=True)
os.mkdir(os.path.join(main, ".claude"))
settings(main, {"ISSUE_TRACKER": "linear"})
tree = os.path.join(tempfile.mkdtemp(prefix="tracker-tree-"), "wt")
subprocess.run(["git", "-C", main, "worktree", "add", "-q", tree], check=True)
expect("worker's shell in a worktree", ask(tree, "--tracker", project=False), "linear")

# A checkout that is not the session's repository supplies no facts.
other = repo()
settings(other, {"ISSUE_TRACKER": "linear"})
env = dict(os.environ, CLAUDE_PROJECT_DIR=repo())
out = subprocess.run([sys.executable, SCRIPT, "--root", other, "--tracker"], env=env,
                     capture_output=True, text=True, check=True).stdout.strip()
expect("another repository's settings", out, "github")

# MAST-168 S5: only a repository that turned test labels on is asked for them.
root = repo()
expect("MAST-168 S5: test labels, never set", ask(root, "--test-labels", project=False), "off")
settings(root, {"PROJECT_TEST_LABELS": "on"})
expect("MAST-168 S5: test labels, turned on", ask(root, "--test-labels", project=False), "on")
settings(root, {"PROJECT_TEST_LABELS": "off"})
expect("MAST-168 S5: test labels, turned off", ask(root, "--test-labels", project=False), "off")

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
