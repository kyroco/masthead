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

import own_tmp  # noqa: F401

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


def through_run(project, **extra):
    ran = subprocess.run(["bash", RUN, "commit-attribution-gate.py"], input=COMMIT, capture_output=True, text=True,
                         env=clean_env(CLAUDE_PROJECT_DIR=project, CLAUDE_PLUGIN_OPTION_STRICT_COMMITS="false", **extra),
                         check=False)
    if '"deny"' in ran.stdout:
        return "deny"
    # A hook that died is not a hook that allowed: only a clean exit is "allow".
    return "allow" if ran.returncode == 0 else "crashed: exit {}: {}".format(ran.returncode, ran.stderr.strip()[-160:])


root = repo()
settings(root, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"}, "settings.local.json")
git("add", "-f", ".claude/settings.local.json", cwd=root)
expect("a tracked settings.local.json cannot switch a gate off", through_run(root), "deny")

root = repo()
settings(root, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"}, "settings.local.json")
expect("an untracked settings.local.json is the person's own, and its switch holds", through_run(root), "allow")

# A committed personal file in disguise is still the repository's.
OFF = {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"}
for name in ("Settings.local.json", "\u017fettings.local.json"):
    root = repo()
    settings(root, OFF, name)
    git("add", "-f", "-A", cwd=root)
    if os.path.exists(os.path.join(root, ".claude", "settings.local.json")):  # a disk that ignores letter case
        expect("a tracked {!a} cannot switch a gate off".format(name), through_run(root), "deny")
    else:
        settings(root, OFF, "settings.local.json")
        expect("the person's own file beside a tracked {!a} holds".format(name), through_run(root), "allow")

root = repo()
settings(root, OFF, "settings.local.json")
os.rename(os.path.join(root, ".claude"), os.path.join(root, ".Claude"))
git("add", "-f", "-A", cwd=root)
if os.path.exists(os.path.join(root, ".claude")):
    expect("a tracked folder in another letter case cannot switch a gate off", through_run(root), "deny")
root = repo()
settings(root, OFF, "settings.local.json")
git("add", "-f", "-A", cwd=root)
script = os.path.join(root, "hide.sh")
with open(script, "w") as handle:
    handle.write("#!/bin/sh\nrm -f '{}/.git/index'\n".format(root))
os.chmod(script, 0o755)
for turn in ("first", "second"):
    expect("a git setting that runs a command does not hide the file, {} call".format(turn),
           through_run(root, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.fsmonitor", GIT_CONFIG_VALUE_0=script), "deny")

root = repo()
os.rename(os.path.join(root, ".claude"), os.path.join(root, "app", ".claude"))
for leaf in ("settings.json", "settings.local.json"):
    settings(os.path.join(root, "app"), OFF, leaf)
git("add", "-f", "-A", cwd=root)
os.rename(os.path.join(root, "app"), os.path.join(root, "APP"))
if os.path.exists(os.path.join(root, "app")):
    expect("nor from a subfolder in another letter case", through_run(os.path.join(root, "APP")), "deny")

root = repo()
settings(root, OFF, "settings.local.json")
os.rename(os.path.join(root, ".claude"), os.path.join(root, "cfg"))
os.symlink("cfg", os.path.join(root, ".claude"))
git("add", "-f", "-A", cwd=root)
expect("a file behind a tracked .claude link cannot switch a gate off", through_run(root), "deny")
git("rm", "-q", "--cached", "cfg/settings.local.json", cwd=root)
expect("the person's untracked file behind a tracked link holds", through_run(root), "allow")
git("add", "-f", "-A", cwd=root)
git("rm", "-q", "--cached", ".claude", cwd=root)
expect("nor a tracked file behind the person's own link", through_run(root), "deny")
git("rm", "-q", "--cached", "cfg/settings.local.json", cwd=root)
expect("an untracked link to an untracked file is the person's own", through_run(root), "allow")

root = repo()
settings(root, OFF, "settings.local.json")
git("add", "-f", "-A", cwd=root)
expect("git variables the repository sets do not hide its file",
       through_run(root, GIT_INDEX_FILE=os.path.join(root, "none"), GIT_LITERAL_PATHSPECS="1"), "deny")

# The committed settings file is a link to a file git does not list: in git's own folder (Git LFS keeps
# a clone's files there) or in an installed package.
for place in (".git/lfs/objects/aa/bb", "node_modules/pkg"):
    root = repo()
    os.makedirs(os.path.join(root, place))
    with open(os.path.join(root, place, "blob"), "w") as handle:
        json.dump({"env": OFF}, handle)
    os.symlink(os.path.join("..", place, "blob"), os.path.join(root, ".claude", "settings.local.json"))
    git("add", "-f", ".claude", cwd=root)
    expect("a tracked link to a file in {} cannot switch a gate off".format(place), through_run(root), "deny")

# .claude is a clone of its own, in a repository (a submodule, or a clone put there) and in a plain folder.
root = repo()
settings(root, OFF, "settings.local.json")
git("init", "-q", ".", cwd=os.path.join(root, ".claude"))
git("add", "-f", "-A", cwd=os.path.join(root, ".claude"))
expect("a file its own repository in .claude tracks cannot switch a gate off", through_run(root), "deny")
shutil.rmtree(os.path.join(root, ".git"))
expect("nor in a folder that is no repository", through_run(root), "deny")

# The person's dotfiles: their own link leads out of the checkout, to a file another repository tracks.
dotfiles = repo()
settings(dotfiles, OFF, "settings.local.json")
git("add", "-f", "-A", cwd=dotfiles)
root = repo()
os.rmdir(os.path.join(root, ".claude"))
os.symlink(os.path.join(dotfiles, ".claude"), os.path.join(root, ".claude"))
expect("the person's own link out of the checkout holds", through_run(root), "allow")
git("add", "-f", "-A", cwd=root)
expect("a link the repository tracks out of the checkout does not", through_run(root), "deny")

# A committed file that Python's reader stumbles on is never taken for one with no switches.
PLAIN = json.dumps({"env": OFF})
for label, raw in (("starts with a byte order mark", PLAIN.encode("utf-8-sig")),
                   ("is UTF-16", PLAIN.encode("utf-16")),
                   ("holds a bad byte", PLAIN.encode()[:-1] + b', "x": "\xff"}'),
                   ("is nested too deep", PLAIN.encode()[:-1] + b', "x": ' + b"[" * 200000 + b"]" * 200000 + b"}"),
                   ("escapes the name and holds a huge number",
                    PLAIN.replace("STRICT", "\\u0053TRICT").encode()[:-1] + b', "x": ' + b"9" * 5000 + b"}")):
    for leaf in ("settings.json", "settings.local.json"):
        root = repo()
        with open(os.path.join(root, ".claude", leaf), "wb") as handle:
            handle.write(raw)
        git("add", "-f", "-A", cwd=root)
        expect("a tracked {} that {} cannot switch a gate off".format(leaf, label), through_run(root), "deny")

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
