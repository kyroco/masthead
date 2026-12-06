#!/usr/bin/env python3
"""Linear issue MAST-77: finished work lands at once, and the pile is checked after.

Each case builds a throwaway repository with landing-turns-test.py's World (a
bare "GitHub" remote and one checkout per worker) and sets it to land first
and check after. It runs the real skills/work-on/graph.py, pile-check.py and
batch-go.py, and the real hooks/hard-gate.sh, as workers and the foreman would.
The push check fails when lib/x.txt and lib/y.txt are both there, so two items
that each pass alone break together.

Run from anywhere: python3 hooks/tests/check-after-test.py
"""
import importlib.util
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
PILE_CHECK = os.path.join(PLUGIN, "skills", "work-on", "pile-check.py")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Facts are read only in the workspace; here that is each throwaway checkout, as in run-tests.sh.
for _name in ("CLAUDE_PROJECT_DIR", "MASTHEAD_WORKSPACE"):
    os.environ.pop(_name, None)
turns = _load("landing_turns", os.path.join(HERE, "landing-turns-test.py"))
batch_go = _load("batch_go", os.path.join(PLUGIN, "skills", "work-on", "batch-go.py"))
sh, graph, gate, push, write, build = turns.sh, turns.graph, turns.gate, turns.push, turns.write, turns.build
run_tests, test_runs, catch_up, on_landing = turns.run_tests, turns.test_runs, turns.catch_up, turns.on_landing

TOGETHER = ('echo run >> "$(git rev-parse --absolute-git-dir)/test-runs"\n'
            'if [ -f lib/x.txt ] && [ -f lib/y.txt ]; then echo "x and y clash"; exit 1; fi\n')
passed = 0
failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: {}{}".format(name, "\n      " + detail.replace("\n", "\n      ") if detail else ""))


def world(landing="check-after"):
    """A World whose landing names the landing way and the push check above, with lib/shared.txt."""
    w = turns.World()
    seed = os.path.join(w.root, "seed")
    env = {"PROJECT_PUSH_CHECK": turns.CHECK}
    if landing:
        env["PROJECT_LANDING"] = landing
    write(seed, ".claude/settings.json", json.dumps({"env": env}))
    write(seed, ".claude/push-check.cmd", TOGETHER)
    write(seed, "lib/shared.txt", "first\nsecond\nthird\n")
    sh(seed, "git", "add", "-A")
    sh(seed, "git", "commit", "--quiet", "-m", "Land first, check after (KOR-12)")
    sh(seed, "git", "push", "--quiet", "origin", "HEAD:landing")
    return w


def green(w):
    r = sh(w.root, "git", "--git-dir", w.remote, "rev-parse", "--verify", "-q", "landing-green", ok=False)
    return r.stdout.strip() if r.returncode == 0 else None


def tip(w):
    return sh(w.root, "git", "--git-dir", w.remote, "rev-parse", "landing").stdout.strip()


def pile_check(path):
    return sh(path, sys.executable, PILE_CHECK, ok=False)


def land(path):
    """Rebase onto landing and push, as a worker does; once more when someone landed in between."""
    for _try in range(3):
        catch_up(path)
        r = push(path)
        if r.returncode == 0 or "BLOCK" in r.stderr:
            return r
    return r


def scenario_1_lands_at_once():
    w = world()
    try:
        a = w.worker("worker-a", "one")
        b = w.worker("worker-b", "two")
        build(a, "one", "lib/one.txt")
        run_tests(a)
        build(b, "two", "lib/two.txt")
        run_tests(b)
        r = graph(a, "turn", "one")
        check("1: there is no line to get in", r.returncode == 0 and "there is no line" in r.stdout
              and "there is no line" in graph(a, "line").stdout, r.stdout + r.stderr)
        r = land(b)
        check("1: the first worker lands", r.returncode == 0 and on_landing(w, "lib/two.txt"), r.stdout + r.stderr)
        catch_up(a)
        check("1: the check itself says no for the rebased commit",
              sh(a, "bash", turns.CHECK, "--check", ok=False).returncode == 1)
        g = gate(a)
        check("1: the gate lets the work land on top of the other's code with no second run", g.returncode == 0,
              g.stderr)
        r = push(a)
        check("1: the second worker lands", r.returncode == 0 and on_landing(w, "lib/one.txt"), r.stdout + r.stderr)
        check("1: each ran its check once", test_runs(a) == 1 and test_runs(b) == 1,
              "{} {}".format(test_runs(a), test_runs(b)))
    finally:
        w.end()


