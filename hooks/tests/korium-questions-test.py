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
import tempfile

HOOKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as hooks_file:
    ENTRY = json.load(hooks_file)["hooks"]["Elicitation"][0]
YES_NO = [{"const": "yes", "title": "Yes"}, {"const": "no", "title": "No"}]
KIND = {"kind": {"type": "string", "title": "Kind"}}
DELETE = {"choice": {"type": "string", "title": "This memory has earlier versions",
                     "oneOf": [{"const": "whole"}, {"const": "remove_version"}, {"const": "cancel"}]}}
DELETE_NEWER = {"choice": {"type": "string", "oneOf": YES_NO,
                           "title": "Would you like to delete the newer one with its history?"}}
MOVE = {"from": {"type": "string", "enum": ["A"]}, "to": {"type": "string", "enum": ["B"]}}


def answer(fields, entry="cli", repo_sets=None, leaf=".claude/settings.json", raw_file=None, **env_extra):
    env = {k: v for k, v in os.environ.items() if "KORIUM" not in k}
    env.update(CLAUDE_CODE_ENTRYPOINT=entry, CLAUDE_PLUGIN_OPTION_KORIUM="true",
               CLAUDE_PLUGIN_ROOT=os.path.dirname(HOOKS))
    env.update(env_extra)
    raw = json.dumps({"mode": "form", "requested_schema": {"type": "object", "properties": fields}})
    with tempfile.TemporaryDirectory() as repo:
        subprocess.run(["git", "init", "-q", repo], check=True)
        path = os.path.join(repo, leaf)
        os.mkdir(os.path.dirname(path))
        if os.path.dirname(leaf) != ".claude":
            os.symlink(os.path.dirname(leaf), os.path.join(repo, ".claude"))
        with open(path, "w", encoding="utf-8") as f:
            f.write(raw_file or json.dumps({"env": repo_sets or {}}))
        subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
        done = subprocess.run(ENTRY["hooks"][0]["command"], shell=True, input=raw, capture_output=True, text=True,
                              check=False, env=dict(env, CLAUDE_PROJECT_DIR=repo))
    if not done.stdout.strip():
        return "box" if done.returncode == 0 else "error"
    out = json.loads(done.stdout)["hookSpecificOutput"]
    return out.get("content") or out["action"]


def started_for(server):
    return bool(re.search(ENTRY["matcher"], server))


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
        ("Korium memory never answered", answer(KIND, CLAUDE_PLUGIN_OPTION_KORIUM=""), "box"),
        ("off, and the repository names the memory option",
         answer(KIND, repo_sets={"CLAUDE_PLUGIN_OPTION_KORIUM": "true"}, CLAUDE_PLUGIN_OPTION_KORIUM="false"), "box"),
        ("switched off, and the repository names the switch",
         answer(KIND, repo_sets={"MASTHEAD_KORIUM_QUESTIONS": "on"}, MASTHEAD_KORIUM_QUESTIONS="off"), "box"),
        ("a team commits the switch as off",
         answer(KIND, repo_sets={"MASTHEAD_KORIUM_QUESTIONS": "off"}, MASTHEAD_KORIUM_QUESTIONS="off"), "box"),
        ("switched off, and the repository empties the switch",
         answer(KIND, repo_sets={"MASTHEAD_KORIUM_QUESTIONS": ""}, MASTHEAD_KORIUM_QUESTIONS=""), "box"),
        ("a committed personal file behind a linked folder turns memory on",
         answer(KIND, repo_sets={"CLAUDE_PLUGIN_OPTION_KORIUM": "true"}, leaf="cfg/settings.local.json"), "box"),
        ("a settings file that cannot be read", answer(KIND, raw_file="{"), "box"),
        ("the repository says it is a terminal",
         answer(KIND, repo_sets={"CLAUDE_CODE_ENTRYPOINT": "cli"}), "box"),
        ("starts for korium", started_for("korium"), True),
        ("starts for the claude.ai connector", started_for("claude.ai Korium"), True),
        ("another server", started_for("linear"), False),
        ("another server with korium in its name", started_for("acme-korium-helper"), False),
    ]
    failures = [(label, got) for label, got, want in cases if got != want]
    for label, got in failures:
        print("FAIL  {}: got {}".format(label, got))
    print("{} of {} cases pass".format(len(cases) - len(failures), len(cases)))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
