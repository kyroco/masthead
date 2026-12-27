#!/usr/bin/env python3
"""Masthead's ADR gates hold only a repository that opted in, and prime-context
injects the repository's own procedure where it has one.

1. A repository that named no ADR folder is held by no ADR gate.
2. An opted-in repository's short ADR is refused at write and blocks the stop; a full one passes.
3. An ADR folder outside the repository is held by nothing, and the session is told in one line.
4. prime-context injects the plugin's procedure, or the repository's own.

Run: python3 hooks/tests/generic-parts-test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import own_tmp  # noqa: F401

HOOKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECTIONS_GATE = os.path.join(HOOKS, "adr-sections-gate.py")
STRUCTURE_GATE = os.path.join(HOOKS, "adr-structure-gate.sh")
PRIME = os.path.join(HOOKS, "prime-context.py")

SHAPE = ["Status", "Principle Alignment", "Context", "Options Considered", "Decision",
         "Rationale", "Acceptance Criteria", "You Are Done When", "Falsifiability"]
TITLE_ONLY = "# Use a queue\n\nWe will use a queue.\n"
FULL = "# Use a queue\n\n" + "\n".join(
    "## %s\n\n%s\n" % (t, "- AC-1: one.\n- AC-2: two." if t == "Acceptance Criteria" else "Text.")
    for t in SHAPE) + "\nSee `lib/queue.py:1`.\n"

T = os.path.realpath(tempfile.mkdtemp(prefix="generic-parts-test."))
BASE_ENV = {k: v for k, v in os.environ.items()
            if k not in ("ADR_DIR", "CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT", "ADR_STRUCTURE_GATE")}

passed = failed = 0


def check(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("FAIL - %s: got %r, want %r" % (name, got, want))


def git(repo, *args):
    subprocess.run(["git", "-C", repo, "-c", "core.hooksPath=/dev/null", "-c", "user.name=t",
                    "-c", "user.email=t@example.com"] + list(args),
                   capture_output=True, check=True)


def make_repo(name, settings_env=None):
    """A git repository with one commit; its settings name ADR_DIR only when asked."""
    repo = os.path.join(T, name)
    os.makedirs(os.path.join(repo, ".claude"))
    git(repo, "init", "-q")
    with open(os.path.join(repo, "README.md"), "w") as f:
        f.write("x\n")
    if settings_env is not None:
        with open(os.path.join(repo, ".claude", "settings.json"), "w") as f:
            json.dump({"env": settings_env}, f)
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "first")
    return repo


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def sections_gate(repo, tool, tool_input, env=None):
    """The write-time gate's decision: "deny" or "allow"."""
    ran = subprocess.run([sys.executable, SECTIONS_GATE],
                         input=json.dumps({"tool_name": tool, "cwd": repo, "tool_input": tool_input}),
                         capture_output=True, text=True, cwd=repo,
                         env=env or dict(BASE_ENV, CLAUDE_PROJECT_DIR=repo))
    out = ran.stdout
    if out.strip():
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"]
    # A hook that died is not a hook that allowed: only a clean exit with nothing printed is "allow".
    return "allow" if ran.returncode == 0 else "crashed: exit {}: {}".format(ran.returncode, ran.stderr.strip()[-160:])


def structure_gate(repo, env=None):
    """The stop-time gate's exit code."""
    return subprocess.run(["bash", STRUCTURE_GATE], input="{}", capture_output=True, text=True,
                          cwd=repo, env=env or dict(BASE_ENV, CLAUDE_PROJECT_DIR=repo)).returncode


# 1. No ADR folder named.
repo = make_repo("plain", {"OTHER": "x"})
path = os.path.join(repo, "docs/adr/0002-use-a-queue.md")
check("no ADR_DIR: a short ADR is written freely",
      sections_gate(repo, "Write", {"file_path": path, "content": TITLE_ONLY}), "allow")
put(path, TITLE_ONLY)
check("no ADR_DIR: the stop is not held", structure_gate(repo), 0)

