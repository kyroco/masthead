#!/usr/bin/env python3
"""Linear issue MAST-62: a claim or another landing does not throw away a worker's finished test run.

Each case builds a throwaway repository (a bare "GitHub" remote and one checkout
per worker), lands a small graph on `landing`, and runs the real
skills/work-on/graph.py and the real hooks/hard-gate.sh as a worker would. The
repository's push check is the one /masthead:setup writes, from
skills/setup/push-check.sh, with a test command that counts its runs.

Scenario 1: a worker's tests passed on a commit, another worker's claim reaches
`landing` first, and the worker lands after a rebase without running its tests
again.

Scenario 2: two workers are ready to land at once, and the tooling says whose
turn it is.

Scenario 3: an item whose done mark changes only graph files lands with no
test run at all.

Scenario 4, where a failure hides: when what moved on `landing` does touch code
or tests, a landing that would skip its test run under scenario 1 or 3 is
refused until the tests have run again.

Run from anywhere: python3 hooks/tests/landing-turns-test.py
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
GATE = os.path.join(PLUGIN, "hooks", "hard-gate.sh")
LAND = "git push origin HEAD:landing"

TEMPLATE = os.path.join(PLUGIN, "skills", "setup", "push-check.sh")
CHECK = ".claude/push-check.sh"

passed = 0
failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: {}{}".format(name, "\n      " + detail.replace("\n", "\n      ") if detail else ""))


def clean_env(**more):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k not in (
        "CLAUDE_PROJECT_DIR", "MASTHEAD_WORKSPACE", "MASTHEAD_DONE_GATE")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.com",
               GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.com")
    env.update(more)
    return env


def sh(cwd, *args, ok=True):
    r = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, env=clean_env())
    if ok and r.returncode != 0:
        raise RuntimeError("{} failed in {}:\n{}{}".format(" ".join(args), cwd, r.stdout, r.stderr))
    return r


def graph(cwd, *args):
    return sh(cwd, sys.executable, GRAPH, *args, ok=False)


class World:
    """A bare remote whose `landing` holds one chapter of four ready items and a push check."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="masthead-turns-test-")
        self.remote = os.path.join(self.root, "remote.git")
        sh(self.root, "git", "init", "--quiet", "--bare", "--initial-branch=main", self.remote)
        seed = self.clone("seed")
        os.makedirs(os.path.join(seed, ".claude"))
        with open(os.path.join(seed, ".claude", "settings.json"), "w") as handle:
            json.dump({"env": {"PROJECT_PUSH_CHECK": CHECK}}, handle)
        with open(TEMPLATE) as handle:
            write(seed, CHECK, handle.read().replace("__STATE_DIR__", ".claude/state"))
        write(seed, ".claude/push-check.cmd", 'echo run >> "$(git rev-parse --absolute-git-dir)/test-runs"\n')
        write(seed, ".gitignore", ".claude/state/\n")
        with open(os.path.join(seed, "README.md"), "w") as handle:
            handle.write("A product.\n")
        sh(seed, "git", "add", "-A")
        sh(seed, "git", "commit", "--quiet", "-m", "Start (KOR-1)")
        sh(seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main")
        sh(seed, "git", "switch", "--quiet", "-c", "landing")
        for item in ("one", "two", "three", "four"):
            r = graph(seed, "add", "save-the-call", item, "--title", "Item " + item,
                      "--check", "Given a saved call, When {} runs, Then it shows.".format(item), "--issue", "KOR-12")
            assert r.returncode == 0, r.stdout + r.stderr
        sh(seed, "git", "add", "graph")
        sh(seed, "git", "commit", "--quiet", "-m", "Set up the graph for save-the-call (KOR-12)")
        sh(seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/landing")

    def clone(self, name):
        path = os.path.join(self.root, name)
        sh(self.root, "git", "clone", "--quiet", self.remote, path)
        return path

    def worker(self, name, item=None):
        """A checkout for one worker, on a branch from landing as it is after the worker's claim."""
        path = self.clone(name)
        sh(path, "git", "fetch", "--quiet", "origin", "+refs/heads/landing:refs/remotes/origin/landing")
        if item:
            r = graph(path, "claim", item, "--as", name)
            assert r.returncode == 0, r.stdout + r.stderr
        sh(path, "git", "switch", "--quiet", "-c", name + "-work", "origin/landing")
        return path

    def end(self):
        shutil.rmtree(self.root, ignore_errors=True)


def gate(path, command=LAND):
    """The push gate, as the PreToolUse hook runs it before `command` in the checkout at `path`."""
    payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": path,
                          "tool_input": {"command": command}})
    return subprocess.run(["bash", GATE], input=payload, cwd=path, capture_output=True, text=True,
                          env=clean_env(CLAUDE_PROJECT_DIR=path, GIT_CEILING_DIRECTORIES=os.path.dirname(path)))


