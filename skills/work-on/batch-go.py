#!/usr/bin/env python3
"""Start one batch run when the person says go (INFRA-285), and a hotfix's run as soon as it lands (INFRA-286).

Commits pile up on `landing` with no run at all; a push starts nothing. The
batch run starts only when the person says go, for a milestone or, where no
milestone exists, for a set of issues they name. Robert, November 19, 2026:
"Isn't the whole point of this change is to keep throwing things on the
landing until I say: go to main?", "batch means milestone", "and when no
milestone exists, then it is a set of issues I say: go on to make a push",
and "I can say go when I want."

The foreman runs this from a checkout of the repository the moment the person
says go:

    python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/batch-go.py --milestone "<name>" <issue> [<issue> ...]
    python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/batch-go.py <issue> [<issue> ...]

The issues are the milestone's issues, read from the tracker, or the ones the
person named: Linear keys such as INFRA-285, or GitHub numbers such as #1418.

It reads `main` and `landing` from GitHub and checks that every commit on
`landing` past main belongs to one of those issues, since the run tests
landing's last commit and a green run moves main to exactly that commit. A
commit of any other issue stops it, and it names each such commit and its
issue. A merge that only joins work the pile already holds belongs to no
issue and is passed over (MAST-60); one edited by hand is a commit like any
other. Then it starts the starter file, `masthead-batch.yml`, on `landing`
once, with landing's last commit, so the run tests the pile this script
checked and no other: the run's plan step stops when landing moved in between.

It never has the same commit tested twice (INFRA-287; Robert, November 19,
2026: "then fix it so that if there is nothing new, DON'T FUCKING TEST
AGAIN!"). Before it starts a run it reads the batch runs GitHub already holds
for landing's last commit:

- one still running or waiting: nothing starts, since a second run would test
  the same commit again;
- one whose Gate passed and whose move failed: it runs that run's failed jobs
  again, which are only the move, so main moves with no Gate run. It does this
  only when every job that failed or was cancelled is a move job, and a Gate
  job GitHub skipped by its own `if:` still leaves the Gate passed;
- one whose Gate went red: nothing starts, since nothing new has landed; reading
  the red run (red-run.py) is the next step;
- GitHub not answering about its runs: nothing starts, since a new run could
  test a commit that already passed.

A go after a red run, once a fix has landed on top of it, passes the red run's
commit as the input `since` and the names of the jobs that failed in it as
`rerun`, a JSON array, so the repo's Gate reruns only those and what the fix
touched (MAST-67). A starter that does not declare both inputs is started as
before.

A pile that changes only documents since main still starts a run, but the run's
plan skips the Gate and the move checks that again (batch-plan.yml).

`--check` checks the pile and starts nothing.

A hotfix has its own pile, the branch `hotfix` (INFRA-286). Robert, November
19, 2026: "fine, figure out a way to make its own pile. On a hot fix, we land
and push that fix to main." Its worker lands it on `hotfix`, cut from main, and
the foreman starts its run as soon as it lands, with no wait for a go:

    python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/batch-go.py --hotfix <issue> [<issue> ...]

The same checks run on `hotfix` instead of `landing`, and a green run moves main
to the hotfix alone. The milestone pile on `landing` is left as it is. Main then
holds the hotfix and `landing` does not, so the next go on a pile behind main
first makes one merge of main into it (with no checkout, and pushed plainly,
never forced; a push that loses the race with a worker landing is made again
on the new head) and starts the run on that merge. The run then tests the pile
with the hotfix, and a green run moves main to both. The pile check passes
over a merge that brings in only commits main already holds.

`--base` prints the branch a worker rebases onto before it lands on the pile:
`origin/landing`, or with `--hotfix`, `origin/hotfix` while a hotfix waits
there and `origin/main` otherwise. It starts nothing.
"""
import datetime
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(PLUGIN, "hooks"))
import project_fact  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The starter's triggers are read the way setup reads every workflow's.
gate = _load("gate", os.path.join(PLUGIN, "skills", "setup", "gate.py"))
# The work graph's guard, run on the pile before a run starts (MAST-59).
graph = _load("graph", os.path.join(PLUGIN, "skills", "work-on", "graph.py"))

