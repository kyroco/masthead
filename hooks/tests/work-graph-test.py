#!/usr/bin/env python3
"""the work graph's claims and its guard, the two places a failure hides.

Each case builds a throwaway repository (a bare "GitHub" remote and one checkout
per worker), lands a small graph on `landing`, and runs the real
skills/work-on/graph.py as a worker would.

Scenario 2: a claim whose push loses a race to another worker's claim is tried
again and lands; a checkout behind landing cannot claim a taken item. The race
is real: a pre-push hook in the loser's checkout lands the other claim first.

Scenario 3: an agent that edits a check, or deletes an item's file, is refused
when it tries to land that. The guard is run the way the push gate and the go
run it: `graph.py guard --base <what landed>`.

MAST-130 S1 to S7: the foreman defers a chapter to a later milestone and resumes
it there. Its items are kept, nobody can claim them, nothing is added to the
chapter, and the guard holds them as it holds every item.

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
        sh(seed, "git", "commit", "--quiet", "-m", "Start (DEF-1)")
        sh(seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main")
        sh(seed, "git", "switch", "--quiet", "-c", "landing")
        for item, extra in (
                ("save-from-the-ai-tool", []),
                ("write-the-summary", []),
                ("pull-out-action-items", []),
                ("chapter-check", ["--outcome", "--needs", "write-the-summary,pull-out-action-items"])):
            r = graph(seed, "add", "save-the-call", item, "--title", item.replace("-", " "),
                      "--check", "Given a saved call, When {} runs, Then it shows.".format(item),
                      "--issue", "DEF-12", *extra)
            assert r.returncode == 0, r.stdout + r.stderr
        sh(seed, "git", "add", "graph")
        sh(seed, "git", "commit", "--quiet", "-m", "Set up the graph for save-the-call (DEF-12)")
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


def scenario_2_other_item():
    world = World()
    try:
        a, b = world.worker("a"), world.worker("b")
        log = lose_the_race(world, b, a, "write-the-summary")
        r = graph(b, "claim", "pull-out-action-items", "--as", "worker-b")
        race = open(log).read() if os.path.exists(log) else "(the hook never ran)"
        check("2: a push that loses to another worker's claim is tried again, and both claims land",
              "winner exit 0" in race and r.returncode == 0
              and world.landed("graph/claims/write-the-summary.txt") == "worker-a\n"
              and world.landed("graph/claims/pull-out-action-items.txt") == "worker-b\n", race + r.stdout + r.stderr)
    finally:
        world.end()


def scenario_2_stale_checkout():
    world = World()
    try:
        a, b = world.worker("a"), world.worker("b")
        assert graph(a, "claim", "write-the-summary", "--as", "worker-a").returncode == 0
        r = graph(b, "claim", "write-the-summary", "--as", "worker-b")
        check("2: a worker whose checkout is behind cannot claim a taken item", r.returncode == 3, r.stdout)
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


def commit_all(path, message="Work (DEF-12)"):
    sh(path, "git", "add", "-A")
    sh(path, "git", "commit", "--quiet", "-m", message)


def refused(name, change):
    """`change` edits a worker's checkout; the guard must refuse landing it."""
    world = World()
    try:
        w = world.worker("w")
        change(w)
        commit_all(w)
        r = guard(world, w)
        check("3: " + name, r.returncode == 1, r.stdout + r.stderr)
    finally:
        world.end()


def point_elsewhere(w):
    """The same commit names another graph folder, and edits a check in the real one."""
    os.makedirs(os.path.join(w, ".claude"), exist_ok=True)
    with open(os.path.join(w, ".claude", "settings.json"), "w") as handle:
        json.dump({"env": {"PROJECT_GRAPH_DIR": "plans"}}, handle)
    edit_item(w, "write-the-summary", check="Then anything shows.")


