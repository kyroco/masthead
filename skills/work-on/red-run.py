#!/usr/bin/env python3
"""Read a red batch run, so the foreman can find the change that turned it red (MAST-66).

The foreman runs this by hand, from a checkout of the repository:

    python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/red-run.py <red run id>

It only reads. It starts nothing on GitHub (Robert, December 3, 2026: "zero git
hub runs"), and it pushes nothing to landing or main. It prints:

- each failed job of the run, with its failed step;
- the error lines from that job's log;
- the pile's commits (main to the run's commit), grouped by issue, with the
  files each issue touched.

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

# A log line that says what failed: an error marker, a failed test or check, a count of failures above
# zero, or the exit line. Kept narrow, so the real error is not buried (MAST-68).
FAILED_LINE = re.compile(
    r"##\[error\]|\bFAIL(ED|URE)?\b|\bnot ok\b|[✗✕✘]|"
    r"^\s*(E\s+)?(\*\* \(|Traceback|panicked|\w*(Error|Exception)\b|error(\[\w+\])?:)|"
    r"\b[1-9]\d* (failed|failures?|errors?)\b|\bfail(ed|ures?)[:=]? ?[1-9]|exit code [1-9]")
# A line that is not a failure, even when it names one: a passing test ("ok  a failed run is refused"),
# a warning, or GitHub echoing the step's own script (its lines start with the cyan color code).
NOT_FAILED = re.compile(
    r"^\s*(ok\b|✔|✓|PASS\b|##\[(group|endgroup|warning)\]|shell:|warning\b|\(node:\d+\))|\[36;1m|Warning:",
    re.IGNORECASE)
CASE_HEADING = re.compile(r"^\s{0,3}\d+\. \S")
ANSI = re.compile(r"(\x1b|\^\[)\[[0-9;]*[A-Za-z]")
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


def issue_of(sha, root, any_key=False):
    """The issue a commit belongs to, from its message: the Linear key or GitHub number it names.

    A "Fixes KEY" or "refs KEY" line names the issue outright; then the subject, then the rest.
    Within a line the last key wins: a subject names its own issue at the end, "(INFRA-422)",
    and may name another one earlier ("Undo part of INFRA-421 ...").

    any_key takes any Linear key or GitHub number, whatever the repository's settings say: the
    reader only groups the pile with it, and a checkout this session does not trust reads as
    GitHub, which put every Kyroco commit under "none found" (MAST-68)."""
    lines = git("log", "-1", "--format=%B", sha).stdout.splitlines()
    ordered = [l for l in lines if re.match(r"\s*(fixes|closes|resolves|refs)\b", l, re.I)] + lines
    if any_key:
        pattern = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d+\b|(?<![\w/])#\d+\b")
    elif project_fact.tracker(root) == "linear":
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
        # gh prints "<job>\t<step>\t<time> <text>"; keep the text, and whether it is not a failure.
        text = STAMP.sub("", raw.split("\t")[-1])
        plain = ANSI.sub("", text).rstrip()
        if plain.strip():
            lines.append((plain, bool(NOT_FAILED.search(text))))
    picked, heading = [], None
    for line, passed in lines:
        if CASE_HEADING.match(line):
            heading = line
        elif not passed and FAILED_LINE.search(line):
            # The numbered case a failure sits under ("32. the shell lint ..."), once, above it.
            if heading:
                picked.append(heading)
                heading = None
            picked.append(line)
    lines = [l for l, _ in lines]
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
        groups.setdefault(issue_of(sha, root, any_key=True), []).append(sha)
    say()
    say("The pile, main to {}: {} commits, {} issues.".format(head[:9], len(shas), len(groups)))
    for issue, its in groups.items():
        say()
        say("== {}".format(issue))
        touched = []
        for sha in its:
            say("   {} {}".format(sha[:9], git("log", "-1", "--format=%s", sha).stdout.strip()))
            for path in git("show", "--name-only", "--format=", sha).stdout.split("\n"):
                if path.strip() and path not in touched:
                    touched.append(path)
        say("   files it touched:")
        for path in sorted(touched):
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