def push(path, command=LAND):
    """What the session does: the gate, and the push itself only when the gate lets it through."""
    g = gate(path, command)
    if g.returncode != 0:
        return g
    return sh(path, *command.split(), ok=False)


def write(path, name, text):
    full = os.path.join(path, name)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w") as handle:
        handle.write(text)


def build(path, item, name, text="code\n"):
    """The worker's own work: a code file, the item marked done, one commit."""
    write(path, name, text)
    r = graph(path, "done", item, "--note", "built")
    assert r.returncode == 0, r.stdout + r.stderr
    sh(path, "git", "add", "-A")
    sh(path, "git", "commit", "--quiet", "-m", "Build {} (KOR-12)".format(item))


def run_tests(path):
    sh(path, "bash", CHECK)


def test_runs(path):
    try:
        with open(os.path.join(path, ".git", "test-runs")) as handle:
            return len(handle.read().split())
    except OSError:
        return 0


def catch_up(path):
    sh(path, "git", "fetch", "--quiet", "origin", "+refs/heads/landing:refs/remotes/origin/landing")
    sh(path, "git", "rebase", "--quiet", "origin/landing")


def on_landing(world, path):
    return sh(world.root, "git", "--git-dir", world.remote, "show", "landing:" + path, ok=False).returncode == 0


def scenario_1_a_claim_keeps_the_run():
    world = World()
    try:
        a = world.worker("worker-a", "one")
        build(a, "one", "lib/one.txt")
        run_tests(a)
        check("1: the worker's tests passed on its commit", sh(a, "bash", CHECK, "--check", ok=False).returncode == 0)
        # Another worker's claim reaches landing before the worker lands.
        world.worker("worker-b", "two")
        r = push(a)
        check("1: git refuses the landing, because the claim moved landing",
              r.returncode != 0 and "BLOCK" not in r.stderr, r.stdout + r.stderr)
        catch_up(a)
        check("1: after the rebase the check itself says no for the new commit",
              sh(a, "bash", CHECK, "--check", ok=False).returncode == 1)
        g = gate(a)
        check("1: the gate lets the rebased commit land", g.returncode == 0, g.stderr)
        check("1: and says the tests that passed still stand", "only in the work graph's files" in g.stderr, g.stderr)
        r = push(a)
        check("1: the worker lands", r.returncode == 0 and on_landing(world, "lib/one.txt"), r.stdout + r.stderr)
        check("1: its tests ran one time", test_runs(a) == 1, str(test_runs(a)))
    finally:
        world.end()


def scenario_1_without_a_first_push():
    """MAST-75: the worker sees that landing moved before it ever pushes, so the gate never saw the check say
    yes. What the check itself recorded when its tests passed is what keeps the run."""
    world = World()
    try:
        a = world.worker("worker-a", "one")
        build(a, "one", "lib/one.txt")
        run_tests(a)
        world.worker("worker-b", "two")
        catch_up(a)
        g = gate(a)
        check("1: with no push between the tests and the rebase, the gate lets the rebased commit land",
              g.returncode == 0 and "only in the work graph's files" in g.stderr, g.stderr)
        r = push(a)
        check("1: the worker lands with one test run", r.returncode == 0 and on_landing(world, "lib/one.txt")
              and test_runs(a) == 1, r.stdout + r.stderr + str(test_runs(a)))
    finally:
        world.end()


