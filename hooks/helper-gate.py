#!/usr/bin/env python3
"""Helper gate: what Masthead's helpers may start, and what the builder may change.

dispatch (PreToolUse Agent, from agent-brief-gates.sh):
- From inside one of Masthead's helpers, only the reader may be started, on Haiku at high effort, in the same
  checkout. Any other agent is refused, so a helper cannot get around its own limits through another agent.
- A builder is started on Haiku at high effort, in the worker's own checkout, by a brief with a Files: line
  naming the files it may change, and Done:, Rules: and Leave alone: lines.

reader (PreToolUse on the web and Korium tools): a reader a helper started uses no tool that helper may not
use, so a blind reviewer's reader never searches memory or the web. A reader the session itself started passes.

write (PreToolUse Write|Edit|MultiEdit|NotebookEdit): the builder changes only the files its brief's Files:
lines name, read from its own first message. Its shell is fenced by shell-read-only.py, so it commits,
pushes and writes nothing there.

may-save (run by engram-protocol.sh gate-capture and gate-substop, read only): exits 1 when the caller saves
nothing to Korium, so its save is refused and its finish is not held: a blind reviewer, a database designer
whose brief opens Review:, or a reader one of them started. Exits 0 otherwise and prints nothing.

Claude Code keeps each helper's run beside the session's transcript, in subagents/agent-<id>.jsonl, with
agent-<id>.meta.json holding its type and the id of the helper that started it (parentAgentId). A helper
finds its brief and its starter there. Fails closed for a helper whose run cannot be read.
"""
import json
import os
import re
import sys

HELPERS = ("verifier", "security-reviewer", "architecture-reviewer", "adjudicator", "diagnoser", "reader",
           "database-designer", "builder")
READER, BUILDER, DESIGNER = "reader", "builder", "database-designer"
# The blind reviewers: they judge a change from the code alone and save nothing to Korium (MAST-103 S6).
BLIND = ("verifier", "security-reviewer", "architecture-reviewer", "adjudicator")
AGENTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "agents")
FILES_LINE = re.compile(r"^\s*(?:[-*]\s*)?files:\s*(.*)$", re.IGNORECASE)
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
# The parts of a builder brief after its Files: line (S1): what done is, the rules, what to leave alone.
BRIEF_PARTS = ("Done", "Rules", "Leave alone")


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": "helper-gate: " + reason}}))
    sys.exit(0)


def helper(name):
    """The Masthead helper an agent name is (plain, or masthead:...:<name>), or None."""
    name = str(name or "")
    if not name:
        return None
    parts = name[len("masthead:"):].split(":") if name.startswith("masthead:") else [name]
    for part in reversed(parts):
        if part in HELPERS:
            return part
    return None


def caller(data):
    for field in ("agent_type", "agent_name"):
        found = helper(data.get(field))
        if found:
            return found
    return None


def run_folder(data):
    """The folder where Claude Code keeps this session's helper runs."""
    transcript = os.path.expanduser(str(data.get("transcript_path") or ""))
    if not transcript:
        return None
    folder = os.path.dirname(transcript)
    if os.path.basename(folder) != "subagents":
        folder = os.path.join(os.path.splitext(transcript)[0], "subagents")
    return folder


def run_file(data, suffix, agent_id=None):
    """A helper's run file (agent-<id><suffix>), this helper's own by default, or None."""
    agent_id = str(agent_id or data.get("agent_id") or "")
    agent_id = agent_id[len("agent-"):] if agent_id.startswith("agent-") else agent_id
    folder = run_folder(data)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", agent_id) or not folder:
        return None
    path = os.path.join(folder, "agent-" + agent_id + suffix)
    return path if os.path.isfile(path) else None


def meta(data, agent_id=None):
    """A helper's meta file: its type and the helper that started it (parentAgentId), or None."""
    path = run_file(data, ".meta.json", agent_id)
    if not path:
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def brief(data, agent_id=None):
    """A helper's first message, the brief it was started with, and the folder it was started in; this
    helper's own by default."""
    path = run_file(data, ".jsonl", agent_id)
    if not path:
        return None, None
    with open(path, encoding="utf-8") as f:
        for line in f:
            entry = json.loads(line)
            if entry.get("type") != "user":
                continue
            content = (entry.get("message") or {}).get("content")
            if isinstance(content, list):
                content = "\n".join(p.get("text", "") for p in content if isinstance(p, dict))
            return str(content or ""), entry.get("cwd")
    return None, None


def brief_line(text, opener):
    """True when the brief has a line that opens with `opener` (a list mark before it is fine) and says more."""
    pattern = re.compile(r"^\s*(?:[-*]\s*)?" + re.escape(opener) + r"\s*:\s*\S", re.IGNORECASE)
    return any(pattern.match(line) for line in str(text or "").splitlines())


def named_files(text):
    """The names on the brief's Files: lines, without the quotes, brackets and sentence marks around them."""
    names = []
    for line in str(text or "").splitlines():
        match = FILES_LINE.match(line)
        if match:
            for word in re.split(r"[,;\s]+", match.group(1)):
                name = word.rstrip(".:;").strip("`'\"()[]").rstrip(".:;")
                if name:
                    names.append(name)
    return names


def real(path, cwd):
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        path = os.path.join(cwd or os.getcwd(), path)
    return os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))


