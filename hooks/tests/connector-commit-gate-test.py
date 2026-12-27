#!/usr/bin/env python3
"""Prove a GitHub connector call that builds a commit on GitHub from file contents is refused.

    python3 hooks/tests/connector-commit-gate-test.py

A commit made that way never exists in the checkout, so the pre-push test receipt is never asked for it.
"""
import json
import os
import subprocess
import sys

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "connector-commit-gate.py")
FILES = [{"path": "a.py", "content": "x = 1\n"}]


def decision(tool, env_extra=None, **fields):
    env = dict(os.environ)
    env.pop("MASTHEAD_DONE_GATE", None)
    env.update(env_extra or {})
    raw = json.dumps({"session_id": "connector-commit-gate", "tool_name": tool,
                      "tool_input": dict({"owner": "acme", "repo": "site", "branch": "octocat/27-x"}, **fields)})
    ran = subprocess.run(["python3", HOOK], input=raw, capture_output=True, text=True, check=False, env=env)
    if '"permissionDecision": "deny"' in ran.stdout.replace('":"', '": "'):
        return "deny"
    # A hook that died is not a hook that allowed: only a clean exit is "allow".
    return "allow" if ran.returncode == 0 else "crashed: exit {}: {}".format(ran.returncode, ran.stderr.strip()[-160:])


def main():
    cases = [
        ("push_files", decision("mcp__claude_ai_GitHub__push_files", message="m", files=FILES), "deny"),
        ("create_or_update_file", decision("mcp__claude_ai_GitHub__create_or_update_file",
                                           path="a.py", content="x", message="m"), "deny"),
        ("delete_file", decision("mcp__claude_ai_GitHub__delete_file", path="a.py", message="m"), "deny"),
        ("MASTHEAD_DONE_GATE=off", decision("mcp__claude_ai_GitHub__push_files", {"MASTHEAD_DONE_GATE": "off"},
                                            message="m", files=FILES), "allow"),
    ]
    failures = [label for label, got, want in cases if got != want]
    for label in failures:
        print("FAIL  " + label)
    print("{} of {} cases pass".format(len(cases) - len(failures), len(cases)))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