def scenario_2_turns():
    world = World()
    try:
        a = world.worker("worker-a", "one")
        b = world.worker("worker-b", "two")
        c = world.worker("worker-c", "three")
        r = graph(a, "line")
        check("2: with nobody in line the tooling says so", "Nobody is in line" in r.stdout, r.stdout + r.stderr)
        build(a, "one", "lib/one.txt")
        build(b, "two", "lib/two.txt")
        catch_up(a)
        run_tests(a)
        r = graph(a, "turn", "one")
        check("2: the first worker ready to land is told it is its turn", r.returncode == 0
              and "It is one's turn to land on landing" in r.stdout, r.stdout + r.stderr)
        catch_up(b)
        run_tests(b)
        r = graph(b, "turn", "two")
        check("2: the second is told to wait, exit 4", r.returncode == 4, r.stdout + r.stderr)
        check("2: and who lands first", "two is second in line" in r.stdout
              and "one lands first, held by worker-a" in r.stdout, r.stdout)
        r = graph(c, "line")
        check("2: anyone can read the line", r.returncode == 0 and r.stdout.splitlines() == [
            "1\tone\tworker-a\tlands now", "2\ttwo\tworker-b\twaits"], r.stdout + r.stderr)
        r = graph(b, "turn", "two")
        check("2: asking again adds nothing and says the same", r.returncode == 4 and "second in line" in r.stdout
              and sh(world.root, "git", "--git-dir", world.remote, "log", "--format=%s", "landing").stdout
              .count("Put two in line") == 1, r.stdout + r.stderr)
        # The second worker tries to land out of turn, with tests that passed.
        catch_up(b)
        run_tests(b)
        g = gate(b)
        check("2: a landing out of turn is refused", g.returncode == 2, g.stderr)
        check("2: the refusal says whose turn it is", "It is one's turn to land on landing (held by worker-a)" in g.stderr
              and "two is second in line" in g.stderr, g.stderr)
        sh(b, "git", "push", "--quiet", "origin", "HEAD:refs/heads/worker-b-work")
        write(b, "lib/two.txt", "more\n")
        sh(b, "git", "commit", "--quiet", "-am", "More of two (KOR-12)")
        run_tests(b)
        g = gate(b, "git push origin HEAD:worker-b-work")
        check("2: a push to the worker's own branch is nobody's turn to take", g.returncode == 0, g.stderr)
        # A worker that never got in line is refused the same way, and told how to get in.
        build(c, "three", "lib/three.txt")
        catch_up(c)
        run_tests(c)
        g = gate(c)
        check("2: a landing by a worker not in line is refused while there is a line", g.returncode == 2
              and "three is not in line. Get in line: graph.py turn three" in g.stderr, g.stderr)
        # The first worker lands; turn entries that reached landing since are graph files, so the run it made
        # before getting in line stands.
        r = push(a)
        if r.returncode != 0:
            catch_up(a)
            r = push(a)
        check("2: the worker whose turn it is lands", r.returncode == 0 and on_landing(world, "lib/one.txt"),
              r.stdout + r.stderr)
        check("2: with one test run", test_runs(a) == 1, str(test_runs(a)))
        r = graph(b, "turn", "two")
        check("2: once it has landed, the turn passes to the next in line", r.returncode == 0
              and "It is two's turn" in r.stdout, r.stdout + r.stderr)
        catch_up(b)
        g = gate(b)
        check("4: the first landing brought code, so the second worker's earlier run does not stand",
              g.returncode == 2 and "local tests have not passed" in g.stderr and "lib/one.txt" in g.stderr, g.stderr)
        run_tests(b)
        r = push(b)
        check("2: the second worker lands in its turn", r.returncode == 0 and on_landing(world, "lib/two.txt"),
              r.stdout + r.stderr)
        r = graph(c, "line")
        check("2: the line is empty again", "Nobody is in line" in r.stdout, r.stdout)
        catch_up(c)
        run_tests(c)
        r = push(c)
        check("2: with nobody in line a worker lands without taking a turn", r.returncode == 0, r.stdout + r.stderr)
    finally:
        world.end()