def starter_run(data, refuse=deny):
    """The Masthead helper that started this reader, through any readers between, and its agent id, or
    (None, None) when the session or an agent that is not a Masthead helper started it. An unreadable run
    goes to refuse."""
    info = meta(data)
    if info is None:
        refuse("this reader's run could not be read, so which agent started it is unknown, and its call is "
               "refused rather than let past a helper's limits.")
    seen = set()
    while info.get("parentAgentId") and info["parentAgentId"] not in seen:
        parent_id = info["parentAgentId"]
        seen.add(parent_id)
        parent = meta(data, parent_id)
        if parent is None:
            refuse("the run of the agent that started this reader could not be read, so its limits are "
                   "unknown, and this call is refused.")
        found = helper(parent.get("agentType"))
        if found != READER:
            return found, parent_id
        info = parent
    return None, None


def starter(data):
    return starter_run(data)[0]


def sent_to_review(data, agent_id=None):
    """True when a database designer's brief opens Review: (after any Model-choice line). The first line
    that is not blank and not a Model-choice line is the one read."""
    text, _ = brief(data, agent_id)
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.lower().startswith("model-choice:"):
            continue
        return line.lower().startswith("review:")
    return False


def saves_nothing(data):
    """True when the caller saves nothing to Korium: a blind reviewer, a designer sent to review, or a reader
    one of them started. A run that cannot be read counts as one that may save."""
    def unreadable(reason):
        raise LookupError(reason)

    try:
        who, agent_id = caller(data), None
        if who == READER:
            who, agent_id = starter_run(data, unreadable)
        if who in BLIND:
            return True
        return who == DESIGNER and sent_to_review(data, agent_id)
    except Exception:
        return False


def agent_tools(name):
    """The tools and the denied tools of a Masthead agent, from its settings block."""
    with open(os.path.join(AGENTS_DIR, name + ".md"), encoding="utf-8") as f:
        lines = f.read().split("\n")
    block = lines[1:lines.index("---", 1)]
    out = {}
    for line in block:
        key, _, value = line.partition(":")
        if key in ("tools", "disallowedTools"):
            out[key] = [t.strip() for t in value.split(",") if t.strip()]
    return out.get("tools", []), out.get("disallowedTools", [])


def holds(entries, tool):
    return any(tool == e or tool.startswith(e + "__") for e in entries)


def dispatch(data):
    tool_input = data.get("tool_input") or {}
    if data.get("tool_name") != "Agent":
        return
    wanted = helper(tool_input.get("subagent_type"))
    model = str(tool_input.get("model") or "").lower()
    effort = str(tool_input.get("effort") or "").lower()
    on_haiku_high = (not model or "haiku" in model) and effort in ("", "high")
    who = caller(data)
    if who:
        if wanted != READER or not str(tool_input.get("subagent_type")).startswith("masthead:"):
            deny(f"the {who} may start only the reader (masthead:reader), and this call starts "
                 f"{tool_input.get('subagent_type') or 'an agent with no type'}. Give the reader the reading, "
                 "search, test run or log you need, or do it yourself.")
        if not on_haiku_high or tool_input.get("isolation"):
            deny(f"a reader the {who} starts runs on Haiku at high effort in the same checkout: send it with no "
                 "model, effort or isolation, so the reader's own settings hold.")
    if wanted == BUILDER:
        if not on_haiku_high or tool_input.get("isolation"):
            deny("the builder runs on Haiku at high effort in your own checkout: send it with no model, effort "
                 "or isolation, so its own settings hold and you can check its work before it lands.")
        if not named_files(tool_input.get("prompt")):
            deny("a builder brief names the files the builder may change, on a line that opens Files:, such as "
                 "\"Files: lib/a.ex, test/a_test.exs\". It changes no other file. Add the line and send it again.")
        missing = [part + ":" for part in BRIEF_PARTS if not brief_line(tool_input.get("prompt"), part)]
        if missing:
            deny("a builder brief has four parts, each on a line of its own: Files: (the files it may change), "
                 "Done: (the test that passes when the piece is done), Rules: (the repository's rules each of "
                 "those files must follow) and Leave alone: (what it must not touch). This one has no "
                 + " and no ".join(missing) + " line. Add it and send it again.")


def reader(data):
    if caller(data) != READER:
        return
    started = starter(data)
    if not started:
        return
    tools, denied = agent_tools(started)
    tool = str(data.get("tool_name") or "")
    if holds(denied, tool) or not holds(tools, tool):
        deny(f"this reader was started by the {started}, which may not use {tool}, so neither may its reader. "
             "Answer from the code, the tests and the files the brief names, and say what you could not check.")


def write(data):
    if caller(data) != BUILDER or data.get("tool_name") not in WRITE_TOOLS:
        return
    tool_input = data.get("tool_input") or {}
    path = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    try:
        text, cwd = brief(data)
    except Exception:
        text, cwd = None, None
    if text is None:
        deny("the builder's brief could not be read, so the files it may change are unknown, and this write "
             "is refused. Say so in your report.")
    allowed = {real(n, cwd) for n in named_files(text)}
    if not path or real(path, data.get("cwd") or cwd) not in allowed:
        named = ", ".join(sorted(allowed)) or "none"
        deny(f"the builder changes only the files its brief names on its Files: line ({named}), "
             f"and this call writes {path or '(no path)'}. Leave it, and say in your report what it would need.")


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if not isinstance(data, dict):
        return
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "may-save":
        # Read only: exit 1 when the caller saves nothing to Korium; never a refusal of its own.
        sys.exit(1 if saves_nothing(data) else 0)
    try:
        {"dispatch": dispatch, "reader": reader, "write": write}.get(mode, lambda d: None)(data)
    except SystemExit:
        raise
    except Exception as err:
        if caller(data) or helper((data.get("tool_input") or {}).get("subagent_type")) == BUILDER:
            deny(f"the check failed ({type(err).__name__}: {err}), so the call is refused.")


if __name__ == "__main__":
    main()
