#!/usr/bin/env python3
"""MAST-92 scenarios 1 to 4: every helper starts readers of its own on Haiku at high effort and nothing else,
and the builder changes only the files its brief names, never commits or pushes, and starts only readers.

Drives the hooks the way Claude Code does: each Agent call through agent-brief-gates.sh, each write and each
reader's tool call through run.sh, each shell command through shell-read-only.py, with a helper's run kept
beside the session transcript as Claude Code keeps it. Run from anywhere: python3 hooks/tests/helper-gate-test.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HOOKS = pathlib.Path(__file__).resolve().parents[1]
HELPERS = ["verifier", "security-reviewer", "architecture-reviewer", "adjudicator", "diagnoser", "reader",
           "database-designer", "builder"]
passed, failed = 0, []


def check(name, got, want):
    global passed
    if got == want:
        passed += 1
    else:
        failed.append(f"{name}: got {got}, want {want}")


with tempfile.TemporaryDirectory() as tmp:
    env = dict(os.environ, CLAUDE_PLUGIN_DATA=os.path.join(tmp, "data"))
    env.pop("CLAUDE_PROJECT_DIR", None)
    repo = os.path.join(tmp, "repo")
    subprocess.run(["git", "init", "-q", repo], check=True)
    transcript = os.path.join(tmp, "projects", "s1.jsonl")
    runs = os.path.join(tmp, "projects", "s1", "subagents")
    os.makedirs(runs)
    pathlib.Path(transcript).write_text("")

    def started(agent_id, parent, prompt, agent_type):
        """A helper's run as Claude Code keeps it: its first message, its type and the helper that started it."""
        line = {"type": "user", "agentId": agent_id, "cwd": repo, "message": {"role": "user", "content": prompt}}
        pathlib.Path(runs, f"agent-{agent_id}.jsonl").write_text(json.dumps(line) + "\n")
        info = {"agentType": "masthead:" + agent_type}
        if parent:
            info["parentAgentId"] = parent
        pathlib.Path(runs, f"agent-{agent_id}.meta.json").write_text(json.dumps(info))

    def hook(cmd, payload):
        out = subprocess.run(cmd, input=json.dumps(payload), capture_output=True, text=True, env=env, timeout=60)
        return "deny" if '"permissionDecision": "deny"' in out.stdout.replace('":"', '": "') else "allow"

    def call(tool, tool_input, agent=None, agent_id=None):
        payload = {"session_id": "s1", "cwd": repo, "transcript_path": transcript, "tool_name": tool,
                   "tool_input": tool_input}
        if agent:
            payload.update(agent_type="masthead:" + agent, agent_id=agent_id or "a" + agent.replace("-", ""))
        return payload

    def start(subagent_type, prompt="Where is the session cookie set?", agent=None, **extra):
        tool_input = dict(subagent_type=subagent_type, description="job", prompt=prompt, **extra)
        return hook(["bash", str(HOOKS / "agent-brief-gates.sh")], call("Agent", tool_input, agent))

    def use(tool, agent, agent_id, tool_input=None):
        return hook(["bash", str(HOOKS / "run.sh"), "helper-gate.py", "reader" if tool != "Write" else "write"],
                    call(tool, tool_input or {}, agent, agent_id))

    def shell(command, agent="builder"):
        return hook(["python3", str(HOOKS / "shell-read-only.py")], call("Bash", {"command": command}, agent))

    for agent in HELPERS:  # each helper as the session started it
        started("a" + agent.replace("-", ""), None, "Do the job\nFiles: lib/a.py", agent)

    # Scenario 1: each helper, in the middle of its job, starts readers of its own, and each runs on Haiku at
    # high effort: the reader's own settings hold, since no model, effort or isolation may be sent over them.
    for agent in HELPERS:
        check(f"S1 {agent} starts a reader", start("masthead:reader", agent=agent), "allow")
        check(f"S1 {agent} starts a reader on Opus",
              start("masthead:reader", "Model-choice: opus, test\nRead it", agent=agent, model="opus"), "deny")
        check(f"S1 {agent} starts a reader at low effort", start("masthead:reader", agent=agent, effort="low"),
              "deny")

    # Scenario 2: a helper that can start readers is refused any other agent, and a reader it starts cannot
    # carry it past its own limits: a blind verifier's reader searches no memory and no web.
    for agent in HELPERS:
        check(f"S2 {agent} starts a whole Claude Code session from its shell",
              shell("claude -p 'review it' --agent general-purpose", agent), "deny")
        for other in ("masthead:verifier", "masthead:builder", "general-purpose", "Explore", "fork", "reader"):
            if other == "masthead:builder":
                brief = "Fix it\nFiles: lib/a.py"
            else:
                brief = "Model-choice: opus, test\nRead it" if other.startswith("masthead:") else "Read it"
            check(f"S2 {agent} starts {other}", start(other, brief, agent=agent), "deny")
    started("rv", "averifier", "Read lib/", "reader")
    check("S2 verifier's reader searches memory", use("mcp__korium__agent_search", "reader", "rv"), "deny")
    check("S2 verifier's reader fetches a page", use("WebFetch", "reader", "rv"), "deny")
    check("S2 verifier's reader asks the code index", use("mcp__korium__code_locate", "reader", "rv"), "allow")
    started("rvv", "rv", "Read lib/a", "reader")
    check("S2 its reader's reader searches memory", use("mcp__korium__agent_search", "reader", "rvv"), "deny")
    started("rs", None, "Read lib/", "reader")
    check("S2 the session's own reader searches memory", use("mcp__korium__agent_search", "reader", "rs"), "allow")

    # Scenario 3: a worker hands the builder a piece of work in a brief naming its files; the builder runs on
    # Haiku at high effort in the worker's checkout and may change those files.
    brief = "Write the test for MAST-1 S2.\nFiles: test/a_test.py, lib/a.py"
    check("S3 worker starts a builder", start("masthead:builder", brief), "allow")
    check("S3 builder on Opus", start("masthead:builder", "Model-choice: opus, x\n" + brief, model="opus"), "deny")
    check("S3 builder in another checkout", start("masthead:builder", brief, isolation="worktree"), "deny")
    started("b1", None, brief, "builder")
    check("S3 builder writes a named file",
          use("Write", "builder", "b1", {"file_path": os.path.join(repo, "test", "a_test.py"), "content": "x"}),
          "allow")
    check("S3 builder edits a named file by its relative name",
          use("Write", "builder", "b1", {"file_path": "lib/a.py", "content": "x"}), "allow")
    check("S3 builder reads the diff", shell("git diff --stat"), "allow")
    started("b2", None, "Fix the bug in (lib/c.py).\nFiles: `lib/c.py`, (lib/d.py).", "builder")
    check("S3 builder writes a file its brief names in brackets at the end of a sentence",
          use("Write", "builder", "b2", {"file_path": os.path.join(repo, "lib", "d.py"), "content": "x"}), "allow")
    check("S3 builder writes a file its brief names at the end of a sentence",
          use("Write", "builder", "b2", {"file_path": os.path.join(repo, "lib", "c.py"), "content": "x"}), "allow")

    # Scenario 4: the builder is refused a file the worker did not name, a commit, a push, and any agent but
    # a reader.
    check("S4 builder writes another file",
          use("Write", "builder", "b1", {"file_path": os.path.join(repo, "lib", "b.py"), "content": "x"}), "deny")
    check("S4 builder writes with no brief it can read",
          use("Write", "builder", "nobrief", {"file_path": os.path.join(repo, "lib", "a.py"), "content": "x"}),
          "deny")
    # Its shell runs only reads and tests, so a write, a commit or a push is refused however it is spelled.
    for command in ("echo x > lib/b.py", "python3 -c \"open('lib/b.py','r+').write('x')\"",
                    "ruby -e \"File.write('lib/b.py','x')\"", "awk 'BEGIN{print \"x\" > \"lib/b.py\"}'",
                    "go fmt ./...", "npx prettier --write ."):
        check(f"S4 builder writes from its shell: {command}", shell(command), "deny")
    for command in ("git add -A && git commit -m wip", "git push origin HEAD",
                    "python3 -c \"import os; os.popen('git commit -qam wip').read()\"",
                    "git -c diff.external='sh -c \"git commit -qam wip\"' diff",
                    "awk 'BEGIN{system(\"git push origin HEAD\")}'",
                    "node -e \"require('child'+'_process').execSync('git push')\"",
                    "claude -p 'commit and push'"):
        check(f"S4 builder commits or pushes: {command}", shell(command), "deny")
    for command in ("python3 -m pytest -q test/a_test.py", "mix test test/a_test.exs", "npm test",
                    "bash hooks/run-tests.sh", "git diff --stat && git status --short"):
        check(f"S4 builder runs tests and reads: {command}", shell(command), "allow")
    check("S4 builder starts a verifier", start("masthead:verifier", "Model-choice: opus, x\nCheck it",
                                                agent="builder"), "deny")
    check("S4 builder starts a reader", start("masthead:reader", agent="builder"), "allow")

if failed:
    print("\n".join(failed))
    sys.exit(1)
print(f"ok: {passed} checks: helpers start only Haiku readers, the builder changes only its named files")
