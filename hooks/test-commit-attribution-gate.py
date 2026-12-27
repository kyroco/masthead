#!/usr/bin/env python3
"""Prove commit-attribution-gate.py refuses AI attribution in a commit message or PR body and allows the rest.

    python3 hooks/test-commit-attribution-gate.py
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
import own_tmp  # noqa: E402,F401

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "commit-attribution-gate.py")
TRAILER = "Claude-Session: https://claude.ai/code/session_01HPDy8sWRBqXFP397evvg9S"
LINK = "https://claude.ai/code/session_01ABC"


def decide(tmp, command=None, raw=None, tool="Bash"):
    payload = raw if raw is not None else json.dumps({
        "session_id": "s", "cwd": tmp, "tool_name": tool, "tool_input": {"command": command}})
    ran = subprocess.run(["python3", HOOK], input=payload, capture_output=True, text=True,
                         check=False, cwd=tmp)
    out = ran.stdout.strip()
    if not out:
        # A hook that died is not a hook that allowed: only a clean exit with nothing printed is "allow".
        return "allow" if ran.returncode == 0 else "crashed: exit {}: {}".format(ran.returncode, ran.stderr.strip()[-160:])
    try:
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"]
    except Exception:
        return "unparseable: " + out[:70]


def connector_pr(body):
    return json.dumps({"session_id": "s", "tool_name": "mcp__claude_ai_GitHub__create_pull_request",
                       "tool_input": {"owner": "acme", "repo": "site", "title": "t", "head": "b",
                                      "base": "main", "body": body}})


def main():
    tmp = tempfile.mkdtemp(prefix="commit-gate-")
    with open(os.path.join(tmp, "msg.txt"), "w") as fh:
        fh.write("Fix the thing\n\nBody.\n\n" + TRAILER + "\n")
    with open(os.path.join(tmp, "clean.txt"), "w") as fh:
        fh.write("Fix the thing\n\nBody with no attribution.\n")

    cases = [
        ("trailer in -m", "deny", {"command": 'git commit -m "Fix\n\n' + TRAILER + '"'}),
        ("trailer after a cd", "deny", {"command": "cd /tmp && git commit -q -m 'x\n" + TRAILER + "'"}),
        ("trailer with an env prefix and git -C", "deny",
         {"command": "GIT_AUTHOR_DATE=now git -C /tmp/x commit -m 'x\n" + TRAILER + "'"}),
        ("trailer in a -F file", "deny", {"command": "git commit -F msg.txt"}),
        ("trailer in a --file= file", "deny", {"command": "git commit --file=msg.txt"}),
        ("Claude as co-author", "deny",
         {"command": 'git commit -m "x\n\nCo-Authored-By: Claude <noreply@anthropic.com>"'}),
        ("gh pr create with a session link", "deny", {"command": 'gh pr create --title t --body "b\n\n' + LINK + '"'}),
        ("connector PR with a session link", "deny", {"raw": connector_pr("b\n\n" + LINK)}),
        ("a clean commit", "allow", {"command": 'git commit -m "Fix the thing"'}),
        ("a clean -F file", "allow", {"command": "git commit -F clean.txt"}),
        ("a human co-author", "allow", {"command": 'git commit -m "x\n\nCo-Authored-By: Dana Ruiz <dana@example.com>"'}),
        ("a grep for the trailer", "allow", {"command": "grep -rn 'Claude-Session:' .claude/hooks"}),
        ("connector PR with a clean body", "allow", {"raw": connector_pr("Fixes #27")}),
        ("another tool", "allow", {"command": "git commit -m '" + TRAILER + "'", "tool": "Write"}),
        ("malformed JSON", "allow", {"raw": "{not json"}),
    ]
    failures = 0
    for label, expected, extra in cases:
        got = decide(tmp, **extra)
        if got != expected:
            failures += 1
            print("FAIL {}: expected {}, got {}".format(label, expected, got))
    print("{} passed, {} failed".format(len(cases) - failures, failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