# 2. Opted in.
repo = make_repo("opted-in", {"ADR_DIR": "docs/adr"})
path = os.path.join(repo, "docs/adr/0007-use-a-queue.md")
check("opted in: a short ADR is refused at write",
      sections_gate(repo, "Write", {"file_path": path, "content": TITLE_ONLY}), "deny")
put(path, TITLE_ONLY)
check("opted in: a short ADR blocks the stop", structure_gate(repo), 2)
check("opted in: a full ADR is written", sections_gate(repo, "Write", {"file_path": path, "content": FULL}), "allow")
put(path, FULL)
check("opted in: a full ADR does not hold the stop", structure_gate(repo), 0)

repo = make_repo("opted-in-space", {"ADR_DIR": "docs/adr"})
put(os.path.join(repo, "docs/adr/ADR-0007 use a queue.md"), TITLE_ONLY)
check("a short ADR with a spaced name blocks the stop", structure_gate(repo), 2)
for command in ('echo x > "docs/adr/ADR-0009 new one.md"',
                "echo x > docs/adr/ADR-0009\\ new\\ one.md",
                'cp draft.md "docs/adr/ADR-0009 new one.md"'):
    check("a shell write to a spaced name is refused: %s" % command,
          sections_gate(repo, "Bash", {"command": command}), "deny")

# 3. A folder named with a leading "~", in a wiki clone outside the repository.
home = os.path.join(T, "tilde-home")
wiki = os.path.join(home, "projects", "wiki")
os.makedirs(os.path.join(wiki, "ADR"))
git(wiki, "init", "-q")
repo = make_repo("opted-in-tilde", {"ADR_DIR": "~/projects/wiki/ADR"})
tilde_env = dict(BASE_ENV, CLAUDE_PROJECT_DIR=repo, HOME=home)
check("a ~ folder outside the repository: the write gate holds nothing there",
      sections_gate(repo, "Write", {"file_path": os.path.join(wiki, "ADR", "ADR-0010-q.md"), "content": TITLE_ONLY},
                    env=tilde_env), "allow")
start = subprocess.run([sys.executable, PRIME, "session-start"],
                       input=json.dumps({"session_id": "g", "cwd": repo, "hook_event_name": "SessionStart"}),
                       capture_output=True, text=True, cwd=repo,
                       env=dict(tilde_env, CLAUDE_PLUGIN_OPTION_KORIUM="off")).stdout.strip()
check("a ~ folder outside the repository: the session is told in one line", len(start.splitlines()), 1)

# 4. prime-context picks the procedure.
PLUGIN_TOKEN, REPO_TOKEN = "ZQX-PLUGIN-PROC", "ZQX-REPO-PROC"
plugin = os.path.join(T, "plugin")
put(os.path.join(plugin, "references", "session-cliffs.md"), "**Opening a PR.** %s: the plugin's procedure.\n" % PLUGIN_TOKEN)
repo = make_repo("prime")
own = make_repo("prime-own")
put(os.path.join(own, ".claude", "references", "session-cliffs.md"),
    "**Opening a PR.** %s: the repository's own procedure.\n" % REPO_TOKEN)


def prompt(checkout):
    """What prime-context adds to a prompt in `checkout`, run the way a session runs it."""
    return subprocess.run([sys.executable, PRIME, "user-prompt"],
                          input=json.dumps({"session_id": "p", "cwd": checkout, "prompt": "open a PR"}),
                          capture_output=True, text=True, cwd=checkout,
                          env=dict(BASE_ENV, CLAUDE_PROJECT_DIR=checkout, CLAUDE_PLUGIN_ROOT=plugin)).stdout


plain_prompt, own_prompt = prompt(repo), prompt(own)
check("a repository with no procedure of its own gets the plugin's", PLUGIN_TOKEN in plain_prompt, True)
check("a repository with its own procedure gets that one, not the plugin's",
      (REPO_TOKEN in own_prompt, PLUGIN_TOKEN in own_prompt), (True, False))

shutil.rmtree(T, ignore_errors=True)
print("%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
