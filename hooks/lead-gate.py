#!/usr/bin/env python3
"""Lead gate (MAST-94): an issue lead hands the code and the tests to builders and writes only a small change itself.

lead (UserPromptSubmit, and PreToolUse Skill): a prompt that opens with /work-on (or /masthead:work-on) and names
an issue (#1418, KOR-12, or item), or a Skill call for work-on whose arguments do, makes the session, or the
agent that made the call, an issue lead. A /work-on that names no issue (a run, a typo) makes no lead.

done (PostToolUse Write|Edit|MultiEdit|NotebookEdit), for a builder: a write that went through is recorded for
the lead that started it (its run's parentAgentId, or the session), so only a builder's own write opens a file to
the lead.

write (PreToolUse Write|Edit|MultiEdit|NotebookEdit): the lead's own write to a code or test file in its
checkout passes only when
- a builder this lead started has written that file, so the lead is fixing a builder's piece (scenario 4),
  never writing the file before the builder does (scenario 2); or
- the lead's own changes, with no builder, stay one file and at most SMALL_LINES lines in all (scenario 7).
done, for the lead: a write that went through is added to the lead's own count, so a write another check
refused costs nothing.

A document is a path the repository's committed .claude/gate.json lists under "documents", or, with no such
list, a file whose name ends in a document suffix. Documents, the checkout's state folder and files outside the
checkout pass. Masthead's helpers are judged by their own fences, the builder's in helper-gate.py. A write made
through the shell is out of this gate's sight.
"""
import difflib
import importlib.util
import json
import os
import re
import sys

from project_fact import (GATE_FILE, checkout_top, committed_file, document_patterns, is_document,
                          private_dir, private_open, safe_session, state_dir, state_root)

HERE = os.path.dirname(os.path.abspath(__file__))
SMALL_LINES = 10
DOCUMENT_SUFFIXES = (".md", ".markdown", ".mdx", ".rst", ".adoc")
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
# What names an issue after /work-on: #1418, 1418 (a typo is worked as meant), a Linear key such as KOR-12, or
# item (the work graph, then its chapter). A second issue right after the first makes it a run, which the skill
# stops; a note after the issue is not a second issue.
ISSUE = re.compile(r"#?\d+|[A-Za-z][A-Za-z0-9]*-\d+")
WORK_ON = re.compile(r"^\s*/(?:masthead:)?work-on(?:\s+(.*))?$", re.S)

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
    session = safe_session(data.get("session_id"))
    if make:
        return private_dir("claude-lead", session, who)
    root = state_root()
    path = os.path.join(root, "claude-lead", session, who) if root else None
    return path if path and os.path.isdir(path) else None


def is_lead(data):
    path = folder(data, make=False)
    return bool(path and os.path.isfile(os.path.join(path, "lead")))


def lead(data):
    prompt = data.get("prompt")
    tool_input = data.get("tool_input") or {}
    args = None
    if isinstance(prompt, str) and WORK_ON.match(prompt):
        args = WORK_ON.match(prompt).group(1) or ""
    elif data.get("tool_name") == "Skill" and str(tool_input.get("skill") or "").split(":")[-1] == "work-on":
        args = str(tool_input.get("args") or "")
    if args is None or not one_issue(args):
        return
    path = folder(data)
    if path:
        with private_open(os.path.join(path, "lead")) as f:
            f.write("lead\n")


def one_issue(args):
    """Whether what was typed after /work-on names one issue: the first word an issue or item, and the next word
    not another issue (a list of issues is a run). Words after that are a note, whatever they hold."""
    words = [w.rstrip(",.;:") for w in args.split()]
    if not words:
        return False
    if words[0] == "item":
        return True
    return bool(ISSUE.fullmatch(words[0])) and not (len(words) > 1 and ISSUE.fullmatch(words[1]))


def built(data):
    """A builder's write went through: record the file for the lead that started the builder."""
    run = helper_gate.meta(data)
    if not run or helper_gate.helper(run.get("agentType")) != "builder":
        return
    tool_input = data.get("tool_input") or {}
    raw = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    lead_data = {"session_id": data.get("session_id"), "agent_id": run.get("parentAgentId")}
    if not raw or not is_lead(lead_data):
        return
    with private_open(os.path.join(folder(lead_data), "built"), append=True) as f:
        f.write(helper_gate.real(raw, data.get("cwd")) + "\n")


def builders_file(record, path):
    """Whether a builder this lead started has written `path`."""
    built_path = os.path.join(record, "built")
    if not os.path.isfile(built_path):
        return False
    with open(built_path, encoding="utf-8") as f:
        return path in (line.rstrip("\n") for line in f)


