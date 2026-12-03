#!/usr/bin/env python3
"""Linear issue INFRA-373: piles, where a failure would hide behind a green batch.

Each case builds a throwaway repository (a bare "GitHub" remote and a checkout
per session) and runs the real skills/work-on/pile.py and graph.py as a
foreman and a worker would.

Scenario 4: a milestone with one issue not done. Its other issues are on the
pile, and nothing of it reaches landing. Once the last one is done the pile
lands in one move.

Scenario 5: main moves under an open pile. The catch-up builds a fresh pile
branch from the new main, the item that conflicts goes back to ready with its
check as it was, the others come across, and the old pile branch is unchanged.

Scenario 6: a pile whose project is not continuously deployed is whole, and
still does not land until the person's go.

Run from anywhere: python3 hooks/tests/pile-test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
PILE = os.path.join(PLUGIN, "skills", "work-on", "pile.py")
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


def pile(cwd, *args):
    return sh(cwd, sys.executable, PILE, *args, ok=False)


def add(cwd, name):
    """A worker adds to the pile: the check, then the plain push it prints, as the worker runs it."""
    r = pile(cwd, "add", name)
    if r.returncode != 0:
        return r
    line = [l.strip() for l in r.stdout.splitlines() if l.strip().startswith("git push ")]
    if len(line) != 1:
        raise RuntimeError("pile.py add printed no push line:\n" + r.stdout)
    return sh(cwd, *line[0].split(), ok=False)


def graph(cwd, *args):
    return sh(cwd, sys.executable, GRAPH, *args, ok=False)


class World:
    """A bare remote whose main and landing agree, and one checkout per session."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="masthead-pile-test-")
        self.remote = os.path.join(self.root, "remote.git")
        sh(self.root, "git", "init", "--quiet", "--bare", "--initial-branch=main", self.remote)
        self.seed = self.clone("seed")
        self.write(self.seed, "README.md", "A product.\n")
        self.write(self.seed, "shared.txt", "one\ntwo\nthree\n")
        sh(self.seed, "git", "add", "-A")
        sh(self.seed, "git", "commit", "--quiet", "-m", "Start (KOR-1)")
        sh(self.seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main", "HEAD:refs/heads/landing")

    def clone(self, name):
        path = os.path.join(self.root, name)
        sh(self.root, "git", "clone", "--quiet", self.remote, path)
        return path

    @staticmethod
    def write(cwd, name, text):
        full = os.path.join(cwd, name)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)

    def ref(self, name):
        r = sh(self.root, "git", "--git-dir", self.remote, "rev-parse", "--verify", "-q", "refs/heads/" + name, ok=False)
        return r.stdout.strip() if r.returncode == 0 else None

    def show(self, ref, path):
        r = sh(self.root, "git", "--git-dir", self.remote, "show", "{}:{}".format(ref, path), ok=False)
        return r.stdout if r.returncode == 0 else None

    def worker(self, name, branch):
        path = self.clone(name)
        sh(path, "git", "fetch", "--quiet", "origin", "+refs/heads/{0}:refs/remotes/origin/{0}".format(branch))
        sh(path, "git", "switch", "--quiet", "-c", name + "-work", "origin/" + branch)
        return path

    def end(self):
        shutil.rmtree(self.root, ignore_errors=True)


def work(world, cwd, name, text, subject):
    world.write(cwd, name, text)
    sh(cwd, "git", "add", "-A")
    sh(cwd, "git", "commit", "--quiet", "-m", subject)
    return sh(cwd, "git", "rev-parse", "HEAD").stdout.strip()


