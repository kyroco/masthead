#!/usr/bin/env python3
"""Database designer gate (MAST-84): the designer runs its shell only in a design or an evaluation, never in a review.

dispatch (PreToolUse Agent, from agent-brief-gates.sh): reads the job a database-designer brief opens with
(Design:, Review: or Evaluate:) and records it for the session, and refuses a brief that opens with none. Anyone may send any of them: a worker asks
for an evaluation of the queries its change touches or its review flagged.

shell (PreToolUse Bash): the designer's database program (psql, pg_restore, createdb, dropdb, by any path or
inside docker exec) runs only when the session's last designer brief opened Design: or Evaluate:, and only on
its own, with nothing chained, piped or redirected. Its reads are judged by shell-read-only.py, as every
reviewer's are. Every other agent passes.
"""
import json
import os
import re
import sys

from db_program import PROGRAMS, program
from project_fact import private_dir, private_open, safe_session

AGENT = "database-designer"
JOBS = {"design:": "design", "review:": "review", "evaluate:": "evaluate"}
RUNS = ("design", "evaluate")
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

    SQL inside quotes may hold ; < > | freely; outside quotes they start another command. Inside double
    quotes the shell still runs $( ) and backticks.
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


def mode_file(data):
    folder = private_dir("claude-designer", safe_session(data.get("session_id")))
    return os.path.join(folder, "mode") if folder else None


def brief_job(prompt):
    """The job the brief opens with, skipping a Model-choice line; "none" for any other opening."""
    for line in str(prompt or "").splitlines():
        line = line.strip()
        if not line or line.lower().startswith("model-choice:"):
            continue
        for opener, job in JOBS.items():
            if line.lower().startswith(opener):
                return job
        return "none"
    return "none"


def dispatch(data):
    tool_input = data.get("tool_input") or {}
    if data.get("tool_name") != "Agent" or not is_designer(tool_input.get("subagent_type")):
        return
    job = brief_job(tool_input.get("prompt"))
    if job == "none":
        deny("A database designer brief opens with its job, so the designer knows what to do and whether it may "
             "run a database program: Design: to design the tables and SQL on a snapshot, Review: to judge a "
             "change against the design without running anything, or Evaluate: to measure existing queries and "
             "find faster ones. Put it on the first line, after a Model-choice line if there is one, and send "
             "the brief again.")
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
    job = "none"
    path = mode_file(data)
    try:
        with open(path, encoding="utf-8") as f:
            job = f.read().strip() or "none"
    except Exception:
        pass
    if job not in RUNS:
        deny("In a review the database designer runs no database program (MAST-84): it reads the design from "
             "the issue and the worker's measurements from the brief. Only a brief that opens Design: or "
             "Evaluate: lets it run psql, pg_restore, createdb or dropdb: a Model-choice line first if there is "
             "one, then the job opener. A designer resumed with another message keeps the job of the brief it "
             "was first sent, so send a new designer for a design or an evaluation. Judge from what the brief "
             "gives, and put what it does not give under Not checked.")
    if runs_more(command):
        deny("The database designer runs one database program at a time, with nothing chained, piped or "
             "redirected (MAST-84). Run each database command on its own.")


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


if __name__ == "__main__":
    main()