def scenario_2_order_and_leaving():
    world = World()
    try:
        a = world.worker("worker-a", "one")
        b = world.worker("worker-b", "two")
        r = graph(a, "turn", "three")
        check("2: an item nobody holds cannot get in line", r.returncode == 1 and "only a claimed item" in r.stdout,
              r.stdout)
        # Worker b's clock runs a day behind: the order is the order the entries reached landing.
        catch_up(a)
        run_tests(a)
        graph(a, "turn", "one")
        catch_up(b)
        run_tests(b)
        r = graph(b, "turn", "two")
        entry = [n for n in sh(b, "git", "ls-tree", "-r", "--name-only", "origin/landing").stdout.splitlines()
                 if n.endswith("-two-turn.txt")][0]
        early = entry.rsplit("/", 1)[0] + "/20200101T000000000000Z-two-turn.txt"
        seed = os.path.join(world.root, "seed")
        sh(seed, "git", "pull", "--quiet", "origin", "landing")
        sh(seed, "git", "mv", entry, early)
        sh(seed, "git", "commit", "--quiet", "-m", "An entry stamped by a slow clock (KOR-12)")
        sh(seed, "git", "push", "--quiet", "origin", "HEAD:landing")
        r = graph(a, "line")
        check("2: an entry with an earlier stamp that reached landing later does not jump the line",
              r.stdout.splitlines()[:1] == ["1\tone\tworker-a\tlands now"], r.stdout + r.stderr)
        r = graph(a, "turn", "one", "--leave")
        check("2: leaving the line needs a reason", r.returncode == 1 and "--reason" in r.stdout, r.stdout)
        r = graph(b, "turn", "one", "--leave", "--reason", "worker-a is gone")
        check("2: anyone can take a worker that is gone out of the line", r.returncode == 0
              and "one is out of the line" in r.stdout and "1\ttwo\tworker-b\tlands now" in r.stdout, r.stdout + r.stderr)
        catch_up(a)
        r = graph(a, "turn", "one")
        check("2: an item that left gets back in at the end", r.returncode == 4 and "one is second in line" in r.stdout,
              r.stdout + r.stderr)
        sh(a, "git", "fetch", "--quiet", "origin", "+refs/heads/landing:refs/remotes/origin/landing")
        r = graph(a, "guard", "--base", "origin/main", "--head", "origin/landing")
        check("2: the line is kept in the log, which the guard accepts", r.returncode == 0, r.stdout + r.stderr)
        # An item released back to ready is out of the line with no entry of its own.
        catch_up(b)
        graph(b, "release", "two", "--reason", "blocked")
        sh(b, "git", "add", "-A")
        sh(b, "git", "commit", "--quiet", "-m", "Release two (KOR-12)")
        runs = test_runs(b)
        r = push(b)
        check("3: a release changes only graph files and lands with no test run", r.returncode == 0
              and test_runs(b) == runs, r.stdout + r.stderr)
        r = graph(a, "turn", "one")
        check("2: an item that is no longer claimed is out of the line", r.returncode == 0, r.stdout + r.stderr)
    finally:
        world.end()


def practice_before_the_line():
    """MAST-75 scenario 1: an item gets in line only once the push check passed on its commit on top of the
    pile's newest commit."""
    world = World()
    try:
        a = world.worker("worker-a", "one")
        build(a, "one", "lib/one.txt")
        r = graph(a, "turn", "one")
        check("MAST-75 1: with no passing push check, the item is refused a place in line", r.returncode == 1
              and "Nobody is in line" in graph(a, "line").stdout, r.stdout + r.stderr)
        run_tests(a)
        world.worker("worker-b", "two")
        r = graph(a, "turn", "one")
        check("MAST-75 1: a commit not on top of the pile's newest commit is refused", r.returncode == 1
              and "Nobody is in line" in graph(a, "line").stdout, r.stdout + r.stderr)
        catch_up(a)
        r = graph(a, "turn", "one")
        check("MAST-75 1: rebased over a claim, the pass stands and the item gets in line", r.returncode == 0
              and test_runs(a) == 1, r.stdout + r.stderr)
        b = world.worker("worker-c", "three")
        build(b, "three", "lib/three.txt")
        run_tests(b)
        write(b, "lib/three.txt", "changed after the tests\n")
        sh(b, "git", "commit", "--quiet", "-am", "One more fix (KOR-12)")
        r = graph(b, "turn", "three")
        check("MAST-75 1: code changed after the tests is refused a place in line", r.returncode == 1
              and "lib/three.txt" in r.stdout, r.stdout + r.stderr)
    finally:
        world.end()