def scenario_4_whole_only():
    world = World()
    try:
        r = pile(world.seed, "open", "calls", "--issue", "KOR-12", "--issue", "KOR-13")
        check("4: the foreman opens a pile for the milestone's two issues", r.returncode == 0, r.stdout + r.stderr)
        check("4: the pile is its own branch, and landing has not moved",
              world.ref("pile/calls/1") is not None and world.ref("landing") == world.ref("main"), r.stdout)
        record = json.loads(world.show("pile/calls/1", ".claude/piles/calls.json") or "{}")
        check("4: the pile's record names its issues", record.get("issues") == ["KOR-12", "KOR-13"], str(record))
        r = pile(world.seed, "open", "calls", "--issue", "KOR-12")
        check("4: a second pile of the same name is refused", r.returncode == 1 and "already open" in r.stdout, r.stdout)

        a = world.worker("a", "pile/calls/1")
        work(world, a, "summary.txt", "the summary\n", "Write the summary (KOR-12)")
        before = world.ref("pile/calls/1")
        r = pile(a, "add", "calls")
        check("4: pile.py add pushes nothing itself: it prints the plain push, which the push check then reads",
              r.returncode == 0 and world.ref("pile/calls/1") == before
              and "    git push origin HEAD:pile/calls/1" in r.stdout, r.stdout + r.stderr)
        r = add(a, "calls")
        check("4: a worker adds its commits to the pile", r.returncode == 0 and world.ref("pile/calls/1") != before,
              r.stdout + r.stderr)
        check("4: nothing of the milestone is on landing while one issue is not done",
              world.ref("landing") == world.ref("main") and world.show("landing", "summary.txt") is None)
        r = pile(world.seed, "land", "calls")
        check("4: landing the pile with one issue not done is refused",
              r.returncode == 1 and "is not whole" in r.stdout and "Nothing on the pile for KOR-13" in r.stdout, r.stdout)
        check("4: and landing still holds nothing of it", world.ref("landing") == world.ref("main"))

        b = world.worker("b", "pile/calls/1")
        work(world, b, "stray.txt", "x\n", "Something else (KOR-99)")
        add(b, "calls")
        work(world, b, "actions.txt", "the action items\n", "Pull out action items (KOR-13)")
        add(b, "calls")
        r = pile(world.seed, "land", "calls")
        check("4: a commit of an issue the record does not name keeps the pile off landing",
              r.returncode == 1 and "KOR-99" in r.stdout and world.ref("landing") == world.ref("main"), r.stdout)
    finally:
        world.end()

    world = World()
    try:
        pile(world.seed, "open", "calls", "--issue", "KOR-12", "--issue", "KOR-13")
        a = world.worker("a", "pile/calls/1")
        work(world, a, "summary.txt", "the summary\n", "Write the summary (KOR-12)")
        work(world, a, "actions.txt", "the action items\n", "Pull out action items (KOR-13)")
        add(a, "calls")
        head = world.ref("pile/calls/1")
        r = pile(world.seed, "land", "calls")
        check("4: once the last issue is done the pile lands", r.returncode == 0, r.stdout + r.stderr)
        check("4: in one move: landing is the pile's last commit", world.ref("landing") == head, r.stdout)
        r = pile(world.seed, "land", "calls")
        check("4: landing it again is a no-op", r.returncode == 0 and "already on landing" in r.stdout, r.stdout)

        # A standalone issue, a fix included, has a pile of its own and lands alone.
        pile(world.seed, "open", "kor-20", "--issue", "KOR-20")
        f = world.worker("f", "pile/kor-20/1")
        work(world, f, "fix.txt", "fixed\n", "Fix the save (KOR-20)")
        add(f, "kor-20")
        r = pile(world.seed, "land", "kor-20")
        check("4: a standalone issue's pile holds what landing holds and lands alone",
              r.returncode == 0 and world.show("landing", "fix.txt") == "fixed\n", r.stdout + r.stderr)
    finally:
        world.end()


def scenario_4_graph_items():
    """With a work graph, an item of the pile's issue that is not done keeps the pile off landing."""
    world = World()
    try:
        pile(world.seed, "open", "calls", "--issue", "KOR-12")
        a = world.worker("a", "pile/calls/1")
        for item in ("write-the-summary", "pull-out-action-items"):
            r = graph(a, "add", "save-the-call", item, "--title", item, "--check",
                      "Given a saved call, When {} runs, Then it shows.".format(item), "--issue", "KOR-12")
            assert r.returncode == 0, r.stdout + r.stderr
        sh(a, "git", "add", "graph")
        sh(a, "git", "commit", "--quiet", "-m", "Set up the graph for save-the-call (KOR-12)")
        add(a, "calls")
        r = graph(a, "claim", "write-the-summary", "--as", "worker-a", "--pile", "pile/calls/1")
        check("4: a claim goes onto the pile, not onto landing",
              r.returncode == 0 and world.show("pile/calls/1", "graph/claims/write-the-summary.txt") is not None
              and world.ref("landing") == world.ref("main"), r.stdout + r.stderr)
        sh(a, "git", "pull", "--quiet", "--rebase", "origin", "pile/calls/1")
        graph(a, "done", "write-the-summary")
        work(world, a, "summary.txt", "the summary\n", "Write the summary (KOR-12)\n\nItem: write-the-summary")
        add(a, "calls")
        r = pile(world.seed, "land", "calls")
        check("4: a graph item of the pile's issue that is not done keeps the whole pile off landing",
              r.returncode == 1 and "pull-out-action-items (KOR-12) is ready" in r.stdout
              and world.ref("landing") == world.ref("main"), r.stdout)
        r = graph(a, "claim", "write-the-summary", "--as", "worker-b", "--pile", "hotfix")
        check("4: a claim onto anything but a pile or landing is refused", r.returncode == 1 and "neither" in r.stdout,
              r.stdout)
    finally:
        world.end()


