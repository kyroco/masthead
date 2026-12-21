#!/usr/bin/env python3
"""Database designer gate: the designer runs its shell only in a design or an evaluation, never in a review.

dispatch (PreToolUse Agent, from agent-brief-gates.sh): reads the job a database-designer brief opens with
(Design:, Review: or Evaluate:) and records it for the session, and refuses a brief that opens with none. Anyone may send any of them: a worker asks
for an evaluation of the queries its change touches or its review flagged.

shell (PreToolUse Bash): the designer's database program (psql, pg_restore, createdb, dropdb, by any path or
inside docker exec) runs only when the session's last designer brief opened Design: or Evaluate:, or, for a
designer that is the session itself, when the session's first message did, and only on
its own, with nothing chained, piped or redirected.

tracker (PreToolUse on the trackers' write calls): the designer writes to an issue only in a design or an
evaluation, files no new issue and moves no status. Its reads are judged by shell-read-only.py, as every
reviewer's are. Every other agent passes.
"""
import json
import os
import re
import subprocess
import sys

from db_program import PROGRAMS, RUNS, brief_job, designer_job, mode_file, program
from project_fact import private_open

AGENT = "database-designer"
# Outside quotes, these chain, pipe, redirect or group a second command.
UNQUOTED_STOPS = set(";&|<>()`\n\r")


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def is_designer(name):
    """True when an agent name is this plugin's database designer, plain or as masthead:...:database-designer."""
    name = str(name or "")
    parts = name[len("masthead:"):].split(":") if name.startswith("masthead:") else [name]
    return AGENT in parts


def runs_more(command):
    """True when the shell would run more than one plain command.

    SQL inside quotes may hold; < > | freely; outside quotes they start another command. Inside double
    quotes the shell still runs $ and backticks.
    """
    quote, i = "", 0
    while i < len(command):
        c = command[i]
        if quote == "'":
            if c == "'":
                quote = ""
        elif c == "\\":
            i += 1
        elif quote == '"':
            if c == '"':
                quote = ""
            elif c == "`" or command.startswith("$(", i):
                return True
        elif c in "'\"":
            quote = c
        elif c in UNQUOTED_STOPS or command.startswith("$(", i):
            return True
        i += 1
    return bool(quote)


def dispatch(data):
    tool_input = data.get("tool_input") or {}
    if data.get("tool_name") != "Agent" or not is_designer(tool_input.get("subagent_type")):
        return
    job = brief_job(tool_input.get("prompt"))
    if job == "none":
        deny("A database designer brief opens with its job, so the designer knows what to do and whether it may "
             "run a database program: Design: to design the tables and SQL on a snapshot, Review: to judge a "
             "change against the design without running anything, or Evaluate: to measure existing queries and "
             "find faster ones. Put it on the first line and send the brief again.")
    # Only a session itself sends a designer: a helper (it has an agent_id) and a designer start none, and
    # helper-gate.py refuses them after this runs, so neither may record a job, or a refused brief that opens
    # Design: would turn a reviewing designer in the same session into a designing one.
    if data.get("agent_id") or any(is_designer(data.get(k)) for k in ("agent_type", "subagent_type", "agent_name")):
        return
    path = mode_file(data)
    if path:
        try:
            with private_open(path) as f:
                f.write(job + "\n")
        except Exception:
            pass


def shell(data):
    if data.get("tool_name") != "Bash":
        return
    if not any(is_designer(data.get(k)) for k in ("agent_type", "subagent_type", "agent_name")):
        return
    command = str((data.get("tool_input") or {}).get("command") or "").strip()
    words = command.split()
    if program(words) not in PROGRAMS and not any(os.path.basename(w.strip("'\";&|()`")) in PROGRAMS
                                                  for w in words):
        return  # a read: shell-read-only.py judges it
    job = designer_job(data)
    if job not in RUNS:
        deny("In a review the database designer runs no database program: it reads the design from "
             "the issue and the worker's measurements from the brief. Only a brief that opens Design: or "
             "Evaluate: lets it run psql, pg_restore, createdb or dropdb, with the job opener on its first "
             "line; for a designer that is the session itself, that is the first line of the first message. A "
             "designer resumed with another message keeps the job it was first sent, so send a new designer "
             "for a design or an evaluation. Judge from what the brief gives, and put what it does not give "
             "under Not checked.")
    if runs_more(command):
        deny("The database designer runs one database program at a time, with nothing chained, piped or "
             "redirected. Run each database command on its own.")


def own_repository(data):
    """owner/name of the checkout's origin on GitHub, lowercase, or "" when it cannot be read."""
    try:
        url = subprocess.run(["git", "-C", str(data.get("cwd") or "."), "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return ""
    found = re.search(r"github\.com[:/]+([^/]+)/([^/]+?)(\.git)?/?$", url)
    return "{}/{}".format(found.group(1), found.group(2)).lower() if found else ""


TRACKER_WRITE = re.compile(r"^mcp__.+__(save_issue|save_comment|issue_write|update_issue|add_issue_comment|"
                           r"UpdateIssue|CreateIssue|BulkUpdateIssue|DeleteIssue|PostComment|EditComment|DeleteComment)$")


def tracker(data):
    """The designer writes to an issue only in a design or an evaluation, and then only its text: it files no
    issue and moves no status. In a review the issue is what the change is judged by, so it is not hers to edit."""
    name = str(data.get("tool_name") or "")
    if not TRACKER_WRITE.match(name):
        return
    if not any(is_designer(data.get(k)) for k in ("agent_type", "subagent_type", "agent_name")):
        return
    tool_input = data.get("tool_input") or {}
    if designer_job(data) not in RUNS:
        deny("In a review the database designer writes nothing to the issue: the issue is what the change is "
             "judged by. Say what you found in your answer, and the worker or the person changes the issue.")
    if name.endswith("__CreateIssue") or name.endswith("__save_issue") and not tool_input.get("id") or \
            name.endswith("__issue_write") and tool_input.get("method") != "update":
        deny("The database designer files no new issue. Write the design onto the issue you were given.")
    owner, repo = tool_input.get("owner"), tool_input.get("repo")
    if (owner or repo) and "{}/{}".format(owner, repo).lower() != own_repository(data):
        deny("The database designer writes only to an issue of the repository this session works in, and "
             "{}/{} is not it.".format(owner, repo))
    if name.endswith(("__EditComment", "__DeleteComment")) or name.endswith("__save_comment") and tool_input.get("id"):
        deny("The database designer adds a comment and changes none that is already there. Post a new one.")
    if any(tool_input.get(k) for k in ("state", "state_reason")) or \
            name.endswith(("__BulkUpdateIssue", "__DeleteIssue")) or \
            name.endswith("__UpdateIssue") and set(tool_input) - {"issue", "description"}:
        deny("The database designer moves no issue's status. Save the design's text only.")


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if not isinstance(data, dict):
        return
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "dispatch":
        dispatch(data)
    elif mode == "shell":
        shell(data)
    elif mode == "tracker":
        tracker(data)


if __name__ == "__main__":
    main()
