#!/usr/bin/env python3
"""Prove the shared gates that have no test file of their own refuse what they
must, allow the rest, and never wedge a session on their own broken plumbing.

    python3 ~/.claude/hooks/test-shared-safety-gates.py

Every hook is found beside this file. Every case runs against throwaway
directories, so no live record and no live session state is touched.

READ THE ORDER OF THE CASES. A fail-open case is worth nothing on its own: a
hook that allows everything passes it. So each section proves its deny cases
first, and only then that malformed input allows.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HOOKS = os.path.dirname(os.path.abspath(__file__))
PROTOCOL = os.path.join(HOOKS, "engram-protocol.sh")
DOMAIN = os.path.join(HOOKS, "untrusted-domain-deny.py")
DISPATCH = os.path.join(HOOKS, "dispatch-record-gate.sh")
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
        return "allow"
    try:
        return json.loads(out)["hookSpecificOutput"].get("permissionDecision", "allow")
    except Exception:
        return "unparseable: " + out[:70]


def main():
    failures = []

    def check(label, actual, expected):
        ok = actual == expected
        if not ok:
            failures.append(label)
        print("{:4}  {:<44} expected {:<5} got {}".format(
            "ok" if ok else "FAIL", label, str(expected), str(actual)))

    print("--- the domain gate refuses the two named classes ---")

    def domain_decision(tool, tool_input):
        return run([sys.executable, DOMAIN], json.dumps({
            "session_id": "test-shared-safety-gates",
            "tool_name": tool, "tool_input": tool_input}))

    check("an exfil sink",
          domain_decision("WebFetch", {"url": "https://webhook.site/abc?d=secret"}), "deny")
    check("a subdomain of one",
          domain_decision("WebFetch", {"url": "https://x.y.webhook.site/p"}), "deny")
    check("an anonymous paste",
          domain_decision("WebFetch", {"url": "https://pastebin.com/raw/aB3"}), "deny")
    check("an out-of-band dns sink",
          domain_decision("WebFetch", {"url": "http://data.oast.fun/"}), "deny")
    check("a sink named in a search",
          domain_decision("WebSearch", {"query": "https://webhook.site/leak"}), "deny")

    print("\n--- and leaves ordinary documentation alone ---")
    for label, url in (
        ("hexdocs", "https://hexdocs.pm/ecto/Ecto.Query.html"),
        ("the AWS docs", "https://docs.aws.amazon.com/ecs/latest/APIReference/"),
        ("a GitHub issue", "https://github.com/elixir-ecto/ecto/issues/4000"),
        ("an ordinary site", "https://example.org/changelog"),
        # A name that merely ENDS in the same letters is a different host.
        ("a lookalike host", "https://notpastebin.com/x"),
        ("a plain search", "https://www.google.com/search?q=ecto+preload"),
    ):
        check(label, domain_decision("WebFetch", {"url": url}), "allow")
    check("an ordinary search query",
          domain_decision("WebSearch", {"query": "ecto preload nested assoc"}), "allow")

    print("\n--- and fails open on its own broken plumbing ---")
    domain_argv = [sys.executable, DOMAIN]
    check("domain gate: malformed JSON", run(domain_argv, "{not json at all"), "allow")
    check("domain gate: empty stdin", run(domain_argv, ""), "allow")
    check("domain gate: JSON that is not an object", run(domain_argv, "[1,2,3]"), "allow")
    check("domain gate: payload with no tool_input",
          run(domain_argv, json.dumps({"tool_name": "Bash"})), "allow")

    print("\n--- the Stop gate cannot hold the session ---")
    stop_tmp = tempfile.mkdtemp()
    stop_env = dict(os.environ, TMPDIR=stop_tmp)
    stop_env.pop("CLAUDE_PROJECT_DIR", None)
    stop_cwd = tempfile.mkdtemp()

    def stop_once(sid):
        payload = json.dumps({"session_id": sid, "hook_event_name": "Stop",
                              "cwd": stop_cwd,
                              "last_assistant_message": "All eight passed."})
        out = subprocess.run(["bash", PROTOCOL, "gate-stop"], input=payload,
                             capture_output=True, text=True, check=False,
                             env=stop_env).stdout.strip()
        return json.loads(out).get("decision") if out else "allow"

    def stop_session(sid, searches=()):
        # A session that ran the given searches through the search hook, changed files, and saved nothing.
        for query, count in searches:
            subprocess.run(["bash", PROTOCOL, "mark-search"], input=json.dumps({
                "session_id": sid, "cwd": stop_cwd, "tool_name": "mcp__korium__agent_search",
                "tool_input": {"query": query, "limit": 5},
                "tool_response": [{"type": "text", "text": json.dumps({"result_count": count})}]}),
                capture_output=True, text=True, check=False, env=stop_env)
        subprocess.run(["bash", PROTOCOL, "mark-edit"],
                       input=json.dumps({"session_id": sid}),
                       capture_output=True, text=True, check=False, env=stop_env)
        turns = []
        for _ in range(8):
            turns.append(stop_once(sid))
            if turns[-1] != "block":
                break
        return turns

    # MAST-103 S5: a session that never searched, and one whose only search came back empty, are each refused once, then let end.
    givens = (("never searched", stop_session("stop-budget")),
              ("one search came back empty", stop_session("stop-budget-empty", [("stop gate", 0)])))
    for label, turns in givens:
        for i, decision in enumerate(turns, 1):
            print("      {}, turn {}: gate-stop {}".format(label, i, decision))
        check("MAST-103 S5: {} is refused first".format(label), turns[0], "block")
        check("MAST-103 S5: {} is then let end".format(label), turns[-1] != "block", True)

    print("\n--- no dispatch is refused, and the record names each re-verify round ---")
    # A RECORD, NOT A GATE. The Model-choice line used to be a
    # precondition and caused 181 of 974 refusals. The model now comes from the
    # call or from the agent's own file, and a dispatch is never refused.
    #
    # A THROWAWAY ROOT. The hook appends to <cwd>/.claude/state/dispatches.tsv,
    # so the root is built here or the live session's record gets the rows.
    DISPATCH_ROOT = tempfile.mkdtemp(prefix="dispatch-suite-")

    def dispatch_decision(tool_input, tool="Agent", session="dispatch-suite"):
        return run(["bash", DISPATCH], json.dumps({
            "session_id": session, "cwd": DISPATCH_ROOT,
            "tool_name": tool, "tool_input": tool_input}),
            env={"CLAUDE_PROJECT_DIR": DISPATCH_ROOT})

    STATED = ("Model-choice: haiku, mechanical sweep the suite verifies\n\n"
              "List every hook file that carries a shebang.")
    UNSTATED = "List every hook file that carries a shebang."

    check("a dispatch that states its model",
          dispatch_decision({"prompt": STATED, "subagent_type": "general-purpose",
                             "model": "haiku", "name": "sweeper"}), "allow")
    check("a dispatch that does not is allowed",
          dispatch_decision({"prompt": UNSTATED, "subagent_type": "general-purpose",
                             "model": "opus", "name": "lane"}), "allow")
    check("a non-Agent call is out of scope",
          dispatch_decision({"command": "ls"}, tool="Bash"), "allow")
    check("a broken payload allows", run(["bash", DISPATCH], "{not json at all"), "allow")
    check("empty stdin allows", run(["bash", DISPATCH], ""), "allow")
    check("a payload with no tool_input allows",
          run(["bash", DISPATCH], json.dumps({"tool_name": "Agent"})), "allow")

    rec = os.path.join(DISPATCH_ROOT, ".claude/state/dispatches.tsv")
    dispatch_decision({"prompt": "Re-verify: round 2, claims 1 and 3\nVerify the fix commits.\nClaims: x",
                       "subagent_type": "verifier", "model": "opus"})
    reverify = open(rec).read().splitlines()[-1].split("\t")
    check("a re-verify brief is recorded with its round", reverify[5], "re-verify round 2")
    dispatch_decision({"prompt": "Re-verify: extra E1, the saved file\nVerify the fix commits.\nClaims: x",
                       "subagent_type": "verifier", "model": "opus"})
    extra = open(rec).read().splitlines()[-1].split("\t")
    check("an extra's round is recorded with the extra's name", extra[5], "re-verify extra e1")
    dispatch_decision({"prompt": "Re-verify: extra E1. the saved file\nVerify the fix commits.\nClaims: x",
                       "subagent_type": "verifier", "model": "opus"})
    dotted = open(rec).read().splitlines()[-1].split("\t")
    check("a period after the extra's name is not part of it", dotted[5], "re-verify extra e1")
    dispatch_decision({"prompt": "Re-verify: claims 1 and 3\nVerify the fix commits.",
                       "subagent_type": "verifier", "model": "opus"})
    unnumbered = open(rec).read().splitlines()[-1].split("\t")
    # The form is exact: only a line that begins "Re-verify: round N" at column
    # zero is a re-verify. The gate refuses every other spelling, so the record
    # never sees one that ran; recorded alone, it is a plain dispatch.
    check("a re-verify line with no round number is not the form", unnumbered[5], "dispatched")
    dispatch_decision({"prompt": "- Re-verify: round 3, claim 2\nVerify the fix commits.",
                       "subagent_type": "verifier", "model": "opus"})
    marked = open(rec).read().splitlines()[-1].split("\t")
    check("a re-verify line as a list item is not the form", marked[5], "dispatched")
    dispatch_decision({"prompt": "**Re-verify**: round 4, claim 2\nVerify the fix commits.",
                       "subagent_type": "verifier", "model": "opus"})
    bold = open(rec).read().splitlines()[-1].split("\t")
    check("a bold Re-verify label is not the form", bold[5], "dispatched")
    # The outcome cannot be preset from the environment: the wrapper passes a
    # refusal as an argument, so an operator variable changes nothing (edge-5).
    run(["bash", DISPATCH], json.dumps({
        "session_id": "dispatch-suite", "cwd": DISPATCH_ROOT, "tool_name": "Agent",
        "tool_input": {"prompt": "Re-verify: round 2\nVerify.", "subagent_type": "verifier", "model": "opus"}}),
        env={"MASTHEAD_DISPATCH_OUTCOME": "dispatched"})
    preset = open(rec).read().splitlines()[-1].split("\t")
    check("an environment outcome is ignored", preset[5], "re-verify round 2")
    run(["bash", DISPATCH, "--refused"], json.dumps({
        "session_id": "dispatch-suite", "cwd": DISPATCH_ROOT, "tool_name": "Agent",
        "tool_input": {"prompt": "Re-verify: round 2\nVerify.", "subagent_type": "verifier", "model": "opus"}}))
    argued = open(rec).read().splitlines()[-1].split("\t")
    check("the wrapper's refusal argument is recorded", argued[5], "refused")

    # The record never outranks the work. Driven against a root whose .claude
    # is a FILE, so mkdir genuinely fails.
    broken = os.path.join(os.environ.get("TMPDIR", "/tmp"),
                          "dispatch-noroot-{}".format(os.getpid()))
    shutil.rmtree(broken, ignore_errors=True)
    os.makedirs(broken)
    open(os.path.join(broken, ".claude"), "w").write("not a directory\n")
    check("an unwritable record still lets the dispatch through",
          run(["bash", DISPATCH], json.dumps({
              "session_id": "dispatch-suite", "cwd": broken, "tool_name": "Agent",
              "tool_input": {"prompt": STATED, "subagent_type": "claude"}})), "allow")
    shutil.rmtree(broken, ignore_errors=True)
    shutil.rmtree(DISPATCH_ROOT, ignore_errors=True)

    print("\n--- a search has to land, and be about the work ---")
    # gate-edit asked one question: did a search CALL happen. So a search whose
    # result nobody read, and a search about nothing in particular, both passed.
    # What is honestly checkable is that the search RETURNED something and was
    # about this task. Whether the model READ it is not observable from a hook
    # and nothing here pretends otherwise.
    KTMP = tempfile.mkdtemp()
    KCWD = tempfile.mkdtemp()

    def kgate(mode, payload, env=None):
        merged = {"TMPDIR": KTMP + "/"}
        merged.update(env or {})
        return run(["bash", PROTOCOL, mode], json.dumps(payload), env=merged)

    def kgate_raw(mode, payload, extra_env=None):
        # The hook's whole answer, for a case that reads the refusal's words.
        env = dict(os.environ, TMPDIR=KTMP + "/")
        env.update(extra_env or {})
        env.pop("CLAUDE_PROJECT_DIR", None)
        return subprocess.run(["bash", PROTOCOL, mode], input=json.dumps(payload),
                              capture_output=True, text=True, check=False,
                              env=env).stdout

    def edit_gate(sid, env=None):
        return kgate("gate-edit", {"session_id": sid, "cwd": KCWD,
                                   "tool_name": "Write",
                                   "tool_input": {"file_path": "/tmp/x",
                                                  "content": "y"}}, env)

    def search_payload(sid, query, result_count):
        # A PostToolUse payload for one korium agent_search, shaped as Claude Code sends it.
        body = json.dumps({"result_count": result_count})
        return {"session_id": sid, "cwd": KCWD, "tool_name": "mcp__korium__agent_search",
                "tool_input": {"query": query, "limit": 5},
                "tool_response": [{"type": "text", "text": body}]}

    def kstate(sid, searches=()):
        # The session's state is built by the mark-search hook, one search at a time,
        # so the gate reads exactly what a session would have written.
        d = os.path.join(KTMP, "masthead-{}".format(os.getuid()), "claude-engram", sid)
        shutil.rmtree(d, ignore_errors=True)
        for query, result_count in searches:
            kgate("mark-search", search_payload(sid, query, result_count))
        return d

    def kstate_unrecorded(sid):
        # A search whose record could not be written. The hook makes its marker, then
        # its append to the record fails, because the file-size limit is zero. The
        # shell ignores that signal first, so the hook reports the failure and goes on.
        d = kstate(sid)
        env = dict(os.environ, TMPDIR=KTMP + "/")
        env.pop("CLAUDE_PROJECT_DIR", None)
        wrapper = 'trap "" XFSZ; ulimit -f 0; exec bash "$1" mark-search'
        subprocess.run(["bash", "-c", wrapper, "hook", PROTOCOL],
                       input=json.dumps(search_payload(sid, "unrecorded", 3)),
                       capture_output=True, text=True, check=False, env=env)
        return d

    # The PreToolUse hooks Claude Code runs for a tool: each hooks.json entry whose matcher fully matches the
    # tool's name, and each hook in it, run as its command runs it through run.sh.
    WIRED_PRE = json.load(open(os.path.join(HOOKS, "hooks.json")))["hooks"].get("PreToolUse", [])

    def refused_by_wiring(payload):
        # "deny" when any hook Claude Code would run for this payload denies it, else "allow".
        for entry in WIRED_PRE:
            if not re.fullmatch(entry.get("matcher", ""), payload["tool_name"]):
                continue
            for hook in entry.get("hooks", []):
                found = re.search(r'run\.sh" ([A-Za-z0-9_.-]+\.(?:py|sh))(?: ([A-Za-z0-9_-]+))?',
                                  hook.get("command", ""))
                if not found:
                    continue
                script = os.path.join(HOOKS, found.group(1))
                argv = (["bash", script] if script.endswith(".sh") else [sys.executable, script])
                if found.group(2):
                    argv.append(found.group(2))
                if run(argv, json.dumps(payload), env={"TMPDIR": KTMP + "/"}) == "deny":
                    return "deny"
        return "allow"

    print("\n--- hook state is private and a session id cannot leave it ---")
    ESC = tempfile.mkdtemp()
    ESC_TMP = os.path.join(ESC, "a", "b")
    os.makedirs(ESC_TMP)
    run(["bash", PROTOCOL, "mark-edit"], json.dumps({
        "session_id": "../../../escaped", "tool_name": "Write",
        "tool_input": {"file_path": "/tmp/x"}}), env={"TMPDIR": ESC_TMP})
    check("a session id with slashes and .. stays inside the state root",
          " ".join(sorted(os.listdir(ESC)) + sorted(os.listdir(os.path.join(ESC, "a")))), "a b")
    inside = [os.path.join(dp, n) for dp, dn, fn in os.walk(ESC_TMP) for n in dn + fn]
    uid_root = os.path.join(ESC_TMP, "masthead-{}".format(os.getuid()))
    check("every state path sits under the user's private root",
          all(p.startswith(uid_root) for p in inside) and bool(inside), True)
    modes = {os.path.relpath(p, ESC_TMP): oct(os.stat(p).st_mode & 0o777) for p in inside}
    check("state folders are 0700 and state files 0600",
          " ".join(sorted({m for p, m in modes.items() if os.path.isdir(os.path.join(ESC_TMP, p))}) +
                   sorted({m for p, m in modes.items() if os.path.isfile(os.path.join(ESC_TMP, p))})),
          "0o700 0o600")
    shutil.rmtree(ESC, ignore_errors=True)
    kstate("k-hit", [("heredoc strip hook gate bypass", 8)])
    check("a search that returned something", edit_gate("k-hit"), "allow")
    kstate("k-zero", [("heredoc gate", 0)])
    check("returned nothing, tried one wording", edit_gate("k-zero"), "deny")
    kstate("k-zero2", [("heredoc gate", 0), ("irreversible awk strip", 0)])
    check("returned nothing twice, two wordings is evidence",
          edit_gate("k-zero2"), "allow")
    kstate_unrecorded("k-old")
    check("no record of what was searched allows", edit_gate("k-old"), "allow")
    kstate("k-off", [("x", 0)])
    check("the operator's search escape",
          edit_gate("k-off", {"MASTHEAD_SEARCH_GATE": "off"}), "allow")

    def stop_gate(mode, sid, agent_type=None, **extra):
        # The hook's answer to a finish: "block" when it refuses, "allow" when it lets the session end.
        payload = {"session_id": sid, "cwd": KCWD}
        if agent_type:
            payload["agent_type"] = agent_type
        payload.update(extra)
        out = kgate_raw(mode, payload).strip()
        return json.loads(out).get("decision", "allow") if out else "allow"

    # MAST-103 S4: a session that searched and got results, and saved nothing, lets both finish checks end it.
    kstate("k-s4", [("heredoc gate", 3)])
    check("MAST-103 S4: a session whose search returned results finishes at both gates",
          [stop_gate("gate-stop", "k-s4"), stop_gate("gate-substop", "k-s4")], ["allow", "allow"])

    # The k-cap session searches Korium once, with a hit, so its captures reach the checks below.
    kstate("k-cap", [("capture gate", 3)])

    print("\n--- a capture is filed under the name that made it ---")
    # MAST-103 S1: a session that never searched saves no memory, not even a complete decision, through any Korium save tool.
    kstate("k-s1")
    s1_memory = refused_by_wiring({"session_id": "k-s1", "cwd": KCWD,
                                   "tool_name": "mcp__korium__agent_capture",
                                   "tool_input": {"source_agent": "main", "content": "x",
                                                  "thought_type": "insight", "importance": 0.6}})
    s1_decision = refused_by_wiring({"session_id": "k-s1", "cwd": KCWD,
                                     "tool_name": "mcp__korium__agent_capture",
                                     "tool_input": {"source_agent": "main", "content": "x",
                                                    "thought_type": "decision", "importance": 0.6,
                                                    "decided_by": {"name": "sam"},
                                                    "metadata": {"replaces": "none"}}})
    s1_bulk = refused_by_wiring({"session_id": "k-s1", "cwd": KCWD,
                                 "tool_name": "mcp__korium__korium_hydrate",
                                 "tool_input": {"thoughts": [{"content": "x", "thought_type": "insight"}]}})
    check("MAST-103 S1: a session that never searched is refused a memory, a decision and a bulk save",
          [s1_memory, s1_decision, s1_bulk], ["deny", "deny", "deny"])

    # source_agent is the one field that answers who decided this.
    # MEASURED on 1434 real captures from 2026-08-20: this refuses 0 of them when
    # the name matches and 1076 when it does not, which is the separation the
    # length and importance rules could not produce as a test of who wrote it.
    def cap_gate(agent, source, extra=None):
        ti = {"source_agent": source, "content": "x",
              "thought_type": "insight", "importance": 0.6}
        if extra:
            ti.update(extra)
        p = {"session_id": "k-cap", "cwd": KCWD,
             "tool_name": "mcp__korium__agent_capture", "tool_input": ti}
        if agent:
            p["agent_name"] = agent
        return kgate("gate-capture", p)

    check("filed under another agent's name", cap_gate("zeina", "thiago"), "deny")
    check("filed under its own name", cap_gate("zeina", "zeina"), "allow")
    check("a variant of its own name", cap_gate("zeina", "zeina-validity"), "allow")
    check("re-filing with captured_by set",
          cap_gate("zeina", "thiago", {"captured_by": "zeina"}), "allow")
    check("the main session names no agent", cap_gate(None, "anything"), "allow")
    # Issue #28: the name the gate demands must pass Korium's own pattern, or
    # no capture by a Masthead agent can be saved.
    KORIUM_SOURCE_AGENT = re.compile(r"\A[a-z][a-z0-9_-]{1,63}\Z")
    # The blind reviewers save nothing to Korium, so only the agents that still save are named here.
    for name in ("reader", "diagnoser"):
        check(f"masthead:{name} files as its bare name",
              cap_gate(f"masthead:{name}", name), "allow")
        check(f"masthead:{name} filed with the colon is refused",
              cap_gate(f"masthead:{name}", f"masthead:{name}"), "deny")
        # Both refusals name a source_agent: the colon spelling reaches the
        # pattern refusal, the hyphen spelling the another-agent refusal.
        for sent, which in ((f"masthead:{name}", "pattern"),
                            (f"masthead-{name}", "another-agent")):
            out = kgate_raw("gate-capture", {
                "session_id": "k-cap", "cwd": KCWD, "agent_name": f"masthead:{name}",
                "tool_name": "mcp__korium__agent_capture",
                "tool_input": {"source_agent": sent}})
            demanded = re.findall(r"as source_agent '([^']*)'", out)
            check(f"masthead:{name}: the {which} refusal demands a name Korium takes",
                  str(bool(demanded) and all(KORIUM_SOURCE_AGENT.match(d) for d in demanded)),
                  "True")
    check("the masthead- spelling is not the agent's name",
          cap_gate("masthead:reader", "masthead-reader"), "deny")

    # MAST-103 S6: each blind reviewer's capture is refused even in a searched session, and its finish is let end
    # even in a session that never searched and never saved, and so is a reader that reviewer started.
    S6_RUNS = tempfile.mkdtemp(prefix="s6-runs-")
    s6 = []
    for name in ("verifier", "adjudicator", "security-reviewer", "architecture-reviewer", "database-designer"):
        capture = kgate("gate-capture", {"session_id": "k-cap", "cwd": KCWD,
                                         "agent_type": f"masthead:{name}",
                                         "tool_name": "mcp__korium__agent_capture",
                                         "tool_input": {"source_agent": name, "content": "x",
                                                        "thought_type": "insight", "importance": 0.6}})
        kstate(f"k-s6-{name}")
        finish = stop_gate("gate-substop", f"k-s6-{name}", f"masthead:{name}")
        # The reviewer's run and the reader it started, kept as Claude Code keeps a helper's run.
        transcript = os.path.join(S6_RUNS, name + ".jsonl")
        runs = os.path.join(S6_RUNS, name, "subagents")
        os.makedirs(runs, exist_ok=True)
        reviewer_id, reader_id = "rev-" + name, "reader-" + name
        with open(os.path.join(runs, "agent-" + reviewer_id + ".meta.json"), "w") as fh:
            json.dump({"agentType": "masthead:" + name}, fh)
        with open(os.path.join(runs, "agent-" + reader_id + ".meta.json"), "w") as fh:
            json.dump({"agentType": "masthead:reader", "parentAgentId": reviewer_id}, fh)
        reader_finish = stop_gate("gate-substop", f"k-s6-{name}", "masthead:reader",
                                  agent_id=reader_id, transcript_path=transcript)
        s6.append((capture, finish, reader_finish))
    check("MAST-103 S6: each blind reviewer's capture is refused, and its finish and its reader's finish are let end",
          s6, [("deny", "allow", "allow")] * 5)

    print("\n--- a capture is short enough to be one memory ---")
    # Issue #63: a 7,339 character verdict took 12.5 seconds to embed and blocked
    # the account's drain for two hours.
    def sized_raw(content, agent=None, env=None, extra=None):
        ti = {"source_agent": agent or "main", "content": content,
              "thought_type": "insight", "importance": 0.6}
        ti.update(extra or {})
        p = {"session_id": "k-cap", "cwd": KCWD,
             "tool_name": "mcp__korium__agent_capture", "tool_input": ti}
        if agent:
            p["agent_name"] = agent
        return kgate_raw("gate-capture", p, env)

    for who in (None, "reader"):
        label = who or "main session"
        check(f"{label}: 2,000 characters goes through",
              str("deny" in sized_raw("x" * 2000, who)), "False")
        out = sized_raw("x" * 2001, who)
        check(f"{label}: 2,001 characters is refused", str("deny" in out), "True")
        check(f"{label}: the 7,339 character verdict is refused",
              str("deny" in sized_raw("x" * 7339, who)), "True")
    check("characters are counted, not bytes",
          str("deny" in sized_raw("é" * 2000)), "False")
    check("a long decision is refused for its length even when complete",
          str("Split" in sized_raw("x" * 2001, extra={
              "thought_type": "decision", "decided_by": {"name": "sam"},
              "metadata": {"replaces": "none"}})), "True")
    check("content that is not text is left to Korium",
          str("deny" in sized_raw(["x"] * 3000)), "False")

    # With no jq the hook reads no field, so the length rule must count another way.
    # Every tool on this machine but jq, since a machine without jq still has tr and grep.
    NO_JQ = tempfile.mkdtemp(prefix="capture-no-jq-")
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            target = os.path.join(NO_JQ, name)
            source = os.path.join(folder, name)
            if name != "jq" and not os.path.lexists(target) and \
                    os.path.isfile(source) and os.access(source, os.X_OK):
                os.symlink(source, target)
    no_jq = {"PATH": NO_JQ}
    out = sized_raw("x" * 2001, "reader", no_jq)
    check("no jq: 2,001 characters is refused", str("deny" in out), "True")
    check("no jq: the refusal is one JSON answer Claude Code can read",
          str(out.count("permissionDecisionReason") == 1
              and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"
              if out else False), "True")
    check("no jq: 2,000 characters goes through",
          str("deny" in sized_raw("x" * 2000, "reader", no_jq)), "False")
    check("no jq: characters are counted, not bytes",
          str("deny" in sized_raw("é" * 2000, "reader", no_jq)), "False")
    check("no jq: content that is not text is left to Korium",
          str("deny" in sized_raw(["x"] * 3000, "reader", no_jq)), "False")

    print("\n--- no jq: the stop gates and the capture reports still speak (XYZ-37) ---")
    # Without jq these printed nothing, so a session ended with no capture and a refused capture went unreported.
    check("no jq: the stub PATH really has no jq",
          str(os.path.exists(os.path.join(NO_JQ, "jq"))), "False")
    nojq_state = tempfile.mkdtemp(prefix="stop-no-jq-")
    nojq_env = dict(os.environ, PATH=NO_JQ, TMPDIR=nojq_state)
    nojq_env.pop("CLAUDE_PROJECT_DIR", None)
    nojq_env.pop("CLAUDE_PLUGIN_DATA", None)

    def protocol_raw(mode, payload):
        return subprocess.run(["bash", PROTOCOL, mode], input=json.dumps(payload),
                              capture_output=True, text=True, check=False,
                              env=nojq_env).stdout.strip()

    def stop_decision(out):
        try:
            return json.loads(out).get("decision") or "unparseable"
        except ValueError:
            return "allow" if not out else "unparseable: " + out[:70]

    def capture_response(body):
        return [{"type": "text", "text": json.dumps(body)}]

    for mode in ("gate-stop", "gate-substop"):
        sid = "nojq-" + mode
        first = protocol_raw(mode, {"session_id": sid})
        check(f"no jq: {mode} refuses a session that captured nothing", stop_decision(first), "block")
        check(f"no jq: {mode} then lets the session end",
              stop_decision(protocol_raw(mode, {"session_id": sid})), "allow")

    protocol_raw("mark-capture", {"session_id": "nojq-stored", "tool_name": "mcp__korium__agent_capture",
                                  "tool_response": capture_response({"thought_id": "t-1"})})
    check("no jq: a stored capture is read, so the stop gate stands aside",
          stop_decision(protocol_raw("gate-stop", {"session_id": "nojq-stored"})), "allow")

    rejected = protocol_raw("mark-capture", {
        "session_id": "nojq-rejected", "tool_name": "mcp__korium__agent_capture",
        "tool_response": capture_response({"status": "rejected", "reason": "too long"})})
    check("no jq: a rejected capture is reported", stop_decision(rejected), "block")

    quota = protocol_raw("mark-capture", {
        "session_id": "nojq-quota", "tool_name": "mcp__korium__agent_capture",
        "tool_response": capture_response({"status": "rejected", "class": "quota"})})
    check("no jq: and the stop gate then stands aside, since it cannot capture",
          stop_decision(protocol_raw("gate-stop", {"session_id": "nojq-quota"})), "allow")

    protocol_raw("mark-search", {"session_id": "nojq-search", "tool_name": "mcp__korium__agent_search",
                                 "tool_input": {"query": "stop gate"},
                                 "tool_response": capture_response({"result_count": 3})})
    edit = protocol_raw("gate-edit", {"session_id": "nojq-search", "tool_name": "Edit"})
    check("no jq: a search that found something lets the first edit through", edit, "")

    print("\n--- a decision names who decided and what it replaces ---")
    # Issue #57: Korium answers what is adopted only when a decision says who
    # ruled and which earlier rulings stop being live.
    DECIDER = {"decided_by": {"actor": "sam"}}
    REPLACES_NONE = {"metadata": {"replaces": "none"}}
    SUPERSEDES = {"relations": [{"target_id": "abc", "relation_type": "supersedes"}]}

    def decision_raw(agent, extra, env=None):
        ti = {"source_agent": agent or "main", "content": "x",
              "thought_type": "decision", "importance": 0.6}
        ti.update(extra)
        p = {"session_id": "k-cap", "cwd": KCWD,
             "tool_name": "mcp__korium__agent_capture", "tool_input": ti}
        if agent:
            p["agent_name"] = agent
        return kgate_raw("gate-capture", p, env)

    def decision(agent, extra, env=None):
        return "deny" if "deny" in decision_raw(agent, extra, env) else "allow"

    # Any session or agent: the main session names no acting agent.
    for who in (None, "reader"):
        label = who or "main session"
        for name, sent in (("no decided_by", {}),
                           ("an empty decided_by", {"decided_by": {}}),
                           ("a null decided_by", {"decided_by": None}),
                           ("no decided_by, with replaces none", REPLACES_NONE),
                           ("no decided_by, with a supersedes link", SUPERSEDES)):
            out = decision_raw(who, sent)
            check(f"{label}: {name} is refused", str("deny" in out), "True")
        for name, sent in (("no word on what it replaces", {}),
                           ("metadata without replaces", {"metadata": {"topic": "x"}}),
                           ("replaces set to something else", {"metadata": {"replaces": "maybe"}}),
                           ("metadata that is not an object", {"metadata": "none"}),
                           ("no relations in the list", {"relations": []}),
                           ("relations that are not a list", {"relations": "supersedes"}),
                           ("a link of another type",
                            {"relations": [{"target_id": "abc", "relation_type": "supports"}]})):
            out = decision_raw(who, {**DECIDER, **sent})
            check(f"{label}: {name} is refused", str("deny" in out), "True")
        for name, sent in (("replaces none", REPLACES_NONE),
                           ("one supersedes link", SUPERSEDES),
                           ("several supersedes links",
                            {"relations": [{"target_id": t, "relation_type": "supersedes"}
                                           for t in ("abc", "def")]}),
                           ("a supersedes link among others",
                            {"relations": [{"target_id": "abc", "relation_type": "supports"},
                                           {"target_id": "def", "relation_type": "supersedes"}]})):
            if who is None and name == "one supersedes link":
                # MAST-103 S3: the decision with a supersedes link goes through with jq and with no jq.
                check("MAST-103 S3: a decider and one supersedes link goes through, with jq and without",
                      [decision(None, {**DECIDER, **sent}), decision(None, {**DECIDER, **sent}, no_jq)],
                      ["allow", "allow"])
            else:
                check(f"{label}: a decider and {name} goes through",
                      decision(who, {**DECIDER, **sent}), "allow")

    # Only a decision is asked: every other type behaves as it did.
    for kind in ("preference", "lesson", "rejection", "drift", "correction", "insight",
                 "reflection", "handoff", "pattern", "seed"):
        check(f"MAST-103 S2: a {kind} needs no decider",
              kgate("gate-capture", {"session_id": "k-cap", "cwd": KCWD,
                                     "tool_name": "mcp__korium__agent_capture",
                                     "tool_input": {"source_agent": "x", "thought_type": kind}}),
              "allow")
        check(f"a {kind} under another name is still refused",
              kgate("gate-capture", {"session_id": "k-cap", "cwd": KCWD, "agent_name": "zeina",
                                     "tool_name": "mcp__korium__agent_capture",
                                     "tool_input": {"source_agent": "thiago", "thought_type": kind}}),
              "deny")
    # The name rule still holds for a complete decision.
    check("a complete decision under another name is refused",
          cap_gate("zeina", "thiago", {"thought_type": "decision", **DECIDER, **REPLACES_NONE}),
          "deny")
    check("a complete decision re-filed with captured_by goes through",
          cap_gate("zeina", "thiago", {"thought_type": "decision", "captured_by": "zeina",
                                       **DECIDER, **REPLACES_NONE}), "allow")
    check("captured_by does not excuse a decision with no decider",
          cap_gate("zeina", "thiago", {"thought_type": "decision", "captured_by": "zeina"}),
          "deny")
    for value in ("off", "0", "false", "no"):
        check(f"MASTHEAD_CAPTURE_GATE={value}: a bare decision goes through",
              decision(None, {}, {"MASTHEAD_CAPTURE_GATE": value}), "allow")

    print("\n--- the brief checks answer together, in one decision ---")
    # agent-brief-gates.sh runs the one brief check, the model option and the
    # dispatch record on every dispatch and joins what they say, so a brief with
    # two problems hears about both at once.
    FAN_TMP = tempfile.mkdtemp()
    FAN_CWD = tempfile.mkdtemp()
    FAN_USER = tempfile.mkdtemp()

    def fan_out(prompt, hook=BRIEF_GATES, subagent="general-purpose", raw=None,
                model="haiku", path=None):
        # model haiku by default, so model-choice-gate stays out of the cases
        # that are about the other checks; model=None leaves it unset.
        payload = raw
        if payload is None:
            tool_input = {"prompt": prompt, "subagent_type": subagent,
                          "name": "fan-out-case"}
            if model:
                tool_input["model"] = model
            payload = json.dumps({
                "session_id": "brief-fan", "cwd": FAN_CWD, "tool_name": "Agent",
                "tool_input": tool_input})
        env = dict(os.environ, TMPDIR=FAN_TMP + "/", CLAUDE_CONFIG_DIR=FAN_USER)
        env.pop("CLAUDE_PROJECT_DIR", None)
        if path:
            env["PATH"] = path
        return subprocess.run(["bash", hook], input=payload, capture_output=True,
                              text=True, check=False, env=env).stdout.strip()

    def reason_of(out):
        try:
            return json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
        except Exception:
            return "unparseable: " + out[:70]

    # A verifier brief with no claims list, sent with model opus on the call and
    # no Model-choice line: the one brief check and the model option both refuse.
    TWO_PROBLEMS = "Verify this diff and report what you find."
    out = fan_out(TWO_PROBLEMS, subagent="verifier", model="opus")
    reason = reason_of(out)
    check("a brief with two problems is refused once",
          out.count('"hookSpecificOutput"'), 1)
    check("and the one decision parses", reason.startswith("unparseable"), False)
    one = reason_of(fan_out(TWO_PROBLEMS, subagent="verifier"))
    check("the same brief on haiku is one refusal",
          "] gate-verify-brief\n" in one and "refused by 1 of the 5 brief checks" in one, True)
    check("the record-only check never appears as a refusal",
          "dispatch-record-gate" in reason, False)
    record = os.path.join(FAN_CWD, ".claude", "state", "dispatches.tsv")
    refused_rows = [r.split("\t") for r in open(record).read().splitlines()[1:]]
    check("and a refused dispatch is recorded as refused, so it never counts as a round",
          all(r[5] == "refused" for r in refused_rows) and len(refused_rows) == 2, True)
    # The removed checks stay removed: a build brief with no Korium line, no
    # evidence plan and an unowned impossibility goes through on haiku.
    check("a build brief is not screened for a Korium line, evidence or an impossibility",
          fan_out("Fix the crash in the parser. This cannot be done any other way."), "")

    CLEAN = ("read_only: true\n"
             "List every hook file that carries a shebang.")
    check("a brief with nothing wrong is allowed", fan_out(CLEAN), "")
    check("empty stdin allows", fan_out(None, raw=""), "")

    # NO JQ. A PATH holding every tool on this one but jq: the brief
    # check must refuse the same brief it refuses with jq, not let it through.
    FAN_NO_JQ = tempfile.mkdtemp(prefix="brief-no-jq-")
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            target = os.path.join(FAN_NO_JQ, name)
            source = os.path.join(folder, name)
            if name != "jq" and not os.path.lexists(target) and \
                    os.path.isfile(source) and os.access(source, os.X_OK):
                os.symlink(source, target)
    check("no jq: the stub PATH really has no jq",
          subprocess.run(["bash", "-c", "command -v jq"], env={"PATH": FAN_NO_JQ},
                         capture_output=True).returncode != 0, True)
    nojq_out = fan_out(TWO_PROBLEMS, subagent="verifier", path=FAN_NO_JQ)
    check("no jq: a verifier brief with no claims list is refused",
          '"deny"' in nojq_out, True)
    check("no jq: a namespaced verifier with no claims is refused too",
          '"deny"' in fan_out(TWO_PROBLEMS, subagent="masthead:verifier", path=FAN_NO_JQ), True)
    nojq_claims = ("Verify git diff abc123..def456.\n\nClaims:\n"
                   "- the refusal sentence names the month\n")
    # S5: the verifier's own file sets Haiku, so a brief with no model and no
    # Model-choice line goes through the model option and the brief check.
    check("XYZ-93 S5: a verifier brief with its claims and no model goes through",
          fan_out(nojq_claims, subagent="verifier", model=None, path=FAN_NO_JQ), "")
    check("no jq: a brief with nothing wrong is allowed", fan_out(CLEAN, path=FAN_NO_JQ), "")
    check("no jq: an Opus dispatch with no Model-choice line is refused, as with jq",
          '"deny"' in fan_out(CLEAN, model="opus", path=FAN_NO_JQ), True)
    # A python3 that is found but cannot run reads nothing, so the brief must be refused, not sent.
    BROKEN_BIN = tempfile.mkdtemp(prefix="brief-broken-python-")
    with open(os.path.join(BROKEN_BIN, "python3"), "w") as fh:
        fh.write("#!/bin/sh\nexit 1\n")
    os.chmod(os.path.join(BROKEN_BIN, "python3"), 0o755)
    check("no jq, broken python3: a verifier brief with no claims list is refused",
          '"deny"' in fan_out(TWO_PROBLEMS, subagent="verifier",
                              path=BROKEN_BIN + os.pathsep + FAN_NO_JQ), True)
    shutil.rmtree(BROKEN_BIN, ignore_errors=True)
    # A Latin-1 locale and a brief with an arrow in it: the refusal still reaches Claude Code.
    latin_env_out = subprocess.run(
        ["bash", BRIEF_GATES], capture_output=True, check=False,
        input=json.dumps({"session_id": "brief-fan", "cwd": FAN_CWD, "tool_name": "Agent",
                          "tool_input": {"prompt": "Verify this diff → report.",
                                         "subagent_type": "verifier", "model": "haiku",
                                         "name": "fan-out-case"}}).encode(),
        env=dict(os.environ, PATH=FAN_NO_JQ, TMPDIR=FAN_TMP + "/", CLAUDE_CONFIG_DIR=FAN_USER,
                 LANG="en_US.ISO8859-1", LC_ALL="en_US.ISO8859-1")).stdout
    check("no jq, Latin-1 locale: a verifier brief with an arrow and no claims is refused",
          b'"deny"' in latin_env_out, True)
    shutil.rmtree(FAN_NO_JQ, ignore_errors=True)

    # A CHECK THAT CANNOT RUN IS A REFUSAL. The fan-out copied somewhere with
    # no checks beside it must say so rather than allow everything.
    lonely = tempfile.mkdtemp()
    shutil.copy2(BRIEF_GATES, os.path.join(lonely, "agent-brief-gates.sh"))
    lonely_reason = reason_of(fan_out(CLEAN, hook=os.path.join(lonely, "agent-brief-gates.sh")))
    check("a missing check file is refused, not skipped",
          "could not be run at all" in lonely_reason, True)
    check("and every missing check is named",
          "refused by 5 of the 5 brief checks" in lonely_reason, True)
    for tree in (lonely, FAN_TMP, FAN_CWD, FAN_USER, KTMP, KCWD, stop_tmp, stop_cwd, S6_RUNS):
        shutil.rmtree(tree, ignore_errors=True)

    print("\n--- every hook in hooks.json runs through run.sh and names a file that is here ---")
    wiring = json.load(open(os.path.join(HOOKS, "hooks.json")))["hooks"]
    commands = [hook["command"] for groups in wiring.values() for group in groups for hook in group["hooks"]]
    print("      {} entries".format(len(commands)))
    bad = []
    for command in commands:
        found = re.search(r'run\.sh" ([A-Za-z0-9_.-]+\.(?:py|sh))', command)
        if not found or not os.path.isfile(os.path.join(HOOKS, found.group(1))):
            bad.append(command[-50:])
    # The fence and issue-edit wirings, as (event, tool, command). A tool is wired
    # when an entry's matcher matches its name and one of its hooks ends with the command.
    WIRINGS = [
        ("PreToolUse", "Write", "review-write-fence.py"),
        ("PreToolUse", "Edit", "review-write-fence.py"),
        ("PreToolUse", "MultiEdit", "review-write-fence.py"),
        ("PreToolUse", "NotebookEdit", "review-write-fence.py"),
        ("PreToolUse", "mcp__Linear__save_issue", "issue-edit-gate.py"),
        ("PreToolUse", "mcp__claude_ai_GitHub__issue_write", "issue-edit-gate.py"),
        ("PostToolUse", "mcp__Linear__get_issue", "issue-edit-gate.py record"),
        ("PostToolUse", "mcp__Linear__save_issue", "issue-edit-gate.py record"),
        ("PostToolUse", "mcp__claude_ai_GitHub__issue_read", "issue-edit-gate.py record"),
    ]
    for event, tool, hook_command in WIRINGS:
        if not any(re.fullmatch(entry.get("matcher", ""), tool)
                   and any(h.get("command", "").endswith(hook_command) for h in entry.get("hooks", []))
                   for entry in wiring.get(event, [])):
            bad.append("{} {} {}".format(event, tool, hook_command))
    check("every entry names a hook file that is installed", "; ".join(bad) or "all present", "all present")

    print("")
    if failures:
        print("{} of the cases are wrong:".format(len(failures)))
        for label in failures:
            print("  " + label)
        return 1
    print("every case correct")
    return 0


if __name__ == "__main__":
    sys.exit(main())