def changed_lines(tool, tool_input, path):
    """How many lines this call adds or removes."""
    def diff(old, new):
        return sum(1 for line in difflib.ndiff(str(old or "").splitlines(), str(new or "").splitlines())
                   if line[:1] in "+-")
    def edit(e):
        """One edit's lines, once for each place a replace_all changes."""
        times = 1
        if e.get("replace_all") and e.get("old_string"):
            try:
                with open(path, encoding="utf-8") as f:
                    times = max(1, f.read().count(str(e["old_string"])))
            except OSError:
                pass
        return diff(e.get("old_string"), e.get("new_string")) * times
    if tool == "Edit":
        return edit(tool_input)
    if tool == "MultiEdit":
        return sum(edit(e) for e in tool_input.get("edits") or [] if isinstance(e, dict))
    if tool == "Write":
        try:
            with open(path, encoding="utf-8") as f:
                old = f.read()
        except OSError:
            old = ""
        return diff(old, tool_input.get("content"))
    # A notebook cell: the lines of its new source, or one for a deleted cell.
    if tool_input.get("edit_mode") == "delete":
        return 1
    return diff("", tool_input.get("new_source"))


def is_doc(path, top):
    rel = os.path.relpath(path, top).replace(os.sep, "/")
    patterns = document_patterns(committed_file(top, "HEAD", GATE_FILE))
    if patterns is not None:
        return is_document(rel, patterns)
    return path.lower().endswith(DOCUMENT_SUFFIXES)


def in_scope(path):
    """The checkout a code or test file is in, or None for a document, a state file or a file outside one."""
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
    if is_doc(path, top):
        return None
    return top


def judged(data):
    """(path, record folder) for a lead's own write this gate counts, or None."""
    if data.get("tool_name") not in WRITE_TOOLS or helper_gate.caller(data):
        return None
    if os.environ.get("MASTHEAD_LEAD_GATE", "").lower() in ("off", "0", "false", "no"):
        return None
    if not is_lead(data):
        return None
    tool_input = data.get("tool_input") or {}
    raw = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    if not raw:
        return None
    path = helper_gate.real(raw, data.get("cwd"))
    if not in_scope(path):
        return None
    record = folder(data)
    if builders_file(record, path):
        return None
    return path, record


def own_count(record):
    own_path = os.path.join(record, "own.json")
    if os.path.isfile(own_path):
        with open(own_path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def write(data):
    found = judged(data)
    if not found:
        return
    path, record = found
    own = own_count(record)
    tool_input = data.get("tool_input") or {}
    lines = changed_lines(data.get("tool_name"), tool_input, path)
    others = [p for p in own if p != path]
    total = sum(own.values()) + lines
    if others or total > SMALL_LINES:
        raw = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        where = f"a second file ({os.path.basename(others[0])} already)" if others else \
            f"{total} lines in all, over the {SMALL_LINES} a lead writes itself"
        deny(f"you are the issue lead, and this write to {raw} would make your own change {where}. Hand the "
             "code and its tests to builders: cut the work into pieces and send each to masthead:builder with "
             "a brief whose lines open Files: (the files it may change), Done: (the test that passes when it "
             "is done), Rules: (the repository's rules for those files) and Leave alone: (what it must not "
             "touch). Send pieces that share no file and do not need each other's result at the same time; a "
             "piece that needs another's result waits for it. Once a builder has written a file, you may fix "
             "what it wrote there.")
    # Held until PostToolUse says the write went through: a Write's old text is gone by then.
    with private_open(os.path.join(record, pending_name(data))) as f:
        f.write(str(lines))


def pending_name(data):
    return "pending-" + safe_session(data.get("tool_use_id") or "call")


def done(data):
    if helper_gate.caller(data) == "builder":
        built(data)
        return
    found = judged(data)
    if not found:
        return
    path, record = found
    pending = os.path.join(record, pending_name(data))
    try:
        with open(pending, encoding="utf-8") as f:
            lines = int(f.read().strip() or 0)
        os.unlink(pending)
    except (OSError, ValueError):
        lines = changed_lines(data.get("tool_name"), data.get("tool_input") or {}, path)
    own = own_count(record)
    own[path] = own.get(path, 0) + lines
    with private_open(os.path.join(record, "own.json")) as f:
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
        {"lead": lead, "write": write, "done": done}.get(mode, lambda d: None)(data)
    except SystemExit:
        raise
    except Exception as err:
        if mode == "write" and is_lead(data):
            deny(f"the check failed ({type(err).__name__}: {err}), so the write is refused.")


if __name__ == "__main__":
    main()