def scenario_3_graph_only():
    world = World()
    try:
        a = world.worker("worker-a", "one")
        r = graph(a, "done", "one", "--note", "an earlier item already satisfied this check")
        assert r.returncode == 0, r.stdout + r.stderr
        sh(a, "git", "add", "-A")
        sh(a, "git", "commit", "--quiet", "-m", "Mark one done (KOR-12)")
        g = gate(a)
        check("3: a done mark that changes only graph files lands with no test run", g.returncode == 0, g.stderr)
        check("3: and the gate says why no tests were asked for",
              "changes only the work graph's files" in g.stderr, g.stderr)
        g = gate(a, "git push origin HEAD:refs/heads/landing")
        check("3: the same by the branch's full name", g.returncode == 0, g.stderr)
        check("3: no test run was needed", test_runs(a) == 0)
        g = gate(a, "git push -u origin HEAD")
        check("3: a push whose branch the gate cannot name still needs the tests", g.returncode == 2, g.stderr)
        g = gate(a, "git push upstream HEAD:landing")
        check("3: and so does a push to another remote", g.returncode == 2, g.stderr)
        g = gate(a, "git push origin HEAD:landing HEAD:a-new-branch")
        check("3: and one that also lands on a branch origin does not have", g.returncode == 2, g.stderr)
        # The graph's own check still runs on such a landing.
        b = world.worker("worker-b", "two")
        item = os.path.join(b, "graph", "save-the-call", "two.json")
        data = json.load(open(item))
        data["check"] = "Then anything shows."
        data["status"] = "done"
        json.dump(data, open(item, "w"), indent=1)
        sh(b, "git", "commit", "--quiet", "-am", "Ease the check (KOR-12)")
        g = gate(b)
        check("3: a graph-only landing that changes a check is still refused", g.returncode == 2
              and "changes its check" in g.stderr, g.stderr)
    finally:
        world.end()


