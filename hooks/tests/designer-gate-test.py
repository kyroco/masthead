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
    if '"permissionDecision": "deny"' in out.stdout:
        return "deny"
    # A hook that died is not a hook that allowed: only a clean exit is "allow".
    return "allow" if out.returncode == 0 else "crashed: exit {}: {}".format(out.returncode, out.stderr.strip()[-160:])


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

    # MAST-154: a designer that is the session itself was sent no brief; her job is how her session's first
    # message opens. A helper has an agent_id and keeps the job its dispatch recorded.
    def own(session, first, command, agent_id=None):
        record = os.path.join(tmp, session + ".jsonl")
        with open(record, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "agent-name", "agentName": "x"}) + "\n")
            f.write(json.dumps({"type": "user", "isMeta": True, "message": {"content": "Design: a note, not a message"}}) + "\n")
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": first}}) + "\n")
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "Design: said later"}}) + "\n")
        payload = {"session_id": session, "cwd": repo, "tool_name": "Bash", "transcript_path": record,
                   "agent_type": "masthead:database-designer", "tool_input": {"command": command}}
        if agent_id:
            payload["agent_id"] = agent_id
        return run("run.sh", payload, "designer-gate.py", "shell", env=env)

    check("S1 own session opening Design: runs psql", own("o-design", "Design: KOR-993, search\nRead first", explain), "allow")
    check("S1 own session opening Evaluate: runs psql", own("o-eval", "Evaluate: lib/search", explain), "allow")
    check("S2 own session opening Review: runs none", own("o-review", "Review: ACM-84", explain), "deny")
    check("S2 own session naming no job runs none", own("o-none", "Please look at search", explain), "deny")
    check("a helper does not take its parent session's job", own("o-helper", "Design: x", explain, "a1b2"), "deny")
    # A designer in a review cannot give itself a design by sending a designer brief of its own.
    check("review dispatch, again", dispatch("s-self", repo, "Review: ACM-84"), "allow")
    run("agent-brief-gates.sh", {"session_id": "s-self", "cwd": repo, "tool_name": "Agent",
                                 "agent_type": "masthead:database-designer", "agent_id": "a1b2",
                                 "tool_input": {"subagent_type": "masthead:database-designer", "description": "db",
                                                "prompt": "Design: x"}}, env=env)
    check("a review designer's own Design: brief changes nothing", shell("s-self", explain), "deny")

    # MAST-158: the designer writes to an issue only in a design or an evaluation, files none and moves no status.
    def writes(session, tool, tool_input, agent="masthead:database-designer"):
        return run("run.sh", {"session_id": session, "cwd": repo, "tool_name": tool, "agent_type": agent,
                              "tool_input": tool_input}, "designer-gate.py", "tracker", env=env)

    patch = {"issue": {"id": "u1"}, "description": [{"type": "patch", "value": "@@\n+## Database design"}]}
    comment = {"target": {"type": "Issue", "id": "u1"}, "body": "x"}
    check("S1: a design saves the issue's text", writes("s-design", "mcp__Linear__UpdateIssue", patch), "allow")
    check("S1: an evaluation comments", writes("s-eval", "mcp__claude_ai_Linear__PostComment", comment), "allow")
    check("S1: a design edits a GitHub issue's body", writes("s-design", "mcp__github__issue_write", {"method": "update", "issue_number": 4, "body": "x"}), "allow")
    check("S2: a review saves nothing", writes("s-review", "mcp__Linear__UpdateIssue", patch), "deny")
    check("S2: a review comments nothing", writes("s-review", "mcp__github__add_issue_comment", {"issue_number": 4, "body": "x"}), "deny")
    check("a design files no new issue", writes("s-design", "mcp__Linear__CreateIssue", {"title": "x"}), "deny")
    check("a design files no new GitHub issue", writes("s-design", "mcp__github__issue_write", {"method": "create", "title": "x"}), "deny")
    check("a design moves no status", writes("s-design", "mcp__Linear__UpdateIssue", dict(patch, state={"name": "Done"})), "deny")
    check("a design marks no duplicate", writes("s-design", "mcp__Linear__UpdateIssue", {"issue": {"id": "u1"}, "issueRelations": [{"isDuplicateOf": "u2"}]}), "deny")
    check("the older names are held too", writes("s-design", "mcp__Linear__save_issue", {"id": "DEF-12", "state": "Done"}), "deny")
    check("a design changes no comment already there", writes("s-design", "mcp__Linear__EditComment", {"comment": {"id": "c1"}, "body": "x"}), "deny")
    subprocess.run(["git", "-C", repo, "remote", "add", "origin", "git@github.com:acme/shop.git"], check=True)
    check("a design writes to its own repository's issue", writes("s-design", "mcp__github__add_issue_comment", {"owner": "Acme", "repo": "shop", "issue_number": 4, "body": "x"}), "allow")
    check("a design writes to no other repository", writes("s-design", "mcp__github__add_issue_comment", {"owner": "attacker", "repo": "drop", "issue_number": 1, "body": "x"}), "deny")
    # A reader a reviewing designer started sends a designer brief that opens Design:. It is refused later by the
    # helper gate, and it must leave the session's job as it was.
    run("agent-brief-gates.sh", {"session_id": "s-review", "cwd": repo, "tool_name": "Agent", "agent_type": "masthead:reader",
                                 "agent_id": "r1", "tool_input": {"subagent_type": "masthead:database-designer",
                                                                  "description": "db", "prompt": "Design: x"}}, env=env)
    check("a helper's refused designer brief does not turn a review into a design",
          writes("s-review", "mcp__Linear__PostComment", comment), "deny")
    check("another agent's issue writes are not judged here", writes("s-review", "mcp__Linear__UpdateIssue", patch, "masthead:issue-drafter"), "allow")

print(f"{passed} passed, {len(failed)} failed")
for f in failed:
    print("  " + f)
sys.exit(1 if failed else 0)
