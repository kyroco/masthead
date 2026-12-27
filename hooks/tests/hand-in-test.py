#!/usr/bin/env python3
"""A worker hands its work in to Landfall with git alone, and reads Landfall's answer (MAST-142).

Each test plays the worker's steps from worker.md step 7: `hand-in.py commit`, a plain
`git push origin <branch>`, then `hand-in.py answer`. Landfall's server is played by `serve` below, which
does what Landfall 0.3.7 does with a hand-in (landfall crates/door/src/remote.rs): it reads the work from
the hand-in's first parent, refuses work that holds an older hand-in, lands it on `main` or names the
clashing files, and writes its answer on refs/landfall/answers/<branch> as a commit whose first parent is
the hand-in. Each test checks what landed and what the worker was told, by the answer's exit code, never
its words.

Run from anywhere: python3 hooks/tests/hand-in-test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
HAND_IN_PY = os.path.join(PLUGIN, "skills", "work-on", "hand-in.py")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@t", GIT_EDITOR="true", MASTHEAD_LANDFALL_WAIT="0")
LANDED, NO_ANSWER, TAKEN, CLASH = 0, 2, 3, 4
CLAIMED, RELEASED, HELD, FIXED, KEPT, CLOSED_BY_OTHER = 0, 0, 6, 7, 8, 9
PASSED, UNREAD, NOT_CHECKED, FAILED, OLD_FAILURE = 0, 2, 3, 4, 10

passed = 0
failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL {}{}".format(name, ": " + detail if detail else ""))


def sh(cwd, *args, ok=True, env=None):
    r = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, env=env or ENV)
    if ok and r.returncode != 0:
        raise SystemExit("{} failed in {}: {}{}".format(" ".join(args), cwd, r.stdout, r.stderr))
    return r


def hand_in(cwd, *step, env=None):
    return sh(cwd, sys.executable, HAND_IN_PY, *step, ok=False, env=env)


def write(root, rel, text):
    with open(os.path.join(root, rel), "w") as handle:
        handle.write(text)


class World:
    """A bare remote with `main`, and the seed checkout that made them."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="masthead-hand-in-test-")
        self.remote = os.path.join(self.root, "remote.git")
        sh(self.root, "git", "init", "--quiet", "--bare", "--initial-branch=main", self.remote)
        self.seed = self.clone("seed")
        write(self.seed, "notes.txt", "one\ntwo\nthree\n")
        sh(self.seed, "git", "add", "notes.txt")
        sh(self.seed, "git", "commit", "--quiet", "-m", "Start (DEF-1)")
        sh(self.seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main")

    def clone(self, name):
        path = os.path.join(self.root, name)
        sh(self.root, "git", "clone", "--quiet", self.remote, path)
        return path

    def worker(self, branch, worktree=False):
        """A worker's checkout on its own work branch from main: a worktree, as a terminal or desktop app
        session has, or a clone, as a Project thread has."""
        if worktree:
            path = os.path.join(self.root, "tree-" + branch)
            sh(self.seed, "git", "fetch", "--quiet", "origin")
            sh(self.seed, "git", "worktree", "add", "--quiet", "-b", branch, path, "origin/main")
        else:
            path = self.clone("clone-" + branch)
            sh(path, "git", "switch", "--quiet", "-c", branch, "origin/main")
        return path

    def bare(self, *args, ok=True):
        return sh(self.root, "git", "--git-dir", self.remote, *args, ok=ok)

    def landing(self):
        return self.bare("rev-parse", "main").stdout.strip()

    def holds(self, text):
        return text in self.bare("show", "main:notes.txt").stdout

    def answer(self, branch, hand_in, message):
        made = self.bare("commit-tree", hand_in + "^{tree}", "-p", hand_in, "-m", message).stdout.strip()
        self.bare("update-ref", "refs/landfall/answers/" + branch, made)

    def serve(self, branch, taken=False):
        """Landfall's server, once, for the hand-in on `branch`."""
        hand_in = self.bare("rev-parse", branch).stdout.strip()
        if taken:
            self.answer(branch, hand_in, "landfall: taken")
            return
        work = hand_in + "^1"
        old = self.bare("log", "--format=%s", work, "^main").stdout.splitlines()
        if "landfall: hand in" in old:
            said = {"answer": "refused", "why": "your work has an old hand-in commit inside it"}
        else:
            lander = os.path.join(self.root, "lander")
            shutil.rmtree(lander, ignore_errors=True)
            sh(self.root, "git", "clone", "--quiet", "--branch", "main", self.remote, lander)
            sh(lander, "git", "fetch", "--quiet", "origin", hand_in)
            merged = sh(lander, "git", "merge", "--quiet", "--no-edit", "FETCH_HEAD^1", ok=False)
            if merged.returncode == 0:
                sh(lander, "git", "push", "--quiet", "origin", "HEAD:main")
                said = {"answer": "landed", "commit": self.landing()}
            else:
                files = sh(lander, "git", "diff", "--name-only", "--diff-filter=U").stdout.split()
                said = {"answer": "clash", "files": files, "with": []}
        self.answer(branch, hand_in, "landfall: answer\n\n" + json.dumps({"answer": said, "news": []}))

    def reds(self, listed):
        """Landfall's reds file, as the server writes it on refs/landfall/reds."""
        blob = subprocess.run(["git", "--git-dir", self.remote, "hash-object", "-w", "--stdin"], input=json.dumps(listed),
                              capture_output=True, text=True, env=ENV).stdout.strip()
        tree = subprocess.run(["git", "--git-dir", self.remote, "mktree"], input="100644 blob {}\treds.json\n".format(blob),
                              capture_output=True, text=True, env=ENV).stdout.strip()
        self.bare("update-ref", "refs/landfall/reds", self.bare("commit-tree", tree, "-m", "landfall: reds").stdout.strip())

    def serve_red(self, branch, said):
        """Landfall's server, once, for the claim or release on `branch`: it reads the tip's body and answers it."""
        tip = self.bare("rev-parse", branch).stdout.strip()
        asked = json.loads(self.bare("log", "-1", "--format=%b", tip).stdout)
        self.answer(branch, tip, "landfall: answer\n\n" + json.dumps({"answer": dict(said, **asked), "news": []}))
        return self.bare("log", "-1", "--format=%s", tip).stdout.strip(), asked

    def note(self, commit, text):
        """Landfall's note on a landing commit, as its check agent writes it on refs/notes/landfall."""
        self.bare("notes", "--ref=landfall", "add", "-f", "-m", text, commit)

    def done(self):
        shutil.rmtree(self.root, ignore_errors=True)


def build(path, branch, line):
    """The worker's own change: it rewrites the second line of the notes."""
    write(path, "notes.txt", "one\n{}\nthree\n".format(line))
    sh(path, "git", "commit", "--quiet", "-am", "Change the notes ({})".format(branch.upper()))


def hands_in(world, path, branch, env=None):
    """Steps 2 and 3: the hand-in commit, and a plain push of the worker's own branch."""
    made = hand_in(path, "commit", env=env)
    pushed = sh(path, "git", "push", "--quiet", "origin", branch, ok=False, env=env)
    return made.returncode == 0 and pushed.returncode == 0


# S1 and S2: a terminal or desktop app session works in a worktree.
world = World()
try:
    w = world.worker("def-2", worktree=True)
    build(w, "def-2", "two, from the worktree")
    pushed = hands_in(world, w, "def-2")
    world.serve("def-2")
    told = hand_in(w, "answer")
    landed = json.loads(world.bare("log", "-1", "--format=%b", "refs/landfall/answers/def-2").stdout)["answer"]
    check("MAST-142 S1 S2: a hand-in from a worktree lands, and the answer names the landing commit",
          pushed and told.returncode == LANDED and world.holds("from the worktree")
          and landed.get("commit") == world.landing(), told.stdout)
finally:
    world.done()

# S3: a Project thread works in a clone of its own.
world = World()
try:
    w = world.worker("def-3")
    build(w, "def-3", "two, from a thread")
    pushed = hands_in(world, w, "def-3")
    world.serve("def-3")
    told = hand_in(w, "answer")
    check("MAST-142 S3: a hand-in from a thread's clone lands",
          pushed and told.returncode == LANDED and world.holds("from a thread"), told.stdout)
finally:
    world.done()

# S4: another agent changed the same lines and a merge agent can start: taken first, landed later.
world = World()
try:
    w = world.worker("def-4")
    build(w, "def-4", "two, by def-4")
    hands_in(world, w, "def-4")
    world.serve("def-4", taken=True)
    first = hand_in(w, "answer")
    # The merge agent lands the two together, and Landfall replaces the taken commit with its answer.
    world.serve("def-4")
    later = hand_in(w, "answer")
    check("MAST-142 S4: the answer says taken, and a later read says landed",
          first.returncode == TAKEN and later.returncode == LANDED and world.holds("by def-4"),
          first.stdout + later.stdout)
finally:
    world.done()

# S5: the same clash with no merge agent: nothing lands, the files are named, and the worker's steps
# (back to the work, up to the newest shared branch, settle, hand in again) land it with a plain push.
world = World()
try:
    w = world.worker("def-5")
    other = world.clone("other")
    sh(other, "git", "switch", "--quiet", "main")
    build(other, "def-9", "two, by another agent")
    sh(other, "git", "push", "--quiet", "origin", "HEAD:main")
    build(w, "def-5", "two, by def-5")
    hands_in(world, w, "def-5")
    before = world.landing()
    world.serve("def-5")
    clash = hand_in(w, "answer")
    clashed = json.loads(world.bare("log", "-1", "--format=%b", "refs/landfall/answers/def-5").stdout)["answer"]
    nothing_landed = world.landing() == before and not world.holds("by def-5")
    sh(w, "git", "reset", "--quiet", "--keep", "HEAD^1")
    sh(w, "git", "fetch", "--quiet", "origin")
    sh(w, "git", "rebase", "origin/main", ok=False)
    write(w, "notes.txt", "one\ntwo, by another agent and by def-5\nthree\n")
    sh(w, "git", "add", "notes.txt")
    sh(w, "git", "rebase", "--continue")
    again = hands_in(world, w, "def-5")
    # Read before Landfall answers the new hand-in: the clash answer to the old one is still on the ref.
    early = hand_in(w, "answer")
    world.serve("def-5")
    told = hand_in(w, "answer")
    check("MAST-142 S5: a clash lands nothing and names the files, and the worker's steps then land it",
          clash.returncode == CLASH and clashed.get("files") == ["notes.txt"] and nothing_landed
          and again and early.returncode == NO_ANSWER and told.returncode == LANDED
          and world.holds("by another agent and by def-5"),
          clash.stdout + early.stdout + told.stdout)
finally:
    world.done()

# S6: Landfall does not answer: the worker is told so, and nothing is pushed anywhere else.
world = World()
try:
    w = world.worker("def-6")
    build(w, "def-6", "two, by def-6")
    hands_in(world, w, "def-6")
    refs_before = world.bare("for-each-ref", "--format=%(refname) %(objectname)").stdout
    told = hand_in(w, "answer")
    refs_after = world.bare("for-each-ref", "--format=%(refname) %(objectname)").stdout
    check("MAST-142 S6: with no answer the worker is told to go to its foreman, and pushes nowhere",
          told.returncode == NO_ANSWER and refs_after == refs_before and not world.holds("by def-6"), told.stdout)
finally:
    world.done()

# S7: no `landfall` program: a stand-in that notes any call is first on PATH, and the hand-in lands anyway.
world = World()
try:
    w = world.worker("def-7")
    stub = os.path.join(world.root, "bin")
    os.makedirs(stub)
    called = os.path.join(world.root, "landfall-called")
    write(stub, "landfall", "#!/bin/sh\ntouch '{}'\nexit 127\n".format(called))
    os.chmod(os.path.join(stub, "landfall"), 0o755)
    env = dict(ENV, PATH=stub + os.pathsep + ENV.get("PATH", ""))
    build(w, "def-7", "two, by def-7")
    hands_in(world, w, "def-7", env)
    world.serve("def-7")
    told = hand_in(w, "answer", env=env)
    check("MAST-142 S7: with no landfall program the hand-in still lands",
          told.returncode == LANDED and world.holds("by def-7") and not os.path.exists(called), told.stdout)
finally:
    world.done()


def marks(world, path, branch, *step):
    """A claim or a release: the commit, then a plain push of the agent's own branch."""
    made = hand_in(path, *step)
    pushed = sh(path, "git", "push", "--quiet", "origin", branch, ok=False)
    return made.returncode == 0 and pushed.returncode == 0


# MAST-149 S1: a worker that landed claims the red its landing opened on a branch made for the fix, fixes it
# there and hands in: the fix lands, and the claim is not in the landed work.
world = World()
try:
    w = world.worker("def-11")
    build(w, "def-11", "two, by def-11")
    hands_in(world, w, "def-11")
    world.serve("def-11")
    hand_in(w, "answer")
    sh(w, "git", "fetch", "--quiet", "origin")
    sh(w, "git", "switch", "--quiet", "-c", "def-11-red-3", "origin/main")
    pushed = marks(world, w, "def-11-red-3", "claim", "3")
    title, asked = world.serve_red("def-11-red-3", {"answer": "claimed", "check": "lint"})
    told = hand_in(w, "answer")
    sh(w, "git", "reset", "--quiet", "--keep", "HEAD^1")
    build(w, "def-11", "two, by def-11, with the red fixed")
    again = hands_in(world, w, "def-11-red-3")
    world.serve("def-11-red-3")
    landed = hand_in(w, "answer")
    in_work = "landfall: claim" in world.bare("log", "--format=%s", "main").stdout
    check("MAST-149 S1: a claim reaches Landfall as its own commit, the worker is told the red is its own, and the "
          "fix then lands with no claim commit in the landed work",
          pushed and title == "landfall: claim" and asked == {"red": 3} and told.returncode == CLAIMED
          and again and landed.returncode == LANDED and world.holds("with the red fixed") and not in_work,
          told.stdout + landed.stdout)
finally:
    world.done()

# MAST-149 S1: a claim is not made over a hand-in Landfall has not answered, whose answer it would replace.
world = World()
try:
    w = world.worker("def-15")
    build(w, "def-15", "two, by def-15")
    hands_in(world, w, "def-15")
    sh(w, "git", "reset", "--quiet", "--keep", "HEAD^1")
    before = world.bare("rev-parse", "def-15").stdout
    made = hand_in(w, "claim", "3")
    check("MAST-149 S1: a claim on a branch whose hand-in has no answer yet is refused, and the branch is left as it was",
          made.returncode == 1 and world.bare("rev-parse", "def-15").stdout == before
          and sh(w, "git", "log", "-1", "--format=%s").stdout.strip() != "landfall: claim", made.stdout)
finally:
    world.done()

# MAST-149 S2 and S3: a red another branch holds, and a red a landing already fixed, are not the worker's to fix,
# and the worker is told which branch holds it, or which commit fixed it.
for label, said, code, named in (
        ("S2: a red another branch holds is told as held, with the branch", {"answer": "taken", "check": "lint", "by": "def-9-red-4"}, HELD, "def-9-red-4"),
        ("S3: a red already fixed is told as fixed, with the commit", {"answer": "already_fixed", "check": "lint", "commit": "abc1234def"}, FIXED, "abc1234def")):
    world = World()
    try:
        w = world.worker("def-12-red-4")
        marks(world, w, "def-12-red-4", "claim", "4")
        world.serve_red("def-12-red-4", said)
        told = hand_in(w, "answer")
        check("MAST-149 " + label, told.returncode == code and named in told.stdout, told.stdout)
    finally:
        world.done()

# MAST-149 S4: a foreman, on a release branch of its own, releases the reds a worker that ended still holds: once
# when every one is let go, and once when one stays with a fix still waiting, which it is told apart from the first.
world = World()
try:
    f = world.worker("releases-run-7")
    pushed = marks(world, f, "releases-run-7", "release", "def-13-red-3")
    title, asked = world.serve_red("releases-run-7", {"answer": "released", "reds": [31], "with_fix": []})
    freed = hand_in(f, "answer")
    sh(f, "git", "reset", "--quiet", "--keep", "HEAD^1")
    second = marks(world, f, "releases-run-7", "release", "def-14-red-5")
    world.serve_red("releases-run-7", {"answer": "released", "reds": [], "with_fix": [57]})
    kept = hand_in(f, "answer")
    check("MAST-149 S4: a release reaches Landfall naming the worker's branch, the foreman is told which reds are open "
          "again, and a red that stays with a waiting fix is told apart, from the same release branch",
          pushed and title == "landfall: release" and asked == {"holder": "def-13-red-3"}
          and freed.returncode == RELEASED and "31" in freed.stdout
          and second and kept.returncode == KEPT and "57" in kept.stdout, freed.stdout + kept.stdout)
finally:
    world.done()

# MAST-156: a foreman closes a red that was never a real failure, from a branch of its own, and each answer is told.
world = World()
try:
    f = world.worker("closes-run-7")
    empty = hand_in(f, "close", "2", "  ")
    pushed = marks(world, f, "closes-run-7", "close", "2", "the check ran in\n the wrong folder")
    title, asked = world.serve_red("closes-run-7", {"answer": "closed", "check": "folder test", "by": "closes-run-7",
                                                    "why": "the check ran in the wrong folder"})
    told = hand_in(f, "answer")
    check("MAST-156 S3: a close with no reason is refused before any commit", empty.returncode == 1, empty.stdout)
    check("MAST-156 S2 and S4: a close reaches Landfall as its own commit naming the red and one line of why, and the "
          "foreman is told it is closed",
          pushed and title == "landfall: close" and asked == {"red": 2, "why": "the check ran in the wrong folder"}
          and told.returncode == 0 and "folder test" in told.stdout and "wrong folder" in told.stdout, told.stdout)
    for label, said, code, named in (
            ("S4: a close of a red a landing fixed first is told as fixed", {"answer": "already_fixed", "check": "lint", "commit": "abc1234def"}, FIXED, "abc1234def"),
            ("S4: a refused close is told with Landfall's own reason", {"answer": "refused", "why": "no red 99 was ever given"}, 5, "no red 99 was ever given")):
        sh(f, "git", "reset", "--quiet", "--keep", "HEAD^1")
        marks(world, f, "closes-run-7", "close", "9", "never ran")
        # Written as Landfall writes it: the answer's own why, not the close's.
        tip = world.bare("rev-parse", "closes-run-7").stdout.strip()
        world.answer("closes-run-7", tip, "landfall: answer\n\n" + json.dumps({"answer": dict(said, red=9), "news": []}))
        told = hand_in(f, "answer")
        check("MAST-156 " + label, told.returncode == code and named in told.stdout, told.stdout)
    w = world.worker("def-16-red-4")
    marks(world, w, "def-16-red-4", "claim", "4")
    world.serve_red("def-16-red-4", {"answer": "closed", "check": "folder test", "by": "closes-run-7",
                                     "why": "the check ran in the wrong folder"})
    told = hand_in(w, "answer")
    check("MAST-156 S5: a claim on a closed red is told who closed it and why, and is not the worker's to fix",
          told.returncode == CLOSED_BY_OTHER and "closes-run-7" in told.stdout and "wrong folder" in told.stdout, told.stdout)
finally:
    world.done()

# MAST-149 S5 and S6: the open reds are shown with who holds each and the end of what it printed, on their own and
# after a hand-in's answer. Landfall keeps the end of a check's output, where the failing lines are.
world = World()
try:
    long_print = "This check ran with PATH=/usr/bin START-OF-LOG\n" + "a line of the log\n" * 400 + "Environment failure (no Postgres), END-OF-LOG\n"
    world.reds([{"red": 1, "check": "db test", "printed": long_print, "landings": ["aaaaaaaaaaaa"], "claimed_by": None, "fixed": None},
                {"red": 2, "check": "move test", "printed": "the fixed one printed this", "landings": [], "claimed_by": "def-9-red-2",
                 "fixed": "bbbbbbbbbbbb"},
                {"red": 3, "check": "lint", "printed": "the held one printed this", "landings": [], "claimed_by": "def-8-red-3",
                 "fixed": None},
                {"red": 4, "check": "folder test", "printed": "the closed one printed this", "landings": [], "claimed_by": None,
                 "fixed": None, "closed_by": "closes-run-7", "closed_why": "the check ran in the wrong folder"}])
    w = world.worker("def-14")
    alone = hand_in(w, "reds")
    build(w, "def-14", "two, by def-14")
    hands_in(world, w, "def-14")
    world.serve("def-14")
    after = hand_in(w, "answer")
    check("MAST-149 S5: the reds command lists each open red, held or not, with its holder and the end of what it "
          "printed, and leaves a fixed one out",
          alone.returncode == 0 and "END-OF-LOG" in alone.stdout and "START-OF-LOG" not in alone.stdout
          and "the held one printed this" in alone.stdout and "def-8-red-3" in alone.stdout
          and "the fixed one printed this" not in alone.stdout, alone.stdout[-900:])
    check("MAST-156 S1: a red Landfall closed as false is not listed as open",
          "the closed one printed this" not in alone.stdout and "the closed one printed this" not in after.stdout,
          alone.stdout[-900:])
    check("MAST-149 S6: a landed hand-in's answer shows each open red with the end of what it printed",
          after.returncode == LANDED and "END-OF-LOG" in after.stdout and "START-OF-LOG" not in after.stdout,
          after.stdout[-900:])
    world.reds("this is not a list of reds")
    unread = hand_in(w, "reds")
    check("MAST-149 S5: reds that cannot be read are told as unread, never as no open reds", unread.returncode == NO_ANSWER,
          unread.stdout)
finally:
    world.done()

# MAST-164 S2: Landfall lands on main, so a clash sends the worker back to the newest main.
for named, base in (("main", "main"),):
    world = World()
    try:
        w = world.worker("def-31")
        os.makedirs(os.path.join(w, ".claude"))
        env = {"PROJECT_LANDFALL": "on"}
        write(w, ".claude/settings.json", json.dumps({"env": env}))
        build(w, "def-31", "two, by def-31")
        hands_in(world, w, "def-31")
        there = dict(ENV, CLAUDE_PROJECT_DIR=w)
        other = "landing"
        handed = sh(w, "git", "rev-parse", "HEAD").stdout.strip()
        sh(w, "git", "reset", "--quiet", "--keep", "HEAD^1")
        said = [hand_in(w, *step, env=there).stdout for step in (("claim", "3"), ("close", "3", "it never ran"))]
        sh(w, "git", "reset", "--quiet", "--keep", handed)
        check("MAST-164 S1 S2: with {} named, a claim or close that has to wait names origin/{}".format(
            named or "no branch", base), all("origin/" + base in s and "origin/" + other not in s for s in said), str(said))
        world.answer("def-31", world.bare("rev-parse", "def-31").stdout.strip(), "landfall: answer\n\n" + json.dumps(
            {"answer": {"answer": "clash", "files": ["notes.txt"], "with": []}, "news": []}))
        told = hand_in(w, "answer", env=there)
        check("MAST-164 S1 S2: with {} named, a clash is rebased onto origin/{}".format(named or "no branch", base),
              told.returncode == 4 and "git rebase origin/{}'".format(base) in told.stdout, told.stdout + told.stderr)
    finally:
        world.done()

# MAST-150: what Landfall's check of a landing found is read from its note on the landing commit. The notes
# below are in the shapes Landfall 0.3.9 writes (landfall crates/merge/src/lib.rs, LandingCheck::check).
CHECK_HEAD = "Checked by Landfall's check agent after def-21 landed.\nWork: abc\nLanded alone on: def\n"
RAN = CHECK_HEAD + "Ran 2 of the 40 tests the agent counted in the repository (its own count, not checked by Landfall):\n"
world = World()
try:
    w = world.worker("def-21")
    # A checkout made before the landing exists, as a foreman's main checkout is: it never holds the landing commit.
    late = world.clone("late")
    build(w, "def-21", "two, by def-21")
    hands_in(world, w, "def-21")
    world.serve("def-21")
    hand_in(w, "answer")
    landing = world.landing()
    no_notes_at_all = hand_in(w, "check", landing)
    # The usual case: other landings have notes, this one has none yet.
    world.note(world.bare("rev-parse", "main^1").stdout.strip(), RAN + "test one (passed)\ntest two (passed)\n")
    none_yet = hand_in(w, "check", landing)
    world.note(landing, RAN + "test one (passed)\ntest two (passed)\n")
    good = hand_in(w, "check", landing)
    check("MAST-150 S1: a landing whose check ran tests that all passed is told as passed",
          good.returncode == PASSED, good.stdout)
    # Each ending alone, with no "(passed)" line beside it, then beside a new break.
    old, still, flaky = ("sh old.sh (failing before this landing)", "sh open.sh (passed, then failed when run again)",
                         "sh calm.sh (failed, then passed when run again)")
    ran_one = RAN.replace("Ran 2 of", "Ran 1 of")
    for line, code in ((old, OLD_FAILURE), (still, OLD_FAILURE), (flaky, PASSED)):
        world.note(landing, ran_one + line + "\n")
        told = hand_in(w, "check", landing)
        check("MAST-165 S1 S2: a landing whose check ran one test, noted as {!r}, is told as checked and names it".format(line),
              told.returncode == code and line in told.stdout, told.stdout)
    # A note that says two tests ran and lists one result is missing a result: never passed, whatever the one row says.
    short = []
    for line in ("test one (passed)", flaky, old):
        world.note(landing, RAN + line + "\n")
        short.append(hand_in(w, "check", landing))
    check("a note that says it ran 2 tests and lists 1 result is told as not checked, with both numbers",
          all(t.returncode == NOT_CHECKED and "says it ran 2 and lists 1" in t.stdout for t in short),
          "".join(t.stdout for t in short))
    world.note(landing, RAN + "\n".join((old, "sh new.sh (failed)", flaky)) + "\n")
    mixed = hand_in(w, "check", landing)
    check("MAST-165 S1 S2: beside a new break, an old failure and a test that passed when run again are named too",
          mixed.returncode == FAILED and all(l in mixed.stdout for l in (old, "sh new.sh (failed)", flaky)), mixed.stdout)
    world.note(landing, RAN + "test one (passed)\nmix test apps/the_broken_one (failed)\nnode --test the_other_broken_one (failed)\n")
    bad = hand_in(w, "check", landing)
    check("MAST-150 S2: a landing whose check failed tests is told as failed, with each failed line and not the passed one",
          bad.returncode == FAILED and "apps/the_broken_one" in bad.stdout and "the_other_broken_one" in bad.stdout
          and "test one" not in bad.stdout, bad.stdout)
    unknown = []
    for text in (CHECK_HEAD + "Ran 0 of the 40 tests the agent counted in the repository (its own count, not checked by Landfall):\n",
                 CHECK_HEAD + "The agent ran out of time (it ran past its limit). It ran 2 of the 10 tests it picked:\n"
                 "test one (passed)\ntest two (passed)\nPicked and not run:\ntest three\ntest four\n",
                 "test one (passed)\ntest two (passed)\n",
                 RAN + "test one (passed)\ntest two (an ending written after this was built)\n",
                 "Not checked: a note of a kind written after this was built.\n"):
        world.note(landing, text)
        unknown.append(hand_in(w, "check", landing).returncode)
    check("MAST-150 S3: no note, a check that ran no test, one cut short with tests picked and not run, test lines with "
          "no finished check above them, and a note of an unknown kind are each told as not checked, never as passed",
          no_notes_at_all.returncode == NOT_CHECKED and none_yet.returncode == NOT_CHECKED and unknown == [NOT_CHECKED] * 5,
          none_yet.stdout + str(unknown))
    # With origin out of reach, from the worker's checkout and from the one that never fetched the landing.
    holds_it = sh(late, "git", "cat-file", "-e", landing, ok=False).returncode == 0
    for where in (w, late):
        sh(where, "git", "remote", "set-url", "origin", os.path.join(world.root, "no-such-remote.git"))
    lost, unfetched = hand_in(w, "check", landing), hand_in(late, "check", landing)
    check("MAST-150 S4: notes that cannot be fetched are told as unread, never as passed or as not checked, also "
          "from a checkout that has not fetched the landing",
          not holds_it and lost.returncode == UNREAD and unfetched.returncode == UNREAD, lost.stdout + unfetched.stdout)
finally:
    world.done()

print("hand in: {} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
