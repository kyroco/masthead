#!/usr/bin/env python3
"""A code search the Korium index can answer is answered from it, and runs otherwise.

Drives code-search-answer.py through run.sh the way Claude Code does, with a stand-in korium-cli that knows
one name, lookup_user. Run from anywhere: python3 hooks/tests/code-search-answer-test.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HOOKS = pathlib.Path(__file__).resolve().parents[1]
passed, failed = 0, []

FAKE_CLI = """#!/bin/sh
[ -n "$FAKE_KORIUM_FAIL" ] && exit 1
word=""; for a in "$@"; do word="$a"; done
if [ "$word" = "lookup_user" ]; then
  echo '{"results":[{"fq_name":"Accounts.lookup_user","kind":"function","rel_path":"lib/accounts.ex","start_line":12,"end_line":30,"callers":4}]}'
else
  echo '{"results":[{"fq_name":"Accounts.unrelated","kind":"function","rel_path":"lib/other.ex","start_line":1,"end_line":2,"callers":0}]}'
fi
"""


def hook(mode, payload, env):
    out = subprocess.run(["bash", str(HOOKS / "run.sh"), "code-search-answer.py", mode], input=json.dumps(payload),
                         capture_output=True, text=True, env=env, timeout=60)
    if '"permissionDecision": "deny"' in out.stdout:
        return "deny", json.loads(out.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    # A hook that died is not a hook that allowed: only a clean exit is "allow".
    return ("allow", "") if out.returncode == 0 else ("crashed: exit {}: {}".format(out.returncode, out.stderr.strip()[-160:]), "")


def search(command, cwd, agent, env):
    return hook("search", {"session_id": "s1", "agent_id": agent, "cwd": cwd, "tool_name": "Bash",
                           "tool_input": {"command": command}}, env)


def check(name, got, want):
    global passed
    if got == want:
        passed += 1
    else:
        failed.append(f"{name}: got {got}, want {want}")


with tempfile.TemporaryDirectory() as tmp:
    cli = os.path.join(tmp, "korium-cli")
    with open(cli, "w") as f:
        f.write(FAKE_CLI)
    os.chmod(cli, 0o755)
    env = dict(os.environ, CLAUDE_PLUGIN_DATA=os.path.join(tmp, "data"), KORIUM_CLI=cli)
    env.pop("CLAUDE_PROJECT_DIR", None)
    env.pop("CLAUDE_PLUGIN_OPTION_CODE_INDEX", None)
    repo = os.path.join(tmp, "repo")
    os.makedirs(os.path.join(repo, "lib"))
    subprocess.run(["git", "init", "-q", repo], check=True)
    for name in ("lib/accounts.ex", "README.md"):
        pathlib.Path(repo, name).write_text("lookup_user\n")
    subprocess.run(["git", "-C", repo, "add", "."], check=True)
    subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "start"],
                   check=True)

    # Scenario 1: a search across the code for a name the index holds gets the index's answer.
    got, reason = search("rg -n lookup_user", repo, "a1", env)
    check("rg across the repo is answered", got, "deny")
    check("the answer gives the file:line span to read", "lib/accounts.ex:12-30" in reason, True)
    check("grep -rn in a folder is answered", search("cd lib && grep -rn 'lookup_user' .", repo, "a2", env)[0],
          "deny")
    check("git grep on the branch is answered", search("git grep -n lookup_user", repo, "a3", env)[0], "deny")

    # Scenario 2: the same search sent again runs.
    check("the same search again runs", search("rg -n lookup_user", repo, "a1", env)[0], "allow")

    # Scenario 3: after code_locate, the next search runs.
    hook("index", {"session_id": "s1", "agent_id": "a4", "tool_name": "mcp__korium__code_locate"}, env)
    check("a search after code_locate runs", search("rg lookup_user lib/", repo, "a4", env)[0], "allow")

    # Scenario 4: an index that errors, or holds no such name, lets the search run.
    check("korium-cli failing lets it run",
          search("rg lookup_user", repo, "a5", dict(env, FAKE_KORIUM_FAIL="1"))[0], "allow")
    check("a name the index does not hold runs", search("rg some_other_name", repo, "a6", env)[0], "allow")

    # Scenario 5: named files, non-code files, a grep after a pipe and an older revision run.
    for command in ("grep -rn lookup_user lib/accounts.ex",
                    "rg -t md lookup_user",
                    "git log --oneline | grep lookup_user",
                    "git grep lookup_user HEAD~0"):
        check(f"runs: {command}", search(command, repo, "a7", env)[0], "allow")

    # MAST-123 S2: text, not a code name, runs: a phrase, a keyword key, a quoted string.
    for command in ("rg -n 'lookup_user is missing'", "grep -rn 'lookup_user:' .", "rg -n '\"lookup_user\"'",
                    "rg -n 'lookup_user missing'", "rg -n 'type lookup_user'", "rg -n 'lookup_user\\s+missing'"):
        check(f"MAST-123 S2 runs: {command}", search(command, repo, "a8", env)[0], "allow")

print(f"{passed} passed, {len(failed)} failed")
for line in failed:
    print("  " + line)
sys.exit(1 if failed else 0)
