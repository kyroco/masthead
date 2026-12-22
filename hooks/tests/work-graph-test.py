#!/usr/bin/env python3
"""the work graph's claims and its guard, the two places a failure hides.

Each case builds a throwaway repository (a bare "GitHub" remote and one checkout
per worker), lands a small graph on `landing`, and runs the real
skills/work-on/graph.py as a worker would.

MAST-145 S1 to S8: a worker claims an item by pushing its own task branch,
item-<item>, and never pushes to the shared branch. Two claims of one item race
for real: a pre-push hook in the loser's checkout pushes the other claim first.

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

import own_tmp  # noqa: F401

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
    """A bare remote whose shared branch holds one chapter of four items, and a checkout per worker. The
    repository lands through Landfall, so the shared branch is `landing`; with `pull_request` it ships the
    pull request way, and with `lands_on_main` its Landfall lands on main: in both, `landing` is a leftover with
    no graph, and the graph is on `main`."""

    def __init__(self, pull_request=False, lands_on_main=False):
        self.shared = "main" if pull_request or lands_on_main else "landing"
        self.root = tempfile.mkdtemp(prefix="masthead-graph-test-")
        self.remote = os.path.join(self.root, "remote.git")
        sh(self.root, "git", "init", "--quiet", "--bare", "--initial-branch=main", self.remote)
        seed = self.clone("seed")
        with open(os.path.join(seed, "README.md"), "w") as handle:
            handle.write("A product.\n")
        sh(seed, "git", "add", "README.md")
        if not pull_request:
            os.makedirs(os.path.join(seed, ".claude"))
            with open(os.path.join(seed, ".claude", "settings.json"), "w") as handle:
                json.dump({"env": dict({"PROJECT_LANDFALL": "on"},
                                       **({"PROJECT_LANDFALL_BRANCH": "main"} if lands_on_main else {}))}, handle)
            sh(seed, "git", "add", ".claude")
        sh(seed, "git", "commit", "--quiet", "-m", "Start (DEF-1)")
        sh(seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main")
        if self.shared == "main":
            # A landing branch left from before, with no graph on it: main is still the one read.
            sh(seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/landing")
        else:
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
        sh(seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/" + self.shared)
        self.seed = seed

    def clone(self, name):
        path = os.path.join(self.root, name)
        sh(self.root, "git", "clone", "--quiet", self.remote, path)
        return path

    def worker(self, name):
        path = self.clone(name)
        ref = "refs/remotes/origin/" + self.shared
        sh(path, "git", "fetch", "--quiet", "origin", "+refs/heads/{}:{}".format(self.shared, ref))
        sh(path, "git", "switch", "--quiet", "-c", name + "-work", ref)
        return path

    def landed(self, path, branch=None):
        r = sh(self.root, "git", "--git-dir", self.remote, "show", "{}:{}".format(branch or self.shared, path),
               ok=False)
        return r.stdout if r.returncode == 0 else None

    def tip(self, branch=None):
        r = sh(self.root, "git", "--git-dir", self.remote, "rev-parse", "--verify", "--quiet",
               "refs/heads/" + (branch or self.shared), ok=False)
        return r.stdout.strip() or None

    def end(self):
        shutil.rmtree(self.root, ignore_errors=True)


def lose_the_race(world, loser, winner, item):
    """Make `loser`'s next push lose: its pre-push hook, once, has `winner` claim `item` first."""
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
""".format(marker=marker, winner=winner, python=sys.executable, graph=GRAPH, item=item, log=log))
    os.chmod(hook, 0o755)
    return log


def claimed_on_task_branch(label, world, checkout, item="write-the-summary"):
    """MAST-145 S1, S7 and S8: the claim puts the item's task branch on the remote with the claim file
    naming the worker, pushes nothing to the shared branch, and every worker then sees the item held."""
    before = world.tip()
    r = graph(checkout, "claim", item, "--as", "worker-w")
    other = world.worker("other-" + label.replace(" ", "-"))
    listed = graph(other, "list").stdout
    check(label + ": the claim is its own task branch on the remote, and the shared branch is untouched",
          r.returncode == 0
          and world.landed("graph/claims/{}.txt".format(item), "item-" + item) == "worker-w\n"
          and world.tip() == before
          and "{}\tclaimed by worker-w".format(item) in listed, r.stdout + r.stderr + listed)


def scenario_1_7_8_claim():
    world = World()
    try:
        claimed_on_task_branch("MAST-145 S1", world, world.worker("w"))
    finally:
        world.end()
    world = World(pull_request=True)
    try:
        claimed_on_task_branch("MAST-145 S7", world, world.worker("w"))
    finally:
        world.end()
    world = World(lands_on_main=True)
    try:
        w = world.worker("w")
        claimed_on_task_branch("MAST-164 S2", world, w)
    finally:
        world.end()
    world = World(lands_on_main=True)
    try:
        # The leftover landing still holds the graph, so only the setting stops the defer.
        sh(world.seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/landing")
        tips = lambda: sh(world.root, "git", "--git-dir", world.remote, "for-each-ref", "refs/heads").stdout
        before = tips()
        r = graph(world.worker("w"), "defer", "save-the-call", "--to", "4.5", "--reason", "Moved to 4.5 by the person.")
        check("MAST-164 S3: a defer, which pushes to the shared branch itself, moves nothing where Landfall lands on main",
              r.returncode != 0 and tips() == before, r.stdout + r.stderr)
    finally:
        world.end()
    world = World()
    try:
        # A Project thread works in a shallow clone of one branch.
        thread = os.path.join(world.root, "thread")
        sh(world.root, "git", "clone", "--quiet", "--depth", "1", "--single-branch", "--branch", "landing",
           "file://" + world.remote, thread)
        claimed_on_task_branch("MAST-145 S8", world, thread)
    finally:
        world.end()


def scenario_2_race():
    world = World()
    try:
        a, b = world.worker("a"), world.worker("b")
        before = world.tip()
        log = lose_the_race(world, b, a, "write-the-summary")
        lost = graph(b, "claim", "write-the-summary", "--as", "worker-b")
        race = open(log).read() if os.path.exists(log) else "(the hook never ran)"
        other = graph(b, "claim", "pull-out-action-items", "--as", "worker-b")
        check("MAST-145 S2: of two claims of one item, the first wins, the second gets exit 3 and claims another",
              "winner exit 0" in race and lost.returncode == 3 and other.returncode == 0
              and world.landed("graph/claims/write-the-summary.txt", "item-write-the-summary") == "worker-a\n"
              and world.landed("graph/claims/pull-out-action-items.txt", "item-pull-out-action-items")
              == "worker-b\n"
              and world.tip() == before
              and sh(b, "git", "status", "--porcelain").stdout == ""
              and sh(b, "git", "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == "b-work",
              race + lost.stdout + other.stdout + other.stderr)
    finally:
        world.end()


def scenario_3_held_not_ready():
    world = World()
    try:
        assert graph(world.worker("a"), "claim", "write-the-summary", "--as", "worker-a").returncode == 0
        b = world.worker("b")
        ready, listed = graph(b, "ready"), graph(b, "list")
        check("MAST-145 S3: a held item is not listed ready, and its holder is named",
              ready.returncode == 0 and "write-the-summary" not in ready.stdout
              and "pull-out-action-items" in ready.stdout
              and "write-the-summary\tclaimed by worker-a" in listed.stdout, ready.stdout + listed.stdout)
    finally:
        world.end()


def scenario_4_hand_in():
    world = World()
    try:
        sh(world.seed, "git", "pull", "--quiet", "--ff-only", "origin", "landing")
        assert graph(world.seed, "add", "share-it", "share-the-summary", "--title", "Share the summary", "--check",
                     "Given a summary, When it is shared, Then the team sees it.", "--issue", "DEF-13",
                     "--needs", "write-the-summary").returncode == 0
        commit_all(world.seed, "Add share-the-summary (DEF-13)")
        sh(world.seed, "git", "push", "--quiet", "origin", "HEAD:landing")
        w = world.worker("w")
        assert graph(w, "claim", "write-the-summary", "--as", "worker-w").returncode == 0
        # Landfall gives the worker a folder holding the newest shared branch, not the claim's own commit.
        with open(os.path.join(w, "summary.txt"), "w") as handle:
            handle.write("The summary.\n")
        done = graph(w, "done", "write-the-summary", "--note", "Summary written.")
        commit_all(w, "Write the summary (DEF-12)")
        # Landfall puts the hand-in on the task branch in place of what it held, and lands it on the shared
        # branch. The test does both with plain pushes.
        sh(w, "git", "push", "--quiet", "origin", "--delete", "item-write-the-summary")
        sh(w, "git", "push", "--quiet", "origin", "HEAD:refs/heads/item-write-the-summary")
        sh(w, "git", "push", "--quiet", "origin", "HEAD:refs/heads/landing")
        landed = sh(world.root, "git", "--git-dir", world.remote, "show", "--name-only", "--format=",
                    "landing").stdout
        item = json.loads(world.landed("graph/save-the-call/write-the-summary.json") or "{}")
        ready = graph(world.worker("next"), "ready").stdout
        check("MAST-145 S4: the code and the done mark land together, and the item that waited on it is ready",
              done.returncode == 0 and "summary.txt" in landed
              and "graph/save-the-call/write-the-summary.json" in landed and item.get("status") == "done"
              and world.landed("graph/claims/write-the-summary.txt") == "worker-w\n"
              and any(line.endswith("-write-the-summary-claimed.txt") for line in landed.splitlines())
              and "share-the-summary" in ready and "write-the-summary" not in ready,
              done.stdout + done.stderr + landed + ready)
    finally:
        world.end()


def released(label, world, by):
    r = graph(by, "release", "write-the-summary", "--reason", "Cannot finish it.")
    ready = graph(world.worker("after-" + label[-2:]), "ready").stdout
    check(label + ": the task branch is gone from the remote and the item is ready again",
          r.returncode == 0 and world.tip("item-write-the-summary") is None and "write-the-summary" in ready
          and sh(by, "git", "status", "--porcelain").stdout == "", r.stdout + r.stderr + ready)


def scenario_5_6_release():
    world = World()
    try:
        w = world.worker("w")
        assert graph(w, "claim", "write-the-summary", "--as", "worker-w").returncode == 0
        released("MAST-145 S5", world, w)
    finally:
        world.end()
    world = World()
    try:
        assert graph(world.worker("w"), "claim", "write-the-summary", "--as", "worker-w").returncode == 0
        # The worker's session ended; its foreman releases the item from a checkout of its own.
        released("MAST-145 S6", world, world.worker("foreman"))
    finally:
        world.end()
    world = World()
    try:
        # This worker handed its work in before its session ended, and it has not landed yet.
        w = world.worker("w")
        assert graph(w, "claim", "write-the-summary", "--as", "worker-w").returncode == 0
        sh(w, "git", "switch", "--quiet", "-c", "item-write-the-summary", "origin/item-write-the-summary")
        with open(os.path.join(w, "summary.txt"), "w") as handle:
            handle.write("The summary.\n")
        commit_all(w, "Write the summary (DEF-12)")
        sh(w, "git", "push", "--quiet", "origin", "HEAD:refs/heads/item-write-the-summary")
        handed_in = world.tip("item-write-the-summary")
        r = graph(world.worker("foreman"), "release", "write-the-summary", "--reason", "worker-w ended")
        check("MAST-145 S6: a task branch holding work that has not landed is not released",
              r.returncode == 1 and world.tip("item-write-the-summary") == handed_in, r.stdout + r.stderr)
    finally:
        world.end()


def guard(world, path):
    return graph(path, "guard", "--base", "origin/landing")


def pushed(path):
    """What the push gate says of a push of this checkout's work branch."""
    command = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": path,
               "tool_input": {"command": "git push origin w-work"}}
    return subprocess.run(["bash", os.path.join(PLUGIN, "hooks", "hard-gate.sh")], cwd=path, input=json.dumps(command),
                          capture_output=True, text=True, env=dict(clean_env(), CLAUDE_PROJECT_DIR=path))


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

    # MAST-164: a repository on the landing way names main as Landfall's branch while landing still holds the plan.
    for moved in (False, True):
        world = World()
        try:
            if moved:
                sh(world.seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main")
            w = world.worker("w")
            with open(os.path.join(w, ".claude", "settings.json"), "w") as handle:
                json.dump({"env": {"PROJECT_LANDFALL": "on", "PROJECT_LANDFALL_BRANCH": "main"}}, handle)
            commit_all(w)
            honest = pushed(w)
            edit_item(w, "write-the-summary", check="Then anything shows.")
            commit_all(w)
            weakened = pushed(w)
            check("MAST-164 S2: with main named and the plan {}, the push gate refuses an edited check and nothing "
                  "else".format("on main" if moved else "still on landing"),
                  honest.returncode == 0 and weakened.returncode == 2 and "write-the-summary" in weakened.stderr,
                  honest.stderr + weakened.stderr)
        finally:
            world.end()
    world = World(lands_on_main=True)
    try:
        # main holds all of an old landing, and an item changed on main since. A shallow clone cannot see the first part.
        sh(world.seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/landing")
        edit_item(world.seed, "write-the-summary", check="Then the summary shows, by the person's ruling.")
        commit_all(world.seed)
        sh(world.seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main")
        thread = os.path.join(world.root, "thread")
        sh(world.root, "git", "clone", "--quiet", "--depth", "1", "file://" + world.remote, thread)
        sh(thread, "git", "switch", "--quiet", "-c", "w-work")
        with open(os.path.join(thread, "summary.txt"), "w") as handle:
            handle.write("The summary.\n")
        commit_all(thread)
        r = pushed(thread)
        check("MAST-164 S2: an old landing does not stop an honest push from a shallow clone", r.returncode == 0, r.stderr)
    finally:
        world.end()

    world = World()
    try:
        w = world.worker("w")
        other = world.worker("other")
        r = graph(other, "add", "save-the-call", "long-calls-time-out", "--title", "Long calls time out",
                  "--check", "Given a three hour call, When it is saved, Then the summary arrives.",
                  "--issue", "DEF-12")
        assert r.returncode == 0, r.stdout + r.stderr
        commit_all(other)
        sh(other, "git", "push", "--quiet", "origin", "HEAD:landing")
        sh(w, "git", "fetch", "--quiet", "origin", "+refs/heads/landing:refs/remotes/origin/landing")
        r = guard(world, w)
        check("3: a branch behind landing is not told another worker's landed item is gone", r.returncode == 0,
              r.stdout + r.stderr)
    finally:
        world.end()

    world = World()
    try:
        w = world.worker("w")
        # Everything an agent may do: claim, add work found mid-task, link, finish, drop with a reason.
        assert graph(w, "claim", "write-the-summary", "--as", "worker-w").returncode == 0
        sh(w, "git", "merge", "--quiet", "--ff-only", "origin/item-write-the-summary")
        base = sh(w, "git", "rev-parse", "origin/landing").stdout.strip()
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
    sh(f, "git", "merge", "--quiet", "--ff-only", "origin/item-save-from-the-ai-tool")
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
    scenario_1_7_8_claim()
    scenario_2_race()
    scenario_3_held_not_ready()
    scenario_4_hand_in()
    scenario_5_6_release()
    scenario_3()
    scenario_4_packet()
    print("{} passed, {} failed".format(passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