def scenario_5_catch_up():
    world = World()
    try:
        pile(world.seed, "open", "calls", "--issue", "KOR-12")
        a = world.worker("a", "pile/calls/1")
        for item in ("item-a", "item-b", "item-c"):
            r = graph(a, "add", "save-the-call", item, "--title", item, "--check",
                      "Given a saved call, When {} runs, Then it shows.".format(item), "--issue", "KOR-12")
            assert r.returncode == 0, r.stdout + r.stderr
        sh(a, "git", "add", "graph")
        sh(a, "git", "commit", "--quiet", "-m", "Set up the graph for save-the-call (KOR-12)")
        add(a, "calls")
        for item, name, text in (("item-a", "a.txt", "a\n"), ("item-b", "shared.txt", "one\nTWO from the pile\nthree\n"),
                                 ("item-c", "c.txt", "c\n")):
            r = graph(a, "claim", item, "--as", "worker-a", "--pile", "pile/calls/1")
            assert r.returncode == 0, r.stdout + r.stderr
            sh(a, "git", "pull", "--quiet", "--rebase", "origin", "pile/calls/1")
            work(world, a, name, text, "Build {} (KOR-12)\n\nItem: {}".format(item, item))
            if item == "item-b":
                work(world, a, "b-more.txt", "more of b\n", "More of item-b (KOR-12)\n\nItem: item-b")
            graph(a, "done", item)
            sh(a, "git", "add", "-A")
            sh(a, "git", "commit", "--quiet", "-m", "Mark {} done (KOR-12)\n\nItem: {}".format(item, item))
            r = add(a, "calls")
            assert r.returncode == 0, r.stdout + r.stderr
        old = world.ref("pile/calls/1")
        before = json.loads(world.show(old, "graph/save-the-call/item-b.json"))

        # Main moves: another piece of work changes the same line item-b changed, and ships.
        other = world.worker("other", "landing")
        moved = work(world, other, "shared.txt", "one\nTWO from main\nthree\n", "Change the shared line (KOR-30)")
        sh(other, "git", "push", "--quiet", "origin", "HEAD:refs/heads/landing", "HEAD:refs/heads/main")

        r = add(a, "calls")
        out = os.path.join(world.root, "caught-up.json")
        r = pile(world.seed, "catch-up", "--out", out)
        check("5: the catch-up runs", r.returncode == 0, r.stdout + r.stderr)
        new = world.ref("pile/calls/2")
        check("5: it builds a fresh pile branch", new is not None, r.stdout)
        check("5: the old pile branch is unchanged, kept as the record", world.ref("pile/calls/1") == old)
        ancestor = sh(world.root, "git", "--git-dir", world.remote, "merge-base", "--is-ancestor", moved, new or "HEAD",
                      ok=False)
        check("5: the fresh branch starts from the new main", ancestor.returncode == 0)
        check("5: the items that still fit came across", world.show("pile/calls/2", "a.txt") == "a\n"
              and world.show("pile/calls/2", "c.txt") == "c\n")
        check("5: the item that conflicts did not, nor the later commit of the same item",
              world.show("pile/calls/2", "shared.txt") == "one\nTWO from main\nthree\n"
              and world.show("pile/calls/2", "b-more.txt") is None)
        after = json.loads(world.show("pile/calls/2", "graph/save-the-call/item-b.json") or "{}")
        check("5: the item that conflicts is back to ready", after.get("status") == "ready", str(after))
        check("5: against the same fixed check", after.get("check") == before.get("check")
              and after.get("issue") == before.get("issue"), str(after))
        for item in ("item-a", "item-c"):
            kept = json.loads(world.show("pile/calls/2", "graph/save-the-call/{}.json".format(item)) or "{}")
            check("5: {} is still done".format(item), kept.get("status") == "done", str(kept))
        logged = sh(world.root, "git", "--git-dir", world.remote, "ls-tree", "-r", "--name-only", "pile/calls/2",
                    "graph/save-the-call/log").stdout
        check("5: the log says the item was sent back", "item-b-sent-back.txt" in logged, logged)
        record = json.loads(world.show("pile/calls/2", ".claude/piles/calls.json") or "{}")
        caught = (record.get("caught_up") or [{}])[-1]
        check("5: the pile's record says where it came from and what was left behind",
              caught.get("from") == "pile/calls/1" and caught.get("sent_back") == ["item-b"]
              and len(caught.get("left") or []) >= 2, str(caught))
        told = json.load(open(out)) if os.path.exists(out) else []
        check("5: the catch-up names the fresh branch for the batch to test",
              [t.get("branch") for t in told] == ["pile/calls/2"], str(told))
        guard = sh(world.seed, "git", "fetch", "--quiet", "origin", "+refs/heads/pile/calls/2:refs/remotes/origin/pile/calls/2",
                   "+refs/heads/main:refs/remotes/origin/main")
        guard = graph(world.seed, "guard", "--base", "origin/main", "--head", "origin/pile/calls/2")
        check("5: the work graph's guard accepts the fresh branch", guard.returncode == 0, guard.stdout)

        r = pile(world.seed, "current", "calls")
        check("5: the pile's current branch is the fresh one", r.stdout.strip() == "origin/pile/calls/2", r.stdout)
        r = add(a, "calls")
        check("5: a worker still on the old branch is told to rebase onto the fresh one",
              r.returncode == 1 and "origin/pile/calls/2" in r.stdout, r.stdout)
        r = graph(a, "claim", "item-b", "--as", "worker-b", "--pile", "pile/calls/1")
        check("5: a claim onto the old branch is refused", r.returncode == 1 and "pile/calls/2" in r.stdout, r.stdout)
        r = graph(a, "claim", "item-b", "--as", "worker-b", "--pile", "pile/calls/2")
        check("5: a worker claims the item again on the fresh branch", r.returncode == 0, r.stdout + r.stderr)
        r = pile(world.seed, "land", "calls")
        check("5: and the pile does not land while that item is being rebuilt",
              r.returncode == 1 and "item-b (KOR-12) is claimed" in r.stdout, r.stdout)

        r = pile(world.seed, "catch-up")
        check("5: a second catch-up with main unmoved does nothing",
              r.returncode == 0 and world.ref("pile/calls/3") is None, r.stdout)
    finally:
        world.end()


