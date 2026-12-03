#!/usr/bin/env python3
"""Linear issue MAST-59: the work graph's claims and its guard, the two places a failure hides.

Each case builds a throwaway repository (a bare "GitHub" remote and one checkout
per worker), lands a small graph on `landing`, and runs the real
skills/work-on/graph.py as a worker would.

Scenario 2: two workers claim the same item, both push their claim file, git
refuses the second, and that worker picks another item. The second worker's
push is made to lose for real: a pre-push hook in its checkout lets the first
worker's claim land after the second has committed and before its push arrives,
so the refusal is git's own and not a check the script ran beforehand.

Scenario 3: an agent that edits a check, or deletes an item's file, is refused
when it tries to land that. The guard is run the way the push gate and the go
run it: `graph.py guard --base <what landed>`.

Run from anywhere: python3 hooks/tests/work-graph-test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
GRAPH = os.path.join(PLUGIN, "skills", "work-on", "graph.py")

passed = 0
failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: {}{}".format(name, "\n      " + detail.replace("\n", "\n      ") if detail else ""))


def clean_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k not in (
        "CLAUDE_PROJECT_DIR", "MASTHEAD_WORKSPACE")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.com",
               GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.com")
    return env


def sh(cwd, *args, ok=True):
    r = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, env=clean_env())
    if ok and r.returncode != 0:
        raise RuntimeError("{} failed in {}:\n{}{}".format(" ".join(args), cwd, r.stdout, r.stderr))
    return r


def graph(cwd, *args):
    return sh(cwd, sys.executable, GRAPH, *args, ok=False)


class World:
    """A bare remote whose `landing` holds one chapter of four items, and a checkout per worker."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="masthead-graph-test-")
        self.remote = os.path.join(self.root, "remote.git")
        sh(self.root, "git", "init", "--quiet", "--bare", "--initial-branch=main", self.remote)
        seed = self.clone("seed")
        with open(os.path.join(seed, "README.md"), "w") as handle:
            handle.write("A product.\n")
        sh(seed, "git", "add", "README.md")
        sh(seed, "git", "commit", "--quiet", "-m", "Start (KOR-1)")
        sh(seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main")
        sh(seed, "git", "switch", "--quiet", "-c", "landing")
        for item, extra in (
                ("save-from-the-ai-tool", []),
                ("write-the-summary", []),
                ("pull-out-action-items", []),
                ("chapter-check", ["--outcome", "--needs", "write-the-summary,pull-out-action-items"])):
            r = graph(seed, "add", "save-the-call", item, "--title", item.replace("-", " "),
                      "--check", "Given a saved call, When {} runs, Then it shows.".format(item),
                      "--issue", "KOR-12", *extra)
            assert r.returncode == 0, r.stdout + r.stderr
        sh(seed, "git", "add", "graph")
        sh(seed, "git", "commit", "--quiet", "-m", "Set up the graph for save-the-call (KOR-12)")
        sh(seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/landing")
        self.seed = seed

    def clone(self, name):
        path = os.path.join(self.root, name)
        sh(self.root, "git", "clone", "--quiet", self.remote, path)
        return path

    def worker(self, name):
        path = self.clone(name)
        sh(path, "git", "fetch", "--quiet", "origin", "+refs/heads/landing:refs/remotes/origin/landing")
        sh(path, "git", "switch", "--quiet", "-c", name + "-work", "origin/landing")
        return path

    def landed(self, path):
        r = sh(self.root, "git", "--git-dir", self.remote, "show", "landing:" + path, ok=False)
        return r.stdout if r.returncode == 0 else None

    def end(self):
        shutil.rmtree(self.root, ignore_errors=True)


def lose_the_race(world, loser, winner, winners_item):
    """Make `loser`'s next push lose: its pre-push hook, once, has `winner` claim `winners_item` first."""
    marker = os.path.join(world.root, "raced-" + os.path.basename(loser))
    log = os.path.join(world.root, "race.log")
    hook = os.path.join(loser, ".git", "hooks", "pre-push")
    with open(hook, "w") as handle:
        handle.write("""#!/bin/sh
[ -e "{marker}" ] && exit 0
: > "{marker}"
unset $(git rev-parse --local-env-vars)
cd "{winner}" && "{python}" "{graph}" claim {item} --as worker-a >> "{log}" 2>&1
echo "winner exit $?" >> "{log}"
exit 0
""".format(marker=marker, winner=winner, python=sys.executable, graph=GRAPH, item=winners_item, log=log))
    os.chmod(hook, 0o755)
    return log


def scenario_2_same_item():
    world = World()
    try:
        a, b = world.worker("a"), world.worker("b")
        log = lose_the_race(world, b, a, "write-the-summary")
        r = graph(b, "claim", "write-the-summary", "--as", "worker-b")
        race = open(log).read() if os.path.exists(log) else "(the hook never ran)"
        check("2: the first worker's claim landed while the second was pushing", "winner exit 0" in race, race)
        check("2: git refused the second worker's push", "git refused the push" in r.stdout, r.stdout + r.stderr)
        check("2: the second worker's claim is lost, exit 3", r.returncode == 3, r.stdout + r.stderr)
        check("2: it is told who holds the item and to pick another",
              "claimed by worker-a" in r.stdout and "Pick another item" in r.stdout, r.stdout)
        check("2: the claim on landing names the first worker only",
              world.landed("graph/claims/write-the-summary.txt") == "worker-a\n",
              repr(world.landed("graph/claims/write-the-summary.txt")))
        commits = sh(world.root, "git", "--git-dir", world.remote, "log", "--format=%s", "landing").stdout
        check("2: landing holds one claim commit for the item, naming its issue",
              commits.count("Claim write-the-summary") == 1
              and "Claim write-the-summary for worker-a (KOR-12)" in commits, commits)
        # The second worker picks another item from the ready list.
        sh(b, "git", "merge", "--quiet", "--ff-only", "origin/landing")
        ready = graph(b, "ready").stdout
        check("2: the lost item is off the ready list", "write-the-summary" not in ready
              and "pull-out-action-items" in ready, ready)
        r = graph(b, "claim", "pull-out-action-items", "--as", "worker-b")
        check("2: the second worker claims another item", r.returncode == 0
              and world.landed("graph/claims/pull-out-action-items.txt") == "worker-b\n", r.stdout + r.stderr)
        status = json.loads(world.landed("graph/save-the-call/pull-out-action-items.json"))["status"]
        check("2: the claimed item's file says claimed", status == "claimed", status)
    finally:
        world.end()


def scenario_2_other_item():
    world = World()
    try:
        a, b = world.worker("a"), world.worker("b")
        log = lose_the_race(world, b, a, "write-the-summary")
        r = graph(b, "claim", "pull-out-action-items", "--as", "worker-b")
        race = open(log).read() if os.path.exists(log) else "(the hook never ran)"
        check("2: a push refused over another worker's item is tried again and wins",
              "winner exit 0" in race and "git refused the push" in r.stdout and r.returncode == 0,
              race + r.stdout + r.stderr)
        check("2: both claims are on landing",
              world.landed("graph/claims/write-the-summary.txt") == "worker-a\n"
              and world.landed("graph/claims/pull-out-action-items.txt") == "worker-b\n")
    finally:
        world.end()


def scenario_2_stale_checkout():
    world = World()
    try:
        a, b = world.worker("a"), world.worker("b")
        r = graph(a, "claim", "write-the-summary", "--as", "worker-a")
        check("2: a first claim succeeds", r.returncode == 0, r.stdout + r.stderr)
        r = graph(b, "claim", "write-the-summary", "--as", "worker-b")
        check("2: a worker whose checkout is behind cannot claim a taken item", r.returncode == 3, r.stdout)
        r = graph(b, "claim", "chapter-check", "--as", "worker-b")
        check("2: an item still waiting on others cannot be claimed", r.returncode == 3
              and "waiting" in r.stdout, r.stdout)
        check("2: the worker's own branch and files are left as they were",
              sh(b, "git", "status", "--porcelain").stdout == ""
              and sh(b, "git", "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == "b-work")
    finally:
        world.end()


def guard(world, path):
    return graph(path, "guard", "--base", "origin/landing")


def edit_item(path, name, **fields):
    full = os.path.join(path, "graph", "save-the-call", name + ".json")
    with open(full) as handle:
        item = json.load(handle)
    item.update(fields)
    with open(full, "w") as handle:
        json.dump(item, handle, indent=1)
        handle.write("\n")


def commit_all(path, message="Work (KOR-12)"):
    sh(path, "git", "add", "-A")
    sh(path, "git", "commit", "--quiet", "-m", message)


def refused(name, change, word):
    """`change` edits a worker's checkout; landing it must be refused with `word` in the reason."""
    world = World()
    try:
        w = world.worker("w")
        change(w)
        commit_all(w)
        r = guard(world, w)
        check("3: " + name, r.returncode == 1 and word in r.stdout, r.stdout + r.stderr)
    finally:
        world.end()


def scenario_3():
    refused("an edited check is refused",
            lambda w: edit_item(w, "write-the-summary", check="Then anything shows."), "changes its check")
    refused("an edited outcome check is refused",
            lambda w: edit_item(w, "chapter-check", check="Then it compiles."), "changes its check")
    refused("an outcome check whose mark is taken off is refused",
            lambda w: edit_item(w, "chapter-check", outcome=False), "changes its outcome")
    refused("an item moved to another issue is refused",
            lambda w: edit_item(w, "write-the-summary", issue="KOR-99"), "changes its issue")
    refused("a deleted item file is refused",
            lambda w: sh(w, "git", "rm", "--quiet", "graph/save-the-call/write-the-summary.json"), "is gone")
    refused("a renamed item file is refused",
            lambda w: sh(w, "git", "mv", "graph/save-the-call/write-the-summary.json",
                         "graph/save-the-call/write-a-summary.json"), "is gone")
    refused("an outcome check marked dropped by hand is refused",
            lambda w: edit_item(w, "chapter-check", status="dropped", dropped_reason="too hard"),
            "never dropped")
    refused("an item dropped with no reason is refused",
            lambda w: edit_item(w, "write-the-summary", status="dropped"), "no reason")
    refused("a deleted log entry is refused",
            lambda w: sh(w, "sh", "-c", "git rm --quiet \"$(git ls-files 'graph/save-the-call/log/*' | head -1)\""),
            "is gone")
    refused("a status the graph does not have is refused",
            lambda w: edit_item(w, "write-the-summary", status="passing"), "has the status")
    refused("an outcome mark rewritten as 1, which reads as true and is not, is refused",
            lambda w: edit_item(w, "chapter-check", outcome=1), "changes its outcome")

    def point_elsewhere(name):
        def change(w):
            os.makedirs(os.path.join(w, ".claude"), exist_ok=True)
            with open(os.path.join(w, ".claude", name), "w") as handle:
                json.dump({"env": {"PROJECT_GRAPH_DIR": "plans"}}, handle)
            edit_item(w, "write-the-summary", check="Then anything shows.")
        return change
    refused("an edited check is refused when the same commit names another graph folder",
            point_elsewhere("settings.json"), "changes its check")
    refused("an edited check is refused when a local setting names another graph folder",
            point_elsewhere("settings.local.json"), "changes its check")

    world = World()
    try:
        w = world.worker("w")
        other = world.worker("other")
        r = graph(other, "claim", "pull-out-action-items", "--as", "other")
        assert r.returncode == 0, r.stdout + r.stderr
        sh(w, "git", "fetch", "--quiet", "origin", "+refs/heads/landing:refs/remotes/origin/landing")
        r = guard(world, w)
        check("3: a branch behind landing is not told another worker's claim is gone", r.returncode == 0,
              r.stdout + r.stderr)
    finally:
        world.end()

    world = World()
    try:
        w = world.worker("w")
        r = graph(w, "claim", "write-the-summary", "--as", "w", "--pile", "main")
        check("3: a claim goes onto a pile and never onto main", r.returncode == 1 and "neither" in r.stdout
              and world.landed("graph/claims/write-the-summary.txt") is None, r.stdout + r.stderr)
    finally:
        world.end()

    world = World()
    try:
        w = world.worker("w")
        r = graph(w, "drop", "chapter-check", "--reason", "too hard")
        check("3: the drop command itself refuses an outcome check", r.returncode == 1
              and "never dropped" in r.stdout, r.stdout)
        # Everything an agent may do: claim, add work found mid-task, link, finish, drop with a reason.
        assert graph(w, "claim", "write-the-summary", "--as", "worker-w").returncode == 0
        sh(w, "git", "merge", "--quiet", "--ff-only", "origin/landing")
        base = sh(w, "git", "rev-parse", "origin/landing~1").stdout.strip()
        r = graph(w, "add", "save-the-call", "long-calls-time-out", "--title", "Long calls time out",
                  "--check", "Given a three hour call, When it is saved, Then the summary arrives.",
                  "--issue", "KOR-12", "--found-during", "write-the-summary")
        check("3: work found mid-task is added and linked back", r.returncode == 0, r.stdout + r.stderr)
        assert graph(w, "link", "chapter-check", "--needs", "long-calls-time-out").returncode == 0
        r = graph(w, "done", "write-the-summary", "--note", "The summary keeps the source.")
        check("3: a claimed item is marked done", r.returncode == 0, r.stdout + r.stderr)
        r = graph(w, "done", "pull-out-action-items")
        check("3: an item nobody claimed cannot be marked done", r.returncode == 1, r.stdout)
        assert graph(w, "drop", "long-calls-time-out", "--reason", "Covered by KOR-40.").returncode == 0
        commit_all(w)
        r = graph(w, "guard", "--base", base)
        check("3: claiming, adding, linking, finishing and dropping with a reason all pass the guard",
              r.returncode == 0, r.stdout + r.stderr)
        log = graph(w, "log", "save-the-call").stdout
        check("3: the progress log tells the story in order",
              "claimed by worker-w" in log and "added while on write-the-summary" in log
              and "write-the-summary done" in log and "dropped: Covered by KOR-40." in log, log)
        listing = graph(w, "list").stdout
        check("3: a dropped item is still listed, and its need still holds its chapter check",
              "long-calls-time-out\tdropped" in listing and "chapter-check\twaiting" in listing, listing)
    finally:
        world.end()


def scenario_4_packet():
    world = World()
    try:
        w = world.worker("w")
        r = graph(w, "packet", "write-the-summary")
        line = [l for l in r.stdout.splitlines() if l.startswith("Write it to ")]
        check("4: the packet's place is named", r.returncode == 0 and len(line) == 1, r.stdout + r.stderr)
        path = line[0][len("Write it to "):]
        r = graph(w, "packet-check", "write-the-summary")
        check("4: a packet not yet built is refused", r.returncode == 1, r.stdout)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        parts = ["The story and chapter", "The person's decisions", "Past failures", "Code nearby",
                 "Decision record lines"]
        with open(path, "w") as handle:
            handle.write("".join("## {}\nfound\n\n".format(p) for p in parts[:4]))
        r = graph(w, "packet-check", "write-the-summary")
        check("4: a packet missing a part is refused, and the part is named", r.returncode == 1
              and "Decision record lines" in r.stdout, r.stdout)
        with open(path, "a") as handle:
            handle.write("## {}\nADR-1, Decision 2.\n".format(parts[4]))
        r = graph(w, "packet-check", "write-the-summary")
        check("4: a packet with its five parts passes", r.returncode == 0, r.stdout + r.stderr)
        sh(w, "git", "add", "-A")
        status = sh(w, "git", "status", "--porcelain", "--untracked-files=all").stdout
        check("4: no part of the packet can be staged or committed", status == "", status)
    finally:
        world.end()


def main():
    scenario_2_same_item()
    scenario_2_other_item()
    scenario_2_stale_checkout()
    scenario_3()
    scenario_4_packet()
    print("{} passed, {} failed".format(passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
