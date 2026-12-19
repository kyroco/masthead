#!/usr/bin/env python3
"""A worker hands its work in to Landfall with git alone, and reads Landfall's answer (MAST-142).

Each test plays the worker's steps from landfall-way.md step 9: `hand-in.py commit`, a plain
`git push origin <branch>`, then `hand-in.py answer`. Landfall's server is played by `serve` below, which
does what Landfall 0.3.7 does with a hand-in (landfall crates/door/src/remote.rs): it reads the work from
the hand-in's first parent, refuses work that holds an older hand-in, lands it on `landing` or names the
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


def hand_in(cwd, step, env=None):
    return sh(cwd, sys.executable, HAND_IN_PY, step, ok=False, env=env)


def write(root, rel, text):
    with open(os.path.join(root, rel), "w") as handle:
        handle.write(text)


class World:
    """A bare remote with `main` and `landing`, and the seed checkout that made them."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="masthead-hand-in-test-")
        self.remote = os.path.join(self.root, "remote.git")
        sh(self.root, "git", "init", "--quiet", "--bare", "--initial-branch=main", self.remote)
        self.seed = self.clone("seed")
        write(self.seed, "notes.txt", "one\ntwo\nthree\n")
        sh(self.seed, "git", "add", "notes.txt")
        sh(self.seed, "git", "commit", "--quiet", "-m", "Start (DEF-1)")
        sh(self.seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main", "HEAD:refs/heads/landing")

    def clone(self, name):
        path = os.path.join(self.root, name)
        sh(self.root, "git", "clone", "--quiet", self.remote, path)
        return path

    def worker(self, branch, worktree=False):
        """A worker's checkout on its own work branch from landing: a worktree, as a terminal or desktop app
        session has, or a clone, as a Project thread has."""
        if worktree:
            path = os.path.join(self.root, "tree-" + branch)
            sh(self.seed, "git", "fetch", "--quiet", "origin")
            sh(self.seed, "git", "worktree", "add", "--quiet", "-b", branch, path, "origin/landing")
        else:
            path = self.clone("clone-" + branch)
            sh(path, "git", "switch", "--quiet", "-c", branch, "origin/landing")
        return path

    def bare(self, *args, ok=True):
        return sh(self.root, "git", "--git-dir", self.remote, *args, ok=ok)

    def landing(self):
        return self.bare("rev-parse", "landing").stdout.strip()

    def holds(self, text):
        return text in self.bare("show", "landing:notes.txt").stdout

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
        old = self.bare("log", "--format=%s", work, "^landing").stdout.splitlines()
        if "landfall: hand in" in old:
            said = {"answer": "refused", "why": "your work has an old hand-in commit inside it"}
        else:
            lander = os.path.join(self.root, "lander")
            shutil.rmtree(lander, ignore_errors=True)
            sh(self.root, "git", "clone", "--quiet", "--branch", "landing", self.remote, lander)
            sh(lander, "git", "fetch", "--quiet", "origin", hand_in)
            merged = sh(lander, "git", "merge", "--quiet", "--no-edit", "FETCH_HEAD^1", ok=False)
            if merged.returncode == 0:
                sh(lander, "git", "push", "--quiet", "origin", "HEAD:landing")
                said = {"answer": "landed", "commit": self.landing()}
            else:
                files = sh(lander, "git", "diff", "--name-only", "--diff-filter=U").stdout.split()
                said = {"answer": "clash", "files": files, "with": []}
        self.answer(branch, hand_in, "landfall: answer\n\n" + json.dumps({"answer": said, "news": []}))

    def done(self):
        shutil.rmtree(self.root, ignore_errors=True)


def build(path, branch, line):
    """The worker's own change: it rewrites the second line of the notes."""
    write(path, "notes.txt", "one\n{}\nthree\n".format(line))
    sh(path, "git", "commit", "--quiet", "-am", "Change the notes ({})".format(branch.upper()))


def hands_in(world, path, branch, env=None):
    """Steps 2 and 3: the hand-in commit, and a plain push of the worker's own branch."""
    made = hand_in(path, "commit", env)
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
    sh(other, "git", "switch", "--quiet", "landing")
    build(other, "def-9", "two, by another agent")
    sh(other, "git", "push", "--quiet", "origin", "HEAD:landing")
    build(w, "def-5", "two, by def-5")
    hands_in(world, w, "def-5")
    before = world.landing()
    world.serve("def-5")
    clash = hand_in(w, "answer")
    clashed = json.loads(world.bare("log", "-1", "--format=%b", "refs/landfall/answers/def-5").stdout)["answer"]
    nothing_landed = world.landing() == before and not world.holds("by def-5")
    sh(w, "git", "reset", "--quiet", "--keep", "HEAD^1")
    sh(w, "git", "fetch", "--quiet", "origin")
    sh(w, "git", "rebase", "origin/landing", ok=False)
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
    told = hand_in(w, "answer", env)
    check("MAST-142 S7: with no landfall program the hand-in still lands",
          told.returncode == LANDED and world.holds("by def-7") and not os.path.exists(called), told.stdout)
finally:
    world.done()

print("hand in: {} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
