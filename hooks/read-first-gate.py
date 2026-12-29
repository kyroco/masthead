#!/usr/bin/env python3
"""PreToolUse gate on Bash: a worker on a Linear issue makes no commit until it has read what it is building from
and shown it on the issue.

It reads the session's own transcript, and only when the command commits. Before the commit runs, the transcript
must show, for the issue /work-on was started with:

- the Linear project's description (`content`), the issue's description and its comments, each asked for whole,
  with no limit, offset or grep;
- the repository's test document (the TEST_DOC setting), when it names one: every line of it printed;
- after all of those, a comment whose first line is "Read before building".

A session no /work-on started, or one on a GitHub issue, is not checked. It proves the text was asked for and the
comment written, not that either was thought about. MASTHEAD_READ_FIRST_GATE=off turns it off.
"""
import importlib.util
import json
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import project_fact  # noqa: E402

KEY = re.compile(r"\b([A-Z][A-Z0-9]{0,9}-\d+)\b")
TYPED = re.compile(r"<command-name>/?(?:masthead:)?work-on</command-name>")
TYPED_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
HEADING = "read before building"
CUT = ("limit", "offset", "grep")
COMMENT_TOOLS = ("PostComment", "save_comment", "create_comment")


def commits(command):
    """The command's segments that commit, as commit-attribution-gate.py finds them, and the folder they run in."""
    spec = importlib.util.spec_from_file_location("attribution", os.path.join(HERE, "commit-attribution-gate.py"))
    attribution = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(attribution)
    folder, found = None, False
    for segment in attribution.SEGMENT_SPLIT.split(command):
        try:
            words = shlex.split(segment)
        except ValueError:
            words = segment.split()
        if words[:1] == ["cd"] and len(words) > 1 and not found:
            folder = os.path.join(folder or "", os.path.expanduser(words[1]))
        if attribution.GIT_COMMIT.search(segment):
            found = True
            if "-C" in words[:-1]:
                folder = os.path.join(folder or "", words[words.index("-C") + 1])
    return found, folder


def text_of(content):
    if isinstance(content, list):
        return "\n".join(str(p.get("text") or "") for p in content if isinstance(p, dict))
    return content if isinstance(content, str) else ""


