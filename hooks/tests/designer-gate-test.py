#!/usr/bin/env python3
"""The database designer runs no database program in a review, and runs one in a design or an evaluation.

Drives designer-gate.py the way Claude Code does: the Agent call goes through agent-brief-gates.sh, the
designer's Bash call through run.sh. Run from anywhere: python3 hooks/tests/designer-gate-test.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HOOKS = pathlib.Path(__file__).resolve().parents[1]
passed, failed = 0, []


def run(script, payload, *args, env):
    cmd = ["bash", str(HOOKS / script), *args] if script.endswith(".sh") else ["python3", str(HOOKS / script), *args]
    out = subprocess.run(cmd, input=json.dumps(payload), capture_output=True, text=True, env=env, timeout=60)
    return "deny" if '"permissionDecision": "deny"' in out.stdout else "allow"


def check(name, got, want):
    global passed
    if got == want:
        passed += 1
    else:
        failed.append(f"{name}: got {got}, want {want}")


with tempfile.TemporaryDirectory() as tmp:
    env = dict(os.environ, CLAUDE_PLUGIN_DATA=os.path.join(tmp, "data"), CLAUDE_PLUGIN_OPTION_HAIKU_DEFAULT="off")
    env.pop("CLAUDE_PROJECT_DIR", None)
    repo = os.path.join(tmp, "repo")
    subprocess.run(["git", "init", "-q", repo], check=True)

    def dispatch(session, cwd, brief):
        return run("agent-brief-gates.sh", {
            "session_id": session, "cwd": cwd, "tool_name": "Agent",
            "tool_input": {"subagent_type": "masthead:database-designer", "description": "db", "prompt": brief}}, env=env)

    def shell(session, command, agent="masthead:database-designer"):
        return run("run.sh", {
            "session_id": session, "cwd": repo, "tool_name": "Bash", "agent_type": agent,
            "tool_input": {"command": command}}, "designer-gate.py", "shell", env=env)

    explain = "psql -d copy -c 'BEGIN; EXPLAIN (ANALYZE, BUFFERS) SELECT 1 WHERE 2 > 1; ROLLBACK;'"

    # Scenario 7: in a review the designer's database program is refused; its reads go to shell-read-only.py.
    check("brief with no job", dispatch("s-none", repo, "Please look at the sharing queries"), "deny")
    check("model-choice then job", dispatch("s-mc", repo, "Model-choice: opus, design work\nDesign: sharing"), "allow")
    check("review dispatch", dispatch("s-review", repo, "Review: ACM-84\nThe diff ..."), "allow")
    check("review shell", shell("s-review", explain), "deny")

    # A design runs a database program, with nothing chained to it.
    check("design dispatch", dispatch("s-design", repo, "Design: the sharing tables\n..."), "allow")
    check("design psql", shell("s-design", explain), "allow")
    check("design chained", shell("s-design", explain + " && rm -rf /tmp/x"), "deny")
    check("review read", shell("s-review", "grep -n Repo lib/a.ex"), "allow")
    check("review psql in docker", shell("s-review", "docker exec -i -u postgres db1 psql -d copy -c 'SELECT 1'"), "deny")

    # An evaluation of an existing query runs it.
    check("evaluate dispatch", dispatch("s-eval", repo, "Evaluate: lib/search\n..."), "allow")
    check("evaluate shell", shell("s-eval", explain), "allow")

print(f"{passed} passed, {len(failed)} failed")
for f in failed:
    print("  " + f)
sys.exit(1 if failed else 0)