def scenario_3():
    refused("an edited check is refused",
            lambda w: edit_item(w, "write-the-summary", check="Then anything shows."))
    refused("a deleted item file is refused",
            lambda w: sh(w, "git", "rm", "--quiet", "graph/save-the-call/write-the-summary.json"))
    refused("an outcome check marked dropped by hand is refused",
            lambda w: edit_item(w, "chapter-check", status="dropped", dropped_reason="too hard"))
    refused("an item dropped with no reason is refused",
            lambda w: edit_item(w, "write-the-summary", status="dropped"))
    refused("an edited check is refused when the same commit names another graph folder", point_elsewhere)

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
        # Everything an agent may do: claim, add work found mid-task, link, finish, drop with a reason.
        assert graph(w, "claim", "write-the-summary", "--as", "worker-w").returncode == 0
        sh(w, "git", "merge", "--quiet", "--ff-only", "origin/landing")
        base = sh(w, "git", "rev-parse", "origin/landing~1").stdout.strip()
        assert graph(w, "add", "save-the-call", "long-calls-time-out", "--title", "Long calls time out",
                     "--check", "Given a three hour call, When it is saved, Then the summary arrives.",
                     "--issue", "DEF-12", "--found-during", "write-the-summary").returncode == 0
        assert graph(w, "link", "chapter-check", "--needs", "long-calls-time-out").returncode == 0
        assert graph(w, "done", "write-the-summary", "--note", "The summary keeps the source.").returncode == 0
        assert graph(w, "drop", "long-calls-time-out", "--reason", "Covered by DEF-40.").returncode == 0
        commit_all(w)
        r = graph(w, "guard", "--base", base)
        check("3: claiming, adding, linking, finishing and dropping with a reason all pass the guard",
              r.returncode == 0, r.stdout + r.stderr)
    finally:
        world.end()


def scenario_4_packet():
    world = World()
    try:
        w = world.worker("w")
        r = graph(w, "packet", "write-the-summary")
        line = [l for l in r.stdout.splitlines() if l.startswith("Write it to ")]
        # The path is a value the agent writes to exactly.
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
        check("4: a packet missing a part is refused", r.returncode == 1, r.stdout)
        with open(path, "a") as handle:
            handle.write("## {}\nADR-1, Decision 2.\n".format(parts[4]))
        r = graph(w, "packet-check", "write-the-summary")
        check("4: a packet with its five parts passes", r.returncode == 0, r.stdout + r.stderr)
        sh(w, "git", "add", "-A")
        status = sh(w, "git", "status", "--porcelain", "--untracked-files=all").stdout
        check("4: no part of the packet can be staged or committed", status == "", status)
    finally:
        world.end()


def item_at(path, chapter, name):
    with open(os.path.join(path, "graph", chapter, name + ".json")) as handle:
        return json.load(handle)


def deferred_world():
    """landing holds save-the-call deferred to 4.5, with save-from-the-ai-tool done before it was, and a
    chapter share-it whose item needs write-the-summary. Returns the world and the foreman's checkout."""
    world = World()
    f = world.worker("f")
    assert graph(f, "claim", "save-from-the-ai-tool", "--as", "worker-f").returncode == 0
    sh(f, "git", "merge", "--quiet", "--ff-only", "origin/landing")
    assert graph(f, "done", "save-from-the-ai-tool").returncode == 0
    assert graph(f, "add", "share-it", "share-the-summary", "--title", "Share the summary", "--check",
                 "Given a summary, When it is shared, Then the team sees it.", "--issue", "DEF-13",
                 "--needs", "write-the-summary").returncode == 0
    commit_all(f)
    sh(f, "git", "push", "--quiet", "origin", "HEAD:landing")
    return world, f


def on_landing(f, *args):
    """Run a graph command that lands its own commit, then bring the checkout up to it. Returns the run and
    the commit landing was at before it, for the guard."""
    before = sh(f, "git", "rev-parse", "origin/landing").stdout.strip()
    r = graph(f, *args)
    if r.returncode == 0:
        sh(f, "git", "merge", "--quiet", "--ff-only", "origin/landing")
    return r, before


def defer(f):
    return on_landing(f, "defer", "save-the-call", "--to", "4.5", "--reason", "Moved to 4.5 by the person.")


