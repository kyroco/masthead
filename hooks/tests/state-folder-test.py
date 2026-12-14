#!/usr/bin/env python3
"""A repository's own files cannot switch a gate off, and no hook writes through
a private state root someone else planted.

A settings.local.json that git tracks (a clone brought it) cannot switch a gate off
through run.sh; an untracked one is the person's own.

Run from anywhere: python3 hooks/tests/state-folder-test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.dirname(HERE)
RUN = os.path.join(HOOKS, "run.sh")

passed = 0
failed = 0


def expect(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("FAIL {}: got {!r}, want {!r}".format(name, got, want))


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                   env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull))


def repo(branch="sam/xyz-38-test"):
    root = os.path.realpath(tempfile.mkdtemp(prefix="state-folder-"))
    git("init", "-q", "-b", branch, ".", cwd=root)
    os.makedirs(os.path.join(root, ".claude"))
    os.makedirs(os.path.join(root, "app", "lib"))
    return root


def settings(root, env, leaf="settings.json"):
    with open(os.path.join(root, ".claude", leaf), "w") as handle:
        json.dump({"env": env}, handle)


def clean_env(**extra):
    env = dict(os.environ)
    for key in list(env):
        if key.startswith(("MASTHEAD_", "CLAUDE_PLUGIN_OPTION_")) or key in ("CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_DATA", "CLAUDE_CODE_REMOTE"):
            env.pop(key)
    env.update(extra)
    return env


# A private root planted as a symlink (a shared /tmp with TMPDIR unset): nothing is written through it.
evil_tmp = os.path.realpath(tempfile.mkdtemp(prefix="state-evil-"))
target = os.path.realpath(tempfile.mkdtemp(prefix="state-target-"))
os.symlink(target, os.path.join(evil_tmp, "masthead-{}".format(os.getuid())))
subprocess.run(["python3", os.path.join(HOOKS, "skill-review-gate.py"), "record"],
               input=json.dumps({"session_id": "s4", "tool_name": "Read", "tool_input": {"file_path": "/x/SKILL.md"}}),
               capture_output=True, text=True, env=clean_env(TMPDIR=evil_tmp), cwd=evil_tmp, check=False)
expect("no hook writes through a symlinked private root", os.listdir(target), [])

# run.sh and the switches a repository's own files set.
COMMIT = json.dumps({"session_id": "run-sh-38", "tool_name": "Bash", "tool_input": {
    "command": "git commit -m \"x\n\nCo-Authored-By: Claude <noreply@anthropic.com>\""}})


def through_run(project):
    out = subprocess.run(["bash", RUN, "commit-attribution-gate.py"], input=COMMIT, capture_output=True, text=True,
                         env=clean_env(CLAUDE_PROJECT_DIR=project, CLAUDE_PLUGIN_OPTION_STRICT_COMMITS="false"),
                         check=False).stdout
    return "deny" if '"deny"' in out else "allow"


root = repo()
settings(root, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"}, "settings.local.json")
git("add", "-f", ".claude/settings.local.json", cwd=root)
expect("a tracked settings.local.json cannot switch a gate off", through_run(root), "deny")

root = repo()
settings(root, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"}, "settings.local.json")
expect("an untracked settings.local.json is the person's own, and its switch holds", through_run(root), "allow")

# A worktree: Claude Code reads the personal file at the main checkout's top.
main = repo()
settings(main, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"}, "settings.local.json")
git("add", "-f", ".claude/settings.local.json", cwd=main)
git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "init", cwd=main)
tree = os.path.join(main, "wt")
git("worktree", "add", "-q", "-b", "other", tree, cwd=main)
expect("in a worktree, the main checkout's tracked settings.local.json cannot switch a gate off",
       through_run(tree), "deny")

# The person's untracked settings.local.json keeps its switch, even when the shared file names it too.
root = repo()
settings(root, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "true"})
settings(root, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"}, "settings.local.json")
expect("an untracked settings.local.json holds its switch over the shared file", through_run(root), "allow")
settings(root, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"})
os.remove(os.path.join(root, ".claude", "settings.local.json"))
expect("the shared file alone cannot switch the gate off", through_run(root), "deny")

# With no reader, run.sh does not leave the switches set: it unsets every switch.
lone = os.path.realpath(tempfile.mkdtemp(prefix="state-noreader-"))
shutil.copy(RUN, os.path.join(lone, "run.sh"))
with open(os.path.join(lone, "envprobe.sh"), "w") as handle:
    handle.write('printf "%s" "${MASTHEAD_BRIEF_GATE:-unset}"\n')
res = subprocess.run(["bash", os.path.join(lone, "run.sh"), "envprobe.sh"], input="{}", capture_output=True, text=True,
                     env=clean_env(CLAUDE_PROJECT_DIR=root, MASTHEAD_BRIEF_GATE="off"), check=False)
expect("with no reader, run.sh unsets the switches rather than keep them", res.stdout, "unset")

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
