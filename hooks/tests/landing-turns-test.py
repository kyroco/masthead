#!/usr/bin/env python3
"""a claim or another landing does not throw away a worker's finished test run.

Each case builds a throwaway repository (a bare "GitHub" remote and one checkout
per worker), lands a small graph on `landing`, and runs the real
skills/work-on/graph.py and the real hooks/hard-gate.sh as a worker would. The
repository's push check is the one /masthead:setup writes, from
skills/setup/push-check.sh.

Scenario 1: a worker's tests passed on a commit, another worker's claim reaches
`landing` first, and the worker lands after a rebase without running its tests
again.

Scenario 2: two workers are ready to land at once, and the tooling says whose
turn it is; an item gets in line only with a passing check.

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
        # The batch way: a stored Gate and the batch starter file, so the graph lives on landing.
        write(seed, ".claude/gate.json", json.dumps({"workflow": ".github/workflows/gate.yml",
                                                     "starts": ["workflow_call"]}))
        write(seed, ".github/workflows/gate.yml", "on: workflow_call\n")
        write(seed, ".github/workflows/masthead-batch.yml", "on: workflow_dispatch\n")
        with open(os.path.join(seed, "README.md"), "w") as handle:
            handle.write("A product.\n")
        sh(seed, "git", "add", "-A")
        sh(seed, "git", "commit", "--quiet", "-m", "Start (DEF-1)")
        sh(seed, "git", "push", "--quiet", "origin", "HEAD:refs/heads/main")
        sh(seed, "git", "switch", "--quiet", "-c", "landing")
        for item in ("one", "two", "three", "four"):
            r = graph(seed, "add", "save-the-call", item, "--title", "Item " + item,
                      "--check", "Given a saved call, When {} runs, Then it shows.".format(item), "--issue", "DEF-12")
            assert r.returncode == 0, r.stdout + r.stderr
        sh(seed, "git", "add", "graph")
        sh(seed, "git", "commit", "--quiet", "-m", "Set up the graph for save-the-call (DEF-12)")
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
    sh(path, "git", "commit", "--quiet", "-m", "Build {} (DEF-12)".format(item))


def run_tests(path):
    sh(path, "bash", CHECK)


def catch_up(path):
    sh(path, "git", "fetch", "--quiet", "origin", "+refs/heads/landing:refs/remotes/origin/landing")
    sh(path, "git", "rebase", "--quiet", "origin/landing")


def on_landing(world, path):
    return sh(world.root, "git", "--git-dir", world.remote, "show", "landing:" + path, ok=False).returncode == 0


def scenario_1_a_claim_keeps_the_run():
    """A worker's tests passed, another worker's claim reaches landing first, and the worker lands after a
    rebase with no rerun."""
    world = World()
    try:
        a = world.worker("worker-a", "one")
        build(a, "one", "lib/one.txt")
        run_tests(a)
        world.worker("worker-b", "two")
        catch_up(a)
        r = push(a)
        check("1: the rebased worker lands with no rerun", r.returncode == 0 and on_landing(world, "lib/one.txt"),
              r.stdout + r.stderr)
    finally:
        world.end()


def scenario_2_turns():
    world = World()
    try:
        a = world.worker("worker-a", "one")
        b = world.worker("worker-b", "two")
        build(a, "one", "lib/one.txt")
        build(b, "two", "lib/two.txt")
        catch_up(a)
        run_tests(a)
        r = graph(a, "turn", "one")
        check("2: the first worker ready to land is told it is its turn", r.returncode == 0, r.stdout + r.stderr)
        catch_up(b)
        run_tests(b)
        r = graph(b, "turn", "two")
        check("2: the second is told to wait, exit 4", r.returncode == 4, r.stdout + r.stderr)
        catch_up(b)
        run_tests(b)
        g = gate(b)
        check("2: a landing out of turn is refused", g.returncode == 2, g.stderr)
        sh(b, "git", "push", "--quiet", "origin", "HEAD:refs/heads/worker-b-work")
        write(b, "lib/two.txt", "more\n")
        sh(b, "git", "commit", "--quiet", "-am", "More of two (DEF-12)")
        run_tests(b)
        g = gate(b, "git push origin HEAD:worker-b-work")
        check("2: a push to the worker's own branch is nobody's turn to take", g.returncode == 0, g.stderr)
        r = push(a)
        if r.returncode != 0:
            catch_up(a)
            r = push(a)
        check("2: the worker whose turn it is lands", r.returncode == 0 and on_landing(world, "lib/one.txt"),
              r.stdout + r.stderr)
        r = graph(b, "turn", "two")
        check("2: once it has landed, the turn passes to the next in line", r.returncode == 0, r.stdout + r.stderr)
    finally:
        world.end()


def scenario_2_leaving():
    world = World()
    try:
        a = world.worker("worker-a", "one")
        b = world.worker("worker-b", "two")
        build(a, "one", "lib/one.txt")
        build(b, "two", "lib/two.txt")
        catch_up(a)
        run_tests(a)
        graph(a, "turn", "one")
        catch_up(b)
        run_tests(b)
        graph(b, "turn", "two")
        r = graph(b, "turn", "one", "--leave", "--reason", "worker-a is gone")
        check("2: anyone can take a worker that is gone out of the line, and the next is first",
              r.returncode == 0 and graph(b, "turn", "two").returncode == 0, r.stdout + r.stderr)
    finally:
        world.end()


def in_line_before_the_check():
    """MAST-121: workers get in line before their push check, and the first in line runs it once and lands."""
    world = World()
    try:
        a = world.worker("worker-a", "one")
        b = world.worker("worker-b", "two")
        r = graph(a, "turn", "one")
        check("MAST-121: an item not yet built and marked done is refused a place in line", r.returncode == 1,
              r.stdout + r.stderr)
        build(a, "one", "lib/one.txt")
        build(b, "two", "lib/two.txt")
        r = graph(a, "turn", "one")
        check("MAST-121 S1: with no push check run, the first worker gets in line and it is its turn",
              r.returncode == 0, r.stdout + r.stderr)
        r = graph(b, "turn", "two")
        check("MAST-121 S1: with no push check run, the second worker gets in line and waits, exit 4",
              r.returncode == 4, r.stdout + r.stderr)
        c = world.worker("worker-c", "three")
        build(c, "three", "lib/three.txt")
        catch_up(c)
        run_tests(c)
        g = gate(c)
        check("MAST-121 S2: a worker that never got in line cannot land its done item while another is first",
              g.returncode == 2, g.stderr)
        catch_up(a)
        run_tests(a)
        r = push(a)
        runs_file = os.path.join(a, ".git", "test-runs")
        runs = len(open(runs_file).read().splitlines()) if os.path.exists(runs_file) else 0
        check("MAST-121 S2: the first in line runs its push check once and lands",
              r.returncode == 0 and on_landing(world, "lib/one.txt") and runs == 1,
              "runs={} ".format(runs) + r.stdout + r.stderr)
    finally:
        world.end()


def scenario_3_graph_only():
    world = World()
    try:
        a = world.worker("worker-a", "one")
        r = graph(a, "done", "one", "--note", "an earlier item already satisfied this check")
        assert r.returncode == 0, r.stdout + r.stderr
        sh(a, "git", "add", "-A")
        sh(a, "git", "commit", "--quiet", "-m", "Mark one done (DEF-12)")
        g = gate(a)
        check("3: a done mark that changes only graph files lands with no test run", g.returncode == 0, g.stderr)
        g = gate(a, "git push -u origin HEAD")
        check("3: a push whose branch the gate cannot name still needs the tests", g.returncode == 2, g.stderr)
    finally:
        world.end()


def scenario_4_code_moved():
    world = World()
    try:
        a = world.worker("worker-a", "one")
        b = world.worker("worker-b", "two")
        build(a, "one", "lib/one.txt")
        run_tests(a)
        build(b, "two", "lib/two.txt")
        run_tests(b)
        push(b)
        catch_up(a)
        g = gate(a)
        check("4: after a landing that touched code, the worker's earlier run does not stand", g.returncode == 2, g.stderr)
        # A file in the graph's folder that is not a graph file is code, so it is never carried.
        c = world.worker("worker-c", "three")
        build(c, "three", "lib/three.txt")
        catch_up(c)
        run_tests(c)
        write(c, "graph/schema.json", "{}\n")
        sh(c, "git", "add", "-A")
        sh(c, "git", "commit", "--quiet", "-m", "A product file in the graph's folder (DEF-12)")
        g = gate(c)
        check("4: a file in the graph's folder that is not an item, a claim or a log entry counts as code",
              g.returncode == 2, g.stderr)
    finally:
        world.end()


def graph_only_on_a_code_pile():
    """MAST-123 S3: a push that adds only graph files to landing needs no stack checks and no review lines, even
    when landing carries code past main and the checkout holds an earlier issue's upheld finding."""
    world = World()
    try:
        code = world.clone("code")
        sh(code, "git", "switch", "--quiet", "landing")
        write(code, "mix.exs", "defmodule App.MixProject do\nend\n")
        write(code, "lib/app.ex", "defmodule App do\nend\n")
        sh(code, "git", "add", "-A")
        sh(code, "git", "commit", "--quiet", "-m", "Code on landing (DEF-12)")
        sh(code, "git", "push", "--quiet", "origin", "HEAD:refs/heads/landing")
        a = world.worker("worker-a", "one")
        r = graph(a, "add", "save-the-call", "five", "--title", "Item five",
                  "--check", "Given a saved call, When five runs, Then it shows.", "--issue", "DEF-12")
        assert r.returncode == 0, r.stdout + r.stderr
        sh(a, "git", "add", "-A")
        sh(a, "git", "commit", "--quiet", "-m", "Add item five (DEF-12)")
        write(a, ".claude/state/review/findings-masthead-reviewer-def-11-abc1234.json", '{"upheld": [{"n": 1}]}\n')
        bin_dir = os.path.join(world.root, "bin")
        write(bin_dir, "mix", "#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(bin_dir, "mix"), 0o755)
        payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": a,
                              "tool_input": {"command": LAND}})
        env = clean_env(CLAUDE_PROJECT_DIR=a, GIT_CEILING_DIRECTORIES=os.path.dirname(a),
                        PATH=bin_dir + os.pathsep + os.environ.get("PATH", ""))
        g = subprocess.run(["bash", GATE], input=payload, cwd=a, capture_output=True, text=True, env=env)
        check("MAST-123 S3: a graph-only push to landing passes, though landing carries code past main and an "
              "earlier issue's finding is upheld", g.returncode == 0, g.stderr)
        r = graph(a, "done", "one")
        assert r.returncode == 0, r.stdout + r.stderr
        sh(a, "git", "commit", "--quiet", "-am", "Mark one done (DEF-12)")
        g = subprocess.run(["bash", GATE], input=payload, cwd=a, capture_output=True, text=True, env=env)
        check("MAST-123 S3: a graph-only push that marks an item done still waits on an upheld finding",
              g.returncode == 2, g.stderr)
        os.remove(os.path.join(a, ".claude/state/review/findings-masthead-reviewer-def-11-abc1234.json"))
        write(a, ".claude/settings.json", "{}\n")
        write(a, "lib/app.ex", "defmodule App do\n  def hi, do: :hi\nend\n")
        moves = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": a,
                            "tool_input": {"command": "git commit -qam 'Change code (DEF-12)' && " + LAND}})
        g = subprocess.run(["bash", GATE], input=moves, cwd=a, capture_output=True, text=True, env=env)
        check("MAST-123 S3: with no push check named, code committed and pushed to landing in one line gets the "
              "stack checks", g.returncode == 2, g.stderr)
        write(a, "lib/app.ex", "defmodule App do\n  def hi, do: :hello\nend\n")
        sh(a, "git", "commit", "--quiet", "-am", "Change code (DEF-12)")
        g = subprocess.run(["bash", GATE], input=payload, cwd=a, capture_output=True, text=True, env=env)
        check("MAST-123 S3: a push that carries code is still checked", g.returncode == 2, g.stderr)
    finally:
        world.end()


def main():
    scenario_1_a_claim_keeps_the_run()
    scenario_2_turns()
    scenario_2_leaving()
    in_line_before_the_check()
    scenario_3_graph_only()
    graph_only_on_a_code_pile()
    scenario_4_code_moved()
    print("{} passed, {} failed".format(passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
