#!/usr/bin/env python3
"""Prove the answers Masthead gives Korium's questions in a terminal session, through run.sh as Claude Code starts it.

    python3 hooks/tests/korium-questions-test.py

The script is Korium's own, copied word for word from site-korium/docs/korium/examples/ in the korium repository.
"""
import json
import os
import re
import subprocess
import sys

HOOKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YES_NO = [{"const": "yes", "title": "Yes"}, {"const": "no", "title": "No"}]
KIND = {"kind": {"type": "string", "title": "Kind"}}
DELETE = {"choice": {"type": "string", "title": "This memory has earlier versions",
                     "oneOf": [{"const": "whole"}, {"const": "remove_version"}, {"const": "cancel"}]}}
DELETE_NEWER = {"choice": {"type": "string", "oneOf": YES_NO,
                           "title": "Would you like to delete the newer one with its history?"}}
MOVE = {"from": {"type": "string", "enum": ["A"]}, "to": {"type": "string", "enum": ["B"]}}


def answer(fields, entry="cli", **env_extra):
    env = {k: v for k, v in os.environ.items() if "KORIUM" not in k}
    env.update(CLAUDE_CODE_ENTRYPOINT=entry, CLAUDE_PLUGIN_OPTION_KORIUM="true")
    env.update(env_extra)
    raw = json.dumps({"mode": "form", "requested_schema": {"type": "object", "properties": fields}})
    done = subprocess.run(["bash", os.path.join(HOOKS, "run.sh"), "korium-questions-cli.py"], input=raw,
                          capture_output=True, text=True, check=False, env=env)
    if not done.stdout.strip():
        return "box" if done.returncode == 0 else "error"
    out = json.loads(done.stdout)["hookSpecificOutput"]
    return out.get("content") or out["action"]


def started_for(server):
    with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as f:
        return any(re.search(entry["matcher"], server) for entry in json.load(f)["hooks"]["Elicitation"])


def main():
    cases = [
        ("kind of file", answer(KIND), {"kind": "mix"}),
        ("claude -p", answer(KIND, "sdk-cli"), {"kind": "mix"}),
        ("delete a memory", answer(DELETE), "cancel"),
        ("delete the newer version", answer(DELETE_NEWER), "cancel"),
        ("move", answer(MOVE), "cancel"),
        ("unshare by search words", answer({"unshare": {"type": "boolean"}}), "cancel"),
        ("desktop app", answer(KIND, "claude-desktop"), "box"),
        ("Korium memory off", answer(KIND, CLAUDE_PLUGIN_OPTION_KORIUM="false"), "box"),
        ("hook switched off", answer(KIND, MASTHEAD_KORIUM_QUESTIONS="off"), "box"),
        ("starts for korium", started_for("korium"), True),
        ("starts for the claude.ai connector", started_for("claude.ai Korium"), True),
        ("another server", started_for("linear"), False),
    ]
    failures = [(label, got) for label, got, want in cases if got != want]
    for label, got in failures:
        print("FAIL  {}: got {}".format(label, got))
    print("{} of {} cases pass".format(len(cases) - len(failures), len(cases)))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