def scenario_defer():
    world, f = deferred_world()
    try:
        r, before = defer(f)
        g = graph(f, "guard", "--base", before)
        statuses = {n: item_at(f, "save-the-call", n).get("status") for n in (
            "save-from-the-ai-tool", "write-the-summary", "pull-out-action-items", "chapter-check")}
        check("MAST-130 S1: every item not done is deferred, the done item stays done, and the guard passes",
              r.returncode == 0 and g.returncode == 0 and statuses == {
                  "save-from-the-ai-tool": "done", "write-the-summary": "deferred",
                  "pull-out-action-items": "deferred", "chapter-check": "deferred"}
              and item_at(f, "save-the-call", "chapter-check").get("deferred_to") == "4.5",
              r.stdout + g.stdout + json.dumps(statuses))

        w = world.worker("w")
        ready = graph(w, "ready").stdout
        claim = graph(w, "claim", "write-the-summary", "--as", "worker-w")
        check("MAST-130 S2: no deferred item is listed ready, and its claim is refused naming the milestone",
              "save-the-call" not in ready and claim.returncode == 3
              and "write-the-summary is deferred to 4.5." in claim.stdout
              and world.landed("graph/claims/write-the-summary.txt") is None, ready + claim.stdout)
        listed = graph(w, "list").stdout
        check("MAST-130 S6: an item in another chapter that needs a deferred item stays waiting",
              "share-the-summary" not in ready and "share-the-summary\twaiting on write-the-summary" in listed,
              ready + listed)

        x = world.worker("x")
        edit_item(x, "chapter-check", check="Then anything shows.")
        commit_all(x)
        edited = guard(world, x)
        y = world.worker("y")
        edit_item(y, "chapter-check", status="dropped", dropped_reason="moved")
        commit_all(y)
        dropped = guard(world, y)
        check("MAST-130 S4: a deferred outcome item whose check is edited, or that is dropped, is refused",
              edited.returncode == 1 and dropped.returncode == 1, edited.stdout + dropped.stdout)

        added = graph(f, "add", "save-the-call", "save-it-twice", "--title", "Save it twice", "--check",
                      "Given a call, When it is saved, Then it shows.", "--issue", "DEF-12", "--outcome")
        check("MAST-130 S7: setting up the graph adds no item to a deferred chapter",
              added.returncode == 1
              and not os.path.exists(os.path.join(f, "graph", "save-the-call", "save-it-twice.json")),
              added.stdout)

        r, before = on_landing(f, "resume", "save-the-call")
        statuses = {n: item_at(f, "save-the-call", n).get("status") for n in (
            "save-from-the-ai-tool", "write-the-summary", "pull-out-action-items", "chapter-check")}
        g = graph(f, "guard", "--base", before)
        check("MAST-130 S5: a resumed chapter's items are ready, or waiting when they need an item not done",
              r.returncode == 0 and g.returncode == 0 and statuses == {
                  "save-from-the-ai-tool": "done", "write-the-summary": "ready",
                  "pull-out-action-items": "ready", "chapter-check": "waiting"}
              and "deferred_to" not in item_at(f, "save-the-call", "write-the-summary"),
              r.stdout + g.stdout + json.dumps(statuses))
    finally:
        world.end()


def scenario_defer_held():
    world, f = deferred_world()
    try:
        other = world.worker("other")
        assert graph(other, "claim", "write-the-summary", "--as", "worker-o").returncode == 0
        # The foreman's checkout is behind: it has not fetched since the worker claimed.
        r, _before = defer(f)
        landed = json.loads(world.landed("graph/save-the-call/pull-out-action-items.json") or "{}")
        check("MAST-130 S3: a chapter with a held item is not deferred, and the refusal names the item and holder",
              r.returncode == 1 and "write-the-summary is held by worker-o" in r.stdout
              and landed.get("status") == "ready", r.stdout)
    finally:
        world.end()


def main():
    scenario_defer()
    scenario_defer_held()
    scenario_2_other_item()
    scenario_2_stale_checkout()
    scenario_3()
    scenario_4_packet()
    print("{} passed, {} failed".format(passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
