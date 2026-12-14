#!/usr/bin/env python3
"""The foreman closes exactly the issues a green batch run carried to main.

Each case builds a throwaway repository (a bare "GitHub" remote and a checkout), lands commits on
`landing`, records batch runs, and runs the real skills/work-on/batch-issues.py as the foreman would.
gh is the stand-in hooks/tests/fake-gh.py. The "Merged, close and set Done:" list is the exact set of
issues the foreman closes, so it is compared whole.

Run from anywhere: python3 hooks/tests/batch-issues-test.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
SCRIPT = os.path.join(PLUGIN, "skills", "work-on", "batch-issues.py")
FAKE_GH = os.path.join(HERE, "fake-gh.py")
GATE = ".github/workflows/gate.yml"
GATE_WORKFLOW = "name: Gate\non: [workflow_call, workflow_dispatch]\njobs:\n  tests:\n    runs-on: ubuntu-latest\n"

passed = 0
failed = 0


def check(label, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL " + label + ("\n     " + str(detail) if detail else ""))


def run(cmd, cwd, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)


def git(cwd, *args):
    r = run(["git", *args], cwd)
    if r.returncode != 0:
        raise SystemExit("git {} failed in {}: {}".format(" ".join(args), cwd, r.stderr))
    return r.stdout.strip()


def job(name, conclusion, steps, start, end):
    return {"name": name, "conclusion": conclusion, "steps": [{"name": n, "conclusion": c} for n, c in steps],
            "startedAt": "2026-11-19T14:{:02d}:00Z".format(start), "completedAt": "2026-11-19T14:{:02d}:00Z".format(end)}


PLAN_OK = job("plan / plan", "success", [("Read the stored Gate", "success")], 0, 1)


class Repo:
    """A bare remote, a checkout of it, and a fake gh whose Gate reads the remote."""

    def __init__(self, linear=True):
        self.tmp = tempfile.mkdtemp(prefix="batch-issues-test-")
        self.remote = os.path.join(self.tmp, "remote.git")
        self.work = os.path.join(self.tmp, "work")
        self.bin = os.path.join(self.tmp, "bin")
        self.state = os.path.join(self.tmp, "gh-state.json")
        git(self.tmp, "init", "--quiet", "--bare", "-b", "main", self.remote)
        git(self.tmp, "clone", "--quiet", self.remote, self.work)
        for key, value in (("user.name", "Test"), ("user.email", "test@example.com"), ("commit.gpgsign", "false")):
            git(self.work, "config", key, value)
        git(self.work, "switch", "--quiet", "-c", "main")
        env = {"ISSUE_TRACKER": "linear", "LINEAR_TEAM_KEY": "ABC"} if linear else {}
        self.write(".claude/settings.json", json.dumps({"env": env}))
        self.write(GATE, GATE_WORKFLOW)
        self.write(".claude/gate.json", json.dumps({"workflow": GATE, "starts": ["workflow_call", "workflow_dispatch"]}))
        self.write("README", "base\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "--quiet", "-m", "Base")
        git(self.work, "push", "--quiet", "origin", "main", "main:landing")
        git(self.work, "switch", "--quiet", "-c", "landing", "--track", "origin/landing")
        self.base = git(self.work, "rev-parse", "HEAD")
        os.makedirs(self.bin)
        shim = os.path.join(self.bin, "gh")
        with open(shim, "w") as handle:
            handle.write("#!/bin/sh\nexec python3 '{}' \"$@\"\n".format(FAKE_GH))
        os.chmod(shim, 0o755)
        self.save({"runs": {}})
        self.next_run = 4242

    def write(self, path, text):
        full = os.path.join(self.work, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as handle:
            handle.write(text)

    def land(self, files, msg, remove=()):
        git(self.work, "pull", "--quiet", "--rebase", "origin", "landing")
        for name, text in files.items():
            self.write(name, text)
        for name in remove:
            os.remove(os.path.join(self.work, name))
        git(self.work, "add", "-A")
        git(self.work, "commit", "--quiet", "-m", msg)
        git(self.work, "push", "--quiet", "origin", "landing")
        return git(self.work, "rev-parse", "HEAD")

    def load(self):
        with open(self.state) as handle:
            return json.load(handle)

    def save(self, state):
        with open(self.state, "w") as handle:
            json.dump(state, handle)

    def landing(self):
        return git(self.remote, "rev-parse", "refs/heads/landing")

    def batch_run(self, green, branch="landing"):
        """Record a batch run on the pile's tip (landing, or hotfix for a hotfix's own pile), as the
        starter's run shows it. Green moves main there."""
        sha = git(self.remote, "rev-parse", "refs/heads/" + branch)
        run_id = str(self.next_run)
        self.next_run += 1
        if green:
            jobs = [PLAN_OK, job("gate / Tests", "success", [("Run the tests", "success")], 2, 8),
                    job("gate / gate", "success", [("Decide", "success")], 9, 10),
                    job("move / move", "success", [("Move main", "success")], 10, 11)]
            git(self.remote, "update-ref", "refs/heads/main", sha)
        else:
            jobs = [PLAN_OK, job("gate / Tests", "failure", [("Set up job", "success"), ("Run the tests", "failure")], 2, 8),
                    job("gate / Static", "success", [("Static checks", "success")], 2, 6),
                    job("gate / gate", "failure", [("Decide", "failure")], 9, 10),
                    {"name": "move / move", "conclusion": "skipped", "steps": []}]
        state = self.load()
        state["runs"][run_id] = {"databaseId": int(run_id), "status": "completed",
                                 "conclusion": "success" if green else "failure", "headSha": sha,
                                 "headBranch": branch, "attempt": 1, "workflow": "Masthead batch",
                                 "workflowName": "Masthead batch", "event": "push",
                                 "url": "https://github.com/example/repo/actions/runs/" + run_id, "jobs": jobs}
        self.save(state)
        return run_id
    def env(self):
        env = dict(os.environ)
        env.update({"PATH": self.bin + os.pathsep + env.get("PATH", ""), "FAKE_GH_STATE": self.state,
                    "CLAUDE_PROJECT_DIR": self.work,
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "Worker", "GIT_AUTHOR_EMAIL": "w@example.com",
                    "GIT_COMMITTER_NAME": "Worker", "GIT_COMMITTER_EMAIL": "w@example.com"})
        return env


    def foreman(self, *args):
        return run([sys.executable, SCRIPT, *args], self.work, self.env())

    def done(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def merged_line(text):
    m = re.search(r"^Merged, close and set Done: (.*)$", text, re.M)
    return m.group(1).split(", ") if m else None


# ---- A red batch, then fixed on top ----------------------------------------------

r = Repo()
r.land({"a": "1\n"}, "Add a (ABC-11)")
r.land({"breaks": "x\n"}, "Add the part that breaks the tests\n\nFixes ABC-12")
r.land({"c": "3\n"}, "Add c (ABC-13)")
out = r.foreman("merged", r.batch_run(green=False))
check("a red run counts nothing as merged", out.returncode == 1 and merged_line(out.stdout) is None, out.stdout)

# The worker fixes it on top of the pile: one more commit on landing, nothing reverted.
r.land({"b": "fixed\n"}, "Fix the part that broke the tests (ABC-12)", remove=["breaks"])
out = r.foreman("merged", r.batch_run(green=True), "--since", r.base)
check("the green run with the fix on top carries every issue to main",
      out.returncode == 0 and merged_line(out.stdout) == ["ABC-11", "ABC-12", "ABC-13"], out.stdout + out.stderr)

# The next green run finds where its batch starts from the earlier green run.
r.land({"d": "4\n"}, "Add d (ABC-14)")
out = r.foreman("merged", r.batch_run(green=True))
check("the next green run counts no issue twice",
      out.returncode == 0 and merged_line(out.stdout) == ["ABC-14"], out.stdout + out.stderr)

# A green run main has not reached: nothing is merged yet.
r.land({"e": "5\n"}, "Add e (ABC-15)")
pending = r.batch_run(green=True)
git(r.remote, "update-ref", "refs/heads/main", git(r.remote, "rev-parse", "refs/heads/landing~1"))
out = r.foreman("merged", pending)
check("a green run main has not reached counts nothing as merged",
      out.returncode == 1 and merged_line(out.stdout) is None, out.stdout)
r.done()

# ---- A repository whose issues live on GitHub ---------------------------------------

r = Repo(linear=False)
r.land({"a": "1\n"}, "Add a (#31)")
r.land({"b": "2\n"}, "Add b (#32)")
out = r.foreman("merged", r.batch_run(green=True), "--since", r.base)
check("on GitHub, the green batch carries both issues to main", merged_line(out.stdout) == ["#31", "#32"], out.stdout)
r.done()

# ---- A hotfix's own run is read like any batch run ----------------------------------
# A later milestone batch that brought main in with one merge carries only its own issues.
r = Repo()
r.land({"a": "1\n"}, "Add a (ABC-11)")
r.batch_run(green=True)
git(r.work, "fetch", "--quiet", "origin")
git(r.work, "switch", "--quiet", "--detach", "origin/main")
r.write("hot", "fixed\n")
git(r.work, "add", "-A")
git(r.work, "commit", "--quiet", "-m", "Stop the sign-in page crashing (ABC-290)")
git(r.work, "push", "--quiet", "origin", "HEAD:refs/heads/hotfix")
hot = git(r.work, "rev-parse", "HEAD")
out = r.foreman("merged", r.batch_run(green=True, branch="hotfix"))
check("a green hotfix run lists the hotfix's issue",
      out.returncode == 0 and merged_line(out.stdout) == ["ABC-290"], out.stdout + out.stderr)
git(r.work, "switch", "--quiet", "landing")
r.land({"c": "3\n"}, "Add c (ABC-13)")
pile = r.landing()
tree = git(r.work, "merge-tree", "--write-tree", pile, hot).split()[0]
merge = git(r.work, "commit-tree", tree, "-p", pile, "-p", hot, "-m", "Bring main into landing for the go (ABC-290)")
git(r.work, "push", "--quiet", "origin", merge + ":refs/heads/landing")
out = r.foreman("merged", r.batch_run(green=True))
check("the later milestone batch lists only its own issue", merged_line(out.stdout) == ["ABC-13"], out.stdout)
r.done()

# ---- The first green run with nothing to start from -----------------------------------

r = Repo()
r.land({"a": "1\n"}, "Add a (ABC-41)")
out = r.foreman("merged", r.batch_run(green=True))
check("the first green batch with no --since stops", out.returncode == 1 and merged_line(out.stdout) is None, out.stdout)
r.done()

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