def scenario_2_hand_changes():
    w = world()
    try:
        a = w.worker("worker-a", "one")
        b = w.worker("worker-b", "two")
        write(a, "lib/shared.txt", "first\nfrom a\nthird\n")
        build(a, "one", "lib/one.txt")
        run_tests(a)
        write(b, "lib/shared.txt", "first\nfrom b\nthird\n")
        build(b, "two", "lib/two.txt")
        run_tests(b)
        check("2: b lands first", land(b).returncode == 0)
        sh(a, "git", "fetch", "--quiet", "origin", "+refs/heads/landing:refs/remotes/origin/landing")
        r = sh(a, "git", "rebase", "--quiet", "origin/landing", ok=False)
        check("2: a's rebase clashes", r.returncode != 0, r.stdout + r.stderr)
        write(a, "lib/shared.txt", "first\nfrom a and b\nthird\n")
        sh(a, "git", "add", "lib/shared.txt")
        sh(a, "git", "-c", "core.editor=true", "rebase", "--continue")
        g = gate(a)
        check("2: work fixed by hand needs its check again", g.returncode == 2
              and "local tests have not passed" in g.stderr, g.stderr)
        run_tests(a)
        r = push(a)
        check("2: once checked again it lands", r.returncode == 0 and test_runs(a) == 2, r.stdout + r.stderr)
        # Code changed after the check is not carried either.
        c = w.worker("worker-c", "three")
        build(c, "three", "lib/three.txt")
        run_tests(c)
        write(c, "lib/three.txt", "changed after the check\n")
        sh(c, "git", "commit", "--quiet", "-am", "One more fix (KOR-12)")
        g = gate(c)
        check("2: code changed after the check is refused", g.returncode == 2, g.stderr)
    finally:
        w.end()