REMOTE = "origin"
LANDING = "landing"
HOTFIX = "hotfix"
MAIN = "main"
STARTER = "masthead-batch.yml"
# The push check of INFRA-274, run on the merge a go makes before it is pushed.
CI_CHECK = os.path.join(PLUGIN, "hooks", "ci_change_ok.py")
# A push of that merge that loses the race with a worker landing at the same moment is made again on the
# new head; past this many tries the go stops and says so.
PUSH_TRIES = 3
LINEAR_KEY = re.compile(r"^([A-Z][A-Z0-9]{0,9})-\d+$")
GITHUB_KEY = re.compile(r"^#?(\d+)$")
OWNER_LINE = re.compile(r"\s*(fixes|closes|resolves|refs)\b", re.I)
# Any Linear key, for a commit that names an issue of another team or tracker than the go's (s3-J1):
# read only from a Fixes or refs line that names keys and nothing else ("Fixes ENG-5", "refs ENG-5,
# ENG-6"), or in brackets at the end of the subject, as the house style writes them. A sentence such as
# "Fixes UTF-8 decoding" names no issue (J-1).
_KEY = r"[A-Z][A-Z0-9]{1,9}-\d+"
# Read with the same case rule as KEYS_ONLY, so a line it takes always yields a key ("refs eng-8").
ANY_KEY = re.compile(r"\b{}\b".format(_KEY), re.I)
KEYS_ONLY = re.compile(r"^\s*(?:fixes|closes|resolves|refs)\s+{0}(?:\s*,?\s*(?:and\s+)?{0})*\s*\.?\s*$".format(_KEY),
                       re.I)
SUBJECT_KEY = re.compile(r"\(({})\)\s*$".format(_KEY))


class Stop(Exception):
    """Nothing starts, and the message says why."""


def git(*args, check=True):
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise Stop("git {} failed: {}".format(" ".join(args[:2]), (r.stderr or r.stdout).strip()))
    return r


def tracking(branch):
    return "refs/remotes/{}/{}".format(REMOTE, branch)


