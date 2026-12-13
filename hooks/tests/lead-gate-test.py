#!/usr/bin/env python3
"""MAST-94 scenarios 2, 7 and 8: an issue lead hands the code and its tests to builders, and writes only a small change itself.

Drives lead-gate.py the way Claude Code does: the prompt, the Skill call, the builder's Agent call and each write
go through run.sh, with the payload Claude Code sends. Run from anywhere: python3 hooks/tests/lead-gate-test.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HOOKS = pathlib.Path(__file__).resolve().parents[1]
passed, failed = 0, []


def check(name, got, want):
    global passed
    if got == want:
        passed += 1
    else:
        failed.append(f"{name}: got {got}, want {want}")


def lines(count):
    """Text of `count` new lines."""
    return "".join(f"line {i}\n" for i in range(count))


with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    env = dict(os.environ, CLAUDE_PLUGIN_DATA=os.path.join(tmp, "data"))
    env.pop("CLAUDE_PROJECT_DIR", None)
    env.pop("MASTHEAD_LEAD_GATE", None)
    repo = os.path.join(tmp, "repo")
    subprocess.run(["git", "init", "-q", repo], check=True)

    def send(mode, payload):
        """Send one payload to the gate; return deny or allow from its stdout."""
        out = subprocess.run(["bash", str(HOOKS / "run.sh"), "lead-gate.py", mode], input=json.dumps(payload),
                             capture_output=True, text=True, env=env, timeout=60)
        return "deny" if '"permissionDecision": "deny"' in out.stdout else "allow"

    def call(session, tool, tool_input, agent=None, agent_id=None):
        payload = {"session_id": session, "cwd": repo, "tool_name": tool, "tool_input": tool_input}
        if agent_id:
            payload.update(agent_id=agent_id, agent_type=agent)
        return payload

    def start_lead(session):
        """A session whose prompt opens with /work-on."""
        send("lead", {"session_id": session, "cwd": repo, "prompt": "/work-on MAST-1 dispatched"})

    def builder_sent(session, brief):
        """The PostToolUse call after the lead sends a builder with this brief."""
        send("sent", call(session, "Agent", {"subagent_type": "masthead:builder", "description": "build",
                                             "prompt": brief}))

    def write_file(session, name, text, agent=None, agent_id=None):
        return send("write", call(session, "Write", {"file_path": os.path.join(repo, name), "content": text},
                                  agent, agent_id))

    def edit_file(session, name, old, new):
        return send("write", call(session, "Edit", {"file_path": os.path.join(repo, name), "old_string": old,
                                                    "new_string": new}))

    # Scenario 2: the lead writes no new code or test itself; once a builder was sent for a file, the lead may
    # fix that file; a document passes; a builder's own write passes this gate.
    start_lead("s2")
    check("MAST-94 S2: the lead's new 30-line lib/a.py is refused", write_file("s2", "lib/a.py", lines(30)), "deny")
    check("MAST-94 S2: the lead's new 30-line test/a_test.py is refused",
          write_file("s2", "test/a_test.py", lines(30)), "deny")
    builder_sent("s2", "Write the code and its test for MAST-1.\nFiles: lib/a.py, test/a_test.py\n"
                       "Done: the test passes.")
    check("MAST-94 S2: after a builder is sent for lib/a.py, the lead's 30-line write to it is allowed",
          write_file("s2", "lib/a.py", lines(30)), "allow")
    check("MAST-94 S2: after a builder is sent for lib/a.py, the lead's edit to it is allowed",
          edit_file("s2", "lib/a.py", "line 0\n", "line 0 fixed\n"), "allow")
    check("MAST-94 S2: a 30-line write to lib/other.py, no builder sent for it, is refused",
          write_file("s2", "lib/other.py", lines(30)), "deny")
    check("MAST-94 S2: the lead's write to README.md is allowed", write_file("s2", "README.md", lines(30)), "allow")
    check("MAST-94 S2: a builder's own write to lib/zz.py passes this gate",
          write_file("s2", "lib/zz.py", lines(30), agent="masthead:builder", agent_id="b1"), "allow")

    # Scenario 7: with no builder, the lead's own changes stay in one file and at most 10 lines added plus removed.
    start_lead("s7a")
    check("MAST-94 S7: a first edit to lib/b.py adding 3 lines is allowed",
          edit_file("s7a", "lib/b.py", "top\n", "top\nb1\nb2\nb3\n"), "allow")
    check("MAST-94 S7: a second edit to lib/b.py adding 3 more lines is allowed",
          edit_file("s7a", "lib/b.py", "end\n", "end\nc1\nc2\nc3\n"), "allow")
    check("MAST-94 S7: a third edit to lib/b.py taking the total past 10 lines is refused",
          edit_file("s7a", "lib/b.py", "close\n", "close\nd1\nd2\nd3\nd4\nd5\n"), "deny")

    start_lead("s7b")
    check("MAST-94 S7: one small edit to lib/c.py is allowed",
          edit_file("s7b", "lib/c.py", "top\n", "top\nc1\n"), "allow")
    check("MAST-94 S7: a one-line write to a second file, lib/d.py, is refused",
          write_file("s7b", "lib/d.py", lines(1)), "deny")

    # Scenario 8: only a session that became a lead is judged; a Skill call makes the session, or the agent
    # that made it, a lead, and the main session of the same session is not one.
    check("MAST-94 S8: a session never started with /work-on may write a 30-line lib/a.py",
          write_file("s8plain", "lib/a.py", lines(30)), "allow")

    send("lead", call("s8skill", "Skill", {"skill": "masthead:work-on", "args": "MAST-1"}))
    check("MAST-94 S8: a session made lead by a Skill call is refused a 30-line lib/a.py",
          write_file("s8skill", "lib/a.py", lines(30)), "deny")

    send("lead", call("s8agent", "Skill", {"skill": "masthead:work-on", "args": "MAST-1"},
                      agent="general-purpose", agent_id="w1"))
    check("MAST-94 S8: the agent that made the Skill call is refused a 30-line lib/a.py",
          write_file("s8agent", "lib/a.py", lines(30), agent="general-purpose", agent_id="w1"), "deny")
    check("MAST-94 S8: the main session of that same session is allowed the 30-line lib/a.py",
          write_file("s8agent", "lib/a.py", lines(30)), "allow")

if failed:
    print("\n".join(failed))
    sys.exit(1)
print(f"ok: {passed} checks: a lead sends code and tests to builders, writes only a small change, and only leads are judged")
