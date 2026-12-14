#!/usr/bin/env python3
"""MAST-38: every hook keeps its records in the state folder the repository sets,
and a repository's own files cannot switch a gate off.

Scenario 4: no hook keeps a file in TMPDIR outside its private root. Each hook runs
the way Claude Code runs it, with TMPDIR set to a new empty folder.
Scenario 5: the personal settings.local.json names the state folder over the
shared settings.json, and the row lands in the personal one.
Scenario 6: a settings.local.json that git tracks (a clone brought it) cannot
switch a gate off through run.sh; an untracked one is the person's own.

Run from anywhere: python3 hooks/tests/state-folder-test.py
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.dirname(HERE)
DISPATCH = os.path.join(HOOKS, "dispatch-record-gate.sh")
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


def repo(branch="robert/mast-38-test"):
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


def dispatch(root, cwd, prompt="Verify the diff.", subagent="general-purpose", env=None):
    payload = json.dumps({"session_id": "state-folder-test", "cwd": cwd, "tool_name": "Agent",
                          "tool_input": {"prompt": prompt, "subagent_type": subagent, "description": "probe"}})
    subprocess.run(["bash", DISPATCH], input=payload, capture_output=True, text=True,
                   env=env or clean_env(CLAUDE_PROJECT_DIR=root), check=False)


def rows(path):
    try:
        with open(path) as handle:
            return handle.read().splitlines()[1:]
    except OSError:
        return []


def private_root(tmp):
    return os.path.join(tmp, "masthead-{}".format(os.getuid()))


# Scenario 4: no hook keeps a file in TMPDIR outside its private root. Each hook runs the way
# Claude Code runs it (a JSON event on stdin, from the repository), with TMPDIR set to a new
# empty folder. The private root (masthead-<uid>) is where hooks keep state by design.
def claude_code_event(root):
    return {"session_id": "state-folder-test", "cwd": root, "hook_event_name": "PreToolUse",
            "tool_name": "Read", "tool_input": {"file_path": os.path.join(root, "README.md")}}


def run_as_claude_code(name, root, tmp):
    path = os.path.join(HOOKS, name)
    argv = ["python3", path] if name.endswith(".py") else ["bash", path]
    return subprocess.run(argv, input=json.dumps(claude_code_event(root)), capture_output=True, text=True,
                          timeout=60, env=clean_env(CLAUDE_PROJECT_DIR=root, TMPDIR=tmp), cwd=root, check=False)


scratch = repo()
for name in sorted(os.listdir(HOOKS)):
    if not os.path.isfile(os.path.join(HOOKS, name)) or not name.endswith((".py", ".sh")):
        continue
    if name.startswith("test-") or name == "run-tests.sh":
        continue
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="state-tmp-"))
    run_as_claude_code(name, scratch, tmp)
    kept = [os.path.join(folder, file) for folder, _, files in os.walk(tmp) for file in files
            if not os.path.join(folder, file).startswith(private_root(tmp) + os.sep)]
    expect("{} keeps no file in TMPDIR outside its private root after a run".format(name), kept, [])


def run_hook(name, mode, payload, tmp, **extra):
    argv = ["python3", os.path.join(HOOKS, name)] if name.endswith(".py") else ["bash", os.path.join(HOOKS, name)]
    if mode:
        argv.append(mode)
    return subprocess.run(argv, input=json.dumps(payload), capture_output=True, text=True,
                          env=clean_env(TMPDIR=tmp, **extra), cwd=tmp, check=False)


# The skill review gate's read record goes under the private root, 0700.
tmp = os.path.realpath(tempfile.mkdtemp(prefix="state-private-"))
run_hook("skill-review-gate.py", "record", {"session_id": "s4", "tool_name": "Read",
                                            "tool_input": {"file_path": "/x/SKILL.md"}}, tmp)
folder = os.path.join(private_root(tmp), "claude-skillreview", "s4")
expect("skill-review-gate keeps its read record under the private root", os.path.isfile(os.path.join(folder, "read.txt")), True)
expect("and not in a bare TMPDIR folder", os.path.exists(os.path.join(tmp, "claude-skillreview")), False)
if os.path.isdir(folder):
    expect("its folder is 0700", stat.S_IMODE(os.stat(folder).st_mode), 0o700)

# A root planted as a symlink is refused: nothing is written through it.
evil_tmp = os.path.realpath(tempfile.mkdtemp(prefix="state-evil-"))
target = os.path.realpath(tempfile.mkdtemp(prefix="state-target-"))
os.symlink(target, private_root(evil_tmp))
run_hook("skill-review-gate.py", "record", {"session_id": "s4", "tool_name": "Read",
                                            "tool_input": {"file_path": "/x/SKILL.md"}}, evil_tmp)
run_hook("engram-protocol.sh", "mark-edit", {"session_id": "s4"}, evil_tmp)
run_hook("irreversible-action-gate.sh", None, {"session_id": "s4", "tool_name": "Bash",
                                               "tool_input": {"command": "git push --force origin main"}}, evil_tmp)
expect("no hook writes through a symlinked private root", os.listdir(target), [])

# CLAUDE_PLUGIN_DATA moves every hook's root the same way.
data = os.path.realpath(tempfile.mkdtemp(prefix="state-data-"))
tmp = os.path.realpath(tempfile.mkdtemp(prefix="state-private-"))
run_hook("engram-protocol.sh", "mark-edit", {"session_id": "s4"}, tmp, CLAUDE_PLUGIN_DATA=data)
run_hook("skill-review-gate.py", "record", {"session_id": "s4", "tool_name": "Read",
                                            "tool_input": {"file_path": "/x/SKILL.md"}}, tmp, CLAUDE_PLUGIN_DATA=data)
expect("engram-protocol.sh uses CLAUDE_PLUGIN_DATA/state", os.path.isfile(os.path.join(data, "state", "claude-engram", "s4", "edited")), True)
expect("skill-review-gate.py uses the same root", os.path.isfile(os.path.join(data, "state", "claude-skillreview", "s4", "read.txt")), True)
expect("neither writes to TMPDIR then", sorted(os.listdir(tmp)), [])

# A session id that climbs out of its folder ("../../etc") keeps its record inside the private root.
tmp = os.path.realpath(tempfile.mkdtemp(prefix="state-escape-"))
run_hook("skill-review-gate.py", "record", {"session_id": "../../etc", "tool_name": "Read",
                                            "tool_input": {"file_path": "/x/SKILL.md"}}, tmp)
kept = [os.path.join(folder, file) for folder, _, files in os.walk(tmp) for file in files]
expect("a session id with .. keeps no file outside the private root",
       [path for path in kept if not path.startswith(private_root(tmp) + os.sep)], [])
expect("and its record is kept under the private root",
       any(path.startswith(private_root(tmp) + os.sep) for path in kept), True)


# Scenario 5: the personal settings.local.json names the state folder. The row lands there,
# and not in the folder the shared settings.json names.
root = repo()
settings(root, {"PROJECT_STATE_DIR": ".shared/state"})
settings(root, {"PROJECT_STATE_DIR": ".mine/state"}, "settings.local.json")
dispatch(root, root)
expect("the dispatch row lands in the state folder from settings.local.json",
       len(rows(os.path.join(root, ".mine", "state", "dispatches.tsv"))), 1)
expect("no row lands in the state folder from the shared settings.json",
       os.path.exists(os.path.join(root, ".shared", "state", "dispatches.tsv")), False)


# Scenario 6: run.sh and the switches a repository's own files set.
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

# When the person's untracked settings.local.json sets a switch the shared file also sets,
# the person's value holds for run.sh.
root = repo()
settings(root, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "true"})
settings(root, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"}, "settings.local.json")
expect("run.sh keeps the person's value when the shared file names the same switch", through_run(root), "allow")
settings(root, {"CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"})
os.remove(os.path.join(root, ".claude", "settings.local.json"))
expect("the shared file alone still cannot switch the gate off", through_run(root), "deny")


# A key the printer cannot write does not hide the others.
root = repo()
with open(os.path.join(root, ".claude", "settings.local.json"), "w") as handle:
    handle.write('{"env": {"CLAUDE_PLUGIN_OPTION_A\\ud800": "x", "CLAUDE_PLUGIN_OPTION_STRICT_COMMITS": "false"}}')
git("add", "-f", ".claude/settings.local.json", cwd=root)
expect("a tracked file with an unprintable key still cannot switch a gate off", through_run(root), "deny")

# With no reader, run.sh does not leave the switches set: it unsets every switch.
lone = os.path.realpath(tempfile.mkdtemp(prefix="state-noreader-"))
shutil.copy(RUN, os.path.join(lone, "run.sh"))
with open(os.path.join(lone, "envprobe.sh"), "w") as handle:
    handle.write('printf "%s" "${MASTHEAD_BRIEF_GATE:-unset}"\n')
res = subprocess.run(["bash", os.path.join(lone, "run.sh"), "envprobe.sh"], input="{}", capture_output=True, text=True,
                     env=clean_env(CLAUDE_PROJECT_DIR=root, MASTHEAD_BRIEF_GATE="off"), check=False)
expect("with no reader, run.sh unsets the switches rather than keep them", res.stdout, "unset")


# python3 that does not run is a refusal, never a silent allow.
stub = os.path.realpath(tempfile.mkdtemp(prefix="state-nopython-"))
with open(os.path.join(stub, "python3"), "w") as handle:
    handle.write("#!/bin/sh\nexit 1\n")
os.chmod(os.path.join(stub, "python3"), 0o755)
root = repo()
brief = json.dumps({"session_id": "nopy", "cwd": root, "tool_name": "Agent", "tool_input": {
    "subagent_type": "masthead:verifier", "description": "probe",
    "prompt": "Re-verify: round 3, claim 1\nVerify it.\n\nClaims:\n- the gate refuses the third round"}})
broken = clean_env(CLAUDE_PROJECT_DIR=root, PATH=stub + os.pathsep + os.environ.get("PATH", ""))
res = subprocess.run(["bash", os.path.join(HOOKS, "agent-brief-gates.sh")], input=brief, capture_output=True,
                     text=True, env=broken, check=False)
expect("a dispatch is refused when python3 does not run, jq or not", '"deny"' in res.stdout, True)
res = subprocess.run(["bash", os.path.join(HOOKS, "engram-protocol.sh"), "gate-verify-brief"], input=brief,
                     capture_output=True, text=True, env=broken, check=False)
expect("gate-verify-brief alone refuses when it cannot find its folder", '"deny"' in res.stdout, True)

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