def scenario_5_behind_landing():
    """A pile that does not hold what landing holds never lands over it."""
    world = World()
    try:
        pile(world.seed, "open", "calls", "--issue", "KOR-12")
        a = world.worker("a", "pile/calls/1")
        work(world, a, "summary.txt", "the summary\n", "Write the summary (KOR-12)")
        add(a, "calls")
        other = world.worker("other", "landing")
        moved = work(world, other, "other.txt", "x\n", "Other work (KOR-30)")
        sh(other, "git", "push", "--quiet", "origin", "HEAD:refs/heads/landing")
        r = pile(world.seed, "land", "calls")
        check("5: a pile behind landing is refused, and landing keeps the other work",
              r.returncode == 1 and "would drop that work" in r.stdout and world.ref("landing") == moved, r.stdout)
        sh(other, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main")
        r = pile(world.seed, "catch-up", "calls")
        check("5: once main has moved, the pile catches up with nothing left behind",
              r.returncode == 0 and "0 left behind" in r.stdout, r.stdout + r.stderr)
        r = pile(world.seed, "land", "calls")
        check("5: and then lands with the other work under it",
              r.returncode == 0 and world.show("landing", "other.txt") == "x\n"
              and world.show("landing", "summary.txt") == "the summary\n", r.stdout + r.stderr)
    finally:
        world.end()


def scenario_6_not_cd():
    world = World()
    try:
        r = pile(world.seed, "open", "marketplace", "--issue", "KOR-40", "--not-cd")
        check("6: a pile for a project that is not continuously deployed opens", r.returncode == 0, r.stdout + r.stderr)
        a = world.worker("a", "pile/marketplace/1")
        work(world, a, "install.txt", "install\n", "Install from the Marketplace (KOR-40)")
        add(a, "marketplace")
        r = pile(world.seed, "land", "marketplace")
        check("6: whole, it still does not land without the person's go",
              r.returncode == 1 and "person's go" in r.stdout and world.ref("landing") == world.ref("main"), r.stdout)
        r = pile(world.seed, "land", "marketplace", "--go")
        check("6: on the go it lands whole", r.returncode == 0 and world.show("landing", "install.txt") == "install\n",
              r.stdout + r.stderr)
    finally:
        world.end()


def scenario_4_empty_issue():
    """The commits pile.py makes itself carry an issue's key, and are not that issue's work."""
    world = World()
    try:
        pile(world.seed, "open", "solo", "--issue", "KOR-50")
        r = pile(world.seed, "land", "solo")
        check("4: a pile with no work for its one issue does not land",
              r.returncode == 1 and "Nothing on the pile for KOR-50" in r.stdout
              and world.ref("landing") == world.ref("main"), r.stdout + r.stderr)
        pile(world.seed, "open", "pair", "--issue", "KOR-51", "--issue", "KOR-52")
        a = world.worker("a", "pile/pair/1")
        work(world, a, "second.txt", "second\n", "Do the second (KOR-52)")
        add(a, "pair")
        r = pile(world.seed, "land", "pair")
        check("4: work for the second issue alone leaves the first, whose key opened the pile, not done",
              r.returncode == 1 and "Nothing on the pile for KOR-51" in r.stdout
              and world.ref("landing") == world.ref("main"), r.stdout + r.stderr)
        # A commit on the pile takes the unfinished issue out of the record.
        record = json.loads(world.show("pile/pair/1", ".claude/piles/pair.json"))
        record["issues"] = ["KOR-52"]
        work(world, a, ".claude/piles/pair.json", json.dumps(record), "Tidy the record (KOR-52)")
        add(a, "pair")
        r = pile(world.seed, "land", "pair")
        check("4: an issue taken out of the record by a commit on the pile still has to be done",
              r.returncode == 1 and "Nothing on the pile for KOR-51" in r.stdout
              and world.ref("landing") == world.ref("main"), r.stdout + r.stderr)
    finally:
        world.end()


def scenario_5_late_push():
    """A push that reaches the old branch after the catch-up read it keeps the pile off landing."""
    world = World()
    try:
        pile(world.seed, "open", "late", "--issue", "KOR-60")
        a = world.worker("a", "pile/late/1")
        work(world, a, "one.txt", "one\n", "First part (KOR-60)")
        add(a, "late")
        work(world, a, "two.txt", "two\n", "Second part (KOR-60)")
        r = pile(a, "add", "late")
        push = [l.strip() for l in r.stdout.splitlines() if l.strip().startswith("git push ")][0]
        # Main moves and the pile catches up between the worker's check and its push.
        work(world, world.seed, "other.txt", "other\n", "Something else lands (KOR-61)")
        sh(world.seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main", "HEAD:refs/heads/landing")
        r = pile(world.seed, "catch-up")
        check("5: the pile catches up onto a fresh branch", r.returncode == 0 and world.ref("pile/late/2") is not None,
              r.stdout + r.stderr)
        sh(a, *push.split())
        r = pile(world.seed, "land", "late")
        check("5: work pushed to the old branch after the catch-up keeps the pile off landing, and says where it is",
              r.returncode == 1 and "gained work after the pile caught up" in r.stdout
              and world.show("landing", "one.txt") is None, r.stdout + r.stderr)
        # The worker brings it over, onto the pile's current branch.
        sh(a, "git", "fetch", "--quiet", "origin", "+refs/heads/pile/late/2:refs/remotes/origin/pile/late/2")
        sh(a, "git", "rebase", "--quiet", "--onto", "origin/pile/late/2", "HEAD~1")
        r = add(a, "late")
        check("5: the worker adds it again on the current branch", r.returncode == 0, r.stdout + r.stderr)
        r = pile(world.seed, "land", "late")
        check("5: and with the same change on the current branch the pile lands, holding it",
              r.returncode == 0 and world.show("landing", "two.txt") == "two\n", r.stdout + r.stderr)
    finally:
        world.end()


def scenario_6_mark_stays():
    """A commit on the pile cannot take back the mark that the pile lands only on a go."""
    world = World()
    try:
        pile(world.seed, "open", "mkt", "--issue", "KOR-41", "--not-cd")
        a = world.worker("a", "pile/mkt/1")
        record = json.loads(world.show("pile/mkt/1", ".claude/piles/mkt.json"))
        record["cd"] = True
        world.write(a, ".claude/piles/mkt.json", json.dumps(record))
        work(world, a, "listing.txt", "listing\n", "Write the listing (KOR-41)")
        add(a, "mkt")
        r = pile(world.seed, "land", "mkt")
        check("6: a commit that marks the pile as continuously deployed does not let it land without the go",
              r.returncode == 1 and "person's go" in r.stdout and world.ref("landing") == world.ref("main"),
              r.stdout + r.stderr)
        r = pile(world.seed, "land", "mkt", "--go")
        check("6: and on the go it lands", r.returncode == 0, r.stdout + r.stderr)
    finally:
        world.end()


scenario_4_whole_only()
scenario_4_empty_issue()
scenario_5_late_push()
scenario_6_mark_stays()
scenario_4_graph_items()
scenario_5_catch_up()
scenario_5_behind_landing()
scenario_6_not_cd()
print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
