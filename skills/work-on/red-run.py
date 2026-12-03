#!/usr/bin/env python3
"""Read a red batch run, so the foreman can find the change that turned it red (MAST-66).

The foreman runs this by hand, from a checkout of the repository:

    python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/red-run.py <red run id>

It only reads. It starts nothing on GitHub (Robert, December 3, 2026: "zero git
hub runs"), and it pushes nothing to landing or main. It prints:

- each failed job of the run, with its failed step;
- the error lines from that job's log;
- the pile's commits (main to the run's commit), grouped by issue, with the
  files each one touched.

What the foreman does with it is in foreman.md, **When a batch goes red**.
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "hooks"))
import project_fact  # noqa: E402

LANDING = "landing"
MAIN = "main"
REMOTE = "origin"
NO_ISSUE = "none found"
RED = ("failure", "timed_out", "startup_failure")

# A log line that says what went wrong. Kept wide: the foreman reads the lines, the script judges nothing.
ERROR_LINE = re.compile(
    r"error|fail|exception|traceback|assert|panic|timed? ?out|refused|denied|not found|cannot|"
    r"no such|exit code [1-9]|\bnot ok\b|✗|✕", re.IGNORECASE)
# A count of no failures ("0 failed", "failed 0") says nothing went wrong.
NONE_FAILED = re.compile(r"\b0 fail|\bfail(ed|ures)?[:=]? ?0\b", re.IGNORECASE)
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
STAMP = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ?")
MAX_LINES = 60
TAIL_LINES = 20


class Stop(Exception):
    """The read ends here and says why."""


def say(line=""):
    print(line, flush=True)


def git(*args, check=True, cwd=None):
    r = subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd)
    if check and r.returncode != 0:
        raise Stop("git {} failed: {}".format(" ".join(args[:2]), (r.stderr or r.stdout).strip()))
    return r


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise Stop("gh {} failed: {}".format(" ".join(args[:2]), (r.stderr or r.stdout).strip()))
    return r.stdout


def gh_json(*args):
    try:
        return json.loads(gh(*args) or "null")
    except ValueError:
        raise Stop("gh {} did not answer with JSON.".format(" ".join(args[:2])))


def issue_of(sha, root):
    """The issue a commit belongs to, from its message: the Linear key or GitHub number it names.

    A "Fixes KEY" or "refs KEY" line names the issue outright; then the subject, then the rest.
    Within a line the last key wins: a subject names its own issue at the end, "(INFRA-422)",
    and may name another one earlier ("Undo part of INFRA-421 ...")."""
    lines = git("log", "-1", "--format=%B", sha).stdout.splitlines()
    ordered = [l for l in lines if re.match(r"\s*(fixes|closes|resolves|refs)\b", l, re.I)] + lines
    if project_fact.tracker(root) == "linear":
        team = project_fact.linear_team(root)
        pattern = re.compile(r"\b{}-\d+\b".format(re.escape(team)) if team else r"\b[A-Z][A-Z0-9]{1,9}-\d+\b")
    else:
        pattern = re.compile(r"(?<![\w/])#\d+\b")
    for line in ordered:
        found = pattern.findall(line)
        if found:
            return found[-1]
    return NO_ISSUE


def error_lines(run_id, job):
    """The lines of a failed job's log that say what went wrong, or its last lines when none match."""
    r = subprocess.run(["gh", "run", "view", str(run_id), "--job", str(job.get("databaseId")), "--log-failed"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return ["(its log could not be read: {})".format((r.stderr or r.stdout).strip())]
    lines = []
    for raw in r.stdout.splitlines():
        # gh prints "<job>\t<step>\t<time> <text>"; keep the text.
        text = STAMP.sub("", ANSI.sub("", raw.split("\t")[-1])).rstrip()
        if text.strip():
            lines.append(text)
    picked = [l for l in lines if ERROR_LINE.search(l) and not (NONE_FAILED.search(l) and "FAIL" not in l)]
    if not picked:
        return lines[-TAIL_LINES:] or ["(its log is empty)"]
    if len(picked) > MAX_LINES:
        return picked[:MAX_LINES] + ["... {} more error lines".format(len(picked) - MAX_LINES)]
    return picked


def read(run_id, root):
    run = gh_json("run", "view", str(run_id), "--json", "databaseId,status,conclusion,headSha,headBranch,url,jobs")
    if not run:
        raise Stop("gh found no run {}.".format(run_id))
    if run.get("status") != "completed":
        raise Stop("Run {} has not ended yet. Read it once it is red.".format(run_id))
    head = run.get("headSha") or ""
    say("Red run {} on {} at {}: {}.".format(run.get("url") or run_id, run.get("headBranch"), head[:9],
                                            run.get("conclusion")))
    say("This read started nothing on GitHub and pushed nothing.")
    say()

    failed = [j for j in run.get("jobs") or [] if j.get("conclusion") in RED]
    say("Failed jobs: {}".format(len(failed) or "none"))
    for job in failed:
        step = next((s.get("name") for s in job.get("steps") or [] if s.get("conclusion") in RED), "")
        say()
        say("== {} ({}{})".format(job.get("name"), job.get("conclusion"),
                                  ", step: " + step if step else ", no step ran"))
        for line in error_lines(run_id, job):
            say("   " + line)

    git("fetch", "--quiet", "--no-tags", REMOTE,
        "+refs/heads/{0}:refs/remotes/{1}/{0}".format(MAIN, REMOTE),
        "+refs/heads/{0}:refs/remotes/{1}/{0}".format(LANDING, REMOTE))
    git("fetch", "--quiet", "--no-tags", REMOTE, "+refs/heads/hotfix:refs/remotes/{}/hotfix".format(REMOTE),
        check=False)
    if git("cat-file", "-e", head + "^{commit}", check=False).returncode != 0:
        raise Stop("The run's commit {} is not in this checkout, so the pile cannot be listed.".format(head[:9]))
    spec = "refs/remotes/{}/{}..{}".format(REMOTE, MAIN, head)
    shas = git("log", "--reverse", "--no-merges", "--format=%H", spec).stdout.split()
    groups = {}
    for sha in shas:
        groups.setdefault(issue_of(sha, root), []).append(sha)
    say()
    say("The pile, main to {}: {} commits, {} issues.".format(head[:9], len(shas), len(groups)))
    for issue, its in groups.items():
        say()
        say("== {}".format(issue))
        for sha in its:
            say("   {} {}".format(sha[:9], git("log", "-1", "--format=%s", sha).stdout.strip()))
            for path in git("show", "--name-only", "--format=", sha).stdout.split("\n"):
                if path.strip():
                    say("      " + path)
    return 0


def main(argv):
    if len(argv) != 1 or not argv[0].isdigit():
        say("Usage: red-run.py <id of the red batch run>")
        return 2
    try:
        root = project_fact.repo_root(None, os.getcwd())
    except project_fact.RepoUnclear as unclear:
        say(str(unclear))
        return 2
    # git and gh act on the folder they run in, so run them in the repository.
    os.chdir(root)
    try:
        return read(argv[0], root)
    except Stop as stop:
        say(str(stop))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
