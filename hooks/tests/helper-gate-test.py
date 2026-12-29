#!/usr/bin/env python3
"""Every helper starts readers of its own on Haiku at high effort and nothing else.

Drives the hooks the way Claude Code does: each Agent call through agent-brief-gates.sh, each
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
        if '"permissionDecision": "deny"' in out.stdout.replace('":"', '": "'):
            return "deny"
        # A hook that died is not a hook that allowed: only a clean exit is "allow".
        return "allow" if out.returncode == 0 else "crashed: exit {}: {}".format(out.returncode, out.stderr.strip()[-160:])

    def call(tool, tool_input, agent=None, agent_id=None):
        payload = {"session_id": "s1", "cwd": repo, "transcript_path": transcript, "tool_name": tool,
                   "tool_input": tool_input}
        if agent:
            # "bare:" sends the name with no plugin part, as a customer's own agent arrives.
            name = agent[len("bare:"):] if agent.startswith("bare:") else "masthead:" + agent
            payload.update(agent_type=name, agent_id=agent_id or "a" + name.replace("-", "").replace(":", ""))
        return payload

    def start(subagent_type, prompt="Where is the session cookie set?", agent=None, **extra):
        tool_input = dict(subagent_type=subagent_type, description="job", prompt=prompt, **extra)
        return hook(["bash", str(HOOKS / "agent-brief-gates.sh")], call("Agent", tool_input, agent))

    def use(tool, agent, agent_id, tool_input=None):
        return hook(["bash", str(HOOKS / "run.sh"), "helper-gate.py", "reader"],
                    call(tool, tool_input or {}, agent, agent_id))

    def shell(command, agent):
        return hook(["python3", str(HOOKS / "shell-read-only.py")], call("Bash", {"command": command}, agent))

    started("amastheadreviewer", None, "Review git diff abc..def", "masthead-reviewer")

    # Scenario 1: a helper starts readers of its own, on Haiku at high effort: the reader's own settings
    # hold, since no model may be sent over them.
    check("S1 a helper starts a reader", start("masthead:reader", agent="masthead-reviewer"), "allow")
    check("S1 a helper starts a reader on Opus",
          start("masthead:reader", "Read it", agent="masthead-reviewer", model="opus"), "deny")

    # Scenario 2: a helper is refused any other agent and a Claude Code session from its shell, and a reader
    # it starts cannot carry it past its own limits: a blind reviewer's reader searches no memory.
    check("S2 a helper starts a whole Claude Code session from its shell",
          shell("claude -p 'review it' --agent general-purpose", "masthead-reviewer"), "deny")
    check("S2 a helper starts a reviewer",
          start("masthead:masthead-reviewer", "Read it", agent="masthead-reviewer"), "deny")
    check("S2 a customer's own agent named reviewer starts any agent",
          start("general-purpose", "Read it", agent="bare:reviewer"), "allow")
    check("S2 a helper starts a reader not named masthead:", start("reader", "Read it", agent="masthead-reviewer"), "deny")
    started("rv", "amastheadreviewer", "Read lib/", "reader")
    check("S2 reviewer's reader searches memory", use("mcp__Korium__agent_search", "reader", "rv"), "deny")
    check("S2 reviewer's reader asks the code index", use("mcp__Korium__code_locate", "reader", "rv"), "allow")
    started("rvv", "rv", "Read lib/a", "reader")
    check("S2 its reader's reader searches memory", use("mcp__korium__agent_search", "reader", "rvv"), "deny")
    started("rs", None, "Read lib/", "reader")
    check("S2 the session's own reader searches memory", use("mcp__korium__agent_search", "reader", "rs"), "allow")


if failed:
    print("\n".join(failed))
    sys.exit(1)
print(f"ok: {passed} checks: helpers start only Haiku readers")