def scenarios_3_to_6_the_pile_check():
    w = world()
    try:
        checker = w.clone("checker")
        sh(checker, "git", "switch", "--quiet", "landing")
        r = pile_check(checker)
        check("3: the first pile check passes on landing and marks it", r.returncode == 0 and green(w) == tip(w),
              r.stdout + r.stderr)
        runs = test_runs(checker)
        r = pile_check(checker)
        check("3: with nothing landed since, it ends at once with no run", r.returncode == 0
              and "Landing is checked" in r.stdout and test_runs(checker) == runs, r.stdout + r.stderr)

        x = w.worker("worker-x", "one")
        y = w.worker("worker-y", "two")
        z = w.worker("worker-z", "three")
        build(x, "one", "lib/x.txt")
        run_tests(x)
        build(y, "two", "lib/y.txt")
        run_tests(y)
        build(z, "three", "lib/z.txt")
        run_tests(z)
        check("3: three items that each passed alone land", land(x).returncode == 0 and land(y).returncode == 0
              and land(z).returncode == 0 and on_landing(w, "lib/y.txt"))

        r = graph(z, "pile")
        check("5: a worker is told landing is not checked, and to build on the last checked pile",
              "not checked yet: 3 commits with code" in r.stdout and "origin/landing-green" in r.stdout,
              r.stdout + r.stderr)
        sh(x, "git", "fetch", "--quiet", "origin", "+refs/heads/landing-green:refs/remotes/origin/landing-green")
        os.chdir(x)
        try:
            batch_go.unchecked(x, tip(w))
            refused = ""
        except batch_go.Stop as stop:
            refused = str(stop)
        check("6: a batch is refused while landing's newest commit is not checked",
              "has not passed the pile check" in refused, refused)

        runs = test_runs(checker)
        r = pile_check(checker)
        check("4: the pile check fails, finds y and takes it off", r.returncode == 0
              and "Took two off landing" in r.stdout and "worker-y" in r.stdout and "x and y clash" in r.stdout,
              r.stdout + r.stderr)
        check("4: by halving: the newest commit, x, y, then the pile without y",
              test_runs(checker) - runs == 4, str(test_runs(checker) - runs))
        check("4: y's code is gone from landing, and the others' stays", not on_landing(w, "lib/y.txt")
              and on_landing(w, "lib/x.txt") and on_landing(w, "lib/z.txt"))
        check("3: landing after the take-off passed and is the last checked pile", green(w) == tip(w))
        sh(y, "git", "fetch", "--quiet", "origin", "+refs/heads/landing:refs/remotes/origin/landing")
        item = json.loads(sh(y, "git", "show", "origin/landing:graph/save-the-call/two.json").stdout)
        entries = sh(y, "git", "ls-tree", "-r", "--name-only", "origin/landing", "graph/save-the-call/log").stdout
        check("4: the item is handed back: claimed again, with the failing output in its log",
              item.get("status") == "claimed" and "-two-taken-off.txt" in entries, json.dumps(item) + entries)
        note = [n for n in entries.splitlines() if n.endswith("-two-taken-off.txt")]
        check("4: the log entry carries the output",
              note and "x and y clash" in sh(y, "git", "show", "origin/landing:" + note[0]).stdout)
        r = graph(y, "guard", "--base", "origin/main", "--head", "origin/landing")
        check("4: the work graph's guard accepts the take-off", r.returncode == 0, r.stdout + r.stderr)
        r = graph(z, "pile")
        check("5: once checked, the worker is told so", "Landing is checked" in r.stdout, r.stdout + r.stderr)
        try:
            batch_go.unchecked(x, tip(w))
            refused = ""
        except batch_go.Stop as stop:
            refused = str(stop)
        check("6: a batch from the checked pile is not refused", refused == "", refused)
        check("3: the checker's checkout is back where it was",
              sh(checker, "git", "symbolic-ref", "--short", "HEAD").stdout.strip() == "landing")
    finally:
        os.chdir(PLUGIN)
        w.end()


def scenario_7_the_line_stays():
    w = world(landing=None)
    try:
        a = w.worker("worker-a", "one")
        b = w.worker("worker-b", "two")
        build(a, "one", "lib/one.txt")
        run_tests(a)
        build(b, "two", "lib/two.txt")
        run_tests(b)
        check("7: b lands", land(b).returncode == 0)
        catch_up(a)
        g = gate(a)
        check("7: without check-after, code that moved under the work still needs the check again",
              g.returncode == 2 and "local tests have not passed" in g.stderr, g.stderr)
        r = graph(a, "turn", "one")
        check("7: and the line is still there", r.returncode == 1 and "push check has not passed" in r.stdout,
              r.stdout + r.stderr)
        checker = w.clone("checker")
        sh(checker, "git", "switch", "--quiet", "landing")
        r = pile_check(checker)
        check("7: the pile check stands down", r.returncode == 1 and "not check-after" in r.stdout, r.stdout)
        os.chdir(a)
        try:
            batch_go.unchecked(a, tip(w))
            refused = ""
        except batch_go.Stop as stop:
            refused = str(stop)
        check("7: and a batch is not held for it", refused == "", refused)
    finally:
        os.chdir(PLUGIN)
        w.end()


def main():
    scenario_1_lands_at_once()
    scenario_2_hand_changes()
    scenarios_3_to_6_the_pile_check()
    scenario_7_the_line_stays()
    print("check-after: {} passed, {} failed".format(passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
