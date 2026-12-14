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
    transcript = os.path.join(tmp, "projects", "s.jsonl")
    runs = os.path.join(tmp, "projects", "s", "subagents")
    os.makedirs(runs)
    pathlib.Path(transcript).write_text("")

    def send(mode, payload):
        """Send one payload to the gate; return deny or allow from its stdout."""
        out = subprocess.run(["bash", str(HOOKS / "run.sh"), "lead-gate.py", mode], input=json.dumps(payload),
                             capture_output=True, text=True, env=env, timeout=60)
        return "deny" if '"permissionDecision": "deny"' in out.stdout else "allow"

    calls = []

    def call(session, tool, tool_input, agent=None, agent_id=None):
        calls.append(1)
        payload = {"session_id": session, "cwd": repo, "transcript_path": transcript, "tool_name": tool,
                   "tool_input": tool_input, "tool_use_id": f"toolu_{len(calls)}"}
        if agent_id:
            payload.update(agent_id=agent_id, agent_type=agent)
        return payload

    def start_lead(session):
        """A session whose prompt opens with /work-on."""
        send("lead", {"session_id": session, "cwd": repo, "prompt": "/work-on MAST-1 dispatched"})

    def builder_started(session, agent_id, brief):
        """The lead starts a builder: Claude Code keeps the builder's run (its brief, its type, no parent, since
        the session itself started it)."""
        line = {"type": "user", "agentId": agent_id, "cwd": repo, "message": {"role": "user", "content": brief}}
        pathlib.Path(runs, f"agent-{agent_id}.jsonl").write_text(json.dumps(line) + "\n")
        pathlib.Path(runs, f"agent-{agent_id}.meta.json").write_text(json.dumps({"agentType": "masthead:builder"}))

    def attempt(payload, goes_through=True):
        """PreToolUse, then, when the call is allowed and the write goes through, PostToolUse."""
        answer = send("write", payload)
        if answer == "allow" and goes_through:
            land(payload)
            send("done", payload)
        return answer

    def land(payload):
        """The write itself, as the tool makes it on disk between PreToolUse and PostToolUse."""
        tool_input = payload["tool_input"]
        path = tool_input.get("file_path")
        if not path:
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if payload["tool_name"] == "Write":
            pathlib.Path(path).write_text(tool_input["content"])
        elif payload["tool_name"] == "Edit":
            old = pathlib.Path(path).read_text() if os.path.exists(path) else ""
            count = -1 if tool_input.get("replace_all") else 1
            new = old.replace(tool_input["old_string"], tool_input["new_string"], count) \
                if tool_input["old_string"] in old else old + tool_input["new_string"]
            pathlib.Path(path).write_text(new)

    def write_file(session, name, text, agent=None, agent_id=None):
        return attempt(call(session, "Write", {"file_path": os.path.join(repo, name), "content": text},
                            agent, agent_id))

    def edit_file(session, name, old, new, goes_through=True):
        return attempt(call(session, "Edit", {"file_path": os.path.join(repo, name), "old_string": old,
                                              "new_string": new}), goes_through)

    def builder_writes(session, agent_id, name, text):
        """The builder's own write, through the gate as Claude Code sends it, and onto the disk."""
        return write_file(session, name, text, agent="masthead:builder", agent_id=agent_id)

    def on_disk(name, text):
        """A file the repository already holds."""
        path = os.path.join(repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        pathlib.Path(path).write_text(text)

    # Scenario 2: the lead writes no new code or test itself; once a builder was sent for a file, the lead may
    # fix that file; a document passes; a builder's own write passes this gate.
    start_lead("s2")
    check("MAST-94 S2: the lead's new 30-line lib/a.py is refused", write_file("s2", "lib/a.py", lines(30)), "deny")
    check("MAST-94 S2: the lead's new 30-line test/a_test.py is refused",
          write_file("s2", "test/a_test.py", lines(30)), "deny")
    builder_started("s2", "b1", "Write the code and its test for MAST-1.\nFiles: lib/a.py, test/a_test.py\n"
                                "Done: python3 test/a_test.py passes\nRules: test/a_test.py follows the test rules\n"
                                "Leave alone: every other file")
    check("MAST-94 S2: a builder is at work on lib/a.py, and the lead's 3-line write to it first is allowed",
          write_file("s2", "lib/a.py", lines(3)), "allow")
    check("MAST-94 S2: the lead's 30-line write to lib/a.py before the builder wrote it is refused",
          write_file("s2", "lib/a.py", lines(30)), "deny")
    builder_writes("s2", "b1", "lib/a.py", "".join(f"built {i}\n" for i in range(20)))
    check("MAST-94 S2: after the builder wrote lib/a.py, the lead's 30-line write to it is allowed",
          write_file("s2", "lib/a.py", lines(30)), "allow")
    check("MAST-94 S2: after the builder wrote lib/a.py, the lead's edit to it is allowed",
          edit_file("s2", "lib/a.py", "line 0\n", "line 0 fixed\n"), "allow")
    check("MAST-94 S2: test/a_test.py, named for the builder but not written by it, is refused the lead's 30 lines",
          write_file("s2", "test/a_test.py", lines(30)), "deny")
    check("MAST-94 S2: a 30-line write to lib/other.py, no builder sent for it, is refused",
          write_file("s2", "lib/other.py", lines(30)), "deny")
    check("MAST-94 S2: the lead's write to README.md is allowed", write_file("s2", "README.md", lines(30)), "allow")
    check("MAST-94 S2: the lead's 30-line write of test cases in tests/cases.txt is refused",
          write_file("s2", "tests/cases.txt", lines(30)), "deny")
    check("MAST-94 S2: a builder's own write to lib/zz.py passes this gate",
          builder_writes("s2", "b1", "lib/zz.py", lines(30)), "allow")

    # Scenario 7: with no builder, the lead's own changes stay in one file and at most 10 lines added plus removed.
    start_lead("s7a")
    check("MAST-94 S7: a first edit to lib/b.py adding 3 lines is allowed",
          edit_file("s7a", "lib/b.py", "top\n", "top\nb1\nb2\nb3\n"), "allow")
    check("MAST-94 S7: a second edit to lib/b.py adding 3 more lines is allowed",
          edit_file("s7a", "lib/b.py", "end\n", "end\nc1\nc2\nc3\n"), "allow")
    check("MAST-94 S7: a third edit to lib/b.py taking the total past 10 lines is refused",
          edit_file("s7a", "lib/b.py", "close\n", "close\nd1\nd2\nd3\nd4\nd5\n"), "deny")

    start_lead("s7r")
    check("MAST-94 S7: a 6-line edit to lib/r.py that another check then refuses is allowed by this gate",
          edit_file("s7r", "lib/r.py", "top\n", "top\n" + lines(6), goes_through=False), "allow")
    check("MAST-94 S7: the same 6-line edit sent again is allowed",
          edit_file("s7r", "lib/r.py", "top\n", "top\n" + lines(6)), "allow")

    start_lead("s7n")
    check("MAST-94 S7: a two-line change to one notebook cell is allowed",
          attempt(call("s7n", "NotebookEdit", {"notebook_path": os.path.join(repo, "nb", "a.ipynb"),
                                               "cell_id": "c1", "new_source": "x = 1\ny = 2",
                                               "edit_mode": "replace"})), "allow")

    start_lead("s7all")
    on_disk("lib/all.py", "x = 1\n" * 8)
    check("MAST-94 S7: one edit that replaces a line in 8 places of lib/all.py is refused",
          attempt(call("s7all", "Edit", {"file_path": os.path.join(repo, "lib", "all.py"), "old_string": "x = 1",
                                         "new_string": "x = 2", "replace_all": True})), "deny")

    start_lead("s7multi")
    on_disk("lib/multi.py", "x = 1\n" * 8)
    check("MAST-94 S7: a MultiEdit whose one edit replaces a line in 8 places of lib/multi.py is refused",
          attempt(call("s7multi", "MultiEdit", {"file_path": os.path.join(repo, "lib", "multi.py"),
                                                "edits": [{"old_string": "x = 1", "new_string": "x = 2",
                                                           "replace_all": True}]})), "deny")

    start_lead("s7b")
    check("MAST-94 S7: one small edit to lib/c.py is allowed",
          edit_file("s7b", "lib/c.py", "top\n", "top\nc1\n"), "allow")
    check("MAST-94 S7: a one-line write to a second file, lib/d.py, is refused",
          write_file("s7b", "lib/d.py", lines(1)), "deny")

    # Scenario 8: only a session that became a lead is judged; a Skill call makes the session, or the agent
    # that made it, a lead, and the main session of the same session is not one.
    check("MAST-94 S8: a session never started with /work-on may write a 30-line lib/eight.py",
          write_file("s8plain", "lib/eight_s8plain.py", lines(30)), "allow")
    for i, prompt in enumerate(("/work-on my-milestone", "/work-on foreman", "/work-on", "/work-on #12 #13",
                                "/work-on KOR-12 KOR-13")):
        send("lead", {"session_id": f"s8run{i}", "cwd": repo, "prompt": prompt})
        check(f"MAST-94 S8: a session whose /work-on named no single issue ({prompt!r}) may write a 30-line lib/eight.py",
              write_file(f"s8run{i}", f"lib/eight_run{i}.py", lines(30)), "allow")
    for i, prompt in enumerate(("/work-on 1418 dispatched", "/work-on KOR-12 output must stay UTF-8",
                                "/work-on #12 keep it under 2 files", "/work-on #1418, dispatched")):
        send("lead", {"session_id": f"s8one{i}", "cwd": repo, "prompt": prompt})
        check(f"MAST-94 S8: a /work-on naming one issue ({prompt!r}) makes a lead, refused a 30-line file",
              write_file(f"s8one{i}", f"lib/eight_one{i}.py", lines(30)), "deny")
    send("lead", call("s8skillrun", "Skill", {"skill": "masthead:work-on", "args": "my-milestone"}))
    check("MAST-94 S8: a Skill call for work-on that names no issue leaves the session free to write",
          write_file("s8skillrun", "lib/eight_s8skillrun.py", lines(30)), "allow")

    send("lead", call("s8skill", "Skill", {"skill": "masthead:work-on", "args": "MAST-1"}))
    check("MAST-94 S8: a session made lead by a Skill call is refused a 30-line lib/eight.py",
          write_file("s8skill", "lib/eight_s8skill.py", lines(30)), "deny")

    send("lead", call("s8agent", "Skill", {"skill": "masthead:work-on", "args": "MAST-1"},
                      agent="general-purpose", agent_id="w1"))
    check("MAST-94 S8: the agent that made the Skill call is refused a 30-line lib/eight.py",
          write_file("s8agent", "lib/eight_s8agent.py", lines(30), agent="general-purpose", agent_id="w1"), "deny")
    check("MAST-94 S8: the main session of that same session is allowed the 30-line lib/eight.py",
          write_file("s8agent", "lib/eight_s8agent.py", lines(30)), "allow")

if failed:
    print("\n".join(failed))
    sys.exit(1)
print(f"ok: {passed} checks: a lead sends code and tests to builders, writes only a small change, and only leads are judged")
