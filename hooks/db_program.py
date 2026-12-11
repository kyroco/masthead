"""The database program a shell command runs, for the database designer's gates (MAST-84).

A program counts by any path, after VAR=value settings, or inside `docker exec <container>` or
`docker compose exec <service>`, where a project's database often runs.
"""
import os
import re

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