def rev(ref):
    r = git("rev-parse", "--verify", "-q", ref + "^{commit}", check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def is_ancestor(a, b):
    return git("merge-base", "--is-ancestor", a, b, check=False).returncode == 0


def keys_of(words):
    """The issue keys the person named, written one way: INFRA-285, or #1418."""
    keys = []
    for word in words:
        for part in re.split(r"[\s,]+", word.strip()):
            if not part:
                continue
            m = LINEAR_KEY.match(part.upper())
            g = GITHUB_KEY.match(part)
            if m:
                key = part.upper()
            elif g:
                key = "#" + g.group(1)
            else:
                raise Stop("'{}' is not an issue: name each as a Linear key such as INFRA-285 "
                           "or a GitHub number such as #1418.".format(part))
            if key not in keys:
                keys.append(key)
    if not keys:
        raise Stop("No issue was named, so nothing starts. Name the milestone's issues, or the issues to send to main.")
    return keys


def key_pattern(keys, team):
    """What counts as an issue key in a commit message: the families of the named keys and the team's."""
    prefixes = {LINEAR_KEY.match(k).group(1) for k in keys if LINEAR_KEY.match(k)}
    if team:
        prefixes.add(team)
    parts = []
    if prefixes:
        parts.append(r"\b(?:{})-\d+\b".format("|".join(sorted(map(re.escape, prefixes)))))
    if any(k.startswith("#") for k in keys) or not prefixes:
        parts.append(r"(?<![\w/])#\d+\b")
    return re.compile("|".join(parts))


def owner(body, pattern):
    """The issue a commit belongs to, the way red-run.py reads it: a Fixes or refs line first,
    then the subject, then the rest, and within a line the last key. None when it names none."""
    lines = body.splitlines()
    owning = [l for l in lines if OWNER_LINE.match(l)]
    for line in owning + lines:
        found = pattern.findall(line)
        if found:
            return found[-1].upper()
    for line in owning:
        if KEYS_ONLY.match(line):
            return ANY_KEY.findall(line)[-1].upper()
    m = SUBJECT_KEY.search(lines[0]) if lines else None
    return m.group(1) if m else None


def log(spec, pattern, *extra):
    """[(sha, parents, subject, issue)] for each commit of `git log spec`, oldest first."""
    out = git("log", "--reverse", *extra, "--format=%H%x1f%P%x1f%s%x1f%B%x1e", spec).stdout
    found = []
    for entry in out.split("\x1e"):
        if "\x1f" not in entry:
            continue
        sha, parents, subject, body = entry.split("\x1f", 3)
        found.append((sha.strip(), parents.split(), subject.strip(), owner(body, pattern)))
    return found


# What a merge on the pile is, when it is passed over (MAST-60).
ON_MAIN = "brings main in"
JOIN = "joins work the pile already holds"


def plain_join(sha, parents):
    """Whether merge `sha` holds exactly what git makes of its two parents by itself: no line added,
    changed or dropped by hand. git says so by building the merge again (merge-tree, git 2.38 or
    newer) and comparing the files. A merge git could not make by itself, one of more than two
    parents, and a git too old to say are all not plain."""
    if len(parents) != 2:
        return False
    made = git("merge-tree", "--write-tree", parents[0], parents[1], check=False)
    tree = git("rev-parse", "--verify", "-q", sha + "^{tree}", check=False).stdout.strip()
    return made.returncode == 0 and bool(tree) and made.stdout.split()[:1] == [tree]


def pile(pattern, head):
    """[(sha, subject, issue, merge)] for each commit of `head` past main, oldest first. `merge` says
    what a merge that is passed over is, and is empty for every other commit. Two kinds are passed
    over, and neither belongs to an issue. One whose other parents are all on main brings in only work
    main already holds, such as a hotfix (INFRA-286). One that is a plain join (MAST-60) is made when a worker merges the landing
    branch into its own before it pushes: every commit it joins is on the pile and is checked here by
    itself, and the merge adds nothing to them. A merge someone edited by hand is neither: it holds a
    change of its own, so it is a worker's commit like any other and must name its issue. A red batch
    puts nothing on the pile (INFRA-288: its bad change is fixed on top), so every other commit is a
    worker's."""
    found = []
    for sha, parents, subject, issue in log("{}..{}".format(tracking(MAIN), head), pattern):
        merge = ""
        if len(parents) > 1:
            if all(is_ancestor(p, tracking(MAIN)) for p in parents[1:]):
                merge = ON_MAIN
            elif plain_join(sha, parents):
                merge = JOIN
        found.append((sha, subject, None if merge else issue, merge))
    return found


def is_merge(sha):
    return len(git("rev-list", "--parents", "-n", "1", sha).stdout.split()) > 2


def starter_on(branch):
    """Stop unless the starter on the pile's branch starts on a go and on nothing else (s3-C1)."""
    path = project_fact.STARTER_FILE
    text = git("show", "{}:{}".format(tracking(branch), path), check=False).stdout
    starts = gate.triggers(text)
    if "workflow_dispatch" not in starts or "push" in starts:
        raise Stop("The starter on {}, {}, is the older one: it runs on every push to landing and a go cannot "
                   "start it, so nothing starts. Run /masthead:setup to write it again (batch.py write), and land "
                   "it with the person's OK for the change to .github/.".format(branch, path))


def fetch(branch):
    """Read main and the pile's branch from GitHub. False when GitHub has no such branch."""
    git("fetch", "--quiet", "--no-tags", REMOTE, "+refs/heads/{0}:refs/remotes/{1}/{0}".format(MAIN, REMOTE))
    if git("fetch", "--quiet", "--no-tags", REMOTE,
           "+refs/heads/{0}:refs/remotes/{1}/{0}".format(branch, REMOTE), check=False).returncode == 0:
        return True
    if git("ls-remote", "--exit-code", "--heads", REMOTE, branch, check=False).returncode == 2:
        git("update-ref", "-d", tracking(branch), check=False)
        return False
    raise Stop("Could not read {} from GitHub, so nothing starts.".format(branch))


def base(branch):
    """The branch a worker rebases onto before it lands on the pile, and what to do next (INFRA-286)."""
    present = fetch(branch)
    if branch == HOTFIX and (not present or is_ancestor(tracking(HOTFIX), tracking(MAIN))):
        return "{}/{}".format(REMOTE, MAIN), ("No hotfix waits on {0}, so rebase onto main, then land with "
                                              "git push origin HEAD:{0}.".format(HOTFIX))
    if not present:
        return "{}/{}".format(REMOTE, MAIN), ("GitHub has no {0} yet, so rebase onto main; your push of "
                                              "HEAD:{0} makes it.".format(branch))
    return "{}/{}".format(REMOTE, branch), "Rebase onto it, then land with git push origin HEAD:{}.".format(branch)


def merge_main_into(branch, head, pattern):
    """One merge of main into the pile's head, made with no checkout (INFRA-286). Stops on a
    conflict, and on a change to the CI checks the push check would refuse (INFRA-274)."""
    # git speaks the person's language, and the conflict lines are read by their English word, so this
    # one call runs in English (r2-J2).
    r = subprocess.run(["git", "merge-tree", "--write-tree", "--messages", head, tracking(MAIN)],
                       capture_output=True, text=True, env=dict(os.environ, LC_ALL="C", LANGUAGE="C"))
    if r.returncode == 1:
        # git stops on any kind of conflict, so the stop gives git's own line for each one rather than
        # guess the kind, and lists no file name of its own: git's working names are in neither branch
        # (s3-2, msg-go).
        said = [l.strip() for l in r.stdout.splitlines() if l.startswith("CONFLICT")]
        raise Stop("Main and {0} cannot be put together on their own, for example where both change the same "
                   "lines, or one deletes or renames a file the other changes. So the go cannot bring main into {0}, "
                   "and nothing starts. A worker merges origin/main into {0} by hand and lands the merge, then say go "
                   "again. git said:\n{1}".format(branch, "\n".join("  " + l for l in said) or "  nothing more"))
    if r.returncode != 0:
        raise Stop("git could not merge main into {}: {}".format(branch, (r.stderr or r.stdout).strip()))
    tree = r.stdout.split()[0]
    issues = []
    for _, _, _, issue in log("{}..{}".format(head, tracking(MAIN)), pattern, "--no-merges"):
        if issue and issue not in issues:
            issues.append(issue)
    subject = "Bring main into {} for the go".format(branch) + (" ({})".format(", ".join(issues)) if issues else "")
    sha = git("commit-tree", tree, "-p", head, "-p", tracking(MAIN), "-m", subject).stdout.strip()
    check = subprocess.run([sys.executable, CI_CHECK], input=sha + "\n", capture_output=True, text=True)
    if check.returncode != 0:
        raise Stop("The merge of main into {0} changes the CI checks in a way neither side did alone, and the push "
                   "check refuses that without the person's OK, so nothing was pushed and nothing starts. A worker "
                   "merges origin/main into {0} by hand, with the OK line, and lands it. The check said:\n{1}".format(
                       branch, (check.stdout or check.stderr).strip()))
    return sha


def check_pile(commits, keys, name, branch):
    """Stop when the pile holds a commit of an issue the go did not name, or of none."""
    if not any(not merge for _, _, _, merge in commits):
        raise Stop("{} holds nothing main does not, so there is nothing to test and nothing starts.".format(
            branch.capitalize()))
    strays = [(sha, subject, issue) for sha, subject, issue, merge in commits if not merge and issue not in keys]
    if not strays:
        return
    lines = ["{} holds {} commit{} outside {}, so nothing starts. A run tests all of {}, and a green "
             "run moves main to all of it, so these would go to main too:".format(
                 branch.capitalize(), len(strays), "" if len(strays) == 1 else "s", name, branch)]
    lines += ["  {} {} ({})".format(sha[:9], subject, issue or "names no issue") for sha, subject, issue in strays]
    named = sorted({issue for _, _, issue in strays if issue})
    if named:
        lines.append("To send them to main as well, say go again with {} named too.".format(" ".join(named)))
    if any(issue is None for _, _, issue in strays):
        lines.append("A commit that names no issue goes nowhere until someone finds whose it is.")
    for sha, _, issue in strays:
        if issue is None and is_merge(sha):
            lines.append("{} is a merge that changes something neither side of it holds, or that git could not "
                         "make by itself, so it is not passed over as a plain join. Its worker rebases onto the "
                         "landing branch in place of merging it; a merge that must stay ends its subject with its "
                         "issue's key.".format(sha[:9]))
    raise Stop("\n".join(lines))


def check_graph(head, branch):
    """Stop when the pile changes, against main, what no agent may change in the work graph (MAST-59): a
    check, an item's file, the record. The push gate refuses the same thing at each landing; this is the
    last look before a green run would carry it to main."""
    try:
        refused = graph.guard(tracking(MAIN), head, git("rev-parse", "--show-toplevel").stdout.strip())
    except graph.Stop as stop:
        raise Stop("The work graph on {} cannot be read, so nothing starts: {}".format(branch, stop))
    if refused:
        raise Stop("\n".join(
            ["{} changes the work graph in a way no agent may, so nothing starts:".format(branch.capitalize())]
            + ["  " + line for line in refused]
            + ["Its worker puts back what was changed, on top, and lands that; then say go again."]))


# ---- Never test the same commit twice (INFRA-287) ------------------------------
# A job of the starter's run is named for the starter's job first: "plan / plan", "gate / <the Gate's
# job>", "move / move". What a job ended as, when that end proves nothing passed.
NOT_PASSED = ("failure", "cancelled", "timed_out", "startup_failure", "action_required", "stale")
RED = ("failure", "timed_out")


def part_of(job):
    return (job.get("name") or "").split(" / ", 1)[0].strip()


def gh_json(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode != 0:
        return None, (r.stderr or r.stdout).strip()
    try:
        return json.loads(r.stdout or "null"), None
    except ValueError:
        return None, "gh {} did not answer with JSON".format(" ".join(args[:2]))


def runs_for(head, branch):
    """The batch runs GitHub holds for `head` on the pile's branch, newest first, or (None, why) when it cannot say."""
    runs, error = gh_json("run", "list", "--workflow", STARTER, "--branch", branch, "--event", "workflow_dispatch",
                          "--json", "databaseId,headSha,status,conclusion,createdAt", "--limit", "50")
    if error:
        return None, error
    runs = [r for r in (runs or []) if isinstance(r, dict) and r.get("headSha") == head]
    return sorted(runs, key=lambda r: r.get("createdAt") or "", reverse=True), None


def verdict(jobs):
    """What a finished batch run proved about its commit: "moved-not" (the Gate passed and only the move
    failed), "red" (a Gate job failed), or None (it proved nothing: its plan stopped, or it was cancelled)."""
    by_part = {}
    for job in jobs or []:
        by_part.setdefault(part_of(job), []).append(job.get("conclusion"))
    plan, gate_jobs, move = by_part.get("plan", []), by_part.get("gate", []), by_part.get("move", [])
    if not plan or any(c != "success" for c in plan):
        return None
    if any(c in RED for c in gate_jobs):
        return "red"
    # A Gate job GitHub skips by its own `if:` in a batch run (one keyed on a pull request, or on main)
    # leaves the Gate passed, as `needs.gate.result` reads it; at least one Gate job must have run (s1-1).
    others = [c for part, ends in by_part.items() if part != "move" for c in ends]
    if "success" in gate_jobs and all(c in ("success", "skipped") for c in gate_jobs) \
            and not any(c in NOT_PASSED for c in others) and any(c in NOT_PASSED for c in move):
        return "moved-not"
    return None


# GitHub lists a run a few seconds after the go starts it, so the go also remembers, in the repository's
# own git folder, which commit it last started a run for and when (J1). A go for that commit inside this
# many seconds, while GitHub lists no run made since, starts nothing.
GO_MARKER = "masthead-batch-go.json"
JUST_STARTED = 300


def marker_path():
    folder = git("rev-parse", "--path-format=absolute", "--git-common-dir", check=False).stdout.strip()
    return os.path.join(folder, GO_MARKER) if folder else None


def remember_go(head):
    path = marker_path()
    if not path:
        return
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"sha": head, "at": time.time()}, handle)
    except OSError:
        pass