def scenario_4_code_moved():
    world = World()
    try:
        a = world.worker("worker-a", "one")
        b = world.worker("worker-b", "two")
        build(a, "one", "lib/one.txt")
        run_tests(a)
        g = gate(a, "git push -u origin HEAD")
        check("4: the tested commit passes the gate", g.returncode == 0, g.stderr)
        # Another worker lands code and a test.
        build(b, "two", "lib/two.txt")
        write(b, "test/two_test.txt", "a test\n")
        sh(b, "git", "add", "-A")
        sh(b, "git", "commit", "--quiet", "-m", "Test two (KOR-12)")
        run_tests(b)
        r = push(b)
        check("4: another worker lands code and a test", r.returncode == 0, r.stdout + r.stderr)
        catch_up(a)
        g = gate(a)
        check("4: after a landing that touched code, the worker's earlier run does not stand", g.returncode == 2, g.stderr)
        check("4: the refusal says the tests have not passed on this commit", "local tests have not passed" in g.stderr,
              g.stderr)
        check("4: and names what moved outside the graph", "outside the work graph" in g.stderr
              and "lib/two.txt" in g.stderr and "test/two_test.txt" in g.stderr, g.stderr)
        check("4: nothing of the worker's reached landing", not on_landing(world, "lib/one.txt"))
        run_tests(a)
        r = push(a)
        check("4: once the tests ran again on the new commit, it lands", r.returncode == 0
              and on_landing(world, "lib/one.txt") and test_runs(a) == 2, r.stdout + r.stderr)

        # The worker's own change after its tests does not ride along with a graph change.
        c = world.worker("worker-c", "three")
        build(c, "three", "lib/three.txt")
        run_tests(c)
        gate(c, "git push -u origin HEAD")
        world.worker("worker-d", "four")
        catch_up(c)
        write(c, "lib/three.txt", "changed after the tests\n")
        sh(c, "git", "commit", "--quiet", "-am", "One more fix (KOR-12)")
        g = gate(c)
        check("4: code the worker changed after its tests is not carried by a graph-only move", g.returncode == 2
              and "lib/three.txt" in g.stderr, g.stderr)
        run_tests(c)
        # A file in the graph's folder that is not a graph file is code.
        write(c, "graph/save-the-call/run.sh", "echo hello\n")
        sh(c, "git", "add", "-A")
        sh(c, "git", "commit", "--quiet", "-m", "A script in the graph's folder (KOR-12)")
        g = gate(c)
        check("4: a file in the graph's folder that is not an item, a claim or a log entry counts as code",
              g.returncode == 2 and "graph/save-the-call/run.sh" in g.stderr, g.stderr)

        # A graph-only landing under scenario 3, when the commit also holds code.
        d = world.clone("worker-e")
        sh(d, "git", "fetch", "--quiet", "origin", "+refs/heads/landing:refs/remotes/origin/landing")
        sh(d, "git", "switch", "--quiet", "-c", "e-work", "origin/landing")
        graph(d, "add", "save-the-call", "five", "--title", "Item five", "--check", "Then five shows.", "--issue", "KOR-12")
        write(d, "lib/five.txt", "code\n")
        sh(d, "git", "add", "-A")
        sh(d, "git", "commit", "--quiet", "-m", "Add five, with code (KOR-12)")
        g = gate(d)
        check("4: a landing with graph files and code needs its tests", g.returncode == 2
              and "local tests have not passed" in g.stderr, g.stderr)
        # The settings file names the graph's folder, and it is not in that folder: moving it is a code change.
        e = world.worker("worker-f")
        write(e, ".claude/settings.json", json.dumps({"env": {"PROJECT_PUSH_CHECK": CHECK, "PROJECT_GRAPH_DIR": "lib"}}))
        write(e, "lib/five.txt", "code called a graph\n")
        sh(e, "git", "add", "-A")
        sh(e, "git", "commit", "--quiet", "-m", "Call lib the graph (KOR-12)")
        g = gate(e)
        check("4: naming the code's folder as the graph does not make code a graph file", g.returncode == 2, g.stderr)
    finally:
        world.end()


def same_code():
    world = World()
    try:
        a = world.worker("worker-a", "one")
        r = graph(a, "same-code", "origin/main", "origin/landing")
        check("same-code: a graph set up on main's files differs only in the graph", r.returncode == 0, r.stdout + r.stderr)
        r = graph(a, "same-code", "origin/landing", "origin/landing")
        check("same-code: a commit is the same code as itself", r.returncode == 0, r.stdout + r.stderr)
        write(a, "lib/one.txt", "code\n")
        sh(a, "git", "add", "-A")
        sh(a, "git", "commit", "--quiet", "-m", "Code (KOR-12)")
        r = graph(a, "same-code", "origin/landing", "HEAD")
        check("same-code: a code file is named", r.returncode == 1 and "lib/one.txt" in r.stdout, r.stdout + r.stderr)
        r = graph(a, "same-code", "no-such-ref", "HEAD")
        check("same-code: a commit git cannot read is a no", r.returncode == 1, r.stdout + r.stderr)
    finally:
        world.end()


def main():
    scenario_1_a_claim_keeps_the_run()
    scenario_1_without_a_first_push()
    scenario_2_turns()
    scenario_2_order_and_leaving()
    practice_before_the_line()
    scenario_3_graph_only()
    scenario_4_code_moved()
    same_code()
    print("{} passed, {} failed".format(passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
