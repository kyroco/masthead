#!/usr/bin/env python3
"""Lead gate (MAST-94): an issue lead hands the code and the tests to builders and writes only a small change itself.

lead (UserPromptSubmit, and PreToolUse Skill): a prompt that opens with /work-on (or /masthead:work-on), or a
Skill call for work-on, makes the session, or the agent that made the call, an issue lead.

sent (PostToolUse Agent): a builder the lead sent is recorded with the files its brief's Files: lines name.

write (PreToolUse Write|Edit|MultiEdit|NotebookEdit): the lead's own write to a code or test file in its
checkout passes only when
- a builder was sent for that file, so the lead is fixing a builder's piece (scenario 4); or
- the lead's own changes, with no builder, stay one file and at most SMALL_LINES lines in all (scenario 7).
Documents, the checkout's state folder and files outside the checkout pass. Masthead's helpers are judged by
their own fences, the builder's in helper-gate.py. A write made through the shell is out of this gate's sight.
"""
import difflib
import importlib.util
import json
import os
import re
import sys

from project_fact import checkout_top, private_dir, private_open, safe_session, state_dir

HERE = os.path.dirname(os.path.abspath(__file__))
SMALL_LINES = 10
DOCUMENTS = (".md", ".markdown", ".mdx", ".rst", ".txt", ".adoc")
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
WORK_ON = re.compile(r"^\s*/(?:masthead:)?work-on(?:\s|$)")

_spec = importlib.util.spec_from_file_location("helper_gate", os.path.join(HERE, "helper-gate.py"))
helper_gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(helper_gate)


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": "lead-gate: " + reason}}))
    sys.exit(0)


def folder(data, make=True):
    """This lead's own record folder: one per session, and one per agent that ran /work-on inside it."""
    who = safe_session(data.get("agent_id") or "main")
    if not make:
        from project_fact import state_root
        root = state_root()
        path = os.path.join(root, "claude-lead", safe_session(data.get("session_id")), who) if root else None
        return path if path and os.path.isdir(path) else None
    return private_dir("claude-lead", safe_session(data.get("session_id")), who)


def is_lead(data):
    path = folder(data, make=False)
    return bool(path and os.path.isfile(os.path.join(path, "lead")))


def lead(data):
    prompt = data.get("prompt")
    skill = str((data.get("tool_input") or {}).get("skill") or "") if data.get("tool_name") == "Skill" else ""
    if not (isinstance(prompt, str) and WORK_ON.match(prompt)) and skill.split(":")[-1] != "work-on":
        return
    path = folder(data)
    if path:
        with private_open(os.path.join(path, "lead")) as f:
            f.write("lead\n")


def sent(data):
    tool_input = data.get("tool_input") or {}
    if data.get("tool_name") != "Agent" or helper_gate.helper(tool_input.get("subagent_type")) != "builder":
        return
    if not is_lead(data):
        return
    names = helper_gate.named_files(tool_input.get("prompt"))
    path = folder(data)
    if path and names:
        with private_open(os.path.join(path, "sent"), append=True) as f:
            for name in names:
                f.write(helper_gate.real(name, data.get("cwd")) + "\n")


def changed_lines(tool, tool_input, path):
    """How many lines this call adds or removes."""
    def diff(old, new):
        return sum(1 for line in difflib.ndiff(str(old or "").splitlines(), str(new or "").splitlines())
                   if line[:1] in "+-")
    if tool == "Edit":
        return diff(tool_input.get("old_string"), tool_input.get("new_string"))
    if tool == "MultiEdit":
        return sum(diff(e.get("old_string"), e.get("new_string")) for e in tool_input.get("edits") or [])
    if tool == "Write":
        try:
            with open(path, encoding="utf-8") as f:
                old = f.read()
        except OSError:
            old = ""
        return diff(old, tool_input.get("content"))
    return SMALL_LINES + 1  # a notebook cell: a builder's job


def in_scope(path):
    """The checkout a code or test file is in, or None for a document, a state file or a file outside one."""
    if path.lower().endswith(DOCUMENTS):
        return None
    start = os.path.dirname(path)
    while start and not os.path.isdir(start):
        start = os.path.dirname(start)
    top = checkout_top(start or "/")
    if not os.path.exists(os.path.join(top, ".git")):
        return None
    rel = os.path.relpath(path, top)
    if rel.startswith(".." + os.sep) or rel.split(os.sep)[0] == ".git":
        return None
    if (rel + os.sep).startswith(state_dir(top).rstrip("/") + os.sep):
        return None
    return top


def write(data):
    tool = data.get("tool_name")
    if tool not in WRITE_TOOLS or helper_gate.caller(data):
        return
    if os.environ.get("MASTHEAD_LEAD_GATE", "").lower() in ("off", "0", "false", "no"):
        return
    if not is_lead(data):
        return
    tool_input = data.get("tool_input") or {}
    raw = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    if not raw:
        return
    path = helper_gate.real(raw, data.get("cwd"))
    if not in_scope(path):
        return
    record = folder(data)
    sent_path = os.path.join(record, "sent")
    if os.path.isfile(sent_path):
        with open(sent_path, encoding="utf-8") as f:
            if path in {line.strip() for line in f}:
                return
    own_path = os.path.join(record, "own.json")
    own = {}
    if os.path.isfile(own_path):
        with open(own_path, encoding="utf-8") as f:
            own = json.load(f)
    lines = changed_lines(tool, tool_input, path)
    others = [p for p in own if p != path]
    total = sum(own.values()) + lines
    if others or total > SMALL_LINES:
        where = f"a second file ({os.path.basename(others[0])} already)" if others else \
            f"{total} lines in all, over the {SMALL_LINES} a lead writes itself"
        deny(f"you are the issue lead, and this write to {raw} would make your own change {where}. Hand the "
             "code and its tests to builders: cut the work into pieces and send each to masthead:builder with "
             "a brief whose lines open Files: (the files it may change), Done: (the test that passes when it "
             "is done), Rules: (the repository's rules for those files) and Leave alone: (what it must not "
             "touch). Send pieces that share no file at the same time. Once a builder has been sent for a "
             "file, you may fix what it wrote there.")
    own[path] = own.get(path, 0) + lines
    with private_open(own_path) as f:
        json.dump(own, f)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if not isinstance(data, dict):
        return
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        {"lead": lead, "sent": sent, "write": write}.get(mode, lambda d: None)(data)
    except SystemExit:
        raise
    except Exception as err:
        if mode == "write" and is_lead(data):
            deny(f"the check failed ({type(err).__name__}: {err}), so the write is refused.")


if __name__ == "__main__":
    main()