def read_run(path):
    """The session's calls that answered without an error, in order, as (tool, input, answer), with a start of
    /work-on as ("work-on", key, "")."""
    calls, waiting = [], {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                content = (json.loads(line).get("message") or {}).get("content")
            except (ValueError, AttributeError):
                continue
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            for part in content if isinstance(content, list) else []:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "text" and TYPED.search(part.get("text") or ""):
                    args = TYPED_ARGS.search(part["text"])
                    calls.append(("work-on", args.group(1) if args else "", ""))
                elif part.get("type") == "tool_use":
                    waiting[part.get("id")] = (part.get("name") or "", part.get("input") or {})
                elif part.get("type") == "tool_result" and part.get("tool_use_id") in waiting:
                    name, given = waiting.pop(part["tool_use_id"])
                    if part.get("is_error"):
                        continue
                    if name == "Skill" and str(given.get("skill") or "").split(":")[-1] == "work-on":
                        calls.append(("work-on", str(given.get("args") or ""), ""))
                    else:
                        calls.append((name.rsplit("__", 1)[-1], given, text_of(part.get("content"))))
    return calls


def whole(selection):
    """Whether a Linear field was asked for with nothing cut off it."""
    return selection is True or (isinstance(selection, dict) and not any(k in selection for k in CUT))


def under(selection, field):
    """What a selection asks of one field under it, or None."""
    chosen = selection.get("select") if isinstance(selection, dict) else None
    return chosen.get(field) if isinstance(chosen, dict) else None


def linear_reads(tool, given, answer, key):
    """Which of brief, issue and comments one Linear read gave whole."""
    flat = re.sub(r"\s", "", answer)
    got = set()
    if tool == "RetrieveEntities":
        chosen = given.get("selectByType") if isinstance(given.get("selectByType"), dict) else {}
        kinds = {e.get("type") for e in given.get("entities") or [] if isinstance(e, dict)}
        issue, project = chosen.get("Issue") or {}, chosen.get("Project") or {}
        if "Project" in kinds and whole(project.get("content")):
            got.add("brief")
        asked = " ".join(str(e.get("id")) for e in given.get("entities") or [] if isinstance(e, dict))
        if "Issue" in kinds and (key in KEY.findall(asked) or '"identifier":"%s"' % key in flat):
            if whole(issue.get("description")):
                got.add("issue")
            comments = issue.get("comments")
            if whole(comments) and (comments is True or "select" not in comments or whole(under(comments, "body"))):
                got.add("comments")
            if whole(issue.get("project")) and (whole(under(issue["project"], "content")) or '"project":null' in flat):
                got.add("brief")
    elif tool == "get_project":
        got.add("brief")
    elif tool == "get_issue" and key in KEY.findall(json.dumps(given)):
        got.add("issue")
        if '"project":' not in flat or '"project":null' in flat:
            got.add("brief")
    elif tool == "list_comments" and '"hasNextPage":true' not in flat:
        got.add("comments")
    return got


def missing(calls, document):
    """What this worker has not read or shown yet, in the words of the refusal; empty when nothing is missing or
    no Linear issue is being worked."""
    keys = [KEY.search(given) for tool, given, _ in calls if tool == "work-on"]
    if not keys or not keys[-1]:
        return []
    key = keys[-1].group(1)
    names = {"brief": "the project's description (the Linear project's `content`)",
             "issue": key + "'s description", "comments": "every comment on " + key}
    lines = set()
    if document:
        with open(document, encoding="utf-8", errors="replace") as f:
            lines = {line.strip() for line in f if line.strip()}
        names["document"] = "the test document, " + document
    left, shown, started = set(names), False, False
    for tool, given, answer in calls:
        if tool == "work-on":
            started = started or key in KEY.findall(given)
            continue
        if not started or not isinstance(given, dict):
            continue
        left -= linear_reads(tool, given, answer, key)
        if tool in ("Bash", "Read") and lines:
            lines = {line for line in lines if line not in answer}
            if not lines:
                left.discard("document")
        if tool in COMMENT_TOOLS and not left:
            shown = shown or str(given.get("body") or "").strip(" #*\n").lower().startswith(HEADING)
    out = ["read all of " + names[name] for name in names if name in left]
    if not shown:
        out.append("after that, post the \"Read before building\" comment on " + key)
    return out


def answer(kind, text):
    out = {"hookEventName": "PreToolUse"}
    if kind == "deny":
        out.update(permissionDecision="deny", permissionDecisionReason=text)
    else:
        out["additionalContext"] = text
    print(json.dumps({"hookSpecificOutput": out}))


def main():
    if os.environ.get("MASTHEAD_READ_FIRST_GATE", "").strip().lower() in ("off", "0", "false", "no"):
        return
    data = json.load(sys.stdin)
    command = (data.get("tool_input") or {}).get("command")
    if data.get("tool_name") != "Bash" or not isinstance(command, str) or data.get("agent_id"):
        return
    found, folder = commits(command)
    if not found:
        return
    try:
        calls = read_run(os.path.expanduser(str(data.get("transcript_path") or "")))
    except OSError:
        answer("note", "Masthead: the read-first check is off for this commit: the session's transcript could not "
                       "be read.")
        return
    if not any(tool == "work-on" for tool, _, _ in calls):
        return
    cwd = os.path.join(data.get("cwd") or os.getcwd(), folder or "")
    try:
        document = project_fact.fact_path("TEST_DOC", None, project_fact.repo_root(None, cwd))
    except project_fact.RepoUnclear:
        document = None
    left = missing(calls, document)
    if left:
        answer("deny", "Commit refused: you have not shown that you read everything. Still to do: " + "; ".join(left)
               + ". Read each one in its entirety, with no limit, check your change against it, then commit again. "
               "Step 2 of worker.md says what the comment holds. MASTHEAD_READ_FIRST_GATE=off in the operator's "
               "environment turns this gate off.")


if __name__ == "__main__":
    main()
