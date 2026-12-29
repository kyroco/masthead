#!/usr/bin/env python3
"""Prove read-first-gate.py holds a worker's commit until it read its brief, issue, comments and test document whole
and said so on the issue, and lets every other commit through.

    python3 hooks/tests/read-first-gate-test.py
"""
import json
import os
import subprocess
import sys
import tempfile

import own_tmp  # noqa: F401

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "read-first-gate.py")
failures = []
tmp = tempfile.mkdtemp()
repo = os.path.join(tmp, "repo")
os.makedirs(os.path.join(repo, ".claude"))
subprocess.run(["git", "init", "-q", repo], check=True)
DOC = "# Tests\n\n" + "".join("Rule %d holds.\n" % n for n in range(30))
with open(os.path.join(repo, "tests.md"), "w") as f:
    f.write(DOC)


def settings(env):
    with open(os.path.join(repo, ".claude", "settings.json"), "w") as f:
        json.dump({"env": env}, f)


def gate(calls, command="git commit -qm x", start=("Skill", {"skill": "masthead:work-on", "args": "DEF-12"}, "ok"), cwd=repo):
    """The gate's reason for refusing the commit, or None when it lets it through."""
    lines = []
    for n, (name, given, answer) in enumerate(([start] if start else []) + calls):
        if name == "typed":
            lines.append({"type": "user", "message": {"content": given}})
            continue
        lines.append({"message": {"content": [{"type": "tool_use", "id": str(n), "name": name, "input": given}]}})
        lines.append({"message": {"content": [{"type": "tool_result", "tool_use_id": str(n), "content": answer}]}})
    path = os.path.join(tmp, "run.jsonl")
    with open(path, "w") as f:
        f.write("\n".join(json.dumps(line) for line in lines))
    data = {"tool_name": "Bash", "tool_input": {"command": command}, "transcript_path": path, "cwd": cwd}
    ran = subprocess.run([sys.executable, HOOK], input=json.dumps(data), capture_output=True, text=True,
                         env={**os.environ, "CLAUDE_PROJECT_DIR": repo})
    if ran.returncode:
        return "crashed: " + ran.stderr
    return json.loads(ran.stdout)["hookSpecificOutput"].get("permissionDecisionReason") if ran.stdout else None


def check(name, reason, *wanted):
    ok = reason is None if not wanted else reason is not None and all(w in reason for w in wanted)
    if not ok:
        failures.append("{}: got {!r}".format(name, reason))


def linear(select, answer='{"entities": [{"identifier": "DEF-12"}]}'):
    return ("mcp__Linear__RetrieveEntities", {"entities": [{"type": "Issue", "id": "DEF-12"}],
                                              "selectByType": {"Issue": select}}, answer)


ALL = {"description": True, "comments": True, "project": {"select": {"content": True}}}
SHOWN = ("mcp__Linear__PostComment", {"body": "## Read before building\n\nThe brief says ..."}, "ok")
READ_DOC = ("Bash", {"command": "cat tests.md"}, DOC)

settings({})
check("everything read and shown", gate([linear(ALL), SHOWN]))
check("nothing read", gate([]), "project's description", "DEF-12's description", "every comment", "Read before building")
check("only 15 lines of the description", gate([linear({**ALL, "project": {"select": {"content": {"limit": 15}}}}), SHOWN]),
      "project's description")
check("the project read on its own", gate([linear({**ALL, "project": True}), (
    "mcp__Linear__RetrieveEntities", {"entities": [{"type": "Project", "id": "p"}],
                                      "selectByType": {"Project": {"content": True}}}, "{}"), SHOWN]))
check("an issue in no project", gate([linear({**ALL, "project": True}, '{"identifier": "DEF-12", "project": null}'), SHOWN]))
check("another issue read", gate([("mcp__Linear__RetrieveEntities", {
    "entities": [{"type": "Issue", "id": "DEF-13"}], "selectByType": {"Issue": ALL}}, '{"identifier": "DEF-13"}'), SHOWN]),
    "DEF-12's description")
check("read but not shown", gate([linear(ALL)]), "Read before building")
check("shown before it was read", gate([SHOWN, linear(ALL)]), "Read before building")
check("Linear's older connector", gate([
    ("mcp__linear__get_issue", {"id": "DEF-12"}, '{"project": "P"}'), ("mcp__linear__get_project", {"query": "P"}, "{}"),
    ("mcp__linear__list_comments", {"issueId": "DEF-12"}, "[]"), ("mcp__linear__save_comment", SHOWN[1], "ok")]))
check("typed by a person", gate([], start=("typed", "<command-name>/masthead:work-on</command-name>\n"
                                           "<command-args>DEF-12 dispatched</command-args>", "")), "DEF-12's description")
check("a commit after a cd, in a longer command", gate([], "cd {}\ngit config user.name x; git commit -qam x".format(repo), cwd=tmp),
      "DEF-12's description")
check("no commit in the command", gate([], "git status"))
check("a GitHub issue", gate([], start=("Skill", {"skill": "masthead:work-on", "args": "#1418"}, "ok")))
check("no work-on in the session", gate([], start=None))

settings({"TEST_DOC": "tests.md"})
check("the test document cut short", gate([("Bash", {}, DOC[:120]), linear(ALL), SHOWN]), "tests.md")
check("the test document in two parts", gate([("Bash", {}, DOC[:DOC.index("Rule 9")]), ("Read", {}, DOC[DOC.index("Rule 9"):]),
                                              linear(ALL), SHOWN]))
check("the test document whole", gate([READ_DOC, linear(ALL), SHOWN]))

if failures:
    print("\n".join(failures))
    sys.exit(1)
print("read-first gate: all checks pass")
