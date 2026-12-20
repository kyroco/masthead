"""The database program a shell command runs, for the database designer's gates.

A program counts by any path, after VAR=value settings, or inside `docker exec <container>` or
`docker compose exec <service>`, where a project's database often runs.
"""
import json
import os
import re

from project_fact import private_dir, safe_session

PROGRAMS = ("psql", "pg_restore", "createdb", "dropdb")
# docker exec options that take a value, so the word after them is not the container.
DOCKER_VALUE_OPTS = {"-e", "--env", "--env-file", "-u", "--user", "-w", "--workdir"}
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def program(words):
    while words and ASSIGNMENT.match(words[0]):
        words = words[1:]
    if not words:
        return ""
    name = os.path.basename(words[0])
    if name != "docker":
        return name
    rest = words[1:]
    if rest[:2] == ["compose", "exec"]:
        rest = rest[2:]
    elif rest[:1] == ["exec"]:
        rest = rest[1:]
    else:
        return "docker"
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in DOCKER_VALUE_OPTS else rest[1:]
    return program(rest[1:]) if len(rest) > 1 else ""


JOBS = {"design:": "design", "review:": "review", "evaluate:": "evaluate"}
RUNS = ("design", "evaluate")


def brief_job(prompt):
    """The job the brief's first line opens with; "none" for any other opening."""
    for line in str(prompt or "").splitlines():
        line = line.strip()
        if not line:
            continue
        for opener, job in JOBS.items():
            if line.lower().startswith(opener):
                return job
        return "none"
    return "none"


def mode_file(data):
    folder = private_dir("claude-designer", safe_session(data.get("session_id")))
    return os.path.join(folder, "mode") if folder else None


def first_message(data):
    """The first thing said to the session a hook call belongs to, read from the session's own record."""
    path = os.path.expanduser(str(data.get("transcript_path") or ""))
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict) or entry.get("type") != "user" or entry.get("isSidechain"):
                    continue
                content = (entry.get("message") or {}).get("content")
                if isinstance(content, list):
                    content = "\n".join(b.get("text", "") for b in content
                                        if isinstance(b, dict) and b.get("type") == "text")
                return content if isinstance(content, str) else ""
    except OSError:
        pass
    return ""


def designer_job(data):
    """The job a database designer is on: design, review, evaluate or none.

    A designer that is the session itself (no agent_id: only a helper has one) was sent no brief, so its job
    is the opening of the first message of its own session. A designer sent as a helper keeps the job the
    dispatch recorded.
    """
    if not data.get("agent_id"):
        job = brief_job(first_message(data))
        if job != "none":
            return job
    try:
        with open(mode_file(data), encoding="utf-8") as f:
            return f.read().strip() or "none"
    except (OSError, TypeError):
        return "none"


DOCKER_READS = {"ps", "images", "logs", "port", "version", "info"}
DOCKER_RUNS = {"start", "stop", "restart"}
COMPOSE_READS = {"ps", "ls", "logs", "images", "port", "top", "version"}
COMPOSE_RUNS = {"up", "start", "stop", "restart"}
# docker compose options that take a value, so the word after them is not the subcommand.
COMPOSE_VALUE_OPTS = {"-f", "--file", "-p", "--project-name", "--project-directory", "--env-file", "--profile"}


def docker_action(words):
    """What a docker command does on this machine: "read" (it lists or shows), "run" (it starts or stops a
    container that exists, or one the project's compose file names) or "" for everything else. A docker
    option before the subcommand, such as -H for another machine, is everything else."""
    while words and ASSIGNMENT.match(words[0]):
        words = words[1:]
    if not words:
        return ""
    name, rest = os.path.basename(words[0]), words[1:]
    if name == "docker" and rest[:1] != ["compose"]:
        sub = rest[0] if rest else ""
        return "read" if sub in DOCKER_READS else "run" if sub in DOCKER_RUNS else ""
    if name == "docker":
        rest = rest[1:]
    elif name != "docker-compose":
        return ""
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in COMPOSE_VALUE_OPTS else rest[1:]
    sub = rest[0] if rest else ""
    return "read" if sub in COMPOSE_READS else "run" if sub in COMPOSE_RUNS else ""
