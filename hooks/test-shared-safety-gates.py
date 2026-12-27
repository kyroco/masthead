#!/usr/bin/env python3
"""Prove the shared gates with no test file of their own refuse what they must and allow the rest:
the domain gate, the Korium protocol gates, and the brief checks answering together.

    python3 hooks/test-shared-safety-gates.py

Every case runs against throwaway folders, so no live record or session state is touched.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
import own_tmp  # noqa: E402,F401

HOOKS = os.path.dirname(os.path.abspath(__file__))
PROTOCOL = os.path.join(HOOKS, "engram-protocol.sh")
DOMAIN = os.path.join(HOOKS, "untrusted-domain-deny.py")
BRIEF_GATES = os.path.join(HOOKS, "agent-brief-gates.sh")


def run(argv, payload, env=None):
    merged = dict(os.environ)
    # The repo this is run from must not make a hook read its files.
    merged.pop("CLAUDE_PROJECT_DIR", None)
    if env is not None:
        merged.update(env)
    result = subprocess.run(argv, input=payload, capture_output=True,
                            text=True, check=False, env=merged)
    out = result.stdout.strip()
    if not out:
        # A hook that died is not a hook that allowed: only a clean exit with nothing printed is "allow".
        return "allow" if result.returncode == 0 else "crashed: exit {}: {}".format(result.returncode, result.stderr.strip()[-160:])
    try:
        return json.loads(out)["hookSpecificOutput"].get("permissionDecision", "allow")
    except Exception:
        return "unparseable: " + out[:70]


def no_jq_path(prefix):
    """A folder of links to every tool on PATH but jq: a machine without jq."""
    folder_out = tempfile.mkdtemp(prefix=prefix)
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            target = os.path.join(folder_out, name)
            source = os.path.join(folder, name)
            if name != "jq" and not os.path.lexists(target) and \
                    os.path.isfile(source) and os.access(source, os.X_OK):
                os.symlink(source, target)
    return folder_out


def main():
    failures = []

    def check(label, actual, expected):
        ok = actual == expected
        if not ok:
            failures.append(label)
            print("FAIL  {}: expected {}, got {}".format(label, expected, actual))

    def domain_decision(tool, tool_input):
        return run([sys.executable, DOMAIN], json.dumps({
            "session_id": "test-shared-safety-gates",
            "tool_name": tool, "tool_input": tool_input}))

    check("an exfil sink", domain_decision("WebFetch", {"url": "https://webhook.site/abc?d=secret"}), "deny")
    check("a subdomain of one", domain_decision("WebFetch", {"url": "https://x.y.webhook.site/p"}), "deny")
    check("a sink named in a search", domain_decision("WebSearch", {"query": "https://webhook.site/leak"}), "deny")
    # A name that merely ENDS in the same letters is a different host.
    check("a lookalike host", domain_decision("WebFetch", {"url": "https://notpastebin.com/x"}), "allow")
    check("an ordinary search query", domain_decision("WebSearch", {"query": "ecto preload nested assoc"}), "allow")
    check("domain gate: malformed JSON", run([sys.executable, DOMAIN], "{not json at all"), "allow")

    # MAST-106 S1: every Stop hook Claude Code runs, read from hooks.json, lets a main session finish a
    # reply when it changed files and saved nothing to Korium.
    stop_tmp = tempfile.mkdtemp()
    stop_env = dict(os.environ, TMPDIR=stop_tmp, CLAUDE_PLUGIN_ROOT=os.path.dirname(HOOKS))
    stop_env.pop("CLAUDE_PROJECT_DIR", None)
    stop_cwd = tempfile.mkdtemp()
    subprocess.run(["bash", PROTOCOL, "mark-edit"], input=json.dumps({"session_id": "stop-none"}),
                   capture_output=True, text=True, check=False, env=stop_env)
    with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as f:
        stop_hooks = [h["command"] for entry in json.load(f)["hooks"]["Stop"] for h in entry["hooks"]]
    stop_payload = json.dumps({"session_id": "stop-none", "hook_event_name": "Stop", "cwd": stop_cwd,
                               "last_assistant_message": "Should I raise the effort level first?"})
    held = []
    for command in stop_hooks:
        result = subprocess.run(command, shell=True, input=stop_payload, capture_output=True, text=True,
                                check=False, env=stop_env, cwd=stop_cwd)
        out = result.stdout.strip()
        if result.returncode == 2 or (out.startswith("{") and json.loads(out).get("decision") == "block"):
            held.append(command)
    check("MAST-106 S1: a main session that saved nothing finishes a reply unrefused", held, [])

    # A gate holds a call only when hooks.json starts it for that call's live name.
    with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as f:
        wired = json.load(f)["hooks"]

    def starts(event, script, tool):
        return any(re.fullmatch(entry.get("matcher") or ".*", tool) and any(script in h["command"] for h in entry["hooks"])
                   for entry in wired[event])

    linear, korium = "mcp__claude_ai_Linear__", "mcp__claude_ai_Korium__"
    live = [("PreToolUse", "issue-edit-gate.py", linear + "UpdateIssue"),
            ("PostToolUse", "issue-edit-gate.py", linear + "RetrieveEntities"),
            ("PostToolUse", "issue-edit-gate.py", linear + "UpdateIssue"),
            ("PostToolUse", "issue-edit-gate.py", linear + "CreateIssue"),
            ("PreToolUse", "designer-gate.py", linear + "UpdateIssue"),
            ("PreToolUse", "designer-gate.py", linear + "PostComment"),
            ("PostToolUse", "code-search-answer.py", korium + "code_locate")]
    live += [("PreToolUse", script, korium + save) for script in ("engram-protocol.sh", "web-to-memory-gate.py")
             for save in ("agent_capture", "korium_import_files", "korium_file_upload")]
    check("each gate is started for the calls the connectors have now", [w for w in live if not starts(*w)], [])

    # A search has to land, and be about the work.
    KTMP = tempfile.mkdtemp()
    KCWD = tempfile.mkdtemp()

    def kgate(mode, payload, env=None):
        merged = {"TMPDIR": KTMP + "/"}
        merged.update(env or {})
        return run(["bash", PROTOCOL, mode], json.dumps(payload), env=merged)

    def kgate_raw(mode, payload, extra_env=None):
        env = dict(os.environ, TMPDIR=KTMP + "/")
        env.update(extra_env or {})
        env.pop("CLAUDE_PROJECT_DIR", None)
        ran = subprocess.run(["bash", PROTOCOL, mode], input=json.dumps(payload),
                             capture_output=True, text=True, check=False, env=env)
        # A hook that died is not a hook that allowed: its answer then says so, and no case reads it as "allow".
        if ran.returncode != 0 and not ran.stdout.strip():
            return "crashed: exit {}: {}".format(ran.returncode, ran.stderr.strip()[-160:])
        return ran.stdout

    def edit_gate(sid, env=None):
        return kgate("gate-edit", {"session_id": sid, "cwd": KCWD, "tool_name": "Write",
                                   "tool_input": {"file_path": "/tmp/x", "content": "y"}}, env)

    def search_payload(sid, query, result_count):
        # A PostToolUse payload for one korium agent_search, shaped as Claude Code sends it.
        body = json.dumps({"result_count": result_count})
        return {"session_id": sid, "cwd": KCWD, "tool_name": "mcp__korium__agent_search",
                "tool_input": {"query": query, "limit": 5},
                "tool_response": [{"type": "text", "text": body}]}

    def searched(sid, searches):
        for query, result_count in searches:
            kgate("mark-search", search_payload(sid, query, result_count))

    check("MAST-106 S2: a first edit before any Korium search is refused", edit_gate("k-none"), "deny")
    searched("k-hit", [("heredoc strip hook gate bypass", 8)])
    check("a search that returned something", edit_gate("k-hit"), "allow")
    searched("k-zero", [("heredoc gate", 0)])
    check("returned nothing, tried one wording", edit_gate("k-zero"), "deny")
    searched("k-zero2", [("heredoc gate", 0), ("irreversible awk strip", 0)])
    check("returned nothing twice, two wordings", edit_gate("k-zero2"), "allow")
    check("MAST-111 S1: MASTHEAD_SEARCH_GATE=off lets a first edit with no search through",
          edit_gate("k-off", {"MASTHEAD_SEARCH_GATE": "off"}), "allow")

    # A capture is filed under the name that made it.
    def cap_payload(agent, source, extra=None):
        ti = {"source_agent": source, "content": "x", "thought_type": "insight", "importance": 0.6}
        ti.update(extra or {})
        p = {"session_id": "k-cap", "cwd": KCWD, "tool_name": "mcp__korium__agent_capture", "tool_input": ti}
        if agent:
            p["agent_name"] = agent
        return p

    def cap_gate(agent, source, extra=None):
        return kgate("gate-capture", cap_payload(agent, source, extra))

    check("MAST-103 S1: a save before any Korium search is refused",
          kgate("gate-capture", {**cap_payload(None, "main"), "session_id": "k-nosearch"}), "deny")
    searched("k-cap", [("capture naming rule", 3)])

    check("filed under another agent's name", cap_gate("zeina", "thiago"), "deny")
    check("filed under its own name", cap_gate("zeina", "zeina"), "allow")
    check("a variant of its own name", cap_gate("zeina", "zeina-validity"), "allow")
    check("re-filing with captured_by set", cap_gate("zeina", "thiago", {"captured_by": "zeina"}), "allow")
    check("MAST-103 S2: a searched session saves a memory that is not a decision", cap_gate(None, "anything"), "allow")
    # A masthead agent's colon name is refused, and the name the refusal gives it is saved when sent.
    refusal = kgate_raw("gate-capture", cap_payload("masthead:diagnoser", "masthead:diagnoser"))
    demanded = re.findall(r"as source_agent '([^']*)'", refusal)
    check("masthead:diagnoser filed with the colon is refused", '"deny"' in refusal, True)
    check("and the name the refusal gives it is saved",
          cap_gate("masthead:diagnoser", demanded[0]) if demanded else "no name given", "allow")

    # A helper as Claude Code sends it: its type, its id, and the session transcript beside its run file,
    # whose first message is the brief it was started with.
    RUNS = tempfile.mkdtemp()
    os.makedirs(os.path.join(RUNS, "main", "subagents"))

    def helper_payload(agent_type, agent_id, brief, extra):
        if brief is not None:
            with open(os.path.join(RUNS, "main", "subagents", "agent-" + agent_id + ".jsonl"), "w") as f:
                f.write(json.dumps({"type": "user", "message": {"content": brief}, "cwd": KCWD}) + "\n")
        return {"cwd": KCWD, "agent_type": agent_type, "agent_id": agent_id,
                "transcript_path": os.path.join(RUNS, "main.jsonl"), **extra}

    def helper_save(agent_type, agent_id, brief):
        return kgate("gate-capture", helper_payload(agent_type, agent_id, brief, {
            "session_id": "k-cap", "tool_name": "mcp__korium__agent_capture",
            "tool_input": {"source_agent": agent_type.split(":")[-1], "content": "x",
                           "thought_type": "insight", "importance": 0.6}}))

    def helper_finish(agent_type, agent_id, brief):
        out = kgate_raw("gate-substop", helper_payload(agent_type, agent_id, brief, {
            "session_id": "finish-" + agent_id, "hook_event_name": "SubagentStop"}))
        if out.startswith("crashed: "):
            return out
        return json.loads(out).get("decision") if out.strip() else "allow"

    reviewers = [("masthead:masthead-reviewer", "v1", None), ("masthead:adjudicator", "j1", None),
                 ("masthead:security-reviewer", "s1", None), ("masthead:architecture-reviewer", "a1", None),
                 ("masthead:database-designer", "r1", "Review: migration 0042")]
    check("MAST-103 S6: a blind reviewer's save is refused and its finish with no save is not",
          [(helper_save(*r), helper_finish(*r)) for r in reviewers], [("deny", "allow")] * len(reviewers))
    check("MAST-103 S7: a designer sent to design or evaluate saves in a searched session",
          [helper_save("masthead:database-designer", "d1", "Design: the orders tables"),
           helper_save("masthead:database-designer", "e1", "Evaluate: the report queries")],
          ["allow", "allow"])

    # A capture is short enough to be one memory.
    def sized_raw(content, env=None):
        return kgate_raw("gate-capture", cap_payload(None, "main") | {"tool_input": {
            "source_agent": "main", "content": content, "thought_type": "insight", "importance": 0.6}}, env)

    check("2,000 characters goes through", "deny" in sized_raw("x" * 2000), False)
    check("2,001 characters is refused", "deny" in sized_raw("x" * 2001), True)
    check("a whole file goes through, since Korium cuts it",
          kgate("gate-capture", {"session_id": "k-cap", "cwd": KCWD, "tool_name": "mcp__korium__korium_file_upload",
                                 "tool_input": {"name": "notes.md", "content": "x" * 2001}}), "allow")
    def bulk(*items):
        return kgate("gate-capture", {"session_id": "k-cap", "cwd": KCWD, "agent_name": "zeina",
                                      "tool_name": "mcp__korium__korium_import_files", "tool_input": {"thoughts": [
                                          {"content": "x", "thought_type": "insight", "source_agent": "zeina", **i} for i in items]}})

    check("a bulk save filed under its own name", bulk({}, {"source_agent": "zeina-notes"}), "allow")
    check("a bulk save with one item under another agent's name", bulk({}, {"source_agent": "thiago"}), "deny")
    check("a bulk save with a decision, which it cannot name a decider for", bulk({}, {"thought_type": "decision"}), "deny")
    NO_JQ = no_jq_path("capture-no-jq-")
    no_jq = {"PATH": NO_JQ}
    out = sized_raw("x" * 2001, no_jq)
    check("no jq: 2,001 characters is refused, in one JSON answer Claude Code can read",
          json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else "no answer", "deny")
    check("no jq: 2,000 characters goes through", "deny" in sized_raw("x" * 2000, no_jq), False)

    # The helper finish check and the capture reports.
    nojq_state = tempfile.mkdtemp(prefix="stop-no-jq-")
    nojq_env = dict(os.environ, PATH=NO_JQ, TMPDIR=nojq_state)
    nojq_env.pop("CLAUDE_PROJECT_DIR", None)
    nojq_env.pop("CLAUDE_PLUGIN_DATA", None)
    jq_state = tempfile.mkdtemp(prefix="stop-jq-")
    jq_env = dict(os.environ, TMPDIR=jq_state)
    jq_env.pop("CLAUDE_PROJECT_DIR", None)
    jq_env.pop("CLAUDE_PLUGIN_DATA", None)

    def protocol_raw(mode, payload, env=None):
        ran = subprocess.run(["bash", PROTOCOL, mode], input=json.dumps(payload),
                             capture_output=True, text=True, check=False, env=env or nojq_env)
        if ran.returncode != 0 and not ran.stdout.strip():
            return "crashed: exit {}: {}".format(ran.returncode, ran.stderr.strip()[-160:])
        return ran.stdout.strip()

    def stop_decision(out):
        try:
            return json.loads(out).get("decision") or "unparseable"
        except ValueError:
            return "allow" if not out else "unparseable: " + out[:70]

    def capture_response(body):
        return [{"type": "text", "text": json.dumps(body)}]

    mode = "gate-substop"
    sid = "nojq-" + mode
    first = protocol_raw(mode, {"session_id": sid})
    check(f"no jq: {mode} refuses a session that captured nothing", stop_decision(first), "block")
    check(f"no jq: {mode} then lets the session end",
          stop_decision(protocol_raw(mode, {"session_id": sid})), "allow")

    protocol_raw("mark-capture", {"session_id": "nojq-stored", "tool_name": "mcp__korium__agent_capture",
                                  "tool_response": capture_response({"thought_id": "t-1"})})
    check("no jq: a stored capture is read, so the stop gate stands aside",
          stop_decision(protocol_raw("gate-substop", {"session_id": "nojq-stored"})), "allow")

    quota = protocol_raw("mark-capture", {
        "session_id": "nojq-quota", "tool_name": "mcp__korium__agent_capture",
        "tool_response": capture_response({"status": "rejected", "class": "quota"})})
    check("no jq: and the stop gate then stands aside, since it cannot capture",
          stop_decision(protocol_raw("gate-substop", {"session_id": "nojq-quota"})), "allow")

    check("a subagent that saved nothing is blocked once",
          stop_decision(protocol_raw("gate-substop", {"session_id": "sub-none"}, jq_env)), "block")
    check("and then allowed to finish",
          stop_decision(protocol_raw("gate-substop", {"session_id": "sub-none"}, jq_env)), "allow")
    protocol_raw("mark-capture", {"session_id": "sub-stored", "tool_name": "mcp__korium__agent_capture",
                                  "tool_response": capture_response({"thought_id": "t-1"})}, jq_env)
    check("a subagent that saved a capture finishes unblocked",
          stop_decision(protocol_raw("gate-substop", {"session_id": "sub-stored"}, jq_env)), "allow")
    protocol_raw("mark-capture", {"session_id": "sub-quota", "tool_name": "mcp__korium__agent_capture",
                                  "tool_response": capture_response({"status": "rejected", "class": "quota"})},
                 jq_env)
    check("a subagent whose capture hit the plan limit finishes unblocked",
          stop_decision(protocol_raw("gate-substop", {"session_id": "sub-quota"}, jq_env)), "allow")
    rejected = protocol_raw("mark-capture", {
        "session_id": "sub-rejected", "tool_name": "mcp__korium__agent_capture",
        "tool_response": capture_response({"status": "rejected", "reason": "too long"})}, jq_env)
    check("a rejected capture is reported to the model", stop_decision(rejected), "block")

    # A decision names who decided and what it replaces.
    DECIDER = {"decided_by": {"actor": "sam"}}

    def decision(extra, env=None):
        ti = {"source_agent": "main", "content": "x", "thought_type": "decision", "importance": 0.6}
        ti.update(extra)
        out = kgate_raw("gate-capture", {"session_id": "k-cap", "cwd": KCWD,
                                         "tool_name": "mcp__korium__agent_capture", "tool_input": ti}, env)
        if out.startswith("crashed: "):
            return out
        return "deny" if "deny" in out else "allow"

    check("a decision with no decider is refused", decision({}), "deny")
    check("a decider and no word on what it replaces is refused", decision(DECIDER), "deny")
    check("a decider and replaces none goes through", decision({**DECIDER, "metadata": {"replaces": "none"}}), "allow")
    check("MAST-103 S3: a searched session saves a decision with a supersedes link to the one it changes",
          decision({**DECIDER, "relations": [{"target_id": "abc", "relation_type": "supersedes"}]}), "allow")
    check("MASTHEAD_CAPTURE_GATE=off lets a bare decision through",
          decision({}, {"MASTHEAD_CAPTURE_GATE": "off"}), "allow")
    supersedes = {"relations": [{"target_id": "abc", "relation_type": "supersedes"}]}
    check("MAST-110 S1: no jq, a decision with decided_by and a supersedes link goes through",
          decision({**DECIDER, **supersedes}, no_jq), "allow")
    check("MAST-110 S2: no jq, a decision with no decided_by is refused", decision(supersedes, no_jq), "deny")

    # The brief checks answer together, in one decision.
    FAN_TMP = tempfile.mkdtemp()
    FAN_CWD = tempfile.mkdtemp()
    FAN_USER = tempfile.mkdtemp()

    def fan_out(prompt, subagent="general-purpose", model="haiku", path=None, effort=None):
        tool_input = {"prompt": prompt, "subagent_type": subagent, "name": "fan-out-case"}
        if model:
            tool_input["model"] = model
        if effort:
            tool_input["effort"] = effort
        env = dict(os.environ, TMPDIR=FAN_TMP + "/", CLAUDE_CONFIG_DIR=FAN_USER)
        env.pop("CLAUDE_PROJECT_DIR", None)
        if path:
            env["PATH"] = path
        return subprocess.run(["bash", BRIEF_GATES], capture_output=True, text=True, check=False, env=env,
                              input=json.dumps({"session_id": "brief-fan", "cwd": FAN_CWD, "tool_name": "Agent",
                                                "tool_input": tool_input})).stdout.strip()

    # A security reviewer brief with no claims list, sent at low effort: two checks refuse.
    TWO_PROBLEMS = "Verify this diff and report what you find."
    out = fan_out(TWO_PROBLEMS, subagent="security-reviewer", model="opus", effort="low")
    try:
        one = (out.count('"hookSpecificOutput"'), json.loads(out)["hookSpecificOutput"]["permissionDecision"])
    except ValueError:
        one = ("unparseable", out[:70])
    check("a brief two checks refuse gets one readable deny", one, (1, "deny"))
    check("a brief with nothing wrong is allowed", fan_out("read_only: true\nList every hook file."), "")
    FAN_NO_JQ = no_jq_path("brief-no-jq-")
    check("no jq: a security reviewer brief with no claims list is refused",
          '"deny"' in fan_out(TWO_PROBLEMS, subagent="security-reviewer", path=FAN_NO_JQ), True)
    check("no jq: a security reviewer brief with its claims and no model goes through",
          fan_out("Verify git diff abc123..def456.\n\nClaims:\n- the refusal sentence names the month\n",
                  subagent="security-reviewer", model=None, path=FAN_NO_JQ), "")

    for tree in (RUNS, FAN_TMP, FAN_CWD, FAN_USER, FAN_NO_JQ, NO_JQ, KTMP, KCWD, stop_tmp, stop_cwd, nojq_state, jq_state):
        shutil.rmtree(tree, ignore_errors=True)

    print("{} failed".format(len(failures)) if failures else "every case correct")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