def started_moments_ago(head, runs):
    """Seconds since this checkout's last go started a run for `head`, when GitHub lists no run made since; else None."""
    path = marker_path()
    try:
        with open(path or "", encoding="utf-8") as handle:
            said = json.load(handle)
        at = float(said["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    ago = time.time() - at
    if said.get("sha") != head or not 0 <= ago < JUST_STARTED:
        return None
    for run in runs:
        try:
            made = datetime.datetime.fromisoformat((run.get("createdAt") or "").replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        if made >= at - 5:
            return None
    return int(ago)


def earlier(head, branch):
    """Stop, or rerun only a move, when GitHub already holds a batch run for `head` on `branch`. Returns True
    when it started the move again, False when a new run should start."""
    # GitHub not answering starts nothing: a new run could test a commit that already passed (s1-J1).
    runs, error = runs_for(head, branch)
    if runs is None:
        raise Stop("GitHub did not list the earlier batch runs ({}), so the go cannot tell whether {} was tested "
                   "already, and nothing starts. Say go again in a minute.".format(error, head[:9]))
    for run in runs:
        if run.get("status") != "completed":
            raise Stop("Batch run {} is already testing {} at {} ({}). A second go would test the same commit "
                       "again, so nothing starts. Watch it: gh run watch {}".format(
                           run.get("databaseId"), branch, head[:9], run.get("status") or "waiting",
                           run.get("databaseId")))
    ago = started_moments_ago(head, runs)
    if ago is not None:
        raise Stop("A go for {} started a batch run {} seconds ago, moments ago, and GitHub does not list it yet. A "
                   "second run would test the same commit again, so nothing starts. Watch it: gh run list --workflow "
                   "{} --event workflow_dispatch --branch {} --limit 1".format(head[:9], ago, STARTER, branch))
    for run in runs:
        found, error = gh_json("run", "view", str(run.get("databaseId")), "--json", "jobs")
        if error or not isinstance(found, dict):
            raise Stop("GitHub did not show batch run {} of {} ({}), so the go cannot tell whether that run "
                       "already tested it, and nothing starts. Say go again in a minute.".format(
                           run.get("databaseId"), head[:9], error or "no jobs in its answer"))
        said = verdict(found.get("jobs"))
        if said == "red":
            raise Stop("Batch run {} already tested landing at {}, and its Gate went red. Nothing has landed since, "
                       "so nothing starts: a second run would test the same commit again. Read it to find the change "
                       "that turned it red: python3 ${{CLAUDE_PLUGIN_ROOT}}/skills/work-on/red-run.py {}".format(
                           run.get("databaseId"), head[:9], run.get("databaseId")))
        if said == "moved-not":
            r = subprocess.run(["gh", "run", "rerun", str(run.get("databaseId")), "--failed"],
                               capture_output=True, text=True)
            if r.returncode != 0:
                raise Stop("Batch run {} already passed the Gate on {}, but its move of main failed, and GitHub did "
                           "not run the move again: {}\nNothing starts, so the Gate does not test the same commit "
                           "again. Tell the person.".format(run.get("databaseId"), head[:9],
                                                             (r.stderr or r.stdout).strip()))
            # Running a move again starts no run, and GitHub already lists this one, so nothing is
            # remembered: the next go reads this same run (r2-C1).
            print("Batch run {} already passed the Gate on {}; only its move of main failed. Its move runs again, "
                  "with no Gate run: gh run watch {}".format(run.get("databaseId"), head[:9], run.get("databaseId")))
            return True
    return False


def declared_inputs(branch):
    """The inputs the starter on the pile's branch declares under `on: workflow_dispatch: inputs:`."""
    text = git("show", "{}:{}".format(tracking(branch), project_fact.STARTER_FILE), check=False).stdout
    lines = [gate.strip_comment(l) for l in text.splitlines()]
    for i, line in enumerate(lines):
        if re.match(r"""^(on|'on'|"on"|true)\s*:""", line):
            for j, key, _ in gate.keys(lines, gate.children(lines, i)):
                if key == "workflow_dispatch":
                    for k, sub, _ in gate.keys(lines, gate.children(lines, j)):
                        if sub == "inputs":
                            return {name for _, name, _ in gate.keys(lines, gate.children(lines, k))}
    return set()


def after_red(head, branch):
    """The `since` and `rerun` inputs for a go that follows a red batch run (MAST-67), or {} for a go as before.

    Robert, December 3, 2026, answered "YES." to: "it reruns only the piece that failed, plus any piece that
    reads a file the fix changed." When the last finished batch run on the pile went red in its Gate and its
    commit is under the pile's head, the go names that commit and the jobs that failed in it; the repo's Gate
    decides what runs from them. A starter that does not declare both inputs gets neither, so its run is
    never refused, and a GitHub that does not answer leaves the go as before."""
    if not {"since", "rerun"} <= declared_inputs(branch):
        return {}
    runs, error = gh_json("run", "list", "--workflow", STARTER, "--branch", branch, "--event", "workflow_dispatch",
                          "--status", "completed", "--json", "databaseId,headSha,createdAt", "--limit", "20")
    runs = sorted([r for r in (runs or []) if isinstance(r, dict)], key=lambda r: r.get("createdAt") or "",
                  reverse=True)
    if error or not runs:
        return {}
    last = runs[0]
    since = last.get("headSha") or ""
    if not since or since == head or not is_ancestor(since, head):
        return {}
    found, error = gh_json("run", "view", str(last.get("databaseId")), "--json", "jobs")
    if error or not isinstance(found, dict) or verdict(found.get("jobs")) != "red":
        return {}
    failed = [job.get("name") for job in found.get("jobs") or [] if job.get("conclusion") in RED and job.get("name")]
    return {"since": since, "rerun": json.dumps(failed)}


def starter_skips_documents(branch):
    """Whether the starter on the pile's branch skips the Gate for a pile of only documents (INFRA-287)."""
    text = git("show", "refs/remotes/{}/{}:{}".format(REMOTE, branch, project_fact.STARTER_FILE), check=False).stdout
    return "needs.plan.outputs.test" in text


def unchecked(top, head):
    """In a project that lands first and checks after, a batch starts only from the last checked pile, so main
    never takes an item the pile check has not passed (MAST-77)."""
    if not graph.checks_after(top):
        return
    if fetch(graph.GREEN) and rev(tracking(graph.GREEN)) == head:
        return
    raise Stop("Landing's newest commit, {}, has not passed the pile check, so nothing starts. Run pile-check.py "
               "first, then say go again.".format(head[:9]))


def go(argv):
    milestone, check_only, hotfix, want_base, words = None, False, False, False, []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--milestone":
            if i + 1 >= len(argv) or not argv[i + 1].strip():
                raise Stop("--milestone needs the milestone's name.")
            milestone = argv[i + 1].strip()
            i += 2
            continue
        if arg == "--check":
            check_only = True
        elif arg == "--hotfix":
            hotfix = True
        elif arg == "--base":
            want_base = True
        elif arg in ("-h", "--help"):
            print(__doc__.strip())
            return 0
        elif arg.startswith("--"):
            raise Stop("Unknown option {}.".format(arg))
        else:
            words.append(arg)
        i += 1
    branch = HOTFIX if hotfix else LANDING
    if hotfix and milestone:
        raise Stop("A hotfix has its own pile and is not part of a milestone; name only its issues with --hotfix.")

    try:
        top = project_fact.repo_root(None, os.getcwd())
    except project_fact.RepoUnclear as unclear:
        raise Stop(str(unclear))
    os.chdir(top)
    if want_base:
        ref, what = base(branch)
        print(ref)
        print(what, file=sys.stderr)
        return 0

    keys = keys_of(words)
    name = ("hotfix " + " ".join(keys)) if hotfix else (
        "milestone {}".format(milestone) if milestone else "issues " + " ".join(keys))
    fetch(LANDING)
    if project_fact.ships(top) != project_fact.SHIPS_BATCH:
        raise Stop("This repository has no batch run: landing on GitHub holds no {} starter with a stored Gate, so "
                   "nothing starts. Run /masthead:setup to opt in, or start the Gate on landing by hand."
                   .format(STARTER))
    if hotfix and not fetch(HOTFIX):
        raise Stop("GitHub has no {0} branch, so there is no hotfix to send and nothing starts. The hotfix's worker "
                   "lands it with git push origin HEAD:{0} first.".format(HOTFIX))
    pattern = key_pattern(keys, project_fact.linear_team(top))

    for attempt in range(1, PUSH_TRIES + 1):
        starter_on(branch)
        head = rev(tracking(branch))
        if branch == LANDING:
            unchecked(top, head)
        commits = pile(pattern, head)
        check_pile(commits, keys, name, branch)
        behind = not is_ancestor(tracking(MAIN), head)
        if not behind:
            break
        # --check makes the merge too, pushing nothing, so it promises a merge only the go could make (s3-1).
        merged = merge_main_into(branch, head, pattern)
        if check_only:
            break
        push = git("push", "--quiet", REMOTE, "{}:refs/heads/{}".format(merged, branch), check=False)
        if push.returncode == 0:
            git("update-ref", tracking(branch), merged)
            print("Main held work {} did not, so the go brought main into {} with one merge, {}.".format(
                branch, branch, merged[:9]))
            head, commits = merged, pile(pattern, merged)
            break
        moved = fetch(branch) and rev(tracking(branch)) != head
        if not moved:
            raise Stop("GitHub refused the merge of main into {}: {}\nNothing starts.".format(
                branch, (push.stderr or push.stdout).strip()))
        if attempt == PUSH_TRIES:
            raise Stop("{} moved each time the go pushed its merge of main, {} times, so nothing starts. Say go again "
                       "once workers stop landing.".format(branch.capitalize(), PUSH_TRIES))
        print("{} moved while the go pushed its merge of main; checking the new pile and trying again.".format(
            branch.capitalize()))

    check_graph(head, branch)
    carried = [k for k in keys if any(issue == k for _, _, issue, _ in commits)]
    absent = [k for k in keys if k not in carried]
    print("The pile for {}: {} commit{} on {} past main, up to {}.".format(
        name, len(commits), "" if len(commits) == 1 else "s", branch, head[:9]))
    for sha, subject, issue, merge in commits:
        print("  {} {} ({})".format(sha[:9], subject, merge or issue))
    if absent:
        print("Nothing on the pile for {}: already on main, or not landed yet.".format(" ".join(absent)))
    main_ref = "refs/remotes/{}/{}".format(REMOTE, MAIN)
    only_documents = project_fact.documents_only(top, main_ref, head)
    if only_documents:
        if starter_skips_documents(branch):
            print("The pile changes only documents since main, as main's .claude/gate.json names them, so the run "
                  "moves main with no Gate run.")
        else:
            print("The pile changes only documents since main, but the starter on {} is older and runs the "
                  "Gate anyway. Run /masthead:setup to write it again (batch.py write), with the person's OK for the "
                  "change to .github/.".format(branch))
    if check_only:
        if behind:
            print("Main holds work {} does not; a go first brings main into {} with one merge.".format(branch, branch))
        print("Checked only; nothing started.")
        return 0
    if earlier(head, branch):
        return 0

    follows = after_red(head, branch)
    extra = [arg for key, value in follows.items() for arg in ("-f", "{}={}".format(key, value))]
    r = subprocess.run(["gh", "workflow", "run", STARTER, "--ref", branch,
                        "-f", "pile=" + name, "-f", "issues=" + " ".join(carried), "-f", "sha=" + head, *extra],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise Stop("GitHub did not start the batch run: {}\nGitHub starts a workflow by hand only when its file is "
                   "also on the default branch, so the starter must be on main, as well as on landing, before the "
                   "first go. If main lacks {}, put it there once, as setup's step 5 says, then say go again."
                   .format((r.stderr or r.stdout).strip(), project_fact.STARTER_FILE))
    remember_go(head)
    if follows:
        print("This go follows the red batch run at {}, so the run measures from there and reruns {}.".format(
            follows["since"], follows["rerun"]))
    print("Started one batch run on {} at {} for {}. Main moves to {} only when it is green.".format(
        branch, head[:9], name, head[:9]))
    print("Watch it: gh run list --workflow {} --event workflow_dispatch --branch {} --limit 1".format(STARTER, branch))
    return 0


def main(argv):
    try:
        return go(argv)
    except Stop as stop:
        print(str(stop), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
